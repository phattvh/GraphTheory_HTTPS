"""Kiểm thử tính năng In lịch thi / Lưu PDF (UC12 UI — TV4 Ngày 13).

Kiểm tra:
1. Nút 'In lịch thi / Lưu PDF' và tiêu đề bản in (.print-only) trên cả giao diện Admin (calendar.html)
   và Sinh viên (student.html).
2. Quy tắc @page (A4 landscape) và @media print trong web/css/layout.css (ẩn .no-print,
   ẩn canvas hiệu ứng, giữ màu nền 4 ca thi với print-color-adjust: exact, chống tách thẻ).
3. Kiểm thử runtime bằng Node.js vm cho printAdminCalendarSchedule(), printStudentExamSchedule()
   và sự kiện beforeprint (đóng modal đang mở, cập nhật tiêu đề bản in, gọi updateSize() & window.print()).
4. Bảo mật: 0% innerHTML trong calendar.js & portal.js, không có Unicode emoji thô.
5. Nếu Caddy đang chạy, kiểm tra HTTP 200 cho các tài nguyên liên quan.
"""

from pathlib import Path
import re
import shutil
import ssl
import subprocess
import urllib.error
import urllib.request

ROOT_DIR = Path(__file__).resolve().parents[1]
CALENDAR_HTML = ROOT_DIR / "web" / "calendar.html"
STUDENT_HTML = ROOT_DIR / "web" / "student.html"
LAYOUT_CSS = ROOT_DIR / "web" / "css" / "layout.css"
ADMIN_CALENDAR_JS = ROOT_DIR / "web" / "js" / "admin" / "calendar.js"
STUDENT_PORTAL_JS = ROOT_DIR / "web" / "js" / "student" / "portal.js"

BASE_URL = "https://localhost:8443"
SSL_CTX = ssl._create_unverified_context()

EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F6FF"
    "\U0001F900-\U0001FAFF"
    "\u2600-\u27BF"
    "]"
)


def test_print_buttons_and_headers_in_html():
    """Kiểm tra nút In lịch thi / Lưu PDF và header bản in (.print-only) ở cả Admin và Sinh viên."""
    cal_html = CALENDAR_HTML.read_text(encoding="utf-8")
    stu_html = STUDENT_HTML.read_text(encoding="utf-8")

    # Admin calendar.html
    assert 'id="btn-print-calendar"' in cal_html, "calendar.html thiếu nút #btn-print-calendar"
    assert 'onclick="printAdminCalendarSchedule()"' in cal_html, (
        "calendar.html phải gắn onclick=\"printAdminCalendarSchedule()\""
    )
    assert "In lịch thi / Lưu PDF" in cal_html, (
        "calendar.html phải có nhãn nút 'In lịch thi / Lưu PDF'"
    )
    assert 'id="calendar-print-header"' in cal_html, "calendar.html thiếu #calendar-print-header"
    assert "print-only" in cal_html, "calendar.html phải dùng class print-only cho header bản in"
    assert 'id="calendar-print-exam-meta"' in cal_html, "calendar.html thiếu #calendar-print-exam-meta"
    assert 'id="calendar-print-timestamp"' in cal_html, "calendar.html thiếu #calendar-print-timestamp"
    assert not EMOJI_RE.search(cal_html), "calendar.html không được chứa Unicode emoji thô"

    # Student student.html
    assert 'id="btn-print-student-schedule"' in stu_html, (
        "student.html thiếu nút #btn-print-student-schedule"
    )
    assert 'onclick="printStudentExamSchedule()"' in stu_html, (
        "student.html phải gắn onclick=\"printStudentExamSchedule()\""
    )
    assert "In lịch thi / Lưu PDF" in stu_html, (
        "student.html phải có nhãn nút 'In lịch thi / Lưu PDF'"
    )
    assert 'id="student-print-header"' in stu_html, "student.html thiếu #student-print-header"
    assert "print-only" in stu_html, "student.html phải dùng class print-only cho header bản in"
    assert 'id="student-print-title"' in stu_html, "student.html thiếu #student-print-title"
    assert 'id="student-print-identity"' in stu_html, "student.html thiếu #student-print-identity"
    assert 'id="student-print-exam-meta"' in stu_html, "student.html thiếu #student-print-exam-meta"
    assert not EMOJI_RE.search(stu_html), "student.html không được chứa Unicode emoji thô"


