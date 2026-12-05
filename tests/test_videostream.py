# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""videostream: ring buffer, stateful ops, pipeline, uint8 reader — pinned against closed forms and videops."""
import os
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import videostream as VS  # noqa: E402
import videops  # noqa: E402
import video  # noqa: E402
import opsvideostream  # noqa: E402


def _clip(t=12, h=16, w=20, seed=0):
    rng = np.random.default_rng(seed)
    base = rng.random((h, w))
    vid = np.empty((t, h, w))
    for i in range(t):
        vid[i] = np.clip(base + 0.05 * rng.standard_normal((h, w)), 0, 1)
        if 4 <= i < 8:                                  # a transient object
            vid[i, 4:9, 6:12] = 1.0
    return vid


def _u8(vid):
    return np.round(vid * 255).astype(np.uint8)


# --------------------------------------------------------------------------- ring
def test_ring_order_and_capacity():
    r = VS.FrameRing(3)
    for i in range(5):
        r.push(np.full((2, 2), i, np.uint8))
    assert len(r) == 3 and r.full and r.total == 5
    w = r.window()
    assert w.shape == (3, 2, 2) and [int(x[0, 0]) for x in w] == [2, 3, 4]
    assert int(r.latest[0, 0]) == 4
    assert r.nbytes() == 3 * 4
    r.reset()
    assert len(r) == 0 and r.nbytes() == 12          # allocation kept
    with pytest.raises(ValueError):
        r.window()


def test_ring_refuses_shape_and_dtype_change():
    r = VS.FrameRing(2)
    r.push(np.zeros((4, 4)))
    with pytest.raises(ValueError, match="does not match"):
        r.push(np.zeros((4, 5)))
    with pytest.raises(ValueError, match="does not match"):
        r.push(np.zeros((4, 4), np.uint8))
    with pytest.raises(ValueError, match="non-finite"):
        r.push(np.full((4, 4), np.nan))
    with pytest.raises(ValueError):
        VS.FrameRing(0)
    with pytest.raises(ValueError):
        VS.FrameRing(True)


def test_ring_partial_window_before_full():
    r = VS.FrameRing(4)
    r.push(np.ones((2, 2)))
    r.push(np.zeros((2, 2)))
    assert r.window().shape == (2, 2, 2) and not r.full


# --------------------------------------------------------------------------- window ops == explicit windows
def _ref_window(vid, n, fn):
    out = np.empty_like(vid)
    for t in range(vid.shape[0]):
        out[t] = fn(vid[max(0, t - n + 1):t + 1], axis=0)
    return out


def test_temporal_median_window_matches_explicit():
    vid = _clip()
    got = VS.temporal_median_window(vid, 5)
    np.testing.assert_allclose(got, _ref_window(vid, 5, np.median), atol=0, rtol=0)
    # window == T reproduces the whole-clip videops median on the last frame
    assert np.allclose(VS.temporal_median_window(vid, vid.shape[0])[-1], videops.temporal_median(vid))


def test_moving_average_window_matches_explicit_and_videops_interior():
    vid = _clip()
    got = VS.moving_average_window(vid, 3)
    np.testing.assert_allclose(got, _ref_window(vid, 3, np.mean), atol=1e-12)
    # causal window of 3 at t equals the centred videops window at t-1 (interior only)
    cen = videops.moving_average(vid, 3)
    np.testing.assert_allclose(got[2:], cen[1:-1], atol=1e-12)


def test_background_subtraction_window_matches_explicit():
    vid = _clip()
    got = VS.background_subtraction_window(vid, 5, 0.3)
    bg = _ref_window(vid, 5, np.median)
    np.testing.assert_array_equal(got, (np.abs(vid - bg) > 0.3).astype(np.float64))
    assert got[6, 5, 8] == 1.0 or got[4, 5, 8] == 1.0          # the transient object is found
    # window == T on the last frame equals videops on the last frame
    full = VS.background_subtraction_window(vid, vid.shape[0], 0.3)[-1]
    np.testing.assert_array_equal(full, videops.background_subtraction(vid, 0.3)[-1])


