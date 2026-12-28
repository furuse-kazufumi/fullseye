---
op: slosh_period_fit
dim: drive
category: liquid_vessel
in: signal × scalar
out: table
gpu: なし
examples: [air_density_and_vessels]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# slosh_period_fit — DRIVE `liquid_vessel` op

- **データ種**: `signal × scalar` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.slosh_period_fit(height, dt_s, depth_m=None)` (実装を直接呼ぶなら `import liquidvessel; liquidvessel.slosh_period_fit(height, dt_s, depth_m=None)`、台帳から引くなら `opsdrive.get("slosh_period_fit")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

液面の高さの時系列から、揺れの周期・減衰・振幅を求める。

The period, amplitude and damping of a sloshing surface from its height sampled in time -> dict.

``height``: the surface height at one place (N,) or at several (N, P), every ``dt_s`` seconds, as read from a video
(any length unit). The fit is a damped sine plus a constant, ``c + A exp(-zeta w t) cos(w sqrt(1 - zeta^2) t + p)``,
started from the peak of the spectrum and from a row of other frequencies and dampings, refined by Gauss-Newton on all places together (one frequency and one
damping, an amplitude and a phase per place). Returns ``period_s`` with ``period_std_s`` (from the residual and the
covariance of frequency and damping), ``damping_ratio``, ``amplitude`` (per place, same unit as ``height``), ``rms_residual``, ``cycles``
(periods covered), and, with ``depth_m`` (in the unit of ``height``), ``amplitude_to_depth`` and ``linear`` (False
when the largest amplitude is above a tenth of the depth, where the linear periods of :func:`slosh_modes` start to
shift). Raises ValueError for fewer than 16 samples, values that are not finite, a constant signal, or less than
one period in the record.

Example::

    import numpy as np
    import liquidvessel

    t = np.arange(600) * 0.01
    y = 0.003 * np.exp(-0.1 * t) * np.cos(2 * np.pi * t / 0.9)
    f = liquidvessel.slosh_period_fit(y, 0.01, depth_m=0.1)
    assert abs(f["period_s"] - 0.9) < 1e-6 and f["linear"]

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [air_density_and_vessels](../../../../examples/air_density_and_vessels.py) — `py -3.11 examples/air_density_and_vessels.py`

## 型が繋がる次の op(`table` を入力に取れる)

[course_layout](../course/course_layout.md) · [course_occupancy](../course/course_occupancy.md) · [course_contains](../course/course_contains.md) · [world_build](../world/world_build.md) · [world_camera](../world/world_camera.md) · [world_move](../world/world_move.md) · [lidar_scan](../lidar/lidar_scan.md) · [rss_longitudinal_same](../rss/rss_longitudinal_same.md)

## 同カテゴリ(`liquid_vessel`)

[tank_drain](tank_drain.md) · [pour_from_tilt](pour_from_tilt.md) · [slosh_modes](slosh_modes.md)

---
*Provenance: liquidvessel.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
