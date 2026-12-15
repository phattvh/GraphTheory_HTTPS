/**
 * Cấu hình Cytoscape.js & Điều khiển Đồ thị Xung đột + Xếp lịch Tự động (UC08, UC09)
 * - Đồ thị mẫu 10 đỉnh, 15 cạnh (tự động tính bậc đỉnh deg(v), kích thước đỉnh tỷ lệ bậc)
 * - Chuyển đổi thuật toán DSatur / Welsh-Powell & Chạy Xếp lịch Tự động
 * - Mô phỏng tô màu từng bước (Step-by-step Animation)
 * - Neighborhood Focus (làm mờ đỉnh/cạnh không liên quan khi chọn đỉnh), lọc theo Ca thi, tìm kiếm đỉnh
 * - 100% DOM API an toàn (textContent)
 */

const CYTOSCAPE_SHIFT_COLORS = {
  1: { bg: "#2563EB", border: "#1E3A8A", dotClass: "bg-blue-600", badgeClass: "bg-blue-100 text-blue-800", label: "Ca 1", timeRange: "6h30 - 9h00" },
  2: { bg: "#10B981", border: "#065F46", dotClass: "bg-emerald-600", badgeClass: "bg-emerald-100 text-emerald-800", label: "Ca 2", timeRange: "9h10 - 11h40" },
  3: { bg: "#F59E0B", border: "#92400E", dotClass: "bg-amber-500", badgeClass: "bg-amber-100 text-amber-800", label: "Ca 3", timeRange: "12h30 - 15h00" },
  4: { bg: "#8B5CF6", border: "#5B21B6", dotClass: "bg-violet-600", badgeClass: "bg-violet-100 text-violet-800", label: "Ca 4", timeRange: "15h10 - 17h40" },
  5: { bg: "#EC4899", border: "#9D174D", dotClass: "bg-pink-600", badgeClass: "bg-pink-100 text-pink-800", label: "Ca 5", timeRange: "18h00 - 19h30" },
};

const EXTRA_SHIFT_COLORS = [
  { bg: "#0D9488", border: "#115E59", dotClass: "bg-teal-600", badgeClass: "bg-teal-100 text-teal-800" },
  { bg: "#EA580C", border: "#9A3412", dotClass: "bg-orange-600", badgeClass: "bg-orange-100 text-orange-800" },
  { bg: "#4F46E5", border: "#3730A3", dotClass: "bg-indigo-600", badgeClass: "bg-indigo-100 text-indigo-800" },
  { bg: "#E11D48", border: "#9F1239", dotClass: "bg-rose-600", badgeClass: "bg-rose-100 text-rose-800" },
  { bg: "#0891B2", border: "#155E75", dotClass: "bg-cyan-600", badgeClass: "bg-cyan-100 text-cyan-800" },
];

const UNCOLORED_NODE_STYLE = {
  bg: "#FFFFFF",
  border: "#0F172A",
};

let graphExamOptions = [];

function deriveGraphAcademicYear(dateStr) {
  const match = String(dateStr || "").match(/^(\d{4})-(\d{2})/);
  if (!match) return "2026 - 2027";
  const year = Number(match[1]);
  const month = Number(match[2]);
  return month >= 8 ? `${year} - ${year + 1}` : `${year - 1} - ${year}`;
}

function formatNodeDisplayLabel(rawLabel) {
  const text = String(rawLabel || "").trim();
  if (text.length < 6 || text.includes("\n")) return text;
  const match = text.match(/^([A-Za-z]{2,})[-_\s]?(\d[\w]*)$/);
  if (match) {
    return `${match[1]}\n${match[2]}`;
  }
  return text;
}

const CYTOSCAPE_STYLE = [
  {
    selector: "node",
    style: {
      "background-color": "data(color)",
      "border-color": "data(borderColor)",
      "border-width": 3,
      label: (ele) => formatNodeDisplayLabel(ele.data("label")),
      color: (ele) => (Number(ele.data("shift")) > 0 ? "#FFFFFF" : "#0F172A"),
      "font-size": "12px",
      "font-weight": "bold",
      "text-wrap": "wrap",
      "line-height": 1.15,
      "text-valign": "center",
      "text-halign": "center",
      width: "mapData(degree, 1, 5, 66, 82)",
      height: "mapData(degree, 1, 5, 66, 82)",
      "transition-property": "background-color, border-color, opacity, border-width",
      "transition-duration": "180ms",
    },
  },
  {
    selector: "edge",
    style: {
      width: "mapData(weight, 5, 45, 1.5, 4.5)",
      "line-color": "#0F172A",
      "curve-style": "bezier",
      label: "data(weightLabel)",
      "font-size": "13px",
      "font-weight": 700,
      color: "#0F172A",
      "text-rotation": "none",
      "text-margin-x": "data(labelOffsetX)",
      "text-margin-y": "data(labelOffsetY)",
      "text-outline-color": "#FFFFFF",
      "text-outline-width": 2,
      "text-outline-opacity": 0.95,
      "transition-property": "line-color, opacity, width",
      "transition-duration": "180ms",
    },
  },
  {
    selector: ".dimmed",
    style: {
      opacity: 0.16,
    },
  },
  {
    selector: ".highlighted",
    style: {
      opacity: 1,
      "border-width": 4,
    },
  },
  {
    selector: "edge.highlighted",
    style: {
      "line-color": "#2563EB",
      opacity: 1,
    },
  },
  {
    selector: "node:selected",
    style: {
      "border-width": 5,
      "overlay-color": "#2563EB",
      "overlay-opacity": 0.18,
    },
  },
  {
    selector: "edge:selected",
    style: {
      "line-color": "#2563EB",
      width: 5,
      opacity: 1,
    },
  },
  {
    selector: "node.demo-active",
    style: {
      "border-width": 4.5,
      "underlay-color": "#2563EB",
      "underlay-padding": 8,
      "underlay-opacity": 0.28,
      "z-index": 20,
    },
  },
  {
    selector: "edge.demo-blocking",
    style: {
      "line-color": "#2563EB",
      width: 3.5,
      "z-index": 15,
    },
  },
];

let cyInstance = null;
let activeAlgorithm = "DSATUR";
let activeShiftFilter = null;
let activeFocusedNodeId = null;
let activeFocusedEdgeId = null;
let simulationTimerId = null;
let activeExamCode = "";
let activeExamId = null;
let activeExamStatus = "khoi_tao";
let isPublishingSchedule = false;
let currentShiftByNode = {};
let currentGraphElements = [];
let currentCourseMetadata = {};
let currentShiftColorOverrides = {};
let isSampleGraphMode = false;
let latestGraphRequestId = 0;

function getGraphNodesList() {
  return currentGraphElements.filter((el) => el.data && !el.data.source);
}

function getGraphEdgesList() {
  return currentGraphElements.filter((el) => el.data && el.data.source);
}

function getAdjacentEdgesForNode(nodeId) {
  return getGraphEdgesList().filter(
    (el) => el.data.source === nodeId || el.data.target === nodeId
  );
}

function buildAdjacencyMap() {
  const adj = {};
  getGraphNodesList().forEach((n) => {
    adj[n.data.id] = new Set();
  });
  getGraphEdgesList().forEach((e) => {
    if (adj[e.data.source]) adj[e.data.source].add(e.data.target);
    if (adj[e.data.target]) adj[e.data.target].add(e.data.source);
  });
  return adj;
}

/**
 * Chạy thuật toán tô màu DSatur hoặc Welsh-Powell trên đồ thị hiện tại
 * và trả về bảng màu, thứ tự từng bước mô phỏng và kết quả kiểm chứng.
 * @param {"DSATUR"|"WELSH_POWELL"} algorithm
 */
function computeGraphColoring(algorithm = "DSATUR") {
  const algo = algorithm === "WELSH_POWELL" ? "WELSH_POWELL" : "DSATUR";
  const nodes = getGraphNodesList().map((n) => n.data.id);
  const edges = getGraphEdgesList();
  const adj = buildAdjacencyMap();
  const shiftByNode = {};
  const saturationByNode = {};
  const steps = [];

  if (algo === "WELSH_POWELL") {
    const ordered = [...nodes].sort((a, b) => {
      const diff = adj[b].size - adj[a].size;
      return diff !== 0 ? diff : a.localeCompare(b);
    });
    ordered.forEach((nodeId, idx) => {
      const neighborColors = new Set();
      const blockingNeighbors = [];
      adj[nodeId].forEach((nb) => {
        if (shiftByNode[nb]) {
          neighborColors.add(shiftByNode[nb]);
          blockingNeighbors.push(nb);
        }
      });
      let color = 1;
      while (neighborColors.has(color)) color += 1;
      shiftByNode[nodeId] = color;
      saturationByNode[nodeId] = neighborColors.size;
      steps.push({
        step: idx + 1,
        nodeId,
        shift: color,
        degree: adj[nodeId].size,
        saturation: neighborColors.size,
        forbiddenShifts: Array.from(neighborColors).sort((a, b) => a - b),
        blockingNeighbors,
      });
    });
  } else {
    const uncolored = new Set(nodes);
    let stepIndex = 1;
    while (uncolored.size > 0) {
      let chosen = null;
      let bestSat = -1;
      let bestDeg = -1;

      uncolored.forEach((nodeId) => {
        const neighborColors = new Set();
        adj[nodeId].forEach((nb) => {
          if (shiftByNode[nb]) neighborColors.add(shiftByNode[nb]);
        });
        const sat = neighborColors.size;
        const deg = adj[nodeId].size;
        if (
          sat > bestSat ||
          (sat === bestSat && deg > bestDeg) ||
          (sat === bestSat && deg === bestDeg && (!chosen || nodeId.localeCompare(chosen) < 0))
        ) {
          chosen = nodeId;
          bestSat = sat;
          bestDeg = deg;
        }
      });

      const used = new Set();
      const blockingNeighbors = [];
      adj[chosen].forEach((nb) => {
        if (shiftByNode[nb]) {
          used.add(shiftByNode[nb]);
          blockingNeighbors.push(nb);
        }
      });
      let color = 1;
      while (used.has(color)) color += 1;
      shiftByNode[chosen] = color;
      saturationByNode[chosen] = bestSat;
      uncolored.delete(chosen);
      steps.push({
        step: stepIndex,
        nodeId: chosen,
        shift: color,
        degree: bestDeg,
        saturation: bestSat,
        forbiddenShifts: Array.from(used).sort((a, b) => a - b),
        blockingNeighbors,
      });
      stepIndex += 1;
    }
  }

  let conflicts = 0;
  edges.forEach((e) => {
    if (shiftByNode[e.data.source] === shiftByNode[e.data.target]) {
      conflicts += 1;
    }
  });
  const chromaticNumber = Math.max(1, ...Object.values(shiftByNode));

  return {
    algorithm: algo,
    shiftByNode,
    saturationByNode,
    steps,
    chromaticNumber,
    conflicts,
  };
}

function getShiftColorInfo(shift) {
  const numShift = Number(shift);
  if (!Number.isFinite(numShift) || numShift <= 0) {
    return {
      bg: UNCOLORED_NODE_STYLE.bg,
      border: UNCOLORED_NODE_STYLE.border,
      dotClass: "bg-white border border-slate-900",
      badgeClass: "bg-slate-100 text-slate-700",
      label: "Chưa xếp ca",
      timeRange: "",
    };
  }
  const baseInfo = CYTOSCAPE_SHIFT_COLORS[numShift] || {
    ...EXTRA_SHIFT_COLORS[(numShift - 6) % EXTRA_SHIFT_COLORS.length],
    label: `Ca ${numShift}`,
    timeRange: "",
  };
  const override = currentShiftColorOverrides[numShift];
  return override ? { ...baseInfo, ...override } : baseInfo;
}

function getNodeShift(nodeId) {
  if (demoPlayerState && demoPlayerState.active) {
    return Object.prototype.hasOwnProperty.call(demoPlayerState.shiftByNode, nodeId)
      ? demoPlayerState.shiftByNode[nodeId]
      : 0;
  }
  if (Object.prototype.hasOwnProperty.call(currentShiftByNode, nodeId)) {
    return currentShiftByNode[nodeId];
  }
  const nodeEntry = currentGraphElements.find((el) => el.data && el.data.id === nodeId && !el.data.source);
  return nodeEntry ? nodeEntry.data.shift : 0;
}

let graphFeedbackTimerId = null;