def test_frame_difference_causal_matches_videops_shifted():
    vid = _clip()
    got = VS.frame_difference_causal(vid)
    assert got.shape == vid.shape and np.all(got[0] == 0)
    np.testing.assert_allclose(got[1:], videops.frame_difference(vid), atol=1e-12)


def test_exponential_background_closed_form():
    vid = _clip(t=6)
    a = 0.2
    got = VS.exponential_background(vid, a)
    bg = vid[0].copy()
    for t in range(1, 6):
        bg = (1 - a) * bg + a * vid[t]
        np.testing.assert_allclose(got[t], bg, atol=1e-12)
    fg = VS.exponential_foreground(vid, a, 0.3)
    assert fg.shape == vid.shape and set(np.unique(fg)) <= {0.0, 1.0}
    assert fg[5].sum() > 0                                     # object 4..7 vs slow background
    with pytest.raises(ValueError):
        VS.exponential_background(vid, 1.5)


def test_running_mean_std_equals_numpy():
    vid = _clip()
    r = VS.running_mean_std(vid)
    assert r["n"] == vid.shape[0]
    np.testing.assert_allclose(r["mean"], vid.mean(0), atol=1e-12)
    np.testing.assert_allclose(r["std"], vid.std(0), atol=1e-12)


def test_optical_flow_stream_matches_videops_shifted():
    vid = _clip(t=4, h=24, w=24)
    got = VS.optical_flow_magnitude_stream(vid, window=7, levels=1)
    assert got.shape == vid.shape and np.all(got[0] == 0)
    ref = videops.optical_flow_sequence(vid)
    # videops uses default LK kwargs; compare with the same kwargs through the class
    op = VS.OpticalFlowStream()
    out = VS.stream_replay(vid, op)
    np.testing.assert_allclose(out[1:], ref, atol=1e-12)
    assert op.last_flow is not None and op.last_flow[0].shape == vid.shape[1:]


# --------------------------------------------------------------------------- integer rings
def test_uint8_ring_gives_the_same_answer_as_float():
    vid = _clip()
    u8 = _u8(vid)
    f = u8.astype(np.float64) / 255.0
    for n in (1, 3, 5):
        np.testing.assert_allclose(VS.temporal_median_window(u8, n), VS.temporal_median_window(f, n), atol=1e-12)
        np.testing.assert_allclose(VS.moving_average_window(u8, n), VS.moving_average_window(f, n), atol=1e-12)
    np.testing.assert_allclose(VS.frame_difference_causal(u8), VS.frame_difference_causal(f), atol=1e-12)
    r8, rf = VS.running_mean_std(u8), VS.running_mean_std(f)
    np.testing.assert_allclose(r8["mean"], rf["mean"], atol=1e-12)
    op = VS.TemporalMedianWindow(5)
    op.push(u8[0])
    assert op.ring.dtype == np.uint8 and op.ring.nbytes() == 5 * u8[0].nbytes   # 8x smaller than float64
    assert op.state["ring_bytes"] == op.ring.nbytes()


def test_uint16_and_bool_frames():
    vid = _clip(t=3)
    u16 = np.round(vid * 65535).astype(np.uint16)
    np.testing.assert_allclose(VS.moving_average_window(u16, 2), VS.moving_average_window(u16.astype(np.float64) / 65535, 2), atol=1e-12)
    b = vid > 0.5
    out = VS.frame_difference_causal(b)
    assert out.shape == vid.shape and set(np.unique(out)) <= {0.0, 1.0}


def test_videostream_rejects_wide_unsigned_and_out_of_range_float_frames():
    with pytest.raises(ValueError, match="unsupported frame dtype"):
        VS.frame_difference_causal(np.array([[[0]], [[2**64 - 1]]], dtype=np.uint64))
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        VS.frame_difference_causal(np.array([[[0.0]], [[2.0]]]))


def test_frame_difference_uint16_full_range_is_one():
    vid = np.array([[[0]], [[65535]]], dtype=np.uint16)
    np.testing.assert_allclose(VS.frame_difference_causal(vid)[:, 0, 0], [0.0, 1.0])


