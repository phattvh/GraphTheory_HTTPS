<p align="center">
  <img src="web/assets/logo.svg" alt="HTTPS — GraphTheory Exam Scheduler" width="220">
</p>

<h1 align="center">GraphTheory_HTTPS</h1>

<p align="center">
  Hệ thống xếp lịch thi tập trung cho sinh viên bằng thuật toán tô màu đồ thị (<strong>DSatur</strong> &amp; <strong>Welsh–Powell</strong>) kết hợp phân phòng <strong>First-Fit Decreasing (FFD)</strong>, đóng gói 100% Docker-First với Auto HTTPS.
</p>

Tài liệu thiết kế chi tiết nằm trong thư mục [docs](docs/README.md). Nhật ký thay đổi theo từng giai đoạn được ghi trong [CHANGELOG.md](CHANGELOG.md).

## Thành phần hệ thống

| Thành phần               | Công nghệ / Image                                                                | Vai trò chính                                                                                                                                |
| ------------------------ | -------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| **Reverse Proxy & Web**  | `caddy:2-alpine`                                                                 | Auto HTTPS (`local_certs`), Security Headers (HSTS, `X-Frame-Options`, `nosniff`), phục vụ giao diện tĩnh `web/` và proxy `/api/*`, `/docs*` |
| **Backend & Thuật toán** | `python:3.12-slim` (FastAPI, NetworkX, SQLAlchemy, PyJWT, bcrypt)                | Xác thực Native JWT + RBAC, CRUD dữ liệu danh mục, dựng đồ thị xung đột $G=(V,E,W)$, tô màu DSatur/Welsh–Powell & phân phòng FFD             |
| **Cơ sở dữ liệu**        | `postgres:16-alpine`                                                             | Lưu trữ chuẩn 3NF gồm 9 bảng (bao gồm `audit_log`), ràng buộc toàn vẹn `CHECK`/`UNIQUE`/`FK`, 12 chỉ mục B-tree và giao dịch ACID             |
| **Giao diện người dùng** | HTML5, Tailwind CSS tĩnh (biên dịch sẵn), Vanilla JS (`Cytoscape.js`, `FullCalendar`, `Chart.js`) | Cổng Quản trị (CRUD phân trang, đồ thị tương tác, lịch toàn trường, thống kê) và Cổng Sinh viên tra cứu lịch cá nhân                         |

## Khởi chạy nhanh (100% Docker Images)

Chỉ cần cài **Docker (có Docker Compose)**, **Git** và **make** (không cần cài PostgreSQL hay Python venv trực tiếp trên máy):

```bash
git clone https://github.com/phattvh/GraphTheory_HTTPS.git
cd GraphTheory_HTTPS
cp .env.example .env
make up
```

Sau khi khởi chạy thành công:

- **Trang Quản trị (HTTPS):** `https://localhost` _(hoặc HTTP: `http://localhost:8080`)_
- **Đăng nhập:** `https://localhost/login.html` _(ngay sau `make up`, `db/init/init.sql` đã tạo sẵn tài khoản quản trị mặc định `admin` / `admin@graphtheory.edu.vn`, mật khẩu `admin123`)_
- **Nạp dữ liệu mẫu & tài khoản SV demo:** Chạy `make seed-demo` _(hoặc `seed_data.bat` trên Windows)_ để nạp 2 kỳ thi (`KTHK1_2026`, `KTDEMO_2026`), 15 môn, 100 SV, 10 phòng và tài khoản sinh viên mẫu `sv01` (`22110001` / `student123`).
- **Cổng Sinh viên:** `https://localhost/student.html`
- **Swagger UI (FastAPI):** `https://localhost/docs`

## Lệnh vận hành & Kiểm thử (`Makefile`)

Dự án chuẩn hóa toàn bộ thao tác Docker, nạp dữ liệu mẫu và **53 bộ kiểm thử tự động** thông qua [Makefile](Makefile). Chạy `make help` (hoặc `make`) để xem nhanh danh sách lệnh:

