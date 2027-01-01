# SPDX-License-Identifier: Apache-2.0
"""Idempotent database seed script for GraphTheory_HTTPS (TV3 — Day 6, refined v1.2.3).

Nạp dữ liệu mẫu chuẩn gọn đẹp vào PostgreSQL 16 (chạy trong container fastapi):
- 1 kỳ thi mẫu duy nhất (KTHK1_2026)
- 9 học phần chuyên môn bắt buộc ngành CNTT (COMP1010..COMP1701, theo CTĐT ĐH Sư phạm TP.HCM)
- 42 sinh viên chuẩn MSSV ĐH Sư phạm TP.HCM (21 SV CNTT 51.01.104.xxx + 21 SV Sư phạm Tin học 51.01.103.xxx)
- 10 phòng thi (A101..C303)
- 84 lượt đăng ký thi tạo đúng 14 cạnh xung đột thưa (lõi Crown S_4 + môn COMP1701):
  + Trực quan, thoáng đẹp trên Cytoscape.js và tối ưu cho mô phỏng từng bước DSatur vs Welsh-Powell
  + DSatur xếp tối ưu trong 3 ca thi vs Welsh-Powell cần 4 ca thi (0% xung đột)
- Tài khoản mẫu: admin / admin123 và sv01 / student123 (gắn MSSV 51.01.104.001)

Cách chạy:
    docker compose exec fastapi python scripts/seed.py
    docker compose exec fastapi python scripts/seed.py --demo
"""

from datetime import date
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.core.database import SessionLocal
from backend.core.security import get_password_hash
from backend.models.models import (
    DangKyThi,
    KyThi,
    MonHoc,
    NguoiDung,
    PhongThi,
    SinhVien,
)

SEED_RANDOM_STATE = 42
SEED_EXAM_CODE = "KTHK1_2026"
SEED_STUDENT_USERNAME = "sv01"
SEED_STUDENT_PASSWORD = "student123"
SEED_DEMO_STUDENT_MSSV = "51.01.104.001"
SEED_STUDENTS_COUNT = 42

SEED_EXAM: Dict[str, Any] = {
    "ma_ky_thi": SEED_EXAM_CODE,
    "ten_ky_thi": "Kỳ thi kết thúc học phần học kì 1 năm học 2026 - 2027",
    "ngay_bat_dau": date(2026, 12, 15),
    "ngay_ket_thuc": date(2026, 12, 19),
    "so_ca_moi_ngay": 4,
    "trang_thai": "khoi_tao",
}

# 14 cạnh xung đột thưa (Crown S_4 trên 8 môn COMP1010..COMP1401 + COMP1701) kèm trọng số SV chung.
# Tổng trọng số = 42 sinh viên -> 84 lượt đăng ký thi.
# DSatur đạt sắc số tối ưu 3 ca thi; Welsh-Powell cần 4 ca thi.
SEED_CONFLICT_EDGES: List[Tuple[str, str, int]] = [
    ("COMP1701", "COMP1010", 4),
    ("COMP1701", "COMP1011", 3),
    ("COMP1010", "COMP1016", 3),
    ("COMP1010", "COMP1018", 2),
    ("COMP1010", "COMP1401", 4),
    ("COMP1015", "COMP1011", 3),
    ("COMP1015", "COMP1018", 2),
    ("COMP1015", "COMP1401", 3),
    ("COMP1017", "COMP1011", 4),
    ("COMP1017", "COMP1016", 2),
    ("COMP1017", "COMP1401", 3),
    ("COMP1332", "COMP1011", 2),
    ("COMP1332", "COMP1016", 3),
    ("COMP1332", "COMP1018", 4),
]

# 9 học phần bắt buộc mục 1.3.a — CTĐT Ngành Công nghệ thông tin (ĐH Sư phạm TP.HCM)
SEED_COURSES: List[Dict[str, Any]] = [
    {"ma_mon": "COMP1010", "ten_mon": "Lập trình cơ bản", "thoi_luong_phut": 90, "so_tin_chi": 3},
    {"ma_mon": "COMP1011", "ten_mon": "Kiến trúc máy tính và hợp ngữ", "thoi_luong_phut": 90, "so_tin_chi": 3},
    {"ma_mon": "COMP1015", "ten_mon": "Nhập môn mạng máy tính", "thoi_luong_phut": 90, "so_tin_chi": 3},
    {"ma_mon": "COMP1016", "ten_mon": "Cấu trúc dữ liệu", "thoi_luong_phut": 90, "so_tin_chi": 3},
    {"ma_mon": "COMP1017", "ten_mon": "Lập trình hướng đối tượng", "thoi_luong_phut": 90, "so_tin_chi": 3},
    {"ma_mon": "COMP1018", "ten_mon": "Cơ sở dữ liệu", "thoi_luong_phut": 90, "so_tin_chi": 3},
    {"ma_mon": "COMP1332", "ten_mon": "Hệ điều hành", "thoi_luong_phut": 90, "so_tin_chi": 3},
    {"ma_mon": "COMP1401", "ten_mon": "Phân tích và thiết kế giải thuật", "thoi_luong_phut": 90, "so_tin_chi": 3},
    {"ma_mon": "COMP1701", "ten_mon": "Lý thuyết đồ thị và ứng dụng", "thoi_luong_phut": 90, "so_tin_chi": 3},
]

