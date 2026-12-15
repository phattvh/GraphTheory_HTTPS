"""
Kiểm tra tab Đồ thị xung đột (web/graph.html) và script Cytoscape.js (web/js/admin/graph.js)
hiển thị đồ thị mẫu 10 nodes, 15 edges có zoom/pan, đổi layout và tương tác Node/Edge Inspector (UC09).
"""

from pathlib import Path
import shutil
import subprocess

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
GRAPH_HTML = WEB_DIR / "graph.html"
GRAPH_JS = WEB_DIR / "js" / "admin" / "graph.js"


def test_graph_html_elements():
    """Kiểm tra đầy đủ phần tử HTML cho tab Đồ thị xung đột (UC09)."""
    html = GRAPH_HTML.read_text(encoding="utf-8")

    for marker in [
        'data-admin-page="graph"',
        'id="tab-graph"',
        'id="graph-year-select"',
        'id="graph-exam-select"',
        'id="btn-publish-schedule"',
        'id="graph-node-search"',
        'id="cy"',
        'id="cy-fallback-svg"',
        "cytoscape.min.js",
        'id="btn-graph-zoom-in"',
        'onclick="zoomInGraph()"',
        'id="btn-graph-zoom-out"',
        'onclick="zoomOutGraph()"',
        'id="btn-graph-fit"',
        'onclick="resetGraphView()"',
        'id="graph-zoom-slider"',
        'min="40"',
        'max="200"',
        'step="1"',
        'oninput="setGraphZoomPercent(this.value)"',
        'id="graph-zoom-label"',
        'id="graph-feedback-banner"',
        'id="graph-feedback-text"',
        'onclick="hideGraphFeedback()"',
        'id="graph-demo-player"',
        'id="demo-algo-dsatur"',
        'id="demo-algo-wp"',
        'id="btn-demo-reset"',
        'id="btn-demo-prev"',
        'id="btn-demo-play"',
        'id="btn-demo-next"',
        'id="demo-step-slider"',
        'id="demo-step-counter"',
        'id="demo-speed-select"',
        'id="btn-demo-save-schedule"',
        'onclick="saveCurrentAlgorithmSchedule()"',
        'id="btn-demo-restore"',
        'id="graph-legend"',
        'id="graph-canvas-stage"',
        'id="graph-inspector-panel"',
        'id="graph-inspector-drag-handle"',
        'id="graph-inspector-badge"',
        'id="graph-inspector-details"',
        'src="/js/admin/graph.js"',
    ]:
        assert marker in html, f"Thiếu phần tử UI đồ thị trong graph.html: {marker}"
    assert 'id="btn-algo-dsatur"' not in html and 'id="btn-algo-welsh-powell"' not in html, (
        "Đã gỡ thanh công cụ DSatur/Welsh-Powell thứ hai phía dưới header"
    )
    assert 'id="btn-run-schedule"' not in html and 'id="schedule-run-modal"' not in html, (
        "Đã gỡ nút Xếp lịch thi tự động và modal dư thừa khỏi header"
    )
    assert 'id="demo-step-narration"' not in html, (
        "Đã bỏ dòng thuyết minh phía trên thanh chú giải"
    )
    assert (
        html.index('id="graph-node-search"')
        < html.index('id="graph-year-select"')
        < html.index('id="graph-exam-select"')
        < html.index('id="btn-publish-schedule"')
    ), "Thứ tự trên header phải là: Tìm kiếm | Năm học | Kỳ thi | Công bố lịch thi"
    assert "lg:col-span-8" not in html and "lg:col-span-4" not in html, (
        "Khung đồ thị phải mở rộng toàn màn hình, không chia cột 8/4"
    )
    assert (
        html.index('id="cy"')
        < html.index('id="graph-inspector-panel"')
        < html.index('id="graph-legend"')
    ), "Bảng thông tin phải nằm bên trong khung đồ thị"
    assert 'id="graph-layout-select"' not in html, "Đã bỏ ô chọn bố cục, dùng cố định Concentric"
    assert 'list="graph-node-suggestions"' not in html, "Ô tìm kiếm không gắn datalist để ẩn mũi tên dropdown"
    assert 'id="graph-verifier-card"' not in html, "Đã xóa khung Schedule Verifier"
    assert 'id="btn-simulate-coloring"' not in html, "Đã xóa nút Mô phỏng tô màu, tự chạy khi chọn thuật toán"
    assert "Các môn phải thi khác ca với môn bạn tìm" not in html, "Đã bỏ dòng gợi ý dưới ô tìm kiếm đỉnh"
    assert "Đồ thị &amp; xếp lịch" in html, "Tiêu đề trang đồ thị phải là 'Đồ thị & xếp lịch'"
    assert "Đồ thị xung đột &amp; xếp lịch tự động" not in html, "Đã rút gọn tiêu đề trang đồ thị"
    assert html.index('id="btn-graph-zoom-out"') < html.index('id="btn-graph-zoom-in"'), (
        "Nút thu nhỏ (−) phải nằm trước nút phóng to (+)"
    )


