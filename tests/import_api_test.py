"""Kiểm thử tự động Ngày 9 (TV2): API POST /api/v1/import/{entity} & giao dịch ACID transactional_scope (UC07).

Chạy trong container fastapi:
    docker compose exec -T fastapi python tests/import_api_test.py
"""

from datetime import date
import io
import json
import os
from pathlib import Path
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import openpyxl
from sqlalchemy.exc import IntegrityError

from backend.core.database import SessionLocal
from backend.core.security import create_access_token, get_password_hash
from backend.models.models import DangKyThi, KyThi, MonHoc, NguoiDung, PhongThi, SinhVien
from backend.services import parse_import_bytes, persist_import_result, transactional_scope
from backend.services.import_service import MAX_IMPORT_FILE_BYTES

SSL_CTX = ssl._create_unverified_context()
ADMIN_USERNAME = os.getenv("TEST_ADMIN_USER", "admin")
ADMIN_PASSWORD = os.getenv("TEST_ADMIN_PASS", "admin123")


def _detect_base_url() -> str:
    env_url = os.getenv("API_BASE_URL")
    if env_url:
        return env_url.rstrip("/")
    for candidate in ("http://127.0.0.1:8000", "https://localhost"):
        req = urllib.request.Request(f"{candidate}/api/v1/health", method="GET")
        try:
            with urllib.request.urlopen(req, context=SSL_CTX, timeout=3) as resp:
                if resp.status == 200:
                    return candidate
        except (urllib.error.URLError, OSError):
            continue
    return "http://127.0.0.1:8000"


BASE_URL = _detect_base_url()


def _request_json(
    method: str,
    path: str,
    body: Optional[dict[str, Any]] = None,
    token: Optional[str] = None,
) -> Tuple[int, Any]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, context=SSL_CTX, timeout=10) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        return err.code, (json.loads(raw) if raw else None)


def _request_bytes(
    path: str,
    token: Optional[str] = None,
) -> Tuple[int, dict[str, str], bytes]:
    headers: dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{BASE_URL}{path}", headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, context=SSL_CTX, timeout=15) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, {k.lower(): v for k, v in err.headers.items()}, err.read()


