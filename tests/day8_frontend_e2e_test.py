"""
Kiểm thử tích hợp End-to-End Ngày 8 (TV4 Auth UI + TV5 Admin CRUD + Student Portal)
trên stack Docker Compose thực tế (PostgreSQL + FastAPI + Caddy HTTPS/HTTP) và
trình duyệt Headless Edge/Chrome qua Chrome DevTools Protocol (CDP + wsproto).

Chạy trực tiếp bằng Python 3.13 trên Windows host (không phụ thuộc pytest hay Node.js):
  "C:\\Program Files\\PostgreSQL\\18\\pgAdmin 4\\python\\python.exe" tests/day8_frontend_e2e_test.py
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
from typing import Any
from urllib.parse import urlparse

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

HTTPS_BASE = "https://localhost"
HTTP_BASE = "http://localhost:8080"


def find_browser_executable() -> str:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    for cmd in (
        "msedge",
        "microsoft-edge",
        "google-chrome",
        "google-chrome-stable",
        "brave-browser",
        "brave",
        "chrome",
        "chromium",
        "chromium-browser",
    ):
        found = shutil.which(cmd)
        if found:
            return found
    raise RuntimeError(
        "Không tìm thấy trình duyệt Chromium (Brave, Chrome, Edge) để chạy Browser E2E test."
    )


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class CDPClient:
    """Client CDP tối giản dùng 100% Python stdlib RFC 6455 WebSocket (không phụ thuộc wsproto)."""

    _WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

    def __init__(self, ws_url: str, timeout: float = 15.0) -> None:
        parsed = urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        target = parsed.path or "/"
        if parsed.query:
            target += f"?{parsed.query}"

        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        self._rx_buf = bytearray()
        self._frag_buf: list[bytes] = []
        self._next_id = 1
        self.events: list[dict[str, Any]] = []
        self.debug_port: int | None = None
        self._handshake(host, port, target)

    def _handshake(self, host: str, port: int, target: str) -> None:
        ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
        expected_accept = base64.b64encode(
            hashlib.sha1((ws_key + self._WS_GUID).encode("ascii")).digest()
        ).decode("ascii")
        req = (
            f"GET {target} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {ws_key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode("ascii"))
        header_buf = bytearray()
        while b"\r\n\r\n" not in header_buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("CDP WebSocket closed during handshake")
            header_buf.extend(chunk)
        sep = header_buf.index(b"\r\n\r\n")
        raw_headers = header_buf[:sep].decode("latin1")
        self._rx_buf.extend(header_buf[sep + 4 :])
        lines = raw_headers.split("\r\n")
        if not lines or "101" not in lines[0]:
            raise RuntimeError(f"CDP WebSocket rejected: {lines[0] if lines else 'empty'}")
        headers_lower = {
            k.strip().lower(): v.strip()
            for line in lines[1:]
            if ":" in line
            for k, v in [line.split(":", 1)]
        }
        if headers_lower.get("sec-websocket-accept") != expected_accept:
            raise RuntimeError("CDP WebSocket Sec-WebSocket-Accept mismatch")

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        mask_key = os.urandom(4)
        length = len(payload)
        header = bytearray([0x80 | (opcode & 0x0F)])
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask_key)
        masked = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def _try_parse_frames(self) -> None:
        while True:
            if len(self._rx_buf) < 2:
                return
            b0, b1 = self._rx_buf[0], self._rx_buf[1]
            fin = bool(b0 & 0x80)
            opcode = b0 & 0x0F
            masked = bool(b1 & 0x80)
            length = b1 & 0x7F
            idx = 2
            if length == 126:
                if len(self._rx_buf) < 4:
                    return
                length = struct.unpack("!H", self._rx_buf[2:4])[0]
                idx = 4
            elif length == 127:
                if len(self._rx_buf) < 10:
                    return
                length = struct.unpack("!Q", self._rx_buf[2:10])[0]
                idx = 10
            mask_key = b""
            if masked:
                if len(self._rx_buf) < idx + 4:
                    return
                mask_key = bytes(self._rx_buf[idx : idx + 4])
                idx += 4
            if len(self._rx_buf) < idx + length:
                return
            payload = bytes(self._rx_buf[idx : idx + length])
            del self._rx_buf[: idx + length]
            if masked:
                payload = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))

            if opcode == 0x9:  # Ping
                self._send_frame(0xA, payload)
            elif opcode == 0xA:  # Pong
                continue
            elif opcode == 0x8:  # Close
                raise RuntimeError("CDP WebSocket closed by browser")
            elif opcode in (0x1, 0x0):  # Text or continuation
                self._frag_buf.append(payload)
                if fin:
                    raw = b"".join(self._frag_buf).decode("utf-8")
                    self._frag_buf.clear()
                    self.events.append(json.loads(raw))

    def _pump_once(self, timeout: float = 0.2) -> None:
        self._try_parse_frames()
        self.sock.settimeout(timeout)
        try:
            chunk = self.sock.recv(65536)
        except socket.timeout:
            return
        if not chunk:
            raise RuntimeError("CDP WebSocket disconnected")
        self._rx_buf.extend(chunk)
        self._try_parse_frames()

    def drain_events(self, wait_seconds: float = 0.05) -> list[dict[str, Any]]:
        end = time.monotonic() + wait_seconds
        while time.monotonic() < end:
            self._pump_once(timeout=0.05)
        out = [e for e in self.events if "id" not in e]
        self.events = [e for e in self.events if "id" in e]
        return out

    def wait_for_event(self, method_name: str, timeout: float = 10.0) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for idx, msg in enumerate(self.events):
                if "id" not in msg and msg.get("method") == method_name:
                    return self.events.pop(idx)
            self._pump_once(timeout=0.08)
        raise TimeoutError(f"CDP timeout waiting for event {method_name}")

    def call(self, method: str, params: dict[str, Any] | None = None, timeout: float = 15.0) -> dict[str, Any]:
        req_id = self._next_id
        self._next_id += 1
        payload = json.dumps({"id": req_id, "method": method, "params": params or {}}).encode("utf-8")
        self._send_frame(0x1, payload)

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for idx, msg in enumerate(self.events):
                if msg.get("id") == req_id:
                    self.events.pop(idx)
                    if "error" in msg:
                        raise RuntimeError(f"CDP {method} error: {msg['error']}")
                    return msg.get("result", {})
            self._pump_once(timeout=0.1)
        raise TimeoutError(f"CDP timeout waiting for {method}")

    def eval(self, expression: str, await_promise: bool = True) -> Any:
        res = self.call(
            "Runtime.evaluate",
            {
                "expression": expression,
                "awaitPromise": await_promise,
                "returnByValue": True,
            },
        )
        if "exceptionDetails" in res:
            raise RuntimeError(f"Browser JS exception: {json.dumps(res['exceptionDetails'], ensure_ascii=False)}")
        return res.get("result", {}).get("value")

    def wait_until(self, js_predicate: str, timeout: float = 10.0, desc: str = "") -> Any:
        deadline = time.monotonic() + timeout
        last_val = None
        while time.monotonic() < deadline:
            try:
                last_val = self.eval(js_predicate, await_promise=False)
                if last_val:
                    return last_val
            except Exception:
                pass
            time.sleep(0.1)
        raise TimeoutError(f"Timeout waiting for browser condition ({desc or js_predicate}); last={last_val!r}")

    def navigate(self, url: str, wait_ready: bool = True) -> None:
        self.call("Page.navigate", {"url": url})
        if wait_ready:
            self.wait_until(
                "document.readyState === 'complete'",
                timeout=12.0,
                desc=f"readyState complete on {url}",
            )

    def close(self) -> None:
        try:
            self._send_frame(0x8, struct.pack("!H", 1000) + b"done")
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


class HeadlessBrowserSession:
    def __init__(self) -> None:
        self.browser_exe = find_browser_executable()
        self.port = pick_free_port()
        self.tmp_dir = tempfile.TemporaryDirectory(prefix="https_e2e_cdp_")
        self.proc: subprocess.Popen[bytes] | None = None
        self.cdp: CDPClient | None = None

    def __enter__(self) -> CDPClient:
        args = [
            self.browser_exe,
            f"--remote-debugging-port={self.port}",
            f"--user-data-dir={self.tmp_dir.name}",
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--ignore-certificate-errors",
            "--window-size=1440,900",
            "about:blank",
        ]
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        ws_url = None
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            try:
                resp = requests.get(f"http://127.0.0.1:{self.port}/json/list", timeout=1.0)
                if resp.status_code == 200:
                    targets = resp.json()
                    page_targets = [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
                    if page_targets:
                        ws_url = page_targets[0]["webSocketDebuggerUrl"]
                        break
            except Exception:
                pass
            time.sleep(0.15)
        if not ws_url:
            raise RuntimeError("Không kết nối được DevTools port của Edge/Chrome headless.")

        self.cdp = CDPClient(ws_url, timeout=15.0)
        self.cdp.debug_port = self.port
        self.cdp.call("Page.enable")
        self.cdp.call("Runtime.enable")
        self.cdp.call("Network.enable")
        return self.cdp

    def __exit__(self, exc_type, exc, tb) -> None:
        if self.cdp:
            self.cdp.close()
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.tmp_dir.cleanup()


HTTP = requests.Session()
HTTP.verify = False


def api_login(base_url: str, username: str, password: str) -> tuple[str, dict[str, Any]]:
    resp = HTTP.post(
        f"{base_url}/api/v1/auth/login",
        json={"ten_dang_nhap": username, "mat_khau": password},
        timeout=10,
    )
    assert resp.status_code == 200, f"Login {username} trên {base_url} trả {resp.status_code}: {resp.text}"
    data = resp.json()
    return data["access_token"], data["user"]


def cleanup_e2e_records(base_url: str = HTTPS_BASE) -> None:
    """Dọn toàn bộ bản ghi test có tiền tố E2E_ / e2e_ khỏi PostgreSQL."""
    token, _ = api_login(base_url, "admin", "admin123")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Xóa đăng ký thi liên quan E2E_ / e2e_
    r = HTTP.get(f"{base_url}/api/v1/dang-ky-thi?limit=500", headers=headers, timeout=10)
    if r.status_code == 200:
        for row in r.json():
            if any(
                str(row.get(k) or "").upper().startswith("E2E_")
                for k in ("ma_ky_thi", "ma_mon", "mssv")
            ):
                HTTP.delete(f"{base_url}/api/v1/dang-ky-thi/{row['id']}", headers=headers, timeout=10)

    # 2. Xóa các danh mục E2E_ / e2e_
    for endpoint, key in [
        ("/api/v1/ky-thi", "ma_ky_thi"),
        ("/api/v1/mon-hoc", "ma_mon"),
        ("/api/v1/sinh-vien", "mssv"),
        ("/api/v1/phong-thi", "ma_phong"),
    ]:
        resp = HTTP.get(f"{base_url}{endpoint}?limit=500", headers=headers, timeout=10)
        if resp.status_code == 200:
            for row in resp.json():
                if str(row.get(key) or "").upper().startswith("E2E_"):
                    HTTP.delete(f"{base_url}{endpoint}/{row['id']}", headers=headers, timeout=10)


def test_live_http_and_caddy_both_origins() -> None:
    """Kiểm tra live HTTP trên cả https://localhost và http://localhost:8080 (static, health, auth, RBAC, CRUD)."""
    static_checks = [
        ("/login.html", 'id="login-form"'),
        ("/index.html", 'id="crud-feedback-banner"'),
        ("/student.html", 'id="student-header"'),
        ("/graph.html", 'id="tab-graph"'),
        ("/calendar.html", 'id="tab-calendar"'),
        ("/stats.html", 'id="tab-stats"'),
        ("/js/core/auth.js", "enforceRouteGuard({ requireAuth: true })"),
        ("/js/core/api.js", "function apiFetch"),
        ("/js/admin/layout.js", "loadSidebarRecentExams"),
        ("/js/admin/crud.js", "hasAdminSessionForCrud"),
    ]

    for base in (HTTPS_BASE, HTTP_BASE):
        # 1. Static files & Caddy Cache-Control
        for path, marker in static_checks:
            resp = HTTP.get(f"{base}{path}", timeout=10)
            assert resp.status_code == 200, f"GET {base}{path} trả {resp.status_code}"
            assert marker in resp.text, f"{base}{path} thiếu {marker}"
            assert "no-cache" in resp.headers.get("Cache-Control", ""), (
                f"{base}{path} thiếu Cache-Control no-cache: {resp.headers}"
            )

        # 2. Health endpoint
        health = HTTP.get(f"{base}/api/v1/health", timeout=10)
        assert health.status_code == 200, f"Health {base} trả {health.status_code}"
        assert health.json().get("status") == "ok"
        assert "no-store" in health.headers.get("Cache-Control", "")

        # 3. Auth login & /auth/me & bad password 401
        bad = HTTP.post(
            f"{base}/api/v1/auth/login",
            json={"ten_dang_nhap": "admin", "mat_khau": "wrong-pass"},
            timeout=10,
        )
        assert bad.status_code == 401, f"Sai mật khẩu phải trả 401, nhận {bad.status_code}"

        admin_tok, admin_user = api_login(base, "admin", "admin123")
        assert admin_user["vai_tro"] == "admin"
        sv_tok, sv_user = api_login(base, "sv01", "student123")
        assert sv_user["vai_tro"] == "sinh_vien"
        assert sv_user["mssv"] == "51.01.104.001"

        me_admin = HTTP.get(
            f"{base}/api/v1/auth/me",
            headers={"Authorization": f"Bearer {admin_tok}"},
            timeout=10,
        )
        assert me_admin.status_code == 200 and me_admin.json()["ho_ten"] == "Quản trị viên Hệ thống"

        me_sv = HTTP.get(
            f"{base}/api/v1/auth/me",
            headers={"Authorization": f"Bearer {sv_tok}"},
            timeout=10,
        )
        assert me_sv.status_code == 200 and me_sv.json()["mssv"] == "51.01.104.001"

        assert HTTP.get(f"{base}/api/v1/auth/me", timeout=10).status_code == 401
        assert (
            HTTP.get(
                f"{base}/api/v1/auth/me",
                headers={"Authorization": "Bearer invalid.jwt.token"},
                timeout=10,
            ).status_code
            == 401
        )

        # 4. RBAC 403 cho sinh_vien
        sv_headers = {"Authorization": f"Bearer {sv_tok}"}
        for admin_ep in ("/api/v1/mon-hoc", "/api/v1/sinh-vien", "/api/v1/phong-thi", "/api/v1/dang-ky-thi"):
            r403 = HTTP.get(f"{base}{admin_ep}", headers=sv_headers, timeout=10)
            assert r403.status_code == 403, f"sv01 gọi GET {admin_ep} phải 403, nhận {r403.status_code}"
        r403_post = HTTP.post(
            f"{base}/api/v1/ky-thi",
            headers=sv_headers,
            json={
                "ma_ky_thi": "E2E_FORBIDDEN",
                "ten_ky_thi": "Forbidden",
                "ngay_bat_dau": "2027-01-01",
                "ngay_ket_thuc": "2027-01-05",
                "so_ca_moi_ngay": 4,
            },
            timeout=10,
        )
        assert r403_post.status_code == 403

        # 5. Live CRUD roundtrip + 409 Conflict + 422 Validation + boundary values (360, 12, 12) + lowercase
        adm_headers = {"Authorization": f"Bearer {admin_tok}"}
        try:
            # 422 boundary test
            r422 = HTTP.post(
                f"{base}/api/v1/mon-hoc",
                headers=adm_headers,
                json={"ma_mon": "E2E_BAD", "ten_mon": "Bad", "thoi_luong_phut": 601, "so_tin_chi": 3},
                timeout=10,
            )
            assert r422.status_code == 422

            # Ky thi
            kt = HTTP.post(
                f"{base}/api/v1/ky-thi",
                headers=adm_headers,
                json={
                    "ma_ky_thi": "E2E_HTTP_KT",
                    "ten_ky_thi": "Kỳ thi HTTP E2E",
                    "ngay_bat_dau": "2027-06-01",
                    "ngay_ket_thuc": "2027-06-10",
                    "so_ca_moi_ngay": 12,
                    "trang_thai": "khoi_tao",
                },
                timeout=10,
            )
            assert kt.status_code == 201, kt.text
            kt_id = kt.json()["id"]
            assert (
                HTTP.post(
                    f"{base}/api/v1/ky-thi",
                    headers=adm_headers,
                    json={
                        "ma_ky_thi": "E2E_HTTP_KT",
                        "ten_ky_thi": "Dup",
                        "ngay_bat_dau": "2027-06-01",
                        "ngay_ket_thuc": "2027-06-10",
                        "so_ca_moi_ngay": 4,
                    },
                    timeout=10,
                ).status_code
                == 409
            )

            # Mon hoc (lowercase + 360 min + 12 credits)
            mh = HTTP.post(
                f"{base}/api/v1/mon-hoc",
                headers=adm_headers,
                json={"ma_mon": "e2e_http_low", "ten_mon": "Môn HTTP E2E", "thoi_luong_phut": 360, "so_tin_chi": 12},
                timeout=10,
            )
            assert mh.status_code == 201, mh.text
            mh_id = mh.json()["id"]
            assert (
                HTTP.post(
                    f"{base}/api/v1/mon-hoc",
                    headers=adm_headers,
                    json={"ma_mon": "e2e_http_low", "ten_mon": "Dup", "thoi_luong_phut": 90, "so_tin_chi": 3},
                    timeout=10,
                ).status_code
                == 409
            )

            # Sinh vien
            sv = HTTP.post(
                f"{base}/api/v1/sinh-vien",
                headers=adm_headers,
                json={"mssv": "E2E_SV_HTTP", "ho_ten": "SV HTTP E2E", "email": "http@e2e.vn", "lop_sinh_hoat": "22E2E"},
                timeout=10,
            )
            assert sv.status_code == 201, sv.text
            sv_id = sv.json()["id"]

            # Phong thi
            pt = HTTP.post(
                f"{base}/api/v1/phong-thi",
                headers=adm_headers,
                json={"ma_phong": "E2E_P_HTTP", "ten_phong": "Phòng HTTP", "suc_chua": 80, "toa_nha": "E2E", "dang_su_dung": True},
                timeout=10,
            )
            assert pt.status_code == 201, pt.text
            pt_id = pt.json()["id"]

            # Dang ky thi + duplicate 409
            dk = HTTP.post(
                f"{base}/api/v1/dang-ky-thi",
                headers=adm_headers,
                json={"ky_thi_id": kt_id, "sinh_vien_id": sv_id, "mon_hoc_id": mh_id},
                timeout=10,
            )
            assert dk.status_code == 201, dk.text
            dk_id = dk.json()["id"]
            assert (
                HTTP.post(
                    f"{base}/api/v1/dang-ky-thi",
                    headers=adm_headers,
                    json={"ky_thi_id": kt_id, "sinh_vien_id": sv_id, "mon_hoc_id": mh_id},
                    timeout=10,
                ).status_code
                == 409
            )

            assert HTTP.delete(f"{base}/api/v1/dang-ky-thi/{dk_id}", headers=adm_headers, timeout=10).status_code == 204
            assert HTTP.delete(f"{base}/api/v1/phong-thi/{pt_id}", headers=adm_headers, timeout=10).status_code == 204
            assert HTTP.delete(f"{base}/api/v1/sinh-vien/{sv_id}", headers=adm_headers, timeout=10).status_code == 204
            assert HTTP.delete(f"{base}/api/v1/mon-hoc/{mh_id}", headers=adm_headers, timeout=10).status_code == 204
            assert HTTP.delete(f"{base}/api/v1/ky-thi/{kt_id}", headers=adm_headers, timeout=10).status_code == 204
        finally:
            cleanup_e2e_records(base)

    print("✓ Live HTTP & Caddy Dual-Origin (HTTPS + HTTP:8080) tests passed!", flush=True)


