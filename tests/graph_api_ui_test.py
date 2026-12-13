"""
Kiểm tra tích hợp API đồ thị GET /api/v1/exams/{id}/graph vào Cytoscape.js
trên web/graph.html & web/js/admin/graph.js (UC09 UI - TV5 Ngày 10).
"""

from pathlib import Path
import shutil
import subprocess

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
GRAPH_HTML = WEB_DIR / "graph.html"
GRAPH_JS = WEB_DIR / "js" / "admin" / "graph.js"


def test_graph_api_html_and_js_symbols():
    """Kiểm tra graph.html đã bỏ thanh tiêu đề/banner thừa và giữ đủ các hàm API đồ thị trong graph.js."""
    html = GRAPH_HTML.read_text(encoding="utf-8")
    assert 'id="graph-status-banner"' not in html, "Đã bỏ ô #graph-status-banner khỏi graph.html"

    js = GRAPH_JS.read_text(encoding="utf-8")
    assert "innerHTML" not in js, "web/js/admin/graph.js không được dùng innerHTML"

    for symbol in [
        "function normalizeGraphApiPayload",
        "function applyGraphElementsToCytoscape",
        "function renderGraphFromApiPayload",
        "async function fetchGraphDataFromApi",
        "async function fetchAndRenderExamGraph",
        "async function loadGraphExamsFromApi",
        "async function loadGraphPageData",
    ]:
        assert symbol in js, f"Thiếu hàm tích hợp API đồ thị trong graph.js: {symbol}"


def test_graph_api_cytoscape_rendering_runtime():
    """Kiểm thử runtime Node.js: nhận JSON từ GET /api/v1/exams/{id}/graph và render Cytoscape.js theo màu ca thi."""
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

const elementsById = {
  "cy": makeEl("div"),
  "cy-fallback-svg": makeEl("svg"),
  "graph-year-select": makeEl("select"),
  "graph-exam-select": makeEl("select"),
  "btn-algo-dsatur": makeEl("button"),
  "btn-algo-welsh-powell": makeEl("button"),
  "graph-legend-buttons": makeEl("div"),
  "btn-graph-clear-focus": makeEl("button", ["hidden"]),
  "graph-inspector-heading": makeEl("h2"),
  "graph-inspector-badge": makeEl("span"),
  "graph-inspector-details": makeEl("ul"),
  "graph-zoom-label": makeEl("span"),
  "graph-status-banner": makeEl("span"),
  "schedule-run-modal": makeEl("div", ["hidden"]),
  "schedule-exam-select": makeEl("select"),
  "algo-radio-dsatur": makeEl("input"),
  "algo-radio-welsh": makeEl("input"),
  "schedule-loading-box": makeEl("div", ["hidden"]),
  "schedule-loading-title": makeEl("p"),
  "schedule-submit-spinner": makeEl("svg", ["hidden"]),
  "schedule-submit-label": makeEl("span"),
  "schedule-modal-submit": makeEl("button"),
  "btn-cancel-schedule-modal": makeEl("button"),
  "btn-close-schedule-modal": makeEl("button"),
  "schedule-form-error": makeEl("div", ["hidden"]),
  "schedule-form-status": makeEl("div", ["hidden"]),
};

elementsById["schedule-exam-select"].value = "42";

let cyRenderedElements = [];
let layoutRunCount = 0;

const makeCyMock = (initialElements = []) => {
  cyRenderedElements = [...initialElements];
  const cyObj = {
    _zoom: 1,
    zoom: (val) => {
      if (val && typeof val === "object") cyObj._zoom = val.level;
      return cyObj._zoom;
    },
    width: () => 800,
    height: () => 500,
    on: () => {},
    destroy: () => {},
    fit: () => {},
    elements: () => ({
      remove: () => { cyRenderedElements = []; },
      removeClass: () => {},
      addClass: () => {},
      not: () => ({ addClass: () => {} }),
    }),
    add: (els) => {
      cyRenderedElements.push(...els);
    },
    layout: () => ({
      run: () => { layoutRunCount += 1; },
    }),
    nodes: () =>
      cyRenderedElements
        .filter((e) => e.data && !e.data.source)
        .map((e) => ({
          id: () => e.data.id,
          data: (k, v) => {
            if (v !== undefined) e.data[k] = v;
            return e.data[k];
          },
        })),
  };
  return cyObj;
};

const apiCalls = [];
const sampleBackendGraph = {
  algorithm: "WELSH_POWELL",
  nodes: [
    {
      ma_mon: "CS101",
      ten_mon: "Nhập môn Khoa học Máy tính",
      so_sv: 150,
      stt_ca: 1,
      mau: "#2563EB",
      phong: ["A101", "A102"],
    },
    {
      ma_mon: "CS102",
      ten_mon: "Lập trình C++",
      so_sv: 120,
      stt_ca: 2,
      phong: ["B201"],
    },
    {
      ma_mon: "CS103",
      ten_mon: "Toán cao cấp",
      so_sv: 90,
      stt_ca: 0,
    },
  ],
  edges: [
    { mon_u: "CS101", mon_v: "CS102", trong_so_xung_dot: 35 },
  ],
};

