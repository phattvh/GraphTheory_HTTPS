"""Schedule router:
- POST /api/v1/exams/{exam_id}/schedule         (UC08 - Ngày 8, TV3)
- GET  /api/v1/exams/{exam_id}/schedule         (UC10 - Ngày 9, TV4; UC11 - Ngày 11, TV3)
- GET  /api/v1/exams/{exam_id}/export/lich_thi  (UC12 - Ngày 13, TV3)
- GET  /api/v1/exams/{exam_id}/graph            (UC09 - Ngày 10, TV3)
- POST /api/v1/exams/{exam_id}/schedule/compare (UC08, UC14 - Ngày 11, TV1)
- GET  /api/v1/exams/{exam_id}/stats            (UC13, UC14 - Ngày 12, TV3)

Tham chiếu: docs/03. Architecture and algorithms.md, docs/05. Flow diagrams.md, docs/06. Security and authorization.md
"""

import csv
from datetime import date
import io
import re
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, Response, status
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import get_current_user, require_admin
from backend.models import (
    CaThi,
    DangKyThi,
    KyThi,
    LichThi,
    MonHoc,
    NguoiDung,
    PhongThi,
    SinhVien,
)
from backend.schemas.master_data import MAX_PG_BIGINT
from backend.schemas.schedule import (
    ExamGraphResponse,
    ExamScheduleItemOut,
    ExamScheduleListResponse,
    ExamStatsResponse,
    ScheduleBenchmarkResponse,
    ScheduleRunRequest,
    ScheduleRunResponse,
)
from backend.services.import_service import sanitize_export_row
from backend.services.scheduler_service import (
    ExamNotFoundError,
    SchedulingBusinessError,
    benchmark_exam_algorithms,
    get_exam_conflict_graph_payload,
    get_exam_stats_payload,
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
    current_user: NguoiDung = Depends(get_current_user),
):
    """Trả về lịch thi chi tiết theo vai trò (UC10 cho Admin, UC11 cho Sinh viên chống IDOR).

    - `admin`: xem toàn bộ lịch thi của kỳ thi (mọi trạng thái), hỗ trợ lọc môn/phòng/ca/ngày.
    - `sinh_vien`: chỉ được xem khi `ky_thi.trang_thai == 'cong_bo'` và chỉ trả về các môn
      sinh viên đó đã đăng ký dựa trên `mssv` gắn với tài khoản JWT hiện tại.
    """
    exam = db.query(KyThi).filter(KyThi.id == exam_id).first()
    if exam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy kỳ thi với id={exam_id}.",
        )

    is_student = current_user.vai_tro != "admin"
    student_mssv: Optional[str] = None
    if is_student:
        if exam.trang_thai != "cong_bo":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Kỳ thi chưa được công bố.",
            )
        student_mssv = (current_user.mssv or "").strip()
        if not student_mssv:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tài khoản sinh viên chưa được liên kết MSSV.",
            )

    query = (
        db.query(LichThi, CaThi, MonHoc, PhongThi)
        .join(CaThi, LichThi.ca_thi_id == CaThi.id)
        .join(MonHoc, LichThi.mon_hoc_id == MonHoc.id)
        .join(PhongThi, LichThi.phong_thi_id == PhongThi.id)
        .filter(CaThi.ky_thi_id == exam_id)
    )

    if is_student:
        query = (
            query.join(
                DangKyThi,
                and_(
                    DangKyThi.ky_thi_id == exam_id,
                    DangKyThi.mon_hoc_id == LichThi.mon_hoc_id,
                ),
            )
            .join(SinhVien, DangKyThi.sinh_vien_id == SinhVien.id)
            .filter(SinhVien.mssv == student_mssv)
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
    exam = db.query(KyThi).filter(KyThi.id == exam_id).first()
    if exam is not None and exam.trang_thai == "cong_bo":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Kỳ thi đang ở trạng thái Công bố. Vui lòng Hủy công bố về 'Đã xếp lịch' trước khi chạy xếp lịch lại.",
        )
    try:
        result = run_exam_schedule(db, exam_id, algorithm=payload.algorithm)
        from backend.services.audit_service import record_audit_log
        from backend.services.cache_service import invalidate_exam_cache

        invalidate_exam_cache(exam_id)
        record_audit_log(
            db,
            actor=_admin,
            action="SCHEDULE_RUN",
            target_entity="ky_thi",
            target_id=exam_id,
            summary=f"Chạy xếp lịch tự động ({payload.algorithm}) cho kỳ thi #{exam_id}.",
            commit=True,
        )
        return result
    except ExamNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except (SchedulingBusinessError, ValueError) as exc:
        raise HTTPException(
            status_code=422,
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
    from backend.services.cache_service import (
        get_cached_exam_payload,
        set_cached_exam_payload,
    )

    cached = get_cached_exam_payload(db, "graph", exam_id)
    if cached is not None:
        return cached
    try:
        payload = get_exam_conflict_graph_payload(db, exam_id)
        set_cached_exam_payload(db, "graph", exam_id, payload)
        return payload
    except ExamNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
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
            status_code=422,
            detail=str(exc),
        ) from exc


