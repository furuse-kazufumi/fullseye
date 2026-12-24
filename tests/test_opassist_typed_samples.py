# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""必須引数の型と見本 / Required parameter kinds and samples."""

import inspect
import json
from pathlib import Path

import numpy as np
import pytest

import opassist


def _required_strings():
    for op in opassist.known_ops():
        fn = opassist._ledger_entry(op)[1]["func"]
        try:
            sig = inspect.signature(fn)
        except (TypeError, ValueError):
            continue
        names = [s["name"] for s in opassist.param_spec(op)
                 if s["required"] and s["kind"] != "data"
                 and sig.parameters[s["name"]].annotation in (str, "str")]
        if names:
            yield op, fn, names


def test_shipped_cards_label_required_string_parameters_as_text():
    path = Path(__file__).resolve().parents[1] / "fullseye/data/OP_CARDS.json"
    cards = {card["name"]: card["call"] for card in json.loads(path.read_text(encoding="utf-8"))["ops"]}
    assert "feature=<text>" in cards["blob_select"]
    assert "kind=<text>" in cards["sign_image"]
    assert "name=<text>" in cards["load_asset"]
    assert "digits=<text>" in cards["ean_check_digit"]
    assert "maker=<text>" in cards["register_light"] and "model=<text>" in cards["register_light"]
    assert "n=<int>" in cards["low_discrepancy"]
    assert "bp=<mapping>" in cards["bounce"]
    bad = [(op, name) for op, _, names in _required_strings() for name in names
           if "%s=<number>" % name in cards.get(op, "")]
    assert not bad, bad


@pytest.mark.parametrize(("op", "fn", "names"), list(_required_strings()), ids=lambda v: v if isinstance(v, str) else None)
def test_required_string_samples_run_or_omit_unknown_values(op, fn, names, monkeypatch):
    import optscene

    args, kwargs = opassist.sample_input(op)
    for name in names:
        assert name not in kwargs or isinstance(kwargs[name], str), (op, name, kwargs)
    if all(name in kwargs for name in names):
        if op == "register_light":
            monkeypatch.setattr(optscene, "_LIGHT_CATALOG", optscene._LIGHT_CATALOG.copy())
            assert fn(*args, **kwargs) == "1.0 1.0"
        else:
            fn(*args, **kwargs)


def test_required_text_sample_uses_a_known_choice_and_omits_an_unknown_value():
    from blob2d import FEATURE_KEYS, blob_select

    args, kwargs = opassist.sample_input("blob_select")
    assert kwargs["feature"] == FEATURE_KEYS[0]
    np.testing.assert_array_equal(blob_select(*args, **kwargs) > 0, args[0] >= 2)
    assert "digits" not in opassist.sample_input("ean_check_digit")[1]


@pytest.mark.parametrize("op", ["vx_remap", "vx_warp_affine", "vx_warp_perspective",
                                "qft2", "iqft2", "quat_image_multiply"])
def test_required_text_cards_and_runnable_geometry_and_quaternion_samples(op):
    from fullseye import op_run
    from fullseye.opsearch import _card_for_variant

    args, kwargs = opassist.sample_input(op)
    choices = ({"interpolation": "nearest", "border": "constant"} if op.startswith("vx_") else {"side": "left"})
    assert kwargs == choices
    for name in choices:
        assert f"{name}=<text>" in _card_for_variant(op)["call"]
    result, _ = op_run(op, *args, **kwargs)
    if op == "qft2":
        expected = np.zeros_like(result)
        expected[..., 0] = 1
    elif op == "iqft2":
        expected = np.zeros_like(result)
        expected[0, 0, 0] = 1
    else:
        expected = args[0]
    np.testing.assert_allclose(result, expected, rtol=0, atol=1e-14)
    other = {"interpolation": "bilinear", "border": "undefined"} if op.startswith("vx_") else {"side": "right"}
    actual, _ = op_run(op, *args, **other)
    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-14)


@pytest.mark.parametrize(("op", "names"), [
    ("encode_barcode1d", ["text"]), ("dm_encode", ["text"]), ("golay_elements", ["letter"]),
    ("lookup_lexicon", ["word"]), ("ocr_score", ["read_text", "true_text"]),
    ("quat_color_filter", ["mode"]), ("suggest_lexicon", ["word"]),
    ("hit_or_miss_golay", ["letter"]), ("hit_or_miss_seq", ["letter"]),
    ("thickening_golay", ["letter"]), ("thickening_seq", ["letter"]),
    ("sfr_from_edge", ["correction"]), ("vx_phase", ["mapping"]),
    ("vx_sobel3x3", ["border"]), ("vx_nonlinear_filter", ["function", "border"]),
    ("create_lexicon", ["words"]), ("nrrd_write", ["encoding"]),
    ("symbol_read_trials", ["factor"]), ("ocr_read_trials", ["factor"]),
    ("qr_encode", ["text"]), ("light_section_floor_sweep", ["parameter"]),
])
def test_required_text_twins_have_text_cards_and_no_placeholder_floats(op, names):
    from fullseye.opsearch import _card_for_variant

    card = _card_for_variant(op)
    _, kwargs = opassist.sample_input(op)
    for name in names:
        assert f"{name}=<text>" in card["call"]
        assert name not in kwargs or isinstance(kwargs[name], str)


