"""Tầng điều phối dịch vụ nghiệp vụ (Service Orchestration Layer).

Mục đích kiến trúc (Tuần 2+):
- Đóng vai trò cầu nối mỏng nhưng tường minh giữa `backend/routers/` (HTTP/REST)
  với `backend/algorithms/` (Pure Functional Core) và `backend/models/` (SQLAlchemy ORM).
- Mọi luồng nghiệp vụ nhiều bước có ghi CSDL — đặc biệt là:
  1. `scheduler_service.py` (`UC08`): Đọc `dang_ky_thi` -> Dựng đồ thị -> Tô màu
     DSatur/Welsh-Powell -> Phân phòng FFD/Overflow -> Kiểm chứng `verify_schedule`
     -> Xóa `ca_thi` cũ (`CASCADE` `lich_thi`) -> Ghi `ca_thi` + `lich_thi` mới
     -> Cập nhật `ky_thi.trang_thai = 'da_xep_lich'`.
  2. `import_service.py` (`UC07`): Đọc CSV/Excel (`csv` / `openpyxl`), chống Formula
     Injection, validate từng dòng và ghi hàng loạt (all-or-nothing rollback).
  đều phải bọc trong một giao dịch ACID nguyên tử thông qua `transactional_scope(db)`.
"""

from contextlib import contextmanager
from typing import Iterator
from sqlalchemy.orm import Session


from backend.services.import_service import (
    DangKyThiImportRow,
    FORMULA_INJECTION_PREFIXES,
    FormulaCellResult,
    ImportCommitResult,
    ImportParseResult,
    ImportRowError,
    ImportValidationError,
    export_entity_bytes,
    fetch_export_rows,
    neutralize_formula_cell,
    parse_import_bytes,
    parse_upload_file,
    persist_import_result,
    sanitize_export_cell,
    sanitize_export_row,
)


@contextmanager
def transactional_scope(db: Session) -> Iterator[Session]:
    """Thực thi khối nghiệp vụ trong một giao dịch ACID nguyên tử (commit hoặc rollback toàn bộ)."""
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise


from .scheduler_service import (
    CYTOSCAPE_SHIFT_COLOR_PALETTE,
    DEFAULT_DAILY_SHIFT_SLOTS,
    ExamNotFoundError,
    SchedulingBusinessError,
    UNCOLORED_NODE_COLORS,
    benchmark_exam_algorithms,
    build_conflict_graph_from_db,
    build_daily_shift_slots,
    enrich_shifts_with_datetime,
    execute_scheduling_pipeline,
    fetch_active_rooms,
    fetch_conflict_graph_edges,
    fetch_conflict_graph_nodes,
    get_exam_conflict_graph_payload,
    get_exam_stats_payload,
    get_shift_node_colors,
    map_shift_index_to_datetime,
    persist_exam_schedule,
    run_exam_schedule,
)

__all__ = [
    "CYTOSCAPE_SHIFT_COLOR_PALETTE",
    "DEFAULT_DAILY_SHIFT_SLOTS",
    "DangKyThiImportRow",
    "ExamNotFoundError",
    "FORMULA_INJECTION_PREFIXES",
    "FormulaCellResult",
    "ImportCommitResult",
    "ImportParseResult",
    "ImportRowError",
    "ImportValidationError",
    "SchedulingBusinessError",
    "UNCOLORED_NODE_COLORS",
    "benchmark_exam_algorithms",
    "build_conflict_graph_from_db",
    "build_daily_shift_slots",
    "enrich_shifts_with_datetime",
    "execute_scheduling_pipeline",
    "export_entity_bytes",
    "fetch_active_rooms",
    "fetch_conflict_graph_edges",
    "fetch_conflict_graph_nodes",
    "fetch_export_rows",
    "get_exam_conflict_graph_payload",
    "get_exam_stats_payload",
    "get_shift_node_colors",
    "map_shift_index_to_datetime",
    "neutralize_formula_cell",
    "parse_import_bytes",
    "parse_upload_file",
    "persist_exam_schedule",
    "persist_import_result",
    "run_exam_schedule",
    "sanitize_export_cell",
    "sanitize_export_row",
    "transactional_scope",
]
