"""
Kiểm tra giao diện quản lý Sinh viên (UC03) và Phòng thi (UC06) trong web/index.html
và logic CRUD trong web/js/admin/crud.js.
"""

from pathlib import Path
import re
import shutil
import subprocess

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
INDEX_HTML = WEB_DIR / "index.html"
CRUD_JS = WEB_DIR / "js" / "admin" / "crud.js"


def test_tv5_files_exist():
    """Kiểm tra các file TV5 bắt buộc tồn tại trên đĩa."""
    required = [
        CRUD_JS,
        INDEX_HTML,
        WEB_DIR / "js" / "admin" / "layout.js",
        WEB_DIR / "js" / "core" / "auth.js",
    ]
    for path in required:
        assert path.exists(), f"Thiếu file bắt buộc: {path}"


def test_student_management_ui_elements():
    """Kiểm tra đầy đủ phần tử HTML cho màn hình Quản lý Sinh viên (UC03)."""
    html = INDEX_HTML.read_text(encoding="utf-8")

    for marker in [
        'id="crud-panel-sinh_vien"',
        'id="student-count-label"',
        'id="student-search-input"',
        'oninput="renderStudentTable()"',
        'id="btn-open-student-modal"',
        'onclick="openStudentModal()"',
        'id="student-table-body"',
        'id="student-crud-modal"',
        'id="student-crud-form"',
        'id="sv-form-mssv"',
        'id="sv-form-hoten"',
        'id="sv-form-email"',
        'id="sv-form-lop"',
        'id="student-form-error"',
        "handleCrudModalBackdropClick(event, 'student-crud-modal')",
        'src="/js/admin/crud.js"',
    ]:
        assert marker in html, f"Thiếu phần tử UI Sinh viên: {marker}"


def test_room_management_ui_elements():
    """Kiểm tra đầy đủ phần tử HTML cho màn hình Quản lý Phòng thi (UC06)."""
    html = INDEX_HTML.read_text(encoding="utf-8")

    for marker in [
        'id="crud-panel-phong_thi"',
        'id="room-count-label"',
        'id="room-search-input"',
        'oninput="renderRoomTable()"',
        "openImportModal('phong_thi')",
        'id="btn-open-room-modal"',
        'onclick="openRoomModal()"',
        'id="room-table-body"',
        'id="room-crud-modal"',
        'id="room-crud-form"',
        'id="room-form-ma"',
        'id="room-form-ten"',
        'id="room-form-capacity"',
        'id="room-form-building"',
        'id="room-form-active"',
        'id="room-form-error"',
        "handleCrudModalBackdropClick(event, 'room-crud-modal')",
    ]:
        assert marker in html, f"Thiếu phần tử UI Phòng thi: {marker}"


def test_registration_management_ui_elements():
    """Kiểm tra đầy đủ phần tử HTML cho màn hình Quản lý Đăng ký thi (UC05)."""
    html = INDEX_HTML.read_text(encoding="utf-8")

    for marker in [
        'id="crud-panel-dang_ky_thi"',
        'id="registration-count-label"',
        'id="registration-course-filter"',
        'onchange="renderRegistrationTable()"',
        'id="registration-search-input"',
        'oninput="renderRegistrationTable()"',
        "openImportModal('dang_ky_thi')",
        'id="btn-open-registration-modal"',
        'onclick="openRegistrationModal()"',
        'id="registration-table-body"',
        'id="registration-crud-modal"',
        'id="registration-crud-form"',
        'id="reg-form-ky-thi"',
        'id="reg-form-ma-mon"',
        'id="reg-form-mssv"',
        'id="registration-form-error"',
        "handleCrudModalBackdropClick(event, 'registration-crud-modal')",
    ]:
        assert marker in html, f"Thiếu phần tử UI Đăng ký thi (UC05): {marker}"
    assert 'id="registration-course-summary"' not in html, "Đã xóa thanh pill tóm tắt môn học thừa"


def test_crud_js_logic_structure():
    """Kiểm tra cấu trúc logic CRUD Sinh viên & Phòng thi và an toàn XSS trong crud.js."""
    from crud_bundle_helper import read_crud_bundle
    js = read_crud_bundle(ROOT_DIR)

    assert "innerHTML" not in js, "web/js/admin/crud.js không được dùng innerHTML để tránh XSS"

    for token in [
        "CRUD_API_ENDPOINTS",
        "async function loadCrudEntity",
        "async function loadAllCrudEntities",
        "apiFetch(",
        "function switchCrudEntity",
        "studentRecords",
        "roomRecords",
        "ma_phong",
        "ten_phong",
        "suc_chua",
        "toa_nha",
        "dang_su_dung",
        "function renderStudentTable",
        "function openStudentModal",
        "function closeStudentModal",
        "function saveStudentForm",
        "function startEditStudent",
        "function deleteStudent",
        "function renderRoomTable",
        "function openRoomModal",
        "function closeRoomModal",
        "function saveRoomForm",
        "function startEditRoom",
        "function deleteRoom",
        "registrationRecords",
        "function renderRegistrationTable",
        "function openRegistrationModal",
        "function closeRegistrationModal",
        "function saveRegistrationForm",
        "function startEditRegistration",
        "function deleteRegistration",
        "function openCrudModal",
        "function closeCrudModal",
        "function openDeleteAlert",
        "function confirmPendingDelete",
    ]:
        assert token in js, f"Thiếu thành phần bắt buộc trong crud.js: {token}"

    # Ngày 8 TV5: đã gỡ mảng dữ liệu mock cứng khỏi crud.js
    for empty_init in [
        "let studentRecords = [];",
        "let examRecords = [];",
        "let courseRecords = [];",
        "let roomRecords = [];",
        "let registrationRecords = [];",
    ]:
        assert empty_init in js, f"Ngày 8 yêu cầu gỡ mảng mock cứng, phải khởi tạo rỗng: {empty_init}"


