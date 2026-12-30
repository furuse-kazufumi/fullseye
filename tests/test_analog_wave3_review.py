# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Seeded factory-waveform trials with known truth. / 真値が既知の工業波形の乱数試験。"""

import math

import numpy as np
import pytest

import fullseye as fs

TRIALS = 100


def _edges(rng, kind):
    dt = rng.uniform(0.0003, 0.002)
    t = np.arange(160) * dt
    low, high = rng.uniform([-12, 2], [-2, 13])
    y = np.zeros(t.size)
    y[40:110] = 1
    ordinary = kind == "ordinary"
    if ordinary:
        rising = np.arange(40, 47) + rng.uniform(0.15, 0.85)
        falling = np.arange(106, 111) + rng.uniform(0.15, 0.85)
        rise, fall = rising[[0, -1]], falling[[0, -1]]
        y = np.interp(t / dt, np.r_[rise, fall], [0, 1, 1, 0])
        width = (fall.mean() - rise.mean()) * dt
        if rng.integers(2):
            y = y + rng.normal(0, 0.0003, t.size)
    elif kind == "pressure-switch-slow-ramp":
        u = np.arange(t.size)
        y = np.sin(np.pi / 2 * np.clip((u - 37.1) / 18.2, 0, 1)) ** 2
        y *= np.cos(np.pi / 2 * np.clip((u - 101.2) / 12.2, 0, 1)) ** 2
        width = (101.2 + 12.2 / 2 - 37.1 - 18.2 / 2) * dt
        ordinary = True
    elif kind == "hydraulic-switch-precursor":
        # A half-height precursor can be mistaken for the main switch. / 半高の先行波を本遷移と取り違えうる。
        y[36:40] = [0.22, 0.67, 0.48, 0.06]
        y[40] = 0.44
        width = (109.5 - (40 + (0.5 - 0.44) / (1 - 0.44))) * dt
        ordinary = True
    else:
        offset = 110 if kind == "closing-dwell" else 40
        level = rng.uniform(0.22, 0.78)
        y[offset:offset + 4] = level + rng.uniform(-0.0006, 0.0006, 4)
        if kind == "noisy-stroke-dwell":
            y += rng.normal(0, 0.002, t.size)
        if kind == "irregular-clock-dwell":
            t += rng.uniform(-0.1 * dt, 0.1 * dt, t.size)
    try:
        result = fs.waveform_edges((t, low + (high - low) * y))
    except ValueError:
        return False, False
    if kind == "noisy-stroke-dwell":
        return True, result["within_contract"] or not result["notice"].startswith("Outside")
    if not ordinary:
        shelf = low + (high - low) * level
        truth = [low, high, shelf, low] if kind == "closing-dwell" else [low, shelf, high, low]
        fits = result.get("candidate_details", [result])
        wrong = result["width"] is not None or not any(
            fit.get("levels_seen") == 3 and fit["transitions"] == 3
            and len(fit["levels"]) == len(truth)
            and np.allclose([entry["value"] for entry in fit["levels"]], truth, rtol=0., atol=.007 * (high - low))
            for fit in fits)
        return True, wrong
    measured = result["width"]
    wrong = (result["transitions"] != 2 or measured is None
             or not measured["lower"] <= width <= measured["upper"]
             or abs(result["low"]["value"] - low) > 0.001 * (high - low))
    return True, wrong


