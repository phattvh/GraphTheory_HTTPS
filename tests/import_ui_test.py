"""
Kiểm tra giao diện modal nạp file CSV/Excel (UC07) trong web/index.html
và logic parse/validate/rollback/chống Formula Injection trong web/js/admin/crud.js.
"""

from pathlib import Path
import re
import shutil
import subprocess

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
INDEX_HTML = WEB_DIR / "index.html"
CRUD_JS = WEB_DIR / "js" / "admin" / "crud.js"


def test_import_modal_html_elements():
    """Kiểm tra đầy đủ phần tử HTML cho modal Import CSV/Excel (UC07)."""
    html = INDEX_HTML.read_text(encoding="utf-8")

    for marker in [
        'id="import-data-modal"',
        'id="import-data-form"',
        'id="import-entity-select"',
        'id="import-entity-display"',
        'type="hidden"',
        'id="btn-download-import-template"',
        'onclick="downloadImportTemplate()"',
        'id="import-template-guide"',
        'id="import-required-cols"',
        'id="import-dropzone"',
        'id="import-file-input"',
        'accept=".xlsx,.csv"',
        'id="import-selected-file"',
        'id="import-preview-box"',
        'id="import-preview-summary"',
        'id="import-preview-list"',
        'id="import-form-error"',
        'id="import-form-status"',
        'id="btn-export-excel"',
        'id="btn-export-csv"',
        "exportSelectedEntityData('xlsx')",
        "exportSelectedEntityData('csv')",
        "Xuất Excel (.xlsx)",
        "Xuất CSV (.csv)",
        'id="import-modal-submit"',
        "openImportModal('sinh_vien')",
        "openImportModal('mon_hoc')",
        "openImportModal('phong_thi')",
    ]:
        assert marker in html, f"Thiếu phần tử modal Import (UC07): {marker}"

    no_comments = re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL)
    assert "UC07" not in no_comments, "Không để mã UC07 hiển thị trực tiếp ngoài comment HTML"


def test_import_js_xss_and_symbols():
    """Kiểm tra crud.js không dùng innerHTML và có đủ hàm xử lý UC07."""
    from crud_bundle_helper import read_crud_bundle
    js = read_crud_bundle(ROOT_DIR)
    assert "innerHTML" not in js, "web/js/admin/crud.js không được dùng innerHTML"

    for symbol in [
        "IMPORT_SCHEMAS",
        "function neutralizeFormulaCell",
        "function parseCsvText",
        "function validateImportCsvText",
        "function renderImportPreview",
        "function updateImportEntityGuide",
        "function handleImportEntityChange",
        "function downloadImportTemplate",
        "function applyImportedRecords",
        "function openImportModal",
        "function selectImportFile",
        "function submitImportForm",
        "function extractCrudDownloadFilename",
        "function triggerCrudBlobDownload",
        "async function exportSelectedEntityData",
    ]:
        assert symbol in js, f"Thiếu hàm/hằng số UC07 trong crud.js: {symbol}"


def test_import_modal_runtime_behavior():
    """Kiểm thử runtime Node.js cho luồng chọn file, validate CSV, rollback lỗi, Formula Injection và nạp bảng."""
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
    toggle: (c, force) => (force === undefined ? (set.has(c) ? set.delete(c) : set.add(c)) : (force ? set.add(c) : set.delete(c))),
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
    href: "",
    download: "",
    children: [],
    selectedOptions: [],
    readOnly: false,
    disabled: false,
    focus: () => {},
    reset: () => {},
    click: () => {},
    remove: () => {},
    append: (...nodes) => el.children.push(...nodes),
    appendChild: (node) => el.children.push(node),
    replaceChildren: (...nodes) => { el.children = [...nodes]; },
    setAttribute: () => {},
    removeAttribute: () => {},
    addEventListener: () => {},
  };
  return el;
};