def browser_login(cdp: CDPClient, username: str, password: str, expected_path: str) -> None:
    cdp.navigate(f"{HTTPS_BASE}/login.html")
    cdp.wait_until("Boolean(document.getElementById('login-form'))", desc="login-form loaded")
    cdp.eval(
        f"""
        (() => {{
          const u = document.getElementById('login-username');
          const p = document.getElementById('login-password');
          u.value = {json.dumps(username)};
          p.value = {json.dumps(password)};
          document.getElementById('login-form').dispatchEvent(new Event('submit', {{ cancelable: true, bubbles: true }}));
        }})()
        """,
        await_promise=False,
    )
    cdp.wait_until(
        f"window.location.pathname.endsWith({json.dumps(expected_path)}) && document.readyState === 'complete'",
        timeout=12.0,
        desc=f"redirect to {expected_path}",
    )


def test_browser_e2e_auth_and_student_portal(cdp: CDPClient) -> None:
    """E2E Trình duyệt thật: Route guard, Admin /auth/me sync + tampering + logout, Student heading hierarchy + non-admin guard."""
    # 1. Unauthenticated route guard trên tất cả trang bảo vệ
    cdp.navigate(f"{HTTPS_BASE}/login.html")
    cdp.eval("localStorage.clear()", await_promise=False)
    for protected in ("/index.html", "/student.html", "/graph.html", "/calendar.html", "/stats.html"):
        cdp.navigate(f"{HTTPS_BASE}{protected}", wait_ready=False)
        cdp.wait_until(
            "window.location.pathname.endsWith('/login.html') && document.readyState === 'complete'",
            timeout=10.0,
            desc=f"route guard redirect from {protected}",
        )

    # 2. Admin login -> /index.html -> /auth/me navbar & sidebar sync
    browser_login(cdp, "admin", "admin123", "/index.html")
    cdp.wait_until(
        "document.getElementById('header-user-name')?.textContent.trim() === 'Quản trị viên Hệ thống'",
        timeout=10.0,
        desc="admin /auth/me header sync",
    )
    ui_info = cdp.eval(
        """
        (() => ({
          headerName: document.getElementById('header-user-name')?.textContent.trim(),
          headerRole: document.getElementById('header-user-role')?.textContent.trim(),
          sidebarUser: document.getElementById('sidebar-user-display')?.textContent.trim(),
          recentText: document.getElementById('sidebar-recent-exams')?.textContent.trim(),
        }))()
        """,
        await_promise=False,
    )
    assert ui_info["headerName"] == "Quản trị viên Hệ thống", ui_info
    assert ui_info["headerRole"] == "Quản trị viên", ui_info
    assert ui_info["sidebarUser"] == "Quản trị viên: Quản trị viên Hệ thống", ui_info
    assert ui_info["recentText"] and "Đang đồng bộ" not in ui_info["recentText"], ui_info

    # Tampered localStorage.current_user + ?role=sinh_vien bị ghi đè bởi JWT & /auth/me
    cdp.eval(
        "localStorage.setItem('current_user', JSON.stringify({ ten_dang_nhap: 'admin', vai_tro: 'sinh_vien' }))",
        await_promise=False,
    )
    cdp.navigate(f"{HTTPS_BASE}/index.html?role=sinh_vien")
    cdp.wait_until(
        "JSON.parse(localStorage.getItem('current_user') || '{}').vai_tro === 'admin'",
        timeout=10.0,
        desc="auth/me overrides tampered current_user",
    )
    assert cdp.eval("window.location.pathname", await_promise=False).endswith("/index.html")

    # Tampered JWT signature -> /auth/me 401 -> redirect /login.html & clear storage
    valid_tok = cdp.eval("localStorage.getItem('access_token')", await_promise=False)
    parts = valid_tok.split(".")
    tampered_tok = f"{parts[0]}.{parts[1]}.tampered_bad_signature_12345"
    cdp.eval(f"localStorage.setItem('access_token', {json.dumps(tampered_tok)})", await_promise=False)
    cdp.navigate(f"{HTTPS_BASE}/index.html", wait_ready=False)
    cdp.wait_until(
        "window.location.pathname.endsWith('/login.html') && !localStorage.getItem('access_token')",
        timeout=10.0,
        desc="401 tampered JWT clears session and redirects to login",
    )

    # Re-login admin & test renderAuthenticatedUserUI(null) + #btn-admin-logout
    browser_login(cdp, "admin", "admin123", "/index.html")
    cdp.wait_until(
        "Boolean(document.getElementById('btn-admin-logout'))",
        timeout=10.0,
        desc="btn-admin-logout ready",
    )
    admin_reset = cdp.eval(
        """
        (() => {
          renderAuthenticatedUserUI(null);
          return {
            headerName: document.getElementById('header-user-name')?.textContent.trim(),
            headerRoleHidden: document.getElementById('header-user-role')?.classList.contains('hidden'),
            sidebarUser: document.getElementById('sidebar-user-display')?.textContent.trim(),
          };
        })()
        """,
        await_promise=False,
    )
    assert admin_reset["headerName"] == "Tài khoản hệ thống", admin_reset
    assert admin_reset["headerRoleHidden"] is True, admin_reset
    assert admin_reset["sidebarUser"] == "Chưa đăng nhập", admin_reset

    cdp.eval("document.getElementById('btn-admin-logout').click()", await_promise=False)
    cdp.wait_until(
        "window.location.pathname.endsWith('/login.html') && document.readyState === 'complete'",
        timeout=10.0,
        desc="admin logout redirect",
    )
    storage_after_admin_logout = cdp.eval(
        "[localStorage.getItem('access_token'), localStorage.getItem('exam_jwt'), localStorage.getItem('current_user')]",
        await_promise=False,
    )
    assert storage_after_admin_logout == [None, None, None], storage_after_admin_logout

    # 3. Student login -> /student.html -> /auth/me sync + heading hierarchy + no unauthorized admin API calls
    browser_login(cdp, "sv01", "student123", "/student.html")
    cdp.wait_until(
        "document.getElementById('student-user-display')?.textContent.includes('Nguyễn Văn Bình')",
        timeout=10.0,
        desc="student /auth/me sync",
    )
    sv_ui = cdp.eval(
        """
        (() => {
          const h1 = document.querySelector('#student-header h1');
          const h2 = document.querySelector('#student-main-content h2');
          const h3 = document.querySelector('#student-main-content h3');
          return {
            display: document.getElementById('student-user-display')?.textContent.trim(),
            roleBadge: document.getElementById('student-role-badge')?.textContent.trim(),
            mssvBadge: document.getElementById('student-mssv-badge')?.textContent.trim(),
            heading: document.getElementById('student-exam-list-heading')?.textContent.trim(),
            h1Size: parseFloat(getComputedStyle(h1).fontSize),
            h2Size: parseFloat(getComputedStyle(h2).fontSize),
            h3Size: parseFloat(getComputedStyle(h3).fontSize),
          };
        })()
        """,
        await_promise=False,
    )
    assert sv_ui["display"] == "Nguyễn Văn Bình | 51.01.104.001", sv_ui
    assert sv_ui.get("roleBadge") is None and sv_ui.get("mssvBadge") is None, sv_ui
    assert sv_ui["heading"] == "Danh sách môn thi cá nhân", sv_ui
    assert sv_ui["h1Size"] > sv_ui["h2Size"] > sv_ui["h3Size"], (
        f"Sai phân cấp heading student.html: {sv_ui['h1Size']} > {sv_ui['h2Size']} > {sv_ui['h3Size']}"
    )

    # Drain old network events, visit /index.html?role=admin -> redirect /student.html without firing admin CRUD/ky-thi calls
    cdp.drain_events(0.1)
    cdp.navigate(f"{HTTPS_BASE}/index.html?role=admin", wait_ready=False)
    cdp.wait_until(
        "window.location.pathname.endsWith('/student.html') && document.readyState === 'complete'",
        timeout=10.0,
        desc="sv01 redirected back from /index.html?role=admin",
    )
    events = cdp.drain_events(0.4)
    sent_urls = [
        evt.get("params", {}).get("request", {}).get("url", "")
        for evt in events
        if evt.get("method") == "Network.requestWillBeSent"
    ]
    forbidden_calls = [
        u for u in sent_urls
        if any(ep in u for ep in ("/api/v1/mon-hoc", "/api/v1/sinh-vien", "/api/v1/phong-thi", "/api/v1/dang-ky-thi"))
    ]
    assert not forbidden_calls, f"Non-admin sv01 vẫn bắn API quản trị khi redirect từ index.html: {forbidden_calls}"

    # Verify renderAuthenticatedUserUI(null) resets student DOM display, then Student logout
    student_reset = cdp.eval(
        """
        (() => {
          renderAuthenticatedUserUI(null);
          return {
            display: document.getElementById('student-user-display')?.textContent.trim(),
            roleBadge: document.getElementById('student-role-badge')?.textContent.trim(),
            mssvBadge: document.getElementById('student-mssv-badge')?.textContent.trim(),
            heading: document.getElementById('student-exam-list-heading')?.textContent.trim(),
          };
        })()
        """,
        await_promise=False,
    )
    assert student_reset["display"] == "Chưa đăng nhập", student_reset
    assert student_reset.get("roleBadge") is None and student_reset.get("mssvBadge") is None, student_reset
    assert student_reset["heading"] == "Danh sách môn thi cá nhân", student_reset

    cdp.eval("document.getElementById('btn-student-logout').click()", await_promise=False)
    cdp.wait_until(
        "window.location.pathname.endsWith('/login.html') && document.readyState === 'complete'",
        timeout=10.0,
        desc="student logout redirect",
    )
    assert cdp.eval(
        "[localStorage.getItem('access_token'), localStorage.getItem('exam_jwt'), localStorage.getItem('current_user')]",
        await_promise=False,
    ) == [None, None, None]

    print("✓ Browser E2E Auth UI & Student Portal tests passed!", flush=True)


