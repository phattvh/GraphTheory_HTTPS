/**
 * Tiện ích xác thực JWT, lưu trữ localStorage, bảo vệ route & đồng bộ /auth/me (UC01 UI)
 * File: web/js/core/auth.js (TV4 Ngày 1, Ngày 3 & Ngày 8)
 */

const AUTH_TOKEN_KEY = "access_token";
const AUTH_USER_KEY = "current_user";

/**
 * Giải mã payload Base64URL của JWT token (hỗ trợ chuỗi UTF-8 tiếng Việt như ho_ten).
 * @param {string} token
 * @returns {Record<string, any> | null}
 */
function parseJwtPayload(token) {
  if (!token || typeof token !== "string") return null;
  const parts = token.split(".");
  if (parts.length !== 3) return null;
  try {
    const base64Url = parts[1];
    const base64 = base64Url.replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), "=");
    const binary = atob(padded);
    const bytes = Uint8Array.from(binary, (ch) => ch.charCodeAt(0));
    const jsonText = new TextDecoder("utf-8").decode(bytes);
    return JSON.parse(jsonText);
  } catch (_) {
    return null;
  }
}

/**
 * Kiểm tra JWT token đã hết hạn hay chưa dựa trên claim exp (Unix timestamp giây).
 * @param {string | Record<string, any> | null} tokenOrPayload
 * @returns {boolean}
 */
function isTokenExpired(tokenOrPayload) {
  const payload =
    typeof tokenOrPayload === "string" ? parseJwtPayload(tokenOrPayload) : tokenOrPayload;
  if (!payload || typeof payload !== "object") return true;
  if (typeof payload.exp !== "number") return false;
  return Date.now() >= payload.exp * 1000;
}

/**
 * Chuẩn hóa vai trò hợp lệ ('admin' hoặc 'sinh_vien'), trả về null nếu không hợp lệ (fail-closed).
 * @param {any} role
 * @returns {"admin" | "sinh_vien" | null}
 */
function normalizeRole(role) {
  if (role === "admin" || role === "sinh_vien") {
    return role;
  }
  return null;
}

/**
 * Lưu JWT access_token và thông tin người dùng vào localStorage sau khi đăng nhập thành công.
 * @param {Record<string, any> | string} authData
 * @returns {{ token: string, vai_tro: "admin" | "sinh_vien", sub: string, mssv: string | null, ho_ten: string | null } | null}
 */
function saveAuthSession(authData) {
  const data =
    typeof authData === "string" ? { access_token: authData } : authData || {};
  const token = String(data.access_token || data.token || "").trim();
  const jwtClaims = parseJwtPayload(token);
  if (!token || !jwtClaims || isTokenExpired(jwtClaims)) {
    clearAuthSession();
    return null;
  }

  const userObj = (data.user && typeof data.user === "object" ? data.user : {}) || {};

  const vai_tro = normalizeRole(data.vai_tro || userObj.vai_tro || jwtClaims.vai_tro);
  if (!vai_tro) {
    clearAuthSession();
    return null;
  }
  const sub =
    data.ten_dang_nhap ||
    userObj.ten_dang_nhap ||
    jwtClaims.sub ||
    "";
  const mssv =
    data.mssv || userObj.mssv || jwtClaims.mssv || (vai_tro === "sinh_vien" ? sub : null);
  const ho_ten = data.ho_ten || userObj.ho_ten || jwtClaims.ho_ten || null;

  const sessionUser = {
    ten_dang_nhap: sub,
    vai_tro,
    mssv,
    ho_ten,
  };

  try {
    localStorage.setItem(AUTH_TOKEN_KEY, token);
    localStorage.setItem(AUTH_USER_KEY, JSON.stringify(sessionUser));
  } catch (_) {}

  return {
    token,
    vai_tro,
    sub,
    mssv,
    ho_ten,
  };
}

/**
 * Đọc JWT access_token từ localStorage (xóa phiên và trả về null nếu không hợp lệ hoặc đã hết hạn).
 * @returns {string | null}
 */
function getAccessToken() {
  try {
    const token = localStorage.getItem(AUTH_TOKEN_KEY);
    if (!token) return null;
    if (token.split(".").length !== 3 || isTokenExpired(token)) {
      clearAuthSession();
      return null;
    }
    return token;
  } catch (_) {
    return null;
  }
}

/**
 * Lấy thông tin người dùng hiện tại từ localStorage hoặc giải mã trực tiếp từ JWT.
 * @returns {{ ten_dang_nhap: string, vai_tro: string, mssv: string | null, ho_ten: string | null } | null}
 */
