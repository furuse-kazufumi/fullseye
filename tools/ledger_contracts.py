# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Contract probe for EVERY typed-ledger op (the index's ``ledger`` tier).

Each ledger op is called on representative inputs built from its declared input data kinds
and judged on four contracts:

1. ``raises``           -- it runs without raising.  A ``ValueError`` is a typed refusal
                           (what the existing ledger gates accept), recorded separately as
                           ``refused`` because the op was then never exercised.
2. ``nonfinite``        -- numeric output is finite (ops in
                           ``chain_fuzz.NONFINITE_BY_CONTRACT`` are exempt by contract).
3. ``sort``             -- the output (after ``ADAPTERS``) passes the declared out-sort
                           predicate ``chain_fuzz.TYPE_CHECKS[out]``.
4. ``nondeterministic`` -- two calls on deep copies of the same arguments return
                           identical values.

Plus the reach checks ``refused`` / ``no_input`` / ``unbindable``: an op the probe could
not exercise is NOT silently dropped; it is a debt row like any other failure.

Inputs reuse the chain fuzzer (``tools/chain_fuzz``): its generators seed a type pool,
its ``OP_ARG_BUILDERS`` / ``_bind_args`` bind the arguments, and sorts that have no
generator are filled by the **declared** producer (``type_recipes``) -- chosen from the
ledger declarations alone, never from which op happened to succeed, so the inputs do
not drift with the environment.

An op whose optional backend is missing (``ImportError`` / ``NotImplementedError``, or
an upstream producer missing for that reason) is ``skip`` with the reason -- neither a
pass nor a failure, so the committed debt does not differ by environment.

