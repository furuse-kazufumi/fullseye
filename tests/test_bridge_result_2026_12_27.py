# -*- coding: utf-8 -*-
"""The result of an inspection as one JSON form: three verdicts, always those of judge, and nothing lost on the way."""
import copy
import datetime as dt
import json

import numpy as np
import pytest

import fullseye as fs

WHO = dict(part="A-100", device="station 1", pipeline="washer", pipeline_version="3")
LIMITS = {"width": {"nominal": 3.0, "tol": 0.05}, "holes": {"eq": 4}, "code": {"in": ["K1", "K2"]}}
UNITS = {"width": "mm", "holes": "1"}


def _make(width=3.02, holes=4, code="K1", **more):
    return fs.result_make({"width": width, "holes": holes, "code": code}, LIMITS, UNITS, **{**WHO, **more})


@pytest.mark.parametrize("change, verdict", [({}, "OK"), ({"width": 3.2}, "NG"), ({"code": "K9"}, "NG"), ({"width": float("nan")}, "unknown"),
                                             ({"width": None}, "unknown"), ({"width": None, "holes": 3}, "unknown"), ({"width": "3.0"}, "unknown"),
                                             ({"refused": "too dark"}, "unknown"), ({"width": np.float32(3.02), "holes": np.int64(4)}, "OK")])
def test_verdict(change, verdict):
    r = _make(**change)
    assert r["verdict"] == verdict
    assert bool(r["reasons"]) == (verdict == "unknown")
    assert fs.result_read(fs.result_text(r)) == r


def test_verdict_is_that_of_judge():
    words = {"ok": "OK", "ng": "NG", "error": "unknown"}
    rng = np.random.default_rng(0)
    for _ in range(200):
        w = [float(rng.normal(3, 0.05)), float("nan"), 3.05, 2.95][rng.integers(4)]
        h = int(rng.integers(3, 6))
        assert _make(w, h)["verdict"] == words[fs.judge({"width": w, "holes": h, "code": "K1"}, LIMITS).status]


def test_nothing_judged_is_not_ok():
    r = fs.result_make({"width": 3.0}, {}, {"width": "mm"}, **WHO)
    assert r["verdict"] == "unknown" and r["reasons"]
    assert fs.result_make({}, {"width": {"min": 1}}, {"width": "mm"}, **WHO)["verdict"] == "unknown"


def test_item_without_limits_does_not_decide():
    r = fs.result_make({"width": 3.0, "extra": None}, {"width": {"min": 1}}, {"width": "mm"}, reasons={"extra": "in the shadow"}, **WHO)
    assert r["verdict"] == "OK" and [i["verdict"] for i in r["items"]] == ["OK", None] and r["items"][1]["reason"] == "in the shadow"


def test_picture_is_named_without_its_folder(tmp_path):
    import hashlib
    p = tmp_path / "secret-folder"
    p.mkdir()
    (p / "a.bin").write_bytes(b"abc")
    r = _make(images=[p / "a.bin"])
    assert r["images"] == [{"name": "a.bin", "sha256": hashlib.sha256(b"abc").hexdigest()}]
    assert "secret-folder" not in fs.result_text(r)


@pytest.mark.parametrize("bad, text", [(dict(finished=dt.datetime(2026, 12, 27)), "zone"), (dict(settings={"a": float("nan")}), "finite"),
                                       (dict(settings={"a": object()}), "must be"), (dict(images=[{"name": "a", "sha256": "12"}]), "64"),
                                       (dict(reasons={"width": "x"}), "has a value and a reason"), (dict(reasons={"wdth": "x"}), "neither"),
                                       (dict(part=""), "part"), (dict(lot=5), "lot"),
                                       (dict(started="2026-12-27T10:00:01+00:00", finished="2026-12-27T10:00:00+00:00"), "later")])
def test_refuses(bad, text):
    with pytest.raises(ValueError, match=text):
        _make(**bad)


def test_refuses_a_number_without_unit():
    with pytest.raises(ValueError, match="no unit for 'width'"):
        fs.result_make({"width": 3.0}, {}, {}, **WHO)


def _set(r, path, v):
    for k in path[:-1]:
        r = r[k]
    if v is KeyError:
        del r[path[-1]]
    else:
        r[path[-1]] = v


@pytest.mark.parametrize("path, v", [(("verdict",), "OK"), (("verdict",), "ok"), (("items", 0, "verdict"), "OK"), (("items", 0, "value"), 3.0),
                                     (("items", 0, "limits", "tol"), 1.0), (("items", 0, "unit"), None), (("items", 0, "limits"), {}),
                                     (("items", 0, "value"), [1]), (("pipeline", "settings"), {"k": 1}), (("format",), "x"),
                                     (("format_version",), "2.0"), (("id",), "7"), (("time", "finished"), "yesterday"), (("part",), None),
                                     (("items",), None), (("images",), ["a"]), (("reasons",), "x"), (("device",), KeyError), (("more",), 1),
                                     (("items", 0, "limits", "mxa"), 1)])
def test_a_changed_result_is_refused(path, v):
    r = copy.deepcopy(_make(width=3.2))
    _set(r, path, v)
    with pytest.raises(ValueError):
        fs.result_check(r)
    with pytest.raises(ValueError):
        fs.result_read(json.dumps(r))


def test_later_minor_version_is_read_and_unknown_is_always_allowed():
    r = _make()
    r.update(format_version="1.3", shift="late")
    assert fs.result_check(r)["shift"] == "late"
    r = _make()
    r.update(verdict="unknown", reasons=["the camera was changed"])
    fs.result_check(r)


def test_text_is_strict_json():
    with pytest.raises(ValueError):
        fs.result_read(fs.result_text(_make()).replace("3.02", "NaN"))
    with pytest.raises(ValueError):
        fs.result_read(fs.result_text(_make())[:-1] + ', "verdict": "OK"}')


def test_table_keeps_refused_parts(tmp_path):
    r = [_make(lot="L7"), _make(width=None), fs.result_make({}, {}, {}, refused="no part", **WHO)]
    t = fs.result_table(r)
    assert t["n"] == 7 and set(t["id"]) == {x["id"] for x in r}
    assert t["lower"][0] == pytest.approx(2.95) and t["upper"][0] == pytest.approx(3.05)
    assert t["reason"][-1] == "no part" and t["part_verdict"][-1] == "unknown"
    fs.table_save(t, str(tmp_path / "t.csv"))
    back = fs.table_open(str(tmp_path / "t.csv"))
    assert back["n"] == 7 and list(back["part_verdict"]) == list(t["part_verdict"])


def test_schema_agrees_with_the_check():
    jsonschema = pytest.importorskip("jsonschema")
    v = jsonschema.Draft202012Validator(fs.result_schema())
    jsonschema.Draft202012Validator.check_schema(fs.result_schema())
    for r in (_make(), _make(width=3.2), _make(width=None), fs.result_make({}, {}, {}, refused="x", **WHO)):
        v.validate(json.loads(fs.result_text(r)))
    r = json.loads(fs.result_text(_make()))
    for path, x in ((("verdict",), "ok"), (("part",), {}), (("items", 0, "value"), [1]), (("verdict",), "unknown")):
        b = copy.deepcopy(r)
        _set(b, path, x)
        assert not v.is_valid(b)
