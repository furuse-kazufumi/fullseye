"""``fullseye ops --search`` with no name match, and ``fullseye search``: answers by meaning, never a bare zero."""
import re
import sys

import pytest

import imgevolve

CASES = [("円の直径を測る", "fit_circle_xld", "名前では一致なし。意味の近い機能:"),
         ("remove noise", "median_image", "No name matches. Functions close in meaning:"),
         ("count cells", "blob_count", "No name matches. Functions close in meaning:")]


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["fullseye", *argv])
    rc = imgevolve.main()
    return rc, capsys.readouterr().out


def _names(out):
    return re.findall(r"^(\w+)  \S+ -> \S+$", out, re.M)


@pytest.mark.parametrize("query, name, header", CASES)
def test_no_name_match_goes_on_with_the_meaning(monkeypatch, capsys, query, name, header):
    rc, out = _run(monkeypatch, capsys, "ops", "--search", query)
    lines = out.splitlines()
    assert rc == 0 and lines[:2] == ["--- 0 ops match ---", header]
    assert name in _names(out) and len(_names(out)) == 5
    assert "fullseye.apply(" in out or "fullseye.op_run(" in out


@pytest.mark.parametrize("query, name, header", CASES)
def test_the_new_command_gives_the_same_rows(monkeypatch, capsys, query, name, header):
    ops = _run(monkeypatch, capsys, "ops", "--search", query)[1].splitlines()
    rc, out = _run(monkeypatch, capsys, "search", *query.split())
    assert rc == 0 and out.splitlines()[1:] == ops[2:]
    assert "一致なし" not in out and "No name" not in out


def test_a_name_match_says_nothing_about_meaning(monkeypatch, capsys):
    out = _run(monkeypatch, capsys, "ops", "--search", "gaussian")[1]
    assert re.search(r"^--- [1-9]\d* ops match ---$", out.splitlines()[-1]) and "meaning" not in out


def test_filters_stay_in_force(monkeypatch, capsys):
    image = {r["name"] for r in imgevolve._all_ops()}
    names = _names(_run(monkeypatch, capsys, "ops", "--search", "remove noise", "--image-only")[1])
    assert names and set(names) <= image
    out = _run(monkeypatch, capsys, "ops", "--search", "count cells", "--data-kind", "region")[1]
    assert _names(out) and not re.search(r"^\w+  (?!region |any )\S+ -> ", out, re.M)


def test_nothing_found_says_so(monkeypatch, capsys):
    rc, out = _run(monkeypatch, capsys, "search", "zzqqxx")
    assert rc == 1 and out == "No function close in meaning either. Try other words.\n"


def test_the_help_uses_the_word_data_kinds():
    assert "Data kinds: image" in imgevolve.__doc__ and "Sorts:" not in imgevolve.__doc__
