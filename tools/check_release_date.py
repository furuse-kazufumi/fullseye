# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""公開する版の CHANGELOG の見出しに日付があるかを見る。 / Refuse a release whose CHANGELOG heading has no date.

``python tools/check_release_date.py [VERSION]`` (既定は pyproject.toml の版 / default: the version in pyproject.toml).
1.4.3 は「未リリース」の見出しのまま公開された。 / 1.4.3 was published under a heading that still said "unreleased".
"""
from __future__ import annotations

import datetime
from pathlib import Path
import re
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def problem(changelog: str, version: str, today: datetime.date) -> str | None:
    """Say what is wrong with the heading of *version*, or return None / 見出しの問題を返す。無ければ None。"""
    headings = re.findall(r"^## %s(?![\w.])(.*)$" % re.escape(version), changelog, flags=re.M)
    if len(headings) != 1:
        return f"CHANGELOG.md has {len(headings)} headings for {version}; expected one"
    text = headings[0].strip()
    dated = re.fullmatch(r"— (\d{4}-\d{2}-\d{2})", text)
    try:
        day = datetime.date.fromisoformat(dated[1]) if dated else None
    except ValueError:
        day = None
    if day is None:
        return f"The heading of {version} in CHANGELOG.md needs its release date, e.g. '## {version} — {today}'; it says {text!r}"
    # 日本の日付は UTC より 1 日先のことがある。 / The date in Japan can be one day ahead of UTC.
    if day > today + datetime.timedelta(days=1):
        return f"The heading of {version} in CHANGELOG.md is dated in the future: {day}"
    return None


def main(argv: list[str]) -> int:
    version = argv[0] if argv else tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    found = problem((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), version,
                    datetime.datetime.now(datetime.timezone.utc).date())
    print(found or f"CHANGELOG.md: {version} has its release date")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
