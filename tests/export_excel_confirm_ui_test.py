# SPDX-License-Identifier: Apache-2.0
"""Kiểm thử hộp thoại xác nhận Có / Không khi bấm nút Xuất Excel (.xlsx)
trên cả giao diện Quản trị viên (calendar.html, index.html) và Cổng Sinh viên (student.html).

Kiểm tra:
1. Kiểm tra tĩnh: auth.js cung cấp hộp thoại role="alertdialog" dùng chung với nút "Có" / "Không",
   không dùng innerHTML, không chứa emoji Unicode thô; thứ tự nạp auth.js trước các script trang.
2. Kiểm thử runtime Node.js VM (nạp auth.js + từng script trang):
   - Core modal: mở hộp thoại, chọn "Không", chọn "Có", bấm backdrop, bấm phím Escape.
   - Admin Lịch thi toàn trường (calendar.js): bấm Không hủy tải (0 API), bấm Có tải .xlsx (kèm lọc).
   - Admin Quản lý dữ liệu (import_export.js): bấm Không hủy tải, bấm Có tải .xlsx, CSV không bị chặn.
   - Cổng Sinh viên (portal.js): bấm Không hủy tải (0 fetch), bấm Có tải .xlsx + xử lý lỗi API.
3. Nếu Caddy đang chạy, kiểm tra HTTP 200 cho các tệp JS đã cập nhật.
"""

from pathlib import Path
import re
import shutil
import ssl
import subprocess
import urllib.error
import urllib.request

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
BASE_URL = "https://localhost"
SSL_CTX = ssl._create_unverified_context()

EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def test_static_markers_and_script_order():
    """Kiểm tra hàm xác nhận dùng chung, thứ tự nạp script và quy chuẩn bảo mật XSS/Emoji."""
    auth_js = (WEB_DIR / "js" / "core" / "auth.js").read_text(encoding="utf-8")
    cal_js = (WEB_DIR / "js" / "admin" / "calendar.js").read_text(encoding="utf-8")
    imp_js = (WEB_DIR / "js" / "admin" / "crud" / "import_export.js").read_text(encoding="utf-8")
    stu_js = (WEB_DIR / "js" / "student" / "portal.js").read_text(encoding="utf-8")

    for name, src in [
        ("auth.js", auth_js),
        ("calendar.js", cal_js),
        ("import_export.js", imp_js),
        ("portal.js", stu_js),
    ]:
        assert "innerHTML" not in src, f"{name} không được dùng innerHTML"
        assert not EMOJI_RE.search(src), f"{name} không được chứa emoji Unicode thô"

    for marker in [
        "function ensureExportExcelConfirmModal",
        "function confirmExcelExportAction",
        "function closeExportExcelConfirmModal",
        "function isExportExcelConfirmModalOpen",
        "https-export-excel-confirm-modal",
        "btn-confirm-export-excel",
        "btn-cancel-export-excel",
        '"alertdialog"',
        '"Có"',
        '"Không"',
    ]:
        assert marker in auth_js, f"web/js/core/auth.js thiếu thành phần: {marker}"

    for name, src in [
        ("calendar.js", cal_js),
        ("import_export.js", imp_js),
        ("portal.js", stu_js),
    ]:
        assert "confirmExcelExportAction" in src, f"{name} chưa gọi confirmExcelExportAction"

    assert "setStudentPortalError" not in stu_js, (
        "portal.js không được gọi hàm không tồn tại setStudentPortalError"
    )

    for html_name, page_script in [
        ("calendar.html", "/js/admin/calendar.js"),
        ("student.html", "/js/student/portal.js"),
        ("index.html", "/js/admin/crud/import_export.js"),
    ]:
        html = (WEB_DIR / html_name).read_text(encoding="utf-8")
        auth_pos = html.find('/js/core/auth.js')
        script_pos = html.find(page_script)
        assert auth_pos != -1 and script_pos != -1, f"{html_name} thiếu script auth.js hoặc {page_script}"
        assert auth_pos < script_pos, f"{html_name} phải nạp /js/core/auth.js trước {page_script}"


