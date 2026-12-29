"""Check a signed shunt result and a gap. / シャント換算の符号と取りこぼしを確認する。"""
import numpy as np

from fullseye.signal_input import SignalScale, open_source


def main():
    """Read two blocks and check the simulation's ground truth. / 模擬入力を取り込んで真値と照合する。"""
    with open_source("simulated", rate_hz=8, samples=8, block_samples=4,
                     voltage_scale=SignalScale.shunt(2), drop_at=4, overrange_at=6) as source:
        first, second = list(source.stream(timeout=2))
    np.testing.assert_allclose(first.raw[:, 0], [0, 1, 0, -1], atol=1e-12)
    np.testing.assert_allclose(first.values[:, 0], [0, 0.5, 0, -0.5], atol=1e-12)
    assert first.channels[0].unit == "A"
    assert second.start_time == 0.625 and second.lost_samples == 1
    assert second.raw[1, 0] == 3.0 and second.overrange[1, 0]
    print(f"{first.values[:, 0].round(6).tolist()} A; gap={second.lost_samples}; "
          f"overrange={second.raw[1, 0]} V")


if __name__ == "__main__":
    main()
