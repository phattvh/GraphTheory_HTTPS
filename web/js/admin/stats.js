/**
 * Khởi tạo & Điều khiển Giao diện Thống kê KPI & Biểu đồ Chart.js (UC13, UC14 UI — TV4 Ngày 12)
 * File: web/js/admin/stats.js
 * Hỗ trợ:
 * - Nối API GET /api/v1/ky-thi và GET /api/v1/exams/{id}/stats?top_n=5
 * - 4 thẻ KPI tổng quan đồng nhất (Tổng môn |V|, Tổng SV, Số ca tối ưu χ(G), Tỷ lệ lấp đầy phòng TB)
 * - Biểu đồ 1 (Chart.js): Cột so sánh số ca thi DSatur vs Welsh-Powell (UC14)
 * - Biểu đồ 2 (Chart.js): Top 5 môn có bậc xung đột deg(v) cao nhất (Horizontal Bar — UC14)
 * - Biểu đồ 3 (Chart.js): Tỷ lệ lấp đầy phòng thi (%) theo từng Ca thi (UC13)
 * - Biểu đồ 4 (Chart.js): Phân bố số môn thi trong 1 ngày của sinh viên (Doughnut Chart — UC14)
 * - Bảng chi tiết phân bổ từng Ca thi, trạng thái Loading/Error, 100% DOM API an toàn (textContent)
 */

const STATS_EXAM_DATASETS = {
  KTHK1_2026: {
    ma_ky_thi: "KTHK1_2026",
    nam_hoc: "2026 - 2027",
    short_label: "KTHK1_2026 - Thi cuối kỳ HK1",
    ten_ky_thi: "Học kỳ 1 (2026 - 2027)",
    total_courses: 15,
    total_edges: 46,
    total_students: 100,
    total_registrations: 300,
    total_rooms: 10,
    dsatur_shifts: 4,
    welsh_powell_shifts: 5,
    avg_room_utilization_percent: 75.0,
    shifts_breakdown: [
      {
        stt_ca: 1,
        label: "Ca 1",
        khung_gio: "07:30 - 09:00",
        course_count: 4,
        students: 88,
        rooms_used: 3,
        capacity_used: 105,
        utilization_percent: 83.8,
        status: "Tải cao",
      },
      {
        stt_ca: 2,
        label: "Ca 2",
        khung_gio: "09:30 - 11:00",
        course_count: 4,
        students: 82,
        rooms_used: 3,
        capacity_used: 105,
        utilization_percent: 78.1,
        status: "Ổn định",
      },
      {
        stt_ca: 3,
        label: "Ca 3",
        khung_gio: "13:30 - 15:00",
        course_count: 4,
        students: 74,
        rooms_used: 3,
        capacity_used: 100,
        utilization_percent: 74.0,
        status: "Ổn định",
      },
      {
        stt_ca: 4,
        label: "Ca 4",
        khung_gio: "15:30 - 17:00",
        course_count: 3,
        students: 56,
        rooms_used: 2,
        capacity_used: 90,
        utilization_percent: 62.2,
        status: "Thông thoáng",
      },
    ],
    daily_exam_distribution: [
      { label: "1 môn / ngày", students: 62 },
      { label: "2 môn / ngày", students: 31 },
      { label: "3+ môn / ngày", students: 7 },
    ],
    top_degree_courses: [
      { ma_mon: "IT001", ten_mon: "Lý thuyết Đồ thị", degree: 11, so_sv: 145, total_conflict_weight: 94, stt_ca: 1 },
      { ma_mon: "IT002", ten_mon: "Cấu trúc Dữ liệu & Giải thuật", degree: 10, so_sv: 180, total_conflict_weight: 88, stt_ca: 2 },
      { ma_mon: "IT008", ten_mon: "Toán Rời rạc & Tổ hợp", degree: 9, so_sv: 175, total_conflict_weight: 76, stt_ca: 3 },
      { ma_mon: "IT003", ten_mon: "Hệ Quản trị CSDL PostgreSQL", degree: 8, so_sv: 132, total_conflict_weight: 63, stt_ca: 4 },
      { ma_mon: "IT005", ten_mon: "An toàn & Bảo mật Thông tin", degree: 7, so_sv: 95, total_conflict_weight: 51, stt_ca: 1 },
    ],
  },
  KTHK2_2025: {
    ma_ky_thi: "KTHK2_2025",
    nam_hoc: "2025 - 2026",
    short_label: "KTHK2_2025 - Thi cuối kỳ HK2",
    ten_ky_thi: "Học kỳ 2 (2025 - 2026)",
    total_courses: 12,
    total_edges: 34,
    total_students: 85,
    total_registrations: 240,
    total_rooms: 8,
    dsatur_shifts: 4,
    welsh_powell_shifts: 4,
    avg_room_utilization_percent: 71.4,
    shifts_breakdown: [
      {
        stt_ca: 1,
        label: "Ca 1",
        khung_gio: "07:30 - 09:00",
        course_count: 3,
        students: 72,
        rooms_used: 3,
        capacity_used: 95,
        utilization_percent: 75.8,
        status: "Ổn định",
      },
      {
        stt_ca: 2,
        label: "Ca 2",
        khung_gio: "09:30 - 11:00",
        course_count: 3,
        students: 66,
        rooms_used: 2,
        capacity_used: 80,
        utilization_percent: 82.5,
        status: "Tải cao",
      },
      {
        stt_ca: 3,
        label: "Ca 3",
        khung_gio: "13:30 - 15:00",
        course_count: 3,
        students: 58,
        rooms_used: 2,
        capacity_used: 85,
        utilization_percent: 68.2,
        status: "Ổn định",
      },
      {
        stt_ca: 4,
        label: "Ca 4",
        khung_gio: "15:30 - 17:00",
        course_count: 3,
        students: 44,
        rooms_used: 2,
        capacity_used: 75,
        utilization_percent: 58.7,
        status: "Thông thoáng",
      },
    ],
    daily_exam_distribution: [
      { label: "1 môn / ngày", students: 56 },
      { label: "2 môn / ngày", students: 24 },
      { label: "3+ môn / ngày", students: 5 },
    ],
    top_degree_courses: [
      { ma_mon: "MA001", ten_mon: "Giải tích 2", degree: 9, so_sv: 112, total_conflict_weight: 68, stt_ca: 1 },
      { ma_mon: "IT004", ten_mon: "Mạng Máy tính", degree: 8, so_sv: 98, total_conflict_weight: 59, stt_ca: 2 },
      { ma_mon: "IT006", ten_mon: "Hệ điều hành", degree: 7, so_sv: 90, total_conflict_weight: 52, stt_ca: 3 },
      { ma_mon: "IT007", ten_mon: "Lập trình Hướng đối tượng", degree: 6, so_sv: 86, total_conflict_weight: 44, stt_ca: 4 },
      { ma_mon: "IT010", ten_mon: "Trí tuệ Nhân tạo", degree: 5, so_sv: 74, total_conflict_weight: 35, stt_ca: 1 },
    ],
  },
};