def test_export_confirm_modal_runtime_admin_and_student():
    """Kiểm thử runtime bằng Node.js cho cả giao diện Admin (Lịch thi + CRUD) và Cổng Sinh viên."""
    if not shutil.which("node"):
        return

    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const authCode = fs.readFileSync("web/js/core/auth.js", "utf8");
const calendarCode = fs.readFileSync("web/js/admin/calendar.js", "utf8");
const studentCode = fs.readFileSync("web/js/student/portal.js", "utf8");
const crudBundleCode = [
  "web/js/admin/crud.js",
  "web/js/admin/crud/students.js",
  "web/js/admin/crud/exams.js",
  "web/js/admin/crud/courses.js",
  "web/js/admin/crud/rooms.js",
  "web/js/admin/crud/registrations.js",
  "web/js/admin/crud/import_export.js",
]
  .map((p) => fs.readFileSync(p, "utf8"))
  .join("\n");

function makeClassList(initial = []) {
  const set = new Set(initial);
  return {
    add(...cls) { cls.forEach((c) => set.add(c)); },
    remove(...cls) { cls.forEach((c) => set.delete(c)); },
    contains(c) { return set.has(c); },
    toggle(c, force) {
      if (force === undefined) {
        if (set.has(c)) { set.delete(c); return false; }
        set.add(c); return true;
      }
      if (force) set.add(c); else set.delete(c);
      return Boolean(force);
    },
  };
}

function createDomEnv(initialIds = {}) {
  const domMap = {};
  const docListeners = [];
  const downloads = [];

  function makeEl(tag = "div", initialClasses = []) {
    const listeners = {};
    const attrs = {};
    const el = {
      tagName: String(tag).toUpperCase(),
      className: "",
      textContent: "",
      value: "",
      href: "",
      download: "",
      type: "",
      disabled: false,
      readOnly: false,
      focused: false,
      style: {},
      children: [],
      selectedOptions: [],
      options: [],
      classList: makeClassList(initialClasses),
      attrs,
      onclick: null,
      setAttribute(k, v) { attrs[k] = String(v); },
      getAttribute(k) { return attrs[k] || null; },
      removeAttribute(k) { delete attrs[k]; },
      addEventListener(type, fn) {
        if (!listeners[type]) listeners[type] = [];
        listeners[type].push(fn);
      },
      dispatchEvent(type, evt = {}) {
        (listeners[type] || []).forEach((fn) => fn(evt));
      },
      click() {
        if (this.tagName === "A" && this.download) {
          downloads.push({ href: this.href, download: this.download });
        }
        if (typeof this.onclick === "function") {
          this.onclick({ target: this });
        }
        this.dispatchEvent("click", { target: this });
      },
      remove() {},
      focus() {
        this.focused = true;
        doc.activeElement = this;
      },
      reset() {},
      append(...nodes) {
        nodes.forEach((n) => this.appendChild(n));
      },
      appendChild(node) {
        this.children.push(node);
        if (node && node.id) domMap[node.id] = node;
        return node;
      },
      replaceChildren(...nodes) {
        this.children = [...nodes];
      },
      querySelectorAll() { return []; },
      querySelector() { return null; },
    };
    Object.defineProperty(el, "id", {
      get() { return this._id || ""; },
      set(v) {
        this._id = String(v || "");
        if (this._id) domMap[this._id] = this;
      },
    });
    return el;
  }

  Object.entries(initialIds).forEach(([id, classes]) => {
    const el = makeEl("div", Array.isArray(classes) ? classes : []);
    el.id = id;
  });

  const body = makeEl("body");
  const doc = {
    body,
    activeElement: null,
    getElementById(id) { return domMap[id] || null; },
    createElement(tag) { return makeEl(tag); },
    createElementNS(_ns, tag) { return makeEl(tag); },
    querySelectorAll() { return []; },
    querySelector() { return null; },
    addEventListener(type, fn, capture = false) {
      docListeners.push({ type, fn, capture: Boolean(capture) });
    },
    triggerKeydown(key) {
      let stopped = false;
      const evt = {
        key,
        preventDefault() {},
        stopImmediatePropagation() { stopped = true; },
      };
      const sorted = [
        ...docListeners.filter((l) => l.type === "keydown" && l.capture),
        ...docListeners.filter((l) => l.type === "keydown" && !l.capture),
      ];
      for (const l of sorted) {
        if (stopped) break;
        l.fn(evt);
      }
      return stopped;
    },
  };

  return { domMap, doc, downloads, makeEl };
}

