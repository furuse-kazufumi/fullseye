"""Find the least-effort posture for one grip and three payloads. 同じ把持姿勢を三つの荷重で比べる。

With PYTHONPATH set to this checkout, run 'python examples/arm_effort.py --out <dir>'.
The UR5e geometry follows armkin.arm_preset. The inertial inputs are synthetic.
"""

from __future__ import annotations

import argparse
import math
import os
from pathlib import Path

import numpy as np

import armkin
import armpath
import fullseye as fs

MASSES = np.array([3.7, 8.4, 2.8, 1.4, 1.4, .4])
COM = np.array([[0, -.02, 0], [.21, .008, .12], [.19, -.006, .02],
                [0, -.02, .03], [0, -.014, .015], [0, 0, -.02]])
PAYLOAD_CENTRE = (.02, .01, .055)
TOOL_M = .11
START = np.array([.31, -1.40, -.24, .98, -1.64, -.08])
GRIP_SEED = np.array([-.14958, -2.45105, -.16635, .62709, .37522, 1.73594])
SETTINGS = {"motion_weight": .004, "payload_com_m": PAYLOAD_CENTRE}
LOADS = (0, 1, 5)


def _reference(q):
    """Independent multiplication of the published UR5e DH table. 公表 DH 表を独立に掛け合わせる。"""
    d = (.1625, 0, 0, .1333, .0997, .0996)
    a = (0, -.425, -.3922, 0, 0, 0)
    tilt = (math.pi / 2, 0, 0, math.pi / 2, -math.pi / 2, 0)
    H = np.eye(4)
    links = []
    for j in range(len(q)):
        c, s, ca, sa = math.cos(q[j]), math.sin(q[j]), math.cos(tilt[j]), math.sin(tilt[j])
        H = H @ np.array([[c, -s * ca, s * sa, a[j] * c], [s, c * ca, -c * sa, a[j] * s],
                          [0, sa, ca, d[j]], [0, 0, 0, 1]])
        links.append(H)
    tip = H.copy()
    tip[:3, 3] += TOOL_M * H[:3, 2]
    return np.array(links), tip


def _height_energy(q, load):
    """Calculate reference energy from link heights. リンクの高さから基準の位置エネルギーを計算する。"""
    links, tip = _reference(q)
    z = np.sum(links[:, 2, :3] * COM, axis=1) + links[:, 2, 3]
    payload_z = tip[2, :3] @ PAYLOAD_CENTRE + tip[2, 3]
    return 9.80665 * (MASSES @ z + load * payload_z)


def measure():
    """Check the grip, the torque and the cost of keeping the unloaded posture. 把持・トルク・比較費用を検証する。"""
    arm = armkin.arm_with_tool(armkin.arm_preset("ur5e"), TOOL_M)
    _, target = _reference(GRIP_SEED)
    results = []
    worst = np.zeros(2)
    for load in LOADS:
        r = fs.least_effort_pose(arm, target, MASSES, COM, payload_kg=load, start_rad=START, **SETTINGS)
        assert r["reached"] and r["candidate_count"] > 1
        q = r["q_rad"]
        _, reference_tip = _reference(q)
        dp = np.linalg.norm(reference_tip[:3, 3] - target[:3, 3])
        dr = np.linalg.norm(reference_tip[:3, :3] - target[:3, :3])
        worst = np.maximum(worst, (dp, dr))
        assert dp < 1e-10 and dr < 1e-10
        assert np.all(armkin.arm_fk(arm, q)["within_limits"])
        h = np.eye(6) * 1e-5
        signed = np.array([(_height_energy(q + step, load) - _height_energy(q - step, load)) / 2e-5 for step in h])
        tau = fs.gravity_torque(arm, q, MASSES, COM, payload_kg=load, payload_com_m=PAYLOAD_CENTRE)
        power = fs.potential_energy(arm, q, MASSES, COM, payload_kg=load, payload_com_m=PAYLOAD_CENTRE)
        np.testing.assert_allclose(tau, signed, atol=2e-8, rtol=0)
        np.testing.assert_allclose(power, _height_energy(q, load), atol=1e-11, rtol=0)
        np.testing.assert_allclose(r["torque_Nm"], signed, atol=2e-8, rtol=0)
        results.append(r)
    keep = fs.effort_cost(arm, results[0]["q_rad"], MASSES, COM, payload_kg=LOADS[-1], q_start_rad=START, **SETTINGS)
    assert keep["cost"] > results[-1]["cost"]
    assert np.linalg.norm(keep["torque_Nm"]) > np.linalg.norm(results[-1]["torque_Nm"])
    qs = np.stack([r["q_rad"] for r in results])
    gap = armpath.arm_clearance(arm, qs, floor_z_m=0.0, tool_radius_m=.014, mounted="base")
    assert min(gap[k]["gap_m"] for k in ("self", "floor")) >= 0.0
    outside = target.copy()
    outside[0, 3] += 2.0
    assert not fs.least_effort_pose(arm, outside, MASSES, COM)["reached"]
    return arm, target, results, keep, worst, gap


