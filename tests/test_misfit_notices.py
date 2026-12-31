"""形の合わない入力への「代わりの値」は、毎回・使う人の言葉で知らせる。

In 1.x a colour picture (or a picture where contours belong) is answered with a stand-in such as 0. The value stays; it is
said on every call, in the MCP answer and in Studio too. The ledger below may shrink, never grow.
"""
import json
import subprocess
import sys
import warnings
from pathlib import Path

import numpy as np
import pytest

import backend_safe
import fullseye as fs
import ops
from fullseye import misfit

ROOT = Path(__file__).resolve().parents[1]
LEDGER = json.loads((ROOT / "tests" / "data" / "colour_zero_ops.json").read_text("utf-8"))
_Y, _X = np.mgrid[:64, :80]
GREY = ((_X - 40) ** 2 + (_Y - 30) ** 2 <= 15 ** 2) * .8 + .1
COLOUR = np.dstack([GREY, GREY * .7, GREY * .5])


@pytest.fixture(autouse=True)
def _fresh():
    misfit._LINES.clear()


def said(call):
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        out = call()
    return out, [str(x.message) for x in w if "Not computed" in str(x.message)]


def _empty(out):
    return not out["cs"] if isinstance(out, dict) else not np.any(out)


def test_no_new_operator_gives_zero_for_a_colour_picture_and_every_one_says_so():
    found, quiet = {"told": [], "silent": []}, []
    for op in ops.REGISTRY:
        mark = backend_safe.mark()
        try:
            grey, _ = said(lambda op=op: fs.apply(GREY, op.name))
            if any(e["source"] == "op" for e in backend_safe.events_since(mark)) or _empty(grey):
                continue                                  # nothing to compare a 0 with
            out, notices = said(lambda op=op: fs.apply(COLOUR, op.name))
        except Exception:                                 # noqa: BLE001 - refused: nothing to misread
            continue
        if _empty(out):
            found["silent" if op.name in misfit.SILENT_ZERO else "told"].append(op.name)
            if not notices:
                quiet.append(op.name)
    assert not quiet, "0 for a colour picture without a word; add to misfit.SILENT_ZERO if the 0 is wrong"
    assert len(found["told"]) > 80
    for kind, names in found.items():
        assert not set(names) - set(LEDGER[kind]), "more operators answer a colour picture with 0"


@pytest.mark.parametrize("name", sorted(misfit.SILENT_ZERO))
def test_the_silent_zeros_are_wrong_and_are_told(name):
    assert any(np.any(fs.apply(COLOUR[..., c], name)) for c in range(3))      # there is something to find
    out, notices = said(lambda: fs.apply(COLOUR, name))
    assert _empty(out) and len(notices) == 1 and repr(name) in notices[0]
    assert said(lambda: fs.apply(COLOUR[..., 0], name))[1] == []


def test_the_sentence_is_for_the_user_and_its_example_runs():
    for name in ("area_center", "count_obj", "bilateral", "reg_erode"):
        for image in (COLOUR, np.dstack([COLOUR, np.ones_like(GREY)])):
            _, (text,) = said(lambda n=name, i=image: fs.apply(i, n))
            assert "colour picture" in text and "2.0.0 will refuse" in text and "Error" not in text
            example = text.split("e.g. ")[1].split(". fullseye 2.0.0")[0]
            out, again = said(lambda e=example, i=image: eval(e, {"fullseye": fs, "image": i}))
            assert not again and np.any(out), example
    _, (text,) = said(lambda: fs.apply(GREY, "total_length"))
    assert "needs contours" in text
    out, again = said(lambda: eval(text.split("e.g. ")[1].split(". fullseye 2.0.0")[0], {"fullseye": fs, "image": GREY}))
    assert out > 0 and not again


@pytest.mark.parametrize("policy", (None, "fallback", "warn"))
def test_every_call_says_it_and_nothing_else_does(policy):
    for _ in range(3):
        misfit._LINES.clear()
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            assert fs.apply(COLOUR, "count_obj", on_error=policy) == 0
        assert len(w) == 1 and "Not computed" in str(w[0].message) and w[0].filename == __file__


@pytest.mark.parametrize("name", ("reg_erode", "sk_blur_effect", "macro_edge"))
def test_it_replaces_the_technical_warning(name):
    backend_safe.clear_fallbacks(reset_warnings=True)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        fs.apply(COLOUR, name)
    texts = [str(x.message) for x in w if issubclass(x.category, fs.FullseyeFallbackWarning)]
    assert len(texts) == 1 and "Not computed" in texts[0], texts


def test_a_loop_is_joined_and_counted():
    def loop():
        for _ in range(120):
            fs.apply(COLOUR, "count_obj")
    _, notices = said(loop)
    assert len(notices) == 3
    assert "(call 10 of this line, 9 since the last notice)" in notices[1] and "(call 100 of this line" in notices[2]
    code = ("import numpy as np, fullseye as fs\nx = np.random.default_rng(0).random((20, 20, 3))\n"
            "for i in range(37): fs.apply(x, 'count_obj')\n")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0 and r.stderr.count("Not computed") == 3 and "(37 calls of this line in all)" in r.stderr


