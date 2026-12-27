# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What turning a part does to its features: the column ``turning`` of object_items against parts drawn in other directions."""
import math
import os
import sys

import numpy as np
import pytest

import objitems
import objtable
from objtable import object_items, object_select, object_suggest, object_table

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import object_item_turning as turning  # noqa: E402

ANGLES = (0, 20, 45, 70, 90)
FLAT = [n for n, i in objitems.ITEMS.items() if (n, 2) in objtable._GIVES and i.needs != "pattern"]


def test_an_item_that_keeps_its_value_does_so_and_the_guide_covers_the_swing():
    found = turning.swings((30, 300), ANGLES)
    same = {n: v for n, v in found.items() if objitems.ITEMS[n].turning == "same"}
    assert len(same) > 70
    wide = {n: v[1] for n, v in same.items() if v[1] > 0.20}
    assert wide == {}, "classed as 'same', but turning a large part changes them"
    beyond = {n: v for n, v in same.items() for k, d in enumerate((30, 300)) if v[k] > 1.5 * objitems._wobble(n, d) + 0.02}
    assert beyond == {}, "swings wider than objitems._WOBBLE says; run tools/object_item_turning.py"


def test_an_item_that_turns_gets_another_value_even_on_a_fine_grid():
    smooth, stripes = turning.swings((300,), ANGLES), turning.swings((100,), ANGLES, stripe=4.0)
    turns = [n for n in smooth if objitems.ITEMS[n].turning == "turns"]
    assert len(turns) > 25
    assert [n for n in turns if max(smooth[n][0], stripes[n][0]) < 0.10] == []


def test_the_items_of_a_volume_are_classed_right():
    found = turning.swings3((40,), 6)
    assert {n for n, i in objitems.ITEMS.items() if n in found and i.turning == "turns"} == {"size_z", "size_y", "size_x", "box_fill"}
    assert [n for n, (v,) in found.items() if (v > 0.5) != (objitems.ITEMS[n].turning == "turns") and v == v] == []


def test_places_and_angles_move_with_the_part():
    names = [n for n in FLAT if objitems.ITEMS[n].turning == "follows" and n != "touches_border"]
    assert {"row", "col_max", "orientation_deg", "direction_deg", "rect_angle_deg", "phi", "inner_row", "row_gray"} <= set(names) and "hue" not in names
    lab, pic = turning.draw("bracket", 60, 0, room=2.0)
    a = object_table(lab, image=pic, features=names)
    lab, pic = turning.draw("bracket", 60, 30, (7.0, 9.0), room=2.0)
    b = object_table(lab, image=pic, features=names)
    assert [n for n in names if a[n][0] == b[n][0]] == []
    for n in ("orientation_deg", "rect_angle_deg", "direction_deg"):
        assert (b[n][0] - a[n][0]) % objitems.ITEMS[n].period == pytest.approx(30, abs=1.5)
    tool = np.zeros((90, 90), bool)
    tool[40:50, 10:80] = True
    flat, up = np.zeros((2, 90, 90), np.int32)
    flat[38:52, 5:85], up[5:85, 38:52] = 1, 1
    assert [bool(object_table(x, pattern=tool, features="pattern_fits")["pattern_fits"][0]) for x in (flat, up)] == [True, False]