def test_no_removed_ui_artifacts():
    """Kiểm tra các nhãn nội bộ / phần tử đã xóa không còn hiển thị trong UI."""
    html = INDEX_HTML.read_text(encoding="utf-8")
    no_comments = re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL)

    for banned in ["UC03", "UC05", "UC06", "UC08", "UC09"]:
        assert banned not in no_comments, (
            f"Nhãn {banned} vẫn còn hiện trong UI (ngoài comment)"
        )

    assert "χ(G) = 4" not in html and "χ(G)=4" not in html
    assert "Trạng thái Engine" not in html


def test_html_schema_bounds_and_registration_sync_contracts():
    """Kiểm tra đồng bộ min/max giữa web/index.html với crud.js/backend và logic đồng bộ đăng ký thi."""
    html = INDEX_HTML.read_text(encoding="utf-8")
    from crud_bundle_helper import read_crud_bundle
    crud_js = read_crud_bundle(ROOT_DIR)

    # 1. HTML input bounds phải khớp backend/schemas/master_data.py & crud.js
    dur_m = re.search(r'id="course-form-duration"[^>]*min="(\d+)"[^>]*max="(\d+)"', html)
    cred_m = re.search(r'id="course-form-credits"[^>]*min="(\d+)"[^>]*max="(\d+)"', html)
    shift_m = re.search(r'id="exam-form-shifts"[^>]*min="(\d+)"[^>]*max="(\d+)"', html)
    assert dur_m and dur_m.group(1) == "1" and dur_m.group(2) == "600", (
        f"#course-form-duration phải có min='1' max='600', thấy: {dur_m.groups() if dur_m else None}"
    )
    assert cred_m and cred_m.group(1) == "1" and cred_m.group(2) == "20", (
        f"#course-form-credits phải có min='1' max='20', thấy: {cred_m.groups() if cred_m else None}"
    )
    assert shift_m and shift_m.group(1) == "1" and shift_m.group(2) == "20", (
        f"#exam-form-shifts phải có min='1' max='20', thấy: {shift_m.groups() if shift_m else None}"
    )

    # 2. saveRegistrationForm dùng findRecordByCode (không ép .toUpperCase() gây gãy mã chữ thường)
    assert "function findRecordByCode" in crud_js
    assert "findRecordByCode(examRecords" in crud_js
    assert "findRecordByCode(courseRecords" in crud_js
    assert "findRecordByCode(studentRecords" in crud_js

    # 3. deleteStudent & deleteCourse dọn registrationRecords (đồng bộ ON DELETE CASCADE)
    del_stu_block = re.search(r"function deleteStudent\(mssv\)\s*\{.*?\n\}", crud_js, flags=re.DOTALL)
    del_crs_block = re.search(r"function deleteCourse\(maMon\)\s*\{.*?\n\}", crud_js, flags=re.DOTALL)
    assert del_stu_block and "registrationRecords = registrationRecords.filter" in del_stu_block.group(0), (
        "deleteStudent phải dọn registrationRecords liên quan khi xóa sinh viên"
    )
    assert del_crs_block and "registrationRecords = registrationRecords.filter" in del_crs_block.group(0), (
        "deleteCourse phải dọn registrationRecords liên quan khi xóa môn học"
    )

    # 4. enrichRegistrationRecord ưu tiên dữ liệu sống từ courseRecords/studentRecords/examRecords
    enrich_block = re.search(r"function enrichRegistrationRecord\(reg\)\s*\{.*?\n\}", crud_js, flags=re.DOTALL)
    assert enrich_block
    eb = enrich_block.group(0)
    assert "(course && course.ten_mon) || reg.ten_mon" in eb
    assert "(student && student.ho_ten) || reg.ho_ten" in eb
    assert "(student ? student.lop_sinh_hoat : reg.lop_sinh_hoat)" in eb


def test_crud_js_node_student_and_room_runtime():
    """
    Chạy Node.js kiểm chứng luồng runtime CRUD cho cả Sinh viên (UC03) & Phòng thi (UC06):
    - Render & tìm kiếm
    - Thêm mới / Chỉnh sửa qua modal nổi & validate sức chứa phòng thi
    - Xóa phải bật alert xác nhận, huỷ không xóa, xác nhận mới xóa
    """
    if not shutil.which("node"):
        return

    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const makeClassList = (initial = []) => {
  const set = new Set(initial);
  return {
    add: (...cls) => cls.forEach((c) => set.add(c)),
    remove: (...cls) => cls.forEach((c) => set.delete(c)),
    toggle: (c, force) =>
      force === undefined
        ? set.has(c) ? set.delete(c) : set.add(c)
        : force ? set.add(c) : set.delete(c),
    contains: (c) => set.has(c),
  };
};

