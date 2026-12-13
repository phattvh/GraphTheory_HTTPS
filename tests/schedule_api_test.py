"""Kiểm thử tự động API xếp lịch (POST) và tra cứu lịch thi toàn trường (GET) /api/v1/exams/{exam_id}/schedule (UC08, UC10).

Chạy trong container fastapi:
    docker compose exec -T fastapi python tests/schedule_api_test.py
"""

import asyncio
from datetime import date, time, timedelta
import json
from pathlib import Path
import sys
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlencode

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.core.database import Base, SessionLocal, get_db
from backend.core.security import create_access_token, get_password_hash
from backend.main import app
from backend.models.models import (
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


async def _asgi_call(
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
    token: Optional[str] = None,
    scheme: str = "Bearer",
    params: Optional[Dict[str, Any]] = None,
) -> Tuple[int, Dict[str, str], Any]:
    """Gọi trực tiếp FastAPI ASGI app trong tiến trình (không cần httpx)."""
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    headers = [(b"accept", b"application/json")]
    if body is not None:
        headers.append((b"content-type", b"application/json"))
        headers.append((b"content-length", str(len(raw_body)).encode("ascii")))
    if token is not None:
        auth_val = f"{scheme} {token}" if scheme else token
        headers.append((b"authorization", auth_val.encode("ascii")))

    route_path, _, existing_qs = path.partition("?")
    if params:
        encoded = urlencode(params)
        qs_str = f"{existing_qs}&{encoded}" if existing_qs else encoded
    else:
        qs_str = existing_qs

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": route_path,
        "raw_path": route_path.encode("ascii"),
        "query_string": qs_str.encode("utf-8"),
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 8000),
    }

    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        return {"type": "http.request", "body": b"", "more_body": False}

    status_code = 500
    resp_headers: Dict[str, str] = {}
    chunks: list[bytes] = []

    async def send(message):
        nonlocal status_code, resp_headers
        if message["type"] == "http.response.start":
            status_code = int(message["status"])
            resp_headers = {
                k.decode("latin-1").lower(): v.decode("latin-1")
                for k, v in message.get("headers", [])
            }
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    await app(scope, receive, send)
    payload_bytes = b"".join(chunks)
    parsed = json.loads(payload_bytes.decode("utf-8")) if payload_bytes else None
    return status_code, resp_headers, parsed


def request_api(
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
    token: Optional[str] = None,
    scheme: str = "Bearer",
    params: Optional[Dict[str, Any]] = None,
) -> Tuple[int, Dict[str, str], Any]:
    return asyncio.run(
        _asgi_call(method, path, body=body, token=token, scheme=scheme, params=params)
    )


