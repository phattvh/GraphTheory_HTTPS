"""Tầng dịch vụ điều phối xếp lịch thi (Scheduler Service - UC08).

Ngày 8 (UC08.1):
- Trích xuất tập đỉnh V (môn học + sĩ số) và tập cạnh E + trọng số W (cặp môn xung đột)
  trực tiếp từ PostgreSQL bằng truy vấn SQL Self-Join tối ưu theo `ky_thi_id`.
- Tận dụng 2 composite indexes trên bảng `dang_ky_thi`:
  + `idx_dang_ky_thi_ky_thi_mon (ky_thi_id, mon_hoc_id)`
  + `idx_dang_ky_thi_ky_thi_sv (ky_thi_id, sinh_vien_id)`
- Dựng đối tượng `nx.Graph` tương thích 100% với tầng thuật toán thuần túy
  (`coloring.py`, `room_allocator.py`, `verifier.py`), đồng thời giữ sẵn `mon_hoc_id`
  trên từng đỉnh để phục vụ bước ghi bảng `lich_thi` (Ngày 9–10).

Ngày 9 (UC08 - TV1 & TV3):
- TV1: Điều phối pipeline Tô màu -> FFD/Overflow -> Verifier -> Enrich khóa ngoại.
- TV3: Quy đổi `stt_ca` sang `ngay_thi`, `gio_bat_dau`, `gio_ket_thuc` dựa trên
  `ngay_bat_dau`, `ngay_ket_thuc` và `so_ca_moi_ngay` theo công thức:
  `ngay_thi = ngay_bat_dau + floor((stt_ca - 1) / so_ca_moi_ngay)`,
  khung giờ thứ `((stt_ca - 1) mod so_ca_moi_ngay) + 1`.
"""

from datetime import date, datetime, time as dt_time, timedelta
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import networkx as nx
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.algorithms import (
    allocate_graph_schedule_with_overflow,
    compare_coloring_algorithms,
    compute_student_daily_exam_distribution,
    dsatur_coloring,
    get_graph_metrics,
    get_top_degree_courses,
    verify_schedule,
    welsh_powell_coloring,
)


# Truy vấn 1: Trích xuất tập đỉnh V và sĩ số đăng ký theo kỳ thi
SQL_FETCH_GRAPH_NODES = text(
    """
    SELECT
        m.id AS mon_hoc_id,
        m.ma_mon,
        m.ten_mon,
        COUNT(DISTINCT dk.sinh_vien_id) AS so_luong_sv
    FROM mon_hoc m
    JOIN dang_ky_thi dk ON m.id = dk.mon_hoc_id
    WHERE dk.ky_thi_id = :ky_thi_id
    GROUP BY m.id, m.ma_mon, m.ten_mon
    ORDER BY so_luong_sv DESC, m.ma_mon ASC
    """
)

# Truy vấn 2: Self-Join tối ưu trích xuất tập cạnh E và trọng số xung đột W
# Điều kiện dk1.mon_hoc_id < dk2.mon_hoc_id loại bỏ cạnh tự khuyên (u = v)
# và loại trừ cạnh lặp đối xứng (u, v) <-> (v, u) của đồ thị vô hướng.
SQL_FETCH_GRAPH_EDGES = text(
    """
    SELECT
        m1.id AS mon_u_id,
        m1.ma_mon AS mon_u,
        m2.id AS mon_v_id,
        m2.ma_mon AS mon_v,
        COUNT(DISTINCT dk1.sinh_vien_id) AS trong_so_xung_dot
    FROM dang_ky_thi dk1
    JOIN dang_ky_thi dk2
      ON dk1.sinh_vien_id = dk2.sinh_vien_id
     AND dk1.ky_thi_id    = dk2.ky_thi_id
     AND dk1.mon_hoc_id   < dk2.mon_hoc_id
    JOIN mon_hoc m1 ON m1.id = dk1.mon_hoc_id
    JOIN mon_hoc m2 ON m2.id = dk2.mon_hoc_id
    WHERE dk1.ky_thi_id = :ky_thi_id
    GROUP BY m1.id, m1.ma_mon, m2.id, m2.ma_mon
    ORDER BY trong_so_xung_dot DESC, m1.ma_mon ASC, m2.ma_mon ASC
    """
)

SQL_CHECK_EXAM_EXISTS = text(
    """
    SELECT id FROM ky_thi WHERE id = :ky_thi_id LIMIT 1
    """
)


MAX_PG_BIGINT = 9_223_372_036_854_775_807


def _validate_ky_thi_id(ky_thi_id: Any) -> int:
    """Kiểm tra tính hợp lệ của tham số ky_thi_id trong phạm vi BIGINT dương của PostgreSQL."""
    if isinstance(ky_thi_id, bool) or not isinstance(ky_thi_id, int):
        raise ValueError(f"ky_thi_id không hợp lệ (cần số nguyên dương): {ky_thi_id!r}")
    if ky_thi_id <= 0 or ky_thi_id > MAX_PG_BIGINT:
        raise ValueError(
            f"ky_thi_id phải nằm trong khoảng [1, {MAX_PG_BIGINT}], nhận được: {ky_thi_id}"
        )
    return ky_thi_id


def fetch_conflict_graph_nodes(db: Session, ky_thi_id: int) -> List[Dict[str, Any]]:
    """Trích xuất tập đỉnh V (các môn thi có sinh viên đăng ký) từ PostgreSQL.

    Args:
        db: SQLAlchemy Session kết nối tới PostgreSQL.
        ky_thi_id: Khóa chính ID của kỳ thi cần xếp lịch.

    Returns:
        Danh sách dict [{'mon_hoc_id', 'ma_mon', 'ten_mon', 'size'}],
        sắp xếp giảm dần theo số lượng sinh viên dự thi.
    """
    exam_id = _validate_ky_thi_id(ky_thi_id)
    rows = db.execute(SQL_FETCH_GRAPH_NODES, {"ky_thi_id": exam_id}).mappings().all()

    return [
        {
            "mon_hoc_id": int(row["mon_hoc_id"]),
            "ma_mon": str(row["ma_mon"]).strip(),
            "ten_mon": str(row["ten_mon"] or "").strip(),
            "size": int(row["so_luong_sv"]),
        }
        for row in rows
    ]


def fetch_conflict_graph_edges(db: Session, ky_thi_id: int) -> List[Dict[str, Any]]:
    """Trích xuất tập cạnh E và trọng số xung đột W bằng truy vấn SQL Self-Join.

    Args:
        db: SQLAlchemy Session kết nối tới PostgreSQL.
        ky_thi_id: Khóa chính ID của kỳ thi cần xếp lịch.

    Returns:
        Danh sách dict [{'mon_u_id', 'mon_u', 'mon_v_id', 'mon_v', 'weight'}],
        sắp xếp giảm dần theo số lượng sinh viên thi chung.
    """
    exam_id = _validate_ky_thi_id(ky_thi_id)
    rows = db.execute(SQL_FETCH_GRAPH_EDGES, {"ky_thi_id": exam_id}).mappings().all()

    return [
        {
            "mon_u_id": int(row["mon_u_id"]),
            "mon_u": str(row["mon_u"]).strip(),
            "mon_v_id": int(row["mon_v_id"]),
            "mon_v": str(row["mon_v"]).strip(),
            "weight": int(row["trong_so_xung_dot"]),
        }
        for row in rows
    ]


