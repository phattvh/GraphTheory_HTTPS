"""Pydantic v2 schemas for automated exam scheduling & schedule lookup APIs (UC08, UC10).

Phụ trách: TV3 (UC08 - Ngày 8), TV4 (UC10 - Ngày 9)
Tham chiếu: docs/03. Architecture and algorithms.md & docs/08. Implementation plan.md
"""

from datetime import date, time
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

ScheduleAlgorithm = Literal["DSATUR", "WELSH_POWELL"]


class ScheduleRunRequest(BaseModel):
    """Tham số đầu vào cho API kích hoạt xếp lịch tự động POST /api/v1/exams/{exam_id}/schedule."""

    model_config = ConfigDict(extra="forbid")

    algorithm: ScheduleAlgorithm = Field(
        default="DSATUR",
        description="Thuật toán tô màu đồ thị xung đột: DSATUR (mặc định) hoặc WELSH_POWELL.",
    )


class ScheduleRunResponse(BaseModel):
    """Kết quả chạy pipeline xếp lịch tự động (đồ thị -> tô màu -> FFD/Overflow -> Verifier)."""

    ky_thi_id: int
    ma_ky_thi: str
    algorithm: ScheduleAlgorithm
    total_courses: int
    total_edges: int
    total_students: int
    total_shifts: int
    total_rooms_used: int
    avg_room_utilization_percent: float
    split_courses_count: int
    spilled_courses_count: int
    is_valid: bool
    execution_time_ms: float
    shifts: list[dict[str, Any]]
    verifier: dict[str, Any]


class ExamScheduleItemOut(BaseModel):
    """Chi tiết một phân bổ môn thi - ca thi - phòng thi cho Admin & FullCalendar (UC10)."""

    lich_thi_id: int
    ca_thi_id: int
    stt_ca: int
    ngay_thi: date
    gio_bat_dau: time
    gio_ket_thuc: time
    thuat_toan: str
    mon_hoc_id: int
    ma_mon: str
    ten_mon: str
    thoi_luong_phut: int
    phong_thi_id: int
    ma_phong: str
    ten_phong: str
    toa_nha: Optional[str] = None
    suc_chua: int
    so_luong_sv: int
    ghi_chu: Optional[str] = None


class ExamScheduleListResponse(BaseModel):
    """Phản hồi danh sách lịch thi chi tiết toàn trường cho Admin (UC10 - Ngày 9)."""

    ky_thi_id: int
    ma_ky_thi: str
    ten_ky_thi: str
    trang_thai: str
    total_items: int
    items: list[ExamScheduleItemOut]


class CytoscapeNodeData(BaseModel):
    """Thuộc tính `data` của một đỉnh môn thi tương thích trực tiếp với Cytoscape.js (UC09)."""

    id: str
    label: str
    mon_hoc_id: int
    ma_mon: str
    ten_mon: str
    so_sv: int
    degree: int
    deg: int
    shift: Optional[int] = None
    stt_ca: Optional[int] = None
    ngay_thi: Optional[date] = None
    gio_bat_dau: Optional[time] = None
    gio_ket_thuc: Optional[time] = None
    rooms: list[str] = Field(default_factory=list)
    color: str
    borderColor: str


class CytoscapeNodeElement(BaseModel):
    """Phần tử đỉnh theo cấu trúc `{ data: {...} }` của Cytoscape.js."""

    data: CytoscapeNodeData


class CytoscapeEdgeData(BaseModel):
    """Thuộc tính `data` của một cạnh xung đột (u, v) tương thích trực tiếp với Cytoscape.js (UC09)."""

    id: str
    source: str
    target: str
    mon_u: str
    mon_v: str
    weight: int
    trong_so_xung_dot: int
    weightLabel: str
    same_shift_conflict: bool = False


class CytoscapeEdgeElement(BaseModel):
    """Phần tử cạnh theo cấu trúc `{ data: {...} }` của Cytoscape.js."""

    data: CytoscapeEdgeData


