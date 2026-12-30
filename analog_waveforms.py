# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Waveform timing and sine-fit measurements. / 波形の時間計測と正弦波当てはめ。"""

from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np

from analog_records import _CLOCK_PRECISION_REASON, _axis_steps, _bounded_minimum, _clock_is_coarse, _pairs, _positive
from backend_safe import require_int_param

__all__ = ["waveform_edges", "waveform_harmonics"]


def _estimate(value, error):
    if not all(math.isfinite(v) for v in (value, value - error, value + error)):
        raise ValueError("waveform measurement exceeds the supported numeric range")
    return dict(value=float(value), lower=float(value - error), upper=float(value + error))


def _summarize(items):
    if not items:
        return None
    return dict(zip(("value", "lower", "upper"), np.median(items, axis=0).tolist(), strict=True))


def _distance(later, earlier):
    return (later[0] - earlier[0], later[1] - earlier[2], later[2] - earlier[1])


def _cross(t, y, i, threshold, noise):
    """Interpolate a crossing and expand its sample bracket for noise. / 交点の標本区間を雑音分だけ広げる。"""
    dt = t[i + 1] - t[i]
    dy = y[i + 1] - y[i]
    when = t[i] + dt * ((threshold - y[i]) / dy)
    delta = dt * noise / abs(dy)
    return when, t[i] - delta, t[i + 1] + delta


def _levels(y):
    """Require two narrow, repeatedly sampled plateaus. / 二つの狭い安定領域を要求する。"""
    low, high = np.quantile(y, [0.1, 0.9])
    span = high - low
    if not np.isfinite(span) or span <= 0:
        raise ValueError("waveform_edges: no two clear states; record both levels of the pulse")
    states, noise = [], []
    for seed in (low, high):
        mask = np.abs(y - seed) <= 0.12 * span
        if mask.sum() < max(3, 0.08 * y.size) or not np.any(mask[:-2] & mask[1:-1] & mask[2:]):
            raise ValueError("waveform_edges: no well-sampled plateaus; capture longer dwells or sample faster")
        values = y[mask]
        centre = np.median(values)
        spread = 1.4826 * np.median(np.abs(values - centre))
        if spread > 0.018 * span:
            raise ValueError("waveform_edges: no two clear states above the plateau noise; reacquire with less noise")
        states.append(centre)
        noise.append(spread)
    return (*states, *noise)


def _code_step(y, swing):
    """Detect a shared lattice in several ADC codes. / 複数の ADC コードに共通する刻みを検出する。"""
    values = np.unique(y)
    if not 4 <= values.size <= 129:
        return 0.0
    offsets = values - values[0]
    smallest = np.min(np.diff(values))
    rounding = 8 * np.finfo(float).eps * np.max(np.abs(values))
    for divisor in range(1, int(min(128, 128 * (smallest / swing))) + 1):
        codes = np.rint(offsets / (smallest / divisor))
        step = offsets[-1] / codes[-1]
        if step > rounding and np.all(np.abs(offsets - codes * step) <= rounding):
            return step
    return 0.0


def _plateau_anchors(normalized, sigma):
    """Confirm sustained states and reject ambiguous dwell levels. / 持続する状態を確認し曖昧な台地を拒否する。"""
    high = normalized >= 0.5
    near_low = np.abs(normalized) <= 0.08
    near_high = np.abs(normalized - 1) <= 0.08
    if (3 * np.count_nonzero(near_low) < 2 * np.count_nonzero(~high)
            or 3 * np.count_nonzero(near_high) < 2 * np.count_nonzero(high)):
        raise ValueError("waveform_edges: too much of either state lies outside its plateau; record longer stable dwells")
    if normalized.size >= 4:
        windows = np.lib.stride_tricks.sliding_window_view(normalized, 4)
        middle = np.all((windows > 0.12) & (windows < 0.88), axis=1)
        if np.any(np.ptp(windows[middle], axis=1) <= max(0.005, 2 * sigma)):
            raise ValueError("waveform_edges: an intermediate plateau makes the states ambiguous; capture each transition separately")
    confirmed = np.zeros(normalized.size, dtype=bool)
    for mask in (near_low, near_high):
        centers = mask[:-2] & mask[1:-1] & mask[2:]
        confirmed[:-2] |= centers
        confirmed[1:-1] |= centers
        confirmed[2:] |= centers
    return np.flatnonzero(confirmed)


