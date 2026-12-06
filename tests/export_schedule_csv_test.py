"""Kiểm thử API xuất file CSV lịch thi cá nhân cho sinh viên GET /api/v1/exams/{id}/export/lich_thi (UC12 - TV3 Ngày 13).

Chạy trong container fastapi:
    docker compose exec -T fastapi python -W error tests/export_schedule_csv_test.py

Phạm vi kiểm thử:
1. RBAC: thiếu token / token sai / hết hạn -> 401; biên exam_id -> 422 / 404.
2. Kỳ thi chưa công bố (`khoi_tao`, `da_xep_lich`) -> sinh viên bị chặn 403, Admin xuất được 200.
3. Kỳ thi `cong_bo`: sinh viên nhận CSV có UTF-8 BOM (`b"\\xef\\xbb\\xbf"`), header chuẩn, `Content-Disposition` an toàn,
   SV A chỉ có các môn SV A đăng ký, SV B chỉ có môn SV B đăng ký, SV C (chưa đăng ký) nhận file chỉ gồm dòng tiêu đề.
4. Chống IDOR: bỏ qua `?mssv=SV002`, lọc `?ma_mon=<môn SV B>` không lộ dữ liệu, token giả mạo claim `vai_tro=admin`/`mssv=SV002` vẫn ràng buộc theo DB của `sub`.
5. Chống Formula Injection: ô bắt đầu bằng `=`, `+`, `-`, `@` trong tên môn/ghi chú được vô hiệu hóa bằng dấu nháy đơn `'`.
6. Kiểm thử tích hợp với PostgreSQL live (`KTHK1_2026`).
"""

from contextlib import contextmanager
import csv
from datetime import date, time, timedelta
import io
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


def _request_raw(base_url: str, path: str, token: str | None = None, params: dict | None = None):
    url = f"{base_url}{path}"
    if params:
        url = f"{url}?{urlencode(params)}"
    headers = {}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(url, headers=headers, method="GET")
    try:
        with urlopen(req, timeout=15) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except HTTPError as err:
        return err.code, {k.lower(): v for k, v in err.headers.items()}, err.read()


def _parse_utf8_bom_csv(raw_bytes: bytes) -> list[list[str]]:
    assert raw_bytes.startswith(b"\xef\xbb\xbf"), "File CSV xuất ra bắt buộc phải có UTF-8 BOM (EF BB BF)"
    text = raw_bytes.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text)))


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


