/**
 * Quản lý dữ liệu đầu vào Admin (UC02 - UC06) & Import/Export CSV/Excel (UC07)
 * Đồng bộ trực tiếp với REST API Backend thông qua apiFetch() (web/js/core/api.js)
 * Toàn bộ thao tác DOM dùng createElement / textContent (chống XSS 100%).
 */

const CRUD_API_ENDPOINTS = {
  ky_thi: "/ky-thi",
  mon_hoc: "/mon-hoc",
  sinh_vien: "/sinh-vien",
  phong_thi: "/phong-thi",
  dang_ky_thi: "/dang-ky-thi",
};

const CRUD_DEFAULT_PAGE_SIZE = 25;

let studentRecords = [];
let editingMssv = null;
let editingStudentId = null;
let activeCrudEntity = "mon_hoc";
let pendingDeleteAction = null;
let feedbackTimerId = null;

const crudEntityState = {
  ky_thi: { loading: false, loaded: false, error: "" },
  mon_hoc: { loading: false, loaded: false, error: "" },
  sinh_vien: { loading: false, loaded: false, error: "" },
  phong_thi: { loading: false, loaded: false, error: "" },
  dang_ky_thi: { loading: false, loaded: false, error: "" },
};

const crudPaginationState = {
  ky_thi: { page: 1, pageSize: CRUD_DEFAULT_PAGE_SIZE, total: 0, q: "" },
  mon_hoc: { page: 1, pageSize: CRUD_DEFAULT_PAGE_SIZE, total: 0, q: "" },
  sinh_vien: { page: 1, pageSize: CRUD_DEFAULT_PAGE_SIZE, total: 0, q: "" },
  phong_thi: { page: 1, pageSize: CRUD_DEFAULT_PAGE_SIZE, total: 0, q: "" },
  dang_ky_thi: { page: 1, pageSize: CRUD_DEFAULT_PAGE_SIZE, total: 0, q: "" },
};

const crudSearchDebounceTimers = {};

const CRUD_MODAL_IDS = [
  "course-crud-modal",
  "student-crud-modal",
  "exam-crud-modal",
  "room-crud-modal",
  "registration-crud-modal",
  "import-data-modal",
  "delete-confirm-modal",
];

const CRUD_HEADINGS = {
  ky_thi: "Quản lý dữ liệu đầu vào: Kỳ thi",
  mon_hoc: "Quản lý dữ liệu đầu vào: Môn học",
  sinh_vien: "Quản lý dữ liệu đầu vào: Sinh viên",
  phong_thi: "Quản lý dữ liệu đầu vào: Phòng thi",
  dang_ky_thi: "Quản lý dữ liệu đầu vào: Đăng ký thi",
};

function isCrudApiEnabled() {
  return typeof apiFetch === "function";
}

function hasAdminSessionForCrud() {
  if (typeof getAccessToken === "function" && !getAccessToken()) {
    return false;
  }
  if (typeof getCurrentUser === "function") {
    const user = getCurrentUser();
    return Boolean(user && user.vai_tro === "admin");
  }
  return true;
}

function showCrudFeedback(message, variant = "success") {
  const banner = document.getElementById("crud-feedback-banner");
  const textEl = document.getElementById("crud-feedback-text");
  if (!banner || !textEl) return;

  if (feedbackTimerId !== null && typeof clearTimeout === "function") {
    clearTimeout(feedbackTimerId);
    feedbackTimerId = null;
  }

  textEl.textContent = String(message || "");
  const isError = variant === "error";
  banner.className = isError
    ? "flex items-center justify-between gap-3 px-4 py-2.5 rounded-xl border border-red-200 bg-red-50 text-red-700 text-xs font-medium"
    : "flex items-center justify-between gap-3 px-4 py-2.5 rounded-xl border border-emerald-200 bg-emerald-50 text-emerald-800 text-xs font-medium";
  if (typeof banner.setAttribute === "function") {
    banner.setAttribute("role", isError ? "alert" : "status");
  }

  if (!isError && typeof setTimeout === "function") {
    feedbackTimerId = setTimeout(() => {
      hideCrudFeedback();
    }, 4500);
  }
}

function hideCrudFeedback() {
  const banner = document.getElementById("crud-feedback-banner");
  if (!banner) return;
  if (feedbackTimerId !== null && typeof clearTimeout === "function") {
    clearTimeout(feedbackTimerId);
    feedbackTimerId = null;
  }
  banner.classList.remove("flex");
  banner.classList.add("hidden");
}