const SHIFT_BADGE_CLASSES = {
  1: "px-2.5 py-0.5 rounded-full text-xs font-semibold bg-blue-100 text-blue-800",
  2: "px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800",
  3: "px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-800",
  4: "px-2.5 py-0.5 rounded-full text-xs font-semibold bg-violet-100 text-violet-800",
};

let algoComparisonChartInstance = null;
let topDegreeChartInstance = null;
let shiftUtilizationChartInstance = null;
let dailyExamChartInstance = null;
let activeStatsExamCode = "KTHK1_2026";
let statsExamMetaByCode = {};
let isStatsLoading = false;

function formatNumberVi(value) {
  const num = Number(value || 0);
  return num.toLocaleString("en-US");
}

function getStatsDataset(examCode = activeStatsExamCode) {
  return STATS_EXAM_DATASETS[examCode] || STATS_EXAM_DATASETS.KTHK1_2026;
}

function getUtilizationBarColor(percent) {
  const val = Number(percent || 0);
  if (val >= 95) return { bg: "rgba(220, 38, 38, 0.85)", border: "#b91c1c" };
  if (val >= 80) return { bg: "rgba(217, 119, 6, 0.85)", border: "#b45309" };
  return { bg: "rgba(37, 99, 235, 0.85)", border: "#1d4ed8" };
}

function getShiftStatusBadgeClass(status) {
  if (status === "Quá tải" || status === "Tách phòng") {
    return "px-2.5 py-0.5 rounded-full text-xs font-semibold bg-red-100 text-red-700";
  }
  if (status === "Tải cao") {
    return "px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-800";
  }
  return "px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-700";
}

/**
 * Cập nhật 4 thẻ KPI và các nhãn tiêu đề theo kỳ thi đang chọn.
 * @param {Record<string, any>} dataset
 */
