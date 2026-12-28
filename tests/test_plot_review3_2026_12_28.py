"""One table of files as instruments and Excel write them in Japan, Germany and elsewhere: the same 25 values have to come out of every one with
the same rows and the same centre line, in the chart, in the table window and in the message to the window. Then the single findings of the third
independent review, each with inputs that the review did not use; they failed before the repair."""
import statistics

import pytest

import fullseye_plot as fp
from fullseye_plot_draw import View
from fullseye_view_text import Graph, Table, contents, from_call, headline, pack, table_columns

VALUES = [None if i in (5, 17) else round(1250.4 + (i * 7 % 11 - 5) * 0.13 + (i % 3) * 0.05, 2) for i in range(25)]
CENTRE = statistics.mean(v for v in VALUES if v is not None)


def point(v):
    return "" if v is None else "%.2f" % v


def comma(v):
    return point(v).replace(".", ",")


def german(v):
    return "" if v is None else "{:,.2f}".format(v).translate(str.maketrans(",.", ".,"))


def english(v):
    return "" if v is None else '"{:,.2f}"'.format(v)


def lines(row, sep=",", end="\r\n"):
    return "".join(sep.join(row(i, v)) + end for i, v in enumerate(VALUES))


def clock(i):
    return "09:%02d:%02d" % divmod(15 * i, 60)


WITH_GAP = lines(lambda i, v: ("2026/12/28", clock(i), point(v))).splitlines(True)
FILES = {
    # Japanese instruments and Excel
    "ja roundness tester, units, pause, count and end": (
        "a.csv", "機種,真円度計\r\n作業者,ライン 7\r\n検査日,時刻,外径\r\n,,mm\r\n" + "".join(WITH_GAP[:12]) + "\r\n" + "".join(WITH_GAP[12:]) + "計,25,\r\n測定終了,,\r\n", "cp932", "外径", {}),
    "ja Excel, date in one cell": ("b.csv", "採取時刻,ロット 名,外径 [mm]\r\n" + lines(lambda i, v: ("2026/12/28 " + clock(i), "ライン A", point(v))), "cp932", "外径 [mm]", {}),
    "ja over-range words, zeros in front": (
        "c.csv", "# 装置: 測長機\r\n番号,測定値\r\n" + lines(lambda i, v: (str(i + 1), "OVER" if v is None else "%08.2f" % v)), "cp932", "測定値", {}),
    # German
    "de Excel": ("d.csv", "Zeit;Prüfplatz;Breite [mm]\r\n" + lines(lambda i, v: (clock(i), "Halle Süd", comma(v)), ";"), "utf-8-sig", "Breite [mm]", {}),
    "de groups of three, sep line": ("e.csv", "sep=;\r\nPrüfling;Breite\r\n" + lines(lambda i, v: ("Teil %02d" % i, german(v)), ";"), "utf-8-sig", "Breite", {}),
    "de Windows letters": ("f.csv", "Prüfling;Größe\r\n" + lines(lambda i, v: ("Stück %02d" % i, comma(v)), ";"), "cp1252", "Größe", {}),
    "de Unicode text of Excel": ("g.tsv", "Prüfling\tBreite\r\n" + lines(lambda i, v: ("Stück %02d" % i, comma(v)), "\t"), "utf-16", "Breite", {}),
    "de logger, end line": ("h.csv", "Gerät;Messtaster 3\r\nDatum;Zeit;Kanal 1\r\n;;mm\r\n" + lines(lambda i, v: ("28.12.2026", clock(i), comma(v)), ";") + "Ende der Messung;;;\r\n", "cp1252", "Kanal 1", {}),
    # English
    "en Excel, #N/A": ("i.csv", "Date,Width\r\n" + lines(lambda i, v: ("12/28/2026 " + clock(i), point(v) or "#N/A")), "utf-8-sig", "Width", {}),
    "en Excel, thousands": ("j.csv", "Part ID,Width\r\n" + lines(lambda i, v: ("Part %02d" % (i + 1), english(v))), "utf-8", "Width", {}),
    "en pivot of years": ("k.csv", "Part ID,2025,2026\r\n" + lines(lambda i, v: ("Part %02d" % (i + 1), point(v), "%.2f" % (900.25 + i))), "utf-8", "2025", {}),
    "en gauge, unit note, export line": ("l.csv", "# units: Width=mm\r\nPart ID,Width\r\n" + lines(lambda i, v: ("Part %02d" % (i + 1), point(v))) + "Export complete,,\r\n", "utf-8", "Width", {}),
    "en everything quoted, name in two lines": (
        "m.csv", '"Time","Width\n[mm]"\r\n' + lines(lambda i, v: ('"%s"' % clock(i), '"%s"' % point(v))), "utf-8", "Width\n[mm]", {}),
    "en columns of blanks": ("n.csv", "# no width\n" + lines(lambda i, v: (str(i + 1), point(v) or "nan"), "  ", "\n"), "utf-8", "width", {}),
    # nothing to find out: the caller says it
    "said": ("o.csv", "Bericht 7\r\nTeil|Wert|2\r\n" + lines(lambda i, v: ("Löt %d" % i, german(v), "x"), "|") + "Summe|31000|\r\ngeprüft||\r\n", "cp1252", "Wert",
             {"encoding": "cp1252", "delimiter": "|", "decimal": ",", "header": 2, "skip_footer": 2}),
}


