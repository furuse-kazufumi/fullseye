"""A robot arm (Universal Robots UR5e, the maker's published figures) writes a word on a tilted sheet: calculation only.

    python examples/arm_writes_text.py                                     # "Fullseye", prints what was measured
    python examples/arm_writes_text.py --text "Fullseye視" --font NotoSansJP.ttf --out here    # picture and GIF

Nothing is sent to a robot. On a real arm, collisions with everything in the cell and the safety functions have to be
checked separately; the thickness of the arm is that of the maker's published surfaces. Letters: ASCII from the Hershey fonts
(built in), other characters thinned from the font file you give (needs Pillow and scikit-image).
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from armkin import arm_fk, arm_preset, arm_with_tool  # noqa: E402
from armpath import arm_clearance, arm_path, arm_path_error, arm_writing_path  # noqa: E402
from strokefont import text_strokes  # noqa: E402

SHEET = (0.42, 0.297)                                  # A3, m
TILT_DEG = 20.0


def plan(text: str, font: str | None, height_m: float) -> dict:
    """Letters -> lines on the sheet -> joint angles -> what is really drawn."""
    letters = text_strokes(text, height_m, font_path=font)
    a = math.radians(TILT_DEG)
    x, y = np.array([0, 1.0, 0]), np.array([-math.cos(a), 0, math.sin(a)])
    sheet = np.eye(4)                                  # x along the text, y up the sheet, z towards the pen
    sheet[:3, :3] = np.column_stack([x, y, np.cross(x, y)])
    sheet[:3, 3] = [0.62, -SHEET[0] / 2, 0.03]         # lower left corner, in front of the base
    shift = [(SHEET[0] - letters["width_m"]) / 2, (SHEET[1] - height_m) / 2]
    if shift[0] < 0.01:
        raise SystemExit("the text is %.0f mm wide and does not fit on the sheet; use --height-mm" % (letters["width_m"] * 1e3))
    path = arm_writing_path([s + shift for s in letters["strokes"]], sheet)
    arm = arm_with_tool(arm_preset("ur5e"), 0.150)
    r = arm_path(arm, path["points_m"], path["direction"])
    if not r["ok"]:
        raise SystemExit("no path: %s" % r["problems"][:3])
    size = ((0, SHEET[0]), (0, SHEET[1]))
    return {"arm": arm, "sheet": sheet, "path": path, "r": r,
            "error": arm_path_error(arm, r["q_rad"], path["points_m"], pen_down=path["pen_down"], paper_pose=sheet),
            "gap": arm_clearance(arm, r["q_rad"], floor_z_m=0.0, sheet_pose=sheet, sheet_size_m=size, mounted="base")}


def report(p: dict) -> None:
    e, r, g = p["error"], p["r"], p["gap"]
    print("points %d, time %.1f s, points near a singular position %d" % (len(r["q_rad"]), r["time_s"][-1], len(r["problems"])))
    print("line drawn against line wanted: at the points max %.2g mm, mean %.2g mm; between them max %.2g mm, mean %.2g mm"
          % (e["at_points_max_mm"], e["at_points_mean_mm"], e["between_max_mm"], e["between_mean_mm"]))
    print("pen above the sheet max %.2g mm, pressed in max %.2g mm" % (e["above_mm"], e["below_mm"]))
    print("fastest joint: %.1f deg/s of %.0f deg/s allowed" % (np.degrees(np.abs(r["joint_speed"]).max()),
                                                               np.degrees(p["arm"]["speed"].max())))
    for k in ("floor", "sheet", "self"):
        parts = g[k]["parts"] if isinstance(g[k]["parts"], str) else " and ".join(g[k]["parts"])
        print("smallest gap, %s: %.0f mm (%s)" % (k, g[k]["gap_m"] * 1e3, parts))


def _rod(a, b, r, sides=32):
    """Faces and normals of a cylinder with a ball at each end."""
    from armkin import _z_to
    d = b - a
    size = np.linalg.norm(d)                           # 0 = a ball
    R = _z_to(d / size if size > 0 else np.array([0, 0, 1.0]))
    t = np.linspace(0, 2 * math.pi, sides + 1)
    lat = np.linspace(0, math.pi / 2, 9)
    along = np.linspace(0, 1, math.ceil(size / .01) + 1)[1:-1]      # short pieces, so that one inside another rod can be left out
    rings = [(a, -s) for s in lat[::-1]] + [(a + s * d, 0.0) for s in along] + [(b, s) for s in lat]
    X = np.array([c + r * (np.cos(s) * (np.cos(t)[:, None] * R[:, 0] + np.sin(t)[:, None] * R[:, 1]) + np.sin(s) * R[:, 2])
                  for c, s in rings])
    f = np.stack([X[:-1, :-1], X[1:, :-1], X[1:, 1:], X[:-1, 1:]], axis=2).reshape(-1, 4, 3)
    n = np.cross(f[:, 3] - f[:, 1], f[:, 2] - f[:, 0])
    return f, n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def draw_scene(ax, p: dict, i: int) -> None:
    """The arm at point ``i`` with the sheet and everything written so far."""
    from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection
    arm, H, path = p["arm"], p["sheet"], p["path"]
    ax.computed_zorder = False
    floor = [[(x, y, 0), (x + .1, y, 0), (x + .1, y + .1, 0), (x, y + .1, 0)] for x in np.arange(-.15, .74, .1) for y in np.arange(-.45, .44, .1)]
    ax.add_collection3d(Poly3DCollection(floor, facecolor="#eef0f2", edgecolor="#d5d9dd", lw=.5, zorder=0))
    c = np.array([[0, 0, 0], [SHEET[0], 0, 0], [SHEET[0], SHEET[1], 0], [0, SHEET[1], 0]]) @ H[:3, :3].T + H[:3, 3]
    ax.add_collection3d(Poly3DCollection([c * [1, 1, 0] + [0, 0, .0005]], facecolor="#c9ced3", zorder=1))
    ax.add_collection3d(Poly3DCollection([c], facecolor="white", edgecolor="#555b61", lw=1, zorder=2))
    tip = p["error"]["tip_m"]
    on = path["pen_down"][:-1] & path["pen_down"][1:]
    done = np.flatnonzero(on[:i])
    if len(done):
        ax.add_collection3d(Line3DCollection(tip[done], colors="#0b4fa8", lw=1.8, zorder=3))
    f = arm_fk(arm, p["r"]["q_rad"][i])
    frames = np.concatenate([np.eye(4)[None], f["link_poses"]])
    faces, colours = [], []
    light = np.array([.5, -.4, .77])
    rods = [(n, frames[k][:3, :3] @ a + frames[k][:3, 3], frames[k][:3, :3] @ b + frames[k][:3, 3], r) for n, k, a, b, r in arm["body"]]
    rods.append(("pen", f["skeleton"][-2], f["skeleton"][-1], .005))
    joints = ("shoulder side", "upper arm root", "elbow", "forearm root", "forearm end", "wrist 1", "wrist 2")
    tone = {"pen": (.85, .25, .1), **dict.fromkeys(joints, (.35, .55, .75))}
    for n, a, b, r in rods:
        X, N = _rod(a, b, r + (.002 if n in tone and n != "pen" else 0))   # 2 mm more, only so that equal rods do not flicker
        m = X.mean(axis=1)                             # leave out what lies inside another rod
        out = m[:, 2] > 0                              # what lies under the table is not seen
        for n2, a2, b2, r2 in rods:
            if n2 != n:
                s = np.clip((m - a2) @ (b2 - a2) / max((b2 - a2) @ (b2 - a2), 1e-18), 0, 1)[:, None]
                out &= np.linalg.norm(m - a2 - s * (b2 - a2), axis=1) > r2
        X, N = X[out], N[out]
        faces.append(X)
        shade = .55 + .45 * np.clip(N @ light, 0, 1)
        colours.append(np.clip(np.array(tone.get(n, (.80, .82, .85)))[None] * shade[:, None], 0, 1))
    ax.add_collection3d(Poly3DCollection(np.concatenate(faces), facecolors=np.concatenate(colours), edgecolors="none", zorder=4))
    ax.set(xlim=(-.15, .75), ylim=(-.45, .45), zlim=(0, .72))
    ax.set_box_aspect((.9, .9, .72), zoom=1.15)
    ax.view_init(elev=24, azim=32)
    ax.set_axis_off()


def pictures(p: dict, text: str, font: str | None, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    ja = False
    if font:
        from matplotlib import font_manager
        font_manager.fontManager.addfont(font)
        plt.rcParams["font.family"] = font_manager.FontProperties(fname=font).get_name()
        ja = True

    def say(j, e):
        return j if ja else e
    out.mkdir(parents=True, exist_ok=True)
    r, path, e, H = p["r"], p["path"], p["error"], p["sheet"]
    t, on = r["time_s"], path["pen_down"][:-1] & path["pen_down"][1:]
    flat = (e["tip_m"] - H[:3, 3]) @ H[:3, :3] * 1e3
    fig = plt.figure(figsize=(16, 9), dpi=100, facecolor="white")
    ax = fig.add_axes([0, .10, .53, .80], projection="3d")
    mid = int(np.flatnonzero(path["pen_down"])[-1])
    draw_scene(ax, p, mid)
    fig.text(.02, .945, say("UR5e が傾いた紙に「%s」を書く(計算だけ)" % text, "UR5e writes “%s” on a tilted sheet (calculation only)" % text), size=21, weight="bold")
    fig.text(.02, .905, say("A3 の紙を %.0f 度傾けて置き、150 mm のペンを紙に垂直に当てる" % TILT_DEG, "A3 sheet tilted by %.0f degrees, 150 mm pen square to it" % TILT_DEG), size=13, color="#444")
    b = fig.add_axes([.56, .55, .42, .33])
    b.add_collection(LineCollection(flat[on][:, :, :2], colors="#0b4fa8", lw=2.2, capstyle="round"))
    air = flat[~on]
    b.add_collection(LineCollection(air[:, :, :2], colors="#d98a5b", lw=.7, linestyles="dotted"))
    b.set(xlim=(0, SHEET[0] * 1e3), ylim=(SHEET[1] * 5e2 - 75, SHEET[1] * 5e2 + 75), aspect="equal", xlabel="mm", ylabel="mm")
    b.set_title(say("関節角から戻した線(点線 = ペンを上げた移動)", "The line, computed back from the joint angles (dotted: pen lifted)"), loc="left", size=13)
    c = fig.add_axes([.56, .13, .36, .31])
    names = say(["1 基部", "2 肩", "3 肘", "4 手首 1", "5 手首 2", "6 手首 3"], ["1 base", "2 shoulder", "3 elbow", "4 wrist 1", "5 wrist 2", "6 wrist 3"])
    q = np.degrees(r["q_rad"])
    d = q - q[0]
    ends = d[-1].copy()
    order = np.argsort(ends)
    room = np.ptp(d) * .085
    for k, m in zip(order[:-1], order[1:]):
        ends[m] = max(ends[m], ends[k] + room)
    for j, col in enumerate(("#0b4fa8", "#d1495b", "#2a9d6f", "#8f5bbd", "#c78500", "#3d4a57")):
        c.plot(t, d[:, j], color=col, lw=1.6)
        c.annotate(names[j], (t[-1], d[-1, j]), xytext=(t[-1] * 1.025, ends[j]), color=col, size=11, va="center", annotation_clip=False)
    c.set(xlim=(0, t[-1]), xlabel=say("時間 [秒]", "time [s]"), ylabel=say("始めからの変化 [度]", "change from the start [deg]"))
    c.set_title(say("関節角の変化", "Joint angles"), loc="left", size=13)
    c.grid(color="#e3e6e9")
    for a in (b, c):
        a.spines[["top", "right"]].set_visible(False)
    g = p["gap"]
    parts = g["self"]["parts"]
    if ja:
        words = {"base": "基部", "shoulder": "肩", "shoulder side": "肩の横", "upper arm root": "上腕の付け根", "upper arm collar 1": "上腕の肘側",
                 "upper arm": "上腕", "upper arm collar 2": "上腕の肩側", "elbow": "肘", "forearm root": "前腕の付け根",
                 "forearm collar": "前腕の肘側", "forearm": "前腕", "forearm end": "前腕の先", "wrist 1": "手首 1",
                 "wrist 1 side": "手首 1 の横", "wrist 2": "手首 2", "wrist 2 side": "手首 2 の横", "wrist 3": "手首 3", "tool": "ペン"}
        parts = [words[k] for k in parts]
    fig.text(.02, .035, say(
        "元の線とのずれ 最大 %.5f mm(点の間も含む)  関節の速さ 最大 %.1f 度/秒(上限 %.0f)  すき間 紙 %.0f mm・床 %.0f mm・腕どうし %.0f mm(%s と %s)\n実機では、衝突と安全の確認が別に要る。腕のたわみ・校正の誤差は含まない。腕の太さは製造元の公開の形状を包む棒。",
        "Largest distance from the wanted line %.5f mm (also between points)   fastest joint %.1f deg/s (limit %.0f)   gap: sheet %.0f mm, floor %.0f mm, itself %.0f mm (%s and %s)\nA real arm needs a separate check of collisions and safety. Bending and calibration are not included. The rods of the arm enclose the maker's published surfaces.")
        % (max(e["between_max_mm"], e["at_points_max_mm"]), np.degrees(np.abs(r["joint_speed"]).max()), 180,
           g["sheet"]["gap_m"] * 1e3, g["floor"]["gap_m"] * 1e3, g["self"]["gap_m"] * 1e3, *parts), size=11.5, color="#333", linespacing=1.6)
    fig.savefig(out / "arm_writes_text.png")
    plt.close(fig)

    from PIL import Image
    frames = []
    for s in np.linspace(0, t[-1], 90):
        i = min(int(np.searchsorted(t, s)), len(t) - 1)
        fig = plt.figure(figsize=(7.2, 5.4), dpi=100, facecolor="white")
        draw_scene(fig.add_axes([-.05, -.02, 1.1, 1.0], projection="3d"), p, i)
        fig.text(.03, .93, say("UR5e(計算だけ)  %4.1f 秒" % s, "UR5e (calculation only)  %4.1f s" % s), size=12)
        fig.canvas.draw()
        frames.append(Image.fromarray(np.asarray(fig.canvas.buffer_rgba())[..., :3]))
        plt.close(fig)
    both = Image.new("RGB", (frames[0].width, 900))
    both.paste(frames[-1], (0, 0))
    both.paste(frames[-1].crop((200, 200, 560, 460)).resize((frames[0].width, 360)), (0, 540))
    pal = both.quantize(200)
    small = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    small[0].save(out / "arm_writes_text.gif", save_all=True, append_images=small[1:], duration=[90] * 89 + [2000], loop=0, optimize=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--text", default="Fullseye")
    ap.add_argument("--font", help="font file for characters that are not ASCII")
    ap.add_argument("--height-mm", type=float, default=50.0)
    ap.add_argument("--label-font", help="font file for Japanese labels; without it they are English")
    ap.add_argument("--out", type=Path, help="folder for arm_writes_text.png and .gif (needs matplotlib and Pillow)")
    a = ap.parse_args()
    p = plan(a.text, a.font, a.height_mm / 1e3)
    report(p)
    if a.out:
        pictures(p, a.text, a.label_font, a.out)


if __name__ == "__main__":
    main()
