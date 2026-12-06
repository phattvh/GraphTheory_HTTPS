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

function renderStudentTable() {
  const tbody = document.getElementById("student-table-body");
  const countEl = document.getElementById("student-count-label");
  const searchEl = document.getElementById("student-search-input");
  if (!tbody) return;

  const st = crudEntityState.sinh_vien;
  const q = (searchEl ? searchEl.value : "").trim().toLowerCase();
  const filtered = q
    ? studentRecords.filter(
        (sv) =>
          (sv.mssv || "").toLowerCase().includes(q) ||
          (sv.ho_ten || "").toLowerCase().includes(q) ||
          (sv.email || "").toLowerCase().includes(q) ||
          (sv.lop_sinh_hoat || "").toLowerCase().includes(q)
      )
    : studentRecords;

  if (countEl) {
    countEl.textContent = st.loading
      ? "Danh sách sinh viên (đang tải...)"
      : `Danh sách sinh viên (${filtered.length} sinh viên)`;
  }

  tbody.replaceChildren();
  if (st.loading && studentRecords.length === 0) {
    syncBulkSelectionUI("sinh_vien", []);
    renderTableStateRow(tbody, 6, { type: "loading", message: "Đang tải danh sách sinh viên..." });
    return;
  }
  if (st.error && studentRecords.length === 0) {
    syncBulkSelectionUI("sinh_vien", []);
    renderTableStateRow(tbody, 6, {
      type: "error",
      message: st.error,
      onRetry: () => loadCrudEntity("sinh_vien", { force: true }),
    });
    return;
  }
  if (filtered.length === 0) {
    syncBulkSelectionUI("sinh_vien", []);
    renderTableStateRow(tbody, 6, {
      type: "empty",
      message: q
        ? "Không tìm thấy sinh viên phù hợp với từ khóa tìm kiếm."
        : "Chưa có sinh viên nào. Nhấn '+ Thêm sinh viên' hoặc 'Nạp & xuất dữ liệu' để bắt đầu.",
    });
    return;
  }

  const rowKeyFn = BULK_DELETE_CONFIG.sinh_vien.getKey;
  syncBulkSelectionUI("sinh_vien", filtered.map(rowKeyFn));

  filtered.forEach((sv) => {
    const tr = document.createElement("tr");
    tr.className = "hover:bg-slate-50";

    const tdSelect = createSelectCheckboxCell(
      "sinh_vien",
      rowKeyFn(sv),
      `Chọn sinh viên ${sv.mssv || ""}`,
      tr
    );

    const tdMssv = document.createElement("td");
    tdMssv.className = "py-2.5 px-3 text-center font-semibold text-slate-900 font-mono tabular-nums";
    tdMssv.textContent = sv.mssv || "";

    const tdName = document.createElement("td");
    tdName.className = "py-2.5 px-3";
    tdName.textContent = sv.ho_ten || "";

    const tdEmail = document.createElement("td");
    tdEmail.className = "py-2.5 px-3 text-slate-600";
    tdEmail.textContent = sv.email || "-";

    const tdClass = document.createElement("td");
    tdClass.className = "py-2.5 px-3 text-center font-mono text-blue-700 font-semibold";
    tdClass.textContent = sv.lop_sinh_hoat || "-";

    const tdAct = createTableActionCell(
      () => startEditStudent(sv.mssv),
      () => deleteStudent(sv.mssv)
    );
    const btnGroup = tdAct.firstElementChild || tdAct;
    const btnReset = document.createElement("button");
    btnReset.type = "button";
    btnReset.setAttribute("data-reset-password", String(sv.mssv || ""));
    btnReset.className =
      "px-2.5 py-1 rounded-md border border-amber-200 bg-amber-50 hover:bg-amber-100 text-amber-800 font-semibold text-xs transition cursor-pointer";
    btnReset.textContent = "Đổi mật khẩu";
    btnReset.onclick = () => resetStudentPassword(sv);
    btnGroup.append(btnReset);
    tr.append(tdSelect, tdMssv, tdName, tdEmail, tdClass, tdAct);
    tbody.appendChild(tr);
  });
}

function resetStudentPassword(sv) {
  if (!sv || !sv.mssv) return;
  const label = `${sv.mssv} - ${sv.ho_ten || ""}`.trim();
  openDeleteAlert(
    "Đặt lại mật khẩu sinh viên",
    `Đặt lại mật khẩu tài khoản sinh viên "${label}" về mặc định (MSSV: ${sv.mssv})? Nếu chưa có tài khoản đăng nhập, hệ thống sẽ tự tạo mới.`,
    async () => {
      if (isCrudApiEnabled() && sv.id != null) {
        const res = await apiFetch(`/sinh-vien/${sv.id}/reset-password`, {
          method: "POST",
        });
        showCrudFeedback(
          (res && res.message) || `Đã đặt lại mật khẩu tài khoản ${sv.mssv} về MSSV.`,
          "success"
        );
      } else {
        showCrudFeedback(`Đã đặt lại mật khẩu tài khoản ${sv.mssv} về MSSV.`, "success");
      }
    }
  );
}

function resetStudentForm() {
  editingMssv = null;
  editingStudentId = null;
  const form = document.getElementById("student-crud-form");
  const mssvInput = document.getElementById("sv-form-mssv");
  const errEl = document.getElementById("student-form-error");
  const createAccWrap = document.getElementById("sv-create-account-wrap");
  if (form) form.reset();
  if (createAccWrap && createAccWrap.classList) createAccWrap.classList.remove("hidden");
  setInputLockedState(mssvInput, false);
  if (errEl) errEl.textContent = "";
}

function openStudentModal() {
  resetStudentForm();
  const titleEl = document.getElementById("student-modal-title");
  const submitEl = document.getElementById("student-modal-submit");
  if (titleEl) titleEl.textContent = "Thêm sinh viên mới";
  if (submitEl) submitEl.textContent = "+ Thêm sinh viên";
  openCrudModal("student-crud-modal", "sv-form-mssv");
}

function closeStudentModal() {
  resetStudentForm();
  closeCrudModal("student-crud-modal");
}

async function saveStudentForm(event) {
  event.preventDefault();
  const mssvInput = document.getElementById("sv-form-mssv");
  const nameInput = document.getElementById("sv-form-hoten");
  const emailInput = document.getElementById("sv-form-email");
  const classInput = document.getElementById("sv-form-lop");
  const errEl = document.getElementById("student-form-error");
  const submitBtn = document.getElementById("student-modal-submit");
  if (errEl) errEl.textContent = "";

  const mssv = mssvInput.value.trim().toUpperCase();
  const ho_ten = nameInput.value.trim();
  const email = emailInput.value.trim();
  const lop_sinh_hoat = classInput.value.trim().toUpperCase();
  const tao_tai_khoan = true;
  if (!mssv || !ho_ten) {
    if (errEl) errEl.textContent = "Vui lòng nhập đầy đủ MSSV và họ tên sinh viên.";
    return;
  }

  const isEditing = Boolean(editingMssv);
  if (isCrudApiEnabled()) {
    setButtonBusyState(submitBtn, true, "Đang lưu...");
    try {
      let saved = null;
      if (isEditing && editingStudentId != null) {
        saved = await apiFetch(`/sinh-vien/${editingStudentId}`, {
          method: "PUT",
          body: {
            ho_ten,
            email: email || null,
            lop_sinh_hoat: lop_sinh_hoat || null,
          },
        });
        const idx = studentRecords.findIndex((s) => s.id === editingStudentId || s.mssv === editingMssv);
        if (idx >= 0) studentRecords[idx] = saved;
        else studentRecords.unshift(saved);
        showCrudFeedback(`Đã cập nhật thông tin sinh viên ${saved.mssv}.`);
      } else {
        saved = await apiFetch("/sinh-vien", {
          method: "POST",
          body: {
            mssv,
            ho_ten,
            email: email || null,
            lop_sinh_hoat: lop_sinh_hoat || null,
            tao_tai_khoan,
          },
        });
        studentRecords.unshift(saved);
        showCrudFeedback(
          tao_tai_khoan
            ? `Đã thêm sinh viên ${saved.mssv} và tạo tài khoản đăng nhập (mật khẩu = ${saved.mssv}).`
            : `Đã thêm mới sinh viên ${saved.mssv}.`
        );
      }
      closeStudentModal();
      renderStudentTable();
      renderRegistrationTable();
    } catch (err) {
      if (errEl) errEl.textContent = extractCrudErrorMessage(err, "Không thể lưu thông tin sinh viên.");
    } finally {
      setButtonBusyState(submitBtn, false);
    }
    return;
  }

  const existingIdx = studentRecords.findIndex((s) => s.mssv === (editingMssv || mssv));
  const record = { id: existingIdx >= 0 ? studentRecords[existingIdx].id : Date.now(), mssv, ho_ten, email, lop_sinh_hoat };
  if (existingIdx >= 0) {
    studentRecords[existingIdx] = record;
  } else {
    studentRecords.unshift(record);
  }

  closeStudentModal();
  renderStudentTable();
  renderRegistrationTable();
}

function startEditStudent(mssv) {
  const sv = studentRecords.find((s) => s.mssv === mssv);
  if (!sv) return;
  editingMssv = sv.mssv;
  editingStudentId = sv.id != null ? sv.id : null;
  const mssvInput = document.getElementById("sv-form-mssv");
  mssvInput.value = sv.mssv;
  setInputLockedState(mssvInput, true);
  document.getElementById("sv-form-hoten").value = sv.ho_ten || "";
  document.getElementById("sv-form-email").value = sv.email || "";
  document.getElementById("sv-form-lop").value = sv.lop_sinh_hoat || "";
  const createAccWrap = document.getElementById("sv-create-account-wrap");
  if (createAccWrap && createAccWrap.classList) createAccWrap.classList.add("hidden");
  const errEl = document.getElementById("student-form-error");
  if (errEl) errEl.textContent = "";
  const titleEl = document.getElementById("student-modal-title");
  const submitEl = document.getElementById("student-modal-submit");
  if (titleEl) titleEl.textContent = "Chỉnh sửa sinh viên";
  if (submitEl) submitEl.textContent = "Lưu thay đổi";
  openCrudModal("student-crud-modal", "sv-form-hoten");
}

function deleteStudent(mssv) {
  const sv = studentRecords.find((s) => s.mssv === mssv);
  const label = sv ? `${sv.mssv} - ${sv.ho_ten}` : mssv;
  openDeleteAlert(
    "Xác nhận xóa sinh viên",
    `Bạn có chắc chắn muốn xóa sinh viên "${label}"? Hành động này không thể hoàn tác.`,
    async () => {
      if (isCrudApiEnabled() && sv && sv.id != null) {
        await apiFetch(`/sinh-vien/${sv.id}?xoa_tai_khoan=true`, { method: "DELETE" });
        showCrudFeedback(`Đã xóa sinh viên ${sv.mssv}.`);
      }
      studentRecords = studentRecords.filter((s) => s.mssv !== mssv);
      registrationRecords = registrationRecords.filter(
        (r) => !(sv && sv.id != null && r.sinh_vien_id === sv.id) && r.mssv !== mssv
      );
      if (editingMssv === mssv) closeStudentModal();
      renderStudentTable();
      renderRegistrationTable();
    }
  );
}

let examRecords = [];
let editingExamCode = null;
let editingExamId = null;

const EXAM_STATUS_META = {
  khoi_tao: { label: "Khởi tạo", cls: "bg-slate-100 text-slate-700" },
  da_xep_lich: { label: "Đã xếp lịch", cls: "bg-amber-100 text-amber-800" },
  cong_bo: { label: "Công bố", cls: "bg-emerald-100 text-emerald-700" },
};

function formatDateVi(isoDate) {
  if (!isoDate || !String(isoDate).includes("-")) return isoDate || "";
  const [y, m, d] = String(isoDate).slice(0, 10).split("-");
  return `${d}/${m}/${y}`;
}