``py -3.11 tools/ledger_contracts.py --write`` rewrites ``docs/LEDGER_CONTRACT_DEBT.json``
from a fresh probe.  Use it only to SHRINK the debt after fixing ops: the gate
(``tests/test_ledger_contracts.py``) refuses new debt.
"""
from __future__ import annotations

import contextlib
import copy
import importlib
import json
import numbers
import os
import random
import sys
import tempfile
import time
import warnings
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (ROOT, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DEBT = os.path.join(ROOT, "docs", "LEDGER_CONTRACT_DEBT.json")

#: The judged contracts (the keys of the debt ledger), in report order.
CHECKS = ("refused", "no_input", "unbindable", "raises", "nonfinite", "sort",
          "nondeterministic")

_SEED = 20261011

#: Reason categories per check (``category()`` maps a failure detail onto one of these;
#: ``raises`` is ``raw_<ExceptionType>``).
CATEGORIES = {
    "refused": {"valueerror_on_probe"},
    "no_input": {"no_producer_value"},
    "unbindable": {"no_hint", "builder_raised"},
    "raises": {"raw_*"},
    "nonfinite": {"undocumented_nan_inf"},
    "sort": {"out_sort_mismatch", "returned_none", "adapter_failed"},
    "nondeterministic": {"global_rng", "fresh_state", "other"},
}

#: Size-only keyword overrides for the probe (measured 2026-10-11): these knobs scale the
#: work, not the meaning, and without them two ops took 40 s of an 82 s probe --
#: ``video_cube_orbit`` renders 36 frames of 256^2 by default (14.8 s per call) and
#: ``render_beauty`` 512^2 with 2x supersampling (5.0 s per call).
SIZE_OVERRIDES = {
    "video_cube_orbit": {"n_frames": 4, "size": 48},
    # 光干渉断層の B スキャンの合成: 既定の 256 列 × 1024 画素は 1 回 6 s(列ごとに場を足す)。大きさだけを縮める。
    "oct_bscan_simulate": {"n_columns": 12, "n_pixels": 256, "width_um": 200.0},
    "render_beauty": {"size": 96},
    # 仮想 SEM の平らな試料の MC: 既定は 95 % 区間が締まるまで最大 2 万電子。上限と刻みだけを縮める
    # (上限で止まるので max_electrons が効く条件で探れる。意味のある量 tol・energy_kev は既定のまま)。
    "sem_electron_mc": {"max_electrons": 2000, "batch": 500},
}

#: Ops whose ``None`` return is the documented contract, not a sort lie (the ``sort`` check
#: accepts ``None`` for exactly these; the gate also checks that each one really returned
#: ``None`` or was skipped, so the set cannot grow into a blanket waiver).
NONE_BY_CONTRACT = {
    "integrate": "updates the TSDF volume in place (signature -> None; returning a copy would "
                 "allocate a volume per frame)",
    "intersect_planes": "parallel planes have no line (docstring: 'parallel -> None'); the "
                        "fuzzer's adversarial half draws the same vector twice",
    "world_move": "moves object i of the world dict in place (-> None)",
    "ball_set_pose": "sets the pose of object i of the world dict in place (-> None)",
    "ken_set_pose": "sets the pose of object i of the world dict in place (-> None)",
    "string_set": "re-meshes the string of object i in place (-> None)",
    "world_pose_humanoid": "poses humanoid i of the world dict in place (-> None)",
    "tid2013_root": "None when the TID2013 data is not unpacked (docstring; the data is not in "
                    "the repo and the probe clears FULLSEYE_TID2013_DATA)",
}

#: Result fields that are wall-clock measurements, documented as varying per call. They
#: are dropped before the determinism comparison -- and ONLY these fields of these ops.
VOLATILE_FIELDS = {
    "tid2013_evaluate": ("seconds",),     # run time of the evaluation (docstring)
    # per-image ``meta`` timings, read by dataset_throughput (docstring)
    "inspection_dataset": ("seconds", "seconds_render", "seconds_labels", "pixels_per_second"),
}

#: Environment variables that point ops at local datasets. Cleared while probing so a
#: developer machine with a dataset unpacked judges the same as CI (no dataset).
_DATASET_ENV = ("FULLSEYE_TID2013_DATA", "FULLSEYE_AIRHOCKEY_DATA", "FULLSEYE_DATA_DIR",
                "FULLSEYE_KENNEY_DIR")


def _cf():
    import chain_fuzz
    return chain_fuzz


def ledger_ops():
    """The index's ledger tier as ``[(name, ledger_module, in_sorts, out_sort, fn)]``.

    Enumerated exactly like ``docs/OP_INDEX.json`` (``api.ledger_rows``: the first family
    wins a duplicated name; names taken by the registry / n-ary tiers are not ledger rows),
    and the callable is taken from the row's own ledger table.
    """
    import api
    import opassist
    tables = dict(opassist._LEDGERS)
    out = []
    for r in api.ledger_rows():
        mod = importlib.import_module(r["ledger"])
        meta = getattr(mod, tables[r["ledger"]])[r["name"]]
        out.append((r["name"], r["ledger"], list(meta["in"]), meta["out"], meta["func"]))
    return out


# --------------------------------------------------------------------------- #
# value helpers                                                                #
# --------------------------------------------------------------------------- #
def _to_numpy(v):
    """torch tensors compare / scan as numpy; everything else unchanged."""
    if type(v).__module__.startswith("torch") and hasattr(v, "detach"):
        return v.detach().cpu().numpy()
    return v


def nonfinite(v, depth=0):
    """True when *v* holds a NaN / Inf anywhere a number lives (arrays, scalars,
    containers, plain objects' attributes)."""
    if depth > 6:
        return False
    v = _to_numpy(v)
    if isinstance(v, np.ndarray):
        if v.dtype.kind in "fc":
            return not bool(np.isfinite(v).all())
        if v.dtype.kind == "O":
            return any(nonfinite(x, depth + 1) for x in v.flat)
        return False
    if isinstance(v, (bool, np.bool_, numbers.Integral)):
        return False
    if isinstance(v, numbers.Number):
        try:
            return not bool(np.isfinite(v))
        except TypeError:
            return False
    if isinstance(v, dict):
        return any(nonfinite(x, depth + 1) for x in v.values())
    if isinstance(v, (list, tuple)):
        return any(nonfinite(x, depth + 1) for x in v)
    d = getattr(v, "__dict__", None)
    if isinstance(d, dict) and not callable(v) and not isinstance(v, type):
        return any(nonfinite(x, depth + 1) for x in d.values())
    return False


#: "this pair cannot be compared reliably" (counted and reported, never a pass or fail).
UNCOMPARABLE = "uncomparable"


def same(a, b, depth=0):
    """Structural equality: ``True`` / ``False`` / :data:`UNCOMPARABLE`."""
    if depth > 8:
        return True
    a, b = _to_numpy(a), _to_numpy(b)
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        if not (isinstance(a, np.ndarray) and isinstance(b, np.ndarray)):
            return False
        if a.shape != b.shape or a.dtype != b.dtype:
            return False
        if a.dtype.kind == "O":
            return _all_same(list(a.flat), list(b.flat), depth)
        if a.dtype.kind in "fc":
            return bool(np.array_equal(a, b, equal_nan=True))
        return bool(np.array_equal(a, b))
    num = (numbers.Number, np.bool_)
    if type(a) is not type(b) and not (isinstance(a, num) and isinstance(b, num)):
        return False
    if a is None or isinstance(a, (str, bytes, bool, np.bool_, numbers.Integral)):
        return bool(a == b)
    if isinstance(a, numbers.Number):
        if a != a and b != b:                    # both NaN
            return True
        return bool(a == b)
    if isinstance(a, dict):
        if set(a) != set(b):
            return False
        return _all_same([a[k] for k in a], [b[k] for k in a], depth)
    if isinstance(a, (list, tuple)):
        if len(a) != len(b):
            return False
        return _all_same(list(a), list(b), depth)
    if isinstance(a, (set, frozenset)):
        return a == b
    if callable(a):
        return getattr(a, "__qualname__", None) == getattr(b, "__qualname__", None)
    d = getattr(a, "__dict__", None)
    if isinstance(d, dict):
        return same(d, getattr(b, "__dict__", None), depth + 1)
    try:
        r = a == b
        if isinstance(r, (bool, np.bool_)):
            return bool(r)
    except Exception:                            # noqa: BLE001 - foreign objects
        pass
    return UNCOMPARABLE


def _all_same(xs, ys, depth):
    unc = False
    for x, y in zip(xs, ys):
        r = same(x, y, depth + 1)
        if r is False:
            return False
        unc = unc or r is UNCOMPARABLE
    return UNCOMPARABLE if unc else True


def optional_missing(exc):
    """The environment lacks an optional backend (not a defect of the op)."""
    return isinstance(exc, (ImportError, NotImplementedError))


def _rng(name):
    return np.random.default_rng((_SEED, zlib.crc32(name.encode("utf-8"))))


# --------------------------------------------------------------------------- #
# binding                                                                      #
# --------------------------------------------------------------------------- #
class Unbound(Exception):
    """No argument list could be built for the op (a gap of the probe, recorded)."""


def _io_builders():
    """Fixture builders for WAV I/O and calibrated inspection.

    WAV は一時フォルダーまたはメモリー内で合成する。
    """
    def wav(pool, rng):
        import dsp
        p = "ledger_contract_probe.wav"
        dsp.write_wav(p, 0.5 * np.sin(np.linspace(0, 40 * np.pi, 800)), 8000)
        return [p], {}
    def sample(name):
        return lambda pool, rng: __import__("opassist").sample_input(name)

    return {
        "read_wav": wav,
        "read_audio": wav,
        "read_wav_channels": wav,
        "spectrogram_calibrated": sample("spectrogram_calibrated"),
        "signal_level_intervals": sample("signal_level_intervals"),
        "calibrate_sound_pressure": sample("calibrate_sound_pressure"),
        "waveform_edges": sample("waveform_edges"),
        "waveform_harmonics": sample("waveform_harmonics"),
        "waveform_envelope_check": sample("waveform_envelope_check"),
        "scale_sensor_signal": sample("scale_sensor_signal"),
        "align_signals": sample("align_signals"),
        "write_wav": lambda pool, rng: (
            ["ledger_contract_probe_out.wav", 0.5 * np.sin(np.linspace(0, 20 * np.pi, 400))], {}),
    }


# --------------------------------------------------------------------------- #
# probe-local builders (2026-10-11)                                            #
# --------------------------------------------------------------------------- #
# The ``refused`` debt is mostly the PROBE's fault, not the op's: a ``table`` from the
# pool is a generic {pre, post} dict, but ``paraxial_trace`` wants the dict
# ``lens_system()`` returns and says so (a typed refusal -- the op is right). These
# builders hand each op the value its own docstring names, built by the documented
# producer, so the op is exercised instead of refusing. They live here (not in
# ``chain_fuzz.OP_ARG_BUILDERS``) so the fuzzer's adversarial mix and its pinned
# findings do not move. A tuple is ``(args, kwargs)``; a list is the data arguments
# only (the rest is bound by the usual hints).
def _optics_kit():
    import illumdesign
    import optscene as OS
    cam = OS.optical_camera(resolution=(24, 24), working_distance_mm=120.0)
    scene = [OS.scene_plane(0.0), OS.scene_sphere((0.0, 0.0, 6.0), 6.0)]
    light = illumdesign.light_source(kind="ring", radius_mm=60.0, height_mm=80.0, n=8)
    return OS, cam, scene, light


def _gi_kit():
    """A small Lambertian pocket (box minus box) on a black stage, a binned camera and a dome (radiosity3d)."""
    import illumdesign
    import optscene as OS
    m = OS.scene_material("lambert", albedo=0.7)
    scene = [OS.scene_difference(OS.scene_box((0.0, 0.0, 4.0), (8.0, 6.0, 4.0), m),
                                 OS.scene_box((0.0, 0.0, 7.0), (5.0, 3.0, 4.0))),
             OS.scene_plane(0.0, OS.scene_material("lambert", albedo=0.0))]
    cam = OS.optical_camera(focal_mm=12.0, pixel_um=200.0, resolution=(24, 24), working_distance_mm=120.0)
    light = illumdesign.light_source(kind="dome", radius_mm=50.0, n=8)
    return scene, cam, light


def _gi_patches(patch_mm=3.0):
    import radiosity3d
    return radiosity3d.radiosity_patches(scene=_gi_kit()[0], patch_mm=patch_mm, outer_mm=4.0)


def _gi_emission(patches):
    import numpy as np
    return np.where(np.abs(patches["centers"][:, 2] - 3.0) < 1e-9, 1.0, 0.2)


def _cone_light():
    import illumdesign
    return illumdesign.solid_angle_light(4.0, tilt_deg=1.0)


def _tilted_normals(rng, size=16):
    """A small normal map with random tilts of a few degrees (a probe for solid_angle_render)."""
    import numpy as np
    t = rng.normal(0.0, 0.05, (size, size, 2))
    n = np.dstack([t, np.ones((size, size))])
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def _lens(name="singlet"):
    import raytrace
    return raytrace.example_system(name)


def _lr_scene():
    """lensrender の探針用のシーン: 1.5 m の平面 + 照明 + 点光源 1 つ。"""
    import lensrender
    return lensrender.lens_scene([{"type": "plane", "z_mm": -1500.0, "albedo": 0.5, "size_mm": (300.0, 300.0)}],
                                 [{"type": "directional", "to_light": (0.0, 0.0, 1.0), "irradiance_W_m2_nm": 1.0}],
                                 sources=[{"position_mm": (0.0, 5.0, -1500.0), "intensity_W_sr_nm": 1e-3}])


def _ls():
    import linescan
    return linescan


def _oct_it(k_linear=False):
    """光干渉断層の干渉スペクトル(既定の層の並び、256 画素)。k 等間隔の分光器なら k 線形化の済んだ表。"""
    import octscan
    return octscan.oct_interferogram(n_pixels=256, oversample=4, grid="k" if k_linear else "lambda")


def _bottle_fit_args(rng):
    """瓶の背景の地図(液面を帯の中ほどに)と、それを当てはめる引数。"""
    import watervision
    R = 20.0 + 10.0 * rng.random()
    m = watervision.bottle_background_map(R, 1.5, 3.0, 0.5, 1.45 + 0.15 * rng.random(), 1.333, 120.0, 400.0, 100.0,
                                          size=(30, int(np.ceil(2.3 * R / 0.1))))
    return [m["u_mm"], m["x_mm"], 100.0, 400.0, 120.0], {}


def _oct_bs():
    import octscan
    return octscan.oct_bscan_simulate(n_columns=12, n_pixels=256, width_um=200.0)


def _oct_edge_ascan():
    """しきい値が効く境界の A ライン(1 本に 3 つの構造を入れる):

    * 界面 A と、その下 1.46 点像幅(1.4 倍のすぐ上)の弱い界面 B —— 谷から 0.8 dB しか立たない肩
      (``min_prominence_db`` 0.5 / 1.0 で残る / 落ちる、``min_separation_fwhm`` 2.8 で拒否)
    * 雑音の床から 16〜21 dB の界面 2 本 —— ``min_snr_db`` 24 で落ち、6 で雑音の山が 1 本増える
    * 最も強い面から 40〜45 dB 下の界面 —— ``dynamic_range_db`` 40 で落ちる
    """
    import octscan
    s = {"layers": [{"material": {"n": 1.50, "n_group": 1.52}, "thickness_um": 40.0},
                    {"material": {"n": 1.56, "n_group": 1.58}, "thickness_um": 7.0},
                    {"material": {"n": 1.567, "n_group": 1.587}, "thickness_um": 60.0}],
         "substrate": {"n": 1.572, "n_group": 1.592}, "surface_um": 150.0}
    it = octscan.oct_interferogram(s, n_pixels=512, grid="k", photons_ref_per_pixel=2e4, photons_mirror_per_pixel=1e7,
                                   seed=11)
    return octscan.oct_ascan(it, window="hann", zero_pad=4)


def _fp_target():
    """FP の小さな真値(128 画素、G8〜G9 の 3 要素)。"""
    import fourierptycho
    return fourierptycho.fp_usaf_target(groups=(8, 9), elements=(1, 2, 3), shape=(128, 128))


def _fp_stack():
    """FP の像の組(5 × 5 の LED、低解像 32 画素): 位相のある振幅チャートを撮ったもの。"""
    import fourierptycho
    t = _fp_target()
    return fourierptycho.fp_capture(t["amplitude"], 0.5 * t["coverage"], n_side=5)


def _oct_two_lines():
    """傾いた 2 本の界面(1.5 画素 / 列、間隔 6 画素)+ 粒状の雑音: 跳びの上限・間隔・跳びの罰が効く入力。"""
    rng = np.random.default_rng(7)
    H, W = 80, 24
    yy = np.arange(H)[:, None]
    top = 10 + 1.5 * np.arange(W)[None, :]
    img = 4 * np.exp(-(yy - top) ** 2 / 2) + 2.5 * np.exp(-(yy - top - 6) ** 2 / 2)
    return img + 0.8 * rng.random((H, W))


def _labels3d():
    lab = np.zeros((12, 12, 12), np.int64)
    lab[1:5, 1:5, 1:5] = 1
    lab[6:11, 2:6, 6:11] = 2
    lab[2:6, 7:11, 7:10] = 3
    return lab


def _srgb(rng, shape=(16, 16, 3)):
    return np.clip(rng.random(shape), 0.0, 1.0)


def _tex(rng):
    """A fixed smooth texture (seeded by a constant, so a and b differ only by the shift)."""
    g = np.random.default_rng(7).random((64, 64))
    from scipy import ndimage
    return ndimage.gaussian_filter(g, 1.0)


def _rot(rng):
    q, r = np.linalg.qr(rng.standard_normal((3, 3)))
    q = q * np.sign(np.diag(r))
    return q * np.sign(np.linalg.det(q))


def _drawing():
    import optdraw
    return optdraw.lens_section_drawing(_lens())


def _tem_micrograph():
    """しきい値の境界に置いた合成写真(非晶質炭素 30 Å、Δf 6000 Å、100 e/Å²、256²)。種は固定。

    ★``tem_ctf_estimate`` の判定のしきい値 2 つが探針の 2 点(半分と倍)で効くように置いた(2026-10-18):
    帯域 k ≤ 0.2 Å⁻¹ に零点が 4 本(``min_rings`` 3 → 1 は受理のまま、6 で拒否)、相関の山が 11.8 MAD
    (``min_peak_z`` 8 → 4 は受理のまま、16 で拒否)。拒否は ``on_fail="report"`` で表に出す(例外だと探針が
    その点を飛ばし、効き目が見えない)。
    """
    import temsim
    film = temsim.tem_amorphous_film(256, 1.0, 30.0, seed=2)
    return temsim.tem_image_weak_phase(film, 1.0, 300.0, 2.7, 6000.0, dose_e_per_A2=100.0, seed=1)


def _shapes_probe_image():
    """``detect_shapes`` の探針の画像(2026-12-24)。プールの 32² の雑音には形が無く、表が空で、しきい値の
    ノブ 2 つが効かなかった。``min_size_px`` が 10 → 20 で落ちる一辺 14 の正方形と、``min_contrast`` が
    0.1 → 0.2 で落ちる明暗の差 0.15 の円を置く(面積の割合で塗る)。"""
    yy, xx = np.mgrid[0:64, 0:96].astype(float)
    img = np.full((64, 96), 0.1)
    acc = np.zeros_like(img)
    for i in range(4):
        for j in range(4):
            y, x = yy + (i + 0.5) / 4 - 0.5, xx + (j + 0.5) / 4 - 0.5
            acc += (np.hypot(x - 22.3, y - 30.2) <= 12.0)
    img += 0.9 * acc / 16.0
    img[24:38, 48:62] = 1.0
    acc[:] = 0.0
    for i in range(4):
        for j in range(4):
            y, x = yy + (i + 0.5) / 4 - 0.5, xx + (j + 0.5) / 4 - 0.5
            acc += (np.hypot(x - 80.4, y - 31.1) <= 8.0)
    return img + 0.135 * acc / 16.0


def _gauss_psf(size=65, sigma=3.0):
    """円対称なガウスの点像(窓の外へ翼がはみ出さない)。"""
    yy, xx = np.mgrid[0:size, 0:size] - size // 2
    g = np.exp(-0.5 * (yy ** 2 + xx ** 2) / sigma ** 2)
    return g / g.sum()


def _optics_builders():
    def lens_first(**kw):
        return lambda pool, rng: ([_lens()], dict(kw))

    def s3_first(**kw):
        def b(pool, rng):
            import raytrace3d
            return [raytrace3d.noncoaxial_example("epi_beamsplitter")], dict(kw)
        return b

    def tele_first(**kw):
        def b(pool, rng):
            import telecentric
            return [telecentric.telecentric_lens("object")], dict(kw)
        return b

    def os_call(make):
        def b(pool, rng):
            OS, cam, scene, light = _optics_kit()
            return make(OS, cam, scene, light, rng)
        return b

    def layout(OS, light):
        return OS.vision_layout(OS.sensor_spec(resolution=(24, 24)),
                                OS.lens_spec(f_number=4.0), [light],
                                scene=[OS.scene_plane(0.0)])

    out = {
        # lens prescriptions (raytrace / lensopt / lensimage)
        "paraxial_trace": lens_first(), "seidel_coefficients": lens_first(),
        "spot_stats": lens_first(rings=3), "spot_diagram": lens_first(rings=3),
        "tolerance_analysis": lens_first(trials=4, rings=3),
        "tolerance_table": lens_first(defaults={"radius_pct": 0.1}),
        "tolerance_criteria": lambda pool, rng: ([], {"rms_spot": {"max": 1.0}}),
        "tolerance_compensators": lambda pool, rng: ([], {"variables": "t1"}),
        "tolerance_monte_carlo": lambda pool, rng: (
            [__import__("raytrace").example_system(),
             __import__("lenstol").tolerance_table(__import__("raytrace").example_system(), {"radius_pct": 0.01}),
             __import__("lenstol").tolerance_criteria(efl={"max": 200.0})], {"trials": 2}),
        "tolerance_sensitivity": lambda pool, rng: (
            [__import__("raytrace").example_system(),
             __import__("lenstol").tolerance_table(__import__("raytrace").example_system(), {"radius_pct": 0.01}),
             __import__("lenstol").tolerance_criteria(efl={"max": 200.0})], {}),
        "tolerance_report": lambda pool, rng: ([__import__("lenstol").tolerance_monte_carlo(
            __import__("raytrace").example_system(),
            __import__("lenstol").tolerance_table(__import__("raytrace").example_system(), {"radius_pct": 0.01}),
            __import__("lenstol").tolerance_criteria(efl={"max": 200.0}), trials=2)], {}),
        "tolerance_table_zmx": lambda pool, rng: ([__import__("lenstol").tolerance_table(
            __import__("raytrace").example_system(), {"radius_pct": 0.01})], {}),
        "tolerance_table_from_zmx": lambda pool, rng: (
            [__import__("raytrace").example_system(), __import__("lenstol").tolerance_table_zmx(
                __import__("lenstol").tolerance_table(__import__("raytrace").example_system(), {"radius_pct": 0.01}))], {}),
        "wavefront_from_opd": lens_first(size=16), "ray_fan": lens_first(n=9),
        "opd_map": lens_first(size=16), "chromatic_shift": lens_first(rings=3),
        # telecentric(2026-10-15): 有限物体の処方が要る(example_system は無限遠の物体なので拒否される)
        "chief_ray_angle": tele_first(), "telecentricity_error": tele_first(),
        "magnification_vs_depth": tele_first(n_points=5),
        "defocus_spot_vs_depth": tele_first(n_points=3, samples=21),
        "vignetting_vs_field": tele_first(n_points=4, samples=21),
        "lens_equivalent_pinhole": tele_first(width=32, height=32),
        # optdraw(2026-10-15): 図の dict(kind "optdraw")と、その SVG / DXF の文字列が要る(印の無い dict は拒否)
        "lens_section_drawing": lens_first(),
        "lens_element_drawing": lens_first(trials=4),
        "vision_setup_drawing": os_call(lambda OS, cam, sc, li, rng: ([layout(OS, li)], {})),
        "drawing_svg": lambda pool, rng: ([_drawing()], {}),
        # shapefeat(2026-12-24): 形の載った画像(雑音のプールでは表が空)
        "detect_shapes": lambda pool, rng: ([_shapes_probe_image()], {}),
        # temsim(2026-10-15): 原子の座標(N, 2)と、Thon リングの見える小さな合成写真(32² の雑音では推定は拒否する)
        "tem_projected_potential": lambda pool, rng: ([[[4.2, 5.1], [10.3, 7.7], [12.9, 3.3]]], {"shape": 32, "pixel_A": 0.5}),
        "tem_ctf_estimate": lambda pool, rng: ([_tem_micrograph()], {"defocus_min_A": 2000.0, "k_max": 0.2,
                                                                       "on_fail": "report"}),
        "drawing_dxf": lambda pool, rng: ([_drawing()], {}),
        "drawing_raster": lambda pool, rng: ([_drawing()], {"dpi": 10.0}),
        "svg_entities": lambda pool, rng: ([__import__("optdraw").drawing_svg(_drawing())], {}),
        "dxf_entities": lambda pool, rng: ([__import__("optdraw").drawing_dxf(_drawing())], {}),
        # raytrace の追加登録(2026-10-15)と raytrace3d(非共軸): 系は example の table
        "chief_ray": lens_first(), "ray_bundle": lens_first(rings=2), "opd_samples": lens_first(size=8),
        "with_wavelength": lens_first(),
        "with_aiming": lens_first(), "ray_aiming": lens_first(rings=2), "set_vignetting": lens_first(),
        "noncoaxial_layout": s3_first(), "noncoaxial_trace": s3_first(rings=2), "noncoaxial_spot": s3_first(rings=2),
        "image_orientation": s3_first(), "ghost_analysis": s3_first(rings=2), "ghost_image": s3_first(size=16),
        "ghost_path": s3_first(i=1, j=2, rings=1), "noncoaxial_drawing": s3_first(rays=1),
        "optimize_lens": lens_first(iterations=2, rings=2),
        # lensfile(2026-10-18): lens_file_read の返す処方(視野・波長・面の表つき)が要る(印の無い dict は拒否)。
        #   lens_file_write は path=None で書かない(探針がファイルを作らない)。
        "lens_file_system": lambda pool, rng: ([__import__("lensfile").lens_file_read()], {"field_index": 1}),
        "lens_file_write": lambda pool, rng: ([__import__("lensfile").lens_file_read()], {"path": None}),
        # lensconfig(2026-10-19): "configurations" を持つ処方(lensconfig の例)が要る(印の無い dict は拒否)
        "lens_configurations": lambda pool, rng: ([__import__("lensconfig")._example_system()], {}),
        "lens_with_configuration": lambda pool, rng: ([__import__("lensconfig")._example_system()], {"k": 1}),
        "lens_configuration_table": lambda pool, rng: ([__import__("lensconfig")._example_system()], {}),
        "lens_configuration_metrics": lambda pool, rng: ([__import__("lensconfig")._example_system()], {"metric": "efl"}),
        "lens_add_configuration": lambda pool, rng: ([__import__("lensconfig")._example_system()],
                                                     {"surfaces": {0: {"t": 15.0}}}),
        # lensglobal(2026-10-19): モデル硝材 (n_d, V_d) を持つ処方が要る(カタログ名だけの処方は置き換える物が無い)
        "lens_substitute_glasses": lambda pool, rng: ([__import__("lensglobal")._example_doublet()], {}),
        "lens_global_search": lambda pool, rng: ([__import__("lensglobal")._example_doublet()],
                                                 {"variables": ["c0", "c1"], "n_starts": 3, "iterations": 3, "spread": 0.001}),
        # lensstart(2026-12-25): 要求の一組(センサ・視野・作動距離)が要る(既定は全部 None で、足りない値を名指しで断る)
        # 点で選ぶ op(2026-12-27): 点は名前で渡す(既定は None で、無ければ名指しで断る)
        "blob_select_at": lambda pool, rng: ([_spots() * np.arange(1, 11, dtype=np.int32)], {"x": 4.0, "y": 4.0}),
        "region_select_at": lambda pool, rng: ([_spots(diagonal=True)], {"row": 4.0, "col": 4.0}),
        "polygon_select_at": lambda pool, rng: ([[np.array([(0.0, 0.0), (4.0, 0.0), (4.0, 4.0)]), np.array([(4.1, 1.6), (5.0, 1.6), (5.0, 3.0), (4.1, 3.0)])]], {"x": 4.2, "y": 1.0}),
        "points_in_polygon": lambda pool, rng: ([np.array([(3.0, 1.0), (4.2, 1.0), (9.0, 9.0)]), np.array([(0.0, 0.0), (4.0, 0.0), (4.0, 4.0)])], {}),
        "angle_wrap": lambda pool, rng: ([np.linspace(-180.0, 540.0, 1441)], {}),
        "object_table": lambda pool, rng: ([_grains()], {}),
        "object_select": lambda pool, rng: ([_grains(), "area > 27.5"], {"reasons": 2}),
        "object_suggest": lambda pool, rng: ([_grains(), [1, 2], [3, 4]], {"features": "area width height"}),
        "blob_select_in": lambda pool, rng: ([np.eye(8, dtype=np.int32) * 3, (0, 0, 8, 8)], {}),
        "region_select_in": lambda pool, rng: ([np.eye(8, dtype=bool), (0, 0, 8, 8)], {}),
        "polygon_select_in": lambda pool, rng: ([np.array([(0.0, 0.0), (4.0, 0.0), (4.0, 4.0)]), (0, 0, 5, 5)], {}),
        "lens_design_start": lambda pool, rng: ([], {"sensor_px": (2448, 2048), "pixel_um": 3.45, "field_mm": 100.0, "working_distance_mm": 300.0, "detail_mm": 0.1}),
        # lenssolve(2026-10-20): 処方は印のある lens_system の dict。解を外す op は解の付いた処方、afocal の報告は afocal の処方、
        #   afocal_system / lens_zmx_solves_roundtrip は処方を取らず既定の系を作る(None)。像面の曲率は有限の R で探る
        "lens_apply_solves": lens_first(), "lens_solve_set": lens_first(), "lens_solves_list": lens_first(),
        "lens_petzval_radius": lens_first(),
        "lens_solve_clear": lambda pool, rng: ([__import__("lenssolve")._example_doublet()], {}),
        "afocal_system": lambda pool, rng: ([None], {}),
        "lens_afocal_report": lambda pool, rng: ([__import__("lenssolve").afocal_system()], {"rings": 2}),
        "lens_image_surface": lens_first(R=-200.0),
        "lens_zmx_solves_roundtrip": lambda pool, rng: ([None], {}),
        # lensmerit(2026-10-19): オペランド表は処方 + 行のリスト。行の添字が処方の面数を超えない最小の表で探る
        "merit_evaluate": lens_first(operands=[{"op": "EFFL", "target": 100.0}, {"op": "ETGT", "surf": 0, "target": 1.0}]),
        "merit_default": lens_first(rings=2),
        "merit_boundary_operands": lens_first(),
        "merit_contributions": lens_first(operands=[{"op": "EFFL", "target": 100.0}, {"op": "ETGT", "surf": 0, "target": 1.0}]),
        # lensrender(2026-10-20): 処方 + 小さなセンサ。点光源つきのシーンで、どの引数も出力に効く最小の呼び方で探る
        "exit_pupil_samples": lens_first(n=7),
        "trace_sensor_rays": lens_first(),
        "render_scene_through_lens": lambda pool, rng: ([_lens(), _lr_scene()], {"sensor": {"size": (6, 8), "pixel_pitch_um": 25.0},
                                                                              "pupil_samples": 4, "wavelengths": [0.55]}),
        "bokeh_shape": lens_first(pupil_samples=40),
        # ゴーストは面の対の数(貼り合わせ 3 面 = 3 対)より少ない max_ghosts で、数を変えると出力が変わるようにする
        "render_ghost_overlay": lambda pool, rng: ([_lens("doublet")], {"light_xy_mm": (0.0, 0.5), "rings": 3, "max_ghosts": 2,
                                                                      "sensor": {"size": (6, 8), "pixel_pitch_um": 25.0}}),
        "render_compare_prescriptions": lambda pool, rng: ([], {"sensor": {"size": (6, 8), "pixel_pitch_um": 25.0},
                                                              "pupil_samples": 4, "wavelengths": [0.55]}),
        # 効かないノブの門: 止める条件(iterations / tolerance)、連続変数の下限(min_thickness / min_radius)、硝材の外側ループ
        # (glass_iterations / outer_iterations)は、それぞれが出力を変える入力でないと「効かない」と判定される。
        # 開始の厚み 0.3 は min_thickness 0.5 に当たり、R = 1.5 は min_radius 2 に当たる。互いに引き合う行(TOTR / ETGT / CTLT)で
        # 収束が tolerance で止まり、iterations はそのすぐ上
        "optimize_lens_operands": lambda pool, rng: ([__import__("raytrace").lens_system(
            [{"R": 1.5, "t": 0.3, "n": (1.6, 50.0), "ap": 0.9}, {"R": -3.0, "t": None, "n": 1.0}], stop=0)],
            {"operands": [{"op": "EFFL", "target": 1.5, "weight": 1.0},
                          {"op": "RSCH", "target": 0.0, "weight": 5.0, "rings": 2, "pupil_fill": 0.9},
                          {"op": "ETGT", "surf": 0, "target": 0.4, "weight": 5.0},
                          {"op": "TOTR", "target": 4.0, "weight": 1.0},
                          {"op": "CTLT", "surf": 0, "target": 0.45, "weight": 8.0}],
             "variables": ["c0", "c1", "t0", "g0"], "iterations": 8, "tolerance": 1e-2,
             "glass_candidates": [(1.5, 60.0), (1.8, 30.0), (1.7, 45.0)], "glass_iterations": 4,
             "outer_iterations": 3, "min_thickness": 0.5}),
        "merit_function": lens_first(rings=2), "psf_from_opd": lens_first(),
        # 2026-10-18: スルーフォーカス MTF は系 + 像面のずれ。エネルギーの半径は「翼が窓に収まった PSF」が要る
        #   (乱数の画像では 80 % が円の中に無く、拒否が正しい)
        "through_focus_mtf": lens_first(defocus_mm=[-0.1, 0.0, 0.1], frequency_cpmm=[20.0]),
        "energy_radii": lambda pool, rng: ([_gauss_psf()], {"fractions": (0.5, 0.8)}),
        "distortion_map": lens_first(image_size=(32, 32)),
        "calibration_views": lens_first(image_size=(64, 64)),
        "render_through_lens": lambda pool, rng: (
            [rng.random((32, 32)), _lens()], {}),
        # illumination designs
        "irradiance_map": lambda pool, rng: ([_optics_kit()[3]], {"shape": (16, 16)}),
        "defect_contrast": lambda pool, rng: ([_optics_kit()[3]], {"n_azimuth": 4}),
        # cone lights (2026-10-15): the light must carry the 'solid_angle' record of solid_angle_light
        "solid_angle_boundaries": lambda pool, rng: ([_cone_light()], {}),
        "solid_angle_brightness": lambda pool, rng: ([_cone_light()], {"n_samples": 256}),
        "solid_angle_render": lambda pool, rng: ([_tilted_normals(rng), _cone_light()], {"n_samples": 32}),
        # optical scenes
        "camera_rays": os_call(lambda OS, cam, sc, li, rng: ([cam], {})),
        "render_optscene": os_call(lambda OS, cam, sc, li, rng: ([sc, cam, [li]], {})),
        "optscene_depth": os_call(lambda OS, cam, sc, li, rng: ([sc, cam], {})),
        "optscene_mask": os_call(lambda OS, cam, sc, li, rng: ([sc, cam], {"index": 1})),
        "optscene_defect_mask": os_call(lambda OS, cam, sc, li, rng: ([sc, cam], {})),
        "optscene_instances": os_call(lambda OS, cam, sc, li, rng: ([sc, cam], {})),
        "render_studio": os_call(lambda OS, cam, sc, li, rng: ([sc, cam], {"samples": 2, "depth": 1})),
        "linescan_capture": os_call(lambda OS, cam, sc, li, rng: ([sc, cam, [li]], {"lines": 8})),
        # TDI ラインスキャン(linescan): 動きのある条件で呼ぶ(完全同期だと標本数・蛇行の周期が効かない)
        "linescan_acquire": lambda pool, rng: ([0.2 + 0.6 * rng.random((48, 40))],
                                               {"stages": 4, "lines": 20, "sync_error": 0.02, "weave_px": 1.0,
                                                "weave_period_lines": 30.0}),
        "lens_field_profile": lambda pool, rng: ([_ls().linescan_lens_example("linescan")],
                                                 {"image_heights_mm": [0.0, 14.0, 28.0], "grid": 32}),
        "linescan_lens_columns": lambda pool, rng: (
            [_ls().lens_field_profile(None, [0.0, 10.0, 20.0, 28.672], grid=32)], {"width": 512, "pixel_um": 100.0}),
        # 光干渉断層(octscan): 表は kind の印つきなので、それぞれ前段の op の本物の出力から作る
        "oct_from_spectra": lambda pool, rng: (
            [_oct_bs()["spectra"], _oct_bs()["wavelength_nm"]], {"center_nm": 840.0, "bandwidth_nm": 50.0}),
        "oct_k_linearize": lambda pool, rng: ([_oct_it()], {}),
        "oct_dispersion_estimate": lambda pool, rng: ([_oct_it(True)], {"n_grid": 11}),
        "oct_dispersion_compensate": lambda pool, rng: ([_oct_it(True)], {"a2": 20.0, "a3": 2.0}),
        "oct_ascan": lambda pool, rng: ([_oct_it(True)], {}),
        "oct_bscan": lambda pool, rng: ([_oct_bs()], {}),
        # 3-D ラジオシティ(radiosity3d、2026-10-15): パッチの組は kind の印つきの表なので、箱のポケットから作る
        "form_factor_parallel_rects": lambda pool, rng: ([], {"a": 2.0, "b": 1.5, "c": 1.0}),
        "form_factor_perpendicular_rects": lambda pool, rng: ([], {"h": 1.5, "w": 0.8, "length": 1.2}),
        "form_factor_polygons": lambda pool, rng: (
            [[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.0], [0.0, 1.0, 0.0]],
             [[0.3, 0.2, 1.0], [1.3, 0.2, 1.0], [1.3, 1.2, 1.0], [0.3, 1.2, 1.0]]], {"n_quad": 4}),
        "radiosity_patches": lambda pool, rng: ([], {"scene": _gi_kit()[0], "patch_mm": 3.0, "outer_mm": 4.0}),
        # 細かいパッチ(1 mm)で遠い対を作る —— far_ratio が効く入力
        "form_factor_matrix": lambda pool, rng: ([_gi_patches(1.0)], {"n_quad": 2}),
        "radiosity_progressive_3d": lambda pool, rng: (
            [_gi_patches(), _gi_emission(_gi_patches())], {"tol": 1e-6}),
        "render_optscene_gi": lambda pool, rng: (
            [_gi_kit()[0], _gi_kit()[1], [_gi_kit()[2]]], {"patch_mm": 3.0, "outer_mm": 4.0, "study_bounces": 3}),
        # 境界の入力(しきい値 4 本がそれぞれ判定を変える)。本数は指定しない —— 指定すると変種は拒否で終わり、
        # ノブの効き目が測れない(拒否は探針では「呼べなかった」と数えられる)
        "oct_layer_thickness": lambda pool, rng: ([_oct_edge_ascan()], {"n_group": 1.55}),
        "oct_bscan_boundaries": lambda pool, rng: ([_oct_two_lines()], {"n_boundaries": 2}),
        # 光子を渡すと SNR の欄が生きる(η・σ_d が効く)。分散の不一致は材料を渡したときだけ効く
        "oct_design": lambda pool, rng: ([], {"photons_mirror_per_pixel": 1e5, "reflectivity": 1e-3,
                                              "beam_waist_um": 6.0}),
        "oct_interferogram": lambda pool, rng: ([], {"n_pixels": 256, "oversample": 4, "mismatch_material": "SILICA",
                                                     "mismatch_length_mm": 5.0}),
        "oct_bscan_flatten": lambda pool, rng: (
            [__import__("octscan").oct_bscan(_oct_bs()), np.full(12, 60.0)], {"above_um": 10.0, "below_um": 100.0}),
        # フーリエ・タイコグラフィ(fourierptycho): 表は kind の印つきなので、前段の op の本物の出力から作る
        # ★効かないノブを台帳に足して黙らせない(2026-10-23): 既定の入力では効かない 3 本は、効く入力で探る。
        # fp_design の境の許容は NA_obj = 0.12 で軸の 2 番目の LED(NA 0.1135・0.1267、差 0.0065)が許容の 2 倍の内側に入る。
        "fp_design": lambda pool, rng: ([], {"na_obj": 0.12}),
        # fp_usaf_target の phase_rad は位相の、bar_value は振幅の物体のときだけ効く → 両方の物体(kind="both")で探る。
        "fp_usaf_target": lambda pool, rng: ([], {"kind": "both", "groups": (8, 9), "elements": (1, 2, 3),
                                                   "shape": (128, 128)}),
        "fp_capture": lambda pool, rng: ([_fp_target()["amplitude"], 0.5 * _fp_target()["coverage"]], {"n_side": 5}),
        "fp_stack_from_images": lambda pool, rng: (
            [_fp_stack()["images"], _fp_stack()["kx"] * 0.532, _fp_stack()["ky"] * 0.532],
            {"wavelength_um": 0.532, "na_obj": 0.1, "pixel_um": 1.3}),
        # fp_reconstruct の led_start は LED の位置の補正(led_correction=True)を始める回なので、補正つきで探る。
        # 補正の開始が 3 回目(既定)だと 40 回で回数切れになり agree_tol が効かない → 6 回目から(2 本の差 0.15 が
        # 許容 0.08 の 2 倍の内側に入り、agree_tol の半分・倍で判定が変わる)。
        "fp_reconstruct": lambda pool, rng: ([_fp_stack()], {"n_iter": 40, "on_fail": "record", "led_correction": True,
                                                            "led_start": 6}),
        "fp_element_contrast": lambda pool, rng: ([_fp_target()["amplitude"], _fp_target()], {}),
        "inspection_dataset": os_call(lambda OS, cam, sc, li, rng: ([sc, cam, [li]], {"n": 2})),
        "dataset_throughput": os_call(lambda OS, cam, sc, li, rng: (
            [OS.inspection_dataset(sc, cam, [li], n=2)], {})),
        "defocus_blur": os_call(lambda OS, cam, sc, li, rng: (
            [_srgb(rng, (24, 24, 3)), OS.optscene_depth(sc, cam), cam], {})),
        "diffraction_blur": os_call(lambda OS, cam, sc, li, rng: ([_srgb(rng, (24, 24, 3)), cam], {})),
        "trace_rays": os_call(lambda OS, cam, sc, li, rng: (
            [sc, np.tile([0.0, 0.0, 50.0], (8, 1)),
             np.tile([0.0, 0.0, -1.0], (8, 1)) + 0.05 * rng.standard_normal((8, 3))], {})),
        "illumination_visibility": os_call(lambda OS, cam, sc, li, rng: (
            [sc, np.column_stack([rng.uniform(-20, 20, (8, 2)), np.zeros(8)]), li], {})),
        "surface_defect": os_call(lambda OS, cam, sc, li, rng: ([sc[0], rng.random((24, 24))], {})),
        "surface_finish": os_call(lambda OS, cam, sc, li, rng: ([sc[0]], {"shape": (32, 32)})),
        "random_defects": os_call(lambda OS, cam, sc, li, rng: ([sc[0]], {})),
        "scene_difference": os_call(lambda OS, cam, sc, li, rng: (
            [OS.scene_box((0.0, 0.0, 5.0), (5.0, 5.0, 5.0)), OS.scene_sphere((0.0, 0.0, 10.0), 3.0)], {})),
        "scene_sphere": os_call(lambda OS, cam, sc, li, rng: ([(0.0, 0.0, 5.0), 5.0], {})),
        "scene_box": os_call(lambda OS, cam, sc, li, rng: ([(0.0, 0.0, 5.0), (4.0, 4.0, 4.0)], {})),
        "scene_cylinder": os_call(lambda OS, cam, sc, li, rng: ([(0.0, 0.0, 5.0), 4.0, 3.0], {})),
        "sensor_diagonal_mm": os_call(lambda OS, cam, sc, li, rng: ([OS.sensor_spec()], {})),
        "covers_sensor": os_call(lambda OS, cam, sc, li, rng: (
            [OS.lens_spec(f_number=4.0, image_circle_mm=16.0), OS.sensor_spec()], {})),
        "lens_spec": lambda pool, rng: ([], {"f_number": 4.0}),
        "optical_budget": lambda pool, rng: ([], {"f_number": 4.0}),
        "interface_budget": os_call(lambda OS, cam, sc, li, rng: ([OS.sensor_spec()], {})),
        "vision_layout": os_call(lambda OS, cam, sc, li, rng: (
            [OS.sensor_spec(resolution=(24, 24)), OS.lens_spec(f_number=4.0), [li]], {})),
        "layout_capture": os_call(lambda OS, cam, sc, li, rng: (
            [layout(OS, li)], {"supersample": 1})),
    }
    return out


