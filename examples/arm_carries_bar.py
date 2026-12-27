"""What the arm holds counts: a 300 mm bar is carried through a gate that is narrower than the bar is long.

    python examples/arm_carries_bar.py                # prints both ways and what they hit
    python examples/arm_carries_bar.py --out here     # picture and GIF, both side by side (needs matplotlib and Pillow)

Twice the same job, a Universal Robots UR5e with a Robotiq 2F-85 (dimensions as in arm_picks_box.py). First the way is looked for as
if the hand were empty: it is short, and the bar runs into a post. Then the bar is a part of the arm (``arm_grasp``), with room for a
grip that is 2 mm and 2 degrees off: now the arm turns the bar and goes through. Calculation only, nothing is sent to a robot; the weight
of the bar is not looked at. On a real arm, collisions with everything in the cell and the safety functions have to be checked separately.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(1, str(Path(__file__).resolve().parent))

from arm_picks_box import LENGTH, _at, _patches, along, gripper, lifted  # noqa: E402
from arm_writes_text import _rod  # noqa: E402
from armcell import arm_grasp, arm_release, arm_with_rods  # noqa: E402
from armkin import _nearest_turns, arm_fk, arm_ik, arm_preset, arm_with_tool  # noqa: E402
from armplan import arm_free_path, arm_motion_clearance  # noqa: E402

BAR = (0.30, 0.04, 0.04)                               # m
GATE, HIGH = 0.24, 0.62                                # m, between the posts, and their height
SLIP = {"slip_m": 0.002, "slip_deg": 2.0}
CLEAR = 0.005
FROM, TO = _at(.52, -.30, .02), _at(.52, .30, .02)     # the middle of the bar, on the table, across the way


def plan(seed: int = 0) -> dict:
    """Both ways: ``blind`` (the hand taken as empty) and ``seen`` (the bar as a part of the arm)."""
    cell = {"table": {"plane": np.eye(4)}}
    for k, x in enumerate((-1, 1)):
        cell["post %d" % (k + 1)] = {"box": (.04, .04, HIGH), "pose": _at(.52 + x * (GATE + .04) / 2, 0, HIGH / 2)}
    arm = arm_with_tool(arm_preset("ur5e"), LENGTH)
    hand = arm_with_rods(arm, gripper(BAR[1]))
    pads = [n for n in gripper(BAR[1]) if "pad" in n]
    # the jaws close on the 40 mm side; the hand points straight down
    G = np.eye(4)
    G[:3, :3] = np.array([[0, 1, 0], [1, 0, 0], [0, 0, -1.0]])
    start = arm_ik(arm, FROM @ G)["q_rad"]
    start = start[~np.isnan(start[:, 0])]
    start = _nearest_turns(arm, start, np.radians([150.0, -90, 100, -100, -90, 0]))
    start = start[np.argmin(np.abs(start - np.radians([150.0, -90, 100, -100, -90, 0])).sum(axis=1))]
    skip = [("base", "table")]
    free = {"tool_radius_m": 1e-4}
    g = arm_grasp(hand, {**cell, "bar": {"box": BAR, "pose": FROM}}, "bar", start, touch=pads, **SLIP)
    up = along(arm, start, lifted(FROM @ G, np.linspace(0, .12, 13)[1:]))
    lift = arm_motion_clearance(g["arm"], up, things=g["things"], leave_out=skip, leaving=[("bar", "table")], **free)
    goals, downs = [], []
    for turn in (0, math.pi):                          # the bar is the same both ways round
        T = TO @ _at(0, 0, 0, turn) @ G
        for q in arm_ik(arm, T)["q_rad"]:
            if np.isnan(q).any():
                continue
            way = along(arm, _nearest_turns(arm, q[None], start)[0], lifted(T, np.linspace(0, .12, 13)[1:]))
            if way is not None:
                goals.append(way[-1]), downs.append(way[::-1])
    out = {"arm": arm, "hand": hand, "full": g["arm"], "cell": cell, "start": start, "up": up, "lift": lift, "free": free, "skip": skip, "ways": {}}
    for name, who in (("blind", hand), ("seen", g["arm"])):
        r = arm_free_path(who, up[-1], np.array(goals), clearance_m=CLEAR, things=g["things"], leave_out=skip, seed=seed, **free)
        if not r["ok"]:
            raise SystemExit("%s: no way found (%s)" % (name, r["why"]))
        real = arm_motion_clearance(g["arm"], r["q_rad"], things=g["things"], leave_out=skip, **free)      # with the bar, in any case
        out["ways"][name] = {"path": r, "real": real, "down": downs[r["goal"]]}
    down = out["ways"]["seen"]["down"]
    out["into"] = arm_motion_clearance(g["arm"], down[::-1], things=g["things"], leave_out=skip, leaving=[("bar", "table")], **free)
    put = arm_release(g["arm"], g["things"], "bar", down[-1])
    out["put"] = put["things"]["bar"]["pose"]
    return out


def turned(p: dict, q) -> np.ndarray:
    """How far the bar is turned from lying across the way, in degrees, 0 to 90, for rows of joint values."""
    along_bar = arm_fk(p["arm"], q)["tip"][:, :3, 1]   # the jaws close along x of the tip, the bar lies along y
    return np.degrees(np.arctan2(np.linalg.norm(along_bar[:, 1:], axis=1), np.abs(along_bar[:, 0])))


def report(p: dict) -> None:
    held = p["full"]["attached"]["bar"]
    print("bar %.0f mm, gate %.0f mm; the bar is %d rods, up to %.1f mm larger than it is, and up to %.1f mm more for a grip that is off" % (
        BAR[0] * 1e3, GATE * 1e3, len(held["rods"]), held["oversize_m"] * 1e3, held["slip_extra_m"] * 1e3))
    print("  lifted from the table: nowhere below %.1f mm" % (p["lift"]["proved_m"] * 1e3))
    for name, text in (("blind", "looked for with an empty hand"), ("seen", "looked for with the bar")):
        w = p["ways"][name]
        print("  %-30s believed %5.1f mm; with the bar %6.1f mm (%s); largest turn of the bar %.0f deg" % (
            text, w["path"]["proved_m"] * 1e3, w["real"]["gap_m"] * 1e3, " - ".join(w["real"]["parts"]), turned(p, w["path"]["q_rad"]).max()))
        for n in w["path"]["notes"]:
            if "arm holds" in n:
                print("    note: " + n)
    print("  set down: nowhere below %.1f mm" % (p["into"]["proved_m"] * 1e3))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=0, help="another path")
    ap.add_argument("--label-font", help="font file for Japanese labels; without it they are English")
    ap.add_argument("--out", type=Path, help="folder for arm_carries_bar.png and .gif (needs matplotlib and Pillow)")
    a = ap.parse_args()
    p = plan(a.seed)
    report(p)
    if a.out:
        pictures(p, a.label_font, a.out)


if __name__ == "__main__":
    main()
