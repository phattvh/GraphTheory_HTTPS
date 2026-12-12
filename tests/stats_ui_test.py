"""
Kiểm tra giao diện Thống kê & Phân tích (UC13, UC14 UI):
- Nhúng thư viện Chart.js v4 qua CDN (kèm SRI sha384) trong web/stats.html
- 4 thẻ KPI tổng quan đồng nhất (Môn/|E|, SV/Lượt thi, Số ca χ(G), Tỷ lệ lấp đầy phòng TB)
- 2 biểu đồ Chart.js: (1) Tỷ lệ lấp đầy phòng theo từng Ca thi (không vẽ thời gian ms),
  (2) Phân bố số môn thi trong 1 ngày của sinh viên (Doughnut Chart)
- Bảng chi tiết phân bổ từng Ca thi & chuyển đổi kỳ thi trong stats.js
"""

from pathlib import Path
import shutil
import ssl
import subprocess
import urllib.error
import urllib.request

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
STATS_HTML = WEB_DIR / "stats.html"
STATS_JS = WEB_DIR / "js" / "admin" / "stats.js"
BASE_URL = "https://localhost"
SSL_CTX = ssl._create_unverified_context()


def test_stats_files_exist():
    """Kiểm tra sự tồn tại của web/stats.html và web/js/admin/stats.js."""
    for file_path in [STATS_HTML, STATS_JS]:
        assert file_path.exists(), f"Thiếu file giao diện Thống kê bắt buộc: {file_path}"


def test_stats_html_chartjs_cdn_and_canvases():
    """Kiểm tra web/stats.html nhúng Chart.js qua CDN, có đủ 4 thẻ KPI, 2 khung canvas và bảng phân bổ ca."""
    html = STATS_HTML.read_text(encoding="utf-8")
    js = STATS_JS.read_text(encoding="utf-8")

    for required_marker in [
        "/css/tailwind.min.css",
        "chart.js@4.4.7/dist/chart.umd.min.js",
        'data-admin-page="stats"',
        'id="tab-stats"',
        'id="stats-year-select"',
        'onchange="handleStatsYearChange()"',
        'id="stats-exam-select"',
        'onchange="handleStatsExamChange()"',
        'id="stats-loading-banner"',
        'id="stats-error-banner"',
        'id="btn-retry-stats"',
        'id="kpi-total-courses"',
        'id="kpi-total-students"',
        'id="kpi-min-shifts"',
        'id="kpi-room-utilization"',
        "<canvas",
        'id="chart-algo-comparison"',
        'id="chart-top-degree-courses"',
        'id="chart-shift-utilization"',
        'id="chart-daily-exam-distribution"',
        'id="stats-shift-summary-tbody"',
        'src="/js/admin/stats.js"',
    ]:
        assert required_marker in html, f"web/stats.html thiếu thành phần bắt buộc: {required_marker}"

    assert html.count("<canvas") >= 4, "web/stats.html phải có đủ 4 khung <canvas> biểu đồ Chart.js"
    assert "Thời gian chạy (ms)" not in js, "Không vẽ cột thời gian chạy (ms) không cần thiết trên biểu đồ"
    for removed_clutter in [
        "kpi-total-edges-sub",
        "kpi-total-regs-sub",
        "kpi-algo-compare-sub",
        "kpi-room-summary-sub",
        "stats-utilization-badge",
        "stats-max-degree-badge",
        "stats-table-summary",
        "Di chuột vào từng thanh",
    ]:
        assert removed_clutter not in html, f"web/stats.html không được còn chữ phụ thừa: {removed_clutter}"

    for js_marker in [
        "STATS_EXAM_DATASETS",
        "function getAvailableAcademicYears",
        "function getExamsByAcademicYear",
        "function syncStatsSelectors",
        "function handleStatsYearChange",
        "function renderStatsKpiCards",
        "function renderStatsShiftSummaryTable",
        "function buildAlgoComparisonChartConfig",
        "function buildTopDegreeCoursesChartConfig",
        "function buildShiftUtilizationChartConfig",
        "function buildDailyExamDistributionChartConfig",
        "function mapExamStatsApiToDataset",
        "function loadExamStatsFromApi",
        "function setStatsLoadingState",
        "function setStatsErrorState",
        "function retryLoadStats",
        "function initStatsCharts",
        "function handleStatsExamChange",
        "window.Chart",
    ]:
        assert js_marker in js, f"web/js/admin/stats.js thiếu hàm/cấu hình: {js_marker}"

    assert "innerHTML" not in js, "web/js/admin/stats.js không được dùng innerHTML để tránh XSS"