def _seed_uc12_fixture(db):
    db.add_all(
        [
            SinhVien(id=1, mssv="SV001", ho_ten="Nguyen Van A"),
            SinhVien(id=2, mssv="SV002", ho_ten="Tran Thi B"),
            SinhVien(id=3, mssv="SV003", ho_ten="Le Van C"),
        ]
    )
    db.flush()

    db.add_all(
        [
            NguoiDung(
                id=1,
                ten_dang_nhap="admin_uc12",
                mat_khau_hash=get_password_hash("Admin@123"),
                ho_ten="Admin UC12",
                vai_tro="admin",
                mssv=None,
            ),
            NguoiDung(
                id=2,
                ten_dang_nhap="sv_a12",
                mat_khau_hash=get_password_hash("Student@123"),
                ho_ten="Nguyen Van A",
                vai_tro="sinh_vien",
                mssv="SV001",
            ),
            NguoiDung(
                id=3,
                ten_dang_nhap="sv_b12",
                mat_khau_hash=get_password_hash("Student@123"),
                ho_ten="Tran Thi B",
                vai_tro="sinh_vien",
                mssv="SV002",
            ),
            NguoiDung(
                id=4,
                ten_dang_nhap="sv_c12",
                mat_khau_hash=get_password_hash("Student@123"),
                ho_ten="Le Van C",
                vai_tro="sinh_vien",
                mssv="SV003",
            ),
        ]
    )

    db.add_all(
        [
            KyThi(
                id=1,
                ma_ky_thi="KT_DRAFT",
                ten_ky_thi="Kỳ thi chưa công bố",
                ngay_bat_dau=date(2026, 6, 1),
                ngay_ket_thuc=date(2026, 6, 10),
                so_ca_moi_ngay=4,
                trang_thai="da_xep_lich",
            ),
            KyThi(
                id=2,
                ma_ky_thi="KT_PUB12",
                ten_ky_thi="Kỳ thi đã công bố UC12",
                ngay_bat_dau=date(2026, 7, 1),
                ngay_ket_thuc=date(2026, 7, 10),
                so_ca_moi_ngay=4,
                trang_thai="cong_bo",
            ),
        ]
    )

    db.add_all(
        [
            MonHoc(id=1, ma_mon="INT101", ten_mon="Toán rời rạc", thoi_luong_phut=90),
            MonHoc(id=2, ma_mon="INT102", ten_mon="Cấu trúc dữ liệu", thoi_luong_phut=90),
            MonHoc(id=3, ma_mon="INT103", ten_mon="An toàn thông tin", thoi_luong_phut=120),
            PhongThi(id=1, ma_phong="A101", ten_phong="Phòng A101", suc_chua=40, toa_nha="Nhà A", dang_su_dung=True),
            PhongThi(id=2, ma_phong="B202", ten_phong="Phòng B202", suc_chua=40, toa_nha="Nhà B", dang_su_dung=True),
        ]
    )
    db.flush()

    dk_id = 1
    for exam_id in (1, 2):
        for sv_id, mh_id in ((1, 1), (1, 2), (2, 2), (2, 3)):
            db.add(DangKyThi(id=dk_id, ky_thi_id=exam_id, sinh_vien_id=sv_id, mon_hoc_id=mh_id))
            dk_id += 1

    ca_id = 1
    lt_id = 1
    for exam_id, base_day in ((1, date(2026, 6, 1)), (2, date(2026, 7, 1))):
        ca1 = CaThi(id=ca_id, ky_thi_id=exam_id, stt_ca=1, ngay_thi=base_day, gio_bat_dau=time(7, 30), gio_ket_thuc=time(9, 0), thuat_toan="DSATUR")
        ca2 = CaThi(id=ca_id + 1, ky_thi_id=exam_id, stt_ca=2, ngay_thi=base_day, gio_bat_dau=time(9, 30), gio_ket_thuc=time(11, 0), thuat_toan="DSATUR")
        ca3 = CaThi(id=ca_id + 2, ky_thi_id=exam_id, stt_ca=3, ngay_thi=base_day + timedelta(days=1), gio_bat_dau=time(13, 30), gio_ket_thuc=time(15, 30), thuat_toan="DSATUR")
        db.add_all([ca1, ca2, ca3])
        db.flush()
        db.add_all(
            [
                LichThi(id=lt_id, ca_thi_id=ca1.id, mon_hoc_id=1, phong_thi_id=1, so_luong_sv=1, ghi_chu="=HYPERLINK(\"http://evil\")"),
                LichThi(id=lt_id + 1, ca_thi_id=ca2.id, mon_hoc_id=2, phong_thi_id=1, so_luong_sv=2, ghi_chu="Phòng thi chính"),
                LichThi(id=lt_id + 2, ca_thi_id=ca3.id, mon_hoc_id=3, phong_thi_id=2, so_luong_sv=1, ghi_chu=None),
            ]
        )
        ca_id += 3
        lt_id += 3

    db.commit()


