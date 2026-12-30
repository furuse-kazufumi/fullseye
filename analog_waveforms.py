# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Waveform timing and sine-fit measurements. / 波形の時間計測と正弦波当てはめ。"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import NamedTuple

import numpy as np

from analog_records import _CLOCK_PRECISION_REASON, _axis_steps, _bounded_minimum, _clock_is_coarse, _pairs, _positive, _scalar
from backend_safe import require_int_param

__all__ = ["waveform_edges", "waveform_harmonics"]

_PRESENCE_ALPHA = .01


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
    widths = (minimum,) + tuple(1 << p for p in range(2, (size // 2).bit_length()))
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


def _reject_coloured_null(y, minimum):
    """Check whitened pink noise and random-walk increments. / 白色化したピンク雑音とランダムウォークの増分を検査する。"""
    spectrum = np.fft.rfft(y - y.mean())
    pink = np.fft.irfft(spectrum * np.sqrt(np.fft.rfftfreq(y.size)), n=y.size)
    walk = np.diff(y)
    for whitened in (pink, walk):
        size = whitened.size
        spectrum = np.fft.rfft(whitened - whitened.mean())
        power = 2 * np.abs(spectrum[1:]) ** 2
        if size % 2 == 0:
            power[-1] /= 2
        bins = size // 4
        rank = 2 * (power.size - bins) - (size % 2 == 0)
        # White noise viewed through a coloured null's whitening filter may
        # instead reject through excess high-band energy. Split the test size.
        # 色付き帰無モデルの白色化後、高域パワーの過剰でも棄却できる。有意水準を配分する。
        if rank < size - 1 and power[bins:].sum() > power.sum() * _projection_threshold(size, rank, 1, .007):
            continue
        if _scan_dwells(whitened, minimum, alpha=.001 if whitened is walk else .003)[0]:
            continue
        if whitened is walk:
            # Matched contrasts for short pulses with opposite boundary jumps.
            # 両端に逆向きの段差を持つ短パルスの整合コントラスト。
            lags = range(3, min(size, 17))
            centred = walk - walk.mean()
            energy = centred @ centred
            if np.max(np.abs(centred)) ** 2 > (1 - 1 / size) * energy * _projection_threshold(size, 1, size, .001):
                continue
            critical = _projection_threshold(size, 1, sum(size - k for k in lags), .001)
            if any(np.max(np.abs(walk[k:] - walk[:-k])) ** 2 > 2 * critical * energy for k in lags):
                continue
        return False
    return True


def _continuous_background(y):
    """Recognise a dominant drift or a sinusoid before searching for dwells. / 滞留探索前に支配的な傾きや正弦波を識別する。"""
    n = y.size
    clock = np.arange(n, dtype=float)
    trend = clock - clock.mean()
    centred = y - y.mean()
    energy = centred @ centred
    curvature = trend ** 2
    curvature -= curvature.mean()
    if ((centred @ trend) ** 2 / (trend @ trend)
            + (centred @ curvature) ** 2 / (curvature @ curvature)) >= .965 * energy:
        return "a baseline drift"
    nfft = 4 * (1 << (n - 1).bit_length())
    window = np.hanning(n)
    magnitude = np.abs(np.fft.rfft(centred * window, n=nfft))
    seed = int(np.argmax(magnitude[1:])) + 1
    if magnitude[seed] ** 2 < .24 * energy * (window @ window):
        return None

    def error(freq):
        angles = 2 * np.pi * freq * clock
        design = np.column_stack((np.ones(n), np.cos(angles), np.sin(angles)))
        residual = centred - design @ np.linalg.lstsq(design, centred, rcond=None)[0]
        return residual @ residual

    f = _bounded_minimum(error, max(.01, seed - 1) / nfft, min(nfft / 2, seed + 1) / nfft, 1e-7 / n)
    return "a continuous oscillation" if error(f) <= .045 * energy else None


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


def _plateau_anchors(z, middle=None):
    """Bracket transitions by runs at each end of the swing. / 振幅の両端で連続する標本から遷移を挟む。"""
    confirmed = np.zeros(z.size, dtype=bool)
    masks = [z < .23, z > .66]
    if middle is not None:
        masks.insert(1, middle)
        masks[0] &= ~middle
        masks[2] &= ~middle
    states = np.zeros(z.size, dtype=int)
    for state, mask in enumerate(masks):
        runs = mask[:-2] & mask[1:-1] & mask[2:]
        selected = np.r_[runs, False, False] | np.r_[False, runs, False] | np.r_[False, False, runs]
        states[selected] = state
        confirmed |= selected
    anchors = np.flatnonzero(confirmed)
    states = states[anchors]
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


def _middle_dwells(guide, noise):
    """Find intermediate shelves with step shoulders on both sides. / 両側に段差のある中間台地を探す。"""
    size = guide.size
    result = np.zeros(size, dtype=bool)
    if noise < .012:
        windows = np.lib.stride_tricks.sliding_window_view(guide, 6)
        shelf = windows[:, 1:-1]
        height = shelf.mean(axis=1)
        left, right = windows[:, 0] - height, windows[:, -1] - height
        shelf_step = ((height > .14) & (height < .86)
                      & (np.ptp(shelf, axis=1) <= min(.036, max(.006, 5 * noise)))
                      & (left * right < 0) & (np.minimum(abs(left), abs(right)) > .13))
        for a in np.flatnonzero(shelf_step) + 1:
            result[a:a+4] = True
    short = result.copy()
    for w in (4, 8, 16, 32):
        if size < 3 * w:
            break
        if w < 8 and noise > .015 or w < 16 and noise > .038:
            continue
        parts = np.lib.stride_tricks.sliding_window_view(guide, w)
        level = parts.mean(axis=1)
        jump = max(.14, 5 * noise / math.sqrt(w))
        flatness = min(.062, max(.022, 3.7 * noise))
        inside = ((level[w:-w] > .19) & (level[w:-w] < .84)
                  & (np.ptp(parts[w:-w], axis=1) <= flatness)
                  & ((np.abs(level[:-2*w] - level[w:-w]) > jump)
                     | (np.abs(level[2*w:] - level[w:-w]) > jump)))
        for a in np.flatnonzero(inside) + w:
            if result[a:a+w].all():
                continue
            mid = level[a]
            # Exclude slopes that appear flat only because their windows are short.
            # 窓が短いために平坦に見える斜面を除く。
            plate = np.abs(guide - mid) <= flatness
            for first, last in _runs(plate):
                before, after = max(0, first - 3*w), min(size - w, last + 2*w)
                if (first <= a and last >= a + w and last - first >= max(w, 7) and first >= w and last + w <= size
                        and min(abs(level[before] - mid), abs(level[after] - mid)) > jump
                        and (noise <= .038 or last - first >= 24)):
                    result[first:last] = True
                    break
    return result, short


def _moving_end(z, noise):
    """Recognise a boundary segment that continues to move. / 記録端で動き続けている区間を識別する。"""
    w = min(24, z.size // 3)
    if w < 2:
        return False
    a, b = z[-2*w:-w].mean(), z[-w:].mean()
    x, y = z[-w:][:w // 2], z[-w:][w // 2:]
    d = y.mean() - x.mean()
    return abs(a - b) > max(.035, 4 * noise / math.sqrt(w)) and abs(d) > max(.015, 5 * noise / math.sqrt(w))


def _flat_end_support(z, extreme, noise):
    """Find flat samples before a boundary excursion. / 記録端の逸脱より前の平坦な標本を見つける。"""
    for a, b in reversed(list(_runs(extreme))):
        if b - a < 6:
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


def _edge_crossings(t, z, start, end, left, right, dwell_start, dwell_stop, noise, rho, level_error, adc):
    """Estimate edge crossings and preserve unresolved shape or precursor uncertainty. / 交点を推定し形状や先行波の不確かさを残す。"""
    from scipy.ndimage import gaussian_filter1d
    from scipy.optimize import isotonic_regression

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
    inflated = noise * math.sqrt((1 + rho) / (1 - rho))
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
            return None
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
        fixed = (level_error + adc / 2 + 2 * smoothing) / slope + 8 * math.ulp(float(value))
        # The sample bracket also covers unresolved curvature at short edges.
        # 標本間の区間は短い遷移で未観測の曲率も含む。
        sample = (upper - lower) * (.5 if right - left <= 2 else .2)
        crossings.append((i, _Timing(value, se_level / slope, fixed + sample, fixed + sample)))
    mid, enter, exit_ = [timing for _, timing in crossings]
    crossings = [enter, mid, exit_]
    transition = _distance(exit_, enter)
    # A low-curvature local fit can use more samples. Retain the difference
    # from the shape-free crossing in each bound.
    # 曲率の小さい局所当てはめでは標本を増やし、形状を仮定しない交点との差も区間に含める。
    ramp = _ramp(t, z, start, end, noise, adc) if right - left >= 3 and noise < .12 else None
    if ramp is not None:
        centre, mean, duration, count, sxx = ramp
        model = np.array([centre + (q - mean) * duration for q in (.1, .5, .9)])
        shift = np.array([cross.value for cross in crossings]) - model
        if np.ptp(shift) <= max(.035, noise / math.sqrt(count)) * duration:
            fixed = duration * (level_error + adc / 2) + 8 * math.ulp(float(centre))
            crossings = [_Timing(x, inflated * duration * math.sqrt(1 / count + (x - centre) ** 2 / sxx),
                                 fixed + abs(delta), fixed + abs(delta))
                         for x, delta in zip(model, shift, strict=True)]
            adjust = abs(shift[-1] - shift[0])
            transition = _Timing(.8 * duration, inflated * .8 * duration ** 2 / math.sqrt(sxx),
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
    with a window scan at a familywise 1% false-alarm bound under independent
    Gaussian noise. Additional screens test circular Gaussian 1/f noise,
    Gaussian random-walk increments, continuous drift, hum and isolated
    spikes. A failed scan names the background and reports an estimated
    threshold in input units for the most sensitive window. That threshold
    depends on dwell length and is not a guarantee of detection. Dwell-like
    interference can be indistinguishable from a true pulse.

    A complete edge connects at least three samples at each plateau.
    Pool the interior samples of matching dwells and use adjacent noise
    correlation to determine effective sample counts in plateau_noise.
    Interpolate threshold crossings on a locally averaged waveform and
    convert level uncertainty to time using the local slope. Where a
    linear fit agrees, include the difference between the two estimates.
    Earlier ramp attempts can widen the bounds.

    Rise and fall span 10–90% and 90–10% of the swing. Width and period
    use the 50% rising-to-falling and rising-to-rising crossings. Duty
    is width over the enclosing period. Overshoot and undershoot are
    observed peak excess fractions of the swing. Settling spans the
    50% crossing to final entry into ± settling_fraction of the swing
    about the destination level. Peak and settling searches stop halfway
    to the next 50% crossing or at the end of the record. The settling
    bounds fit a damped oscillation where resolved and otherwise cover
    plausible sampled excursions over the observed dwell.

    Measurements contain value, lower and upper. Agreeing events are
    averaged. repeatability carries the individual events with their
    50% crossing times, their sample standard deviation (spread), and
    the standard error of the mean (standard_error). A disagreeing group
    has a null summary with its individual results retained. The shape
    names truncated pulses, unequal heights and three-level waveforms.
    Read levels and edges for their individual plateau and transition
    estimates. For unequal heights, period is the spacing of consecutive
    pulses measured at their own midpoints. Three-level records have no
    shared pulse width, period or duty. Noise,
    fit shape and quantization can widen the approximate bounds.
    ADC quantization enters the bounds when a code step can be resolved.
    A flat recorded level with unresolved resolution uses the smallest
    observed code gap as an upper bound on a shared ADC step.
    Supply clip_limits=(lower, upper) in level units when the ADC rails
    are known. Clipped plateaus raise ValueError and clipped peaks are
    unavailable. Saturation cannot be inferred from an ordinary
    flat plateau without rail information. Absent or ambiguous states
    without detection evidence raise ValueError. The unavailable mapping explains missing
    observations. Gaps and unobserved narrow peaks limit the method.
    If timestamps are too coarse, subtract the start tick in integer
    device ticks and convert elapsed ticks to seconds.

    入力は増加する時刻（秒）とレベル。まず独立なガウス白色雑音で全体の誤報上限1%の窓検定を行う。
    円環ガウス 1/f 雑音、ガウス増分のランダムウォーク、ドリフト、ハム、単発スパイクも検査する。
    不検出時は背景と最も感度の高い窓の入力単位での推定しきい値を返す。
    しきい値は滞留長に依存し、パルスと同形の妨害は識別できない。
    完全な遷移には両台地に連続する標本が最低三つずつ必要。
    共通レベルでは台地の内側の標本を集め、隣接雑音の相関で実効標本数を求める。
    局所平均の交点と勾配から時間の区間を求め、局所直線も適合する場合は推定値の差を含める。先行波も区間に含める。
    立上り・立下りは振幅の10–90%間、幅・周期は50%交点間、デューティは幅と周期の比。
    行き過ぎは観測ピークの振幅比。整定は50%交点から最終進入までで、次の遷移との中点までを見る。
    整定区間は減衰振動が識別できるときは当てはめから、他の場合は観測滞留中の逸脱から求める。
    一致する事象は平均し、repeatability に各事象とばらつき、平均の標準誤差を返す。不一致なら各事象を読む。
    途中で切れたパルス、高さの異なるパルス、三段の波形は shape で示し、levels と edges で個別の推定を返す。
    高さが異なる場合の周期は各パルスの中点の間隔。三段波形に共通の幅・周期・デューティはない。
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
    magnitude = np.max(np.abs(y))
    probe = y / magnitude if magnitude else y
    present, sensitivity = _scan_dwells(probe, 3)
    centred = probe - probe.mean()
    spike = np.max(centred ** 2) > .65 * (centred @ centred)
    changes_only = np.count_nonzero(np.diff(probe)) <= 2
    background = _continuous_background(probe) if present and not changes_only else None
    if not present or spike or background or (not changes_only and not _reject_coloured_null(probe, 2)):
        seen = (background or ("only a single spike" if spike else "a constant record" if not np.ptp(probe)
                               else "only noise or unsupported excursions"))
        raise ValueError(f"waveform_edges: no two plateau states: {seen}. "
                         f"The lowest scan threshold is {sensitivity * magnitude:.3g} in input units; "
                         "capture longer dwells or reduce the background.")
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
    rough_noise = np.median(np.abs(np.diff(z, n=2))) / (math.sqrt(6) * .67449)
    guide = z
    if rough_noise >= .035:
        from scipy.ndimage import median_filter

        guide = median_filter(z, size=5, mode="nearest")
    middle, short_shelves = _middle_dwells(guide, rough_noise)
    if middle.any():
        mid_level = np.median(guide[middle])
        neighbours = np.abs(guide - mid_level) <= min(.095, max(.035, 4 * rough_noise))
        middle = short_shelves & neighbours
        for a, b in _runs(neighbours):
            if b - a >= 6:
                middle[a:b] = True
    anchors, states, changes = _plateau_anchors(guide, middle if middle.any() else None)
    left, right = anchors[changes], anchors[changes + 1]
    directions = states[changes + 1] > states[changes]
    starts, stops = np.r_[0, right], np.r_[left + 1, t.size]
    dwell_states = np.r_[states[0], states[changes + 1]]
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
            raise ValueError("waveform_edges: the signal changes continuously without two flat plateau states. Capture both pulse dwells.")
    cores = [_dwell_indices(a, b) for a, b in zip(starts, stops, strict=True)]
    local = [_plateau_stats(z, core) for core in cores]
    levels = {}
    per_dwell = list(local)
    varying = False
    for state in state_ids:
        members = np.flatnonzero((dwell_states == state) & retained)
        if not members.size:
            continue
        pool = _plateau_stats(z, np.concatenate([cores[i] for i in members]))
        levels[state] = pool
        for i in members:
            centre, noise, stats, _ = local[i]
            local_error = 4 * noise / math.sqrt(stats["effective_samples"])
            pooled_error = 4 * pool[1] / math.sqrt(pool[2]["effective_samples"])
            if abs(centre - pool[0]) > max(.024, local_error + pooled_error, 2 * code / scale):
                varying = True
            else:
                per_dwell[i] = pool
    if clipped is not None and any(clipped[v[3]].any() for v in levels.values()):
        raise ValueError("waveform_edges: an ADC rail clips a plateau; reacquire with a wider input range")

    def level_error(state):
        centre, noise, stats, indices = state
        step = code if code or noise else np.diff(np.unique(y)).min()
        values = z[indices]
        se = noise / math.sqrt(stats["effective_samples"])
        quarter = max(1, values.size // 4)
        drift = abs(values[:quarter].mean() - values[-quarter:].mean()) / 2
        guard = abs(np.median(values) - centre) + max(0., drift - se)
        return scale * (3.75 * se + guard) + step / 2

    bounds = {state: _estimate(origin + scale * item[0], level_error(item)) for state, item in levels.items()}
    three_levels = state_ids.size == 3 and np.any(directions[:-1] == directions[1:])
    varying |= state_ids.size == 3 and not three_levels
    shape = ", ".join(label for condition, label in (
        (cut_start or cut_end, "truncated pulse"),
        (varying, "alternating or unequal pulse heights"),
        (three_levels, "three-level waveform")) if condition) or "two-level pulse"
    pad = np.maximum(2, right - left)
    first = np.maximum(starts[:-1], left - pad)
    last = np.minimum(stops[1:] - 1, right + pad)
    edges = []
    edge_data = []
    for i, (a, b) in enumerate(zip(first, last, strict=True)):
        before, after = per_dwell[i:i+2]
        swing = after[0] - before[0]
        if not retained[i:i+2].all() or abs(swing) <= max(3 * rough_noise, 1e-12):
            edges.append(None)
            edge_data.append(None)
            continue
        normalized = (z - before[0]) / swing
        noise = max(before[1], after[1], rough_noise) / abs(swing)
        rho = max(0., before[2]["lag1_correlation"], after[2]["lag1_correlation"])
        adc = code / (scale * abs(swing))
        common = max(level_error(before), level_error(after)) / (scale * abs(swing))
        # Keep an unresolved ADC gap in the level bounds only. / 未解像の ADC 刻みはレベル区間だけに含める。
        if not code:
            common = max(common if before[1] else 0., common if after[1] else 0.)
        edges.append(_edge_crossings(t, normalized, a, b, left[i], right[i], starts[i], stops[i + 1],
                                     noise, rho, common, adc))
        edge_data.append((normalized, noise, adc, common))
    count = sum(edge is not None for edge in edges)
    if not count and not (cut_start or cut_end):
        raise ValueError("waveform_edges: no complete crossings between plateau states; capture the full transition")
    names = ("rise_time", "fall_time", "width", "period", "duty", "overshoot", "undershoot",
             "rise_settling_time", "fall_settling_time")
    metrics = {name: [] for name in names}
    unavailable = {}
    if count < len(edges):
        unavailable["edges"] = "Some thresholds lack a crossing bracket. Capture the full transition at a higher sample rate."
    observed_edges = []
    for i, (rise, edge) in enumerate(zip(directions, edges, strict=True)):
        if edge is None:
            continue
        _, mid, exit_, transition = edge

        def add(key, timing):
            metrics[key].append((mid.value, timing))

        add("rise_time" if rise else "fall_time", transition)
        observed_edges.append(dict(direction="rise" if rise else "fall", time=float(mid.value),
                                   crossing=dict(value=float(mid.value), lower=float(mid.value - 3 * mid.se - mid.early),
                                                 upper=float(mid.value + 3 * mid.se + mid.late)),
                                   from_level=_estimate(origin + scale * per_dwell[i][0], level_error(per_dwell[i])),
                                   to_level=_estimate(origin + scale * per_dwell[i + 1][0],
                                                      level_error(per_dwell[i + 1])),
                                   duration=_timing_bounds(*transition, math.inf)))
        following = edges[i + 1] if i + 1 < len(edges) else None
        next_mid = following[1] if following is not None else None
        if not three_levels and rise and next_mid is not None and not directions[i + 1]:
            width = _distance(next_mid, mid)
            add("width", width)
            if i + 2 < len(edges) and edges[i + 2] is not None and directions[i + 2]:
                period = _distance(edges[i + 2][1], mid)
                add("period", period)
                ratio = width.value / period.value
                lo = max(0., width.value - width.early) / (period.value + period.late)
                hi = min(1., (width.value + width.late) / max(width.value, period.value - period.early))
                se = math.hypot(width.se, period.se * ratio) / period.value
                add("duty", _Timing(ratio, se, ratio - lo, hi - ratio))
        trace, noise, adc, common = edge_data[i]
        end_of_dwell = (next_mid.value if next_mid is not None else t[left[i + 1]]
                        if i + 1 < len(edges) else None)
        stop_time = t[-1] if end_of_dwell is None else mid.value + (end_of_dwell - mid.value) / 2
        stop = min(stops[i + 1], np.searchsorted(t, stop_time, side="right")) if cut_end else (
            np.searchsorted(t, stop_time, side="right"))
        start = np.searchsorted(t, min(exit_.value, mid.value - mid.early), side="left")
        if start >= stop:
            continue
        peak = start + np.argmax(trace[start:stop])
        excess = max(0.0, trace[peak] - 1)
        increments = np.abs(np.diff(trace[max(0, peak - 1):peak + 2]))
        # Allow for selection across the dwell, without relying on independent samples.
        # 滞留全体からの選択を、標本の独立性を仮定せずに見込む。
        tail = math.sqrt(2 * math.log(40 * (stop - start))) * noise
        destination_error = common
        error = tail + destination_error + adc / 2 + np.max(increments, initial=0) / 2
        peak_key = "overshoot" if rise else "undershoot"
        if clipped is not None and clipped[start:stop].any():
            unavailable[peak_key] = "An ADC rail clips the peak. Reacquire with a wider input range."
        else:
            add(peak_key, _Timing(excess, 0., error, error))
        start = np.searchsorted(t, mid.value, side="left") - 1
        local_swing = abs(per_dwell[i][0] - per_dwell[i + 1][0])
        source_error = level_error(per_dwell[i]) / (scale * local_swing)
        target_error = level_error(per_dwell[i + 1]) / (scale * local_swing)
        band_error = target_error + band * (source_error + target_error)
        if not adc:
            # An unresolved code gap in a quiet state bounds its level, not its measured deviation.
            # 静かな台地の未解像コード差はレベル区間だけに使い、観測偏差には含めない。
            if per_dwell[i + 1][1] == 0.:
                band_error = band * source_error if per_dwell[i][1] else 0.
        ringing_noise = rough_noise / local_swing
        settling = _ring_settling(t, trace, max(start, np.searchsorted(t, exit_.value) - 1), stop,
                                  band, ringing_noise, band_error + adc / 2)
        if settling is None:
            target = per_dwell[i + 1]
            corr = max(0., target[2]["lag1_correlation"])
            local_noise = max(ringing_noise, target[1] / local_swing) * math.sqrt((1 + corr) / (1 - corr))
            local_tail = math.sqrt(2 * math.log(40 * (stop - start))) * local_noise
            settling = _settling(t, trace, start, stop, band, local_tail + band_error + adc / 2,
                                 white_noise=local_noise, band_error=band_error + adc / 2)
        if settling is not None:
            add("rise_settling_time" if rise else "fall_settling_time", _distance(settling, mid))
    results = {name: _combine_events(items, 1. if name == "duty" else math.inf) for name, items in metrics.items()}
    if three_levels:
        for name in ("width", "period", "duty"):
            unavailable[name] = "The three-level waveform has no common two-state pulse timing."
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
        splits = np.flatnonzero(np.diff([v[0] for v in ordered]) > max(.025, 4 * rough_noise)) + 1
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
                edges=observed_edges, unavailable=unavailable,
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


def _require_tone(y, samples, frequency, trials, grid_step=0.):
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
        if projected @ projected > energy * _projection_threshold(y.size, basis.shape[1], trials, .004):
            return
    if grid_step:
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
        if np.any(numerator > energy * determinant * _projection_threshold(y.size, 2, trials, .004)):
            return
        nyquist_norm = y.size - shape[nfft // 2].real ** 2 / y.size
        if spectrum[-1].real ** 2 > energy * nyquist_norm * _projection_threshold(y.size, 1, trials, .004):
            return
    raise ValueError("waveform_harmonics: no measurable tone above the 1% white-noise detection threshold; "
                     "capture more periods or reduce the background")


def waveform_harmonics(signal, *, rate: float, harmonic_count: int = 5, fundamental_hz: float | None = None):
    """Fit sampled harmonics and distortion for fractional periods. / 非整数周期の高調波とひずみを測る。

    Pass a finite uniformly sampled signal and its rate in Hz. First
    screen for tone presence with a familywise 1% false-alarm bound
    under independent Gaussian noise. By default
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
