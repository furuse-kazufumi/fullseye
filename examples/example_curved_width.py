# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""指定した中心線で円弧、欠測、短い切欠きを測る / Measure an arc, a gap and a short notch on supplied paths."""

import numpy as np
from scipy.ndimage import gaussian_filter

import fullseye as fs

RADIUS = 36.0
CENTER = (82.25, 59.4)


def width_at(angle):
    """半径方向の真の幅 / True width along each radius."""
    return 8.0 + 2.0 * np.sin(4 * angle)


def picture(*, broken=False):
    """解析形状の画素積分 / Integrate the analytic band at 16×16 samples per pixel."""
    sub = (np.arange(16) + 0.5) / 16 - 0.5
    y = np.arange(110)[:, None, None, None] - CENTER[0] + sub[None, None, :, None]
    x = np.arange(120)[None, :, None, None] - CENTER[1] + sub[None, None, None, :]
    angle = np.arctan2(x, -y)
    distance = np.hypot(x, y) - RADIUS
    inside = (np.abs(angle) < 1.12) & (np.abs(distance) < width_at(angle) / 2)
    if broken:
        inside &= np.abs(angle) > 0.18
    coverage = inside.mean(axis=(2, 3))
    return gaussian_filter(0.8 - 0.6 * coverage, 0.6)


def short_notch():
    """検出限界より短い切欠き / Measure a picture with a notch below the visible length."""
    rows, cols = np.ogrid[:69, :107]
    row = 32.27
    start, end = 44.12, 44.67
    normal_width, notch_width = 16.4, 13.4

    def coverage(position, low, high):
        return np.maximum(0., np.minimum(position + 0.5, high) - np.maximum(position - 0.5, low))

    notch = coverage(cols, start, end)
    outer = coverage(rows, row - normal_width / 2, row + normal_width / 2)
    inner = coverage(rows, row - notch_width / 2, row + notch_width / 2)
    image = 0.12 + 0.72 * gaussian_filter(outer * (1 - notch) + inner * notch, 1.8)
    # 手で置く場合と同じ順序の点列 / Supply the in-order points as you would click them.
    path = [[row, 11.4], [row, 95.8]]
    table = fs.ledger.measure_curved_width(image, path, step=0.65, polarity="bright")
    minimum = table["narrowest"]["width"]
    np.testing.assert_allclose(minimum, normal_width, atol=0.5)
    assert end - start < table["smallest_visible"]["length_px"]
    assert table["extrema_confirmed"]["narrowest"]
    print(f"Short notch length {end - start:.2f} px, true width {notch_width:.2f} px, measured minimum {minimum:.2f} px.")
    print_visibility(table)


def print_visibility(table):
    """確認結果と検出限界を表示 / Print confirmation and the paired detection limit."""
    flags, limit = table["extrema_confirmed"], table["smallest_visible"]
    print(f"Minimum confirmed {flags['narrowest']}. Maximum confirmed {flags['widest']}.")
    print(f"Estimated 95% detection limit on good stations is a {limit['width_change_px']:.2f} px width change "
          f"over {limit['length_px']:.2f} px along the supplied path. Confirmation requires full good coverage.")


def main():
    """位置、幅、欠測を検証 / Assert absolute widths, locations and missing sections."""
    angle = np.linspace(-0.89, 0.89, 240)
    # 既知の中心線を渡す / Supply the known centre line.
    path = np.array(CENTER) + RADIUS * np.column_stack([-np.cos(angle), np.sin(angle)])
    measured = fs.ledger.measure_curved_width(picture(), path, polarity="dark")
    r, c = (measured["center"] - CENTER).T
    actual_angle = np.arctan2(c, -r)
    assert np.all(measured["valid"])
    error = measured["width"] - width_at(actual_angle)
    np.testing.assert_allclose(error, 0, atol=0.25)
    for name, truth_angle, truth_width in (("narrowest", -np.pi / 8, 6), ("widest", np.pi / 8, 10)):
        extremum = measured[name]
        assert abs(actual_angle[extremum["index"]] - truth_angle) * RADIUS < 5
        assert abs(extremum["width"] - truth_width) < 0.25
        print(f"{name} {extremum['width']:.3f} px at row,col {extremum['center'].round(2)}")
    print_visibility(measured)
    broken = fs.ledger.measure_curved_width(picture(broken=True), path, polarity="dark")
    gap = np.abs(actual_angle) < 0.11
    assert np.isnan(broken["width"][gap]).all()
    assert np.all(broken["valid"][np.abs(actual_angle) > 0.27])
    assert not any(broken["extrema_confirmed"].values())
    print(f"Worst width error {np.max(np.abs(error)):.3f} px. Missing {np.count_nonzero(~broken['valid'])} sections.")
    print_visibility(broken)
    short_notch()


if __name__ == "__main__":
    main()
