"""Kiểm thử QA Ngày 13 (TV2 - CSDL QA): Toàn vẹn dữ liệu CASCADE khi xóa Kỳ thi.

Xác nhận cả ở tầng FastAPI (ORM) lẫn tầng DDL PostgreSQL (`ON DELETE CASCADE`):
1. Xóa Kỳ thi qua `DELETE /api/v1/ky-thi/{id}` dọn sạch `dang_ky_thi`, `ca_thi`, `lich_thi`
   và giữ nguyên các bảng danh mục gốc (`mon_hoc`, `sinh_vien`, `phong_thi`).
2. Xóa trực tiếp bằng SQL `DELETE FROM ky_thi WHERE id = :id` kích hoạt PostgreSQL
   `ON DELETE CASCADE` xóa sạch cả 3 bảng phụ thuộc.
3. Bảo vệ `ON DELETE RESTRICT` trên `phong_thi` khi còn `lich_thi` (409), sau đó xóa được
   khi Kỳ thi cha đã bị CASCADE.
4. Cô lập tuyệt đối giữa nhiều kỳ thi: xóa Kỳ A không ảnh hưởng dữ liệu của Kỳ B.

Chạy trong container fastapi:
    docker compose exec -T fastapi python tests/ky_thi_cascade_qa_test.py
"""

from datetime import date, time
import json
import os
from pathlib import Path
import ssl
import sys
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text

from backend.core.database import SessionLocal
from backend.models.models import CaThi, DangKyThi, KyThi, LichThi, MonHoc, PhongThi, SinhVien

SSL_CTX = ssl._create_unverified_context()
BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
ADMIN_USERNAME = os.getenv("TEST_ADMIN_USER", "admin")
ADMIN_PASSWORD = os.getenv("TEST_ADMIN_PASS", "admin123")


def _login_admin() -> str:
    req = urllib.request.Request(
        f"{BASE_URL}/api/v1/auth/login",
        data=json.dumps({"ten_dang_nhap": ADMIN_USERNAME, "mat_khau": ADMIN_PASSWORD}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, context=SSL_CTX, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))["access_token"]


def _request_json(method: str, path: str, token: str, body: dict | None = None) -> tuple[int, object]:
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, context=SSL_CTX, timeout=5) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        return err.code, (json.loads(raw) if raw else None)


def _cleanup(tag: str) -> None:
    db = SessionLocal()
    try:
        db.query(KyThi).filter(KyThi.ma_ky_thi.like(f"{tag}%")).delete(synchronize_session=False)
        db.query(MonHoc).filter(MonHoc.ma_mon.like(f"{tag}%")).delete(synchronize_session=False)
        db.query(SinhVien).filter(SinhVien.mssv.like(f"{tag}%")).delete(synchronize_session=False)
        db.query(PhongThi).filter(PhongThi.ma_phong.like(f"{tag}%")).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def _seed_exam_graph(db, tag: str, suffix: str, course_id: int, student_id: int, room_id: int) -> tuple[int, int]:
    exam = KyThi(
        ma_ky_thi=f"{tag}KT_{suffix}",
        ten_ky_thi=f"Kỳ thi Cascade {suffix}",
        ngay_bat_dau=date(2027, 10, 1),
        ngay_ket_thuc=date(2027, 10, 10),
        trang_thai="da_xep_lich",
    )
    db.add(exam)
    db.flush()

    reg = DangKyThi(ky_thi_id=exam.id, sinh_vien_id=student_id, mon_hoc_id=course_id)
    ca = CaThi(
        ky_thi_id=exam.id,
        stt_ca=1,
        ngay_thi=date(2027, 10, 5),
        gio_bat_dau=time(7, 30),
        gio_ket_thuc=time(9, 0),
        thuat_toan="DSATUR",
    )
    db.add_all([reg, ca])
    db.flush()

    lt = LichThi(
        ca_thi_id=ca.id,
        mon_hoc_id=course_id,
        phong_thi_id=room_id,
        so_luong_sv=1,
    )
    db.add(lt)
    db.commit()
    return exam.id, ca.id