function renderExamTable() {
  const tbody = document.getElementById("exam-table-body");
  const countEl = document.getElementById("exam-count-label");
  const searchEl = document.getElementById("exam-search-input");
  if (!tbody) return;

  const st = crudEntityState.ky_thi;
  const q = (searchEl ? searchEl.value : "").trim().toLowerCase();
  const filtered = q
    ? examRecords.filter(
        (kt) =>
          (kt.ma_ky_thi || "").toLowerCase().includes(q) ||
          (kt.ten_ky_thi || "").toLowerCase().includes(q) ||
          (kt.trang_thai || "").toLowerCase().includes(q)
      )
    : examRecords;

  if (countEl) {
    countEl.textContent = st.loading
      ? "Danh sách kỳ thi (đang tải...)"
      : `Danh sách kỳ thi (${filtered.length} kỳ thi)`;
  }

  tbody.replaceChildren();
  if (st.loading && examRecords.length === 0) {
    syncBulkSelectionUI("ky_thi", []);
    renderTableStateRow(tbody, 7, { type: "loading", message: "Đang tải danh sách kỳ thi..." });
    return;
  }
  if (st.error && examRecords.length === 0) {
    syncBulkSelectionUI("ky_thi", []);
    renderTableStateRow(tbody, 7, {
      type: "error",
      message: st.error,
      onRetry: () => loadCrudEntity("ky_thi", { force: true }),
    });
    return;
  }
  if (filtered.length === 0) {
    syncBulkSelectionUI("ky_thi", []);
    renderTableStateRow(tbody, 7, {
      type: "empty",
      message: q
        ? "Không tìm thấy kỳ thi phù hợp với từ khóa tìm kiếm."
        : "Chưa có kỳ thi nào. Nhấn '+ Thêm kỳ thi' để tạo kỳ thi đầu tiên.",
    });
    return;
  }

  const rowKeyFn = BULK_DELETE_CONFIG.ky_thi.getKey;
  syncBulkSelectionUI("ky_thi", filtered.map(rowKeyFn));

  filtered.forEach((kt) => {
    const tr = document.createElement("tr");
    tr.className = "hover:bg-slate-50";

    const tdSelect = createSelectCheckboxCell(
      "ky_thi",
      rowKeyFn(kt),
      `Chọn kỳ thi ${kt.ma_ky_thi || ""}`,
      tr
    );

    const tdCode = document.createElement("td");
    tdCode.className = "py-2.5 px-3 text-center font-semibold text-slate-900 font-mono tabular-nums";
    tdCode.textContent = kt.ma_ky_thi || "";

    const tdName = document.createElement("td");
    tdName.className = "py-2.5 px-3";
    tdName.textContent = kt.ten_ky_thi || "";

    const tdRange = document.createElement("td");
    tdRange.className = "py-2.5 px-3 text-center text-slate-600 tabular-nums";
    tdRange.textContent = `${formatDateVi(kt.ngay_bat_dau)} - ${formatDateVi(kt.ngay_ket_thuc)}`;

    const tdShifts = document.createElement("td");
    tdShifts.className = "py-2.5 px-3 text-center font-mono font-semibold text-blue-700 tabular-nums";
    tdShifts.textContent = `${kt.so_ca_moi_ngay} ca/ngày`;

    const tdStatus = document.createElement("td");
    tdStatus.className = "py-2.5 px-3 text-center";
    const badge = document.createElement("span");
    const statusInfo = EXAM_STATUS_META[kt.trang_thai] || EXAM_STATUS_META.khoi_tao;
    badge.className = `px-2 py-0.5 rounded-full font-semibold ${statusInfo.cls}`;
    badge.textContent = statusInfo.label;
    tdStatus.appendChild(badge);

    const tdAct = createTableActionCell(
      () => startEditExam(kt.ma_ky_thi),
      () => deleteExam(kt.ma_ky_thi)
    );
    const btnGroup = tdAct.firstElementChild || tdAct;
    if (kt.trang_thai !== "cong_bo") {
      const pubBtn = document.createElement("button");
      pubBtn.type = "button";
      pubBtn.setAttribute("data-publish-exam", String(kt.ma_ky_thi || ""));
      pubBtn.className =
        "px-2.5 py-1 rounded-md border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 font-semibold text-xs transition cursor-pointer";
      pubBtn.textContent = "Công bố";
      pubBtn.onclick = () => publishExamFromCrud(kt);
      btnGroup.append(pubBtn);
    } else {
      const unpubBtn = document.createElement("button");
      unpubBtn.type = "button";
      unpubBtn.setAttribute("data-unpublish-exam", String(kt.ma_ky_thi || ""));
      unpubBtn.className =
        "px-2.5 py-1 rounded-md border border-amber-200 bg-amber-50 hover:bg-amber-100 text-amber-800 font-semibold text-xs transition cursor-pointer";
      unpubBtn.textContent = "Hủy công bố";
      unpubBtn.onclick = () => unpublishExamFromCrud(kt);
      btnGroup.append(unpubBtn);
    }
    tr.append(tdSelect, tdCode, tdName, tdRange, tdShifts, tdStatus, tdAct);
    tbody.appendChild(tr);
  });
}

function unpublishExamFromCrud(kt) {
  if (!kt) return;
  openDeleteAlert(
    "Xác nhận hủy công bố kỳ thi",
    `Hủy công bố kỳ thi "${kt.ma_ky_thi} - ${kt.ten_ky_thi}" về trạng thái "Đã xếp lịch"? Sinh viên sẽ tạm thời không thấy lịch thi này cho tới khi công bố lại.`,
    async () => {
      if (isCrudApiEnabled() && kt.id != null) {
        const updated = await apiFetch(`/ky-thi/${kt.id}/trang-thai`, {
          method: "PATCH",
          body: { trang_thai: "da_xep_lich" },
        });
        const idx = examRecords.findIndex((e) => e.id === kt.id || e.ma_ky_thi === kt.ma_ky_thi);
        if (idx >= 0) examRecords[idx] = updated || { ...examRecords[idx], trang_thai: "da_xep_lich" };
      } else {
        kt.trang_thai = "da_xep_lich";
      }
      renderExamTable();
      if (typeof renderSidebarRecentExams === "function") {
        renderSidebarRecentExams(examRecords);
      }
      showCrudFeedback(`Đã hủy công bố kỳ thi ${kt.ma_ky_thi} về trạng thái Đã xếp lịch.`, "success");
    }
  );
}

function resetExamForm() {
  editingExamCode = null;
  editingExamId = null;
  const form = document.getElementById("exam-crud-form");
  const codeInput = document.getElementById("exam-form-ma");
  const errEl = document.getElementById("exam-form-error");
  if (form) form.reset();
  setInputLockedState(codeInput, false);
  if (errEl) errEl.textContent = "";
}

function openExamModal() {
  resetExamForm();
  const titleEl = document.getElementById("exam-modal-title");
  const submitEl = document.getElementById("exam-modal-submit");
  if (titleEl) titleEl.textContent = "Thêm kỳ thi mới";
  if (submitEl) submitEl.textContent = "+ Thêm kỳ thi";
  openCrudModal("exam-crud-modal", "exam-form-ma");
}

function closeExamModal() {
  resetExamForm();
  closeCrudModal("exam-crud-modal");
}

async function saveExamForm(event) {
  event.preventDefault();
  const codeInput = document.getElementById("exam-form-ma");
  const nameInput = document.getElementById("exam-form-ten");
  const startInput = document.getElementById("exam-form-start");
  const endInput = document.getElementById("exam-form-end");
  const shiftsInput = document.getElementById("exam-form-shifts");
  const statusInput = document.getElementById("exam-form-status");
  const errEl = document.getElementById("exam-form-error");
  const submitBtn = document.getElementById("exam-modal-submit");
  if (errEl) errEl.textContent = "";

  const ma_ky_thi = codeInput.value.trim().toUpperCase();
  const ten_ky_thi = nameInput.value.trim();
  const ngay_bat_dau = startInput.value;
  const ngay_ket_thuc = endInput.value;
  const so_ca_moi_ngay = Number.parseInt(shiftsInput.value, 10);
  const trang_thai = statusInput.value;

  if (!ma_ky_thi || !ten_ky_thi || !ngay_bat_dau || !ngay_ket_thuc) {
    if (errEl) errEl.textContent = "Vui lòng điền đầy đủ thông tin kỳ thi.";
    return;
  }
  if (ngay_ket_thuc < ngay_bat_dau) {
    if (errEl) errEl.textContent = "Ngày kết thúc phải lớn hơn hoặc bằng ngày bắt đầu.";
    return;
  }
  if (!Number.isInteger(so_ca_moi_ngay) || so_ca_moi_ngay <= 0 || so_ca_moi_ngay > 20) {
    if (errEl) errEl.textContent = "Số ca mỗi ngày phải là số nguyên từ 1 đến 20.";
    return;
  }

  const isEditing = Boolean(editingExamCode);
  if (isCrudApiEnabled()) {
    setButtonBusyState(submitBtn, true, "Đang lưu...");
    try {
      let saved = null;
      if (isEditing && editingExamId != null) {
        saved = await apiFetch(`/ky-thi/${editingExamId}`, {
          method: "PUT",
          body: {
            ten_ky_thi,
            ngay_bat_dau,
            ngay_ket_thuc,
            so_ca_moi_ngay,
            trang_thai,
          },
        });
        const idx = examRecords.findIndex((e) => e.id === editingExamId || e.ma_ky_thi === editingExamCode);
        if (idx >= 0) examRecords[idx] = saved;
        else examRecords.unshift(saved);
        showCrudFeedback(`Đã cập nhật kỳ thi ${saved.ma_ky_thi}.`);
      } else {
        saved = await apiFetch("/ky-thi", {
          method: "POST",
          body: {
            ma_ky_thi,
            ten_ky_thi,
            ngay_bat_dau,
            ngay_ket_thuc,
            so_ca_moi_ngay,
            trang_thai,
          },
        });
        examRecords.unshift(saved);
        showCrudFeedback(`Đã thêm mới kỳ thi ${saved.ma_ky_thi}.`);
      }
      if (typeof renderSidebarRecentExams === "function") {
        renderSidebarRecentExams(examRecords);
      }
      closeExamModal();
      renderExamTable();
      renderRegistrationTable();
    } catch (err) {
      if (errEl) errEl.textContent = extractCrudErrorMessage(err, "Không thể lưu thông tin kỳ thi.");
    } finally {
      setButtonBusyState(submitBtn, false);
    }
    return;
  }

  const existingIdx = examRecords.findIndex((e) => e.ma_ky_thi === (editingExamCode || ma_ky_thi));
  const record = {
    id: existingIdx >= 0 ? examRecords[existingIdx].id : Date.now(),
    ma_ky_thi,
    ten_ky_thi,
    ngay_bat_dau,
    ngay_ket_thuc,
    so_ca_moi_ngay,
    trang_thai,
  };
  if (existingIdx >= 0) {
    examRecords[existingIdx] = record;
  } else {
    examRecords.unshift(record);
  }

  closeExamModal();
  renderExamTable();
  renderRegistrationTable();
}

function startEditExam(maKyThi) {
  const kt = examRecords.find((e) => e.ma_ky_thi === maKyThi);
  if (!kt) return;
  editingExamCode = kt.ma_ky_thi;
  editingExamId = kt.id != null ? kt.id : null;
  const codeInput = document.getElementById("exam-form-ma");
  codeInput.value = kt.ma_ky_thi;
  setInputLockedState(codeInput, true);
  document.getElementById("exam-form-ten").value = kt.ten_ky_thi || "";
  document.getElementById("exam-form-start").value = kt.ngay_bat_dau || "";
  document.getElementById("exam-form-end").value = kt.ngay_ket_thuc || "";
  document.getElementById("exam-form-shifts").value = String(kt.so_ca_moi_ngay);
  document.getElementById("exam-form-status").value = kt.trang_thai || "khoi_tao";
  const errEl = document.getElementById("exam-form-error");
  if (errEl) errEl.textContent = "";
  const titleEl = document.getElementById("exam-modal-title");
  const submitEl = document.getElementById("exam-modal-submit");
  if (titleEl) titleEl.textContent = "Chỉnh sửa kỳ thi";
  if (submitEl) submitEl.textContent = "Lưu thay đổi";
  openCrudModal("exam-crud-modal", "exam-form-ten");
}

async function publishExamFromCrud(exam) {
  if (!exam || !exam.id) return null;
  try {
    const updated = await apiFetch(`/ky-thi/${exam.id}`, {
      method: "PUT",
      body: { trang_thai: "cong_bo" },
    });
    exam.trang_thai = (updated && updated.trang_thai) || "cong_bo";
    renderExamTable();
    return updated;
  } catch (err) {
    const msg = err && err.message ? err.message : "Không thể công bố kỳ thi.";
    if (typeof showToast === "function") showToast(msg, "error");
    return null;
  }
}

