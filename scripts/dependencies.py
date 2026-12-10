# SPDX-License-Identifier: Apache-2.0
"""Trình kiểm toán phụ thuộc & tự động sinh tệp DEPENDENCIES.md (chuẩn SaigonOS).

Cách dùng:
    python3 scripts/dependencies.py          # Sinh/cập nhật DEPENDENCIES.md
    python3 scripts/dependencies.py --check  # Kiểm tra license, ghim phiên bản & độ khớp DEPENDENCIES.md
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
REQUIREMENTS_FILE = ROOT_DIR / "backend" / "requirements.txt"
COMPOSE_FILE = ROOT_DIR / "docker-compose.yml"
DOCKERFILE = ROOT_DIR / "backend" / "Dockerfile"
WEB_DIR = ROOT_DIR / "web"
OUTPUT_FILE = ROOT_DIR / "DEPENDENCIES.md"

ALLOWED_PYTHON_LICENSES = frozenset(
    {
        "Apache-2.0",
        "MIT",
        "BSD-3-Clause",
        "LGPL-3.0-or-later",  # psycopg2-binary (binary wheel runtime driver)
    }
)

ALLOWED_IMAGE_LICENSES = frozenset(
    {
        "Apache-2.0",
        "PostgreSQL",
        "PSF-2.0",
    }
)

ALLOWED_FRONTEND_LICENSES = frozenset(
    {
        "MIT",
        "GSAP-Standard-No-Charge",  # GSAP v3.15+ (free standard license)
    }
)

PYTHON_METADATA: dict[str, tuple[str, str]] = {
    "fastapi": ("MIT", "Web framework ASGI xây dựng REST API & OpenAPI"),
    "uvicorn[standard]": ("BSD-3-Clause", "ASGI server chạy FastAPI kèm uvloop/websockets"),
    "networkx": ("BSD-3-Clause", "Thư viện lý thuyết đồ thị (dựng đồ thị xung đột G=(V,E,W))"),
    "pydantic": ("MIT", "Xác thực & tuần tự hóa dữ liệu đầu vào/ra (Pydantic v2)"),
    "sqlalchemy": ("MIT", "ORM & quản lý giao dịch ACID cho PostgreSQL"),
    "psycopg2-binary": ("LGPL-3.0-or-later", "Driver kết nối PostgreSQL cho SQLAlchemy"),
    "pyjwt": ("MIT", "Ký và xác minh JSON Web Token (HS256)"),
    "bcrypt": ("Apache-2.0", "Băm mật khẩu một chiều kèm salt ngẫu nhiên (cost 12)"),
    "openpyxl": ("MIT", "Đọc & xuất tệp Excel (.xlsx) chuẩn Times New Roman"),
    "python-multipart": ("Apache-2.0", "Phân tích biểu mẫu multipart/form-data cho upload CSV/Excel"),
}

IMAGE_METADATA: dict[str, tuple[str, str]] = {
    "postgres:16-alpine": ("PostgreSQL", "Cơ sở dữ liệu quan hệ PostgreSQL 16 (lược đồ 9 bảng 3NF)"),
    "caddy:2-alpine": ("Apache-2.0", "Reverse proxy HTTPS tự động, nén zstd/gzip & security headers"),
    "python:3.12-slim": ("PSF-2.0", "Base image Python 3.12 cho container FastAPI backend"),
}

FRONTEND_METADATA: dict[str, tuple[str, str]] = {
    "tailwindcss": ("MIT", "Framework CSS tiện ích (biên dịch sẵn thành web/css/tailwind.min.css)"),
    "cytoscape": ("MIT", "Trực quan hóa đồ thị xung đột môn thi tương tác"),
    "fullcalendar": ("MIT", "Hiển thị lịch thi toàn trường & lịch thi cá nhân theo Tuần/Ngày/Tháng"),
    "@fullcalendar/core": ("MIT", "Gói bản địa hóa tiếng Việt cho FullCalendar"),
    "chart.js": ("MIT", "Biểu đồ thống kê tỷ lệ lấp đầy phòng thi & phân bố thi/ngày"),
    "gsap": ("GSAP-Standard-No-Charge", "Thư viện chuyển động UI (tôn trọng prefers-reduced-motion)"),
}


def parse_requirements() -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    errors: list[str] = []
    for raw in REQUIREMENTS_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "==" not in line:
            errors.append(f"Chưa ghim cứng phiên bản (==) trong backend/requirements.txt: {line}")
            continue
        pkg, ver = line.split("==", 1)
        items.append((pkg.strip(), ver.strip()))
    if errors:
        raise ValueError("\n".join(errors))
    return items


def parse_docker_images() -> list[str]:
    images: list[str] = []
    errors: list[str] = []
    for line in COMPOSE_FILE.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*image:\s*(\S+)", line)
        if m:
            images.append(m.group(1))
    for line in DOCKERFILE.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*FROM\s+(\S+)", line, re.I)
        if m:
            images.append(m.group(1))

    deduped = list(dict.fromkeys(images))
    for img in deduped:
        if ":latest" in img or ":" not in img:
            errors.append(f"Docker image phải ghim tag cụ thể (cấm :latest): {img}")
    if errors:
        raise ValueError("\n".join(errors))
    return deduped


def parse_frontend_libs() -> list[tuple[str, str]]:
    found: dict[str, str] = {"tailwindcss": "3.4.17"}
    cdn_re = re.compile(r"https://cdn\.jsdelivr\.net/npm/(@?[^@/]+(?:/[^@/]+)?)@([0-9]+\.[0-9]+\.[0-9]+)")
    for html_file in sorted(WEB_DIR.glob("*.html")):
        txt = html_file.read_text(encoding="utf-8")
        for pkg, ver in cdn_re.findall(txt):
            found[pkg] = ver
    return sorted(found.items())


def generate_markdown() -> str:
    py_deps = parse_requirements()
    docker_imgs = parse_docker_images()
    fe_libs = parse_frontend_libs()

    errors: list[str] = []

    py_rows: list[str] = []
    for pkg, ver in py_deps:
        meta = PYTHON_METADATA.get(pkg.lower())
        if not meta:
            errors.append(f"Thư viện Python chưa khai báo metadata trong scripts/dependencies.py: {pkg}")
            continue
        lic, desc = meta
        if lic not in ALLOWED_PYTHON_LICENSES:
            errors.append(f"License không thuộc allowlist cho {pkg}: {lic}")
        py_rows.append(f"| `{pkg}` | `{ver}` | `{lic}` | {desc} |")

    img_rows: list[str] = []
    for img in docker_imgs:
        meta = IMAGE_METADATA.get(img)
        if not meta:
            errors.append(f"Docker image chưa khai báo metadata trong scripts/dependencies.py: {img}")
            continue
        lic, desc = meta
        if lic not in ALLOWED_IMAGE_LICENSES:
            errors.append(f"License Docker image không thuộc allowlist cho {img}: {lic}")
        img_rows.append(f"| `{img}` | `{lic}` | {desc} |")

    fe_rows: list[str] = []
    for pkg, ver in fe_libs:
        meta = FRONTEND_METADATA.get(pkg)
        if not meta:
            errors.append(f"Thư viện Frontend chưa khai báo metadata trong scripts/dependencies.py: {pkg}")
            continue
        lic, desc = meta
        if lic not in ALLOWED_FRONTEND_LICENSES:
            errors.append(f"License Frontend không thuộc allowlist cho {pkg}: {lic}")
        fe_rows.append(f"| `{pkg}` | `{ver}` | `{lic}` | {desc} |")

    if errors:
        raise ValueError("\n".join(errors))

    lines = [
        "<!-- SPDX-License-Identifier: Apache-2.0 -->",
        "# Danh sách Phụ thuộc & Giấy phép (Dependencies & Licenses)",
        "",
        "> Tệp này được sinh và kiểm chứng tự động bởi [`scripts/dependencies.py`](scripts/dependencies.py). Không chỉnh sửa thủ công — chạy `make dependencies` sau khi cập nhật thư viện hoặc Docker image.",
        "",
        "## 1. Thư viện Python Backend (`backend/requirements.txt`)",
        "",
        "| Gói | Phiên bản | Giấy phép (SPDX) | Mục đích sử dụng |",
        "|---|---|---|---|",
        *py_rows,
        "",
        "## 2. Container Images (`docker-compose.yml` & `backend/Dockerfile`)",
        "",
        "| Image (đã ghim phiên bản) | Giấy phép (SPDX) | Vai trò |",
        "|---|---|---|",
        *img_rows,
        "",
        "## 3. Thư viện Frontend (`web/`)",
        "",
        "| Thư viện | Phiên bản | Giấy phép | Mục đích sử dụng |",
        "|---|---|---|---|",
        *fe_rows,
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Kiểm toán phụ thuộc & sinh DEPENDENCIES.md")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Chỉ kiểm tra allowlist, ghim phiên bản và độ khớp DEPENDENCIES.md (trả mã lỗi nếu lệch).",
    )
    args = parser.parse_args()

    try:
        expected = generate_markdown()
    except ValueError as exc:
        print(f"[FAIL] Kiểm toán phụ thuộc thất bại:\n{exc}", file=sys.stderr)
        return 1

    if args.check:
        if not OUTPUT_FILE.exists():
            print("[FAIL] Thiếu DEPENDENCIES.md. Chạy `make dependencies` để tạo.", file=sys.stderr)
            return 1
        actual = OUTPUT_FILE.read_text(encoding="utf-8")
        if actual != expected:
            print(
                "[FAIL] DEPENDENCIES.md bị lệch so với requirements.txt / docker-compose.yml / web/*.html. "
                "Chạy `make dependencies` để đồng bộ.",
                file=sys.stderr,
            )
            return 1
        print("[PASS] Toàn bộ phụ thuộc Python, Docker images & Frontend hợp lệ và khớp DEPENDENCIES.md.")
        return 0

    OUTPUT_FILE.write_text(expected, encoding="utf-8")
    print(f"[OK] Đã sinh {OUTPUT_FILE.relative_to(ROOT_DIR)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
