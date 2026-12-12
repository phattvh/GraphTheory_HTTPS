"""Automated tests for algorithm comparison API POST /api/v1/exams/{exam_id}/schedule/compare (UC08, UC14 - Ngày 11).

Chạy trong container fastapi:
    docker compose exec -T fastapi python tests/schedule_compare_api_test.py
"""

import asyncio
from datetime import date
import json
from pathlib import Path
import sys
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import create_engine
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
from scripts.seed import SEED_EXAM_CODE, seed_database


async def _asgi_post(
    path: str,
    token: Optional[str] = None,
) -> Tuple[int, Any]:
    """Gọi trực tiếp FastAPI ASGI app bằng POST."""
    headers = [(b"accept", b"application/json")]
    if token is not None:
        headers.append((b"authorization", f"Bearer {token}".encode("ascii")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 8000),
    }

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    status_code = 500
    chunks: list[bytes] = []

    async def send(message):
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    await app(scope, receive, send)
    raw = b"".join(chunks).decode("utf-8")
    return status_code, json.loads(raw) if raw else None


def _build_sqlite_crown_fixture():
    """Tạo SQLite in-memory có Crown Graph S_4 (8 môn, 2 màu tối ưu) nơi DSatur vượt trội Welsh-Powell."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    admin = NguoiDung(
        id=1,
        ten_dang_nhap="admin_cmp",
        mat_khau_hash=get_password_hash("Admin@123"),
        vai_tro="admin",
        ho_ten="Admin Benchmark",
    )
    sv_user = NguoiDung(
        id=2,
        ten_dang_nhap="sv_cmp",
        mat_khau_hash=get_password_hash("Student@123"),
        vai_tro="sinh_vien",
        mssv="SV0001",
        ho_ten="Sinh viên Benchmark",
    )
    exam_crown = KyThi(
        id=1,
        ma_ky_thi="KT_CROWN_D11",
        ten_ky_thi="Kỳ thi đồ thị vương miện đối chứng",
        ngay_bat_dau=date(2026, 6, 1),
        ngay_ket_thuc=date(2026, 6, 10),
        so_ca_moi_ngay=4,
        trang_thai="khoi_tao",
    )
    exam_empty = KyThi(
        id=2,
        ma_ky_thi="KT_EMPTY_D11",
        ten_ky_thi="Kỳ thi rỗng 0 đăng ký",
        ngay_bat_dau=date(2026, 6, 1),
        ngay_ket_thuc=date(2026, 6, 10),
        so_ca_moi_ngay=4,
        trang_thai="khoi_tao",
    )
    db.add_all([admin, sv_user, exam_crown, exam_empty])

    # 8 môn: M1_A..M4_A và M1_B..M4_B đặt tên xen kẽ theo thứ tự bảng chữ cái
    # (M1_A, M1_B, M2_A, M2_B, ...) tạo Crown Graph S_4 (M{i}_A nối mọi M{j}_B với j != i)
    # -> DSatur đạt đúng sắc số tối ưu 2 màu, còn Welsh-Powell (largest_first) cần 4 màu.
    course_codes = ["M1_A", "M1_B", "M2_A", "M2_B", "M3_A", "M3_B", "M4_A", "M4_B"]
    courses = {}
    for idx, code in enumerate(course_codes, start=1):
        c = MonHoc(id=idx, ma_mon=code, ten_mon=f"Môn {code}", thoi_luong_phut=90, so_tin_chi=3)
        db.add(c)
        courses[code] = c

    # 8 phòng thi khả dụng
    for idx in range(1, 9):
        db.add(
            PhongThi(
                id=idx,
                ma_phong=f"P{idx:02d}",
                ten_phong=f"Phòng {idx:02d}",
                suc_chua=50,
                toa_nha="A",
                dang_su_dung=True,
            )
        )

    # Tạo sinh viên và đăng ký cho từng cạnh của Crown Graph S_4
    sv_id = 1
    dk_id = 1
    for i in range(1, 5):
        for j in range(1, 5):
            if i == j:
                continue
            sv = SinhVien(id=sv_id, mssv=f"SV{sv_id:04d}", ho_ten=f"Sinh viên {sv_id}", lop_sinh_hoat="CNTT")
            db.add(sv)
            db.add(DangKyThi(id=dk_id, ky_thi_id=1, sinh_vien_id=sv_id, mon_hoc_id=courses[f"M{i}_A"].id))
            dk_id += 1
            db.add(DangKyThi(id=dk_id, ky_thi_id=1, sinh_vien_id=sv_id, mon_hoc_id=courses[f"M{j}_B"].id))
            dk_id += 1
            sv_id += 1

    db.commit()
    db.close()

    admin_token = create_access_token({"sub": "admin_cmp", "vai_tro": "admin", "mssv": None})
    sv_token = create_access_token({"sub": "sv_cmp", "vai_tro": "sinh_vien", "mssv": "SV0001"})
    return TestingSession, admin_token, sv_token


def test_rbac_validation_crown_graph_and_dry_run_sqlite() -> None:
    """Test 1-3: RBAC (401/403), Validation (404/422), Crown Graph đối chứng & Dry-Run 100%."""
    TestingSession, admin_token, sv_token = _build_sqlite_crown_fixture()

    def _override_get_db():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        # 1. RBAC: thiếu token -> 401; sinh viên -> 403
        code_no_auth, _ = asyncio.run(_asgi_post("/api/v1/exams/1/schedule/compare"))
        assert code_no_auth == 401, f"Kỳ vọng 401 khi thiếu token, nhận {code_no_auth}"

        code_sv, _ = asyncio.run(_asgi_post("/api/v1/exams/1/schedule/compare", token=sv_token))
        assert code_sv == 403, f"Kỳ vọng 403 với sinh_vien, nhận {code_sv}"

        # 2. Validation & 404/422
        code_404, _ = asyncio.run(_asgi_post("/api/v1/exams/9999/schedule/compare", token=admin_token))
        assert code_404 == 404, f"Kỳ vọng 404 cho kỳ thi không tồn tại, nhận {code_404}"

        code_bad_id, _ = asyncio.run(_asgi_post("/api/v1/exams/0/schedule/compare", token=admin_token))
        assert code_bad_id == 422

        code_bigint, _ = asyncio.run(
            _asgi_post(f"/api/v1/exams/{MAX_PG_BIGINT + 1}/schedule/compare", token=admin_token)
        )
        assert code_bigint == 422

        code_empty, _ = asyncio.run(_asgi_post("/api/v1/exams/2/schedule/compare", token=admin_token))
        assert code_empty == 422, f"Kỳ vọng 422 cho kỳ thi 0 đăng ký, nhận {code_empty}"

        # 3. Đối chứng trên Crown Graph S_4 (2 màu tối ưu)
        code_ok, body = asyncio.run(_asgi_post("/api/v1/exams/1/schedule/compare", token=admin_token))
        assert code_ok == 200, f"Kỳ vọng 200, nhận {code_ok}: {body}"

        assert body["ky_thi_id"] == 1
        assert body["ma_ky_thi"] == "KT_CROWN_D11"
        assert body["total_courses"] == 8
        assert body["total_edges"] == 12
        assert body["dsatur"]["is_valid"] is True
        assert body["welsh_powell"]["is_valid"] is True
        assert body["dsatur"]["conflicts_count"] == 0
        assert body["welsh_powell"]["conflicts_count"] == 0

        cmp_data = body["comparison"]
        assert cmp_data["both_valid"] is True
        assert cmp_data["dsatur_colors"] == 2
        assert cmp_data["welsh_powell_colors"] == 4
        assert cmp_data["color_difference"] == 2
        assert cmp_data["coloring_winner"] == "DSATUR"
        assert cmp_data["schedule_winner"] == "DSATUR"
        assert cmp_data["dsatur_coloring_ms"] >= 0.0
        assert cmp_data["welsh_powell_coloring_ms"] >= 0.0

        # 4. Kiểm chứng 100% Dry-Run: không tạo dòng ca_thi/lich_thi nào và không đổi trang_thai
        verify_db = TestingSession()
        try:
            exam_after = verify_db.query(KyThi).filter(KyThi.id == 1).first()
            assert exam_after is not None and exam_after.trang_thai == "khoi_tao"
            assert verify_db.query(CaThi).filter(CaThi.ky_thi_id == 1).count() == 0
            assert verify_db.query(LichThi).count() == 0
        finally:
            verify_db.close()

        print(
            f"[PASS] Test 1-3 (SQLite): RBAC 401/403, 404/422, Crown Graph "
            f"(DSatur={cmp_data['dsatur_colors']} ca vs WP={cmp_data['welsh_powell_colors']} ca, "
            f"winner={cmp_data['coloring_winner']}) & Dry-Run 100%."
        )
    finally:
        app.dependency_overrides.clear()


def test_live_postgres_schedule_compare() -> None:
    """Test 4: Đối chứng DSatur vs Welsh-Powell trên PostgreSQL thật (KTHK1_2026) và đảm bảo Dry-Run."""
    seed_database()
    db = SessionLocal()
    try:
        exam = db.query(KyThi).filter(KyThi.ma_ky_thi == SEED_EXAM_CODE).first()
        admin = db.query(NguoiDung).filter(NguoiDung.vai_tro == "admin").first()
        assert exam is not None and admin is not None

        # Ghi nhận snapshot DB trước khi chạy đối chứng
        before_status = exam.trang_thai
        before_ca_count = db.query(CaThi).filter(CaThi.ky_thi_id == exam.id).count()
        before_ca_ids = sorted(c.id for c in db.query(CaThi).filter(CaThi.ky_thi_id == exam.id).all())

        token = create_access_token(
            {"sub": admin.ten_dang_nhap, "vai_tro": admin.vai_tro, "mssv": admin.mssv}
        )
        code, body = asyncio.run(
            _asgi_post(f"/api/v1/exams/{exam.id}/schedule/compare", token=token)
        )
        assert code == 200, f"PostgreSQL compare API lỗi {code}: {body}"
        assert body["total_courses"] == 9
        assert body["total_students"] == 84
        assert body["comparison"]["dsatur_colors"] == 3
        assert body["comparison"]["welsh_powell_colors"] == 4
        assert body["comparison"]["coloring_winner"] == "DSATUR"
        assert body["comparison"]["both_valid"] is True
        assert body["dsatur"]["conflicts_count"] == 0
        assert body["welsh_powell"]["conflicts_count"] == 0

        # Xác nhận DB sau khi gọi compare không hề bị sửa đổi
        db.expire_all()
        exam_after = db.query(KyThi).filter(KyThi.id == exam.id).first()
        after_ca_ids = sorted(c.id for c in db.query(CaThi).filter(CaThi.ky_thi_id == exam.id).all())
        assert exam_after is not None and exam_after.trang_thai == before_status
        assert len(after_ca_ids) == before_ca_count
        assert after_ca_ids == before_ca_ids

        cmp_data = body["comparison"]
        print(
            f"[PASS] Test 4 (Live PostgreSQL {SEED_EXAM_CODE}): "
            f"DSatur={cmp_data['dsatur_colors']} màu / {cmp_data['dsatur_shifts']} ca "
            f"({cmp_data['dsatur_coloring_ms']}ms color, {cmp_data['dsatur_pipeline_ms']}ms pipe) | "
            f"Welsh-Powell={cmp_data['welsh_powell_colors']} màu / {cmp_data['welsh_powell_shifts']} ca "
            f"({cmp_data['welsh_powell_coloring_ms']}ms color, {cmp_data['welsh_powell_pipeline_ms']}ms pipe) | "
            f"Winner={cmp_data['schedule_winner']} (Dry-Run 100%)."
        )
    finally:
        db.close()


if __name__ == "__main__":
    test_rbac_validation_crown_graph_and_dry_run_sqlite()
    test_live_postgres_schedule_compare()
    print("\nALL SCHEDULE COMPARE API TESTS PASSED 100%!")
