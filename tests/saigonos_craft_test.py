# SPDX-License-Identifier: Apache-2.0
"""Kiểm thử chuẩn SaigonOS Open-Source Craft & Accessibility (A11y) cho GraphTheory_HTTPS.

Kiểm tra:
1. REUSE/SPDX Licensing: REUSE.toml + LICENSES/Apache-2.0.txt tồn tại và khai báo Apache-2.0.
2. Supply-Chain & Dependencies: scripts/dependencies.py --check đạt 100% (pin ==, cấm :latest, khớp DEPENDENCIES.md).
3. Security & Community Governance: SECURITY.md có link Private Vulnerability Reporting, có ISSUE_TEMPLATE & CI/Release workflows.
4. Release automation: scripts/release_notes.py trích xuất chính xác ghi chú 1.0.0 từ CHANGELOG.md.
5. MDX/Docusaurus safety: Không còn ký tự `<` trần gây lỗi biên dịch ngoài khối code/math trong docs/*.md.
6. Accessibility (WCAG): Mỗi trang web/*.html có đúng 1 thẻ <h1>, 0 ảnh thiếu alt, 0 input không có nhãn gắn kết.
"""

from pathlib import Path
import re
import subprocess
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT_DIR / "web"
DOCS_DIR = ROOT_DIR / "docs"


def test_reuse_spdx_compliance():
    reuse_toml = ROOT_DIR / "REUSE.toml"
    apache_txt = ROOT_DIR / "LICENSES" / "Apache-2.0.txt"
    assert reuse_toml.is_file(), "Thiếu REUSE.toml ở thư mục gốc"
    assert apache_txt.is_file(), "Thiếu LICENSES/Apache-2.0.txt"

    toml_text = reuse_toml.read_text(encoding="utf-8")
    assert "version = 1" in toml_text
    assert 'SPDX-License-Identifier = "Apache-2.0"' in toml_text
    assert "SPDX-FileCopyrightText" in toml_text
    assert "Apache License" in apache_txt.read_text(encoding="utf-8")


def test_dependencies_audit_passes():
    res = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "dependencies.py"), "--check"],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"dependencies.py --check failed:\n{res.stderr or res.stdout}"


def test_security_and_github_governance():
    sec = (ROOT_DIR / "SECURITY.md").read_text(encoding="utf-8")
    assert "/security/advisories/new" in sec, "SECURITY.md thiếu liên kết GitHub Private Vulnerability Reporting"
    assert "7 ngày" in sec, "SECURITY.md cần nêu rõ thời hạn phản hồi"

    for rel in [
        ".github/ISSUE_TEMPLATE/bug_report.yml",
        ".github/ISSUE_TEMPLATE/feature_request.yml",
        ".github/ISSUE_TEMPLATE/config.yml",
        ".github/workflows/ci.yml",
        ".github/workflows/release.yml",
    ]:
        p = ROOT_DIR / rel
        assert p.is_file() and p.stat().st_size > 0, f"Thiếu file quản trị GitHub: {rel}"

    ci = (ROOT_DIR / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "persist-credentials: false" in ci, "ci.yml phải đặt persist-credentials: false"
    assert "required:" in ci, "ci.yml phải có job tổng hợp required"

    rel_wf = (ROOT_DIR / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "SHA256SUMS" in rel_wf, "release.yml phải kiểm chứng SHA256SUMS"
    assert "--draft" in rel_wf, "release.yml phải tạo draft release trước khi publish"


def test_release_notes_extractor():
    res = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "release_notes.py"), "1.0.0"],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"release_notes.py failed:\n{res.stderr}"
    assert "GraphTheory_HTTPS" in res.stdout


def test_mdx_safe_markdown_docs():
    for md_file in sorted(DOCS_DIR.glob("*.md")):
        txt = md_file.read_text(encoding="utf-8")
        stripped = re.sub(r"```.*?```", "", txt, flags=re.S)
        stripped = re.sub(r"`[^`]+`", "", stripped)
        stripped = re.sub(r"\$\$.*?\$\$", "", stripped, flags=re.S)
        stripped = re.sub(r"\$[^$\n]+\$", "", stripped)
        bare_lt = re.findall(r"<(?=\d|\s|=)", stripped)
        assert not bare_lt, f"{md_file.name} chứa ký tự '<' trần gây lỗi MDX/Docusaurus: {bare_lt}"


def test_wcag_a11y_invariants_across_html_pages():
    for html_file in sorted(WEB_DIR.glob("*.html")):
        txt = html_file.read_text(encoding="utf-8")
        h1_count = len(re.findall(r"<h1\b", txt, re.I))
        assert h1_count == 1, f"{html_file.name} phải có đúng 1 thẻ <h1> (hiện có {h1_count})"

        imgs = re.findall(r"<img\b[^>]*>", txt, re.I)
        imgs_no_alt = [i for i in imgs if "alt=" not in i.lower()]
        assert not imgs_no_alt, f"{html_file.name} có <img> thiếu alt: {imgs_no_alt}"

        inputs = re.findall(r"<(?:input|select|textarea)\b[^>]*>", txt, re.I)
        unlabeled = []
        for inp in inputs:
            if 'type="hidden"' in inp or "type='hidden'" in inp:
                continue
            id_m = re.search(r'id=["\']([^"\']+)["\']', inp)
            has_aria = "aria-label" in inp or "aria-labelledby" in inp
            has_for = id_m and (f'for="{id_m.group(1)}"' in txt or f"for='{id_m.group(1)}'" in txt)
            if not has_aria and not has_for:
                unlabeled.append(id_m.group(1) if id_m else inp[:60])
        assert not unlabeled, f"{html_file.name} có input thiếu label/aria-label: {unlabeled}"


if __name__ == "__main__":
    test_reuse_spdx_compliance()
    test_dependencies_audit_passes()
    test_security_and_github_governance()
    test_release_notes_extractor()
    test_mdx_safe_markdown_docs()
    test_wcag_a11y_invariants_across_html_pages()
    print("ALL SAIGONOS OSS CRAFT & A11Y TESTS PASSED!")
