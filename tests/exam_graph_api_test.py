"""Unit & integration tests cho API GET /api/v1/exams/{exam_id}/graph (UC09 - TV3 Ngày 10).

Kiểm chứng:
1. RBAC: 401 khi thiếu/sai JWT; 403 khi sinh_vien gọi API đồ thị toàn trường.
2. Validation biên: exam_id <= 0 hoặc > MAX_PG_BIGINT -> 422; exam không tồn tại -> 404.
3. Kỳ thi rỗng (0 đăng ký) -> 200 với nodes=[], edges=[], is_colored=False.
4. Kỳ thi có đăng ký nhưng chưa xếp lịch -> 200 với nodes chưa tô màu (#CBD5E1, shift=None) & edges đầy đủ trọng số.
5. Sau khi chạy POST /api/v1/exams/{id}/schedule -> GET /graph trả nodes kèm stt_ca/color/borderColor/rooms,
   is_colored=True, conflict_edges_count=0 (0 cạnh nối 2 đỉnh cùng ca).
6. Tích hợp Live PostgreSQL (nếu container postgres đang chạy).
"""

import asyncio
from datetime import date
import json
from pathlib import Path
import sys
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.core.database import Base, SessionLocal, get_db
from backend.core.security import create_access_token, get_password_hash
from backend.main import app
from backend.models.models import DangKyThi, KyThi, MonHoc, NguoiDung, PhongThi, SinhVien
from backend.schemas.master_data import MAX_PG_BIGINT
from backend.services import UNCOLORED_NODE_COLORS, get_shift_node_colors
from scripts.seed import SEED_EXAM_CODE, seed_database


