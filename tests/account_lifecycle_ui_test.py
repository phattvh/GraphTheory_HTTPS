"""Kiểm thử tự động Mục 1 — Quản lý tài khoản & Đổi/Reset mật khẩu (UI + JS + cú pháp backend).

Kiểm tra:
1. Nút Đổi mật khẩu xuất hiện trên cả Admin header (layout.js) và Student header (student.html).
2. Checkbox tự động tạo tài khoản sinh viên xuất hiện trong modal Thêm SV & modal Import (index.html).
3. Modal Đổi mật khẩu thuần DOM trong auth.js hoạt động chuẩn (validate độ dài, xác nhận khớp, gọi POST /auth/change-password).
4. crud.js gửi tao_tai_khoan khi tạo SV / import SV, có nút Reset MK gọi POST /sinh-vien/{id}/reset-password, không dùng innerHTML.
5. Cú pháp Python hợp lệ trên các file backend liên quan.
"""

from pathlib import Path
import py_compile
import subprocess

ROOT_DIR = Path(__file__).resolve().parent.parent


def test_html_and_layout_markers() -> None:
    index_html = (ROOT_DIR / "web/index.html").read_text(encoding="utf-8")
    student_html = (ROOT_DIR / "web/student.html").read_text(encoding="utf-8")
    layout_js = (ROOT_DIR / "web/js/admin/layout.js").read_text(encoding="utf-8")

    assert 'id="sv-form-create-account"' in index_html
    assert 'id="sv-create-account-wrap"' in index_html
    assert 'id="import-create-student-accounts"' in index_html
    assert 'id="import-create-accounts-wrap"' in index_html

    assert 'id="btn-admin-change-password"' in layout_js
    assert 'onclick="openChangePasswordModal()"' in layout_js

    assert 'id="btn-student-change-password"' in student_html
    assert 'onclick="openChangePasswordModal()"' in student_html


def test_backend_python_syntax_and_endpoints() -> None:
    files = [
        ROOT_DIR / "backend/schemas/auth.py",
        ROOT_DIR / "backend/routers/auth.py",
        ROOT_DIR / "backend/schemas/master_data.py",
        ROOT_DIR / "backend/routers/master_data.py",
        ROOT_DIR / "backend/routers/import_export.py",
    ]
    for path in files:
        py_compile.compile(str(path), doraise=True)

    auth_router = (ROOT_DIR / "backend/routers/auth.py").read_text(encoding="utf-8")
    assert '@router.post("/change-password"' in auth_router

    md_router = (ROOT_DIR / "backend/routers/master_data.py").read_text(encoding="utf-8")
    assert '"/sinh-vien/{sinh_vien_id}/reset-password"' in md_router
    assert "payload.tao_tai_khoan" in md_router

    ie_router = (ROOT_DIR / "backend/routers/import_export.py").read_text(encoding="utf-8")
    assert "tao_tai_khoan: bool = Query(" in ie_router
    assert "created_accounts_count" in ie_router


def test_auth_change_password_and_crud_js_runtime() -> None:
    auth_js = (ROOT_DIR / "web/js/core/auth.js").read_text(encoding="utf-8")
    crud_js = (ROOT_DIR / "web/js/admin/crud.js").read_text(encoding="utf-8")
    assert "innerHTML" not in auth_js, "auth.js không được dùng innerHTML"
    assert "innerHTML" not in crud_js, "crud.js không được dùng innerHTML"
    assert "function resetStudentPassword(" in crud_js
    assert "/reset-password" in crud_js
    assert "tao_tai_khoan=true" in crud_js

    node_script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const authCode = fs.readFileSync("web/js/core/auth.js", "utf8");
const domMap = {};
const createdEls = [];
function makeEl(tag) {
  const classes = new Set();
  const el = {
    tagName: tag.toUpperCase(),
    id: "",
    type: "",
    value: "",
    textContent: "",
    children: [],
    attrs: {},
    className: "",
    disabled: false,
    classList: {
      add(...c) { c.forEach((x) => classes.add(x)); },
      remove(...c) { c.forEach((x) => classes.delete(x)); },
      contains(c) { return classes.has(c); },
      toggle(c, force) {
        if (force === undefined) { classes.has(c) ? classes.delete(c) : classes.add(c); }
        else if (force) classes.add(c);
        else classes.delete(c);
      },
    },
    setAttribute(k, v) { this.attrs[k] = v; },
    addEventListener() {},
    append(...nodes) {
      nodes.forEach((n) => {
        this.children.push(n);
        if (n && n.id) domMap[n.id] = n;
      });
    },
    appendChild(n) { this.append(n); return n; },
    reset() {
      if (domMap["cp-current-password"]) domMap["cp-current-password"].value = "";
      if (domMap["cp-new-password"]) domMap["cp-new-password"].value = "";
      if (domMap["cp-confirm-password"]) domMap["cp-confirm-password"].value = "";
    },
    focus() {},
  };
  Object.defineProperty(el, "id", {
    get() { return this._id || ""; },
    set(v) { this._id = v; if (v) domMap[v] = this; },
  });
  createdEls.push(el);
  return el;
}

let lastPost = null;
const sandbox = {
  console,
  window: { location: { pathname: "/student.html", href: "/student.html" }, addEventListener() {} },
  document: {
    body: makeEl("body"),
    createElement: makeEl,
    getElementById(id) { return domMap[id] || null; },
    addEventListener() {},
  },
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  apiPost: async (ep, body) => { lastPost = { ep, body }; return { message: "Đổi mật khẩu thành công." }; },
};
sandbox.window.document = sandbox.document;
vm.runInNewContext(authCode, sandbox);

assert.strictEqual(sandbox.openChangePasswordModal(), true);
assert.ok(domMap["https-change-password-modal"]);
assert.strictEqual(domMap["https-change-password-modal"].classList.contains("hidden"), false);

// Validation: short password rejected
domMap["cp-current-password"].value = "oldpass";
domMap["cp-new-password"].value = "123";
domMap["cp-confirm-password"].value = "123";
(async () => {
  const okShort = await sandbox.submitChangePasswordForm({ preventDefault() {} });
  assert.strictEqual(okShort, false);
  assert.ok(domMap["cp-form-error"].textContent.includes("6 ký tự"));

  // Validation: mismatch rejected
  domMap["cp-new-password"].value = "newpass123";
  domMap["cp-confirm-password"].value = "otherpass";
  const okMismatch = await sandbox.submitChangePasswordForm({ preventDefault() {} });
  assert.strictEqual(okMismatch, false);
  assert.ok(domMap["cp-form-error"].textContent.includes("không khớp"));

  // Valid submit calls POST /auth/change-password
  domMap["cp-confirm-password"].value = "newpass123";
  const okValid = await sandbox.submitChangePasswordForm({ preventDefault() {} });
  assert.strictEqual(okValid, true);
  assert.strictEqual(
    JSON.stringify(lastPost),
    JSON.stringify({
      ep: "/auth/change-password",
      body: { mat_khau_hien_tai: "oldpass", mat_khau_moi: "newpass123" },
    })
  );
  assert.ok(domMap["cp-form-status"].textContent.includes("thành công"));
})().catch((e) => { console.error(e); process.exit(1); });
"""
    res = subprocess.run(
        ["node", "-e", node_script],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"Node test failed:\n{res.stderr}\n{res.stdout}"


if __name__ == "__main__":
    test_html_and_layout_markers()
    test_backend_python_syntax_and_endpoints()
    test_auth_change_password_and_crud_js_runtime()
    print("ALL ACCOUNT LIFECYCLE (MUC 1) TESTS PASSED!")
