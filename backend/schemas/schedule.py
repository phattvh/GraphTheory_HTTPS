"""Pydantic v2 schemas for automated exam scheduling API (UC08 - Ngày 8).

Phụ trách: TV3 (Backend: API Xếp lịch & Bảo mật)
Tham chiếu: docs/03. Architecture and algorithms.md & docs/08. Implementation plan.md
"""

from typing import Any, Literal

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
