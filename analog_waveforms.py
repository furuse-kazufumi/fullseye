# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Waveform timing and sine-fit measurements. / 波形の時間計測と正弦波当てはめ。"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import NamedTuple

import numpy as np

from analog_records import _CLOCK_PRECISION_REASON, _axis_steps, _bounded_minimum, _clock_is_coarse, _pairs, _positive, _scalar
from backend_safe import require_int_param
from fsi18n import msg

__all__ = ["waveform_edges", "waveform_harmonics"]

_PRESENCE_ALPHA = .01
_PROVISIONAL = ("overshoot", "undershoot", "rise_settling_time", "fall_settling_time")
_MIN_PERIOD_SAMPLES = 8
_MIN_FLAT_SAMPLES = 10
_MAX_PLATEAU_NOISE = .05
_MIN_NORMALIZED_STEP = 1e-12
_DWELL_CONFIDENCE_MULTIPLIER = 2.7
_EDGE_PERIOD_GUIDANCE = "Period measurement needs at least 8 samples per period and 3 flat samples at each level."
_EDGE_WIDTH_GUIDANCE = ("The edges take at least half the pulse width. The width and duty point estimates can "
                        "be off by more than 5%. Use their intervals to decide.")
_OUTSIDE_CONDITIONS = "Outside the two-level measurement conditions."


@lru_cache(maxsize=256)
def _projection_threshold(size, rank, trials, alpha=_PRESENCE_ALPHA):
    """Bonferroni bound for Gaussian projections after removing DC. / DC 除去後のガウス射影に対するボンフェローニ上限。"""
    from scipy.special import betaincinv

    return float(betaincinv(rank / 2, (size - 1 - rank) / 2, 1 - alpha / trials))


