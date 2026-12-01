"""Integration & unit tests for the full scheduling pipeline in scheduler_service.py (UC08 - Ngày 9).

Chạy trong container:
    docker compose exec fastapi python tests/scheduler_pipeline_test.py
"""

from datetime import date
from pathlib import Path
import sys
import networkx as nx

# Thêm thư mục gốc vào PYTHONPATH
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.core.database import SessionLocal
from backend.models.models import KyThi, MonHoc, PhongThi
from backend.schemas.schedule import ScheduleRunResponse
from backend.services import (
    ExamNotFoundError,
    SchedulingBusinessError,
    execute_scheduling_pipeline,
    fetch_active_rooms,
    run_exam_schedule,
)
from scripts.seed import SEED_EXAM_CODE, seed_database


def test_fetch_active_rooms_filters_inactive_and_sorts() -> None:
    """Test 1: fetch_active_rooms lọc bỏ phòng dang_su_dung=False và sắp xếp suc_chua DESC."""
    seed_database()
    db = SessionLocal()
    temp_room_code = "P_TEMP_INACTIVE_D9"
    try:
        db.query(PhongThi).filter(PhongThi.ma_phong == temp_room_code).delete()
        db.add(
            PhongThi(
                ma_phong=temp_room_code,
                ten_phong="Phòng bảo trì tạm Ngày 9",
                suc_chua=999,
                toa_nha="Khu Test",
                dang_su_dung=False,
            )
        )
        db.commit()

        rooms = fetch_active_rooms(db)
        assert len(rooms) >= 10
        codes = [r["ma_phong"] for r in rooms]
        assert temp_room_code not in codes, "Phòng dang_su_dung=False không được lọt vào danh sách!"
        assert all(r["dang_su_dung"] is True for r in rooms)
        assert all(isinstance(r["id"], int) and r["id"] > 0 for r in rooms)

        # Kiểm tra thứ tự giảm dần theo sức chứa
        caps = [r["suc_chua"] for r in rooms]
        assert caps == sorted(caps, reverse=True), "Danh sách phòng chưa sắp xếp giảm dần theo suc_chua!"

        print(f"[PASS] Test 1: fetch_active_rooms trả {len(rooms)} phòng khả dụng, lọc phòng khóa & sắp xếp chuẩn.")
    finally:
        db.rollback()
        db.query(PhongThi).filter(PhongThi.ma_phong == temp_room_code).delete()
        db.commit()
        db.close()


def test_execute_scheduling_pipeline_dsatur_and_welsh_powell() -> None:
    """Test 2: execute_scheduling_pipeline chạy thuần (DSATUR & WELSH_POWELL), enrich IDs, rooms_used & timings."""
    G = nx.Graph()
    G.add_node("CS101", mon_hoc_id=101, ma_mon="CS101", ten_mon="Lập trình C", size=75)
    G.add_node("MA101", mon_hoc_id=102, ma_mon="MA101", ten_mon="Giải tích 1", size=40)
    G.add_node("PH101", mon_hoc_id=103, ma_mon="PH101", ten_mon="Vật lý", size=35)
    G.add_edge("CS101", "MA101", weight=10)
    G.add_edge("MA101", "PH101", weight=5)

    rooms = [
        {"id": 1, "ma_phong": "P101", "ten_phong": "Phòng 101", "suc_chua": 50, "dang_su_dung": True},
        {"id": 2, "ma_phong": "P102", "ten_phong": "Phòng 102", "suc_chua": 40, "dang_su_dung": True},
    ]

    for algo in ("DSATUR", "WELSH_POWELL"):
        res = execute_scheduling_pipeline(G, rooms, algorithm=algo)
        assert res["is_valid"] is True
        assert res["algorithm"] == algo
        assert res["total_courses"] == 3
        assert res["total_students"] == 150
        assert res["split_courses_count"] >= 1  # CS101 (75 SV) phải chia 2 phòng (50 + 25)
        assert res["graph_metrics"]["total_nodes"] == 3
        assert res["graph_metrics"]["total_edges"] == 2
        assert set(res["stage_timings_ms"].keys()) == {
            "coloring_ms",
            "allocation_ms",
            "verification_ms",
        }

        # Kiểm tra enrich mon_hoc_id & phong_thi_id trên từng bản ghi phân phòng
        for shift in res["shifts"]:
            allocs = shift["allocations"]
            assert shift["rooms_used"] == len({a["ma_phong"] for a in allocs})
            for a in allocs:
                assert a["mon_hoc_id"] == G.nodes[a["ma_mon"]]["mon_hoc_id"]
                assert a["phong_thi_id"] in {1, 2}

    print("[PASS] Test 2: execute_scheduling_pipeline (DSATUR & WELSH_POWELL) enrich IDs, metrics & timings 100%.")


