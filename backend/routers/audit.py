"""API Router xem Nhật ký thao tác quản trị (Audit Log — Mục 2)."""

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import require_admin
from backend.models.models import AuditLog, NguoiDung

router = APIRouter(prefix="/api/v1/audit-logs", tags=["Audit Log (Mục 2)"])


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_username: str
    actor_role: str
    action: str
    target_entity: str
    target_id: Optional[str] = None
    summary: str
    created_at: datetime


class AuditLogPageOut(BaseModel):
    items: List[AuditLogOut]
    total: int
    skip: int
    limit: int


@router.get("", response_model=AuditLogPageOut)
def list_audit_logs(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=200),
    action: Optional[str] = Query(default=None, max_length=50),
    q: Optional[str] = Query(default=None, max_length=100),
    _admin: NguoiDung = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Lấy danh sách nhật ký thao tác mới nhất có phân trang & tìm kiếm (chỉ admin)."""
    query = db.query(AuditLog)
    if action and action.strip():
        query = query.filter(AuditLog.action == action.strip().upper())
    if q and q.strip():
        kw = f"%{q.strip()}%"
        query = query.filter(
            or_(
                AuditLog.actor_username.ilike(kw),
                AuditLog.action.ilike(kw),
                AuditLog.target_entity.ilike(kw),
                AuditLog.target_id.ilike(kw),
                AuditLog.summary.ilike(kw),
            )
        )
    total = query.count()
    items = (
        query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return AuditLogPageOut(items=items, total=total, skip=skip, limit=limit)
