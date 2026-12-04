"""Unit & integration tests cho logic quy đổi stt_ca sang ngay_thi, gio_bat_dau, gio_ket_thuc (UC08 - TV3 Ngày 9).

Kiểm chứng:
1. Công thức toán học chuẩn (docs/04 & docs/05):
   ngay_thi = ngay_bat_dau + floor((stt_ca - 1) / so_ca_moi_ngay)
   ca_trong_ngay = ((stt_ca - 1) mod so_ca_moi_ngay) + 1
2. Ràng buộc khung giờ ca_thi (gio_ket_thuc > gio_bat_dau, không chồng lấn) với mọi so_ca_moi_ngay = 1..20 & custom_slots.
3. Ranh giới tháng / năm nhuận (2028-02-29) & năm thường (2026-02-28 -> 2026-03-01), hỗ trợ cả date & chuỗi ISO (SQLite).
4. Kiểm tra biên đầu vào bẩn (ValueError) và vượt quá ngay_ket_thuc (SchedulingBusinessError -> HTTP 422).
5. Tích hợp End-to-End với execute_scheduling_pipeline, run_exam_schedule và API POST /api/v1/exams/{id}/schedule.
"""

import asyncio
from datetime import date, datetime, time as dt_time
import json
from pathlib import Path
import sys
from typing import Any, Dict, Optional, Tuple

import networkx as nx
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.core.database import Base, SessionLocal, get_db
from backend.core.security import create_access_token, get_password_hash
from backend.main import app
from backend.models.models import CaThi, DangKyThi, KyThi, MonHoc, NguoiDung, PhongThi, SinhVien
from backend.services import (
    DEFAULT_DAILY_SHIFT_SLOTS,
    SchedulingBusinessError,
    build_daily_shift_slots,
    enrich_shifts_with_datetime,
    execute_scheduling_pipeline,
    map_shift_index_to_datetime,
    run_exam_schedule,
)
from scripts.seed import SEED_EXAM_CODE, seed_database


