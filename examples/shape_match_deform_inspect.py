# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""曲げを戻して濃淡の差を調べる / Straighten a bent plate and inspect intensity differences.

図を保存するには ``FULLSEYE_FIGURE_DIR`` を設定する。
Set ``FULLSEYE_FIGURE_DIR`` to save the worked comparison figure.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
from scipy.ndimage import gaussian_filter

# スクリプト実行でもこのチェックアウトの実装を使う / Use this checkout when run as a script.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fullseye as fs  # noqa: E402
from shapematch import create_shape_model  # noqa: E402


TEMPLATE_SHAPE = (77, 203)
SCENE_SHAPE = (115, 237)
BENDS = (0, 3, 5)
NOISE_LEVELS = (0, 2, 6)
KINDS = ("spot", "plug", "oval", "nick")


@dataclass(frozen=True)
class Plate:
    """板の輪郭頂点、穴の行・列・半径、印の中心 / Outline vertices, bore (row, col, radius), mark center."""

    vertices: tuple
    bores: tuple
    mark: tuple

    @property
    def length(self):
        return np.ptp(np.asarray(self.vertices)[:, 1])


PLATES = (
    Plate(((-17, -79), (-24, -68), (-24, 61), (-14, 79), (14, 79), (24, 66), (24, -65), (11, -79)),
          ((-7, -59, 7), (4, -32, 6), (-3, -3, 8), (5, 29, 6), (-5, 61, 8)), (10, -55)),
    Plate(((-15, -86), (-22, -75), (-22, 73), (-16, 86), (12, 86), (24, 74), (24, -77), (9, -86)),
          ((7, -66, 8), (-5, -36, 6), (2, 0, 9), (-6, 35, 7), (5, 68, 7)), (-11, -62)),
    Plate(((-14, -91), (-25, -82), (-25, 71), (-17, 91), (17, 91), (25, 68), (25, -76), (13, -91)),
          ((-7, -67, 9), (6, -41, 6), (-2, -8, 8), (7, 29, 7), (-5, 65, 9)), (11, -67)),
)


def render(plate, shape=TEMPLATE_SHAPE, *, bend_pct=0, angle=0, offset=(0, 0), noise=0,
           blur=0.75, gain=1, bias=0, seed=0, kind="good", size=0):
    """寸法と解析的な放物線曲げから面積標本を作る / Area-sample dimensioned geometry under an analytic bow."""
    rows, cols = np.ogrid[:shape[0], :shape[1]]
    center = np.asarray(shape) // 2 + offset
    rows, cols = rows - center[0], cols - center[1]
    sine, cosine = np.sin(np.deg2rad(angle)), np.cos(np.deg2rad(angle))
    length = plate.length
    bend = length * bend_pct / 100
    plate_level, background = 0.82, 0.14
    image = np.zeros(shape)
    vertices = np.asarray(plate.vertices)
    edges = tuple(zip(vertices, np.roll(vertices, -1, axis=0)))
    sub = (np.arange(4) + 0.5) / 4 - 0.5
    for dr in sub:
        for dc in sub:
            row, col = rows + dr, cols + dc
            x = cosine * col - sine * row
            y = cosine * row + sine * col - bend * (1 - (x / (length / 2))**2)
            inside = np.ones(shape, dtype=bool)
            for (y0, x0), (y1, x1) in edges:
                inside &= (x1 - x0) * (y - y0) >= (y1 - y0) * (x - x0)
            if kind == "nick":
                # 上縁の幅 10 px の半楕円切り欠き / A 10 px wide semi-elliptic nick on the top edge.
                depth = size * np.sqrt(np.maximum(1 - ((x - 48) / 5)**2, 0))
                inside &= y >= vertices[:, 0].min() + depth
            intensity = np.where(inside, plate_level, background)
            # 罫線の寸法は中心から ±18 px、幅 3 px、端から 14 px の位置まで。
            # The reference stripes run at ±18 px, are 3 px wide and stop 14 px short of the ends.
            stripes = inside & (np.abs(np.abs(y) - 18) <= 1.5) & (np.abs(x) < length / 2 - 14)
            intensity[stripes] = 0.52
            for idx, (hy, hx, radius) in enumerate(plate.bores):
                wide = radius + size if kind == "oval" and idx == 2 else radius
                hole = ((y - hy) / radius)**2 + ((x - hx) / wide)**2 <= 1
                intensity[hole] = background
                if kind == "plug" and idx == 1:
                    intensity[hole & (x - hx <= size - radius)] = 0.59
            if kind == "spot":
                hy, hx = plate.mark
                intensity[(y - hy)**2 + (x - hx)**2 <= (size / 2)**2] = 0.31
            image += intensity
    image = gain * gaussian_filter(image / sub.size**2, blur) + bias
    return np.clip(image + np.random.default_rng(seed).normal(0, noise / 255, shape), 0, 1)


