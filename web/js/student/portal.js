/**
 * Màn hình Cổng Sinh viên (Student Portal — UC11 UI, TV4 Ngày 11)
 * File: web/js/student/portal.js
 * Chức năng:
 * - Chỉ hiển thị FullCalendar (Tuần / Ngày / Tháng) & danh sách các môn sinh viên đăng ký dự thi.
 * - Nối API GET /api/v1/ky-thi (chỉ lọc kỳ thi trang_thai === 'cong_bo')
 *   và GET /api/v1/exams/{id}/schedule (dùng Bearer JWT, tuyệt đối không gửi mssv trên URL/body — chống IDOR).
 * - Đầy đủ trạng thái Loading / Empty / Error + Thử lại, modal chi tiết môn thi và 100% DOM API an toàn (textContent).
 */

const STUDENT_SHIFT_AXIS_ROWS = {
  "01:00": "Ca 1\n6h30 - 9h00",
  "02:00": "Ca 2\n9h10 - 11h40",
  "03:00": "Ca 3\n12h30 - 15h00",
  "04:00": "Ca 4\n15h10 - 17h40",
};

const STUDENT_WEEKDAY_LABELS_VI = [
  "Chủ nhật",
  "Thứ 2",
  "Thứ 3",
  "Thứ 4",
  "Thứ 5",
  "Thứ 6",
  "Thứ 7",
];

const STUDENT_SHIFT_SLOTS = {
  1: { startSlot: "01:00:00", endSlot: "02:00:00", realTime: "6h30 - 9h00" },
  2: { startSlot: "02:00:00", endSlot: "03:00:00", realTime: "9h10 - 11h40" },
  3: { startSlot: "03:00:00", endSlot: "04:00:00", realTime: "12h30 - 15h00" },
  4: { startSlot: "04:00:00", endSlot: "05:00:00", realTime: "15h10 - 17h40" },
};

const STUDENT_SHIFT_PALETTE = {
  1: {
    label: "Ca 1: 6h30 - 9h00",
    backgroundColor: "#eff6ff",
    borderColor: "#93c5fd",
    textColor: "#1e3a8a",
    badgeClass: "inline-block px-2 py-0.5 rounded-full text-[11px] font-semibold bg-blue-100 text-blue-900",
  },
  2: {
    label: "Ca 2: 9h10 - 11h40",
    backgroundColor: "#ecfdf5",
    borderColor: "#6ee7b7",
    textColor: "#064e3b",
    badgeClass: "inline-block px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-100 text-emerald-900",
  },
  3: {
    label: "Ca 3: 12h30 - 15h00",
    backgroundColor: "#fffbeb",
    borderColor: "#fcd34d",
    textColor: "#78350f",
    badgeClass: "inline-block px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-100 text-amber-900",
  },
  4: {
    label: "Ca 4: 15h10 - 17h40",
    backgroundColor: "#f5f3ff",
    borderColor: "#c4b5fd",
    textColor: "#4c1d95",
    badgeClass: "inline-block px-2 py-0.5 rounded-full text-[11px] font-semibold bg-violet-100 text-violet-900",
  },
};

const STUDENT_SCHEDULE_PAGE_LIMIT = 500;

let studentCalendarInstance = null;
let studentCurrentView = "timeGridWeek";
let studentPublishedExams = [];
let studentActiveExamId = null;
let studentScheduleEvents = [];
let studentPortalLoading = false;
let isStudentExporting = false;

function normalizeStudentViewName(viewName) {
  if (viewName === "dayGridMonth") return "dayGridMonth";
  if (viewName === "timeGridDay") return "timeGridDay";
  return "timeGridWeek";
}

function formatStudentClockRangeVi(startClock = "", endClock = "") {
  const fmt = (clock) => {
    const parts = String(clock || "").split(":");
    if (parts.length < 2) return "";
    const hh = Number(parts[0]);
    const mm = String(parts[1] || "00").padStart(2, "0");
    if (Number.isNaN(hh)) return "";
    return `${hh}h${mm}`;
  };
  const s = fmt(startClock);
  const e = fmt(endClock);
  return s && e ? `${s} - ${e}` : "";
}

function parseStudentIsoDateLocal(isoDateStr) {
  const parts = String(isoDateStr || "").split("-").map(Number);
  if (parts.length !== 3 || parts.some((n) => Number.isNaN(n))) return null;
  return new Date(parts[0], parts[1] - 1, parts[2]);
}

function formatStudentDateVi(isoDateStr) {
  const d = parseStudentIsoDateLocal(isoDateStr);
  if (!d) return String(isoDateStr || "");
  const weekday = STUDENT_WEEKDAY_LABELS_VI[d.getDay()] || "";
  const dd = String(d.getDate()).padStart(2, "0");
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const yyyy = String(d.getFullYear());
  return `${weekday}, ${dd}/${mm}/${yyyy}`;
}

function resolveStudentDailyShiftSlot(sttCa, startIso = "") {
  const timePart = String(startIso || "").includes("T")
    ? String(startIso).split("T")[1].slice(0, 5)
    : String(startIso || "").slice(0, 5);
  const byTime = {
    "06:30": 1,
    "07:30": 1,
    "09:10": 2,
    "09:30": 2,
    "12:30": 3,
    "13:30": 3,
    "15:10": 4,
    "15:30": 4,
  };
  if (byTime[timePart]) {
    return byTime[timePart];
  }
  const n = Math.max(1, Number(sttCa) || 1);
  return ((n - 1) % 4) + 1;
}

/**
 * Chuyển đổi các bản ghi lịch thi cá nhân từ API GET /api/v1/exams/{id}/schedule
 * sang danh sách sự kiện cá nhân (mỗi môn thi 1 thẻ sự kiện rõ ràng).
 * @param {Array<Record<string, any>>} apiItems
 */
