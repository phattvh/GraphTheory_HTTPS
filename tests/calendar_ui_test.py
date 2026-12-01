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


def test_calendar_files_exist():
    """Kiểm tra sự tồn tại của web/calendar.html và web/js/admin/calendar.js (TV4 Ngày 4 — UC10 UI)."""
    for file_path in [
        WEB_DIR / "calendar.html",
        WEB_DIR / "js" / "admin" / "calendar.js",
    ]:
        assert file_path.exists(), f"Thiếu file giao diện Lịch thi bắt buộc: {file_path}"


def test_calendar_html_fullcalendar_cdn_and_views():
    """Kiểm tra nhúng thư viện FullCalendar qua CDN, nút Tuần/Tháng, bỏ chia theo giờ và ẩn cột Chủ nhật."""
    html = (WEB_DIR / "calendar.html").read_text(encoding="utf-8")
    js = (WEB_DIR / "js" / "admin" / "calendar.js").read_text(encoding="utf-8")

    for required_marker in [
        "https://cdn.tailwindcss.com",
        "fullcalendar@6.1.15/index.global.min.js",
        "@fullcalendar/core@6.1.15/locales/vi.global.min.js",
        'data-admin-page="calendar"',
        'id="tab-calendar"',
        'id="admin-fullcalendar-shell"',
        'id="admin-fullcalendar"',
        'id="calendar-search-input"',
        'id="calendar-search-suggestions"',
        'id="calendar-select-year"',
        'id="calendar-select-semester"',
        'id="calendar-week-select-group"',
        'id="calendar-select-week"',
        'id="calendar-month-select-group"',
        'id="calendar-select-month"',
        'id="btn-print-calendar"',
        "Năm học",
        "Học kỳ",
        "Tuần",
        "14/12/2026-20/12/2026",
        "18/01/2027-24/01/2027",
        "Chế độ xem:",
        'id="btn-view-week"',
        'data-calendar-view="timeGridWeek"',
        'id="btn-view-month"',
        'data-calendar-view="dayGridMonth"',
        "Ca 1: 7h30 - 9h00",
        "Ca 2: 9h30 - 11h00",
        "Ca 3: 13h30 - 15h00",
        "Ca 4: 15h30 - 17h00",
        ">Lịch thi toàn trường<",
        'src="/js/admin/calendar.js"',
    ]:
        assert required_marker in html, f"web/calendar.html thiếu thành phần bắt buộc: {required_marker}"

    assert html.index("Chế độ xem:") < html.index('id="btn-view-week"'), (
        "Nhãn 'Chế độ xem:' phải nằm ngay trước cụm nút Tuần / Tháng"
    )

    for removed_text in [
        "Lịch thi Toàn trường: Học kỳ 1",
        "0% Trùng ca SV",
        "Khung thời gian đợt thi:",
        "Đang hiển thị: Tất cả 15 môn",
        "Tuần: Chia theo giờ",
        'id="calendar-view-badge"',
        'id="calendar-current-range"',
    ]:
        assert removed_text not in html, f"web/calendar.html vẫn còn chuỗi cần xóa: {removed_text}"

    for js_marker in [
        "function initExamFullCalendar",
        "function getCalendarViewConfig",
        "function adjustCalendarColumnWidths",
        "function scheduleCalendarLayoutSync",
        "function formatSlotLabelByMode",
        "function renderShiftSlotLabelContent",
        "function renderDayHeaderContent",
        "function renderCustomEventContent",
        "function switchCalendarView",
        "function handleAcademicPeriodChange",
        "function applyCalendarSearchKeyword",
        "function filterCalendarEvents",
        "function resetCalendarFilters",
        "SHIFT_AXIS_ROWS",
        "SHIFT_COMPACT_TIME_RANGES",
        "function mapScheduleApiItemsToEvents",
        "function setCalendarEvents",
        "function loadCalendarScheduleFromApi",
        "hiddenDays: [0]",
        "slotEventOverlap: false",
        "expandRows: false",
        "dayMaxEvents: false",
        'eventDisplay: "block"',
        "timeGridWeek",
        "dayGridMonth",
        "window.FullCalendar",
    ]:
        assert js_marker in js, f"web/js/admin/calendar.js thiếu hàm/cấu hình: {js_marker}"

    assert "SAMPLE_EXAM_EVENTS" not in js, "Đã gỡ dữ liệu mẫu hard-code SAMPLE_EXAM_EVENTS khỏi calendar.js"
    assert "Nghỉ chuyển ca" not in js and "Nghỉ trưa" not in js, "Không được còn các hàng nghỉ giữa ca"
    assert "truncate" not in js, "Tên môn thi dài phải tự động xuống dòng, không dùng truncate (...)"
    assert "innerHTML" not in js, "web/js/admin/calendar.js không được dùng innerHTML để tránh XSS"


