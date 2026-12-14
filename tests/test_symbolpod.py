# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""読み取りの POD(symbolpod)の門。

  * 写像の正しさ: 劣化が「大きいほど悪い」因子は x = −水準で当て、答えを戻す
    → :func:`pod.pod_hitmiss_fit` を直接呼んだ結果と 1e-12 で一致(符号の取り違えの門)
  * 向き: 大きいほど悪い因子では level90_95 < level90 < level50、大きいほど良い因子
    (モジュールの大きさ)では level50 < level90 < level90_95
  * 完全分離(決定的な読み取り)は傾きの無い POD を作らず、全数成功の実証(29/29)を返す
  * 誤読は当たりに数えない・別に上限を付ける
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import barcode1d as B  # noqa: E402
import pod  # noqa: E402
import symbolpod as P  # noqa: E402


def _stacked_symbols(*symbols, module_px=4.0):
    """Render symbols on separate rows, preserving a common white canvas."""
    rendered = [P._sr.render_symbol(s, module_px) for s in symbols]
    shape = (max(x.shape[0] for x in rendered), max(x.shape[1] for x in rendered))
    rows = []
    for image in rendered:
        row = np.ones(shape, dtype=np.float64)
        y = (shape[0] - image.shape[0]) // 2
        x = (shape[1] - image.shape[1]) // 2
        row[y:y + image.shape[0], x:x + image.shape[1]] = image
        rows.append(row)
    return np.vstack(rows)


@pytest.fixture(scope="module")
def defocus_trials():
    enc = B.encode_barcode1d("4901234567894", "ean13")
    return P.symbol_read_trials(enc, "defocus_px", np.linspace(6.0, 7.8, 7), trials=14,
                                module_px=3.0, level_jitter=0.05, seed=1)


def test_mapping_matches_a_direct_hitmiss_fit(defocus_trials):
    tr = defocus_trials
    r = P.symbol_read_pod(tr)
    assert r["method"] == "hitmiss_glm"
    fit = pod.pod_hitmiss_fit({"a": -tr["level"], "hit": tr["hit"]}, size="a", hit="hit")
    assert abs(r["level90"] - (-fit["a90"])) < 1e-12
    assert abs(r["level90_95"] - (-fit["a90_95"])) < 1e-12
    assert r["level90_95"] < r["level90"] < r["level50"]          # 大きいほど悪い → 保守側は小さい
    lo, hi = tr["level"].min(), tr["level"].max()
    assert lo < r["level90"] < hi


def test_outcomes_are_split_and_counted(defocus_trials):
    tr = defocus_trials
    assert np.all(tr["hit"] + tr["misread"] + tr["noread"] == 1)
    r = P.symbol_read_pod(tr)
    assert sum(p["n"] for p in r["per_level"]) == tr["level"].size
    assert r["misread_total"] == int(tr["misread"].sum())
    n = r["decoded_total"]
    if r["misread_total"] == 0:
        # 0 件の誤読の片側上限 = 1 − (1 − 0.95)^(1/n)(Clopper-Pearson の閉形式)
        assert abs(r["misread_rate_upper"] - (1.0 - 0.05 ** (1.0 / n))) < 1e-9
    rates = [p["read_rate"] for p in r["per_level"]]
    assert rates[0] >= 0.9 and rates[-1] <= 0.2                   # 両端は読める / 読めない


def test_better_when_larger_factor_orders_the_other_way():
    enc = B.encode_barcode1d("FULLSEYE", "code128")
    tr = P.symbol_read_trials(enc, "module_px", np.linspace(1.35, 1.65, 6), trials=12,
                              capture={"gauss_px": 0.8}, level_jitter=0.05, seed=2)
    r = P.symbol_read_pod(tr)
    assert r["method"] == "hitmiss_glm" and r["worse_when_larger"] is False
    assert r["level50"] < r["level90"] < r["level90_95"]          # 保守側は「より大きいモジュール」


def test_complete_separation_returns_the_all_success_demonstration():
    """雑音も揺らぎも無い描画は劣化量だけで読めるかが決まる → 29/29 の論法で返す。"""
    enc = B.encode_barcode1d("4901234567894", "ean13")
    tr = P.symbol_read_trials(enc, "defocus_px", [5.0, 6.0, 9.0, 10.0], trials=29, module_px=3.0,
                              capture={"full_well_e": None, "read_noise_e": 0.0},
                              rotate=0.0, seed=0)
    assert set(np.unique(tr["hit"][tr["level"] <= 6.0])) == {1}
    assert set(np.unique(tr["hit"][tr["level"] >= 9.0])) == {0}
    r = P.symbol_read_pod(tr)
    assert r["method"] == "all_success_demonstration"
    assert r["trials_needed"] == pod.trials_for_all_success(0.90) == 29
    assert r["separation_bracket"] == (6.0, 9.0)
    assert r["level90_95"] == 6.0 and r["level90"] is None


