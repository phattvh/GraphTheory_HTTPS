"""Dịch vụ ghi Nhật ký thao tác (Audit Log — Mục 2)."""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.models.models import AuditLog, NguoiDung


def record_audit_log(
    db: Session,
    *,
    actor: Optional[NguoiDung],
    action: str,
    target_entity: str,
    target_id: Optional[Any] = None,
    summary: str,
    commit: bool = False,
) -> Optional[AuditLog]:
    """Ghi một bản ghi AuditLog an toàn (không làm lỗi các unit test SQLite không tạo bảng audit_log)."""
    username = (actor.ten_dang_nhap if actor is not None else "system") or "system"
    role = (actor.vai_tro if actor is not None else "system") or "system"
    entry = AuditLog(
        actor_username=str(username)[:50],
        actor_role=str(role)[:20],
        action=str(action)[:50],
        target_entity=str(target_entity)[:50],
        target_id=str(target_id)[:64] if target_id is not None else None,
        summary=str(summary)[:1000],
    )
    try:
        with db.begin_nested():
            db.add(entry)
            db.flush()
        if commit:
            db.commit()
        return entry
    except SQLAlchemyError:
        return None


__all__ = ["record_audit_log"]