function setButtonBusyState(btnEl, busy, busyLabel) {
  if (!btnEl) return;
  if (busy) {
    if (!btnEl._idleText) {
      btnEl._idleText = btnEl.textContent || "";
    }
    btnEl.disabled = true;
    if (typeof btnEl.setAttribute === "function") {
      btnEl.setAttribute("aria-busy", "true");
    }
    if (busyLabel) btnEl.textContent = busyLabel;
  } else {
    btnEl.disabled = false;
    if (typeof btnEl.removeAttribute === "function") {
      btnEl.removeAttribute("aria-busy");
    }
    if (typeof btnEl._idleText === "string" && btnEl._idleText) {
      btnEl.textContent = btnEl._idleText;
      btnEl._idleText = "";
    }
  }
}

function extractCrudErrorMessage(err, fallbackMsg) {
  if (err && typeof err.message === "string" && err.message.trim()) {
    return err.message.trim();
  }
  return fallbackMsg || "Thao tác thất bại. Vui lòng thử lại.";
}

function renderTableStateRow(tbody, colSpan, options) {
  const tr = document.createElement("tr");
  const td = document.createElement("td");
  td.colSpan = colSpan;

  if (options.type === "loading") {
    td.className = "py-8 px-4 text-center text-xs text-slate-500 font-medium";
    td.textContent = options.message || "Đang tải dữ liệu từ máy chủ...";
    tr.appendChild(td);
    tbody.appendChild(tr);
    return;
  }

  if (options.type === "error") {
    td.className = "py-6 px-4 text-center text-xs text-red-700 bg-red-50/50";
    const wrap = document.createElement("div");
    wrap.className = "inline-flex flex-wrap items-center justify-center gap-3";
    if (typeof wrap.setAttribute === "function") {
      wrap.setAttribute("role", "alert");
    }

    const msg = document.createElement("span");
    msg.className = "font-medium";
    msg.textContent = options.message || "Không thể tải dữ liệu từ máy chủ.";
    wrap.appendChild(msg);

    if (typeof options.onRetry === "function") {
      const retryBtn = document.createElement("button");
      retryBtn.type = "button";
      retryBtn.className =
        "px-3 py-1 rounded-md border border-red-300 bg-white hover:bg-red-50 text-red-700 font-semibold text-xs transition";
      retryBtn.textContent = "Thử lại";
      retryBtn.onclick = options.onRetry;
      wrap.appendChild(retryBtn);
    }

    td.appendChild(wrap);
    tr.appendChild(td);
    tbody.appendChild(tr);
    return;
  }

  td.className = "py-8 px-4 text-center text-xs text-slate-500";
  td.textContent = options.message || "Chưa có dữ liệu.";
  tr.appendChild(td);
  tbody.appendChild(tr);
}

function setPanelBusyAttr(entity, isBusy) {
  const panel = document.getElementById(`crud-panel-${entity}`);
  if (!panel || typeof panel.setAttribute !== "function") return;
  panel.setAttribute("aria-busy", isBusy ? "true" : "false");
}

function renderEntityByKey(entity) {
  if (entity === "sinh_vien") renderStudentTable();
  else if (entity === "ky_thi") renderExamTable();
  else if (entity === "mon_hoc") renderCourseTable();
  else if (entity === "phong_thi") renderRoomTable();
  else if (entity === "dang_ky_thi") renderRegistrationTable();
}

/**
 * Tải danh sách bản ghi cho một danh mục từ FastAPI thông qua apiFetch().
 * @param {"ky_thi"|"mon_hoc"|"sinh_vien"|"phong_thi"|"dang_ky_thi"} entity
 * @param {{ force?: boolean }} [options]
 * @returns {Promise<Array>}
 */