def test_zxing_reader_runs_on_the_same_captures():
    pytest.importorskip("zxingcpp")
    enc = B.encode_barcode1d("4901234567894", "ean13")
    tr = P.symbol_read_trials(enc, "defocus_px", [1.0, 2.0, 12.0], trials=3, module_px=3.0,
                              reader="zxing", seed=0)
    assert tr["reader"] == "zxing"
    assert tr["hit"][tr["level"] == 1.0].all() and not tr["hit"][tr["level"] == 12.0].any()


def test_fail_closed():
    enc = B.encode_barcode1d("12345678", "itf")
    with pytest.raises(ValueError):
        P.symbol_read_trials(enc, "brightness", [1, 2, 3])
    with pytest.raises(ValueError):
        P.symbol_read_trials(enc, "defocus_px", [1, 2])
    with pytest.raises(ValueError):
        P.symbol_read_trials(enc, "defocus_px", [1, 1, 2])
    with pytest.raises(ValueError):
        P.symbol_read_trials(enc, "defocus_px", [1, 2, 3], trials=0)
    with pytest.raises(ValueError):
        P.symbol_read_trials(enc, "ink_gain", [0.1, 0.2, 0.3], render={"ink_gain": 0.1})
    with pytest.raises(ValueError):
        P.symbol_read_trials(enc, "defocus_px", [1, 2, 3], level_jitter=0.9)
    with pytest.raises(ValueError):
        P.symbol_read_pod({"level": []})
    all_read = P.symbol_read_trials(enc, "defocus_px", [0.0, 0.5, 1.0], trials=2)
    with pytest.raises(ValueError):
        P.symbol_read_pod(all_read)                               # 全部読めた = 曲線が立たない
    with pytest.raises(ValueError):
        P.symbol_read(np.ones((10, 10)), reader="ocr")


def test_conflict_is_a_noread_and_is_reported(monkeypatch):
    enc = B.encode_barcode1d("12345678", "itf")
    calls = iter((
        {"ok": True, "text": enc["text"], "error": None, "conflict": False},
        {"ok": True, "text": enc["text"], "error": None, "conflict": True},
        {"ok": True, "text": enc["text"], "error": None, "conflict": False},
    ))
    monkeypatch.setattr(P._sr, "render_symbol", lambda *args, **kwargs: np.ones((2, 2)))
    monkeypatch.setattr(P._sr, "capture_degrade", lambda image, **kwargs: image)
    monkeypatch.setattr(P, "symbol_read", lambda *args, **kwargs: next(calls))
    tr = P.symbol_read_trials(enc, "defocus_px", [1.0, 2.0, 3.0], trials=1, seed=0)
    assert tr["hit"].tolist() == [1, 0, 1]
    assert tr["misread"].tolist() == [0, 0, 0]
    assert tr["noread"].tolist() == [0, 1, 0]
    assert tr["conflict"].tolist() == [0, 1, 0]

    pod_table = {
        "level": np.array([1.0, 1.0, 2.0, 2.0]),
        "hit": np.array([1, 1, 0, 0]),
        "misread": np.zeros(4, dtype=int),
        "noread": np.array([0, 0, 1, 1]),
        "conflict": np.array([0, 0, 1, 1]),
        "worse_when_larger": True,
        "factor": "defocus_px",
    }
    result = P.symbol_read_pod(pod_table)
    assert result["conflict_total"] == 2


def test_same_text_votes_are_not_a_conflict(monkeypatch):
    import symzxing as Z

    monkeypatch.setattr(Z, "read_symbols_zxing", lambda *args, **kwargs: {
        "n": 2, "texts": ["0123456789050", "123456789050"],
        "formats": ["EAN13", "UPCA"],
    })
    result = P.symbol_read(np.ones((10, 10)), "zxing", ("ean13", "upca"))
    assert result["ok"] and not result["conflict"]