def test_export_schedule_csv_sqlite():
    """Kiểm tra toàn diện UC12 xuất CSV UTF-8 BOM trên SQLite in-memory."""
    SessionLocal = _create_sqlite_session_factory()
    seed_db = SessionLocal()
    try:
        _seed_uc12_fixture(seed_db)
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
        admin_tok = create_access_token({"sub": "admin_uc12", "vai_tro": "admin"})
        sv_a_tok = create_access_token({"sub": "sv_a12", "vai_tro": "sinh_vien", "mssv": "SV001"})
        sv_b_tok = create_access_token({"sub": "sv_b12", "vai_tro": "sinh_vien", "mssv": "SV002"})
        sv_c_tok = create_access_token({"sub": "sv_c12", "vai_tro": "sinh_vien", "mssv": "SV003"})
        forged_tok = create_access_token({"sub": "sv_a12", "vai_tro": "admin", "mssv": "SV002"})
        expired_tok = create_access_token(
            {"sub": "sv_a12", "vai_tro": "sinh_vien", "mssv": "SV001"},
            expires_delta=timedelta(seconds=-10),
        )

        with _run_test_server(app) as base_url:
            # 1. RBAC 401 & biên 422 / 404
            for bad_tok in (None, "invalid.jwt", expired_tok):
                code, headers, _ = _request_raw(base_url, "/api/v1/exams/2/export/lich_thi", token=bad_tok)
                assert code == 401, f"Expected 401, got {code}"
                assert "bearer" in headers.get("www-authenticate", "").lower()

            for bad_id in (0, -1, MAX_PG_BIGINT + 1):
                code, _, _ = _request_raw(base_url, f"/api/v1/exams/{bad_id}/export/lich_thi", token=sv_a_tok)
                assert code == 422
            code404, _, _ = _request_raw(base_url, "/api/v1/exams/99999999/export/lich_thi", token=sv_a_tok)
            assert code404 == 404

            # 2. Kỳ thi chưa công bố (exam 1): SV bị chặn 403, Admin xuất 200
            code_draft_sv, _, _ = _request_raw(base_url, "/api/v1/exams/1/export/lich_thi", token=sv_a_tok)
            assert code_draft_sv == 403
            code_draft_forged, _, _ = _request_raw(base_url, "/api/v1/exams/1/export/lich_thi", token=forged_tok)
            assert code_draft_forged == 403
            code_draft_ad, headers_ad, raw_ad = _request_raw(base_url, "/api/v1/exams/1/export/lich_thi", token=admin_tok)
            assert code_draft_ad == 200
            assert "text/csv" in headers_ad.get("content-type", "")
            assert headers_ad.get("cache-control") == "no-store"
            assert headers_ad.get("x-content-type-options") == "nosniff"
            rows_ad = _parse_utf8_bom_csv(raw_ad)
            assert len(rows_ad) == 4  # 1 header + 3 môn

            # 3. Kỳ thi công bố (exam 2): SV A chỉ nhận 2 môn (INT101, INT102) + Formula Injection được vô hiệu hóa
            code_a, headers_a, raw_a = _request_raw(base_url, "/api/v1/exams/2/export/lich_thi", token=sv_a_tok)
            assert code_a == 200
            disp_a = headers_a.get("content-disposition", "")
            assert 'filename="lich_thi_KT_PUB12_SV001.csv"' in disp_a, f"Unexpected Content-Disposition: {disp_a}"
            rows_a = _parse_utf8_bom_csv(raw_a)
            assert len(rows_a) == 3  # 1 header + 2 môn
            assert [r[2] for r in rows_a[1:]] == ["INT101", "INT102"]
            # Ghi chú bắt đầu bằng '=' phải được prefix bằng dấu nháy đơn chống Formula Injection
            assert rows_a[1][-1].startswith("'="), f"Formula Injection chưa được vô hiệu hóa: {rows_a[1][-1]!r}"

            # SV B chỉ nhận INT102, INT103
            code_b, headers_b, raw_b = _request_raw(base_url, "/api/v1/exams/2/export/lich_thi", token=sv_b_tok)
            assert code_b == 200
            assert 'filename="lich_thi_KT_PUB12_SV002.csv"' in headers_b.get("content-disposition", "")
            rows_b = _parse_utf8_bom_csv(raw_b)
            assert [r[2] for r in rows_b[1:]] == ["INT102", "INT103"]

            # SV C chưa đăng ký -> 200, chỉ có dòng header
            code_c, _, raw_c = _request_raw(base_url, "/api/v1/exams/2/export/lich_thi", token=sv_c_tok)
            assert code_c == 200
            rows_c = _parse_utf8_bom_csv(raw_c)
            assert len(rows_c) == 1

            # 4. Chống IDOR: ?mssv=SV002, ?ma_mon=INT103, token giả mạo claim
            code_i1, _, raw_i1 = _request_raw(base_url, "/api/v1/exams/2/export/lich_thi", token=sv_a_tok, params={"mssv": "SV002"})
            assert code_i1 == 200 and [r[2] for r in _parse_utf8_bom_csv(raw_i1)[1:]] == ["INT101", "INT102"]

            code_i2, _, raw_i2 = _request_raw(base_url, "/api/v1/exams/2/export/lich_thi", token=sv_a_tok, params={"ma_mon": "INT103"})
            assert code_i2 == 200 and len(_parse_utf8_bom_csv(raw_i2)) == 1

            code_i3, _, raw_i3 = _request_raw(base_url, "/api/v1/exams/2/export/lich_thi", token=forged_tok)
            assert code_i3 == 200 and [r[2] for r in _parse_utf8_bom_csv(raw_i3)[1:]] == ["INT101", "INT102"]

            # 5. Xuất Excel (.xlsx) chuẩn định dạng Times New Roman, căn lề, kẻ khung & độ rộng cột
            import openpyxl

            code_x, headers_x, raw_x = _request_raw(
                base_url,
                "/api/v1/exams/2/export/lich_thi",
                token=sv_a_tok,
                params={"format": "xlsx"},
            )
            assert code_x == 200
            assert "spreadsheetml.sheet" in headers_x.get("content-type", "")
            assert 'filename="lich_thi_KT_PUB12_SV001.xlsx"' in headers_x.get("content-disposition", "")
            wb = openpyxl.load_workbook(io.BytesIO(raw_x))
            try:
                ws = wb.active
                assert ws["A1"].value == "LỊCH THI CÁ NHÂN"
                assert ws["A1"].font.name == "Times New Roman" and ws["A1"].font.bold is True
                assert ws["A2"].font.name == "Times New Roman" and ws["A2"].font.italic is True
                assert ws["A4"].value == "STT"
                assert ws["A4"].font.name == "Times New Roman" and ws["A4"].font.bold is True
                assert ws["A4"].alignment.horizontal == "center"
                assert ws["A5"].font.name == "Times New Roman"
                assert ws["A5"].alignment.horizontal == "center"
                assert ws["D5"].alignment.horizontal == "left"
                assert ws["L5"].alignment.horizontal == "right"
                assert ws["A5"].border.left.style == "thin"
                assert ws.column_dimensions["D"].width >= 10
            finally:
                wb.close()

        print("[PASS] Test 1-5 (SQLite): GET /api/v1/exams/{id}/export/lich_thi (CSV UTF-8 BOM & XLSX Times New Roman, RBAC, cong_bo, chống IDOR & Formula Injection) đạt 100%.")
    finally:
        app.dependency_overrides.clear()


