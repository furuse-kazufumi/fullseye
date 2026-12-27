"""One box out of a jumble: which grips can the arm reach, which is best, and how does it carry the box round a wall into a tray.

    python examples/arm_picks_box.py                          # prints what was decided and measured
    python examples/arm_picks_box.py --seed 2 --out here      # picture and GIF (needs matplotlib and Pillow)

Calculation only, nothing is sent to a robot. The arm is a Universal Robots UR5e; the rods it is made of
enclose the maker's published surfaces. The gripper is a Robotiq 2F-85 on its coupling GRP-CPL-062, with the dimensions printed in the
maker's manual (2F-85_2F-140_General_PDF_20210623, figures 5-1, 5-2 and 5-6); see ``robotiq_2f85`` for what is only read off them.
The places of the boxes are taken as known; from a camera they would come with an error that has to be added to the gaps.
On a real arm, collisions with everything in the cell and the safety functions have to be checked separately.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(1, str(Path(__file__).resolve().parent))

from arm_writes_text import _rod  # noqa: E402
from armcell import arm_with_rods  # noqa: E402
from armkin import _nearest_turns, arm_fk, arm_ik, arm_preset, arm_with_tool  # noqa: E402
from armplan import arm_free_path, arm_gripper_clearance, arm_motion_clearance  # noqa: E402
from armreach import arm_reach  # noqa: E402

OPENING = 0.085                                        # m
LENGTH = 0.014 + 0.1493                                # m, flange to finger tips when open: coupling (16.9 less 2.9 mm), gripper
GRASP = 0.030                                          # m, how far the pads (38 mm long) reach down the side of a box
CLEAR = 0.005                                          # every gap on the way, m
HOME = np.radians([200.0, -90, 90, -90, -90, 0])
TRAY, TRAY_SIZE = np.array([0.42, 0.40]), (0.30, 0.24, 0.10)


def _at(x, y, z, yaw=0.0):
    T = np.eye(4)
    c, s = math.cos(yaw), math.sin(yaw)
    T[:2, :2], T[:3, 3] = [[c, -s], [s, c]], (x, y, z)
    return T


def jumble(seed: int, count: int = 11) -> list:
    """Boxes turned at random, lying on the table or flat on another box: ``(size, pose of the centre)``."""
    rng, out = np.random.default_rng(seed), []

    def corners(size, T, more=0.0):
        k = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) / 2 * (np.array(size[:2]) + more)
        return k @ T[:2, :2].T + T[:2, 3]

    def apart(a, b):
        for P in (a, b):
            for k in range(2):
                u = P[k + 1] - P[k]
                if (a @ u).max() < (b @ u).min() or (b @ u).max() < (a @ u).min():
                    return True
        return False
    for _ in range(4000):
        if len(out) == count:
            break
        size = tuple(rng.choice([0.05, 0.06, 0.07, 0.10], 3, p=[.3, .3, .25, .15]).tolist())
        if len(out) < count - 3:
            T = _at(rng.uniform(.34, .62), rng.uniform(-.40, -.10), size[2] / 2, rng.uniform(0, math.pi))
            level = 0.0
        else:                                          # on top of a larger one, its middle well inside
            below = out[rng.integers(len(out))]
            level = below[1][2, 3] + below[0][2] / 2
            T = _at(*(below[1][:2, 3] + rng.uniform(-.012, .012, 2)), level + size[2] / 2, rng.uniform(0, math.pi))
            if level > .12:
                continue
        mine = corners(size, T, .004)
        if all(apart(mine, corners(s, U)) for s, U in out if abs(U[2, 3] - T[2, 3]) < (s[2] + size[2]) / 2 - 1e-9):
            out.append((size, T))
    return out


def grips(boxes) -> tuple:
    """Grips from above and tilted by 20 degrees, both ways round, on every pair of sides that fits between the fingers."""
    poses, which, across, tilt = [], [], [], []
    for i, (size, T) in enumerate(boxes):
        for k in (0, 1):
            if size[k] > OPENING - .010:
                continue
            for turn in (1, -1):
                for lean in (0, -20, 20):
                    x, z = turn * T[:3, k], np.array([0, 0, -1.0])
                    a = math.radians(lean)
                    z = math.cos(a) * z + math.sin(a) * np.cross(z, x)
                    G = np.eye(4)
                    G[:3, :3] = np.column_stack([x, np.cross(z, x), z])
                    # the tips go forward while they close; then they are GRASP below the top
                    G[:3, 3] = T[:3, 3] + [0, 0, size[2] / 2 - GRASP] - z * robotiq_2f85(size[k])[1]
                    poses.append(G), which.append(i), across.append(k), tilt.append(abs(lean))
    return np.array(poses), {"box": which, "side": across, "tilt": tilt, "top_mm": [round(1e3 * (boxes[i][1][2, 3] + boxes[i][0][2] / 2), 3) for i in which]}


def robotiq_2f85(width: float) -> tuple:
    """Rods that enclose a Robotiq 2F-85 with the pads ``width`` apart, and how far its tips are beyond those of the open one, m.

    Printed in the manual: opening 85 mm, height 149.3 mm open and 162.8 mm closed, width 152.4 and 126.4 mm, pads 38 x 22 x 7.8 mm,
    body 75 mm across and 88 mm high. The axes of the links are read off figures 5-1 and 5-2 to scale, to about 0.3 mm. The pads
    are carried by a parallelogram, so they swing on an arc: this gives both printed heights to 0.1 mm and every width between. The
    pivot of the crank inside the body is not drawn; the one used is as far from the crank pin in both figures, to 0.3 mm.
    """
    pivot, link = np.array([.01265, .0614]), .0572     # (x, z) from the middle of the mounting face
    x = width / 2 + .00735
    pin = np.array([x, pivot[1] + math.sqrt(link ** 2 - (x - pivot[0]) ** 2)])
    tip = pin[1] + .0444
    top = pin + [.0179, -.0066]                        # upper pin of the outer link; its lower one is on a crank about ``crank``
    crank, long, short = np.array([.0306, .0549]), .0442, .0230
    d = crank - top
    n = np.linalg.norm(d)
    a = (long ** 2 - short ** 2 + n ** 2) / (2 * n)
    low = top + a * d / n + math.sqrt(long ** 2 - a ** 2) * np.array([-d[1], d[0]]) / n
    u = (low - top) / long
    heel = low + .0042 * u + .0092 * np.array([-u[1], u[0]])

    def at(p, y, side):
        return side * p[0], y, p[1] - .1493            # seen from the tips of the open gripper
    rods = {"gripper base": ((0, 0, -.014 - .1493), (0, 0, .0363 - .1493), .0375), "gripper body": ((-.022, 0, .062 - .1493), (.022, 0, .062 - .1493), .034)}
    for k, side in ((1, 1), (2, -1)):
        block = np.array([width / 2 + .0135, tip - .034])
        rods["finger %d block" % k] = (at(block, -.010, side), at(block, .010, side), .0120)
        for h, y in (("a", -.0055), ("b", .0055)):
            pad = np.array([width / 2 + .0039, 0])
            rods["finger %d pad %s" % (k, h)] = (at(pad + [0, tip - .036], y, side), at(pad + [0, tip - .0025], y, side), .0072)
        # the finger tip of other makes is thicker at its back (6 mm in the model of MuJoCo Menagerie); not in the figures
        for h, y in (("a", -.0055), ("b", .0055)):
            back = np.array([width / 2 + .0092, 0])
            rods["finger %d back %s" % (k, h)] = (at(back + [0, tip - .036], y, side), at(back + [0, tip - .0025], y, side), .0075)
        rods["finger %d web" % k] = (at(np.array([width / 2 + .0137, tip - .055]), 0, side), at(np.array([width / 2 + .0137, tip - .045]), 0, side), .0090)
        for h, y in (("a", -.009), ("b", .009)):
            rods["finger %d inner link %s" % (k, h)] = (at(pivot, y, side), at(pin, y, side), .0116)
            rods["finger %d outer link %s" % (k, h)] = (at(top, y, side), at(low, y, side), .0131)
            rods["finger %d heel %s" % (k, h)] = (at(top, y, side), at(heel, y, side), .0131)
    return rods, tip - .1493


def gripper(width: float, held=None) -> dict:
    """The rods of the gripper; ``held`` = (size along the jaws, along y, along z; its turn; its centre) adds the part it holds."""
    rods = robotiq_2f85(width)[0]
    if held is not None:                               # rods along y that enclose the part
        size, R, c = held
        cells = [max(1, math.ceil(size[k] / .02)) for k in (0, 2)]
        r = math.hypot(size[0] / cells[0], size[2] / cells[1]) / 2
        for i in range(cells[0]):
            for j in range(cells[1]):
                p = [((i + .5) / cells[0] - .5) * size[0], 0, ((j + .5) / cells[1] - .5) * size[2]]
                e = [c + R @ (np.array(p) + [0, s * size[1] / 2, 0]) for s in (-1, 1)]
                rods["part %d.%d" % (i, j)] = (*[tuple(v) for v in e], r)
    return rods


def along(arm, q, poses) -> np.ndarray | None:
    """Joint values for tip poses close to each other, on the branch of ``q``."""
    out = [q]
    for T in poses:
        a = arm_ik(arm, T)["q_rad"]
        a = _nearest_turns(arm, a[~np.isnan(a[:, 0])], out[-1])
        if not len(a) or np.abs(a - out[-1]).max(axis=1).min() > .3:
            return None
        out.append(a[np.argmin(np.abs(a - out[-1]).max(axis=1))])
    return np.array(out)


def lifted(T, heights):
    out = np.tile(T, (len(heights), 1, 1))
    out[:, 2, 3] += heights
    return out


def plan(seed: int) -> dict:
    boxes = jumble(seed)
    cell = {"table": {"plane": np.eye(4)}, "wall": {"box": (.60, .02, .30), "pose": _at(.50, .12, .15)}}
    a, b, h = TRAY_SIZE
    for k, (x, y, sx, sy) in enumerate(((0, b / 2, a, .008), (0, -b / 2, a, .008), (a / 2, 0, .008, b), (-a / 2, 0, .008, b))):
        cell["tray side %d" % (k + 1)] = {"box": (sx, sy, h), "pose": _at(*(TRAY + [x, y]), h / 2)}
    names = ["box %d" % i for i in range(len(boxes))]
    things = {**cell, **{n: {"box": s, "pose": T} for n, (s, T) in zip(names, boxes)}}
    arm = arm_with_tool(arm_preset("ur5e"), LENGTH)
    # the straight line "tool" of the arm runs between the fingers, where there is nothing
    skip = [("base", "table")]
    free = {"tool_radius_m": 1e-4}
    wide = arm_with_rods(arm, gripper(OPENING))
    T, values = grips(boxes)
    asked = "gap_m > 0.003 and margin_deg > 10 and smallest > 0.03"
    table = arm_reach(wide, T, asked, sort="-smallest", values=values, start_rad=HOME, things=things,
                      leave_out=skip + [("tool", n) for n in names], reasons=len(T), **free)
    kept = sorted(table["poses"].tolist(), key=lambda i: (-values["top_mm"][i], values["tilt"][i]))
    tried = []
    for g in kept:                                     # the highest box first, straight grips before tilted ones
        i, k = values["box"][g], values["side"][g]
        size, B = boxes[i]
        up = np.linspace(0, .12, 25)
        down = along(arm, table["q_rad"][g], lifted(T[g], up[1:]))      # upwards from the grip; driven the other way round
        if down is None:
            tried.append((g, "no straight way down"))
            continue
        near = arm_motion_clearance(wide, down, things=things, leave_out=skip + [("tool", n) for n in names], **free)
        if near["proved_m"] < .002:
            tried.append((g, "way down: %s" % (near["parts"],)))
            continue
        # the part in the frame of the tip: jaws along x, the other side along y
        R = T[g][:3, :3].T @ B[:3, :3]
        c = T[g][:3, :3].T @ (B[:3, 3] - T[g][:3, 3])
        turn = np.eye(3) if k == 0 else np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.0]])
        held = gripper(size[k], ((size[k], size[1 - k], size[2]), R @ turn, c))
        full = arm_with_rods(arm, held)
        # the fingers close on arcs, so in eight steps; only the pads may touch the box
        shapes = [gripper(w) for w in np.linspace(OPENING, size[k], 9)]
        pads = [(n, names[i]) for n in shapes[0] if "pad" in n]
        close = arm_gripper_clearance(arm, down[0], shapes, things=things, leave_out=pads)
        if close["proved_m"] < .001:
            tried.append((g, "closing: %s" % (close["parts"],)))
            continue
        parts = [n for n, *_ in full["body"] if n.startswith("part")]
        rest = {n: x for n, x in things.items() if n != names[i]}
        level = B[2, 3] - size[2] / 2                  # what the box stands on: compared as soon as they are apart
        under = [n for n in names if n in rest and abs(rest[n]["pose"][2, 3] + rest[n]["box"][2] / 2 - level) < 1e-6]
        touch = [(q, n) for q in parts for n in (under if level > 1e-6 else ["table"])]
        lift = arm_motion_clearance(full, down, things=rest, leave_out=skip, leaving=touch, **free)
        if lift["proved_m"] < 0 or any(x["left_at"] is None or x["pressed_m"] for x in lift["leaving"]):
            tried.append((g, "lifting: %s" % (lift["parts"],)))
            continue
        there = arm_free_path(wide, HOME, down[-1], clearance_m=CLEAR, things=things, leave_out=skip, seed=seed, **free)
        if not there["ok"]:
            tried.append((g, "way to the box: %s" % there["why"]))
            continue
        # over the tray, upright as it was, in four turns
        goals, down_on = [], [(q, "table") for q in parts]
        for yaw in np.arange(4) * math.pi / 2:
            for dx in (-.07, 0, .07):
                P = _at(TRAY[0] + dx, TRAY[1], size[2] / 2, yaw)
                goals.append(P @ np.linalg.inv(B) @ T[g])
        low = arm_reach(full, np.array(goals), "gap_m > 0.003 and margin_deg > 5", start_rad=down[-1], sort="move_deg", things=rest,
                        leave_out=skip + down_on, **free)
        for m in low["poses"].tolist():
            drop = along(arm, low["q_rad"][m], lifted(goals[m], up[1:]))
            if drop is None:
                continue
            into = arm_motion_clearance(full, drop, things=rest, leave_out=skip, leaving=down_on, **free)      # driven the other way round
            if into["proved_m"] < 0 or any(x["left_at"] is None or x["pressed_m"] for x in into["leaving"]):
                continue
            put = goals[m] @ np.linalg.inv(T[g]) @ B   # where the box lies then; the fingers open and go up again
            full_tray = {**rest, names[i]: {"box": size, "pose": put}}
            let_go = arm_gripper_clearance(arm, drop[0], shapes[::-1], things=full_tray, leave_out=pads)
            if let_go["proved_m"] < .001:
                continue
            away = arm_motion_clearance(wide, drop, things=full_tray,
                                        leave_out=skip + [("tool", names[i])], **free)
            if away["proved_m"] < .001:
                continue
            carry = arm_free_path(full, down[-1], drop[-1], clearance_m=CLEAR, things=rest, leave_out=skip, seed=seed, **free)
            if carry["ok"]:
                return {"arm": arm, "wide": wide, "full": full, "boxes": boxes, "cell": cell, "T": T, "values": values, "table": table,
                        "grip": g, "box": i, "tried": tried, "near": near, "close": close, "let_go": let_go, "lift": lift, "into": into, "away": away, "put": put, "there": there, "carry": carry,
                        "down": down[::-1], "up": down, "drop": drop[::-1], "asked": asked, "touch": touch, "width": size[k]}
        tried.append((g, "no way into the tray"))
    raise SystemExit("no box can be taken: %s" % tried[:5])


def report(p: dict) -> None:
    t, v = p["table"], p["values"]
    why = [r.split("the best: ")[-1].split(":")[0].split(" =")[0].split("step 1")[-1].strip() for r in t["reasons"].values()]
    print("%d boxes, %d grips; %d can be reached, %d satisfy: %s" % (
        len(p["boxes"]), len(p["T"]), t["table"]["reachable"].sum(), len(t["poses"]), p["asked"]))
    print("  the others: " + ", ".join("%d x %s" % (why.count(w), w) for w in sorted(set(why))))
    g = p["grip"]
    row = {k: t["table"][k][g] for k in ("smallest", "margin_deg", "margin_joint", "gap_m", "gap_between")}
    print("  taken: grip %d on box %d (top at %.0f mm, tilt %d deg): %s" % (
        g, p["box"], v["top_mm"][g], v["tilt"][g], ", ".join("%s %s" % (k, "%.3f" % x if isinstance(x, float) else x) for k, x in row.items())))
    for g, x in p["tried"]:
        print("  given up: grip %d, %s" % (g, x))
    for name, r in (("to the box", p["there"]), ("down", p["near"]), ("closing", p["close"]), ("up with the box", p["lift"]), ("over the wall", p["carry"]), ("into the tray", p["into"]), ("letting go", p["let_go"]), ("away, open", p["away"])):
        print("  %-16s smallest gap %5.1f mm (%s), nowhere below %5.1f mm; %d places" % (
            name, r["gap_m"] * 1e3, " - ".join(r["parts"]), r["proved_m"] * 1e3, r["rows_checked"]))
    far = max(p["lift"]["leaving"], key=lambda x: x["left_at"])
    print("  the box is compared with what it stood on (%s) from %.0f mm above it" % (
        ", ".join(sorted({n for _, n in p["touch"]})), far["left_at"] * 5))
    for n in dict.fromkeys(p["there"]["notes"] + p["carry"]["notes"]):
        if "arm holds" not in n:                       # on the way there it holds nothing, afterwards the box is among the rods
            print("  note: " + n)


# ---------------------------------------------------------------- pictures
def _patches(size, T, step=.035):
    """A box in small patches, so that they can be sorted by distance."""
    faces, normals = [], []
    for k in range(3):
        i, j = (k + 1) % 3, (k + 2) % 3
        u, v = (np.linspace(-.5, .5, max(1, round(size[m] / step)) + 1) * size[m] for m in (i, j))
        for s in (-1, 1):
            G = np.zeros((len(u), len(v), 3))
            G[..., i], G[..., j], G[..., k] = u[:, None], v[None], s * size[k] / 2
            G = G @ T[:3, :3].T + T[:3, 3]
            f = np.stack([G[:-1, :-1], G[1:, :-1], G[1:, 1:], G[:-1, 1:]], 2).reshape(-1, 4, 3)
            faces.append(f), normals.append(np.tile(s * T[:3, k], (len(f), 1)))
    return np.concatenate(faces), np.concatenate(normals)


def story(p: dict) -> list:
    """(joint values, 0 before / 1 holding / 2 let go, opening of the gripper) for the whole job, evenly in the largest joint turn."""
    legs = [(p["there"]["q_rad"], 0), (p["down"], 0), (p["up"], 1), (p["carry"]["q_rad"], 1), (p["drop"], 1), (p["drop"][::-1], 2)]
    out = []
    for q, state in legs:
        s = np.concatenate([[0], np.cumsum(np.abs(np.diff(q, axis=0)).max(axis=1))])
        t = np.linspace(0, s[-1], max(2, round(s[-1] / math.radians(5))))
        if state != (out[-1][1] if out else 0):        # the fingers close, or open
            widths = np.linspace(OPENING, p["width"], 6)[::1 if state == 1 else -1]
            out += [(q[0], state if state == 2 else 0, w) for w in widths]
        out += [(np.array([np.interp(x, s, q[:, j]) for j in range(6)]), state, p["width"] if state == 1 else OPENING) for x in t]
    return out


def draw_scene(ax, p: dict, q, state: int, width: float, trail=None) -> None:
    from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection
    ax.computed_zorder = False
    floor = [[(x, y, 0), (x + .1, y, 0), (x + .1, y + .1, 0), (x, y + .1, 0)] for x in np.arange(-.2, .79, .1) for y in np.arange(-.5, .59, .1)]
    ax.add_collection3d(Poly3DCollection(floor, facecolor="#eef0f2", edgecolor="#d5d9dd", lw=.5, zorder=0))
    light = np.array([.5, -.4, .77])
    F, C = [], []

    def add(f, n, colour):
        F.append(f)
        C.append(np.clip(np.array(colour)[None] * (.55 + .45 * np.clip(n @ light, 0, 1))[:, None], 0, 1))
    arm = arm_with_rods(p["arm"], gripper(width))
    k = arm_fk(arm, q)
    i, G = p["box"], p["T"][p["grip"]]
    for j, (size, T) in enumerate(p["boxes"]):
        if j == i and state:                           # it moves with the tip, then lies where it was let go
            T = k["tip"] @ np.linalg.inv(G) @ T if state == 1 else p["put"]
        add(*_patches(size, T), (.90, .45, .15) if j == i else ((.80, .66, .47), (.72, .57, .40), (.86, .74, .56))[j % 3])
    for n, x in p["cell"].items():
        if "box" in x:
            add(*_patches(x["box"], x["pose"]), (.55, .68, .80) if n == "wall" else (.45, .50, .55))
    frames = np.concatenate([np.eye(4)[None], k["link_poses"]])
    rods = [(n, frames[m][:3, :3] @ a + frames[m][:3, 3], frames[m][:3, :3] @ b + frames[m][:3, 3], r) for n, m, a, b, r in arm["body"]
            if n != "tool"]
    joints = ("shoulder side", "upper arm root", "elbow", "forearm root", "forearm end", "wrist 1", "wrist 2")
    for n, a, b, r in rods:
        X, N = _rod(a, b, r + (.002 if n in joints else 0), 20)
        m = X.mean(axis=1)
        out = m[:, 2] > 0
        for n2, a2, b2, r2 in rods:
            if n2 != n:
                s = np.clip((m - a2) @ (b2 - a2) / max((b2 - a2) @ (b2 - a2), 1e-18), 0, 1)[:, None]
                out &= np.linalg.norm(m - a2 - s * (b2 - a2), axis=1) > r2
        add(X[out], N[out], (.35, .55, .75) if n in joints else (.60, .62, .64) if "pad" in n else (.25, .27, .30) if n[:4] in ("grip", "fing") else (.80, .82, .85))
    ax.add_collection3d(Poly3DCollection(np.concatenate(F), facecolors=np.concatenate(C), edgecolors="none", zorder=4))
    if trail is not None and len(trail) > 1:
        ax.add_collection3d(Line3DCollection(np.stack([trail[:-1], trail[1:]], 1), colors="#d1495b", lw=1.6, zorder=5))
    ax.set(xlim=(-.2, .75), ylim=(-.45, .55), zlim=(0, .75))
    ax.set_box_aspect((.95, 1.0, .75), zoom=1.12)
    ax.view_init(elev=30, azim=18)
    ax.set_axis_off()


def pictures(p: dict, font: str | None, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from PIL import Image
    if font:
        from matplotlib import font_manager
        font_manager.fontManager.addfont(font)
        plt.rcParams["font.family"] = font_manager.FontProperties(fname=font).get_name()

    def say(j, e):
        return j if font else e
    out.mkdir(parents=True, exist_ok=True)
    steps = story(p)
    tips = arm_fk(p["arm"], np.array([q for q, *_ in steps]))["tip"][:, :3, 3]
    hold = np.flatnonzero([s == 1 for _, s, _ in steps])
    t, v = p["table"], p["values"]
    fig = plt.figure(figsize=(16, 9), dpi=100, facecolor="white")
    fig.text(.02, .945, say("ばらばらの箱から 1 つを選び、壁を越えて運ぶ(UR5e と Robotiq 2F-85、計算だけ)", "One box out of a jumble, carried over a wall (UR5e and Robotiq 2F-85, calculation only)"), size=21, weight="bold")
    fig.text(.02, .905, say("つかみ方 %d 通りのうち、届くのは %d、条件を満たすのは %d" % (len(p["T"]), t["table"]["reachable"].sum(), len(t["poses"])),
                            "%d grips: %d can be reached, %d satisfy the condition" % (len(p["T"]), t["table"]["reachable"].sum(), len(t["poses"]))), size=14, color="#444")
    top = hold[int(np.argmax(tips[hold, 2] - 10 * np.abs(tips[hold, 1] - .12)))]
    for x, at, label in ((.0, hold[0], say("つかむ", "grip")), (.33, top, say("壁を越える(赤 = 手先の道)", "over the wall (red: way of the tip)"))):
        ax = fig.add_axes([x, .18, .36, .68], projection="3d")
        draw_scene(ax, p, *steps[at], trail=tips[hold[0]:at + 1])
        fig.text(x + .03, .845, label, size=14)
    c = fig.add_axes([.745, .50, .235, .33])
    ok = np.zeros(len(p["T"]), bool)
    ok[t["poses"]] = True
    gap, room = np.asarray(t["table"]["gap_m"], float) * 1e3, np.asarray(t["table"]["margin_deg"], float)
    c.axvspan(-1000, 3, color="#f3e3e1", lw=0)
    c.scatter(gap[~ok], room[~ok], s=20, color="#9aa3ab", label=say("外れた", "dropped"))
    c.scatter(gap[ok], room[ok], s=24, color="#0b4fa8", label=say("残った", "kept"))
    c.scatter(gap[p["grip"]], room[p["grip"]], s=130, facecolors="none", edgecolors="#d1495b", linewidths=2.2, label=say("選んだ", "taken"))
    c.set(xlabel=say("最小のすき間 [mm](負 = ぶつかる)", "smallest gap [mm] (negative: hits)"), ylabel=say("関節の余裕 [度]", "room in the joints [deg]"),
          xlim=(min(np.nanmin(gap) - 3, -5), np.nanmax(gap) + 9))
    c.set_title(say("届くつかみ方の良し悪し", "The grips that can be reached"), loc="left", size=13)
    c.legend(frameon=False, fontsize=10, loc="lower left", bbox_to_anchor=(0, -.42), ncol=3, handletextpad=.2, columnspacing=1)
    c.spines[["top", "right"]].set_visible(False)
    rows = [(say(*n), r) for n, r in ((("箱の上へ", "to the box"), p["there"]), (("下りる", "down"), p["near"]), (("指を閉じる", "close"), p["close"]), (("持ち上げる", "lift"), p["lift"]),
                                      (("壁を越える", "over the wall"), p["carry"]), (("トレーへ", "into the tray"), p["into"]), (("指を開く", "let go"), p["let_go"]), (("上へ戻る", "up again"), p["away"]))]
    fig.text(.745, .325, say("動きごとの最小のすき間 [mm]", "Smallest gap of each motion [mm]"), size=13)
    fig.text(.985, .298, say("途中も含めた下限", "proved, all the way"), size=10, color="#555", ha="right")
    for j, (n, r) in enumerate(rows):
        fig.text(.745, .272 - .0235 * j, n, size=12)
        fig.text(.90, .272 - .0235 * j, "%.1f" % (r["gap_m"] * 1e3), size=12, ha="right")
        fig.text(.985, .272 - .0235 * j, "%.1f" % (r["proved_m"] * 1e3), size=12, ha="right")
    fig.text(.02, .04, say("箱と、それが乗っている物は、離れた所(3 mm)から先を比べる。腕は製造元の公開の形状、グリッパ(Robotiq 2F-85)は手引きの寸法を包む棒。箱の位置は分かっている物とした。\n"
                           "実機では、衝突と安全の確認が別に要る。",
                           "The box and what it lies on are compared once they are 3 mm apart. The rods enclose the maker's shape of the arm and the printed dimensions of the gripper (Robotiq 2F-85). The places of the boxes are taken as known.\n"
                           "A real arm needs a separate check of collisions and safety."), size=11.5, color="#333", linespacing=1.6)
    fig.savefig(out / "arm_picks_box.png")
    plt.close(fig)
    frames = []
    for k, (q, state, width) in enumerate(steps):
        fig = plt.figure(figsize=(7.2, 5.4), dpi=100, facecolor="white")
        draw_scene(fig.add_axes([-.05, -.05, 1.1, 1.05], projection="3d"), p, q, state, width, tips[hold[0]:min(k, hold[-1]) + 1] if k > hold[0] else None)
        fig.text(.03, .93, say("UR5e + Robotiq 2F-85(計算だけ)", "UR5e + Robotiq 2F-85 (calculation only)"), size=12)
        fig.canvas.draw()
        frames.append(Image.fromarray(np.asarray(fig.canvas.buffer_rgba())[..., :3]))
        plt.close(fig)
    both = Image.new("RGB", (frames[0].width, 2 * frames[0].height))
    both.paste(frames[0], (0, 0))
    both.paste(frames[top], (0, frames[0].height))
    pal = both.quantize(200)
    small = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    small[0].save(out / "arm_picks_box.gif", save_all=True, append_images=small[1:], duration=[90] * (len(small) - 1) + [2000], loop=0, optimize=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=1, help="another jumble, another path")
    ap.add_argument("--label-font", help="font file for Japanese labels; without it they are English")
    ap.add_argument("--out", type=Path, help="folder for arm_picks_box.png and .gif (needs matplotlib and Pillow)")
    a = ap.parse_args()
    p = plan(a.seed)
    report(p)
    if a.out:
        pictures(p, a.label_font, a.out)


if __name__ == "__main__":
    main()
