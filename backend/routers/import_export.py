"""API Router cho Import / Export CSV-Excel hàng loạt (TV2 - UC07).

Bao gồm:
- Ngày 9: POST /api/v1/import/{entity} gọi import_service.py trong transactional_scope(db)
  để đảm bảo ACID (rollback toàn lô nếu có bất kỳ dòng nào lỗi hoặc xung đột).
- Ngày 11: GET /api/v1/export/{entity} xuất sao lưu CSV (UTF-8 BOM) hoặc Excel (.xlsx)
  kèm chống Formula Injection và header bảo mật Cache-Control: no-store.

Tham chiếu: docs/06. Security and authorization.md, docs/08. Implementation plan.md,
          docs/09. Project structure.md
"""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import get_password_hash, require_admin
from backend.models.models import NguoiDung, SinhVien
from backend.schemas.master_data import MAX_PG_BIGINT
from backend.services import (
    ImportValidationError,
    export_entity_bytes,
    parse_upload_file,
    persist_import_result,
    transactional_scope,
)

router = APIRouter(prefix="/api/v1", tags=["Import / Export CSV-Excel (UC07)"])


class ImportCommitOut(BaseModel):
    """Schema kết quả sau khi import CSV/Excel thành công trong một giao dịch ACID."""

    entity: str
    file_format: str
    filename: str
    total_rows: int
    imported_count: int
    neutralized_count: int = 0
    created_accounts_count: int = 0
    message: str


@router.post(
    "/import/{entity}",
    response_model=ImportCommitOut,
    status_code=status.HTTP_201_CREATED,
)
async def import_entity_data(
    entity: str,
    file: UploadFile = File(
        ..., description="Tệp dữ liệu .csv hoặc .xlsx (tối đa 5 MB)"
    ),
    tao_tai_khoan: bool = Query(
        default=False,
        description="Nếu true (áp dụng cho sinh_vien), tự động tạo tài khoản đăng nhập (username = MSSV, mật khẩu = MSSV) cho sinh viên chưa có tài khoản.",
    ),
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Nạp dữ liệu CSV/Excel hàng loạt theo thực thể trong giao dịch ACID (chỉ admin)."""
    try:
        parse_result = await parse_upload_file(entity, file, raise_on_row_errors=True)
        created_accounts_count = 0
        with transactional_scope(db):
            commit_result = persist_import_result(db, parse_result)
            if tao_tai_khoan and parse_result.entity == "sinh_vien" and parse_result.rows:
                imported_mssvs = [
                    str(r.mssv).strip()
                    for r in parse_result.rows
                    if getattr(r, "mssv", None)
                ]
                if imported_mssvs:
                    existing_users = (
                        db.query(NguoiDung.ten_dang_nhap, NguoiDung.mssv)
                        .filter(
                            (NguoiDung.ten_dang_nhap.in_(imported_mssvs))
                            | (NguoiDung.mssv.in_(imported_mssvs))
                        )
                        .all()
                    )
                    taken = {u[0] for u in existing_users if u[0]} | {
                        u[1] for u in existing_users if u[1]
                    }
                    sv_rows = (
                        db.query(SinhVien)
                        .filter(SinhVien.mssv.in_(imported_mssvs))
                        .all()
                    )
                    for sv in sv_rows:
                        if sv.mssv in taken:
                            continue
                        db.add(
                            NguoiDung(
                                ten_dang_nhap=sv.mssv,
                                mat_khau_hash=get_password_hash(sv.mssv),
                                vai_tro="sinh_vien",
                                mssv=sv.mssv,
                                ho_ten=sv.ho_ten,
                                email=sv.email,
                            )
                        )
                        taken.add(sv.mssv)
                        created_accounts_count += 1

        from backend.services.cache_service import invalidate_exam_cache

        invalidate_exam_cache()
        out = commit_result.to_dict()
        out["created_accounts_count"] = created_accounts_count
        if created_accounts_count > 0:
            out["message"] = (
                f"{out['message']} Đã tự động tạo {created_accounts_count} tài khoản sinh viên (mật khẩu mặc định = MSSV)."
            )
        from backend.services.audit_service import record_audit_log

        record_audit_log(
            db,
            actor=_admin,
            action="IMPORT_DATA",
            target_entity=parse_result.entity,
            summary=f"Import {out['imported_count']} dòng ({parse_result.file_format}) vào {parse_result.entity}.",
            commit=True,
        )
        return out
    except ImportValidationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.to_detail_dict(),
        ) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "Dữ liệu import xung đột với ràng buộc CSDL (đã rollback toàn bộ giao dịch)."
            },
        ) from exc
    finally:
        await file.close()


@router.get("/export/{entity}")
def export_entity_data(
    entity: str,
    file_format: Literal["csv", "xlsx"] = Query(
        default="xlsx",
        alias="format",
        description="Định dạng tệp sao lưu: 'xlsx' (mặc định) hoặc 'csv'",
    ),
    ky_thi_id: Optional[int] = Query(
        default=None,
        gt=0,
        le=MAX_PG_BIGINT,
        description="Tùy chọn lọc theo ID kỳ thi khi export dang_ky_thi",
    ),
    template: bool = Query(
        default=False,
        description="Nếu true, chỉ xuất dòng tiêu đề và 1 dòng mẫu chuẩn để nhập liệu.",
    ),
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Xuất dữ liệu danh mục / đăng ký thi hoặc tệp mẫu ra CSV (UTF-8 BOM) hoặc Excel .xlsx (chỉ admin)."""
    try:
        content_bytes, media_type, filename = export_entity_bytes(
            db,
            entity,
            file_format=file_format,
            ky_thi_id=ky_thi_id,
            template=template,
        )
    except ImportValidationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.to_detail_dict(),
        ) from exc

    return Response(
        content=content_bytes,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