def _scan_dwells(y, minimum, *, alpha=_PRESENCE_ALPHA):
    """Scan fixed windows against the record mean. / 固定窓を全体平均と比較する。"""
    size = y.size
    centred = y - y.mean()
    energy = centred @ centred
    widths = (minimum, 3, 4, 6, 8, 12, 16) if size < 128 else (minimum, 4, 8, 16)
    widths += tuple(1 << p for p in range(5, (size // 2).bit_length()))
    widths = tuple(w for w in widths if w <= size // 2)
    if not widths or energy == 0:
        return False, 0.
    cumulative = np.r_[0., centred.cumsum()]
    critical = _projection_threshold(size, 1, sum(size - w + 1 for w in widths), alpha)
    sensitivity = math.inf
    for w in widths:
        peak = np.max(np.abs(cumulative[w:] - cumulative[:-w]))
        norm = w * (1 - w / size)
        threshold = math.sqrt(critical * energy / norm)
        if peak > threshold * norm:
            return True, threshold
        sensitivity = min(sensitivity, threshold)
    return False, sensitivity


def _line_present(power, size, *, alpha):
    """Test orthogonal Fourier bins of a white record. / 白色記録の直交フーリエ成分を検定する。"""
    energy = power.sum()
    if size % 2 == 0:
        if power[-1] > energy * _projection_threshold(size, 1, power.size, alpha):
            return True
        power = power[:-1]
    return bool(power.size and power.max() > energy * _projection_threshold(size, 2, (size // 2), alpha))


def _fourier_power(spectrum, size):
    power = np.abs(spectrum[1:]) ** 2
    if size % 2 == 0:
        power[-1] *= .5
    return power


def _step_contrast(y, *, alpha):
    """Test compact changes in Gaussian increments. / ガウス増分中の局所的な変化を検定する。"""
    size = y.size
    centred = y - y.mean()
    energy = centred @ centred
    widths = (1, 2, 3, 5, 8, 12, 18, 27, 40, 60)
    widths = tuple(w for w in widths if w <= size // 3)
    critical = energy * _projection_threshold(size, 1, sum(size - w + 1 for w in widths), alpha)
    cumulative = np.r_[0., centred.cumsum()]
    return any(np.max(np.abs(cumulative[w:] - cumulative[:-w])) ** 2 > w * (1 - w / size) * critical
               for w in widths)


def _localized_change(y):
    """Compare an abrupt contrast with background changes at its scale. / 急なレベル差を同じ尺度の背景変動と比較する。"""
    size = y.size
    total = np.r_[0., (y - y.mean()).cumsum()]
    for width in (2, 4, 7, 12, 20, 34, 56):
        if size < 4 * width:
            break
        sums = total[width:] - total[:-width]
        change = sums[width:] - sums[:-width]
        # Block contrasts include white measurement noise as well as wander.
        # ブロック差には白色測定雑音と基線変動の両方が入る。
        noise = np.median(np.abs(change - np.median(change))) / .67449
        peak = np.max(np.abs(change))
        if peak > max(5.7 * noise, .16 * width * np.ptp(y)):
            return True
    return False


def _separated_dwells(y, noise):
    """Look for two supported bands when a transition occupies much of the record. / 遷移が記録の大部分を占めるとき支持のある二つの帯を探す。"""
    low, high = np.quantile(y, [.12, .88])
    swing = high - low
    if swing <= 7.5 * noise or swing == 0:
        return False
    margin = max(.06 * swing, 2.1 * noise)
    support = max(3, math.ceil(.07 * y.size))
    for level in (low, high):
        near = np.abs(y - level) < margin
        if np.count_nonzero(near) < .12 * y.size:
            return False
        total = np.r_[0, near.cumsum()]
        if np.max(total[support:] - total[:-support]) < max(3, .85 * support):
            return False
    return True


def _pulse_evidence(y):
    """Require evidence under white, pink and integrated noise nulls. / 白色・ピンク・積分雑音の各仮説に対する証拠を求める。"""
    from scipy.fft import irfft, rfft, rfftfreq

    n = y.size
    present, sensitivity = _scan_dwells(y, 2, alpha=.006)
    walk = np.diff(y)
    if np.count_nonzero(walk) <= 2 and present:
        return True, sensitivity
    spectrum = rfft(y - y.mean())
    power = _fourier_power(spectrum, n)
    if not present and not _line_present(power, n, alpha=.002):
        return False, sensitivity
    walk_power = _fourier_power(rfft(walk - walk.mean()), n - 1)
    # Under integrated white noise the increments should lack compact edges
    # and repeated spectral lines. A broad slope does not qualify by itself.
    # 積分白色雑音の増分では局所段差や反復線がない。緩やかな傾きだけでは採用しない。
    if not (_line_present(walk_power, n - 1, alpha=.003) or _step_contrast(walk, alpha=.003)
            or _high_band(walk_power, n - 1, alpha=.002)):
        lags = range(2, min(25, n - 2))
        critical = _projection_threshold(n - 1, 1, sum(n - 1 - k for k in lags), .002)
        residual = walk - walk.mean()
        energy = residual @ residual
        if not any(np.max(np.abs(walk[k:] - walk[:-k])) ** 2 > 2 * critical * energy for k in lags):
            return False, sensitivity
    frequency = rfftfreq(n)
    pink_power = power * frequency[1:]
    if _line_present(pink_power, n, alpha=.003):
        return True, sensitivity
    if _high_band(pink_power, n, alpha=.003):
        return True, sensitivity
    pink = irfft(spectrum * np.sqrt(frequency), n=n)
    return (_scan_dwells(pink, 1, alpha=.004)[0], sensitivity)


def _high_band(power, size, *, alpha):
    split = size // 4
    rank = 2 * (power.size - split) - (size % 2 == 0)
    return bool(0 < rank < size - 1 and power[split:].sum() > (
        power.sum() * _projection_threshold(size, rank, 1, alpha)))


def _reject_mixed_walk(y):
    """Screen increments of a walk mixed with measurement noise. / 測定雑音を加えたランダムウォークの増分を検定する。"""
    from scipy.fft import rfft
    from scipy.linalg import cholesky_banded, solve_banded

    increments = np.diff(y)
    increments -= increments.mean()
    cov = np.ones((2, increments.size))
    # Adjacent increments share the same measurement error with opposite signs.
    # 隣接する増分は同じ測定誤差を逆符号で含む。
    for ratio in (0., .35, .55, .73, .88):
        cov[1, :] = -ratio / (1 + ratio ** 2)
        root = cholesky_banded(cov, lower=True, check_finite=False)
        innovations = solve_banded((1, 0), root, increments, check_finite=False)
        power = _fourier_power(rfft(innovations - innovations.mean()), innovations.size)
        if not (_high_band(power, innovations.size, alpha=.004)
                or _step_contrast(innovations, alpha=.004)
                or _line_present(power, innovations.size, alpha=.002)):
            return False
    return True


def _continuous_background(y, rough):
    """Recognise a dominant drift or a sinusoid before searching for dwells. / 滞留探索前に支配的な傾きや正弦波を識別する。"""
    n = y.size
    clock = np.arange(n, dtype=float)
    trend = clock - clock.mean()
    centred = y - y.mean()
    trend /= n
    energy = centred @ centred
    curvature = trend ** 2
    curvature -= curvature.mean()
    cubic = trend ** 3
    cubic -= trend * ((trend @ cubic) / (trend @ trend))
    fit_error = y - y.mean()
    for term in (trend, curvature, cubic):
        fit_error -= term * ((fit_error @ term) / (term @ term))
    errors = fit_error @ fit_error
    if n >= 48 and errors < .28 * energy:
        terms = np.polynomial.legendre.legvander(2 * trend, 5)
        fit_error = centred - terms @ np.linalg.lstsq(terms, centred, rcond=None)[0]
        errors = fit_error @ fit_error
    if (errors <= max(1e-12 * energy, min(.25 * energy, 1.8 * n * rough ** 2))
            and np.max(np.abs(fit_error)) <= max(.12 * np.ptp(y), 5.5 * rough)):
        return "a baseline drift", None
    from scipy.fft import next_fast_len, rfft

    nfft = next_fast_len(4 * n, real=True)
    window = np.hanning(n)
    magnitude = np.abs(rfft(centred * window, n=nfft))
    seed = int(np.argmax(magnitude[1:])) + 1
    if magnitude[seed] ** 2 < .24 * energy * (window @ window):
        return None

    sample = np.linspace(0, n - 1, min(n, 2048), dtype=int)
    clock, centred = clock[sample], centred[sample]
    energy = centred @ centred

    def residual(freq):
        angles = 2 * np.pi * freq * clock
        design = np.column_stack((np.ones(clock.size), np.cos(angles), np.sin(angles)))
        return centred - design @ np.linalg.lstsq(design, centred, rcond=None)[0]

    def error(freq):
        delta = residual(freq)
        return delta @ delta

    f = _bounded_minimum(error, max(.01, seed - 1) / nfft, min(nfft / 2, seed + 1) / nfft, 1e-7 / n)
    delta = residual(f)
    remaining = delta @ delta
    if remaining <= max(.045 * energy, min(.16 * energy, 1.35 * clock.size * rough ** 2)):
        spectrum = _fourier_power(rfft(delta), delta.size)
        if remaining < 1e-8 * energy or not (_line_present(spectrum, delta.size, alpha=.003)
                                             or _scan_dwells(delta, 2, alpha=.003)[0]):
            sigma = math.sqrt(remaining / energy)
            frequency_error = max(1e-7 / n, 2.2 * sigma / (n * math.sqrt(clock.size)))
            return "a continuous oscillation", (f, frequency_error)
    return None


def _estimate(value, error):
    if not all(math.isfinite(v) for v in (value, value - error, value + error)):
        raise ValueError("waveform measurement exceeds the supported numeric range")
    return dict(value=float(value), lower=float(value - error), upper=float(value + error))


class _Timing(NamedTuple):
    value: float
    se: float
    early: float
    late: float


def _distance(later, earlier):
    return _Timing(later.value - earlier.value, math.hypot(later.se, earlier.se),
                   later.early + earlier.late, later.late + earlier.early)


def _timing_bounds(value, se, early, late, limit):
    return dict(value=float(value), lower=float(max(0, value - 3 * se - early)),
                upper=float(min(limit, value + 3 * se + late)))


def _pad_bounds(item, margin, limit):
    """Expand a nonnegative interval. / 非負の区間を広げる。"""
    item["lower"] = max(0., item["lower"] - margin)
    item["upper"] = min(limit, item["upper"] + margin)


def _combine_events(items, limit):
    """Pool agreeing events and retain the between-event spread. / 一致する事象を統合し、事象間のばらつきも残す。"""
    if not items:
        return None, None
    starts, timings = zip(*items, strict=True)
    values, errors, early, late = np.asarray(timings).T
    count = len(items)
    events = [dict(time=float(start), **_timing_bounds(*timing, limit))
              for start, timing in items]
    spread = float(np.std(values, ddof=1)) if count > 1 else None
    se = max(float(np.linalg.norm(errors) / count), (spread or 0) / math.sqrt(count))
    agreement = np.max(values - 3.5 * errors - early) <= np.min(values + 3.5 * errors + late)
    stats = dict(events=events, spread=spread, standard_error=se if agreement else None,
                 reason=None if agreement else "The edges disagree. Inspect the individual events and their intervals.")
    summary = _timing_bounds(values.mean(), se, early.mean(), late.mean(), limit) if agreement else None
    return summary, stats


def _cross(t, y, i, threshold, noise):
    """Interpolate a crossing and expand its sample bracket for noise. / 交点の標本区間を雑音分だけ広げる。"""
    dt = t[i + 1] - t[i]
    dy = y[i + 1] - y[i]
    when = t[i] + dt * ((threshold - y[i]) / dy)
    delta = dt * noise / abs(dy)
    return when, t[i] - delta, t[i + 1] + delta


def _lag1(residual, adjacent=None):
    """Estimate correlation on adjacent samples only. / 隣り合う標本だけで相関を推定する。"""
    left, right = residual[:-1], residual[1:]
    if adjacent is not None:
        left, right = left[adjacent], right[adjacent]
    energy = (left @ left + right @ right) / 2
    return float(np.clip((left @ right) / energy, -.99, .99)) if energy > 0 else 0.0


def _code_step(y, swing, *, observed=False):
    """Detect a shared lattice in several ADC codes. / 複数の ADC コードに共通する刻みを検出する。"""
    if y.size > 4096:
        adjacent = np.abs(np.diff(y))
        if np.any((adjacent > 0) & (adjacent < swing / 65536)):
            return 0.0
        probe = np.unique(y[::y.size // 4096])
        if np.any(np.diff(probe) < swing / 65536):
            return 0.0
    values = np.unique(y)
    if values.size < (3 if observed else 4):
        return 0.0
    offsets = values - values[0]
    gaps = np.diff(values)
    smallest = gaps.min()
    rounding = 8 * np.finfo(float).eps * np.max(np.abs(values))
    if not np.isfinite(offsets[-1]) or smallest < swing / 65536:
        return 0.0
    if observed and smallest >= swing / 4:
        return 0.0
    if values.size == 3 and np.count_nonzero(np.abs(np.abs(np.diff(y)) - smallest) <= rounding) < 2:
        return 0.0
    divisors = np.arange(1, int(min(128, 65536 * (smallest / swing))) + 1)
    steps = offsets[-1] / np.rint(offsets[-1] / smallest * divisors)
    probe = offsets[[1, values.size // 2, -2], None]
    possible = np.all(np.abs(probe - np.rint(probe / steps) * steps) <= rounding, axis=0)
    for step in steps[possible & (steps > rounding)]:
        # A fine mathematical divisor of widely spaced values is weak ADC evidence.
        # 間隔の広い値の細かな公約数だけでは ADC 刻みの根拠に乏しい。
        if observed and step * 4 < smallest - rounding:
            break
        if np.all(np.abs(offsets - np.rint(offsets / step) * step) <= rounding):
            return step
    return 0.0


def _plateau_anchors(z):
    """Bracket two-state crossings for timing. / 二状態の時間計測で交点を挟む。"""
    low, high = z < .23, z > .66
    confirmed = np.zeros(z.size, dtype=bool)
    for mask in (low, high):
        runs = mask[:-2] & mask[1:-1] & mask[2:]
        confirmed[:-2] |= runs
        confirmed[1:-1] |= runs
        confirmed[2:] |= runs
    anchors = np.flatnonzero(confirmed)
    states = high[anchors]
    changes = np.flatnonzero(states[:-1] != states[1:])
    return anchors[changes], anchors[changes + 1]


def _short_cycle(t, z):
    """Measure repeat spacing when the dwells are undersampled. / 滞留の標本が不足するとき反復間隔を測る。"""
    from scipy.signal import correlate, find_peaks

    n = z.size
    centred = z - z.mean()
    correlation = correlate(centred, centred, method="fft")[n - 1:n + n // 2 + 1]
    overlap = np.arange(n, n - correlation.size, -1)
    correlation /= overlap
    candidates = find_peaks(correlation, height=.65 * correlation[0])[0]
    energy = centred @ centred
    for lag in candidates:
        phase = np.arange(n) % lag
        totals = np.bincount(phase, weights=centred)
        sizes = np.bincount(phase)
        projected = np.sum(totals ** 2 / sizes)
        if projected <= energy * max(.78, _projection_threshold(n, int(lag) - 1, n // 2, .002)):
            continue
        gaps = t[lag:] - t[:-lag]
        value = float(np.median(gaps))
        clock_error = float(np.max(np.abs(gaps - value)))
        if clock_error <= value / 10:
            # A repeat may shift by a sample between the first and last cycles.
            # 最初と最後の周期の間で標本一つ分ずれる可能性を見込む。
            resolution = value / (lag * (n // lag - 1))
            return _estimate(value, max(clock_error, resolution, math.ulp(value))), int(lag)
    return None


def _fast_repeat(t, y, midpoint):
    """Find a short apparent repeat without an integer lag. / 整数ラグに頼らず短い反復を検出する。"""
    from scipy.fft import next_fast_len, rfft

    n = y.size
    if np.count_nonzero(np.diff(y > midpoint)) < max(6, n / 6):
        return None
    elapsed = t - t[0]
    clock = np.arange(n)
    step = elapsed[-1] / (n - 1)
    if np.max(np.abs(elapsed / step - clock)) > .2:
        return None
    window = np.hanning(n)
    centred = y - y.mean()
    nfft = next_fast_len(4 * n, real=True)
    power = np.abs(rfft(centred * window, n=nfft)) ** 2
    peak = int(np.argmax(power[1:])) + 1
    if peak < nfft / _MIN_PERIOD_SAMPLES - 1 or peak == power.size - 1 or peak * n < 3 * nfft:
        return None
    threshold = .16 * (centred @ centred) * (window @ window)
    if power[peak] < threshold:
        return None
    # A narrow pulse can have a harmonic nearly as strong as its fundamental.
    # 幅の狭いパルスでは高調波が基本波に近い強さを持つ場合がある。
    lower = np.flatnonzero((power[1:peak] > power[:peak - 1]) & (power[1:peak] >= power[2:peak + 1])
                           & (power[1:peak] >= max(threshold, .65 * power[peak]))) + 1
    if np.any((lower * n >= 3 * nfft) & (lower < nfft / _MIN_PERIOD_SAMPLES - 1)):
        return None
    # Interpolate the Hann peak without requiring a whole number of samples per cycle.
    # ハン窓のピークを補間し、周期に整数個の標本を要求しない。
    left, top, right = np.log(np.maximum(power[peak - 1:peak + 2], np.finfo(float).tiny))
    frequency = (peak + .5 * (left - right) / (left - 2 * top + right)) / nfft
    samples = 1 / frequency
    if samples >= _MIN_PERIOD_SAMPLES:
        return None
    if _MIN_PERIOD_SAMPLES - samples < _MIN_PERIOD_SAMPLES ** 2 / n:
        # Near the cutoff, a repeating eight-sample pattern can shift the spectral peak.
        # 境界付近では、8標本の反復パターンでもスペクトルのピークがずれることがある。
        blocks = y[:n // _MIN_PERIOD_SAMPLES * _MIN_PERIOD_SAMPLES].reshape(-1, _MIN_PERIOD_SAMPLES)
        residual = blocks - blocks.mean(axis=0)
        noise = np.median(np.abs(residual)) / .67449
        # Phase drift adds structure to a column; use the changes between its rows as a noise reference.
        # 位相ドリフトは各列に系統差を作るため、行間の差を雑音の基準にする。
        changes = np.diff(blocks, axis=0)
        local = np.median(np.abs(changes)) / (math.sqrt(2) * .67449)
        half = len(blocks) // 2
        drift = np.max(np.abs(blocks[:half].mean(axis=0) - blocks[-half:].mean(axis=0)))
        rounding = 32 * np.finfo(float).eps
        if drift <= max(rounding, 5 * local / math.sqrt(len(blocks))) and noise <= max(rounding, 1.3 * local):
            return None
    return samples, step


def _unresolved_cycle(*, sampling=None):
    """Return acquisition guidance for an unresolved repeat. / 未解像の反復では取得の目安を返す。"""
    reason = "Several shapes fit these samples. Increase the sample rate to resolve the plateau levels and edges."
    fields = ("low", "high", "rise_time", "fall_time", "width", "duty", "period", *_PROVISIONAL)
    diagnostics = {}
    if sampling is not None:
        samples, step = map(float, sampling)
        minimum_rate = (_MIN_PERIOD_SAMPLES / samples) / step
        if not math.isfinite(minimum_rate):
            raise ValueError("waveform_edges: the required sample rate exceeds the supported numeric range")
        reason = (f"Observed about {samples:.5g} samples per period. "
                  f"Capture at least {_MIN_PERIOD_SAMPLES} samples per period at about {minimum_rate:.5g} Hz or higher.")
        fields += ("frequency",)
        diagnostics = dict(samples_per_period=float(samples), minimum_sample_rate_hz=float(minimum_rate))
    assessment = _wave_assessment(None, None, None, None, None, None, None, None)
    if sampling is not None:
        detail = msg("The record has about {value:.3g} samples per period. Capture at least "
                     "{limit} samples per period.", value=samples, limit=_MIN_PERIOD_SAMPLES)
        assessment["notice"] = f"{msg(_OUTSIDE_CONDITIONS)} {detail}"
    return dict(shape="unresolved periodic waveform", reason=reason, transitions=0,
                levels=[], edges=[], plateau_noise={}, repeatability={}, provisional=list(_PROVISIONAL),
                cautions=dict(period=msg(_EDGE_PERIOD_GUIDANCE)),
                unavailable={name: reason for name in fields}, **dict.fromkeys(fields), **diagnostics,
                **assessment)


def _ramp(t, z, start, end, noise, code):
    """Fit a locally linear ramp clipped at its two plateau levels. / 両台地で区切った局所直線ランプを当てはめる。"""
    stop = end + 1
    time = t[start:stop] - t[start]
    y = z[start:stop]
    duration = time[-1] / .6
    midpoint = time[-1] / 2
    lo = time.searchsorted(midpoint - duration / 2, side="right")
    hi = time.searchsorted(midpoint + duration / 2)
    for _ in range(5):
        # Select samples predicted to be inside the ramp, independent of their measured values.
        # 観測値によらずモデル上でランプ内にある標本を選ぶ。
        x, v = time[lo:hi], y[lo:hi]
        if x.size < 2:
            return None
        centre = x.mean()
        dx = x - centre
        sxx = dx @ dx
        slope = (dx @ v) / sxx
        if slope <= 0:
            return None
        duration = 1 / slope
        mean = v.mean()
        midpoint = centre + (.5 - mean) * duration
        left = time.searchsorted(midpoint - duration / 2, side="right")
        right = time.searchsorted(midpoint + duration / 2)
        if (left, right) == (lo, hi):
            break
        lo, hi = left, right
    model = (time - midpoint) * slope + .5
    residual = y - np.clip(model, 0, 1)
    if (np.max(np.abs(residual)) > 4 * noise + code + .01
            or np.sqrt(np.mean(residual ** 2)) > max(.008, 1.3 * noise + code / 2)
            or not -.35 * duration <= midpoint <= time[-1] + .35 * duration):
        return None
    return t[start] + centre, mean, duration, x.size, sxx


def _plateau_stats(z, indices):
    """Measure the state and its effective number of samples. / 状態と実効標本数を求める。"""
    values = z[indices]
    centre = np.median(values)
    mad = np.median(np.abs(values - centre))
    # Discard ramp remnants and resolved ringing, keeping the body of each dwell.
    # ランプの端と明瞭なリンギングを除き、台地の本体を残す。
    keep = np.abs(values - centre) <= max(.025, 7 * mad)
    indices, values = indices[keep], values[keep]
    level = values.mean()
    residual = values - level
    noise = math.sqrt(float(residual @ residual) / max(1, values.size - 1))
    rho = _lag1(residual, np.diff(indices) == 1) if noise > 32 * np.finfo(float).eps else 0.
    effective = max(1., values.size * (1 - max(rho, 0)) / (1 + max(rho, 0)))
    return level, noise, dict(samples=int(values.size), lag1_correlation=rho, effective_samples=effective), indices


def _dwell_indices(start, stop):
    """Leave a guard at each boundary when the dwell has enough support. / 十分な長さの滞留では両端に余裕を取る。"""
    size = stop - start
    if size < 8:
        return np.arange(start, stop)
    return np.arange(start + size // 3, stop - size // 6)


def _runs(mask):
    changes = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return zip(changes[::2], changes[1::2], strict=True)


_CONDITION_NOTICES = {
    "shelf": "A possible shelf spans {value} samples. Sample faster to distinguish it from a slow edge.",
    "two_levels": "The number of sustained levels found is {value}. Capture a complete two-level pulse.",
    "short_flat": "The shortest flat part has {value} samples. Capture at least {limit} samples on each flat part.",
    "ringing": "Measured ringing is {value:.3%} of the step. Reduce ringing to {limit:.3%} or less.",
    "slow_edge": "An edge longer than its shorter flat part measures {value:.3g} times that part. "
                 "Increase the time spent at each level.",
    "baseline_drift": "Measured baseline drift is {value:.3%} of the step. The limit is the larger of the noise "
                      "and 5% of the step ({limit:.3%} here). Measure the baseline independently.",
    "noise": "Measured plateau noise is {value:.3%} of the step. Reduce noise to {limit:.3%} or less.",
}


def _wave_notice(conditions, count_range, within):
    """Give one action for the observed record. / 観測した記録に対して次の操作を一つ示す。"""
    if within:
        return msg("Within the two-level measurement conditions. The shortest flat part has {value} samples. "
                   "Use the reported intervals.", value=conditions["short_flat"]["value"])
    prefix = msg(_OUTSIDE_CONDITIONS)
    shelf = conditions["shelf"]
    if (conditions["two_levels"]["value"] == 3 and shelf["value"] >= _MIN_FLAT_SAMPLES
            and not shelf["ambiguous_with_slow_edge"]):
        detail = msg("The record has three levels. Read the value of each level.")
        return f"{prefix} {detail}"
    if (conditions["two_levels"]["value"] in (4, 5) and shelf["value"] >= _MIN_FLAT_SAMPLES
            and not shelf["ambiguous_with_slow_edge"]):
        detail = msg("The record has {levels} levels. Read the value of each level.",
                     levels=conditions["two_levels"]["value"])
        return f"{prefix} {detail}"
    for key, template in _CONDITION_NOTICES.items():
        item = conditions[key]
        if item["met"] is False:
            return f'{prefix} {msg(template, value=item["value"], limit=item["limit"])}'
    if count_range["lower"] != count_range["upper"]:
        detail = msg("The record supports {lower} to {upper} transitions. Sample faster to resolve the count.", **count_range)
    else:
        detail = msg("The evidence for two sustained levels is incomplete. Capture both flat parts of a complete pulse.")
    return f"{prefix} {detail}"


def _wave_assessment(count, levels, flat, edge_ratio, ringing, drift, noise, shelf, *,
                     ambiguous_shelf=False, upper=None, lower=None, drift_limit=None,
                     flat_uncertainty=0., edge_lower=None):
    """Describe the observed limits and the plausible count. / 観測した限界と遷移数の範囲を記す。"""
    drift_limit = noise if drift_limit is None else drift_limit
    drift_limit = max(drift_limit, _MAX_PLATEAU_NOISE) if drift_limit is not None else None
    ring_limit = max(noise, _MAX_PLATEAU_NOISE) if noise is not None else None
    conditions = {
        "two_levels": dict(met=None if levels is None else levels == 2, value=levels, limit=2, unit="levels"),
        "short_flat": dict(met=None if flat is None else bool(flat + flat_uncertainty >= _MIN_FLAT_SAMPLES),
                           value=flat, limit=_MIN_FLAT_SAMPLES, unit="samples"),
        "slow_edge": dict(met=None if edge_ratio is None else bool((edge_ratio if edge_lower is None else edge_lower) <= 1),
                          value=edge_ratio, limit=1., unit="edge/shorter flat"),
        "ringing": dict(met=None if ringing is None else bool(ringing <= ring_limit), value=ringing,
                        limit=ring_limit, unit="fraction of step"),
        "baseline_drift": dict(met=None if drift is None else bool(drift <= drift_limit), value=drift,
                               limit=drift_limit, unit="fraction of step"),
        "noise": dict(met=None if noise is None else bool(noise <= _MAX_PLATEAU_NOISE),
                      value=noise, limit=_MAX_PLATEAU_NOISE, unit="fraction of step"),
        "shelf": dict(met=None if shelf is None else not shelf, value=shelf, limit=0, unit="samples",
                      ambiguous_with_slow_edge=ambiguous_shelf),
    }
    if edge_lower is not None:
        conditions["short_flat"]["uncertainty"] = flat_uncertainty
        conditions["slow_edge"]["lower"] = edge_lower
    count_range = dict(value=count, lower=count if lower is None else int(lower), upper=count if upper is None else int(upper))
    within = count_range["lower"] == count_range["upper"] and all(item["met"] is True for item in conditions.values())
    notice = _wave_notice(conditions, count_range, within)
    return dict(within_contract=within, conditions=conditions, notice=notice, transition_count=count_range)


def _flat_drift(z, starts, stops, noise, adc):
    """Compare disjoint end blocks using their noise floor. / 区間両端の平均を雑音幅と比較する。"""
    width = (stops - starts) // 3
    keep = width >= 2
    start, stop, width = starts[keep], stops[keep], width[keep]
    total = np.r_[0., z.cumsum()]
    change = (total[stop] - total[stop - width] - total[start + width] + total[start]) / width
    # Adjacent blocks can differ by chance or by one ADC code. / 偶然や ADC の一刻みによる平均差を見込む。
    return float(np.max(np.abs(change) - 2.8 * noise / np.sqrt(width) - adc, initial=0.))


def _short_shelf(z, low, high, noise, adc):
    """Measure a possible flat run with motion on both sides. / 両側に動きのある平坦区間を測る。"""
    band = max(.002, (3.6 if noise < .012 else 1.7) * noise, adc + 1e-12)
    mid = z[1:-1]
    offset = max(.014, 3 * noise, adc)
    candidate = ((mid > low + offset) & (mid < high - offset)
                 & (np.abs(mid - z[:-2]) <= band) & (np.abs(z[2:] - mid) <= band))
    if not candidate.any():
        return 0, 0
    shelf = count = 0
    for a, b in _runs(candidate):
        level = float(mid[a:b].mean())
        before = level - z[max(0, a - 3)]
        after = z[min(z.size - 1, b + 3)] - level
        spread = float(np.ptp(z[a:b+2]))
        shoulder = min(abs(before), abs(after))
        contrast = 2.1 if shoulder > max(.12, 6 * noise, 2.3 * adc) else 3.5
        if before * after > 0 and shoulder > max(.025, 5 * noise, 2.3 * adc, contrast * spread):
            shelf = max(shelf, int(b - a + 2))
            count += 1
    return shelf, count


def _two_level_assessment(t, z, starts, stops, left, right, edges, centres, noise, rough, adc, ringing, *, step_supported):
    """Measure each limit on the sampled plateaus and transitions. / 標本化された台地と遷移で各限界を測る。"""
    sample = np.arange(z.size)
    usable = np.array([edge is not None and edge[0] is not None and edge[2] is not None for edge in edges])
    first, last = left.astype(float), right.astype(float)
    if usable.any():
        crossing = np.array([(edge[0].value, edge[2].value) for edge, valid in zip(edges, usable, strict=True) if valid])
        enter, exit_ = np.interp(crossing, t, sample).T
        tenth = (exit_ - enter) / 8
        first[usable], last[usable] = enter - tenth, exit_ + tenth
    # Keep sharp edges on their observed bracket. / 急峻な遷移は観測した標本区間に収める。
    sharp = (right - left == 1) & (last - first < 1.5)
    first[sharp], last[sharp] = left[sharp], right[sharp]
    flat_start = np.maximum(starts, np.r_[0, np.ceil(last - 1e-8).astype(int)])
    flat_stop = np.minimum(stops, np.r_[np.floor(first + 1e-8).astype(int) + 1, z.size])
    flat = np.maximum(0, flat_stop - flat_start)
    # The thresholds leave roughly a sample of endpoint ambiguity at a noisy or quantized edge.
    # 雑音や量子化がある遷移では台地端に約一標本の曖昧さがある。
    slack = min(2, 15 * max(noise, adc)) if step_supported else (
        min(2 * _MIN_NORMALIZED_STEP, 15 * max(noise, adc)) / _MIN_NORMALIZED_STEP)
    shortest = np.minimum(flat[:-1], flat[1:])
    ratio = (last - first) / np.maximum(1, shortest)
    slow = float(np.max(np.maximum(0., last - first - slack) / np.maximum(1, shortest + slack), initial=0.))
    drift_noise = max(rough, adc / math.sqrt(12))
    drift = _flat_drift(z, flat_start, flat_stop, drift_noise, adc)
    found = centres[np.isfinite(centres)]
    low, high = float(found.min()), float(found.max())
    midpoint = (low + high) / 2
    shelf, shelves = _short_shelf(z, low, high, noise, adc) if low != high else (0, 0)
    count = sum(edge is not None for edge in edges)
    # An extra excursion must reach across the midpoint band to compete with a full transition.
    # 余分な逸脱を遷移の候補とするには、中点の帯域を越える必要がある。
    count_unit = 1. if step_supported else _MIN_NORMALIZED_STEP
    count_band = max(.10 * count_unit, adc) if ringing else min(.29 * count_unit, max(.18 * count_unit, 3 * noise, adc))
    extreme = np.abs(z - midpoint) > count_band
    states = z[extreme] > midpoint
    extra = max(0, np.count_nonzero(states[1:] != states[:-1]) - count)
    short_returns = np.count_nonzero(flat[1:-1] < _MIN_FLAT_SAMPLES) if ringing or noise > .07 * count_unit else 0
    lower = count - 2 * min(count // 2, short_returns)
    assessment = _wave_assessment(count, 1 + int(low != high), int(flat.min()), float(ratio.max(initial=0.)),
                                  float(ringing) if step_supported else None, drift if step_supported else None,
                                  float(noise) if step_supported else None, shelf, ambiguous_shelf=bool(shelf),
                                  lower=lower, upper=max(len(edges), count + extra) + shelves,
                                  drift_limit=float(drift_noise) if step_supported else None,
                                  flat_uncertainty=float(slack), edge_lower=slow)
    return assessment, drift


class _Dwell(NamedTuple):
    start: int
    stop: int
    state: int


class _SupportedDwell(NamedTuple):
    start: int
    stop: int
    state: int
    score: float


def _mode_dwells(z, centres, radius):
    """Segment runs close to level modes, retaining the longest core per visit. / レベルの近傍を分割し各滞在の最長区間を残す。"""
    if not centres.size:
        return []
    first, middle, last = z[:-2], z[1:-1], z[2:]
    smooth = np.r_[z[0], np.clip(middle, np.minimum(first, last), np.maximum(first, last)), z[-1]]
    states = np.searchsorted((centres[:-1] + centres[1:]) / 2, smooth)
    states[np.abs(smooth - centres[states]) > radius] = -1
    cuts = np.r_[0, np.flatnonzero(states[1:] != states[:-1]) + 1, z.size]
    starts, stops = cuts[:-1], cuts[1:]
    keep = (stops - starts >= 3) & (states[starts] >= 0)
    dwells = []
    for a, b, state in zip(starts[keep], stops[keep], states[starts[keep]], strict=True):
        if not dwells or dwells[-1].state != state:
            dwells.append(_Dwell(a, b, state))
        elif b - a > dwells[-1].stop - dwells[-1].start:
            dwells[-1] = _Dwell(a, b, state)
    return dwells


def _level_paths(z, noise, code):
    """Score sustained modes against the local density of transitions. / 局所的な遷移の密度と比較して台地を採点する。"""
    from scipy.ndimage import gaussian_filter1d
    from scipy.signal import find_peaks

    lower, upper = z.min(), z.max()
    span = upper - lower
    # A longer contrast also picks up sample-and-hold noise. / 長い間隔の差分は保持された雑音も捉える。
    if z.size > 8:
        contrast = np.abs(z[8:] - z[:-8])
        quartile = contrast.size // 4
        contrast.partition(quartile)
        noise = max(noise, contrast[quartile] / .7)
    bandwidth = max(.67 * noise, .78 * code, .00075 * span)
    step = bandwidth / 4
    means = (z[:-2] + z[1:-1] + z[2:]) / 3
    # Give quiet runs their boundary samples back. / 静かな区間では両端の標本も数える。
    flat = np.abs(z[1:] - z[:-1]) <= bandwidth
    interior = flat[:-1] & flat[1:]
    boundary = (np.r_[False, interior, False] | np.r_[interior, False, False] | np.r_[False, False, interior])
    inner = np.r_[False, interior, False]
    votes = np.r_[means, z[boundary & ~inner]]
    bins = np.rint((votes - lower) / step).astype(int) + 16
    histogram = np.bincount(bins, minlength=int(span / step) + 34)
    density = gaussian_filter1d(histogram.astype(float), 4., mode="constant")
    peaks, properties = find_peaks(density, prominence=0, distance=8)
    centres = lower + step * (peaks - 16)
    kernel_area = 4 * math.sqrt(2 * math.pi)
    excess = properties["prominences"] * kernel_area
    background = density[peaks] * kernel_area - excess
    scores = excess**2 / (np.maximum(0., background) + excess / 4)
    penalty = math.log(z.size)
    radius = max(.0025 * span, code + 1.5 * noise, 2.8 * noise)
    plausible = scores >= penalty
    dwells = _mode_dwells(z, centres[plausible], radius)
    # Preserve mode IDs when comparing hypotheses. / 仮説を比較するときにモード番号を保持する。
    mode_ids = np.flatnonzero(plausible)
    weak = []
    for dwell in dwells:
        a, b, index = dwell
        state = mode_ids[index]
        segment = z[a:b]
        length = b - a
        if code and length < 7:
            continue
        sigma = max(noise, bandwidth)
        # Charge excess within-dwell variation to the constant-level fit.
        # 定数レベルの当てはめに、雑音を超える区間内変動を加算する。
        residual = (segment - segment.mean()) / sigma
        axis = np.arange(length) - (length - 1) / 2
        slope_gain = (residual @ axis)**2 / (axis @ axis)
        if code and a >= length and b + length <= z.size:
            # A locally straight transition can dwell on a code without a shelf.
            # 局所的に直線の遷移は、台地がなくても同じコードに留まる。
            before, after = z[a-length:a].mean(), z[b:b+length].mean()
            middle = segment.mean()
            tilt = segment[-(length // 2):].mean() - segment[:length // 2].mean()
            if (tilt * (after - before) > .16 * (after - before)**2
                    and (middle - before) * (after - middle) > 0 and abs(after - before) > 2 * radius
                    and abs(middle - (before + after) / 2) <= .12 * abs(after - before)):
                continue
        # Repeated visits can locate a mode, but their mass cannot establish this dwell's duration.
        # 別の滞留を集めるとレベルを特定しやすいが、各滞留の長さの証拠は当該標本に限る。
        score = min(scores[state], 4 * length) - max(
            0., slope_gain - 1., residual @ residual - (length + 2 * math.sqrt(length)))
        if score >= penalty:
            weak.append(_SupportedDwell(a, b, state, score))
    # A reversal adds an edge and a change of direction. Charge for both in the same score.
    # 折り返しで遷移と方向の変更が増えるため、両方を同じ得点で評価する。
    states = np.array([dwell.state for dwell in weak])
    slopes = np.diff(states)
    turns = np.zeros(states.size, dtype=bool)
    turns[1:-1] = slopes[1:] * slopes[:-1] < 0
    weak = [dwell._replace(score=dwell.score - 2 * penalty) if turn else dwell
            for dwell, turn in zip(weak, turns, strict=True)]
    weak = [dwell for dwell in weak if dwell.score >= penalty]
    strong = _distinct_visits(dwell for dwell in weak if dwell.score >= _DWELL_CONFIDENCE_MULTIPLIER * penalty)
    return _distinct_visits(weak), strong, penalty


def _distinct_visits(dwells):
    """Keep the best core for each successive state. / 状態ごとに最も確かな滞留を残す。"""
    chosen = []
    for dwell in dwells:
        if not chosen or chosen[-1].state != dwell.state:
            chosen.append(dwell)
        elif dwell.score > chosen[-1].score:
            chosen[-1] = dwell
    return chosen


def _split_plateau_modes(z, dwells):
    """Recognise two alternating bands split into nearby modes. / 交互に現れる二帯域が近接モードに分割された場合を識別する。"""
    means = np.array([z[d.start:d.stop].mean() for d in dwells])
    values = np.sort(means)
    gaps = np.diff(values)
    split = int(np.argmax(gaps))
    if gaps[split] < .68 * (values[-1] - values[0]):
        return False
    side = means > (values[split] + values[split + 1]) / 2
    return bool(np.all(side[1:] != side[:-1]))


def _level_result(t, y, clipped, dwells, penalty, code):
    """Describe one ordered hypothesis with signed steps. / 順序付きの仮説と符号付きの段差を記述する。"""
    levels, edges, evidence = [], [], []
    for start, stop, _, score in dwells:
        a, b = int(start), int(stop)
        if clipped is not None and clipped[a:b].any():
            raise ValueError("waveform_edges: an ADC rail clips a plateau; reacquire with a wider input range")
        segment = y[a:b]
        magnitude = np.max(np.abs(segment))
        scaled = segment / magnitude if magnitude else segment
        error = 3.75 * scaled.std() * magnitude + code / 2
        level = _estimate(float(scaled.mean() * magnitude), float(error))
        evidence.append(dict(start=a, stop=b, score=float(score)))
        levels.append(level)
    for i, (before, after) in enumerate(zip(levels[:-1], levels[1:], strict=True)):
        step = after["value"] - before["value"]
        a, b = dwells[i].stop - 1, dwells[i + 1].start
        if not step or not math.isfinite(step):
            raise ValueError("waveform_edges: a level change exceeds the supported numeric resolution")
        portion = (y[a:b + 1] - before["value"]) / step
        hits = np.flatnonzero(portion >= .5)
        j = a + max(1, hits[0]) if hits.size else b
        gap = portion[j - a] - portion[j - a - 1]
        fraction = np.clip((.5 - portion[j - a - 1]) / gap, 0., 1.) if gap else .5
        time = float(t[j - 1] + fraction * (t[j] - t[j - 1]))
        change = dict(value=step, lower=after["lower"] - before["upper"], upper=after["upper"] - before["lower"])
        if not all(map(math.isfinite, change.values())):
            raise ValueError("waveform_edges: level change bounds exceed the supported numeric range")
        edges.append(dict(direction="rise" if step > 0 else "fall", time=time,
                          crossing=dict(value=time, lower=float(t[a]), upper=float(t[b])),
                          from_level=before, to_level=after, change=change))
    order = np.unique([d.state for d in dwells], return_inverse=True)[1]
    return dict(levels=levels, edges=edges, transitions=len(edges), levels_seen=len({d.state for d in dwells}),
                level_numbers=[int(i) + 1 for i in order], evidence=dict(dwells=evidence, penalty=penalty))


def _level_only(t, y, clipped, dwells, certain, penalty, code, noise):
    """Return values for both counts when the mode evidence competes. / レベル数が競合する場合は両仮説の値を返す。"""
    fit = _level_result(t, y, clipped, dwells, penalty, code)
    a = np.array([d.start for d in dwells])
    b = np.array([d.stop for d in dwells])
    lengths = b - a
    travel = a[1:] - b[:-1] + 1
    jump = np.diff([d.state for d in dwells])
    shelf = int(lengths[1:-1][jump[:-1] * jump[1:] > 0].max(initial=0))
    scale = np.max(np.abs(y))
    z = y / scale
    span = np.ptp(z)
    drift = float(_flat_drift(z, a, b, noise, code / scale) / span)
    ratio = float(np.max(travel / np.minimum(lengths[1:], lengths[:-1]), initial=0.))
    fields = ("low", "high", "rise_time", "fall_time", "width", "period", "duty", *_PROVISIONAL)
    count = fit["transitions"]
    lower = count
    level_count = fit["levels_seen"]
    if len(certain) >= 2 and len(certain) != len(dwells):
        alternate = _level_result(t, y, clipped, certain, _DWELL_CONFIDENCE_MULTIPLIER * penalty, code)
        lower = alternate["transitions"]
        reason = ("Several transition counts fit the sampled dwells. Compare their levels and evidence, "
                  "or sample faster to resolve the shelf.")
        fit = dict(shape="undecided", status="undecided", transitions=None, levels=[], edges=[],
                   candidates=[alternate["transitions"], fit["transitions"]], candidate_details=[alternate, fit])
        fields = (*fields, "transitions")
    else:
        reason = f"levels seen: {fit['levels_seen']}"
        fit["shape"] = "three-level waveform" if fit["levels_seen"] == 3 else "multilevel waveform"
    # A reversal within a destination band can be ringing rather than a separate level.
    # 到達レベル付近での折り返しは、別レベルではなくリンギングの場合がある。
    values = np.array([y[i:j].mean() / scale for i, j in zip(a, b, strict=True)])
    first, middle, last = values[:-2], values[1:-1], values[2:]
    overshoot = np.minimum(np.abs(middle - first), np.abs(middle - last))
    reversals = ((middle - first) * (last - middle) < 0) & (overshoot < .3 * span)
    ringing = float(overshoot[reversals].max(initial=0.) / span)
    assessment = _wave_assessment(count, level_count, int(lengths.min()), ratio, ringing, drift,
                                  float(noise / span), shelf, lower=min(lower, count - np.count_nonzero(reversals)),
                                  ambiguous_shelf=bool(shelf and lower != count))
    return dict(fit, reason=reason, plateau_noise={}, repeatability={}, provisional=[], cautions={},
                unavailable=dict.fromkeys(fields, reason), **dict.fromkeys(name for name in fields if name != "transitions"),
                **assessment)


def _moving_end(z, noise):
    """Recognise a boundary segment that continues to move. / 記録端で動き続けている区間を識別する。"""
    if noise < .006 and np.ptp(z[-3:]) <= max(.008, 3 * noise):
        return False
    for w in (3, 6, 12, 24):
        if 3 * w > z.size:
            break
        a, b, c = z[-3*w:].reshape(3, w).mean(axis=1)
        initial, terminal = b - a, c - b
        if (initial * terminal > 0 and abs(c - a) > max(.13, 5.2 * noise / math.sqrt(w))
                and abs(terminal) > max(.035, 2.4 * noise / math.sqrt(w))):
            return True
    return False


def _flat_end_support(z, extreme, noise):
    """Find flat samples before a boundary excursion. / 記録端の逸脱より前の平坦な標本を見つける。"""
    for a, b in reversed(list(_runs(extreme))):
        if b - a < 3:
            continue
        width = min(16, b - a) // 2
        windows = np.lib.stride_tricks.sliding_window_view(z[a:b], 2 * width)
        change = windows[:, width:].mean(axis=1) - windows[:, :width].mean(axis=1)
        stable = np.flatnonzero(np.abs(change) <= max(.018, 2.8 * noise / math.sqrt(width)))
        if stable.size:
            return a + stable[-1] + 2 * width
    return None


def _has_flat_dwell(z, starts, stops):
    """Look for a flat dwell when the record is smooth enough to resolve curvature. / 曲率を識別できる滑らかな記録で平坦な滞留を探す。"""
    for start, stop in zip(starts, stops, strict=True):
        values = z[start:stop]
        if values.size < 7:
            return True
        if np.any((np.abs(values[1:-1] - values[:-2]) <= 32 * np.finfo(float).eps)
                  & (np.abs(values[2:] - values[1:-1]) <= 32 * np.finfo(float).eps)):
            return True
        # Include abrupt noise steps when adjacent samples share the same error.
        # 隣接標本の誤差が共通の場合も段状の雑音を見込む。
        bends = np.abs(np.diff(values, n=2))
        quantile = int(.85 * (bends.size - 1))
        bends.partition(quantile)
        width = max(5, values.size // 6)
        windows = np.lib.stride_tricks.sliding_window_view(values, width)[::max(1, width // 4)]
        flatness = max(64 * np.finfo(float).eps, 4 * bends[quantile])
        # Test a portion of the dwell so a densely sampled sine peak does not
        # look like a plateau solely because adjacent samples are close.
        # 正弦波の頂点で隣の標本が近いだけの場合と区別するため、滞留の一部の幅で調べる。
        flatness = max(flatness, .04)
        if np.ptp(values[-width:]) <= flatness or np.any(np.ptp(windows, axis=1) <= flatness):
            return True
        if values.size >= 12 and np.ptp(values) <= .48:
            thirds = np.array_split(values, 3)
            # A settled mean can carry ringing. Trim the remaining ramp tails.
            # 平均が安定していてもリンギングは残るため、ランプの端を除いて調べる。
            if (np.ptp([a.mean() for a in thirds]) <= .055
                    and np.ptp(np.quantile(values, [.02, .98])) <= .34):
                return True
    return False


def _continuous_ramp(t, z, noise, code):
    """Recognise sustained linear motion in triangles and sawtooths. / 三角波と鋸歯状波の連続した直線変化を識別する。"""
    span = np.ptp(z)
    horizon = t[-1] - t[0]
    longer = min(z.size // 8, max(32, math.ceil(4 * (code + noise) / span * z.size)))
    for lag in (1, 2, 4, 8, 16, 32, longer):
        if z.size < 8 * lag:
            break
        dt = t[lag:] - t[:-lag]
        slopes = np.abs(z[lag:] - z[:-lag]) / dt
        median = np.median(slopes)
        travel = median * np.median(dt)
        if (median * horizon < .65 * span or travel > .35 * span
                or travel <= max(2.5 * noise, 1.5 * code, np.finfo(float).eps)):
            continue
        if np.mean(np.abs(slopes - median) <= .34 * median + .35 * code / dt) >= .76:
            return True
    return False


def _edge_crossings(t, z, start, end, left, right, dwell_start, dwell_stop, noise, rho, level_error, adc):
    """Estimate edge crossings and preserve unresolved shape or precursor uncertainty. / 交点を推定し形状や先行波の不確かさを残す。"""
    inflated = noise * math.sqrt((1 + rho) / (1 - rho))
    ramp = _ramp(t, z, start, end, noise, adc) if right - left >= 3 and noise < .12 else None
    if ramp is not None and noise < .02:
        centre, mean, duration, count, sxx = ramp
        width = t[end] - t[start]
        if count >= 3 and duration >= .35 * width:
            enter, mid, exit_ = (centre + (q - mean) * duration for q in (.1, .5, .9))
            previous = t.searchsorted(enter - duration * .12)
            if (t[start] <= enter < exit_ <= t[end]
                    and np.max(z[dwell_start:previous], initial=0.) <= .1 + 4 * noise + adc):
                fixed = duration * (level_error + adc / 2) + 8 * math.ulp(float(centre))
                crossings = [_Timing(x, inflated * duration * math.sqrt(1 / count + (x - centre) ** 2 / sxx),
                                     fixed, fixed) for x in (enter, mid, exit_)]
                timing = _Timing(.8 * duration, .74 * inflated * .8 * duration ** 2 / math.sqrt(sxx),
                                 1.6 * fixed, 1.6 * fixed)
                return (*crossings, timing)
    reach = max(16, 3 * (right - left))
    first = max(dwell_start, min(start, left - reach))
    stop = min(z.size, max(end + 2, dwell_stop))
    section = z[first:stop]
    sigma = (right - left) * min(.16, 1.65 * noise)
    if sigma >= .55:
        from scipy.ndimage import gaussian_filter1d

        smoothed = gaussian_filter1d(section, sigma)
        narrow = gaussian_filter1d(section, max(.4, sigma * .65))
    else:
        smoothed = narrow = section
    if noise > .015:
        from scipy.optimize import isotonic_regression

        smoothed = isotonic_regression(smoothed).x
    se_level = inflated / math.sqrt(max(1., 2 * math.sqrt(math.pi) * sigma))
    indices = np.arange(first, stop - 1)
    midpoint = (left + right) / 2
    crossings = []
    for q in (.5, .1, .9):
        mask = (smoothed[:-1] <= q) & (smoothed[1:] >= q) & (smoothed[1:] > smoothed[:-1])
        if q == .1:
            mask &= (indices <= crossings[0][0]) & (indices >= left - reach)
        if q == .9:
            mask &= indices >= crossings[0][0]
        across = np.flatnonzero(mask)
        if not across.size:
            return (None, crossings[0][1], None, None) if crossings else None
        k = across[np.argmin(np.abs(indices[across] - midpoint))] if q == .5 else (
            across[-1] if q == .1 else across[0])
        i = first + k
        value, lower, upper = _cross(t[first:stop], smoothed, k, q, 0.)
        radius = int(max(1, round(sigma)))
        a, b = max(0, k - radius + 1), min(smoothed.size - 1, k + radius)
        dt = t[first + b] - t[first + a]
        slope = max((smoothed[b] - smoothed[a]) / dt,
                    (smoothed[k + 1] - smoothed[k]) / (upper - lower) / 2)
        fraction = (value - lower) / (upper - lower)
        smoothing = abs(q - ((1 - fraction) * narrow[k] + fraction * narrow[k + 1]))
        fixed = (level_error + adc / 2 + 1.5 * smoothing) / slope + 8 * math.ulp(float(value))
        # The sample bracket also covers unresolved curvature at short edges.
        # 標本間の区間は短い遷移で未観測の曲率も含む。
        sample = (upper - lower) * (.5 if right - left <= 2 else .2)
        crossings.append((i, _Timing(value, se_level / slope, fixed + sample, fixed + sample)))
    mid, enter, exit_ = [timing for _, timing in crossings]
    unresolved = crossings[2][0] - crossings[1][0] <= 1
    crossings = [enter, mid, exit_]
    transition = _distance(exit_, enter)
    transition = transition._replace(se=.77 * transition.se)
    # A low-curvature local fit can use more samples. Retain the difference
    # from the shape-free crossing in each bound.
    # 曲率の小さい局所当てはめでは標本を増やし、形状を仮定しない交点との差も区間に含める。
    if ramp is not None:
        centre, mean, duration, count, sxx = ramp
        model = np.array([centre + (q - mean) * duration for q in (.1, .5, .9)])
        shift = np.array([cross.value for cross in crossings]) - model
        if np.ptp(shift) <= max(.035, 1.35 * noise) * duration:
            fixed = duration * (level_error + adc / 2) + 8 * math.ulp(float(centre))
            crossings = [_Timing(x, inflated * duration * math.sqrt(1 / count + (x - centre) ** 2 / sxx),
                                 fixed + abs(delta), fixed + abs(delta))
                         for x, delta in zip(model, shift, strict=True)]
            adjust = max(0., abs(shift[-1] - shift[0]) - noise * duration)
            transition = _Timing(.8 * duration, .74 * inflated * .8 * duration ** 2 / math.sqrt(sxx),
                                 1.6 * fixed + adjust, 1.6 * fixed + adjust)
    # An excursion must clear the noise band and retreat before the selected start.
    # 先行波は雑音幅を超えた後、選んだ開始点の前までに戻る必要がある。
    before = t.searchsorted(crossings[0].value)
    history = z[dwell_start:before]
    below = np.flatnonzero(history < .1 - 4 * noise - adc)
    peaks = np.flatnonzero(history > .1 + 4 * noise + adc)
    if noise < .015 and below.size and peaks.size:
        peaks = peaks[(peaks > below[0]) & (peaks < below[-1])]
    if noise < .015 and below.size and peaks.size:
        below = below[below < peaks[0]]
        earlier = dwell_start + (below[-1] if below.size else 0)
        transition = transition._replace(late=max(transition.late, crossings[0].value - t[earlier]))
        if np.max(history) > .9 + 3 * noise + adc:
            # A precursor that reached both thresholds is also a possible width boundary.
            # 両しきい値に達した先行波は幅の境界候補にもなる。
            mid = crossings[1]
            crossings[1] = mid._replace(early=max(mid.early, mid.value - t[earlier]))
    if unresolved:
        transition = transition._replace(early=max(transition.early, transition.value))
    return (*crossings, transition)


def _settling(t, z, start, stop, band, noise_radius, *, white_noise, band_error):
    """Bracket the last entry over plausible excursions. / 最後の進入を起こしうる全ての逸脱を囲む。"""
    start = max(0, start)
    if stop - start < 4:
        return None
    section = z[start:stop]
    averaged = False
    if 0 < white_noise < band / 3:
        # Average a monotone last entry. Keep the sample-by-sample bound
        # if the average still shows a possible late peak.
        # 単調な最終進入は平均化し、平均に遅いピークがあれば標本ごとの区間を使う。
        from scipy.ndimage import convolve1d

        avg = convolve1d(section, [.25, .5, .25], mode="nearest")
        deviation = np.abs(avg - 1)
        in_band = deviation <= .45 * band
        entry = int(np.argmax(in_band))
        turns = (deviation[1:-1] >= deviation[:-2]) & (deviation[1:-1] > deviation[2:])
        if in_band[entry] and np.max(deviation[entry + 1:-1][turns[entry:]], initial=0.) < .6 * band:
            section = avg
            noise_radius = 3.3 * math.sqrt(.375) * white_noise + band_error
            averaged = True
    deviation = np.abs(section - 1)
    last = stop - 1

    def last_outside(radius):
        samples = np.flatnonzero(deviation > radius)
        return start + samples[-1] if samples.size else start - 1

    earliest = last_outside(band + noise_radius)
    if earliest >= last:
        return None
    # A peak between samples may just clear the band. Use neighbouring
    # slopes to allow for the unresolved part of a sampled turning point.
    # 標本間のピークが帯を超える場合に備え、隣接する勾配から未観測の幅を見込む。
    increments = np.diff(section)
    turns = np.where(np.signbit(increments[:-1]) != np.signbit(increments[1:]),
                     np.maximum(np.abs(increments[:-1]), np.abs(increments[1:])) / 2, 0.)
    margin = np.r_[0., turns, 0.]
    possible = np.flatnonzero(deviation + margin > band - noise_radius)
    latest = start + (possible[-1] if possible.size else -1)
    nominal = last_outside(band)
    # The inward and outward thresholds can cross on different ringing peaks.
    # 内外のしきい値は別々のリンギングのピークを横切りうる。
    lower = t[max(start, earliest)]
    upper = t[min(last, latest + 1)]
    if averaged and start <= earliest <= latest < last:
        times = t[start:stop]
        lo, hi = earliest - start, latest - start
        if deviation[hi] > band - noise_radius >= deviation[hi + 1]:
            low_cross, a, b = _cross(times, deviation, lo, band + noise_radius, 0.)
            high_cross, c, d = _cross(times, deviation, hi, band - noise_radius, 0.)
            lower = low_cross - (b - a) / 4
            upper = high_cross + (d - c) / 4
    if start <= nominal < last:
        k = nominal - start
        threshold = 1 + math.copysign(band, section[k] - 1)
        value, _, _ = _cross(t[start:stop], section, k, threshold, 0)
    else:
        value = upper if nominal == last else lower
    return _Timing(value, 0., value - lower, upper - value)


def _ring_settling(t, z, start, stop, band, noise, band_error):
    """Fit a damped oscillation and bracket the last possible excursion. / 減衰振動を当てはめ、最後に起こりうる逸脱を囲む。"""
    if stop - start < 12:
        return None
    section = z[start:stop] - 1
    if section.max() < max(.7 * band, 3.2 * noise) or section.min() > -max(.015, 2 * noise):
        return None
    steps = np.diff(t[start:stop])
    dt = np.median(steps)
    if steps.max() > 1.5 * dt:
        return None
    from scipy.ndimage import gaussian_filter1d
    from scipy.optimize import least_squares
    from scipy.signal import find_peaks

    grid = (t[start:stop] - t[start]) / dt
    smooth = gaussian_filter1d(section, .65)
    peaks = np.sort(np.r_[find_peaks(smooth, prominence=max(.012, 3.5 * noise))[0],
                          find_peaks(-smooth, prominence=max(.012, 3.5 * noise))[0]])
    peaks = peaks[np.abs(smooth[peaks]) >= max(.015, 2 * noise)]
    if peaks.size < 3 or smooth[peaks[0]] < 0 or np.all(smooth[peaks[:3]] > 0):
        return None
    pivot = int(peaks[0])
    spacing = grid[peaks[2]] - grid[pivot]
    if spacing < 3.25 or grid[-1] - grid[pivot] < 2 * spacing:
        return None
    x = grid[pivot:] - grid[pivot]
    y = section[pivot:]

    def signal(args, samples):
        a, b, decay, angular = args
        sine, cosine = np.sin(angular * samples), np.cos(angular * samples)
        envelope = np.exp(-decay * samples)
        predicted = envelope * (a * cosine + b * sine)
        jac = np.column_stack((envelope * cosine, envelope * sine, -samples * predicted,
                               samples * envelope * (b * cosine - a * sine)))
        return predicted, jac

    rate = 2 * np.pi / spacing
    amplitude_limit = max(2., 2 * abs(section[pivot]))
    result = least_squares(lambda p: signal(p, x)[0] - y, (section[pivot], 0., 1 / spacing, rate),
                           jac=lambda p: signal(p, x)[1],
                           bounds=([-amplitude_limit, -amplitude_limit, 0, rate * .65],
                                   [amplitude_limit, amplitude_limit, 2., min(np.pi, rate * 1.5)]),
                           max_nfev=30)
    if not result.success or np.linalg.matrix_rank(result.jac) < 4:
        return None
    residual = np.sqrt((result.fun @ result.fun) / (y.size - 4))
    if residual > max(.003, 1.25 * noise) or np.hypot(*result.x[:2]) < max(.8 * band, 5 * residual):
        return None
    grid = np.linspace(0, x[-1], math.ceil(8 * x[-1]) + 1)
    predicted, jac = signal(result.x, grid)
    influence = np.linalg.pinv(result.jac)
    covariance = influence @ influence.T
    variance = np.einsum("ij,jk,ik->i", jac, covariance, jac)
    radius = 2.65 * max(noise, residual) * np.sqrt(np.maximum(0, variance)) + band_error
    distances = np.abs(predicted)
    exits = [np.flatnonzero(mask) for mask in (
        distances > band + radius, distances > band, distances > band - radius)]
    if not exits[1].size or not exits[0].size or exits[2][-1] == grid.size - 1:
        return None
    lo, mid, hi = [idx[-1] for idx in exits]
    when = t[start + pivot] + dt * (grid[mid] + grid[mid + 1]) / 2
    return _Timing(when, 0., dt * (grid[mid] - grid[lo]) + dt / 8,
                   dt * (grid[hi] - grid[mid]) + dt / 8)


def _with_frequency(result):
    """Add the frequency that follows from the period; nothing else changes. / 周期から決まる周波数だけを足す。"""
    period = result["period"]
    if period is None:
        result["frequency"] = None
        result["unavailable"].setdefault("frequency", result["unavailable"].get("period", result["reason"]))
    elif period["lower"] > 0 and math.isfinite(1 / period["lower"]):
        result["frequency"] = dict(value=1 / period["value"], lower=1 / period["upper"], upper=1 / period["lower"])
    else:
        result["frequency"] = None
        result["unavailable"]["frequency"] = msg(
            "The period interval includes zero, so the frequency has no upper bound. Sample faster.")
    return result


def waveform_edges(pairs, *, settling_fraction: float = 0.05,
                   clip_limits: tuple[float, float] | None = None, adc_step: float | None = None):
    """Measure two-state pulse timing and levels. / 二状態パルスの時間量とレベルを測る。

    Pass increasing (seconds, level) pairs. The timing conditions require two sustained levels.
    Each flat part has at least 10 samples. Each edge is no longer than the shorter neighboring
    flat part. Ringing after the edge must be no larger than the greater of the noise and
    5% of the step. Baseline drift is allowed up to the greater of the noise and 5% of the step.
    ADC quantization and noise up to 5% of the step are supported, as are unequal rise and fall
    times, unequal dwell lengths and edges shorter than a sample interval.

    Rise and fall are measured at 10–90% and 90–10% of the step. Width and period use the 50%
    crossings. Duty divides width by period. Frequency is the reciprocal of the period, and its
    bounds are the reciprocals of the period bounds. An unresolved positive duration has a zero lower
    bound. A single complete low-going pulse gives width but cannot give a repeat period.
    Supply adc_step and clip_limits in the input's value units when known.

    Read within_contract, conditions and notice. Each condition lists met, the measured value,
    limit and unit. The notice gives a measured value when available and one next step.
    A null met means the check lacks evidence. These are checks on the sampled
    trace. Ringing, small shelves and drift can be hidden by noise or sampling. A possible shelf
    can be indistinguishable from a slow edge. Read transition_count for the count and range.
    Outside the timing conditions, read the wider intervals and any candidate_details. Ordered
    levels and signed edges remain available for multilevel records. Read unavailable for missing
    quantities. Peak and settling values are provisional, and repeatability retains individual events.
    An aliased repeat can give samples_per_period and minimum_sample_rate_hz as acquisition guidance.
    The pulse presence test has a 1% false-alarm bound for independent Gaussian white noise.
    A record without two supported levels can raise ValueError.
    With more than two levels, level_numbers gives equal heights in levels the same number, from the lowest.
    An intermediate shelf shorter than 6 samples, or a third level closer than 8% of the step to a
    neighboring level, may be measured as two levels without a notice.

    入力は増加する時刻（秒）とレベル。時間計測の対象は持続する二つのレベル。各平坦部に10標本以上あり、
    各遷移は前後の短い方の平坦部以下。遷移後のリンギングと基線変動は、それぞれ雑音と段差の5%の大きい方以下。
    ADC の量子化、段差の5%までの雑音、立上りと立下りや滞留長の違い、1標本間隔未満の遷移も対象。
    立上りと立下りは段差の10–90%と90–10%、幅と周期は50%交点で測り、デューティは幅と周期の比。
    周波数 frequency は周期の逆数で、下限と上限は周期の上限と下限の逆数。
    正の遷移時間を識別できない場合は区間の下限をゼロとする。完全な単発負パルスでも幅を測れるが周期は未取得。
    既知の ADC 刻みと飽和端は入力と同じ単位で adc_step と clip_limits に指定する。
    within_contract、conditions、notice を参照する。各条件には判定 met、測定値、基準値、単位を返す。
    notice には測定できた値と次の手順を一つ示す。
    証拠が不足する条件では met は null。リンギング、途中の台地、基線変動は雑音や標本化で識別できないことがある。
    途中の台地と遅い遷移を区別できない場合も示す。transition_count に遷移数と範囲を返す。
    条件外では広い区間と候補 candidate_details を参照する。多段波形は出現順のレベルと符号付き段差を返す。
    未取得の量は unavailable に示す。行き過ぎ・行き不足と整定は暫定値で、repeatability に各事象を残す。
    未解像の反復では samples_per_period と minimum_sample_rate_hz を取得の目安にできる。
    独立なガウス白色雑音でパルス検定の誤報上限は1%。二つのレベルを支持する証拠がなければ ValueError を返すことがある。
    三つ以上のレベルでは、level_numbers が levels の同じ高さに同じ番号(低い方から 1)を付ける。
    6標本未満の中間の棚と、隣のレベルとの差が段差の8%未満の第三のレベルは、知らせが出ないまま2つのレベルとして測ることがある。
    """
    t, y = _pairs(pairs, "waveform_edges")
    steps = _axis_steps(t, "waveform_edges")
    if _clock_is_coarse(t[0], t[-1], steps.min()):
        raise ValueError(f"waveform_edges: {_CLOCK_PRECISION_REASON}")
    band = _positive(settling_fraction, "settling_fraction", "waveform_edges")
    if band >= 0.5:
        raise ValueError("waveform_edges: settling_fraction must be less than one half")
    if adc_step is not None:
        if isinstance(adc_step, (bool, np.bool_)):
            raise ValueError("waveform_edges: adc_step must be a positive finite resolution")
        adc_step = _positive(adc_step, "adc_step", "waveform_edges")
    if t.size < 6:
        raise ValueError("waveform_edges: too few samples for two dwells; capture at least three samples per level")
    clipped = None
    if clip_limits is not None:
        try:
            if isinstance(clip_limits, (str, bytes, dict)) or np.ma.is_masked(clip_limits):
                raise TypeError
            rail_low, rail_high = clip_limits
        except (TypeError, ValueError):
            raise ValueError("waveform_edges: clip_limits must contain the lower and upper ADC rails") from None
        rail_low = _scalar(rail_low, "lower ADC rail", "waveform_edges")
        rail_high = _scalar(rail_high, "upper ADC rail", "waveform_edges")
        if rail_low >= rail_high:
            raise ValueError("waveform_edges: ADC rails must be in increasing order")
        clipped = (y <= rail_low) | (y >= rail_high)
    bottom, ceiling = y.min(), y.max()
    magnitude = max(abs(bottom), abs(ceiling))
    span = float(ceiling / magnitude - bottom / magnitude) if magnitude else 0.
    if span <= 16 * np.finfo(float).eps:
        raise ValueError("waveform_edges: no two plateau states: a constant record. "
                         "The lowest scan threshold is 0 in input units; capture a changing signal.")
    probe = y / magnitude
    code_width = _code_step(probe, span, observed=True) if adc_step is None else adc_step / float(magnitude)
    if code_width >= span:
        raise ValueError("waveform_edges: the record spans at most one ADC step. Increase the acquisition resolution.")
    code = code_width * float(magnitude)
    centred = probe - probe.mean()
    spike = np.max(centred ** 2) > .65 * (centred @ centred)
    sample_changes = np.count_nonzero(np.diff(probe))
    changes_only = sample_changes <= 2
    rough = np.median(np.abs(np.diff(probe, n=2))) / (math.sqrt(6) * .67449)
    origin, top = np.quantile(y, [.1, .9])
    qlow, qhigh = (origin / magnitude, top / magnitude) if magnitude else (0., 0.)
    trip = qhigh - qlow
    fast = _fast_repeat(t, probe, (qlow + qhigh) / 2)
    low_band, high_band = np.abs(probe - qlow) <= .07 * trip, np.abs(probe - qhigh) <= .07 * trip
    clean = (trip > 35 * rough and np.count_nonzero(low_band | high_band) >= .89 * t.size
             and np.count_nonzero(np.diff(probe > (qlow + qhigh) / 2)) < t.size / 8)
    fast_background = _continuous_background(probe, rough) if fast is not None else None
    if fast is not None and fast_background is None and (clipped is None or not clipped.any()):
        return _with_frequency(_unresolved_cycle(sampling=fast))
    exact_two = clean and rough == 0 and np.all((probe == qlow) | (probe == qhigh))
    simple_edges = False
    if clean and not code_width and .008 * trip < rough < .023 * trip:
        # A third mode needs a pause or reversal between the two occupied bands.
        # 第三のモードには二つの帯域の間で停滞か折り返しが必要。
        between = ~(low_band | high_band)
        delta = np.diff(probe)
        change = np.minimum(np.abs(delta[:-1]), np.abs(delta[1:]))
        simple_edges = (not between[[0, -1]].any() and not np.any(
            between[1:-1] & ((delta[:-1] * delta[1:] <= 0) | (change <= 3 * rough))))
    dwells, certain, penalty = ([], [], 0.) if exact_two or simple_edges else _level_paths(probe, rough, code_width)
    strong_states = {d.state for d in certain}
    state_count = len({d.state for d in dwells})
    split_modes = state_count >= 3 and _split_plateau_modes(probe, dwells)
    if (fast is None and len(strong_states) >= 3 and not spike and not split_modes
            and sum(d.stop - d.start for d in certain) >= .6 * t.size):
        return _with_frequency(_level_only(t, y, clipped, dwells, certain, penalty, code, rough))
    if fast is None and not clean and not changes_only and _continuous_ramp(t, probe, rough, code_width):
        raise ValueError("waveform_edges: pulse timing does not apply to continuous ramps without sustained plateau states. "
                         "Measure the ramps' slopes or repeat period.")

    def unresolved_cycle(cycle):
        period, lag = cycle
        sampling = fast
        if sampling is None and lag < _MIN_PERIOD_SAMPLES:
            sampling = lag, period["value"] / lag
        return _with_frequency(_unresolved_cycle(sampling=sampling))

    present, sensitivity = _scan_dwells(probe, 2, alpha=.006) if clean else (False, math.inf)
    if not present:
        present, sensitivity = _pulse_evidence(probe)
    background = fast_background
    check_background = fast is None and not clean and not changes_only and not spike
    background_checked = check_background and present
    if background_checked:
        background = _continuous_background(probe, rough)
    if state_count >= 3 and present and not spike and background is None and not split_modes:
        # The two-state pulse screens below do not describe a staircase.
        # 以下の二状態パルスの検査は多段波形には適用しない。
        return _with_frequency(_level_only(t, y, clipped, dwells, certain, penalty, code, rough))
    cycle = None
    if not clean and not changes_only and not spike:
        white = present or _scan_dwells(probe, 2, alpha=.006)[0]
        if white:
            abrupt = present and _localized_change(probe)
            if not abrupt and _separated_dwells(probe, rough):
                margin = max(.10 * trip, 2.3 * rough)
                occupied = (np.abs(probe - qlow) <= margin) | (np.abs(probe - qhigh) <= margin)
                separated = present or np.mean(occupied) >= .81 or _reject_mixed_walk(probe)
            else:
                separated = False
            if not abrupt and not separated:
                cycle = _short_cycle(t, probe)
            present = separated or abrupt or cycle is not None
        elif not present:
            cycle = _short_cycle(t, probe)
            present = cycle is not None
    if present and not changes_only and not (exact_two or simple_edges) and len(strong_states) < 2 and (
            sample_changes > max(8, t.size / 40)
            and np.unique(probe[::max(1, t.size // 4096)]).size <= 6):
        cycle = _short_cycle(t, probe) if cycle is None else cycle
        present = cycle is not None
    if not present and not spike and t.size >= 15 and _localized_change(probe):
        # A short duty cycle can put both deciles on the same state.
        # デューティが小さいと両方の分位点が同じ状態に入ることがある。
        windows = np.lib.stride_tricks.sliding_window_view(probe, 5)
        flat = np.ptp(windows, axis=1) <= max(5 * rough, 32 * np.finfo(float).eps)
        if np.count_nonzero(flat) >= 2:
            supported = np.ptp(windows[flat, 0])
            present = supported > max(12 * rough, 2.25 * trip)
    if check_background and present and not background_checked:
        background = _continuous_background(probe, rough)
    if not present and not spike and background is None and len(strong_states) == 2 and rough < .065 * span:
        # Long, separated fits can survive a failed pulse-shape screen. / 長く離れた台地は形状検査を通らなくても測れる。
        supported = [d for d in certain if d.stop - d.start >= 5]
        if len(supported) >= 2 and sum(d.stop - d.start for d in supported) >= .45 * t.size:
            means = [probe[d.start:d.stop].mean() for d in supported]
            present = np.ptp(means) > max(.45 * span, 8 * rough)
    if background and background[1] is not None:
        if cycle is None:
            cycle = _short_cycle(t, probe)
        if cycle is not None:
            period, _ = cycle
            lag = period["value"] / np.median(steps)
            frequency, error = background[1]
            if lag <= 16.01 and abs(frequency - 1 / lag) <= error:
                return unresolved_cycle(cycle)
    if not present or spike or background:
        seen = background[0] if background else "only a single spike" if spike else "only noise or unsupported excursions"
        raise ValueError(f"waveform_edges: no two plateau states: {seen}. "
                         f"The lowest scan threshold is {sensitivity * magnitude:.3g} in input units. "
                         "A wandering baseline and a pulse can be indistinguishable in one record; "
                         "capture another cycle or independently measure the baseline.")
    scale = top - origin
    # Sparse duty cycles can hide a long enough dwell from both deciles.
    # デューティが小さいと十分な滞留が両分位点に現れない場合がある。
    tail = (.45 if not clean and rough < .025 * trip else 1.) * scale
    if scale == 0 or y.min() < origin - tail or y.max() > top + tail:
        triplets = np.lib.stride_tricks.sliding_window_view(y, 3)
        origin, top = triplets.max(axis=1).min(), triplets.min(axis=1).max()
        scale = top - origin
    if scale == 0:
        raise ValueError("waveform_edges: no two sampled plateau states; capture longer dwells at both levels")
    with np.errstate(over="ignore", invalid="ignore"):
        z = (y - origin) / scale
    if not np.isfinite(scale) or not np.isfinite(z).all():
        raise ValueError("waveform_edges: levels exceed the supported numeric range")
    rough_noise = rough * (float(magnitude) / scale)
    guide = z
    if rough_noise >= .035:
        from scipy.ndimage import median_filter

        guide = median_filter(z, size=3, mode="nearest")
    if state_count >= 3 and not split_modes:
        return _with_frequency(_level_only(t, y, clipped, dwells, certain, penalty, code, rough))
    left, right = _plateau_anchors(guide)
    if len(dwells) >= 2 and not left.size:
        left = np.array([d.stop - 1 for d in dwells[:-1]])
        right = np.array([d.start for d in dwells[1:]])
        dwell_states = np.array([d.state for d in dwells])
        directions = np.diff(dwell_states) > 0
    elif left.size:
        sampled = guide[right] > .5
        dwell_states = np.r_[not sampled[0], sampled]
        directions = sampled
    else:
        cycle = _short_cycle(t, z) if cycle is None else cycle
        if cycle is not None:
            return unresolved_cycle(cycle)
        raise ValueError("waveform_edges: no transition between sampled plateau states. Several shapes fit; "
                         "capture both levels of the full pulse.")
    starts, stops = np.r_[0, right], np.r_[left + 1, t.size]
    state_ids = np.unique(dwell_states)
    cut_end = _moving_end(guide[max(0, starts[-1] - 8):], rough_noise)
    cut_start = _moving_end(guide[:stops[0] + 8][::-1], rough_noise)
    retained = np.ones(starts.size, dtype=bool)
    for i, cut in ((0, cut_start), (-1, cut_end)):
        if not cut:
            continue
        section = guide[starts[i]:stops[i]]
        extreme = section < .16 if dwell_states[i] == state_ids[0] else section > .84
        extent = _flat_end_support(section, extreme, rough_noise) if i == -1 else (
            _flat_end_support(section[::-1], extreme[::-1], rough_noise))
        retained[i] = extent is not None
        if extent is not None:
            if i == 0:
                starts[i] = stops[i] - extent
            else:
                stops[i] = starts[i] + extent
    if not retained.any():
        if split_modes:
            return _with_frequency(_level_only(t, y, clipped, dwells, certain, penalty, code, rough))
        raise ValueError("waveform_edges: the baseline changes without sustained plateau states. Remove baseline drift.")
    confirmed_levels = exact_two or simple_edges or len(strong_states) >= 2
    for state in state_ids:
        mask = (dwell_states == state) & retained
        if not confirmed_levels and mask.any() and not _has_flat_dwell(z, starts[mask], stops[mask]):
            if cycle is None:
                cycle = _short_cycle(t, z)
            if cycle is not None:
                return unresolved_cycle(cycle)
            raise ValueError("waveform_edges: the signal changes continuously without two flat plateau states. "
                             "Capture both pulse dwells.")
    cores = [_dwell_indices(a, b) for a, b in zip(starts, stops, strict=True)]
    levels = {}
    per_dwell = [None] * len(cores)
    for state in state_ids:
        members = np.flatnonzero((dwell_states == state) & retained)
        if members.size:
            pool = _plateau_stats(z, np.concatenate([cores[i] for i in members]))
            levels[state] = pool
            for i in members:
                per_dwell[i] = pool
    if clipped is not None and any(clipped[v[3]].any() for v in levels.values()):
        raise ValueError("waveform_edges: an ADC rail clips a plateau; reacquire with a wider input range")
    if fast is not None:
        return _with_frequency(_unresolved_cycle(sampling=fast))
    wandering = any(noise > .055 and stats["lag1_correlation"] > max(.27, 2.5 / math.sqrt(stats["samples"]))
                    for _, noise, stats, _ in levels.values())
    if not clean and rough_noise > .018 and len(levels) >= 2:
        margin = max(.13, 2.2 * rough_noise)
        in_states = np.logical_or.reduce([np.abs(z - item[0]) <= margin for item in levels.values()])
        wandering |= np.mean(in_states) < .70
    if wandering and rough_noise > .018:
        if cycle is None:
            cycle = _short_cycle(t, probe)
        if cycle is None and not _reject_mixed_walk(probe):
            raise ValueError("waveform_edges: several shapes fit the observed levels. "
                             "A wandering baseline and a pulse can be indistinguishable in one record; "
                             "capture another cycle or independently measure the baseline.")

    unresolved = np.diff(np.unique(y)).min() if not code and any(
        item is not None and item[1] == 0. for item in per_dwell) else 0.

    def level_error(state):
        centre, noise, stats, indices = state
        step = code if code or noise else unresolved
        values = z[indices]
        se = noise / math.sqrt(stats["effective_samples"])
        quarter = max(1, values.size // 4)
        drift = abs(values[:quarter].mean() - values[-quarter:].mean()) / 2
        guard = abs(np.median(values) - centre) + max(0., drift - se)
        return scale * (3.75 * se + guard) + step / 2

    errors = {id(item): level_error(item) for item in levels.values()}
    bounds = {state: _estimate(origin + scale * item[0], errors[id(item)]) for state, item in levels.items()}
    dwell_errors = [errors.get(id(item), 0.) for item in per_dwell]
    shape = "truncated pulse" if cut_start or cut_end else "two-level pulse"
    pad = np.maximum(2, right - left)
    first = np.maximum(starts[:-1], left - pad)
    last = np.minimum(stops[1:] - 1, right + pad)
    edges = []
    edge_data = []
    for i, (a, b) in enumerate(zip(first, last, strict=True)):
        before, after = per_dwell[i:i+2]
        if before is None or after is None:
            edges.append(None)
            edge_data.append(None)
            continue
        swing = after[0] - before[0]
        if abs(swing) <= max(3 * rough_noise, _MIN_NORMALIZED_STEP):
            edges.append(None)
            edge_data.append(None)
            continue
        offset = starts[i]
        stop = min(t.size, max(b + 2, stops[i + 1]))
        normalized = (z[offset:stop] - before[0]) / swing
        noise = max(before[1], after[1], rough_noise) / abs(swing)
        rho = max(0., before[2]["lag1_correlation"], after[2]["lag1_correlation"])
        adc = code / (scale * abs(swing))
        common = max(dwell_errors[i:i+2]) / (scale * abs(swing))
        # Keep an unresolved ADC gap in the level bounds only. / 未解像の ADC 刻みはレベル区間だけに含める。
        if not code:
            common = max(common if before[1] else 0., common if after[1] else 0.)
        edges.append(_edge_crossings(t[offset:stop], normalized, a - offset, b - offset,
                                     left[i] - offset, right[i] - offset, 0, stops[i + 1] - offset,
                                     noise, rho, common, adc))
        edge_data.append((noise, adc, common, swing))
    complete = sum(edge is not None and edge[-1] is not None for edge in edges)
    count = sum(edge is not None for edge in edges)
    if not any(edge is not None for edge in edges) and not (cut_start or cut_end):
        cycle = _short_cycle(t, z)
        if cycle is not None:
            return unresolved_cycle(cycle)
        raise ValueError("waveform_edges: no complete crossings between plateau states. Several shapes fit; "
                         "capture the full transition.")
    names = ("rise_time", "fall_time", "width", "period", "duty", *_PROVISIONAL)
    metrics = {name: [] for name in names}
    unavailable = {}
    long_edges = False
    if complete < len(edges):
        unavailable["edges"] = "Some thresholds lack a crossing bracket. Capture the full transition at a higher sample rate."
    observed_edges = []
    ringing = 0.
    low_pulse = len(edges) == 2 and not directions[0] and not (cut_start or cut_end)
    for i, (rise, edge) in enumerate(zip(directions, edges, strict=True)):
        if edge is None:
            continue
        _, mid, exit_, transition = edge

        def add(key, timing):
            metrics[key].append((mid.value, timing))

        if transition is not None:
            add("rise_time" if rise else "fall_time", transition)
        observed_edges.append(dict(direction="rise" if rise else "fall", time=float(mid.value),
                                   crossing=dict(value=float(mid.value), lower=float(mid.value - 3 * mid.se - mid.early),
                                                 upper=float(mid.value + 3 * mid.se + mid.late)),
                                   from_level=_estimate(origin + scale * per_dwell[i][0], dwell_errors[i]),
                                   to_level=_estimate(origin + scale * per_dwell[i + 1][0], dwell_errors[i + 1]),
                                   duration=_timing_bounds(*transition, math.inf) if transition is not None else None))
        following = edges[i + 1] if i + 1 < len(edges) else None
        next_mid = following[1] if following is not None else None
        if (rise or low_pulse) and next_mid is not None and rise != directions[i + 1]:
            width = _distance(next_mid, mid)
            add("width", width)
            edge_span = sum(item.value for item in (transition, following[-1]) if item is not None)
            long_edges |= edge_span >= width.value / 2
            if i + 2 < len(edges) and edges[i + 2] is not None and directions[i + 2]:
                period = _distance(edges[i + 2][1], mid)
                add("period", period)
                ratio = width.value / period.value
                lo = max(0., width.value - width.early) / (period.value + period.late)
                hi = min(1., (width.value + width.late) / max(width.value, period.value - period.early))
                se = math.hypot(width.se, period.se * ratio) / period.value
                add("duty", _Timing(ratio, se, ratio - lo, hi - ratio))
        if exit_ is None:
            continue
        noise, adc, common, swing = edge_data[i]
        end_of_dwell = (next_mid.value if next_mid is not None else t[left[i + 1]]
                        if i + 1 < len(edges) else None)
        stop_time = t[-1] if end_of_dwell is None else mid.value + (end_of_dwell - mid.value) / 2
        stop = t.searchsorted(stop_time, side="right")
        if cut_end:
            stop = min(stops[i + 1], stop)
        start = t.searchsorted(min(exit_.value, mid.value - mid.early))
        if start >= stop:
            continue
        settle_start = t.searchsorted(mid.value) - 1
        offset = max(0, min(start, settle_start) - 1)
        times = t[offset:min(t.size, stop + 1)]
        trace = (z[offset:offset + times.size] - per_dwell[i][0]) / swing
        stop -= offset
        start -= offset
        peak = start + np.argmax(trace[start:stop])
        excess = max(0.0, trace[peak] - 1)
        increments = np.abs(np.diff(trace[max(0, peak - 1):peak + 2]))
        # Allow for selection across the dwell, without relying on independent samples.
        # 滞留全体からの選択を、標本の独立性を仮定せずに見込む。
        tail = math.sqrt(2 * math.log(40 * (stop - start))) * noise
        destination_error = common
        error = tail + destination_error + adc / 2 + np.max(increments, initial=0) / 2
        peak_key = "overshoot" if rise else "undershoot"
        if clipped is not None and clipped[offset + start:offset + stop].any():
            unavailable[peak_key] = "An ADC rail clips the peak. Reacquire with a wider input range."
        else:
            add(peak_key, _Timing(excess, 0., error, error))
        start = settle_start - offset
        if stop - start < 4:
            continue
        local_swing = abs(per_dwell[i][0] - per_dwell[i + 1][0])
        source_error = dwell_errors[i] / (scale * local_swing)
        target_error = dwell_errors[i + 1] / (scale * local_swing)
        band_error = target_error + band * (source_error + target_error)
        if not adc:
            # An unresolved code gap in a quiet state bounds its level, not its measured deviation.
            # 静かな台地の未解像コード差はレベル区間だけに使い、観測偏差には含めない。
            if per_dwell[i + 1][1] == 0.:
                band_error = band * source_error if per_dwell[i][1] else 0.
        ringing_noise = rough_noise / local_swing
        exit_sample = times.searchsorted(exit_.value)
        settling = _ring_settling(times, trace, max(start, exit_sample - 1), stop,
                                  band, ringing_noise, band_error + adc / 2)
        ring_threshold = max(.008, 1.65 * ringing_noise, adc)
        if settling is not None or excess > ring_threshold or right[i] - left[i] >= 4:
            tail_trace = trace[start:stop] - 1
            if tail_trace.size >= 3:
                smooth_tail = (tail_trace[:-2] + tail_trace[1:-1] + tail_trace[2:]) / 3
                peak_pos = int(smooth_tail.argmax())
                if settling is not None or min(smooth_tail[peak_pos], -smooth_tail[peak_pos:].min()) > ring_threshold:
                    ringing = max(ringing, excess, float(smooth_tail[peak_pos]))
        if settling is None:
            target = per_dwell[i + 1]
            corr = max(0., target[2]["lag1_correlation"])
            local_noise = max(ringing_noise, target[1] / local_swing) * math.sqrt((1 + corr) / (1 - corr))
            local_tail = math.sqrt(2 * math.log(40 * (stop - start))) * local_noise
            settling = _settling(times, trace, start, stop, band, local_tail + band_error + adc / 2,
                                 white_noise=local_noise, band_error=band_error + adc / 2)
        if settling is not None:
            add("rise_settling_time" if rise else "fall_settling_time", _distance(settling, mid))
    results = {name: _combine_events(items, 1. if name == "duty" else math.inf) for name, items in metrics.items()}
    period = results["period"][0]
    if period is not None:
        step = float(np.median(steps))
        if period["upper"] / step < _MIN_PERIOD_SAMPLES:
            return _with_frequency(_unresolved_cycle(sampling=(period["value"] / step, step)))
    for name, (estimate, stats) in results.items():
        if estimate is None and stats is None and name not in unavailable:
            if name.endswith("settling_time"):
                unavailable[name] = "Settling is unbounded in the observed dwell. Inspect the individual edge."
            elif name in ("period", "duty") and len(observed_edges) == 2 and shape == "two-level pulse":
                unavailable[name] = "Period and duty require a repeating signal."
            else:
                unavailable[name] = "The required crossings are missing. Capture the needed transitions."
    for name in unavailable.keys() & results.keys():
        if results[name][1] is not None:
            results[name] = None, results[name][1]
    reason = (
        f"Detected {shape}; see the individual levels and transitions." if shape != "two-level pulse" else
        "Several shapes fit a lone transition. Check the baseline independently to distinguish them."
        if count == 1 else
        "Correlated plateau noise reduces the number of independent samples."
        if any(v[2]["lag1_correlation"] > .25 for v in levels.values()) else
        "Sample spacing, local slope and plateau noise set the measurement intervals."
    )
    low, high = bounds.get(state_ids[0]), bounds.get(state_ids[-1])
    if low is None or high is None:
        unavailable["levels"] = "The record ends during a transition. Capture the missing destination dwell."
    centres = np.array([item[0] if item is not None else np.nan for item in per_dwell])
    swing = float(np.ptp([item[0] for item in levels.values()]))
    step_supported = swing > _MIN_NORMALIZED_STEP
    # Keep sample-count checks in the working scale when the step is unresolved.
    # 段差が未解像なら標本数の検査は作業スケールで行う。
    swing = swing if step_supported else 1.
    plateau_noise = max(rough_noise, *(item[1] for item in levels.values())) / swing
    assessment, drift = _two_level_assessment(t, z / swing, starts, stops, left, right, edges, centres / swing,
                                              plateau_noise, rough_noise / swing, code / (scale * swing), ringing,
                                              step_supported=step_supported)
    if not assessment["within_contract"]:
        conditions = assessment["conditions"]
        error = float(scale * swing * (plateau_noise + drift + ringing) + code / 2)
        for level in (*bounds.values(), *(edge[key] for edge in observed_edges for key in ("from_level", "to_level"))):
            level["lower"] -= error
            level["upper"] += error
        uncertainty = float(np.median(steps))
        widest = max((t[b] - t[a] for a, b in zip(left, right, strict=True)), default=uncertainty)
        ambiguity = .5 if conditions["shelf"]["value"] else 0.
        uncertainty += float(min(widest, max(ambiguity, 4 * plateau_noise, 4 * ringing) * widest))
        for edge in observed_edges:
            crossing = edge["crossing"]
            crossing["lower"] -= uncertainty
            crossing["upper"] += uncertainty
            if edge["duration"] is not None:
                _pad_bounds(edge["duration"], 2 * uncertainty, math.inf)
        for name, (estimate, stats) in results.items():
            if stats is None:
                continue
            limit = 1. if name == "duty" else math.inf
            margin = (2 * uncertainty / min(item[1].value for item in metrics["period"]) if name == "duty" else
                      plateau_noise + ringing if name in ("overshoot", "undershoot") else 2 * uncertainty)
            for item in stats["events"]:
                _pad_bounds(item, margin, limit)
            if estimate is not None:
                factor = math.sqrt(len(stats["events"])) if not (ambiguity or ringing) else 1.
                _pad_bounds(estimate, margin / factor, limit)
    level_list = sorted(bounds.values(), key=lambda item: item["value"])
    result = dict(low=low, high=high, transitions=count, reason=reason, shape=shape, levels=level_list,
                edges=observed_edges, unavailable=unavailable, provisional=list(_PROVISIONAL),
                cautions={"width_and_duty": msg(_EDGE_WIDTH_GUIDANCE)} if long_edges else {},
                plateau_noise={label: levels[state][2] for label, state in
                               zip(("low", "high"), (state_ids[0], state_ids[-1]), strict=True) if state in levels},
                repeatability={name: stats for name, (_, stats) in results.items() if stats is not None},
                **{name: estimate for name, (estimate, _) in results.items()}, **assessment)
    return _with_frequency(result)


def _sinusoid_design(order, f, t):
    phase = (2 * np.pi * f) * t[:, None] * order
    sin, cos = np.sin(phase), np.cos(phase)
    return np.column_stack((np.ones(t.size), cos, sin)), sin, cos


def _fit_orders(f, rate, orders):
    """Group orders indistinguishable on the sampling clock. / 標本化で同一になる次数をまとめる。"""
    from drivedecide import aliased_frequency

    folded = aliased_frequency(orders * f, rate)
    tol = 32 * np.finfo(float).eps * rate
    keys, counts, groups = [], [], []
    for hz in folded:
        match = next((i for i, key in enumerate(keys) if abs(key - hz) <= tol), None)
        if match is None:
            match = len(keys)
            keys.append(hz)
            counts.append(1)
        else:
            counts[match] += 1
        groups.append(match)
    # Return group membership in order, including aliases to DC and Nyquist. / DC とナイキストも群として返す。
    groups = np.asarray(groups)
    unique = np.asarray(counts)[groups] == 1
    regular = (folded > tol) & (folded < rate / 2 - tol)
    leaders = np.unique(groups, return_index=True)[1]
    return folded, unique & regular, (folded[leaders] > tol) & ~regular[leaders], leaders[regular[leaders]]


def _band_edge_seed(cost, seed, rate, size, tolerance):
    """Refine a single tone despite DC or conjugate leakage. / DC や共役成分が漏れる場合に単一成分を絞る。"""
    width = rate / size
    trials = np.linspace(max(width / 2, seed - width), min(rate / 2, seed + width), 17)
    best = min(range(trials.size), key=lambda i: cost(trials[i]))
    return _bounded_minimum(cost, trials[max(0, best - 1)], trials[min(trials.size - 1, best + 1)], tolerance)


def _frequency_search(cost, single_cost, seed, rate, size, step, order_count, single_adc):
    """Refine the harmonic residual across folded or distorted FFT lobes. / 歪みや折り返しのある FFT 主峰で残差を絞る。"""
    width = rate / size
    tolerance = step * 1e-12
    near_edge = seed < 3 * width or seed > rate / 2 - width
    centre = _band_edge_seed(single_cost, seed, rate, size, tolerance) if near_edge else seed
    left, right = max(width / 2, centre - step), min(rate / 2, centre + step)
    f = _bounded_minimum(cost, left, right, tolerance)
    multiples = np.arange(2, 2 * order_count + 1)
    aliases = np.abs(seed - rate * np.rint(seed / rate * multiples) / multiples)
    floor = size * (32 * np.finfo(float).eps * size * order_count) ** 2
    best = cost(f)
    # A clean line can fit equally well as a higher order of a different trial. / 純粋な線は別の試行周波数の高次成分としても当てはまりうる。
    if near_edge:
        single_error = single_cost(centre)
        if single_error <= floor and single_error + floor < single_cost(f):
            return float(centre)
    if (best > floor and (near_edge or np.any(aliases < width)
                         or abs(f - centre) >= step - 2 * tolerance)):
        # Use the same model to locate and refine each sampled residual minimum. / 同じモデルで残差の谷を探して絞る。
        trials = np.unique(np.r_[np.linspace(max(width / 2, seed - 2 * width),
                                             min(rate / 2, seed + 2 * width), 65), f])
        scores = np.asarray([cost(hz) for hz in trials])
        local = np.flatnonzero((scores <= np.r_[np.inf, scores[:-1]]) & (scores <= np.r_[scores[1:], np.inf]))
        minima = [(f, best)]
        for i in local:
            trial = _bounded_minimum(cost, trials[max(0, i - 1)], trials[min(trials.size - 1, i + 1)], tolerance)
            score = cost(trial)
            minima.append((trial, score))
            if score + floor < best:
                f, best = trial, score
            elif score <= floor and best <= floor and single_cost(trial) + floor < single_cost(f):
                # Prefer the actual dominant line over an equally fitting missing fundamental. / 同じ残差なら欠けた基本波より主線を選ぶ。
                f, best = trial, score
        dof = size - 2 * order_count - 2
        noise_margin = 2 * best * math.sqrt(2 / dof)
        if best > floor and any(abs(trial - f) > width / 2 and score <= best + noise_margin
                                for trial, score in minima):
            # A single resolved line can also fit at an integer submultiple.
            # 分解できた単一の線は整数分の一の周波数でも適合しうる。
            single = _bounded_minimum(single_cost, left, right, tolerance)
            if single_adc(single):
                return float(single)
            raise ValueError("waveform_harmonics: competing fundamental frequencies; supply fundamental_hz or capture a longer record")
    return float(f)


def _within_adc_cells(residual, jacobian, radius):
    """Test whether a local harmonic fit can pass through every ADC cell. / 局所的な高調波近似が全 ADC セルを通れるか調べる。"""
    if not radius or (residual @ residual) > residual.size * radius ** 2:
        return False
    if np.max(np.abs(residual)) <= radius:
        return True
    from scipy.optimize import linprog

    norm = np.linalg.norm(jacobian, axis=0)
    active = norm > 0
    scaled = jacobian[:, active] / norm[active]
    constraints = np.vstack((scaled, -scaled))
    limits = 1 + np.r_[residual, -residual] / radius
    return linprog(np.zeros(scaled.shape[1]), A_ub=constraints, b_ub=limits,
                   bounds=(None, None), method="highs").success


def _stationary_issue(residual, design, f, rate, orders, samples, amplitude, phase_direction, rho):
    """Diagnose prominent residual structure outside the harmonic model. / 高調波モデルで説明できない強い残差の原因を調べる。"""
    power = residual @ residual
    numerical = samples.size * (1e-8 * amplitude) ** 2
    if power <= numerical:
        return None
    trend = (samples - samples.mean()) / samples.size
    # Look for a baseline slope before interpreting the residual as tone modulation.
    # 変調と見なす前に残差を基線の傾きで説明できるか調べる。
    if (residual @ trend) ** 2 > .4 * power * (trend @ trend):
        trend -= design @ np.linalg.lstsq(design, trend, rcond=None)[0]
        if (residual @ trend) ** 2 > .5 * power * (trend @ trend):
            return "a baseline slope dominates the residual. Remove the slope before fitting harmonics."
    if power > samples.size * (.012 * amplitude) ** 2:
        angle = 2 * np.pi * trend[:, None] * np.arange(1, 4)
        phase = phase_direction[:, None] * np.column_stack((trend ** 2, np.cos(angle), np.sin(angle)))
        base = np.column_stack((design, phase_direction * trend))
        phase -= base @ np.linalg.lstsq(base, phase, rcond=None)[0]
        fitted = phase @ np.linalg.lstsq(phase, residual, rcond=None)[0]
        if fitted @ fitted > max(.28, 28 / samples.size) * power:
            return "the fundamental shows changing frequency (phase flutter). Capture a steady segment."
    # Test changes in the fundamental's quadratures across the record. / 記録内で基本波の直交係数が変化するか調べる。
    if power > samples.size * (0.08 * amplitude) ** 2:
        k = (design.shape[1] - 1) // 2
        residual_fraction = max(0.2, 10 / (samples.size - design.shape[1]))
        quadratures = design[:, [1, k + 1]]
        for split in (samples.size // 3, samples.size // 2, 2 * samples.size // 3):
            contrast = quadratures * np.where(samples < split, -1, 1)[:, None]
            remaining = residual - contrast @ np.linalg.lstsq(contrast, residual, rcond=None)[0]
            if remaining @ remaining < (1 - residual_fraction) * power:
                return "the tone's amplitude or phase changes during the record. Capture a steady segment."
        # Smooth amplitude modulation catches bursts without assuming a switching instant. / 切替時刻を仮定せず振幅変調からバーストを検出する。
        contrast = quadratures * np.cos(2 * np.pi * samples / samples.size)[:, None]
        remaining = residual - contrast @ np.linalg.lstsq(contrast, residual, rcond=None)[0]
        if remaining @ remaining < (1 - max(0.4, residual_fraction)) * power:
            return "the tone's amplitude or phase varies during the record. Capture a steady segment."
    window = np.hanning(samples.size)
    nfft = 2 * (1 << (samples.size - 1).bit_length())
    spectral_scale = math.log(100 * nfft) * (window @ window) / samples.size

    def coherent(error, reference_power):
        # Remove broadband AR(1) colour before testing for a spectral line.
        # スペクトル線の検査前に AR(1) 型の広帯域成分を除く。
        innovations = error
        if rho:
            innovations = np.r_[error[0] * math.sqrt(1 - rho ** 2), error[1:] - rho * error[:-1]]
        return (float(np.max(np.abs(np.fft.rfft(innovations * window, n=nfft)))) ** 2
                > spectral_scale * reference_power * (1 - rho ** 2))

    if not coherent(residual, power):
        return None
    # Clipping can leave higher integer orders in the residual. / クリップの残差には高次の整数次成分が残りうる。
    extra_orders = np.arange(1, min(31, samples.size // 8) + 1)
    folded, _, nyquist, leaders = _fit_orders(f, rate, extra_orders)
    # A candidate close to an existing line could absorb drift or beats. / 既存の線に近い成分はドリフトやビートを吸収しうる。
    occupied = np.r_[0, rate / 2, np.abs((orders * f + rate / 2) % rate - rate / 2)]
    candidates = leaders[(leaders >= orders.size)
                         & (np.min(np.abs(folded[leaders, None] - occupied), axis=1) >= rate / samples.size)]
    parity = 1 - 2 * (samples % 2)
    include_nyquist = np.any(nyquist) and not np.array_equal(design[:, -1], parity)
    reference_power = power
    if candidates.size or include_nyquist:
        _, sin, cos = _sinusoid_design(extra_orders[candidates], f / rate, samples)
        augmented = np.column_stack((design, cos, sin, parity)) if include_nyquist else np.column_stack((design, cos, sin))
        residual = residual - augmented @ np.linalg.lstsq(augmented, residual, rcond=None)[0]
        remaining_power = residual @ residual
        # Strong higher orders can mask a weaker off-model line. / 強い高次成分がモデル外の線を隠すことがある。
        if power - remaining_power > samples.size * (0.35 * amplitude) ** 2:
            if remaining_power > samples.size * (0.2 * amplitude) ** 2:
                return "large deviations remain after fitting higher orders. Isolate a steady tone and check for interference."
            reference_power = remaining_power
    if residual @ residual > numerical and coherent(residual, reference_power):
        return "the residual contains an extra tone or changing frequency. Isolate a steady tone."
    return None


def _harmonic_covariance(u, singular, vectors, noise_power, interval_power, rho, code_radius):
    """Project white or AR(1) residual covariance through the fitted Jacobian. / 残差共分散を当てはめのヤコビ行列で伝播する。"""
    covariance = (vectors.T * (interval_power / singular ** 2)) @ vectors
    if rho:
        from scipy.signal import lfilter

        coloured = lfilter([1], [1, -rho], u[::-1], axis=0)
        coloured[-1] /= math.sqrt(1 - rho ** 2)
        coloured *= math.sqrt(1 - rho ** 2)
        # Fitted sinusoids remove correlated power according to their leverage on the noise.
        # 当てはめた正弦波が除く相関雑音のパワーをレバレッジで補正する。
        effective_df = u.shape[0] - np.sum(coloured ** 2)
        marginal_power = noise_power * (u.shape[0] - u.shape[1]) / effective_df
        projected = (coloured / singular) @ vectors
        coloured_covariance = projected.T @ projected * marginal_power
        # Keep the white-noise bound in directions where estimating colour would shrink it.
        # 雑音の色を推定しても、白色雑音より狭い方向には縮めない。
        correction = coloured_covariance - (vectors.T * (noise_power / singular ** 2)) @ vectors
        eig, basis = np.linalg.eigh(correction)
        covariance += (basis * np.maximum(0, eig)) @ basis.T
    influence = code_radius * ((u / singular) @ vectors) if code_radius else None
    return covariance, influence


def _tone_projection(y, samples, frequency, trials, grid_step=0., *, alpha=.004, full_grid=False):
    """Test the searched sinusoid against Gaussian white noise. / 探索した正弦波をガウス白色雑音に対して検定する。"""
    centred = y - y.mean()
    energy = centred @ centred
    # Include adjacent bins when the taper favours a near-Nyquist peak.
    # 窓の影響でナイキスト付近にピークが出る場合は隣接ビンも調べる。
    candidates = (frequency - grid_step, frequency, frequency + grid_step) if grid_step else (frequency,)
    for candidate in candidates:
        if not 0 < candidate <= .5:
            continue
        _, sin, cos = _sinusoid_design(np.array([1]), candidate, samples)
        basis = cos if candidate == .5 else np.column_stack((cos, sin))
        basis -= basis.mean(axis=0)
        projected = basis @ np.linalg.lstsq(basis, centred, rcond=None)[0]
        if projected @ projected > energy * _projection_threshold(y.size, basis.shape[1], trials, alpha):
            return True
    if grid_step and full_grid:
        # The tapered peak can miss a strong component near a band edge.
        # Evaluate the centred sine/cosine projections on the same fixed grid.
        # 帯域端では窓付きピークが外れるため、同じ固定格子で DC 除去後の正弦・余弦射影を調べる。
        nfft = round(1 / grid_step)
        shape = np.fft.fft(np.ones(y.size), n=nfft)
        spectrum = np.fft.rfft(centred, n=nfft)
        bins = np.arange(1, nfft // 2)
        c, s = shape[bins].real, -shape[bins].imag
        double = shape[2 * bins]
        cc = (y.size + double.real) / 2 - c ** 2 / y.size
        ss = (y.size - double.real) / 2 - s ** 2 / y.size
        cs = -double.imag / 2 - c * s / y.size
        u, v = spectrum[bins].real, -spectrum[bins].imag
        determinant = cc * ss - cs ** 2
        numerator = ss * u ** 2 + cc * v ** 2 - 2 * cs * u * v
        if np.any(numerator > energy * determinant * _projection_threshold(y.size, 2, trials, alpha)):
            return True
        nyquist_norm = y.size - shape[nfft // 2].real ** 2 / y.size
        if spectrum[-1].real ** 2 > energy * nyquist_norm * _projection_threshold(y.size, 1, trials, alpha):
            return True
    return False


def _require_tone(y, samples, frequency, trials, grid_step=0.):
    """Require line evidence against white and wandering backgrounds. / 白色雑音と変動する背景の両方に対し線成分を確認する。"""
    if not _tone_projection(y, samples, frequency, trials, grid_step, full_grid=True):
        raise ValueError("waveform_harmonics: no measurable tone above the 1% white-noise detection threshold; "
                         "capture more periods or reduce the background")
    walk = np.diff(y)
    increments = _fourier_power(np.fft.rfft(walk - walk.mean()), walk.size)
    walk_ok = (_high_band(increments, walk.size, alpha=.002)
               or _tone_projection(walk, samples[:-1], frequency, trials, grid_step, alpha=.006))
    if walk_ok:
        spectrum = np.fft.rfft(y - y.mean())
        frequency_bins = np.sqrt(np.fft.rfftfreq(y.size))
        whitened = np.fft.irfft(spectrum * frequency_bins, n=y.size)
        power = _fourier_power(spectrum * frequency_bins, y.size)
        if (_high_band(power, y.size, alpha=.002)
                or _tone_projection(whitened, samples, frequency, trials, grid_step, alpha=.006)):
            return
    raise ValueError("waveform_harmonics: no measurable tone above the 1% threshold for the wandering background models; "
                     "capture more periods or independently measure the baseline")


def waveform_harmonics(signal, *, rate: float, harmonic_count: int = 5, fundamental_hz: float | None = None):
    """Fit sampled harmonics and distortion for fractional periods. / 非整数周期の高調波とひずみを測る。

    Pass a finite uniformly sampled signal and its rate in Hz. First
    screen for tone presence with a familywise 1% false-alarm bound
    under independent Gaussian noise. Check for the same line against
    circular Gaussian 1/f and Gaussian random-walk backgrounds. By default
    a Hann-windowed FFT locates the strongest tone, refined by a continuous
    frequency fit to DC and sinusoids on the unwindowed samples. Near a band
    edge or a fold, check a wider residual search for competing minima.
    Comparable fits at distinct bases cause refusal. Supply
    fundamental_hz when the strongest tone is not the fundamental or the
    record is shorter than one period. A short record still needs a
    well-conditioned fit. Returns peak amplitudes and each order's nominal
    and folded frequency. Aliased orders above Nyquist are flagged. Only
    sampled components are identifiable. Frequencies colliding at a folded
    frequency, DC or Nyquist have null amplitudes. Attribution-dependent
    metrics are null where the fitted orders cannot be separated.

    THD is resolved harmonic RMS over fundamental RMS, including modeled
    folded harmonics. SNR uses the residual RMS after removing DC and all
    fitted sinusoids. SINAD uses harmonic power plus residual power.
    ENOB is sine-referred (SINAD_dB - 1.7609) / 6.0206. DC is excluded.
    A fundamental indistinguishable from residual noise or numerical
    roundoff raises ValueError. Infinite ratios are returned as null.
    The frequency and fundamental amplitude have approximate joint 95%
    bounds for a stationary harmonic with white or approximately AR(1)
    Gaussian residuals. Other amplitude bounds are pointwise. The
    intervals use the residual degrees of freedom and measured lag-one
    correlation. Resolved ADC quantization can add uncertainty for
    undithered data. Near Nyquist the bounds include numerical phase
    error and can reach the sampling boundary. They are conditional on
    the supplied sample rate, which does not measure clock error.
    Remove baseline slope before fitting. Baseline slope, amplitude
    flutter of 2% or more, and 1/f noise can widen or invalidate the
    intervals. Strong structure beyond ADC quantization, residual colour
    and higher integer orders can make the stationary fit unresolved.
    Resolved phase flutter is reported as changing frequency.
    The check can miss weak interference, slow chirps, close tones,
    transients and aliases.
    独立なガウス白色雑音で全体の誤報上限1%の基本波検定を行う。
    円環ガウス 1/f 雑音とガウス・ランダムウォークに対しても線成分を検査する。
    最大の線を窓付き FFT で探索し、未窓掛けの標本への当てはめで周波数と振幅を求める。
    最大線が基本波でない場合や短い記録では基本波周波数を指定する。折り返し先、
    全高調波ひずみ、残差に対する SNR、ひずみ込みの SINAD と正弦波換算 ENOB を返す。
    帯域端や折り返しの近くでは探索域を広げ、同程度に適合する異なる基本波があれば拒否する。
    周波数と基本波振幅は、定常な白色または近似的な AR(1) 残差の下で同時95%の近似区間。
    残差の自由度、隣接相関、残る量子化誤差を区間に含める。時刻基準の誤差は別途評価する。
    ナイキスト付近の区間には位相の丸め誤差も含める。折り返し先が衝突する成分は識別できない。
    基線の傾きは先に除く。傾き、2%以上の振幅変動、1/f 雑音で区間が広がったり妥当性を失ったりする。
    量子化・整数次・残差相関で説明できない強い成分は定常モデルの範囲外。弱い妨害でも推定は偏りうる。
    位相の揺らぎを識別できた場合は周波数変動として返す。
    """
    from scipy.special import stdtrit

    from dsp import _require_finite

    op = "waveform_harmonics"
    rate = _positive(rate, "rate", op)
    count = require_int_param(harmonic_count, "harmonic_count", op, minimum=1)
    if np.ma.is_masked(signal):
        raise ValueError(f"{op}: signal must be unmasked")
    y = _require_finite(signal, op)
    if count > 64 or y.size < max(8, 2 * count + 4):
        raise ValueError(f"{op}: too few samples for the requested orders, or more than 64 orders")
    if rate <= np.finfo(float).tiny or rate > np.finfo(float).max / (2 * np.pi * count):
        raise ValueError(f"{op}: rate exceeds the supported numeric range")
    scale = float(np.max(np.abs(y)))
    if scale == 0 or np.ptp(y / scale) <= 16 * np.finfo(float).eps:
        raise ValueError(f"{op}: no measurable tone; capture a changing signal")
    samples = np.arange(y.size)
    y = y / scale
    code_radius = _code_step(y, float(np.ptp(y))) / 2
    estimate_frequency = fundamental_hz is None
    orders = np.arange(1, count + 1)

    def fit_error(f, fit_orders=orders):
        design, _, _ = _sinusoid_design(fit_orders, f / rate, samples)
        weights = np.linalg.lstsq(design, y, rcond=None)[0]
        residual = y - design @ weights
        return float(residual @ residual)

    def single_adc(f):
        if not code_radius:
            return False
        design, sin, cos = _sinusoid_design(orders[:1], f / rate, samples)
        weights = np.linalg.lstsq(design, y, rcond=None)[0]
        derivative = (2 * np.pi * samples) * (-sin[:, 0] * weights[1] + cos[:, 0] * weights[2])
        return _within_adc_cells(y - design @ weights, np.column_stack((design, derivative)), code_radius)

    if estimate_frequency:
        nfft = 4 * (1 << (y.size - 1).bit_length())
        mag = np.abs(np.fft.rfft((y - y.mean()) * np.hanning(y.size), n=nfft))
        step = rate / nfft
        peak = np.argmax(mag[1:]) + 1
        seed = peak * step
        width = rate / y.size
        _require_tone(y, samples, seed / rate, mag.size - 1, grid_step=1 / nfft)
        f = _frequency_search(fit_error, lambda hz: fit_error(hz, orders[:1]), seed, rate, y.size, step, count,
                              single_adc)
        if f < width - step * 1e-12:
            raise ValueError(f"{op}: specify fundamental_hz for a record shorter than a period")
    else:
        f = _positive(fundamental_hz, "fundamental_hz", op)
    if f >= rate / 2:
        raise ValueError(f"{op}: fundamental_hz must be below Nyquist")
    if not estimate_frequency:
        _require_tone(y, samples, f / rate, 1)
    folded, identifiable, nyquist, leaders = _fit_orders(f, rate, orders)
    if leaders.size == 0 or leaders[0] != 0:
        raise ValueError(f"{op}: no resolved fundamental")
    design, sin, cos = _sinusoid_design(orders[leaders], f / rate, samples)
    if np.any(nyquist):
        design = np.column_stack((design, (-1.0) ** np.arange(y.size)))
    weights, _, _, singular = np.linalg.lstsq(design, y, rcond=None)
    if singular[-1] <= 1e-5 * singular[0]:
        raise ValueError(f"{op}: unresolved tones or insufficient observation length; capture more periods")
    k = leaders.size
    c, s = weights[1:k + 1], weights[k + 1:2 * k + 1]
    amp = np.hypot(c, s)
    strongest_harmonic = np.max(amp[1:], initial=0.0)
    if (estimate_frequency and strongest_harmonic > amp[0]
            and (abs(f - seed) > width or strongest_harmonic > 2 * amp[0])):
        raise ValueError("waveform_harmonics: dominant tone may be a higher order; supply fundamental_hz")
    residual = y - design @ weights
    rho = _lag1(residual)
    # Residual fitting consumes degrees of freedom and slightly attenuates measured correlation.
    # 残差の当てはめは自由度を消費し、測定される相関を少し弱める。
    colour = rho if abs(rho) > 2 / math.sqrt(y.size) else 0.
    jacobian = design
    if estimate_frequency:
        derivative = (2 * np.pi * samples) * ((-sin * c + cos * s) @ orders[leaders])
        jacobian = np.column_stack((design, derivative))
    phase_direction = -sin[:, 0] * c[0] + cos[:, 0] * s[0]
    issue = _stationary_issue(residual, design, f, rate, orders, samples, amp[0], phase_direction, colour)
    if issue and not _within_adc_cells(residual, jacobian, code_radius):
        raise ValueError(f"{op}: {issue}")
    u, singular, vectors = np.linalg.svd(jacobian, full_matrices=False)
    if singular[-1] <= 1e-10 * singular[0]:
        raise ValueError(f"{op}: fundamental frequency is not identifiable; capture more periods or supply fundamental_hz")
    freedom = y.size - jacobian.shape[1]
    noise_power = float((residual @ residual) / freedom)
    # Project a numerical phase-error floor through the design's conditioning. / 位相丸めの下限を設計行列の条件数で伝播する。
    phase_error = 8 * np.finfo(float).eps * (2 * np.pi * f / rate) * samples[-1] * count
    numerical_floor = phase_error * np.sqrt(y.size) / singular[-1]
    if amp[0] <= max(numerical_floor, math.sqrt(32 * noise_power / y.size)):
        raise ValueError(f"{op}: no measurable fundamental; capture a longer record of the tone")
    interval_power = noise_power
    if rate / 2 - f < rate / y.size:
        # Bound coherent roundoff as a perturbation of the whole record. / 相関する丸め誤差を記録全体の摂動として見込む。
        model_roundoff = phase_error * np.sqrt(y.size) * max(1.0, np.linalg.norm(weights, ord=1))
        interval_power += model_roundoff ** 2
    # An undithered ADC may have coherent, bounded error across the fitted tone.
    # ディザなしの ADC では量子化誤差が当てはめ成分と相関しうる。
    if 2 * code_radius < math.sqrt(noise_power):
        code_radius = 0.
    covariance, quantization = _harmonic_covariance(u, singular, vectors, noise_power, interval_power, colour, code_radius)
    df = 0.0
    if estimate_frequency:
        # Allocate the error probability to frequency and fundamental amplitude.
        # 誤差確率を周波数と基本波振幅に配分する。
        df = max(float(stdtrit(freedom, .9875)) * np.sqrt(covariance[-1, -1]) * rate,
                 step * 1e-12, 16 * np.spacing(f))
        if quantization is not None:
            df += np.sum(np.abs(quantization[:, -1])) * rate
    # Use the coefficient ellipse to bound a norm, including zero amplitude. / ゼロ振幅も含め係数楕円でノルムを囲む。
    amps = {}
    for i, index in enumerate(leaders):
        if identifiable[index]:
            cols = [i + 1, i + 1 + k]
            var = np.linalg.eigvalsh(covariance[np.ix_(cols, cols)])[-1]
            # The finite-sample two-coefficient F radius reduces to the chi-square radius at large n.
            # 有限標本の二係数 F 半径は標本が多いとカイ二乗半径に近づく。
            tail = .025 if estimate_frequency and index == 0 else .05
            error = math.sqrt(freedom * math.expm1(-2 * math.log(tail) / freedom) * var)
            if quantization is not None:
                error += np.sum(np.linalg.norm(quantization[:, cols], axis=1))
            amps[index] = _estimate(amp[i] * scale, error * scale)
            amps[index]["lower"] = max(0.0, amps[index]["lower"])
    fundamental_power = amp[0] ** 2 / 2
    harmonic_power = float(amp[1:] @ amp[1:] / 2)
    resolved = bool(np.all(identifiable))

    def db_ratio(power):
        return 10 * math.log10(fundamental_power / power) if resolved and power > 0 else None

    sinad = db_ratio(noise_power + harmonic_power)
    frequency = _estimate(f, df)
    reason = ("The fit interval reaches Nyquist at this sample rate." if f + df >= rate / 2 else
              "Residual correlation widens the fit intervals." if colour else
              "ADC quantization can move the fitted tone within the interval." if code_radius else
              "Residual noise and the observation length set the fit interval widths.")
    return dict(fundamental=frequency, reason=reason, residual_lag1_correlation=rho,
                harmonics=[dict(order=int(i + 1), frequency_hz=float((i + 1) * f), folded_hz=float(hz),
                                above_nyquist=bool((i + 1) * f > rate / 2), amplitude=amps.get(i))
                           for i, hz in enumerate(folded)],
                dc=float(weights[0] * scale), noise_rms=math.sqrt(noise_power) * scale,
                thd=math.sqrt(harmonic_power / fundamental_power) if resolved else None,
                snr_db=db_ratio(noise_power), sinad_db=sinad,
                enob=(sinad - 1.7609) / 6.0206 if sinad is not None else None)