def _request_multipart(
    path: str,
    filename: str,
    file_bytes: bytes,
    content_type: str,
    token: Optional[str] = None,
) -> Tuple[int, Any]:
    boundary = f"----ImportApiBoundary{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    headers = {
        "Accept": "application/json",
        "Content-Type": f"multipart/form-data; boundary={boundary}",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(f"{BASE_URL}{path}", data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, context=SSL_CTX, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        return err.code, (json.loads(raw) if raw else None)


def _make_xlsx_bytes(rows: list[list[object]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def _login_admin() -> str:
    code, body = _request_json(
        "POST",
        "/api/v1/auth/login",
        {"ten_dang_nhap": ADMIN_USERNAME, "mat_khau": ADMIN_PASSWORD},
    )
    assert code == 200 and body and body.get("access_token"), f"Admin login failed: {code} {body}"
    return body["access_token"]


def _cleanup_test_rows(tag: str, student_user_id: Optional[int] = None) -> None:
    """Dọn sạch toàn bộ bản ghi test khỏi PostgreSQL sau mỗi lượt kiểm thử."""
    db = SessionLocal()
    try:
        if student_user_id is not None:
            db.query(NguoiDung).filter(NguoiDung.id == student_user_id).delete(synchronize_session=False)
        db.query(KyThi).filter(KyThi.ma_ky_thi.like(f"{tag}%")).delete(synchronize_session=False)
        db.query(MonHoc).filter(MonHoc.ma_mon.like(f"{tag}%")).delete(synchronize_session=False)
        db.query(SinhVien).filter(SinhVien.mssv.like(f"{tag}%")).delete(synchronize_session=False)
        db.query(PhongThi).filter(PhongThi.ma_phong.like(f"{tag}%")).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def test_openapi_and_rbac_guards(admin_token: str, tag: str) -> None:
    """Test 1: OpenAPI có POST /import/{entity} & GET /export/{entity}; chặn 401/403."""
    code, spec = _request_json("GET", "/openapi.json")
    paths = spec.get("paths", {})
    assert code == 200 and "/api/v1/import/{entity}" in paths and "post" in paths["/api/v1/import/{entity}"]
    assert "/api/v1/export/{entity}" in paths and "get" in paths["/api/v1/export/{entity}"]

    sample_csv = f"mssv,ho_ten\n{tag}01,Test User\n".encode("utf-8")

    # Không có token -> 401 trên cả Import & Export
    c_noauth, _ = _request_multipart("/api/v1/import/sinh_vien", "sv.csv", sample_csv, "text/csv")
    assert c_noauth == 401, f"Expected 401 without token, got {c_noauth}"
    assert _request_bytes("/api/v1/export/sinh_vien?format=csv")[0] == 401

    # Token sinh viên -> 403 Forbidden trên cả Import & Export
    db = SessionLocal()
    stu_user_id: Optional[int] = None
    try:
        sv = SinhVien(mssv=f"{tag}RBAC", ho_ten="RBAC Student")
        db.add(sv)
        db.flush()
        stu_user = NguoiDung(
            ten_dang_nhap=f"stu_{tag.lower()}",
            mat_khau_hash=get_password_hash("Pass@12345"),
            vai_tro="sinh_vien",
            mssv=sv.mssv,
            ho_ten="RBAC Student",
        )
        db.add(stu_user)
        db.commit()
        db.refresh(stu_user)
        stu_user_id = stu_user.id

        stu_token = create_access_token(
            {"sub": stu_user.ten_dang_nhap, "vai_tro": "sinh_vien", "mssv": stu_user.mssv}
        )
        c_stu, body_stu = _request_multipart(
            "/api/v1/import/sinh_vien", "sv.csv", sample_csv, "text/csv", token=stu_token
        )
        assert c_stu == 403, f"Expected 403 for student role, got {c_stu}: {body_stu}"
        assert _request_bytes("/api/v1/export/sinh_vien?format=xlsx", token=stu_token)[0] == 403
    finally:
        db.close()
        _cleanup_test_rows(tag, student_user_id=stu_user_id)

    # Định dạng tệp không hợp lệ -> 400/422, >5 MB -> 413
    c_bad_ext, _ = _request_multipart(
        "/api/v1/import/sinh_vien", "sv.txt", sample_csv, "text/plain", token=admin_token
    )
    assert c_bad_ext == 400, f"Expected 400 for .txt file, got {c_bad_ext}"
    assert _request_bytes("/api/v1/export/sinh_vien?format=pdf", token=admin_token)[0] == 422
    assert _request_bytes("/api/v1/export/unknown_entity?format=csv", token=admin_token)[0] == 400

    c_big, _ = _request_multipart(
        "/api/v1/import/sinh_vien",
        "big.csv",
        b"a" * (MAX_IMPORT_FILE_BYTES + 1),
        "text/csv",
        token=admin_token,
    )
    assert c_big == 413, f"Expected 413 for >5MB upload, got {c_big}"


def test_import_all_five_entities_csv_and_xlsx(admin_token: str, tag: str) -> None:
    """Test 2: Import thành công cả 5 thực thể qua .csv và .xlsx và xác minh qua GET API."""
    try:
        # 1. Kỳ thi (.csv UTF-8 BOM)
        kt_csv = (
            "\ufeffma_ky_thi,ten_ky_thi,ngay_bat_dau,ngay_ket_thuc,so_ca_moi_ngay\r\n"
            f"{tag}KT1,Kỳ thi Import {tag},2027-07-01,2027-07-10,4\r\n"
        ).encode("utf-8")
        c_kt, b_kt = _request_multipart(
            "/api/v1/import/ky_thi", "ky_thi.csv", kt_csv, "text/csv", token=admin_token
        )
        assert c_kt == 201 and b_kt["imported_count"] == 1, f"Import ky_thi fail: {c_kt} {b_kt}"

        # 2. Môn học (.xlsx)
        mh_xlsx = _make_xlsx_bytes([
            ["ma_mon", "ten_mon", "thoi_luong_phut", "so_tin_chi"],
            [f"{tag}M1", "Lý thuyết Đồ thị", 90, 3],
            [f"{tag}M2", "Cấu trúc Dữ liệu", None, None],
        ])
        c_mh, b_mh = _request_multipart(
            "/api/v1/import/mon_hoc",
            "mon_hoc.xlsx",
            mh_xlsx,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            token=admin_token,
        )
        assert c_mh == 201 and b_mh["imported_count"] == 2 and b_mh["file_format"] == "xlsx", (
            f"Import mon_hoc fail: {c_mh} {b_mh}"
        )

        # 3. Sinh viên (.xlsx với MSSV dạng text)
        sv_xlsx = _make_xlsx_bytes([
            ["mssv", "ho_ten", "email", "lop_sinh_hoat"],
            [f"{tag}SV1", "Nguyễn Văn An", f"{tag.lower()}1@univ.edu.vn", "22CNTT1"],
            [f"{tag}SV2", "Trần Thị Bình", None, "22CNTT2"],
        ])
        c_sv, b_sv = _request_multipart(
            "/api/v1/import/sinh_vien",
            "sinh_vien.xlsx",
            sv_xlsx,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            token=admin_token,
        )
        assert c_sv == 201 and b_sv["imported_count"] == 2, f"Import sinh_vien fail: {c_sv} {b_sv}"

        # 4. Phòng thi (.csv)
        pt_csv = (
            "ma_phong,ten_phong,suc_chua,toa_nha,dang_su_dung\n"
            f"{tag}P1,Phòng {tag} 1,60,Nhà A,true\n"
            f"{tag}P2,Phòng {tag} 2,40,,false\n"
        ).encode("utf-8")
        c_pt, b_pt = _request_multipart(
            "/api/v1/import/phong_thi", "phong_thi.csv", pt_csv, "text/csv", token=admin_token
        )
        assert c_pt == 201 and b_pt["imported_count"] == 2, f"Import phong_thi fail: {c_pt} {b_pt}"

        # 5. Đăng ký thi (.csv map qua mã nghiệp vụ ma_ky_thi, ma_mon, mssv)
        dk_csv = (
            "ma_ky_thi,ma_mon,mssv\n"
            f"{tag}KT1,{tag}M1,{tag}SV1\n"
            f"{tag}KT1,{tag}M2,{tag}SV1\n"
            f"{tag}KT1,{tag}M1,{tag}SV2\n"
        ).encode("utf-8")
        c_dk, b_dk = _request_multipart(
            "/api/v1/import/dang_ky_thi", "dang_ky.csv", dk_csv, "text/csv", token=admin_token
        )
        assert c_dk == 201 and b_dk["imported_count"] == 3, f"Import dang_ky_thi fail: {c_dk} {b_dk}"

        # Xác minh thực sự đã lưu vào CSDL qua GET API
        _, reg_rows = _request_json(
            "GET",
            f"/api/v1/dang-ky-thi?q={urllib.parse.quote(tag)}",
            token=admin_token,
        )
        assert len(reg_rows) == 3, f"Expected 3 registrations in DB, got {len(reg_rows)}"
    finally:
        _cleanup_test_rows(tag)


def test_acid_rollback_on_validation_conflict_and_fk_errors(admin_token: str, tag: str) -> None:
    """Test 3: Lỗi dòng bất kỳ (422 / 409 / FK thiếu / IntegrityError) đều rollback toàn lô 100%."""
    try:
        # 3A: Hàng 2 hợp lệ nhưng Hàng 3 sai email -> 422 và 0 sinh viên được nạp
        bad_row_csv = (
            "mssv,ho_ten,email,lop_sinh_hoat\n"
            f"{tag}OK1,Hợp Lệ Trước Lỗi,ok1@univ.edu.vn,22CNTT1\n"
            f"{tag}BAD2,Bị Lỗi Email,invalid_email,22CNTT1\n"
        ).encode("utf-8")
        c_422, _ = _request_multipart(
            "/api/v1/import/sinh_vien", "bad_rows.csv", bad_row_csv, "text/csv", token=admin_token
        )
        assert c_422 == 422, f"Expected 422 for invalid batch row, got {c_422}"

        db = SessionLocal()
        try:
            assert db.query(SinhVien).filter(SinhVien.mssv.like(f"{tag}%")).count() == 0, (
                "Row 1 was unexpectedly committed despite Row 2 validation error!"
            )

            # 3B: Tạo sẵn 1 sinh viên, sau đó gửi batch gồm [dòng mới + dòng trùng DB] -> 409 & rollback
            db.add(
                SinhVien(
                    mssv=f"{tag}EXIST",
                    ho_ten="Đã Tồn Tại",
                    email=f"{tag.lower()}exist@univ.edu.vn",
                )
            )
            db.commit()
        finally:
            db.close()

        conflict_csv = (
            "mssv,ho_ten,email,lop_sinh_hoat\n"
            f"{tag}NEW1,Sinh Viên Mới Phải Rollback,{tag.lower()}new1@univ.edu.vn,22CNTT1\n"
            f"{tag}EXIST,Trùng MSSV Đã Có,{tag.lower()}dup@univ.edu.vn,22CNTT1\n"
        ).encode("utf-8")
        c_409, b_409 = _request_multipart(
            "/api/v1/import/sinh_vien", "conflict.csv", conflict_csv, "text/csv", token=admin_token
        )
        assert c_409 == 409, f"Expected 409 on DB key conflict, got {c_409}: {b_409}"

        email_conflict_csv = (
            "mssv,ho_ten,email,lop_sinh_hoat\n"
            f"{tag}NEW2,Sinh Viên Mới Phải Rollback,{tag.lower()}new2@univ.edu.vn,22CNTT1\n"
            f"{tag}NEW3,Trùng Email Khác Hoa Thường,{tag.upper()}EXIST@UNIV.EDU.VN,22CNTT1\n"
        ).encode("utf-8")
        c_em, b_em = _request_multipart(
            "/api/v1/import/sinh_vien",
            "email_conflict.csv",
            email_conflict_csv,
            "text/csv",
            token=admin_token,
        )
        assert c_em == 409, f"Expected 409 on DB email conflict, got {c_em}: {b_em}"
        assert b_em.get("detail", {}).get("errors", [{}])[0].get("row") == 3

        db = SessionLocal()
        try:
            assert db.query(SinhVien).filter(SinhVien.mssv.in_([f"{tag}NEW1", f"{tag}NEW2", f"{tag}NEW3"])).count() == 0, (
                "NEW rows were committed despite MSSV/email conflicting in same transaction!"
            )

            # 3C: Đăng ký thi thiếu mã cha ở dòng 2 -> 422 & dòng 1 cũng phải rollback
            db.add(KyThi(ma_ky_thi=f"{tag}KT", ten_ky_thi="Kỳ Rollback", ngay_bat_dau=date(2027, 8, 1), ngay_ket_thuc=date(2027, 8, 5)))
            db.add(MonHoc(ma_mon=f"{tag}MH", ten_mon="Môn Rollback"))
            db.commit()
        finally:
            db.close()

        bad_fk_csv = (
            "ma_ky_thi,ma_mon,mssv\n"
            f"{tag}KT,{tag}MH,{tag}EXIST\n"
            f"{tag}KT,{tag}MH,{tag}NO_SUCH_SV\n"
        ).encode("utf-8")
        c_fk, _ = _request_multipart(
            "/api/v1/import/dang_ky_thi", "bad_fk.csv", bad_fk_csv, "text/csv", token=admin_token
        )
        assert c_fk == 422, f"Expected 422 on missing FK code, got {c_fk}"

        db = SessionLocal()
        try:
            reg_count = (
                db.query(DangKyThi)
                .join(KyThi, DangKyThi.ky_thi_id == KyThi.id)
                .filter(KyThi.ma_ky_thi == f"{tag}KT")
                .count()
            )
            assert reg_count == 0, f"Expected 0 DangKyThi rows after FK rollback, got {reg_count}"

            # 3D: Kiểm chứng trực tiếp IntegrityError giữa transaction trong transactional_scope -> rollback 100%
            parsed = parse_import_bytes(
                "sinh_vien",
                f"mssv,ho_ten\n{tag}ACID1,Nạp Trước Lỗi DB\n".encode("utf-8"),
                "acid.csv",
            )
            try:
                with transactional_scope(db):
                    persist_import_result(db, parsed)
                    # Cố tình chèn bản ghi vi phạm CheckConstraint suc_chua > 0 sau khi đã flush sinh viên ACID1
                    db.add(PhongThi(ma_phong=f"{tag}BADROOM", ten_phong="Bad", suc_chua=0))
                    db.flush()
                raise AssertionError("Expected IntegrityError from ck_phong_thi_suc_chua")
            except IntegrityError:
                pass

            assert db.query(SinhVien).filter(SinhVien.mssv == f"{tag}ACID1").count() == 0, (
                "transactional_scope did not rollback ACID1 after mid-transaction IntegrityError!"
            )
        finally:
            db.close()
    finally:
        _cleanup_test_rows(tag)


def test_export_backup_csv_xlsx_and_round_trip(admin_token: str, tag: str) -> None:
    """Test 4 (Ngày 11): API GET /api/v1/export/{entity} xuất CSV (UTF-8 BOM) & XLSX chống Formula Injection."""
    try:
        db = SessionLocal()
        try:
            exam = KyThi(
                ma_ky_thi=f"{tag}EKT",
                ten_ky_thi="Kỳ thi Export Backup",
                ngay_bat_dau=date(2027, 9, 1),
                ngay_ket_thuc=date(2027, 9, 10),
            )
            course = MonHoc(
                ma_mon=f"{tag}EM1",
                ten_mon='=HYPERLINK("http://evil")',
                thoi_luong_phut=90,
                so_tin_chi=3,
            )
            student = SinhVien(
                mssv=f"{tag}ESV1",
                ho_ten="Nguyễn Sao Lưu",
                email=f"{tag.lower()}exp@univ.edu.vn",
                lop_sinh_hoat="22CNTT1",
            )
            room = PhongThi(
                ma_phong=f"{tag}EP1",
                ten_phong="Phòng Sao Lưu",
                suc_chua=60,
                toa_nha="A",
                dang_su_dung=True,
            )
            db.add_all([exam, course, student, room])
            db.flush()
            exam_id = exam.id
            db.add(DangKyThi(ky_thi_id=exam.id, mon_hoc_id=course.id, sinh_vien_id=student.id))
            db.commit()
        finally:
            db.close()

        for entity in ("ky_thi", "mon_hoc", "sinh_vien", "phong_thi", "dang_ky_thi"):
            c_csv, h_csv, b_csv = _request_bytes(f"/api/v1/export/{entity}?format=csv", token=admin_token)
            assert c_csv == 200, f"Export CSV failed for {entity}: {c_csv}"
            assert b_csv.startswith(b"\xef\xbb\xbf"), f"Missing UTF-8 BOM on {entity} CSV"
            assert f"{entity}_backup.csv" in h_csv.get("content-disposition", "")
            assert h_csv.get("cache-control") == "no-store"

            c_xlsx, h_xlsx, b_xlsx = _request_bytes(f"/api/v1/export/{entity}?format=xlsx", token=admin_token)
            assert c_xlsx == 200, f"Export XLSX failed for {entity}: {c_xlsx}"
            assert b_xlsx.startswith(b"PK\x03\x04"), f"Invalid XLSX signature on {entity}"
            assert f"{entity}_backup.xlsx" in h_xlsx.get("content-disposition", "")
            parsed_back = parse_import_bytes(entity, b_xlsx, f"{entity}_backup.xlsx")
            assert parsed_back.is_valid and parsed_back.valid_count >= 1

        _, _, course_csv = _request_bytes("/api/v1/export/mon_hoc?format=csv", token=admin_token)
        decoded_csv = course_csv.decode("utf-8-sig")
        assert f"{tag}EM1" in decoded_csv and '\'=HYPERLINK("http://evil")' in decoded_csv.replace('""', '"')

        c_reg, _, b_reg = _request_bytes(
            f"/api/v1/export/dang_ky_thi?format=csv&ky_thi_id={exam_id}",
            token=admin_token,
        )
        assert c_reg == 200
        reg_parsed = parse_import_bytes("dang_ky_thi", b_reg, "reg_filtered.csv")
        assert reg_parsed.is_valid and reg_parsed.valid_count == 1
        assert reg_parsed.records[0].ma_ky_thi == f"{tag}EKT"
        assert _request_bytes("/api/v1/export/dang_ky_thi?format=csv&ky_thi_id=999999999", token=admin_token)[0] == 404
    finally:
        _cleanup_test_rows(tag)


def main() -> None:
    tag = f"I9_{uuid.uuid4().hex[:6].upper()}_"
    admin_token = _login_admin()
    print(f"=== BẮT ĐẦU KIỂM THỬ NGÀY 9 & 11 (TV2 Import ACID & Export Backup qua {BASE_URL}) ===")
    test_openapi_and_rbac_guards(admin_token, tag)
    print("✓ Test 1: OpenAPI endpoints /import/{entity} & /export/{entity}, RBAC (401/403) & biên tệp đạt 100%.")
    test_import_all_five_entities_csv_and_xlsx(admin_token, tag)
    print("✓ Test 2: Import CSV (UTF-8 BOM) & XLSX đủ 5 thực thể và xác minh qua GET API đạt 100%.")
    test_acid_rollback_on_validation_conflict_and_fk_errors(admin_token, tag)
    print("✓ Test 3: Giao dịch ACID transactional_scope(db) rollback 100% khi có dòng lỗi, trùng CSDL, thiếu FK hoặc IntegrityError.")
    test_export_backup_csv_xlsx_and_round_trip(admin_token, tag)
    print("✓ Test 4: Export backup CSV (UTF-8 BOM) & XLSX đủ 5 thực thể, lọc ky_thi_id & chống Formula Injection đạt 100%.")
    print("=== TẤT CẢ CÁC BƯỚC KIỂM THỬ IMPORT/EXPORT & ACID (NGÀY 9 & 11) ĐÃ ĐẠT 100% ===")


if __name__ == "__main__":
    main()
