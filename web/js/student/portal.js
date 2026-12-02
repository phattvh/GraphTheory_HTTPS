/**
 * Cổng Sinh viên (web/student.html) — UC11, UC02 (Ngày 13)
 * - Chỉ hiển thị lịch thi cá nhân khi kỳ thi có trạng thái trang_thai === "cong_bo".
 * - Chặn tuyệt đối dữ liệu của kỳ thi "khoi_tao" hoặc "da_xep_lich" trên giao diện sinh viên.
 * - 100% DOM API an toàn (chỉ dùng textContent và createElement).
 */

function filterPublishedExams(exams) {
  if (!Array.isArray(exams)) return [];
  return exams.filter((exam) => exam && exam.trang_thai === "cong_bo");
}

function filterPublishedScheduleItems(items, publishedExams) {
  if (!Array.isArray(items)) return [];
  const publishedList = filterPublishedExams(publishedExams);
  if (publishedList.length === 0) return [];

  const publishedIds = new Set(
    publishedList
      .map((ex) => (ex.id !== undefined && ex.id !== null ? String(ex.id) : null))
      .filter(Boolean)
  );
  const publishedCodes = new Set(
    publishedList.map((ex) => (ex.ma_ky_thi ? String(ex.ma_ky_thi) : null)).filter(Boolean)
  );

  return items.filter((item) => {
    if (!item || typeof item !== "object") return false;
    if (item.trang_thai && item.trang_thai !== "cong_bo") return false;
    const itemExamId =
      item.ky_thi_id !== undefined && item.ky_thi_id !== null ? String(item.ky_thi_id) : null;
    const itemExamCode = item.ma_ky_thi ? String(item.ma_ky_thi) : null;
    if (itemExamId && !publishedIds.has(itemExamId)) return false;
    if (itemExamCode && !publishedCodes.has(itemExamCode)) return false;
    return true;
  });
}

function renderStudentEmptyState(messageText) {
  const headingEl = document.getElementById("student-exam-period-heading");
  const badgeEl = document.getElementById("student-registered-count-badge");
  const summaryEl = document.getElementById("student-schedule-summary");
  const exportBtn = document.getElementById("btn-export-student-schedule");
  const listEl = document.getElementById("student-exam-list");
  const calEl = document.getElementById("student-calendar-mount");

  if (headingEl) headingEl.textContent = "Lịch thi cá nhân";
  if (badgeEl) {
    badgeEl.className =
      "inline-flex items-center px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 text-xs font-semibold";
    badgeEl.textContent = "Chưa công bố lịch thi";
  }
  if (summaryEl) {
    summaryEl.textContent =
      messageText ||
      "Lịch thi cá nhân sẽ tự động hiển thị tại đây ngay khi Phòng Đào tạo công bố kỳ thi.";
  }
  if (exportBtn) exportBtn.disabled = true;

  if (listEl && typeof listEl.replaceChildren === "function") {
    const emptyLi = document.createElement("li");
    emptyLi.id = "student-exam-empty-item";
    emptyLi.className = "py-8 text-xs text-slate-600 leading-relaxed";
    emptyLi.textContent =
      "Chưa có môn thi nào được công bố cho tài khoản sinh viên này. Vui lòng quay lại kiểm tra sau khi kỳ thi chuyển sang trạng thái công bố.";
    listEl.replaceChildren(emptyLi);
  }

  if (calEl && typeof calEl.replaceChildren === "function") {
    calEl.textContent =
      "Bảng lịch tuần cá nhân sẽ hiển thị các ca thi tương ứng ngay khi có dữ liệu lịch thi được công bố.";
  }
}

