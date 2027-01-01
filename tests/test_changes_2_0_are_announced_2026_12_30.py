# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Only announced changes are candidates for 2.0.0 / 前もって知らせた変更だけを 2.0.0 の候補に残す."""
from __future__ import annotations

import json
import re
from pathlib import Path

from fullseye import upgrade_check
from fullseye._name_upgrades import routes

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "docs/changes_2_0.json").read_text(encoding="utf-8"))["changes"]


def test_a_candidate_is_found_by_the_checker_and_written_in_both_texts():
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    guide = (ROOT / "docs/UPGRADE_2_0.md").read_text(encoding="utf-8")
    decided, rest = guide.split("## Waiting for a replacement")
    waiting, open_ = rest.split("## Not decided for 2.0.0")
    assert {r["id"] for r in ROWS if r["announced"] in ("upgrade_check", "needs_replacement")} == set(upgrade_check._RULES)
    for row in ROWS:
        name = "`%s`" % row["id"]
        if row["announced"] == "upgrade_check":
            assert "- %s: %s" % (name, row["change"]) in log, name
            assert name in decided and row["change"].replace("|", "\\|") in decided, name
            assert not row["replacement"].startswith("Planned"), name
        elif row["announced"] == "needs_replacement":
            assert "- %s: %s" % (name, row["item"]) in waiting and name not in decided, name
        elif row["announced"] == "needs_another_way":
            assert "- %s: %s" % (name, row["item"]) in open_ and name not in decided, name
        elif row["announced"] == "runtime_warning":
            assert row["warn_in"] and row["replacement"] and row["notice"], name
            assert name in decided, name
        elif row["announced"] == "runtime_notice":
            old = row["id"].removeprefix("operator_name_")
            route = routes()[old]
            assert route.future and route.keep == row["replacement"] and route.steps[0].since == row["warn_in"]
        else:
            assert row["announced"] == "additive" and row["warn_in"] is None, name
    assert {r["id"] for r in ROWS if r["announced"] == "runtime_notice"} == {
        f"operator_name_{old}" for old, route in routes().items() if route.future
    }


def _listed(text, title):
    """The ids under one heading of the unchecked rows, and the number the heading gives / 見出しの下の id と件数。"""
    rows = text.split(title + " (")[1].splitlines()
    ids = []
    for line in rows[1:]:
        if not line.startswith("  "):
            break
        ids.append(line.split()[0])
    return int(rows[0].split(")")[0]), ids


def test_the_command_and_the_guide_list_the_same_undecided_changes(tmp_path, capsys):
    script = tmp_path / "one.py"
    script.write_text("import fullseye as fs\nout = fs.run_pipeline(img, ['gaussian', 'otsu'])\n", encoding="utf-8")
    assert upgrade_check._cli([str(script)]) == 3
    text = capsys.readouterr().out
    guide = (ROOT / "docs/UPGRADE_2_0.md").read_text(encoding="utf-8").split("## Not decided for 2.0.0")[1]
    count, ids = _listed(text, "Not decided, so not part of 2.0.0")
    assert count == len(ids) >= 30 and set(ids) == set(re.findall(r"^- `(\w+)`:", guide, re.M))
    count, ids = _listed(text, "Additions, which change no existing use")
    assert count == len(ids) and set(ids) == {r["id"] for r in ROWS if r["announced"] == "additive"}
    # one ordinary call asks for nothing, because these two are not part of 2.0.0 / 普通の 1 行で見直しを求めない
    assert "Look here" not in text
    later = text.split("Not part of 2.0.0. Nothing to change here now:")[1].split("No migration findings")[0]
    assert "[d1_chain_declarations]" in later and "[output_range]" in later


def test_the_guide_explains_how_the_command_ends():
    guide = (ROOT / "docs/UPGRADE_2_0.md").read_text(encoding="utf-8")
    assert "ends with 1 when it finds something, 0 when" in guide and "見つけた時が 1、" in guide
