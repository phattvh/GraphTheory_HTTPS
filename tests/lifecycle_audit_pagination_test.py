"""Kiểm thử tự động Mục 2 (Bảo vệ vòng đời kỳ thi & Audit Log) + Mục 3 (Phân trang & tìm kiếm phía Server)."""

from pathlib import Path
import py_compile

ROOT_DIR = Path(__file__).resolve().parent.parent


def test_backend_syntax_and_contracts() -> None:
    files = [
        ROOT_DIR / "backend/models/models.py",
        ROOT_DIR / "backend/models/__init__.py",
        ROOT_DIR / "backend/services/audit_service.py",
        ROOT_DIR / "backend/routers/audit.py",
        ROOT_DIR / "backend/routers/master_data.py",
        ROOT_DIR / "backend/routers/schedule.py",
        ROOT_DIR / "backend/routers/auth.py",
        ROOT_DIR / "backend/routers/import_export.py",
        ROOT_DIR / "backend/main.py",
    ]
    for path in files:
        py_compile.compile(str(path), doraise=True)

    init_sql = (ROOT_DIR / "db/init/init.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS audit_log" in init_sql
    for idx_name in (
        "idx_mon_hoc_ten_mon",
        "idx_sinh_vien_ho_ten",
        "idx_sinh_vien_lop",
        "idx_ky_thi_trang_thai",
        "idx_phong_thi_ten_phong",
        "idx_audit_log_created_at",
        "idx_audit_log_action",
    ):
        assert idx_name in init_sql, f"Thiếu index {idx_name} trong db/init/init.sql"

    md_router = (ROOT_DIR / "backend/routers/master_data.py").read_text(encoding="utf-8")
    assert md_router.count('response.headers["X-Total-Count"]') >= 5
    assert "EXAM_PUBLISH" in md_router and "EXAM_UNPUBLISH" in md_router
    assert "PASSWORD_RESET" in md_router
    for action in ("CRUD_CREATE", "CRUD_UPDATE", "CRUD_DELETE", "CRUD_BULK_DELETE"):
        assert action in md_router, f"Thiếu hành động audit {action} trong master_data.py"
    assert "Vui lòng Hủy công bố" in md_router

    sched_router = (ROOT_DIR / "backend/routers/schedule.py").read_text(encoding="utf-8")
    assert 'exam.trang_thai == "cong_bo"' in sched_router
    assert "SCHEDULE_RUN" in sched_router

    audit_router = (ROOT_DIR / "backend/routers/audit.py").read_text(encoding="utf-8")
    assert 'prefix="/api/v1/audit-logs"' in audit_router
    assert "require_admin" in audit_router


def test_frontend_unpublish_audit_and_pagination() -> None:
    from crud_bundle_helper import read_crud_bundle
    crud_js = read_crud_bundle(ROOT_DIR)
    graph_js = (ROOT_DIR / "web/js/admin/graph.js").read_text(encoding="utf-8")
    graph_html = (ROOT_DIR / "web/graph.html").read_text(encoding="utf-8")
    layout_js = (ROOT_DIR / "web/js/admin/layout.js").read_text(encoding="utf-8")

    # Zero innerHTML in crud.js & graph.js
    assert "innerHTML" not in crud_js
    assert "innerHTML" not in graph_js

    # Mục 2: Hủy công bố & Audit Log modal
    assert "data-unpublish-exam" in crud_js
    assert "function unpublishExamFromCrud(" in crud_js
    assert 'id="btn-unpublish-schedule"' in graph_html
    assert "async function unpublishCurrentExamSchedule(" in graph_js
    assert 'id="btn-admin-audit-log"' in layout_js
    assert "function openAuditLogModal(" in layout_js
    assert "/audit-logs?" in layout_js

    # Mục 3: Server-side pagination replacing hardcoded limit=500
    assert "CRUD_FETCH_LIMIT = 500" not in crud_js
    assert "X-Total-Count" in crud_js
    assert "function renderCrudPaginationBar(" in crud_js
    assert "function scheduleServerSearch(" in crud_js


if __name__ == "__main__":
    test_backend_syntax_and_contracts()
    test_frontend_unpublish_audit_and_pagination()
    print("ALL LIFECYCLE, AUDIT LOG (MUC 2) & SERVER PAGINATION (MUC 3) TESTS PASSED!")
