"""等輝度の塗装境界に直線を当てはめる。 / Fit a line to an equal-luminance paint boundary."""

import numpy as np
from scipy.ndimage import gaussian_filter

import fullseye as fs


def half_plane_coverage(shape, normal, offset):
    """半平面の正確な画素被覆率。 / Exact area coverage of a half-plane with a unit normal."""
    rows, cols = np.ogrid[:shape[0], :shape[1]]
    distance = normal[0] * rows + normal[1] * cols - offset
    # 正方形を法線へ射影すると二つの一様分布の和になる。
    # The projection of a square onto the normal is the sum of two uniform variables.
    small, large = sorted(np.abs(normal))
    if small < np.finfo(float).eps:
        return np.clip(0.5 + distance / large, 0, 1)
    x = np.clip(distance + (small + large) / 2, 0, small + large)
    return np.where(
        x < small, x**2 / (2 * small * large),
        np.where(x < large, (x - small / 2) / large, 1 - (small + large - x)**2 / (2 * small * large)),
    )


def main():
    shape = 96, 112
    normal = np.array([0.0, 1.0])
    offset = 55.25
    coverage = gaussian_filter(half_plane_coverage(shape, normal, offset), 0.8)
    # BT.601 の重みとの内積がゼロの色差。 / The paint difference is orthogonal to the BT.601 weights.
    paints = np.array([0.587, -0.299, 0.0])
    rgb = 0.5 + (coverage[..., None] - 0.5) * paints
    gray = fs.apply(rgb, "rgb1_to_gray")
    assert np.ptp(gray) < 1e-12
    assert not fs.apply(gray, "edges_sub_pix")["cs"]

    edges = fs.apply(rgb, "edges_color_sub_pix_dizenzo")
    line, = fs.apply(edges, "fit_line_contours")["cs"]
    np.testing.assert_allclose(line @ normal, offset, atol=0.1)
    assert fs.apply(edges, "total_length") == shape[0] - 1
    print(f"True column {offset:.3f} px, fitted {line[0] @ normal:.3f} px")


if __name__ == "__main__":
    main()