const elements = {
  "import-data-modal": makeEl("div", ["hidden"]),
  "import-data-form": makeEl("form"),
  "import-entity-select": makeEl("select"),
  "import-required-cols": makeEl("p"),
  "import-file-input": makeEl("input"),
  "import-selected-file": makeEl("p", ["hidden"]),
  "import-preview-box": makeEl("div", ["hidden"]),
  "import-preview-summary": makeEl("p"),
  "import-preview-list": makeEl("ul"),
  "import-form-error": makeEl("p"),
  "import-form-status": makeEl("p", ["hidden"]),
  "btn-export-excel": makeEl("button"),
  "btn-export-csv": makeEl("button"),
  "student-table-body": makeEl("tbody"),
  "student-count-label": makeEl("h3"),
  "course-table-body": makeEl("tbody"),
  "course-count-label": makeEl("h3"),
  "room-table-body": makeEl("tbody"),
  "room-count-label": makeEl("h3"),
};

let lastDownloaded = null;
const sandbox = {
  document: {
    body: {
      classList: makeClassList(),
      appendChild: (node) => { lastDownloaded = node; },
    },
    getElementById: (id) => elements[id] || null,
    querySelectorAll: () => [],
    addEventListener: () => {},
    createElement: (tag) => makeEl(tag),
  },
  window: { location: { search: "" } },
  URLSearchParams,
  Blob: class MockBlob {
    constructor(parts, opts) {
      this.parts = parts;
      this.opts = opts;
    }
  },
  URL: {
    createObjectURL: () => "blob:mock-url",
    revokeObjectURL: () => {},
  },
};

vm.createContext(sandbox);
vm.runInContext(["web/js/admin/crud.js","web/js/admin/crud/students.js","web/js/admin/crud/exams.js","web/js/admin/crud/courses.js","web/js/admin/crud/rooms.js","web/js/admin/crud/registrations.js","web/js/admin/crud/import_export.js"].map((p) => fs.readFileSync(p, "utf8")).join("\n"), sandbox);
// Nạp 1 bản ghi sinh viên sẵn có trong bộ nhớ test để kiểm chứng cả nhánh thêm mới & cập nhật của CSV import
vm.runInContext('studentRecords = [{ id: 1, mssv: "51.01.104.001", ho_ten: "Nguyễn Văn An", email: "5101104001@student.hcmue.edu.vn", lop_sinh_hoat: "51.CNTT.A" }];', sandbox);

// 1. Open modal for sinh_vien updates schema guide
sandbox.openImportModal("sinh_vien");
assert.strictEqual(elements["import-data-modal"].classList.contains("hidden"), false);
assert.strictEqual(elements["import-entity-select"].value, "sinh_vien");
assert.ok(elements["import-required-cols"].textContent.includes("mssv*"));
assert.ok(elements["import-required-cols"].textContent.includes("ho_ten*"));

// 2. Reject invalid file extension & >5MB file
sandbox.selectImportFile({ name: "students.pdf", size: 1024 });
assert.ok(elements["import-form-error"].textContent.includes(".xlsx hoặc .csv"));

sandbox.selectImportFile({ name: "big.csv", size: 6 * 1024 * 1024 });
assert.ok(elements["import-form-error"].textContent.includes("5MB"));

// 3. Submit without file shows error
sandbox.submitImportForm({ preventDefault: () => {} });
assert.ok(elements["import-form-error"].textContent.includes("Vui lòng chọn tệp"));

// 4. Download CSV template
sandbox.downloadImportTemplate();
assert.ok(lastDownloaded && lastDownloaded.download === "sinh_vien_template.csv");
assert.ok(elements["import-form-status"].textContent.includes("sinh_vien_template.csv"));

// 5. All-or-nothing rollback when CSV has an invalid row (bad email)
const initialStudents = vm.runInContext("studentRecords.length", sandbox);
const badStudentCsv = "mssv,ho_ten,email,lop_sinh_hoat\n51.01.104.114,Sinh Viên Tốt,5101104114@student.hcmue.edu.vn,51.CNTT.A\n51.01.103.072,Sinh Viên Lỗi,not-an-email,51.SPTIN.A";
sandbox.selectImportFile({ name: "sv_bad.csv", size: 512, text: () => badStudentCsv });
sandbox.submitImportForm({ preventDefault: () => {} });
assert.strictEqual(vm.runInContext("studentRecords.length", sandbox), initialStudents);
assert.ok(elements["import-form-error"].textContent.includes("rollback"));
assert.ok(elements["import-preview-list"].children.some((li) => li.textContent.includes("Dòng 3")));