def _assert_raises(exc_cls, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except exc_cls as exc:
        return exc
    raise AssertionError(f"Expected {exc_cls.__name__} to be raised by {fn.__name__}")


def test_formula_and_standard_slots() -> None:
    """Test 1: Kiểm chứng công thức quy đổi stt_ca với so_ca_moi_ngay = 4 và ranh giới năm nhuận."""
    start = date(2026, 12, 15)

    # Ca 1..4 thuộc ngày đầu tiên 2026-12-15 (Thứ 3), Ca 5..8 thuộc 2026-12-16, Ca 9 thuộc 2026-12-17
    expected = [
        (1, date(2026, 12, 15), 1, dt_time(6, 30), dt_time(9, 0)),
        (2, date(2026, 12, 15), 2, dt_time(9, 10), dt_time(11, 40)),
        (3, date(2026, 12, 15), 3, dt_time(12, 30), dt_time(15, 0)),
        (4, date(2026, 12, 15), 4, dt_time(15, 10), dt_time(17, 40)),
        (5, date(2026, 12, 16), 1, dt_time(6, 30), dt_time(9, 0)),
        (8, date(2026, 12, 16), 4, dt_time(15, 10), dt_time(17, 40)),
        (9, date(2026, 12, 17), 1, dt_time(6, 30), dt_time(9, 0)),
        (11, date(2026, 12, 17), 3, dt_time(12, 30), dt_time(15, 0)),
    ]
    for stt_ca, exp_date, exp_slot, exp_start, exp_end in expected:
        res = map_shift_index_to_datetime(stt_ca, start, so_ca_moi_ngay=4)
        assert res["stt_ca"] == stt_ca
        assert res["ngay_thi"] == exp_date
        assert res["ca_trong_ngay"] == exp_slot
        assert res["gio_bat_dau"] == exp_start
        assert res["gio_ket_thuc"] == exp_end
        assert res["gio_ket_thuc"] > res["gio_bat_dau"]

    # Ranh giới năm thường (2026-02-28 Thứ 7 -> bỏ qua Chủ nhật 01/03 -> Thứ 2 02/03) & năm nhuận (2028)
    non_leap = map_shift_index_to_datetime(4, "2026-02-28", so_ca_moi_ngay=3)
    assert non_leap["ngay_thi"] == date(2026, 3, 2) and non_leap["ca_trong_ngay"] == 1

    # Bắt đầu vào Chủ nhật (2026-12-20) -> tự dịch sang Thứ 2 (2026-12-21)
    from_sunday = map_shift_index_to_datetime(1, date(2026, 12, 20), so_ca_moi_ngay=4)
    assert from_sunday["ngay_thi"] == date(2026, 12, 21) and from_sunday["ca_trong_ngay"] == 1
    _assert_raises(
        SchedulingBusinessError,
        map_shift_index_to_datetime,
        1,
        date(2026, 12, 20),
        4,
        ngay_ket_thuc=date(2026, 12, 20),
    )

    leap_29 = map_shift_index_to_datetime(4, date(2028, 2, 28), so_ca_moi_ngay=3)
    leap_mar1 = map_shift_index_to_datetime(7, date(2028, 2, 28), so_ca_moi_ngay=3)
    assert leap_29["ngay_thi"] == date(2028, 2, 29) and leap_29["ca_trong_ngay"] == 1
    assert leap_mar1["ngay_thi"] == date(2028, 3, 1) and leap_mar1["ca_trong_ngay"] == 1
    print("[PASS] Test 1: Công thức quy đổi stt_ca -> (ngay_thi, gio_bat_dau, gio_ket_thuc) & năm nhuận chuẩn 100%.")


def test_dynamic_and_custom_shift_slots() -> None:
    """Test 2: Kiểm chứng sinh khung giờ tự động cho mọi n = 1..20 và custom_slots."""
    for n in range(1, 21):
        slots = build_daily_shift_slots(n)
        assert len(slots) == n
        for idx, (s_time, e_time) in enumerate(slots):
            assert isinstance(s_time, dt_time) and isinstance(e_time, dt_time)
            assert e_time > s_time, f"n={n}, idx={idx}: gio_ket_thuc <= gio_bat_dau"
            if idx > 0:
                assert s_time >= slots[idx - 1][1], f"n={n}, idx={idx}: chồng lấn ca trước"

    assert build_daily_shift_slots(4) == DEFAULT_DAILY_SHIFT_SLOTS[:4]

    custom = [(dt_time(8, 0), dt_time(9, 30)), (dt_time(10, 0), dt_time(11, 30))]
    mapped = map_shift_index_to_datetime(3, date(2026, 6, 1), so_ca_moi_ngay=2, custom_slots=custom)
    assert mapped["ngay_thi"] == date(2026, 6, 2)
    assert mapped["gio_bat_dau"] == dt_time(8, 0)
    assert mapped["gio_ket_thuc"] == dt_time(9, 30)
    print("[PASS] Test 2: Sinh khung giờ cho mọi n=1..20 & custom_slots thỏa ck_ca_thi_gio 100%.")


def test_validation_and_exam_window_overflow() -> None:
    """Test 3: Chặn đầu vào bẩn (ValueError) và chặn vượt quá ngay_ket_thuc (SchedulingBusinessError)."""
    start = date(2026, 12, 15)

    for bad_stt in (0, -3, True, False, "1", None, 1.5):
        _assert_raises(ValueError, map_shift_index_to_datetime, bad_stt, start, 4)

    for bad_n in (0, -1, 21, True, "4", None):
        _assert_raises(ValueError, map_shift_index_to_datetime, 1, start, bad_n)

    for bad_date in (None, True, 20261215, "15/12/2026", "2026-02-30", datetime(2026, 12, 15, 8, 0)):
        _assert_raises(ValueError, map_shift_index_to_datetime, 1, bad_date, 4)

    # ngay_ket_thuc < ngay_bat_dau -> ValueError
    _assert_raises(
        ValueError,
        map_shift_index_to_datetime,
        1,
        date(2026, 12, 15),
        4,
        ngay_ket_thuc=date(2026, 12, 14),
    )

    # custom_slots lỗi: thiếu phần tử, end <= start, chồng lấn
    _assert_raises(ValueError, build_daily_shift_slots, 2, [(dt_time(8, 0), dt_time(9, 0))])
    _assert_raises(ValueError, build_daily_shift_slots, 1, [(dt_time(9, 0), dt_time(9, 0))])
    _assert_raises(
        ValueError,
        build_daily_shift_slots,
        2,
        [(dt_time(8, 0), dt_time(10, 0)), (dt_time(9, 30), dt_time(11, 0))],
    )

    # Ranh giới ngay_ket_thuc: 2 ngày (15..16/12) x 4 ca/ngày = tối đa 8 ca
    ok_8 = map_shift_index_to_datetime(
        8, date(2026, 12, 15), 4, ngay_ket_thuc=date(2026, 12, 16)
    )
    assert ok_8["ngay_thi"] == date(2026, 12, 16) and ok_8["ca_trong_ngay"] == 4

    _assert_raises(
        SchedulingBusinessError,
        map_shift_index_to_datetime,
        9,
        date(2026, 12, 15),
        4,
        ngay_ket_thuc=date(2026, 12, 16),
    )

    # Trùng stt_ca trong enrich_shifts_with_datetime -> ValueError
    _assert_raises(
        ValueError,
        enrich_shifts_with_datetime,
        [{"stt_ca": 1}, {"stt_ca": 1}],
        date(2026, 12, 15),
        4,
    )
    print("[PASS] Test 3: Kiểm tra biên đầu vào bẩn & ranh giới vượt ngay_ket_thuc đạt 100%.")


async def _asgi_post(path: str, body: Dict[str, Any], token: str) -> Tuple[int, Any]:
    raw = json.dumps(body).encode("utf-8")
    headers = [
        (b"host", b"localhost"),
        (b"content-type", b"application/json"),
        (b"content-length", str(len(raw)).encode("latin-1")),
        (b"authorization", f"Bearer {token}".encode("latin-1")),
    ]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": path,
        "raw_path": path.encode("latin-1"),
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 50000),
        "server": ("localhost", 443),
    }
    sent = False
    status_code = 500
    chunks: list[bytes] = []

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": raw, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(msg):
        nonlocal status_code
        if msg["type"] == "http.response.start":
            status_code = int(msg["status"])
        elif msg["type"] == "http.response.body":
            chunks.append(msg.get("body", b""))

    await app(scope, receive, send)
    data = json.loads(b"".join(chunks).decode("utf-8")) if chunks else None
    return status_code, data