def test_graph_js_structure_and_xss():
    """Kiểm tra cấu trúc graph.js và không dùng innerHTML."""
    js = GRAPH_JS.read_text(encoding="utf-8")
    assert "innerHTML" not in js, "web/js/admin/graph.js không được dùng innerHTML"
    assert "SAMPLE_GRAPH_ELEMENTS" not in js, "Đã loại bỏ dữ liệu mẫu hard-code khỏi graph.js"
    assert "SAMPLE_COURSE_METADATA" not in js, "Đã loại bỏ metadata mẫu hard-code khỏi graph.js"

    for symbol in [
        "CYTOSCAPE_STYLE",
        "function computeGraphColoring",
        "function selectGraphAlgorithm",
        "function runAutoSchedule",
        "function startColoringSimulation",
        "function focusGraphNode",
        "function focusGraphEdge",
        "function filterGraphByShift",
        "function clearGraphHighlight",
        "function searchGraphNode",
        "function getConcentricLayoutOptions",
        "function resolveNearestInspectorCorner",
        "function snapInspectorToCorner",
        "function initInspectorCornerDrag",
        "function initConflictGraph",
        "function zoomInGraph",
        "function zoomOutGraph",
        "function resetGraphView",
        "function renderNodeInspector",
        "function renderEdgeInspector",
        'name: "concentric"',
        "userZoomingEnabled: true",
        "userPanningEnabled: true",
    ]:
        assert symbol in js, f"Thiếu thành phần bắt buộc trong graph.js: {symbol}"


def test_graph_js_runtime_10_nodes_15_edges_and_zoom_pan():
    """Kiểm thử runtime Node.js: đúng 10 nodes, 15 edges, 0 xung đột màu, zoom/pan/layout/inspector."""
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
    contains: (c) => set.has(c),
  };
};

const makeEl = (tag = "div") => {
  const el = {
    tagName: tag.toUpperCase(),
    className: "",
    textContent: "",
    value: "",
    selected: false,
    style: {},
    children: [],
    attrs: {},
    classList: makeClassList(),
    setAttribute: (k, v) => { el.attrs[k] = String(v); },
    append: (...nodes) => el.children.push(...nodes),
    appendChild: (node) => el.children.push(node),
    replaceChildren: (...nodes) => { el.children = [...nodes]; },
  };
  return el;
};

const elements = {
  cy: makeEl("div"),
  "cy-fallback-svg": makeEl("svg"),
  "graph-canvas-stage": makeEl("div"),
  "graph-inspector-panel": makeEl("aside"),
  "graph-inspector-drag-handle": makeEl("div"),
  "graph-year-select": makeEl("select"),
  "graph-exam-select": makeEl("select"),
  "btn-algo-dsatur": makeEl("button"),
  "btn-algo-welsh-powell": makeEl("button"),
  "btn-graph-clear-focus": makeEl("button"),
  "graph-node-search": makeEl("input"),
  "graph-status-banner": makeEl("span"),
  "graph-legend-buttons": makeEl("div"),
  "graph-inspector-heading": makeEl("h2"),
  "graph-inspector-badge": makeEl("span"),
  "graph-inspector-details": makeEl("ul"),
  "graph-zoom-slider": makeEl("input"),
  "graph-zoom-label": makeEl("span"),
  "graph-feedback-banner": makeEl("div", ["hidden"]),
  "graph-feedback-text": makeEl("span"),
  "demo-algo-dsatur": makeEl("button", ["is-active"]),
  "demo-algo-wp": makeEl("button"),
  "btn-demo-reset": makeEl("button"),
  "btn-demo-prev": makeEl("button"),
  "btn-demo-play": makeEl("button"),
  "btn-demo-next": makeEl("button"),
  "demo-play-icon": makeEl("span"),
  "demo-play-label": makeEl("span"),
  "demo-step-slider": makeEl("input"),
  "demo-step-counter": makeEl("span"),
  "demo-speed-select": makeEl("select"),
  "demo-step-narration": makeEl("p"),
  "btn-demo-restore": makeEl("button", ["hidden"]),
};

