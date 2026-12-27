"""One box out of a jumble: which grips can the arm reach, which is best, and how does it carry the box round a wall into a tray.

    python examples/arm_picks_box.py                          # prints what was decided and measured
    python examples/arm_picks_box.py --seed 2 --out here      # picture and GIF (needs matplotlib and Pillow)

Calculation only, nothing is sent to a robot. The arm is a Universal Robots UR5e (the maker's published figures; the thickness
of its links is provisional). The gripper opens 85 mm, as a Robotiq 2F-85 does; its length and thickness here are assumed.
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
from armplan import arm_free_path, arm_motion_clearance  # noqa: E402
from armreach import arm_reach  # noqa: E402

OPENING, LENGTH, FINGER = 0.085, 0.150, 0.007          # m; the last two are assumed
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
                    G[:3, 3] = T[:3, 3] + [0, 0, max(size[2] / 2 - .035, -.0)]
                    poses.append(G), which.append(i), across.append(k), tilt.append(abs(lean))
    return np.array(poses), {"box": which, "side": across, "tilt": tilt, "top_mm": [round(1e3 * (boxes[i][1][2, 3] + boxes[i][0][2] / 2), 3) for i in which]}


def gripper(arm, width: float, held=None) -> dict:
    """The arm with a palm and two fingers ``width`` apart; ``held`` = (size along the jaws, along y, along z, centre) of the part."""
    x = width / 2 + FINGER
    rods = {"palm": ((-.02, 0, -.105), (.02, 0, -.105), .035)}
    for name, s in (("finger 1", x), ("finger 2", -x)):
        rods[name] = ((s, 0, -.075), (s, 0, .004), FINGER)
    if held is not None:                               # rods along y that enclose the part
        size, R, c = held
        cells = [max(1, math.ceil(size[k] / .02)) for k in (0, 2)]
        r = math.hypot(size[0] / cells[0], size[2] / cells[1]) / 2
        for i in range(cells[0]):
            for j in range(cells[1]):
                p = [((i + .5) / cells[0] - .5) * size[0], 0, ((j + .5) / cells[1] - .5) * size[2]]
                e = [c + R @ (np.array(p) + [0, s * size[1] / 2, 0]) for s in (-1, 1)]
                rods["part %d.%d" % (i, j)] = (*[tuple(v) for v in e], r)
    return arm_with_rods(arm, rods)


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
    wide = gripper(arm, OPENING)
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
        there = arm_free_path(wide, HOME, down[-1], clearance_m=CLEAR, things=things, leave_out=skip, seed=seed, **free)
        if not there["ok"]:
            tried.append((g, "way to the box: %s" % there["why"]))
            continue
        # the part in the frame of the tip: jaws along x, the other side along y
        R = T[g][:3, :3].T @ B[:3, :3]
        c = T[g][:3, :3].T @ (B[:3, 3] - T[g][:3, 3])
        turn = np.eye(3) if k == 0 else np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.0]])
        full = gripper(arm, size[k], ((size[k], size[1 - k], size[2]), R @ turn, c))
        parts = [n for n, *_ in full["body"] if n.startswith("part")]
        rest = {n: x for n, x in things.items() if n != names[i]}
        touch = [(p, n) for p in parts for n in ["table", *names] if n in rest and (n == "table" or abs(
            boxes[int(n.split()[1])][1][2, 3] + boxes[int(n.split()[1])][0][2] / 2 - (B[2, 3] - size[2] / 2)) < 1e-6)]
        lift = arm_motion_clearance(full, down, things=rest, leave_out=skip + touch, **free)
        if lift["proved_m"] < 0:
            tried.append((g, "lifting: %s" % (lift["parts"],)))
            continue
        # over the tray, upright as it was, in four turns
        goals = []
        for yaw in np.arange(4) * math.pi / 2:
            for dx in (-.07, 0, .07):
                P = _at(TRAY[0] + dx, TRAY[1], size[2] / 2 + .010, yaw)
                goals.append(P @ np.linalg.inv(B) @ T[g])
        low = arm_reach(full, np.array(goals), "gap_m > 0.003 and margin_deg > 5", start_rad=down[-1], sort="move_deg", things=rest,
                        leave_out=skip, **free)
        for m in low["poses"].tolist():
            drop = along(arm, low["q_rad"][m], lifted(goals[m], up[1:]))
            if drop is None:
                continue
            into = arm_motion_clearance(full, drop, things=rest, leave_out=skip, **free)
            if into["proved_m"] < .002:
                continue
            put = goals[m] @ np.linalg.inv(T[g]) @ B   # where the box lies then; the fingers open and go up again
            put[2, 3] -= .010
            away = arm_motion_clearance(wide, drop, things={**rest, names[i]: {"box": size, "pose": put}},
                                        leave_out=skip + [("tool", names[i])], **free)
            if away["proved_m"] < .001:
                continue
            carry = arm_free_path(full, down[-1], drop[-1], clearance_m=CLEAR, things=rest, leave_out=skip, seed=seed, **free)
            if carry["ok"]:
                return {"arm": arm, "wide": wide, "full": full, "boxes": boxes, "cell": cell, "T": T, "values": values, "table": table,
                        "grip": g, "box": i, "tried": tried, "near": near, "lift": lift, "into": into, "away": away, "put": put, "there": there, "carry": carry,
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
    for name, r in (("to the box", p["there"]), ("down", p["near"]), ("up with the box", p["lift"]), ("over the wall", p["carry"]), ("into the tray", p["into"]), ("away, open", p["away"])):
        print("  %-16s smallest gap %5.1f mm (%s), nowhere below %5.1f mm; asked every %.2f deg or closer, %d places" % (
            name, r["gap_m"] * 1e3, " - ".join(r["parts"]), r["proved_m"] * 1e3, r["step_deg"], r["rows_checked"]))
    print("  not compared while lifting: the box with what it stands on (%s)" % ", ".join(sorted({n for _, n in p["touch"]})))
    for n in dict.fromkeys(p["there"]["notes"] + p["carry"]["notes"]):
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
    """(joint values, holding?, has the box been let go?) for the whole job, evenly in the largest joint turn."""
    legs = [(p["there"]["q_rad"], 0), (p["down"], 0), (p["up"], 1), (p["carry"]["q_rad"], 1), (p["drop"], 1), (p["drop"][::-1], 2)]
    out = []
    for q, state in legs:
        s = np.concatenate([[0], np.cumsum(np.abs(np.diff(q, axis=0)).max(axis=1))])
        t = np.linspace(0, s[-1], max(2, round(s[-1] / math.radians(5))))
        out += [(np.array([np.interp(x, s, q[:, j]) for j in range(6)]), state) for x in t]
    return out


def draw_scene(ax, p: dict, q, state: int, trail=None) -> None:
    from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection
    ax.computed_zorder = False
    floor = [[(x, y, 0), (x + .1, y, 0), (x + .1, y + .1, 0), (x, y + .1, 0)] for x in np.arange(-.2, .79, .1) for y in np.arange(-.5, .59, .1)]
    ax.add_collection3d(Poly3DCollection(floor, facecolor="#eef0f2", edgecolor="#d5d9dd", lw=.5, zorder=0))
    light = np.array([.5, -.4, .77])
    F, C = [], []

    def add(f, n, colour):
        F.append(f)
        C.append(np.clip(np.array(colour)[None] * (.55 + .45 * np.clip(n @ light, 0, 1))[:, None], 0, 1))
    arm = p["full"] if state == 1 else p["wide"]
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
            if not n.startswith("part")]
    for n, a, b, r in rods:
        X, N = _rod(a, b, r + (.002 if n in ("elbow", "shoulder", "wrist 2") else 0))
        m = X.mean(axis=1)
        out = np.ones(len(X), bool)
        for n2, a2, b2, r2 in rods:
            if n2 != n:
                s = np.clip((m - a2) @ (b2 - a2) / ((b2 - a2) @ (b2 - a2)), 0, 1)[:, None]
                out &= np.linalg.norm(m - a2 - s * (b2 - a2), axis=1) > r2
        add(X[out], N[out], (.35, .55, .75) if n in ("elbow", "shoulder", "wrist 2") else (.25, .27, .30) if n[:4] in ("palm", "fing") else (.80, .82, .85))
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
    tips = arm_fk(p["arm"], np.array([q for q, _ in steps]))["tip"][:, :3, 3]
    hold = np.flatnonzero([s == 1 for _, s in steps])
    t, v = p["table"], p["values"]
    fig = plt.figure(figsize=(16, 9), dpi=100, facecolor="white")
    fig.text(.02, .945, say("ばらばらの箱から 1 つを選び、壁を越えて運ぶ(UR5e、計算だけ)", "One box out of a jumble, carried over a wall (UR5e, calculation only)"), size=21, weight="bold")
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
    rows = [(say(*n), r) for n, r in ((("箱の上へ", "to the box"), p["there"]), (("下りる", "down"), p["near"]), (("持ち上げる", "lift"), p["lift"]),
                                      (("壁を越える", "over the wall"), p["carry"]), (("トレーへ", "into the tray"), p["into"]), (("開いて上へ", "open, and up"), p["away"]))]
    fig.text(.745, .325, say("動きごとの最小のすき間 [mm]", "Smallest gap of each motion [mm]"), size=13)
    fig.text(.985, .298, say("途中も含めた下限", "proved, all the way"), size=10, color="#555", ha="right")
    for j, (n, r) in enumerate(rows):
        fig.text(.745, .268 - .03 * j, n, size=12)
        fig.text(.90, .268 - .03 * j, "%.1f" % (r["gap_m"] * 1e3), size=12, ha="right")
        fig.text(.985, .268 - .03 * j, "%.1f" % (r["proved_m"] * 1e3), size=12, ha="right")
    fig.text(.02, .04, say("持ち上げる間、箱とその下の物は比べていない(始めは触れている)。腕とグリッパの太さ・グリッパの長さは仮の値。箱の位置は分かっている物とした。\n"
                           "実機では、衝突と安全の確認が別に要る。",
                           "While lifting, the box is not compared with what it stands on. Thickness of arm and gripper and the length of the gripper are assumed; the places of the boxes are taken as known.\n"
                           "A real arm needs a separate check of collisions and safety."), size=11.5, color="#333", linespacing=1.6)
    fig.savefig(out / "arm_picks_box.png")
    plt.close(fig)
    frames = []
    for k, (q, state) in enumerate(steps):
        fig = plt.figure(figsize=(7.2, 5.4), dpi=100, facecolor="white")
        draw_scene(fig.add_axes([-.05, -.05, 1.1, 1.05], projection="3d"), p, q, state, tips[hold[0]:min(k, hold[-1]) + 1] if k > hold[0] else None)
        fig.text(.03, .93, say("UR5e(計算だけ)", "UR5e (calculation only)"), size=12)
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
