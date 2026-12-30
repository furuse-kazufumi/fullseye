# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Compare a machine's recordings and measure an air leak. / 機械音を比較し、空気漏れを測る。"""

import argparse
import warnings
from pathlib import Path
from time import perf_counter

import numpy as np

import fullseye as fs
from grind import ae_band_power

RATE = 8000
REF_PA = 20e-6
TONE_HZ = 930
SAMPLES = np.arange(4 * RATE)
BAND_CENTERS = np.arange(200, 1210, 10)
TONE_BAND = int(np.searchsorted(BAND_CENTERS, TONE_HZ))
MACHINE_BANDS = dict(rate=RATE, edges_hz=np.r_[BAND_CENTERS - 5, BAND_CENTERS[-1] + 5])
NOISE_RMS = 0.065
HISS_BAND = (1600, 2800)
HISS_WINDOW = 256
CHANGE_MEANING = "Relative change of the band; a common shift can be gain or broadband noise."


def _db(power):
    """Convert Pa² to dB SPL with a finite display floor. / Pa² を有限下限付きの dB SPL に換算する。"""
    return 10 * np.log10(np.maximum(power / REF_PA**2, 1e-12))


def _bands_suggest_rate_mismatch(before_db, after_db, edges):
    """Check for a shared shift in prominent bands. / 目立つ帯域が同じ周波数比でずれたか調べる。"""
    peaks = []
    for levels in (before_db, after_db):
        # Use interior peaks above the band median. / 帯域レベルの中央値を超える内側のピークを使う。
        indices = 1 + np.flatnonzero(
            (levels[1:-1] > levels[:-2]) & (levels[1:-1] > levels[2:])
            & (levels[1:-1] > np.median(levels) + 6.0)
        )
        if indices.size < 2:
            return False
        peaks.append(np.sort(indices[np.argsort(levels[indices])[-2:]]))
    before, after = peaks
    if not (np.all(after > before) or np.all(after < before)):
        return False
    # Each band gives a range of possible frequency ratios. / 帯域端から周波数比の範囲を求める。
    lower = edges[after] / edges[before + 1]
    upper = edges[after + 1] / edges[before]
    return bool(lower.max() <= upper.min())