function mapStudentScheduleItemsToEvents(apiItems = []) {
  const grouped = new Map();
  (Array.isArray(apiItems) ? apiItems : []).forEach((row) => {
    if (!row || !row.ma_mon || !row.ngay_thi) return;
    const rawSttCa = Number(row.stt_ca) || 1;
    const dailySlot = resolveStudentDailyShiftSlot(rawSttCa, row.gio_bat_dau);
    const groupKey = `${row.ngay_thi}__${rawSttCa}__${row.ma_mon}`;
    const startClock = String(row.gio_bat_dau || "06:30:00").slice(0, 8);
    const endClock = String(row.gio_ket_thuc || "09:00:00").slice(0, 8);
    const clockRange =
      formatStudentClockRangeVi(startClock, endClock) ||
      (STUDENT_SHIFT_SLOTS[dailySlot] && STUDENT_SHIFT_SLOTS[dailySlot].realTime) ||
      "";

    if (!grouped.has(groupKey)) {
      grouped.set(groupKey, {
        id: `sv-evt-${row.ngay_thi}-c${rawSttCa}-${row.ma_mon}`,
        ma_mon: String(row.ma_mon),
        ten_mon: String(row.ten_mon || row.ma_mon),
        stt_ca: dailySlot,
        raw_stt_ca: rawSttCa,
        ngay_thi: String(row.ngay_thi),
        gio_bat_dau: startClock.slice(0, 5),
        gio_ket_thuc: endClock.slice(0, 5),
        start: `${row.ngay_thi}T${startClock}`,
        end: `${row.ngay_thi}T${endClock}`,
        khung_gio_ca: clockRange,
        thoi_luong_phut: Number(row.thoi_luong_phut) || 0,
        rooms: [],
        room_details: [],
        so_luong_sv: 0,
        ghi_chu: "",
      });
    }

    const entry = grouped.get(groupKey);
    const roomCode = String(row.ma_phong || "").trim();
    const building = String(row.toa_nha || "").trim();
    const roomStudents = Number(row.so_luong_sv) || 0;
    const note = String(row.ghi_chu || "").trim();
    if (roomCode && !entry.rooms.includes(roomCode)) {
      entry.rooms.push(roomCode);
      entry.room_details.push({
        ma_phong: roomCode,
        ten_phong: String(row.ten_phong || roomCode),
        toa_nha: building,
        so_luong_sv: roomStudents,
        ghi_chu: note,
      });
      entry.so_luong_sv += roomStudents;
    }
    if (note && !entry.ghi_chu) {
      entry.ghi_chu = note;
    }
  });

  return Array.from(grouped.values()).sort((a, b) => {
    const cmpDate = a.ngay_thi.localeCompare(b.ngay_thi);
    if (cmpDate !== 0) return cmpDate;
    return a.stt_ca - b.stt_ca;
  });
}

/**
 * Chuyển danh sách sự kiện cá nhân sang Event Object của FullCalendar (4 hàng Ca 1..Ca 4).
 * @param {Array<Record<string, any>>} eventsList
 */
function buildStudentFullCalendarEvents(eventsList = studentScheduleEvents) {
  return (Array.isArray(eventsList) ? eventsList : []).map((item) => {
    const palette = STUDENT_SHIFT_PALETTE[item.stt_ca] || STUDENT_SHIFT_PALETTE[1];
    const slot = STUDENT_SHIFT_SLOTS[item.stt_ca] || STUDENT_SHIFT_SLOTS[1];
    const roomText = Array.isArray(item.rooms) ? item.rooms.join(", ") : "";

    return {
      id: item.id,
      title: `${item.ma_mon} - ${item.ten_mon}`,
      start: `${item.ngay_thi}T${slot.startSlot}`,
      end: `${item.ngay_thi}T${slot.endSlot}`,
      backgroundColor: palette.backgroundColor,
      borderColor: palette.borderColor,
      textColor: palette.textColor,
      extendedProps: {
        ma_mon: item.ma_mon,
        ten_mon: item.ten_mon,
        stt_ca: item.stt_ca,
        raw_stt_ca: item.raw_stt_ca || item.stt_ca,
        ngay_thi: item.ngay_thi,
        khung_gio_ca: item.khung_gio_ca || slot.realTime,
        thoi_luong_phut: item.thoi_luong_phut || 0,
        rooms: item.rooms || [],
        room_details: item.room_details || [],
        room_text: roomText,
        ghi_chu: item.ghi_chu || "",
      },
    };
  });
}

function formatStudentSlotLabel(dateObj) {
  if (!dateObj || typeof dateObj.getTime !== "function" || Number.isNaN(dateObj.getTime())) {
    return "";
  }
  const hh = String(dateObj.getHours()).padStart(2, "0");
  const mm = String(dateObj.getMinutes()).padStart(2, "0");
  return STUDENT_SHIFT_AXIS_ROWS[`${hh}:${mm}`] || "";
}

function renderStudentShiftSlotLabel(arg) {
  const rawLabel = formatStudentSlotLabel(arg && arg.date);
  if (!rawLabel || typeof document === "undefined" || typeof document.createElement !== "function") {
    return rawLabel;
  }
  const [shiftTitle, timeRange] = rawLabel.split("\n");
  const wrapper = document.createElement("div");
  wrapper.className = "flex flex-col items-center justify-center text-center leading-snug";

  const titleEl = document.createElement("span");
  titleEl.className = "font-bold text-slate-900";
  titleEl.textContent = shiftTitle || "";
  wrapper.appendChild(titleEl);

  if (timeRange) {
    const timeEl = document.createElement("span");
    timeEl.className = "text-[11px] font-semibold text-slate-600 tabular-nums whitespace-nowrap mt-0.5";
    timeEl.textContent = timeRange;
    wrapper.appendChild(timeEl);
  }
  return { domNodes: [wrapper] };
}

function renderStudentDayHeader(arg) {
  const dateObj = arg && arg.date;
  if (!dateObj || typeof dateObj.getTime !== "function" || Number.isNaN(dateObj.getTime())) {
    return "";
  }
  const viewType = (arg && arg.view && arg.view.type) || studentCurrentView;
  const weekday = STUDENT_WEEKDAY_LABELS_VI[dateObj.getDay()] || "";
  const dd = String(dateObj.getDate()).padStart(2, "0");
  const mm = String(dateObj.getMonth() + 1).padStart(2, "0");
  const yyyy = String(dateObj.getFullYear());
  const fullDate = `${dd}/${mm}/${yyyy}`;

  if (typeof document === "undefined" || typeof document.createElement !== "function") {
    return viewType === "dayGridMonth" ? weekday : `${weekday}\n${fullDate}`;
  }

  const wrapper = document.createElement("div");
  wrapper.className = "flex flex-col items-center justify-center text-center leading-tight";

  const dayEl = document.createElement("span");
  dayEl.className = "font-bold";
  dayEl.textContent = weekday;
  wrapper.appendChild(dayEl);

  if (viewType !== "dayGridMonth") {
    const dateEl = document.createElement("span");
    dateEl.className = "text-[11px] font-medium tabular-nums mt-0.5 opacity-90";
    dateEl.textContent = fullDate;
    wrapper.appendChild(dateEl);
  }
  return { domNodes: [wrapper] };
}

