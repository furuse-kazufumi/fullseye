"""ロボットの周りを 4 台の深度カメラで見て、必要な距離より近くに物があるかを調べる。計画・配置の検討用で、安全装置ではない。"""
import numpy as np

import fullseye as fs

ROBOT = {"capsules": [((0, 0, 0), (0, 0, 800), 100.0)]}
WALLS = [((-3100, -3100, 0), (-3000, 3100, 3000)), ((3000, -3100, 0), (3100, 3100, 3000)),
         ((-3100, -3100, 0), (3100, -3000, 3000)), ((-3100, 3000, 0), (3100, 3100, 3000))]
PERSON = ((600, 0, 200), (600, 0, 1500), 200.0)
# 速さ・時間・距離は例。適用する規格と装置の資料から選ぶ。古さと時刻差は、カメラの時刻から測った値を書く。
CELL = dict(bounds_mm=[[-2000, -2000, 0], [2000, 2000, 2200]], voxel_mm=100, smallest_object_mm=200, floor_z_mm=0,
            max_range_mm=None, human_speed_mm_s=1500, robot_speed_mm_s=250, reaction_s=0.1, stop_time_s=0.2,
            stop_distance_mm=25, intrusion_mm=0, robot_pose_error_mm=0, calibration_error_mm=0,
            picture_age_s=0.1, camera_time_spread_s=0.03,
            raw_depth=True)  # 実機では、穴埋めと平均の設定を確かめるまで、この行を消す


def cameras():
    out = []
    for a in np.radians([45, 135, 225, 315]):
        t = np.array([2500 * np.cos(a), 2500 * np.sin(a), 2400.0])
        z = np.array([0, 0, 500.0]) - t
        z /= np.linalg.norm(z)
        x = np.cross(z, [0, 0, 1.0])
        x /= np.linalg.norm(x)
        out.append(dict(fx=200.0, fy=200.0, cx=159.5, cy=119.5, width=320, height=240,
                        R=np.stack([x, np.cross(z, x), z], axis=1), t_mm=t))
    return out


def shoot(cams, *people):
    rng = np.random.default_rng(0)
    seen = []
    for c in cams:
        depth = fs.ledger.depth_image(c, capsules=ROBOT["capsules"] + list(people), boxes=WALLS, floor_z_mm=0)
        seen.append(dict(c, depth_mm=depth + rng.normal(0, 2.0, depth.shape)))
    return seen


def main():
    cams = cameras()
    wall = 2000 + np.random.default_rng(1).normal(0, 2.0, (20, 40, 60))
    noise = fs.ledger.depth_noise(wall)
    print("壁を 20 枚撮って測った雑音 %.2f mm、連動の幅 %.2f 画素" % (noise["median_sd_mm"], noise["noise_correlation_px"]))
    measured = dict(CELL, depth_sd_mm=noise["median_sd_mm"], noise_correlation_px=noise["noise_correlation_px"])
    empty = fs.ledger.separation_check(shoot(cams), ROBOT, **measured)
    near = fs.ledger.separation_check(shoot(cams, PERSON), ROBOT, **measured)
    print("誰もいない:", empty["summary"])
    print("人がいる  :", near["summary"])
    picture = fs.ledger.separation_picture(near, ROBOT, cams)
    assert empty["status"] == "nothing_found_nearer" and near["status"] == "too_close"
    assert abs(noise["median_sd_mm"] - 2.0) < 0.2 and picture.shape == (480, 480, 3)


if __name__ == "__main__":
    main()
