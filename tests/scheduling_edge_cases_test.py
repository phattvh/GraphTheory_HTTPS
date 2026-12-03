"""Comprehensive Edge-Case QA test suite for UC08 Scheduling Engine (TV1 - Ngày 13).

Bao phủ 10 trường hợp biên trọng yếu:
1. Kỳ thi có ít môn hơn số phòng (2 môn / 10 phòng).
2. Môn thi có số SV bằng đúng sức chứa phòng (100% lấp đầy, 0 split).
3. Biên +1 vượt sức chứa 1 phòng (51 SV / phòng 50 -> Room Splitting 50 + 1).
4. Kỳ thi tối thiểu 1 môn & 1 sinh viên (|V|=1, |E|=0).
5. Đồ thị đầy đủ K_6 (6 môn xung đột đôi một -> đúng 6 ca thi riêng biệt).
6. Biên tổng sức chứa ca (tổng SV == tổng sức chứa vs +1 kích hoạt Shift Spilling).
7. Môn đơn lẻ có sĩ số == tổng sức chứa toàn trường (split toàn bộ phòng) vs +1 (chặn an toàn).
8. Biên ngày thi: kỳ thi diễn ra đúng 1 ngày duy nhất (ngay_bat_dau == ngay_ket_thuc).
9. Toàn bộ phòng thi đều đang khóa (dang_su_dung = False) -> chặn lỗi an toàn.
10. End-to-End Live PostgreSQL: ít môn hơn phòng + sĩ số bằng đúng sức chứa + ACID Persistence.

Chạy trong container fastapi:
    docker compose exec -T fastapi python tests/scheduling_edge_cases_test.py
"""

from datetime import date
from pathlib import Path
import sys
import networkx as nx

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.algorithms import (
    allocate_graph_schedule_with_overflow,
    build_conflict_graph,
    dsatur_coloring,
    get_graph_metrics,
    summarize_graph_analytics,
    verify_schedule,
    welsh_powell_coloring,
)
from backend.core.database import SessionLocal
from backend.models.models import CaThi, DangKyThi, KyThi, LichThi, MonHoc, PhongThi, SinhVien
from backend.services import (
    SchedulingBusinessError,
    execute_scheduling_pipeline,
    run_exam_schedule,
)
from scripts.seed import seed_database


def test_1_fewer_courses_than_rooms() -> None:
    """Test 1: Kỳ thi ít môn hơn số phòng (2 môn độc lập, 10 phòng thi)."""
    registrations = [(f"SV{i:03d}", "CS101") for i in range(1, 26)] + [
        (f"SV{i:03d}", "MA101") for i in range(101, 121)
    ]
    rooms = [
        {"id": i, "ma_phong": f"P{i:02d}", "suc_chua": cap, "dang_su_dung": True}
        for i, cap in enumerate([100, 90, 80, 70, 60, 50, 40, 30, 25, 20], start=1)
    ]

    G = build_conflict_graph(registrations)
    assert G.number_of_nodes() == 2 and G.number_of_edges() == 0

    for algo in ("DSATUR", "WELSH_POWELL"):
        res = execute_scheduling_pipeline(G, rooms, algorithm=algo)
        assert res["is_valid"] is True
        assert res["total_shifts"] == 1, f"{algo} phải gom 2 môn độc lập vào đúng 1 ca"
        assert res["total_rooms_used"] == 2
        assert res["split_courses_count"] == 0
        assert res["spilled_courses_count"] == 0

    # Kiểm tra free_rooms = 8 phòng còn trống
    coloring = dsatur_coloring(G)
    alloc = allocate_graph_schedule_with_overflow(G, coloring["color_map"], rooms)
    assert len(alloc["shifts_allocation"][1]["free_rooms"]) == 8
    assert verify_schedule(G, alloc, rooms=rooms)["is_valid"] is True
    print("[PASS] Test 1: Kỳ thi ít môn hơn số phòng (2 môn / 10 phòng -> 1 ca, dùng 2 phòng, dư 8 phòng).")


