# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""FIND1 M3(F6): op 1 件の説明を読む入口 ``fullseye help <op>``・``has`` の要約の行・``fullseye.op_assist``。

* ``fullseye help <op>`` は、同梱の索引の全部の op で終了コード 0、要約が空でない(説明は同梱の索引と
  カードから作る。生きた registry に頼らないので、optional の依存が無い環境でも説明は出る)。
* 同名で型違いの op は、全部の版を出す。
* 共有の HALCON 別名は、``api.find_op`` が選ぶ op を先に出し、同じ別名を名乗る他の op を並べる。
* 呼べる op が無い名前(``OP_DISPOSITION`` の参照だけ)と知らない名前は終了コード 1。知らない名前には
  近い名前と探し方の 1 行。推測で別の op の説明を出さない。
* 引数なしの ``fullseye help`` は探し方(``HOW_TO_FIND``)を出して終了コード 0。
* ``fullseye has <op>`` は今の出力の最後に ``summary: ... (details: fullseye help <op>)`` を足す。
* ``fullseye.op_assist`` は台帳・registry・n 項・color の 4 つの層で dict を返す。``opassist.assist`` は
  今までどおり台帳の外を断る(Studio がその断りに頼る)。``parambundle`` のデータ名は変わらない。
"""
from __future__ import annotations

import collections
import io
import json
import os
import subprocess
import sys
from contextlib import redirect_stdout

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import imgevolve  # noqa: E402

INDEX = os.path.join(ROOT, "fullseye", "data", "OP_INDEX.json")


def _index_rows() -> list[dict]:
    with open(INDEX, encoding="utf-8") as fh:
        rows = json.load(fh)["ops"]
    assert len(rows) >= 3853
    return rows


def _help(*argv) -> tuple[int, str]:
    """``fullseye help ...`` を入口(``imgevolve.main``)から呼ぶ。"""
    buf = io.StringIO()
    old = sys.argv
    sys.argv = ["fullseye", "help", *argv]
    try:
        with redirect_stdout(buf):
            rc = imgevolve.main()
    finally:
        sys.argv = old
    return rc, buf.getvalue()


def _help_direct(name: str) -> tuple[int, str]:
    """全数の試験は ``cmd_help`` を直接呼ぶ(argparse を 3,853 回組まない)。"""
    import argparse
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = imgevolve.cmd_help(argparse.Namespace(op=name, json=False))
    return rc, buf.getvalue()


def _summary_lines(out: str) -> list[str]:
    return [line for line in out.splitlines() if line.strip().startswith(("summary:", "要約:"))]


# ---------------------------------------------------------------------------- 全 op
def test_help_every_indexed_op_exits_0_with_a_summary():
    rows = _index_rows()
    bad = []
    for row in rows:
        rc, out = _help_direct(row["name"])
        summaries = [s.split(":", 1)[1].strip() for s in _summary_lines(out)]
        if rc != 0 or not summaries or not all(summaries) or row["name"] not in out:
            bad.append((row["name"], rc, out[:200]))
    assert not bad, "%d of %d ops: %s" % (len(bad), len(rows), bad[:5])


def test_overloaded_names_show_every_variant():
    from fullseye import opsearch as S
    cards = S._load_data(S.PKG_CARDS)["ops"]
    count = collections.Counter(c["name"] for c in cards)
    overloaded = sorted(n for n, k in count.items() if k > 1)
    assert len(overloaded) >= 6, overloaded
    for name in overloaded:
        rc, out = _help_direct(name)
        assert rc == 0, (name, out)
        heads = [line for line in out.splitlines() if line.startswith("IMPLEMENTED")]
        assert len(heads) == count[name], (name, heads)
        # 版ごとに入力の型が違う(同じ版を 2 回出していない)
        assert len(set(heads)) == len(heads), heads


def test_json_flag_returns_every_variant():
    rc, out = _help("highpass", "--json")
    assert rc == 0
    d = json.loads(out)
    assert d["found"] is True and d["name"] == "highpass"
    assert len(d["variants"]) >= 2
    assert all(v["summary"] for v in d["variants"])


# ---------------------------------------------------------------------------- 別名・層
def test_shared_halcon_alias_lists_the_other_ops():
    import api
    rc, out = _help("edges_image")
    assert rc == 0
    # edges_image は op 名そのものでもある。名前が勝ち、同じ HALCON 名を名乗る他の op を並べる。
    assert out.splitlines()[0].startswith("IMPLEMENTED")
    assert "name=%s" % api.find_op("edges_image").name in out
    others = [r["name"] for r in _index_rows() if r.get("halcon") == "edges_image" and r["name"] != "edges_image"]
    assert len(others) >= 6
    for name in others:
        assert name in out, name


def test_halcon_alias_that_is_not_an_op_name():
    import api
    rows = _index_rows()
    names = {r["name"] for r in rows}
    shared = collections.defaultdict(list)
    for r in rows:
        if r.get("halcon") and r["halcon"] not in names:
            shared[r["halcon"]].append(r["name"])
    alias = next(a for a, ops in sorted(shared.items()) if len(ops) > 1 and api.find_op(a) is not None)
    rc, out = _help(alias)
    assert rc == 0, out
    first = api.find_op(alias).name
    heads = [line for line in out.splitlines() if line.startswith("IMPLEMENTED")]
    assert heads and "name=%s " % first in heads[0] + " ", out[:300]   # find_op が選ぶ op が先
    assert "HALCON name %s" % alias in out
    assert len(shared[alias]) >= 1, alias
    for name in shared[alias]:
        assert name in out


def test_algo_tier_name():
    rc, out = _help("quicksort")
    assert rc == 0
    assert "tier=algo" in out
    assert _summary_lines(out)


def test_canonical_alias_resolves():
    import opnames
    alias, target = next(iter(sorted(opnames.REGISTRY_ALIASES.items())))
    rc, out = _help(alias)
    assert rc == 0
    assert "name=%s" % target in out


# ---------------------------------------------------------------------------- 無い名前
def test_unknown_name_exits_1_with_near_names_and_how_to_search():
    rc, out = _help("telecentric_lense")
    assert rc == 1
    assert "unknown op: telecentric_lense" in out
    assert "telecentric_lens" in out           # 近い名前
    assert "ops --search" in out               # 探し方
    assert "IMPLEMENTED" not in out            # 推測で別の op の説明を出さない


@pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, "docs", "OP_DISPOSITION.json")),
                    reason="OP_DISPOSITION.json is in a checkout only")
def test_reference_only_name_exits_1():
    with open(os.path.join(ROOT, "docs", "OP_DISPOSITION.json"), encoding="utf-8") as fh:
        disp = json.load(fh)["dispositions"]
    names = {r["name"] for r in _index_rows()}
    ref = sorted(n for n, d in disp.items() if n not in names and d.get("status") != "implemented")
    assert ref
    rc, out = _help(ref[0])
    assert rc == 1, out
    assert "NOT genuinely implemented" in out
    assert "IMPLEMENTED" not in out.replace("NOT genuinely implemented", "")


def test_op_not_available_here_still_explains_and_exits_0(monkeypatch):
    from fullseye import opdiscover
    name = next(r["name"] for r in _index_rows() if r["tier"] == "registry")
    monkeypatch.setattr(opdiscover, "_registered_names", lambda: frozenset())
    rc, out = _help(name)
    assert rc == 0
    assert out.splitlines()[0].startswith("NOT AVAILABLE in this environment")
    assert _summary_lines(out)


def test_no_argument_prints_how_to_find_and_exits_0():
    from fullseye import opdiscover
    rc, out = _help()
    assert rc == 0
    for key in ("where", "words", "then", "zero"):
        text = opdiscover.HOW_TO_FIND[key]
        assert text.en in out or text.ja in out, key
    assert "fullseye help <op>" in out


# ---------------------------------------------------------------------------- has・ops の締め
def test_has_adds_one_summary_line_and_keeps_the_rest(monkeypatch, capsys):
    for name, rc_expected in (("gauss_filter", 0), ("telecentric_lens", 0), ("add_image", 0)):
        monkeypatch.setattr(sys, "argv", ["fullseye", "has", name])
        assert imgevolve.main() == rc_expected
        lines = capsys.readouterr().out.splitlines()
        assert lines[0].startswith("IMPLEMENTED")
        # 名前か HALCON 名で当たった op ごとに 1 行(gauss_filter は HALCON 名を共有する 3 本)。要約の行は最後にまとめる。
        hit_names = list(dict.fromkeys(line.split("name=", 1)[1].split()[0] for line in lines
                                       if line.startswith("IMPLEMENTED")))
        summary = [line for line in lines if line.startswith("  summary: ")]
        assert len(summary) == len(hit_names), (hit_names, summary)
        assert lines[-len(summary):] == summary
        assert any(s.endswith("(details: fullseye help %s)" % name) for s in summary)
        assert [s.rsplit("help ", 1)[1].rstrip(")") for s in summary] == hit_names


def test_has_unknown_has_no_summary_line(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["fullseye", "has", "zzzz_not_an_op"])
    assert imgevolve.main() == 1
    assert "summary:" not in capsys.readouterr().out


def test_ops_search_next_line_points_to_help(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["fullseye", "ops", "--search", "telecentric"])
    assert imgevolve.main() == 0
    assert capsys.readouterr().out.splitlines()[-1] == "--- next: fullseye help <op> ---"


# ---------------------------------------------------------------------------- 実物の子プロセス
@pytest.mark.parametrize("name,rc_expected", [("gauss_filter", 0), ("telecentric_lens", 0), ("add_image", 0),
                                              ("access_channel", 0), ("highpass", 0), ("no_such_op_xyz", 1)])
def test_help_in_a_subprocess(name, rc_expected):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", QT_QPA_PLATFORM="offscreen")
    p = subprocess.run([sys.executable, os.path.join(ROOT, "imgevolve.py"), "help", name],
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=600, cwd=ROOT)
    assert p.returncode == rc_expected, (p.stdout[-400:], p.stderr[-800:])
    if rc_expected == 0:
        assert _summary_lines(p.stdout)


# ---------------------------------------------------------------------------- op_assist
def test_op_assist_answers_every_tier():
    import fullseye
    rows = _index_rows()
    for tier in ("ledger", "registry", "nary", "color"):
        name = next(r["name"] for r in rows if r["tier"] == tier)
        info = fullseye.op_assist(name, measure=False)
        assert info["op"] == name and info["tier"] == tier, (tier, info.get("tier"))
        assert info["summary"] and info["call"], (tier, info)
        for key in ("ledger", "module", "category", "doc", "params", "presets", "inputs", "next", "preflight",
                    "accepts"):
            assert key in info, (tier, key)
        if tier != "ledger":
            assert info["ledger"] is None
            assert [p["name"] for p in info["params"]] == ["a", "b"]
            assert len(info["params"]) == 2
            assert all(p["kind"] == "number" for p in info["params"])
            assert not any(p.get("kind") == "data" for p in info["params"])


def test_op_assist_unknown_name_still_raises():
    import fullseye
    with pytest.raises(ValueError, match="unknown op"):
        fullseye.op_assist("zzzz_not_an_op", measure=False)


def test_opassist_assist_still_refuses_the_registry():
    """Studio の ``opassist_html`` は ``opassist.assist`` の ValueError に頼る(変えない)。"""
    import opassist
    with pytest.raises(ValueError):
        opassist.assist("gaussian", measure=False)
    assert opassist.assist("telecentric_lens", measure=False)["ledger"]


def test_parambundle_data_names_unchanged_for_registry_ops():
    import inspect
    import fullseye
    from fullseye import parambundle
    for name in ("gauss_filter", "add_image", "threshold"):
        fn = getattr(fullseye, name, None) or (lambda img, a=0.5, b=0.5: img)
        sig = inspect.signature(fn)
        expected = {p for p in sig.parameters if p in parambundle._DATA_ARG_NAMES}
        assert parambundle._auto_data_names(name, sig) == expected, name