@router.get("/{exam_id}/stats", response_model=ExamStatsResponse)
def get_exam_stats(
    exam_id: int = Path(
        ...,
        ge=1,
        le=MAX_PG_BIGINT,
        description="ID kỳ thi cần lấy thống kê KPI & dữ liệu biểu đồ phân tích.",
    ),
    top_n: int = Query(
        default=5,
        ge=1,
        le=20,
        description="Số lượng môn có bậc đỉnh deg(v) cao nhất cần trả về (mặc định Top 5).",
    ),
    db: Session = Depends(get_db),
    _admin: NguoiDung = Depends(require_admin),
):
    """Trả về số liệu tổng hợp KPI & dữ liệu cho các biểu đồ phân tích Chart.js (UC13, UC14 - TV3 Ngày 12)."""
    from backend.services.cache_service import (
        get_cached_exam_payload,
        set_cached_exam_payload,
    )

    extra_key = f"top={top_n}"
    cached = get_cached_exam_payload(db, "stats", exam_id, extra_key=extra_key)
    if cached is not None:
        return cached
    try:
        payload = get_exam_stats_payload(db, exam_id, top_n=top_n)
        set_cached_exam_payload(db, "stats", exam_id, payload, extra_key=extra_key)
        return payload
    except ExamNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc


