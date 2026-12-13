"""API Routers cho Quản lý Dữ liệu Danh mục & Đăng ký thi (TV2 - UC02 đến UC06).

Bao gồm:
- Ngày 4: Kỳ thi (/api/v1/ky-thi - UC02) & Môn học (/api/v1/mon-hoc - UC04)
- Ngày 5: Sinh viên (/api/v1/sinh-vien - UC03) & Phòng thi (/api/v1/phong-thi - UC06)
- Ngày 6: Đăng ký thi (/api/v1/dang-ky-thi & /api/v1/ky-thi/{ky_thi_id}/dang-ky-thi - UC05)

Tham chiếu: docs/04. Database design.md, docs/06. Security and authorization.md,
          docs/08. Implementation plan.md, docs/09. Project structure.md
"""

from typing import Annotated, Any, List, Optional, Type, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, contains_eager

from backend.core.database import get_db
from backend.core.security import get_current_user, get_password_hash, require_admin
from backend.models.models import CaThi, DangKyThi, KyThi, LichThi, MonHoc, NguoiDung, PhongThi, SinhVien
from backend.schemas.master_data import (
    BulkDeleteFailedItem,
    BulkDeleteOut,
    BulkDeleteRequest,
    DangKyThiCreate,
    DangKyThiDetailOut,
    EXAM_STATUS_TRANSITIONS,
    ExamStatus,
    ExamStatusUpdate,
    KyThiCreate,
    KyThiOut,
    KyThiUpdate,
    MAX_PG_BIGINT,
    MonHocCreate,
    MonHocOut,
    MonHocUpdate,
    PhongThiCreate,
    PhongThiOut,
    PhongThiUpdate,
    ResetPasswordOut,
    SinhVienCreate,
    SinhVienOut,
    SinhVienUpdate,
)

router = APIRouter(prefix="/api/v1")

ModelT = TypeVar("ModelT")
PositiveBigIntId = Annotated[int, Path(..., gt=0, le=MAX_PG_BIGINT)]
PositiveBigIntQuery = Annotated[int, Query(gt=0, le=MAX_PG_BIGINT)]
SkipParam = Annotated[int, Query(ge=0, le=100_000)]
LimitParam = Annotated[int, Query(ge=1, le=500)]


def _escape_like(keyword: str) -> str:
    """Escape ký tự wildcard SQL LIKE để tìm kiếm theo đúng chuỗi người dùng nhập."""
    return keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _apply_text_search(query: Any, q: Optional[str], *columns: Any) -> Any:
    """Áp dụng bộ lọc ILIKE không phân biệt hoa thường trên nhiều cột nếu có từ khóa."""
    if q is not None and q.strip():
        pattern = f"%{_escape_like(q.strip())}%"
        query = query.filter(or_(*(col.ilike(pattern, escape="\\") for col in columns)))
    return query


def _get_or_404(
    db: Session, model: Type[ModelT], record_id: int, not_found_detail: str
) -> ModelT:
    """Lấy bản ghi theo khóa chính id hoặc trả về 404 Not Found."""
    record = db.query(model).filter(model.id == record_id).first()
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=not_found_detail,
        )
    return record


def _ensure_unique_value(
    db: Session, model: Type[Any], column: Any, value: Any, conflict_detail: str
) -> None:
    """Kiểm tra trùng mã nghiệp vụ trước khi chèn bản ghi mới."""
    exists = db.query(model.id).filter(column == value).first()
    if exists is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=conflict_detail,
        )