let capturedConfig = null;
let currentZoom = 1.0;
let fitCalls = 0;
let lastLayoutName = null;
const eventHandlers = {};
let mockElements = [];
const mockElementById = {};

const makeCollection = (items) => {
  const unique = Array.from(new Set(items));
  const col = {
    items: unique,
    length: unique.length,
    forEach: (fn) => unique.forEach((it) => fn(makeCollection([it]))),
    filter: (fn) => makeCollection(unique.filter((it) => fn(makeCollection([it])))),
    addClass: (clsStr) => {
      String(clsStr || "").split(/\s+/).filter(Boolean).forEach((c) => {
        unique.forEach((it) => it._classes.add(c));
      });
      return col;
    },
    removeClass: (clsStr) => {
      String(clsStr || "").split(/\s+/).filter(Boolean).forEach((c) => {
        unique.forEach((it) => it._classes.delete(c));
      });
      return col;
    },
    hasClass: (c) => unique.length > 0 && unique[0]._classes.has(c),
    unselect: () => col,
    not: (other) => {
      const exclude = new Set(other && other.items ? other.items : []);
      return makeCollection(unique.filter((it) => !exclude.has(it)));
    },
    union: (other) => {
      const extra = other && other.items ? other.items : (other ? [other] : []);
      return makeCollection([...unique, ...extra]);
    },
    id: () => (unique[0] ? unique[0]._data.id : null),
    data: (key, val) => {
      if (!unique[0]) return undefined;
      if (typeof key === "undefined") return unique[0]._data;
      if (typeof val === "undefined") return unique[0]._data[key];
      unique[0]._data[key] = val;
      return col;
    },
    closedNeighborhood: () => {
      const target = unique[0];
      if (!target || target._isEdge) return col;
      const nid = target._data.id;
      const related = [target];
      mockElements.forEach((el) => {
        if (el._isEdge && (el._data.source === nid || el._data.target === nid)) {
          related.push(el);
          if (mockElementById[el._data.source]) related.push(mockElementById[el._data.source]);
          if (mockElementById[el._data.target]) related.push(mockElementById[el._data.target]);
        }
      });
      return makeCollection(related);
    },
    connectedNodes: () => {
      const target = unique[0];
      if (!target || !target._isEdge) return makeCollection([]);
      const endpoints = [];
      if (mockElementById[target._data.source]) endpoints.push(mockElementById[target._data.source]);
      if (mockElementById[target._data.target]) endpoints.push(mockElementById[target._data.target]);
      return makeCollection(endpoints);
    },
  };
  return col;
};

const mockCy = {
  zoom: (arg) => {
    if (arg && typeof arg === "object" && typeof arg.level === "number") {
      currentZoom = arg.level;
      return mockCy;
    }
    return currentZoom;
  },
  width: () => 800,
  height: () => 440,
  fit: () => { fitCalls += 1; currentZoom = 1.0; },
  layout: (opts) => {
    lastLayoutName = opts.name;
    return { run: () => {} };
  },
  elements: () => makeCollection(mockElements),
  nodes: () => makeCollection(mockElements.filter((el) => !el._isEdge)),
  getElementById: (id) => (mockElementById[id] ? makeCollection([mockElementById[id]]) : makeCollection([])),
  on: (evt, selector, fn) => {
    const key = typeof selector === "string" ? `${evt}:${selector}` : evt;
    const handler = typeof selector === "function" ? selector : fn;
    eventHandlers[key] = handler;
  },
};

let activeIntervalId = 0;
let clearedIntervals = [];