function showGraphFeedback(message, variant = "success") {
  const banner = document.getElementById("graph-feedback-banner");
  const textEl = document.getElementById("graph-feedback-text");
  setStatusBannerText(message);
  if (!banner || !textEl) return;

  if (graphFeedbackTimerId !== null && typeof clearTimeout === "function") {
    clearTimeout(graphFeedbackTimerId);
    graphFeedbackTimerId = null;
  }

  textEl.textContent = String(message || "");
  const isError = variant === "error";
  banner.classList.remove("hidden", "is-error", "is-success");
  banner.classList.add("flex", isError ? "is-error" : "is-success");
  if (typeof banner.setAttribute === "function") {
    banner.setAttribute("role", isError ? "alert" : "status");
  }

  if (!isError && typeof setTimeout === "function") {
    graphFeedbackTimerId = setTimeout(() => {
      hideGraphFeedback();
    }, 4500);
  }
}

function hideGraphFeedback() {
  const banner = document.getElementById("graph-feedback-banner");
  if (!banner) return;
  if (graphFeedbackTimerId !== null && typeof clearTimeout === "function") {
    clearTimeout(graphFeedbackTimerId);
    graphFeedbackTimerId = null;
  }
  banner.classList.remove("flex", "is-error", "is-success");
  banner.classList.add("hidden");
}

function hasScheduledShifts() {
  return Object.values(currentShiftByNode || {}).some((val) => Number(val) > 0);
}

function setStatusBannerText(message) {
  const banner = document.getElementById("graph-status-banner");
  if (banner) banner.textContent = message;
}

function updateClearFocusButtonVisibility() {
  const btn = document.getElementById("btn-graph-clear-focus");
  if (!btn || !btn.classList) return;
  const shouldShow = Boolean(activeFocusedNodeId || activeFocusedEdgeId || activeShiftFilter);
  if (shouldShow) {
    btn.classList.remove("hidden");
  } else {
    btn.classList.add("hidden");
  }
}

function applyColoringToCytoscape(shiftByNode) {
  if (!cyInstance || typeof cyInstance.nodes !== "function") return;
  cyInstance.nodes().forEach((node) => {
    const id = typeof node.id === "function" ? node.id() : null;
    if (!id) return;
    const shift = shiftByNode[id];
    const palette = shift ? getShiftColorInfo(shift) : UNCOLORED_NODE_STYLE;
    if (typeof node.data === "function") {
      node.data("shift", shift || 0);
      node.data("color", palette.bg);
      node.data("borderColor", palette.border);
    }
  });
}

function renderGraphLegend() {
  const container = document.getElementById("graph-legend-buttons");
  const summaryEl = document.getElementById("graph-legend-summary");
  if (!container || typeof container.replaceChildren !== "function") return;

  const grouped = {};
  const nodes = getGraphNodesList();
  nodes.forEach((n) => {
    const shift = getNodeShift(n.data.id);
    if (!grouped[shift]) grouped[shift] = [];
    grouped[shift].push(n.data.id);
  });

  const shifts = Object.keys(grouped)
    .map(Number)
    .sort((a, b) => a - b);

  const isDemoPlaying = Boolean(demoPlayerState && demoPlayerState.playing);

  container.replaceChildren();
  shifts.forEach((shift) => {
    const info = getShiftColorInfo(shift);
    const count = grouped[shift].length;
    const isActive = activeShiftFilter === shift;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.disabled = isDemoPlaying;
    btn.title = isDemoPlaying ? "Đang chạy mô phỏng — tạm dừng để lọc theo ca" : "";
    btn.setAttribute("data-shift-filter", String(shift));
    btn.setAttribute("aria-pressed", isActive ? "true" : "false");
    btn.className = isActive
      ? "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold bg-slate-900 text-white transition cursor-pointer"
      : "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-100 hover:bg-slate-200 text-slate-700 transition cursor-pointer";
    btn.onclick = () => filterGraphByShift(shift);

    const dot = document.createElement("span");
    dot.className = `w-2.5 h-2.5 rounded-full shrink-0 ${info.dotClass}`;
    if (info.bg && dot.style) {
      dot.style.backgroundColor = info.bg;
    }
    dot.setAttribute("aria-hidden", "true");

    const text = document.createElement("span");
    text.textContent = info.timeRange ? `${info.label}: ${info.timeRange}` : info.label;

    const countBadge = document.createElement("span");
    countBadge.className = isActive
      ? "ml-0.5 px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-white/20 text-white tabular-nums"
      : "ml-0.5 px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-white text-slate-600 border border-slate-200 tabular-nums";
    countBadge.textContent = `${count} môn`;

    btn.append(dot, text, countBadge);
    container.appendChild(btn);
  });

  if (activeShiftFilter !== null) {
    const resetBtn = document.createElement("button");
    resetBtn.type = "button";
    resetBtn.id = "btn-legend-reset-filter";
    resetBtn.className =
      "inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-200 transition cursor-pointer";
    resetBtn.textContent = "Tất cả";
    resetBtn.onclick = () => clearGraphHighlight();
    container.appendChild(resetBtn);
  }

  if (summaryEl) {
    const coloredShifts = shifts.filter((s) => s > 0).length;
    const hint = isDemoPlaying ? "đang chạy mô phỏng..." : "click ca để lọc";
    summaryEl.textContent =
      nodes.length > 0
        ? `Tổng: ${nodes.length} môn · ${coloredShifts} ca thi (${hint})`
        : "Chưa có dữ liệu ca thi";
  }
}

function appendInspectorRow(listEl, label, valueNodeOrText) {
  const li = document.createElement("li");
  li.className = "flex items-start justify-between gap-3 py-2";

  const labelEl = document.createElement("span");
  labelEl.className = "text-slate-500 shrink-0";
  labelEl.textContent = label;

  const valueEl = document.createElement("span");
  valueEl.className = "font-semibold text-slate-900 text-right";
  if (typeof valueNodeOrText === "object" && valueNodeOrText !== null && valueNodeOrText.tagName) {
    valueEl.appendChild(valueNodeOrText);
  } else {
    valueEl.textContent = String(valueNodeOrText);
  }

  li.append(labelEl, valueEl);
  listEl.appendChild(li);
}

function renderNodeInspector(nodeId) {
  const headingEl = document.getElementById("graph-inspector-heading");
  const badgeEl = document.getElementById("graph-inspector-badge");
  const listEl = document.getElementById("graph-inspector-details");
  const nodeEntry = currentGraphElements.find((el) => el.data && el.data.id === nodeId && !el.data.source);
  if (!badgeEl || !listEl || !nodeEntry) return;

  const shift = getNodeShift(nodeId);
  const shiftInfo = getShiftColorInfo(shift);
  const meta = currentCourseMetadata[nodeId] || {
    ten_mon: nodeEntry.data.ten_mon || nodeEntry.data.label || nodeId,
    so_sv: Number(nodeEntry.data.so_sv || 0),
    rooms: Array.isArray(nodeEntry.data.rooms) ? nodeEntry.data.rooms : [],
  };
  const adjEdges = getAdjacentEdgesForNode(nodeId);

  if (headingEl) headingEl.textContent = meta.ten_mon;
  badgeEl.className = `inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold ${shiftInfo.badgeClass}`;
  badgeEl.textContent = `Mã học phần: ${nodeId} (${shiftInfo.label})`;

  listEl.replaceChildren();
  appendInspectorRow(listEl, "Sinh viên đăng ký", `${meta.so_sv} SV`);
  appendInspectorRow(listEl, "Số môn cần chọn khác ca", `${adjEdges.length} môn`);
  appendInspectorRow(listEl, "Mã phòng", (meta.rooms && meta.rooms.length ? meta.rooms.join(", ") : "") || "Chưa phân phòng");
}

function renderEdgeInspector(edgeData) {
  const headingEl = document.getElementById("graph-inspector-heading");
  const badgeEl = document.getElementById("graph-inspector-badge");
  const listEl = document.getElementById("graph-inspector-details");
  if (!badgeEl || !listEl || !edgeData) return;

  const srcShift = getNodeShift(edgeData.source);
  const tgtShift = getNodeShift(edgeData.target);
  const isValid = srcShift > 0 && tgtShift > 0 ? srcShift !== tgtShift : false;
  const srcMeta = currentCourseMetadata[edgeData.source];
  const tgtMeta = currentCourseMetadata[edgeData.target];
  const srcLabel = srcMeta ? srcMeta.ten_mon : edgeData.source;
  const tgtLabel = tgtMeta ? tgtMeta.ten_mon : edgeData.target;

  if (headingEl) headingEl.textContent = `${srcLabel} - ${tgtLabel}`;
  badgeEl.className = isValid
    ? "inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800"
    : "inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-red-100 text-red-700";
  badgeEl.textContent = `${edgeData.source} - ${edgeData.target}`;

  listEl.replaceChildren();
  appendInspectorRow(listEl, "Số sinh viên thi cả 2 ca", `${edgeData.weight} SV`);
}

/**
 * Làm nổi bật đỉnh đang chọn cùng các đỉnh/cạnh kề và làm mờ phần còn lại (Neighborhood Focus).
 * @param {string} nodeId
 */
function focusGraphNode(nodeId) {
  if (simulationTimerId !== null) {
    stopColoringSimulation(true);
  }
  activeFocusedNodeId = nodeId;
  activeFocusedEdgeId = null;
  activeShiftFilter = null;
  renderNodeInspector(nodeId);
  renderGraphLegend();
  updateClearFocusButtonVisibility();

  if (!cyInstance || typeof cyInstance.elements !== "function") return;
  const all = cyInstance.elements();
  all.removeClass("dimmed highlighted");

  const target = typeof cyInstance.getElementById === "function" ? cyInstance.getElementById(nodeId) : null;
  if (target && target.length) {
    const others = all.not(target);
    if (others && typeof others.unselect === "function") others.unselect();
    const neighborhood = typeof target.closedNeighborhood === "function" ? target.closedNeighborhood() : target;
    all.not(neighborhood).addClass("dimmed");
    neighborhood.addClass("highlighted");
  }
}

/**
 * Làm nổi bật cạnh xung đột đang chọn cùng 2 đỉnh đầu mút và làm mờ phần còn lại.
 * @param {string|object} edgeOrId
 */
function focusGraphEdge(edgeOrId) {
  if (simulationTimerId !== null) {
    stopColoringSimulation(true);
  }

  let targetEdge = null;
  let edgeData = null;

  if (edgeOrId && typeof edgeOrId.data === "function") {
    targetEdge = edgeOrId;
    edgeData = edgeOrId.data();
  } else if (typeof edgeOrId === "string") {
    const matched = getGraphEdgesList().find((el) => el.data.id === edgeOrId);
    edgeData = matched ? matched.data : null;
    if (cyInstance && typeof cyInstance.getElementById === "function") {
      targetEdge = cyInstance.getElementById(edgeOrId);
    }
  } else if (edgeOrId && typeof edgeOrId === "object") {
    edgeData = edgeOrId;
    if (edgeOrId.id && cyInstance && typeof cyInstance.getElementById === "function") {
      targetEdge = cyInstance.getElementById(edgeOrId.id);
    }
  }

  if (!edgeData) return null;

  if (!edgeData.id && edgeData.source && edgeData.target) {
    const matched = getGraphEdgesList().find(
      (el) =>
        (el.data.source === edgeData.source && el.data.target === edgeData.target) ||
        (el.data.source === edgeData.target && el.data.target === edgeData.source)
    );
    if (matched) {
      edgeData = { ...matched.data, ...edgeData, id: matched.data.id };
    }
  }

  activeFocusedNodeId = null;
  activeShiftFilter = null;
  activeFocusedEdgeId = edgeData.id || `${edgeData.source}-${edgeData.target}`;
  renderEdgeInspector(edgeData);
  renderGraphLegend();
  updateClearFocusButtonVisibility();

  if (!cyInstance || typeof cyInstance.elements !== "function") return activeFocusedEdgeId;
  const all = cyInstance.elements();
  all.removeClass("dimmed highlighted");

  if ((!targetEdge || !targetEdge.length) && edgeData.id && typeof cyInstance.getElementById === "function") {
    targetEdge = cyInstance.getElementById(edgeData.id);
  }
  if (targetEdge && targetEdge.length) {
    const others = all.not(targetEdge);
    if (others && typeof others.unselect === "function") others.unselect();
    let focusGroup = targetEdge;
    if (typeof targetEdge.connectedNodes === "function" && typeof targetEdge.union === "function") {
      focusGroup = targetEdge.union(targetEdge.connectedNodes());
    }
    all.not(focusGroup).addClass("dimmed");
    focusGroup.addClass("highlighted");
  }
  return activeFocusedEdgeId;
}

/**
 * Lọc / highlight toàn bộ các đỉnh thuộc một Ca thi cụ thể để kiểm chứng trực quan 0 cạnh cùng màu.
 * @param {number} shift
 */
