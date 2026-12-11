# SPDX-License-Identifier: Apache-2.0
"""Service tầng nghiệp vụ điều phối xếp lịch thi tự động (UC08).

Các mô-đun con chuyên trách đã được tách gọn:
- `backend/services/graph_query.py`: Truy vấn đồ thị xung đột G=(V,E,W), phòng thi & Cytoscape payload.
- `backend/services/schedule_persistence.py`: Quy đổi khung giờ ca thi (6h30, bỏ Chủ nhật) & lưu DB ACID.
- `backend/services/stats_service.py`: Thống kê KPI, biểu đồ phân tích & đối chứng thuật toán.

Tệp này giữ vai trò điều phối pipeline (`execute_scheduling_pipeline`, `run_exam_schedule`)
và tái xuất (re-export) toàn bộ ký hiệu công khai để bảo đảm tương thích ngược 100%.
"""

from datetime import date, time as dt_time
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import networkx as nx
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
from backend.services.graph_query import (
    CYTOSCAPE_SHIFT_COLOR_PALETTE,
    MAX_PG_BIGINT,
    SQL_CHECK_EXAM_EXISTS,
    SQL_FETCH_ACTIVE_ROOMS,
    SQL_FETCH_EXAM_BY_ID,
    SQL_FETCH_EXAM_GRAPH_ASSIGNMENTS,
    SQL_FETCH_EXAM_GRAPH_META,
    SQL_FETCH_GRAPH_EDGES,
    SQL_FETCH_GRAPH_NODES,
    SQL_LOCK_EXAM_BY_ID,
    SUPPORTED_ALGORITHMS,
    UNCOLORED_NODE_COLORS,
    ExamNotFoundError,
    SchedulingBusinessError,
    _coerce_time_value,
    _validate_ky_thi_id,
    build_conflict_graph_from_db,
    fetch_active_rooms,
    fetch_conflict_graph_edges,
    fetch_conflict_graph_nodes,
    get_exam_conflict_graph_payload,
    get_shift_node_colors,
)
from backend.services.schedule_persistence import (
    DEFAULT_DAILY_SHIFT_SLOTS,
    MAX_PG_INT,
    MAX_SO_CA_MOI_NGAY,
    SQL_DELETE_OLD_CA_THI_BY_EXAM,
    SQL_DELETE_OLD_LICH_THI_BY_EXAM,
    SQL_INSERT_CA_THI,
    SQL_INSERT_CA_THI_WITH_ID,
    SQL_INSERT_LICH_THI,
    SQL_INSERT_LICH_THI_WITH_ID,
    SQL_MAX_CA_THI_ID,
    SQL_MAX_LICH_THI_ID,
    SQL_UPDATE_EXAM_STATUS,
    VALID_PERSIST_STATUSES,
    _advance_exam_day_skipping_sunday,
    _build_allocation_note,
    _coerce_date,
    _coerce_time,
    _count_non_sunday_days,
    _validate_so_ca_moi_ngay,
    build_daily_shift_slots,
    enrich_shifts_with_datetime,
    map_shift_index_to_datetime,
    persist_exam_schedule,
)
from backend.services.stats_service import (
    SQL_FETCH_EXAM_SHIFT_BREAKDOWN,
    SQL_FETCH_EXAM_STATS_COUNTS,
    SQL_FETCH_STUDENT_DAILY_EXAM_LOADS,
    _classify_shift_load_status,
    benchmark_exam_algorithms,
    get_exam_stats_payload,
)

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

