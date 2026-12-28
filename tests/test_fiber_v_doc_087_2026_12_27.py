"""R087 FIBER-V-DOC: fiber_v_number says which NA it wants, with the datasheet case."""
import pytest

pytest.importorskip("scipy")

import fiberoptics


def test_docstring_names_the_theoretical_na():
    doc = fiberoptics.fiber_v_number.__doc__
    assert "理論の NA" in doc and "データシート" in doc


def test_the_numbers_in_the_docstring():
    datasheet = fiberoptics.fiber_v_number(core_radius_um=4.1, na=0.14, wavelength_nm=1310.0)
    theory = fiberoptics.fiber_v_number(core_radius_um=4.1, na=0.12, wavelength_nm=1310.0)
    assert round(datasheet["cutoff_wavelength_nm"], -2) == 1500.0 and not datasheet["single_mode"]
    assert theory["single_mode"] and round(theory["cutoff_wavelength_nm"]) == 1285
