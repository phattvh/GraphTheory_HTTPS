"""Integration tests for ACID schedule persistence inside transactional_scope(db) (UC08.4 - Ngày 10).

Chạy trong container:
    docker compose exec -T fastapi python tests/schedule_persistence_test.py
"""

import asyncio
from datetime import date, time as dt_time
import json
from pathlib import Path
import sys
from typing import Any, Dict, Optional, Tuple

from sqlalchemy.exc import IntegrityError

# Thêm thư mục gốc vào PYTHONPATH
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.core.database import SessionLocal
from backend.core.security import create_access_token
from backend.main import app
from backend.models.models import CaThi, DangKyThi, KyThi, LichThi, MonHoc, NguoiDung, PhongThi, SinhVien
from backend.services import persist_exam_schedule, run_exam_schedule
from scripts.seed import SEED_EXAM_CODE, seed_database


async def _asgi_call(
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
    token: Optional[str] = None,
) -> Tuple[int, Any]:
    """Gọi trực tiếp FastAPI ASGI app trong container."""
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    headers = [(b"accept", b"application/json")]
    if body is not None:
        headers.append((b"content-type", b"application/json"))
        headers.append((b"content-length", str(len(raw_body)).encode("ascii")))
    if token is not None:
        headers.append((b"authorization", f"Bearer {token}".encode("ascii")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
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


def test_persist_exam_schedule_inserts_ca_thi_lich_thi_and_updates_status() -> None:
    """Test 1: run_exam_schedule(persist=True) ghi đúng ca_thi, lich_thi và cập nhật da_xep_lich."""
    seed_database()
    db = SessionLocal()
    try:
        exam = db.query(KyThi).filter(KyThi.ma_ky_thi == SEED_EXAM_CODE).first()
        assert exam is not None

        result = run_exam_schedule(db, exam.id, algorithm="DSATUR", persist=True)
        assert result["persisted"] is True
        assert result["trang_thai"] == "da_xep_lich"
        assert result["ca_thi_inserted"] == result["total_shifts"]
        assert result["lich_thi_inserted"] >= 9

        # Kiểm chứng trực tiếp trong PostgreSQL
        db.expire_all()
        exam_reloaded = db.query(KyThi).filter(KyThi.id == exam.id).first()
        assert exam_reloaded is not None and exam_reloaded.trang_thai == "da_xep_lich"

        ca_rows = db.query(CaThi).filter(CaThi.ky_thi_id == exam.id).all()
        assert len(ca_rows) == result["total_shifts"]
        assert all(c.thuat_toan == "DSATUR" for c in ca_rows)
        assert all(c.gio_ket_thuc > c.gio_bat_dau for c in ca_rows)

        ca_ids = [c.id for c in ca_rows]
        lich_rows = db.query(LichThi).filter(LichThi.ca_thi_id.in_(ca_ids)).all()
        assert len(lich_rows) == result["lich_thi_inserted"]
        assert sum(lt.so_luong_sv for lt in lich_rows) == 84
        assert len({lt.mon_hoc_id for lt in lich_rows}) == 9
        # Không trùng (ca_thi_id, phong_thi_id)
        room_slots = [(lt.ca_thi_id, lt.phong_thi_id) for lt in lich_rows]
        assert len(room_slots) == len(set(room_slots))

        # Kiểm tra ca_thi_id & lich_thi_id đã gắn vào output
        for s in result["shifts"]:
            assert isinstance(s.get("ca_thi_id"), int) and s["ca_thi_id"] > 0
            for a in s["allocations"]:
                assert isinstance(a.get("lich_thi_id"), int) and a["lich_thi_id"] > 0

        print(
            f"[PASS] Test 1: Lưu DB thành công ({len(ca_rows)} ca_thi, {len(lich_rows)} lich_thi, "
            f"84/84 SV, trang_thai='da_xep_lich', persist={result['stage_timings_ms']['persist_ms']}ms)."
        )
    finally:
        db.close()


def test_rerun_replaces_old_schedule_atomically() -> None:
    """Test 2: Chạy lại xếp lịch (WELSH_POWELL) xóa sạch ca_thi/lich_thi cũ (CASCADE) và ghi mới không rác."""
    db = SessionLocal()
    try:
        exam = db.query(KyThi).filter(KyThi.ma_ky_thi == SEED_EXAM_CODE).first()
        assert exam is not None

        old_ca_ids = {c.id for c in db.query(CaThi).filter(CaThi.ky_thi_id == exam.id).all()}
        assert len(old_ca_ids) > 0

        res2 = run_exam_schedule(db, exam.id, algorithm="WELSH_POWELL", persist=True)
        assert res2["persisted"] is True
        assert res2["algorithm"] == "WELSH_POWELL"

        db.expire_all()
        new_ca_rows = db.query(CaThi).filter(CaThi.ky_thi_id == exam.id).all()
        new_ca_ids = {c.id for c in new_ca_rows}

        # Toàn bộ ca_thi cũ phải bị xóa sạch (không giao nhau với bộ ID mới)
        assert old_ca_ids.isdisjoint(new_ca_ids), "Vẫn còn ca_thi cũ chưa được xóa!"
        assert all(c.thuat_toan == "WELSH_POWELL" for c in new_ca_rows)

        # Không còn lich_thi mồ côi thuộc ca_thi cũ
        orphan_count = db.query(LichThi).filter(LichThi.ca_thi_id.in_(old_ca_ids)).count()
        assert orphan_count == 0, f"Phát hiện {orphan_count} bản ghi lich_thi mồ côi!"

        new_lich_rows = db.query(LichThi).filter(LichThi.ca_thi_id.in_(new_ca_ids)).all()
        assert sum(lt.so_luong_sv for lt in new_lich_rows) == 84

        print(
            f"[PASS] Test 2: Ghi đè lịch mới (WELSH_POWELL) xóa sạch {len(old_ca_ids)} ca cũ, "
            f"ghi {len(new_ca_rows)} ca mới, 0 bản ghi mồ côi."
        )
    finally:
        db.close()


def test_acid_rollback_preserves_old_schedule_on_db_error() -> None:
    """Test 3: Giao dịch ACID tự động ROLLBACK khi INSERT lỗi -> bảo toàn 100% lịch cũ và trạng thái cũ."""
    db = SessionLocal()
    temp_code = "KT_TEMP_ACID_ROLLBACK_D10"
    try:
        db.query(KyThi).filter(KyThi.ma_ky_thi == temp_code).delete()
        temp_exam = KyThi(
            ma_ky_thi=temp_code,
            ten_ky_thi="Kỳ thi kiểm thử ACID Rollback Ngày 10",
            ngay_bat_dau=date(2026, 12, 1),
            ngay_ket_thuc=date(2026, 12, 10),
            so_ca_moi_ngay=4,
            trang_thai="khoi_tao",
        )
        db.add(temp_exam)
        db.commit()
        db.refresh(temp_exam)

        courses = db.query(MonHoc).limit(2).all()
        room = db.query(PhongThi).filter(PhongThi.dang_su_dung.is_(True)).first()
        assert len(courses) == 2 and room is not None

        # 1. Ghi 1 lịch hợp lệ ban đầu
        initial_shifts = [
            {
                "stt_ca": 1,
                "ngay_thi": date(2026, 12, 1),
                "gio_bat_dau": dt_time(7, 30),
                "gio_ket_thuc": dt_time(9, 0),
                "allocations": [
                    {
                        "ma_mon": courses[0].ma_mon,
                        "mon_hoc_id": courses[0].id,
                        "ma_phong": room.ma_phong,
                        "phong_thi_id": room.id,
                        "so_sinh_vien": 20,
                    }
                ],
            }
        ]
        init_res = persist_exam_schedule(db, temp_exam.id, "DSATUR", initial_shifts)
        original_ca_id = init_res["shifts"][0]["ca_thi_id"]
        original_lich_id = init_res["shifts"][0]["allocations"][0]["lich_thi_id"]

        # 2. Cố tình gây lỗi DB UNIQUE(ca_thi_id, phong_thi_id) SAU bước DELETE lịch cũ!
        corrupt_shifts = [
            {
                "stt_ca": 1,
                "ngay_thi": date(2026, 12, 2),
                "gio_bat_dau": dt_time(7, 30),
                "gio_ket_thuc": dt_time(9, 0),
                "allocations": [
                    {
                        "ma_mon": courses[0].ma_mon,
                        "mon_hoc_id": courses[0].id,
                        "ma_phong": room.ma_phong,
                        "phong_thi_id": room.id,
                        "so_sinh_vien": 15,
                    },
                    {
                        "ma_mon": courses[1].ma_mon,
                        "mon_hoc_id": courses[1].id,
                        "ma_phong": room.ma_phong,
                        "phong_thi_id": room.id,  # Cố tình trùng phòng trong cùng ca -> IntegrityError!
                        "so_sinh_vien": 15,
                    },
                ],
            }
        ]

        failed_with_integrity = False
        try:
            persist_exam_schedule(db, temp_exam.id, "WELSH_POWELL", corrupt_shifts)
        except IntegrityError:
            failed_with_integrity = True

        assert failed_with_integrity, "Kỳ vọng IntegrityError khi cố tình vi phạm uq_lich_phong!"

        # 3. Xác nhận ROLLBACK: lịch cũ (original_ca_id & original_lich_id) vẫn nguyên vẹn 100%!
        db.expire_all()
        surviving_ca = db.query(CaThi).filter(CaThi.ky_thi_id == temp_exam.id).all()
        assert len(surviving_ca) == 1
        assert surviving_ca[0].id == original_ca_id
        assert surviving_ca[0].thuat_toan == "DSATUR"

        surviving_lich = db.query(LichThi).filter(LichThi.ca_thi_id == original_ca_id).all()
        assert len(surviving_lich) == 1
        assert surviving_lich[0].id == original_lich_id
        assert surviving_lich[0].so_luong_sv == 20

        print("[PASS] Test 3: ACID ROLLBACK bảo toàn 100% ca_thi & lich_thi cũ khi xảy ra IntegrityError.")
    finally:
        db.rollback()
        db.query(KyThi).filter(KyThi.ma_ky_thi == temp_code).delete()
        db.commit()
        db.close()


def test_dry_run_persist_false_and_split_room_notes() -> None:
    """Test 4 & 5: Chế độ persist=False không ghi DB; môn chia phòng ghi đúng ghi_chu trong lich_thi."""
    db = SessionLocal()
    temp_code = "KT_TEMP_DRYRUN_SPLIT_D10"
    try:
        db.query(KyThi).filter(KyThi.ma_ky_thi == temp_code).delete()
        temp_exam = KyThi(
            ma_ky_thi=temp_code,
            ten_ky_thi="Kỳ thi kiểm thử Dry-Run & Split Note Ngày 10",
            ngay_bat_dau=date(2026, 12, 5),
            ngay_ket_thuc=date(2026, 12, 15),
            so_ca_moi_ngay=4,
            trang_thai="khoi_tao",
        )
        db.add(temp_exam)
        db.flush()

        sv = db.query(SinhVien).first()
        course = db.query(MonHoc).first()
        rooms = db.query(PhongThi).filter(PhongThi.dang_su_dung.is_(True)).limit(2).all()
        assert sv is not None and course is not None and len(rooms) == 2

        db.add(DangKyThi(ky_thi_id=temp_exam.id, sinh_vien_id=sv.id, mon_hoc_id=course.id))
        db.commit()

        # 1. Dry-run persist=False -> không ghi ca_thi/lich_thi và giữ nguyên trang_thai hiện có
        dry_res = run_exam_schedule(db, temp_exam.id, algorithm="DSATUR", persist=False)
        assert dry_res["persisted"] is False
        assert dry_res["trang_thai"] == "khoi_tao"
        assert dry_res["ca_thi_inserted"] == 0
        assert dry_res["lich_thi_inserted"] == 0

        db.expire_all()
        reloaded = db.query(KyThi).filter(KyThi.id == temp_exam.id).first()
        assert reloaded is not None and reloaded.trang_thai == "khoi_tao"
        assert db.query(CaThi).filter(CaThi.ky_thi_id == temp_exam.id).count() == 0

        # 2. Môn chia phòng (is_split=True) -> ghi đúng ghi_chu 'Chia phòng (Phần 1/2)' & 'Chia phòng (Phần 2/2)'
        split_shifts = [
            {
                "stt_ca": 1,
                "ngay_thi": date(2026, 12, 5),
                "gio_bat_dau": dt_time(7, 30),
                "gio_ket_thuc": dt_time(9, 0),
                "allocations": [
                    {
                        "ma_mon": course.ma_mon,
                        "mon_hoc_id": course.id,
                        "ma_phong": rooms[0].ma_phong,
                        "phong_thi_id": rooms[0].id,
                        "so_sinh_vien": 30,
                        "is_split": True,
                        "split_part": 1,
                        "split_total": 2,
                    },
                    {
                        "ma_mon": course.ma_mon,
                        "mon_hoc_id": course.id,
                        "ma_phong": rooms[1].ma_phong,
                        "phong_thi_id": rooms[1].id,
                        "so_sinh_vien": 25,
                        "is_split": True,
                        "split_part": 2,
                        "split_total": 2,
                    },
                ],
            }
        ]
        persist_exam_schedule(db, temp_exam.id, "DSATUR", split_shifts)
        ca = db.query(CaThi).filter(CaThi.ky_thi_id == temp_exam.id).first()
        assert ca is not None
        notes = sorted(lt.ghi_chu for lt in db.query(LichThi).filter(LichThi.ca_thi_id == ca.id).all())
        assert notes == ["Chia phòng (Phần 1/2)", "Chia phòng (Phần 2/2)"]

        print("[PASS] Test 4-5: Dry-run persist=False không ghi DB; Room Splitting ghi đúng ghi_chu.")
    finally:
        db.rollback()
        db.query(KyThi).filter(KyThi.ma_ky_thi == temp_code).delete()
        db.commit()
        db.close()


def test_end_to_end_post_schedule_then_get_schedule_api() -> None:
    """Test 6: POST /api/v1/exams/{id}/schedule lưu DB -> GET /api/v1/exams/{id}/schedule đọc ra ngay."""
    db = SessionLocal()
    try:
        exam = db.query(KyThi).filter(KyThi.ma_ky_thi == SEED_EXAM_CODE).first()
        admin = db.query(NguoiDung).filter(NguoiDung.vai_tro == "admin").first()
        assert exam is not None and admin is not None

        token = create_access_token(
            {"sub": admin.ten_dang_nhap, "vai_tro": admin.vai_tro, "mssv": admin.mssv}
        )

        # 1. Gọi POST xếp lịch (mặc định DSATUR, persist=True)
        post_status, post_body = asyncio.run(
            _asgi_call(
                "POST",
                f"/api/v1/exams/{exam.id}/schedule",
                body={"algorithm": "DSATUR"},
                token=token,
            )
        )
        assert post_status == 200, f"POST schedule lỗi {post_status}: {post_body}"
        assert post_body["is_valid"] is True

        # 2. Gọi ngay GET tra cứu lịch thi (UC10) -> phải đọc ra đúng lịch vừa lưu
        get_status, get_body = asyncio.run(
            _asgi_call("GET", f"/api/v1/exams/{exam.id}/schedule", token=token)
        )
        assert get_status == 200, f"GET schedule lỗi {get_status}: {get_body}"
        assert get_body["trang_thai"] == "da_xep_lich"
        assert get_body["total_items"] == len(get_body["items"])
        assert get_body["total_items"] >= 9
        assert sum(item["so_luong_sv"] for item in get_body["items"]) == 84

        print(
            f"[PASS] Test 6: End-to-End POST -> GET /api/v1/exams/{exam.id}/schedule "
            f"(trang_thai='da_xep_lich', {get_body['total_items']} dòng lich_thi, 84/84 SV)."
        )
    finally:
        db.close()


def test_persist_validation_edge_cases() -> None:
    """Test 7: Chặn trùng stt_ca, ca rỗng allocations=[] và tràn PostgreSQL INT/BIGINT trước khi mở transaction."""
    db = SessionLocal()
    try:
        base_alloc = {"mon_hoc_id": 1, "phong_thi_id": 1, "so_sinh_vien": 20}
        base_shift = {
            "stt_ca": 1,
            "ngay_thi": date(2026, 12, 1),
            "gio_bat_dau": dt_time(7, 30),
            "gio_ket_thuc": dt_time(9, 0),
            "allocations": [base_alloc],
        }

        invalid_payloads = [
            # 1. Trùng stt_ca
            [base_shift, dict(base_shift)],
            # 2. Ca rỗng không có bản ghi phân phòng nào
            [{**base_shift, "allocations": []}],
            # 3. Tràn PostgreSQL INT ở stt_ca
            [{**base_shift, "stt_ca": 3_000_000_000}],
            # 4. Tràn PostgreSQL BIGINT ở mon_hoc_id
            [{**base_shift, "allocations": [{**base_alloc, "mon_hoc_id": 10**25}]}],
            # 5. Tràn PostgreSQL INT ở so_sinh_vien
            [{**base_shift, "allocations": [{**base_alloc, "so_sinh_vien": 3_000_000_000}]}],
        ]
        for idx, shifts_bad in enumerate(invalid_payloads, start=1):
            raised = False
            try:
                persist_exam_schedule(db, 1, "DSATUR", shifts_bad)
            except ValueError:
                raised = True
            assert raised, f"Case #{idx} phải ném ValueError trước khi mở transaction!"

        print("[PASS] Test 7: Pre-validation chặn chuẩn trùng stt_ca, ca rỗng và tràn INT/BIGINT.")
    finally:
        db.close()


def test_reset_exam_status_to_khoi_tao_clears_ca_thi_and_lich_thi() -> None:
    """Test 8: PATCH /api/v1/ky-thi/{id}/trang-thai (da_xep_lich -> khoi_tao) xóa sạch ca_thi & lich_thi."""
    db = SessionLocal()
    temp_code = "KT_TEMP_RESET_INIT_CLEAR"
    try:
        db.query(KyThi).filter(KyThi.ma_ky_thi == temp_code).delete()
        temp_exam = KyThi(
            ma_ky_thi=temp_code,
            ten_ky_thi="Kỳ thi kiểm thử reset về khoi_tao",
            ngay_bat_dau=date(2026, 12, 1),
            ngay_ket_thuc=date(2026, 12, 10),
            so_ca_moi_ngay=4,
            trang_thai="khoi_tao",
        )
        db.add(temp_exam)
        db.flush()

        sv = db.query(SinhVien).first()
        course = db.query(MonHoc).first()
        admin = db.query(NguoiDung).filter(NguoiDung.vai_tro == "admin").first()
        assert sv is not None and course is not None and admin is not None

        db.add(DangKyThi(ky_thi_id=temp_exam.id, sinh_vien_id=sv.id, mon_hoc_id=course.id))
        db.commit()

        # 1. Xếp lịch và lưu DB (trang_thai -> da_xep_lich)
        run_res = run_exam_schedule(db, temp_exam.id, algorithm="DSATUR", persist=True)
        assert run_res["trang_thai"] == "da_xep_lich"
        ca_ids_before = [c.id for c in db.query(CaThi).filter(CaThi.ky_thi_id == temp_exam.id).all()]
        assert len(ca_ids_before) == 1
        assert db.query(LichThi).filter(LichThi.ca_thi_id.in_(ca_ids_before)).count() == 1

        # 2. Gọi PATCH đặt lại trạng thái về khoi_tao
        token = create_access_token(
            {"sub": admin.ten_dang_nhap, "vai_tro": admin.vai_tro, "mssv": admin.mssv}
        )
        patch_status, patch_body = asyncio.run(
            _asgi_call(
                "PATCH",
                f"/api/v1/ky-thi/{temp_exam.id}/trang-thai",
                body={"trang_thai": "khoi_tao"},
                token=token,
            )
        )
        assert patch_status == 200, f"PATCH reset khoi_tao lỗi {patch_status}: {patch_body}"
        assert patch_body["trang_thai"] == "khoi_tao"

        # 3. Xác nhận cả ca_thi và lich_thi đều bị xóa sạch 100%
        db.expire_all()
        assert db.query(CaThi).filter(CaThi.ky_thi_id == temp_exam.id).count() == 0
        assert db.query(LichThi).filter(LichThi.ca_thi_id.in_(ca_ids_before)).count() == 0
        print("[PASS] Test 8: Reset trang_thai da_xep_lich -> khoi_tao xóa sạch 100% ca_thi & lich_thi.")
    finally:
        db.rollback()
        db.query(KyThi).filter(KyThi.ma_ky_thi == temp_code).delete()
        db.commit()
        db.close()


if __name__ == "__main__":
    test_persist_exam_schedule_inserts_ca_thi_lich_thi_and_updates_status()
    test_rerun_replaces_old_schedule_atomically()
    test_acid_rollback_preserves_old_schedule_on_db_error()
    test_dry_run_persist_false_and_split_room_notes()
    test_end_to_end_post_schedule_then_get_schedule_api()
    test_persist_validation_edge_cases()
    test_reset_exam_status_to_khoi_tao_clears_ca_thi_and_lich_thi()
    print("\nALL ACID SCHEDULE PERSISTENCE TESTS PASSED 100%!")