const sandbox = {
  setInterval: (_fn, _ms) => {
    activeIntervalId += 1;
    return activeIntervalId;
  },
  clearInterval: (id) => {
    clearedIntervals.push(id);
  },
  document: {
    getElementById: (id) => elements[id] || null,
    createElement: (tag) => makeEl(tag),
    addEventListener: () => {},
  },
  window: {
    cytoscape: (config) => {
      capturedConfig = config;
      mockElements = (config.elements || []).map((entry) => {
        const item = {
          _data: { ...(entry.data || {}) },
          _isEdge: Boolean(entry.data && entry.data.source),
          _classes: new Set(),
        };
        mockElementById[item._data.id] = item;
        return item;
      });
      return mockCy;
    },
  },
};

vm.createContext(sandbox);
vm.runInContext(fs.readFileSync("web/js/admin/graph.js", "utf8"), sandbox);

const cy = sandbox.initConflictGraph();
assert.ok(cy, "initConflictGraph() phải trả về instance Cytoscape");
assert.ok(elements["cy-fallback-svg"].classList.contains("hidden"), "Phải ẩn fallback SVG khi Cytoscape khởi tạo");
assert.strictEqual(capturedConfig.userZoomingEnabled, true);
assert.strictEqual(capturedConfig.userPanningEnabled, true);

sandbox.renderGraphFromApiPayload({
  nodes: [
    { data: { id: "COMP1016", label: "COMP1016", ten_mon: "Cấu trúc dữ liệu", so_sv: 180, rooms: ["A101", "A102"], shift: 1, degree: 4, color: "#2563EB", borderColor: "#1E3A8A" } },
    { data: { id: "COMP1015", label: "COMP1015", ten_mon: "Nhập môn mạng máy tính", so_sv: 95, rooms: ["B201", "C301"], shift: 1, degree: 2, color: "#2563EB", borderColor: "#1E3A8A" } },
    { data: { id: "COMP1010", label: "COMP1010", ten_mon: "Lập trình cơ bản", so_sv: 90, rooms: ["B201", "C301"], shift: 1, degree: 2, color: "#2563EB", borderColor: "#1E3A8A" } },
    { data: { id: "COMP1701", label: "COMP1701", ten_mon: "Lý thuyết đồ thị và ứng dụng", so_sv: 145, rooms: ["A101", "B201"], shift: 2, degree: 4, color: "#10B981", borderColor: "#065F46" } },
    { data: { id: "COMP1332", label: "COMP1332", ten_mon: "Hệ điều hành", so_sv: 130, rooms: ["A101", "A102"], shift: 2, degree: 4, color: "#10B981", borderColor: "#065F46" } },
    { data: { id: "COMP1712", label: "COMP1712", ten_mon: "Học máy ứng dụng", so_sv: 85, rooms: ["C301", "C302"], shift: 2, degree: 1, color: "#10B981", borderColor: "#065F46" } },
    { data: { id: "COMP1011", label: "COMP1011", ten_mon: "Kiến trúc máy tính và hợp ngữ", so_sv: 160, rooms: ["A101", "B201"], shift: 3, degree: 5, color: "#F59E0B", borderColor: "#92400E" } },
    { data: { id: "COMP1401", label: "COMP1401", ten_mon: "Phân tích và thiết kế giải thuật", so_sv: 110, rooms: ["A102", "B201"], shift: 3, degree: 3, color: "#F59E0B", borderColor: "#92400E" } },
    { data: { id: "COMP1018", label: "COMP1018", ten_mon: "Cơ sở dữ liệu", so_sv: 120, rooms: ["A101", "A102"], shift: 4, degree: 3, color: "#8B5CF6", borderColor: "#5B21B6" } },
    { data: { id: "COMP1017", label: "COMP1017", ten_mon: "Lập trình hướng đối tượng", so_sv: 105, rooms: ["A102", "B201"], shift: 4, degree: 2, color: "#8B5CF6", borderColor: "#5B21B6" } },
  ],
  edges: [
    { data: { id: "e1", source: "COMP1016", target: "COMP1701", weight: 42, weightLabel: "42 SV" } },
    { data: { id: "e2", source: "COMP1016", target: "COMP1011", weight: 38, weightLabel: "38 SV" } },
    { data: { id: "e3", source: "COMP1016", target: "COMP1018", weight: 24, weightLabel: "24 SV" } },
    { data: { id: "e4", source: "COMP1016", target: "COMP1332", weight: 31, weightLabel: "31 SV" } },
    { data: { id: "e5", source: "COMP1701", target: "COMP1011", weight: 19, weightLabel: "19 SV" } },
    { data: { id: "e6", source: "COMP1701", target: "COMP1018", weight: 15, weightLabel: "15 SV" } },
    { data: { id: "e7", source: "COMP1011", target: "COMP1332", weight: 22, weightLabel: "22 SV" } },
    { data: { id: "e8", source: "COMP1018", target: "COMP1401", weight: 12, weightLabel: "12 SV" } },
    { data: { id: "e9", source: "COMP1332", target: "COMP1401", weight: 18, weightLabel: "18 SV" } },
    { data: { id: "e10", source: "COMP1701", target: "COMP1015", weight: 14, weightLabel: "14 SV" } },
    { data: { id: "e11", source: "COMP1011", target: "COMP1017", weight: 16, weightLabel: "16 SV" } },
    { data: { id: "e12", source: "COMP1015", target: "COMP1401", weight: 11, weightLabel: "11 SV" } },
    { data: { id: "e13", source: "COMP1010", target: "COMP1332", weight: 20, weightLabel: "20 SV" } },
    { data: { id: "e14", source: "COMP1010", target: "COMP1017", weight: 13, weightLabel: "13 SV" } },
    { data: { id: "e15", source: "COMP1712", target: "COMP1011", weight: 17, weightLabel: "17 SV" } },
  ],
});