function renderStudentScheduleState({ exams = [], scheduleItems = [] } = {}) {
  const publishedExams = filterPublishedExams(exams);
  if (publishedExams.length === 0) {
    renderStudentEmptyState();
    return { publishedCount: 0, renderedItems: 0 };
  }

  const activeExam = publishedExams[0];
  const visibleItems = filterPublishedScheduleItems(scheduleItems, publishedExams);

  const headingEl = document.getElementById("student-exam-period-heading");
  const badgeEl = document.getElementById("student-registered-count-badge");
  const summaryEl = document.getElementById("student-schedule-summary");
  const exportBtn = document.getElementById("btn-export-student-schedule");
  const listEl = document.getElementById("student-exam-list");
  const calEl = document.getElementById("student-calendar-mount");

  const examTitle = activeExam.ten_ky_thi || activeExam.ma_ky_thi || "Kỳ thi đã công bố";
  if (headingEl) headingEl.textContent = `Lịch thi cá nhân — ${examTitle}`;

  if (badgeEl) {
    badgeEl.className =
      "inline-flex items-center px-2 py-0.5 rounded-md bg-emerald-100 text-emerald-800 text-xs font-semibold";
    badgeEl.textContent =
      visibleItems.length > 0
        ? `Đã công bố · ${visibleItems.length} môn thi`
        : "Đã công bố · 0 môn thi";
  }

  if (summaryEl) {
    summaryEl.textContent =
      visibleItems.length > 0
        ? `Kỳ thi ${activeExam.ma_ky_thi || ""} đã công bố chính thức. Vui lòng kiểm tra kỹ ngày, giờ và phòng thi.`
        : `Kỳ thi ${activeExam.ma_ky_thi || ""} đã công bố, hiện chưa có môn thi đăng ký nào cho tài khoản của bạn.`;
  }

  if (exportBtn) {
    exportBtn.disabled = visibleItems.length === 0;
  }

  if (listEl && typeof listEl.replaceChildren === "function") {
    listEl.replaceChildren();
    if (visibleItems.length === 0) {
      const emptyLi = document.createElement("li");
      emptyLi.id = "student-exam-empty-item";
      emptyLi.className = "py-8 text-xs text-slate-600 leading-relaxed";
      emptyLi.textContent = "Bạn chưa có môn thi nào trong kỳ thi đã công bố này.";
      listEl.appendChild(emptyLi);
    } else {
      visibleItems.forEach((item) => {
        const li = document.createElement("li");
        li.className = "py-3 flex items-start justify-between gap-3";

        const left = document.createElement("div");
        left.className = "space-y-0.5 min-w-0";

        const title = document.createElement("div");
        title.className = "text-xs font-bold text-slate-900";
        title.textContent = `${item.ma_mon || ""} — ${item.ten_mon || "Môn thi"}`;

        const timeLine = document.createElement("div");
        timeLine.className = "text-[11px] text-slate-600 tabular-nums";
        const timeText =
          item.gio_bat_dau && item.gio_ket_thuc
            ? `${item.gio_bat_dau} - ${item.gio_ket_thuc}`
            : "";
        timeLine.textContent = `${item.ngay_thi || ""} ${timeText}`.trim();

        left.append(title, timeLine);

        const right = document.createElement("div");
        right.className = "text-right shrink-0 space-y-0.5";

        const shiftBadge = document.createElement("span");
        shiftBadge.className =
          "inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-blue-100 text-blue-800";
        shiftBadge.textContent = item.stt_ca ? `Ca ${item.stt_ca}` : "Ca thi";

        const roomText = document.createElement("div");
        roomText.className = "text-[11px] font-semibold text-slate-700";
        roomText.textContent = item.ma_phong ? `Phòng ${item.ma_phong}` : "Chưa phân phòng";

        right.append(shiftBadge, roomText);
        li.append(left, right);
        listEl.appendChild(li);
      });
    }
  }

  if (calEl && typeof calEl.replaceChildren === "function") {
    calEl.replaceChildren();
    if (visibleItems.length === 0) {
      calEl.textContent = "Chưa có ca thi nào để hiển thị trên lịch tuần.";
    } else {
      const grid = document.createElement("div");
      grid.className = "w-full space-y-2 text-left";
      visibleItems.forEach((item) => {
        const card = document.createElement("div");
        card.className =
          "p-3 rounded-lg border border-slate-200 bg-slate-50 flex items-center justify-between gap-3";

        const info = document.createElement("div");
        info.className = "text-xs font-semibold text-slate-900";
        info.textContent = `${item.ngay_thi || ""} · ${item.ma_mon || ""} (${item.ten_mon || ""})`;

        const room = document.createElement("span");
        room.className = "text-xs font-bold text-blue-700 shrink-0";
        room.textContent = `Ca ${item.stt_ca || "?"} · ${item.ma_phong || ""}`;

        card.append(info, room);
        grid.appendChild(card);
      });
      calEl.appendChild(grid);
    }
  }

  return { publishedCount: publishedExams.length, renderedItems: visibleItems.length };
}

async function loadStudentPortalSchedule() {
  if (typeof apiFetch !== "function" && typeof fetch !== "function") {
    renderStudentEmptyState();
    return null;
  }

  try {
    let exams = null;
    if (typeof apiFetch === "function") {
      exams = await apiFetch("/ky-thi");
    } else {
      const token = typeof getAccessToken === "function" ? getAccessToken() : null;
      const headers = token ? { Authorization: `Bearer ${token}` } : {};
      const resp = await fetch("/api/v1/ky-thi", { headers });
      if (resp.ok) exams = await resp.json();
    }

    const published = filterPublishedExams(exams);
    if (published.length === 0) {
      renderStudentEmptyState();
      return { publishedCount: 0, renderedItems: 0 };
    }

    const activeExam = published[0];
    let scheduleItems = [];
    if (activeExam && activeExam.id !== undefined && activeExam.id !== null) {
      try {
        let data = null;
        const endpoint = `/exams/${encodeURIComponent(activeExam.id)}/my-schedule`;
        if (typeof apiFetch === "function") {
          data = await apiFetch(endpoint);
        } else {
          const token = typeof getAccessToken === "function" ? getAccessToken() : null;
          const headers = token ? { Authorization: `Bearer ${token}` } : {};
          const resp = await fetch(`/api/v1${endpoint}`, { headers });
          if (resp.ok) data = await resp.json();
        }
        if (Array.isArray(data)) {
          scheduleItems = data;
        } else if (data && Array.isArray(data.items)) {
          scheduleItems = data.items;
        }
      } catch (_) {
        scheduleItems = [];
      }
    }

    return renderStudentScheduleState({ exams: published, scheduleItems });
  } catch (_) {
    renderStudentEmptyState();
    return null;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  loadStudentPortalSchedule();
});
