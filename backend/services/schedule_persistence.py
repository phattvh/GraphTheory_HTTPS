# SPDX-License-Identifier: Apache-2.0
"""Quy đổi khung giờ ca thi (khung 6h30, bỏ Chủ nhật) & lưu lịch thi ACID vào PostgreSQL (UC08.4).

Được tách từ `backend/services/scheduler_service.py` để tăng tính mô-đun và khả năng bảo trì.
"""

from datetime import date, datetime, time as dt_time, timedelta
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.services.graph_query import (
    ExamNotFoundError,
    MAX_PG_BIGINT,
    SQL_CHECK_EXAM_EXISTS,
    SQL_FETCH_EXAM_BY_ID,
    SQL_LOCK_EXAM_BY_ID,
    SUPPORTED_ALGORITHMS,
    SchedulingBusinessError,
    _validate_ky_thi_id,
)

MAX_SO_CA_MOI_NGAY = 20

# Khung giờ ca thi chuẩn trong ngày theo quy định của Trường (đồng bộ calendar.js / portal.js)
DEFAULT_DAILY_SHIFT_SLOTS: Tuple[Tuple[dt_time, dt_time], ...] = (
    (dt_time(6, 30), dt_time(9, 0)),    # Ca 1 (Tiết 1-3): 06:30 - 09:00
    (dt_time(9, 10), dt_time(11, 40)),  # Ca 2 (Tiết 4-6): 09:10 - 11:40
    (dt_time(12, 30), dt_time(15, 0)),  # Ca 3 (Tiết 7-9): 12:30 - 15:00
    (dt_time(15, 10), dt_time(17, 40)), # Ca 4 (Tiết 10-12): 15:10 - 17:40
    (dt_time(18, 0), dt_time(19, 30)),  # Ca 5 (Tối): 18:00 - 19:30
    (dt_time(20, 0), dt_time(21, 30)),  # Ca 6 (Tối): 20:00 - 21:30
)


def _advance_exam_day_skipping_sunday(start_date: date, day_offset: int) -> date:
    """Tính ngày thi thứ `day_offset` (0-indexed) từ `start_date`, tự động bỏ qua Chủ nhật (Thứ 2..Thứ 7)."""
    current = start_date
    if current.weekday() == 6:
        current += timedelta(days=1)
    full_weeks, rem_days = divmod(day_offset, 6)
    current += timedelta(days=full_weeks * 7)
    for _ in range(rem_days):
        current += timedelta(days=1)
        if current.weekday() == 6:
            current += timedelta(days=1)
    return current


def _count_non_sunday_days(start_date: date, end_date: date) -> int:
    """Đếm số ngày thi hợp lệ (Thứ 2..Thứ 7, bỏ qua Chủ nhật) trong đoạn [start_date, end_date]."""
    total_days = (end_date - start_date).days + 1
    if total_days <= 0:
        return 0
    full_weeks, rem = divmod(total_days, 7)
    start_wd = start_date.weekday()
    sundays = full_weeks + sum(1 for i in range(rem) if (start_wd + i) % 7 == 6)
    return total_days - sundays


def _coerce_date(value: Any, field_name: str) -> date:
    """Chuẩn hóa đầu vào ngày về `datetime.date` (hỗ trợ cả `date` từ PostgreSQL và ISO `str` từ SQLite)."""
    if value is None or isinstance(value, (bool, datetime)):
        raise ValueError(f"{field_name} không hợp lệ (cần kiểu datetime.date hoặc chuỗi YYYY-MM-DD): {value!r}")
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        raw = value.strip()
        try:
            return date.fromisoformat(raw)
        except ValueError as exc:
            raise ValueError(f"{field_name} không đúng định dạng YYYY-MM-DD: {value!r}") from exc
    raise ValueError(f"{field_name} không hợp lệ (cần kiểu datetime.date hoặc chuỗi YYYY-MM-DD): {value!r}")