def build_conflict_graph_from_db(
    db: Session,
    ky_thi_id: int,
    *,
    verify_exam_exists: bool = True,
) -> nx.Graph:
    """Dựng đồ thị xung đột G = (V, E, W) trực tiếp từ PostgreSQL theo `ky_thi_id`.

    Mỗi đỉnh dùng `ma_mon` làm định danh (`node_id`) và lưu đầy đủ thuộc tính:
    `mon_hoc_id` (BIGINT PK), `ma_mon`, `ten_mon`, `size` (số thí sinh).
    Mỗi cạnh vô hướng `(mon_u, mon_v)` mang trọng số `weight` (số SV thi chung).

    Args:
        db: SQLAlchemy Session kết nối tới PostgreSQL.
        ky_thi_id: ID kỳ thi cần dựng đồ thị.
        verify_exam_exists: Có chạy truy vấn kiểm tra tồn tại `ky_thi` hay không
            (truyền `False` khi caller đã xác thực kỳ thi trước đó để tránh query lặp).

    Returns:
        nx.Graph: Đồ thị xung đột hoàn chỉnh sẵn sàng cho DSatur / Welsh-Powell / FFD / Verifier.

    Raises:
        ValueError: Nếu `ky_thi_id` không hợp lệ hoặc không tồn tại trong bảng `ky_thi`.
    """
    exam_id = _validate_ky_thi_id(ky_thi_id)

    if verify_exam_exists:
        exam_exists = db.execute(SQL_CHECK_EXAM_EXISTS, {"ky_thi_id": exam_id}).first()
        if exam_exists is None:
            raise ValueError(f"Không tìm thấy kỳ thi có id={exam_id} trong cơ sở dữ liệu.")

    nodes = fetch_conflict_graph_nodes(db, exam_id)
    edges = fetch_conflict_graph_edges(db, exam_id)

    G = nx.Graph()

    for node in nodes:
        G.add_node(
            node["ma_mon"],
            mon_hoc_id=node["mon_hoc_id"],
            ma_mon=node["ma_mon"],
            ten_mon=node["ten_mon"],
            size=node["size"],
        )

    for edge in edges:
        G.add_edge(
            edge["mon_u"],
            edge["mon_v"],
            weight=edge["weight"],
        )

    return G


SUPPORTED_ALGORITHMS = frozenset({"DSATUR", "WELSH_POWELL"})


class ExamNotFoundError(LookupError):
    """Ngoại lệ khi không tìm thấy kỳ thi theo ID trong CSDL."""


class SchedulingBusinessError(ValueError):
    """Ngoại lệ nghiệp vụ khi không đủ điều kiện xếp lịch (0 đăng ký, 0 phòng, vi phạm ràng buộc)."""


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


SQL_FETCH_EXAM_BY_ID = text(
    """
    SELECT id, ma_ky_thi, ngay_bat_dau, ngay_ket_thuc, so_ca_moi_ngay, trang_thai
    FROM ky_thi
    WHERE id = :ky_thi_id
    LIMIT 1
    """
)

SQL_LOCK_EXAM_BY_ID = text(
    """
    SELECT id FROM ky_thi WHERE id = :ky_thi_id FOR UPDATE
    """
)

SQL_FETCH_ACTIVE_ROOMS = text(
    """
    SELECT id, ma_phong, ten_phong, suc_chua, dang_su_dung
    FROM phong_thi
    WHERE dang_su_dung = TRUE
    ORDER BY suc_chua DESC, ma_phong ASC
    """
)


def fetch_active_rooms(db: Session) -> List[Dict[str, Any]]:
    """Đọc toàn bộ danh mục phòng thi đang hoạt động (`dang_su_dung = TRUE`) từ PostgreSQL.

    Sắp xếp giảm dần theo `suc_chua`, tăng dần theo `ma_phong` để tối ưu FFD.
    """
    active_rooms = db.execute(SQL_FETCH_ACTIVE_ROOMS).mappings().all()
    return [
        {
            "id": int(r["id"]),
            "ma_phong": str(r["ma_phong"]).strip(),
            "ten_phong": str(r["ten_phong"] or "").strip(),
            "suc_chua": int(r["suc_chua"]),
            "dang_su_dung": bool(r["dang_su_dung"]),
        }
        for r in active_rooms
    ]


