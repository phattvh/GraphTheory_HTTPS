"""Unit & integration tests for Graph Analytics module (UC14 - Ngày 12).

Chạy trong container fastapi:
    docker compose exec -T fastapi python tests/graph_analytics_test.py
"""

from datetime import date
from pathlib import Path
import sys
import networkx as nx

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.algorithms import (
    compute_degree_distribution,
    compute_student_daily_exam_distribution,
    get_top_degree_courses,
    summarize_graph_analytics,
)
from backend.core.database import SessionLocal
from backend.models.models import CaThi, DangKyThi, KyThi, LichThi, MonHoc, SinhVien
from backend.services import build_conflict_graph_from_db, get_exam_stats_payload, run_exam_schedule
from scripts.seed import SEED_EXAM_CODE, seed_database


def test_top_degree_courses_sorting_tiebreak_and_weights() -> None:
    """Test 1: Kiểm tra xếp hạng (-degree, -so_sv, ma_mon), total_conflict_weight, top_n & đồ thị rỗng."""
    assert get_top_degree_courses(nx.Graph(), top_n=5) == []
    assert get_top_degree_courses(None, top_n=5) == []

    G = nx.Graph()
    G.add_node("CS101", mon_hoc_id=1, ten_mon="Lập trình C", size=80)
    G.add_node("MA101", mon_hoc_id=2, ten_mon="Giải tích 1", size=60)
    G.add_node("PH101", mon_hoc_id=3, ten_mon="Vật lý 1", size=60)
    G.add_node("EN101", mon_hoc_id=4, ten_mon="Tiếng Anh 1", size=90)
    G.add_node("ISO01", mon_hoc_id=5, ten_mon="Môn cô lập", size=20)

    # CS101 bậc 3 (weight tổng = 10+5+2 = 17)
    # MA101 và PH101 cùng bậc 2, cùng 60 SV -> tie-break theo mã môn ('MA101' < 'PH101')
    # EN101 bậc 1 nhưng 90 SV -> vẫn đứng sau bậc 2
    G.add_edge("CS101", "MA101", weight=10)
    G.add_edge("CS101", "PH101", weight=5)
    G.add_edge("CS101", "EN101", weight=2)
    G.add_edge("MA101", "PH101", weight=8)

    top3 = get_top_degree_courses(G, top_n=3, shift_by_course={"CS101": 1, "MA101": 2})
    assert [c["ma_mon"] for c in top3] == ["CS101", "MA101", "PH101"]
    assert top3[0]["degree"] == 3
    assert top3[0]["total_conflict_weight"] == 17
    assert top3[0]["stt_ca"] == 1
    assert top3[1]["degree"] == 2
    assert top3[1]["total_conflict_weight"] == 18
    assert top3[2]["stt_ca"] is None

    print("[PASS] Test 1: get_top_degree_courses sắp xếp (-degree, -so_sv, ma_mon) & trọng số chuẩn 100%.")


def test_degree_distribution_metrics() -> None:
    """Test 2: Kiểm tra histogram bậc đỉnh, median, isolated_count & hub_courses."""
    empty_dist = compute_degree_distribution(nx.Graph())
    assert empty_dist["histogram"] == {}
    assert empty_dist["max_degree"] == 0
    assert empty_dist["hub_courses"] == []

    # Star graph: tâm 'HUB' bậc 4, 4 lá bậc 1 + 1 đỉnh cô lập bậc 0
    G = nx.Graph()
    G.add_edges_from([("HUB", "L1"), ("HUB", "L2"), ("HUB", "L3"), ("HUB", "L4")])
    G.add_node("ISOLATED")

    dist = compute_degree_distribution(G)
    assert dist["histogram"] == {0: 1, 1: 4, 4: 1}
    assert dist["max_degree"] == 4
    assert dist["min_degree"] == 0
    assert dist["median_degree"] == 1.0
    assert dist["isolated_count"] == 1
    assert dist["hub_courses"] == ["HUB"]

    print("[PASS] Test 2: compute_degree_distribution (histogram, median, hub_courses, isolated) đạt 100%.")


