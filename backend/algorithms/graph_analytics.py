"""Module phân tích & tổng hợp số liệu đồ thị xung đột và phân bố lịch thi SV (UC14 - Ngày 12).

Pure Functional Core (không phụ thuộc SQLAlchemy/CSDL):
1. `get_top_degree_courses`: Xếp hạng top N môn có bậc đỉnh deg(v) cao nhất kèm tổng trọng số cạnh xung đột.
2. `compute_degree_distribution`: Phân bố bậc đỉnh (histogram, median, hub_courses, isolated_count).
3. `compute_student_daily_exam_distribution`: Phân bố số môn thi tối đa trong 1 ngày của sinh viên
   (1 môn/ngày, 2 môn/ngày, 3+ môn/ngày) — hỗ trợ cả 2 nguồn đầu vào:
   - Mode A: danh sách `student_daily_peaks` (từ truy vấn SQL tổng hợp).
   - Mode B: trực tiếp từ `registrations` `(mssv, ma_mon)` và `course_dates` `{ma_mon: ngay_thi}`.
4. `summarize_graph_analytics`: Hàm mặt tiền tổng hợp toàn diện phục vụ biểu đồ Chart.js & báo cáo.
"""

from collections import Counter, defaultdict
from statistics import median
from typing import Any, Dict, List, Optional, Sequence
import networkx as nx

from .graph_builder import get_graph_metrics


def _safe_non_negative_int(value: Any, default: int = 0) -> int:
    """Ép kiểu số nguyên không âm an toàn, tránh crash với None/bool/chuỗi bẩn."""
    if value is None or isinstance(value, bool):
        return default
    try:
        parsed = int(value)
    except (ValueError, TypeError, OverflowError):
        return default
    return parsed if parsed >= 0 else 0


def get_top_degree_courses(
    G: Optional[nx.Graph],
    *,
    top_n: int = 5,
    shift_by_course: Optional[Dict[str, int]] = None,
) -> List[Dict[str, Any]]:
    """Trích xuất Top N môn học có bậc đỉnh deg(v) cao nhất trong đồ thị xung đột G=(V, E, W).

    Thứ tự sắp xếp xác định:
        1. Bậc đỉnh `degree` giảm dần (môn xung đột với nhiều môn khác nhất).
        2. Sĩ số `so_sv` giảm dần.
        3. Mã môn `ma_mon` tăng dần (ổn định khi đồng hạng).

    Args:
        G: Đồ thị xung đột NetworkX.
        top_n: Số lượng môn hàng đầu cần lấy (nguyên dương >= 1).
        shift_by_course: Bản đồ {ma_mon: stt_ca} tùy chọn để gắn ca thi đã xếp.

    Returns:
        Danh sách dict [{'mon_hoc_id', 'ma_mon', 'ten_mon', 'degree', 'so_sv',
                        'total_conflict_weight', 'stt_ca'}].
    """
    if isinstance(top_n, bool) or not isinstance(top_n, int) or top_n < 1:
        raise ValueError(f"top_n phải là số nguyên dương (>= 1), nhận được: {top_n!r}")

    if G is None or not isinstance(G, nx.Graph) or G.number_of_nodes() == 0:
        return []

    graph = G.to_undirected() if G.is_directed() else G
    shifts_map = shift_by_course or {}
    items: List[Dict[str, Any]] = []

    for node, attrs in graph.nodes(data=True):
        code = str(node).strip()
        deg = int(graph.degree(node))
        total_weight = sum(
            _safe_non_negative_int(edge_attrs.get("weight", 0))
            for _, _, edge_attrs in graph.edges(node, data=True)
        )
        items.append(
            {
                "mon_hoc_id": _safe_non_negative_int(attrs.get("mon_hoc_id", 0)),
                "ma_mon": code,
                "ten_mon": str(attrs.get("ten_mon") or "").strip(),
                "degree": deg,
                "so_sv": _safe_non_negative_int(attrs.get("size", 0)),
                "total_conflict_weight": total_weight,
                "stt_ca": shifts_map.get(code),
            }
        )

    items.sort(key=lambda item: (-item["degree"], -item["so_sv"], item["ma_mon"]))
    return items[:top_n]


def compute_degree_distribution(G: Optional[nx.Graph]) -> Dict[str, Any]:
    """Phân tích phân bố bậc đỉnh deg(v) của đồ thị xung đột.

    Returns:
        Dict gồm:
        - histogram: {degree: so_luong_mon} sắp xếp theo bậc tăng dần
        - max_degree / min_degree / avg_degree / median_degree
        - isolated_count: Số môn cô lập (deg == 0)
        - hub_courses: Danh sách mã môn đạt bậc lớn nhất (đỉnh trung tâm xung đột)
    """
    if G is None or not isinstance(G, nx.Graph) or G.number_of_nodes() == 0:
        return {
            "histogram": {},
            "max_degree": 0,
            "min_degree": 0,
            "avg_degree": 0.0,
            "median_degree": 0.0,
            "isolated_count": 0,
            "hub_courses": [],
        }

    graph = G.to_undirected() if G.is_directed() else G
    degree_pairs = [(str(node).strip(), int(deg)) for node, deg in graph.degree()]
    degrees = [deg for _, deg in degree_pairs]

    counts = Counter(degrees)
    histogram = {deg: counts[deg] for deg in sorted(counts.keys())}

    max_deg = max(degrees)
    min_deg = min(degrees)
    avg_deg = round(sum(degrees) / len(degrees), 2)
    med_deg = round(float(median(degrees)), 2)
    isolated_count = counts.get(0, 0)
    hub_courses = sorted(code for code, deg in degree_pairs if deg == max_deg)

    return {
        "histogram": histogram,
        "max_degree": max_deg,
        "min_degree": min_deg,
        "avg_degree": avg_deg,
        "median_degree": med_deg,
        "isolated_count": isolated_count,
        "hub_courses": hub_courses,
    }