def conditions(plate_index, bend, index, *, training=False):
    """別の乱数系列で学習と検証を分離する / Use independent random streams for training and validation."""
    seed = (48167 if training else 92783) + plate_index * 10000 + bend * 400 + index
    rng = np.random.default_rng(seed)
    return dict(bend_pct=bend * rng.choice([-1, 1]), angle=int(rng.choice([-5, 0, 5])),
                offset=tuple(rng.uniform(-1.5, 1.5, 2)), noise=NOISE_LEVELS[(index + plate_index) % 3],
                blur=rng.uniform(0.66, 0.86), gain=rng.uniform(0.96, 1.04), bias=rng.uniform(-0.008, 0.008), seed=seed)


def locate(model, scene, angle):
    """撮像角の事前値を使い、一候補を教示座標に戻す / Use the known fixture angle and rectify the pose candidate."""
    match = fs.ledger.find_deformable_shape_model(model, scene, angles=(angle,))
    return match, fs.ledger.rectify_deformable_shape_match(model, scene, match)


def teach(plate_index):
    """比較用の許容帯は独立した良品像から学習する / Learn the comparison band on separate reference scenes."""
    plate = PLATES[plate_index]
    template = render(plate)
    model = create_shape_model(template)
    samples = []
    observed = []
    for bend in BENDS:
        for index in range(12):
            settings = conditions(plate_index, bend, index, training=True)
            scene = render(plate, SCENE_SHAPE, **settings)
            match, straight = locate(model, scene, settings["angle"])
            assert match["found"] and straight["valid"].any(), (plate_index, bend, index)
            samples.append(np.where(straight["valid"], straight["image"], template))
            observed.append(straight["valid"])
    mask = np.mean(observed, axis=0) >= 0.5
    variation = fs.ledger.varmodel_fit(np.stack(samples), spread="std", far=1e-5, spread_floor=0.025,
                                      max_misalign_px=1.5, mask=mask)
    return model, variation


def inspect(model, variation, scene, angle):
    """既存の画素許容帯で比較する / Compare with the existing per-pixel variation band."""
    match, straight = locate(model, scene, angle)
    valid = straight["valid"] & variation["valid"]
    if not valid.any():
        return match, straight, None
    pixels = np.where(valid, straight["image"], variation["center"])
    return match, straight, fs.ledger.varmodel_score(pixels, variation, mask=valid)


def truth_map(plate, kind, size):
    """画像比較と独立に加工差の位置と符号を与える / Give the signed change in the known flat geometry."""
    return render(plate, kind=kind, size=size, blur=0) - render(plate, blur=0)