async function loadCrudEntity(entity, options = {}) {
  const endpoint = CRUD_API_ENDPOINTS[entity];
  if (!endpoint || !isCrudApiEnabled() || !hasAdminSessionForCrud()) {
    return [];
  }

  const state = crudEntityState[entity];
  const pg = crudPaginationState[entity];
  if (state.loading && !options.force) {
    return [];
  }

  if (options.page != null) {
    pg.page = Math.max(1, Number(options.page) || 1);
  }
  if (options.pageSize != null) {
    pg.pageSize = Math.max(1, Number(options.pageSize) || CRUD_DEFAULT_PAGE_SIZE);
    pg.page = 1;
  }
  if (options.q !== undefined) {
    pg.q = String(options.q || "").trim();
    pg.page = 1;
  }

  state.loading = true;
  state.error = "";
  setPanelBusyAttr(entity, true);
  renderEntityByKey(entity);

  try {
    const skip = (pg.page - 1) * pg.pageSize;
    const params = new URLSearchParams({
      skip: String(skip),
      limit: String(pg.pageSize),
    });
    if (pg.q) params.set("q", pg.q);

    const rawResp = await apiFetch(`${endpoint}?${params.toString()}`, {
      method: "GET",
      parseJson: false,
    });
    let rows = [];
    let totalHeader = null;
    if (Array.isArray(rawResp)) {
      rows = rawResp;
    } else if (rawResp && typeof rawResp.json === "function") {
      if (rawResp.headers && typeof rawResp.headers.get === "function") {
        const hdr = rawResp.headers.get("X-Total-Count");
        if (hdr !== null && hdr !== "") {
          const parsedTotal = Number.parseInt(hdr, 10);
          if (Number.isFinite(parsedTotal) && parsedTotal >= 0) totalHeader = parsedTotal;
        }
      }
      const parsed = await rawResp.json();
      rows = Array.isArray(parsed) ? parsed : [];
    }

    pg.total = totalHeader !== null ? totalHeader : skip + rows.length;

    if (entity === "mon_hoc") courseRecords = rows;
    else if (entity === "sinh_vien") studentRecords = rows;
    else if (entity === "phong_thi") roomRecords = rows;
    else if (entity === "ky_thi") {
      examRecords = rows;
      if (typeof renderSidebarRecentExams === "function") {
        renderSidebarRecentExams(examRecords);
      }
    } else if (entity === "dang_ky_thi") {
      registrationRecords = rows;
    }

    state.loaded = true;
    state.error = "";
    return rows;
  } catch (err) {
    state.error = extractCrudErrorMessage(err, "Không thể tải dữ liệu từ máy chủ.");
    return [];
  } finally {
    state.loading = false;
    setPanelBusyAttr(entity, false);
    renderEntityByKey(entity);
    renderCrudPaginationBar(entity);
    if (entity === "mon_hoc" || entity === "sinh_vien" || entity === "ky_thi") {
      renderRegistrationTable();
    }
  }
}

function loadCrudEntityFromApi(entity, options = {}) {
  return loadCrudEntity(entity, options);
}

function renderCrudPaginationBar(entity) {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const panel = document.getElementById(`crud-panel-${entity}`);
  if (!panel) return;

  const pg = crudPaginationState[entity];
  if (!pg) return;

  const barId = `crud-pagination-${entity}`;
  let bar = document.getElementById(barId);
  if (!bar) {
    bar = document.createElement("div");
    bar.id = barId;
    bar.className =
      "mt-3 pt-3 border-t border-slate-200 flex flex-wrap items-center justify-between gap-3 text-xs text-slate-600 no-print";
    panel.appendChild(bar);
  }
  while (bar.firstChild) bar.removeChild(bar.firstChild);

  const total = Math.max(0, Number(pg.total) || 0);
  const totalPages = Math.max(1, Math.ceil(total / pg.pageSize));
  const startIdx = total === 0 ? 0 : (pg.page - 1) * pg.pageSize + 1;
  const endIdx = Math.min(total, pg.page * pg.pageSize);

  const infoSpan = document.createElement("span");
  infoSpan.className = "tabular-nums";
  infoSpan.textContent =
    total === 0
      ? "Hiển thị 0 bản ghi"
      : `Hiển thị ${startIdx}–${endIdx} / tổng ${total} bản ghi`;

  const controls = document.createElement("div");
  controls.className = "flex items-center gap-2";

  const sizeSelect = document.createElement("select");
  sizeSelect.setAttribute("aria-label", `Số dòng mỗi trang (${entity})`);
  sizeSelect.className =
    "px-2 py-1 rounded-md border border-slate-300 bg-white text-xs text-slate-700";
  [25, 50, 100].forEach((sz) => {
    const opt = document.createElement("option");
    opt.value = String(sz);
    opt.textContent = `${sz} / trang`;
    if (sz === pg.pageSize) opt.selected = true;
    sizeSelect.appendChild(opt);
  });
  sizeSelect.onchange = () => {
    loadCrudEntity(entity, { pageSize: Number(sizeSelect.value), force: true });
  };

  const prevBtn = document.createElement("button");
  prevBtn.type = "button";
  prevBtn.disabled = pg.page <= 1;
  prevBtn.className =
    "px-2.5 py-1 rounded-md border border-slate-300 bg-white hover:bg-slate-100 font-semibold text-slate-700 disabled:opacity-50 disabled:cursor-not-allowed transition";
  prevBtn.textContent = "Trước";
  prevBtn.onclick = () => {
    if (pg.page > 1) loadCrudEntity(entity, { page: pg.page - 1, force: true });
  };

  const pageLabel = document.createElement("span");
  pageLabel.className = "font-semibold text-slate-800 tabular-nums px-1";
  pageLabel.textContent = `Trang ${pg.page} / ${totalPages}`;

  const nextBtn = document.createElement("button");
  nextBtn.type = "button";
  nextBtn.disabled = pg.page >= totalPages;
  nextBtn.className =
    "px-2.5 py-1 rounded-md border border-slate-300 bg-white hover:bg-slate-100 font-semibold text-slate-700 disabled:opacity-50 disabled:cursor-not-allowed transition";
  nextBtn.textContent = "Sau";
  nextBtn.onclick = () => {
    if (pg.page < totalPages) loadCrudEntity(entity, { page: pg.page + 1, force: true });
  };

  controls.append(sizeSelect, prevBtn, pageLabel, nextBtn);
  bar.append(infoSpan, controls);
}

