import numpy as np
import pytest

import shapematch
from shapematch import _field_parts, _score_at


def _previous_search(models, pyr, fields, n_cand: int = 12, _trace=None):
    top = len(models) - 1
    mh, mw = models[top]["shape"]
    gxT, gyT, magT, normT = _field_parts(fields[top])
    Ht, Wt = pyr[top].shape
    cand = []
    for r0 in range(mh // 2, max(mh // 2 + 1, Ht - mh // 2)):
        for c0 in range(mw // 2, max(mw // 2 + 1, Wt - mw // 2)):
            cand.append((_score_at(models[top], gyT, gxT, magT, r0, c0,
                                   normalised=normT), r0, c0))
    if not cand:
        return None
    cand.sort(key=lambda z: -z[0])
    cand = cand[:n_cand]
    if _trace is not None:
        _trace.append(list(cand))

    for L in range(top - 1, -1, -1):
        gxL, gyL, magL, normL = _field_parts(fields[L])
        HL, WL = pyr[L].shape
        mhL, mwL = models[L]["shape"]
        nxt = []
        scores = {}
        for _, r0, c0 in cand:
            for dr in (-2, -1, 0, 1, 2):
                for dc in (-2, -1, 0, 1, 2):
                    r, c = r0 * 2 + dr, c0 * 2 + dc
                    if not (mhL // 2 <= r < HL - mhL // 2
                            and mwL // 2 <= c < WL - mwL // 2):
                        continue
                    key = (r, c)
                    if key not in scores:
                        scores[key] = _score_at(models[L], gyL, gxL, magL, r, c,
                                                normalised=normL)
                    nxt.append((scores[key], r, c))
        if not nxt:
            return None
        nxt.sort(key=lambda z: -z[0])
        cand = nxt[:n_cand]
        if _trace is not None:
            _trace.append(list(cand))
    return cand[0]


@pytest.mark.parametrize("seed", range(24))
def test_shape_search_matches_previous_candidates(monkeypatch, seed):
    rng = np.random.default_rng(seed)
    template = rng.uniform(0.0, 1.0, (16 + seed % 4, 18))
    image = rng.uniform(0.0, 1.0, (67, 2 * 71))[:, ::2]
    image[17:17 + len(template), :18] = template
    if seed % 6 == 0:
        image.fill(0.0)
    if seed % 6 == 1:
        image[-2:, :2] = np.nan
    if seed % 6 == 2:
        image = image.astype(">f8")
    if seed % 6 == 3:
        image = image[:1, :1]
    if seed % 6 == 4:
        image = image[:0]
    image.setflags(write=False)
    metric = ("use_polarity", "ignore_global_polarity", "ignore_local_polarity")[seed // 2 % 3]
    model = shapematch.create_shape_model(template, metric=metric)
    if seed % 6 == 5:
        model = {**model, "pts": model["pts"].tolist(), "grad": model["grad"].tolist(),
                 "template": model["template"].tolist()}
    actual = shapematch.find_shape_model(model, image, num_levels=2, n_cand=1 + seed % 12)
    monkeypatch.setattr(shapematch, "_search_with_pyramid", _previous_search)
    expected = shapematch.find_shape_model(model, image, num_levels=2, n_cand=1 + seed % 12)
    assert actual == expected