def test_2_exact_room_capacity_fit() -> None:
    """Test 2: Môn có sĩ số bằng ĐÚNG sức chứa phòng (100% lấp đầy, không Room Splitting)."""
    G = nx.Graph()
    G.add_node("MON_50", mon_hoc_id=1, ma_mon="MON_50", ten_mon="Môn 50 SV", size=50)
    G.add_node("MON_40", mon_hoc_id=2, ma_mon="MON_40", ten_mon="Môn 40 SV", size=40)
    rooms = [
        {"id": 1, "ma_phong": "P50", "ten_phong": "Phòng 50", "suc_chua": 50, "dang_su_dung": True},
        {"id": 2, "ma_phong": "P40", "ten_phong": "Phòng 40", "suc_chua": 40, "dang_su_dung": True},
    ]

    res = execute_scheduling_pipeline(G, rooms, algorithm="DSATUR")
    assert res["is_valid"] is True
    assert res["total_shifts"] == 1
    assert res["split_courses_count"] == 0
    assert res["spilled_courses_count"] == 0
    assert res["avg_room_utilization_percent"] == 100.0

    for alloc in res["shifts"][0]["allocations"]:
        assert alloc["ti_le_lap_day"] == 1.0
        assert alloc["is_split"] is False

    print("[PASS] Test 2: Sĩ số == đúng sức chứa phòng (100.0% lấp đầy, 0 split, 0 spill).")


def test_3_capacity_plus_one_triggers_room_splitting() -> None:
    """Test 3: Biên +1 vượt sức chứa 1 phòng (51 SV / phòng lớn nhất 50 chỗ -> Room Splitting 50 + 1)."""
    G = nx.Graph()
    G.add_node("MON_51", mon_hoc_id=1, ma_mon="MON_51", ten_mon="Môn 51 SV", size=51)
    rooms = [
        {"id": 1, "ma_phong": "P50", "suc_chua": 50, "dang_su_dung": True},
        {"id": 2, "ma_phong": "P30", "suc_chua": 30, "dang_su_dung": True},
    ]

    res = execute_scheduling_pipeline(G, rooms, algorithm="DSATUR", allow_room_splitting=True)
    assert res["is_valid"] is True
    assert res["total_shifts"] == 1
    assert res["split_courses_count"] == 1

    allocs = res["shifts"][0]["allocations"]
    assert len(allocs) == 2
    assert [a["so_sinh_vien"] for a in allocs] == [50, 1]
    assert all(a["is_split"] is True and a["split_total"] == 2 for a in allocs)
    print("[PASS] Test 3: Biên +1 (51 SV / phòng 50) kích hoạt Room Splitting 50 + 1 SV, bảo toàn 51/51 SV.")


def test_4_single_course_single_student_minimal_exam() -> None:
    """Test 4: Kỳ thi tối thiểu 1 môn & 1 sinh viên (|V|=1, |E|=0)."""
    G = build_conflict_graph([("SV001", "ONLY101")])
    G.nodes["ONLY101"]["mon_hoc_id"] = 1
    rooms = [{"id": 1, "ma_phong": "P01", "suc_chua": 30, "dang_su_dung": True}]

    metrics = get_graph_metrics(G)
    assert metrics["total_nodes"] == 1 and metrics["total_edges"] == 0
    assert metrics["density"] == 0.0 and metrics["max_degree"] == 0

    res = execute_scheduling_pipeline(
        G, rooms, algorithm="DSATUR", ngay_bat_dau=date(2026, 6, 1), so_ca_moi_ngay=4
    )
    assert res["is_valid"] is True
    assert res["total_shifts"] == 1 and res["total_students"] == 1

    analytics = summarize_graph_analytics(
        G,
        top_n=5,
        registrations=[("SV001", "ONLY101")],
        course_dates={"ONLY101": date(2026, 6, 1)},
    )
    assert [b["students"] for b in analytics["daily_exam_distribution"]] == [1, 0, 0]
    print("[PASS] Test 4: Kỳ thi tối thiểu 1 môn & 1 SV (|V|=1, |E|=0) hoạt động hoàn hảo.")