function renderStatsKpiCards(dataset) {
  const data = dataset || getStatsDataset();

  const headingEl = document.getElementById("stats-exam-heading");
  if (headingEl) {
    headingEl.textContent = "Thống kê & phân tích kỳ thi";
  }

  const coursesEl = document.getElementById("kpi-total-courses");
  if (coursesEl) {
    coursesEl.textContent = `${data.total_courses} môn`;
  }

  const studentsEl = document.getElementById("kpi-total-students");
  if (studentsEl) {
    studentsEl.textContent = `${formatNumberVi(data.total_students)} SV`;
  }

  const shiftsEl = document.getElementById("kpi-min-shifts");
  if (shiftsEl) {
    shiftsEl.textContent = `${data.dsatur_shifts} ca`;
  }

  const utilEl = document.getElementById("kpi-room-utilization");
  if (utilEl) {
    utilEl.textContent = `${Number(data.avg_room_utilization_percent).toFixed(1)}%`;
  }
}

/**
 * Render bảng chi tiết phân bổ từng Ca thi bằng DOM API an toàn.
 * @param {Record<string, any>} dataset
 */
function renderStatsShiftSummaryTable(dataset) {
  const data = dataset || getStatsDataset();
  const tbody = document.getElementById("stats-shift-summary-tbody");
  if (!tbody) return;

  const shifts = Array.isArray(data.shifts_breakdown) ? data.shifts_breakdown : [];

  tbody.replaceChildren();
  shifts.forEach((shift) => {
    const tr = document.createElement("tr");
    tr.className = "hover:bg-slate-50 divide-x divide-slate-200";

    const tdShift = document.createElement("td");
    tdShift.className = "py-2.5 px-3 text-center";
    const shiftBadge = document.createElement("span");
    shiftBadge.className = SHIFT_BADGE_CLASSES[shift.stt_ca] || SHIFT_BADGE_CLASSES[1];
    shiftBadge.textContent = shift.label;
    tdShift.appendChild(shiftBadge);

    const tdTime = document.createElement("td");
    tdTime.className = "py-2.5 px-3 text-center font-mono text-slate-700 tabular-nums";
    tdTime.textContent = shift.khung_gio;

    const tdCourses = document.createElement("td");
    tdCourses.className = "py-2.5 px-3 text-center font-semibold text-slate-900 tabular-nums";
    tdCourses.textContent = `${shift.course_count} môn`;

    const tdStudents = document.createElement("td");
    tdStudents.className = "py-2.5 px-3 text-center text-slate-800 tabular-nums";
    tdStudents.textContent = `${shift.students} / ${shift.capacity_used} chỗ`;

    const tdRooms = document.createElement("td");
    tdRooms.className = "py-2.5 px-3 text-center text-slate-700 tabular-nums";
    tdRooms.textContent = `${shift.rooms_used} / ${data.total_rooms} phòng`;

    const tdUtil = document.createElement("td");
    tdUtil.className = "py-2.5 px-3 text-center font-mono font-bold text-slate-900 tabular-nums";
    tdUtil.textContent = `${Number(shift.utilization_percent).toFixed(1)}%`;

    const tdStatus = document.createElement("td");
    tdStatus.className = "py-2.5 px-3 text-center";
    const statusBadge = document.createElement("span");
    statusBadge.className = getShiftStatusBadgeClass(shift.status);
    statusBadge.textContent = shift.status;
    tdStatus.appendChild(statusBadge);

    tr.append(tdShift, tdTime, tdCourses, tdStudents, tdRooms, tdUtil, tdStatus);
    tbody.appendChild(tr);
  });
}

/**
 * Xây dựng cấu hình Chart.js cho Biểu đồ 1: Cột so sánh số ca thi DSatur vs Welsh-Powell (UC14 — TV4 Ngày 12).
 * @param {Record<string, any>} dataset
 */
