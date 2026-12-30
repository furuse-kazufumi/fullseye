# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Calibration and comparison of industrial records. / 工業波形の校正と比較。"""

from __future__ import annotations

import math
from collections import deque
from typing import Literal

import numpy as np

from backend_safe import require_int_param, require_positive_finite
from reprconv import _arr, _n2

__all__ = ["waveform_envelope_check", "scale_sensor_signal", "align_signals"]

_CLOCK_PRECISION_REASON = ("Timestamp rounding is too large compared with the sample period. "
                           "Use elapsed seconds from integer device ticks by subtracting the starting tick first.")


def _clock_is_coarse(start, end, period):
    """Reject clocks with fewer than 32 float steps per sample. / 標本周期あたり浮動小数点の刻みが32未満の時計を拒む。"""
    return math.ulp(float(max(abs(start), abs(end)))) > period / 32


def _same_time(a, b, period):
    """Compare timestamps within a millionth of a tick plus rounding. / 刻みの百万分の一と丸め幅で時刻を比較する。"""
    rounding = np.abs(np.spacing(a)) / 2 + np.abs(np.spacing(b)) / 2
    return (a == b) | (np.abs(a - b) < period * 1e-6 + rounding)


def _neighbor_indices(x, query):
    """Find the two neighbors, clamped at support ends. / 両隣の標本を取得し、端では範囲内に収める。"""
    right = np.searchsorted(x, query)
    return np.maximum(right - 1, 0), np.minimum(right, x.size - 1)


def _require_real(columns, name):
    """Reject masked or complex inputs before conversion. / 変換前にマスク付きや複素数の入力を拒む。"""
    if any(np.ma.is_masked(column) or np.iscomplexobj(column) for column in columns):
        raise ValueError(f"{name}: expected unmasked real pairs")


def _axis_steps(x, name):
    """Validate coordinates and return spacings. / 座標を検査して標本間隔を返す。"""
    if x.ndim != 1 or x.size < 2 or not math.isfinite(float(x[-1]) - float(x[0])):
        raise ValueError(f"{name}: need at least two strictly increasing coordinates over a finite span")
    steps = np.diff(x)
    if np.any(steps <= 0):
        if np.any(steps == 0):
            raise ValueError(f"{name}: coordinates must strictly increase. "
                             "Timestamp rounding can collapse samples. Use elapsed seconds from integer device ticks.")
        raise ValueError(f"{name}: coordinates must strictly increase")
    return steps


def _pairs(value, name):
    """Read the shared pairs representation. / 共通の pairs 形式を読む。"""
    columns = value if isinstance(value, tuple) and len(value) == 2 else (value,)
    _require_real(columns, name)
    x, y = _n2(value, name).T
    return x, y


def _scalar(value, name, op):
    """Read a finite signed scalar. / 有限な符号付きスカラーを得る。"""
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{op}: {name} must be a finite scalar") from None
    if not math.isfinite(value):
        raise ValueError(f"{op}: {name} must be a finite scalar")
    return value


def _positive(value, name, op, *, zero=False):
    return require_positive_finite(value, name, op, allow_zero=zero)


def _bounded_minimum(cost, left, right, tolerance):
    """Golden-section search in a local bracket. / 局所区間で黄金分割探索する。"""
    ratio = (math.sqrt(5) - 1) / 2
    a, b = right - ratio * (right - left), left + ratio * (right - left)
    fa, fb = cost(a), cost(b)
    while right - left > tolerance and left < a < b < right:
        if fa <= fb:
            right, b, fb = b, a, fa
            a = right - ratio * (right - left)
            fa = cost(a)
        else:
            left, a, fa = a, b, fb
            b = left + ratio * (right - left)
            fb = cost(b)
    return a if fa <= fb else b


def _shifted_trace(x, y, grid, template, limit):
    """Fit a constant axis offset by mean absolute error. / 平均絶対誤差で一定の軸ずれを求める。"""
    def cost(shift):
        return float(np.mean(np.abs(np.interp(grid + shift, x, y) - template)))

    if limit == 0:
        return 0.0, np.interp(grid, x, y)
    trials = np.linspace(-limit, limit, 65)
    best = min(range(trials.size), key=lambda i: (cost(trials[i]), abs(trials[i])))
    left, right = trials[max(0, best - 1)], trials[min(trials.size - 1, best + 1)]
    fit = _bounded_minimum(cost, left, right, limit * 1e-8)
    shift = float(min((trials[best], fit), key=lambda s: (cost(s), abs(s))))
    return shift, np.interp(grid + shift, x, y)