def waveform_edges(pairs, *, settling_fraction: float = 0.05):
    """Measure two-state pulse timing and levels. / 二状態パルスの時間量とレベルを測る。

    Use increasing (seconds, level) pairs and sampled, quiet low/high
    plateaus. Level estimates are medians near the outer deciles. Each
    plateau must dominate its half of the signal and an edge must connect
    runs of at least three plateau samples. Short ringing excursions do
    not count as edges. Four near-level samples away from either state
    can indicate an ambiguous intermediate plateau. Shorter dwells can
    remain unresolved. If a ramp retreats below 10% before reaching 90%,
    the transition bounds include the earlier start.
    Rise and fall are the 10–90% and 90–10% transition durations. High width is
    rising-to-falling 50%, period is rising-to-rising 50%, and duty is width
    divided by the enclosing period. Positive overshoot and undershoot are
    peak excess fractions of the state swing. Settling is from 50% to final
    entry into the destination level ± settling_fraction of the swing.
    Peak and settling searches stop halfway to the following 50% edge or
    at the record end. Settling requires at least three in-band samples
    after entry and a tolerance above the estimated noise.

    Returns medians of observed events, with value/lower/upper per quantity.
    Null means the record does not support that quantity. Bounds use local
    sample brackets, slopes and three robust plateau noise deviations.
    For a resolved ADC lattice the level bounds include half a code step
    on either side, and crossings allow for level and sample quantization.
    A trace with only two observed levels cannot identify a code step.
    peak bounds allow a half-sample at the adjacent slope. These are
    approximate uncertainty bounds for resolved, locally smooth edges,
    not confidence intervals or a standards-conformity measurement.
    Ambiguous or absent states raise ValueError. Narrow or clipped peaks,
    ringing outside the observation window, and gaps can defeat measurement.
    Timestamp rounding larger than one thirty-second of the shortest
    sample spacing raises ValueError. Subtract the starting tick from
    integer device ticks, then convert elapsed ticks to seconds.
    入力は時刻とレベル。立上りと立下りは振幅の10–90%間、幅と周期は50%交点間。
    デューティは同一周期の幅の比。行き過ぎは振幅に対する比。整定は50%交点から
    許容帯への最終進入までで、次の遷移との中点までを見る。標本間隔と台地の雑音から
    近似範囲を求め、測れない量は null、明瞭な二状態がなければ例外とする。
    短いリンギングは遷移に数えず、中間の台地や大きい雑音で状態が曖昧なら拒否する。
    90% に達する前に 10% を下回るランプでは、以前の開始候補も区間に含める。
    複数の ADC コードから刻みを識別できる場合は量子化幅を範囲に加える。
    時刻の丸めの刻みが最短標本間隔の32分の1を超えると拒む。整数の機器ティックから開始値を引き、経過秒に換算する。
    """
    t, y = _pairs(pairs, "waveform_edges")
    if _clock_is_coarse(t[0], t[-1], _axis_steps(t, "waveform_edges").min()):
        raise ValueError(f"waveform_edges: {_CLOCK_PRECISION_REASON}")
    band = _positive(settling_fraction, "settling_fraction", "waveform_edges")
    if band >= 0.5:
        raise ValueError("waveform_edges: settling_fraction must be less than one half")
    low, high, low_noise, high_noise = _levels(y)
    swing = high - low
    with np.errstate(over="ignore"):
        normalized = (y - low) / swing
    if not np.isfinite(normalized).all():
        raise ValueError("waveform_edges: levels exceed the supported numeric range")
    sigma = 3 * max(low_noise, high_noise) / swing
    outer = _plateau_anchors(normalized, sigma)
    code = _code_step(y, swing) if min(low_noise, high_noise) == 0 else 0.0
    sigma += code / swing
    state = normalized[outer] >= 0.9
    indices = np.flatnonzero(state[1:] != state[:-1])
    edges = []
    for i, j in enumerate(indices):
        start, end = outer[j], outer[j + 1]
        rise = bool(state[j + 1])
        direction = 1 if rise else -1
        z = normalized if rise else 1 - normalized
        section = z[start:end + 1]
        rising = np.diff(section) > 0
        first_destination = np.flatnonzero((section[:-1] <= 0.9) & (section[1:] >= 0.9) & rising)[0]
        # Use the final attempt for the point estimate. / 点推定には最後の遷移を用いる。
        origin = np.flatnonzero(section[:first_destination + 1] < 0.1)[-1]
        history_start = outer[indices[i - 1] + 1] if i else outer[0]
        history = z[history_start:start + origin + 1]
        early_entries = np.flatnonzero((history[:-1] <= 0.1)
                                       & (history[1:] >= 0.1) & (np.diff(history) > 0))
        section_tail = section[origin:]
        crossings = []
        for q in (0.1, 0.5, 0.9):
            k = start + origin + np.flatnonzero(
                (section_tail[:-1] <= q) & (section_tail[1:] >= q) & rising[origin:]
            )[0]
            crossings.append(_cross(t, z, k, q, sigma))
        if early_entries.size:
            earlier = _cross(t, z, history_start + early_entries[0], 0.1, sigma)
            when, lower, upper = crossings[0]
            crossings[0] = when, min(lower, earlier[1]), upper
        edges.append((direction, crossings))
    if not edges:
        raise ValueError("waveform_edges: no complete transition between two clear states; capture the full pulse")

    names = ("rise_time", "fall_time", "width", "period", "duty", "overshoot", "undershoot",
             "rise_settling_time", "fall_settling_time")
    metrics = {name: [] for name in names}
    for i, (direction, (entry, mid, exit_)) in enumerate(edges):
        rise = direction > 0
        metrics["rise_time" if rise else "fall_time"].append(_distance(exit_, entry))
        next_mid = edges[i + 1][1][1] if i + 1 < len(edges) else None
        if rise and next_mid is not None:
            width = _distance(next_mid, mid)
            metrics["width"].append(width)
            if i + 2 < len(edges):
                period = _distance(edges[i + 2][1][1], mid)
                metrics["period"].append(period)
                if period[1] > 0:
                    metrics["duty"].append((width[0] / period[0], max(0.0, width[1] / period[2]),
                                            min(1.0, width[2] / period[1])))
        z = normalized if rise else 1 - normalized
        stop_time = t[-1] if next_mid is None else mid[0] + (next_mid[0] - mid[0]) / 2
        stop = np.searchsorted(t, stop_time, side="right")
        start = np.searchsorted(t, exit_[0], side="left")
        if start >= stop:
            continue
        peak = start + np.argmax(z[start:stop])
        excess = max(0.0, z[peak] - 1)
        increments = np.abs(np.diff(z[max(0, peak - 1):peak + 2]))
        error = 2 * sigma + np.max(increments, initial=0) / 2
        metrics["overshoot" if rise else "undershoot"].append((excess, max(0.0, excess - error), excess + error))
        if band <= sigma:
            continue
        start = max(0, np.searchsorted(t, mid[0], side="right") - 1)
        departures = np.flatnonzero(np.abs(z[start:stop] - 1) > band)
        if departures.size and departures[-1] + start + 3 < stop:
            j = departures[-1] + start
            threshold = 1 + math.copysign(band, z[j] - 1)
            settling = _cross(t, z, j, threshold, sigma)
            key = "rise_settling_time" if rise else "fall_settling_time"
            metrics[key].append(_distance(settling, mid))
    return dict(low=_estimate(low, 3 * low_noise + code / 2), high=_estimate(high, 3 * high_noise + code / 2),
                transitions=len(edges), **{name: _summarize(items) for name, items in metrics.items()})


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