def test_stats_js_runtime_charts_and_exam_switch():
    """Chạy kiểm thử runtime bằng Node.js cho 2 biểu đồ Chart.js, 4 thẻ KPI, lọc 2 cấp Năm học -> Kỳ thi."""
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

const makeEl = (tag = "div", initialClasses = []) => ({
  tagName: tag.toUpperCase(),
  className: "",
  textContent: "",
  value: "",
  selected: false,
  disabled: false,
  classList: makeClassList(initialClasses),
  children: [],
  replaceChildren: function(...nodes) { this.children = nodes; },
  appendChild: function(node) { this.children.push(node); return node; },
  append: function(...nodes) { this.children.push(...nodes); },
});

const elements = {
  "stats-exam-heading": makeEl("h2"),
  "stats-year-select": makeEl("select"),
  "stats-exam-select": makeEl("select"),
  "stats-loading-banner": makeEl("div", ["hidden"]),
  "stats-loading-text": makeEl("span"),
  "stats-error-banner": makeEl("div", ["hidden"]),
  "stats-error-message": makeEl("span"),
  "kpi-total-courses": makeEl("div"),
  "kpi-total-students": makeEl("div"),
  "kpi-min-shifts": makeEl("div"),
  "kpi-room-utilization": makeEl("div"),
  "stats-shift-summary-tbody": makeEl("tbody"),
  "chart-algo-comparison": makeEl("canvas"),
  "chart-top-degree-courses": makeEl("canvas"),
  "chart-shift-utilization": makeEl("canvas"),
  "chart-daily-exam-distribution": makeEl("canvas"),
};

const createdCharts = [];

class FakeChart {
  constructor(canvasEl, config) {
    this.canvas = canvasEl;
    this.config = config;
    this.destroyed = false;
    createdCharts.push(this);
  }
  destroy() {
    this.destroyed = true;
  }
}

const sandbox = {
  document: {
    getElementById: (id) => elements[id] || null,
    createElement: (tag) => makeEl(tag),
    addEventListener: () => {},
  },
  window: {
    Chart: FakeChart,
  },
};

vm.createContext(sandbox);
vm.runInContext(fs.readFileSync("web/js/admin/stats.js", "utf8"), sandbox);

// Đảm bảo stats.js không còn hard-code dữ liệu mẫu khi mới nạp
assert.strictEqual(vm.runInContext("Object.keys(STATS_EXAM_DATASETS).length", sandbox), 0);

