# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0.
"""PoC collection ownership and split checks.

このモジュールは ViEW2026 の凍結名簿と、その後の PoC 台帳の境界だけを扱う。
It deliberately does not decide which collection owns a future exhibit by date: the
committed ViEW roster is historical, and every other ``examples/poc_*.py`` belongs in
the post-ViEW ledger.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VIEW_DATA = ROOT / "docs" / "view2026" / "exhibits.json"
POST_DATA = ROOT / "docs" / "pocs" / "exhibits.json"
_ID = re.compile(r"poc_[a-z0-9_]+\Z")
_ADDED = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
_LANGS = ("ja", "en")


def load(path: Path) -> dict:
    """Read one collection ledger as UTF-8 JSON."""
    return json.loads(path.read_text(encoding="utf-8"))


def view_roster(data: dict) -> tuple[str, ...]:
    """Return the immutable ordered ViEW roster, rejecting drift from ``all``."""
    frozen = data.get("frozen_ids")
    if not isinstance(frozen, list) or not frozen or any(not isinstance(x, str) for x in frozen):
        raise ValueError("docs/view2026/exhibits.json: frozen_ids must be a non-empty list")
    all_ids = [row.get("id") for row in data.get("all", [])]
    if frozen != all_ids:
        raise ValueError("docs/view2026/exhibits.json: frozen_ids and all differ")
    if len(frozen) != len(set(frozen)):
        raise ValueError("docs/view2026/exhibits.json: frozen_ids contains duplicates")
    return tuple(frozen)


def view_poc_ids(data: dict) -> set[str]:
    """Return PoC ids in the frozen ViEW roster."""
    return {x for x in view_roster(data) if x.startswith("poc_")}


def post_poc_ids(data: dict) -> set[str]:
    """Return ids in the post-ViEW ledger after checking its row shape."""
    rows = data.get("exhibits")
    if not isinstance(rows, list):
        raise ValueError("docs/pocs/exhibits.json: exhibits must be a list")
    ids = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise ValueError("docs/pocs/exhibits.json: every exhibit needs an id")
        pid = row["id"]
        if not _ID.fullmatch(pid):
            raise ValueError("docs/pocs/exhibits.json: invalid PoC id: %s" % pid)
        for field in ("title", "summary"):
            value = row.get(field)
            if not isinstance(value, dict) or any(not str(value.get(lang, "")).strip() for lang in _LANGS):
                raise ValueError("docs/pocs/exhibits.json: %s needs ja/en %s" % (pid, field))
        if not str(row.get("category", "")).strip():
            raise ValueError("docs/pocs/exhibits.json: %s needs category" % pid)
        added = row.get("added")
        if not isinstance(added, str) or not _ADDED.fullmatch(added):
            raise ValueError("docs/pocs/exhibits.json: %s needs added as YYYY-MM-DD" % pid)
        try:
            date.fromisoformat(added)
        except ValueError:
            raise ValueError("docs/pocs/exhibits.json: %s has invalid added date: %s" % (pid, added))
        media = row.get("media_path", "")
        if media:
            path = str(media).replace("\\", "/")
            if path.startswith("/") or ":" in path or ".." in Path(path).parts:
                raise ValueError("docs/pocs/exhibits.json: %s has an unsafe media_path" % pid)
            if not (ROOT / "docs" / path).is_file():
                raise ValueError("docs/pocs/exhibits.json: %s media_path does not exist: %s" % (pid, media))
        ids.append(pid)
    if len(ids) != len(set(ids)):
        raise ValueError("docs/pocs/exhibits.json: duplicate PoC id")
    return set(ids)


def post_exhibits(data: dict) -> list[dict]:
    """Return post-ViEW rows newest first, with a deterministic id tie-break.

    `added` is the ledger's display-order key.  The list page and the top-page
    cards share this order so a new case appears in the same place everywhere.
    `added` は台帳の表示順キーで、一覧とトップのタイルを同じ順序にする。
    """
    post_poc_ids(data)
    return sorted(data["exhibits"], key=lambda row: (row["added"], row["id"]), reverse=True)


def example_poc_ids(root: Path = ROOT) -> set[str]:
    """Return the measured source set: every ``examples/poc_*.py`` stem."""
    return {path.stem for path in (root / "examples").glob("poc_*.py")}


def validate_split(view: dict, post: dict, root: Path = ROOT) -> list[str]:
    """Check that every PoC belongs to exactly one collection ledger.

    The source files are the ground-truth inventory for this gate.  A missing row,
    duplicate ownership, or a non-PoC row in the post-ViEW ledger is an error; the
    function returns messages so generators can fail before writing any output.
    """
    bad: list[str] = []
    try:
        view_ids = view_poc_ids(view)
    except ValueError as exc:
        return [str(exc)]
    try:
        post_ids = post_poc_ids(post)
    except ValueError as exc:
        return [str(exc)]
    examples = example_poc_ids(root)
    overlap = sorted(view_ids & post_ids)
    missing = sorted(examples - view_ids - post_ids)
    unexpected = sorted((view_ids | post_ids) - examples)
    if overlap:
        bad.append("PoC is registered in both collection ledgers: %s" % ", ".join(overlap))
    if missing:
        bad.append("PoC has no collection ledger: %s" % ", ".join(missing))
    if unexpected:
        bad.append("collection ledger names no source PoC: %s" % ", ".join(unexpected))
    return bad


def validate_view_roster(data: dict) -> list[str]:
    """Fail closed when a ViEW page input is changed outside its frozen roster."""
    try:
        roster = set(view_roster(data))
    except ValueError as exc:
        return [str(exc)]
    listed = {row.get("id") for row in data.get("all", [])}
    listed.update(row.get("id") for row in data.get("exhibits", [])
                 if str(row.get("id", "")).startswith("poc_"))
    extra = sorted(listed - roster)
    return ["ViEW2026 all contains ids outside frozen_ids: %s" % ", ".join(extra)] if extra else []
