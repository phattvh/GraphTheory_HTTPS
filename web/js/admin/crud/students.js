/* SPDX-License-Identifier: Apache-2.0 */
// Mô-đun CRUD Sinh viên (UC03) — tách từ web/js/admin/crud.js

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