function scheduleServerSearch(entity, rawQuery) {
  if (!isCrudApiEnabled() || !hasAdminSessionForCrud()) return;
  const pg = crudPaginationState[entity];
  if (!pg) return;
  const q = String(rawQuery || "").trim();
  if (pg.q === q && crudEntityState[entity] && crudEntityState[entity].loaded) return;
  clearTimeout(crudSearchDebounceTimers[entity]);
  crudSearchDebounceTimers[entity] = setTimeout(() => {
    loadCrudEntity(entity, { q, page: 1, force: true });
  }, 250);
}

/**
 * Tải đồng thời toàn bộ 5 danh mục dữ liệu quản trị từ API Backend.
 */
async function loadAllCrudEntities(options = {}) {
  if (!isCrudApiEnabled() || !hasAdminSessionForCrud()) return;
  const keys = ["mon_hoc", "sinh_vien", "phong_thi", "ky_thi", "dang_ky_thi"];
  await Promise.allSettled(keys.map((key) => loadCrudEntity(key, options)));
}

function setInputLockedState(inputEl, locked) {
  if (!inputEl) return;
  inputEl.readOnly = Boolean(locked);
  inputEl.classList.toggle("bg-slate-100", Boolean(locked));
  inputEl.classList.toggle("text-slate-500", Boolean(locked));
  inputEl.classList.toggle("cursor-not-allowed", Boolean(locked));
  inputEl.classList.toggle("bg-white", !locked);
}

function openCrudModal(modalId, focusInputId) {
  const modal = document.getElementById(modalId);
  if (!modal) return;
  modal.classList.remove("hidden");
  document.body.classList.add("overflow-hidden");
  if (
    typeof window !== "undefined" &&
    window.httpsMotion &&
    typeof window.httpsMotion.animateModalOpen === "function"
  ) {
    window.httpsMotion.animateModalOpen(modal);
  }
  if (focusInputId) {
    const focusEl = document.getElementById(focusInputId);
    if (focusEl && typeof focusEl.focus === "function") {
      focusEl.focus();
    }
  }
}

function closeCrudModal(modalId) {
  const modal = document.getElementById(modalId);
  if (!modal) return;
  if (
    typeof window !== "undefined" &&
    window.httpsMotion &&
    typeof window.httpsMotion.killModalTweens === "function"
  ) {
    window.httpsMotion.killModalTweens(modal);
  }
  modal.classList.add("hidden");
  const anyOpen = CRUD_MODAL_IDS.some((id) => {
    const el = document.getElementById(id);
    return el && !el.classList.contains("hidden");
  });
  if (!anyOpen) {
    document.body.classList.remove("overflow-hidden");
  }
}

function closeAllCrudModals() {
  pendingDeleteAction = null;
  editingCourseCode = null;
  editingCourseId = null;
  editingMssv = null;
  editingStudentId = null;
  editingExamCode = null;
  editingExamId = null;
  editingRoomCode = null;
  editingRoomId = null;
  editingRegistrationId = null;
  selectedImportFile = null;
  parsedImportPreview = null;
  const delErrEl = document.getElementById("delete-alert-error");
  if (delErrEl) {
    delErrEl.textContent = "";
    delErrEl.classList.add("hidden");
  }
  CRUD_MODAL_IDS.forEach((id) => {
    const el = document.getElementById(id);
    if (el) {
      if (
        typeof window !== "undefined" &&
        window.httpsMotion &&
        typeof window.httpsMotion.killModalTweens === "function"
      ) {
        window.httpsMotion.killModalTweens(el);
      }
      el.classList.add("hidden");
    }
  });
  document.body.classList.remove("overflow-hidden");
}

