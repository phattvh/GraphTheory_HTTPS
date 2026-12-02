"""Kiểm thử API lấy lịch thi cá nhân cho sinh viên — UC11 (TV3 Ngày 11).

Chạy trong container fastapi:
    docker compose exec -T fastapi python -W error tests/student_schedule_api_test.py

Phạm vi kiểm thử:
1. RBAC 401 khi thiếu token / token sai / token hết hạn.
2. Kiểm tra trạng thái kỳ thi: `khoi_tao` và `da_xep_lich` -> 403 cho sinh viên, 200 cho Admin.
3. Kỳ thi `cong_bo`: SV A chỉ thấy môn SV A đăng ký, SV B chỉ thấy môn SV B đăng ký, SV C (chưa đăng ký) nhận items=[].
4. Chống IDOR: bỏ qua query `?mssv=SV002`, lọc `?ma_mon=<môn SV B>` trả rỗng, token giả mạo claim `vai_tro=admin` / `mssv=SV002` vẫn bị ràng buộc theo DB của `sub`.
5. Bộ lọc & phân trang (`ma_mon`, `q`, `skip`, `limit`) chỉ hoạt động trong phạm vi môn sinh viên đăng ký; biên `404` / `422`.
6. Kiểm thử tích hợp với PostgreSQL live (`KTHK1_2026`).
"""

from contextlib import contextmanager
from datetime import date, time, timedelta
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
from backend.models import (
    CaThi,
    DangKyThi,
    KyThi,
    LichThi,
    MonHoc,
    NguoiDung,
    PhongThi,
    SinhVien,
)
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


def _request_api(base_url: str, method: str, path: str, token: str | None = None, params: dict | None = None):
    url = f"{base_url}{path}"
    if params:
        url = f"{url}?{urlencode(params)}"
    headers = {}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(url, headers=headers, method=method)
    try:
        with urlopen(req, timeout=10) as resp:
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