def _render_arm(ax, arm, target, q, accent):
    """Render the dimensioned link envelopes and grip axes at a fixed scale. 寸法表どおりの腕と把持座標軸。"""
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    from examples.arm_writes_text import _rod

    f = armkin.arm_fk(arm, q)
    frames = np.concatenate((np.asarray(arm["base"])[None], f["link_poses"]))
    faces, tones = [], []
    shape_error = 0.0
    for index, (_, k, u, v, r) in enumerate(arm["body"]):
        R, p = frames[k, :3, :3], frames[k, :3, 3]
        start, end = R @ u + p, R @ v + p
        mesh, normals = _rod(start, end, r, sides=24)
        span = end - start
        fraction = np.clip((mesh - start) @ span / max(span @ span, 1e-30), 0.0, 1.0)
        distance = np.linalg.norm(mesh - start - fraction[..., None] * span, axis=-1)
        shape_error = max(shape_error, float(np.abs(distance - r).max()))
        base = np.array([.30, .41, .50] if index % 2 == 0 else [.61, .72, .78])
        light = .64 + .36 * np.clip(normals @ [.45, -.35, .81], 0, 1)
        faces.extend(mesh)
        tones.extend(light[:, None] * base)
    flange, tip = frames[-1, :3, 3], f["tip"][:3, 3]
    mesh, normals = _rod(flange, tip, .014, sides=24)
    faces.extend(mesh)
    light = .65 + .35 * np.clip(normals @ [.45, -.35, .81], 0, 1)
    tones.extend(light[:, None] * (np.array(accent) / 255))
    ax.add_collection3d(Poly3DCollection(faces, facecolors=tones, edgecolors="none", antialiased=False))
    grip = target[:3, 3]
    for direction, color in zip(target[:3, :3].T, ("#ac3a36", "#477a42", "#276ba5")):
        a, b = grip, grip + direction * .105
        ax.plot(*np.stack((a, b)).T, color=color, ls="--", lw=1.7, zorder=5)
    ax.scatter(*grip, color="#f9a464", edgecolor="#732e19", s=65, zorder=6)
    ax.set(xlim=(-.22, .77), ylim=(-.73, .27), zlim=(0, .99))
    ax.set_box_aspect((.99, 1, .99), zoom=1.76)
    ax.set_proj_type("ortho")
    ax.view_init(elev=19, azim=-65)
    ax.set_facecolor("#f1f5f8")
    ax.set_axis_off()
    assert shape_error < 1e-12
    return shape_error