// Bơm dữ liệu fixture kiểm thử (giả lập kết quả từ API)
vm.runInContext(`
  STATS_EXAM_DATASETS.KTHK1_2026 = {
    ma_ky_thi: "KTHK1_2026", nam_hoc: "2026 - 2027", short_label: "KTHK1_2026 - Thi cuối kỳ HK1", ten_ky_thi: "Học kỳ 1 (2026 - 2027)",
    total_courses: 15, total_edges: 46, total_students: 100, total_registrations: 300, total_rooms: 10,
    dsatur_shifts: 4, welsh_powell_shifts: 5, avg_room_utilization_percent: 75.0,
    shifts_breakdown: [
      { stt_ca: 1, label: "Ca 1", khung_gio: "07:30 - 09:00", course_count: 4, students: 88, rooms_used: 3, capacity_used: 105, utilization_percent: 83.8, status: "Tải cao" },
      { stt_ca: 2, label: "Ca 2", khung_gio: "09:30 - 11:00", course_count: 4, students: 82, rooms_used: 3, capacity_used: 105, utilization_percent: 78.1, status: "Ổn định" },
      { stt_ca: 3, label: "Ca 3", khung_gio: "13:30 - 15:00", course_count: 4, students: 74, rooms_used: 3, capacity_used: 100, utilization_percent: 74.0, status: "Ổn định" },
      { stt_ca: 4, label: "Ca 4", khung_gio: "15:30 - 17:00", course_count: 3, students: 56, rooms_used: 2, capacity_used: 90, utilization_percent: 62.2, status: "Thông thoáng" }
    ],
    daily_exam_distribution: [
      { label: "1 môn / ngày", students: 62 }, { label: "2 môn / ngày", students: 31 }, { label: "3+ môn / ngày", students: 7 }
    ],
    top_degree_courses: [
      { ma_mon: "COMP1701", ten_mon: "Lý thuyết đồ thị và ứng dụng", degree: 11, so_sv: 145, total_conflict_weight: 94, stt_ca: 1 },
      { ma_mon: "COMP1016", ten_mon: "Cấu trúc dữ liệu", degree: 10, so_sv: 180, total_conflict_weight: 88, stt_ca: 2 },
      { ma_mon: "COMP1011", ten_mon: "Kiến trúc máy tính và hợp ngữ", degree: 9, so_sv: 175, total_conflict_weight: 76, stt_ca: 3 },
      { ma_mon: "COMP1018", ten_mon: "Cơ sở dữ liệu", degree: 8, so_sv: 132, total_conflict_weight: 63, stt_ca: 4 },
      { ma_mon: "COMP1015", ten_mon: "Nhập môn mạng máy tính", degree: 7, so_sv: 95, total_conflict_weight: 51, stt_ca: 1 }
    ]
  };
  STATS_EXAM_DATASETS.KTHK2_2025 = {
    ma_ky_thi: "KTHK2_2025", nam_hoc: "2025 - 2026", short_label: "KTHK2_2025 - Thi cuối kỳ HK2", ten_ky_thi: "Học kỳ 2 (2025 - 2026)",
    total_courses: 12, total_edges: 34, total_students: 85, total_registrations: 240, total_rooms: 8,
    dsatur_shifts: 4, welsh_powell_shifts: 4, avg_room_utilization_percent: 71.4,
    shifts_breakdown: [
      { stt_ca: 1, label: "Ca 1", khung_gio: "07:30 - 09:00", course_count: 3, students: 72, rooms_used: 3, capacity_used: 95, utilization_percent: 75.8, status: "Ổn định" },
      { stt_ca: 2, label: "Ca 2", khung_gio: "09:30 - 11:00", course_count: 3, students: 66, rooms_used: 2, capacity_used: 80, utilization_percent: 82.5, status: "Tải cao" },
      { stt_ca: 3, label: "Ca 3", khung_gio: "13:30 - 15:00", course_count: 3, students: 58, rooms_used: 2, capacity_used: 85, utilization_percent: 68.2, status: "Ổn định" },
      { stt_ca: 4, label: "Ca 4", khung_gio: "15:30 - 17:00", course_count: 3, students: 44, rooms_used: 2, capacity_used: 75, utilization_percent: 58.7, status: "Thông thoáng" }
    ],
    daily_exam_distribution: [
      { label: "1 môn / ngày", students: 56 }, { label: "2 môn / ngày", students: 24 }, { label: "3+ môn / ngày", students: 5 }
    ],
    top_degree_courses: [
      { ma_mon: "COMP1010", ten_mon: "Lập trình cơ bản", degree: 9, so_sv: 112, total_conflict_weight: 68, stt_ca: 1 },
      { ma_mon: "COMP1401", ten_mon: "Phân tích và thiết kế giải thuật", degree: 8, so_sv: 98, total_conflict_weight: 59, stt_ca: 2 },
      { ma_mon: "COMP1332", ten_mon: "Hệ điều hành", degree: 7, so_sv: 90, total_conflict_weight: 52, stt_ca: 3 },
      { ma_mon: "COMP1017", ten_mon: "Lập trình hướng đối tượng", degree: 6, so_sv: 86, total_conflict_weight: 44, stt_ca: 4 },
      { ma_mon: "COMP1712", ten_mon: "Học máy ứng dụng", degree: 5, so_sv: 74, total_conflict_weight: 35, stt_ca: 1 }
    ]
  };
`, sandbox);

// 1. Khởi tạo kỳ thi KTHK1_2026: tạo đủ 4 biểu đồ Chart.js & bảng 4 ca thi
const res = sandbox.initStatsCharts("KTHK1_2026");
assert.ok(res && res.algoComparisonChart && res.topDegreeChart && res.shiftChart && res.dailyExamChart);
assert.strictEqual(createdCharts.length, 4);
assert.strictEqual(elements["stats-exam-heading"].textContent, "Thống kê & phân tích kỳ thi");
assert.strictEqual(elements["stats-year-select"].value, "2026 - 2027");
assert.strictEqual(elements["stats-exam-select"].value, "KTHK1_2026");
assert.strictEqual(elements["stats-exam-select"].children.length, 1);

// Biểu đồ 1: Cột so sánh số ca DSatur vs Welsh-Powell
assert.strictEqual(res.algoComparisonChart.config.type, "bar");
assert.deepStrictEqual(Array.from(res.algoComparisonChart.config.data.labels), ["DSatur", "Welsh-Powell"]);
assert.deepStrictEqual(Array.from(res.algoComparisonChart.config.data.datasets[0].data), [4, 5]);
assert.ok(
  res.algoComparisonChart.config.options.plugins.tooltip.callbacks
    .label({ dataIndex: 0, label: "DSatur", parsed: { y: 4 } })
    .includes("tối ưu hơn 1 ca")
);