function getCurrentUser() {
  try {
    const token = getAccessToken();
    if (!token) return null;

    const claims = parseJwtPayload(token);
    const claimRole = normalizeRole(claims && claims.vai_tro);
    if (!claims || !claimRole) {
      clearAuthSession();
      return null;
    }

    let cached = {};
    const rawUser = localStorage.getItem(AUTH_USER_KEY);
    if (rawUser) {
      try {
        const parsed = JSON.parse(rawUser);
        if (parsed && typeof parsed === "object") {
          cached = parsed;
        }
      } catch (_) {}
    }

    return {
      ten_dang_nhap: claims.sub || cached.ten_dang_nhap || "",
      vai_tro: claimRole,
      mssv: claims.mssv || cached.mssv || null,
      ho_ten: claims.ho_ten || cached.ho_ten || null,
    };
  } catch (_) {
    return null;
  }
}

/**
 * Tạo đối tượng HTTP Headers có đính kèm Authorization: Bearer <JWT>.
 * @param {Record<string, string>} extraHeaders
 * @returns {Record<string, string>}
 */
function getAuthHeaders(extraHeaders = {}) {
  const headers = { ...extraHeaders };
  const token = getAccessToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return headers;
}

/**
 * Xóa toàn bộ token và thông tin phiên đăng nhập khỏi localStorage.
 */
function clearAuthSession() {
  try {
    localStorage.removeItem(AUTH_TOKEN_KEY);
    localStorage.removeItem("exam_jwt");
    localStorage.removeItem(AUTH_USER_KEY);
  } catch (_) {}
}

/**
 * Điều hướng trình duyệt tới trang phù hợp dựa trên vai_tro ('admin' hoặc 'sinh_vien').
 * @param {string} role
 */
function navigateByRole(role) {
  const normalizedRole = normalizeRole(role);
  if (!normalizedRole) return;
  const path = window.location.pathname || "";
  const isStudentPage = path.endsWith("/student.html");
  const isLoginPage = path.endsWith("/login.html");

  if (normalizedRole === "sinh_vien") {
    if (!isStudentPage) {
      window.location.href = "/student.html";
    }
  } else if (normalizedRole === "admin") {
    if (isStudentPage || isLoginPage) {
      window.location.href = "/index.html";
    }
  }
}

/**
 * Bảo vệ điều hướng trang phía Client dựa duy nhất trên JWT hợp lệ (bỏ qua mọi query param ?role=...).
 * @param {{ requireAuth?: boolean }} options
 */
function enforceRouteGuard(options = {}) {
  const requireAuth = Boolean(options && options.requireAuth);
  const path = (window.location && window.location.pathname) || "";
  const isLoginPage = path.endsWith("/login.html");
  const user = getCurrentUser();

  if (user && (user.vai_tro === "sinh_vien" || user.vai_tro === "admin")) {
    if (!isLoginPage) {
      navigateByRole(user.vai_tro);
    }
    return user;
  }

  if (requireAuth && !isLoginPage) {
    window.location.href = "/login.html";
  }
  return null;
}

/**
 * Chuyển đổi mã vai trò sang nhãn tiếng Việt hiển thị trên thanh điều hướng.
 * @param {string | null | undefined} role
 * @returns {string}
 */
function formatUserRoleLabel(role) {
  const normalized = normalizeRole(role);
  if (normalized === "admin") return "Quản trị viên";
  if (normalized === "sinh_vien") return "Sinh viên";
  return "";
}

/**
 * Cập nhật tên người dùng & vai trò lên navbar Admin và Cổng Sinh viên (100% textContent an toàn XSS).
 * @param {{ ten_dang_nhap?: string, vai_tro?: string, mssv?: string | null, ho_ten?: string | null } | null} user
 */
function renderAuthenticatedUserUI(user) {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") {
    return;
  }
  const role = normalizeRole(user && user.vai_tro);
  const displayName =
    (user && (user.ho_ten || user.ten_dang_nhap)) ? String(user.ho_ten || user.ten_dang_nhap).trim() : "";
  const roleLabel = formatUserRoleLabel(role);

  const headerNameEl = document.getElementById("header-user-name");
  const headerRoleEl = document.getElementById("header-user-role");
  const headerWrapEl = document.getElementById("header-user-display");
  if (headerNameEl) {
    headerNameEl.textContent = displayName || "Tài khoản hệ thống";
    if (displayName && typeof headerNameEl.setAttribute === "function") {
      headerNameEl.setAttribute("title", displayName);
    } else if (!displayName && typeof headerNameEl.removeAttribute === "function") {
      headerNameEl.removeAttribute("title");
    }
  } else if (headerWrapEl) {
    headerWrapEl.textContent = displayName
      ? (roleLabel ? `${roleLabel}: ${displayName}` : displayName)
      : "Tài khoản hệ thống";
  }
  if (headerRoleEl) {
    headerRoleEl.textContent = roleLabel || "";
    if (headerRoleEl.classList) {
      headerRoleEl.classList.toggle("hidden", !roleLabel);
    }
  }

  const sidebarUserEl = document.getElementById("sidebar-user-display");
  if (sidebarUserEl) {
    sidebarUserEl.textContent = displayName
      ? (roleLabel ? `${roleLabel}: ${displayName}` : displayName)
      : "Chưa đăng nhập";
  }

  const studentNameEl = document.getElementById("student-user-display");
  const studentRoleEl = document.getElementById("student-role-badge");
  const studentMssvEl = document.getElementById("student-mssv-badge");
  const studentHeadingEl = document.getElementById("student-exam-list-heading");
  const mssv = user && (user.mssv || user.ten_dang_nhap) ? String(user.mssv || user.ten_dang_nhap).trim() : "";

  if (studentNameEl) {
    studentNameEl.textContent = displayName
      ? (mssv && mssv !== displayName ? `${displayName} | ${mssv}` : displayName)
      : "Chưa đăng nhập";
  }
  if (studentRoleEl) {
    studentRoleEl.textContent = role ? `${roleLabel} (${role})` : "Chưa xác thực";
  }
  if (studentMssvEl) {
    studentMssvEl.textContent = mssv ? `MSSV: ${mssv}` : "MSSV: --";
  }
  if (studentHeadingEl) {
    studentHeadingEl.textContent = "Danh sách môn thi cá nhân";
  }
}