def test_pipeline_quality_gate_blocks_unallocated_when_overflow_disabled() -> None:
    """Test 3: Tắt overflow flags trên tập phòng nhỏ -> Verifier Quality Gate chặn bằng SchedulingBusinessError."""
    G = nx.Graph()
    G.add_node("BIG_100", mon_hoc_id=201, ma_mon="BIG_100", ten_mon="Môn lớn", size=100)
    rooms = [
        {"id": 10, "ma_phong": "P_SMALL_1", "ten_phong": "Nhỏ 1", "suc_chua": 60, "dang_su_dung": True},
        {"id": 11, "ma_phong": "P_SMALL_2", "ten_phong": "Nhỏ 2", "suc_chua": 60, "dang_su_dung": True},
    ]

    # Khi bật allow_room_splitting=True -> thành công (60 + 40)
    ok_res = execute_scheduling_pipeline(G, rooms, allow_room_splitting=True, allow_shift_spilling=True)
    assert ok_res["is_valid"] is True
    assert ok_res["split_courses_count"] == 1

    # Khi tắt allow_room_splitting=False -> 100 SV không vừa 1 phòng 60 -> Verifier chặn lỗi!
    blocked = False
    try:
        execute_scheduling_pipeline(G, rooms, allow_room_splitting=False, allow_shift_spilling=False)
    except SchedulingBusinessError as exc:
        blocked = True
        assert "Xếp lịch không hợp lệ" in str(exc)
    assert blocked, "Kỳ vọng SchedulingBusinessError khi tắt Room Splitting với môn 100 SV / phòng 60!"

    # Khi toàn bộ phòng đều dang_su_dung=False -> báo rõ không có phòng khả dụng ngay đầu pipeline
    inactive_blocked = False
    try:
        execute_scheduling_pipeline(
            G,
            [{"id": 99, "ma_phong": "P_LOCK", "suc_chua": 200, "dang_su_dung": False}],
        )
    except SchedulingBusinessError as exc:
        inactive_blocked = True
        assert "dang_su_dung=True" in str(exc)
    assert inactive_blocked, "Kỳ vọng SchedulingBusinessError ngay đầu pipeline khi không có phòng active!"

    print("[PASS] Test 3: Cổng kiểm duyệt Quality Gate & kiểm tra phòng active chặn lỗi chuẩn xác.")


