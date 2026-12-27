"""Judging a part's colour when the light changes: card in the picture -> correction -> colour difference -> the width left.

    python examples/color_inspection_under_changing_light.py [--png out.png]

A painted part, a good one and one with a wrong paint, is photographed next to a grey card (reflectance 0.5) by a
camera with three broad sensitivities, under the light the limit was set in, then dimmer daylight and an incandescent
lamp. Everything is computed wavelength by wavelength, so the truth is known. Three ways to judge "Delta E 2000 to the
good colour is at most 3":

1. no correction;
2. the card: ``illuminant_estimate(reference=)`` + ``white_balance(card_value=)``. It takes out the colour of the light
   and the exposure. It cannot take out the lamp's spectrum: other good paints are photographed with it to see how much is
   left under that lamp, and a part within that width of the limit is not judged but sent to a second look;
3. the card and a known good part under the same light: what is left mostly cancels.

EXTEND: replace ``photograph`` by your camera. Measure ``width`` on good parts of your own, once per type of lamp.
"""
from __future__ import annotations

import argparse
import os
import sys
import warnings

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from colorconstancy import illuminant_estimate, white_balance  # noqa: E402
from gfx2d import linear_to_srgb  # noqa: E402
from imgmetrics import delta_e_2000, rgb_to_lab  # noqa: E402

NM = np.arange(400.0, 701.0, 5.0)
LIMIT = 3.0                    # Delta E 2000
CARD = 0.5                     # the card's reflectance


def bump(centre, width):
    return np.exp(-0.5 * ((NM - centre) / width) ** 2)


def black_body(kelvin):
    x = NM * 1e-9
    s = x ** -5 / (np.exp(1.438777e-2 / (x * kelvin)) - 1.0)
    return s / s[np.argmin(np.abs(NM - 560))]


#: name -> (spectrum, exposure). The limit was set under the first one.
LIGHTS = {"daylight 6500 K": (black_body(6500), 1.0),
          "daylight 5000 K, 30 % dimmer": (black_body(5000), 0.7),
          "incandescent 2856 K": (black_body(2856), 0.8)}
CAMERA = np.stack([bump(600, 35), bump(540, 38), bump(455, 28)], axis=1)
CAMERA = CAMERA / (CAMERA * black_body(6500)[:, None]).sum(0)          # the first light is white

GOOD = 0.10 + 0.45 * bump(470, 45) + 0.10 * bump(690, 40)              # a blue paint
WRONG = 0.10 + 0.45 * bump(484, 45) + 0.10 * bump(690, 40)             # its hue is off towards green
OTHER_GOOD = [0.08 + a * bump(c, w) for a, c, w in ((0.5, 460, 35), (0.4, 480, 50), (0.45, 520, 40), (0.6, 640, 45),
                                                     (0.5, 600, 60), (0.3, 440, 60), (0.5, 560, 80), (0.35, 500, 60))]


def photograph(paint, light, seed):
    """sRGB picture, 60 x 120: the part on the left, the grey card on the right -> (picture, mask of the card)."""
    spectrum, exposure = LIGHTS[light]
    lin = np.zeros((60, 120, 3))
    lin[:, :70] = (paint * spectrum) @ CAMERA
    lin[:, 70:] = (CARD * spectrum) @ CAMERA
    lin = lin * exposure * 0.75 + np.random.default_rng(seed).normal(0, 0.003, lin.shape)
    card = np.zeros(lin.shape[:2], bool)
    card[8:52, 80:112] = True                                          # inside the card, away from its edge
    return linear_to_srgb(np.clip(lin, 0, 1)), card


def part_lab(picture):
    return rgb_to_lab(picture)[10:50, 10:60].reshape(-1, 3).mean(0)


def corrected(picture, card):
    light = illuminant_estimate(picture, reference=card)
    if not light["for_pass_fail"]:
        raise RuntimeError("photograph again: " + light["notes"][0])
    return white_balance(picture, light, card_value=CARD * 0.75)


def difference(a, b):
    return float(delta_e_2000(part_lab(a), part_lab(b)))


def run():
    """-> rows (light, part, plain, card, width, verdict, against a good part under the same light, pictures)."""
    first = next(iter(LIGHTS))
    good_plain, _ = photograph(GOOD, first, 0)
    good_card = corrected(*photograph(GOOD, first, 0))
    rows = []
    for k, light in enumerate(LIGHTS):
        # what the card leaves under this lamp, on other good paints: the largest of them
        width = max(difference(corrected(*photograph(q, light, 100 + 20 * k + i)),
                               corrected(*photograph(q, first, 200 + i))) for i, q in enumerate(OTHER_GOOD))
        same = corrected(*photograph(GOOD, light, 50 + k))
        for name, paint in (("good", GOOD), ("wrong", WRONG)):
            pic, card = photograph(paint, light, 10 * k + (name == "wrong") + 1)
            fixed = corrected(pic, card)
            d = difference(fixed, good_card)
            verdict = "pass" if d + width <= LIMIT else "fail" if d - width > LIMIT else "second look"
            rows.append(dict(light=light, part=name, plain=difference(pic, good_plain), card=d, width=width,
                             verdict=verdict, same_light=difference(fixed, same), picture=pic, fixed=fixed))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--png", default="", help="write the pictures before (top) and after (bottom)")
    a = ap.parse_args(argv)
    rows = run()
    print("limit: Delta E 2000 <= %g\n" % LIMIT)
    print("%-30s %-6s %8s %6s %11s %-12s %11s" % ("light", "part", "no card", "card", "width left", "verdict",
                                                  "same light"))
    for r in rows:
        print("%-30s %-6s %8.1f %6.1f %11s %-12s %6.1f %s" % (
            r["light"], r["part"], r["plain"], r["card"], "+-%.1f" % r["width"], r["verdict"], r["same_light"],
            "pass" if r["same_light"] <= LIMIT else "fail"))
    # without a card the module says so instead of letting the number through
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        guess = illuminant_estimate(rows[-1]["picture"], tiles=1)
        white_balance(rows[-1]["picture"], guess)
    print("\nwithout a card: for_pass_fail = %s; %s" % (guess["for_pass_fail"], w[0].message))
    if a.png:
        from PIL import Image
        sheet = np.concatenate([np.concatenate([r[k] for r in rows], 1) for k in ("picture", "fixed")], 0)
        Image.fromarray(np.round(sheet * 255).astype(np.uint8)).save(a.png)
        print("wrote", a.png)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