def _commit_or_409(db: Session, conflict_detail: str) -> None:
    """Commit giao dịch CSDL, rollback và trả 409 nếu đụng ràng buộc toàn vẹn."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=conflict_detail,
        )
    from backend.services.cache_service import invalidate_exam_cache

    invalidate_exam_cache()


_AUDIT_ENTITY_META: dict[Type[Any], tuple[str, str, Any]] = {
    KyThi: ("ky_thi", "kỳ thi", lambda r: f"{r.ma_ky_thi} ({r.ten_ky_thi})"),
    MonHoc: ("mon_hoc", "học phần", lambda r: f"{r.ma_mon} ({r.ten_mon})"),
    SinhVien: ("sinh_vien", "sinh viên", lambda r: f"{r.mssv} ({r.ho_ten})"),
    PhongThi: ("phong_thi", "phòng thi", lambda r: f"{r.ma_phong} ({r.ten_phong})"),
    DangKyThi: ("dang_ky_thi", "đăng ký thi", lambda r: f"#{r.id}"),
}


def _record_crud_audit(
    db: Session,
    model: Type[Any],
    actor: Optional[NguoiDung],
    action: str,
    target_id: Any,
    summary: str,
) -> None:
    """Ghi nhật ký thao tác CRUD vào bảng audit_log nếu có thông tin người thao tác."""
    if actor is None:
        return
    meta = _AUDIT_ENTITY_META.get(model)
    entity_name = meta[0] if meta else model.__tablename__
    from backend.services.audit_service import record_audit_log

    record_audit_log(
        db,
        actor=actor,
        action=action,
        target_entity=entity_name,
        target_id=target_id,
        summary=summary,
    )


def _create_unique_record(
    db: Session,
    model: Type[ModelT],
    payload: Any,
    unique_column: Any,
    unique_value: Any,
    conflict_detail: str,
    actor: Optional[NguoiDung] = None,
) -> ModelT:
    """Kiểm tra trùng khóa duy nhất, chèn bản ghi mới, ghi audit log và trả về đối tượng ORM đã làm mới."""
    _ensure_unique_value(db, model, unique_column, unique_value, conflict_detail)
    record = model(**payload.model_dump())
    db.add(record)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=conflict_detail,
        )
    meta = _AUDIT_ENTITY_META.get(model)
    noun = meta[1] if meta else model.__tablename__
    label = meta[2](record) if meta else str(record.id)
    _record_crud_audit(
        db,
        model,
        actor,
        "CRUD_CREATE",
        record.id,
        f"Thêm mới {noun} {label}.",
    )
    _commit_or_409(db, conflict_detail)
    db.refresh(record)
    return record


def _update_record(
    db: Session,
    model: Type[ModelT],
    record_id: int,
    not_found_detail: str,
    payload: Any,
    conflict_detail: str,
    actor: Optional[NguoiDung] = None,
) -> ModelT:
    """Cập nhật từng phần bản ghi theo payload (exclude_unset=True) và ghi audit log."""
    record = _get_or_404(db, model, record_id, not_found_detail)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(record, key, value)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=conflict_detail,
        )
    meta = _AUDIT_ENTITY_META.get(model)
    noun = meta[1] if meta else model.__tablename__
    label = meta[2](record) if meta else str(record.id)
    _record_crud_audit(
        db,
        model,
        actor,
        "CRUD_UPDATE",
        record.id,
        f"Cập nhật {noun} {label}.",
    )
    _commit_or_409(db, conflict_detail)
    db.refresh(record)
    return record


def _delete_record(
    db: Session,
    model: Type[Any],
    record_id: int,
    not_found_detail: str,
    conflict_detail: str,
    actor: Optional[NguoiDung] = None,
) -> Response:
    """Xóa bản ghi theo id, ghi audit log, trả 204 No Content hoặc 409 nếu vướng ràng buộc khóa ngoại."""
    record = _get_or_404(db, model, record_id, not_found_detail)
    meta = _AUDIT_ENTITY_META.get(model)
    noun = meta[1] if meta else model.__tablename__
    label = meta[2](record) if meta else str(record_id)
    db.delete(record)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=conflict_detail,
        )
    _record_crud_audit(
        db,
        model,
        actor,
        "CRUD_DELETE",
        record_id,
        f"Xóa {noun} {label}.",
    )
    _commit_or_409(db, conflict_detail)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _bulk_delete_records(
    db: Session,
    model: Type[Any],
    ids: List[int],
    label_fn: Any,
    not_found_detail: str,
    conflict_detail: str,
    actor: Optional[NguoiDung] = None,
) -> BulkDeleteOut:
    """Xóa từng phần (best-effort) danh sách bản ghi theo ID bằng savepoint và ghi audit log."""
    records = db.query(model).filter(model.id.in_(ids)).all()
    record_by_id = {rec.id: rec for rec in records}

    deleted_ids: List[int] = []
    deleted_labels: List[str] = []
    failed: List[BulkDeleteFailedItem] = []

    for rec_id in ids:
        record = record_by_id.get(rec_id)
        if record is None:
            failed.append(
                BulkDeleteFailedItem(
                    id=rec_id,
                    label=f"ID {rec_id}",
                    reason=not_found_detail,
                )
            )
            continue

        label = str(label_fn(record))
        try:
            with db.begin_nested():
                db.delete(record)
                db.flush()
            deleted_ids.append(rec_id)
            deleted_labels.append(label)
        except IntegrityError:
            failed.append(
                BulkDeleteFailedItem(
                    id=rec_id,
                    label=label,
                    reason=conflict_detail,
                )
            )

    if deleted_ids:
        meta = _AUDIT_ENTITY_META.get(model)
        noun = meta[1] if meta else model.__tablename__
        preview = ", ".join(deleted_labels[:5])
        if len(deleted_labels) > 5:
            preview = f"{preview} (+{len(deleted_labels) - 5} mục khác)"
        _record_crud_audit(
            db,
            model,
            actor,
            "CRUD_BULK_DELETE",
            f"{len(deleted_ids)}_records",
            f"Xóa hàng loạt {len(deleted_ids)} {noun}: {preview}.",
        )
        db.commit()
        from backend.services.cache_service import invalidate_exam_cache

        invalidate_exam_cache()

    return BulkDeleteOut(
        deleted_count=len(deleted_ids),
        deleted_ids=deleted_ids,
        failed=failed,
    )


def _serialize_registration(reg: DangKyThi) -> DangKyThiDetailOut:
    """Chuyển ORM DangKyThi kèm quan hệ JOIN thành schema DangKyThiDetailOut."""
    return DangKyThiDetailOut(
        id=reg.id,
        ky_thi_id=reg.ky_thi_id,
        sinh_vien_id=reg.sinh_vien_id,
        mon_hoc_id=reg.mon_hoc_id,
        created_at=reg.created_at,
        ma_ky_thi=reg.ky_thi.ma_ky_thi if reg.ky_thi else None,
        ten_ky_thi=reg.ky_thi.ten_ky_thi if reg.ky_thi else None,
        mssv=reg.sinh_vien.mssv if reg.sinh_vien else None,
        ho_ten=reg.sinh_vien.ho_ten if reg.sinh_vien else None,
        lop_sinh_hoat=reg.sinh_vien.lop_sinh_hoat if reg.sinh_vien else None,
        ma_mon=reg.mon_hoc.ma_mon if reg.mon_hoc else None,
        ten_mon=reg.mon_hoc.ten_mon if reg.mon_hoc else None,
    )


def _query_registrations(
    db: Session,
    ky_thi_id: Optional[int],
    mon_hoc_id: Optional[int],
    sinh_vien_id: Optional[int],
    q: Optional[str],
    skip: int,
    limit: int,
    response: Optional[Response] = None,
) -> List[DangKyThiDetailOut]:
    """Truy vấn danh sách đăng ký thi bằng một câu JOIN duy nhất (không phát sinh N+1)."""
    query = (
        db.query(DangKyThi)
        .join(KyThi, DangKyThi.ky_thi_id == KyThi.id)
        .join(SinhVien, DangKyThi.sinh_vien_id == SinhVien.id)
        .join(MonHoc, DangKyThi.mon_hoc_id == MonHoc.id)
        .options(
            contains_eager(DangKyThi.ky_thi),
            contains_eager(DangKyThi.sinh_vien),
            contains_eager(DangKyThi.mon_hoc),
        )
    )
    if ky_thi_id is not None:
        query = query.filter(DangKyThi.ky_thi_id == ky_thi_id)
    if mon_hoc_id is not None:
        query = query.filter(DangKyThi.mon_hoc_id == mon_hoc_id)
    if sinh_vien_id is not None:
        query = query.filter(DangKyThi.sinh_vien_id == sinh_vien_id)
    query = _apply_text_search(
        query,
        q,
        KyThi.ma_ky_thi,
        SinhVien.mssv,
        SinhVien.ho_ten,
        SinhVien.lop_sinh_hoat,
        MonHoc.ma_mon,
        MonHoc.ten_mon,
    )
    if response is not None:
        response.headers["X-Total-Count"] = str(query.count())
    records = (
        query.order_by(MonHoc.ma_mon.asc(), SinhVien.mssv.asc(), DangKyThi.id.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [_serialize_registration(reg) for reg in records]


# ===========================================================================
# 1. QUẢN LÝ KỲ THI — /api/v1/ky-thi (UC02)
# ===========================================================================
@router.get("/ky-thi", response_model=List[KyThiOut], tags=["Kỳ thi (UC02)"])
def list_ky_thi(
    response: Response,
    q: Optional[str] = Query(
        default=None, max_length=100, description="Tìm theo mã hoặc tên kỳ thi"
    ),
    trang_thai: Optional[ExamStatus] = Query(
        default=None, description="Lọc theo trạng thái kỳ thi"
    ),
    skip: SkipParam = 0,
    limit: LimitParam = 100,
    current_user: NguoiDung = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Lấy danh sách kỳ thi (admin xem toàn bộ; sinh_vien chỉ xem kỳ thi cong_bo)."""
    query = db.query(KyThi)
    if current_user.vai_tro != "admin":
        if trang_thai is not None and trang_thai != "cong_bo":
            response.headers["X-Total-Count"] = "0"
            return []
        query = query.filter(KyThi.trang_thai == "cong_bo")
    elif trang_thai is not None:
        query = query.filter(KyThi.trang_thai == trang_thai)
    query = _apply_text_search(query, q, KyThi.ma_ky_thi, KyThi.ten_ky_thi)
    response.headers["X-Total-Count"] = str(query.count())
    return query.order_by(KyThi.id.desc()).offset(skip).limit(limit).all()