def test_the_answer_and_the_error_stay_the_same():
    assert np.array_equal(fs.apply(COLOUR, "bilateral"), COLOUR)
    with pytest.raises(Exception) as e:                   # noqa: B017 - whatever the operator itself raises
        fs.apply(COLOUR, "count_obj", on_error="raise")
    assert str(e.value).startswith("Not computed: ") and "colour picture" in e.value._fullseye_misfit["en"]
    assert type(e.value) is RuntimeError                                                    # the type of 1.4.3


@pytest.mark.parametrize("name, picture, kind", [
    ("diameter_xld", np.eye(20), IndexError), ("rectangularity_xld", np.eye(20), IndexError),
    ("edges_sub_pix", np.random.default_rng(0).random((20, 20, 3)), ValueError)])
def test_a_strict_call_says_the_same_as_the_notice(name, picture, kind):
    if name != "edges_sub_pix":
        assert fs.apply({"shape": (9, 9), "cs": [np.array([[1., 1.], [1., 6.], [5., 6.], [5., 1.], [1., 1.]])]},
                        name, on_error="raise") > 0
    _, notices = said(lambda: fs.apply(picture, name))
    with pytest.raises(kind) as e:
        fs.apply(picture, name, on_error="raise")
    text = str(e.value)
    assert type(e.value) is kind and text.startswith("Not computed: ") and "e.g. fullseye." in text      # the type of 1.4.2
    assert text.split(" Find ")[0].split(" Make ")[0].rstrip(".") in notices[0]


def test_a_strict_colour_picture_keeps_its_error_and_carries_the_advice():
    with pytest.raises(ValueError, match="too many values to unpack") as e:                 # the text of 1.4.2, in brackets
        fs.apply(COLOUR, "edges_sub_pix", on_error="raise")
    assert "Make it grey first" in e.value._fullseye_misfit["en"]
    assert str(e.value).startswith("Not computed: ") and "Make it grey first" in str(e.value)


def test_no_strict_call_with_a_colour_picture_ends_in_a_bare_library_text():
    asked = bare = 0
    for op in ops.REGISTRY:
        name = op.name
        if op.in_kind not in ("image", "region", "contour") or name.startswith("dl_"):
            continue
        try:
            fs.apply(COLOUR, name, on_error="raise")
        except Exception as e:                            # noqa: BLE001 - every operator has its own type
            asked += 1
            bare += name not in str(e)
    assert asked >= 300 and bare == 0


def test_a_later_real_failure_is_still_reported(monkeypatch):
    backend_safe.clear_fallbacks(reset_warnings=True)
    fs.apply(COLOUR, "count_obj")

    def broken(v, a, b):
        raise RuntimeError("broken")
    monkeypatch.setitem(ops.RT, "count_obj", backend_safe.guard(broken, "feature", name="count_obj"))
    with pytest.warns(fs.FullseyeFallbackWarning, match="degraded to a fallback.*broken"):
        fs.apply(GREY, "count_obj")


def test_a_pipeline_says_it():
    out, notices = said(lambda: fs.run_pipeline(COLOUR, ["reg_erode", "count_obj"]))
    assert out == 0 and "'reg_erode'" in notices[0]
    assert said(lambda: fs.run_pipeline(GREY, ["otsu", "count_obj"])) [1] == []


def test_mcp_says_it_before_the_answer():
    from fullseye.mcp import server
    degraded = [{"name": "count_obj", "source": "op", "error": "x",
                 "notice": misfit.sentence(fs.find_op("count_obj"), COLOUR, 0.0)}]
    rec = {"op": "count_obj", "a": .5, "b": .5, "value": 0.0, "stats": {}, "degraded": degraded,
           "verdict": "ok", "reasons": [], "escalate": True}
    assert server._stage_text(rec).startswith("注意: カラー画像なので 'count_obj' は計算できません。")
    out, events, err = server._run_op(COLOUR, fs.find_op("count_obj"), .5, .5, True)
    assert out == 0 and err is None and "0を返しました" in events[0]["notice"]["ja"]
    _, _, err = server._run_op(COLOUR, fs.find_op("count_obj"), .5, .5, False)
    rec["error"] = err
    assert server._stage_text(rec).startswith("注意: カラー画像なので")
    json.dumps([events, err])


def test_studio_keeps_the_notice_with_the_stage():
    studio = pytest.importorskip("studio")
    model = studio.PipelineModel()
    model.set_image(COLOUR)
    model.stages = [["count_obj", .5, .5]]
    model.output()
    model.output()                                        # from the cache
    assert model.stage_notices(0, "ja")[0].startswith("カラー画像なので")
    model.set_image(GREY)
    model.output()
    assert model.stage_notices(0) == []