def _array_builders():
    def lab3(*extra):
        return lambda pool, rng: ([_labels3d()] + [e(rng) for e in extra], {})
    spd = lambda rng: (lambda a: a @ a.T + 3.0 * np.eye(4))(rng.standard_normal((4, 4)))  # noqa: E731
    return {
        # 3-D label volumes (the pool's labels are 2-D half the time)
        "vol_colorize_labels": lab3(), "vol_label_shape_stats": lab3(),
        "vol_label_legend": lab3(), "vol_select_labels": lab3(),
        "vol_labels_to_meshes": lab3(), "vol_label_volume_render": lab3(),
        "vol_region_props": lab3(), "vol_nearest_label": lab3(),
        "vol_label_overlay": lambda pool, rng: ([rng.random((12, 12, 12)), _labels3d()], {}),
        "skeleton_graph3d": lambda pool, rng: ([_labels3d() > 0], {}),
        "vol_resize": lambda pool, rng: ([rng.random((12, 12, 12))], {"factor": 0.5}),
        # sRGB must lie in [0, 1]
        "rgb_to_lab": lambda pool, rng: ([_srgb(rng)], {}),
        "rgb_to_xyz": lambda pool, rng: ([_srgb(rng)], {}),
        "delta_e_map": lambda pool, rng: ([_srgb(rng), _srgb(rng)], {}),
        "color_transfer": lambda pool, rng: ([_srgb(rng), _srgb(rng)], {}),
        # square / structured matrices
        "mat_lu": lambda pool, rng: ([rng.standard_normal((5, 5)) + 5.0 * np.eye(5)], {}),
        "mat_qr": lambda pool, rng: ([rng.standard_normal((6, 4))], {}),
        "mat_cholesky": lambda pool, rng: ([spd(rng)], {}),
        "mat_eig": lambda pool, rng: ([rng.standard_normal((5, 5))], {}),
        "mat_expm": lambda pool, rng: ([0.3 * rng.standard_normal((4, 4))], {}),
        "mat_logm": lambda pool, rng: ([spd(rng)], {}),
        "se3_exp": lambda pool, rng: ([0.3 * rng.standard_normal(6)], {}),
        "se3_log": lambda pool, rng: ([np.block([[_rot(rng), rng.standard_normal((3, 1))],
                                                 [np.zeros((1, 3)), np.ones((1, 1))]])], {}),
        "color_correction_matrix": lambda pool, rng: (
            [_srgb(rng), np.eye(3) + 0.05 * rng.standard_normal((3, 3))], {}),
        "rgb_apply_gains": lambda pool, rng: ([_srgb(rng), rng.uniform(0.5, 2.0, 3)], {}),
        "raw_apply_gains": lambda pool, rng: ([rng.random((16, 16)), rng.uniform(0.5, 2.0, 4)], {}),
        "chebyshev_eval_nd": lambda pool, rng: (
            [__import__("mathnumerics").chebyshev_coeffs_nd(rng.random((6, 5))),
             rng.uniform(-1.0, 1.0, (10, 2))], {}),
        "delaunay_triangulate": lambda pool, rng: ([rng.random((20, 2))], {}),
        "nurbs_curve": lambda pool, rng: ([rng.random((6, 2))], {"n": 40}),
        "nurbs_revolve": lambda pool, rng: ([np.column_stack([1.0 + rng.random(5), np.linspace(0, 1, 5)])],
                                            {"n": (12, 12)}),
        "hist_distance": lambda pool, rng: ([rng.random(16) + 0.1, rng.random(16) + 0.1], {}),
        "stat_chi2_gof": lambda pool, rng: ([rng.integers(5, 30, 8).astype(float)], {}),
        "lomb_scargle": lambda pool, rng: (
            [np.sort(rng.uniform(0, 10, 60)), np.sin(np.linspace(0, 20, 60)), np.linspace(0.05, 2.0, 40)], {}),
        "hankel_transform": lambda pool, rng: (
            [np.linspace(0.0, 5.0, 64), np.exp(-np.linspace(0.0, 5.0, 64) ** 2)], {"n": 64}),
        "ms_ssim": lambda pool, rng: ([rng.random((48, 48)), rng.random((48, 48))],
                                      {"weights": (0.5, 0.5), "win_size": 7}),
        "piv_multipass": lambda pool, rng: (
            [_tex(rng), np.roll(_tex(rng), 1, 0)], {"windows": (32, 16)}),
    }


_CCF_CACHE: dict = {}


def _ct_design():
    """既定の Czerny–Turner の設計表(gratingspec、1200 本/mm・500〜750 nm)。呼ぶたびに作る(軽い)。"""
    import gratingspec
    return gratingspec.czerny_turner_design()


def _ct_spectrum(rng):
    """250〜800 nm の連続光 + 輝線 3 本(0.04 nm 刻み)。2 次・3 次の像が帯域へ落ちる短波長を含む
    (``max_order_multiple`` と ``higher_order_efficiency`` が効く入力)。"""
    lam = np.arange(250.0, 800.0, 0.04)
    s = 0.2 + 0.1 * rng.random()
    y = np.full(lam.size, s)
    for l0 in (312.6, 546.07, 576.96):
        y = y + np.exp(-0.5 * ((lam - l0) / 0.03) ** 2)
    return np.column_stack([lam, y])


def _ill_train(kind="kohler"):
    """既定の顕微鏡の照明系(illumdesign)。"""
    import illumdesign
    return illumdesign.illumination_train(kind)


def _filament(rng):
    """コイルの縞の入った光源の放射輝度の地図(ケーラーでは写らず、クリティカルでは写る)。"""
    n = 32
    xx = np.arange(n)[None, :] * np.ones((n, 1))
    return 0.4 + 0.6 * (np.sin(xx / n * 2.0 * np.pi * (3.0 + rng.random())) > 0.0)


def _ccf_probe():
    """既定の対物レンズの較正表(chromconf)。1 回だけ作り、呼ぶたびに深いコピーを渡す。"""
    if "probe" not in _CCF_CACHE:
        import chromconf
        _CCF_CACHE["probe"] = chromconf.chromatic_confocal_probe()
    return copy.deepcopy(_CCF_CACHE["probe"])


def _ccf_plate_spectrum(substrate=1.0):
    """厚さ 500 µm のホウケイ酸クラウン(n_d 1.517)の板の戻りスペクトル(表裏の 2 ピーク、雑音なし)。

    下が空気(1.0)なら 2 ピークはほぼ同じ高さ。下が Si なら裏のピークが表の約 4 倍になり、
    ``min_prominence`` と ``max_peaks`` の両方が結果を変える入力になる(効かないノブの探針用)。
    """
    key = ("plate", substrate)
    if key not in _CCF_CACHE:
        import chromconf
        _CCF_CACHE[key] = chromconf.chromatic_confocal_spectrum(
            _ccf_probe(), 300.0, stack=((chromconf.GLASS_CROWN, 500.0),), substrate=substrate)
    return _CCF_CACHE[key].copy()