def test_daily_exam_distribution_from_peaks() -> None:
    """Test 3: Mode A - Phân bố từ danh sách student_daily_peaks."""
    # 5 SV: [1, 1, 2, 3, 4] -> 2 SV (1 môn), 1 SV (2 môn), 2 SV (3+ môn)
    res = compute_student_daily_exam_distribution([1, 1, 2, 3, 4, 0, None])  # type: ignore[list-item]
    buckets = {b["label"]: b["students"] for b in res["buckets"]}
    assert buckets == {"1 môn / ngày": 2, "2 môn / ngày": 1, "3+ môn / ngày": 2}
    assert res["summary"]["total_students_scheduled"] == 5
    assert res["summary"]["max_exams_in_single_day"] == 4
    assert res["summary"]["overloaded_students_count"] == 2
    assert res["summary"]["overloaded_rate_percent"] == 40.0

    print("[PASS] Test 3: compute_student_daily_exam_distribution Mode A (từ peaks) chính xác 100%.")


def test_daily_exam_distribution_from_registrations_and_dates() -> None:
    """Test 4: Mode B - Tính trực tiếp trong bộ nhớ từ registrations + course_dates (khử trùng lặp)."""
    d1 = date(2026, 6, 1)
    d2 = date(2026, 6, 2)
    course_dates = {
        "M1": d1,
        "M2": d1,
        "M3": d1,
        "M4": d2,
        "M5": d2,
    }
    registrations = [
        # SV1: thi M1 (d1) và M4 (d2) -> max 1 môn/ngày (có lặp M1 phải tự khử trùng!)
        ("SV1", "M1"), ("SV1", "M1"), ("SV1", "M4"),
        # SV2: thi M1, M2 (d1) và M4 (d2) -> max 2 môn/ngày
        {"mssv": "SV2", "ma_mon": "M1"},
        {"mssv": "SV2", "ma_mon": "M2"},
        {"mssv": "SV2", "ma_mon": "M4"},
        # SV3: thi M1, M2, M3 cùng ngày d1 -> max 3 môn/ngày (3+ môn/ngày)
        ("SV3", "M1"), ("SV3", "M2"), ("SV3", "M3"),
        # SV4: chỉ đăng ký môn chưa xếp ngày -> bỏ qua an toàn
        ("SV4", "UNSCHEDULED"),
    ]

    res = compute_student_daily_exam_distribution(
        registrations=registrations,
        course_dates=course_dates,
    )
    buckets = {b["label"]: b["students"] for b in res["buckets"]}
    assert buckets == {"1 môn / ngày": 1, "2 môn / ngày": 1, "3+ môn / ngày": 1}
    assert res["summary"]["total_students_scheduled"] == 3
    assert res["summary"]["max_exams_in_single_day"] == 3
    assert res["summary"]["overloaded_students_count"] == 1

    print("[PASS] Test 4: compute_student_daily_exam_distribution Mode B (in-memory + dedup) chính xác 100%.")


def test_summarize_graph_analytics_and_edge_cases() -> None:
    """Test 5: Hàm facade summarize_graph_analytics & chặn top_n không hợp lệ."""
    raised = False
    try:
        get_top_degree_courses(nx.Graph(), top_n=0)
    except ValueError:
        raised = True
    assert raised, "top_n <= 0 phải ném ValueError"

    empty_summary = summarize_graph_analytics(None, top_n=5)
    assert empty_summary["top_degree_courses"] == []
    assert empty_summary["degree_distribution"]["max_degree"] == 0
    assert sum(b["students"] for b in empty_summary["daily_exam_distribution"]) == 0

    # DiGraph có cạnh 1 chiều B -> A vẫn phải tính đủ bậc & trọng số cho cả A và B
    di_g = nx.DiGraph()
    di_g.add_node("A", mon_hoc_id=1, ten_mon="Môn A", size=30)
    di_g.add_node("B", mon_hoc_id=2, ten_mon="Môn B", size=20)
    di_g.add_edge("B", "A", weight=7)
    top_di = get_top_degree_courses(di_g, top_n=2)
    assert [c["ma_mon"] for c in top_di] == ["A", "B"]
    assert top_di[0]["degree"] == 1 and top_di[0]["total_conflict_weight"] == 7
    assert compute_degree_distribution(di_g)["max_degree"] == 1

    # summarize_graph_analytics chuẩn hóa DiGraph đồng nhất giữa graph_metrics và degree_distribution
    di_bi = nx.DiGraph()
    di_bi.add_edge("A", "B", weight=3)
    di_bi.add_edge("B", "A", weight=3)
    di_summary = summarize_graph_analytics(di_bi, top_n=2)
    assert di_summary["graph_metrics"]["total_edges"] == 1
    assert di_summary["graph_metrics"]["density"] == 1.0
    assert di_summary["graph_metrics"]["max_degree"] == di_summary["degree_distribution"]["max_degree"] == 1

    # Mode B hỗ trợ alias ma_sinh_vien / ma_mon_hoc, bỏ qua ngày thi rỗng "" và chuẩn hóa strip chuỗi ngày
    alias_res = compute_student_daily_exam_distribution(
        registrations=[
            {"ma_sinh_vien": "SV1", "ma_mon_hoc": "M1"},
            {"ma_sinh_vien": "SV1", "ma_mon_hoc": "M2"},
            {"ma_sinh_vien": "SV1", "ma_mon_hoc": "M_BLANK_DATE"},
        ],
        course_dates={"M1": " 2026-06-01 ", "M2": "2026-06-01", "M_BLANK_DATE": "   "},
    )
    assert alias_res["summary"]["total_students_scheduled"] == 1
    assert alias_res["summary"]["max_exams_in_single_day"] == 2

    print("[PASS] Test 5: summarize_graph_analytics, DiGraph, alias & validation biên đạt 100%.")