# --------------------------------------------------------------------------- stateful op contract
def test_stateful_reset_and_refusal():
    op = VS.TemporalMedianWindow(3)
    for t in range(4):
        op.push(np.full((3, 3), t / 4))
    assert op.frames == 4 and op.state["stored"] == 3
    with pytest.raises(ValueError, match="refused"):
        op.push(np.zeros((3, 4)))
    assert op.frames == 4                                       # the bad frame did not count
    op.reset()
    assert op.frames == 0 and op.state["stored"] == 0 and op.state["shape"] is None
    op.push(np.zeros((5, 5)))                                   # a new stream with a new shape is fine
    assert op.state["shape"] == (5, 5)


def test_first_update_failure_rolls_back_metadata_but_later_failure_keeps_history():
    class FailsOnFirstAndThird(VS._RingOp):
        name = "fails_on_first_and_third"

        def __init__(self):
            super().__init__(2)
            self.calls = 0

        def _update(self, raw):
            self.ring.push(raw)
            self.calls += 1
            if self.calls in (1, 3):
                raise RuntimeError("update failed")
            return raw.astype(np.float64)

    op = FailsOnFirstAndThird()
    with pytest.raises(RuntimeError, match="update failed"):
        op.push(np.zeros((2, 2)))
    assert op.state["shape"] is None and op.state["dtype"] is None and op.frames == 0
    assert len(op.ring) == 0
    assert op.push(np.ones((3, 3))).shape == (3, 3)
    assert op.frames == 1
    with pytest.raises(RuntimeError, match="update failed"):
        op.push(np.full((3, 3), 0.5))
    assert op.state["shape"] == (3, 3) and op.frames == 1 and len(op.ring) == 2


def test_colour_stateful_ops_are_channelwise_and_flow_rejects_before_locking():
    # Three frames are intentional: the first two outputs of
    # ThreeFrameDifference are necessarily zero, so two frames would only
    # compare vacuous assertions.
    colour = np.array([
        [
            [[0.05, 0.15, 0.25], [0.35, 0.45, 0.55], [0.65, 0.75, 0.85]],
            [[0.12, 0.22, 0.32], [0.42, 0.52, 0.62], [0.72, 0.82, 0.92]],
        ],
        [
            [[0.10, 0.20, 0.30], [0.40, 0.50, 0.60], [0.70, 0.80, 0.90]],
            [[0.17, 0.27, 0.37], [0.47, 0.57, 0.67], [0.77, 0.87, 0.97]],
        ],
        [
            [[0.95, 0.05, 0.45], [0.05, 0.95, 0.55], [0.90, 0.10, 0.20]],
            [[0.85, 0.15, 0.35], [0.15, 0.85, 0.65], [0.80, 0.20, 0.30]],
        ],
    ], dtype=np.float64)
    factories = [
        ("TemporalMedianWindow", lambda: VS.TemporalMedianWindow(2), lambda out: out),
        ("MovingAverageWindow", lambda: VS.MovingAverageWindow(2), lambda out: out),
        ("BackgroundSubtractionWindow", lambda: VS.BackgroundSubtractionWindow(2, 0.1), lambda out: out),
        ("FrameDifference", VS.FrameDifference, lambda out: out),
        ("ExponentialBackground", VS.ExponentialBackground, lambda out: out),
        ("RunningStats", VS.RunningStats, lambda out: out["mean"]),
        ("MotionHistoryImage", lambda: VS.MotionHistoryImage(3, 0.1), lambda out: out),
        ("ThreeFrameDifference", lambda: VS.ThreeFrameDifference(0.1), lambda out: out),
        ("RunningGaussianForeground", VS.RunningGaussianForeground, lambda out: out),
    ]
    for name, factory, select in factories:
        colour_op = factory()
        colour_out = [select(colour_op.push(frame)) for frame in colour]
        for channel in range(3):
            gray_op = factory()
            gray_out = [select(gray_op.push(frame[..., channel])) for frame in colour]
            np.testing.assert_array_equal(
                np.stack(colour_out)[:, :, :, channel], np.stack(gray_out),
            )
        # 陰性対照: channel 0 の全チャンネル放送は本来の結果と一致してはならない。
        # Negative control: broadcasting channel 0 to every channel must differ.
        broadcast = np.repeat(np.stack(colour_out)[..., :1], 3, axis=-1)
        assert not np.array_equal(np.stack(colour_out), broadcast), name
        if name == "ThreeFrameDifference":
            assert np.count_nonzero(np.stack(colour_out)) > 0

    stats = VS.RunningStats()
    for frame in colour:
        got = stats.push(frame)
    expected = colour.mean(axis=0)
    np.testing.assert_allclose(got["mean"], expected, atol=1e-15, rtol=0)
    np.testing.assert_allclose(got["std"], colour.std(axis=0), atol=1e-15, rtol=0)
    assert got["mean"].shape == colour.shape[1:]
    assert got["std"].shape == colour.shape[1:] and got["n"] == len(colour)

    bilateral = VS.TemporalBilateral(2, 2.0, 0.2)
    colour_out = [bilateral.push(frame) for frame in colour]
    for channel in range(3):
        gray_op = VS.TemporalBilateral(2, 2.0, 0.2)
        gray_out = [gray_op.push(frame[..., channel]) for frame in colour]
        np.testing.assert_array_equal(
            np.stack(colour_out)[..., channel], np.stack(gray_out),
        )
    broadcast = np.repeat(np.stack(colour_out)[..., :1], 3, axis=-1)
    assert not np.array_equal(np.stack(colour_out), broadcast)

    flow = VS.OpticalFlowStream()
    with pytest.raises(ValueError, match="needs gray"):
        flow.push(np.zeros((2, 2, 3), np.uint8))
    assert flow.state["shape"] is None and flow.state["dtype"] is None and flow.frames == 0
    assert flow.push(np.zeros((2, 2), np.uint8)).shape == (2, 2)

    class ColourEcho(VS.StatefulOp):
        def _update(self, raw):
            return VS._to01(raw)

    echoed = ColourEcho().push(colour[0])
    assert echoed.shape == colour[0].shape


