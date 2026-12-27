import warnings

import numpy as np
import pytest

from final_genuine import apply_texture_inspection_model, create_texture_inspection_model


def test_unreadable_pixels_are_not_clean_and_spoil_only_their_windows():
    rng = np.random.default_rng(2)
    good = [rng.normal(0.5, 0.05, (60, 70)) for _ in range(3)]
    model = create_texture_inspection_model(good, patch=8)
    photo = rng.normal(0.5, 0.05, (60, 70))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        clean = apply_texture_inspection_model(model, photo, thresh=6.0)
    assert clean["num_unseen"] == 0 and not clean["defects"].any()
    photo[20:24, 30:36] = np.nan
    with pytest.warns(RuntimeWarning, match="not inspected"):
        r = apply_texture_inspection_model(model, photo, thresh=6.0)
    # every window of 8 x 8 that holds one of the 4 x 6 pixels
    assert r["num_unseen"] == (4 + 7) * (6 + 7) == r["defects"].sum() and r["defects"][20:24, 30:36].all()
    seen = ~r["defects"]
    assert np.allclose(r["anomaly_map"][seen], clean["anomaly_map"][seen], rtol=0, atol=1e-6)


def test_model_from_unreadable_images_is_refused():
    im = np.full((20, 20), 0.5)
    im[3, 3] = np.nan
    with pytest.raises(ValueError, match="NaN or infinite"):
        create_texture_inspection_model([im])
