/* SPDX-License-Identifier: Apache-2.0 */
// Mô-đun CRUD Kỳ thi & Công bố/Hủy công bố (UC02) — tách từ web/js/admin/crud.js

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

