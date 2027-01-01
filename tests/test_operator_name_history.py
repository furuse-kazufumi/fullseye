# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""統合図、履歴、発見経路の契約。 / Check the merge diagram, history and discovery routes."""
from datetime import date
import json
from pathlib import Path
import re
import subprocess

import numpy as np
import pytest

import fullseye as fs

ROOT = Path(__file__).resolve().parents[1]
TABLE = Path("fullseye/data/OP_NAME_UPGRADES.json")
HISTORY = TABLE.with_name("OP_NAME_UPGRADE_HISTORY.json")
VERSION = r"[0-9]+\.[0-9]+\.[0-9]+"
OTSU_ALIASES = ("auto_threshold", "bin_threshold", "binary_threshold")


def _json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_mermaid_file_help_and_name_table_agree():
    from fullseye._name_upgrades import source_name
    from ops import REGISTRY

    registered = {op.name for op in REGISTRY}
    diagram = (ROOT / "docs/op_names_merge.mmd").read_text(encoding="utf-8")
    page = (ROOT / "docs/OPERATOR_NAME_UPGRADES.md").read_text(encoding="utf-8")
    assert re.findall(r"```mermaid\n(.*?)```", page, re.DOTALL) == [diagram]
    header, *body = diagram.splitlines()
    assert header == "flowchart LR"
    groups = {}
    for line in body:
        if match := re.fullmatch(r"    %% (" + VERSION + r")", line):
            version = match[1]
            assert version not in groups
            groups[version] = []
        else:
            match = re.fullmatch(r"    ([a-z][a-z_0-9]*) --> ([a-z][a-z_0-9]*)", line)
            assert match and groups
            old, keep = match.groups()
            assert old != keep and source_name(keep) in registered
            groups[version].append((old, keep))
    assert groups and all(pairs and pairs == sorted(pairs) for pairs in groups.values())
    assert list(groups) == sorted(groups, key=lambda v: tuple(map(int, v.split("."))))
    expected = [(row["since"], row["old"], row["keep"]) for row in _json(TABLE)
                if row["status"] == "approved" and row["same_answer"] and not row.get("future")]
    assert sorted((v, old, keep) for v, pairs in groups.items() for old, keep in pairs) == sorted(expected)


def test_history_covers_each_pair():
    latest = {}
    decisions, table = _json(HISTORY), _json(TABLE)
    assert decisions and table
    for row in decisions:
        assert set(row) == {"version", "date", "event", "old", "keep", "reason", "evidence"}
        assert re.fullmatch(VERSION, row["version"])
        assert date.fromisoformat(row["date"]).isoformat() == row["date"]
        assert row["event"] in {"merged", "kept apart", "split again", "renamed"}
        assert row["old"] and row["keep"] and row["old"] != row["keep"]
        assert row["reason"].strip() and row["reason"].splitlines() == [row["reason"]]
        e = row["evidence"]
        assert set(e) == {"probes", "differences", "commit"}
        assert 0 <= e["differences"] <= e["probes"] and e["probes"] > 0
        assert re.fullmatch(r"[a-f0-9]{40}", e["commit"])
        latest[row["old"], row["keep"]] = row
    for row in table:
        if row["keep"] is None:
            continue
        decision = latest[row["old"], row["keep"]]
        if row["status"] == "approved" and row["same_answer"]:
            assert decision["event"] in {"merged", "renamed"}
            assert decision["evidence"]["differences"] == 0
            assert decision["version"] == row["since"]
        else:
            assert decision["event"] in {"kept apart", "split again"}


def test_history_is_append_only_since_latest_release_with_a_table():
    tags = subprocess.check_output(
        ["git", "tag", "--list", "v[0-9]*", "--sort=-version:refname"], cwd=ROOT, text=True).splitlines()
    history = _json(HISTORY)
    for tag in tags:
        if not re.fullmatch("v" + VERSION, tag):
            continue
        previous = subprocess.run(
            ["git", "show", f"{tag}:{HISTORY.as_posix()}"], cwd=ROOT, capture_output=True, check=False)
        if previous.returncode == 0:
            published = json.loads(previous.stdout)
            assert published, tag
            assert history[:len(published)] == published, f"Operator-name history was edited since {tag}"
            break


@pytest.mark.parametrize("old", OTSU_ALIASES)
def test_otsu_legacy_names_use_exact_batch_entry(old):
    import accel
    import ops

    x = np.array([[-.7, -.7, .2, .3], [-.7, .4, .4, .4]])
    # 量子化された入力と誤って同じと見なさない。 / Cover a narrow range lost by float32 conversion.
    narrow = .5 + x * np.spacing(.5) * 8
    pictures = [x, narrow]
    actual = accel.run_batch(old, pictures)
    resident = accel.run_pipeline([(old, .5, .4)], pictures)
    assert len(pictures) > 0
    for picture, batch, pipeline in zip(pictures, actual, resident, strict=True):
        single = fs.apply(picture, old, device="cpu", fast=False, on_error="raise")
        assert batch.dtype == pipeline.dtype == single.dtype == np.float64
        assert batch.shape == pipeline.shape == single.shape == picture.shape
        assert batch.tobytes() == pipeline.tobytes() == single.tobytes()
    np.testing.assert_array_equal(actual[0], [[0, 0, 1, 1], [0, 1, 1, 1]])
    np.testing.assert_array_equal(actual[1], actual[0])
    assert ops.RT[old].__wrapped__ is ops.RT["otsu"].__wrapped__
    invalid = np.full_like(x, np.nan)
    with pytest.raises(ValueError, match=r"^otsu: no finite pixel"):
        fs.apply(invalid, old, allow_nonfinite=True, on_error="raise")
    with pytest.raises(ValueError, match=rf"op '{old}': empty input"):
        fs.apply(x[:0], old, on_error="raise")


def test_legacy_name_discovery_and_kept_name_help(tmp_path, monkeypatch, capsys):
    import imgevolve
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.server import call_tool
    from studio import op_help_html

    catalog = Catalog.load()
    store = HandleStore(roots=[str(tmp_path)], thumb_dir=str(tmp_path / "thumbs"))
    help_row = catalog.help("otsu")
    studio_help = op_help_html("otsu")
    for old in OTSU_ALIASES:
        hit = fs.op_find(old, limit=1)[0]
        assert hit["op"] == "otsu" and "same answer: yes" in hit["alias_note"]
        reply = call_tool("fullseye_find_ops", {"query": old, "limit": 1}, catalog, store)
        assert not reply["isError"]
        hit = reply["structuredContent"]["ops"][0]
        assert hit["name"] == "otsu" and "same answer: yes" in hit["alias_note"]
        assert "same answer: yes" in reply["content"][0]["text"]
        assert f"Merged here: {old} (since 1.4.5)." in help_row["name_upgrades"]
        assert f"Merged here: {old} (since 1.4.5)." in studio_help
    monkeypatch.setattr("sys.argv", ["fullseye", "has", "otsu", "--history"])
    assert imgevolve.main() == 0
    output = capsys.readouterr().out
    for old in OTSU_ALIASES:
        assert f"| merged | {old} → otsu |" in output
    assert "gray_dilation" not in output