/**
 * Gọi GET /api/v1/auth/me thông qua apiGet('/auth/me') để xác thực phiên từ máy chủ
 * và cập nhật tên, vai trò người dùng lên thanh điều hướng.
 * @returns {Promise<Record<string, any> | null>}
 */
async function syncCurrentUserProfile() {
  const token = getAccessToken();
  if (!token) return null;
  if (typeof apiGet !== "function") {
    const cached = getCurrentUser();
    if (cached) renderAuthenticatedUserUI(cached);
    return cached;
  }

  try {
    const profile = await apiGet("/auth/me");
    const role = normalizeRole(profile && profile.vai_tro);
    if (!profile || !role) {
      clearAuthSession();
      enforceRouteGuard({ requireAuth: true });
      return null;
    }

    const normalizedUser = {
      id: profile.id || null,
      ten_dang_nhap: profile.ten_dang_nhap || "",
      vai_tro: role,
      mssv: profile.mssv || null,
      ho_ten: profile.ho_ten || profile.ten_dang_nhap || "",
      email: profile.email || null,
    };

    try {
      localStorage.setItem(AUTH_USER_KEY, JSON.stringify(normalizedUser));
    } catch (_) {}

    const path = (window.location && window.location.pathname) || "";
    if (!path.endsWith("/login.html")) {
      navigateByRole(role);
    }
    renderAuthenticatedUserUI(normalizedUser);
    return normalizedUser;
  } catch (err) {
    if (err && err.status === 401) {
      return null;
    }
    const fallback = getCurrentUser();
    if (fallback) {
      renderAuthenticatedUserUI(fallback);
    }
    return fallback;
  }
}

/**
 * Đăng xuất người dùng: xóa sạch phiên JWT trong localStorage, đặt lại hiển thị và quay về /login.html.
 */
function handleLogout() {
  clearAuthSession();
  renderAuthenticatedUserUI(null);
  if (typeof window !== "undefined" && window.location) {
    window.location.href = "/login.html";
  }
}

// Đồng bộ đăng xuất hoặc thay đổi phiên/vai trò giữa các tab trình duyệt
if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
  window.addEventListener("storage", (evt) => {
    if (!evt) return;

    if (evt.key === null) {
      if (!getAccessToken()) {
        renderAuthenticatedUserUI(null);
        enforceRouteGuard({ requireAuth: true });
      }
      return;
    }

    if (evt.key === AUTH_TOKEN_KEY) {
      if (!evt.newValue) {
        renderAuthenticatedUserUI(null);
        enforceRouteGuard({ requireAuth: true });
        return;
      }

      const prevClaims = evt.oldValue ? parseJwtPayload(evt.oldValue) : null;
      const user = enforceRouteGuard({ requireAuth: true });
      if (!user) {
        renderAuthenticatedUserUI(null);
        return;
      }

      const changed =
        !prevClaims ||
        normalizeRole(prevClaims.vai_tro) !== user.vai_tro ||
        String(prevClaims.sub || "") !== String(user.ten_dang_nhap || "");
      if (changed) {
        renderAuthenticatedUserUI(user);
        syncCurrentUserProfile();
      }
    }
  });
}

