# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A command for a window (action "do") opens no file outside of the open folders / 窓への命令は、開けたフォルダの外のファイルを開かない。

The real process of the windows runs off screen and writes down every file that it looks at in the folder ``outside``."""
import functools
import json
import os
import re

import numpy as np
import pytest

import _demo_diagram as demo
import fullseye_view as view
import fullseye_view_kinds as kinds
from _view_desk import desk  # noqa: F401
from _view_time import made
from fullseye.mcp import Catalog, server
from fullseye.mcp.handles import HandleStore

ENDINGS = (".png", ".csv", ".npy", ".zmx", ".md")
WATCH = """import sys
def _watch(event, args, _busy=[]):
    if event in ("open", "os.listdir", "os.scandir", "glob.glob", "subprocess.Popen") and "outside" in str(args[:2]) and not _busy:
        _busy.append(1)
        with open(%r, "a", encoding="utf-8") as log:
            log.write(event + " " + str(args[:2]) + "\\n")
        _busy.clear()
sys.addaudithook(_watch)
"""


@pytest.fixture(scope="module")
def place(tmp_path_factory):
    """The open folder, the one beside it, and the list of the looks into that / 根と、その隣と、隣を見た記録。"""
    from PIL import Image
    base = tmp_path_factory.mktemp("do")
    for folder in (base / "open", base / "outside", base / "hook"):
        folder.mkdir()
    for folder in (base / "open", base / "outside"):
        Image.fromarray(np.arange(48 * 64, dtype=np.uint8).reshape(48, 64)).save(folder / "p.png")
        np.save(folder / "p.npy", np.eye(48, 64))
        labels = np.zeros((48, 64), np.uint8)
        labels[5:15, 5:15], labels[25:40, 30:50] = 1, 2
        Image.fromarray(labels).save(folder / "two.png")
        (folder / "p.csv").write_text("a,b\n1,2\n3,4.5\n5,6\n", "utf-8")
        (folder / "p.md").write_text("# words", "utf-8")
        (folder / "p.zmx").write_text("x", "utf-8")
    (base / "hook" / "sitecustomize.py").write_text(WATCH % str(base / "looks.txt"), "utf-8")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("PYTHONPATH", os.pathsep.join([str(base / "hook"), *filter(None, [os.environ.get("PYTHONPATH")])]))
        yield base


@pytest.fixture(scope="module")
def shown(place, desk):  # noqa: F811
    from fullseye_view_lens_model import LensModel
    labels = np.zeros((48, 64), np.int32)
    labels[5:15, 5:15], labels[25:40, 30:50] = 1, 2
    picture, mine = np.arange(48 * 64, dtype=np.uint8).reshape(48, 64), server._myself()
    here = {}
    for name, value, options in (
            ("picture", picture, {}), ("features", labels, {"kind": "features"}), ("chart", picture, {"kind": "chart"}), ("video", np.stack([picture] * 4), {"kind": "video"}),
            ("formula", "y = a x + b", {"kind": "formula"}), ("waveform", np.sin(np.arange(300) / 9), {"kind": "waveform", "rate": 1000}), ("diagram", demo.flow(demo.FLOW, "how it goes"), {}),
            ("lens", LensModel(), {}), ("table", [["a", "b"], [1, 2]], {"kind": "table"}), ("graph", [1, 2, 4], {"kind": "graph"}),
            ("plot", [1.0, 2.0, 4.0, 3.0], {"kind": "individuals"}), ("timing", made(), {})):
        try:
            view.show(value, window=name, server=mine, **options)
            here[name] = True
        except (ValueError, TypeError, OSError) as exc:
            here[name] = str(exc)
    yield here
    view.bye(mine)


def _looks(place):
    path = place / "looks.txt"
    found = path.read_text("utf-8") if path.exists() else ""
    path.unlink(missing_ok=True)
    return found


_catalog = functools.cache(Catalog.load)


def _do(place, window, words):
    store = HandleStore(roots=[str(place / "open")], thumb_dir=str(place / "thumbs"))
    reply = server.dispatch({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                             "params": {"name": "fullseye_windows", "arguments": {"action": "do", "window": window, "what": words}}}, _catalog(), store)
    if "error" in reply:
        return False, reply["error"]["message"]
    return not reply["result"]["isError"], json.dumps(reply["result"], ensure_ascii=False)


def _plot(data, **more):
    return {"blocks": [{"scene": dict(more, plot=data, kind="individuals")}]}


#: Every place of a small window that takes a file / 小さい窓の中で、ファイル名を受ける所。
PLACES = {
    "image": lambda n: {"blocks": [{"image": n}]}, "zoom of": lambda n: {"blocks": [{"zoom": {"area": [1, 1, 8, 8], "of": n}}]},
    "scene": lambda n: {"blocks": [{"scene": n}]}, "chart": lambda n: {"blocks": [{"scene": {"chart": n, "view": "histogram"}}]},
    "chart, second": lambda n: {"blocks": [{"text": "words"}, {"scene": {"chart": n}}]}, "charts in a row": lambda n: {"blocks": {"scene": {"chart": [n, n]}}},
    "plot": lambda n: _plot(n, value="b"), "plot, quoted": lambda n: _plot('"%s"' % n, value="b"), "plot, a space": lambda n: _plot(" %s " % n, value="b"),
    "images": lambda n: _plot([1, 2], images=[n, n]), "image and regions": lambda n: _plot([1, 2], image=n, regions=n), "regions": lambda n: _plot([1, 2], regions=n),
    "in a row": lambda n: {"blocks": [{"scene": {"plot": [1, 2]}}, {"scene": {"plot": [1, 2], "kind": "individuals", "regions": n}}]},
    "quoted": lambda n: {"blocks": [{"image": '"%s"' % n}]},
    "spaces": lambda n: {"blocks": [{"image": " %s " % n}]}, "pixels": lambda n: {"blocks": [{"image": {"png": n}}]}}


@pytest.mark.parametrize("verb", ["inset add ", "insets add ", "inset change 1 "])
@pytest.mark.parametrize("way", sorted(PLACES))
def test_a_small_window_opens_no_file_outside(place, shown, way, verb):
    assert shown["picture"] is True
    _do(place, "picture", 'inset add {"target": [3, 3, 9, 9], "title": "one"}')
    for ending in ENDINGS[:3]:
        said = []
        for name in ("p", "none"):
            words = verb + json.dumps(PLACES[way]((place / "outside" / (name + ending)).as_posix()))
            _looks(place)
            ok, answer = _do(place, "picture", words)
            assert _looks(place) == "" and not ok, answer
            assert "outside" not in answer and str(place.name) not in answer, answer
            said.append(re.sub(r"<U\d+", "<U", answer).replace("none.", "p."))      # the name as it was written may come back
            with pytest.raises(ValueError) as refused:           # the process with the windows refuses by itself, too
                view.windows("do", "picture", what=words, server=server._myself())
            assert _looks(place) == "" and "outside" not in str(refused.value), refused.value
        assert said[0] == said[1]                                # not whether the file is there
    ok, answer = _do(place, "picture", "inset list")
    assert ok and "outside" not in answer and str(place.name) not in answer, answer
    _do(place, "picture", "inset remove all")


@pytest.mark.parametrize("words", ['inset add {"blocks": [{"image": "%s"}]', "inset add {'image': '%s'}", 'inset add {"title": "a"} {"blocks": [{"image": "%s"}]}',
                                   'inset add {"blocks": [{"text": "a"}], "blocks": [{"image": "%s"}]}', 'inset add {"blocks": [{"image": "//stand-in/share/p.png"}]}'])
def test_words_that_cannot_be_read_open_nothing(place, shown, words):
    _looks(place)
    ok, answer = _do(place, "picture", words.replace("%s", (place / "outside" / "p.png").as_posix()))
    assert not ok and _looks(place) == "" and "outside" not in answer, answer


@pytest.mark.parametrize("spelling", ["name", "whole path"])
@pytest.mark.parametrize("way, file", [("chart", "p.png"), ("plot", "p.csv"), ("images", "p.png"), ("image and regions", "two.png"), ("regions", "two.png")])
def test_a_file_in_the_open_folder_can_be_used(place, shown, way, file, spelling):
    name = (place / "open" / file).as_posix() if spelling == "whole path" else file
    ok, answer = _do(place, "picture", "inset add " + json.dumps(dict(PLACES[way](name), title="see p.png and notes/none.csv")))
    assert ok, answer
    ok, answer = _do(place, "picture", "inset list")
    assert ok and "see p.png and notes/none.csv" in answer and str(place.name) not in answer, answer
    _do(place, "picture", "inset remove all")


#: Words that only look like the name of a file / 名前に見えるだけの言葉。
WORDS = {"source": dict(_plot([1, 2]), source="measured.csv"), "title": dict(_plot([1, 2], title="result.csv"), title="result.csv"), "unit": _plot([1, 2], unit="/mm"),
         "names": _plot([1, 2], names=["a.png", "/b.png"])}


@pytest.mark.parametrize("way", sorted(WORDS))
def test_words_that_look_like_a_file_are_words(place, shown, way):
    _looks(place)
    ok, answer = _do(place, "picture", "inset add " + json.dumps(WORDS[way]))
    assert ok and _looks(place) == "", answer
    _do(place, "picture", "inset remove all")


@pytest.mark.parametrize("title", ["part {A}", "{", 'part {"A"} p.png'])
def test_a_title_may_have_braces(place, shown, title):
    ok, answer = _do(place, "picture", "inset add 8,8,9,9 " + title)
    assert ok, answer
    ok, answer = _do(place, "picture", "inset list")
    assert ok and [f["title"] for f in json.loads(answer)["structuredContent"]["answer"]["insets"]] == [title], answer
    _do(place, "picture", "inset remove all")


def test_a_person_uses_any_file_as_before(place, desk):  # noqa: F811
    view.show(np.zeros((48, 64), np.uint8), window="own")
    for way, file in (("chart", "p.png"), ("plot", "p.csv"), ("images", "p.png"), ("regions", "two.png")):
        answer = view.windows("do", "own", what="inset add " + json.dumps(PLACES[way](str(place / "outside" / file))))
        assert "added" in str(answer.get("done")), answer
    with pytest.raises(ValueError, match="none.png"):
        view.windows("do", "own", what="inset add " + json.dumps(PLACES["chart"](str(place / "outside" / "none.png"))))
    assert "outside" in _looks(place)                            # and the list of looks works


def _verbs(known):
    text = json.dumps(known) if not isinstance(known, str) else known
    return sorted(set(re.findall(r"[a-z_]{3,}", text)))


@pytest.mark.parametrize("kind", ["picture", "features", "chart", "video", "formula", "diagram", "lens", "table", "graph", "plot", "timing", "waveform"])
def test_no_command_of_any_window_opens_a_file_outside(place, shown, kind):
    """All words of the help, also those that come later, are tried with a file outside / 命令の一覧の語を全部、外の名前つきで送る。"""
    assert shown[kind] is True
    mine = server._myself()
    try:
        known = view.windows("do", kind, what="help", server=mine)["answer"]["commands"]
    except ValueError as exc:
        assert "no commands of its own" in str(exc) and kind in ("table", "graph")
        return
    verbs = _verbs(known)
    assert len(verbs) > 5
    _looks(place)
    for verb in verbs:
        for ending in (".zmx",) if kind == "lens" else (".png",):
            name = (place / "outside" / ("p" + ending)).as_posix()
            for form in ("%s %s", "%s 1 %s", "%s S1 glass %s", "%s add %s", '%s {"image": "%s", "path": "%s"}'):
                words = form % ((verb, name, name)[:form.count("%s")])
                ok, answer = _do(place, kind, words)
                assert _looks(place) == "", words
                try:                                             # past the first of the two layers
                    view.windows("do", kind, what=words, server=mine)
                except (ValueError, view.ViewError):
                    pass
                assert _looks(place) == "", words


def test_every_window_with_commands_is_tried():
    """A new kind of window with commands has to come into the list above / 命令を持つ新しい窓は、上の一覧に足す。"""
    folder = os.path.dirname(kinds.__file__)
    found = {f[:-3] for f in os.listdir(folder) if re.match(r"fullseye_\w+(_pane|_widget)\.py$", f)
             and re.search(r"^        def command\(", open(os.path.join(folder, f), encoding="utf-8").read(), re.M)}
    assert found == {"fullseye_view_widget", "fullseye_plot_pane", "fullseye_time_pane", "fullseye_diagram_pane",
                     *("fullseye_view_%s_pane" % k for k in ("features", "chart", "video", "formula", "lens", "waveform"))}


def test_the_one_place_that_runs_commands_is_guarded():
    import inspect

    import fullseye_view_service
    source = inspect.getsource(fullseye_view_service).replace("\r\n", "\n")
    assert source.count(".pane.command(") == 2                    # behind the check for the server, and for a person
    assert "_only_from(header.get(\"files\")):\n                        answer = window.pane.command(words)" in source


def test_only_the_files_of_the_table_pass(place):
    inside = str(place / "open" / "p.png")
    with kinds._only_from({"p.png": inside}):
        assert kinds._name_to_read("p.png") == kinds._name_to_read(os.path.abspath("p.png")) == inside
        for name in (str(place / "outside" / "p.png"), "q.png", "//stand-in/share/p.png"):
            with pytest.raises(ValueError, match="no file that can be read in the open folders"):
                kinds._name_to_read(name)


@pytest.fixture
def older(monkeypatch):
    """The windows as those of 1.3.8 to 1.3.10, which do not say what they can / 能力を名乗らない窓の代わり。"""
    sent, real = [], view.request

    def request(header, *args, **options):
        sent.append(header)
        answer = real(header, *args, **options)
        if answer and "viewer" in answer:
            answer["viewer"].pop("can")
        return answer
    monkeypatch.setattr(view, "request", request)
    return sent


@pytest.mark.parametrize("words", ['inset add {"blocks": [{"text": "a"}]}', "inset add 8,8,9,9 p.png", "set S1 glass C:x", "look //stand-in/share/p", "mark ~/p", "inset add [1]"])
def test_an_older_window_gets_no_command_that_may_name_a_file(place, shown, older, words):
    ok, answer = _do(place, "picture", words)
    assert not ok and "older version of Fullseye" in answer and "close them" in answer, answer
    assert [h["action"] for h in older] == ["list"]
    assert view.windows()["windows"]                             # nobody has closed the windows of the person


def test_everything_else_works_with_an_older_window(place, shown, older):
    for words in ("inset list", "lut turbo", "range 0,2.5", "lut none", "help"):
        ok, answer = _do(place, "picture", words)
        assert ok, answer
    mine, store = server._myself(), HandleStore(roots=[str(place / "open")], thumb_dir=str(place / "thumbs"))

    def ask(tool, **arguments):
        result = server.call_tool("fullseye_" + tool, arguments, _catalog(), store)
        assert not result["isError"], result
        return result["structuredContent"]
    ask("show", path="p.png", window="older")
    ask("show", table="p.csv", window="older table")
    assert ask("windows", action="place", window="older", place="left")
    assert "older" in str(ask("windows", action="list"))
    assert ask("windows", action="close", window="older")
    assert "older table" in str(view.windows("list", server=mine)) and all("can" not in h for h in older)


def test_the_news_of_the_first_question_are_not_lost(place, shown, monkeypatch):
    real = view.request
    monkeypatch.setattr(view, "request", lambda header, *a, **k: dict(real(header, *a, **k), **({"closed_by_person": ["W9: x"]} if header["action"] == "list" else {})))
    with kinds._checked_files(lambda name, endings: name):
        answer = view.windows("do", "picture", what="inset add 8,8,9,9 p.png", server=server._myself())
    assert answer["closed_by_person"] == ["W9: x"] and "added" in answer["done"]
    view.windows("do", "picture", what="inset remove all")


@pytest.mark.parametrize("words", ["inset add 8,8,9,9 p.png", 'inset add {"target": [8, 8, 9, 9], "blocks": [{"text": "a.b / c: d"}]}', "inset list", "lut turbo", "help"])
def test_a_window_of_this_version_is_never_taken_for_an_older_one(place, shown, words):
    """The real process with the windows says what it can, so nothing is refused for its age / 同じ版の窓は断られない。"""
    assert "files" in view.windows("list", server=server._myself())["viewer"]["can"]
    ok, answer = _do(place, "picture", words)
    assert ok and "older version" not in str(answer), answer
    _do(place, "picture", "inset remove all")
