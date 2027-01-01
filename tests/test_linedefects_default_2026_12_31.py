"""line_defects, scratch_regions: the default gives the answers of 1.4.2, recorded in data/linedefects_142.json, and
says how many places it did not examine."""
import json
from pathlib import Path

import numpy as np
import pytest

import linedefects as L
import scratches as S

H, W = 180, 200
Y, X = np.mgrid[:H, :W].astype(float)
DATA = Path(__file__).parent / "data" / "linedefects_142.json"
#: The sum of the score map as 1.4.2 gives it on Linux; the file has the one of Windows. tan(45 degrees) is 1 on one of them and
#: 1 - 1e-16 on the other, so in that direction the lines at the edge of the picture lie one row apart (about 6 % of the pixels,
#: all with low scores). Lines, labels and thresholds are the same on both.
LINUX_SUMS = {"clean": -150601.30304246853, "dark": -357785.56060314894, "ring": -215916.02622294473,
              "ring and dark": -331486.03284821904, "wide": -1440523.0262159025}


def _bar(cx, cy, length, width, deg):
    t = np.deg2rad(deg)
    u, v = (X - cx) * np.cos(t) + (Y - cy) * np.sin(t), -(X - cx) * np.sin(t) + (Y - cy) * np.cos(t)
    return np.clip(length / 2 + 0.5 - abs(u), 0, 1) * np.clip(width / 2 + 0.5 - abs(v), 0, 1)


def pictures():
    """name -> (image, arguments of line_defects)."""
    noise = [np.random.default_rng(k).normal(120, 3, (H, W)) for k in range(6)]
    ring = 40 * ((np.hypot(X - 100, Y - 90) < 70) & (np.hypot(X - 100, Y - 90) > 45))
    dark, light = _bar(60, 60, 50, 2, 20), _bar(145, 120, 50, 3, 75)
    u8 = [np.clip(np.rint(x), 0, 255).astype(np.uint8) for x in
          (noise[0], noise[1] - 25 * dark, noise[2] - 20 * dark + 40 * light, noise[3] + ring, noise[4] + ring - 25 * dark)]
    part = np.zeros((H, W), bool)
    part[:, :100] = True
    return {"clean": (u8[0], {}), "dark": (u8[1], {}), "dark and light": (u8[2], {}), "ring": (u8[3], {}),
            "ring and dark": (u8[4], {}), "part": (u8[2], {"region": part}), "wide": (noise[5] - 20 * _bar(100, 90, 90, 9, 30), {}),
            "one colour": (np.full((H, W), 7, np.uint8), {}), "map": (u8[1], {"score_map": 5 * dark, "threshold": 2.5})}


def record(ld, sc, image, args):
    r = ld(image, **args)
    keys = ("polarity", "ends_rc_px", "length_px", "width_px", "contrast", "contrast_err", "angle_deg", "gaps", "note")
    out = {"lines": [[q[k] for k in keys] for q in r["lines"]],
           "others": [[q["reason"], q["area_px"], q["score"]] for q in r["other_regions"]],
           "label_px": np.bincount(r["labels"].ravel()).tolist(), "score": [float(r["score"].max()), float(r["score"].sum())],
           "notes": [q for q in r["notes"] if "not examined" not in q], "checked": r["checked"]}
    for pol in ("dark", "both"):
        s = sc(image, polarity=pol)
        out[pol] = {"t": s["threshold_z"], "regions": [[q["center_rc_px"], q["length_px"], q["score_z"]] for q in s["regions"]],
                    "notes": [q for q in s["notes"] if "not examined" not in q], "checked": s["checked"]}
    return json.loads(json.dumps(out))


def _same(a, b, where=""):
    if isinstance(a, dict):
        assert a.keys() == b.keys(), where
        a, b = list(a.items()), [(k, b[k]) for k in a]
    if isinstance(a, (list, tuple)):
        assert len(a) == len(b), where
        for k, (x, y) in enumerate(zip(a, b)):
            _same(x, y, "%s/%s" % (where, k))
    elif isinstance(a, float):
        assert b == pytest.approx(a, rel=1e-5, abs=1e-6, nan_ok=True), where
    else:
        assert a == b, where


@pytest.mark.parametrize("name", list(pictures()))
def test_the_default_answers_as_1_4_2(name):
    image, args = pictures()[name]
    want, got = json.loads(DATA.read_text(encoding="utf-8"))[name], record(L.line_defects, S.scratch_regions, image, args)
    if name in LINUX_SUMS and got["score"][1] == pytest.approx(LINUX_SUMS[name], rel=1e-5):
        want["score"][1] = LINUX_SUMS[name]
    _same(want, got)


def test_what_was_not_examined_is_counted_and_told():
    clean, both = pictures()["clean"][0], pictures()["dark and light"][0]
    for op in (L.line_defects, S.scratch_regions):
        r = op(clean)
        assert r["unexamined"] == 0 and r["detectable"] is None and not any("not examined" in q for q in r["notes"])
        r = op(both)
        told = [q for q in r["notes"] if "not examined" in q]
        assert r["unexamined"] >= 1 and len(told) == 1
        assert told[0].startswith("%d place" % r["unexamined"]) and 'search="thorough"' in told[0] and "region=" in told[0]
    assert L.line_defects(clean, score_map=np.zeros((H, W)), threshold=1.0)["unexamined"] is None


def test_a_drawing_without_noise_is_answered():
    # half the pixels are one value: 1.4.2 ended in a MemoryError after a minute
    image = np.full((H, W), 100, np.uint8)
    image[90:92, 40:120] = 140
    assert [q["polarity"] for q in L.line_defects(image)["lines"]] == ["light"]
    assert len(S.scratch_regions(image, polarity="light")["regions"]) == 1


@pytest.mark.parametrize("op", [L.line_defects, S.scratch_regions])
@pytest.mark.parametrize("search", ["fast", None, True, ["normal"]])
def test_an_unknown_search_is_refused(op, search):
    with pytest.raises(ValueError, match="search must be"):
        op(np.zeros((H, W)), search=search)