@router.get("/ky-thi/{ky_thi_id}", response_model=KyThiOut, tags=["Kỳ thi (UC02)"])
def get_ky_thi(
    ky_thi_id: PositiveBigIntId,
    current_user: NguoiDung = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Lấy chi tiết một kỳ thi theo ID (sinh_vien chỉ được xem kỳ thi cong_bo)."""
    exam = _get_or_404(db, KyThi, ky_thi_id, "Không tìm thấy kỳ thi.")
    if current_user.vai_tro != "admin" and exam.trang_thai != "cong_bo":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Kỳ thi chưa được công bố.",
        )
    return exam


@router.post(
    "/ky-thi",
    response_model=KyThiOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Kỳ thi (UC02)"],
)
def create_ky_thi(
    payload: KyThiCreate,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Tạo mới một kỳ thi (chỉ admin)."""
    return _create_unique_record(
        db,
        KyThi,
        payload,
        KyThi.ma_ky_thi,
        payload.ma_ky_thi,
        f"Mã kỳ thi '{payload.ma_ky_thi}' đã tồn tại.",
        actor=_admin,
    )


def _validate_exam_lifecycle_transition(current_status: str, next_status: str) -> None:
    """Bảo đảm chuyển trạng thái kỳ thi tuân thủ vòng đời: khoi_tao -> da_xep_lich -> cong_bo."""
    allowed_next = EXAM_STATUS_TRANSITIONS.get(current_status, frozenset())
    if next_status not in allowed_next:
        if current_status == "khoi_tao" and next_status == "cong_bo":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Không thể công bố kỳ thi khi chưa xếp lịch. Vui lòng chạy xếp lịch tự động trước.",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Không thể chuyển trạng thái kỳ thi từ '{current_status}' sang '{next_status}'. "
                f"Vòng đời hợp lệ: khoi_tao -> da_xep_lich -> cong_bo."
            ),
        )


def _validate_exam_schedule_dates(
    db: Session,
    ky_thi_id: int,
    effective_start: Any,
    effective_end: Any,
) -> None:
    """Chặn thu hẹp khoảng ngày kỳ thi nếu đã tồn tại ca thi nằm ngoài khung ngày mới."""
    out_of_range = (
        db.query(CaThi.stt_ca, CaThi.ngay_thi)
        .filter(
            CaThi.ky_thi_id == ky_thi_id,
            or_(CaThi.ngay_thi < effective_start, CaThi.ngay_thi > effective_end),
        )
        .first()
    )
    if out_of_range is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Không thể cập nhật khoảng ngày mới ({effective_start}..{effective_end}) "
                f"vì Ca {out_of_range.stt_ca} đã xếp vào ngày {out_of_range.ngay_thi}."
            ),
        )


def _clear_exam_schedule_if_reset_to_init(
    db: Session,
    exam_id: int,
    prev_status: str,
    next_status: Optional[str],
) -> bool:
    """Xóa toàn bộ lich_thi và ca_thi khi đưa kỳ thi về trạng thái khoi_tao (an toàn cả Postgres & SQLite)."""
    if next_status == "khoi_tao" and prev_status != "khoi_tao":
        ca_ids_subq = db.query(CaThi.id).filter(CaThi.ky_thi_id == exam_id)
        db.query(LichThi).filter(LichThi.ca_thi_id.in_(ca_ids_subq)).delete(
            synchronize_session=False
        )
        db.query(CaThi).filter(CaThi.ky_thi_id == exam_id).delete(synchronize_session=False)
        return True
    return False


