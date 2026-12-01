"""Schedule router: POST /api/v1/exams/{exam_id}/schedule (UC08 - Ngày 8).

Phụ trách: TV3 (Backend: API Xếp lịch & Bảo mật)
Tham chiếu: docs/03. Architecture and algorithms.md, docs/06. Security and authorization.md
"""

from fastapi import APIRouter, Body, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import require_admin
from backend.models import NguoiDung
from backend.schemas.master_data import MAX_PG_BIGINT
from backend.schemas.schedule import ScheduleRunRequest, ScheduleRunResponse
from backend.services.scheduler_service import (
    ExamNotFoundError,
    SchedulingBusinessError,
    run_exam_schedule,
)

router = APIRouter(prefix="/api/v1/exams", tags=["Scheduling (UC08-UC14)"])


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