def test_real_image_conflict_is_a_noread(monkeypatch):
    """The acceptance repro must exercise barcode1d and the trials classifier."""
    first = B.encode_barcode1d("AAAA", "code39")
    second = B.encode_barcode1d("BBBB", "code39")
    image = _stacked_symbols(first, second)

    low_level = B.read_barcode1d(image, ("code39",))
    assert low_level["conflict"]
    direct = P.symbol_read(image, "barcode1d", ("code39",))
    assert direct["ok"] and direct["conflict"]

    monkeypatch.setattr(P._sr, "render_symbol", lambda *args, **kwargs: image)
    monkeypatch.setattr(P._sr, "capture_degrade", lambda rendered, **kwargs: rendered)
    trials = P.symbol_read_trials(first, "defocus_px", [0.3, 0.4, 0.5], trials=1,
                                  reader="barcode1d", symbologies=("code39",), truth="AAAA",
                                  seed=0)
    assert trials["conflict"].tolist() == [1, 1, 1]
    assert trials["hit"].tolist() == [0, 0, 0]
    assert trials["misread"].tolist() == [0, 0, 0]
    assert trials["noread"].tolist() == [1, 1, 1]
    assert np.all(trials["hit"] + trials["misread"] + trials["noread"] == 1)


def test_real_image_duplicate_labels_are_not_a_conflict():
    symbol = B.encode_barcode1d("AAAA", "code39")
    image = _stacked_symbols(symbol, symbol)
    barcode = P.symbol_read(image, "barcode1d", ("code39",))
    assert barcode["ok"] and barcode["text"] == "AAAA" and not barcode["conflict"]
    zxing = pytest.importorskip("zxingcpp")
    del zxing
    result = P.symbol_read(image, "zxing", ("code39",))
    assert result["ok"] and result["text"] == "AAAA" and not result["conflict"]


def test_real_image_ean_upc_votes_are_same_value(monkeypatch):
    """EAN-13 with a leading zero and its UPC-A form are one decoded value."""
    image = P._sr.render_symbol(B.encode_barcode1d("0123456789050", "ean13"), 4.0)
    monkeypatch.setattr(B, "read_barcode1d", lambda *_args: {
        "text": "123456789050",
        "conflict": True,
        "votes": {"ean13:0123456789050": 1, "upca:123456789050": 1},
    })
    result = P.symbol_read(image, "barcode1d", ("ean13", "upca"))
    assert result["ok"] and not result["conflict"]


@pytest.mark.parametrize(
    "sym,text",
    [("ean13", "4006381333931"), ("upca", "036000291452"),
     ("code128", "FULLSEYE"), ("code39", "FULLSEYE"), ("itf", "12345678")],
)
def test_real_single_barcode_reads_have_no_conflict(sym, text):
    encoded = B.encode_barcode1d(text, sym)
    image = P._sr.render_symbol(encoded, 4.0)
    allowed = ("ean13", "upca") if sym == "upca" else (sym,)
    result = P.symbol_read(image, "barcode1d", allowed)
    expected = text[-12:] if sym == "upca" and len(text) == 13 and text.startswith("0") else text
    assert result["ok"] and result["text"] == expected and not result["conflict"]


@pytest.mark.parametrize("reader", ["qr", "datamatrix"])
def test_real_matrix_reads_ignore_symbologies(reader):
    maker = __import__("qrsym" if reader == "qr" else "dmsym")
    symbol = maker.qr_encode("FULLSEYE") if reader == "qr" else maker.dm_encode("FULLSEYE")
    image = P._sr.render_symbol(symbol, 4.0)
    result = P.symbol_read(image, reader, 7)
    assert result["ok"] and result["text"] == "FULLSEYE" and not result["conflict"]


@pytest.mark.parametrize(
    "reader,symbologies",
    [("zxing", ()), ("zxing", ("ean8",)), ("zxing", ("not-a-zxing-format",)),
     ("zxing", ("qr", "code-128")), ("barcode1d", ("code-128",)),
     ("barcode1d", ())],
)
def test_symbol_read_rejects_empty_or_unknown_symbologies(reader, symbologies):
    with pytest.raises(ValueError):
        P.symbol_read(np.ones((40, 40)), reader, symbologies)


def test_symbol_read_pod_accepts_legacy_table_without_conflict_column():
    table = {
        "level": np.array([1.0, 1.0, 2.0, 2.0]),
        "hit": np.array([1, 1, 0, 0]),
        "misread": np.zeros(4, dtype=int),
        "noread": np.array([0, 0, 1, 1]),
        "worse_when_larger": True,
        "factor": "defocus_px",
    }
    result = P.symbol_read_pod(table)
    assert "conflict_total" not in result
