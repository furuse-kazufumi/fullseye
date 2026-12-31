# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""acoustics — condition monitoring and standard acoustic metrics on 1-D sound.

:mod:`dsp` already reads a WAV file, filters it, and takes its spectrum. That is
the *material*; this module is the *instrument*. The questions a machine's sound
is actually asked in the field are narrower and harder than "where is the
energy":

* **Which defect is that?** A rolling-element bearing with a spalled race does
  not ring at the defect frequency — it rings at a structural resonance, several
  kHz up, *amplitude-modulated* by the defect frequency, which is typically well
  under 200 Hz. The defect is invisible in the raw spectrum and obvious in the
  envelope spectrum. See :func:`envelope_spectrum` and
  :func:`bearing_defect_frequencies`.
* **Is that peak a machine order or a resonance?** If the shaft speed moves,
  every speed-locked component smears across the spectrum and every fixed
  resonance stays put. Resampling the signal onto the *shaft angle* axis makes
  the orders sharp again and the resonances smear instead. See
  :func:`angular_resample` and :func:`order_spectrum`.
* **How loud, by whose definition?** A level is meaningless without a stated
  reference and a stated frequency weighting. See :func:`equivalent_level`,
  :func:`weighting_response` and :func:`octave_spectrum`.
* **Did that vibration come from this excitation?** Two channels, a transfer
  function, and the coherence that says how much of the answer to believe. See
  :func:`transfer_function` and :func:`coherence`.

Everything here is numpy + scipy and deterministic. Every claim in these
docstrings was produced by running the code (``tests/test_acoustics.py`` and
``examples/acoustic_condition_monitoring.py`` re-derive them).

Method and its public sources
-----------------------------
* Short-time Fourier transform with weighted overlap-add inversion — Allen &
  Rabiner, *A Unified Approach to Short-Time Fourier Analysis and Synthesis*,
  Proc. IEEE 65(11), 1977; Griffin & Lim, IEEE TASSP 32(2), 1984. Exact
  reconstruction needs only the NOLA condition (the squared window sums to
  something strictly positive everywhere), not COLA; COLA is what makes
  *unmodified* overlap-add work without the division, and :func:`stft_cola_check`
  reports it separately.
* Envelope (high-frequency resonance) analysis of rolling-element bearings —
  Darlow, Badgley & Hogg, *Applications of High-Frequency Resonance Techniques
  for Bearing Diagnostics*, 1974; Randall & Antoni, *Rolling element bearing
  diagnostics — a tutorial*, MSSP 25(2), 2011.
* Bearing defect kinematics (cage / outer race / inner race / rolling element
  rates) — the standard epicyclic no-slip derivation, e.g. Harris, *Rolling
  Bearing Analysis*; reproduced from the geometry in
  :func:`bearing_defect_frequencies` rather than copied from a table.
* Computed order tracking by angular resampling — Fyfe & Munck, *Analysis of
  Computed Order Tracking*, MSSP 11(2), 1997.
* Cepstrum for periodic structure in the log spectrum (echo delay, sideband
  spacing) — Bogert, Healy & Tukey, *The Quefrency Alanysis of Time Series for
  Echoes*, 1963; Randall, *A history of cepstrum analysis*, MSSP 97, 2017.
* Spectral kurtosis as an impulsiveness-vs-frequency map — Antoni, *The spectral
  kurtosis: a useful tool for characterising non-stationary signals*, MSSP 20(2),
  2006.
* Fractional-octave band definition — the geometric construction ``f_c =
  f_ref * G**(x/b)`` with ``G = 10**(3/10)`` (base-ten) or ``G = 2``
  (base-two), band edges at ``f_c * G**(-+1/(2b))``. Computed from that
  definition; no published band table is transcribed.
* A- and C-frequency weighting — the pole frequencies of the classical weighting
  networks (20.598997, 107.65265, 737.86223, 12194.217 Hz), normalised so the
  response is exactly 0 dB at 1 kHz *by construction* rather than by adding a
  published offset constant. See :func:`weighting_response`.
* Welch-averaged auto/cross spectra, the H1 and H2 estimators and the ordinary
  coherence function — Welch, IEEE TAE 15(2), 1967; Bendat & Piersol,
  *Random Data: Analysis and Measurement Procedures*.

Conventions
-----------
* A **signal** is a 1-D float64 array. It is *not* required to lie in
  ``[-1, 1]`` — a calibrated pressure or acceleration record does not.
* A **sample rate** is always the argument named ``rate``, in hertz, and always
  comes immediately after the signal — the same order :mod:`dsp` uses.

  **The sample rate is the one error this module cannot catch, so it is worth
  being blunt about.** It is not in the array; it is a separate number, and a
  wrong one produces no exception, no NaN and no warning. Measured, on a
  correct recording of a bearing with a 107 Hz defect at 25600 Hz:

  =============  ==========================  =========  ==================
  rate passed    defect reported             A-w. Leq   loudest 1/3 octave
  =============  ==========================  =========  ==================
  25600 (true)   107.0000 Hz                 -1.2708    3162.3 Hz
  48000 (wrong)  **200.6250 Hz**             -2.2506    6309.6 Hz
  =============  ==========================  =========  ==================

  Every number moved, every number is plausible, and 200.6 Hz would be matched
  against the wrong bearing kinematics. What *can* be done is refuse the ways a
  wrong rate arrives silently, and that is done: strings, bools and complex
  numbers all raise. ``float("16000")`` succeeds, so without that refusal an
  unparsed configuration value becomes a sample rate; ``True`` promotes to 1 Hz.
* A **frequency** is in hertz, an **order** is in multiples of the shaft
  rotation rate, a **quefrency** is in seconds, and a **level** is in decibels
  relative to an explicitly supplied ``ref`` amplitude. There is no implicit
  20 uPa: this library never sees your microphone's calibration, so a default of
  ``ref=1.0`` means "dB relative to one unit of whatever you passed in" and
  says so. Pass ``ref=20e-6`` when your signal really is pascals.
* Spectrogram-shaped outputs are ``(n_freqs, n_frames)``, matching
  :func:`dsp.spectrogram`.
* Nothing above Nyquist is folded. A carrier, a band edge, an order or a
  requested angular resolution that the sample rate cannot represent raises
  ``ValueError`` naming the limit, following the refusal
  :func:`photoncount.tcspc_simulate` makes for a distance past the unambiguous
  range.

Where this sits next to what already exists
-------------------------------------------
* :mod:`dsp` owns audio I/O, Butterworth filtering, the plain spectrum and
  spectrogram, the Hilbert envelope, RMS, resampling and peak picking. **None of
  it is re-implemented here**: :func:`envelope_spectrum` calls ``dsp.bandpass``
  and ``dsp.envelope``, :func:`order_spectrum` is compared against
  ``dsp.spectrum``, and the examples read their input with ``dsp.read_wav``.
  What this module adds is everything ``dsp`` stops short of — invertible STFT,
  demodulation, order tracking, cepstrum, fractional-octave bands, weighting
  curves and two-channel estimators.
* :mod:`funct1d` owns generic 1-D function algebra (smoothing, derivative,
  integral, zero crossings, matching). Unchanged and freely composable: every
  array this module returns is an ordinary 1-D float64 array.
* :mod:`motionmag` measures **the same physical quantity — a small vibration —
  through a camera instead of a microphone.** There the observable is the local
  phase of an oriented sub-band and the answer is a displacement in pixels; here
  the observable is sound pressure and the answer is a modulation rate in hertz.
  The two are complementary, not overlapping: ``motionmag.displacement_series``
  returns a ``(T, 2)`` displacement waveform sampled at the camera's frame rate,
  which is an ordinary 1-D signal — feed a column of it to :func:`stft`,
  :func:`cepstrum` or :func:`envelope_spectrum` and the vibration a camera saw
  is analysed by exactly the machinery below. A camera at 240 fps reaches
  120 Hz; a microphone at 48 kHz reaches 24 kHz and sees the structural
  resonance the bearing actually rings at, which is why bearing diagnosis is an
  acoustic problem and modal shape visualisation is an optical one.
* :mod:`rangedoppler` owns array processing for **coherent narrowband
  radio-frequency** data: a complex baseband beat cube, a carrier wavelength,
  and a delay-and-sum beamformer whose steering vectors are phase ramps at that
  one wavelength. There is deliberately **no acoustic beamformer here**. A
  microphone array on a broadband real-valued signal is a different regime (the
  steering delays are fractional samples, not a single phase per element), and
  adding a second, incompatible beamformer to the repository would be worse than
  having none; if array acoustics is wanted later it belongs beside the existing
  one, sharing its steering-matrix code.
* :mod:`photoncount` supplies the fail-closed idiom this module follows for
  scalars, size caps and out-of-range refusals.
