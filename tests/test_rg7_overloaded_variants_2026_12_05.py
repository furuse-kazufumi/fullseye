"""Regression gates for typed variants sharing one public operator name."""

import json
from collections import Counter
from pathlib import Path

from fullseye._name_upgrades import canonical
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.server import validate_pipeline
from fullseye.opsearch import op_cards, search_ops


ROOT = Path(__file__).resolve().parents[1]
OVERLOADED_MIN_NAMES = 6  # 改名で減らすなら、公開版の変更理由をこの注記と一緒に更新する。
OVERLOADED_MIN_ROWS = 12  # Keep the lower bound so a collapsed generated table fails closed.


def _load(name):
    return json.loads((ROOT / "fullseye" / "data" / name).read_text(encoding="utf-8"))


def _key(row):
    return row["name"], row.get("in_sort"), row.get("out_sort")


def test_generated_variant_facets_and_catalog_keep_the_same_types():
    """All three generated facets and Catalog must describe every typed row."""
    search = _load("OP_SEARCH.json")["ops"]
    cards = _load("OP_CARDS.json")["ops"]
    probes = _load("OP_PROBE.json")["ops"]
    card_counts = Counter(row["name"] for row in cards)
    overloaded = {name for name, count in card_counts.items() if count > 1}
    assert len(overloaded) >= OVERLOADED_MIN_NAMES
    assert sum(card_counts[name] for name in overloaded) >= OVERLOADED_MIN_ROWS

    search_keys = {_key({"name": row["n"], "in_sort": row.get("i"), "out_sort": row.get("o")})
                   for row in search}
    card_keys = {_key(row) for row in cards}
    probe_keys = {_key(row) for row in probes}
    assert card_keys <= search_keys
    assert card_keys <= probe_keys

    catalog = Catalog.load()
    for name, in_sort, out_sort in sorted(card_keys):
        entry = catalog.entries[name]
        assert (in_sort, out_sort) in {(v.in_sort, v.out_sort) for v in entry.variants}
        shown = {name, canonical(name)}      # 2-D の旧名は統合先の名前で出る
        row = next(row for row in catalog.search(name, in_sort=in_sort, out_sort=out_sort, limit=50)["ops"]
                   if row["name"] in shown)
        assert (row["in_sort"], row["out_sort"]) == (in_sort, out_sort)


def test_search_probe_card_and_next_call_use_the_requested_variant():
    """A typed search row never receives another variant's probe or call."""
    catalog = Catalog.load()
    for name, input_sort in (("lowpass", "signal"), ("fill_holes", "depth"),
                             ("gaussians_to_voxel", "gaussians")):
        hit = next(row for row in search_ops(name, k=20, in_sort=input_sort)["ops"]
                   if row["name"] == name)
        card = next(row for row in op_cards([name], budget_tokens=1000)["cards"]
                    if row["in_sort"] == input_sort)
        assert hit["in_sort"] == input_sort
        assert hit["probe"]["in_sort"] == input_sort
        assert card["in_sort"] == input_sort
        assert card["inputs"] == [input_sort]
        assert input_sort in hit["next_call"]
        assert name in catalog.search(name, in_sort=input_sort, limit=50)["ops"][0]["name"]

        checked = validate_pipeline([{"op": name}], input_sort, catalog)
        assert checked["valid"] is False
        assert all(error["reason"] != "sort_mismatch" for error in checked["errors"])
        assert checked["errors"][0]["reason"] == "no_executable_variant"
        assert {variant["in_sort"] for variant in checked["errors"][0]["variants"]} >= {input_sort}


def test_ambiguous_name_requests_explain_the_available_variants():
    """Name-only catalog help is explicit when more than one typed variant exists."""
    catalog = Catalog.load()
    help_result = catalog.help("lowpass")
    assert help_result["found"] is False
    assert help_result["reason"] == "型を指定しないと版を選べない"
    assert {(row["in_sort"], row["out_sort"]) for row in help_result["variants"]} >= {
        ("image", "image"), ("signal", "signal")
    }
    cards = op_cards(["lowpass"], budget_tokens=1000)["cards"]
    assert {(row["in_sort"], row["out_sort"]) for row in cards} >= {
        ("image", "image"), ("signal", "signal")
    }