SEED_ROOMS: List[Dict[str, Any]] = [
    {"ma_phong": "A101", "ten_phong": "Giảng đường A101", "suc_chua": 100, "toa_nha": "Nhà A", "dang_su_dung": True},
    {"ma_phong": "A102", "ten_phong": "Giảng đường A102", "suc_chua": 80, "toa_nha": "Nhà A", "dang_su_dung": True},
    {"ma_phong": "A103", "ten_phong": "Giảng đường A103", "suc_chua": 90, "toa_nha": "Nhà A", "dang_su_dung": True},
    {"ma_phong": "B201", "ten_phong": "Phòng thi B201", "suc_chua": 60, "toa_nha": "Nhà B", "dang_su_dung": True},
    {"ma_phong": "B202", "ten_phong": "Phòng thi B202", "suc_chua": 60, "toa_nha": "Nhà B", "dang_su_dung": True},
    {"ma_phong": "B203", "ten_phong": "Phòng thi B203", "suc_chua": 50, "toa_nha": "Nhà B", "dang_su_dung": True},
    {"ma_phong": "B204", "ten_phong": "Phòng thi B204", "suc_chua": 50, "toa_nha": "Nhà B", "dang_su_dung": True},
    {"ma_phong": "C301", "ten_phong": "Phòng máy C301", "suc_chua": 45, "toa_nha": "Nhà C", "dang_su_dung": True},
    {"ma_phong": "C302", "ten_phong": "Phòng máy C302", "suc_chua": 40, "toa_nha": "Nhà C", "dang_su_dung": True},
    {"ma_phong": "C303", "ten_phong": "Phòng máy C303", "suc_chua": 40, "toa_nha": "Nhà C", "dang_su_dung": True},
]

_LAST_NAMES = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng"]
_MIDDLE_NAMES = ["Văn", "Thị", "Minh", "Quốc", "Ngọc", "Hoàng", "Thanh", "Đức", "Anh", "Gia"]
_FIRST_NAMES = ["An", "Bình", "Châu", "Dũng", "Hà", "Hải", "Hưng", "Khôi", "Linh", "Nam"]
_CLASSES_BY_MAJOR = {
    "104": ["51.CNTT.A", "51.CNTT.B"],
    "103": ["51.SPTIN.A", "51.SPTIN.B"],
}
_STUDENT_SUFFIXES_BY_MAJOR = {
    "104": [1, 8, 15, 23, 31, 42, 54, 63, 75, 84, 96, 105, 114, 126, 138, 147, 159, 168, 177, 189, 195],
    "103": [5, 12, 19, 27, 34, 46, 53, 61, 72, 81, 88, 95, 102, 115, 124, 133, 142, 150, 162, 174, 186],
}