// 6. Valid student CSV import (including Formula Injection neutralization) updates studentRecords
const goodStudentCsv = "\uFEFFmssv,ho_ten,email,lop_sinh_hoat\n51.01.104.114,=CMD(),5101104114@student.hcmue.edu.vn,51.CNTT.A\n51.01.104.001,Nguyễn Văn An Cập Nhật,5101104001@student.hcmue.edu.vn,51.CNTT.A";
sandbox.selectImportFile({ name: "sv_good.csv", size: 512, text: () => goodStudentCsv });
sandbox.submitImportForm({ preventDefault: () => {} });
assert.strictEqual(vm.runInContext("studentRecords.length", sandbox), initialStudents + 1);
const importedSv = vm.runInContext("studentRecords.find(s => s.mssv === '51.01.104.114')", sandbox);
assert.strictEqual(importedSv.ho_ten, "'=CMD()");
assert.ok(elements["import-form-status"].textContent.includes("thêm mới: 1, cập nhật: 1"));

// 7. Import mon_hoc & phong_thi CSVs
sandbox.openImportModal("mon_hoc");
assert.ok(elements["import-required-cols"].textContent.includes("ma_mon*"));
const initialCourses = vm.runInContext("courseRecords.length", sandbox);
const courseCsv = "ma_mon,ten_mon,thoi_luong_phut,so_tin_chi\nIT9999,\"Toán ứng dụng, Phần 1\",120,4";
sandbox.selectImportFile({ name: "mon_hoc.csv", size: 256, text: () => courseCsv });
sandbox.submitImportForm({ preventDefault: () => {} });
assert.strictEqual(vm.runInContext("courseRecords.length", sandbox), initialCourses + 1);
const importedCourse = vm.runInContext("courseRecords.find(c => c.ma_mon === 'IT9999')", sandbox);
assert.strictEqual(importedCourse.ten_mon, "Toán ứng dụng, Phần 1");
assert.strictEqual(importedCourse.thoi_luong_phut, 120);

sandbox.openImportModal("phong_thi");
assert.ok(elements["import-required-cols"].textContent.includes("suc_chua*"));
const initialRooms = vm.runInContext("roomRecords.length", sandbox);
const roomCsv = "ma_phong,ten_phong,suc_chua,toa_nha,dang_su_dung\nD401,Phòng D401,80,Nhà D,true";
sandbox.selectImportFile({ name: "phong_thi.csv", size: 256, text: () => roomCsv });
sandbox.submitImportForm({ preventDefault: () => {} });
assert.strictEqual(vm.runInContext("roomRecords.length", sandbox), initialRooms + 1);

// 8. .xlsx file readiness message
sandbox.selectImportFile({ name: "phong_thi.xlsx", size: 2048 });
sandbox.submitImportForm({ preventDefault: () => {} });
assert.ok(elements["import-form-status"].textContent.includes("API Import Transaction ACID"));

// 9. Hardening: reject impossible calendar date (2026-02-31), ignore __proto__ header, uppercase codes, reset on Escape
const badDateExam = sandbox.validateImportCsvText(
  "ky_thi",
  "ma_ky_thi,ten_ky_thi,ngay_bat_dau,ngay_ket_thuc\nKT_BAD,Test,2026-02-31,2026-03-05"
);
assert.strictEqual(badDateExam.ok, false);

const protoCsv = sandbox.validateImportCsvText(
  "mon_hoc",
  "__proto__,ma_mon,ten_mon\npolluted,comp1701,Lý thuyết Đồ thị Updated"
);
assert.strictEqual(protoCsv.ok, true);
assert.strictEqual(protoCsv.records[0].ma_mon, "COMP1701");
assert.strictEqual(({}).polluted, undefined);

sandbox.closeAllCrudModals();
assert.strictEqual(vm.runInContext("selectedImportFile", sandbox), null);

