"""Regression cases for the 1.4.3 function repairs / 関数修正の回帰検査。"""
import csv
import io
from pathlib import Path

import numpy as np
import pytest

import fullseye as fs
import twoview


def test_csv_hash_cells_round_trip(tmp_path):
    pd = pytest.importorskip("pandas")
    lots = ["#A17", "LOT#17", 'LOT "#17", checked']
    text = fs.table_write_csv(
        {"lot": lots, "plain": [1, 2, 3]}, units={"lot": "id", "plain": "1"},
        meta={"source": "caliper", "generated_at": "2026-12-30T10:00:00+09:00",
              "coordinate_meaning": "lot identifier"},
    )
    assert '"#A17",' in text
    assert '"LOT#17",' in text
    assert fs.table_read_csv(text)["columns"]["lot"].tolist() == lots
    assert pd.read_csv(io.StringIO(text), comment="#")["lot"].tolist() == lots
    assert list(csv.reader(line for line in io.StringIO(text) if not line.startswith("#"))) == [
        ["lot", "plain"], *[[lot, str(i)] for i, lot in enumerate(lots, 1)]
    ]
    target = tmp_path / "lots.csv"
    fs.table_save({"lot": lots}, target)
    assert fs.table_open(target)["lot"].tolist() == lots


@pytest.mark.parametrize("triangulate", [fs.camera_triangulate, twoview.triangulate])
def test_triangulate_with_coincident_camera_centres(triangulate):
    K = np.diag([500.0, 500.0, 1.0])
    R = np.array([[0., -1., 0.], [1., 0., 0.], [0., 0., 1.]])
    centre = np.array([1.0, 2.0, 3.0])
    P = fs.projection_matrix(K, np.eye(3), -centre)
    Q = fs.projection_matrix(K, R, -R @ centre)
    points, degenerate = triangulate([[0.0, 0.0]], [[1.0, 0.0]], P, -7 * Q, return_mask=True)
    assert degenerate.tolist() == [True]
    assert np.isnan(points).all()
    Q = fs.projection_matrix(K, np.eye(3), -centre - [0.1, 0, 0])
    points, degenerate = triangulate([[0.0, 0.0]], [[-25.0, 0.0]], P, Q, return_mask=True)
    assert degenerate.tolist() == [False]
    np.testing.assert_allclose(points[0], centre + [0, 0, 2])


def test_triangulate_a_very_short_baseline_far_from_the_origin():
    """1.4.2 gave NaN: 1 mm between cameras that stand 1e6 away from the origin. / 1.4.2 は NaN だった。"""
    K = np.array([[800.0, 0.0, 320.0], [0.0, 800.0, 240.0], [0.0, 0.0, 1.0]])
    first = np.array([1e6, 0.0, 0.0])
    point = np.array([1e6 + 100.0, 200.0, 1000.0])
    cameras = [K @ np.c_[np.eye(3), -centre] for centre in (first, first + [0.001, 0.0, 0.0])]
    seen = [p @ np.r_[point, 1.0] for p in cameras]
    got = fs.triangulate(*[(s[:2] / s[2])[None] for s in seen], *cameras)[0]
    np.testing.assert_allclose(got, point, rtol=0, atol=1.0)


@pytest.mark.parametrize("scale", [1.0, 1e-250, -1e-13, 1e250])
@pytest.mark.parametrize("which", [1, 2])
def test_epipolar_undefined_row_and_scale(scale, which):
    F = np.array([[0., -1., 2.], [1., 0., -2.], [-2., 2., 0.]])
    lines = fs.epipolar_lines(scale * F, [[2., 2.], [3., 2.]], which)
    assert np.isnan(lines[0]).all()
    expected = np.array([0., 1., -2.]) * np.sign(scale) * (1 if which == 2 else -1)
    np.testing.assert_allclose(lines[1], expected, atol=1e-14)