def execute_scheduling_pipeline(
    G: nx.Graph,
    rooms: List[Dict[str, Any]],
    algorithm: str = "DSATUR",
    *,
    allow_room_splitting: bool = True,
    allow_shift_spilling: bool = True,
    ngay_bat_dau: Optional[Union[date, str]] = None,
    so_ca_moi_ngay: int = 4,
    ngay_ket_thuc: Optional[Union[date, str]] = None,
    custom_shift_slots: Optional[Sequence[Tuple[dt_time, dt_time]]] = None,
) -> Dict[str, Any]:
    """Thực thi pipeline xếp lịch lõi (Thuần thuật toán, không phụ thuộc SQLAlchemy Session).

    Luồng thực thi:
        Đồ thị xung đột G=(V, E, W) & danh mục phòng P
        -> Thống kê đồ thị (`get_graph_metrics`)
        -> Tô màu (`DSATUR` hoặc `WELSH_POWELL`)
        -> Phân phòng FFD + xử lý tràn sức chứa (`allocate_graph_schedule_with_overflow`)
        -> Kiểm chứng 3 ràng buộc cứng (`verify_schedule` Quality Gate)
        -> Enrich khóa ngoại (`mon_hoc_id`, `phong_thi_id`) & quy đổi `stt_ca` sang
           (`ngay_thi`, `gio_bat_dau`, `gio_ket_thuc`) khi có `ngay_bat_dau`.

    Raises:
        ValueError: Nếu `algorithm` hoặc thông số ngày/ca không hợp lệ.
        SchedulingBusinessError: Nếu đồ thị rỗng, không có phòng khả dụng,
            không vượt qua `verify_schedule`, hoặc số ca vượt quá `ngay_ket_thuc`.
    """
    algo = str(algorithm or "").strip().upper()
    if algo not in SUPPORTED_ALGORITHMS:
        supported_str = ", ".join(sorted(SUPPORTED_ALGORITHMS))
        raise ValueError(
            f"Thuật toán '{algorithm}' không được hỗ trợ. Chỉ chấp nhận: {supported_str}."
        )

    if ngay_bat_dau is not None:
        start_date_checked = _coerce_date(ngay_bat_dau, "ngay_bat_dau")
        n_checked = _validate_so_ca_moi_ngay(so_ca_moi_ngay)
        end_date_checked = (
            _coerce_date(ngay_ket_thuc, "ngay_ket_thuc") if ngay_ket_thuc is not None else None
        )
        if end_date_checked is not None and end_date_checked < start_date_checked:
            raise ValueError(
                f"ngay_ket_thuc ({end_date_checked.isoformat()}) không được nhỏ hơn "
                f"ngay_bat_dau ({start_date_checked.isoformat()})."
            )
        checked_slots = build_daily_shift_slots(n_checked, custom_slots=custom_shift_slots)
    else:
        start_date_checked = None
        n_checked = so_ca_moi_ngay
        end_date_checked = None
        checked_slots = None

    if G is None or G.number_of_nodes() == 0:
        raise SchedulingBusinessError("Đồ thị xung đột rỗng, chưa có môn thi để xếp lịch.")

    has_usable_room = False
    if rooms:
        for room in rooms:
            if not isinstance(room, dict):
                continue
            if room.get("dang_su_dung", True) is False:
                continue
            code = str(room.get("ma_phong") or "").strip()
            raw_cap = room.get("suc_chua")
            if raw_cap is None:
                raw_cap = room.get("capacity", 0)
            try:
                cap = int(raw_cap) if (raw_cap is not None and not isinstance(raw_cap, bool)) else 0
            except (ValueError, TypeError):
                cap = 0
            if code and cap > 0:
                has_usable_room = True
                break

    if not has_usable_room:
        raise SchedulingBusinessError(
            "Không có phòng thi nào đang ở trạng thái sử dụng (dang_su_dung=True)."
        )

    # Lập bảng tra cứu khóa ngoại phong_thi.id theo ma_phong để enrich vào từng bản ghi phân phòng
    room_id_by_code: Dict[str, int] = {}
    for room in rooms:
        code = str(room.get("ma_phong", "")).strip()
        raw_id = room.get("id")
        if code and isinstance(raw_id, int) and not isinstance(raw_id, bool):
            room_id_by_code[code] = raw_id

    graph_metrics = get_graph_metrics(G)

    t_color = time.perf_counter()
    coloring = dsatur_coloring(G) if algo == "DSATUR" else welsh_powell_coloring(G)
    coloring_ms = round((time.perf_counter() - t_color) * 1000.0, 3)

    t_alloc = time.perf_counter()
    allocation = allocate_graph_schedule_with_overflow(
        G,
        coloring["color_map"],
        rooms,
        allow_room_splitting=allow_room_splitting,
        allow_shift_spilling=allow_shift_spilling,
    )
    allocation_ms = round((time.perf_counter() - t_alloc) * 1000.0, 3)

    t_verify = time.perf_counter()
    verifier_report = verify_schedule(G, allocation, rooms=rooms)
    verification_ms = round((time.perf_counter() - t_verify) * 1000.0, 3)

    if not verifier_report.get("is_valid", False):
        errors = verifier_report.get("errors") or []
        detail = "; ".join(str(e) for e in errors[:5]) or "Không vượt qua kiểm chứng lịch thi."
        raise SchedulingBusinessError(f"Xếp lịch không hợp lệ: {detail}")

    shifts_list: List[Dict[str, Any]] = []
    used_room_codes: set[str] = set()
    shifts_allocation = allocation.get("shifts_allocation") or {}

    for shift_id in sorted(shifts_allocation.keys(), key=lambda x: int(x)):
        shift_data = shifts_allocation[shift_id]
        raw_allocs = shift_data.get("allocations") or []
        enriched_allocs: List[Dict[str, Any]] = []

        for item in raw_allocs:
            ma_mon = str(item.get("ma_mon", "")).strip()
            ma_phong = str(item.get("ma_phong", "")).strip()
            if ma_phong:
                used_room_codes.add(ma_phong)

            enriched = dict(item)
            if ma_mon and G.has_node(ma_mon) and "mon_hoc_id" in G.nodes[ma_mon]:
                enriched["mon_hoc_id"] = int(G.nodes[ma_mon]["mon_hoc_id"])
            if ma_phong in room_id_by_code:
                enriched["phong_thi_id"] = room_id_by_code[ma_phong]
            enriched_allocs.append(enriched)

        shifts_list.append(
            {
                "stt_ca": int(shift_id),
                "total_courses": len({a.get("ma_mon") for a in enriched_allocs if a.get("ma_mon")}),
                "total_students": sum(int(a.get("so_sinh_vien", 0)) for a in enriched_allocs),
                "rooms_used": len({a.get("ma_phong") for a in enriched_allocs if a.get("ma_phong")}),
                "allocations": enriched_allocs,
            }
        )

    if start_date_checked is not None:
        shifts_list = enrich_shifts_with_datetime(
            shifts_list,
            start_date_checked,
            n_checked,
            ngay_ket_thuc=end_date_checked,
            custom_slots=checked_slots,
        )

    total_students = sum(int(G.nodes[n].get("size", 0)) for n in G.nodes())

    return {
        "algorithm": algo,
        "total_courses": G.number_of_nodes(),
        "total_edges": G.number_of_edges(),
        "total_students": total_students,
        "total_shifts": int(allocation.get("total_shifts", len(shifts_list))),
        "total_rooms_used": len(used_room_codes),
        "avg_room_utilization_percent": round(
            float(allocation.get("overall_avg_utilization", 0.0)) * 100.0, 2
        ),
        "split_courses_count": int(allocation.get("total_split_courses", 0)),
        "spilled_courses_count": int(allocation.get("total_spilled_courses", 0)),
        "is_valid": bool(verifier_report.get("is_valid", False)),
        "shifts": shifts_list,
        "verifier": verifier_report,
        "final_color_map": allocation.get("final_color_map") or coloring["color_map"],
        "spilled_events": allocation.get("spilled_events") or [],
        "graph_metrics": graph_metrics,
        "stage_timings_ms": {
            "coloring_ms": coloring_ms,
            "allocation_ms": allocation_ms,
            "verification_ms": verification_ms,
        },
    }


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


