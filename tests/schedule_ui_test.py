"""
Kiểm tra thanh hợp nhất chọn thuật toán (DSatur / Welsh-Powell), chạy mô phỏng từng bước
và lưu lịch thi vào CSDL trên web/graph.html & web/js/admin/graph.js (UC08 UI).
"""

from pathlib import Path
import re
import shutil
import subprocess

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
GRAPH_HTML = WEB_DIR / "graph.html"
GRAPH_JS = WEB_DIR / "js" / "admin" / "graph.js"


def test_unified_schedule_player_html_elements():
    """Kiểm tra thanh điều khiển hợp nhất có đủ chọn thuật toán, phát từng bước và Lưu lịch thi."""
    html = GRAPH_HTML.read_text(encoding="utf-8")

    for marker in [
        'id="graph-demo-player"',
        'id="demo-algo-dsatur"',
        'id="demo-algo-wp"',
        'id="btn-demo-play"',
        'id="btn-demo-save-schedule"',
        'onclick="saveCurrentAlgorithmSchedule()"',
        'id="demo-save-label"',
        'id="btn-demo-restore"',
        'id="btn-publish-schedule"',
    ]:
        assert marker in html, f"Thiếu phần tử UI xếp lịch hợp nhất trong graph.html: {marker}"

    assert 'id="btn-run-schedule"' not in html, "Đã gỡ nút Xếp lịch thi tự động thừa trên header"
    assert 'id="schedule-run-modal"' not in html, "Đã gỡ modal xếp lịch thừa"

    no_comments = re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL)
    assert "UC08" not in no_comments, "Không để mã UC08 hiển thị trực tiếp ngoài comment HTML"


def test_schedule_js_xss_and_symbols():
    """Kiểm tra graph.js không dùng innerHTML và có đủ hàm lưu lịch thi từ thanh mô phỏng."""
    js = GRAPH_JS.read_text(encoding="utf-8")
    assert "innerHTML" not in js, "web/js/admin/graph.js không được dùng innerHTML"

    for symbol in [
        "function setDemoAlgorithm",
        "function toggleDemoPlayback",
        "function saveCurrentAlgorithmSchedule",
        "function restoreSavedGraphSchedule",
        "function publishCurrentExamSchedule",
    ]:
        assert symbol in js, f"Thiếu hàm bắt buộc trong graph.js: {symbol}"


def test_unified_schedule_save_runtime_behavior():
    """Kiểm thử runtime Node.js cho luồng chọn thuật toán -> Lưu lịch thi -> gọi POST /schedule + GET /graph."""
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
    toggle: (c, force) => (force === undefined ? (set.has(c) ? (set.delete(c), false) : (set.add(c), true)) : (force ? set.add(c) : set.delete(c), Boolean(force))),
    contains: (c) => set.has(c),
  };
};

const makeEl = (tag = "div", classes = []) => ({
  tagName: tag.toUpperCase(),
  classList: makeClassList(classes),
  children: [],
  attributes: {},
  textContent: "",
  value: "",
  disabled: false,
  title: "",
  setAttribute(k, v) { this.attributes[k] = String(v); },
  getAttribute(k) { return this.attributes[k] ?? null; },
  appendChild(c) { this.children.push(c); return c; },
  append(...nodes) { nodes.forEach((n) => this.appendChild(n)); },
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); },
});

const elements = {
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
  "btn-demo-save-schedule": makeEl("button"),
  "demo-save-label": makeEl("span"),
  "btn-demo-restore": makeEl("button", ["hidden"]),
  "btn-publish-schedule": makeEl("button"),
  "btn-publish-schedule-label": makeEl("span"),
  "btn-unpublish-schedule": makeEl("button", ["hidden"]),
  "graph-feedback-banner": makeEl("div", ["hidden"]),
  "graph-feedback-text": makeEl("span"),
  "graph-legend-buttons": makeEl("div"),
  "graph-legend-summary": makeEl("span"),
  "graph-inspector-heading": makeEl("h3"),
  "graph-inspector-badge": makeEl("span"),
  "graph-inspector-details": makeEl("ul"),
};

const apiCalls = [];
const sandbox = {
  console,
  setTimeout: () => 1,
  clearTimeout: () => {},
  setInterval: () => 1,
  clearInterval: () => {},
  document: {
    getElementById: (id) => elements[id] || null,
    createElement: (tag) => makeEl(tag),
    querySelectorAll: () => [],
    addEventListener: () => {},
  },
  window: {},
  apiFetch: async (path, opts) => {
    apiCalls.push({ path, opts });
    if (opts && opts.method === "POST" && path === "/exams/7/schedule") {
      return { total_shifts: 3, algorithm: opts.body.algorithm };
    }
    if (path === "/exams/7/graph") {
      return {
        nodes: [{ data: { id: "COMP1010", label: "COMP1010", shift: 1, degree: 1, rooms: ["A101"] } }],
        edges: [],
      };
    }
    return {};
  },
};

const code = fs.readFileSync("web/js/admin/graph.js", "utf8");
const context = vm.createContext(sandbox);
vm.runInContext(code, context);

(async () => {
  vm.runInContext(`
    activeExamId = 7;
    activeExamCode = "KTHK1_2026";
    activeExamStatus = "khoi_tao";
    graphExamOptions = [{ id: 7, ma_ky_thi: "KTHK1_2026", trang_thai: "khoi_tao" }];
    currentGraphElements = [{ data: { id: "COMP1010", label: "COMP1010", shift: 0, degree: 1 } }];
    syncDemoPlayerWithGraph();
  `, context);

  context.setDemoAlgorithm("WELSH_POWELL");
  const saved = await context.saveCurrentAlgorithmSchedule();
  assert.ok(saved);
  assert.strictEqual(apiCalls[0].path, "/exams/7/schedule");
  assert.strictEqual(apiCalls[0].opts.method, "POST");
  assert.strictEqual(apiCalls[0].opts.body.algorithm, "WELSH_POWELL");
  assert.strictEqual(apiCalls[1].path, "/exams/7/graph");
  assert.strictEqual(vm.runInContext("activeExamStatus", context), "da_xep_lich");
  assert.strictEqual(elements["graph-feedback-banner"].classList.contains("is-success"), true);
  assert.ok(elements["graph-feedback-text"].textContent.includes("Welsh-Powell"));

  // Khi kỳ thi đã công bố -> nút Lưu lịch thi bị vô hiệu hóa và chặn gọi API
  vm.runInContext(`
    activeExamStatus = "cong_bo";
    updatePublishButtonState();
  `, context);
  assert.strictEqual(elements["btn-demo-save-schedule"].disabled, true);
  const before = apiCalls.length;
  const blocked = await context.saveCurrentAlgorithmSchedule();
  assert.strictEqual(blocked, null);
  assert.strictEqual(apiCalls.length, before);

  console.log("UNIFIED SCHEDULE PLAYER RUNTIME OK");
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
        encoding="utf-8",
        check=False,
    )
    assert res.returncode == 0, f"Node runtime schedule test failed:\n{res.stdout}\n{res.stderr}"
    assert "UNIFIED SCHEDULE PLAYER RUNTIME OK" in res.stdout


if __name__ == "__main__":
    test_unified_schedule_player_html_elements()
    test_schedule_js_xss_and_symbols()
    test_unified_schedule_save_runtime_behavior()
    print("ALL SCHEDULE UI TESTS PASSED!")
