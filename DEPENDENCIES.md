<!-- SPDX-License-Identifier: Apache-2.0 -->
# Danh sách Phụ thuộc & Giấy phép (Dependencies & Licenses)

> Tệp này được sinh và kiểm chứng tự động bởi [`scripts/dependencies.py`](scripts/dependencies.py). Không chỉnh sửa thủ công — chạy `make dependencies` sau khi cập nhật thư viện hoặc Docker image.

## 1. Thư viện Python Backend (`backend/requirements.txt`)

| Gói | Phiên bản | Giấy phép (SPDX) | Mục đích sử dụng |
|---|---|---|---|
| `fastapi` | `0.115.6` | `MIT` | Web framework ASGI xây dựng REST API & OpenAPI |
| `uvicorn[standard]` | `0.34.0` | `BSD-3-Clause` | ASGI server chạy FastAPI kèm uvloop/websockets |
| `networkx` | `3.4.2` | `BSD-3-Clause` | Thư viện lý thuyết đồ thị (dựng đồ thị xung đột G=(V,E,W)) |
| `pydantic` | `2.10.4` | `MIT` | Xác thực & tuần tự hóa dữ liệu đầu vào/ra (Pydantic v2) |
| `sqlalchemy` | `2.0.36` | `MIT` | ORM & quản lý giao dịch ACID cho PostgreSQL |
| `psycopg2-binary` | `2.9.10` | `LGPL-3.0-or-later` | Driver kết nối PostgreSQL cho SQLAlchemy |
| `pyJWT` | `2.10.1` | `MIT` | Ký và xác minh JSON Web Token (HS256) |
| `bcrypt` | `4.2.1` | `Apache-2.0` | Băm mật khẩu một chiều kèm salt ngẫu nhiên (cost 12) |
| `openpyxl` | `3.1.5` | `MIT` | Đọc & xuất tệp Excel (.xlsx) chuẩn Times New Roman |
| `python-multipart` | `0.0.20` | `Apache-2.0` | Phân tích biểu mẫu multipart/form-data cho upload CSV/Excel |

## 2. Container Images (`docker-compose.yml` & `backend/Dockerfile`)

| Image (đã ghim phiên bản) | Giấy phép (SPDX) | Vai trò |
|---|---|---|
| `postgres:16-alpine` | `PostgreSQL` | Cơ sở dữ liệu quan hệ PostgreSQL 16 (lược đồ 9 bảng 3NF) |
| `caddy:2-alpine` | `Apache-2.0` | Reverse proxy HTTPS tự động, nén zstd/gzip & security headers |
| `python:3.12-slim` | `PSF-2.0` | Base image Python 3.12 cho container FastAPI backend |

## 3. Thư viện Frontend (`web/`)

| Thư viện | Phiên bản | Giấy phép | Mục đích sử dụng |
|---|---|---|---|
| `@fullcalendar/core` | `6.1.15` | `MIT` | Gói bản địa hóa tiếng Việt cho FullCalendar |
| `chart.js` | `4.4.7` | `MIT` | Biểu đồ thống kê tỷ lệ lấp đầy phòng thi & phân bố thi/ngày |
| `cytoscape` | `3.30.4` | `MIT` | Trực quan hóa đồ thị xung đột môn thi tương tác |
| `fullcalendar` | `6.1.15` | `MIT` | Hiển thị lịch thi toàn trường & lịch thi cá nhân theo Tuần/Ngày/Tháng |
| `gsap` | `3.15.1` | `GSAP-Standard-No-Charge` | Thư viện chuyển động UI (tôn trọng prefers-reduced-motion) |
| `tailwindcss` | `3.4.17` | `MIT` | Framework CSS tiện ích (biên dịch sẵn thành web/css/tailwind.min.css) |