def run_exam_schedule(
    db: Session,
    ky_thi_id: int,
    algorithm: str = "DSATUR",
    *,
    allow_room_splitting: bool = True,
    allow_shift_spilling: bool = True,
    persist: bool = True,
) -> Dict[str, Any]:
    """Điều phối luồng xếp lịch tự động cho kỳ thi (UC08 - Ngày 8–10).

    Luồng thực thi:
        PostgreSQL (`ky_thi`, `dang_ky_thi`, `phong_thi`)
        -> Dựng đồ thị xung đột (`build_conflict_graph_from_db`)
        -> Đọc phòng khả dụng (`fetch_active_rooms`)
        -> Thực thi pipeline (`execute_scheduling_pipeline`: Tô màu -> FFD/Overflow -> Verifier
           -> Enrich IDs & Quy đổi `stt_ca` sang `ngay_thi`, `gio_bat_dau`, `gio_ket_thuc`)
        -> Nếu `persist=True`: Lưu nguyên tử vào PostgreSQL qua `persist_exam_schedule`
           (`transactional_scope(db)`: DELETE cũ -> INSERT `ca_thi`/`lich_thi` mới -> UPDATE `da_xep_lich`).

    Args:
        db: SQLAlchemy Session kết nối tới PostgreSQL.
        ky_thi_id: ID kỳ thi cần xếp lịch.
        algorithm: Tên thuật toán tô màu ("DSATUR" hoặc "WELSH_POWELL").
        allow_room_splitting: Bật/tắt cơ chế chia phòng khi sĩ số vượt 1 phòng.
        allow_shift_spilling: Bật/tắt cơ chế tách ca khi ca thi quá tải tổng sức chứa.
        persist: Có lưu kết quả xuống bảng `ca_thi`/`lich_thi` và cập nhật `da_xep_lich` hay không
            (mặc định `True`; truyền `False` cho chế độ chạy thử / đối chứng dry-run).

    Returns:
        Dict kết quả xếp lịch tương thích 100% với schema `ScheduleRunResponse`,
        đồng thời chứa sẵn `ca_thi_id`, `lich_thi_id`, `mon_hoc_id`, `phong_thi_id`,
        `ngay_thi`, `gio_bat_dau`, `gio_ket_thuc`, `persisted`, `trang_thai`.

    Raises:
        ValueError: Nếu `ky_thi_id` hoặc `algorithm` không hợp lệ.
        ExamNotFoundError: Nếu không tìm thấy kỳ thi có `id=ky_thi_id`.
        SchedulingBusinessError: Nếu kỳ thi chưa có đăng ký, chưa có phòng khả dụng,
            số ca vượt quá quỹ ngày thi, hoặc kết quả không vượt qua `verify_schedule`.
    """
    exam_id = _validate_ky_thi_id(ky_thi_id)

    algo = str(algorithm or "").strip().upper()
    if algo not in SUPPORTED_ALGORITHMS:
        supported_str = ", ".join(sorted(SUPPORTED_ALGORITHMS))
        raise ValueError(
            f"Thuật toán '{algorithm}' không được hỗ trợ. Chỉ chấp nhận: {supported_str}."
        )

    t0 = time.perf_counter()

    exam_row = db.execute(SQL_FETCH_EXAM_BY_ID, {"ky_thi_id": exam_id}).mappings().first()
    if exam_row is None:
        raise ExamNotFoundError(
            f"Không tìm thấy kỳ thi có id={exam_id} trong cơ sở dữ liệu."
        )
    ma_ky_thi = str(exam_row["ma_ky_thi"]).strip()
    ngay_bat_dau = _coerce_date(exam_row["ngay_bat_dau"], "ngay_bat_dau")
    ngay_ket_thuc = _coerce_date(exam_row["ngay_ket_thuc"], "ngay_ket_thuc")
    so_ca_moi_ngay = int(exam_row["so_ca_moi_ngay"])

    t_graph = time.perf_counter()
    G = build_conflict_graph_from_db(db, exam_id, verify_exam_exists=False)
    graph_build_ms = round((time.perf_counter() - t_graph) * 1000.0, 3)

    if G.number_of_nodes() == 0:
        raise SchedulingBusinessError(
            f"Kỳ thi '{ma_ky_thi}' chưa có dữ liệu đăng ký thi để xếp lịch."
        )

    rooms_payload = fetch_active_rooms(db)
    if not rooms_payload:
        raise SchedulingBusinessError(
            "Không có phòng thi nào đang ở trạng thái sử dụng (dang_su_dung=True)."
        )

    pipeline_result = execute_scheduling_pipeline(
        G,
        rooms_payload,
        algorithm=algo,
        allow_room_splitting=allow_room_splitting,
        allow_shift_spilling=allow_shift_spilling,
        ngay_bat_dau=ngay_bat_dau,
        so_ca_moi_ngay=so_ca_moi_ngay,
        ngay_ket_thuc=ngay_ket_thuc,
    )

    final_shifts = pipeline_result["shifts"]
    persist_ms = 0.0
    ca_thi_inserted = 0
    lich_thi_inserted = 0
    persisted = False
    raw_status = exam_row.get("trang_thai")
    exam_status = str(raw_status).strip() if raw_status is not None else None

    if persist:
        t_persist = time.perf_counter()
        persist_summary = persist_exam_schedule(
            db,
            exam_id,
            algo,
            final_shifts,
            new_status="da_xep_lich",
        )
        persist_ms = round((time.perf_counter() - t_persist) * 1000.0, 3)
        final_shifts = persist_summary["shifts"]
        ca_thi_inserted = persist_summary["ca_thi_inserted"]
        lich_thi_inserted = persist_summary["lich_thi_inserted"]
        exam_status = persist_summary["trang_thai"]
        persisted = True

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    stage_timings = {
        "graph_build_ms": graph_build_ms,
        **pipeline_result["stage_timings_ms"],
        "persist_ms": persist_ms,
        "total_ms": elapsed_ms,
    }

    return {
        "ky_thi_id": int(exam_row["id"]),
        "ma_ky_thi": ma_ky_thi,
        "ngay_bat_dau": ngay_bat_dau,
        "ngay_ket_thuc": ngay_ket_thuc,
        "so_ca_moi_ngay": so_ca_moi_ngay,
        "algorithm": pipeline_result["algorithm"],
        "total_courses": pipeline_result["total_courses"],
        "total_edges": pipeline_result["total_edges"],
        "total_students": pipeline_result["total_students"],
        "total_shifts": pipeline_result["total_shifts"],
        "total_rooms_used": pipeline_result["total_rooms_used"],
        "avg_room_utilization_percent": pipeline_result["avg_room_utilization_percent"],
        "split_courses_count": pipeline_result["split_courses_count"],
        "spilled_courses_count": pipeline_result["spilled_courses_count"],
        "is_valid": pipeline_result["is_valid"],
        "execution_time_ms": elapsed_ms,
        "shifts": final_shifts,
        "verifier": pipeline_result["verifier"],
        "graph_metrics": pipeline_result["graph_metrics"],
        "stage_timings_ms": stage_timings,
        "persisted": persisted,
        "ca_thi_inserted": ca_thi_inserted,
        "lich_thi_inserted": lich_thi_inserted,
        "trang_thai": exam_status,
    }