function filterGraphByShift(shift) {
  if (demoPlayerState && demoPlayerState.playing) {
    return null;
  }
  if (simulationTimerId !== null) {
    stopColoringSimulation(true);
  }
  if (activeShiftFilter === shift) {
    clearGraphHighlight();
    return null;
  }
  activeShiftFilter = shift;
  activeFocusedNodeId = null;
  activeFocusedEdgeId = null;
  renderGraphLegend();
  updateClearFocusButtonVisibility();

  const info = getShiftColorInfo(shift);
  setStatusBannerText(`Đang lọc ${info.label}: 0 cạnh nối giữa các môn cùng ca`);

  if (!cyInstance || typeof cyInstance.elements !== "function") return shift;
  const all = cyInstance.elements();
  all.removeClass("dimmed highlighted");
  if (typeof all.unselect === "function") all.unselect();

  const matchingNodes = cyInstance.nodes().filter((n) => {
    const id = typeof n.id === "function" ? n.id() : null;
    return id && getNodeShift(id) === shift;
  });
  all.not(matchingNodes).addClass("dimmed");
  matchingNodes.addClass("highlighted");
  return shift;
}

function clearGraphHighlight(resetSearchInput = true) {
  activeShiftFilter = null;
  activeFocusedNodeId = null;
  activeFocusedEdgeId = null;
  if (resetSearchInput) {
    const searchInput = document.getElementById("graph-node-search");
    if (searchInput) searchInput.value = "";
  }
  if (cyInstance && typeof cyInstance.elements === "function") {
    const all = cyInstance.elements();
    all.removeClass("dimmed highlighted");
    if (typeof all.unselect === "function") all.unselect();
  }
  renderGraphLegend();
  updateClearFocusButtonVisibility();
  const res = computeGraphColoring(activeAlgorithm);
  const algoLabel = activeAlgorithm === "WELSH_POWELL" ? "Welsh-Powell" : "DSatur";
  setStatusBannerText(
    `${getGraphNodesList().length} đỉnh, ${getGraphEdgesList().length} cạnh, ${algoLabel} (${res.chromaticNumber} ca)`
  );
}

/**
 * Tìm kiếm đỉnh theo mã môn hoặc tên học phần và định vị trên đồ thị.
 * Ưu tiên khớp chính xác mã môn trước khi tìm theo chuỗi con.
 * @param {string} query
 */
function searchGraphNode(query) {
  const q = String(query || "").trim().toLowerCase();
  if (!q) {
    clearGraphHighlight(false);
    return null;
  }

  const nodes = getGraphNodesList();
  const matched =
    nodes.find((n) => n.data.id.toLowerCase() === q) ||
    nodes.find((n) => {
      const id = n.data.id;
      const meta = currentCourseMetadata[id];
      const name = meta ? String(meta.ten_mon || "").toLowerCase() : "";
      return id.toLowerCase().includes(q) || name.includes(q);
    });

  if (!matched) {
    clearGraphHighlight(false);
    return null;
  }
  focusGraphNode(matched.data.id);
  if (cyInstance && typeof cyInstance.getElementById === "function" && typeof cyInstance.center === "function") {
    const el = cyInstance.getElementById(matched.data.id);
    if (el && el.length) {
      cyInstance.center(el);
    }
  }
  return matched.data.id;
}

function updateAlgorithmButtons() {
  const btnDsatur = document.getElementById("btn-algo-dsatur");
  const btnWp = document.getElementById("btn-algo-welsh-powell");
  const activeClass =
    "px-3 py-1.5 rounded-lg text-xs font-semibold bg-slate-900 text-white transition cursor-pointer";
  const inactiveClass =
    "px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-100 hover:bg-slate-200 text-slate-700 transition cursor-pointer";

  const isDsatur = activeAlgorithm === "DSATUR";
  if (btnDsatur) {
    btnDsatur.className = isDsatur ? activeClass : inactiveClass;
    btnDsatur.setAttribute("aria-pressed", isDsatur ? "true" : "false");
  }
  if (btnWp) {
    btnWp.className = !isDsatur ? activeClass : inactiveClass;
    btnWp.setAttribute("aria-pressed", !isDsatur ? "true" : "false");
  }
}

const DEMO_SPEED_MS = {
  0.5: 1400,
  1: 800,
  2: 400,
};

const demoPlayerState = {
  algorithm: "DSATUR",
  result: null,
  steps: [],
  stepIndex: 0,
  playing: false,
  active: false,
  shiftByNode: {},
  speed: 1,
  timerId: null,
};

function clearDemoGraphHighlights() {
  if (!cyInstance || typeof cyInstance.elements !== "function") return;
  const all = cyInstance.elements();
  if (all && typeof all.removeClass === "function") {
    all.removeClass("demo-active demo-blocking");
  }
}

function pauseDemoPlayback() {
  const wasPlaying = demoPlayerState.playing;
  if (demoPlayerState.timerId !== null && typeof clearInterval === "function") {
    clearInterval(demoPlayerState.timerId);
    demoPlayerState.timerId = null;
  }
  demoPlayerState.playing = false;
  updateDemoPlayerControls();
  if (wasPlaying) {
    renderGraphLegend();
  }
}

function formatDemoStepNarration(stepObj, totalSteps, algo, result) {
  const algoLabel = algo === "WELSH_POWELL" ? "Welsh-Powell" : "DSatur";
  if (!stepObj) {
    if (totalSteps === 0) {
      return "Chưa có dữ liệu đồ thị để chạy mô phỏng.";
    }
    return `${algoLabel} sẵn sàng (${totalSteps} đỉnh). Nhấn Phát (▶) hoặc Bước tiếp (›) để xem từng bước tô màu.`;
  }
  const forbidden =
    Array.isArray(stepObj.forbiddenShifts) && stepObj.forbiddenShifts.length > 0
      ? `đỉnh kề đã dùng {${stepObj.forbiddenShifts.map((c) => `Ca ${c}`).join(", ")}}`
      : "chưa có đỉnh kề tô màu";
  const reason =
    algo === "WELSH_POWELL"
      ? `bậc giảm dần (deg=${stepObj.degree})`
      : `độ bão hòa sat=${stepObj.saturation}, bậc deg=${stepObj.degree}`;
  const finishNote =
    stepObj.step === totalSteps && result
      ? ` · Hoàn tất: χ(G) = ${result.chromaticNumber} ca, 0 xung đột.`
      : "";
  return `Bước ${stepObj.step}/${totalSteps} — ${algoLabel} chọn ${stepObj.nodeId} (${reason}) → ${forbidden} → tô Ca ${stepObj.shift}.${finishNote}`;
}

function updateDemoPlayerControls() {
  const total = demoPlayerState.steps.length;
  const cur = demoPlayerState.stepIndex;

  const dsaturBtn = document.getElementById("demo-algo-dsatur");
  const wpBtn = document.getElementById("demo-algo-wp");
  if (dsaturBtn) {
    const isDsatur = demoPlayerState.algorithm === "DSATUR";
    if (dsaturBtn.classList) {
      if (isDsatur) dsaturBtn.classList.add("is-active");
      else dsaturBtn.classList.remove("is-active");
    }
    if (typeof dsaturBtn.setAttribute === "function") {
      dsaturBtn.setAttribute("aria-pressed", isDsatur ? "true" : "false");
    }
  }
  if (wpBtn) {
    const isWp = demoPlayerState.algorithm === "WELSH_POWELL";
    if (wpBtn.classList) {
      if (isWp) wpBtn.classList.add("is-active");
      else wpBtn.classList.remove("is-active");
    }
    if (typeof wpBtn.setAttribute === "function") {
      wpBtn.setAttribute("aria-pressed", isWp ? "true" : "false");
    }
  }

  const playIcon = document.getElementById("demo-play-icon");
  const playLabel = document.getElementById("demo-play-label");
  if (playIcon) playIcon.textContent = demoPlayerState.playing ? "⏸" : "▶";
  if (playLabel) playLabel.textContent = demoPlayerState.playing ? "Tạm dừng" : "Phát";

  const playBtn = document.getElementById("btn-demo-play");
  const prevBtn = document.getElementById("btn-demo-prev");
  const nextBtn = document.getElementById("btn-demo-next");
  const resetBtn = document.getElementById("btn-demo-reset");
  if (playBtn) playBtn.disabled = total === 0;
  if (prevBtn) prevBtn.disabled = total === 0 || cur <= 0;
  if (nextBtn) nextBtn.disabled = total === 0 || cur >= total;
  if (resetBtn) resetBtn.disabled = total === 0 || (cur === 0 && !demoPlayerState.active);

  const slider = document.getElementById("demo-step-slider");
  if (slider) {
    slider.max = String(total);
    slider.value = String(cur);
    slider.disabled = total === 0;
  }

  const counter = document.getElementById("demo-step-counter");
  if (counter) {
    counter.textContent = `Bước ${cur} / ${total}`;
  }

  const restoreBtn = document.getElementById("btn-demo-restore");
  if (restoreBtn && restoreBtn.classList) {
    const showRestore = demoPlayerState.active && hasScheduledShifts();
    if (showRestore) restoreBtn.classList.remove("hidden");
    else restoreBtn.classList.add("hidden");
  }

  const saveBtn = document.getElementById("btn-demo-save-schedule");
  const saveLabel = document.getElementById("demo-save-label");
  const isPublished = activeExamStatus === "cong_bo";
  if (saveBtn) {
    saveBtn.disabled = total === 0 || isPublished || isSchedulingRunning || isPublishingSchedule;
    saveBtn.title = isPublished
      ? "Kỳ thi đang Công bố. Hãy Hủy công bố trước khi lưu lịch mới."
      : "Phân phòng FFD và lưu lịch thi vào CSDL theo thuật toán đang chọn";
  }
  if (saveLabel) {
    saveLabel.textContent = isSchedulingRunning ? "Đang lưu..." : "Lưu lịch thi";
  }
}

function syncDemoPlayerWithGraph() {
  pauseDemoPlayback();
  clearDemoGraphHighlights();
  const nodes = getGraphNodesList();
  demoPlayerState.active = false;
  demoPlayerState.stepIndex = 0;
  demoPlayerState.shiftByNode = {};
  if (nodes.length > 0) {
    demoPlayerState.result = computeGraphColoring(demoPlayerState.algorithm);
    demoPlayerState.steps = demoPlayerState.result.steps || [];
  } else {
    demoPlayerState.result = null;
    demoPlayerState.steps = [];
  }
  const narrationEl = document.getElementById("demo-step-narration");
  if (narrationEl) {
    narrationEl.textContent = formatDemoStepNarration(
      null,
      demoPlayerState.steps.length,
      demoPlayerState.algorithm,
      demoPlayerState.result
    );
  }
  updateDemoPlayerControls();
}

function renderDemoStep(targetStep) {
  const nodes = getGraphNodesList();
  if (nodes.length === 0) return;

  if (!demoPlayerState.result || demoPlayerState.steps.length !== nodes.length) {
    demoPlayerState.result = computeGraphColoring(demoPlayerState.algorithm);
    demoPlayerState.steps = demoPlayerState.result.steps || [];
  }

  const total = demoPlayerState.steps.length;
  const clamped = Math.max(0, Math.min(total, Math.round(Number(targetStep) || 0)));
  demoPlayerState.stepIndex = clamped;
  demoPlayerState.active = true;

  activeShiftFilter = null;
  activeFocusedNodeId = null;
  activeFocusedEdgeId = null;
  if (cyInstance && typeof cyInstance.elements === "function") {
    const all = cyInstance.elements();
    if (all && typeof all.removeClass === "function") {
      all.removeClass("dimmed highlighted demo-active demo-blocking");
    }
    if (all && typeof all.unselect === "function") all.unselect();
  }
  updateClearFocusButtonVisibility();

  const partialMap = {};
  for (let i = 0; i < clamped; i += 1) {
    const s = demoPlayerState.steps[i];
    partialMap[s.nodeId] = s.shift;
  }
  demoPlayerState.shiftByNode = partialMap;
  applyColoringToCytoscape(partialMap);
  renderGraphLegend();

  const curStep = clamped > 0 ? demoPlayerState.steps[clamped - 1] : null;
  if (curStep && cyInstance && typeof cyInstance.getElementById === "function") {
    const activeNode = cyInstance.getElementById(curStep.nodeId);
    if (activeNode && typeof activeNode.addClass === "function") {
      activeNode.addClass("demo-active");
    }
    const blockingSet = new Set(curStep.blockingNeighbors || []);
    if (blockingSet.size > 0 && typeof cyInstance.edges === "function") {
      cyInstance.edges().forEach((edge) => {
        if (!edge || typeof edge.data !== "function" || typeof edge.addClass !== "function") return;
        const src = edge.data("source");
        const tgt = edge.data("target");
        if (
          (src === curStep.nodeId && blockingSet.has(tgt)) ||
          (tgt === curStep.nodeId && blockingSet.has(src))
        ) {
          edge.addClass("demo-blocking");
        }
      });
    }
    renderNodeInspector(curStep.nodeId);
  }

  const narrationEl = document.getElementById("demo-step-narration");
  if (narrationEl) {
    narrationEl.textContent = formatDemoStepNarration(
      curStep,
      total,
      demoPlayerState.algorithm,
      demoPlayerState.result
    );
  }
  updateDemoPlayerControls();
}