@pytest.mark.parametrize("on_error", ["raise", "fallback"])
def test_pipeline_first_colour_failure_resets_all_stateful_stages(on_error):
    pipe = VS.VideoPipeline([VS.FrameDifference(), VS.OpticalFlowStream()], on_error=on_error)
    colour = np.zeros((2, 2, 3), np.uint8)
    if on_error == "raise":
        with pytest.raises(ValueError, match="needs gray"):
            pipe.push(colour)
    else:
        assert pipe.push(colour) is None
    assert pipe._shape is None and pipe.frames == (0 if on_error == "raise" else 1)
    assert pipe._stages[0][4].state["shape"] is None
    assert pipe._stages[0][4].prev is None
    assert pipe._stages[1][4].state["shape"] is None
    out = pipe.push(np.zeros((2, 2), np.uint8))
    assert out.shape == (2, 2)
    assert pipe.stats()["frame_shape"] == (2, 2)


def test_stream_replay_validation():
    with pytest.raises(ValueError, match="StatefulOp"):
        VS.stream_replay(np.zeros((2, 3, 3)), lambda f: f)
    with pytest.raises(ValueError, match="\\(T, H, W\\)"):
        VS.stream_replay(np.zeros((3, 3)), VS.FrameDifference())
    with pytest.raises(ValueError, match="non-finite"):
        VS.stream_replay(np.full((2, 3, 3), np.inf), VS.FrameDifference())
    with pytest.raises(ValueError):
        VS.stream_replay([], VS.FrameDifference())
    with pytest.raises(ValueError, match="image per frame"):
        VS.stream_replay(np.zeros((2, 3, 3)), VS.RunningStats())
    # a frame list is accepted
    out = VS.stream_replay([np.zeros((3, 3)), np.ones((3, 3))], VS.FrameDifference())
    assert out[1].max() == 1.0