def test_print_css_rules():
    """Kiểm tra quy tắc @page và @media print trong web/css/layout.css."""
    css = LAYOUT_CSS.read_text(encoding="utf-8")

    assert ".print-only" in css, "layout.css thiếu class .print-only"
    assert "@page" in css, "layout.css thiếu quy tắc @page"
    assert "A4 landscape" in css, "layout.css phải cấu hình @page size: A4 landscape"
    assert "@media print" in css, "layout.css thiếu khối @media print"
    assert ".no-print" in css, "layout.css phải ẩn .no-print trong @media print"
    assert "#snowfall-canvas" in css, "layout.css phải ẩn canvas hiệu ứng tuyết rơi khi in"
    assert "print-color-adjust: exact" in css, (
        "layout.css phải giữ màu nền 4 ca thi bằng print-color-adjust: exact"
    )
    assert "break-inside: avoid" in css, (
        "layout.css phải chống cắt ngang thẻ ca thi / dòng bảng khi ngắt trang"
    )


def test_js_static_print_handlers_and_xss_safety():
    """Kiểm tra hàm in, listener beforeprint và không dùng innerHTML."""
    admin_js = ADMIN_CALENDAR_JS.read_text(encoding="utf-8")
    student_js = STUDENT_PORTAL_JS.read_text(encoding="utf-8")

    assert "innerHTML" not in admin_js, "calendar.js không được chứa innerHTML"
    assert "innerHTML" not in student_js, "portal.js không được chứa innerHTML"
    assert not EMOJI_RE.search(admin_js), "calendar.js không được chứa Unicode emoji thô"
    assert not EMOJI_RE.search(student_js), "portal.js không được chứa Unicode emoji thô"

    for fn in ["prepareAdminCalendarPrintHeader", "printAdminCalendarSchedule"]:
        assert f"function {fn}" in admin_js, f"calendar.js thiếu hàm {fn}"
    assert "beforeprint" in admin_js, "calendar.js phải lắng nghe sự kiện beforeprint"
    assert "window.print()" in admin_js, "calendar.js phải gọi window.print()"

    for fn in ["prepareStudentPrintHeader", "printStudentExamSchedule"]:
        assert f"function {fn}" in student_js, f"portal.js thiếu hàm {fn}"
    assert "beforeprint" in student_js, "portal.js phải lắng nghe sự kiện beforeprint"
    assert "window.print()" in student_js, "portal.js phải gọi window.print()"


def test_admin_and_student_print_runtime_in_node():
    """Chạy Node.js vm kiểm thử runtime cho cả printAdminCalendarSchedule() và printStudentExamSchedule()."""
    if not shutil.which("node"):
        return

    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

function makeClassList(initial = []) {
  const set = new Set(initial);
  return {
    add: (...cls) => cls.forEach((c) => set.add(c)),
    remove: (...cls) => cls.forEach((c) => set.delete(c)),
    contains: (c) => set.has(c),
    toggle: (c, force) => {
      if (force === undefined) {
        if (set.has(c)) { set.delete(c); return false; }
        set.add(c); return true;
      }
      if (force) set.add(c); else set.delete(c);
      return Boolean(force);
    },
  };
}

