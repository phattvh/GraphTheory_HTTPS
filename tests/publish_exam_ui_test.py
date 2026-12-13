"""
Kiểm tra nút "Công bố lịch thi" cho Admin (web/graph.html, web/js/admin/graph.js, web/js/admin/crud.js)
và giao diện Sinh viên chỉ hiện lịch khi kỳ thi đã công bố (web/student.html, web/js/student/portal.js)
(UC02 UI - TV5 Ngày 13).
"""

from pathlib import Path
import shutil
import subprocess

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
GRAPH_HTML = WEB_DIR / "graph.html"
GRAPH_JS = WEB_DIR / "js" / "admin" / "graph.js"
CRUD_JS = WEB_DIR / "js" / "admin" / "crud.js"
STUDENT_HTML = WEB_DIR / "student.html"
STUDENT_PORTAL_JS = WEB_DIR / "js" / "student" / "portal.js"


def test_publish_and_student_portal_files():
    """Kiểm tra phần tử HTML nút Công bố lịch thi, script student/portal.js và không dùng innerHTML."""
    graph_html = GRAPH_HTML.read_text(encoding="utf-8")
    assert 'id="btn-publish-schedule"' in graph_html
    assert 'onclick="publishCurrentExamSchedule()"' in graph_html
    assert "Công bố lịch thi" in graph_html

    graph_js = GRAPH_JS.read_text(encoding="utf-8")
    assert "innerHTML" not in graph_js
    assert "function updatePublishButtonState" in graph_js
    assert "async function publishCurrentExamSchedule" in graph_js

    from crud_bundle_helper import read_crud_bundle
    crud_js = read_crud_bundle(ROOT_DIR)
    assert "async function publishExamFromCrud" in crud_js
    assert "data-publish-exam" in crud_js

    student_html = STUDENT_HTML.read_text(encoding="utf-8")
    assert 'src="/js/student/portal.js"' in student_html

    portal_js = STUDENT_PORTAL_JS.read_text(encoding="utf-8")
    assert "innerHTML" not in portal_js, "web/js/student/portal.js không được dùng innerHTML"
    for sym in [
        "function filterPublishedExams",
        "function filterPublishedScheduleItems",
        "function renderStudentEmptyState",
        "function renderStudentScheduleState",
        "async function loadStudentPortalSchedule",
    ]:
        assert sym in portal_js, f"Thiếu hàm trong student/portal.js: {sym}"


def test_admin_publish_and_student_published_only_runtime():
    """Kiểm thử runtime Node.js: Admin công bố lịch thi & Sinh viên chỉ thấy lịch khi trang_thai === 'cong_bo'."""
    if shutil.which("node") is None:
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
        ? set.has(c)
          ? set.delete(c)
          : set.add(c)
        : force
        ? set.add(c)
        : set.delete(c),
    contains: (c) => set.has(c),
  };
};

const makeEl = (tag = "div", classes = []) => ({
  tagName: tag.toUpperCase(),
  className: "",
  classList: makeClassList(classes),
  style: {},
  textContent: "",
  value: "",
  checked: false,
  disabled: false,
  attrs: {},
  children: [],
  options: [],
  setAttribute: function (k, v) { this.attrs[k] = String(v); },
  getAttribute: function (k) { return this.attrs[k] ?? null; },
  append: function (...nodes) { this.children.push(...nodes); },
  appendChild: function (node) {
    this.children.push(node);
    if (node.tagName === "OPTION") this.options.push(node);
    return node;
  },
  replaceChildren: function (...nodes) {
    this.children = [...nodes];
    this.options = nodes.filter((n) => n && n.tagName === "OPTION");
  },
});

// --- Phần 1: Test Admin bấm nút Công bố lịch thi trên graph.js ---
const adminElements = {
  "cy": makeEl("div"),
  "cy-fallback-svg": makeEl("svg"),
  "graph-year-select": makeEl("select"),
  "graph-exam-select": makeEl("select"),
  "btn-publish-schedule": makeEl("button"),
  "btn-publish-schedule-label": makeEl("span"),
  "btn-layout-concentric": makeEl("button"),
  "btn-layout-cose": makeEl("button"),
  "btn-layout-circle": makeEl("button"),
  "btn-layout-grid": makeEl("button"),
  "graph-legend-buttons": makeEl("div"),
  "graph-legend-summary": makeEl("span"),
  "btn-graph-clear-focus": makeEl("button", ["hidden"]),
  "graph-inspector-heading": makeEl("h2"),
  "graph-inspector-badge": makeEl("span"),
  "graph-inspector-details": makeEl("ul"),
  "graph-zoom-label": makeEl("span"),
  "graph-status-banner": makeEl("span"),
  "graph-feedback-banner": makeEl("div", ["hidden"]),
  "graph-feedback-text": makeEl("span"),
};