def test_live_db_stats_matches_pure_analytics() -> None:
    """Test 6: Đối chiếu 100% giữa API get_exam_stats_payload() trên PostgreSQL và hàm thuần graph_analytics."""
    seed_database()
    db = SessionLocal()
    try:
        exam = db.query(KyThi).filter(KyThi.ma_ky_thi == SEED_EXAM_CODE).first()
        assert exam is not None

        # Đảm bảo kỳ thi mẫu đã có lịch lưu trong DB
        if db.query(CaThi).filter(CaThi.ky_thi_id == exam.id).count() == 0:
            run_exam_schedule(db, exam.id, algorithm="DSATUR", persist=True)

        api_stats = get_exam_stats_payload(db, exam.id, top_n=5)

        # Dựng lại độc lập bằng hàm thuần từ dữ liệu thô
        G = build_conflict_graph_from_db(db, exam.id)
        regs = [
            (r[0], r[1])
            for r in (
                db.query(SinhVien.mssv, MonHoc.ma_mon)
                .join(DangKyThi, DangKyThi.sinh_vien_id == SinhVien.id)
                .join(MonHoc, DangKyThi.mon_hoc_id == MonHoc.id)
                .filter(DangKyThi.ky_thi_id == exam.id)
                .all()
            )
        ]
        course_dates = {}
        shift_by_course = {}
        rows = (
            db.query(MonHoc.ma_mon, CaThi.stt_ca, CaThi.ngay_thi)
            .join(LichThi, LichThi.mon_hoc_id == MonHoc.id)
            .join(CaThi, CaThi.id == LichThi.ca_thi_id)
            .filter(CaThi.ky_thi_id == exam.id)
            .all()
        )
        for ma_mon, stt_ca, ngay_thi in rows:
            course_dates[ma_mon] = ngay_thi
            shift_by_course[ma_mon] = stt_ca

        pure_summary = summarize_graph_analytics(
            G,
            top_n=5,
            shift_by_course=shift_by_course,
            registrations=regs,
            course_dates=course_dates,
        )

        # Đối chiếu 100% top_degree_courses và daily_exam_distribution
        assert api_stats["top_degree_courses"] == pure_summary["top_degree_courses"]
        assert api_stats["daily_exam_distribution"] == pure_summary["daily_exam_distribution"]

        top1 = pure_summary["top_degree_courses"][0]
        print(
            f"[PASS] Test 6 (Live PostgreSQL {SEED_EXAM_CODE}): "
            f"get_exam_stats_payload khớp 100% với graph_analytics "
            f"(Top 1: {top1['ma_mon']} deg={top1['degree']}, "
            f"buckets={[b['students'] for b in pure_summary['daily_exam_distribution']]})."
        )
    finally:
        db.close()


if __name__ == "__main__":
    test_top_degree_courses_sorting_tiebreak_and_weights()
    test_degree_distribution_metrics()
    test_daily_exam_distribution_from_peaks()
    test_daily_exam_distribution_from_registrations_and_dates()
    test_summarize_graph_analytics_and_edge_cases()
    test_live_db_stats_matches_pure_analytics()
    print("\nALL GRAPH ANALYTICS TESTS PASSED 100%!")
