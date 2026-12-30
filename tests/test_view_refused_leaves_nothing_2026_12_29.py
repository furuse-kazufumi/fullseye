# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Content that is refused leaves no window, no number and no result behind, and the list goes on (1.4.1)."""
import json
import sys

import pytest
from test_view_received_2026_12_27 import HERE, bent, contract, samples, sent


@pytest.mark.parametrize("kind", list(samples()))
def test_refused_content_leaves_nothing(kind):
    pytest.importorskip("PySide6")
    item = samples()[kind]()
    grey = {"dtype": "|u1", "shape": [8, 8], "fill": 9, "meta": {"low": 0, "high": 255}}
    viewer = contract.Viewer([sys.executable, str(HERE / "python_viewer.py"), "{endpoint}"])
    try:
        viewer.start()
        run = contract.Run(viewer, {}, {"grey": grey, "item": {"kind": item["kind"], "arrays": [grey]}}, 1)
        run.ask({"send": {"do": "ready"}})
        owner = next(iter(viewer.owners.values()))[1]

        def ask(head, body=b""):
            line = contract.Line(viewer.endpoint)
            try:
                line.send(json.dumps({"owner": owner, "bytes": len(body), **head}).encode() + b"\n" + body)
                return line.answer()[0]
            finally:
                line.close()

        def show(arrays, meta, window):
            head, body = sent({**item, "meta": meta, "arrays": arrays})
            return ask({"do": "show", "window": window, "item": head}, body)

        def windows(note):
            answer = ask({"do": "windows", "action": "list"})
            assert "error" not in answer, (note, answer)
            return [{k: w.get(k) for k in ("window", "name", "shows", "result", "kind")} for w in answer["windows"]]

        first = show(item["arrays"], item["meta"], "keep")
        assert "error" not in first, first
        number, refused = int(first["window"][1:]), 0
        cases = [(item["arrays"], {}, "no meta"), ([], item["meta"], "no arrays")]
        for key in item["meta"]:
            cases.append((item["arrays"], {k: v for k, v in item["meta"].items() if k != key}, "without %s" % key))
            cases.append((item["arrays"], {**item["meta"], key: None}, "%s is null" % key))
            cases.append((item["arrays"], {**item["meta"], key: ["x"]}, "%s is a list" % key))
        for i, array in list(bent(item))[::7]:
            cases.append(([array if k == i else a for k, a in enumerate(item["arrays"])], item["meta"], (i, array.dtype.str, array.shape)))
        for arrays, meta, note in cases:
            before = windows(note)
            answer = show(arrays, meta, "fresh")
            after = windows(note)
            if "error" in answer:
                refused += 1
                assert after == before, (note, answer)
                show(arrays, meta, "keep")                                      # in a window that is open: the old content stays
                assert windows(note) == before, (note, answer)
            else:
                number += 1
                assert answer["window"] == "W%d" % number, (note, answer)       # a refusal uses up no number
                assert "error" not in ask({"do": "windows", "action": "close", "window": "fresh"})
        assert refused
        if kind in ("text", "table"):
            told = show(item["arrays"], {k: v for k, v in item["meta"].items() if k != "content"}, "fresh")
            assert "content" in told.get("error", ""), told
    finally:
        viewer.close()