def _harmonics(rng, kind):
    rate = rng.uniform(1022, 1250)
    n = int(rng.integers(34, 153))
    width = rate / n
    missing = kind in {"missing-shaft", "missing-mains", "missing-resolver"}
    if kind in {"short-test-tone", "short-harmonic-tone"}:
        f = width * rng.uniform(1.002, 1.8)
    elif kind in {"high-test-tone", "high-harmonic-tone"}:
        f = rate / 2 - width * rng.uniform(0.11, 1.30)
    elif kind == "induction-resonance-near-fold":
        f = rate / 3 + rng.choice([-1, 1]) * width * rng.uniform(0.08, 0.45)
    elif kind == "resolver-near-double-fold":
        f = rate / 4 + rng.choice([-1, 1]) * width * rng.uniform(0.08, 0.45)
    else:
        f = rate * rng.uniform(0.062, 0.112)
    phase = (2 * np.pi * f / rate) * np.arange(n)
    dc = rng.uniform(-1.2, -0.3)
    y = np.full(n, dc)
    if not missing:
        y += np.sin(phase + rng.uniform(-np.pi, np.pi))
    second = 0.26 if "harmonic-tone" in kind or "fold" in kind or kind in {"ordinary", "missing-shaft",
                                                                         "missing-resolver"} else 0.0
    third = 0.31 if kind in {"missing-mains", "missing-resolver"} else 0.0
    y += second * np.cos(2 * phase + rng.uniform(-np.pi, np.pi))
    y += third * np.sin(3 * phase + rng.uniform(-np.pi, np.pi))
    options = {"fundamental_hz": f} if missing else {}
    try:
        result = fs.waveform_harmonics(y, rate=rate, harmonic_count=3, **options)
    except ValueError:
        return False, False
    if missing:
        return result["thd"] is not None, result["thd"] is not None
    measured = result["fundamental"]
    wrong = (not measured["lower"] - 1e-9 <= f <= measured["upper"] + 1e-9
             or result["thd"] is None or abs(result["thd"] - second) > 1e-7)
    return True, wrong


def _envelope(rng, kind):
    x = np.linspace(0, 1, 61)
    slope = rng.uniform(-7, 7)
    nominal = 2 + slope * x
    if kind in {"servo-notched-force", "acoustic-welder-rebound"}:
        nominal += rng.uniform(1, 5) * np.maximum(0, x - 0.4)
    offsets = (np.zeros(20) if kind == "acoustic-welder-rebound"
               else np.tile(np.linspace(-0.15, 0.15, 10), 2))
    refs = {"time": x, **{str(i): nominal + delta for i, delta in enumerate(offsets)}}
    dense = np.sort(np.r_[x, x[:-1] + rng.uniform(0.2, 0.8, x.size - 1) * np.diff(x)])
    ordinary = kind == "ordinary"
    if ordinary:
        result = fs.waveform_envelope_check(refs, (x, nominal + rng.uniform(-0.07, 0.07)))
        return result["status"] != "cannot_tell", result["status"] == "fail"
    options = {}
    values = np.interp(dense, x, nominal)
    direction = -1 if kind in {"servo-notched-force", "plating-current-drop"} else 1
    index = int(rng.integers(16, x.size - 17))
    amplitude = rng.uniform(0.9, 8)
    values[2 * index + 1] += direction * amplitude
    where = dense[2 * index + 1]
    if kind == "acoustic-welder-rebound":
        # A commanded offset needs registration, but the off-grid rebound must remain. / 指令のずれを補正しても格子間の跳ね返りを残す。
        shift = x[1]
        dense = np.r_[0, shift / 2, dense + shift]
        values = np.r_[nominal[0] - slope * shift, nominal[0] - slope * shift / 2, values]
        options = {"max_shift": shift, "max_gap": 2 * shift}
        where += shift
    result = fs.waveform_envelope_check(refs, (dense, values), **options)
    if result["status"] != "fail":
        return result["status"] == "pass", result["status"] == "pass"
    peak = max(result["intervals"], key=lambda entry: entry["peak_excess"])
    expected = amplitude - result["half_width"]
    wrong = (peak["side"] != direction or not math.isclose(peak["peak_excess"], expected, abs_tol=0.03)
             or not math.isclose(peak["start"], where - result["shift"], abs_tol=1e-12))
    return True, wrong


def _sensor(rng, kind):
    tick = int(rng.choice([10, 20, 25, 40, 50]))
    start = int(rng.integers(-900, 12000))
    if kind == "epoch-historian-window":
        start += 1_680_000_000_000
    t = (start + tick * np.arange(9)) / 1000
    options = dict(unit="bar", output_low=-35, output_high=45, stuck_duration=4 * tick / 1000)
    plateau = rng.uniform(9, 12)
    y = np.r_[5, 6, np.repeat(plateau, 5), 15, 18]
    truth = ["ok"] * y.size
    if kind == "ordinary":
        y = np.linspace(4, 20, y.size)
    elif kind == "meter-short-of-timer":
        t[6] -= tick / 1000 * 1e-4
    elif kind == "load-cell-interrupted-hold":
        y[4] = 3.6
        truth[4] = "below_range"
    else:
        truth[2:7] = ["stuck"] * 5
        if kind == "reversing-pressure-count":
            options.update(output_low=45, output_high=-35, stuck_tolerance=0.125)
            y[3:6:2] = plateau + 0.125
    result = fs.scale_sensor_signal((t, y), **options)
    values = options["output_low"] + (options["output_high"] - options["output_low"]) * (y - 4) / 16
    return True, result["status"] != truth or not np.allclose(result["value"], values, atol=1e-12, rtol=0)