function ensureChangePasswordModal() {
  if (typeof document === "undefined" || !document.body) return null;
  let modal = document.getElementById("https-change-password-modal");
  if (modal) return modal;

  modal = document.createElement("div");
  modal.id = "https-change-password-modal";
  modal.setAttribute("role", "dialog");
  modal.setAttribute("aria-modal", "true");
  modal.setAttribute("aria-labelledby", "https-cp-title");
  modal.className =
    "hidden fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 no-print";
  modal.addEventListener("click", (evt) => {
    if (evt.target === modal) closeChangePasswordModal();
  });

  const panel = document.createElement("div");
  panel.className = "w-full max-w-md bg-white rounded-2xl shadow-2xl overflow-hidden";

  const header = document.createElement("div");
  header.className = "flex items-center justify-between px-6 py-4 border-b border-slate-200";
  const title = document.createElement("h3");
  title.id = "https-cp-title";
  title.className = "text-sm font-bold text-slate-900";
  title.textContent = "Đổi mật khẩu tài khoản";
  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.setAttribute("aria-label", "Đóng cửa sổ đổi mật khẩu");
  closeBtn.className =
    "w-8 h-8 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-800 flex items-center justify-center text-sm font-bold transition";
  closeBtn.textContent = "×";
  closeBtn.onclick = closeChangePasswordModal;
  header.append(title, closeBtn);

  const form = document.createElement("form");
  form.id = "https-change-password-form";
  form.className = "p-6 space-y-4";
  form.onsubmit = submitChangePasswordForm;

  const makeField = (id, labelText, placeholder) => {
    const wrap = document.createElement("div");
    wrap.className = "space-y-1";
    const lbl = document.createElement("label");
    lbl.setAttribute("for", id);
    lbl.className = "block text-xs font-semibold text-slate-700";
    lbl.textContent = labelText;
    const inp = document.createElement("input");
    inp.id = id;
    inp.type = "password";
    inp.required = true;
    inp.autocomplete = id === "cp-current-password" ? "current-password" : "new-password";
    inp.placeholder = placeholder;
    inp.className =
      "w-full px-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500";
    wrap.append(lbl, inp);
    return wrap;
  };

  const errEl = document.createElement("p");
  errEl.id = "cp-form-error";
  errEl.setAttribute("role", "alert");
  errEl.className = "text-xs font-medium text-red-600 min-h-[1rem]";

  const okEl = document.createElement("p");
  okEl.id = "cp-form-status";
  okEl.className =
    "hidden text-xs font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2";

  const footer = document.createElement("div");
  footer.className = "flex items-center justify-end gap-2 pt-3 border-t border-slate-100";
  const cancelBtn = document.createElement("button");
  cancelBtn.type = "button";
  cancelBtn.className =
    "px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-slate-700 text-xs font-semibold transition";
  cancelBtn.textContent = "Đóng";
  cancelBtn.onclick = closeChangePasswordModal;

  const submitBtn = document.createElement("button");
  submitBtn.id = "cp-submit-btn";
  submitBtn.type = "submit";
  submitBtn.className =
    "px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-sm disabled:opacity-50 transition";
  submitBtn.textContent = "Cập nhật mật khẩu";
  footer.append(cancelBtn, submitBtn);

  form.append(
    makeField("cp-current-password", "Mật khẩu hiện tại", "Nhập mật khẩu hiện tại"),
    makeField("cp-new-password", "Mật khẩu mới (tối thiểu 6 ký tự)", "Nhập mật khẩu mới"),
    makeField("cp-confirm-password", "Xác nhận mật khẩu mới", "Nhập lại mật khẩu mới"),
    errEl,
    okEl,
    footer
  );

  panel.append(header, form);
  modal.appendChild(panel);
  document.body.appendChild(modal);
  return modal;
}

function openChangePasswordModal() {
  const modal = ensureChangePasswordModal();
  if (!modal) return false;
  const form = document.getElementById("https-change-password-form");
  const errEl = document.getElementById("cp-form-error");
  const okEl = document.getElementById("cp-form-status");
  if (form) form.reset();
  if (errEl) errEl.textContent = "";
  if (okEl) okEl.classList.add("hidden");
  modal.classList.remove("hidden");
  const curInput = document.getElementById("cp-current-password");
  if (curInput && typeof curInput.focus === "function") curInput.focus();
  return true;
}

function closeChangePasswordModal() {
  const modal = document.getElementById("https-change-password-modal");
  if (modal) modal.classList.add("hidden");
}

