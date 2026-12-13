"""
Kiểm thử tính năng chọn nhiều và xóa hàng loạt (Bulk Delete)
cho cả 5 danh mục trong phân hệ "1. Quản lý dữ liệu".
"""

from pathlib import Path
import shutil
import subprocess

ROOT_DIR = Path(__file__).resolve().parent.parent
INDEX_HTML = ROOT_DIR / "web" / "index.html"
CRUD_JS = ROOT_DIR / "web" / "js" / "admin" / "crud.js"
MASTER_ROUTER = ROOT_DIR / "backend" / "routers" / "master_data.py"
MASTER_SCHEMAS = ROOT_DIR / "backend" / "schemas" / "master_data.py"

ENTITIES = ["ky_thi", "mon_hoc", "sinh_vien", "phong_thi", "dang_ky_thi"]


def test_bulk_delete_html_markup():
    """Cả 5 bảng đều có checkbox Chọn tất cả và thanh thao tác ngữ cảnh."""
    html = INDEX_HTML.read_text(encoding="utf-8")
    for entity in ENTITIES:
        for marker in [
            f'id="bulk-bar-{entity}"',
            f'id="bulk-count-{entity}"',
            f'id="btn-bulk-delete-{entity}"',
            f"clearBulkSelection('{entity}')",
            f"bulkDeleteEntity('{entity}')",
            f'id="select-all-{entity}"',
            f"toggleSelectAllEntity('{entity}', this.checked)",
        ]:
            assert marker in html, f"Thiếu phần tử bulk delete cho {entity}: {marker}"


def test_bulk_delete_backend_routes_and_schemas():
    """Backend có đủ schema và 5 endpoint POST /.../bulk-delete."""
    schemas_src = MASTER_SCHEMAS.read_text(encoding="utf-8")
    for symbol in ["class BulkDeleteRequest", "class BulkDeleteFailedItem", "class BulkDeleteOut"]:
        assert symbol in schemas_src, f"Thiếu schema {symbol}"

    router_src = MASTER_ROUTER.read_text(encoding="utf-8")
    assert "def _bulk_delete_records(" in router_src
    for route in [
        '"/ky-thi/bulk-delete"',
        '"/mon-hoc/bulk-delete"',
        '"/sinh-vien/bulk-delete"',
        '"/phong-thi/bulk-delete"',
        '"/dang-ky-thi/bulk-delete"',
    ]:
        assert route in router_src, f"Thiếu endpoint {route} trong master_data.py"


def test_bulk_delete_js_symbols_and_xss():
    """crud.js không dùng innerHTML và có đủ hàm xử lý bulk delete."""
    from crud_bundle_helper import read_crud_bundle
    js = read_crud_bundle(ROOT_DIR)
    assert "innerHTML" not in js, "web/js/admin/crud.js không được dùng innerHTML"
    for symbol in [
        "BULK_DELETE_CONFIG",
        "function syncBulkSelectionUI",
        "function createSelectCheckboxCell",
        "function toggleRowSelection",
        "function toggleSelectAllEntity",
        "function clearBulkSelection",
        "function bulkDeleteEntity",
    ]:
        assert symbol in js, f"Thiếu {symbol} trong crud.js"


def test_bulk_delete_runtime_behavior():
    """Kiểm thử runtime Node.js cho luồng chọn nhiều, lọc, chuyển tab và xóa hàng loạt."""
    if shutil.which("node") is None:
        return

    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

class MockClassList {
  constructor(initial = []) {
    this.set = new Set(initial);
  }
  add(...cls) { cls.forEach((c) => this.set.add(c)); }
  remove(...cls) { cls.forEach((c) => this.set.delete(c)); }
  toggle(c, force) {
    if (force === undefined) {
      if (this.set.has(c)) { this.set.delete(c); return false; }
      this.set.add(c); return true;
    }
    if (force) this.set.add(c); else this.set.delete(c);
    return Boolean(force);
  }
  contains(c) { return this.set.has(c); }
}

