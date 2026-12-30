# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Waveform timing and sine-fit measurements. / 波形の時間計測と正弦波当てはめ。"""

from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np

from analog_records import _CLOCK_PRECISION_REASON, _axis_steps, _bounded_minimum, _clock_is_coarse, _pairs, _positive, _scalar
from backend_safe import require_int_param

__all__ = ["waveform_edges", "waveform_harmonics"]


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


def _plateau_anchors(z):
    """Bracket transitions by runs at each end of the swing. / 振幅の両端で連続する標本から遷移を挟む。"""
    confirmed = np.zeros(z.size, dtype=bool)
    for mask in (z < .23, z > .77):
        runs = mask[:-2] & mask[1:-1] & mask[2:]
        confirmed[:-2] |= runs
        confirmed[1:-1] |= runs
        confirmed[2:] |= runs
    anchors = np.flatnonzero(confirmed)
    states = z[anchors] > .5
    changes = np.flatnonzero(states[:-1] != states[1:])
    if not changes.size:
        raise ValueError("waveform_edges: no transition between sampled plateau states; capture both levels of the full pulse")
    return anchors, states, changes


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
    rho = _lag1(residual, np.diff(indices) == 1)
    effective = max(1., values.size * (1 - max(rho, 0)) / (1 + max(rho, 0)))
    return level, noise, dict(samples=int(values.size), lag1_correlation=rho, effective_samples=effective), indices


