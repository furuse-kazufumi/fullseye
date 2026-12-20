# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""FIND1 M1: ``fullseye ops --search`` の名前の段(REVIEW 131 の A-5・A-6、名前の書き方の違い)。

* A-6: ``--search "telecentric lens"`` と ``--search "  telecentric  "`` が 0 件だった
  (``telecentric_lens`` は在る)。空白・ハイフン・CamelCase・詰めた形・単複で書いた名前も当てる。
* A-5: ``--sort IMAGE`` が 571 件、``--sort image`` が 973 件だった(台帳の ``image2d`` が落ちた)。
* 今の規則(畳んだ問い全体が「名前 HALCON 名 分類」の部分文字列)で当たる op は、今と同じ並びで先に出る。
  新しい照合で増える行はその後ろ。``--- N ops match ---`` は 1 本だけで、N は印字した op の行の数。
* ``--name-only`` を受ける(説明の段を足す区切りで、その段を省く旗)。

今の規則の式は、この試験の中に核を使わずに写して比べる(核と同じ式を核で検算しない)。
"""
from __future__ import annotations

import os
import re
import sys
import unicodedata

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import imgevolve  # noqa: E402

_OPS_COUNT = re.compile(r"^--- (\d+) ops match ---$", re.M)


def _ops_out(monkeypatch, capsys, *args) -> str:
    monkeypatch.setattr(sys, "argv", ["fullseye", "ops", *args])
    assert imgevolve.main() == 0
    return capsys.readouterr().out


def _ops_count(out: str) -> int:
    found = _OPS_COUNT.findall(out)
    assert len(found) == 1, out[-300:]
    return int(found[0])


def _op_lines(out: str) -> list[str]:
    """op の行(``--- ... ---`` の行の前まで)。"""
    lines = []
    for line in out.splitlines():
        if line.startswith("--- "):
            break
        lines.append(line)
    return lines


def _names(out: str) -> list[str]:
    return [line.split(" ", 1)[0] for line in _op_lines(out)]


def _fold(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", str(text)) if not unicodedata.combining(ch)).casefold()


def _old_hits(query: str) -> list[str]:
    """1.3.1 の ``cmd_ops`` の照合と並び(全層の検索)を写した物。"""
    import api
    rows = imgevolve._all_ops() + api.ledger_rows()
    kw = _fold(query)
    out = []
    for r in sorted(rows, key=lambda r: (r["tier"], r["in_sort"] or "", r["name"])):
        if not kw or kw in _fold(r["name"] + " " + (r["halcon"] or "") + " " + (r["category"] or "")):
            out.append(r["name"])
    return out


# ---------------------------------------------------------------- A-6 と名前の書き方
@pytest.mark.parametrize("query", ["telecentric lens", "telecentric-lens", "TelecentricLens", "telecentriclens",
                                   "  telecentric_lens  ", "Telecentric Lens"])
def test_two_word_and_other_spellings_find_the_op(monkeypatch, capsys, query):
    out = _ops_out(monkeypatch, capsys, "--search", query)
    names = _names(out)
    assert "telecentric_lens" in names, out[-400:]
    assert _ops_count(out) == len(names)


def test_surrounding_blanks_do_not_change_the_answer(monkeypatch, capsys):
    plain = _names(_ops_out(monkeypatch, capsys, "--search", "telecentric"))
    padded = _names(_ops_out(monkeypatch, capsys, "--search", "  telecentric  "))
    assert plain and set(plain) <= set(padded)


@pytest.mark.parametrize("query, op", [
    ("gauss filter", "gauss_filter"), ("gauss-filter", "gauss_filter"), ("GaussFilter", "gauss_filter"),
    ("gaussfilter", "gauss_filter"), ("fill holes", "fill_holes"), ("FillHoles", "fill_holes"),
])
def test_name_spellings_find_the_op(monkeypatch, capsys, query, op):
    assert op in _names(_ops_out(monkeypatch, capsys, "--search", query))


# ---------------------------------------------------------------- 今の規則の当たりは今の並びで先
@pytest.mark.parametrize("query", ["gauss", "edge", "otsu", "ÖTSU", "msa", "telecentric", "lens", "filter", "threshold",
                                   "fill_holes", "optics", "edges", "lines", "contours", "images"])
def test_legacy_hits_come_first_in_the_old_order(monkeypatch, capsys, query):
    old = _old_hits(query)
    for args in (("--search", query), ("--search", query, "--name-only")):
        names = _names(_ops_out(monkeypatch, capsys, *args))
        assert names[:len(old)] == old, (args, [n for n in old if n not in names][:5])
        assert len(set(names)) == len(names)                         # 同じ行を 2 度出さない


@pytest.mark.parametrize("query", ["edges", "lines", "contours", "images"])
def test_plurals_add_rows_after_the_old_ones(monkeypatch, capsys, query):
    """複数形の問いは単数形の名前にも当たる(新しい行)。今の当たりの後ろに並ぶ。"""
    old = _old_hits(query)
    names = _names(_ops_out(monkeypatch, capsys, "--search", query))
    assert old and len(names) > len(old) and names[:len(old)] == old


def test_new_rows_follow_with_the_exact_name_first(monkeypatch, capsys):
    out = _ops_out(monkeypatch, capsys, "--search", "gauss filter")
    names = _names(out)
    old = _old_hits("gauss filter")
    assert names[:len(old)] == old
    assert names[len(old)] == "gauss_filter"                         # 新しい当たりの中では名前そのものが先頭


@pytest.mark.parametrize("query, op", [("central moments", "central_moments"), ("image entropy", "image_entropy"),
                                       ("shape mean", "shape_mean")])
def test_old_hits_stay_ahead_of_a_new_exact_name(monkeypatch, capsys, query, op):
    """今の規則の当たりがある問いで、名前そのもの(新しい照合)は今の当たりの直後に出る(前へは割り込まない)。"""
    old = _old_hits(query)
    names = _names(_ops_out(monkeypatch, capsys, "--search", query))
    assert old and op not in old
    assert names[:len(old)] == old and names[len(old)] == op


def test_the_plain_listing_is_unchanged(monkeypatch, capsys):
    out = _ops_out(monkeypatch, capsys)
    rows = sorted(imgevolve._all_ops(), key=lambda r: (r["tier"], r["in_sort"] or "", r["name"]))
    want = ["%-26s %-8s->%-8s  halcon=%-24s [%s/%s]"
            % (r["name"], r["in_sort"] or "-", r["out_sort"] or "-", r["halcon"] or "-", r["tier"], r["category"])
            for r in rows]
    assert _op_lines(out) == want


def test_row_line_is_one_function():
    r = {"name": "gauss_filter", "in_sort": "image", "out_sort": "image", "halcon": "gauss_filter",
         "tier": "registry", "category": "filter"}
    line = imgevolve._ops_row_line(r)
    assert line == "%-26s %-8s->%-8s  halcon=%-24s [%s/%s]" % ("gauss_filter", "image", "image", "gauss_filter",
                                                                  "registry", "filter")
    assert imgevolve._ops_row_line(r, " (x)") == line + " (x)"


# ---------------------------------------------------------------- A-5
def test_sort_is_compared_in_its_canonical_form(monkeypatch, capsys):
    lower = _ops_count(_ops_out(monkeypatch, capsys, "--sort", "image"))
    upper = _ops_count(_ops_out(monkeypatch, capsys, "--sort", "IMAGE"))
    mixed = _ops_count(_ops_out(monkeypatch, capsys, "--sort", "Image"))
    assert lower == upper == mixed > 571


def test_sort_with_a_search_keeps_the_canonical_form(monkeypatch, capsys):
    a = _names(_ops_out(monkeypatch, capsys, "--search", "gauss", "--sort", "image"))
    b = _names(_ops_out(monkeypatch, capsys, "--search", "gauss", "--sort", "IMAGE"))
    assert a == b and a


# ---------------------------------------------------------------- --image-only と添え書き
def test_image_only_note_counts_the_new_name_matches(monkeypatch, capsys):
    """``--image-only`` の添え書きの件数は、旗を外した時に実際に出る件数(新しい照合の当たりを含む)。"""
    out = _ops_out(monkeypatch, capsys, "--search", "telecentric lens", "--image-only")
    shown = _ops_count(out)
    note = re.search(r"--- (\d+) more ops are in the typed ledger \(not listed here\); remove --image-only "
                     r"to list all (\d+) ---", out)
    assert note, out[-300:]
    total = _ops_count(_ops_out(monkeypatch, capsys, "--search", "telecentric lens"))
    assert int(note.group(2)) == total == shown + int(note.group(1))


def test_name_only_is_accepted_and_names_are_the_same(monkeypatch, capsys):
    a = _names(_ops_out(monkeypatch, capsys, "--search", "telecentric lens", "--name-only"))
    assert "telecentric_lens" in a


# ---------------------------------------------------------------- 名前の 3 形(抜き取り。全数は記録の台本)
def _sample_names(step: int = 32) -> list[str]:
    import json

    import fullseye
    with open(os.path.join(os.path.dirname(fullseye.__file__), "data", "OP_INDEX.json"), encoding="utf-8") as fh:
        names = sorted(r["name"] for r in json.load(fh)["ops"])
    assert len(names) >= 3853
    return names[::step]


def test_three_name_forms_are_found_sampled(monkeypatch, capsys):
    missed = []
    for n in _sample_names():
        for form in (n, n.replace("_", " "), n.replace("_", "-")):
            if n not in _names(_ops_out(monkeypatch, capsys, "--search", form, "--name-only")):
                missed.append(form)
    assert not missed, missed[:10]


# ================================================================ M2: 説明の段・関数の段・締めの 1 行・--limit
_DESC_HEAD = re.compile(r"^--- (\d+) more by description \(ranked(?:; (\d+) index rows matched a word; --limit N for more)?\) ---$")
_FUNC_HEAD = re.compile(r"^--- (\d+) functions callable as fullseye\.<name> \(not typed ops; they do not go in a pipeline\)"
                        r"(?:; \d+ of \d+ shown)? ---$")


def _sections(out: str) -> dict:
    """出力を段に分ける: name(名前の段の行)・count・desc_head・desc(行)・func_head・func(行)・last。"""
    lines = out.splitlines()
    sec = {"name": [], "desc": [], "func": [], "desc_head": None, "func_head": None, "count": None,
           "last": lines[-1] if lines else ""}
    where = "name"
    for ln in lines:
        if _OPS_COUNT.match(ln):
            sec["count"], where = ln, "after"
        elif _DESC_HEAD.match(ln):
            sec["desc_head"], where = ln, "desc"
        elif _FUNC_HEAD.match(ln):
            sec["func_head"], where = ln, "func"
        elif ln.startswith("--- "):
            where = "after"
        elif where in ("name", "desc", "func"):
            sec[where].append(ln)
    return sec


def test_description_stage_follows_the_name_stage(monkeypatch, capsys):
    out = _ops_out(monkeypatch, capsys, "--search", "telecentric lens")
    s = _sections(out)
    names = [ln.split(" ", 1)[0] for ln in s["name"]]
    desc = [ln.split(" ", 1)[0] for ln in s["desc"]]
    assert "telecentric_lens" in names and _ops_count(out) == len(names)
    assert s["desc_head"] and int(_DESC_HEAD.match(s["desc_head"]).group(1)) == len(desc) > 0
    assert not set(desc) & set(names)                                  # 名前の段の行を 2 度出さない
    assert len(s["desc"]) > 0
    assert all("  # " in ln for ln in s["desc"])                       # 説明の段の行は要約つき
    assert s["last"] == "--- next: fullseye help <op> ---"
    assert out.index(s["count"]) < out.index(s["desc_head"])


def test_the_count_line_is_the_name_stage_only(monkeypatch, capsys):
    out = _ops_out(monkeypatch, capsys, "--search", "edge detection")
    s = _sections(out)
    assert _ops_count(out) == len(s["name"])
    assert len(_OPS_COUNT.findall(out)) == 1


def test_limit_bounds_the_description_stage(monkeypatch, capsys):
    s3 = _sections(_ops_out(monkeypatch, capsys, "--search", "edge detection", "--limit", "3"))
    s10 = _sections(_ops_out(monkeypatch, capsys, "--search", "edge detection"))
    assert len(s3["desc"]) == 3 and len(s10["desc"]) == 10
    assert [ln.split(" ", 1)[0] for ln in s3["desc"]] == [ln.split(" ", 1)[0] for ln in s10["desc"]][:3]
    assert "--limit N for more" in s3["desc_head"]


@pytest.mark.parametrize("bad", ["0", "-1", "x", "1.5"])
def test_limit_must_be_a_positive_int(monkeypatch, capsys, bad):
    monkeypatch.setattr(sys, "argv", ["fullseye", "ops", "--search", "edge", "--limit", bad])
    with pytest.raises(SystemExit) as ei:
        imgevolve.main()
    assert ei.value.code == 2


@pytest.mark.parametrize("flag", ["--name-only", "--image-only"])
def test_name_only_and_image_only_skip_the_description_and_function_stages(monkeypatch, capsys, flag):
    def boom(*a, **k):
        raise AssertionError("the description index must not be read")
    from fullseye import opsearch
    monkeypatch.setattr(opsearch, "search_ops", boom)
    out = _ops_out(monkeypatch, capsys, "--search", "telecentric lens", flag)
    s = _sections(out)
    assert s["desc_head"] is None and s["func_head"] is None and not s["desc"]


def test_name_only_output_is_the_name_stage_and_the_closing_line(monkeypatch, capsys):
    out = _ops_out(monkeypatch, capsys, "--search", "telecentric lens", "--name-only")
    lines = out.splitlines()
    assert lines[-2] == "--- %d ops match ---" % (len(lines) - 2)
    assert lines[-1] == "--- next: fullseye help <op> ---"


def test_functions_outside_the_index_are_listed_with_their_mark(monkeypatch, capsys):
    out = _ops_out(monkeypatch, capsys, "--search", "connection opts")
    s = _sections(out)
    assert s["func_head"], out[-600:]
    assert s["func"][0].split(" ", 1)[0] == "connection_opts"
    assert len(s["func"]) > 0
    assert all("fullseye." in ln and "(...)" in ln for ln in s["func"])
    assert s["last"] == "--- next: fullseye help <op> ---"


@pytest.mark.parametrize("lang", ["en", "ja"])
def test_zero_hits_say_what_to_try_and_never_that_the_op_is_absent(monkeypatch, capsys, lang):
    from fullseye import opdiscover as od
    monkeypatch.setenv("FULLSEYE_LANG", lang)
    out = _ops_out(monkeypatch, capsys, "--search", "zzzzqqxxv", "--sort", "image")
    lines = out.splitlines()
    assert "--- 0 ops match ---" in lines
    last = lines[-1]
    assert last.startswith("--- ") and last.endswith(" ---") and '"zzzzqqxxv"' in last and "--sort image" in last
    assert od.HOW_TO_FIND["zero"].in_lang(lang) in last


def test_zero_hits_with_image_only_names_the_filter_and_says_only_names_were_searched(monkeypatch, capsys):
    monkeypatch.setenv("FULLSEYE_LANG", "en")
    out = _ops_out(monkeypatch, capsys, "--search", "zzzzqqxxv", "--image-only")
    last = out.splitlines()[-1]
    assert "--image-only" in last and "no op name matched" in last and "typed ledger" not in out


def test_a_failed_description_search_is_not_reported_as_zero(monkeypatch, capsys):
    from fullseye import opsearch

    def broken(*a, **k):
        raise OSError("index unreadable")
    monkeypatch.setattr(opsearch, "search_ops", broken)
    monkeypatch.setenv("FULLSEYE_LANG", "en")
    out = _ops_out(monkeypatch, capsys, "--search", "zzzzqqxxv")
    assert "--- description search did not run: OSError: index unreadable ---" in out
    assert "or description matched" not in out
    out = _ops_out(monkeypatch, capsys, "--search", "telecentric lens")
    assert "--- description search did not run: OSError: index unreadable ---" in out
    assert out.splitlines()[-1] == "--- next: fullseye help <op> ---"


def test_the_search_help_mentions_the_description_stage(monkeypatch, capsys):
    monkeypatch.setenv("COLUMNS", "400")
    monkeypatch.setattr(sys, "argv", ["fullseye", "ops", "--help"])
    with pytest.raises(SystemExit):
        imgevolve.main()
    text = " ".join(capsys.readouterr().out.split())
    assert "then ops whose description matches (Japanese or English; --name-only to skip)" in text
    assert "--limit" in text