function makeEl(id, initialClasses = []) {
  return {
    id,
    textContent: "",
    value: "",
    disabled: false,
    options: [],
    selectedIndex: -1,
    classList: makeClassList(initialClasses),
    style: {},
    children: [],
    appendChild(child) { this.children.push(child); return child; },
    replaceChildren(...nodes) { this.children = nodes; },
    addEventListener() {},
    setAttribute() {},
    getAttribute() { return null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
  };
}

// 1) Test Admin calendar.js print flow
{
  const elements = {
    "calendar-event-modal": makeEl("calendar-event-modal", []), // đang mở (không có hidden)
    "calendar-print-exam-meta": makeEl("calendar-print-exam-meta"),
    "calendar-print-timestamp": makeEl("calendar-print-timestamp"),
    "calendar-select-exam": makeEl("calendar-select-exam"),
  };
  elements["calendar-select-exam"].options = [{ textContent: "HK1 2026-2027 (Đã công bố)" }];
  elements["calendar-select-exam"].selectedIndex = 0;

  let printCount = 0;
  let updateSizeCount = 0;
  const windowListeners = {};

  const sandbox = {
    console,
    Date,
    Math,
    Number,
    String,
    Array,
    Object,
    Set,
    Map,
    setTimeout: () => 1,
    clearTimeout: () => {},
    document: {
      getElementById: (id) => elements[id] || null,
      querySelector: () => null,
      querySelectorAll: () => [],
      createElement: (tag) => makeEl(tag),
      addEventListener: () => {},
    },
    window: {
      print: () => { printCount += 1; },
      addEventListener: (evt, cb) => { windowListeners[evt] = cb; },
      matchMedia: () => ({ matches: false }),
    },
  };
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync("web/js/admin/calendar.js", "utf8"), sandbox);

  // Gán trạng thái kỳ thi & FullCalendar mock
  vm.runInContext(`
    calendarExamsCache = [{ id: 1, ten_ky_thi: "Kỳ thi Cuối kỳ 1 2026-2027", trang_thai: "cong_bo" }];
    activeCalendarExamId = 1;
    currentCalendarView = "timeGridWeek";
    activeFilteredEvents = [{ id: "e1" }, { id: "e2" }, { id: "e3" }];
    adminCalendarInstance = { updateSize: () => { __incUpdateSize(); } };
  `, Object.assign(sandbox, { __incUpdateSize: () => { updateSizeCount += 1; } }));

  const ok = sandbox.printAdminCalendarSchedule();
  assert.strictEqual(ok, true, "printAdminCalendarSchedule() phải trả về true");
  assert.strictEqual(printCount, 1, "window.print() phải được gọi đúng 1 lần cho Admin");
  assert.strictEqual(updateSizeCount, 1, "adminCalendarInstance.updateSize() phải được gọi trước khi in");
  assert.strictEqual(
    elements["calendar-event-modal"].classList.contains("hidden"),
    true,
    "Modal chi tiết ca thi phải được đóng trước khi in"
  );
  assert.ok(
    elements["calendar-print-exam-meta"].textContent.includes("Kỳ thi Cuối kỳ 1 2026-2027"),
    "Header in Admin phải chứa tên kỳ thi"
  );
  assert.ok(
    elements["calendar-print-exam-meta"].textContent.includes("3 ca thi"),
    "Header in Admin phải chứa số ca thi đang hiển thị"
  );
  assert.ok(
    elements["calendar-print-timestamp"].textContent.includes("Thời gian in:"),
    "Header in Admin phải có thời gian in"
  );
  assert.strictEqual(typeof windowListeners.beforeprint, "function", "Phải đăng ký listener beforeprint cho Admin");
  elements["calendar-print-timestamp"].textContent = "";
  windowListeners.beforeprint();
  assert.ok(
    elements["calendar-print-timestamp"].textContent.includes("Thời gian in:"),
    "beforeprint phải tự cập nhật tiêu đề bản in Admin khi người dùng bấm Ctrl+P"
  );
}