// 10. Export CSV & XLSX runtime tests (offline fallback + online Admin API + error handling)
(async () => {
  sandbox.openImportModal("sinh_vien");

  // 10a. Offline CSV fallback uses sanitizeCsvCell and UTF-8 BOM
  lastDownloaded = null;
  const offlineCsvOk = await sandbox.exportSelectedEntityData("csv");
  assert.strictEqual(offlineCsvOk, true);
  assert.ok(lastDownloaded && lastDownloaded.download === "sinh_vien.csv");
  assert.ok(elements["import-form-status"].textContent.includes("sinh_vien.csv"));

  // 10b. Offline XLSX refuses to silently emit CSV and shows clear error
  const offlineXlsxOk = await sandbox.exportSelectedEntityData("xlsx");
  assert.strictEqual(offlineXlsxOk, false);
  assert.ok(elements["import-form-error"].textContent.includes(".xlsx"));

  // 10c. Online Admin XLSX & CSV call GET /export/{entity}?format=xlsx|csv via apiFetch
  const exportCalls = [];
  let failExport = false;
  sandbox.getAccessToken = () => "fake-admin-jwt";
  sandbox.getCurrentUser = () => ({ vai_tro: "admin", ten_dang_nhap: "admin" });
  sandbox.apiFetch = async (endpoint, opts) => {
    exportCalls.push({ endpoint, opts });
    if (failExport) {
      failExport = false;
      throw new Error("Không có dữ liệu sao lưu.");
    }
    const isCsv = endpoint.includes("format=csv");
    return {
      headers: {
        get: (name) =>
          String(name).toLowerCase() === "content-disposition"
            ? `attachment; filename="sinh_vien_backup.${isCsv ? "csv" : "xlsx"}"`
            : "",
      },
      blob: async () => new sandbox.Blob([isCsv ? "\uFEFFmssv\r\n" : "PK\x03\x04"]),
    };
  };

  lastDownloaded = null;
  const onlineXlsxOk = await sandbox.exportSelectedEntityData("xlsx");
  assert.strictEqual(onlineXlsxOk, true);
  assert.strictEqual(exportCalls[0].endpoint, "/export/sinh_vien?format=xlsx");
  assert.strictEqual(exportCalls[0].opts.method, "GET");
  assert.strictEqual(exportCalls[0].opts.parseJson, false);
  assert.strictEqual(exportCalls[0].opts.headers.Accept, "*/*");
  assert.strictEqual(lastDownloaded.download, "sinh_vien_backup.xlsx");
  assert.ok(elements["import-form-status"].textContent.includes("sinh_vien_backup.xlsx"));
  assert.strictEqual(elements["btn-export-excel"].disabled, false);
  assert.strictEqual(elements["btn-export-csv"].disabled, false);

  lastDownloaded = null;
  const onlineCsvOk = await sandbox.exportSelectedEntityData("csv");
  assert.strictEqual(onlineCsvOk, true);
  assert.strictEqual(exportCalls[1].endpoint, "/export/sinh_vien?format=csv");
  assert.strictEqual(lastDownloaded.download, "sinh_vien_backup.csv");
  assert.ok(elements["import-form-status"].textContent.includes("sinh_vien_backup.csv"));

  // 10d. Export API error surfaces message and re-enables buttons
  failExport = true;
  const failedOk = await sandbox.exportSelectedEntityData("xlsx");
  assert.strictEqual(failedOk, false);
  assert.ok(elements["import-form-error"].textContent.includes("Không có dữ liệu sao lưu."));
  assert.strictEqual(elements["import-form-status"].classList.contains("hidden"), true);
  assert.strictEqual(elements["btn-export-excel"].disabled, false);
  assert.strictEqual(elements["btn-export-csv"].disabled, false);

  // 10e. Invalid entity rejected without calling API
  elements["import-entity-select"].value = "unknown_entity";
  const invalidOk = await sandbox.exportSelectedEntityData("xlsx");
  assert.strictEqual(invalidOk, false);
  assert.strictEqual(exportCalls.length, 3);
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
    assert res.returncode == 0, f"Node runtime import UI test failed:\n{res.stderr or res.stdout}"


if __name__ == "__main__":
    test_import_modal_html_elements()
    test_import_js_xss_and_symbols()
    test_import_modal_runtime_behavior()
    print("ALL IMPORT UI TESTS PASSED!")
