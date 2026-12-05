# GC2 geometry round 2 report

実施日: 2026-12-05  
対象 checkout: `C:/dev/data/clones/fs_gc1`  
branch: `fix/geometry-degenerate-2026-12-05`

## 対応

- `hom_mat2d_reflect` / `_local`、`hom_mat3d_rotate` / `_local`、`camera.epipolar_lines` の selector を整数 enum として検証し、未知の値を `ValueError` で拒否。
- `calib_lm.sim_checkerboard` の forward projection と supersampled ray を full intrinsic matrix の skew 付きで計算。
- stereo の共有 `_cost_volume` 入口で `block` を正の奇数整数に限定。`disparity_map`、`disparity_subpixel`、`disparity_confidence` が同じ検証を通る。
- GC2 の 3 件を `tests/test_gc2_geometry_round2.py` に回帰テストとして追加し、1.2.4 の changelog を更新。
- `regen_all.py` を実行して生成物を更新し、最終 `regen_all.py --check` を実行。

## 実測した検証

### 回帰・既存テスト

コマンド:

```text
PYTHONPATH=C:\dev\data\clones\fs_gc1
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
C:\dev\venvs\fullseye\Scripts\python.exe -m pytest -p no:xdist -q
  tests/test_gc2_geometry_round2.py tests/test_stereo.py tests/test_calib_lm.py
  tests/test_camera.py tests/test_x5_transforms_degenerate.py
```

結果: `94 passed in 49.12s`。

### repro の確認

元の repro は修正前の誤った結果を assert するため、そのままでは修正後に成功しない。修正後に観測した値は次のとおり。

- `repro_1.py`: 最初の `hom_mat2d_reflect(axis=2)` が `ValueError`（未知 selector）で停止。
- `repro_2.py`: `returned corner[1]` と ground truth はともに `[110.7, 151.9]`、`max corner error (px): 0.0`、画像は finite。旧来の `error > 1.0` assert は失敗。
- `repro_3.py`: `block=4` が共有 cost-volume 入口で `ValueError: block must be a positive odd integer`。

これらの修正後契約は追加した回帰テストで assert している。

### examples

次の 4 本を checkout のコードに対して実行し、すべて exit 0 / `PASS` を確認した。

```text
examples/poc_calibration_truth_map.py
examples/poc_camera_calibration.py
examples/poc_real_stereo_depth.py
examples/poc_real_stereo_multiscanline.py
```

`poc_calibration_truth_map.py` の実測は corner RMS `0.046 px`、最大 `0.148 px`。`poc_real_stereo_multiscanline.py` は所要 `16.3 秒`、最後に `PASS` を出力した。

### 生成物

```text
py -3.11 tools/regen_all.py
```

終了コード `0`。続けて実行した:

```text
py -3.11 tools/regen_all.py --check
```

終了コード `0`、出力: `生成物はすべて最新(回し忘れ無し)。`。最終 check の実測所要時間は `806.6 秒`（brief の 1,500 秒以内）。

## 未解決・判断

修正対象の未解決項目はない。元の repro ファイルは外部 run ディレクトリにあり、修正後契約の正本は checkout 内の回帰テストに置いた。