function buildAlgoComparisonChartConfig(dataset) {
  const data = dataset || getStatsDataset();
  const cmp = data.algorithm_comparison || {};
  const dsaturVal = Number(
    data.dsatur_shifts != null
      ? data.dsatur_shifts
      : cmp.dsatur_shifts != null
        ? cmp.dsatur_shifts
        : cmp.dsatur_colors || 0
  );
  const wpVal = Number(
    data.welsh_powell_shifts != null
      ? data.welsh_powell_shifts
      : cmp.welsh_powell_shifts != null
        ? cmp.welsh_powell_shifts
        : cmp.welsh_powell_colors || 0
  );
  const maxVal = Math.max(dsaturVal, wpVal, 4);

  return {
    type: "bar",
    data: {
      labels: ["DSatur", "Welsh-Powell"],
      datasets: [
        {
          label: "Số ca thi χ(G)",
          data: [dsaturVal, wpVal],
          backgroundColor: ["rgba(37, 99, 235, 0.88)", "rgba(99, 102, 241, 0.82)"],
          borderColor: ["#1d4ed8", "#4338ca"],
          borderWidth: 1.5,
          borderRadius: 6,
          maxBarThickness: 64,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          display: false,
        },
        tooltip: {
          callbacks: {
            label: (ctx) => {
              const count = Number(ctx.parsed && ctx.parsed.y != null ? ctx.parsed.y : ctx.parsed || 0);
              const algoName = ctx.label || (ctx.dataIndex === 0 ? "DSatur" : "Welsh-Powell");
              const diff = wpVal - dsaturVal;
              if (ctx.dataIndex === 0 && diff > 0) {
                return `${algoName}: ${count} ca thi (tối ưu hơn ${diff} ca)`;
              }
              return `${algoName}: ${count} ca thi`;
            },
          },
        },
      },
      scales: {
        y: {
          beginAtZero: true,
          suggestedMax: maxVal + 1,
          ticks: {
            stepSize: 1,
            precision: 0,
            callback: (val) => `${val} ca`,
          },
          title: {
            display: true,
            text: "Số ca thi χ(G)",
            font: { size: 11, weight: "600" },
          },
        },
      },
    },
  };
}

/**
 * Xây dựng cấu hình Chart.js cho Biểu đồ 2: Top 5 môn học có bậc xung đột deg(v) cao nhất (UC14 — TV4 Ngày 12).
 * @param {Record<string, any>} dataset
 */
function buildTopDegreeCoursesChartConfig(dataset) {
  const data = dataset || getStatsDataset();
  const rawList = Array.isArray(data.top_degree_courses) ? data.top_degree_courses : [];
  const top5 = [...rawList]
    .sort((a, b) => Number(b.degree || 0) - Number(a.degree || 0))
    .slice(0, 5);

  const barPalette = [
    { bg: "rgba(220, 38, 38, 0.85)", border: "#b91c1c" },
    { bg: "rgba(234, 88, 12, 0.85)", border: "#c2410c" },
    { bg: "rgba(217, 119, 6, 0.85)", border: "#b45309" },
    { bg: "rgba(37, 99, 235, 0.85)", border: "#1d4ed8" },
    { bg: "rgba(79, 70, 229, 0.82)", border: "#4338ca" },
  ];

  return {
    type: "bar",
    data: {
      labels: top5.map((c) => `${c.ma_mon}`),
      datasets: [
        {
          label: "Bậc xung đột deg(v)",
          data: top5.map((c) => Number(c.degree || 0)),
          backgroundColor: top5.map((_, idx) => barPalette[idx % barPalette.length].bg),
          borderColor: top5.map((_, idx) => barPalette[idx % barPalette.length].border),
          borderWidth: 1.5,
          borderRadius: 6,
          maxBarThickness: 32,
        },
      ],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          display: false,
        },
        tooltip: {
          callbacks: {
            title: (items) => {
              const idx = items && items[0] ? items[0].dataIndex : -1;
              const c = top5[idx];
              return c ? `${c.ma_mon} - ${c.ten_mon || ""}` : "";
            },
            label: (ctx) => {
              const c = top5[ctx.dataIndex];
              if (!c) return `deg(v) = ${ctx.parsed.x}`;
              const extra = [];
              if (c.so_sv != null) extra.push(`${c.so_sv} SV`);
              if (c.total_conflict_weight != null) extra.push(`trọng số ${c.total_conflict_weight}`);
              const suffix = extra.length > 0 ? ` (${extra.join(", ")})` : "";
              return `deg(v) = ${c.degree} môn xung đột${suffix}`;
            },
          },
        },
      },
      scales: {
        x: {
          beginAtZero: true,
          ticks: {
            stepSize: 1,
            precision: 0,
          },
          title: {
            display: true,
            text: "Số môn xung đột deg(v)",
            font: { size: 11, weight: "600" },
          },
        },
      },
    },
  };
}

/**
 * Xây dựng cấu hình Chart.js cho Biểu đồ 3: Tỷ lệ lấp đầy phòng theo từng Ca thi.
 * @param {Record<string, any>} dataset
 */