function openDeleteAlert(title, message, onConfirm) {
  const titleEl = document.getElementById("delete-alert-title");
  const msgEl = document.getElementById("delete-alert-message");
  const errEl = document.getElementById("delete-alert-error");
  if (titleEl) titleEl.textContent = title;
  if (msgEl) msgEl.textContent = message;
  if (errEl) {
    errEl.textContent = "";
    errEl.classList.add("hidden");
  }
  pendingDeleteAction = typeof onConfirm === "function" ? onConfirm : null;
  openCrudModal("delete-confirm-modal", "btn-cancel-delete");
}

function closeDeleteAlert() {
  pendingDeleteAction = null;
  const errEl = document.getElementById("delete-alert-error");
  if (errEl) {
    errEl.textContent = "";
    errEl.classList.add("hidden");
  }
  closeCrudModal("delete-confirm-modal");
}

async function confirmPendingDelete() {
  const action = pendingDeleteAction;
  const confirmBtn = document.getElementById("btn-confirm-delete");
  const errEl = document.getElementById("delete-alert-error");
  if (errEl) {
    errEl.textContent = "";
    errEl.classList.add("hidden");
  }

  if (typeof action !== "function") {
    closeDeleteAlert();
    return;
  }

  setButtonBusyState(confirmBtn, true, "Đang xóa...");
  try {
    await action();
    closeDeleteAlert();
  } catch (err) {
    const msg = extractCrudErrorMessage(err, "Không thể xóa bản ghi. Vui lòng thử lại.");
    if (errEl) {
      errEl.textContent = msg;
      errEl.classList.remove("hidden");
    }
    showCrudFeedback(msg, "error");
  } finally {
    setButtonBusyState(confirmBtn, false);
  }
}

function handleCrudModalBackdropClick(event, modalId) {
  if (event && event.target === event.currentTarget) {
    if (modalId === "course-crud-modal") closeCourseModal();
    else if (modalId === "student-crud-modal") closeStudentModal();
    else if (modalId === "exam-crud-modal") closeExamModal();
    else if (modalId === "room-crud-modal") closeRoomModal();
    else if (modalId === "registration-crud-modal") closeRegistrationModal();
    else if (modalId === "import-data-modal") closeImportModal();
    else if (modalId === "delete-confirm-modal") closeDeleteAlert();
    else closeCrudModal(modalId);
  }
}

function switchCrudEntity(entity) {
  const validEntity = CRUD_HEADINGS[entity] ? entity : "mon_hoc";
  if (activeCrudEntity && activeCrudEntity !== validEntity && selectedRowKeys[activeCrudEntity]) {
    selectedRowKeys[activeCrudEntity].clear();
    syncBulkSelectionUI(activeCrudEntity, []);
  }
  activeCrudEntity = validEntity;
  let activePanel = null;
  Object.keys(CRUD_HEADINGS).forEach((key) => {
    const el = document.getElementById(`crud-panel-${key}`);
    if (el) {
      el.classList.toggle("hidden", key !== validEntity);
      if (key === validEntity) {
        activePanel = el;
      }
    }
  });

  const headingEl = document.getElementById("crud-active-heading");
  if (headingEl) headingEl.textContent = CRUD_HEADINGS[validEntity];

  document.querySelectorAll("[data-crud-nav]").forEach((btn) => {
    const isActive = btn.getAttribute("data-crud-nav") === validEntity;
    btn.className = isActive
      ? "admin-nav-btn flex items-center gap-2 px-4 py-2.5 text-xs sm:text-sm font-bold text-blue-700 border-b-2 border-blue-700 bg-white transition whitespace-nowrap"
      : "admin-nav-btn flex items-center gap-2 px-4 py-2.5 text-xs sm:text-sm font-medium text-slate-600 hover:text-blue-700 hover:border-slate-300 border-b-2 border-transparent bg-white transition whitespace-nowrap";
    btn.setAttribute("aria-current", isActive ? "page" : "false");
  });

  renderEntityByKey(validEntity);
  const st = crudEntityState[validEntity];
  if (isCrudApiEnabled() && hasAdminSessionForCrud() && st && !st.loaded && !st.loading) {
    loadCrudEntity(validEntity);
  }

  if (
    activePanel &&
    typeof window !== "undefined" &&
    window.httpsMotion &&
    typeof window.httpsMotion.animatePanelSwitch === "function"
  ) {
    window.httpsMotion.animatePanelSwitch(activePanel);
  }
}

