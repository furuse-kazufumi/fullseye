# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Does a click name what is seen there?

    python pointing.py --start "VIEWER {endpoint}"

The truth comes from the picture that the viewer draws, not from its numbers. Each pixel of a test picture tells its own x, y by its colour, so the pixel
that is seen under a click is known at every zoom. Of a flat plate in space the outline is measured in the drawing to a small part of a pixel; it tells
which point of the plate lies under the middle of a pixel. The viewer needs the input for tests (section 8 of the protocol).
"""
import argparse
import base64
import io
import json
import math
import shlex
import sys
import time
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import contract  # noqa: E402

WIDE, HIGH = 500, 400
#: A click on the plate may be so far beside the truth, in pixels of the window. What the measurement itself gets wrong is below 0.02.
MOST = 0.05


class Talk:
    def __init__(self, command):
        self.viewer = contract.Viewer(command)
        self.viewer.start()

    def ask(self, header, arrays=()):
        body = b"".join(a.tobytes() for a in arrays)
        line = contract.Line(self.viewer.endpoint)
        try:
            line.send(json.dumps({"v": 1, "owner": self.viewer.owner("a", "A"), **header, "bytes": len(body)}).encode() + b"\n" + body)
            answer = line.answer()[0]
        finally:
            line.close()
        if "error" in answer:
            raise SystemExit(answer["error"])
        return answer

    def show(self, name, kind, meta, arrays, place):
        about = [{"dtype": a.dtype.str, "shape": list(a.shape)} for a in arrays]
        self.ask({"do": "show", "window": name, "place": place, "item": {"kind": kind, "label": "", "meta": meta, "arrays": about}}, arrays)

    def drawing(self, name):
        """The drawing area without what is laid over it."""
        from PIL import Image
        self.ask({"do": "windows", "action": "overlays", "window": name, "what": "none"})
        png = self.ask({"do": "grab", "window": name})["png"]
        self.ask({"do": "windows", "action": "overlays", "window": name, "what": "all"})
        return np.array(Image.open(io.BytesIO(base64.b64decode(png))).convert("RGB")).astype(int)

    def facts(self, name):
        return next(w for w in self.ask({"do": "windows", "action": "list"})["windows"] if w["name"] == name)

    def click(self, name, x, y):
        self.ask({"do": "input", "token": self.viewer.token, "window": name, "pixel": [int(x), int(y)]})
        return self.facts(name).get("marked") or {}


def places():
    """A picture whose colours tell x and y."""
    y, x = np.mgrid[:HIGH, :WIDE]
    return np.stack([x % 256, y % 256, (x // 256) * 60 + (y // 256) * 120], -1).astype(np.uint8)


def picture(talk, clicks, random):
    """-> (number of clicks, those that named another pixel than the one that is seen)"""
    code, wrong, count, before = places(), [], 0, None           # the mark stays when the zoom changes
    talk.show("code", "picture", {"type": "uint8", "low": 0, "high": 255}, [code], [0, 0, 560, 470])
    for zoom in (1, 1.5, 2, 3.7, 8, 33.3):
        for at in ((0, 0), (WIDE - 1, HIGH - 1), (251.3, 199.7)):
            talk.ask({"do": "windows", "action": "zoom", "window": "code", "zoom": zoom, "at": list(at)})
            seen = talk.drawing("code")
            tens = np.round(seen[..., 2] / 60).astype(int)
            x, y = np.minimum(seen[..., 0] + 256 * (tens % 2), WIDE - 1), np.minimum(seen[..., 1] + 256 * (tens // 2), HIGH - 1)
            there = (seen == code[y, x]).all(-1)
            there[:40] = there[:, -40:] = False                  # a button may stand there
            whole = there.copy()                                 # the tip after the first click may have the colour of a pixel by chance:
            for down in range(-2, 3):                            # all round the place it must be picture too
                for aside in range(-2, 3):
                    whole &= np.roll(there, (down, aside), (0, 1))
            there = whole
            edge = there.copy()                                  # where another pixel of the picture begins, a small error is seen
            edge[1:-1, 1:-1] &= ((x[1:-1, 1:-1] != x[1:-1, :-2]) | (x[1:-1, 1:-1] != x[1:-1, 2:])) & ((y[1:-1, 1:-1] != y[:-2, 1:-1]) | (y[1:-1, 1:-1] != y[2:, 1:-1]))
            spots = np.argwhere(edge)
            for row, col in spots[random.integers(0, len(spots), clicks)]:
                true = [int(x[row, col]), int(y[row, col])]
                if before and max(abs(true[0] - before[0]), abs(true[1] - before[1])) * zoom <= 8:
                    # a click on the mark, or right beside it, takes it away
                    continue
                before, count = true, count + 1
                told = talk.click("code", col, row).get("point")
                if told != true:
                    wrong.append({"zoom": zoom, "click": [int(col), int(row)], "seen": true, "told": told})
                    before = told
            talk.ask({"do": "input", "token": talk.viewer.token, "window": "code", "keys": ["shift"], "pixel": [200, 200]})
    return count, wrong


def outline(seen, near):
    """The corners of the plate in the drawing: lines through the places where each row or column begins to be covered."""
    ground, middle = seen[2, 2], near.mean(0)
    full = seen[int(middle[1]), int(middle[0])] - ground
    cover, sides = np.clip((seen - ground) @ full / (full @ full), 0, 1), []
    for a, b in zip(near, np.roll(near, -1, 0)):
        k = 0 if abs(b[1] - a[1]) > abs(b[0] - a[0]) else 1
        low, high = sorted((a[1 - k], b[1 - k]))
        along, across = [], []
        for s in range(int(low) + 8, int(high) - 8):
            e = a[k] + (s + 0.5 - a[1 - k]) / (b[1 - k] - a[1 - k]) * (b[k] - a[k])
            line = cover[s, int(e) - 6:int(e) + 7] if k == 0 else cover[int(e) - 6:int(e) + 7, s]
            behind = line[-1] > line[0]                          # the plate is on the side of the larger numbers
            along.append(s + 0.5)
            across.append(int(e) - 6 + (13 - line.sum() if behind else line.sum()))
        sides.append((k, np.polyfit(along, across, 1)))
    out = []
    for i in range(len(near)):
        rows, right = [], []
        for k, (slope, start) in (sides[i - 1], sides[i]):
            rows.append([1, -slope] if k == 0 else [-slope, 1])
            right.append(start)
        out.append(np.linalg.solve(rows, right))
    return np.array(out)


def plate(talk, clicks, random, yaw, pitch):
    """-> how far beside the truth the clicks on a sloping plate are, in pixels of the window (right, down)"""
    corners = np.array([[x, y, 0.3 * x - 0.2 * y] for x, y in ((-10, -7.5), (10, -7.5), (10, 7.5), (-10, 7.5))], "<f4")
    a, b = math.radians(yaw), math.radians(pitch)
    right, away = np.array([math.cos(a), -math.sin(a), 0]), np.array([math.sin(a) * math.cos(b), math.cos(a) * math.cos(b), -math.sin(b)])
    flat = np.c_[corners @ right, corners @ np.cross(away, right)]
    name = "plate%g" % yaw
    meta = {"what": "mesh", "arrays": ["xyz", "faces"], "origin": [0, 0, 0], "size": np.ptp(corners, 0).astype(float).tolist(), "up": "z", "unit": "", "colour": "one",
            "color": [200, 200, 200], "points": 4, "triangles": 2, "by_face": False}
    talk.show(name, "3d", meta, [corners, np.array([[0, 1, 2], [0, 2, 3]], "<u4")], [0, 0, 670, 530])
    talk.ask({"do": "input", "token": talk.viewer.token, "window": name, "what": "drag", "at": [200, 200], "to": [230, 200]})      # the hint for the mouse goes
    talk.ask({"do": "windows", "action": "zoom", "window": name, "yaw": yaw, "pitch": pitch, "zoom": 0.6})
    talk.drawing(name)
    time.sleep(0.8)                                              # at rest it is drawn once more, with smooth edges
    seen = talk.drawing(name)
    seen[:130, -130:] = seen[2, 2]                               # the cube
    rows, cols = np.nonzero(np.abs(seen - seen[2, 2]).sum(2) > 12)
    scale = (cols.max() + 1 - cols.min()) / np.ptp(flat[:, 0])
    near = outline(seen, flat * scale + [cols.min() - flat[:, 0].min() * scale, rows.min() - flat[:, 1].min() * scale])
    known = np.c_[flat, np.ones(4)]
    to_window = np.linalg.lstsq(known, near, rcond=None)[0]
    if np.abs(known @ to_window - near).max() > 0.05:
        raise SystemExit("the outline of the plate is not clear in the drawing")
    errors = []
    for u, v in random.uniform(0.05, 0.95, (clicks, 2)):
        x, y = np.floor((near[0] * (1 - u) + near[1] * u) * (1 - v) + (near[3] * (1 - u) + near[2] * u) * v)
        point = np.array(talk.click(name, x, y)["point"])
        errors.append(np.array([point @ right, point @ np.cross(away, right), 1]) @ to_window - [x + 0.5, y + 0.5])
    return np.array(errors)


def check(command, clicks=12):
    """What is wrong, in sentences; nothing when a click names what is seen."""
    talk, random, out = Talk(command), np.random.default_rng(4), []
    try:
        count, wrong = picture(talk, clicks, random)
        print("picture: %d of %d clicks name another pixel than the one that is seen" % (len(wrong), count))
        out += ["zoom %(zoom)s, click %(click)s: seen is %(seen)s, told is %(told)s" % w for w in wrong]
        for yaw, pitch in ((3, 90), (24, 41), (330, 60)):
            error = plate(talk, clicks, random, yaw, pitch)
            print("plate, yaw %g, pitch %g: beside the truth by %+.3f right, %+.3f down (mean), at most %.3f pixels" % (yaw, pitch, *error.mean(0), np.abs(error).max()))
            if np.abs(error).max() > MOST:
                out.append("yaw %g, pitch %g: up to %.3f pixels beside the truth" % (yaw, pitch, np.abs(error).max()))
    finally:
        talk.viewer.close()
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--start", required=True)
    found = check(shlex.split(parser.parse_args().start))
    for sentence in found[:12]:
        print("  " + sentence)
    sys.exit(bool(found))