def _batch2_builders():
    """Second batch (2026-10-11): one-line inputs in the units / ranges the docstrings state."""
    nm = lambda: np.linspace(400.0, 700.0, 31)                       # noqa: E731
    cos_i = lambda rng: np.linspace(0.05, 1.0, 16)                   # noqa: E731
    H = np.linspace(1.0, 100.0, 12)                                  # exposure steps
    mu_y = 10.0 + 2.0 * H                                            # linear response [DN]
    airfoil = lambda: (lambda t: np.column_stack(                    # noqa: E731
        [0.5 + 0.5 * np.cos(t), 0.08 * np.sin(t) * (1.0 + 0.3 * np.cos(t))]))(
            np.linspace(0.0, 2.0 * np.pi, 120, endpoint=False))

    def pose6(rng):
        return np.concatenate([0.2 * rng.standard_normal(3), rng.standard_normal(3)])

    def T(rng):
        return np.block([[_rot(rng), rng.standard_normal((3, 1))], [np.zeros((1, 3)), np.ones((1, 1))]])

    def ot(rng):
        a = rng.random(6) + 0.1
        b = rng.random(5) + 0.1
        x, y = np.linspace(0, 1, 6), np.linspace(0, 1, 5)
        return a / a.sum(), b / b.sum(), (x[:, None] - y[None, :]) ** 2

    def ot_sq(rng):
        a = rng.random(6) + 0.1
        b = rng.random(6) + 0.1
        x = np.linspace(0, 1, 6)
        return a / a.sum(), b / b.sum(), (x[:, None] - x[None, :]) ** 2

    def plan(rng):
        import colortransport
        a, b, c = ot(rng)
        return colortransport.sinkhorn(a, b, c), c

    def _spec_curve(rng, lo=900.0, hi=1200.0):
        import spectralrad
        return spectralrad.led_spectrum(1000.0 + 100.0 * rng.random(), 40.0 + 40.0 * rng.random(), lo, hi, 61)

    def _ps_nom():
        import pixelshift
        return pixelshift.pixel_shift_pattern("4shot")

    def _ps_scene(rng):
        # 画素より細かい模様(画素ごとに一定だと、開口率を変えても値が動かず fill_factor が死んで見える)
        return rng.random((56, 56, 3))

    def _ps_raw(rng):
        # 白い部品が 2 px/枚 で動く(静止だけだと動き検出の noise_sigma が効く場面が無い)
        import pixelshift
        base = np.repeat(np.repeat(rng.random((14, 14, 3)), 4, 0), 4, 1)
        scenes = []
        for i in range(4):
            sc = base.copy()
            sc[16:32, 8 + 8 * i:24 + 8 * i] = 0.95
            scenes.append(sc)
        raw = pixelshift.pixel_shift_capture(np.stack(scenes), 4, _ps_nom(), "RGGB", per_frame=True)
        return raw + 0.01 * rng.standard_normal(raw.shape)

    def _lk_clip(rng):
        # lockin(2026-10-19): 周期が整数(32 枚 / 16 fps / 2 Hz = 4 周期)の画像列 = 振幅・位相・直流が画素ごとに違う正弦
        k = np.arange(32)[:, None, None]
        amp, ph, dc = 0.2 + rng.random((8, 8)), 6.0 * rng.random((8, 8)) - 3.0, 1.0 + rng.random((8, 8))
        return dc + amp * np.cos(2.0 * np.pi * 2.0 * k / 16.0 + ph)

    def _lk_height(rng):
        yy, xx = np.mgrid[0:16, 0:16]
        return 3.0 * np.exp(-((yy - 8.0) ** 2 + (xx - 8.0) ** 2) / 20.0) + 0.1 * rng.random((16, 16))

    def _lk_demod(rng):
        import lockin
        return lockin.lockin_demodulate(lockin.lockin_ring_synthesize(_lk_height(rng), 20.0, 8, 1, 16, 2), 1.0, 16.0)

    def _film_spec(rng):
        import filmoptics
        return filmoptics.multilayer_reflectance([("SIO2", 300.0 + 900.0 * rng.random())], "SI", 400.0, 800.0, 81)

    def _film_bands(rng):
        # RGB(線形 sRGB)の 3 帯域・厚い側(0.6〜1.4 µm)・雑音 0.003: 色が周期的に似る範囲なので、
        # 候補の閾 ambiguity_rms が候補の数を動かす(分光 6 帯域の無雑音では閾が効かず死にノブに見えた)。
        import filmoptics
        d = 600.0 + 800.0 * rng.random((8, 8))
        col = filmoptics.film_color("SIO2", "SI", 0.0, 1500.0, 1501)
        rgb = np.array([np.interp(d, col["thickness_nm"], col["linear_srgb"][:, k]) for k in range(3)])
        return rgb + 0.003 * rng.standard_normal(rgb.shape)
    def _itof_depth(rng):
        # 段差のある距離の図(箱 0.8 m と床 1.2 m)。段差が無いと flying_pixel_mask の閾値が効く場面が無い。
        d = 1.2 + 0.02 * rng.random((32, 32))
        d[8:20, 10:24] = 0.8
        return d

    def _itof_raw(rng, freqs=(16e6, 80e6, 120e6), **kw):
        import itof
        return itof.itof_capture(_itof_depth(rng), frequencies_hz=freqs, seed=int(rng.integers(1 << 30)), **kw)

    def _itof_phase(rng, freqs=(16e6, 80e6, 120e6), **kw):
        import itof
        return itof.itof_phase_amplitude(_itof_raw(rng, freqs, **kw))

    def _itof_mp(rng):
        # 等間隔 8 周波・2 経路(半透明の板 0.5 m と奥の面)。経路が 1 本だと分ける物が無い。
        import itof
        d = np.full((8, 8), 1.3)
        raw = itof.itof_capture(d, frequencies_hz=tuple(20e6 * np.arange(1, 9)), signal_electrons=2e5,
                                paths_depth=np.full((1, 8, 8), 0.5), paths_amplitude=np.full((1, 8, 8), 0.3),
                                seed=int(rng.integers(1 << 30)))
        return itof.itof_phase_amplitude(raw)

    def _itof_fly(rng):
        # 1 行ごとに段差の高さ(3〜33 cm)・台地の傾き・混ざる割合を変えた距離の図と、画素ごとの雑音 1.5 cm。
        # 閾値(×0.5 / ×2)・n_sigma・台地の比・半径(2 画素に広がる混合)のどれを変えても印が動く場面を作る。
        r = np.random.default_rng(7)
        d = np.empty((40, 24))
        for i in range(40):
            jump, slope, frac = 0.03 + 0.3 * r.random(), 0.03 * r.random(), r.random()
            row = 1.0 + slope * np.arange(24)
            row[12:] += jump
            row[12] = row[11] + slope + frac * jump
            if i % 3 == 0:
                row[13] = row[12] + (row[14] - row[12]) * r.random()
            d[i] = row
        return d, np.full((40, 24), 0.015)

    def _itof_wig(rng):
        # 矩形波の 4 段で撮った壁(0.1〜7.4 m)の位相と、レール上の 24 点の較正の組(n_harmonics と n_phases が効く)
        import itof
        pos = np.linspace(0.1, 7.4, 120)
        raw = itof.itof_capture(pos[None, :], frequencies_hz=(20e6,), waveform="square", signal_electrons=1e6, seed=5)
        ph = itof.itof_phase_amplitude(raw)["phase"]
        true = np.mod(4 * np.pi * 20e6 * pos / itof.C_LIGHT, 2 * np.pi)
        idx = np.linspace(0, 119, 24).astype(int)
        return ph, (ph[0, 0, idx], true[idx])

    def ula(rng):
        import mathspectral
        return mathspectral.ula_snapshots((10.0, -20.0), n_elements=8, n_snapshots=64)

    return {
        # ★探針の 32×32 だと目盛の文字幅が書体で変わり、手元(Windows の書体)は右に 3 px はみ出して
        #   拒否・CI(代替書体)は収まって通る —— 環境で判定が割れた(2026-10-11)。余白を取って両方で通す。
        "annotate_colorbar": lambda pool, rng: ((np.full((96, 128), 0.5), np.outer(np.linspace(0.0, 1.0, 96), np.ones(128)),
                                                 (8, 8, 12, 80)), {}),
        # optics: physical ranges (cos in [0, 1], wavelengths in nm, path >= 0)
        "fresnel_dielectric": lambda pool, rng: ([cos_i(rng)], {}),
        "fresnel_conductor": lambda pool, rng: ([cos_i(rng), 0.2, 3.0], {}),
        "slab_transmittance": lambda pool, rng: ([cos_i(rng)], {}),
        "rough_transmission": lambda pool, rng: ([cos_i(rng)], {}),
        "cie_xyz_from_wavelength": lambda pool, rng: ([nm()], {}),
        "thin_film_reflectance": lambda pool, rng: ([nm()], {}),
        "prism_min_deviation_deg": lambda pool, rng: ([nm()], {}),
        "beer_lambert_transmittance": lambda pool, rng: ([np.linspace(0.0, 50.0, 16)], {}),
        "metal_optical_constants": lambda pool, rng: ([], {"metal": "al", "wavelength_nm": nm()}),
        "spectrum_to_srgb": lambda pool, rng: ([nm(), rng.random(31)], {}),
        # spectralrad(2026-10-14): 曲線(pairs)を受ける 4 本は、波長が昇順の**本物の分光曲線**を種にする
        # (汎用の pairs の種は x が昇順でなく、波長の検査で全部拒否される)。
        "energy_to_photons": lambda pool, rng: ([_spec_curve(rng)], {}),
        "spectral_integral": lambda pool, rng: ([_spec_curve(rng)], {}),
        "spectral_integral_table": lambda pool, rng: ([_spec_curve(rng)], {}),
        "spectral_stats": lambda pool, rng: ([_spec_curve(rng)], {}),
        "spectral_product": lambda pool, rng: ([_spec_curve(rng), _spec_curve(rng, 850.0, 1250.0)], {}),
        # filmoptics(2026-10-15): 膜厚の逆問題は**本物の反射スペクトル**(Si 上の SiO₂、昇順の波長)と、既定の 6 帯域に
        # RGB の帯域画像を種にする(汎用の pairs / images の種は波長が昇順でなく、帯域の数も合わない)。
        "film_thickness_fft": lambda pool, rng: ([_film_spec(rng)], {}),
        "film_thickness_fit": lambda pool, rng: ([_film_spec(rng)], {}),
        "film_thickness_map": lambda pool, rng: ([_film_bands(rng), None], {"mode": "srgb"}),
        # pixelshift(2026-10-15): 細かく描いた RGB のシーン(1 センサ画素 = 4 × 4 標本)と、公称のシフト列
        "pixel_shift_capture": lambda pool, rng: ([_ps_scene(rng), 4, _ps_nom()], {}),
        "pixel_shift_merge": lambda pool, rng: ([_ps_raw(rng), _ps_nom()], {"motion_threshold": 4.0}),
        "pixel_shift_motion_mask": lambda pool, rng: ([_ps_raw(rng), _ps_nom()], {}),
        "pixel_shift_resolution_budget": lambda pool, rng: ([3.45, 2.8], {}),
        # lockin(2026-10-19): 画像列は周期が整数の正弦、符号は Walsh 行、法線の復元はリングの像を復調した表を種にする
        "lockin_demodulate": lambda pool, rng: ([_lk_clip(rng), 2.0, 16.0], {}),
        "lockin_amplitude": lambda pool, rng: ([_lk_clip(rng), 2.0, 16.0], {}),
        "lockin_phase": lambda pool, rng: ([_lk_clip(rng), 2.0, 16.0], {}),
        "lockin_noise_floor": lambda pool, rng: ([64, 0.1 + rng.random(), 1.0], {}),
        "lockin_walsh_codes": lambda pool, rng: ([16, 3], {}),
        "lockin_separate": lambda pool, rng: ([_lk_clip(rng), __import__("lockin").lockin_walsh_codes(32, 3)], {}),
        "lockin_ring_synthesize": lambda pool, rng: ([_lk_height(rng), 20.0, 8, 1, 16, 2], {}),
        "lockin_ring_normals": lambda pool, rng: ([_lk_demod(rng), 20.0], {}),
        "lockin_thermal_wave": lambda pool, rng: ([1e-3 * (1.0 + 2.0 * rng.random((8, 8))), 4.2e-7, 0.1, 16, 2], {}),
        # watermedia(2026-10-19): 風速・角度・屈折率は物理の範囲、点は水中(z < 0)、目は水面の上、画像は 3 バンドの非負
        "ocean_spectrum": lambda pool, rng: ([4.0 + 10.0 * rng.random()], {"kind": "jonswap"}),
        "ocean_height_field": lambda pool, rng: ([16, 60.0, 4.0 + 8.0 * rng.random(), 360.0 * rng.random()], {"seed": int(rng.integers(0, 1000)), "directional": "cos2s"}),
        "fresnel_water_air": lambda pool, rng: ([90.0 * rng.random()], {}),
        "snell_window": lambda pool, rng: ([0.5 + 5.0 * rng.random()], {}),
        "refracted_view": lambda pool, rng: ([np.array([[0.0, 0.0, -1.0 - rng.random()], [0.5, 0.3, -2.0]]), np.array([2.0 * rng.random(), 1.0, 3.0])], {}),
        "water_attenuation": lambda pool, rng: ([0.42 + 0.25 * rng.random(), "jerlov_II"], {"depth_m": 3.0 * rng.random()}),
        "underwater_image": lambda pool, rng: ([0.2 + 0.8 * rng.random((6, 6, 3)), 2.0 * rng.random((6, 6)), 6.0 * rng.random((6, 6))], {}),
        "phase_function_hg": lambda pool, rng: ([2.0 * rng.random(7) - 1.0, 1.8 * rng.random() - 0.9], {}),
        "scattering_phase_petzold": lambda pool, rng: ([0.1 + 179.0 * rng.random(5)], {}),
        "cylinder_lens_caustic": lambda pool, rng: ([10.0 + 20.0 * rng.random(), 1.4 + 0.2 * rng.random(), 1.333, 1.0], {}),
        # watervision(2026-10-20): 波は小さく(波頭より底が深い)、瓶は粗い画素で、濡れ面の角度は [0, 90)、欠陥マスクは両クラスを含める
        "caustic_irradiance": lambda pool, rng: ([0.01 * rng.standard_normal((16, 16)), 2.0 + 2.0 * rng.random(), 1.0 + rng.random(), [60.0 * rng.random(), 360.0 * rng.random()]], {"ray_density": 1}),
        "bottle_image": lambda pool, rng: ([20.0 + 20.0 * rng.random(), 2.0, 80.0, rng.random(), 1.45 + 0.15 * rng.random(), 1.333], {"pixel_pitch_um": 1000.0}),
        "fill_level_from_image": lambda pool, rng: ([np.where(np.arange(40)[:, None] < 10 + int(rng.integers(0, 20)), 0.9, 0.5) + 0.01 * rng.random((40, 12)), 100.0], {}),
        # 2026-11-11: 瓶の背景の地図は粗い画素・低い帯で。逆当てはめはその地図を入力に(画素 100 um、カメラ 400 mm、背景 120 mm)
        "bottle_background_map": lambda pool, rng: ([20.0 + 10.0 * rng.random(), 1.5, 3.0, rng.random(), 1.45 + 0.15 * rng.random(), 1.333], {"pixel_pitch_um": 100.0, "size": (30, 400)}),
        "bottle_fit_from_pattern": lambda pool, rng: _bottle_fit_args(rng),
        "wet_surface_appearance": lambda pool, rng: ([0.05 + 0.9 * rng.random(), rng.random(), 30.0 * rng.random(), 80.0 * rng.random(), 80.0 * rng.random()], {}),
        "wet_dry_inspection_pair": lambda pool, rng: ([0.2 + 0.7 * rng.random((16, 16)), np.arange(16)[:, None] < 4 + np.zeros((1, 16), dtype=bool), 0.2, 10.0 * rng.random(), 60.0 * rng.random(), 60.0 * rng.random()], {}),
        "underwater_inspection_image": lambda pool, rng: ([0.2 + 0.8 * rng.random((6, 6, 3)), 1.0 + 5.0 * rng.random((6, 6)), "jerlov_II"], {"light": "both"}),
        "caustic_floor_segmentation": lambda pool, rng: ([1.0 + 0.3 * rng.random((16, 16))], {}),
        # chromconf(2026-10-15): 較正表(table)は汎用の table の種({"pre", "post"})では作れないので、既定の
        #   対物レンズの較正表を種にする。peaks には透明板の表裏の 2 ピークのスペクトルを渡す(1 ピークだと
        #   max_peaks のノブが効かない入力になる)。
        "chromatic_confocal_spectrum": lambda pool, rng: ([_ccf_probe()], {"surface_um": 300.0 + 400.0 * rng.random()}),
        "chromatic_confocal_peaks": lambda pool, rng: ([_ccf_plate_spectrum("SI")], {}),
        "chromatic_confocal_readout": lambda pool, rng: (
            [__import__("chromconf").chromatic_confocal_peaks(_ccf_plate_spectrum()), _ccf_probe()], {"layer_material": __import__("chromconf").GLASS_CROWN}),
        "chromatic_confocal_limits": lambda pool, rng: ([_ccf_probe()], {}),
        # gratingspec(2026-10-15): 設計表(table)は汎用の table の種では作れないので、既定の Czerny–Turner を種に。
        #   spectrum には 2 次・3 次の像が帯域へ落ちる短波長を含む細かいスペクトルを渡す。
        "spectrometer_bandpass": lambda pool, rng: ([_ct_design()], {}),
        "spectrometer_slit_image": lambda pool, rng: ([_ct_design()], {}),
        "spectrometer_spectrum": lambda pool, rng: ([_ct_design(), _ct_spectrum(rng)], {}),
        # illumdesign の照明系(2026-10-15): 照明系の表と、縞の入った光源(クリティカルなら写る)
        "illumination_field": lambda pool, rng: ([_ill_train("critical")], {"source_radiance": _filament(rng)}),
        # 2026-10-15 近赤外の分光撮像: 吸収係数の曲線(材料表)と反射率の曲線(Kubelka–Munk)を種に
        "kubelka_munk_reflectance": lambda pool, rng: ([__import__("materials").material_nir_absorption(
            ("PE", "PP", "NUT_KERNEL")[int(rng.integers(3))], 900.0, 2500.0, 161)], {}),
        "hyperspectral_capture": lambda pool, rng: ([__import__("spectralrad").spectral_reflectance_from_material(
            ("PE", "NUT_SHELL", "NUT_KERNEL")[int(rng.integers(3))], wl_min_nm=900.0, wl_max_nm=2500.0, n_points=321)], {}),
        # itof(2026-10-15): 段差のある距離の図、3 周波の生信号・位相の表、2 経路の 8 周波、矩形波の位相
        "itof_capture": lambda pool, rng: ([_itof_depth(rng)], {"frequencies_hz": (16e6, 80e6, 120e6), "ambient_electrons": 500.0,
                                                                 "read_noise_e": 5.0}),
        "itof_phase_amplitude": lambda pool, rng: ([_itof_raw(rng, read_noise_e=5.0)], {}),
        "itof_unwrap_multifreq": lambda pool, rng: ([_itof_phase(rng)], {}),
        "itof_multipath_separate": lambda pool, rng: ([_itof_mp(rng)], {}),
        "itof_flying_pixel_mask": lambda pool, rng: ([_itof_fly(rng)[0]], {"depth_sigma": _itof_fly(rng)[1]}),
        "itof_wiggling_correct": lambda pool, rng: ([_itof_wig(rng)[0]], {"frequencies_hz": (20e6,),
                                                                         "calibration": _itof_wig(rng)[1]}),
        "grating_wavelengths": lambda pool, rng: ([1.6, 0.0, 0.45], {}),
        "mueller_checks": lambda pool, rng: ([np.eye(4)], {}),
        "veiling_glare_index": lambda pool, rng: (
            [rng.random((32, 32)), np.pad(np.ones((8, 8), bool), 12), ~np.pad(np.ones((16, 16), bool), 8)], {}),
        "mtf50": lambda pool, rng: ([np.column_stack([np.linspace(0, 0.5, 26), np.exp(-np.linspace(0, 0.5, 26) / 0.2)])], {}),
        # EMVA 1288: a linear camera
        "emva_photon_transfer": lambda pool, rng: ([mu_y, 0.5 * (mu_y - 10.0) + 4.0, 10.0, 4.0, mu_y[-1] * 1.05], {}),
        "emva_quantum_efficiency": lambda pool, rng: ([5.0 * H, mu_y, 10.0, mu_y[-1] * 1.05, 0.5], {}),
        "emva_linearity_error": lambda pool, rng: ([H, mu_y + 0.1 * np.sin(H), 10.0, mu_y[-1] * 1.05], {}),
        "emva_snr_curve": lambda pool, rng: ([np.linspace(1.0, 1e4, 20), 0.6, 3.0, 0.5], {}),
        "emva_sensitivity_threshold": lambda pool, rng: ([0.6, 3.0, 0.5], {}),
        "emva_dynamic_range": lambda pool, rng: ([5e4, 10.0], {}),
        "emva_defect_pixels": lambda pool, rng: ([100.0 + rng.standard_normal((32, 32)), 16, 3.0], {}),
        "emva_dark_current": lambda pool, rng: ([np.linspace(0.01, 0.06, 6), 10.0 + 30.0 * np.linspace(0.01, 0.06, 6), 0.5], {}),
        "emva_spatial_nonuniformity": lambda pool, rng: (
            [10.0 + rng.standard_normal((4, 16, 16)), 200.0 + 3.0 * rng.standard_normal((4, 16, 16)), 0.5], {}),
        # transport (shapes that agree)
        "sinkhorn": lambda pool, rng: (list(ot(rng)), {}),
        "sinkhorn_distance": lambda pool, rng: (list(ot(rng)), {}),
        "sinkhorn_divergence": lambda pool, rng: (list(ot_sq(rng)), {}),
        "transport_cost": lambda pool, rng: (list(plan(rng)), {}),
        "apply_transport": lambda pool, rng: ([plan(rng)[0], rng.random(5)], {}),
        # geometry / poses
        "distance_segment_segment": lambda pool, rng: ([rng.standard_normal(3) for _ in range(4)], {}),
        "relative_pose": lambda pool, rng: ([pose6(rng), pose6(rng)], {}),
        "rotation_translation_error": lambda pool, rng: ([T(rng), T(rng)], {}),
        "dem_ecef_to_geodetic": lambda pool, rng: (
            [np.array([[6378137.0, 0.0, 0.0], [0.0, 6378137.0, 100.0], [4.0e6, 3.0e6, 3.5e6]])], {}),
        # representation conversions
        "indices_to_labels": lambda pool, rng: ([np.array([0, 3, 5, 7])], {}),
        "select_points": lambda pool, rng: ([rng.random((10, 3)), np.array([0, 3, 5, 7])], {}),
        "polar_to_cscalar": lambda pool, rng: ([np.array([[2.0, 0.5]])], {}),
        "shape_index_to_curvature": lambda pool, rng: ([np.column_stack([np.linspace(-0.9, 0.9, 8), np.ones(8)])], {}),
        "curvature_to_shape_index": lambda pool, rng: ([np.column_stack([rng.random(8) + 0.5, rng.random(8)])], {}),
        "curvature_to_table": lambda pool, rng: ([np.column_stack([rng.random(8) + 0.5, rng.random(8)])], {}),
        # math / statistics
        "interp_scattered": lambda pool, rng: (
            [rng.random((40, 2)), rng.random(40), 0.2 + 0.6 * rng.random((10, 2))], {}),
        "stat_ttest_paired": lambda pool, rng: ([rng.random(12), rng.random(12) + 0.1], {}),
        "laplace_inverse_talbot": lambda pool, rng: ([np.array([1.0]), np.array([1.0, 1.0]), np.linspace(0.1, 3.0, 8)], {}),
        "crlb_gaussian": lambda pool, rng: ([np.linspace(-3, 3, 41), np.array([1.0, 0.0, 1.0])], {}),
        "ula_snapshots": lambda pool, rng: ([], {"angles_deg": (10.0, -20.0), "n_snapshots": 64}),
        "music_doa": lambda pool, rng: ([ula(rng)["X"] if isinstance(ula(rng), dict) else ula(rng)], {"n_sources": 2}),
        "esprit_doa": lambda pool, rng: ([ula(rng)["X"] if isinstance(ula(rng), dict) else ula(rng)], {"n_sources": 2}),
        "sun_position": lambda pool, rng: ([35.68, 139.77, 1.7e9 + 3600.0 * np.arange(6)], {}),
        # sections, monogenic signals, attention
        "profile_sides": lambda pool, rng: ([airfoil()], {}),
        "profile_thickness": lambda pool, rng: ([airfoil()], {}),
        "profile_camber": lambda pool, rng: ([airfoil()], {}),
        "profile_trailing_edge_gap": lambda pool, rng: ([airfoil()], {}),
        "monogenic_amplitude": lambda pool, rng: ([__import__("quatimage").monogenic_signal(_tex(rng)[:32, :32])], {}),
        "monogenic_phase": lambda pool, rng: ([__import__("quatimage").monogenic_signal(_tex(rng)[:32, :32])], {}),
        "monogenic_orientation": lambda pool, rng: ([__import__("quatimage").monogenic_signal(_tex(rng)[:32, :32])], {}),
        "kv_cache_decode": lambda pool, rng: ([rng.standard_normal((1, 8)), rng.standard_normal((6, 8)),
                                               rng.standard_normal((6, 8))], {}),
        "attention_grouped": lambda pool, rng: ([rng.standard_normal((6, 8)), rng.standard_normal((6, 4)),
                                                 rng.standard_normal((6, 4))], {"n_heads": 2, "n_kv_heads": 1}),
    }


