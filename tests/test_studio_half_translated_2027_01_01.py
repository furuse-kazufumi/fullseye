"""No text of Fullseye Studio is half translated (2027-01-01).

A translation made by replacing single words leaves an English sentence with foreign words in it ("Ausführen (F5) executes the
CURRENT tab with the repo on PYTHONPATH"). Two marks of it are counted in every table: an English function word that none of the
other languages has, and a foreign word joined to an English ending or to a part of a name ("算子s", "gen_示例_thumbs.py").
"""
import glob
import json
import pathlib
import re

ASSETS = pathlib.Path(__file__).resolve().parents[1] / "studio_assets"
#: words of an English sentence; none is a word of German or stays in a translation as a name ("or", "per", "as", "has" are left out)
ENGLISH = re.compile(r"\b(the|and|with|is|are|from|this|that|of|to|into|by|not|it|its|your|executes)\b|\bfor [A-Z]")
#: what is the same in every language: `code`, with open(...) as f, Drag-and-drop
CODE = re.compile(r"`[^`]*`|'for N'|\bwith open\(|Drag-and-drop")
JOINED = re.compile("[\u0900-\u097f\u3400-\u9fff\uac00-\ud7af](?:s\\b|_[a-z])|[a-z]_[\u0900-\u097f\u3400-\u9fff\uac00-\ud7af]")
#: how many may remain. It only goes down: a new text is translated as a whole sentence, or it waits in ``pending_translation``.
LEFT = 0


def half_translated(text, english):
    if text == english:                       # not translated at all: counted by tests/test_opdocs.py
        return False
    return bool(ENGLISH.search(CODE.sub(" ", text)) or JOINED.search(text))


def rows():
    for path in sorted(glob.glob(str(ASSETS / "*i18n*.json"))):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        stack = [(pathlib.Path(path).name, data)]
        while stack:
            where, node = stack.pop()
            for key, value in node.items():
                if not isinstance(value, dict):
                    continue
                if isinstance(value.get("ja"), str):
                    for lang, text in value.items():
                        if lang != "en" and isinstance(text, str):
                            yield where, key, lang, text
                else:
                    stack.append((key, value))


def test_half_translated_texts_only_get_fewer():
    every = list(rows())
    assert len(every) > 5000                                    # the tables were read
    found = [(where, lang, text) for where, key, lang, text in every if half_translated(text, key)]
    assert len(found) <= LEFT, "%d half translated texts: %r" % (len(found), found[:10])


def test_the_marks_find_the_texts_of_1_4_4():
    for text in ("Ausführen (F5) executes the CURRENT tab with the repo on PYTHONPATH; output streams here",
                 "复制 for Excel", "%d 算子s", "regenerate: tools/gen_示例_thumbs.py", "Laden into Studio"):
        assert half_translated(text, ""), text
    for text in ("Zeile %d: 'for' benötigt eine Anzahl, z. B. 'for 3'", "可以加入 if/for", "Bild öffnen",
                 "set_system('max_graphics_windows'): Höchstzahl offener Grafikfenster."):
        assert not half_translated(text, ""), text