const selectedRowKeys = {
  ky_thi: new Set(),
  mon_hoc: new Set(),
  sinh_vien: new Set(),
  phong_thi: new Set(),
  dang_ky_thi: new Set(),
};

const visibleRowKeys = {
  ky_thi: [],
  mon_hoc: [],
  sinh_vien: [],
  phong_thi: [],
  dang_ky_thi: [],
};

const BULK_DELETE_CONFIG = {
  ky_thi: {
    noun: "kỳ thi",
    getRecords: () => examRecords,
    setRecords: (rows) => {
      examRecords = rows;
    },
    getKey: (r) => (r.id != null ? String(r.id) : `code:${r.ma_ky_thi}`),
    getLabel: (r) => r.ma_ky_thi || String(r.id),
    cascadeWarning:
      "Lưu ý: Toàn bộ đăng ký thi, ca thi và lịch thi thuộc các kỳ thi này cũng sẽ bị xóa theo.",
    afterDelete: (deletedSet) => {
      registrationRecords = registrationRecords.filter(
        (r) => !deletedSet.has(String(r.ky_thi_id))
      );
      if (typeof renderSidebarRecentExams === "function") {
        renderSidebarRecentExams(examRecords);
      }
      renderRegistrationTable();
    },
  },
  mon_hoc: {
    noun: "môn học",
    getRecords: () => courseRecords,
    setRecords: (rows) => {
      courseRecords = rows;
    },
    getKey: (r) => (r.id != null ? String(r.id) : `code:${r.ma_mon}`),
    getLabel: (r) => r.ma_mon || String(r.id),
    cascadeWarning:
      "Lưu ý: Toàn bộ đăng ký thi và lịch thi liên quan đến các môn học này cũng sẽ bị xóa theo.",
    afterDelete: (deletedSet) => {
      registrationRecords = registrationRecords.filter(
        (r) => !deletedSet.has(String(r.mon_hoc_id))
      );
      renderRegistrationTable();
    },
  },
  sinh_vien: {
    noun: "sinh viên",
    getRecords: () => studentRecords,
    setRecords: (rows) => {
      studentRecords = rows;
    },
    getKey: (r) => (r.id != null ? String(r.id) : `code:${r.mssv}`),
    getLabel: (r) => r.mssv || String(r.id),
    cascadeWarning:
      "Lưu ý: Toàn bộ lượt đăng ký thi của các sinh viên này cũng sẽ bị xóa theo.",
    afterDelete: (deletedSet) => {
      registrationRecords = registrationRecords.filter(
        (r) => !deletedSet.has(String(r.sinh_vien_id))
      );
      renderRegistrationTable();
    },
  },
  phong_thi: {
    noun: "phòng thi",
    getRecords: () => roomRecords,
    setRecords: (rows) => {
      roomRecords = rows;
    },
    getKey: (r) => (r.id != null ? String(r.id) : `code:${r.ma_phong}`),
    getLabel: (r) => r.ma_phong || String(r.id),
    cascadeWarning: "",
    afterDelete: null,
  },
  dang_ky_thi: {
    noun: "lượt đăng ký thi",
    getRecords: () => registrationRecords,
    setRecords: (rows) => {
      registrationRecords = rows;
    },
    getKey: (r) => String(r.id),
    getLabel: (r) => {
      const e = enrichRegistrationRecord(r);
      return `${e.ma_mon || "?"}-${e.mssv || "?"}`;
    },
    cascadeWarning: "",
    afterDelete: null,
  },
};