def _knob_builders():
    """Third batch (2026-10-11): inputs on which a knob CAN show itself.

    The dead-knob gate (``tools/ledger_gaps``) flagged these knobs; reading each op showed
    the probe input was the reason, not the op:

    * ``refract_rays`` -- the pool handed the same (160, 3) array as directions AND normals,
      i.e. every ray at normal incidence, where Snell's law leaves the direction unchanged
      for every n1 / n2. Here: oblique rays (10-60 deg) onto a +z surface.
    * ``env_lightbox`` -- all probe directions pointed upward; ``floor`` only lights the
      lower hemisphere. Here: directions over the whole sphere.
    * ``print_layer_defect_map`` -- observed == expected, so there was no defect for
      ``tolerance_px`` to forgive. Here: grey printed lines shifted by 3 px.
    * ``photometric_stereo`` -- ``lit_thresh`` only acts with ``lit_only=True`` (default off,
      as documented). Here: lit_only on, Lambertian sphere with attached shadows + noise.
    * ``gs_render`` -- the probe's splats are smaller than 32 px, so the radius cap 64 (and
      its x0.5 / x2) never bit. Here: a cap of 3 px, which the splats exceed.
    * ``slope_to_curvature`` (2026-10-15, deflectometry) -- the pool's normals had no curvature,
      so ``spacing`` (1 / length) and ``sigma_px`` (smoothing) scaled / smoothed zero. Here: the
      normals of a bowl z = r^2 / 2R with a little noise.
    * ``deflectometry_render`` (2026-10-15) -- ``refractive_index`` only acts on the back-surface
      reflection of a cover glass, which is off by default (``back_thickness_mm=None``, as
      documented). Here: a 1 mm plate over a shallow dimple.
    * ``iterate_fixed_point`` / ``mc_sequential_mean`` / ``iv_richardson_lucy_until`` (2026-10-15,
      opsconverge) -- a stopping rule's tolerance and budget only show when the run ends right at
      them: on the default inputs the run converges long before ``max_iter`` and far below
      ``tol``, so x0.5 / x2 change nothing. Here the run is first made once to read where it
      stops, and the tolerance / budget are set so that it stops exactly there (Anderson on a
      12-point H-equation; pi with tol 0.05 and a 6,000-sample budget; RL with a PSF too wide
      for the data, which levels off outside the model's range, with max_iter = that iteration).
      No random numbers are drawn here (only the ops' own fixed seeds).
    * ``register_image`` (2026-10-23, opsaoi) -- ``ambiguity_ratio`` and ``residual_tolerance``
      only turn a measured quantity into a bool, so they show only when the quantity sits
      between the default and x0.5 / x2. On the pool's noise pair ``peak_ratio`` and
      ``residual`` were far from both. Here: an 8 px checkerboard (``peak_ratio`` 0.92, the
      period makes the answer non-unique) shifted by (3, 5) with a 0.3 ghost of a (1, 1)
      shift on top (``residual`` 0.31, a double exposure is not one translation).
    """
    def oblique(pool, rng):
        th = np.deg2rad(np.linspace(10.0, 60.0, 12))
        d = np.column_stack([np.sin(th), np.zeros_like(th), -np.cos(th)])
        return [d, np.tile([0.0, 0.0, 1.0], (12, 1))], {}

    def sphere_dirs(pool, rng):
        v = rng.standard_normal((64, 3))
        return [v / np.linalg.norm(v, axis=1, keepdims=True)], {}

    def layers(pool, rng):
        exp = np.zeros((32, 32))
        exp[8:10, 4:28] = 0.7                 # grey, so ``threshold`` (0.5) is exercised too
        exp[20:22, 4:28] = 0.7
        return [np.roll(exp, 3, axis=0), exp], {}

    def ps(pool, rng):
        yy, xx = np.mgrid[-1:1:24j, -1:1:24j]
        zz = np.sqrt(np.clip(1.0 - xx ** 2 - yy ** 2, 0.0, None))
        N = np.stack([xx, yy, zz], -1)
        L = np.array([[0.6, 0.0, 0.8], [-0.6, 0.0, 0.8], [0.0, 0.6, 0.8], [0.0, -0.6, 0.8], [0.0, 0.0, 1.0]])
        noise = np.random.default_rng(11).normal(0.0, 2e-3, (5, 24, 24))
        imgs = [np.clip(N @ l, 0.0, None) * 0.8 + noise[i] for i, l in enumerate(L)]
        return [imgs, L], {"lit_only": True, "lit_thresh": 0.02}

    def gs(pool, rng):
        b = _cf().OP_ARG_BUILDERS["gs_render"](pool, rng)
        if isinstance(b, list):
            return b, {"max_radius": 3}
        args, kw = b
        return list(args), dict(kw, max_radius=3)

    def bowl_normals(pool, rng):
        yy, xx = np.mgrid[-1:1:24j, -1:1:24j]
        p, q = xx / 2.0, yy / 2.0                     # z = r^2 / 4 -> slopes x/2, y/2
        p = p + np.random.default_rng(12).normal(0.0, 1e-2, p.shape)
        n = np.stack([-p, -q, np.ones_like(p)], -1)
        return [n / np.linalg.norm(n, axis=-1, keepdims=True)], {"sigma_px": 1.0}

    def plate(pool, rng):
        yy, xx = np.mgrid[-1:1:24j, -1:1:24j]
        h = -0.02 * np.exp(-(xx ** 2 + yy ** 2) / 0.1)
        return [h], {"back_thickness_mm": 1.0}

    def h_equation_map():
        n = 12
        mu = (np.arange(n) + 0.5) / n
        K = 0.45 * mu[:, None] / (mu[:, None] + mu[None, :]) / n
        return (lambda H: 1.0 / (1.0 - K @ H)), np.ones(n)

    def fixed_point(pool, rng):
        cv = __import__("converge")
        g, x0 = h_equation_map()
        hist = cv.iterate_fixed_point(g, x0, method="anderson", tol=1e-15, max_iter=60,
                                      on_fail="record")["residual_history"]
        j = next(i for i, r in enumerate(hist) if r < 1e-6)
        return [g, x0], {"method": "anderson", "tol": 1.5 * hist[j], "max_iter": j, "on_fail": "record"}

    def seq_mean(pool, rng):
        return [], {"sampler": "pi", "tol": 0.05, "batch": 512, "max_samples": 6000, "on_fail": "record"}

    def rl_until(pool, rng):
        ds = __import__("deconvstop")
        y = ds._example_counts()
        n_p = ds.iv_richardson_lucy_until(y, psf_sigma=2.5, keep_history=False)["n_iter"]
        return [y], {"psf_sigma": 2.5, "max_iter": n_p}

    def ghost_checker(pool, rng):
        yy, xx = np.mgrid[0:64, 0:64]
        cb = (((yy // 8) + (xx // 8)) % 2).astype(np.float64)
        mov = np.roll(cb, (3, 5), axis=(0, 1)) + 0.3 * np.roll(cb, (1, 1), axis=(0, 1))
        return [cb, mov], {}

    def short_arc(pool, rng):
        # A noisy 18 degree arc needs several LM evaluations.  The generic keypoint
        # cloud converges from Kasa's seed immediately, hiding max_iterations.
        t = np.deg2rad(np.linspace(-9.0, 9.0, 15))
        noise = np.random.default_rng(23).normal(0.0, 0.015, (len(t), 2))
        points = np.column_stack([20.0 + 12.0 * np.sin(t),
                                  -7.0 + 12.0 * np.cos(t)]) + noise
        return [points], {"max_iterations": 8}

    def lobed_outline(pool, rng):
        # 低次と高次を重ね、弧を欠かす / Mix low and high orders and leave an angular gap.
        theta = np.deg2rad(np.arange(24., 333., 2.))
        radius = 40.0 + 2.0 * np.cos(3 * theta) + 0.7 * np.sin(5 * theta)
        points = radius[:, None] * np.c_[np.sin(theta), np.cos(theta)]
        return [points], {"max_order": 7}

    def subpixel_pair(pool, rng):
        # Fourier shifting preserves texture and gives a genuine off-grid peak.
        from scipy.ndimage import fourier_shift
        base = np.random.default_rng(29).standard_normal((48, 56))
        moved = np.fft.ifftn(fourier_shift(np.fft.fftn(base), (1.37, -2.61))).real
        return [base, moved], {"window": None, "upsample_factor": 8}

    def xld_circles(pool, rng):
        # 2026-11-03: fit_circle_xld takes the 2-D registry's ``contour`` (XLD dict); no ledger op
        # declares that sort as output, so the pool never holds one ("no declared producer").
        # Two noisy circles (one full, one 90-degree arc) and a 2-point fragment that is skipped.
        t = np.linspace(0.0, 2 * np.pi, 80, endpoint=False)
        a = np.linspace(0.0, 0.5 * np.pi, 30)
        full = np.c_[40.0 + 15.0 * np.sin(t), 50.0 + 15.0 * np.cos(t)] + 0.05 * rng.standard_normal((80, 2))
        arc = np.c_[20.0 + 8.0 * np.sin(a), 20.0 + 8.0 * np.cos(a)] + 0.05 * rng.standard_normal((30, 2))
        return [{"shape": (96, 96), "cs": [full, arc, np.array([[1.0, 1.0], [2.0, 2.0]])]}], {}

    def segments(pool, rng):
        # 2026-12-27: (N, 4) line segments; the pool's matrix is a 3 x 3
        a = rng.uniform(0.0, 60.0, (12, 4))
        a[1] = a[0] + [5.0, 0.0, 5.0, 0.5]
        return [a], {}

    def select_segments(pool, rng):
        return [segments(pool, rng)[0][0], "length > 20 and not outlier(length, 5)"], {}

    def measured_contours(pool, rng):
        # one circle whose ends are 0.01 px apart: close_gap only matters for such a contour
        c = xld_circles(pool, rng)[0][0]
        t = np.linspace(0.0, 2 * np.pi - 0.001, 60)
        c["cs"].append(np.c_[30.0 + 10.0 * np.sin(t), 30.0 + 10.0 * np.cos(t)])
        return [c], {}

    def select_contours(pool, rng):
        return [measured_contours(pool, rng)[0][0], "length > 5 and closed"], {}

    def feature_table(pool, rng):
        return [{"area": rng.uniform(50, 500, 30), "circularity": rng.uniform(0.3, 1.0, 30)},
                "area > 200 and circularity > 0.8"], {}

    def value_cloud(pool, rng):
        # 2026-12-27: two groups of different density with values, and strays around them
        n = 120
        p = np.vstack([rng.random((n, 3)) * [1.0, 1.0, 0.05], rng.random((40, 3)) * [0.4, 0.4, 1.5] + 3.0,
                       rng.uniform(-3.0, 8.0, (8, 3))])
        nrm = rng.normal(size=(len(p), 3))
        return {"points": p, "normals": nrm / np.linalg.norm(nrm, axis=1)[:, None], "colors": rng.random((len(p), 3)),
                "attributes": {"label": np.repeat([1, 2, 3], [n, 40, 8]), "intensity": rng.random(len(p))}}

    def bare_cloud(pool, rng):                     # without normals, so that slope_deg uses k
        return {"points": value_cloud(pool, rng)["points"]}

    def measure_cloud(pool, rng):
        return [bare_cloud(pool, rng), ["slope_deg", "neighbor_distance", "neighbors"]], {"radius": 0.3}

    def select_cloud(pool, rng):
        return [bare_cloud(pool, rng), "slope_deg < 45 and neighbors >= 2 and curvature < 0.2"], {"radius": 0.3}

    def stray_cloud(pool, rng):
        return [value_cloud(pool, rng), 4.0], {}

    def cloud_groups(pool, rng):
        return [value_cloud(pool, rng), "points > 20"], {}

    def gaussians(pool, rng):
        # 2026-12-27: Gaussians with needles, faint, large and lonely ones, so that every limit has something to judge
        n = 150
        size = np.sort(rng.uniform(0.01, 0.05, (n, 3)), axis=1)
        p = rng.random((n, 3))
        size[:12] = np.outer(np.geomspace(0.1, 2.0, 12), [0.01, 0.02, 1.0])
        p[12:24] = 1.0 + np.outer(np.geomspace(0.5, 9.0, 12), [1.0, 1.0, 1.0])
        size[24:28] = np.outer([0.2, 0.35, 0.6, 1.0], [0.8, 0.9, 1.0])          # haze above, not a needle
        p[24:28, 2] = 1.8
        q = rng.normal(size=(n, 4))
        return [{"xyz": p, "scale": size, "rot": q / np.linalg.norm(q, axis=1)[:, None], "rgb": rng.random((n, 3)),
                 "opacity": np.r_[np.ones(40), np.geomspace(1e-3, 1.0, n - 40)[rng.permutation(n - 40)]]}], {}

    def measure_gaussians(pool, rng):
        return [gaussians(pool, rng)[0][0], ["gap", "slope_deg", "group_size"]], {"radius": 0.2}

    def select_gaussians(pool, rng):
        return [gaussians(pool, rng)[0][0], "gap > 1 and slope_deg < 60 and neighbors > 2"], {"radius": 0.2}

    def noisy_camera(pool, rng):                   # clicks about 2 px beside, so that tol_px decides
        import chain_fuzz
        import opscamview
        a, kw = chain_fuzz._CAMVIEW_ENTRIES["camera_convention_find"](pool, rng)
        assert "camera_convention_find" in opscamview.NAMES
        return [*a[:3], np.asarray(a[3]) + [2.0, 0.0]], dict(kw)

    def lit_view(pool, rng):                       # without light the ambient share has nothing to do
        import chain_fuzz
        a, kw = chain_fuzz._CAMVIEW_ENTRIES["view_render"](pool, rng)
        return list(a), {**kw, "light": (0.3, 0.4, 1.0)}

    def round_shape(pool, rng):                    # n is the number of parts of a circle; a box has none
        return [{"cylinder": {"center": (0, 0, 0), "axis": (0, 0, 1), "radius": 1.0, "height": 2.0}}], {}

    def parts_table(pool, rng, n=60):
        # 2026-12-27: three kinds of parts with an angle, so that scale, weights, periods and seed all have something to do
        kind = np.arange(n) % 3
        return {"area": np.array([100.0, 300.0, 320.0])[kind] + rng.normal(0, 40, n),
                "circularity": np.array([0.9, 0.5, 0.8])[kind] + rng.normal(0, 0.1, n)}

    def grouped(**kw):
        return lambda pool, rng: ([parts_table(pool, rng)], kw)

    def assigned(pool, rng):
        import grouping
        t = parts_table(pool, rng)
        return [grouping.group_kmeans(t, 3), {k: 1.5 * v for k, v in t.items()}], {}

    def painted(pool, rng):
        return [np.repeat(np.repeat(np.arange(12).reshape(3, 4), 5, 0), 5, 1), 1 + np.arange(11) % 3], {}

    def shades(pool, rng):
        # colours without groups: different starts end in different answers
        return [rng.random((24, 30, 3))], {"k": 9}

    def crowded(pool, rng):
        return [np.random.default_rng(11).random((400, 3))], {"k": 6}

    def bracket_scene(pool, rng):
        # 2026-11-03: find_surface_pose's angle_bins / k_normals only show when the answer is not
        # exact anyway: on a scene that is the model itself every setting returns the same pose.
        # Here the scene is resampled independently on the part's surfaces, with noise, so the
        # vote resolution and the normal neighbourhood move the refined pose.
        g = np.linspace(0.0, 1.0, 7)
        base = np.array([[x * 3.0, y * 2.0, 0.0] for x in g for y in g])
        wall = np.array([[0.0, y * 2.0, z * 1.5] for y in g for z in g[1:]])
        th = np.linspace(0.0, 2 * np.pi, 16, endpoint=False)
        boss = np.array([[2.2 + 0.35 * np.cos(q), 0.6 + 0.35 * np.sin(q), z] for q in th for z in (0.3, 0.6, 0.9)])
        model = np.vstack([base, wall, boss])
        n = 300
        sb = np.c_[rng.uniform(0, 3, 180), rng.uniform(0, 2, 180), np.zeros(180)]
        sw = np.c_[np.zeros(90), rng.uniform(0, 2, 90), rng.uniform(0, 1.5, 90)]
        q = rng.uniform(0, 2 * np.pi, n - 270)
        sc = np.c_[2.2 + 0.35 * np.cos(q), 0.6 + 0.35 * np.sin(q), rng.uniform(0.3, 0.9, n - 270)]
        c, s_ = np.cos(0.6), np.sin(0.6)
        R = np.array([[c, -s_, 0.0], [s_, c, 0.0], [0.0, 0.0, 1.0]])
        scene = np.vstack([sb, sw, sc]) @ R.T + np.array([0.4, -0.2, 0.1]) + 0.01 * rng.standard_normal((n, 3))
        return [model, scene], {}

    def metrology_edge(pool, rng):
        # 窓半幅とコントラストの境界に弱い縁。 / A weak edge near the search and contrast limits.
        import metrology

        model = metrology.create_metrology_model()
        metrology.add_metrology_object_line_measure(model, 24, 8, 24, 39, n=12)
        row = np.indices((48, 48), dtype=float)[0]
        image = 0.075 * np.clip(28.2 - row, 0, 1)
        # 許す不確かさは実測の少し上。半分にすると寸法が決まらない。 / Limits just above the measured uncertainty.
        found = metrology.apply_metrology_model_select(model, image)[0]["standard_uncertainty"]
        return [model, image], {"max_uncertainty_px": 1.4 * found["row1"],
                                "max_uncertainty_rad": 1.4 * found["angle_rad"]}

    def bent_plates(pool, rng):
        # 強く曲げた板と、端の隠れた板。傾き・説明率・件数の上限がどれも答えに効く。
        # A strongly bent plate and a partly hidden one, so the slope, coverage and count limits all matter.
        import shapematch

        def plate(bend, col, hidden, cols):
            y, x = np.mgrid[:120, :cols].astype(float)
            y = y - 60 - bend * ((x - col) / 35) ** 2
            body = np.clip(18.5 - np.abs(y), 0, 1) * np.clip(35.5 - np.abs(x - col), 0, 1)
            body = body * np.clip(np.hypot(y, x - col - 15) - 6.5, 0, 1)
            body[:, col + 35 - hidden:] = 0
            return body
        model = shapematch.create_shape_model(0.2 + 0.6 * plate(0, 70, -10, 140)[32:89, 25:116])
        return [model, 0.2 + 0.6 * (plate(4, 60, -10, 260) + plate(1, 180, 22, 260))], {
            "max_matches": 2, "min_score": 0.4, "min_explained": 0.35}

    return {"refract_rays": oblique, "env_lightbox": sphere_dirs, "find_deformable_shape_model": bent_plates,
            "print_layer_defect_map": layers, "photometric_stereo": ps, "gs_render": gs,
            "slope_to_curvature": bowl_normals, "deflectometry_render": plate,
            "iterate_fixed_point": fixed_point, "mc_sequential_mean": seq_mean,
            "iv_richardson_lucy_until": rl_until, "register_image": ghost_checker,
            "fit_circle_geometric": short_arc, "apply_metrology_model_select": metrology_edge,
            "roundness_profile": lobed_outline,
            "phase_correlation_shift": subpixel_pair,
            "contour_features": measured_contours, "contour_select": select_contours, "line_features": segments,
            "gs_features": measure_gaussians, "gs_select": select_gaussians, "gs_remove_floaters": gaussians,
            "cloud_features": measure_cloud, "cloud_select": select_cloud,
            "cloud_remove_outliers": stray_cloud, "cloud_select_groups": cloud_groups,
            "line_select": select_segments, "line_parallel_pairs": segments, "select_rows": feature_table,
            "group_kmeans": grouped(k=5), "group_mixture": crowded, "group_count": grouped(),
            "group_density": grouped(radius=0.15, min_rows=4), "group_assign": assigned, "group_labelimage": painted,
            "group_pixels": shades, "camera_convention_find": noisy_camera, "view_render": lit_view,
            "mesh_from_shape": round_shape,
            "fit_circle_xld": xld_circles, "find_surface_pose": bracket_scene}


def _arm_builders():
    """armkin / armpath (2026-12-27): inputs on which the thresholds of the arm ops can show themselves.

    The reason was the probe pose, not the ops: a comfortable pose of a UR5e, solved by the first start in a few steps, far
    from any singular position and slow enough for every joint.

    * ``arm_ik`` -- ``singular_tol`` only says how near to a singular position still counts. Here: the wrist 0.0015 rad from
      straight, between the tolerance (0.001) and its double.
    * ``arm_ik_numeric`` -- three poses of which one needs more than 4 starts and one more than 10 steps, tolerances of 1 mm
      and 1 mrad that end the iteration early enough to be seen, and a ``singular_tol`` just below the smallest singular
      value of the answers.
    * ``arm_path`` -- ``max_jump_rad`` and ``near_singular`` just above the largest step and the smallest singular value of the
      path, and a tip speed only a little above the pace the joints (``speed_scale``) allow. The pen is held at an angle:
      along the last axis every one of the ``rolls`` is equally good.
    """
    def arm_(**kw):
        import armkin as AK
        return AK, AK.arm_with_tool(AK.arm_preset("ur5e"), 0.15, **kw)

    def wrist(pool, rng):
        AK, arm = arm_()
        return [arm, AK.arm_fk(arm, [0.3, -1.2, 1.5, -0.8, 1.5e-3, 0.2])["tip"]], {"singular_tol": 1e-3}

    def hard_poses(pool, rng):
        AK, arm = arm_()
        tip = AK.arm_fk(arm, np.random.default_rng(24).uniform(-2.5, 2.5, (3, 6)))["tip"]
        kw = {"starts": 8, "iterations": 20, "pos_tol_m": 1e-3, "ang_tol_rad": 1e-3}
        return [arm, tip], dict(kw, singular_tol=0.7 * float(AK.arm_ik_numeric(arm, tip, **kw)["smallest"].min()))

    def tight_path(pool, rng):
        import armpath as AP
        _AK, arm = arm_(direction=(0.5, 0.0, 1.0))
        sheet = np.array([[0, 1, 0, 0.5], [-1, 0, 0, 0.1], [0, 0, 1, 0.1], [0, 0, 0, 1.0]])
        w = AP.arm_writing_path([np.array([[0.0, 0.0], [0.02, 0.01]])], sheet, step_m=0.005)
        r = AP.arm_path(arm, w["points_m"], w["direction"], rolls=4, tip_speed_m_s=100.0, speed_scale=0.5)
        pace = np.linalg.norm(np.diff(w["points_m"], axis=0), axis=1) / np.diff(r["time_s"])
        return [arm, w["points_m"], w["direction"]], {
            "rolls": 4, "tip_speed_m_s": 1.2 * float(pace.max()), "speed_scale": 0.5,
            "near_singular": 1.5 * float(r["smallest"].min()),
            "max_jump_rad": 1.5 * float(np.abs(np.diff(r["q_rad"], axis=0)).max())}

    def near_start(pool, rng):
        # 始点の姿勢は目標から許容差の 7 割だけ外れ、費用は最小より大きい。許容差か費用差を半分にすると選ばれない。
        # The start misses the target by 0.7 of each tolerance and costs more than the best posture. Half of a
        # tolerance or of the slack therefore drops it.
        import jointeffort as JE
        AK, arm = arm_()
        q = np.array([0.4, -1.1, 1.3, -0.7, 1.1, 0.3])
        target = AK.arm_fk(arm, q)["tip"]
        c, s = np.cos(7e-4), np.sin(7e-4)
        target[:3, :3] = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]]) @ target[:3, :3]
        target[0, 3] += 7e-4
        load = [np.array([3.7, 8.4, 2.3, 1.2, 1.2, 0.2]), np.full((6, 3), 0.05)]
        kw = {"start_rad": q, "pos_tol_m": 1e-3, "ang_tol_rad": 1e-3}
        r = JE.least_effort_pose(arm, target, *load, **kw)
        start = min(r["candidates"], key=lambda row: row["motion_rad"])
        return [arm, target, *load], dict(kw, near_cost_slack=1.4 * (start["cost"] - r["best_cost"]))

    def last_iteration(pool, rng):
        # 収束に要る回数ちょうど。 / Exactly as many iterations as the solution needs.
        import roughcontact as RC
        args, kw = _cf()._b_rough_contact(pool, rng)
        return list(args), dict(kw, max_iter=int(RC.rough_contact(*args, **kw)["iterations"]))

    return {"arm_ik": wrist, "arm_ik_numeric": hard_poses, "arm_path": tight_path,
            "least_effort_pose": near_start, "rough_contact": last_iteration}