class MockElement {
  constructor(tag, id = "") {
    this.tagName = tag.toUpperCase();
    this.id = id;
    this.children = [];
    this.attributes = {};
    this.classList = new MockClassList();
    this.textContent = "";
    this.value = "";
    this.checked = false;
    this.indeterminate = false;
    this.disabled = false;
    this._className = "";
  }
  set className(v) {
    this._className = String(v || "");
    this.classList = new MockClassList(this._className.split(/\s+/).filter(Boolean));
  }
  get className() { return Array.from(this.classList.set).join(" "); }
  setAttribute(k, v) { this.attributes[k] = String(v); }
  getAttribute(k) { return this.attributes[k] ?? null; }
  removeAttribute(k) { delete this.attributes[k]; }
  appendChild(child) { this.children.push(child); return child; }
  append(...nodes) { nodes.forEach((n) => this.appendChild(n)); }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  focus() {}
}

const elements = {};
function regEl(tag, id, cls = "") {
  const el = new MockElement(tag, id);
  if (cls) el.className = cls;
  elements[id] = el;
  return el;
}

["mon_hoc", "sinh_vien", "ky_thi", "phong_thi", "dang_ky_thi"].forEach((e) => {
  regEl("div", `crud-panel-${e}`, e === "mon_hoc" ? "" : "hidden");
  regEl("div", `bulk-bar-${e}`, "hidden");
  regEl("span", `bulk-count-${e}`);
  regEl("button", `btn-bulk-delete-${e}`);
  regEl("input", `select-all-${e}`);
});

regEl("tbody", "course-table-body");
regEl("h2", "course-count-label");
regEl("input", "course-search-input");
regEl("tbody", "room-table-body");
regEl("h2", "room-count-label");
regEl("input", "room-search-input");
regEl("tbody", "registration-table-body");
regEl("h2", "registration-count-label");
regEl("input", "registration-search-input");
regEl("select", "registration-course-filter").value = "ALL";
regEl("div", "delete-confirm-modal", "hidden");
regEl("h3", "delete-alert-title");
regEl("p", "delete-alert-message");
regEl("p", "delete-alert-error", "hidden");
regEl("button", "btn-cancel-delete");
regEl("button", "btn-confirm-delete");
regEl("div", "crud-feedback-banner", "hidden");
regEl("span", "crud-feedback-text");

const apiCalls = [];
let nextApiResponse = null;

const sandbox = {
  console,
  setTimeout: () => 1,
  clearTimeout: () => {},
  document: {
    body: new MockElement("body"),
    getElementById: (id) => elements[id] || null,
    createElement: (tag) => new MockElement(tag),
    querySelectorAll: () => [],
    addEventListener: () => {},
  },
  window: {},
  getAccessToken: () => "tok",
  getCurrentUser: () => ({ vai_tro: "admin" }),
  apiFetch: async (url, opts) => {
    apiCalls.push({ url, opts });
    return nextApiResponse;
  },
};

const code = ["web/js/admin/crud.js","web/js/admin/crud/students.js","web/js/admin/crud/exams.js","web/js/admin/crud/courses.js","web/js/admin/crud/rooms.js","web/js/admin/crud/registrations.js","web/js/admin/crud/import_export.js"].map((p) => fs.readFileSync(p, "utf8")).join("\n");
vm.runInNewContext(code, sandbox);