@pytest.mark.parametrize("kind", FILES)
def test_the_same_values_come_out_of_every_file(tmp_path, kind):
    name, text, encoding, value, how = FILES[kind]
    path = tmp_path / name
    path.write_bytes(text.encode(encoding))
    p = fp.plot(path, "individuals", value=value, **how)
    assert p.table["value"] == VALUES and p.facts["centre"] == pytest.approx(CENTRE, rel=2.3e-10)
    assert fp.plot(path, "xbar_r", value=value, subgroup=5, **how).facts["subgroups"] == 5
    item = pack(str(path), "table", **how)
    table = Table(item)
    at = table.names.index(" ".join(value.split()))
    shown = [table.value(r, at) if table.is_number(r, at) else None for r in range(25)]
    assert table.rows == 25 and [None if v != v else v for v in shown] == VALUES                       # "nan" stays what it is in the table
    read = p.facts["read"]
    assert item["meta"]["read"] == read and fp.from_item(fp.pack(p)).facts["read"] == read == p.as_kind("ewma").facts["read"]
    assert set(read) >= {"encoding", "delimiter", "decimal", "header", "skipped"} and read["decimal"] == ("," if kind[:2] == "de" or how else ".")
    rows_of_text = len(text.splitlines()) - text.count("\n[mm]")
    assert len(read["skipped"]) + 25 + bool(read["header"]) == rows_of_text, "a line of the file is neither a row nor named"


def plot_of(tmp_path, text, kind="individuals", name="a.csv", encoding="utf-8", **o):
    path = tmp_path / name
    path.write_bytes(text if isinstance(text, bytes) else text.encode(encoding))
    return fp.plot(path, kind, **o)


@pytest.mark.parametrize("text, rows", [("h,mm\n1,9\n2,8\n\n3,7\n4,6\n\n5,5\n", 5), ("t;mm\n08:00;1,5\n\n\n08:01;2,5\n08:02;0,5\n", 3), ("h,mm\n1,9\n2,8\n\nh,mm\n1,7\n2,6\n", 4)])
def test_a_pause_between_two_runs_ends_nothing(tmp_path, text, rows):
    p = plot_of(tmp_path, text, value="mm")
    assert len(p.table["value"]) == rows and "no rows: " in p.notes[0]


@pytest.mark.parametrize("text, names, first", [
    ("cavity,1,2,3\nMon,4.5,4.4,4.6\nTue,4.1,4.3,4.2\nWed,4.0,4.2,4.4\n", ["cavity", "1", "2", "3"], 4.5), ("2019,2020\n7.5,8.25\n7.75,8.5\n", ["2019", "2020"], 7.5),
    ("maker,ACME\nserial,no. 7\nsample,2021,2022,2023\nS1,3,5,4\nS2,4,6,5\nS3,5,3,6\n", ["sample", "2021", "2022", "2023"], 3)])
def test_names_that_are_numbers(tmp_path, text, names, first):
    path = tmp_path / "a.csv"
    path.write_text(text)
    found, cells, words = table_columns(path)
    assert found == names and cells[found.index(next(n for n in names if n.isdigit()))][0] == first
    p = fp.plot(path, value=names[-1])
    assert any("taken for the names" in n for n in p.notes)


