"""
Kiểm tra tương tác click node trên Cytoscape.js hiển thị modal thông tin môn thi,
số SV và bậc đỉnh deg(v) trên web/graph.html & web/js/admin/graph.js (UC09 UI - TV5 Ngày 11).
"""

from pathlib import Path
import shutil
import subprocess

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
GRAPH_HTML = WEB_DIR / "graph.html"
GRAPH_JS = WEB_DIR / "js" / "admin" / "graph.js"


def test_graph_node_modal_html_and_js_symbols():
    """Kiểm tra đầy đủ phần tử HTML modal chi tiết đỉnh và các hàm xử lý trong graph.js."""
    html = GRAPH_HTML.read_text(encoding="utf-8")

    for marker in [
        'id="graph-node-modal"',
        'id="node-modal-title"',
        'id="node-modal-shift-badge"',
        'id="node-modal-code"',
        'id="node-modal-students"',
        'id="node-modal-degree"',
        'id="node-modal-shift-time"',
        'id="node-modal-rooms"',
        'id="node-modal-neighbors"',
        'id="btn-close-node-modal"',
        'id="btn-node-modal-close"',
        'onclick="closeGraphNodeModal()"',
        'onclick="handleGraphNodeModalBackdropClick(event)"',
    ]:
        assert marker in html, f"Thiếu phần tử modal chi tiết đỉnh trong graph.html: {marker}"

    js = GRAPH_JS.read_text(encoding="utf-8")
    assert "innerHTML" not in js, "web/js/admin/graph.js không được dùng innerHTML"

    for symbol in [
        "function openGraphNodeModal",
        "function closeGraphNodeModal",
        "function handleGraphNodeModalBackdropClick",
    ]:
        assert symbol in js, f"Thiếu hàm modal chi tiết đỉnh trong graph.js: {symbol}"


def test_graph_node_modal_runtime_click_and_close():
    """Kiểm thử runtime Node.js: click node Cytoscape mở modal hiển thị môn thi, số SV, bậc đỉnh deg(v)."""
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
  "graph-node-modal": makeEl("div", ["hidden"]),
  "node-modal-title": makeEl("h3"),
  "node-modal-shift-badge": makeEl("span"),
  "node-modal-code": makeEl("div"),
  "node-modal-students": makeEl("div"),
  "node-modal-degree": makeEl("div"),
  "node-modal-shift-time": makeEl("div"),
  "node-modal-rooms": makeEl("div"),
  "node-modal-neighbors": makeEl("ul"),
};

const cyListeners = {};
const docListeners = {};

const makeCyMock = () => ({
  _zoom: 1,
  zoom: () => 1,
  width: () => 800,
  height: () => 500,
  on: (event, selectorOrFn, fn) => {
    const key = typeof selectorOrFn === "string" ? `${event}:${selectorOrFn}` : event;
    const handler = typeof selectorOrFn === "function" ? selectorOrFn : fn;
    cyListeners[key] = handler;
  },
  destroy: () => {},
  fit: () => {},
  elements: () => ({
    remove: () => {},
    removeClass: () => {},
    addClass: () => {},
    not: () => ({
      addClass: () => {},
      unselect: () => {},
    }),
  }),
  getElementById: () => ({ length: 1, closedNeighborhood: () => ({ addClass: () => {} }) }),
  add: () => {},
  layout: () => ({ run: () => {} }),
  nodes: () => [],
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
    addEventListener: (evt, fn) => { docListeners[evt] = fn; },
  },
  window: {
    cytoscape: () => makeCyMock(),
  },
};

vm.createContext(context);
const code = fs.readFileSync("web/js/admin/graph.js", "utf8");
vm.runInContext(code, context);