async function submitChangePasswordForm(event) {
  if (event && typeof event.preventDefault === "function") event.preventDefault();
  const curEl = document.getElementById("cp-current-password");
  const newEl = document.getElementById("cp-new-password");
  const cfmEl = document.getElementById("cp-confirm-password");
  const errEl = document.getElementById("cp-form-error");
  const okEl = document.getElementById("cp-form-status");
  const submitBtn = document.getElementById("cp-submit-btn");

  if (errEl) errEl.textContent = "";
  if (okEl) okEl.classList.add("hidden");

  const mat_khau_hien_tai = curEl ? curEl.value : "";
  const mat_khau_moi = newEl ? newEl.value : "";
  const xac_nhan = cfmEl ? cfmEl.value : "";

  if (!mat_khau_hien_tai || !mat_khau_moi) {
    if (errEl) errEl.textContent = "Vui lòng nhập đầy đủ mật khẩu hiện tại và mật khẩu mới.";
    return false;
  }
  if (mat_khau_moi.length < 6) {
    if (errEl) errEl.textContent = "Mật khẩu mới phải có tối thiểu 6 ký tự.";
    return false;
  }
  if (mat_khau_moi !== xac_nhan) {
    if (errEl) errEl.textContent = "Xác nhận mật khẩu mới không khớp.";
    return false;
  }
  if (mat_khau_moi === mat_khau_hien_tai) {
    if (errEl) errEl.textContent = "Mật khẩu mới phải khác mật khẩu hiện tại.";
    return false;
  }

  if (submitBtn) submitBtn.disabled = true;
  try {
    const res =
      typeof apiPost === "function"
        ? await apiPost("/auth/change-password", { mat_khau_hien_tai, mat_khau_moi })
        : await apiFetch("/auth/change-password", {
            method: "POST",
            body: { mat_khau_hien_tai, mat_khau_moi },
          });
    if (okEl) {
      okEl.textContent = (res && res.message) || "Đổi mật khẩu thành công.";
      okEl.classList.remove("hidden");
    }
    const form = document.getElementById("https-change-password-form");
    if (form) form.reset();
    return true;
  } catch (err) {
    if (errEl) {
      errEl.textContent = (err && err.message) || "Không thể đổi mật khẩu. Vui lòng thử lại.";
    }
    return false;
  } finally {
    if (submitBtn) submitBtn.disabled = false;
  }
}

let pendingExportExcelConfirmResolver = null;
let lastFocusedBeforeExportConfirm = null;

function createExportConfirmDownloadIcon() {
  if (typeof document === "undefined" || typeof document.createElementNS !== "function") {
    return null;
  }
  const svgNs = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(svgNs, "svg");
  svg.setAttribute("class", "w-5 h-5");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");

  const path = document.createElementNS(svgNs, "path");
  path.setAttribute("d", "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4");
  const poly = document.createElementNS(svgNs, "polyline");
  poly.setAttribute("points", "7 10 12 15 17 10");
  const line = document.createElementNS(svgNs, "line");
  line.setAttribute("x1", "12");
  line.setAttribute("x2", "12");
  line.setAttribute("y1", "15");
  line.setAttribute("y2", "3");

  svg.appendChild(path);
  svg.appendChild(poly);
  svg.appendChild(line);
  return svg;
}

function clearExportModalChildren(el) {
  if (!el) return;
  if (typeof el.replaceChildren === "function") {
    el.replaceChildren();
  } else {
    while (el.firstChild) {
      el.removeChild(el.firstChild);
    }
  }
}

