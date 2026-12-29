# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""シール面の傷を測り、標本化で細い流路を見失う条件を確かめる。

Compare a sampled sealing face, the computed gap at first touch, and the exact
triangular scratch profile. Remeasure the same narrow scratch at a finer pitch.
Use --figure-dir to save the bilingual comparison and its figure manifest.
"""
from __future__ import annotations

import argparse
import math
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import examplefig as figs
import fullseye as fs


PITCH_MM = 0.01
ROWS, COLS = 12, 32
DEPTH_MM = 0.04e-3
MODULUS_MPA = 80.0
PANEL_W, PANEL_H = 536, 201


def scratch(rows, center, width):
    """解析的な三角溝の深さ [mm]。 / Depth of the analytic triangular groove in mm."""
    return DEPTH_MM * np.maximum(0, 1 - 2 * np.abs(rows - center) / width)


def trial(label, center, width, refinement):
    """実測点を模した標本と厳密解。 / Sample at the measurement pitch and check the exact gap."""
    pixel = PITCH_MM / refinement
    samples_y = (np.arange(ROWS * refinement) + 0.5) * pixel
    measured = np.broadcast_to(scratch(samples_y, center, width)[:, None],
                               (ROWS * refinement, COLS * refinement))
    result = fs.ledger.rough_contact(-measured, pixel, E1_MPa=MODULUS_MPA, nu1=0, approach_mm=0)
    assert result["converged"]
    assert result["force_N"] == 0 and result["min_gap_mm"] >= 0
    assert np.max(np.abs(result["gap_mm"] - measured)) < 1e-18
    assert scratch(center, center, width) == DEPTH_MM
    assert np.max(scratch(center + np.array([-width, width]), center, width)) == 0
    exact_y = (np.arange(PANEL_H) + 0.5) * ROWS * PITCH_MM / PANEL_H
    exact = np.broadcast_to(scratch(exact_y, center, width)[:, None], (PANEL_H, PANEL_W))
    leak = result["leak"]
    if measured.max() > 0:
        assert leak["status"] == "path found"
        # The straight groove must support two adjacent rows along its length.
        # 直線溝は全長で隣り合う二行の開口を保つ必要がある。
        throat = np.minimum(measured[1:, 0], measured[:-1, 0]).max()
        assert math.isclose(leak["throat_mm"], throat, rel_tol=1e-12)
    else:
        assert leak["status"] == "not resolved"
        assert width < leak["resolution_limit_mm"]
    return label, measured, result, exact, pixel, width


def render(cases):
    """入力、出力、連続解を固定色範囲で比較する。 / Compare input, output and truth on one scale."""
    canvas = Image.new("RGB", (1920, 1080), "#f4f5f2")
    draw = ImageDraw.Draw(canvas)
    font_path = str(figs._japanese_font_path())
    fonts = {size: ImageFont.truetype(font_path, size) for size in (24, 26, 28, 42)}
    remaining = []
    data_clearance = []

    def text(x, y, value, size, width, fill="#14232b"):
        font = fonts[size]
        box = draw.textbbox((x, y), value, font=font)
        space = min(width - (box[2] - x), canvas.height - box[3])
        assert space >= 0 and box[0] >= 0 and box[2] <= canvas.width, (value, box, space)
        remaining.append(space)
        draw.text((x, y), value, font=font, fill=fill)
        return box[3]

    def map_rgb(values):
        # Interpolate only for display. The operator sees the original data.
        # 補間は表示のみ。演算子は測定点の値を受け取る。
        data = Image.fromarray(np.asarray(values, dtype=np.float32))
        display = np.asarray(data.resize((PANEL_W, PANEL_H), Image.Resampling.BILINEAR))
        return Image.fromarray(figs._to_rgb8(display, False, vrange=(0, DEPTH_MM), cmap="cividis"))

    text(64, 27, "Scratch across a sealing face  /  シール面を横切る傷", 42, 1792)
    text(64, 89, "Gap at first touch, from inlet on the left to outlet on the right  /  初接触時のすき間、左が入口・右が出口",
         26, 1792, "#39515b")
    columns = (64, 692, 1320)
    for x, name in zip(columns, ("Measured depth / 測定した溝の深さ",
                                 "Solved gap / 計算したすき間", "Exact gap / 解析解のすき間")):
        text(x, 144, name, 28, PANEL_W)
    statuses = {"path found": "Path found / 開通", "not resolved": "Not resolved / 判定不能"}
    for i, (label, measured, result, exact, pixel, width) in enumerate(cases):
        y = 187 + i * 270
        leak = result["leak"]
        input_bottom = text(columns[0], y, f"{label}  ·  pitch / ピッチ {1000 * pixel:g} µm", 24, PANEL_W)
        metric = (f"throat / 絞り {1000 * leak['throat_mm']:g} µm" if leak["connected"]
                  else f"limit / 限界幅 {1000 * leak['resolution_limit_mm']:g} µm")
        output_bottom = text(columns[1], y, f"{statuses[leak['status']]}  ·  {metric}",
                             24, PANEL_W, "#17604e" if leak["connected"] else "#93481e")
        truth_bottom = text(columns[2], y, f"Width / 溝幅 {1000 * width:g} µm  ·  depth / 深さ {1000 * DEPTH_MM:g} µm",
                            24, PANEL_W)
        data_top = y + 33
        data_clearance.append(data_top - max(input_bottom, output_bottom, truth_bottom))
        assert data_clearance[-1] >= 0
        for x, values in zip(columns, (measured, result["gap_mm"], exact)):
            canvas.paste(map_rgb(values), (x, data_top))
        if pixel == PITCH_MM:
            for row in range(ROWS):
                tick = y + 33 + (row + 0.5) * PANEL_H / ROWS
                draw.line((columns[0] - 8, tick, columns[0] - 1, tick), fill="#39515b", width=1)

    text(64, 1010, f"Sealing land / シール面  {COLS * PITCH_MM:g} × {ROWS * PITCH_MM:g} mm",
         24, 600)
    text(692, 1010, f"Coarse width limit / 粗い測定の限界幅  {1000 * cases[1][2]['leak']['resolution_limit_mm']:g} µm",
         24, 600)
    gradient = np.linspace(0, DEPTH_MM, 224)[None, :]
    palette = figs._to_rgb8(gradient, False, vrange=(0, DEPTH_MM), cmap="cividis")
    canvas.paste(Image.fromarray(np.repeat(palette, 17, axis=0)), (1399, 1020))
    text(1360, 1010, "0", 24, 39)
    text(1635, 1010, f"{1000 * DEPTH_MM:g} µm", 24, 220)

    caption = (f"三角溝の解析解とシール面の標本。細い傷の幅 {1000 * cases[1][5]:g} µm。"
               f"Analytic triangular scratch. The {1000 * cases[1][5]:g} µm groove falls between "
               f"the {1000 * cases[1][4]:g} µm samples and is found at {1000 * cases[2][4]:g} µm pitch.")
    path = figs.save("scratch", np.asarray(canvas), caption=caption)
    assert path is not None, figs.errors()
    print(f"{path} ({canvas.width} x {canvas.height}, 24 px min type, {min(remaining)} px min text clearance, "
          f"{min(data_clearance)} px from text to data)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figure-dir", type=Path, help="Write the annotated figure and manifest here")
    args = parser.parse_args()
    if args.figure_dir is not None:
        os.environ[figs.ENV_DIR] = str(args.figure_dir)
    kernel = fs.ledger.love_kernel(ROWS, COLS, PITCH_MM, MODULUS_MPA)
    center_exact = 4 * math.asinh(1) * PITCH_MM / (math.pi * MODULUS_MPA)
    assert math.isclose(kernel[0, 0], center_exact, rel_tol=1e-14)

    wide_center, narrow_center = 6.5 * PITCH_MM, (6 + 1 / 32) * PITCH_MM
    cases = (
        trial("Wide cut / 広い傷", wide_center, 4 * PITCH_MM, 1),
        trial("Narrow cut / 細い傷", narrow_center, 0.4 * PITCH_MM, 1),
        trial("Remeasured / 再測定", narrow_center, 0.4 * PITCH_MM, 16),
    )
    assert [case[2]["leak"]["status"] for case in cases] == ["path found", "not resolved", "path found"]
    for label, depth, result, _exact, pixel, width in cases:
        leak = result["leak"]
        print(f"{label} {depth.shape} pitch={pixel:.6g} mm width={width:.6g} mm "
              f"{leak['status']} throat={leak['throat_mm']:.6g} mm "
              f"limit={leak['resolution_limit_mm']:.6g} mm g_min={result['min_gap_mm']:.6g} mm")
    if figs.enabled():
        render(cases)
    print("PASS")


if __name__ == "__main__":
    main()