def benchmark_exam_algorithms(
    db: Session,
    ky_thi_id: int,
    *,
    allow_room_splitting: bool = True,
    allow_shift_spilling: bool = True,
) -> Dict[str, Any]:
    """Chạy đối chứng đồng thời DSatur và Welsh–Powell trên cùng một kỳ thi (UC08, UC14 - Ngày 11).

    Đặc điểm:
    - Chỉ đọc CSDL 1 lần duy nhất (`ky_thi`, `dang_ky_thi`, `phong_thi`) để so sánh công bằng tuyệt đối.
    - 100% Dry-Run: tuyệt đối không ghi/xóa `ca_thi`, `lich_thi` và không làm thay đổi `ky_thi.trang_thai`.
    - Báo cáo đồng thời cả 2 tầng chỉ số:
      1. Tầng tô màu đồ thị thuần (`compare_coloring_algorithms`): số màu chi(G) và thời gian tô màu (ms).
      2. Tầng xếp lịch đầy đủ (`execute_scheduling_pipeline`): số ca thực tế sau FFD/Overflow,
         tỷ lệ lấp đầy phòng (%), số môn chia phòng/tách ca, thời gian toàn pipeline (ms) và `is_valid`.

    Raises:
        ValueError: Nếu `ky_thi_id` không hợp lệ.
        ExamNotFoundError: Nếu không tìm thấy kỳ thi có `id=ky_thi_id`.
        SchedulingBusinessError: Nếu kỳ thi chưa có đăng ký, chưa có phòng khả dụng,
            hoặc một trong 2 thuật toán không vượt qua `verify_schedule`.
    """
    exam_id = _validate_ky_thi_id(ky_thi_id)

    exam_row = db.execute(SQL_FETCH_EXAM_BY_ID, {"ky_thi_id": exam_id}).mappings().first()
    if exam_row is None:
        raise ExamNotFoundError(
            f"Không tìm thấy kỳ thi có id={exam_id} trong cơ sở dữ liệu."
        )
    ma_ky_thi = str(exam_row["ma_ky_thi"]).strip()
    ngay_bat_dau = _coerce_date(exam_row["ngay_bat_dau"], "ngay_bat_dau")
    so_ca_moi_ngay = int(exam_row["so_ca_moi_ngay"])

    t_graph = time.perf_counter()
    G = build_conflict_graph_from_db(db, exam_id, verify_exam_exists=False)
    graph_build_ms = round((time.perf_counter() - t_graph) * 1000.0, 3)

    if G.number_of_nodes() == 0:
        raise SchedulingBusinessError(
            f"Kỳ thi '{ma_ky_thi}' chưa có dữ liệu đăng ký thi để chạy đối chứng."
        )

    rooms_payload = fetch_active_rooms(db)
    if not rooms_payload:
        raise SchedulingBusinessError(
            "Không có phòng thi nào đang ở trạng thái sử dụng (dang_su_dung=True)."
        )

    # 1. Đối chứng tầng tô màu đồ thị thuần (sắc số chi(G) & thời gian tô màu thuần)
    coloring_cmp = compare_coloring_algorithms(G)
    cmp_meta = coloring_cmp["comparison"]

    # 2. Chạy pipeline đầy đủ (Tô màu -> FFD/Overflow -> Verifier) ở chế độ Dry-Run (không kiểm biên ngay_ket_thuc
    #    để vẫn đo được số ca thực tế của thuật toán kém tối ưu hơn khi đối chiếu).
    graph_metrics: Optional[Dict[str, Any]] = None

    def _run_pipeline_timed(algo_name: str, chromatic_colors: int, coloring_ms: float) -> Dict[str, Any]:
        nonlocal graph_metrics
        t_start = time.perf_counter()
        pipe = execute_scheduling_pipeline(
            G,
            rooms_payload,
            algorithm=algo_name,
            allow_room_splitting=allow_room_splitting,
            allow_shift_spilling=allow_shift_spilling,
            ngay_bat_dau=ngay_bat_dau,
            so_ca_moi_ngay=so_ca_moi_ngay,
            ngay_ket_thuc=None,
        )
        pipeline_ms = round((time.perf_counter() - t_start) * 1000.0, 4)
        if graph_metrics is None:
            graph_metrics = pipe.get("graph_metrics")
        conflicts_count = int(
            (pipe.get("verifier") or {})
            .get("checks", {})
            .get("conflicts", {})
            .get("conflicts_count", 0)
        )
        return {
            "algorithm": algo_name,
            "chromatic_colors": int(chromatic_colors),
            "total_shifts": int(pipe["total_shifts"]),
            "total_rooms_used": int(pipe["total_rooms_used"]),
            "avg_room_utilization_percent": float(pipe["avg_room_utilization_percent"]),
            "split_courses_count": int(pipe["split_courses_count"]),
            "spilled_courses_count": int(pipe["spilled_courses_count"]),
            "coloring_time_ms": round(float(coloring_ms), 4),
            "pipeline_time_ms": pipeline_ms,
            "is_valid": bool(pipe["is_valid"]),
            "conflicts_count": conflicts_count,
        }

    dsatur_metrics = _run_pipeline_timed(
        "DSATUR",
        cmp_meta["dsatur_colors"],
        cmp_meta["dsatur_time_ms"],
    )
    wp_metrics = _run_pipeline_timed(
        "WELSH_POWELL",
        cmp_meta["welsh_powell_colors"],
        cmp_meta["welsh_powell_time_ms"],
    )

    dsatur_shifts = dsatur_metrics["total_shifts"]
    wp_shifts = wp_metrics["total_shifts"]
    shift_diff = wp_shifts - dsatur_shifts
    if dsatur_shifts < wp_shifts:
        schedule_winner = "DSATUR"
    elif dsatur_shifts > wp_shifts:
        schedule_winner = "WELSH_POWELL"
    else:
        schedule_winner = "TIE"

    total_students = sum(int(G.nodes[n].get("size", 0)) for n in G.nodes())
    if graph_metrics is None:
        graph_metrics = get_graph_metrics(G)

    return {
        "ky_thi_id": int(exam_row["id"]),
        "ma_ky_thi": ma_ky_thi,
        "total_courses": G.number_of_nodes(),
        "total_edges": G.number_of_edges(),
        "total_students": total_students,
        "graph_build_ms": graph_build_ms,
        "graph_metrics": graph_metrics,
        "dsatur": dsatur_metrics,
        "welsh_powell": wp_metrics,
        "comparison": {
            "dsatur_colors": int(cmp_meta["dsatur_colors"]),
            "welsh_powell_colors": int(cmp_meta["welsh_powell_colors"]),
            "color_difference": int(cmp_meta["color_difference"]),
            "dsatur_shifts": dsatur_shifts,
            "welsh_powell_shifts": wp_shifts,
            "shift_difference": shift_diff,
            "coloring_winner": str(cmp_meta["winner"]),
            "schedule_winner": schedule_winner,
            "dsatur_coloring_ms": dsatur_metrics["coloring_time_ms"],
            "welsh_powell_coloring_ms": wp_metrics["coloring_time_ms"],
            "dsatur_pipeline_ms": dsatur_metrics["pipeline_time_ms"],
            "welsh_powell_pipeline_ms": wp_metrics["pipeline_time_ms"],
            "both_valid": bool(dsatur_metrics["is_valid"] and wp_metrics["is_valid"]),
        },
    }