@pytest.mark.parametrize("text, names, rows", [("Report\nPart,mm\nP-1,\nP-2,4.5\nP-3,5.5\nP-4,5.0\n", ["Part", "mm"], 4), ("Report\nPart,mm\nP-1,\nP-2,4\nP-3,\nP-4,\nP-5,5.0\n", ["Part", "mm"], 5), ("Maker;ACME\nLine;7\nDay;CH1\n;mm\n2026/12/01;\n2026/12/02;1,5\n2026/12/03;2,5\n", ["Day", "CH1"], 3)])
def test_the_first_value_may_be_missing(text, names, rows):
    found, cells, _words = table_columns(text)
    assert found == names and cells[1][0] is None and len(cells[1]) == rows


@pytest.mark.parametrize("text, rows", [("1,2,3\n0.5,0.25,0.75\n0.1,0.2,0.3\n", 3), ("Part 1,20,21\nPart 2,20.5,21.5\nPart 3,20.25,21.25\n", 3), ("A,1,2\nB,3,4\nC,5,6\n", 3), ("0,1\n0.1,1.2\n0.2,1.4\n", 3)])
def test_a_first_row_of_data_stays_data(text, rows):
    found, cells, _words = table_columns(text)
    assert len(cells[0]) == rows and found[0] == "column 1"


@pytest.mark.parametrize("text, said", [
    ("lot,mm\nA,2\nB,3\nTotal,5\nC,4\nD,6\nTotal,10\n", "4 “Total”"), ("lot;mm\nA;2\nB;3\nC;4\nGesamt;9\nBericht Ende;;;\n", "“Gesamt”"), ("lot,mm\n小計,2\nB,3\nC,4\n", "1 “小計”")])
def test_a_sum_anywhere_is_said_first(tmp_path, text, said):
    p = plot_of(tmp_path, text, value="mm", names="lot")
    said = said.replace("4 “", "3 “")
    assert said in p.notes[0] and "count" in p.notes[0]


@pytest.mark.parametrize("size", [(420, 300), (460, 280)])
def test_the_note_about_a_sum_is_seen_in_a_small_chart(tmp_path, size):
    text = "".join("# %s: %s\n" % (k, "a long remark about the order and the place " * 2) for k in "abcd") + "lot,mm\n" + "".join("L%d,%d\n" % (i, i % 3) for i in range(24)) + "Total,24\n"
    p = plot_of(tmp_path, text, value="mm", names="lot", rules="nelson")
    assert any("last row" in s[3] for s in View(p).whole(*size) if s[0] == "text")


@pytest.mark.parametrize("word, other", [("Lötpunkt", "cp932"), ("Körner", "cp932")])
def test_letters_that_fit_two_encodings(tmp_path, word, other):
    text = "Teil;mm\n%s 1;4\n%s 2;5\n" % (word, word)
    p = plot_of(tmp_path, text, encoding="cp1252", value="mm", names="Teil")
    assert p.facts["read"]["encoding"] == other and "encoding=" in p.notes[0]
    p = fp.plot(tmp_path / "a.csv", value="mm", names="Teil", encoding="cp1252")
    assert p.table["name"] == [word + " 1", word + " 2"] and not any("encoding=" in n for n in p.notes)


@pytest.mark.parametrize("name", ["'-Gauge B", "'=A1"])
def test_an_apostrophe_of_another_program_stays(tmp_path, name):
    for text in ("part,mm\n%s,4\nx,5\n" % name, "number,part,mm\n1,%s,4\n2,x,5\n" % name, "number,part,mm\r\n1,%s,4\r\n2,x,5\r\n" % name):
        assert plot_of(tmp_path, text, value="mm", names="part").table["name"][0] == name


@pytest.mark.parametrize("kind, data, o", [("box", {"=a": [1, 2, 3], "-b": [2, 3, 4]}, {}), ("pareto", {"+x": 3, "'y": 5}, {}), ("ewma", [4, 5, 6], {"names": ["@a", "=b", "c"]}), ("cusum", [4, 5, 6], {"names": ["-a", "=b", "c"]})])
def test_a_file_of_ours_gives_the_names_back(tmp_path, kind, data, o):
    p = fp.plot(data, kind, **o)
    assert table_columns(p.save(tmp_path / "x.csv"))[1][1] == p.table["name"] == table_columns(p.csv())[1][1]


