"""Two large arrays for one op in the worker process: each has to arrive as itself (they shared one file, the last one won)."""
import numpy as np

import fullseye as fs
from fullseye.mcp import opworker, server
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.handles import HandleStore


def test_every_large_array_has_its_own_file(tmp_path):
    side = int(np.sqrt(opworker.INLINE_ARRAY_BYTES / 8)) + 10
    values, counter = [np.full((side, side), float(k)) for k in range(3)], [0, 0]
    trees = [opworker.encode_tree(v, str(tmp_path), 0, counter) for v in values]
    assert len({t["file"] for t in trees}) == 3
    assert [opworker.decode_tree(t, str(tmp_path)).max() for t in trees] == [0, 1, 2]


def test_two_large_label_images_through_the_pipeline():
    a, b = np.zeros((2, 600, 600), np.int32)
    a[5:20, 5:20], b[30:50, 30:50], b[5:20, 30:50] = 1, 1, 2
    store = HandleStore()
    ha, hb = (store.put(x, sort="labels2d", provenance=[])["handle"] for x in (a, b))
    r = server.call_tool("fullseye_pipeline", {"handle": ha, "stages": [
        {"op": "seg_object_counts_match", "inputs": ["have:labels2d", hb]}]}, Catalog.load(), store)
    assert not r.get("isError"), r["content"][0]["text"]
    assert fs.ledger.seg_object_counts_match(a, b)["matched"] == 0
    assert "matched = 0" in r["content"][0]["text"]                    # said 2 of 2: b was compared with itself
