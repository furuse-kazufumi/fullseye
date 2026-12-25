# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""ソースの文字が「?」に化けていないこと / No source text was replaced by question marks.

A file written through a non-UTF-8 path turns every Japanese character into "?". The code still runs, so only a
reader of the docstring notices: in 1.3.3 this had happened to ``image_formation`` and to one test module.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# 長く続く「?」か、「?」で始まる docstring。"/??/" や「????.lnk」のように短く引用する行は掛からない。
# A long run, or a docstring that starts with question marks; short quotations such as "/??/" do not match.
LOST = re.compile(r'[?]{6,}|"""[?]{2,}')


def _sources():
    folders = (ROOT, ROOT / "fullseye", ROOT / "tools", ROOT / "tests", ROOT / "examples")
    files = [p for d in folders for p in (d.glob("*.py") if d == ROOT else d.rglob("*.py"))]
    return sorted(files)


def test_the_pattern_finds_both_shapes_and_leaves_quotations():
    assert LOST.search("         " + "?" * 15 + " OTF " + "?" * 18)
    assert LOST.search('"' * 3 + "?" * 3 + " MCP " + "?" * 2 + " / Fractional MCP parameters." + '"' * 3)
    assert not LOST.search('if slash.startswith("/' + "?" * 2 + '/"):')
    assert not LOST.search("ANSI で持つため ``" + "?" * 4 + ".lnk`` になる")


def test_no_source_line_is_a_run_of_question_marks():
    files = _sources()
    assert len(files) > 1000, "the scan sees only %d files" % len(files)
    lost = []
    for path in files:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if LOST.search(line):
                lost.append("%s:%d: %s" % (path.relative_to(ROOT).as_posix(), number, line.strip()[:80]))
    assert not lost, "text lost to question marks:\n" + "\n".join(lost)


def test_image_formation_explains_diffraction_in_japanese_and_english():
    import visiondesign

    step = visiondesign.image_formation.__doc__.split("1. **Diffraction**")[1].split("2. **")[0]
    assert "optical transfer" in step and "every pixel pitch" in step
    assert "回折" in step and "円形瞳" in step