def test_calendar_js_runtime_view_switch_and_filters():
    """Chạy kiểm thử runtime bằng Node.js cho chế độ xem Tuần/Tháng, nạp dữ liệu API và bộ lọc tìm kiếm."""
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
  "btn-view-week": { className: "", setAttribute: function(k, v) { this[k] = v; } },
  "btn-view-month": { className: "", setAttribute: function(k, v) { this[k] = v; } },
  "calendar-week-select-group": { classList: makeClassList() },
  "calendar-month-select-group": { classList: makeClassList(["hidden"]) },
  "calendar-view-badge": { textContent: "" },
  "calendar-current-range": { textContent: "" },
  "calendar-search-input": { value: "" },
  "calendar-search-suggestions": { children: [], replaceChildren: function(...nodes) { this.children = nodes; } },
  "calendar-empty-notice": { textContent: "", classList: makeClassList(["hidden"]) },
  "calendar-active-filter-summary": { textContent: "" },
  "admin-fullcalendar": { classList: makeClassList(["is-shift-axis"]), style: { setProperty: () => {} } },
};

let renderedView = null;
let currentEvents = [];

class FakeFullCalendar {
  constructor(el, config) {
    this.el = el;
    this.config = config;
    renderedView = config.initialView;
    currentEvents = [...(config.events || [])];
    this.view = { title: "15 – 20 Thg 12, 2026" };
  }
  render() {}
  gotoDate() {}
  changeView(viewName) {
    renderedView = viewName;
    this.view.title = viewName === "dayGridMonth" ? "Tháng 12 Năm 2026" : "15 – 20 Thg 12, 2026";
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
      children: [],
      appendChild: function(c) { this.children.push(c); },
      addEventListener: () => {},
    }),
    addEventListener: () => {},
  },
  window: {
    FullCalendar: { Calendar: FakeFullCalendar },
  },
};

vm.createContext(sandbox);
vm.runInContext(fs.readFileSync("web/js/admin/calendar.js", "utf8"), sandbox);

// 1. Khởi tạo mặc định: không còn dữ liệu mẫu hard-code (0 sự kiện, hiện thông báo trống)
const cal = sandbox.initExamFullCalendar();
assert.ok(cal);
assert.strictEqual(renderedView, "timeGridWeek");
assert.strictEqual(cal.config.slotMinTime, "01:00:00");
assert.strictEqual(cal.config.slotMaxTime, "05:00:00");
assert.strictEqual(cal.config.slotDuration, "01:00:00");
assert.strictEqual(cal.config.expandRows, false);
assert.strictEqual(cal.config.dayMaxEvents, false);
assert.deepStrictEqual(Array.from(cal.config.hiddenDays), [0]);
assert.strictEqual(elements["btn-view-week"]["aria-pressed"], "true");
assert.strictEqual(currentEvents.length, 0);
assert.strictEqual(elements["calendar-empty-notice"].classList.contains("hidden"), false);