def compare_recordings(before, after, *, rate, edges_hz, after_rate=None):
    """Compare calibrated signals in matched bands. / 校正済み録音を共通の帯域で比較する。

    Both recordings must be in Pa at the supplied rate in Hz. When the second
    rate is known separately, pass after_rate. Use fullseye.resample to bring
    recordings to one rate. Use matched speed, load, and contiguous band
    edges in Hz. The median shift represents the majority of usable bands.
    Relative change of the band; a common shift can be gain or broadband noise.
    Each recording contributes its complete frames. The analyzed span and
    omitted tail are reported separately for each recording, in seconds.
    Without after_rate, warn if lengths differ by a full analysis frame or two
    prominent bands shift by a consistent ratio. Different durations or machine
    speeds can also trigger the warning. Check the recording metadata.
    共通の標本率・運転条件を使用する。帯域の相対変化と、録音ごとの解析範囲・未解析の末尾を返す。
    後者の標本率が不明で長さや帯域のずれが疑わしい場合は警告する。録音のメタデータで確認する。
    """
    if isinstance(rate, (bool, np.bool_)) or not np.isfinite(rate) or rate < 16:
        raise ValueError("Comparison needs a finite rate of at least 16 Hz.")
    if after_rate is not None and after_rate != rate:
        raise ValueError("Comparison requires equal sample rates. Use fullseye.resample(x, rate, new_rate) first.")
    win = int(rate / 2)
    edges = np.asarray(edges_hz, dtype=np.float64)
    if (edges.ndim != 1 or edges.size < 4 or not np.all(np.isfinite(edges))
            or edges[0] < 0 or edges[-1] > rate / 2 or np.any(np.diff(edges) <= 0)):
        raise ValueError("Comparison needs at least three contiguous bands within Nyquist.")

    def band_powers(x):
        # Integrate the existing density STFT over each band. / 既存の密度 STFT を帯域毎に積分する。
        st = fs.stft(x, rate, win=win, hop=win, window="boxcar", scaling="density")
        cuts = np.searchsorted(st["freqs"], edges)
        if edges[-1] == rate / 2:
            cuts[-1] = np.searchsorted(st["freqs"], edges[-1], side="right")
        if np.any(np.diff(cuts) < 2):
            raise ValueError("Comparison needs at least two FFT bins per band.")
        selection = slice(cuts[0], cuts[-1])
        density = np.abs(st["spectra"][selection][:, st["interior"]]) ** 2
        power = np.add.reduceat(density, cuts[:-1] - cuts[0], axis=0) * (rate / win)
        if not np.all(np.isfinite(power)):
            raise ValueError("Band power is outside the numeric range.")
        return power, st["length"]

    (p_a, n_a), (p_b, n_b) = band_powers(before), band_powers(after)
    if min(p_a.shape[1], p_b.shape[1]) < 4:
        raise ValueError("Comparison needs at least four complete frames in each recording.")
    a, b = _db(p_a.mean(axis=1)), _db(p_b.mean(axis=1))
    a_low, a_high = np.quantile(_db(p_a), [0.1, 0.9], axis=1)
    b_low, b_high = np.quantile(_db(p_b), [0.1, 0.9], axis=1)
    usable = (np.min(p_a, axis=1) > REF_PA**2 * 1e-12) & (np.min(p_b, axis=1) > REF_PA**2 * 1e-12)
    if np.count_nonzero(usable) < 3:
        raise ValueError("Comparison needs at least three bands above the measurement floor.")
    if after_rate is None:
        if abs(n_b - n_a) >= win:
            reason = "The sample counts differ by at least one analysis frame."
        elif _bands_suggest_rate_mismatch(a, b, edges):
            reason = "Two strong bands shifted by a consistent frequency ratio."
        else:
            reason = None
        if reason:
            warnings.warn(
                f"{reason} Possible sample rate mismatch: after_rate is missing. "
                "Check the recording metadata and use fullseye.resample if the rates differ.",
                stacklevel=2,
            )
    delta = b - a
    common = float(np.median(delta[usable]))
    # Require a gap between the two central spreads plus the margin.
    # 中央範囲の間の隙間が追加マージンも超えた場合だけ検出する。
    margin = 0.75
    positive_limit = (a_high - a) + (b - b_low) + margin
    negative_limit = (a_low - a) - (b_high - b) - margin
    excess = delta - common
    rise = usable & (excess > positive_limit)
    changed = rise | (usable & (excess < negative_limit))
    new_tone_power = np.maximum(p_b.mean(axis=1) - 10 ** (common / 10) * p_a.mean(axis=1), 0)
    analyzed_frames = {"before": p_a.shape[1] * win, "after": p_b.shape[1] * win}
    analyzed_span_s = {name: (0.0, count / rate) for name, count in analyzed_frames.items()}
    omitted_tail_s = {name: (total - analyzed_frames[name]) / rate
                      for name, total in (("before", n_a), ("after", n_b))}
    return dict(freq_hz=(edges[:-1] + edges[1:]) / 2, before_db=a, after_db=b, delta_db=delta, common_db=common,
                analyzed_span_s=analyzed_span_s, omitted_tail_s=omitted_tail_s, meaning=CHANGE_MEANING,
                after_frame_edges_s=np.arange(p_b.shape[1] + 1) * (win / rate), after_frame_db=_db(p_b),
                before_low_db=a_low, before_high_db=a_high, after_low_db=b_low, after_high_db=b_high,
                usable=usable, exceeds_spread=usable & ((delta > positive_limit) | (delta < negative_limit)),
                excess_db=excess, rise_limit_db=positive_limit, fall_limit_db=negative_limit,
                rise=rise, changed=changed, new_tone_db=_db(new_tone_power))


def measure_leak(before, after):
    """Measure threshold-crossing times in the hiss band. / ヒスの帯域の閾値超過時刻を測る。

    Weak events tend to start late or end early. Strong events can extend on
    both sides of the true burst. See the timing measurements in
    docs/capabilities/vibration-and-acoustics.md for the strength dependence
    and observed coverage of endpoint intervals in synthetic trials.
    微弱音は区間を短く、強い音は長く測る傾向がある。合成試験の端点精度は解説ページを参照。
    """
    lo, hi = HISS_BAND
    baseline = ae_band_power(before, RATE, lo, hi, win=HISS_WINDOW)
    recording = ae_band_power(after, RATE, lo, hi, win=HISS_WINDOW)
    level = _db(recording["band_series"])
    threshold = float(np.quantile(_db(baseline["band_series"]), 0.95) + 0.75)
    hop = HISS_WINDOW / (2 * RATE)
    # A centred frame owns one hop-wide cell. / フレーム中心の前後半ホップを区間とする。
    start = recording["times"] + hop / 2
    edges = np.r_[start, start[-1] + hop]
    events = fs.signal_level_intervals((edges, np.r_[level, level[-1]]), upper=threshold,
                                       min_duration=4 * hop, max_gap=1.01 * hop)
    excess_db = []
    for begin, end in zip(events["start"], events["end"], strict=True):
        selected = (start >= begin) & (start < end)
        excess = recording["band_series"][selected].mean() - baseline["band_series"].mean()
        excess_db.append(float(_db(excess)))
    return dict(edges=edges, level=level, threshold=threshold, events=events, excess_db=excess_db)