// Kiểm tra đúng 10 nodes và 15 edges, 0 cạnh nối 2 đỉnh cùng màu
const nodes = sandbox.getGraphNodesList();
const edges = sandbox.getGraphEdgesList();
assert.strictEqual(nodes.length, 10, `Kỳ vọng 10 nodes, thực tế ${nodes.length}`);
assert.strictEqual(edges.length, 15, `Kỳ vọng 15 edges, thực tế ${edges.length}`);

const shiftByNode = Object.fromEntries(nodes.map((n) => [n.data.id, n.data.shift]));
edges.forEach((e) => {
  assert.notStrictEqual(
    shiftByNode[e.data.source],
    shiftByNode[e.data.target],
    `Xung đột màu tại cạnh ${e.data.source}-${e.data.target}`
  );
});

// Kiểm tra zoom in / zoom out / slider (40% - 200%) / fit
sandbox.zoomInGraph();
assert.ok(currentZoom > 1.0, "zoomInGraph phải tăng mức zoom");
assert.strictEqual(elements["graph-zoom-label"].textContent, "110%");
assert.strictEqual(elements["graph-zoom-slider"].value, "110");

sandbox.zoomOutGraph();
assert.ok(Math.abs(currentZoom - 1.0) < 0.05, "zoomOutGraph phải đưa zoom về gần 100%");
assert.strictEqual(elements["graph-zoom-slider"].value, "100");

sandbox.setGraphZoomPercent(155);
assert.strictEqual(currentZoom, 1.55);
assert.strictEqual(elements["graph-zoom-label"].textContent, "155%");
assert.strictEqual(elements["graph-zoom-slider"].value, "155");

sandbox.setGraphZoomPercent(300);
assert.strictEqual(currentZoom, 2.0, "Zoom tối đa phải bị chặn ở 200%");
assert.strictEqual(elements["graph-zoom-label"].textContent, "200%");
assert.strictEqual(elements["graph-zoom-slider"].value, "200");

sandbox.setGraphZoomPercent(10);
assert.strictEqual(currentZoom, 0.4, "Zoom tối thiểu phải bị chặn ở 40%");
assert.strictEqual(elements["graph-zoom-label"].textContent, "40%");
assert.strictEqual(elements["graph-zoom-slider"].value, "40");

sandbox.resetGraphView();
assert.strictEqual(fitCalls, 1);
assert.strictEqual(elements["graph-zoom-label"].textContent, "100%");
assert.strictEqual(elements["graph-zoom-slider"].value, "100");

// Kiểm tra dùng bố cục mặc định Concentric thoáng đãng theo bậc đỉnh
assert.strictEqual(capturedConfig.layout.name, "concentric");
assert.strictEqual(capturedConfig.layout.avoidOverlap, true);
assert.ok(capturedConfig.layout.spacingFactor >= 1.2);

