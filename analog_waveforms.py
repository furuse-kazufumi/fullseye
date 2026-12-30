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
_EDGE_HEIGHT_GUIDANCE = ("Clipping outside the ADC range gives the recorded plateau height. "
                         "Pass the rail voltages as clip_limits.")
_EDGE_PERIOD_GUIDANCE = "Period measurement needs at least 8 samples per period and 3 flat samples at each level."
_EDGE_WIDTH_GUIDANCE = ("The edges take at least half the pulse width. The width and duty point estimates can "
                        "be off by more than 5%. Use their intervals to decide.")


def _edge_cautions(long_edges=False):
    """Return acquisition and interpretation notes. / 取得と解釈の注意事項を返す。"""
    cautions = dict(height=msg(_EDGE_HEIGHT_GUIDANCE), period=msg(_EDGE_PERIOD_GUIDANCE))
    if long_edges:
        cautions["width_and_duty"] = msg(_EDGE_WIDTH_GUIDANCE)
    return cautions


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
                 reason=None if agreement else "The observed edges disagree beyond their timing uncertainties.")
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


def _code_step(y, swing):
    """Detect a shared lattice in several ADC codes. / 複数の ADC コードに共通する刻みを検出する。"""
    if y.size > 4096:
        probe = np.unique(y[::y.size // 4096])
        if np.any(np.diff(probe) < swing / 65536):
            return 0.0
    values = np.unique(y)
    if not 4 <= values.size:
        return 0.0
    offsets = values - values[0]
    smallest = np.min(np.diff(values))
    rounding = 8 * np.finfo(float).eps * np.max(np.abs(values))
    if not np.isfinite(offsets[-1]) or smallest < swing / 65536:
        return 0.0
    divisors = np.arange(1, int(min(128, 65536 * (smallest / swing))) + 1)
    steps = offsets[-1] / np.rint(offsets[-1] / smallest * divisors)
    probe = offsets[[1, values.size // 2, -2], None]
    possible = np.all(np.abs(probe - np.rint(probe / steps) * steps) <= rounding, axis=0)
    for step in steps[possible & (steps > rounding)]:
        if np.all(np.abs(offsets - np.rint(offsets / step) * step) <= rounding):
            return step
    return 0.0


def _plateau_anchors(z, middle=None):
    """Bracket transitions by runs at each end of the swing. / 振幅の両端で連続する標本から遷移を挟む。"""
    confirmed = np.zeros(z.size, dtype=bool)
    masks = [z < .23, z > .66]
    if middle is not None:
        level, selected = middle
        masks = [z < min(.23, .6 * level), selected, z > max(.66, level + .4 * (1 - level))]
    states = np.zeros(z.size, dtype=int)
    for state, mask in enumerate(masks):
        runs = mask[:-2] & mask[1:-1] & mask[2:]
        selected = np.r_[runs, False, False] | np.r_[False, runs, False] | np.r_[False, False, runs]
        states[selected] = state
        confirmed |= selected
    anchors = np.flatnonzero(confirmed)
    states = states[anchors]
    changes = np.flatnonzero(states[:-1] != states[1:])
    return anchors, states, changes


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


def _unresolved_cycle(period, *, sampling=None):
    """Keep the repeat spacing when several shapes fit. / 複数の形状が適合するとき反復間隔を残す。"""
    reason = "Several shapes fit these samples. Increase the sample rate to resolve the plateau levels and edges."
    fields = ("low", "high", "rise_time", "fall_time", "width", "duty", *_PROVISIONAL)
    diagnostics = {}
    if sampling is not None:
        samples, step = map(float, sampling)
        minimum_rate = (_MIN_PERIOD_SAMPLES / samples) / step
        if not math.isfinite(minimum_rate):
            raise ValueError("waveform_edges: the required sample rate exceeds the supported numeric range")
        reason = (f"Observed about {samples:.5g} samples per period. "
                  f"Capture at least {_MIN_PERIOD_SAMPLES} samples per period at about {minimum_rate:.5g} Hz or higher.")
        fields += ("period", "frequency")
        diagnostics = dict(samples_per_period=float(samples), minimum_sample_rate_hz=float(minimum_rate))
    else:
        diagnostics["period"] = period
    return dict(shape="unresolved periodic waveform", reason=reason, transitions=0,
                levels=[], edges=[], plateau_noise={}, repeatability={}, provisional=list(_PROVISIONAL),
                cautions=_edge_cautions(),
                unavailable={name: reason for name in fields}, **dict.fromkeys(fields), **diagnostics)


def _undecided_edges(*counts):
    """Withhold timings when competing counts fit. / 遷移数が決まらないときは時間量を保留する。"""
    reason = "Several transition counts fit the sampled dwells. Capture more samples across each level."
    fields = ("low", "high", "rise_time", "fall_time", "width", "period", "duty", *_PROVISIONAL)
    return dict(shape="undecided", status="undecided", reason=reason, transitions=None, candidates=sorted(set(counts)),
                levels=[], edges=[], plateau_noise={}, repeatability={}, provisional=list(_PROVISIONAL),
                cautions=_edge_cautions(), unavailable=dict.fromkeys((*fields, "transitions"), reason),
                **dict.fromkeys(fields))


def _ramp(t, z, start, end, noise, code):
    """Fit a locally linear ramp clipped at its two plateau levels. / 両台地で区切った局所直線ランプを当てはめる。"""
    stop = end + 1
    time = t[start:stop] - t[start]
    y = z[start:stop]
    duration = time[-1] / .6
    midpoint = time[-1] / 2
    for _ in range(5):
        # Select samples predicted to be inside the ramp, independent of their measured values.
        # 観測値によらずモデル上でランプ内にある標本を選ぶ。
        inside = np.abs(time - midpoint) < duration * .5
        x, v = time[inside], y[inside]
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
        model = (time - midpoint) * slope + .5
        if np.array_equal(inside, (model > 0) & (model < 1)):
            break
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


def _middle_dwells(z, noise):
    """Look for a quiet shelf between two steeper shoulders. / 二つの急な遷移の間にある中間台地を探す。"""
    from scipy.signal import find_peaks

    size = z.size
    middle = np.zeros(size, dtype=bool)
    total = np.r_[0., z.cumsum()]
    for w in (3, 6, 12):
        if size < 4 * w:
            break
        means = (total[w:] - total[:-w]) / w
        shift = means[w:] - means[:-w]
        strength = np.abs(shift)
        threshold = max(.105, 4.4 * noise * math.sqrt(2 / w))
        peaks = find_peaks(strength, height=threshold, distance=w)[0]
        if peaks.size < 2:
            continue
        i, j = peaks[:-1], peaks[1:]
        length = j - i
        first, last = i + w, j + w
        level = (total[last] - total[first]) / length
        before, after = means[i], means[j + w]
        shoulder = np.minimum(np.abs(level - before), np.abs(after - level))
        half = length // 2
        slope = np.abs((total[first + half] - total[first]) - (total[last] - total[last - half]))
        eligible = ((length >= max(8 if noise > .025 else 4, w)) & (length <= size // 2)
                    & (level > max(.15, 2.75 * noise)) & (level < 1 - max(.14, 2.75 * noise))
                    & (shoulder >= threshold)
                    & (((before - level) * (after - level) <= 0) | ((length >= 7) & (shoulder >= .25)))
                    & (slope <= np.maximum(.018 * half, 2.8 * noise * np.sqrt(2 * half))))
        for a, b, centre, contrast in zip(first[eligible], last[eligible], level[eligible], shoulder[eligible],
                                             strict=True):
            section = z[a:b]
            if section.std() > max(.016, 1.45 * noise, .20 * contrast):
                continue
            within = np.abs(section - centre) <= max(.05, 2.8 * noise)
            if np.count_nonzero(within) >= .75 * section.size:
                kept = np.flatnonzero(within)
                middle[a + kept[0]:a + kept[-1] + 1] = True
    return middle


def _single_edge_section(z, low, high, noise):
    """Check a clipped linear or smooth edge between known dwells. / 既知の台地間で直線または滑らかな遷移を検査する。"""
    swing = high - low
    if z.size < 5:
        return abs(swing) > 0
    if not swing:
        return False
    raw = (z - low) / swing
    sigma = noise / abs(swing)
    if raw.min() < -.28 - 3 * sigma or raw.max() > 1.28 + 3 * sigma:
        return False
    clock = np.arange(raw.size)
    fit_values = raw
    if sigma > .003 and raw.size >= 9:
        from scipy.ndimage import uniform_filter1d

        fit_values = uniform_filter1d(raw, 5)
    interior = (fit_values > .12) & (fit_values < .88)
    if np.count_nonzero(interior) < 3:
        return np.max(np.diff(np.clip(raw, 0., 1.))) > .45
    time, values = clock[interior], fit_values[interior]
    centre = time.mean()
    dx = time - centre
    sxx = dx @ dx
    for model_kind, phase in enumerate((values, np.arccos(1 - 2 * values) / np.pi, -np.log1p(-values))):
        slope = (dx @ phase) / sxx
        if slope <= 0:
            continue
        prediction = (clock - centre) * slope + phase.mean()
        for refine in (False, True):
            if refine:
                if model_kind == 2 or sigma <= .003:
                    break
                # Refit on the predicted interior so noise cannot select the samples.
                # 雑音で標本が選別されないよう、予測した遷移内部で再推定する。
                inside = (prediction > .13) & (prediction < .87)
                if np.count_nonzero(inside) < 4:
                    break
                centre_of_fit = clock[inside].mean()
                axis = clock[inside] - centre_of_fit
                target = raw[inside]
                if model_kind == 1:
                    target = np.arccos(np.clip(1 - 2 * target, -1., 1.)) / np.pi
                fitted_slope = axis @ target / (axis @ axis)
                if fitted_slope <= 0:
                    break
                prediction = (clock - centre_of_fit) * fitted_slope + target.mean()
            phase = np.maximum(0., prediction)
            if model_kind == 2:
                model = -np.expm1(-phase)
            else:
                phase = np.minimum(phase, 1.)
                model = (1 - np.cos(np.pi * phase)) / 2 if model_kind == 1 else phase
            residual = raw - model
            end = np.searchsorted(prediction, 1.) if model_kind < 2 else raw.size
            # After the ramp, a return to the plateau may include bounded ringing.
            # ランプ後に台地へ戻るまで、有界のリンギングを許す。
            if np.max(np.abs(residual[end:]), initial=0.) < .22 + 3 * sigma:
                residual = residual[:end + 2]
            total = np.r_[0., residual.cumsum()]
            if all(np.max(np.abs(total[w:] - total[:-w]), initial=0.) <= max(.008 * w, 4 * sigma * math.sqrt(w))
                   for w in (3, 5, 9, 16)):
                return True
    return False


def _ordered_dwells(z, noise):
    """Find stable windows in time order, and flag unresolved shelves. / 時系列順の安定窓を求め、未解像の台地を示す。"""
    size = z.size
    if size < 15:
        return [], 0
    total = np.r_[0., z.cumsum()]
    squares = np.r_[0., (z * z).cumsum()]
    gap = max(6.5 * noise, .055)
    windows = []
    for width in (3, 5, 8, 12, 15, 18, 27, 40, 60, 90, 135, 200, 300):
        if width > size:
            break
        means = (total[width:] - total[:-width]) / width
        variance = (squares[width:] - squares[:-width] - width * means ** 2) / (width - 1)
        part = max(1, width // 3)
        split = size - width + 1
        drift = (total[width:] - total[width-part:size-part+1] - total[part:split+part] + total[:split]) / part
        spread = max(1.65 * noise, .004)
        flat = (variance <= spread ** 2) & (np.abs(drift) <= max(.006, 2.25 * noise * math.sqrt(2 / part)))
        windows.append((width, means, variance, flat))
    pending = [(0, size, None, None)]
    chosen = []
    unresolved = 0
    while pending:
        start, stop, left, right = pending.pop()
        between = left is not None and right is not None
        simple = None
        for width, means, variance, flat in reversed(windows):
            end = stop - width + 1
            if end <= start:
                continue
            values = means[start:end]
            eligible = flat[start:end].copy()
            if left is not None:
                eligible &= np.abs(values - left) >= gap
            if right is not None:
                eligible &= np.abs(values - right) >= gap
            if not eligible.any():
                continue
            if between:
                if simple is None:
                    simple = _single_edge_section(z[start:stop], left, right, noise)
                if simple:
                    if width < 12:
                        break
                    # A well-supported constant can outweigh an approximate ramp fit.
                    # 十分に支持された平坦区間は近似的な遷移モデルより優先する。
                    eligible &= variance[start:end] <= max(.002, 1.12 * noise) ** 2
                    part = width // 3
                    leading = total[start+part:end+part] - total[start:end]
                    trailing = total[start+width:end+width] - total[start+width-part:end+width-part]
                    eligible &= np.abs(trailing - leading) <= max(.003 * part, 1.3 * noise * math.sqrt(2 * part))
                    if not eligible.any():
                        continue
                # Test a short dwell against the samples immediately outside it.
                # 短い台地をその直前直後の標本と比較する。
                if width < 15:
                    indices = np.arange(start, end)
                    before = np.maximum(0, indices - 3)
                    after = np.minimum(size, indices + width + 3)
                    low = (total[indices] - total[before]) / np.maximum(1, indices - before)
                    high = (total[after] - total[indices + width]) / np.maximum(1, after - indices - width)
                    shoulder = np.minimum(np.abs(values - low), np.abs(values - high))
                    threshold = max((7 if width == 5 else 4.2) * noise, .035)
                    strong = (indices > 0) & (indices + width < size) & (shoulder > threshold)
                    if width >= 12:
                        before = np.maximum(start, indices - width)
                        after = np.minimum(stop, indices + 2 * width)
                        leading = (total[indices] - total[before]) / np.maximum(1, indices - before)
                        trailing = (total[after] - total[indices + width]) / np.maximum(1, after - indices - width)
                        contrast = np.minimum(np.abs(values - leading), np.abs(values - trailing))
                        strong |= (indices > before) & (indices + width < after) & (contrast > max(.075, 4.2 * noise))
                    quiet = (noise <= .004) & (variance[start:end] <= .0015 ** 2)
                    eligible &= strong | quiet
                    if not eligible.any():
                        continue
            if width < 5:
                if noise <= .002 and between and abs(right - left) > gap:
                    interior = eligible & ((values - left) * (right - values) > 0)
                    unresolved += int(interior.any())
                break
            index = start + np.argmin(np.where(eligible, variance[start:end], np.inf))
            level = means[index]
            chosen.append((index, index + width, level))
            pending.extend(((start, index, left, level), (index + width, stop, level, right)))
            break
    return sorted(chosen), unresolved


def _sharp_dwells(z, noise):
    """Bracket compact level changes with five flat samples. / 急なレベル差を五つの平坦標本で挟む。"""
    from scipy.signal import find_peaks

    means = (z[:-2] + z[1:-1] + z[2:]) / 3
    shifts = means[3:] - means[:-3]
    peaks = find_peaks(np.abs(shifts), height=max(.055, 5.5 * noise), distance=5)[0] + 3
    if peaks.size < 2:
        return []
    dwells = []
    for start, stop in zip(np.r_[0, peaks], np.r_[peaks, z.size], strict=True):
        if stop - start < 5:
            return []
        windows = np.lib.stride_tricks.sliding_window_view(z[start:stop], 5)
        spread = np.ptp(windows, axis=1)
        pick = np.argmin(spread)
        if spread[pick] > max(5.6 * noise, .018):
            return []
        level = windows[pick].mean()
        if stop - start > 14:
            center = start + pick
            # Pool samples inside the same local band. / 同じ局所レベル帯にある標本をまとめる。
            near = np.abs(z[start:stop] - level) <= max(2.8 * noise, .013)
            first = np.flatnonzero(~near[:pick])
            last = np.flatnonzero(~near[pick+5:])
            start = start + first[-1] + 1 if first.size else start
            stop = center + 5 + last[0] if last.size else stop
            dwells.append((start, stop, z[start:stop].mean()))
        else:
            dwells.append((start + pick, start + pick + 5, level))
    steps = np.diff([level for _, _, level in dwells])
    if np.any(np.abs(steps) < max(6.5 * noise, .045)):
        return []
    return dwells if np.all(shifts[peaks - 3] / steps >= .53) else []


def _needs_dwell_search(z, anchors, states, changes, noise):
    """Screen for a missed shelf or sparse excursion. / 見落とした台地や短い逸脱の可能性を検査する。"""
    if not changes.size:
        return True
    if _moving_end(z, noise) or _moving_end(z[::-1], noise):
        return False
    direction = np.diff(np.r_[states[0], states[changes + 1]]) > 0
    if np.any(direction[:-1] != direction[1:]):
        if np.count_nonzero(np.diff(direction)) > 1:
            return False
        if changes.size > 2:
            return True
        sums = z[:-4] + z[1:-3] + z[2:-2] + z[3:-1] + z[4:]
        return np.max(sums) > 5.8 + 6 * noise or np.min(sums) < -.8 - 6 * noise
    if changes.size > 1:
        return True
    left, right = anchors[changes[0]:changes[0] + 2]
    section = z[left:right + 1]
    # A short gap between extreme anchors cannot contain a separated shelf.
    # 両端のアンカーの間が短ければ、独立した中間台地は入らない。
    if section.size < 5:
        return np.max(z) > 1.16 + 2.5 * noise or np.min(z) < -.16 - 2.5 * noise
    if noise >= .015 and left >= 20 and z.size - right >= 20:
        width = min(left, z.size - right - 1, 40)
        low, high = z[left-width:left].mean(), z[right+1:right+width+1].mean()
        if _single_edge_section(z[left-width:right+width+1], low, high, noise):
            return False
    return True


def _dwell_brackets(z, dwells, noise):
    """Convert stable cores to state IDs and crossing brackets. / 安定した台地の中心から状態と交点の範囲を求める。"""
    left, right = [], []
    levels = np.array([level for _, _, level in dwells])
    order = np.argsort(levels, kind="stable")
    states = np.empty(order.size, dtype=int)
    threshold = max(.035, 3 * noise) if noise else 32 * np.finfo(float).eps
    states[order] = np.r_[0, (np.diff(levels[order]) > threshold).cumsum()]
    for (_, stop, before), (start, _, after) in zip(dwells[:-1], dwells[1:], strict=True):
        segment = (z[stop-1:start+1] - before) / (after - before)
        midpoint = np.flatnonzero(segment >= .5)
        middle = midpoint[0] if midpoint.size else segment.size - 1
        a = np.flatnonzero(segment[:middle] <= .18)
        b = np.flatnonzero(segment[middle:] >= .82)
        left.append(stop - 1 + (a[-1] if a.size else 0))
        right.append(stop - 1 + (middle + b[0] if b.size else segment.size - 1))
    return np.asarray(left), np.asarray(right), states


def _middle_follows_edges(z, guide, middle, noise):
    """Check whether the proposed shelves fit continuous edges. / 台地の候補が連続した遷移で説明できるか調べる。"""
    anchors, _, changes = _plateau_anchors(guide)
    if not changes.size:
        return False
    left, right = anchors[changes], anchors[changes + 1]
    starts, stops = np.r_[0, right], np.r_[left + 1, z.size]
    explained = np.zeros(z.size, dtype=bool)
    for i, (a, b) in enumerate(zip(left, right, strict=True)):
        if b - a < 6:
            continue
        pad = b - a
        lo = max(starts[i], a - pad)
        hi = min(stops[i + 1], b + pad + 1)
        if not middle[lo:hi].any():
            continue
        low = np.median(z[_dwell_indices(starts[i], stops[i])])
        high = np.median(z[_dwell_indices(starts[i + 1], stops[i + 1])])
        if abs(high - low) > .5 and _single_edge_section(z[lo:hi], low, high, noise):
            explained[lo:hi] = True
    return bool(explained[middle].all())


def _slow_ramps_explain_middle(z, guide, middle, noise):
    """Test whether slow ramps explain the middle samples. / 中間の標本を緩やかな遷移で説明できるか検査する。"""
    anchors, _, changes = _plateau_anchors(guide)
    if changes.size != 1 and changes.size < 4:
        return False
    left, right = anchors[changes], anchors[changes + 1]
    # Average only for the shape test. Crossings and uncertainty use the raw record.
    # 平均は形状判定だけに使う。交点と不確かさには元の標本を用いる。
    averaged = np.lib.stride_tricks.sliding_window_view(z, 4).mean(axis=1)
    clock = np.arange(averaged.size) + 1.5
    starts, stops = np.r_[0, right], np.r_[left + 1, z.size]
    levels = [np.median(z[_dwell_indices(a, b)]) for a, b in zip(starts, stops, strict=True)]
    if changes.size == 1:
        return _lone_ramp_explains_middle(clock, averaged, left[0], right[0], levels, middle, noise)
    found = False
    previous = 0
    for i, (a, b) in enumerate(zip(left, right, strict=True)):
        if middle[previous:a].any():
            return False
        previous = b + 1
        if not middle[a:b + 1].any():
            continue
        swing = levels[i + 1] - levels[i]
        if abs(swing) < .5 or b - a < 8:
            return False
        pad = (b - a) // 2
        start = max(starts[i], a - pad)
        stop = min(stops[i + 1] - 3, b + pad + 1)
        ramp = (averaged[start:stop] - levels[i]) / swing
        fit = _ramp(clock[start:stop], ramp, 0, ramp.size - 1, .55 * noise / abs(swing), 0.)
        if fit is None or fit[2] < 23:
            return False
        found = True
    return found and not middle[previous:].any()


def _lone_ramp_explains_middle(clock, averaged, left, right, levels, middle, noise):
    """Confirm a slow isolated edge on averaged samples. / 平均した標本で単独の緩やかな遷移を確認する。"""
    span = right - left
    swing = levels[1] - levels[0]
    if span < 12 or abs(swing) < .5:
        return False
    start = max(0, left - span)
    stop = min(averaged.size, right + span + 1)
    time = clock[start:stop]
    ramp = (averaged[start:stop] - levels[0]) / swing
    relative_noise = noise / abs(swing)
    fit = _ramp(time, ramp, 0, ramp.size - 1, .65 * relative_noise, 0.)
    if fit is None or fit[2] < 23:
        return False
    centre, level, duration, _, _ = fit
    midpoint = centre + (.5 - level) * duration
    if np.any(np.abs(np.flatnonzero(middle) - midpoint) >= .43 * duration):
        return False
    # Preserve a shelf that produces a sustained drop in slope within the ramp.
    # ランプ内部で勾配が持続的に低下する場合は中間台地を残す。
    residual = ramp - np.clip((time - midpoint) / duration + .5, 0., 1.)
    for width in (4, 6, 8, 10):
        means = np.lib.stride_tricks.sliding_window_view(residual, width).mean(axis=1)
        change = means[:-width] - means[width:]
        inside = np.abs(time[:change.size] + width - .5 - midpoint) <= .28 * duration
        if change[inside].max(initial=0.) > 4 * relative_noise / math.sqrt(width):
            return False
    return True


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
        width = max(7, values.size // 6)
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


def _edge_crossings(t, z, start, end, left, right, dwell_start, dwell_stop, noise, rho, level_error, adc):
    """Estimate edge crossings and preserve unresolved shape or precursor uncertainty. / 交点を推定し形状や先行波の不確かさを残す。"""
    from scipy.ndimage import gaussian_filter1d
    from scipy.optimize import isotonic_regression

    inflated = noise * math.sqrt((1 + rho) / (1 - rho))
    ramp = _ramp(t, z, start, end, noise, adc) if right - left >= 3 and noise < .12 else None
    if ramp is not None and noise < .02:
        centre, mean, duration, count, sxx = ramp
        width = t[end] - t[start]
        if count >= 3 and duration >= .35 * width:
            enter, mid, exit_ = (centre + (q - mean) * duration for q in (.1, .5, .9))
            previous = np.searchsorted(t, enter - duration * .12)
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
        smoothed = gaussian_filter1d(section, sigma)
        narrow = gaussian_filter1d(section, max(.4, sigma * .65))
    else:
        smoothed = narrow = section
    if noise > .015:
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
    before = np.searchsorted(t, crossings[0].value)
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
        entry = np.flatnonzero(deviation <= .45 * band)
        turns = (deviation[1:-1] >= deviation[:-2]) & (deviation[1:-1] > deviation[2:])
        if entry.size and np.max(deviation[1:-1][turns & (np.arange(1, avg.size - 1) > entry[0])],
                                 initial=0.) < .6 * band:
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
    from scipy.ndimage import gaussian_filter1d
    from scipy.optimize import least_squares
    from scipy.signal import find_peaks

    if stop - start < 12:
        return None
    section = z[start:stop] - 1
    if section.max() < max(.7 * band, 3.2 * noise) or section.min() > -max(.015, 2 * noise):
        return None
    steps = np.diff(t[start:stop])
    dt = np.median(steps)
    if steps.max() > 1.5 * dt:
        return None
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


def waveform_edges(pairs, *, settling_fraction: float = 0.05,
                   clip_limits: tuple[float, float] | None = None):
    """Measure two-state pulse timing and levels. / 二状態パルスの時間量とレベルを測る。

    Pass increasing (seconds, level) pairs. First test for sustained states
    with window and frequency tests at a familywise 1% false-alarm bound
    under independent Gaussian noise. Additional screens test circular Gaussian 1/f noise,
    Gaussian random-walk increments, continuous drift, hum and isolated
    spikes. A failed scan names the background and reports an estimated
    threshold in input units for the most sensitive window. That threshold
    depends on dwell length and is not a guarantee of detection. Dwell-like
    interference or a wandering baseline can be indistinguishable from a
    true pulse in one record. Pulse period measurement needs at least eight
    samples per repeat and at least three flat samples at each level.
    A shorter apparent repeat reports samples_per_period and
    minimum_sample_rate_hz as acquisition guidance, with period,
    frequency, width and duty unavailable. A sufficiently sampled repeat
    can retain its spacing when the state levels or edge shape are unresolved.

    A complete edge connects at least three samples at each plateau.
    Pool the interior samples of matching dwells and use adjacent noise
    correlation to determine effective sample counts in plateau_noise.
    Interpolate threshold crossings on a locally averaged waveform and
    convert level uncertainty to time using the local slope. Where a
    linear fit agrees, include the difference between the two estimates.
    Earlier ramp attempts can widen the bounds.

    Rise and fall span 10–90% and 90–10% of the swing. Width and period
    use the 50% rising-to-falling and rising-to-rising crossings. Duty
    is width over the enclosing period. If the combined rise and fall time
    takes at least half the width, the width and duty point values can be off
    by more than 5%. The cautions mapping flags those pulses. Decide using
    the intervals. Stable windows can resolve a middle plateau between
    same-direction edges. When competing edge counts fit sampled dwells,
    shape and status are "undecided", transitions is None and candidates
    gives the competing counts. Short dwells, noise and ringing can leave
    the count unresolved.
    Overshoot and undershoot are observed peak excess fractions of the
    swing. Settling spans the
    50% crossing to final entry into ± settling_fraction of the swing
    about the destination level. Peak and settling searches stop halfway
    to the next 50% crossing or at the end of the record. The settling
    bounds fit a damped oscillation where resolved and otherwise cover
    plausible sampled excursions over the observed dwell. The provisional
    list marks overshoot, undershoot and both settling measurements.
    Their intervals can be wide. Use them for inspection and keep them
    out of pass/fail decisions.

    Measurements contain value, lower and upper. Agreeing events are
    averaged. repeatability carries the individual events with their
    50% crossing times, their sample standard deviation (spread), and
    the standard error of the mean (standard_error). A disagreeing group
    has a null summary with its individual results retained. The shape
    names truncated pulses, unequal heights and multilevel waveforms.
    Read levels and edges for their individual plateau and transition
    estimates. For unequal heights, period is the spacing of consecutive
    pulses measured at their own midpoints. Multilevel stairs have no
    shared pulse width, period or duty. Noise,
    fit shape and quantization can widen the approximate bounds.
    ADC quantization enters the bounds when a code step can be resolved.
    A flat recorded level with unresolved resolution uses the smallest
    observed code gap as an upper bound on a shared ADC step.
    If the ADC flattens a waveform at a rail, the reported height uses the
    recorded plateau. Supply the rail voltages as clip_limits=(lower, upper)
    in level units. With rail information, clipped plateaus raise ValueError
    and clipped peaks are unavailable. Saturation cannot be inferred from an ordinary
    flat plateau without rail information. Absent or ambiguous states
    without detection evidence raise ValueError. The unavailable mapping explains missing
    observations. Gaps and unobserved narrow peaks limit the method.
    If timestamps are too coarse, subtract the start tick in integer
    device ticks and convert elapsed ticks to seconds.

    入力は増加する時刻（秒）とレベル。窓と周波数の検定を行い、独立なガウス白色雑音で全体の誤報上限は1%。
    円環ガウス 1/f 雑音、ガウス増分のランダムウォーク、ドリフト、ハム、単発スパイクも検査する。
    不検出時は背景と最も感度の高い窓の入力単位での推定しきい値を返す。
    しきい値は滞留長に依存する。単一記録では基線変動とパルスが識別できないことがある。
    パルスの周期測定には1周期あたり最低8標本、両レベルの平坦部に各3標本以上が必要。
    短い反復では samples_per_period と minimum_sample_rate_hz を取得目安として返し、
    周期・周波数・幅・デューティは未取得とする。標本数が足りれば台地や遷移の形が未解像でも反復間隔を返せる。
    完全な遷移には両台地に連続する標本が最低三つずつ必要。
    共通レベルでは台地の内側の標本を集め、隣接雑音の相関で実効標本数を求める。
    局所平均の交点と勾配から時間の区間を求め、局所直線も適合する場合は推定値の差を含める。先行波も区間に含める。
    立上り・立下りは振幅の10–90%間、幅・周期は50%交点間、デューティは幅と周期の比。
    立上り時間と立下り時間の合計が幅の半分以上を占めると、幅・デューティの点推定値の誤差が5%を超えることがある。
    該当する場合は cautions に注意を示す。判定には区間を使う。
    同方向の遷移の間に安定窓があれば、中間台地を識別できる。短い台地、雑音、リンギングによって
    遷移数を決められない場合は shape と status が undecided、transitions が None となり、
    candidates に遷移数の候補を返す。
    行き過ぎは観測ピークの振幅比。整定は50%交点から最終進入までで、次の遷移との中点までを見る。
    整定区間は減衰振動が識別できるときは当てはめから、他の場合は観測滞留中の逸脱から求める。
    provisional は行き過ぎ、行き不足、立上りと立下りの整定時間を暫定値として示す。
    これらの区間は広くなることがあるため、確認用とし合否判定には使わない。
    一致する事象は平均し、repeatability に各事象とばらつき、平均の標準誤差を返す。不一致なら各事象を読む。
    途中で切れたパルス、高さの異なるパルス、多段波形は shape で示し、levels と edges で個別の推定を返す。
    高さが異なる場合の周期は各パルスの中点の間隔。多段波形に共通の幅・周期・デューティはない。
    雑音・形状・量子化は近似区間を広げる。平坦な台地で ADC 刻みが不明なら、観測した最小の値の差を刻みの上限とする。
    ADC の範囲外で波形が飽和した場合、高さには記録された平坦部を使う。ADC 飽和端の電圧を clip_limits で指定する。
    飽和した台地や識別できない状態は例外、欠けた観測量は unavailable で理由を返す。
    時刻の丸めが粗い場合は整数の機器ティックで経過時間を求めて秒に換算する。
    """
    t, y = _pairs(pairs, "waveform_edges")
    steps = _axis_steps(t, "waveform_edges")
    if _clock_is_coarse(t[0], t[-1], steps.min()):
        raise ValueError(f"waveform_edges: {_CLOCK_PRECISION_REASON}")
    band = _positive(settling_fraction, "settling_fraction", "waveform_edges")
    if band >= 0.5:
        raise ValueError("waveform_edges: settling_fraction must be less than one half")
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
    magnitude = np.max(np.abs(y))
    probe = y / magnitude if magnitude else y
    if np.ptp(probe) <= 16 * np.finfo(float).eps:
        raise ValueError("waveform_edges: no two plateau states: a constant record. "
                         "The lowest scan threshold is 0 in input units; capture a changing signal.")
    centred = probe - probe.mean()
    spike = np.max(centred ** 2) > .65 * (centred @ centred)
    sample_changes = np.count_nonzero(np.diff(probe))
    changes_only = sample_changes <= 2
    rough = np.median(np.abs(np.diff(probe, n=2))) / (math.sqrt(6) * .67449)
    origin, top = np.quantile(y, [.1, .9])
    qlow, qhigh = (origin / magnitude, top / magnitude) if magnitude else (0., 0.)
    trip = qhigh - qlow
    fast = _fast_repeat(t, probe, (qlow + qhigh) / 2)
    fast_background = _continuous_background(probe, rough) if fast is not None else None
    if fast is not None and fast_background is None and (clipped is None or not clipped.any()):
        return _unresolved_cycle(None, sampling=fast)

    def unresolved_cycle(cycle):
        period, lag = cycle
        sampling = fast
        if sampling is None and lag < _MIN_PERIOD_SAMPLES:
            sampling = lag, period["value"] / lag
        return _unresolved_cycle(period, sampling=sampling)

    low_band, high_band = np.abs(probe - qlow) <= .07 * trip, np.abs(probe - qhigh) <= .07 * trip
    clean = (trip > 35 * rough and np.count_nonzero(low_band | high_band) >= .89 * t.size
             and np.count_nonzero(np.diff(probe > (qlow + qhigh) / 2)) < t.size / 8)
    present, sensitivity = _scan_dwells(probe, 2, alpha=.006) if clean else (False, math.inf)
    if not present:
        present, sensitivity = _pulse_evidence(probe)
    cycle = None
    if not clean and not changes_only and not spike:
        white = present or _scan_dwells(probe, 2, alpha=.006)[0]
        if white:
            abrupt = present and _localized_change(probe)
            if _separated_dwells(probe, rough):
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
    if present and not changes_only and (sample_changes > max(8, t.size / 40)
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
        if not present and trip > 24 * rough and trip > 0:
            supported, _ = _ordered_dwells((probe - qlow) / trip, rough / trip)
            levels = np.asarray([level for _, _, level in supported])
            delta = np.diff(levels)
            present = levels.size >= 3 and (np.all(delta > 8 * rough / trip) or np.all(delta < -8 * rough / trip))
    background = fast_background
    if fast is None and present and not clean and not changes_only and not spike:
        background = _continuous_background(probe, rough)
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
    if scale == 0 or y.min() < origin - scale or y.max() > top + scale:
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
    middle = _middle_dwells(z, rough_noise)
    intermediate = None
    if middle.any():
        mid = np.median(z[middle])
        near = np.abs(guide - mid) <= min(.20, max(.045, 2.8 * rough_noise))
        intermediate = mid, middle & near
    anchors, states, changes = _plateau_anchors(guide, intermediate)
    if intermediate is not None and rough_noise >= .015 and np.unique(states).size == 3:
        selected = intermediate[1]
        support = np.count_nonzero(selected)
        first = anchors[changes[0]]
        last = anchors[changes[-1] + 1]
        truncated = (_moving_end(guide[max(0, last - 8):], rough_noise)
                     or _moving_end(guide[:first + 9][::-1], rough_noise))
        weak_shelf = (not truncated
                      and (support < 5 or _middle_follows_edges(z, guide, selected, rough_noise)))
        if weak_shelf or _slow_ramps_explain_middle(z, guide, selected, rough_noise):
            anchors, states, changes = _plateau_anchors(guide)
    ordered = []
    undecided = 0
    exact = []
    if not rough_noise and 1 < sample_changes < t.size // 5:
        ends = np.r_[np.flatnonzero(np.diff(z)) + 1, z.size]
        beginnings = np.r_[0, ends[:-1]]
        if np.all(ends - beginnings >= 5):
            exact = [(a, b, z[a]) for a, b in zip(beginnings, ends, strict=True)]
    if exact or (sample_changes > 1 and _needs_dwell_search(z, anchors, states, changes, rough_noise)):
        ordered = exact or _sharp_dwells(z, rough_noise)
        if not ordered:
            ordered, undecided = _ordered_dwells(z, rough_noise)
        sequence = np.sign(np.diff([level for _, _, level in ordered]))
        turn_count = np.count_nonzero(np.diff(sequence))
        measured_shelf = sequence.size >= 2 and turn_count == 0
        sparse = any(level < -.18 or level > 1.18 for _, _, level in ordered)
        endpoints = bool(ordered) and max(abs(z[:5].mean() - ordered[0][2]),
                                          abs(z[-5:].mean() - ordered[-1][2])) <= max(.075, 3 * rough_noise)
        returning = bool(ordered) and abs(ordered[0][2] - ordered[-1][2]) <= max(.075, 3 * rough_noise)
        merged = (sequence.size == 2 and turn_count == 1 and changes.size > 2 and intermediate is not None
                  and rough_noise >= .015
                  and all(_single_edge_section(z[b:c], level, next_level, rough_noise)
                          for (_, b, level), (c, _, next_level) in zip(ordered[:-1], ordered[1:], strict=True)))
        unsupported_middle = (sequence.size == 1 and changes.size > 1 and intermediate is not None
                              and rough_noise >= .015 and np.count_nonzero(intermediate[1]) < 8
                              and all(b - a >= 15 for a, b, _ in ordered))
        if (not endpoints or len(ordered) < 2 or turn_count > 1 or (turn_count and not returning)
                or (measured_shelf and sequence.size < changes.size)
                or (not measured_shelf and not sparse and not merged and not unsupported_middle
                    and sequence.size <= changes.size)):
            ordered = []
    if undecided and changes.size == 1 and len(ordered) <= 2 and clipped is None:
        return _undecided_edges(1, 1 + undecided)
    if not changes.size and not ordered:
        cycle = _short_cycle(t, z)
        if cycle is not None:
            return unresolved_cycle(cycle)
        raise ValueError("waveform_edges: no transition between sampled plateau states. Several shapes fit; "
                         "capture both levels of the full pulse.")
    if ordered:
        left, right, dwell_states = _dwell_brackets(guide, ordered, rough_noise)
        directions = np.diff([level for _, _, level in ordered]) > 0
    else:
        left, right = anchors[changes], anchors[changes + 1]
        directions = states[changes + 1] > states[changes]
        dwell_states = np.r_[states[0], states[changes + 1]]
    starts, stops = np.r_[0, right], np.r_[left + 1, t.size]
    state_ids = np.unique(dwell_states)
    code = _code_step(y, scale)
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
        raise ValueError("waveform_edges: the baseline changes without sustained plateau states. Remove baseline drift.")
    for state in state_ids:
        mask = (dwell_states == state) & retained
        if mask.any() and not _has_flat_dwell(z, starts[mask], stops[mask]):
            if cycle is None:
                cycle = _short_cycle(t, z)
            if cycle is not None:
                return unresolved_cycle(cycle)
            raise ValueError("waveform_edges: the signal changes continuously without two flat plateau states. "
                             "Capture both pulse dwells.")
    cores = ([_dwell_indices(a, b) for a, b, _ in ordered] if ordered else
             [_dwell_indices(a, b) for a, b in zip(starts, stops, strict=True)])
    levels = {}
    per_dwell = [None] * len(cores)
    varying = False
    for state in state_ids:
        members = np.flatnonzero((dwell_states == state) & retained)
        if not members.size:
            continue
        pool = _plateau_stats(z, np.concatenate([cores[i] for i in members]))
        levels[state] = pool
        if members.size >= 4:
            odd, even = (np.concatenate([cores[i] for i in members[j::2]]) for j in (0, 1))
            gap = abs(z[odd].mean() - z[even].mean())
            error = max(pool[1], rough_noise) * math.sqrt(1 / odd.size + 1 / even.size)
            if gap > max(.035, 4.5 * error):
                groups = [_plateau_stats(z, indices) for indices in (odd, even)]
                alternating = all(abs(z[cores[i]].mean() - groups[j % 2][0]) <= max(.045, 4 * error)
                                  for j, i in enumerate(members))
                if alternating:
                    varying = True
                    for j, i in enumerate(members):
                        per_dwell[i] = groups[j % 2]
                    continue
        for i in members:
            pooled_error = 4 * pool[1] / math.sqrt(pool[2]["effective_samples"])
            per_dwell[i] = pool
            approximate = z[cores[i]].mean()
            if abs(approximate - pool[0]) <= max(.018, pooled_error):
                continue
            local = _plateau_stats(z, cores[i])
            centre, noise, stats, _ = local
            local_error = 3.2 * noise / math.sqrt(stats["effective_samples"])
            if abs(centre - pool[0]) > max(.024, local_error + pooled_error, 2 * code / scale):
                varying = True
                per_dwell[i] = local
    if clipped is not None and any(clipped[v[3]].any() for v in levels.values()):
        raise ValueError("waveform_edges: an ADC rail clips a plateau; reacquire with a wider input range")
    if fast is not None:
        return _unresolved_cycle(None, sampling=fast)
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
            if len(ordered) >= 3:
                return _undecided_edges(0, len(ordered) - 1)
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

    bounds = {state: _estimate(origin + scale * item[0], level_error(item)) for state, item in levels.items()}
    errors = {}
    for item in per_dwell:
        if item is not None and id(item) not in errors:
            errors[id(item)] = level_error(item)
    dwell_errors = [errors.get(id(item), 0.) for item in per_dwell]
    multilevel = state_ids.size >= 3 and np.any(directions[:-1] == directions[1:])
    three_levels = multilevel and state_ids.size == 3
    varying |= state_ids.size == 3 and not three_levels
    shape = ", ".join(label for condition, label in (
        (cut_start or cut_end, "truncated pulse"),
        (varying, "alternating or unequal pulse heights"),
        (three_levels, "three-level waveform"),
        (multilevel and not three_levels, "multilevel waveform")) if condition) or "two-level pulse"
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
        if abs(swing) <= max(3 * rough_noise, 1e-12):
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
    count = sum(edge is not None for edge in edges) if ordered else complete
    if ordered and count != len(edges) and not (cut_start or cut_end):
        return _undecided_edges(count, len(edges))
    if not any(edge is not None for edge in edges) and not (cut_start or cut_end):
        cycle = _short_cycle(t, z)
        if cycle is not None:
            return unresolved_cycle(cycle)
        raise ValueError("waveform_edges: no complete crossings between plateau states. Several shapes fit; "
                         "capture the full transition.")
    names = ("rise_time", "fall_time", "width", "period", "duty", *_PROVISIONAL)
    metrics = {name: [] for name in names}
    unavailable = {}
    alternate_spacing = []
    long_edges = False
    if complete < len(edges):
        unavailable["edges"] = "Some thresholds lack a crossing bracket. Capture the full transition at a higher sample rate."
    observed_edges = []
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
        if not multilevel and rise and next_mid is not None and not directions[i + 1]:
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
        if (varying and not multilevel and not rise and next_mid is not None and directions[i + 1]
                and i + 2 < len(edges) and edges[i + 2] is not None and not directions[i + 2]):
            alternate_spacing.append((mid.value, _distance(edges[i + 2][1], mid)))
        if exit_ is None:
            continue
        noise, adc, common, swing = edge_data[i]
        end_of_dwell = (next_mid.value if next_mid is not None else t[left[i + 1]]
                        if i + 1 < len(edges) else None)
        stop_time = t[-1] if end_of_dwell is None else mid.value + (end_of_dwell - mid.value) / 2
        stop = min(stops[i + 1], np.searchsorted(t, stop_time, side="right")) if cut_end else (
            np.searchsorted(t, stop_time, side="right"))
        start = np.searchsorted(t, min(exit_.value, mid.value - mid.early), side="left")
        if start >= stop:
            continue
        settle_start = np.searchsorted(t, mid.value, side="left") - 1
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
        settling = _ring_settling(times, trace, max(start, np.searchsorted(times, exit_.value) - 1), stop,
                                  band, ringing_noise, band_error + adc / 2)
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
    if varying and results["period"][0] is None and alternate_spacing:
        alternate = _combine_events(alternate_spacing, math.inf)
        if alternate[0] is not None:
            results["period"] = alternate
    period = results["period"][0]
    if period is not None:
        step = float(np.median(steps))
        if period["upper"] / step < _MIN_PERIOD_SAMPLES:
            return _unresolved_cycle(None, sampling=(period["value"] / step, step))
    if multilevel:
        for name in ("width", "period", "duty"):
            unavailable[name] = f"The {'three-level' if three_levels else 'multilevel'} waveform has no common two-state pulse timing."
    for name, (estimate, stats) in results.items():
        if estimate is None and stats is None and name not in unavailable:
            unavailable[name] = ("The record ends before settling can be bounded. Capture a longer destination dwell."
                                 if name.endswith("settling_time") else
                                 "The required transitions are missing. Capture a complete pulse cycle.")
    for name in unavailable.keys() & results.keys():
        if results[name][1] is not None:
            results[name] = None, results[name][1]
    reason = (
        f"Detected {shape}; see the individual levels and transitions." if shape != "two-level pulse" else
        "Several shapes fit a lone transition, including a changing baseline. The values describe the sampled edge."
        if count == 1 else
        "Correlated plateau noise reduces the number of independent samples."
        if any(v[2]["lag1_correlation"] > .25 for v in levels.values()) else
        "Sample spacing, local slope and plateau noise set the measurement intervals."
    )
    low, high = bounds.get(state_ids[0]), bounds.get(state_ids[-1])
    if low is None or high is None:
        unavailable["levels"] = "The record ends during a transition. Capture the missing destination dwell."
    level_list = sorted(bounds.values(), key=lambda item: item["value"])
    if varying:
        ordered = sorted((v for v, keep in zip(per_dwell, retained, strict=True) if keep), key=lambda v: v[0])
        local_errors = np.asarray([v[1] / math.sqrt(v[2]["effective_samples"]) for v in ordered])
        splits = np.flatnonzero(np.diff([v[0] for v in ordered]) > np.maximum(
            .025, 3 * np.hypot(local_errors[:-1], local_errors[1:]))) + 1
        groups = np.split(np.arange(len(ordered)), splits)
        level_list = []
        for group in groups:
            combined = _plateau_stats(z, np.unique(np.concatenate([ordered[i][3] for i in group])))
            level_list.append(_estimate(origin + scale * combined[0], level_error(combined)))
        if low is not None:
            low = level_list[0]
        if high is not None:
            high = level_list[-1]
    return dict(low=low, high=high, transitions=count, reason=reason, shape=shape, levels=level_list,
                edges=observed_edges, unavailable=unavailable, provisional=list(_PROVISIONAL),
                cautions=_edge_cautions(long_edges),
                plateau_noise={label: levels[state][2] for label, state in
                               zip(("low", "high"), (state_ids[0], state_ids[-1]), strict=True) if state in levels},
                repeatability={name: stats for name, (_, stats) in results.items() if stats is not None},
                **{name: estimate for name, (estimate, _) in results.items()})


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