async def _asgi_call(
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
    token: Optional[str] = None,
) -> Tuple[int, Any]:
    raw = json.dumps(body).encode("utf-8") if body is not None else b""
    headers = [(b"host", b"localhost")]
    if body is not None:
        headers.append((b"content-type", b"application/json"))
        headers.append((b"content-length", str(len(raw)).encode("latin-1")))
    if token is not None:
        headers.append((b"authorization", f"Bearer {token}".encode("latin-1")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "https",
        "path": path,
        "raw_path": path.encode("latin-1"),
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 50001),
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
    payload = b"".join(chunks)
    return status_code, (json.loads(payload.decode("utf-8")) if payload else None)


def request_api(
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
    token: Optional[str] = None,
) -> Tuple[int, Any]:
    return asyncio.run(_asgi_call(method, path, body=body, token=token))


def test_color_helper() -> None:
    """Test 1: Kiểm chứng bảng màu Cytoscape cho stt_ca dương, xoay vòng > 10 và chưa tô."""
    assert get_shift_node_colors(None) == UNCOLORED_NODE_COLORS
    assert get_shift_node_colors(0) == UNCOLORED_NODE_COLORS
    assert get_shift_node_colors(True) == UNCOLORED_NODE_COLORS
    c1 = get_shift_node_colors(1)
    c2 = get_shift_node_colors(2)
    c11 = get_shift_node_colors(11)
    assert c1 != c2 and c1 == c11 and c1[0].startswith("#") and c1[1].startswith("#")
    print("[PASS] Test 1: Bảng màu Cytoscape get_shift_node_colors chuẩn xác.")


def test_exam_graph_api_sqlite() -> None:
    """Test 2-6: RBAC, biên 422/404, kỳ thi rỗng, chưa xếp lịch và sau khi xếp lịch (0 xung đột)."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    db = TestingSession()
    try:
        db.add_all(
            [
                NguoiDung(
                    id=1,
                    ten_dang_nhap="admin_graph",
                    mat_khau_hash=get_password_hash("AdminPass123!"),
                    vai_tro="admin",
                    ho_ten="Admin Graph",
                ),
                NguoiDung(
                    id=2,
                    ten_dang_nhap="sv_graph",
                    mat_khau_hash=get_password_hash("SvPass123!"),
                    vai_tro="sinh_vien",
                    mssv="51.01.104.114",
                    ho_ten="Sinh Viên Graph",
                ),
                KyThi(
                    id=1,
                    ma_ky_thi="KT_GRAPH_FULL",
                    ten_ky_thi="Kỳ thi kiểm thử đồ thị",
                    ngay_bat_dau=date(2026, 12, 15),
                    ngay_ket_thuc=date(2026, 12, 20),
                    so_ca_moi_ngay=4,
                    trang_thai="khoi_tao",
                ),
                KyThi(
                    id=2,
                    ma_ky_thi="KT_GRAPH_EMPTY",
                    ten_ky_thi="Kỳ thi rỗng",
                    ngay_bat_dau=date(2026, 12, 21),
                    ngay_ket_thuc=date(2026, 12, 25),
                    so_ca_moi_ngay=4,
                    trang_thai="khoi_tao",
                ),
                PhongThi(id=1, ma_phong="P101", ten_phong="Phòng P101", suc_chua=60, dang_su_dung=True),
                PhongThi(id=2, ma_phong="P102", ten_phong="Phòng P102", suc_chua=40, dang_su_dung=True),
                MonHoc(id=1, ma_mon="COMP1701", ten_mon="Lý thuyết Đồ thị", thoi_luong_phut=90, so_tin_chi=3),
                MonHoc(id=2, ma_mon="COMP1016", ten_mon="Cấu trúc Dữ liệu", thoi_luong_phut=90, so_tin_chi=3),
                MonHoc(id=3, ma_mon="COMP1018", ten_mon="Cơ sở Dữ liệu", thoi_luong_phut=90, so_tin_chi=3),
                SinhVien(id=1, mssv="51.01.104.001", ho_ten="SV 1", lop_sinh_hoat="51.CNTT.A"),
                SinhVien(id=2, mssv="51.01.103.005", ho_ten="SV 2", lop_sinh_hoat="51.SPTIN.A"),
            ]
        )
        # SV1 thi COMP1701, COMP1016, COMP1018 (tam giác K_3); SV2 thi COMP1701, COMP1016 -> cạnh (COMP1701, COMP1016) có weight=2
        db.add_all(
            [
                DangKyThi(id=1, ky_thi_id=1, sinh_vien_id=1, mon_hoc_id=1),
                DangKyThi(id=2, ky_thi_id=1, sinh_vien_id=1, mon_hoc_id=2),
                DangKyThi(id=3, ky_thi_id=1, sinh_vien_id=1, mon_hoc_id=3),
                DangKyThi(id=4, ky_thi_id=1, sinh_vien_id=2, mon_hoc_id=1),
                DangKyThi(id=5, ky_thi_id=1, sinh_vien_id=2, mon_hoc_id=2),
            ]
        )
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
    admin_token = create_access_token({"sub": "admin_graph", "vai_tro": "admin"})
    student_token = create_access_token({"sub": "sv_graph", "vai_tro": "sinh_vien", "mssv": "51.01.104.114"})

    try:
        # 2. RBAC: 401 & 403
        code, _ = request_api("GET", "/api/v1/exams/1/graph")
        assert code == 401, f"Expected 401 without token, got {code}"
        code, _ = request_api("GET", "/api/v1/exams/1/graph", token="invalid.jwt.token")
        assert code == 401, f"Expected 401 with bad token, got {code}"
        code, _ = request_api("GET", "/api/v1/exams/1/graph", token=student_token)
        assert code == 403, f"Expected 403 for student, got {code}"

        # 3. Biên 422 & 404
        for bad_id in (0, -1, MAX_PG_BIGINT + 1):
            code, _ = request_api("GET", f"/api/v1/exams/{bad_id}/graph", token=admin_token)
            assert code == 422, f"Expected 422 for exam_id={bad_id}, got {code}"
        code, _ = request_api("GET", "/api/v1/exams/999999/graph", token=admin_token)
        assert code == 404, f"Expected 404 for missing exam, got {code}"

        # 4. Kỳ thi rỗng -> 200 với 0 đỉnh, 0 cạnh
        code, empty_body = request_api("GET", "/api/v1/exams/2/graph", token=admin_token)
        assert code == 200, f"Expected 200 for empty exam, got {code}: {empty_body}"
        assert empty_body["total_nodes"] == 0 and empty_body["total_edges"] == 0
        assert empty_body["nodes"] == [] and empty_body["edges"] == []
        assert empty_body["is_colored"] is False

        # 5. Kỳ thi có đăng ký nhưng chưa xếp lịch -> chưa tô màu (#CBD5E1), đủ trọng số cạnh
        code, uncolored = request_api("GET", "/api/v1/exams/1/graph", token=admin_token)
        assert code == 200, f"Expected 200, got {code}: {uncolored}"
        assert uncolored["total_nodes"] == 3 and uncolored["total_edges"] == 3
        assert uncolored["is_colored"] is False and uncolored["total_shifts"] == 0
        for node in uncolored["nodes"]:
            d = node["data"]
            assert d["shift"] is None and d["stt_ca"] is None
            assert (d["color"], d["borderColor"]) == UNCOLORED_NODE_COLORS
            assert d["degree"] == 2 and d["deg"] == 2 and d["rooms"] == []
        edge_12 = next(
            e["data"] for e in uncolored["edges"] if {e["data"]["source"], e["data"]["target"]} == {"COMP1701", "COMP1016"}
        )
        assert edge_12["weight"] == 2 and edge_12["trong_so_xung_dot"] == 2 and edge_12["weightLabel"] == "2 SV"

        # 6. Chạy POST /schedule lưu DB -> GET /graph có đủ ca/màu/phòng & 0 xung đột
        code_post, post_body = request_api("POST", "/api/v1/exams/1/schedule", body={"algorithm": "DSATUR"}, token=admin_token)
        assert code_post == 200, f"Expected 200 on POST schedule, got {code_post}: {post_body}"

        code_g, colored = request_api("GET", "/api/v1/exams/1/graph", token=admin_token)
        assert code_g == 200, f"Expected 200 on GET graph after schedule, got {code_g}: {colored}"
        assert colored["is_colored"] is True
        assert colored["thuat_toan"] == "DSATUR"
        assert colored["total_shifts"] == 3
        assert colored["conflict_edges_count"] == 0

        shift_map = {}
        for node in colored["nodes"]:
            d = node["data"]
            assert d["stt_ca"] in {1, 2, 3} and d["shift"] == d["stt_ca"]
            assert (d["color"], d["borderColor"]) == get_shift_node_colors(d["stt_ca"])
            assert d["ngay_thi"] == "2026-12-15"
            assert d["gio_bat_dau"] is not None and d["gio_ket_thuc"] is not None
            assert len(d["rooms"]) >= 1
            shift_map[d["id"]] = d["stt_ca"]

        assert len(set(shift_map.values())) == 3
        for edge in colored["edges"]:
            ed = edge["data"]
            assert ed["same_shift_conflict"] is False
            assert shift_map[ed["source"]] != shift_map[ed["target"]]

        print("[PASS] Test 2-6: GET /api/v1/exams/{id}/graph (RBAC, 422/404, uncolored & colored Cytoscape JSON) đạt 100%.")
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_live_postgres_graph_api() -> None:
    """Test 7: Tích hợp trên PostgreSQL thật (kỳ thi seed KTHK1_2026: 9 đỉnh, 14 cạnh, 3 ca, 0 xung đột)."""
    db = None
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
        # Đảm bảo kỳ thi không bị khóa cong_bo trước khi gọi POST /schedule
        if exam.trang_thai == "cong_bo":
            exam.trang_thai = "da_xep_lich"
            db.commit()
        admin_token = create_access_token({"sub": "admin", "vai_tro": "admin"})

        code_p, _ = request_api("POST", f"/api/v1/exams/{exam.id}/schedule", body={"algorithm": "DSATUR"}, token=admin_token)
        assert code_p == 200

        code_g, body = request_api("GET", f"/api/v1/exams/{exam.id}/graph", token=admin_token)
        assert code_g == 200, f"Live GET /graph failed: {code_g} {body}"
        assert body["total_nodes"] == 9
        assert body["total_edges"] == 14
        assert body["total_shifts"] == 3
        assert body["is_colored"] is True
        assert body["conflict_edges_count"] == 0
        assert len(body["nodes"]) == 9 and len(body["edges"]) == 14
        print(f"[PASS] Test 7 (Live PostgreSQL): GET /api/v1/exams/{exam.id}/graph trả 9 nodes, 14 edges, 3 ca, 0 xung đột.")
    finally:
        db.close()


if __name__ == "__main__":
    test_color_helper()
    test_exam_graph_api_sqlite()
    test_live_postgres_graph_api()
    print("\nALL EXAM GRAPH API TESTS PASSED 100%!")
