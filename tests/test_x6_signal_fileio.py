"""Regression tests for the 2026-12-04 signal/file-I/O bug-hunt fixes."""

import numpy as np
import pytest

import events
import video
import videostream
import dsp
import signal1d


def test_event_apis_reject_empty_images_before_reduction():
    for fn in (events.event_rate, events.event_image):
        with pytest.raises(ValueError, match="positive height and width"):
            fn([], [])


def test_video_writer_rejects_nonfinite_float_pixels(tmp_path):
    bad = np.array([[0.0, np.nan], [np.inf, -np.inf]], dtype=np.float64)
    with pytest.raises(ValueError, match="finite"):
        video._to_uint8_frame(bad)
    path = tmp_path / "nonfinite.gif"
    with pytest.raises(ValueError, match="finite"):
        video.write_video(path, [bad], fps=5.0)
    assert not path.exists()


def test_videostream_rejects_signed_integer_frames():
    clip = np.array([[[-128]], [[127]]], dtype=np.int8)
    with pytest.raises(ValueError, match="signed integers"):
        videostream.frame_difference_causal(clip)


def test_signal_apis_reject_complex_samples_before_float_cast():
    signal = np.array([1.0 + 2.0j, 2.0 + 3.0j, 3.0 + 4.0j])
    with pytest.raises(ValueError, match="real-valued"):
        dsp.spectrum(signal, rate=1.0)
    with pytest.raises(ValueError, match="real-valued"):
        signal1d.fft_spectrum(signal)