def _machine_noise(rng):
    """Make a steady carrier under white noise. / 定常音に白色雑音を重ねる。"""
    return 0.12 * np.sin(2 * np.pi * 240 * SAMPLES / RATE) + rng.normal(0, NOISE_RMS, SAMPLES.size)


def _tone(peak, phase):
    """Generate an exact line at the monitored frequency. / 監視周波数の線スペクトルを合成する。"""
    return peak * np.cos(2 * np.pi * TONE_HZ * SAMPLES / RATE + phase)


def _hiss(rng, start, end, rms):
    """Use random phases with an orthogonal frequency comb. / 直交する周波数群をランダム位相で合成する。"""
    freq = np.arange(1904, 2624, 16)
    begin, stop = round(start * RATE), round(end * RATE)
    t = np.arange(stop - begin) / RATE
    phase = rng.uniform(0, 2 * np.pi, freq.size)
    burst = (rms * np.sqrt(2 / freq.size)) * np.cos(2 * np.pi * t[:, None] * freq + phase).sum(axis=1)
    np.testing.assert_allclose(np.mean(burst ** 2), rms ** 2, atol=1e-15, rtol=0)
    waveform = np.zeros(SAMPLES.size)
    waveform[begin:stop] = burst
    return waveform


def assess_near_limit(pa_per_unit):
    """Run 200 randomized trials with known labels. / 真値付きの乱数試行を 200 件実行する。"""
    rng = np.random.default_rng(20261230)
    hits = np.zeros(2, dtype=int)
    alarms = np.zeros(2, dtype=int)
    leaks_on_time = 0
    other_tone_bands = 0
    hop = HISS_WINDOW / (2 * RATE)
    for case in range(200):
        baseline, observed = _machine_noise(rng), _machine_noise(rng)
        gain = rng.uniform(0.75, 1.6)
        positive = case % 2 == 0
        phase = rng.uniform(0, 2 * np.pi)
        start = int(rng.integers(12, 40)) / 16
        end = start + int(rng.integers(3, 6)) / 16
        tone_peak = rng.uniform(0.004, 0.009)
        hiss_rms = rng.uniform(0.019, 0.037)
        compare = compare_recordings(pa_per_unit * baseline,
                                     pa_per_unit * gain * (observed + _tone(tone_peak * positive, phase)),
                                     **MACHINE_BANDS)
        leak = measure_leak(pa_per_unit * baseline,
                            pa_per_unit * (observed + _hiss(rng, start, end, hiss_rms * positive)))
        events = leak["events"]
        other_tone_bands += int(np.count_nonzero(compare["rise"]) - compare["rise"][TONE_BAND])
        if positive:
            overlaps = np.any((events["start"] < end) & (events["end"] > start))
            timed = np.any((np.abs(events["start"] - start) <= 2 * hop)
                           & (np.abs(events["end"] - end) <= 2 * hop))
            hits += [compare["rise"][TONE_BAND], overlaps]
            leaks_on_time += int(timed)
        else:
            alarms += [compare["rise"][TONE_BAND], events["start"].size > 0]
    return hits, alarms, leaks_on_time, other_tone_bands