const context = {
  console,
  setTimeout,
  clearTimeout,
  setInterval: () => 1,
  clearInterval: () => {},
  document: {
    body: { classList: makeClassList() },
    getElementById: (id) => elementsById[id] || null,
    createElement: (tag) => makeEl(tag),
    addEventListener: () => {},
  },
  window: {
    cytoscape: (opts) => makeCyMock(opts.elements || []),
  },
  apiFetch: async (endpoint, options = {}) => {
    apiCalls.push({ endpoint, method: options.method || "GET", body: options.body || null });
    if (endpoint === "/ky-thi") {
      return [
        { id: 42, ma_ky_thi: "KTHK1_2026", ten_ky_thi: "Thi HK1", nam_hoc: "2026 - 2027" },
      ];
    }
    if (endpoint === "/exams/42/graph") {
      return sampleBackendGraph;
    }
    if (endpoint === "/exams/42/schedule" && options.method === "POST") {
      return { ky_thi_id: 42, algorithm: "DSATUR", total_shifts: 2 };
    }
    throw new Error("Unexpected endpoint: " + endpoint);
  },
};

vm.createContext(context);
const code = fs.readFileSync("web/js/admin/graph.js", "utf8");
vm.runInContext(code, context);

(async () => {
  // 1. Khởi tạo đồ thị và kiểm tra loadGraphPageData gọi GET /exams/42/graph
  context.initConflictGraph();
  const res = await context.fetchAndRenderExamGraph(42);

  assert.strictEqual(res.nodesCount, 3, "Phải chuẩn hóa đủ 3 node từ API");
  assert.strictEqual(res.edgesCount, 1, "Phải chuẩn hóa đủ 1 cạnh từ API");
  assert.strictEqual(res.chromaticNumber, 2, "Phải đếm đúng 2 ca thi đã tô màu");
  assert.strictEqual(res.algorithm, "WELSH_POWELL", "Phải đồng bộ thuật toán từ API");

  const cyNodes = cyRenderedElements.filter((e) => e.data && !e.data.source);
  const cs101 = cyNodes.find((n) => n.data.id === "CS101");
  const cs102 = cyNodes.find((n) => n.data.id === "CS102");
  const cs103 = cyNodes.find((n) => n.data.id === "CS103");

  assert.strictEqual(cs101.data.color, "#2563EB", "CS101 phải nhận màu từ API");
  assert.strictEqual(cs101.data.degree, 1, "Phải tự tính bậc đỉnh deg(CS101) = 1");
  assert.strictEqual(cs102.data.color, "#10B981", "CS102 phải nhận màu Ca 2 từ bảng màu");
  assert.strictEqual(cs103.data.color, "#FFFFFF", "CS103 chưa xếp ca phải dùng màu nền trắng chưa tô");
  assert(layoutRunCount >= 1, "Phải chạy layout Cytoscape sau khi nạp elements mới");

  assert.strictEqual(
    elementsById["graph-inspector-heading"].textContent,
    "Nhập môn Khoa học Máy tính",
    "Inspector phải hiển thị thông tin môn từ API"
  );
  assert(
    elementsById["graph-status-banner"].textContent.includes("3 môn, 1 cạnh"),
    "Status banner phải hiển thị tóm tắt đồ thị từ API"
  );

  // 2. Kiểm tra đồ thị rỗng
  const emptyRes = context.renderGraphFromApiPayload({ nodes: [], edges: [] });
  assert.strictEqual(emptyRes.nodesCount, 0);
  assert(
    elementsById["graph-status-banner"].textContent.includes("chưa có dữ liệu"),
    "Đồ thị rỗng phải báo rõ trên status banner"
  );

  // 3. Kiểm tra submitScheduleRun gọi POST /schedule rồi tự động gọi lại GET /exams/42/graph
  apiCalls.length = 0;
  elementsById["algo-radio-dsatur"].checked = true;
  elementsById["algo-radio-welsh"].checked = false;
  await context.submitScheduleRun({ preventDefault: () => {} });

  assert(
    apiCalls.some((c) => c.endpoint === "/exams/42/schedule" && c.method === "POST"),
    "Phải gọi POST /exams/42/schedule"
  );
  assert(
    apiCalls.some((c) => c.endpoint === "/exams/42/graph" && c.method === "GET"),
    "Sau khi xếp lịch thành công phải gọi GET /exams/42/graph để vẽ lại đồ thị"
  );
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
    test_graph_api_html_and_js_symbols()
    test_graph_api_cytoscape_rendering_runtime()
    print("ALL GRAPH API UI TESTS PASSED!")
