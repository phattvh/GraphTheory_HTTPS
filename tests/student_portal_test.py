from pathlib import Path
import shutil
import ssl
import subprocess
import urllib.error
import urllib.request

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
BASE_URL = "https://localhost"
SSL_CTX = ssl._create_unverified_context()


def test_student_portal_files_exist():
    """Kiểm tra sự tồn tại của web/student.html và web/js/student/portal.js (TV4 Ngày 11 — UC11 UI)."""
    for file_path in [
        WEB_DIR / "student.html",
        WEB_DIR / "js" / "student" / "portal.js",
    ]:
        assert file_path.exists(), f"Thiếu file giao diện Cổng sinh viên bắt buộc: {file_path}"


def test_student_portal_html_and_security_guards():
    """Kiểm tra nhúng FullCalendar CDN có SRI, tách biệt khỏi Admin, chống XSS & chống IDOR."""
    html = (WEB_DIR / "student.html").read_text(encoding="utf-8")
    js = (WEB_DIR / "js" / "student" / "portal.js").read_text(encoding="utf-8")

    for required_marker in [
        "/css/tailwind.min.css",
        "fullcalendar@6.1.15/index.global.min.js",
        "@fullcalendar/core@6.1.15/locales/vi.global.min.js",
        'id="student-header"',
        'id="student-select-exam"',
        'id="student-loading-banner"',
        'id="student-error-banner"',
        'id="btn-retry-student-schedule"',
        'id="student-exam-list"',
        'id="student-fullcalendar-shell"',
        'id="student-fullcalendar"',
        'id="student-calendar-empty-notice"',
        'id="btn-student-view-week"',
        'data-calendar-view="timeGridWeek"',
        'id="btn-student-view-day"',
        'data-calendar-view="timeGridDay"',
        'id="btn-student-view-month"',
        'data-calendar-view="dayGridMonth"',
        'id="student-event-modal"',
        'src="/js/student/portal.js"',
    ]:
        assert required_marker in html, f"web/student.html thiếu thành phần bắt buộc: {required_marker}"

    for forbidden_admin_ref in [
        "/js/admin/",
        "index.html#tab-crud",
        "calendar.html",
        "graph.html",
        "stats.html",
    ]:
        assert forbidden_admin_ref not in html, (
            f"web/student.html không được kéo tài nguyên hoặc link Admin: {forbidden_admin_ref}"
        )

    for js_marker in [
        "function initStudentPortalCalendar",
        "function getStudentCalendarViewConfig",
        "function mapStudentScheduleItemsToEvents",
        "function buildStudentFullCalendarEvents",
        "function renderStudentExamList",
        "function updateStudentPortalSummary",
        "function switchStudentCalendarView",
        "function navigateStudentCalendar",
        "function focusStudentExamEvent",
        "function openStudentEventModal",
        "function closeStudentEventModal",
        "function loadStudentPortalSchedule",
        "function handleStudentExamChange",
        "function retryLoadStudentSchedule",
        'trang_thai === "cong_bo"',
        "hiddenDays: [0]",
        "timeGridWeek",
        "timeGridDay",
        "dayGridMonth",
    ]:
        assert js_marker in js, f"web/js/student/portal.js thiếu hàm/cấu hình: {js_marker}"

    assert "innerHTML" not in js, "web/js/student/portal.js không được dùng innerHTML để tránh XSS"
    assert "?mssv=" not in js and "&mssv=" not in js, (
        "web/js/student/portal.js tuyệt đối không được truyền mssv qua query string (chống IDOR)"
    )


def test_student_portal_js_runtime_fullcalendar_and_api():
    """Chạy kiểm thử runtime bằng Node.js cho FullCalendar cá nhân, chỉ lọc kỳ thi cong_bo, modal & xử lý lỗi."""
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
    toggle: (c, force) => (force === undefined ? (set.has(c) ? set.delete(c) : set.add(c)) : (force ? set.add(c) : set.delete(c))),
    contains: (c) => set.has(c),
  };
};