def _inspection_samples(x, y, grid, sampled, shift, period):
    """Include interior knots of both piecewise-linear traces. / 両方の区分線形波形の内側の節点を含める。"""
    knots = x - shift
    left, right = _neighbor_indices(grid, knots)
    nearest = np.where(knots - grid[left] <= grid[right] - knots, left, right)
    matches = _same_time(knots, grid[nearest], period)
    off_grid = ~matches
    inside = off_grid & (knots > grid[0]) & (knots < grid[-1])
    axis = np.union1d(grid, knots[inside])
    if axis.size == grid.size:
        axis, measured = grid, sampled.copy()
    else:
        measured = np.interp(axis + shift, x, y)
    measured[np.searchsorted(axis, grid[nearest[matches]])] = y[matches]
    measured[np.searchsorted(axis, knots[inside])] = y[inside]
    return axis, measured


def _envelope_curvature(grid, template):
    """Estimate local quadratic coefficients and their roundoff. / 局所二次係数と丸め幅を推定する。"""
    steps = np.diff(grid)
    slope = np.diff(template) / steps
    curvature = np.abs(np.diff(slope)) / (steps[:-1] + steps[1:])
    ulp = np.abs(np.spacing(template))
    rounding = (ulp[:-2] + ulp[1:-1] + ulp[2:]) / (steps[:-1] * steps[1:])
    curved = np.where(curvature > rounding, curvature + rounding, 0.0)
    return np.maximum(np.r_[curved[0], curved], np.r_[curved, curved[-1]])


def _chord_weight(knots, axis, period):
    """Return the quadratic chord-error multiplier. / 二次曲線の弦誤差の係数を返す。"""
    lo, hi = _neighbor_indices(knots, axis)
    left, right = axis - knots[lo], knots[hi] - axis
    weight = np.maximum(0.0, left * right)
    # Exact matches already have zero weight. / 時刻が完全に一致すれば係数は既にゼロ。
    tolerance = period * 1e-6 + np.spacing(max(abs(knots[0]), abs(knots[-1])))
    near = np.flatnonzero((weight > 0) & ((left < tolerance) | (right < tolerance)))
    coincident = _same_time(axis[near], knots[lo[near]], period) | _same_time(axis[near], knots[hi[near]], period)
    weight[near[coincident]] = 0.0
    return weight, lo


