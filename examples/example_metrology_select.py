"""隠れた円弧を避けて円を測る。 / Measure a circle while skipping a hidden arc."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fullseye as fs  # noqa: E402


def main():
    row, col, radius = 63.7, 64.2, 33.0
    rr, cc = np.indices((128, 128), dtype=float)
    d = np.hypot(rr - row, cc - col) - radius
    angle = np.arctan2(rr - row, cc - col) % (2 * np.pi)
    hidden_end = 0.3 * 2 * np.pi
    # 正しい縁は暗から明、外側に同じ極性の強い縁。 / A stronger outer edge has the same polarity.
    image = 0.4 * np.clip(d + 0.5, 0, 1) + np.clip(d - 5.0, 0, 1)
    image[angle < hidden_end] = 0.8
    image += np.random.default_rng(13).normal(0, 0.01, image.shape)

    model = fs.ledger.create_metrology_model()
    fs.ledger.add_metrology_object_circle_measure(model, row + 0.5, col - 0.3, radius + 0.4, n=80)
    result = fs.ledger.apply_metrology_model_select(
        model, image, measure_length=7, transition="positive", select="nearest",
        angle_range=(hidden_end + 0.12, 2 * np.pi - hidden_end - 0.24), outlier_tolerance=0.8,
    )[0]
    fit = result["params"]
    assert fit is not None, result.get("error")
    np.testing.assert_allclose([fit["row"], fit["col"], fit["radius"]], [row, col, radius],
                               rtol=0, atol=0.15)
    assert np.all(result["amplitudes"] > 0.2)
    assert {"outside_angle_range", "not_selected"} <= {p["reason"] for p in result["dropped_points"]}
    print(f"PASS  radius {fit['radius']:.4f} px, signed error {fit['radius'] - radius:+.4f} px")


if __name__ == "__main__":
    main()
