import numpy as np

import fullseye as fs
from imgmetrics import MetricContractError, _binned
from speed3_support import assert_same, outcome


def old_impl(a, b, bins=64, data_range=None):
    x, y, nb, rng = _binned(a, b, bins, data_range)
    h, _, _ = np.histogram2d(x, y, bins=nb, range=[rng, rng])
    total = h.sum()
    if total == 0:
        raise MetricContractError("no samples fell inside the data range; check data_range")
    return h / total


def test_joint_histogram_matches_original():
    rng = np.random.default_rng(18231)
    for i in range(224):
        shape = (138 + i % 7, 139 + i % 13) if i < 104 else (2 + i % 29, 2 + i % 43)
        a = rng.integers(i % 100, 256, shape, dtype=np.uint8)
        b = rng.integers(i % 81, 256, shape, dtype=np.uint8)
        mode = i % 8
        if mode == 0:
            b = a[::-1, ::-1].T.copy().T
        elif mode == 1:
            a, b = a.astype(np.uint16), b.astype(np.uint16)
        elif mode == 2:
            a, b = a.astype(np.float64) / 255.0, b.astype(np.float64) / 255.0
        elif mode == 3:
            a = np.full_like(a, a.min())
        elif mode == 4:
            a, b = a[::-2], b[1::2] if len(b) % 2 == 0 else b[::2]
        bins = (2, 7, 31, 64, 251, 256, 257)[i % 7]
        span = (None, 1.0, 31.0, 73.25, 254.0, 1e-20, 1e40)[i % 7]
        assert_same(outcome(fs.joint_histogram, a, b, bins, span), outcome(old_impl, a, b, bins, span), i)

    values = np.arange(256, dtype=np.uint8)
    a, b = np.meshgrid(values, values, indexing="ij")
    for bins, span in ((64, None), (7, 127.0), (256, 254.0), (31, 254.125),
                       (np.int32(64), 255.0), (2, .001), (32, 0), (12, np.nan), (0, None), (3.1, None)):
        assert_same(outcome(fs.joint_histogram, a, b, bins, span),
                    outcome(old_impl, a, b, bins, span), (bins, span))
    for i, (x, y) in enumerate(((a[:0], b[:0]), (a[:, :3], b), (a, b.astype(float)),
                                (a, b.astype(float) * np.nan), (np.ma.array(a, mask=a == 0), b))):
        assert_same(outcome(fs.joint_histogram, x, y), outcome(old_impl, x, y), ("extra", i))