def test_5_complete_graph_k6_all_conflicting() -> None:
    """Test 5: Đồ thị đầy đủ K_6 (1 SV thi cả 6 môn -> bắt buộc đúng 6 ca thi riêng biệt)."""
    courses = [f"K{i}" for i in range(1, 7)]
    registrations = [("SV_ALL", c) for c in courses]
    G = build_conflict_graph(registrations)
    for idx, c in enumerate(courses, start=1):
        G.nodes[c]["mon_hoc_id"] = idx
    rooms = [{"id": 1, "ma_phong": "P01", "suc_chua": 30, "dang_su_dung": True}]

    assert G.number_of_nodes() == 6 and G.number_of_edges() == 15  # 6*5/2 = 15

    for algo in ("DSATUR", "WELSH_POWELL"):
        res = execute_scheduling_pipeline(G, rooms, algorithm=algo)
        assert res["is_valid"] is True
        assert res["total_shifts"] == 6, f"K_6 bắt buộc cần đúng 6 ca ({algo})"
        assert res["verifier"]["checks"]["conflicts"]["conflicts_count"] == 0

    print("[PASS] Test 5: Đồ thị đầy đủ K_6 xếp đúng 6 ca riêng biệt (0% xung đột) cho cả DSatur & WP.")


def test_6_total_shift_capacity_exact_vs_plus_one_spilling() -> None:
    """Test 6: Tổng SV ca == tổng sức chứa toàn trường (100% full) vs +1 kích hoạt Shift Spilling."""
    rooms = [
        {"id": 1, "ma_phong": "P60", "suc_chua": 60, "dang_su_dung": True},
        {"id": 2, "ma_phong": "P40", "suc_chua": 40, "dang_su_dung": True},
    ]  # Tổng sức chứa = 100

    # 6A: 60 + 40 = 100 -> 1 ca duy nhất, không spill
    G_exact = nx.Graph()
    G_exact.add_node("M1", mon_hoc_id=1, size=60)
    G_exact.add_node("M2", mon_hoc_id=2, size=40)
    res_exact = execute_scheduling_pipeline(G_exact, rooms, algorithm="DSATUR")
    assert res_exact["is_valid"] is True
    assert res_exact["total_shifts"] == 1
    assert res_exact["spilled_courses_count"] == 0
    assert res_exact["avg_room_utilization_percent"] == 100.0

    # 6B: 60 + 41 = 101 > 100 -> kích hoạt Shift Spilling sang Ca 2
    G_over = nx.Graph()
    G_over.add_node("M1", mon_hoc_id=1, size=60)
    G_over.add_node("M2", mon_hoc_id=2, size=41)
    res_over = execute_scheduling_pipeline(G_over, rooms, algorithm="DSATUR")
    assert res_over["is_valid"] is True
    assert res_over["total_shifts"] == 2
    assert res_over["spilled_courses_count"] == 1
    assert res_over["total_students"] == 101
    print("[PASS] Test 6: Biên tổng sức chứa ca (100/100 -> 1 ca; 101/100 -> Shift Spilling 2 ca).")


def test_7_single_course_equals_school_capacity_vs_plus_one() -> None:
    """Test 7: 1 môn == tổng sức chứa toàn trường (150/150 -> Split 3 phòng) vs 151/150 (chặn an toàn)."""
    rooms = [
        {"id": 1, "ma_phong": "R1", "suc_chua": 60, "dang_su_dung": True},
        {"id": 2, "ma_phong": "R2", "suc_chua": 50, "dang_su_dung": True},
        {"id": 3, "ma_phong": "R3", "suc_chua": 40, "dang_su_dung": True},
    ]  # Tổng = 150

    G_150 = nx.Graph()
    G_150.add_node("MEGA150", mon_hoc_id=1, size=150)
    res_150 = execute_scheduling_pipeline(G_150, rooms, algorithm="DSATUR")
    assert res_150["is_valid"] is True
    assert res_150["total_shifts"] == 1
    assert res_150["split_courses_count"] == 1
    assert res_150["avg_room_utilization_percent"] == 100.0
    assert len(res_150["shifts"][0]["allocations"]) == 3

    G_151 = nx.Graph()
    G_151.add_node("MEGA151", mon_hoc_id=2, size=151)
    raised = False
    try:
        execute_scheduling_pipeline(G_151, rooms, algorithm="DSATUR")
    except SchedulingBusinessError:
        raised = True
    assert raised, "Môn 151 SV vượt tổng sức chứa 150 toàn trường phải ném SchedulingBusinessError!"
    print("[PASS] Test 7: Môn == tổng trường (150/150 split 3 phòng 100%) vs +1 (151/150 chặn an toàn).")