const makeEl = (tag = "div", initialClasses = []) => {
  const el = {
    tagName: tag.toUpperCase(),
    className: "",
    classList: makeClassList(initialClasses),
    textContent: "",
    value: "",
    type: "",
    readOnly: false,
    disabled: false,
    children: [],
    focus: () => {},
    reset: () => {},
    setAttribute: () => {},
    removeAttribute: () => {},
    replaceChildren: (...nodes) => { el.children = nodes; },
    appendChild: (node) => { el.children.push(node); return node; },
    append: (...nodes) => { el.children.push(...nodes); },
  };
  return el;
};

const elements = {
  "crud-feedback-banner":  makeEl("div", ["hidden"]),
  "crud-feedback-text":    makeEl("span"),
  "delete-confirm-modal":  makeEl("div", ["hidden"]),
  "delete-alert-title":    makeEl("h3"),
  "delete-alert-message":  makeEl("p"),
  "delete-alert-error":    makeEl("p", ["hidden"]),
  "btn-cancel-delete":     makeEl("button"),
  "btn-confirm-delete":    makeEl("button"),
  "course-crud-modal":     makeEl("div", ["hidden"]),
  "course-crud-form":      makeEl("form"),
  "course-modal-title":    makeEl("h3"),
  "course-modal-submit":   makeEl("button"),
  "course-table-body":     makeEl("tbody"),
  "course-count-label":    makeEl("h2"),
  "course-search-input":   makeEl("input"),
  "course-form-ma":        makeEl("input"),
  "course-form-ten":       makeEl("input"),
  "course-form-duration":  makeEl("input"),
  "course-form-credits":   makeEl("input"),
  "course-form-error":     makeEl("p"),
  "student-crud-modal":    makeEl("div", ["hidden"]),
  "student-crud-form":     makeEl("form"),
  "student-modal-title":   makeEl("h3"),
  "student-modal-submit":  makeEl("button"),
  "student-table-body":    makeEl("tbody"),
  "student-count-label":   makeEl("h2"),
  "student-search-input":  makeEl("input"),
  "sv-form-mssv":          makeEl("input"),
  "sv-form-hoten":         makeEl("input"),
  "sv-form-email":         makeEl("input"),
  "sv-form-lop":           makeEl("input"),
  "student-form-error":    makeEl("p"),
  "room-crud-modal":       makeEl("div", ["hidden"]),
  "room-crud-form":        makeEl("form"),
  "room-modal-title":      makeEl("h3"),
  "room-modal-submit":     makeEl("button"),
  "room-table-body":       makeEl("tbody"),
  "room-count-label":      makeEl("h2"),
  "room-search-input":     makeEl("input"),
  "room-form-ma":          makeEl("input"),
  "room-form-ten":         makeEl("input"),
  "room-form-capacity":    makeEl("input"),
  "room-form-building":    makeEl("input"),
  "room-form-active":      makeEl("select"),
  "room-form-error":       makeEl("p"),
  "exam-crud-modal":       makeEl("div", ["hidden"]),
  "exam-crud-form":        makeEl("form"),
  "exam-modal-title":      makeEl("h3"),
  "exam-modal-submit":     makeEl("button"),
  "exam-table-body":       makeEl("tbody"),
  "exam-count-label":      makeEl("h2"),
  "exam-search-input":     makeEl("input"),
  "exam-form-ma":          makeEl("input"),
  "exam-form-ten":         makeEl("input"),
  "exam-form-start":       makeEl("input"),
  "exam-form-end":         makeEl("input"),
  "exam-form-shifts":      makeEl("input"),
  "exam-form-status":      makeEl("select"),
  "exam-form-error":       makeEl("p"),
  "import-data-modal":     makeEl("div", ["hidden"]),
  "registration-crud-modal": makeEl("div", ["hidden"]),
  "registration-crud-form":  makeEl("form"),
  "registration-modal-title": makeEl("h3"),
  "registration-modal-submit": makeEl("button"),
  "registration-table-body": makeEl("tbody"),
  "registration-count-label": makeEl("h2"),
  "registration-course-filter": makeEl("select"),
  "registration-search-input": makeEl("input"),
  "reg-form-ky-thi":       makeEl("select"),
  "reg-form-ma-mon":       makeEl("select"),
  "reg-form-mssv":         makeEl("select"),
  "registration-form-error": makeEl("p"),
};