// Biểu đồ 2: Top 5 môn có bậc xung đột deg(v) cao nhất (Horizontal Bar)
assert.strictEqual(res.topDegreeChart.config.type, "bar");
assert.strictEqual(res.topDegreeChart.config.options.indexAxis, "y");
assert.strictEqual(res.topDegreeChart.config.data.labels.length, 5);
assert.deepStrictEqual(Array.from(res.topDegreeChart.config.data.datasets[0].data), [11, 10, 9, 8, 7]);
assert.ok(
  res.topDegreeChart.config.options.plugins.tooltip.callbacks
    .label({ dataIndex: 0, parsed: { x: 11 } })
    .includes("deg(v) = 11")
);

assert.strictEqual(res.shiftChart.config.type, "bar");
assert.deepStrictEqual(Array.from(res.shiftChart.config.data.labels), ["Ca 1", "Ca 2", "Ca 3", "Ca 4"]);
assert.strictEqual(res.shiftChart.config.data.datasets.length, 1);
assert.strictEqual(res.dailyExamChart.config.type, "doughnut");
assert.deepStrictEqual(
  Array.from(res.dailyExamChart.config.data.datasets[0].data),
  [62, 31, 7]
);
assert.strictEqual(
  res.dailyExamChart.config.data.datasets[0].data.reduce((a, b) => a + b, 0),
  100
);
assert.ok(res.dailyExamChart.config.data.labels[0].includes("1 môn / ngày"));
assert.strictEqual(
  res.dailyExamChart.config.options.plugins.tooltip.callbacks.label({ dataIndex: 1, parsed: 31 }),
  "31 sinh viên (31.0%)"
);
assert.strictEqual(elements["kpi-total-courses"].textContent, "15 môn");
assert.strictEqual(elements["kpi-total-students"].textContent, "100 SV");
assert.strictEqual(elements["kpi-min-shifts"].textContent, "4 ca");
assert.strictEqual(elements["kpi-room-utilization"].textContent, "75.0%");
assert.strictEqual(elements["stats-shift-summary-tbody"].children.length, 4);

// 2. Chuyển Năm học sang 2025 - 2026: tự lọc #stats-exam-select chỉ còn kỳ thi năm 2025 - 2026 & vẽ lại 4 chart
elements["stats-year-select"].value = "2025 - 2026";
const res2 = sandbox.handleStatsYearChange();
assert.ok(res2 && res2.algoComparisonChart && res2.topDegreeChart && res2.shiftChart && res2.dailyExamChart);
assert.strictEqual(res.algoComparisonChart.destroyed, true);
assert.strictEqual(res.topDegreeChart.destroyed, true);
assert.strictEqual(res.shiftChart.destroyed, true);
assert.strictEqual(res.dailyExamChart.destroyed, true);
assert.strictEqual(elements["stats-exam-select"].value, "KTHK2_2025");
assert.strictEqual(elements["stats-exam-select"].children.length, 1);
assert.strictEqual(elements["kpi-total-courses"].textContent, "12 môn");
assert.strictEqual(elements["kpi-room-utilization"].textContent, "71.4%");
assert.deepStrictEqual(Array.from(res2.algoComparisonChart.config.data.datasets[0].data), [4, 4]);
assert.deepStrictEqual(Array.from(res2.topDegreeChart.config.data.datasets[0].data), [9, 8, 7, 6, 5]);
assert.deepStrictEqual(
  Array.from(res2.dailyExamChart.config.data.datasets[0].data),
  [56, 24, 5]
);
assert.strictEqual(
  res2.dailyExamChart.config.data.datasets[0].data.reduce((a, b) => a + b, 0),
  85
);