function renderStudentEventContent(arg) {
  if (typeof document === "undefined" || typeof document.createElement !== "function") {
    return null;
  }
  const props = (arg && arg.event && arg.event.extendedProps) || {};
  const roomText = Array.isArray(props.rooms) ? props.rooms.join(", ") : String(props.room_text || "");

  const wrapper = document.createElement("div");
  wrapper.className =
    "flex flex-col justify-center h-full px-1 py-0.5 leading-snug whitespace-normal break-words";

  const titleEl = document.createElement("div");
  titleEl.className = "font-bold text-xs whitespace-normal break-words";
  titleEl.textContent = props.ma_mon
    ? `${props.ma_mon} - ${props.ten_mon || ""}`
    : (arg.event && arg.event.title) || "";
  wrapper.appendChild(titleEl);

  if (props.khung_gio_ca) {
    const timeEl = document.createElement("div");
    timeEl.className = "text-[11px] opacity-90 whitespace-normal break-words mt-0.5";
    timeEl.textContent = `Ca ${props.stt_ca || 1}: ${props.khung_gio_ca}`;
    wrapper.appendChild(timeEl);
  }

  if (roomText) {
    const roomEl = document.createElement("div");
    roomEl.className = "text-[11px] opacity-90 whitespace-normal break-words mt-0.5";
    roomEl.textContent = `Phòng: ${roomText}`;
    wrapper.appendChild(roomEl);
  }

  return { domNodes: [wrapper] };
}

/**
 * Render danh sách các môn sinh viên đăng ký dự thi ở cột trái bằng DOM API an toàn.
 * @param {Array<Record<string, any>>} eventsList
 * @param {string} emptyMessage
 */
function renderStudentExamList(eventsList = studentScheduleEvents, emptyMessage = "") {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const listEl = document.getElementById("student-exam-list");
  if (!listEl || typeof listEl.replaceChildren !== "function") return;

  if (!Array.isArray(eventsList) || eventsList.length === 0) {
    const emptyLi = document.createElement("li");
    emptyLi.id = "student-exam-empty-item";
    emptyLi.className = "py-8 text-xs text-slate-600 leading-relaxed";
    emptyLi.textContent =
      emptyMessage ||
      "Chưa có môn thi nào được công bố cho tài khoản sinh viên này. Vui lòng quay lại kiểm tra sau khi kỳ thi chuyển sang trạng thái công bố.";
    listEl.replaceChildren(emptyLi);
    return;
  }

  const nodes = eventsList.map((ev) => {
    const palette = STUDENT_SHIFT_PALETTE[ev.stt_ca] || STUDENT_SHIFT_PALETTE[1];
    const li = document.createElement("li");
    li.className = "py-3.5 first:pt-3 last:pb-1";

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className =
      "w-full text-left rounded-lg p-2.5 -mx-2.5 hover:bg-slate-50 transition cursor-pointer space-y-1.5";
    btn.addEventListener("click", () => focusStudentExamEvent(ev.id));

    const topRow = document.createElement("div");
    topRow.className = "flex items-center justify-between gap-2";

    const badge = document.createElement("span");
    badge.className = palette.badgeClass;
    badge.textContent = `Ca ${ev.stt_ca}: ${ev.khung_gio_ca || palette.label}`;
    topRow.appendChild(badge);

    const dateSpan = document.createElement("span");
    dateSpan.className = "text-[11px] font-semibold text-slate-500 tabular-nums";
    dateSpan.textContent = formatStudentDateVi(ev.ngay_thi);
    topRow.appendChild(dateSpan);

    const courseTitle = document.createElement("div");
    courseTitle.className = "text-xs font-bold text-slate-900 whitespace-normal break-words";
    courseTitle.textContent = `${ev.ma_mon} - ${ev.ten_mon}`;

    const metaRow = document.createElement("div");
    metaRow.className = "text-[11px] text-slate-600";
    const roomSummary = (ev.room_details || [])
      .map((r) => r.ma_phong)
      .filter(Boolean)
      .join(", ");
    metaRow.textContent = roomSummary ? `Phòng thi: ${roomSummary}` : "Phòng thi: Đang cập nhật";

    btn.appendChild(topRow);
    btn.appendChild(courseTitle);
    btn.appendChild(metaRow);
    li.appendChild(btn);
    return li;
  });

  listEl.replaceChildren(...nodes);
}

/**
 * Cập nhật tiêu đề kỳ thi, badge số môn đăng ký, thông báo trống và trạng thái nút Export CSV.
 * @param {Record<string, any>|null} exam
 * @param {Array<Record<string, any>>} eventsList
 * @param {string} emptyMessage
 */
function updateStudentPortalSummary(exam = null, eventsList = studentScheduleEvents, emptyMessage = "") {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const headingEl = document.getElementById("student-exam-period-heading");
  const countBadge = document.getElementById("student-registered-count-badge");
  const summaryEl = document.getElementById("student-schedule-summary");
  const emptyNotice = document.getElementById("student-calendar-empty-notice");
  const exportBtn = document.getElementById("btn-export-student-schedule");

  const count = Array.isArray(eventsList) ? eventsList.length : 0;

  if (headingEl) {
    headingEl.textContent = "Lịch thi kết thúc học phần";
  }

  if (countBadge) {
    if (!exam) {
      countBadge.textContent = "Chưa công bố lịch thi";
    } else if (count === 0) {
      countBadge.textContent = "0 môn dự thi";
    } else {
      countBadge.textContent = `${count} môn dự thi`;
    }
  }

  if (summaryEl) {
    if (!exam) {
      summaryEl.textContent =
        emptyMessage ||
        "Lịch thi cá nhân sẽ tự động hiển thị tại đây ngay khi Phòng Đào tạo công bố kỳ thi.";
    } else if (count === 0) {
      summaryEl.textContent =
        emptyMessage ||
        `Kỳ thi "${exam.ten_ky_thi || exam.ma_ky_thi}" đã công bố nhưng chưa ghi nhận môn thi nào cho tài khoản sinh viên của bạn.`;
    } else {
      summaryEl.textContent = `Hiển thị ${count} môn học bạn đăng ký dự thi trong kỳ thi "${exam.ten_ky_thi || exam.ma_ky_thi}". Bấm vào từng môn để xem chi tiết phòng thi.`;
    }
  }

  if (emptyNotice && emptyNotice.classList) {
    const isEmpty = count === 0;
    if (emptyMessage) {
      emptyNotice.textContent = emptyMessage;
    } else if (!exam) {
      emptyNotice.textContent =
        "Chưa có kỳ thi nào ở trạng thái công bố. Lịch thi cá nhân sẽ tự động hiển thị khi Phòng Đào tạo công bố.";
    } else if (isEmpty) {
      emptyNotice.textContent =
        "Bạn không có môn thi nào được xếp trong kỳ thi này.";
    }
    emptyNotice.classList.toggle("hidden", !isEmpty);
  }

  if (exportBtn) {
    exportBtn.disabled = !(exam && count > 0) || isStudentExporting;
  }
}

function setStudentLoadingState(loading, label = "Đang tải lịch thi cá nhân từ máy chủ…") {
  studentPortalLoading = Boolean(loading);
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const banner = document.getElementById("student-loading-banner");
  const textEl = document.getElementById("student-loading-text");
  const selectEl = document.getElementById("student-select-exam");

  if (textEl && label) {
    textEl.textContent = label;
  }
  if (banner && banner.classList) {
    banner.classList.toggle("hidden", !studentPortalLoading);
  }
  if (selectEl) {
    selectEl.disabled = studentPortalLoading;
  }
}