"""
from __future__ import annotations

import warnings
from functools import lru_cache
from math import comb

import numpy as np
from argcheck import result_dict_error

__all__ = [
    # transform
    "stft", "istft", "stft_cola_check",
    # synthesis (forward models — the ground truth generators)
    "synthesize_bearing_signal", "synthesize_speed_ramp",
    # bearing / rotating machinery
    "envelope_spectrum", "bearing_defect_frequencies", "spectral_kurtosis",
    "cepstrum",
    # order tracking
    "angular_resample", "order_spectrum",
    # acoustic metrics
    "octave_bands", "octave_spectrum", "weighting_response", "apply_weighting",
    "equivalent_level", "percentile_level", "calibrate_sound_pressure", "compare_recordings",
    # two-channel
    "coherence", "transfer_function", "gcc_delay",
    # limits
    "MAX_SAMPLES", "MAX_WINDOW", "MAX_STFT_ELEMENTS", "MAX_BANDS",
    "MAX_ANGULAR_SAMPLES", "FLOOR_DB",
]


# --------------------------------------------------------------------------- #
# Limits. Every one of these exists because a *small* argument can otherwise    #
# ask for a very large allocation: an STFT is n_freqs x n_frames, and a hop of  #
# 1 sample over a 2^20 window is 10^11 complex numbers from a one-second clip.  #
# The checks are applied to the raw object's element count **before** any       #
# promotion to float64, because a memory-mapped int8 record promotes 8x and the #
# cap must fire before the copy, not after.                                     #
# --------------------------------------------------------------------------- #

#: Largest accepted signal length (2^24 = 16.8 M samples, 350 s at 48 kHz).
MAX_SAMPLES = 1 << 24

#: Largest accepted analysis window / FFT length.
MAX_WINDOW = 1 << 20

#: Largest ``n_freqs * n_frames`` for any short-time transform. 2^24 complex128
#: is 268 MB, and the STFT machinery holds two such arrays at once.
MAX_STFT_ELEMENTS = 1 << 24

#: Largest number of fractional-octave bands in one request.
MAX_BANDS = 4096

#: Largest ``nfft / win``. Zero-padding a frame interpolates its spectrum and 2x
#: to 8x is ordinary practice, but the memory grows linearly in ``nfft`` while
#: the information does not grow at all. Found by adversarial audit: ``win=256,
#: nfft=2**20`` on a 1000-sample (8 kB) input passed the element cap — 11 frames
#: x 524289 bins is 5.77 M coefficients, under :data:`MAX_STFT_ELEMENTS` — and
#: allocated **92.3 MB**, an 11500x amplification from a small, innocuous input.
MAX_NFFT_RATIO = 16

#: Largest angle-domain record produced by :func:`angular_resample`.
MAX_ANGULAR_SAMPLES = 1 << 24

#: Levels are reported in dB and a level can legitimately be the log of exactly
#: zero (silence, a zero-mean band, an empty octave band). ``-inf`` would poison
#: every downstream average, so it is clamped here and the fact that it was
#: clamped is returned alongside the number.
FLOOR_DB = -200.0

#: Reference frequency of the fractional-octave and weighting constructions.
#: Both systems are *defined* to pass through 1 kHz, so this is the one number
#: that is a definition rather than a measurement.
F_REF_HZ = 1000.0

#: Pole frequencies of the classical A / C weighting networks, in hertz.
#: These four numbers are the definition of the curves; every decibel value this
#: module reports for a weighting is computed from them, so no published table
#: of attenuations is transcribed anywhere in this repository.
_W_F1 = 20.598997
_W_F2 = 107.65265
_W_F3 = 737.86223
_W_F4 = 12194.217


# --------------------------------------------------------------------------- #
# fail-closed input helpers                                                     #
# --------------------------------------------------------------------------- #
def _finite_scalar(v, name: str) -> float:
    """A real, finite Python float — or ``ValueError`` naming the problem.

    The string branch is the important one for this module. ``float("16000")``
    succeeds, so without it a sample rate that arrived as text from a config
    file, a JSON payload or a CSV header is accepted silently and **every
    frequency, order, quefrency and level below is then wrong by an unknown
    factor with no error anywhere**. The bool branch blocks ``True == 1``, which
    as a rate means a 1 Hz timebase. The complex branch blocks the silent loss
    of an imaginary part."""
    if np.ma.is_masked(v):
        raise ValueError("%s is a masked value — fill or drop it explicitly" % (name,))
    if isinstance(v, (complex, np.complexfloating)):
        raise ValueError("%s is complex — a rate / frequency / level is a real "
                         "quantity; coercion would silently drop the imaginary "
                         "part" % (name,))
    if isinstance(v, (bool, np.bool_)):
        raise ValueError("%s is a bool — refusing the silent True==1 promotion "
                         "(as a sample rate that would mean a 1 Hz timebase)"
                         % (name,))
    if isinstance(v, (str, bytes, np.str_, np.bytes_)):
        raise ValueError("%s is a string (%r) — a rate / frequency must be a "
                         "number; float(%r) would silently succeed and every "
                         "frequency computed from it would be wrong with no "
                         "error raised anywhere" % (name, v, v))
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s must be a real scalar, got %r"
                         % (name, type(v).__name__)) from None
    if not np.isfinite(f):
        raise ValueError("%s must be finite, got %r (NaN/Inf would propagate "
                         "through every result)" % (name, v))
    return f


def _positive(v, name: str) -> float:
    f = _finite_scalar(v, name)
    if f <= 0.0:
        raise ValueError("%s must be > 0, got %g" % (name, f))
    return f


def _nonneg(v, name: str) -> float:
    f = _finite_scalar(v, name)
    if f < 0.0:
        raise ValueError("%s must be >= 0, got %g" % (name, f))
    return f


def _count(v, name: str, lo: int, hi: int) -> int:
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)):
        raise ValueError("%s must be an int, got %r (a float window length or "
                         "bin count is almost always a unit mix-up)"
                         % (name, type(v).__name__))
    n = int(v)
    if n < lo or n > hi:
        raise ValueError("%s must be in [%d, %d], got %d (the cap is there so a "
                         "mistyped argument fails instead of allocating "
                         "gigabytes)" % (name, lo, hi, n))
    return n


def _seed(v, name: str = "seed"):
    if v is None:
        return None
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)):
        raise ValueError("%s must be None or an int, got %r"
                         % (name, type(v).__name__))
    return int(v)


def _rate(v, name: str = "rate") -> float:
    """A sample rate in hertz: real, finite, strictly positive."""
    return _positive(v, name)


def _as_signal(x, name: str, op: str, min_len: int = 2,
               cap: int = MAX_SAMPLES) -> np.ndarray:
    """Coerce to a validated finite 1-D float64 signal.

    The size cap is applied to the *incoming* object's element count, before
    ``np.ascontiguousarray(..., float64)`` runs, so an int8 or float32 record
    over the cap is refused without first making an 8x or 2x copy of it."""
    if np.ma.is_masked(x):
        raise ValueError("%s: %s is a masked array with masked entries — the "
                         "mask would be stripped and the raw values underneath "
                         "used; fill or drop them explicitly" % (op, name))
    size = getattr(x, "size", None)
    if size is None:
        try:
            size = len(x)
        except TypeError:
            size = None
    if size is not None and int(size) > cap:
        raise ValueError("%s: %s has %d samples, over the %d cap "
                         "(acoustics.MAX_SAMPLES). Checked before the float64 "
                         "promotion so an over-cap low-precision record is "
                         "refused without being copied first"
                         % (op, name, int(size), cap))
    if np.iscomplexobj(x):
        raise ValueError("%s: %s is complex — coercion to float64 would silently "
                         "discard the imaginary part; take .real / .imag / abs() "
                         "explicitly" % (op, name))
    arr = np.ascontiguousarray(x, dtype=np.float64)
    if arr.ndim != 1:
        raise ValueError("%s: %s must be a 1-D signal, got a %d-D array of shape "
                         "%r — nothing is flattened or reshaped silently"
                         % (op, name, arr.ndim, tuple(np.shape(x))))
    if arr.size < min_len:
        raise ValueError("%s: %s has %d sample(s), need at least %d"
                         % (op, name, arr.size, min_len))
    if arr.size > cap:                       # lists only reach the cap here
        raise ValueError("%s: %s has %d samples, over the %d cap "
                         "(acoustics.MAX_SAMPLES)" % (op, name, arr.size, cap))
    if not np.isfinite(arr).all():
        n = int((~np.isfinite(arr)).sum())
        raise ValueError("%s: %s has %d non-finite sample(s) (NaN/Inf) — refusing "
                         "(one poisoned sample spreads over the whole spectrum "
                         "through the FFT)" % (op, name, n))
    return arr


def _check_choice(v, allowed, name: str, op: str) -> str:
    if not isinstance(v, str):
        raise ValueError("%s: %s must be one of %r, got %r"
                         % (op, name, tuple(allowed), type(v).__name__))
    s = v.lower()
    if s not in allowed:
        raise ValueError("%s: %s must be one of %r, got %r"
                         % (op, name, tuple(allowed), v))
    return s


def _db_power(power, ref_power: float, floor_db: float = FLOOR_DB):
    """``10*log10(power / ref_power)`` with an explicit floor instead of -inf.

    Returns ``(level, clamped)`` for a scalar, or ``(levels, clamped_mask)`` for
    an array. A band with exactly zero energy is a real case, not an error, and
    ``-inf`` in a level array poisons every mean taken over it afterwards."""
    p = np.asarray(power, np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        lvl = 10.0 * np.log10(p / ref_power)
    clamped = ~np.isfinite(lvl) | (lvl < floor_db)
    lvl = np.where(clamped, floor_db, lvl)
    if p.ndim == 0:
        return float(lvl), bool(clamped)
    return lvl, clamped


def _window_values(window, n: int, op: str) -> np.ndarray:
    """A periodic (``fftbins=True``) analysis window of length *n*.

    Periodic, not symmetric: the symmetric Hann that ``numpy.hanning`` returns
    is **not** COLA at hop = win/2, and the periodic one is exactly constant
    there. :func:`dsp.spectrogram` uses the symmetric form, which is fine for a
    magnitude display and wrong for an invertible transform, so the difference is
    named here rather than left to be discovered."""
    from scipy.signal import get_window
    if isinstance(window, np.ndarray) or isinstance(window, (list, tuple)) and (
            window and not isinstance(window[0], str)):
        w = np.ascontiguousarray(window, dtype=np.float64)
        if w.ndim != 1 or w.size != n:
            raise ValueError("%s: an explicit window array must be 1-D of length "
                             "win=%d, got shape %r" % (op, n, tuple(np.shape(w))))
    else:
        if not isinstance(window, (str, tuple)):
            raise ValueError("%s: window must be a name, a (name, param) tuple, "
                             "or an array of length win; got %r"
                             % (op, type(window).__name__))
        try:
            w = np.asarray(get_window(window, n, fftbins=True), np.float64)
        except Exception as exc:
            raise ValueError("%s: unknown window %r (%s)" % (op, window, exc)) from None
    if not np.isfinite(w).all():
        raise ValueError("%s: window has non-finite values" % (op,))
    if not np.any(w != 0.0):
        raise ValueError("%s: window is identically zero — every frame would be "
                         "zero and every level -inf" % (op,))
    return w


# --------------------------------------------------------------------------- #
# 1. Short-time Fourier transform (invertible)                                  #
# --------------------------------------------------------------------------- #
def _stft_geometry(n: int, win: int, hop: int, op: str):
    """Padding and frame starts such that every original sample is covered.

    The signal is padded by a full window on each side so the first and last
    real samples sit under the flat part of the overlap sum, and the tail is
    extended until a whole number of hops fits."""
    pad_left = win
    total = n + 2 * win
    extra = (-(total - win)) % hop
    padded = total + extra
    starts = np.arange(0, padded - win + 1, hop, dtype=np.int64)
    return pad_left, padded, starts


def _one_sided_rows(n_fft: int) -> list:
    """Rows of an ``rfft`` without a mirrored partner: DC, and Nyquist for even n."""
    return [0, n_fft // 2] if n_fft % 2 == 0 else [0]


def stft(x, rate, win=256, hop=None, window="hann", nfft=None, scaling="none"):
    """Short-time Fourier transform that keeps the phase and can be inverted.

    :func:`dsp.spectrogram` returns magnitudes, which is all a display needs and
    strictly less than an analysis needs: a magnitude spectrogram cannot be
    turned back into a signal, so there is no path in :mod:`dsp` that filters or
    modifies a signal in the time-frequency plane and comes back. This is that
    path, and the test of it is that the round trip is exact.

    Returns a dict (the transform plus everything :func:`istft` needs to undo
    it):

    ``spectra``
        complex128 ``(n_freqs, n_frames)``, same orientation as
        :func:`dsp.spectrogram`.
    ``freqs``, ``times``
        bin centre frequencies in Hz and frame start times in seconds. Frame
        time 0.0 is the first *original* sample, so the leading pad does not
        shift the time axis.

        **``times[0]`` is therefore negative**, and that is the consequence of
        the sentence above rather than an error: the first frames start inside
        the leading pad. Measured on 1.0 s at 16 kHz with ``win=256, hop=128``,
        ``times[0] = -0.016000`` and ``times[-1] = 1.000000``, a span 1.6 %
        wider than the record. Do not hand ``times[0]`` and ``times[-1]``
        straight to a plot's time extent — the picture then claims a
        time-frequency surface wider than the recording, whose outermost columns
        are half-empty frames. Use ``times[interior]``, whose first value is
        exactly ``0.000000``, for anything that has to line up with the signal.
    ``rate``, ``win``, ``hop``, ``nfft``, ``length``, ``pad_left``, ``scale``,
    ``scaling``, ``window``, ``window_values``
        the geometry, kept so the inverse needs no arguments.
    ``nola_min``
        the smallest value of the squared-window overlap sum over the original
        samples. Reconstruction divides by this sum, so a value of zero means
        some sample is not reconstructible; it is refused up front rather than
        producing a hole.
    ``interior``
        boolean mask over frames, true for the frames that lie **entirely inside
        the original signal**. The transform pads by a full window at each end so
        that inversion is exact, and the frames straddling that pad see part
        zeros — they are correct as coefficients but they are not representative,
        and any statistic averaged over *all* frames is therefore biased low.
        Measured on 16384 samples of unit-variance white noise, win = 1024,
        hop = 512: the ``"density"`` spectrum integrates to 0.9073 over all 35
        frames and to 0.9933 over the 31 interior ones (the signal's own variance
        is 0.9923). :func:`spectral_kurtosis` uses this mask for exactly that
        reason — a half-empty frame looks impulsive.

    **Normalisation is explicit**, because a windowed spectrum has no single
    natural amplitude and a plausible-looking dB number is the usual result of
    leaving it implicit. ``scaling`` selects a real factor applied to every
    coefficient, recorded as ``scale`` and divided out again by :func:`istft`:

    * ``"none"`` (default) — the raw ``rfft`` of the windowed frame.
    * ``"amplitude"`` — ``2 / sum(w)``. A sinusoid of amplitude ``A`` sitting on
      a bin centre then reads ``|Z| = A``. Measured on a 1 kHz, amplitude-0.7
      tone at 16 kHz with a 256-sample periodic Hann, over the interior frames:
      ``|Z|`` ranges 0.699999999999999 to 0.700000000000001.
      DC and Nyquist read twice their amplitude under this convention (they are
      not two-sided), which is the standard caveat and is not corrected for.
    * ``"density"`` — ``sqrt(2 / (rate * sum(w**2)))``, so ``|Z|**2`` is a
      single-sided power spectral density in units^2/Hz. DC and (for an even
      ``nfft``) Nyquist have no mirrored partner, so those two rows carry
      ``sqrt(1 / (rate * sum(w**2)))``; the dict then has a key ``edge_scale``
      = ``1/sqrt(2)`` and :func:`istft` undoes it. Measured on 16384
      samples of white noise at 16 kHz (win 1024, hop 512): the PSD integrates
      to 0.9933 over the interior frames against the record's own variance
      0.9923, and to 0.9073 if the pad frames are included — see ``interior``.

    **Raises** ``ValueError``: non-1-D / non-finite / complex / masked input,
    ``rate <= 0``, a string or bool rate, ``hop`` outside ``[1, win]``,
    ``nfft < win``, an unknown window, an all-zero window, a transform over
    :data:`MAX_STFT_ELEMENTS`, and a window/hop pair whose squared overlap sum
    touches zero (NOLA violated — the round trip would be silently lossy).
    """
    op = "stft"
    fs = _rate(rate)
    arr = _as_signal(x, "x", op, min_len=1)
    w_len = _count(win, "win", 2, MAX_WINDOW)
    h = w_len // 2 if hop is None else _count(hop, "hop", 1, MAX_WINDOW)
    if h > w_len:
        raise ValueError("%s: hop=%d is larger than win=%d — the frames would "
                         "not overlap and %d sample(s) between every pair of "
                         "frames would be dropped from the transform entirely"
                         % (op, h, w_len, h - w_len))
    n_fft = w_len if nfft is None else _count(nfft, "nfft", 2, MAX_WINDOW)
    if n_fft < w_len:
        raise ValueError("%s: nfft=%d is below win=%d — the window would be "
                         "truncated, not zero-padded" % (op, n_fft, w_len))
    if n_fft > MAX_NFFT_RATIO * w_len:
        raise ValueError("%s: nfft=%d is %.0fx win=%d, over the %dx cap "
                         "(acoustics.MAX_NFFT_RATIO). Zero-padding interpolates "
                         "the spectrum and adds no information, but the "
                         "allocation grows linearly in nfft — measured, "
                         "win=256 nfft=2**20 on a 1000-sample input passes the "
                         "coefficient cap and still asks for 92 MB"
                         % (op, n_fft, n_fft / float(w_len), w_len,
                            MAX_NFFT_RATIO))
    mode = _check_choice(scaling, ("none", "amplitude", "density"), "scaling", op)
    w = _window_values(window, w_len, op)

    n = arr.size
    pad_left, padded, starts = _stft_geometry(n, w_len, h, op)
    n_freqs = n_fft // 2 + 1
    if starts.size * n_freqs > MAX_STFT_ELEMENTS:
        raise ValueError("%s: the transform would be %d frames x %d bins = %d "
                         "coefficients, over the %d cap "
                         "(acoustics.MAX_STFT_ELEMENTS). n=%d, win=%d, hop=%d, "
                         "nfft=%d — a small signal with a small hop is the usual "
                         "way to reach this"
                         % (op, starts.size, n_freqs, starts.size * n_freqs,
                            MAX_STFT_ELEMENTS, n, w_len, h, n_fft))

    buf = np.zeros(padded, np.float64)
    buf[pad_left:pad_left + n] = arr
    frames = np.lib.stride_tricks.sliding_window_view(buf, w_len)[starts]
    spec = np.fft.rfft(frames * w[None, :], n=n_fft, axis=1).T

    wsum = np.zeros(padded, np.float64)
    w2 = w * w
    for s in starts:
        wsum[s:s + w_len] += w2
    nola_min = float(wsum[pad_left:pad_left + n].min()) if n else float(wsum.min())
    if nola_min <= 0.0:
        raise ValueError("%s: the squared window overlap sum touches %g inside "
                         "the signal (window=%r, win=%d, hop=%d). Inversion "
                         "divides by that sum, so those samples are not "
                         "recoverable — the round trip would silently lose them. "
                         "Use a smaller hop or a window without interior zeros"
                         % (op, nola_min, window, w_len, h))

    if mode == "amplitude":
        scale = 2.0 / float(w.sum()) if float(w.sum()) != 0.0 else 1.0
    elif mode == "density":
        scale = float(np.sqrt(2.0 / (fs * float((w * w).sum()))))
    else:
        scale = 1.0
    if scale != 1.0:
        spec = spec * scale
    extra_keys = {}
    if mode == "density":                    # DC / Nyquist are not two-sided
        extra_keys["edge_scale"] = float(np.sqrt(0.5))
        spec[_one_sided_rows(n_fft)] *= extra_keys["edge_scale"]

    freqs = np.fft.rfftfreq(n_fft, d=1.0 / fs)
    times = (starts.astype(np.float64) - pad_left) / fs
    interior = (starts >= pad_left) & (starts + w_len <= pad_left + n)
    return {
        "spectra": np.ascontiguousarray(spec),
        "freqs": freqs,
        "times": times,
        "interior": interior,
        "rate": fs, "win": w_len, "hop": h, "nfft": n_fft,
        "length": int(n), "pad_left": int(pad_left), "padded": int(padded),
        "scale": float(scale), "scaling": mode,
        "window": window if isinstance(window, str) else "array",
        "window_values": w,
        "nola_min": nola_min,
        "n_frames": int(starts.size),
        **extra_keys,
    }


def istft(transform):
    """Invert :func:`stft` by weighted overlap-add — exactly.

    Weighted overlap-add divides the synthesised sum by the overlap sum of the
    *squared* window, which makes the reconstruction exact for any window and
    hop satisfying NOLA, not only for the COLA pairs. :func:`stft` refuses the
    NOLA violation up front, so if the transform was produced by it the inverse
    cannot be lossy.

    Measured round-trip error, ``max |x - istft(stft(x))|`` on 4096 samples of
    white noise (float64, so 2.2e-16 is one ulp of the largest sample):

    ===============  ====  ====  =========  =========
    window           win   hop   max error  nola_min
    ===============  ====  ====  =========  =========
    hann             256   128   1.33e-15   0.5
    hann             256   64    1.33e-15   1.5
    hann             256   255   2.73e-12   2.27e-08
    hamming          256   128   1.33e-15   0.5832
    blackman         512   128   1.33e-15   1.206
    flattop          256   64    1.33e-15   0.396
    boxcar           256   128   8.88e-16   2.0
    hann (nfft 512)  256   128   1.33e-15   0.5
    ===============  ====  ====  =========  =========

    Read the third row's two columns together. ``hop = 255`` on a 256-sample
    window overlaps by one sample, which breaks plain (unweighted) overlap-add
    completely; weighted overlap-add still inverts it, but only to 2.7e-12
    rather than 1.3e-15, because the squared-window overlap sum falls to
    2.3e-08 and the reconstruction divides by it. NOLA is satisfied and the
    result is four orders of magnitude less accurate than every other row —
    which is why ``nola_min`` is *returned* and not merely checked. A NOLA
    minimum that is small but positive is a conditioning warning, and there is
    no threshold at which it stops being one, so no threshold is invented here.

    **Raises** ``ValueError``: a dict missing any key :func:`stft` writes, a
    ``spectra`` whose shape disagrees with the recorded ``nfft`` / frame count,
    or a non-complex ``spectra``.
    """
    op = "istft"
    if not isinstance(transform, dict):
        raise ValueError(result_dict_error(transform,
            '%s: expected the dict returned by stft(), got %r' % (op, type(transform).__name__)))
    need = ("spectra", "rate", "win", "hop", "nfft", "length", "pad_left",
            "padded", "scale", "window_values")
    miss = [k for k in need if k not in transform]
    if miss:
        raise ValueError("%s: the transform dict is missing %r — it must be the "
                         "dict stft() returned, unmodified apart from 'spectra'"
                         % (op, miss))
    spec = transform["spectra"]
    if not isinstance(spec, np.ndarray) or spec.ndim != 2:
        raise ValueError("%s: spectra must be a 2-D (n_freqs, n_frames) array, "
                         "got %r" % (op, type(spec).__name__))
    if spec.dtype.kind != "c":
        raise ValueError("%s: spectra is %s, not complex — a magnitude "
                         "spectrogram has no phase and cannot be inverted; "
                         "that is exactly why dsp.spectrogram is not invertible"
                         % (op, spec.dtype))
    if not np.isfinite(spec).all():
        raise ValueError("%s: spectra has non-finite coefficients — refusing"
                         % (op,))
    w = np.ascontiguousarray(transform["window_values"], np.float64)
    w_len = int(transform["win"])
    h = int(transform["hop"])
    n_fft = int(transform["nfft"])
    n = int(transform["length"])
    pad_left = int(transform["pad_left"])
    padded = int(transform["padded"])
    scale = float(transform["scale"])
    if spec.shape[0] != n_fft // 2 + 1:
        raise ValueError("%s: spectra has %d frequency bins but nfft=%d implies "
                         "%d — the transform dict and the array disagree"
                         % (op, spec.shape[0], n_fft, n_fft // 2 + 1))
    starts = np.arange(0, padded - w_len + 1, h, dtype=np.int64)
    if spec.shape[1] != starts.size:
        raise ValueError("%s: spectra has %d frames but the recorded geometry "
                         "(padded=%d, win=%d, hop=%d) implies %d"
                         % (op, spec.shape[1], padded, w_len, h, starts.size))

    spec = spec / scale
    if "edge_scale" in transform:            # absent in a transform without it
        spec[_one_sided_rows(n_fft)] /= float(transform["edge_scale"])
    frames = np.fft.irfft(spec.T, n=n_fft, axis=1)[:, :w_len]
    acc = np.zeros(padded, np.float64)
    wsum = np.zeros(padded, np.float64)
    w2 = w * w
    for i, s in enumerate(starts):
        acc[s:s + w_len] += frames[i] * w
        wsum[s:s + w_len] += w2
    out = acc[pad_left:pad_left + n]
    den = wsum[pad_left:pad_left + n]
    if n and float(den.min()) <= 0.0:
        raise ValueError("%s: the squared window overlap sum touches zero inside "
                         "the reconstructed range — the geometry in the dict was "
                         "modified after stft() produced it" % (op,))
    return np.ascontiguousarray(out / den)


def stft_cola_check(window="hann", win=256, hop=None):
    """Does this (window, hop) pair satisfy COLA, and how exactly?

    COLA — the analysis windows summing to a constant over the hop lattice — is
    what lets plain overlap-add work without a division. It is *not* required by
    :func:`istft`, which is weighted, but it is required by anything that
    overlap-adds modified frames without renormalising, and getting it wrong
    produces a periodic amplitude ripple at ``rate/hop`` Hz that looks like
    tremolo rather than like a bug.

    Returns a dict: ``cola`` (bool), ``constant`` (the mean of the overlap sum),
    ``max_deviation`` (absolute), ``relative_deviation``, ``nola`` (bool),
    ``min_squared_sum``, plus the geometry.

    Measured (periodic windows, ``relative_deviation`` of the plain sum):

    ========  ====  ====  ==================  ========  ====
    window    win   hop   relative_deviation  constant  COLA
    ========  ====  ====  ==================  ========  ====
    hann      256   128   4.44e-16            1.00      yes
    hann      256   64    2.22e-16            2.00      yes
    hann      256   85    1.48e-03            1.506     no
    hamming   256   128   2.06e-16            1.08      yes
    blackman  256   128   1.91e-01            0.84      no
    blackman  256   64    3.97e-16            1.68      yes
    boxcar    256   128   0.00e+00            2.00      yes
    ========  ====  ====  ==================  ========  ====

    The two blackman rows are the useful ones: the same window is COLA at
    hop = win/4 and 19 % off at hop = win/2, so "which window" is not the
    question — the pair is. The boxcar row was worth measuring rather than
    assuming: a rectangular window at 50 % overlap sums to exactly 2 and is
    COLA, which is the opposite of the usual intuition about it. Note also that
    the constant is not 1 in general — an overlap-add that does not divide by it
    is off by a *gain*, which is the failure that looks like a working system.

    **Raises** ``ValueError``: unknown / all-zero window, ``hop`` outside
    ``[1, win]``, ``win`` outside ``[2, MAX_WINDOW]``.
    """
    op = "stft_cola_check"
    w_len = _count(win, "win", 2, MAX_WINDOW)
    h = w_len // 2 if hop is None else _count(hop, "hop", 1, MAX_WINDOW)
    if h > w_len:
        raise ValueError("%s: hop=%d is larger than win=%d" % (op, h, w_len))
    w = _window_values(window, w_len, op)
    reps = max(4, 2 * (w_len // h) + 4)
    span = reps * h + w_len
    s1 = np.zeros(span, np.float64)
    s2 = np.zeros(span, np.float64)
    for i in range(reps):
        s1[i * h:i * h + w_len] += w
        s2[i * h:i * h + w_len] += w * w
    lo = w_len
    hi = span - w_len
    core1 = s1[lo:hi]
    core2 = s2[lo:hi]
    const = float(core1.mean())
    dev = float(np.abs(core1 - const).max()) if core1.size else 0.0
    rel = dev / abs(const) if const != 0.0 else float("inf") if dev > 0 else 0.0
    return {
        "cola": bool(rel <= 1e-12),
        "constant": const,
        "max_deviation": dev,
        "relative_deviation": float(rel),
        "nola": bool(core2.size and float(core2.min()) > 0.0),
        "min_squared_sum": float(core2.min()) if core2.size else 0.0,
        "window": window if isinstance(window, str) else "array",
        "win": w_len, "hop": h,
    }


# --------------------------------------------------------------------------- #
# 2. Forward models. Answers known before the measurement is made.              #
# --------------------------------------------------------------------------- #
def synthesize_bearing_signal(rate=25600.0, duration=1.0, carrier_hz=3000.0,
                              defect_hz=107.0, modulation=0.5, mode="am",
                              damping=0.05, noise_sigma=0.0, seed=None):
    """A resonance amplitude-modulated at a known defect rate — the ground truth.

    This is the whole reason envelope analysis exists, built forwards so the
    answer is known before the measurement. A spall on a bearing race does not
    radiate at the defect rate; it strikes a structure that rings at a much
    higher resonance, once per defect passage. What reaches the microphone is a
    **carrier at the resonance, modulated at the defect rate**, and the defect
    rate itself is not present in the signal as a frequency component at all.

    ``mode="am"`` gives the exactly analysable case,
    ``x(t) = (1 + m cos(2 pi f_d t)) sin(2 pi f_c t)``. Its analytic envelope is
    exactly ``1 + m cos(2 pi f_d t)`` for ``m < 1``, so the single-sided envelope
    spectrum has a line of amplitude **exactly m** at ``f_d`` and nothing else.
    Measured with ``m = 0.5``: :func:`envelope_spectrum` returns a peak at
    107.000000 Hz of amplitude 0.499677 (the 0.06 % shortfall is the band-pass
    filter rolling off across the two sidebands, not the demodulation).

    ``mode="impulse"`` gives the physically shaped case: an impulse train at
    ``f_d``, each impulse ringing down as ``exp(-2 pi zeta f_c t) sin(2 pi f_c
    t)``. The envelope spectrum then shows ``f_d`` **and its harmonics**, which
    is what a real record looks like. Measured with ``f_d = 107`` Hz: the
    envelope-spectrum peak is at 107.000000 Hz and the harmonics at 214 and
    321 Hz carry 0.6542 and 0.4748 of the fundamental's amplitude.

    In am mode the raw spectrum has **nothing** at ``f_d``: measured, the raw
    single-sided amplitude at 107 Hz is 4.3e-16, while the carrier reads
    1.000000 and each sideband at 2893 and 3107 Hz reads 0.250000 — exactly
    ``m/2``, as amplitude modulation requires. In impulse mode the raw amplitude
    at 107 Hz is 0.01165, not zero (an impulse train is not a pure product), but
    still 18x below what the envelope spectrum recovers from the same record.

    **Raises** ``ValueError``: any non-real / non-finite / string / bool scalar,
    ``rate <= 0``, ``duration <= 0``, ``modulation`` outside ``[0, 1)`` in am
    mode (at ``m >= 1`` the envelope is ``|1 + m cos|``, which folds and puts
    energy at ``2 f_d`` — a rectified envelope, not the modulation), ``damping``
    outside ``(0, 1)`` in impulse mode, a total length over :data:`MAX_SAMPLES`, and — the one
    that matters — **any requested frequency at or above Nyquist, including the
    upper modulation sideband** ``f_c + f_d``. An aliased carrier would come
    back as a plausible signal at the wrong frequency with no error.
    """
    op = "synthesize_bearing_signal"
    fs = _rate(rate)
    dur = _positive(duration, "duration")
    fc = _positive(carrier_hz, "carrier_hz")
    fd = _positive(defect_hz, "defect_hz")
    m = _nonneg(modulation, "modulation")
    zeta = _finite_scalar(damping, "damping")
    sigma = _nonneg(noise_sigma, "noise_sigma")
    s = _seed(seed)
    if sigma > 0.0 and s is None:
        # 敵対的検証 2026-11-05 第 2 巡 T7: 以前は default_rng(None) で呼ぶたびに雑音が変わった
        raise ValueError("%s: noise needs an explicit integer seed (seed=None would draw fresh noise on every call)" % op)
    kind = _check_choice(mode, ("am", "impulse"), "mode", op)
    nyq = 0.5 * fs
    n = int(round(dur * fs))
    if n < 2:
        raise ValueError("%s: duration=%g s at rate=%g Hz is %d sample(s)"
                         % (op, dur, fs, n))
    if n > MAX_SAMPLES:
        raise ValueError("%s: duration=%g s at rate=%g Hz is %d samples, over "
                         "the %d cap (acoustics.MAX_SAMPLES)"
                         % (op, dur, fs, n, MAX_SAMPLES))
    if fc >= nyq:
        raise ValueError("%s: carrier_hz=%g is at or above the Nyquist frequency "
                         "%g Hz (rate=%g). It would alias to %g Hz and the "
                         "result would look like a perfectly good signal at the "
                         "wrong frequency; refusing to fabricate that"
                         % (op, fc, nyq, fs, abs(fc - fs * round(fc / fs))))
    if fd >= nyq:
        raise ValueError("%s: defect_hz=%g is at or above the Nyquist frequency "
                         "%g Hz (rate=%g)" % (op, fd, nyq, fs))
    if fc + fd >= nyq:
        raise ValueError("%s: the upper modulation sideband carrier_hz + "
                         "defect_hz = %g Hz is at or above Nyquist %g Hz. The "
                         "carrier alone fits but the modulation does not, so the "
                         "sideband would fold down and the envelope spectrum "
                         "would show a defect rate that is not there"
                         % (op, fc + fd, nyq))
    if fd >= fc:
        raise ValueError("%s: defect_hz=%g must be below carrier_hz=%g — the "
                         "modulation has to be slower than what it modulates, "
                         "otherwise 'envelope' and 'carrier' swap meaning"
                         % (op, fd, fc))
    t = np.arange(n, dtype=np.float64) / fs
    if kind == "am":
        if m >= 1.0:
            raise ValueError("%s: modulation=%g must be < 1 in mode='am'. At "
                             "m >= 1 the analytic envelope is |1 + m cos|, which "
                             "rectifies and puts a line at 2*defect_hz — the "
                             "envelope spectrum would report twice the defect "
                             "rate with no error raised" % (op, m))
        x = (1.0 + m * np.cos(2.0 * np.pi * fd * t)) * np.sin(2.0 * np.pi * fc * t)
    else:
        if not 0.0 < zeta < 1.0:
            raise ValueError("%s: damping=%g must lie in (0, 1) — it is the "
                             "resonance's damping ratio" % (op, zeta))
        x = np.zeros(n, np.float64)
        period = fs / fd
        ring_len = int(min(n, max(8, np.ceil(4.0 / (2.0 * np.pi * zeta * fc / fs)))))
        tau = np.arange(ring_len, dtype=np.float64) / fs
        ring = np.exp(-2.0 * np.pi * zeta * fc * tau) * np.sin(2.0 * np.pi * fc * tau)
        k = 0
        while True:
            i0 = int(round(k * period))
            if i0 >= n:
                break
            seg = min(ring_len, n - i0)
            x[i0:i0 + seg] += ring[:seg]
            k += 1
        peak = float(np.abs(x).max())
        if peak > 0.0:
            x = x / peak
    if sigma > 0.0:
        rng = np.random.default_rng(s)
        x = x + sigma * rng.standard_normal(n)
    return np.ascontiguousarray(x)


def synthesize_speed_ramp(rate=5000.0, duration=4.0, rpm_start=600.0,
                          rpm_end=1800.0, orders=(1.0, 3.5),
                          amplitudes=None, resonance_hz=None,
                          noise_sigma=0.0, seed=None):
    """A run-up: components locked to shaft *order*, optionally one fixed in Hz.

    Order tracking has no meaning at constant speed, so its ground truth needs a
    signal whose shaft rate moves. Here the shaft rate ramps linearly from
    ``rpm_start`` to ``rpm_end`` and each component's instantaneous phase is
    ``2 pi * order * revolutions(t)`` — so it is locked to the shaft *exactly*,
    by construction, and its order is known to machine precision.

    ``resonance_hz`` adds one component at a **fixed frequency** instead. That is
    the discriminating case: after angular resampling an order stays put and a
    resonance smears, which is the whole diagnostic value of the transform.

    Returns a dict, because a speed record without its speed profile is not
    analysable: ``signal`` (the waveform), ``rpm`` (per-sample shaft rate),
    ``revolutions`` (cumulative, per-sample), ``rate``, ``duration``,
    ``orders``, ``total_revolutions``, ``resonance_hz``, and
    ``max_component_hz``.

    **Raises** ``ValueError``: non-real / string / bool scalars, non-positive
    ``rate`` / ``duration`` / ``rpm_start`` / ``rpm_end``, an empty or non-finite
    ``orders``, an ``amplitudes`` of the wrong length, a length over
    :data:`MAX_SAMPLES`, and **any component reaching Nyquist at the fastest
    point of the ramp** — checked at ``max(rpm)``, not at the mean, because a
    ramp that is legal on average can alias at its top end and produce a
    perfectly plausible spectrum.
    """
    op = "synthesize_speed_ramp"
    fs = _rate(rate)
    dur = _positive(duration, "duration")
    r0 = _positive(rpm_start, "rpm_start")
    r1 = _positive(rpm_end, "rpm_end")
    sigma = _nonneg(noise_sigma, "noise_sigma")
    s = _seed(seed)
    if sigma > 0.0 and s is None:
        # 敵対的検証 2026-11-05 第 2 巡 T7: 以前は default_rng(None) で呼ぶたびに雑音が変わった
        raise ValueError("%s: noise needs an explicit integer seed (seed=None would draw fresh noise on every call)" % op)
    ords = np.atleast_1d(np.asarray(
        [_positive(o, "orders[%d]" % i) for i, o in enumerate(np.atleast_1d(orders))],
        np.float64))
    if ords.size == 0:
        raise ValueError("%s: orders is empty" % (op,))
    if amplitudes is None:
        amps = np.ones(ords.size, np.float64)
    else:
        amps = np.atleast_1d(np.asarray(
            [_finite_scalar(a, "amplitudes[%d]" % i)
             for i, a in enumerate(np.atleast_1d(amplitudes))], np.float64))
        if amps.size != ords.size:
            raise ValueError("%s: amplitudes has %d entries but orders has %d"
                             % (op, amps.size, ords.size))
    n = int(round(dur * fs))
    if n < 4:
        raise ValueError("%s: duration=%g s at rate=%g Hz is %d sample(s)"
                         % (op, dur, fs, n))
    if n > MAX_SAMPLES:
        raise ValueError("%s: %d samples, over the %d cap"
                         % (op, n, MAX_SAMPLES))
    nyq = 0.5 * fs
    f_shaft_max = max(r0, r1) / 60.0
    top = float(ords.max()) * f_shaft_max
    if top >= nyq:
        raise ValueError("%s: order %g at the fastest shaft rate %g rpm is %g Hz, "
                         "at or above Nyquist %g Hz (rate=%g). The ramp is legal "
                         "at its slow end and aliases at its fast end, which "
                         "produces a component that sweeps the wrong way with no "
                         "error anywhere" % (op, float(ords.max()),
                                             max(r0, r1), top, nyq, fs))
    if resonance_hz is not None:
        fres = _positive(resonance_hz, "resonance_hz")
        if fres >= nyq:
            raise ValueError("%s: resonance_hz=%g is at or above Nyquist %g Hz"
                             % (op, fres, nyq))
    else:
        fres = None

    t = np.arange(n, dtype=np.float64) / fs
    f0 = r0 / 60.0
    f1 = r1 / 60.0
    slope = (f1 - f0) / dur
    rev = f0 * t + 0.5 * slope * t * t          # exact integral of a linear ramp
    rpm = 60.0 * (f0 + slope * t)
    x = np.zeros(n, np.float64)
    for a, o in zip(amps, ords):
        x += a * np.sin(2.0 * np.pi * o * rev)
    if fres is not None:
        x += np.sin(2.0 * np.pi * fres * t)
    if sigma > 0.0:
        rng = np.random.default_rng(s)
        x = x + sigma * rng.standard_normal(n)
    return {
        "signal": np.ascontiguousarray(x),
        "rpm": np.ascontiguousarray(rpm),
        "revolutions": np.ascontiguousarray(rev),
        "rate": fs, "duration": dur,
        "orders": ords, "amplitudes": amps,
        "total_revolutions": float(rev[-1]),
        "resonance_hz": fres,
        "max_component_hz": float(top),
    }


# --------------------------------------------------------------------------- #
# 3. Bearing / rotating machinery diagnostics                                   #
# --------------------------------------------------------------------------- #

def _prominence(peak: float, med: float) -> float:
    """ピークの卓越度 ``peak / med``。分母 0 を**意味で場合分け**する。

    * ``med > 0``           -> 比をそのまま
    * ``med == 0, peak == 0`` -> **0.0**。帯域に何も無い(無音・全帯域除去)。
      ここを ``inf`` にすると「何も無い」が「最強の共振」に化ける
    * ``med == 0, peak > 0``  -> ``inf``。**雑音床ゼロの上に立つ単一線スペクトル**で、
      これは本当に無限に卓越している。もっともらしい有限値に潰さない
      (``ops.NONFINITE_IS_MEANINGFUL`` と同じ考え方)
    """
    if med > 0.0:
        return peak / med
    return float("inf") if peak > 0.0 else 0.0


#: ピーク近傍の雑音床を測る窓(片側 [Hz])と、ピーク自身を除く幅(片側 [Hz])。
#: 50 Hz は軸受の欠陥高調波(107, 214, 321 …)を窓に入れないための値で、
#: 5 Hz はピークの裾(窓関数と有限長による広がり)を雑音床に数えないための値。
_LOCAL_HALF_HZ = 50.0
_LOCAL_EXCLUDE_HZ = 5.0
#: 窓が細かすぎる(短い記録)ときの下限[ビン]。中央値が 2-3 点では意味を持たない。
_LOCAL_MIN_BINS = 8


#: 次数スペクトル用の窓(片側 [次数])と除外幅。周波数ではなく回転次数の軸なので
#: Hz の値は使えない。2 次は軸受の欠陥次数(内輪 5.4、外輪 3.6 など)を
#: 窓に入れないための値、0.2 次はピークの裾。
_LOCAL_HALF_ORDER = 2.0
_LOCAL_EXCLUDE_ORDER = 0.2


def _local_prominence(mag, freqs, i, half=None, exclude=None):
    """ピークが**近傍**からどれだけ立っているか。``(比, 近傍の中央値)`` を返す。

    :func:`_prominence` の大域中央値は、**帯域を狭めると壊れる**。狭い帯域を
    通すとスペクトルの大半が床に落ちるので中央値が小さくなり、比だけが跳ね上がる。
    2026-09-06 の実測(25600 Hz / 1 s、2900-3100 Hz 復調):

    ==================  ==============  ==============
    入力                大域の突出度    近傍の突出度
    ==================  ==============  ==============
    欠陥 m=0.5                  9433.8           33.86
    欠陥 m=0.05                 1074.2            3.60
    純白色雑音                 11375.6            2.18
    純白色雑音(別種)           12329.9            3.02
    定数(何も無い)             6718.8            3.01
    ==================  ==============  ==============

    **純雑音のほうが本物の欠陥より大域突出度が高い** —— 順序が逆転している。
    広い帯域(2000-4000 Hz)では逆転しない(欠陥 10018 対 雑音 402)ので、
    「白色雑音は 365」と書いた既存の表は**その帯域幅でしか成り立たない**。
    近傍の突出度は両方の帯域幅で単調(雑音と定数はどちらも 2.2-3.3 に収まる)。

    返す比は「ピーク / 近傍の中央値」。窓は ``half`` 片側、ピーク自身の裾
    ``exclude`` を除く(既定は :data:`_LOCAL_HALF_HZ` / :data:`_LOCAL_EXCLUDE_HZ`
    で **``freqs`` と同じ単位**。次数軸で呼ぶときは :data:`_LOCAL_HALF_ORDER` /
    :data:`_LOCAL_EXCLUDE_ORDER` を渡す —— Hz の値をそのまま使うと窓が
    スペクトル全体を覆い、大域中央値に戻ってしまう)。近傍が空、または中央値が
    0 のときは :func:`_prominence` と同じ場合分け(0/0 は 0.0、正/0 は inf)。
    """
    n = int(mag.size)
    if n < 3 or freqs.size < 2:
        return 0.0, 0.0
    df = float(freqs[1] - freqs[0])
    if not (df > 0.0):
        return 0.0, 0.0
    hw = max(_LOCAL_MIN_BINS,
             int((_LOCAL_HALF_HZ if half is None else float(half)) / df))
    ex = max(1, int((_LOCAL_EXCLUDE_HZ if exclude is None else float(exclude)) / df))
    lo, hi = max(0, i - hw), min(n, i + hw + 1)
    left = mag[lo:max(lo, i - ex)]
    right = mag[min(hi, i + ex + 1):hi]
    nb = np.concatenate([left, right]) if (left.size or right.size) else mag[:0]
    med = float(np.median(nb)) if nb.size else 0.0
    return _prominence(float(mag[i]), med), med

def envelope_spectrum(x, rate, low, high, order=4, n_peaks=5):
    """Band-pass, demodulate, transform — where a bearing defect actually shows.

    The three steps are each already available (``dsp.bandpass``,
    ``dsp.envelope``, ``numpy.fft``); what is not available anywhere in
    :mod:`dsp` is the *composition*, and the composition is the diagnostic. The
    raw spectrum of a defective bearing shows a resonance at some kHz and
    nothing at the defect rate; the envelope of that resonance band, transformed,
    shows the defect rate as a clean line.

    ``low`` / ``high`` are the demodulation band in Hz and are **required**,
    not optional. Choosing the band is the analysis; a default would hide the
    one decision that has to be made. :func:`spectral_kurtosis` finds a
    candidate band when there is no prior knowledge of the resonance.

    The envelope's mean is removed before the transform (otherwise a large DC
    line dominates every plot), amplitudes are single-sided (``2/N``; ``1/N`` for the
    Nyquist bin of an even record), and DC is excluded from peak picking.

    Returns a dict: ``freqs``, ``magnitude``, ``peak_freq``, ``peak_amplitude``,
    ``peak_freqs`` / ``peak_amplitudes`` (the ``n_peaks`` largest, descending),
    ``band``, ``envelope_mean``, ``resolution_hz``, plus two numbers that exist
    because **this operator always returns a peak frequency, including when
    there is nothing there**:

    ``peak_prominence``
        the peak divided by the median of the **whole** magnitude spectrum.
        **Band-width dependent, and it inverts in a narrow band** — see
        ``local_prominence`` below and the table in :func:`_local_prominence`.
    ``local_prominence`` / ``local_noise_floor``
        the peak divided by the median of its own neighbourhood (±50 Hz,
        excluding ±5 Hz of the peak itself), and that median. Use this one to
        decide whether a peak is real: measured over both a 2000-4000 Hz and a
        2900-3100 Hz demodulation band, pure noise and a constant signal stay
        at 2.2-3.3 while a real 107 Hz defect reaches 1558 (wide) and 33.9
        (narrow). ``peak_prominence`` puts pure noise at **11375** in the
        narrow band, above the real defect's 9434 — the ordering is reversed,
        which is why the number below the table in this docstring ("white
        noise 365") only holds at that one band width.

        A large ``local_prominence`` says that a periodic line is really
        there, not that the machine is faulty. A healthy motor measured in
        the field gave 85.5, far above the 2.2-3.3 of noise, from a real line
        at four times the shaft rate. Compare ``peak_freq`` with the defect
        frequencies of the bearing (outer race, inner race, ball, cage) and
        with the shaft harmonics before reading a line as a defect.
    ``band_fraction``
        the RMS of the band-passed signal divided by the RMS of the input — how
        much of the record actually lives in the demodulation band.

    Found by adversarial audit and not repaired by an exception, because there
    is nothing invalid to refuse: a **constant** signal band-passed over
    100-2000 Hz has an envelope made of rounding error, and this operator dutifully
    reported ``peak_freq = 8.0000 Hz``. Nothing raised, nothing was NaN, and
    ``8 Hz`` is a perfectly plausible number to write down. Measured, the four
    cases separate on the returned numbers rather than on any invented
    threshold:

    ================  ========  =========  ===========  =============
    input             peak Hz   peak amp   prominence   band_fraction
    ================  ========  =========  ===========  =============
    AM, defect 107    107.0000  4.997e-01     10018.6      9.999e-01
    impulse + noise   107.0000  1.968e-01      9384.7      9.201e-01
    white noise       128.0000  2.785e-02        365.2     3.745e-01
    constant signal     8.0000  1.691e-12        173.0     1.995e-12
    ================  ========  =========  ===========  =============

    No cut-off is imposed here: a defect that is genuinely 20 dB into the noise
    is a real finding and refusing it would be worse than reporting it. The
    numbers are returned so the caller can see the difference between row 1 and
    row 4, which ``peak_freq`` alone does not show.

    Measured on :func:`synthesize_bearing_signal` (25600 Hz, 1 s, 3 kHz carrier,
    107 Hz defect, ``m = 0.5``) demodulated over 2000-4000 Hz: ``peak_freq =
    107.000000`` Hz, ``peak_amplitude = 0.499677`` — the modulation depth
    itself, because the analytic envelope of that signal is exactly
    ``1 + 0.5 cos(2 pi 107 t)``. The ordinary spectrum of the same signal has a
    one-sided amplitude of **4.291662e-16** at 107 Hz: the defect rate is not
    present as a frequency component at all, which is the entire point of the
    operator.

    **That number needs a scaling step that used to be missing from this
    sentence.** ``dsp.spectrum`` returns the raw ``|rfft|``, not an amplitude —
    the raw value in that bin is **5.493328e-12**, and the one-sided amplitude
    above is ``mag * (2.0 / len(x))``, here ``2/25600 = 7.8125e-05``. This
    operator and :func:`order_spectrum` apply that ``2/N`` *internally* and so
    return amplitudes directly (carrier 3000 Hz: raw 12800, amplitude
    1.000000; sidebands 2893 / 3107 Hz: raw 3200, amplitude 0.250000 = m/2).
    The two conventions coexist in the library, so do not apply ``2/N`` twice
    when comparing a ``dsp`` spectrum against one of these.

    **Raises** ``ValueError``: everything :func:`_as_signal` and ``dsp.bandpass``
    refuse (non-finite, complex, masked, non-1-D, a band edge outside
    ``(0, rate/2)``, a signal too short for zero-phase filtering), plus a
    non-positive ``n_peaks``.
    """
    op = "envelope_spectrum"
    import dsp
    fs = _rate(rate)
    arr = _as_signal(x, "x", op, min_len=4)
    lo = _positive(low, "low")
    hi = _positive(high, "high")
    if hi <= lo:
        raise ValueError("%s: need low < high, got low=%g high=%g" % (op, lo, hi))
    if hi >= 0.5 * fs:
        raise ValueError("%s: high=%g Hz is at or above Nyquist %g Hz (rate=%g) "
                         "— there is no such band in this recording"
                         % (op, hi, 0.5 * fs, fs))
    k = _count(n_peaks, "n_peaks", 1, 4096)
    band = dsp.bandpass(arr, fs, lo, hi, order=order)
    env = dsp.envelope(band)
    env_mean = float(env.mean())
    e = env - env_mean
    n = e.size
    mag = np.abs(np.fft.rfft(e)) * (2.0 / n)
    if n % 2 == 0:
        mag[-1] *= 0.5                           # Nyquist has no mirrored partner: 1/N
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    body = mag.copy()
    body[0] = 0.0                                # DC removed already; never a peak
    idx = np.argsort(body)[::-1][:k]
    idx = idx[body[idx] > 0.0]
    med = float(np.median(body[1:])) if body.size > 1 else 0.0
    peak = float(body.max())
    sig_rms = float(np.sqrt(np.mean(arr * arr)))
    band_rms = float(np.sqrt(np.mean(band * band)))
    loc_prom, loc_med = _local_prominence(mag, freqs, int(np.argmax(body)))
    if band_rms <= 1e-12 * sig_rms:
        # 帯域に残ったのはフィルタの丸め屑だけ(一定の信号で信号の 1e-13 倍以下)。その山は何も示さないので 0。
        # Only the rounding dust of the filter is left in the band, and a peak of dust means nothing.
        loc_prom = 0.0
    return {
        "freqs": freqs,
        "magnitude": mag,
        "peak_freq": float(freqs[int(np.argmax(body))]),
        "peak_amplitude": peak,
        # ★``med == 0`` を一律 inf にしていた —— **``peak`` も 0 のとき(無音・帯域に
        # 何も無い)まで「無限に卓越したピーク」と報告していた**。この 2 つの数は
        # docstring のとおり「何も無くてもピーク周波数を返してしまう」ことへの
        # 正直さの指標なのに、いちばん嘘になる向きに振れていた。0/0 は 0.0 が答え。
        # (2026-09-05: Linux / numpy 2.5.2 で表面化。旧版はフィルタの残差が
        #  わずかに残って med > 0 になっていただけで、**不具合は前からあった**。)
        "peak_prominence": _prominence(peak, med),
        "noise_floor": med,
        # ★ 大域中央値は**帯域を狭めると順序が逆転する**(純雑音 11375 対
        #   本物の欠陥 9433。2026-09-06 実測、_local_prominence の表を見よ)。
        #   帯域幅に依らない判定にはこちらを使う。既存の 2 つは意味を変えずに残す
        #   —— 名前が同じで中身が変わるほうが、増えるより危ない。
        "local_prominence": loc_prom,
        "local_noise_floor": loc_med,
        "band_rms": band_rms,
        "signal_rms": sig_rms,
        "band_fraction": (band_rms / sig_rms) if sig_rms > 0.0 else 0.0,
        "peak_freqs": freqs[idx].copy(),
        "peak_amplitudes": body[idx].copy(),
        "band": (lo, hi),
        "envelope_mean": env_mean,
        "resolution_hz": float(fs / n),
    }


def bearing_defect_frequencies(rpm=1800.0, n_elements=9, element_diameter=8.0,
                               pitch_diameter=40.0, contact_angle_deg=0.0):
    """The four characteristic rates of a rolling-element bearing, from geometry.

    Derived, not tabulated. Under pure rolling the cage advances at half the sum
    of the race surface speeds, which with ``r = d/D cos(alpha)`` gives, per
    shaft revolution rate ``f_r = rpm/60``:

    * ``FTF``  (cage / fundamental train) ``= f_r (1 - r) / 2``
    * ``BPFO`` (ball pass, outer race)    ``= N f_r (1 - r) / 2 = N * FTF``
    * ``BPFI`` (ball pass, inner race)    ``= N f_r (1 + r) / 2``
    * ``BSF``  (ball spin)                ``= f_r (1 - r^2) D / (2 d)``

    Two exact identities fall out and are asserted in the tests, because they
    catch a transposed ``d`` and ``D`` immediately: ``BPFO + BPFI = N f_r``
    exactly, and ``BPFO = N * FTF`` exactly. Measured for the defaults
    (1800 rpm, 9 elements, d = 8, D = 40, alpha = 0): ``ratio = 0.200000``,
    ``f_r = 30.000000``, ``FTF = 12.000000``, ``BPFO = 108.000000``,
    ``BPFI = 162.000000``, ``BSF = 72.000000`` Hz, with
    ``BPFO + BPFI - 9 f_r = 0.000e+00`` and ``BPFO - 9 FTF = 0.000e+00`` —
    exactly zero in float64, not merely small.

    Returns a dict with ``shaft_hz``, ``ftf_hz``, ``bpfo_hz``, ``bpfi_hz``,
    ``bsf_hz``, ``ratio`` (``d/D cos alpha``), and the inputs echoed back.
    Also ``bsf_hz_2x``: a rolling element normally strikes *both* races per
    spin, so a spall on the element itself is usually seen at ``2 * BSF``, and
    reporting only ``BSF`` is the classic way to miss it.

    These are the **no-slip kinematic** rates. Real bearings slip by roughly a
    percent, so an observed line within about 1 % of one of these is a match and
    an exact match is a coincidence; that tolerance is the caller's to apply.

    **Raises** ``ValueError``: non-real / string / bool scalars, ``rpm <= 0``,
    ``n_elements`` not an int >= 2, non-positive diameters, an
    ``element_diameter >= pitch_diameter`` (geometrically impossible — the
    rolling elements would not fit inside the pitch circle, and the usual cause
    is the two arguments being swapped, which otherwise returns a negative FTF
    and a plausible-looking BPFI), and ``|contact_angle_deg| >= 90``.
    """
    op = "bearing_defect_frequencies"
    r = _positive(rpm, "rpm")
    n = _count(n_elements, "n_elements", 2, 4096)
    d = _positive(element_diameter, "element_diameter")
    dp = _positive(pitch_diameter, "pitch_diameter")
    ang = _finite_scalar(contact_angle_deg, "contact_angle_deg")
    if abs(ang) >= 90.0:
        raise ValueError("%s: contact_angle_deg=%g must lie in (-90, 90); at 90 "
                         "degrees the load line is tangential and the rolling "
                         "kinematics below do not apply" % (op, ang))
    if d >= dp:
        raise ValueError("%s: element_diameter=%g must be smaller than "
                         "pitch_diameter=%g — %d elements of that size cannot "
                         "sit on that pitch circle. The usual cause is the two "
                         "arguments being swapped, which returns a negative cage "
                         "rate and a ball-pass rate that still looks plausible"
                         % (op, d, dp, n))
    fr = r / 60.0
    ratio = (d / dp) * np.cos(np.deg2rad(ang))
    ftf = 0.5 * fr * (1.0 - ratio)
    bpfo = n * ftf
    bpfi = 0.5 * n * fr * (1.0 + ratio)
    bsf = 0.5 * fr * (dp / d) * (1.0 - ratio * ratio)
    return {
        "shaft_hz": float(fr),
        "ftf_hz": float(ftf),
        "bpfo_hz": float(bpfo),
        "bpfi_hz": float(bpfi),
        "bsf_hz": float(bsf),
        "bsf_hz_2x": float(2.0 * bsf),
        "ratio": float(ratio),
        "rpm": float(r), "n_elements": int(n),
        "element_diameter": float(d), "pitch_diameter": float(dp),
        "contact_angle_deg": float(ang),
    }


def _sk_noise_sigma(w, hop: int, n_frames: int) -> float:
    """Standard deviation of the spectral kurtosis of stationary Gaussian noise.

    For K independent frames the variance is ``4/K``. Overlapping frames are
    correlated by ``r_k = sum w[n] w[n + k hop] / sum w^2``, and to first order the
    statistic is a sum of second Laguerre polynomials of ``|Z|^2``, whose covariance
    is ``r_k^4``. That gives ``(4/K) s`` with ``s = 1 + 2 sum_k (1 - k/K) r_k^4``, i.e.
    ``Ke = K/s`` independent frames. ``4/Ke`` holds for many frames only; the exact
    variance for Ke independent frames (Nita & Gary, PASP 122:595, 2010, eq. 53) is
    ``4 Ke^2 / ((Ke-1)(Ke+2)(Ke+3))`` for their estimator, which is ``(Ke+1)/(Ke-1)``
    times the ratio used here. At 10 frames 4/Ke is 47 % too large, this 1 %.
    """
    lags = range(1, min(n_frames, (w.size - 1) // hop + 1))
    e = float((w * w).sum())
    s = 1.0 + 2.0 * sum((1.0 - k / n_frames) * (float((w[k * hop:] * w[:-k * hop]).sum()) / e) ** 4
                        for k in lags)
    ke = n_frames / s
    return float(2.0 * ke / (ke + 1.0) * np.sqrt(max(ke - 1.0, 0.0) / ((ke + 2.0) * (ke + 3.0))))


def spectral_kurtosis(x, rate, win=None, hop=None, window="hann"):
    """Which frequency band is impulsive — i.e. where to demodulate.

    :func:`envelope_spectrum` needs a band, and picking it by eye from a
    spectrum picks the *loudest* band, which is usually a gear mesh or a line
    harmonic rather than the bearing. Spectral kurtosis picks the *most
    non-stationary* band instead: for each frequency bin it measures the
    fourth-order behaviour of that bin's STFT coefficient across frames.

    The normalisation is chosen so the two reference cases are exact:

    * stationary **complex circular Gaussian** noise gives ``SK = 0``,
    * a **pure tone** (constant magnitude in its bin) gives ``SK = -1``,
    * a repetitive **transient** gives ``SK > 0``, and the larger it is the more
      concentrated in time the band's content is.

    Measured over 8192 samples at 16 kHz at the default window (64, 509 interior
    frames): white Gaussian noise gives a mean SK of **-0.0444** over the
    interior bins, against the estimator's own standard deviation
    ``noise_sigma`` = **0.1041** for one bin, so it is zero; and a 2 kHz tone gives **-1.0000**
    in its bin. Both reference cases land on their closed forms.

    **The answer is a band, and it depends on the window — measured, not
    asserted.** The frame has to be *shorter than the gap between transients*,
    or every frame contains one and the band looks perfectly stationary. On the
    ``mode="impulse"`` bearing signal (25.6 kHz, resonance 3000 Hz, impulses
    every 9.35 ms, ring time constant 1.06 ms):

    ======  ==========  =======  ==========  =============
    win     frame (ms)  max SK   at (Hz)     bin spacing
    ======  ==========  =======  ==========  =============
    16      0.62        29.58    6400        1600 Hz
    32      1.25        12.86    1600        800 Hz
    64      2.50         5.38    2000        400 Hz
    128     5.00         1.66    1600        200 Hz
    256    10.00        -0.13   12200        100 Hz
    ======  ==========  =======  ==========  =============

    The last row is the failure mode: at a 10 ms frame against a 9.35 ms impulse
    spacing, every frame holds exactly one impulse, the band is stationary by
    construction, and the operator reports a *negative* kurtosis at an unrelated
    frequency. Nothing raises. So ``window_seconds`` is returned, to be compared
    against the repetition period you expect, and sweeping ``win`` is part of
    using this operator rather than an optimisation.

    What survives the sweep is the *band*, not the bin. On the same signal with
    ``noise_sigma=0.05`` (the noiseless one is impulsive in every bin at once
    and its top six bins differ by 0.03, which is itself worth knowing), the six
    highest bins at ``win=64`` are 2000, 2400, 1600, 4000, 3600 and 1200 Hz —
    bracketing the true 3000 Hz resonance without any of them being it. And that
    is enough: feeding the band this operator returns straight into
    :func:`envelope_spectrum` recovers the defect rate exactly — measured
    **107.0000 Hz** from the 1600-2400 Hz band the operator chose by itself,
    with no knowledge of the resonance.

    **The band is returned, not left to the caller to assemble.** ``band_lo`` /
    ``band_hi`` are ``max_freq -+ bin_hz`` *clamped into the open interval*
    ``(0, rate/2)`` that :func:`envelope_spectrum` accepts, so
    ``envelope_spectrum(x, rate, sk["band_lo"], sk["band_hi"])`` is always a
    legal call. Assembling the band by hand is not: ``freqs`` runs up to and
    including Nyquist, so whenever the winning bin is the topmost interior one,
    ``max_freq + bin_hz`` lands exactly *on* Nyquist and ``envelope_spectrum``
    refuses it — correctly, since no such band exists in the recording. Measured
    on the ``mode="am"`` bearing signal (25600 Hz, 1 s, 3 kHz carrier, 107 Hz
    defect, ``m = 0.5``), whose kurtosis maximum lands on the top interior bin
    (12400 Hz, ``bin_hz`` 400):

    ===========================  =====================  ==============================
    band handed to the consumer  value                  ``envelope_spectrum``
    ===========================  =====================  ==============================
    ``max_freq -+ bin_hz``       12000.0 - 12800.0 Hz   ``ValueError`` (12800 = Nyquist)
    ``band_lo`` / ``band_hi``    12000.0 - 12600.0 Hz   returns
    ===========================  =====================  ==============================

    Returning is not the same as finding something, and this row is the honest
    case: ``max_kurtosis`` is **-0.2725** against ``noise_sigma`` **0.0588**, so
    there was never a band to find — an amplitude-modulated tone is stationary in
    every bin, which is exactly what a negative SK says. Demodulating the band
    anyway gives ``peak_freq`` **1.0000** Hz at ``band_fraction``
    **5.080e-05**: nothing lives up there, and the returned diagnostics say so.
    (The same signal over the known resonance, 2000-4000 Hz, gives ``peak_freq``
    **107.0000** at ``band_fraction`` **0.9999**.) The contract this repair adds
    is only that the handoff is *legal* — refusing to answer a well-posed call is
    the caller's bug to hit, whereas judging the answer stays with
    ``max_kurtosis`` / ``noise_sigma`` / ``band_fraction``.

    The clamp margin is **half a bin**: an edge cannot be placed more finely than
    ``bin_hz`` in the first place, and half a bin is the smallest offset that is
    still a resolvable distance from the boundary — no epsilon, no rate-dependent
    fudge. ``band_lo < band_hi`` always holds, because ``max_freq`` is by
    construction an interior bin and therefore at least one full bin away from
    both 0 and Nyquist.

    ``win`` defaults to the largest power of two that leaves at least 8 interior
    frames, clamped to [16, 64] — short, for the reason in the table — and the
    value used is returned. Fewer than 8 interior frames makes the fourth moment
    meaningless and is refused.

    DC and Nyquist bins are excluded from ``max_kurtosis`` / ``max_freq``: their
    STFT coefficients are real, not complex circular, so the -2 normalisation is
    the wrong one there and they read about -1 for noise. They are still present
    in ``kurtosis`` with the same formula, and ``real_bins`` names them.

    Returns a dict: ``freqs``, ``kurtosis``, ``max_kurtosis``, ``max_freq``,
    ``band_lo``, ``band_hi`` (the demodulation band, ready for
    :func:`envelope_spectrum`), ``n_frames``, ``win``, ``hop``, ``real_bins``,
    ``window_seconds``, ``bin_hz``, ``noise_sigma`` (the estimator's own standard
    deviation for one bin of Gaussian noise: about ``2/sqrt(n_frames)`` for many
    independent frames, raised for the overlap of the frames — a peak below this is not a finding, and the
    maximum over many bins of pure noise reaches a few times it).

    **Raises** ``ValueError``: everything :func:`stft` refuses, plus a signal too
    short for 8 frames at the chosen window.
    """
    op = "spectral_kurtosis"
    fs = _rate(rate)
    arr = _as_signal(x, "x", op, min_len=32)
    if win is None:
        w_len = 16
        while w_len * 2 <= 64 and arr.size >= 16 * w_len:
            w_len *= 2
    else:
        w_len = _count(win, "win", 4, MAX_WINDOW)
    h = w_len // 4 if hop is None else _count(hop, "hop", 1, MAX_WINDOW)
    tr = stft(arr, fs, win=w_len, hop=h, window=window, scaling="none")
    # Only the frames wholly inside the original record. A frame straddling the
    # transform's zero pad is half empty, and a half-empty frame is the most
    # impulsive thing there is — including them puts a spurious positive
    # kurtosis in every bin. The size of the lie scales with the pad's share of
    # the frames; measured on pure white Gaussian noise (mean over interior
    # bins, then the largest single bin, with and without this mask):
    #
    #   n     win  hop  frames  pad     interior  with pad  max with pad
    #   8192   64   16    517   1.5 %    -0.0444   -0.0264       +0.1915
    #   2048  256   64     37  21.6 %    -0.0814   +0.1996       +1.7865
    #   1024  256  128     11  36.4 %    -0.2176   +0.2816       +4.0856
    #    512  256  128      7  57.1 %    -0.4913   +0.4324       +2.7730
    #
    # Row three is the one to look at: white noise, nothing in it at all, and
    # without the mask the operator reports a bin at SK = +4.09 — a strong
    # repetitive transient that does not exist. Nothing raises.
    z = tr["spectra"][:, tr["interior"]]
    n_frames = z.shape[1]
    if n_frames < 8:
        raise ValueError("%s: only %d frame(s) lie wholly inside the record at "
                         "win=%d hop=%d over %d samples (frames overlapping the "
                         "transform's zero pad are excluded — a half-empty frame "
                         "reads as a transient). A fourth moment over fewer than "
                         "8 frames is noise, not a measurement; shorten the "
                         "window or lengthen the record"
                         % (op, n_frames, w_len, h, arr.size))
    p = np.abs(z) ** 2
    m2 = p.mean(axis=1)
    m4 = (p * p).mean(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        sk = m4 / (m2 * m2) - 2.0
    sk = np.where(m2 > 0.0, sk, 0.0)
    real_bins = (0, int(z.shape[0] - 1)) if tr["nfft"] % 2 == 0 else (0,)
    interior = np.ones(z.shape[0], bool)
    for b in real_bins:
        interior[b] = False
    if interior.any():
        j = int(np.argmax(np.where(interior, sk, -np.inf)))
        mx, mf = float(sk[j]), float(tr["freqs"][j])
    else:
        mx, mf = float(sk.max()), float(tr["freqs"][int(np.argmax(sk))])
    # The band, assembled here rather than by the caller. `freqs` includes
    # Nyquist, so `max_freq + bin_hz` sits exactly on it whenever the winning bin
    # is the topmost interior one, and `envelope_spectrum` fail-closes on that
    # (rightly — there is no such band). Half a bin is the clamp margin: an edge
    # is not placeable more finely than one bin, so half of one is the smallest
    # resolvable step away from the boundary.
    df = float(fs) / float(tr["nfft"])
    margin = 0.5 * df
    band_lo = max(mf - df, margin)
    band_hi = min(mf + df, 0.5 * fs - margin)
    return {
        "freqs": tr["freqs"], "kurtosis": np.ascontiguousarray(sk),
        "max_kurtosis": mx, "max_freq": mf,
        "band_lo": float(band_lo), "band_hi": float(band_hi),
        "n_frames": int(n_frames), "win": int(w_len), "hop": int(h),
        "real_bins": real_bins,
        "window_seconds": float(w_len) / fs,
        "bin_hz": df,
        "noise_sigma": _sk_noise_sigma(tr["window_values"], h, n_frames),
    }


def cepstrum(x, rate, mode="real", floor_ratio=1e-12, min_quefrency=0.0):
    """The spectrum of the log spectrum — periodic structure *in frequency*.

    A harmonic family or a family of modulation sidebands is periodic along the
    frequency axis, so it collapses to a single line along the cepstrum's
    quefrency axis (in seconds). Two things this finds that a spectrum does not:
    an **echo** at delay ``tau`` (a rahmonic at ``q = tau``) and a **sideband
    family** spaced ``df`` apart (a rahmonic at ``q = 1/df``). The second is the
    bearing case — sidebands around a gear mesh spaced at the shaft rate.

    ``mode``:

    * ``"real"`` — ``irfft(log|X|)``, the standard real cepstrum. Discards phase,
      so it cannot be inverted; nothing here pretends otherwise.
    * ``"power"`` — ``irfft(log|X|**2) = 2 * real``, kept because the two
      conventions differ by exactly a factor of two and mixing them silently
      halves or doubles every amplitude a caller compares against a reference.

    ``log(0)`` is handled by flooring the magnitude at ``floor_ratio`` times its
    own maximum (default 1e-12, i.e. -240 dB) rather than letting ``-inf`` enter
    the inverse transform, where it would make the entire cepstrum NaN. The
    number of floored bins is returned as ``floored_bins`` — a large count means
    the signal is band-limited and the cepstrum is dominated by the flooring, not
    by the signal.

    ``min_quefrency`` (seconds) excludes the low-quefrency region from the peak
    search. This is not cosmetic. The first few bins carry the **spectral
    envelope** — the overall shape of the spectrum, which is large and has
    nothing to do with periodic structure — and they dominate. Measured on an AM
    tone with sidebands 50 Hz apart, the five largest cepstral values sit at
    0.000125, 0.00025, 0.000375, 0.000625 and 0.001 s, i.e. all of them are the
    envelope, and the default peak search returns 0.000125 s rather than the
    1/50 = 0.02 s a reader would expect. Excluding the envelope is the standard
    practice ("liftering") and is the caller's decision, so it is an argument
    with a visible default of 0.

    Returns a dict: ``quefrency`` (s), ``cepstrum``, ``rate``, ``mode``,
    ``floored_bins``, ``min_quefrency``, ``peak_quefrency``, ``peak_amplitude``,
    ``peak_rate_hz`` (``1/peak_quefrency`` — the sideband spacing or repetition
    rate the rahmonic corresponds to). The peak is taken over
    ``min_quefrency < q < n/(2*rate)``; the cepstrum is symmetric past that.

    Measured ground truths:

    * **Echo.** White noise at 8 kHz plus 0.6 times itself delayed by 200
      samples: ``peak_quefrency = 0.025000`` s, peak index exactly **200**, and
      ``floored_bins = 0``.
    * **A periodic family of lines.** A 50 Hz impulse train convolved with a
      random 64-tap FIR (so the spectrum is broadband with lines every 50 Hz):
      peak at ``0.020000`` s = **50.00 Hz** exactly, with
      ``min_quefrency=0.002``.
    * **What it looks like when the fundamental is not the largest.** The
      ``mode="impulse"`` bearing signal repeats every 1/107 s, and the largest
      rahmonic above 2 ms is at 0.037383 s — which is ``4/107``, the *fourth*
      rahmonic, not the first. A cepstrum reports a **family**, and reading only
      its maximum gives an answer that is off by an exact integer factor and
      looks entirely reasonable.
    * **Where it stops working.** An AM tone has three spectral lines and
      nothing else; every other bin is floored, the log spectrum is mostly the
      floor, and there is no 1/50 s rahmonic to find at all. Cepstral sideband
      analysis needs a *broadband* signal — a gear mesh, not a tone.

    ``mode="power"`` is exactly twice ``mode="real"`` (measured max difference
    0.000e+00).

    **Raises** ``ValueError``: everything :func:`_as_signal` refuses, an unknown
    ``mode``, ``floor_ratio`` outside ``(0, 1)``, a negative ``min_quefrency``, a
    ``min_quefrency`` at or past the half-length of the record (nothing would be
    left to search), an identically zero signal, and a signal shorter than 4
    samples.
    """
    op = "cepstrum"
    fs = _rate(rate)
    arr = _as_signal(x, "x", op, min_len=4)
    kind = _check_choice(mode, ("real", "power"), "mode", op)
    fr = _finite_scalar(floor_ratio, "floor_ratio")
    if not 0.0 < fr < 1.0:
        raise ValueError("%s: floor_ratio=%g must lie in (0, 1)" % (op, fr))
    spec = np.abs(np.fft.rfft(arr))
    mx = float(spec.max())
    if mx <= 0.0:
        raise ValueError("%s: the signal is identically zero — its log spectrum "
                         "is -inf everywhere and there is no cepstrum" % (op,))
    floor = mx * fr
    floored = int((spec < floor).sum())
    logmag = np.log(np.maximum(spec, floor))
    if kind == "power":
        logmag = 2.0 * logmag
    c = np.fft.irfft(logmag, n=arr.size)
    q = np.arange(arr.size, dtype=np.float64) / fs
    half = arr.size // 2
    mq = _nonneg(min_quefrency, "min_quefrency")
    lo = max(1, int(np.ceil(mq * fs)) if mq > 0.0 else 1)
    if lo >= half:
        raise ValueError("%s: min_quefrency=%g s is at or past the half-length "
                         "%g s of the record — nothing would be left to search "
                         "(the cepstrum is symmetric past the half-length)"
                         % (op, mq, half / fs))
    body = np.abs(c[lo:half])
    if body.size:
        j = int(np.argmax(body)) + lo
        pq, pa = float(q[j]), float(c[j])
    else:
        pq, pa = 0.0, 0.0
    return {
        "quefrency": q, "cepstrum": np.ascontiguousarray(c),
        "rate": fs, "mode": kind, "floored_bins": floored,
        "min_quefrency": mq,
        "peak_quefrency": pq, "peak_amplitude": pa,
        "peak_rate_hz": float(1.0 / pq) if pq > 0.0 else 0.0,
    }


# --------------------------------------------------------------------------- #
# 4. Order tracking                                                             #
# --------------------------------------------------------------------------- #
def _rpm_profile(rpm, n: int, op: str) -> np.ndarray:
    """A per-sample shaft rate in rpm, from a scalar or an array of length n."""
    if isinstance(rpm, (str, bytes, np.str_, np.bytes_)):
        raise ValueError("%s: rpm is a string (%r) — a shaft speed must be a "
                         "number or a per-sample array" % (op, rpm))
    if np.ndim(rpm) == 0:
        return np.full(n, _positive(rpm, "rpm"), np.float64)
    prof = _as_signal(rpm, "rpm", op, min_len=2)
    if prof.size != n:
        raise ValueError("%s: rpm has %d samples but the signal has %d — a speed "
                         "profile must be sampled on the same clock as the "
                         "signal, or be a single number" % (op, prof.size, n))
    if float(prof.min()) <= 0.0:
        raise ValueError("%s: rpm reaches %g at sample %d. Shaft angle is the "
                         "integral of speed, so a zero or negative rate makes "
                         "the angle axis non-monotonic and the resampling would "
                         "interpolate backwards through it without complaining"
                         % (op, float(prof.min()), int(np.argmin(prof))))
    return prof


#: Share of the record's power above the highest order from which folding is told.  0.001 of the power is 3 % of the
#: amplitude: a line of that size stands clearly above the floor of an order spectrum, a smaller one is lost in measurement noise.
FOLDED_POWER_SHARE = 1e-3


def _order_frames(x, fs, f_shaft, spr):
    """Cut a record into half-overlapping frames for a limit in orders that moves with the shaft speed.

    Returns the padded record, the start of the first frame, the frame length, the window (its square adds up to 1), the highest
    shaft rate of each frame [Hz] and the revolutions that each frame turns.
    """
    turning = f_shaft[f_shaft > 0]
    limit = 0.5 * spr * (float(np.median(turning)) if turning.size else 1.0)
    length = 256
    while length < 32768 and length * limit < 16.0 * fs:              # at least 16 bins below the limit
        length *= 2
    hop = length // 2
    n_frames = -(-x.size // hop) + 1
    size = (n_frames + 1) * hop
    padded = np.zeros(size)
    padded[hop:hop + x.size] = x
    speed = np.zeros(size)
    speed[hop:hop + x.size] = f_shaft
    halves = speed.reshape(-1, hop)
    top, turns = halves.max(axis=1), halves.sum(axis=1) / fs
    window = np.sin(np.pi * (np.arange(length) + 0.5) / length)
    return padded, hop, length, window, np.maximum(top[:-1], top[1:]), turns[:-1] + turns[1:]


def _power_above_order(x, fs, f_shaft, spr):
    """Share of the power above order ``spr / 2``, and the order below which all but :data:`FOLDED_POWER_SHARE` lies.

    Power counts per revolution, as in the angle domain.  Four bins at the limit are left out: the window spreads a line that far.
    """
    padded, hop, length, window, top, turns = _order_frames(x - x.mean(), fs, f_shaft, spr)
    frames = np.lib.stride_tricks.sliding_window_view(padded, length)[::hop]
    freq = np.arange(length // 2 + 1) * (fs / length)
    edges = np.arange(1, 65537) * 0.5                                 # orders in steps of a half; the last bin takes the rest
    by_order, plain = np.zeros(edges.size + 1), np.zeros(edges.size + 1)
    whole = (np.arange(len(top)) >= 1) & ((np.arange(len(top)) + 2) * hop <= hop + x.size)
    if whole.any():                                                   # a frame over an end of the record sees a step that is not there
        turns = np.where(whole, turns, 0.0)
    window = window ** 2                                              # Hann: a line leaks far less than through the sine window
    for a in range(0, len(top), 256):
        power = np.abs(np.fft.rfft(frames[a:a + 256] * window, axis=1)) ** 2
        for row, f_top, turned in zip(power, top[a:a + 256], turns[a:a + 256]):
            if f_top > 0 and turned > 0:
                for shares, shift in ((by_order, 4.0 * fs / length), (plain, 0.0)):
                    order = np.maximum(freq - shift, 0.0) / f_top
                    shares += np.bincount(np.searchsorted(edges, order, side="left"), weights=row * turned, minlength=shares.size)
    total = by_order.sum()
    if not total > 0:
        return 0.0, 0.0
    share = 1.0 - float(np.cumsum(by_order)[min(spr, edges.size) - 1]) / total
    beyond = 1.0 - np.cumsum(plain) / total                           # beyond[k]: share above order edges[k], nothing left out
    needed = float(edges[min(int(np.argmax(beyond <= FOLDED_POWER_SHARE)), edges.size - 1)])
    return max(share, 0.0), needed


def _low_pass_orders(x, fs, f_shaft, spr):
    """Take out what lies above order ``spr / 2``, with a limit in Hz that follows the shaft.  Untouched below 90 % of the limit."""
    mean = x.mean()
    padded, hop, length, window, top, _turns = _order_frames(x - mean, fs, f_shaft, spr)
    frames = np.lib.stride_tricks.sliding_window_view(padded, length)[::hop]
    freq = np.arange(length // 2 + 1) * (fs / length)
    out = np.zeros(padded.size)
    for k, f_top in enumerate(top):
        limit = 0.5 * spr * f_top
        if limit <= 0:                                                # the shaft stands still: no sample is taken here
            continue
        gain = 0.5 + 0.5 * np.cos(np.pi * np.clip((freq / limit - 0.9) / 0.1, 0.0, 1.0))
        out[k * hop:k * hop + length] += window * np.fft.irfft(np.fft.rfft(frames[k] * window) * gain, length)
    return out[hop:hop + x.size] + mean


def angular_resample(x, rate, rpm, samples_per_rev=64, *, antialias=False):
    """Resample a time record onto the shaft-angle axis (computed order tracking).

    Under a changing shaft speed, a component locked to the shaft has a moving
    frequency and smears across the spectrum, while a structural resonance stays
    put. Resample the record so the samples are equally spaced in **shaft angle**
    instead of in time and the situation reverses exactly: the order becomes a
    single line and the resonance smears.

    ``rpm`` is either a single number (constant speed — the transform is then a
    pure rescaling) or a per-sample array on the same clock as the signal. The
    cumulative revolution count is the trapezoidal integral of ``rpm/60``, and
    the signal is linearly interpolated onto a uniform grid in it.

    Returns a dict — an angle-domain record is **not** put into circulation as a
    plain signal, deliberately. Its samples are indexed by angle, not time, so
    handing it to any op that takes a ``rate`` would produce frequencies in Hz
    from an axis measured in revolutions: no exception, no NaN, just wrong
    numbers. (Same judgement, and the same reason, as ``motionmag.motion_magnify``
    not exposing a bare video adapter.) The dict carries ``signal``,
    ``angle_rev``, ``samples_per_rev``, ``revolutions`` (total),
    ``whole_revolutions``, ``rate`` (the original time-domain one, for
    provenance), ``mean_rpm``, ``max_order``.

    ``max_order`` is ``samples_per_rev / 2`` — the Nyquist of the *angle* axis.
    What the record holds above it folds back to a wrong lower order: at 3000 rpm
    a 2000 Hz tone is order 40 and reads as order 24 with 64 samples/rev. A
    ``RuntimeWarning`` gives the ``samples_per_rev`` to use when more than 0.1 %
    of the power lies above ``max_order``. ``antialias=True`` takes that content
    out first, with a limit in Hz that follows the shaft speed; orders from 90 %
    of ``max_order`` are then reduced as well. The default will become ``True``
    in 2.0.0.

    最高の次数 ``samples_per_rev / 2`` より上の成分は、低い次数に折り返して見える。
    全体の強さの 0.1 % を超えると、要る ``samples_per_rev`` を警告で伝える。
    ``antialias=True`` は、先にその成分を取り除く。

    Measured: a pure order-3.5 component on a 600 -> 1800 rpm ramp, resampled at
    64 samples/rev over 78 whole revolutions, reads amplitude 0.999371 in a
    single bin of the order spectrum; the same component in the ordinary
    spectrum peaks at 0.070203 and is 66.5 Hz wide.

    **Raises** ``ValueError``: everything :func:`_as_signal` refuses, a
    non-positive or wrong-length ``rpm``, ``samples_per_rev`` outside
    ``[2, 65536]``, an output over :data:`MAX_ANGULAR_SAMPLES`, fewer than one
    complete revolution in the record, and — the aliasing refusal — a
    ``samples_per_rev`` whose implied Nyquist order needs content above the
    time-domain Nyquist. Asking for 64 samples/rev on a shaft turning at 30 Hz
    means representing 960 Hz, which a 100 Hz recording does not contain; the
    resampler would happily manufacture it from the interpolation.
    """
    op = "angular_resample"
    fs = _rate(rate)
    arr = _as_signal(x, "x", op, min_len=4)
    spr = _count(samples_per_rev, "samples_per_rev", 2, 65536)
    prof = _rpm_profile(rpm, arr.size, op)
    f_shaft = prof / 60.0
    f_max = float(f_shaft.max())
    need_hz = 0.5 * spr * f_max
    if need_hz > 0.5 * fs:
        raise ValueError(
            "%s: samples_per_rev=%d resolves orders up to %g, which at the "
            "fastest shaft rate in this record (%g rpm = %g Hz) means content at "
            "%g Hz — above the recording's own Nyquist %g Hz (rate=%g). That "
            "content is not in the data; interpolating onto this grid would "
            "manufacture it. The largest honest samples_per_rev here is %d"
            % (op, spr, 0.5 * spr, float(prof.max()), f_max, need_hz,
               0.5 * fs, fs, max(2, int(fs / f_max))))
    dt = 1.0 / fs
    rev = np.concatenate([[0.0], np.cumsum(0.5 * (f_shaft[1:] + f_shaft[:-1]) * dt)])
    total = float(rev[-1])
    if total < 1.0:
        raise ValueError("%s: the record covers %g revolution(s). Order analysis "
                         "needs at least one complete revolution — the order "
                         "resolution is 1/revolutions, so below one revolution "
                         "every order lands in the same bin"
                         % (op, total))
    n_out = int(np.floor(total * spr)) + 1
    if n_out > MAX_ANGULAR_SAMPLES:
        raise ValueError("%s: %g revolutions at %d samples/rev is %d samples, "
                         "over the %d cap (acoustics.MAX_ANGULAR_SAMPLES)"
                         % (op, total, spr, n_out, MAX_ANGULAR_SAMPLES))
    if antialias:
        arr = _low_pass_orders(arr, fs, f_shaft, spr)
    elif 0.5 * fs > 0.5 * spr * float(f_shaft.min()):                 # the record can hold orders above the grid's limit
        share, needed = _power_above_order(arr, fs, f_shaft, spr)
        if share > FOLDED_POWER_SHARE:
            import warnings
            want, honest = 2 * int(np.ceil(needed)) + 2, max(2, int(fs / f_max))
            if 2.0 * needed <= honest:
                want = min(want, honest)
            advice = ("Use samples_per_rev=%d or more, or antialias=True to take it out" % want if want <= honest else
                      "Use antialias=True to take it out: %d samples_per_rev would be needed, and this record allows at most %d"
                      % (want, honest))
            warnings.warn("%s: %.3g %% of the power lies above order %g, the highest that samples_per_rev=%d can show, and appears "
                          "at wrong lower orders. %s"
                          % (op, 100.0 * share, 0.5 * spr, spr, advice), RuntimeWarning, stacklevel=2)
    grid = np.arange(n_out, dtype=np.float64) / spr
    out = np.interp(grid, rev, arr)
    return {
        "signal": np.ascontiguousarray(out),
        "angle_rev": grid,
        "samples_per_rev": int(spr),
        "revolutions": total,
        "whole_revolutions": int(np.floor(total)),
        "rate": fs,
        "mean_rpm": float(prof.mean()),
        "max_order": 0.5 * spr,
    }


def order_spectrum(x, rate, rpm, samples_per_rev=64, revolutions=None,
                   max_order=None, n_peaks=5, *, antialias=False):
    """Amplitude against shaft order — the spectrum a run-up should be read in.

    :func:`angular_resample` followed by an rFFT over a **whole number of
    revolutions** (the record is cropped to that). Bin spacing is
    ``1 / whole_revolutions`` in orders.

    ``revolutions`` overrides how many whole revolutions to keep, and it matters
    more than it looks. An order ``o`` lands exactly on a bin only when
    ``o * revolutions`` is an integer; otherwise it straddles two and both read
    low. Measured on the run-up below, which happens to cover 79.994
    revolutions:

    ==============  ==========  =============  =============
    revolutions     resolution  amp at o=1.0   amp at o=3.5
    ==============  ==========  =============  =============
    79 (default)    0.012658    0.999967       **0.636961**
    78 (even)       0.012821    1.000009       0.999371
    ==============  ==========  =============  =============

    That 0.637 is the classic two-bin scallop loss, and nothing raises: the peak
    is at the right order and 36 % too small, with a second peak of almost equal
    height one bin away (measured 0.6370 at order 3.4937 and 0.6353 at 3.5063).
    Cropping to an **even** number of revolutions puts every half-integer order
    on a bin. The default is the largest whole number available; pass
    ``revolutions`` when the order you care about is fractional.

    Content above order ``samples_per_rev / 2`` folds back to a wrong lower order.
    A ``RuntimeWarning`` tells when that matters, and ``antialias=True`` takes the
    content out first (see :func:`angular_resample`).
    ``samples_per_rev / 2`` 次より上の成分は折り返す。警告が出たら
    ``samples_per_rev`` を上げるか、``antialias=True`` を使う。

    Returns a dict: ``orders``, ``magnitude`` (single-sided, ``2/N``; ``1/N``
    at the angular Nyquist ``samples_per_rev/2``),
    ``peak_order``, ``peak_amplitude``, ``peak_orders`` / ``peak_amplitudes``,
    ``resolution_order``, ``whole_revolutions``, ``samples_per_rev``,
    ``mean_rpm``, ``max_order``.

    Measured, and this is the whole argument for the operator. A 4 s run-up from
    600 to 1800 rpm at 5 kHz carrying exactly two shaft-locked components
    (orders 1.0 and 3.5, unit amplitude) plus one fixed 400 Hz resonance, read
    with ``revolutions=78``:

    ==========================  =====================  ====================
    quantity                    ordinary spectrum      order spectrum
    ==========================  =====================  ====================
    order-3.5 peak amplitude    0.070203 (of true 1)   0.999371 (of true 1)
    its -3 dB width             66.50 Hz (= 3.33 ord)  0.00000 order
    400 Hz resonance amplitude  1.0000, one bin        0.0517, over 26.7 ord
    ==========================  =====================  ====================

    The ordinary spectrum recovers **7 %** of the shaft-locked component's
    amplitude, because the energy is spread over 3.3 orders' worth of bins; the
    order spectrum recovers **99.94 %** of it in a single bin whose -3 dB width
    is one bin. The 400 Hz resonance goes the other way — sharp in hertz,
    smeared across 26.7 orders after resampling. That **reversal** is the
    diagnostic, and it is why both spectra are worth computing: what stays sharp
    under angular resampling turns with the shaft, and what stays sharp under
    ordinary transformation does not.

    **Raises** ``ValueError``: everything :func:`angular_resample` refuses (in
    particular the aliasing refusal), a ``revolutions`` larger than the record
    actually contains, and a ``max_order`` above the angular Nyquist
    ``samples_per_rev/2``.
    """
    op = "order_spectrum"
    ang = angular_resample(x, rate, rpm, samples_per_rev=samples_per_rev, antialias=antialias)
    k = _count(n_peaks, "n_peaks", 1, 4096)
    spr = ang["samples_per_rev"]
    whole = ang["whole_revolutions"]
    if revolutions is not None:
        want = _count(revolutions, "revolutions", 1, 1 << 30)
        if want > whole:
            raise ValueError("%s: revolutions=%d requested but the record covers "
                             "only %g (%d whole). Padding to reach it would "
                             "invent shaft rotations that were never recorded"
                             % (op, want, ang["revolutions"], whole))
        whole = want
    n = whole * spr
    if n < 4:
        raise ValueError("%s: %d whole revolution(s) at %d samples/rev is %d "
                         "samples — too few to transform"
                         % (op, whole, spr, n))
    y = ang["signal"][:n]
    y = y - y.mean()
    mag = np.abs(np.fft.rfft(y)) * (2.0 / n)
    if n % 2 == 0:
        mag[-1] *= 0.5                           # Nyquist has no mirrored partner: 1/N
    orders = np.arange(mag.size, dtype=np.float64) / float(whole)
    if max_order is not None:
        mo = _positive(max_order, "max_order")
        if mo > 0.5 * spr:
            raise ValueError("%s: max_order=%g is above the angular Nyquist %g "
                             "(samples_per_rev=%d). Raise samples_per_rev instead "
                             "— which angular_resample will then check against "
                             "the recording's own Nyquist"
                             % (op, mo, 0.5 * spr, spr))
        keep = orders <= mo
        orders, mag = orders[keep], mag[keep]
    body = mag.copy()
    if body.size:
        body[0] = 0.0
    idx = np.argsort(body)[::-1][:k]
    idx = idx[body[idx] > 0.0]
    med = float(np.median(body[1:])) if body.size > 1 else 0.0
    peak = float(body.max()) if body.size else 0.0
    _i = int(np.argmax(body)) if body.size else 0
    loc_prom, loc_med = _local_prominence(mag, orders, _i,
                                          half=_LOCAL_HALF_ORDER,
                                          exclude=_LOCAL_EXCLUDE_ORDER)
    return {
        "orders": orders, "magnitude": mag,
        "peak_order": float(orders[int(np.argmax(body))]) if body.size else 0.0,
        "peak_amplitude": peak,
        # ★``med == 0`` を一律 inf にしていた —— **``peak`` も 0 のとき(無音・帯域に
        # 何も無い)まで「無限に卓越したピーク」と報告していた**。この 2 つの数は
        # docstring のとおり「何も無くてもピーク周波数を返してしまう」ことへの
        # 正直さの指標なのに、いちばん嘘になる向きに振れていた。0/0 は 0.0 が答え。
        # (2026-09-05: Linux / numpy 2.5.2 で表面化。旧版はフィルタの残差が
        #  わずかに残って med > 0 になっていただけで、**不具合は前からあった**。)
        "peak_prominence": _prominence(peak, med),
        "noise_floor": med,
        # 次数軸でも同じ落とし穴がある(窓は次数単位)。理由は _local_prominence。
        "local_prominence": loc_prom,
        "local_noise_floor": loc_med,
        "peak_orders": orders[idx].copy(), "peak_amplitudes": body[idx].copy(),
        "resolution_order": 1.0 / float(whole),
        "whole_revolutions": whole, "samples_per_rev": spr,
        "mean_rpm": ang["mean_rpm"], "max_order": ang["max_order"],
    }


# --------------------------------------------------------------------------- #
# 5. Standard acoustic quantities                                               #
# --------------------------------------------------------------------------- #
def octave_bands(fraction=3, f_min=22.0, f_max=22050.0, base=10):
    """Fractional-octave band centres and edges, from the defining construction.

    The band system is a geometric progression through 1 kHz:
    ``f_c = 1000 * G**(x/b)`` for odd ``b`` and ``1000 * G**((2x+1)/(2b))`` for
    even ``b``, with edges at ``f_c * G**(-+1/(2b))``. ``base=10`` uses
    ``G = 10**(3/10)`` (the base-ten system, in which ten third-octaves span
    almost exactly a decade); ``base=2`` uses ``G = 2`` exactly. No published
    table of centre frequencies is transcribed — the *exact* centres are
    computed, which is why ``centers`` reads 1000.0, 1258.925, 1584.893 rather
    than the 1000, 1250, 1600 a published series would give.

    **The parity of ``fraction`` changes where 1 kHz sits, and this surprises
    people.** With an odd ``b`` (1/1, 1/3) there is a band *centred* on exactly
    1000.0 Hz. With an even ``b`` (1/2, 1/6, 1/12, 1/24) the offset in the
    exponent means there is **no 1 kHz band at all** — instead 1000.0 Hz is
    exactly a band *edge*, shared by two bands. Measured across
    ``fraction`` = 1, 2, 3, 6, 12, 24: a centre lands on 1000.0 for 1 and 3, and
    a lower edge lands on it for 2, 6, 12 and 24, in every case to within
    ``rtol=1e-12``. That is the defining construction, not an artefact, and it
    matters when a level is quoted "at 1 kHz": in an even system that number
    comes from one of two adjacent half-bands, not from a band on the tone.

    ``nominal`` is the exact centre rounded to three significant figures, for
    labelling only. It is a rounding, **not** the published nominal series, and
    it differs from it: measured, the 1/1-octave centres round to 31.6, 63.1,
    126.0, 251.0, 501.0, 1000.0, 2000.0, 3980.0, 7940.0, 15800.0, where the
    published series has 125 and 250 where this has 126 and 251. Do arithmetic
    with ``centers`` and supply your own labels if they have to match a report.

    Returns a dict: ``centers``, ``lower``, ``upper``, ``nominal``, ``fraction``,
    ``base``, ``ratio`` (``G**(1/b)``), ``bandwidth`` (``upper - lower``),
    ``index`` (the integer ``x``).

    Exact identities, asserted in the tests: ``upper/lower = G**(1/b)`` for every
    band, ``center = sqrt(lower*upper)`` (the centre is the geometric mean of its
    edges, by construction), and successive centres are in the ratio ``G**(1/b)``.
    Measured for ``fraction=3, base=10`` over 22 Hz - 22.05 kHz (30 bands): the
    band containing 1000 Hz has ``lower = 891.250938``, ``center = 1000.000000``,
    ``upper = 1122.018454``; ``upper/lower - G**(1/3) = 2.2e-16``;
    ``|center - sqrt(lower*upper)| <= 1.8e-12`` over all bands; and successive
    centre ratios deviate from ``G**(1/3)`` by at most 6.7e-16. With ``base=2``
    the octave centres come out exactly 31.25, 62.5, 125, 250, 500, 1000, 2000,
    4000, 8000, 16000 Hz.

    **Raises** ``ValueError``: ``fraction`` not an int in ``[1, 24]``, ``base``
    not 2 or 10, non-positive or non-finite ``f_min`` / ``f_max``,
    ``f_min >= f_max``, and a request for more than :data:`MAX_BANDS` bands.
    """
    op = "octave_bands"
    b = _count(fraction, "fraction", 1, 24)
    lo = _positive(f_min, "f_min")
    hi = _positive(f_max, "f_max")
    if lo >= hi:
        raise ValueError("%s: need f_min < f_max, got %g and %g" % (op, lo, hi))
    if isinstance(base, (bool, np.bool_)) or int(base) not in (2, 10):
        raise ValueError("%s: base must be 2 (octave ratio exactly 2) or 10 "
                         "(ratio 10**(3/10)), got %r" % (op, base))
    bs = int(base)
    g = 2.0 if bs == 2 else 10.0 ** 0.3
    step = g ** (1.0 / b)
    half = g ** (0.5 / b)
    # Solve for the integer index range whose *centres* lie in [f_min, f_max].
    if b % 2 == 1:
        def centre(i):
            return F_REF_HZ * g ** (i / float(b))
        x0 = int(np.floor(b * np.log(lo / F_REF_HZ) / np.log(g)))
        x1 = int(np.ceil(b * np.log(hi / F_REF_HZ) / np.log(g)))
    else:
        def centre(i):
            return F_REF_HZ * g ** ((2 * i + 1) / (2.0 * b))
        x0 = int(np.floor((2 * b * np.log(lo / F_REF_HZ) / np.log(g) - 1) / 2.0))
        x1 = int(np.ceil((2 * b * np.log(hi / F_REF_HZ) / np.log(g) - 1) / 2.0))
    idx = [i for i in range(x0 - 1, x1 + 2) if lo <= centre(i) <= hi]
    if len(idx) > MAX_BANDS:
        raise ValueError("%s: [%g, %g] Hz at 1/%d octave is %d bands, over the "
                         "%d cap (acoustics.MAX_BANDS)"
                         % (op, lo, hi, b, len(idx), MAX_BANDS))
    if not idx:
        raise ValueError("%s: no 1/%d-octave band centre lies in [%g, %g] Hz — "
                         "the range is narrower than one band"
                         % (op, b, lo, hi))
    ci = np.array(idx, np.int64)
    centers = np.array([centre(int(i)) for i in ci], np.float64)
    lower = centers / half
    upper = centers * half
    nominal = np.array([float("%.3g" % c) for c in centers], np.float64)
    return {
        "centers": centers, "lower": lower, "upper": upper, "nominal": nominal,
        "fraction": b, "base": bs, "ratio": float(step),
        "bandwidth": upper - lower, "index": ci,
    }


def octave_spectrum(x, rate, fraction=3, f_min=22.0, f_max=None, ref=1.0,
                    weighting="Z", floor_db=FLOOR_DB):
    """Band levels in dB, summed over fractional-octave bands by Parseval.

    Energy is accumulated from the single-sided periodogram into the bands
    :func:`octave_bands` defines, so the band powers sum to the signal's
    mean-square exactly (up to the bins outside the requested range). That
    identity is the test: measured on 16384 samples of white noise at 16 kHz
    over 22 Hz - 8 kHz at 1/3 octave, the band powers sum to **0.996367** of
    ``mean(x**2)`` while ``total_power`` (which counts every FFT bin) comes to
    **1.000000** of it. The 0.36 % difference is exactly the bins outside the
    requested range, and returning both numbers is what makes that visible
    instead of leaving a reader to wonder where the energy went.

    **The reference is explicit and there is no implicit 20 uPa.** ``ref`` is an
    amplitude in the same units as the signal, and the default 1.0 means "dB
    relative to one unit of whatever you passed in". This library never sees a
    microphone calibration, so a number labelled dB SPL would be a fabrication;
    pass ``ref=20e-6`` when the signal really is pascals and the result really is
    dB SPL.

    ``weighting`` applies :func:`apply_weighting` first (``"Z"`` = none).

    Returns a dict: ``centers``, ``nominal``, ``lower``, ``upper``, ``levels``
    (dB), ``powers`` (mean-square), ``total_level``, ``total_power``,
    ``clamped`` (bool mask of bands floored at ``floor_db``), ``ref``,
    ``weighting``, ``fraction``, ``resolution_hz``, ``narrow_bands`` (how many
    FFT bins landed in each band — a band with 0 or 1 is under-resolved and the
    level is not trustworthy), and ``truncated``.

    ``truncated`` is a bool mask of bands whose **upper edge is above Nyquist**,
    which means only the part of the band below Nyquist was measured and the
    level is the level of that part, not of the band. This is not an exotic
    case: ``f_max`` bounds band *centres*, so the top band's edge always
    overhangs it by half a band width. With the default ``f_max=None``, the
    centre limit is ``0.999*rate/2``; at rate 44100 the top band is
    17782.79-22387.21 Hz over a Nyquist of 22050. Measured on 1 s of white
    noise at 44100: that band collects **4268** of the **4604** bins it spans
    (7.3 % missing) and reported a level with nothing in the old return value
    saying it was partial. Nothing raises — the missing bins simply do not
    exist. Drop the flagged bands, or lower ``f_max`` until
    ``upper[-1] <= rate/2``.

    Measured exactness: a 1 kHz sine of amplitude 0.7 at 16 kHz over exactly
    1000 periods, ``ref=1.0``, gives the 1 kHz band level
    **-6.1083391564** dB against the closed form
    ``10*log10(0.7**2/2) = -6.1083391564`` dB — the difference is
    **0.000e+00**. 25 of the 26 bands are at the floor, and ``total_level``
    equals the band level to the digit shown, because there is nothing else in
    the record.

    **Raises** ``ValueError``: everything :func:`_as_signal` and
    :func:`octave_bands` refuse, ``ref <= 0`` (a dB with a zero or negative
    reference is not a number), an unknown ``weighting``, and an ``f_max`` above
    Nyquist.
    """
    op = "octave_spectrum"
    fs = _rate(rate)
    arr = _as_signal(x, "x", op, min_len=8)
    r = _positive(ref, "ref")
    kind = _check_choice(weighting, ("a", "c", "z"), "weighting", op).upper()
    fd = _finite_scalar(floor_db, "floor_db")
    nyq = 0.5 * fs
    hi = nyq * 0.999 if f_max is None else _positive(f_max, "f_max")
    if hi > nyq:
        raise ValueError("%s: f_max=%g Hz is above Nyquist %g Hz (rate=%g) — "
                         "there are no bands up there to fill"
                         % (op, hi, nyq, fs))
    if kind != "Z":
        arr = apply_weighting(arr, fs, kind)
    bands = octave_bands(fraction=fraction, f_min=f_min, f_max=hi)
    n = arr.size
    spec = np.fft.rfft(arr)
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    # single-sided mean-square contribution of each bin (Parseval-exact)
    ms = (np.abs(spec) / n) ** 2
    ms[1:] *= 2.0
    if n % 2 == 0:
        ms[-1] /= 2.0                       # Nyquist bin is not two-sided
    idx = np.searchsorted(bands["lower"], freqs, side="right") - 1
    powers = np.zeros(bands["centers"].size, np.float64)
    counts = np.zeros(bands["centers"].size, np.int64)
    # Neighbouring bands share one edge: `lower[i + 1]` closes band i. `upper[i]` is
    # the same number rounded separately, and a bin between the two was in no band.
    # Only the last band has no successor and needs its own upper edge.
    valid = (idx >= 0) & ((idx < powers.size - 1) | (freqs <= bands["upper"][-1]))
    np.add.at(powers, idx[valid], ms[valid])
    np.add.at(counts, idx[valid], 1)
    levels, clamped = _db_power(powers, r * r, fd)
    total = float(ms.sum())
    tl, tc = _db_power(total, r * r, fd)
    # A band whose upper edge is above Nyquist was only partly measured: the
    # bins past Nyquist do not exist, so its level is the level of whatever
    # fraction of the band fits. `f_max` bounds band *centres*, so the top
    # band's edge always overhangs it by half a band width — at the canonical
    # 44100 Hz rate the default band set's top third-octave runs to 22387.2 Hz
    # against a Nyquist of 22050 and loses 336 of the 4604 bins it spans, with
    # nothing in the old return value saying so.
    truncated = np.asarray(bands["upper"] > nyq)
    return {
        "centers": bands["centers"], "nominal": bands["nominal"],
        "lower": bands["lower"], "upper": bands["upper"],
        "levels": levels, "powers": powers, "clamped": clamped,
        "narrow_bands": counts, "truncated": truncated,
        "total_level": tl, "total_power": total, "total_clamped": tc,
        "ref": r, "weighting": kind, "fraction": bands["fraction"],
        "resolution_hz": float(fs / n),
    }


def _weighting_ratio(f: np.ndarray, kind: str) -> np.ndarray:
    """The un-normalised A / C weighting magnitude response at |f|."""
    f2 = f.astype(np.float64) ** 2
    f1s, f2s, f3s, f4s = _W_F1 ** 2, _W_F2 ** 2, _W_F3 ** 2, _W_F4 ** 2
    if kind == "A":
        num = f4s * f2 * f2
        den = (f2 + f1s) * np.sqrt((f2 + f2s) * (f2 + f3s)) * (f2 + f4s)
    else:                                    # "C"
        num = f4s * f2
        den = (f2 + f1s) * (f2 + f4s)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = num / den
    return np.where(np.isfinite(r), r, 0.0)


def weighting_response(freqs, kind="A", floor_db=FLOOR_DB):
    """The A / C / Z frequency-weighting curve, in dB, at the given frequencies.

    Computed from the four pole frequencies that *define* the networks and
    normalised so that the response at 1 kHz is exactly 0 dB **by construction**
    — the curve is divided by its own value at 1 kHz rather than having a
    published offset constant added to it. That is why the tests can assert
    equality at 1 kHz to 0.0 rather than to a tolerance, and why no standard's
    table of attenuations appears anywhere in this repository.

    The response depends on ``f`` only through ``f**2``, so it is an even
    function and negative frequencies are evaluated at ``|f|`` — that is the
    definition, not a repair. ``f = 0`` has zero response (both curves have a
    zero at DC) and is reported as ``floor_db`` rather than ``-inf``.

    Measured (computed, then printed — these are outputs, not transcriptions):

    ========  =========  =========
    f (Hz)    A (dB)     C (dB)
    ========  =========  =========
    10        -70.4304   -14.3300
    31.5      -39.5250    -3.0305
    100       -19.1428    -0.2996
    1000        0.0000     0.0000
    4000        0.9633    -0.8260
    10000      -2.4918    -4.4055
    20000      -9.3469   -11.2786
    ========  =========  =========

    ``A(1000)`` and ``C(1000)`` are exactly ``0.0`` — the Python float, not a
    rounding — because of the construction. The low-frequency asymptote is a
    closed form and is asserted in the tests: ``A`` falls at exactly
    80 dB/decade as ``f -> 0`` (``f**4`` over three constants) and ``C`` at
    exactly 40 dB/decade (``f**2``). Measured between 0.001 and 0.01 Hz with the
    floor lowered out of the way: **79.999998** and **39.999998** dB/decade.

    That last caveat is real and is why the floor is an argument: with the
    default ``floor_db = -200`` the A curve reaches the floor below about
    0.23 Hz (unfloored, ``A(0.1) = -228.55`` dB), so the asymptote measured
    against the default floor comes out as 0.0 dB/decade between 0.01 and
    0.1 Hz — a clamp, correctly reported, that would look like a bug if the
    floor were not visible.

    Returns a float64 array the same shape as *freqs*.

    **Raises** ``ValueError``: a non-1-D / non-finite / complex / masked
    ``freqs``, an unknown ``kind``.
    """
    op = "weighting_response"
    kind_s = _check_choice(kind, ("a", "c", "z"), "kind", op).upper()
    f = _as_signal(freqs, "freqs", op, min_len=1)
    if kind_s == "Z":
        return np.zeros_like(f)
    fd = _finite_scalar(floor_db, "floor_db")
    r = _weighting_ratio(np.abs(f), kind_s)
    r0 = float(_weighting_ratio(np.array([F_REF_HZ]), kind_s)[0])
    lvl, _ = _db_power(r * r, r0 * r0, fd)
    return np.ascontiguousarray(lvl)


def apply_weighting(x, rate, kind="A"):
    """Apply an A / C / Z frequency weighting to a signal, zero-phase.

    The weighting is applied as a real, even gain in the frequency domain, so it
    introduces no phase distortion and no group delay — the result is aligned
    sample-for-sample with the input, which a recursive filter implementation
    would not be.

    Measured: a 1 kHz sine at 16 kHz (16000 samples, exactly 1000 periods) is
    returned **unchanged** by both A and C weighting — max absolute difference
    1.078e-13 for A and 1.225e-13 for C — because both curves are exactly 0 dB
    at 1 kHz by construction. A 100 Hz sine of amplitude 1.0 comes back with
    amplitude **0.110373** under A weighting, against the closed form
    ``10**(-19.1428/20) = 0.110373``.

    ``kind="Z"`` returns a copy, unchanged.

    **A tone that is not a whole number of periods in the record reads too
    loud, by up to 17 dB, and nothing raises.** The multiplication is over the
    record's own DFT, which treats it as periodic; a tone that does not close
    on itself leaks across every bin. That leakage would be harmless if the
    weighting were flat, but A weighting spans about 40 dB between 20 Hz and
    1 kHz, so a sidelobe 40 dB below a 31.5 Hz tone arrives at 1 kHz weighted
    40 dB *higher* and takes over the sum. Measured, 0.5 s at 48 kHz, error
    against the closed-form ``A(f)`` for a pure tone:

    ==========  =============  ==========  ==============
    f (Hz)      periods        error (dB)  bin-centred?
    ==========  =============  ==========  ==============
    22.0        11.0           **+0.0000**  yes
    31.5        15.75          **+7.7986**  no
    20.5        10.25          **+17.2116** no (worst, 20-200 Hz)
    63.0        31.5           +0.1121      no
    100.0       50.0           +0.0000      yes
    1000.0      500.0          -0.0000      yes
    ==========  =============  ==========  ==============

    **31.5 Hz is a nominal one-third-octave centre**, so this is a path a real
    measurement walks into rather than a contrived one. The error is always
    *positive* — leakage only ever adds power at frequencies the curve favours.

    Two things confirm the diagnosis is dynamic range and not arithmetic. The
    same 31.5 Hz tone under **C** weighting, whose tilt over the same span is a
    few dB rather than forty, is off by only **+0.0493 dB**. And lengthening the
    record to where the tone *does* close on itself removes it entirely: at
    31.5 Hz the error is +7.7524 dB over 0.25 s, +7.7986 over 0.5 s, +0.4615
    over 1 s, and **-0.0000** over 2 s and 4 s (63 and 126 whole periods).

    Two candidate cures were measured (error in dB against the closed form,
    0.5 s at 48 kHz):

    ===================================  ========  ========  ========
    treatment                            31.5 Hz   20.5 Hz   22.0 Hz
    ===================================  ========  ========  ========
    as implemented (rectangular)         +7.7986   +17.2116  +0.0000
    zero-pad x4 (linear convolution)     +5.5620   +14.3352  +0.7969
    Hann window, corrected for its gain  **+0.0534**  **+0.1841**  +0.1505
    ===================================  ========  ========  ========

    Padding barely helps — zero-padding a tone puts an abrupt edge into the
    record and an edge is broadband. **A Hann window does essentially cure it**,
    turning +17 dB into +0.18 dB, at the cost of the bin-centred columns which
    go from exactly 0 to about 0.15 dB. So why is it not the default?

    **Because it would trade a loud error for a quiet one.** ``L_eq`` is an
    *energy average over the record*, and a window is not energy-preserving for
    anything that is not stationary. Measured with Z weighting (so the window is
    the only thing acting) on a 50 ms 1 kHz burst inside a 0.5 s record, all
    three placements being ``-13.0103`` dB unwindowed as they must be:

    ==============  ============  ===========
    burst position  Hann (dB)     difference
    ==============  ============  ===========
    start           -36.0587      **-23.05**
    centre          -8.8218       +4.19
    end             -36.0587      **-23.05**
    ==============  ============  ===========

    A window makes the answer depend on *where in the record the sound happened*,
    which is precisely the "plausible wrong number" this module refuses to ship
    by default. So the rectangular behaviour stays, and the Hann estimate is
    available by asking for it: ``equivalent_level(..., window="hann")``. Use it
    when the record is stationary and tonal — which is exactly when the leakage
    bites — and never when the level of a transient is the point.

    A cure with neither cost is a different implementation entirely: the
    standard cascade of A-weighting biquads in the time domain, which would give
    up the exact-0-dB-at-1-kHz-by-construction property this function is built
    on, and the zero group delay promised above.

    **Also worth doing**: give the analysis enough record that the content is
    many periods long, prefer durations that are whole multiples of the period
    you care about, and read a low-frequency A-weighted level from
    :func:`octave_spectrum` (which reports per-band power, so leakage is visible
    as energy in bands where none belongs) rather than from a single number.

    **Raises** ``ValueError``: everything :func:`_as_signal` refuses, an unknown
    ``kind``, ``rate <= 0``.
    """
    op = "apply_weighting"
    fs = _rate(rate)
    arr = _as_signal(x, "x", op, min_len=2)
    kind_s = _check_choice(kind, ("a", "c", "z"), "kind", op).upper()
    if kind_s == "Z":
        return arr.copy()
    freqs = np.fft.rfftfreq(arr.size, d=1.0 / fs)
    r = _weighting_ratio(freqs, kind_s)
    r0 = float(_weighting_ratio(np.array([F_REF_HZ]), kind_s)[0])
    gain = r / r0
    return np.ascontiguousarray(np.fft.irfft(np.fft.rfft(arr) * gain, n=arr.size))


_RANK_MAX_FRAMES = 32
_PRESSURE_FLOOR = (20e-6) ** 2 * 1e-12


@lru_cache(maxsize=64)
def _recording_rank_counts(n):
    """Count balanced rank allocations by U statistic. / 同数標本の順位割当を U 統計量別に数える。"""
    # Coefficients of the Gaussian binomial [2n choose n]_q.
    # ガウス二項係数 [2n choose n]_q の係数を求める。
    counts = [1]
    for i in range(1, n + 1):
        previous = counts
        counts = [0] * (i * n + 1)
        for u in range(len(counts)):
            counts[u] = ((previous[u] if u < len(previous) else 0)
                         - (previous[u - n - i] if n + i <= u < n + i + len(previous) else 0)
                         + (counts[u - i] if u >= i else 0))
    return tuple(counts)


@lru_cache(maxsize=128)
def _recording_rank_tail(n, tail):
    """Find the outermost accepted starting index for the interval. / 許容尾確率の順位を求める。"""
    if n > _RANK_MAX_FRAMES:
        from scipy.stats import binom

        # Use independent paired differences when all cross differences would be large.
        # 総当たり差分が大きい場合は、独立な標本対の差分を使う。
        k = int(binom.ppf(tail, n, 0.5))
        return k if binom.cdf(k, n, 0.5) <= tail else k - 1
    cutoff = tail * comb(2 * n, n)
    total = 0
    for u, count in enumerate(_recording_rank_counts(n)):
        total += count
        if total > cutoff:
            return u - 1
    raise ValueError("Unsupported recording comparison tail probability")


def _recording_shift(before, after, tail):
    """Invert rank tests for a signed level shift. / 順位検定を反転して符号付きレベル差を求める。"""
    n = before.shape[-1]
    k = _recording_rank_tail(n, tail)
    if n <= _RANK_MAX_FRAMES:
        differences = (after[..., :, None] - before[..., None, :]).reshape(*before.shape[:-1], -1)
    else:
        differences = after - before
    ordered = np.sort(differences, axis=-1)
    return np.median(ordered, axis=-1), ordered[..., [k, -1 - k]]


def _bands_suggest_rate_mismatch(before_db, after_db, edges):
    """Check two prominent lines for a common ratio. / 強い二つの線の周波数比を調べる。"""
    peaks = []
    for levels in (before_db, after_db):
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
    lower = edges[after] / edges[before + 1]
    upper = edges[after + 1] / edges[before]
    return bool(lower.max() <= upper.min())


def _bands_suggest_hum_drift(levels, usable):
    """Flag sustained level movement at a prominent band or its neighbors.

    強い帯域やその隣でレベルが持続的に変動していれば注意を出す。
    """
    if levels.shape[1] < 6 or np.count_nonzero(usable) < 3:
        return False
    relative = levels - np.median(levels[usable], axis=0)
    centers = np.median(relative, axis=1)
    left = np.r_[-np.inf, centers[:-1]]
    right = np.r_[centers[1:], -np.inf]
    peaks = usable & (centers > 6) & (centers > left) & (centers > right)
    adjacent = peaks | np.r_[False, peaks[:-1]] | np.r_[peaks[1:], False]
    early, middle, late = np.array_split(relative[usable & adjacent], 3, axis=1)
    midpoint = np.median(middle, axis=1)
    for first, last in ((early, late), (late, early)):
        lower, upper = first.max(axis=1), last.min(axis=1)
        if np.any((lower < midpoint) & (midpoint < upper) & (upper - lower >= 3)):
            return True
    return False


_RECORDING_COMPARISON_GUIDANCE = (
    "Use at least 6 s per recording for a slowly moving hum, and longer if levels remain correlated. The review measured "
    "8.4% of pairs at 4 s, 4.8% at 5 s and 2% at 6 s, with a 5% band target. "
    "A new tone is reliably detected from about 10 dB above its band noise in synthetic trials. "
    "About 100 bands is the practical limit for 4 s at the default false-alarm rate. "
    "common_changed has its own 5% false-alarm allowance at the default, separate from the bands."
)
_CALIBRATION_INTERVAL_USE = (
    "When present, use tone_rms_interval for the nominal 95% range of the fitted tone RMS in input units "
    "under the broadband model, before screening."
)
_CALIBRATION_FIT_USE = (
    "Use fit_uncertainty_db as the typically much wider engineering allowance for calibration, "
    "including residual noise and block variation. Use uncertainty_db to include the certificate."
)


def compare_recordings(before, after, *, rate, edges_hz, after_rate=None,
                       false_alarm_rate=0.05, min_change_db=0.75, frame_stride=1):
    """Compare sound levels and band shape between two calibrated recordings.

    校正済み録音のレベル差と帯域ごとの相対変化を比較する。

    Supply mono samples in Pa at a common rate in Hz and contiguous edges_hz
    defining at least three bands with two FFT bins each. Use matched speed
    and load. Explicitly different sample rates raise ValueError. If after_rate
    is omitted, length or peak shifts can warn of a possible rate mismatch.
    Other invalid inputs raise ValueError.

    Use complete, nonoverlapping half-second density-STFT frames. If frames
    remain dependent, set frame_stride to space them out by a known correlation
    time. Analyzed spans and omitted tails are in seconds. Frame independence
    is an assumption, not inferred from a short recording. Recordings must
    have exchangeable frame distributions under the relevant null hypothesis.
    For relative changes, subtract the median usable band level in each frame.
    This cancels a common per-frame scaling; band-specific modulation can break
    exchangeability. Usable bands stay above the display floor in both records.

    The level shifts delta_db and common_db compare raw band levels and the
    frame medians respectively. excess_db compares median-referenced bands.
    Each shift has a corresponding *_interval_db [low, high] (delta, common,
    excess). Intervals estimate a location shift between distributions. They
    invert exact two-sample rank tests for short records and paired sign tests
    for long records, using balanced frame counts selected across each record.
    The excess intervals control family-wise false alarms at false_alarm_rate
    across all requested bands; raw and common intervals are pointwise. A
    band changes only if its full excess interval is beyond ±min_change_db.
    common_changed indicates a resolved common shift, which can be gain or
    broadband sound. new_tone_db is a descriptive excess-power SPL estimate.

    status is "cannot_tell" if the independent frame count cannot resolve the
    stated rate or fewer than three bands are usable. No change decisions or
    intervals are available then (flags are false and intervals are NaN).
    required_duration_s gives the minimum duration per recording for the
    requested statistical resolution, given the bands and stride. An "ok"
    result may still have wide intervals. Unusable bands have NaN intervals.

    Read summary before interpreting status. "No change found" in the bands
    is not proof of no change. For each band, rise_limit_db and fall_limit_db
    give the signed thresholds that this pair's relative change estimate must
    cross, strictly, to flag a rise or fall. These reflect this pair's spread.
    The common_changed test has its own 5% false-alarm allowance at the
    default, separate from the bands. At that setting, allow about 100 bands
    at most for 4 s. Use at least 6 s per recording for a slowly moving hum,
    and longer if levels remain correlated. In the review, false band changes
    occurred in 8.4%, 4.8% and 2% of pairs at 4, 5 and 6 s, against a 5% target.
    A new tone is reliably detected from about 10 dB above its band noise in
    synthetic trials. A notice flags possible sustained band-level drift.

    運転条件と標本率をそろえる。各フレームの帯域中央値で共通変動を除き、順位で差と区間を求める。
    独立なフレームが不足する場合は cannot_tell と必要な録音時間を返す。相対変化では全帯域の誤警報率を制御する。
    共通シフトはゲインや広帯域音の変化を表し、相対区間が判定幅を超えた帯域だけを変化とする。
    変化未検出は変化がない証明ではない。帯域ごとの検出に必要な上昇・下降量を参照する。
    ゆっくり変動するハム音は各録音を 6 秒以上とし、4 秒では約 100 帯域までを目安にする。
    合成試験では帯域雑音より約 10 dB 高い新規トーンから安定して検出した。共通変化には別枠の誤警報率 5% がある。
    """
    op = "compare_recordings"
    rate = _rate(rate)
    if rate < 16:
        raise ValueError("Comparison needs a finite rate of at least 16 Hz.")
    if after_rate is not None and _rate(after_rate) != rate:
        raise ValueError("Comparison requires equal sample rates. Use fullseye.resample(x, rate, new_rate) first.")
    win = _count(int(rate / 2), "analysis window", 8, MAX_WINDOW)
    alpha = _positive(false_alarm_rate, "false_alarm_rate")
    margin = _nonneg(min_change_db, "min_change_db")
    stride = _count(frame_stride, "frame_stride", 1, MAX_SAMPLES)
    if np.iscomplexobj(edges_hz) or np.ma.is_masked(edges_hz):
        raise ValueError("Comparison needs real, unmasked band edges.")
    edges = np.asarray(edges_hz, dtype=np.float64)
    if (edges.ndim != 1 or edges.size < 4 or not np.all(np.isfinite(edges))
            or edges[0] < 0 or edges[-1] > rate / 2 or np.any(np.diff(edges) <= 0)):
        raise ValueError("Comparison needs at least three contiguous bands within Nyquist.")
    bands = edges.size - 1
    tail = alpha / (2 * bands)
    if tail <= 0 or alpha >= 1:
        raise ValueError("false_alarm_rate must be a representable probability between zero and one")
    freqs = np.fft.rfftfreq(win, 1 / rate)
    cuts = np.searchsorted(freqs, edges)
    cuts[-1] = np.searchsorted(freqs, edges[-1], side="right" if edges[-1] == rate / 2 else "left")
    if np.any(np.diff(cuts) < 2):
        raise ValueError("Comparison needs at least two FFT bins per band.")

    def band_powers(x, name):
        # Integrate existing STFT density in each band. / 密度 STFT を各帯域で積分する。
        x = _as_signal(x, name, op, min_len=1)
        if x.size < win:
            return np.empty((bands, 0)), x.size
        transform = stft(x, rate, win=win, hop=win, window="boxcar", scaling="density")
        density = np.abs(transform["spectra"][cuts[0]:cuts[-1], transform["interior"]]) ** 2
        power = np.add.reduceat(density, cuts[:-1] - cuts[0], axis=0) * (rate / win)
        if not np.all(np.isfinite(power)):
            raise ValueError("Band power is outside the numeric range.")
        return power, x.size

    def db(power):
        """Use a finite pressure display floor. / 音圧表示の有限下限を用いる。"""
        return 10 * (np.log10(np.maximum(power, _PRESSURE_FLOOR)) - 2 * np.log10(20e-6))

    p_a, n_a = band_powers(before, "before")
    p_b, n_b = band_powers(after, "after")
    a_frames, b_frames = db(p_a), db(p_b)
    selected_a, selected_b = a_frames[:, ::stride], b_frames[:, ::stride]
    counts = {"before": selected_a.shape[1], "after": selected_b.shape[1]}
    n = min(counts.values())
    required = next((i for i in range(4, _RANK_MAX_FRAMES + 1) if 1 / comb(2 * i, i) <= tail), None)
    if required is None:
        required = int(np.ceil(-np.log2(tail)))
    if n >= required and n > _RANK_MAX_FRAMES and _recording_rank_tail(n, tail) < 0:
        n = _RANK_MAX_FRAMES
    a, b = (db(np.sum(p / p.shape[1], axis=1)) if p.shape[1] else np.full(bands, np.nan) for p in (p_a, p_b))
    if after_rate is None:
        reason = None
        if abs(n_b - n_a) >= win:
            reason = "The sample counts differ by at least one analysis frame."
        elif _bands_suggest_rate_mismatch(a, b, edges):
            reason = "Two strong bands shifted by a consistent frequency ratio."
        if reason:
            warnings.warn(f"{reason} Possible sample rate mismatch: after_rate is missing. "
                          "Check the recording metadata and use fullseye.resample if the rates differ.",
                          stacklevel=2)
    usable = (p_a > _PRESSURE_FLOOR).all(axis=1) & (p_b > _PRESSURE_FLOOR).all(axis=1) & (n > 0)
    analyzed = {"before": p_a.shape[1] * win, "after": p_b.shape[1] * win}
    result = dict(
        status="cannot_tell", reason="Too few independent frames.", false_alarm_rate=alpha,
        independent_frames=counts, frames_used_per_recording=0,
        required_duration_s=(1 + (required - 1) * stride) * (win / rate),
        freq_hz=edges[:-1] + np.diff(edges) / 2, before_db=a, after_db=b, usable=usable,
        analyzed_span_s={name: (0.0, count / rate) for name, count in analyzed.items()},
        omitted_tail_s={name: (total - analyzed[name]) / rate for name, total in (("before", n_a), ("after", n_b))},
        after_frame_edges_s=np.arange(p_b.shape[1] + 1) * (win / rate), after_frame_db=b_frames,
        before_high_db=np.quantile(a_frames, 0.9, axis=1) if p_a.shape[1] else a.copy(),
        delta_db=np.full(bands, np.nan), excess_db=np.full(bands, np.nan), common_db=np.nan,
        delta_interval_db=np.full((bands, 2), np.nan), excess_interval_db=np.full((bands, 2), np.nan),
        common_interval_db=np.full(2, np.nan), common_changed=False,
        rise_limit_db=np.full(bands, np.nan), fall_limit_db=np.full(bands, np.nan),
        rise=np.zeros(bands, dtype=bool), changed=np.zeros(bands, dtype=bool), new_tone_db=np.full(bands, np.nan),
        meaning="Relative change of the band; a common shift can be gain or broadband noise.",
    )
    if any(_bands_suggest_hum_drift(levels, usable) for levels in (a_frames, b_frames)):
        result["notice"] = ("Possible slowly moving hum: sustained band-level drift. "
                            "Use at least 6 s per recording and check speed and load.")
    if n < required:
        return result
    if np.count_nonzero(usable) < 3:
        return dict(result, reason="Fewer than three bands above the measurement floor.")

    # Select balanced samples by time, independent of the observed levels. / レベルによらず時間で均等に間引く。
    l_a, l_b = (levels[usable][:, np.linspace(0, levels.shape[1] - 1, n, dtype=int)]
                for levels in (selected_a, selected_b))
    ref_a, ref_b = np.median(l_a, axis=0), np.median(l_b, axis=0)
    raw, raw_ci = _recording_shift(l_a, l_b, alpha / 2)
    common, common_ci = _recording_shift(ref_a, ref_b, alpha / 2)
    excess, excess_ci = _recording_shift(l_a - ref_a, l_b - ref_b, tail)
    result["delta_db"][usable], result["delta_interval_db"][usable] = raw, raw_ci
    result["excess_db"][usable], result["excess_interval_db"][usable] = excess, excess_ci
    result["rise_limit_db"][usable] = excess - excess_ci[:, 0] + margin
    result["fall_limit_db"][usable] = excess - excess_ci[:, 1] - margin
    result["rise"][usable] = excess_ci[:, 0] > margin
    result["changed"][usable] = result["rise"][usable] | (excess_ci[:, 1] < -margin)
    result["summary"] = ("Band change found." if result["changed"].any() else
                         "No change found in the monitored bands. This is not proof of no change.")
    # Form excess power in the log domain before flooring. / 超過電力は下限処理まで対数領域で扱う。
    with np.errstate(divide="ignore", under="ignore", invalid="ignore"):
        fraction = -np.expm1(np.minimum(0, (a[usable] + common - b[usable]) * (np.log(10) / 10)))
        result["new_tone_db"][usable] = np.maximum(-120, b[usable] + 10 * np.log10(fraction))
    return dict(result, status="ok", reason="", frames_used_per_recording=n, common_db=float(common),
                common_interval_db=common_ci, common_changed=bool(common_ci[0] > 0 or common_ci[1] < 0))


def _broadband_tone_interval(residual, tone_rms, phase_angles, n_disjoint):
    """Bound the fitted phasor under a broadband noise model. / 広帯域雑音モデルで複素振幅を区間推定する。"""
    from scipy.stats import t

    # Reject concentrated residual lines, including harmonics. / 倍音を含む残差の強い線を除外する。
    power = np.abs(np.fft.rfft(residual * np.hanning(residual.shape[1]), axis=1)) ** 2
    if np.any(power.max(axis=1) > 0.15 * power.sum(axis=1)):
        return None
    rms, angles = tone_rms[:n_disjoint], phase_angles[:n_disjoint]
    phasors = rms[:, None] * np.column_stack((np.cos(angles), np.sin(angles)))
    mean = phasors.mean(axis=0)
    # Simultaneous 95% rectangle for both components. / 直交する二成分の同時 95% 区間。
    half_width = t.ppf(0.9875, n_disjoint - 1) * phasors.std(axis=0, ddof=1) / np.sqrt(n_disjoint)
    low = float(np.linalg.norm(np.maximum(np.abs(mean) - half_width, 0)))
    high = float(np.linalg.norm(np.abs(mean) + half_width))
    return (low, high) if low > 0 else None


def calibrate_sound_pressure(x, calibration, rate: float, tone_hz: float, level_db_spl: float, *,
                             clip_level: float = 1.0, calibrator_uncertainty_db: float | None = None,
                             min_tone_snr_db: float = 20.0, max_gain_spread_db: float = 0.5,
                             allow_broadband_noise: bool = False):
    """Convert recorded samples to pascals using a checked calibrator tone.

    校正トーンを検証し、録音の標本を Pa に換算する。

    Supply two finite mono signals at the same rate [Hz] and recording gain,
    measurement samples first (x), then the calibrator recording (calibration).
    Fit sine, cosine and DC at tone_hz in blocks of at least 16 cycles and
    0.125 s (at least four blocks). This avoids FFT-bin leakage even when the
    tone is between bins. The last block also checks any trailing samples.
    Require the fitted tone to exceed the residual RMS by min_tone_snr_db
    in every block, with phase drift at most 0.20 rad relative to the first.
    The spread of the fitted block levels must be <= max_gain_spread_db.
    Supply the smaller absolute clipping rail as clip_level, in sample
    units. A sample at or beyond that rail invalidates either recording.

    Returns valid, reason, tone_found, clipped, recording_clipped and
    steady_gain, plus available fit diagnostics. Only a valid result includes
    pressure_pa (signed), pa_per_unit, tone_rms and uncertainty_db. The fit
    uncertainty (fit_uncertainty_db) combines the largest departure from
    the median tone level and the worst residual-to-tone amplitude ratio
    expressed in dB. It is an engineering estimate, not a coverage bound.
    uncertainty_db combines the fit estimate and the calibrator's one-standard-
    deviation uncertainty by root-sum-square. It is a standard uncertainty
    estimate, with no promised coverage. It is None if the certificate
    uncertainty is unknown.

    With allow_broadband_noise=True, a fit failing only the residual limit can
    use a broadband fallback. This requires independent, approximately normal
    phasor errors in the disjoint blocks, no concentrated line in the residual,
    and a positive lower tone bound. The same phase, gain and clipping checks
    apply. The fallback adds tone_rms_interval (sample units), a nominal 95%
    fit-only interval under that model before screening. Use it for the
    statistical precision of tone RMS. Use fit_uncertainty_db for the typically
    much wider engineering fit allowance, which uses the full residual and is
    at least the maximum dB departure to either bound. Use uncertainty_db when
    the certificate uncertainty should also be included.
    Fits already accepted by the ordinary checks return the ordinary result.

    Raises ValueError for invalid settings or unrepresentable scales.
    The uncertainty does not cover interference at the tone frequency,
    clipping below an unknown rail, or a gain difference between recordings.
    A warning flags many samples at an extreme below clip_level, which can
    indicate clipping or quantization. Supply the true rail to check clipping. Confirm
    settings and chain independently. No standards conformity is implied.
    周波数を指定して正弦波を当てはめ、位相・残差・振幅の安定性と飽和を検査する。
    不合格なら Pa と換算係数を返さない。校正器の不確かさが未知なら合成値も未知。
    合成値は標準偏差一つ分の推定で、被覆率は保証しない。同一周波数の干渉や未知の飽和は対象外。
    極値の繰り返しは飽和や量子化の可能性を警告する。
    allow_broadband_noise では位相・ゲイン・飽和の判定を維持し、広帯域雑音の仮定のもとで
    トーン実効値の 95% 区間を追加する。校正器の証明書に由来する不確かさは区間に含めない。
    トーン実効値の統計精度には区間を、残差とブロック間変動を含む通常ははるかに広い工学的な
    見積もりには fit_uncertainty_db を使う。証明書の不確かさも含める場合は uncertainty_db を使う。
    2 録音のゲイン一致は利用者が確認する。規格適合を主張しない。
    """
    op = "calibrate_sound_pressure"
    signal = _as_signal(x, "x", op, min_len=1)
    cal = _as_signal(calibration, "calibration", op, min_len=1)
    fs, hz = _rate(rate), _positive(tone_hz, "tone_hz")
    level = _finite_scalar(level_db_spl, "level_db_spl")
    rail = _positive(clip_level, "clip_level")
    snr_limit = _positive(min_tone_snr_db, "min_tone_snr_db")
    spread_limit = _nonneg(max_gain_spread_db, "max_gain_spread_db")
    if not isinstance(allow_broadband_noise, (bool, np.bool_)):
        raise ValueError("allow_broadband_noise must be boolean")
    stated = None if calibrator_uncertainty_db is None else _nonneg(
        calibrator_uncertainty_db, "calibrator_uncertainty_db")
    if hz >= fs / 2:
        raise ValueError(f"{op}: tone_hz must be below Nyquist")
    cycles_per_sample = hz / fs
    cal_peak = float(np.max(np.abs(cal)))
    clipped = cal_peak >= rail
    recording_clipped = bool(np.any(np.abs(signal) >= rail))
    result = dict(valid=False, reason="", tone_found=False, steady_gain=False,
                  clipped=clipped, recording_clipped=recording_clipped)
    if clipped or recording_clipped:
        return dict(result, reason="calibration clipped" if clipped else "recording clipped")
    for name, samples in (("Calibration", cal), ("Recording", signal)):
        low, high = samples.min(), samples.max()
        if low == high:
            continue
        # Count exact ties at each rail independently. / 上側と下側の極値の一致を別々に数える。
        repeated = max(np.count_nonzero(samples == low), np.count_nonzero(samples == high))
        if repeated >= 4 and 100 * repeated >= samples.size:
            result.setdefault("warnings", []).append(
                f"{name}: {repeated} samples share an extreme value. Possible clipping below clip_level or quantization.")
    if cal_peak == 0:
        return dict(result, reason="tone not found")
    if cycles_per_sample == 0:
        return dict(result, reason="calibration too short")
    block_size = max(0.125 * fs, 16 / cycles_per_sample)
    if block_size > cal.size // 4:
        return dict(result, reason="calibration too short")
    n = int(np.ceil(block_size))
    starts = np.arange(0, cal.size - n + 1, n)
    if starts[-1] != cal.size - n:
        starts = np.append(starts, cal.size - n)
    blocks = np.lib.stride_tricks.sliding_window_view(cal / cal_peak, n)[starts]

    # Fit at the supplied frequency with a free offset. / 指定周波数で直流成分も同時に推定する。
    phase = 2 * np.pi * (np.arange(n) * cycles_per_sample)
    basis = np.column_stack([np.cos(phase), np.sin(phase), np.ones(n)])
    inverse = np.linalg.pinv(basis)
    if np.linalg.cond(basis) > 100:
        return dict(result, reason="tone fit is ill-conditioned")
    coefficients = blocks @ inverse.T
    in_phase, quadrature = coefficients[:, :2].T
    tone_rms = np.hypot(in_phase, quadrature) / np.sqrt(2)
    residual = blocks - coefficients @ basis.T
    residual_rms = np.sqrt(np.mean(residual ** 2, axis=1))
    if np.any(tone_rms <= np.finfo(float).eps):
        return dict(result, reason="tone not found")
    noise_ratio = float(np.max(residual_rms / tone_rms))
    phase_angles = np.arctan2(-quadrature, in_phase) - 2 * np.pi * np.remainder(starts * cycles_per_sample, 1)
    phase_drift = float(np.max(np.abs(np.angle(np.exp(1j * (phase_angles - phase_angles[0]))))))
    result.update(tone_residual_ratio=noise_ratio, phase_drift_rad=phase_drift)
    noisy = noise_ratio > 10 ** (-snr_limit / 20)
    if phase_drift > 0.20 or (noisy and (not allow_broadband_noise or "warnings" in result)):
        return dict(result, reason="tone not found at the supplied frequency")

    db = 20 * np.log10(tone_rms)
    spread = float(np.ptp(db))
    tone_interval = None
    if noisy and spread <= spread_limit:
        tone_interval = _broadband_tone_interval(residual, tone_rms, phase_angles, cal.size // n)
    if noisy and tone_interval is None:
        return dict(result, reason="tone not found at the supplied frequency")
    result.update(tone_found=True, gain_spread_db=spread)
    if spread > spread_limit:
        return dict(result, reason="calibration gain is not steady")
    rms = float(np.median(tone_rms)) * cal_peak
    if rms <= 0:
        raise ValueError(f"{op}: tone RMS is outside the numeric range")
    gain_db = level + 20 * (np.log10(20e-6) - np.log10(rms))
    with np.errstate(over="ignore", under="ignore"):
        gain = float(np.power(10.0, gain_db / 20))
    if not np.isfinite(gain) or gain <= 0:
        raise ValueError(f"{op}: pressure scale is outside the numeric range")
    with np.errstate(over="ignore", under="ignore"):
        pressure = signal * gain
    if not np.all(np.isfinite(pressure)):
        raise ValueError(f"{op}: pressure scale is outside the numeric range")
    if np.any((signal != 0) & (pressure == 0)):
        raise ValueError(f"{op}: pressure is outside the numeric range")
    repeat = float(np.max(np.abs(db - np.median(db))))
    fit = float(np.hypot(repeat, (20 / np.log(10)) * np.log1p(noise_ratio)))
    if tone_interval is not None:
        low, high = tone_interval
        interval = low * cal_peak, high * cal_peak
        if interval[0] <= 0 or not np.isfinite(interval[1]):
            raise ValueError(f"{op}: tone interval is outside the numeric range")
        result["tone_rms_interval"] = interval
        fit = max(fit, float(np.max(np.abs(20 * np.log10(tone_interval) - np.median(db)))))
    uncertainty = None if stated is None else float(np.hypot(fit, stated))
    if uncertainty is not None and not np.isfinite(uncertainty):
        raise ValueError(f"{op}: uncertainty is outside the numeric range")
    return dict(result, valid=True, steady_gain=True, pa_per_unit=gain, pressure_pa=pressure,
                tone_rms=rms, fit_uncertainty_db=fit, uncertainty_db=uncertainty)


def equivalent_level(x, rate, weighting="A", ref=1.0, floor_db=FLOOR_DB,
                     window="none"):
    """The energy-equivalent level of a record, in dB relative to ``ref``.

    ``L_eq = 10 log10(mean(x_w**2) / ref**2)`` where ``x_w`` is the signal after
    the chosen weighting. Returns a plain float.

    **The reference is yours to supply.** The default ``ref=1.0`` means dB
    relative to one unit of the signal's own units; it is not dB SPL, because
    this library never sees your calibration. Pass ``ref=20e-6`` for pascals.

    Measured: a 1 kHz sine of amplitude 1.0 at 16 kHz over exactly 1000 periods
    gives ``L_eq = -3.010300`` dB with Z weighting, against the closed form
    ``10*log10(1/2) = -3.010300`` (difference 2.2e-15 dB), and the **same** value
    under A weighting (difference 8.9e-16 dB), because A is 0 dB at 1 kHz.
    Doubling the amplitude adds 6.020600 dB. Silence returns -200.0.

    Silence returns ``floor_db`` (default -200) rather than ``-inf``; an ``-inf``
    in a list of levels destroys every average taken over it afterwards.

    **A weighted level is only as good as the weighting, and the weighting has a
    leakage limit this operator inherits in full.** A pure tone that is not a
    whole number of periods in the record comes back **too loud** — measured
    **+7.7986 dB** at 31.5 Hz (a nominal one-third-octave centre) over 0.5 s at
    48 kHz, and up to **+17.2116 dB** at 20.5 Hz — with no exception, no NaN and
    no warning. ``weighting="Z"`` is exempt (it does no filtering) and ``"C"`` is
    nearly so (+0.0493 dB on the same tone); it is ``"A"``, whose curve spans
    about 40 dB across the audio band, that is exposed.

    ``window="hann"`` is the opt-in remedy: the record is multiplied by a Hann
    window and the mean square divided by the window's own mean square, which
    suppresses the leakage almost entirely — the 31.5 Hz error goes from
    **+7.7986** to **+0.0534** dB and the 20.5 Hz error from **+17.2116** to
    **+0.1841** — while costing about **0.15 dB** on records that were exact
    before. It is **not** the default, and must not be used when a transient's
    level is the point: a window makes the answer depend on *where in the
    record the sound happened*. Measured on a 50 ms burst inside a 0.5 s record
    (Z weighting, so only the window acts; unwindowed all three are -13.0103 dB
    as they must be): at the start **-36.0587**, at the centre **-8.8218**, at
    the end **-36.0587** — a 27 dB spread produced by nothing but position.
    Use ``"hann"`` for a stationary tonal record, which is exactly the case the
    leakage ruins, and ``"none"`` (the default, an honest energy average) for
    everything else. The full measurement is in :func:`apply_weighting`.

    **Raises** ``ValueError``: everything :func:`_as_signal` refuses, an unknown
    ``weighting`` or ``window``, ``ref <= 0`` (a decibel needs a positive reference; a zero
    reference makes every level ``+inf`` and a negative one makes the ratio
    negative), ``rate <= 0``.
    """
    op = "equivalent_level"
    fs = _rate(rate)
    arr = _as_signal(x, "x", op, min_len=1)
    r = _positive(ref, "ref")
    kind = _check_choice(weighting, ("a", "c", "z"), "weighting", op).upper()
    win = _check_choice(window, ("none", "hann"), "window", op)
    fd = _finite_scalar(floor_db, "floor_db")
    if win == "none":
        y = arr if kind == "Z" else apply_weighting(arr, fs, kind)
        ms = float(np.mean(y * y))
    else:
        # Hann-weighted mean square, divided by the window's own mean square so
        # a stationary signal keeps its level. Leakage-suppressing, and *only*
        # correct for stationary content — see the docstring's burst table.
        w = 0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(arr.size) / arr.size)
        xw = arr * w
        y = xw if kind == "Z" else apply_weighting(xw, fs, kind)
        ms = float(np.mean(y * y) / np.mean(w * w))
    lvl, _ = _db_power(ms, r * r, fd)
    return float(lvl)


def percentile_level(x, rate, percentiles=(10.0, 50.0, 90.0), weighting="A",
                     ref=1.0, window_s=0.125, floor_db=FLOOR_DB):
    """Statistical levels: ``L_N`` is the level exceeded ``N`` % of the time.

    The record is cut into non-overlapping blocks of ``window_s`` seconds, each
    block's equivalent level is computed, and ``L_N`` is the ``(100-N)``-th
    percentile of those levels. Non-overlapping rectangular blocks are used
    rather than an exponential time weighting because the block length is then
    exactly what the caller asked for and the statistic is exactly a percentile
    of the returned ``levels`` array — an exponential average would make the
    effective averaging time a function of the signal.

    Returns a dict with one key per requested percentile (``"L10"``, ``"L50"``,
    ``"L90"``, formatted with ``%g``), plus ``levels`` (the per-block levels),
    ``times`` (block start times, s), ``n_blocks``, ``block_samples``,
    ``leq`` (the energy-equivalent level of the whole record), ``ref``,
    ``weighting``.

    Note that ``L50`` is the *median* level and ``leq`` is the *energy* level;
    they are different numbers whenever the signal is not stationary, and the
    gap between them is itself the usual measure of how fluctuating a record is.

    Measured on a two-level test signal (1 s at 16 kHz, first half a 1 kHz sine
    of amplitude 1.0, second half the same at 0.1, Z-weighted, 0.125 s blocks,
    8 blocks): ``L10 = -3.010300`` and ``L90 = -23.010300`` dB — exactly the two
    constituent levels, **20.000000** dB apart, as they must be for a 50/50
    split. ``L50 = -13.010300`` is the interpolated midpoint of the two clusters
    and ``leq = -5.977386``, which is 17 dB above ``L90``: the energy level sits
    near the loud half while the median sits between them. On a
    constant-amplitude signal all three percentiles and ``leq`` agree to
    3.6e-15 dB.

    **Raises** ``ValueError``: everything :func:`_as_signal` refuses, a
    percentile outside ``[0, 100]``, a non-positive ``window_s``, a ``window_s``
    longer than the record (which would give one block and make every percentile
    the same number while still looking like a statistic), ``ref <= 0``.
    """
    op = "percentile_level"
    fs = _rate(rate)
    arr = _as_signal(x, "x", op, min_len=2)
    r = _positive(ref, "ref")
    kind = _check_choice(weighting, ("a", "c", "z"), "weighting", op).upper()
    fd = _finite_scalar(floor_db, "floor_db")
    ws = _positive(window_s, "window_s")
    pcs = np.atleast_1d(np.asarray(
        [_finite_scalar(p, "percentiles[%d]" % i)
         for i, p in enumerate(np.atleast_1d(percentiles))], np.float64))
    if pcs.size == 0:
        raise ValueError("%s: percentiles is empty" % (op,))
    if np.any(pcs < 0.0) or np.any(pcs > 100.0):
        raise ValueError("%s: percentiles must lie in [0, 100], got %r"
                         % (op, pcs.tolist()))
    blk = int(round(ws * fs))
    if blk < 1:
        raise ValueError("%s: window_s=%g at rate=%g Hz is %d sample(s)"
                         % (op, ws, fs, blk))
    n_blocks = arr.size // blk
    if n_blocks < 2:
        raise ValueError("%s: window_s=%g s gives %d whole block(s) over a %g s "
                         "record. A percentile over one block is that block's "
                         "level repeated — it would look like a statistic and "
                         "carry no information. Shorten window_s or lengthen the "
                         "record" % (op, ws, n_blocks, arr.size / fs))
    y = arr if kind == "Z" else apply_weighting(arr, fs, kind)
    trimmed = y[:n_blocks * blk].reshape(n_blocks, blk)
    power = (trimmed * trimmed).mean(axis=1)
    levels, _ = _db_power(power, r * r, fd)
    out = {}
    for p in pcs:
        out["L%g" % p] = float(np.percentile(levels, 100.0 - p))
    leq, _ = _db_power(float(np.mean(y * y)), r * r, fd)
    out.update({
        "levels": levels,
        "times": np.arange(n_blocks, dtype=np.float64) * blk / fs,
        "n_blocks": int(n_blocks), "block_samples": int(blk),
        "leq": float(leq), "ref": r, "weighting": kind,
        "percentiles": pcs,
    })
    return out


# --------------------------------------------------------------------------- #
# 6. Two-channel estimators                                                     #
# --------------------------------------------------------------------------- #
def _welch_pair(x, y, rate, win, hop, window, op):
    """Welch-averaged auto and cross spectra of two equal-length signals."""
    fs = _rate(rate)
    a = _as_signal(x, "x", op, min_len=8)
    b = _as_signal(y, "y", op, min_len=8)
    if a.size != b.size:
        raise ValueError("%s: x has %d samples and y has %d. Two-channel "
                         "estimators compare the channels sample for sample; "
                         "padding or truncating one of them silently would "
                         "invent a time offset" % (op, a.size, b.size))
    if win is None:
        w_len = 16
        while w_len * 2 <= 1024 and a.size >= 8 * w_len:
            w_len *= 2
    else:
        w_len = _count(win, "win", 4, MAX_WINDOW)
    h = w_len // 2 if hop is None else _count(hop, "hop", 1, MAX_WINDOW)
    if w_len > a.size:
        raise ValueError("%s: win=%d is longer than the %d-sample record"
                         % (op, w_len, a.size))
    starts = np.arange(0, a.size - w_len + 1, h, dtype=np.int64)
    if starts.size < 2:
        raise ValueError(
            "%s: win=%d hop=%d over %d samples gives %d frame(s). With a single "
            "frame the coherence is identically 1.0 at every frequency no matter "
            "what the two channels contain — a perfect-looking result that means "
            "nothing. At least 2 frames are required, and 8 or more before the "
            "number is worth quoting" % (op, w_len, h, a.size, starts.size))
    n_freqs = w_len // 2 + 1
    if starts.size * n_freqs > MAX_STFT_ELEMENTS:
        raise ValueError("%s: %d frames x %d bins is over the %d cap "
                         "(acoustics.MAX_STFT_ELEMENTS)"
                         % (op, starts.size, n_freqs, MAX_STFT_ELEMENTS))
    w = _window_values(window, w_len, op)
    fa = np.lib.stride_tricks.sliding_window_view(a, w_len)[starts] * w
    fb = np.lib.stride_tricks.sliding_window_view(b, w_len)[starts] * w
    xa = np.fft.rfft(fa, axis=1)
    xb = np.fft.rfft(fb, axis=1)
    pxx = np.mean(np.abs(xa) ** 2, axis=0)
    pyy = np.mean(np.abs(xb) ** 2, axis=0)
    pxy = np.mean(np.conj(xa) * xb, axis=0)
    freqs = np.fft.rfftfreq(w_len, d=1.0 / fs)
    return freqs, pxx, pyy, pxy, int(starts.size), w_len, h, fs


def coherence(x, y, rate, win=None, hop=None, window="hann"):
    """Ordinary coherence: how much of ``y`` is linearly explained by ``x``.

    ``gamma**2(f) = |Pxy|**2 / (Pxx * Pyy)``, Welch-averaged. It is bounded in
    ``[0, 1]``, and it is the number that says whether a transfer function is
    worth reading at a given frequency.

    **A single frame makes it identically 1.0** — the Cauchy-Schwarz inequality
    is an equality without averaging — so an unaveraged coherence is a perfect
    score that carries no information at all. That case is refused, not returned.

    ``win`` defaults to the largest power of two leaving at least 8 frames,
    capped at 1024; the value used is returned.

    Returns a dict: ``freqs``, ``coherence``, ``n_frames``, ``win``, ``hop``,
    ``rate``, ``mean_coherence``, ``bias`` (the coherence a *pair of independent
    noise records* would show with this many frames, ``1/n_frames`` — anything
    at or below this is indistinguishable from nothing).

    Measured at 16 kHz over 16384 samples, win = 1024, 31 frames:

    =======================================  ==============  ========
    case                                     mean coherence  min
    =======================================  ==============  ========
    y = 2.5 * x (noiseless)                  1.000000        1.0000
    y = 0.8 * x delayed 37 samples           0.983003        0.9661
    y = 2.5 x + independent noise, 0 dB SNR  0.509143        0.2219
    y, x independent noise                   0.035640        0.0001
    =======================================  ==============  ========

    Row three against its closed form: for output noise the expected coherence
    is ``SNR/(1+SNR)`` = 0.5000 at 0 dB, measured 0.5091. Row four against the
    bias floor ``1/n_frames = 1/31 = 0.0323``, measured 0.0356 — which is why
    ``bias`` is returned: **an uncorrelated pair does not read zero**, and
    reading 0.03 as "a little bit of coupling" is the mistake this number
    prevents. Row two shows the other honest limit: a pure delay is a perfectly
    linear system and still reads 0.983, not 1, because a delay of 37 samples
    moves signal across the frame boundaries the estimator averages over.

    **Raises** ``ValueError``: everything :func:`_as_signal` refuses on either
    channel, unequal channel lengths, fewer than 2 frames, ``win`` longer than
    the record, an unknown window.
    """
    op = "coherence"
    freqs, pxx, pyy, pxy, nf, w_len, h, fs = _welch_pair(
        x, y, rate, win, hop, window, op)
    den = pxx * pyy
    with np.errstate(divide="ignore", invalid="ignore"):
        g2 = np.abs(pxy) ** 2 / den
    g2 = np.where(den > 0.0, g2, 0.0)
    g2 = np.clip(g2, 0.0, 1.0)               # round-off can exceed 1 by ~1e-16
    return {
        "freqs": freqs, "coherence": np.ascontiguousarray(g2),
        "n_frames": nf, "win": w_len, "hop": h, "rate": fs,
        "mean_coherence": float(g2.mean()),
        "bias": 1.0 / nf,
    }


def transfer_function(x, y, rate, win=None, hop=None, window="hann",
                      estimator="h1", ref=1.0, floor_db=FLOOR_DB):
    """Estimate ``H(f)`` with ``x`` in and ``y`` out, with its coherence.

    ``estimator``:

    * ``"h1"`` — ``Pxy / Pxx``. Unbiased when the noise is on the **output**.
      The usual default and the right one for a driven test.
    * ``"h2"`` — ``Pyy / conj(Pxy)``. Unbiased when the noise is on the
      **input**. It over-estimates the magnitude wherever H1 under-estimates it,
      so the two together bracket the truth, and ``|H1/H2| = gamma**2`` exactly —
      an identity worth checking rather than a coincidence.

    Returns a dict: ``freqs``, ``response`` (complex), ``magnitude``,
    ``magnitude_db`` (relative to ``ref``), ``phase_rad``, ``coherence``,
    ``estimator``, ``n_frames``, ``win``, ``hop``, ``rate``, ``ref``.

    Measured at 16 kHz over 16384 samples, win = 1024, 31 frames, white input:

    * ``y = 2.5 * x``: ``mean |H| = 2.5000000000``, max deviation from 2.5 over
      all bins **1.78e-15**, mean ``|phase|`` 2.7e-17, mean coherence
      1.0000000000.
    * ``y = 0.8 * x[n-37]``: the phase is a straight line in frequency of slope
      ``-2 pi * 37 / 16000`` s. A least-squares fit to the unwrapped phase over
      200-7000 Hz gives a group delay of **37.000004 samples** against a true 37
      (error 4.3e-06 samples), and ``mean |H| = 0.792220`` over the same bins
      against a true 0.8 (max deviation 0.050).
    * ``y = 2.5 * x + n`` with output noise at 0 dB SNR: H1 gives
      ``mean |H| = 2.523390`` — 0.94 % from the truth — while H2 gives
      **5.043020**, a factor of 2.0 too large, exactly as the theory predicts
      when the noise sits on the output. And ``|H1/H2|`` equals the coherence
      pointwise to **5.6e-16** (both mean 0.509143), which is the identity worth
      knowing: the ratio of the two estimators *is* the coherence.

    That third row is why the coherence is returned with the response. The H2
    number is off by 100 % and there is nothing about 5.04 that looks wrong.

    **Raises** ``ValueError``: everything :func:`coherence` refuses, plus an
    unknown ``estimator`` and ``ref <= 0``.
    """
    op = "transfer_function"
    est = _check_choice(estimator, ("h1", "h2"), "estimator", op)
    r = _positive(ref, "ref")
    fd = _finite_scalar(floor_db, "floor_db")
    freqs, pxx, pyy, pxy, nf, w_len, h, fs = _welch_pair(
        x, y, rate, win, hop, window, op)
    with np.errstate(divide="ignore", invalid="ignore"):
        if est == "h1":
            hf = np.where(pxx > 0.0, pxy / np.where(pxx > 0.0, pxx, 1.0), 0.0)
        else:
            cj = np.conj(pxy)
            hf = np.where(np.abs(cj) > 0.0, pyy / np.where(np.abs(cj) > 0.0, cj, 1.0),
                          0.0)
        den = pxx * pyy
        g2 = np.where(den > 0.0, np.abs(pxy) ** 2 / np.where(den > 0.0, den, 1.0), 0.0)
    mag = np.abs(hf)
    lvl, _ = _db_power(mag * mag, r * r, fd)
    return {
        "freqs": freqs, "response": np.ascontiguousarray(hf),
        "magnitude": np.ascontiguousarray(mag),
        "magnitude_db": lvl,
        "phase_rad": np.angle(hf),
        "coherence": np.clip(g2, 0.0, 1.0),
        "estimator": est, "n_frames": nf, "win": w_len, "hop": h,
        "rate": fs, "ref": r,
    }


def gcc_delay(a, b, rate=1.0, weight="phat", band=None, interpolate=True):
    """2 チャンネルの**到達時間差**を一般化相互相関(GCC)で測る。→ ``(delay, table)``。

    漏水の位置決め、音源の方向、超音波の肉厚、振動の伝搬 —— どれも「同じ源が 2 か所に
    いつ着いたか」の差で決まる。この op はその差を**秒**(``rate`` が既定 1.0 なら標本)で
    返す。位置に直すには経路長と伝搬速度を掛ける(``x = (L - c·delay) / 2`` の形)。

    ★**速度の仮定がそのまま位置の誤差になる**。相関がどれだけ綺麗でも、掛ける速度が
    10 % 違えば位置は経路の中心からの距離に比例してずれる(`poc_leak_localization` の
    実測: 中心から 18 m の漏水で +1.798 m、幾何の予測 1.800 m)。相関の質と位置の
    正しさは**別の量**なので、報告では分けること。

    Args:
        a, b: 同じ長さの 1-D 記録。**``b`` が ``a`` より遅れていれば ``delay`` は正**
            (``b(t) ≈ a(t - delay)``)。
        rate: 標本化周波数 [Hz]。既定 1.0 のときは返りの単位が「標本」。
        weight: 相互スペクトルの重み。
            ``"none"`` = 素の相互相関(SNR が高く反射が無ければ最良)、
            ``"phat"`` = 位相変換(振幅を白色化。残響に強いとされる)、
            ``"roth"`` = ``1/|A|²``、``"scot"`` = ``1/sqrt(|A|²|B|²)``。
            ★**PHAT が常に勝つわけではない**: 反射が非対称な経路では遅延そのものが
            偏るので、どの重みでも取り除けない(実測: 反射 0.8 で raw 0.134 m /
            PHAT 0.114 m と 1 割しか違わず、RMS はほぼ全部が偏り)。
        band: ``(lo_hz, hi_hz)`` で帯域を絞る(``rate`` と同じ単位。``rate=1.0`` なら
            cycles / 標本で 0〜0.5)。``None`` で全帯域。
            ★**``weight="phat"``(既定)では必須**(2026-10-06、0.5.0 の破壊的変更)。
            PHAT は全ビンを同じ重みに白色化するので、帯域の限られた信号では信号の無い
            ビン(雑音・漏れ・丸め)が信号と同じ重みで相関に入り、ピークが外れる
            (低域の信号で band を渡さないと当たりが大きく落ち、帯域を渡すと戻る ——
            ``tests/test_acoustics.py`` の回帰テスト)。信号が全帯域を占めると分かって
            いるなら ``band=(0.0, rate / 2)`` と**明示**する。``"none"`` / ``"roth"`` /
            ``"scot"`` では任意のまま。
        interpolate: ピーク周りの放物線補間でサブ標本まで読む(既定 True)。
            切ると量子化の刻みが**散らばりでなく偏り**として残る(位置を固定すると
            毎回同じ方向に外す。PIV のピークロッキングと同じ)。
            ★**補間しても偏りは消えない**: 相関のピークは sinc 状で、放物線では
            近似しきれない。白色雑音・全帯域で 0〜1 標本を振った実測では、
            誤差が **最大 0.117 標本**の S 字(整数の近くで 0、0.3 / 0.7 付近で最大、
            向きは**整数へ引く**)。サブ標本の精度を語るときはこの偏りを含めること。

    Returns:
        ``(delay, table)``: ``delay`` は秒(``rate=1.0`` なら標本)の float。
        ``table`` は ``{"lags": (2N-1,) の遅れ, "r": 相関値, "peak": ピーク値,
        "snr_peak": ピーク / 副次ピークの比}``。

        ★台帳経由(``fullseye.ledger.gcc_delay``)は宣言 out 型の ``delay`` だけを
        返す。相関曲線も要るときは ``fullseye.ledger.gcc_delay.raw(...)``。

    Raises:
        ValueError: 長さが違う / 2 未満 / 非有限、``weight`` が未知、``band`` が
        ``(lo, hi)`` でない・``lo >= hi``・``rate`` に対して無効なとき、
        ``weight="phat"`` で ``band`` が ``None`` のとき(fail-closed)。

    **限界(honest)**: (1) 反射・分散・経路差が作る**偏り**は取れない ——
    取れるのは雑音による散らばりだけ。(2) 相関のピークを 1 つ選ぶので、
    多重路で副次ピークが勝つと**不連続に**外す(``snr_peak`` を見ること)。
    (3) 遅延が記録長の半分を超えると折り返す。

    Reference (public): C. H. Knapp, G. C. Carter, "The Generalized Correlation
    Method for Estimation of Time Delay", IEEE Trans. ASSP 24(4), 1976, 320-327.
    """
    x = _as_signal(a, "a", "gcc_delay")
    y = _as_signal(b, "b", "gcc_delay")
    if x.size != y.size:
        raise ValueError("gcc_delay: a and b must have the same length "
                         "(got %d and %d) — they are two records of one event"
                         % (x.size, y.size))
    fsr = _rate(rate)
    w = _check_choice(weight, ("none", "phat", "roth", "scot"), "weight", "gcc_delay")
    if w == "phat" and band is None:
        # ★fail-closed(2026-10-06): 全帯域の PHAT は帯域の限られた信号で黙って外す。
        raise ValueError(
            "gcc_delay: weight='phat' needs band=(lo_hz, hi_hz) — PHAT whitens every "
            "frequency bin to the same weight, so with a band-limited signal the bins "
            "that carry no signal (noise, leakage, rounding) count as much as the signal "
            "and the peak lands in the wrong place. Pass the band the signal occupies "
            "(same unit as rate; with rate=1.0 it is cycles/sample in 0..0.5), "
            "band=(0.0, rate / 2) if it truly fills the whole band, or choose "
            "weight='none' for the plain cross-correlation")

    n = int(x.size)
    nfft = int(2 ** int(np.ceil(np.log2(2 * n - 1))))
    A = np.fft.rfft(x - x.mean(), nfft)
    B = np.fft.rfft(y - y.mean(), nfft)
    R = B * np.conj(A)                          # b が遅れていれば正のラグにピーク
    eps = 1e-20
    if w == "phat":
        R = R / (np.abs(R) + eps)
    elif w == "roth":
        R = R / (np.abs(A) ** 2 + eps)
    elif w == "scot":
        R = R / (np.sqrt(np.abs(A) ** 2 * np.abs(B) ** 2) + eps)
    if band is not None:
        try:
            lo, hi = (float(v) for v in band)
        except (TypeError, ValueError) as exc:
            raise ValueError("gcc_delay: band must be (lo_hz, hi_hz)") from exc
        if not (np.isfinite(lo) and np.isfinite(hi)) or lo >= hi or lo < 0:
            raise ValueError("gcc_delay: band must satisfy 0 <= lo < hi (got %r)" % (band,))
        freqs = np.fft.rfftfreq(nfft, 1.0 / fsr)
        R = np.where((freqs >= lo) & (freqs <= hi), R, 0.0)
        if not np.any(R):
            raise ValueError("gcc_delay: band %g..%g Hz contains no frequency bin at "
                             "rate %g Hz — the correlation would be identically zero"
                             % (lo, hi, fsr))
    r = np.fft.irfft(R, nfft)
    r = np.concatenate([r[-(n - 1):], r[:n]])   # ラグ -(n-1) .. +(n-1)
    lags = np.arange(-(n - 1), n, dtype=np.float64)
    k = int(np.argmax(r))
    shift = 0.0
    if interpolate and 0 < k < len(r) - 1:      # 放物線補間(サブ標本)
        y0, y1, y2 = float(r[k - 1]), float(r[k]), float(r[k + 1])
        den = y0 - 2.0 * y1 + y2
        if abs(den) > 1e-30:
            shift = 0.5 * (y0 - y2) / den
            shift = float(np.clip(shift, -1.0, 1.0))
    # 副次ピーク(主ピークの ±3 標本を外して最大)—— 1 つ選ぶ判断の確からしさ
    mask = np.ones(len(r), bool)
    mask[max(0, k - 3):k + 4] = False
    second = float(np.max(r[mask])) if np.any(mask) else 0.0
    peak = float(r[k])
    table = {"lags": lags / fsr, "r": r, "peak": peak,
             "snr_peak": float(peak / second) if second > 0 else float("inf")}
    return float((lags[k] + shift) / fsr), table