def gate(plate_index, bend):
    """一つの板・曲げのホールドアウトを流す / Run one held-out plate and bend shard as JSON lines."""
    import json

    plate = PLATES[plate_index]
    model, variation = teach(plate_index)
    cases = [("good", 0, index) for index in range(12)]
    cases += [(kind, size, 12 + (kind_idx * 12 + size - 1) * 2 + rep)
              for kind_idx, kind in enumerate(KINDS) for size in range(1, 13) for rep in range(2)]
    nominal = render(plate, blur=0)
    changed_by_case = {(kind, size): np.abs(render(plate, kind=kind, size=size, blur=0) - nominal) > 0.05
                       for kind, size in dict.fromkeys((kind, size) for kind, size, _ in cases)}
    for kind, size, index in cases:
        settings = conditions(plate_index, bend, index + 1000)
        scene = render(plate, SCENE_SHAPE, kind=kind, size=size, **settings)
        start = perf_counter()
        match, straight, scored = inspect(model, variation, scene, settings["angle"])
        elapsed = perf_counter() - start
        changed = changed_by_case[kind, size]
        exceed = np.zeros(TEMPLATE_SHAPE, bool) if scored is None else scored["exceed"]
        row = dict(plate=plate_index, bend=bend, noise=settings["noise"], kind=kind, size=size, index=index,
                   found=match["found"], trained=match["trained_edges_confirmed"], field=match["field_confirmed"],
                   weak=any(part.get("reason") == "low_contrast" for part in match["unconfirmed_parts"]),
                   shape=match["shape_departures"], detected=bool(np.any(exceed & changed)),
                   peak_change=int(np.count_nonzero(exceed & changed)), alarm=bool(exceed.any()),
                   pixels=int(exceed.sum()), visible=int(np.count_nonzero(straight["valid"] & changed)),
                   changed=int(changed.sum()), scored=scored is not None, ms=1000 * elapsed)
        print(json.dumps(row), flush=True)