function deleteExam(maKyThi) {
  const kt = examRecords.find((e) => e.ma_ky_thi === maKyThi);
  const label = kt ? `${kt.ma_ky_thi} - ${kt.ten_ky_thi}` : maKyThi;
  openDeleteAlert(
    "Xác nhận xóa kỳ thi",
    `Bạn có chắc chắn muốn xóa kỳ thi "${label}"? Hành động này không thể hoàn tác.`,
    async () => {
      if (isCrudApiEnabled() && kt && kt.id != null) {
        await apiFetch(`/ky-thi/${kt.id}`, { method: "DELETE" });
        showCrudFeedback(`Đã xóa kỳ thi ${kt.ma_ky_thi}.`);
      }
      examRecords = examRecords.filter((e) => e.ma_ky_thi !== maKyThi);
      if (kt && kt.id != null) {
        registrationRecords = registrationRecords.filter((r) => r.ky_thi_id !== kt.id && r.ma_ky_thi !== maKyThi);
      }
      if (editingExamCode === maKyThi) closeExamModal();
      if (typeof renderSidebarRecentExams === "function") {
        renderSidebarRecentExams(examRecords);
      }
      renderExamTable();
      renderRegistrationTable();
    }
  );
}

let courseRecords = [];
let editingCourseCode = null;
let editingCourseId = null;

function renderCourseTable() {
  const tbody = document.getElementById("course-table-body");
  const countEl = document.getElementById("course-count-label");
  const searchEl = document.getElementById("course-search-input");
  if (!tbody) return;

  const st = crudEntityState.mon_hoc;
  const q = (searchEl ? searchEl.value : "").trim().toLowerCase();
  const filtered = q
    ? courseRecords.filter(
        (mh) =>
          (mh.ma_mon || "").toLowerCase().includes(q) ||
          (mh.ten_mon || "").toLowerCase().includes(q)
      )
    : courseRecords;

  if (countEl) {
    countEl.textContent = st.loading
      ? "Danh sách học phần (đang tải...)"
      : `Danh sách học phần (${filtered.length} học phần)`;
  }

  tbody.replaceChildren();
  if (st.loading && courseRecords.length === 0) {
    syncBulkSelectionUI("mon_hoc", []);
    renderTableStateRow(tbody, 6, { type: "loading", message: "Đang tải danh sách môn học..." });
    return;
  }
  if (st.error && courseRecords.length === 0) {
    syncBulkSelectionUI("mon_hoc", []);
    renderTableStateRow(tbody, 6, {
      type: "error",
      message: st.error,
      onRetry: () => loadCrudEntity("mon_hoc", { force: true }),
    });
    return;
  }
  if (filtered.length === 0) {
    syncBulkSelectionUI("mon_hoc", []);
    renderTableStateRow(tbody, 6, {
      type: "empty",
      message: q
        ? "Không tìm thấy môn học phù hợp với từ khóa tìm kiếm."
        : "Chưa có môn học nào. Nhấn '+ Thêm môn học' hoặc 'Nạp & xuất dữ liệu' để bắt đầu.",
    });
    return;
  }

  const rowKeyFn = BULK_DELETE_CONFIG.mon_hoc.getKey;
  syncBulkSelectionUI("mon_hoc", filtered.map(rowKeyFn));

  filtered.forEach((mh) => {
    const tr = document.createElement("tr");
    tr.className = "hover:bg-slate-50";

    const tdSelect = createSelectCheckboxCell(
      "mon_hoc",
      rowKeyFn(mh),
      `Chọn môn học ${mh.ma_mon || ""}`,
      tr
    );

    const tdCode = document.createElement("td");
    tdCode.className = "py-2.5 px-3 text-center font-semibold text-slate-900 font-mono tabular-nums";
    tdCode.textContent = mh.ma_mon || "";

    const tdName = document.createElement("td");
    tdName.className = "py-2.5 px-3";
    tdName.textContent = mh.ten_mon || "";

    const tdDuration = document.createElement("td");
    tdDuration.className = "py-2.5 px-3 text-center text-slate-600 tabular-nums";
    tdDuration.textContent = `${mh.thoi_luong_phut} phút`;

    const tdCredits = document.createElement("td");
    tdCredits.className = "py-2.5 px-3 text-center font-mono font-semibold text-blue-700 tabular-nums";
    tdCredits.textContent = mh.so_tin_chi != null ? `${mh.so_tin_chi} TC` : "-";

    const tdAct = createTableActionCell(
      () => startEditCourse(mh.ma_mon),
      () => deleteCourse(mh.ma_mon)
    );
    tr.append(tdSelect, tdCode, tdName, tdDuration, tdCredits, tdAct);
    tbody.appendChild(tr);
  });
}

function resetCourseForm() {
  editingCourseCode = null;
  editingCourseId = null;
  const form = document.getElementById("course-crud-form");
  const codeInput = document.getElementById("course-form-ma");
  const errEl = document.getElementById("course-form-error");
  if (form) form.reset();
  setInputLockedState(codeInput, false);
  if (errEl) errEl.textContent = "";
}

function openCourseModal() {
  resetCourseForm();
  const titleEl = document.getElementById("course-modal-title");
  const submitEl = document.getElementById("course-modal-submit");
  if (titleEl) titleEl.textContent = "Thêm môn học mới";
  if (submitEl) submitEl.textContent = "+ Thêm môn học";
  openCrudModal("course-crud-modal", "course-form-ma");
}

function closeCourseModal() {
  resetCourseForm();
  closeCrudModal("course-crud-modal");
}

async function saveCourseForm(event) {
  event.preventDefault();
  const codeInput = document.getElementById("course-form-ma");
  const nameInput = document.getElementById("course-form-ten");
  const durationInput = document.getElementById("course-form-duration");
  const creditsInput = document.getElementById("course-form-credits");
  const errEl = document.getElementById("course-form-error");
  const submitBtn = document.getElementById("course-modal-submit");
  if (errEl) errEl.textContent = "";

  const ma_mon = codeInput.value.trim().toUpperCase();
  const ten_mon = nameInput.value.trim();
  const thoi_luong_phut = Number.parseInt(durationInput.value, 10);
  const so_tin_chi = Number.parseInt(creditsInput.value, 10);

  if (!ma_mon || !ten_mon) {
    if (errEl) errEl.textContent = "Vui lòng nhập đầy đủ mã môn và tên học phần.";
    return;
  }
  if (!Number.isInteger(thoi_luong_phut) || thoi_luong_phut <= 0 || thoi_luong_phut > 600) {
    if (errEl) errEl.textContent = "Thời lượng thi phải là số nguyên từ 1 đến 600 phút.";
    return;
  }
  if (!Number.isInteger(so_tin_chi) || so_tin_chi <= 0 || so_tin_chi > 20) {
    if (errEl) errEl.textContent = "Số tín chỉ phải là số nguyên từ 1 đến 20.";
    return;
  }

  const isEditing = Boolean(editingCourseCode);
  if (isCrudApiEnabled()) {
    setButtonBusyState(submitBtn, true, "Đang lưu...");
    try {
      let saved = null;
      if (isEditing && editingCourseId != null) {
        saved = await apiFetch(`/mon-hoc/${editingCourseId}`, {
          method: "PUT",
          body: {
            ten_mon,
            thoi_luong_phut,
            so_tin_chi,
          },
        });
        const idx = courseRecords.findIndex((c) => c.id === editingCourseId || c.ma_mon === editingCourseCode);
        if (idx >= 0) courseRecords[idx] = saved;
        else courseRecords.unshift(saved);
        showCrudFeedback(`Đã cập nhật môn học ${saved.ma_mon}.`);
      } else {
        saved = await apiFetch("/mon-hoc", {
          method: "POST",
          body: {
            ma_mon,
            ten_mon,
            thoi_luong_phut,
            so_tin_chi,
          },
        });
        courseRecords.unshift(saved);
        showCrudFeedback(`Đã thêm mới môn học ${saved.ma_mon}.`);
      }
      closeCourseModal();
      renderCourseTable();
      renderRegistrationTable();
    } catch (err) {
      if (errEl) errEl.textContent = extractCrudErrorMessage(err, "Không thể lưu thông tin môn học.");
    } finally {
      setButtonBusyState(submitBtn, false);
    }
    return;
  }

  const existingIdx = courseRecords.findIndex((c) => c.ma_mon === (editingCourseCode || ma_mon));
  const record = {
    id: existingIdx >= 0 ? courseRecords[existingIdx].id : Date.now(),
    ma_mon,
    ten_mon,
    thoi_luong_phut,
    so_tin_chi,
  };
  if (existingIdx >= 0) {
    courseRecords[existingIdx] = record;
  } else {
    courseRecords.unshift(record);
  }

  closeCourseModal();
  renderCourseTable();
  renderRegistrationTable();
}

function startEditCourse(maMon) {
  const mh = courseRecords.find((c) => c.ma_mon === maMon);
  if (!mh) return;
  editingCourseCode = mh.ma_mon;
  editingCourseId = mh.id != null ? mh.id : null;
  const codeInput = document.getElementById("course-form-ma");
  codeInput.value = mh.ma_mon;
  setInputLockedState(codeInput, true);
  document.getElementById("course-form-ten").value = mh.ten_mon || "";
  document.getElementById("course-form-duration").value = String(mh.thoi_luong_phut);
  document.getElementById("course-form-credits").value = String(mh.so_tin_chi != null ? mh.so_tin_chi : 3);
  const errEl = document.getElementById("course-form-error");
  if (errEl) errEl.textContent = "";
  const titleEl = document.getElementById("course-modal-title");
  const submitEl = document.getElementById("course-modal-submit");
  if (titleEl) titleEl.textContent = "Chỉnh sửa môn học";
  if (submitEl) submitEl.textContent = "Lưu thay đổi";
  openCrudModal("course-crud-modal", "course-form-ten");
}

function deleteCourse(maMon) {
  const mh = courseRecords.find((c) => c.ma_mon === maMon);
  const label = mh ? `${mh.ma_mon} - ${mh.ten_mon}` : maMon;
  openDeleteAlert(
    "Xác nhận xóa môn học",
    `Bạn có chắc chắn muốn xóa môn học "${label}"? Hành động này không thể hoàn tác.`,
    async () => {
      if (isCrudApiEnabled() && mh && mh.id != null) {
        await apiFetch(`/mon-hoc/${mh.id}`, { method: "DELETE" });
        showCrudFeedback(`Đã xóa môn học ${mh.ma_mon}.`);
      }
      courseRecords = courseRecords.filter((c) => c.ma_mon !== maMon);
      registrationRecords = registrationRecords.filter(
        (r) => !(mh && mh.id != null && r.mon_hoc_id === mh.id) && r.ma_mon !== maMon
      );
      if (editingCourseCode === maMon) closeCourseModal();
      renderCourseTable();
      renderRegistrationTable();
    }
  );
}

let roomRecords = [];
let editingRoomCode = null;
let editingRoomId = null;