function setStudentErrorState(message = "") {
  const clean = String(message || "").trim();
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const banner = document.getElementById("student-error-banner");
  const msgEl = document.getElementById("student-error-message");
  if (msgEl && clean) {
    msgEl.textContent = clean;
  }
  if (banner && banner.classList) {
    banner.classList.toggle("hidden", !clean);
  }
}

function syncStudentExamSelect(exams = [], selectedId = null) {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const selectEl = document.getElementById("student-select-exam");
  if (!selectEl || typeof selectEl.replaceChildren !== "function") return;

  if (!Array.isArray(exams) || exams.length === 0) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "Chưa có kỳ thi công bố";
    selectEl.replaceChildren(opt);
    selectEl.value = "";
    return;
  }

  const nodes = exams.map((ex) => {
    const opt = document.createElement("option");
    opt.value = String(ex.id);
    const prefix = ex.ma_ky_thi ? `${ex.ma_ky_thi} - ` : "";
    opt.textContent = `${prefix}${ex.ten_ky_thi || `Kỳ thi #${ex.id}`}`;
    if (selectedId != null && String(ex.id) === String(selectedId)) {
      opt.selected = true;
    }
    return opt;
  });

  selectEl.replaceChildren(...nodes);
  if (selectedId != null) {
    selectEl.value = String(selectedId);
  }
}

/**
 * Nạp danh sách sự kiện cá nhân vào FullCalendar và cột danh sách bên trái.
 * @param {Array<Record<string, any>>} eventsList
 * @param {Record<string, any>|null} exam
 * @param {string} emptyMessage
 */
function setStudentScheduleEvents(eventsList = [], exam = null, emptyMessage = "") {
  studentScheduleEvents = Array.isArray(eventsList) ? [...eventsList] : [];

  if (studentCalendarInstance && typeof studentCalendarInstance.removeAllEvents === "function") {
    studentCalendarInstance.removeAllEvents();
    const fcEvents = buildStudentFullCalendarEvents(studentScheduleEvents);
    fcEvents.forEach((ev) => studentCalendarInstance.addEvent(ev));
  }

  renderStudentExamList(studentScheduleEvents, emptyMessage);
  updateStudentPortalSummary(exam, studentScheduleEvents, emptyMessage);
  renderStudentPrintSheet(studentScheduleEvents, exam);
  return studentScheduleEvents;
}

