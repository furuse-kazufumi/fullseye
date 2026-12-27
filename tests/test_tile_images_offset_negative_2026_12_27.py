"""Truth: pixel by pixel, canvas[r + r0, c + c0] = picture[r, c] where that exists."""
import numpy as np
import image_channels as ic


def test_every_offset():
    im = np.arange(1.0, 13).reshape(3, 4)
    for r0 in range(-9, 9):
        for c0 in range(-9, 9):
            want = np.zeros((6, 7))
            for r in range(3):
                for c in range(4):
                    if 0 <= r + r0 < 6 and 0 <= c + c0 < 7:
                        want[r + r0, c + c0] = im[r, c]
            assert np.array_equal(ic.tile_images_offset([im], [(r0, c0)], (6, 7)), want), (r0, c0)
