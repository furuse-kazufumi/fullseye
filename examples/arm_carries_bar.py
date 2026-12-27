"""What the arm holds counts: a 300 mm bar is carried through a gate that is narrower than the bar is long.

    python examples/arm_carries_bar.py                # prints both ways and what they hit
    python examples/arm_carries_bar.py --out here     # picture and GIF, both side by side (needs matplotlib and Pillow)

Twice the same job, a Universal Robots UR5e with a Robotiq 2F-85 (dimensions as in arm_picks_box.py). First the way is looked for as
if the hand were empty: it is short, and the bar runs into a wall. Then the bar is a part of the arm (``arm_grasp``), with room for a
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
INNER, OUTER = (0.24, 0.40, 0.36), (0.66, 1.00, 1.00)  # m, two walls: from x to x, height; the gate is between them
GATE = OUTER[0] - INNER[1]
SLIP = {"slip_m": 0.002, "slip_deg": 2.0}
CLEAR = 0.005
FROM, TO = _at(.52, -.30, .02), _at(.52, .30, .02)     # the middle of the bar, on the table, across the way


def plan(seed: int = 4) -> dict:
    """Both ways: ``blind`` (the hand taken as empty) and ``seen`` (the bar as a part of the arm)."""
    cell = {"table": {"plane": np.eye(4)}}
    for name, x0, x1, high in (("inner wall", *INNER), ("outer wall", *OUTER)):
        cell[name] = {"box": (x1 - x0, .03, high), "pose": _at((x0 + x1) / 2, 0, high / 2)}
    arm = arm_with_tool(arm_preset("ur5e"), LENGTH)
    hand = arm_with_rods(arm, gripper(BAR[1]))
    pads = [n for n in gripper(BAR[1]) if "pad" in n or "back" in n]
    # the jaws close on the 40 mm side; the hand points straight down
    G = np.eye(4)
    G[:3, :3] = np.array([[0, 1, 0], [1, 0, 0], [0, 0, -1.0]])
    start = arm_ik(arm, FROM @ G)["q_rad"]
    start = start[~np.isnan(start[:, 0])]
    start = _nearest_turns(arm, start, np.radians([150.0, -90, 100, -100, -90, 0]))
    start = start[np.argmin(np.abs(start - np.radians([150.0, -90, 100, -100, -90, 0])).sum(axis=1))]
    skip = [("base", "table")]
    free = {"tool_radius_m": 1e-4}
    g = arm_grasp(hand, {**cell, "bar": {"box": BAR, "pose": FROM}}, "bar", start, touch=[*pads, "tool"], **SLIP)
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
    near = np.argsort(np.abs(np.array(goals) - up[-1]).max(axis=1))[:4]      # without folding the arm over
    goals, downs = [goals[i] for i in near], [downs[i] for i in near]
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


# ---------------------------------------------------------------- pictures
def draw_scene(ax, p: dict, q, bar, hit: bool, trail) -> None:
    from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection
    ax.computed_zorder = False
    floor = [[(x, y, 0), (x + .1, y, 0), (x + .1, y + .1, 0), (x, y + .1, 0)] for x in np.arange(-.2, .99, .1) for y in np.arange(-.5, .49, .1)]
    ax.add_collection3d(Poly3DCollection(floor, facecolor="#eef0f2", edgecolor="#d5d9dd", lw=.5, zorder=0))
    light, F, C = np.array([.5, -.6, .62]), [], []

    def add(f, n, colour):
        F.append(f)
        C.append(np.clip(np.array(colour)[None] * (.55 + .45 * np.clip(n @ light, 0, 1))[:, None], 0, 1))
    for n, x in p["cell"].items():
        if "box" in x:
            add(*_patches(x["box"], x["pose"], .03), (.62, .72, .82))
    add(*_patches(BAR, bar, .02), (.85, .15, .15) if hit else (.93, .55, .15))
    frames = np.concatenate([np.eye(4)[None], arm_fk(p["arm"], q)["link_poses"]])
    rods = [(n, frames[m][:3, :3] @ a + frames[m][:3, 3], frames[m][:3, :3] @ b + frames[m][:3, 3], r) for n, m, a, b, r in p["hand"]["body"]]
    blue = ("shoulder side", "upper arm root", "elbow", "forearm root", "forearm end", "wrist 1", "wrist 2")
    for n, a, b, r in rods:
        X, N = _rod(a, b, r + (.002 if n in blue else 0), 20)
        m = X.mean(axis=1)
        out = m[:, 2] > 0
        for n2, a2, b2, r2 in rods:
            if n2 != n:
                s = np.clip((m - a2) @ (b2 - a2) / max((b2 - a2) @ (b2 - a2), 1e-18), 0, 1)[:, None]
                out &= np.linalg.norm(m - a2 - s * (b2 - a2), axis=1) > r2
        add(X[out], N[out], (.35, .55, .75) if n in blue else (.25, .27, .30) if n[:4] in ("grip", "fing") else (.80, .82, .85))
    ax.add_collection3d(Poly3DCollection(np.concatenate(F), facecolors=np.concatenate(C), edgecolors="none", zorder=4))
    if len(trail) > 1:
        ax.add_collection3d(Line3DCollection(np.stack([trail[:-1], trail[1:]], 1), colors="#d1495b", lw=1.6, zorder=5))
    ax.set(xlim=(-.2, 1.0), ylim=(-.5, .5), zlim=(0, 1.0))
    ax.set_box_aspect((1.2, 1.0, 1.0), zoom=1.25)
    ax.view_init(elev=28, azim=-62)
    ax.set_axis_off()


def pictures(p: dict, font: str | None, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from PIL import Image

    from armpath import arm_clearance
    if font:
        from matplotlib import font_manager
        font_manager.fontManager.addfont(font)
        plt.rcParams["font.family"] = font_manager.FontProperties(fname=font).get_name()

    def say(j, e):
        return j if font else e
    out.mkdir(parents=True, exist_ok=True)
    hold = np.linalg.inv(arm_fk(p["arm"], p["start"])["tip"]) @ FROM
    walls = {k: v for k, v in p["cell"].items() if k != "table"}
    N, runs = 40, {}
    for name, w in p["ways"].items():                  # as many pictures for either way, evenly in the turn of the joints
        q = np.concatenate([p["up"], w["path"]["q_rad"][1:], w["down"][1:]])
        s = np.concatenate([[0], np.cumsum(np.abs(np.diff(q, axis=0)).max(axis=1))])
        t = np.linspace(0, s[-1], N)
        q = np.stack([np.interp(t, s, q[:, j]) for j in range(6)], 1)
        tip = arm_fk(p["arm"], q)["tip"]
        gap = [arm_clearance(p["full"], x, things=walls, **p["free"])["things"]["gap_m"] for x in q]
        runs[name] = q, tip, np.array(gap)
    words = {"blind": say("手が空だと思って探した道", "Way looked for with an empty hand"), "seen": say("棒を腕の一部として探した道", "Way looked for with the bar")}

    def both(fig, k, boxes, size):
        for (name, (q, tip, gap)), box in zip(runs.items(), boxes):
            i = k[name]
            draw_scene(fig.add_axes(box, projection="3d"), p, q[i], tip[i] @ hold, gap[i] < 0, tip[:i + 1, :3, 3])
            fig.text(box[0] + .05, .86, words[name], size=size, weight="bold")
            fig.text(box[0] + .05, .81, say("壁に入り込む(棒の太さの分も含む)" if gap[i] < 0 else "壁に触れていない", "goes into the wall" if gap[i] < 0 else "clear of the walls"),
                     size=size - 1, color="#b3202c" if gap[i] < 0 else "#444")
    fig = plt.figure(figsize=(16, 9), dpi=100, facecolor="white")
    fig.text(.02, .945, say("持っている物の大きさも見て道を選ぶ(UR5e と Robotiq 2F-85、計算だけ)", "The way depends on what the arm holds (UR5e and Robotiq 2F-85, calculation only)"), size=21, weight="bold")
    worst = {"blind": int(np.argmin(runs["blind"][2])), "seen": int(np.argmin(np.abs(runs["seen"][1][:, 1, 3])))}
    both(fig, worst, ((.0, .10, .5, .74), (.5, .10, .5, .74)), 15)
    a, b, held = p["ways"]["blind"], p["ways"]["seen"], p["full"]["attached"]["bar"]
    fig.text(.02, .035, say(
        "長さ %.0f mm の棒、門の幅 %.0f mm。棒も入れて測った最小のすき間: 左 %.0f mm(ぶつかる)、右 %.1f mm(途中も含めた下限 %.1f mm)。右の道は棒を最大 %.0f 度回す。\n"
        "棒は外側から包む形で比べる(最大 %.1f mm 大きめ)。つかみのずれ 2 mm・2 度の分も足した。重さは見ていない。実機では、衝突と安全の確認が別に要る。",
        "Bar %.0f mm long, gate %.0f mm wide. Smallest gap with the bar: left %.0f mm (hits), right %.1f mm (proved all the way: %.1f mm). On the right the bar is turned by up to %.0f degrees.\n"
        "The bar is enclosed by rods, up to %.1f mm larger, with room for a grip that is 2 mm and 2 degrees off. Its weight is not looked at. A real arm needs a separate check of collisions and safety.") % (
        BAR[0] * 1e3, GATE * 1e3, a["real"]["gap_m"] * 1e3, b["real"]["gap_m"] * 1e3, b["real"]["proved_m"] * 1e3,
        turned(p, b["path"]["q_rad"]).max(), held["oversize_m"] * 1e3), size=12, color="#333", linespacing=1.6)
    fig.savefig(out / "arm_carries_bar.png")
    plt.close(fig)
    frames = []
    for i in range(N):
        fig = plt.figure(figsize=(9.6, 5.0), dpi=100, facecolor="white")
        both(fig, {"blind": i, "seen": i}, ((.0, -.04, .5, .86), (.5, -.04, .5, .86)), 11)
        fig.text(.02, .94, say("UR5e + Robotiq 2F-85(計算だけ)", "UR5e + Robotiq 2F-85 (calculation only)"), size=11)
        fig.canvas.draw()
        frames.append(Image.fromarray(np.asarray(fig.canvas.buffer_rgba())[..., :3]))
        plt.close(fig)
    pal = frames[worst["blind"]].quantize(200)
    small = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    small[0].save(out / "arm_carries_bar.gif", save_all=True, append_images=small[1:], duration=[120] * (N - 1) + [2000], loop=0, optimize=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=4, help="another path; some lead over the lower wall instead of through the gate")
    ap.add_argument("--label-font", help="font file for Japanese labels; without it they are English")
    ap.add_argument("--out", type=Path, help="folder for arm_carries_bar.png and .gif (needs matplotlib and Pillow)")
    a = ap.parse_args()
    p = plan(a.seed)
    report(p)
    if a.out:
        pictures(p, a.label_font, a.out)


if __name__ == "__main__":
    main()