def test_browser_e2e_admin_crud_flows(cdp: CDPClient) -> None:
    """E2E Trình duyệt thật: Admin CRUD trên /index.html với PostgreSQL thật, validation 360/12/12, 409, banner, sync & cascade."""
    try:
        browser_login(cdp, "admin", "admin123", "/index.html")
        cdp.wait_until(
            "courseRecords.length >= 15 && studentRecords.length >= 1 && (crudPaginationState.sinh_vien.total >= 100 || studentRecords.length >= 100) && examRecords.length >= 1 && roomRecords.length >= 10 && registrationRecords.length >= 1 && (crudPaginationState.dang_ky_thi.total >= 300 || registrationRecords.length >= 300)",
            timeout=12.0,
            desc="initial PostgreSQL CRUD records loaded",
        )

        # Kiểm tra #crud-feedback-banner ban đầu phải ẩn (display: none)
        assert cdp.eval("getComputedStyle(document.getElementById('crud-feedback-banner')).display", await_promise=False) == "none"

        # 1. Môn học: tạo mới với thoi_luong_phut=360 & so_tin_chi=12 (HTML5 checkValidity phải pass)
        cdp.eval("openCourseModal()", await_promise=False)
        valid_course_form = cdp.eval(
            """
            (() => {
              document.getElementById('course-form-ma').value = 'E2E_MON_1';
              document.getElementById('course-form-ten').value = 'Môn E2E Ban Đầu';
              document.getElementById('course-form-duration').value = '360';
              document.getElementById('course-form-credits').value = '12';
              return document.getElementById('course-crud-form').checkValidity();
            })()
            """,
            await_promise=False,
        )
        assert valid_course_form is True, "HTML5 validation chặn thoi_luong_phut=360 / so_tin_chi=12"
        cdp.eval("document.getElementById('course-crud-form').requestSubmit()", await_promise=False)
        cdp.wait_until(
            "document.getElementById('course-crud-modal').classList.contains('hidden') && courseRecords.some(c => c.ma_mon === 'E2E_MON_1')",
            timeout=10.0,
            desc="course E2E_MON_1 created",
        )
        # Banner hiện flex, bấm đóng -> display phải là none
        assert cdp.eval("getComputedStyle(document.getElementById('crud-feedback-banner')).display", await_promise=False) == "flex"
        assert "E2E_MON_1" in cdp.eval("document.getElementById('crud-feedback-text').textContent", await_promise=False)
        cdp.eval("hideCrudFeedback()", await_promise=False)
        assert cdp.eval("getComputedStyle(document.getElementById('crud-feedback-banner')).display", await_promise=False) == "none"

        # 2. Kiểm tra 409 Conflict khi POST trùng mã môn E2E_MON_1
        cdp.eval("openCourseModal()", await_promise=False)
        cdp.eval(
            """
            (() => {
              document.getElementById('course-form-ma').value = 'E2E_MON_1';
              document.getElementById('course-form-ten').value = 'Môn Trùng Mã';
              document.getElementById('course-form-duration').value = '90';
              document.getElementById('course-form-credits').value = '3';
              document.getElementById('course-crud-form').requestSubmit();
            })()
            """,
            await_promise=False,
        )
        cdp.wait_until(
            "document.getElementById('course-form-error').textContent.trim().length > 0",
            timeout=10.0,
            desc="409 error shown on course-form-error",
        )
        assert not cdp.eval("document.getElementById('course-crud-modal').classList.contains('hidden')", await_promise=False)
        cdp.eval("closeCourseModal()", await_promise=False)

        # 3. Tạo Kỳ thi với so_ca_moi_ngay=12
        cdp.eval("switchCrudEntity('ky_thi'); openExamModal();", await_promise=False)
        valid_exam_form = cdp.eval(
            """
            (() => {
              document.getElementById('exam-form-ma').value = 'E2E_KT_1';
              document.getElementById('exam-form-ten').value = 'Kỳ thi E2E';
              document.getElementById('exam-form-start').value = '2027-07-01';
              document.getElementById('exam-form-end').value = '2027-07-10';
              document.getElementById('exam-form-shifts').value = '12';
              document.getElementById('exam-form-status').value = 'khoi_tao';
              return document.getElementById('exam-crud-form').checkValidity();
            })()
            """,
            await_promise=False,
        )
        assert valid_exam_form is True, "HTML5 validation chặn so_ca_moi_ngay=12"
        cdp.eval("document.getElementById('exam-crud-form').requestSubmit()", await_promise=False)
        cdp.wait_until(
            "document.getElementById('exam-crud-modal').classList.contains('hidden') && examRecords.some(e => e.ma_ky_thi === 'E2E_KT_1')",
            timeout=10.0,
            desc="exam E2E_KT_1 created",
        )

        # 4. Tạo Sinh viên E2E_SV_1 + kiểm tra 409 khi xóa sinh viên gắn nguoi_dung (51.01.104.001)
        cdp.eval("switchCrudEntity('sinh_vien'); openStudentModal();", await_promise=False)
        cdp.eval(
            """
            (() => {
              document.getElementById('sv-form-mssv').value = 'E2E_SV_1';
              document.getElementById('sv-form-hoten').value = 'Sinh Viên E2E';
              document.getElementById('sv-form-email').value = 'sv.e2e@univ.edu.vn';
              document.getElementById('sv-form-lop').value = '22E2E';
              document.getElementById('student-crud-form').requestSubmit();
            })()
            """,
            await_promise=False,
        )
        cdp.wait_until(
            "document.getElementById('student-crud-modal').classList.contains('hidden') && studentRecords.some(s => s.mssv === 'E2E_SV_1')",
            timeout=10.0,
            desc="student E2E_SV_1 created",
        )

        # Raw API DELETE /sinh-vien/{id} (không truyền xoa_tai_khoan=true) vẫn chặn 409 khi SV có tài khoản liên kết
        admin_tok_check, _ = api_login(HTTPS_BASE, "admin", "admin123")
        sv_demo_list = requests.get(
            f"{HTTPS_BASE}/api/v1/sinh-vien?q=51.01.104.001&limit=5",
            headers={"Authorization": f"Bearer {admin_tok_check}"},
            verify=False,
            timeout=5,
        ).json()
        sv_demo = next((s for s in sv_demo_list if s.get("mssv") == "51.01.104.001"), None)
        assert sv_demo is not None, "Không tìm thấy sinh viên seed 51.01.104.001"
        r_del_409 = requests.delete(
            f"{HTTPS_BASE}/api/v1/sinh-vien/{sv_demo['id']}",
            headers={"Authorization": f"Bearer {admin_tok_check}"},
            verify=False,
            timeout=5,
        )
        assert r_del_409.status_code == 409, f"Raw DELETE /sinh-vien/51.01.104.001 phải trả 409, nhận {r_del_409.status_code}"

        # 5. Tạo Đăng ký thi (E2E_KT_1 + E2E_MON_1 + E2E_SV_1), sửa tên môn & tên SV -> bảng Đăng ký thi tự cập nhật
        cdp.eval("switchCrudEntity('dang_ky_thi'); openRegistrationModal();", await_promise=False)
        cdp.eval(
            """
            (() => {
              document.getElementById('reg-form-ky-thi').value = 'E2E_KT_1';
              document.getElementById('reg-form-ma-mon').value = 'E2E_MON_1';
              document.getElementById('reg-form-mssv').value = 'E2E_SV_1';
              document.getElementById('registration-crud-form').requestSubmit();
            })()
            """,
            await_promise=False,
        )
        cdp.wait_until(
            "document.getElementById('registration-crud-modal').classList.contains('hidden') && registrationRecords.some(r => r.ma_mon === 'E2E_MON_1' && r.mssv === 'E2E_SV_1')",
            timeout=10.0,
            desc="registration E2E_MON_1 + E2E_SV_1 created",
        )

        # Sửa tên môn học E2E_MON_1 -> bảng Đăng ký thi phải cập nhật tên mới ngay
        cdp.eval("switchCrudEntity('mon_hoc'); startEditCourse('E2E_MON_1');", await_promise=False)
        cdp.eval(
            """
            (() => {
              document.getElementById('course-form-ten').value = 'Môn E2E Đã Đồng Bộ';
              document.getElementById('course-crud-form').requestSubmit();
            })()
            """,
            await_promise=False,
        )
        cdp.wait_until(
            "document.getElementById('course-crud-modal').classList.contains('hidden') && courseRecords.find(c => c.ma_mon === 'E2E_MON_1')?.ten_mon === 'Môn E2E Đã Đồng Bộ'",
            timeout=10.0,
            desc="course E2E_MON_1 updated",
        )
        reg_text = cdp.eval("document.getElementById('registration-table-body').textContent", await_promise=False)
        assert "Môn E2E Đã Đồng Bộ" in reg_text, "Bảng Đăng ký thi chưa đồng bộ tên môn mới sau PUT"

        # Sửa tên sinh viên E2E_SV_1 -> bảng Đăng ký thi cập nhật họ tên mới ngay
        cdp.eval("switchCrudEntity('sinh_vien'); startEditStudent('E2E_SV_1');", await_promise=False)
        cdp.eval(
            """
            (() => {
              document.getElementById('sv-form-hoten').value = 'Sinh Viên E2E Đã Sửa';
              document.getElementById('student-crud-form').requestSubmit();
            })()
            """,
            await_promise=False,
        )
        cdp.wait_until(
            "document.getElementById('student-crud-modal').classList.contains('hidden') && studentRecords.find(s => s.mssv === 'E2E_SV_1')?.ho_ten === 'Sinh Viên E2E Đã Sửa'",
            timeout=10.0,
            desc="student E2E_SV_1 updated",
        )
        reg_text_sv = cdp.eval("document.getElementById('registration-table-body').textContent", await_promise=False)
        assert "Sinh Viên E2E Đã Sửa" in reg_text_sv, "Bảng Đăng ký thi chưa đồng bộ họ tên SV mới sau PUT"

        # Xóa sinh viên E2E_SV_1 -> registrationRecords & bảng Đăng ký thi phải tự xóa bản ghi liên quan (CASCADE)
        cdp.eval("deleteStudent('E2E_SV_1'); document.getElementById('btn-confirm-delete').click();", await_promise=False)
        cdp.wait_until(
            "document.getElementById('delete-confirm-modal').classList.contains('hidden') && !studentRecords.some(s => s.mssv === 'E2E_SV_1')",
            timeout=10.0,
            desc="student E2E_SV_1 deleted",
        )
        assert cdp.eval(
            "!registrationRecords.some(r => r.mssv === 'E2E_SV_1')",
            await_promise=False,
        ), "registrationRecords vẫn còn bản ghi ma sau khi xóa sinh viên!"

        # 6. Kiểm tra mã chữ thường trong saveRegistrationForm qua UI thật
        admin_tok, _ = api_login(HTTPS_BASE, "admin", "admin123")
        low_resp = HTTP.post(
            f"{HTTPS_BASE}/api/v1/mon-hoc",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"ma_mon": "e2e_low_ui", "ten_mon": "Môn Chữ Thường E2E", "thoi_luong_phut": 90, "so_tin_chi": 3},
            timeout=10,
        )
        assert low_resp.status_code == 201, low_resp.text
        cdp.eval("loadCrudEntity('mon_hoc', { force: true })")
        cdp.wait_until(
            "courseRecords.some(c => c.ma_mon === 'e2e_low_ui')",
            timeout=10.0,
            desc="lowercase course loaded",
        )
        cdp.eval("switchCrudEntity('dang_ky_thi'); openRegistrationModal();", await_promise=False)
        cdp.eval(
            """
            (() => {
              document.getElementById('reg-form-ky-thi').value = 'E2E_KT_1';
              document.getElementById('reg-form-ma-mon').value = 'e2e_low_ui';
              document.getElementById('reg-form-mssv').value = '51.01.104.001';
              document.getElementById('registration-crud-form').requestSubmit();
            })()
            """,
            await_promise=False,
        )
        cdp.wait_until(
            "document.getElementById('registration-crud-modal').classList.contains('hidden') && registrationRecords.some(r => r.ma_mon === 'e2e_low_ui' && r.mssv === '51.01.104.001')",
            timeout=10.0,
            desc="lowercase course registration saved via UI",
        )

        # Sửa đăng ký thi từ e2e_low_ui sang E2E_MON_1 qua UI, rồi xóa môn học E2E_MON_1 kiểm tra cascade
        low_reg_id = cdp.eval(
            "registrationRecords.find(r => r.ma_mon === 'e2e_low_ui' && r.mssv === '51.01.104.001').id",
            await_promise=False,
        )
        cdp.eval(f"startEditRegistration({low_reg_id});", await_promise=False)
        cdp.eval(
            """
            (() => {
              document.getElementById('reg-form-ma-mon').value = 'E2E_MON_1';
              document.getElementById('registration-crud-form').requestSubmit();
            })()
            """,
            await_promise=False,
        )
        cdp.wait_until(
            "document.getElementById('registration-crud-modal').classList.contains('hidden') && registrationRecords.some(r => r.ma_mon === 'E2E_MON_1' && r.mssv === '51.01.104.001') && !registrationRecords.some(r => r.ma_mon === 'e2e_low_ui' && r.mssv === '51.01.104.001')",
            timeout=10.0,
            desc="registration edited from e2e_low_ui to E2E_MON_1",
        )
        cdp.eval("switchCrudEntity('mon_hoc'); deleteCourse('E2E_MON_1'); document.getElementById('btn-confirm-delete').click();", await_promise=False)
        cdp.wait_until(
            "document.getElementById('delete-confirm-modal').classList.contains('hidden') && !courseRecords.some(c => c.ma_mon === 'E2E_MON_1')",
            timeout=10.0,
            desc="course E2E_MON_1 deleted",
        )
        assert cdp.eval(
            "!registrationRecords.some(r => r.ma_mon === 'E2E_MON_1')",
            await_promise=False,
        ), "registrationRecords vẫn còn bản ghi ma sau khi xóa môn học!"

        # 7. Phòng thi CRUD qua UI (tạo -> xóa)
        cdp.eval("switchCrudEntity('phong_thi'); openRoomModal();", await_promise=False)
        cdp.eval(
            """
            (() => {
              document.getElementById('room-form-ma').value = 'E2E_P_1';
              document.getElementById('room-form-ten').value = 'Phòng Thi E2E';
              document.getElementById('room-form-capacity').value = '60';
              document.getElementById('room-form-building').value = 'Nhà E2E';
              document.getElementById('room-form-active').value = 'true';
              document.getElementById('room-crud-form').requestSubmit();
            })()
            """,
            await_promise=False,
        )
        cdp.wait_until(
            "document.getElementById('room-crud-modal').classList.contains('hidden') && roomRecords.some(r => r.ma_phong === 'E2E_P_1')",
            timeout=10.0,
            desc="room E2E_P_1 created",
        )
        cdp.eval("deleteRoom('E2E_P_1'); document.getElementById('btn-confirm-delete').click();", await_promise=False)
        cdp.wait_until(
            "document.getElementById('delete-confirm-modal').classList.contains('hidden') && !roomRecords.some(r => r.ma_phong === 'E2E_P_1')",
            timeout=10.0,
            desc="room E2E_P_1 deleted",
        )

        print("✓ Browser E2E Admin CRUD live UI flows passed!", flush=True)
    finally:
        cleanup_e2e_records(HTTPS_BASE)