def demo():
    """Use closed-form calibration, gain, tone and hiss truth. / 校正・ゲイン・トーン・ヒスを解析解で検算する。"""
    rng = np.random.default_rng(930)
    base, new = _machine_noise(rng), _machine_noise(rng)
    cal = 0.36 * np.cos(2 * np.pi * 997.2 * SAMPLES[:RATE] / RATE + 0.35)
    calibrator_level, stated = 94.0, 0.15
    calibrated = fs.calibrate_sound_pressure(base, cal, RATE, 997.2, calibrator_level,
                                             calibrator_uncertainty_db=stated)
    assert calibrated["valid"], calibrated
    gain = calibrated["pa_per_unit"]
    expected_gain = REF_PA * 10 ** (calibrator_level / 20) / (0.36 / np.sqrt(2))
    np.testing.assert_allclose(calibrated["pressure_pa"], expected_gain * base, rtol=1e-12, atol=0)
    np.testing.assert_allclose(calibrated["uncertainty_db"], stated, rtol=0, atol=1e-12)
    clipped = fs.calibrate_sound_pressure(base, 3 * cal, RATE, 997.2, calibrator_level)
    assert clipped["clipped"] and not clipped["valid"] and "pressure_pa" not in clipped
    pa_before = calibrated["pressure_pa"]
    changed_peak, weak_peak, gain_change = 0.011, 0.0015, 1.35
    comparison = compare_recordings(pa_before, gain * gain_change * (new + _tone(changed_peak, 0.5)), **MACHINE_BANDS)
    weak = compare_recordings(pa_before, gain * gain_change * (new + _tone(weak_peak, 0.5)), **MACHINE_BANDS)
    gain_only = compare_recordings(pa_before, gain_change * pa_before, **MACHINE_BANDS)
    # Establish a common rate and check the unchanged band levels. / 標本率を揃え、帯域レベルの一致を確かめる。
    fast, fast_rate = fs.resample(pa_before, RATE, 2 * RATE)
    matched, matched_rate = fs.resample(fast, fast_rate, RATE)
    same = compare_recordings(pa_before, matched, after_rate=matched_rate, **MACHINE_BANDS)
    np.testing.assert_allclose(same["delta_db"], 0.0, atol=1e-12, rtol=0)
    assert not np.any(same["changed"])
    k = TONE_BAND
    assert BAND_CENTERS[np.argmax(comparison["excess_db"])] == TONE_HZ
    assert comparison["rise"][k] and not weak["changed"][k] and not np.any(gain_only["changed"])
    tone_frames = comparison["after_frame_db"][k]
    tone_spans = fs.signal_level_intervals((comparison["after_frame_edges_s"], np.r_[tone_frames, tone_frames[-1]]),
                                           upper=comparison["before_high_db"][k] + comparison["common_db"] + 0.75)
    np.testing.assert_array_equal(tone_spans["start"], [0.0])
    np.testing.assert_array_equal(tone_spans["end"], [SAMPLES.size / RATE])
    comparison["tone_bounds_s"] = (tone_spans["start"][0], tone_spans["end"][0])
    np.testing.assert_allclose(gain_only["delta_db"], 20 * np.log10(gain_change), rtol=0, atol=1e-12)
    true_tone_db = float(_db((gain * gain_change * changed_peak) ** 2 / 2))
    assert abs(comparison["new_tone_db"][k] - true_tone_db) <= 1
    weak_snr = 10 * np.log10((weak_peak ** 2 / 2) / (2 * NOISE_RMS ** 2 * 10 / RATE))
    assert weak_snr < 0
    start, end, rms = 1.25, 1.5625, 0.070
    leak = measure_leak(pa_before, gain * (new + _hiss(rng, start, end, rms)))
    assert leak["events"]["start"].size == 1
    bounds = (leak["events"]["start"][0], leak["events"]["end"][0])
    np.testing.assert_allclose(bounds, [start, end], atol=HISS_WINDOW / RATE, rtol=0)
    true_leak_db = float(_db((gain * rms) ** 2))
    assert abs(leak["excess_db"][0] - true_leak_db) <= 1
    quiet = measure_leak(pa_before, gain * new)
    assert quiet["events"]["start"].size == 0
    print(f"PASS calibration: {gain:.9f} Pa/FS, uncertainty {calibrated['uncertainty_db']:.3f} dB, "
          f"{calibrated['phase_drift_rad']:.2e} rad phase drift")
    tone_start, tone_end = comparison["tone_bounds_s"]
    print(f"PASS machine: {TONE_HZ} Hz, {tone_start:g}–{tone_end:g} s, {comparison['new_tone_db'][k]:.3f} dB SPL "
          f"(truth {true_tone_db:.3f}), change {comparison['delta_db'][k]:+.3f} dB, "
          f"rise after gain removal {comparison['excess_db'][k]:+.3f} dB "
          f"(limit {comparison['rise_limit_db'][k]:.3f}), gain-only {gain_only['common_db']:+.3f} dB")
    print(f"PASS weak tone: cannot tell, {weak_snr:+.3f} dB injected band SNR, "
          f"{weak['excess_db'][k]:+.3f} dB measured rise (limit {weak['rise_limit_db'][k]:.3f})")
    print(comparison["meaning"])
    for name, (first, last) in comparison["analyzed_span_s"].items():
        print(f"{name}: analyzed {first:g}–{last:g} s, omitted tail {comparison['omitted_tail_s'][name]:g} s")
    error_span = HISS_WINDOW / RATE
    assert bounds[0] - error_span <= start <= bounds[0] + error_span
    assert bounds[1] - error_span <= end <= bounds[1] + error_span
    print(f"Leak endpoint intervals for this synthetic burst: start [{bounds[0] - error_span:.3f}, "
          f"{bounds[0] + error_span:.3f}] s, end [{bounds[1] - error_span:.3f}, {bounds[1] + error_span:.3f}] s.")
    print(f"PASS leak: {bounds[0]:.3f}–{bounds[1]:.3f} s (truth {start:.4f}–{end:.4f}), "
          f"{leak['excess_db'][0]:.3f} dB SPL (truth {true_leak_db:.3f}), "
          f"peak {leak['events']['peak'][0]:.3f} dB SPL, threshold {leak['threshold']:.3f} dB SPL, "
          f"quiet: {quiet['events']['start'].size} intervals")
    return comparison, gain_only, weak, true_tone_db, weak_snr, leak, quiet, (start, end), true_leak_db, gain