// Kiểm tra trọng số cạnh luôn tách vuông góc (ngang, dọc, chéo & nhiều chữ số)
const hOff = sandbox.computePerpendicularEdgeLabelOffset(0, 0, 200, 0, "2");
assert.strictEqual(hOff.x, 0);
assert.ok(hOff.y <= -10);
const vOff = sandbox.computePerpendicularEdgeLabelOffset(0, 0, 0, 200, "4");
assert.ok(vOff.x <= -10);
assert.strictEqual(vOff.y, 0);
const vLongOff = sandbox.computePerpendicularEdgeLabelOffset(0, 0, 0, 200, "120");
assert.ok(vLongOff.x < vOff.x);
const dOff = sandbox.computePerpendicularEdgeLabelOffset(0, 0, 100, 100, "3");
assert.ok(dOff.x > 5 && dOff.y < -5);

// Kiểm tra tự động ngắt 2 dòng cho mã học phần dài [Chữ][Số] và giữ 1 dòng cho mã ngắn
assert.strictEqual(sandbox.formatNodeDisplayLabel("COMP1010"), "COMP\n1010");
assert.strictEqual(sandbox.formatNodeDisplayLabel("MATH2001"), "MATH\n2001");
assert.strictEqual(sandbox.formatNodeDisplayLabel("POLI-101"), "POLI\n101");
assert.strictEqual(sandbox.formatNodeDisplayLabel("IT001"), "IT001");

// Kiểm tra màu chữ trên đỉnh: đen (#0F172A) khi chưa xếp ca, trắng (#FFFFFF) khi đã có ca
const nodeColorFn = capturedConfig.style[0].style.color;
assert.strictEqual(typeof nodeColorFn, "function");
assert.strictEqual(nodeColorFn({ data: () => 0 }), "#0F172A");
assert.strictEqual(nodeColorFn({ data: () => null }), "#0F172A");
assert.strictEqual(nodeColorFn({ data: () => 1 }), "#FFFFFF");

// Kiểm tra chặn công bố lịch thi khi kỳ thi chưa xếp lịch (khoi_tao) và hiển thị banner lỗi
vm.runInContext(`
  activeExamId = 1;
  activeExamStatus = "khoi_tao";
  currentShiftByNode = { IT001: 0, IT002: 0 };
`, sandbox);
sandbox.publishCurrentExamSchedule();
assert.strictEqual(elements["graph-feedback-banner"].classList.contains("hidden"), false);
assert.strictEqual(elements["graph-feedback-banner"].classList.contains("is-error"), true);
assert.ok(elements["graph-feedback-text"].textContent.includes("chưa được xếp lịch"));
sandbox.hideGraphFeedback();
assert.strictEqual(elements["graph-feedback-banner"].classList.contains("hidden"), true);

// Kiểm tra thanh chạy từng bước DSatur & Welsh-Powell (không ghi đè currentShiftByNode thật)
// đồng thời đồng bộ thanh chú giải & khóa lọc khi đang phát animation
const savedShiftsBeforeDemo = JSON.stringify(vm.runInContext("currentShiftByNode", sandbox));
sandbox.setDemoAlgorithm("DSATUR");
assert.strictEqual(elements["demo-step-counter"].textContent, "Bước 0 / 10");
sandbox.stepDemoNext();
assert.strictEqual(elements["demo-step-counter"].textContent, "Bước 1 / 10");
const firstStep = vm.runInContext("demoPlayerState.steps[0]", sandbox);
assert.strictEqual(sandbox.getNodeShift(firstStep.nodeId), firstStep.shift);
// Khi đang tự phát (playing = true), nút lọc chú giải bị khóa và filterGraphByShift trả null
vm.runInContext("demoPlayerState.playing = true; renderGraphLegend();", sandbox);
assert.strictEqual(sandbox.filterGraphByShift(firstStep.shift), null);
assert.ok(elements["graph-legend-buttons"].children.every((btn) => btn.disabled === true));
// Khi tạm dừng (pauseDemoPlayback), nút lọc chú giải mở khóa và lọc đúng ca đang hiển thị
sandbox.pauseDemoPlayback();
assert.ok(elements["graph-legend-buttons"].children.every((btn) => btn.disabled === false));
assert.strictEqual(sandbox.filterGraphByShift(firstStep.shift), firstStep.shift);
sandbox.seekDemoStep(4);
assert.strictEqual(elements["demo-step-counter"].textContent, "Bước 4 / 10");
sandbox.stepDemoPrev();
assert.strictEqual(elements["demo-step-counter"].textContent, "Bước 3 / 10");
sandbox.setDemoAlgorithm("WELSH_POWELL");
sandbox.stepDemoNext();
assert.strictEqual(elements["demo-step-counter"].textContent, "Bước 1 / 10");
sandbox.restoreSavedGraphSchedule();
assert.strictEqual(elements["demo-step-counter"].textContent, "Bước 0 / 10");
assert.strictEqual(JSON.stringify(vm.runInContext("currentShiftByNode", sandbox)), savedShiftsBeforeDemo);

