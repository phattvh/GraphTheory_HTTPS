# Nhật ký thay đổi (Changelog)

Tài liệu ghi nhận chi tiết mọi thay đổi đáng chú ý của dự án **GraphTheory_HTTPS** theo từng cột mốc phát triển, tham chiếu theo quy ước [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) và [Conventional Commits](https://www.conventionalcommits.org/).

---

## [Chưa phát hành]

---

## [1.7.0] - 2027-01-02

Nâng cấp hộp thoại xuất Excel thành **Modal Xem trước bảng dữ liệu 11 cột** chuẩn Times New Roman cho cả Quản trị viên và Sinh viên, đồng thời tinh gọn bản in PDF, giao diện Cổng Sinh viên và cải thiện độ ổn định CI/CD.

### Bổ sung và thay đổi
- **Modal Xem trước bảng Excel 11 cột (`web/js/core/auth.js`, `web/js/admin/calendar.js`, `web/js/student/portal.js`, `web/css/layout.css`):**
  - Mở rộng `confirmExcelExportAction()` hỗ trợ chế độ xem trước bảng dữ liệu (`options.preview`), tự khóa nút **`Tải Excel (.xlsx)`** khi bộ lọc ra 0 dòng và ẩn dòng mô tả phụ thừa.
  - Hiển thị trực quan 11 cột tách từng phòng thi khớp 100% Backend (`Times New Roman`, tiêu đề cột cố định xanh navy `#1E3A5F`, kẻ ô, sọc zebra, giới hạn 50 dòng đầu) trên cả **Lịch thi toàn trường** và **Cổng Sinh viên**.
- **Tinh gọn xuất Excel, bản in PDF & dữ liệu mẫu (`backend/routers/schedule.py`, `web/calendar.html`, `scripts/seed.py`):**
  - Rút gọn file xuất lịch thi từ 13 cột xuống **11 cột** (bỏ `Tên phòng`, `Tòa nhà`), định dạng ngày thi `dd/mm/yyyy` cho `.xlsx` và làm gọn phụ đề tên kỳ thi.
  - Tinh gọn bản in PDF A4 của Quản trị viên xuống **8 cột** (bỏ cột `Tòa nhà`) và bỏ tiền tố/hậu tố thừa ở dòng phụ đề.
  - Chuẩn hóa tên kỳ thi mẫu `KTHK1_2026` sang `"Kỳ thi kết thúc học phần học kì 1 năm học 2026 - 2027"`.
- **Tinh gọn giao diện Cổng Sinh viên (`web/student.html`, `web/js/student/portal.js`):**
  - Đổi tiêu đề banner thành **"Lịch thi kết thúc học phần"**, bỏ dòng chú thích phụ và badge số môn thừa; đồng bộ màu xanh lục (emerald) cho nút **Tải lịch thi Excel (.xlsx)** và bỏ hậu tố tòa nhà khỏi hiển thị phòng thi.

### Sửa lỗi & Kiểm thử
- **CI/CD & Cổng tài liệu (`.github/workflows/ci.yml`, `website/src/pages/index.js`, `tests/docs_website_test.py`):** Chuyển Caddy sang cổng non-privileged `8443` trong CI, đồng bộ Hero badge phiên bản trang chủ và bổ sung kiểm thử chống lệch phiên bản.
- **Kiểm thử & Tài liệu (`tests/export_schedule_csv_test.py`, `tests/export_excel_confirm_ui_test.py`, `tests/print_schedule_ui_test.py`, `docs/11. User guide.md`):** Cập nhật đầy đủ kịch bản kiểm thử 11 cột Excel, 8 cột PDF, `dd/mm/yyyy`, khóa nút 0 dòng và tài liệu hướng dẫn sử dụng.

---

## [1.6.1] - 2026-12-28

Bản phát hành bảo trì khắc phục lỗi chồng lấn bố cục trên màn hình đồ thị xung đột và đồng bộ hiển thị danh sách phát hành trên cổng tài liệu trực tuyến.

### Sửa lỗi
- **Đồ thị xung đột (`web/graph.html`):** Gom nút **Hiển thị toàn bộ đồ thị** (`#btn-graph-clear-focus`) và dòng chú thích trọng số cạnh (`#graph-edge-weight-note`) vào cùng một khối dọc (`flex-col`) ở góc dưới bên trái canvas để tránh đè chữ khi lọc theo ca thi.
- **Cổng tài liệu trực tuyến (`website/docusaurus.config.js`, `website/src/pages/index.js`):** Hiển thị đầy đủ toàn bộ các bản phát hành trên thanh bên blog và đồng bộ danh sách tin tức ngoài trang chủ.

### Thay đổi & Kiểm thử
- **Đồng bộ phiên bản (`website/package.json`):** Cập nhật trường phiên bản gói tài liệu Docusaurus theo chuỗi phát hành `1.6.x`.
- **Kiểm thử cổng tài liệu (`tests/docs_website_test.py`):** Bổ sung kiểm tra tự động bảo đảm danh sách bản phát hành trên sidebar và trang chủ luôn khớp với thư mục `website/news/`.

---

## [1.6.0] - 2026-12-19

Bổ sung hộp thoại xác nhận **Có / Không** trước khi xuất tệp Excel (`.xlsx`) trên cả giao diện Quản trị viên và Sinh viên, giúp tránh tải nhầm tệp và hiển thị rõ ngữ cảnh dữ liệu sắp xuất.

### Bổ sung
- **Modal xác nhận xuất Excel (`web/js/core/auth.js`):** Xây dựng thành phần dùng chung `confirmExcelExportAction()` và `closeExportExcelConfirmModal()`.
- **Tích hợp trên giao diện Admin & Sinh viên:**
  - `web/js/admin/crud/import_export.js`: Hỏi xác nhận trước khi xuất sao lưu danh mục `.xlsx`.
  - `web/js/admin/calendar.js`: Hỏi xác nhận kèm tên kỳ thi và bộ lọc hiện tại trước khi xuất lịch thi toàn trường `.xlsx`; tự động đóng hộp thoại nếu người dùng chuyển sang in lịch.
  - `web/js/student/portal.js`: Hỏi xác nhận trước khi sinh viên tải lịch thi cá nhân `.xlsx`.
- **Kiểm thử & CI (`tests/export_excel_confirm_ui_test.py`, `Makefile`, `.github/workflows/ci.yml`):** Bổ sung bộ kiểm thử thứ **55** xác minh hộp thoại xác nhận trên mọi luồng xuất Excel và đăng ký vào CI.

---

## [1.5.1] - 2026-12-18

Bản phát hành bảo trì tinh chỉnh nút điều hướng từng bước trên thanh mô phỏng đồ thị xung đột.

### Thay đổi
- **Thanh mô phỏng đồ thị (`web/graph.html`):** Bổ sung nhãn chữ **Trước** / **Sau** kèm biểu tượng tam giác SVG `13×13` cho `#btn-demo-prev` và `#btn-demo-next`, căn đều chiều cao `30px` (`font-size: 12px`) ngang hàng với nút phát mô phỏng.

---

## [1.5.0] - 2026-12-16

Bổ sung thanh mô phỏng thuật toán tô màu từng bước (DSatur / Welsh–Powell) gộp trực tiếp nút lưu lịch thi trên màn hình đồ thị xung đột, đồng thời làm mới sơ đồ kiến trúc và nhận diện thương hiệu trên cổng tài liệu trực tuyến.

### Bổ sung và thay đổi
- **Mô phỏng tô màu từng bước & gộp luồng lưu lịch (`web/graph.html`, `web/js/admin/graph.js`):**
  - Thêm thanh điều khiển mô phỏng `#graph-demo-player` cho thuật toán **DSatur** và **Welsh–Powell** với nút phát/tạm dừng, bước lùi/tiến (`40×34px`), tô nổi đỉnh đang xét và đỉnh kề chặn màu, cùng phím tắt bàn phím (`Space`, `←`, `→`, `R`).
  - Gộp thao tác xếp lịch vào nút **`Lưu lịch thi`** (`#btn-demo-save-schedule`, gọi `saveCurrentAlgorithmSchedule()` → `POST /api/v1/exams/{id}/schedule`) ngay trên thanh điều khiển phía dưới; gỡ nút `#btn-run-schedule`, modal `#schedule-run-modal` và dòng `#demo-step-narration` thừa.
  - Tự động khóa nút lưu lịch kèm tooltip khi kỳ thi đang ở trạng thái `cong_bo`, đồng bộ chú giải màu ca thi theo từng bước mô phỏng và tạm khóa lọc theo ca khi đang phát playback.
- **Sơ đồ kiến trúc & cổng tài liệu (`website/static/img/architecture.svg`, `website/`, `docs/`):**
  - Vẽ lại `architecture.svg` theo bố cục phân tầng trên-xuống tối giản với đường nối vuông góc, khối trụ 3D `PostgreSQL 16` căn giữa đối xứng và cụm logo `HTTPS` + chú thích cân đối ở góc trên bên phải.
  - Thống nhất tên thương hiệu **HTTPS** trên toàn bộ tài liệu và cổng đọc trực tuyến, đồng bộ biểu đồ luồng `UC08`, `UC09`, `UC12`, `UC14` và hướng dẫn sử dụng.
- **Kiểm thử (`tests/graph_ui_test.py`, `tests/schedule_ui_test.py`):**
  - Bổ sung kiểm thử thanh mô phỏng từng bước, đồng bộ chú giải màu, khóa lọc khi đang phát và chuyển toàn bộ kiểm thử xếp lịch sang luồng lưu trực tiếp ở thanh điều khiển phía dưới.

---

## [1.4.0] - 2026-12-13

Chuẩn hóa mã số sinh viên theo định dạng HCMUE (`51.01.103/104.xyz`), nâng cấp giao diện đồ thị xung đột, tăng bảo vệ vòng đời kỳ thi và tinh gọn màn hình lịch thi, thống kê.

### Bổ sung và thay đổi
- **Định dạng MSSV HCMUE (`51.01.103/104.xyz`):** Cập nhật `scripts/seed.py`, `scripts/seed_data.bat`, mẫu import/export, OpenAPI schema, placeholder giao diện, tài liệu và toàn bộ bộ kiểm thử theo mã sinh viên mới (tài khoản sinh viên mẫu `51.01.104.001`).
- **Giao diện đồ thị xung đột (`web/graph.html`, `web/js/admin/graph.js`):** Tự xuống dòng mã môn dài thành 2 dòng, đổi nút chưa tô màu sang nền trắng viền đen tăng tương phản, thêm thanh trượt zoom `40%–200%`, thanh thông báo phản hồi và đồng bộ trạng thái ngay sau khi xếp lịch.
- **Tinh gọn lịch thi và thống kê:** Bỏ nút xuất CSV trên trang lịch thi quản trị (`web/calendar.html`, giữ Excel `.xlsx` và in PDF A4); rút gọn trang thống kê (`web/stats.html`, `web/js/admin/stats.js`) còn 2 biểu đồ trọng tâm (so sánh DSatur vs Welsh–Powell và phân bố số môn thi/ngày của sinh viên).

### Sửa lỗi
- **Vòng đời kỳ thi (`backend/routers/master_data.py`):** Chặn công bố kỳ thi chưa xếp lịch với thông báo `409 Conflict` rõ ràng; tự động xóa sạch `lich_thi` và `ca_thi` đã lưu khi đặt lại kỳ thi về trạng thái `khoi_tao`.

---

## [1.3.1] - 2026-12-13

Bản phát hành bảo trì mở rộng ghi nhật ký thao tác (`audit_log`) cho toàn bộ thao tác CRUD trên cả 5 danh mục quản trị và đồng bộ hủy cache khi xóa hàng loạt.

### Sửa lỗi và bổ sung
- **Ghi nhật ký đầy đủ cho CRUD (`backend/routers/master_data.py`):** Tự động ghi `CRUD_CREATE`, `CRUD_UPDATE`, `CRUD_DELETE` và `CRUD_BULK_DELETE` vào bảng `audit_log` cho tất cả 5 danh mục (`ky_thi`, `mon_hoc`, `sinh_vien`, `phong_thi`, `dang_ky_thi`), bao gồm xóa sinh viên kèm tài khoản và xóa hàng loạt.
- **Đồng bộ cache:** Bổ sung hủy TTL cache (`invalidate_exam_cache()`) sau thao tác xóa hàng loạt và thêm/xóa sinh viên kèm tài khoản.
- **Kiểm thử và tài liệu:** Bổ sung kiểm chứng hành động `CRUD_*` trong `tests/lifecycle_audit_pagination_test.py` và cập nhật `docs/11. User guide.md`.

---

## [1.3.0] - 2026-12-13

Bản phát hành bổ sung cổng tài liệu trực tuyến Docusaurus (triển khai tại `https://https.runs-on.dev`), hợp nhất dữ liệu mẫu theo 9 học phần CNTT HCMUE (`COMP1010`–`COMP1701`) và tối ưu mượt giao diện đồ thị, lịch thi cùng hiệu ứng nền.

### Bổ sung
- **Cổng tài liệu Docusaurus (`website/`):** Trang chủ và cổng đọc tài liệu trực tuyến tại `https://https.runs-on.dev` kèm sơ đồ `architecture.svg`, mục tin tức phát hành, tìm kiếm tiếng Việt, workflow tự động xuất bản `.github/workflows/pages.yml` và bộ kiểm thử `tests/docs_website_test.py` (54 bộ kiểm thử).

### Thay đổi và tối ưu
- **Dữ liệu mẫu thống nhất (`KTHK1_2026`):** Hợp nhất `scripts/seed.py` thành 1 kỳ thi thưa duy nhất với 9 học phần CNTT HCMUE (`COMP1010`–`COMP1701`, 14 cạnh, 42 sinh viên, 84 đăng ký, 10 phòng; DSatur 3 ca vs Welsh–Powell 4 ca) và đồng bộ mẫu import, placeholder UI, OpenAPI schema cùng toàn bộ kiểm thử.
- **Hiệu năng và giao diện frontend:** Pre-render offscreen sprite cho `snowfall.js` (loại bỏ `shadowBlur` và cấp phát gradient mỗi frame), dọn `matchMedia` trong `motion.js`, gỡ `backdrop-blur-sm` trên khung đồ thị, điều chỉnh kích thước nút Cytoscape cho nhãn `COMPxxxx` và cải thiện giãn cách/batch rendering trên FullCalendar (`web/calendar.html`, `web/js/admin/calendar.js`).
- **Chuẩn hóa tài liệu:** Việt hóa toàn bộ nhãn sidebar, bỏ số thứ tự `01.`–`11.` và cụm tiếng Anh trong ngoặc ở tiêu đề, vuốt lại văn phong kỹ thuật tự nhiên.

---

## [1.2.1] - 2026-12-12

Bản phát hành bảo trì khắc phục lỗi import sau tái cấu trúc mô-đun, bổ sung kịch bản demo trực quan `KTDEMO_2026` + `scripts/seed_data.bat`, tinh gọn `Makefile` và đồng bộ tài liệu hướng dẫn.

### Bổ sung & Tiện ích Demo
- **Kỳ thi demo trực quan (`KTDEMO_2026`):** Mở rộng `scripts/seed.py` nạp song song kỳ thi chuẩn `KTHK1_2026` (15 môn) và kỳ thi thưa `KTDEMO_2026` (9 môn) giúp trình diễn đồ thị xung đột gọn đẹp hơn.
- **Trình nạp nhanh trên Windows (`scripts/seed_data.bat`):** Bổ sung script tương tác hỗ trợ chọn nạp dữ liệu mẫu, chạy demo hoặc reset CSDL trên Windows (tự động `cd /d "%~dp0.."` về thư mục gốc repo).

### Sửa lỗi & Tinh gọn
- **Khắc phục lỗi import sau tách mô-đun:** Khôi phục đầy đủ import (`Union`, `MAX_PG_BIGINT`, `SQL_CHECK_EXAM_EXISTS`, `SQL_FETCH_EXAM_GRAPH_ASSIGNMENTS`, `_coerce_date`, `execute_scheduling_pipeline`) trên 4 tệp dịch vụ xếp lịch (`scheduler_service.py`, `graph_query.py`, `schedule_persistence.py`, `stats_service.py`) và loại bỏ định nghĩa `_coerce_date` trùng lặp.
- **Tinh gọn `Makefile`:** Loại bỏ các lệnh thừa (`make check`, `make dependencies`, `make dist`), chuyển bước đóng gói phát hành trực tiếp vào `.github/workflows/ci.yml` và `.github/workflows/release.yml`.
- **Đồng bộ tài liệu:** Cập nhật `README.md`, `CONTRIBUTING.md`, `docs/09. Project structure.md` và `docs/10. Setup and deployment guide.md` làm rõ tài khoản `admin` mặc định (`db/init/init.sql`) so với tài khoản mẫu `sv01` (`scripts/seed.py`), đường dẫn `scripts/seed_data.bat` và bảng lệnh `Makefile` mới.

---

## [1.2.0] - 2026-12-09

Tái cấu trúc kiến trúc mô-đun cho hai tệp mã nguồn lớn nhất của dự án (Backend xếp lịch & Frontend quản lý danh mục CRUD), tăng rõ rệt tính *locality*, khả năng đọc hiểu và bảo trì dài hạn mà vẫn bảo đảm tương thích ngược 100%.

### Tái cấu trúc Kiến trúc (Architecture Refactoring)
- **Backend (`backend/services/`):** Tách `scheduler_service.py` (~1.800 dòng) thành 4 mô-đun chuyên trách:
  - `backend/services/graph_query.py` (~441 dòng): Truy vấn đồ thị xung đột $G=(V,E,W)$, phòng thi khả dụng và kết xuất payload Cytoscape.js (`UC08.1`, `UC09`).
  - `backend/services/schedule_persistence.py` (~637 dòng): Quy đổi khung giờ ca thi chuẩn 6h30 (bỏ Chủ nhật) và lưu lịch thi ACID vào PostgreSQL (`UC08.4`).
  - `backend/services/stats_service.py` (~413 dòng): Tổng hợp KPI, phân bố ca/ngày và đối chứng thuật toán DSatur vs Welsh–Powell (`UC13`, `UC14`).
  - `backend/services/scheduler_service.py` (~415 dòng): Điều phối pipeline (`execute_scheduling_pipeline`, `run_exam_schedule`) và tái xuất (re-export) đầy đủ ký hiệu công khai để giữ tương thích ngược 100%.
- **Frontend (`web/js/admin/crud/`):** Tách `web/js/admin/crud.js` (~3.455 dòng) theo từng thực thể nghiệp vụ:
  - `web/js/admin/crud.js` (~937 dòng): Lõi trạng thái, phân trang server-side, bulk-delete và điều phối khởi tạo.
  - `web/js/admin/crud/students.js`, `exams.js`, `courses.js`, `rooms.js`, `registrations.js`, `import_export.js`: Mỗi thực thể 1 tệp độc lập, tải theo thứ tự trên `web/index.html`.
- **Kiểm thử & Tài liệu:** Thêm `tests/crud_bundle_helper.py` đồng bộ cho các bộ kiểm thử UI, cập nhật `docs/09. Project structure.md` và `docs/roadmap.md`.

---

## [1.1.0] - 2026-12-09

Bản phát hành nâng cấp lớn của **GraphTheory_HTTPS** bổ sung quản lý vòng đời tài khoản & mật khẩu, đăng nhập bằng MSSV/Email, bảo vệ vòng đời kỳ thi (`cong_bo` lock + Hủy công bố + Audit Log), phân trang server-side, xuất Excel chuẩn Times New Roman & in PDF A4, khung giờ ca thi 6h30 (bỏ Chủ nhật), tối ưu tốc độ 3 tầng (Tailwind biên dịch sẵn, Caddy caching, Backend TTL cache) và chuẩn hóa Open-Source SaigonOS Craft (REUSE/SPDX, `DEPENDENCIES.md`, CI/Release tự động, WCAG A11y).

### Chuẩn hóa Open-Source (SaigonOS Craft) & Accessibility (2026-12-09)
- **Bản quyền REUSE/SPDX & Chuỗi cung ứng:**
  - Bổ sung `REUSE.toml`, `LICENSES/Apache-2.0.txt`, ghim cứng (`==`) toàn bộ 10 thư viện trong `backend/requirements.txt`.
  - Thêm `scripts/dependencies.py` kiểm toán allowlist giấy phép OSI, cấm `:latest`, tự sinh và đối chiếu `DEPENDENCIES.md` qua `make dependencies` / `make lint`.
- **CI/CD, Quản trị cộng đồng & Lộ trình:**
  - Bổ sung `.github/workflows/ci.yml` (3 job song song `lint`, `test-static`, `integration-docker` + cổng tổng hợp `required`), `.github/workflows/release.yml` (đóng gói `tar.gz` + `SHA256SUMS` + draft/publish release) và `scripts/release_notes.py`.
  - Bổ sung `.github/ISSUE_TEMPLATE/` (`bug_report.yml`, `feature_request.yml`, `config.yml`), `docs/roadmap.md`, nâng cấp `SECURITY.md` với bảng phiên bản hỗ trợ, liên kết GitHub Private Vulnerability Reporting và SLA 7 ngày; bổ sung `make check`, `make lint`, `make dependencies`, `make dist` vào `Makefile`.
- **Accessibility (WCAG) & MDX Safety:**
  - Đổi thẻ `<h1>` trong bản in `.print-only` trên `web/calendar.html` và `web/student.html` thành `<h2 class="https-print-title">` để mỗi trang có đúng 1 `<h1>`.
  - Bổ sung `aria-label` cho `#import-file-input` (`web/index.html`) và checkbox `remember` (`web/login.html`); bọc `<= 5MB` trong backticks ở `docs/11. User guide.md`.
- **Kiểm thử:** Thêm `tests/saigonos_craft_test.py` (nâng tổng lên **53 bộ test**: `26 test-host` + `27 test-backend`).

### Tối ưu Hiệu năng 3 Tầng (2026-12-06)
- **Frontend:** Biên dịch sẵn Tailwind CSS v3 thành `web/css/tailwind.min.css` (~6.6KB gzip), loại bỏ hoàn toàn script render-blocking `cdn.tailwindcss.com` (~350KB JS biên dịch lúc chạy) trên cả 5 trang ứng dụng; thêm `<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin />` và tối ưu `web/js/core/snowfall.js` (giới hạn ~30fps, hủy hẳn `requestAnimationFrame` khi ẩn tab qua `visibilitychange`).
- **Caddy HTTP Caching:** Bổ sung `Cache-Control: public, max-age=604800, stale-while-revalidate=86400` cho `/assets/*`, `/css/*` trong `Caddyfile` kèm tham số phiên bản `?v=` trên CSS, giữ `no-cache` (ETag 304) cho HTML & JS.
- **Backend TTL Cache:** Thêm `backend/services/cache_service.py` (in-memory TTL 30s, cô lập theo DB engine, tự hủy ngay lập tức khi có ghi dữ liệu qua xếp lịch, CRUD hoặc Import) cho `GET /api/v1/exams/{id}/graph` và `GET /api/v1/exams/{id}/stats` (giảm ~55–61% độ trễ truy vấn lặp).
- **Kiểm thử:** Thêm `tests/performance_optimization_test.py` (nâng tổng lên **52 bộ test**: `25 test-host` + `27 test-backend`).

### Sửa lỗi, Dọn dẹp & Đồng bộ Tài liệu (2026-12-06)
- **Sửa lỗi Backend & Runtime:**
  - Sửa `NameError: BIGINT_PK` thành `BigInteger` trong model `AuditLog` (`backend/models/models.py`) khiến `scripts/seed.py` và các script backend không khởi động được.
  - Sửa `_build_master_orm_rows` trong `backend/services/import_service.py` lọc theo đúng cột ORM của bảng (`model_cls.__table__.columns`) để tránh `TypeError` với trường `tao_tai_khoan` khi import hàng loạt Sinh viên.
  - Sửa tham chiếu biến đã xóa `CRUD_FETCH_LIMIT` thành `CRUD_PAGE_SIZE_DEFAULT` trong `web/js/admin/crud.js`.
  - Chỉnh khoảng đệm thẻ ca thi và mở rộng dropdown chọn kỳ thi trên Cổng Sinh viên (`web/student.html`) để không cắt tên kỳ thi và không dính viền giữa các ca liền kề.
- **Loại bỏ mã nguồn dư thừa:**
  - Xóa import không dùng (`NguoiDung`, `KyThi`) trong `backend/main.py`, hàm thừa `switchAdminTab` trong `web/js/admin/layout.js`, 4 lớp CSS không dùng trong `web/css/login.css`, và 2 tệp `.gitkeep` thừa (`db/init/.gitkeep`, `scripts/.gitkeep`).
  - Loại bỏ 2 khối header in cũ bị ẩn/trùng ID (`#calendar-print-header`, `#student-print-header`, `prepare*PrintHeader`, `format*PrintTimestamp`) trong `calendar.html`, `student.html`, `layout.css`, `calendar.js`, `portal.js`; nối thẳng `beforeprint` vào `renderCalendarPrintSheet` / `renderStudentPrintSheet` và cập nhật `tests/print_schedule_ui_test.py`.
- **Đồng bộ toàn bộ tài liệu:** Cập nhật `README.md`, `CONTRIBUTING.md`, `docs/README.md`, `docs/04`, `docs/06`, `docs/08`, `docs/09`, `docs/10`, `docs/11` đồng nhất với 9 bảng DB (`audit_log`), 12 chỉ mục, khung giờ ca thi 6h30 (bỏ Chủ nhật), đăng nhập MSSV/Email và đủ 51 bộ test.

### Thêm & Cải tiến (2026-12-06)
- **Bảo vệ vòng đời kỳ thi & Nhật ký thao tác Audit Log (Mục 2):**
  - Bổ sung nút **Hủy công bố** (`cong_bo` → `da_xep_lich`) trên bảng Kỳ thi (`web/js/admin/crud.js`) và Đồ thị xung đột (`web/graph.html`, `web/js/admin/graph.js`).
  - Khóa chỉnh sửa/xóa kỳ thi, thay đổi đăng ký thi và chạy xếp lịch lại khi kỳ thi đang ở trạng thái `cong_bo` (`409 Conflict`).
  - Thêm bảng `audit_log`, `GET /api/v1/audit-logs` (`require_admin`, phân trang/tìm kiếm), ghi log tự động cho các thao tác quan trọng và modal **Nhật ký** trên thanh điều hướng Admin (`web/js/admin/layout.js`).
- **Phân trang & tìm kiếm phía Server (Mục 3):**
  - Bổ sung header `X-Total-Count` trên cả 5 endpoint danh mục (`ky-thi`, `mon-hoc`, `sinh-vien`, `phong-thi`, `dang-ky-thi`) và thêm các PostgreSQL index cho cột lọc/tìm kiếm trong `db/init/init.sql` + startup migration (`backend/main.py`).
  - Thay bỏ tải cứng `limit=500` trong `web/js/admin/crud.js` bằng phân trang thật (`skip`, `limit`, tổng số bản ghi, thanh điều hướng trang & tìm kiếm debounce `q` xuống PostgreSQL).
  - Thêm bộ kiểm thử `tests/lifecycle_audit_pagination_test.py` (nâng tổng lên **51 bộ test**: `24 test-host` + `27 test-backend`).
- **Quản lý tài khoản & Đổi/Reset mật khẩu (Mục 1):**
  - Thêm tùy chọn `tao_tai_khoan` khi thêm sinh viên (`POST /api/v1/sinh-vien`) hoặc import CSV/Excel (`POST /api/v1/import/sinh_vien?tao_tai_khoan=true`) để tự động tạo tài khoản sinh viên (`username = MSSV`, mật khẩu mặc định = `MSSV`).
  - Thêm `POST /api/v1/auth/change-password` và modal **Đổi mật khẩu** thuần DOM dùng chung cho cả Admin và Sinh viên.
  - Thêm `POST /api/v1/sinh-vien/{id}/reset-password` và nút **Reset MK** trên bảng Sinh viên phía Admin.
  - Thêm bộ kiểm thử `tests/account_lifecycle_ui_test.py` (nâng tổng lên **50 bộ test**: `23 test-host` + `27 test-backend`).
- **Xuất Excel (`.xlsx`) chuẩn Times New Roman, Mẫu Excel & Bản in PDF A4:**
  - Thêm `backend/services/excel_style.py` định dạng font **Times New Roman**, căn lề theo ngữ nghĩa cột, kẻ khung, zebra rows và auto-fit cột cho cả xuất sao lưu danh mục, tải tệp mẫu (`?template=true`) và xuất lịch thi (`?format=xlsx`).
  - Bổ sung chọn xuất cả **Excel (`.xlsx`)** & **CSV (`.csv`)** trên Admin Danh mục (`web/index.html`) và Admin Lịch thi toàn trường (`web/calendar.html`), nối upload `FormData` thật cho cả `.csv` và `.xlsx`, nới rộng modal Import/Export cân đối 1 hàng.
  - Bổ sung bản in PDF chuyên dụng chuẩn A4 **Times New Roman** (`#calendar-print-sheet` A4 ngang & `#student-print-sheet` A4 dọc Phiếu dự thi cá nhân), kết hợp handler in của TV4 (`tests/print_schedule_ui_test.py`).
- **Khung giờ ca thi chuẩn của Trường & Đồ thị xung đột:**
  - Cập nhật khung giờ ca thi chuẩn (`Ca 1: 6h30–9h00`, `Ca 2: 9h10–11h40`, `Ca 3: 12h30–15h00`, `Ca 4: 15h10–17h40`) và tự động bỏ qua Chủ nhật khi xếp lịch.
  - Cải thiện đồ thị Cytoscape.js: hiển thị trọng số cạnh thẳng đứng vuông góc và tăng giãn cách bố cục.

---

## [1.0.0] - 2026-12-04

Phiên bản phát hành chính thức đầu tiên của **GraphTheory_HTTPS** — Hệ thống Xếp lịch Thi Đại học ứng dụng Lý thuyết Đồ thị (**DSatur**, **Welsh–Powell**, **First-Fit Decreasing** với Room Splitting & Shift Spilling), vận hành hoàn chỉnh trên Docker Compose + PostgreSQL 16 + FastAPI + Caddy HTTPS.

### Thêm (Added) — Tuần 2 / Ngày 8–14 (2026-11-28 → 2026-12-04)
- **Tích hợp Lõi Xếp lịch, Lưu ACID, Đối chứng & Kiểm thử Biên (`UC08`, TV1 & TV3):**
  - Trích xuất đồ thị $G=(V,E,W)$ bằng SQL Self-Join (`build_conflict_graph_from_db`), quy đổi `stt_ca` sang `ngay_thi`/`gio_bat_dau`/`gio_ket_thuc`, lưu nguyên tử `ca_thi`/`lich_thi` trong `transactional_scope(db)` (`POST /api/v1/exams/{id}/schedule`), API đối chứng Dry-Run DSatur vs Welsh–Powell (`POST /api/v1/exams/{id}/schedule/compare`), mô-đun phân tích `backend/algorithms/graph_analytics.py` và 10 kịch bản QA biên (`tests/scheduling_edge_cases_test.py`).
- **Import/Export CSV/Excel ACID, Xóa hàng loạt, Vòng đời Kỳ thi & CASCADE QA (`UC02`–`UC07`, TV2 & TV5):**
  - Hoàn thiện `POST /api/v1/import/{entity}` (rollback toàn lô, vô hiệu hóa Formula Injection `=`, `+`, `-`, `@`), `GET /api/v1/export/{entity}` (CSV UTF-8 BOM & XLSX), API & UI xóa hàng loạt (checkbox chọn nhiều), vòng đời kỳ thi (`khoi_tao` → `da_xep_lich` → `cong_bo`) và kiểm thử toàn vẹn `CASCADE` (`tests/ky_thi_cascade_qa_test.py`).
- **Đồ thị Xung đột Thực tế, Công bố Lịch thi & Tương tác Cytoscape.js (`UC09`, TV3 & TV5):**
  - Thêm `GET /api/v1/exams/{id}/graph` cấu trúc Cytoscape (`nodes` kèm ca/màu/phòng & `edges`), nối dữ liệu thật lên `web/graph.html`, modal chi tiết đỉnh (`deg(v)` & môn kề), chú giải màu theo ca và nút **Công bố lịch thi**.
- **Lịch thi Toàn trường, Cổng Sinh viên Chống IDOR & Xuất CSV UTF-8 BOM (`UC10`–`UC12`, TV3 & TV4):**
  - Hoàn thiện `GET /api/v1/exams/{id}/schedule` theo vai trò (`admin` toàn trường; `sinh_vien` bắt buộc `cong_bo` & lọc theo `mssv` từ JWT) và `GET /api/v1/exams/{id}/export/lich_thi` (CSV UTF-8 BOM + chống Formula Injection), nối vào FullCalendar trên `web/calendar.html` và `web/student.html`.
  - Tinh gọn giao diện Cổng sinh viên: bố cục toàn chiều rộng, header `Họ tên | MSSV`, bộ chọn ngày/tuần tương tác giữa nút `Trước` – `Sau`.
- **Thống kê KPI & 4 Biểu đồ Phân tích Chart.js (`UC13`, `UC14`, TV3 & TV4):**
  - Thêm `GET /api/v1/exams/{id}/stats` và nối dữ liệu thật 100% vào `web/stats.html` (`web/js/admin/stats.js`).
- **Loại bỏ 100% dữ liệu hard-code, Nâng cấp `seed.py`, Hiệu ứng Mùa lễ hội & Hoàn thiện Bộ Tài liệu (`docs/`):**
  - Gỡ sạch toàn bộ mảng dữ liệu mẫu hard-code khỏi `web/js/admin/graph.js` và `web/js/admin/stats.js`.
  - Mở rộng `scripts/seed.py` với cờ `--schedule`, `--publish`, `--demo` và lệnh `make seed-demo`.
  - Bổ sung hiệu ứng rơi theo mùa (`web/js/core/snowfall.js`: bông tuyết tinh thể 6 cánh trong Tháng 12, cánh hoa đào Tết trong Tháng 1–2, tôn trọng `prefers-reduced-motion` và ẩn khi in).
  - Hoàn thiện bộ tài liệu: `docs/10. Setup and deployment guide.md`, `docs/11. User guide.md`, cập nhật lộ trình 14 ngày + kiểm thử bảo mật riêng trên Google Sheet (`docs/08`), viết lại `CONTRIBUTING.md` theo chuẩn OSS và đồng bộ **48/48 bộ kiểm thử** (`21 test-host` + `27 test-backend`) trong `Makefile`.

### Đã thêm (Added) — Tuần 1 / Ngày 4–6 (2026-11-27)
- **Gia cố Kiến trúc, Bảo mật & Nền móng Tích hợp Tuần 2 (TV3):**
  - Bổ sung `openpyxl>=3.1.5` và `python-multipart>=0.0.18` vào `backend/requirements.txt` chuẩn bị cho API Upload CSV/Excel (`UC07`).
  - Khởi tạo tầng điều phối giao dịch ACID `backend/services/__init__.py` (`transactional_scope`) và đồng bộ đủ 12 `CheckConstraint` trong `backend/models/models.py` khớp 1:1 với `db/init/init.sql`.
  - Bổ sung kiểm chứng `Fail-Fast` trong `backend/core/config.py`: bắt buộc `JWT_SECRET >= 32 bytes` (256-bit) và từ chối secret mặc định khi `APP_ENV=production`.
  - Hiện thực hóa `web/js/core/api.js` (`apiFetch`, `apiGet`, `apiPost`, `apiPut`, `apiDelete`, `ApiRequestError`), nhúng sẵn trên cả 5 trang Admin/Student, gắn mã băm **SRI (`sha384`)** cho toàn bộ thư viện CDN ghim phiên bản, vá lỗ hổng giả mạo quyền `?role=` trong `web/js/core/auth.js` (`enforceRouteGuard`), thêm target `make db-reset` và bộ kiểm thử `tests/api_client_test.py` (**25/25 bộ test**).
- **API Quản lý Đăng ký dự thi (`UC05`, TV2 — Ngày 6):**
  - Mở rộng `backend/routers/master_data.py` và `backend/schemas/master_data.py` thêm CRUD `/api/v1/dang-ky-thi` và `/api/v1/ky-thi/{ky_thi_id}/dang-ky-thi` dùng `contains_eager` (0 truy vấn N+1), chống trùng `uq_dang_ky` (`409`) và bảo vệ bằng `require_admin` (nâng tổng số lên **24 endpoint** danh mục & đăng ký).
- **Module Kiểm chứng Lịch thi `Schedule Verifier` (`UC08.4`, TV1 — Ngày 6):**
  - Triển khai `backend/algorithms/verifier.py` (`verify_zero_conflicts`, `verify_room_capacities`, `verify_student_completeness`, `verify_schedule`), gia cố gộp khóa ca thi `int`/`str` khi phát hiện trùng phòng và chặn sĩ số số thực lẻ, kèm `tests/verifier_test.py` (**24/24 bộ test**).
- **Giao diện Thống kê KPI & Biểu đồ `Chart.js` (`UC13`, `UC14`, TV4 — Ngày 6):**
  - Hoàn thiện `web/stats.html` và `web/js/admin/stats.js`: 4 thẻ KPI tổng quan, 2 biểu đồ canvas `Chart.js` (đối chứng DSatur vs Welsh–Powell & Top học phần có bậc đỉnh cao nhất), bảng chi tiết căn giữa dùng 100% DOM `textContent` và bộ chọn chuyển đổi kỳ thi (hủy instance Chart cũ trước khi vẽ lại).
  - Thêm bộ kiểm thử `tests/stats_ui_test.py` và đăng ký vào `Makefile` (**23/23 bộ test**).
- **Giao diện Đồ thị Xung đột `Cytoscape.js` (`UC09`, TV5 — Ngày 6):**
  - Hoàn thiện `web/graph.html` và `web/js/admin/graph.js`: dựng đồ thị mẫu **10 đỉnh, 15 cạnh** tô 4 màu hợp lệ (0 cạnh trùng màu), hỗ trợ zoom/pan/fit, đổi bố cục (`cose`, `circle`, `grid`), inspector chi tiết đỉnh & cạnh bằng `textContent` (không `innerHTML`), hủy instance Cytoscape cũ khi khởi tạo lại.
  - Thêm bộ kiểm thử `tests/graph_ui_test.py` và đăng ký vào `Makefile` (**22/22 bộ test**).
- **Script nạp dữ liệu mẫu chuẩn (`scripts/seed.py`, TV3 — Ngày 6):**
  - Tạo `scripts/seed.py` (idempotent, giao dịch ACID, `random.Random(42)` lặp lại được) nạp 1 kỳ thi (`KTHK1_2026`), 15 môn học (`IT001`–`IT015`), 100 sinh viên (`22110001`–`22110100`), 10 phòng thi (`A101`–`C303`), 300 lượt đăng ký thi và 1 tài khoản sinh viên mẫu (`sv01`).
  - Thêm lệnh `make seed`, bộ kiểm thử `tests/seed_test.py` (kiểm tra idempotency, số lượng và chạy thử end-to-end `build_conflict_graph -> dsatur_coloring -> allocate_graph_schedule_with_overflow`) và đăng ký vào `Makefile` (**21/21 bộ test**).
- **Xử lý vượt sức chứa FFD — Room Splitting & Shift Spilling (TV1 — Ngày 5):**
  - Bổ sung `split_course_into_rooms`, `allocate_shift_rooms_with_overflow`, `allocate_exam_rooms_with_spilling`, `allocate_graph_schedule_with_overflow` (`UC08.3`) trong `backend/algorithms/room_allocator.py`.
  - Gia cố biên: không tách ca vô ích cho môn vượt ngưỡng sức chứa đơn khi `allow_room_splitting=False` hoặc khi chỉ có môn quá tải toàn trường, và chuẩn hóa an toàn khóa `shift_id` lẫn kiểu.
  - Thêm bộ kiểm thử `tests/overflow_allocator_test.py` (9 kịch bản) và đăng ký vào `Makefile`.
- **API CRUD Sinh viên & Phòng thi (TV2 — Ngày 5):**
  - Mở rộng `backend/routers/master_data.py` thêm 10 endpoint CRUD `/api/v1/sinh-vien` (`UC03`) và `/api/v1/phong-thi` (`UC06`), bảo vệ toàn bộ bằng `require_admin`, gom helper dùng chung (`_apply_text_search`, `_create_unique_record`, `_update_record`, `_delete_record`).
  - Mở rộng `tests/master_data_api_test.py` (20 endpoint) và `tests/rbac_test.py` (bao gồm kiểm tra `409` khi xóa SV còn tài khoản liên kết).
- **Hoàn thiện Reverse Proxy Caddy (TV3 — Ngày 5):**
  - Bật nén `encode zstd gzip`, bổ sung header `Permissions-Policy`, tách định tuyến rõ `handle /api/v1/*` (kèm `Cache-Control: no-store`), `handle /docs*`, `handle /redoc*`, `handle /openapi.json` và `handle /` (`Cache-Control: no-cache`) trong `Caddyfile`.
  - Thêm bộ kiểm thử `tests/caddy_config_test.py` (`caddy validate`, giải nén `gzip`, kiểm tra định tuyến & OWASP headers) và đăng ký vào `Makefile`.
- **Modal nạp dữ liệu CSV/Excel (`UC07`, TV5 — Ngày 5):**
  - Nâng cấp modal `#import-data-modal` trong `web/index.html` và `web/js/admin/crud.js`: gợi ý cấu trúc cột chuẩn theo danh mục, tải tệp mẫu `.csv`, bộ phân tích CSV chuẩn RFC 4180, xem trước kết quả kiểm tra kèm cơ chế rollback toàn lô khi có dòng lỗi, và vô hiệu hóa Formula Injection (`=`, `+`, `-`, `@`).
  - Gia cố biên bảo mật: dùng `Object.create(null)` chống prototype pollution qua tiêu đề cột `__proto__`, kiểm tra ngày lịch thực tế (`isValidIsoDate`), chuẩn hóa mã nghiệp vụ in hoa đồng bộ với form CRUD và reset trạng thái tệp khi bấm `Escape`.
  - Thêm bộ kiểm thử `tests/import_ui_test.py` và đăng ký vào `Makefile` (đạt **20/20 bộ test**).
- **Sự kiện mẫu FullCalendar có giờ ca, phòng thi & 4 màu phân biệt (TV4 — Ngày 5):**
  - Cập nhật `renderCustomEventContent` & tăng chiều cao thẻ lên `5.25rem` trong `web/js/admin/calendar.js`, mở rộng kiểm thử 4 bộ màu & DOM trong `tests/calendar_ui_test.py`.
- **Chuẩn hóa kho mã nguồn mở & tự động hóa kiểm thử (TV3):**
  - Thêm `Makefile` chuẩn hóa toàn bộ lệnh vận hành (`make up`, `make down`, `make logs`, `make test`, `make test-host`, `make test-backend`, `make clean`).
  - Nâng cấp `README.md` (logo vector, bảng kiến trúc thành phần, hướng dẫn Quick Start 1 lệnh) và bổ sung `docs/README.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`.
  - Đồng bộ cây thư mục dự án trong `docs/09. Project structure.md`.
  - Thêm bộ kiểm thử `tests/docs_test.py` (tự động kiểm tra tệp bắt buộc, độ phủ chỉ mục `docs/README.md`, 0 liên kết Markdown gãy và đồng bộ 100% `tests/*_test.py` với `Makefile`).
- **Bảo mật & Phân quyền RBAC (TV3 — Ngày 4):**
  - Bổ sung dependency `get_current_user` (trả `401 Unauthorized` kèm header `WWW-Authenticate: Bearer`) và `require_admin` (trả `403 Forbidden`) trong `backend/core/security.py`.
  - Tái cấu trúc `GET /api/v1/auth/me` trong `backend/routers/auth.py` để dùng chung `get_current_user`.
  - Bảo vệ toàn bộ 10 endpoint CRUD `/api/v1/ky-thi` và `/api/v1/mon-hoc` trong `backend/routers/master_data.py`: tài khoản `sinh_vien` chỉ xem được kỳ thi trạng thái `cong_bo`, bị chặn `403` với kỳ thi nháp và mọi thao tác quản trị.
  - Thêm bộ kiểm thử tích hợp `tests/rbac_test.py` và cập nhật `tests/master_data_api_test.py` sử dụng Bearer JWT quản trị.
- **Phân bổ phòng thi First-Fit Decreasing — FFD (TV1 — Ngày 4):**
  - Triển khai 3 hàm phân phòng `allocate_shift_rooms_ffd`, `allocate_exam_rooms_ffd`, `allocate_graph_schedule_rooms_ffd` (`UC08.3`) trong `backend/algorithms/room_allocator.py`, hỗ trợ tái sử dụng phòng qua nhiều ca, phân loại nguyên nhân `unallocated_courses` (hết phòng vs vượt sức chứa) và tích hợp trực tiếp với DSatur / Welsh–Powell.
  - Gia cố biên dữ liệu: chuẩn hóa cờ `dang_su_dung` (`0`/`"false"`), bắt `OverflowError` cho `float("inf")`, khử trùng `ma_mon` trong cùng ca, fallback tra cứu khi có khoảng trắng thừa và sắp xếp an toàn khóa `shift_id`.
  - Thêm bộ kiểm thử `tests/room_allocator_test.py` (11 test case) và đăng ký vào `Makefile`.
- **Giao diện Lịch thi Toàn trường FullCalendar (TV4 — Ngày 4):**
  - Nhúng `FullCalendar v6.1.15` (kèm gói ngôn ngữ tiếng Việt `vi.global.min.js`) trên `web/calendar.html` và triển khai `web/js/admin/calendar.js` (`UC10` UI): chế độ xem Tuần (`timeGridWeek`) / Tháng (`dayGridMonth`), gộp gọn 4 hàng Ca thi cố định không có giờ nghỉ, ẩn cột Chủ nhật, tự động thu nhỏ cột ngày trống & đồng bộ chiều cao thẻ môn thi, thanh tìm kiếm hợp nhất và bộ chọn Năm học / Học kỳ (`HK1`/`HK2`/`HK3`) / Tuần / Tháng.
  - Gia cố & dọn mã: chống race condition đồng bộ layout (`clearTimeout`), hỗ trợ `Date` cross-realm trong `formatSlotLabelByMode`, gỡ bỏ ~245 dòng mã thừa không còn DOM, bảo đảm 100% DOM bằng `textContent` (không `innerHTML`).
  - Thêm bộ kiểm thử `tests/calendar_ui_test.py` (kèm runtime Node.js & kiểm tra Caddy HTTPS) và đăng ký vào `Makefile`.
- **Giao diện Quản lý Đăng ký dự thi (`UC05`, TV5 — Ngày 4):**
  - Bổ sung bảng & modal CRUD Đăng ký thi (`#crud-panel-dang_ky_thi`, `#registration-crud-modal`) trong `web/index.html` và `web/js/admin/crud.js`, hỗ trợ lọc theo Môn học, tìm kiếm theo mã/tên môn/MSSV/lớp, chặn trùng bộ `(ma_ky_thi, ma_mon, mssv)` và xuất CSV an toàn.
  - Gia cố biên UI: giữ option dự phòng khi sửa bản ghi có danh mục cha đã xóa, đồng bộ bảng đăng ký khi sửa/xóa Kỳ thi, reset trạng thái sửa khi bấm `Escape` (`closeAllCrudModals`) và hiển thị trạng thái rỗng khi lọc ra 0 kết quả.
  - Mở rộng bộ kiểm thử `tests/student_room_ui_test.py` (kiểm tra cấu trúc DOM & runtime Node.js cho Sinh viên, Phòng thi và Đăng ký thi).
- **API CRUD Danh mục Kỳ thi & Môn học (TV2 — Ngày 4):**
  - Triển khai 10 endpoint CRUD đầy đủ cho `/api/v1/ky-thi` (`UC02`) và `/api/v1/mon-hoc` (`UC04`) trong `backend/routers/master_data.py`, hỗ trợ tìm kiếm escape SQL `LIKE`, phân trang `skip`/`limit`, và kiểm tra chéo ngày bắt đầu/kết thúc.
  - Thêm bộ kiểm thử tích hợp `tests/master_data_api_test.py`.

### Đã thay đổi (Changed)
- **Tinh gọn giao diện quản trị (`web/index.html`, `web/js/admin/layout.js`, `web/js/admin/crud.js`):**
  - Gỡ bỏ khối tĩnh `Cấu hình Kỳ thi hiện tại` để toàn bộ 5 bảng CRUD hiển thị hết chiều rộng (`full-width`).
  - Gỡ bỏ khối mockup tĩnh `Trạng thái Engine` khỏi thanh điều hướng bên (`#admin-sidebar`).
  - Căn giữa tiêu đề cột `<thead>` và các cột mã, chỉ số, thao tác trên tất cả bảng CRUD.

### Đã sửa & Gia cố (Fixed & Hardened)
- Bổ sung helper `_commit_or_409` trong `backend/routers/master_data.py` để đảm bảo rollback phiên PostgreSQL an toàn khi `DELETE` vi phạm ràng buộc khóa ngoại.
- Giới hạn cận trên `skip <= 100_000` cho tham số phân trang và thay hằng số cũ `HTTP_422_UNPROCESSABLE_ENTITY` bằng mã trạng thái `422`.

---

## [Milestone Ngày 3] — 2026-11-25 (Hoàn thành 5/5 thành viên)

### Đã thêm (Added)
- **Thuật toán đối chứng Welsh–Powell & Benchmark (TV1):**
  - Cài đặt thuật toán tô màu **Welsh–Powell** và bộ đối chứng benchmark (so sánh sắc số và thời gian thực thi với DSatur) trong `backend/algorithms/coloring.py`.
  - Thêm bộ kiểm thử `tests/welsh_powell_test.py` (8 kịch bản gồm $K_5$, $C_5$, $K_{3,3}$, đồ thị 10 môn thực tế và đối chứng benchmark).
- **ORM Models & Pydantic v2 Schemas danh mục (TV2):**
  - Bổ sung ORM Models `MonHoc`, `SinhVien`, `PhongThi` trong `backend/models/models.py` và các Pydantic v2 schemas tương ứng trong `backend/schemas/master_data.py`.
  - Thêm bộ kiểm thử `tests/models_schemas_test.py`.
- **API Xác thực JWT (TV3):**
  - Triển khai `POST /api/v1/auth/login` và `GET /api/v1/auth/me` trong `backend/routers/auth.py` cùng schemas `LoginRequest`, `TokenResponse`, `UserOut` trong `backend/schemas/auth.py`.
  - Thêm bộ kiểm thử `tests/auth_test.py`.
- **Quản lý phiên JWT & Điều hướng theo vai trò (TV4):**
  - Kết nối form đăng nhập với API `/api/v1/auth/login`, lưu JWT vào `localStorage`, điều hướng tự động theo `vai_tro` (`admin` / `sinh_vien`) trong `web/js/core/auth.js` và `web/js/core/login.js`.
  - Mở rộng `tests/login_test.py` với kiểm thử runtime Node.js cho `auth.js` và `login.js`.
- **Giao diện CRUD Sinh viên & Phòng thi (TV5):**
  - Hoàn thiện bảng dữ liệu và modal Thêm/Sửa cho Sinh viên (`UC03`) và Phòng thi (`UC06`, bám sát schema `PhongThiBase`) trong `web/index.html` và `web/js/admin/crud.js`.
  - Thêm bộ kiểm thử `tests/student_room_ui_test.py`.
- **Tái cấu trúc giao diện dùng chung (`refactor/shared-ui`):**
  - Bổ sung logo vector nền trong suốt `web/assets/logo.svg`, wordmark gradient `HTTPS`, nút mở sidebar dạng ô vuông kiểu GitHub (`w-10 h-10`) và thanh danh mục CRUD nền trắng liền mạch có gạch dưới xanh đậm.
  - Chuyển toàn bộ form Thêm/Sửa (`Kỳ thi`, `Môn học`, `Sinh viên`, `Phòng thi`) và Nạp/Xuất CSV–Excel thành cửa sổ nổi (modal).
  - Tách thao tác dòng thành 2 nút riêng biệt `Sửa` và `Xóa`, bổ sung hộp thoại cảnh báo xác nhận xóa (`role="alertdialog"`, `#delete-confirm-modal`).

### Đã sửa & Bảo mật (Security & Fixed)
- Chống lộ tên tài khoản qua thời gian phản hồi (*timing enumeration*) khi đăng nhập và kiểm tra chặt kiểu dữ liệu claim `sub` trong `backend/routers/auth.py`.
- Áp dụng nguyên tắc *fail-closed* trong `web/js/core/auth.js` (từ chối JWT thiếu/sai định dạng và không mặc định điều hướng vào trang quản trị khi gặp `vai_tro` lạ).
- Gỡ bỏ gợi ý độ dài tối thiểu mật khẩu trên form đăng nhập (`web/js/core/login.js`) để tránh thu hẹp không gian dò brute-force.
- Khắc phục lỗi kẹt cảnh báo Caps Lock trên Linux X11 / Chromium bằng `resolveCapsLockState` trong `web/js/core/login.js`.
- Chống **CSV Formula Injection** (prefix an toàn với ký tự `=`, `+`, `-`, `@`) khi xuất tệp CSV từ bảng CRUD.
- Thêm header `Cache-Control: no-cache` cho tài nguyên tĩnh trong `Caddyfile` nhằm tránh trình duyệt giữ bản cache cũ.

---

## [Milestone Ngày 2] — 2026-11-24 (Hoàn thành 5/5 thành viên)

### Đã thêm (Added)
- **Thuật toán tô màu DSatur (TV1):** Cài đặt thuật toán **DSatur** (`UC08.2`) kèm hàm thống kê ca thi trong `backend/algorithms/coloring.py` và bộ kiểm thử `tests/dsatur_test.py`.
- **Kết nối SQLAlchemy & ORM nền tảng (TV2):** Khởi tạo engine/session PostgreSQL trong `backend/core/database.py`, định nghĩa ORM Models `NguoiDung`, `KyThi` và bộ kiểm thử `tests/backend_db_test.py`.
- **Lõi bảo mật mật khẩu & JWT (TV3):** Triển khai băm `bcrypt` và cấp/giải mã JWT `HS256` trong `backend/core/security.py` (ép độ dài `JWT_SECRET >= 32 bytes` theo RFC 7518), kèm bộ kiểm thử `tests/security_test.py`.
- **Xử lý đăng nhập Frontend (TV4):** Xây dựng hàm validate và gửi yêu cầu JSON đăng nhập trong `web/js/core/login.js`.
- **Giao diện quản lý Kỳ thi & Môn học (TV5):** Xây dựng bảng CRUD `Kỳ thi` (`UC02`) và `Môn học` (`UC04`) có cơ chế chống XSS trong `web/index.html` và `web/js/admin/crud.js`.

---

## [Milestone Ngày 1] — Nền tảng Docker-First & Khởi tạo (Hoàn thành 5/5 thành viên)

### Đã thêm (Added)
- **Bộ dựng đồ thị xung đột (TV1):** Xây dựng mô-đun dựng đồ thị vô hướng có trọng số $G=(V,E,W)$ bằng NetworkX (`UC08.1`) trong `backend/algorithms/graph_builder.py` và bộ kiểm thử `tests/graph_builder_test.py`.
- **Thiết kế CSDL PostgreSQL 16 (TV2):** Tạo script `db/init/init.sql` với 8 bảng đạt chuẩn 3NF, 5 chỉ mục và các ràng buộc `CHECK`, kèm bộ kiểm thử `tests/db_schema_test.py`.
- **Hạ tầng Docker Compose & Reverse Proxy HTTPS (TV3):** Thiết lập kiến trúc 3 container (`postgres:16-alpine`, `python:3.12-slim`, `caddy:2-alpine`) trong `docker-compose.yml` và `Caddyfile` (Auto HTTPS + OWASP security headers), kèm bộ kiểm thử `tests/docker_setup_test.py`.
- **Khung giao diện Quản trị & Cổng Sinh viên (TV4):** Khởi tạo 4 trang Admin (`web/index.html`, `web/graph.html`, `web/calendar.html`, `web/stats.html`), Cổng Sinh viên (`web/student.html`), hàm render khung dùng chung `initAdminShell` (`web/js/admin/layout.js`) và bộ kiểm thử `tests/layout_test.py`.
- **Trang Đăng nhập & Đồ thị Cytoscape.js (TV5):** Thiết kế `web/login.html` + `web/css/login.css` với đồ thị SVG tương tác theo con trỏ chuột, tích hợp CDN `Cytoscape.js` trên `web/graph.html` và bộ kiểm thử `tests/login_test.py`.
- **Tài liệu thiết kế hệ thống:** Hoàn thiện bộ 9 tài liệu `docs/01`–`09` và giấy phép mã nguồn mở `Apache-2.0` (`LICENSE`).