function setDemoAlgorithm(algo) {
  pauseDemoPlayback();
  demoPlayerState.algorithm = algo === "WELSH_POWELL" ? "WELSH_POWELL" : "DSATUR";
  const nodes = getGraphNodesList();
  demoPlayerState.result = nodes.length > 0 ? computeGraphColoring(demoPlayerState.algorithm) : null;
  demoPlayerState.steps = demoPlayerState.result ? demoPlayerState.result.steps : [];
  renderDemoStep(0);
}

function stepDemoNext() {
  pauseDemoPlayback();
  if (demoPlayerState.steps.length === 0) return;
  renderDemoStep(demoPlayerState.stepIndex + 1);
}

function stepDemoPrev() {
  pauseDemoPlayback();
  if (demoPlayerState.steps.length === 0) return;
  renderDemoStep(demoPlayerState.stepIndex - 1);
}

function seekDemoStep(stepValue) {
  pauseDemoPlayback();
  renderDemoStep(stepValue);
}

function resetDemoPlayer() {
  pauseDemoPlayback();
  renderDemoStep(0);
}

function setDemoSpeed(speedValue) {
  const parsed = Number(speedValue);
  demoPlayerState.speed = DEMO_SPEED_MS[parsed] ? parsed : 1;
  if (demoPlayerState.playing) {
    pauseDemoPlayback();
    toggleDemoPlayback();
  }
}

function toggleDemoPlayback() {
  if (demoPlayerState.playing) {
    pauseDemoPlayback();
    return;
  }
  const nodes = getGraphNodesList();
  if (nodes.length === 0) return;
  if (!demoPlayerState.result || demoPlayerState.steps.length !== nodes.length) {
    demoPlayerState.result = computeGraphColoring(demoPlayerState.algorithm);
    demoPlayerState.steps = demoPlayerState.result.steps || [];
  }
  if (demoPlayerState.steps.length === 0) return;

  if (!demoPlayerState.active || demoPlayerState.stepIndex >= demoPlayerState.steps.length) {
    renderDemoStep(0);
  }

  demoPlayerState.playing = true;
  updateDemoPlayerControls();

  const advance = () => {
    if (demoPlayerState.stepIndex >= demoPlayerState.steps.length) {
      pauseDemoPlayback();
      return;
    }
    renderDemoStep(demoPlayerState.stepIndex + 1);
    if (demoPlayerState.stepIndex >= demoPlayerState.steps.length) {
      pauseDemoPlayback();
    }
  };

  advance();
  if (demoPlayerState.playing && typeof setInterval === "function") {
    const intervalMs = DEMO_SPEED_MS[demoPlayerState.speed] || 800;
    demoPlayerState.timerId = setInterval(advance, intervalMs);
  }
}

function restoreSavedGraphSchedule() {
  pauseDemoPlayback();
  clearDemoGraphHighlights();
  demoPlayerState.active = false;
  demoPlayerState.stepIndex = 0;
  demoPlayerState.shiftByNode = {};
  applyColoringToCytoscape(currentShiftByNode);
  renderGraphLegend();
  const narrationEl = document.getElementById("demo-step-narration");
  if (narrationEl) {
    narrationEl.textContent = formatDemoStepNarration(
      null,
      demoPlayerState.steps.length,
      demoPlayerState.algorithm,
      demoPlayerState.result
    );
  }
  updateDemoPlayerControls();
}

/**
 * Gọi API phân phòng FFD & lưu lịch thi vào CSDL theo thuật toán đang chọn trên thanh mô phỏng.
 */
async function saveCurrentAlgorithmSchedule() {
  if (isSchedulingRunning) return null;
  if (activeExamStatus === "cong_bo") {
    showGraphFeedback(
      "Kỳ thi đang ở trạng thái Công bố. Vui lòng bấm 'Hủy công bố' trước khi lưu lịch mới.",
      "error"
    );
    return null;
  }

  const examId = activeExamId;
  if (examId === null || examId === undefined || String(examId).trim() === "") {
    showGraphFeedback("Vui lòng chọn kỳ thi hợp lệ từ máy chủ trước khi lưu lịch thi.", "error");
    return null;
  }

  pauseDemoPlayback();
  const chosenAlgo = demoPlayerState.algorithm === "WELSH_POWELL" ? "WELSH_POWELL" : "DSATUR";
  activeAlgorithm = chosenAlgo;
  const algoName = chosenAlgo === "WELSH_POWELL" ? "Welsh-Powell" : "DSatur";

  isSchedulingRunning = true;
  updateDemoPlayerControls();
  updatePublishButtonState();

  try {
    let payload = null;
    if (typeof apiFetch === "function") {
      payload = await apiFetch(`/exams/${encodeURIComponent(examId)}/schedule`, {
        method: "POST",
        body: { algorithm: chosenAlgo },
      });
    } else if (typeof fetch === "function") {
      const token = typeof getAccessToken === "function" ? getAccessToken() : null;
      const headers = {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      };
      const response = await fetch(`/api/v1/exams/${encodeURIComponent(examId)}/schedule`, {
        method: "POST",
        headers,
        body: JSON.stringify({ algorithm: chosenAlgo }),
      });
      payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(
          payload.detail || payload.message || `Không thể lưu lịch thi (HTTP ${response.status}).`
        );
      }
    }

    const refreshedGraph = await fetchAndRenderExamGraph(examId);
    if (!refreshedGraph && typeof runAutoSchedule === "function") {
      runAutoSchedule();
    }

    activeExamStatus = "da_xep_lich";
    graphExamOptions = graphExamOptions.map((item) =>
      String(item.id) === String(examId) ? { ...item, trang_thai: activeExamStatus } : item
    );

    const shiftCount =
      payload && (payload.so_ca_thi ?? payload.chromatic_number ?? payload.total_shifts);
    const suffix = shiftCount ? ` (${shiftCount} ca thi)` : "";
    showGraphFeedback(
      `Đã lưu lịch thi thành công bằng ${algoName}${suffix}. Bạn có thể bấm 'Công bố lịch thi' cho sinh viên.`,
      "success"
    );
    return payload;
  } catch (err) {
    const errMsg =
      err && err.message
        ? err.message
        : "Lỗi kết nối máy chủ khi lưu lịch thi. Vui lòng thử lại.";
    showGraphFeedback(String(errMsg), "error");
    return null;
  } finally {
    isSchedulingRunning = false;
    updateDemoPlayerControls();
    updatePublishButtonState();
  }
}

function stopColoringSimulation(restoreColors = true) {
  if (simulationTimerId !== null && typeof clearInterval === "function") {
    clearInterval(simulationTimerId);
    simulationTimerId = null;
  }
  if (restoreColors) {
    applyColoringToCytoscape(currentShiftByNode);
    renderGraphLegend();
  }
}

/**
 * Chuyển đổi thuật toán tô màu (DSATUR hoặc WELSH_POWELL) và tự động chạy mô phỏng tô màu từng bước.
 * @param {"DSATUR"|"WELSH_POWELL"} algo
 */
function selectGraphAlgorithm(algo) {
  activeAlgorithm = algo === "WELSH_POWELL" ? "WELSH_POWELL" : "DSATUR";
  updateAlgorithmButtons();
  return startColoringSimulation();
}

/**
 * Thực thi thuật toán xếp lịch (tô màu đồ thị + kiểm chứng) và cập nhật giao diện ngay lập tức.
 */
function runAutoSchedule() {
  stopColoringSimulation(false);
  const result = computeGraphColoring(activeAlgorithm);
  currentShiftByNode = result.shiftByNode;
  activeShiftFilter = null;
  activeFocusedNodeId = null;
  activeFocusedEdgeId = null;

  applyColoringToCytoscape(currentShiftByNode);
  if (cyInstance && typeof cyInstance.elements === "function") {
    const all = cyInstance.elements();
    all.removeClass("dimmed highlighted");
    if (typeof all.unselect === "function") all.unselect();
  }
  renderGraphLegend();
  updateClearFocusButtonVisibility();

  const firstNode = getGraphNodesList()[0];
  const selectedId = activeFocusedNodeId || (firstNode ? firstNode.data.id : "COMP1701");
  renderNodeInspector(selectedId);

  const algoLabel = activeAlgorithm === "WELSH_POWELL" ? "Welsh-Powell" : "DSatur";
  setStatusBannerText(
    `Đã xếp lịch bằng ${algoLabel}: ${getGraphNodesList().length} môn, χ(G) = ${result.chromaticNumber} ca, ${result.conflicts} xung đột`
  );
  return result;
}

/**
 * Chạy mô phỏng quá trình tô màu từng đỉnh theo thứ tự thuật toán đang chọn.
 */
function startColoringSimulation() {
  stopColoringSimulation(false);

  const result = computeGraphColoring(activeAlgorithm);
  currentShiftByNode = result.shiftByNode;
  activeShiftFilter = null;
  activeFocusedNodeId = null;
  activeFocusedEdgeId = null;
  if (cyInstance && typeof cyInstance.elements === "function") {
    const all = cyInstance.elements();
    all.removeClass("dimmed highlighted");
    if (typeof all.unselect === "function") all.unselect();
  }
  updateClearFocusButtonVisibility();

  const partialMap = {};
  applyColoringToCytoscape(partialMap);
  const algoLabel = activeAlgorithm === "WELSH_POWELL" ? "Welsh-Powell" : "DSatur";
  setStatusBannerText(`Đang mô phỏng ${algoLabel} (0/${result.steps.length} đỉnh)...`);

  let stepIdx = 0;
  const runNextStep = () => {
    if (stepIdx >= result.steps.length) {
      stopColoringSimulation(true);
      setStatusBannerText(
        `Hoàn tất ${algoLabel}: ${result.steps.length}/${result.steps.length} đỉnh, χ(G) = ${result.chromaticNumber} ca, ${result.conflicts} xung đột`
      );
      return;
    }
    const cur = result.steps[stepIdx];
    partialMap[cur.nodeId] = cur.shift;
    applyColoringToCytoscape(partialMap);
    renderNodeInspector(cur.nodeId);
    setStatusBannerText(
      `${algoLabel} - Bước ${cur.step}/${result.steps.length}: Tô ${cur.nodeId} (deg=${cur.degree}) -> Ca ${cur.shift}`
    );
    stepIdx += 1;
  };

  runNextStep();
  if (typeof setInterval === "function") {
    simulationTimerId = setInterval(runNextStep, 450);
  }
  return result;
}

function syncGraphExamSelectors(academicYear, preferredExamCode) {
  const yearSelect = document.getElementById("graph-year-select");
  const examSelect = document.getElementById("graph-exam-select");

  if (!Array.isArray(graphExamOptions) || graphExamOptions.length === 0) {
    if (yearSelect && typeof yearSelect.replaceChildren === "function") {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "Chưa có năm học";
      yearSelect.replaceChildren(opt);
    }
    if (examSelect && typeof examSelect.replaceChildren === "function") {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "Chưa có kỳ thi";
      examSelect.replaceChildren(opt);
    }
    return activeExamCode;
  }

  const years = Array.from(new Set(graphExamOptions.map((item) => item.nam_hoc))).sort((a, b) =>
    b.localeCompare(a)
  );
  const activeYear = years.includes(academicYear) ? academicYear : years[0];
  const examsInYear = graphExamOptions.filter((item) => item.nam_hoc === activeYear);
  const matched =
    examsInYear.find(
      (item) =>
        item.ma_ky_thi === preferredExamCode ||
        (item.id !== undefined && String(item.id) === String(preferredExamCode))
    ) ||
    examsInYear[0] ||
    graphExamOptions[0];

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

  if (examSelect && typeof examSelect.replaceChildren === "function") {
    examSelect.replaceChildren();
    examsInYear.forEach((ex) => {
      const opt = document.createElement("option");
      opt.value = ex.ma_ky_thi;
      opt.textContent = ex.label;
      if (ex.ma_ky_thi === matched.ma_ky_thi) opt.selected = true;
      examSelect.appendChild(opt);
    });
    examSelect.value = matched.ma_ky_thi;
  }

  activeExamCode = matched.ma_ky_thi;
  activeExamId = matched.id !== undefined && matched.id !== null ? matched.id : null;
  activeExamStatus = matched.trang_thai || "khoi_tao";
  if (typeof updatePublishButtonState === "function") {
    updatePublishButtonState();
  }
  return activeExamCode;
}

