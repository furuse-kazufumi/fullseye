# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""型付き台帳の**全 op**(索引の ledger 層、0.6.0 で 2,130 本、1.3.1 で 2,889 本)に契約の門を立てる。

★2026-10-11: 変異探針(わざと壊した op を各層へ差し込み、どのテストが捕まえるかを
数えた)で、**tb_* に橋の無い台帳 op はほぼ無検査**だと分かった。橋のある op は橋経由で
13 の門(test_op_contracts / test_op_probe_ledger / 決定性 / liveness …)に掛かるが、
橋の無い op(``opsspc`` の table→table、``ops3d`` / ``measure3d`` …)は、例外を投げても、
NaN を返しても、宣言と違う sort を返しても、種なし乱数で毎回違っても**スイート全体が緑**
だった。3-D 台帳に在ったのは「生の例外」と「宣言 out 型」の 2 本だけ。

ここでは全台帳 op を、宣言 in sort から作った代表入力(連鎖ファザーの生成器・
``OP_ARG_BUILDERS``・型の不動点閉包をそのまま再利用)で呼び、4 つの契約を見る:

1. 例外を投げない(``ValueError`` は型つきの拒否として別勘定 ``refused``)
2. 数値の出力が有限(``NONFINITE_BY_CONTRACT`` は契約として免除)
3. 出力が宣言 out sort の述語(``TYPE_CHECKS``)を通る
4. 同じ入力の 2 回の呼び出しが同じ値を返す(決定的)

★**一括修正はしない。** 既存 op の違反は ``docs/LEDGER_CONTRACT_DEBT.json`` に契約ごと・
理由の区分つきで固定し、(a) 台帳に無い op が違反したら落ちる、(b) 台帳に在る op が
通るようになったら落ちる(= 台帳は縮むしかない)。``docs/VACUOUS_ASSERTION_DEBT.json``
と同じラチェット。直したら ``py -3.11 tools/ledger_contracts.py --write`` で台帳を下げる。