@pytest.mark.parametrize("shape", [(0, 3), (3, 0), (0, 3, 3)])
def test_line_profile_rejects_empty_pixels(shape):
    with pytest.raises(ValueError, match="line_profile.*empty"):
        fs.line_profile(np.empty(shape), (0, 0), (0, 2))
    np.testing.assert_array_equal(fs.line_profile(np.zeros((1, 3)), (0, 0), (0, 2)), [0, 0, 0])


@pytest.mark.parametrize("suffix", [".mhd", ".nhdr", ".mha", ".nii.gz", ".hdr", ".nrrd"])
def test_volume_unicode_round_trip(tmp_path, suffix):
    pytest.importorskip("SimpleITK")
    folder = tmp_path / "検査"
    folder.mkdir()
    path = folder / ("測定" + suffix)
    volume = np.arange(24, dtype=np.int16).reshape(2, 3, 4) - 12
    fs.write_volume(path, volume)
    actual, _ = fs.read_volume(path)
    np.testing.assert_array_equal(actual, volume)


@pytest.mark.parametrize("suffix", [".nii", ".nii.gz", ".hdr"])
def test_nifti_rejects_shear_and_nrrd_keeps_geometry(tmp_path, suffix):
    pytest.importorskip("SimpleITK")
    volume = np.arange(24, dtype=np.int16).reshape(2, 3, 4)
    direction = np.array([[1., 0., 0.2], [0., 1., 0.], [0., 0., np.sqrt(0.96)]])
    meta = fs.VolumeMeta(spacing_mm=(2., 0.8, 0.5), direction=direction, origin=(3., 4., 5.))
    with pytest.raises(ValueError, match=r"orthonormal.*\.nrrd"):
        fs.write_volume(tmp_path / ("scan" + suffix), volume, meta)
    assert list(tmp_path.iterdir()) == []
    path = tmp_path / "scan.nrrd"
    fs.write_volume(path, volume, meta)
    actual, reopened = fs.read_volume(path)
    np.testing.assert_array_equal(actual, volume)
    np.testing.assert_allclose(reopened.origin + reopened.direction @ [0., 0., reopened.spacing_mm[0]],
                               np.array(meta.origin) + direction @ [0., 0., 2.])


def test_local_std_flags_reflected_windows_without_changing_values():
    x = np.array([1., 5., 2., 4., 9., -2.])
    default = fs.signal_local_std(x, window=4)
    values, reflected = fs.signal_local_std(x, window=4, return_mask=True)
    assert values.tobytes() == default.tobytes()
    assert reflected.tolist() == [True, True, False, False, True, True]
    ledger = fs.ledger.signal_local_std
    np.testing.assert_array_equal(ledger(x, window=4, return_mask=True), values)
    np.testing.assert_array_equal(ledger.raw(x, window=4, return_mask=True)[1], reflected)
    assert "independent Gaussian" in fs.signal_local_std.__doc__


def test_fringe_help_names_2d_method():
    y, x = np.mgrid[:64, :64]
    image = 0.5 + 0.28 * np.cos(2 * np.pi * (4 * x + 3 * y) / 64) + 0.035 * x / 63
    assert fs.wave_dominant_frequency(image, window="none")["period_px"] == pytest.approx(12.8)
    summary = fs.wave_fringe_period.__doc__.splitlines()[0]
    assert "axis-aligned" in summary.lower() and "wave_dominant_frequency" in summary


def test_generated_help_explains_nary_and_barcode():
    docs = Path(__file__).resolve().parents[1] / "docs" / "ops" / "2d"
    notes = list((docs / "nary").glob("*.md"))
    assert len(notes) == 17
    for note in notes:
        inputs = "image, kernel" if note.stem == "convol_image" else "img1, img2"
        assert "fullseye.apply([%s" % inputs in note.read_text(encoding="utf-8")
    note = (docs / "barcode" / "decode_barcode.md").read_text(encoding="utf-8")
    assert "HALCON 相当**: `find_bar_code`" not in note
    assert "decode_barcode_profile" in note
