"""Tests for the 1-D signal / acoustic layer (dsp.py) — the differentiator beyond images.

Synthetic tones have known frequency content, so the spectral + feature results are
checked against the exact answer, and WAV round-trips through the stdlib writer."""
import numpy as np
import pytest

import dsp


def _tone(freq=1000.0, rate=16000, dur=0.25, amp=0.5):
    t = np.arange(int(rate * dur)) / rate
    return amp * np.sin(2 * np.pi * freq * t), rate


def test_spectrum_peak_at_tone_frequency():
    x, rate = _tone(1000.0, rate=16000)
    f, mag = dsp.spectrum(x, rate)
    assert abs(f[int(np.argmax(mag))] - 1000.0) < 20        # peak at ~1 kHz


def test_spectrum_returns_raw_rfft_and_2_over_n_makes_it_an_amplitude():
    """Pins the scaling convention so it can never drift silently.

    ``spectrum`` returns the unnormalised ``|rfft|``, and the docstring promises
    that ``mag * 2/N`` is the one-sided amplitude. The amplitude is known *before*
    the measurement (a unit sine placed exactly on a bin centre), so the assertion
    is anchored on 1.0 rather than on whatever the code happens to return today.
    Nothing outside dsp.py may be adjusted to make this pass — every caller in the
    repo (tests/test_acoustics.py, tools/gen_wing1d_gallery.py,
    tools/gen_newops_media.py, examples/acoustic_condition_monitoring.py) already
    applies this same ``2/N`` by hand, and would double-divide if the scale moved.
    """
    rate, n, freq = 25600.0, 25600, 3000.0
    x = np.sin(2 * np.pi * freq * np.arange(n) / rate)   # amplitude exactly 1.0
    f, mag = dsp.spectrum(x, rate)
    i = int(np.argmin(np.abs(f - freq)))
    assert f[i] == freq                                  # bin centre, no leakage
    assert mag.size == n // 2 + 1                        # one-sided frequency axis
    assert abs(mag[i] - n / 2.0) < 1e-6                  # raw |rfft| is A*N/2
    assert abs(mag[i] * (2.0 / n) - 1.0) < 1e-9          # the documented conversion

    # DC and Nyquist are their own mirror image: 1/N, never 2/N.
    m = 1024
    _, mag_dc = dsp.spectrum(np.ones(m), 1000.0)         # constant of amplitude 1.0
    assert abs(mag_dc[0] * (1.0 / m) - 1.0) < 1e-9
    assert abs(mag_dc[0] * (2.0 / m) - 2.0) < 1e-9       # the wrong factor doubles it
    _, mag_ny = dsp.spectrum(np.cos(np.pi * np.arange(m)), 1000.0)   # amp 1.0 at Nyquist
    assert abs(mag_ny[-1] * (1.0 / m) - 1.0) < 1e-9

    # The scale is proportional to N: the same tone, twice as long, is twice as tall.
    x2 = np.sin(2 * np.pi * freq * np.arange(2 * n) / rate)
    _, mag2 = dsp.spectrum(x2, rate)
    j = int(np.argmax(mag2))
    assert abs(mag2[j] / mag[i] - 2.0) < 1e-6            # raw magnitude is not calibrated
    assert abs(mag2[j] * (2.0 / (2 * n)) - 1.0) < 1e-9   # ...but 2/N still gives 1.0


def test_spectrum_amplitude_matches_the_published_bearing_numbers():
    """The AM bearing example the acoustics guide and the article quote.

    Carrier 1.000000, sidebands 0.250000 (= m/2) and essentially nothing at the
    defect rate — all three are *one-sided amplitudes*, i.e. they only appear
    after ``mag * 2/N``. Building the signal here (rather than importing
    acoustics) keeps the test inside the dsp layer while pinning the exact
    numbers the docs publish."""
    rate, n = 25600.0, 25600
    fc, fd, m = 3000.0, 107.0, 0.5
    t = np.arange(n) / rate
    x = (1.0 + m * np.cos(2 * np.pi * fd * t)) * np.sin(2 * np.pi * fc * t)
    f, mag = dsp.spectrum(x, rate)
    amp = mag * (2.0 / n)
    df = rate / n
    assert abs(df - 1.0) < 1e-12                          # 1 Hz bins: index == Hz
    at = lambda hz: float(amp[int(round(hz / df))])       # noqa: E731
    assert at(fd) < 1e-12                                 # defect rate is simply absent
    assert abs(at(fc) - 1.0) < 1e-6                       # carrier amplitude 1.000000
    assert abs(at(fc - fd) - m / 2.0) < 1e-6              # sideband 0.250000
    assert abs(at(fc + fd) - m / 2.0) < 1e-6


