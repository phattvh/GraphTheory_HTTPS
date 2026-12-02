"""Kiểm thử API thống kê KPI & dữ liệu biểu đồ phân tích GET /api/v1/exams/{id}/stats (UC13, UC14 - TV3 Ngày 12).

Chạy trong container fastapi:
    docker compose exec -T fastapi python -W error tests/exam_stats_api_test.py

Phạm vi kiểm thử:
1. RBAC: thiếu token / token sai / hết hạn -> 401; sinh viên -> 403.
2. Validate path/query biên: exam_id <= 0 / > MAX_PG_BIGINT / top_n ngoài [1,20] -> 422; không tồn tại -> 404.
3. Kỳ thi rỗng (chưa có đăng ký): 200 với total_courses=0, is_scheduled=False, algorithm_comparison=None.
4. Kỳ thi có đăng ký nhưng chưa xếp lịch: 200 với đồ thị |V|, |E|, top_degree_courses, algorithm_comparison (Dry-Run) & shifts_breakdown=[].
5. Kỳ thi đã xếp lịch (`POST /schedule`): 200 với đầy đủ KPI (0% xung đột, avg_room_utilization_percent > 0),
   `top_degree_courses` sắp xếp giảm dần theo deg(v), `daily_exam_distribution` tổng bằng tổng SV, `shifts_breakdown` và `algorithm_comparison`.
6. Kiểm thử tích hợp với PostgreSQL live (`KTHK1_2026`).
"""

from contextlib import contextmanager
from datetime import date, timedelta
import json
import os
import socket
import sys
import threading
import time as time_mod
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import uvicorn
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core.database import Base, get_db
from backend.core.security import create_access_token, get_password_hash
from backend.main import app
from backend.models import DangKyThi, KyThi, MonHoc, NguoiDung, PhongThi, SinhVien
from backend.schemas.master_data import MAX_PG_BIGINT


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def _run_test_server(asgi_app):
    port = _get_free_port()
    config = uvicorn.Config(asgi_app, host="127.0.0.1", port=port, log_level="error", ws="none")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time_mod.time() + 10.0
    while not server.started:
        if time_mod.time() > deadline:
            raise RuntimeError("Không thể khởi động Uvicorn test server.")
        time_mod.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


def _request_api(base_url: str, method: str, path: str, token: str | None = None, params: dict | None = None, body: dict | None = None):
    url = f"{base_url}{path}"
    if params:
        url = f"{url}?{urlencode(params)}"
    headers = {}
    data = None
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, dict(resp.headers), (json.loads(raw) if raw else None)
    except HTTPError as err:
        raw = err.read().decode("utf-8")
        return err.code, dict(err.headers), (json.loads(raw) if raw else None)