| Lệnh                | Mô tả                                                                                                                                                                            |
| :------------------ | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `make help`         | Hiển thị danh sách toàn bộ lệnh hỗ trợ                                                                                                                                           |
| `make up`           | Khởi chạy 3 container Docker (`postgres`, `fastapi`, `caddy`)                                                                                                                    |
| `make down`         | Dừng toàn bộ container Docker                                                                                                                                                    |
| `make logs`         | Xem log realtime (100 dòng gần nhất) của các container                                                                                                                           |
| `make seed`         | Nạp dữ liệu mẫu idempotent vào PostgreSQL (`KTHK1_2026`, `KTDEMO_2026`, 15 môn, 100 SV, 10 phòng, `sv01`)                                                                        |
| `make seed-demo`    | Nạp dữ liệu mẫu + tự chạy xếp lịch DSatur + công bố kỳ thi (`cong_bo`) để demo ngay cả Admin & Sinh viên                                                                         |
| `make db-reset`     | Dựng lại toàn bộ volume PostgreSQL (chạy lại `init.sql`) và nạp lại dữ liệu mẫu *(chỉ dùng cho dev)*                                                                             |
| `make check`        | Chạy toàn bộ cổng chất lượng (`lint` + `test`)                                                                                                                                   |
| `make lint`         | Kiểm tra cú pháp Python, kiểm toán phụ thuộc/license (`DEPENDENCIES.md`) & toàn vẹn tài liệu                                                                                     |
| `make dependencies` | Sinh lại [DEPENDENCIES.md](DEPENDENCIES.md) từ `requirements.txt`, `docker-compose.yml` và `web/*.html`                                                                          |
| `make dist`         | Đóng gói mã nguồn phát hành `dist/GraphTheory_HTTPS-<VERSION>.tar.gz` kèm `SHA256SUMS`                                                                                           |
| `make test`         | Chạy toàn bộ **53 bộ kiểm thử** (`test-host` + `test-backend`)                                                                                                                   |
| `make test-host`    | Chạy 26 bộ test HTTP HTTPS, CRUD/bulk-delete/vòng đời kỳ thi, giao diện/runtime JS (`layout`, `login`, `api_client`, `graph_*`, `calendar_ui`, `student_portal`, `print_schedule_ui`, `account_lifecycle_ui`, `lifecycle_audit_pagination`, `stats_ui`, `performance_optimization`, `saigonos_craft`, E2E & docs) |
| `make test-backend` | Chạy 27 bộ test CSDL/CASCADE QA, ORM/Schemas/Import-Export ACID, Seed, thuật toán đồ thị/FFD/Verifier/Edge-Cases/Analytics, API lịch thi/UC11/UC12 CSV/XLSX/đồ thị/thống kê, RBAC & JWT |
| `make clean`        | Dọn thư mục cache (`__pycache__`, `.pytest_cache`, `.ruff_cache`, `htmlcov`, `dist`)                                                                                             |

## Tài liệu hướng dẫn & Tham gia phát triển

- **Cài đặt & triển khai:** [docs/10. Setup and deployment guide.md](docs/10.%20Setup%20and%20deployment%20guide.md)
- **Hướng dẫn sử dụng (Admin & Sinh viên):** [docs/11. User guide.md](docs/11.%20User%20guide.md)
- **Lộ trình phát triển (Roadmap):** [docs/roadmap.md](docs/roadmap.md)
- **Toàn bộ tài liệu thiết kế:** [docs/README.md](docs/README.md)
- **Quy trình đóng góp & Git:** [CONTRIBUTING.md](CONTRIBUTING.md)
- **Chính sách bảo mật & báo lỗ hổng:** [SECURITY.md](SECURITY.md)
- **Danh sách phụ thuộc & giấy phép OSI:** [DEPENDENCIES.md](DEPENDENCIES.md)

## Giấy phép

Dự án được phát hành theo giấy phép [Apache-2.0](LICENSE).