def _frequency_search(cost, single_cost, seed, rate, size, step, order_count):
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
            raise ValueError("waveform_harmonics: competing fundamental frequencies; supply fundamental_hz or capture a longer record")
    return float(f)


def _check_stationary_model(residual, design, f, rate, orders, samples, amplitude):
    """Reject prominent coherent residuals outside the integer-order model. / 整数次で説明できない強い残差を拒否する。"""
    power = residual @ residual
    numerical = samples.size * (1e-8 * amplitude) ** 2
    if power <= numerical:
        return
    # Test changes in the fundamental's quadratures across the record. / 記録内で基本波の直交係数が変化するか調べる。
    if power > samples.size * (0.08 * amplitude) ** 2:
        k = (design.shape[1] - 1) // 2
        residual_fraction = max(0.2, 10 / (samples.size - design.shape[1]))
        quadratures = design[:, [1, k + 1]]
        for split in (samples.size // 3, samples.size // 2, 2 * samples.size // 3):
            contrast = quadratures * np.where(samples < split, -1, 1)[:, None]
            remaining = residual - contrast @ np.linalg.lstsq(contrast, residual, rcond=None)[0]
            if remaining @ remaining < (1 - residual_fraction) * power:
                raise ValueError("waveform_harmonics: coherent residual changes across the record; capture a stationary tone")
        # Smooth amplitude modulation catches bursts without assuming a switching instant. / 切替時刻を仮定せず振幅変調からバーストを検出する。
        contrast = quadratures * np.cos(2 * np.pi * samples / samples.size)[:, None]
        remaining = residual - contrast @ np.linalg.lstsq(contrast, residual, rcond=None)[0]
        if remaining @ remaining < (1 - max(0.4, residual_fraction)) * power:
            raise ValueError("waveform_harmonics: coherent residual changes across the record; capture a stationary tone")
    window = np.hanning(samples.size)
    nfft = 2 * (1 << (samples.size - 1).bit_length())
    spectral_scale = math.log(100 * nfft) * (window @ window) / samples.size

    def coherent(error, reference_power):
        return float(np.max(np.abs(np.fft.rfft(error * window, n=nfft)))) ** 2 > spectral_scale * reference_power

    if not coherent(residual, power):
        return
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
                raise ValueError("waveform_harmonics: coherent residual remains too large after fitting higher orders")
            reference_power = remaining_power
    if residual @ residual > numerical and coherent(residual, reference_power):
        raise ValueError("waveform_harmonics: coherent residual violates the stationary harmonic model")


def waveform_harmonics(signal, *, rate: float, harmonic_count: int = 5, fundamental_hz: float | None = None):
    """Fit sampled harmonics and distortion for fractional periods. / 非整数周期の高調波とひずみを測る。

    Pass a finite uniformly sampled signal and its rate in Hz. By default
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
    Frequency and amplitude intervals
    are approximate 95% bounds under independent, constant-variance
    Gaussian residual noise. Near Nyquist the intervals also allow for
    numerical phase error amplified by conditioning. An estimated interval
    reaching Nyquist is refused. A prominent coherent residual unexplained
    by higher integer orders raises ValueError. This diagnostic can miss
    weak interharmonics, slow chirps, close tones, transients and aliases.
    Truncated harmonic fits can leave higher-order power in the residual.
    最大の線を窓付き FFT で探索し、未窓掛けの標本への当てはめで周波数と振幅を求める。
    最大線が基本波でない場合や短い記録では基本波周波数を指定する。折り返し先、
    全高調波ひずみ、残差に対する SNR、ひずみ込みの SINAD と正弦波換算 ENOB を返す。
    帯域端や折り返しの近くでは探索域を広げ、同程度に適合する異なる基本波があれば拒否する。
    ナイキスト付近では位相計算の丸め誤差も含め、推定範囲がナイキストに達した場合は拒否する。
    折り返し先が衝突する成分は識別できない。区間は独立な等分散ガウス雑音での近似。
    定常な整数次で説明できない強い残差は拒否するが、弱い妨害でも推定は偏りうる。
    """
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
        raise ValueError(f"{op}: no measurable tone")
    samples = np.arange(y.size)
    y = y / scale
    estimate_frequency = fundamental_hz is None
    orders = np.arange(1, count + 1)

    def fit_error(f, fit_orders=orders):
        design, _, _ = _sinusoid_design(fit_orders, f / rate, samples)
        weights = np.linalg.lstsq(design, y, rcond=None)[0]
        residual = y - design @ weights
        return float(residual @ residual)

    if estimate_frequency:
        nfft = 4 * (1 << (y.size - 1).bit_length())
        mag = np.abs(np.fft.rfft((y - y.mean()) * np.hanning(y.size), n=nfft))
        step = rate / nfft
        peak = np.argmax(mag[1:]) + 1
        seed = peak * step
        width = rate / y.size
        f = _frequency_search(fit_error, lambda hz: fit_error(hz, orders[:1]), seed, rate, y.size, step, count)
        if f < width - step * 1e-12:
            raise ValueError(f"{op}: specify fundamental_hz for a record shorter than a period")
    else:
        f = _positive(fundamental_hz, "fundamental_hz", op)
    if f >= rate / 2:
        raise ValueError(f"{op}: fundamental_hz must be below Nyquist")
    folded, identifiable, nyquist, leaders = _fit_orders(f, rate, orders)
    if leaders.size == 0 or leaders[0] != 0:
        raise ValueError(f"{op}: no resolved fundamental")
    design, sin, cos = _sinusoid_design(orders[leaders], f / rate, samples)
    if np.any(nyquist):
        design = np.column_stack((design, (-1.0) ** np.arange(y.size)))
    weights, _, _, singular = np.linalg.lstsq(design, y, rcond=None)
    if singular[-1] <= 1e-5 * singular[0]:
        raise ValueError(f"{op}: unresolved tones or insufficient observation length")
    k = leaders.size
    c, s = weights[1:k + 1], weights[k + 1:2 * k + 1]
    amp = np.hypot(c, s)
    strongest_harmonic = np.max(amp[1:], initial=0.0)
    if (estimate_frequency and strongest_harmonic > amp[0]
            and (abs(f - seed) > width or strongest_harmonic > 2 * amp[0])):
        raise ValueError("waveform_harmonics: dominant tone may be a higher order; supply fundamental_hz")
    residual = y - design @ weights
    _check_stationary_model(residual, design, f, rate, orders, samples, amp[0])
    jacobian = design
    if estimate_frequency:
        derivative = (2 * np.pi * samples) * ((-sin * c + cos * s) @ orders[leaders])
        jacobian = np.column_stack((design, derivative))
    _, singular, vectors = np.linalg.svd(jacobian, full_matrices=False)
    if singular[-1] <= 1e-10 * singular[0]:
        raise ValueError(f"{op}: fundamental frequency is not identifiable")
    freedom = y.size - jacobian.shape[1]
    noise_power = float((residual @ residual) / freedom)
    # Project a numerical phase-error floor through the design's conditioning. / 位相丸めの下限を設計行列の条件数で伝播する。
    phase_error = 8 * np.finfo(float).eps * (2 * np.pi * f / rate) * samples[-1] * count
    numerical_floor = phase_error * np.sqrt(y.size) / singular[-1]
    if amp[0] <= max(numerical_floor, math.sqrt(32 * noise_power / y.size)):
        raise ValueError(f"{op}: no measurable fundamental")
    interval_power = noise_power
    if rate / 2 - f < rate / y.size:
        # Bound coherent roundoff as a perturbation of the whole record. / 相関する丸め誤差を記録全体の摂動として見込む。
        model_roundoff = phase_error * np.sqrt(y.size) * max(1.0, np.linalg.norm(weights, ord=1))
        interval_power += model_roundoff ** 2
    covariance = (vectors.T * (interval_power / singular ** 2)) @ vectors
    df = 0.0
    if estimate_frequency:
        df = max(NormalDist().inv_cdf(0.975) * np.sqrt(covariance[-1, -1]) * rate,
                 step * 1e-12, 16 * np.spacing(f))
        if f + df >= rate / 2:
            raise ValueError("waveform_harmonics: frequency interval reaches Nyquist; capture a longer record or sample faster")
    # Use the coefficient ellipse to bound a norm, including zero amplitude. / ゼロ振幅も含め係数楕円でノルムを囲む。
    amps = {}
    for i, index in enumerate(leaders):
        if identifiable[index]:
            cols = [i + 1, i + 1 + k]
            var = np.linalg.eigvalsh(covariance[np.ix_(cols, cols)])[-1]
            error = np.sqrt(-2 * math.log(0.05) * var) * scale
            amps[index] = _estimate(amp[i] * scale, error)
            amps[index]["lower"] = max(0.0, amps[index]["lower"])
    fundamental_power = amp[0] ** 2 / 2
    harmonic_power = float(amp[1:] @ amp[1:] / 2)
    resolved = bool(np.all(identifiable))

    def db_ratio(power):
        return 10 * math.log10(fundamental_power / power) if resolved and power > 0 else None

    sinad = db_ratio(noise_power + harmonic_power)
    return dict(fundamental=_estimate(f, df),
                harmonics=[dict(order=int(i + 1), frequency_hz=float((i + 1) * f), folded_hz=float(hz),
                                above_nyquist=bool((i + 1) * f > rate / 2), amplitude=amps.get(i))
                           for i, hz in enumerate(folded)],
                dc=float(weights[0] * scale), noise_rms=math.sqrt(noise_power) * scale,
                thd=math.sqrt(harmonic_power / fundamental_power) if resolved else None,
                snr_db=db_ratio(noise_power), sinad_db=sinad,
                enob=(sinad - 1.7609) / 6.0206 if sinad is not None else None)
