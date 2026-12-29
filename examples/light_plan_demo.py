"""V 溝の照明を選び、断面の予測と比較する。 / Choose a light for a V groove and verify the flank contrast.

Run with this checkout on PYTHONPATH:
    python examples/light_plan_demo.py --output-dir out/figures/light_plan
"""
from __future__ import annotations

import argparse
import json
import math
import os
from functools import lru_cache
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import examplefig as figs
import fullseye as fs

PITCH = 0.025
SHAPE = (128, 128)
WIDTH, DEPTH, LENGTH = 0.42, 0.09, 1.75
SURFACE = {"albedo": 0.68, "roughness": 1.0, "f0": 0.0}
ACROSS, ALONG = (0, 36, 25), (36, 0, 25)
DEFECT = {"width_mm": WIDTH, "depth_mm": DEPTH, "length_mm": LENGTH, "angle_deg": 0.0}
PHOTO_SAMPLES, REFERENCE_SAMPLES = 9, 28
FONT_MIN = 23
CANVAS = (1720, 960)


def _axis(count, pitch):
    return (np.arange(count) - (count - 1) / 2) * pitch


def _lambert(x, y, z, slope):
    """断面の拡散反射の理論値。 / Closed-form diffuse return from the cross-section."""
    ex, ey, ez = ACROSS
    d2 = (ex - x)**2 + (ey - y)**2 + (ez - z)**2
    facing = (ez - z - slope * (ey - y)) / np.sqrt(1 + slope**2)
    return (SURFACE["albedo"] / math.pi) * np.maximum(facing, 0) / (d2 * np.sqrt(d2))


