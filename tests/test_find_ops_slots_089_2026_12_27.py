"""R087 FIND-OPS-SLOTS: fullseye_find_ops keeps recipe slots only for recipes it found.

limit counts operators and recipes together, and up to two slots went to recipes. A question with no
recipe still lost those slots, so limit=5 returned three operators and nothing else.
"""
import tempfile

import pytest

from fullseye.mcp import server as S
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.handles import HandleStore
from fullseye.recipesearch import find_recipes


@pytest.fixture(scope="module")
def call():
    cat = Catalog.load()
    store = HandleStore(thumb_dir=tempfile.mkdtemp(prefix="slots-"))
    return lambda q, limit: S.call_tool("fullseye_find_ops", {"query": q, "limit": limit}, cat, store)["structuredContent"]


def test_a_question_without_recipes_gets_every_slot_for_operators(call):
    q = "zernike polynomials"
    assert find_recipes(q, limit=2, runner="mcp") == []
    r = call(q, 5)
    assert r["recipes"] == [] and len(r["ops"]) == 5


def test_found_recipes_still_take_their_slots(call):
    q = "median_image"
    found = len(find_recipes(q, limit=2, runner="mcp"))
    r = call(q, 5)
    assert len(r["recipes"]) == found and len(r["ops"]) == 5 - found


@pytest.mark.parametrize("q", ["zernike polynomials", "lens drawing", "median_image"])
def test_a_larger_limit_never_returns_fewer_operators(call, q):
    counts = [len(call(q, limit)["ops"]) for limit in range(1, 9)]
    assert counts == sorted(counts)