def _liquid_builders():
    """dropshape / liquidvessel / shallowwater (2026-12-27): inputs on which every knob can show itself (all of them work).

    * ``drop_shape_fit`` -- the fit ends after about 7 steps, so ``max_iterations`` shows only from a small number.
    * ``drop_contact_angles`` -- ``order`` belongs to ``method="polynomial"``, on a drop that is no circle.
    * ``slosh_modes`` -- ``m`` belongs to the cylinder.
    * ``tank_drain`` -- a vessel with straight walls is a closed form; ``n_steps`` belongs to the others (a cone).
    * ``shallow_water_2d`` -- ``dry_m`` shows only where water runs over dry ground.
    """
    def drop(rng):
        import dropshape
        r = dropshape.drop_profile(20.0, 110.0)
        x, up = r["x_mm"] / 0.01, r["z_mm"] / 0.01
        p = np.vstack([np.column_stack([400.0 - up, 300.0 + s * x]) for s in (1, -1)])[::20]
        p = p + rng.normal(0.0, 0.2, p.shape)
        return p[p[:, 0] < 399.5]

    def cone(h):
        return np.pi * (0.02 + 0.5 * np.asarray(h)) ** 2

    def spill(pool, rng):
        h = np.zeros((12, 24))
        h[:, :6] = 0.1
        return [h, 0.05, 0.3], {"dry_m": 1e-3, "n_frames": 2}

    return {"shallow_water_2d": spill,
            "drop_shape_fit": lambda pool, rng: ([drop(rng), 400.0, 0.01], {"max_iterations": 2}),
            "drop_contact_angles": lambda pool, rng: ([drop(rng), 400.0], {"method": "polynomial"}),
            "slosh_modes": lambda pool, rng: ([0.1], {"radius_m": 0.15}),
            "tank_drain": lambda pool, rng: ([np.linspace(0.0, 30.0, 16), 0.3, 1e-4, cone], {"n_steps": 4})}


def _calib_builders():
    """opscalib (2026-10-23): inputs the pool cannot make.

    * ``contour_to_world_plane_xld`` -- no ledger op declares ``contour`` as its output, so the
      sort never enters the pool. Here: two rows of the projected calibration plate as an XLD
      dict, with the plane homography of the same pose (``chain_fuzz._b_calib_contour``).
    * ``find_marks_and_pose`` -- on the binary simulated plate ``thresh`` (0.5 -> 0.25 / 1.0)
      cannot move a centroid: every mark pixel is 0 or 1. Here: the same plate blurred once
      and lit by a 0.7 -> 1.0 ramp across the columns, so each mark is grey and lopsided and
      the threshold decides which pixels count (pose moves by ~0.1 mm; 49 marks either way).
    """
    def grey_plate(pool, rng):
        (img, K, board), _kw = _cf()._b_calib_marks_pose(pool, rng)
        a = (np.roll(img, 1, 0) + 2.0 * img + np.roll(img, -1, 0)) / 4.0
        a = (np.roll(a, 1, 1) + 2.0 * a + np.roll(a, -1, 1)) / 4.0
        return [a * np.linspace(0.7, 1.0, a.shape[1])[None, :], K, board], {}

    return {"contour_to_world_plane_xld": lambda pool, rng: _cf()._b_calib_contour(pool, rng),
            "find_marks_and_pose": grey_plate}


