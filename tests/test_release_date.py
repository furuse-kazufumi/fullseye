# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""公開した版の見出しには日付がある。 / Every published version has a date in its CHANGELOG heading."""
import datetime
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("check_release_date", ROOT / "tools" / "check_release_date.py")
gate = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(gate)
TODAY = datetime.date(2026, 12, 31)


@pytest.mark.parametrize("heading", ["## 1.4.3 — 2026-12-31", "## 1.4.3 — 2027-01-01", "## 1.4.3 — 2026-12-30"])
def test_a_dated_heading_passes(heading):
    assert gate.problem(f"# Changelog\n\n{heading}\n\n## 1.4.30 — 未リリース\n", "1.4.3", TODAY) is None


@pytest.mark.parametrize("text", [
    "## 1.4.3 — 未リリース\n", "## 1.4.3\n", "## 1.4.3 — 2026-13-01\n", "## 1.4.3 — 2027-01-02\n", "## 1.4.3 — 2026-12-31 planned\n",
    "## 1.4.30 — 2026-12-31\n", "## 1.4.3 — 2026-12-31\n## 1.4.3 — 2026-12-31\n"])
def test_an_undated_wrong_missing_or_double_heading_is_refused(text):
    assert "1.4.3" in gate.problem(text, "1.4.3", TODAY)


def test_only_the_newest_version_may_be_undated():
    headings = re.findall(r"^## (\d+\.\d+\.\d+)\b(.*)$", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), flags=re.M)
    assert len(headings) > 50
    assert [version for version, text in headings[1:] if not re.search(r"\d{4}-\d{2}", text)] == []      # 0.1.1, 0.1.2: month only


def test_the_release_workflow_runs_the_gate_before_the_build():
    text = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    assert text.index("run: python tools/check_release_date.py") < text.index("python -m build")
