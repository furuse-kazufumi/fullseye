# -*- coding: utf-8 -*-
"""objitems — the dictionary of the features of a region: one name, one definition.

Every table of regions takes its items from here (:func:`objtable.object_items` shows them). An item is one line of ``_SPEC``; its
definition stands in ``_EN`` and, for the other languages, in ``_TEXT``. Contours, point clouds or splats get their items by further lines
with a group of their own. A quantity with another definition gets another name: ``circularity`` is ``4 pi A / P^2`` as in
``blob_features``, HALCON's quantity of that name is ``circularity_farthest``.
"""
from __future__ import annotations

import math
from typing import NamedTuple, Optional

__all__ = ["Item", "ITEMS", "GROUPS", "LANGUAGES", "WOBBLE", "WOBBLE_SIZES", "item_text"]

LANGUAGES: tuple = ("en", "ja", "zh", "tw", "ko", "de", "hi")
GROUPS: tuple = ("basic", "shape", "moments", "gray", "color", "texture", "pattern")


class Item(NamedTuple):
    """One feature: ``{L}`` in *unit* is the unit of length, *power* the power of the length in it."""

    group: str
    unit: str
    range: str
    least: int                    #: smaller regions have no value
    halcon: str                   #: the name there, when the definition is the same
    power: int
    period: Optional[float]       #: of an angle
    needs: str                    #: "", "image", "color" or "pattern"
    place: bool                   #: says where or how turned, not what kind
    default: bool                 #: part of its group; the others must be named
    why: str                      #: why a value can be missing in a region that is large enough
    turning: str = "same"         #: when the part lies in another direction: "same", "turns" (another value) or "follows" (a place or an angle)
    scaling: float = 0.0          #: a copy s times as large has s ** scaling times the value; nan = no such rule
    mirrored: str = "same"        #: in a mirrored copy: "same", "sign", "turns" or "follows"
    instead: str = ""             #: for an item that turns: what to take when the parts lie in any direction


_LINE = "all pixels lie on one line"
_EVEN = "the region is as wide in every direction: it has no axis"
_SQUARE = "the smallest rectangle is a square: it has no long side"
_FLAT = "the grey values are all equal"

# name | group | unit | range | least | halcon | flags (p place, n only by name) | why
_SPEC = """
area|basic|{L}^2|> 0|1|area||
row|basic|px|>= 0|1|row|p|
col|basic|px|>= 0|1|column|p|
row_min|basic|px|>= 0|1|row1|p|
col_min|basic|px|>= 0|1|column1|p|
row_max|basic|px|>= 0|1|row2|p|
col_max|basic|px|>= 0|1|column2|p|
width|basic|{L}|> 0|1|width||
height|basic|{L}|> 0|1|height||
touches_border|basic|yes/no||1||p|
voxel_count|basic|count|> 0|1|||
volume|basic|{L}^3|> 0|1|||
z|basic|voxel|>= 0|1||p|
y|basic|voxel|>= 0|1||p|
x|basic|voxel|>= 0|1||p|
z_min|basic|voxel|>= 0|1||p|
z_max|basic|voxel|>= 0|1||p|
y_min|basic|voxel|>= 0|1||p|
y_max|basic|voxel|>= 0|1||p|
x_min|basic|voxel|>= 0|1||p|
x_max|basic|voxel|>= 0|1||p|
size_z|basic|{L}|> 0|1|||
size_y|basic|{L}|> 0|1|||
size_x|basic|{L}|> 0|1|||
perimeter|shape|{L}|> 0|3|||
circularity|shape|-|0 .. 1|9|||
circularity_farthest|shape|-|0 .. 1|9|circularity||
contlength|shape|{L}|>= 0|3|contlength||
compactness|shape|-|>= 1|9|compactness||
solidity|shape|-|0 .. 1|3|convexity||
convexity|shape|-|0 .. 1|3|||
extent|shape|-|0 .. 1|3|||
ratio|shape|-|> 0|3|ratio||
rectangularity|shape|-|0 .. 1|9|||
roundness|shape|-|<= 1|9|roundness||
dist_mean|shape|{L}|>= 0|3|dist_mean||
dist_deviation|shape|{L}|>= 0|3|dist_deviation||
num_sides|shape|-|> 0|9|num_sides||all border pixels are equally far from the centre
equiv_diameter|shape|{L}|> 0|1|||
major|shape|{L}|> 0|3|||
minor|shape|{L}|> 0|3|||
elongation|shape|-|>= 1|3||| LINE
eccentricity|shape|-|0 .. 1|3|||
orientation_deg|shape|deg|-90 .. 90|3||p180| EVEN
direction_deg|shape|deg|-180 .. 180|3||p3|both ends are equally far from the centre, or the region has no axis
ra|shape|{L}|>= 0|3|ra|n|
rb|shape|{L}|>= 0|3|rb|n|
phi|shape|rad|-pi/2 .. pi/2|3|phi|pnP| EVEN
orientation|shape|rad|-pi .. pi|3|orientation|pn2|both ends are equally far from the centre, or the region has no axis
anisometry|shape|-|>= 1|3|anisometry|n| LINE
bulkiness|shape|-|> 0|3|bulkiness|n| LINE
struct_factor|shape|-|>= 0|3|struct_factor|n| LINE
feret_max|shape|{L}|> 0|3|||
feret_min|shape|{L}|> 0|3|||
max_diameter|shape|{L}|>= 0|1|max_diameter|n|
rect_length|shape|{L}|> 0|3|||
rect_width|shape|{L}|> 0|3|||
rect_angle_deg|shape|deg|-90 .. 90|3||p180| SQUARE
rect_row|shape|px||1||p|
rect_col|shape|px||1||p|
rect_fill|shape|-|0 .. 1|3|||
rect2_len1|shape|{L}|>= 0|1|rect2_len1|n|
rect2_len2|shape|{L}|>= 0|1|rect2_len2|n|
rect2_phi|shape|rad|-pi/2 .. pi/2|3|rect2_phi|pnP| SQUARE
outer_radius|shape|{L}|> 0|1|outer_radius||
outer_row|shape|px||1||p|
outer_col|shape|px||1||p|
inner_radius|shape|{L}|> 0|1|||
inner_row|shape|px||1||p|
inner_col|shape|px||1||p|
inner_width|shape|{L}|> 0|1|inner_width|n|
inner_height|shape|{L}|> 0|1|inner_height|n|
thickness_mean|shape|{L}|> 0|3||n|
thickness_max|shape|{L}|> 0|3||n|
holes|shape|count|>= 0|1|holes_num||
area_holes|shape|{L}^2|>= 0|1|area_holes||
connect_num|shape|count|>= 1|1|connect_num||
euler_number|shape|count||1|euler_number||
box_fill|shape|-|0 .. 1|8|||
equivalent_diameter|shape|{L}|> 0|1|||
surface_area_crofton|shape|{L}^2|> 0|8|||
sphericity_crofton|shape|-|> 0|27|||
axis1|shape|{L}|> 0|4|||
axis2|shape|{L}|> 0|4|||
axis3|shape|{L}|> 0|4|||
axis1_z|shape|-|-1 .. 1|4||p|the two longest axes are equal: no direction
axis1_y|shape|-|-1 .. 1|4||p|the two longest axes are equal: no direction
axis1_x|shape|-|-1 .. 1|4||p|the two longest axes are equal: no direction
axis3_z|shape|-|-1 .. 1|4||pn|the two shortest axes are equal: no direction
axis3_y|shape|-|-1 .. 1|4||pn|the two shortest axes are equal: no direction
axis3_x|shape|-|-1 .. 1|4||pn|the two shortest axes are equal: no direction
linearity|shape|-|0 .. 1|4|||
planarity|shape|-|0 .. 1|4|||
isotropy|shape|-|0 .. 1|4|||
form|shape|text|round long flat blade|8|||
cavities|shape|count|>= 0|1|||
tunnels|shape|count|>= 0|1|||
moments_m11|moments|px^2||3|moments_m11||
moments_m20|moments|px^2|>= 0|3|moments_m20||
moments_m02|moments|px^2|>= 0|3|moments_m02||
moments_ia|moments|px^2|>= 0|3|moments_ia||
moments_ib|moments|px^2|>= 0|3|moments_ib||
moments_m21|moments|px^3||3|moments_m21||
moments_m12|moments|px^3||3|moments_m12||
moments_m03|moments|px^3||3|moments_m03||
moments_m30|moments|px^3||3|moments_m30||
moments_m11_invar|moments|-||3|moments_m11_invar||
moments_m20_invar|moments|-|>= 0|3|moments_m20_invar||
moments_m02_invar|moments|-|>= 0|3|moments_m02_invar||
moments_m21_invar|moments|-||3|moments_m21_invar||
moments_m12_invar|moments|-||3|moments_m12_invar||
moments_m03_invar|moments|-||3|moments_m03_invar||
moments_m30_invar|moments|-||3|moments_m30_invar||
moments_phi1|moments|-|>= 0|3|moments_phi1||
moments_phi2|moments|-|>= 0|3|moments_phi2||
moments_i1|moments|px^4|>= 0|3|moments_i1||
moments_i2|moments|px^12||3|moments_i2||
moments_i3|moments|px^8||3|moments_i3||
moments_i4|moments|px^12||3|moments_i4||
moments_psi1|moments|-|>= 0|3|moments_psi1||
moments_psi2|moments|-||3|moments_psi2||
moments_psi3|moments|-||3|moments_psi3||
moments_psi4|moments|-||3|moments_psi4||
hu1|moments|-|> 0|3|||
hu2|moments|-|>= 0|3|||
hu3|moments|-|>= 0|3|||
hu4|moments|-|>= 0|3|||
hu5|moments|-||3|||
hu6|moments|-||3|||
hu7|moments|-||3|||
mean_gray|gray|grey value||1|mean||the picture has no number there
deviation_gray|gray|grey value|>= 0|2|deviation||the picture has no number there
min_gray|gray|grey value||1|min||the picture has no number there
max_gray|gray|grey value||1|max||the picture has no number there
sum_gray|gray|grey value||1|area||the picture has no number there
contrast_gray|gray|grey value||1|||no free pixel around it, or the picture has no number there
p05_gray|gray|grey value||20|||the picture has no number there
p25_gray|gray|grey value||4|||the picture has no number there
median_gray|gray|grey value||1|median||the picture has no number there
p75_gray|gray|grey value||4|||the picture has no number there
p95_gray|gray|grey value||20|||the picture has no number there
entropy_gray|gray|bit|0 .. 8|2|entropy||
anisotropy_gray|gray|-|0 .. 1|2||| FLAT
fuzzy_entropy|gray|-|0 .. 1|1|fuzzy_entropy||
fuzzy_perimeter|gray|-|>= 0|2|fuzzy_perimeter||
row_gray|gray|px||1|row|p|the grey values are negative or all 0
col_gray|gray|px||1|column|p|the grey values are negative or all 0
ra_gray|gray|{L}|>= 0|3|ra|n|the grey values are negative or all 0
rb_gray|gray|{L}|>= 0|3|rb|n|the grey values are negative or all 0
phi_gray|gray|rad|-pi/2 .. pi/2|3|phi|pnP|no axis, or the grey values are negative or all 0
alpha_gray|gray|grey value/px||4|alpha|| LINE
beta_gray|gray|grey value/px||4|beta|| LINE
plane_deviation|gray|grey value|>= 0|4|plane_deviation|| LINE
moments_row_gray|gray|grey value/px||3|moments_row||
moments_col_gray|gray|grey value/px||3|moments_column||
mean_r|color|colour value||1|||
mean_g|color|colour value||1|||
mean_b|color|colour value||1|||
deviation_r|color|colour value|>= 0|2|||
deviation_g|color|colour value|>= 0|2|||
deviation_b|color|colour value|>= 0|2|||
hue|color|deg|0 .. 360|1||3|the region is grey: no hue
hue_spread|color|-|0 .. 1|2|||the region is grey: no hue
saturation|color|-|0 .. 1|1|||
texture_energy|texture|-|0 .. 1|9|||
texture_contrast|texture|-|0 .. 49|9|||
texture_correlation|texture|-|-1 .. 1|9||| FLAT
texture_homogeneity|texture|-|0 .. 1|9|||
pattern_distance_center|pattern|{L}|>= 0|1|distance_center||
pattern_distance|pattern|{L}|>= 0|1|distance_contour||
pattern_distance_max|pattern|{L}|>= 0|1|distance_dilate||
pattern_overlap|pattern|{L}^2|>= 0|1|overlaps_abs||
pattern_overlap_share|pattern|-|0 .. 1|1|||
pattern_fits|pattern|yes/no||1|fits|n|
pattern_covers|pattern|-|0 .. 1|1||n|
"""

