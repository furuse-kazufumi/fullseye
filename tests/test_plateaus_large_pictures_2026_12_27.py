"""Truth: squares drawn at known places in a picture above the former limit of 200,000 pixels."""
import numpy as np
import fullseye as fs


def test_large_picture():
    im = np.full((500, 520), 0.5)
    want = []
    for k, (y, x) in enumerate([(40, 60), (200, 300), (450, 480)]):
        im[y:y + 7, x:x + 11] = 0.0 if k < 2 else 1.0
        want.append((y + 3.0, x + 5.0))
    low = np.vstack(fs.apply(im, "sp_lowlands_center", 0.5, 0.5, on_error="raise")["cs"])
    assert sorted(map(tuple, low)) == want[:2]
    flat = np.vstack(fs.apply(im, "sp_plateaus", 0.5, 0.5, on_error="raise")["cs"])
    assert len(flat) == 4 and all(any(np.allclose(w, p) for p in flat) for w in want)


def test_noise_does_not_take_quadratic_time():
    im = np.random.default_rng(0).random((460, 460))
    low = fs.apply(im, "sp_lowlands_center", 0.5, 0.5, on_error="raise")["cs"]
    assert 100 < len(low) < 460 * 460 / 2                   # two neighbours cannot both be the lowest
