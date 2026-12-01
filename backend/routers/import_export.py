"""API Router cho Import / Export CSV-Excel hàng loạt (TV2 - UC07).

Bao gồm:
- Ngày 9: POST /api/v1/import/{entity} gọi import_service.py trong transactional_scope(db)
  để đảm bảo ACID (rollback toàn lô nếu có bất kỳ dòng nào lỗi hoặc xung đột).

Tham chiếu: docs/06. Security and authorization.md, docs/08. Implementation plan.md,
          docs/09. Project structure.md
"""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import require_admin
from backend.models.models import NguoiDung
from backend.services import (
    ImportValidationError,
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
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Nạp dữ liệu CSV/Excel hàng loạt theo thực thể trong giao dịch ACID (chỉ admin)."""
    try:
        parse_result = await parse_upload_file(entity, file, raise_on_row_errors=True)
        with transactional_scope(db):
            commit_result = persist_import_result(db, parse_result)
        return commit_result.to_dict()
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