def test_required_text_twins_keep_their_original_results():
    from barcode1d import encode_barcode1d
    from dmsym import dm_encode
    from edgesfr import sfr_from_edge
    from mvclass import create_lexicon, lookup_lexicon, suggest_lexicon
    from mvmorph import golay_elements, hit_or_miss_golay, hit_or_miss_seq, thickening_golay, thickening_seq
    from ocrclassic import ocr_score
    from quatimage import quat_color_filter
    from vxcore import vx_phase

    ean = encode_barcode1d("400638133393", symbology="ean13")
    assert ean["text"] == "4006381333931" and sum(ean["widths"]) == 95

    dm = dm_encode("A", encodation="ascii")
    assert dm["codewords"][0] == 66
    np.testing.assert_array_equal(dm_encode(b"A", encodation="ascii")["modules"], dm["modules"])

    golay = golay_elements(letter="L")
    np.testing.assert_array_equal(golay["hit"], [[0, 0, 0], [0, 1, 0], [1, 1, 1]])
    np.testing.assert_array_equal(golay["miss"], [[1, 1, 1], [0, 0, 0], [0, 0, 0]])
    spot = np.zeros((5, 5), dtype=bool)
    spot[2, 2] = True
    np.testing.assert_array_equal(hit_or_miss_golay(spot, letter="i"), spot)
    np.testing.assert_array_equal(hit_or_miss_seq(spot, letter="i"), spot)
    corner = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0]], dtype=bool)
    filled = np.array([[0, 0, 0], [1, 1, 0], [1, 1, 0]], dtype=bool)
    np.testing.assert_array_equal(thickening_golay(corner, letter="c"), filled)
    np.testing.assert_array_equal(thickening_seq(corner, letter="c"), filled)

    lexicon = create_lexicon(["cat", "dog"])
    assert lookup_lexicon(lexicon, word="cat") == 1.0
    assert lookup_lexicon(lexicon, word="Cat") == 0.0
    assert suggest_lexicon(lexicon, word="car") == {"suggestion": "cat", "distance": 1}

    score = ocr_score(read_text="a?d", true_text="abc")
    assert (score["correct"], score["rejected"], score["substituted"]) == (1, 1, 1)

    qimage = np.array([[[0.0, 0.25, 0.5, 0.75]]])
    np.testing.assert_array_equal(quat_color_filter(qimage, [1, 0, 0], mode="keep"), [[[0, 0.25, 0, 0]]])
    np.testing.assert_array_equal(quat_color_filter(qimage, [1, 0, 0], mode="remove"), [[[0, 0, 0.5, 0.75]]])

    edge = np.r_[np.zeros(8), np.ones(8)]
    np.testing.assert_allclose(sfr_from_edge(edge, 4, correction="none")[:, 1], 1, atol=1e-15, rtol=0)
    gx = np.array([[1, 0, -1, 0]], dtype=np.int16)
    gy = np.array([[0, 1, 0, -1]], dtype=np.int16)
    np.testing.assert_array_equal(vx_phase(gx, gy, mapping="floor"), [[0, 64, 128, 192]])


def test_required_text_controls_keep_signed_pixels_and_lexicon_order():
    from mvclass import create_lexicon
    from vxcore import vx_nonlinear_filter, vx_sobel3x3

    image = np.tile(np.array([4, 2, 0], dtype=np.uint8), (3, 1))
    sobel = vx_sobel3x3(image, border="replicate")
    np.testing.assert_array_equal(sobel["gx"], [[-8, -16, -8]] * 3)
    np.testing.assert_array_equal(sobel["gy"], np.zeros((3, 3)))
    undefined = vx_sobel3x3(image, border="undefined")
    assert undefined["valid"] == (1, 2, 1, 2)
    assert undefined["gx"][1, 1] == -16

    mask = np.ones((1, 3), dtype=bool)
    np.testing.assert_array_equal(vx_nonlinear_filter(image, mask, function="max", border="replicate"),
                                  [[4, 4, 2]] * 3)
    np.testing.assert_array_equal(vx_nonlinear_filter(image, mask, function="min", border="constant",
                                                     constant_value=1), [[1, 0, 0]] * 3)
    assert create_lexicon("dog") == {"words": ["dog"]}
    assert create_lexicon(iter(["dog", "cat", "dog"])) == {"words": ["cat", "dog"]}


@pytest.mark.parametrize("encoding", ["raw", "GZIP"])
def test_nrrd_text_encoding_preserves_fortran_order_payload(encoding):
    import gzip

    from fileio import nrrd_write

    array = np.array([[1, 2], [3, 4]], dtype=np.uint8)
    meta = {"space_directions": np.eye(2), "space_unit": "mm"}
    header, payload = nrrd_write(array, meta=meta, encoding=encoding).split(b"\n\n", 1)
    assert b"encoding: " + encoding.lower().encode("ascii") in header.splitlines()
    assert (payload if encoding == "raw" else gzip.decompress(payload)) == bytes([1, 3, 2, 4])


def test_trial_factor_choices_preserve_the_requested_levels_and_ground_truth():
    from barcode1d import encode_barcode1d
    from ocrclassic import ocr_train
    from symbolpod import ocr_read_trials, symbol_read_trials

    levels = [0.0, 1.0, 2.0]
    symbol = encode_barcode1d("4901234567894", "ean13")
    barcode = symbol_read_trials(symbol, "defocus_px", levels, trials=1, rotate=0, seed=3)
    ocr = ocr_read_trials("LOT2611A", "defocus_px", levels, model=ocr_train("dot5x7"), trials=1, seed=3)
    for table, truth in [(barcode, "4901234567894"), (ocr, "LOT2611A")]:
        assert table["factor"] == "defocus_px" and table["truth"] == truth
        np.testing.assert_array_equal(table["level"], levels)
        assert table["hit"][0]
        assert table["text"][0] == truth