function renderRoomTable() {
  const tbody = document.getElementById("room-table-body");
  const countEl = document.getElementById("room-count-label");
  const searchEl = document.getElementById("room-search-input");
  if (!tbody) return;

  const st = crudEntityState.phong_thi;
  const q = (searchEl ? searchEl.value : "").trim().toLowerCase();
  const filtered = q
    ? roomRecords.filter(
        (p) =>
          (p.ma_phong || "").toLowerCase().includes(q) ||
          (p.ten_phong || "").toLowerCase().includes(q) ||
          (p.toa_nha || "").toLowerCase().includes(q)
      )
    : roomRecords;

  if (countEl) {
    countEl.textContent = st.loading
      ? "Danh sách phòng thi (đang tải...)"
      : `Danh sách phòng thi (${filtered.length} phòng)`;
  }

  tbody.replaceChildren();
  if (st.loading && roomRecords.length === 0) {
    syncBulkSelectionUI("phong_thi", []);
    renderTableStateRow(tbody, 7, { type: "loading", message: "Đang tải danh sách phòng thi..." });
    return;
  }
  if (st.error && roomRecords.length === 0) {
    syncBulkSelectionUI("phong_thi", []);
    renderTableStateRow(tbody, 7, {
      type: "error",
      message: st.error,
      onRetry: () => loadCrudEntity("phong_thi", { force: true }),
    });
    return;
  }
  if (filtered.length === 0) {
    syncBulkSelectionUI("phong_thi", []);
    renderTableStateRow(tbody, 7, {
      type: "empty",
      message: q
        ? "Không tìm thấy phòng thi phù hợp với từ khóa tìm kiếm."
        : "Chưa có phòng thi nào. Nhấn '+ Thêm phòng thi' hoặc 'Nạp & xuất dữ liệu' để bắt đầu.",
    });
    return;
  }

  const rowKeyFn = BULK_DELETE_CONFIG.phong_thi.getKey;
  syncBulkSelectionUI("phong_thi", filtered.map(rowKeyFn));

  filtered.forEach((p) => {
    const tr = document.createElement("tr");
    tr.className = "hover:bg-slate-50";

    const tdSelect = createSelectCheckboxCell(
      "phong_thi",
      rowKeyFn(p),
      `Chọn phòng thi ${p.ma_phong || ""}`,
      tr
    );

    const tdCode = document.createElement("td");
    tdCode.className = "py-2.5 px-3 text-center font-semibold text-slate-900 font-mono tabular-nums";
    tdCode.textContent = p.ma_phong || "";

    const tdName = document.createElement("td");
    tdName.className = "py-2.5 px-3";
    tdName.textContent = p.ten_phong || "";

    const tdCap = document.createElement("td");
    tdCap.className = "py-2.5 px-3 text-center font-mono font-semibold text-blue-700 tabular-nums";
    tdCap.textContent = `${p.suc_chua} chỗ`;

    const tdBuilding = document.createElement("td");
    tdBuilding.className = "py-2.5 px-3 text-center text-slate-600";
    tdBuilding.textContent = p.toa_nha || "-";

    const tdStatus = document.createElement("td");
    tdStatus.className = "py-2.5 px-3 text-center";
    const badge = document.createElement("span");
    badge.className = p.dang_su_dung
      ? "px-2 py-0.5 rounded-full font-semibold bg-emerald-100 text-emerald-700"
      : "px-2 py-0.5 rounded-full font-semibold bg-amber-100 text-amber-800";
    badge.textContent = p.dang_su_dung ? "Đang sử dụng" : "Tạm bảo trì";
    tdStatus.appendChild(badge);

    const tdAct = createTableActionCell(
      () => startEditRoom(p.ma_phong),
      () => deleteRoom(p.ma_phong)
    );
    tr.append(tdSelect, tdCode, tdName, tdCap, tdBuilding, tdStatus, tdAct);
    tbody.appendChild(tr);
  });
}

function resetRoomForm() {
  editingRoomCode = null;
  editingRoomId = null;
  const form = document.getElementById("room-crud-form");
  const codeInput = document.getElementById("room-form-ma");
  const errEl = document.getElementById("room-form-error");
  if (form) form.reset();
  setInputLockedState(codeInput, false);
  if (errEl) errEl.textContent = "";
}

function openRoomModal() {
  resetRoomForm();
  const titleEl = document.getElementById("room-modal-title");
  const submitEl = document.getElementById("room-modal-submit");
  if (titleEl) titleEl.textContent = "Thêm phòng thi mới";
  if (submitEl) submitEl.textContent = "+ Thêm phòng thi";
  openCrudModal("room-crud-modal", "room-form-ma");
}

function closeRoomModal() {
  resetRoomForm();
  closeCrudModal("room-crud-modal");
}

async function saveRoomForm(event) {
  event.preventDefault();
  const codeInput = document.getElementById("room-form-ma");
  const nameInput = document.getElementById("room-form-ten");
  const capInput = document.getElementById("room-form-capacity");
  const buildingInput = document.getElementById("room-form-building");
  const activeInput = document.getElementById("room-form-active");
  const errEl = document.getElementById("room-form-error");
  const submitBtn = document.getElementById("room-modal-submit");
  if (errEl) errEl.textContent = "";

  const ma_phong = codeInput.value.trim().toUpperCase();
  const ten_phong = nameInput.value.trim();
  const suc_chua = Number.parseInt(capInput.value, 10);
  const toa_nha = buildingInput ? buildingInput.value.trim() : "";
  const dang_su_dung = activeInput ? activeInput.value !== "false" : true;

  if (!ma_phong || !ten_phong) {
    if (errEl) errEl.textContent = "Vui lòng nhập đầy đủ mã phòng và tên phòng thi.";
    return;
  }
  if (!Number.isInteger(suc_chua) || suc_chua <= 0 || suc_chua > 10000) {
    if (errEl) errEl.textContent = "Sức chứa phòng thi phải là số nguyên từ 1 đến 10000.";
    return;
  }

  const isEditing = Boolean(editingRoomCode);
  if (isCrudApiEnabled()) {
    setButtonBusyState(submitBtn, true, "Đang lưu...");
    try {
      let saved = null;
      if (isEditing && editingRoomId != null) {
        saved = await apiFetch(`/phong-thi/${editingRoomId}`, {
          method: "PUT",
          body: {
            ten_phong,
            suc_chua,
            toa_nha: toa_nha || null,
            dang_su_dung,
          },
        });
        const idx = roomRecords.findIndex((p) => p.id === editingRoomId || p.ma_phong === editingRoomCode);
        if (idx >= 0) roomRecords[idx] = saved;
        else roomRecords.unshift(saved);
        showCrudFeedback(`Đã cập nhật phòng thi ${saved.ma_phong}.`);
      } else {
        saved = await apiFetch("/phong-thi", {
          method: "POST",
          body: {
            ma_phong,
            ten_phong,
            suc_chua,
            toa_nha: toa_nha || null,
            dang_su_dung,
          },
        });
        roomRecords.unshift(saved);
        showCrudFeedback(`Đã thêm mới phòng thi ${saved.ma_phong}.`);
      }
      closeRoomModal();
      renderRoomTable();
    } catch (err) {
      if (errEl) errEl.textContent = extractCrudErrorMessage(err, "Không thể lưu thông tin phòng thi.");
    } finally {
      setButtonBusyState(submitBtn, false);
    }
    return;
  }

  const existingIdx = roomRecords.findIndex((p) => p.ma_phong === (editingRoomCode || ma_phong));
  const record = {
    id: existingIdx >= 0 ? roomRecords[existingIdx].id : Date.now(),
    ma_phong,
    ten_phong,
    suc_chua,
    toa_nha,
    dang_su_dung,
  };
  if (existingIdx >= 0) {
    roomRecords[existingIdx] = record;
  } else {
    roomRecords.unshift(record);
  }

  closeRoomModal();
  renderRoomTable();
}

function startEditRoom(maPhong) {
  const p = roomRecords.find((r) => r.ma_phong === maPhong);
  if (!p) return;
  editingRoomCode = p.ma_phong;
  editingRoomId = p.id != null ? p.id : null;
  const codeInput = document.getElementById("room-form-ma");
  codeInput.value = p.ma_phong;
  setInputLockedState(codeInput, true);
  document.getElementById("room-form-ten").value = p.ten_phong || "";
  document.getElementById("room-form-capacity").value = String(p.suc_chua);
  const buildingInput = document.getElementById("room-form-building");
  if (buildingInput) buildingInput.value = p.toa_nha || "";
  const activeInput = document.getElementById("room-form-active");
  if (activeInput) activeInput.value = p.dang_su_dung ? "true" : "false";
  const errEl = document.getElementById("room-form-error");
  if (errEl) errEl.textContent = "";
  const titleEl = document.getElementById("room-modal-title");
  const submitEl = document.getElementById("room-modal-submit");
  if (titleEl) titleEl.textContent = "Chỉnh sửa phòng thi";
  if (submitEl) submitEl.textContent = "Lưu thay đổi";
  openCrudModal("room-crud-modal", "room-form-ten");
}

function deleteRoom(maPhong) {
  const p = roomRecords.find((r) => r.ma_phong === maPhong);
  const label = p ? `${p.ma_phong} - ${p.ten_phong}` : maPhong;
  openDeleteAlert(
    "Xác nhận xóa phòng thi",
    `Bạn có chắc chắn muốn xóa phòng thi "${label}"? Hành động này không thể hoàn tác.`,
    async () => {
      if (isCrudApiEnabled() && p && p.id != null) {
        await apiFetch(`/phong-thi/${p.id}`, { method: "DELETE" });
        showCrudFeedback(`Đã xóa phòng thi ${p.ma_phong}.`);
      }
      roomRecords = roomRecords.filter((r) => r.ma_phong !== maPhong);
      if (editingRoomCode === maPhong) closeRoomModal();
      renderRoomTable();
    }
  );
}

let registrationRecords = [];
let nextRegistrationId = 1;
let editingRegistrationId = null;

function enrichRegistrationRecord(reg) {
  const exam = examRecords.find((e) => (reg.ky_thi_id != null && e.id === reg.ky_thi_id) || e.ma_ky_thi === reg.ma_ky_thi);
  const course = courseRecords.find((c) => (reg.mon_hoc_id != null && c.id === reg.mon_hoc_id) || c.ma_mon === reg.ma_mon);
  const student = studentRecords.find((s) => (reg.sinh_vien_id != null && s.id === reg.sinh_vien_id) || s.mssv === reg.mssv);
  return {
    ...reg,
    ma_ky_thi: (exam && exam.ma_ky_thi) || reg.ma_ky_thi || "",
    ten_ky_thi: (exam && exam.ten_ky_thi) || reg.ten_ky_thi || "",
    ma_mon: (course && course.ma_mon) || reg.ma_mon || "",
    ten_mon: (course && course.ten_mon) || reg.ten_mon || "Học phần chưa cập nhật",
    mssv: (student && student.mssv) || reg.mssv || "",
    ho_ten: (student && student.ho_ten) || reg.ho_ten || "Sinh viên chưa cập nhật",
    lop_sinh_hoat: (student ? student.lop_sinh_hoat : reg.lop_sinh_hoat) || "-",
  };
}

function populateRegistrationFilterOptions() {
  const filterEl = document.getElementById("registration-course-filter");
  if (!filterEl) return;

  const currentVal = filterEl.value || "ALL";
  filterEl.replaceChildren();

  const optAll = document.createElement("option");
  optAll.value = "ALL";
  optAll.textContent = "Tất cả môn học";
  filterEl.appendChild(optAll);

  courseRecords.forEach((course) => {
    const opt = document.createElement("option");
    opt.value = course.ma_mon;
    opt.textContent = `${course.ma_mon} - ${course.ten_mon}`;
    filterEl.appendChild(opt);
  });

  const exists = currentVal === "ALL" || courseRecords.some((c) => c.ma_mon === currentVal);
  filterEl.value = exists ? currentVal : "ALL";
}

function renderRegistrationTable() {
  const tbody = document.getElementById("registration-table-body");
  const countEl = document.getElementById("registration-count-label");
  const searchEl = document.getElementById("registration-search-input");
  const filterEl = document.getElementById("registration-course-filter");
  if (!tbody) return;

  const st = crudEntityState.dang_ky_thi;
  populateRegistrationFilterOptions();
  const selectedCourse = filterEl ? filterEl.value : "ALL";

  const q = (searchEl ? searchEl.value : "").trim().toLowerCase();
  const enriched = registrationRecords.map(enrichRegistrationRecord);

  const filtered = enriched.filter((item) => {
    if (selectedCourse && selectedCourse !== "ALL" && item.ma_mon !== selectedCourse) {
      return false;
    }
    if (!q) return true;
    return (
      (item.ma_ky_thi || "").toLowerCase().includes(q) ||
      (item.ma_mon || "").toLowerCase().includes(q) ||
      (item.ten_mon || "").toLowerCase().includes(q) ||
      (item.mssv || "").toLowerCase().includes(q) ||
      (item.ho_ten || "").toLowerCase().includes(q) ||
      (item.lop_sinh_hoat || "").toLowerCase().includes(q)
    );
  });

  if (countEl) {
    if (st.loading) {
      countEl.textContent = "Danh sách đăng ký dự thi (đang tải...)";
    } else if (selectedCourse && selectedCourse !== "ALL") {
      countEl.textContent = `Danh sách sinh viên đăng ký môn (${filtered.length} sinh viên)`;
    } else {
      countEl.textContent = `Danh sách đăng ký dự thi (${filtered.length} lượt đăng ký)`;
    }
  }

  tbody.replaceChildren();
  if (st.loading && registrationRecords.length === 0) {
    syncBulkSelectionUI("dang_ky_thi", []);
    renderTableStateRow(tbody, 8, { type: "loading", message: "Đang tải danh sách đăng ký dự thi..." });
    return;
  }
  if (st.error && registrationRecords.length === 0) {
    syncBulkSelectionUI("dang_ky_thi", []);
    renderTableStateRow(tbody, 8, {
      type: "error",
      message: st.error,
      onRetry: () => loadCrudEntity("dang_ky_thi", { force: true }),
    });
    return;
  }
  if (filtered.length === 0) {
    syncBulkSelectionUI("dang_ky_thi", []);
    const emptyTr = document.createElement("tr");
    const emptyTd = document.createElement("td");
    emptyTd.colSpan = 8;
    emptyTd.className = "py-6 px-3 text-center text-xs text-slate-500";
    emptyTd.textContent = "Không có lượt đăng ký dự thi nào phù hợp.";
    emptyTr.appendChild(emptyTd);
    tbody.appendChild(emptyTr);
    return;
  }

  const rowKeyFn = BULK_DELETE_CONFIG.dang_ky_thi.getKey;
  syncBulkSelectionUI("dang_ky_thi", filtered.map(rowKeyFn));

  filtered.forEach((item) => {
    const tr = document.createElement("tr");
    tr.className = "hover:bg-slate-50";

    const tdSelect = createSelectCheckboxCell(
      "dang_ky_thi",
      rowKeyFn(item),
      `Chọn lượt đăng ký ${item.ma_mon || ""} - ${item.mssv || ""}`,
      tr
    );

    const tdExam = document.createElement("td");
    tdExam.className = "py-2.5 px-3 text-center font-mono text-slate-600 font-semibold tabular-nums";
    tdExam.textContent = item.ma_ky_thi;

    const tdCourseCode = document.createElement("td");
    tdCourseCode.className = "py-2.5 px-3 text-center font-mono font-semibold text-blue-700 tabular-nums";
    tdCourseCode.textContent = item.ma_mon;

    const tdCourseName = document.createElement("td");
    tdCourseName.className = "py-2.5 px-3 font-medium text-slate-800";
    tdCourseName.textContent = item.ten_mon;

    const tdMssv = document.createElement("td");
    tdMssv.className = "py-2.5 px-3 text-center font-semibold text-slate-900 font-mono tabular-nums";
    tdMssv.textContent = item.mssv;

    const tdStudentName = document.createElement("td");
    tdStudentName.className = "py-2.5 px-3";
    tdStudentName.textContent = item.ho_ten;

    const tdClass = document.createElement("td");
    tdClass.className = "py-2.5 px-3 text-center font-mono text-blue-700 font-semibold";
    tdClass.textContent = item.lop_sinh_hoat;

    const tdAct = createTableActionCell(
      () => startEditRegistration(item.id),
      () => deleteRegistration(item.id)
    );
    tr.append(tdSelect, tdExam, tdCourseCode, tdCourseName, tdMssv, tdStudentName, tdClass, tdAct);
    tbody.appendChild(tr);
  });
}

