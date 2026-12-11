# SPDX-License-Identifier: Apache-2.0
"""Truy vấn đồ thị xung đột G=(V,E,W), phòng thi khả dụng & payload Cytoscape.js (UC08.1, UC09).

Được tách từ `backend/services/scheduler_service.py` để tăng tính mô-đun và khả năng bảo trì.
"""

from datetime import date, datetime, time as dt_time
from typing import Any, Dict, List, Optional, Tuple

import networkx as nx
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.algorithms import get_graph_metrics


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

