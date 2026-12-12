"""
Kiểm tra bộ lọc layout Cytoscape.js (CoSE, Circle, Grid, Concentric) và bảng chú giải màu
ứng với từng ca thi trên web/graph.html & web/js/admin/graph.js (UC09 UI - TV5 Ngày 12).
"""

from pathlib import Path
import shutil
import subprocess

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
GRAPH_HTML = WEB_DIR / "graph.html"
GRAPH_JS = WEB_DIR / "js" / "admin" / "graph.js"


def test_graph_layout_and_legend_html_and_js_symbols():
    """Kiểm tra đầy đủ phần tử HTML bộ lọc layout + bảng chú giải màu và hàm JS tương ứng."""
    html = GRAPH_HTML.read_text(encoding="utf-8")

    assert 'id="graph-layout-filter"' not in html, "Đã bỏ thanh bộ lọc layout phía trên khỏi graph.html"

    for marker in [
        'id="graph-legend"',
        'id="graph-legend-buttons"',
        'id="graph-legend-summary"',
        "Chú giải màu ca thi:",
    ]:
        assert marker in html, f"Thiếu phần tử UI chú giải màu trong graph.html: {marker}"

    js = GRAPH_JS.read_text(encoding="utf-8")
    assert "innerHTML" not in js, "web/js/admin/graph.js không được dùng innerHTML"

    for symbol in [
        "function getGraphLayoutOptions",
        "function updateLayoutFilterButtons",
        "function setGraphLayout",
        "function renderGraphLegend",
    ]:
        assert symbol in js, f"Thiếu hàm xử lý Ngày 12 trong graph.js: {symbol}"


def test_graph_layout_switching_and_legend_runtime():
    """Kiểm thử runtime Node.js: chuyển đổi CoSE/Circle/Grid/Concentric và chú giải màu từng ca."""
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

const elementsById = {
  "cy": makeEl("div"),
  "cy-fallback-svg": makeEl("svg"),
  "graph-year-select": makeEl("select"),
  "graph-exam-select": makeEl("select"),
  "btn-algo-dsatur": makeEl("button"),
  "btn-algo-welsh-powell": makeEl("button"),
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
};

const layoutHistory = [];
const makeCyMock = () => ({
  _zoom: 1,
  zoom: () => 1,
  width: () => 800,
  height: () => 500,
  on: () => {},
  destroy: () => {},
  fit: () => {},
  elements: () => ({
    remove: () => {},
    removeClass: () => {},
    addClass: () => {},
    not: () => ({ addClass: () => {}, unselect: () => {} }),
  }),
  add: () => {},
  layout: (opts) => {
    layoutHistory.push(opts.name);
    return { run: () => {} };
  },
  nodes: () => ({ filter: () => ({ addClass: () => {} }) }),
});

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
    cytoscape: (opts) => {
      if (opts && opts.layout && opts.layout.name) layoutHistory.push(opts.layout.name);
      return makeCyMock();
    },
  },
};

vm.createContext(context);
const code = fs.readFileSync("web/js/admin/graph.js", "utf8");
vm.runInContext(code, context);

context.initConflictGraph();
context.renderGraphFromApiPayload({
  nodes: [
    { data: { id: "COMP1016", label: "COMP1016", shift: 1, degree: 4, color: "#2563EB", borderColor: "#1E3A8A" } },
    { data: { id: "COMP1015", label: "COMP1015", shift: 1, degree: 2, color: "#2563EB", borderColor: "#1E3A8A" } },
    { data: { id: "COMP1010", label: "COMP1010", shift: 1, degree: 2, color: "#2563EB", borderColor: "#1E3A8A" } },
    { data: { id: "COMP1701", label: "COMP1701", shift: 2, degree: 4, color: "#10B981", borderColor: "#065F46" } },
    { data: { id: "COMP1332", label: "COMP1332", shift: 2, degree: 4, color: "#10B981", borderColor: "#065F46" } },
    { data: { id: "COMP1712", label: "COMP1712", shift: 2, degree: 1, color: "#10B981", borderColor: "#065F46" } },
    { data: { id: "COMP1011", label: "COMP1011", shift: 3, degree: 5, color: "#F59E0B", borderColor: "#92400E" } },
    { data: { id: "COMP1401", label: "COMP1401", shift: 3, degree: 3, color: "#F59E0B", borderColor: "#92400E" } },
    { data: { id: "COMP1018", label: "COMP1018", shift: 4, degree: 3, color: "#8B5CF6", borderColor: "#5B21B6" } },
    { data: { id: "COMP1017", label: "COMP1017", shift: 4, degree: 2, color: "#8B5CF6", borderColor: "#5B21B6" } },
  ],
  edges: [
    { data: { id: "e1", source: "COMP1016", target: "COMP1701", weight: 42, weightLabel: "42 SV" } },
  ],
});
assert.strictEqual(layoutHistory[0], "concentric", "Mặc định ban đầu phải dùng layout concentric");

// 1. Chuyển đổi lần lượt CoSE, Circle, Grid
context.setGraphLayout("cose");
assert.strictEqual(layoutHistory[layoutHistory.length - 1], "cose");
assert.strictEqual(elementsById["btn-layout-cose"].getAttribute("aria-pressed"), "true");
assert.strictEqual(elementsById["btn-layout-concentric"].getAttribute("aria-pressed"), "false");
assert(elementsById["graph-status-banner"].textContent.includes("CoSE"));

context.setGraphLayout("circle");
assert.strictEqual(layoutHistory[layoutHistory.length - 1], "circle");
assert.strictEqual(elementsById["btn-layout-circle"].getAttribute("aria-pressed"), "true");

context.setGraphLayout("grid");
assert.strictEqual(layoutHistory[layoutHistory.length - 1], "grid");
assert.strictEqual(elementsById["btn-layout-grid"].getAttribute("aria-pressed"), "true");

// 2. Kiểm tra bảng chú giải màu từng ca kèm số môn
const legendButtons = elementsById["graph-legend-buttons"].children;
assert.strictEqual(legendButtons.length, 4, "Đồ thị mẫu có 4 ca thi => 4 nút chú giải");
assert(
  legendButtons[0].children[2].textContent.includes("môn"),
  "Mỗi nút chú giải phải hiển thị số lượng môn thuộc ca đó"
);
assert(
  elementsById["graph-legend-summary"].textContent.includes("10 môn") &&
    elementsById["graph-legend-summary"].textContent.includes("4 ca thi"),
  "Summary bảng chú giải phải hiển thị tổng số môn và số ca thi"
);

// 3. Lọc theo Ca 1 -> hiện thêm nút 'Tất cả' trong bảng chú giải
context.filterGraphByShift(1);
const resetBtn = elementsById["graph-legend-buttons"].children.find(
  (c) => c.id === "btn-legend-reset-filter"
);
assert.ok(resetBtn, "Khi đang lọc theo ca phải hiện nút 'Tất cả' để khôi phục");
resetBtn.onclick();
assert.strictEqual(
  elementsById["graph-legend-buttons"].children.some((c) => c.id === "btn-legend-reset-filter"),
  false,
  "Bấm 'Tất cả' phải bỏ lọc ca thi"
);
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
    test_graph_layout_and_legend_html_and_js_symbols()
    test_graph_layout_switching_and_legend_runtime()
    print("ALL GRAPH LAYOUT & LEGEND UI TESTS PASSED!")
