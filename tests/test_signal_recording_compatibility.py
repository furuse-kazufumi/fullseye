"""Bitwise recording compatibility. / 記録入力のビット単位の互換性。"""
import wave

import numpy as np

from fullseye.signal_input import SignalChannel, open_source


def _capture(name, **options):
    with open_source(name, **options) as source:
        return list(source.stream(timeout=2))


def _bits(array):
    return array.astype("<f8").tobytes()


def test_simulated_and_replay_recording_bits_and_default_block_boundaries(tmp_path):
    sim = _capture("simulated", samples=259, rate_hz=128, drop_at=128, drop_count=2)
    assert [len(block.raw) for block in sim] == [128, 128, 1]
    assert [block.start_time for block in sim] == [0, 130 / 128, 258 / 128]
    assert [block.lost_samples for block in sim] == [0, 2, 0]
    phase = (np.r_[0:128, 130:259] % 4) * (np.pi / 2)
    want = np.column_stack((np.sin(phase), 0.25 * np.cos(phase)))
    assert b"".join(_bits(block.raw) for block in sim) == _bits(want)

    csv = tmp_path / "samples.csv"
    csv.write_bytes(b"sample,x\n0,-0.0\n1,-1.25\n3,0.5\n")
    replay = _capture("replay", path=csv, rate_hz=4, channels=[SignalChannel("x", "V", (-1, 1))])
    assert [block.start_time for block in replay] == [0, 0.75]
    assert [block.lost_samples for block in replay] == [0, 1]
    assert [_bits(block.raw) for block in replay] == [_bits(np.array([-0.0, -1.25])), _bits(np.array([0.5]))]
    assert replay[0].overrange.tolist() == [[False], [True]]

    wav = tmp_path / "samples.wav"
    pcm = np.resize(np.array([-32768, 511, -1, 32767], dtype="<i2"), 129)
    with wave.open(str(wav), "wb") as file:
        file.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        file.writeframes(pcm.tobytes())
    replay = _capture("replay", path=wav)
    assert [len(block.raw) for block in replay] == [128, 1]
    assert [block.start_time for block in replay] == [0, 128 / 8000]
    assert b"".join(_bits(block.raw) for block in replay) == _bits(pcm)
    assert b"".join(_bits(block.values) for block in replay) == _bits(pcm / 32768)