// Mock DB phía server để kiểm chứng toàn bộ thao tác GET/POST/PUT/DELETE qua apiFetch()
const mockDb = {
  exams: [
    { id: 1, ma_ky_thi: "KTHK1_2026", ten_ky_thi: "Thi Cuối Kỳ HK1 (2026 - 2027)", ngay_bat_dau: "2026-12-15", ngay_ket_thuc: "2026-12-22", so_ca_moi_ngay: 4, trang_thai: "cong_bo" },
  ],
  courses: [
    { id: 10, ma_mon: "COMP1701", ten_mon: "Lý thuyết đồ thị và ứng dụng", thoi_luong_phut: 90, so_tin_chi: 3 },
    { id: 11, ma_mon: "COMP1015", ten_mon: "Nhập môn mạng máy tính", thoi_luong_phut: 90, so_tin_chi: 3 },
    { id: 12, ma_mon: "COMP1332", ten_mon: "Hệ điều hành", thoi_luong_phut: 90, so_tin_chi: 3 },
    { id: 13, ma_mon: "COMP1017", ten_mon: "Lập trình hướng đối tượng", thoi_luong_phut: 90, so_tin_chi: 3 },
  ],
  students: [
    { id: 100, mssv: "51.01.104.114", ho_ten: "Bùi Thiên Phúc", email: "5101104114@student.hcmue.edu.vn", lop_sinh_hoat: "51.CNTT.A" },
    { id: 101, mssv: "51.01.104.001", ho_ten: "Nguyễn Văn An", email: null, lop_sinh_hoat: null },
  ],
  rooms: [
    { id: 200, ma_phong: "A101", ten_phong: "Phòng thi A101", suc_chua: 60, toa_nha: "Nhà A", dang_su_dung: true },
    { id: 201, ma_phong: "B201", ten_phong: "Phòng thi B201", suc_chua: 45, toa_nha: "Nhà B", dang_su_dung: true },
    { id: 202, ma_phong: "C302", ten_phong: "Phòng máy C302", suc_chua: 40, toa_nha: "Nhà C", dang_su_dung: false },
  ],
  registrations: [
    { id: 301, ky_thi_id: 1, sinh_vien_id: 100, mon_hoc_id: 10, ma_ky_thi: "KTHK1_2026", ma_mon: "COMP1701", ten_mon: "Lý thuyết đồ thị và ứng dụng", mssv: "51.01.104.114", ho_ten: "Bùi Thiên Phúc", lop_sinh_hoat: "51.CNTT.A" },
    { id: 302, ky_thi_id: 1, sinh_vien_id: 101, mon_hoc_id: 10, ma_ky_thi: "KTHK1_2026", ma_mon: "COMP1701", ten_mon: "Lý thuyết đồ thị và ứng dụng", mssv: "51.01.104.001", ho_ten: "Nguyễn Văn An", lop_sinh_hoat: null },
    { id: 303, ky_thi_id: 1, sinh_vien_id: 100, mon_hoc_id: 11, ma_ky_thi: "KTHK1_2026", ma_mon: "COMP1015", ten_mon: "An toàn & Bảo mật", mssv: "51.01.104.114", ho_ten: "Bùi Thiên Phúc", lop_sinh_hoat: "51.CNTT.A" },
  ],
};
let seqId = 1000;
let blockNextDeleteWith409 = false;
let failNextPostWith409 = null;
let failNextGetEntity = null;
const apiLog = [];

