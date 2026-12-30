# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Inspect synthetic stereo WAV channels. / 合成ステレオ WAV のチャンネルを調べる。"""

import argparse
import io
import wave

import numpy as np

import fullseye as fs


def main(show=False):
    """Check signed samples, bin amplitude and axes. / 符号、ビン振幅、軸を検算する。"""
    rate, win, hop = 8192, 256, 128
    # A quarter-scale cosine with an exactly opposite right channel.
    # 左は 1/4 FS の余弦波、右は正確な逆相。
    left = np.tile([8192, 0, -8192, 0], 128)
    pcm = np.column_stack((left, -left)).astype("<i2")
    with io.BytesIO() as buffer:
        with wave.open(buffer, "wb") as wav:
            wav.setparams((2, 2, rate, 0, "NONE", ""))
            wav.writeframes(pcm.tobytes())
        audio = fs.read_wav_channels(buffer.getvalue())

    np.testing.assert_array_equal(audio["channel_1"], left / 32768)
    np.testing.assert_array_equal(audio["channel_2"], -left / 32768)
    assert audio["rate"] == rate
    assert audio["time_origin"] == 0.0
    spec = fs.spectrogram_calibrated(audio, win=win, hop=hop, db_ref=1.0)
    k = win // 4
    np.testing.assert_array_equal(spec["magnitude"].argmax(axis=0), [k, k, k])
    np.testing.assert_allclose(spec["magnitude"][k], 0.25, atol=1e-15, rtol=0)
    np.testing.assert_allclose(spec["times"], (np.array([0, hop, 2 * hop]) + 127.5) / rate, atol=0, rtol=0)
    np.testing.assert_allclose(spec["db"][k], 20 * np.log10(0.25), atol=1e-12, rtol=0)
    assert spec["freqs"][k] == rate / 4
    print(f"PASS: {spec['freqs'][k]:g} Hz, {spec['magnitude'][k, 0]:g} FS, "
          f"{spec['db'][k, 0]:.4f} dB re 1 FS, first centre {spec['times'][0]:.9f} s")
    if show:
        fs.show(audio, window="Waveform")
        fs.show(spec, window="Spectrogram")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show", action="store_true", help="Display the waveform and spectrogram")
    main(parser.parse_args().show)