function ensureExportExcelConfirmModal() {
  if (typeof document === "undefined" || !document.body) return null;
  let modal = document.getElementById("https-export-excel-confirm-modal");
  if (modal) return modal;

  modal = document.createElement("div");
  modal.id = "https-export-excel-confirm-modal";
  modal.setAttribute("role", "alertdialog");
  modal.setAttribute("aria-modal", "true");
  modal.setAttribute("aria-labelledby", "https-export-confirm-title");
  modal.setAttribute("aria-describedby", "https-export-confirm-message");
  modal.className =
    "hidden fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 no-print";
  if (modal.style) {
    modal.style.zIndex = "60";
  }
  modal.addEventListener("click", (evt) => {
    if (evt && evt.target === modal) {
      closeExportExcelConfirmModal(false);
    }
  });

  const panel = document.createElement("div");
  panel.id = "https-export-confirm-panel";
  panel.className = "https-export-modal-panel w-full max-w-md bg-white rounded-2xl shadow-2xl overflow-hidden";

  const body = document.createElement("div");
  body.id = "https-export-confirm-header";
  body.className = "p-6 flex items-start gap-4 shrink-0";

  const iconWrap = document.createElement("div");
  iconWrap.className =
    "w-10 h-10 rounded-full bg-emerald-100 text-emerald-600 flex items-center justify-center shrink-0";
  iconWrap.setAttribute("aria-hidden", "true");
  const iconSvg = createExportConfirmDownloadIcon();
  if (iconSvg) {
    iconWrap.appendChild(iconSvg);
  }

  const textWrap = document.createElement("div");
  textWrap.className = "space-y-1.5 min-w-0 flex-1";

  const title = document.createElement("h3");
  title.id = "https-export-confirm-title";
  title.className = "text-sm font-bold text-slate-900";
  title.textContent = "Xác nhận xuất Excel (.xlsx)";

  const message = document.createElement("p");
  message.id = "https-export-confirm-message";
  message.className = "text-xs text-slate-600 leading-relaxed";
  message.textContent = "Bạn có chắc chắn muốn xuất tệp Excel (.xlsx) không?";

  textWrap.appendChild(title);
  textWrap.appendChild(message);
  body.appendChild(iconWrap);
  body.appendChild(textWrap);

  const previewWrap = document.createElement("div");
  previewWrap.id = "https-export-confirm-preview";
  previewWrap.className = "hidden https-excel-preview-wrap";

  const previewMeta = document.createElement("div");
  previewMeta.id = "https-export-preview-meta";
  previewMeta.className = "https-excel-preview-meta";

  const sheetBox = document.createElement("div");
  sheetBox.className = "https-excel-preview-sheet";

  const sheetHead = document.createElement("div");
  sheetHead.id = "https-export-preview-sheet-head";
  sheetHead.className = "https-excel-preview-sheet-head";

  const sheetTitle = document.createElement("div");
  sheetTitle.id = "https-export-preview-doc-title";
  sheetTitle.className = "https-excel-preview-title";

  const sheetSubtitle = document.createElement("div");
  sheetSubtitle.id = "https-export-preview-doc-subtitle";
  sheetSubtitle.className = "https-excel-preview-subtitle";

  sheetHead.appendChild(sheetTitle);
  sheetHead.appendChild(sheetSubtitle);

  const scrollBox = document.createElement("div");
  scrollBox.className = "https-excel-preview-scroll";

  const table = document.createElement("table");
  table.id = "https-export-preview-table";
  table.className = "https-excel-preview-table";
  table.setAttribute("aria-label", "Bảng xem trước dữ liệu xuất Excel");

  const thead = document.createElement("thead");
  thead.id = "https-export-preview-thead";
  const tbody = document.createElement("tbody");
  tbody.id = "https-export-preview-tbody";

  table.appendChild(thead);
  table.appendChild(tbody);
  scrollBox.appendChild(table);
  sheetBox.appendChild(sheetHead);
  sheetBox.appendChild(scrollBox);

  const limitNote = document.createElement("p");
  limitNote.id = "https-export-preview-limit-note";
  limitNote.className = "hidden https-excel-preview-limit-note";

  previewWrap.appendChild(previewMeta);
  previewWrap.appendChild(sheetBox);
  previewWrap.appendChild(limitNote);

  const footer = document.createElement("div");
  footer.className =
    "px-6 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2 shrink-0";

  const cancelBtn = document.createElement("button");
  cancelBtn.id = "btn-cancel-export-excel";
  cancelBtn.type = "button";
  cancelBtn.className =
    "px-4 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-slate-700 text-xs font-semibold transition cursor-pointer";
  cancelBtn.textContent = "Không";
  cancelBtn.onclick = () => closeExportExcelConfirmModal(false);

  const confirmBtn = document.createElement("button");
  confirmBtn.id = "btn-confirm-export-excel";
  confirmBtn.type = "button";
  confirmBtn.className =
    "px-4 py-2 rounded-lg border border-transparent bg-emerald-600 hover:bg-emerald-700 active:bg-emerald-800 text-white text-xs font-semibold shadow-sm transition cursor-pointer";
  confirmBtn.textContent = "Có";
  confirmBtn.onclick = () => {
    if (confirmBtn.disabled) return;
    closeExportExcelConfirmModal(true);
  };

  footer.appendChild(cancelBtn);
  footer.appendChild(confirmBtn);
  panel.appendChild(body);
  panel.appendChild(previewWrap);
  panel.appendChild(footer);
  modal.appendChild(panel);
  document.body.appendChild(modal);
  return modal;
}

