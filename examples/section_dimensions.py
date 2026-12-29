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


def _bar_cut():
    return _cut([[[0, 0], [18, 0], [18, 2], [0, 2]]])


def _plate_cut(other_samples=64):
    def hole(x, radius, n):
        theta = np.arange(n) * (2*np.pi/n)
        return [x, 5] + radius*np.column_stack([np.cos(theta), np.sin(theta)])

    plate = [[0, 0], [18, 0], [18, 12], [0, 12]]
    return _cut([plate, hole(4, 2, 64), hole(11, 1.5, other_samples)])


def _sheet_cut():
    return _cut([_right_angle_sheet(3., 2., 12., 8.)])


def main():
    wall = fs.section_wall_thickness(_bar_cut(), noise_mm=0.)
    np.testing.assert_allclose([wall["min_mm"], wall["max_mm"]], [2, 2], atol=1e-10, rtol=0)

    # 接点の弦よりも円の直径が長い / On a taper the diameter exceeds the contact chord.
    taper = _cut([[(0, -.5), (10, -5.5), (10, 5.5), (0, .5)]])
    width = fs.section_wall_thickness(taper, noise_mm=0.)
    layout = fs.annotate_dimension_layout(*width["min_at"])
    expected = math.cos(math.atan(.5))/(1-math.sin(math.atan(.5)))
    assert abs(width["min_mm"]-expected) <= width["uncertainty"]["min_mm"]
    assert layout["length_px"] < width["min_mm"]
    assert width["min_label"] == f'{expected:.6g} ± {width["uncertainty"]["min_mm"]:.2g} mm'

    holes = fs.section_holes(_plate_cut(), noise_mm=0.)
    np.testing.assert_allclose(sorted(h["diameter_mm"] for h in holes["holes"]), [3, 4], atol=1e-10, rtol=0)
    np.testing.assert_allclose(holes["ligament_mm"][0][1], 3.5, atol=1e-10, rtol=0)

    bend = fs.bent_sheet(_sheet_cut(), k_factor=.4, noise_mm=0.)
    np.testing.assert_allclose(bend["thickness_mm"], 2., atol=1e-10, rtol=0)
    np.testing.assert_allclose(bend["bends"][0]["inner_radius_mm"], 3., atol=1e-10, rtol=0)
    np.testing.assert_allclose(bend["flat_length_mm"], 20 + math.pi/2*(3 + .4*2), atol=1e-8, rtol=0)
    print(f"PASS wall {wall['min_mm']:.3f} mm, ligament {holes['ligament_mm'][0][1]:.3f} mm, "
          f"developed length {bend['flat_length_mm']:.3f} mm")


if __name__ == "__main__":
    main()
