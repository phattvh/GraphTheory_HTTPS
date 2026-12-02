"""Schedule router:
- POST /api/v1/exams/{exam_id}/schedule (UC08 - Ngày 8, TV3)
- GET  /api/v1/exams/{exam_id}/schedule (UC10 - Ngày 9, TV4)
- GET  /api/v1/exams/{exam_id}/graph    (UC09 - Ngày 10, TV3)

Tham chiếu: docs/03. Architecture and algorithms.md, docs/06. Security and authorization.md
"""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import require_admin
from backend.models import CaThi, KyThi, LichThi, MonHoc, NguoiDung, PhongThi
from backend.schemas.master_data import MAX_PG_BIGINT
from backend.schemas.schedule import (
    ExamGraphResponse,
    ExamScheduleItemOut,
    ExamScheduleListResponse,
    ScheduleBenchmarkResponse,
    ScheduleRunRequest,
    ScheduleRunResponse,
)
from backend.services.scheduler_service import (
    ExamNotFoundError,
    SchedulingBusinessError,
    benchmark_exam_algorithms,
    get_exam_conflict_graph_payload,
    run_exam_schedule,
)

router = APIRouter(prefix="/api/v1/exams", tags=["Scheduling (UC08-UC14)"])


def _escape_like(keyword: str) -> str:
    """Escape ký tự wildcard SQL LIKE để tìm kiếm chính xác chuỗi người dùng nhập."""
    return keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/{exam_id}/schedule", response_model=ExamScheduleListResponse)
def get_exam_schedule(
    exam_id: int = Path(
        ...,
        ge=1,
        le=MAX_PG_BIGINT,
        description="ID kỳ thi cần tra cứu lịch thi chi tiết.",
    ),
    mon_hoc_id: Optional[int] = Query(
        default=None,
        ge=1,
        le=MAX_PG_BIGINT,
        description="Lọc lịch thi theo ID môn học.",
    ),
    ma_mon: Optional[str] = Query(
        default=None,
        max_length=20,
        description="Lọc lịch thi theo mã môn học (không phân biệt hoa thường).",
    ),
    phong_thi_id: Optional[int] = Query(
        default=None,
        ge=1,
        le=MAX_PG_BIGINT,
        description="Lọc lịch thi theo ID phòng thi.",
    ),
    ma_phong: Optional[str] = Query(
        default=None,
        max_length=50,
        description="Lọc lịch thi theo mã phòng thi (không phân biệt hoa thường).",
    ),
    stt_ca: Optional[int] = Query(
        default=None,
        ge=1,
        le=1000,
        description="Lọc lịch thi theo số thứ tự ca thi.",
    ),
    ngay_thi: Optional[date] = Query(
        default=None,
        description="Lọc lịch thi theo ngày thi (YYYY-MM-DD).",
    ),
    q: Optional[str] = Query(
        default=None,
        max_length=100,
        description="Tìm kiếm theo mã/tên môn học hoặc mã/tên phòng thi/tòa nhà.",
    ),
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=500, ge=1, le=500),
    db: Session = Depends(get_db),
    _admin: NguoiDung = Depends(require_admin),
):
    """Trả về danh sách lịch thi chi tiết toàn trường cho Admin, hỗ trợ lọc theo môn và phòng (UC10)."""
    exam = db.query(KyThi).filter(KyThi.id == exam_id).first()
    if exam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy kỳ thi với id={exam_id}.",
        )

    query = (
        db.query(LichThi, CaThi, MonHoc, PhongThi)
        .join(CaThi, LichThi.ca_thi_id == CaThi.id)
        .join(MonHoc, LichThi.mon_hoc_id == MonHoc.id)
        .join(PhongThi, LichThi.phong_thi_id == PhongThi.id)
        .filter(CaThi.ky_thi_id == exam_id)
    )

    if mon_hoc_id is not None:
        query = query.filter(LichThi.mon_hoc_id == mon_hoc_id)
    if ma_mon is not None and ma_mon.strip():
        query = query.filter(func.lower(MonHoc.ma_mon) == ma_mon.strip().lower())
    if phong_thi_id is not None:
        query = query.filter(LichThi.phong_thi_id == phong_thi_id)
    if ma_phong is not None and ma_phong.strip():
        query = query.filter(func.lower(PhongThi.ma_phong) == ma_phong.strip().lower())
    if stt_ca is not None:
        query = query.filter(CaThi.stt_ca == stt_ca)
    if ngay_thi is not None:
        query = query.filter(CaThi.ngay_thi == ngay_thi)
    if q is not None and q.strip():
        pattern = f"%{_escape_like(q.strip())}%"
        query = query.filter(
            or_(
                MonHoc.ma_mon.ilike(pattern, escape="\\"),
                MonHoc.ten_mon.ilike(pattern, escape="\\"),
                PhongThi.ma_phong.ilike(pattern, escape="\\"),
                PhongThi.ten_phong.ilike(pattern, escape="\\"),
                PhongThi.toa_nha.ilike(pattern, escape="\\"),
            )
        )

    total_items = query.count()
    rows = (
        query.order_by(
            CaThi.ngay_thi.asc(),
            CaThi.gio_bat_dau.asc(),
            CaThi.stt_ca.asc(),
            PhongThi.ma_phong.asc(),
            MonHoc.ma_mon.asc(),
            LichThi.id.asc(),
        )
        .offset(skip)
        .limit(limit)
        .all()
    )

    items = [
        ExamScheduleItemOut(
            lich_thi_id=lich.id,
            ca_thi_id=ca.id,
            stt_ca=ca.stt_ca,
            ngay_thi=ca.ngay_thi,
            gio_bat_dau=ca.gio_bat_dau,
            gio_ket_thuc=ca.gio_ket_thuc,
            thuat_toan=ca.thuat_toan,
            mon_hoc_id=mon.id,
            ma_mon=mon.ma_mon,
            ten_mon=mon.ten_mon,
            thoi_luong_phut=mon.thoi_luong_phut,
            phong_thi_id=phong.id,
            ma_phong=phong.ma_phong,
            ten_phong=phong.ten_phong,
            toa_nha=phong.toa_nha,
            suc_chua=phong.suc_chua,
            so_luong_sv=lich.so_luong_sv,
            ghi_chu=lich.ghi_chu,
        )
        for lich, ca, mon, phong in rows
    ]

    return ExamScheduleListResponse(
        ky_thi_id=exam.id,
        ma_ky_thi=exam.ma_ky_thi,
        ten_ky_thi=exam.ten_ky_thi,
        trang_thai=exam.trang_thai,
        total_items=total_items,
        items=items,
    )