def _matchreg_builders():
    """opsmatchreg (2026-11-03): inputs the pool cannot make, kept small for the probe's time.

    * The ``table`` ops take tables with a ``kind`` marker (``features`` / ``feature_matches`` /
      ``registration``) and refuse any other table, so the pool's generic table would only be a
      typed refusal. Here: the real upstream outputs on a 96 px synthetic scene and its copy
      rotated 90 degrees (an exact pixel permutation, so the matches are genuine).
    * ``ransac_fundamental`` needs pairs that obey an epipolar geometry: projections of a
      non-planar point cloud into two cameras (8 degree yaw), with 20 % outliers.
    * ``register_*`` take a 64 px scene and its copy cut 2 px / 1 px off (a known translation);
      ``register_accuracy_map`` a smooth invertible field; the Fullseye-only layer ops get
      two conditions / two offsets so a probe call stays under a second or two.
    * Knobs (dead-knob gate): caps are set where they bind (``max_features`` 80 of 85 points -- x2 on ``contrast_threshold`` leaves 43, x0.5 on ``edge_threshold`` 74,
      ``n_features`` 30, ``max_iters`` 40 / 30 below the adaptive count of a noisy pair with
      outliers, ``max_iter`` 5 / 2, ``n_iter`` = 3 past the iteration where ECC stops); ``confidence``
      0.999 sits where x0.5 drops the adaptive count under ``max_iters``; ``eps`` is read from
      the run itself (1.1 x the rho change at the stopping iteration, so x0.5 runs one more);
      ``ratio`` 0.7 on a 30-degree + noise pair, where the ratio values spread across 0.35-0.7.
    """
    def scene(n=96, seed=3):
        import featmatch
        return featmatch.synthetic_scene((n, n), seed=seed)

    def hard_pair():
        import featmatch
        a = scene()
        H = featmatch.condition_homography(a.shape, rotate_deg=30.0, scale=0.85)
        b, _ = featmatch.warp_homography(a, H)
        b = np.clip(b + np.random.default_rng(37).normal(0, 0.04, b.shape), 0, 1)
        return a, b

    def feats(pool, rng):
        import featmatch
        a, b = hard_pair()
        return [featmatch.features_sift(a), featmatch.features_sift(b)], {"ratio": 0.7}

    def noisy_matches():
        import featmatch
        a, b = hard_pair()
        return featmatch.features_match(featmatch.features_sift(a), featmatch.features_sift(b), ratio=0.95,
                                        mutual=False)

    def matches():
        import featmatch
        a = scene()
        return featmatch.features_match(featmatch.features_sift(a), featmatch.features_sift(np.rot90(a).copy()))

    def epipolar(pool, rng):
        r = np.random.default_rng(31)
        K = np.array([[300.0, 0, 120], [0, 300.0, 90], [0, 0, 1]])
        th = np.radians(8.0)
        R = np.array([[np.cos(th), 0, np.sin(th)], [0, 1, 0], [-np.sin(th), 0, np.cos(th)]])
        X = np.c_[r.uniform(-2, 2, 120), r.uniform(-1.5, 1.5, 120), r.uniform(4, 9, 120)]
        x1 = (K @ X.T).T
        x2 = (K @ ((R @ X.T).T + [-1.0, 0.1, 0.05]).T).T
        x1, x2 = x1[:, :2] / x1[:, 2:], x2[:, :2] / x2[:, 2:] + r.normal(0, 0.2, (120, 2))
        bad = r.random(120) < 0.2
        x2[bad] = r.uniform(0, 240, (int(bad.sum()), 2))
        n = len(x1)
        return [{"kind": "feature_matches", "pts1": x1, "pts2": x2, "idx": np.c_[np.arange(n), np.arange(n)],
                 "distance": np.zeros(n), "ratio_value": np.zeros(n), "metric": "l2", "n1": n, "n2": n,
                 "image_shape1": (180, 240), "image_shape2": (180, 240)}], {"max_iters": 30}

    def pair(pool, rng):
        big = scene(80, 1)
        return [big[8:72, 8:72].copy(), big[9:73, 6:70].copy()], {}

    def ecc_at_stop(pool, rng):
        import intensityreg
        (f, m), _ = pair(pool, rng)
        h = intensityreg.register_ecc(f, m, motion="affine", eps=1e-12, n_iter=60)["history"]
        d = np.abs(np.diff(h))
        j = int(np.argmax(d < d[0] * 1e-2)) if (d < d[0] * 1e-2).any() else len(d) - 1
        j = max(j, 2)
        return [f, m], {"motion": "affine", "eps": float(1.1 * d[j]), "n_iter": j + 4}

    def reg_result(pool, rng):
        import intensityreg
        (f, m), _ = pair(pool, rng)
        return [intensityreg.register_ecc(f, m, motion="translation")], {}

    def acc_map(pool, rng):
        import intensityreg
        f = scene(64, 2)
        return [f, intensityreg.smooth_test_field(f.shape, amplitude=1.5, wavelength=40, seed=0)], {}

    return {"features_match": feats,
            "ransac_homography": lambda pool, rng: ([noisy_matches()], {"max_iters": 40}),
            "ransac_fundamental": epipolar,
            "features_sift": lambda pool, rng: ([scene()], {"max_features": 80}),
            "features_orb": lambda pool, rng: ([scene()], {"n_features": 30}),
            "features_accuracy_table": lambda pool, rng: ([scene(64)], {"conditions": ["identity", "blur_2"]}),
            "register_ecc": ecc_at_stop,
            "register_mi": lambda pool, rng: (pair(pool, rng)[0], {"levels": 1, "max_iter": 2}),
            "register_ffd": lambda pool, rng: (pair(pool, rng)[0], {"max_iter": 5}),
            "registration_to_flow2d": reg_result,
            "register_accuracy_map": acc_map,
            "register_capture_range": lambda pool, rng: (
                [scene(64, 2)], {"offsets_px": (1, 4), "n_directions": 2})}


def _fileio_builders():
    """Valid in-memory payloads for the format ledger (never caller paths)."""
    import fileio

    points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0],
                       [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    faces = np.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [2, 0, 3]], dtype=np.int64)
    mesh = (points, faces)
    ply_table = {"vertices": points, "faces": faces,
                 "attributes": {"quality": np.linspace(0.0, 1.0, len(points))}}
    csv_table = {"x": np.arange(4.0), "value": np.linspace(0.0, 1.0, 4)}
    units = {"x": "mm", "value": "1"}
    meta = {"source": "ledger contract probe",
            "generated_at": "2026-10-31T00:00:00+00:00",
            "coordinate_meaning": "x is the probe coordinate"}
    e57_table = {"points": points, "intensity": np.linspace(0.1, 0.9, len(points)),
                 "colors": np.tile([128, 64, 255], (len(points), 1)),
                 "pose": {"rotation": [1, 0, 0, 0], "translation": [1, 2, 3]}}
    fits_image = np.arange(20, dtype=np.float32).reshape(4, 5)
    fits_header = {"CTYPE1": "RA---TAN", "CTYPE2": "DEC--TAN", "CUNIT1": "deg",
                   "CUNIT2": "deg"}
    mrc_volume = np.arange(24, dtype=np.float32).reshape(2, 3, 4)
    mrc_meta = {"voxel_size": [1, 1, 2], "voxel_unit": "angstrom",
                "origin": [0, 0, 0], "origin_unit": "angstrom"}
    nrrd_meta = {"space_directions": np.diag([1.0, 1.0, 2.0]),
                 "space_unit": "mm", "space_origin": [0, 0, 0]}
    nifti_meta = {"affine": np.diag([1.0, 1.0, 2.0, 1.0]), "spatial_unit": "mm"}
    ome_stack = np.arange(48, dtype=np.uint16).reshape(2, 2, 3, 4)
    ome_meta = {"axes": "CZYX", "physical_size_x": 1, "physical_size_x_unit": "um",
                "physical_size_y": 1, "physical_size_y_unit": "um",
                "physical_size_z": 2, "physical_size_z_unit": "um",
                "channel_names": ["A", "B"]}

    def csv_payload():
        return fileio.table_write_csv(csv_table, units=units, meta=meta)

    def archive_payload():
        return fileio.archive_create({"probe.txt": b"fullseye archive probe\n"}, "zip")

    class FreshArchiveDestination:
        """A fresh path for each deep-copied contract call.

        ``archive_extract`` correctly refuses a non-empty destination.  The
        contract probe calls every op twice, so each copied argument must point
        at a different missing path while preserving the same relative-name
        result. 契約検査の各呼び出しを、別々の未作成出力先へ隔離する。
        """

        def __deepcopy__(self, memo):
            return type(self)()

        def __fspath__(self):
            return os.path.join(tempfile.mkdtemp(prefix="fullseye-ledger-archive-"), "out")

    return {
        "archive_probe": lambda pool, rng: ([archive_payload()], {}),
        "archive_list": lambda pool, rng: ([archive_payload()], {}),
        "archive_extract": lambda pool, rng: ([archive_payload(), FreshArchiveDestination()], {}),
        "archive_create": lambda pool, rng: ([{"probe.txt": b"fullseye archive probe\n"}, "zip"], {}),
        "table_write_csv": lambda pool, rng: ([csv_table], {"units": units, "meta": meta}),
        "table_read_csv": lambda pool, rng: ([csv_payload()], {}),
        "mesh_write_ply": lambda pool, rng: ([ply_table], {"binary": False}),
        "mesh_read_ply": lambda pool, rng: ([fileio.mesh_write_ply(ply_table, binary=False)], {}),
        "mesh_write_stl": lambda pool, rng: ([mesh], {"binary": False}),
        "mesh_read_stl": lambda pool, rng: ([fileio.mesh_write_stl(mesh, binary=False)], {}),
        "mesh_write_obj": lambda pool, rng: ([mesh], {}),
        "mesh_read_obj": lambda pool, rng: ([fileio.mesh_write_obj(mesh)], {}),
        "mesh_write_off": lambda pool, rng: ([mesh], {}),
        "mesh_read_off": lambda pool, rng: ([fileio.mesh_write_off(mesh)], {}),
        "points_write_xyz": lambda pool, rng: ([points], {}),
        "points_read_xyz": lambda pool, rng: ([fileio.points_write_xyz(points)], {}),
        "e57_write": lambda pool, rng: ([e57_table], {}),
        "e57_read": lambda pool, rng: ([fileio.e57_write(e57_table)], {}),
        "astro_fits_write": lambda pool, rng: ([fits_image], {"header": fits_header}),
        "astro_fits_read": lambda pool, rng: ([fileio.astro_fits_write(fits_image, header=fits_header)], {}),
        "em_mrc_write": lambda pool, rng: ([mrc_volume], {"meta": mrc_meta}),
        "em_mrc_read": lambda pool, rng: ([fileio.em_mrc_write(mrc_volume, meta=mrc_meta)], {}),
        "nrrd_write": lambda pool, rng: ([mrc_volume], {"meta": nrrd_meta, "encoding": "raw"}),
        "nrrd_read": lambda pool, rng: ([fileio.nrrd_write(mrc_volume, meta=nrrd_meta, encoding="raw")], {}),
        "nifti_write": lambda pool, rng: ([mrc_volume], {"meta": nifti_meta, "compressed": False}),
        "nifti_read": lambda pool, rng: ([fileio.nifti_write(mrc_volume, meta=nifti_meta, compressed=False)], {}),
        "ome_tiff_write": lambda pool, rng: ([ome_stack], {"meta": ome_meta}),
        "ome_tiff_read": lambda pool, rng: ([fileio.ome_tiff_write(ome_stack, meta=ome_meta)], {}),
    }


def _symbol_builders():
    """opssymbol (2026-11-03): symbols the random pool cannot make.

    Every reader / grader needs an image that actually holds a symbol, every decoder a
    valid module grid, every encoder its text; a random image or table is refused
    fail-closed (correctly), which the probe would count as a contract violation of an
    op it never really ran. Inputs here are rendered from known strings (the truth).
    ``capture_degrade`` gets a symbol image with ``illum_slope`` / ``motion_px`` set, so its
    angle knobs (which only act when the slope / motion is non-zero) are live.
    """
    import barcode1d
    import dmsym
    import ocrclassic
    import qrsym
    import symbolpod
    import symrender

    ean = barcode1d.encode_barcode1d("490123456789", "ean13")
    qr = qrsym.qr_encode("FULLSEYE-1103")
    dm = dmsym.dm_encode("LOT2026-1103")
    ean_img = symrender.render_symbol(ean, 3.0, rotate_deg=12.0)
    qr_img = symrender.render_symbol(qr, 4.0, rotate_deg=20.0)
    dm_img = symrender.render_symbol(dm, 5.0, rotate_deg=20.0)
    prof = symrender.render_symbol(ean, 3.0)[30]
    cache = {}

    def model():
        if "m" not in cache:
            cache["m"] = ocrclassic.ocr_train("dot5x7", char_height_px=(20, 26))
        return cache["m"]

    def line():
        return ocrclassic.ocr_render_text("LOT42", char_height_px=24)["image"]

    trials = symbolpod.symbol_read_trials(ean, "defocus_px", [1.0, 7.0, 12.0], trials=2,
                                          module_px=3.0, seed=0)
    return {
        "encode_barcode1d": lambda pool, rng: (["490123456789", "ean13"], {}),
        "ean_check_digit": lambda pool, rng: (["490123456789"], {}),
        "decode_barcode_profile": lambda pool, rng: ([prof], {}),
        "read_barcode1d": lambda pool, rng: ([ean_img], {}),
        "grade_barcode1d": lambda pool, rng: ([ean_img], {}),
        "qr_encode": lambda pool, rng: (["FULLSEYE-1103"], {}),
        "qr_decode_modules": lambda pool, rng: ([qr["modules"]], {}),
        "qr_locate": lambda pool, rng: ([qr_img], {}),
        "qr_sample": lambda pool, rng: ([qr_img], {}),
        "qr_read": lambda pool, rng: ([qr_img], {}),
        "dm_encode": lambda pool, rng: (["LOT2026-1103"], {}),
        "dm_decode_modules": lambda pool, rng: ([dm["modules"]], {}),
        "dm_locate": lambda pool, rng: ([dm_img], {}),
        "dm_sample": lambda pool, rng: ([dm_img], {}),
        "dm_read": lambda pool, rng: ([dm_img], {}),
        "grade_datacode2d": lambda pool, rng: ([dm_img], {}),
        "render_symbol": lambda pool, rng: ([dm], {"rotate_deg": 15.0, "tilt_deg": 20.0}),
        "capture_degrade": lambda pool, rng: ([dm_img], {"illum_slope": 0.4, "motion_px": 3.0,
                                                         "full_well_e": 20000.0}),
        "symbol_read_trials": lambda pool, rng: ([ean, "defocus_px", [1.0, 7.0, 12.0]],
                                                 {"trials": 2, "module_px": 3.0}),
        "symbol_read_pod": lambda pool, rng: ([trials], {}),
        "ocr_render_text": lambda pool, rng: (["LOT42"], {}),
        "ocr_score": lambda pool, rng: (["LOT4?", "LOT42"], {}),
        "ocr_classify": lambda pool, rng: ([ocrclassic.ocr_features(line()[20:50, 20:40])[None, :],
                                            model()], {}),
        "ocr_read_line": lambda pool, rng: ([line(), model()], {}),
        "ocr_read_trials": lambda pool, rng: (["LOT42", "defocus_px", [1.0, 9.0, 14.0]],
                                              {"model": model(), "trials": 2}),
    }


def _grains():
    """Four rectangles that no single one of width and height tells apart (1 and 2 against 3 and 4)."""
    m = np.zeros((40, 40), np.int32)
    for k, (h, w) in enumerate(((5, 5), (6, 6), (3, 9), (9, 3)), 1):
        m[10 * k - 9:10 * k - 9 + h, 5 * k:5 * k + w] = k
    return m


def _spots(diagonal=False):
    """Single pixels around (4, 4): half and double of a coordinate, and a small tolerance, each meet another one."""
    m = np.zeros((10, 10), bool)
    m[4, 2] = m[2, 4] = m[5, 5 if diagonal else 4] = True
    m[4, 4] = diagonal
    return m


def probe_builders():
    """Every probe-local builder (name -> builder)."""
    out = dict(_optics_builders())
    out.update(_calib_builders())
    out.update(_array_builders())
    out.update(_batch2_builders())
    out.update(_knob_builders())
    out.update(_arm_builders())
    out.update(_liquid_builders())
    out.update(_fileio_builders())
    out.update(_type_connectivity_builders())
    out.update(_matchreg_builders())
    out.update(_symbol_builders())
    out.update(_bop_builders())
    return out


def _bop_builders():
    """Build valid BOP pose inputs. / BOP 姿勢 op に正しい合成入力を作る。"""
    import ppf

    grid = np.linspace(0.0, 1.0, 6)
    base = np.array([(3.0 * x, 2.0 * y, 0.15 * x * y)
                     for x in grid for y in grid])
    wall = np.array([(0.2 * x, 2.0 * y, 1.3 * z)
                     for x in (0.0, 1.0) for y in grid for z in grid[1:]])
    points = np.vstack((base, wall))
    # ``k_normals`` is read only when scene normals are estimated.  Use the
    # same oriented estimator for descriptor and scene; the base plus wall is
    # non-coplanar, so k=8 and k=32 make observably different hypotheses.
    # ``k_normals`` は場面法線を推定するときだけ読む。曲面と壁を合わせた点群で
    # 記述子側・場面側とも同じ推定器を使い、k=8 と k=32 の仮説を実測で分ける。
    descriptor = ppf.ppf_model(points, angle_bins=24)
    scene = points + np.array([0.3, -0.2, 1.4])
    first = ppf.PoseHypothesis(np.eye(3), np.zeros(3), 9, 0.9, 0.9, 0.1)
    # The hook sweeps the 0.1 default to 0.05 and 0.2.  Put this duplicate
    # 0.125 units away so only the latter suppresses it.
    # hook は既定 0.1 を 0.05 / 0.2 に振る。重複候補を 0.125 離し、後者だけで抑制する。
    second = ppf.PoseHypothesis(np.eye(3), np.array([0.125, 0.0, 0.0]),
                                8, 0.8, 0.8, 0.2)
    return {
        "ppf_pose_hypotheses": lambda pool, rng: (
            [descriptor, scene], {"top_n": 1, "ref_fraction": 0.5,
                                  "refine": False, "seed": 3}),
        "pose_nms_symmetry": lambda pool, rng: (
            [[first, second], points, [np.eye(4)]],
            {"distance_threshold": 0.1, "top_n": 2}),
    }


