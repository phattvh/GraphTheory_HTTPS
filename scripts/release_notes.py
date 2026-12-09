# SPDX-License-Identifier: Apache-2.0
"""Trích xuất ghi chú phát hành (release notes) cho một phiên bản cụ thể từ CHANGELOG.md.

Cách dùng:
    python3 scripts/release_notes.py 1.0.0
    python3 scripts/release_notes.py v1.0.0
"""

from __future__ import annotations

from pathlib import Path
import re
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
CHANGELOG_FILE = ROOT_DIR / "CHANGELOG.md"


def extract_release_notes(version: str, changelog_text: str | None = None) -> str:
    clean_ver = version.strip().lstrip("vV")
    if not clean_ver:
        raise ValueError("Phiên bản không được để trống.")

    text = changelog_text if changelog_text is not None else CHANGELOG_FILE.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"^##\s+\[{re.escape(clean_ver)}\][^\n]*\n(.*?)(?=^##\s+\[|\Z)",
        re.M | re.S,
    )
    match = pattern.search(text)
    if not match:
        raise LookupError(f"Không tìm thấy mục [{clean_ver}] trong CHANGELOG.md.")
    body = match.group(1).strip()
    if not body:
        raise ValueError(f"Mục [{clean_ver}] trong CHANGELOG.md đang rỗng.")
    return body


def main() -> int:
    if len(sys.argv) != 2:
        print("Cách dùng: python3 scripts/release_notes.py <version>", file=sys.stderr)
        return 2
    try:
        print(extract_release_notes(sys.argv[1]))
        return 0
    except (ValueError, LookupError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
