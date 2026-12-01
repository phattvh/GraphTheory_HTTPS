"""
Kiểm tra nút bấm "Xếp lịch thi tự động", modal chọn thuật toán (DSatur / Welsh-Powell)
và hiệu ứng loading khi chạy trên web/graph.html & web/js/admin/graph.js (UC08 UI - TV5 Ngày 9).
"""

from pathlib import Path
import re
import shutil
import subprocess

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
GRAPH_HTML = WEB_DIR / "graph.html"
GRAPH_JS = WEB_DIR / "js" / "admin" / "graph.js"


def test_schedule_modal_html_elements():
    """Kiểm tra đầy đủ phần tử HTML cho nút Xếp lịch thi tự động và modal chọn thuật toán."""
    html = GRAPH_HTML.read_text(encoding="utf-8")

    for marker in [
        'id="btn-run-schedule"',
        'onclick="openScheduleModal()"',
        "Xếp lịch thi tự động",
        'id="btn-algo-dsatur"',
        'id="btn-algo-welsh-powell"',
        'id="schedule-run-modal"',
        'id="schedule-run-form"',
        'id="schedule-exam-select"',
        'id="algo-radio-dsatur"',
        'value="DSATUR"',
        'id="algo-radio-welsh"',
        'value="WELSH_POWELL"',
        'id="schedule-loading-box"',
        'id="schedule-loading-title"',
        'id="schedule-submit-spinner"',
        'id="schedule-submit-label"',
        'id="schedule-modal-submit"',
        'id="schedule-form-error"',
        'id="schedule-form-status"',
    ]:
        assert marker in html, f"Thiếu phần tử UI xếp lịch trong graph.html: {marker}"

    no_comments = re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL)
    assert "UC08" not in no_comments, "Không để mã UC08 hiển thị trực tiếp ngoài comment HTML"


def test_schedule_js_xss_and_symbols():
    """Kiểm tra graph.js không dùng innerHTML và có đủ hàm xử lý modal xếp lịch + loading."""
    js = GRAPH_JS.read_text(encoding="utf-8")
    assert "innerHTML" not in js, "web/js/admin/graph.js không được dùng innerHTML"

    for symbol in [
        "function syncModalAlgorithmSelection",
        "function setScheduleLoadingState",
        "function loadScheduleExams",
        "function openScheduleModal",
        "function closeScheduleModal",
        "function handleScheduleModalBackdropClick",
        "function submitScheduleRun",
    ]:
        assert symbol in js, f"Thiếu hàm bắt buộc trong graph.js: {symbol}"


def test_schedule_modal_runtime_behavior():
    """Kiểm thử runtime Node.js cho modal chọn thuật toán, hiệu ứng loading và gọi API xếp lịch."""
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

const makeEl = (tag = "div", classes = []) => {
  const el = {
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
    setAttribute: (k, v) => {
      el.attrs[k] = String(v);
    },
    getAttribute: (k) => el.attrs[k] ?? null,
    append: (...nodes) => el.children.push(...nodes),
    appendChild: (node) => {
      el.children.push(node);
      if (node.tagName === "OPTION") el.options.push(node);
      return node;
    },
    replaceChildren: (...nodes) => {
      el.children = [...nodes];
      el.options = nodes.filter((n) => n && n.tagName === "OPTION");
    },
  };
  return el;
};

const examSelect = makeEl("select");
const defaultOpt = makeEl("option");
defaultOpt.value = "1";
defaultOpt.textContent = "KTHK1_2026 — Thi Cuối Kỳ HK1";
examSelect.appendChild(defaultOpt);
examSelect.value = "1";

const elements = {
  "btn-algo-dsatur": makeEl("button"),
  "btn-algo-welsh-powell": makeEl("button"),
  "algo-radio-dsatur": makeEl("input"),
  "algo-radio-welsh": makeEl("input"),
  "schedule-run-modal": makeEl("div", ["hidden"]),
  "schedule-exam-select": examSelect,
  "schedule-loading-box": makeEl("div", ["hidden"]),
  "schedule-loading-title": makeEl("div"),
  "schedule-submit-spinner": makeEl("span", ["hidden"]),
  "schedule-submit-label": makeEl("span"),
  "schedule-modal-submit": makeEl("button"),
  "btn-cancel-schedule-modal": makeEl("button"),
  "btn-close-schedule-modal": makeEl("button"),
  "schedule-form-error": makeEl("p", ["hidden"]),
  "schedule-form-status": makeEl("p", ["hidden"]),
  "graph-legend-buttons": makeEl("div"),
  "graph-inspector-heading": makeEl("h2"),
  "graph-inspector-badge": makeEl("span"),
  "graph-inspector-details": makeEl("ul"),
};
elements["algo-radio-dsatur"].checked = true;

const fetchCalls = [];
let resolveScheduleFetch = null;
let fetchMode = "pending";

