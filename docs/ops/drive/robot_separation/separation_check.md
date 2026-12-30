---
op: separation_check
dim: drive
category: robot_separation
in: any × any
out: table
gpu: なし
examples: [robot_cell_separation]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.1  # fullseye lib version this note was generated for
---

# separation_check — DRIVE `robot_separation` op

- **データ種**: `any × any` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.separation_check(cameras, robot, *, bounds_mm, voxel_mm, smallest_object_mm, max_range_mm, human_speed_mm_s, robot_speed_mm_s, reaction_s, stop_time_s, stop_distance_mm, intrusion_mm, depth_sd_mm, robot_pose_error_mm, calibration_error_mm, k_sigma=3.0, margin_mm=None, robot_margin_mm=None, floor_z_mm=None, zero_depth='not_measured', fixtures=None, noise_correlation_px=None, picture_age_s=None, camera_time_spread_s=None, raw_depth=None, dark_objects_read_zero=None)` (実装を直接呼ぶなら `import separation; separation.separation_check(cameras, robot, *, bounds_mm, voxel_mm, smallest_object_mm, max_range_mm, human_speed_mm_s, robot_speed_mm_s, reaction_s, stop_time_s, stop_distance_mm, intrusion_mm, depth_sd_mm, robot_pose_error_mm, calibration_error_mm, k_sigma=3.0, margin_mm=None, robot_margin_mm=None, floor_z_mm=None, zero_depth='not_measured', fixtures=None, noise_correlation_px=None, picture_age_s=None, camera_time_spread_s=None, raw_depth=None, dark_objects_read_zero=None)`、台帳から引くなら `opsdrive.get("separation_check")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Compare lower bounds on the nearest measured and unseen space with the required distance S.
実測点と未観測空間までの距離下限を、必要距離 S と比較する。

This does not replace a safety device. nothing_found_nearer is only given when the facts at the end of the example are stated.
安全機器の代わりにはならない。例の最後の事実を渡した時だけ nothing_found_nearer と答える。

Example / 最初の例:

    import numpy as np, separation as sp
    from scipy import ndimage
    robot = {"capsules": [((0, 0, 0), (0, 0, 800), 100.0)]}
    room = [((-3100, -3100, 0), (-3000, 3100, 3000)), ((3000, -3100, 0), (3100, 3100, 3000)),
            ((-3100, -3100, 0), (3100, -3000, 3000)), ((-3100, 3000, 0), (3100, 3100, 3000))]
    random = np.random.default_rng(0)
    cameras, widths, sizes = [], [], []
    for a in np.radians([45, 135, 225, 315]):
        t = np.array([2500 * np.cos(a), 2500 * np.sin(a), 2400.0])
        z = np.array([0, 0, 500.0]) - t
        z /= np.linalg.norm(z)
        x = np.cross(z, [0, 0, 1.0])
        x /= np.linalg.norm(x)
        cam = dict(fx=200.0, fy=200.0, cx=159.5, cy=119.5, width=320, height=240,
                   R=np.stack([x, np.cross(z, x), z], axis=1), t_mm=t)
        # 1. Take pictures of the empty cell. They are drawn here, with noise of 2 mm shared over 3 pixels.
        #    空の場所を何枚か撮る。ここでは 2 mm、3 画素で連動する雑音を付けて描く。
        still = sp.depth_image(cam, capsules=robot["capsules"], boxes=room, floor_z_mm=0)
        noise = ndimage.uniform_filter(random.normal(0, 6.0, (20, 240, 320)), (0, 3, 3))
        pictures = still + noise
        # 2. Measure the size and the width of the noise, here in the middle. / 雑音の大きさと連動の幅を中央で測る。
        measured = sp.depth_noise(pictures[:, 80:160, 100:220])
        widths.append(measured["noise_correlation_px"])
        sizes.append(measured["median_sd_mm"])
        cameras.append(dict(cam, depth_mm=pictures[-1]))
    # 3. Pass both on. The speeds, times and distances are examples, not recommended values.
    #    両方を渡す。速さ・時間・距離は例で、推奨値ではない。
    result = sp.separation_check(
        cameras, robot, bounds_mm=[[-2000, -2000, 0], [2000, 2000, 2200]], voxel_mm=100, smallest_object_mm=200,
        floor_z_mm=0, max_range_mm=None, human_speed_mm_s=1500, robot_speed_mm_s=250, reaction_s=0.1,
        stop_time_s=0.2, stop_distance_mm=25, intrusion_mm=0, robot_pose_error_mm=0, calibration_error_mm=0,
        depth_sd_mm=max(sizes), noise_correlation_px=max(widths),
        # Put in what you measured. These depths are drawn, so they are raw. / 測った値を書く。この深度は計算で作ったので生。
        picture_age_s=0.1, camera_time_spread_s=0.03,
        raw_depth=True)  # On a real cell delete this line until you have checked the settings. / 実機では設定を確かめるまで、この行を消す。
    print(result["summary"])
    picture = sp.separation_picture(result, robot, cameras)  # RGB, seen from above / 上から見た絵

