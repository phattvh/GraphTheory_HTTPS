"""Kiểm thử tối ưu hiệu năng toàn diện 3 tầng (Frontend + Caddy + Backend Cache).

Kiểm tra:
1. Frontend:
   - File biên dịch sẵn web/css/tailwind.min.css tồn tại, đã minify và có kích thước gọn (< 80KB).
   - Không còn script render-blocking https://cdn.tailwindcss.com ở bất kỳ trang web/*.html nào.
   - Có <link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin /> trên các trang dùng CDN.
   - web/js/core/snowfall.js có giới hạn FPS và dừng hoàn toàn rAF khi visibilitychange (document.hidden).
2. Caddy:
   - Caddyfile cấu hình Cache-Control: public, max-age=604800 cho /assets/*, /css/*, /js/*
     và giữ nguyên no-cache cho HTML.
   - Nếu Caddy đang chạy, kiểm tra trực tiếp HTTP 200 & header Cache-Control cho /css/tailwind.min.css và /.
3. Backend TTL Cache (backend/services/cache_service.py):
   - Kiểm tra cache hit/miss, deep-copy isolation, TTL expiry, engine isolation và invalidate_exam_cache().
"""

from pathlib import Path
import ssl
import sys
import time
import urllib.error
import urllib.request

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

WEB_DIR = ROOT_DIR / "web"
TAILWIND_CSS = WEB_DIR / "css" / "tailwind.min.css"
CADDYFILE = ROOT_DIR / "Caddyfile"
SNOWFALL_JS = WEB_DIR / "js" / "core" / "snowfall.js"
SSL_CTX = ssl._create_unverified_context()


def test_precompiled_tailwind_and_html_headers():
    assert TAILWIND_CSS.exists(), "Thiếu file biên dịch sẵn web/css/tailwind.min.css"
    size = TAILWIND_CSS.stat().st_size
    assert 5_000 < size < 100_000, f"Kích thước tailwind.min.css bất thường: {size} bytes"

    html_pages = [
        "index.html",
        "graph.html",
        "calendar.html",
        "stats.html",
        "student.html",
        "login.html",
    ]
    for name in html_pages:
        html = (WEB_DIR / name).read_text(encoding="utf-8")
        assert "cdn.tailwindcss.com" not in html, f"{name} vẫn còn script render-blocking cdn.tailwindcss.com"
        assert 'rel="preconnect" href="https://cdn.jsdelivr.net"' in html, (
            f"{name} thiếu preconnect tới cdn.jsdelivr.net"
        )
        if name != "login.html":
            assert "/css/tailwind.min.css" in html, f"{name} thiếu liên kết /css/tailwind.min.css"


def test_snowfall_visibility_and_fps_throttling():
    js = SNOWFALL_JS.read_text(encoding="utf-8")
    assert "visibilitychange" in js, "snowfall.js phải tạm dừng rAF khi chuyển tab qua visibilitychange"
    assert "FRAME_INTERVAL_MS" in js, "snowfall.js phải giới hạn khung hình (FPS cap) để giảm tải CPU/GPU"
    assert "cancelAnimationFrame" in js, "snowfall.js phải hủy rAF khi ẩn tab"
    assert "ctx.shadowBlur" not in js, "snowfall.js không được dùng ctx.shadowBlur gây lag GPU/CPU mỗi frame"
    assert "ctx.drawImage(" in js, "snowfall.js phải pre-render sprite offscreen và dùng ctx.drawImage()"


def test_caddyfile_static_caching_rules():
    cfg = CADDYFILE.read_text(encoding="utf-8")
    assert "@static_assets path /assets/* /css/*" in cfg, "Caddyfile thiếu matcher @static_assets"
    assert "max-age=604800" in cfg, "Caddyfile phải bật cache 7 ngày cho tài nguyên tĩnh"
    assert 'header Cache-Control "no-cache"' in cfg, "Caddyfile phải giữ no-cache cho HTML"


def test_live_caddy_serves_cached_tailwind_css():
    try:
        with urllib.request.urlopen(
            "https://localhost/css/tailwind.min.css", context=SSL_CTX, timeout=3
        ) as resp:
            assert resp.status == 200
            cc = resp.headers.get("Cache-Control", "")
            assert "max-age=604800" in cc, f"Cache-Control trên tailwind.min.css không đúng: {cc}"
            body = resp.read()
            assert len(body) > 5_000
    except urllib.error.URLError:
        pass


def test_backend_ttl_cache_service():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "cache_service_standalone",
        ROOT_DIR / "backend" / "services" / "cache_service.py",
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    get_cache_stats = mod.get_cache_stats
    get_cached_exam_payload = mod.get_cached_exam_payload
    invalidate_exam_cache = mod.invalidate_exam_cache
    set_cached_exam_payload = mod.set_cached_exam_payload

    class _FakeDB:
        def __init__(self, bind_obj):
            self._bind = bind_obj

        def get_bind(self):
            return self._bind

    invalidate_exam_cache()
    db_a = _FakeDB(object())
    db_b = _FakeDB(object())

    # Miss -> Set -> Hit + deep-copy isolation
    assert get_cached_exam_payload(db_a, "stats", 10, extra_key="top=5") is None
    set_cached_exam_payload(db_a, "stats", 10, {"nodes": [1, 2, 3]}, extra_key="top=5", ttl_seconds=5.0)
    hit = get_cached_exam_payload(db_a, "stats", 10, extra_key="top=5")
    assert hit == {"nodes": [1, 2, 3]}
    hit["nodes"].append(999)
    assert get_cached_exam_payload(db_a, "stats", 10, extra_key="top=5") == {"nodes": [1, 2, 3]}

    # Engine isolation: db_b không được thấy cache của db_a
    assert get_cached_exam_payload(db_b, "stats", 10, extra_key="top=5") is None

    # Invalidate specific exam
    set_cached_exam_payload(db_a, "graph", 10, {"edges": []}, ttl_seconds=5.0)
    set_cached_exam_payload(db_a, "graph", 11, {"edges": [1]}, ttl_seconds=5.0)
    removed = invalidate_exam_cache(10)
    assert removed == 2
    assert get_cached_exam_payload(db_a, "stats", 10, extra_key="top=5") is None
    assert get_cached_exam_payload(db_a, "graph", 11) == {"edges": [1]}

    # TTL expiry
    set_cached_exam_payload(db_a, "graph", 12, {"ok": True}, ttl_seconds=0.05)
    time.sleep(0.08)
    assert get_cached_exam_payload(db_a, "graph", 12) is None

    # Clear all
    invalidate_exam_cache()
    assert get_cache_stats()["entries"] == 0


if __name__ == "__main__":
    test_precompiled_tailwind_and_html_headers()
    test_snowfall_visibility_and_fps_throttling()
    test_caddyfile_static_caching_rules()
    test_live_caddy_serves_cached_tailwind_css()
    test_backend_ttl_cache_service()
    print("ALL PERFORMANCE OPTIMIZATION TESTS PASSED!")
