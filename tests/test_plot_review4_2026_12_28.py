"""What the review before 1.3.11 found: the last line of an instrument file, the side of an alarm, one form of ``shown`` in the answers of MCP."""
import json
import math

import pytest

import fullseye_plot as fp
from spc import spc_ewma, spc_xbar_r

TIMES = "".join("2026-07-11 10:0%d,%d,passed\n" % (i, 10 + 2 * i) for i in range(4))
NUMBERS = "".join("%d,%d,passed\n" % (i + 1, 10 + 2 * i) for i in range(4))
PARTS = "".join("Bore %s,%d,passed\n" % ("ABCD"[i], 10 + 2 * i) for i in range(4))


def read(tmp_path, rows, last, **o):
    path = tmp_path / "m.csv"
    path.write_text("Key,Width,Note\n" + rows + last, encoding="utf-8")
    return fp.plot(path, "individuals", value="Width", names="Key", **o)


@pytest.mark.parametrize("rows", [TIMES, NUMBERS])
@pytest.mark.parametrize("last", ["Export complete,,\n", "測定完了,,\n", "Messung beendet,,\n", "End of data,,\n"])
def test_a_remark_in_the_form_of_a_row_is_no_measurement(tmp_path, rows, last):
    p = read(tmp_path, rows, last)
    assert len(p.table["value"]) == 4 and p.facts["read"]["skipped"] == ["6: %s (footer)" % last.split(",")[0]]
    assert last.split(",")[0] in p.notes[0]


@pytest.mark.parametrize("rows, last, note", [
    (PARTS, "Bore E,,\n", False), (PARTS, "Spare,,\n", False), (PARTS, "Export complete,,\n", True), (PARTS, "End,,\n", True), (NUMBERS, "Blank,,\n", True),
    (NUMBERS, "R5,,\n", True), (NUMBERS, "5,,\n", False), (TIMES, "2026-07-11 10:04,,\n", False), (NUMBERS, "Export complete,,see log\n", False)])
def test_a_name_without_a_value_stays_a_row(tmp_path, rows, last, note):
    p = read(tmp_path, rows, last)
    assert len(p.table["value"]) == 5 and p.table["value"][-1] is None
    assert any("skip_footer=1" in n for n in p.notes) == note
    if note:
        assert len(read(tmp_path, rows, last, skip_footer=1).table["value"]) == 4


def test_a_remark_between_the_rows_stays(tmp_path):
    assert len(read(tmp_path, TIMES, "Export complete,,\n2026-07-11 10:08,11,passed\n").table["value"]) == 6


@pytest.mark.parametrize("values, target", [([9, 9, 9, 14, 16, 18, 2, 1, 0, 0, 0], 9.0), ([1e6 + v for v in (0, 1, 0, -6, -8, -9, 5, 12, 14)], 1e6)])
def test_the_side_of_an_alarm_comes_from_spc(values, target):
    facts = spc_ewma(values, target, lam=0.4, L=2.0, sigma=1.5)
    p = fp.plot(values, "ewma", target=target, lam=0.4, width=2.0, sigma=1.5)
    above = [o["row"] for o in p.outside if "above the upper limit" in o["reasons"]]
    below = [o["row"] for o in p.outside if "below the lower limit" in o["reasons"]]
    assert above == facts["alarms_above"] and sorted(above + below) == facts["alarms"] and above and below
    assert [i for i in above if facts["z"][i] <= facts["ucl"][i]] == []


def test_an_alarm_below_a_rounded_mean_is_not_called_above(monkeypatch):
    import spc
    plain = spc.spc_ewma
    monkeypatch.setattr(spc, "spc_ewma", lambda *a, **k: {**plain(*a, **k), "alarms": [2], "alarms_above": []})
    p = fp.plot([4.0, 5.0, 7.0, 4.0], "ewma", target=5.0, sigma=2.0)       # what spc says counts, not the drawn number
    assert [(o["row"], o["reasons"]) for o in p.outside] == [(2, ["below the lower limit"])]


def test_the_limits_of_subgroups_are_those_of_spc():
    rows = [[10.1 + 0.1 * (i * j % 3), 10.2, 10.0 + 0.3 * (i == 4)] for i in range(8) for j in [1, 2][:1]]
    facts, table = spc_xbar_r(rows), fp.plot(rows, "xbar_r").table
    assert set(table["xbar_ucl"] if isinstance(table["xbar_ucl"], list) else [table["xbar_ucl"]]) == {facts["xbar_ucl"]}
    assert table["xbar"] == list(facts["xbar"]) and not math.isnan(facts["xbar_ucl"])


@pytest.mark.parametrize("arguments", [{"path": "m.csv", "kind": "individuals", "options": {"value": "Width"}}, {"table": {"a": [1, 2]}}, {"text": "x^2", "kind": "formula"}])
def test_shown_has_one_form_for_files_too(tmp_path, monkeypatch, arguments):
    import fullseye_view
    from fullseye.mcp import server
    (tmp_path / "m.csv").write_text("Key,Width,Note\n" + NUMBERS, encoding="utf-8")

    def show(*_value, **_more):
        return {"shown": True, "window": "main", "kind": "plot"}
    monkeypatch.setattr(fullseye_view, "show", show)
    store = server.HandleStore(roots=[tmp_path])
    if "path" in arguments:
        result = server._show_kind_file(arguments, str(tmp_path / "m.csv"), {}, store, None)
    elif "table" in arguments:
        result = server._show_content(arguments, store)
    else:
        result = server._show_formula(arguments, store, None)
    found = result["structuredContent"]
    json.dumps(found)
    assert isinstance(found["shown"], dict) and found["shown"]["shown"] is True and found["shown"]["window"] == "main"
    assert bool(found["shown"]) and found["window"] == "main"               # a caller that asked "if shown" and took the window beside it still works