function syncBulkSelectionUI(entity, currentVisibleKeys) {
  const sel = selectedRowKeys[entity];
  const cfg = BULK_DELETE_CONFIG[entity];
  if (!sel || !cfg) return;

  const visible = Array.isArray(currentVisibleKeys) ? currentVisibleKeys : [];
  visibleRowKeys[entity] = visible;

  const visibleSet = new Set(visible);
  Array.from(sel).forEach((key) => {
    if (!visibleSet.has(key)) sel.delete(key);
  });

  const selectedCount = sel.size;
  const selectAllEl = document.getElementById(`select-all-${entity}`);
  if (selectAllEl) {
    selectAllEl.disabled = visible.length === 0;
    selectAllEl.checked = visible.length > 0 && selectedCount === visible.length;
    selectAllEl.indeterminate = selectedCount > 0 && selectedCount < visible.length;
  }

  const barEl = document.getElementById(`bulk-bar-${entity}`);
  const countEl = document.getElementById(`bulk-count-${entity}`);
  const delBtnEl = document.getElementById(`btn-bulk-delete-${entity}`);
  if (barEl) {
    barEl.classList.toggle("hidden", selectedCount === 0);
  }
  if (countEl) {
    countEl.textContent = `Đã chọn ${selectedCount} ${cfg.noun}`;
  }
  if (delBtnEl) {
    delBtnEl.textContent = `Xóa đã chọn (${selectedCount})`;
  }
}

function createSelectCheckboxCell(entity, rowKey, ariaLabel, trEl) {
  const td = document.createElement("td");
  td.className = "py-2.5 px-3 text-center w-10";

  const cb = document.createElement("input");
  cb.type = "checkbox";
  cb.className =
    "w-3.5 h-3.5 rounded border-slate-300 text-blue-600 focus:ring-blue-600 cursor-pointer align-middle";
  cb.setAttribute("aria-label", ariaLabel);
  cb.setAttribute("data-row-key", rowKey);
  const isSelected = Boolean(selectedRowKeys[entity] && selectedRowKeys[entity].has(rowKey));
  cb.checked = isSelected;
  if (trEl && isSelected) {
    trEl.classList.add("bg-blue-50/60");
  }
  cb.onchange = () => toggleRowSelection(entity, rowKey, cb.checked, trEl);

  td.appendChild(cb);
  return td;
}

function toggleRowSelection(entity, rowKey, checked, trEl) {
  const sel = selectedRowKeys[entity];
  if (!sel) return;
  if (checked) sel.add(rowKey);
  else sel.delete(rowKey);
  if (trEl && trEl.classList) {
    trEl.classList.toggle("bg-blue-50/60", Boolean(checked));
  }
  syncBulkSelectionUI(entity, visibleRowKeys[entity]);
}

function toggleSelectAllEntity(entity, checked) {
  const sel = selectedRowKeys[entity];
  if (!sel) return;
  sel.clear();
  if (checked) {
    (visibleRowKeys[entity] || []).forEach((key) => sel.add(key));
  }
  renderEntityByKey(entity);
}

function clearBulkSelection(entity) {
  const sel = selectedRowKeys[entity];
  if (!sel) return;
  sel.clear();
  renderEntityByKey(entity);
}

function formatBulkPreviewLabels(items, getLabel) {
  const labels = items.map(getLabel);
  if (labels.length <= 3) return labels.join(", ");
  return `${labels.slice(0, 3).join(", ")} và ${labels.length - 3} mục khác`;
}

function formatBulkFailureSummary(failed) {
  const preview = failed
    .slice(0, 3)
    .map((item) => `${item.label} (${item.reason})`)
    .join("; ");
  return failed.length > 3 ? `${preview}; và ${failed.length - 3} mục khác` : preview;
}