def test_api_delete_cascade_and_restrict_and_isolation(admin_token: str, tag: str) -> None:
    """Test 1-3: API DELETE /ky-thi/{id} CASCADE sạch 3 bảng, giữ danh mục gốc & cô lập đa kỳ thi."""
    db = SessionLocal()
    try:
        course = MonHoc(ma_mon=f"{tag}M1", ten_mon="Môn QA Cascade")
        student = SinhVien(mssv=f"{tag}S1", ho_ten="SV QA Cascade")
        room = PhongThi(ma_phong=f"{tag}P1", ten_phong="Phòng QA Cascade", suc_chua=60)
        db.add_all([course, student, room])
        db.commit()
        course_id, student_id, room_id = course.id, student.id, room.id

        exam_a_id, ca_a_id = _seed_exam_graph(db, tag, "A", course_id, student_id, room_id)
        exam_b_id, ca_b_id = _seed_exam_graph(db, tag, "B", course_id, student_id, room_id)

        # Kiểm tra Date-Shrink Guard (Ngày 12): chặn thu hẹp ngày vượt qua CaThi hiện có -> 409
        code_shrink, _ = _request_json(
            "PUT",
            f"/api/v1/ky-thi/{exam_a_id}",
            admin_token,
            {"ngay_ket_thuc": "2027-10-03"},
        )
        assert code_shrink == 409, f"Expected 409 when shrinking exam dates past CaThi, got {code_shrink}"

        # Kiểm tra ON DELETE RESTRICT trên phong_thi khi đang có lich_thi -> 409
        code_room_busy, _ = _request_json("DELETE", f"/api/v1/phong-thi/{room_id}", admin_token)
        assert code_room_busy == 409, f"Expected 409 on busy room delete, got {code_room_busy}"

        # Xóa Kỳ A qua API DELETE /api/v1/ky-thi/{exam_a_id} -> 204
        code_del_a, _ = _request_json("DELETE", f"/api/v1/ky-thi/{exam_a_id}", admin_token)
        assert code_del_a == 204, f"Expected 204 on DELETE ky-thi A, got {code_del_a}"

        db.expire_all()
        # Toàn bộ dữ liệu phụ thuộc của Kỳ A phải sạch 0 dòng
        assert db.query(KyThi).filter(KyThi.id == exam_a_id).count() == 0
        assert db.query(DangKyThi).filter(DangKyThi.ky_thi_id == exam_a_id).count() == 0
        assert db.query(CaThi).filter(CaThi.ky_thi_id == exam_a_id).count() == 0
        assert db.query(LichThi).filter(LichThi.ca_thi_id == ca_a_id).count() == 0

        # Dữ liệu của Kỳ B & các bảng danh mục gốc vẫn phải còn nguyên 100%
        assert db.query(DangKyThi).filter(DangKyThi.ky_thi_id == exam_b_id).count() == 1
        assert db.query(CaThi).filter(CaThi.ky_thi_id == exam_b_id).count() == 1
        assert db.query(LichThi).filter(LichThi.ca_thi_id == ca_b_id).count() == 1
        assert db.query(MonHoc).filter(MonHoc.id == course_id).first() is not None
        assert db.query(SinhVien).filter(SinhVien.id == student_id).first() is not None
        assert db.query(PhongThi).filter(PhongThi.id == room_id).first() is not None

        # Xóa trực tiếp Kỳ B ở tầng SQL thuần để kiểm chứng PostgreSQL DDL ON DELETE CASCADE
        db.execute(text("DELETE FROM ky_thi WHERE id = :id"), {"id": exam_b_id})
        db.commit()

        assert db.query(DangKyThi).filter(DangKyThi.ky_thi_id == exam_b_id).count() == 0
        assert db.query(CaThi).filter(CaThi.ky_thi_id == exam_b_id).count() == 0
        assert db.query(LichThi).filter(LichThi.ca_thi_id == ca_b_id).count() == 0

        # Sau khi cả Kỳ A và Kỳ B đã CASCADE sạch lich_thi, phòng thi có thể xóa bình thường -> 204
        code_room_free, _ = _request_json("DELETE", f"/api/v1/phong-thi/{room_id}", admin_token)
        assert code_room_free == 204, f"Expected 204 on unreferenced room delete, got {code_room_free}"
    finally:
        db.close()
        _cleanup(tag)


def main() -> None:
    tag = f"D13_{uuid.uuid4().hex[:6].upper()}_"
    admin_token = _login_admin()
    print("=== BẮT ĐẦU KIỂM THỬ NGÀY 13 (TV2 - CSDL QA CASCADE) ===")
    test_api_delete_cascade_and_restrict_and_isolation(admin_token, tag)
    print("✓ PASS: Xóa Kỳ thi (API & SQL thuần) kích hoạt CASCADE xóa sạch dang_ky_thi, ca_thi, lich_thi, bảo vệ RESTRICT & cô lập đa kỳ thi 100%.")


if __name__ == "__main__":
    main()