function handleGraphYearChange() {
  const yearSelect = document.getElementById("graph-year-select");
  const selectedYear = yearSelect && yearSelect.value ? yearSelect.value : "2026 - 2027";
  syncGraphExamSelectors(selectedYear, "");
  if (activeExamId !== null && (typeof apiFetch === "function" || typeof fetch === "function")) {
    return fetchAndRenderExamGraph(activeExamId);
  }
  return runAutoSchedule();
}

function handleGraphExamChange() {
  const examSelect = document.getElementById("graph-exam-select");
  if (examSelect && examSelect.value) {
    activeExamCode = examSelect.value;
    const matched = graphExamOptions.find((item) => item.ma_ky_thi === activeExamCode);
    activeExamId = matched && matched.id !== undefined && matched.id !== null ? matched.id : null;
    activeExamStatus = matched && matched.trang_thai ? matched.trang_thai : "khoi_tao";
    if (typeof updatePublishButtonState === "function") {
      updatePublishButtonState();
    }
  }
  if (activeExamId !== null && (typeof apiFetch === "function" || typeof fetch === "function")) {
    return fetchAndRenderExamGraph(activeExamId);
  }
  return runAutoSchedule();
}

const GRAPH_MIN_ZOOM = 0.4;
const GRAPH_MAX_ZOOM = 2.0;
const GRAPH_ZOOM_STEP = 0.1;

function updateZoomStatusLabel() {
  if (!cyInstance || typeof cyInstance.zoom !== "function") return;
  const pct = Math.round(cyInstance.zoom() * 100);
  const clampedPct = Math.max(
    Math.round(GRAPH_MIN_ZOOM * 100),
    Math.min(Math.round(GRAPH_MAX_ZOOM * 100), pct)
  );
  const zoomLabel = document.getElementById("graph-zoom-label");
  if (zoomLabel) {
    zoomLabel.textContent = `${clampedPct}%`;
  }
  const zoomSlider = document.getElementById("graph-zoom-slider");
  if (zoomSlider) {
    zoomSlider.value = String(clampedPct);
  }
}

function setGraphZoomLevel(level) {
  if (!cyInstance || typeof cyInstance.zoom !== "function") return;
  const clamped = Math.max(GRAPH_MIN_ZOOM, Math.min(GRAPH_MAX_ZOOM, Number(level) || 1));
  cyInstance.zoom({
    level: clamped,
    renderedPosition: {
      x: (cyInstance.width ? cyInstance.width() : 600) / 2,
      y: (cyInstance.height ? cyInstance.height() : 500) / 2,
    },
  });
  updateZoomStatusLabel();
}

function setGraphZoomPercent(percentValue) {
  const num = Number(percentValue);
  if (!Number.isFinite(num)) return;
  setGraphZoomLevel(num / 100);
}

function zoomInGraph() {
  if (!cyInstance || typeof cyInstance.zoom !== "function") return;
  const next = Math.round((cyInstance.zoom() + GRAPH_ZOOM_STEP) * 100) / 100;
  setGraphZoomLevel(next);
}

function zoomOutGraph() {
  if (!cyInstance || typeof cyInstance.zoom !== "function") return;
  const next = Math.round((cyInstance.zoom() - GRAPH_ZOOM_STEP) * 100) / 100;
  setGraphZoomLevel(next);
}

function resetGraphView() {
  if (!cyInstance) return;
  if (typeof cyInstance.fit === "function") {
    cyInstance.fit(undefined, 28);
  }
  updateZoomStatusLabel();
}

const INSPECTOR_CORNER_STORAGE_KEY = "https_graph_inspector_corner";
const INSPECTOR_CORNER_CLASSES = {
  "top-right": ["top-4", "right-4"],
  "top-left": ["top-4", "left-4"],
  "bottom-left": ["bottom-14", "left-4"],
  "bottom-right": ["bottom-14", "right-4"],
};
const ALL_INSPECTOR_POSITION_CLASSES = ["top-4", "right-4", "left-4", "bottom-14"];
let inspectorDragInitialized = false;

/**
 * Xác định góc gần nhất trong 4 góc của khung đồ thị dựa trên vị trí tâm bảng Inspector.
 */
function resolveNearestInspectorCorner(panelLeft, panelTop, panelWidth, panelHeight, stageWidth, stageHeight) {
  const centerX = Number(panelLeft || 0) + Number(panelWidth || 0) / 2;
  const centerY = Number(panelTop || 0) + Number(panelHeight || 0) / 2;
  const isRight = centerX >= Number(stageWidth || 0) / 2;
  const isBottom = centerY >= Number(stageHeight || 0) / 2;
  if (isBottom) {
    return isRight ? "bottom-right" : "bottom-left";
  }
  return isRight ? "top-right" : "top-left";
}

/**
 * Cố định bảng Inspector vào một trong 4 góc (top-right, top-left, bottom-left, bottom-right).
 */
function snapInspectorToCorner(corner, persist = true) {
  const validCorner = INSPECTOR_CORNER_CLASSES[corner] ? corner : "top-right";
  const panel = document.getElementById("graph-inspector-panel");
  if (panel) {
    if (panel.style) {
      panel.style.left = "";
      panel.style.top = "";
      panel.style.right = "";
      panel.style.bottom = "";
    }
    if (panel.classList) {
      panel.classList.remove("is-dragging", ...ALL_INSPECTOR_POSITION_CLASSES);
      panel.classList.add(...INSPECTOR_CORNER_CLASSES[validCorner]);
    }
    if (typeof panel.setAttribute === "function") {
      panel.setAttribute("data-corner", validCorner);
    }
  }
  if (persist && typeof localStorage !== "undefined") {
    try {
      localStorage.setItem(INSPECTOR_CORNER_STORAGE_KEY, validCorner);
    } catch (_err) {
      // Bỏ qua lỗi quota hoặc chế độ riêng tư
    }
  }
  return validCorner;
}

/**
 * Kích hoạt tính năng kéo thả bảng Inspector và tự hút vào góc gần nhất trong khung đồ thị.
 */
function initInspectorCornerDrag() {
  const panel = document.getElementById("graph-inspector-panel");
  const handle = document.getElementById("graph-inspector-drag-handle");
  const stage = document.getElementById("graph-canvas-stage");

  let savedCorner = "top-right";
  if (typeof localStorage !== "undefined") {
    try {
      const stored = localStorage.getItem(INSPECTOR_CORNER_STORAGE_KEY);
      if (stored && INSPECTOR_CORNER_CLASSES[stored]) {
        savedCorner = stored;
      }
    } catch (_err) {
      savedCorner = "top-right";
    }
  }
  snapInspectorToCorner(savedCorner, false);

  if (inspectorDragInitialized || !panel || !handle || !stage) return;
  if (typeof handle.addEventListener !== "function") return;
  inspectorDragInitialized = true;

  handle.addEventListener("pointerdown", (startEvent) => {
    if (startEvent.pointerType === "mouse" && startEvent.button !== 0) return;
    if (typeof startEvent.preventDefault === "function") startEvent.preventDefault();
    if (typeof startEvent.stopPropagation === "function") startEvent.stopPropagation();

    const stageRect = stage.getBoundingClientRect();
    const panelRect = panel.getBoundingClientRect();
    const offsetX = startEvent.clientX - panelRect.left;
    const offsetY = startEvent.clientY - panelRect.top;

    let currentLeft = panelRect.left - stageRect.left;
    let currentTop = panelRect.top - stageRect.top;

    if (panel.classList) {
      panel.classList.remove(...ALL_INSPECTOR_POSITION_CLASSES);
      panel.classList.add("is-dragging");
    }
    if (panel.style) {
      panel.style.left = `${currentLeft}px`;
      panel.style.top = `${currentTop}px`;
      panel.style.right = "auto";
      panel.style.bottom = "auto";
    }

    const onPointerMove = (moveEvent) => {
      const maxLeft = Math.max(8, stageRect.width - panelRect.width - 8);
      const maxTop = Math.max(8, stageRect.height - panelRect.height - 8);
      currentLeft = Math.min(maxLeft, Math.max(8, moveEvent.clientX - stageRect.left - offsetX));
      currentTop = Math.min(maxTop, Math.max(8, moveEvent.clientY - stageRect.top - offsetY));
      if (panel.style) {
        panel.style.left = `${currentLeft}px`;
        panel.style.top = `${currentTop}px`;
      }
    };

    const onPointerEnd = () => {
      if (typeof window !== "undefined" && typeof window.removeEventListener === "function") {
        window.removeEventListener("pointermove", onPointerMove);
        window.removeEventListener("pointerup", onPointerEnd);
        window.removeEventListener("pointercancel", onPointerEnd);
      }
      const nextCorner = resolveNearestInspectorCorner(
        currentLeft,
        currentTop,
        panelRect.width,
        panelRect.height,
        stageRect.width,
        stageRect.height
      );
      snapInspectorToCorner(nextCorner, true);
    };

    if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
      window.addEventListener("pointermove", onPointerMove);
      window.addEventListener("pointerup", onPointerEnd);
      window.addEventListener("pointercancel", onPointerEnd);
    }
  });
}

let activeGraphLayout = "concentric";

const GRAPH_LAYOUT_LABELS = {
  concentric: "Concentric",
  cose: "CoSE",
  circle: "Circle",
  grid: "Grid",
};

function getConcentricLayoutOptions() {
  return {
    name: "concentric",
    animate: false,
    padding: 32,
    avoidOverlap: true,
    minNodeSpacing: 84,
    spacingFactor: 1.25,
    equidistant: false,
    startAngle: (3 / 2) * Math.PI,
    concentric: (node) => {
      const deg = node && typeof node.data === "function" ? Number(node.data("degree") || 0) : 0;
      return deg >= 4 ? 2 : 1;
    },
    levelWidth: () => 1,
  };
}

function getGraphLayoutOptions(layoutName = activeGraphLayout) {
  const normalized = String(layoutName || "concentric").toLowerCase();
  if (normalized === "cose") {
    return {
      name: "cose",
      animate: true,
      animationDuration: 350,
      padding: 36,
      nodeRepulsion: 8000,
      idealEdgeLength: 110,
      gravity: 0.35,
    };
  }
  if (normalized === "circle") {
    return {
      name: "circle",
      animate: false,
      padding: 32,
      avoidOverlap: true,
      spacingFactor: 1.35,
    };
  }
  if (normalized === "grid") {
    return {
      name: "grid",
      animate: false,
      padding: 32,
      avoidOverlap: true,
      condense: false,
    };
  }
  return getConcentricLayoutOptions();
}

function updateLayoutFilterButtons() {
  const layoutKeys = ["concentric", "cose", "circle", "grid"];
  const activeClass =
    "px-2.5 py-1 rounded-md text-xs font-semibold bg-slate-900 text-white transition cursor-pointer";
  const inactiveClass =
    "px-2.5 py-1 rounded-md text-xs font-medium text-slate-700 hover:bg-white transition cursor-pointer";

  layoutKeys.forEach((key) => {
    const btn = document.getElementById(`btn-layout-${key}`);
    if (!btn) return;
    const isActive = activeGraphLayout === key;
    btn.className = isActive ? activeClass : inactiveClass;
    btn.setAttribute("aria-pressed", isActive ? "true" : "false");
  });
}

/**
 * Chuyển đổi bộ lọc bố cục đồ thị Cytoscape.js (Concentric, CoSE, Circle, Grid).
 * @param {"concentric"|"cose"|"circle"|"grid"} layoutName
 */
function setGraphLayout(layoutName) {
  const normalized = GRAPH_LAYOUT_LABELS[String(layoutName || "").toLowerCase()]
    ? String(layoutName).toLowerCase()
    : "concentric";
  activeGraphLayout = normalized;
  updateLayoutFilterButtons();

  const options = getGraphLayoutOptions(normalized);
  if (cyInstance && typeof cyInstance.layout === "function") {
    const layout = cyInstance.layout(options);
    if (layout && typeof layout.run === "function") {
      layout.run();
    }
    updateZoomStatusLabel();
  }

  setStatusBannerText(`Đã chuyển bố cục đồ thị: ${GRAPH_LAYOUT_LABELS[normalized]}`);
  return options;
}