const mockFetch = (url, options = {}) => {
  fetchCalls.push({ url, options });
  if (url === "/api/v1/ky-thi") {
    return Promise.resolve({
      ok: true,
      json: () =>
        Promise.resolve([
          { id: 1, ma_ky_thi: "KTHK1_2026", ten_ky_thi: "Thi Cuối Kỳ HK1 (2026 - 2027)" },
          { id: 2, ma_ky_thi: "KTHK2_2026", ten_ky_thi: "Thi Cuối Kỳ HK2 (2026 - 2027)" },
        ]),
    });
  }
  if (url.endsWith("/schedule")) {
    if (fetchMode === "pending") {
      return new Promise((resolve) => {
        resolveScheduleFetch = resolve;
      });
    }
    if (fetchMode === "http_error") {
      return Promise.resolve({
        ok: false,
        status: 403,
        json: () => Promise.resolve({ detail: "Chỉ Admin mới có quyền xếp lịch" }),
      });
    }
  }
  return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) });
};

const context = {
  console,
  fetch: mockFetch,
  getAccessToken: () => "jwt-admin-token",
  window: {},
  document: {
    body: { classList: makeClassList() },
    getElementById: (id) => elements[id] || null,
    createElement: (tag) => makeEl(tag),
    addEventListener: () => {},
  },
};

vm.createContext(context);
const code = fs.readFileSync(process.argv[1], "utf8");
vm.runInContext(code, context);

(async () => {
  // 1. Mở modal & tải danh sách kỳ thi
  context.openScheduleModal();
  assert.strictEqual(elements["schedule-run-modal"].classList.contains("hidden"), false);
  assert.strictEqual(context.document.body.classList.contains("overflow-hidden"), true);
  await new Promise((r) => setTimeout(r, 10));
  assert.strictEqual(examSelect.options.length, 2);
  assert.strictEqual(examSelect.options[1].value, "2");

  // 2. Chọn thuật toán Welsh-Powell trong modal
  context.syncModalAlgorithmSelection("WELSH_POWELL");
  assert.strictEqual(elements["algo-radio-welsh"].checked, true);
  assert.strictEqual(elements["btn-algo-welsh-powell"].getAttribute("aria-pressed"), "true");
  assert.strictEqual(elements["btn-algo-dsatur"].getAttribute("aria-pressed"), "false");

  // 3. Kiểm tra hiệu ứng loading khi đang chạy
  fetchMode = "pending";
  const runPromise = context.submitScheduleRun({ preventDefault: () => {} });
  assert.strictEqual(elements["schedule-loading-box"].classList.contains("hidden"), false);
  assert.strictEqual(elements["schedule-submit-spinner"].classList.contains("hidden"), false);
  assert.strictEqual(elements["schedule-submit-label"].textContent, "Đang xếp lịch...");
  assert.strictEqual(elements["schedule-modal-submit"].disabled, true);
  assert.strictEqual(elements["btn-cancel-schedule-modal"].disabled, true);
  assert.strictEqual(elements["schedule-loading-title"].textContent.includes("Welsh–Powell"), true);

  // Không cho đóng modal khi đang chạy
  context.closeScheduleModal();
  assert.strictEqual(elements["schedule-run-modal"].classList.contains("hidden"), false);

  // Hoàn tất response từ API
  resolveScheduleFetch({
    ok: true,
    json: () =>
      Promise.resolve({
        so_ca_thi: 5,
        thoi_gian_ms: 9.8,
        hop_le: true,
      }),
  });
  const result = await runPromise;
  assert.strictEqual(result.so_ca_thi, 5);
  assert.strictEqual(elements["schedule-loading-box"].classList.contains("hidden"), true);
  assert.strictEqual(elements["schedule-submit-spinner"].classList.contains("hidden"), true);
  assert.strictEqual(elements["schedule-modal-submit"].disabled, false);
  assert.strictEqual(elements["schedule-form-status"].classList.contains("hidden"), false);
  assert.strictEqual(elements["schedule-form-status"].textContent.includes("5 ca thi"), true);

  const postCall = fetchCalls.find((c) => c.url === "/api/v1/exams/1/schedule");
  assert.ok(postCall, "Phải gọi POST /api/v1/exams/1/schedule");
  assert.strictEqual(postCall.options.method, "POST");
  assert.strictEqual(postCall.options.headers.Authorization, "Bearer jwt-admin-token");
  assert.deepStrictEqual(JSON.parse(postCall.options.body), { algorithm: "WELSH_POWELL" });

  // 4. Kiểm tra xử lý lỗi HTTP 403 -> tắt loading & hiện thông báo lỗi
  fetchMode = "http_error";
  await context.submitScheduleRun({ preventDefault: () => {} });
  assert.strictEqual(elements["schedule-loading-box"].classList.contains("hidden"), true);
  assert.strictEqual(elements["schedule-modal-submit"].disabled, false);
  assert.strictEqual(elements["schedule-form-error"].classList.contains("hidden"), false);
  assert.strictEqual(
    elements["schedule-form-error"].textContent,
    "Chỉ Admin mới có quyền xếp lịch"
  );

  // 5. Đóng modal sau khi chạy xong
  context.closeScheduleModal();
  assert.strictEqual(elements["schedule-run-modal"].classList.contains("hidden"), true);
  assert.strictEqual(context.document.body.classList.contains("overflow-hidden"), false);
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
    result = subprocess.run(
        ["node", "-e", script, str(GRAPH_JS)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"Node test thất bại:\n{result.stderr}\n{result.stdout}"


if __name__ == "__main__":
    test_schedule_modal_html_elements()
    test_schedule_js_xss_and_symbols()
    test_schedule_modal_runtime_behavior()
    print("[PASS] ALL SCHEDULE UI TESTS PASSED 100%!")