def test_a_larger_and_a_mirrored_copy_follow_the_columns():
    listed = object_items(ndim=2)
    scaling, mirrored = dict(zip(listed["name"], listed["scaling"])), dict(zip(listed["name"], listed["mirrored"]))
    names = [n for n in FLAT if objitems.ITEMS[n].turning != "follows"]
    small, large = (object_table(lab, image=pic, features=names) for lab, pic in (turning.draw("bracket", d, 0) for d in (150, 300)))
    wrong = {}
    for n in names:
        if scaling[n] == scaling[n]:
            want = float(small[n][0]) * 2.0 ** scaling[n]
            if abs(float(large[n][0]) - want) > max(0.12, 2 * (objitems.WOBBLE.get(n) or (0,) * 3)[2]) * abs(want) + 1e-12 and abs(want) > 1e-9:
                wrong[n] = (scaling[n], float(small[n][0]), float(large[n][0]))
    assert wrong == {}
    lab, pic = turning.draw("bracket", 100, 20)
    a, b = (object_table(x, image=y, features=names) for x, y in ((lab, pic), (lab[:, ::-1], pic[:, ::-1])))
    assert [n for n in mirrored if mirrored[n] == "sign"] == ["hu7"] and b["hu7"][0] == pytest.approx(-a["hu7"][0], rel=1e-6)
    unlike = [n for n in names if mirrored[n] == "same" and float(b[n][0]) != pytest.approx(float(a[n][0]), rel=0.03, abs=1e-12)]
    assert unlike == []


def test_the_dictionary_says_it_and_offers_items_that_do_not_turn():
    d = object_items()
    row = {n: k for k, n in enumerate(d["name"])}
    assert set(d["turning"]) == {"same", "turns", "follows"} and {len(d[c]) for c in d if c != "n"} == {d["n"]}
    assert (d["turning"][row["width"]], d["instead"][row["width"]]) == ("turns", "rect_length rect_width")
    assert (d["turning"][row["area"]], d["turning"][row["row"]], d["turning"][row["hue"]]) == ("same", "follows", "same")
    assert len(d["name"]) == d["n"] > 60
    for n, kind, other in zip(d["name"], d["turning"], d["instead"]):
        assert bool(other) == (kind == "turns"), n
        assert [o for o in other.split() if objitems.ITEMS[o].turning != "same"] == []
        assert (n in objitems.WOBBLE) == (kind == "same" and objitems.ITEMS[n].unit != "text"), n
    for lang in objitems.LANGUAGES:
        two, three, phi = (objitems.item_text(n, lang) for n in ("moments_m20_invar", "moments_m30_invar", "moments_phi1"))
        assert two.startswith("moments_m20 / area^2 (area in pixels)") and len(two) > 45 and len(three) > 45 and phi == "(m20 + m02) / area^2"


def test_the_guide_between_the_measured_sizes():
    w = objitems.WOBBLE["area"]
    assert objitems._wobble("area", 3) == w[0] and objitems._wobble("area", 30) == pytest.approx(w[1]) and objitems._wobble("area", 5000) == w[3]
    assert w[2] < objitems._wobble("area", 60) < w[1]
    assert math.isnan(objitems._wobble("width", 50)) and objitems._wobble("volume", 1000) == pytest.approx(objitems.WOBBLE["volume"][2])


def _bars(angles, lengths, width=8, cell=80):
    """Bars in a row of cells; lengths decide good and bad, angles are the directions."""
    lab = np.zeros((cell, cell * len(angles)), np.int32)
    c = np.arange(cell) - (cell - 1) / 2
    x, y = np.meshgrid(c, c)
    for k, (a, d) in enumerate(zip(np.radians(angles), lengths)):
        u, v = x * np.cos(a) - y * np.sin(a), x * np.sin(a) + y * np.cos(a)
        lab[:, cell * k:cell * (k + 1)][(abs(u) <= d / 2) & (abs(v) <= width / 2)] = k + 1
    return lab


GOOD, BAD = list(range(1, 9)), list(range(9, 17))
LENGTHS = [40, 41, 39, 40, 42, 40, 41, 39] + [60, 62, 61, 63, 60, 61, 62, 63]


