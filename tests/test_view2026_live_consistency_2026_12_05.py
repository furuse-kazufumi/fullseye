"""ViEW2026 の現在値と CL1 の所属境界を検査する。

The live pages follow current measurements while the CL1 collection boundary
continues to keep post-presentation PoCs in the separate ledger.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys_path = str(ROOT / "tools")
sys.path.insert(0, sys_path)
from poc_collection import POST_DATA, VIEW_DATA, load, validate_split  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "gen_view2026_pages_live_consistency", ROOT / "tools" / "gen_view2026_pages.py")
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)


def test_paper_exhibits_are_reachable_from_every_view_page() -> None:
    """Every exhibit in the pre-CL1 paper-facing ledger remains reachable."""
    data = G.load()
    paper_ids = [row["id"] for row in data["exhibits"]]
    assert paper_ids
    for lang in data["langs"]:
        pages = G.build(data, lang) + "\n" + G.build_more(data, lang)
        for exhibit_id in paper_ids:
            assert 'id="%s"' % G._anchor(exhibit_id) in pages, (lang, exhibit_id)


def test_post_presentation_pocs_stay_out_of_the_view_ledger() -> None:
    """CL1 ownership keeps every post-presentation PoC out of ViEW pages."""
    view = load(VIEW_DATA)
    post = load(POST_DATA)
    assert validate_split(view, post, ROOT) == []
    view_ids = set(view["frozen_ids"]) | {row["id"] for row in view["exhibits"]}
    post_ids = {row["id"] for row in post["exhibits"]}
    assert not view_ids & post_ids
    for lang in ("ja", "en", "zh", "tw", "ko", "de"):
        page = G.build(view, lang) + G.build_more(view, lang)
        assert not any(pid in page for pid in post_ids)


def test_live_counts_and_generated_pages_match_current_inputs() -> None:
    """Page counts and the C API count come from this checkout's live inputs."""
    data = G.load()
    public = G.public_data(data)
    main_ids = {row["id"] for row in public["exhibits"] if row.get("tier") in G.MAIN_TIERS}
    more_rows = [row for row in public["all"] if row["id"] not in main_ids]
    n_poc, n_other = G.counts({"all": more_rows})
    assert G.c_api_callable_count() == json.loads(
        G.C_API_OPS_PATH.read_text(encoding="utf-8"))["n_callable"]
    for lang in data["langs"]:
        page = G.build(data, lang)
        more = G.build_more(data, lang)
        assert page == G.page_path(lang).read_text(encoding="utf-8"), lang
        assert more == G.more_page_path(lang).read_text(encoding="utf-8"), lang
        assert data["ui"]["caps_intro"][lang].format(n=len(G.capabilities())) in more
        assert data["ui"]["all_count"][lang].format(n=n_poc, m=n_other) in more
        assert data["ui"]["c_api_preview"][lang].replace(
            "{n_c_api}", str(G.c_api_callable_count())) in page


def test_post_presentation_entrance_is_localized_in_six_languages() -> None:
    """The six-language entrance points at the generated PoC case collection."""
    data = G.load()
    for lang in G.POST_POC_LINK_LANGS:
        page = G.build(data, lang)
        assert G.POST_POC_LINK_TEXT[lang] in page
        assert ("../pocs/" if lang == "ja" else "../../pocs/en/") in page