def _seed_uc11_fixture(db):
    """Tạo 3 kỳ thi (khoi_tao, da_xep_lich, cong_bo), 3 môn, 3 SV và tài khoản tương ứng."""
    sv_a = SinhVien(id=1, mssv="SV001", ho_ten="Nguyen Van A")
    sv_b = SinhVien(id=2, mssv="SV002", ho_ten="Tran Thi B")
    sv_c = SinhVien(id=3, mssv="SV003", ho_ten="Le Van C")
    db.add_all([sv_a, sv_b, sv_c])
    db.flush()

    db.add_all(
        [
            NguoiDung(
                id=1,
                ten_dang_nhap="admin_uc11",
                mat_khau_hash=get_password_hash("Admin@123"),
                ho_ten="Admin UC11",
                vai_tro="admin",
                mssv=None,
            ),
            NguoiDung(
                id=2,
                ten_dang_nhap="sv_a",
                mat_khau_hash=get_password_hash("Student@123"),
                ho_ten="Nguyen Van A",
                vai_tro="sinh_vien",
                mssv="SV001",
            ),
            NguoiDung(
                id=3,
                ten_dang_nhap="sv_b",
                mat_khau_hash=get_password_hash("Student@123"),
                ho_ten="Tran Thi B",
                vai_tro="sinh_vien",
                mssv="SV002",
            ),
            NguoiDung(
                id=4,
                ten_dang_nhap="sv_c",
                mat_khau_hash=get_password_hash("Student@123"),
                ho_ten="Le Van C",
                vai_tro="sinh_vien",
                mssv="SV003",
            ),
        ]
    )

    exam_init = KyThi(
        id=1,
        ma_ky_thi="KT_INIT",
        ten_ky_thi="Kỳ thi mới khởi tạo",
        ngay_bat_dau=date(2026, 6, 1),
        ngay_ket_thuc=date(2026, 6, 10),
        so_ca_moi_ngay=4,
        trang_thai="khoi_tao",
    )
    exam_sched = KyThi(
        id=2,
        ma_ky_thi="KT_SCHED",
        ten_ky_thi="Kỳ thi đã xếp lịch chưa công bố",
        ngay_bat_dau=date(2026, 6, 11),
        ngay_ket_thuc=date(2026, 6, 20),
        so_ca_moi_ngay=4,
        trang_thai="da_xep_lich",
    )
    exam_pub = KyThi(
        id=3,
        ma_ky_thi="KT_PUB",
        ten_ky_thi="Kỳ thi đã công bố chính thức",
        ngay_bat_dau=date(2026, 7, 1),
        ngay_ket_thuc=date(2026, 7, 10),
        so_ca_moi_ngay=4,
        trang_thai="cong_bo",
    )
    db.add_all([exam_init, exam_sched, exam_pub])

    m1 = MonHoc(id=1, ma_mon="INT101", ten_mon="Toán rời rạc", thoi_luong_phut=90)
    m2 = MonHoc(id=2, ma_mon="INT102", ten_mon="Cấu trúc dữ liệu", thoi_luong_phut=90)
    m3 = MonHoc(id=3, ma_mon="INT103", ten_mon="An toàn thông tin", thoi_luong_phut=120)
    p1 = PhongThi(id=1, ma_phong="A101", ten_phong="Phòng A101", suc_chua=40, toa_nha="Nhà A")
    p2 = PhongThi(id=2, ma_phong="B202", ten_phong="Phòng B202", suc_chua=40, toa_nha="Nhà B")
    db.add_all([m1, m2, m3, p1, p2])
    db.flush()

    # SV A: INT101, INT102 | SV B: INT102, INT103 | SV C: không đăng ký môn nào
    dk_id = 1
    for exam_id in (2, 3):
        for sv_id, mh_id in ((1, 1), (1, 2), (2, 2), (2, 3)):
            db.add(DangKyThi(id=dk_id, ky_thi_id=exam_id, sinh_vien_id=sv_id, mon_hoc_id=mh_id))
            dk_id += 1

    ca_id = 1
    lt_id = 1
    for exam_id, base_day in ((2, date(2026, 6, 11)), (3, date(2026, 7, 1))):
        ca1 = CaThi(
            id=ca_id,
            ky_thi_id=exam_id,
            stt_ca=1,
            ngay_thi=base_day,
            gio_bat_dau=time(7, 30),
            gio_ket_thuc=time(9, 0),
            thuat_toan="DSATUR",
        )
        ca2 = CaThi(
            id=ca_id + 1,
            ky_thi_id=exam_id,
            stt_ca=2,
            ngay_thi=base_day,
            gio_bat_dau=time(9, 30),
            gio_ket_thuc=time(11, 0),
            thuat_toan="DSATUR",
        )
        ca3 = CaThi(
            id=ca_id + 2,
            ky_thi_id=exam_id,
            stt_ca=3,
            ngay_thi=base_day + timedelta(days=1),
            gio_bat_dau=time(13, 30),
            gio_ket_thuc=time(15, 30),
            thuat_toan="DSATUR",
        )
        db.add_all([ca1, ca2, ca3])
        db.flush()

        db.add_all(
            [
                LichThi(id=lt_id, ca_thi_id=ca1.id, mon_hoc_id=1, phong_thi_id=1, so_luong_sv=1),
                LichThi(id=lt_id + 1, ca_thi_id=ca2.id, mon_hoc_id=2, phong_thi_id=1, so_luong_sv=2),
                LichThi(id=lt_id + 2, ca_thi_id=ca3.id, mon_hoc_id=3, phong_thi_id=2, so_luong_sv=1),
            ]
        )
        ca_id += 3
        lt_id += 3

    db.commit()