# Bảng màu phân biệt cho các ca thi trên Cytoscape.js (đồng bộ 5 màu đầu với web/js/admin/graph.js)
CYTOSCAPE_SHIFT_COLOR_PALETTE: Tuple[Tuple[str, str], ...] = (
    ("#2563EB", "#1E3A8A"),  # Ca 1 - Blue
    ("#10B981", "#065F46"),  # Ca 2 - Emerald
    ("#F59E0B", "#92400E"),  # Ca 3 - Amber
    ("#8B5CF6", "#5B21B6"),  # Ca 4 - Violet
    ("#EC4899", "#9D174D"),  # Ca 5 - Pink
    ("#06B6D4", "#155E75"),  # Ca 6 - Cyan
    ("#EF4444", "#991B1B"),  # Ca 7 - Red
    ("#84CC16", "#3F6212"),  # Ca 8 - Lime
    ("#F97316", "#9A3412"),  # Ca 9 - Orange
    ("#6366F1", "#3730A3"),  # Ca 10 - Indigo
)
UNCOLORED_NODE_COLORS: Tuple[str, str] = ("#CBD5E1", "#64748B")

SQL_FETCH_EXAM_GRAPH_META = text(
    """
    SELECT id, ma_ky_thi, ten_ky_thi, trang_thai
    FROM ky_thi
    WHERE id = :ky_thi_id
    LIMIT 1
    """
)

SQL_FETCH_EXAM_GRAPH_ASSIGNMENTS = text(
    """
    SELECT
        m.ma_mon,
        ct.stt_ca,
        ct.ngay_thi,
        ct.gio_bat_dau,
        ct.gio_ket_thuc,
        ct.thuat_toan,
        p.ma_phong
    FROM ca_thi ct
    JOIN lich_thi lt ON lt.ca_thi_id = ct.id
    JOIN mon_hoc m ON m.id = lt.mon_hoc_id
    JOIN phong_thi p ON p.id = lt.phong_thi_id
    WHERE ct.ky_thi_id = :ky_thi_id
    ORDER BY ct.stt_ca ASC, m.ma_mon ASC, p.ma_phong ASC
    """
)


def _coerce_time_value(value: Any) -> Optional[dt_time]:
    """Chuẩn hóa giá trị giờ từ PostgreSQL (`datetime.time`) hoặc SQLite (`str` HH:MM[:SS])."""
    if value is None:
        return None
    if isinstance(value, dt_time) and not isinstance(value, datetime):
        return value
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        return dt_time.fromisoformat(raw[:8] if len(raw) >= 8 else raw)
    raise ValueError(f"Giá trị giờ thi không hợp lệ: {value!r}")


def get_shift_node_colors(stt_ca: Optional[int]) -> Tuple[str, str]:
    """Trả về cặp màu `(color, borderColor)` tương ứng với `stt_ca` cho Cytoscape.js."""
    if stt_ca is None or isinstance(stt_ca, bool) or not isinstance(stt_ca, int) or stt_ca <= 0:
        return UNCOLORED_NODE_COLORS
    return CYTOSCAPE_SHIFT_COLOR_PALETTE[(stt_ca - 1) % len(CYTOSCAPE_SHIFT_COLOR_PALETTE)]


def get_exam_conflict_graph_payload(db: Session, ky_thi_id: int) -> Dict[str, Any]:
    """Trích xuất đồ thị xung đột G=(V,E,W) kèm phân ca/màu/phòng theo cấu trúc Cytoscape.js (UC09 - TV3 Ngày 10).

    Args:
        db: SQLAlchemy Session kết nối tới CSDL.
        ky_thi_id: ID kỳ thi cần lấy đồ thị.

    Returns:
        Dict tương thích 100% với `ExamGraphResponse` gồm `nodes` và `edges` chuẩn Cytoscape.js.

    Raises:
        ValueError: Nếu `ky_thi_id` nằm ngoài phạm vi BIGINT dương.
        ExamNotFoundError: Nếu không tìm thấy kỳ thi có `id=ky_thi_id`.
    """
    exam_id = _validate_ky_thi_id(ky_thi_id)

    exam_row = db.execute(SQL_FETCH_EXAM_GRAPH_META, {"ky_thi_id": exam_id}).mappings().first()
    if exam_row is None:
        raise ExamNotFoundError(
            f"Không tìm thấy kỳ thi có id={exam_id} trong cơ sở dữ liệu."
        )

    G = build_conflict_graph_from_db(db, exam_id, verify_exam_exists=False)
    graph_metrics = get_graph_metrics(G)

    assignment_rows = (
        db.execute(SQL_FETCH_EXAM_GRAPH_ASSIGNMENTS, {"ky_thi_id": exam_id}).mappings().all()
    )

    assignment_by_course: Dict[str, Dict[str, Any]] = {}
    used_shifts: set[int] = set()
    detected_algorithm: Optional[str] = None

    for row in assignment_rows:
        ma_mon = str(row["ma_mon"]).strip()
        stt_ca = int(row["stt_ca"])
        used_shifts.add(stt_ca)
        if detected_algorithm is None and row.get("thuat_toan"):
            detected_algorithm = str(row["thuat_toan"]).strip()

        if ma_mon not in assignment_by_course:
            assignment_by_course[ma_mon] = {
                "stt_ca": stt_ca,
                "ngay_thi": _coerce_date(row["ngay_thi"], "ngay_thi"),
                "gio_bat_dau": _coerce_time_value(row["gio_bat_dau"]),
                "gio_ket_thuc": _coerce_time_value(row["gio_ket_thuc"]),
                "rooms": [],
            }
        ma_phong = str(row["ma_phong"]).strip()
        if ma_phong and ma_phong not in assignment_by_course[ma_mon]["rooms"]:
            assignment_by_course[ma_mon]["rooms"].append(ma_phong)

    nodes_payload: List[Dict[str, Any]] = []
    shift_by_node: Dict[str, Optional[int]] = {}

    sorted_nodes = sorted(
        G.nodes(data=True),
        key=lambda item: (-G.degree(item[0]), str(item[0])),
    )
    for ma_mon, attrs in sorted_nodes:
        deg = int(G.degree(ma_mon))
        assigned = assignment_by_course.get(ma_mon)
        stt_ca = assigned["stt_ca"] if assigned else None
        shift_by_node[ma_mon] = stt_ca
        bg_color, border_color = get_shift_node_colors(stt_ca)

        nodes_payload.append(
            {
                "data": {
                    "id": ma_mon,
                    "label": ma_mon,
                    "mon_hoc_id": int(attrs.get("mon_hoc_id", 0)),
                    "ma_mon": ma_mon,
                    "ten_mon": str(attrs.get("ten_mon") or ""),
                    "so_sv": int(attrs.get("size", 0)),
                    "degree": deg,
                    "deg": deg,
                    "shift": stt_ca,
                    "stt_ca": stt_ca,
                    "ngay_thi": assigned["ngay_thi"] if assigned else None,
                    "gio_bat_dau": assigned["gio_bat_dau"] if assigned else None,
                    "gio_ket_thuc": assigned["gio_ket_thuc"] if assigned else None,
                    "rooms": list(assigned["rooms"]) if assigned else [],
                    "color": bg_color,
                    "borderColor": border_color,
                }
            }
        )

    edges_payload: List[Dict[str, Any]] = []
    conflict_edges_count = 0
    sorted_edges = sorted(
        G.edges(data=True),
        key=lambda e: (-int(e[2].get("weight", 0)), min(str(e[0]), str(e[1])), max(str(e[0]), str(e[1]))),
    )
    for idx, (u_raw, v_raw, attrs) in enumerate(sorted_edges, start=1):
        mon_u, mon_v = (str(u_raw), str(v_raw)) if str(u_raw) <= str(v_raw) else (str(v_raw), str(u_raw))
        weight = int(attrs.get("weight", 1))
        su = shift_by_node.get(mon_u)
        sv = shift_by_node.get(mon_v)
        same_shift_conflict = su is not None and sv is not None and su == sv
        if same_shift_conflict:
            conflict_edges_count += 1

        edges_payload.append(
            {
                "data": {
                    "id": f"e{idx}_{mon_u}_{mon_v}",
                    "source": mon_u,
                    "target": mon_v,
                    "mon_u": mon_u,
                    "mon_v": mon_v,
                    "weight": weight,
                    "trong_so_xung_dot": weight,
                    "weightLabel": f"{weight} SV",
                    "same_shift_conflict": same_shift_conflict,
                }
            }
        )

    is_colored = bool(nodes_payload) and all(
        shift_by_node.get(n["data"]["id"]) is not None for n in nodes_payload
    )

    return {
        "ky_thi_id": int(exam_row["id"]),
        "ma_ky_thi": str(exam_row["ma_ky_thi"]).strip(),
        "ten_ky_thi": str(exam_row["ten_ky_thi"]).strip(),
        "trang_thai": str(exam_row["trang_thai"]).strip(),
        "thuat_toan": detected_algorithm,
        "total_nodes": len(nodes_payload),
        "total_edges": len(edges_payload),
        "total_shifts": len(used_shifts),
        "is_colored": is_colored,
        "conflict_edges_count": conflict_edges_count,
        "graph_metrics": graph_metrics,
        "nodes": nodes_payload,
        "edges": edges_payload,
    }