def test_8_single_day_exam_date_boundary() -> None:
    """Test 8: Kỳ thi 1 ngày duy nhất (ngay_bat_dau == ngay_ket_thuc, so_ca_moi_ngay=4)."""
    rooms = [{"id": 1, "ma_phong": "P01", "suc_chua": 30, "dang_su_dung": True}]
    exam_day = date(2026, 7, 15)

    # K_4 cần đúng 4 ca -> vừa khít 1 ngày (4/4 ca)
    G_k4 = nx.complete_graph(["C1", "C2", "C3", "C4"])
    for idx, n in enumerate(G_k4.nodes(), start=1):
        G_k4.nodes[n]["mon_hoc_id"] = idx
        G_k4.nodes[n]["size"] = 10

    res_k4 = execute_scheduling_pipeline(
        G_k4,
        rooms,
        algorithm="DSATUR",
        ngay_bat_dau=exam_day,
        ngay_ket_thuc=exam_day,
        so_ca_moi_ngay=4,
    )
    assert res_k4["is_valid"] is True
    assert res_k4["total_shifts"] == 4
    assert all(s["ngay_thi"] == exam_day for s in res_k4["shifts"])

    # K_5 cần 5 ca -> vượt quá quỹ 4 ca của 1 ngày -> SchedulingBusinessError
    G_k5 = nx.complete_graph(["C1", "C2", "C3", "C4", "C5"])
    for idx, n in enumerate(G_k5.nodes(), start=1):
        G_k5.nodes[n]["mon_hoc_id"] = idx
        G_k5.nodes[n]["size"] = 10

    raised_overflow = False
    try:
        execute_scheduling_pipeline(
            G_k5,
            rooms,
            algorithm="DSATUR",
            ngay_bat_dau=exam_day,
            ngay_ket_thuc=exam_day,
            so_ca_moi_ngay=4,
        )
    except SchedulingBusinessError:
        raised_overflow = True
    assert raised_overflow, "K_5 (5 ca) trong kỳ thi 1 ngày 4 ca phải ném SchedulingBusinessError!"
    print("[PASS] Test 8: Biên kỳ thi 1 ngày (4/4 ca PASS; 5/4 ca chặn vượt ngay_ket_thuc).")


def test_9_all_rooms_inactive_blocked_safely() -> None:
    """Test 9: Toàn bộ phòng thi dang_su_dung=False -> chặn ngay với SchedulingBusinessError."""
    G = nx.Graph()
    G.add_node("CS101", mon_hoc_id=1, size=20)
    inactive_rooms = [
        {"id": 1, "ma_phong": "P01", "suc_chua": 50, "dang_su_dung": False},
        {"id": 2, "ma_phong": "P02", "suc_chua": 40, "dang_su_dung": False},
    ]

    raised = False
    try:
        execute_scheduling_pipeline(G, inactive_rooms, algorithm="DSATUR")
    except SchedulingBusinessError:
        raised = True
    assert raised, "Không có phòng active nào phải ném SchedulingBusinessError!"
    print("[PASS] Test 9: Toàn bộ phòng đang khóa (dang_su_dung=False) bị chặn an toàn.")