def test_a_proposal_for_parts_in_any_direction_leaves_out_what_turns():
    lab = _bars([0, 25, 50, 75, 100, 125, 150, 170] * 2, LENGTHS)
    r = object_suggest(lab, GOOD, BAD, features="width height extent row rect_length orientation_deg", turned=True)
    assert r["where"].startswith("rect_length <") and r["separable"] and r["turn_risk"] == {}
    said = [n for n in r["notes"] if n.startswith("left out, because they change")]
    assert len(said) == 1 and [n for n in ("width", "height", "extent", "row", "orientation_deg", "rect_fill") if n not in said[0]] == []
    assert object_select(lab, r["where"])["labels"].tolist() == GOOD
    none = object_suggest(lab, GOOD, BAD, features="width height", turned=True)
    assert none["where"] == "" and not none["separable"]


def test_nan_stands_only_where_the_description_says_there_is_no_value():
    """The contract check lets object_items answer nan; this says where: "no guide" (wobble_*) and "no such rule" (scaling), nowhere else."""
    d = object_items()
    assert "``nan`` = no guide" in object_items.__doc__ and "``nan`` = no such rule" in object_items.__doc__
    numbers = {c: np.asarray(v) for c, v in d.items() if c != "n" and np.asarray(v).dtype.kind == "f"}
    with_nan = {c for c, v in numbers.items() if np.isnan(v).any()}
    assert with_nan == {"wobble_10", "wobble_30", "wobble_100", "wobble_300", "scaling"}
    assert [c for c, v in numbers.items() if np.isinf(v).any()] == []
    same = np.asarray(d["turning"]) == "same"
    assert same.sum() > 20 and (~same).sum() > 20
    for c in ("wobble_10", "wobble_30", "wobble_100", "wobble_300"):       # a value that changes with the direction has no swing of its own
        assert np.isnan(numbers[c][~same]).all() and np.isfinite(numbers[c][same]).sum() > 20, c
    assert np.isfinite(numbers["scaling"][same]).all()                     # what keeps its value when turned has a rule for the size


def test_samples_in_different_directions_are_noticed():
    mixed = _bars([2, 3, 88, 91, 4, 86, 1, 90] + [0] * 8, LENGTHS)
    r = object_suggest(mixed, GOOD, BAD, features="width")
    assert r["where"].startswith("width <") and "rect_length" in r["turn_risk"]["width"]
    assert [n for n in r["notes"] if "different directions" in n and "turned=True" in n]
    level = _bars([0, 2, -2, 1, 0, 178, -1, 2] + [0] * 8, LENGTHS)
    r = object_suggest(level, GOOD, BAD, features="width")
    assert not any("different directions" in n for n in r["notes"]) and "width" in r["turn_risk"]
    quiet = object_suggest(mixed, GOOD, BAD, features="width", turned=False)
    assert quiet["turn_risk"] == {} and quiet["where"] == object_suggest(mixed, GOOD, BAD, features="width")["where"]


def test_a_limit_closer_than_the_swing_of_the_pixels_is_named():
    lab = _bars([0] * 16, [40] * 8 + [43] * 8)
    r = object_suggest(lab, GOOD, BAD, features="perimeter")
    assert r["separable"] and "turning a part of this size alone" in r["turn_risk"]["perimeter"]
    assert [n for n in r["notes"] if n.startswith("perimeter: the limit is")]
    far = object_suggest(_bars([0] * 16, [30] * 8 + [70] * 8), GOOD, BAD, features="area")
    assert far["separable"] and far["turn_risk"] == {}


def test_the_command_has_the_same_switch(tmp_path, capsys):
    pytest.importorskip("fullseye")
    from fullseye import objectcmd
    import argparse
    path = tmp_path / "labels.npy"
    np.save(path, _bars([0, 25, 50, 75, 100, 125, 150, 170] * 2, LENGTHS))
    p = argparse.ArgumentParser()
    add = next(f for n, f in vars(objectcmd).items() if n.startswith("add"))
    add(p.add_subparsers())
    words = ["objects", str(path), "--labels", "--good", ",".join(map(str, GOOD)), "--bad", ",".join(map(str, BAD)), "--features", "width rect_length"]
    a = p.parse_args([*words, "--turned"])
    a.fn(a)
    assert "condition: rect_length <" in capsys.readouterr().out