/**
 * Chuẩn hóa dữ liệu JSON trả về từ GET /api/v1/exams/{id}/graph sang định dạng Cytoscape.js.
 * Hỗ trợ cả cấu trúc Cytoscape ({ elements / nodes, edges }) và cấu trúc phẳng từ backend.
 * @param {object|Array} payload
 */
function normalizeGraphApiPayload(payload) {
  let rawNodes = [];
  let rawEdges = [];

  if (Array.isArray(payload)) {
    rawNodes = payload.filter((el) => el && el.data && !el.data.source);
    rawEdges = payload.filter((el) => el && el.data && el.data.source);
  } else if (payload && typeof payload === "object") {
    if (Array.isArray(payload.elements)) {
      rawNodes = payload.elements.filter((el) => el && el.data && !el.data.source);
      rawEdges = payload.elements.filter((el) => el && el.data && el.data.source);
    } else if (payload.elements && typeof payload.elements === "object") {
      rawNodes = Array.isArray(payload.elements.nodes) ? payload.elements.nodes : [];
      rawEdges = Array.isArray(payload.elements.edges) ? payload.elements.edges : [];
    } else {
      rawNodes = Array.isArray(payload.nodes) ? payload.nodes : [];
      rawEdges = Array.isArray(payload.edges) ? payload.edges : [];
    }
  }

  const degreeCounts = {};
  const normalizedEdges = [];
  rawEdges.forEach((rawEdge, idx) => {
    const d = rawEdge && rawEdge.data ? rawEdge.data : rawEdge || {};
    const source = String(d.source ?? d.mon_u ?? d.from ?? "").trim();
    const target = String(d.target ?? d.mon_v ?? d.to ?? "").trim();
    if (!source || !target) return;

    const weight = Number(d.weight ?? d.trong_so_xung_dot ?? d.so_sv_chung ?? d.shared_students ?? 1);
    const safeWeight = Number.isFinite(weight) && weight > 0 ? weight : 1;
    const id = String(d.id || `e_${source}_${target}_${idx + 1}`);
    const weightLabel = String(safeWeight);

    degreeCounts[source] = (degreeCounts[source] || 0) + 1;
    degreeCounts[target] = (degreeCounts[target] || 0) + 1;

    normalizedEdges.push({
      data: {
        id,
        source,
        target,
        weight: safeWeight,
        weightLabel,
        labelOffsetX: 0,
        labelOffsetY: -12,
      },
    });
  });

  const metadata = {};
  const shiftByNode = {};
  const shiftColorOverrides = {};
  const normalizedNodes = [];
  const uniqueShifts = new Set();

  rawNodes.forEach((rawNode) => {
    const d = rawNode && rawNode.data ? rawNode.data : rawNode || {};
    const id = String(d.id ?? d.ma_mon ?? d.mon_hoc_id ?? "").trim();
    if (!id) return;

    const label = String(d.label ?? d.ma_mon ?? id);
    const rawShift = d.shift ?? d.stt_ca ?? d.ca_thi ?? d.color_index ?? 0;
    const shift = Number.isFinite(Number(rawShift)) && Number(rawShift) > 0 ? Number(rawShift) : 0;
    const apiColor = d.color || d.mau || d.hex_color || null;
    const apiBorderColor = d.borderColor || d.border_color || null;
    const palette = getShiftColorInfo(shift);
    const color = apiColor || palette.bg;
    const borderColor = apiBorderColor || palette.border;

    const rawDeg = Number(d.degree ?? d.deg ?? d.bac_dinh ?? 0);
    const degree = Number.isFinite(rawDeg) && rawDeg > 0 ? rawDeg : degreeCounts[id] || 0;

    const tenMon = String(d.ten_mon ?? d.name ?? label);
    const soSv = Number(d.so_sv ?? d.student_count ?? d.so_sinh_vien ?? 0) || 0;
    const rawRooms = d.rooms ?? d.phong_thi ?? d.phong;
    const rooms = Array.isArray(rawRooms)
      ? rawRooms.map((r) => String(r))
      : rawRooms
      ? [String(rawRooms)]
      : [];

    if (shift > 0) {
      uniqueShifts.add(shift);
      if (apiColor || d.shift_label || d.ten_ca || d.time_range || d.khung_gio) {
        shiftColorOverrides[shift] = {
          ...(shiftColorOverrides[shift] || {}),
          ...(apiColor ? { bg: apiColor } : {}),
          ...(apiBorderColor ? { border: apiBorderColor } : {}),
          ...(d.shift_label || d.ten_ca ? { label: String(d.shift_label || d.ten_ca) } : {}),
          ...(d.time_range || d.khung_gio ? { timeRange: String(d.time_range || d.khung_gio) } : {}),
        };
      }
    }

    shiftByNode[id] = shift;
    metadata[id] = {
      ten_mon: tenMon,
      so_sv: soSv,
      rooms,
    };

    normalizedNodes.push({
      data: {
        id,
        label,
        shift,
        degree,
        color,
        borderColor,
        ten_mon: tenMon,
        so_sv: soSv,
        rooms,
      },
    });
  });

  const algorithm =
    payload && !Array.isArray(payload) && (payload.algorithm === "WELSH_POWELL" || payload.algorithm === "DSATUR")
      ? payload.algorithm
      : null;

  return {
    elements: [...normalizedNodes, ...normalizedEdges],
    metadata,
    shiftByNode,
    shiftColorOverrides,
    nodesCount: normalizedNodes.length,
    edgesCount: normalizedEdges.length,
    chromaticNumber: uniqueShifts.size,
    algorithm,
  };
}

function computePerpendicularEdgeLabelOffset(sx, sy, tx, ty, weightLabel) {
  const dx = tx - sx;
  const dy = ty - sy;
  const len = Math.hypot(dx, dy);
  if (!Number.isFinite(len) || len < 1) {
    return { x: 0, y: -12 };
  }
  let nx = -dy / len;
  let ny = dx / len;
  if (ny > 0 || (ny === 0 && nx > 0)) {
    nx = -nx;
    ny = -ny;
  }
  const chars = String(weightLabel || "").length || 1;
  const halfW = chars * 4.2 + 4;
  const halfH = 7;
  const pad = 5;
  return {
    x: Math.round(nx * (halfW + pad) * 10) / 10,
    y: Math.round(ny * (halfH + pad) * 10) / 10,
  };
}

function updateEdgeLabelOffsets(cy, edgeCollection) {
  if (!cy) return;
  const edges =
    edgeCollection || (typeof cy.edges === "function" ? cy.edges() : null);
  if (!edges || typeof edges.forEach !== "function") return;

  edges.forEach((edge) => {
    if (
      !edge ||
      typeof edge.source !== "function" ||
      typeof edge.target !== "function" ||
      typeof edge.data !== "function"
    ) {
      return;
    }
    const src = edge.source();
    const tgt = edge.target();
    if (
      !src ||
      !tgt ||
      typeof src.position !== "function" ||
      typeof tgt.position !== "function"
    ) {
      return;
    }
    const sp = src.position();
    const tp = tgt.position();
    if (!sp || !tp) return;
    const offset = computePerpendicularEdgeLabelOffset(
      sp.x,
      sp.y,
      tp.x,
      tp.y,
      edge.data("weightLabel")
    );
    edge.data("labelOffsetX", offset.x);
    edge.data("labelOffsetY", offset.y);
  });
}

function attachCytoscapeEventHandlers(cy) {
  if (!cy || typeof cy.on !== "function") return;
  cy.on("tap", "node", (evt) => {
    const id = evt && evt.target && typeof evt.target.id === "function" ? evt.target.id() : null;
    if (id) {
      focusGraphNode(id);
      if (typeof openGraphNodeModal === "function") {
        openGraphNodeModal(id);
      }
    }
  });
  cy.on("tap", "edge", (evt) => {
    if (simulationTimerId !== null) {
      stopColoringSimulation(true);
    }
    if (typeof focusGraphEdge === "function" && evt && evt.target) {
      focusGraphEdge(evt.target);
      return;
    }
    const data = evt && evt.target && typeof evt.target.data === "function" ? evt.target.data() : null;
    if (data) renderEdgeInspector(data);
  });
  cy.on("tap", (evt) => {
    if (evt && evt.target === cy) {
      clearGraphHighlight();
    }
  });
  cy.on("zoom", () => {
    updateZoomStatusLabel();
  });
  cy.on("layoutstop", () => {
    updateEdgeLabelOffsets(cy);
  });
  cy.on("position", "node", (evt) => {
    const node = evt && evt.target;
    if (node && typeof node.connectedEdges === "function") {
      updateEdgeLabelOffsets(cy, node.connectedEdges());
    }
  });
}

function applyGraphElementsToCytoscape(elements) {
  const container = document.getElementById("cy");
  if (
    cyInstance &&
    typeof cyInstance.elements === "function" &&
    typeof cyInstance.add === "function"
  ) {
    cyInstance.elements().remove();
    if (elements.length) {
      cyInstance.add(elements);
      if (typeof cyInstance.layout === "function") {
        const layout = cyInstance.layout(getGraphLayoutOptions(activeGraphLayout));
        if (layout && typeof layout.run === "function") {
          layout.run();
        }
      }
      updateEdgeLabelOffsets(cyInstance);
    }
    return cyInstance;
  }

  if (!container || typeof window.cytoscape !== "function") return null;
  if (cyInstance && typeof cyInstance.destroy === "function") {
    cyInstance.destroy();
  }
  cyInstance = window.cytoscape({
    container,
    elements,
    style: CYTOSCAPE_STYLE,
    layout: getGraphLayoutOptions(activeGraphLayout),
    minZoom: GRAPH_MIN_ZOOM,
    maxZoom: GRAPH_MAX_ZOOM,
    userZoomingEnabled: true,
    userPanningEnabled: true,
    boxSelectionEnabled: false,
  });
  attachCytoscapeEventHandlers(cyInstance);
  updateEdgeLabelOffsets(cyInstance);
  return cyInstance;
}

function renderGraphFromApiPayload(payload) {
  stopColoringSimulation(false);
  const normalized = normalizeGraphApiPayload(payload);

  currentGraphElements = normalized.elements;
  currentCourseMetadata = normalized.metadata;
  currentShiftByNode = normalized.shiftByNode;
  currentShiftColorOverrides = normalized.shiftColorOverrides;
  isSampleGraphMode = false;
  activeShiftFilter = null;
  activeFocusedNodeId = null;

  if (normalized.algorithm) {
    activeAlgorithm = normalized.algorithm;
    updateAlgorithmButtons();
  }

  applyGraphElementsToCytoscape(currentGraphElements);
  renderGraphLegend();
  updateClearFocusButtonVisibility();
  updateZoomStatusLabel();
  syncDemoPlayerWithGraph();

  const nodes = getGraphNodesList();
  if (nodes.length > 0) {
    const topNode = [...nodes].sort((a, b) => (b.data.degree || 0) - (a.data.degree || 0))[0];
    renderNodeInspector(topNode.data.id);
    const shiftText =
      normalized.chromaticNumber > 0
        ? `${normalized.chromaticNumber} ca thi`
        : "chưa tô màu ca thi";
    setStatusBannerText(
      `Đã tải đồ thị: ${normalized.nodesCount} môn, ${normalized.edgesCount} cạnh (${shiftText})`
    );
  } else {
    const headingEl = document.getElementById("graph-inspector-heading");
    const badgeEl = document.getElementById("graph-inspector-badge");
    const listEl = document.getElementById("graph-inspector-details");
    if (headingEl) headingEl.textContent = "Chưa có dữ liệu đồ thị";
    if (badgeEl) {
      badgeEl.className =
        "inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-100 text-slate-700";
      badgeEl.textContent = "0 môn thi";
    }
    if (listEl) listEl.replaceChildren();
    setStatusBannerText("Kỳ thi chưa có dữ liệu đăng ký môn thi để vẽ đồ thị.");
  }

  return normalized;
}

async function fetchGraphDataFromApi(examId) {
  const endpoint = `/exams/${encodeURIComponent(examId)}/graph`;
  if (typeof apiFetch === "function") {
    return apiFetch(endpoint);
  }
  if (typeof fetch !== "function") {
    throw new Error("Trình duyệt không hỗ trợ fetch.");
  }
  const token = typeof getAccessToken === "function" ? getAccessToken() : null;
  const headers = token ? { Authorization: `Bearer ${token}` } : {};
  const response = await fetch(`/api/v1${endpoint}`, { headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || data.message || `Không thể tải đồ thị (HTTP ${response.status}).`);
  }
  return data;
}