def figure(variation, cases):
    """入力、補正、比較、真値を同じ紙面に描く / Compose the input, rectification, comparison and truth on one sheet."""
    import examplefig
    from PIL import Image, ImageDraw, ImageFont

    width, height = 1664, 1090
    page = Image.new("RGB", (width, height), "#f1f4f6")
    draw = ImageDraw.Draw(page)
    font_path = examplefig._japanese_font_path()
    bold_path = examplefig._japanese_font_path(bold=True, fail_closed=False) or font_path
    fonts = {size: ImageFont.truetype(str(bold_path if size >= 30 else font_path), size)
             for size in (23, 25, 31, 43)}
    ink, quiet = "#15273b", "#3d5267"
    dark, bright = (25, 185, 167), (239, 158, 57)
    unseen, unsupported = (85, 110, 142), (139, 115, 161)

    def line(x, y, label, size, limit, color=ink):
        bounds = draw.textbbox((x, y), label, font=fonts[size], anchor="lt")
        assert bounds[2] <= limit and bounds[3] <= height, (label, bounds)
        draw.text((x, y), label, font=fonts[size], fill=color, anchor="lt")

    def rgb(gray):
        return np.repeat(np.rint(255 * np.clip(gray, 0, 1)).astype(np.uint8)[..., None], 3, axis=-1)

    columns = (44, 442, 840, 1238)
    panel_width, panel_height = 382, 174
    line(44, 34, "曲げを戻し、濃淡の差を調べる", 43, width - 44)
    line(46, 91, "Straighten the plate, then compare the pixels", 31, width - 44)
    for x, (ja, en) in zip(columns, (("撮像", "Scene input"), ("教示座標に補正", "Rectified scene"),
                                     ("濃淡の許容帯の外", "Variation-model output"), ("加工差の真値", "Ground truth"))):
        line(x + 10, 155, ja, 25, x + panel_width)
        line(x + 10, 187, en, 23, x + panel_width, quiet)

    def paste(raster, x, y, truth_center=None):
        tile = Image.fromarray(raster)
        factor = min(panel_width / tile.width, panel_height / tile.height)
        tile = tile.resize((round(tile.width * factor), round(tile.height * factor)), Image.Resampling.BILINEAR)
        box = (x + (panel_width - tile.width) // 2, y + (panel_height - tile.height) // 2)
        if truth_center is not None:
            qr, qc = (np.asarray(truth_center) + 0.5) * factor
            marked = fs.ledger.ellipse(np.asarray(tile) / 255, (qc, qr), (15, 15), color=(0.95, 0.98, 1.0))
            tile = Image.fromarray(np.rint(255 * marked).astype(np.uint8))
        draw.rectangle((x, y, x + panel_width - 1, y + panel_height - 1), fill="#d9e0e7")
        page.paste(tile, box)

    for row, (ja, en, scene, match, straight, score, truth) in enumerate(cases):
        y = 226 + 251 * row
        output = rgb(variation["center"] * 0.63 + 0.11)
        known = rgb(variation["center"] * 0.63 + 0.11)
        rectified = rgb(straight["image"])
        rectified[straight["unsupported"]] = unsupported
        rectified[straight["unseen"]] = unseen
        output[~score["valid"]] = unsupported
        output[straight["unseen"]] = unseen
        output[score["exceed"] & (score["z"] < 0)] = dark
        output[score["exceed"] & (score["z"] > 0)] = bright
        known[truth < -0.05] = dark
        known[truth > 0.05] = bright
        center = np.argwhere(np.abs(truth) > 0.05)
        spot = center.mean(axis=0) if len(center) else None
        for x, raster in zip(columns, (rgb(scene), rectified, output, known)):
            paste(raster, x, y, spot if x == columns[-1] else None)
        line(columns[0], y + 184, ja, 25, columns[1] - 8)
        line(columns[0], y + 216, en, 23, columns[1] - 8, quiet)
        checked = "教示縁を確認 / Edges seen" if match["trained_edges_confirmed"] else "教示縁の支持不足 / Weak support"
        line(columns[1], y + 184, checked, 23, columns[2] - 8)
        line(columns[1], y + 216, f'{score["n_valid"]:,} px を比較 / compared', 23, columns[2] - 8, quiet)
        line(columns[2], y + 184, f'{score["n_exceed"]} px が帯外 / out of band', 23, columns[3] - 8)
        overlap = np.count_nonzero(score["exceed"] & (np.abs(truth) > 0.05))
        line(columns[2], y + 216, f'{overlap} px が真値と重複 / overlap', 23, columns[3] - 8, quiet)
        line(columns[3], y + 184, f'{len(center)} px が変化 / changed', 23, width - 39)

    for x, color, label in ((44, dark, "暗化 / Darker"), (295, bright, "明化 / Brighter"),
                            (576, unseen, "画面外 / Unseen"), (899, unsupported, "支持なし / Unsupported")):
        draw.rounded_rectangle((x, 1007, x + 22, 1029), radius=3, fill=color)
        line(x + 31, 1005, label, 23, x + 370)
    line(44, 1045, f'画素許容帯 / Pixel tolerance band   |z| > {variation["k"]:.2f} σ', 23, width - 44, quiet)
    path = examplefig.save("straightened_plate", np.asarray(page),
                           "穴あき板の補正と加工差。 / Rectification and comparison against machined-change ground truth.")
    assert path is not None, examplefig.errors()
    print(f"Figure: {path} ({width} x {height} px)")


def main():
    """照合で教示した縁を確認し、濃淡演算で暗い印を局在させる / Confirm edges and locate a dark spot photometrically."""
    import examplefig

    plate = PLATES[0]
    model, variation = teach(0)
    cases = []
    options = (("比較用の板", "Reference plate", "good", 0, 5),
               ("印を検出", "Mark found", "spot", 6, 3),
               ("印を見失う", "Mark missed", "spot", 1, 5))
    for ja, en, kind, size, bend in options:
        scene = render(plate, SCENE_SHAPE, bend_pct=bend, angle=-5, noise=2, kind=kind, size=size)
        match, straight, scored = inspect(model, variation, scene, -5)
        truth = truth_map(plate, kind, size)
        assert match["trained_edges_confirmed"] and scored is not None
        cases.append((f"{ja}  •  曲げ {bend}%", f"{en}  ·  {size} px  ·  {bend}% bow",
                      scene, match, straight, scored, truth))
        detected = scored["exceed"] & (truth < -0.1)
        if size == 6:
            assert np.count_nonzero(detected) >= 10
            assert np.all(scored["z"][detected] < 0) and np.all(straight["valid"][detected])
        else:
            assert not scored["exceed"].any()
        print(f"{en}: {detected.sum()} dark pixels at the mark, {scored['n_exceed']} out of band, "
              f"{scored['n_valid']} compared, {np.count_nonzero(np.abs(truth) > 0.05)} changed")
    if examplefig.enabled():
        figure(variation, cases)
    print("PASS: located the larger mark and measured the small-mark miss")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gate", type=int, nargs=2, metavar=("PLATE", "BEND"))
    args = parser.parse_args()
    if args.gate is None:
        main()
    else:
        plate_index, bend = args.gate
        if plate_index not in range(len(PLATES)) or bend not in BENDS:
            parser.error(f"select a plate index in [0, {len(PLATES) - 1}] and a bend from {BENDS}")
        gate(plate_index, bend)
