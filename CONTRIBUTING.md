<!-- SPDX-License-Identifier: Apache-2.0 -->

# Đóng góp cho GraphTheory_HTTPS

Mọi đóng góp về tính năng, sửa lỗi, thuật toán, kiểm thử và tài liệu cho **GraphTheory_HTTPS** đều được tiếp nhận qua **Issue** và **Pull Request** trên GitHub. Tài liệu này quy định quy trình chuẩn để mỗi thay đổi luôn dễ kiểm chứng, tái lập và không làm lệch tài liệu so với mã nguồn.

---

## 1. Báo lỗi, đề xuất & Bảo mật

- **Báo lỗi (Bug report):** Mở [GitHub Issue](https://github.com/phattvh/GraphTheory_HTTPS/issues) kèm phiên bản OS/Docker, các bước tái hiện, kết quả mong đợi, kết quả thực tế và log liên quan. **Lưu ý:** xóa sạch mật khẩu, `JWT_SECRET`, token hoặc thông tin nhạy cảm trước khi dán log.
- **Đề xuất tính năng:** Mở Issue nêu rõ vấn đề cần giải quyết, hướng đề xuất và phạm vi ảnh hưởng.
- **Lỗ hổng bảo mật:** **Không** mở Issue công khai. Báo cáo riêng tư theo quy trình tại [SECURITY.md](SECURITY.md).

---

## 2. Thiết lập môi trường phát triển (Docker-First)

Dự án đóng gói hoàn toàn trên 3 Docker image có gắn phiên bản cố định (`postgres:16-alpine`, `python:3.12-slim`, `caddy:2-alpine`). Không cài trực tiếp PostgreSQL hay gói Python của backend lên máy host.

**Yêu cầu tối thiểu:**

- `Docker` & `Docker Compose` v2
- `Git`, `make`, `python3` (chạy bộ kiểm thử host)
- `node` (chạy kiểm thử runtime cho `web/js/`)

**Khởi chạy cục bộ:**

```bash
git clone https://github.com/phattvh/GraphTheory_HTTPS.git
cd GraphTheory_HTTPS
cp .env.example .env
make up
make seed
```

**Xác nhận hệ thống sẵn sàng:**

- Giao diện web: `https://localhost` (chấp nhận chứng chỉ tự ký cục bộ của Caddy)
- API Health: `curl -k https://localhost/api/v1/health`
- Xem log realtime: `make logs`
- Xem toàn bộ lệnh hỗ trợ: `make help`

---

## 3. Quy trình nhánh Git & Pull Request

Mọi thay đổi phải thực hiện trên nhánh riêng tách từ bản mới nhất của `main` và chỉ gộp vào `main` qua Pull Request sau khi vượt qua toàn bộ bộ kiểm thử tự động:

| Tiền tố nhánh    | Mục đích                             | Ví dụ                                 |
| :--------------- | :----------------------------------- | :------------------------------------ |
| `feat/<ten>`     | Thêm tính năng mới                   | `feat/(10)-exam-graph-api`            |
| `fix/<ten>`      | Sửa lỗi hoặc gia cố bảo mật          | `fix/calendar-retry-exam-id`          |
| `test/<ten>`     | Bổ sung hoặc mở rộng kiểm thử tự động | `test/exam-graph-api`                 |
| `refactor/<ten>` | Tái cấu trúc mã không đổi hành vi    | `refactor/remove-hardcoded-mocks`     |
| `docs/<ten>`     | Cập nhật tài liệu / hướng dẫn        | `docs/implementation-plan-14-days`    |

```bash
# 1. Đồng bộ nhánh gốc mới nhất trước khi tách nhánh
git checkout main
git pull --ff-only origin main

# 2. Tạo nhánh làm việc riêng
git checkout -b feat/<ten-chuc-nang>

# 3. Code + viết test + chạy `make test` PASS 100% + chạy `make clean`
# 4. Đẩy nhánh và mở Pull Request nhắm vào `main`
git push -u origin feat/<ten-chuc-nang>
```

Sau khi Pull Request được merge, xóa nhánh đã dùng ở cả máy cục bộ và remote để giữ kho mã sạch gọn.

---

## 4. Cổng kiểm thử bắt buộc (`make test`)

Tiêu chuẩn chất lượng được kiểm chứng bằng tự động hóa, không bằng giả định. Trước khi commit và trước khi mở Pull Request, chạy:

```bash
make test
```

Lệnh `make test` chạy toàn bộ **53 bộ kiểm thử** chia thành 2 nhóm trong [Makefile](Makefile) (có thể chạy `make lint` hoặc `make check` để kiểm tra thêm cú pháp, `DEPENDENCIES.md` và toàn vẹn tài liệu):

- **`make test-host` (26 bộ):** Kiểm thử Docker/Caddy HTTPS & security headers, API xác thực, CRUD/Bulk-Delete & vòng đời kỳ thi, giao diện & runtime JS (`layout`, `login`, `api_client`, `student_room_ui`, `bulk_delete_ui`, `import_ui`, `graph_ui`, `graph_api_ui`, `graph_node_modal_ui`, `graph_layout_legend_ui`, `publish_exam_ui`, `schedule_ui`, `calendar_ui`, `student_portal`, `print_schedule_ui`, `account_lifecycle_ui`, `lifecycle_audit_pagination`, `stats_ui`, `performance_optimization`, `saigonos_craft`, E2E) và kiểm thử tính toàn vẹn tài liệu (`tests/docs_test.py`).
- **`make test-backend` (27 bộ):** Chạy trong container `fastapi` để kiểm thử lược đồ 9 bảng PostgreSQL (gồm `audit_log`), CASCADE QA (`ky_thi_cascade_qa`), ORM/schemas, `import_service`/`import_api` (Import ACID & Export backup), `seed.py`, thuật toán đồ thị & phân phòng (`graph_builder`, `dsatur`, `welsh_powell`, `room_allocator`, `overflow_allocator`, `verifier`, `graph_sql`, `graph_analytics`, `scheduler_pipeline`, `shift_time_mapping`, `schedule_persistence`, `schedule_compare_api`, `scheduling_edge_cases`), API lịch thi/UC11/UC12 CSV/XLSX/đồ thị/thống kê (`schedule_api`, `student_schedule_api`, `export_schedule_csv`, `exam_graph_api`, `exam_stats_api`), RBAC và bảo mật mật khẩu/JWT (`-W error`).

**Yêu cầu khi thêm hoặc sửa mã:**

- Mỗi tính năng hoặc bản sửa lỗi mới phải có kiểm thử tự động tại `tests/<ten_chuc_nang>_test.py` và được đăng ký vào [Makefile](Makefile).
- Kết hợp kiểm thử thủ công đối với luồng giao diện / API thực tế qua `https://localhost`.
- Các ID tham số hóa trong test (nếu dùng `pytest.mark.parametrize`) dùng ASCII chữ thường nối bằng dấu gạch ngang (VD: `missing-token`, `invalid-id`), không dùng dấu tiếng Việt.
- Trước khi commit, chạy `make clean` và xác nhận `git status` không chứa `.env`, `__pycache__/`, `.pytest_cache/`, log hoặc tệp tạm.

---

## 5. Quy ước Commit, Changelog & Đồng bộ tài liệu

### Conventional Commits (1 dòng)

Mỗi commit là một thay đổi nhỏ, tách bạch (atomic) và dùng tiêu đề 1 dòng theo chuẩn [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/):

| Tiền tố     | Mục đích                               | Ví dụ                                                              |
| :---------- | :------------------------------------- | :----------------------------------------------------------------- |
| `feat:`     | Thêm tính năng mới                     | `feat(graph-api): add GET /api/v1/exams/{exam_id}/graph endpoint`  |
| `fix:`      | Sửa lỗi hoặc gia cố bảo mật            | `fix(calendar): preserve selected exam ID before fetch for retry`  |
| `test:`     | Thêm / cập nhật kiểm thử tự động       | `test(graph-api): add exam_graph_api_test.py for Cytoscape JSON`   |
| `refactor:` | Tái cấu trúc mã không đổi hành vi      | `refactor(ui): remove hardcoded fallback data from admin views`    |
| `style:`    | Chỉnh sửa bố cục / định dạng           | `style(calendar): format shift and date column headers cleanly`    |
| `docs:`     | Cập nhật tài liệu                      | `docs(plan): update implementation plan to 14-day coding schedule` |
| `chore:`    | Cập nhật cấu hình, `Makefile`, tooling | `chore: pin Docker base images and update Makefile targets`        |

### Changelog & Không lệch tài liệu (Zero-Drift)

- Ghi nhận các thay đổi có tác động đến người dùng (hành vi mới, mặc định, mã lỗi, breaking change) vào mục `## [Chưa phát hành]` trong [CHANGELOG.md](CHANGELOG.md) theo nhóm `Thêm` / `Thay đổi` / `Sửa`; bỏ qua refactor nội bộ thuần túy.
- Khi thêm tệp, endpoint, trang web hoặc bộ kiểm thử mới, cập nhật đồng bộ:
  1. [docs/README.md](docs/README.md) (chỉ mục tài liệu)
  2. [docs/08. Implementation plan.md](docs/08.%20Implementation%20plan.md) (tiến độ thực hiện)
  3. [docs/09. Project structure.md](docs/09.%20Project%20structure.md) (cây thư mục chuẩn)
  4. [Makefile](Makefile) (đăng ký `tests/*_test.py`)
- Xác nhận không có liên kết hỏng hoặc tệp test bị bỏ sót bằng lệnh:

```bash
python3 tests/docs_test.py
```

### Nguyên tắc tổ chức mã nguồn

- Tuân thủ kiến trúc phân lớp tại [docs/09. Project structure.md](docs/09.%20Project%20structure.md) (mỗi nhóm API một router trong `backend/routers/`, mỗi trang Admin một file JS trong `web/js/admin/`).
- Giữ nguyên comment/docstring không liên quan ngoài phạm vi thay đổi.

---

## 6. Giấy phép đóng góp

Bằng việc gửi Pull Request vào **GraphTheory_HTTPS**, bạn đồng ý rằng phần mã nguồn và tài liệu đóng góp được phát hành theo giấy phép **[Apache-2.0](LICENSE)** của dự án.