def waveform_envelope_check(good, candidate, *, axis_key: str = "time", max_shift: float = 0.0,
                            false_alarm_target: float = 0.1, fit_count: int | None = None,
                            max_gap: float | None = None, adc_step: float = 0.0):
    """Compare an industrial trace to a band learned from accepted records. / 良品の波形から許容帯を作る。

    Pass a table with an increasing axis column and one numeric column per
    good trace, in independent acquisition order. CSV tables with a columns
    mapping are accepted. Candidate is (axis, value) pairs; the axis can be
    time or stroke. Positive shift means the candidate feature arrives later.
    The first fit_count traces (default half) form a pointwise median template.
    Align this subset once and recompute the median. On a fixed interior grid,
    align each remaining trace by bounded mean absolute error and calibrate
    the band half-width using the split-conformal rank ceil((m+1)*(1-alpha))
    of their maximum absolute residuals. For every record, score both the
    reference grid and the aligned record's interior sample positions against
    the interpolated template. Match the acquisition grids for the rank
    bound. Between different grids the band includes a local chord-error
    allowance estimated from the reference's quadratic curvature.
    With separate grids and a zero calibrated half-width, adc_step adds one
    caller-supplied ADC step in the input value units (default zero).
    The right endpoint closes the last hold
    interval. Returns pass, fail, or cannot_tell, with signed sides and positive
    peak excess for sampled intervals outside the band.
    Candidate and reference coverage must be continuous over the shift search.
    Timestamps within one millionth of the median reference tick plus their
    rounding are treated as equal. A sample interval exceeding max_gap (default 1.5 times the median
    reference spacing, in axis units) is treated as missing support.
    If floating-point rounding exceeds one thirty-second of a sample
    spacing, the comparison gives cannot_tell. For time, subtract the
    starting tick in integer device ticks, then convert elapsed ticks to seconds.
    A nonzero max_shift can absorb a timing fault. Keep it at zero for
    absolute timing. unaligned_peak_excess compares the raw trace with the
    same band for diagnosis, in the input unit. It has no separate calibration.

    Read the reachable false_alarm_bound and summary first, then the band
    result. The false alarm target applies on average over calibration sets and
    exchangeable good candidates. A particular band can have a different
    rate, for example 2% to 24% for a 10% target. Check the band on unseen
    good parts. A 10% target needs at least nine independent calibration
    curves after fitting (use fit_count=1 with ten total). If the target
    is out of reach, use the widest finite calibrated band and return its
    reachable false_alarm_bound with target_met=False. With no calibration
    traces, return the template and observed deviation if possible, with
    status=cannot_tell and a null rate. Too little interior support or
    insufficient candidate coverage also gives cannot_tell.
    同じ軸上の各良品を列で渡し、候補は座標と値の対で渡す。前半の中央値を基準に
    一定のずれだけを合わせ、後半の最大残差の順序統計量で帯を決める。交換可能な良品を
    仮定した校正セット全体での平均的な誤報上限。先頭の false_alarm_bound と summary を確認する。
    目標10%でも個々の帯では例えば2〜24%になりうる。
    別の良品で帯ごとの誤報率を検証する。10%には適合用とは別に校正用が9本以上必要（全10本なら fit_count=1）。
    本数不足時は有限な最大幅と到達可能な false_alarm_bound、target_met=False を返す。
    校正用がなければ可能な範囲で基準波形と観測偏差を返し、判定不能・誤報上限は null とする。
    順位の保証には取得格子をそろえる。異なる格子では基準の局所二次曲率から弦誤差を見込む。
    格子が異なり校正半幅がゼロの場合、adc_step で指定した1カウント分を入力値の単位で加える。既定値はゼロ。
    基準格子に加え、各記録の格子間の標本も検査する。右端は最後の保持区間を閉じる。
    時刻は基準の刻みの百万分の一と丸め幅の範囲で一致とみなす。
    丸めの刻みが標本間隔の32分の1を超えると判定不能。整数の機器ティックから開始値を引き、経過秒に換算する。
    軸の不足では判定不能。欠測の補間や軸の局所的な伸縮は扱わない。
    最大間隔を超す欠測を拒否する。絶対時刻を検査する場合は max_shift をゼロにする。
    """
    from dsp import signal_level_intervals

    op = "waveform_envelope_check"
    limit = _positive(max_shift, "max_shift", op, zero=True)
    adc_step = _positive(adc_step, "adc_step", op, zero=True)
    alpha = _positive(false_alarm_target, "false_alarm_target", op)
    if alpha >= 1:
        raise ValueError(f"{op}: false_alarm_target must be less than one")
    if not isinstance(good, dict) or not isinstance(good.get("columns", good), dict):
        raise ValueError(f"{op}: good must be a table with one column per trace")
    columns = good.get("columns", good)
    if not isinstance(axis_key, str) or axis_key not in columns:
        raise ValueError(f"{op}: axis_key must name the reference axis column")
    _require_real(columns.values(), op)
    x = _arr(columns[axis_key], op)
    x_steps = _axis_steps(x, op)
    period = np.median(x_steps)
    gap = 1.5 * period if max_gap is None else _positive(max_gap, "max_gap", op)
    traces = [_arr(y, op) for key, y in columns.items() if key != axis_key]
    if any(row.shape != x.shape for row in traces):
        raise ValueError(f"{op}: each reference trace must match the reference axis length")
    cx, cy = _pairs(candidate, op)
    cx_steps = _axis_steps(cx, op)
    for source, steps in ((x, x_steps), (cx, cx_steps)):
        if _clock_is_coarse(source[0], source[-1], min(period, steps.min())):
            return dict(status="cannot_tell", reason=_CLOCK_PRECISION_REASON)
    n = len(traces)
    fit_n = max(1, n // 2) if fit_count is None else require_int_param(fit_count, "fit_count", op, minimum=1)
    if not n:
        return dict(false_alarm_bound=None, status="cannot_tell",
                    reason="False alarm rate unavailable. Supply independent good traces for fitting and calibration.",
                    good_count=0, calibration_count=0, false_alarm_target=alpha, target_met=False,
                    min_false_alarm_bound=None)
    fit_n = min(fit_n, n)
    m = n - fit_n
    requested_rank = m + 1 - math.floor((m + 1) * alpha)
    rank = min(m, requested_rank)
    target_met = requested_rank <= m
    min_bound = 1 / (m + 1) if m >= 1 else None
    keep, grid = slice(None), x
    if limit:
        left, right = x[0] + limit, x[-1] - limit
        keep = ((x >= left) | _same_time(x, left, period)) & ((x <= right) | _same_time(x, right, period))
        grid = x[keep]
    if limit > (x[-1] - x[0]) / 4 or grid.size < 3:
        return dict(status="cannot_tell", reason="Insufficient interior axis for the allowed shift")
    start, end = grid[0] - limit, grid[-1] + limit
    if ((cx[0] > start and not _same_time(cx[0], start, period))
            or (cx[-1] < end and not _same_time(cx[-1], end, period))):
        return dict(status="cannot_tell", reason="Candidate has incomplete coverage; reacquire across the full shift range")
    for name, coords, steps in (("Reference", x, x_steps), ("Candidate", cx, cx_steps)):
        wide = np.flatnonzero(steps > gap)
        before, after = coords[wide], coords[wide + 1]
        inside = ((before < end) & (after > start) & ~_same_time(before, end, period)
                  & ~_same_time(after, start, period))
        if np.any(inside & ~_same_time(after, before + gap, period)):
            return dict(status="cannot_tell", reason=f"{name} has a gap; reacquire on a continuous grid covering the inspection axis")
    initial = np.median(np.asarray(traces[:fit_n])[:, keep], axis=0)
    template = initial
    if limit:
        template = np.median([_shifted_trace(x, row, grid, initial, limit)[1]
                              for row in traces[:fit_n]], axis=0)
    separate_grids = not np.array_equal(cx, x)
    curvature = _envelope_curvature(grid, template) if limit or separate_grids else None

    def inspect(coords, row, sampled, shift):
        axis, measured = _inspection_samples(coords, row, grid, sampled, shift, period)
        expected = template if axis is grid else np.interp(axis, grid, template)
        reference_weight, left = _chord_weight(grid, axis, period)
        measured_weight, _ = _chord_weight(coords - shift, axis, period)
        allowance = curvature[np.minimum(left, curvature.size - 1)] * (reference_weight + measured_weight)
        # Round the estimated chord allowance outward, keeping zero exactly zero. / 弦誤差の見積もりを広げ、ゼロ幅は保つ。
        allowance *= 1 + 64 * math.sqrt(np.finfo(float).eps)
        if shift:
            # Transport clock roundoff by the local slope during registration. / 位置合わせによる時刻の丸め幅を局所勾配で伝播する。
            slopes = np.abs(np.diff(template) / np.diff(grid))
            right = np.searchsorted(grid, axis, side="right") - 1
            slope = np.maximum(slopes[np.minimum(left, slopes.size - 1)], slopes[np.minimum(right, slopes.size - 1)])
            allowance += slope * (np.abs(np.spacing(axis + shift)) + np.abs(np.spacing(axis)) + abs(np.spacing(shift)))
        return axis, measured, expected, allowance

    scores = []
    for row in traces[fit_n:]:
        measured, expected, allowance = row, template, 0.0
        if limit:
            shift, measured = _shifted_trace(x, row, grid, template, limit)
            if shift:
                _, measured, expected, allowance = inspect(x, row, measured, shift)
        scores.append(max(0.0, np.max((np.abs(measured - expected) - allowance)[:-1])))
    if not np.isfinite(scores).all():
        raise ValueError(f"{op}: values exceed the supported numeric range")
    axis, measured, expected, allowance, shift = grid, cy, template, 0.0, 0.0
    if limit or separate_grids:
        shift, measured = _shifted_trace(cx, cy, grid, template, limit)
        if shift or separate_grids:
            axis, measured, expected, allowance = inspect(cx, cy, measured, shift)
    if not m:
        deviation = measured - expected
        if not np.isfinite(deviation).all():
            raise ValueError(f"{op}: values exceed the supported numeric range")
        return dict(false_alarm_bound=None, status="cannot_tell",
                    reason="False alarm rate unavailable. Reserve independent good traces for calibration.",
                    good_count=n, fit_count=fit_n, calibration_count=0, false_alarm_target=alpha, target_met=False,
                    min_false_alarm_bound=None, axis=axis.copy(), aligned=measured.copy(),
                    template=expected, shift=shift, max_abs_deviation=float(np.max(np.abs(deviation[:-1]))))
    radius = float(np.partition(scores, rank - 1)[rank - 1])
    adc_allowance = adc_step if separate_grids and radius == 0 else 0.0
    allowance = allowance + adc_allowance
    lower, upper = expected - (radius + allowance), expected + (radius + allowance)
    if not np.isfinite(lower).all() or not np.isfinite(upper).all():
        raise ValueError(f"{op}: values exceed the supported numeric range")
    intervals = []
    for sign, left, right in ((1, measured, upper), (-1, lower, measured)):
        excess = left - right
        if not np.isfinite(excess).all():
            raise ValueError(f"{op}: values exceed the supported numeric range")
        if not np.any(excess[:-1] > 0):
            continue
        runs = signal_level_intervals((axis, excess), upper=0)
        intervals.extend(dict(start=float(start), end=float(end), side=sign, peak_excess=float(peak))
                         for start, end, peak in zip(runs["start"], runs["end"], runs["peak"], strict=True))
    if limit:
        raw, raw_template, raw_allowance = np.interp(grid, cx, cy), template, 0.0
        if separate_grids:
            _, raw, raw_template, raw_allowance = inspect(cx, cy, raw, 0.0)
        raw_width = radius + (raw_allowance + adc_allowance)
        unaligned_peak = float(max(0, np.max(raw[:-1] - (raw_template + raw_width)[:-1]),
                                   np.max((raw_template - raw_width)[:-1] - raw[:-1])))
        if not math.isfinite(unaligned_peak):
            raise ValueError(f"{op}: unaligned values exceed the supported numeric range")
    else:
        unaligned_peak = max((event["peak_excess"] for event in intervals), default=0.0)
    bound = (m + 1 - rank) / (m + 1)
    status = "fail" if intervals else "pass"
    summary = f"Reachable false alarm bound {bound:.1%} on average across calibrations. Band result: {status}."
    return dict(false_alarm_bound=bound, summary=summary, status=status,
                intervals=sorted(intervals, key=lambda row: row["start"]),
                axis=axis.copy() if axis is x else axis,
                aligned=measured.copy() if measured is cy else measured,
                template=expected, lower=lower, upper=upper, shift=shift,
                unaligned_peak_excess=unaligned_peak, min_false_alarm_bound=min_bound,
                half_width=radius, fit_count=fit_n, calibration_count=m, false_alarm_target=alpha,
                target_met=target_met,
                reason=None if target_met else
                f"Reachable false alarm bound {bound:.1%}. Supply more independent calibration traces to meet the target.")


def _stuck_mask(t, x, in_range, duration, tolerance, period):
    """Flag all samples in any qualifying flat window. / 平坦な窓に含まれる標本を全て示す。"""
    low, high = deque(), deque()
    left_edges = np.arange(x.size)
    left = 0
    for right, value in enumerate(x):
        if not in_range[right]:
            low.clear()
            high.clear()
            left = right + 1
            continue
        while low and x[low[-1]] >= value:
            low.pop()
        while high and x[high[-1]] <= value:
            high.pop()
        low.append(right)
        high.append(right)
        while True:
            bottom, top = x[low[0]], x[high[0]]
            if top - bottom <= tolerance:
                break
            left = min(low[0], high[0]) + 1
            if low[0] < left:
                low.popleft()
            if high[0] < left:
                high.popleft()
        left_edges[right] = left
    starts = t[left_edges]
    ending = np.flatnonzero(left_edges < np.arange(t.size))
    elapsed = t[ending] - starts[ending]
    with np.errstate(over="ignore"):
        deadline = starts[ending] + duration
    qualifies = (elapsed >= duration) | (np.isfinite(deadline)
                                          & _same_time(t[ending], deadline, period))
    ending = ending[qualifies]
    changes = np.zeros(x.size + 1, dtype=int)
    np.add.at(changes, left_edges[ending], 1)
    changes[ending + 1] -= 1
    return np.cumsum(changes[:-1]) > 0


def scale_sensor_signal(pairs, *, unit: str, output_low: float, output_high: float,
                        mode: Literal["4-20ma", "0-10v", "two-point"] = "4-20ma",
                        input_low: float | None = None, input_high: float | None = None,
                        broken_below: float | None = None, stuck_duration: float | None = None,
                        stuck_tolerance: float = 0.0, input_uncertainty: float = 0.0):
    """Convert readings to engineering units and label faults. / 入力を工学単位に換算し異常を示す。

    Use (seconds, reading) pairs. Presets take numeric mA or V; two-point
    mode requires increasing input endpoints. A reversed output span is
    allowed. A reading below broken_below is broken_wire (default below
    3.6 mA in the current preset). The voltage and custom modes require an
    explicit threshold to diagnose a break. Equality is below_range at that
    threshold, and in range at calibration endpoints. A stuck window is
    in range throughout, spans at least stuck_duration seconds and has
    peak-to-peak input <= stuck_tolerance on the supplied readings. The
    timer treats timestamps within one millionth of the median sample
    period plus their rounding as equal. Use well-conditioned calibration
    endpoints. When they cancel in floating point and lose accuracy at
    the high input endpoint, the calibration is refused.
    A rounding step above one thirty-second of the shortest sample
    spacing raises ValueError. Subtract the starting tick in integer
    device ticks, then convert elapsed ticks to seconds.
    Stuck detection requires an operating condition
    in which a flat trace is abnormal. Disable it with duration=None.
    Returns values (out-of-range extrapolations, broken wires null), status
    per row, and lower/upper limits propagating a symmetric input error
    bound with an exact affine calibration. Use a continuous, gap-free trace
    when detecting stuck intervals. This is threshold-based fault indication.
    An open wire floating above the threshold can appear in range. Use
    hardware open-wire diagnostics for that failure mode.
    断線しきい値、範囲外、指定時間以上の平坦な区間を区別する。電圧と任意の二点
    校正では断線しきい値が必要。断線の換算値は null、範囲外は外挿する。
    平坦が異常な工程でのみ固着判定を有効にする。誤差幅は入力の誤差を線形に伝播する。
    時刻は標本の中央値の刻みの百万分の一と丸め幅の範囲で一致とみなす。
    浮動小数点の桁落ちで入力上端の換算精度を失う校正端点は拒む。
    時刻の丸め幅が標本周期に近い場合、整数の機器ティックから開始値を引き、経過秒に換算してから浮動小数点にする。
    丸めの刻みが最短標本間隔の32分の1を超えると例外にする。
    入力が範囲内に浮いた断線はこの判定では検出できない。
    """
    op = "scale_sensor_signal"
    t, x = _pairs(pairs, op)
    steps = _axis_steps(t, op)
    if _clock_is_coarse(t[0], t[-1], steps.min()):
        raise ValueError(f"{op}: {_CLOCK_PRECISION_REASON}")
    if not isinstance(unit, str) or not unit.strip():
        raise ValueError(f"{op}: supply a nonempty engineering unit")
    out_low, out_high = (_scalar(output_low, "output_low", op), _scalar(output_high, "output_high", op))
    if mode == "two-point":
        lo, hi = (_scalar(input_low, "input_low", op), _scalar(input_high, "input_high", op))
    elif mode in ("4-20ma", "0-10v") and input_low is None and input_high is None:
        lo, hi = (4.0, 20.0) if mode == "4-20ma" else (0.0, 10.0)
        if mode == "4-20ma" and broken_below is None:
            broken_below = 3.6
    else:
        raise ValueError(f"{op}: use a preset without input endpoints, or use two-point")
    if not lo < hi or not math.isfinite(hi - lo) or out_low == out_high:
        raise ValueError(f"{op}: calibration needs increasing input endpoints and distinct outputs")
    broken = np.zeros(x.size, dtype=bool)
    if broken_below is not None:
        cut = _scalar(broken_below, "broken_below", op)
        if cut >= lo:
            raise ValueError(f"{op}: broken_below must be lower than input_low")
        broken = x < cut
    tolerance = _positive(stuck_tolerance, "stuck_tolerance", op, zero=True)
    uncertainty = _positive(input_uncertainty, "input_uncertainty", op, zero=True)
    span = hi - lo
    gain = (out_high - out_low) / span
    check_high = out_low + gain * span
    if gain == 0 or not math.isfinite(gain) or not math.isfinite(check_high):
        raise ValueError(f"{op}: calibration exceeds the supported numeric range")
    # Keep roughly half the significant bits at the endpoint. / 端点の有効桁をおおむね半分以上保つ。
    zero_rounding = math.ulp(out_low) if out_high == 0 else 0.0
    if not math.isclose(check_high, out_high, rel_tol=math.sqrt(math.ulp(1.0)), abs_tol=zero_rounding):
        raise ValueError(f"{op}: calibration endpoints cancel in floating point. Use a less extreme output offset.")
    with np.errstate(over="ignore", invalid="ignore"):
        y = out_low + gain * (x - lo)
        radius = abs(gain) * uncertainty
        lower, upper = y - radius, y + radius
    if not np.isfinite([lower[~broken], upper[~broken]]).all() or not math.isfinite(gain + radius):
        raise ValueError(f"{op}: calibration exceeds the supported numeric range")
    below, above = x < lo, x > hi
    stuck = np.zeros(x.size, dtype=bool)
    if stuck_duration is not None:
        duration = _positive(stuck_duration, "stuck_duration", op)
        stuck = _stuck_mask(t, x, ~(below | above), duration, tolerance, np.median(steps))
    status = np.select([broken, below, above, stuck], ["broken_wire", "below_range", "above_range", "stuck"],
                       default="ok")
    return dict(time=t, unit=unit, gain=gain, uncertainty=radius, status=status.tolist(),
                value=[None if flag else float(v) for flag, v in zip(broken, y, strict=True)],
                lower=[None if flag else float(v) for flag, v in zip(broken, lower, strict=True)],
                upper=[None if flag else float(v) for flag, v in zip(broken, upper, strict=True)])


def _check_clock(x, rate, allow_all_gaps):
    """Validate the sample steps before allocating a grid. / 格子を確保する前に標本間隔を検査する。"""
    steps = _axis_steps(x, "align_signals") * rate
    if _clock_is_coarse(x[0], x[-1], 1 / rate):
        raise ValueError(f"align_signals: {_CLOCK_PRECISION_REASON}")
    if not np.isfinite(steps).all():
        raise ValueError("align_signals: coordinates must lie on the declared sample clock")
    before, after = x[:-1], x[1:]
    rounding = (np.abs(np.spacing(before)) / 2 + np.abs(np.spacing(after)) / 2) * rate + math.ulp(1.0)
    adjacent = np.abs(steps - 1) <= 0.01 + rounding
    if np.any((steps < 1) & ~adjacent):
        raise ValueError("align_signals: coordinates must lie on the declared sample clock")
    has_adjacent = adjacent.any()
    if not has_adjacent and not allow_all_gaps:
        raise ValueError("align_signals: no adjacent samples on declared sample clock; check seconds and rates")
    # Retain actual timestamps, including a small clock rate offset across gaps. / 欠測の前後も微小なずれを含む実時刻を保つ。
    relative_cadence = np.median(steps[adjacent]) if has_adjacent else 1.0
    steps, rounding = steps[~adjacent], rounding[~adjacent]
    nominal, fitted = np.rint(steps), np.rint(steps / relative_cadence)
    # With jitter, accept a uniquely implied integer tick count. / ジッタがあっても刻み数を一意に求められれば許容する。
    fewest = np.ceil((steps - rounding) / 1.01)
    most = np.floor((steps + rounding) / 0.99)
    unique_count = (fewest == most) & (fewest >= 2)
    nominal_match = (nominal >= 2) & (np.abs(steps - nominal) <= 0.01 + rounding)
    fitted_match = (fitted >= 2) & (np.abs(steps - fitted * relative_cadence) <= 0.01 * relative_cadence + rounding)
    if not (nominal_match | fitted_match | unique_count).all():
        raise ValueError("align_signals: coordinates must lie on the declared sample clock")


def _align_channel(x, y, grid, rate):
    """Interpolate only on adjacent input samples. / 隣接した入力標本間だけを補間する。"""
    right = np.searchsorted(x, grid)
    hi, lo = np.minimum(right, x.size - 1), np.maximum(right - 1, 0)
    valid = ((x[hi] == grid)
             | ((right > 0) & (right < x.size) & (x[hi] - x[lo] < 1.5 / rate)))
    measured = np.interp(grid, x, y)
    nearest = np.where(np.abs(grid - x[lo]) <= np.abs(x[hi] - grid), lo, hi)
    snap = ~valid & _same_time(x[nearest], grid, 1 / rate)
    measured[snap] = y[nearest[snap]]
    valid |= snap
    if not np.isfinite(measured[valid]).all():
        raise ValueError("align_signals: interpolation exceeds the supported numeric range")
    return [float(v) if keep else None for v, keep in zip(measured, valid, strict=True)], valid


def align_signals(a, b, *, rate_a: float, rate_b: float, target_rate_hz: float | None = None,
                  bandwidth_a: float | None = None, bandwidth_b: float | None = None,
                  allow_all_gaps: bool = False):
    """Place two sampled records on a shared seconds grid. / 二つの記録を共通の時刻格子に置く。

    Each input is (seconds, value) pairs on its declared clock. Omit missing
    samples so gaps appear as integer steps on that clock. Rates are in Hz.
    Adjacent intervals may differ from the declared period by up to 1%
    plus timestamp rounding. Across a gap, accept a span with a unique
    whole number of ticks within that per-tick tolerance. Also accept
    spans within 1% of one tick of a whole multiple of the declared or
    median observed adjacent period, plus timestamp rounding.
    Each channel needs an adjacent pair to check the units. Only set
    allow_all_gaps when the units and clock are independently verified.
    Supply timestamps already expressed in shared seconds. The operator
    does not estimate the offset or relative rate between two clocks.
    The grid starts at the earlier first sample and uses target_rate_hz
    (default the faster input rate). It stops at or before the latest input.
    If rounding exceeds one thirty-second of an input or output sample
    period, use elapsed seconds from integer device ticks. Subtract the
    starting tick before converting to seconds.
    a_end_offset_s and b_end_offset_s report source time beyond the grid.
    Interpolate linearly only between
    adjacent input samples. At a gap or support boundary, a sample within
    one millionth of the channel's sample period plus timestamp rounding
    supplies the value. Other points outside support and inside gaps
    return null plus a false validity flag. This interpolation approximates intersample
    values and performs no anti-alias filtering. For each lowered rate,
    Nyquist risk is reported as alias_risk, band_within_nyquist or unknown
    depending on the caller's declared highest occupied frequency. Apply
    anti-alias filtering before relying on a downsampled trace.
    欠測の行は省き、隣接した標本間だけ補間する。欠測は null と無効フラグで表す。
    低い標本化周波数では入力帯域の申告値から折り返しの危険を返す。
    補間はアンチエイリアス処理を行わず、標本間の値は近似である。
    共通の秒時刻を使う。二つの時計間のオフセットと相対速度は推定しない。
    欠測と軸の端では、刻みの百万分の一と丸め幅の範囲で
    時刻を一致とみなす。それ以外の時刻範囲外は無効とし、格子の末尾を越えた時間を返す。
    隣接標本は指定周期の1%と丸め幅まで許容する。欠測区間は同じ刻みごとの許容幅で
    回数が一意の場合、または指定・観測周期の整数倍から1周期の1%と丸め幅以内なら受け付ける。
    入出力で丸めの刻みが標本周期の32分の1を超える場合は拒む。整数の機器ティックから開始値を引き、経過秒に換算する。
    """
    op = "align_signals"
    xa, ya = _pairs(a, op)
    xb, yb = _pairs(b, op)
    ra = _positive(rate_a, "rate_a", op)
    rb = _positive(rate_b, "rate_b", op)
    if not isinstance(allow_all_gaps, (bool, np.bool_)):
        raise ValueError(f"{op}: allow_all_gaps must be boolean")
    _check_clock(xa, ra, allow_all_gaps)
    _check_clock(xb, rb, allow_all_gaps)
    rate = max(ra, rb) if target_rate_hz is None else _positive(target_rate_hz, "target_rate_hz", op)
    start, end = min(xa[0], xb[0]), max(xa[-1], xb[-1])
    if _clock_is_coarse(start, end, 1 / rate):
        raise ValueError(f"{op}: {_CLOCK_PRECISION_REASON}")
    size = (end - start) * rate
    if not math.isfinite(size) or size >= 1_000_000:
        raise ValueError(f"{op}: shared grid must contain at most one million samples")
    last = math.floor(size)
    if start + (last + 1) / rate <= end:
        last += 1
    if last >= 1_000_000:
        raise ValueError(f"{op}: shared grid must contain at most one million samples")
    grid = start + np.arange(last + 1) / rate
    grid = grid[grid <= end]
    if np.any(np.diff(grid) <= 0):
        raise ValueError(f"{op}: clock origin cannot represent the target spacing")
    av, am = _align_channel(xa, ya, grid, ra)
    bv, bm = _align_channel(xb, yb, grid, rb)
    states = []
    for key, original, band in (("a", ra, bandwidth_a), ("b", rb, bandwidth_b)):
        if band is not None:
            band = _positive(band, f"bandwidth_{key}", op, zero=True)
        if rate >= original:
            state = "not_downsampled"
        elif band is None:
            state = "unknown"
        else:
            state = "alias_risk" if band >= rate / 2 else "band_within_nyquist"
        states.append(state)
    offsets = [max(0.0, float(x[-1] - grid[-1])) for x in (xa, xb)]
    return dict(time=grid, a=av, b=bv, valid_a=am, valid_b=bm, rate=rate,
                a_end_offset_s=offsets[0], b_end_offset_s=offsets[1],
                alias_a=states[0], alias_b=states[1])