def graphs(result):
    """Build common-axis display payloads. / 共通軸の表示データを作る。"""
    cmp, gain_only, weak, _, _, leak, quiet, truth, _, _ = result
    x = cmp["freq_hz"]
    zoom = (x >= 880) & (x <= 980)
    first = dict(x=x, series={
        "前 / Before": cmp["before_db"],
        "後 / After": cmp["after_db"],
    }, xlabel="周波数 / Hz", ylabel="dB SPL")
    second = dict(x=x[zoom], series={
        "変化 / Change": cmp["excess_db"][zoom],
        "判定線 / Limit": cmp["rise_limit_db"][zoom],
        "微弱音 / Weak": weak["excess_db"][zoom],
        "ゲインのみ / Gain": gain_only["excess_db"][zoom],
    }, xlabel="周波数 / Hz", ylabel="dB")
    events = leak["events"]
    third = dict(series=[
        dict(name="漏れあり / Hiss", x=np.repeat(leak["edges"], 2)[1:-1], y=np.repeat(leak["level"], 2)),
        dict(name="判定線 / Limit", x=leak["edges"][[0, -1]], y=[leak["threshold"]] * 2),
        dict(name="漏れなし / Quiet", x=np.repeat(quiet["edges"], 2)[1:-1], y=np.repeat(quiet["level"], 2)),
        dict(name="検出 / Found", x=[events["start"][0], events["end"][0]], y=[65, 65]),
        dict(name="真値 / Truth", x=truth, y=[62, 62]),
    ], xlabel="時間 / s", ylabel="帯域 / dB SPL")
    return first, second, third