function renderExportExcelPreviewSection(preview) {
  const panel = document.getElementById("https-export-confirm-panel");
  const previewWrap = document.getElementById("https-export-confirm-preview");
  const metaEl = document.getElementById("https-export-preview-meta");
  const sheetHeadEl = document.getElementById("https-export-preview-sheet-head");
  const docTitleEl = document.getElementById("https-export-preview-doc-title");
  const docSubtitleEl = document.getElementById("https-export-preview-doc-subtitle");
  const theadEl = document.getElementById("https-export-preview-thead");
  const tbodyEl = document.getElementById("https-export-preview-tbody");
  const limitNoteEl = document.getElementById("https-export-preview-limit-note");

  const hasPreview = Boolean(preview && Array.isArray(preview.headers) && preview.headers.length > 0);
  if (panel && panel.classList) {
    panel.classList.toggle("is-preview", hasPreview);
    panel.classList.toggle("max-w-md", !hasPreview);
  }
  if (previewWrap && previewWrap.classList) {
    previewWrap.classList.toggle("hidden", !hasPreview);
  }
  if (!hasPreview) {
    clearExportModalChildren(metaEl);
    clearExportModalChildren(theadEl);
    clearExportModalChildren(tbodyEl);
    if (limitNoteEl && limitNoteEl.classList) {
      limitNoteEl.classList.add("hidden");
      limitNoteEl.textContent = "";
    }
    return;
  }

  const headers = preview.headers;
  const rows = Array.isArray(preview.rows) ? preview.rows : [];
  const totalRows = Number.isFinite(Number(preview.totalRows)) ? Number(preview.totalRows) : rows.length;
  const maxPreviewRows =
    Number.isFinite(Number(preview.maxPreviewRows)) && Number(preview.maxPreviewRows) > 0
      ? Number(preview.maxPreviewRows)
      : rows.length || 50;
  const alignments = Array.isArray(preview.alignments) ? preview.alignments : [];

  if (metaEl) {
    clearExportModalChildren(metaEl);
    const chips = [];
    const rowsLabel = String(preview.totalRowsLabel || "Tổng số dòng phòng thi");
    chips.push({
      text: `${rowsLabel}: ${totalRows}`,
      cls: "https-excel-preview-chip",
    });
    if (preview.totalStudents !== undefined && preview.totalStudents !== null && Number.isFinite(Number(preview.totalStudents))) {
      chips.push({
        text: `Tổng lượt thí sinh: ${Number(preview.totalStudents)}`,
        cls: "https-excel-preview-chip",
      });
    }
    if (preview.filterLabel) {
      chips.push({
        text: `Bộ lọc: ${String(preview.filterLabel)}`,
        cls: "https-excel-preview-chip is-filter",
      });
    }
    chips.forEach((chip) => {
      const span = document.createElement("span");
      span.className = chip.cls;
      span.textContent = chip.text;
      metaEl.appendChild(span);
    });
  }

  const docTitleText = String(preview.docTitle || "").trim();
  const docSubtitleText = String(preview.subtitle || "").trim();
  if (docTitleEl) docTitleEl.textContent = docTitleText;
  if (docSubtitleEl) docSubtitleEl.textContent = docSubtitleText;
  if (sheetHeadEl && sheetHeadEl.classList) {
    sheetHeadEl.classList.toggle("hidden", !docTitleText && !docSubtitleText);
  }

  if (theadEl) {
    clearExportModalChildren(theadEl);
    const tr = document.createElement("tr");
    headers.forEach((headerText) => {
      const th = document.createElement("th");
      th.setAttribute("scope", "col");
      th.textContent = String(headerText || "");
      tr.appendChild(th);
    });
    theadEl.appendChild(tr);
  }

  if (tbodyEl) {
    clearExportModalChildren(tbodyEl);
    if (rows.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.setAttribute("colspan", String(headers.length));
      td.className = "col-empty";
      td.textContent = String(
        preview.emptyMessage || "Không có dòng dữ liệu nào phù hợp để xuất Excel."
      );
      tr.appendChild(td);
      tbodyEl.appendChild(tr);
    } else {
      rows.forEach((rowValues) => {
        const tr = document.createElement("tr");
        const cells = Array.isArray(rowValues) ? rowValues : [];
        headers.forEach((_, idx) => {
          const td = document.createElement("td");
          const align = alignments[idx] === "right" ? "col-right" : alignments[idx] === "left" ? "col-left" : "col-center";
          td.className = align;
          const val = idx < cells.length && cells[idx] !== null && cells[idx] !== undefined ? cells[idx] : "";
          td.textContent = String(val);
          tr.appendChild(td);
        });
        tbodyEl.appendChild(tr);
      });
    }
  }

  if (limitNoteEl && limitNoteEl.classList) {
    if (totalRows > rows.length && rows.length > 0) {
      limitNoteEl.textContent = `Đang xem trước ${rows.length} / ${totalRows} dòng đầu tiên (tối đa ${maxPreviewRows} dòng). Tệp .xlsx tải về sẽ chứa đầy đủ ${totalRows} dòng dữ liệu.`;
      limitNoteEl.classList.remove("hidden");
    } else {
      limitNoteEl.textContent = "";
      limitNoteEl.classList.add("hidden");
    }
  }
}

function isExportExcelConfirmModalOpen() {
  if (typeof document === "undefined" || typeof document.getElementById !== "function") {
    return false;
  }
  const modal = document.getElementById("https-export-excel-confirm-modal");
  return Boolean(modal && modal.classList && !modal.classList.contains("hidden"));
}

function closeExportExcelConfirmModal(confirmed = false) {
  const modal =
    typeof document !== "undefined" && typeof document.getElementById === "function"
      ? document.getElementById("https-export-excel-confirm-modal")
      : null;
  if (modal && modal.classList) {
    modal.classList.add("hidden");
  }
  const resolver = pendingExportExcelConfirmResolver;
  pendingExportExcelConfirmResolver = null;

  const prevFocus = lastFocusedBeforeExportConfirm;
  lastFocusedBeforeExportConfirm = null;
  if (prevFocus && typeof prevFocus.focus === "function") {
    try {
      prevFocus.focus();
    } catch (_) {}
  }

  if (typeof resolver === "function") {
    resolver(Boolean(confirmed));
  }
  return Boolean(confirmed);
}