def test_student_personal_schedule_api():
    """Kiểm tra toàn diện UC11 trên SQLite in-memory."""
    SessionLocal = _create_sqlite_session_factory()
    seed_db = SessionLocal()
    try:
        _seed_uc11_fixture(seed_db)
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
        admin_tok = create_access_token({"sub": "admin_uc11", "vai_tro": "admin"})
        sv_a_tok = create_access_token({"sub": "sv_a", "vai_tro": "sinh_vien", "mssv": "SV001"})
        sv_b_tok = create_access_token({"sub": "sv_b", "vai_tro": "sinh_vien", "mssv": "SV002"})
        sv_c_tok = create_access_token({"sub": "sv_c", "vai_tro": "sinh_vien", "mssv": "SV003"})
        # Token giả mạo claim vai_tro=admin & mssv=SV002 nhưng sub vẫn là sv_a
        forged_tok = create_access_token({"sub": "sv_a", "vai_tro": "admin", "mssv": "SV002"})
        expired_tok = create_access_token(
            {"sub": "sv_a", "vai_tro": "sinh_vien", "mssv": "SV001"},
            expires_delta=timedelta(seconds=-10),
        )

        with _run_test_server(app) as base_url:
            # 1. Thiếu token / token sai / hết hạn -> 401
            for bad_tok in (None, "bad.jwt", expired_tok):
                code, headers, _ = _request_api(base_url, "GET", "/api/v1/exams/3/schedule", token=bad_tok)
                assert code == 401, f"Expected 401, got {code}"
                www_auth = {k.lower(): v for k, v in headers.items()}.get("www-authenticate", "")
                assert "bearer" in www_auth.lower()

            # 2. Kỳ thi chưa công bố (khoi_tao=1, da_xep_lich=2) -> SV bị chặn 403, Admin vẫn 200
            for unpub_id in (1, 2):
                code, _, body = _request_api(base_url, "GET", f"/api/v1/exams/{unpub_id}/schedule", token=sv_a_tok)
                assert code == 403, f"Unpublished exam {unpub_id} expected 403, got {code}"
                assert "công bố" in body["detail"].lower()

                code_f, _, _ = _request_api(base_url, "GET", f"/api/v1/exams/{unpub_id}/schedule", token=forged_tok)
                assert code_f == 403, "Forged admin claim must still be blocked on unpublished exam"

                code_ad, _, _ = _request_api(base_url, "GET", f"/api/v1/exams/{unpub_id}/schedule", token=admin_tok)
                assert code_ad == 200

            # 3. Kỳ thi đã công bố (exam 3): phân tách đúng dữ liệu cá nhân theo MSSV từ JWT
            code, _, body_ad = _request_api(base_url, "GET", "/api/v1/exams/3/schedule", token=admin_tok)
            assert code == 200 and body_ad["total_items"] == 3
            assert {it["ma_mon"] for it in body_ad["items"]} == {"INT101", "INT102", "INT103"}

            code, _, body_a = _request_api(base_url, "GET", "/api/v1/exams/3/schedule", token=sv_a_tok)
            assert code == 200
            assert body_a["ky_thi_id"] == 3 and body_a["trang_thai"] == "cong_bo"
            assert body_a["total_items"] == 2
            assert [it["ma_mon"] for it in body_a["items"]] == ["INT101", "INT102"]

            code, _, body_b = _request_api(base_url, "GET", "/api/v1/exams/3/schedule", token=sv_b_tok)
            assert code == 200 and body_b["total_items"] == 2
            assert [it["ma_mon"] for it in body_b["items"]] == ["INT102", "INT103"]

            code, _, body_c = _request_api(base_url, "GET", "/api/v1/exams/3/schedule", token=sv_c_tok)
            assert code == 200 and body_c["total_items"] == 0 and body_c["items"] == []

            # 4. Chống IDOR:
            # 4a. Query ?mssv=SV002 bị bỏ qua hoàn toàn
            code, _, body_idor1 = _request_api(
                base_url, "GET", "/api/v1/exams/3/schedule", token=sv_a_tok, params={"mssv": "SV002"}
            )
            assert code == 200 and [it["ma_mon"] for it in body_idor1["items"]] == ["INT101", "INT102"]

            # 4b. SV A lọc theo môn chỉ SV B đăng ký (INT103) -> rỗng
            code, _, body_idor2 = _request_api(
                base_url, "GET", "/api/v1/exams/3/schedule", token=sv_a_tok, params={"ma_mon": "INT103"}
            )
            assert code == 200 and body_idor2["total_items"] == 0 and body_idor2["items"] == []

            # 4c. Token giả mạo claim vai_tro=admin & mssv=SV002 (nhưng sub=sv_a) -> vẫn chỉ thấy SV001
            code, _, body_idor3 = _request_api(base_url, "GET", "/api/v1/exams/3/schedule", token=forged_tok)
            assert code == 200 and [it["ma_mon"] for it in body_idor3["items"]] == ["INT101", "INT102"]

            # 5. Bộ lọc & phân trang trong phạm vi môn của SV A + biên 404/422
            code, _, body_q = _request_api(
                base_url, "GET", "/api/v1/exams/3/schedule", token=sv_a_tok, params={"q": "rời rạc"}
            )
            assert code == 200 and [it["ma_mon"] for it in body_q["items"]] == ["INT101"]

            code, _, body_p = _request_api(
                base_url, "GET", "/api/v1/exams/3/schedule", token=sv_a_tok, params={"skip": 1, "limit": 1}
            )
            assert code == 200 and body_p["total_items"] == 2
            assert [it["ma_mon"] for it in body_p["items"]] == ["INT102"]

            code404, _, _ = _request_api(base_url, "GET", "/api/v1/exams/99999999/schedule", token=sv_a_tok)
            assert code404 == 404
            for bad_id in (0, -1, MAX_PG_BIGINT + 1):
                code422, _, _ = _request_api(base_url, "GET", f"/api/v1/exams/{bad_id}/schedule", token=sv_a_tok)
                assert code422 == 422

        print("[PASS] Test 1-5 (SQLite): UC11 lịch thi cá nhân sinh viên (401/403/cong_bo/chống IDOR/lọc/phân trang) đạt 100%.")
    finally:
        app.dependency_overrides.clear()