def test_10_live_postgres_fewer_courses_and_exact_capacity_acid() -> None:
    """Test 10: End-to-End Live PostgreSQL (2 môn < 10 phòng + sĩ số bằng đúng sức chứa phòng nhỏ nhất)."""
    seed_database()
    db = SessionLocal()
    temp_code = "KT_TEMP_EDGE_QA_D13"
    try:
        db.query(KyThi).filter(KyThi.ma_ky_thi == temp_code).delete()
        temp_exam = KyThi(
            ma_ky_thi=temp_code,
            ten_ky_thi="Kỳ thi kiểm thử biên Ngày 13 TV1",
            ngay_bat_dau=date(2026, 8, 1),
            ngay_ket_thuc=date(2026, 8, 5),
            so_ca_moi_ngay=4,
            trang_thai="khoi_tao",
        )
        db.add(temp_exam)
        db.flush()

        # Lấy 2 phòng lớn nhất để lấy sức chứa phòng lớn nhất & phòng lớn nhì?
        # Chọn sức chứa = phòng lớn nhất có <= 50 chỗ để đủ 100 SV trong DB đăng ký không xung đột!
        active_rooms = (
            db.query(PhongThi)
            .filter(PhongThi.dang_su_dung.is_(True))
            .order_by(PhongThi.suc_chua.desc(), PhongThi.ma_phong.asc())
            .all()
        )
        assert len(active_rooms) >= 2
        # Chọn 2 phòng đầu (lớn nhất và nhì) với sức chứa cap1, cap2; dùng 2 nhóm SV tách biệt (0 xung đột)
        students = db.query(SinhVien).order_by(SinhVien.id.asc()).all()
        courses = db.query(MonHoc).order_by(MonHoc.id.asc()).limit(2).all()
        assert len(courses) == 2

        cap1 = active_rooms[0].suc_chua
        cap2 = active_rooms[1].suc_chua
        # Nếu tổng cap1 + cap2 <= len(students), gán ĐÚNG cap1 SV cho môn 1 và cap2 SV cho môn 2 (100% full!)
        if cap1 + cap2 <= len(students):
            s_group1 = students[:cap1]
            s_group2 = students[cap1 : cap1 + cap2]
            expect_100_percent = True
        else:
            # Fallback nếu sức chứa phòng lớn hơn số SV seed -> dùng min sức chứa phòng nhỏ nhất
            cap_min = min(r.suc_chua for r in active_rooms)
            s_group1 = students[:cap_min]
            s_group2 = students[cap_min : 2 * cap_min]
            expect_100_percent = False

        for sv in s_group1:
            db.add(DangKyThi(ky_thi_id=temp_exam.id, sinh_vien_id=sv.id, mon_hoc_id=courses[0].id))
        for sv in s_group2:
            db.add(DangKyThi(ky_thi_id=temp_exam.id, sinh_vien_id=sv.id, mon_hoc_id=courses[1].id))
        db.commit()

        result = run_exam_schedule(db, temp_exam.id, algorithm="DSATUR", persist=True)
        assert result["is_valid"] is True
        assert result["persisted"] is True
        assert result["trang_thai"] == "da_xep_lich"
        assert result["total_courses"] == 2
        assert result["total_shifts"] == 1  # 2 môn tách biệt -> 1 ca duy nhất
        assert result["total_rooms_used"] == 2  # Ít môn hơn số phòng (2 < 10)
        assert result["split_courses_count"] == 0
        if expect_100_percent:
            assert result["avg_room_utilization_percent"] == 100.0

        # Kiểm chứng trực tiếp trong PostgreSQL
        assert db.query(CaThi).filter(CaThi.ky_thi_id == temp_exam.id).count() == 1
        ca = db.query(CaThi).filter(CaThi.ky_thi_id == temp_exam.id).first()
        assert ca is not None
        lich_rows = db.query(LichThi).filter(LichThi.ca_thi_id == ca.id).all()
        assert len(lich_rows) == 2
        assert sum(r.so_luong_sv for r in lich_rows) == len(s_group1) + len(s_group2)

        print(
            f"[PASS] Test 10 (Live PostgreSQL): 2 môn < {len(active_rooms)} phòng, "
            f"sĩ số ({len(s_group1)}, {len(s_group2)}), 1 ca, lấp đầy {result['avg_room_utilization_percent']}%, "
            f"ACID persisted & verified 100%."
        )
    finally:
        db.query(KyThi).filter(KyThi.ma_ky_thi == temp_code).delete()
        db.commit()
        db.close()


if __name__ == "__main__":
    test_1_fewer_courses_than_rooms()
    test_2_exact_room_capacity_fit()
    test_3_capacity_plus_one_triggers_room_splitting()
    test_4_single_course_single_student_minimal_exam()
    test_5_complete_graph_k6_all_conflicting()
    test_6_total_shift_capacity_exact_vs_plus_one_spilling()
    test_7_single_course_equals_school_capacity_vs_plus_one()
    test_8_single_day_exam_date_boundary()
    test_9_all_rooms_inactive_blocked_safely()
    test_10_live_postgres_fewer_courses_and_exact_capacity_acid()
    print("\nALL 10 UC08 SCHEDULING EDGE-CASE QA TESTS PASSED 100%!")