# --------------------------------------------------------------------------- pipeline
def test_pipeline_mixes_facade_ops_and_state():
    vid = _clip()
    pipe = VS.VideoPipeline([("gaussian", 0.2, 0.5), VS.BackgroundSubtractionWindow(5, 0.3)])
    outs = list(pipe.run(vid))
    assert len(outs) == vid.shape[0] and outs[6].shape == vid.shape[1:]
    st = pipe.stats()
    assert st["frames"] == 12 and st["stages"] == ["gaussian", "background_subtraction_window"]
    assert st["ring_bytes"] == 5 * vid[0].nbytes and st["ms_per_frame"] > 0
    # equals: facade op per frame, then the batch op
    import api
    g = np.stack([api.apply(f, "gaussian", 0.2, 0.5) for f in vid])
    np.testing.assert_array_equal(np.stack(outs), VS.background_subtraction_window(g, 5, 0.3))


def test_pipeline_uint8_input_converted_once_before_first_op():
    vid = _clip()
    u8 = _u8(vid)
    pipe = VS.VideoPipeline(["invert"])
    out = pipe.push(u8[0])
    import api
    np.testing.assert_allclose(out, api.apply(u8[0] / 255.0, "invert"), atol=1e-12)
    # a stateful first stage keeps the integer ring
    pipe2 = VS.VideoPipeline([VS.TemporalMedianWindow(3), "invert"])
    pipe2.push(u8[0])
    assert pipe2._stages[0][4].ring.dtype == np.uint8


def test_pipeline_refuses_shape_change_and_resets_state_on_failure():
    pipe = VS.VideoPipeline([VS.FrameDifference()])
    pipe.push(np.zeros((4, 4)))
    with pytest.raises(ValueError, match="refused"):
        pipe.push(np.zeros((4, 5)))
    pipe.reset()
    assert pipe.frames == 0 and pipe._stages[0][4].prev is None
    pipe.push(np.zeros((6, 6)))

    class Boom(VS.StatefulOp):
        name = "boom"

        def _update(self, raw):
            raise RuntimeError("kaboom")

    import backend_safe as bs
    # fail-soft (the facade default): recorded with source="stream", returns None, state reset
    p3 = VS.VideoPipeline([Boom()], on_error="fallback")
    # the ledger is a bounded ring (256): if earlier tests filled it, "before + 1"
    # can never hold. Start from an empty ledger so the delta is what is asserted.
    if hasattr(bs, "clear_fallbacks"):
        bs.clear_fallbacks()
    before = len(bs.fallbacks()) if hasattr(bs, "fallbacks") else None
    with bs.quiet_warnings() if hasattr(bs, "quiet_warnings") else _null():
        r = p3.push(np.zeros((2, 2)))
    assert r is None and p3._stages[0][4].frames == 0
    if before is not None:
        evs = bs.fallbacks()
        assert len(evs) == before + 1 and evs[-1]["source"] == "stream" and evs[-1]["name"] == "boom"
    p4 = VS.VideoPipeline([Boom()], on_error="raise")
    with pytest.raises(RuntimeError):
        p4.push(np.zeros((2, 2)))


def test_pipeline_failed_first_push_does_not_lock_input_shape():
    class FailsOnce(VS.StatefulOp):
        name = "pipeline_fails_once"

        def __init__(self):
            super().__init__()
            self.calls = 0

        def _update(self, raw):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("pipeline first update failed")
            return raw

    pipe = VS.VideoPipeline([FailsOnce()], on_error="fallback")
    assert pipe.push(np.zeros((2, 2))) is None
    assert pipe._shape is None and pipe.frames == 1
    assert pipe.push(np.ones((3, 3))).shape == (3, 3)
    assert pipe._shape == (3, 3) and pipe.frames == 2


class _null:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_pipeline_validation_and_callables():
    with pytest.raises(ValueError):
        VS.VideoPipeline([])
    with pytest.raises(ValueError):
        VS.VideoPipeline([42])
    pipe = VS.VideoPipeline([lambda f: f.sum()])
    assert pipe.push(np.ones((2, 2))) == 4.0
    assert list(pipe.run(np.ones((3, 2, 2)), max_frames=2)) == [4.0, 4.0]
    assert list(pipe.run(np.ones((3, 2, 2)), max_frames=0)) == []


