# SPDX-License-Identifier: Apache-2.0
"""Kiểm thử cấu trúc & tính toàn vẹn của cổng tài liệu Docusaurus (website/)."""

import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT_DIR = Path(__file__).resolve().parents[1]
WEBSITE_DIR = ROOT_DIR / "website"
DOCS_DIR = ROOT_DIR / "docs"


def test_required_website_files_exist() -> None:
    required = [
        "website/package.json",
        "website/docusaurus.config.js",
        "website/sidebars.js",
        "website/src/css/custom.css",
        "website/src/pages/index.js",
        "website/src/pages/index.module.css",
        "website/static/img/logo.svg",
        "website/static/img/architecture.svg",
        "website/news/authors.yml",
        ".github/workflows/pages.yml",
    ]
    for rel in required:
        p = ROOT_DIR / rel
        assert p.is_file() and p.stat().st_size > 0, f"Thiếu hoặc rỗng tệp website: {rel}"


def test_package_json_valid_and_pinned() -> None:
    pkg = json.loads((WEBSITE_DIR / "package.json").read_text(encoding="utf-8"))
    deps = pkg.get("dependencies", {})
    for name in [
        "@docusaurus/core",
        "@docusaurus/preset-classic",
        "@docusaurus/theme-mermaid",
        "@easyops-cn/docusaurus-search-local",
        "remark-math",
        "rehype-katex",
    ]:
        assert name in deps, f"Thiếu phụ thuộc {name} trong website/package.json"
        assert not deps[name].startswith(("^", "~", "*")), f"Phụ thuộc {name} cần ghim phiên bản cứng"


def test_sidebars_cover_all_docs() -> None:
    sidebar_text = (WEBSITE_DIR / "sidebars.js").read_text(encoding="utf-8")
    doc_ids = sorted(re.sub(r"^\d+\.\s*", "", p.stem) for p in DOCS_DIR.glob("*.md"))
    missing = [doc_id for doc_id in doc_ids if f"'{doc_id}'" not in sidebar_text and f'"{doc_id}"' not in sidebar_text]
    assert not missing, f"website/sidebars.js chưa liệt kê các tài liệu: {missing}"


def test_news_posts_frontmatter_and_mdx_safe() -> None:
    posts = sorted((WEBSITE_DIR / "news").glob("*.md"))
    assert len(posts) >= 4, "Cần ít nhất 4 bài đăng phát hành trong website/news/"
    for post in posts:
        txt = post.read_text(encoding="utf-8")
        assert txt.startswith("---\n"), f"{post.name} thiếu YAML frontmatter"
        for key in ("slug:", "title:", "authors:"):
            assert key in txt[:400], f"{post.name} thiếu trường {key} trong frontmatter"
        stripped = re.sub(r"```.*?```", "", txt, flags=re.S)
        stripped = re.sub(r"`[^`]+`", "", stripped)
        stripped = re.sub(r"<!--.*?-->", "", stripped, flags=re.S)
        bare_lt = re.findall(r"<(?=\d|\s|=)", stripped)
        assert not bare_lt, f"{post.name} chứa ký tự '<' trần gây lỗi MDX: {bare_lt}"


def test_architecture_svg_is_valid_xml() -> None:
    svg_path = WEBSITE_DIR / "static" / "img" / "architecture.svg"
    tree = ET.parse(svg_path)
    root = tree.getroot()
    assert root.tag.endswith("svg"), "architecture.svg phải có thẻ gốc <svg>"


def test_pages_workflow_hardened() -> None:
    wf = (ROOT_DIR / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "persist-credentials: false" in wf
    assert "actions/deploy-pages@v4" in wf
    assert "npm run build" in wf


def test_news_sidebar_and_homepage_synced() -> None:
    cfg = (WEBSITE_DIR / "docusaurus.config.js").read_text(encoding="utf-8")
    assert "blogSidebarCount: 'ALL'" in cfg or 'blogSidebarCount: "ALL"' in cfg, (
        "website/docusaurus.config.js phải đặt blogSidebarCount: 'ALL' để hiển thị toàn bộ bản phát hành"
    )
    index_text = (WEBSITE_DIR / "src" / "pages" / "index.js").read_text(encoding="utf-8")
    missing_slugs = []
    latest_slug = None
    for post in sorted((WEBSITE_DIR / "news").glob("*.md")):
        txt = post.read_text(encoding="utf-8")
        m = re.search(r"^slug:\s*(\S+)", txt, flags=re.M)
        assert m, f"{post.name} thiếu slug"
        slug = m.group(1)
        latest_slug = slug
        if f"/news/{slug}" not in index_text:
            missing_slugs.append(slug)
    assert not missing_slugs, (
        f"website/src/pages/index.js chưa đồng bộ các bài tin tức: {missing_slugs}"
    )
    badge_match = re.search(
        r'<Link\s+className=\{styles\.badge\}\s+to="(/news/[^"]+)"',
        index_text,
    )
    assert badge_match, "website/src/pages/index.js thiếu badge phiên bản ở vùng hero"
    assert badge_match.group(1) == f"/news/{latest_slug}", (
        f"Hero badge trỏ tới {badge_match.group(1)}, cần đồng bộ với bản mới nhất /news/{latest_slug}"
    )


if __name__ == "__main__":
    test_required_website_files_exist()
    test_package_json_valid_and_pinned()
    test_sidebars_cover_all_docs()
    test_news_posts_frontmatter_and_mdx_safe()
    test_architecture_svg_is_valid_xml()
    test_pages_workflow_hardened()
    test_news_sidebar_and_homepage_synced()
    print("ALL DOCS WEBSITE TESTS PASSED!")