def _has_flat_dwell(z, starts, stops):
    """Look for a flat dwell when the record is smooth enough to resolve curvature. / 曲率を識別できる滑らかな記録で平坦な滞留を探す。"""
    for start, stop in zip(starts, stops, strict=True):
        values = z[start:stop]
        if values.size < 7:
            return True
        # Include abrupt noise steps when adjacent samples share the same error.
        # 隣接標本の誤差が共通の場合も段状の雑音を見込む。
        bends = np.abs(np.diff(values, n=2))
        quantile = int(.85 * (bends.size - 1))
        bends.partition(quantile)
        width = max(7, values.size // 4)
        windows = np.lib.stride_tricks.sliding_window_view(values, width)
        flatness = max(64 * np.finfo(float).eps, 4 * bends[quantile])
        # Test a portion of the dwell so a densely sampled sine peak does not
        # look like a plateau solely because adjacent samples are close.
        # 正弦波の頂点で隣の標本が近いだけの場合と区別するため、滞留の一部の幅で調べる。
        if (np.ptp(values[-width:]) <= flatness
                or np.any(np.ptp(windows[::max(1, width // 4)], axis=1) <= flatness)):
            return True
    return False


def _edge_crossings(t, z, start, end, right_anchor, dwell_start, dwell_stop, noise, rho, level_error, adc):
    """Estimate edge crossings and preserve unresolved shape or precursor uncertainty. / 交点を推定し形状や先行波の不確かさを残す。"""
    model = _ramp(t, z, start, end, noise, adc)
    if model is not None:
        centre, mean, duration, count, sxx = model
        inflated = noise * math.sqrt((1 + rho) / (1 - rho))
        fixed = duration * (level_error + adc / 2) + 8 * math.ulp(float(centre))
        crossings = []
        for q in (.1, .5, .9):
            offset = (q - mean) * duration
            se = inflated * duration * math.sqrt(1 / count + offset ** 2 / sxx)
            crossings.append(_Timing(centre + offset, se, fixed, fixed))
        duration_se = inflated * duration ** 2 * .8 / math.sqrt(sxx)
        transition = _Timing(.8 * duration, duration_se, 1.6 * fixed, 1.6 * fixed)
    else:
        start = min(start, dwell_start)
        section = z[start:max(end + 1, dwell_stop)]
        origins = np.flatnonzero(section[:right_anchor - start] <= .1)
        entry = int(origins[-1]) if origins.size else 0
        crossings = []
        for q in (.1, .5, .9):
            across = np.flatnonzero((section[entry:-1] <= q) & (section[entry + 1:] >= q)
                                    & (section[entry + 1:] > section[entry:-1]))
            if not across.size:
                return None
            k = start + entry + across[0]
            value, lower, upper = _cross(t, z, k, q, 3 * noise + level_error + adc / 2)
            crossings.append(_Timing(value, 0., value - lower, upper - value))
        transition = _distance(crossings[-1], crossings[0])
    # An excursion must clear the noise band and retreat before the selected start.
    # 先行波は雑音幅を超えた後、選んだ開始点の前までに戻る必要がある。
    before = np.searchsorted(t, crossings[0].value)
    history = z[dwell_start:before]
    peaks = np.flatnonzero(history > .1 + 3 * noise + adc)
    if peaks.size and np.min(history[peaks[0]:], initial=1.) < .1 - 3 * noise - adc:
        below = np.flatnonzero(z[dwell_start:dwell_start + peaks[0]] < .1)
        earlier = dwell_start + (below[-1] if below.size else 0)
        transition = transition._replace(late=max(transition.late, crossings[0].value - t[earlier]))
        if np.max(history) > .9 + 3 * noise + adc:
            # A precursor that reached both thresholds is also a possible width boundary.
            # 両しきい値に達した先行波は幅の境界候補にもなる。
            mid = crossings[1]
            crossings[1] = mid._replace(early=max(mid.early, mid.value - t[earlier]))
    return (*crossings, transition)


def _settling(t, z, start, stop, band, noise_radius):
    """Bracket the last entry over plausible excursions. / 最後の進入を起こしうる全ての逸脱を囲む。"""
    start = max(0, start)
    if stop - start < 4:
        return None
    deviation = np.abs(z[start:stop] - 1)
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
    section = z[start:stop]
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
    if start <= nominal < last:
        threshold = 1 + math.copysign(band, z[nominal] - 1)
        value, _, _ = _cross(t, z, nominal, threshold, 0)
    else:
        value = upper if nominal == last else lower
    return _Timing(value, 0., value - lower, upper - value)


def waveform_edges(pairs, *, settling_fraction: float = 0.05,
                   clip_limits: tuple[float, float] | None = None):
    """Measure two-state pulse timing and levels. / 二状態パルスの時間量とレベルを測る。

    Pass increasing (seconds, level) pairs. An edge connects runs of at
    least three samples at each plateau. Pool plateau samples across the
    record after identifying ramps and ringing. Adjacent noise correlation
    sets the effective sample count in plateau_noise. Fit the nearby ramp
    samples where locally linear and retain the crossing brackets when
    the shape cannot be fit. An earlier ramp attempt can widen the bounds.

    Rise and fall span 10–90% and 90–10% of the swing. Width and period
    use the 50% rising-to-falling and rising-to-rising crossings. Duty
    is width over the enclosing period. Overshoot and undershoot are
    observed peak excess fractions of the swing. Settling spans the
    50% crossing to final entry into ± settling_fraction of the swing
    about the destination level. Peak and settling searches stop halfway
    to the next 50% crossing or at the end of the record. The settling
    bounds cover all sampled excursions consistent with the estimated
    noise and can span the remaining observed dwell.

    Measurements contain value, lower and upper. Agreeing events are
    averaged. repeatability carries the individual events with their
    50% crossing times, their sample standard deviation (spread), and
    the standard error of the mean (standard_error). A disagreeing group
    has a null summary with its individual results retained. Noise,
    fit shape and quantization can widen the approximate bounds.
    ADC quantization enters the bounds when a code step can be resolved.
    A flat recorded level with unresolved resolution uses the smallest
    observed code gap as an upper bound on a shared ADC step.
    Supply clip_limits=(lower, upper) in level units when the ADC rails
    are known. Clipped plateaus raise ValueError and clipped peaks are
    unavailable. Saturation cannot be inferred from an ordinary
    flat plateau without rail information. Absent or ambiguous states
    also raise ValueError. The unavailable mapping explains missing
    observations. Gaps and unobserved narrow peaks limit the method.
    If timestamps are too coarse, subtract the start tick in integer
    device ticks and convert elapsed ticks to seconds.

    入力は増加する時刻（秒）とレベル。両台地に連続する標本が最低三つずつ必要。
    ランプとリンギングを分けて全台地の標本を集め、隣接雑音の相関で実効標本数を求める。
    遷移を局所直線で当てはめ、適合しない形状では交点を標本間で囲む。先行波も区間に含める。
    立上り・立下りは振幅の10–90%間、幅・周期は50%交点間、デューティは幅と周期の比。
    行き過ぎは観測ピークの振幅比。整定は50%交点から最終進入までで、次の遷移との中点までを見る。
    整定区間は推定した雑音の範囲で最後になりうる逸脱をすべて含む。
    一致する事象は平均し、repeatability に各事象とばらつき、平均の標準誤差を返す。不一致なら各事象を読む。
    雑音・形状・量子化は近似区間を広げる。平坦な台地で ADC 刻みが不明なら、観測した最小の値の差を刻みの上限とする。
    ADC 飽和端が既知なら clip_limits で指定する。
    飽和した台地や識別できない状態は例外、欠けた観測量は unavailable で理由を返す。
    時刻の丸めが粗い場合は整数の機器ティックで経過時間を求めて秒に換算する。
    """
    t, y = _pairs(pairs, "waveform_edges")
    if _clock_is_coarse(t[0], t[-1], _axis_steps(t, "waveform_edges").min()):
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
    origin, top = np.quantile(y, [.1, .9])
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
    anchors, states, changes = _plateau_anchors(z)
    left, right = anchors[changes], anchors[changes + 1]
    directions = states[changes + 1]
    starts, stops = np.r_[0, right], np.r_[left + 1, t.size]
    dwell_states = np.r_[states[0], directions]
    if not all(_has_flat_dwell(z, starts[dwell_states == high], stops[dwell_states == high])
               for high in (False, True)):
        raise ValueError("waveform_edges: the signal changes continuously without two flat plateau states. Capture both pulse dwells.")
    dwells = [np.concatenate([np.arange(a, b) for a, b in zip(starts[dwell_states == high],
                                                              stops[dwell_states == high], strict=True)])
              for high in (False, True)]
    rough = [_plateau_stats(z, dwell) for dwell in dwells]
    noise = max(state[1] for state in rough)
    code = _code_step(y, scale)
    # Reject a resolved third state, even when its dwell is shorter than the end states.
    # 両端より短い滞留でも、識別できる第三の状態は拒否する。
    tolerance = max(.005, min(.02, 4.5 * noise))
    inner = min(.30, max(.12, 4 * noise))
    windows = np.lib.stride_tricks.sliding_window_view(z, 6)
    interior = windows[:, 1:-1]
    midpoint = interior.mean(axis=1)
    jump = max(.1, 5 * noise)
    isolated = ((np.minimum(windows[:, 0], windows[:, -1]) < midpoint - jump)
                & (np.maximum(windows[:, 0], windows[:, -1]) > midpoint + jump))
    middle = z[(z > inner) & (z < 1 - inner)]
    # A heavily occupied intermediate code band can recur inside both apparent dwells.
    # 中間コード帯に標本が集中すると、両方の見かけの台地に現れることがある。
    occupied_middle = (code > 0 and middle.size > z.size / 4
                       and np.count_nonzero(np.abs(middle - np.median(middle)) <= 1.1 * code / scale) > z.size / 4)
    # Require shoulders on both sides of a flat run, so a slow moving ramp
    # is not rejected merely for containing similar consecutive samples.
    # 平坦部の両側で段差を確認し、標本が似ているだけの緩いランプを拒否しない。
    breaks = np.r_[0, np.flatnonzero(np.diff(z) != 0) + 1, z.size]
    a, b = breaks[1:-2], breaks[2:-1]
    level = z[a]
    before, after = z[a - 1] - level, z[b] - level
    flat_middle = ((b - a >= 4) & (level > inner) & (level < 1 - inner)
                   & (np.signbit(before) != np.signbit(after))
                   & (np.minimum(np.abs(before), np.abs(after)) > jump))
    short_middle = isolated & (midpoint > inner) & (midpoint < 1 - inner) & (np.ptp(interior, axis=1) <= tolerance)
    if occupied_middle or np.any(flat_middle) or np.any(short_middle):
        raise ValueError("waveform_edges: an intermediate plateau makes the states ambiguous; isolate the transition")
    pad = np.maximum(2, (right - left + 1) // 2)
    first = np.maximum(starts[:-1], left - pad)
    last = np.minimum(stops[1:] - 1, right + pad)
    coarse = (z - rough[0][0]) / (rough[1][0] - rough[0][0])
    for i, (a, b, rise) in enumerate(zip(first, last, directions, strict=True)):
        model = _ramp(t, coarse if rise else 1 - coarse, a, b, noise, code / scale)
        if model is None:
            continue
        centre, mean, duration, *_ = model
        # Keep all dwell samples beyond the fitted ramp and its boundary uncertainty.
        # 当てはめたランプと境界の不確かさの外側にある台地標本を全て使う。
        guard = duration * min(.2, 2.5 * noise)
        stops[i] = max(starts[i] + 3, min(stops[i], np.searchsorted(t, centre - mean * duration - guard,
                                                                 side="right")))
        starts[i + 1] = min(stops[i + 1] - 3, max(starts[i + 1], np.searchsorted(
            t, centre + (1 - mean) * duration + guard, side="left")))
    plateau = [_plateau_stats(z, np.concatenate([np.arange(a, b) for a, b in
                zip(starts[dwell_states == high], stops[dwell_states == high], strict=True)]))
               for high in (False, True)]
    if clipped is not None and any(clipped[state[3]].any() for state in plateau):
        raise ValueError("waveform_edges: an ADC rail clips a plateau; reacquire with a wider input range")
    low, high = (state[0] for state in plateau)
    swing = high - low
    if swing <= 0:
        raise ValueError("waveform_edges: both plateau levels are unresolved; capture longer dwells")
    level_se = [state[1] / math.sqrt(state[2]["effective_samples"]) for state in plateau]
    normalized = (z - low) / swing
    noise = max(state[1] for state in plateau) / swing
    rho = max(0., *(state[2]["lag1_correlation"] for state in plateau))
    adc = code / (scale * swing)
    common = (3 * max(level_se) + code / scale / 2) / swing
    # Two flat levels can be quantized even when the lattice is unresolvable.
    # 格子を識別できなくても、平坦な二つのレベルは量子化されている場合がある。
    unresolved = np.diff(np.unique(y)).min() / 2 if not code and 0. in level_se else 0.
    level_errors = [3 * scale * se + (code / 2 if code else unresolved if se == 0 else 0.)
                    for se in level_se]
    falling = 1 - normalized
    edges = [_edge_crossings(t, normalized if rise else falling, a, b, right[i], starts[i], stops[i + 1],
                             noise, rho, common, adc)
             for i, (a, b, rise) in enumerate(zip(first, last, directions, strict=True))]
    count = sum(edge is not None for edge in edges)
    if not count:
        raise ValueError("waveform_edges: no complete crossings; capture both levels through the full transition")
    names = ("rise_time", "fall_time", "width", "period", "duty", "overshoot", "undershoot",
             "rise_settling_time", "fall_settling_time")
    metrics = {name: [] for name in names}
    unavailable = {}
    if count < len(edges):
        unavailable["edges"] = "Some thresholds lack a crossing bracket. Capture the full transition at a higher sample rate."
    for i, (rise, edge) in enumerate(zip(directions, edges, strict=True)):
        if edge is None:
            continue
        _, mid, exit_, transition = edge

        def add(key, timing):
            metrics[key].append((mid.value, timing))

        add("rise_time" if rise else "fall_time", transition)
        following = edges[i + 1] if i + 1 < len(edges) else None
        next_mid = following[1] if following is not None else None
        if rise and next_mid is not None:
            width = _distance(next_mid, mid)
            add("width", width)
            if i + 2 < len(edges) and edges[i + 2] is not None:
                period = _distance(edges[i + 2][1], mid)
                add("period", period)
                ratio = width.value / period.value
                lo = max(0., width.value - width.early) / (period.value + period.late)
                hi = min(1., (width.value + width.late) / max(width.value, period.value - period.early))
                se = math.hypot(width.se, period.se * ratio) / period.value
                add("duty", _Timing(ratio, se, ratio - lo, hi - ratio))
        z = normalized if rise else falling
        end_of_dwell = (next_mid.value if next_mid is not None else t[left[i + 1]]
                        if i + 1 < len(edges) else None)
        stop_time = t[-1] if end_of_dwell is None else mid.value + (end_of_dwell - mid.value) / 2
        stop = np.searchsorted(t, stop_time, side="right")
        start = np.searchsorted(t, min(exit_.value, mid.value - mid.early), side="left")
        if start >= stop:
            continue
        peak = start + np.argmax(z[start:stop])
        excess = max(0.0, z[peak] - 1)
        increments = np.abs(np.diff(z[max(0, peak - 1):peak + 2]))
        # Allow for selection across the dwell, without relying on independent samples.
        # 滞留全体からの選択を、標本の独立性を仮定せずに見込む。
        tail = math.sqrt(2 * math.log(40 * (stop - start))) * noise
        destination_error = level_errors[int(rise)] / (scale * swing)
        error = tail + destination_error + adc / 2 + np.max(increments, initial=0) / 2
        peak_key = "overshoot" if rise else "undershoot"
        if clipped is not None and clipped[start:stop].any():
            unavailable[peak_key] = "An ADC rail clips the peak. Reacquire with a wider input range."
        else:
            add(peak_key, _Timing(excess, 0., error, error))
        start = np.searchsorted(t, mid.value, side="left") - 1
        band_error = (level_errors[int(rise)] + band * sum(level_errors)) / (scale * swing)
        settling = _settling(t, z, start, stop, band, tail + band_error + adc / 2)
        if settling is not None:
            add("rise_settling_time" if rise else "fall_settling_time", _distance(settling, mid))
    results = {name: _combine_events(items, 1. if name == "duty" else math.inf) for name, items in metrics.items()}
    for name, (estimate, stats) in results.items():
        if estimate is None and stats is None and name not in unavailable:
            unavailable[name] = ("The record ends before settling can be bounded. Capture a longer destination dwell."
                                 if name.endswith("settling_time") else
                                 "The required transitions are missing. Capture a complete pulse cycle.")
    for name in unavailable.keys() & results.keys():
        if results[name][1] is not None:
            results[name] = None, results[name][1]
    level_bounds = [_estimate(origin + scale * value, error)
                    for value, error in zip((low, high), level_errors, strict=True)]
    reason = ("Correlated plateau noise reduces the number of independent samples."
              if rho > .25 else "Plateau noise widens the crossing and settling intervals."
              if noise > 0 else "Sample spacing and the observed edge shape limit timing precision.")
    return dict(low=level_bounds[0], high=level_bounds[1], transitions=count, reason=reason,
                unavailable=unavailable,
                plateau_noise={key: state[2] for key, state in zip(("low", "high"), plateau, strict=True)},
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


def _stationary_issue(residual, design, f, rate, orders, samples, amplitude, rho):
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
    The check can miss weak interference, slow chirps, close tones,
    transients and aliases.
    最大の線を窓付き FFT で探索し、未窓掛けの標本への当てはめで周波数と振幅を求める。
    最大線が基本波でない場合や短い記録では基本波周波数を指定する。折り返し先、
    全高調波ひずみ、残差に対する SNR、ひずみ込みの SINAD と正弦波換算 ENOB を返す。
    帯域端や折り返しの近くでは探索域を広げ、同程度に適合する異なる基本波があれば拒否する。
    周波数と基本波振幅は、定常な白色または近似的な AR(1) 残差の下で同時95%の近似区間。
    残差の自由度、隣接相関、残る量子化誤差を区間に含める。時刻基準の誤差は別途評価する。
    ナイキスト付近の区間には位相の丸め誤差も含める。折り返し先が衝突する成分は識別できない。
    基線の傾きは先に除く。傾き、2%以上の振幅変動、1/f 雑音で区間が広がったり妥当性を失ったりする。
    量子化・整数次・残差相関で説明できない強い成分は定常モデルの範囲外。弱い妨害でも推定は偏りうる。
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
        f = _frequency_search(fit_error, lambda hz: fit_error(hz, orders[:1]), seed, rate, y.size, step, count,
                              single_adc)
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
    issue = _stationary_issue(residual, design, f, rate, orders, samples, amp[0], colour)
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
