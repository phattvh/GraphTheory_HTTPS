/* SPDX-License-Identifier: Apache-2.0 */
// Mô-đun CRUD Đăng ký thi (UC05) — tách từ web/js/admin/crud.js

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

