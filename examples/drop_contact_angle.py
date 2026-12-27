"""滴の写真から接触角を測る(濡れやすさの検査: 接着・塗装の前処理)。

台に映り込みのある 5 µL の水滴を描き(答えは 75°)、写真だけから、台の線・左右の接触角・表面張力を読む。
実物の写真では、輪郭を取る前に針と、滴の中の光の写り込みを除く。
"""
import numpy as np
from skimage.measure import find_contours

import fullseye as fs

TRUE_DEG, PX_MM = 75.0, 0.01


def draw_drop():
    """暗い滴と少し明るい映り込みを、明るい背景に描いた画像(0〜1)。縁は 1 px ぼかす。"""
    r = fs.ledger.drop_profile(5.0, TRUE_DEG)
    x, up = r["x_mm"] / PX_MM, r["z_mm"] / PX_MM
    rows, cols = np.mgrid[0:420, 0:480].astype(float)
    base, axis = 210.3, 240.0
    height = np.abs(base - rows)                                   # 映り込みは台の線で折り返した形
    half = np.interp(height, up[::-1], x[::-1], right=-5.0)
    inside = np.clip(half - np.abs(cols - axis) + 0.5, 0.0, 1.0)
    dark = np.where(rows <= base, 0.10, 0.18)
    return 0.85 * (1 - inside) + dark * inside + np.random.default_rng(0).normal(0.0, 0.01, rows.shape), base


def main():
    picture, base = draw_drop()
    outline = max(find_contours(picture, 0.5), key=len)            # 滴 + 映り込みの閉じた輪郭
    line = fs.ledger.drop_baseline_detect(outline)
    fit = fs.ledger.drop_shape_fit(outline, line["baseline_rc_px"], PX_MM)
    sides = fs.ledger.drop_contact_angles(outline, line["baseline_rc_px"])
    print("台の線の行 %.2f px(正解 %.2f)" % (line["baseline_rc_px"][0][0], base))
    print("接触角 %.2f 度(正解 %.1f)、表面張力 %.1f mN/m(正解 72.8)" % (fit["contact_angle_deg"], TRUE_DEG, fit["surface_tension_mn_m"]))
    print("左 %.1f 度、右 %.1f 度(接線)" % (sides["left_deg"], sides["right_deg"]))
    assert abs(line["baseline_rc_px"][0][0] - base) < 1.0
    assert abs(fit["contact_angle_deg"] - TRUE_DEG) < 1.0
    assert abs(sides["left_deg"] - TRUE_DEG) < 3.0 and abs(sides["right_deg"] - TRUE_DEG) < 3.0
    return fit


if __name__ == "__main__":
    main()
