/* SPDX-License-Identifier: Apache-2.0 */
// Mô-đun CRUD Phòng thi (UC06) — tách từ web/js/admin/crud.js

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