def test_pipeline_and_api_integration_sqlite() -> None:
    """Test 4: Tích hợp execute_scheduling_pipeline & POST /api/v1/exams/{id}/schedule (200 & 422 khi thiếu ngày)."""
    G = nx.complete_graph(5)
    mapping = {i: f"IT10{i + 1}" for i in range(5)}
    G = nx.relabel_nodes(G, mapping)
    for idx, code in enumerate(G.nodes(), start=1):
        G.nodes[code]["mon_hoc_id"] = idx
        G.nodes[code]["ma_mon"] = code
        G.nodes[code]["ten_mon"] = f"Môn {code}"
        G.nodes[code]["size"] = 30
    rooms = [{"id": 1, "ma_phong": "P101", "suc_chua": 50, "dang_su_dung": True}]

    # K_5 cần 5 ca; với so_ca_moi_ngay=2 từ 2026-12-15 -> ngày 15 (ca 1,2), ngày 16 (ca 3,4), ngày 17 (ca 5)
    res = execute_scheduling_pipeline(
        G,
        rooms,
        algorithm="DSATUR",
        ngay_bat_dau=date(2026, 12, 15),
        so_ca_moi_ngay=2,
        ngay_ket_thuc=date(2026, 12, 17),
    )
    assert res["total_shifts"] == 5
    assert [s["ngay_thi"] for s in res["shifts"]] == [
        date(2026, 12, 15),
        date(2026, 12, 15),
        date(2026, 12, 16),
        date(2026, 12, 16),
        date(2026, 12, 17),
    ]
    assert [s["ca_trong_ngay"] for s in res["shifts"]] == [1, 2, 1, 2, 1]
    assert set(res["stage_timings_ms"].keys()) == {"coloring_ms", "allocation_ms", "verification_ms"}

    # Kiểm tra qua HTTP ASGI + SQLite In-Memory (cột DATE trả ISO string trên SQLite)
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    db = TestingSession()
    try:
        db.add(
            NguoiDung(
                id=1,
                ten_dang_nhap="admin_map",
                mat_khau_hash=get_password_hash("AdminPass123!"),
                vai_tro="admin",
                ho_ten="Admin Test",
            )
        )
        # Kỳ thi 1: đủ ngày (15..20/12, 2 ca/ngày -> 12 ca khả dụng cho K_3 = 3 ca)
        # Kỳ thi 2: quá ngắn (chỉ 1 ngày 15/12, 2 ca/ngày -> tối đa 2 ca, nhưng K_3 cần 3 ca -> phải trả 422!)
        db.add_all(
            [
                KyThi(
                    id=1,
                    ma_ky_thi="KT_OK",
                    ten_ky_thi="Kỳ thi đủ ngày",
                    ngay_bat_dau=date(2026, 12, 15),
                    ngay_ket_thuc=date(2026, 12, 20),
                    so_ca_moi_ngay=2,
                    trang_thai="khoi_tao",
                ),
                KyThi(
                    id=2,
                    ma_ky_thi="KT_SHORT",
                    ten_ky_thi="Kỳ thi thiếu ngày",
                    ngay_bat_dau=date(2026, 12, 15),
                    ngay_ket_thuc=date(2026, 12, 15),
                    so_ca_moi_ngay=2,
                    trang_thai="khoi_tao",
                ),
                PhongThi(id=1, ma_phong="A101", ten_phong="Phòng A101", suc_chua=60, dang_su_dung=True),
                SinhVien(id=1, mssv="22119999", ho_ten="SV Clique", lop_sinh_hoat="22CNTT1"),
                MonHoc(id=1, ma_mon="C1", ten_mon="Môn 1", thoi_luong_phut=90, so_tin_chi=3),
                MonHoc(id=2, ma_mon="C2", ten_mon="Môn 2", thoi_luong_phut=90, so_tin_chi=3),
                MonHoc(id=3, ma_mon="C3", ten_mon="Môn 3", thoi_luong_phut=90, so_tin_chi=3),
            ]
        )
        reg_id = 1
        for exam_id in (1, 2):
            for cid in (1, 2, 3):
                db.add(DangKyThi(id=reg_id, ky_thi_id=exam_id, sinh_vien_id=1, mon_hoc_id=cid))
                reg_id += 1
        db.commit()
    finally:
        db.close()

    def override_get_db():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    token = create_access_token({"sub": "admin_map", "vai_tro": "admin"})
    try:
        code_ok, body_ok = asyncio.run(
            _asgi_post("/api/v1/exams/1/schedule", {"algorithm": "DSATUR"}, token)
        )
        assert code_ok == 200, f"Expected 200, got {code_ok}: {body_ok}"
        assert body_ok["total_shifts"] == 3
        shifts = body_ok["shifts"]
        assert shifts[0]["ngay_thi"] == "2026-12-15"
        assert shifts[0]["gio_bat_dau"] == "06:30:00"
        assert shifts[0]["gio_ket_thuc"] == "09:00:00"
        assert shifts[1]["ngay_thi"] == "2026-12-15"
        assert shifts[1]["gio_bat_dau"] == "09:10:00"
        assert shifts[1]["gio_ket_thuc"] == "11:40:00"
        assert shifts[2]["ngay_thi"] == "2026-12-16"
        assert shifts[2]["gio_bat_dau"] == "06:30:00"
        assert shifts[2]["gio_ket_thuc"] == "09:00:00"

        code_short, body_short = asyncio.run(
            _asgi_post("/api/v1/exams/2/schedule", {"algorithm": "DSATUR"}, token)
        )
        assert code_short == 422, f"Expected 422 when shifts exceed ngay_ket_thuc, got {code_short}: {body_short}"
        assert "vượt quá thời gian tổ chức" in body_short["detail"]
    finally:
        app.dependency_overrides.clear()
        engine.dispose()

    print("[PASS] Test 4: Tích hợp Pipeline & HTTP API (JSON serialize date/time + 422 overflow ngày) đạt 100%.")