@router.put("/ky-thi/{ky_thi_id}", response_model=KyThiOut, tags=["Kỳ thi (UC02)"])
def update_ky_thi(
    ky_thi_id: PositiveBigIntId,
    payload: KyThiUpdate,
    admin_user: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Cập nhật thông tin kỳ thi và kiểm tra vòng đời trạng thái / khung ngày (chỉ admin)."""
    from backend.services.audit_service import record_audit_log

    exam = _get_or_404(db, KyThi, ky_thi_id, "Không tìm thấy kỳ thi.")
    prev_status = exam.trang_thai
    update_data = payload.model_dump(exclude_unset=True)

    # Khóa chỉnh sửa thông tin kỳ thi khi đang ở trạng thái Công bố (chỉ cho phép Hủy công bố về da_xep_lich)
    if prev_status == "cong_bo":
        non_status_fields = set(update_data.keys()) - {"trang_thai"}
        target_status = update_data.get("trang_thai")
        if non_status_fields or (target_status is not None and target_status != "da_xep_lich"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Kỳ thi đang ở trạng thái Công bố. Vui lòng Hủy công bố về 'Đã xếp lịch' trước khi chỉnh sửa.",
            )

    # Đối chiếu chéo với ngày hiện có trong DB khi chỉ cập nhật một đầu ngày
    effective_start = update_data.get("ngay_bat_dau", exam.ngay_bat_dau)
    effective_end = update_data.get("ngay_ket_thuc", exam.ngay_ket_thuc)
    if effective_end < effective_start:
        raise HTTPException(
            status_code=422,
            detail="Ngày kết thúc phải lớn hơn hoặc bằng ngày bắt đầu.",
        )

    resetting_to_init = update_data.get("trang_thai") == "khoi_tao" and prev_status != "khoi_tao"

    if not resetting_to_init and ("ngay_bat_dau" in update_data or "ngay_ket_thuc" in update_data):
        _validate_exam_schedule_dates(db, exam.id, effective_start, effective_end)

    if "trang_thai" in update_data:
        _validate_exam_lifecycle_transition(exam.trang_thai, update_data["trang_thai"])

    for key, value in update_data.items():
        setattr(exam, key, value)

    _clear_exam_schedule_if_reset_to_init(db, exam.id, prev_status, update_data.get("trang_thai"))

    logged_lifecycle = False
    if "trang_thai" in update_data and update_data["trang_thai"] != prev_status:
        new_st = update_data["trang_thai"]
        if new_st == "cong_bo":
            record_audit_log(
                db,
                actor=admin_user,
                action="EXAM_PUBLISH",
                target_entity="ky_thi",
                target_id=exam.id,
                summary=f"Công bố kỳ thi {exam.ma_ky_thi} ({exam.ten_ky_thi}).",
            )
            logged_lifecycle = True
        elif prev_status == "cong_bo" and new_st == "da_xep_lich":
            record_audit_log(
                db,
                actor=admin_user,
                action="EXAM_UNPUBLISH",
                target_entity="ky_thi",
                target_id=exam.id,
                summary=f"Hủy công bố kỳ thi {exam.ma_ky_thi} ({exam.ten_ky_thi}) về Đã xếp lịch.",
            )
            logged_lifecycle = True
    if not logged_lifecycle and update_data:
        _record_crud_audit(
            db,
            KyThi,
            admin_user,
            "CRUD_UPDATE",
            exam.id,
            f"Cập nhật kỳ thi {exam.ma_ky_thi} ({exam.ten_ky_thi}).",
        )

    _commit_or_409(db, "Cập nhật kỳ thi thất bại do xung đột dữ liệu.")
    db.refresh(exam)
    return exam


@router.patch("/ky-thi/{ky_thi_id}/trang-thai", response_model=KyThiOut, tags=["Kỳ thi (UC02)"])
def update_ky_thi_lifecycle_status(
    ky_thi_id: PositiveBigIntId,
    payload: ExamStatusUpdate,
    admin_user: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Chuyển trạng thái vòng đời kỳ thi: khoi_tao -> da_xep_lich <-> cong_bo (chỉ admin)."""
    from backend.services.audit_service import record_audit_log

    exam = _get_or_404(db, KyThi, ky_thi_id, "Không tìm thấy kỳ thi.")
    prev_status = exam.trang_thai
    _validate_exam_lifecycle_transition(prev_status, payload.trang_thai)
    exam.trang_thai = payload.trang_thai
    _clear_exam_schedule_if_reset_to_init(db, exam.id, prev_status, payload.trang_thai)

    if payload.trang_thai == "cong_bo" and prev_status != "cong_bo":
        record_audit_log(
            db,
            actor=admin_user,
            action="EXAM_PUBLISH",
            target_entity="ky_thi",
            target_id=exam.id,
            summary=f"Công bố kỳ thi {exam.ma_ky_thi} ({exam.ten_ky_thi}).",
        )
    elif prev_status == "cong_bo" and payload.trang_thai == "da_xep_lich":
        record_audit_log(
            db,
            actor=admin_user,
            action="EXAM_UNPUBLISH",
            target_entity="ky_thi",
            target_id=exam.id,
            summary=f"Hủy công bố kỳ thi {exam.ma_ky_thi} ({exam.ten_ky_thi}) về Đã xếp lịch.",
        )

    _commit_or_409(db, "Cập nhật trạng thái kỳ thi thất bại.")
    db.refresh(exam)
    return exam


@router.delete(
    "/ky-thi/{ky_thi_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Kỳ thi (UC02)"],
)
def delete_ky_thi(
    ky_thi_id: PositiveBigIntId,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Xóa kỳ thi (chỉ admin; chặn nếu kỳ thi đang Công bố; CASCADE dọn sạch dang_ky_thi, ca_thi, lich_thi)."""
    exam = _get_or_404(db, KyThi, ky_thi_id, "Không tìm thấy kỳ thi.")
    if exam.trang_thai == "cong_bo":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Kỳ thi đang ở trạng thái Công bố. Vui lòng Hủy công bố trước khi xóa kỳ thi.",
        )
    return _delete_record(
        db,
        KyThi,
        ky_thi_id,
        "Không tìm thấy kỳ thi.",
        "Không thể xóa kỳ thi do ràng buộc dữ liệu liên quan.",
        actor=_admin,
    )


@router.post(
    "/ky-thi/bulk-delete",
    response_model=BulkDeleteOut,
    tags=["Kỳ thi (UC02)"],
)
def bulk_delete_ky_thi(
    payload: BulkDeleteRequest,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Xóa hàng loạt kỳ thi theo danh sách ID (chỉ admin; xóa từng phần)."""
    return _bulk_delete_records(
        db,
        KyThi,
        payload.ids,
        lambda r: r.ma_ky_thi,
        "Không tìm thấy kỳ thi.",
        "Không thể xóa kỳ thi do ràng buộc dữ liệu liên quan.",
        actor=_admin,
    )


# ===========================================================================
# 2. QUẢN LÝ MÔN HỌC / HỌC PHẦN — /api/v1/mon-hoc (UC04)
# ===========================================================================
@router.get("/mon-hoc", response_model=List[MonHocOut], tags=["Môn học (UC04)"])
def list_mon_hoc(
    response: Response,
    q: Optional[str] = Query(
        default=None, max_length=100, description="Tìm theo mã môn hoặc tên môn"
    ),
    skip: SkipParam = 0,
    limit: LimitParam = 100,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Lấy danh sách môn học (chỉ admin)."""
    query = _apply_text_search(db.query(MonHoc), q, MonHoc.ma_mon, MonHoc.ten_mon)
    response.headers["X-Total-Count"] = str(query.count())
    return (
        query.order_by(MonHoc.ma_mon.asc(), MonHoc.id.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/mon-hoc/{mon_hoc_id}", response_model=MonHocOut, tags=["Môn học (UC04)"])
def get_mon_hoc(
    mon_hoc_id: PositiveBigIntId,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Lấy chi tiết một môn học theo ID (chỉ admin)."""
    return _get_or_404(db, MonHoc, mon_hoc_id, "Không tìm thấy môn học.")


@router.post(
    "/mon-hoc",
    response_model=MonHocOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Môn học (UC04)"],
)
def create_mon_hoc(
    payload: MonHocCreate,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Tạo mới một môn học / học phần (chỉ admin)."""
    return _create_unique_record(
        db,
        MonHoc,
        payload,
        MonHoc.ma_mon,
        payload.ma_mon,
        f"Mã môn '{payload.ma_mon}' đã tồn tại.",
        actor=_admin,
    )


@router.put("/mon-hoc/{mon_hoc_id}", response_model=MonHocOut, tags=["Môn học (UC04)"])
def update_mon_hoc(
    mon_hoc_id: PositiveBigIntId,
    payload: MonHocUpdate,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Cập nhật thông tin môn học (chỉ admin)."""
    return _update_record(
        db,
        MonHoc,
        mon_hoc_id,
        "Không tìm thấy môn học.",
        payload,
        "Cập nhật môn học thất bại do xung đột dữ liệu.",
        actor=_admin,
    )


@router.delete(
    "/mon-hoc/{mon_hoc_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Môn học (UC04)"],
)
def delete_mon_hoc(
    mon_hoc_id: PositiveBigIntId,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Xóa môn học theo ID (chỉ admin)."""
    return _delete_record(
        db,
        MonHoc,
        mon_hoc_id,
        "Không tìm thấy môn học.",
        "Không thể xóa môn học do ràng buộc dữ liệu liên quan.",
        actor=_admin,
    )


@router.post(
    "/mon-hoc/bulk-delete",
    response_model=BulkDeleteOut,
    tags=["Môn học (UC04)"],
)
def bulk_delete_mon_hoc(
    payload: BulkDeleteRequest,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Xóa hàng loạt môn học theo danh sách ID (chỉ admin; xóa từng phần)."""
    return _bulk_delete_records(
        db,
        MonHoc,
        payload.ids,
        lambda r: r.ma_mon,
        "Không tìm thấy môn học.",
        "Không thể xóa môn học do ràng buộc dữ liệu liên quan.",
        actor=_admin,
    )


# ===========================================================================
# 3. QUẢN LÝ SINH VIÊN — /api/v1/sinh-vien (UC03 - Ngày 5)
# ===========================================================================
@router.get("/sinh-vien", response_model=List[SinhVienOut], tags=["Sinh viên (UC03)"])
def list_sinh_vien(
    response: Response,
    q: Optional[str] = Query(
        default=None,
        max_length=100,
        description="Tìm theo MSSV, họ tên, email hoặc lớp sinh hoạt",
    ),
    skip: SkipParam = 0,
    limit: LimitParam = 100,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Lấy danh sách sinh viên (chỉ admin)."""
    query = _apply_text_search(
        db.query(SinhVien),
        q,
        SinhVien.mssv,
        SinhVien.ho_ten,
        SinhVien.email,
        SinhVien.lop_sinh_hoat,
    )
    response.headers["X-Total-Count"] = str(query.count())
    return (
        query.order_by(SinhVien.mssv.asc(), SinhVien.id.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get(
    "/sinh-vien/{sinh_vien_id}", response_model=SinhVienOut, tags=["Sinh viên (UC03)"]
)
def get_sinh_vien(
    sinh_vien_id: PositiveBigIntId,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Lấy chi tiết một sinh viên theo ID (chỉ admin)."""
    return _get_or_404(db, SinhVien, sinh_vien_id, "Không tìm thấy sinh viên.")


@router.post(
    "/sinh-vien",
    response_model=SinhVienOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Sinh viên (UC03)"],
)
def create_sinh_vien(
    payload: SinhVienCreate,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Tạo mới một sinh viên (chỉ admin), tùy chọn tự động tạo tài khoản đăng nhập (username = MSSV, mật khẩu = MSSV)."""
    existing = db.query(SinhVien).filter(SinhVien.mssv == payload.mssv).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"MSSV '{payload.mssv}' đã tồn tại.",
        )

    sv_data = payload.model_dump(exclude={"tao_tai_khoan"})
    record = SinhVien(**sv_data)
    db.add(record)
    db.flush()

    if payload.tao_tai_khoan:
        existing_user = (
            db.query(NguoiDung)
            .filter(
                (NguoiDung.ten_dang_nhap == record.mssv)
                | (NguoiDung.mssv == record.mssv)
            )
            .first()
        )
        if existing_user is None:
            db.add(
                NguoiDung(
                    ten_dang_nhap=record.mssv,
                    mat_khau_hash=get_password_hash(record.mssv),
                    vai_tro="sinh_vien",
                    mssv=record.mssv,
                    ho_ten=record.ho_ten,
                    email=record.email,
                )
            )

    _record_crud_audit(
        db,
        SinhVien,
        _admin,
        "CRUD_CREATE",
        record.id,
        f"Thêm mới sinh viên {record.mssv} ({record.ho_ten}).",
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"MSSV '{payload.mssv}' đã tồn tại hoặc xung đột tài khoản.",
        )
    from backend.services.cache_service import invalidate_exam_cache

    invalidate_exam_cache()
    db.refresh(record)
    return record


@router.post(
    "/sinh-vien/{sinh_vien_id}/reset-password",
    response_model=ResetPasswordOut,
    tags=["Sinh viên (UC03)"],
)
def reset_sinh_vien_password(
    sinh_vien_id: PositiveBigIntId,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Đặt lại mật khẩu tài khoản sinh viên về MSSV (tạo tài khoản nếu chưa có, chỉ admin)."""
    sv = _get_or_404(db, SinhVien, sinh_vien_id, "Không tìm thấy sinh viên.")
    user = (
        db.query(NguoiDung)
        .filter((NguoiDung.mssv == sv.mssv) | (NguoiDung.ten_dang_nhap == sv.mssv))
        .first()
    )
    created = False
    if user is None:
        user = NguoiDung(
            ten_dang_nhap=sv.mssv,
            mat_khau_hash=get_password_hash(sv.mssv),
            vai_tro="sinh_vien",
            mssv=sv.mssv,
            ho_ten=sv.ho_ten,
            email=sv.email,
        )
        db.add(user)
        created = True
    else:
        user.mat_khau_hash = get_password_hash(sv.mssv)
        user.ho_ten = sv.ho_ten
        user.email = sv.email
        if not user.mssv:
            user.mssv = sv.mssv

    from backend.services.audit_service import record_audit_log

    record_audit_log(
        db,
        actor=_admin,
        action="PASSWORD_RESET",
        target_entity="sinh_vien",
        target_id=sv.mssv,
        summary=f"Admin đặt lại mật khẩu tài khoản sinh viên {sv.mssv} ({sv.ho_ten}) về MSSV.",
    )
    db.commit()
    msg = (
        f"Đã tạo tài khoản '{user.ten_dang_nhap}' với mật khẩu mặc định là MSSV ({sv.mssv})."
        if created
        else f"Đã đặt lại mật khẩu tài khoản '{user.ten_dang_nhap}' về mặc định ({sv.mssv})."
    )
    return ResetPasswordOut(
        ten_dang_nhap=user.ten_dang_nhap,
        mssv=sv.mssv,
        created=created,
        message=msg,
    )


@router.put(
    "/sinh-vien/{sinh_vien_id}", response_model=SinhVienOut, tags=["Sinh viên (UC03)"]
)
def update_sinh_vien(
    sinh_vien_id: PositiveBigIntId,
    payload: SinhVienUpdate,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Cập nhật thông tin sinh viên (chỉ admin)."""
    return _update_record(
        db,
        SinhVien,
        sinh_vien_id,
        "Không tìm thấy sinh viên.",
        payload,
        "Cập nhật sinh viên thất bại do xung đột dữ liệu.",
        actor=_admin,
    )


@router.delete(
    "/sinh-vien/{sinh_vien_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Sinh viên (UC03)"],
)
def delete_sinh_vien(
    sinh_vien_id: PositiveBigIntId,
    xoa_tai_khoan: bool = Query(
        default=False,
        description="Nếu true, xóa kèm tài khoản đăng nhập (vai_tro='sinh_vien') gắn với MSSV này trong cùng giao dịch.",
    ),
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Xóa sinh viên theo ID (chỉ admin; mặc định trả 409 nếu còn tài khoản gắn MSSV trừ khi xoa_tai_khoan=true)."""
    if xoa_tai_khoan:
        sv = db.query(SinhVien).filter(SinhVien.id == sinh_vien_id).first()
        if not sv:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Không tìm thấy sinh viên.",
            )
        sv_label = f"{sv.mssv} ({sv.ho_ten})"
        try:
            db.query(NguoiDung).filter(
                NguoiDung.mssv == sv.mssv,
                NguoiDung.vai_tro == "sinh_vien",
            ).delete(synchronize_session=False)
            db.delete(sv)
            db.flush()
            _record_crud_audit(
                db,
                SinhVien,
                _admin,
                "CRUD_DELETE",
                sinh_vien_id,
                f"Xóa sinh viên {sv_label} kèm tài khoản đăng nhập.",
            )
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Không thể xóa sinh viên do còn tài khoản hoặc dữ liệu liên quan.",
            )
        from backend.services.cache_service import invalidate_exam_cache

        invalidate_exam_cache()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return _delete_record(
        db,
        SinhVien,
        sinh_vien_id,
        "Không tìm thấy sinh viên.",
        "Không thể xóa sinh viên do còn tài khoản hoặc dữ liệu liên quan.",
        actor=_admin,
    )


@router.post(
    "/sinh-vien/bulk-delete",
    response_model=BulkDeleteOut,
    tags=["Sinh viên (UC03)"],
)
def bulk_delete_sinh_vien(
    payload: BulkDeleteRequest,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Xóa hàng loạt sinh viên theo danh sách ID (chỉ admin; xóa từng phần)."""
    return _bulk_delete_records(
        db,
        SinhVien,
        payload.ids,
        lambda r: r.mssv,
        "Không tìm thấy sinh viên.",
        "Không thể xóa sinh viên do còn tài khoản hoặc dữ liệu liên quan.",
        actor=_admin,
    )


# ===========================================================================
# 4. QUẢN LÝ PHÒNG THI — /api/v1/phong-thi (UC06 - Ngày 5)
# ===========================================================================
@router.get("/phong-thi", response_model=List[PhongThiOut], tags=["Phòng thi (UC06)"])
def list_phong_thi(
    response: Response,
    q: Optional[str] = Query(
        default=None, max_length=100, description="Tìm theo mã phòng, tên phòng hoặc tòa nhà"
    ),
    dang_su_dung: Optional[bool] = Query(
        default=None, description="Lọc theo trạng thái khả dụng của phòng"
    ),
    skip: SkipParam = 0,
    limit: LimitParam = 100,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Lấy danh sách phòng thi (chỉ admin)."""
    query = db.query(PhongThi)
    if dang_su_dung is not None:
        query = query.filter(PhongThi.dang_su_dung == dang_su_dung)
    query = _apply_text_search(
        query, q, PhongThi.ma_phong, PhongThi.ten_phong, PhongThi.toa_nha
    )
    response.headers["X-Total-Count"] = str(query.count())
    return (
        query.order_by(PhongThi.ma_phong.asc(), PhongThi.id.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get(
    "/phong-thi/{phong_thi_id}", response_model=PhongThiOut, tags=["Phòng thi (UC06)"]
)
def get_phong_thi(
    phong_thi_id: PositiveBigIntId,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Lấy chi tiết một phòng thi theo ID (chỉ admin)."""
    return _get_or_404(db, PhongThi, phong_thi_id, "Không tìm thấy phòng thi.")


@router.post(
    "/phong-thi",
    response_model=PhongThiOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Phòng thi (UC06)"],
)
def create_phong_thi(
    payload: PhongThiCreate,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Tạo mới một phòng thi (chỉ admin)."""
    return _create_unique_record(
        db,
        PhongThi,
        payload,
        PhongThi.ma_phong,
        payload.ma_phong,
        f"Mã phòng '{payload.ma_phong}' đã tồn tại.",
        actor=_admin,
    )


@router.put(
    "/phong-thi/{phong_thi_id}", response_model=PhongThiOut, tags=["Phòng thi (UC06)"]
)
def update_phong_thi(
    phong_thi_id: PositiveBigIntId,
    payload: PhongThiUpdate,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Cập nhật thông tin phòng thi (chỉ admin)."""
    return _update_record(
        db,
        PhongThi,
        phong_thi_id,
        "Không tìm thấy phòng thi.",
        payload,
        "Cập nhật phòng thi thất bại do xung đột dữ liệu.",
        actor=_admin,
    )


@router.delete(
    "/phong-thi/{phong_thi_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Phòng thi (UC06)"],
)
def delete_phong_thi(
    phong_thi_id: PositiveBigIntId,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Xóa phòng thi theo ID (chỉ admin; trả 409 nếu phòng đang được gán trong lịch thi)."""
    return _delete_record(
        db,
        PhongThi,
        phong_thi_id,
        "Không tìm thấy phòng thi.",
        "Không thể xóa phòng thi đang được sử dụng trong lịch thi.",
        actor=_admin,
    )


@router.post(
    "/phong-thi/bulk-delete",
    response_model=BulkDeleteOut,
    tags=["Phòng thi (UC06)"],
)
def bulk_delete_phong_thi(
    payload: BulkDeleteRequest,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Xóa hàng loạt phòng thi theo danh sách ID (chỉ admin; xóa từng phần)."""
    return _bulk_delete_records(
        db,
        PhongThi,
        payload.ids,
        lambda r: r.ma_phong,
        "Không tìm thấy phòng thi.",
        "Không thể xóa phòng thi đang được sử dụng trong lịch thi.",
        actor=_admin,
    )


# ===========================================================================
# 5. QUẢN LÝ ĐĂNG KÝ THI — /api/v1/dang-ky-thi (UC05 - Ngày 6)
# ===========================================================================
@router.get(
    "/dang-ky-thi",
    response_model=List[DangKyThiDetailOut],
    tags=["Đăng ký thi (UC05)"],
)
def list_dang_ky_thi(
    response: Response,
    ky_thi_id: Optional[PositiveBigIntQuery] = Query(
        default=None, description="Lọc danh sách đăng ký theo ID kỳ thi"
    ),
    mon_hoc_id: Optional[PositiveBigIntQuery] = Query(
        default=None, description="Lọc theo ID môn học"
    ),
    sinh_vien_id: Optional[PositiveBigIntQuery] = Query(
        default=None, description="Lọc theo ID sinh viên"
    ),
    q: Optional[str] = Query(
        default=None,
        max_length=100,
        description="Tìm theo mã kỳ thi, MSSV, họ tên, lớp, mã môn hoặc tên môn",
    ),
    skip: SkipParam = 0,
    limit: LimitParam = 100,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Lấy danh sách sinh viên đăng ký dự thi theo kỳ thi / môn học (chỉ admin)."""
    return _query_registrations(
        db, ky_thi_id, mon_hoc_id, sinh_vien_id, q, skip, limit, response=response
    )


@router.get(
    "/ky-thi/{ky_thi_id}/dang-ky-thi",
    response_model=List[DangKyThiDetailOut],
    tags=["Đăng ký thi (UC05)"],
)
def list_dang_ky_by_ky_thi(
    response: Response,
    ky_thi_id: PositiveBigIntId,
    mon_hoc_id: Optional[PositiveBigIntQuery] = Query(
        default=None, description="Lọc theo ID môn học trong kỳ thi"
    ),
    sinh_vien_id: Optional[PositiveBigIntQuery] = Query(
        default=None, description="Lọc theo ID sinh viên trong kỳ thi"
    ),
    q: Optional[str] = Query(
        default=None,
        max_length=100,
        description="Tìm theo MSSV, họ tên, lớp, mã môn hoặc tên môn",
    ),
    skip: SkipParam = 0,
    limit: LimitParam = 100,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Lấy danh sách đăng ký thi của một kỳ thi cụ thể (chỉ admin)."""
    _get_or_404(db, KyThi, ky_thi_id, "Không tìm thấy kỳ thi.")
    return _query_registrations(
        db, ky_thi_id, mon_hoc_id, sinh_vien_id, q, skip, limit, response=response
    )


@router.get(
    "/dang-ky-thi/{dang_ky_id}",
    response_model=DangKyThiDetailOut,
    tags=["Đăng ký thi (UC05)"],
)
def get_dang_ky_thi(
    dang_ky_id: PositiveBigIntId,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Lấy chi tiết một bản ghi đăng ký thi theo ID (chỉ admin)."""
    reg = (
        db.query(DangKyThi)
        .join(KyThi, DangKyThi.ky_thi_id == KyThi.id)
        .join(SinhVien, DangKyThi.sinh_vien_id == SinhVien.id)
        .join(MonHoc, DangKyThi.mon_hoc_id == MonHoc.id)
        .options(
            contains_eager(DangKyThi.ky_thi),
            contains_eager(DangKyThi.sinh_vien),
            contains_eager(DangKyThi.mon_hoc),
        )
        .filter(DangKyThi.id == dang_ky_id)
        .first()
    )
    if reg is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy bản ghi đăng ký thi.",
        )
    return _serialize_registration(reg)


@router.post(
    "/dang-ky-thi",
    response_model=DangKyThiDetailOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Đăng ký thi (UC05)"],
)
def create_dang_ky_thi(
    payload: DangKyThiCreate,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Thêm sinh viên đăng ký môn thi trong kỳ thi (chỉ admin; chống đăng ký trùng; chặn nếu kỳ thi đã công bố)."""
    exam = _get_or_404(db, KyThi, payload.ky_thi_id, "Không tìm thấy kỳ thi.")
    if exam.trang_thai == "cong_bo":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Kỳ thi đang ở trạng thái Công bố. Vui lòng Hủy công bố trước khi thay đổi đăng ký thi.",
        )
    student = _get_or_404(
        db, SinhVien, payload.sinh_vien_id, "Không tìm thấy sinh viên."
    )
    course = _get_or_404(db, MonHoc, payload.mon_hoc_id, "Không tìm thấy môn học.")

    conflict_msg = "Sinh viên đã đăng ký môn học này trong kỳ thi."
    duplicate = (
        db.query(DangKyThi.id)
        .filter(
            DangKyThi.ky_thi_id == payload.ky_thi_id,
            DangKyThi.sinh_vien_id == payload.sinh_vien_id,
            DangKyThi.mon_hoc_id == payload.mon_hoc_id,
        )
        .first()
    )
    if duplicate is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=conflict_msg)

    reg = DangKyThi(**payload.model_dump())
    db.add(reg)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=conflict_msg)
    _record_crud_audit(
        db,
        DangKyThi,
        _admin,
        "CRUD_CREATE",
        reg.id,
        f"Thêm mới đăng ký thi {student.mssv} -> {course.ma_mon} ({exam.ma_ky_thi}).",
    )
    _commit_or_409(db, conflict_msg)
    db.refresh(reg)
    reg.ky_thi = exam
    reg.sinh_vien = student
    reg.mon_hoc = course
    return _serialize_registration(reg)


@router.delete(
    "/dang-ky-thi/{dang_ky_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Đăng ký thi (UC05)"],
)
def delete_dang_ky_thi(
    dang_ky_id: PositiveBigIntId,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Xóa sinh viên khỏi danh sách đăng ký môn thi (chỉ admin; chặn nếu kỳ thi đã công bố)."""
    reg = _get_or_404(db, DangKyThi, dang_ky_id, "Không tìm thấy bản ghi đăng ký thi.")
    exam = db.query(KyThi).filter(KyThi.id == reg.ky_thi_id).first()
    if exam is not None and exam.trang_thai == "cong_bo":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Kỳ thi đang ở trạng thái Công bố. Vui lòng Hủy công bố trước khi xóa đăng ký thi.",
        )
    return _delete_record(
        db,
        DangKyThi,
        dang_ky_id,
        "Không tìm thấy bản ghi đăng ký thi.",
        "Không thể xóa bản ghi đăng ký thi.",
        actor=_admin,
    )


@router.post(
    "/dang-ky-thi/bulk-delete",
    response_model=BulkDeleteOut,
    tags=["Đăng ký thi (UC05)"],
)
def bulk_delete_dang_ky_thi(
    payload: BulkDeleteRequest,
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Xóa hàng loạt bản ghi đăng ký thi theo danh sách ID (chỉ admin; xóa từng phần)."""
    return _bulk_delete_records(
        db,
        DangKyThi,
        payload.ids,
        lambda r: f"#{r.id}",
        "Không tìm thấy bản ghi đăng ký thi.",
        "Không thể xóa bản ghi đăng ký thi.",
        actor=_admin,
    )