# --------------------------------------------------------------------------- ledger
# --------------------------------------------------------------------------- motion (wave 2)
def test_motion_history_decays_by_one_over_tau_and_energy_is_binary():
    vid = _clip(t=12)
    tau = 5
    mhi = VS.motion_history_image(vid, tau=tau, threshold=0.2)
    mei = VS.motion_energy_image(vid, tau=tau, threshold=0.2)
    assert mhi.shape == vid.shape and mhi.min() >= 0.0 and mhi.max() <= 1.0
    np.testing.assert_array_equal(mei, (mhi > 0.0).astype(np.float64))       # MEI == (MHI > 0)
    # a pixel that stops moving decays by exactly 1/tau per frame, floored at 0
    op = VS.MotionHistoryImage(tau, 0.2)
    prev = None
    for t in range(vid.shape[0]):
        h = op.push(vid[t])
        if prev is not None:
            motion = np.abs(VS._to01(vid[t]) - VS._to01(vid[t - 1])) > 0.2
            expect = np.where(motion, 1.0, np.maximum(0.0, prev - 1.0 / tau))
            np.testing.assert_allclose(h, expect, atol=1e-12)
        prev = h.copy()
    np.testing.assert_allclose(VS.stream_replay(vid, VS.MotionHistoryImage(tau, 0.2)), mhi, atol=0)


def test_three_frame_difference_zero_start_and_is_and_of_two_diffs():
    vid = _clip(t=10)
    thr = 0.25
    out = VS.three_frame_difference(vid, threshold=thr)
    assert out.shape == vid.shape
    np.testing.assert_array_equal(out[0], 0.0)                               # need 2 diffs
    np.testing.assert_array_equal(out[1], 0.0)
    f = VS._to01(vid)
    for t in range(2, vid.shape[0]):
        # ★Collins (VSAM 2000): **両方とも現フレーム基準**。2026-09-05 までこのテストは
        # 連続ペア |f[t-1]-f[t-2]| を期待していて、実装の誤りを仕様として固定していた
        # (等速で動く一様な物体で常に全ゼロ —— 下の回帰テスト)。
        d_now = np.abs(f[t] - f[t - 1]) > thr
        d_prev = np.abs(f[t] - f[t - 2]) > thr
        np.testing.assert_array_equal(out[t], (d_now & d_prev).astype(np.float64))
    # ghost-free: a subset of the plain two-frame difference mask
    fd = VS.frame_difference_causal(vid) > thr
    assert np.all((out > 0)[2:] <= fd[2:])


def test_three_frame_diff_uint8_matches_float():
    vid = _clip(t=8)
    np.testing.assert_allclose(VS.three_frame_difference(_u8(vid), 0.2),
                               VS.three_frame_difference(vid, 0.2), atol=1e-12)


# --------------------------------------------------------------------------- adaptive background (wave 2)
def test_running_gaussian_first_frame_is_all_background_and_static_stays_quiet():
    rng = np.random.default_rng(3)
    base = rng.random((16, 20))
    vid = np.stack([base] * 6)                       # perfectly static
    fg = VS.running_gaussian_foreground(vid, alpha=0.05, k=2.5)
    np.testing.assert_array_equal(fg, 0.0)           # nothing ever moves -> no foreground
    bg = VS.running_gaussian_background(vid)
    np.testing.assert_allclose(bg[-1], base, atol=1e-12)


def test_running_gaussian_flags_a_sudden_bright_patch():
    rng = np.random.default_rng(4)
    base = 0.3 + 0.01 * rng.standard_normal((24, 24))
    vid = np.clip(np.stack([base + 0.01 * rng.standard_normal((24, 24)) for _ in range(8)]), 0, 1)
    vid[5, 8:16, 8:16] = 0.95                         # a bright object appears at t=5
    fg = VS.running_gaussian_foreground(vid, alpha=0.02, k=3.0, var_init=1e-3)
    assert fg[5, 8:16, 8:16].mean() > 0.9             # the patch is foreground
    assert fg[1:5].mean() < 0.05                      # quiet before it appears


