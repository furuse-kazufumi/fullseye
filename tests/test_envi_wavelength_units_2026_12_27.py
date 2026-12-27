"""Truth: nm = 1e7 / (1/cm) = c / frequency; an FWHM is the distance of its two half-maximum wavelengths."""
import warnings

import numpy as np
import pytest
import specops

NM = np.array([500.0, 800.0, 1000.0, 2000.0])
WIDTH = np.array([5.0, 8.0, 10.0, 200.0])
C = 299792458.0


def _read(tmp_path, unit, wl, fwhm=None):
    np.arange(16, dtype="<f4").tofile(tmp_path / "c.img")
    text = ("ENVI\nsamples = 2\nlines = 2\nbands = 4\nheader offset = 0\ndata type = 4\ninterleave = bsq\n"
            "byte order = 0\n")
    if unit is not None:
        text += "wavelength units = %s\n" % unit
    if wl is not None:
        text += "wavelength = {%s}\n" % ", ".join("%.17g" % q for q in wl)
    if fwhm is not None:
        text += "fwhm = {%s}\n" % ", ".join("%.17g" % q for q in fwhm)
    (tmp_path / "c.hdr").write_text(text, encoding="utf-8")
    return specops.read_envi(str(tmp_path / "c.hdr"))


@pytest.mark.parametrize("unit, to_unit", [
    ("Nanometers", lambda v: v), (None, lambda v: v), ("Micrometers", lambda v: v / 1e3), ("\u03bcm", lambda v: v / 1e3),
    ("Angstroms", lambda v: v * 10), ("Wavenumber", lambda v: 1e7 / v), ("GHz", lambda v: C / v),
    ("MHz", lambda v: C / v * 1e3)])
def test_units(tmp_path, unit, to_unit):
    lo, hi = NM - WIDTH / 2, NM + WIDTH / 2
    a, b = to_unit(lo), to_unit(hi)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        _, meta = _read(tmp_path, unit, (a + b) / 2, np.abs(a - b))
    # the centre in 1/cm or Hz is the middle of the two edges there; go back through the edges
    centre = NM if a[0] < b[0] else 2 * lo * hi / (lo + hi)
    np.testing.assert_allclose(meta.wavelengths_nm, centre, rtol=1e-12)
    np.testing.assert_allclose(meta.fwhm, WIDTH, rtol=1e-9)


def test_unknown_is_nm_with_a_warning(tmp_path):
    with pytest.warns(UserWarning, match="Unknown"):
        _, meta = _read(tmp_path, "Unknown", NM)
    assert np.array_equal(meta.wavelengths_nm, NM)


def test_other_words_give_no_wavelength_but_the_cube(tmp_path):
    with pytest.warns(UserWarning, match="Index"):
        cube, meta = _read(tmp_path, "Index", [1, 2, 3, 4], [1, 1, 1, 1])
    assert cube.shape == (2, 2, 4) and meta.wavelengths_nm is None and meta.fwhm is None


@pytest.mark.parametrize("unit, wl, fwhm, wl_kept", [("Wavenumber", [0, 1, 2, 3], None, False), ("GHz", None, [1, 1, 1, 1], False),
                                                     ("Wavenumber", [10, 1000, 2000, 3000], [30, 4, 4, 4], True)])
def test_values_that_cannot_be_converted_do_not_block_the_cube(tmp_path, unit, wl, fwhm, wl_kept):
    with pytest.warns(UserWarning, match="left out"):
        cube, meta = _read(tmp_path, unit, wl, fwhm)
    assert cube.shape == (2, 2, 4) and meta.fwhm is None and (meta.wavelengths_nm is not None) == wl_kept


@pytest.mark.parametrize("unit", ["(nm)", "[nm]", "{nm}", "wavelength (nm)", "nm."])
def test_spellings_of_nm_that_were_read_before(tmp_path, unit):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        _, meta = _read(tmp_path, unit, NM, WIDTH)
    assert np.array_equal(meta.wavelengths_nm, NM) and np.array_equal(meta.fwhm, WIDTH)


def test_wavenumber_with_its_unit(tmp_path):
    np.testing.assert_allclose(_read(tmp_path, "Wavenumber (cm-1)", 1e7 / NM)[1].wavelengths_nm, NM, rtol=1e-12)