def compute_student_daily_exam_distribution(
    student_daily_peaks: Optional[Sequence[int]] = None,
    *,
    registrations: Optional[Sequence[Any]] = None,
    course_dates: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Tính phân bố số môn thi tối đa trong 1 ngày của sinh viên (1 / 2 / 3+ môn/ngày).

    Hỗ trợ 2 chế độ đầu vào:
    - Mode A (`student_daily_peaks`): Danh sách số môn thi nhiều nhất trong 1 ngày của từng SV
      (ví dụ trích trực tiếp từ SQL `SQL_FETCH_STUDENT_DAILY_EXAM_LOADS`).
    - Mode B (`registrations` + `course_dates`): Tính trực tiếp trong bộ nhớ từ danh sách
      đăng ký `(mssv, ma_mon)` (hoặc dict `{'mssv', 'ma_mon'}`) và ánh xạ `{ma_mon: ngay_thi}`.
      Tự động khử trùng đăng ký lặp `(mssv, ma_mon)` và bỏ qua môn chưa xếp ngày.

    Returns:
        Dict gồm:
        - buckets: Danh sách 3 nhóm chuẩn tương thích `DailyExamBucketOut` của API `/stats`:
          [{'label', 'min_exams', 'max_exams', 'students'}, ...]
        - summary: Thống kê tổng hợp (`total_students_scheduled`, `max_exams_in_single_day`,
          `avg_peak_exams_per_day`, `overloaded_students_count`, `overloaded_rate_percent`).
    """
    peaks: List[int] = []

    if student_daily_peaks is not None:
        for raw_peak in student_daily_peaks:
            peak_val = _safe_non_negative_int(raw_peak, default=0)
            if peak_val > 0:
                peaks.append(peak_val)
    elif registrations is not None and course_dates is not None:
        # Khử trùng đăng ký theo từng sinh viên & gom nhóm theo ngày thi
        student_day_courses: Dict[str, Dict[Any, set]] = defaultdict(lambda: defaultdict(set))
        for reg in registrations:
            if isinstance(reg, dict):
                raw_mssv = reg.get("mssv")
                if raw_mssv is None or str(raw_mssv).strip() == "":
                    raw_mssv = reg.get("ma_sinh_vien")
                raw_mon = reg.get("ma_mon")
                if raw_mon is None or str(raw_mon).strip() == "":
                    raw_mon = reg.get("ma_mon_hoc")
                mssv = str(raw_mssv or "").strip()
                ma_mon = str(raw_mon or "").strip()
            elif isinstance(reg, (list, tuple)) and len(reg) >= 2:
                mssv = str(reg[0] or "").strip()
                ma_mon = str(reg[1] or "").strip()
            else:
                continue

            if not mssv or not ma_mon:
                continue
            exam_date = course_dates.get(ma_mon)
            if isinstance(exam_date, str):
                exam_date = exam_date.strip()
                if not exam_date:
                    continue
            elif exam_date is None:
                continue
            student_day_courses[mssv][exam_date].add(ma_mon)

        for day_map in student_day_courses.values():
            if day_map:
                peaks.append(max(len(courses) for courses in day_map.values()))

    bucket_1 = 0
    bucket_2 = 0
    bucket_3_plus = 0
    for peak in peaks:
        if peak == 1:
            bucket_1 += 1
        elif peak == 2:
            bucket_2 += 1
        elif peak >= 3:
            bucket_3_plus += 1

    total_students = len(peaks)
    max_in_day = max(peaks) if peaks else 0
    avg_peak = round(sum(peaks) / total_students, 2) if total_students > 0 else 0.0
    overloaded_rate = (
        round((bucket_3_plus / total_students) * 100.0, 2) if total_students > 0 else 0.0
    )

    buckets = [
        {"label": "1 môn / ngày", "min_exams": 1, "max_exams": 1, "students": bucket_1},
        {"label": "2 môn / ngày", "min_exams": 2, "max_exams": 2, "students": bucket_2},
        {"label": "3+ môn / ngày", "min_exams": 3, "max_exams": None, "students": bucket_3_plus},
    ]

    return {
        "buckets": buckets,
        "summary": {
            "total_students_scheduled": total_students,
            "max_exams_in_single_day": max_in_day,
            "avg_peak_exams_per_day": avg_peak,
            "overloaded_students_count": bucket_3_plus,
            "overloaded_rate_percent": overloaded_rate,
        },
    }


def summarize_graph_analytics(
    G: Optional[nx.Graph],
    *,
    top_n: int = 5,
    shift_by_course: Optional[Dict[str, int]] = None,
    student_daily_peaks: Optional[Sequence[int]] = None,
    registrations: Optional[Sequence[Any]] = None,
    course_dates: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Hàm tổng hợp toàn diện số liệu đồ thị và tải thi theo ngày của sinh viên (UC14)."""
    if G is not None and isinstance(G, nx.Graph):
        graph = G.to_undirected() if G.is_directed() else G
    else:
        graph = nx.Graph()

    graph_metrics = get_graph_metrics(graph)
    top_courses = get_top_degree_courses(graph, top_n=top_n, shift_by_course=shift_by_course)
    degree_dist = compute_degree_distribution(graph)
    daily_dist = compute_student_daily_exam_distribution(
        student_daily_peaks,
        registrations=registrations,
        course_dates=course_dates,
    )

    return {
        "graph_metrics": graph_metrics,
        "top_degree_courses": top_courses,
        "degree_distribution": degree_dist,
        "daily_exam_distribution": daily_dist["buckets"],
        "daily_exam_summary": daily_dist["summary"],
    }
