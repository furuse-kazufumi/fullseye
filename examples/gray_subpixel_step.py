"""既知のグレー段差を測り、黒つぶれでは推定を控える。 / Measure a known gray step and decline a clipped fit."""

import numpy as np
from scipy.ndimage import gaussian_filter1d

import fullseye as fs


def main():
    shape = (65, 83)
    boundary = 40.31
    # 垂直境界の被覆率は画素内の右側の長さ。 / Pixel area on the bright side of a vertical boundary.
    area = np.clip(np.arange(shape[1]) + 0.5 - boundary, 0, 1)
    blurred = gaussian_filter1d(area, 1.1)
    noise = np.random.default_rng(63).normal(0, 2 / 255, shape)
    image = 0.18 + 0.64 * blurred + noise
    contour = fs.apply(image, "edges_sub_pix_step", on_error="raise")
    points, = contour["cs"]
    error = points[:, 1] - boundary
    np.testing.assert_array_equal(np.rint(points[:, 0]), np.arange(shape[0]))
    assert np.count_nonzero(contour["refined"][0]) >= shape[0] // 2
    assert np.percentile(abs(error), 95) < 0.06
    assert abs(error.mean()) < 0.03
    print(f"True column {boundary:.3f} px, fitted {points[:, 1].mean():.3f} px")

    clipped = np.broadcast_to(np.maximum(blurred - 0.25, 0), shape)
    result = fs.apply(clipped, "edges_sub_pix_step", on_error="raise")
    assert result["cs"] and not np.any(np.concatenate(result["refined"]))
    assert np.isnan(np.concatenate(result["standard_error"])).all()
    print("Black clipping kept the Sobel ridge and left its location uncertainty unavailable.")


if __name__ == "__main__":
    main()