SQL_FETCH_EXAM_STATS_COUNTS = text(
    """
    SELECT
        (SELECT COUNT(DISTINCT dk.sinh_vien_id) FROM dang_ky_thi dk WHERE dk.ky_thi_id = :ky_thi_id) AS total_students,
        (SELECT COUNT(*) FROM dang_ky_thi dk WHERE dk.ky_thi_id = :ky_thi_id) AS total_registrations,
        (SELECT COUNT(*) FROM phong_thi pt WHERE pt.dang_su_dung = TRUE) AS total_rooms
    """
)

SQL_FETCH_EXAM_SHIFT_BREAKDOWN = text(
    """
    SELECT
        ct.stt_ca,
        ct.ngay_thi,
        ct.gio_bat_dau,
        ct.gio_ket_thuc,
        ct.thuat_toan,
        COUNT(DISTINCT lt.mon_hoc_id) AS course_count,
        COALESCE(SUM(lt.so_luong_sv), 0) AS students,
        COUNT(DISTINCT lt.phong_thi_id) AS rooms_used,
        COALESCE(SUM(pt.suc_chua), 0) AS capacity_used
    FROM ca_thi ct
    LEFT JOIN lich_thi lt ON lt.ca_thi_id = ct.id
    LEFT JOIN phong_thi pt ON pt.id = lt.phong_thi_id
    WHERE ct.ky_thi_id = :ky_thi_id
    GROUP BY ct.id, ct.stt_ca, ct.ngay_thi, ct.gio_bat_dau, ct.gio_ket_thuc, ct.thuat_toan
    ORDER BY ct.stt_ca ASC, ct.id ASC
    """
)

SQL_FETCH_STUDENT_DAILY_EXAM_LOADS = text(
    """
    SELECT
        per_day.sinh_vien_id,
        MAX(per_day.exams_in_day) AS max_exams_per_day
    FROM (
        SELECT
            dk.sinh_vien_id,
            ct.ngay_thi,
            COUNT(DISTINCT dk.mon_hoc_id) AS exams_in_day
        FROM dang_ky_thi dk
        INNER JOIN lich_thi lt ON lt.mon_hoc_id = dk.mon_hoc_id
        INNER JOIN ca_thi ct ON ct.id = lt.ca_thi_id AND ct.ky_thi_id = dk.ky_thi_id
        WHERE dk.ky_thi_id = :ky_thi_id
        GROUP BY dk.sinh_vien_id, ct.ngay_thi
    ) AS per_day
    GROUP BY per_day.sinh_vien_id
    """
)


def _classify_shift_load_status(utilization_percent: float) -> str:
    """Phân loại trạng thái tải phòng của một ca thi khớp với giao diện stats.js."""
    if utilization_percent >= 80.0:
        return "Tải cao"
    if utilization_percent >= 65.0:
        return "Ổn định"
    return "Thông thoáng"


