"""ViEW2026 の凍結スナップショットを、無関係な追加から守る。

The historical ViEW pages must stay byte-identical when live operator,
example, capability, or post-ViEW PoC inputs grow.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

_spec = importlib.util.spec_from_file_location(
    "gen_view2026_pages_frozen_counts", ROOT / "tools" / "gen_view2026_pages.py")
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)


def _page_artifacts(data: dict) -> dict[str, str]:
    """Render all ViEW pages and the generated capability note copies."""
    out = {}
    for lang in data["langs"]:
        out["index/" + lang] = G.build(data, lang)
        out["more/" + lang] = G.build_more(data, lang)
    out.update({str(path.relative_to(ROOT)): text for path, text in G.ask_notes(data).items()})
    return out


def test_snapshot_has_the_measured_frozen_values() -> None:
    """The ledger records the values measured from this checkout at freeze time."""
    data = G.load()
    frozen = G.frozen_counts(data)
    assert frozen["c_api_callable"] == 805
    assert frozen["capabilities"] == 101
    assert frozen["other_examples"] == 189
    assert (frozen["all_total"], frozen["all_poc"], frozen["all_other"]) == (317, 315, 2)
    assert (frozen["main"], frozen["more"]) == (30, 287)
    assert (frozen["more_poc"], frozen["more_other"]) == (285, 2)
    assert len(G.frozen_capability_ids(data)) == frozen["capabilities"]


def test_unrelated_live_inputs_do_not_change_view_pages(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """(a)--(d) alter live inputs while every ViEW artifact remains byte-identical."""
    data = G.load()
    baseline = _page_artifacts(data)

    # (a) One new callable in a copied C API ledger.
    c_api = json.loads(G.C_API_OPS_PATH.read_text(encoding="utf-8"))
    c_api["n_callable"] += 1
    c_api["ops"].append({"callable": 1})
    c_api_path = tmp_path / "C_API_OPS.json"
    c_api_path.write_text(json.dumps(c_api), encoding="utf-8")
    with monkeypatch.context() as m:
        m.setattr(G, "C_API_OPS_PATH", c_api_path)
        assert G.c_api_callable_count() == 806
        assert _page_artifacts(data) == baseline

    # (b) One non-PoC example in a copied examples directory.
    copied_root = tmp_path / "clone"
    shutil.copytree(ROOT / "examples", copied_root / "examples")
    (copied_root / "examples" / "cl3_freeze_probe.py").write_text("# probe\n", encoding="utf-8")
    with monkeypatch.context() as m:
        m.setattr(G, "ROOT", copied_root)
        assert G.other_example_count() == 190
    assert _page_artifacts(data) == baseline

    # (c) One new PoC in the post-ViEW ledger.  Its own pages and top tile change;
    # the historical ViEW pages do not read that ledger.
    from poc_collection import post_exhibits
    from poc_collection_pages import render_post_view_page
    import gen_docs_index_ops as top

    post = json.loads((ROOT / "docs/pocs/exhibits.json").read_text(encoding="utf-8"))
    row = {
        "id": "poc_cl3_freeze_probe",
        "added": "2026-12-04",
        "category": "review",
        "title": {"ja": "凍結試験", "en": "Freeze probe"},
        "summary": {"ja": "凍結試験の PoC", "en": "A freeze-test PoC"},
        "source_url": "https://example.test/freeze-probe",
    }
    changed_post = copy.deepcopy(post)
    changed_post["exhibits"].append(row)
    for lang, depth in (("ja", 0), ("en", 1)):
        page = render_post_view_page(changed_post, lang, depth=depth)
        assert page != render_post_view_page(post, lang, depth=depth)
        assert row["id"] in page
        assert row["category"] in page
        assert row["title"][lang] in page
        assert row["summary"][lang] in page
        assert row["source_url"] in page
    before_top = top.build_poc_cases("")
    with monkeypatch.context() as m:
        m.setattr(top, "_post_poc_rows", lambda: post_exhibits(changed_post))
        assert top.build_poc_cases("") != before_top
    assert _page_artifacts(data) == baseline

    # (d) One capability document in a copied capability directory.  The note
    # copies are included because they are generated ViEW sidecars too.
    cap_dir = tmp_path / "capabilities"
    shutil.copytree(ROOT / "docs/capabilities", cap_dir)
    probe = (cap_dir / "convert-between-representations.md").read_text(encoding="utf-8")
    probe = probe.replace("id: convert-between-representations", "id: cl3-freeze-probe", 1)
    probe = probe.replace("title: 画像を点・点群・体積・メッシュ・グラフへ渡して戻す",
                          "title: 凍結試験", 1)
    probe = probe.replace("title_en: Carry an image through points, point clouds, volumes, meshes and graphs — and back",
                          "title_en: Freeze probe", 1)
    (cap_dir / "cl3-freeze-probe.md").write_text(probe, encoding="utf-8")
    import gen_capabilities_index as cap_index

    with monkeypatch.context() as m:
        m.setattr(G, "CAP_DIR", cap_dir)
        m.setattr(cap_index, "SRC_DIR", str(cap_dir))
        assert len(G.capabilities()) == 102
        assert _page_artifacts(data) == baseline