def export_graphs(result, directory):
    """Render Graph views and caption them offscreen. / Graph 表示を画面外で描き、説明を添える。"""
    from PySide6 import QtCore, QtGui, QtWidgets

    from examplefig import _figure_scale
    from fullseye_view_text import graph_pane, ready

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["machine-sound"])
    if app.platformName() != "offscreen":
        raise RuntimeError("Set QT_QPA_PLATFORM=offscreen for graph export.")
    directory.mkdir(parents=True, exist_ok=True)
    tick = perf_counter()
    minimum_slack = float("inf")
    size = 1120

    def capture(graph, height):
        item, _title = ready(None, None, None, False, graph=graph)
        assert item["kind"] == "graph"
        pane = graph_pane(QtWidgets, QtGui, QtCore)()
        pane.set_content(item, 1)
        pane.set_zoom(1.5)
        scale = _figure_scale(2)
        pane.canvas.resize(size // scale, height // scale)
        image, complete = pane.picture(light=True, scale=scale)
        assert complete and image.size() == QtCore.QSize(size, height)
        return image

    def figure(name, title, blocks):
        nonlocal minimum_slack
        width, padding = 1184, 32
        height = 2 * padding + 82 + sum(b.height() if isinstance(b, QtGui.QImage) else 51 for b in blocks)
        sheet = QtGui.QImage(width, height, QtGui.QImage.Format.Format_RGB32)
        sheet.fill(QtGui.QColor("#f1f4f7"))
        with QtGui.QPainter(sheet) as painter:
            painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
            y = padding
            for block in [title, *blocks]:
                if isinstance(block, QtGui.QImage):
                    painter.drawImage(padding, y, block)
                    y += block.height()
                    continue
                is_title = y == padding
                font = QtGui.QFont(app.font())
                font.setPixelSize(58 if is_title else 39)
                font.setBold(is_title)
                metrics = QtGui.QFontMetricsF(font)
                slack = width - 2 * padding - metrics.horizontalAdvance(block)
                minimum_slack = min(minimum_slack, slack)
                assert slack >= 0, block
                painter.setFont(font)
                painter.setPen(QtGui.QColor("#142239"))
                painter.drawText(padding, round(y + metrics.ascent()), block)
                y += 82 if is_title else 51
        if not sheet.save(str(directory / name)):
            raise OSError(f"Could not save {directory / name}")
        return sheet

    cmp, gain_only, weak, true_tone, weak_snr, leak, quiet, truth, true_leak, _ = result
    a, b, c = graphs(result)
    k = TONE_BAND
    tone_start, tone_end = cmp["tone_bounds_s"]
    compare = figure("compare.png", "機械音の変化 / Machine sound", [
        "同じ帯域と尺度 / Matched frequency bands", capture(a, 388),
        f"広帯域ゲイン / Gain only   {gain_only['common_db']:+.2f} dB",
        "ゲイン補正後の狭帯域 / After gain removal", capture(b, 434),
        f"{TONE_HZ} Hz   {tone_start:g}–{tone_end:g} s   検出 / Found   {cmp['new_tone_db'][k]:.2f} dB SPL",
        f"真値 / Truth   {true_tone:.2f} dB SPL",
        f"微弱 / Weak   {weak_snr:+.2f} dB SNR   判定不能 / Cannot tell",
    ])
    beg, end = leak["events"]["start"][0], leak["events"]["end"][0]
    hiss = figure("leak.png", "空気漏れ / Air leak", [
        f"ヒスの帯域 / Hiss band   {HISS_BAND[0]}–{HISS_BAND[1]} Hz", capture(c, 640),
        f"検出 / Found   {beg:.3f}–{end:.3f} s   {leak['excess_db'][0]:.2f} dB SPL",
        f"真値 / Truth   {truth[0]:.4f}–{truth[1]:.4f} s   {true_leak:.2f} dB SPL",
        f"漏れなし / Quiet   {quiet['events']['start'].size} intervals",
    ])
    tiles = [img.scaledToWidth(592, QtCore.Qt.TransformationMode.SmoothTransformation) for img in (compare, hiss)]
    contact = QtGui.QImage(sum(img.width() for img in tiles), max(img.height() for img in tiles),
                           QtGui.QImage.Format.Format_RGB32)
    contact.fill(QtGui.QColor("#f1f4f7"))
    with QtGui.QPainter(contact) as painter:
        painter.drawImage(0, 0, tiles[0])
        painter.drawImage(tiles[0].width(), 0, tiles[1])
    if not contact.save(str(directory / "contact-sheet.png")):
        raise OSError(f"Could not save {directory / 'contact-sheet.png'}")
    print(f"Render: compare {compare.width()}×{compare.height()}, leak {hiss.width()}×{hiss.height()}, "
          f"contact {contact.width()}×{contact.height()}, caption slack {minimum_slack:.1f} px, "
          f"{perf_counter() - tick:.2f} s")


def main():
    """Run the example and optional interactive graphs. / 例を実行し、指定時はグラフを開く。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", action="store_true", help="Run the 200 near-limit cases")
    parser.add_argument("--show", action="store_true", help="Open the three Graph views")
    parser.add_argument("--export", type=Path, help="Export two Graph figures offscreen into this directory")
    options = parser.parse_args()
    result = demo()
    if options.export:
        export_graphs(result, options.export)
    if options.trials:
        hit, alarm, timed, elsewhere = assess_near_limit(result[-1])
        print(f"Trials (100 positive, 100 negative each): tone {hit[0]}/100 detected, {alarm[0]}/100 false alarms; "
              f"leak {hit[1]}/100 detected ({timed}/100 with both ends within two hops), "
              f"{alarm[1]}/100 false alarms; "
              f"{elsewhere} positive rises elsewhere across all trials")
    if options.show:
        for graph, title in zip(graphs(result), ["Machine levels", "Gain-adjusted change", "Air leak"], strict=True):
            fs.show(graph=graph, window=title)


if __name__ == "__main__":
    main()