function formatStudentPrintDateVi(isoStr) {
  const s = String(isoStr || "").slice(0, 10);
  const parts = s.split("-");
  if (parts.length !== 3) return s || "--";
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

/**
 * Kết xuất Phiếu dự thi cá nhân chuẩn A4 dọc (Times New Roman, 0 cắt cột, thuần DOM API).
 * @param {Array<Record<string, any>>} eventsList
 * @param {Record<string, any>|null} exam
 */
function renderStudentPrintSheet(eventsList = studentScheduleEvents, exam = null) {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const tbody = document.getElementById("student-print-tbody");
  if (!tbody) return;

  const user = typeof getCurrentUser === "function" ? getCurrentUser() : null;
  const fullNameEl = document.getElementById("student-print-fullname");
  const mssvEl = document.getElementById("student-print-mssv");
  const countEl = document.getElementById("student-print-count");
  const examMetaEl = document.getElementById("student-print-exam-meta");

  const list = Array.isArray(eventsList) ? [...eventsList] : [];
  list.sort((a, b) => {
    const da = String(a.ngay_thi || "");
    const db = String(b.ngay_thi || "");
    if (da !== db) return da.localeCompare(db);
    const ca = Number(a.stt_ca || 0) - Number(b.stt_ca || 0);
    if (ca !== 0) return ca;
    return String(a.ma_mon || "").localeCompare(String(b.ma_mon || ""));
  });

  if (fullNameEl) {
    fullNameEl.textContent = (user && (user.ho_ten || user.ten_dang_nhap)) || "--";
  }
  if (mssvEl) {
    mssvEl.textContent = (user && (user.mssv || user.ten_dang_nhap)) || "--";
  }
  if (countEl) {
    countEl.textContent = String(list.length);
  }
  if (examMetaEl) {
    if (exam && (exam.ten_ky_thi || exam.ma_ky_thi)) {
      examMetaEl.textContent = exam.ma_ky_thi
        ? `Kỳ thi: ${exam.ten_ky_thi || exam.ma_ky_thi} (${exam.ma_ky_thi})`
        : `Kỳ thi: ${exam.ten_ky_thi}`;
    } else {
      const selectEl = document.getElementById("student-select-exam");
      const selectedText =
        selectEl && selectEl.selectedOptions && selectEl.selectedOptions[0]
          ? selectEl.selectedOptions[0].textContent.trim()
          : "";
      examMetaEl.textContent = selectedText ? `Kỳ thi: ${selectedText}` : "Lịch thi cá nhân";
    }
  }

  while (tbody.firstChild) {
    tbody.removeChild(tbody.firstChild);
  }

  if (list.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 8;
    td.className = "col-center";
    td.textContent = "Chưa có môn thi nào được công bố cho tài khoản sinh viên này.";
    tr.appendChild(td);
    tbody.appendChild(tr);
    return;
  }

  list.forEach((item, idx) => {
    const tr = document.createElement("tr");
    const palette = STUDENT_SHIFT_PALETTE[item.stt_ca] || STUDENT_SHIFT_PALETTE[1];
    const startClock = String(item.gio_bat_dau || "").slice(0, 5);
    const endClock = String(item.gio_ket_thuc || "").slice(0, 5);
    const timeText =
      startClock && endClock ? `${startClock} - ${endClock}` : palette.timeRange || "--";
    const roomsText = Array.isArray(item.rooms)
      ? item.rooms.join(", ")
      : String(item.ma_phong || item.rooms || "--");
    const buildingsText = Array.isArray(item.buildings)
      ? Array.from(new Set(item.buildings.filter(Boolean))).join(", ")
      : String(item.toa_nha || "--");

    const cells = [
      { text: String(idx + 1), cls: "col-center" },
      { text: String(item.ma_mon || "--"), cls: "col-center" },
      { text: String(item.ten_mon || "--"), cls: "col-left" },
      { text: formatStudentPrintDateVi(item.ngay_thi), cls: "col-center" },
      { text: `Ca ${item.stt_ca || "--"}`, cls: "col-center" },
      { text: timeText, cls: "col-center" },
      { text: roomsText || "--", cls: "col-center" },
      { text: buildingsText || "--", cls: "col-center" },
    ];
    cells.forEach((c) => {
      const td = document.createElement("td");
      td.className = c.cls;
      td.textContent = c.text;
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  });
}

if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
  window.addEventListener("beforeprint", () => renderStudentPrintSheet(studentScheduleEvents));
}

function updateStudentViewButtons(viewName) {
  const safeView = normalizeStudentViewName(viewName);
  const weekBtn = document.getElementById("btn-student-view-week");
  const dayBtn = document.getElementById("btn-student-view-day");
  const monthBtn = document.getElementById("btn-student-view-month");
  const rangeLabel = document.getElementById("student-calendar-range-label");

  const activeCls =
    "px-3 py-1.5 rounded-lg text-xs font-semibold bg-slate-900 text-white transition cursor-pointer";
  const inactiveCls =
    "px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-100 text-slate-700 hover:text-slate-900 transition cursor-pointer";

  const pairs = [
    [weekBtn, safeView === "timeGridWeek"],
    [dayBtn, safeView === "timeGridDay"],
    [monthBtn, safeView === "dayGridMonth"],
  ];
  pairs.forEach(([btn, active]) => {
    if (!btn) return;
    btn.className = active ? activeCls : inactiveCls;
    btn.setAttribute("aria-pressed", active ? "true" : "false");
  });

  if (rangeLabel) {
    const title =
      studentCalendarInstance &&
      studentCalendarInstance.view &&
      studentCalendarInstance.view.title
        ? studentCalendarInstance.view.title
        : safeView === "timeGridDay"
          ? "Chế độ xem Ngày"
          : safeView === "dayGridMonth"
            ? "Chế độ xem Tháng"
            : "Chế độ xem Tuần";
    rangeLabel.textContent = title;
  }

  const datePicker = document.getElementById("student-calendar-date-picker");
  if (
    datePicker &&
    studentCalendarInstance &&
    typeof studentCalendarInstance.getDate === "function"
  ) {
    const curDate = studentCalendarInstance.getDate();
    if (curDate instanceof Date && !Number.isNaN(curDate.getTime())) {
      const yyyy = curDate.getFullYear();
      const mm = String(curDate.getMonth() + 1).padStart(2, "0");
      const dd = String(curDate.getDate()).padStart(2, "0");
      datePicker.value = `${yyyy}-${mm}-${dd}`;
    }
  }
}

function openStudentDatePicker() {
  const picker = document.getElementById("student-calendar-date-picker");
  if (!picker) return false;
  if (typeof picker.showPicker === "function") {
    try {
      picker.showPicker();
      return true;
    } catch (_err) {
      // Fallback: native input click handles opening the date picker
    }
  }
  return false;
}

function jumpStudentCalendarToDate(isoDate) {
  const safeIso = String(isoDate || "").trim();
  if (!safeIso || !studentCalendarInstance || typeof studentCalendarInstance.gotoDate !== "function") {
    return false;
  }
  studentCalendarInstance.gotoDate(safeIso);
  updateStudentViewButtons(studentCurrentView);
  return true;
}

function switchStudentCalendarView(viewName) {
  const targetView = normalizeStudentViewName(viewName);
  studentCurrentView = targetView;
  if (studentCalendarInstance && typeof studentCalendarInstance.changeView === "function") {
    studentCalendarInstance.changeView(targetView);
  }
  updateStudentViewButtons(targetView);
  return targetView;
}

function navigateStudentCalendar(direction) {
  if (!studentCalendarInstance) return false;
  if (direction === "prev" && typeof studentCalendarInstance.prev === "function") {
    studentCalendarInstance.prev();
  } else if (direction === "next" && typeof studentCalendarInstance.next === "function") {
    studentCalendarInstance.next();
  }
  updateStudentViewButtons(studentCurrentView);
  return true;
}

function focusStudentExamEvent(eventId) {
  const found = studentScheduleEvents.find((ev) => ev.id === eventId);
  if (!found) return false;
  if (studentCalendarInstance && typeof studentCalendarInstance.gotoDate === "function") {
    studentCalendarInstance.gotoDate(found.ngay_thi);
  }
  updateStudentViewButtons(studentCurrentView);
  return openStudentEventModal({
    title: `${found.ma_mon} - ${found.ten_mon}`,
    extendedProps: found,
  });
}

function openStudentEventModal(fcEvent) {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return false;
  const modal = document.getElementById("student-event-modal");
  if (!modal || !fcEvent) return false;

  const props = fcEvent.extendedProps || {};
  const palette = STUDENT_SHIFT_PALETTE[props.stt_ca] || STUDENT_SHIFT_PALETTE[1];

  const badgeEl = document.getElementById("student-modal-shift-badge");
  const titleEl = document.getElementById("student-modal-title");
  const dateEl = document.getElementById("student-modal-date");
  const timeEl = document.getElementById("student-modal-time");
  const roomEl = document.getElementById("student-modal-room");
  const noteEl = document.getElementById("student-modal-note");

  if (badgeEl) {
    badgeEl.className = palette.badgeClass;
    badgeEl.textContent = `Ca ${props.stt_ca || 1} (${props.khung_gio_ca || palette.label})`;
  }
  if (titleEl) {
    titleEl.textContent = props.ma_mon
      ? `${props.ma_mon} - ${props.ten_mon || ""}`
      : String(fcEvent.title || "Chi tiết môn thi");
  }
  if (dateEl) {
    dateEl.textContent = formatStudentDateVi(props.ngay_thi) || "--";
  }
  if (timeEl) {
    const durationSuffix = props.thoi_luong_phut ? ` (${props.thoi_luong_phut} phút)` : "";
    timeEl.textContent = `${props.khung_gio_ca || "--"}${durationSuffix}`;
  }
  if (roomEl) {
    const details = Array.isArray(props.room_details) ? props.room_details : [];
    const roomStr =
      details.length > 0
        ? details.map((r) => r.ma_phong).filter(Boolean).join(", ")
        : Array.isArray(props.rooms) && props.rooms.length > 0
          ? props.rooms.join(", ")
          : "Đang cập nhật";
    roomEl.textContent = roomStr;
  }
  if (noteEl && noteEl.classList) {
    const noteText = String(props.ghi_chu || "").trim();
    noteEl.textContent = noteText ? `Ghi chú: ${noteText}` : "";
    noteEl.classList.toggle("hidden", !noteText);
  }

  if (modal.classList) {
    modal.classList.remove("hidden");
  }
  return true;
}

function closeStudentEventModal() {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return false;
  const modal = document.getElementById("student-event-modal");
  if (modal && modal.classList) {
    modal.classList.add("hidden");
  }
  return true;
}

function hasStudentSession() {
  if (typeof getCurrentUser === "function") {
    const user = getCurrentUser();
    if (user && user.vai_tro && user.vai_tro !== "sinh_vien") {
      return false;
    }
  }
  if (typeof getAccessToken === "function") {
    return Boolean(getAccessToken());
  }
  return false;
}

/**
 * Tải toàn bộ các môn thi cá nhân của sinh viên cho 1 kỳ thi đã công bố.
 * Tuyệt đối không gửi mssv từ client — Backend lấy mssv trực tiếp từ JWT (chống IDOR).
 * @param {number|string} examId
 */
async function fetchStudentExamScheduleItems(examId) {
  const allItems = [];
  let skip = 0;
  let totalItems = null;

  while (totalItems === null || allItems.length < totalItems) {
    const resp = await apiFetch(
      `/exams/${encodeURIComponent(examId)}/schedule?skip=${skip}&limit=${STUDENT_SCHEDULE_PAGE_LIMIT}`
    );
    const batch = resp && Array.isArray(resp.items) ? resp.items : [];
    totalItems = resp && typeof resp.total_items === "number" ? resp.total_items : batch.length;
    allItems.push(...batch);
    if (batch.length < STUDENT_SCHEDULE_PAGE_LIMIT || batch.length === 0) {
      break;
    }
    skip += batch.length;
  }

  return allItems;
}

/**
 * Nạp danh sách kỳ thi đã công bố và lịch thi cá nhân của sinh viên.
 * @param {number|string|null} preferredExamId
 * @param {{ skipExamsFetch?: boolean }} options
 */
async function loadStudentPortalSchedule(preferredExamId = null, options = {}) {
  if (typeof apiFetch !== "function" || !hasStudentSession()) {
    setStudentLoadingState(false);
    updateStudentPortalSummary(null, studentScheduleEvents);
    return [];
  }

  setStudentErrorState("");
  setStudentLoadingState(true);

  try {
    let exams = studentPublishedExams;
    if (!options.skipExamsFetch || !Array.isArray(exams) || exams.length === 0) {
      const rawExams = await apiFetch("/ky-thi");
      exams = (Array.isArray(rawExams) ? rawExams : []).filter(
        (ex) => ex && ex.trang_thai === "cong_bo"
      );
      studentPublishedExams = exams;
    }

    if (exams.length === 0) {
      studentActiveExamId = null;
      syncStudentExamSelect([], null);
      setStudentScheduleEvents(
        [],
        null,
        "Hiện chưa có kỳ thi nào được công bố. Lịch thi cá nhân sẽ tự động hiển thị ngay khi Phòng Đào tạo công bố."
      );
      return [];
    }

    const chosen =
      (preferredExamId != null
        ? exams.find((ex) => String(ex.id) === String(preferredExamId))
        : null) || exams[0];

    studentActiveExamId = chosen.id;
    syncStudentExamSelect(exams, chosen.id);

    const items = await fetchStudentExamScheduleItems(chosen.id);
    const mappedEvents = mapStudentScheduleItemsToEvents(items);
    const focusDate = (mappedEvents[0] && mappedEvents[0].ngay_thi) || chosen.ngay_bat_dau;

    if (
      focusDate &&
      studentCalendarInstance &&
      typeof studentCalendarInstance.gotoDate === "function"
    ) {
      studentCalendarInstance.gotoDate(String(focusDate));
    }

    setStudentScheduleEvents(mappedEvents, chosen);
    updateStudentViewButtons(studentCurrentView);
    return mappedEvents;
  } catch (err) {
    const errMsg =
      (err && err.message) ||
      "Không thể tải lịch thi cá nhân từ máy chủ. Vui lòng thử lại sau.";
    setStudentErrorState(errMsg);
    return [];
  } finally {
    setStudentLoadingState(false);
  }
}

function handleStudentExamChange() {
  const selectEl = document.getElementById("student-select-exam");
  if (!selectEl || !selectEl.value) return Promise.resolve([]);
  return loadStudentPortalSchedule(selectEl.value, { skipExamsFetch: true });
}

function retryLoadStudentSchedule() {
  return loadStudentPortalSchedule(studentActiveExamId, { skipExamsFetch: false });
}

const STUDENT_EXCEL_PREVIEW_MAX_ROWS = 50;
const STUDENT_EXCEL_HEADERS = [
  "STT",
  "Mã kỳ thi",
  "Mã môn",
  "Tên môn",
  "Ca thi",
  "Ngày thi",
  "Giờ bắt đầu",
  "Giờ kết thúc",
  "Mã phòng",
  "Sĩ số phòng",
  "Ghi chú",
];
const STUDENT_EXCEL_ALIGNMENTS = [
  "center",
  "center",
  "center",
  "left",
  "center",
  "center",
  "center",
  "center",
  "center",
  "right",
  "left",
];
const STUDENT_DEFAULT_SHIFT_CLOCKS = {
  1: { start: "06:30", end: "09:00" },
  2: { start: "09:10", end: "11:40" },
  3: { start: "12:30", end: "15:00" },
  4: { start: "15:10", end: "17:40" },
};

function formatStudentExcelDateVi(isoStr) {
  const s = String(isoStr || "").slice(0, 10);
  const parts = s.split("-");
  if (parts.length !== 3) return s || "--";
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

function resolveStudentEventClockPair(ev) {
  const rawStart = String((ev && ev.gio_bat_dau) || "").slice(0, 5);
  const rawEnd = String((ev && ev.gio_ket_thuc) || "").slice(0, 5);
  if (rawStart && rawEnd) return { start: rawStart, end: rawEnd };
  const isoStart = String((ev && ev.start) || "");
  const isoEnd = String((ev && ev.end) || "");
  const parsedStart = isoStart.includes("T") ? isoStart.split("T")[1].slice(0, 5) : "";
  const parsedEnd = isoEnd.includes("T") ? isoEnd.split("T")[1].slice(0, 5) : "";
  if (parsedStart && parsedEnd) return { start: parsedStart, end: parsedEnd };
  const slot = Number((ev && ev.stt_ca) || 1);
  return STUDENT_DEFAULT_SHIFT_CLOCKS[slot] || STUDENT_DEFAULT_SHIFT_CLOCKS[1];
}

function buildStudentExcelPreviewData(activeExam = null) {
  const examCode =
    (activeExam && activeExam.ma_ky_thi) || `EXAM_${studentActiveExamId || ""}`;
  const examName =
    (activeExam && (activeExam.ten_ky_thi || activeExam.ma_ky_thi)) ||
    `Kỳ thi #${studentActiveExamId}`;
  const user = typeof getCurrentUser === "function" ? getCurrentUser() : null;
  const hoTen = String((user && user.ho_ten) || "").trim();
  const mssv = String((user && user.mssv) || "").trim();
  const subtitleParts = [examName];
  if (hoTen || mssv) {
    const svLabel = hoTen && mssv ? `${hoTen} | MSSV: ${mssv}` : mssv ? `MSSV: ${mssv}` : hoTen;
    subtitleParts.push(`Sinh viên: ${svLabel}`);
  }

  const expandedRows = [];
  (Array.isArray(studentScheduleEvents) ? studentScheduleEvents : []).forEach((ev) => {
    if (!ev) return;
    const rawSttCa = Number(ev.raw_stt_ca || ev.stt_ca) || 1;
    const clocks = resolveStudentEventClockPair(ev);
    const ngayThi = String(ev.ngay_thi || "").slice(0, 10);
    const maMon = String(ev.ma_mon || "");
    const tenMon = String(ev.ten_mon || maMon);

    const roomEntries =
      Array.isArray(ev.room_details) && ev.room_details.length > 0
        ? ev.room_details
        : Array.isArray(ev.rooms) && ev.rooms.length > 0
          ? ev.rooms.map((code, idx) => ({
              ma_phong: String(code || ""),
              so_luong_sv: idx === 0 ? Number(ev.so_luong_sv) || 0 : 0,
              ghi_chu: String(ev.ghi_chu || ""),
            }))
          : [{ ma_phong: "", so_luong_sv: Number(ev.so_luong_sv) || 0, ghi_chu: String(ev.ghi_chu || "") }];

    roomEntries.forEach((rm) => {
      expandedRows.push({
        ngay_thi: ngayThi,
        gio_bat_dau: clocks.start,
        gio_ket_thuc: clocks.end,
        stt_ca: rawSttCa,
        ma_phong: String((rm && rm.ma_phong) || ""),
        ma_mon: maMon,
        ten_mon: tenMon,
        so_luong_sv: Number((rm && rm.so_luong_sv) != null ? rm.so_luong_sv : 0) || 0,
        ghi_chu: String((rm && rm.ghi_chu) || ""),
      });
    });
  });

  expandedRows.sort((a, b) => {
    if (a.ngay_thi !== b.ngay_thi) return a.ngay_thi.localeCompare(b.ngay_thi);
    if (a.gio_bat_dau !== b.gio_bat_dau) return a.gio_bat_dau.localeCompare(b.gio_bat_dau);
    if (a.stt_ca !== b.stt_ca) return a.stt_ca - b.stt_ca;
    if (a.ma_phong !== b.ma_phong) return a.ma_phong.localeCompare(b.ma_phong);
    return a.ma_mon.localeCompare(b.ma_mon);
  });

  const totalRows = expandedRows.length;
  const previewRows = expandedRows
    .slice(0, STUDENT_EXCEL_PREVIEW_MAX_ROWS)
    .map((item, idx) => [
      idx + 1,
      examCode,
      item.ma_mon,
      item.ten_mon,
      `Ca ${item.stt_ca}`,
      formatStudentExcelDateVi(item.ngay_thi),
      item.gio_bat_dau,
      item.gio_ket_thuc,
      item.ma_phong,
      item.so_luong_sv,
      item.ghi_chu,
    ]);

  return {
    docTitle: "LỊCH THI CÁ NHÂN",
    subtitle: subtitleParts.join(" — "),
    totalRowsLabel: "Tổng số môn dự thi",
    headers: STUDENT_EXCEL_HEADERS,
    alignments: STUDENT_EXCEL_ALIGNMENTS,
    rows: previewRows,
    totalRows,
    maxPreviewRows: STUDENT_EXCEL_PREVIEW_MAX_ROWS,
    emptyMessage: "Chưa có dữ liệu lịch thi cá nhân để xuất Excel.",
  };
}

/**
 * Xuất lịch thi cá nhân định dạng Excel (.xlsx, font Times New Roman, căn lề & kẻ bảng rõ ràng) (UC12).
 */
async function handleExportStudentSchedule() {
  if (!studentActiveExamId || studentScheduleEvents.length === 0 || isStudentExporting) return false;

  if (typeof confirmExcelExportAction === "function") {
    const activeExam = Array.isArray(studentPublishedExams)
      ? studentPublishedExams.find((ex) => ex && String(ex.id) === String(studentActiveExamId))
      : null;
    const preview = buildStudentExcelPreviewData(activeExam);
    const confirmed = await confirmExcelExportAction({
      title: "Xem trước bảng xuất Excel (.xlsx)",
      message: "",
      confirmLabel: "Tải Excel (.xlsx)",
      cancelLabel: "Hủy",
      disableConfirm: preview.totalRows === 0,
      preview,
    });
    if (!confirmed) {
      return false;
    }
    if (!studentActiveExamId || studentScheduleEvents.length === 0 || isStudentExporting) {
      return false;
    }
  }

  const exportUrl = `/api/v1/exams/${encodeURIComponent(studentActiveExamId)}/export/lich_thi?format=xlsx`;

  if (typeof fetch !== "function" || typeof document === "undefined") {
    if (typeof window !== "undefined" && typeof window.open === "function") {
      window.open(exportUrl, "_blank", "noopener");
    }
    return true;
  }

  const exportBtn =
    typeof document.getElementById === "function"
      ? document.getElementById("btn-export-student-schedule")
      : null;
  isStudentExporting = true;
  if (exportBtn) {
    exportBtn.disabled = true;
    if (typeof exportBtn.setAttribute === "function") {
      exportBtn.setAttribute("aria-busy", "true");
    }
  }
  setStudentErrorState("");

  try {
    const token = typeof getAccessToken === "function" ? getAccessToken() : "";
    const headers = token ? { Authorization: `Bearer ${token}` } : {};
    const res = await fetch(exportUrl, { method: "GET", headers });
    if (!res.ok) {
      let detail = "Không thể tải tệp lịch thi Excel.";
      try {
        const errJson = await res.json();
        if (errJson && errJson.detail) detail = String(errJson.detail);
      } catch (_ignore) {
        // ignore JSON parse error on non-JSON response
      }
      setStudentErrorState(detail);
      return false;
    }

    const blob = await res.blob();
    const disp = res.headers.get("Content-Disposition") || "";
    const nameMatch = disp.match(/filename="([^"]+)"/);
    const filename = nameMatch ? nameMatch[1] : `lich_thi_${studentActiveExamId}.xlsx`;

    const blobUrl = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = blobUrl;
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
      setTimeout(() => URL.revokeObjectURL(blobUrl), 1500);
    } else if (typeof URL.revokeObjectURL === "function") {
      URL.revokeObjectURL(blobUrl);
    }
    return true;
  } catch (_err) {
    setStudentErrorState("Không thể kết nối máy chủ để tải tệp lịch thi Excel.");
    return false;
  } finally {
    isStudentExporting = false;
    if (exportBtn) {
      exportBtn.disabled = !(studentActiveExamId && studentScheduleEvents.length > 0);
      if (typeof exportBtn.removeAttribute === "function") {
        exportBtn.removeAttribute("aria-busy");
      }
    }
  }
}

function getStudentCalendarViewConfig(initialView = "timeGridWeek") {
  const safeView = normalizeStudentViewName(initialView);
  return {
    initialView: safeView,
    initialDate: "2026-12-15",
    locale: "vi",
    firstDay: 1,
    hiddenDays: [0],
    allDaySlot: false,
    slotMinTime: "01:00:00",
    slotMaxTime: "05:00:00",
    slotDuration: "01:00:00",
    slotLabelInterval: "01:00:00",
    slotEventOverlap: false,
    slotLabelContent: (arg) => renderStudentShiftSlotLabel(arg),
    dayHeaderContent: (arg) => renderStudentDayHeader(arg),
    eventDisplay: "block",
    eventContent: (arg) => renderStudentEventContent(arg),
    eventClick: (info) => {
      if (info && info.event) {
        openStudentEventModal(info.event);
      }
    },
    datesSet: () => {
      updateStudentViewButtons(studentCurrentView);
    },
    expandRows: false,
    height: "auto",
    nowIndicator: false,
    dayMaxEvents: false,
    headerToolbar: false,
    views: {
      timeGridWeek: {
        type: "timeGrid",
        duration: { weeks: 1 },
        buttonText: "Tuần",
      },
      timeGridDay: {
        type: "timeGrid",
        duration: { days: 1 },
        buttonText: "Ngày",
      },
      dayGridMonth: {
        type: "dayGrid",
        duration: { months: 1 },
        buttonText: "Tháng",
      },
    },
    events: buildStudentFullCalendarEvents(studentScheduleEvents),
  };
}

/**
 * Khởi tạo FullCalendar cá nhân trên phần tử #student-fullcalendar.
 */
function initStudentPortalCalendar() {
  const calendarEl = document.getElementById("student-fullcalendar");
  if (!calendarEl) return null;

  updateStudentViewButtons(studentCurrentView);

  const modalEl = document.getElementById("student-event-modal");
  if (modalEl && typeof modalEl.addEventListener === "function") {
    modalEl.addEventListener("click", (evt) => {
      if (evt.target === modalEl) {
        closeStudentEventModal();
      }
    });
  }

  if (!window.FullCalendar || typeof window.FullCalendar.Calendar !== "function") {
    return null;
  }

  const config = getStudentCalendarViewConfig(studentCurrentView);
  studentCalendarInstance = new window.FullCalendar.Calendar(calendarEl, config);
  studentCalendarInstance.render();
  updateStudentViewButtons(studentCurrentView);
  updateStudentPortalSummary(null, studentScheduleEvents);
  loadStudentPortalSchedule();
  return studentCalendarInstance;
}

function filterPublishedExams(exams) {
  if (!Array.isArray(exams)) return [];
  return exams.filter((ex) => ex && String(ex.trang_thai || "").trim() === "cong_bo");
}

function filterPublishedScheduleItems(scheduleItems, publishedExams) {
  if (!Array.isArray(scheduleItems)) return [];
  const publishedIds = new Set(
    filterPublishedExams(publishedExams)
      .map((ex) => Number(ex.id))
      .filter((id) => Number.isFinite(id) && id > 0)
  );
  if (publishedIds.size === 0) return [];
  return scheduleItems.filter((item) => item && publishedIds.has(Number(item.ky_thi_id)));
}

function renderStudentEmptyState(message = "Hiện chưa có kỳ thi nào được công bố lịch thi.") {
  const badgeEl = document.getElementById("student-registered-count-badge");
  const summaryEl = document.getElementById("student-schedule-summary");
  const exportBtn = document.getElementById("btn-export-student-schedule");
  const listEl = document.getElementById("student-exam-list");
  if (badgeEl) badgeEl.textContent = "Chưa công bố lịch thi";
  if (summaryEl) summaryEl.textContent = message;
  if (exportBtn) exportBtn.disabled = true;
  if (listEl && typeof listEl.replaceChildren === "function") listEl.replaceChildren();
}

function renderStudentScheduleState({ exams = [], scheduleItems = [] } = {}) {
  const publishedExams = filterPublishedExams(exams);
  if (publishedExams.length === 0) {
    renderStudentEmptyState();
    return { publishedCount: 0, renderedItems: 0 };
  }
  const visibleItems = filterPublishedScheduleItems(scheduleItems, publishedExams);
  const badgeEl = document.getElementById("student-registered-count-badge");
  const summaryEl = document.getElementById("student-schedule-summary");
  const exportBtn = document.getElementById("btn-export-student-schedule");
  const listEl = document.getElementById("student-exam-list");

  if (badgeEl) {
    badgeEl.textContent = `Đã công bố · ${visibleItems.length} môn thi`;
  }
  if (summaryEl) {
    summaryEl.textContent =
      visibleItems.length > 0
        ? `Hiển thị ${visibleItems.length} môn thi từ ${publishedExams.length} kỳ thi đã công bố.`
        : "Không có môn thi nào bạn đăng ký trong các kỳ thi đã công bố.";
  }
  if (exportBtn) exportBtn.disabled = visibleItems.length === 0;
  if (listEl && typeof listEl.replaceChildren === "function") {
    const nodes = visibleItems.map((it) => {
      const li = document.createElement("li");
      li.textContent = `${it.ma_mon || ""} - ${it.ten_mon || ""} (Ca ${it.stt_ca || ""}${it.ma_phong ? ", Phòng " + it.ma_phong : ""})`;
      return li;
    });
    listEl.replaceChildren(...nodes);
  }
  return { publishedCount: publishedExams.length, renderedItems: visibleItems.length };
}

/**
 * Mở hộp thoại In lịch thi / Lưu PDF cho Sinh viên (Phiếu dự thi cá nhân A4 Times New Roman).
 * Tự động đóng modal chi tiết môn thi nếu đang mở và kết xuất phiếu dự thi mới nhất.
 */
function printStudentExamSchedule() {
  if (typeof closeExportExcelConfirmModal === "function") {
    closeExportExcelConfirmModal(false);
  }
  if (typeof closeStudentEventModal === "function") {
    closeStudentEventModal();
  }
  const activeExam = Array.isArray(studentPublishedExams)
    ? studentPublishedExams.find((ex) => ex && String(ex.id) === String(studentActiveExamId)) || null
    : null;
  renderStudentPrintSheet(studentScheduleEvents, activeExam);
  if (studentCalendarInstance && typeof studentCalendarInstance.updateSize === "function") {
    studentCalendarInstance.updateSize();
  }
  if (typeof window !== "undefined" && typeof window.print === "function") {
    window.print();
    return true;
  }
  return false;
}

if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
  window.addEventListener("beforeprint", () => {
    const activeExam = Array.isArray(studentPublishedExams)
      ? studentPublishedExams.find((ex) => ex && String(ex.id) === String(studentActiveExamId)) || null
      : null;
    renderStudentPrintSheet(studentScheduleEvents, activeExam);
  });
}

document.addEventListener("keydown", (evt) => {
  if (evt && evt.key === "Escape") {
    closeStudentEventModal();
  }
});

document.addEventListener("DOMContentLoaded", () => {
  initStudentPortalCalendar();
});
