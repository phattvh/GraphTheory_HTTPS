# SPDX-License-Identifier: Apache-2.0
"""Helper đọc trọn bộ mô-đun CRUD Admin (crud.js + crud/*.js) theo đúng thứ tự tải của web/index.html."""

from pathlib import Path

CRUD_BUNDLE_REL_PATHS = (
    "web/js/admin/crud.js",
    "web/js/admin/crud/students.js",
    "web/js/admin/crud/exams.js",
    "web/js/admin/crud/courses.js",
    "web/js/admin/crud/rooms.js",
    "web/js/admin/crud/registrations.js",
    "web/js/admin/crud/import_export.js",
)


def read_crud_bundle(root_dir: Path) -> str:
    """Đọc và ghép nội dung 7 tệp JS CRUD theo đúng thứ tự trình duyệt tải trên web/index.html."""
    return "\n".join(
        (root_dir / rel).read_text(encoding="utf-8") for rel in CRUD_BUNDLE_REL_PATHS
    )


NODE_READ_CRUD_BUNDLE_EXPR = (
    "["
    + ", ".join(f'"{p}"' for p in CRUD_BUNDLE_REL_PATHS)
    + '].map((p) => fs.readFileSync(p, "utf8")).join("\\n")'
)