Pass raw depth. raw_depth=True declares that neither the camera nor your program filled holes or averaged over time.
Look at the camera's settings to find out, and leave the argument out if you do not know. A dark coat gives a hole,
and a filled hole shows the wall behind the person, so a wrong declaration can give nothing_found_nearer with a
person inside S. Runs of pixels without noise are treated as holes, but a fill taken from an earlier picture cannot
be recognised.
生の深度を渡す。raw_depth=True は、カメラもプログラムも穴埋めと時間方向の平均をしていないという申告。カメラの設定を
見て確かめ、分からなければ渡さない。暗い服は穴になり、埋めると後ろの壁の値になるため、誤った申告をすると、人が S の
内側にいても nothing_found_nearer と出ることがある。雑音の無い画素の並びは穴として扱うが、前の画像の値で埋めた跡は
見分けられない。

picture_age_s is the age of the oldest picture when the answer is used, and camera_time_spread_s the time between
the first and the last picture. S grows by human_speed_mm_s * picture_age_s, and free rays shrink by the way a
person covers in half the spread. If one is None, the answer is unknown instead of
nothing_found_nearer. One camera needs no spread. too_close and the other warnings are given without these facts.
missing_facts lists the arguments that were left out, and summary repeats the declared values.
Read the time of each picture from the camera, at the middle of the exposure, on one clock for all cameras. The age is the
time at which the robot uses the answer, computing included, minus the oldest of them. The spread is the newest minus the oldest.
Use 320 x 240 pixels or more. In a test of 40 empty cells with 4 to 8 cameras, an age of 0.1 s and a spread of 0.033 s, 160 x 120
pixels gave an answer in 22 % and 320 x 240 in 95 %. The others were unknown.
picture_age_s は答えを使う時の最も古い画像の古さ、camera_time_spread_s は最初と最後の画像の時刻差。
S に人の速さ×古さを足し、空き光線を時刻差の半分に人が動く分だけ細くする。None なら
nothing_found_nearer の代わりに unknown と答える。カメラ一台なら時刻差は要らない。too_close などの警告は、
渡さなくても出す。渡していない引数は missing_facts に、申告した値は
summary に入る。時刻は各画像の露光の中央をカメラから読み、全カメラで同じ時計に合わせる。古さは、計算の時間も含めて
ロボットが答えを使う時刻から最も古い時刻を引いた値。時刻差は最も新しい時刻から最も古い時刻を引いた値。
320×240 画素以上を勧める。4〜8 台・古さ 0.1 秒・時刻差 0.033 秒の空の 40 場面で、答えが出た割合は
160×120 で 22 %、320×240 で 95 %。残りは unknown。

For planning and for studying a layout, not for monitoring a moving robot. Not a safety device and not
certified for protecting people. The status nothing_found_nearer means that no object of at least
smallest_object_mm is nearer than S in the space the cameras cover. Smaller objects, such as a hand or an arm
below that size, and the absence of people have not been checked.
human_speed_mm_s, intrusion_mm, stop_time_s and stop_distance_mm have no default. Choose them from the
standards that apply and the data of the equipment. max_range_mm is the value from which a depth means no
return. Give None only if the camera never writes its range limit as a number. Cameras whose range is shorter
than the diagonal of the room often leave the answer unknown.
計画・配置の検討用。動いている間の監視・安全装置ではなく、人を保護する認証も受けていない。
nothing_found_nearer は、smallest_object_mm 以上の物が見える範囲で S より近くに無いことを表す。
それより小さい物(手や腕など)と、人がいないことは確かめていない。人の速さ・侵入距離・停止時間・停止距離は
規格と装置の資料から使う人が決める。max_range_mm 以上の深度は欠測とする。上限を数値で書かないカメラだけ None。
カメラの届く距離が部屋の対角より短いと unknown になりやすい。

