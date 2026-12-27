"""Practical series 1 (examples/practical/count_and_sort.py): the known answer, and the same answer from every way in."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples" / "practical"))
import count_and_sort as c

RULE = "circularity > 0.9"


@pytest.fixture(scope="module")
def job(tmp_path_factory):
    folder = tmp_path_factory.mktemp("count")
    assert c.main(["--out", str(folder), "--accept", RULE]) == 0
    return folder, c.sample()[1]


def test_the_known_answer(job):
    folder, truth = job
    r = c.run(folder / "sample.png", accept=RULE)
    assert (r["count"], r["bad"], r["cut"], r["unclear"]) == (truth["count"], truth["broken"], truth["cut"], 0)
    for n, word in r["verdict"].items():                              # each object is one drawn tablet, and the broken ones are the bad ones
        under = truth["labels"][r["labels"] == n]
        tablet = np.bincount(under[under > 0]).argmax()
        assert (under == tablet).mean() > 0.97
        assert (word == "bad") == (tablet in (4, 13, 21))
        assert (r["labels"] == n).sum() == pytest.approx((truth["labels"] == tablet).sum(), rel=0.08)


def test_the_files_say_the_same(job):
    folder, truth = job
    assert len((folder / "table.csv").read_text("utf-8-sig").splitlines()) == 1 + truth["count"]
    page = (folder / "report.html").read_text("utf-8")
    assert "<b>%d</b>" % truth["count"] in page and "src='http" not in page
    openpyxl = pytest.importorskip("openpyxl")
    cells = [row for row in openpyxl.load_workbook(folder / "report.xlsx").active.iter_rows(values_only=True)]
    assert truth["count"] in [x for row in cells for x in row]


def test_an_ai_gets_the_same_regions(job):
    from fullseye.mcp import server
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    folder, _ = job
    store, catalog = HandleStore(roots=[str(folder)]), Catalog.load()
    stages = json.loads((folder / "pipeline.json").read_text("utf-8"))["stages"]
    handle = server.call_tool("fullseye_load_image", {"path": "sample.png"}, catalog, store)["structuredContent"]["handle"]
    ends = ["stage:%d" % (len(stages) - 1), "stage:%d" % len(stages)]
    answer = server.call_tool("fullseye_pipeline", {"handle": handle, "stages": stages, "outputs": ends}, catalog, store)
    assert not answer.get("isError"), answer["content"][0]["text"]
    ours = c.run(folder / "sample.png", accept=RULE)["results"][-2:]
    for end, mine in zip(answer["structuredContent"]["outputs"], ours):
        theirs = next(x for x in store.get(end["handle"]) if isinstance(x, dict) and "chosen" in x)
        assert np.array_equal(theirs["regions"], mine["regions"]) and np.array_equal(theirs["labels"], mine["labels"])


def test_settings_can_be_fixed_and_say_so(job):
    folder, _ = job
    r = c.run(folder / "sample.png", min_area=1800)
    assert r["count"] == 21 and [d["given"] for d in r["decided"] if d["name"] == "min_area"] == [True]
    dark = c.run(1 - c.sample()[0], accept=RULE)
    assert dark["values"]["objects"] == "dark" and dark["count"] == 24
    with pytest.raises(ValueError, match="unknown setting"):
        c.run(folder / "sample.png", min_aera=3)


def test_an_empty_picture_is_refused():
    with pytest.raises(ValueError):
        c.run(np.full((80, 90), 0.5))
