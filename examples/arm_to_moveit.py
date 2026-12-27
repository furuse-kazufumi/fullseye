"""The arm, a held box and the cell as files that MoveIt reads: URDF, SRDF and a planning scene, written, read again and compared.

    python examples/arm_to_moveit.py                  # writes nothing, prints how well the way there and back agrees
    python examples/arm_to_moveit.py --out here       # also ur5e_cell.urdf, ur5e_cell.srdf and ur5e_cell_scene.json

A Universal Robots UR5e with a two-finger gripper holds a 60 mm box over a table, beside a wall. No ROS is needed to write or to read. With ROS 2 the
scene goes to a running MoveIt with ``ros2 topic pub --once /planning_scene moveit_msgs/msg/PlanningScene "$(cat ur5e_cell_scene.json)"``.
Calculation only, nothing is sent to a robot. On a real arm use the files of its maker with its own calibration; collisions and the safety functions
have to be checked separately there.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from armcell import arm_attach, arm_grasp, arm_with_rods  # noqa: E402
from armkin import arm_fk, arm_from_urdf, arm_preset, arm_with_tool  # noqa: E402
from armmoveit import arm_scene_read, arm_scene_write, arm_srdf_read, arm_urdf_write  # noqa: E402
from armpath import arm_clearance  # noqa: E402

HOME = np.radians([20.0, -80, 100, -110, -90, 10])


def cell() -> tuple:
    """The arm with the box in its hand, the things around it."""
    arm = arm_with_tool(arm_preset("ur5e"), 0.15)
    arm = arm_with_rods(arm, {"palm": ((0, 0, -.13), (0, 0, -.09), .045), "left": ((.038, 0, -.08), (.038, 0, .01), .008),
                              "right": ((-.038, 0, -.08), (-.038, 0, .01), .008)})
    wall = np.eye(4)
    wall[:3, 3] = .3, -.6, .25
    box = arm_fk(arm, HOME)["tip"].copy()
    things = {"table": {"plane": np.eye(4)}, "wall": {"box": (.6, .02, .5), "pose": wall}, "box": {"box": (.06, .06, .06), "pose": box}}
    g = arm_grasp(arm, things, "box", HOME, touch=("left", "right", "tool"))
    return g["arm"], g["things"]


def there_and_back(arm: dict, things: dict) -> dict:
    files = arm_urdf_write(arm, states={"home": HOME})
    sent = arm_scene_write(arm, things, HOME, leave_out=[("base", "table")])
    text = json.dumps(sent["scene"])
    again, said = arm_from_urdf(files["urdf"], tip_link="tip"), arm_srdf_read(files["srdf"])
    scene = arm_scene_read(json.loads(text))
    q = np.random.default_rng(0).uniform(-3, 3, (1000, arm["n"])) * [1, 1, .9, 1, 1, 1]
    off = np.abs(arm_fk(arm, q)["tip"] - arm_fk(again, q)["tip"]).max()
    x = scene["attached"]["box"]
    arm2 = arm_attach({**arm, "attached": {}}, "box", x["shape"], np.linalg.inv(arm["tool"]) @ x["pose"], touch=("left", "right", "tool"))
    gaps = [arm_clearance(a, scene["q_rad"], things=t, leave_out=[("base", "table")])["things"]["gap_m"] for a, t in ((arm, things), (arm2, scene["things"]))]
    return {"files": files, "scene": text, "read": scene, "srdf": said, "off": off, "gaps": gaps, "notes": files["notes"] + sent["notes"]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, help="folder for the three files")
    a = ap.parse_args()
    r = there_and_back(*cell())
    print("tip from the same joint angles, 1000 places: at most %.1e apart (m and direction cosines)" % r["off"])
    print("smallest gap to the cell: %.4f mm before, %.4f mm after the way there and back" % tuple(1e3 * g for g in r["gaps"]))
    print("held: %s; around: %s; %d pairs may touch; not understood: %s" % (
        ", ".join(r["read"]["attached"]), ", ".join(r["read"]["things"]), len(r["read"]["allowed"]), ", ".join(r["read"]["unread"]) or "nothing"))
    for n in r["notes"]:
        print("  note:", n)
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        for name, text in (("ur5e_cell.urdf", r["files"]["urdf"]), ("ur5e_cell.srdf", r["files"]["srdf"]), ("ur5e_cell_scene.json", r["scene"])):
            (a.out / name).write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
