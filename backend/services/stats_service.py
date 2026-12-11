# SPDX-License-Identifier: Apache-2.0
"""Thống kê KPI kỳ thi, phân bố ca/ngày & đối chứng thuật toán DSatur vs Welsh-Powell (UC13, UC14).

Được tách từ `backend/services/scheduler_service.py` để tăng tính mô-đun và khả năng bảo trì.
"""

import time
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.algorithms import (
    compare_coloring_algorithms,
    compute_student_daily_exam_distribution,
    get_graph_metrics,
    get_top_degree_courses,
)
from backend.services.graph_query import (
    ExamNotFoundError,
    SQL_FETCH_EXAM_BY_ID,
    SQL_FETCH_EXAM_GRAPH_ASSIGNMENTS,
    SQL_FETCH_EXAM_GRAPH_META,
    SchedulingBusinessError,
    _coerce_date,
    _coerce_time_value,
    _validate_ky_thi_id,
    build_conflict_graph_from_db,
    fetch_active_rooms,
)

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
    from backend.services.scheduler_service import execute_scheduling_pipeline

    graph_metrics: Optional[Dict[str, Any]] = None

    from backend.services.scheduler_service import execute_scheduling_pipeline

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