depth_sd_mm, robot_pose_error_mm and calibration_error_mm have no default either. Give None where the value is
not known. The summary then says that it is not included.
edge_pixels_only means that the only near readings are at edges of the robot or the floor, where two surfaces
in one pixel and a thin object look the same. Such readings are set aside only where other cameras have seen
their whole sight line to be free within the required distance. nearest_edge names the place.
深度の雑音・ロボットの姿勢誤差・校正誤差にも既定は無い。分からない時は None とし、答えの文に入れていないと出す。
edge_pixels_only は、近い読みがロボットか床の縁の画素だけの時の答え。二つの面の混合と細い物は区別できない。
ほかのカメラが必要距離内の視線全体を空きと見た時だけ、その読みを外す。場所は nearest_edge に入る。

depth_sd_mm is one number, a dict {"a_mm": a, "b_per_mm": b} for a + b * depth**2, or an array per pixel. A camera
may carry its own depth_sd_mm. S uses the value at the farthest part of the robot, and every reading its own.
zero_depth says what 0 means: "not_measured" (default) or "nothing_in_range", free up to max_range_mm.
Do not use "nothing_in_range" with a camera that also writes 0 for dark or shiny objects, as most do. Such an object
would count as free space and be missed. The answer is then unknown instead of nothing_found_nearer, unless you state
with dark_objects_read_zero=False that dark and shiny objects never give 0 in your camera. Hold a black cloth and a
shiny part in front of it to find out, and leave the argument out if you do not know.
fixtures gives known solids that are not the robot: spheres, capsules, boxes as (min, max) and error_mm. They may
be seen without counting as near, and the space behind them stays unseen.
too_close needs a group of touching pixels larger than noise forms with a chance of 1 % per answer, all cameras together, and at least a
tenth of the pixels an object of the declared size would cover. few_near_readings means fewer than that, but more
than noise explains. Readings that noise explains are set aside and counted in chance. This cannot hide an object of
the declared size, because rays that end on it leave its place unseen. chance["missed_object"] bounds the chance
that they all read too far by more than k_sigma, for Gaussian noise that is shared over noise_correlation_px.
noise_correlation_px is the width of the area over which noise moves together, 1 for independent pixels.
Without it the noise is taken as independent. In 720 empty cells that we made with shared noise, too_close appeared in 0.4 % with
the right width and in 10.7 % without it. With noise as large as 5 mm at 1 m the answer can stay unknown in an empty cell.
If it is not known, take 100 pictures of a wall that does not move and pass them to depth_noise. Too small a value
gives false too_close and weakens the bound on misses. A larger value needs larger groups and shortens free rays.
nearest_occupied has edge_blend, true where the reading is at a depth step and may be a blend that reads too near.
nearest_clean is the nearest reading away from steps. With too_close it is None if every near reading is at one. The status does not depend on it.
only_thinner_than_declared is true when every near object looks narrower than 3/4 of smallest_object_mm, about
near_width_mm, in the views that show it whole. It is false when no view does,
which is common, so false does not mean that the object has the declared size. advice says what to change when the status is unknown.
depth_sd_mm は一つの数、a + b × 深度の 2 乗の係数、画素ごとの配列のどれか。カメラごとの depth_sd_mm も使える。
zero_depth は 0 の意味(測れなかった・届く範囲に何も無い)。暗い物や光る物にも 0 を返すカメラ
(多くがそう)で "nothing_in_range" を使うと、その物を空きと数えて見逃す。暗い物や光る物が
0 にならないと、黒い布や光る部品を写して確かめ、dark_objects_read_zero=False と渡した時だけ nothing_found_nearer と答える。fixtures は位置の分かっている固体で、写っていても
近い物とせず、陰は死角のまま。too_close は、雑音では全カメラを合わせた答え一回につき 1 % 未満の確率でしかできない大きさの群で、
指定の物が覆う画素の一割以上の時に出す。それより少なく雑音で説明できない読みは few_near_readings とする。
雑音で説明できる読みは外して件数を chance に入れる。指定の大きさの物に当たった光線はそこで止まり、その場所は
見えていないままなので、外しても見逃さない。missed_object は見逃しの確率の上限で、雑音は正規分布とする。
noise_correlation_px は雑音が一緒に動く範囲の幅(画素)。1 は独立で、渡さない時も独立とみなす。連動する雑音で
自作した空の 720 場面では、余計な too_close は正しい幅を渡すと 0.4 %、渡さないと 10.7 % だった。1 m で 5 mm ほどの
大きな雑音では、空の場所でも unknown のままで、近くに無いと言えない事がある。分からない時は、動かない壁を
100 コマ撮って depth_noise に渡す。小さすぎると誤った too_close が出て、見逃しの上限も保てない。
nearest_occupied の edge_blend は、深度の段差にあり、混合で近く出ているかもしれない読みの印。
nearest_clean は段差を除いた最も近い読み。too_close で近い読みがすべて段差なら None。判定には使わない。only_thinner_than_declared は、近い物がすべて
全体の写った視点で指定の 3/4 より細く見える時に真(幅は near_width_mm)。全体が写った視点が無い時は偽で、
そうなる事は多い。偽でも、指定の大きさがあるとは限らない。
advice は unknown の時に何を直せばよいかを示す。