# What turning does follows from the formulas: these are taken along the rows and columns of the picture. ``tools/object_item_turning.py``
# measures it, and the tests compare. The names after the colon do not turn and say nearly the same.
_TURNS = """
width: rect_length rect_width
height: rect_length rect_width
extent: rect_fill rectangularity
ratio: elongation
size_z size_y size_x: axis1 axis2 axis3
box_fill: planarity linearity
inner_width inner_height: inner_radius thickness_max
moments_m11 moments_m20 moments_m02: moments_ia moments_ib
moments_m11_invar moments_m20_invar moments_m02_invar: moments_phi1 moments_phi2
moments_m21 moments_m12 moments_m03 moments_m30: hu3 hu4
moments_m21_invar moments_m12_invar moments_m03_invar moments_m30_invar: hu3 hu4
fuzzy_perimeter: deviation_gray
alpha_gray beta_gray moments_row_gray moments_col_gray: plane_deviation deviation_gray
texture_energy texture_contrast texture_correlation texture_homogeneity: entropy_gray deviation_gray
pattern_fits pattern_covers: rect_length rect_width
"""
_INSTEAD = {n: line.partition(":")[2].strip() for line in _TURNS.strip().splitlines() for n in line.partition(":")[0].split()}
_NO_SCALE = set("texture_energy texture_contrast texture_correlation texture_homogeneity pattern_fits pattern_covers".split())
_WHY = {"LINE": _LINE, "EVEN": _EVEN, "SQUARE": _SQUARE, "FLAT": _FLAT}
_PERIODS = {"180": 180.0, "P": 3.141592653589793, "2": 6.283185307179586, "3": 360.0}


def _scaling(name: str, unit: str, turning: str) -> float:
    """Power of the length in the value. The third moments are divided by area^3, not area^2.5, so that one power stays."""
    if name in _NO_SCALE or turning == "follows":
        return math.nan
    if name.startswith("moments_m") and name.endswith("_invar"):
        return 0.0 if name[9:11] in ("11", "20", "02") else -1.0
    if name in ("moments_ia", "moments_ib", "moments_m11", "moments_m20", "moments_m02"):
        return 4.0
    fixed = {"moments_m21": 5.0, "moments_m12": 5.0, "moments_m03": 5.0, "moments_m30": 5.0, "moments_i1": 8.0, "moments_i2": 20.0,
             "moments_i3": 14.0, "moments_i4": 22.0, "voxel_count": 3.0, "sum_gray": 2.0, "fuzzy_perimeter": 1.0, "alpha_gray": -1.0,
             "beta_gray": -1.0, "moments_row_gray": -1.0, "moments_col_gray": -1.0}
    return fixed.get(name, float(unit.partition("^")[2] or 1) if "{L}" in unit else 0.0)


def _read(line: str) -> tuple:
    name, group, unit, span, least, halcon, flags, why = line.split("|")
    period = next((v for k, v in _PERIODS.items() if flags.lstrip("pn") == k), None)
    power = 0 if "{L}" not in unit else int(unit.partition("^")[2] or 1)
    place = ("p" in flags or period is not None) and name != "hue" or name.startswith("pattern_") and name not in _INSTEAD
    turning = "follows" if place else "turns" if name in _INSTEAD else "same"
    needs = {"gray": "image", "texture": "image", "color": "color", "pattern": "pattern"}.get(group, "")
    return name, Item(group, unit, span, int(least), halcon, power, period, needs, "p" in flags or period is not None, "n" not in flags,
                      _WHY.get(why.strip(), why), turning, _scaling(name, unit, turning), "sign" if name == "hu7" else turning, _INSTEAD.get(name, ""))


# How much an item that does not turn still moves when the same part lies in another direction and on another place between the pixels, in
# percent of its value, for parts 10, 30, 100 and 300 pixels long (volumes: 10, 30, 100). Largest of seven parts; written by
# tools/object_item_turning.py.
_WOBBLE = """
area 34 13 3.5 1.3
perimeter 21 9.2 8.1 7.9
circularity 45 22 17 17
circularity_farthest 68 18 6.2 1.8
contlength 23 9.5 8.2 8
compactness 53 21 18 16
solidity 27 6.2 2.4 0.6
convexity 32 12 5 1.5
rectangularity 57 14 4.8 1.5
roundness 19 4.4 2.4 2.1
dist_mean 17 4.5 3.5 3.3
dist_deviation 60 18 6.7 5.1
num_sides 29 8.8 3.3 2.6
equiv_diameter 17 6.4 1.8 0.63
major 19 4.6 1.4 0.45
minor 23 7.4 2.2 0.98
elongation 31 11 2.7 0.91
eccentricity 43 7.2 1.2 0.29
ra 19 4.6 1.4 0.45
rb 24 7.4 2.2 0.98
anisometry 32 11 2.7 0.91
bulkiness 24 6.8 2 0.82
struct_factor 87 22 4.7 2
feret_max 24 7.9 2 0.75
feret_min 33 13 3.7 1.2
max_diameter 28 7.7 1.6 0.62
rect_length 28 10 10 3.7
rect_width 52 14 10 3.9
rect_fill 46 17 5.4 1.9
rect2_len1 29 9.6 6.7 3.2
rect2_len2 45 12 7.3 3.4
outer_radius 24 6.9 1.6 0.6
inner_radius 49 23 5.8 2
thickness_mean 44 13 10 1.6
thickness_max 43 24 20 13
holes 150 0 0 0
area_holes 270 31 6.6 1.4
connect_num 95 0 0 0
euler_number 0 0 0 0
moments_ia 51 18 5.7 1.8
moments_ib 72 27 7.3 3.2
moments_phi1 30 8.8 2.6 1.1
moments_phi2 140 40 8.7 3.4
moments_i1 120 44 11 4.6
moments_i2 420 99 28 9.1
moments_i3 230 71 19 6.9
moments_i4 360 120 30 12
moments_psi1 47 14 4 1.6
moments_psi2 310 70 15 7.4
moments_psi3 150 41 10 4.7
moments_psi4 200 50 14 6
hu1 30 8.8 2.6 1.1
hu2 140 40 8.7 3.4
hu3 170 38 12 5.8
hu4 300 71 22 8
hu5 720 210 97 41
hu6 580 190 110 46
hu7 480 81 29 13
mean_gray 5.9 2 0.62 0.14
deviation_gray 26 6 1.7 0.6
min_gray 14 4.1 1.4 0.48
max_gray 4.4 0.93 0.69 0.09
sum_gray 32 12 3.6 1.3
contrast_gray 8.5 2.8 0.89 0.2
p05_gray 12 3.6 1 0.42
p25_gray 16 3.2 0.98 0.33
median_gray 7.3 1.9 0.9 0.14
p75_gray 4.8 1.9 0.34 0.089
p95_gray 4.6 1.2 0.48 0.35
entropy_gray 22 5.9 0.58 0.25
anisotropy_gray 21 7.8 3.1 0.57
fuzzy_entropy 5.2 1.7 0.54 0.12
ra_gray 20 4.2 1.4 0.44
rb_gray 24 7.4 2.1 0.96
plane_deviation 36 11 2.2 0.61
mean_r 7.4 2.1 0.65 0.14
mean_g 5.4 2 0.65 0.16
mean_b 2.4 0.92 0.24 0.065
deviation_r 27 5.8 1.7 0.58
deviation_g 26 6 1.5 0.6
deviation_b 21 7.6 1.7 0.58
hue 7.7 2.3 0.99 0.24
hue_spread 60 23 4.2 2.1
saturation 8.4 2.2 0.68 0.16
voxel_count 33 13 5.7
volume 33 13 5.7
equivalent_diameter 10 4.2 1.9
surface_area_crofton 19 5.6 7.2
sphericity_crofton 9.7 10 10
axis1 9.2 3.1 1.1
axis2 16 3.8 0.87
axis3 27 9.2 3.4
linearity 35 6.6 2
planarity 68 22 6.8
isotropy 78 15 6.6
cavities nan nan nan
tunnels 0 0 0
"""
WOBBLE_SIZES: tuple = (10, 30, 100, 300)
WOBBLE: dict = {f[0]: tuple([float(x) / 100 for x in f[1:]] + [math.nan] * (5 - len(f))) for f in map(str.split, _WOBBLE.strip().splitlines())}


def _wobble(name: str, size: float) -> float:
    """Expected swing of an item, as a share of its value, for a part *size* pixels long; ``nan`` when there is no guide."""
    known = [(d, w) for d, w in zip(WOBBLE_SIZES, WOBBLE.get(name, ())) if w == w]
    if not known or not size > 0:
        return math.nan
    size = min(max(float(size), known[0][0]), known[-1][0])
    for (d0, w0), (d1, w1) in zip(known, known[1:]):
        if size <= d1:
            return w0 + (w1 - w0) * math.log(size / d0) / math.log(d1 / d0)
    return known[-1][1]


