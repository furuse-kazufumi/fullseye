"""Show pictures to a person in windows: the last result, two side by side, a step in the middle of a pipeline."""
from __future__ import annotations

import numpy as np

import fullseye as fs


def main():
    # Bright grains on a dark ground, with noise.
    rng = np.random.default_rng(0)
    y, x = np.mgrid[:240, :320]
    grains = np.zeros((240, 320))
    for cx, cy in ((60, 60), (160, 90), (250, 70), (90, 180), (210, 170)):
        grains[(x - cx) ** 2 + (y - cy) ** 2 < 14 ** 2] = 0.8
    noisy = np.clip(grains + rng.normal(0.0, 0.15, grains.shape), 0.0, 1.0)

    # One window: the next result replaces the picture in it. The call returns at once.
    print(fs.show(noisy, title="noisy grains"))
    smooth = fs.apply(noisy, "median")
    print(fs.show(smooth, title="median"))

    # Two windows with names, left and right.
    print(fs.show(noisy, title="noisy grains", window="before", place="left"))
    print(fs.show(smooth, title="median", window="after", place="right"))

    # show_image is an op: it hands its picture on, also as a step of a pipeline. Without a screen nothing opens.
    assert fs.show_image(smooth) is smooth
    mask = fs.run_pipeline(noisy, ["median", "show_image", "otsu"])
    np.testing.assert_array_equal(mask, fs.run_pipeline(noisy, ["median", "otsu"]))

    # The windows also close by themselves, when the terminal or the agent that opened them ends.
    print(fs.windows("close", "all"))
    assert not fs.windows()["windows"]
    print("PASS: the pictures were handed on unchanged and no window is open")


if __name__ == "__main__":
    main()