// 2) Test Student portal.js print flow
{
  const elements = {
    "student-event-modal": makeEl("student-event-modal", []), // đang mở
    "student-print-identity": makeEl("student-print-identity"),
    "student-print-exam-meta": makeEl("student-print-exam-meta"),
    "student-user-display": makeEl("student-user-display"),
    "student-mssv-badge": makeEl("student-mssv-badge"),
    "student-select-exam": makeEl("student-select-exam"),
  };
  elements["student-user-display"].textContent = "Nguyễn Văn An";
  elements["student-mssv-badge"].textContent = "MSSV: 22520001";

  let printCount = 0;
  let updateSizeCount = 0;
  const windowListeners = {};

  const sandbox = {
    console,
    Date,
    Math,
    Number,
    String,
    Array,
    Object,
    Set,
    Map,
    setTimeout: () => 1,
    clearTimeout: () => {},
    getCurrentUser: () => ({ ho_ten: "Nguyễn Văn An", mssv: "22520001", role: "student" }),
    document: {
      getElementById: (id) => elements[id] || null,
      querySelector: () => null,
      querySelectorAll: () => [],
      createElement: (tag) => makeEl(tag),
      addEventListener: () => {},
    },
    window: {
      print: () => { printCount += 1; },
      addEventListener: (evt, cb) => { windowListeners[evt] = cb; },
      matchMedia: () => ({ matches: false }),
    },
  };
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync("web/js/student/portal.js", "utf8"), sandbox);

  vm.runInContext(`
    studentPublishedExams = [{ id: 2, ten_ky_thi: "Kỳ thi Cuối kỳ 2 2026-2027", trang_thai: "cong_bo" }];
    studentActiveExamId = 2;
    studentScheduleEvents = [{ id: "s1" }, { id: "s2" }];
    studentCalendarInstance = { updateSize: () => { __incUpdateSize(); } };
  `, Object.assign(sandbox, { __incUpdateSize: () => { updateSizeCount += 1; } }));

  const ok = sandbox.printStudentExamSchedule();
  assert.strictEqual(ok, true, "printStudentExamSchedule() phải trả về true");
  assert.strictEqual(printCount, 1, "window.print() phải được gọi đúng 1 lần cho Sinh viên");
  assert.strictEqual(updateSizeCount, 1, "studentCalendarInstance.updateSize() phải được gọi trước khi in");
  assert.strictEqual(
    elements["student-event-modal"].classList.contains("hidden"),
    true,
    "Modal chi tiết môn thi của Sinh viên phải được đóng trước khi in"
  );
  assert.ok(
    elements["student-print-identity"].textContent.includes("Nguyễn Văn An") &&
    elements["student-print-identity"].textContent.includes("22520001"),
    "Header in Sinh viên phải chứa họ tên và MSSV"
  );
  assert.ok(
    elements["student-print-exam-meta"].textContent.includes("Kỳ thi Cuối kỳ 2 2026-2027") &&
    elements["student-print-exam-meta"].textContent.includes("Tổng số môn dự thi: 2"),
    "Header in Sinh viên phải chứa tên kỳ thi và tổng số môn dự thi"
  );
  assert.strictEqual(typeof windowListeners.beforeprint, "function", "Phải đăng ký listener beforeprint cho Sinh viên");
  elements["student-print-identity"].textContent = "";
  windowListeners.beforeprint();
  assert.ok(
    elements["student-print-identity"].textContent.includes("22520001"),
    "beforeprint phải tự cập nhật tiêu đề bản in Sinh viên khi bấm Ctrl+P"
  );
}
"""
    res = subprocess.run(
        ["node", "-e", script],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"Node runtime print schedule test failed:\n{res.stderr or res.stdout}"


def test_caddy_serves_print_assets():
    """Nếu container Caddy đang chạy, kiểm tra HTTP 200 OK cho layout.css, calendar.html, student.html."""
    try:
        for path, marker in [
            ("/css/layout.css", "@page"),
            ("/calendar.html", "printAdminCalendarSchedule()"),
            ("/student.html", "printStudentExamSchedule()"),
        ]:
            with urllib.request.urlopen(BASE_URL + path, context=SSL_CTX, timeout=3) as resp:
                body = resp.read().decode("utf-8")
                assert resp.status == 200, f"GET {path} trả về {resp.status}"
                assert marker in body, f"GET {path} thiếu marker {marker}"
    except urllib.error.HTTPError:
        raise
    except urllib.error.URLError:
        pass


if __name__ == "__main__":
    test_print_buttons_and_headers_in_html()
    test_print_css_rules()
    test_js_static_print_handlers_and_xss_safety()
    test_admin_and_student_print_runtime_in_node()
    test_caddy_serves_print_assets()
    print("ALL PRINT SCHEDULE / PDF UI TESTS PASSED!")