def _build_inmemory_test_db():
    """Khởi tạo CSDL SQLite in-memory có đủ tài khoản admin/sinh_vien, kỳ thi, môn học, đăng ký & phòng."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    db = TestingSession()

    admin_user = NguoiDung(
        id=1,
        ten_dang_nhap="admin_sched",
        mat_khau_hash=get_password_hash("AdminPass123!"),
        vai_tro="admin",
        ho_ten="Admin Phòng Đào tạo",
    )
    student_user = NguoiDung(
        id=2,
        ten_dang_nhap="sv_sched",
        mat_khau_hash=get_password_hash("SvPass123!"),
        vai_tro="sinh_vien",
        mssv="51.01.104.001",
        ho_ten="Nguyễn Văn An",
    )
    db.add_all([admin_user, student_user])

    exam_full = KyThi(
        id=1,
        ma_ky_thi="KTHK1_TEST",
        ten_ky_thi="Kỳ thi kiểm thử xếp lịch",
        ngay_bat_dau=date(2026, 12, 15),
        ngay_ket_thuc=date(2026, 12, 25),
        so_ca_moi_ngay=4,
        trang_thai="khoi_tao",
    )
    exam_empty = KyThi(
        id=2,
        ma_ky_thi="KT_EMPTY_TEST",
        ten_ky_thi="Kỳ thi rỗng chưa có đăng ký",
        ngay_bat_dau=date(2026, 12, 26),
        ngay_ket_thuc=date(2026, 12, 30),
        so_ca_moi_ngay=4,
        trang_thai="khoi_tao",
    )
    db.add_all([exam_full, exam_empty])

    courses = [
        MonHoc(id=1, ma_mon="COMP1701", ten_mon="Lý thuyết Đồ thị", thoi_luong_phut=90, so_tin_chi=3),
        MonHoc(id=2, ma_mon="COMP1016", ten_mon="Cấu trúc Dữ liệu", thoi_luong_phut=90, so_tin_chi=3),
        MonHoc(id=3, ma_mon="COMP1018", ten_mon="Cơ sở Dữ liệu", thoi_luong_phut=90, so_tin_chi=3),
        MonHoc(id=4, ma_mon="COMP1401", ten_mon="Mạng Máy tính", thoi_luong_phut=90, so_tin_chi=3),
    ]
    students = [
        SinhVien(id=1, mssv="51.01.104.001", ho_ten="Nguyễn Văn An", lop_sinh_hoat="51.CNTT.A"),
        SinhVien(id=2, mssv="51.01.103.005", ho_ten="Trần Thị Bình", lop_sinh_hoat="51.SPTIN.A"),
        SinhVien(id=3, mssv="51.01.104.008", ho_ten="Lê Hoàng Cường", lop_sinh_hoat="51.CNTT.B"),
    ]
    db.add_all(courses + students)

    # Tạo tam giác xung đột K3 (COMP1701-COMP1016-COMP1018) + 1 môn độc lập COMP1401 -> tối ưu đúng 3 ca thi
    regs = [
        DangKyThi(id=1, ky_thi_id=1, sinh_vien_id=1, mon_hoc_id=1),
        DangKyThi(id=2, ky_thi_id=1, sinh_vien_id=1, mon_hoc_id=2),
        DangKyThi(id=3, ky_thi_id=1, sinh_vien_id=2, mon_hoc_id=2),
        DangKyThi(id=4, ky_thi_id=1, sinh_vien_id=2, mon_hoc_id=3),
        DangKyThi(id=5, ky_thi_id=1, sinh_vien_id=3, mon_hoc_id=1),
        DangKyThi(id=6, ky_thi_id=1, sinh_vien_id=3, mon_hoc_id=3),
        DangKyThi(id=7, ky_thi_id=1, sinh_vien_id=3, mon_hoc_id=4),
    ]
    db.add_all(regs)

    # Khởi tạo 1 phòng đang bảo trì (dang_su_dung=False) để kiểm tra lỗi 422 khi không có phòng khả dụng
    db.add(
        PhongThi(
            id=1,
            ma_phong="P_MAINT",
            ten_phong="Phòng bảo trì",
            suc_chua=60,
            dang_su_dung=False,
        )
    )
    db.commit()
    db.close()
    return TestingSession


def test_schedule_api_auth_validation_and_algorithms() -> None:
    """Kiểm tra toàn diện RBAC (401/403), validate tham số (422/404), biên nghiệp vụ & DSATUR/WELSH_POWELL."""
    TestingSession = _build_inmemory_test_db()

    def _override_get_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        admin_token = create_access_token({"sub": "admin_sched", "vai_tro": "admin"})
        sv_token = create_access_token(
            {"sub": "sv_sched", "vai_tro": "sinh_vien", "mssv": "51.01.104.001"}
        )
        forged_sv_token = create_access_token(
            {"sub": "sv_sched", "vai_tro": "admin", "mssv": "51.01.104.001"}
        )
        expired_admin_token = create_access_token(
            {"sub": "admin_sched", "vai_tro": "admin"},
            expires_delta=timedelta(seconds=-5),
        )

        # 1. Thiếu token / token rác / hết hạn -> 401
        for bad_tok in (None, "bad.jwt.token", expired_admin_token):
            code, headers, _ = request_api("POST", "/api/v1/exams/1/schedule", token=bad_tok)
            assert code == 401, f"Expected 401 for token={bad_tok!r}, got {code}"
            assert "bearer" in headers.get("www-authenticate", "").lower()

        # 2. Sinh viên thường & sinh viên giả mạo claim vai_tro=admin -> 403 Forbidden
        for tok in (sv_token, forged_sv_token):
            code, _, body = request_api(
                "POST",
                "/api/v1/exams/1/schedule",
                body={"algorithm": "DSATUR"},
                token=tok,
            )
            assert code == 403, f"Expected 403 for student token, got {code}: {body}"

        # 3. Tham số sai (algorithm lạ, field thừa, exam_id <= 0 hoặc tràn BIGINT) -> 422
        code, _, _ = request_api(
            "POST",
            "/api/v1/exams/1/schedule",
            body={"algorithm": "GREEDY"},
            token=admin_token,
        )
        assert code == 422, f"Invalid algorithm expected 422, got {code}"

        code, _, _ = request_api(
            "POST",
            "/api/v1/exams/1/schedule",
            body={"algorithm": "DSATUR", "unknown": True},
            token=admin_token,
        )
        assert code == 422, f"Extra body field expected 422, got {code}"

        for bad_exam_id in (0, -5, MAX_PG_BIGINT + 1):
            code, _, _ = request_api(
                "POST",
                f"/api/v1/exams/{bad_exam_id}/schedule",
                body={"algorithm": "DSATUR"},
                token=admin_token,
            )
            assert code == 422, f"Bad exam_id={bad_exam_id} expected 422, got {code}"

        # 4. Kỳ thi không tồn tại -> 404
        code, _, _ = request_api(
            "POST",
            "/api/v1/exams/99999999/schedule",
            body={"algorithm": "DSATUR"},
            token=admin_token,
        )
        assert code == 404, f"Missing exam expected 404, got {code}"

        # 5. Kỳ thi rỗng (0 đăng ký) -> 422
        code, _, body = request_api(
            "POST",
            "/api/v1/exams/2/schedule",
            body={"algorithm": "DSATUR"},
            token=admin_token,
        )
        assert code == 422, f"Empty exam expected 422, got {code}: {body}"

        # 6. Chưa có phòng dang_su_dung=True -> 422
        code, _, body = request_api(
            "POST",
            "/api/v1/exams/1/schedule",
            body={"algorithm": "DSATUR"},
            token=admin_token,
        )
        assert code == 422, f"No active rooms expected 422, got {code}: {body}"

        # Thêm 2 phòng thi khả dụng và chạy lại với default body, DSATUR và WELSH_POWELL
        db = TestingSession()
        db.add_all(
            [
                PhongThi(id=2, ma_phong="A101", ten_phong="Phòng A101", suc_chua=60, dang_su_dung=True),
                PhongThi(id=3, ma_phong="A102", ten_phong="Phòng A102", suc_chua=40, dang_su_dung=True),
            ]
        )
        db.commit()
        db.close()

        # 7a. Gọi không truyền body -> mặc định DSATUR
        code, _, body = request_api("POST", "/api/v1/exams/1/schedule", token=admin_token)
        assert code == 200, f"Default body DSATUR expected 200, got {code}: {body}"
        assert body["algorithm"] == "DSATUR"
        assert body["ky_thi_id"] == 1 and body["ma_ky_thi"] == "KTHK1_TEST"
        assert body["is_valid"] is True
        assert body["total_courses"] == 4
        assert body["total_students"] == 7
        assert body["total_shifts"] == 3
        assert body["verifier"]["summary"]["total_violations"] == 0

        # 7b. Gọi tường minh DSATUR và WELSH_POWELL
        for algo in ("DSATUR", "WELSH_POWELL"):
            code, _, body = request_api(
                "POST",
                "/api/v1/exams/1/schedule",
                body={"algorithm": algo},
                token=admin_token,
            )
            assert code == 200, f"{algo} expected 200, got {code}: {body}"
            assert body["algorithm"] == algo
            assert body["is_valid"] is True
            assert body["total_courses"] == 4
            assert body["total_students"] == 7
            assert body["verifier"]["summary"]["total_violations"] == 0
            assert len(body["shifts"]) == body["total_shifts"]

        print(
            "[PASS] Test 1-7: POST /api/v1/exams/{id}/schedule đạt 100% "
            "(RBAC 401/403, validate 422/404, DSATUR & WELSH_POWELL 0% xung đột)."
        )
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_live_postgres_seed_exam_if_available() -> None:
    """Test 8 (Tích hợp PostgreSQL nếu DB đang chạy): chạy API trên kỳ thi mẫu KTHK1_2026."""
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db.close()
        print("[SKIP] PostgreSQL container chưa chạy — bỏ qua bước tích hợp live DB.")
        return

    try:
        from scripts.seed import SEED_EXAM_CODE, seed_database

        seed_database()
        exam = db.query(KyThi).filter(KyThi.ma_ky_thi == SEED_EXAM_CODE).first()
        admin = db.query(NguoiDung).filter(NguoiDung.vai_tro == "admin").first()
        assert exam is not None and admin is not None
        if exam.trang_thai == "cong_bo":
            exam.trang_thai = "da_xep_lich"
            db.commit()

        admin_token = create_access_token({"sub": admin.ten_dang_nhap, "vai_tro": "admin"})
        for algo in ("DSATUR", "WELSH_POWELL"):
            code, _, body = request_api(
                "POST",
                f"/api/v1/exams/{exam.id}/schedule",
                body={"algorithm": algo},
                token=admin_token,
            )
            assert code == 200, f"Live Postgres {algo} expected 200, got {code}: {body}"
            assert body["is_valid"] is True
            assert body["total_courses"] == 9
            assert body["total_students"] == 84
            assert body["verifier"]["summary"]["total_violations"] == 0

        print(
            f"[PASS] Test 8 (Live PostgreSQL): POST /api/v1/exams/{exam.id}/schedule "
            "(DSATUR & WELSH_POWELL, 9/9 môn, 84/84 SV, 0% xung đột)."
        )
    finally:
        db.close()


def test_get_exam_schedule_admin_and_filters() -> None:
    """Test 9 (UC10 - TV4 Ngày 9): GET /api/v1/exams/{exam_id}/schedule cho Admin + lọc môn/phòng/ca/ngày/q."""
    TestingSession = _build_inmemory_test_db()

    db = TestingSession()
    try:
        db.add_all(
            [
                PhongThi(
                    id=2,
                    ma_phong="A101",
                    ten_phong="Phòng thi A101",
                    suc_chua=60,
                    toa_nha="Nhà A",
                    dang_su_dung=True,
                ),
                PhongThi(
                    id=3,
                    ma_phong="B201",
                    ten_phong="Phòng thi B201",
                    suc_chua=45,
                    toa_nha="Nhà B",
                    dang_su_dung=True,
                ),
            ]
        )
        db.add_all(
            [
                CaThi(
                    id=10,
                    ky_thi_id=1,
                    stt_ca=1,
                    ngay_thi=date(2026, 12, 15),
                    gio_bat_dau=time(7, 30),
                    gio_ket_thuc=time(9, 0),
                    thuat_toan="DSATUR",
                ),
                CaThi(
                    id=11,
                    ky_thi_id=1,
                    stt_ca=2,
                    ngay_thi=date(2026, 12, 16),
                    gio_bat_dau=time(9, 30),
                    gio_ket_thuc=time(11, 0),
                    thuat_toan="DSATUR",
                ),
            ]
        )
        db.add_all(
            [
                LichThi(
                    id=101,
                    ca_thi_id=10,
                    mon_hoc_id=1,
                    phong_thi_id=2,
                    so_luong_sv=55,
                    ghi_chu="Phòng chính",
                ),
                LichThi(
                    id=102,
                    ca_thi_id=10,
                    mon_hoc_id=1,
                    phong_thi_id=3,
                    so_luong_sv=25,
                    ghi_chu="Chia phòng 2/2",
                ),
                LichThi(
                    id=103,
                    ca_thi_id=11,
                    mon_hoc_id=2,
                    phong_thi_id=2,
                    so_luong_sv=40,
                    ghi_chu=None,
                ),
                LichThi(
                    id=104,
                    ca_thi_id=11,
                    mon_hoc_id=3,
                    phong_thi_id=3,
                    so_luong_sv=30,
                    ghi_chu=None,
                ),
            ]
        )
        db.commit()
    finally:
        db.close()

    def _override_get_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        admin_token = create_access_token({"sub": "admin_sched", "vai_tro": "admin"})
        sv_token = create_access_token(
            {"sub": "sv_sched", "vai_tro": "sinh_vien", "mssv": "51.01.104.001"}
        )
        expired_token = create_access_token(
            {"sub": "admin_sched", "vai_tro": "admin"},
            expires_delta=timedelta(seconds=-5),
        )

        # 1. RBAC: chưa đăng nhập / token sai -> 401; sinh viên -> 403
        for bad_tok in (None, "invalid.jwt", expired_token):
            code, headers, _ = request_api("GET", "/api/v1/exams/1/schedule", token=bad_tok)
            assert code == 401, f"GET schedule expected 401 for {bad_tok!r}, got {code}"
            assert "bearer" in headers.get("www-authenticate", "").lower()

        code, _, _ = request_api("GET", "/api/v1/exams/1/schedule", token=sv_token)
        assert code == 403, f"GET schedule expected 403 for student, got {code}"

        # 2. Validate path & query biên -> 422 / 404
        for bad_id in (0, -2, MAX_PG_BIGINT + 1):
            code, _, _ = request_api("GET", f"/api/v1/exams/{bad_id}/schedule", token=admin_token)
            assert code == 422, f"Bad exam_id={bad_id} expected 422, got {code}"

        code, _, _ = request_api(
            "GET", "/api/v1/exams/1/schedule", token=admin_token, params={"mon_hoc_id": 0}
        )
        assert code == 422

        code, _, _ = request_api("GET", "/api/v1/exams/99999999/schedule", token=admin_token)
        assert code == 404

        # 3. Kỳ thi tồn tại nhưng chưa xếp lịch -> 200 với items=[]
        code, _, empty_body = request_api("GET", "/api/v1/exams/2/schedule", token=admin_token)
        assert code == 200
        assert empty_body["ky_thi_id"] == 2
        assert empty_body["total_items"] == 0
        assert empty_body["items"] == []

        # 4. Admin lấy toàn bộ lịch thi -> 200, đúng thứ tự & đủ trường chi tiết
        code, _, full_body = request_api("GET", "/api/v1/exams/1/schedule", token=admin_token)
        assert code == 200, f"GET full schedule expected 200, got {code}: {full_body}"
        assert full_body["ky_thi_id"] == 1
        assert full_body["ma_ky_thi"] == "KTHK1_TEST"
        assert full_body["total_items"] == 4
        assert [it["lich_thi_id"] for it in full_body["items"]] == [101, 102, 103, 104]
        first = full_body["items"][0]
        assert first["stt_ca"] == 1
        assert first["ngay_thi"] == "2026-12-15"
        assert first["gio_bat_dau"] == "07:30:00"
        assert first["gio_ket_thuc"] == "09:00:00"
        assert first["ma_mon"] == "COMP1701"
        assert first["ma_phong"] == "A101"
        assert first["toa_nha"] == "Nhà A"
        assert first["suc_chua"] == 60
        assert first["so_luong_sv"] == 55
        assert first["ghi_chu"] == "Phòng chính"

        # 5. Lọc theo môn học (mon_hoc_id & ma_mon không phân biệt hoa thường)
        code, _, by_course_id = request_api(
            "GET", "/api/v1/exams/1/schedule", token=admin_token, params={"mon_hoc_id": 1}
        )
        assert code == 200 and by_course_id["total_items"] == 2
        assert all(it["ma_mon"] == "COMP1701" for it in by_course_id["items"])

        code, _, by_course_code = request_api(
            "GET", "/api/v1/exams/1/schedule", token=admin_token, params={"ma_mon": "comp1016"}
        )
        assert code == 200 and by_course_code["total_items"] == 1
        assert by_course_code["items"][0]["lich_thi_id"] == 103

        # 6. Lọc theo phòng thi (phong_thi_id & ma_phong)
        code, _, by_room_id = request_api(
            "GET", "/api/v1/exams/1/schedule", token=admin_token, params={"phong_thi_id": 3}
        )
        assert code == 200 and by_room_id["total_items"] == 2
        assert all(it["ma_phong"] == "B201" for it in by_room_id["items"])

        code, _, by_room_code = request_api(
            "GET", "/api/v1/exams/1/schedule", token=admin_token, params={"ma_phong": "a101"}
        )
        assert code == 200 and by_room_code["total_items"] == 2
        assert [it["lich_thi_id"] for it in by_room_code["items"]] == [101, 103]

        # 7. Lọc kết hợp môn + phòng, lọc theo ca/ngày & tìm kiếm q (kèm chống wildcard %)
        code, _, combined = request_api(
            "GET",
            "/api/v1/exams/1/schedule",
            token=admin_token,
            params={"ma_mon": "COMP1701", "ma_phong": "B201"},
        )
        assert code == 200 and combined["total_items"] == 1
        assert combined["items"][0]["lich_thi_id"] == 102

        code, _, by_shift = request_api(
            "GET",
            "/api/v1/exams/1/schedule",
            token=admin_token,
            params={"stt_ca": 2, "ngay_thi": "2026-12-16"},
        )
        assert code == 200 and by_shift["total_items"] == 2

        code, _, by_q = request_api(
            "GET", "/api/v1/exams/1/schedule", token=admin_token, params={"q": "Nhà B"}
        )
        assert code == 200 and by_q["total_items"] == 2

        code, _, by_wildcard = request_api(
            "GET", "/api/v1/exams/1/schedule", token=admin_token, params={"q": "%"}
        )
        assert code == 200 and by_wildcard["total_items"] == 0

        # 8. Phân trang skip/limit giữ nguyên total_items tổng số khớp
        code, _, paged = request_api(
            "GET", "/api/v1/exams/1/schedule", token=admin_token, params={"skip": 1, "limit": 2}
        )
        assert code == 200
        assert paged["total_items"] == 4
        assert [it["lich_thi_id"] for it in paged["items"]] == [102, 103]

        print(
            "[PASS] Test 9 (UC10 - TV4 Ngày 9): GET /api/v1/exams/{id}/schedule đạt 100% "
            "(RBAC 401/403, 404/422, rỗng, lọc môn/phòng/ca/ngày/q & phân trang)."
        )
    finally:
        app.dependency_overrides.pop(get_db, None)


if __name__ == "__main__":
    test_schedule_api_auth_validation_and_algorithms()
    test_get_exam_schedule_admin_and_filters()
    test_live_postgres_seed_exam_if_available()
    print("ALL SCHEDULE API TESTS PASSED 100%!")
