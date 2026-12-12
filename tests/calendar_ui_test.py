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
        "/css/tailwind.min.css",
        "fullcalendar@6.1.15/index.global.min.js",
        "@fullcalendar/core@6.1.15/locales/vi.global.min.js",
        'data-admin-page="calendar"',
        'id="tab-calendar"',
        'id="admin-fullcalendar-shell"',
        'id="admin-fullcalendar"',
        'id="calendar-search-input"',
        'id="calendar-search-suggestions"',
        'id="calendar-select-exam"',
        'id="calendar-select-year"',
        'id="calendar-select-semester"',
        'id="calendar-week-select-group"',
        'id="calendar-select-week"',
        'id="calendar-day-select-group"',
        'id="calendar-select-day"',
        'id="calendar-month-select-group"',
        'id="calendar-select-month"',
        'id="calendar-loading-banner"',
        'id="calendar-error-banner"',
        'id="btn-retry-calendar"',
        'id="calendar-event-modal"',
        'id="btn-print-calendar"',
        'id="btn-export-calendar-xlsx"',
        'id="btn-export-calendar-csv"',
        "handleExportAdminCalendarSchedule('xlsx')",
        "handleExportAdminCalendarSchedule('csv')",
        "Xuất Excel (.xlsx)",
        "Xuất CSV (.csv)",
        "Kỳ thi",
        "Năm học",
        "Học kỳ",
        "Tuần",
        "Ngày",
        "14/12/2026-20/12/2026",
        "18/01/2027-24/01/2027",
        "Chế độ xem:",
        'id="btn-view-week"',
        'data-calendar-view="timeGridWeek"',
        'id="btn-view-day"',
        'data-calendar-view="timeGridDay"',
        'id="btn-view-month"',
        'data-calendar-view="dayGridMonth"',
        "Ca 1: 6h30 - 9h00",
        "Ca 2: 9h10 - 11h40",
        "Ca 3: 12h30 - 15h00",
        "Ca 4: 15h10 - 17h40",
        ">Lịch thi toàn trường<",
        'src="/js/admin/calendar.js"',
    ]:
        assert required_marker in html, f"web/calendar.html thiếu thành phần bắt buộc: {required_marker}"

    assert html.index("Chế độ xem:") < html.index('id="btn-view-week"'), (
        "Nhãn 'Chế độ xem:' phải nằm ngay trước cụm nút Tuần / Ngày / Tháng"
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
        "function normalizeCalendarViewName",
        "function adjustCalendarColumnWidths",
        "function scheduleCalendarLayoutSync",
        "function formatSlotLabelByMode",
        "function renderShiftSlotLabelContent",
        "function renderDayHeaderContent",
        "function renderCustomEventContent",
        "function switchCalendarView",
        "function handleAcademicPeriodChange",
        "function handleExamSelectionChange",
        "function retryLoadCalendarSchedule",
        "function syncCalendarExamSelect",
        "function syncPeriodSelectorsFromExamAndEvents",
        "function setCalendarLoadingState",
        "function setCalendarErrorState",
        "function openCalendarEventModal",
        "function closeCalendarEventModal",
        "function fetchAllExamScheduleItems",
        "function applyCalendarSearchKeyword",
        "function filterCalendarEvents",
        "function resetCalendarFilters",
        "SHIFT_AXIS_ROWS",
        "SHIFT_COMPACT_TIME_RANGES",
        "function mapScheduleApiItemsToEvents",
        "function setCalendarEvents",
        "function loadCalendarScheduleFromApi",
        "function updateCalendarExportButtons",
        "async function handleExportAdminCalendarSchedule",
        "hiddenDays: [0]",
        "slotEventOverlap: false",
        "expandRows: false",
        "dayMaxEvents: false",
        'eventDisplay: "block"',
        "timeGridWeek",
        "timeGridDay",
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
  "btn-view-day": { className: "", setAttribute: function(k, v) { this[k] = v; } },
  "btn-view-month": { className: "", setAttribute: function(k, v) { this[k] = v; } },
  "btn-export-calendar-xlsx": { disabled: true },
  "btn-export-calendar-csv": { disabled: true },
  "calendar-week-select-group": { classList: makeClassList() },
  "calendar-day-select-group": { classList: makeClassList(["hidden"]) },
  "calendar-month-select-group": { classList: makeClassList(["hidden"]) },
  "calendar-select-exam": { value: "", disabled: false, children: [], replaceChildren: function(...nodes) { this.children = nodes; } },
  "calendar-select-week": { value: "2026-12-15", children: [], replaceChildren: function(...nodes) { this.children = nodes; } },
  "calendar-select-day": { value: "2026-12-15", children: [], replaceChildren: function(...nodes) { this.children = nodes; } },
  "calendar-select-month": { value: "2026-12-15", children: [], replaceChildren: function(...nodes) { this.children = nodes; } },
  "calendar-loading-banner": { classList: makeClassList(["hidden"]) },
  "calendar-loading-text": { textContent: "" },
  "calendar-error-banner": { classList: makeClassList(["hidden"]) },
  "calendar-error-message": { textContent: "" },
  "calendar-event-modal": { classList: makeClassList(["hidden"]), addEventListener: () => {} },
  "calendar-modal-shift-badge": { className: "", textContent: "" },
  "calendar-modal-title": { textContent: "" },
  "calendar-modal-date": { textContent: "" },
  "calendar-modal-time": { textContent: "" },
  "calendar-modal-students": { textContent: "" },
  "calendar-modal-algorithm": { textContent: "" },
  "calendar-modal-rooms": { children: [], replaceChildren: function(...nodes) { this.children = nodes; } },
  "calendar-modal-note": { textContent: "", classList: makeClassList(["hidden"]) },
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
let lastGotoDate = null;

class FakeFullCalendar {
  constructor(el, config) {
    this.el = el;
    this.config = config;
    renderedView = config.initialView;
    currentEvents = [...(config.events || [])];
    this.view = { title: "15 – 20 Thg 12, 2026" };
  }
  render() {}
  gotoDate(d) {
    lastGotoDate = d;
  }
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

let lastCalendarDownload = null;
const sandbox = {
  document: {
    body: {
      appendChild: (node) => { lastCalendarDownload = node; },
    },
    getElementById: (id) => elements[id] || null,
    createElement: (tag) => ({
      tagName: tag,
      className: "",
      textContent: "",
      value: "",
      href: "",
      download: "",
      children: [],
      appendChild: function(c) { this.children.push(c); },
      click: () => {},
      remove: () => {},
      addEventListener: () => {},
    }),
    addEventListener: () => {},
  },
  window: {
    FullCalendar: { Calendar: FakeFullCalendar },
  },
  URLSearchParams,
  Blob: class MockBlob {
    constructor(parts, opts) {
      this.parts = parts;
      this.opts = opts;
    }
  },
  URL: {
    createObjectURL: () => "blob:mock-calendar-url",
    revokeObjectURL: () => {},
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
  { ma_mon: "COMP1016", ten_mon: "Cấu trúc Dữ liệu & Giải thuật", stt_ca: 1, ngay_thi: "2026-12-15", gio_bat_dau: "07:30:00", gio_ket_thuc: "09:00:00", ma_phong: "A101", so_luong_sv: 100 },
  { ma_mon: "COMP1016", ten_mon: "Cấu trúc Dữ liệu & Giải thuật", stt_ca: 1, ngay_thi: "2026-12-15", gio_bat_dau: "07:30:00", gio_ket_thuc: "09:00:00", ma_phong: "A102", so_luong_sv: 80 },
  { ma_mon: "COMP1015", ten_mon: "An toàn & Bảo mật Thông tin", stt_ca: 1, ngay_thi: "2026-12-15", gio_bat_dau: "07:30:00", gio_ket_thuc: "09:00:00", ma_phong: "B201", so_luong_sv: 95 },
  { ma_mon: "COMP1701", ten_mon: "Lý thuyết Đồ thị", stt_ca: 2, ngay_thi: "2026-12-15", gio_bat_dau: "09:30:00", gio_ket_thuc: "11:00:00", ma_phong: "A101", so_luong_sv: 145 },
  { ma_mon: "COMP1011", ten_mon: "Toán Rời rạc & Tổ hợp", stt_ca: 3, ngay_thi: "2026-12-15", gio_bat_dau: "13:30:00", gio_ket_thuc: "15:00:00", ma_phong: "A101", so_luong_sv: 175 },
  { ma_mon: "COMP1018", ten_mon: "Hệ Quản trị CSDL PostgreSQL", stt_ca: 4, ngay_thi: "2026-12-15", gio_bat_dau: "15:30:00", gio_ket_thuc: "17:00:00", ma_phong: "B201", so_luong_sv: 132 },
  { ma_mon: "COMP1010", ten_mon: "Giải tích 1", stt_ca: 5, ngay_thi: "2026-12-16", gio_bat_dau: "07:30:00", gio_ket_thuc: "09:00:00", ma_phong: "A101", so_luong_sv: 190 },
];
const mapped = sandbox.mapScheduleApiItemsToEvents(apiScheduleItems);
assert.strictEqual(mapped.length, 6, "2 phòng của COMP1016 phải được gộp thành 1 thẻ sự kiện");
assert.deepStrictEqual(Array.from(mapped[0].rooms), ["A101", "A102"]);
assert.strictEqual(mapped[0].so_luong_sv, 180);

sandbox.setCalendarEvents(mapped);
assert.strictEqual(currentEvents.length, 6);
assert.strictEqual(elements["calendar-empty-notice"].classList.contains("hidden"), true);

// Mọi ô môn thi (kể cả ngày có 2 môn và ngày chỉ có 1 môn như COMP1010 stt_ca=5 -> hàng Ca 1) đều có chiều cao đồng nhất
assert.strictEqual(currentEvents[0].start, "2026-12-15T01:00:00");
assert.strictEqual(currentEvents[0].end, "2026-12-15T01:30:00");
assert.strictEqual(currentEvents[1].start, "2026-12-15T01:30:00");
assert.strictEqual(currentEvents[1].end, "2026-12-15T02:00:00");
const comp1010 = currentEvents.find((e) => e.extendedProps.ma_mon === "COMP1010");
assert.strictEqual(comp1010.start, "2026-12-16T01:00:00");
assert.strictEqual(comp1010.end, "2026-12-16T01:30:00");

// 3. Chuyển sang chế độ xem Ngày (timeGridDay), Tháng (dayGridMonth) và quay lại Tuần (timeGridWeek)
assert.strictEqual(sandbox.switchCalendarView("timeGridDay"), "timeGridDay");
assert.strictEqual(renderedView, "timeGridDay");
assert.strictEqual(elements["btn-view-day"]["aria-pressed"], "true");
assert.strictEqual(elements["btn-view-week"]["aria-pressed"], "false");
assert.strictEqual(elements["btn-view-month"]["aria-pressed"], "false");
assert.strictEqual(elements["calendar-day-select-group"].classList.contains("hidden"), false);
assert.strictEqual(elements["calendar-week-select-group"].classList.contains("hidden"), true);
assert.strictEqual(elements["calendar-month-select-group"].classList.contains("hidden"), true);

assert.strictEqual(sandbox.switchCalendarView("dayGridMonth"), "dayGridMonth");
assert.strictEqual(renderedView, "dayGridMonth");
assert.strictEqual(elements["btn-view-month"]["aria-pressed"], "true");
assert.strictEqual(elements["btn-view-week"]["aria-pressed"], "false");
assert.strictEqual(elements["btn-view-day"]["aria-pressed"], "false");
assert.strictEqual(elements["calendar-week-select-group"].classList.contains("hidden"), true);
assert.strictEqual(elements["calendar-day-select-group"].classList.contains("hidden"), true);
assert.strictEqual(elements["calendar-month-select-group"].classList.contains("hidden"), false);

assert.strictEqual(sandbox.switchCalendarView("timeGridWeek"), "timeGridWeek");
assert.strictEqual(renderedView, "timeGridWeek");
assert.strictEqual(elements["btn-view-week"]["aria-pressed"], "true");
assert.strictEqual(elements["calendar-week-select-group"].classList.contains("hidden"), false);
assert.strictEqual(elements["calendar-day-select-group"].classList.contains("hidden"), true);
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
  "Ca 1\n6h30 - 9h00"
);
assert.strictEqual(
  sandbox.formatSlotLabelByMode(new Date("2026-12-15T04:00:00"), "shift"),
  "Ca 4\n15h10 - 17h40"
);
assert.strictEqual(sandbox.formatSlotLabelByMode(null, "shift"), "");

const slotDom = sandbox.renderShiftSlotLabelContent({ date: new Date("2026-12-15T01:00:00") });
assert.ok(slotDom && Array.isArray(slotDom.domNodes) && slotDom.domNodes.length === 1);
assert.ok(slotDom.domNodes[0].className.includes("items-center"));
assert.ok(slotDom.domNodes[0].className.includes("text-center"));
assert.strictEqual(slotDom.domNodes[0].children.length, 2);
assert.strictEqual(slotDom.domNodes[0].children[0].textContent, "Ca 1");
assert.strictEqual(slotDom.domNodes[0].children[1].textContent, "6h30 - 9h00");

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
assert.ok(cardNode.children[0].textContent.includes("COMP1016 - Cấu trúc Dữ liệu & Giải thuật"));
assert.strictEqual(cardNode.children[1].textContent, "Ca 1: 7h30 - 9h00");
assert.ok(cardNode.children[2].textContent.includes("Phòng: A101, A102"));

// 7. Kiểm tra luồng nối API thật (GET /ky-thi & GET /exams/{id}/schedule), chọn kỳ thi, modal chi tiết & xử lý lỗi
(async () => {
  const apiCalls = [];
  let failNext = false;

  const apiCallDetails = [];
  sandbox.getAccessToken = () => "fake-admin-jwt";
  sandbox.getCurrentUser = () => ({ vai_tro: "admin", ten_dang_nhap: "admin" });
  sandbox.apiFetch = async (path, opts = {}) => {
    apiCalls.push(path);
    apiCallDetails.push({ path, opts });
    if (failNext) {
      failNext = false;
      throw new Error("Lỗi kết nối máy chủ 500");
    }
    if (path.startsWith("/exams/2/export/lich_thi")) {
      const isCsv = path.includes("format=csv");
      return {
        headers: {
          get: (name) =>
            String(name).toLowerCase() === "content-disposition"
              ? `attachment; filename="lich_thi_KT_HK1_all.${isCsv ? "csv" : "xlsx"}"`
              : "",
        },
        blob: async () => new sandbox.Blob([isCsv ? "\uFEFFSTT\r\n" : "PK\x03\x04"]),
      };
    }
    if (path === "/ky-thi") {
      return [
        { id: 1, ma_ky_thi: "KT_NEW", ten_ky_thi: "Kỳ thi Mới", ngay_bat_dau: "2027-01-18", ngay_ket_thuc: "2027-01-20", trang_thai: "khoi_tao" },
        { id: 2, ma_ky_thi: "KT_HK1", ten_ky_thi: "Cuối kỳ HK1", ngay_bat_dau: "2026-12-15", ngay_ket_thuc: "2026-12-17", trang_thai: "da_xep_lich" },
      ];
    }
    if (path.startsWith("/exams/2/schedule")) {
      return {
        ky_thi_id: 2,
        ma_ky_thi: "KT_HK1",
        ten_ky_thi: "Cuối kỳ HK1",
        trang_thai: "da_xep_lich",
        total_items: 2,
        items: [
          {
            lich_thi_id: 101, ca_thi_id: 10, stt_ca: 1, ngay_thi: "2026-12-15",
            gio_bat_dau: "07:30:00", gio_ket_thuc: "09:00:00", thuat_toan: "dsatur",
            mon_hoc_id: 1, ma_mon: "COMP1016", ten_mon: "Cấu trúc Dữ liệu", thoi_luong_phut: 90,
            phong_thi_id: 1, ma_phong: "A101", ten_phong: "Phòng A101", toa_nha: "A", suc_chua: 120, so_luong_sv: 100, ghi_chu: "Phòng chính",
          },
          {
            lich_thi_id: 102, ca_thi_id: 10, stt_ca: 1, ngay_thi: "2026-12-15",
            gio_bat_dau: "07:30:00", gio_ket_thuc: "09:00:00", thuat_toan: "dsatur",
            mon_hoc_id: 1, ma_mon: "COMP1016", ten_mon: "Cấu trúc Dữ liệu", thoi_luong_phut: 90,
            phong_thi_id: 2, ma_phong: "A102", ten_phong: "Phòng A102", toa_nha: "A", suc_chua: 100, so_luong_sv: 80, ghi_chu: null,
          },
        ],
      };
    }
    if (path.startsWith("/exams/1/schedule")) {
      return { ky_thi_id: 1, ma_ky_thi: "KT_NEW", ten_ky_thi: "Kỳ thi Mới", trang_thai: "khoi_tao", total_items: 0, items: [] };
    }
    return [];
  };

  // Trước khi nạp từ API, chưa có activeCalendarExamId nên nút xuất phải bị vô hiệu hóa
  assert.strictEqual(elements["btn-export-calendar-xlsx"].disabled, true);
  assert.strictEqual(elements["btn-export-calendar-csv"].disabled, true);

  const loaded = await sandbox.loadCalendarScheduleFromApi();
  assert.strictEqual(loaded.length, 1, "Phải tự động ưu tiên kỳ thi đã xếp lịch (id=2) và gộp 2 phòng thành 1 sự kiện");
  assert.strictEqual(elements["calendar-select-exam"].value, "2");
  assert.strictEqual(elements["calendar-select-exam"].children.length, 2);
  assert.strictEqual(lastGotoDate, "2026-12-15");
  assert.strictEqual(elements["calendar-select-day"].children.length, 3);
  assert.strictEqual(elements["calendar-loading-banner"].classList.contains("hidden"), true);
  assert.strictEqual(elements["calendar-error-banner"].classList.contains("hidden"), true);
  assert.strictEqual(elements["btn-export-calendar-xlsx"].disabled, false);
  assert.strictEqual(elements["btn-export-calendar-csv"].disabled, false);

  // 8. Xuất Excel (.xlsx) và Xuất CSV (.csv) kèm từ khóa tìm kiếm q
  lastCalendarDownload = null;
  elements["calendar-search-input"].value = "";
  const xlsxExportOk = await sandbox.handleExportAdminCalendarSchedule("xlsx");
  assert.strictEqual(xlsxExportOk, true);
  const lastXlsxCall = apiCallDetails[apiCallDetails.length - 1];
  assert.strictEqual(lastXlsxCall.path, "/exams/2/export/lich_thi?format=xlsx");
  assert.strictEqual(lastXlsxCall.opts.method, "GET");
  assert.strictEqual(lastXlsxCall.opts.parseJson, false);
  assert.strictEqual(lastXlsxCall.opts.headers.Accept, "*/*");
  assert.strictEqual(lastCalendarDownload.download, "lich_thi_KT_HK1_all.xlsx");

  lastCalendarDownload = null;
  elements["calendar-search-input"].value = "COMP1016";
  const csvExportOk = await sandbox.handleExportAdminCalendarSchedule("csv");
  assert.strictEqual(csvExportOk, true);
  const lastCsvCall = apiCallDetails[apiCallDetails.length - 1];
  assert.strictEqual(lastCsvCall.path, "/exams/2/export/lich_thi?format=csv&q=COMP1016");
  assert.strictEqual(lastCalendarDownload.download, "lich_thi_KT_HK1_all.csv");
  elements["calendar-search-input"].value = "";

  // Mô phỏng lỗi API khi xuất lịch thi
  failNext = true;
  const failedExportOk = await sandbox.handleExportAdminCalendarSchedule("xlsx");
  assert.strictEqual(failedExportOk, false);
  assert.strictEqual(elements["calendar-error-banner"].classList.contains("hidden"), false);
  assert.ok(elements["calendar-error-message"].textContent.includes("500"));
  assert.strictEqual(elements["btn-export-calendar-xlsx"].disabled, false);
  assert.strictEqual(elements["btn-export-calendar-csv"].disabled, false);

  // Mở modal chi tiết ca thi
  assert.strictEqual(sandbox.openCalendarEventModal(currentEvents[0]), true);
  assert.strictEqual(elements["calendar-event-modal"].classList.contains("hidden"), false);
  assert.ok(elements["calendar-modal-title"].textContent.includes("COMP1016"));
  assert.strictEqual(elements["calendar-modal-students"].textContent, "180 sinh viên");
  assert.strictEqual(elements["calendar-modal-algorithm"].textContent, "DSATUR");
  assert.strictEqual(elements["calendar-modal-rooms"].children.length, 2);
  assert.ok(elements["calendar-modal-note"].textContent.includes("Phòng chính"));
  assert.strictEqual(sandbox.closeCalendarEventModal(), true);
  assert.strictEqual(elements["calendar-event-modal"].classList.contains("hidden"), true);

  // Đổi sang kỳ thi chưa xếp lịch (id=1) -> nút xuất bị disable và không gọi API
  elements["calendar-select-exam"].value = "1";
  const emptyLoaded = await sandbox.handleExamSelectionChange();
  assert.strictEqual(emptyLoaded.length, 0);
  assert.strictEqual(elements["calendar-empty-notice"].classList.contains("hidden"), false);
  assert.ok(elements["calendar-empty-notice"].textContent.includes("Kỳ thi Mới"));
  assert.strictEqual(elements["btn-export-calendar-xlsx"].disabled, true);
  assert.strictEqual(elements["btn-export-calendar-csv"].disabled, true);
  const callsBeforeEmptyExport = apiCalls.length;
  assert.strictEqual(await sandbox.handleExportAdminCalendarSchedule("xlsx"), false);
  assert.strictEqual(apiCalls.length, callsBeforeEmptyExport);

  // Mô phỏng lỗi API và bấm Thử lại
  failNext = true;
  await sandbox.loadCalendarScheduleFromApi(2);
  assert.strictEqual(elements["calendar-error-banner"].classList.contains("hidden"), false);
  assert.ok(elements["calendar-error-message"].textContent.includes("500"));
  assert.strictEqual(elements["calendar-loading-banner"].classList.contains("hidden"), true);

  const recovered = await sandbox.retryLoadCalendarSchedule();
  assert.strictEqual(recovered.length, 1);
  assert.strictEqual(elements["calendar-error-banner"].classList.contains("hidden"), true);
  assert.strictEqual(elements["btn-export-calendar-xlsx"].disabled, false);
  assert.strictEqual(elements["btn-export-calendar-csv"].disabled, false);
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