class ExamGraphResponse(BaseModel):
    """Phản hồi đồ thị xung đột đã/chưa tô màu cấu trúc Cytoscape.js cho Admin (UC09 - TV3 Ngày 10)."""

    ky_thi_id: int
    ma_ky_thi: str
    ten_ky_thi: str
    trang_thai: str
    thuat_toan: Optional[str] = None
    total_nodes: int
    total_edges: int
    total_shifts: int
    is_colored: bool
    conflict_edges_count: int
    graph_metrics: dict[str, Any]
    nodes: list[CytoscapeNodeElement]
    edges: list[CytoscapeEdgeElement]


BenchmarkWinner = Literal["DSATUR", "WELSH_POWELL", "TIE"]


class AlgorithmBenchmarkMetrics(BaseModel):
    """Chỉ số hiệu năng và chất lượng xếp lịch của một thuật toán tô màu (UC08, UC14 - Ngày 11)."""

    algorithm: ScheduleAlgorithm
    chromatic_colors: int
    total_shifts: int
    total_rooms_used: int
    avg_room_utilization_percent: float
    split_courses_count: int
    spilled_courses_count: int
    coloring_time_ms: float
    pipeline_time_ms: float
    is_valid: bool
    conflicts_count: int


class AlgorithmComparisonSummary(BaseModel):
    """Tổng hợp so sánh đối chứng DSatur vs Welsh-Powell về số ca chi(G) và thời gian xử lý."""

    dsatur_colors: int
    welsh_powell_colors: int
    color_difference: int
    dsatur_shifts: int
    welsh_powell_shifts: int
    shift_difference: int
    coloring_winner: BenchmarkWinner
    schedule_winner: BenchmarkWinner
    dsatur_coloring_ms: float
    welsh_powell_coloring_ms: float
    dsatur_pipeline_ms: float
    welsh_powell_pipeline_ms: float
    both_valid: bool


class ScheduleBenchmarkResponse(BaseModel):
    """Phản hồi API chạy đối chứng đồng thời DSatur và Welsh-Powell (POST /api/v1/exams/{exam_id}/schedule/compare)."""

    ky_thi_id: int
    ma_ky_thi: str
    total_courses: int
    total_edges: int
    total_students: int
    graph_build_ms: float
    graph_metrics: dict[str, Any]
    dsatur: AlgorithmBenchmarkMetrics
    welsh_powell: AlgorithmBenchmarkMetrics
    comparison: AlgorithmComparisonSummary


class TopDegreeCourseOut(BaseModel):
    """Môn học có bậc xung đột deg(v) cao nhất trong đồ thị kỳ thi (UC14)."""

    mon_hoc_id: int
    ma_mon: str
    ten_mon: str
    degree: int
    so_sv: int
    total_conflict_weight: int
    stt_ca: Optional[int] = None


class DailyExamBucketOut(BaseModel):
    """Nhóm phân bố số môn thi tối đa trong 1 ngày của sinh viên (UC14)."""

    label: str
    min_exams: int
    max_exams: Optional[int] = None
    students: int


class ShiftBreakdownOut(BaseModel):
    """Thống kê tải phòng và sĩ số theo từng ca thi (UC13)."""

    stt_ca: int
    label: str
    ngay_thi: Optional[date] = None
    gio_bat_dau: Optional[time] = None
    gio_ket_thuc: Optional[time] = None
    khung_gio: str
    course_count: int
    students: int
    rooms_used: int
    capacity_used: int
    utilization_percent: float
    status: str


class ExamStatsResponse(BaseModel):
    """Phản hồi tổng hợp KPI & dữ liệu biểu đồ phân tích cho Admin (GET /api/v1/exams/{exam_id}/stats)."""

    ky_thi_id: int
    ma_ky_thi: str
    ten_ky_thi: str
    trang_thai: str
    thuat_toan: Optional[str] = None
    total_courses: int
    total_edges: int
    total_students: int
    total_registrations: int
    total_rooms: int
    total_shifts: int
    is_scheduled: bool
    conflict_edges_count: int
    conflict_rate_percent: float
    avg_room_utilization_percent: float
    dsatur_shifts: Optional[int] = None
    welsh_powell_shifts: Optional[int] = None
    graph_metrics: dict[str, Any]
    top_degree_courses: list[TopDegreeCourseOut]
    daily_exam_distribution: list[DailyExamBucketOut]
    shifts_breakdown: list[ShiftBreakdownOut]
    algorithm_comparison: Optional[AlgorithmComparisonSummary] = None