function ensureSelectOption(selectEl, value, fallbackLabel) {
  if (!selectEl || !value) return;
  const options = Array.from(selectEl.options || selectEl.children || []);
  const exists = options.some((opt) => opt.value === value);
  if (!exists) {
    const opt = document.createElement("option");
    opt.value = value;
    opt.textContent = fallbackLabel || `${value} (Đã xóa khỏi danh mục)`;
    selectEl.appendChild(opt);
  }
}

function populateRegistrationFormSelects() {
  const examSelect = document.getElementById("reg-form-ky-thi");
  const courseSelect = document.getElementById("reg-form-ma-mon");
  const studentSelect = document.getElementById("reg-form-mssv");

  if (examSelect) {
    examSelect.replaceChildren();
    examRecords.forEach((kt) => {
      const opt = document.createElement("option");
      opt.value = kt.ma_ky_thi;
      opt.textContent = `${kt.ma_ky_thi} - ${kt.ten_ky_thi}`;
      examSelect.appendChild(opt);
    });
  }

  if (courseSelect) {
    courseSelect.replaceChildren();
    courseRecords.forEach((mh) => {
      const opt = document.createElement("option");
      opt.value = mh.ma_mon;
      opt.textContent = `${mh.ma_mon} - ${mh.ten_mon}`;
      courseSelect.appendChild(opt);
    });
  }

  if (studentSelect) {
    studentSelect.replaceChildren();
    studentRecords.forEach((sv) => {
      const opt = document.createElement("option");
      opt.value = sv.mssv;
      const clsLabel = sv.lop_sinh_hoat ? ` (${sv.lop_sinh_hoat})` : "";
      opt.textContent = `${sv.mssv} - ${sv.ho_ten}${clsLabel}`;
      studentSelect.appendChild(opt);
    });
  }
}

function resetRegistrationForm() {
  editingRegistrationId = null;
  populateRegistrationFormSelects();
  const form = document.getElementById("registration-crud-form");
  const errEl = document.getElementById("registration-form-error");
  if (form) form.reset();
  if (errEl) errEl.textContent = "";
}

function openRegistrationModal() {
  resetRegistrationForm();
  const filterEl = document.getElementById("registration-course-filter");
  const courseSelect = document.getElementById("reg-form-ma-mon");
  if (filterEl && filterEl.value && filterEl.value !== "ALL" && courseSelect) {
    courseSelect.value = filterEl.value;
  }
  const titleEl = document.getElementById("registration-modal-title");
  const submitEl = document.getElementById("registration-modal-submit");
  if (titleEl) titleEl.textContent = "Thêm đăng ký thi mới";
  if (submitEl) submitEl.textContent = "+ Thêm đăng ký thi";
  openCrudModal("registration-crud-modal", "reg-form-ma-mon");
}

function closeRegistrationModal() {
  resetRegistrationForm();
  closeCrudModal("registration-crud-modal");
}

function findRecordByCode(records, field, value) {
  const raw = String(value || "").trim();
  if (!raw || !Array.isArray(records)) return null;
  const exact = records.find((item) => item && item[field] === raw);
  if (exact) return exact;
  const upper = raw.toUpperCase();
  return records.find((item) => item && String(item[field] || "").trim().toUpperCase() === upper) || null;
}

async function saveRegistrationForm(event) {
  event.preventDefault();
  const examSelect = document.getElementById("reg-form-ky-thi");
  const courseSelect = document.getElementById("reg-form-ma-mon");
  const studentSelect = document.getElementById("reg-form-mssv");
  const errEl = document.getElementById("registration-form-error");
  const submitBtn = document.getElementById("registration-modal-submit");
  if (errEl) errEl.textContent = "";

  const rawExamCode = (examSelect ? examSelect.value : "").trim();
  const rawCourseCode = (courseSelect ? courseSelect.value : "").trim();
  const rawStudentMssv = (studentSelect ? studentSelect.value : "").trim();

  if (!rawExamCode || !rawCourseCode || !rawStudentMssv) {
    if (errEl) errEl.textContent = "Vui lòng chọn đầy đủ kỳ thi, môn học và sinh viên đăng ký.";
    return;
  }

  const examObj = findRecordByCode(examRecords, "ma_ky_thi", rawExamCode);
  const courseObj = findRecordByCode(courseRecords, "ma_mon", rawCourseCode);
  const studentObj = findRecordByCode(studentRecords, "mssv", rawStudentMssv);
  const ma_ky_thi = examObj ? examObj.ma_ky_thi : rawExamCode;
  const ma_mon = courseObj ? courseObj.ma_mon : rawCourseCode;
  const mssv = studentObj ? studentObj.mssv : rawStudentMssv;

  const duplicate = registrationRecords.find((r) => {
    const item = enrichRegistrationRecord(r);
    return (
      item.ma_ky_thi === ma_ky_thi &&
      item.ma_mon === ma_mon &&
      item.mssv === mssv &&
      r.id !== editingRegistrationId
    );
  });
  if (duplicate) {
    if (errEl) {
      errEl.textContent = `Sinh viên ${mssv} đã đăng ký môn ${ma_mon} trong kỳ thi ${ma_ky_thi}.`;
    }
    return;
  }

  if (isCrudApiEnabled()) {
    if (!examObj || examObj.id == null || !courseObj || courseObj.id == null || !studentObj || studentObj.id == null) {
      if (errEl) {
        errEl.textContent = "Không tìm thấy ID kỳ thi, môn học hoặc sinh viên hợp lệ từ máy chủ.";
      }
      return;
    }

    const prevId = editingRegistrationId;
    if (prevId !== null) {
      const existing = registrationRecords.find((r) => r.id === prevId);
      const existingEnriched = existing ? enrichRegistrationRecord(existing) : null;
      if (
        existingEnriched &&
        existingEnriched.ma_ky_thi === ma_ky_thi &&
        existingEnriched.ma_mon === ma_mon &&
        existingEnriched.mssv === mssv
      ) {
        closeRegistrationModal();
        return;
      }
    }

    setButtonBusyState(submitBtn, true, "Đang lưu...");
    try {
      const created = await apiFetch("/dang-ky-thi", {
        method: "POST",
        body: {
          ky_thi_id: examObj.id,
          sinh_vien_id: studentObj.id,
          mon_hoc_id: courseObj.id,
        },
      });
      if (prevId !== null) {
        try {
          await apiFetch(`/dang-ky-thi/${prevId}`, { method: "DELETE" });
        } catch (deleteErr) {
          if (!registrationRecords.some((r) => r.id === created.id)) {
            registrationRecords.unshift(created);
          }
          editingRegistrationId = created.id != null ? created.id : prevId;
          try {
            const refreshed = await apiFetch(`${CRUD_API_ENDPOINTS.dang_ky_thi}?limit=${CRUD_PAGE_SIZE_DEFAULT}`, { method: "GET" });
            if (Array.isArray(refreshed)) {
              registrationRecords = refreshed;
            }
          } catch (_) {}
          renderRegistrationTable();
          throw deleteErr;
        }
        const idx = registrationRecords.findIndex((r) => r.id === prevId);
        if (idx >= 0) registrationRecords[idx] = created;
        else registrationRecords.unshift(created);
        showCrudFeedback(`Đã cập nhật đăng ký thi cho sinh viên ${mssv}.`);
      } else {
        registrationRecords.unshift(created);
        showCrudFeedback(`Đã thêm đăng ký thi môn ${ma_mon} cho sinh viên ${mssv}.`);
      }
      closeRegistrationModal();
      renderRegistrationTable();
    } catch (err) {
      if (errEl) errEl.textContent = extractCrudErrorMessage(err, "Không thể lưu bản ghi đăng ký thi.");
    } finally {
      setButtonBusyState(submitBtn, false);
    }
    return;
  }

  if (editingRegistrationId !== null) {
    const idx = registrationRecords.findIndex((r) => r.id === editingRegistrationId);
    if (idx >= 0) {
      registrationRecords[idx] = { id: editingRegistrationId, ma_ky_thi, ma_mon, mssv };
    }
  } else {
    registrationRecords.unshift({
      id: nextRegistrationId++,
      ma_ky_thi,
      ma_mon,
      mssv,
    });
  }

  closeRegistrationModal();
  renderRegistrationTable();
}

function startEditRegistration(regId) {
  const reg = registrationRecords.find((r) => r.id === regId);
  if (!reg) return;
  const enriched = enrichRegistrationRecord(reg);
  populateRegistrationFormSelects();
  editingRegistrationId = regId;
  const examSelect = document.getElementById("reg-form-ky-thi");
  const courseSelect = document.getElementById("reg-form-ma-mon");
  const studentSelect = document.getElementById("reg-form-mssv");
  ensureSelectOption(examSelect, enriched.ma_ky_thi, `${enriched.ma_ky_thi} (Kỳ thi đã xóa)`);
  ensureSelectOption(courseSelect, enriched.ma_mon, `${enriched.ma_mon} (Môn học đã xóa)`);
  ensureSelectOption(studentSelect, enriched.mssv, `${enriched.mssv} (Sinh viên đã xóa)`);
  if (examSelect) examSelect.value = enriched.ma_ky_thi;
  if (courseSelect) courseSelect.value = enriched.ma_mon;
  if (studentSelect) studentSelect.value = enriched.mssv;

  const errEl = document.getElementById("registration-form-error");
  if (errEl) errEl.textContent = "";
  const titleEl = document.getElementById("registration-modal-title");
  const submitEl = document.getElementById("registration-modal-submit");
  if (titleEl) titleEl.textContent = "Chỉnh sửa đăng ký thi";
  if (submitEl) submitEl.textContent = "Lưu thay đổi";
  openCrudModal("registration-crud-modal", "reg-form-ma-mon");
}

function deleteRegistration(regId) {
  const reg = registrationRecords.find((r) => r.id === regId);
  const item = reg ? enrichRegistrationRecord(reg) : null;
  const label = item
    ? `${item.mssv} (${item.ho_ten}) - Môn ${item.ma_mon}`
    : String(regId);
  openDeleteAlert(
    "Xác nhận xóa đăng ký thi",
    `Bạn có chắc chắn muốn xóa đăng ký dự thi của sinh viên "${label}"? Hành động này không thể hoàn tác.`,
    async () => {
      if (isCrudApiEnabled() && reg && reg.id != null) {
        await apiFetch(`/dang-ky-thi/${reg.id}`, { method: "DELETE" });
        showCrudFeedback(`Đã xóa đăng ký dự thi của ${item ? item.mssv : regId}.`);
      }
      registrationRecords = registrationRecords.filter((r) => r.id !== regId);
      if (editingRegistrationId === regId) closeRegistrationModal();
      renderRegistrationTable();
    }
  );
}