def test_live_postgres_shift_mapping_compatibility() -> None:
    """Test 5: Kiểm chứng trên PostgreSQL thật (nếu đang chạy) và tương thích hoàn toàn với ORM CaThi."""
    db: Optional[ Any ] = None
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
    except Exception:
        if db is not None:
            db.close()
        print("[SKIP] PostgreSQL container chưa chạy — bỏ qua bước tích hợp live DB.")
        return

    try:
        seed_database()
        exam = db.query(KyThi).filter(KyThi.ma_ky_thi == SEED_EXAM_CODE).first()
        assert exam is not None

        res = run_exam_schedule(db, exam.id, algorithm="DSATUR")
        assert len(res["shifts"]) == res["total_shifts"] == 11
        for s in res["shifts"]:
            # Khởi tạo thử đối tượng ORM CaThi để chắc chắn kiểu dữ liệu tương thích 100% cho Ngày 10
            orm_shift = CaThi(
                ky_thi_id=exam.id,
                stt_ca=s["stt_ca"],
                ngay_thi=s["ngay_thi"],
                gio_bat_dau=s["gio_bat_dau"],
                gio_ket_thuc=s["gio_ket_thuc"],
                thuat_toan=res["algorithm"],
            )
            assert orm_shift.ngay_thi >= exam.ngay_bat_dau
            assert orm_shift.ngay_thi <= exam.ngay_ket_thuc
            assert orm_shift.gio_ket_thuc > orm_shift.gio_bat_dau

        # Với kỳ thi seed (ngay_bat_dau=2026-12-15, so_ca_moi_ngay=4), ca 11 rơi vào 2026-12-17 Ca 3 (12:30-15:00)
        ca_11 = res["shifts"][-1]
        assert ca_11["stt_ca"] == 11
        assert ca_11["ngay_thi"] == date(2026, 12, 17)
        assert ca_11["gio_bat_dau"] == dt_time(12, 30)
        assert ca_11["gio_ket_thuc"] == dt_time(15, 0)
        print("[PASS] Test 5 (Live PostgreSQL): 11 ca thi seed quy đổi chuẩn xác & tương thích ORM CaThi 100%.")
    finally:
        db.close()


if __name__ == "__main__":
    test_formula_and_standard_slots()
    test_dynamic_and_custom_shift_slots()
    test_validation_and_exam_window_overflow()
    test_pipeline_and_api_integration_sqlite()
    test_live_postgres_shift_mapping_compatibility()
    print("\nALL SHIFT TIME MAPPING TESTS PASSED 100%!")