async function fetchAndRenderExamGraph(examId) {
  if (!examId) return null;
  const requestId = ++latestGraphRequestId;
  setStatusBannerText("Đang tải dữ liệu đồ thị từ máy chủ...");
  try {
    const payload = await fetchGraphDataFromApi(examId);
    if (requestId !== latestGraphRequestId) return null;
    return renderGraphFromApiPayload(payload);
  } catch (err) {
    if (requestId !== latestGraphRequestId) return null;
    const msg = err && err.message ? err.message : "Không thể tải đồ thị từ máy chủ.";
    setStatusBannerText(msg);
    return null;
  }
}

async function loadGraphExamsFromApi() {
  try {
    let exams = null;
    if (typeof apiFetch === "function") {
      exams = await apiFetch("/ky-thi");
    } else if (typeof fetch === "function") {
      const token = typeof getAccessToken === "function" ? getAccessToken() : null;
      const headers = token ? { Authorization: `Bearer ${token}` } : {};
      const response = await fetch("/api/v1/ky-thi", { headers });
      if (response.ok) {
        exams = await response.json();
      }
    }

    if (!Array.isArray(exams) || exams.length === 0) return null;

    graphExamOptions = exams.map((exam) => {
      const id = exam.id ?? exam.ky_thi_id ?? null;
      const code = exam.ma_ky_thi || `KYTHI_${id}`;
      const name = exam.ten_ky_thi || "Kỳ thi";
      const year = exam.nam_hoc || "2026 - 2027";
      return {
        id,
        ma_ky_thi: code,
        nam_hoc: year,
        trang_thai: exam.trang_thai || "khoi_tao",
        label: `${code} - ${name}`,
      };
    });

    const preferred =
      graphExamOptions.find((e) => e.ma_ky_thi === activeExamCode) || graphExamOptions[0];
    syncGraphExamSelectors(preferred.nam_hoc, preferred.ma_ky_thi);
    return activeExamId;
  } catch (_) {
    return null;
  }
}

async function loadGraphPageData() {
  const startRequestId = latestGraphRequestId;
  const examId = await loadGraphExamsFromApi();
  if (examId !== null && examId !== undefined && latestGraphRequestId === startRequestId) {
    return fetchAndRenderExamGraph(examId);
  }
  return null;
}

function initConflictGraph() {
  const container = document.getElementById("cy");
  if (!container || typeof window.cytoscape !== "function") return null;

  stopColoringSimulation(false);
  if (cyInstance && typeof cyInstance.destroy === "function") {
    cyInstance.destroy();
  }

  const fallback = document.getElementById("cy-fallback-svg");
  if (fallback) fallback.classList.add("hidden");

  syncGraphExamSelectors("2026 - 2027", activeExamCode);

  currentShiftByNode = Object.fromEntries(
    getGraphNodesList().map((n) => [n.data.id, n.data.shift])
  );

  cyInstance = window.cytoscape({
    container,
    elements: currentGraphElements,
    style: CYTOSCAPE_STYLE,
    layout: getGraphLayoutOptions(activeGraphLayout),
    minZoom: GRAPH_MIN_ZOOM,
    maxZoom: GRAPH_MAX_ZOOM,
    userZoomingEnabled: true,
    userPanningEnabled: true,
    boxSelectionEnabled: false,
  });

  attachCytoscapeEventHandlers(cyInstance);

  updateAlgorithmButtons();
  updateLayoutFilterButtons();
  renderGraphLegend();
  updateClearFocusButtonVisibility();
  if (typeof initInspectorCornerDrag === "function") {
    initInspectorCornerDrag();
  }
  const firstNode = getGraphNodesList()[0];
  if (firstNode) {
    renderNodeInspector(firstNode.data.id);
  }
  updateZoomStatusLabel();
  syncDemoPlayerWithGraph();

  if (typeof apiFetch === "function" || typeof fetch === "function") {
    loadGraphPageData();
  }
  return cyInstance;
}

let isSchedulingRunning = false;

const MODAL_ALGORITHM_LABELS = {
  DSATUR: "DSatur",
  WELSH_POWELL: "Welsh–Powell",
};

function syncModalAlgorithmSelection(algorithm) {
  const normalized = algorithm === "WELSH_POWELL" ? "WELSH_POWELL" : "DSATUR";
  activeAlgorithm = normalized;
  if (typeof updateAlgorithmButtons === "function") {
    updateAlgorithmButtons();
  }
  const radioDsatur = document.getElementById("algo-radio-dsatur");
  const radioWelsh = document.getElementById("algo-radio-welsh");
  if (radioDsatur) radioDsatur.checked = normalized === "DSATUR";
  if (radioWelsh) radioWelsh.checked = normalized === "WELSH_POWELL";
  return normalized;
}

function setScheduleModalMessage(elementId, message) {
  const el = document.getElementById(elementId);
  if (!el) return;
  if (!message) {
    el.textContent = "";
    el.classList.add("hidden");
    return;
  }
  el.textContent = message;
  el.classList.remove("hidden");
}

function setScheduleLoadingState(loading, algorithm = activeAlgorithm) {
  isSchedulingRunning = Boolean(loading);
  const normalized = algorithm === "WELSH_POWELL" ? "WELSH_POWELL" : "DSATUR";
  const algoName = MODAL_ALGORITHM_LABELS[normalized];

  const loadingBox = document.getElementById("schedule-loading-box");
  const loadingTitle = document.getElementById("schedule-loading-title");
  const submitBtn = document.getElementById("schedule-modal-submit");
  const submitSpinner = document.getElementById("schedule-submit-spinner");
  const submitLabel = document.getElementById("schedule-submit-label");
  const cancelBtn = document.getElementById("btn-cancel-schedule-modal");
  const closeBtn = document.getElementById("btn-close-schedule-modal");
  const examSelect = document.getElementById("schedule-exam-select");
  const radioDsatur = document.getElementById("algo-radio-dsatur");
  const radioWelsh = document.getElementById("algo-radio-welsh");

  if (loadingBox) {
    loadingBox.classList.toggle("hidden", !isSchedulingRunning);
  }
  if (loadingTitle) {
    loadingTitle.textContent = `Đang chạy thuật toán ${algoName}...`;
  }
  if (submitSpinner) {
    submitSpinner.classList.toggle("hidden", !isSchedulingRunning);
  }
  if (submitLabel) {
    submitLabel.textContent = isSchedulingRunning ? "Đang xếp lịch..." : "Bắt đầu xếp lịch";
  }

  [submitBtn, cancelBtn, closeBtn, examSelect, radioDsatur, radioWelsh].forEach((el) => {
    if (el) el.disabled = isSchedulingRunning;
  });
}

async function loadScheduleExams() {
  if (typeof getCurrentUser === "function") {
    const curUser = getCurrentUser();
    if (curUser && curUser.vai_tro && curUser.vai_tro !== "admin") return;
  }

  const selectEl = document.getElementById("schedule-exam-select");

  try {
    let exams = null;
    if (typeof apiFetch === "function") {
      exams = await apiFetch("/ky-thi");
    } else if (typeof fetch === "function") {
      const token = typeof getAccessToken === "function" ? getAccessToken() : null;
      const headers = token ? { Authorization: `Bearer ${token}` } : {};
      const response = await fetch("/api/v1/ky-thi", { headers });
      if (response.ok) {
        exams = await response.json();
      }
    }

    if (!Array.isArray(exams) || exams.length === 0) return;

    graphExamOptions = exams.map((exam) => {
      const id = exam.id ?? exam.ky_thi_id ?? "";
      const code = exam.ma_ky_thi || `KYTHI_${id}`;
      const name = exam.ten_ky_thi || "Kỳ thi";
      return {
        id,
        ma_ky_thi: code,
        nam_hoc: deriveGraphAcademicYear(exam.ngay_bat_dau),
        label: `${code}: ${name}`,
      };
    });
    syncGraphExamSelectors(graphExamOptions[0].nam_hoc, activeExamCode);

    if (!selectEl) return;
    const currentVal = selectEl.value;
    selectEl.replaceChildren();
    exams.forEach((exam) => {
      const opt = document.createElement("option");
      const id = exam.id ?? exam.ky_thi_id ?? "";
      const code = exam.ma_ky_thi || `KYTHI_${id}`;
      const name = exam.ten_ky_thi || "Kỳ thi";
      opt.value = String(id);
      opt.textContent = `${code}: ${name}`;
      selectEl.appendChild(opt);
    });

    if (currentVal && Array.from(selectEl.options).some((o) => o.value === currentVal)) {
      selectEl.value = currentVal;
    } else if (selectEl.options.length > 0) {
      selectEl.value = selectEl.options[0].value;
    }
  } catch (_) {
    // Giữ nguyên danh sách mặc định khi chưa kết nối backend
  }
}

function openScheduleModal() {
  const modal = document.getElementById("schedule-run-modal");
  if (!modal) return;

  setScheduleModalMessage("schedule-form-error", "");
  setScheduleModalMessage("schedule-form-status", "");
  setScheduleLoadingState(false, activeAlgorithm);
  syncModalAlgorithmSelection(activeAlgorithm);

  modal.classList.remove("hidden");
  if (document.body && document.body.classList) {
    document.body.classList.add("overflow-hidden");
  }
  if (typeof window !== "undefined" && window.httpsMotion && typeof window.httpsMotion.animateModalOpen === "function") {
    window.httpsMotion.animateModalOpen(modal);
  }

  loadScheduleExams();
}

function closeScheduleModal() {
  if (isSchedulingRunning) return;
  const modal = document.getElementById("schedule-run-modal");
  if (!modal) return;
  if (typeof window !== "undefined" && window.httpsMotion && typeof window.httpsMotion.killModalTweens === "function") {
    window.httpsMotion.killModalTweens(modal);
  }
  modal.classList.add("hidden");
  if (document.body && document.body.classList) {
    document.body.classList.remove("overflow-hidden");
  }
}

function handleScheduleModalBackdropClick(event) {
  if (event && event.target && event.target.id === "schedule-run-modal") {
    closeScheduleModal();
  }
}

async function submitScheduleRun(event) {
  if (event && typeof event.preventDefault === "function") {
    event.preventDefault();
  }
  if (isSchedulingRunning) return null;

  const examSelect = document.getElementById("schedule-exam-select");
  const radioWelsh = document.getElementById("algo-radio-welsh");
  const examId = examSelect ? String(examSelect.value || "").trim() : "";
  const chosenAlgo =
    radioWelsh && radioWelsh.checked
      ? "WELSH_POWELL"
      : activeAlgorithm === "WELSH_POWELL"
      ? "WELSH_POWELL"
      : "DSATUR";

  setScheduleModalMessage("schedule-form-error", "");
  setScheduleModalMessage("schedule-form-status", "");

  if (!examId) {
    setScheduleModalMessage("schedule-form-error", "Vui lòng chọn kỳ thi cần xếp lịch.");
    return null;
  }

  syncModalAlgorithmSelection(chosenAlgo);
  setScheduleLoadingState(true, chosenAlgo);

  try {
    let payload = null;
    if (typeof apiFetch === "function") {
      payload = await apiFetch(`/exams/${encodeURIComponent(examId)}/schedule`, {
        method: "POST",
        body: { algorithm: chosenAlgo },
      });
    } else {
      const token = typeof getAccessToken === "function" ? getAccessToken() : null;
      const headers = {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      };
      const response = await fetch(`/api/v1/exams/${encodeURIComponent(examId)}/schedule`, {
        method: "POST",
        headers,
        body: JSON.stringify({ algorithm: chosenAlgo }),
      });
      payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail =
          payload.detail ||
          payload.message ||
          `Không thể chạy xếp lịch (HTTP ${response.status}).`;
        setScheduleModalMessage("schedule-form-error", String(detail));
        return null;
      }
    }

    const refreshedGraph = await fetchAndRenderExamGraph(examId);
    if (!refreshedGraph && typeof runAutoSchedule === "function") {
      runAutoSchedule();
    }
    if (activeExamStatus !== "cong_bo") {
      activeExamStatus = "da_xep_lich";
      graphExamOptions = graphExamOptions.map((item) =>
        String(item.id) === String(examId) ? { ...item, trang_thai: activeExamStatus } : item
      );
      if (typeof updatePublishButtonState === "function") {
        updatePublishButtonState();
      }
    }
    hideGraphFeedback();
    const algoName = MODAL_ALGORITHM_LABELS[chosenAlgo];
    const shiftCount =
      payload && (payload.so_ca_thi ?? payload.chromatic_number ?? payload.total_shifts);
    const suffix = shiftCount ? ` (${shiftCount} ca thi)` : "";
    setScheduleModalMessage(
      "schedule-form-status",
      `Đã xếp lịch thành công bằng ${algoName}${suffix}.`
    );
    return payload;
  } catch (err) {
    const errMsg =
      err && err.message
        ? err.message
        : "Lỗi kết nối máy chủ khi chạy xếp lịch. Vui lòng thử lại.";
    setScheduleModalMessage("schedule-form-error", String(errMsg));
    return null;
  } finally {
    setScheduleLoadingState(false, chosenAlgo);
  }
}