const IMPORT_MAX_BYTES = 5 * 1024 * 1024;
const IMPORT_EMAIL_REGEX = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const IMPORT_DATE_REGEX = /^\d{4}-\d{2}-\d{2}$/;
const IMPORT_EXAM_STATUSES = ["khoi_tao", "da_xep_lich", "cong_bo"];
let selectedImportFile = null;
let parsedImportPreview = null;

function neutralizeFormulaCell(value) {
  const str = String(value == null ? "" : value).trim();
  if (!str) return { value: "", neutralized: false };
  if (/^[=+\-@\t\r]/.test(str)) {
    return { value: `'${str}`, neutralized: true };
  }
  return { value: str, neutralized: false };
}

function parsePositiveIntInRange(raw, min, max) {
  const trimmed = String(raw == null ? "" : raw).trim();
  if (!/^\d+$/.test(trimmed)) return null;
  const num = Number(trimmed);
  if (!Number.isInteger(num) || num < min || num > max) return null;
  return num;
}

function parseBooleanFlag(raw, defaultValue) {
  const trimmed = String(raw == null ? "" : raw).trim().toLowerCase();
  if (!trimmed) return defaultValue;
  if (["true", "1", "yes", "co", "có"].includes(trimmed)) return true;
  if (["false", "0", "no", "khong", "không"].includes(trimmed)) return false;
  return null;
}

function isValidIsoDate(str) {
  if (!IMPORT_DATE_REGEX.test(str)) return false;
  const [y, m, d] = str.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d;
}

function normalizeBusinessCode(cellRes) {
  return cellRes.neutralized ? cellRes.value : cellRes.value.toUpperCase();
}

const IMPORT_SCHEMAS = {
  sinh_vien: {
    label: "Sinh viên",
    headers: ["mssv", "ho_ten", "email", "lop_sinh_hoat"],
    required: ["mssv", "ho_ten"],
    sampleRow: ["22110099", "Nguyễn Minh Khôi", "khoi.nm@univ.edu.vn", "22CNTT1"],
    validateRow(row) {
      const errors = [];
      const mssvRes = neutralizeFormulaCell(row.mssv);
      const hoTenRes = neutralizeFormulaCell(row.ho_ten);
      const emailRaw = String(row.email == null ? "" : row.email).trim();
      const lopRes = neutralizeFormulaCell(row.lop_sinh_hoat);
      const mssvVal = normalizeBusinessCode(mssvRes);
      const lopVal = normalizeBusinessCode(lopRes);

      if (!mssvVal) errors.push("thiếu mssv");
      else if (mssvVal.length > 20) errors.push("mssv tối đa 20 ký tự");

      if (!hoTenRes.value) errors.push("thiếu ho_ten");
      else if (hoTenRes.value.length > 100) errors.push("ho_ten tối đa 100 ký tự");

      if (emailRaw && (!IMPORT_EMAIL_REGEX.test(emailRaw) || emailRaw.length > 100)) {
        errors.push("email không hợp lệ");
      }
      if (lopVal.length > 50) errors.push("lop_sinh_hoat tối đa 50 ký tự");

      if (errors.length) return { ok: false, errors };
      return {
        ok: true,
        neutralizedCount: (mssvRes.neutralized ? 1 : 0) + (hoTenRes.neutralized ? 1 : 0) + (lopRes.neutralized ? 1 : 0),
        record: {
          mssv: mssvVal,
          ho_ten: hoTenRes.value,
          email: emailRaw,
          lop_sinh_hoat: lopVal,
        },
      };
    },
  },
  mon_hoc: {
    label: "Môn học",
    headers: ["ma_mon", "ten_mon", "thoi_luong_phut", "so_tin_chi"],
    required: ["ma_mon", "ten_mon"],
    sampleRow: ["IT3010", "Lý thuyết Đồ thị nâng cao", "90", "3"],
    validateRow(row) {
      const errors = [];
      const maRes = neutralizeFormulaCell(row.ma_mon);
      const tenRes = neutralizeFormulaCell(row.ten_mon);
      const maVal = normalizeBusinessCode(maRes);
      const durRaw = String(row.thoi_luong_phut == null ? "" : row.thoi_luong_phut).trim();
      const credRaw = String(row.so_tin_chi == null ? "" : row.so_tin_chi).trim();

      if (!maVal) errors.push("thiếu ma_mon");
      else if (maVal.length > 20) errors.push("ma_mon tối đa 20 ký tự");

      if (!tenRes.value) errors.push("thiếu ten_mon");
      else if (tenRes.value.length > 255) errors.push("ten_mon tối đa 255 ký tự");

      const thoiLuong = durRaw ? parsePositiveIntInRange(durRaw, 1, 600) : 90;
      if (thoiLuong === null) errors.push("thoi_luong_phut phải là số nguyên từ 1 đến 600");

      const tinChi = credRaw ? parsePositiveIntInRange(credRaw, 1, 20) : 3;
      if (tinChi === null) errors.push("so_tin_chi phải là số nguyên từ 1 đến 20");

      if (errors.length) return { ok: false, errors };
      return {
        ok: true,
        neutralizedCount: (maRes.neutralized ? 1 : 0) + (tenRes.neutralized ? 1 : 0),
        record: {
          ma_mon: maVal,
          ten_mon: tenRes.value,
          thoi_luong_phut: thoiLuong,
          so_tin_chi: tinChi,
        },
      };
    },
  },
  phong_thi: {
    label: "Phòng thi",
    headers: ["ma_phong", "ten_phong", "suc_chua", "toa_nha", "dang_su_dung"],
    required: ["ma_phong", "ten_phong", "suc_chua"],
    sampleRow: ["TC-301", "Phòng thi Nhà TC - 301", "60", "Nhà TC", "true"],
    validateRow(row) {
      const errors = [];
      const maRes = neutralizeFormulaCell(row.ma_phong);
      const tenRes = neutralizeFormulaCell(row.ten_phong);
      const maVal = normalizeBusinessCode(maRes);
      const sucChua = parsePositiveIntInRange(row.suc_chua, 1, 10000);
      const toaNhaRes = neutralizeFormulaCell(row.toa_nha);
      const activeFlag = parseBooleanFlag(row.dang_su_dung, true);

      if (!maVal) errors.push("thiếu ma_phong");
      else if (maVal.length > 50) errors.push("ma_phong tối đa 50 ký tự");

      if (!tenRes.value) errors.push("thiếu ten_phong");
      else if (tenRes.value.length > 100) errors.push("ten_phong tối đa 100 ký tự");

      if (sucChua === null) errors.push("suc_chua phải là số nguyên từ 1 đến 10000");
      if (toaNhaRes.value.length > 50) errors.push("toa_nha tối đa 50 ký tự");
      if (activeFlag === null) errors.push("dang_su_dung phải là true/false (hoặc 1/0)");

      if (errors.length) return { ok: false, errors };
      return {
        ok: true,
        neutralizedCount: (maRes.neutralized ? 1 : 0) + (tenRes.neutralized ? 1 : 0) + (toaNhaRes.neutralized ? 1 : 0),
        record: {
          ma_phong: maVal,
          ten_phong: tenRes.value,
          suc_chua: sucChua,
          toa_nha: toaNhaRes.value,
          dang_su_dung: activeFlag,
        },
      };
    },
  },
  ky_thi: {
    label: "Kỳ thi",
    headers: ["ma_ky_thi", "ten_ky_thi", "ngay_bat_dau", "ngay_ket_thuc", "so_ca_moi_ngay", "trang_thai"],
    required: ["ma_ky_thi", "ten_ky_thi", "ngay_bat_dau", "ngay_ket_thuc"],
    sampleRow: ["KTHK1_2027", "Thi Cuối Kỳ HK1 (2027 - 2028)", "2027-01-10", "2027-01-20", "4", "khoi_tao"],
    validateRow(row) {
      const errors = [];
      const maRes = neutralizeFormulaCell(row.ma_ky_thi);
      const tenRes = neutralizeFormulaCell(row.ten_ky_thi);
      const maVal = normalizeBusinessCode(maRes);
      const start = String(row.ngay_bat_dau == null ? "" : row.ngay_bat_dau).trim();
      const end = String(row.ngay_ket_thuc == null ? "" : row.ngay_ket_thuc).trim();
      const caRaw = String(row.so_ca_moi_ngay == null ? "" : row.so_ca_moi_ngay).trim();
      const statusRaw = String(row.trang_thai == null ? "" : row.trang_thai).trim() || "khoi_tao";

      if (!maVal) errors.push("thiếu ma_ky_thi");
      if (!tenRes.value) errors.push("thiếu ten_ky_thi");
      const validStart = isValidIsoDate(start);
      const validEnd = isValidIsoDate(end);
      if (!validStart) errors.push("ngay_bat_dau phải là ngày hợp lệ (YYYY-MM-DD)");
      if (!validEnd) errors.push("ngay_ket_thuc phải là ngày hợp lệ (YYYY-MM-DD)");
      if (validStart && validEnd && end < start) {
        errors.push("ngay_ket_thuc phải >= ngay_bat_dau");
      }
      const soCa = caRaw ? parsePositiveIntInRange(caRaw, 1, 20) : 4;
      if (soCa === null) errors.push("so_ca_moi_ngay phải là số nguyên từ 1 đến 20");
      if (!IMPORT_EXAM_STATUSES.includes(statusRaw)) {
        errors.push("trang_thai phải là khoi_tao, da_xep_lich hoặc cong_bo");
      }

      if (errors.length) return { ok: false, errors };
      return {
        ok: true,
        neutralizedCount: (maRes.neutralized ? 1 : 0) + (tenRes.neutralized ? 1 : 0),
        record: {
          ma_ky_thi: maVal,
          ten_ky_thi: tenRes.value,
          ngay_bat_dau: start,
          ngay_ket_thuc: end,
          so_ca_moi_ngay: soCa,
          trang_thai: statusRaw,
        },
      };
    },
  },
  dang_ky_thi: {
    label: "Đăng ký thi",
    headers: ["ma_ky_thi", "ma_mon", "mssv"],
    required: ["ma_ky_thi", "ma_mon", "mssv"],
    sampleRow: ["KTHK1_2026", "IT001", "22110001"],
    validateRow(row) {
      const errors = [];
      const kyThiRes = neutralizeFormulaCell(row.ma_ky_thi);
      const monRes = neutralizeFormulaCell(row.ma_mon);
      const mssvRes = neutralizeFormulaCell(row.mssv);
      const kyThiVal = normalizeBusinessCode(kyThiRes);
      const monVal = normalizeBusinessCode(monRes);
      const mssvVal = normalizeBusinessCode(mssvRes);

      if (!kyThiVal) errors.push("thiếu ma_ky_thi");
      if (!monVal) errors.push("thiếu ma_mon");
      if (!mssvVal) errors.push("thiếu mssv");

      if (errors.length) return { ok: false, errors };
      return {
        ok: true,
        neutralizedCount: (kyThiRes.neutralized ? 1 : 0) + (monRes.neutralized ? 1 : 0) + (mssvRes.neutralized ? 1 : 0),
        record: {
          ma_ky_thi: kyThiVal,
          ma_mon: monVal,
          mssv: mssvVal,
        },
      };
    },
  },
};

function parseCsvText(rawText) {
  const text = String(rawText == null ? "" : rawText).replace(/^\uFEFF/, "");
  const rows = [];
  let currentRow = [];
  let currentCell = "";
  let inQuotes = false;

  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          currentCell += '"';
          i += 1;
        } else {
          inQuotes = false;
        }
      } else {
        currentCell += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ",") {
      currentRow.push(currentCell);
      currentCell = "";
    } else if (ch === "\r" || ch === "\n") {
      if (ch === "\r" && text[i + 1] === "\n") {
        i += 1;
      }
      currentRow.push(currentCell);
      if (currentRow.some((cell) => cell.trim() !== "")) {
        rows.push(currentRow);
      }
      currentRow = [];
      currentCell = "";
    } else {
      currentCell += ch;
    }
  }

  currentRow.push(currentCell);
  if (currentRow.some((cell) => cell.trim() !== "")) {
    rows.push(currentRow);
  }

  if (!rows.length) {
    return { headers: [], rows: [] };
  }
  const headers = rows[0].map((h) => h.trim());
  return { headers, rows: rows.slice(1) };
}

