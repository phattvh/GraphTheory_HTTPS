<!-- SPDX-License-Identifier: Apache-2.0 -->

# Lộ trình phát triển

Danh sách các tính năng hiện có trên nhánh `v1.x` và các hạng mục dự kiến triển khai ở các phiên bản sau của GraphTheory_HTTPS.

---

## Đã hoàn thành (`v1.x`)

- **Xếp lịch bằng đồ thị:** Dựng đồ thị xung đột $G=(V,E,W)$ bằng SQL Self-Join, tô màu bằng DSatur và Welsh–Powell, chia phòng theo First-Fit Decreasing (hỗ trợ tách phòng và mở ca phụ khi tràn), kiểm tra lại không trùng lịch sinh viên, ánh xạ khung giờ bắt đầu từ 6h30 (bỏ Chủ nhật).
- **Quản trị và cổng sinh viên:** CRUD 5 danh mục có phân trang phía server (`X-Total-Count`), nhập/xuất CSV và Excel (`.xlsx`) font Times New Roman, in PDF khổ A4, xem đồ thị Cytoscape.js, lịch FullCalendar và biểu đồ thống kê Chart.js.
- **Bảo mật và vòng đời kỳ thi:** Xác thực JWT + bcrypt, đăng nhập bằng MSSV hoặc email, đổi và cấp lại mật khẩu, khóa sửa khi kỳ thi đã công bố (`409 Conflict`), hủy công bố và ghi nhật ký thao tác (`audit_log`).
- **Hiệu năng và bảo trì:** Tailwind CSS biên dịch sẵn (`tailwind.min.css`), cache tài nguyên tĩnh trên Caddy, TTL cache ở backend, tách mô-đun cho `web/js/admin/crud/*.js` và `backend/services/`, chuẩn hóa giấy phép REUSE/SPDX cùng CI/CD tự động.

---

## Dự kiến cho các phiên bản sau (chưa triển khai)

1. **Phân phòng chi tiết theo từng sinh viên (số báo danh và danh sách ký tên):**
   - Hiện tại hệ thống phân bổ sĩ số từng môn vào các phòng (`lich_thi.so_luong_sv`) và hiển thị danh sách phòng thi của môn cho sinh viên; chưa gán cố định từng sinh viên vào một phòng kèm số báo danh và mẫu biên bản ký tên coi thi.
2. **Ràng buộc mềm và ưu tiên xếp ca:**
   - Hạn chế sinh viên phải thi 2 ca liên tiếp trong cùng một ngày, hoặc ưu tiên xếp các môn đông sinh viên vào đầu đợt thi.
3. **Phân loại phòng thi và cơ sở:**
   - Phân biệt phòng lý thuyết với phòng máy tính cho các môn thực hành, đồng thời tính đến khoảng cách di chuyển giữa các cơ sở.
4. **Sao lưu và khôi phục CSDL tự động (`make backup` / `make restore`):**
   - Bổ sung script `pg_dump` / `pg_restore` kèm kiểm tra checksum cho môi trường vận hành dài hạn.