const sandbox = {
  document: {
    body: { classList: makeClassList() },
    getElementById: (id) => elements[id] || null,
    querySelectorAll: () => [],
    addEventListener: () => {},
    createElement: (tag) => makeEl(tag),
    createTextNode: (text) => ({ nodeType: 3, textContent: String(text) }),
  },
  window: { location: { search: "" } },
  URLSearchParams,
  apiFetch: async (endpoint, opts = {}) => {
    const method = (opts.method || "GET").toUpperCase();
    const body = opts.body;
    apiLog.push({ method, endpoint, body });

    if (method === "GET") {
      if (failNextGetEntity && endpoint.startsWith(failNextGetEntity)) {
        failNextGetEntity = null;
        const err = new Error("Lỗi kết nối máy chủ tạm thời.");
        err.status = 503;
        throw err;
      }
      if (endpoint.startsWith("/ky-thi")) return [...mockDb.exams];
      if (endpoint.startsWith("/mon-hoc")) return [...mockDb.courses];
      if (endpoint.startsWith("/sinh-vien")) return [...mockDb.students];
      if (endpoint.startsWith("/phong-thi")) return [...mockDb.rooms];
      if (endpoint.startsWith("/dang-ky-thi")) return [...mockDb.registrations];
    }

    if (method === "POST") {
      if (failNextPostWith409 && endpoint === failNextPostWith409) {
        failNextPostWith409 = null;
        const err = new Error("Bản ghi đã tồn tại (409 Conflict).");
        err.status = 409;
        throw err;
      }
      if (endpoint === "/mon-hoc") {
        const created = { id: ++seqId, ...body };
        mockDb.courses.unshift(created);
        return created;
      }
      if (endpoint === "/sinh-vien") {
        const created = { id: ++seqId, ...body };
        mockDb.students.unshift(created);
        return created;
      }
      if (endpoint === "/phong-thi") {
        const created = { id: ++seqId, ...body };
        mockDb.rooms.unshift(created);
        return created;
      }
      if (endpoint === "/ky-thi") {
        const created = { id: ++seqId, ...body };
        mockDb.exams.unshift(created);
        return created;
      }
      if (endpoint === "/dang-ky-thi") {
        const ex = mockDb.exams.find((x) => x.id === body.ky_thi_id);
        const co = mockDb.courses.find((x) => x.id === body.mon_hoc_id);
        const st = mockDb.students.find((x) => x.id === body.sinh_vien_id);
        const created = {
          id: ++seqId,
          ...body,
          ma_ky_thi: ex.ma_ky_thi,
          ma_mon: co.ma_mon,
          ten_mon: co.ten_mon,
          mssv: st.mssv,
          ho_ten: st.ho_ten,
          lop_sinh_hoat: st.lop_sinh_hoat,
        };
        mockDb.registrations.unshift(created);
        return created;
      }
    }

    if (method === "PUT") {
      const id = Number(endpoint.split("/").pop());
      if (endpoint.startsWith("/mon-hoc/")) {
        assert.strictEqual("ma_mon" in body, false, "PUT /mon-hoc không được gửi ma_mon (extra=forbid)");
        const item = mockDb.courses.find((x) => x.id === id);
        Object.assign(item, body);
        return { ...item };
      }
      if (endpoint.startsWith("/sinh-vien/")) {
        assert.strictEqual("mssv" in body, false, "PUT /sinh-vien không được gửi mssv (extra=forbid)");
        const item = mockDb.students.find((x) => x.id === id);
        Object.assign(item, body);
        return { ...item };
      }
      if (endpoint.startsWith("/phong-thi/")) {
        assert.strictEqual("ma_phong" in body, false, "PUT /phong-thi không được gửi ma_phong (extra=forbid)");
        const item = mockDb.rooms.find((x) => x.id === id);
        Object.assign(item, body);
        return { ...item };
      }
      if (endpoint.startsWith("/ky-thi/")) {
        assert.strictEqual("ma_ky_thi" in body, false, "PUT /ky-thi không được gửi ma_ky_thi (extra=forbid)");
        const item = mockDb.exams.find((x) => x.id === id);
        Object.assign(item, body);
        return { ...item };
      }
    }

    if (method === "DELETE") {
      if (blockNextDeleteWith409) {
        blockNextDeleteWith409 = false;
        const err = new Error("Không thể xóa phòng thi đang được sử dụng trong lịch thi.");
        err.status = 409;
        throw err;
      }
      const id = Number(endpoint.split("/").pop());
      if (endpoint.startsWith("/mon-hoc/")) mockDb.courses = mockDb.courses.filter((x) => x.id !== id);
      if (endpoint.startsWith("/sinh-vien/")) mockDb.students = mockDb.students.filter((x) => x.id !== id);
      if (endpoint.startsWith("/phong-thi/")) mockDb.rooms = mockDb.rooms.filter((x) => x.id !== id);
      if (endpoint.startsWith("/ky-thi/")) mockDb.exams = mockDb.exams.filter((x) => x.id !== id);
      if (endpoint.startsWith("/dang-ky-thi/")) mockDb.registrations = mockDb.registrations.filter((x) => x.id !== id);
      return null;
    }

    throw new Error(`Unexpected API call: ${method} ${endpoint}`);
  },
};
vm.createContext(sandbox);
vm.runInContext(["web/js/admin/crud.js","web/js/admin/crud/students.js","web/js/admin/crud/exams.js","web/js/admin/crud/courses.js","web/js/admin/crud/rooms.js","web/js/admin/crud/registrations.js","web/js/admin/crud/import_export.js"].map((p) => fs.readFileSync(p, "utf8")).join("\n"), sandbox);