ITEMS: dict = dict(_read(line) for line in _SPEC.strip().splitlines())

# One definition per line: name | en | ja | zh | tw | ko | de | hi
_TEXT = """
area|number of pixels times the area of one|画素の数 × 画素 1 個の面積|像素数乘以单个像素的面积|像素數乘以單一像素的面積|화소 수에 화소 하나의 넓이를 곱한 값|Zahl der Pixel mal Fläche eines Pixels|पिक्सेल की संख्या गुणा एक पिक्सेल का क्षेत्रफल
row|mean row of the pixels|画素の行の平均(重心)|像素行坐标的平均值(重心)|像素列座標的平均值(重心)|화소 행 좌표의 평균(무게중심)|mittlere Zeile der Pixel (Schwerpunkt)|पिक्सेल की पंक्तियों का औसत (केंद्रक)
col|mean column of the pixels|画素の列の平均(重心)|像素列坐标的平均值(重心)|像素行座標的平均值(重心)|화소 열 좌표의 평균(무게중심)|mittlere Spalte der Pixel (Schwerpunkt)|पिक्सेल के स्तंभों का औसत (केंद्रक)
row_min|first row|最初の行|第一行|第一列|첫 행|erste Zeile|पहली पंक्ति
col_min|first column|最初の列|第一列|第一行|첫 열|erste Spalte|पहला स्तंभ
row_max|last row|最後の行|最后一行|最後一列|마지막 행|letzte Zeile|अंतिम पंक्ति
col_max|last column|最後の列|最后一列|最後一行|마지막 열|letzte Spalte|अंतिम स्तंभ
width|columns from the first to the last|最初の列から最後の列までの幅|从第一列到最后一列的宽度|從第一行到最後一行的寬度|첫 열에서 마지막 열까지의 너비|Breite von der ersten bis zur letzten Spalte|पहले से अंतिम स्तंभ तक की चौड़ाई
height|rows from the first to the last|最初の行から最後の行までの高さ|从第一行到最后一行的高度|從第一列到最後一列的高度|첫 행에서 마지막 행까지의 높이|Höhe von der ersten bis zur letzten Zeile|पहली से अंतिम पंक्ति तक की ऊँचाई
touches_border|touches the edge of the picture, so it may be cut off|画像の端に触れる(切れているかもしれない)|接触图像边缘,可能被截断|接觸影像邊緣,可能被截斷|영상 가장자리에 닿음(잘렸을 수 있음)|berührt den Bildrand, kann also abgeschnitten sein|चित्र के किनारे को छूता है, इसलिए कटा हो सकता है
voxel_count|number of voxels|ボクセルの数|体素数|體素數|복셀 수|Zahl der Voxel|वॉक्सेल की संख्या
volume|number of voxels times the volume of one|ボクセルの数 × 1 個の体積|体素数乘以单个体素的体积|體素數乘以單一體素的體積|복셀 수에 복셀 하나의 부피를 곱한 값|Zahl der Voxel mal Volumen eines Voxels|वॉक्सेल की संख्या गुणा एक वॉक्सेल का आयतन
z|mean slice (first index)|断面の番号の平均(1 番目の添字)|切片序号的平均值(第一个下标)|切片序號的平均值(第一個索引)|단면 번호의 평균(첫째 첨자)|mittlere Schicht (erster Index)|परत का औसत (पहला सूचकांक)
y|mean row (second index)|行の平均(2 番目の添字)|行的平均值(第二个下标)|列的平均值(第二個索引)|행의 평균(둘째 첨자)|mittlere Zeile (zweiter Index)|पंक्ति का औसत (दूसरा सूचकांक)
x|mean column (third index)|列の平均(3 番目の添字)|列的平均值(第三个下标)|行的平均值(第三個索引)|열의 평균(셋째 첨자)|mittlere Spalte (dritter Index)|स्तंभ का औसत (तीसरा सूचकांक)
z_min|first slice|最初の断面|第一个切片|第一個切片|첫 단면|erste Schicht|पहली परत
z_max|last slice|最後の断面|最后一个切片|最後一個切片|마지막 단면|letzte Schicht|अंतिम परत
y_min|first row|最初の行|第一行|第一列|첫 행|erste Zeile|पहली पंक्ति
y_max|last row|最後の行|最后一行|最後一列|마지막 행|letzte Zeile|अंतिम पंक्ति
x_min|first column|最初の列|第一列|第一行|첫 열|erste Spalte|पहला स्तंभ
x_max|last column|最後の列|最后一列|最後一行|마지막 열|letzte Spalte|अंतिम स्तंभ
size_z|size of the box across the slices|箱の断面方向の大きさ|外接盒在切片方向的尺寸|外接盒在切片方向的尺寸|상자의 단면 방향 크기|Größe des Quaders quer zu den Schichten|परतों की दिशा में डिब्बे का आकार
size_y|size of the box along the rows' index|箱の行方向の大きさ|外接盒在行方向的尺寸|外接盒在列方向的尺寸|상자의 행 방향 크기|Größe des Quaders in Zeilenrichtung (y)|पंक्ति दिशा (y) में डिब्बे का आकार
size_x|size of the box along the columns' index|箱の列方向の大きさ|外接盒在列方向的尺寸|外接盒在行方向的尺寸|상자의 열 방향 크기|Größe des Quaders in Spaltenrichtung (x)|स्तंभ दिशा (x) में डिब्बे का आकार
perimeter|length of the outline with holes, Crofton formula in 4 directions|周長(穴の縁を含む)。4 方向の Crofton の式|轮廓长度(含孔的边缘),4 方向 Crofton 公式|輪廓長度(含孔的邊緣),4 方向 Crofton 公式|둘레 길이(구멍 가장자리 포함), 4방향 Crofton 공식|Länge des Umrisses samt Löchern, Crofton-Formel in 4 Richtungen|छिद्रों सहित परिधि, 4 दिशाओं में Crofton सूत्र
circularity|4 pi area / perimeter^2, at most 1: 1 for a disc, pi/4 for a square. About 10 % higher than circularity of the outline of the same region (contour_select), whose length is measured from point to point: do not use one limit for both|4π × 面積 ÷ 周長²(1 で頭打ち)。円で 1、正方形で π/4。同じ領域の輪郭で測った circularity(contour_select)より約 10 % 高い(輪郭は点をたどった長さで測るため)。同じしきい値を両方に使わない|4π × 面积 ÷ 周长²,最大为 1;圆为 1,正方形为 π/4。比用同一区域的轮廓测得的 circularity(contour_select)约高 10 %(轮廓的长度是沿各点量出的);两者不要用同一个阈值|4π × 面積 ÷ 周長²,最大為 1;圓為 1,正方形為 π/4。比用同一區域的輪廓測得的 circularity(contour_select)約高 10 %(輪廓的長度是沿各點量出的);兩者不要用同一個閾值|4π × 넓이 ÷ 둘레², 최대 1; 원은 1, 정사각형은 π/4. 같은 영역의 윤곽으로 잰 circularity(contour_select)보다 약 10 % 높다(윤곽은 점을 따라간 길이로 재기 때문). 같은 임계값을 양쪽에 쓰지 않는다|4π mal Fläche durch Umfang², höchstens 1: Kreis 1, Quadrat π/4. Etwa 10 % höher als circularity der Kontur desselben Gebiets (contour_select), deren Länge von Punkt zu Punkt gemessen wird: nicht denselben Grenzwert für beide verwenden|4π × क्षेत्रफल ÷ परिधि², अधिकतम 1; वृत्त के लिए 1, वर्ग के लिए π/4। उसी क्षेत्र की रूपरेखा से मापी circularity (contour_select) से लगभग 10 % अधिक (रूपरेखा की लंबाई बिंदु से बिंदु मापी जाती है); दोनों के लिए एक ही सीमा न रखें
circularity_farthest|area / (pi max^2), max = distance from the centre to the farthest pixel; at most 1 (HALCON circularity)|面積 ÷ (π × 最遠²)。最遠 = 重心から最も遠い画素まで。1 で頭打ち(HALCON の circularity)|面积 ÷ (π × 最远²),最远 = 重心到最远像素的距离,最大为 1(HALCON 的 circularity)|面積 ÷ (π × 最遠²),最遠 = 重心到最遠像素的距離,最大為 1(HALCON 的 circularity)|넓이 ÷ (π × 최원²), 최원 = 중심에서 가장 먼 화소까지의 거리, 최대 1(HALCON circularity)|Fläche / (π max²), max = Abstand der Mitte zum fernsten Pixel; höchstens 1 (HALCON circularity)|क्षेत्रफल ÷ (π max²), max = केंद्र से सबसे दूर पिक्सेल की दूरी; अधिकतम 1 (HALCON circularity)
contlength|outer outline through the centres of the border pixels, steps of 1 and sqrt(2); no holes|縁の画素の中心を通る外側の輪郭の長さ。1 歩が 1 か √2。穴は数えない|经过边缘像素中心的外轮廓长度,步长为 1 或 √2,不计孔|經過邊緣像素中心的外輪廓長度,步長為 1 或 √2,不計孔|가장자리 화소 중심을 지나는 바깥 윤곽 길이, 한 걸음 1 또는 √2, 구멍 제외|äußerer Umriss durch die Mitten der Randpixel, Schritte 1 und √2; ohne Löcher|किनारे के पिक्सेल केंद्रों से जाती बाहरी रूपरेखा, कदम 1 या √2; छिद्र नहीं
compactness|contlength^2 / (4 pi area), at least 1: 1 for a disc|contlength² ÷ (4π × 面積)、1 以上。円で 1|contlength² ÷ (4π × 面积),最小为 1;圆为 1|contlength² ÷ (4π × 面積),最小為 1;圓為 1|contlength² ÷ (4π × 넓이), 최소 1; 원은 1|contlength² / (4π Fläche), mindestens 1: Kreis 1|contlength² ÷ (4π × क्षेत्रफल), न्यूनतम 1; वृत्त के लिए 1
solidity|area / area of the convex hull: 1 without dents and holes|面積 ÷ 凸包の面積。へこみも穴も無ければ 1|面积 ÷ 凸包面积;无凹陷和孔时为 1|面積 ÷ 凸包面積;無凹陷和孔時為 1|넓이 ÷ 볼록 껍질 넓이; 오목함과 구멍이 없으면 1|Fläche / Fläche der konvexen Hülle: 1 ohne Dellen und Löcher|क्षेत्रफल ÷ उत्तल आवरण का क्षेत्रफल; गड्ढे और छिद्र न हों तो 1
convexity|area / area of the convex hull of the pixel squares; solidity counts the hull in pixels instead|面積 ÷ 画素の四角を囲む凸包の面積。solidity は凸包を画素の数で数える|面积 ÷ 像素方块凸包的面积;solidity 则按像素数计算凸包|面積 ÷ 像素方塊凸包的面積;solidity 則按像素數計算凸包|넓이 ÷ 픽셀 사각형들의 볼록 껍질 넓이; solidity는 껍질을 픽셀 수로 셈|Fläche / Fläche der konvexen Hülle der Pixelquadrate; solidity zählt die Hülle in Pixeln|क्षेत्रफल ÷ पिक्सेल वर्गों के उत्तल आवरण का क्षेत्रफल; solidity आवरण को पिक्सेलों में गिनती है
extent|area / area of the upright box|面積 ÷ 外接の四角(傾けない)の面積|面积 ÷ 正立外接矩形面积|面積 ÷ 正立外接矩形面積|넓이 ÷ 똑바른 외접 사각형 넓이|Fläche / Fläche des achsparallelen Rechtecks|क्षेत्रफल ÷ सीधे आयत का क्षेत्रफल
ratio|height / width of the upright box|外接の四角の高さ ÷ 幅|外接矩形的高 ÷ 宽|外接矩形的高 ÷ 寬|외접 사각형의 높이 ÷ 너비|Höhe / Breite des achsparallelen Rechtecks|सीधे आयत की ऊँचाई ÷ चौड़ाई
rectangularity|1 - difference to the rectangle of equal moments / its area; along the axes or along the smallest rectangle, the better one|1 − 同じモーメントの四角とのずれの面積 ÷ その四角の面積。主軸か最小の四角の向きの良い方|1 − 与等矩矩形的差异面积 ÷ 该矩形面积;取主轴或最小矩形方向中较好的|1 − 與等矩矩形的差異面積 ÷ 該矩形面積;取主軸或最小矩形方向中較好的|1 − 같은 모멘트의 사각형과의 차이 넓이 ÷ 그 사각형 넓이; 주축과 최소 사각형 방향 중 나은 쪽|1 - Abweichung vom Rechteck gleicher Momente / dessen Fläche; längs der Achsen oder des kleinsten Rechtecks, der bessere Wert|1 − समान आघूर्ण वाले आयत से अंतर ÷ उसका क्षेत्रफल; अक्ष या सबसे छोटे आयत की दिशा में जो बेहतर हो
roundness|1 - dist_deviation / dist_mean: 1 when all border pixels are equally far from the centre|1 − dist_deviation ÷ dist_mean。縁の画素が重心から等距離なら 1|1 − dist_deviation ÷ dist_mean;边缘像素到重心等距时为 1|1 − dist_deviation ÷ dist_mean;邊緣像素到重心等距時為 1|1 − dist_deviation ÷ dist_mean; 가장자리 화소가 중심에서 같은 거리면 1|1 - dist_deviation / dist_mean: 1, wenn alle Randpixel gleich weit von der Mitte liegen|1 − dist_deviation ÷ dist_mean; सभी किनारे पिक्सेल केंद्र से समान दूरी पर हों तो 1
dist_mean|mean distance of the border pixels from the centre|縁の画素の、重心からの距離の平均|边缘像素到重心距离的平均值|邊緣像素到重心距離的平均值|가장자리 화소와 중심 사이 거리의 평균|mittlerer Abstand der Randpixel von der Mitte|किनारे के पिक्सेल की केंद्र से औसत दूरी
dist_deviation|standard deviation of these distances|その距離の標準偏差|这些距离的标准差|這些距離的標準差|그 거리의 표준편차|Standardabweichung dieser Abstände|इन दूरियों का मानक विचलन
num_sides|number of sides if it is a regular polygon: 1.4111 (dist_mean / dist_deviation)^0.4724|正多角形と見た時の辺の数: 1.4111 (dist_mean ÷ dist_deviation)^0.4724|视为正多边形时的边数:1.4111 (dist_mean ÷ dist_deviation)^0.4724|視為正多邊形時的邊數:1.4111 (dist_mean ÷ dist_deviation)^0.4724|정다각형으로 볼 때의 변 수: 1.4111 (dist_mean ÷ dist_deviation)^0.4724|Seitenzahl, falls regelmäßiges Vieleck: 1,4111 (dist_mean / dist_deviation)^0,4724|सम बहुभुज मानने पर भुजाओं की संख्या: 1.4111 (dist_mean ÷ dist_deviation)^0.4724
equiv_diameter|diameter of the disc of equal area|同じ面積の円の直径|等面积圆的直径|等面積圓的直徑|같은 넓이의 원의 지름|Durchmesser des flächengleichen Kreises|समान क्षेत्रफल वाले वृत्त का व्यास
major|long axis (whole length) of the ellipse of equal moments, pixels as squares|同じモーメントの楕円の長軸(全長)。画素は四角と見る|等矩椭圆的长轴全长,像素视为方块|等矩橢圓的長軸全長,像素視為方塊|같은 모멘트 타원의 장축(전체 길이), 화소는 사각형으로 봄|große Achse (ganze Länge) der Ellipse gleicher Momente, Pixel als Quadrate|समान आघूर्ण वाले दीर्घवृत्त का दीर्घ अक्ष (पूरी लंबाई), पिक्सेल वर्ग माने गए
minor|short axis (whole length) of the ellipse of equal moments, pixels as squares|同じモーメントの楕円の短軸(全長)。画素は四角と見る|等矩椭圆的短轴全长,像素视为方块|等矩橢圓的短軸全長,像素視為方塊|같은 모멘트 타원의 단축(전체 길이), 화소는 사각형으로 봄|kleine Achse (ganze Länge) der Ellipse gleicher Momente, Pixel als Quadrate|समान आघूर्ण वाले दीर्घवृत्त का लघु अक्ष (पूरी लंबाई), पिक्सेल वर्ग माने गए
elongation|how much longer than wide: 2-D major / minor; 3-D ratio of the spreads along the first two axes|幅の何倍長いか。2-D は major ÷ minor、3-D は第 1 軸と第 2 軸の広がりの比|长宽倍数:2-D 为 major ÷ minor;3-D 为前两轴展布之比|長寬倍數:2-D 為 major ÷ minor;3-D 為前兩軸展布之比|너비 대비 길이: 2-D는 major ÷ minor, 3-D는 첫 두 축의 퍼짐 비|wievielmal länger als breit: 2-D major / minor; 3-D Verhältnis der Streuungen längs der ersten zwei Achsen|चौड़ाई से कितना लंबा: 2-D में major ÷ minor; 3-D में पहले दो अक्षों के फैलाव का अनुपात
eccentricity|sqrt(1 - (minor / major)^2): 0 for a disc, near 1 for a line|√(1 − (minor ÷ major)²)。円で 0、線で 1 に近い|√(1 − (minor ÷ major)²);圆为 0,线接近 1|√(1 − (minor ÷ major)²);圓為 0,線接近 1|√(1 − (minor ÷ major)²); 원은 0, 선은 1에 가까움|√(1 - (minor / major)²): Kreis 0, Linie nahe 1|√(1 − (minor ÷ major)²); वृत्त के लिए 0, रेखा के लिए 1 के पास
orientation_deg|direction of the long axis, counter-clockwise on the screen, 0 to the right; repeats after 180|長軸の向き。右が 0、画面で反時計回り。180 度で同じ|长轴方向,向右为 0,屏幕上逆时针;180 度重复|長軸方向,向右為 0,螢幕上逆時針;180 度重複|장축 방향, 오른쪽이 0, 화면상 반시계 방향; 180도마다 같음|Richtung der langen Achse, 0 nach rechts, gegen den Uhrzeigersinn; wiederholt sich nach 180|लंबे अक्ष की दिशा, दाईं ओर 0, स्क्रीन पर वामावर्त; 180 के बाद दोहराती है
direction_deg|orientation_deg turned towards the end that is farther from the centre, so that head and tail differ; repeats after 360|orientation_deg を、重心から遠い端の方へ向けた角(頭と尾を区別)。360 度で同じ|orientation_deg 指向离重心较远的一端,可区分头尾;360 度重复|orientation_deg 指向離重心較遠的一端,可區分頭尾;360 度重複|중심에서 더 먼 끝을 향하게 한 orientation_deg(머리와 꼬리 구별); 360도마다 같음|orientation_deg zum ferneren Ende gedreht, sodass Kopf und Ende sich unterscheiden; wiederholt sich nach 360|orientation_deg को केंद्र से दूर वाले सिरे की ओर मोड़ा गया, ताकि सिर और पूँछ अलग हों; 360 के बाद दोहराती है
ra|half the long axis of the ellipse of equal moments, pixels as points|同じモーメントの楕円の長い半径。画素は点と見る|等矩椭圆的长半轴,像素视为点|等矩橢圓的長半軸,像素視為點|같은 모멘트 타원의 긴 반지름, 화소는 점으로 봄|große Halbachse der Ellipse gleicher Momente, Pixel als Punkte|समान आघूर्ण वाले दीर्घवृत्त का दीर्घ अर्ध-अक्ष, पिक्सेल बिंदु माने गए
rb|half the short axis of the ellipse of equal moments, pixels as points|同じモーメントの楕円の短い半径。画素は点と見る|等矩椭圆的短半轴,像素视为点|等矩橢圓的短半軸,像素視為點|같은 모멘트 타원의 짧은 반지름, 화소는 점으로 봄|kleine Halbachse der Ellipse gleicher Momente, Pixel als Punkte|समान आघूर्ण वाले दीर्घवृत्त का लघु अर्ध-अक्ष, पिक्सेल बिंदु माने गए
phi|HALCON name of orientation_deg, in radians: direction of the long axis, counter-clockwise on the screen; repeats after pi|HALCON の名前。orientation_deg をラジアンで: 長軸の向き。画面で反時計回り。π で同じ|HALCON 名称,即以弧度表示的 orientation_deg: 长轴方向,屏幕上逆时针;π 重复|HALCON 名稱,即以弧度表示的 orientation_deg: 長軸方向,螢幕上逆時針;π 重複|HALCON 이름, 라디안으로 나타낸 orientation_deg: 장축 방향, 화면상 반시계 방향; π마다 같음|HALCON-Name von orientation_deg, in Radiant: Richtung der langen Achse, gegen den Uhrzeigersinn; wiederholt sich nach π|HALCON नाम, orientation_deg रेडियन में: दीर्घ अक्ष की दिशा, स्क्रीन पर वामावर्त; π के बाद दोहराती है
orientation|HALCON name of direction_deg, in radians: phi turned towards the end that is farther from the centre, so that head and tail differ|HALCON の名前。direction_deg をラジアンで: phi を、重心から遠い端の方へ向けた角(頭と尾を区別)|HALCON 名称,即以弧度表示的 direction_deg: phi 指向离重心较远的一端,可区分头尾|HALCON 名稱,即以弧度表示的 direction_deg: phi 指向離重心較遠的一端,可區分頭尾|HALCON 이름, 라디안으로 나타낸 direction_deg: 중심에서 더 먼 끝을 향하게 한 phi(머리와 꼬리 구별)|HALCON-Name von direction_deg, in Radiant: phi zum ferneren Ende gedreht, sodass Kopf und Ende sich unterscheiden|HALCON नाम, direction_deg रेडियन में: phi को केंद्र से दूर वाले सिरे की ओर मोड़ा गया, ताकि सिर और पूँछ अलग हों
anisometry|ra / rb|ra ÷ rb|ra ÷ rb|ra ÷ rb|ra ÷ rb|ra / rb|ra ÷ rb
bulkiness|pi ra rb / area: 1 for an ellipse, larger with dents and holes|π ra rb ÷ 面積。楕円で 1、へこみや穴で大きくなる|π ra rb ÷ 面积;椭圆为 1,有凹陷或孔时变大|π ra rb ÷ 面積;橢圓為 1,有凹陷或孔時變大|π ra rb ÷ 넓이; 타원은 1, 오목함이나 구멍이 있으면 커짐|π ra rb / Fläche: Ellipse 1, größer mit Dellen und Löchern|π ra rb ÷ क्षेत्रफल; दीर्घवृत्त के लिए 1, गड्ढों और छिद्रों से बढ़ता है
struct_factor|anisometry * bulkiness - 1|anisometry × bulkiness − 1|anisometry × bulkiness − 1|anisometry × bulkiness − 1|anisometry × bulkiness − 1|anisometry mal bulkiness - 1|anisometry × bulkiness − 1
feret_max|largest distance between two parallel lines that hold the region, pixels as squares|領域をはさむ 2 本の平行線の最大の間隔(最大の幅)|夹住区域的两平行线的最大间距(最大宽度)|夾住區域的兩平行線的最大間距(最大寬度)|영역을 끼우는 두 평행선의 최대 간격(최대 폭)|größter Abstand zweier Parallelen, die den Bereich einschließen|क्षेत्र को घेरने वाली दो समांतर रेखाओं की सबसे बड़ी दूरी
feret_min|smallest distance between two parallel lines that hold the region: the slot it passes through|領域をはさむ 2 本の平行線の最小の間隔(通り抜けられるすき間)|夹住区域的两平行线的最小间距(可通过的缝隙)|夾住區域的兩平行線的最小間距(可通過的縫隙)|영역을 끼우는 두 평행선의 최소 간격(통과할 수 있는 틈)|kleinster Abstand zweier Parallelen, die den Bereich einschließen: der Spalt, durch den er passt|क्षेत्र को घेरने वाली दो समांतर रेखाओं की सबसे छोटी दूरी: जिस दरार से वह निकल सके
max_diameter|largest distance between the centres of two pixels|2 つの画素の中心の最大の距離|两像素中心的最大距离|兩像素中心的最大距離|두 화소 중심 사이의 최대 거리|größter Abstand zweier Pixelmitten|दो पिक्सेल केंद्रों की सबसे बड़ी दूरी
rect_length|long side of the smallest rectangle at any angle|最小の傾いた四角の長い辺|任意角度最小外接矩形的长边|任意角度最小外接矩形的長邊|임의 각도 최소 외접 사각형의 긴 변|lange Seite des kleinsten gedrehten Rechtecks|किसी भी कोण पर सबसे छोटे आयत की लंबी भुजा
rect_width|short side of the smallest rectangle at any angle|最小の傾いた四角の短い辺|任意角度最小外接矩形的短边|任意角度最小外接矩形的短邊|임의 각도 최소 외접 사각형의 짧은 변|kurze Seite des kleinsten gedrehten Rechtecks|किसी भी कोण पर सबसे छोटे आयत की छोटी भुजा
rect_angle_deg|direction of its long side, counter-clockwise on the screen, 0 to the right; repeats after 180|その長い辺の向き。右が 0、画面で反時計回り。180 度で同じ|其长边方向,向右为 0,屏幕上逆时针;180 度重复|其長邊方向,向右為 0,螢幕上逆時針;180 度重複|그 긴 변의 방향, 오른쪽이 0, 화면상 반시계 방향; 180도마다 같음|Richtung seiner langen Seite, 0 nach rechts, gegen den Uhrzeigersinn; wiederholt sich nach 180|उसकी लंबी भुजा की दिशा, दाईं ओर 0, स्क्रीन पर वामावर्त; 180 के बाद दोहराती है
rect_row|row of the centre of the smallest rectangle|最小の傾いた四角の中心の行|最小外接矩形中心的行|最小外接矩形中心的列|최소 외접 사각형 중심의 행|Zeile der Mitte des kleinsten Rechtecks|सबसे छोटे आयत के केंद्र की पंक्ति
rect_col|column of the centre of the smallest rectangle|最小の傾いた四角の中心の列|最小外接矩形中心的列|最小外接矩形中心的行|최소 외접 사각형 중심의 열|Spalte der Mitte des kleinsten Rechtecks|सबसे छोटे आयत के केंद्र का स्तंभ
rect_fill|area / area of the smallest rectangle at any angle|面積 ÷ 最小の傾いた四角の面積|面积 ÷ 最小外接矩形面积|面積 ÷ 最小外接矩形面積|넓이 ÷ 최소 외접 사각형 넓이|Fläche / Fläche des kleinsten gedrehten Rechtecks|क्षेत्रफल ÷ सबसे छोटे आयत का क्षेत्रफल
rect2_len1|half the long side of the smallest rectangle round the pixel centres|画素の中心を囲む最小の四角の、長い辺の半分|围住像素中心的最小矩形长边的一半|圍住像素中心的最小矩形長邊的一半|화소 중심을 둘러싼 최소 사각형의 긴 변의 절반|halbe lange Seite des kleinsten Rechtecks um die Pixelmitten|पिक्सेल केंद्रों के चारों ओर सबसे छोटे आयत की लंबी भुजा का आधा
rect2_len2|half the short side of the smallest rectangle round the pixel centres|画素の中心を囲む最小の四角の、短い辺の半分|围住像素中心的最小矩形短边的一半|圍住像素中心的最小矩形短邊的一半|화소 중심을 둘러싼 최소 사각형의 짧은 변의 절반|halbe kurze Seite des kleinsten Rechtecks um die Pixelmitten|पिक्सेल केंद्रों के चारों ओर सबसे छोटे आयत की छोटी भुजा का आधा
rect2_phi|direction of its long side, counter-clockwise on the screen; repeats after pi|その長い辺の向き。画面で反時計回り。π で同じ|其长边方向,屏幕上逆时针;π 重复|其長邊方向,螢幕上逆時針;π 重複|그 긴 변의 방향, 화면상 반시계 방향; π마다 같음|Richtung seiner langen Seite, gegen den Uhrzeigersinn; wiederholt sich nach π|उसकी लंबी भुजा की दिशा, स्क्रीन पर वामावर्त; π के बाद दोहराती है
outer_radius|radius of the smallest circle round the pixel centres, plus half a pixel|画素の中心を囲む最小の円の半径 + 0.5 画素|围住像素中心的最小圆半径加半个像素|圍住像素中心的最小圓半徑加半個像素|화소 중심을 둘러싼 최소 원의 반지름 + 0.5화소|Radius des kleinsten Kreises um die Pixelmitten plus ein halbes Pixel|पिक्सेल केंद्रों के चारों ओर सबसे छोटे वृत्त की त्रिज्या + आधा पिक्सेल
outer_row|row of the centre of this circle|その円の中心の行|该圆圆心的行|該圓圓心的列|그 원의 중심 행|Zeile der Mitte dieses Kreises|इस वृत्त के केंद्र की पंक्ति
outer_col|column of the centre of this circle|その円の中心の列|该圆圆心的列|該圓圓心的行|그 원의 중심 열|Spalte der Mitte dieses Kreises|इस वृत्त के केंद्र का स्तंभ
inner_radius|distance from the deepest pixel to the nearest pixel outside, minus half a pixel: the largest circle inside|最も奥の画素から外の画素までの距離 − 0.5 画素(中に入る最大の円)|最深处像素到最近外部像素的距离减半个像素(最大内接圆)|最深處像素到最近外部像素的距離減半個像素(最大內接圓)|가장 깊은 화소에서 바깥 화소까지의 거리 − 0.5화소(최대 내접원)|Abstand vom tiefsten Pixel zum nächsten Pixel außerhalb minus ein halbes Pixel: größter Kreis darin|सबसे भीतरी पिक्सेल से निकटतम बाहरी पिक्सेल की दूरी − आधा पिक्सेल: भीतर का सबसे बड़ा वृत्त
inner_row|row of the centre of this circle|その円の中心の行|该圆圆心的行|該圓圓心的列|그 원의 중심 행|Zeile der Mitte dieses Kreises|इस वृत्त के केंद्र की पंक्ति
inner_col|column of the centre of this circle|その円の中心の列|该圆圆心的列|該圓圓心的行|그 원의 중심 열|Spalte der Mitte dieses Kreises|इस वृत्त के केंद्र का स्तंभ
inner_width|width of the largest upright rectangle inside|中に入る最大の四角(傾けない)の幅|内部最大正立矩形的宽|內部最大正立矩形的寬|내부 최대 똑바른 사각형의 너비|Breite des größten achsparallelen Rechtecks darin|भीतर के सबसे बड़े सीधे आयत की चौड़ाई
inner_height|height of the largest upright rectangle inside|中に入る最大の四角(傾けない)の高さ|内部最大正立矩形的高|內部最大正立矩形的高|내부 최대 똑바른 사각형의 높이|Höhe des größten achsparallelen Rechtecks darin|भीतर के सबसे बड़े सीधे आयत की ऊँचाई
thickness_mean|mean thickness across the long axis|長軸に直角に測った太さの平均|垂直于长轴的平均厚度|垂直於長軸的平均厚度|장축에 수직으로 잰 두께의 평균|mittlere Dicke quer zur langen Achse|दीर्घ अक्ष के लंबवत औसत मोटाई
thickness_max|largest thickness across the long axis|長軸に直角に測った太さの最大|垂直于长轴的最大厚度|垂直於長軸的最大厚度|장축에 수직으로 잰 두께의 최대|größte Dicke quer zur langen Achse|दीर्घ अक्ष के लंबवत अधिकतम मोटाई
holes|number of holes|穴の数|孔的数量|孔的數量|구멍 수|Zahl der Löcher|छिद्रों की संख्या
area_holes|area of the holes|穴の面積の合計|孔的总面积|孔的總面積|구멍 넓이의 합|Fläche der Löcher|छिद्रों का क्षेत्रफल
connect_num|number of separate pieces, corners connect|離れた部分の数(角で触れればつながり)|分离部分的数量(角接触视为相连)|分離部分的數量(角接觸視為相連)|떨어진 조각 수(모서리 접촉은 연결로 봄)|Zahl der getrennten Teile, Ecken verbinden|अलग टुकड़ों की संख्या, कोने जुड़े माने जाते हैं
euler_number|pieces minus holes; in 3-D pieces minus tunnels plus cavities|部分の数 − 穴の数。3-D は部分 − 貫通穴 + 空洞|部分数 − 孔数;3-D 为部分 − 通孔 + 空腔|部分數 − 孔數;3-D 為部分 − 通孔 + 空腔|조각 수 − 구멍 수; 3-D는 조각 − 관통 구멍 + 공동|Teile minus Löcher; in 3-D Teile minus Tunnel plus Hohlräume|टुकड़े − छिद्र; 3-D में टुकड़े − सुरंगें + गुहाएँ
box_fill|voxels / voxels of the upright box|ボクセルの数 ÷ 外接の箱のボクセルの数|体素数 ÷ 外接盒体素数|體素數 ÷ 外接盒體素數|복셀 수 ÷ 외접 상자 복셀 수|Voxel / Voxel des achsparallelen Quaders|वॉक्सेल ÷ सीधे डिब्बे के वॉक्सेल
equivalent_diameter|diameter of the ball of equal volume|同じ体積の球の直径|等体积球的直径|等體積球的直徑|같은 부피의 공의 지름|Durchmesser der volumengleichen Kugel|समान आयतन वाले गोले का व्यास
surface_area_crofton|surface with cavities, Crofton formula in 13 directions|表面積(空洞の壁を含む)。13 方向の Crofton の式|表面积(含空腔内壁),13 方向 Crofton 公式|表面積(含空腔內壁),13 方向 Crofton 公式|표면적(공동 벽 포함), 13방향 Crofton 공식|Oberfläche samt Hohlräumen, Crofton-Formel in 13 Richtungen|गुहाओं सहित सतह, 13 दिशाओं में Crofton सूत्र
sphericity_crofton|surface of the ball of equal volume / surface: 1 for a ball; a small body can pass 1, because its surface is estimated too small|同じ体積の球の表面積 ÷ 表面積。球で 1。小さい物は表面積が小さめに出るため 1 を超えうる|等体积球表面积 ÷ 表面积;球为 1;小物体因表面积估计偏小可能超过 1|等體積球表面積 ÷ 表面積;球為 1;小物體因表面積估計偏小可能超過 1|같은 부피 공의 표면적 ÷ 표면적; 공은 1; 작은 물체는 표면적이 작게 추정되어 1을 넘을 수 있음|Oberfläche der volumengleichen Kugel / Oberfläche: Kugel 1; kleine Körper können über 1 liegen, weil ihre Oberfläche zu klein geschätzt wird|समान आयतन वाले गोले की सतह ÷ सतह; गोले के लिए 1; छोटी वस्तु की सतह कम आँकी जाने से 1 से अधिक हो सकता है
axis1|longest axis (whole length) of the ellipsoid of equal moments|同じモーメントの楕円体の最長の軸(全長)|等矩椭球的最长轴全长|等矩橢球的最長軸全長|같은 모멘트 타원체의 가장 긴 축(전체 길이)|längste Achse (ganze Länge) des Ellipsoids gleicher Momente|समान आघूर्ण वाले दीर्घवृत्तज का सबसे लंबा अक्ष (पूरी लंबाई)
axis2|middle axis of this ellipsoid|その楕円体の中間の軸|该椭球的中间轴|該橢球的中間軸|그 타원체의 중간 축|mittlere Achse dieses Ellipsoids|इस दीर्घवृत्तज का मध्य अक्ष
axis3|shortest axis of this ellipsoid|その楕円体の最短の軸|该椭球的最短轴|該橢球的最短軸|그 타원체의 가장 짧은 축|kürzeste Achse dieses Ellipsoids|इस दीर्घवृत्तज का सबसे छोटा अक्ष
axis1_z|z part of the unit vector along the longest axis (its largest part is positive)|最長の軸の単位ベクトルの z(最大の成分を正に)|最长轴单位向量的 z 分量(最大分量取正)|最長軸單位向量的 z 分量(最大分量取正)|가장 긴 축 단위벡터의 z 성분(가장 큰 성분이 양수)|z-Anteil des Einheitsvektors der längsten Achse (größter Anteil positiv)|सबसे लंबे अक्ष के एकांक सदिश का z भाग (सबसे बड़ा भाग धनात्मक)
axis1_y|y part of this vector|そのベクトルの y|该向量的 y 分量|該向量的 y 分量|그 벡터의 y 성분|y-Anteil dieses Vektors|इस सदिश का y भाग
axis1_x|x part of this vector|そのベクトルの x|该向量的 x 分量|該向量的 x 分量|그 벡터의 x 성분|x-Anteil dieses Vektors|इस सदिश का x भाग
axis3_z|z part of the unit vector along the shortest axis (the normal of a plate)|最短の軸の単位ベクトルの z(板なら法線)|最短轴单位向量的 z 分量(板的法线)|最短軸單位向量的 z 分量(板的法線)|가장 짧은 축 단위벡터의 z 성분(판의 법선)|z-Anteil des Einheitsvektors der kürzesten Achse (Normale einer Platte)|सबसे छोटे अक्ष के एकांक सदिश का z भाग (प्लेट का अभिलंब)
axis3_y|y part of this vector|そのベクトルの y|该向量的 y 分量|該向量的 y 分量|그 벡터의 y 성분|y-Anteil dieses Vektors|इस सदिश का y भाग
axis3_x|x part of this vector|そのベクトルの x|该向量的 x 分量|該向量的 x 分量|그 벡터의 x 성분|x-Anteil dieses Vektors|इस सदिश का x भाग
linearity|(l1 - l2) / l1 of the variances along the axes: near 1 for a rod|軸方向の分散の (l1 − l2) ÷ l1。棒で 1 に近い|各轴方差的 (l1 − l2) ÷ l1;杆接近 1|各軸變異數的 (l1 − l2) ÷ l1;桿接近 1|축 방향 분산의 (l1 − l2) ÷ l1; 막대는 1에 가까움|(l1 - l2) / l1 der Varianzen längs der Achsen: Stab nahe 1|अक्षों पर प्रसरण का (l1 − l2) ÷ l1; छड़ के लिए 1 के पास
planarity|(l2 - l3) / l1: near 1 for a plate|(l2 − l3) ÷ l1。板で 1 に近い|(l2 − l3) ÷ l1;板接近 1|(l2 − l3) ÷ l1;板接近 1|(l2 − l3) ÷ l1; 판은 1에 가까움|(l2 - l3) / l1: Platte nahe 1|(l2 − l3) ÷ l1; प्लेट के लिए 1 के पास
isotropy|l3 / l1: 1 for a ball or a cube|l3 ÷ l1。球や立方体で 1|l3 ÷ l1;球或立方体为 1|l3 ÷ l1;球或立方體為 1|l3 ÷ l1; 공이나 정육면체는 1|l3 / l1: Kugel oder Würfel 1|l3 ÷ l1; गोले या घन के लिए 1
form|round, long, flat or blade, after Zingg: axis2 / axis1 and axis3 / axis2 against 2/3|round(丸い)・long(細長い)・flat(平たい)・blade(平たく細長い)。Zingg の分け方で、軸の比を 2/3 と比べる|round 圆、long 细长、flat 扁平、blade 扁长;按 Zingg 法将轴比与 2/3 比较|round 圓、long 細長、flat 扁平、blade 扁長;按 Zingg 法將軸比與 2/3 比較|round 둥긂, long 길쭉함, flat 납작함, blade 납작하고 길쭉함; Zingg 방식으로 축 비를 2/3와 비교|round rund, long lang, flat flach, blade flach und lang; nach Zingg, Achsenverhältnisse gegen 2/3|round गोल, long लंबा, flat चपटा, blade चपटा और लंबा; Zingg के अनुसार अक्ष अनुपात की 2/3 से तुलना
cavities|number of closed cavities inside|中の閉じた空洞の数|内部封闭空腔的数量|內部封閉空腔的數量|내부의 닫힌 공동 수|Zahl der geschlossenen Hohlräume|भीतर की बंद गुहाओं की संख्या
tunnels|number of holes that go through (a ring has 1)|貫通する穴の数(輪で 1)|贯穿的孔数(圆环为 1)|貫穿的孔數(圓環為 1)|관통하는 구멍 수(고리는 1)|Zahl der durchgehenden Löcher (Ring: 1)|आर-पार छिद्रों की संख्या (वलय में 1)
mean_gray|mean grey value|濃さの平均|灰度平均值|灰階平均值|평균 밝기|mittlerer Grauwert|औसत धूसर मान
deviation_gray|standard deviation of the grey values|濃さの標準偏差|灰度标准差|灰階標準差|밝기의 표준편차|Standardabweichung der Grauwerte|धूसर मानों का मानक विचलन
min_gray|smallest grey value|濃さの最小|最小灰度|最小灰階|최소 밝기|kleinster Grauwert|सबसे छोटा धूसर मान
max_gray|largest grey value|濃さの最大|最大灰度|最大灰階|최대 밝기|größter Grauwert|सबसे बड़ा धूसर मान
sum_gray|sum of the grey values|濃さの合計|灰度总和|灰階總和|밝기의 합|Summe der Grauwerte|धूसर मानों का योग
contrast_gray|mean grey value minus that of the background up to 3 pixels around; other regions are left out|濃さの平均 − 周り 3 画素までの背景の平均。ほかの領域は入れない|灰度平均值减去周围 3 像素内背景的平均值;不含其他区域|灰階平均值減去周圍 3 像素內背景的平均值;不含其他區域|평균 밝기에서 주위 3픽셀까지 배경의 평균을 뺀 값; 다른 영역은 제외|mittlerer Grauwert minus dem des Hintergrunds bis 3 Pixel ringsum; andere Regionen zählen nicht|औसत धूसर मान घटा चारों ओर 3 पिक्सेल तक की पृष्ठभूमि का औसत; दूसरे क्षेत्र छोड़े जाते हैं
p05_gray|5 % of the pixels are darker|5 % の画素がこれより暗い|5 % 的像素比它暗|5 % 的像素比它暗|화소의 5 %가 이보다 어두움|5 % der Pixel sind dunkler|5 % पिक्सेल इससे गहरे हैं
p25_gray|25 % of the pixels are darker|25 % の画素がこれより暗い|25 % 的像素比它暗|25 % 的像素比它暗|화소의 25 %가 이보다 어두움|25 % der Pixel sind dunkler|25 % पिक्सेल इससे गहरे हैं
median_gray|half of the pixels are darker|半分の画素がこれより暗い(中央値)|一半像素比它暗(中位数)|一半像素比它暗(中位數)|화소의 절반이 이보다 어두움(중앙값)|die Hälfte der Pixel ist dunkler (Median)|आधे पिक्सेल इससे गहरे हैं (माध्यिका)
p75_gray|75 % of the pixels are darker|75 % の画素がこれより暗い|75 % 的像素比它暗|75 % 的像素比它暗|화소의 75 %가 이보다 어두움|75 % der Pixel sind dunkler|75 % पिक्सेल इससे गहरे हैं
p95_gray|95 % of the pixels are darker|95 % の画素がこれより暗い|95 % 的像素比它暗|95 % 的像素比它暗|화소의 95 %가 이보다 어두움|95 % der Pixel sind dunkler|95 % पिक्सेल इससे गहरे हैं
entropy_gray|entropy of the histogram with 256 levels: 0 when all are equal|256 段のヒストグラムのエントロピー。全部同じなら 0|256 级直方图的熵;全部相同时为 0|256 級直方圖的熵;全部相同時為 0|256단계 히스토그램의 엔트로피; 모두 같으면 0|Entropie des Histogramms mit 256 Stufen: 0, wenn alle gleich sind|256 स्तरों के हिस्टोग्राम की एन्ट्रॉपी; सब बराबर हों तो 0
anisotropy_gray|share of the entropy that comes from the darker half of the pixels (HALCON prints it with a minus sign)|エントロピーのうち、暗い方の半分の画素からの割合(HALCON の式は負の符号)|熵中来自较暗一半像素的份额(HALCON 公式带负号)|熵中來自較暗一半像素的份額(HALCON 公式帶負號)|엔트로피 중 어두운 절반의 화소에서 오는 비율(HALCON 식은 음의 부호)|Anteil der Entropie aus der dunkleren Hälfte der Pixel (HALCONs Formel hat ein Minus)|एन्ट्रॉपी का वह भाग जो गहरे आधे पिक्सेल से आता है (HALCON के सूत्र में ऋण चिह्न)
fuzzy_entropy|how undecided the pixels are between black and white: 0 for black or white, 1 for mid grey|画素が黒か白か決まらない度合い。黒か白なら 0、中間の灰なら 1|像素在黑白之间的不确定程度;黑或白为 0,中灰为 1|像素在黑白之間的不確定程度;黑或白為 0,中灰為 1|화소가 흑과 백 사이에서 정해지지 않은 정도; 흑이나 백은 0, 중간 회색은 1|wie unentschieden die Pixel zwischen Schwarz und Weiß sind: 0 schwarz oder weiß, 1 mittleres Grau|पिक्सेल काले-सफ़ेद के बीच कितने अनिश्चित हैं; काला या सफ़ेद 0, मध्य धूसर 1
fuzzy_perimeter|sum of the steps between neighbouring pixels on the same black to white scale|同じ黒白の尺度での、隣の画素との差の合計|同一黑白标度下相邻像素差之和|同一黑白標度下相鄰像素差之和|같은 흑백 척도에서 이웃 화소 차이의 합|Summe der Sprünge zwischen Nachbarpixeln auf derselben Skala von Schwarz bis Weiß|उसी काले-सफ़ेद पैमाने पर पड़ोसी पिक्सेल के अंतरों का योग
row_gray|row of the centre of gravity with the grey values as weights|濃さを重みにした重心の行|以灰度加权的重心行坐标|以灰階加權的重心列座標|밝기를 가중치로 한 무게중심의 행|Zeile des mit den Grauwerten gewichteten Schwerpunkts|धूसर मान भार वाले केंद्रक की पंक्ति
col_gray|column of the centre of gravity with the grey values as weights|濃さを重みにした重心の列|以灰度加权的重心列坐标|以灰階加權的重心行座標|밝기를 가중치로 한 무게중심의 열|Spalte des mit den Grauwerten gewichteten Schwerpunkts|धूसर मान भार वाले केंद्रक का स्तंभ
ra_gray|ra with the grey values as weights|濃さを重みにした ra|以灰度加权的 ra|以灰階加權的 ra|밝기를 가중치로 한 ra|ra mit den Grauwerten als Gewicht|धूसर मान भार के साथ ra
rb_gray|rb with the grey values as weights|濃さを重みにした rb|以灰度加权的 rb|以灰階加權的 rb|밝기를 가중치로 한 rb|rb mit den Grauwerten als Gewicht|धूसर मान भार के साथ rb
phi_gray|phi with the grey values as weights|濃さを重みにした phi|以灰度加权的 phi|以灰階加權的 phi|밝기를 가중치로 한 phi|phi mit den Grauwerten als Gewicht|धूसर मान भार के साथ phi
alpha_gray|slope of the fitted grey plane down the rows, per pixel|当てはめた濃さの平面の、下向きの傾き(1 画素あたり)|拟合灰度平面沿行向下的斜率(每像素)|擬合灰階平面沿列向下的斜率(每像素)|맞춘 밝기 평면의 아래 방향 기울기(화소당)|Steigung der angepassten Grauwertebene nach unten, je Pixel|फिट किए धूसर तल की नीचे की ओर ढाल, प्रति पिक्सेल
beta_gray|slope of the fitted grey plane along the columns to the right, per pixel|当てはめた濃さの平面の、右向きの傾き(1 画素あたり)|拟合灰度平面向右的斜率(每像素)|擬合灰階平面向右的斜率(每像素)|맞춘 밝기 평면의 오른쪽 방향 기울기(화소당)|Steigung der angepassten Grauwertebene nach rechts, je Pixel|फिट किए धूसर तल की दाईं ओर ढाल, प्रति पिक्सेल
plane_deviation|standard deviation from the fitted grey plane: a slow shading does not count|当てはめた平面からの標準偏差(なだらかな明暗は数えない)|相对拟合平面的标准差(不计缓慢的明暗变化)|相對擬合平面的標準差(不計緩慢的明暗變化)|맞춘 평면으로부터의 표준편차(완만한 음영은 제외)|Standardabweichung von der angepassten Ebene: ein sanfter Verlauf zählt nicht|फिट किए तल से मानक विचलन; धीमी छाया नहीं गिनी जाती
moments_row_gray|sum of (row - centre)(value - mean) / area^2|(行 − 重心)(濃さ − 平均) の合計 ÷ 面積²|(行 − 重心)(灰度 − 平均) 之和 ÷ 面积²|(列 − 重心)(灰階 − 平均) 之和 ÷ 面積²|(행 − 중심)(밝기 − 평균)의 합 ÷ 넓이²|Summe von (Zeile - Mitte)(Wert - Mittel) / Fläche²|(पंक्ति − केंद्र)(मान − औसत) का योग ÷ क्षेत्रफल²
moments_col_gray|sum of (column - centre)(value - mean) / area^2|(列 − 重心)(濃さ − 平均) の合計 ÷ 面積²|(列 − 重心)(灰度 − 平均) 之和 ÷ 面积²|(行 − 重心)(灰階 − 平均) 之和 ÷ 面積²|(열 − 중심)(밝기 − 평균)의 합 ÷ 넓이²|Summe von (Spalte - Mitte)(Wert - Mittel) / Fläche²|(स्तंभ − केंद्र)(मान − औसत) का योग ÷ क्षेत्रफल²
mean_r|mean of red|赤の平均|红色平均值|紅色平均值|빨강의 평균|Mittel von Rot|लाल का औसत
mean_g|mean of green|緑の平均|绿色平均值|綠色平均值|초록의 평균|Mittel von Grün|हरे का औसत
mean_b|mean of blue|青の平均|蓝色平均值|藍色平均值|파랑의 평균|Mittel von Blau|नीले का औसत
deviation_r|standard deviation of red|赤の標準偏差|红色标准差|紅色標準差|빨강의 표준편차|Standardabweichung von Rot|लाल का मानक विचलन
deviation_g|standard deviation of green|緑の標準偏差|绿色标准差|綠色標準差|초록의 표준편차|Standardabweichung von Grün|हरे का मानक विचलन
deviation_b|standard deviation of blue|青の標準偏差|蓝色标准差|藍色標準差|파랑의 표준편차|Standardabweichung von Blau|नीले का मानक विचलन
hue|hue of the summed colour: 0 red, 120 green, 240 blue; repeats after 360|色を足し合わせた色相。0 赤、120 緑、240 青。360 度で同じ|颜色相加后的色相;0 红、120 绿、240 蓝;360 度重复|顏色相加後的色相;0 紅、120 綠、240 藍;360 度重複|색을 더한 뒤의 색상; 0 빨강, 120 초록, 240 파랑; 360도마다 같음|Farbton der summierten Farbe: 0 Rot, 120 Grün, 240 Blau; wiederholt sich nach 360|जोड़े गए रंग का वर्ण; 0 लाल, 120 हरा, 240 नीला; 360 के बाद दोहराता है
hue_spread|0 when all pixels have one hue, 1 when the hues cancel out|色相がそろえば 0、打ち消し合えば 1|色相一致时为 0,互相抵消时为 1|色相一致時為 0,互相抵消時為 1|색상이 모두 같으면 0, 서로 상쇄되면 1|0 bei einem einzigen Farbton, 1 wenn sich die Farbtöne aufheben|सभी पिक्सेल का एक ही वर्ण हो तो 0, वर्ण एक-दूसरे को काट दें तो 1
saturation|mean of (largest - smallest colour) / largest: 0 for grey|(最大の色 − 最小の色) ÷ 最大の色 の平均。灰色で 0|(最大色 − 最小色) ÷ 最大色 的平均值;灰色为 0|(最大色 − 最小色) ÷ 最大色 的平均值;灰色為 0|(최대 색 − 최소 색) ÷ 최대 색의 평균; 회색은 0|Mittel von (größte - kleinste Farbe) / größte: Grau 0|(सबसे बड़ा − सबसे छोटा रंग) ÷ सबसे बड़ा का औसत; धूसर के लिए 0
texture_energy|sum of the squared shares of the pairs of neighbouring grey levels (8 levels, 4 directions): 1 for one flat grey|隣り合う濃さの組(8 段・4 方向)の割合の 2 乗の和。一様なら 1|相邻灰度对(8 级、4 方向)比例平方和;均匀时为 1|相鄰灰階對(8 級、4 方向)比例平方和;均勻時為 1|이웃 밝기 쌍(8단계, 4방향) 비율의 제곱합; 균일하면 1|Summe der quadrierten Anteile benachbarter Grauwertpaare (8 Stufen, 4 Richtungen): einfarbig 1|पड़ोसी धूसर स्तर जोड़ों (8 स्तर, 4 दिशाएँ) के अंशों के वर्गों का योग; एकसमान के लिए 1
texture_contrast|mean squared difference of neighbouring grey levels|隣り合う濃さの段の差の 2 乗の平均|相邻灰度级差的均方|相鄰灰階級差的均方|이웃 밝기 단계 차이의 제곱 평균|mittlere quadrierte Differenz benachbarter Graustufen|पड़ोसी धूसर स्तरों के अंतर के वर्ग का औसत
texture_correlation|correlation of neighbouring grey levels|隣り合う濃さの段の相関|相邻灰度级的相关系数|相鄰灰階級的相關係數|이웃 밝기 단계의 상관|Korrelation benachbarter Graustufen|पड़ोसी धूसर स्तरों का सहसंबंध
texture_homogeneity|mean of 1 / (1 + difference) of neighbouring grey levels: 1 when neighbours are equal|隣り合う濃さの段の 1 ÷ (1 + 差) の平均。隣が同じなら 1|相邻灰度级 1 ÷ (1 + 差) 的平均值;相邻相等时为 1|相鄰灰階級 1 ÷ (1 + 差) 的平均值;相鄰相等時為 1|이웃 밝기 단계의 1 ÷ (1 + 차이)의 평균; 이웃이 같으면 1|Mittel von 1 / (1 + Differenz) benachbarter Graustufen: 1 bei gleichen Nachbarn|पड़ोसी धूसर स्तरों के 1 ÷ (1 + अंतर) का औसत; पड़ोसी समान हों तो 1
pattern_distance_center|distance between the centres of the region and of the sample|領域と見本の重心の距離|区域与样本重心之间的距离|區域與樣本重心之間的距離|영역과 표본의 중심 사이 거리|Abstand zwischen den Mitten von Bereich und Muster|क्षेत्र और नमूने के केंद्रों की दूरी
pattern_distance|smallest distance between the border pixels of the two|両者の縁の画素の最小の距離|两者边缘像素的最小距离|兩者邊緣像素的最小距離|둘의 가장자리 화소 사이 최소 거리|kleinster Abstand der Randpixel beider|दोनों के किनारे पिक्सेल की न्यूनतम दूरी
pattern_distance_max|the same with a diagonal step counted as 1 (maximum norm)|同じ物で、斜めの 1 歩も 1 と数える(最大値ノルム)|同上,斜向一步也计为 1(最大范数)|同上,斜向一步也計為 1(最大範數)|같은 값이나 대각선 한 걸음도 1로 셈(최대 노름)|dasselbe, ein Diagonalschritt zählt 1 (Maximumnorm)|वही, पर तिरछा कदम भी 1 गिना जाता है (अधिकतम मानक)
pattern_overlap|area common to the region and the sample|領域と見本の重なりの面積|区域与样本的重叠面积|區域與樣本的重疊面積|영역과 표본이 겹치는 넓이|gemeinsame Fläche von Bereich und Muster|क्षेत्र और नमूने का साझा क्षेत्रफल
pattern_overlap_share|this area / area of the region (HALCON gives percent)|その面積 ÷ 領域の面積(HALCON は %)|该面积 ÷ 区域面积(HALCON 用百分数)|該面積 ÷ 區域面積(HALCON 用百分數)|그 넓이 ÷ 영역 넓이(HALCON은 %)|diese Fläche / Fläche des Bereichs (HALCON: Prozent)|यह क्षेत्रफल ÷ क्षेत्र का क्षेत्रफल (HALCON प्रतिशत देता है)
pattern_fits|the sample can be moved, without turning, so that it lies inside|見本を回さずに動かして、中に収められる|样本不旋转平移后可放入其中|樣本不旋轉平移後可放入其中|표본을 돌리지 않고 옮겨 안에 넣을 수 있음|das Muster passt, ohne Drehen verschoben, hinein|नमूना बिना घुमाए खिसकाकर भीतर रखा जा सकता है
pattern_covers|share of the region that the moved sample can reach (opening; HALCON gives percent)|動かした見本が届く部分の割合(オープニング。HALCON は %)|平移的样本能覆盖的区域比例(开运算;HALCON 用百分数)|平移的樣本能覆蓋的區域比例(開運算;HALCON 用百分數)|옮긴 표본이 닿는 영역의 비율(열림 연산; HALCON은 %)|Anteil des Bereichs, den das verschobene Muster erreicht (Öffnung; HALCON: Prozent)|क्षेत्र का वह भाग जहाँ खिसकाया नमूना पहुँचता है (ओपनिंग; HALCON प्रतिशत देता है)
"""