function bulkDeleteEntity(entity) {
  const cfg = BULK_DELETE_CONFIG[entity];
  const sel = selectedRowKeys[entity];
  if (!cfg || !sel || sel.size === 0) return;

  const selectedItems = cfg.getRecords().filter((rec) => sel.has(cfg.getKey(rec)));
  if (selectedItems.length === 0) {
    clearBulkSelection(entity);
    return;
  }

  const preview = formatBulkPreviewLabels(selectedItems, cfg.getLabel);
  const cascadePart = cfg.cascadeWarning ? ` ${cfg.cascadeWarning}` : "";
  const message = `Bạn có chắc chắn muốn xóa ${selectedItems.length} ${cfg.noun} (${preview})?${cascadePart} Hành động này không thể hoàn tác.`;

  openDeleteAlert(`Xác nhận xóa ${selectedItems.length} ${cfg.noun}`, message, async () => {
    let deletedKeySet = new Set();

    if (isCrudApiEnabled()) {
      const ids = selectedItems.filter((r) => r.id != null).map((r) => r.id);
      if (ids.length > 0) {
        const res = await apiFetch(`${CRUD_API_ENDPOINTS[entity]}/bulk-delete`, {
          method: "POST",
          body: { ids },
        });
        const deletedIds = Array.isArray(res && res.deleted_ids) ? res.deleted_ids : [];
        const failed = Array.isArray(res && res.failed) ? res.failed : [];
        deletedKeySet = new Set(deletedIds.map((id) => String(id)));

        if (deletedKeySet.size > 0) {
          cfg.setRecords(cfg.getRecords().filter((r) => !deletedKeySet.has(cfg.getKey(r))));
          if (typeof cfg.afterDelete === "function") {
            cfg.afterDelete(deletedKeySet);
          }
        }

        sel.clear();
        renderEntityByKey(entity);

        if (failed.length === 0) {
          showCrudFeedback(`Đã xóa thành công ${deletedIds.length} ${cfg.noun}.`, "success");
        } else if (deletedIds.length > 0) {
          showCrudFeedback(
            `Đã xóa ${deletedIds.length} ${cfg.noun}. Không thể xóa ${failed.length} mục: ${formatBulkFailureSummary(failed)}.`,
            "error"
          );
        } else {
          showCrudFeedback(
            `Không thể xóa ${failed.length} ${cfg.noun}: ${formatBulkFailureSummary(failed)}.`,
            "error"
          );
        }
        return;
      }
    }

    deletedKeySet = new Set(selectedItems.map(cfg.getKey));
    cfg.setRecords(cfg.getRecords().filter((r) => !deletedKeySet.has(cfg.getKey(r))));
    if (typeof cfg.afterDelete === "function") {
      cfg.afterDelete(deletedKeySet);
    }
    sel.clear();
    renderEntityByKey(entity);
    showCrudFeedback(`Đã xóa thành công ${deletedKeySet.size} ${cfg.noun}.`, "success");
  });
}

function createTableActionCell(onEdit, onDelete) {
  const tdAct = document.createElement("td");
  tdAct.className = "py-2.5 px-3 text-center whitespace-nowrap";

  const btnGroup = document.createElement("div");
  btnGroup.className = "inline-flex items-center justify-center gap-1.5";

  const btnEdit = document.createElement("button");
  btnEdit.type = "button";
  btnEdit.className =
    "px-2.5 py-1 rounded-md border border-blue-200 bg-blue-50 hover:bg-blue-100 text-blue-700 font-semibold text-xs transition";
  btnEdit.textContent = "Sửa";
  btnEdit.onclick = onEdit;

  const btnDel = document.createElement("button");
  btnDel.type = "button";
  btnDel.className =
    "px-2.5 py-1 rounded-md border border-red-200 bg-red-50 hover:bg-red-100 text-red-700 font-semibold text-xs transition";
  btnDel.textContent = "Xóa";
  btnDel.onclick = onDelete;

  btnGroup.append(btnEdit, btnDel);
  tdAct.appendChild(btnGroup);
  return tdAct;
}


document.addEventListener("DOMContentLoaded", () => {
  const entity = new URLSearchParams(window.location.search).get("entity");
  if (entity && CRUD_HEADINGS[entity]) {
    switchCrudEntity(entity);
  } else {
    renderCourseTable();
    renderStudentTable();
    renderExamTable();
    renderRoomTable();
    renderRegistrationTable();
  }

  if (isCrudApiEnabled() && hasAdminSessionForCrud()) {
    loadAllCrudEntities();
  }

  const serverSearchBindings = [
    ["mon_hoc", "course-search-input"],
    ["sinh_vien", "student-search-input"],
    ["ky_thi", "exam-search-input"],
    ["phong_thi", "room-search-input"],
    ["dang_ky_thi", "registration-search-input"],
  ];
  serverSearchBindings.forEach(([entityKey, inputId]) => {
    const inp = document.getElementById(inputId);
    if (inp) {
      inp.addEventListener("input", () => scheduleServerSearch(entityKey, inp.value));
    }
  });

  const dropzone = document.getElementById("import-dropzone");
  if (dropzone) {
    dropzone.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        triggerImportFilePicker();
      }
    });
    dropzone.addEventListener("dragover", (event) => {
      event.preventDefault();
      dropzone.classList.add("border-blue-500", "bg-blue-100/60");
    });
    dropzone.addEventListener("dragleave", () => {
      dropzone.classList.remove("border-blue-500", "bg-blue-100/60");
    });
    dropzone.addEventListener("drop", (event) => {
      event.preventDefault();
      dropzone.classList.remove("border-blue-500", "bg-blue-100/60");
      const file = event.dataTransfer && event.dataTransfer.files ? event.dataTransfer.files[0] : null;
      selectImportFile(file);
    });
  }
});