function buildShiftUtilizationChartConfig(dataset) {
  const data = dataset || getStatsDataset();
  const shifts = Array.isArray(data.shifts_breakdown) ? data.shifts_breakdown : [];
  const colors = shifts.map((s) => getUtilizationBarColor(s.utilization_percent));

  return {
    type: "bar",
    data: {
      labels: shifts.map((s) => s.label),
      datasets: [
        {
          label: "Tỷ lệ lấp đầy phòng (%)",
          data: shifts.map((s) => s.utilization_percent),
          backgroundColor: colors.map((c) => c.bg),
          borderColor: colors.map((c) => c.border),
          borderWidth: 1.5,
          borderRadius: 6,
          maxBarThickness: 56,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          display: false,
        },
        tooltip: {
          callbacks: {
            label: (ctx) => {
              const s = shifts[ctx.dataIndex];
              if (!s) return `${ctx.parsed.y}%`;
              return `${s.utilization_percent}% (${s.students}/${s.capacity_used} chỗ, ${s.course_count} môn, ${s.rooms_used} phòng)`;
            },
          },
        },
      },
      scales: {
        y: {
          beginAtZero: true,
          max: 100,
          ticks: {
            stepSize: 20,
            callback: (val) => `${val}%`,
          },
          title: {
            display: true,
            text: "Tỷ lệ lấp đầy (%)",
            font: { size: 11, weight: "600" },
          },
        },
      },
    },
  };
}

/**
 * Xây dựng cấu hình Chart.js cho Biểu đồ 2: Phân bố số môn thi trong 1 ngày của Sinh viên (Doughnut Chart).
 * @param {Record<string, any>} dataset
 */