def _safe_csv_filename_part(value: str, fallback: str = "all") -> str:
    """Chuẩn hóa thành phần tên tệp CSV chỉ gồm ký tự ASCII an toàn cho header Content-Disposition."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", (value or "").strip()).strip("_")
    return cleaned[:50] or fallback


@router.get("/{exam_id}/export/lich_thi")
def export_exam_schedule_csv(
    exam_id: int = Path(
        ...,
        ge=1,
        le=MAX_PG_BIGINT,
        description="ID kỳ thi cần xuất file CSV lịch thi (UTF-8 BOM).",
    ),
    mon_hoc_id: Optional[int] = Query(default=None, ge=1, le=MAX_PG_BIGINT),
    ma_mon: Optional[str] = Query(default=None, max_length=20),
    phong_thi_id: Optional[int] = Query(default=None, ge=1, le=MAX_PG_BIGINT),
    ma_phong: Optional[str] = Query(default=None, max_length=50),
    stt_ca: Optional[int] = Query(default=None, ge=1, le=1000),
    ngay_thi: Optional[date] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=100),
    file_format: str = Query(
        default="csv",
        alias="format",
        pattern="^(csv|xlsx)$",
        description="Định dạng xuất: 'csv' (UTF-8 BOM) hoặc 'xlsx' (Excel Times New Roman).",
    ),
    db: Session = Depends(get_db),
    current_user: NguoiDung = Depends(get_current_user),
):
    """Xuất lịch thi định dạng CSV (UTF-8 BOM) hoặc Excel (.xlsx, Times New Roman) (UC12).

    - `sinh_vien`: bắt buộc `ky_thi.trang_thai == 'cong_bo'`, lấy `mssv` trực tiếp từ JWT
      (chống IDOR) và chỉ xuất các môn sinh viên đó đã đăng ký.
    - `admin`: xuất toàn bộ lịch thi của kỳ thi (hỗ trợ bộ lọc tùy chọn).
    - Toàn bộ ô dữ liệu được vô hiệu hóa Formula Injection (`=`, `+`, `-`, `@`).
    """
    exam = db.query(KyThi).filter(KyThi.id == exam_id).first()
    if exam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy kỳ thi với id={exam_id}.",
        )

    is_student = current_user.vai_tro != "admin"
    student_mssv: Optional[str] = None
    if is_student:
        if exam.trang_thai != "cong_bo":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Kỳ thi chưa được công bố.",
            )
        student_mssv = (current_user.mssv or "").strip()
        if not student_mssv:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tài khoản sinh viên chưa được liên kết MSSV.",
            )

    query = (
        db.query(LichThi, CaThi, MonHoc, PhongThi)
        .join(CaThi, LichThi.ca_thi_id == CaThi.id)
        .join(MonHoc, LichThi.mon_hoc_id == MonHoc.id)
        .join(PhongThi, LichThi.phong_thi_id == PhongThi.id)
        .filter(CaThi.ky_thi_id == exam_id)
    )

    if is_student:
        query = (
            query.join(
                DangKyThi,
                and_(
                    DangKyThi.ky_thi_id == exam_id,
                    DangKyThi.mon_hoc_id == LichThi.mon_hoc_id,
                ),
            )
            .join(SinhVien, DangKyThi.sinh_vien_id == SinhVien.id)
            .filter(SinhVien.mssv == student_mssv)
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

    rows = query.order_by(
        CaThi.ngay_thi.asc(),
        CaThi.gio_bat_dau.asc(),
        CaThi.stt_ca.asc(),
        PhongThi.ma_phong.asc(),
        MonHoc.ma_mon.asc(),
        LichThi.id.asc(),
    ).all()

    headers = [
        "STT",
        "Mã kỳ thi",
        "Mã môn",
        "Tên môn",
        "Ca thi",
        "Ngày thi",
        "Giờ bắt đầu",
        "Giờ kết thúc",
        "Mã phòng",
        "Sĩ số phòng",
        "Ghi chú",
    ]
    sanitized_rows = []
    for idx, (lich, ca, mon, phong) in enumerate(rows, start=1):
        exam_date_text = (
            ca.ngay_thi.strftime("%d/%m/%Y")
            if ca.ngay_thi and file_format == "xlsx"
            else (ca.ngay_thi.isoformat() if ca.ngay_thi else "")
        )
        raw_row = [
            idx,
            exam.ma_ky_thi,
            mon.ma_mon,
            mon.ten_mon,
            f"Ca {ca.stt_ca}",
            exam_date_text,
            ca.gio_bat_dau.strftime("%H:%M") if ca.gio_bat_dau else "",
            ca.gio_ket_thuc.strftime("%H:%M") if ca.gio_ket_thuc else "",
            phong.ma_phong,
            lich.so_luong_sv,
            lich.ghi_chu or "",
        ]
        sanitized_rows.append(sanitize_export_row(raw_row))

    safe_exam = _safe_csv_filename_part(exam.ma_ky_thi, fallback=f"exam_{exam.id}")
    safe_scope = _safe_csv_filename_part(student_mssv, fallback="sv") if is_student else "all"

    if file_format == "xlsx":
        from backend.services.excel_style import build_styled_xlsx_bytes

        doc_title = "LỊCH THI CÁ NHÂN" if is_student else "LỊCH THI TOÀN TRƯỜNG"
        subtitle_parts = [exam.ten_ky_thi]
        if is_student:
            ho_ten = (current_user.ho_ten or "").strip()
            sv_label = f"{ho_ten} | MSSV: {student_mssv}" if ho_ten else f"MSSV: {student_mssv}"
            subtitle_parts.append(f"Sinh viên: {sv_label}")

        xlsx_bytes = build_styled_xlsx_bytes(
            headers,
            sanitized_rows,
            sheet_title="Lịch thi",
            title=doc_title,
            subtitle=" — ".join(subtitle_parts),
        )
        filename = f"lich_thi_{safe_exam}_{safe_scope}.xlsx"
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(headers)
    writer.writerows(sanitized_rows)

    csv_bytes = buf.getvalue().encode("utf-8-sig")
    filename = f"lich_thi_{safe_exam}_{safe_scope}.csv"

    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