def _reference():
    y = -_axis(SHAPE[0], PITCH)
    x = _axis(SHAPE[1], PITCH)
    plain = _lambert(x[None, :], y[:, None], 0, 0)
    # 独立した断面積分。 / Integrate the analytic centre cross-section over the detector pixels.
    sub = _axis(REFERENCE_SAMPLES, PITCH / REFERENCE_SAMPLES)
    q = y[:, None] + sub
    inside = np.abs(q) < WIDTH / 2
    z = np.where(inside, DEPTH * (2 * np.abs(q) / WIDTH - 1), 0)
    slope = np.where(inside, 2 * DEPTH / WIDTH * np.sign(q), 0)
    across = _lambert(x[SHAPE[1] // 2] + sub[:, None, None], q, z, slope).mean(axis=(0, 2))
    return y, np.minimum(across / (2 * np.median(plain)), 1)


def _simulate():
    lights = {name: fs.light_source("point", position=position, cos_exponent=0)
              for name, position in (("across", ACROSS), ("along", ALONG))}
    plain = np.zeros(SHAPE)
    result = fs.light_plan(plain, PITCH, DEFECT, lights, surface=SURFACE, pairs=False)
    tie = fs.light_plan(plain, PITCH, DEFECT, dict.fromkeys(lights, lights["across"]), surface=SURFACE, pairs=False)
    assert result["best"] == "across" and result["settled"] and result["margin"] > result["score_error"]
    assert not tie["settled"] and tie["margin"] == 0

    fine_shape = tuple(d * PHOTO_SAMPLES for d in SHAPE)
    fine_pitch = PITCH / PHOTO_SAMPLES
    fine_cut = fs.groove(fine_shape, fine_pitch, WIDTH, DEPTH, LENGTH, 0.0)
    # 薄い溝は中央値を動かさない。 / The narrow cut preserves the common zero-height datum.
    assert np.median(fine_cut) == 0 and fine_cut.max() == 0
    expected_minimum = -DEPTH * (1 - fine_pitch / WIDTH)
    depth_error = abs(float(fine_cut.min()) - expected_minimum)
    assert depth_error < 1e-14
    photos = {}
    for name, lt in lights.items():
        fine = fs.height_render(fine_cut, fine_pitch, lt, surface=SURFACE)["image"]
        detector = fine.reshape(SHAPE[0], PHOTO_SAMPLES, SHAPE[1], PHOTO_SAMPLES).mean(axis=(1, 3))
        blank = fs.height_render(plain, PITCH, lt, surface=SURFACE)["image"]
        photos[name] = np.minimum(detector / (2 * np.median(blank)), 1)

    y, truth = _reference()
    scan = photos["across"][:, SHAPE[1] // 2]
    # 稜線と縁から離れた画素で符号と絶対値を検証する。
    # Check sign and absolute intensity on the two regular flanks away from the kinks.
    flank = (0.19 * WIDTH < np.abs(y)) & (np.abs(y) < 0.32 * WIDTH)
    assert np.all(scan[flank & (y < 0)] > 0.5) and np.all(scan[flank & (y > 0)] < 0.5)
    error = float(np.max(np.abs(scan[flank] - truth[flank])))
    assert error < 0.004
    height = fs.groove(SHAPE, PITCH, WIDTH, DEPTH, LENGTH, 0.0)
    return result, tie, photos, height, y, truth, depth_error, error


@lru_cache
def _font(size, bold):
    return ImageFont.truetype(str(figs._japanese_font_path(bold=bold)), size)


def _label(draw, xy, text, width, *, size=FONT_MIN, color="#193348", bold=False):
    font = _font(size, bold)
    left, top, right, bottom = draw.textbbox(xy, text, font=font, anchor="lt")
    assert right - left <= width and left >= 0 and top >= 0 and bottom <= CANVAS[1], text
    draw.text(xy, text, font=font, fill=color, anchor="lt")


def _image_panel(canvas, x, data, interval, *, gray):
    rgb = figs._to_rgb8(data, signed=False, gray=gray, vrange=interval, cmap=None if gray else "viridis")
    frame = Image.fromarray(rgb).resize((322, 322), resample=Image.Resampling.BILINEAR)
    canvas.paste(frame, (x, 300))
    ramp = np.broadcast_to(np.linspace(*interval, 322), (12, 322))
    palette = figs._to_rgb8(ramp, signed=False, gray=gray, vrange=interval, cmap=None if gray else "viridis")
    canvas.paste(Image.fromarray(palette), (x, 645))


def _plot(draw, x, y, truth, observed):
    left, top, right, bottom = x + 48, 315, x + 326, 614
    draw.rectangle((left, top, right, bottom), fill="#f3f7fa")
    for level in (0, 0.5, 1):
        yy = bottom - level * (bottom - top)
        draw.line((left, yy, right, yy), fill="#c4d4df", width=1)
        _label(draw, (x, int(yy) - 12), f"{level:g}", 46)
    for v in (-0.4, 0, 0.4):
        px = left + (v + 0.4) / 0.8 * (right - left)
        draw.line((px, top, px, bottom + 6), fill="#c4d4df")
        _label(draw, (int(px) - 22, bottom + 14), f"{v:g}", 65)
    mask = np.abs(y) <= 0.4
    xx = left + (y[mask] + 0.4) / 0.8 * (right - left)
    yy = bottom - truth[mask] * (bottom - top)
    draw.line(list(zip(xx, yy)), fill="#037c72", width=4)
    for px, py in zip(xx, bottom - observed[mask] * (bottom - top)):
        draw.ellipse((px - 3, py - 3, px + 3, py + 3), outline="#ab431e", width=2)
    _label(draw, (x + 42, 659), "溝中心 / Offset (mm)", 290)
    _label(draw, (x, 710), "理論 / Lambert law", 335, color="#037c72")
    _label(draw, (x, 753), "画素 / Rendered pixels", 335, color="#ab431e")


def _figure(result, tie, photos, height, y, truth):
    canvas = Image.new("RGB", CANVAS, "#e8eff4")
    draw = ImageDraw.Draw(canvas)
    _label(draw, (46, 39), "溝を横切る光で傷の両側が見える", 1580, size=45, bold=True)
    _label(draw, (46, 104), "Light across the groove reveals both flanks", 1580, size=36, bold=True)
    _label(draw, (46, 160), "平らな試験片・丸端の V 溝 / Flat coupon with a round-ended V groove", 1580, size=26)
    starts = (46, 460, 874, 1288)
    headings = (("高さマップ", "Height map"), ("溝を横切る光", "Across the groove"),
                ("溝に沿う光", "Along the groove"), ("断面の理論値", "Predicted cross-section"))
    for start, (ja, en) in zip(starts, headings):
        draw.rounded_rectangle((start, 213, start + 386, 806), radius=18, fill="#ffffff")
        _label(draw, (start + 25, 233), ja, 335, size=29, bold=True)
        _label(draw, (start + 25, 271), en, 335)
    scores = {row["light"]: row["score"] for row in result["table"]}
    x = starts[0] + 25
    _image_panel(canvas, x, height, (-DEPTH, 0), gray=False)
    _label(draw, (x, 671), f"{-DEPTH:.3f} mm", 150)
    _label(draw, (x + 271, 671), "0 mm", 65)
    _label(draw, (x, 719), f"幅 / Width {WIDTH:.2f} mm", 335)
    _label(draw, (x, 762), f"直線長 / Length {LENGTH:.2f} mm", 335)
    for start, name in zip(starts[1:3], ("across", "along")):
        x = start + 25
        _image_panel(canvas, x, photos[name], (0, 1), gray=True)
        _label(draw, (x, 671), "0", 140)
        _label(draw, (x + 270, 671), "1 FS", 65)
        _label(draw, (x, 719), f"スコア / Score {scores[name]:.2f}", 335, size=26, bold=True)
    _label(draw, (starts[1] + 25, 762), "明暗の差 / Flank contrast", 335)
    _label(draw, (starts[2] + 25, 762), "低コントラスト / Low contrast", 335)
    _plot(draw, starts[3] + 25, y, truth, photos["across"][:, SHAPE[1] // 2])
    draw.rounded_rectangle((46, 836, 1674, 919), radius=16, fill="#193348")
    _label(draw, (70, 866), f"首位確定 / Settled     差 / Lead {result['margin']:.2f}     "
          f"推定誤差 / Est. error {result['score_error']:.2f}", 986, size=25, color="#ffffff")
    _label(draw, (1064, 866), f"同点で未確定 / Tie, unsettled     差 / Lead {tie['margin']:.2f}", 576,
          size=25, color="#ffffff")
    return np.asarray(canvas)


def main():
    parser = argparse.ArgumentParser(description="Verify and draw the lighting plan for a V groove")
    parser.add_argument("--output-dir", type=Path, default=Path("out/figures/light_plan"))
    args = parser.parse_args()
    start = perf_counter()
    result, tie, photos, height, y, truth, depth_error, flank_error = _simulate()
    caption = (f"溝を横切る光が首位。Across the groove ranks first with a lead of {result['margin']:.2f} "
               f"and an estimated score error of {result['score_error']:.2f}. "
               f"Independent flank intensity differs by at most {flank_error:.4f} of full scale.")
    os.environ[figs.ENV_DIR] = str(args.output_dir)
    picture = _figure(result, tie, photos, height, y, truth)
    path = figs.save("light_plan", picture, caption=caption)
    if path is None:
        raise RuntimeError(f"Could not save the worked example: {figs.errors()}")
    ledger = json.loads((path.parent / "figures.json").read_text(encoding="utf-8"))
    assert ledger[-1]["file"] == path.name and ledger[-1]["caption"] == caption
    print(json.dumps({"picture": str(path), "resolution": list(CANVAS), "detector": list(SHAPE),
                      "photo_subpixels": PHOTO_SAMPLES, "reference_subpixels": REFERENCE_SAMPLES,
                      "min_font_px": FONT_MIN, "depth_error_mm": depth_error, "flank_error_fs": flank_error,
                      "scores": {r["light"]: r["score"] for r in result["table"]}, "lead": result["margin"],
                      "score_error": result["score_error"], "tied_lead": tie["margin"],
                      "wall_s": perf_counter() - start}))
    print("PASS")


if __name__ == "__main__":
    main()