function buildDailyExamDistributionChartConfig(dataset) {
  const data = dataset || getStatsDataset();
  const buckets = Array.isArray(data.daily_exam_distribution) ? data.daily_exam_distribution : [];
  const totalStudents =
    buckets.reduce((sum, item) => sum + Number(item.students || 0), 0) ||
    Number(data.total_students || 0) ||
    1;

  return {
    type: "doughnut",
    data: {
      labels: buckets.map((item) => {
        const pct = ((Number(item.students || 0) / totalStudents) * 100).toFixed(1);
        return `${item.label} (${item.students} SV, ${pct}%)`;
      }),
      datasets: [
        {
          label: "Số sinh viên",
          data: buckets.map((item) => item.students),
          backgroundColor: [
            "rgba(37, 99, 235, 0.88)",
            "rgba(245, 158, 11, 0.88)",
            "rgba(220, 38, 38, 0.85)",
          ],
          borderColor: "#ffffff",
          borderWidth: 2,
          hoverOffset: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "62%",
      plugins: {
        legend: {
          position: "bottom",
          labels: {
            padding: 16,
            usePointStyle: true,
            pointStyle: "circle",
            font: { size: 11, weight: "600" },
          },
        },
        tooltip: {
          callbacks: {
            title: (items) => {
              const idx = items && items[0] ? items[0].dataIndex : -1;
              const bucket = buckets[idx];
              return bucket ? bucket.label : "";
            },
            label: (ctx) => {
              const bucket = buckets[ctx.dataIndex];
              if (!bucket) return `${ctx.parsed} SV`;
              const pct = ((Number(bucket.students || 0) / totalStudents) * 100).toFixed(1);
              return `${bucket.students} sinh viên (${pct}%)`;
            },
          },
        },
      },
    },
  };
}

/**
 * Lấy danh sách năm học duy nhất sắp xếp mới nhất trước.
 * @returns {string[]}
 */
function getAvailableAcademicYears() {
  const years = new Set();
  Object.values(STATS_EXAM_DATASETS).forEach((item) => {
    if (item && item.nam_hoc) years.add(item.nam_hoc);
  });
  return Array.from(years).sort((a, b) => b.localeCompare(a));
}

/**
 * Lọc danh sách kỳ thi thuộc một năm học cụ thể.
 * @param {string} academicYear
 * @returns {Array<Record<string, any>>}
 */
function getExamsByAcademicYear(academicYear) {
  return Object.values(STATS_EXAM_DATASETS).filter((item) => item && item.nam_hoc === academicYear);
}

/**
 * Đồng bộ 2 ô lọc Năm học -> Kỳ thi bằng DOM API an toàn (textContent).
 * @param {string} academicYear
 * @param {string} preferredExamCode
 * @returns {string} Mã kỳ thi đang được chọn sau khi đồng bộ
 */
function syncStatsSelectors(academicYear, preferredExamCode) {
  const years = getAvailableAcademicYears();
  const activeYear = years.includes(academicYear) ? academicYear : years[0] || "";
  const examsInYear = getExamsByAcademicYear(activeYear);
  const matchedExam =
    examsInYear.find((item) => item.ma_ky_thi === preferredExamCode) ||
    examsInYear[0] ||
    getStatsDataset("KTHK1_2026");

  const yearSelect = document.getElementById("stats-year-select");
  if (yearSelect && typeof yearSelect.replaceChildren === "function") {
    yearSelect.replaceChildren();
    years.forEach((yr) => {
      const opt = document.createElement("option");
      opt.value = yr;
      opt.textContent = yr;
      if (yr === activeYear) opt.selected = true;
      yearSelect.appendChild(opt);
    });
    yearSelect.value = activeYear;
  }

  const examSelect = document.getElementById("stats-exam-select");
  if (examSelect && typeof examSelect.replaceChildren === "function") {
    examSelect.replaceChildren();
    examsInYear.forEach((ex) => {
      const opt = document.createElement("option");
      opt.value = ex.ma_ky_thi;
      opt.textContent = ex.short_label || `${ex.ma_ky_thi} - ${ex.ten_ky_thi}`;
      if (ex.ma_ky_thi === matchedExam.ma_ky_thi) opt.selected = true;
      examSelect.appendChild(opt);
    });
    examSelect.value = matchedExam.ma_ky_thi;
  }

  return matchedExam.ma_ky_thi;
}

/**
 * Khởi tạo hoặc vẽ lại cả 4 khung canvas biểu đồ Chart.js trên trang Thống kê.
 * @param {string} examCode
 */
function initStatsCharts(examCode = activeStatsExamCode) {
  activeStatsExamCode = STATS_EXAM_DATASETS[examCode] ? examCode : "KTHK1_2026";
  const dataset = getStatsDataset(activeStatsExamCode);
  syncStatsSelectors(dataset.nam_hoc, dataset.ma_ky_thi);

  renderStatsKpiCards(dataset);
  renderStatsShiftSummaryTable(dataset);

  const algoCanvas = document.getElementById("chart-algo-comparison");
  const topDegreeCanvas = document.getElementById("chart-top-degree-courses");
  const shiftCanvas = document.getElementById("chart-shift-utilization");
  const dailyExamCanvas = document.getElementById("chart-daily-exam-distribution");

  if (typeof window === "undefined" || typeof window.Chart !== "function") {
    return null;
  }

  if (algoComparisonChartInstance && typeof algoComparisonChartInstance.destroy === "function") {
    algoComparisonChartInstance.destroy();
  }
  if (topDegreeChartInstance && typeof topDegreeChartInstance.destroy === "function") {
    topDegreeChartInstance.destroy();
  }
  if (shiftUtilizationChartInstance && typeof shiftUtilizationChartInstance.destroy === "function") {
    shiftUtilizationChartInstance.destroy();
  }
  if (dailyExamChartInstance && typeof dailyExamChartInstance.destroy === "function") {
    dailyExamChartInstance.destroy();
  }

  if (algoCanvas) {
    algoComparisonChartInstance = new window.Chart(
      algoCanvas,
      buildAlgoComparisonChartConfig(dataset)
    );
  }

  if (topDegreeCanvas) {
    topDegreeChartInstance = new window.Chart(
      topDegreeCanvas,
      buildTopDegreeCoursesChartConfig(dataset)
    );
  }

  if (shiftCanvas) {
    shiftUtilizationChartInstance = new window.Chart(
      shiftCanvas,
      buildShiftUtilizationChartConfig(dataset)
    );
  }

  if (dailyExamCanvas) {
    dailyExamChartInstance = new window.Chart(
      dailyExamCanvas,
      buildDailyExamDistributionChartConfig(dataset)
    );
  }

  return {
    algoComparisonChart: algoComparisonChartInstance,
    topDegreeChart: topDegreeChartInstance,
    shiftChart: shiftUtilizationChartInstance,
    dailyExamChart: dailyExamChartInstance,
  };
}

/**
 * Chuẩn hóa payload JSON từ GET /api/v1/exams/{id}/stats?top_n=5 sang dataset chuẩn cho KPI & 4 Chart.js.
 * @param {Record<string, any>} apiResp
 * @param {Record<string, any>|null} examMeta
 */
function mapExamStatsApiToDataset(apiResp, examMeta = null) {
  const code = String((apiResp && apiResp.ma_ky_thi) || (examMeta && examMeta.ma_ky_thi) || "").trim();
  const namHoc = deriveStatsAcademicYear(examMeta && examMeta.ngay_bat_dau);
  const cmp = (apiResp && apiResp.algorithm_comparison) || {};
  const dsaturShifts =
    apiResp && apiResp.dsatur_shifts != null
      ? Number(apiResp.dsatur_shifts)
      : cmp.dsatur_shifts != null
        ? Number(cmp.dsatur_shifts)
        : Number((apiResp && apiResp.total_shifts) || 0);
  const wpShifts =
    apiResp && apiResp.welsh_powell_shifts != null
      ? Number(apiResp.welsh_powell_shifts)
      : cmp.welsh_powell_shifts != null
        ? Number(cmp.welsh_powell_shifts)
        : dsaturShifts;

  return {
    ky_thi_id: apiResp && apiResp.ky_thi_id ? apiResp.ky_thi_id : examMeta && examMeta.id,
    ma_ky_thi: code,
    nam_hoc: namHoc,
    short_label: `${code} - ${(apiResp && apiResp.ten_ky_thi) || (examMeta && examMeta.ten_ky_thi) || code}`,
    ten_ky_thi: (apiResp && apiResp.ten_ky_thi) || (examMeta && examMeta.ten_ky_thi) || code,
    trang_thai: (apiResp && apiResp.trang_thai) || (examMeta && examMeta.trang_thai) || "",
    total_courses: Number((apiResp && apiResp.total_courses) || 0),
    total_edges: Number((apiResp && apiResp.total_edges) || 0),
    total_students: Number((apiResp && apiResp.total_students) || 0),
    total_registrations: Number((apiResp && apiResp.total_registrations) || 0),
    total_rooms: Number((apiResp && apiResp.total_rooms) || 0),
    total_shifts: Number((apiResp && apiResp.total_shifts) || 0),
    dsatur_shifts: dsaturShifts,
    welsh_powell_shifts: wpShifts,
    avg_room_utilization_percent: Number((apiResp && apiResp.avg_room_utilization_percent) || 0),
    algorithm_comparison: cmp,
    top_degree_courses: Array.isArray(apiResp && apiResp.top_degree_courses)
      ? apiResp.top_degree_courses
      : [],
    shifts_breakdown: Array.isArray(apiResp && apiResp.shifts_breakdown)
      ? apiResp.shifts_breakdown
      : [],
    daily_exam_distribution: Array.isArray(apiResp && apiResp.daily_exam_distribution)
      ? apiResp.daily_exam_distribution
      : [],
  };
}

function setStatsLoadingState(loading, label = "Đang tải số liệu thống kê kỳ thi từ máy chủ…") {
  isStatsLoading = Boolean(loading);
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const banner = document.getElementById("stats-loading-banner");
  const textEl = document.getElementById("stats-loading-text");
  const examSelect = document.getElementById("stats-exam-select");
  if (textEl && label) textEl.textContent = label;
  if (banner && banner.classList) banner.classList.toggle("hidden", !isStatsLoading);
  if (examSelect) examSelect.disabled = isStatsLoading;
}

function setStatsErrorState(message = "") {
  const clean = String(message || "").trim();
  if (typeof document === "undefined" || typeof document.getElementById !== "function") return;
  const banner = document.getElementById("stats-error-banner");
  const msgEl = document.getElementById("stats-error-message");
  if (msgEl && clean) msgEl.textContent = clean;
  if (banner && banner.classList) banner.classList.toggle("hidden", !clean);
}

/**
 * Gọi API GET /api/v1/exams/{examId}/stats?top_n=5 và cập nhật KPI + 4 biểu đồ Chart.js.
 * @param {number|string} examId
 * @param {Record<string, any>|null} examMeta
 */
async function loadExamStatsFromApi(examId, examMeta = null) {
  if (typeof apiFetch !== "function" || !examId) return null;
  setStatsErrorState("");
  setStatsLoadingState(true);
  try {
    const apiResp = await apiFetch(`/exams/${encodeURIComponent(examId)}/stats?top_n=5`);
    const dataset = mapExamStatsApiToDataset(apiResp, examMeta);
    if (dataset.ma_ky_thi) {
      STATS_EXAM_DATASETS[dataset.ma_ky_thi] = dataset;
      return initStatsCharts(dataset.ma_ky_thi);
    }
    return null;
  } catch (err) {
    const msg =
      (err && err.message) ||
      "Không thể tải dữ liệu thống kê kỳ thi từ máy chủ. Vui lòng thử lại.";
    setStatsErrorState(msg);
    return null;
  } finally {
    setStatsLoadingState(false);
  }
}

/**
 * Xử lý khi Admin đổi Năm học trên dropdown #stats-year-select:
 * tự động lọc danh sách Kỳ thi thuộc năm đó và vẽ lại thống kê.
 */
function handleStatsYearChange() {
  const yearSelect = document.getElementById("stats-year-select");
  const selectedYear = yearSelect && yearSelect.value ? yearSelect.value : getAvailableAcademicYears()[0];
  const resolvedExamCode = syncStatsSelectors(selectedYear, "");
  const charts = initStatsCharts(resolvedExamCode);
  const meta = statsExamMetaByCode[resolvedExamCode];
  if (meta && meta.id && typeof apiFetch === "function") {
    loadExamStatsFromApi(meta.id, meta);
  }
  return charts;
}

/**
 * Xử lý khi Admin đổi kỳ thi trên dropdown #stats-exam-select.
 */
function handleStatsExamChange() {
  const selectEl = document.getElementById("stats-exam-select");
  const selectedCode = selectEl && selectEl.value ? selectEl.value : "KTHK1_2026";
  const charts = initStatsCharts(selectedCode);
  const meta = statsExamMetaByCode[selectedCode];
  if (meta && meta.id && typeof apiFetch === "function") {
    loadExamStatsFromApi(meta.id, meta);
  }
  return charts;
}

function retryLoadStats() {
  const meta = statsExamMetaByCode[activeStatsExamCode];
  if (meta && meta.id) {
    return loadExamStatsFromApi(meta.id, meta);
  }
  return loadStatsExamsFromApi();
}

function deriveStatsAcademicYear(dateStr) {
  const match = String(dateStr || "").match(/^(\d{4})-(\d{2})/);
  if (!match) return "2026 - 2027";
  const year = Number(match[1]);
  const month = Number(match[2]);
  return month >= 8 ? `${year} - ${year + 1}` : `${year - 1} - ${year}`;
}

async function loadStatsExamsFromApi() {
  if (typeof apiFetch !== "function") return null;
  if (typeof getCurrentUser === "function") {
    const u = getCurrentUser();
    if (u && u.vai_tro && u.vai_tro !== "admin") return null;
  }
  if (typeof getAccessToken === "function" && !getAccessToken()) return null;

  setStatsErrorState("");
  setStatsLoadingState(true);

  try {
    const exams = await apiFetch("/ky-thi");
    if (!Array.isArray(exams) || exams.length === 0) {
      setStatsLoadingState(false);
      return null;
    }

    statsExamMetaByCode = {};
    exams.forEach((exam) => {
      const code = String(exam.ma_ky_thi || "").trim();
      if (!code) return;
      statsExamMetaByCode[code] = exam;
      const namHoc = deriveStatsAcademicYear(exam.ngay_bat_dau);
      if (!STATS_EXAM_DATASETS[code]) {
        STATS_EXAM_DATASETS[code] = mapExamStatsApiToDataset(
          { ky_thi_id: exam.id, ma_ky_thi: code, ten_ky_thi: exam.ten_ky_thi, trang_thai: exam.trang_thai },
          exam
        );
      } else {
        STATS_EXAM_DATASETS[code].ky_thi_id = exam.id;
        STATS_EXAM_DATASETS[code].ten_ky_thi = exam.ten_ky_thi || STATS_EXAM_DATASETS[code].ten_ky_thi;
        STATS_EXAM_DATASETS[code].short_label = `${code} - ${exam.ten_ky_thi || code}`;
        STATS_EXAM_DATASETS[code].nam_hoc = namHoc;
      }
    });

    const preferredExam =
      exams.find((ex) => ex.trang_thai === "cong_bo" || ex.trang_thai === "da_xep_lich") || exams[0];
    const preferredCode = String(preferredExam.ma_ky_thi || "KTHK1_2026").trim();
    initStatsCharts(preferredCode);
    return await loadExamStatsFromApi(preferredExam.id, preferredExam);
  } catch (err) {
    const msg =
      (err && err.message) ||
      "Không thể tải danh sách kỳ thi thống kê từ máy chủ. Vui lòng thử lại.";
    setStatsErrorState(msg);
    return null;
  } finally {
    setStatsLoadingState(false);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initStatsCharts("KTHK1_2026");
  loadStatsExamsFromApi();
});
