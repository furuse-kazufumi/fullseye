"""旧版との照合。 / Comparison with the previous implementation."""

import warnings

import numpy as np
import pytest

import matching
from matching import _quadratic_offset
from numpy.lib.stride_tricks import sliding_window_view


def _previous_ncc_exact_windows(out, img, t0, coordinates, h, w, *, local_scale=False):
    if not len(coordinates):
        return
    import native_kernels
    if not local_scale and img.dtype == np.float64 and img.size <= 2 * len(coordinates) * h * w and img.size < 65536:
        done = native_kernels.try_lists("window_scores", [img, t0, coordinates], (*img.shape, h, w), len(coordinates), bits=False)
        if done is not None:
            out[coordinates[:, 0], coordinates[:, 1]] = done
            return
    windows = sliding_window_view(img, (h, w))
    bytes_per_window = h * w * np.dtype(np.float64).itemsize
    block_size = max(1, (64 * 1024**2) // (4 * bytes_per_window))
    for start in range(0, len(coordinates), block_size):
        block = coordinates[start:start + block_size]
        flat = windows[block[:, 0], block[:, 1]].reshape(len(block), -1)
        constant = np.max(flat, axis=1) == np.min(flat, axis=1)
        if local_scale:
            scales = np.max(np.abs(flat), axis=1)
            work = np.divide(flat, scales[:, None], out=np.zeros_like(flat),
                             where=scales[:, None] != 0.0)
        else:
            work = flat
        centered = work - work.mean(axis=1, keepdims=True)
        norms = np.fromiter((np.linalg.norm(row) for row in centered),
                            dtype=np.float64, count=len(block))
        numerators = (centered * t0.ravel()).sum(axis=1)
        values = np.divide(numerators, norms, out=np.zeros(len(block)),
                           where=(norms != 0.0) & ~constant)
        values[np.abs(values - 1.0) <= 8.0 * np.finfo(np.float64).eps] = 1.0
        values[np.abs(values + 1.0) <= 8.0 * np.finfo(np.float64).eps] = -1.0
        out[block[:, 0], block[:, 1]] = values


def _previous_ncc_candidates(score_map, shape, min_score, num_matches, max_overlap,
                    min_distance, subpixel, origin):
    h, w = shape
    order = np.argsort(-score_map, axis=None, kind="stable")
    accepted = []
    for flat_index in order:
        map_index = np.unravel_index(int(flat_index), score_map.shape)
        r0, c0 = int(map_index[0]), int(map_index[1])
        score = float(score_map[r0, c0])
        if score < min_score:
            break
        if min_distance is not None:
            suppressed = any(
                abs(r0 - other[0]) <= min_distance
                and abs(c0 - other[1]) <= min_distance
                for other in accepted
            )
        else:
            suppressed = False
            for other_r, other_c in accepted:
                overlap_h = max(0, h - abs(r0 - other_r))
                overlap_w = max(0, w - abs(c0 - other_c))
                intersection = overlap_h * overlap_w
                iou = intersection / (2 * h * w - intersection)
                if iou > max_overlap:
                    suppressed = True
                    break
        if suppressed:
            continue
        accepted.append((r0, c0))
        row, col = r0 + origin[0], c0 + origin[1]
        match = {"row": row, "col": col, "column": col, "row_tl": r0,
                 "col_tl": c0, "score": score}
        if subpixel == "interpolation":
            dr, dc = _quadratic_offset(score_map, r0, c0)
            match["row_sub"] = float(row + dr)
            match["col_sub"] = float(col + dc)
        yield match
        if len(accepted) >= num_matches:
            break


@pytest.mark.parametrize("seed", range(28))
def test_multiple_matches_keep_scores_ties_and_diagnostics(monkeypatch, seed):
    rng = np.random.default_rng(seed)
    image = rng.random((78, 194))[:, ::2]
    template = image[11:20, 4:13].copy()
    image[25:34, 25:34] = template
    image[-9:, -9:] = template
    kind = seed % 14
    if kind == 0:
        image[:20] = .25
    elif kind == 1:
        image.fill(.25)
    elif kind == 2:
        image = image[::-1].astype(">f8")
    elif kind == 3:
        image = image[:1, :1]
    elif kind == 4:
        image = image[:0]
    elif kind == 5:
        image[2, 3] = np.nan
    elif kind == 6:
        image = np.ma.array(image, mask=image < .2)
    elif kind == 7:
        image *= 1e-310
    elif kind == 8:
        image[2, 3] = np.inf
    elif kind == 12:
        image[:40] = .25
    elif kind == 13:
        image = image.view(np.recarray)
    image.setflags(write=False)
    model = matching.create_ncc_model(template)
    options = dict(num_matches=5, min_score=0.0 if seed % 3 == 0 else .45,
                   subpixel="interpolation", min_distance=4 if seed % 2 else None)
    if kind == 9:
        options.update(angle_start=-.2, angle_extent=.4)
    elif kind == 12:
        model["t0n"] = model["t0n"].view(np.recarray)

    def observe():
        with warnings.catch_warnings(record=True) as logged, np.errstate(under="warn" if kind == 7 else "ignore"):
            warnings.simplefilter("always")
            try:
                result = matching.find_ncc_model(model, image, **options)
            except (ValueError, NotImplementedError) as exc:
                result = type(exc), str(exc)
        return result, [(note.category, str(note.message)) for note in logged]

    with monkeypatch.context() as old:
        old.setattr(matching, "_ncc_exact_windows", _previous_ncc_exact_windows)
        old.setattr(matching, "_ncc_candidates", _previous_ncc_candidates)
        expected = observe()
    assert observe() == expected


def test_ncc_sparse_score_selection_keeps_first_ties_and_nans():
    score_map = np.zeros((80, 100))
    score_map[5, 4:18] = 1.0
    score_map[70, 50] = 1.0
    score_map[31, 64] = .75
    args = ((7, 9), .7, 6, .5, 3, "interpolation", (4, 5))
    expected = list(_previous_ncc_candidates(score_map, *args))
    assert [item["col_tl"] for item in expected] == [4, 8, 12, 16, 50, 64]
    assert list(matching._ncc_candidates(score_map, *args)) == expected
    score_map[0, 0] = np.nan
    assert list(matching._ncc_candidates(score_map, *args)) == expected


def test_ncc_score_selection_keeps_numpy_scalar_threshold_rules():
    score_map = np.zeros((80, 100))
    score_map[3, 9] = np.nextafter(.5, 0)
    args = ((7, 9), np.float32(.5), 2, .5, None, "none", (4, 5))
    assert list(matching._ncc_candidates(score_map, *args)) == list(_previous_ncc_candidates(score_map, *args))


@pytest.mark.parametrize("shape", [(8, 8), (8, 9), (9, 8), (1, 64), (64, 1)])
def test_ncc_constant_window_filter_is_aligned_at_both_borders(monkeypatch, shape):
    import native_kernels

    monkeypatch.setattr(native_kernels, "try_lists", lambda *args, **kwargs: None)
    image = np.full((70, 73), .1)
    image[0, 0] = -.75
    image[-1, -1] = .9
    image[36:38, 33:35] = .8
    image[24:26, :16] = -0.0
    t0 = matching.create_ncc_model(np.random.default_rng(12).random(shape))["t0n"]
    h, w = shape
    out = np.ones((image.shape[0] - h + 1, image.shape[1] - w + 1))
    coordinates = np.argwhere(out > 0)
    reference = out.copy()
    _previous_ncc_exact_windows(reference, image, t0, coordinates, h, w)
    matching._ncc_exact_windows(out, image, t0, coordinates, h, w)
    np.testing.assert_array_equal(out, reference)