def get_exam_stats_payload(
    db: Session,
    ky_thi_id: int,
    *,
    top_n: int = 5,
) -> Dict[str, Any]:
    """Tổng hợp số liệu KPI và dữ liệu biểu đồ phân tích cho kỳ thi (UC13, UC14 - TV3 Ngày 12).

    Trả về:
    - KPI tổng quan: |V| môn thi, |E| cạnh xung đột, số SV, lượt đăng ký, số phòng, số ca thi,
      tỷ lệ xung đột (%), tỷ lệ lấp đầy phòng trung bình (%).
    - Top môn có bậc đỉnh deg(v) cao nhất (`top_degree_courses`).
    - Phân bố số môn thi tối đa trong 1 ngày của sinh viên (`daily_exam_distribution`).
    - Chi tiết tải phòng từng ca thi (`shifts_breakdown`).
    - Đối chứng DSatur vs Welsh-Powell ở chế độ Dry-Run (`algorithm_comparison`, `dsatur_shifts`, `welsh_powell_shifts`).
    """
    exam_id = _validate_ky_thi_id(ky_thi_id)
    if not isinstance(top_n, int) or isinstance(top_n, bool) or top_n < 1 or top_n > 20:
        raise ValueError("top_n phải là số nguyên trong khoảng [1, 20].")

    exam_row = (
        db.execute(SQL_FETCH_EXAM_GRAPH_META, {"ky_thi_id": exam_id})
        .mappings()
        .first()
    )
    if exam_row is None:
        raise ExamNotFoundError(f"Không tìm thấy kỳ thi với id={exam_id}.")

    counts_row = (
        db.execute(SQL_FETCH_EXAM_STATS_COUNTS, {"ky_thi_id": exam_id})
        .mappings()
        .first()
    )
    total_students = int(counts_row["total_students"] or 0) if counts_row else 0
    total_registrations = int(counts_row["total_registrations"] or 0) if counts_row else 0
    total_rooms = int(counts_row["total_rooms"] or 0) if counts_row else 0

    graph = build_conflict_graph_from_db(db, exam_id, verify_exam_exists=False)
    graph_metrics = get_graph_metrics(graph)
    total_courses = graph.number_of_nodes()
    total_edges = graph.number_of_edges()

    # Ánh xạ môn -> ca thi đã lưu để tính xung đột & gắn stt_ca cho top_degree_courses
    assignment_rows = (
        db.execute(SQL_FETCH_EXAM_GRAPH_ASSIGNMENTS, {"ky_thi_id": exam_id})
        .mappings()
        .all()
    )
    shift_by_course: Dict[str, int] = {}
    detected_algorithm: Optional[str] = None
    for row in assignment_rows:
        code = str(row["ma_mon"]).strip()
        if code not in shift_by_course:
            shift_by_course[code] = int(row["stt_ca"])
        if detected_algorithm is None and row["thuat_toan"]:
            detected_algorithm = str(row["thuat_toan"]).strip()

    conflict_edges_count = 0
    for u, v in graph.edges():
        su = shift_by_course.get(u)
        sv = shift_by_course.get(v)
        if su is not None and sv is not None and su == sv:
            conflict_edges_count += 1

    conflict_rate_percent = (
        round((conflict_edges_count / total_edges) * 100.0, 2) if total_edges > 0 else 0.0
    )

    # Top N môn có bậc đỉnh deg(v) cao nhất (tái sử dụng từ backend.algorithms.graph_analytics)
    top_degree_courses = get_top_degree_courses(
        graph,
        top_n=top_n,
        shift_by_course=shift_by_course,
    )

    # Chi tiết từng ca thi & tỷ lệ lấp đầy phòng TB
    shift_rows = (
        db.execute(SQL_FETCH_EXAM_SHIFT_BREAKDOWN, {"ky_thi_id": exam_id})
        .mappings()
        .all()
    )
    shifts_breakdown: List[Dict[str, Any]] = []
    total_util_sum = 0.0
    for row in shift_rows:
        stt_ca = int(row["stt_ca"])
        ngay_thi = _coerce_date(row["ngay_thi"], "ngay_thi") if row["ngay_thi"] is not None else None
        gio_bat_dau = _coerce_time_value(row["gio_bat_dau"])
        gio_ket_thuc = _coerce_time_value(row["gio_ket_thuc"])
        khung_gio = (
            f"{gio_bat_dau.strftime('%H:%M')} - {gio_ket_thuc.strftime('%H:%M')}"
            if gio_bat_dau and gio_ket_thuc
            else ""
        )
        students_in_shift = int(row["students"] or 0)
        capacity_used = int(row["capacity_used"] or 0)
        util_pct = (
            round((students_in_shift / capacity_used) * 100.0, 1)
            if capacity_used > 0
            else 0.0
        )
        total_util_sum += util_pct
        if detected_algorithm is None and row["thuat_toan"]:
            detected_algorithm = str(row["thuat_toan"]).strip()

        shifts_breakdown.append(
            {
                "stt_ca": stt_ca,
                "label": f"Ca {stt_ca}",
                "ngay_thi": ngay_thi,
                "gio_bat_dau": gio_bat_dau,
                "gio_ket_thuc": gio_ket_thuc,
                "khung_gio": khung_gio,
                "course_count": int(row["course_count"] or 0),
                "students": students_in_shift,
                "rooms_used": int(row["rooms_used"] or 0),
                "capacity_used": capacity_used,
                "utilization_percent": util_pct,
                "status": _classify_shift_load_status(util_pct),
            }
        )

    total_shifts = len(shifts_breakdown)
    is_scheduled = total_shifts > 0
    avg_room_utilization_percent = (
        round(total_util_sum / total_shifts, 1) if total_shifts > 0 else 0.0
    )

    # Phân bố số môn thi tối đa / ngày của sinh viên (tái sử dụng từ backend.algorithms.graph_analytics)
    daily_peaks: List[int] = []
    if is_scheduled:
        daily_rows = (
            db.execute(SQL_FETCH_STUDENT_DAILY_EXAM_LOADS, {"ky_thi_id": exam_id})
            .mappings()
            .all()
        )
        daily_peaks = [int(row["max_exams_per_day"] or 0) for row in daily_rows]

    daily_exam_distribution = compute_student_daily_exam_distribution(daily_peaks)["buckets"]

    # Đối chứng DSatur vs Welsh-Powell (Dry-Run); bỏ qua an toàn nếu kỳ thi chưa có đăng ký/phòng
    algorithm_comparison: Optional[Dict[str, Any]] = None
    dsatur_shifts: Optional[int] = None
    welsh_powell_shifts: Optional[int] = None
    if total_courses > 0 and total_rooms > 0:
        try:
            bench = benchmark_exam_algorithms(db, exam_id)
            algorithm_comparison = bench["comparison"]
            dsatur_shifts = int(algorithm_comparison["dsatur_shifts"])
            welsh_powell_shifts = int(algorithm_comparison["welsh_powell_shifts"])
        except SchedulingBusinessError:
            algorithm_comparison = None

    return {
        "ky_thi_id": int(exam_row["id"]),
        "ma_ky_thi": str(exam_row["ma_ky_thi"]).strip(),
        "ten_ky_thi": str(exam_row["ten_ky_thi"]).strip(),
        "trang_thai": str(exam_row["trang_thai"]).strip(),
        "thuat_toan": detected_algorithm,
        "total_courses": total_courses,
        "total_edges": total_edges,
        "total_students": total_students,
        "total_registrations": total_registrations,
        "total_rooms": total_rooms,
        "total_shifts": total_shifts,
        "is_scheduled": is_scheduled,
        "conflict_edges_count": conflict_edges_count,
        "conflict_rate_percent": conflict_rate_percent,
        "avg_room_utilization_percent": avg_room_utilization_percent,
        "dsatur_shifts": dsatur_shifts,
        "welsh_powell_shifts": welsh_powell_shifts,
        "graph_metrics": graph_metrics,
        "top_degree_courses": top_degree_courses,
        "daily_exam_distribution": daily_exam_distribution,
        "shifts_breakdown": shifts_breakdown,
        "algorithm_comparison": algorithm_comparison,
    }