// 2. Nạp dữ liệu từ cấu trúc API GET /api/v1/exams/{id}/schedule (gộp nhiều phòng cùng môn + đủ 4 màu ca + ca ngày thứ 2 stt_ca=5)
const apiScheduleItems = [
  { ma_mon: "IT002", ten_mon: "Cấu trúc Dữ liệu & Giải thuật", stt_ca: 1, ngay_thi: "2026-12-15", gio_bat_dau: "07:30:00", gio_ket_thuc: "09:00:00", ma_phong: "A101", so_luong_sv: 100 },
  { ma_mon: "IT002", ten_mon: "Cấu trúc Dữ liệu & Giải thuật", stt_ca: 1, ngay_thi: "2026-12-15", gio_bat_dau: "07:30:00", gio_ket_thuc: "09:00:00", ma_phong: "A102", so_luong_sv: 80 },
  { ma_mon: "IT005", ten_mon: "An toàn & Bảo mật Thông tin", stt_ca: 1, ngay_thi: "2026-12-15", gio_bat_dau: "07:30:00", gio_ket_thuc: "09:00:00", ma_phong: "B201", so_luong_sv: 95 },
  { ma_mon: "IT001", ten_mon: "Lý thuyết Đồ thị", stt_ca: 2, ngay_thi: "2026-12-15", gio_bat_dau: "09:30:00", gio_ket_thuc: "11:00:00", ma_phong: "A101", so_luong_sv: 145 },
  { ma_mon: "IT008", ten_mon: "Toán Rời rạc & Tổ hợp", stt_ca: 3, ngay_thi: "2026-12-15", gio_bat_dau: "13:30:00", gio_ket_thuc: "15:00:00", ma_phong: "A101", so_luong_sv: 175 },
  { ma_mon: "IT003", ten_mon: "Hệ Quản trị CSDL PostgreSQL", stt_ca: 4, ngay_thi: "2026-12-15", gio_bat_dau: "15:30:00", gio_ket_thuc: "17:00:00", ma_phong: "B201", so_luong_sv: 132 },
  { ma_mon: "IT009", ten_mon: "Giải tích 1", stt_ca: 5, ngay_thi: "2026-12-16", gio_bat_dau: "07:30:00", gio_ket_thuc: "09:00:00", ma_phong: "A101", so_luong_sv: 190 },
];
const mapped = sandbox.mapScheduleApiItemsToEvents(apiScheduleItems);
assert.strictEqual(mapped.length, 6, "2 phòng của IT002 phải được gộp thành 1 thẻ sự kiện");
assert.deepStrictEqual(Array.from(mapped[0].rooms), ["A101", "A102"]);
assert.strictEqual(mapped[0].so_luong_sv, 180);

sandbox.setCalendarEvents(mapped);
assert.strictEqual(currentEvents.length, 6);
assert.strictEqual(elements["calendar-empty-notice"].classList.contains("hidden"), true);

// Mọi ô môn thi (kể cả ngày có 2 môn và ngày chỉ có 1 môn như IT009 stt_ca=5 -> hàng Ca 1) đều có chiều cao đồng nhất
assert.strictEqual(currentEvents[0].start, "2026-12-15T01:00:00");
assert.strictEqual(currentEvents[0].end, "2026-12-15T01:30:00");
assert.strictEqual(currentEvents[1].start, "2026-12-15T01:30:00");
assert.strictEqual(currentEvents[1].end, "2026-12-15T02:00:00");
const it009 = currentEvents.find((e) => e.extendedProps.ma_mon === "IT009");
assert.strictEqual(it009.start, "2026-12-16T01:00:00");
assert.strictEqual(it009.end, "2026-12-16T01:30:00");

// 3. Chuyển sang chế độ xem Tháng (dayGridMonth) sẽ ẩn ô chọn Tuần và hiện ô chọn Tháng; chuyển lại Tuần thì ngược lại
assert.strictEqual(sandbox.switchCalendarView("dayGridMonth"), "dayGridMonth");
assert.strictEqual(renderedView, "dayGridMonth");
assert.strictEqual(elements["btn-view-month"]["aria-pressed"], "true");
assert.strictEqual(elements["btn-view-week"]["aria-pressed"], "false");
assert.strictEqual(elements["calendar-week-select-group"].classList.contains("hidden"), true);
assert.strictEqual(elements["calendar-month-select-group"].classList.contains("hidden"), false);

assert.strictEqual(sandbox.switchCalendarView("timeGridWeek"), "timeGridWeek");
assert.strictEqual(renderedView, "timeGridWeek");
assert.strictEqual(elements["btn-view-week"]["aria-pressed"], "true");
assert.strictEqual(elements["calendar-week-select-group"].classList.contains("hidden"), false);
assert.strictEqual(elements["calendar-month-select-group"].classList.contains("hidden"), true);

// 4. Kiểm tra ô tìm kiếm & Đặt lại
const shift1Events = sandbox.applyCalendarSearchKeyword("Ca 1");
assert.strictEqual(elements["calendar-search-input"].value, "Ca 1");
assert.strictEqual(shift1Events.length, 3);
assert.strictEqual(currentEvents.length, 3);

const allEvents = sandbox.resetCalendarFilters();
assert.strictEqual(elements["calendar-search-input"].value, "");
assert.strictEqual(allEvents.length, 6);
assert.strictEqual(currentEvents.length, 6);

// 5. Kiểm tra trục Ca 2 dòng căn giữa (Ca X xuống dòng giờ thi) và tiêu đề Thứ + ngày/tháng/năm
assert.strictEqual(
  sandbox.formatSlotLabelByMode(new Date("2026-12-15T01:00:00"), "shift"),
  "Ca 1\n7h30 - 9h00"
);
assert.strictEqual(
  sandbox.formatSlotLabelByMode(new Date("2026-12-15T04:00:00"), "shift"),
  "Ca 4\n15h30 - 17h00"
);
assert.strictEqual(sandbox.formatSlotLabelByMode(null, "shift"), "");

