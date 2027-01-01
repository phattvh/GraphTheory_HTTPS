/**
 * Khởi tạo & Điều khiển Lịch thi Toàn trường trên FullCalendar (UC10 UI — TV4 Ngày 10)
 * File: web/js/admin/calendar.js
 * Hỗ trợ:
 * - Nối API GET /api/v1/ky-thi và GET /api/v1/exams/{id}/schedule vào FullCalendar.
 * - Chuyển đổi chế độ xem: Tuần (timeGridWeek), Ngày (timeGridDay) & Tháng (dayGridMonth).
 * - Hiển thị các ca thi với 4 bảng màu phân biệt theo ca thi / màu đồ thị (Ca 1..Ca 4).
 * - Trạng thái Loading / Empty / Error kèm nút Thử lại, lọc tìm kiếm & modal chi tiết ca thi.
 */

const SHIFT_AXIS_ROWS = {
  "01:00": "Ca 1\n6h30 - 9h00",
  "02:00": "Ca 2\n9h10 - 11h40",
  "03:00": "Ca 3\n12h30 - 15h00",
  "04:00": "Ca 4\n15h10 - 17h40",
};

const WEEKDAY_LABELS_VI = [
  "Chủ nhật",
  "Thứ 2",
  "Thứ 3",
  "Thứ 4",
  "Thứ 5",
  "Thứ 6",
  "Thứ 7",
];

const SHIFT_COMPACT_TIME_RANGES = {
  1: { startSlot: "01:00:00", endSlot: "02:00:00", realTime: "6h30 - 9h00" },
  2: { startSlot: "02:00:00", endSlot: "03:00:00", realTime: "9h10 - 11h40" },
  3: { startSlot: "03:00:00", endSlot: "04:00:00", realTime: "12h30 - 15h00" },
  4: { startSlot: "04:00:00", endSlot: "05:00:00", realTime: "15h10 - 17h40" },
};

const SHIFT_COLOR_PALETTE = {
  1: {
    label: "Ca 1: 6h30 - 9h00",
    subLabel: "Buổi sáng (Màu 1)",
    backgroundColor: "#eff6ff",
    borderColor: "#93c5fd",
    textColor: "#1e3a8a",
    cellBgClass: "bg-blue-50/50 space-y-1.5",
    titleClass: "font-bold text-blue-900",
    badgeClass: "px-3 py-1 rounded-full font-semibold bg-blue-100 text-blue-900",
    badgeText: "Ca 1: 6h30 - 9h00 (Màu #1)",
  },
  2: {
    label: "Ca 2: 9h10 - 11h40",
    subLabel: "Buổi sáng (Màu 2)",
    backgroundColor: "#ecfdf5",
    borderColor: "#6ee7b7",
    textColor: "#064e3b",
    cellBgClass: "bg-emerald-50/50 space-y-1.5",
    titleClass: "font-bold text-emerald-900",
    badgeClass: "px-3 py-1 rounded-full font-semibold bg-emerald-100 text-emerald-900",
    badgeText: "Ca 2: 9h10 - 11h40 (Màu #2)",
  },
  3: {
    label: "Ca 3: 12h30 - 15h00",
    subLabel: "Buổi chiều (Màu 3)",
    backgroundColor: "#fffbeb",
    borderColor: "#fcd34d",
    textColor: "#78350f",
    cellBgClass: "bg-amber-50/50 space-y-1.5",
    titleClass: "font-bold text-amber-900",
    badgeClass: "px-3 py-1 rounded-full font-semibold bg-amber-100 text-amber-900",
    badgeText: "Ca 3: 12h30 - 15h00 (Màu #3)",
  },
  4: {
    label: "Ca 4: 15h10 - 17h40",
    subLabel: "Buổi chiều (Màu 4)",
    backgroundColor: "#f5f3ff",
    borderColor: "#c4b5fd",
    textColor: "#4c1d95",
    cellBgClass: "bg-violet-50/50 space-y-1.5",
    titleClass: "font-bold text-violet-900",
    badgeClass: "px-3 py-1 rounded-full font-semibold bg-violet-100 text-violet-900",
    badgeText: "Ca 4: 15h10 - 17h40 (Màu #4)",
  },
};

const EXAM_STATUS_LABELS_VI = {
  khoi_tao: "Khởi tạo",
  da_xep_lich: "Đã xếp lịch",
  cong_bo: "Đã công bố",
};

const CALENDAR_API_PAGE_LIMIT = 500;

let adminCalendarInstance = null;
let currentCalendarView = "timeGridWeek";
let loadedCalendarEvents = [];
let activeFilteredEvents = [];
let calendarExamsCache = [];
let activeCalendarExamId = null;
let layoutSyncTimerId = null;
let isCalendarLoading = false;
let isCalendarExporting = false;
let isCalendarLoadFailed = false;
let calendarErrorMessage = "";

