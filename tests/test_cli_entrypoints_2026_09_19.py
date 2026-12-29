# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""CLI の入口の回帰(GenSpark 第 6 報、2026-09-19): help の CLI 名 / parity の argv 衝突 / samples の既定 /
coverage の同梱データ / 色 backend の名前検査が wheel で fail-open。

配布物では console_script ``fullseye`` が入口で ``imgevolve.py`` は checkout 専用の綴りなのに、help の実行例は
全部 ``py -3.11 imgevolve.py``。``fullseye parity`` はサブコマンド名が ``parity.main()`` の argparse に残って
「unrecognized arguments: parity」。``fullseye coverage`` は wheel に無い ``data/halcon_operators.json`` で
FileNotFoundError。``backends_color._real_ops`` は同じ JSON しか読まず、wheel では空集合 → 名前の門が全部通す。
"""
from __future__ import annotations

import io
import os
import re
import sys
from contextlib import redirect_stdout

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import imgevolve  # noqa: E402


def _help_text(monkeypatch, argv0: str) -> str:
    monkeypatch.setattr(sys, "argv", [argv0, "--help"])
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(SystemExit) as ei:
        imgevolve.main()
    assert ei.value.code == 0
    return buf.getvalue()


def test_help_examples_use_the_installed_cli_name_when_run_as_fullseye(monkeypatch):
    text = _help_text(monkeypatch, "fullseye")
    assert "fullseye ops --search edge" in text
    assert "py -3.11 imgevolve.py ops" not in text
    assert "in a checkout" in text                        # 両方の呼び方を epilog で言う


def test_help_examples_keep_the_checkout_form_when_run_from_the_repo(monkeypatch):
    text = _help_text(monkeypatch, "imgevolve.py")
    assert "py -3.11 imgevolve.py ops --search edge" in text


def test_prog_name_follows_argv0(monkeypatch):
    monkeypatch.setattr(sys, "argv", [r"C:\Python\Scripts\fullseye.exe"])
    assert imgevolve._prog() == "fullseye"
    monkeypatch.setattr(sys, "argv", ["imgevolve.py"])
    assert imgevolve._prog() == "py -3.11 imgevolve.py"


def test_parity_subcommand_resets_argv_before_delegating(monkeypatch):
    import parity
    seen = {}

    def fake_main():
        seen["argv"] = list(sys.argv)
        return 0
    monkeypatch.setattr(parity, "main", fake_main)
    monkeypatch.setattr(sys, "argv", ["fullseye", "parity"])
    assert imgevolve.main() == 0
    assert seen["argv"] == ["parity.py"], seen           # "parity" が残っていれば unrecognized arguments


def test_samples_defaults_to_list(monkeypatch):
    import sample_data as sd
    called = {}
    monkeypatch.setattr(imgevolve, "cmd_samples", lambda a: called.setdefault("action", a.action) or 0)
    monkeypatch.setattr(sys, "argv", ["fullseye", "samples"])
    # set_defaults(fn=cmd_samples) は parser 構築時に束縛されるので main() を経由して action を見る
    ap_action = None
    import argparse
    orig = argparse.ArgumentParser.parse_args

    def spy(self, *a, **k):
        nonlocal ap_action
        ns = orig(self, *a, **k)
        if getattr(ns, "cmd", None) == "samples":
            ap_action = ns.action
            ns.fn = lambda a: 0
        return ns
    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", spy)
    assert imgevolve.main() == 0
    assert ap_action == "list"
    assert hasattr(sd, "__name__")


def test_coverage_explains_the_missing_reference_data_instead_of_crashing(monkeypatch, tmp_path, capsys):
    import honest_summary
    monkeypatch.setattr(honest_summary, "HERE", str(tmp_path))     # wheel 相当: data/ が無い
    assert honest_summary.main() == 0
    out = capsys.readouterr().out
    assert "not shipped" in out and "fullseye ops" in out and "halcon_names_data" in out


def test_registry_does_not_shrink_when_warnings_are_errors():
    """import 時の探針(backends_r3._gate)が pywt の警告を出し、`-W error` では 2 op が黙って消えていた。"""
    import subprocess
    code = "import ops; print(len(ops.REGISTRY))"
    env = dict(os.environ, PYTHONUTF8="1")
    normal = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, env=env)
    strict = subprocess.run([sys.executable, "-W", "error::UserWarning", "-W", "always::ResourceWarning", "-c", code],
                            cwd=ROOT, capture_output=True, text=True, env=env)
    assert normal.returncode == 0 and strict.returncode == 0, (normal.stderr[-500:], strict.stderr[-500:])
    assert normal.stdout.strip() == strict.stdout.strip(), (normal.stdout, strict.stdout)
    assert "Level value" not in strict.stderr and "unclosed file" not in strict.stderr


def test_studio_main_toolbar_has_an_object_name():
    # PySide6 が無い CI でも読める形で: ソースの QToolBar 生成の直後に setObjectName がある
    src = open(os.path.join(ROOT, "studio.py"), encoding="utf-8").read()
    i = src.index("tb = QtWidgets.QToolBar(); tb.setMovable(False)")
    assert 'tb.setObjectName("main_tools")' in src[i:i + 400]


def test_color_backend_name_check_is_fail_closed_without_the_json(monkeypatch, tmp_path):
    import backends_color as C
    from halcon_names_data import HALCON_NAMES
    monkeypatch.setattr(C, "HERE", str(tmp_path))                  # JSON 無し → 出荷名簿へ
    real = C._real_ops()
    assert real and real == set(HALCON_NAMES)
    assert all(d[0] in real for d in C._DEFS)                       # 色 op は全部実在名(門は通す)


def test_version_flag_prints_the_version_and_exits_zero(monkeypatch, capsys):
    import api
    monkeypatch.setattr(sys, "argv", ["fullseye", "--version"])
    with pytest.raises(SystemExit) as ei:
        imgevolve.main()
    assert ei.value.code == 0
    assert api.__version__ in capsys.readouterr().out


def test_runtime_messages_name_the_installed_cli(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["fullseye", "algo", "run", "no_such_algo_xyz", "--seq", "1,2"])
    with pytest.raises(SystemExit) as ei:
        imgevolve.main()
    assert "fullseye algo list" in str(ei.value) and "imgevolve.py" not in str(ei.value)
    monkeypatch.setattr(sys, "argv", ["fullseye", "has", "nosuchop_xyz"])
    rc = imgevolve.main()
    out = capsys.readouterr().out
    assert rc == 1 and "neither an op name" in out and "op_find" in out


def test_empty_operator_name_is_unknown_not_lowpass():
    import numpy as np
    import api
    import fullseye as fs
    assert api.find_op("") is None and api.find_op("   ") is None and api.find_op(None) is None
    img = np.random.default_rng(2).random((8, 8))
    for bad in ("", " ", "\t"):
        with pytest.raises(KeyError, match="unknown operator"):
            fs.apply(img, bad)
        with pytest.raises(KeyError, match="unknown operator"):
            fs.run_pipeline(img, [bad])


def test_narrow_floats_are_upcast_to_the_float64_contract():
    import numpy as np
    import fullseye as fs
    img = np.random.default_rng(2).random((16, 16))
    fs.clear_fallbacks()
    o16 = fs.apply(img.astype(np.float16), "gaussian", on_error="raise")
    o32 = fs.apply(img.astype(np.float32), "gaussian", on_error="raise")
    o64 = fs.apply(img, "gaussian", on_error="raise")
    assert o16.dtype == o32.dtype == np.float64 and o64.dtype == np.float64
    assert np.allclose(o32, o64, atol=1e-6) and np.allclose(o16, o64, atol=2e-3)   # 昇格は無損失、差は入力の量子化だけ
    assert not fs.fallbacks()                                                      # 記録もしない


def test_on_error_message_names_the_default_none():
    import numpy as np
    import fullseye as fs
    with pytest.raises(ValueError, match="or None"):
        fs.apply(np.zeros((4, 4)), "gaussian", on_error="ignore")


def test_generated_python_declares_utf8_because_comments_carry_japanese_op_docs():
    import engine
    eng = engine.FullseyeEngine.from_ops("gaussian,otsu") if hasattr(engine.FullseyeEngine, "from_ops") \
        else engine.FullseyeEngine.from_dict({"name": "p", "stages": [["gaussian", 0.5, 0.5], ["otsu", 0.5, 0.5]]})
    for src in (eng.to_python(), eng.to_python_staged()):
        assert src.splitlines()[0] == "# -*- coding: utf-8 -*-", src.splitlines()[:2]
        compile(src, "<generated>", "exec")


def test_sample_photo_unknown_name_raises_instead_of_killing_the_process():
    import realdata
    import fullseye as fs
    with pytest.raises(realdata.RealDataError, match="未登録"):
        fs.sample_photo("no_such_photo_xyz")
    assert not issubclass(realdata.RealDataError, SystemExit)
    assert "sample_photo" in fs.__all__


def _ops_out(monkeypatch, capsys, *args) -> str:
    monkeypatch.setattr(sys, "argv", ["fullseye", "ops", *args])
    assert imgevolve.main() == 0
    return capsys.readouterr().out


def _assert_a_zero_is_not_a_silent_zero(out: str) -> None:
    """★「0 件」と「0 件に見えているだけ」を区別すること(門の本体)。

    2026-09-25 まで ``fullseye ops --search msa`` は ``0 ops match`` と言い切っていた ——
    台帳には 4 件在るのに。同じ欠陥は ``has`` では 2026-09-20 に、``api.list_ops`` では
    同日に塞がれており、**この一覧だけが 3 面目として残っていた**。
    """
    assert "0 ops match" in out, out[-200:]
    assert "more ops are in the typed ledger" in out, (
        "当たりが台帳に在るのに、一覧が黙って 0 件と答えている: %s" % out[-200:])


def test_a_search_that_only_hits_the_ledger_says_so(monkeypatch, capsys):
    # --image-only is the old image-vocabulary view: a 0 there must still say what it leaves out.
    _assert_a_zero_is_not_a_silent_zero(_ops_out(monkeypatch, capsys, "--search", "msa", "--image-only"))


def test_a_search_looks_in_every_tier_by_default(monkeypatch, capsys):
    """2026-12-18: `ops --search telecentric` said 0 ops match while 7 exist (2,889 of 3,853 ops are typed-ledger).
    A search must find them without a flag. / 検索は旗なしで全層を探す。"""
    out = _ops_out(monkeypatch, capsys, "--search", "telecentric")
    assert "telecentric_lens" in out and "telecentricity_error" in out
    assert "--- 0 ops match ---" not in out
    out = _ops_out(monkeypatch, capsys, "--search", "msa")
    assert "msa_gauge_rr" in out


def test_the_silent_zero_gate_catches_a_listing_that_hides_the_ledger(monkeypatch, capsys):
    """★門を壊して確かめる —— 添え書きを消した出力は落ちること。"""
    out = _ops_out(monkeypatch, capsys, "--search", "msa", "--image-only")
    with pytest.raises(AssertionError):
        _assert_a_zero_is_not_a_silent_zero(out.replace("more ops are in the typed ledger", "(removed)"))


def test_the_ledger_is_reachable_from_the_listing(monkeypatch, capsys):
    out = _ops_out(monkeypatch, capsys, "--search", "msa", "--include-ledger")
    assert "msa_gauge_rr" in out and "4 ops match" in out


def test_the_default_listing_keeps_the_image_vocabulary(monkeypatch, capsys):
    """既定は据え置き —— パイプラインと進化はこの語彙で回る。"""
    import api
    out = _ops_out(monkeypatch, capsys)
    assert "--- %d ops match ---" % len(api.list_ops()) in out


def test_the_listing_and_the_index_agree_when_the_ledger_is_included(monkeypatch, capsys):
    import api
    out = _ops_out(monkeypatch, capsys, "--include-ledger")
    assert "--- %d ops match ---" % len(api.list_ops(include_ledger=True)) in out


def _listed_rows(out: str) -> list:
    """(name, tier) of each op row of `fullseye ops` output."""
    rows = []
    for ln in out.splitlines():
        m = re.match(r"^(\S+)\s.*\[([^/\]]+)/[^\]]*\]\s*$", ln)
        if m:
            rows.append((m.group(1), m.group(2)))
    return rows


@pytest.mark.parametrize("word", ["gaussian", "edge", "threshold"])
def test_a_search_lists_the_image_vocabulary_before_the_ledger(monkeypatch, capsys, word):
    """RV-REG-1 (2026-12-20): once a search looked in every tier, the typed-ledger rows sorted first ("ledger" <
    "nary" < "registry"), so `fullseye ops --search gaussian | head` -- the example in the README and the guide --
    began with 13 ledger rows and showed `gaussian` on row 14. The image vocabulary comes first, in the 1.3.0 order.
    / 画像の語彙を先に、1.3.0 と同じ順で。"""
    rows = _listed_rows(_ops_out(monkeypatch, capsys, "--search", word))
    tiers = [t for _, t in rows]
    assert "ledger" in tiers and tiers[0] != "ledger", rows[:5]
    first_ledger = tiers.index("ledger")
    assert tiers, rows   # the debt gate: a non-empty list before all()
    assert all(t == "ledger" for t in tiers[first_ledger:]), rows
    # The image part is exactly the 1.3.0 view (--image-only), row for row.
    image_only = _listed_rows(_ops_out(monkeypatch, capsys, "--search", word, "--image-only"))
    assert rows[:first_ledger] == image_only


def test_gaussian_is_near_the_top_of_the_guide_example(monkeypatch, capsys):
    """The guide tells a new user to type `fullseye ops --search gaussian`; `gaussian` itself is on the first screen."""
    names = [n for n, _ in _listed_rows(_ops_out(monkeypatch, capsys, "--search", "gaussian"))]
    assert "gaussian" in names[:5], names[:15]


# ---- 1.3.1 review (2026-12-18): the --sort half, the wording of the note, the flags' edges ------------------------ #
# A-2: reverting the --sort part of the every-tier change left this file green, and so did a note that named a flag
# which does not exist. A-3: under --image-only the note told the reader to add --include-ledger / --search, and
# following it printed the same 0 again. The gates below read the note, do what it says, and count the result.
# 添え書きを読み、書かれたとおりに打ち直し、件数が合うことを数える(文面を写すだけの門にしない)。
_OPS_COUNT = re.compile(r"^--- (\d+) ops match ---$", re.M)
_OPS_NOTE = re.compile(
    r"^--- (\d+) more ops are in the typed ledger \(not listed here\); (.+) to list all (\d+)(, or .+)? ---$", re.M)


def _ops_count(out: str) -> int:
    found = _OPS_COUNT.findall(out)
    assert len(found) == 1, out[-300:]
    return int(found[0])


def _ops_note(out: str):
    """``(hidden, step, total)`` of the typed-ledger note, or ``None`` when the listing has no note."""
    found = _OPS_NOTE.findall(out)
    assert len(found) <= 1, out[-400:]
    assert ("typed ledger (not listed here)" in out) == bool(found), "the note changed its form: %s" % out[-300:]
    return (int(found[0][0]), found[0][1], int(found[0][2])) if found else None


def _follow_the_note(args: tuple, step: str) -> tuple:
    """Do literally what the note says to the command line. An unknown instruction fails the test."""
    if step == "remove --image-only":
        assert "--image-only" in args
        return tuple(a for a in args if a != "--image-only")
    if step == "replace --image-only with --include-ledger":
        assert "--image-only" in args
        return tuple("--include-ledger" if a == "--image-only" else a for a in args)
    if step == "add --include-ledger":
        assert "--include-ledger" not in args and "--image-only" not in args
        return args + ("--include-ledger",)
    raise AssertionError("the note names a step this gate does not know: %r" % step)


def test_a_sort_filter_looks_in_every_tier_by_default(monkeypatch, capsys):
    """`ops --sort table`: 432 ops take a table and every one of them is a typed-ledger op. The image vocabulary has
    none, so before 1.3.1 the answer was "0 ops match". / --sort も旗なしで全層を探す。"""
    import api
    expected = len(api.list_ops(sort="table", include_ledger=True))
    assert expected >= 400 and "chief_ray_angle" not in {r["name"] for r in api.list_ops()}
    out = _ops_out(monkeypatch, capsys, "--sort", "table")
    assert "chief_ray_angle" in out and "--- 0 ops match ---" not in out
    assert _ops_count(out) == expected
    assert _ops_note(out) is None                      # nothing is left out, so nothing to add


def test_a_sort_filter_with_image_only_keeps_to_the_image_vocabulary_and_says_so(monkeypatch, capsys):
    import api
    out = _ops_out(monkeypatch, capsys, "--sort", "table", "--image-only")
    assert "chief_ray_angle" not in out and _ops_count(out) == 0
    hidden, step, total = _ops_note(out)
    assert hidden == total == len(api.list_ops(sort="table", include_ledger=True))
    assert step == "remove --image-only"


@pytest.mark.parametrize("args", [
    ("--search", "telecentric", "--image-only"),
    ("--search", "msa", "--image-only"),
    ("--sort", "table", "--image-only"),
    ("--sort", "image", "--image-only"),                # some shown, some hidden: the total is neither
    ("--sort", "image", "--search", "edge", "--image-only"),
    ("--image-only",),
    (),
    ("list",),
    ("--search", "  "),                                 # plain-listing mode, but fewer ops than the index (R2-regress-3)
])
def test_doing_what_the_note_says_lists_the_ops_it_counted(monkeypatch, capsys, args):
    """The note is an instruction. Following it must list exactly the ops it promised, and leave no note behind."""
    out = _ops_out(monkeypatch, capsys, *args)
    shown, note = _ops_count(out), _ops_note(out)
    assert note is not None, "ops are left out and the listing does not say so: %s" % out[-200:]
    hidden, step, total = note
    assert hidden > 0 and total == shown + hidden, (shown, note)
    again = _ops_out(monkeypatch, capsys, *_follow_the_note(args, step))
    assert _ops_count(again) == total, (args, step, again[-200:])
    assert _ops_note(again) is None


def test_the_image_only_note_does_not_send_the_reader_back_to_the_same_answer(monkeypatch, capsys):
    """1.3.1 as first built: `--search telecentric --image-only` said "add --include-ledger ..., or give --search".
    --search was already there, and --include-ledger changed nothing because --image-only wins."""
    import api
    n = len(api.list_ops(search="telecentric", include_ledger=True))
    assert n >= 7
    out = _ops_out(monkeypatch, capsys, "--search", "telecentric", "--image-only")
    assert out.splitlines()[-2:] == [
        "--- 0 ops match ---",
        "--- %d more ops are in the typed ledger (not listed here); remove --image-only to list all %d ---" % (n, n)]
    last = out.splitlines()[-1]
    assert "--include-ledger" not in last and "--search" not in last


def test_the_plain_listing_note_gives_the_total_of_the_index(monkeypatch, capsys):
    import api
    out = _ops_out(monkeypatch, capsys)
    assert _ops_note(out) == (len(api.ledger_rows()), "add --include-ledger", len(api.list_ops(include_ledger=True)))
    assert "or give --search <word> to look in every tier ---" in out.splitlines()[-1]


@pytest.mark.parametrize("args", [
    (),                                                  # the review's A-3 repro: no search word
    ("--sort", "table"),
    ("--search", "msa"),
])
def test_include_ledger_and_image_only_together_are_refused(monkeypatch, capsys, args):
    """The two flags ask for opposite things. --image-only used to win without a word (rc 0).
    Refused before anything is listed, with or without a search word or a sort (R131 R2-tests-1).
    / 逆向きの 2 つの旗は、検索語や --sort の有無にかかわらず、何も並べる前に断る。"""
    monkeypatch.setattr(sys, "argv", ["fullseye", "ops", *args, "--include-ledger", "--image-only"])
    with pytest.raises(SystemExit) as ei:
        imgevolve.main()
    assert ei.value.code == 2
    cap = capsys.readouterr()
    assert cap.out == "", "a refused command line printed a listing: %r" % cap.out[-300:]
    assert "--include-ledger" in cap.err and "--image-only" in cap.err


def test_no_note_when_image_only_leaves_nothing_out(monkeypatch, capsys):
    """`--search otsu --image-only`: every match is in the image vocabulary, so there is nothing to add and no note
    (R131 R2-tests-2). / 省いた当たりが 0 件なら添え書きを出さない。"""
    import api
    assert not [r for r in api.ledger_rows() if "otsu" in api._fold(
        r["name"] + " " + (r["halcon"] or "") + " " + (r["category"] or ""))]
    out = _ops_out(monkeypatch, capsys, "--search", "otsu", "--image-only")
    assert _ops_count(out) > 0 and _ops_note(out) is None
    assert "typed ledger" not in out


def test_a_blank_search_is_the_plain_listing(monkeypatch, capsys):
    """`ops --search " "` listed the image vocabulary in 1.3.0. A blank is not a search word, so it must not switch
    the listing to all 3,853 ops. / 空白だけの検索語は検索として数えない(1.3.0 と同じ一覧)。"""
    import api
    plain = _ops_out(monkeypatch, capsys)
    out = _ops_out(monkeypatch, capsys, "--search", " ")
    assert _ops_count(out) == len(api.list_ops()) == _ops_count(plain)
    assert _ops_note(out) == _ops_note(plain) and _ops_note(out) is not None


def test_the_abbreviation_i_still_means_include_ledger(monkeypatch, capsys):
    """`fullseye ops --i` worked in 1.3.0 (argparse prefix of --include-ledger). The new --image-only made the
    prefix ambiguous (rc 2). / 1.3.0 で通った省略形を通す。"""
    import api
    out = _ops_out(monkeypatch, capsys, "--i")
    assert _ops_count(out) == len(api.list_ops(include_ledger=True)) and _ops_note(out) is None
    out = _ops_out(monkeypatch, capsys, "--im", "--search", "msa")          # the other prefix is --image-only
    assert _ops_count(out) == 0


def _ops_help_blocks(monkeypatch):
    """The `options:` section of `fullseye ops --help`, one entry per option: {option column: its description}.

    COLUMNS is wide so that argparse does not wrap (textwrap may split a word at a hyphen, `typed-` / `ledger`).
    / 折り返しで語が切れないように幅を広げ、旗ごとの説明を取り出す。
    """
    monkeypatch.setenv("COLUMNS", "400")
    monkeypatch.setattr(sys, "argv", ["fullseye", "ops", "--help"])
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(SystemExit) as ei:
        imgevolve.main()
    assert ei.value.code == 0
    lines = buf.getvalue().splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.rstrip() in ("options:", "optional arguments:"))
    blocks, key = {}, None
    for ln in lines[start + 1:]:
        if not ln.strip():
            break
        m = re.match(r"^  (-\S.*?)(?:\s{2,}(\S.*))?$", ln)
        if m:
            key = m.group(1).strip()
            blocks[key] = m.group(2) or ""
        else:
            assert key is not None, ln
            blocks[key] += " " + ln.strip()
    return {k: " ".join(v.split()) for k, v in blocks.items()}


def test_ops_help_describes_every_option(monkeypatch):
    """Each option of `fullseye ops` has its own description, and the description says what the option does.

    A name that is only in the usage line, or a phrase that is somewhere else in the help, does not count (R131
    R2-docs-4: the old checks passed with the two flags' help removed or saying the opposite).
    / 旗ごとの説明の中を見る(usage 行や他の旗の説明に同じ語があっても数えない)。
    """
    blocks = _ops_help_blocks(monkeypatch)
    # Every option is listed, and only these: the kept abbreviation `--i` is not advertised.
    assert set(blocks) == {"-h, --help", "--search SEARCH", "--data-kind DATA_KIND", "--include-ledger", "--image-only"}
    assert blocks, blocks
    assert all(blocks.values()), blocks
    want = {
        "--search SEARCH": ["part of an op name, HALCON name or category", "(case and accents ignored)",
                            "looks in every tier"],
        "--data-kind DATA_KIND": ["input data kind (choices:", " image,", " table,"],
        # English as well as Japanese (CHANGELOG 1.3.1).
        "--include-ledger": ["list the typed-ledger ops too", "(--search and --data-kind already look in every tier)"],
        "--image-only": ["keep to the image vocabulary (registry and n-ary)", "also with --search / --data-kind",
                         "not with --include-ledger"],
    }
    for opt, phrases in want.items():
        for phrase in phrases:
            assert phrase in blocks[opt], (opt, phrase, blocks[opt])
    for opt in ("--search SEARCH", "--include-ledger", "--image-only"):
        assert re.search("[぀-ヿ一-鿿]", blocks[opt]), (opt, blocks[opt])   # the Japanese half