def _validate_so_ca_moi_ngay(so_ca_moi_ngay: Any) -> int:
    """Kiểm tra `so_ca_moi_ngay` là số nguyên trong khoảng [1, MAX_SO_CA_MOI_NGAY]."""
    if isinstance(so_ca_moi_ngay, bool) or not isinstance(so_ca_moi_ngay, int):
        raise ValueError(f"so_ca_moi_ngay không hợp lệ (cần số nguyên dương): {so_ca_moi_ngay!r}")
    if so_ca_moi_ngay < 1 or so_ca_moi_ngay > MAX_SO_CA_MOI_NGAY:
        raise ValueError(
            f"so_ca_moi_ngay phải nằm trong khoảng [1, {MAX_SO_CA_MOI_NGAY}], nhận được: {so_ca_moi_ngay}"
        )
    return so_ca_moi_ngay


def build_daily_shift_slots(
    so_ca_moi_ngay: int = 4,
    custom_slots: Optional[Sequence[Tuple[dt_time, dt_time]]] = None,
) -> Tuple[Tuple[dt_time, dt_time], ...]:
    """Sinh danh sách `so_ca_moi_ngay` khung giờ `(gio_bat_dau, gio_ket_thuc)` trong một ngày thi.

    - Với `1 <= so_ca_moi_ngay <= 6` (mặc định 4): sử dụng bảng khung giờ chuẩn `DEFAULT_DAILY_SHIFT_SLOTS`.
    - Với `7 <= so_ca_moi_ngay <= 20`: tự động chia đều cửa sổ `[07:00, 22:00]` thành các ca liên tiếp
      không chồng lấn, luôn bảo đảm `gio_ket_thuc > gio_bat_dau` (thỏa `ck_ca_thi_gio` của PostgreSQL).
    - Nếu truyền `custom_slots`: xác thực độ dài, kiểu `datetime.time`, `gio_ket_thuc > gio_bat_dau`
      và thứ tự tăng dần không chồng chéo giữa các ca trong cùng ngày.
    """
    n = _validate_so_ca_moi_ngay(so_ca_moi_ngay)

    if custom_slots is not None:
        if len(custom_slots) < n:
            raise ValueError(
                f"custom_slots cần tối thiểu {n} khung giờ cho so_ca_moi_ngay={n}, nhận được {len(custom_slots)}."
            )
        validated: List[Tuple[dt_time, dt_time]] = []
        prev_end: Optional[dt_time] = None
        for idx, pair in enumerate(custom_slots[:n], start=1):
            if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                raise ValueError(f"Khung giờ ca {idx} phải là cặp (gio_bat_dau, gio_ket_thuc).")
            start_t, end_t = pair
            if (
                not isinstance(start_t, dt_time)
                or isinstance(start_t, datetime)
                or not isinstance(end_t, dt_time)
                or isinstance(end_t, datetime)
            ):
                raise ValueError(f"Khung giờ ca {idx} phải dùng kiểu datetime.time.")
            if end_t <= start_t:
                raise ValueError(
                    f"Khung giờ ca {idx} vi phạm ràng buộc gio_ket_thuc > gio_bat_dau ({start_t} >= {end_t})."
                )
            if prev_end is not None and start_t < prev_end:
                raise ValueError(
                    f"Khung giờ ca {idx} ({start_t}) chồng lấn với giờ kết thúc ca trước ({prev_end})."
                )
            prev_end = end_t
            validated.append((start_t, end_t))
        return tuple(validated)

    if n <= len(DEFAULT_DAILY_SHIFT_SLOTS):
        return DEFAULT_DAILY_SHIFT_SLOTS[:n]

    # Chia đều cửa sổ 06:30 (390 phút) -> 22:00 (1320 phút) = 930 phút cho 7..20 ca/ngày
    day_start_min = 6 * 60 + 30
    window_minutes = (22 * 60) - day_start_min
    step = window_minutes // n
    gap = min(10, max(5, step // 6))
    duration = step - gap
    generated: List[Tuple[dt_time, dt_time]] = []
    for i in range(n):
        s_min = day_start_min + i * step
        e_min = s_min + duration
        generated.append(
            (dt_time(s_min // 60, s_min % 60), dt_time(e_min // 60, e_min % 60))
        )
    return tuple(generated)


def map_shift_index_to_datetime(
    stt_ca: int,
    ngay_bat_dau: Union[date, str],
    so_ca_moi_ngay: int = 4,
    *,
    ngay_ket_thuc: Optional[Union[date, str]] = None,
    custom_slots: Optional[Sequence[Tuple[dt_time, dt_time]]] = None,
) -> Dict[str, Any]:
    """Quy đổi số thứ tự ca `stt_ca` sang `ngay_thi`, `gio_bat_dau`, `gio_ket_thuc` (UC08 - TV3 Ngày 9).

    Công thức chuẩn (`docs/04. Database design.md` & `docs/05. Flow diagrams.md`):
        - `ngay_thi = ngay_bat_dau + floor((stt_ca - 1) / so_ca_moi_ngay)`
        - `ca_trong_ngay = ((stt_ca - 1) mod so_ca_moi_ngay) + 1`

    Raises:
        ValueError: Nếu `stt_ca <= 0`, `ngay_bat_dau` / `so_ca_moi_ngay` sai kiểu hoặc `ngay_ket_thuc < ngay_bat_dau`.
        SchedulingBusinessError: Nếu `ngay_thi` vượt quá `ngay_ket_thuc` của kỳ thi.
    """
    if isinstance(stt_ca, bool) or not isinstance(stt_ca, int) or stt_ca <= 0:
        raise ValueError(f"stt_ca phải là số nguyên dương (>= 1), nhận được: {stt_ca!r}")

    start_date = _coerce_date(ngay_bat_dau, "ngay_bat_dau")
    n = _validate_so_ca_moi_ngay(so_ca_moi_ngay)
    end_date = _coerce_date(ngay_ket_thuc, "ngay_ket_thuc") if ngay_ket_thuc is not None else None
    if end_date is not None and end_date < start_date:
        raise ValueError(
            f"ngay_ket_thuc ({end_date.isoformat()}) không được nhỏ hơn ngay_bat_dau ({start_date.isoformat()})."
        )

    slots = build_daily_shift_slots(n, custom_slots=custom_slots)
    day_offset = (stt_ca - 1) // n
    ca_trong_ngay = ((stt_ca - 1) % n) + 1
    ngay_thi = _advance_exam_day_skipping_sunday(start_date, day_offset)

    if end_date is not None and ngay_thi > end_date:
        max_days = _count_non_sunday_days(start_date, end_date)
        max_shifts = max_days * n
        raise SchedulingBusinessError(
            f"Số ca thi cần xếp (ca thứ {stt_ca} rơi vào ngày {ngay_thi.isoformat()}) vượt quá thời gian tổ chức "
            f"của kỳ thi ({start_date.isoformat()} đến {end_date.isoformat()}, tối đa {max_shifts} ca với "
            f"so_ca_moi_ngay={n}). Vui lòng mở rộng ngay_ket_thuc, tăng so_ca_moi_ngay hoặc bổ sung phòng thi."
        )

    gio_bat_dau, gio_ket_thuc = slots[ca_trong_ngay - 1]
    return {
        "stt_ca": stt_ca,
        "ca_trong_ngay": ca_trong_ngay,
        "ngay_thi": ngay_thi,
        "gio_bat_dau": gio_bat_dau,
        "gio_ket_thuc": gio_ket_thuc,
    }


def enrich_shifts_with_datetime(
    shifts: Sequence[Dict[str, Any]],
    ngay_bat_dau: Union[date, str],
    so_ca_moi_ngay: int = 4,
    *,
    ngay_ket_thuc: Optional[Union[date, str]] = None,
    custom_slots: Optional[Sequence[Tuple[dt_time, dt_time]]] = None,
) -> List[Dict[str, Any]]:
    """Gắn thông tin `ngay_thi`, `gio_bat_dau`, `gio_ket_thuc`, `ca_trong_ngay` cho toàn bộ danh sách ca thi."""
    start_date = _coerce_date(ngay_bat_dau, "ngay_bat_dau")
    n = _validate_so_ca_moi_ngay(so_ca_moi_ngay)
    end_date = _coerce_date(ngay_ket_thuc, "ngay_ket_thuc") if ngay_ket_thuc is not None else None
    if end_date is not None and end_date < start_date:
        raise ValueError(
            f"ngay_ket_thuc ({end_date.isoformat()}) không được nhỏ hơn ngay_bat_dau ({start_date.isoformat()})."
        )
    slots = build_daily_shift_slots(n, custom_slots=custom_slots)

    seen_shift_ids: set[int] = set()
    enriched_shifts: List[Dict[str, Any]] = []
    for shift in shifts:
        if not isinstance(shift, dict) or "stt_ca" not in shift:
            raise ValueError(f"Phần tử ca thi không hợp lệ (thiếu khóa 'stt_ca'): {shift!r}")
        raw_stt = shift["stt_ca"]
        if isinstance(raw_stt, bool) or not isinstance(raw_stt, int) or raw_stt <= 0:
            raise ValueError(f"stt_ca phải là số nguyên dương (>= 1), nhận được: {raw_stt!r}")
        if raw_stt in seen_shift_ids:
            raise ValueError(f"Phát hiện stt_ca={raw_stt} bị trùng lặp trong danh sách ca thi.")
        seen_shift_ids.add(raw_stt)

        mapped = map_shift_index_to_datetime(
            raw_stt,
            start_date,
            n,
            ngay_ket_thuc=end_date,
            custom_slots=slots,
        )
        merged = dict(shift)
        merged.update(mapped)
        enriched_shifts.append(merged)

    return enriched_shifts


SQL_DELETE_OLD_LICH_THI_BY_EXAM = text(
    """
    DELETE FROM lich_thi
    WHERE ca_thi_id IN (SELECT id FROM ca_thi WHERE ky_thi_id = :ky_thi_id)
    """
)

SQL_DELETE_OLD_CA_THI_BY_EXAM = text(
    """
    DELETE FROM ca_thi
    WHERE ky_thi_id = :ky_thi_id
    """
)

SQL_INSERT_CA_THI = text(
    """
    INSERT INTO ca_thi (
        ky_thi_id,
        stt_ca,
        ngay_thi,
        gio_bat_dau,
        gio_ket_thuc,
        thuat_toan
    )
    VALUES (
        :ky_thi_id,
        :stt_ca,
        :ngay_thi,
        :gio_bat_dau,
        :gio_ket_thuc,
        :thuat_toan
    )
    RETURNING id
    """
)

SQL_INSERT_CA_THI_WITH_ID = text(
    """
    INSERT INTO ca_thi (
        id,
        ky_thi_id,
        stt_ca,
        ngay_thi,
        gio_bat_dau,
        gio_ket_thuc,
        thuat_toan
    )
    VALUES (
        :id,
        :ky_thi_id,
        :stt_ca,
        :ngay_thi,
        :gio_bat_dau,
        :gio_ket_thuc,
        :thuat_toan
    )
    """
)

SQL_INSERT_LICH_THI = text(
    """
    INSERT INTO lich_thi (
        ca_thi_id,
        mon_hoc_id,
        phong_thi_id,
        so_luong_sv,
        ghi_chu
    )
    VALUES (
        :ca_thi_id,
        :mon_hoc_id,
        :phong_thi_id,
        :so_luong_sv,
        :ghi_chu
    )
    RETURNING id
    """
)

SQL_INSERT_LICH_THI_WITH_ID = text(
    """
    INSERT INTO lich_thi (
        id,
        ca_thi_id,
        mon_hoc_id,
        phong_thi_id,
        so_luong_sv,
        ghi_chu
    )
    VALUES (
        :id,
        :ca_thi_id,
        :mon_hoc_id,
        :phong_thi_id,
        :so_luong_sv,
        :ghi_chu
    )
    """
)

SQL_MAX_CA_THI_ID = text("SELECT COALESCE(MAX(id), 0) FROM ca_thi")
SQL_MAX_LICH_THI_ID = text("SELECT COALESCE(MAX(id), 0) FROM lich_thi")

SQL_UPDATE_EXAM_STATUS = text(
    """
    UPDATE ky_thi
    SET trang_thai = :trang_thai
    WHERE id = :ky_thi_id
    """
)

VALID_PERSIST_STATUSES = frozenset({"khoi_tao", "da_xep_lich", "cong_bo"})
MAX_PG_INT = 2_147_483_647


def _coerce_time(value: Any, field_name: str) -> dt_time:
    """Chuẩn hóa giá trị thời gian (`datetime.time` hoặc chuỗi HH:MM[:SS]) cho cột TIME."""
    if isinstance(value, dt_time) and not isinstance(value, datetime):
        return value
    if isinstance(value, str):
        raw = value.strip()
        try:
            return dt_time.fromisoformat(raw)
        except ValueError as exc:
            raise ValueError(
                f"{field_name} không đúng định dạng HH:MM[:SS]: {value!r}"
            ) from exc
    raise ValueError(f"{field_name} phải là datetime.time hoặc chuỗi HH:MM[:SS], nhận được: {value!r}")


def _build_allocation_note(alloc: Dict[str, Any]) -> Optional[str]:
    """Tạo ghi chú phòng thi (hỗ trợ Room Splitting) cho cột `lich_thi.ghi_chu`."""
    explicit_note = alloc.get("ghi_chu")
    if isinstance(explicit_note, str) and explicit_note.strip():
        return explicit_note.strip()[:255]
    if alloc.get("is_split"):
        part = alloc.get("split_part")
        total = alloc.get("split_total")
        if part is not None and total is not None:
            return f"Chia phòng (Phần {part}/{total})"
        return "Chia phòng"
    return None


def persist_exam_schedule(
    db: Session,
    ky_thi_id: int,
    algorithm: str,
    shifts: Sequence[Dict[str, Any]],
    *,
    new_status: str = "da_xep_lich",
) -> Dict[str, Any]:
    """Lưu kết quả xếp lịch thi vào PostgreSQL trong một giao dịch ACID nguyên tử (UC08.4 - Ngày 10).

    Chuỗi thao tác nguyên tử bên trong `transactional_scope(db)`:
        1. `DELETE` `lich_thi` & `ca_thi` cũ thuộc `ky_thi_id` (đảm bảo sạch cả PostgreSQL CASCADE lẫn SQLite).
        2. `INSERT` từng `ca_thi` mới (`RETURNING id`).
        3. `INSERT` từng dòng `lich_thi` chi tiết (`RETURNING id`, kèm `ghi_chu` nếu chia phòng).
        4. `UPDATE` `ky_thi.trang_thai = 'da_xep_lich'`.
    Nếu bất kỳ bước nào phát sinh lỗi, toàn bộ giao dịch tự động `ROLLBACK`, giữ nguyên 100% dữ liệu cũ.

    Args:
        db: SQLAlchemy Session kết nối tới PostgreSQL / SQLite.
        ky_thi_id: ID kỳ thi cần lưu lịch.
        algorithm: Thuật toán đã chạy (`DSATUR` hoặc `WELSH_POWELL`).
        shifts: Danh sách ca thi đã được enrich đầy đủ `ngay_thi`, `gio_bat_dau`, `gio_ket_thuc`,
            `mon_hoc_id`, `phong_thi_id`.
        new_status: Trạng thái cập nhật cho kỳ thi sau khi ghi (mặc định `'da_xep_lich'`).

    Returns:
        Dict thống kê ghi CSDL gồm `ca_thi_deleted`, `ca_thi_inserted`, `lich_thi_inserted`,
        `trang_thai` và danh sách `shifts` đã gắn `ca_thi_id` & `lich_thi_id`.
    """
    exam_id = _validate_ky_thi_id(ky_thi_id)

    algo = str(algorithm or "").strip().upper()
    if algo not in SUPPORTED_ALGORITHMS:
        supported_str = ", ".join(sorted(SUPPORTED_ALGORITHMS))
        raise ValueError(
            f"Thuật toán '{algorithm}' không được hỗ trợ. Chỉ chấp nhận: {supported_str}."
        )

    status_val = str(new_status or "").strip()
    if status_val not in VALID_PERSIST_STATUSES:
        raise ValueError(f"Trạng thái kỳ thi không hợp lệ: {new_status!r}")

    if not shifts:
        raise SchedulingBusinessError("Không có ca thi nào để lưu vào cơ sở dữ liệu.")

    # Xác thực toàn bộ dữ liệu ca & phân phòng trước khi mở transaction ghi DB
    prepared_shifts: List[Dict[str, Any]] = []
    seen_stt_ca: set[int] = set()
    for shift in shifts:
        if not isinstance(shift, dict):
            raise ValueError(f"Phần tử ca thi không hợp lệ: {shift!r}")
        stt_ca = shift.get("stt_ca")
        if (
            isinstance(stt_ca, bool)
            or not isinstance(stt_ca, int)
            or stt_ca <= 0
            or stt_ca > MAX_PG_INT
        ):
            raise ValueError(f"stt_ca không hợp lệ khi lưu DB: {stt_ca!r}")
        if stt_ca in seen_stt_ca:
            raise ValueError(f"Danh sách ca thi bị trùng stt_ca={stt_ca}.")
        seen_stt_ca.add(stt_ca)

        ngay_thi = _coerce_date(shift.get("ngay_thi"), "ngay_thi")
        gio_bat_dau = _coerce_time(shift.get("gio_bat_dau"), "gio_bat_dau")
        gio_ket_thuc = _coerce_time(shift.get("gio_ket_thuc"), "gio_ket_thuc")
        if gio_ket_thuc <= gio_bat_dau:
            raise ValueError(
                f"Ca {stt_ca} vi phạm gio_ket_thuc > gio_bat_dau ({gio_bat_dau} >= {gio_ket_thuc})."
            )

        raw_allocs = shift.get("allocations") or []
        if not raw_allocs:
            raise ValueError(f"Ca {stt_ca} không có bản ghi phân phòng nào để lưu DB.")
        prepared_allocs: List[Dict[str, Any]] = []
        for alloc in raw_allocs:
            mon_hoc_id = alloc.get("mon_hoc_id")
            phong_thi_id = alloc.get("phong_thi_id")
            so_sv = alloc.get("so_sinh_vien")
            if (
                isinstance(mon_hoc_id, bool)
                or not isinstance(mon_hoc_id, int)
                or mon_hoc_id <= 0
                or mon_hoc_id > MAX_PG_BIGINT
            ):
                raise ValueError(f"Thiếu hoặc sai mon_hoc_id trong ca {stt_ca}: {alloc!r}")
            if (
                isinstance(phong_thi_id, bool)
                or not isinstance(phong_thi_id, int)
                or phong_thi_id <= 0
                or phong_thi_id > MAX_PG_BIGINT
            ):
                raise ValueError(f"Thiếu hoặc sai phong_thi_id trong ca {stt_ca}: {alloc!r}")
            if (
                isinstance(so_sv, bool)
                or not isinstance(so_sv, int)
                or so_sv <= 0
                or so_sv > MAX_PG_INT
            ):
                raise ValueError(f"so_sinh_vien phải trong [1, {MAX_PG_INT}] khi lưu lich_thi (ca {stt_ca}): {alloc!r}")
            prepared_allocs.append(
                {
                    "raw": dict(alloc),
                    "mon_hoc_id": mon_hoc_id,
                    "phong_thi_id": phong_thi_id,
                    "so_luong_sv": so_sv,
                    "ghi_chu": _build_allocation_note(alloc),
                }
            )

        prepared_shifts.append(
            {
                "raw": dict(shift),
                "stt_ca": stt_ca,
                "ngay_thi": ngay_thi,
                "gio_bat_dau": gio_bat_dau,
                "gio_ket_thuc": gio_ket_thuc,
                "allocations": prepared_allocs,
            }
        )

    # Lazy import để tránh circular import giữa backend.services và scheduler_service
    from backend.services import transactional_scope

    persisted_shifts: List[Dict[str, Any]] = []
    ca_thi_deleted = 0
    ca_thi_inserted = 0
    lich_thi_inserted = 0

    # SQLite DBAPI không hỗ trợ bind trực tiếp datetime.time qua raw text()
    # và BIGINT PRIMARY KEY trên SQLite không tự autoincrement như BIGSERIAL của PostgreSQL.
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    is_sqlite = dialect_name == "sqlite"

    with transactional_scope(db):
        # Khóa dòng kỳ thi trên PostgreSQL (FOR UPDATE) để serialize các yêu cầu xếp lịch đồng thời
        lock_sql = SQL_CHECK_EXAM_EXISTS if is_sqlite else SQL_LOCK_EXAM_BY_ID
        exam_exists = db.execute(lock_sql, {"ky_thi_id": exam_id}).first()
        if exam_exists is None:
            raise ExamNotFoundError(
                f"Không tìm thấy kỳ thi có id={exam_id} trong cơ sở dữ liệu."
            )

        # 1. Xóa sạch lịch thi cũ và ca thi cũ của kỳ thi hiện tại
        db.execute(SQL_DELETE_OLD_LICH_THI_BY_EXAM, {"ky_thi_id": exam_id})
        del_ca_res = db.execute(SQL_DELETE_OLD_CA_THI_BY_EXAM, {"ky_thi_id": exam_id})
        ca_thi_deleted = int(del_ca_res.rowcount or 0)

        next_ca_id = int(db.execute(SQL_MAX_CA_THI_ID).scalar_one()) + 1 if is_sqlite else 0
        next_lich_id = int(db.execute(SQL_MAX_LICH_THI_ID).scalar_one()) + 1 if is_sqlite else 0

        # 2 & 3. Ghi ca_thi mới và lich_thi mới
        for p_shift in prepared_shifts:
            ngay_param = p_shift["ngay_thi"].isoformat() if is_sqlite else p_shift["ngay_thi"]
            start_param = p_shift["gio_bat_dau"].isoformat() if is_sqlite else p_shift["gio_bat_dau"]
            end_param = p_shift["gio_ket_thuc"].isoformat() if is_sqlite else p_shift["gio_ket_thuc"]

            if is_sqlite:
                ca_thi_id = next_ca_id
                next_ca_id += 1
                db.execute(
                    SQL_INSERT_CA_THI_WITH_ID,
                    {
                        "id": ca_thi_id,
                        "ky_thi_id": exam_id,
                        "stt_ca": p_shift["stt_ca"],
                        "ngay_thi": ngay_param,
                        "gio_bat_dau": start_param,
                        "gio_ket_thuc": end_param,
                        "thuat_toan": algo,
                    },
                )
            else:
                ca_thi_id = int(
                    db.execute(
                        SQL_INSERT_CA_THI,
                        {
                            "ky_thi_id": exam_id,
                            "stt_ca": p_shift["stt_ca"],
                            "ngay_thi": ngay_param,
                            "gio_bat_dau": start_param,
                            "gio_ket_thuc": end_param,
                            "thuat_toan": algo,
                        },
                    ).scalar_one()
                )
            ca_thi_inserted += 1

            persisted_allocs: List[Dict[str, Any]] = []
            for p_alloc in p_shift["allocations"]:
                if is_sqlite:
                    lich_thi_id = next_lich_id
                    next_lich_id += 1
                    db.execute(
                        SQL_INSERT_LICH_THI_WITH_ID,
                        {
                            "id": lich_thi_id,
                            "ca_thi_id": ca_thi_id,
                            "mon_hoc_id": p_alloc["mon_hoc_id"],
                            "phong_thi_id": p_alloc["phong_thi_id"],
                            "so_luong_sv": p_alloc["so_luong_sv"],
                            "ghi_chu": p_alloc["ghi_chu"],
                        },
                    )
                else:
                    lich_thi_id = int(
                        db.execute(
                            SQL_INSERT_LICH_THI,
                            {
                                "ca_thi_id": ca_thi_id,
                                "mon_hoc_id": p_alloc["mon_hoc_id"],
                                "phong_thi_id": p_alloc["phong_thi_id"],
                                "so_luong_sv": p_alloc["so_luong_sv"],
                                "ghi_chu": p_alloc["ghi_chu"],
                            },
                        ).scalar_one()
                    )
                lich_thi_inserted += 1

                alloc_out = dict(p_alloc["raw"])
                alloc_out["lich_thi_id"] = lich_thi_id
                alloc_out["ca_thi_id"] = ca_thi_id
                if p_alloc["ghi_chu"] is not None:
                    alloc_out["ghi_chu"] = p_alloc["ghi_chu"]
                persisted_allocs.append(alloc_out)

            shift_out = dict(p_shift["raw"])
            shift_out["ca_thi_id"] = ca_thi_id
            shift_out["allocations"] = persisted_allocs
            persisted_shifts.append(shift_out)

        # 4. Cập nhật trạng thái kỳ thi sang 'da_xep_lich'
        db.execute(
            SQL_UPDATE_EXAM_STATUS,
            {"ky_thi_id": exam_id, "trang_thai": status_val},
        )

    return {
        "ky_thi_id": exam_id,
        "algorithm": algo,
        "ca_thi_deleted": ca_thi_deleted,
        "ca_thi_inserted": ca_thi_inserted,
        "lich_thi_inserted": lich_thi_inserted,
        "trang_thai": status_val,
        "shifts": persisted_shifts,
    }