@pytest.mark.parametrize("first", ['"# units:","7"', '"# units:","0.5"'])
def test_what_stands_in_quotes_is_content(tmp_path, first):
    p = plot_of(tmp_path, '"id","mm"\n%s\n"b","5"\n"c","6"\n' % first, value="mm", names="id")
    assert len(p.table["value"]) == 3 and p.table["name"][0].startswith("# ")


@pytest.mark.parametrize("last", ["End,", "EOF,"])
def test_a_named_gap_at_the_end_is_a_row(tmp_path, last):
    p = plot_of(tmp_path, "part,mm\nBore 1,4\nBore 2,5\nBore 3,6\n%s\n" % last, value="mm", names="part")
    assert p.table["name"][-1] == last[:-1] and p.table["value"][-1] is None


@pytest.mark.parametrize("tail, rows", [("件数,4,\n計測終了,,\n", 4), ("Count:,4,\n", 4), ("n,5,\n", 5), ("Total,4,9\n", 5)])
def test_the_number_of_the_rows_is_no_row(tmp_path, tail, rows):
    p = plot_of(tmp_path, "day,time,mm\n" + "".join("2026-12-28,10:0%d,%d\n" % (i, i + 3) for i in range(4)) + tail, value="mm")
    assert len(p.table["value"]) == rows


def test_a_sum_that_is_the_number_of_the_rows_still_counts(tmp_path):
    p = plot_of(tmp_path, "kind,cases\ndent,1\nscratch,1\nchip,1\nTotal,3\n", "pareto", value="cases", by="kind")
    assert "Total" in p.table["name"] and "Total" in p.notes[0]


@pytest.mark.parametrize("cells, o, expected", [
    (["1.234", "2.500,5", "3,25"], {}, [1234, 2500.5, 3.25]), (["-1.234.567,5", "0,5", "7"], {}, [-1234567.5, 0.5, 7]), (["1.5", "2,5", "3"], {}, [1.5, 2.5, 3]),
    (["1.234", "5.678", "2"], {"decimal": ","}, [1234, 5678, 2]), (["1.234", "5.678", "2"], {}, [1.234, 5.678, 2]), (["1,234", "2,5", "2"], {}, [1.234, 2.5, 2])])
def test_the_decimal_sign(tmp_path, cells, o, expected):
    for sep in (";", "\t"):
        if sep == "\t" and cells[0] == "1.5":
            continue                                             # 2,5 beside 1.5 is a number only where the semicolon says so
        p = plot_of(tmp_path, "id%smm\n" % sep + "".join("p%d%s%s\n" % (i, sep, c) for i, c in enumerate(cells)), name="a.csv", value="mm", **o)
        assert p.table["value"] == expected


@pytest.mark.parametrize("cell, expected", [('"1,234"', 1234), ('"12,500"', 12500)])
def test_a_group_of_three_in_a_file_with_commas_is_said(tmp_path, cell, expected):
    p = plot_of(tmp_path, "id,mm\na,%s\nb,3\n" % cell, value="mm")
    assert p.table["value"][0] == expected and any("decimal=" in n for n in p.notes)


@pytest.mark.parametrize("words, said", [(["OVER", "OVER", "-"], "OVER × 2, - × 1"), (["#N/A", "n/a", "#DIV/0!"], "#N/A × 1, n/a × 1, #DIV/0! × 1")])
def test_words_for_a_missing_number(tmp_path, words, said):
    text = "id,mm\na,4\nb,6\n" + "".join("x%d,%s\n" % (i, w) for i, w in enumerate(words))
    p = plot_of(tmp_path, text, value="mm")
    assert p.table["value"] == [4, 6, None, None, None] and any(said in n for n in p.notes)
    with pytest.raises(ValueError, match="numbers"):
        plot_of(tmp_path, text.replace(words[0], "broken"), value="mm")


@pytest.mark.parametrize("cells, number", [(["00.250", "01.500"], True), (["000,5", "010,5"], True), (["007", "012"], False), (["0815", "12"], False)])
def test_zeros_in_front(cells, number):
    column = table_columns("id;v\n" + "".join("p%d;%s\n" % (i, c) for i, c in enumerate(cells)))[1][1]
    assert isinstance(column[0], float) == number and (number or list(column) == cells)