const slotDom = sandbox.renderShiftSlotLabelContent({ date: new Date("2026-12-15T01:00:00") });
assert.ok(slotDom && Array.isArray(slotDom.domNodes) && slotDom.domNodes.length === 1);
assert.ok(slotDom.domNodes[0].className.includes("items-center"));
assert.ok(slotDom.domNodes[0].className.includes("text-center"));
assert.strictEqual(slotDom.domNodes[0].children.length, 2);
assert.strictEqual(slotDom.domNodes[0].children[0].textContent, "Ca 1");
assert.strictEqual(slotDom.domNodes[0].children[1].textContent, "7h30 - 9h00");

const weekHeaderDom = sandbox.renderDayHeaderContent({
  date: new Date("2026-12-14T00:00:00"),
  view: { type: "timeGridWeek" },
});
assert.ok(weekHeaderDom && Array.isArray(weekHeaderDom.domNodes) && weekHeaderDom.domNodes.length === 1);
assert.strictEqual(weekHeaderDom.domNodes[0].children.length, 2);
assert.strictEqual(weekHeaderDom.domNodes[0].children[0].textContent, "Thứ 2");
assert.strictEqual(weekHeaderDom.domNodes[0].children[1].textContent, "14/12/2026");

const monthHeaderDom = sandbox.renderDayHeaderContent({
  date: new Date("2026-12-14T00:00:00"),
  view: { type: "dayGridMonth" },
});
assert.strictEqual(monthHeaderDom.domNodes[0].children.length, 1);
assert.strictEqual(monthHeaderDom.domNodes[0].children[0].textContent, "Thứ 2");

// 6. Kiểm tra đủ 4 màu phân biệt theo ca và DOM thẻ sự kiện
const distinctBgColors = new Set(currentEvents.map((e) => e.backgroundColor));
const distinctBorderColors = new Set(currentEvents.map((e) => e.borderColor));
const distinctTextColors = new Set(currentEvents.map((e) => e.textColor));
assert.strictEqual(distinctBgColors.size, 4, "Phải có đúng 4 màu nền phân biệt cho 4 ca thi");
assert.strictEqual(distinctBorderColors.size, 4, "Phải có đúng 4 màu viền phân biệt cho 4 ca thi");
assert.strictEqual(distinctTextColors.size, 4, "Phải có đúng 4 màu chữ phân biệt cho 4 ca thi");

currentEvents.forEach((ev) => {
  assert.ok(ev.extendedProps.ma_mon && ev.extendedProps.ten_mon, "Sự kiện phải có mã môn và tên môn");
  assert.ok(ev.extendedProps.khung_gio_ca, "Sự kiện phải có thời gian ca thi");
  assert.ok(Array.isArray(ev.extendedProps.rooms) && ev.extendedProps.rooms.length > 0, "Sự kiện phải có danh sách phòng thi");
});

const renderedDom = sandbox.renderCustomEventContent({ event: currentEvents[0] });
assert.ok(renderedDom && Array.isArray(renderedDom.domNodes) && renderedDom.domNodes.length === 1);
const cardNode = renderedDom.domNodes[0];
assert.strictEqual(cardNode.children.length, 3);
assert.ok(cardNode.children[0].textContent.includes("IT002 - Cấu trúc Dữ liệu & Giải thuật"));
assert.strictEqual(cardNode.children[1].textContent, "Ca 1: 7h30 - 9h00");
assert.ok(cardNode.children[2].textContent.includes("Phòng: A101, A102"));
"""
    res = subprocess.run(
        ["node", "-e", script],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"Node runtime calendar test failed:\n{res.stderr or res.stdout}"


def test_caddy_serves_calendar_assets():
    """Nếu container Caddy đang chạy, kiểm tra HTTP 200 OK cho /calendar.html và /js/admin/calendar.js."""
    try:
        for path, marker in [
            ("/calendar.html", 'id="btn-view-week"'),
            ("/js/admin/calendar.js", "scheduleCalendarLayoutSync"),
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
    test_calendar_files_exist()
    test_calendar_html_fullcalendar_cdn_and_views()
    test_calendar_js_runtime_view_switch_and_filters()
    test_caddy_serves_calendar_assets()
    print("ALL CALENDAR FULLCALENDAR UI TESTS PASSED!")