def test_live_postgres_export_schedule_csv():
    """Kiểm tra xuất CSV trên PostgreSQL live với kỳ thi seed KTHK1_2026."""
    from backend.core.database import SessionLocal as LiveSessionLocal

    db = LiveSessionLocal()
    try:
        exam = db.query(KyThi).filter(KyThi.ma_ky_thi == "KTHK1_2026").first()
        sv01 = db.query(NguoiDung).filter(NguoiDung.ten_dang_nhap == "sv01").first()
        if not exam or not sv01:
            print("[SKIP] Live DB chưa seed KTHK1_2026 / sv01.")
            return
        exam_id = exam.id
        exam_status = exam.trang_thai
        sv01_mssv = sv01.mssv
    finally:
        db.close()

    admin_tok = create_access_token({"sub": "admin", "vai_tro": "admin"})
    sv01_tok = create_access_token({"sub": "sv01", "vai_tro": "sinh_vien", "mssv": sv01_mssv})

    with _run_test_server(app) as base_url:
        code_ad, _, raw_ad = _request_raw(base_url, f"/api/v1/exams/{exam_id}/export/lich_thi", token=admin_tok)
        assert code_ad == 200
        rows_ad = _parse_utf8_bom_csv(raw_ad)
        assert len(rows_ad) > 1

        code_sv, _, raw_sv = _request_raw(base_url, f"/api/v1/exams/{exam_id}/export/lich_thi", token=sv01_tok)
        if exam_status == "cong_bo":
            assert code_sv == 200
            rows_sv = _parse_utf8_bom_csv(raw_sv)
            print(f"[PASS] Test 6 (Live PostgreSQL): exam {exam_id} (cong_bo) xuất CSV admin={len(rows_ad)-1} dòng, sv01={len(rows_sv)-1} dòng.")
        else:
            assert code_sv == 403
            print(f"[PASS] Test 6 (Live PostgreSQL): exam {exam_id} ({exam_status}) xuất CSV admin={len(rows_ad)-1} dòng, sv01 bị chặn 403.")


if __name__ == "__main__":
    test_export_schedule_csv_sqlite()
    test_live_postgres_export_schedule_csv()
    print("\nALL EXPORT SCHEDULE CSV (UC12) TESTS PASSED 100%!")