const apiCalls = [];
let mockGraphPayload = {
  nodes: [{ id: "COMP1701", ten_mon: "Lý thuyết Đồ thị", so_sv: 45, shift: 1 }],
  edges: [],
};
let mockExamsPayload = [
  { id: 42, ma_ky_thi: "KTHK1_2026", ten_ky_thi: "Thi HK1", nam_hoc: "2026 - 2027", trang_thai: "da_xep_lich" },
];
const adminCtx = {
  console,
  setTimeout,
  clearTimeout,
  setInterval: () => 1,
  clearInterval: () => {},
  document: {
    body: { classList: makeClassList() },
    getElementById: (id) => adminElements[id] || null,
    createElement: (tag) => makeEl(tag),
    addEventListener: () => {},
  },
  window: {
    cytoscape: () => ({
      zoom: () => 1,
      width: () => 800,
      height: () => 500,
      on: () => {},
      destroy: () => {},
      fit: () => {},
      elements: () => ({ remove: () => {}, removeClass: () => {}, addClass: () => {}, not: () => ({ addClass: () => {}, unselect: () => {} }) }),
      add: () => {},
      layout: () => ({ run: () => {} }),
      nodes: () => [],
    }),
  },
  apiFetch: async (endpoint, opts = {}) => {
    apiCalls.push({ endpoint, method: opts.method || "GET", body: opts.body || null });
    if (endpoint === "/ky-thi") {
      return mockExamsPayload;
    }
    if (endpoint === "/exams/42/graph" || endpoint === "/exams/43/graph") {
      return mockGraphPayload;
    }
    if (endpoint === "/ky-thi/42" && opts.method === "PUT") {
      return { id: 42, ma_ky_thi: "KTHK1_2026", trang_thai: opts.body.trang_thai };
    }
    return {};
  },
};

vm.createContext(adminCtx);
vm.runInContext(fs.readFileSync("web/js/admin/graph.js", "utf8"), adminCtx);

// --- Phần 2: Test Student Portal chỉ hiện lịch khi trang_thai === 'cong_bo' ---
const studentElements = {
  "student-exam-period-heading": makeEl("h2"),
  "student-registered-count-badge": makeEl("span"),
  "student-schedule-summary": makeEl("p"),
  "btn-export-student-schedule": makeEl("button"),
  "student-exam-list": makeEl("ul"),
  "student-calendar-mount": makeEl("div"),
};

const studentCtx = {
  console,
  document: {
    getElementById: (id) => studentElements[id] || null,
    createElement: (tag) => makeEl(tag),
    addEventListener: () => {},
  },
};

vm.createContext(studentCtx);
vm.runInContext(fs.readFileSync("web/js/student/portal.js", "utf8"), studentCtx);

