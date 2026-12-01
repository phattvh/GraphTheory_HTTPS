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