def _create_sqlite_session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _seed_stats_fixture(db):
    """Tạo 2 kỳ thi (1 có đăng ký 4 môn / 4 SV tạo tam giác + 1 đỉnh lá, 1 kỳ thi rỗng)."""
    svs = [
        SinhVien(id=1, mssv="SV101", ho_ten="Nguyen A"),
        SinhVien(id=2, mssv="SV102", ho_ten="Tran B"),
        SinhVien(id=3, mssv="SV103", ho_ten="Le C"),
        SinhVien(id=4, mssv="SV104", ho_ten="Pham D"),
    ]
    db.add_all(svs)
    db.flush()

    db.add_all(
        [
            NguoiDung(
                id=1,
                ten_dang_nhap="admin_stats",
                mat_khau_hash=get_password_hash("Admin@123"),
                ho_ten="Admin Stats",
                vai_tro="admin",
                mssv=None,
            ),
            NguoiDung(
                id=2,
                ten_dang_nhap="sv_stats",
                mat_khau_hash=get_password_hash("Student@123"),
                ho_ten="Nguyen A",
                vai_tro="sinh_vien",
                mssv="SV101",
            ),
        ]
    )

    db.add_all(
        [
            KyThi(
                id=1,
                ma_ky_thi="KT_STATS",
                ten_ky_thi="Kỳ thi kiểm thử thống kê",
                ngay_bat_dau=date(2026, 8, 1),
                ngay_ket_thuc=date(2026, 8, 10),
                so_ca_moi_ngay=4,
                trang_thai="khoi_tao",
            ),
            KyThi(
                id=2,
                ma_ky_thi="KT_EMPTY",
                ten_ky_thi="Kỳ thi rỗng",
                ngay_bat_dau=date(2026, 9, 1),
                ngay_ket_thuc=date(2026, 9, 5),
                so_ca_moi_ngay=4,
                trang_thai="khoi_tao",
            ),
        ]
    )

    db.add_all(
        [
            MonHoc(id=1, ma_mon="M01", ten_mon="Toán rời rạc", thoi_luong_phut=90),
            MonHoc(id=2, ma_mon="M02", ten_mon="Cấu trúc dữ liệu", thoi_luong_phut=90),
            MonHoc(id=3, ma_mon="M03", ten_mon="Mạng máy tính", thoi_luong_phut=90),
            MonHoc(id=4, ma_mon="M04", ten_mon="An toàn thông tin", thoi_luong_phut=90),
            PhongThi(id=1, ma_phong="P101", ten_phong="Phòng 101", suc_chua=20, toa_nha="A", dang_su_dung=True),
            PhongThi(id=2, ma_phong="P102", ten_phong="Phòng 102", suc_chua=20, toa_nha="A", dang_su_dung=True),
        ]
    )
    db.flush()

    # Đồ thị cho exam 1:
    # SV1: M01, M02, M03 (tạo tam giác K3 giữa M01-M02-M03 -> mỗi đỉnh deg >= 2)
    # SV2: M01, M04 (nối thêm M01-M04 -> M01 có deg = 3 cao nhất!)
    # SV3: M02
    # SV4: M04
    dk_pairs = [
        (1, 1), (1, 2), (1, 3),
        (2, 1), (2, 4),
        (3, 2),
        (4, 4),
    ]
    for idx, (sv_id, mh_id) in enumerate(dk_pairs, start=1):
        db.add(DangKyThi(id=idx, ky_thi_id=1, sinh_vien_id=sv_id, mon_hoc_id=mh_id))
    db.commit()