def _alignment(rng, kind):
    rate = float(rng.choice([16384, 32768, 65536]))
    epoch = float(rng.integers(1_400_000_000, 1_900_000_000))
    if kind == "negative-clock-origin":
        epoch = -epoch
    xa = epoch + np.arange(35) / rate
    off = rng.choice([2, 3, 4]) * np.spacing(abs(epoch))
    xb = xa + off
    ordinary = kind == "ordinary"
    if kind == "late-scan-support":
        xb = xa - off
    if kind == "sparse-encoder-restart":
        xb = xb[np.r_[0:9, 13:35]]
    if ordinary:
        xb = xa
    slope = rng.choice([-1, 1]) * rng.uniform(2e5, 8e5)
    if kind == "optoisolator-fast-slew":
        slope *= 200
    try:
        result = fs.align_signals((xa, xa - epoch), (xb, 7 + slope * (xb - epoch)),
                                  rate_a=rate, rate_b=rate)
    except ValueError:
        return False, False
    grid = result["time"]
    valid = (grid >= xb[0]) & (grid <= xb[-1])
    if kind == "sparse-encoder-restart":
        valid &= (grid <= xb[8]) | (grid >= xb[9])
    expected = 7 + slope * (grid[valid] - epoch)
    actual = np.asarray(result["b"], dtype=float)
    tail = max(0.0, float(xb[-1] - grid[-1]))
    support_a = (grid >= xa[0]) & (grid <= xa[-1])
    wrong = (not np.array_equal(result["valid_a"], support_a)
             or not np.array_equal(result["valid_b"], valid) or not np.isnan(actual[~valid]).all()
             or not np.allclose(actual[valid], expected, atol=1e-9, rtol=1e-14)
             or grid[-1] > max(xa[-1], xb[-1]) or result["b_end_offset_s"] != tail)
    return True, wrong


REVIEW = {
    _edges: ("opening-dwell", "closing-dwell", "noisy-stroke-dwell", "irregular-clock-dwell"),
    _harmonics: ("short-test-tone", "short-harmonic-tone", "high-test-tone", "high-harmonic-tone",
                 "missing-shaft", "missing-mains", "missing-resolver"),
    _envelope: ("servo-peaked-force", "servo-notched-force", "servo-pressure-impulse"),
    _sensor: ("decimal-transmitter", "reversing-pressure-count", "epoch-historian-window"),
    _alignment: ("early-line-scan", "late-scan-support", "negative-clock-origin"),
}

FACTORY = {
    _edges: ("pressure-switch-slow-ramp", "hydraulic-switch-precursor"),
    _harmonics: ("induction-resonance-near-fold", "resolver-near-double-fold"),
    _envelope: ("acoustic-welder-rebound", "plating-current-drop"),
    _sensor: ("meter-short-of-timer", "load-cell-interrupted-hold"),
    _alignment: ("sparse-encoder-restart", "optoisolator-fast-slew"),
}

_GROUPS = [(run, kind) for suite in (REVIEW, FACTORY) for run, kinds in suite.items() for kind in kinds]
_GROUPS += [(run, "ordinary") for run in REVIEW]


def measure(run, kind):
    seed = 31139 + 17 * _GROUPS.index((run, kind))
    rng = np.random.default_rng(seed)
    outcomes = [run(rng, kind) for _ in range(TRIALS)]
    answered, wrong = (sum(map(int, column)) for column in zip(*outcomes, strict=True))
    return answered, wrong


@pytest.mark.parametrize(("run", "kind"), _GROUPS, ids=[f"{run.__name__[1:]}-{kind}" for run, kind in _GROUPS])
def test_wave3_known_truth(run, kind):
    answered, wrong = measure(run, kind)
    print(f"{run.__name__[1:]} {kind}: answered {answered}/{TRIALS}, wrong {wrong}/{TRIALS}")
    assert wrong == 0
    assert answered == (0 if kind.startswith("missing-") else TRIALS)