const elements = {
  "student-fullcalendar": { classList: makeClassList(["is-shift-axis"]) },
  "student-select-exam": { value: "", disabled: false, children: [], replaceChildren: function(...nodes) { this.children = nodes; } },
  "student-exam-period-heading": { textContent: "" },
  "student-registered-count-badge": { textContent: "" },
  "student-schedule-summary": { textContent: "" },
  "btn-export-student-schedule": { disabled: true },
  "student-loading-banner": { classList: makeClassList(["hidden"]) },
  "student-loading-text": { textContent: "" },
  "student-error-banner": { classList: makeClassList(["hidden"]) },
  "student-error-message": { textContent: "" },
  "student-exam-list": { children: [], replaceChildren: function(...nodes) { this.children = nodes; } },
  "student-calendar-empty-notice": { textContent: "", classList: makeClassList(["hidden"]) },
  "student-calendar-range-label": { textContent: "" },
  "btn-student-view-week": { className: "", setAttribute: function(k, v) { this[k] = v; } },
  "btn-student-view-day": { className: "", setAttribute: function(k, v) { this[k] = v; } },
  "btn-student-view-month": { className: "", setAttribute: function(k, v) { this[k] = v; } },
  "student-event-modal": { classList: makeClassList(["hidden"]), addEventListener: () => {} },
  "student-modal-shift-badge": { className: "", textContent: "" },
  "student-modal-title": { textContent: "" },
  "student-modal-date": { textContent: "" },
  "student-modal-time": { textContent: "" },
  "student-modal-room": { textContent: "" },
  "student-modal-note": { textContent: "", classList: makeClassList(["hidden"]) },
};

let renderedView = null;
let currentEvents = [];
let lastGotoDate = null;
let navCount = 0;

class FakeFullCalendar {
  constructor(el, config) {
    this.el = el;
    this.config = config;
    renderedView = config.initialView;
    currentEvents = [...(config.events || [])];
    this.view = { title: "14 – 19 Thg 12, 2026" };
  }
  render() {}
  gotoDate(d) {
    lastGotoDate = d;
  }
  prev() {
    navCount -= 1;
  }
  next() {
    navCount += 1;
  }
  changeView(viewName) {
    renderedView = viewName;
    this.view.title = viewName === "timeGridDay" ? "15 Thg 12, 2026" : viewName === "dayGridMonth" ? "Tháng 12, 2026" : "14 – 19 Thg 12, 2026";
  }
  removeAllEvents() {
    currentEvents = [];
  }
  addEvent(ev) {
    currentEvents.push(ev);
  }
}

const sandbox = {
  document: {
    getElementById: (id) => elements[id] || null,
    createElement: (tag) => ({
      tagName: tag,
      className: "",
      textContent: "",
      value: "",
      type: "",
      selected: false,
      children: [],
      appendChild: function(c) { this.children.push(c); },
      addEventListener: () => {},
    }),
    addEventListener: () => {},
  },
  window: {
    FullCalendar: { Calendar: FakeFullCalendar },
    open: () => {},
  },
};

vm.createContext(sandbox);
vm.runInContext(fs.readFileSync("web/js/student/portal.js", "utf8"), sandbox);

// 1. Khởi tạo FullCalendar mặc định (0 sự kiện, timeGridWeek, ẩn Chủ nhật)
const cal = sandbox.initStudentPortalCalendar();
assert.ok(cal);
assert.strictEqual(renderedView, "timeGridWeek");
assert.deepStrictEqual(Array.from(cal.config.hiddenDays), [0]);
assert.strictEqual(currentEvents.length, 0);
assert.strictEqual(elements["btn-export-student-schedule"].disabled, true);

// 2. Chuyển đổi chế độ xem Tuần / Ngày / Tháng và điều hướng Trước / Sau
assert.strictEqual(sandbox.switchStudentCalendarView("timeGridDay"), "timeGridDay");
assert.strictEqual(renderedView, "timeGridDay");
assert.strictEqual(elements["btn-student-view-day"]["aria-pressed"], "true");
assert.strictEqual(elements["btn-student-view-week"]["aria-pressed"], "false");

assert.strictEqual(sandbox.switchStudentCalendarView("dayGridMonth"), "dayGridMonth");
assert.strictEqual(renderedView, "dayGridMonth");
assert.strictEqual(elements["btn-student-view-month"]["aria-pressed"], "true");

assert.strictEqual(sandbox.switchStudentCalendarView("timeGridWeek"), "timeGridWeek");
assert.strictEqual(renderedView, "timeGridWeek");
sandbox.navigateStudentCalendar("next");
sandbox.navigateStudentCalendar("prev");
assert.strictEqual(navCount, 0);

