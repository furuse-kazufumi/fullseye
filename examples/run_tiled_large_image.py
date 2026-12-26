# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Particles on a picture that is never in memory as a whole: ``fullseye.run_tiled``.

    python examples/run_tiled_large_image.py [side in pixels, default 4000]

Writes a TIFF of side x side pixels strip by strip (uneven light, particles at known places), runs
``tophat`` -> ``otsu`` on it from file to file within 64 MiB, and counts the particles in the mask file, again strip by
strip. With 20000 (400 megapixels) the ordinary call would need more than 6 GB.
"""
import os
import sys
import tempfile
import time

import numpy as np
import tifffile

import fullseye


def make_picture(path, side, pitch=200):
    """One 5 x 5 particle per *pitch* x *pitch* field, light falling off to the right; returns their number."""
    picture = tifffile.memmap(path, shape=(side, side), dtype=np.uint8, photometric="minisblack")
    light = np.linspace(150, 50, side)
    rng = np.random.default_rng(0)
    for y in range(0, side, pitch):
        strip = light + rng.normal(0, 2, (min(pitch, side - y), side))
        if strip.shape[0] == pitch:
            for x in range(0, side - pitch + 1, pitch):
                dy, dx = rng.integers(10, pitch - 15, 2)
                strip[dy:dy + 5, x + dx:x + dx + 5] += 80
        picture[y:y + pitch] = strip.clip(0, 255).astype(np.uint8)
    picture.flush()
    return (side // pitch) ** 2


def count_particles(path, pitch=200):
    """Blobs in the mask file, one strip at a time (no particle crosses a strip of this picture)."""
    mask = tifffile.memmap(path, mode="r")
    return sum(int(fullseye.apply(np.array(mask[y:y + pitch]), "count_obj")) for y in range(0, mask.shape[0], pitch))


def main(side=4000):
    with tempfile.TemporaryDirectory() as folder:
        source, result = os.path.join(folder, "wafer.tif"), os.path.join(folder, "mask.tif")
        there = make_picture(source, side)
        start = time.perf_counter()
        fullseye.run_tiled(source, [("tophat", 1.0, 0.5), "otsu"], out=result, memory_limit=64 * 2**20)
        seconds = time.perf_counter() - start
        found = count_particles(result)
        print("%d x %d pixels, 64 MiB, %.1f s: %d of %d particles" % (side, side, seconds, found, there))
        # Operators that need the whole picture are refused with an alternative, before anything is written.
        try:
            fullseye.run_tiled(source, "watersheds", out=result)
        except fullseye.TilingError as error:
            print("refused:", error)
        assert found == there
    return found


if __name__ == "__main__":
    main(*map(int, sys.argv[1:2]))