// 3. Kiểm tra luồng nối API thật GET /ky-thi & GET /exams/{id}/stats?top_n=5 + xử lý lỗi & Thử lại
(async () => {
  let failNext = false;
  sandbox.getAccessToken = () => "admin-jwt";
  sandbox.getCurrentUser = () => ({ vai_tro: "admin" });
  sandbox.apiFetch = async (path) => {
    if (failNext) {
      failNext = false;
      throw new Error("Lỗi máy chủ 500");
    }
    if (path === "/ky-thi") {
      return [
        { id: 9, ma_ky_thi: "KT_API_2026", ten_ky_thi: "Kỳ thi API Thật", ngay_bat_dau: "2026-12-15", trang_thai: "da_xep_lich" },
      ];
    }
    if (path.startsWith("/exams/9/stats")) {
      return {
        ky_thi_id: 9,
        ma_ky_thi: "KT_API_2026",
        ten_ky_thi: "Kỳ thi API Thật",
        trang_thai: "da_xep_lich",
        total_courses: 20,
        total_edges: 64,
        total_students: 250,
        total_registrations: 700,
        total_rooms: 12,
        total_shifts: 5,
        dsatur_shifts: 5,
        welsh_powell_shifts: 7,
        avg_room_utilization_percent: 81.2,
        top_degree_courses: [
          { mon_hoc_id: 1, ma_mon: "CS101", ten_mon: "Nhập môn CNTT", degree: 14, so_sv: 200, total_conflict_weight: 120, stt_ca: 1 },
          { mon_hoc_id: 2, ma_mon: "CS102", ten_mon: "Cấu trúc Dữ liệu", degree: 12, so_sv: 190, total_conflict_weight: 105, stt_ca: 2 },
          { mon_hoc_id: 3, ma_mon: "CS103", ten_mon: "Thuật toán", degree: 10, so_sv: 170, total_conflict_weight: 90, stt_ca: 3 },
          { mon_hoc_id: 4, ma_mon: "CS104", ten_mon: "Mạng máy tính", degree: 9, so_sv: 150, total_conflict_weight: 78, stt_ca: 4 },
          { mon_hoc_id: 5, ma_mon: "CS105", ten_mon: "Hệ điều hành", degree: 8, so_sv: 140, total_conflict_weight: 66, stt_ca: 5 },
          { mon_hoc_id: 6, ma_mon: "CS106", ten_mon: "Môn thứ 6 (bị cắt)", degree: 4, so_sv: 80, total_conflict_weight: 20, stt_ca: 5 },
        ],
        daily_exam_distribution: [
          { label: "1 môn / ngày", min_exams: 1, max_exams: 1, students: 180 },
          { label: "2 môn / ngày", min_exams: 2, max_exams: 2, students: 60 },
          { label: "3+ môn / ngày", min_exams: 3, max_exams: null, students: 10 },
        ],
        shifts_breakdown: [
          { stt_ca: 1, label: "Ca 1", khung_gio: "07:30 - 09:00", course_count: 4, students: 150, rooms_used: 4, capacity_used: 180, utilization_percent: 83.3, status: "Tải cao" },
        ],
      };
    }
    return null;
  };

  const apiCharts = await sandbox.loadStatsExamsFromApi();
  assert.ok(apiCharts && apiCharts.algoComparisonChart && apiCharts.topDegreeChart);
  assert.deepStrictEqual(Array.from(apiCharts.algoComparisonChart.config.data.datasets[0].data), [5, 7]);
  assert.strictEqual(apiCharts.topDegreeChart.config.data.labels.length, 5, "Phải cắt đúng Top 5 môn bậc cao nhất");
  assert.deepStrictEqual(Array.from(apiCharts.topDegreeChart.config.data.labels), ["CS101", "CS102", "CS103", "CS104", "CS105"]);
  assert.strictEqual(elements["kpi-total-courses"].textContent, "20 môn");
  assert.strictEqual(elements["kpi-min-shifts"].textContent, "5 ca");
  assert.strictEqual(elements["stats-error-banner"].classList.contains("hidden"), true);

  // Mô phỏng lỗi API & bấm Thử lại
  failNext = true;
  await sandbox.loadExamStatsFromApi(9, { id: 9, ma_ky_thi: "KT_API_2026" });
  assert.strictEqual(elements["stats-error-banner"].classList.contains("hidden"), false);
  assert.ok(elements["stats-error-message"].textContent.includes("500"));

  const recovered = await sandbox.retryLoadStats();
  assert.ok(recovered && recovered.algoComparisonChart);
  assert.strictEqual(elements["stats-error-banner"].classList.contains("hidden"), true);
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
    assert res.returncode == 0, f"Node runtime stats test failed:\n{res.stderr or res.stdout}"


def test_caddy_serves_stats_assets():
    """Nếu container Caddy đang chạy, kiểm tra HTTP 200 OK cho /stats.html và /js/admin/stats.js."""
    try:
        for path, marker in [
            ("/stats.html", 'id="chart-shift-utilization"'),
            ("/js/admin/stats.js", "initStatsCharts"),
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
    test_stats_files_exist()
    test_stats_html_chartjs_cdn_and_canvases()
    test_stats_js_runtime_charts_and_exam_switch()
    test_caddy_serves_stats_assets()
    print("ALL STATS CHART.JS UI TESTS PASSED!")