// 3. Nối API thật: chỉ nhận kỳ thi cong_bo, không truyền mssv qua URL, hiển thị đúng môn SV đăng ký
(async () => {
  const calledPaths = [];
  let failNext = false;

  sandbox.getAccessToken = () => "student-jwt-token";
  sandbox.getCurrentUser = () => ({ vai_tro: "sinh_vien", mssv: "51.01.104.001", ho_ten: "Nguyễn Văn Bình" });
  sandbox.apiFetch = async (path) => {
    calledPaths.push(path);
    if (failNext) {
      failNext = false;
      throw new Error("Không thể kết nối API 500");
    }
    if (path === "/ky-thi") {
      return [
        { id: 1, ma_ky_thi: "KT_DRAFT", ten_ky_thi: "Kỳ thi nháp", ngay_bat_dau: "2026-12-10", trang_thai: "da_xep_lich" },
        { id: 2, ma_ky_thi: "KT_HK1", ten_ky_thi: "Cuối kỳ HK1", ngay_bat_dau: "2026-12-15", trang_thai: "cong_bo" },
      ];
    }
    if (path.startsWith("/exams/2/schedule")) {
      return {
        ky_thi_id: 2,
        ma_ky_thi: "KT_HK1",
        ten_ky_thi: "Cuối kỳ HK1",
        trang_thai: "cong_bo",
        total_items: 2,
        items: [
          {
            lich_thi_id: 11, ca_thi_id: 1, stt_ca: 1, ngay_thi: "2026-12-15",
            gio_bat_dau: "07:30:00", gio_ket_thuc: "09:00:00",
            ma_mon: "COMP1701", ten_mon: "Lý thuyết Đồ thị", thoi_luong_phut: 90,
            ma_phong: "A101", ten_phong: "Phòng A101", toa_nha: "A", ghi_chu: "Mang thẻ SV",
          },
          {
            lich_thi_id: 12, ca_thi_id: 3, stt_ca: 3, ngay_thi: "2026-12-16",
            gio_bat_dau: "13:30:00", gio_ket_thuc: "15:00:00",
            ma_mon: "COMP1016", ten_mon: "Cấu trúc Dữ liệu", thoi_luong_phut: 90,
            ma_phong: "B201", ten_phong: "Phòng B201", toa_nha: "B", ghi_chu: null,
          },
        ],
      };
    }
    return { items: [], total_items: 0 };
  };

  const loaded = await sandbox.loadStudentPortalSchedule();
  assert.strictEqual(loaded.length, 2, "Sinh viên chỉ thấy đúng 2 môn mình đăng ký trong kỳ thi cong_bo");
  assert.strictEqual(currentEvents.length, 2);
  assert.strictEqual(elements["student-select-exam"].children.length, 1, "Phải lọc bỏ kỳ thi chưa cong_bo");
  assert.strictEqual(elements["student-select-exam"].value, "2");
  assert.strictEqual(elements["student-registered-count-badge"].textContent, "2 môn dự thi");
  assert.strictEqual(elements["student-exam-list"].children.length, 2);
  assert.strictEqual(elements["btn-export-student-schedule"].disabled, false);
  assert.strictEqual(lastGotoDate, "2026-12-15");

  // Xác nhận chống IDOR: không bất kỳ URL nào chứa mssv=
  calledPaths.forEach((p) => {
    assert.ok(!p.toLowerCase().includes("mssv"), `URL gọi API không được chứa mssv: ${p}`);
  });

  // Kiểm tra click môn thi mở modal chi tiết và đóng modal
  assert.strictEqual(sandbox.focusStudentExamEvent(loaded[0].id), true);
  assert.strictEqual(elements["student-event-modal"].classList.contains("hidden"), false);
  assert.ok(elements["student-modal-title"].textContent.includes("COMP1701"));
  assert.ok(elements["student-modal-room"].textContent.includes("A101"));
  assert.ok(elements["student-modal-note"].textContent.includes("Mang thẻ SV"));
  assert.strictEqual(sandbox.closeStudentEventModal(), true);
  assert.strictEqual(elements["student-event-modal"].classList.contains("hidden"), true);

  // Mô phỏng lỗi API và bấm Thử lại
  failNext = true;
  await sandbox.loadStudentPortalSchedule(2);
  assert.strictEqual(elements["student-error-banner"].classList.contains("hidden"), false);
  assert.ok(elements["student-error-message"].textContent.includes("500"));
  assert.strictEqual(elements["student-loading-banner"].classList.contains("hidden"), true);

  const recovered = await sandbox.retryLoadStudentSchedule();
  assert.strictEqual(recovered.length, 2);
  assert.strictEqual(elements["student-error-banner"].classList.contains("hidden"), true);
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
    assert res.returncode == 0, f"Node runtime student portal test failed:\n{res.stderr or res.stdout}"


def test_caddy_serves_student_portal_assets():
    """Nếu container Caddy đang chạy, kiểm tra HTTP 200 OK cho /student.html và /js/student/portal.js."""
    try:
        for path, marker in [
            ("/student.html", 'id="student-fullcalendar"'),
            ("/js/student/portal.js", "initStudentPortalCalendar"),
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
    test_student_portal_files_exist()
    test_student_portal_html_and_security_guards()
    test_student_portal_js_runtime_fullcalendar_and_api()
    test_caddy_serves_student_portal_assets()
    print("ALL STUDENT PORTAL FULLCALENDAR UI TESTS PASSED!")