Returns a dict with status (nothing_found_nearer, too_close, few_near_readings, edge_pixels_only, or unknown), required_mm and its
terms, nearest_occupied, nearest_unknown, nearest_outside, nearest_edge, largest_unseen, a summary, cube counts, and notes. A nearest item gives
distance_mm, lower_bound_mm, where_mm, robot_part, and from. An unseen-ball item's where_mm gives
its centre, with the distance referring to its surface. S is the sum of the approach, stopping,
intrusion and uncertainty terms. A measured lower bound below S gives too_close. An exterior bound below S,
or an unseen ball of the declared smallest_object_mm that could reach within S, gives unknown.
With too_close the search for unseen balls is skipped, and largest_unseen is None.
largest_unseen brackets the largest possible diameter near the guarded region using a sampled
fit at where_mm and an upper bound over candidate cells (None if unbounded). The fit uses the
free segments supported by the depth evidence. A centre cell can stay unresolved at the refinement
limit. Thinner objects or features may be missed.
The declaration must reach the largest of the voxel diagonal, the pixel diagonal at the far edge
of the grid, and twice the range allowance. These limits use mm and are returned as resolution_mm
and smallest_supported_mm. Depth, robot pose and calibration allowances must bound actual errors.
calibration_error_mm bounds displacement of a corresponding point anywhere along a ray, including
the camera origin. robot_margin_mm can increase the pose allowance. margin_mm can shorten free rays.
too_close の時は未観測の球を探さず、largest_unseen は None とする。
判定、必要距離の各項、最も近い実測・未観測箇所、最大の未観測箇所、概要、セル数、注記を返す。
未観測の球では位置は中心、距離は球の表面までを表す。
接近・停止・侵入・不確かさの項の和を S とする。実測の距離下限が S 未満なら too_close、
格子外の距離下限が S 未満、または指定直径の球が S 内に達し得るなら unknown とする。
largest_unseen は監視範囲付近で、観測に基づく空き光線までの候補点の直径とセル全体での上限を返す。
細分の上限に達した中心セルは未解決のままとする。
指定より薄い物体や形状は見落とすことがある。指定直径はセルの対角長、格子遠端の画素対角長、
距離誤差の二倍の最大値以上とする。深度・姿勢・校正の誤差は指定範囲内とする。
校正誤差はカメラ位置を含め光線上の各点の位置ずれを制限する。各余裕で姿勢・深度の許容誤差を増やせる。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [robot_cell_separation](../../../../examples/robot_cell_separation.py) — `py -3.11 examples/robot_cell_separation.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`robot_separation`)

[separation_picture](separation_picture.md) · [depth_noise](depth_noise.md) · [depth_image](depth_image.md)

---
*Provenance: separation.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
