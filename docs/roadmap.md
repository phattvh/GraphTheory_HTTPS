<!-- SPDX-License-Identifier: Apache-2.0 -->
# Lộ trình phát triển (Roadmap)

Tài liệu liệt kê trung thực các tính năng **đã hoàn thành** và các hạng mục **chưa triển khai** dự kiến cho các phiên bản tiếp theo của **GraphTheory_HTTPS**.

---

## Đã hoàn thành (`v1.x`)

- **Lõi xếp lịch đồ thị:** Dựng đồ thị xung đột $G=(V,E,W)$ qua SQL Self-Join, tô màu **DSatur** & **Welsh–Powell**, phân phòng **First-Fit Decreasing** (Room Splitting & Shift Spilling), Schedule Verifier kiểm chứng 0% xung đột, khung giờ 6h30 (bỏ Chủ nhật).
- **Quản trị & Cổng Sinh viên:** CRUD 5 danh mục có phân trang server-side (`X-Total-Count`), Import/Export CSV & Excel (`.xlsx`) chuẩn Times New Roman, In PDF A4, Đồ thị xung đột Cytoscape.js, Lịch FullCalendar, Thống kê Chart.js.
- **Bảo mật & Vòng đời:** JWT + bcrypt, đăng nhập MSSV/Email, Đổi/Reset mật khẩu, khóa kỳ thi `cong_bo` (`409 Conflict`), Hủy công bố, và Nhật ký kiểm toán (`audit_log`).
- **Hiệu năng & Chất lượng OSS:** Tailwind CSS biên dịch sẵn (`tailwind.min.css`), Caddy HTTP caching, Backend TTL cache, REUSE/SPDX, CI/CD & kiểm thử tự động toàn diện.

---

## Kế hoạch phiên bản tiếp theo (Chưa triển khai)

1. **Phân phòng chi tiết theo từng sinh viên (Số báo danh & Danh sách ký tên phòng thi):**
   - Hiện tại hệ thống chia sĩ số từng môn vào các phòng (`lich_thi.so_luong_sv`) và hiển thị danh sách phòng thi của môn cho sinh viên; chưa gán cố định từng cặp `(sinh_vien_id -> phong_thi_id, so_bao_danh)` và xuất biên bản ký tên coi thi theo từng phòng.
2. **Ràng buộc mềm & Ưu tiên sắp xếp:**
   - Hạn chế tối đa việc sinh viên thi 2 ca liên tiếp trong cùng một ngày hoặc ưu tiên xếp các môn đông thí sinh vào đầu đợt thi.
3. **Ràng buộc loại phòng & cơ sở (Multi-Campus / Lab Rooms):**
   - Phân biệt phòng lý thuyết và phòng máy tính (phục vụ các môn thực hành) cũng như khoảng cách giữa các cơ sở.
4. **Sao lưu & khôi phục CSDL tự động (`make backup` / `make restore`):**
   - Tích hợp script `pg_dump` / `pg_restore` có kiểm tra checksum cho môi trường vận hành dài hạn.
5. **Tách mô-đun kiến trúc các tệp lớn:**
   - Tách `web/js/admin/crud.js` theo từng thực thể và tách `backend/services/scheduler_service.py` thành các mô-đun con (`graph_query.py`, `schedule_persistence.py`, `stats_service.py`) để tăng khả năng bảo trì.