/**
 * Hiển thị hộp thoại xác nhận Có / Không (hoặc chế độ xem trước bảng dữ liệu Excel)
 * trước khi xuất tệp Excel (.xlsx) — dùng chung cho Quản trị viên và Cổng Sinh viên.
 * @param {{ title?: string, message?: string, confirmLabel?: string, cancelLabel?: string, disableConfirm?: boolean, preview?: Record<string, any>|null }} options
 * @returns {Promise<boolean>}
 */
function confirmExcelExportAction(options = {}) {
  const modal = ensureExportExcelConfirmModal();
  if (!modal) {
    return Promise.resolve(true);
  }

  if (typeof pendingExportExcelConfirmResolver === "function") {
    const prevResolver = pendingExportExcelConfirmResolver;
    pendingExportExcelConfirmResolver = null;
    prevResolver(false);
  }

  const headerEl = document.getElementById("https-export-confirm-header");
  const titleEl = document.getElementById("https-export-confirm-title");
  const msgEl = document.getElementById("https-export-confirm-message");
  const cancelBtn = document.getElementById("btn-cancel-export-excel");
  const confirmBtn = document.getElementById("btn-confirm-export-excel");

  if (titleEl) {
    titleEl.textContent = String((options && options.title) || "Xác nhận xuất Excel (.xlsx)");
  }
  const hasExplicitMessage = Boolean(options && Object.prototype.hasOwnProperty.call(options, "message"));
  const resolvedMessage = hasExplicitMessage
    ? String(options.message || "").trim()
    : "Bạn có chắc chắn muốn xuất tệp Excel (.xlsx) không?";
  if (msgEl) {
    msgEl.textContent = resolvedMessage;
    if (msgEl.classList) {
      msgEl.classList.toggle("hidden", !resolvedMessage);
    }
  }
  if (headerEl && headerEl.classList) {
    headerEl.classList.toggle("items-center", !resolvedMessage);
    headerEl.classList.toggle("items-start", Boolean(resolvedMessage));
  }
  if (cancelBtn) {
    cancelBtn.textContent = String((options && options.cancelLabel) || "Không");
  }
  const preview = options && options.preview ? options.preview : null;
  renderExportExcelPreviewSection(preview);

  const previewRowCount =
    preview && Number.isFinite(Number(preview.totalRows))
      ? Number(preview.totalRows)
      : preview && Array.isArray(preview.rows)
        ? preview.rows.length
        : null;
  const shouldDisableConfirm = Boolean(
    (options && options.disableConfirm) || (preview !== null && previewRowCount === 0)
  );

  if (confirmBtn) {
    confirmBtn.textContent = String((options && options.confirmLabel) || "Có");
    confirmBtn.disabled = shouldDisableConfirm;
    if (confirmBtn.classList) {
      confirmBtn.classList.toggle("opacity-50", shouldDisableConfirm);
      confirmBtn.classList.toggle("cursor-not-allowed", shouldDisableConfirm);
      confirmBtn.classList.toggle("cursor-pointer", !shouldDisableConfirm);
    }
    if (typeof confirmBtn.setAttribute === "function") {
      confirmBtn.setAttribute("aria-disabled", shouldDisableConfirm ? "true" : "false");
    }
  }

  lastFocusedBeforeExportConfirm =
    typeof document !== "undefined" && document.activeElement ? document.activeElement : null;

  if (modal.classList) {
    modal.classList.remove("hidden");
  }
  const focusTarget = shouldDisableConfirm ? cancelBtn : confirmBtn;
  if (focusTarget && typeof focusTarget.focus === "function") {
    focusTarget.focus();
  }

  return new Promise((resolve) => {
    pendingExportExcelConfirmResolver = resolve;
  });
}

if (typeof document !== "undefined" && typeof document.addEventListener === "function") {
  document.addEventListener(
    "keydown",
    (evt) => {
      if (evt && evt.key === "Escape" && isExportExcelConfirmModalOpen()) {
        if (typeof evt.preventDefault === "function") evt.preventDefault();
        if (typeof evt.stopImmediatePropagation === "function") {
          evt.stopImmediatePropagation();
        }
        closeExportExcelConfirmModal(false);
      }
    },
    true
  );
}

// Bảo vệ toàn bộ trang được phân quyền ngay khi tải trang (Ngày 8: requireAuth = true) và đồng bộ /auth/me
document.addEventListener("DOMContentLoaded", () => {
  const user = enforceRouteGuard({ requireAuth: true });
  if (user) {
    renderAuthenticatedUserUI(user);
    syncCurrentUserProfile();
  }
});