function validateImportCsvText(entity, csvText) {
  const schema = IMPORT_SCHEMAS[entity];
  if (!schema) {
    return { ok: false, records: [], errors: ["Danh mục dữ liệu không hợp lệ."], neutralizedCount: 0 };
  }
  const parsed = parseCsvText(csvText);
  if (!parsed.headers.length) {
    return { ok: false, records: [], errors: ["Tệp CSV rỗng hoặc không có dòng tiêu đề."], neutralizedCount: 0 };
  }

  const missingCols = schema.required.filter((col) => !parsed.headers.includes(col));
  if (missingCols.length) {
    return {
      ok: false,
      records: [],
      errors: [`Thiếu cột bắt buộc: ${missingCols.join(", ")}.`],
      neutralizedCount: 0,
    };
  }
  if (!parsed.rows.length) {
    return { ok: false, records: [], errors: ["Tệp CSV không có dòng dữ liệu nào để nạp."], neutralizedCount: 0 };
  }

  const records = [];
  const errors = [];
  let neutralizedCount = 0;

  parsed.rows.forEach((cells, idx) => {
    const rowNum = idx + 2;
    const rowObj = Object.create(null);
    parsed.headers.forEach((col, colIdx) => {
      rowObj[col] = cells[colIdx] != null ? cells[colIdx] : "";
    });
    const res = schema.validateRow(rowObj);
    if (!res.ok) {
      errors.push(`Dòng ${rowNum}: ${res.errors.join("; ")}`);
    } else {
      neutralizedCount += res.neutralizedCount || 0;
      records.push(res.record);
    }
  });

  return {
    ok: errors.length === 0,
    records,
    errors,
    neutralizedCount,
    totalRows: parsed.rows.length,
  };
}

function renderImportPreview(result) {
  const boxEl = document.getElementById("import-preview-box");
  const summaryEl = document.getElementById("import-preview-summary");
  const listEl = document.getElementById("import-preview-list");
  if (!boxEl || !summaryEl || !listEl) return;

  listEl.replaceChildren();
  if (!result) {
    boxEl.classList.add("hidden");
    summaryEl.textContent = "";
    return;
  }

  boxEl.classList.remove("hidden");
  if (result.ok) {
    const safeNote = result.neutralizedCount
      ? `, đã vô hiệu hóa ${result.neutralizedCount} ô nghi ngờ Formula Injection`
      : "";
    summaryEl.textContent = `Kiểm tra hợp lệ: ${result.records.length}/${result.totalRows} dòng sẵn sàng nạp${safeNote}.`;
    summaryEl.className = "text-xs font-semibold text-emerald-700";

    result.records.slice(0, 5).forEach((rec, i) => {
      const li = document.createElement("li");
      li.className = "font-mono text-slate-700 truncate";
      li.textContent = `${i + 1}. ${Object.values(rec).join(" | ")}`;
      listEl.appendChild(li);
    });
    if (result.records.length > 5) {
      const liMore = document.createElement("li");
      liMore.className = "text-slate-500 italic";
      liMore.textContent = `... và ${result.records.length - 5} dòng khác.`;
      listEl.appendChild(liMore);
    }
  } else {
    summaryEl.textContent = `Phát hiện ${result.errors.length} lỗi dữ liệu (Rollback: chưa ghi bản ghi nào):`;
    summaryEl.className = "text-xs font-semibold text-red-700";
    result.errors.slice(0, 8).forEach((msg) => {
      const li = document.createElement("li");
      li.className = "text-red-600";
      li.textContent = `- ${msg}`;
      listEl.appendChild(li);
    });
  }
}

function updateImportEntityGuide() {
  const selectEl = document.getElementById("import-entity-select");
  const guideEl = document.getElementById("import-required-cols");
  const createAccWrap = document.getElementById("import-create-accounts-wrap");
  const entity = (selectEl && selectEl.value) || activeCrudEntity || "mon_hoc";
  if (createAccWrap && createAccWrap.classList) {
    createAccWrap.classList.toggle("hidden", entity !== "sinh_vien");
  }
  if (!guideEl) return;
  const schema = IMPORT_SCHEMAS[entity];
  if (!schema) {
    guideEl.textContent = "";
    return;
  }
  const colsText = schema.headers
    .map((col) => (schema.required.includes(col) ? `${col}*` : col))
    .join(", ");
  guideEl.textContent = `${colsText}  (* bắt buộc)`;
}

function handleImportEntityChange() {
  const selectEl = document.getElementById("import-entity-select");
  const targetEntity = selectEl ? selectEl.value : activeCrudEntity;
  updateImportEntityGuide();
  if (selectedImportFile) {
    selectImportFile(selectedImportFile, targetEntity);
  } else {
    renderImportPreview(null);
  }
}