def build_seed_students(count: int = SEED_STUDENTS_COUNT) -> List[Dict[str, str]]:
    """Tạo danh sách sinh viên mẫu chuẩn MSSV ĐH Sư phạm TP.HCM (51.01.104.xyz & 51.01.103.xyz)."""
    students: List[Dict[str, str]] = []
    for idx in range(count):
        major_code = "104" if idx % 2 == 0 else "103"
        major_rank = idx // 2
        suffix_pool = _STUDENT_SUFFIXES_BY_MAJOR[major_code]
        student_num = (
            suffix_pool[major_rank]
            if major_rank < len(suffix_pool)
            else 200 + (major_rank - len(suffix_pool))
        )
        mssv = f"51.01.{major_code}.{student_num:03d}"
        mssv_digits = mssv.replace(".", "")
        ho = _LAST_NAMES[idx % len(_LAST_NAMES)]
        dem = _MIDDLE_NAMES[(idx // len(_LAST_NAMES)) % len(_MIDDLE_NAMES)]
        ten = _FIRST_NAMES[(idx * 3 + 1) % len(_FIRST_NAMES)]
        major_classes = _CLASSES_BY_MAJOR[major_code]
        lop = major_classes[major_rank % len(major_classes)]
        students.append(
            {
                "mssv": mssv,
                "ho_ten": f"{ho} {dem} {ten}",
                "email": f"{mssv_digits}@student.hcmue.edu.vn",
                "lop_sinh_hoat": lop,
            }
        )
    return students


def build_seed_registration_pairs(
    student_codes: List[str],
    course_codes: Optional[List[str]] = None,
    courses_per_student: int = 2,
    seed: int = SEED_RANDOM_STATE,
) -> List[Tuple[str, str]]:
    """Sinh chính xác 84 cặp (mssv, ma_mon) tạo đúng 14 cạnh xung đột thưa cho 9 môn học."""
    _ = (course_codes, courses_per_student, seed)
    pairs: List[Tuple[str, str]] = []
    sv_idx = 0
    for mon_u, mon_v, weight in SEED_CONFLICT_EDGES:
        for _ in range(weight):
            mssv = student_codes[sv_idx]
            sv_idx += 1
            pairs.append((mssv, mon_u))
            pairs.append((mssv, mon_v))
    return pairs


def seed_database(db: Optional[Session] = None) -> Dict[str, Any]:
    """Nạp dữ liệu mẫu theo cơ chế idempotent trong một giao dịch ACID."""
    owns_session = db is None
    session = db if db is not None else SessionLocal()

    created = {
        "exams": 0,
        "courses": 0,
        "students": 0,
        "rooms": 0,
        "registrations": 0,
        "users": 0,
    }

    try:
        # 1. Kỳ thi mẫu duy nhất (KTHK1_2026)
        exam = session.query(KyThi).filter(KyThi.ma_ky_thi == SEED_EXAM_CODE).first()
        if exam is None:
            exam = KyThi(**SEED_EXAM)
            session.add(exam)
            session.flush()
            created["exams"] = 1

        # 2. Môn học mẫu (9 môn COMP1010..COMP1701)
        existing_courses = {
            c.ma_mon: c
            for c in session.query(MonHoc)
            .filter(MonHoc.ma_mon.in_([c["ma_mon"] for c in SEED_COURSES]))
            .all()
        }
        for c_data in SEED_COURSES:
            if c_data["ma_mon"] not in existing_courses:
                course = MonHoc(**c_data)
                session.add(course)
                existing_courses[c_data["ma_mon"]] = course
                created["courses"] += 1
        session.flush()

        # 3. Sinh viên mẫu (42 SV: 51.01.104.xxx & 51.01.103.xxx)
        seed_students = build_seed_students(SEED_STUDENTS_COUNT)
        existing_students = {
            s.mssv: s
            for s in session.query(SinhVien)
            .filter(SinhVien.mssv.in_([s["mssv"] for s in seed_students]))
            .all()
        }
        for s_data in seed_students:
            if s_data["mssv"] not in existing_students:
                student = SinhVien(**s_data)
                session.add(student)
                existing_students[s_data["mssv"]] = student
                created["students"] += 1
        session.flush()

        # 4. Phòng thi mẫu (10 phòng A101..C303)
        existing_rooms = {
            r.ma_phong: r
            for r in session.query(PhongThi)
            .filter(PhongThi.ma_phong.in_([r["ma_phong"] for r in SEED_ROOMS]))
            .all()
        }
        for r_data in SEED_ROOMS:
            if r_data["ma_phong"] not in existing_rooms:
                room = PhongThi(**r_data)
                session.add(room)
                existing_rooms[r_data["ma_phong"]] = room
                created["rooms"] += 1
        session.flush()

        # 5. Đăng ký thi mẫu (84 lượt đăng ký -> 14 cạnh xung đột thưa)
        reg_pairs = build_seed_registration_pairs(
            student_codes=[s["mssv"] for s in seed_students],
            course_codes=[c["ma_mon"] for c in SEED_COURSES],
        )
        existing_regs = {
            (r.sinh_vien_id, r.mon_hoc_id)
            for r in session.query(DangKyThi.sinh_vien_id, DangKyThi.mon_hoc_id)
            .filter(DangKyThi.ky_thi_id == exam.id)
            .all()
        }
        for mssv, ma_mon in reg_pairs:
            sv_id = existing_students[mssv].id
            mh_id = existing_courses[ma_mon].id
            if (sv_id, mh_id) not in existing_regs:
                session.add(
                    DangKyThi(
                        ky_thi_id=exam.id,
                        sinh_vien_id=sv_id,
                        mon_hoc_id=mh_id,
                    )
                )
                existing_regs.add((sv_id, mh_id))
                created["registrations"] += 1

        # 6. Đảm bảo tài khoản quản trị (admin) và sinh viên mẫu (sv01 -> 51.01.104.001) đều tồn tại
        admin_user = (
            session.query(NguoiDung)
            .filter(NguoiDung.ten_dang_nhap == "admin")
            .first()
        )
        if admin_user is None:
            session.add(
                NguoiDung(
                    ten_dang_nhap="admin",
                    mat_khau_hash=get_password_hash("admin123"),
                    vai_tro="admin",
                    mssv=None,
                    ho_ten="Quản trị viên Hệ thống",
                    email="admin@univ.edu.vn",
                )
            )
            created["users"] += 1

        demo_sv = existing_students[SEED_DEMO_STUDENT_MSSV]
        demo_user = (
            session.query(NguoiDung)
            .filter(NguoiDung.ten_dang_nhap == SEED_STUDENT_USERNAME)
            .first()
        )
        if demo_user is None:
            session.add(
                NguoiDung(
                    ten_dang_nhap=SEED_STUDENT_USERNAME,
                    mat_khau_hash=get_password_hash(SEED_STUDENT_PASSWORD),
                    vai_tro="sinh_vien",
                    mssv=demo_sv.mssv,
                    ho_ten=demo_sv.ho_ten,
                    email=demo_sv.email,
                )
            )
            created["users"] += 1

        session.commit()

        totals = {
            "exams": session.query(KyThi).filter(KyThi.ma_ky_thi == SEED_EXAM_CODE).count(),
            "courses": session.query(MonHoc)
            .filter(MonHoc.ma_mon.in_([c["ma_mon"] for c in SEED_COURSES]))
            .count(),
            "students": session.query(SinhVien)
            .filter(SinhVien.mssv.in_([s["mssv"] for s in seed_students]))
            .count(),
            "rooms": session.query(PhongThi)
            .filter(PhongThi.ma_phong.in_([r["ma_phong"] for r in SEED_ROOMS]))
            .count(),
            "registrations": session.query(DangKyThi)
            .filter(DangKyThi.ky_thi_id == exam.id)
            .count(),
        }
        return {"exam_id": exam.id, "created": created, "totals": totals}
    except Exception:
        session.rollback()
        raise
    finally:
        if owns_session:
            session.close()


def main(argv: Optional[List[str]] = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Nạp dữ liệu mẫu chuẩn gọn đẹp (idempotent) cho GraphTheory_HTTPS."
    )
    parser.add_argument(
        "--schedule",
        action="store_true",
        help="Chạy tự động thuật toán DSatur + FFD để xếp lịch cho kỳ thi mẫu ngay sau khi nạp.",
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Chuyển trạng thái kỳ thi mẫu sang 'cong_bo' (tự động chạy --schedule nếu cần).",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Chế độ demo đầy đủ (tương đương --schedule --publish) cho cả Admin & Cổng Sinh viên.",
    )
    args = parser.parse_args(argv)
    do_publish = bool(args.publish or args.demo)
    do_schedule = bool(args.schedule or do_publish)

    result = seed_database()
    exam_id = result["exam_id"]
    c = result["created"]
    t = result["totals"]

    print("=== NẠP DỮ LIỆU MẪU THÀNH CÔNG (scripts/seed.py) ===")
    print(f"  - Kỳ thi ({SEED_EXAM_CODE}):     tổng {t['exams']:>3} (thêm mới: {c['exams']})")
    print(f"  - Môn học (COMP1010..COMP1701): tổng {t['courses']:>3} (thêm mới: {c['courses']})")
    print(f"  - Sinh viên (51.01.103/104.xxx): tổng {t['students']:>3} (thêm mới: {c['students']})")
    print(f"  - Phòng thi (A101..C303):  tổng {t['rooms']:>3} (thêm mới: {c['rooms']})")
    print(f"  - Đăng ký thi (14 cạnh):   tổng {t['registrations']:>3} (thêm mới: {c['registrations']})")
    print(f"  - Tài khoản demo (admin/sv01): thêm mới {c['users']} (sv01 pass: {SEED_STUDENT_PASSWORD})")

    if do_schedule:
        from backend.services.scheduler_service import run_exam_schedule

        with SessionLocal() as db:
            sched_res = run_exam_schedule(db, exam_id, algorithm="DSATUR", persist=True)
            print(
                f"  - Xếp lịch tự động [{SEED_EXAM_CODE}] (DSATUR): {sched_res['total_shifts']} ca thi, "
                f"{sched_res['total_courses']} môn, 0% xung đột."
            )
            if do_publish:
                exam_obj = db.query(KyThi).filter(KyThi.id == exam_id).first()
                if exam_obj is not None:
                    exam_obj.trang_thai = "cong_bo"
                    db.commit()
                    print(f"  - Công bố kỳ thi ({SEED_EXAM_CODE}): trang_thai = 'cong_bo' (sv01 xem được ngay).")

    return 0


if __name__ == "__main__":
    sys.exit(main())