# The moments differ only by their formula: one sentence per kind, the formula put in.
_KINDS = {
    "sum": ("sum over the pixel centres of {}", "画素の中心についての {} の合計", "对像素中心求和:{}", "對像素中心求和:{}", "화소 중심에 대한 {}의 합",
            "Summe über die Pixelmitten von {}", "पिक्सेल केंद्रों पर {} का योग"),
    "scaled": ("{}", "{}", "{}", "{}", "{}", "{}", "{}"),
    "scaled_turns": ("{}; the same at any size, but changes when the region is turned", "{}。大きさには不変。回すと変わる", "{};大小改变时不变,旋转后会改变",
                     "{};大小改變時不變,旋轉後會改變", "{}; 크기에는 불변이지만 돌리면 달라짐", "{}; gleich bei jeder Größe, ändert sich aber beim Drehen",
                     "{}; आकार बदलने पर समान, पर घुमाने पर बदलता है"),
    "third_turns": ("{}; still changes with the size (1 / length), and when the region is turned", "{}。大きさでも変わり(長さに反比例)、回しても変わる",
                    "{};仍随大小改变(与长度成反比),旋转后也会改变", "{};仍隨大小改變(與長度成反比),旋轉後也會改變", "{}; 크기에 따라 달라지고(길이에 반비례) 돌려도 달라짐",
                    "{}; ändert sich mit der Größe (1 / Länge) und beim Drehen", "{}; आकार के साथ (1 / लंबाई) और घुमाने पर भी बदलता है"),
    "axis": ("{} of the matrix of moments_m20, m11, m02", "moments_m20・m11・m02 の行列の{}", "moments_m20、m11、m02 矩阵的{}", "moments_m20、m11、m02 矩陣的{}",
             "moments_m20, m11, m02 행렬의 {}", "{} der Matrix aus moments_m20, m11, m02", "moments_m20, m11, m02 आव्यूह का {}"),
    "affine": ("affine moment invariant I{} of Flusser and Suk, not scaled", "Flusser と Suk のアフィン不変量 I{}(大きさで割らない)", "Flusser 与 Suk 的仿射不变矩 I{}(未归一化)",
               "Flusser 與 Suk 的仿射不變矩 I{}(未正規化)", "Flusser와 Suk의 아핀 불변 모멘트 I{}(크기로 나누지 않음)",
               "affine Momentinvariante I{} nach Flusser und Suk, nicht normiert", "Flusser और Suk का एफ़ाइन अपरिवर्ती I{}, बिना मापन"),
    "affine_scaled": ("{}: the same for any stretched, sheared or turned copy", "{}。伸ばす・ずらす・回しても同じ", "{};拉伸、剪切或旋转后不变", "{};拉伸、剪切或旋轉後不變",
                      "{}; 늘이거나 기울이거나 돌려도 같음", "{}: gleich für jede gestreckte, gescherte oder gedrehte Kopie", "{}; खींचने, तिरछा करने या घुमाने पर भी समान"),
    "hu": ("invariant number {} of Hu: the same when moved, turned or scaled; from the pixel centres",
           "Hu の不変量の {} 番。動かす・回す・拡大しても同じ。画素の中心で計算",
           "Hu 的第 {} 个不变矩;平移、旋转、缩放后不变；按像素中心计算",
           "Hu 的第 {} 個不變矩;平移、旋轉、縮放後不變；按像素中心計算",
           "Hu의 {}번째 불변량; 옮기거나 돌리거나 확대해도 같음; 화소 중심으로 계산",
           "Invariante Nummer {} von Hu: gleich beim Verschieben, Drehen, Skalieren; aus den Pixelmitten",
           "Hu का अपरिवर्ती क्रमांक {}; खिसकाने, घुमाने या मापन पर समान; pixel के केंद्रों से"),
}
_EIGEN = {"ia": ("larger eigenvalue", "大きい固有値", "较大特征值", "較大特徵值", "큰 고윳값", "größerer Eigenwert", "बड़ा अभिलक्षणिक मान"),
          "ib": ("smaller eigenvalue", "小さい固有値", "较小特征值", "較小特徵值", "작은 고윳값", "kleinerer Eigenwert", "छोटा अभिलक्षणिक मान")}