(async () => {
  // 1a. Kỳ thi chưa xếp lịch (khoi_tao / không có ca thi) -> phải chặn công bố và hiện banner lỗi
  mockExamsPayload = [
    { id: 43, ma_ky_thi: "KT_CHUA_XEP", ten_ky_thi: "Thi chưa xếp", nam_hoc: "2026 - 2027", trang_thai: "khoi_tao" },
  ];
  mockGraphPayload = { nodes: [], edges: [] };
  await adminCtx.loadGraphPageData();
  const blockedResult = await adminCtx.publishCurrentExamSchedule();
  assert.strictEqual(blockedResult, null, "Kỳ thi chưa xếp lịch phải bị chặn công bố");
  assert.strictEqual(
    apiCalls.some((c) => c.endpoint === "/ky-thi/43" && c.method === "PUT"),
    false,
    "Không được gọi PUT /ky-thi/43 khi kỳ thi chưa được xếp lịch"
  );
  assert.strictEqual(adminElements["graph-feedback-banner"].classList.contains("is-error"), true);
  assert(adminElements["graph-feedback-text"].textContent.includes("chưa được xếp lịch"));

  // 1b. Kỳ thi đã xếp lịch (có ca thi) -> công bố thành công
  mockExamsPayload = [
    { id: 42, ma_ky_thi: "KTHK1_2026", ten_ky_thi: "Thi HK1", nam_hoc: "2026 - 2027", trang_thai: "da_xep_lich" },
  ];
  mockGraphPayload = {
    nodes: [{ id: "COMP1701", ten_mon: "Lý thuyết Đồ thị", so_sv: 45, shift: 1 }],
    edges: [],
  };
  await adminCtx.loadGraphPageData();
  assert.strictEqual(adminElements["btn-publish-schedule"].disabled, false, "Kỳ thi chưa công bố phải bật nút Công bố lịch thi");

  await adminCtx.publishCurrentExamSchedule();
  const putCall = apiCalls.find((c) => c.endpoint === "/ky-thi/42" && c.method === "PUT");
  assert.ok(putCall, "Phải gọi PUT /api/v1/ky-thi/42 để công bố lịch thi");
  assert.strictEqual(putCall.body.trang_thai, "cong_bo");
  assert.strictEqual(adminElements["btn-publish-schedule"].disabled, true, "Sau khi công bố phải khóa nút tránh bấm trùng");
  assert.strictEqual(adminElements["btn-publish-schedule-label"].textContent, "Đã công bố");
  assert(adminElements["graph-status-banner"].textContent.includes("Đã công bố lịch thi"));
  assert.strictEqual(adminElements["graph-feedback-banner"].classList.contains("is-success"), true);

  // Student: kỳ thi chưa công bố (khoi_tao / da_xep_lich) -> không được hiển thị lịch
  const hiddenRes = studentCtx.renderStudentScheduleState({
    exams: [{ id: 42, ma_ky_thi: "KTHK1_2026", trang_thai: "da_xep_lich" }],
    scheduleItems: [{ ky_thi_id: 42, ma_mon: "COMP1701", ten_mon: "Đồ thị", stt_ca: 1 }],
  });
  assert.strictEqual(hiddenRes.publishedCount, 0);
  assert.strictEqual(hiddenRes.renderedItems, 0);
  assert.strictEqual(studentElements["student-registered-count-badge"].textContent, "Chưa công bố lịch thi");
  assert.strictEqual(studentElements["btn-export-student-schedule"].disabled, true);

  // Student: kỳ thi đã công bố ('cong_bo') -> hiển thị đúng môn thi và lọc bỏ môn thuộc kỳ thi chưa công bố
  const visibleRes = studentCtx.renderStudentScheduleState({
    exams: [
      { id: 42, ma_ky_thi: "KTHK1_2026", ten_ky_thi: "Thi HK1", trang_thai: "cong_bo" },
      { id: 99, ma_ky_thi: "NHAP_2026", ten_ky_thi: "Nháp", trang_thai: "da_xep_lich" },
    ],
    scheduleItems: [
      { ky_thi_id: 42, ma_mon: "COMP1701", ten_mon: "Lý thuyết Đồ thị", ngay_thi: "2026-06-15", gio_bat_dau: "07:30", gio_ket_thuc: "09:00", stt_ca: 1, ma_phong: "A101" },
      { ky_thi_id: 99, ma_mon: "IT999", ten_mon: "Môn nháp", stt_ca: 2, ma_phong: "B201" },
    ],
  });
  assert.strictEqual(visibleRes.publishedCount, 1);
  assert.strictEqual(visibleRes.renderedItems, 1, "Chỉ hiển thị môn thuộc kỳ thi đã công bố");
  assert.strictEqual(studentElements["student-registered-count-badge"].textContent, "Đã công bố · 1 môn thi");
  assert.strictEqual(studentElements["btn-export-student-schedule"].disabled, false);
  assert.strictEqual(studentElements["student-exam-list"].children.length, 1);
})();
"""
    proc = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, f"Node test thất bại:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"


if __name__ == "__main__":
    test_publish_and_student_portal_files()
    test_admin_publish_and_student_published_only_runtime()
    print("ALL PUBLISH EXAM & STUDENT PUBLISHED-ONLY UI TESTS PASSED!")