def open_second_tab(primary_cdp: CDPClient, url: str = "about:blank") -> tuple[str, CDPClient]:
    assert primary_cdp.debug_port is not None, "CDPClient.debug_port chưa được gán"
    res = primary_cdp.call("Target.createTarget", {"url": url})
    target_id = res["targetId"]
    ws_url = None
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        resp = requests.get(f"http://127.0.0.1:{primary_cdp.debug_port}/json/list", timeout=1.0)
        if resp.status_code == 200:
            for t in resp.json():
                if t.get("id") == target_id and t.get("webSocketDebuggerUrl"):
                    ws_url = t["webSocketDebuggerUrl"]
                    break
        if ws_url:
            break
        time.sleep(0.1)
    if not ws_url:
        raise RuntimeError(f"Không tìm thấy WebSocket URL cho tab mới {target_id}")
    tab_cdp = CDPClient(ws_url, timeout=15.0)
    tab_cdp.debug_port = primary_cdp.debug_port
    tab_cdp.call("Page.enable")
    tab_cdp.call("Runtime.enable")
    tab_cdp.call("Network.enable")
    return target_id, tab_cdp


def close_second_tab(primary_cdp: CDPClient, target_id: str, tab_cdp: CDPClient | None) -> None:
    if tab_cdp is not None:
        tab_cdp.close()
    try:
        primary_cdp.call("Target.closeTarget", {"targetId": target_id})
    except Exception:
        pass