@router.post("/{exam_id}/schedule", response_model=ScheduleRunResponse)
def trigger_exam_schedule(
    exam_id: int = Path(
        ...,
        ge=1,
        le=MAX_PG_BIGINT,
        description="ID kỳ thi cần chạy xếp lịch tự động.",
    ),
    payload: ScheduleRunRequest = Body(default_factory=ScheduleRunRequest),
    db: Session = Depends(get_db),
    _admin: NguoiDung = Depends(require_admin),
):
    """Kích hoạt xếp lịch tự động cho kỳ thi (DSatur / Welsh-Powell + FFD/Overflow + Verifier).

    Yêu cầu quyền `admin` thông qua dependency `require_admin`.
    """
    try:
        return run_exam_schedule(db, exam_id, algorithm=payload.algorithm)
    except ExamNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except (SchedulingBusinessError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.get("/{exam_id}/graph", response_model=ExamGraphResponse)
def get_exam_conflict_graph(
    exam_id: int = Path(
        ...,
        ge=1,
        le=MAX_PG_BIGINT,
        description="ID kỳ thi cần lấy đồ thị xung đột cấu trúc Cytoscape.js.",
    ),
    db: Session = Depends(get_db),
    _admin: NguoiDung = Depends(require_admin),
):
    """Trả về đồ thị xung đột G=(V,E,W) cấu trúc Cytoscape.js gồm nodes (kèm ca/màu/phòng) và edges (UC09)."""
    try:
        return get_exam_conflict_graph_payload(db, exam_id)
    except ExamNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.post("/{exam_id}/schedule/compare", response_model=ScheduleBenchmarkResponse)
def compare_exam_schedule_algorithms(
    exam_id: int = Path(
        ...,
        ge=1,
        le=MAX_PG_BIGINT,
        description="ID kỳ thi cần chạy đối chứng thuật toán DSatur vs Welsh-Powell.",
    ),
    db: Session = Depends(get_db),
    _admin: NguoiDung = Depends(require_admin),
):
    """Chạy đối chứng đồng thời DSatur và Welsh-Powell ở chế độ Dry-Run, đo thời gian & so sánh số ca chi(G) (UC08, UC14)."""
    try:
        return benchmark_exam_algorithms(db, exam_id)
    except ExamNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except (SchedulingBusinessError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

