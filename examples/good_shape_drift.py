# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""対応する輪郭点でロット間のばらつきを比べる。 Detect a batch with wider outline variation.

Train on outlines with known width variation. Check a batch with a similar spread and a batch whose width
deviations are four times as large. Run with ``python examples/good_shape_drift.py``.
幅のばらつきが既知の輪郭で学習し、同程度のばらつきのロットと、幅の偏差を 4 倍にしたロットを判定する。
"""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fullseye import ledger  # noqa: E402


def main():
    """合成した良品の形状を基準に比較する。 Compare batches against synthetic good parts."""
    outline = np.array([[-8., -10.], [-8., 10.], [-2., 10.], [-2., 3.], [8., 3.], [8., -10.]])
    width_scale = np.array([0., 1.])
    offsets = np.linspace(-0.01, 0.01, 20)[:, None, None]
    reference = outline * (1 + offsets * width_scale)
    model = ledger.good_shape_model(reference, n_components=1)

    recent_offsets = 0.95 * offsets
    stable_shapes = outline * (1 + recent_offsets * width_scale)
    wider_shapes = outline * (1 + 4 * recent_offsets * width_scale)
    stable = ledger.good_shape_drift(model, stable_shapes, looks=2)
    wider = ledger.good_shape_drift(model, wider_shapes, looks=2)

    ratio = wider["component_ratio"][0] / stable["component_ratio"][0]
    assert not stable["changed"] and wider["changed"]
    assert stable["false_alarm"]["promised"] and wider["false_alarm"]["promised"]
    assert np.isclose(ratio, 4**2, rtol=0.01), ratio
    print(f"Stable batch p={stable['p']:.4g}, wider batch p={wider['p']:.4g}, variance ratio={ratio:.2f}")


if __name__ == "__main__":
    main()