@pytest.mark.parametrize("text, o, unit", [
    ("# units: A=mm, B=N\nid,A,B\nx,4,1\ny,5,2\n", {"value": "B"}, "N"), ("id,A\n# units:,-,um\nx,4\ny,5\n", {"value": "A"}, "um"),
    ("# units: A=mm\nid,A\nx,4\ny,5\n", {"value": "A", "unit": "inch"}, "inch"), ("# units: A=mm\nid,A\nx,4\ny,5\n", {"kind": "pareto", "by": "id"}, "")])
def test_the_unit_of_the_file(tmp_path, text, o, unit):
    p = plot_of(tmp_path, text, **o)
    assert p.unit == unit == fp.from_item(fp.pack(p)).unit


@pytest.mark.parametrize("column", ["Total", "Sum"])
def test_a_word_in_another_column_is_no_sum(tmp_path, column):
    p = plot_of(tmp_path, "id,mm,method\na,4,x\nb,5,x\nc,6,%s\n" % column, value="mm", names="id")
    assert not any("sum" in n for n in p.notes)


@pytest.mark.parametrize("o, match", [({"encoding": "latin-99"}, "not known"), ({"delimiter": "ab"}, "one character"), ({"decimal": "x"}, "decimal is"), ({"header": 0}, "counted from 1"),
                                      ({"header": 9}, "no such line"), ({"skip_footer": -1}, "last lines"), ({"skip_footer": 9}, "leaves nothing"), ({"header": True}, "counted from 1")])
def test_wrong_words_about_a_file(tmp_path, o, match):
    path = tmp_path / "a.csv"
    path.write_text("a,b\n1,2\n3,4\n")
    for call in (lambda: fp.plot(path, value="b", **o), lambda: pack(str(path), "table", **o)):
        with pytest.raises(ValueError, match=match):
            call()


def test_words_about_a_file_without_a_file():
    for call in (lambda: fp.plot([1, 2, 3], decimal=","), lambda: pack([{"a": 1}], "table", header=2), lambda: pack([1, 2, 3], "graph", encoding="cp932")):
        with pytest.raises(ValueError, match="says how a file"):
            call()


def test_the_words_go_through_every_door(tmp_path):
    path = tmp_path / "a.csv"
    path.write_bytes("Bericht\nTeil;mm\nLöt;1.250\nx;2.500\nEnde;\n".encode("cp1252"))
    how = {"encoding": "cp1252", "delimiter": ";", "decimal": ",", "header": 2, "skip_footer": 1}
    kind, value, options = from_call({"table": str(path), **how}, path=str)
    table = Table(pack(value, kind, **options))
    assert table.names == ["Teil", "mm"] and [table.value(r, 1) for r in range(2)] == [1250, 2500] and table.value(0, 0) == "Löt"
    kind, value, options = from_call({"graph": str(path), **how}, path=str)
    assert Graph(pack(value, kind, **options)).series[0]["y"].tolist() == [1250, 2500]
    import fullseye_view
    import fullseye_view_kinds
    item = fullseye_view.pack(str(path), kind="individuals", value="mm", sigma=9.0, **how)
    assert fp.from_item(item).table["value"] == [1250, 2500]
    assert set(how) <= set(fullseye_view_kinds.options_of("table")) & set(fullseye_view_kinds.options_of("plot")) & set(fullseye_view_kinds.options_of("graph"))
    from fullseye_view_text import fold
    assert fold({"table": [[1, 2]], "header": ["a", "b"]})["table"]["columns"] == ["a", "b"]           # an old way to say columns


def test_the_table_window_says_how_it_was_read():
    item = pack("Gerät;7\nTeil;Zeit;mm\nA;09:00;1,5\nB;09:01;2,5\n", "table")
    assert "decimal sign ," in contents(item) and "1: Gerät;7" in contents(item)
    assert "decimal sign" not in contents(pack("a,b\n1,2\n3,4\n", "table")) and headline(item) is not None


@pytest.mark.parametrize("kind", ["individuals", "ewma"])
def test_the_note_about_a_sum_stays_first_in_the_window(tmp_path, kind):
    path = tmp_path / "s.csv"
    path.write_text("Line 7\nlot,mm\n" + "".join("L%d,%s\n" % (i, 20 + i % 3) for i in range(12)) + "Total,251\n", encoding="utf-8")
    p = fp.plot(path, kind, value="mm", names="lot")
    for one in (p, fp.from_item(fp.pack(p)), p.as_kind("cusum")):
        assert "Total" in one.notes[0] and "Line 7" in one.notes[1]