async function downloadImportTemplate(format = "csv") {
  const selectEl = document.getElementById("import-entity-select");
  const statusEl = document.getElementById("import-form-status");
  const errEl = document.getElementById("import-form-error");
  if (errEl) errEl.textContent = "";
  if (statusEl) statusEl.classList.add("hidden");

  const entity = (selectEl && selectEl.value) || activeCrudEntity || "mon_hoc";
  const schema = IMPORT_SCHEMAS[entity];
  if (!schema) return;

  const fmt = String(format || "csv").trim().toLowerCase() === "xlsx" ? "xlsx" : "csv";

  if (fmt === "xlsx" && isCrudApiEnabled() && hasAdminSessionForCrud()) {
    try {
      const resp = await apiFetch(
        `/export/${encodeURIComponent(entity)}?format=xlsx&template=true`,
        {
          method: "GET",
          parseJson: false,
          headers: { Accept: "*/*" },
        }
      );
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${entity}_template.xlsx`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
      if (statusEl) {
        statusEl.textContent = `Đã tải tệp mẫu ${entity}_template.xlsx (font Times New Roman).`;
        statusEl.classList.remove("hidden");
      }
      return;
    } catch (err) {
      if (errEl) {
        const msg =
          (err && err.detail && typeof err.detail === "object" && err.detail.message) ||
          (err && err.message) ||
          "Không thể tải tệp mẫu Excel (.xlsx).";
        errEl.textContent = String(msg);
      }
      return;
    }
  }

  const csvLines = [schema.headers, schema.sampleRow]
    .map((row) => row.map(sanitizeCsvCell).join(","))
    .join("\r\n");
  const blob = new Blob(["\uFEFF" + csvLines], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${entity}_template.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);

  if (statusEl) {
    statusEl.textContent = `Đã tải tệp mẫu ${entity}_template.csv.`;
    statusEl.classList.remove("hidden");
  }
}

function applyImportedRecords(entity, records) {
  let added = 0;
  let updated = 0;

  if (entity === "sinh_vien") {
    records.forEach((rec) => {
      const idx = studentRecords.findIndex((s) => s.mssv === rec.mssv);
      if (idx >= 0) {
        studentRecords[idx] = rec;
        updated += 1;
      } else {
        studentRecords.push(rec);
        added += 1;
      }
    });
  } else if (entity === "mon_hoc") {
    records.forEach((rec) => {
      const idx = courseRecords.findIndex((c) => c.ma_mon === rec.ma_mon);
      if (idx >= 0) {
        courseRecords[idx] = rec;
        updated += 1;
      } else {
        courseRecords.push(rec);
        added += 1;
      }
    });
  } else if (entity === "phong_thi") {
    records.forEach((rec) => {
      const idx = roomRecords.findIndex((r) => r.ma_phong === rec.ma_phong);
      if (idx >= 0) {
        roomRecords[idx] = rec;
        updated += 1;
      } else {
        roomRecords.push(rec);
        added += 1;
      }
    });
  } else if (entity === "ky_thi") {
    records.forEach((rec) => {
      const idx = examRecords.findIndex((e) => e.ma_ky_thi === rec.ma_ky_thi);
      if (idx >= 0) {
        examRecords[idx] = rec;
        updated += 1;
      } else {
        examRecords.push(rec);
        added += 1;
      }
    });
  } else if (entity === "dang_ky_thi") {
    records.forEach((rec) => {
      const exists = registrationRecords.some(
        (r) => r.ma_ky_thi === rec.ma_ky_thi && r.ma_mon === rec.ma_mon && r.mssv === rec.mssv
      );
      if (exists) {
        updated += 1;
      } else {
        registrationRecords.push({ id: nextRegistrationId++, ...rec });
        added += 1;
      }
    });
  }

  switchCrudEntity(entity);
  return { added, updated };
}

function resetImportModalState() {
  selectedImportFile = null;
  parsedImportPreview = null;
  const form = document.getElementById("import-data-form");
  const fileInput = document.getElementById("import-file-input");
  const selectedEl = document.getElementById("import-selected-file");
  const errEl = document.getElementById("import-form-error");
  const statusEl = document.getElementById("import-form-status");
  if (form) form.reset();
  if (fileInput) fileInput.value = "";
  if (selectedEl) {
    selectedEl.textContent = "";
    selectedEl.classList.add("hidden");
  }
  if (errEl) errEl.textContent = "";
  if (statusEl) {
    statusEl.textContent = "";
    statusEl.classList.add("hidden");
  }
  renderImportPreview(null);
}

function openImportModal(entity) {
  resetImportModalState();
  const selectEl = document.getElementById("import-entity-select");
  const displayEl = document.getElementById("import-entity-display");
  const titleEl = document.getElementById("import-modal-title");
  const target = entity && CRUD_HEADINGS[entity] ? entity : activeCrudEntity;
  if (selectEl && CRUD_HEADINGS[target]) {
    selectEl.value = target;
  }
  const label = (IMPORT_SCHEMAS[target] && IMPORT_SCHEMAS[target].label) || "Dữ liệu";
  if (displayEl) displayEl.textContent = label;
  if (titleEl) titleEl.textContent = "Nạp & xuất dữ liệu";
  updateImportEntityGuide();
  openCrudModal("import-data-modal", "import-dropzone");
}

function closeImportModal() {
  resetImportModalState();
  closeCrudModal("import-data-modal");
}

function triggerImportFilePicker() {
  const fileInput = document.getElementById("import-file-input");
  if (fileInput) fileInput.click();
}

function selectImportFile(file, entityOverride) {
  const selectedEl = document.getElementById("import-selected-file");
  const errEl = document.getElementById("import-form-error");
  const statusEl = document.getElementById("import-form-status");
  const selectEl = document.getElementById("import-entity-select");
  const entity = entityOverride || (selectEl && selectEl.value) || activeCrudEntity || "mon_hoc";

  parsedImportPreview = null;
  if (errEl) errEl.textContent = "";
  if (statusEl) {
    statusEl.textContent = "";
    statusEl.classList.add("hidden");
  }
  renderImportPreview(null);

  if (!file) {
    selectedImportFile = null;
    if (selectedEl) {
      selectedEl.textContent = "";
      selectedEl.classList.add("hidden");
    }
    return;
  }

  const lowerName = String(file.name || "").toLowerCase();
  if (!lowerName.endsWith(".xlsx") && !lowerName.endsWith(".csv")) {
    selectedImportFile = null;
    if (selectedEl) selectedEl.classList.add("hidden");
    if (errEl) errEl.textContent = "Chỉ hỗ trợ định dạng tệp .xlsx hoặc .csv.";
    return;
  }
  if (file.size > IMPORT_MAX_BYTES) {
    selectedImportFile = null;
    if (selectedEl) selectedEl.classList.add("hidden");
    if (errEl) errEl.textContent = "Dung lượng tệp vượt quá giới hạn tối đa 5MB.";
    return;
  }

  selectedImportFile = file;
  if (selectedEl) {
    const sizeKb = Math.max(1, Math.round(file.size / 1024));
    selectedEl.textContent = `Đã chọn: ${file.name} (${sizeKb} KB)`;
    selectedEl.classList.remove("hidden");
  }

  if (lowerName.endsWith(".csv") && typeof file.text === "function") {
    const maybeText = file.text();
    if (typeof maybeText === "string") {
      parsedImportPreview = validateImportCsvText(entity, maybeText);
      renderImportPreview(parsedImportPreview);
    } else if (maybeText && typeof maybeText.then === "function") {
      maybeText
        .then((csvText) => {
          if (selectedImportFile !== file) return;
          parsedImportPreview = validateImportCsvText(entity, csvText);
          renderImportPreview(parsedImportPreview);
        })
        .catch(() => {
          if (errEl) errEl.textContent = "Không thể đọc nội dung tệp CSV.";
        });
    }
  }
}

function handleImportFileInputChange(event) {
  const file = event && event.target && event.target.files ? event.target.files[0] : null;
  selectImportFile(file);
}

async function submitImportForm(event) {
  if (event && typeof event.preventDefault === "function") {
    event.preventDefault();
  }
  const errEl = document.getElementById("import-form-error");
  const statusEl = document.getElementById("import-form-status");
  const selectEl = document.getElementById("import-entity-select");
  if (errEl) errEl.textContent = "";
  if (statusEl) statusEl.classList.add("hidden");

  if (!selectedImportFile) {
    if (errEl) errEl.textContent = "Vui lòng chọn tệp .xlsx hoặc .csv trước khi nạp dữ liệu.";
    return;
  }

  const entity = (selectEl && selectEl.value) || activeCrudEntity || "mon_hoc";
  const schema = IMPORT_SCHEMAS[entity];
  const entityLabel =
    (schema && schema.label) ||
    (selectEl && selectEl.selectedOptions && selectEl.selectedOptions[0]
      ? selectEl.selectedOptions[0].textContent
      : "Dữ liệu");

  if (isCrudApiEnabled() && hasAdminSessionForCrud() && typeof FormData === "function") {
    const submitBtn = document.querySelector("#import-data-form button[type='submit']");
    if (submitBtn) submitBtn.disabled = true;
    try {
      const formData = new FormData();
      formData.append("file", selectedImportFile);
      const querySuffix = entity === "sinh_vien" ? "?tao_tai_khoan=true" : "";
      const res = await apiFetch(`/import/${encodeURIComponent(entity)}${querySuffix}`, {
        method: "POST",
        body: formData,
      });
      const total = Number((res && (res.total_rows ?? res.imported_count)) || 0);
      const created = Number((res && (res.imported_count ?? res.created_count)) || 0);
      const createdAccs = Number((res && res.created_accounts_count) || 0);
      if (typeof loadCrudEntityFromApi === "function") {
        await loadCrudEntityFromApi(entity, { force: true });
      }
      const accSuffix =
        createdAccs > 0
          ? ` Đã tự động tạo ${createdAccs} tài khoản SV (mật khẩu = MSSV).`
          : "";
      if (statusEl) {
        statusEl.textContent = `Đã nạp thành công ${created}/${total} dòng vào ${entityLabel}.${accSuffix}`;
        statusEl.classList.remove("hidden");
      }
      if (typeof showCrudFeedback === "function") {
        showCrudFeedback(`Đã nạp ${created} dòng vào ${entityLabel}.${accSuffix}`, "success");
      }
    } catch (err) {
      const detail = err && err.detail;
      let msg =
        (detail && typeof detail === "object" && detail.message) ||
        (typeof detail === "string" && detail) ||
        (err && err.message) ||
        "Nạp dữ liệu thất bại. Đã rollback toàn bộ lô.";
      if (detail && typeof detail === "object" && Array.isArray(detail.errors) && detail.errors.length > 0) {
        const previewErrs = detail.errors
          .slice(0, 3)
          .map((e) => `Dòng ${e.row}: ${e.message}`)
          .join(" | ");
        msg = `${msg} (${previewErrs})`;
      }
      if (errEl) errEl.textContent = String(msg);
    } finally {
      if (submitBtn) submitBtn.disabled = false;
    }
    return;
  }

  const lowerName = String(selectedImportFile.name || "").toLowerCase();
  if (lowerName.endsWith(".xlsx")) {
    if (statusEl) {
      statusEl.textContent = `Đã tiếp nhận tệp "${selectedImportFile.name}" cho danh mục ${entityLabel}. Sẵn sàng đồng bộ qua API Import Transaction ACID.`;
      statusEl.classList.remove("hidden");
    }
    return;
  }

  const finalizeCsvImport = (result) => {
    parsedImportPreview = result;
    renderImportPreview(result);
    if (!result.ok) {
      if (errEl) {
        errEl.textContent = `Nạp dữ liệu thất bại (${result.errors.length} lỗi). Đã rollback toàn bộ lô.`;
      }
      return;
    }
    const { added, updated } = applyImportedRecords(entity, result.records);
    if (statusEl) {
      statusEl.textContent = `Đã nạp thành công ${result.records.length} dòng vào ${entityLabel} (thêm mới: ${added}, cập nhật: ${updated}).`;
      statusEl.classList.remove("hidden");
    }
  };

  if (parsedImportPreview) {
    finalizeCsvImport(parsedImportPreview);
    return;
  }

  if (typeof selectedImportFile.text === "function") {
    const maybeText = selectedImportFile.text();
    if (typeof maybeText === "string") {
      finalizeCsvImport(validateImportCsvText(entity, maybeText));
    } else if (maybeText && typeof maybeText.then === "function") {
      maybeText
        .then((csvText) => finalizeCsvImport(validateImportCsvText(entity, csvText)))
        .catch(() => {
          if (errEl) errEl.textContent = "Không thể đọc nội dung tệp CSV.";
        });
    }
  } else if (statusEl) {
    statusEl.textContent = `Đã tiếp nhận tệp "${selectedImportFile.name}" cho danh mục ${entityLabel}. Sẵn sàng đồng bộ qua API Import Transaction ACID.`;
    statusEl.classList.remove("hidden");
  }
}

function sanitizeCsvCell(value) {
  const str = String(value == null ? "" : value);
  const safe = /^[=+\-@\t\r]/.test(str) ? `'${str}` : str;
  return `"${safe.replace(/"/g, '""')}"`;
}

let isCrudExporting = false;

const EXPORTABLE_CRUD_ENTITIES = new Set([
  "ky_thi",
  "mon_hoc",
  "sinh_vien",
  "phong_thi",
  "dang_ky_thi",
]);

function extractCrudDownloadFilename(contentDisposition, fallbackName) {
  const disp = String(contentDisposition || "");
  const quotedMatch = disp.match(/filename="([^"]+)"/i);
  const rawName = quotedMatch
    ? quotedMatch[1]
    : (disp.match(/filename=([^;\s]+)/i) || [])[1] || "";
  const cleaned = String(rawName || "")
    .replace(/^["']|["']$/g, "")
    .replace(/[\\/]/g, "")
    .trim();
  return cleaned || fallbackName;
}

function triggerCrudBlobDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  if (document.body && typeof document.body.appendChild === "function") {
    document.body.appendChild(link);
  }
  if (typeof link.click === "function") {
    link.click();
  }
  if (typeof link.remove === "function") {
    link.remove();
  }
  if (typeof setTimeout === "function") {
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  } else if (typeof URL.revokeObjectURL === "function") {
    URL.revokeObjectURL(url);
  }
}

function setCrudExportButtonsDisabled(disabled, activeFormat = "") {
  const xlsxBtn = document.getElementById("btn-export-excel");
  const csvBtn = document.getElementById("btn-export-csv");
  [
    [xlsxBtn, "xlsx"],
    [csvBtn, "csv"],
  ].forEach(([btn, fmt]) => {
    if (!btn) return;
    btn.disabled = Boolean(disabled);
    if (disabled && activeFormat === fmt && typeof btn.setAttribute === "function") {
      btn.setAttribute("aria-busy", "true");
    } else if (!disabled && typeof btn.removeAttribute === "function") {
      btn.removeAttribute("aria-busy");
    }
  });
}

async function exportSelectedEntityData(format = "xlsx") {
  const selectEl = document.getElementById("import-entity-select");
  const statusEl = document.getElementById("import-form-status");
  const errEl = document.getElementById("import-form-error");
  if (errEl) errEl.textContent = "";

  const entity = (selectEl && selectEl.value) || activeCrudEntity || "mon_hoc";
  const normalizedFormat = String(format || "xlsx").trim().toLowerCase() === "csv" ? "csv" : "xlsx";

  if (!EXPORTABLE_CRUD_ENTITIES.has(entity)) {
    if (errEl) {
      errEl.textContent = "Danh mục dữ liệu không hợp lệ để xuất tệp.";
    }
    if (statusEl && statusEl.classList) {
      statusEl.classList.add("hidden");
    }
    return false;
  }

  if (isCrudApiEnabled() && hasAdminSessionForCrud()) {
    if (isCrudExporting) return false;
    isCrudExporting = true;
    setCrudExportButtonsDisabled(true, normalizedFormat);
    try {
      const endpoint = `/export/${encodeURIComponent(entity)}?format=${encodeURIComponent(normalizedFormat)}`;
      const resp = await apiFetch(endpoint, {
        method: "GET",
        parseJson: false,
        headers: { Accept: "*/*" },
      });
      const disposition =
        resp && resp.headers && typeof resp.headers.get === "function"
          ? resp.headers.get("Content-Disposition")
          : "";
      const filename = extractCrudDownloadFilename(
        disposition,
        `${entity}_backup.${normalizedFormat}`
      );
      const blob = await resp.blob();
      triggerCrudBlobDownload(blob, filename);

      if (statusEl) {
        const formatLabel = normalizedFormat === "xlsx" ? "Excel (.xlsx)" : "CSV (.csv)";
        statusEl.textContent = `Đã xuất tệp ${filename} định dạng ${formatLabel}.`;
        if (statusEl.classList) {
          statusEl.classList.remove("hidden");
        }
      }
      return true;
    } catch (err) {
      if (errEl) {
        errEl.textContent = extractCrudErrorMessage(
          err,
          `Không thể xuất tệp ${normalizedFormat.toUpperCase()} từ máy chủ.`
        );
      }
      if (statusEl && statusEl.classList) {
        statusEl.classList.add("hidden");
      }
      return false;
    } finally {
      isCrudExporting = false;
      setCrudExportButtonsDisabled(false);
    }
  }

  if (normalizedFormat === "xlsx") {
    if (errEl) {
      errEl.textContent = "Cần đăng nhập quản trị viên và kết nối máy chủ để xuất tệp Excel (.xlsx).";
    }
    if (statusEl && statusEl.classList) {
      statusEl.classList.add("hidden");
    }
    return false;
  }

  let headers = [];
  let rows = [];

  if (entity === "mon_hoc") {
    headers = ["ma_mon", "ten_mon", "thoi_luong_phut", "so_tin_chi"];
    rows = courseRecords.map((r) => [r.ma_mon, r.ten_mon, r.thoi_luong_phut, r.so_tin_chi]);
  } else if (entity === "sinh_vien") {
    headers = ["mssv", "ho_ten", "email", "lop_sinh_hoat"];
    rows = studentRecords.map((r) => [r.mssv, r.ho_ten, r.email, r.lop_sinh_hoat]);
  } else if (entity === "ky_thi") {
    headers = ["ma_ky_thi", "ten_ky_thi", "ngay_bat_dau", "ngay_ket_thuc", "so_ca_moi_ngay", "trang_thai"];
    rows = examRecords.map((r) => [
      r.ma_ky_thi,
      r.ten_ky_thi,
      r.ngay_bat_dau,
      r.ngay_ket_thuc,
      r.so_ca_moi_ngay,
      r.trang_thai,
    ]);
  } else if (entity === "phong_thi") {
    headers = ["ma_phong", "ten_phong", "suc_chua", "toa_nha", "dang_su_dung"];
    rows = roomRecords.map((r) => [
      r.ma_phong,
      r.ten_phong,
      r.suc_chua,
      r.toa_nha || "",
      r.dang_su_dung ? "true" : "false",
    ]);
  } else if (entity === "dang_ky_thi") {
    headers = ["ma_ky_thi", "ma_mon", "ten_mon", "mssv", "ho_ten", "lop_sinh_hoat"];
    rows = registrationRecords.map((r) => {
      const item = enrichRegistrationRecord(r);
      return [item.ma_ky_thi, item.ma_mon, item.ten_mon, item.mssv, item.ho_ten, item.lop_sinh_hoat];
    });
  }

  const csvLines = [headers, ...rows].map((row) => row.map(sanitizeCsvCell).join(",")).join("\r\n");
  const blob = new Blob(["\uFEFF" + csvLines], { type: "text/csv;charset=utf-8;" });
  triggerCrudBlobDownload(blob, `${entity}.csv`);

  if (statusEl) {
    statusEl.textContent = `Đã xuất tệp ${entity}.csv (${rows.length} bản ghi).`;
    if (statusEl.classList) {
      statusEl.classList.remove("hidden");
    }
  }
  return true;
}

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    closeAllCrudModals();
  }
});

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