def test_browser_e2e_multitab_storage_sync(cdp: CDPClient) -> None:
    """E2E Trình duyệt thật: Đồng bộ multi-tab handleLogout(), localStorage.clear() (A3b) & chuyển vai trò giữa 2 tab."""
    browser_login(cdp, "admin", "admin123", "/index.html")
    cdp.wait_until(
        "document.getElementById('header-user-name')?.textContent.trim() === 'Quản trị viên Hệ thống'",
        timeout=10.0,
        desc="tab1 admin logged in",
    )

    tab2_id, cdp2 = open_second_tab(cdp, f"{HTTPS_BASE}/index.html")
    try:
        cdp2.wait_until(
            "document.readyState === 'complete' && document.getElementById('header-user-name')?.textContent.trim() === 'Quản trị viên Hệ thống'",
            timeout=12.0,
            desc="tab2 admin ready",
        )

        # 1. handleLogout() ở Tab 2 -> Tab 1 tự redirect về /login.html
        cdp2.eval("document.getElementById('btn-admin-logout').click()", await_promise=False)
        cdp2.wait_until(
            "window.location.pathname.endsWith('/login.html') && document.readyState === 'complete'",
            timeout=10.0,
            desc="tab2 logout redirect",
        )
        cdp.wait_until(
            "window.location.pathname.endsWith('/login.html') && document.readyState === 'complete'",
            timeout=10.0,
            desc="tab1 synced redirect on handleLogout()",
        )

        # 2. localStorage.clear() ở Tab 2 (evt.key === null) -> Tab 1 tự reset & redirect về /login.html
        browser_login(cdp, "admin", "admin123", "/index.html")
        cdp.wait_until(
            "document.getElementById('header-user-name')?.textContent.trim() === 'Quản trị viên Hệ thống'",
            timeout=10.0,
            desc="tab1 admin re-logged in before clear",
        )
        cdp2.navigate(f"{HTTPS_BASE}/index.html")
        cdp2.wait_until(
            "document.getElementById('header-user-name')?.textContent.trim() === 'Quản trị viên Hệ thống'",
            timeout=10.0,
            desc="tab2 admin ready before clear",
        )
        cdp2.eval("localStorage.clear()", await_promise=False)
        cdp.wait_until(
            "window.location.pathname.endsWith('/login.html') && !localStorage.getItem('access_token')",
            timeout=10.0,
            desc="tab1 redirected to /login.html after Tab 2 localStorage.clear()",
        )

        # 3. Cross-tab same-role token update không reload thừa + cross-tab role switch (admin -> sv01) redirect /index.html -> /student.html
        browser_login(cdp, "admin", "admin123", "/index.html")
        cdp.wait_until(
            "document.getElementById('header-user-name')?.textContent.trim() === 'Quản trị viên Hệ thống'",
            timeout=10.0,
            desc="tab1 admin ready before role switch",
        )
        cdp2.navigate(f"{HTTPS_BASE}/index.html")
        cdp2.wait_until(
            "document.getElementById('header-user-name')?.textContent.trim() === 'Quản trị viên Hệ thống'",
            timeout=10.0,
            desc="tab2 admin ready before role switch",
        )

        # Đảm bảo JWT mới có iat/exp khác giây so với token hiện tại để trình duyệt phát StorageEvent
        cdp.eval("window.__sameRoleNoReloadMarker = 'alive'", await_promise=False)
        time.sleep(1.1)
        admin_tok_fresh, _ = api_login(HTTPS_BASE, "admin", "admin123")
        cdp2.eval(f"localStorage.setItem('access_token', {json.dumps(admin_tok_fresh)})", await_promise=False)
        time.sleep(0.5)
        assert cdp.eval("window.location.pathname", await_promise=False).endswith("/index.html")
        assert cdp.eval("window.__sameRoleNoReloadMarker", await_promise=False) == "alive", (
            "Tab 1 bị reload không cần thiết khi token mới ở Tab 2 vẫn cùng vai trò admin trên /index.html!"
        )

        # Ghi đè access_token bằng token sinh_vien (sv01) ở Tab 2 -> Tab 1 tự chuyển từ /index.html sang /student.html
        sv_tok, _ = api_login(HTTPS_BASE, "sv01", "student123")
        cdp2.eval(f"localStorage.setItem('access_token', {json.dumps(sv_tok)})", await_promise=False)
        cdp.wait_until(
            "window.location.pathname.endsWith('/student.html') && document.readyState === 'complete'",
            timeout=12.0,
            desc="tab1 redirected to /student.html on cross-tab sv01 role switch",
        )
        cdp.wait_until(
            "document.getElementById('student-user-display')?.textContent.includes('Nguyễn Văn Bình')",
            timeout=10.0,
            desc="tab1 student profile synced after role switch redirect",
        )

        print("✓ Browser E2E Multi-tab storage sync & role switch passed!", flush=True)
    finally:
        close_second_tab(cdp, tab2_id, cdp2)
        cdp.navigate(f"{HTTPS_BASE}/login.html")
        cdp.eval("localStorage.clear()", await_promise=False)