// Kiểm tra click node & click edge cập nhật Inspector
eventHandlers["tap:node"]({ target: { id: () => "COMP1712" } });
assert.strictEqual(elements["graph-inspector-heading"].textContent, "Học máy ứng dụng");
assert.strictEqual(elements["graph-inspector-badge"].textContent, "Mã học phần: COMP1712 (Ca 2)");
const inspectorLabels = elements["graph-inspector-details"].children.map((li) => li.children[0].textContent);
const inspectorValues = elements["graph-inspector-details"].children.map((li) => li.children[1].textContent);
assert.ok(!inspectorLabels.includes("Tên học phần"));
assert.ok(inspectorLabels.includes("Số môn cần chọn khác ca"));
assert.ok(!inspectorLabels.includes("Độ bão hòa DSatur"));
assert.ok(!inspectorLabels.includes("Xung đột mạnh nhất"));
assert.ok(inspectorLabels.includes("Mã phòng"));
assert.strictEqual(inspectorValues[inspectorLabels.indexOf("Số môn cần chọn khác ca")], "1 môn");
assert.strictEqual(inspectorValues[inspectorLabels.indexOf("Mã phòng")], "C301, C302");

eventHandlers["tap:edge"]({ target: { data: () => ({ source: "COMP1016", target: "COMP1701", weight: 42 }) } });
assert.strictEqual(
  elements["graph-inspector-heading"].textContent,
  "Cấu trúc dữ liệu - Lý thuyết đồ thị và ứng dụng"
);
assert.strictEqual(elements["graph-inspector-badge"].textContent, "COMP1016 - COMP1701");

// Kiểm tra chọn đỉnh COMP1010 rồi chọn cạnh COMP1016-COMP1018 (e3):
// cạnh e3 + 2 đỉnh đầu mút COMP1016, COMP1018 phải sáng lên (không bị mờ),
// còn cụm đỉnh cũ COMP1010, COMP1332, COMP1017 phải chuyển sang mờ.
eventHandlers["tap:node"]({ target: mockCy.getElementById("COMP1010") });
assert.ok(mockCy.getElementById("COMP1010").hasClass("highlighted"));
assert.ok(mockCy.getElementById("COMP1332").hasClass("highlighted"));
assert.ok(mockCy.getElementById("COMP1017").hasClass("highlighted"));
assert.ok(mockCy.getElementById("e3").hasClass("dimmed"));

eventHandlers["tap:edge"]({ target: mockCy.getElementById("e3") });
assert.strictEqual(elements["graph-inspector-badge"].textContent, "COMP1016 - COMP1018");
assert.ok(mockCy.getElementById("e3").hasClass("highlighted"), "Cạnh đang chọn phải sáng lên");
assert.ok(!mockCy.getElementById("e3").hasClass("dimmed"), "Cạnh đang chọn không được bị mờ");
assert.ok(mockCy.getElementById("COMP1016").hasClass("highlighted"), "Đỉnh đầu mút COMP1016 phải sáng lên");
assert.ok(mockCy.getElementById("COMP1018").hasClass("highlighted"), "Đỉnh đầu mút COMP1018 phải sáng lên");
assert.ok(!mockCy.getElementById("COMP1010").hasClass("highlighted"), "Đỉnh chọn trước đó (COMP1010) không được giữ sáng");
assert.ok(mockCy.getElementById("COMP1010").hasClass("dimmed"), "Đỉnh không liên quan (COMP1010) phải mờ đi");
assert.ok(!elements["btn-graph-clear-focus"].classList.contains("hidden"));

sandbox.clearGraphHighlight();
assert.ok(!mockCy.getElementById("e3").hasClass("highlighted"));
assert.ok(!mockCy.getElementById("COMP1010").hasClass("dimmed"));
assert.ok(elements["btn-graph-clear-focus"].classList.contains("hidden"));

