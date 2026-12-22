# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""ISO 21920 の数え方の粗さ(``profile_params_21920``)と既定の設定クラス(``roughness_setting_class``)(2026-12-22)。

真値は手で作った断面: 0 の上に、区間ごとに山 +a_i と谷 −b_i を 1 点ずつ置く(Σa = Σb で平均 0)。ISO 21920 では
Rp・Rv・Rz は区間の平均、Ra・Rq・Rt は評価長さ全体。既定の設定クラスの表は公開の解説の値を手で写した物と比べる。
"""
import math
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import opsroughness  # noqa: E402
import roughness as R  # noqa: E402

A = [1.0e-3, 2.0e-3, 3.0e-3, 4.0e-3, 5.0e-3]      # 区間ごとの山 [mm]
B = [3.0e-3, 3.0e-3, 3.0e-3, 3.0e-3, 3.0e-3]      # 区間ごとの谷 [mm](Σ が同じ)


def _profile(extra=0):
    seg = 160                                    # 0.08 mm / 0.0005 mm
    p = np.zeros(seg * 5 + extra)
    for i, (a, b) in enumerate(zip(A, B)):
        p[i * seg + 40] = a
        p[i * seg + 120] = -b
    return p


def test_section_and_evaluation_length_parameters():
    r = R.profile_params_21920(_profile(), dx=0.0005, nic=0.08, nis=0.0025)
    n = 800
    assert r["Rp"] == pytest.approx(np.mean(A), abs=1e-15)
    assert r["Rv"] == pytest.approx(np.mean(B), abs=1e-15)
    assert r["Rz"] == pytest.approx(np.mean(A) + np.mean(B), abs=1e-15)
    assert r["Rt"] == pytest.approx(max(A) + max(B), abs=1e-15)
    assert r["Ra"] == pytest.approx((sum(A) + sum(B)) / n, abs=1e-15)
    assert r["Rq"] == pytest.approx(math.sqrt((sum(x * x for x in A) + sum(x * x for x in B)) / n), abs=1e-15)
    s = r["settings"]
    assert (s["Nic"], s["lsc"], s["nsc"], s["le"], s["Nis"], s["standard"]) == (0.08, 0.08, 5, 0.4, 0.0025,
                                                                                    "ISO 21920-2")
    assert r["setting_class"] == "Sc1" and r["dx_exceeds_class_max"] is False


def test_differs_from_the_iso_4287_counting_only_in_rp_rv():
    p = _profile()
    a = R.profile_params_21920(p, dx=0.0005, nic=0.08)
    b = R.profile_params(p, dx=0.0005, n_sampling=5)
    assert a["Ra"] == pytest.approx(b["Ra"]) and a["Rq"] == pytest.approx(b["Rq"]) and a["Rt"] == pytest.approx(b["Rt"])
    assert b["Rp"] == pytest.approx(max(A)) and a["Rp"] == pytest.approx(np.mean(A))      # profile_params は変えない


def test_only_the_evaluation_length_is_used():
    p = _profile(extra=37)
    p[-1] = 1.0                                   # 評価長さの外の大きな山は数えない
    r = R.profile_params_21920(p, dx=0.0005, nic=0.08)
    assert r["Rt"] == pytest.approx(max(A) + max(B))


def test_coarse_sampling_is_flagged_against_the_class():
    p = np.zeros(5 * 80)
    p[10], p[50] = 1e-3, -1e-3
    r = R.profile_params_21920(p, dx=0.001, nic=0.08)          # Sc1 の最大の標本間隔 0.0005 mm を超える
    assert r["setting_class"] == "Sc1" and r["dx_exceeds_class_max"] is True
    r2 = R.profile_params_21920(np.tile([0.0, 1e-3, 0.0, -1e-3], 125), dx=0.0005, nic=0.05)
    assert "setting_class" not in r2


def test_setting_class_table_and_choice():
    want = {"Sc1": (0.0025, 0.08, 0.4, 0.0005), "Sc2": (0.0025, 0.25, 1.25, 0.0005), "Sc3": (0.0025, 0.8, 4.0, 0.0005),
            "Sc4": (0.008, 2.5, 12.5, 0.0015), "Sc5": (0.025, 8.0, 40.0, 0.005)}
    for name, (nis, nic, le, dxm) in want.items():
        c = R.ROUGHNESS_SETTING_CLASSES[name]
        assert (c["Nis"], c["Nic"], c["nsc"] * c["Nic"], c["dx_max"]) == pytest.approx((nis, nic, le, dxm))
    assert R.roughness_setting_class(Ra=1e-3)["class"] == "Sc3"
    assert R.roughness_setting_class(Ra=2e-3)["class"] == "Sc3"          # 上限は含む
    assert R.roughness_setting_class(Ra=2.1e-3)["class"] == "Sc4"
    assert R.roughness_setting_class(Rz=0.5e-3)["class"] == "Sc2"
    assert R.roughness_setting_class(Ra=1e-3, Rz=0.02)["class"] == "Sc4"  # 粗い方
    assert R.roughness_setting_class(Ra=0.5)["class"] == "Sc5"
    c = R.roughness_setting_class(Ra=1e-5)
    assert (c["class"], c["le"], c["lsc"]) == ("Sc1", pytest.approx(0.4), 0.08)


@pytest.mark.parametrize("kw", [
    dict(p=np.zeros(800), dx=0.0005, nic=0.08),                         # 平坦
    dict(p=_profile(), dx=0.0005, nic=0.0013),                          # 区間が 4 点未満
    dict(p=_profile(), dx=0.0005, nic=0.08025),                         # 整数の点にならない
    dict(p=_profile()[:700], dx=0.0005, nic=0.08),                      # 評価長さに足りない
    dict(p=_profile(), dx=0.0005, nic=0.08, nis=0.1),                   # nis ≥ nic
    dict(p=_profile(), dx=0.0005, nic=-1.0),
    dict(p=_profile(), dx=0.0005, nic=0.08, nsc=0),
])
def test_bad_inputs_are_refused(kw):
    with pytest.raises(ValueError):
        R.profile_params_21920(**kw)


def test_setting_class_refuses_bad_values():
    for kw in ({}, {"Ra": -1.0}, {"Rz": float("nan")}, {"Ra": "x"}):
        with pytest.raises(ValueError):
            R.roughness_setting_class(**kw)


def test_registered():
    ops = opsroughness.list_ops() if hasattr(opsroughness, "list_ops") else list(opsroughness.OPSROUGHNESS)
    assert {"profile_params_21920", "roughness_setting_class"} <= set(ops)