context.initConflictGraph();
context.renderGraphFromApiPayload({
  nodes: [
    { data: { id: "COMP1016", label: "COMP1016", ma_mon: "COMP1016", ten_mon: "Cấu trúc Dữ liệu & Giải thuật", so_sv: 180, shift: 1, degree: 4, rooms: ["A101", "A102"], color: "#2563EB", borderColor: "#1E3A8A" } },
    { data: { id: "COMP1701", label: "COMP1701", ma_mon: "COMP1701", ten_mon: "Lý thuyết Đồ thị", so_sv: 145, shift: 2, degree: 1, rooms: ["A101"], color: "#10B981", borderColor: "#065F46" } },
    { data: { id: "COMP1011", label: "COMP1011", ma_mon: "COMP1011", ten_mon: "Toán Rời rạc", so_sv: 160, shift: 3, degree: 1, rooms: ["B201"], color: "#F59E0B", borderColor: "#92400E" } },
    { data: { id: "COMP1018", label: "COMP1018", ma_mon: "COMP1018", ten_mon: "Hệ Quản trị CSDL", so_sv: 120, shift: 4, degree: 1, rooms: ["A102"], color: "#8B5CF6", borderColor: "#5B21B6" } },
    { data: { id: "COMP1332", label: "COMP1332", ma_mon: "COMP1332", ten_mon: "Trí tuệ Nhân tạo", so_sv: 130, shift: 2, degree: 1, rooms: ["A101"], color: "#10B981", borderColor: "#065F46" } },
  ],
  edges: [
    { data: { id: "e1", source: "COMP1016", target: "COMP1701", weight: 42, weightLabel: "42 SV" } },
    { data: { id: "e2", source: "COMP1016", target: "COMP1011", weight: 38, weightLabel: "38 SV" } },
    { data: { id: "e3", source: "COMP1016", target: "COMP1018", weight: 24, weightLabel: "24 SV" } },
    { data: { id: "e4", source: "COMP1016", target: "COMP1332", weight: 31, weightLabel: "31 SV" } },
  ],
});

// 1. Giả lập click node COMP1016 trên Cytoscape.js (tap:node)
assert.strictEqual(typeof cyListeners["tap:node"], "function", "Phải đăng ký sự kiện tap node trên Cytoscape");
cyListeners["tap:node"]({ target: { id: () => "COMP1016" } });

assert.strictEqual(
  elementsById["graph-node-modal"].classList.contains("hidden"),
  false,
  "Click node phải mở #graph-node-modal"
);
assert.strictEqual(
  elementsById["node-modal-title"].textContent,
  "Cấu trúc Dữ liệu & Giải thuật"
);
assert.strictEqual(elementsById["node-modal-code"].textContent, "COMP1016");
assert.strictEqual(elementsById["node-modal-students"].textContent, "180 SV");
assert.strictEqual(elementsById["node-modal-degree"].textContent, "4");
assert.strictEqual(elementsById["node-modal-rooms"].textContent, "A101, A102");
assert.strictEqual(
  elementsById["node-modal-neighbors"].children.length,
  4,
  "COMP1016 có deg(v) = 4 nên phải liệt kê đủ 4 môn xung đột"
);
assert.strictEqual(context.document.body.classList.contains("overflow-hidden"), true);

// 2. Đóng modal bằng Escape
docListeners["keydown"]({ key: "Escape" });
assert.strictEqual(
  elementsById["graph-node-modal"].classList.contains("hidden"),
  true,
  "Nhấn Escape phải đóng #graph-node-modal"
);
assert.strictEqual(context.document.body.classList.contains("overflow-hidden"), false);

// 3. Kiểm tra node cô lập từ API (deg = 0)
context.renderGraphFromApiPayload({
  nodes: [{ ma_mon: "CS999", ten_mon: "Chuyên đề Đồ thị", so_sv: 45, stt_ca: 2, phong: ["D101"] }],
  edges: [],
});
cyListeners["tap:node"]({ target: { id: () => "CS999" } });
assert.strictEqual(elementsById["node-modal-code"].textContent, "CS999");
assert.strictEqual(elementsById["node-modal-students"].textContent, "45 SV");
assert.strictEqual(elementsById["node-modal-degree"].textContent, "0");
assert(
  elementsById["node-modal-neighbors"].children[0].textContent.includes("deg = 0"),
  "Đỉnh cô lập phải hiển thị thông báo deg = 0"
);

// 4. Đóng modal khi click backdrop
context.handleGraphNodeModalBackdropClick({ target: { id: "graph-node-modal" } });
assert.strictEqual(elementsById["graph-node-modal"].classList.contains("hidden"), true);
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
    test_graph_node_modal_html_and_js_symbols()
    test_graph_node_modal_runtime_click_and_close()
    print("ALL GRAPH NODE MODAL UI TESTS PASSED!")
