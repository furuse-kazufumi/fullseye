# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Only announced changes are candidates for 2.0.0 / 前もって知らせた変更だけを 2.0.0 の候補に残す."""
from __future__ import annotations

import json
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
        elif row["announced"] == "runtime_notice":
            old = row["id"].removeprefix("operator_name_")
            route = routes()[old]
            assert route.future and route.keep == row["replacement"] and route.steps[0].since == row["warn_in"]
        else:
            assert row["announced"] == "additive" and row["warn_in"] is None, name
    assert {r["id"] for r in ROWS if r["announced"] == "runtime_notice"} == {
        f"operator_name_{old}" for old, route in routes().items() if route.future
    }
