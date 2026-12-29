"""Work limits and drawing dimensions for sections. / 断面の処理時間と図面寸法。"""
import pytest

import _sectionwall
import fullseye as fs


@pytest.mark.parametrize("measure", [fs.section_holes, fs.section_wall_thickness, fs.bent_sheet])
def test_public_section_calls_refuse_when_the_deadline_expires(monkeypatch, measure):
    clock = iter([10., 11., 15.])
    monkeypatch.setattr(_sectionwall, "monotonic", lambda: next(clock))
    outline = [[0, 0], [12, 0], [12, 2], [0, 2]]
    with pytest.raises(ValueError, match="geometry search ran out of time.*work limit is 5 s"):
        measure([outline], noise_mm=0.)
