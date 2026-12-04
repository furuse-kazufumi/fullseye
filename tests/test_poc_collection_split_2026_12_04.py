"""ViEW2026 の凍結名簿と、後続 PoC 台帳の境界を検査する。"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
import sys

sys.path.insert(0, str(ROOT / "tools"))
from poc_collection import (  # noqa: E402
    POST_DATA,
    VIEW_DATA,
    load,
    validate_split,
    validate_view_roster,
    view_poc_ids,
)
from poc_collection_pages import render_post_view_page  # noqa: E402


def _data():
    return load(VIEW_DATA), load(POST_DATA)


def test_every_source_poc_is_in_exactly_one_collection_ledger():
    view, post = _data()
    assert validate_split(view, post, ROOT) == []


def test_view_roster_is_ordered_and_rejects_an_added_poc():
    view, _post = _data()
    assert view["frozen_ids"] == [row["id"] for row in view["all"]]
    broken = copy.deepcopy(view)
    broken["all"].append({"id": "poc_not_in_the_frozen_roster"})
    assert validate_view_roster(broken)
    broken = copy.deepcopy(view)
    broken["exhibits"].append({"id": "poc_not_in_the_frozen_roster"})
    assert validate_view_roster(broken)


def test_post_view_ledger_cannot_overlap_view_roster():
    view, post = _data()
    broken = copy.deepcopy(post)
    pid = next(iter(view_poc_ids(view)))
    broken["exhibits"] = [{
        "id": pid,
        "added": "2026-12-04",
        "category": "test",
        "title": {"ja": "試験", "en": "Test"},
        "summary": {"ja": "試験", "en": "Test"},
    }]
    messages = validate_split(view, broken, ROOT)
    assert len(messages) > 0
    assert any("both collection ledgers" in message for message in messages)


def test_post_view_page_uses_the_shared_renderer_and_has_both_languages():
    _view, post = _data()
    assert post["langs"]                                                   # 空なら下の for は何も確かめない
    for lang in post["langs"]:
        page = render_post_view_page(post, lang, depth=0 if lang == "ja" else 1)
        assert page.startswith("---\n")
        assert post["title"][lang] in page
        assert post["empty"][lang] in page


def test_view_generated_sidecars_have_no_post_view_ids():
    view, post = _data()
    frozen = set(view["frozen_ids"]) | {row["id"] for row in view["exhibits"]}
    post_ids = {row["id"] for row in post["exhibits"]}
    assert not frozen & post_ids

    story = json.loads((ROOT / "docs/view2026/story_gifs.json").read_text(encoding="utf-8"))
    assert set(story["entries"]) <= frozen

    all_thumb_ids = {p.stem for p in (ROOT / "docs/view2026/thumbs/all").glob("*.jpg")}
    assert all_thumb_ids <= {row["id"] for row in view["all"]}

    ask_ids = set()
    for path in (ROOT / "docs/view2026/ask").glob("*.txt"):
        if path.stem.endswith((".ja", ".en")):
            ask_ids.add(path.name.rsplit(".", 2)[0])
    assert ask_ids <= frozen | {"capabilities"}

    view_pages = list((ROOT / "docs/view2026").glob("**/*.md"))
    assert view_pages
    leaks = [(pid, path) for path in view_pages for pid in post_ids
             if pid in path.read_text(encoding="utf-8")]
    assert not leaks, leaks


@pytest.mark.parametrize("lang,relative", [("ja", "docs/pocs/index.md"), ("en", "docs/pocs/en/index.md")])
def test_post_view_pages_are_generated_and_current(lang, relative):
    import gen_poc_pages

    assert gen_poc_pages.main(["--check"]) == 0
    page = (ROOT / relative).read_text(encoding="utf-8")
    assert page.startswith("---\n")
    assert "lang: %s" % lang in page