/**
 * Mở modal chi tiết môn thi khi người dùng click vào một đỉnh (node) trên Cytoscape.js.
 * Hiển thị tên môn, mã môn, số SV đăng ký, bậc đỉnh deg(v), ca/phòng thi và danh sách đỉnh kề.
 * @param {string} nodeId
 */
function openGraphNodeModal(nodeId) {
  const modal = document.getElementById("graph-node-modal");
  const nodeEntry = currentGraphElements.find(
    (el) => el.data && el.data.id === nodeId && !el.data.source
  );
  if (!modal || !nodeEntry) return null;

  const shift = getNodeShift(nodeId);
  const shiftInfo = getShiftColorInfo(shift);
  const meta = currentCourseMetadata[nodeId] || {
    ten_mon: nodeEntry.data.ten_mon || nodeEntry.data.label || nodeId,
    so_sv: Number(nodeEntry.data.so_sv || 0),
    rooms: Array.isArray(nodeEntry.data.rooms) ? nodeEntry.data.rooms : [],
  };
  const adjEdges = getAdjacentEdgesForNode(nodeId);
  const degree = adjEdges.length || Number(nodeEntry.data.degree || 0);

  const titleEl = document.getElementById("node-modal-title");
  const badgeEl = document.getElementById("node-modal-shift-badge");
  const codeEl = document.getElementById("node-modal-code");
  const studentsEl = document.getElementById("node-modal-students");
  const degreeEl = document.getElementById("node-modal-degree");
  const shiftTimeEl = document.getElementById("node-modal-shift-time");
  const roomsEl = document.getElementById("node-modal-rooms");
  const neighborsEl = document.getElementById("node-modal-neighbors");

  if (titleEl) titleEl.textContent = meta.ten_mon;
  if (badgeEl) {
    badgeEl.className = `inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ${shiftInfo.badgeClass}`;
    badgeEl.textContent = shiftInfo.label;
  }
  if (codeEl) codeEl.textContent = nodeId;
  if (studentsEl) studentsEl.textContent = `${meta.so_sv} SV`;
  if (degreeEl) degreeEl.textContent = String(degree);
  if (shiftTimeEl) {
    shiftTimeEl.textContent = shiftInfo.timeRange
      ? `${shiftInfo.label} (${shiftInfo.timeRange})`
      : shiftInfo.label;
  }
  if (roomsEl) {
    roomsEl.textContent =
      meta.rooms && meta.rooms.length ? meta.rooms.join(", ") : "Chưa phân phòng";
  }

  if (neighborsEl && typeof neighborsEl.replaceChildren === "function") {
    neighborsEl.replaceChildren();
    if (adjEdges.length === 0) {
      const emptyLi = document.createElement("li");
      emptyLi.className = "px-3 py-2.5 text-slate-500 text-center";
      emptyLi.textContent = "Không có môn thi xung đột (đỉnh cô lập, deg = 0)";
      neighborsEl.appendChild(emptyLi);
    } else {
      adjEdges.forEach((edge) => {
        const neighborId = edge.data.source === nodeId ? edge.data.target : edge.data.source;
        const nbMeta = currentCourseMetadata[neighborId];
        const nbShift = getNodeShift(neighborId);
        const nbShiftInfo = getShiftColorInfo(nbShift);

        const li = document.createElement("li");
        li.className = "flex items-center justify-between gap-2 px-3 py-2 hover:bg-white transition";

        const leftBtn = document.createElement("button");
        leftBtn.type = "button";
        leftBtn.className = "text-left min-w-0 flex-1 cursor-pointer";
        leftBtn.onclick = () => {
          focusGraphNode(neighborId);
          openGraphNodeModal(neighborId);
        };

        const codeSpan = document.createElement("span");
        codeSpan.className = "font-mono font-bold text-slate-900 mr-1.5";
        codeSpan.textContent = neighborId;

        const nameSpan = document.createElement("span");
        nameSpan.className = "text-slate-600";
        nameSpan.textContent = nbMeta ? nbMeta.ten_mon : "";

        leftBtn.append(codeSpan, nameSpan);

        const rightWrap = document.createElement("div");
        rightWrap.className = "flex items-center gap-1.5 shrink-0";

        const weightSpan = document.createElement("span");
        weightSpan.className = "text-[11px] font-medium text-slate-500 tabular-nums";
        weightSpan.textContent = `${edge.data.weight || 0} SV chung`;

        const shiftBadge = document.createElement("span");
        shiftBadge.className = `px-2 py-0.5 rounded-full text-[10px] font-semibold ${nbShiftInfo.badgeClass}`;
        shiftBadge.textContent = nbShiftInfo.label;

        rightWrap.append(weightSpan, shiftBadge);
        li.append(leftBtn, rightWrap);
        neighborsEl.appendChild(li);
      });
    }
  }

  modal.classList.remove("hidden");
  if (document.body && document.body.classList) {
    document.body.classList.add("overflow-hidden");
  }
  return { nodeId, degree, so_sv: meta.so_sv, shift };
}

function closeGraphNodeModal() {
  const modal = document.getElementById("graph-node-modal");
  if (!modal) return;
  modal.classList.add("hidden");
  const scheduleModal = document.getElementById("schedule-run-modal");
  const isScheduleOpen =
    scheduleModal && scheduleModal.classList && !scheduleModal.classList.contains("hidden");
  if (!isScheduleOpen && document.body && document.body.classList) {
    document.body.classList.remove("overflow-hidden");
  }
}

function handleGraphNodeModalBackdropClick(event) {
  if (event && event.target && event.target.id === "graph-node-modal") {
    closeGraphNodeModal();
  }
}

function updatePublishButtonState() {
  const btn = document.getElementById("btn-publish-schedule");
  const labelEl = document.getElementById("btn-publish-schedule-label");
  const unpubBtn = document.getElementById("btn-unpublish-schedule");
  const runBtn = document.getElementById("btn-run-schedule");

  const isPublished = activeExamStatus === "cong_bo";
  if (btn) {
    btn.disabled = isPublishingSchedule || isPublished;
    btn.setAttribute("aria-pressed", isPublished ? "true" : "false");
  }
  if (unpubBtn && unpubBtn.classList) {
    unpubBtn.classList.toggle("hidden", !isPublished);
    unpubBtn.disabled = isPublishingSchedule;
  }
  if (runBtn) {
    runBtn.disabled = isPublished || isPublishingSchedule;
    runBtn.title = isPublished
      ? "Kỳ thi đang Công bố. Hãy Hủy công bố trước khi chạy xếp lịch lại."
      : "";
  }

  if (labelEl) {
    if (isPublishingSchedule) {
      labelEl.textContent = "Đang công bố...";
    } else if (isPublished) {
      labelEl.textContent = "Đã công bố";
    } else {
      labelEl.textContent = "Công bố lịch thi";
    }
  }
  updateDemoPlayerControls();
}

async function unpublishCurrentExamSchedule() {
  if (isPublishingSchedule) return null;
  let targetId = activeExamId;
  if (targetId === null || targetId === undefined) {
    const scheduleSelect = document.getElementById("schedule-exam-select");
    if (scheduleSelect && scheduleSelect.value) targetId = scheduleSelect.value;
  }
  if (!targetId) return null;

  isPublishingSchedule = true;
  updatePublishButtonState();
  setStatusBannerText("Đang hủy công bố lịch thi về trạng thái Đã xếp lịch...");
  try {
    const updated =
      typeof apiFetch === "function"
        ? await apiFetch(`/ky-thi/${encodeURIComponent(targetId)}/trang-thai`, {
            method: "PATCH",
            body: { trang_thai: "da_xep_lich" },
          })
        : null;
    activeExamStatus = (updated && updated.trang_thai) || "da_xep_lich";
    graphExamOptions = graphExamOptions.map((item) =>
      String(item.id) === String(targetId) || item.ma_ky_thi === activeExamCode
        ? { ...item, trang_thai: activeExamStatus }
        : item
    );
    showGraphFeedback("Đã hủy công bố kỳ thi. Hiện có thể chỉnh sửa hoặc chạy xếp lịch lại.", "success");
    return updated;
  } catch (err) {
    showGraphFeedback((err && err.message) || "Không thể hủy công bố kỳ thi.", "error");
    return null;
  } finally {
    isPublishingSchedule = false;
    updatePublishButtonState();
  }
}

/**
 * Công bố lịch thi của kỳ thi đang chọn (chuyển trạng thái sang 'cong_bo' qua PUT /api/v1/ky-thi/{id})
 * để sinh viên có thể xem lịch thi cá nhân trên cổng sinh viên (UC02 UI - Ngày 13).
 */
async function publishCurrentExamSchedule() {
  if (isPublishingSchedule) return null;

  let targetId = activeExamId;
  if (targetId === null || targetId === undefined) {
    const scheduleSelect = document.getElementById("schedule-exam-select");
    if (scheduleSelect && scheduleSelect.value) {
      targetId = scheduleSelect.value;
    }
  }
  if (targetId === null || targetId === undefined || String(targetId).trim() === "") {
    showGraphFeedback("Vui lòng chọn kỳ thi hợp lệ từ máy chủ để công bố lịch thi.", "error");
    return null;
  }

  if (activeExamStatus === "khoi_tao" || !hasScheduledShifts()) {
    showGraphFeedback(
      "Không thể công bố lịch thi: kỳ thi này chưa được xếp lịch. Vui lòng chọn thuật toán ở thanh bên dưới và bấm 'Lưu lịch thi' trước khi công bố.",
      "error"
    );
    return null;
  }

  isPublishingSchedule = true;
  updatePublishButtonState();
  setStatusBannerText("Đang công bố lịch thi cho sinh viên...");

  try {
    let updated = null;
    if (typeof apiFetch === "function") {
      updated = await apiFetch(`/ky-thi/${encodeURIComponent(targetId)}`, {
        method: "PUT",
        body: { trang_thai: "cong_bo" },
      });
    } else if (typeof fetch === "function") {
      const token = typeof getAccessToken === "function" ? getAccessToken() : null;
      const headers = {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      };
      const response = await fetch(`/api/v1/ky-thi/${encodeURIComponent(targetId)}`, {
        method: "PUT",
        headers,
        body: JSON.stringify({ trang_thai: "cong_bo" }),
      });
      updated = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(
          updated.detail || updated.message || `Không thể công bố lịch thi (HTTP ${response.status}).`
        );
      }
    }

    activeExamStatus = (updated && updated.trang_thai) || "cong_bo";
    graphExamOptions = graphExamOptions.map((item) =>
      String(item.id) === String(targetId) || item.ma_ky_thi === activeExamCode
        ? { ...item, trang_thai: activeExamStatus }
        : item
    );
    showGraphFeedback(`Đã công bố lịch thi ${activeExamCode} cho sinh viên tra cứu.`, "success");
    return updated;
  } catch (err) {
    const msg = err && err.message ? err.message : "Lỗi khi công bố lịch thi.";
    showGraphFeedback(msg, "error");
    return null;
  } finally {
    isPublishingSchedule = false;
    updatePublishButtonState();
  }
}

document.addEventListener("keydown", (event) => {
  if (!event) return;
  if (event.key === "Escape") {
    closeGraphNodeModal();
    closeScheduleModal();
    return;
  }
  const target = event.target;
  const tag = target && target.tagName ? String(target.tagName).toUpperCase() : "";
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
  const nodeModal = document.getElementById("graph-node-modal");
  const schedModal = document.getElementById("schedule-run-modal");
  const modalOpen =
    (nodeModal && nodeModal.classList && !nodeModal.classList.contains("hidden")) ||
    (schedModal && schedModal.classList && !schedModal.classList.contains("hidden"));
  if (modalOpen) return;

  if (event.key === " " || event.code === "Space") {
    if (typeof event.preventDefault === "function") event.preventDefault();
    toggleDemoPlayback();
  } else if (event.key === "ArrowRight") {
    stepDemoNext();
  } else if (event.key === "ArrowLeft") {
    stepDemoPrev();
  }
});

document.addEventListener("DOMContentLoaded", () => {
  initConflictGraph();
});
