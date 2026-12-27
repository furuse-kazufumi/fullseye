"""Practical series 1 (fullseye/practical/count.py): the known answer, the same answer from every way in, and no silent mistake on a bad photo."""
import json

import numpy as np
import pytest

from fullseye.practical import count as c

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
        assert (under == tablet).mean() > 0.95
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
    outputs = answer["structuredContent"]["outputs"]
    assert len(ours) == len(outputs) == 2
    for end, mine in zip(outputs, ours):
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


def test_a_place_can_be_the_rule(job):
    folder, _ = job
    r = c.run(folder / "sample.png", frame=(40, 30, 300, 250))        # x, y, width, height
    share = {n: (r["labels"][30:280, 40:340] == n).sum() / (r["labels"] == n).sum() for n in r["verdict"]}
    verdict = r["verdict"]
    assert len(verdict) >= 2 and {"good", "bad"} <= set(verdict.values())
    for n, word in verdict.items():
        assert word == "cut" or (word == "good") == (share[n] >= 0.5)


def test_the_command_of_the_package(tmp_path, capsys, monkeypatch):
    import sys

    import imgevolve
    monkeypatch.setattr(sys, "argv", ["fullseye", "count", "--out", str(tmp_path), "--accept", RULE])
    assert not imgevolve._main()
    assert "24" in capsys.readouterr().out and (tmp_path / "report.html").exists()


# --- bad photos: the right count, a refusal, or a warning; never a wrong count without a word ---

def discs(radius=16., gap=3.2, rows=4, cols=6, blur=0.7, noise=0.01, step=0.45, touch=0.0):
    rng = np.random.default_rng(2)
    pitch = gap * radius
    y, x = np.mgrid[:int(pitch * (rows + 1)), :int(pitch * (cols + 1))].astype(float)
    picture = np.zeros(y.shape)
    for i in range(rows):
        for j in range(cols):
            middle = pitch * (j + 1) + (touch if j % 2 else 0.0)
            picture = np.maximum(picture, np.clip(radius + 0.5 - np.hypot(y - pitch * (i + 1), x - middle), 0, 1))
    from scipy import ndimage
    return np.clip(ndimage.gaussian_filter(0.25 + step * picture, blur) + rng.normal(0, noise, y.shape), 0, 1)


def shadow(p):
    p = p.copy()
    p[:, 120:210] *= 0.25
    return p


def glare(p):
    y, x = np.mgrid[:p.shape[0], :p.shape[1]]
    return np.clip(p + 0.8 * np.exp(-((y - 120) ** 2 + (x - 180) ** 2) / 5000.0), 0, 1)


BAD = {"out of focus": lambda: discs(blur=11.0), "hardly any contrast": lambda: discs(step=0.03, noise=0.03),
       "a hard shadow": lambda: shadow(discs()), "glare": lambda: glare(discs()), "far too small": lambda: discs(radius=1.5),
       "lying on each other": lambda: discs(touch=0.9 * 16 - 3.2 * 16)}


@pytest.mark.parametrize("name", BAD)
def test_a_bad_photo_is_not_counted_wrongly_in_silence(name):
    r = c.run(BAD[name]())
    said = {w["code"] for w in r["warnings"]} - {"cut"}
    assert said, (name, r["count"])


def test_a_good_photo_has_no_warning():
    r = c.run(discs())
    assert r["count"] == 24 and not r["warnings"]


def test_paper_with_noise_only_is_refused():
    with pytest.raises(ValueError, match="no object"):
        c.run(np.clip(0.6 + np.random.default_rng(1).normal(0, 0.03, (200, 260)), 0, 1))


def test_a_waist_that_was_cut_is_told():
    y, x = np.mgrid[:200, :300].astype(float)
    clover = np.max([np.hypot(y - 100, x - q) < 34 for q in (90, 145, 200)], axis=0)
    r = c.run(0.2 + 0.5 * clover)
    assert r["count"] == 1 or "crowded" in {w["code"] for w in r["warnings"]} or "touching" in {w["code"] for w in r["warnings"]}


def test_a_large_photo_gives_the_same_answer():
    picture = c.sample()[0]
    k = 4
    large = np.kron(picture, np.ones((k, k) + (1,) * (picture.ndim - 2)))
    small, big = c.run(picture, accept=RULE), c.run(large, accept=RULE)
    assert big["count"] == small["count"] == 24
    assert sum(big["table"]["area"]) == pytest.approx(k * k * sum(small["table"]["area"]), rel=0.03)


def test_the_shadows_beside_bright_parts_are_not_the_parts():
    y, x = np.mgrid[:240, :330].astype(float)
    photo = 0.38 + 0.05 * (x / 330) - 0.05 * (y / 240)
    for i in range(3):
        for j in range(4):
            away = np.hypot(y - 55 - 65 * i, x - 55 - 72 * j)
            shade = np.hypot(y - 62 - 65 * i, x - 60 - 72 * j)
            photo = np.where(shade < 24, 0.14, photo)
            photo = np.where(away < 22, 0.85, photo)
    r = c.run(np.clip(photo + np.random.default_rng(4).normal(0, 0.01, photo.shape), 0, 1))
    assert r["values"]["objects"] == "bright" and r["count"] == 12


def links(gap):
    """Six parts of one kind, two lobes and a bar each; the first two are ``gap`` px apart (below 0 = they touch)."""
    y, x = np.mgrid[:230, :300].astype(float)
    photo = np.full(y.shape, 0.25)
    for n in range(6):
        row, col = 45 + 65 * (n // 2), 60 + (n % 2) * (92 + gap if n < 2 else 130)
        lobes = np.minimum(np.hypot(y - row, x - col + 26), np.hypot(y - row, x - col - 26)) < 20
        photo[lobes | ((abs(y - row) < 8) & (abs(x - col) < 26))] = 0.7
    return photo


def test_one_shown_object_keeps_parts_with_a_waist_whole():
    shown = (10, 20, 100, 50)
    r = c.run(links(20), one=shown)
    assert r["count"] == 6 and [w["code"] for w in r["warnings"]] in ([], ["not_judged"])      # six of one size: no outlier can be told
    joined = c.run(links(-6), one=shown)                              # a contact as thick as the waist cannot be cut: it must be named
    assert joined["count"] == 6 or [w["code"] for w in joined["warnings"] if w["code"] != "not_judged"] == ["unlike"]
    with pytest.raises(ValueError, match="no object"):
        c.run(links(20), one=(120, 5, 10, 5))


def test_parts_of_mixed_sizes_get_one_plain_warning():
    y, x = np.mgrid[:260, :360].astype(float)
    photo = np.full(y.shape, 0.2)
    photo[(abs(y - 70) < 45) & (abs(x - 90) < 70)] = 0.7
    photo[np.hypot(y - 70, x - 260) < 22] = 0.7
    photo[(abs(y - 190) < 12) & (abs(x - 110) < 80)] = 0.7
    photo[np.hypot(y - 190, x - 290) < 40] = 0.7
    r = c.run(photo)
    assert r["count"] == 4 and [w["code"] for w in r["warnings"]] == ["mixed", "not_judged"]      # the count, and the verdict


@pytest.mark.parametrize("blur", [0.7, 2.0, 4.0])
def test_a_blurred_edge_is_not_added_to_the_object(blur):
    r = c.run(discs(radius=20.0, blur=blur))
    assert np.median(r["table"]["area"]) == pytest.approx(np.pi * 20.0 ** 2, rel=0.06)