def _moment_texts() -> dict:
    out = {}
    for p, q in ((1, 1), (2, 0), (0, 2), (2, 1), (1, 2), (0, 3), (3, 0)):
        formula = " ".join("(%s - %s_c)%s" % (v, v, "^%d" % k if k > 1 else "") for v, k in (("row", p), ("col", q)) if k)
        out["moments_m%d%d" % (p, q)] = [t.format(formula) for t in _KINDS["sum"]]
        out["moments_m%d%d_invar" % (p, q)] = [t.format("moments_m%d%d / area^%d (area in pixels)" % (p, q, p + q)) for t in _KINDS["scaled_turns" if p + q == 2 else "third_turns"]]
    for k, words in _EIGEN.items():
        out["moments_" + k] = [t.format(w) for t, w in zip(_KINDS["axis"], words)]
    out["moments_phi1"] = [t.format("(m20 + m02) / area^2") for t in _KINDS["scaled"]]
    out["moments_phi2"] = [t.format("((m20 - m02)^2 + 4 m11^2) / area^4") for t in _KINDS["scaled"]]
    for i, power in enumerate((4, 10, 7, 11), 1):
        out["moments_i%d" % i] = [t.format(i) for t in _KINDS["affine"]]
        out["moments_psi%d" % i] = [t.format("moments_i%d / area^%d" % (i, power)) for t in _KINDS["affine_scaled"]]
    for i in range(1, 8):
        out["hu%d" % i] = [t.format(i) for t in _KINDS["hu"]]
    return out


_TEXTS: dict = {**{line.split("|")[0]: line.split("|")[1:] for line in _TEXT.strip().splitlines()}, **_moment_texts()}


def item_text(name: str, lang: str = "en") -> str:
    """The definition of an item in one line."""
    return _TEXTS[name][LANGUAGES.index(lang)]