★**環境で台帳が変わらないこと。** optional backend が無い環境(CI の py3.10 / 3.12 は
torch も open3d も無い)で ``ImportError`` / ``NotImplementedError`` になる op は
``skip``(理由つき)で、合格にも失格にも数えない。台帳に在る op が skip になっても
「直った」とは見なさない。
"""
from __future__ import annotations

import json
import os
import sys
import time

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

lc = pytest.importorskip(
    "ledger_contracts", reason="tools/ledger_contracts.py が読めない(探針の正本)")
lg = pytest.importorskip(
    "ledger_gaps", reason="tools/ledger_gaps.py が読めない(空入力・効かないノブの探針)")

#: 実際に呼べた(値を返した or 契約違反として判定まで進んだ)op の下限。
#: このコミット時点の実測から少し下げた床。範囲が黙って縮むのを止めるためのもの。
#: 実測 2026-10-11: 手元(全 optional あり)1,919 / CI py3.10・3.12 相当(torch・open3d・
#: sklearn … を import で塞いで再現)1,884。違いは torch が要る 29 op とその下流 8 op が
#: skip になる分だけ(判定が skip 以外へ動いた op は 0)。床はその下に置く。
#: ★同日の 2 回目: 探針側の builder(``ledger_contracts.probe_builders``)で 2,055 / CI 相当
#: 2,019 に上がったので床も上げた(床を据え置くと、builder が黙って外れても気づけない)。
EXECUTED_FLOOR = 2000

@pytest.fixture(scope="module")
def probe():
    # ★空入力(h)と効かないノブ(f)の探針は**同じ 1 回の探針に相乗り**させる
    #   (引数と結果を使い回す)。別モジュールで回し直すとスイートが 50 s 余分にかかる。
    t0 = time.perf_counter()
    v = lc.run(hooks=lg.hooks())
    return v, time.perf_counter() - t0


@pytest.fixture(scope="module")
def debt():
    with open(lc.DEBT, encoding="utf-8") as f:
        return json.load(f)["debt"]


def _index_ledger_count():
    with open(os.path.join(ROOT, "docs", "OP_INDEX.json"), encoding="utf-8") as f:
        return sum(1 for r in json.load(f)["ops"] if r.get("tier") == "ledger")


# --------------------------------------------------------------------------- #
def test_scope_is_the_whole_ledger_tier(probe, capsys):
    """探針が判定した op の数 == 索引の ledger 層の数(黙って範囲を縮めない)。

    数えるのは**配布物の側**(``docs/OP_INDEX.json`` と ``api.ledger_rows``)から。
    探針が自分で範囲を読むと、範囲ごと縮んでも門は緑のままになる。
    """
    verdict, sec = probe
    import api
    names = {r["name"] for r in api.ledger_rows()}
    assert set(verdict) == names, {"not_probed": sorted(names - set(verdict))[:20],
                                   "not_in_index": sorted(set(verdict) - names)[:20]}
    assert len(verdict) == _index_ledger_count(), (len(verdict), _index_ledger_count())
    executed = lc.executed(verdict)
    with capsys.disabled():
        print("\n== 台帳契約の門: %.1f s\n%s\n   値を返した op %d"
              % (sec, lc.summary(verdict), len(executed)))
        skipped = sorted(n for n, v in verdict.items() if v["status"] == "skip")
        if skipped:
            print("   optional backend が無く判定しなかった op %d 本: %s"
                  % (len(skipped), ", ".join(skipped[:30])))
    assert len(executed) >= EXECUTED_FLOOR, (
        "値を返すところまで届いた台帳 op が床 %d を割った: %d"
        % (EXECUTED_FLOOR, len(executed)))


def test_no_new_contract_violation(probe, debt):
    """台帳(``LEDGER_CONTRACT_DEBT.json``)に無い違反が出たら落ちる。

    落ちたら**新しく書いた op を直す**(台帳に足すのではない)。探針の入力が本当に
    その op にとって不正なら、``chain_fuzz.OP_ARG_BUILDERS`` / ``OP_PARAM_HINTS`` に
    正しい入力を足すのが筋。
    """
    verdict, _ = probe
    new = lc.new_violations(verdict, debt)
    assert not new, ("台帳に無い契約違反(新規):\n" + "\n".join(
        "  [%s] %s: %s" % (c, n, d) for c, n, d in new[:60]))


def test_the_debt_only_shrinks(probe, debt):
    """台帳に在るのに、その契約を**通った** op があれば落ちる(直したら台帳から消す)。

    skip(この環境に backend が無い)は「通った」に数えない —— 環境差で台帳が
    揺れないように。
    """
    verdict, _ = probe
    stale = lc.stale_debt(verdict, debt)
    assert not stale, ("台帳に在るが、もうその契約を破っていない(台帳から消すこと。"
                       "py -3.11 tools/ledger_contracts.py --write):\n" + "\n".join(
                           "  [%s] %s -> %s" % s for s in stale[:60]))


def test_every_debt_row_has_a_known_reason(debt):
    """台帳の各行は契約名の下にあり、理由の区分(文字列)を持つ。空の台帳は失格。"""
    assert set(debt) == set(lc.CHECKS), sorted(set(debt) ^ set(lc.CHECKS))
    rows = [(c, n, r) for c in debt for n, r in debt[c].items()]
    assert rows, "台帳が空 —— 空の台帳はこの門を素通りさせるので失格にする"
    bad = [(c, n, r) for c, n, r in rows if not lc.known_category(c, r)]
    assert not bad, bad[:20]


def test_none_and_volatile_contracts_are_exact(probe):
    """None を契約として許す op・決定性から外す欄は、**ちょうど実在するものだけ**。

    ``NONE_BY_CONTRACT`` に載っているのに値を返した op は表から消す(載せたままだと、
    いつか本当に None を返すようになっても素通りする)。backend 欠落の skip は別扱い。
    """
    verdict, _ = probe
    import api
    names = {r["name"] for r in api.ledger_rows()}
    assert set(lc.NONE_BY_CONTRACT) <= names, sorted(set(lc.NONE_BY_CONTRACT) - names)
    assert set(lc.VOLATILE_FIELDS) <= names, sorted(set(lc.VOLATILE_FIELDS) - names)
    stale = sorted(n for n in lc.NONE_BY_CONTRACT
                   if verdict[n]["status"] != "skip" and not verdict[n].get("returned_none"))
    assert not stale, "NONE_BY_CONTRACT に在るが None を返さなかった op: %s" % stale
    for n, why in lc.NONE_BY_CONTRACT.items():
        assert isinstance(why, str) and len(why) > 20, n


# --------------------------------------------------------------------------- #
# 門を壊して確かめる                                                            #
# --------------------------------------------------------------------------- #
def _raise(x):
    raise TypeError("fake op broke")


def _nan(x):
    out = np.asarray(x, dtype=float).copy()
    out[0, 0] = np.nan
    return out


def _wrong_sort(x):
    return "not an image"


def _random(x):
    return np.asarray(x, dtype=float) + np.random.default_rng().random(np.shape(x))


def _global_random(x):
    return np.asarray(x, dtype=float) + np.random.random(np.shape(x))


def _refuse(x):
    raise ValueError("fake op refuses this input")


def _missing_backend(x):
    raise ImportError("fake op needs the optional torch")


def _good(x):
    return np.asarray(x, dtype=float) * 0.5


def _none(x):
    return None


def _timed(x):
    import time as _t
    return {"value": np.asarray(x, dtype=float) * 2.0, "seconds": _t.perf_counter()}


_FAKES = {
    "zz_fake_raise": (_raise, ("fail", ["raises"])),
    "zz_fake_nan": (_nan, ("fail", ["nonfinite"])),
    "zz_fake_wrong_sort": (_wrong_sort, ("fail", ["sort"])),
    "zz_fake_random": (_random, ("fail", ["nondeterministic"])),
    "zz_fake_global_random": (_global_random, ("fail", ["nondeterministic"])),
    "zz_fake_refuse": (_refuse, ("fail", ["refused"])),
    "zz_fake_missing_backend": (_missing_backend, ("skip", None)),
    "zz_fake_good": (_good, ("ok", None)),
    "zz_fake_none": (_none, ("fail", ["sort"])),
    "zz_fake_none_by_contract": (_none, ("ok", None)),
    "zz_fake_timed": (_timed, ("fail", ["nondeterministic"])),
    "zz_fake_timed_volatile": (_timed, ("ok", None)),
}


def test_each_check_catches_a_planted_broken_op(monkeypatch):
    """★わざと壊した偽 op を**本物の台帳表へ**差し込み、各契約が捕まえることを見る。

    偽 op は索引の列挙(``api.ledger_rows``)を通って探針に届くので、「列挙に載る」
    ことと「各検査が鳴る」ことを同時に確かめる。健全な対照(``zz_fake_good``)が
    ok であること、backend 欠落が skip(失格ではない)であることも見る —— 片方だけ
    では、常に鳴る門でも常に黙る門でも通ってしまう。
    """
    import ops3d
    # 契約の表に載せた偽 op だけが通ることも見る(表の外の None / 時刻は落ちる)
    monkeypatch.setitem(lc.NONE_BY_CONTRACT, "zz_fake_none_by_contract", "a fake in-place op for this test")
    monkeypatch.setitem(lc.VOLATILE_FIELDS, "zz_fake_timed_volatile", ("seconds",))
    for name, (fn, _) in _FAKES.items():
        out = "table" if name.startswith("zz_fake_timed") else "image2d"
        monkeypatch.setitem(ops3d.OPS3D, name, {"in": ["image2d"], "out": out,
                                                "category": "fake", "func": fn})
    ops = [o for o in lc.ledger_ops() if o[0] in _FAKES]
    assert sorted(o[0] for o in ops) == sorted(_FAKES), "偽 op が索引の列挙に載らない"
    verdict = lc.run(ops=ops)
    for name, (_, (status, checks)) in _FAKES.items():
        v = verdict[name]
        assert v["status"] == status, (name, v)
        if checks is not None:
            assert v["check"] == checks, (name, v)
    cats = lc.debt_from(verdict)
    assert cats["raises"]["zz_fake_raise"] == "raw_TypeError"
    assert cats["nondeterministic"]["zz_fake_random"] == "fresh_state"
    assert cats["nondeterministic"]["zz_fake_global_random"] == "global_rng"
    # ラチェットも鳴る: 空の台帳に対して 6 件が「新規」、skip と ok は数えない
    empty = {c: {} for c in lc.CHECKS}
    assert sorted(n for _, n, _ in lc.new_violations(verdict, empty)) == sorted(
        n for n, (_, (s, _)) in _FAKES.items() if s == "fail")
    # 台帳に載せたまま直した(= 通る)op は stale、skip の op は stale にしない
    listed = {c: {} for c in lc.CHECKS}
    listed["raises"]["zz_fake_good"] = "raw_TypeError"
    listed["raises"]["zz_fake_missing_backend"] = "raw_TypeError"
    assert [s[1] for s in lc.stale_debt(verdict, listed)] == ["zz_fake_good"]


def test_value_helpers_compare_and_scan_structurally():
    """決定性と有限性の判定器そのもの(dict / list / 物体の属性まで見る)。"""
    class Box:
        def __init__(self, v):
            self.v = v
    assert lc.same({"a": np.array([1.0, np.nan])}, {"a": np.array([1.0, np.nan])}) is True
    assert lc.same([1.0, 2.0], [1.0, 2.5]) is False
    assert lc.same(Box(np.zeros(3)), Box(np.ones(3))) is False
    assert lc.same(np.zeros(3, np.float32), np.zeros(3, np.float64)) is False
    assert lc.nonfinite({"x": [1.0, Box(np.array([np.inf]))]})
    assert lc.nonfinite(float("nan"))
    assert not lc.nonfinite({"x": [1, 2.0, "nan", Box(np.zeros(2))]})


# --------------------------------------------------------------------------- #
# (h) 空入力 / (f) 効かないノブ —— tools/ledger_gaps.py、台帳 docs/LEDGER_GAP_DEBT.json  #
# --------------------------------------------------------------------------- #
#: 判定まで届いた数の床(2026-10-11 実測: 手元 1,641 op / 3,117 ノブ。CI 相当 —— torch などを
#: import で塞いだ実行 —— で 1,605 op / 3,062 ノブ)。範囲が黙って縮むのを止める。
EMPTY_JUDGED_FLOOR = 1550
KNOB_PARAMS_FLOOR = 2950
_PROBE_GAPS = ("empty_input", "dead_knob")


@pytest.fixture(scope="module")
def gaps(probe):
    verdict, _ = probe
    found, scope = lg.observed(verdict, descriptions=False)
    return verdict, found, scope


def test_gap_probes_reach_their_scope(gaps, capsys):
    """空入力とノブの探針が届いた数(床つき)を出す。

    ★2026-10-12 方針 A: 空入力に黙って値を返す op は門(``silent_on_empty``)になった。
    ここでは「拒否を約束した数」と「空なら空を返すと理由つきで書いた数」の床を見る
    (読み取りの正規表現が壊れて 0 になると、門ごと素通りになるので)。
    """
    _verdict, found, scope = gaps
    e, k = scope["empty_input"], scope["dead_knob"]
    with capsys.disabled():
        print("\n== 空入力: 判定 %d op(拒否を約束 %d・空なら空と明記 %d)/ 約束なしで黙って値を返す %d op"
              % (e["judged"], e["promised"], e["accepted"], e["returned_unpromised"]))
        print("== ノブ: %d op / %d 個(効く %d・効かない %d・測れない %d)、重くて振らない op %d"
              % (k["ops"], k["params"], k["live"], k["dead"], k["unmeasured"], k["slow_ops"]))
    assert e["judged"] >= EMPTY_JUDGED_FLOOR, e
    assert e["promised"] >= 90, ("docstring が空入力の拒否を約束する op の検出が少なすぎる"
                                  "(探す正規表現が壊れていないか): %s" % e)
    # 2026-10-12 実測: 拒否の約束 396 本・空なら空の明記 43 本(手元)。CI 相当では torch が要る op が
    # skip になるので少し下に床を置く
    assert e["promised"] >= 350, e
    assert e["accepted"] >= 35, ("「空の入力は空を返す(理由: …)」の読み取りが少なすぎる: %s" % e)
    assert k["params"] >= KNOB_PARAMS_FLOOR, k
    assert set(lg.KNOB_SKIP_SLOW) <= set(_verdict), sorted(set(lg.KNOB_SKIP_SLOW) - set(_verdict))


def test_no_new_empty_input_or_dead_knob_gap(gaps):
    """台帳に無い空入力の約束違反・効かないノブが出たら落ちる(直すのは新しく書いた側)。"""
    _verdict, found, _scope = gaps
    new = lg.new_gaps(found, lg.load_debt(), gaps=_PROBE_GAPS)
    assert not new, "台帳に無い gap(新規):\n" + "\n".join("  [%s] %s: %s" % g for g in new[:60])


def test_the_gap_debt_only_shrinks(gaps):
    """台帳に在るのに、もう破っていない行があれば落ちる(``tools/ledger_gaps.py --write``)。

    backend 欠落で判定されなかった op の行は残す(環境で台帳が揺れないように)。
    """
    verdict, found, _scope = gaps
    stale = lg.stale_gaps(found, lg.load_debt(), verdict, gaps=_PROBE_GAPS)
    assert not stale, "台帳に在るがもう破っていない:\n" + "\n".join("  [%s] %s -> %s" % s for s in stale[:60])


def _promises_but_returns(x):
    """Sum the samples. Raises ``ValueError`` on an empty input."""
    return float(np.sum(x))


def _promises_and_refuses(x):
    """Sum the samples. Raises ``ValueError`` on an empty input."""
    x = np.asarray(x)
    if x.size == 0:
        raise ValueError("empty input")
    return float(np.sum(x))


def _silent_on_empty(x):
    """Sum the samples of the input array (no statement about empty input at all)."""
    return float(np.sum(x))


def _accepts_and_returns(x):
    """Sum the samples.

    Empty input (``x`` with 0 elements) returns an empty result (reason: a planted control).
    """
    return float(np.sum(x))


def _accepts_but_refuses(x):
    """Sum the samples.

    空の入力(``x`` が 0 要素)は空を返す(理由: 植えた対照)。
    """
    x = np.asarray(x)
    if x.size == 0:
        raise ValueError("empty input")
    return float(np.sum(x))


def _raw_on_empty(x):
    """Return the first sample of the input array (no statement about empty input)."""
    return float(np.asarray(x)[0])


def _refuses_without_saying(x):
    """Sum the samples of the input array (the guard below is not mentioned here)."""
    x = np.asarray(x)
    if x.size == 0:
        raise ValueError("x is empty")
    return float(np.sum(x))


def _dead_knob(x, gain=2.0):
    """Scale the input -- but the gain is never applied (a planted dead knob).

    Empty input (``x`` with 0 elements) returns an empty result (reason: element-wise).
    """
    return np.asarray(x, dtype=float) * 1.0


def _live_knob(x, gain=2.0):
    """Scale the input by ``gain`` (a live knob).

    Empty input (``x`` with 0 elements) returns an empty result (reason: element-wise).
    """
    return np.asarray(x, dtype=float) * gain


def test_gap_probes_catch_planted_ops(monkeypatch):
    """★偽 op を本物の台帳表へ差して、空入力とノブの判定が鳴ることを見る(鳴らない対照も)。"""
    import ops3d
    fakes = {
        "zz_gap_promise_broken": (_promises_but_returns, "measurement"),
        "zz_gap_promise_kept": (_promises_and_refuses, "measurement"),
        "zz_gap_silent": (_silent_on_empty, "measurement"),
        "zz_gap_accept_kept": (_accepts_and_returns, "measurement"),
        "zz_gap_accept_broken": (_accepts_but_refuses, "measurement"),
        "zz_gap_raw": (_raw_on_empty, "measurement"),
        "zz_gap_refuses_quietly": (_refuses_without_saying, "measurement"),
        "zz_gap_dead_knob": (_dead_knob, "signal"),
        "zz_gap_live_knob": (_live_knob, "signal"),
    }
    for name, (fn, out) in fakes.items():
        monkeypatch.setitem(ops3d.OPS3D, name, {"in": ["signal"], "out": out,
                                                "category": "fake", "func": fn})
    ops = [o for o in lc.ledger_ops() if o[0] in fakes]
    assert len(ops) == len(fakes)
    verdict = lc.run(ops=ops, hooks=lg.hooks())
    found, scope = lg.observed(verdict, descriptions=False)
    # ★2026-10-12 方針 A: 黙って値を返す op(zz_gap_silent)と生の例外(zz_gap_raw)も門になった。
    #   「空なら空」と書いて値を返す op・書かずに ValueError で断る op は通る
    assert found["empty_input"] == {"zz_gap_promise_broken": "returns_on_empty",
                                    "zz_gap_silent": "silent_on_empty",
                                    "zz_gap_accept_broken": "accept_promise_broken",
                                    "zz_gap_raw": "raw_IndexError"}, found["empty_input"]
    assert scope["empty_input"]["returned_unpromised"] == 1          # zz_gap_silent だけ
    assert scope["empty_input"]["accepted"] == 4                    # accept_* 2 本 + ノブの 2 本
    assert "zz_gap_dead_knob.gain" in found["dead_knob"], found["dead_knob"]
    assert not any(k.startswith("zz_gap_live_knob.") for k in found["dead_knob"])
    assert verdict["zz_gap_live_knob"]["gaps"]["knobs"] == {"gain": "live"}
    # ラチェットも鳴る: 空の台帳に対して新規、直った行は stale
    empty = {g: {} for g in lg.GAPS}
    assert {k for _g, k, _c in lg.new_gaps(found, empty, gaps=_PROBE_GAPS)} == {
        "zz_gap_promise_broken", "zz_gap_silent", "zz_gap_accept_broken", "zz_gap_raw",
        "zz_gap_dead_knob.gain"}
    listed = {g: {} for g in lg.GAPS}
    listed["dead_knob"]["zz_gap_live_knob.gain"] = "other"
    assert [s[1] for s in lg.stale_gaps(found, listed, verdict, gaps=_PROBE_GAPS)] == ["zz_gap_live_knob.gain"]


def test_empty_promise_reader_and_knob_variants():
    """約束の読み取り(空間・空気は「空」ではない)と、ノブの振り方の単体。"""
    assert lg.promises_empty_refusal("**Raises** ``ValueError``: a non-1-D / empty signal.")
    assert lg.promises_empty_refusal("ValueError: 点群が空")
    assert lg.promises_empty_refusal("空なら ValueError")
    assert not lg.promises_empty_refusal("空間フィルタ。範囲外は ValueError")
    assert not lg.promises_empty_refusal("空全体が飛んだ写真を拒む")
    assert not lg.promises_empty_refusal("Returns the mean of the samples.")
    # 2026-10-11 の初版はこの 2 型を読み違えて 10 件を誤検出した(10 件とも)
    assert not lg.promises_empty_refusal(
        "Raises: ValueError: 形状不正、または pts0 が非空なのに pts1 が空。", "pts0", ["pts1"])
    assert not lg.promises_empty_refusal("``radius <= 0`` は ValueError、空入力は空を返す。")
    assert not lg.promises_empty_refusal("a NaN raises ``ValueError``; empty signal -> zeros.")
    # 第 1 引数を名指しした約束は、別の引数についての「空でも例外は出ない」より強い
    assert lg.promises_empty_refusal(
        "空の入力(``vertices`` が 0 要素)は ValueError。(面 ``faces`` が空なら例外は出さない)",
        "vertices", ["faces"])
    # 「空なら空を返す」の明記は、第 1 引数を名指しし、理由を添えたものだけ数える(方針 A、2026-10-12)
    assert lg.documents_empty_result("空の入力(``pts`` が 0 要素)は空を返す(理由: 前段が空を出す)。", "pts")
    assert lg.documents_empty_result(
        "Empty input (``y`` with 0 elements) returns an empty result (reason: HALCON parity).", "y")
    assert not lg.documents_empty_result("空の入力(``pts`` が 0 要素)は空を返す。", "pts")        # 理由が無い
    assert not lg.documents_empty_result(
        "空の入力(``pts`` が 0 要素)は空を返す(理由: x)。", "other")                           # 別の引数
    assert not lg.documents_empty_result("対が 1 つも無ければ空 list(例外にはしない)。", "img")  # 結果の話
    assert not lg.promises_empty_refusal(
        "空の入力(``pts`` が 0 要素)は空を返す(理由: 前段が空を出す)。", "pts", [])
    assert lg.knob_variants(4) == [2, 8] and lg.knob_variants(0) == [1, 2]
    assert lg.knob_variants(0.3) == [0.15, 0.6] and lg.knob_variants(0.0) == [0.5, 1.0]
    assert lg.knob_variants(True) == [] and lg.knob_variants(float("inf")) == []
    assert lg.empty_like(np.ones((4, 3))).shape == (0, 3) and lg.empty_like({"a": 1}) == {}
    assert lg.empty_like(3.0) is None
