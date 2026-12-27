"""金属の面と不良を作り方の数字から作り、正解の付いた検査の練習の絵にする。写真も装置も要らない。

旋盤の面(送り 0.1 mm、刃先の丸み 0.8 mm)に傷と打痕を付け、光の向きを変えた 2 枚の絵と、傷の正解(位置・長さ・深さ)を得る。
自分の種類は「手順の並び」を書くだけで作れて、JSON で保存して読み戻すと同じ面になる。
"""
import json
import math

import numpy as np

import fullseye as fs

UM = 2.0                                            # 1 画素の大きさ [µm]


def main():
    L = fs.ledger
    # 1. 名前で作る。式と比べる: 山の高さ = r - sqrt(r^2 - f^2/4)
    clean = {"pass_jitter_um": 0.0, "chatter_um": 0.0, "wear_um": 0.0, "chips": 0, "waviness.sq_um": 0.0}
    s = L.grow_surface("turning", (128, 512), UM, seed=1, overrides=clean)
    formula = 800.0 - math.sqrt(800.0 ** 2 - 100.0 ** 2 / 4)
    got = float(np.ptp(s["height_um"][64]))
    print("旋盤の山の高さ %.3f µm(式 %.3f)" % (got, formula))
    assert abs(got / formula - 1.0) < 0.03

    # 2. 不良を足す。正解のマスクと寸法が付いてくる
    s = L.grow_surface(["turning", {"part": "scratch", "length_um": 500.0, "depth_um": 2.0},
                        {"part": "dent", "center_frac": (0.25, 0.75), "ball_radius_um": 1000.0, "depth_um": 3.0}],
                       (512, 512), UM, seed=1)
    for d in s["defects"]:
        print("  %-8s 長さ %.0f µm、幅 %.0f µm、深さ %.1f µm、%d 画素"
              % (d["kind"], d["length_um"], d["width_um"], d["depth_um"], d["mask"].sum()))
    across, along = (L.surface_image(s, light_zenith_deg=75.0, light_azimuth_deg=a).mean(-1) for a in (0.0, 90.0))
    print("明るさのばらつき: 光が筋を横切る %.2f、筋に沿う %.2f" % (across.std() / across.mean(), along.std() / along.mean()))
    assert [d["kind"] for d in s["defects"]] == ["scratch", "dent"]

    # 3. 自分の種類: 部品と数の並び。使える部品と引数は surface_parts()、出来合いの種類は surface_recipes() にある
    print("名前の付いた種類:", ", ".join(sorted(L.surface_recipes())))
    print("部品:", ", ".join(sorted(L.surface_parts())))
    mine = [{"part": "material", "name": "brass"},
            {"part": "grooves", "count_per_mm2": 200, "length_um": 900, "angle_deg": 45, "spread_deg": 2},
            {"part": "impacts", "coverage": 0.1, "ball_radius_um": 60, "depth_um": 1}]
    a = L.grow_surface(mine, (256, 256), UM, seed=7)
    b = L.grow_surface(json.loads(json.dumps(a["recipe"])), (256, 256), UM, seed=7)
    assert np.array_equal(a["height_um"], b["height_um"])
    print("自分の種類を JSON に保存して読み戻した面は同じ")


if __name__ == "__main__":
    main()