def _type_connectivity_builders():
    """Meaningful inputs for the reprconv ops that close type gaps (2026-11-03).

    ``match`` is a 2-D registry sort with no ledger producer, so the probe pool has no value of
    it; the table selectors need a table that really has the named field; the synapse table
    needs whole-number ids (the op refuses a point cloud read as synapses, by design).
    """
    import ops as _ops

    reg = np.zeros((20, 20))
    reg[5:9, 2:12] = 1.0
    table = {"gx": np.arange(12.0).reshape(3, 4), "series": np.linspace(0.0, 1.0, 8),
             "width": 3.5}
    return {
        "match_component": lambda pool, rng: ([_ops.RT["area_center"](reg, 0.5, 0.5)], {"index": 0}),
        "synapse_table_from_table": lambda pool, rng: (
            [{"pre": np.array([0, 1, 2]), "post": np.array([1, 2, 0]), "count": np.array([3, 1, 2])}],
            {"count": "count"}),
        "table_field_image2d": lambda pool, rng: ([table, "gx"], {}),
        "table_field_matrix": lambda pool, rng: ([table, "gx"], {}),
        "table_field_signal": lambda pool, rng: ([table, "series"], {}),
        "table_field_measurement": lambda pool, rng: ([table, "width"], {}),
        "pose_to_matrix": lambda pool, rng: ([(np.eye(3), np.array([0.1, -0.05, 3.0]))], {}),
        "indices_to_positions": lambda pool, rng: ([np.array([3, 10, 25, 40])], {"spacing": 0.5, "origin": 1.0}),
    }


def bind(name, fn, ins, pool, cf, extra):
    """→ ``(args, kwargs)``; raises :class:`Unbound` (or the builder's own exception)."""
    args, kwargs = _bind_raw(name, fn, ins, pool, cf, extra)
    kwargs.update(SIZE_OVERRIDES.get(name, {}))
    return args, kwargs


def _bind_raw(name, fn, ins, pool, cf, extra):
    rng = _rng(name)
    if name in extra:
        args, kwargs = extra[name](pool, rng)
        return _bind_rest(name, fn, list(args), dict(kwargs), cf, rng)
    if name in cf.OP_ARG_BUILDERS:
        bound = cf.OP_ARG_BUILDERS[name](pool, rng)
        if isinstance(bound, list):
            bound = cf._bind_args(name, fn, bound, rng)
        if bound is None:
            raise Unbound("OP_ARG_BUILDERS / hints could not build the arguments")
        return list(bound[0]), dict(bound[1])
    gens = sorted(cf.make_generators())
    data = []
    for t in ins:
        if t == "any":
            t = gens[int(rng.integers(len(gens)))]
        data.append(pool[t][0])
    bound = cf._bind_args(name, fn, data, rng)
    if bound is None:
        raise Unbound("a required argument has no hint (PARAM_HINTS / OP_PARAM_HINTS)")
    return list(bound[0]), dict(bound[1])


def _bind_rest(name, fn, args, kwargs, cf, rng):
    """Bind the required parameters a builder left open (op hint, then name hint)."""
    import inspect
    try:
        params = list(inspect.signature(fn).parameters.values())
    except (TypeError, ValueError):
        return args, kwargs
    for p in params[len(args):]:
        if p.kind not in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY) or p.name in kwargs \
                or p.default is not inspect.Parameter.empty:
            continue
        hint = cf.OP_PARAM_HINTS.get((name, p.name)) or cf.PARAM_HINTS.get(p.name)
        val = hint(rng) if hint is not None else None
        if val is None:
            raise Unbound("a required argument has no hint: %s" % p.name)
        kwargs[p.name] = val
    return args, kwargs


def _call(fn, args, kwargs):
    # deep copies: an op that writes into its input (``integrate`` is in-place by design)
    # must not change what the second call -- or the next op -- sees.
    a, k = copy.deepcopy(args), copy.deepcopy(kwargs)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return fn(*a, **k)


# --------------------------------------------------------------------------- #
# one op                                                                       #
# --------------------------------------------------------------------------- #
def probe_one(name, ins, out, fn, pool, cf=None, extra=None, hooks=None):
    """Probe one op → ``{"status", "check", "detail", "sec", "result"}``.

    ``status`` is ``ok`` / ``fail`` / ``skip``; for ``fail``, ``check`` is the list of
    failed contracts (names from :data:`CHECKS`).

    *hooks* (``tools/ledger_gaps``) are called once the op has returned a value, with the
    same arguments and the result, so further audits reuse this probe instead of
    re-running it; each hook's answer lands in ``verdict["gaps"][hook.key]``.
    """
    cf = _cf() if cf is None else cf
    extra = dict(_io_builders(), **probe_builders()) if extra is None else extra
    lack = sorted({t for t in ins if t != "any" and not pool.get(t)})
    if lack and name not in extra:
        return {"status": "fail", "check": ["no_input"],
                "detail": "no value of sort %s" % ", ".join(lack)}
    try:
        args, kwargs = bind(name, fn, ins, pool, cf, extra)
    except Unbound as e:
        return {"status": "fail", "check": ["unbindable"], "detail": str(e)}
    except Exception as e:                       # noqa: BLE001 - a builder broke
        if optional_missing(e):
            return {"status": "skip", "detail": "optional backend missing while binding: "
                    "%s: %s" % (type(e).__name__, str(e)[:120])}
        return {"status": "fail", "check": ["unbindable"],
                "detail": "argument builder raised %s: %s" % (type(e).__name__, str(e)[:120])}
    t0 = time.perf_counter()
    try:
        res = _call(fn, args, kwargs)
    except Exception as e:                       # noqa: BLE001 - the point of the probe
        if optional_missing(e):
            return {"status": "skip", "detail": "optional backend missing: %s: %s"
                    % (type(e).__name__, str(e)[:120])}
        if isinstance(e, ValueError):
            return {"status": "fail", "check": ["refused"],
                    "detail": "ValueError: %s" % str(e)[:160]}
        return {"status": "fail", "check": ["raises"],
                "detail": "%s: %s" % (type(e).__name__, str(e)[:160])}
    sec = time.perf_counter() - t0
    adapter = cf.ADAPTERS.get(name)
    if adapter is not None:
        try:
            res = adapter(res)
        except Exception as e:                   # noqa: BLE001
            return {"status": "fail", "check": ["sort"], "sec": sec,
                    "detail": "sort: result adapter failed: %s: %s"
                    % (type(e).__name__, str(e)[:120])}
    failures = []
    if name not in cf.NONFINITE_BY_CONTRACT and nonfinite(res):
        failures.append(("nonfinite", "NaN/Inf in the output"))
    pred = cf.TYPE_CHECKS.get(out)
    if res is None and name in NONE_BY_CONTRACT:
        pass                                     # documented "no result" (see NONE_BY_CONTRACT)
    elif res is None:
        failures.append(("sort", "declared %r but returned None" % out))
    elif pred is None:
        failures.append(("sort", "declared data kind %r has no predicate in TYPE_CHECKS" % out))
    else:
        try:
            ok = bool(pred(res))
        except Exception:                        # noqa: BLE001 - a predicate that chokes = mismatch
            ok = False
        if not ok:
            failures.append(("sort", "declared %r but returned %s%s" % (
                out, type(res).__name__, getattr(res, "shape", ""))))
    eq = True
    try:
        res2 = _call(fn, args, kwargs)
        if adapter is not None:
            res2 = adapter(res2)
        eq = same(_stable(name, res), _stable(name, res2))
    except Exception as e:                       # noqa: BLE001
        failures.append(("nondeterministic", "other: the second identical call raised "
                         "%s: %s" % (type(e).__name__, str(e)[:100])))
    else:
        if eq is False:
            failures.append(("nondeterministic", why_nondeterministic(fn, args, kwargs, adapter)))
    v = {"status": "ok", "sec": sec, "result": res, "comparable": eq is not UNCOMPARABLE,
         "returned_none": res is None}
    if failures:
        v.update(status="fail", check=[c for c, _ in failures],
                 detail="; ".join("%s: %s" % f for f in failures))
    if hooks:
        gaps = {}
        for h in hooks:
            try:
                gaps[h.key] = h(name, ins, fn, args, kwargs, res, v)
            except Exception as e:               # noqa: BLE001 - a hook must not sink the probe
                gaps[h.key] = {"hook_error": "%s: %s" % (type(e).__name__, str(e)[:120])}
        v["gaps"] = gaps
    return v


def _stable(name, res):
    """*res* without the documented wall-clock fields (:data:`VOLATILE_FIELDS`)."""
    drop = VOLATILE_FIELDS.get(name)
    if not drop:
        return res

    def strip(x, depth=0):
        if depth > 4:
            return x
        if isinstance(x, dict):
            return {k: strip(v, depth + 1) for k, v in x.items() if k not in drop}
        if isinstance(x, list):
            return [strip(v, depth + 1) for v in x]
        return x
    return strip(res)


def why_nondeterministic(fn, args, kwargs, adapter):
    """Reason category: does seeding the global RNGs make the op repeatable?"""
    outs = []
    # the global RNG state is put back afterwards: seeding it here must not leak into
    # whatever runs next in the same process.
    np_state, py_state = np.random.get_state(), random.getstate()
    try:
        for _ in range(2):
            np.random.seed(_SEED & 0xFFFFFFFF)
            random.seed(_SEED)
            try:
                r = _call(fn, args, kwargs)
                outs.append(adapter(r) if adapter is not None else r)
            except Exception:                    # noqa: BLE001
                return "other: differs between calls (and raised when re-run seeded)"
    finally:
        np.random.set_state(np_state)
        random.setstate(py_state)
    if same(outs[0], outs[1]) is True:
        return "global_rng: repeatable only when np.random / random are seeded"
    return ("fresh_state: differs even with the global RNGs seeded "
            "(unseeded default_rng / clock / ordering)")


# --------------------------------------------------------------------------- #
# every op                                                                     #
# --------------------------------------------------------------------------- #
def run(ops=None, verbose=False, hooks=None):
    """Probe every op → ``{name: verdict}`` (verdicts keep no results, to stay small).

    Ops run in index order, in rounds: an op whose input data kind has no generator waits
    until the sort's **declared** producer has run and returned a value of that sort.
    """
    cf = _cf()
    ops = ledger_ops() if ops is None else ops
    gens = cf.make_generators()
    extra = dict(_io_builders(), **probe_builders())
    verdict = {}
    saved_env = {k: os.environ.pop(k) for k in _DATASET_ENV if k in os.environ}
    try:
        _run(ops, cf, gens, extra, verdict, verbose, hooks)
    finally:
        os.environ.update(saved_env)
    return verdict


@contextlib.contextmanager
def _fresh_cwd():
    """捨て場の中に**空の**フォルダを作ってそこへ移り、終わったら消す。

    ★2026-10-13: 捨て場(``chain_fuzz._scratch_cwd``)はプロセスごとに 1 つで、消されない。
    同じ xdist ワーカーで先に走った連鎖ファズの ``write_3mf`` が探針の文字列
    (``"ラベル 5"``)の名で 3MF を置いていくと、探針の ``read_3mf`` がそれを読んで
    「拒否のはずが成功」になり、全量スイートの順序しだいで台帳の門が赤になった。
    """
    prev = os.getcwd()
    with tempfile.TemporaryDirectory(prefix="ledger_probe_", dir=prev) as d:
        os.chdir(d)
        try:
            yield d
        finally:
            os.chdir(prev)


def _run(ops, cf, gens, extra, verdict, verbose, hooks=None):
    with cf._scratch_cwd(), _fresh_cwd():
        base = np.random.default_rng(_SEED)
        pool = {t: [g(base)] for t, g in sorted(gens.items())}
        recipe = cf.type_recipes(list(ops), gens)
        producer = {t: r[-1] for t, r in recipe.items() if r}
        why_empty = {}                          # sort -> what its producer did instead
        pending = list(ops)
        while pending:
            progressed, rest = False, []
            for op in pending:
                name, _led, ins, out, fn = op
                if name not in extra and any(not pool.get(t) for t in ins if t != "any"):
                    rest.append(op)
                    continue
                v = probe_one(name, ins, out, fn, pool, cf, extra, hooks)
                res = v.pop("result", None)
                verdict[name] = v
                progressed = True
                if verbose:
                    print("%-4s %-38s %6.2fs %s" % (v["status"], name, v.get("sec", 0.0),
                                                    v.get("detail", "")[:100]), flush=True)
                if producer.get(out) == name and not pool.get(out):
                    bad = set(v.get("check") or ()) & {"sort", "nonfinite"}
                    if "sec" in v and not bad and v["status"] != "skip":
                        pool[out] = [res]
                    else:
                        why_empty[out] = "%s %s (%s)" % (name, v["status"], v.get("detail", ""))
            if not progressed:
                for name, _led, ins, _out, _fn in rest:
                    lack = sorted({t for t in ins if t != "any" and not pool.get(t)})
                    why = "; ".join("%s <- %s" % (t, why_empty.get(t, "no declared producer"))
                                    for t in lack)
                    if any(" skip " in why_empty.get(t, "") for t in lack):
                        verdict[name] = {"status": "skip",
                                         "detail": "upstream producer skipped: " + why}
                    else:
                        verdict[name] = {"status": "fail", "check": ["no_input"],
                                         "detail": "no value of sort %s: %s" % (", ".join(lack), why)}
                break
            pending = rest


def category(check, detail):
    """A coarse, stable reason category for one failure (the detail text drifts)."""
    if check == "raises":
        return "raw_" + detail.split(":", 1)[0]
    if check == "nondeterministic":
        for part in detail.split("; "):
            if part.startswith("nondeterministic: "):
                return part[len("nondeterministic: "):].split(":", 1)[0]
        return "other"
    if check == "sort":
        if "returned None" in detail:
            return "returned_none"
        if "adapter failed" in detail:
            return "adapter_failed"
        return "out_sort_mismatch"
    if check == "nonfinite":
        return "undocumented_nan_inf"
    if check == "refused":
        return "valueerror_on_probe"
    if check == "unbindable":
        return "builder_raised" if "builder raised" in detail else "no_hint"
    if check == "no_input":
        return "no_producer_value"
    return "other"


def debt_from(verdict):
    """``{check: {op: reason_category}}`` -- the committed shape."""
    out = {c: {} for c in CHECKS}
    for name, v in sorted(verdict.items()):
        if v["status"] == "fail":
            for c in v["check"]:
                out[c][name] = category(c, v["detail"])
    return out


def known_category(check, cat):
    """Is *cat* one of the reason categories of *check*?"""
    if check == "raises":
        return isinstance(cat, str) and cat.startswith("raw_") and len(cat) > 4
    return cat in CATEGORIES.get(check, ())


def new_violations(verdict, debt):
    """``[(check, op, detail)]`` for failures the debt ledger does not list."""
    out = []
    for name, v in sorted(verdict.items()):
        if v["status"] != "fail":
            continue
        for c in v["check"]:
            if name not in debt.get(c, {}):
                out.append((c, name, v["detail"]))
    return out


def stale_debt(verdict, debt):
    """``[(check, op, now)]`` for debt rows that no longer fail that check.

    A ``skip`` (backend missing here) is NOT a pass: the row stays, so the ledger is the
    same in every environment. A row for an op that left the ledger tier is stale.
    """
    out = []
    for c in CHECKS:
        for name in sorted(debt.get(c, {})):
            v = verdict.get(name)
            if v is None:
                out.append((c, name, "not in the ledger tier any more"))
            elif v["status"] == "skip":
                continue
            elif v["status"] == "ok" or c not in v["check"]:
                out.append((c, name, "%s %s" % (v["status"], v.get("check") or "")))
    return out


def executed(verdict):
    """Ops that returned a value (judged on finite / sort / determinism)."""
    reach = {"refused", "no_input", "unbindable", "raises"}
    return sorted(n for n, v in verdict.items() if "sec" in v
                  and not (v["status"] == "fail" and set(v["check"]) & reach))


def summary(verdict):
    debt = debt_from(verdict)
    status = {s: sum(1 for v in verdict.values() if v["status"] == s)
              for s in ("ok", "fail", "skip")}
    lines = ["ledger ops %d  %s" % (len(verdict), status)]
    for c in CHECKS:
        cats = {}
        for cat in debt[c].values():
            cats[cat] = cats.get(cat, 0) + 1
        lines.append("  %-17s %4d  %s" % (c, len(debt[c]), dict(sorted(cats.items()))))
    return "\n".join(lines)


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description="Contract probe for every typed-ledger op.")
    p.add_argument("--write", action="store_true",
                   help="rewrite docs/LEDGER_CONTRACT_DEBT.json (only to shrink it)")
    p.add_argument("--json", help="dump every verdict (with details) to this path")
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args(argv)
    t0 = time.perf_counter()
    verdict = run(verbose=a.verbose)
    print(summary(verdict))
    print("(%.1f s)" % (time.perf_counter() - t0))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(verdict, f, ensure_ascii=False, indent=1, default=str)
    if a.write:
        write_debt(verdict)
    return 0


def write_debt(verdict):
    debt = debt_from(verdict)
    doc = {"_note": "型付き台帳の全 op に対する契約違反の既存分(tests/test_ledger_contracts.py の"
                    "ラチェット)。増えたら落ち、直って通るようになっても落ちる(= 縮むしかない)。"
                    "op 名 -> 理由の区分。詳細は py -3.11 tools/ledger_contracts.py -v で見る。",
           "_written": time.strftime("%Y-%m-%d"),
           "counts": {c: len(debt[c]) for c in CHECKS},
           "debt": debt}
    with open(DEBT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")


if __name__ == "__main__":
    sys.exit(main())