def test_browser_e2e_crud_network_failure_and_retry(cdp: CDPClient) -> None:
    """E2E Trình duyệt thật: CDP Fetch.failRequest giả lập lỗi mạng GET /api/v1/mon-hoc -> hiển thị role='alert' + nút 'Thử lại' -> phục hồi dữ liệu thật."""
    browser_login(cdp, "admin", "admin123", "/index.html")
    cdp.navigate(f"{HTTPS_BASE}/login.html")

    fetch_enabled = False
    try:
        cdp.call(
            "Fetch.enable",
            {"patterns": [{"urlPattern": "*/api/v1/mon-hoc*", "requestStage": "Request"}]},
        )
        fetch_enabled = True
        cdp.drain_events(0.05)

        cdp.navigate(f"{HTTPS_BASE}/index.html", wait_ready=False)
        paused = cdp.wait_for_event("Fetch.requestPaused", timeout=12.0)
        req_id = paused["params"]["requestId"]
        cdp.call("Fetch.failRequest", {"requestId": req_id, "errorReason": "Failed"})

        cdp.call("Fetch.disable")
        fetch_enabled = False

        cdp.wait_until(
            "document.readyState === 'complete' && Boolean(document.querySelector('#course-table-body [role=\"alert\"] button'))",
            timeout=12.0,
            desc="course table error row with Thử lại button",
        )
        err_state = cdp.eval(
            """
            (() => {
              const alertEl = document.querySelector('#course-table-body [role="alert"]');
              const btn = alertEl ? alertEl.querySelector('button') : null;
              return {
                courseCount: courseRecords.length,
                stateError: crudEntityState.mon_hoc.error,
                alertText: alertEl ? alertEl.textContent.trim() : '',
                btnText: btn ? btn.textContent.trim() : '',
              };
            })()
            """,
            await_promise=False,
        )
        assert err_state["courseCount"] == 0, err_state
        assert err_state["stateError"], err_state
        assert err_state["btnText"] == "Thử lại", err_state

        cdp.eval("document.querySelector('#course-table-body [role=\"alert\"] button').click()", await_promise=False)
        cdp.wait_until(
            "courseRecords.length >= 15 && document.querySelector('#course-table-body [role=\"alert\"]') === null && document.querySelectorAll('#course-table-body tr').length >= 15",
            timeout=12.0,
            desc="course table reloaded after clicking Thử lại",
        )
        print("✓ Browser E2E CRUD network failure + Thử lại retry passed!", flush=True)
    finally:
        if fetch_enabled:
            try:
                cdp.call("Fetch.disable")
            except Exception:
                pass


if __name__ == "__main__":
    cleanup_e2e_records(HTTPS_BASE)
    test_live_http_and_caddy_both_origins()
    with HeadlessBrowserSession() as cdp:
        test_browser_e2e_auth_and_student_portal(cdp)
        test_browser_e2e_multitab_storage_sync(cdp)
        test_browser_e2e_crud_network_failure_and_retry(cdp)
        test_browser_e2e_admin_crud_flows(cdp)
    print("ALL DAY 8 FRONTEND E2E TESTS PASSED!", flush=True)
