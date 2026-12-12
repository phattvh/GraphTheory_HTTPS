"""Kiểm thử tự động tiện ích HTTP Client dùng chung web/js/core/api.js."""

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


def test_api_js_exists_and_xss_clean():
    api_js_path = WEB_DIR / "js" / "core" / "api.js"
    assert api_js_path.is_file(), f"Thiếu file bắt buộc: {api_js_path}"
    content = api_js_path.read_text(encoding="utf-8")
    for token in [
        "class ApiRequestError",
        "function resolveApiUrl",
        "async function apiFetch",
        "function apiGet",
        "function apiPost",
        "function apiPut",
        "function apiDelete",
    ]:
        assert token in content, f"web/js/core/api.js thiếu thành phần: {token}"
    assert "innerHTML" not in content, "web/js/core/api.js không được chứa innerHTML"


def test_api_js_runtime_behavior():
    if not shutil.which("node"):
        return

    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

class MockFormData {
  constructor() { this.items = []; }
  append(k, v) { this.items.push([k, v]); }
}

const store = new Map();
let lastFetchCall = null;
let mockResponder = async () => ({
  ok: true,
  status: 200,
  headers: { get: () => "application/json" },
  json: async () => ({ ok: true }),
});

const sandbox = {
  localStorage: {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
  },
  window: { location: { pathname: "/index.html", search: "", href: "/index.html" } },
  document: { addEventListener: () => {} },
  URLSearchParams,
  FormData: MockFormData,
  AbortController,
  setTimeout,
  clearTimeout,
  atob: (b64) => Buffer.from(b64, "base64").toString("binary"),
  TextDecoder,
  Uint8Array,
  fetch: async (url, init) => {
    lastFetchCall = { url, init };
    return mockResponder(url, init);
  },
};

vm.createContext(sandbox);
vm.runInContext(fs.readFileSync("web/js/core/auth.js", "utf8"), sandbox);
vm.runInContext(fs.readFileSync("web/js/core/api.js", "utf8"), sandbox);

const makeJwt = (payload) => {
  const b64u = (obj) => Buffer.from(JSON.stringify(obj), "utf8").toString("base64url");
  return `${b64u({ alg: "HS256", typ: "JWT" })}.${b64u(payload)}.sig`;
};