# --------------------------------------------------------------------------- temporal denoise / restore (wave 2)
def test_temporal_bilateral_reduces_to_moving_average_when_range_is_flat():
    vid = _clip(t=10)
    # sigma_t, sigma_r huge -> every weight ~1 -> plain causal mean over the window
    got = VS.temporal_bilateral(vid, window=4, sigma_t=1e6, sigma_r=1e6)
    ref = VS.moving_average_window(vid, window=4)
    np.testing.assert_allclose(got, ref, atol=1e-9)


def test_temporal_bilateral_denoises_static_and_keeps_constant():
    rng = np.random.default_rng(5)
    truth = rng.random((20, 20))
    vid = np.clip(np.stack([truth + 0.05 * rng.standard_normal((20, 20)) for _ in range(9)]), 0, 1)
    den = VS.temporal_bilateral(vid, window=5, sigma_t=3.0, sigma_r=0.2)
    # denoised last frame is closer to the truth than the raw noisy frame
    assert np.abs(den[-1] - truth).mean() < np.abs(vid[-1] - truth).mean()
    const = np.full((3, 8, 8), 0.4)
    np.testing.assert_allclose(VS.temporal_bilateral(const, 3, 2.0, 0.1), const, atol=1e-12)
    np.testing.assert_allclose(VS.stream_replay(vid, VS.TemporalBilateral(5, 3.0, 0.2)), den, atol=0)


def test_deflicker_cancels_brightness_pumping_and_passes_first_frame():
    rng = np.random.default_rng(6)
    base = rng.random((16, 16))
    vid = np.stack([np.clip(base * g, 0, 1) for g in [1.0, 1.3, 0.8, 1.2, 0.85, 1.1]])
    out = VS.deflicker(vid, alpha=0.1)
    np.testing.assert_allclose(out[0], VS._to01(vid[0]), atol=1e-12)          # first frame passes through
    assert out.mean(axis=(1, 2)).std() < vid.mean(axis=(1, 2)).std()          # pumping reduced
    flat = np.stack([base] * 5)
    np.testing.assert_allclose(VS.deflicker(flat), flat, atol=1e-12)          # constant brightness -> unchanged


# --------------------------------------------------------------------------- shot detection (wave 2)
def test_scene_cut_detects_a_hard_cut_and_is_quiet_otherwise():
    rng = np.random.default_rng(7)
    a = 0.2 + 0.02 * rng.standard_normal((5, 24, 24))
    b = 0.8 + 0.02 * rng.standard_normal((5, 24, 24))
    vid = np.clip(np.concatenate([a, b]), 0, 1)
    r = VS.scene_cut_detection(vid, bins=32, threshold=0.3)
    assert r["distance"][0] == 0.0 and r["n"] == 10
    assert r["cut"].dtype == bool and r["cut"][5] and r["cut"].sum() == 1       # exactly the join at t=5
    assert r["distance"][5] > r["distance"][1:5].max()                          # the cut is the biggest jump


def test_scene_cut_no_cut_on_static_clip():
    vid = np.stack([np.full((12, 12), 0.5)] * 6)
    r = VS.scene_cut_detection(vid, threshold=0.1)
    assert not r["cut"].any() and np.allclose(r["distance"], 0.0)


def test_ledger_is_connected():
    assert not opsvideostream.missing()
    assert len(opsvideostream.OPSVIDEOSTREAM) == 16
    assert opsvideostream.categories() == ["window", "recursive", "flow", "motion",
                                           "background", "denoise", "restore", "analysis"]
    for n, m in opsvideostream.OPSVIDEOSTREAM.items():
        assert m["in"] == ["video"] and m["out"] in ("video", "table") and m["doc"]
        assert n in VS.__all__
    vid = _clip(t=4)
    out = opsvideostream.call("temporal_median_window", vid, window=2)
    assert out.shape == vid.shape
    assert set(opsvideostream.call("running_mean_std", vid)) == {"mean", "std", "n"}
    import api
    for n in opsvideostream.OPSVIDEOSTREAM:
        assert hasattr(api, n), n
    assert hasattr(api, "VideoPipeline") and hasattr(api, "FrameRing")