function formatClockRangeVi(startClock = "", endClock = "") {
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

function parseIsoDateLocal(isoDateStr) {
  const parts = String(isoDateStr || "").split("-").map(Number);
  if (parts.length !== 3 || parts.some((n) => Number.isNaN(n))) return null;
  return new Date(parts[0], parts[1] - 1, parts[2]);
}

function formatDateIsoLocal(dateObj) {
  if (!dateObj || typeof dateObj.getTime !== "function" || Number.isNaN(dateObj.getTime())) {
    return "";
  }
  const yyyy = String(dateObj.getFullYear());
  const mm = String(dateObj.getMonth() + 1).padStart(2, "0");
  const dd = String(dateObj.getDate()).padStart(2, "0");
  return `${yyyy}-${mm}-${dd}`;
}

function formatDateDisplayVi(isoDateStr) {
  const d = parseIsoDateLocal(isoDateStr);
  if (!d) return String(isoDateStr || "");
  const weekday = WEEKDAY_LABELS_VI[d.getDay()] || "";
  const dd = String(d.getDate()).padStart(2, "0");
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const yyyy = String(d.getFullYear());
  return `${weekday}, ${dd}/${mm}/${yyyy}`;
}

function resolveDailyShiftSlot(sttCa, startIso = "") {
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
 * Chuyển đổi danh sách bản ghi chi tiết từ API GET /api/v1/exams/{id}/schedule
 * sang danh sách sự kiện gộp theo (ngay_thi, stt_ca, ma_mon) cho FullCalendar.
 * @param {Array<Record<string, any>>} apiItems
 */
function mapScheduleApiItemsToEvents(apiItems = []) {
  const grouped = new Map();
  (Array.isArray(apiItems) ? apiItems : []).forEach((row) => {
    if (!row || !row.ma_mon || !row.ngay_thi) return;
    const rawSttCa = Number(row.stt_ca) || 1;
    const dailySlot = resolveDailyShiftSlot(rawSttCa, row.gio_bat_dau);
    const groupKey = `${row.ngay_thi}__${rawSttCa}__${row.ma_mon}`;
    const startClock = String(row.gio_bat_dau || "06:30:00").slice(0, 8);
    const endClock = String(row.gio_ket_thuc || "09:00:00").slice(0, 8);
    const clockRangeVi =
      formatClockRangeVi(startClock, endClock) ||
      (SHIFT_COMPACT_TIME_RANGES[dailySlot] && SHIFT_COMPACT_TIME_RANGES[dailySlot].realTime) ||
      "";

    if (!grouped.has(groupKey)) {
      grouped.set(groupKey, {
        id: `evt-${row.ngay_thi}-c${rawSttCa}-${row.ma_mon}`,
        ma_mon: String(row.ma_mon),
        ten_mon: String(row.ten_mon || row.ma_mon),
        stt_ca: dailySlot,
        raw_stt_ca: rawSttCa,
        ngay_thi: String(row.ngay_thi),
        gio_bat_dau: startClock.slice(0, 5),
        gio_ket_thuc: endClock.slice(0, 5),
        start: `${row.ngay_thi}T${startClock}`,
        end: `${row.ngay_thi}T${endClock}`,
        khung_gio_thuc_te: clockRangeVi,
        thoi_luong_phut: Number(row.thoi_luong_phut) || 0,
        thuat_toan: String(row.thuat_toan || ""),
        rooms: [],
        room_details: [],
        buildings: [],
        so_luong_sv: 0,
        ghi_chu: "",
      });
    }
    const entry = grouped.get(groupKey);
    const roomCode = String(row.ma_phong || "").trim();
    const building = String(row.toa_nha || "").trim();
    const roomStudents = Number(row.so_luong_sv) || 0;
    const roomCapacity = Number(row.suc_chua) || 0;
    const roomNote = String(row.ghi_chu || "").trim();

    if (roomCode && !entry.rooms.includes(roomCode)) {
      entry.rooms.push(roomCode);
    }
    if (building && !entry.buildings.includes(building)) {
      entry.buildings.push(building);
    }
    if (roomCode) {
      entry.room_details.push({
        ma_phong: roomCode,
        ten_phong: String(row.ten_phong || roomCode),
        toa_nha: building,
        suc_chua: roomCapacity,
        so_luong_sv: roomStudents,
        ghi_chu: roomNote,
      });
    }
    if (roomNote && !entry.ghi_chu) {
      entry.ghi_chu = roomNote;
    }
    entry.so_luong_sv += roomStudents;
  });

  return Array.from(grouped.values());
}

function syncCalendarSearchSuggestions(eventsList = loadedCalendarEvents) {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const datalist = document.getElementById("calendar-search-suggestions");
  if (!datalist || typeof datalist.replaceChildren !== "function") return;

  const nodes = [];
  const seenCourses = new Set();
  const seenRooms = new Set();

  (eventsList || []).forEach((ev) => {
    if (ev.ma_mon && !seenCourses.has(ev.ma_mon)) {
      seenCourses.add(ev.ma_mon);
      const opt = document.createElement("option");
      opt.value = ev.ma_mon;
      opt.textContent = `${ev.ma_mon} - ${ev.ten_mon || ""}`;
      nodes.push(opt);
    }
    (Array.isArray(ev.rooms) ? ev.rooms : []).forEach((r) => {
      if (r && !seenRooms.has(r)) {
        seenRooms.add(r);
        const opt = document.createElement("option");
        opt.value = r;
        opt.textContent = `Phòng thi ${r}`;
        nodes.push(opt);
      }
    });
  });

  [1, 2, 3, 4].forEach((slot) => {
    const opt = document.createElement("option");
    opt.value = `Ca ${slot}`;
    opt.textContent = SHIFT_COLOR_PALETTE[slot].label;
    nodes.push(opt);
  });

  datalist.replaceChildren(...nodes);
}

function updateCalendarEmptyNotice(eventsList = activeFilteredEvents, customMessage = "") {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const notice = document.getElementById("calendar-empty-notice");
  if (!notice || !notice.classList) return;
  const isEmpty = !Array.isArray(eventsList) || eventsList.length === 0;
  if (customMessage) {
    notice.textContent = customMessage;
  } else if (isEmpty) {
    notice.textContent =
      loadedCalendarEvents.length === 0
        ? "Chưa có lịch thi được lưu cho kỳ thi hiện tại. Hãy chạy xếp lịch tự động để hiển thị các ca thi lên bảng lịch."
        : "Không tìm thấy ca thi nào khớp với từ khóa tìm kiếm.";
  }
  notice.classList.toggle("hidden", !isEmpty);
}

/**
 * Nạp danh sách sự kiện lịch thi vào state trung tâm và cập nhật bảng FullCalendar.
 * @param {Array<Record<string, any>>} eventsList
 * @param {string} emptyMessage
 */
function setCalendarEvents(eventsList = [], emptyMessage = "") {
  loadedCalendarEvents = Array.isArray(eventsList) ? [...eventsList] : [];
  syncCalendarSearchSuggestions(loadedCalendarEvents);
  const filtered = filterCalendarEvents();
  if (emptyMessage) {
    updateCalendarEmptyNotice(filtered, emptyMessage);
  }
  updateCalendarExportButtons();
  return filtered;
}

/**
 * Tự động thu nhỏ các cột ngày không có môn thi (76px) để nhường không gian cho các cột ngày có môn thi.
 * Hoạt động đồng nhất trên cả bảng Tuần (timeGridWeek) và bảng Tháng (dayGridMonth).
 * @param {Array<Record<string, any>>} eventsList
 */
function adjustCalendarColumnWidths(eventsList = activeFilteredEvents) {
  const calendarEl = document.getElementById("admin-fullcalendar");
  if (!calendarEl || typeof calendarEl.querySelectorAll !== "function") return null;

  const headerCells = Array.from(calendarEl.querySelectorAll(".fc-col-header-cell"));
  if (headerCells.length === 0) return null;

  const numCols = headerCells.length;
  const datesWithExams = new Set(
    (eventsList || []).map((ev) => String(ev.ngay_thi || String(ev.start || "").slice(0, 10)))
  );

  const isMonthView = currentCalendarView === "dayGridMonth";
  const colHasExam = new Array(numCols).fill(false);

  if (isMonthView) {
    // Ở bảng Tháng, quét toàn bộ các hàng tuần trong .fc-daygrid-body theo chỉ số cột (0..numCols-1)
    const weekRows = Array.from(calendarEl.querySelectorAll(".fc-daygrid-body tbody tr"));
    weekRows.forEach((row) => {
      const cells = Array.from(row.querySelectorAll("td[data-date]"));
      let rowHasExam = false;
      cells.forEach((cell, idx) => {
        if (idx >= numCols) return;
        const dateStr = cell.getAttribute("data-date");
        if (dateStr && datesWithExams.has(dateStr)) {
          colHasExam[idx] = true;
          rowHasExam = true;
        }
      });
      if (row.classList) {
        row.classList.toggle("is-empty-week-row", !rowHasExam);
      }
    });
  } else {
    headerCells.forEach((cell, idx) => {
      const dateStr = cell.getAttribute("data-date");
      if (dateStr && datesWithExams.has(dateStr)) {
        colHasExam[idx] = true;
      }
    });
  }

  const activeCount = colHasExam.filter(Boolean).length;
  const emptyCount = numCols - activeCount;
  const shouldAdjust = activeCount > 0 && emptyCount > 0;
  const emptyWidthCss = "92px";
  const activeWidthCss = shouldAdjust
    ? `calc((100% - ${emptyCount * 92}px) / ${activeCount})`
    : "";

  const widthForCol = (idx) => (shouldAdjust ? (colHasExam[idx] ? activeWidthCss : emptyWidthCss) : "");

  // 1. Áp dụng độ rộng cho hàng tiêu đề Thứ (.fc-col-header-cell)
  headerCells.forEach((cell, idx) => {
    if (cell.style) cell.style.width = widthForCol(idx);
    if (cell.classList) {
      cell.classList.toggle("is-empty-day-col", shouldAdjust && !colHasExam[idx]);
      cell.classList.toggle("is-active-day-col", shouldAdjust && colHasExam[idx]);
    }
  });

  // 2. Áp dụng độ rộng cho các bảng thân lịch (cả Tuần lẫn Tháng) và đồng bộ <colgroup>
  const bodyTables = Array.from(
    calendarEl.querySelectorAll(
      ".fc-col-header, .fc-timegrid-cols table, .fc-daygrid-body table"
    )
  );
  bodyTables.forEach((tbl) => {
    if (!tbl || typeof tbl.querySelectorAll !== "function") return;
    const cols = Array.from(tbl.querySelectorAll("colgroup col"));
    if (cols.length >= numCols) {
      const offset = cols.length - numCols;
      for (let idx = 0; idx < numCols; idx += 1) {
        const colEl = cols[offset + idx];
        if (colEl && colEl.style) colEl.style.width = widthForCol(idx);
      }
    }

    const rows = Array.from(tbl.querySelectorAll("tbody tr"));
    rows.forEach((row) => {
      const cells = Array.from(row.querySelectorAll("td[data-date]"));
      if (cells.length === numCols) {
        cells.forEach((cell, idx) => {
          if (cell.style) cell.style.width = widthForCol(idx);
          if (cell.classList) {
            cell.classList.toggle("is-empty-day-col", shouldAdjust && !colHasExam[idx]);
            cell.classList.toggle("is-active-day-col", shouldAdjust && colHasExam[idx]);
          }
        });
      }
    });
  });

  return {
    numCols,
    activeCount,
    emptyCount,
    collapsed: shouldAdjust,
  };
}

/**
 * Gọi đồng bộ độ rộng cột ngay lập tức và sau nhịp render tiếp theo của trình duyệt.
 * Hủy lịch đồng bộ cũ trước khi đặt lịch mới để tránh race condition khi gõ tìm kiếm nhanh.
 */
function scheduleCalendarLayoutSync(eventsList = activeFilteredEvents) {
  const runSync = () => {
    if (adminCalendarInstance && typeof adminCalendarInstance.updateSize === "function") {
      adminCalendarInstance.updateSize();
    }
    adjustCalendarColumnWidths(activeFilteredEvents);
  };

  runSync();
  if (typeof setTimeout === "function") {
    if (layoutSyncTimerId !== null && typeof clearTimeout === "function") {
      clearTimeout(layoutSyncTimerId);
    }
    layoutSyncTimerId = setTimeout(() => {
      layoutSyncTimerId = null;
      runSync();
      if (typeof requestAnimationFrame === "function") {
        requestAnimationFrame(() => {
          runSync();
        });
      }
    }, 60);
  }
}

/**
 * Định dạng nhãn trục giờ của FullCalendar theo 4 hàng Ca thi cố định (Ca 1..Ca 4, xuống dòng giờ thi).
 * Dùng duck-typing getTime() thay vì instanceof Date để hoạt động an toàn cross-realm.
 * @param {Date} dateObj
 * @param {string} mode
 */
function formatSlotLabelByMode(dateObj, mode = "shift") {
  if (!dateObj || typeof dateObj.getTime !== "function" || Number.isNaN(dateObj.getTime())) {
    return "";
  }
  const hh = String(dateObj.getHours()).padStart(2, "0");
  const mm = String(dateObj.getMinutes()).padStart(2, "0");
  const key = `${hh}:${mm}`;

  if (mode === "shift") {
    if (SHIFT_AXIS_ROWS[key]) {
      return SHIFT_AXIS_ROWS[key];
    }
    const realHourToShiftMap = {
      "06:30": "Ca 1\n6h30 - 9h00",
      "07:30": "Ca 1\n6h30 - 9h00",
      "09:10": "Ca 2\n9h10 - 11h40",
      "09:30": "Ca 2\n9h10 - 11h40",
      "12:30": "Ca 3\n12h30 - 15h00",
      "13:30": "Ca 3\n12h30 - 15h00",
      "15:10": "Ca 4\n15h10 - 17h40",
      "15:30": "Ca 4\n15h10 - 17h40",
    };
    return realHourToShiftMap[key] || "";
  }
  return mm === "00" ? `${hh}:00` : "";
}

/**
 * Render DOM 2 dòng căn giữa cho trục dọc Ca thi (Dòng 1: Ca X, Dòng 2: giờ thi).
 * @param {Record<string, any>} arg
 */
function renderShiftSlotLabelContent(arg) {
  const rawLabel = formatSlotLabelByMode(arg && arg.date, "shift");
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

/**
 * Trả về cặp { weekday, fullDate } theo chuẩn Tiếng Việt (Thứ 2 .. Thứ 7, dd/mm/yyyy).
 * @param {Date} dateObj
 */
function formatDayHeaderParts(dateObj) {
  if (!dateObj || typeof dateObj.getTime !== "function" || Number.isNaN(dateObj.getTime())) {
    return { weekday: "", fullDate: "" };
  }
  const weekday = WEEKDAY_LABELS_VI[dateObj.getDay()] || "";
  const dd = String(dateObj.getDate()).padStart(2, "0");
  const mm = String(dateObj.getMonth() + 1).padStart(2, "0");
  const yyyy = String(dateObj.getFullYear());
  return { weekday, fullDate: `${dd}/${mm}/${yyyy}` };
}

/**
 * Render DOM tiêu đề cột ngày: ở chế độ xem Tuần hiển thị 2 dòng (Thứ X xuống dòng dd/mm/yyyy),
 * ở chế độ xem Tháng hiển thị tên Thứ căn giữa.
 * @param {Record<string, any>} arg
 */
function renderDayHeaderContent(arg) {
  const dateObj = arg && arg.date;
  const viewType = (arg && arg.view && arg.view.type) || currentCalendarView;
  const { weekday, fullDate } = formatDayHeaderParts(dateObj);
  if (!weekday) return "";

  if (typeof document === "undefined" || typeof document.createElement !== "function") {
    return viewType === "dayGridMonth" ? weekday : `${weekday}\n${fullDate}`;
  }

  const wrapper = document.createElement("div");
  wrapper.className = "flex flex-col items-center justify-center text-center leading-tight";

  const dayEl = document.createElement("span");
  dayEl.className = "font-bold";
  dayEl.textContent = weekday;
  wrapper.appendChild(dayEl);

  if (viewType !== "dayGridMonth" && fullDate) {
    const dateEl = document.createElement("span");
    dateEl.className = "text-[11px] font-medium tabular-nums mt-0.5 opacity-90";
    dateEl.textContent = fullDate;
    wrapper.appendChild(dateEl);
  }

  return { domNodes: [wrapper] };
}

/**
 * Cộng thêm số phút vào chuỗi thời gian "HH:MM:SS".
 * @param {string} timeStr
 * @param {number} minutesToAdd
 */
function addMinutesToTimeString(timeStr, minutesToAdd) {
  const parts = String(timeStr || "00:00:00").split(":").map(Number);
  const totalMinutes = (parts[0] || 0) * 60 + (parts[1] || 0) + Math.round(minutesToAdd);
  const hh = String(Math.floor(totalMinutes / 60)).padStart(2, "0");
  const mm = String(totalMinutes % 60).padStart(2, "0");
  return `${hh}:${mm}:00`;
}

/**
 * Tính số lượng môn thi tối đa trong cùng một ô (Ngày × Ca) để đồng bộ kích thước mọi thẻ môn thi bằng nhau
 * và tự động giãn chiều cao hàng Ca mà không bị nhồi nhét.
 * @param {Array<Record<string, any>>} rawEvents
 */
function getMaxCoursesPerShiftSlot(rawEvents = loadedCalendarEvents) {
  const counts = {};
  let maxInOneSlot = 1;
  (rawEvents || []).forEach((item) => {
    const key = `${item.ngay_thi}_ca_${item.stt_ca}`;
    counts[key] = (counts[key] || 0) + 1;
    if (counts[key] > maxInOneSlot) {
      maxInOneSlot = counts[key];
    }
  });
  return Math.max(2, maxInOneSlot);
}

/**
 * Cập nhật chiều cao hàng Ca (--https-shift-row-height) tỉ lệ thuận với số môn tối đa trong 1 ca
 * để mỗi thẻ môn thi luôn giữ kích thước cố định nhỏ gọn (~4.5rem / thẻ) bằng nhau.
 * @param {Array<Record<string, any>>} rawEvents
 */
function syncUniformShiftRowHeight(rawEvents = activeFilteredEvents) {
  const calendarEl = document.getElementById("admin-fullcalendar");
  const uniformCapacity = getMaxCoursesPerShiftSlot(rawEvents);
  const rowHeightRem = (uniformCapacity * 6.25).toFixed(2);
  if (calendarEl && calendarEl.style && typeof calendarEl.style.setProperty === "function") {
    calendarEl.style.setProperty("--https-shift-row-height", `${rowHeightRem}rem`);
  }
  return uniformCapacity;
}

/**
 * Chuyển đổi danh sách ca thi thành định dạng Event Object chuẩn của FullCalendar.
 * Ở chế độ "shift", mọi môn thi (dù ngày đó có 1 môn hay nhiều môn) đều chiếm đúng 1 đơn vị chiều cao
 * chuẩn bằng nhau (60 / uniformCapacity phút), giúp tất cả các ô môn thi to bằng nhau 100% và không bị nhồi nhét.
 * @param {Array<Record<string, any>>} rawEvents
 * @param {string} mode
 */
function buildFullCalendarEvents(rawEvents = loadedCalendarEvents, mode = "shift") {
  const groupIndices = {};
  const uniformCapacity = syncUniformShiftRowHeight(rawEvents);

  return rawEvents.map((item) => {
    const palette = SHIFT_COLOR_PALETTE[item.stt_ca] || SHIFT_COLOR_PALETTE[1];
    const compactSlot = SHIFT_COMPACT_TIME_RANGES[item.stt_ca] || SHIFT_COMPACT_TIME_RANGES[1];
    const roomText = Array.isArray(item.rooms) ? item.rooms.join(", ") : String(item.rooms || "");

    const key = `${item.ngay_thi}_ca_${item.stt_ca}`;
    const indexInSlot = groupIndices[key] || 0;
    groupIndices[key] = indexInSlot + 1;

    let eventStart = item.start;
    let eventEnd = item.end;

    if (mode === "shift") {
      const slotMinutes = 60;
      const uniformSliceMinutes = slotMinutes / uniformCapacity;
      const startTime = addMinutesToTimeString(
        compactSlot.startSlot,
        indexInSlot * uniformSliceMinutes
      );
      const endTime = addMinutesToTimeString(
        compactSlot.startSlot,
        (indexInSlot + 1) * uniformSliceMinutes
      );
      eventStart = `${item.ngay_thi}T${startTime}`;
      eventEnd = `${item.ngay_thi}T${endTime}`;
    }

    return {
      id: item.id,
      title: `${item.ma_mon} - ${item.ten_mon} (${roomText})`,
      start: eventStart,
      end: eventEnd,
      backgroundColor: palette.backgroundColor,
      borderColor: palette.borderColor,
      textColor: palette.textColor,
      extendedProps: {
        ma_mon: item.ma_mon,
        ten_mon: item.ten_mon,
        stt_ca: item.stt_ca,
        raw_stt_ca: item.raw_stt_ca || item.stt_ca,
        khung_gio_ca: item.khung_gio_thuc_te || compactSlot.realTime,
        ngay_thi: item.ngay_thi,
        rooms: item.rooms,
        room_details: Array.isArray(item.room_details) ? item.room_details : [],
        buildings: Array.isArray(item.buildings) ? item.buildings : [],
        so_luong_sv: item.so_luong_sv,
        thoi_luong_phut: item.thoi_luong_phut || 0,
        thuat_toan: item.thuat_toan || "",
        ghi_chu: item.ghi_chu || "",
        deg: item.deg,
      },
    };
  });
}

/**
 * Tạo nội dung hiển thị bên trong mỗi thẻ sự kiện của FullCalendar bằng DOM API an toàn.
 * Bố cục theo hàng ngang gọn gàng: Mã môn - Tên môn + Phòng thi & Sĩ số.
 * @param {Record<string, any>} arg
 */
function renderCustomEventContent(arg) {
  if (typeof document === "undefined" || typeof document.createElement !== "function") {
    return null;
  }
  const props = (arg && arg.event && arg.event.extendedProps) || {};
  const roomText = Array.isArray(props.rooms) ? props.rooms.join(", ") : String(props.rooms || "");

  const wrapper = document.createElement("div");
  wrapper.className =
    "flex flex-col justify-center h-full px-1 py-0.5 leading-snug whitespace-normal break-words";

  const tdCourseName = document.createElement("div");
  tdCourseName.className = "font-bold text-xs whitespace-normal break-words";
  tdCourseName.textContent = props.ma_mon
    ? `${props.ma_mon} - ${props.ten_mon}`
    : (arg.event && arg.event.title) || "";

  const shiftText = props.khung_gio_ca
    ? `Ca ${props.stt_ca}: ${props.khung_gio_ca}`
    : props.stt_ca
      ? `Ca ${props.stt_ca}`
      : "";

  wrapper.appendChild(tdCourseName);

  if (shiftText) {
    const shiftEl = document.createElement("div");
    shiftEl.className = "text-[11px] opacity-90 whitespace-normal break-words mt-0.5";
    shiftEl.textContent = shiftText;
    wrapper.appendChild(shiftEl);
  }

  if (roomText) {
    const roomEl = document.createElement("div");
    roomEl.className = "text-[11px] opacity-90 whitespace-normal break-words mt-0.5";
    roomEl.textContent = `Phòng: ${roomText} (${props.so_luong_sv || 0} SV)`;
    wrapper.appendChild(roomEl);
  }

  return { domNodes: [wrapper] };
}

/**
 * Trả về cấu hình khởi tạo FullCalendar với chế độ xem Tuần (timeGridWeek), Ngày (timeGridDay) & Tháng (dayGridMonth)
 * cùng 4 hàng Ca thi cố định (Ca 1: 6h30-9h00, Ca 2: 9h10-11h40, Ca 3: 12h30-15h00, Ca 4: 15h10-17h40).
 * @param {string} initialView
 */
function normalizeCalendarViewName(viewName) {
  if (viewName === "dayGridMonth") return "dayGridMonth";
  if (viewName === "timeGridDay") return "timeGridDay";
  return "timeGridWeek";
}

function getCalendarViewConfig(initialView = "timeGridWeek") {
  const safeView = normalizeCalendarViewName(initialView);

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
    slotLabelContent: (arg) => renderShiftSlotLabelContent(arg),
    dayHeaderContent: (arg) => renderDayHeaderContent(arg),
    eventDisplay: "block",
    eventContent: (arg) => renderCustomEventContent(arg),
    eventClick: (info) => {
      if (info && info.event) {
        openCalendarEventModal(info.event);
      }
    },
    datesSet: () => {
      scheduleCalendarLayoutSync(activeFilteredEvents);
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
    events: buildFullCalendarEvents(loadedCalendarEvents, "shift"),
  };
}

/**
 * Đồng bộ trạng thái nút Tuần / Ngày / Tháng và khung chọn Tuần / Ngày / Tháng.
 * @param {string} viewName
 */
function updateCalendarViewButtons(viewName) {
  const safeView = normalizeCalendarViewName(viewName);
  const weekBtn = document.getElementById("btn-view-week");
  const dayBtn = document.getElementById("btn-view-day");
  const monthBtn = document.getElementById("btn-view-month");
  const weekSelectGroup = document.getElementById("calendar-week-select-group");
  const daySelectGroup = document.getElementById("calendar-day-select-group");
  const monthSelectGroup = document.getElementById("calendar-month-select-group");
  const fcContainer = document.getElementById("admin-fullcalendar");

  const isWeek = safeView === "timeGridWeek";
  const isDay = safeView === "timeGridDay";
  const isMonth = safeView === "dayGridMonth";

  if (weekSelectGroup && weekSelectGroup.classList) {
    weekSelectGroup.classList.toggle("hidden", !isWeek);
  }
  if (daySelectGroup && daySelectGroup.classList) {
    daySelectGroup.classList.toggle("hidden", !isDay);
  }
  if (monthSelectGroup && monthSelectGroup.classList) {
    monthSelectGroup.classList.toggle("hidden", !isMonth);
  }

  const activeBtnClass =
    "px-3 py-1.5 rounded-lg text-xs font-semibold bg-slate-900 text-white transition cursor-pointer";
  const inactiveBtnClass =
    "px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-100 text-slate-700 hover:text-slate-900 transition cursor-pointer";

  if (weekBtn) {
    weekBtn.className = isWeek ? activeBtnClass : inactiveBtnClass;
    weekBtn.setAttribute("aria-pressed", isWeek ? "true" : "false");
  }
  if (dayBtn) {
    dayBtn.className = isDay ? activeBtnClass : inactiveBtnClass;
    dayBtn.setAttribute("aria-pressed", isDay ? "true" : "false");
  }
  if (monthBtn) {
    monthBtn.className = isMonth ? activeBtnClass : inactiveBtnClass;
    monthBtn.setAttribute("aria-pressed", isMonth ? "true" : "false");
  }

  if (fcContainer && fcContainer.classList) {
    fcContainer.classList.add("is-shift-axis");
  }
}

/**
 * Chuyển đổi chế độ hiển thị của FullCalendar giữa Tuần (timeGridWeek), Ngày (timeGridDay) và Tháng (dayGridMonth).
 * @param {string} viewName
 */
function switchCalendarView(viewName) {
  const targetView = normalizeCalendarViewName(viewName);
  currentCalendarView = targetView;

  if (adminCalendarInstance && typeof adminCalendarInstance.changeView === "function") {
    adminCalendarInstance.changeView(targetView);
  }
  if (targetView === "timeGridDay") {
    const daySelect = document.getElementById("calendar-select-day");
    if (
      daySelect &&
      daySelect.value &&
      adminCalendarInstance &&
      typeof adminCalendarInstance.gotoDate === "function"
    ) {
      adminCalendarInstance.gotoDate(daySelect.value);
    }
  }
  updateCalendarViewButtons(targetView);
  scheduleCalendarLayoutSync(activeFilteredEvents);
  return targetView;
}

/**
 * Xử lý khi người dùng chọn Năm học, Học kỳ, Tuần, Ngày hoặc Tháng từ các ô dropdown điều hướng.
 * @param {string} changedField ('year' | 'semester' | 'week' | 'day' | 'month')
 */
function handleAcademicPeriodChange(changedField = "week") {
  const yearSelect = document.getElementById("calendar-select-year");
  const semesterSelect = document.getElementById("calendar-select-semester");
  const weekSelect = document.getElementById("calendar-select-week");
  const daySelect = document.getElementById("calendar-select-day");
  const monthSelect = document.getElementById("calendar-select-month");

  const yearVal = yearSelect ? yearSelect.value : "2026-2027";
  const semesterVal = semesterSelect ? semesterSelect.value : "HK1";
  const isMonthView = currentCalendarView === "dayGridMonth";
  const isDayView = currentCalendarView === "timeGridDay";

  if (changedField === "semester") {
    if (semesterVal === "HK2") {
      if (weekSelect) weekSelect.value = "2027-01-18";
      if (monthSelect) monthSelect.value = "2027-01-01";
    } else if (semesterVal === "HK3") {
      if (monthSelect) monthSelect.value = "2027-05-01";
    } else {
      if (weekSelect) weekSelect.value = "2026-12-15";
      if (monthSelect) monthSelect.value = "2026-12-15";
    }
  }

  let targetDate = "2026-12-15";
  if (changedField === "day" || (changedField !== "week" && changedField !== "month" && isDayView)) {
    targetDate = daySelect && daySelect.value ? daySelect.value : "2026-12-15";
  } else if (changedField === "month" || isMonthView) {
    targetDate = monthSelect && monthSelect.value ? monthSelect.value : "2026-12-15";
  } else {
    targetDate = weekSelect && weekSelect.value ? weekSelect.value : "2026-12-15";
  }

  if (adminCalendarInstance && typeof adminCalendarInstance.gotoDate === "function") {
    adminCalendarInstance.gotoDate(targetDate);
  }

  updateCalendarViewButtons(currentCalendarView);

  return {
    year: yearVal,
    semester: semesterVal,
    weekDate: targetDate,
  };
}

/**
 * Điền nhanh từ khóa gợi ý vào ô tìm kiếm và lọc sự kiện trên FullCalendar.
 * @param {string} keyword
 */
function applyCalendarSearchKeyword(keyword) {
  const searchInput = document.getElementById("calendar-search-input");
  if (searchInput) {
    searchInput.value = String(keyword || "").trim();
  }
  return filterCalendarEvents();
}

/**
 * Tìm kiếm và lọc danh sách sự kiện trên FullCalendar
 * theo từ khóa (mã môn, tên môn, phòng thi, tòa nhà, ca thi).
 */
function filterCalendarEvents() {
  const searchInput = document.getElementById("calendar-search-input");
  const queryRaw = searchInput ? String(searchInput.value || "").trim() : "";
  const query = queryRaw.toLowerCase();

  const filtered = loadedCalendarEvents.filter((item) => {
    if (!query) return true;
    const palette = SHIFT_COLOR_PALETTE[item.stt_ca] || SHIFT_COLOR_PALETTE[1];
    const roomStr = Array.isArray(item.rooms) ? item.rooms.join(" ") : String(item.rooms || "");
    const buildingStr = Array.isArray(item.buildings) ? item.buildings.join(" ") : "";
    const shiftStr = `ca ${item.stt_ca} ${palette.label}`;
    const searchableText =
      `${item.ma_mon} ${item.ten_mon} ${roomStr} ${buildingStr} ${shiftStr}`.toLowerCase();

    return searchableText.includes(query);
  });

  activeFilteredEvents = filtered;

  if (adminCalendarInstance && typeof adminCalendarInstance.removeAllEvents === "function") {
    const fcEvents = buildFullCalendarEvents(filtered, "shift");
    const applyEvents = () => {
      adminCalendarInstance.removeAllEvents();
      fcEvents.forEach((ev) => adminCalendarInstance.addEvent(ev));
    };
    if (typeof adminCalendarInstance.batchRendering === "function") {
      adminCalendarInstance.batchRendering(applyEvents);
    } else {
      applyEvents();
    }
    if (typeof adminCalendarInstance.render === "function") {
      adminCalendarInstance.render();
    }
  }

  updateCalendarEmptyNotice(filtered);
  scheduleCalendarLayoutSync(filtered);
  renderCalendarPrintSheet(filtered);
  return filtered;
}

function formatPrintIsoDateVi(isoStr) {
  const s = String(isoStr || "").slice(0, 10);
  const parts = s.split("-");
  if (parts.length !== 3) return s || "--";
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

/**
 * Kết xuất bảng bản in PDF / giấy chuẩn A4 ngang (Times New Roman, 0 chồng đè chữ, thuần DOM API).
 * @param {Array<Record<string, any>>} eventsList
 */
function renderCalendarPrintSheet(eventsList = activeFilteredEvents) {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const tbody = document.getElementById("calendar-print-tbody");
  const subtitleEl = document.getElementById("calendar-print-subtitle");
  if (!tbody) return;

  const activeExam = Array.isArray(calendarExamsCache)
    ? calendarExamsCache.find((ex) => ex && String(ex.id) === String(activeCalendarExamId))
    : null;
  let examText =
    activeExam && (activeExam.ten_ky_thi || activeExam.ma_ky_thi)
      ? String(activeExam.ten_ky_thi || activeExam.ma_ky_thi).trim()
      : "";
  if (!examText) {
    const examSelect = document.getElementById("calendar-select-exam");
    const rawOptText =
      examSelect &&
      examSelect.selectedOptions &&
      examSelect.selectedOptions[0] &&
      examSelect.selectedOptions[0].textContent
        ? examSelect.selectedOptions[0].textContent.trim()
        : "";
    examText = rawOptText
      .replace(/^[A-Za-z0-9_-]+\s*-\s*/, "")
      .replace(/\s*\((?:Đã công bố|Đã xếp lịch|Khởi tạo)\)\s*$/i, "")
      .trim();
  }
  if (!examText) {
    examText = "Kỳ thi hiện tại";
  }

  const list = Array.isArray(eventsList) ? [...eventsList] : [];
  list.sort((a, b) => {
    const da = String(a.ngay_thi || "");
    const db = String(b.ngay_thi || "");
    if (da !== db) return da.localeCompare(db);
    const ca = Number(a.stt_ca || 0) - Number(b.stt_ca || 0);
    if (ca !== 0) return ca;
    return String(a.ma_mon || "").localeCompare(String(b.ma_mon || ""));
  });

  if (subtitleEl) {
    subtitleEl.textContent = examText;
  }

  while (tbody.firstChild) {
    tbody.removeChild(tbody.firstChild);
  }

  if (list.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 8;
    td.className = "col-center";
    td.textContent = "Chưa có dữ liệu lịch thi để in.";
    tr.appendChild(td);
    tbody.appendChild(tr);
    return;
  }

  list.forEach((item, idx) => {
    const tr = document.createElement("tr");
    const palette = SHIFT_COLOR_PALETTE[item.stt_ca] || SHIFT_COLOR_PALETTE[1];
    const startClock = String(item.gio_bat_dau || "").slice(0, 5);
    const endClock = String(item.gio_ket_thuc || "").slice(0, 5);
    const timeText =
      startClock && endClock ? `${startClock} - ${endClock}` : palette.timeRange || "--";
    const roomsText = Array.isArray(item.rooms)
      ? item.rooms.join(", ")
      : String(item.ma_phong || item.rooms || "--");

    const cells = [
      { text: String(idx + 1), cls: "col-center" },
      { text: formatPrintIsoDateVi(item.ngay_thi), cls: "col-center" },
      { text: `Ca ${item.stt_ca || "--"}`, cls: "col-center" },
      { text: timeText, cls: "col-center" },
      { text: String(item.ma_mon || "--"), cls: "col-center" },
      { text: String(item.ten_mon || "--"), cls: "col-left" },
      { text: roomsText || "--", cls: "col-center" },
      { text: String(item.so_luong_sv != null ? item.so_luong_sv : "--"), cls: "col-right" },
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
  window.addEventListener("beforeprint", () => renderCalendarPrintSheet(activeFilteredEvents));
}

/**
 * Đặt lại ô tìm kiếm về trạng thái mặc định.
 */
function resetCalendarFilters() {
  const searchInput = document.getElementById("calendar-search-input");
  if (searchInput) searchInput.value = "";
  return filterCalendarEvents();
}

/**
 * Bật/tắt trạng thái đang tải dữ liệu từ API.
 * @param {boolean} loading
 * @param {string} label
 */
function setCalendarLoadingState(loading, label = "Đang tải lịch thi toàn trường từ máy chủ…") {
  isCalendarLoading = Boolean(loading);
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const banner = document.getElementById("calendar-loading-banner");
  const textEl = document.getElementById("calendar-loading-text");
  const examSelect = document.getElementById("calendar-select-exam");

  if (textEl && label) {
    textEl.textContent = label;
  }
  if (banner && banner.classList) {
    banner.classList.toggle("hidden", !isCalendarLoading);
  }
  if (examSelect) {
    examSelect.disabled = isCalendarLoading;
  }
  updateCalendarExportButtons();
}

/**
 * Hiển thị hoặc ẩn thông báo lỗi API kèm nút Thử lại.
 * @param {string} message
 */
function setCalendarErrorState(message = "") {
  calendarErrorMessage = String(message || "").trim();
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const banner = document.getElementById("calendar-error-banner");
  const msgEl = document.getElementById("calendar-error-message");
  const hasError = Boolean(calendarErrorMessage);

  if (msgEl && hasError) {
    msgEl.textContent = calendarErrorMessage;
  }
  if (banner && banner.classList) {
    banner.classList.toggle("hidden", !hasError);
  }
}

/**
 * Đổ danh sách kỳ thi từ GET /api/v1/ky-thi vào dropdown #calendar-select-exam.
 * @param {Array<Record<string, any>>} exams
 * @param {number|string|null} selectedId
 */
function syncCalendarExamSelect(exams = [], selectedId = null) {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const select = document.getElementById("calendar-select-exam");
  if (!select || typeof select.replaceChildren !== "function") return;

  if (!Array.isArray(exams) || exams.length === 0) {
    const emptyOpt = document.createElement("option");
    emptyOpt.value = "";
    emptyOpt.textContent = "Chưa có kỳ thi";
    select.replaceChildren(emptyOpt);
    select.value = "";
    return;
  }

  const options = exams.map((ex) => {
    const opt = document.createElement("option");
    opt.value = String(ex.id);
    const statusLabel = EXAM_STATUS_LABELS_VI[ex.trang_thai] || ex.trang_thai || "";
    const codePrefix = ex.ma_ky_thi ? `${ex.ma_ky_thi} - ` : "";
    const suffix = statusLabel ? ` (${statusLabel})` : "";
    opt.textContent = `${codePrefix}${ex.ten_ky_thi || `Kỳ thi #${ex.id}`}${suffix}`;
    if (selectedId != null && String(ex.id) === String(selectedId)) {
      opt.selected = true;
    }
    return opt;
  });

  select.replaceChildren(...options);
  if (selectedId != null) {
    select.value = String(selectedId);
  }
}

/**
 * Sinh các tùy chọn Tuần / Ngày / Tháng tương ứng với khoảng ngày của kỳ thi và danh sách sự kiện thật.
 * @param {Record<string, any>|null} exam
 * @param {Array<Record<string, any>>} eventsList
 */
function syncPeriodSelectorsFromExamAndEvents(exam = null, eventsList = []) {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return null;

  const eventDates = Array.from(
    new Set(
      (eventsList || [])
        .map((ev) => String(ev.ngay_thi || "").slice(0, 10))
        .filter((d) => /^\d{4}-\d{2}-\d{2}$/.test(d))
    )
  ).sort();

  const startIso =
    (exam && exam.ngay_bat_dau && String(exam.ngay_bat_dau).slice(0, 10)) ||
    eventDates[0] ||
    "2026-12-15";
  const endIso =
    (exam && exam.ngay_ket_thuc && String(exam.ngay_ket_thuc).slice(0, 10)) ||
    eventDates[eventDates.length - 1] ||
    startIso;

  const startDate = parseIsoDateLocal(startIso);
  const endDate = parseIsoDateLocal(endIso) || startDate;
  if (!startDate || !endDate) return null;

  const allDatesSet = new Set(eventDates);
  const cursor = new Date(startDate.getTime());
  const maxDaysSpan = 62;
  let dayCount = 0;
  while (cursor <= endDate && dayCount < maxDaysSpan) {
    if (cursor.getDay() !== 0) {
      allDatesSet.add(formatDateIsoLocal(cursor));
    }
    cursor.setDate(cursor.getDate() + 1);
    dayCount += 1;
  }
  const sortedDates = Array.from(allDatesSet).sort();
  const focusDate = eventDates[0] || sortedDates[0] || startIso;

  // 1. Cập nhật dropdown Ngày (#calendar-select-day)
  const daySelect = document.getElementById("calendar-select-day");
  if (daySelect && typeof daySelect.replaceChildren === "function" && sortedDates.length > 0) {
    const dayOpts = sortedDates.map((iso) => {
      const opt = document.createElement("option");
      opt.value = iso;
      opt.textContent = formatDateDisplayVi(iso);
      if (iso === focusDate) opt.selected = true;
      return opt;
    });
    daySelect.replaceChildren(...dayOpts);
    daySelect.value = focusDate;
  }

  // 2. Cập nhật dropdown Tuần (#calendar-select-week) theo các tuần Thứ 2 -> Chủ nhật bao phủ kỳ thi
  const weekSelect = document.getElementById("calendar-select-week");
  if (weekSelect && typeof weekSelect.replaceChildren === "function" && sortedDates.length > 0) {
    const weeksMap = new Map();
    sortedDates.forEach((iso) => {
      const d = parseIsoDateLocal(iso);
      if (!d) return;
      const dayOfWeek = d.getDay();
      const diffToMon = dayOfWeek === 0 ? -6 : 1 - dayOfWeek;
      const mon = new Date(d.getFullYear(), d.getMonth(), d.getDate() + diffToMon);
      const sun = new Date(mon.getFullYear(), mon.getMonth(), mon.getDate() + 6);
      const monIso = formatDateIsoLocal(mon);
      if (!weeksMap.has(monIso)) {
        const fmtDdMmYyyy = (dt) =>
          `${String(dt.getDate()).padStart(2, "0")}/${String(dt.getMonth() + 1).padStart(2, "0")}/${dt.getFullYear()}`;
        weeksMap.set(monIso, `${fmtDdMmYyyy(mon)}-${fmtDdMmYyyy(sun)}`);
      }
    });
    const weekEntries = Array.from(weeksMap.entries()).sort((a, b) => a[0].localeCompare(b[0]));
    const focusObj = parseIsoDateLocal(focusDate);
    let focusMonIso = weekEntries[0][0];
    if (focusObj) {
      const diff = focusObj.getDay() === 0 ? -6 : 1 - focusObj.getDay();
      const mon = new Date(focusObj.getFullYear(), focusObj.getMonth(), focusObj.getDate() + diff);
      const candidate = formatDateIsoLocal(mon);
      if (weeksMap.has(candidate)) focusMonIso = candidate;
    }
    const weekOpts = weekEntries.map(([monIso, label]) => {
      const opt = document.createElement("option");
      opt.value = monIso;
      opt.textContent = label;
      if (monIso === focusMonIso) opt.selected = true;
      return opt;
    });
    weekSelect.replaceChildren(...weekOpts);
    weekSelect.value = focusMonIso;
  }

  // 3. Cập nhật dropdown Tháng (#calendar-select-month)
  const monthSelect = document.getElementById("calendar-select-month");
  if (monthSelect && typeof monthSelect.replaceChildren === "function" && sortedDates.length > 0) {
    const monthsMap = new Map();
    sortedDates.forEach((iso) => {
      const yyyy = iso.slice(0, 4);
      const mm = iso.slice(5, 7);
      const key = `${yyyy}-${mm}-01`;
      if (!monthsMap.has(key)) {
        monthsMap.set(key, `Tháng ${mm}/${yyyy}`);
      }
    });
    const monthEntries = Array.from(monthsMap.entries()).sort((a, b) => a[0].localeCompare(b[0]));
    const focusMonthKey = `${focusDate.slice(0, 7)}-01`;
    const selectedMonth = monthsMap.has(focusMonthKey) ? focusMonthKey : monthEntries[0][0];
    const monthOpts = monthEntries.map(([val, label]) => {
      const opt = document.createElement("option");
      opt.value = val;
      opt.textContent = label;
      if (val === selectedMonth) opt.selected = true;
      return opt;
    });
    monthSelect.replaceChildren(...monthOpts);
    monthSelect.value = selectedMonth;
  }

  return focusDate;
}

/**
 * Xử lý khi Admin đổi kỳ thi trên dropdown #calendar-select-exam.
 */
function handleExamSelectionChange() {
  const select = document.getElementById("calendar-select-exam");
  if (!select || !select.value) return Promise.resolve([]);
  return loadCalendarScheduleFromApi(select.value, { skipExamsFetch: true });
}

/**
 * Thử tải lại lịch thi khi gặp lỗi API.
 */
function retryLoadCalendarSchedule() {
  return loadCalendarScheduleFromApi(activeCalendarExamId, { skipExamsFetch: false });
}

/**
 * Mở modal xem chi tiết ca thi khi click vào 1 sự kiện trên FullCalendar.
 * Sử dụng 100% textContent và DOM API an toàn.
 * @param {Record<string, any>} fcEvent
 */
function openCalendarEventModal(fcEvent) {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return false;
  const modal = document.getElementById("calendar-event-modal");
  if (!modal || !fcEvent) return false;

  const props = fcEvent.extendedProps || {};
  const palette = SHIFT_COLOR_PALETTE[props.stt_ca] || SHIFT_COLOR_PALETTE[1];

  const badgeEl = document.getElementById("calendar-modal-shift-badge");
  const titleEl = document.getElementById("calendar-modal-title");
  const dateEl = document.getElementById("calendar-modal-date");
  const timeEl = document.getElementById("calendar-modal-time");
  const studentsEl = document.getElementById("calendar-modal-students");
  const algoEl = document.getElementById("calendar-modal-algorithm");
  const roomsListEl = document.getElementById("calendar-modal-rooms");
  const noteEl = document.getElementById("calendar-modal-note");

  if (badgeEl) {
    badgeEl.className = palette.badgeClass;
    badgeEl.textContent = `Ca ${props.stt_ca || 1} (${props.khung_gio_ca || palette.label})`;
  }
  if (titleEl) {
    titleEl.textContent = props.ma_mon
      ? `${props.ma_mon} - ${props.ten_mon || ""}`
      : String(fcEvent.title || "Chi tiết ca thi");
  }
  if (dateEl) {
    dateEl.textContent = formatDateDisplayVi(props.ngay_thi) || "--";
  }
  if (timeEl) {
    const durationSuffix = props.thoi_luong_phut ? ` (${props.thoi_luong_phut} phút)` : "";
    timeEl.textContent = `${props.khung_gio_ca || "--"}${durationSuffix}`;
  }
  if (studentsEl) {
    studentsEl.textContent = `${Number(props.so_luong_sv) || 0} sinh viên`;
  }
  if (algoEl) {
    algoEl.textContent = props.thuat_toan ? String(props.thuat_toan).toUpperCase() : "Chưa ghi nhận";
  }

  if (roomsListEl && typeof roomsListEl.replaceChildren === "function") {
    const details =
      Array.isArray(props.room_details) && props.room_details.length > 0
        ? props.room_details
        : (Array.isArray(props.rooms) ? props.rooms : []).map((code) => ({
            ma_phong: code,
            ten_phong: code,
            toa_nha: "",
            suc_chua: 0,
            so_luong_sv: 0,
          }));

    const roomNodes = details.map((rm) => {
      const li = document.createElement("li");
      li.className =
        "flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2";
      const left = document.createElement("span");
      left.className = "font-semibold text-slate-900";
      const buildingText = rm.toa_nha ? ` - Tòa ${rm.toa_nha}` : "";
      left.textContent = `${rm.ma_phong}${buildingText}`;

      const right = document.createElement("span");
      right.className = "text-slate-600 tabular-nums";
      right.textContent = rm.suc_chua
        ? `${rm.so_luong_sv || 0} / ${rm.suc_chua} SV`
        : `${rm.so_luong_sv || 0} SV`;

      li.appendChild(left);
      li.appendChild(right);
      return li;
    });
    roomsListEl.replaceChildren(...roomNodes);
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

/**
 * Đóng modal chi tiết ca thi.
 */
function closeCalendarEventModal() {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return false;
  const modal = document.getElementById("calendar-event-modal");
  if (modal && modal.classList) {
    modal.classList.add("hidden");
  }
  return true;
}

function hasAdminSessionForCalendar() {
  if (typeof getCurrentUser === "function") {
    const user = getCurrentUser();
    if (user && user.vai_tro && user.vai_tro !== "admin") {
      return false;
    }
  }
  if (typeof getAccessToken === "function") {
    return Boolean(getAccessToken());
  }
  return false;
}

/**
 * Tải toàn bộ bản ghi lịch thi của 1 kỳ thi (tự động phân trang nếu vượt quá 500 bản ghi).
 * @param {number|string} examId
 */
async function fetchAllExamScheduleItems(examId) {
  const allItems = [];
  let skip = 0;
  let totalItems = null;

  while (totalItems === null || allItems.length < totalItems) {
    const resp = await apiFetch(
      `/exams/${encodeURIComponent(examId)}/schedule?skip=${skip}&limit=${CALENDAR_API_PAGE_LIMIT}`
    );
    const batch = resp && Array.isArray(resp.items) ? resp.items : [];
    totalItems = resp && typeof resp.total_items === "number" ? resp.total_items : batch.length;
    allItems.push(...batch);
    if (batch.length < CALENDAR_API_PAGE_LIMIT || batch.length === 0) {
      break;
    }
    skip += batch.length;
  }

  return allItems;
}

/**
 * Tải danh sách kỳ thi và lịch thi thực tế từ API GET /api/v1/exams/{id}/schedule.
 * @param {number|string|null} preferredExamId
 * @param {{ skipExamsFetch?: boolean }} options
 */
async function loadCalendarScheduleFromApi(preferredExamId = null, options = {}) {
  if (typeof apiFetch !== "function" || !hasAdminSessionForCalendar()) {
    setCalendarLoadingState(false);
    updateCalendarEmptyNotice(activeFilteredEvents);
    return [];
  }

  if (preferredExamId != null) {
    activeCalendarExamId = preferredExamId;
  }

  isCalendarLoadFailed = false;
  setCalendarErrorState("");
  setCalendarLoadingState(true);

  try {
    let exams = calendarExamsCache;
    if (!options.skipExamsFetch || !Array.isArray(exams) || exams.length === 0) {
      exams = await apiFetch("/ky-thi");
      calendarExamsCache = Array.isArray(exams) ? exams : [];
    }

    if (!Array.isArray(exams) || exams.length === 0) {
      activeCalendarExamId = null;
      syncCalendarExamSelect([], null);
      setCalendarEvents([], "Chưa có kỳ thi nào trong cơ sở dữ liệu.");
      return [];
    }

    const chosen =
      (preferredExamId != null
        ? exams.find((ex) => String(ex.id) === String(preferredExamId))
        : null) ||
      exams.find((ex) => ex.trang_thai === "cong_bo" || ex.trang_thai === "da_xep_lich") ||
      exams[0];

    activeCalendarExamId = chosen.id;
    syncCalendarExamSelect(exams, chosen.id);

    const items = await fetchAllExamScheduleItems(chosen.id);
    const mappedEvents = mapScheduleApiItemsToEvents(items);
    syncUniformShiftRowHeight(mappedEvents);
    const focusDate = syncPeriodSelectorsFromExamAndEvents(chosen, mappedEvents) || chosen.ngay_bat_dau;

    if (
      focusDate &&
      adminCalendarInstance &&
      typeof adminCalendarInstance.gotoDate === "function"
    ) {
      adminCalendarInstance.gotoDate(String(focusDate));
    }

    setCalendarEvents(
      mappedEvents,
      mappedEvents.length === 0
        ? `Kỳ thi "${chosen.ten_ky_thi || chosen.ma_ky_thi || chosen.id}" chưa có lịch thi được lưu. Hãy chạy xếp lịch tự động để hiển thị các ca thi lên bảng lịch.`
        : ""
    );
    return mappedEvents;
  } catch (err) {
    isCalendarLoadFailed = true;
    const errMsg =
      (err && err.message) ||
      "Không thể tải lịch thi toàn trường từ máy chủ. Vui lòng kiểm tra kết nối và thử lại.";
    setCalendarErrorState(errMsg);
    return [];
  } finally {
    setCalendarLoadingState(false);
  }
}

function updateCalendarExportButtons(activeFormat = "") {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const canExport =
    Boolean(activeCalendarExamId) &&
    loadedCalendarEvents.length > 0 &&
    !isCalendarLoading &&
    !isCalendarExporting &&
    !isCalendarLoadFailed;
  [
    ["btn-export-calendar-xlsx", "xlsx"],
  ].forEach(([id, fmt]) => {
    const btn = document.getElementById(id);
    if (!btn) return;
    btn.disabled = !canExport;
    if (isCalendarExporting && activeFormat === fmt && typeof btn.setAttribute === "function") {
      btn.setAttribute("aria-busy", "true");
    } else if (!isCalendarExporting && typeof btn.removeAttribute === "function") {
      btn.removeAttribute("aria-busy");
    }
  });
}

function buildCalendarExportQueryParams(format = "xlsx", rawSearch = "") {
  const normalizedFormat = String(format || "xlsx").trim().toLowerCase() === "csv" ? "csv" : "xlsx";
  const params = new URLSearchParams({ format: normalizedFormat });
  const searchQuery = String(rawSearch || "").trim();
  if (!searchQuery) {
    return params;
  }

  // Ô tìm kiếm lịch hỗ trợ từ khóa "Ca 1".."Ca 4" (kể cả gợi ý datalist "Ca 1: 6h30 - 9h00"),
  // trong khi backend /export/lich_thi lọc ca thi bằng tham số stt_ca thay vì q.
  const shiftMatch = searchQuery.match(/^ca\s+([1-9]\d*)(?:\s*:.*)?$/i);
  if (shiftMatch) {
    const shiftNumber = Number(shiftMatch[1]);
    if (Number.isInteger(shiftNumber) && shiftNumber >= 1 && shiftNumber <= 1000) {
      params.set("stt_ca", String(shiftNumber));
      return params;
    }
  }

  params.set("q", searchQuery.slice(0, 100));
  return params;
}

function extractCalendarDownloadFilename(contentDisposition, fallbackName) {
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

function triggerCalendarBlobDownload(blob, filename) {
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
}

const CALENDAR_EXCEL_PREVIEW_MAX_ROWS = 50;
const CALENDAR_EXCEL_HEADERS = [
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
const CALENDAR_EXCEL_ALIGNMENTS = [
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
const CALENDAR_DEFAULT_SHIFT_CLOCKS = {
  1: { start: "06:30", end: "09:00" },
  2: { start: "09:10", end: "11:40" },
  3: { start: "12:30", end: "15:00" },
  4: { start: "15:10", end: "17:40" },
};

function resolveEventClockPair(ev) {
  const rawStart = String((ev && ev.gio_bat_dau) || "").slice(0, 5);
  const rawEnd = String((ev && ev.gio_ket_thuc) || "").slice(0, 5);
  if (rawStart && rawEnd) {
    return { start: rawStart, end: rawEnd };
  }
  const isoStart = String((ev && ev.start) || "");
  const isoEnd = String((ev && ev.end) || "");
  const parsedStart = isoStart.includes("T") ? isoStart.split("T")[1].slice(0, 5) : "";
  const parsedEnd = isoEnd.includes("T") ? isoEnd.split("T")[1].slice(0, 5) : "";
  if (parsedStart && parsedEnd) {
    return { start: parsedStart, end: parsedEnd };
  }
  const slot = Number((ev && ev.stt_ca) || 1);
  return CALENDAR_DEFAULT_SHIFT_CLOCKS[slot] || CALENDAR_DEFAULT_SHIFT_CLOCKS[1];
}

/**
 * Dựng dữ liệu xem trước bảng Excel (.xlsx) 13 cột tách từng phòng thi khớp 100%
 * với endpoint GET /api/v1/exams/{id}/export/lich_thi?format=xlsx ở backend.
 * @param {string} rawSearch
 * @param {Record<string, any>|null} activeExam
 */
function buildCalendarExcelPreviewData(rawSearch = "", activeExam = null) {
  const examCode =
    (activeExam && activeExam.ma_ky_thi) || `EXAM_${activeCalendarExamId || ""}`;
  const examName =
    (activeExam && (activeExam.ten_ky_thi || activeExam.ma_ky_thi)) ||
    `Kỳ thi #${activeCalendarExamId}`;
  const searchQuery = String(rawSearch || "").trim();
  const shiftMatch = searchQuery.match(/^ca\s+([1-9]\d*)(?:\s*:.*)?$/i);
  const filterShiftNum =
    shiftMatch && Number.isInteger(Number(shiftMatch[1])) && Number(shiftMatch[1]) >= 1 && Number(shiftMatch[1]) <= 1000
      ? Number(shiftMatch[1])
      : null;
  const filterKeyword = filterShiftNum === null ? searchQuery.toLowerCase() : "";

  const expandedRows = [];
  (Array.isArray(loadedCalendarEvents) ? loadedCalendarEvents : []).forEach((ev) => {
    if (!ev) return;
    const rawSttCa = Number(ev.raw_stt_ca || ev.stt_ca) || 1;
    const clocks = resolveEventClockPair(ev);
    const ngayThi = String(ev.ngay_thi || "").slice(0, 10);
    const maMon = String(ev.ma_mon || "");
    const tenMon = String(ev.ten_mon || maMon);

    const roomEntries =
      Array.isArray(ev.room_details) && ev.room_details.length > 0
        ? ev.room_details
        : Array.isArray(ev.rooms) && ev.rooms.length > 0
          ? ev.rooms.map((code, idx) => ({
              ma_phong: String(code || ""),
              ten_phong: String(code || ""),
              toa_nha:
                Array.isArray(ev.buildings) && ev.buildings[idx]
                  ? String(ev.buildings[idx])
                  : Array.isArray(ev.buildings) && ev.buildings[0]
                    ? String(ev.buildings[0])
                    : "",
              so_luong_sv: idx === 0 ? Number(ev.so_luong_sv) || 0 : 0,
              ghi_chu: String(ev.ghi_chu || ""),
            }))
          : [
              {
                ma_phong: "",
                ten_phong: "",
                toa_nha: "",
                so_luong_sv: Number(ev.so_luong_sv) || 0,
                ghi_chu: String(ev.ghi_chu || ""),
              },
            ];

    roomEntries.forEach((rm) => {
      const maPhong = String((rm && rm.ma_phong) || "");
      const tenPhong = String((rm && rm.ten_phong) || maPhong);
      const toaNha = String((rm && rm.toa_nha) || "");
      const soLuongSv = Number((rm && rm.so_luong_sv) != null ? rm.so_luong_sv : 0) || 0;
      const ghiChu = String((rm && rm.ghi_chu) || "");

      if (filterShiftNum !== null) {
        if (rawSttCa !== filterShiftNum) return;
      } else if (filterKeyword) {
        const haystack = `${maMon} ${tenMon} ${maPhong} ${tenPhong} ${toaNha}`.toLowerCase();
        if (!haystack.includes(filterKeyword)) return;
      }

      expandedRows.push({
        ngay_thi: ngayThi,
        gio_bat_dau: clocks.start,
        gio_ket_thuc: clocks.end,
        stt_ca: rawSttCa,
        ma_phong: maPhong,
        ten_phong: tenPhong,
        toa_nha: toaNha,
        ma_mon: maMon,
        ten_mon: tenMon,
        so_luong_sv: soLuongSv,
        ghi_chu: ghiChu,
      });
    });
  });

  // Sắp xếp đúng thứ tự backend: (ngay_thi, gio_bat_dau, stt_ca, ma_phong, ma_mon)
  expandedRows.sort((a, b) => {
    if (a.ngay_thi !== b.ngay_thi) return a.ngay_thi.localeCompare(b.ngay_thi);
    if (a.gio_bat_dau !== b.gio_bat_dau) return a.gio_bat_dau.localeCompare(b.gio_bat_dau);
    if (a.stt_ca !== b.stt_ca) return a.stt_ca - b.stt_ca;
    if (a.ma_phong !== b.ma_phong) return a.ma_phong.localeCompare(b.ma_phong);
    return a.ma_mon.localeCompare(b.ma_mon);
  });

  const totalRows = expandedRows.length;
  const totalStudents = expandedRows.reduce((sum, item) => sum + item.so_luong_sv, 0);
  const previewRows = expandedRows
    .slice(0, CALENDAR_EXCEL_PREVIEW_MAX_ROWS)
    .map((item, idx) => [
      idx + 1,
      examCode,
      item.ma_mon,
      item.ten_mon,
      `Ca ${item.stt_ca}`,
      formatPrintIsoDateVi(item.ngay_thi),
      item.gio_bat_dau,
      item.gio_ket_thuc,
      item.ma_phong,
      item.so_luong_sv,
      item.ghi_chu,
    ]);

  return {
    docTitle: "LỊCH THI TOÀN TRƯỜNG",
    subtitle: examName,
    filterLabel: searchQuery,
    headers: CALENDAR_EXCEL_HEADERS,
    alignments: CALENDAR_EXCEL_ALIGNMENTS,
    rows: previewRows,
    totalRows,
    totalStudents,
    maxPreviewRows: CALENDAR_EXCEL_PREVIEW_MAX_ROWS,
    emptyMessage: "Không có dòng dữ liệu nào khớp với bộ lọc hiện tại để xuất Excel.",
  };
}

/**
 * Xuất lịch thi toàn trường định dạng Excel (.xlsx, Times New Roman) hoặc CSV (.csv, UTF-8 BOM) (UC12).
 * @param {"xlsx" | "csv"} format
 */
async function handleExportAdminCalendarSchedule(format = "xlsx") {
  if (
    !activeCalendarExamId ||
    loadedCalendarEvents.length === 0 ||
    isCalendarLoading ||
    isCalendarExporting ||
    isCalendarLoadFailed
  ) {
    return false;
  }

  const normalizedFormat = String(format || "xlsx").trim().toLowerCase() === "csv" ? "csv" : "xlsx";

  if (typeof apiFetch !== "function" || !hasAdminSessionForCalendar()) {
    setCalendarErrorState("Cần đăng nhập tài khoản quản trị viên để xuất lịch thi.");
    return false;
  }

  const searchInput =
    typeof document !== "undefined" && typeof document.getElementById === "function"
      ? document.getElementById("calendar-search-input")
      : null;
  const initialSearchQuery = searchInput ? String(searchInput.value || "").trim() : "";

  if (normalizedFormat === "xlsx" && typeof confirmExcelExportAction === "function") {
    const activeExam = Array.isArray(calendarExamsCache)
      ? calendarExamsCache.find((ex) => ex && String(ex.id) === String(activeCalendarExamId))
      : null;
    const preview = buildCalendarExcelPreviewData(initialSearchQuery, activeExam);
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
    if (
      !activeCalendarExamId ||
      loadedCalendarEvents.length === 0 ||
      isCalendarLoading ||
      isCalendarExporting ||
      isCalendarLoadFailed
    ) {
      return false;
    }
  }

  const searchQuery = searchInput ? String(searchInput.value || "").trim() : "";
  const params = buildCalendarExportQueryParams(normalizedFormat, searchQuery);

  const endpoint = `/exams/${encodeURIComponent(activeCalendarExamId)}/export/lich_thi?${params.toString()}`;

  isCalendarExporting = true;
  updateCalendarExportButtons(normalizedFormat);
  setCalendarErrorState("");

  try {
    const resp = await apiFetch(endpoint, {
      method: "GET",
      parseJson: false,
      headers: { Accept: "*/*" },
    });
    const disposition =
      resp && resp.headers && typeof resp.headers.get === "function"
        ? resp.headers.get("Content-Disposition")
        : "";
    const filename = extractCalendarDownloadFilename(
      disposition,
      `lich_thi_${activeCalendarExamId}_all.${normalizedFormat}`
    );
    const blob = await resp.blob();
    triggerCalendarBlobDownload(blob, filename);
    return true;
  } catch (err) {
    const errMsg =
      (err && err.message) ||
      `Không thể xuất lịch thi định dạng ${normalizedFormat.toUpperCase()} từ máy chủ.`;
    setCalendarErrorState(errMsg);
    return false;
  } finally {
    isCalendarExporting = false;
    updateCalendarExportButtons();
  }
}

/**
 * Khởi tạo FullCalendar trên phần tử #admin-fullcalendar.
 */
function initExamFullCalendar() {
  const calendarEl = document.getElementById("admin-fullcalendar");
  if (!calendarEl) return null;

  updateCalendarViewButtons(currentCalendarView);
  updateCalendarExportButtons();

  const modalEl = document.getElementById("calendar-event-modal");
  if (modalEl && typeof modalEl.addEventListener === "function") {
    modalEl.addEventListener("click", (evt) => {
      if (evt.target === modalEl) {
        closeCalendarEventModal();
      }
    });
  }

  if (!window.FullCalendar || typeof window.FullCalendar.Calendar !== "function") {
    return null;
  }

  const config = getCalendarViewConfig(currentCalendarView);
  adminCalendarInstance = new window.FullCalendar.Calendar(calendarEl, config);
  adminCalendarInstance.render();
  updateCalendarViewButtons(currentCalendarView);
  updateCalendarEmptyNotice(activeFilteredEvents);
  updateCalendarExportButtons();
  scheduleCalendarLayoutSync(activeFilteredEvents);
  loadCalendarScheduleFromApi();
  return adminCalendarInstance;
}

/**
 * Mở hộp thoại In lịch thi / Lưu PDF của trình duyệt (bản in A4 ngang Times New Roman).
 * Tự động đóng modal chi tiết ca thi nếu đang mở và kết xuất bảng bản in mới nhất.
 */
function printAdminCalendarSchedule() {
  if (typeof closeExportExcelConfirmModal === "function") {
    closeExportExcelConfirmModal(false);
  }
  if (typeof closeCalendarEventModal === "function") {
    closeCalendarEventModal();
  }
  renderCalendarPrintSheet(activeFilteredEvents);
  if (adminCalendarInstance && typeof adminCalendarInstance.updateSize === "function") {
    adminCalendarInstance.updateSize();
  }
  if (typeof window !== "undefined" && typeof window.print === "function") {
    window.print();
    return true;
  }
  return false;
}

if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
  window.addEventListener("beforeprint", () => {
    renderCalendarPrintSheet(activeFilteredEvents);
  });
}

document.addEventListener("keydown", (evt) => {
  if (evt && evt.key === "Escape") {
    closeCalendarEventModal();
  }
});

document.addEventListener("DOMContentLoaded", () => {
  initExamFullCalendar();
});