(async () => {
  const now = Math.floor(Date.now() / 1000);
  const adminJwt = makeJwt({ sub: "admin", vai_tro: "admin", exp: now + 3600 });
  sandbox.saveAuthSession({ access_token: adminJwt });

  // 1. JSON POST auto-prefixes /api/v1, attaches Bearer JWT & serializes JSON body
  const created = await sandbox.apiPost("/mon-hoc", { ma_mon: "COMP1701", ten_mon: "Đồ thị" });
  assert.strictEqual(created.ok, true);
  assert.strictEqual(lastFetchCall.url, "/api/v1/mon-hoc");
  assert.strictEqual(lastFetchCall.init.method, "POST");
  assert.strictEqual(lastFetchCall.init.headers.Authorization, `Bearer ${adminJwt}`);
  assert.strictEqual(lastFetchCall.init.headers["Content-Type"], "application/json");
  assert.strictEqual(lastFetchCall.init.body, JSON.stringify({ ma_mon: "COMP1701", ten_mon: "Đồ thị" }));

  // 2. FormData upload strips Content-Type so browser sets multipart boundary automatically
  const fd = new MockFormData();
  fd.append("file", "dummy.csv");
  await sandbox.apiPost("/api/v1/import/sinh_vien", fd, { headers: { "Content-Type": "multipart/form-data" } });
  assert.strictEqual(lastFetchCall.url, "/api/v1/import/sinh_vien");
  assert.strictEqual(lastFetchCall.init.headers["Content-Type"], undefined);
  assert.strictEqual(lastFetchCall.init.body, fd);

  // 3. 204 No Content returns null cleanly
  mockResponder = async () => ({
    ok: true,
    status: 204,
    headers: { get: () => "" },
  });
  const delRes = await sandbox.apiDelete("/mon-hoc/5");
  assert.strictEqual(delRes, null);

  // 4. 401 Unauthorized clears session and redirects to /login.html
  mockResponder = async () => ({
    ok: false,
    status: 401,
    headers: { get: () => "application/json" },
    json: async () => ({ detail: "Phiên đăng nhập đã hết hạn." }),
  });
  let caught401 = null;
  try {
    await sandbox.apiGet("/auth/me");
  } catch (err) {
    caught401 = err;
  }
  assert.ok(caught401 && caught401.status === 401);
  assert.strictEqual(store.has("access_token"), false);
  assert.strictEqual(sandbox.window.location.href, "/login.html");

  // 5. Timeout triggers AbortController and throws ApiRequestError with isTimeout=true
  mockResponder = (_url, init) =>
    new Promise((_resolve, reject) => {
      init.signal.addEventListener("abort", () => {
        const abortErr = new Error("Aborted");
        abortErr.name = "AbortError";
        reject(abortErr);
      });
    });
  let caughtTimeout = null;
  try {
    await sandbox.apiGet("/ky-thi", { timeoutMs: 25 });
  } catch (err) {
    caughtTimeout = err;
  }
  assert.ok(caughtTimeout && caughtTimeout.isTimeout === true);

  // 6. Structured FastAPI detail object ({ detail: { message: "..." } }) is extracted cleanly
  mockResponder = async () => ({
    ok: false,
    status: 400,
    headers: { get: () => "application/json" },
    json: async () => ({ detail: { message: "Định dạng xuất chỉ hỗ trợ 'csv' hoặc 'xlsx'." } }),
  });
  let caughtStructured = null;
  try {
    await sandbox.apiFetch("/export/mon_hoc?format=pdf", {
      method: "GET",
      parseJson: false,
      headers: { Accept: "*/*" },
    });
  } catch (err) {
    caughtStructured = err;
  }
  assert.ok(caughtStructured && caughtStructured.status === 400);
  assert.strictEqual(caughtStructured.message, "Định dạng xuất chỉ hỗ trợ 'csv' hoặc 'xlsx'.");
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
    assert res.returncode == 0, f"Node runtime api.js test failed:\n{res.stderr or res.stdout}"


def test_caddy_serves_api_js_if_running():
    try:
        with urllib.request.urlopen(BASE_URL + "/js/core/api.js", context=SSL_CTX, timeout=3) as resp:
            body = resp.read().decode("utf-8")
            assert resp.status == 200
            assert "async function apiFetch" in body
        with urllib.request.urlopen(BASE_URL + "/js/core/motion.js", context=SSL_CTX, timeout=3) as resp:
            motion_body = resp.read().decode("utf-8")
            assert resp.status == 200
            assert "httpsMotion" in motion_body
    except urllib.error.HTTPError:
        raise
    except urllib.error.URLError:
        pass


def test_pinned_cdn_sri_and_html_script_wiring():
    """Đảm bảo mọi thư viện jsDelivr cố định phiên bản đều có SRI sha384 và các trang đều nạp api.js / motion.js."""
    sri_pages = {
        "index.html": 1,
        "login.html": 1,
        "student.html": 3,
        "graph.html": 2,
        "stats.html": 2,
        "calendar.html": 3,
    }
    gsap_script_tag = (
        'src="https://cdn.jsdelivr.net/npm/gsap@3.15.1/dist/gsap.min.js" '
        'integrity="sha384-3vCAhD+a3BOliP3QqjQINn6ZWiZxoqu0WFxX5ZQZgqekDZuSb1mJBrrLMmu94H8f" '
        'crossorigin="anonymous"'
    )
    for filename, expected_count in sri_pages.items():
        html = (WEB_DIR / filename).read_text(encoding="utf-8")
        assert html.count('integrity="sha384-') == expected_count, (
            f"{filename} thiếu hoặc lệch số lượng mã băm SRI sha384 trên script CDN"
        )
        assert html.count('crossorigin="anonymous"') == expected_count, (
            f"{filename} thiếu hoặc lệch số lượng crossorigin='anonymous' đi kèm SRI"
        )
        assert gsap_script_tag in html, f"{filename} thiếu script GSAP 3.15.1 có SRI sha384"
        assert 'src="/js/core/motion.js"' in html, f"{filename} chưa nhúng /js/core/motion.js"

    for page in ("index.html", "calendar.html", "graph.html", "stats.html", "student.html"):
        html = (WEB_DIR / page).read_text(encoding="utf-8")
        assert 'src="/js/core/api.js"' in html, f"{page} chưa nhúng /js/core/api.js"


def test_motion_js_xss_and_runtime_guards():
    """Đảm bảo motion.js không chứa innerHTML, an toàn khi thiếu GSAP và tôn trọng prefers-reduced-motion."""
    motion_js_path = WEB_DIR / "js" / "core" / "motion.js"
    assert motion_js_path.is_file(), f"Thiếu file bắt buộc: {motion_js_path}"
    content = motion_js_path.read_text(encoding="utf-8")
    assert "innerHTML" not in content, "web/js/core/motion.js không được chứa innerHTML"
    assert "matchMedia" in content, "web/js/core/motion.js phải dùng gsap.matchMedia()"
    assert "prefers-reduced-motion: no-preference" in content

    if not shutil.which("node"):
        return

    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const motionSrc = fs.readFileSync("web/js/core/motion.js", "utf8");

// 1. Khi không có window.gsap (ví dụ môi trường test/CDN chậm), mọi helper phải an toàn (no-op)
const noGsapSandbox = {
  window: {},
  document: {
    readyState: "loading",
    addEventListener: () => {},
  },
};
vm.createContext(noGsapSandbox);
vm.runInContext(motionSrc, noGsapSandbox);
assert.ok(noGsapSandbox.window.httpsMotion);
noGsapSandbox.window.httpsMotion.animateModalOpen({ firstElementChild: {} });
noGsapSandbox.window.httpsMotion.animatePanelSwitch({});
noGsapSandbox.window.httpsMotion.killModalTweens({ firstElementChild: {} });

// 2. Khi prefers-reduced-motion: reduce bật, matchMedia không chạy tween
let tweenCallsReduced = 0;
const reducedSandbox = {
  window: {
    gsap: {
      matchMedia: () => ({
        add: (_query, _cb) => {},
      }),
      fromTo: () => { tweenCallsReduced += 1; },
      killTweensOf: () => {},
      set: () => {},
    },
  },
  document: {
    readyState: "loading",
    addEventListener: () => {},
  },
};
vm.createContext(reducedSandbox);
vm.runInContext(motionSrc, reducedSandbox);
reducedSandbox.window.httpsMotion.animateModalOpen({ firstElementChild: { id: "panel" } });
reducedSandbox.window.httpsMotion.animatePanelSwitch({ id: "crud-panel-mon_hoc" });
assert.strictEqual(tweenCallsReduced, 0);

// 3. Khi prefers-reduced-motion: no-preference bật, chỉ tween GPU props + clearProps + killTweensOf
const fromToCalls = [];
const killedTargets = [];
const activeSandbox = {
  window: {
    gsap: {
      matchMedia: () => ({
        add: (query, cb) => {
          if (query === "(prefers-reduced-motion: no-preference)") cb();
        },
      }),
      fromTo: (target, fromVars, toVars) => {
        fromToCalls.push({ target, fromVars, toVars });
      },
      killTweensOf: (target) => {
        killedTargets.push(target);
      },
      set: () => {},
    },
  },
  document: {
    readyState: "loading",
    addEventListener: () => {},
  },
};
vm.createContext(activeSandbox);
vm.runInContext(motionSrc, activeSandbox);
const modalPanel = { id: "modal-panel" };
const modalWrap = { id: "course-crud-modal", firstElementChild: modalPanel };
activeSandbox.window.httpsMotion.animateModalOpen(modalWrap);
assert.strictEqual(fromToCalls.length, 1);
assert.strictEqual(fromToCalls[0].target, modalPanel);
assert.strictEqual(fromToCalls[0].toVars.clearProps, "transform,opacity");
assert.strictEqual(fromToCalls[0].toVars.overwrite, true);
for (const forbidden of ["width", "height", "top", "left"]) {
  assert.strictEqual(forbidden in fromToCalls[0].fromVars, false);
  assert.strictEqual(forbidden in fromToCalls[0].toVars, false);
}
activeSandbox.window.httpsMotion.killModalTweens(modalWrap);
assert.ok(killedTargets.includes(modalPanel));
assert.ok(killedTargets.includes(modalWrap));
"""
    res = subprocess.run(
        ["node", "-e", script],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"Node runtime motion.js test failed:\n{res.stderr or res.stdout}"


if __name__ == "__main__":
    test_api_js_exists_and_xss_clean()
    test_api_js_runtime_behavior()
    test_pinned_cdn_sri_and_html_script_wiring()
    test_motion_js_xss_and_runtime_guards()
    test_caddy_serves_api_js_if_running()
    print("ALL API CLIENT TESTS PASSED!")