(async () => {
  // 1. Seed courses + registrations
  vm.runInContext(`
    courseRecords = [
      { id: 1, ma_mon: "COMP1701", ten_mon: "Lý thuyết Đồ thị", thoi_luong_phut: 90, so_tin_chi: 3 },
      { id: 2, ma_mon: "COMP1016", ten_mon: "Cấu trúc Dữ liệu", thoi_luong_phut: 90, so_tin_chi: 4 },
      { id: 3, ma_mon: "MA001", ten_mon: "Giải tích 1", thoi_luong_phut: 90, so_tin_chi: 4 }
    ];
    registrationRecords = [
      { id: 100, ky_thi_id: 10, mon_hoc_id: 1, sinh_vien_id: 20, ma_mon: "COMP1701", mssv: "51.01.104.001" },
      { id: 101, ky_thi_id: 10, mon_hoc_id: 3, sinh_vien_id: 20, ma_mon: "MA001", mssv: "51.01.104.001" }
    ];
    renderCourseTable();
  `, sandbox);

  assert.strictEqual(elements["bulk-bar-mon_hoc"].classList.contains("hidden"), true);
  assert.strictEqual(elements["course-table-body"].children.length, 3);

  // 2. Select 1 row -> indeterminate + bulk bar visible
  sandbox.toggleRowSelection("mon_hoc", "1", true);
  assert.strictEqual(elements["select-all-mon_hoc"].indeterminate, true);
  assert.strictEqual(elements["select-all-mon_hoc"].checked, false);
  assert.strictEqual(elements["bulk-bar-mon_hoc"].classList.contains("hidden"), false);
  assert.strictEqual(elements["bulk-count-mon_hoc"].textContent, "Đã chọn 1 môn học");
  assert.strictEqual(elements["btn-bulk-delete-mon_hoc"].textContent, "Xóa đã chọn (1)");

  // 3. Filter to "COMP" -> Select All only selects COMP1701 & COMP1016 (NOT MA001)
  elements["course-search-input"].value = "COMP";
  sandbox.renderCourseTable();
  sandbox.toggleSelectAllEntity("mon_hoc", true);
  assert.strictEqual(elements["select-all-mon_hoc"].checked, true);
  assert.strictEqual(elements["bulk-count-mon_hoc"].textContent, "Đã chọn 2 môn học");

  // 4. Bulk delete selected courses -> cascade warning shown & API called with [1, 2]
  sandbox.bulkDeleteEntity("mon_hoc");
  assert.ok(elements["delete-alert-message"].textContent.includes("COMP1701, COMP1016"));
  assert.ok(elements["delete-alert-message"].textContent.includes("đăng ký thi"));

  nextApiResponse = { deleted_count: 2, deleted_ids: [1, 2], failed: [] };
  await sandbox.confirmPendingDelete();

  assert.strictEqual(apiCalls[0].url, "/mon-hoc/bulk-delete");
  assert.strictEqual(JSON.stringify(apiCalls[0].opts.body), JSON.stringify({ ids: [1, 2] }));
  assert.strictEqual(vm.runInContext("courseRecords.length", sandbox), 1);
  assert.strictEqual(vm.runInContext("courseRecords[0].ma_mon", sandbox), "MA001");
  assert.strictEqual(vm.runInContext("registrationRecords.length", sandbox), 1);
  assert.strictEqual(elements["bulk-bar-mon_hoc"].classList.contains("hidden"), true);
  assert.ok(elements["crud-feedback-text"].textContent.includes("Đã xóa thành công 2 môn học"));

  // 5. Partial failure on phong_thi (1 deleted, 1 blocked by lich_thi)
  vm.runInContext(`
    crudEntityState.mon_hoc.loaded = true;
    crudEntityState.phong_thi.loaded = true;
    roomRecords = [
      { id: 11, ma_phong: "P101", ten_phong: "Phòng 101", suc_chua: 40, dang_su_dung: true },
      { id: 12, ma_phong: "P102", ten_phong: "Phòng 102", suc_chua: 50, dang_su_dung: true }
    ];
    switchCrudEntity("phong_thi");
    toggleSelectAllEntity("phong_thi", true);
  `, sandbox);

  sandbox.bulkDeleteEntity("phong_thi");
  nextApiResponse = {
    deleted_count: 1,
    deleted_ids: [11],
    failed: [{ id: 12, label: "P102", reason: "Không thể xóa phòng thi đang được sử dụng trong lịch thi." }],
  };
  await sandbox.confirmPendingDelete();

  assert.strictEqual(apiCalls[1].url, "/phong-thi/bulk-delete");
  assert.strictEqual(vm.runInContext("roomRecords.length", sandbox), 1);
  assert.strictEqual(vm.runInContext("roomRecords[0].ma_phong", sandbox), "P102");
  assert.ok(elements["crud-feedback-text"].textContent.includes("Đã xóa 1 phòng thi"));
  assert.ok(elements["crud-feedback-text"].textContent.includes("P102"));

  // 6. Switching tabs resets previous tab selection
  sandbox.toggleSelectAllEntity("phong_thi", true);
  assert.strictEqual(elements["bulk-bar-phong_thi"].classList.contains("hidden"), false);
  sandbox.switchCrudEntity("mon_hoc");
  assert.strictEqual(elements["bulk-bar-phong_thi"].classList.contains("hidden"), true);

  console.log("NODE BULK DELETE RUNTIME OK");
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
    res = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert res.returncode == 0, f"Node runtime test failed:\n{res.stdout}\n{res.stderr}"
    assert "NODE BULK DELETE RUNTIME OK" in res.stdout


if __name__ == "__main__":
    test_bulk_delete_html_markup()
    test_bulk_delete_backend_routes_and_schemas()
    test_bulk_delete_js_symbols_and_xss()
    test_bulk_delete_runtime_behavior()
    print("ALL BULK DELETE UI TESTS PASSED!")