class MockBlob {
  constructor(parts, opts) {
    this.parts = parts;
    this.opts = opts;
  }
}

(async () => {
  // =========================================================================
  // 1) ADMIN LỊCH THI TOÀN TRƯỜNG (auth.js + calendar.js)
  // =========================================================================
  {
    const env = createDomEnv({
      "btn-export-calendar-xlsx": [],
      "calendar-search-input": [],
      "calendar-error-banner": ["hidden"],
      "calendar-error-message": [],
      "calendar-loading-banner": ["hidden"],
      "calendar-loading-text": [],
      "calendar-empty-notice": ["hidden"],
      "calendar-event-modal": ["hidden"],
    });
    const apiCalls = [];
    const sandbox = {
      console,
      Date,
      Math,
      Number,
      String,
      Array,
      Object,
      Set,
      Map,
      Promise,
      URLSearchParams,
      Blob: MockBlob,
      URL: { createObjectURL: () => "blob:admin-xlsx", revokeObjectURL: () => {} },
      setTimeout: (fn) => { fn(); return 1; },
      clearTimeout: () => {},
      document: env.doc,
      window: {
        location: { pathname: "/calendar.html", search: "", href: "/calendar.html" },
        addEventListener() {},
      },
      localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    };
    sandbox.window.document = env.doc;
    vm.createContext(sandbox);
    vm.runInContext(authCode, sandbox);
    vm.runInContext(calendarCode, sandbox);

    sandbox.getAccessToken = () => "fake-admin-jwt";
    sandbox.getCurrentUser = () => ({ vai_tro: "admin", ten_dang_nhap: "admin" });
    sandbox.apiFetch = async (path, opts = {}) => {
      apiCalls.push({ path, opts });
      return {
        headers: {
          get: (k) =>
            String(k).toLowerCase() === "content-disposition"
              ? 'attachment; filename="lich_thi_KTHK1_all.xlsx"'
              : "",
        },
        blob: async () => new MockBlob(["PK\x03\x04"]),
      };
    };

    vm.runInContext(`
      calendarExamsCache = [{ id: 2, ma_ky_thi: "KTHK1_2026", ten_ky_thi: "Thi Cuối Kỳ HK1", trang_thai: "cong_bo" }];
      activeCalendarExamId = 2;
      loadedCalendarEvents = [
        {
          id: "e2",
          ngay_thi: "2026-12-15",
          stt_ca: 2,
          raw_stt_ca: 2,
          gio_bat_dau: "09:10",
          gio_ket_thuc: "11:40",
          ma_mon: "COMP1010",
          ten_mon: "Lập trình cơ bản",
          rooms: ["B201"],
          room_details: [
            { ma_phong: "B201", ten_phong: "Phòng thi B201", toa_nha: "Nhà B", so_luong_sv: 15, ghi_chu: "" }
          ],
          so_luong_sv: 15,
        },
        {
          id: "e1",
          ngay_thi: "2026-12-15",
          stt_ca: 1,
          raw_stt_ca: 1,
          gio_bat_dau: "06:30",
          gio_ket_thuc: "09:00",
          ma_mon: "COMP1701",
          ten_mon: "Lý thuyết đồ thị",
          rooms: ["A102", "A101"],
          room_details: [
            { ma_phong: "A102", ten_phong: "Giảng đường A102", toa_nha: "Nhà A", so_luong_sv: 20, ghi_chu: "Phòng 2" },
            { ma_phong: "A101", ten_phong: "Giảng đường A101", toa_nha: "Nhà A", so_luong_sv: 30, ghi_chu: "" }
          ],
          so_luong_sv: 50,
        },
      ];
    `, sandbox);

    // 1a. Bấm Xuất Excel -> hiện Modal Xem trước 13 cột (tách từng phòng, sắp xếp chuẩn backend), chưa gọi API
    env.domMap["btn-export-calendar-xlsx"].focus();
    const cancelPromise = sandbox.handleExportAdminCalendarSchedule("xlsx");
    const modal = env.domMap["https-export-excel-confirm-modal"];
    assert.ok(modal, "Phải tạo hộp thoại xem trước xuất Excel");
    assert.strictEqual(modal.attrs.role, "alertdialog");
    assert.strictEqual(modal.attrs["aria-modal"], "true");
    assert.strictEqual(modal.classList.contains("hidden"), false, "Hộp thoại phải đang mở");
    assert.strictEqual(env.domMap["btn-confirm-export-excel"].textContent, "Tải Excel (.xlsx)");
    assert.strictEqual(env.domMap["btn-cancel-export-excel"].textContent, "Hủy");
    assert.strictEqual(env.domMap["btn-confirm-export-excel"].disabled, false);
    assert.strictEqual(env.domMap["https-export-confirm-preview"].classList.contains("hidden"), false, "Phải hiển thị vùng bảng xem trước trên calendar.html");
    assert.strictEqual(env.domMap["https-export-confirm-panel"].classList.contains("is-preview"), true, "Khung modal phải mở rộng chế độ preview");
    assert.strictEqual(env.domMap["https-export-preview-doc-title"].textContent, "LỊCH THI TOÀN TRƯỜNG");

    // Kiểm tra đủ 11 cột khớp backend/routers/schedule.py và tách 2 phòng thành 2 dòng đúng thứ tự (A101 -> A102 -> B201)
    const headerRow = env.domMap["https-export-preview-thead"].children[0];
    assert.strictEqual(headerRow.children.length, 11, "Bảng xem trước Excel phải có đúng 11 cột");
    assert.strictEqual(headerRow.children[0].textContent, "STT");
    assert.strictEqual(headerRow.children[8].textContent, "Mã phòng");
    assert.strictEqual(headerRow.children[9].textContent, "Sĩ số phòng");
    assert.strictEqual(headerRow.children[10].textContent, "Ghi chú");

    const bodyRows = env.domMap["https-export-preview-tbody"].children;
    assert.strictEqual(bodyRows.length, 3, "2 phòng của COMP1701 + 1 phòng của COMP1010 phải bung thành 3 dòng");
    assert.strictEqual(bodyRows[0].children[2].textContent, "COMP1701");
    assert.strictEqual(bodyRows[0].children[5].textContent, "15/12/2026", "Ngày thi phải hiển thị dạng dd/mm/yyyy");
    assert.strictEqual(bodyRows[0].children[8].textContent, "A101", "Phải sắp xếp A101 trước A102 khớp backend");
    assert.strictEqual(bodyRows[0].children[9].textContent, "30");
    assert.strictEqual(bodyRows[1].children[8].textContent, "A102");
    assert.strictEqual(bodyRows[1].children[9].textContent, "20");
    assert.strictEqual(bodyRows[2].children[2].textContent, "COMP1010");
    assert.strictEqual(bodyRows[2].children[8].textContent, "B201");
    const metaTexts = env.domMap["https-export-preview-meta"].children.map((c) => c.textContent);
    assert.ok(!metaTexts.some((t) => t.startsWith("Tệp:")), "Không hiển thị chip tên tệp ở thanh thông số");
    assert.strictEqual(env.domMap["https-export-preview-limit-note"].classList.contains("hidden"), true);

    assert.strictEqual(env.domMap["https-export-confirm-message"].classList.contains("hidden"), true, "Ẩn dòng mô tả phụ dưới tiêu đề khi đang ở chế độ xem trước");
    assert.ok(
      env.domMap["https-export-preview-doc-subtitle"].textContent.includes("Thi Cuối Kỳ HK1"),
      "Phụ đề bảng xem trước phải nêu tên kỳ thi"
    );
    assert.strictEqual(apiCalls.length, 0, "Chưa bấm Tải Excel thì tuyệt đối không gọi API xuất Excel");

    // Bấm "Hủy" -> đóng hộp thoại, trả về false, không tải tệp
    env.domMap["btn-cancel-export-excel"].click();
    assert.strictEqual(await cancelPromise, false);
    assert.strictEqual(modal.classList.contains("hidden"), true);
    assert.strictEqual(apiCalls.length, 0);
    assert.strictEqual(env.downloads.length, 0);
    assert.strictEqual(env.doc.activeElement, env.domMap["btn-export-calendar-xlsx"], "Phải khôi phục focus sau khi đóng");

    // 1b. Bấm Escape -> hủy xuất Excel
    const escPromise = sandbox.handleExportAdminCalendarSchedule("xlsx");
    assert.strictEqual(modal.classList.contains("hidden"), false);
    const stopped = env.doc.triggerKeydown("Escape");
    assert.strictEqual(stopped, true, "Escape phải dừng lan truyền khi đang đóng modal xác nhận");
    assert.strictEqual(await escPromise, false);
    assert.strictEqual(modal.classList.contains("hidden"), true);
    assert.strictEqual(apiCalls.length, 0);

    // 1c. Bấm backdrop -> hủy xuất Excel
    const backdropPromise = sandbox.handleExportAdminCalendarSchedule("xlsx");
    assert.strictEqual(modal.classList.contains("hidden"), false);
    modal.dispatchEvent("click", { target: modal });
    assert.strictEqual(await backdropPromise, false);
    assert.strictEqual(modal.classList.contains("hidden"), true);
    assert.strictEqual(apiCalls.length, 0);

    // 1d. Bộ lọc không khớp dòng nào (0 dòng) -> hiển thị trạng thái trống, khóa nút Tải Excel (.xlsx)
    env.domMap["calendar-search-input"].value = "KHONG_TON_TAI_999";
    const emptyFilterPromise = sandbox.handleExportAdminCalendarSchedule("xlsx");
    assert.strictEqual(env.domMap["btn-confirm-export-excel"].disabled, true, "Khi lọc ra 0 dòng phải khóa nút Tải Excel");
    assert.strictEqual(env.doc.activeElement, env.domMap["btn-cancel-export-excel"], "Khi khóa nút tải phải focus nút Hủy");
    assert.strictEqual(env.domMap["https-export-preview-tbody"].children.length, 1);
    assert.ok(env.domMap["https-export-preview-tbody"].children[0].children[0].textContent.includes("Không có dòng dữ liệu"));
    env.domMap["btn-confirm-export-excel"].click();
    assert.strictEqual(modal.classList.contains("hidden"), false, "Bấm nút Tải Excel khi bị disabled không được phép đóng/tải");
    env.domMap["btn-cancel-export-excel"].click();
    assert.strictEqual(await emptyFilterPromise, false);
    assert.strictEqual(apiCalls.length, 0);

    // 1e. Kiểm tra giới hạn 50 dòng khi có 60 dòng phòng thi
    vm.runInContext(`
      const origEvents = loadedCalendarEvents;
      loadedCalendarEvents = Array.from({ length: 60 }, (_, idx) => ({
        id: "big-" + idx,
        ngay_thi: "2026-12-16",
        stt_ca: 1,
        raw_stt_ca: 1,
        gio_bat_dau: "06:30",
        gio_ket_thuc: "09:00",
        ma_mon: "COMP" + String(2000 + idx),
        ten_mon: "Môn kiểm thử " + idx,
        rooms: ["P" + String(idx + 1).padStart(3, "0")],
        room_details: [{ ma_phong: "P" + String(idx + 1).padStart(3, "0"), ten_phong: "Phòng " + (idx + 1), toa_nha: "Nhà C", so_luong_sv: 10, ghi_chu: "" }],
        so_luong_sv: 10,
      }));
      globalThis.__origEventsForTest = origEvents;
    `, sandbox);
    env.domMap["calendar-search-input"].value = "";
    const bigPromise = sandbox.handleExportAdminCalendarSchedule("xlsx");
    assert.strictEqual(env.domMap["https-export-preview-tbody"].children.length, 50, "Chỉ render tối đa 50 dòng xem trước");
    assert.strictEqual(env.domMap["https-export-preview-limit-note"].classList.contains("hidden"), false, "Phải hiện ghi chú giới hạn khi > 50 dòng");
    assert.ok(env.domMap["https-export-preview-limit-note"].textContent.includes("50 / 60"));
    env.domMap["btn-cancel-export-excel"].click();
    assert.strictEqual(await bigPromise, false);
    vm.runInContext(`loadedCalendarEvents = globalThis.__origEventsForTest;`, sandbox);

    // 1f. Bấm "Tải Excel (.xlsx)" (kèm từ khóa lọc) -> bảng lọc đúng 2 dòng phòng của COMP1701, gọi API và tải file .xlsx
    env.domMap["calendar-search-input"].value = "COMP1701";
    const confirmPromise = sandbox.handleExportAdminCalendarSchedule("xlsx");
    assert.strictEqual(env.domMap["https-export-preview-tbody"].children.length, 2);
    const filteredMetaTexts = env.domMap["https-export-preview-meta"].children.map((c) => c.textContent);
    assert.ok(
      filteredMetaTexts.some((t) => t.includes("COMP1701")),
      "Thanh thông số xem trước phải nêu bộ lọc đang áp dụng"
    );
    env.domMap["btn-confirm-export-excel"].click();
    assert.strictEqual(await confirmPromise, true);
    assert.strictEqual(modal.classList.contains("hidden"), true);
    assert.strictEqual(apiCalls.length, 1);
    assert.strictEqual(apiCalls[0].path, "/exams/2/export/lich_thi?format=xlsx&q=COMP1701");
    assert.strictEqual(env.downloads.length, 1);
    assert.strictEqual(env.downloads[0].download, "lich_thi_KTHK1_all.xlsx");
  }

  // =========================================================================
  // 2) ADMIN QUẢN LÝ DỮ LIỆU (auth.js + crud + import_export.js)
  // =========================================================================
  {
    const env = createDomEnv({
      "import-entity-select": [],
      "import-form-error": [],
      "import-form-status": ["hidden"],
      "btn-export-excel": [],
      "btn-export-csv": [],
    });
    env.domMap["import-entity-select"].value = "sinh_vien";
    const apiCalls = [];
    const sandbox = {
      console,
      Date,
      Math,
      Number,
      String,
      Array,
      Object,
      Set,
      Map,
      Promise,
      URLSearchParams,
      Blob: MockBlob,
      URL: { createObjectURL: () => "blob:crud-xlsx", revokeObjectURL: () => {} },
      setTimeout: (fn) => { fn(); return 1; },
      clearTimeout: () => {},
      document: env.doc,
      window: {
        location: { pathname: "/index.html", search: "", href: "/index.html" },
        addEventListener() {},
      },
      localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    };
    sandbox.window.document = env.doc;
    vm.createContext(sandbox);
    vm.runInContext(authCode, sandbox);
    vm.runInContext(crudBundleCode, sandbox);

    sandbox.getAccessToken = () => "fake-admin-jwt";
    sandbox.getCurrentUser = () => ({ vai_tro: "admin", ten_dang_nhap: "admin" });
    sandbox.apiFetch = async (endpoint) => {
      apiCalls.push(endpoint);
      const isCsv = endpoint.includes("format=csv");
      return {
        headers: {
          get: (k) =>
            String(k).toLowerCase() === "content-disposition"
              ? `attachment; filename="sinh_vien_backup.${isCsv ? "csv" : "xlsx"}"`
              : "",
        },
        blob: async () => new MockBlob([isCsv ? "\uFEFFmssv\r\n" : "PK\x03\x04"]),
      };
    };

    // 2a. Bấm Xuất Excel trong CRUD -> chọn Không -> không gọi API
    const cancelCrud = sandbox.exportSelectedEntityData("xlsx");
    const modal = env.domMap["https-export-excel-confirm-modal"];
    assert.strictEqual(modal.classList.contains("hidden"), false);
    assert.strictEqual(modal.style.zIndex, "60", "Modal xác nhận phải nổi trên modal Import (z-50)");
    assert.ok(env.domMap["https-export-confirm-message"].textContent.includes("Sinh viên"));
    assert.strictEqual(apiCalls.length, 0);
    env.domMap["btn-cancel-export-excel"].click();
    assert.strictEqual(await cancelCrud, false);
    assert.strictEqual(apiCalls.length, 0);

    // 2b. Bấm Xuất Excel trong CRUD -> chọn Có -> tải .xlsx
    const confirmCrud = sandbox.exportSelectedEntityData("xlsx");
    env.domMap["btn-confirm-export-excel"].click();
    assert.strictEqual(await confirmCrud, true);
    assert.strictEqual(apiCalls.length, 1);
    assert.strictEqual(apiCalls[0], "/export/sinh_vien?format=xlsx");
    assert.strictEqual(env.downloads.length, 1);
    assert.strictEqual(env.downloads[0].download, "sinh_vien_backup.xlsx");

    // 2c. Xuất CSV không mở modal xác nhận Excel
    const csvOk = await sandbox.exportSelectedEntityData("csv");
    assert.strictEqual(csvOk, true);
    assert.strictEqual(modal.classList.contains("hidden"), true);
    assert.strictEqual(apiCalls.length, 2);
  }

  // =========================================================================
  // 3) CỔNG SINH VIÊN (auth.js + portal.js)
  // =========================================================================
  {
    const env = createDomEnv({
      "btn-export-student-schedule": [],
      "student-error-banner": ["hidden"],
      "student-error-message": [],
      "student-event-modal": ["hidden"],
    });
    const fetchCalls = [];
    let failNextFetch = false;
    const sandbox = {
      console,
      Date,
      Math,
      Number,
      String,
      Array,
      Object,
      Set,
      Map,
      Promise,
      URLSearchParams,
      Blob: MockBlob,
      URL: { createObjectURL: () => "blob:student-xlsx", revokeObjectURL: () => {} },
      setTimeout: (fn) => { fn(); return 1; },
      clearTimeout: () => {},
      document: env.doc,
      window: {
        location: { pathname: "/student.html", search: "", href: "/student.html" },
        addEventListener() {},
      },
      localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
      fetch: async (url, opts) => {
        fetchCalls.push({ url, opts });
        if (failNextFetch) {
          failNextFetch = false;
          return {
            ok: false,
            json: async () => ({ detail: "Kỳ thi chưa công bố." }),
          };
        }
        return {
          ok: true,
          headers: {
            get: (k) =>
              String(k).toLowerCase() === "content-disposition"
                ? 'attachment; filename="lich_thi_KTHK1_5101104001.xlsx"'
                : "",
          },
          blob: async () => new MockBlob(["PK\x03\x04"]),
        };
      },
    };
    sandbox.window.document = env.doc;
    vm.createContext(sandbox);
    vm.runInContext(authCode, sandbox);
    vm.runInContext(studentCode, sandbox);

    sandbox.getAccessToken = () => "fake-student-jwt";
    vm.runInContext(`
      studentPublishedExams = [{ id: 5, ma_ky_thi: "KTHK1_2026", ten_ky_thi: "Thi Cuối Kỳ HK1", trang_thai: "cong_bo" }];
      studentActiveExamId = 5;
      studentScheduleEvents = [
        { id: "s1", ngay_thi: "2026-12-15", stt_ca: 1, ma_mon: "COMP1701", ten_mon: "Lý thuyết đồ thị", rooms: ["A101"] },
        { id: "s2", ngay_thi: "2026-12-16", stt_ca: 2, ma_mon: "COMP1016", ten_mon: "Cấu trúc dữ liệu", rooms: ["B201"] }
      ];
    `, sandbox);

    // 3a. Sinh viên bấm Tải lịch thi Excel -> mở Modal Xem trước 11 cột, chưa fetch
    const svCancel = sandbox.handleExportStudentSchedule();
    const modal = env.domMap["https-export-excel-confirm-modal"];
    assert.ok(modal, "Cổng sinh viên phải hiển thị hộp thoại xem trước xuất Excel");
    assert.strictEqual(modal.classList.contains("hidden"), false);
    assert.strictEqual(env.domMap["btn-confirm-export-excel"].textContent, "Tải Excel (.xlsx)");
    assert.strictEqual(env.domMap["btn-cancel-export-excel"].textContent, "Hủy");
    assert.strictEqual(env.domMap["https-export-confirm-message"].classList.contains("hidden"), true);
    assert.strictEqual(env.domMap["https-export-confirm-preview"].classList.contains("hidden"), false);
    assert.strictEqual(env.domMap["https-export-preview-doc-title"].textContent, "LỊCH THI CÁ NHÂN");
    assert.ok(env.domMap["https-export-preview-doc-subtitle"].textContent.includes("Thi Cuối Kỳ HK1"));
    assert.strictEqual(env.domMap["https-export-preview-thead"].children[0].children.length, 11);
    assert.strictEqual(env.domMap["https-export-preview-tbody"].children.length, 2);
    assert.strictEqual(env.domMap["https-export-preview-tbody"].children[0].children[5].textContent, "15/12/2026");
    assert.strictEqual(fetchCalls.length, 0, "Chưa bấm Tải Excel thì sinh viên không được gọi fetch");

    // Chọn "Hủy" -> hủy tải
    env.domMap["btn-cancel-export-excel"].click();
    assert.strictEqual(await svCancel, false);
    assert.strictEqual(modal.classList.contains("hidden"), true);
    assert.strictEqual(fetchCalls.length, 0);
    assert.strictEqual(env.downloads.length, 0);

    // 3b. Chọn "Tải Excel (.xlsx)" -> gọi fetch với Bearer token và tải tệp .xlsx
    const svConfirm = sandbox.handleExportStudentSchedule();
    env.domMap["btn-confirm-export-excel"].click();
    assert.strictEqual(await svConfirm, true);
    assert.strictEqual(modal.classList.contains("hidden"), true);
    assert.strictEqual(fetchCalls.length, 1);
    assert.strictEqual(fetchCalls[0].url, "/api/v1/exams/5/export/lich_thi?format=xlsx");
    assert.strictEqual(fetchCalls[0].opts.headers.Authorization, "Bearer fake-student-jwt");
    assert.strictEqual(env.downloads.length, 1);
    assert.strictEqual(env.downloads[0].download, "lich_thi_KTHK1_5101104001.xlsx");
    assert.strictEqual(env.domMap["btn-export-student-schedule"].disabled, false);

    // 3c. Khi API trả lỗi sau khi bấm Có -> hiển thị đúng banner lỗi student-error-banner
    failNextFetch = true;
    const svErr = sandbox.handleExportStudentSchedule();
    env.domMap["btn-confirm-export-excel"].click();
    assert.strictEqual(await svErr, false);
    assert.strictEqual(env.domMap["student-error-banner"].classList.contains("hidden"), false);
    assert.ok(env.domMap["student-error-message"].textContent.includes("chưa công bố"));
    assert.strictEqual(env.domMap["btn-export-student-schedule"].disabled, false);
  }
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
    assert res.returncode == 0, f"Node runtime export confirm test failed:\n{res.stderr or res.stdout}"


def test_caddy_serves_export_confirm_assets():
    """Nếu container Caddy đang chạy, kiểm tra HTTP 200 OK cho các tệp JS chứa hộp thoại xác nhận xuất Excel."""
    try:
        for path, marker in [
            ("/js/core/auth.js", "confirmExcelExportAction"),
            ("/js/admin/calendar.js", "confirmExcelExportAction"),
            ("/js/admin/crud/import_export.js", "confirmExcelExportAction"),
            ("/js/student/portal.js", "confirmExcelExportAction"),
        ]:
            with urllib.request.urlopen(BASE_URL + path, context=SSL_CTX, timeout=3) as resp:
                body = resp.read().decode("utf-8")
                assert resp.status == 200, f"GET {path} trả về {resp.status}"
                assert marker in body, f"GET {path} thiếu marker {marker}"
    except urllib.error.HTTPError:
        raise
    except urllib.error.URLError:
        pass


if __name__ == "__main__":
    test_static_markers_and_script_order()
    test_export_confirm_modal_runtime_admin_and_student()
    test_caddy_serves_export_confirm_assets()
    print("ALL EXPORT EXCEL CONFIRM UI TESTS PASSED!")
