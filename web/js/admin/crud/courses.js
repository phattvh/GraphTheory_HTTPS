/* SPDX-License-Identifier: Apache-2.0 */
// Mô-đun CRUD Môn học (UC04) — tách từ web/js/admin/crud.js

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