# --------------------------------------------------------------------------- reader uint8 pass-through
def test_gray_u8_matches_rec601_and_cv2_within_1lsb():
    rng = np.random.default_rng(1)
    rgb = rng.integers(0, 256, (8, 9, 3), np.uint8)
    g_np = video._gray_u8(rgb, "numpy")
    w = rgb.astype(np.uint32)
    ref = (299 * w[..., 0] + 587 * w[..., 1] + 114 * w[..., 2] + 500) // 1000
    np.testing.assert_array_equal(g_np, ref.astype(np.uint8))
    assert g_np.dtype == np.uint8
    g_auto = video._gray_u8(rgb, "auto")
    assert np.abs(g_auto.astype(int) - g_np.astype(int)).max() <= 1
    with pytest.raises(ValueError):
        video._gray_u8(rgb, "gpu")
    # float64 path and uint8 path agree within 1/255
    f = video._coerce(rgb, True)
    u = video._coerce(rgb, True, "uint8", "numpy")
    assert np.abs(f - u / 255.0).max() <= 1.0 / 255.0 + 1e-12
    assert video._coerce(rgb, False, "uint8") is rgb or np.shares_memory(video._coerce(rgb, False, "uint8"), rgb)
    with pytest.raises(ValueError):
        video._coerce(rgb, True, "int8")
    # a float frame asked for as uint8 is honoured
    assert video._coerce(np.full((2, 2), 0.5), True, "uint8").dtype == np.uint8


def test_iter_frames_uint8_pass_through(tmp_path):
    rng = np.random.default_rng(2)
    frames = [rng.integers(0, 256, (12, 16, 3), np.uint8) for _ in range(4)]
    path = str(tmp_path / "clip.gif")
    try:
        video.write_video(path, frames, fps=5)
    except RuntimeError as e:                                   # no Pillow/imageio in this env
        pytest.skip(str(e))
    u8 = list(video.iter_frames(path, gray=True, dtype="uint8"))
    assert len(u8) == 4 and u8[0].dtype == np.uint8 and u8[0].shape == (12, 16)
    f64 = video.read_frames(path, gray=True)
    assert f64.dtype == np.float64
    assert np.abs(f64 - np.stack(u8) / 255.0).max() <= 1.0 / 255.0 + 1e-12
    rgb = video.read_frames(path, gray=False, dtype="uint8")
    assert rgb.shape == (4, 12, 16, 3) and rgb.dtype == np.uint8
    with pytest.raises(ValueError):
        list(video.iter_frames(path, dtype="float32"))
    with pytest.raises(ValueError):
        list(video.iter_frames(path, gray_backend="cuda"))
    # the stream end to end
    pipe = VS.VideoPipeline([VS.FrameDifference()])
    outs = list(pipe.run(video.iter_frames(path, dtype="uint8")))
    assert len(outs) == 4 and outs[0].max() == 0.0 and outs[1].dtype == np.float64


def test_three_frame_difference_sees_a_uniform_rigid_body_moving_at_constant_speed():
    """★連続ペアの AND だと**常に全ゼロ**になっていた場面(Fable レビュー 2026-09-05)。

    幅 10 px の一様な矩形が 1〜3 px/frame で動く。変化帯は step 幅の細い帯なので、
    連続ペアの帯どうしは交わらない。Collins 式(現フレーム基準)なら 200〜440 画素。
    """
    def clip(step, w=10, T=12, n=32):
        vid = np.zeros((T, n, n))
        for t in range(T):
            vid[t, 10:20, 2 + step * t:2 + w + step * t] = 1.0
        return vid
    for step, floor in ((1, 150), (2, 300), (3, 350)):
        n = int((VS.three_frame_difference(clip(step), 0.1) > 0).sum())
        assert n >= floor, "step=%d で %d 画素しか検出しない(旧実装は 0)" % (step, n)