(async () => {
  // Trước khi nạp API, tất cả mảng đều rỗng (không còn mock cứng)
  assert.strictEqual(vm.runInContext("studentRecords.length", sandbox), 0);
  assert.strictEqual(vm.runInContext("courseRecords.length", sandbox), 0);
  assert.strictEqual(vm.runInContext("roomRecords.length", sandbox), 0);

  await sandbox.loadAllCrudEntities();
  assert.strictEqual(vm.runInContext("studentRecords.length", sandbox), 2);
  assert.strictEqual(vm.runInContext("courseRecords.length", sandbox), 4);
  assert.strictEqual(vm.runInContext("roomRecords.length", sandbox), 3);

  // --- 0. MÔN HỌC (UC04): Thêm, Sửa (PUT chuẩn schema), Xóa qua apiFetch ---
  sandbox.openCourseModal();
  elements["course-form-ma"].value = "IT900";
  elements["course-form-ten"].value = "Đồ thị nâng cao";
  elements["course-form-duration"].value = "120";
  elements["course-form-credits"].value = "4";
  await sandbox.saveCourseForm({ preventDefault: () => {} });
  assert.strictEqual(elements["course-crud-modal"].classList.contains("hidden"), true);
  assert.strictEqual(vm.runInContext("courseRecords.length", sandbox), 5);
  sandbox.startEditCourse("IT900");
  elements["course-form-ten"].value = "Đồ thị nâng cao v2";
  await sandbox.saveCourseForm({ preventDefault: () => {} });
  assert.strictEqual(vm.runInContext('courseRecords.find((c) => c.ma_mon === "IT900").ten_mon', sandbox), "Đồ thị nâng cao v2");
  sandbox.deleteCourse("IT900");
  await sandbox.confirmPendingDelete();
  assert.strictEqual(vm.runInContext("courseRecords.length", sandbox), 4);

  // --- 1. SINH VIÊN (UC03): Thêm, Sửa, Xử lý null email/lop, Xóa có Alert qua apiFetch ---
  const svBefore = vm.runInContext("studentRecords.length", sandbox);
  sandbox.openStudentModal();
  assert.strictEqual(elements["student-crud-modal"].classList.contains("hidden"), false);
  elements["sv-form-mssv"].value = "51.01.103.072";
  elements["sv-form-hoten"].value = "Nguyễn Kiểm Thử";
  elements["sv-form-email"].value = "test@univ.edu.vn";
  elements["sv-form-lop"].value = "22CNTT9";
  await sandbox.saveStudentForm({ preventDefault: () => {} });
  assert.strictEqual(elements["student-crud-modal"].classList.contains("hidden"), true);
  assert.strictEqual(vm.runInContext("studentRecords.length", sandbox), svBefore + 1);
  assert.strictEqual(elements["student-table-body"].children.length, svBefore + 1);

  sandbox.startEditStudent("51.01.103.072");
  elements["sv-form-hoten"].value = "Nguyễn Kiểm Thử Đã Sửa";
  await sandbox.saveStudentForm({ preventDefault: () => {} });
  assert.strictEqual(vm.runInContext('studentRecords.find((s) => s.mssv === "51.01.103.072").ho_ten', sandbox), "Nguyễn Kiểm Thử Đã Sửa");

  // Xóa sinh viên -> phải bật alert, huỷ giữ nguyên, xác nhận mới xóa
  sandbox.deleteStudent("51.01.103.072");
  assert.strictEqual(elements["delete-confirm-modal"].classList.contains("hidden"), false);
  assert.ok(elements["delete-alert-message"].textContent.includes("51.01.103.072"));
  assert.strictEqual(vm.runInContext("studentRecords.length", sandbox), svBefore + 1);
  sandbox.closeDeleteAlert();
  assert.strictEqual(elements["delete-confirm-modal"].classList.contains("hidden"), true);
  assert.strictEqual(vm.runInContext("studentRecords.length", sandbox), svBefore + 1);
  sandbox.deleteStudent("51.01.103.072");
  await sandbox.confirmPendingDelete();
  assert.strictEqual(vm.runInContext("studentRecords.length", sandbox), svBefore);

  // --- 2. PHÒNG THI (UC06): Render, Validate, Thêm, Sửa, Tìm kiếm, Xóa 409 & 204 qua apiFetch ---
  const roomBefore = vm.runInContext("roomRecords.length", sandbox);
  sandbox.renderRoomTable();
  assert.strictEqual(elements["room-table-body"].children.length, roomBefore);

  // Validate sức chứa <= 0 phải bị chặn và giữ modal mở
  sandbox.openRoomModal();
  assert.strictEqual(elements["room-crud-modal"].classList.contains("hidden"), false);
  elements["room-form-ma"].value = "D401";
  elements["room-form-ten"].value = "Phòng thi D401";
  elements["room-form-capacity"].value = "0";
  elements["room-form-building"].value = "Nhà D";
  elements["room-form-active"].value = "true";
  await sandbox.saveRoomForm({ preventDefault: () => {} });
  assert.strictEqual(elements["room-crud-modal"].classList.contains("hidden"), false);
  assert.ok(elements["room-form-error"].textContent.length > 0);
  assert.strictEqual(vm.runInContext("roomRecords.length", sandbox), roomBefore);

  // Thêm phòng hợp lệ -> lưu qua POST /phong-thi & đóng modal
  elements["room-form-capacity"].value = "80";
  await sandbox.saveRoomForm({ preventDefault: () => {} });
  assert.strictEqual(elements["room-crud-modal"].classList.contains("hidden"), true);
  assert.strictEqual(vm.runInContext("roomRecords.length", sandbox), roomBefore + 1);

  // Sửa phòng -> khóa mã phòng, cập nhật qua PUT /phong-thi/{id}
  sandbox.startEditRoom("D401");
  assert.strictEqual(elements["room-crud-modal"].classList.contains("hidden"), false);
  assert.strictEqual(elements["room-form-ma"].readOnly, true);
  elements["room-form-capacity"].value = "90";
  elements["room-form-active"].value = "false";
  await sandbox.saveRoomForm({ preventDefault: () => {} });
  const updatedRoom = vm.runInContext('roomRecords.find((r) => r.ma_phong === "D401")', sandbox);
  assert.strictEqual(updatedRoom.suc_chua, 90);
  assert.strictEqual(updatedRoom.dang_su_dung, false);

  // Tìm kiếm phòng thi theo tòa nhà
  elements["room-search-input"].value = "Nhà D";
  sandbox.renderRoomTable();
  assert.strictEqual(elements["room-table-body"].children.length, 1);
  elements["room-search-input"].value = "";

  // Xóa phòng thi bị 409 Conflict -> giữ modal mở và hiện lỗi rõ ràng
  blockNextDeleteWith409 = true;
  sandbox.deleteRoom("D401");
  await sandbox.confirmPendingDelete();
  assert.strictEqual(elements["delete-confirm-modal"].classList.contains("hidden"), false);
  assert.ok(elements["delete-alert-error"].textContent.includes("đang được sử dụng"));
  assert.strictEqual(vm.runInContext("roomRecords.length", sandbox), roomBefore + 1);

  // Xóa phòng thi thành công -> 204 & đóng modal
  await sandbox.confirmPendingDelete();
  assert.strictEqual(elements["delete-confirm-modal"].classList.contains("hidden"), true);
  assert.strictEqual(vm.runInContext("roomRecords.length", sandbox), roomBefore);

  // --- 3. ĐĂNG KÝ THI (UC05): Lọc theo môn học, Thêm, Chống trùng lặp, Sửa, Xóa qua apiFetch ---
  const regBefore = vm.runInContext("registrationRecords.length", sandbox);
  sandbox.renderRegistrationTable();
  assert.strictEqual(elements["registration-table-body"].children.length, regBefore);

  elements["registration-course-filter"].value = "COMP1701";
  sandbox.renderRegistrationTable();
  const it001Count = vm.runInContext('registrationRecords.filter((r) => r.ma_mon === "COMP1701").length', sandbox);
  assert.strictEqual(elements["registration-table-body"].children.length, it001Count);
  assert.ok(!elements["registration-count-label"].textContent.includes("COMP1701"));
  const it001Option = elements["registration-course-filter"].children.find((o) => o.value === "COMP1701");
  assert.strictEqual(it001Option.textContent, "COMP1701 - Lý thuyết đồ thị và ứng dụng");

  elements["registration-course-filter"].value = "ALL";
  sandbox.renderRegistrationTable();
  assert.strictEqual(elements["registration-table-body"].children.length, regBefore);

  // Chặn đăng ký trùng (ma_ky_thi, ma_mon, mssv)
  sandbox.openRegistrationModal();
  elements["reg-form-ky-thi"].value = "KTHK1_2026";
  elements["reg-form-ma-mon"].value = "COMP1701";
  elements["reg-form-mssv"].value = "51.01.104.114";
  await sandbox.saveRegistrationForm({ preventDefault: () => {} });
  assert.strictEqual(elements["registration-crud-modal"].classList.contains("hidden"), false);
  assert.ok(elements["registration-form-error"].textContent.includes("đã đăng ký"));
  assert.strictEqual(vm.runInContext("registrationRecords.length", sandbox), regBefore);

  // Thêm đăng ký mới hợp lệ qua POST /dang-ky-thi
  elements["reg-form-ma-mon"].value = "COMP1332";
  elements["reg-form-mssv"].value = "51.01.104.114";
  await sandbox.saveRegistrationForm({ preventDefault: () => {} });
  assert.strictEqual(elements["registration-crud-modal"].classList.contains("hidden"), true);
  assert.strictEqual(vm.runInContext("registrationRecords.length", sandbox), regBefore + 1);

  // Sửa bản ghi đăng ký (POST bản mới trước rồi DELETE bản cũ)
  const newRegId = vm.runInContext('registrationRecords.find((r) => r.ma_mon === "COMP1332" && r.mssv === "51.01.104.114").id', sandbox);
  sandbox.startEditRegistration(newRegId);
  elements["reg-form-ma-mon"].value = "COMP1017";
  await sandbox.saveRegistrationForm({ preventDefault: () => {} });
  assert.strictEqual(elements["registration-crud-modal"].classList.contains("hidden"), true);
  const editedReg = vm.runInContext('registrationRecords.find((r) => r.ma_mon === "COMP1017" && r.mssv === "51.01.104.114")', sandbox);
  assert.ok(editedReg, "Phải tồn tại bản ghi sau khi đổi môn sang COMP1017");

  // Xóa đăng ký -> bật alert xác nhận
  sandbox.deleteRegistration(editedReg.id);
  assert.strictEqual(elements["delete-confirm-modal"].classList.contains("hidden"), false);
  sandbox.closeDeleteAlert();
  assert.strictEqual(vm.runInContext("registrationRecords.length", sandbox), regBefore + 1);
  sandbox.deleteRegistration(editedReg.id);
  await sandbox.confirmPendingDelete();
  assert.strictEqual(vm.runInContext("registrationRecords.length", sandbox), regBefore);

  // Trạng thái rỗng khi tìm kiếm ra 0 kết quả
  elements["registration-search-input"].value = "KHONG_TON_TAI_99999";
  sandbox.renderRegistrationTable();
  assert.strictEqual(elements["registration-table-body"].children.length, 1);
  const emptyTd = elements["registration-table-body"].children[0].children[0];
  assert.strictEqual(emptyTd.colSpan, 8);
  assert.ok(emptyTd.textContent.includes("Không có lượt đăng ký"));
  elements["registration-search-input"].value = "";
  sandbox.renderRegistrationTable();

  // Kiểm tra closeAllCrudModals (phím Escape) reset editingRegistrationId
  sandbox.startEditRegistration(301);
  assert.strictEqual(vm.runInContext("editingRegistrationId", sandbox), 301);
  sandbox.closeAllCrudModals();
  assert.strictEqual(vm.runInContext("editingRegistrationId", sandbox), null);

  // Kiểm tra startEditRegistration giữ option dự phòng nếu môn học đã bị xóa khỏi danh mục
  vm.runInContext('courseRecords = courseRecords.filter((c) => c.ma_mon !== "COMP1015")', sandbox);
  const orphanRegId = vm.runInContext('registrationRecords.find((r) => r.ma_mon === "COMP1015").id', sandbox);
  sandbox.startEditRegistration(orphanRegId);
  assert.strictEqual(elements["reg-form-ma-mon"].value, "COMP1015");
  assert.ok(elements["reg-form-ma-mon"].children.some((o) => o.value === "COMP1015" && o.textContent.includes("đã xóa")));
  sandbox.closeRegistrationModal();

  // --- 4. KỲ THI (UC02): renderExamTable, saveExamForm (1..20 shifts), startEditExam, deleteExam ---
  await sandbox.loadCrudEntity("ky_thi");
  const examBefore = vm.runInContext("examRecords.length", sandbox);
  sandbox.openExamModal();
  elements["exam-form-ma"].value = "KTHK2_2026";
  elements["exam-form-ten"].value = "Thi Cuối Kỳ HK2";
  elements["exam-form-start"].value = "2027-05-01";
  elements["exam-form-end"].value = "2027-05-10";
  elements["exam-form-shifts"].value = "12";
  elements["exam-form-status"].value = "khoi_tao";
  await sandbox.saveExamForm({ preventDefault: () => {} });
  assert.strictEqual(elements["exam-crud-modal"].classList.contains("hidden"), true);
  assert.strictEqual(vm.runInContext("examRecords.length", sandbox), examBefore + 1);
  sandbox.startEditExam("KTHK2_2026");
  assert.strictEqual(elements["exam-form-ma"].readOnly, true);
  elements["exam-form-ten"].value = "Thi Cuối Kỳ HK2 (Đã sửa)";
  elements["exam-form-shifts"].value = "15";
  await sandbox.saveExamForm({ preventDefault: () => {} });
  assert.strictEqual(vm.runInContext('examRecords.find((e) => e.ma_ky_thi === "KTHK2_2026").so_ca_moi_ngay', sandbox), 15);
  sandbox.deleteExam("KTHK2_2026");
  await sandbox.confirmPendingDelete();
  assert.strictEqual(vm.runInContext("examRecords.length", sandbox), examBefore);

  // --- 5. POST 409 Conflict giữ modal mở và hiển thị lỗi ---
  failNextPostWith409 = "/mon-hoc";
  sandbox.openCourseModal();
  elements["course-form-ma"].value = "COMP1701";
  elements["course-form-ten"].value = "Trùng mã môn";
  elements["course-form-duration"].value = "90";
  elements["course-form-credits"].value = "3";
  await sandbox.saveCourseForm({ preventDefault: () => {} });
  assert.strictEqual(elements["course-crud-modal"].classList.contains("hidden"), false);
  assert.ok(elements["course-form-error"].textContent.includes("409"));
  sandbox.closeCourseModal();

  // --- 6. loadCrudEntity lỗi mạng + nút Thử lại ---
  vm.runInContext("roomRecords = []", sandbox);
  failNextGetEntity = "/phong-thi";
  await sandbox.loadCrudEntity("phong_thi", { force: true });
  const errRow = elements["room-table-body"].children[0];
  assert.ok(errRow);
  const retryBtn = errRow.children[0].children[0].children.find((n) => n.tagName === "BUTTON");
  assert.ok(retryBtn && retryBtn.textContent === "Thử lại");
  await retryBtn.onclick();
  assert.strictEqual(vm.runInContext("roomRecords.length", sandbox), mockDb.rooms.length);

  // --- 7. Mã chữ thường trong saveRegistrationForm + edit enrichment sync + cascade delete ---
  mockDb.courses.push({ id: 99, ma_mon: "it_lower", ten_mon: "Môn chữ thường", thoi_luong_phut: 60, so_tin_chi: 2 });
  await sandbox.loadCrudEntity("mon_hoc", { force: true });
  sandbox.openRegistrationModal();
  elements["reg-form-ky-thi"].value = "KTHK1_2026";
  elements["reg-form-ma-mon"].value = "it_lower";
  elements["reg-form-mssv"].value = "51.01.104.114";
  await sandbox.saveRegistrationForm({ preventDefault: () => {} });
  assert.strictEqual(elements["registration-crud-modal"].classList.contains("hidden"), true);
  assert.ok(vm.runInContext('registrationRecords.some((r) => r.ma_mon === "it_lower" && r.mssv === "51.01.104.114")', sandbox));

  // Sửa tên môn học -> enrichRegistrationRecord & bảng Đăng ký thi phải phản ánh tên mới ngay
  sandbox.startEditCourse("it_lower");
  elements["course-form-ten"].value = "Môn chữ thường v2";
  await sandbox.saveCourseForm({ preventDefault: () => {} });
  const regRowText = JSON.stringify(elements["registration-table-body"].children);
  assert.ok(regRowText.includes("Môn chữ thường v2"));

  // Xóa môn học -> registrationRecords liên quan được dọn sạch
  sandbox.deleteCourse("it_lower");
  await sandbox.confirmPendingDelete();
  assert.strictEqual(vm.runInContext('registrationRecords.some((r) => r.ma_mon === "it_lower")', sandbox), false);
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""

    res = subprocess.run(
        ["node", "-e", script],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, (
        f"Node.js student & room CRUD test thất bại:\n{res.stderr or res.stdout}"
    )


if __name__ == "__main__":
    test_tv5_files_exist()
    test_student_management_ui_elements()
    test_room_management_ui_elements()
    test_registration_management_ui_elements()
    test_crud_js_logic_structure()
    test_no_removed_ui_artifacts()
    test_html_schema_bounds_and_registration_sync_contracts()
    test_crud_js_node_student_and_room_runtime()
    print("ALL STUDENT, ROOM & REGISTRATION UI TESTS PASSED!")
