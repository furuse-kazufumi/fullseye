"""回帰: 低コントラストの有効画素 / Regression: faint valid pixels."""

import numpy as np
import pytest

import matching
from matching import ncc_locate_ex, ncc_map_partial, shape_locate_fine


@pytest.mark.parametrize("clipped,offset", [(False, 2400), (True, 8700)])
def test_partial_ncc_recovers_a_one_count_mark(clipped, offset):
    rng = np.random.default_rng(offset)
    template = rng.integers(0, 2, size=(9, 11))
    image = np.full((39, 63), float(offset))
    image[:, 31:] = 61_000
    image[24:33, 43:54] += template
    image[28, 48:51] += 4000
    first = -3 if clipped else 9
    image[7:16, max(first, 0):first + 11] += template[:, max(-first, 0):]
    if clipped:
        image[10, 3] = np.nan
    centre = (11, first + 5)
    overlap = 0.65 if clipped else 1.0
    scores = ncc_map_partial(template, image, min_overlap=overlap)
    found = ncc_locate_ex(template, image, min_overlap=overlap)
    print(centre, scores[centre], (found["row"], found["col"]), found["score"])
    assert scores[centre] == pytest.approx(1.0, abs=1e-14, rel=0)
    assert (found["row"], found["col"]) == centre
    if not clipped:
        shape = shape_locate_fine(template, image, step_deg=360, refine=False)
        assert shape["score"] == pytest.approx(1.0, abs=1e-14, rel=0)
        assert (shape["row"], shape["col"]) == centre


def test_partial_ncc_centres_the_overlapping_template_subset():
    template = np.array([[80_000_000, 1, 3, 0], [80_000_000, 2, -1, 4], [80_000_000, 8, 0, 2]])
    image = np.zeros((9, 13))
    image[3:6, :3] = 12 - template[:, 1:]
    scores = ncc_map_partial(template, image, min_overlap=0.75)
    assert scores[4, 1] == pytest.approx(-1.0, abs=1e-14, rel=0)


@pytest.mark.parametrize("seed,amp_rival,amp_exact,change", [
    (21, 1.7e-5, 4.6e-5, 0.0011), (189, 1.9e-5, 4.9e-5, 0.0014),
])
def test_partial_ncc_ranks_near_ties_with_local_scores(seed, amp_rival, amp_exact, change):
    rng = np.random.default_rng(seed)
    template = rng.normal(size=(9, 11))
    image = rng.normal(0, 0.002, (43, 67))
    image[:14, 46:] += 1
    altered = template.copy()
    altered[2, 4] += change
    image[13:22, 14:25] = 0.93 + amp_rival * altered
    image[27:36, 48:59] = 0.89 + amp_exact * template
    exact = (31, 53)
    rival = (17, 19)
    expected = np.corrcoef(template.ravel(), altered.ravel())[0, 1]
    scores = ncc_map_partial(template, image, min_overlap=1)
    assert scores[exact] == 1.0
    assert scores[rival] == pytest.approx(expected, abs=2e-15, rel=0)
    found = ncc_locate_ex(template, image, min_overlap=1, ambiguity=(1 - expected) / 2)
    assert (found["row"], found["col"], found["status"]) == (*exact, "ok")
    assert found["margin"] == pytest.approx(1 - expected, abs=2e-15, rel=0)


@pytest.mark.parametrize("seed,shape,tshape,level", [(103, (211, 281), (23, 29), 18500),
                                                    (788, (219, 297), (28, 31), 27100)])
def test_dense_weak_windows_are_batched(seed, shape, tshape, level, monkeypatch):
    scanned = 0
    direct = matching._MaskedNCC._score_low_variance

    def record(self, out, candidates, template, mask):
        nonlocal scanned
        scanned += np.count_nonzero(candidates & (self.image < 40000))
        return direct(self, out, candidates, template, mask)

    monkeypatch.setattr(matching._MaskedNCC, "_score_low_variance", record)
    rng = np.random.default_rng(seed)
    template = rng.integers(0, 7, tshape)
    image = rng.integers(level, level + 2, shape).astype(np.uint16)
    image[:71] = 61201
    h, w = tshape
    image[16:16 + h, 57:57 + w] = 47719 + 971 * template
    score = ncc_map_partial(template, image, min_overlap=1)
    peak = (16 + h // 2, 57 + w // 2)
    assert np.unravel_index(np.nanargmax(score), score.shape) == peak
    assert score[peak] == pytest.approx(1.0, abs=1e-13, rel=0)
    region = image[100:100 + h, 75:75 + w]
    expected = np.corrcoef(template.ravel(), region.ravel())[0, 1]
    assert score[100 + h // 2, 75 + w // 2] == pytest.approx(expected, abs=2e-14, rel=0)
    assert scanned < image.size // 10
