---
op: gravity_torque
dim: drive
category: armkin
in: table × signal × signal × matrix
out: signal
gpu: なし
examples: [arm_effort]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# gravity_torque — DRIVE `armkin` op

- **データ種**: `table × signal × signal × matrix` → `signal`
- **呼び出し**: `import fullseye as fs; fs.ledger.gravity_torque(arm, q_rad, masses_kg, com_m, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=9.80665)` (実装を直接呼ぶなら `import jointeffort; jointeffort.gravity_torque(arm, q_rad, masses_kg, com_m, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=9.80665)`、台帳から引くなら `opsdrive.get("gravity_torque")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

重力に抗して姿勢を保つ関節トルク（N m）。Signed joint torques that hold the arm and payload still (N m).

Each centre of mass in com_m is in its armkin link frame, and payload_com_m is in the tool tip frame.
q_rad can have leading batch dimensions. World +z is up. Revolute joints only. Joint limits do not restrict evaluation.
各重心はリンク座標系、荷の重心は手先座標系。世界 +z が上。回転関節のみ。範囲外の角度も評価できる。
The result is dV/dq, with no friction, dynamics or actuator model. 戻り値は位置エネルギーの勾配。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [arm_effort](../../../../examples/arm_effort.py) — `py -3.11 examples/arm_effort.py`

## 型が繋がる次の op(`signal` を入力に取れる)

[flight_vacuum](../ball/flight_vacuum.md) · [magnus_lift_coefficient](../ball/magnus_lift_coefficient.md) · [drag_coefficient_sphere](../ball/drag_coefficient_sphere.md) · [restitution_from_apexes](../ball/restitution_from_apexes.md) · [restitution_from_intervals](../ball/restitution_from_intervals.md) · [fit_parabola](../ball/fit_parabola.md) · [flight_fit](../ball/flight_fit.md) · [fit_aero](../ball/fit_aero.md)

## 同カテゴリ(`armkin`)

[arm_from_dh](arm_from_dh.md) · [arm_from_urdf](arm_from_urdf.md) · [arm_preset](arm_preset.md) · [arm_with_tool](arm_with_tool.md) · [arm_fk](arm_fk.md) · [arm_jacobian](arm_jacobian.md) · [arm_manipulability](arm_manipulability.md) · [arm_ik](arm_ik.md)

---
*Provenance: jointeffort.py — DRIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
