"""例の頁の無い op が増えない門(2026-12-22)/ The number of ops without an example page never grows.

作者の決定: 1.5.0 は例の頁の無い op が 0 になるまで出さない。そこまでの途中は「天井」で守る:
``CEILING`` は今の数で、頁を足したらこの数を下げる(上げる変更は門を緩めることなので、理由を commit に書く)。
op を足したのに頁を書かなければ、数が天井を越えて落ちる。

Author's decision: 1.5.0 ships only when no op lacks an example page. Until then a ceiling guards the
count: ``CEILING`` is today's number and is lowered as pages land. Adding an op without a page pushes
the count above the ceiling and fails this test.
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import op_examples_inventory as inv  # noqa: E402

#: 例の頁の無い op の数の天井(OP_CARDS の行で数える)。1.5.0 で 0。
#: Ceiling on ops without an example page (OP_CARDS rows). Must reach 0 for 1.5.0.
CEILING = 3849


def _rows():
    rows, pages = inv.build_rows(material=False)
    return rows, pages


def test_count_is_under_the_ceiling():
    rows, _pages = _rows()
    assert len(rows) >= 3000, len(rows)               # 空の帳簿で通さない / never vacuous
    missing = inv.missing(rows)
    assert len(missing) <= CEILING, (len(missing), CEILING, sorted(r["name"] for r in missing)[:20])


def test_every_page_names_a_real_op():
    rows, pages = _rows()
    assert len(pages) >= 10, len(pages)
    names = {r["name"] for r in rows}
    orphan = sorted(set(pages) - names)
    assert not orphan, orphan
    covered = [r for r in rows if r["page"]]
    assert len(covered) >= len(pages), (len(covered), len(pages))
    assert len(inv.missing(rows)) == len(rows) - len(covered)


def test_check_fails_above_the_ceiling_and_passes_at_it(capsys):
    rows, _pages = _rows()
    n = len(inv.missing(rows))
    assert inv.main(["--check", "--max", str(n)]) == 0
    assert inv.main(["--check", "--max", str(n - 1)]) == 1
    out = capsys.readouterr().out
    assert "FAIL: %d ops lack an example page" % n in out


def test_every_card_row_has_a_family():
    rows, _pages = _rows()
    nofam = [r["name"] for r in rows if r["family"] == "(no note)"]
    assert not nofam, nofam[:20]
    fams = {r["family"] for r in rows}
    assert "optics" in fams and len(fams) >= 20, sorted(fams)
    # 光学が先頭 / optics is worked first
    order = inv.family_order({f: 1 for f in fams})
    assert order[0] == "optics", order[:3]


def test_tier_follows_the_material():
    base = {"tests_standalone_assert": 0, "poc": [], "tests": 0, "doc_example": False}
    assert inv.tier(dict(base)) == "C"
    assert inv.tier(dict(base, poc=["examples/x"])) == "B"
    assert inv.tier(dict(base, tests=2)) == "B"
    assert inv.tier(dict(base, doc_example=True)) == "B"
    assert inv.tier(dict(base, tests=1, tests_standalone_assert=1)) == "A"


def test_categories_split_one_family_and_add_up():
    rows, _pages = _rows()
    optics = [r for r in rows if r["family"] == "optics"]
    cats = inv.categories(rows, "optics")
    assert len(cats) >= 10, len(cats)
    assert sum(c["ops"] for c in cats) == len(optics)
    assert sum(c["with_page"] for c in cats) == sum(r["page"] for r in optics)
    assert sum(c["A"] + c["B"] + c["C"] for c in cats) == len(optics)
    # 試験を走査していなければ段 A は無い(B は docstring の >>> だけ)/ no tier A without the test scan
    assert sum(c["A"] for c in cats) == 0


def test_a_page_for_an_unknown_op_fails_the_check(tmp_path, monkeypatch, capsys):
    # 名前を打ち間違えた頁は、どの op の頁にも数えずに門を落とす / a misnamed page fails the gate
    for f in pathlib.Path(inv.PAGES).glob("*.md"):
        (tmp_path / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "no_such_op_xyz.md").write_text(
        "# no_such_op_xyz\n\nop: `nowhere.no_such_op_xyz` · 例 1 本\n\n```python\nassert True\n```\n",
        encoding="utf-8")
    monkeypatch.setattr(inv, "PAGES", str(tmp_path))
    assert inv.main(["--check"]) == 1
    assert "orphan page (no such op in OP_CARDS): no_such_op_xyz" in capsys.readouterr().out


def test_a_new_page_lowers_the_count(tmp_path, monkeypatch):
    rows, pages = _rows()
    before = len(inv.missing(rows))
    name = next(r["name"] for r in rows if not r["page"])
    for f in pathlib.Path(inv.PAGES).glob("*.md"):
        (tmp_path / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / (name + ".md")).write_text("# %s\n\nop: `m.%s`\n" % (name, name), encoding="utf-8")
    monkeypatch.setattr(inv, "PAGES", str(tmp_path))
    rows2, pages2 = _rows()
    assert len(pages2) == len(pages) + 1
    shared = sum(1 for r in rows if r["name"] == name)     # 同じ名前の行は 1 枚で全部埋まる
    assert len(inv.missing(rows2)) == before - shared