def test_run_exam_schedule_live_db_enriched_ids() -> None:
    """Test 4 & 6: run_exam_schedule trên PostgreSQL thật (KT_HK2_2026) khớp DB PK và ScheduleRunResponse."""
    seed_database()
    db = SessionLocal()
    try:
        exam = db.query(KyThi).filter(KyThi.ma_ky_thi == SEED_EXAM_CODE).first()
        assert exam is not None

        db_course_ids = {c.ma_mon: c.id for c in db.query(MonHoc).all()}
        db_room_ids = {r.ma_phong: r.id for r in db.query(PhongThi).filter(PhongThi.dang_su_dung.is_(True)).all()}

        for algo in ("DSATUR", "WELSH_POWELL"):
            result = run_exam_schedule(db, exam.id, algorithm=algo)

            # Kiểm tra tương thích 100% với Pydantic ScheduleRunResponse (TV3 API)
            validated = ScheduleRunResponse.model_validate(result)
            assert validated.is_valid is True
            assert validated.total_courses == 15
            assert validated.total_students == 300
            assert validated.verifier["summary"]["total_violations"] == 0

            # Kiểm tra enrich mon_hoc_id & phong_thi_id khớp 100% với khóa chính PostgreSQL
            for shift in result["shifts"]:
                for alloc in shift["allocations"]:
                    assert alloc["mon_hoc_id"] == db_course_ids[alloc["ma_mon"]], (
                        f"mon_hoc_id không khớp DB cho {alloc['ma_mon']}"
                    )
                    assert alloc["phong_thi_id"] == db_room_ids[alloc["ma_phong"]], (
                        f"phong_thi_id không khớp DB cho {alloc['ma_phong']}"
                    )

            timings = result["stage_timings_ms"]
            assert timings["graph_build_ms"] >= 0.0
            assert timings["total_ms"] >= 0.0
            print(
                f"[PASS] Test 4 & 6 [{algo}]: 15/15 môn, 300/300 SV, {result['total_shifts']} ca, "
                f"enrich PK khớp DB 100%, tổng {timings['total_ms']} ms "
                f"(graph={timings['graph_build_ms']}ms, color={timings['coloring_ms']}ms, "
                f"alloc={timings['allocation_ms']}ms, verify={timings['verification_ms']}ms)."
            )
    finally:
        db.close()


def test_run_exam_schedule_error_handling() -> None:
    """Test 5: Kiểm tra đầy đủ nhánh lỗi ExamNotFoundError, SchedulingBusinessError, ValueError."""
    db = SessionLocal()
    empty_exam_code = "KT_TEMP_EMPTY_PIPE_D9"
    try:
        db.query(KyThi).filter(KyThi.ma_ky_thi == empty_exam_code).delete()
        empty_exam = KyThi(
            ma_ky_thi=empty_exam_code,
            ten_ky_thi="Kỳ thi rỗng test Ngày 9",
            ngay_bat_dau=date(2026, 11, 1),
            ngay_ket_thuc=date(2026, 11, 10),
            so_ca_moi_ngay=4,
            trang_thai="khoi_tao",
        )
        db.add(empty_exam)
        db.commit()
        db.refresh(empty_exam)

        # 1. Kỳ thi 0 đăng ký -> SchedulingBusinessError
        raised_empty = False
        try:
            run_exam_schedule(db, empty_exam.id)
        except SchedulingBusinessError:
            raised_empty = True
        assert raised_empty, "Kỳ thi 0 đăng ký phải ném SchedulingBusinessError"

        # 2. Kỳ thi không tồn tại -> ExamNotFoundError
        raised_not_found = False
        try:
            run_exam_schedule(db, 999999999)
        except ExamNotFoundError:
            raised_not_found = True
        assert raised_not_found, "Kỳ thi không tồn tại phải ném ExamNotFoundError"

        # 3. Thuật toán không hỗ trợ -> ValueError
        raised_algo = False
        try:
            run_exam_schedule(db, empty_exam.id, algorithm="RANDOM_ALGO")
        except ValueError:
            raised_algo = True
        assert raised_algo, "Thuật toán lạ phải ném ValueError"

        # 4. ky_thi_id âm -> ValueError
        raised_bad_id = False
        try:
            run_exam_schedule(db, -1)
        except ValueError:
            raised_bad_id = True
        assert raised_bad_id, "ky_thi_id <= 0 phải ném ValueError"

        print("[PASS] Test 5: Các ngoại lệ ExamNotFoundError / SchedulingBusinessError / ValueError chuẩn xác 100%.")
    finally:
        db.rollback()
        db.query(KyThi).filter(KyThi.ma_ky_thi == empty_exam_code).delete()
        db.commit()
        db.close()


if __name__ == "__main__":
    test_fetch_active_rooms_filters_inactive_and_sorts()
    test_execute_scheduling_pipeline_dsatur_and_welsh_powell()
    test_pipeline_quality_gate_blocks_unallocated_when_overflow_disabled()
    test_run_exam_schedule_live_db_enriched_ids()
    test_run_exam_schedule_error_handling()
    print("\nALL SCHEDULER PIPELINE TESTS PASSED 100%!")
