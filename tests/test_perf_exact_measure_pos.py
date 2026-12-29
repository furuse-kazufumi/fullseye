"""旧版との照合。 / Comparison with the previous implementation."""

import warnings

import numpy as np
import pytest

import fullseye
import measuring1d


def _previous_check_measure_input(image, measure, sigma, op):
    im = np.asarray(image)
    if np.iscomplexobj(im):
        raise ValueError("%s: image must be real-valued; complex images are not supported" % op)
    if im.dtype.kind in "fc" and not np.isfinite(im).all():
        raise ValueError("%s: image has %d non-finite value(s) (nan/inf) — an edge next to one "
                         "vanishes without a sign; fill or mask them first"
                         % (op, int(np.count_nonzero(~np.isfinite(im)))))
    s = float(sigma)
    if not np.isfinite(s) or s < 0:
        raise ValueError("%s: sigma must be a finite number >= 0 (0 = no smoothing), got %r" % (op, sigma))
    if im.ndim == 2:
        H, W = im.shape
        r = np.asarray(measure["rows"], float)
        c = np.asarray(measure["cols"], float)
        out = (r < -0.5) | (r > H - 0.5) | (c < -0.5) | (c > W - 0.5)
        if out.all():
            raise ValueError("%s: the whole measure line lies outside the %dx%d image — nothing to "
                             "measure (the profile would be extrapolated)" % (op, H, W))
        if out.any():
            import warnings  # noqa: PLC0415
            warnings.warn("%s: %d of %d measure point(s) lie outside the %dx%d image; the profile "
                          "there is extrapolated from the nearest pixel" % (op, int(out.sum()), out.size, H, W),
                          RuntimeWarning, stacklevel=3)


@pytest.mark.parametrize("seed", range(28))
def test_measure_pos_preserves_signed_edges_warnings_and_rejections(monkeypatch, seed):
    rng = np.random.default_rng(seed)
    shape = (257, 287) if seed < 14 else (481, 640)
    image = rng.random(shape) * .02
    image[:, 129:146] += .8
    kind = seed % 14
    if kind == 0:
        image[-1, -1] = np.nan
    elif kind == 1:
        image[0, 0] = np.inf
        image[-1, -1] = -np.inf
    elif kind == 2:
        image = image[::-1, ::-1]
    elif kind == 3:
        image = image.astype(">f8")
    elif kind == 4:
        image = image[:1, :1]
    elif kind == 5:
        image = image[:0]
    elif kind == 6:
        image = np.ma.array(image, mask=(image < .01))
    elif kind == 7:
        image = (image * 255).astype(np.uint8)
    elif kind == 13:
        image = image.view(np.recarray)
    image.setflags(write=False)
    measure = measuring1d.gen_measure_rectangle2(12, 6 if kind == 8 else 137,
                                                .08, 17, 3, shape)
    sigma = -1 if kind == 9 else rng.uniform(.6, 1.2)

    def observe():
        with warnings.catch_warnings(record=True) as logged:
            warnings.simplefilter("always")
            try:
                result = measuring1d.measure_pos(image, measure, sigma=sigma)
            except ValueError as exc:
                result = type(exc), str(exc)
        return result, [(warning.category, str(warning.message)) for warning in logged]

    with monkeypatch.context() as old:
        old.setattr(measuring1d, "_check_measure_input", _previous_check_measure_input)
        expected = observe()
    assert observe() == expected
    if kind not in range(10):
        assert [item["polarity"] for item in expected[0]] == ["positive", "negative"]


@pytest.mark.parametrize("route, count", [("direct", 1), ("ledger", 56)])
def test_vga_measure_pos_scans_the_image_in_one_pass(monkeypatch, route, count):
    image = np.zeros((480, 640))
    image[:, 200:300] = .75
    scans = []
    isfinite = np.isfinite

    def observe_scan(values, *args, **kwargs):
        if isinstance(values, np.ndarray) and np.shares_memory(values, image):
            scans.append(values.shape)
        return isfinite(values, *args, **kwargs)

    monkeypatch.setattr(measuring1d.np, "isfinite", observe_scan)
    measure_pos = measuring1d.measure_pos if route == "direct" else fullseye.ledger.measure_pos
    for row in range(20, 20 + count):
        rect = measuring1d.gen_measure_rectangle2(row, 250, 0, 80, 3, image.shape)
        edges = measure_pos(image, rect, sigma=0)
        assert [(edge["row"], edge["col"], edge["amplitude"]) for edge in edges] == [
            (row, 199.5, .75), (row, 299.5, -.75),
        ]
    assert len(scans) == count
    assert all(shape == image.shape for shape in scans)
