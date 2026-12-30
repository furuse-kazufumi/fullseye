"""Measure section dimensions from mesh cuts. / メッシュの切断輪郭から断面寸法を測る。"""
import math

import numpy as np

import fullseye as fs


def _cut(rings):
    mesh = fs.mesh_extrude_polygon(rings, 4.)
    frame = fs.plane_frame(point=[0, 0, 1.5], normal=[0, 0, 1], x_axis=[1, 0, 0])
    return fs.mesh_cut_by_plane(mesh, frame)


def _right_angle_sheet(inside, thickness, a, b):
    theta = np.linspace(0, np.pi/2, 33)
    arc = np.column_stack([np.cos(theta), np.sin(theta)])
    outer = inside + thickness
    face_a = np.vstack([[outer, -a], outer*arc, [-b, outer]])
    face_b = np.vstack([[inside, -a], inside*arc, [-b, inside]])
    return np.vstack([face_a, face_b[::-1]])


def _plate_cut(other_samples=64):
    def hole(x, radius, n):
        theta = np.arange(n) * (2*np.pi/n)
        return [x, 5] + radius*np.column_stack([np.cos(theta), np.sin(theta)])

    plate = [[0, 0], [18, 0], [18, 12], [0, 12]]
    return _cut([plate, hole(4, 2, 64), hole(11, 1.5, other_samples)])


def _sheet_cut():
    return _cut([_right_angle_sheet(3., 2., 12., 8.)])


def main():
    holes = fs.section_holes(_plate_cut(), noise_mm=0.)
    np.testing.assert_allclose(sorted(h["diameter_mm"] for h in holes["holes"]), [3, 4], atol=1e-10, rtol=0)
    np.testing.assert_allclose(holes["ligament_mm"][0][1], 3.5, atol=1e-10, rtol=0)

    radius, half_straight = 1.2, 3.
    theta = np.linspace(-np.pi/2, np.pi/2, 17)
    cap = radius*np.column_stack([np.cos(theta), np.sin(theta)])
    slot_outline = np.vstack([[half_straight, 0.] + cap, [-half_straight, 0.] - cap])
    plate = [[-8, -6], [8, -6], [8, 6], [-8, 6]]
    result = fs.section_holes(_cut([plate, slot_outline]), noise_mm=0.)
    slot, = result["slots"]
    bound, = result["uncertainty"]["slots"]
    assert abs(slot["width_mm"] - 2*radius) <= bound["width_mm"]
    assert abs(slot["length_mm"] - 2*(half_straight + radius)) <= bound["length_mm"]

    bend = fs.bent_sheet(_sheet_cut(), k_factor=.4, noise_mm=0.)
    np.testing.assert_allclose(bend["thickness_mm"], 2., atol=1e-10, rtol=0)
    np.testing.assert_allclose(bend["bends"][0]["inner_radius_mm"], 3., atol=1e-10, rtol=0)
    np.testing.assert_allclose(bend["flat_length_mm"], 20 + math.pi/2*(3 + .4*2), atol=1e-8, rtol=0)
    print(f"PASS bore ligament {holes['ligament_mm'][0][1]:.3f} mm, "
          f"slot width {slot['width_mm']:.3f} mm, length {slot['length_mm']:.3f} mm, "
          f"developed length {bend['flat_length_mm']:.3f} mm")


if __name__ == "__main__":
    main()