def render(out, arm, target, results, keep, worst):
    """Write the still and its figure ledger with examplefig. 静止画と図の台帳を examplefig で書く。"""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from PIL import Image, ImageDraw, ImageFont
    import examplefig

    os.environ[examplefig.ENV_DIR] = str(out)
    examplefig.reset()
    width, height = 1800, 1080
    canvas = Image.new("RGB", (width, height), "#e6eef4")
    ink, secondary = "#142b3e", "#385569"
    poster = ImageDraw.Draw(canvas)
    family = examplefig._japanese_font_path()
    fonts = {size: ImageFont.truetype(str(family), size) for size in (22, 25, 28, 35, 43)}

    def label(x, y, value, size, *, color=ink, right=1750, align_right=False):
        font = fonts[size]
        bounds = poster.textbbox((0, 0), value, font=font, anchor="lt")
        if align_right:
            assert right - bounds[2] >= x, value
            x = right - bounds[2]
        assert x + bounds[0] >= 0 and x + bounds[2] <= right and y + bounds[3] <= height, value
        poster.text((x, y), value, font=font, fill=color, anchor="lt")

    label(48, 30, "同じ把持姿勢を、荷重に合わせて支える", 43)
    label(49, 90, "Same grip, different load", 35, color=secondary)
    label(49, 147, "入力 / Input     UR5e · 模擬の質量と重心 / Modeled masses and centres of mass", 25)
    grip = ", ".join(f"{v:.3f}" for v in target[:3, 3])
    label(49, 181, f"目標位置 / Grip position   ({grip}) m     破線 / Dashed axes show the target orientation", 22, color=secondary)
    shape_errors = []
    for i, (load, r, accent) in enumerate(zip(LOADS, results, [(52, 111, 139), (55, 125, 111), (157, 82, 43)])):
        x = 48 + i * 576
        poster.rounded_rectangle((x, 223, x + 552, 914), radius=17, fill="white")
        poster.rounded_rectangle((x + 19, 244, x + 43, 268), radius=5, fill=accent)
        label(x + 56, 241, f"{load} kg", 35, right=x + 530)
        label(x + 280, 249, "手先荷重 / Payload", 22, color=secondary, right=x + 530, align_right=True)
        fig = Figure(figsize=(5.20, 3.85), dpi=100, facecolor="#f1f5f8")
        agg = FigureCanvasAgg(fig)
        ax = fig.add_axes([0, 0, 1, 1], projection="3d")
        shape_errors.append(_render_arm(ax, arm, target, r["q_rad"], accent))
        agg.draw()
        canvas.paste(Image.fromarray(np.asarray(agg.buffer_rgba())[..., :3]), (x + 16, 296))
        details = (
            ("重力トルク / Gravity torque", f"{np.linalg.norm(r['torque_Nm']):.1f} N m"),
            ("関節移動 / Joint travel", f"{r['motion_rad']:.2f} rad"),
            ("費用 / Cost", f"{r['gravity_part']:.3f} + {r['motion_part']:.3f}"),
            ("候補数 / Candidates", f"{r['candidate_count']}"),
            ("次点との差 / Lead", f"{r['cost_lead']:.5f}"),
        )
        for j, (key, value) in enumerate(details):
            y = 700 + j * 40
            label(x + 23, y, key, 22, color=secondary, right=x + 330)
            label(x + 340, y, value, 25, right=x + 529, align_right=True)
    label(49, 938, "真値照合 / Independent DH check", 28)
    label(49, 978, f"最大誤差 / Max residual   {worst[0]:.1e} m   |   {worst[1]:.1e} rotation matrix norm", 22, right=898)
    change = 100 * (keep["cost"] / results[-1]["cost"] - 1)
    label(929, 938, "比較 / Keeping the 0 kg posture under 5 kg", 28, color="#8a3a24")
    label(929, 978, f"費用 / Cost   {keep['cost']:.3f} vs {results[-1]['cost']:.3f}   (+{change:.1f}%)", 22)
    label(49, 1031, "費用の内訳 / Cost = squared normalized torque + weighted squared travel", 22, color=secondary)
    save = examplefig.save("arm_effort", np.asarray(canvas),
                           caption=f"固定した把持姿勢 / Fixed grip ({grip}) m. Reusing the 0 kg posture at 5 kg raises cost by {change:.1f}%.",
                           source="UR5e body envelopes and DH dimensions from armkin.arm_preset. Synthetic mass inputs.")
    if save is None:
        raise RuntimeError("examplefig could not write the arm comparison")
    print(f"Body envelope mesh max radius error {max(shape_errors):.3g} m. Figure {width} x {height} px.")
    return save


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    arm, target, results, keep, worst, gap = measure()
    for load, r in zip(LOADS, results):
        print(f"{load} kg  torque {np.linalg.norm(r['torque_Nm']):.4f} N m  joint travel {r['motion_rad']:.5f} rad  "
              f"cost {r['gravity_part']:.8f} + {r['motion_part']:.8f}  candidates {r['candidate_count']}  "
              f"runner-up {r['runner_up']['cost']:.8f}  lead {r['cost_lead']:.8f}")
    print(f"Keeping the 0 kg posture at 5 kg costs {keep['cost']:.8f}. "
          f"DH residual {worst[0]:.3g} m / {worst[1]:.3g} rotation matrix norm. "
          f"Minimum clearance {gap['self']['gap_m']:.5f} m self / {gap['floor']['gap_m']:.5f} m floor.")
    if args.out is not None:
        print(render(args.out, arm, target, results, keep, worst))
    print("PASS")


if __name__ == "__main__":
    main()