// Kiểm tra tính góc gần nhất & hút bảng Inspector sang 4 góc trong khung đồ thị
assert.strictEqual(sandbox.resolveNearestInspectorCorner(20, 20, 340, 180, 1200, 600), "top-left");
assert.strictEqual(sandbox.resolveNearestInspectorCorner(820, 20, 340, 180, 1200, 600), "top-right");
assert.strictEqual(sandbox.resolveNearestInspectorCorner(20, 380, 340, 180, 1200, 600), "bottom-left");
assert.strictEqual(sandbox.resolveNearestInspectorCorner(820, 380, 340, 180, 1200, 600), "bottom-right");

assert.strictEqual(sandbox.snapInspectorToCorner("bottom-left", false), "bottom-left");
assert.strictEqual(elements["graph-inspector-panel"].attrs["data-corner"], "bottom-left");
assert.ok(elements["graph-inspector-panel"].classList.contains("bottom-14"));
assert.ok(elements["graph-inspector-panel"].classList.contains("left-4"));
assert.ok(!elements["graph-inspector-panel"].classList.contains("top-4"));
assert.ok(!elements["graph-inspector-panel"].classList.contains("right-4"));

// Kiểm tra bấm thuật toán Welsh-Powell / DSatur tự động chạy mô phỏng tô màu 0 xung đột
const wpRes = sandbox.selectGraphAlgorithm("WELSH_POWELL");
assert.strictEqual(wpRes.conflicts, 0, "Welsh-Powell không được có cạnh cùng màu");
assert.ok(elements["graph-status-banner"].textContent.includes("Welsh-Powell"));
assert.ok(elements["graph-status-banner"].textContent.includes("Bước 1/10"));
assert.strictEqual(elements["btn-algo-welsh-powell"].attrs["aria-pressed"], "true");

const dsRes = sandbox.selectGraphAlgorithm("DSATUR");
assert.strictEqual(dsRes.conflicts, 0, "DSatur không được có cạnh cùng màu");
assert.strictEqual(dsRes.steps.length, 10, "Phải có đúng 10 bước mô phỏng tô màu");
assert.ok(elements["graph-status-banner"].textContent.includes("DSatur"));
assert.ok(elements["graph-status-banner"].textContent.includes("Bước 1/10"));
const prevCleared = clearedIntervals.length;
sandbox.focusGraphNode("COMP1016");
assert.ok(clearedIntervals.length > prevCleared, "Click đỉnh khi đang mô phỏng phải dừng interval cũ");
const runRes = sandbox.runAutoSchedule();
assert.strictEqual(runRes.conflicts, 0);
assert.ok(elements["graph-status-banner"].textContent.includes("DSatur"));

// Kiểm tra tìm kiếm đỉnh & lọc theo ca thi
elements["graph-node-search"].value = "COMP1011";
const foundId = sandbox.searchGraphNode("COMP1011");
assert.strictEqual(foundId, "COMP1011");
assert.ok(elements["graph-inspector-badge"].textContent.includes("COMP1011"));
assert.strictEqual(sandbox.searchGraphNode("KHONG_TON_TAI"), null);
assert.ok(elements["btn-graph-clear-focus"].classList.contains("hidden"));

const filteredShift = sandbox.filterGraphByShift(1);
assert.strictEqual(filteredShift, 1);
assert.ok(elements["graph-status-banner"].textContent.includes("Ca 1"));
elements["graph-node-search"].value = "COMP1011";
sandbox.clearGraphHighlight();
assert.ok(elements["btn-graph-clear-focus"].classList.contains("hidden"));
assert.strictEqual(elements["graph-node-search"].value, "");

// Kiểm tra chấm tròn Legend 'Chưa xếp ca' đồng bộ nền trắng viền đen với node chưa tô màu
const uncoloredLegendInfo = sandbox.getShiftColorInfo(0);
assert.ok(uncoloredLegendInfo.dotClass.includes("bg-white"));
assert.ok(uncoloredLegendInfo.dotClass.includes("border-slate-900"));
"""
    res = subprocess.run(
        ["node", "-e", script],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"Node runtime graph UI test failed:\n{res.stderr or res.stdout}"


if __name__ == "__main__":
    test_graph_html_elements()
    test_graph_js_structure_and_xss()
    test_graph_js_runtime_10_nodes_15_edges_and_zoom_pan()
    print("ALL GRAPH UI TESTS PASSED!")