def test_live_postgres_student_schedule():
    """Kiểm tra trên PostgreSQL live với tài khoản seed (admin & sv01)."""
    from backend.core.database import SessionLocal as LiveSessionLocal

    db = LiveSessionLocal()
    try:
        exam = db.query(KyThi).filter(KyThi.ma_ky_thi == "KTHK1_2026").first()
        sv01 = db.query(NguoiDung).filter(NguoiDung.ten_dang_nhap == "sv01").first()
        admin = db.query(NguoiDung).filter(NguoiDung.ten_dang_nhap == "admin").first()
        if not exam or not sv01 or not admin:
            print("[SKIP] Live DB chưa seed đủ KTHK1_2026 / sv01 / admin.")
            return

        exam_id = exam.id
        exam_status = exam.trang_thai
        sv01_mssv = sv01.mssv
        sv01_registered = {
            row[0]
            for row in db.query(MonHoc.ma_mon)
            .join(DangKyThi, DangKyThi.mon_hoc_id == MonHoc.id)
            .join(SinhVien, DangKyThi.sinh_vien_id == SinhVien.id)
            .filter(DangKyThi.ky_thi_id == exam_id, SinhVien.mssv == sv01_mssv)
            .all()
        }
    finally:
        db.close()

    sv01_tok = create_access_token({"sub": "sv01", "vai_tro": "sinh_vien", "mssv": sv01_mssv})
    admin_tok = create_access_token({"sub": "admin", "vai_tro": "admin"})

    with _run_test_server(app) as base_url:
        code_ad, _, _ = _request_api(base_url, "GET", f"/api/v1/exams/{exam_id}/schedule", token=admin_tok)
        assert code_ad == 200

        code_sv, _, body_sv = _request_api(base_url, "GET", f"/api/v1/exams/{exam_id}/schedule", token=sv01_tok)
        if exam_status == "cong_bo":
            assert code_sv == 200
            returned_courses = {it["ma_mon"] for it in body_sv["items"]}
            assert returned_courses.issubset(sv01_registered)
            print(f"[PASS] Test 6 (Live PostgreSQL): exam {exam_id} (cong_bo) trả {len(returned_courses)} môn của sv01.")
        else:
            assert code_sv == 403, f"Expected 403 for unpublished live exam ({exam_status}), got {code_sv}"
            print(f"[PASS] Test 6 (Live PostgreSQL): exam {exam_id} ({exam_status}) chặn sv01 với 403 Forbidden.")


if __name__ == "__main__":
    test_student_personal_schedule_api()
    test_live_postgres_student_schedule()
    print("\nALL STUDENT SCHEDULE API (UC11) TESTS PASSED 100%!")