def test_spectrogram_amplitude_needs_the_window_gain_not_2_over_win():
    """Sibling of the spectrum convention, with the trap that makes it different.

    ``spectrogram`` is also raw ``|rfft|``, but the Hann window means ``2/win`` is
    the *wrong* divisor — it undershoots by the coherent gain ``sum(w)/win``. The
    reference amplitude is again known before measuring (a unit sine on a bin
    centre)."""
    rate, win, freq = 16000.0, 256, 1000.0
    x = np.sin(2 * np.pi * freq * np.arange(16000) / rate)   # amplitude exactly 1.0
    f, t, S = dsp.spectrogram(x, rate, win=win)
    i = int(np.argmin(np.abs(f - freq)))
    col = S[:, S.shape[1] // 2]                              # a steady-state frame
    w = np.hanning(win)
    assert abs(col[i] * (2.0 / w.sum()) - 1.0) < 1e-4        # documented conversion
    gain = w.sum() / win
    assert abs(gain - 0.498046875) < 1e-12                   # Hann coherent gain
    assert abs(col[i] * (2.0 / win) - gain) < 1e-4           # the naive factor undershoots


def test_signal_features_is_invariant_to_the_spectrum_scale():
    """The spectral features are ratios, so the raw-|rfft| convention cancels.

    This is why fixing the scale was a documentation change and not a numeric one:
    doubling the signal length doubles every magnitude, and none of centroid /
    peak_freq / bandwidth moves."""
    rate, freq = 16000.0, 1000.0
    x1 = np.sin(2 * np.pi * freq * np.arange(16000) / rate)
    x2 = np.sin(2 * np.pi * freq * np.arange(32000) / rate)   # 2x N -> 2x magnitudes
    a, b = dsp.signal_features(x1, rate), dsp.signal_features(x2, rate)
    for k in ("spectral_centroid", "peak_freq"):
        assert abs(a[k] - b[k]) < 1e-3
    assert a["peak_freq"] == freq


def test_signal_features_on_tone():
    x, rate = _tone(1000.0, rate=16000, amp=0.5)
    feat = dsp.signal_features(x, rate)
    assert abs(feat["peak_freq"] - 1000.0) < 20
    assert abs(feat["rms"] - 0.5 / np.sqrt(2)) < 0.02       # RMS of a 0.5 sine
    assert feat["crest_factor"] > 1.0
    # 方針 A(2026-10-12): 空の信号は 0 の特徴量でなく名指しの ValueError
    with pytest.raises(ValueError, match="x is empty"):
        dsp.signal_features(np.array([]))


def test_bandpass_removes_out_of_band_tone():
    rate = 16000
    lo, _ = _tone(200.0, rate=rate, amp=1.0)
    hi, _ = _tone(4000.0, rate=rate, amp=1.0)
    x = lo + hi
    y = dsp.bandpass(x, rate, 3000, 5000)                   # keep 4 kHz, drop 200 Hz
    # the 4 kHz component survives; overall energy drops (200 Hz removed)
    assert dsp.rms(y) < dsp.rms(x)
    f, mag = dsp.spectrum(y, rate)
    assert abs(f[int(np.argmax(mag))] - 4000.0) < 60


def test_wav_roundtrip(tmp_path):
    x, rate = _tone(440.0, rate=8000, amp=0.6)
    p = str(tmp_path / "t.wav")
    dsp.write_wav(p, x, rate)
    y, r2 = dsp.read_wav(p)
    assert r2 == rate and len(y) == len(x)
    assert np.max(np.abs(y - x)) < 1e-3                     # 16-bit round-trip is close


def test_spectrogram_and_envelope_shapes():
    x, rate = _tone(1000.0, rate=8000, dur=0.1)
    f, t, S = dsp.spectrogram(x, rate, win=128)
    assert S.shape[0] == len(f) and S.shape[1] == len(t)
    env = dsp.envelope(x)
    assert env.shape == x.shape and np.all(env >= 0)


def test_find_peaks_on_impulses():
    x = np.zeros(1000)
    x[[100, 500, 900]] = 1.0
    idx = dsp.find_peaks(x, height=0.5, distance=10)
    assert set(idx.tolist()) == {100, 500, 900}


def test_non_finite_signal_is_refused_not_turned_into_nan_features():
    """A NaN / Inf sample used to come back as rms=inf, crest_factor=nan … while the
    docstring promised finite features; the 1-D layer now fails closed like volops."""
    for bad in ([1.0, np.inf, 2.0], [1.0, np.nan, 2.0]):
        with pytest.raises(ValueError, match="non-finite"):
            dsp.signal_features(bad)
        with pytest.raises(ValueError, match="non-finite"):
            dsp.spectrum(bad, 1000)
        with pytest.raises(ValueError, match="non-finite"):
            dsp.rms(bad)
    x, rate = _tone(1000.0, rate=16000)
    assert all(np.isfinite(v) for v in dsp.signal_features(x, rate).values())
    with pytest.raises(ValueError, match="x is empty"):     # empty is refused (policy A)
        dsp.signal_features(np.array([]))


def test_cutoff_above_nyquist_raises_instead_of_near_allpass():
    """cutoff=600 Hz at rate=1000 Hz used to be clipped to wn=0.999999 and returned
    the signal essentially unfiltered; an impossible cutoff is now rejected."""
    x, rate = _tone(300.0, rate=1000, dur=2.0, amp=1.0)
    with pytest.raises(ValueError, match="Nyquist"):
        dsp.lowpass(x, rate, 600)                            # above Nyquist (500 Hz)
    with pytest.raises(ValueError, match="Nyquist"):
        dsp.bandpass(x, rate, 100, 900)
    with pytest.raises(ValueError, match="Nyquist"):
        dsp.highpass(x, rate, 0.0)
    y = dsp.lowpass(x, rate, 100)                            # valid cutoff still filters
    assert dsp.rms(y) < 0.1 * dsp.rms(x)


def test_short_signal_filter_raises_instead_of_silent_no_op():
    """filtfilt needs 3x the filter length; too-short input used to be returned
    unchanged, so the caller could not tell filtered from unfiltered."""
    short = np.arange(10, dtype=np.float64)
    with pytest.raises(ValueError, match="filtfilt"):
        dsp.lowpass(short, 1000, 100)


def test_facade_exposes_dsp():
    import fullseye
    assert hasattr(fullseye, "read_wav") and hasattr(fullseye, "signal_features")


def test_zero_crossing_rate_ignores_exact_zeros():
    """An exact-zero sample is not a sign change. ``np.diff(np.sign(x))`` counted
    ``+1 -> 0 -> +1`` as two crossings (rate 1.0 for a signal that never changes
    sign); zeros are now skipped and the sign is compared between consecutive
    non-zero samples, while the denominator stays ``len(x) - 1``."""
    assert dsp.zero_crossing_rate([1, 0, 1, 0, 1]) == 0.0
    assert dsp.zero_crossing_rate([1, 0, -1]) == 0.5              # 1 crossing / 2 pairs
    assert abs(dsp.zero_crossing_rate([3, 0, 0, 0, -3, 0, 3]) - 2 / 6) < 1e-12
    assert dsp.zero_crossing_rate([0, 0, 0]) == 0.0
    assert dsp.zero_crossing_rate([1, -1, 1, -1]) == 1.0          # every pair flips
    assert dsp.zero_crossing_rate([5.0]) == 0.0
    n, rate = 1000, 1000.0
    # A 50 Hz sine over 1 s has 100 zeros, but the first one (t = 0) IS a sample
    # (x[0] == 0 exactly) and lies between no pair, so 99 pair-crossings / 999 pairs.
    x = np.sin(2 * np.pi * 50.0 * np.arange(n) / rate)
    assert abs(dsp.zero_crossing_rate(x) - 99 / 999) < 1e-12
    assert abs(dsp.signal_features(x, rate)["zcr"] - round(99 / 999, 6)) < 1e-9
    x2 = np.sin(2 * np.pi * 50.0 * np.arange(n) / rate + 0.3)    # no sample on a zero
    assert abs(dsp.zero_crossing_rate(x2) - 99 / 999) < 1e-12    # zeros at t_k=(k-.0955)/100, k=1..99


def test_column_vector_input_is_treated_as_a_1d_signal():
    """A ``(N, 1)`` CSV column used to flow through ``spectrum`` as a 2-D array:
    ``rfft`` ran along the length-1 axis, so ``mag`` was just ``|x|`` per row and
    ``signal_features`` reported peak_freq = 5 Hz for a 50 Hz tone. Vectors with a
    single non-trivial axis are now flattened; genuinely 2-D input is refused."""
    n, rate = 1000, 1000.0
    x = np.sin(2 * np.pi * 50.0 * np.arange(n) / rate)
    f1, m1 = dsp.spectrum(x, rate)
    f2, m2 = dsp.spectrum(x[:, None], rate)
    f3, m3 = dsp.spectrum(x[None, :], rate)
    assert m2.shape == m1.shape == m3.shape and np.allclose(m1, m2) and np.allclose(m1, m3)
    assert dsp.signal_features(x[:, None], rate)["peak_freq"] == 50.0
    assert dsp.signal_features(x, rate) == dsp.signal_features(x[:, None], rate)
    assert dsp.rms(np.float64(0.5)) == 0.5                        # 0-d scalar ravels too
    with pytest.raises(ValueError, match="1-D signal"):
        dsp.spectrum(np.ones((4, 4)), rate)


@pytest.mark.parametrize("call", [
    lambda x, rate: dsp.spectrum(x, rate),
    lambda x, rate: dsp.spectrogram(x, rate, win=128),
    lambda x, rate: dsp.rms(x),
    lambda x, rate: dsp.rms(x, frame=64),
    lambda x, rate: dsp.envelope(x),
    lambda x, rate: dsp.lowpass(x, rate, 100),
    lambda x, rate: dsp.highpass(x, rate, 100),
    lambda x, rate: dsp.bandpass(x, rate, 20, 200),
    lambda x, rate: dsp.resample(x, rate, rate / 2)[0],
    lambda x, rate: dsp.find_peaks(x, height=0.5, distance=5),
    lambda x, rate: dsp.zero_crossing_rate(x),
    lambda x, rate: dsp.signal_features(x, rate),
], ids=["spectrum", "spectrogram", "rms", "rms_framed", "envelope", "lowpass",
        "highpass", "bandpass", "resample", "find_peaks", "zcr", "signal_features"])
def test_every_public_function_accepts_column_and_refuses_matrix(call):
    """Every public dsp entry point goes through ``_require_finite``, so the same
    shape rule applies uniformly: ``(N,1)`` == 1-D result, ``(N,M>1)`` raises."""
    n, rate = 1000, 1000.0
    x = np.sin(2 * np.pi * 50.0 * np.arange(n) / rate)
    a, b = call(x, rate), call(x[:, None], rate)
    if isinstance(a, tuple):
        for u, v in zip(a, b):
            assert np.allclose(u, v)
    elif isinstance(a, dict):
        assert a == b
    else:
        assert np.allclose(a, b)
    with pytest.raises(ValueError, match="1-D signal"):
        call(np.tile(x[:, None], (1, 3)), rate)


def test_write_wav_accepts_column_and_refuses_matrix(tmp_path):
    x, rate = _tone(440.0, rate=8000, amp=0.6)
    dsp.write_wav(str(tmp_path / "col.wav"), x[:, None], rate)
    y, _ = dsp.read_wav(str(tmp_path / "col.wav"))
    assert len(y) == len(x) and np.max(np.abs(y - x)) < 1e-3
    with pytest.raises(ValueError, match="1-D signal"):
        dsp.write_wav(str(tmp_path / "bad.wav"), np.ones((8, 2)), rate)


def test_write_wav_truncates_fractional_rates_as_in_legacy_versions(tmp_path):
    x = np.zeros(8)
    for rate in (float("inf"), 0, -1):
        with pytest.raises(ValueError, match="rate"):
            dsp.write_wav(str(tmp_path / ("bad_%s.wav" % str(rate))), x, rate)
    p = dsp.write_wav(str(tmp_path / "fractional.wav"), x, 22050.5)
    _, stored_rate = dsp.read_wav(p)
    assert stored_rate == 22050
    p = dsp.write_wav(str(tmp_path / "integral_float.wav"), x, 44100.0)
    _, stored_rate = dsp.read_wav(p)
    assert stored_rate == 44100

# --------------------------------------------------------------------------- #
# peak_subbin / point_spectrum — 2026-09-08 に足した(PoC が穴を炙り出した)     #
# --------------------------------------------------------------------------- #
def test_peak_subbin_beats_the_integer_index_and_gauss_beats_parabola():
    """★放物線は Gauss の峰に対して**偏る**。偏りは峰が細いほど大きい。

    `examples/poc_web_roll_periodicity.py` が「1-D の山をサブビンで読む口が
    無い」と記録したので足した op。ここで固定するのは 2 つ:
    (1) どちらのモードも整数の argmax より良い、(2) **gauss は Gauss に対して
    厳密**で、parabola は厳密ではない —— 「両方だいたい同じ」で済ませると
    mode を選べる意味が消える。
    """
    x = np.arange(120.0)
    true = 40.37
    err = {}
    for sigma in (1.0, 1.7, 3.0, 6.0):
        y = np.exp(-((x - true) ** 2) / (2.0 * sigma * sigma))
        assert int(np.argmax(y)) == 40                     # 整数は 0.37 ずれる
        err[sigma] = abs(dsp.peak_subbin(y) - true)
        assert abs(dsp.peak_subbin(y, mode="gauss") - true) < 1e-9
    # 偏りは単調に増える(細い峰ほど放物線が合わない)
    assert err[6.0] < err[3.0] < err[1.7] < err[1.0]
    assert err[1.7] < 0.37                                  # それでも整数より良い
    assert err[1.0] > 1e-3                                  # が、厳密ではない


def test_peak_subbin_is_fail_closed_where_the_estimator_does_not_apply():
    y = np.array([0.0, 1.0, 0.5, -2.0, 3.0])
    with pytest.raises(ValueError, match="positive"):
        dsp.peak_subbin(y, [3], mode="gauss")               # log(負)
    with pytest.raises(ValueError, match="out of range"):
        dsp.peak_subbin(y, [99])
    with pytest.raises(ValueError, match="at least 3 samples"):
        dsp.peak_subbin(np.array([1.0, 2.0]))
    # 端の峰は補間相手が居ないので整数のまま(黙って動かさない)
    assert dsp.peak_subbin(y, [0]) == 0.0
    assert dsp.peak_subbin(y, [4]) == 4.0
    # 平らな 3 点は頂点が存在しない -> 標本そのもの(0 除算しない)
    assert dsp.peak_subbin(np.array([1.0, 1.0, 1.0]), [1]) == 1.0


def test_point_spectrum_finds_the_period_and_reports_its_own_resolution():
    """点列から周期を取る。★櫛なので argmax は高調波を掴む —— それも固定する。"""
    rng = np.random.default_rng(3)
    period, extent = 471.2389, 20000.0
    base = np.arange(37.0, extent, period)
    pos = np.sort(np.concatenate([base + rng.normal(0.0, 1.5, base.size),
                                  rng.uniform(0.0, extent, 50)]))
    pos = pos[(pos > 0.0) & (pos < extent)]
    for method in ("direct", "binned"):
        r = dsp.point_spectrum(pos, extent=extent, f_max=0.02, method=method)
        assert r["resolution"] == pytest.approx(1.0 / extent)
        j = int(np.argmin(np.abs(r["freq"] - 1.0 / period)))
        top = float(r["power"].max())
        # 基本波は立っている(最大とは限らない)
        assert r["power"][j] > 0.30 * top
        # ★最大は高調波: period / (1/f_max_bin) が整数の近くに来る
        k = period * r["freq"][int(np.argmax(r["power"]))]
        assert abs(k - round(k)) < 0.05 and round(k) >= 2
    assert dsp.point_spectrum(pos, extent=extent, method="direct")["bin_width"] is None
    assert dsp.point_spectrum(pos, extent=extent, method="binned")["bin_width"] > 0.0


def test_point_spectrum_is_fail_closed():
    with pytest.raises(ValueError, match="at least 2 events"):
        dsp.point_spectrum([1.0])
    with pytest.raises(ValueError, match="zero length"):
        dsp.point_spectrum([2.0, 2.0])
    with pytest.raises(ValueError, match="method must be"):
        dsp.point_spectrum([1.0, 2.0, 3.0], method="lombscargle")
    with pytest.raises(ValueError, match="weights must match"):
        dsp.point_spectrum([1.0, 2.0, 3.0], weights=[1.0, 2.0])


def test_point_spectrum_does_not_peak_at_zero_for_a_uniform_process():
    """★平均レートを引かないと、事象があるというだけで f->0 が最大になる。"""
    rng = np.random.default_rng(11)
    pos = np.sort(rng.uniform(0.0, 5000.0, 400))
    r = dsp.point_spectrum(pos, extent=5000.0, f_max=0.05, method="direct")
    lo = r["power"][:20].mean()                 # いちばん低い周波数側
    assert lo < 3.0 * float(np.median(r["power"]))


# --------------------------------------------------------------------------- #
# 2-D で入れた族の 1 次元版(局所標準偏差 / 量子化 / 圧伸)
#
# ★どれも閉形式の真値を持つので、「動いた」でなく「理論値と合う」で検査する。
# --------------------------------------------------------------------------- #

def test_local_std_recovers_sigma_and_matches_its_error_bound():
    """既知の sigma を返し、ばらつきが 1/sqrt(2(n-1)) と合うこと。

    ★値を 1000 に載せて測る —— ``E[x^2]-E[x]^2`` をそのまま計算すると、0 から
    遠いほど桁落ちが効いて一様な区間に偽のばらつきが残る。平均を引いてから
    分散を取っているのが効いているかは、**オフセットを付けないと見えない**。
    """
    rng = np.random.default_rng(11)
    for sigma_true in (0.01, 0.05):
        x = 1000.0 + rng.normal(0, sigma_true, 20000)
        for n in (9, 41):
            s = dsp.local_std(x, n)
            assert s.shape == x.shape
            assert abs(float(s.mean()) - sigma_true) < 0.02 * sigma_true, \
                f"sigma を復元できていない: 真={sigma_true} 窓={n} 推定={s.mean():.5g}"
            predicted = 1.0 / np.sqrt(2.0 * (n - 1))
            measured = float(s.std() / s.mean())
            assert abs(measured - predicted) < 0.15 * predicted, \
                f"ばらつきが閉形式と合わない: 窓={n} 実測={measured:.4g} 理論={predicted:.4g}"


def test_local_std_is_exactly_zero_on_a_constant_signal():
    """定数信号では偽のばらつきが出ないこと(どの水準でも)。"""
    for level in (0.0, 1.0, 1000.0):
        assert float(dsp.local_std(np.full(500, level), 9).max()) == 0.0, \
            f"定数信号(={level})に偽の分散"
    # 偶数窓は**次の奇数に丸める**(中心が取れないため)。橋がノブを連続に振るので
    # 偶数は必ず来る —— 拒否すると tb_local_std の図が作れない(実際に落ちた)。
    x_even = np.random.default_rng(3).normal(0, 0.05, 500)
    assert np.array_equal(dsp.local_std(x_even, 8), dsp.local_std(x_even, 9)),         "偶数窓が次の奇数に丸められていない"
    with pytest.raises(ValueError, match=">= 3"):
        dsp.local_std(np.zeros(100), 2)              # 3 未満は拒否
    with pytest.raises(ValueError, match="shorter"):
        dsp.local_std(np.zeros(5), 9)                # 信号より長い窓は拒否


def test_quantize_round_is_unbiased_and_truncate_costs_four_times_the_mse():
    """丸めと切り捨ての差は**平均**に出る。二乗誤差で 4 倍ちがう。

    分散はどちらも Delta^2/12 なので、分散だけ見ると同じに見える —— そこが
    「丸めでなければならない」理由が伝わらなくなる分かれ目。
    """
    x = np.random.default_rng(11).random(20000)
    for bits in (3, 6):
        er = dsp.quantize(x, bits, "round") - x
        et = dsp.quantize(x, bits, "truncate") - x
        step = (x.max() - x.min()) / float((1 << bits) - 1)
        assert abs(float(er.mean())) < 0.05 * step, \
            f"round に偏りがある: bits={bits} 平均={er.mean():+.5g}"
        assert float(et.mean()) < -0.4 * step, \
            f"truncate が切り捨てになっていない: bits={bits} 平均={et.mean():+.5g}"
        ratio = float(np.mean(et ** 2) / np.mean(er ** 2))
        assert 3.5 < ratio < 4.5, f"MSE 比が 4 から外れた: bits={bits} 比={ratio:.2f}"
    with pytest.raises(ValueError, match="bits"):
        dsp.quantize(x, 0)
    with pytest.raises(ValueError, match="mode"):
        dsp.quantize(x, 4, "floor")
    with pytest.raises(ValueError, match="dither"):
        dsp.quantize(x, 4, "round", dither="gaussian")


def test_dither_trades_more_error_for_less_correlation_with_the_signal():
    """ディザは**誤差を増やして、誤差と信号の相関を減らす**。両方見て初めて取引。

    片方(MSE)だけ見ると「悪化した」で終わる。量子化雑音が歪みでなく雑音として
    聞こえる/見えるのは相関が切れるからなので、そちらを数値で押さえる。
    """
    ramp = np.linspace(0.0, 1.0, 4000)
    stats = {}
    for mode in (None, "rpdf", "tpdf"):
        q = dsp.quantize(ramp, 3, "round", dither=mode)
        e = q - ramp
        stats[mode] = (float(np.mean(e ** 2)), abs(float(np.corrcoef(ramp, e)[0, 1])))
    assert stats["rpdf"][0] > stats[None][0] and stats["tpdf"][0] > stats["rpdf"][0], \
        f"ディザで誤差が増えていない: {stats}"
    assert stats["tpdf"][1] < 0.5 * stats[None][1], \
        f"TPDF で信号との相関が半分以下になっていない: {stats}"
    # 決定的であること(種を固定してある)
    a = dsp.quantize(ramp, 3, "round", dither="tpdf")
    b = dsp.quantize(ramp, 3, "round", dither="tpdf")
    assert np.array_equal(a, b), "ディザが決定的でない"


def test_mu_law_is_decided_by_the_crest_factor():
    """mu 則の効きは**波高率**で決まる。効く側と損をする側の両方を測る。

    ★乱数で測ってはいけない —— ピークは**たった 1 標本**なので、同じ分布でも
    種を変えるだけで比が 0.55〜0.87 と揺れる(実測)。ここでは振幅 A の正弦波に
    フルスケールの 1 標本を刺して、波高率をちょうど ``1/A`` に固定する。
    """
    t = np.arange(8000) / 8000.0
    for amp, want_better in ((0.02, True), (0.05, True), (0.50, False)):
        sig = amp * np.sin(2 * np.pi * 11 * t)
        sig[0] = 1.0
        for bits in (4, 6):
            e_uniform = float(np.mean((dsp.quantize(sig, bits, "round") - sig) ** 2))
            e_mu = float(np.mean((dsp.companding_mu_law(sig, 255.0, bits) - sig) ** 2))
            ratio = e_mu / e_uniform
            if want_better:
                assert ratio < 0.3, (
                    "波高率 %.0f で mu 則が効いていない: bits=%d 比=%.3f"
                    % (1 / amp, bits, ratio))
            else:
                assert ratio > 2.0, (
                    "波高率 %.0f で mu 則が損をしていない: bits=%d 比=%.3f —— "
                    "適用条件の記述が嘘になる" % (1 / amp, bits, ratio))
    # mu=0 は一様量子化そのものに落ちる(曲線が効いていないときの見分け方)
    sig = 0.05 * np.sin(2 * np.pi * 11 * t)
    sig[0] = 1.0
    peak = float(np.max(np.abs(sig)))
    assert np.allclose(dsp.companding_mu_law(sig, 0.0, 6),
                       dsp.quantize(sig / peak, 6, "round") * peak)
    with pytest.raises(ValueError, match="mu"):
        dsp.companding_mu_law(sig, -1.0, 6)


def test_write_wav_returns_the_path_and_the_ledger_reads_back_a_signal(tmp_path):
    """★2026-10-11(台帳契約の門): 台帳は write_wav の出力を ``file``、read_wav / read_audio の
    出力を ``signal`` と宣言しているのに、write_wav は None、読む側は (x, rate) を返していた。
    write_wav は書いたパスを返し、台帳の入口(ops1d.call = fs.ledger)は宣言どおり信号を返す。
    直接呼ぶ dsp.read_wav は (x, rate) のまま(公開の返りは変えていない)。"""
    import ops1d
    x = 0.5 * np.sin(np.linspace(0, 20 * np.pi, 400))
    p = dsp.write_wav(str(tmp_path / "a.wav"), x, 8000)
    assert p == str(tmp_path / "a.wav")
    sig, rate = dsp.read_wav(p)                                # 直接の呼び方は (x, rate)
    assert rate == 8000 and sig.shape == (400,)
    for name in ("read_wav", "read_audio"):
        got = ops1d.call(name, p)
        assert isinstance(got, np.ndarray) and got.ndim == 1, name
        assert np.allclose(got, sig, atol=1e-4), name