def test_exam_stats_api_sqlite():
    """Kiểm tra toàn diện GET /api/v1/exams/{id}/stats trên SQLite in-memory."""
    SessionLocal = _create_sqlite_session_factory()
    seed_db = SessionLocal()
    try:
        _seed_stats_fixture(seed_db)
    finally:
        seed_db.close()

    def _override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        admin_tok = create_access_token({"sub": "admin_stats", "vai_tro": "admin"})
        sv_tok = create_access_token({"sub": "sv_stats", "vai_tro": "sinh_vien", "mssv": "SV101"})
        expired_tok = create_access_token(
            {"sub": "admin_stats", "vai_tro": "admin"},
            expires_delta=timedelta(seconds=-5),
        )

        with _run_test_server(app) as base_url:
            # 1. RBAC 401 / 403
            for bad_tok in (None, "invalid.jwt", expired_tok):
                code, _, _ = _request_api(base_url, "GET", "/api/v1/exams/1/stats", token=bad_tok)
                assert code == 401, f"Expected 401, got {code}"

            code_sv, _, _ = _request_api(base_url, "GET", "/api/v1/exams/1/stats", token=sv_tok)
            assert code_sv == 403, f"Expected 403 for student, got {code_sv}"

            # 2. Validate 422 / 404
            for bad_id in (0, -1, MAX_PG_BIGINT + 1):
                code, _, _ = _request_api(base_url, "GET", f"/api/v1/exams/{bad_id}/stats", token=admin_tok)
                assert code == 422
            for bad_top in (0, 21):
                code, _, _ = _request_api(base_url, "GET", "/api/v1/exams/1/stats", token=admin_tok, params={"top_n": bad_top})
                assert code == 422
            code404, _, _ = _request_api(base_url, "GET", "/api/v1/exams/99999999/stats", token=admin_tok)
            assert code404 == 404

            # 3. Kỳ thi rỗng (exam 2)
            code, _, empty_body = _request_api(base_url, "GET", "/api/v1/exams/2/stats", token=admin_tok)
            assert code == 200
            assert empty_body["total_courses"] == 0
            assert empty_body["total_edges"] == 0
            assert empty_body["total_students"] == 0
            assert empty_body["is_scheduled"] is False
            assert empty_body["shifts_breakdown"] == []
            assert empty_body["top_degree_courses"] == []
            assert empty_body["algorithm_comparison"] is None

            # 4. Kỳ thi chưa xếp lịch (exam 1)
            code, _, unsched = _request_api(base_url, "GET", "/api/v1/exams/1/stats", token=admin_tok, params={"top_n": 3})
            assert code == 200
            assert unsched["total_courses"] == 4
            assert unsched["total_edges"] == 4
            assert unsched["total_students"] == 4
            assert unsched["total_registrations"] == 7
            assert unsched["total_rooms"] == 2
            assert unsched["is_scheduled"] is False
            assert unsched["total_shifts"] == 0
            assert len(unsched["top_degree_courses"]) == 3
            assert unsched["top_degree_courses"][0]["ma_mon"] == "M01"
            assert unsched["top_degree_courses"][0]["degree"] == 3
            assert unsched["top_degree_courses"][0]["stt_ca"] is None
            assert unsched["algorithm_comparison"] is not None
            assert unsched["dsatur_shifts"] == 3
            assert unsched["welsh_powell_shifts"] == 3

            # 5. Chạy xếp lịch thật rồi gọi lại /stats
            code_run, _, _ = _request_api(
                base_url, "POST", "/api/v1/exams/1/schedule", token=admin_tok, body={"algorithm": "DSATUR"}
            )
            assert code_run == 200

            code, _, sched = _request_api(base_url, "GET", "/api/v1/exams/1/stats", token=admin_tok)
            assert code == 200
            assert sched["is_scheduled"] is True
            assert sched["thuat_toan"] == "DSATUR"
            assert sched["total_shifts"] == 3
            assert sched["conflict_edges_count"] == 0
            assert sched["conflict_rate_percent"] == 0.0
            assert sched["avg_room_utilization_percent"] > 0.0
            assert len(sched["shifts_breakdown"]) == 3
            assert sched["top_degree_courses"][0]["ma_mon"] == "M01"
            assert sched["top_degree_courses"][0]["stt_ca"] is not None
            # Tổng sinh viên trong phân bố daily_exam_distribution phải khớp đúng 4 SV
            dist_total = sum(b["students"] for b in sched["daily_exam_distribution"])
            assert dist_total == 4, f"Expected 4 students across daily buckets, got {dist_total}"

        print("[PASS] Test 1-5 (SQLite): GET /api/v1/exams/{id}/stats (RBAC, 422/404, empty, unscheduled & scheduled KPI/charts) đạt 100%.")
    finally:
        app.dependency_overrides.clear()


def test_live_postgres_exam_stats():
    """Kiểm tra GET /api/v1/exams/{id}/stats trên PostgreSQL live với kỳ thi seed KTHK1_2026."""
    from backend.core.database import SessionLocal as LiveSessionLocal

    db = LiveSessionLocal()
    try:
        exam = db.query(KyThi).filter(KyThi.ma_ky_thi == "KTHK1_2026").first()
        if exam is None:
            print("[SKIP] Live DB chưa seed KTHK1_2026.")
            return
        exam_id = exam.id
    finally:
        db.close()

    admin_tok = create_access_token({"sub": "admin", "vai_tro": "admin"})
    with _run_test_server(app) as base_url:
        code, _, data = _request_api(base_url, "GET", f"/api/v1/exams/{exam_id}/stats", token=admin_tok)
        assert code == 200
        assert data["total_courses"] > 0
        assert data["total_students"] > 0
        assert data["total_registrations"] > 0
        assert data["conflict_edges_count"] == 0
        assert len(data["top_degree_courses"]) == min(5, data["total_courses"])
        assert data["algorithm_comparison"] is not None
        print(
            f"[PASS] Test 6 (Live PostgreSQL): exam {exam_id} — "
            f"{data['total_courses']} môn, {data['total_edges']} cạnh, {data['total_shifts']} ca, "
            f"util={data['avg_room_utilization_percent']}%, top1={data['top_degree_courses'][0]['ma_mon']} "
            f"(deg={data['top_degree_courses'][0]['degree']})."
        )


if __name__ == "__main__":
    test_exam_stats_api_sqlite()
    test_live_postgres_exam_stats()
    print("\nALL EXAM STATS API (UC13, UC14) TESTS PASSED 100%!")
