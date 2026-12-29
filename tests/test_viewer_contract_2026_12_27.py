# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The Python viewer keeps to docs/VIEWER_PROTOCOL.md: the contract that a viewer in another language has to pass as well."""
import importlib.util
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "viewer_contract"))
import contract  # noqa: E402
import python_viewer  # noqa: E402

sys.path.remove(str(HERE / "viewer_contract"))
START = [sys.executable, str(HERE / "viewer_contract" / "python_viewer.py"), "{endpoint}"]
FILES = sorted(p.stem for p in contract.HERE.glob("cases/*.json") if "cases" in json.loads(p.read_text("utf-8")))


@pytest.mark.parametrize("name", FILES)
def test_the_python_viewer_keeps_the_contract(name):
    pytest.importorskip("PySide6")
    only = "" if importlib.util.find_spec("tifffile") else "^(?!.*TIFF)"               # an extra package of the Python viewer
    results = contract.run(START, [name], only, tell=lambda _text: None)
    assert not ["%s\n%s" % (case, why) for _, case, state, why in results if state == "failed"]
    assert sum(state == "passed" for *_, state, _why in results) >= {"life": 3, "picture": 15, "regions": 13, "windows": 11, "wire": 13}[name]


def test_a_click_names_what_is_seen_there():
    pytest.importorskip("PySide6")
    sys.path.insert(0, str(HERE / "viewer_contract"))
    import pointing
    sys.path.remove(str(HERE / "viewer_contract"))
    assert not pointing.check(START, 6)


def test_the_contract_notices_a_wrong_viewer():
    """One mistake as a sample; ``viewer_contract/faults.py`` tries all of them."""
    pytest.importorskip("PySide6")
    wrong = [*START[:2], "--fault", "one_pixel_right", START[2]]
    results = contract.run(wrong, ["picture"], "each pixel at its place", tell=lambda _text: None)
    assert [state for *_, state, _why in results] == ["failed"]
    assert "pixel" in results[0][3]


def test_each_fault_changes_one_place_of_the_source():
    """A fault whose text is gone would prove nothing."""
    root = HERE.parent
    faults = python_viewer.faults()
    assert len(faults) >= 30
    for one in [*faults.values(), *python_viewer.DOOR]:
        for change in one.get("changes", [one]):
            assert (root / (change["file"] + ".py")).read_text("utf-8").count(change["old"]) == 1, one.get("name", "the input for tests")


def test_the_shipped_viewer_has_no_input_for_tests():
    root = HERE.parent
    for path in root.glob("fullseye_view*.py"):
        text = path.read_text("utf-8")
        assert "FULLSEYE_VIEW_TEST" not in text and not re.search(r'== "input" and offscreen', text), path.name


def test_a_picture_from_its_description():
    made = contract.picture({"dtype": "<u2", "shape": [2, 3], "mod": [1, 10, 0, 5, 100], "boxes": [[1, 0, 2, 1, 7]]})
    assert made.dtype == np.uint16 and made.tolist() == [[5, 7, 7], [15, 16, 17]]
    assert np.isnan(contract.picture({"dtype": "<f4", "shape": [1, 2], "values": ["nan", 1]})[0, 0])


@pytest.mark.parametrize("want, given", [({"a": 1}, {"a": 2}), ({"a": 1}, {}), ({"a": "(absent)"}, {"a": 0}), ({"a": {"about": 1, "within": 0.1}}, {"a": 1.2}),
                                         ({"a": {"has": ["x"]}}, {"a": ["y"]}), ({"a": {"text": "^x"}}, {"a": "yx"}), ({"a": [1, 2]}, {"a": [1]}), ({"a": True}, {"a": 1})])
def test_match_refuses_what_is_different(want, given):
    with pytest.raises(contract.Wrong):
        contract.match(want, given)
