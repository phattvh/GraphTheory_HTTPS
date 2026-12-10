"""Thread-safe in-memory TTL cache cho các endpoint phân tích nặng (/graph, /stats).

Thiết kế:
- Khóa cache gắn với `id(db.get_bind())` để cô lập tuyệt đối giữa PostgreSQL production
  và các SQLite in-memory engine trong bộ kiểm thử tự động.
- Tự động hết hạn theo TTL (mặc định 30 giây) và có giới hạn tối đa 128 mục (evict FIFO/expired).
- Mọi thao tác ghi (xếp lịch, CRUD danh mục/đăng ký, import CSV/Excel) đều gọi
  `invalidate_exam_cache(...)` để bảo đảm dữ liệu đọc luôn mới nhất 100%.
"""

from __future__ import annotations

import copy
import threading
import time
from typing import TYPE_CHECKING, Any, Optional, Tuple

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

DEFAULT_TTL_SECONDS: float = 30.0
MAX_CACHE_ENTRIES: int = 128

_LOCK = threading.RLock()
# key = (bind_id, namespace, exam_id, extra_key) -> (expires_at, payload)
_STORE: dict[Tuple[int, str, int, str], Tuple[float, Any]] = {}


def _bind_id(db: Session) -> int:
    try:
        bind = db.get_bind()
    except Exception:
        bind = getattr(db, "bind", None)
    return id(bind) if bind is not None else 0


def _purge_expired_locked(now: float) -> None:
    expired_keys = [k for k, (exp, _) in _STORE.items() if exp <= now]
    for k in expired_keys:
        _STORE.pop(k, None)


def get_cached_exam_payload(
    db: Session,
    namespace: str,
    exam_id: int,
    extra_key: str = "",
) -> Optional[Any]:
    """Lấy payload đã cache nếu còn hạn; trả None khi cache miss hoặc hết hạn."""
    key = (_bind_id(db), str(namespace), int(exam_id), str(extra_key))
    now = time.monotonic()
    with _LOCK:
        entry = _STORE.get(key)
        if entry is None:
            return None
        expires_at, payload = entry
        if expires_at <= now:
            _STORE.pop(key, None)
            return None
        return copy.deepcopy(payload)


def set_cached_exam_payload(
    db: Session,
    namespace: str,
    exam_id: int,
    payload: Any,
    *,
    extra_key: str = "",
    ttl_seconds: float = DEFAULT_TTL_SECONDS,
) -> None:
    """Lưu payload vào cache với TTL chỉ định."""
    if ttl_seconds <= 0:
        return
    key = (_bind_id(db), str(namespace), int(exam_id), str(extra_key))
    now = time.monotonic()
    with _LOCK:
        _purge_expired_locked(now)
        if len(_STORE) >= MAX_CACHE_ENTRIES and key not in _STORE:
            oldest_key = next(iter(_STORE))
            _STORE.pop(oldest_key, None)
        _STORE[key] = (now + float(ttl_seconds), copy.deepcopy(payload))


def invalidate_exam_cache(exam_id: Optional[int] = None) -> int:
    """Xóa cache của một kỳ thi cụ thể hoặc toàn bộ kỳ thi khi dữ liệu thay đổi.

    Returns:
        Số mục cache đã bị xóa.
    """
    with _LOCK:
        if exam_id is None:
            count = len(_STORE)
            _STORE.clear()
            return count
        target_id = int(exam_id)
        to_delete = [k for k in _STORE if k[2] == target_id]
        for k in to_delete:
            _STORE.pop(k, None)
        return len(to_delete)


def get_cache_stats() -> dict[str, int]:
    """Trả về số mục đang lưu trong cache (phục vụ kiểm thử & giám sát)."""
    now = time.monotonic()
    with _LOCK:
        _purge_expired_locked(now)
        return {"entries": len(_STORE), "max_entries": MAX_CACHE_ENTRIES}
