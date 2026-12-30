"""Compare registered OpenCV fallbacks in fresh processes / 別プロセスで OpenCV 互換経路を照合する。"""

from fractions import Fraction
from inspect import unwrap
import os
from pathlib import Path
import pickle
import subprocess
import sys
import warnings

import numpy as np
import pytest

from lazy_optional import module_available


ROOT = Path(__file__).resolve().parents[1]


def _images():
    rng = np.random.default_rng(0)
    y, x = np.mgrid[:48, :52]
    b = ((y - 24)**2 + (x - 20)**2 < 150) * .5 + .2
    rgb = np.clip(np.stack([b, b * .7 + .1, 1 - b], -1) + rng.normal(0, .03, (48, 52, 3)), 0, 1)
    for channels in (None, 1, 2, 3, 4):
        plane = rgb[..., 0] if channels is None else np.dstack((rgb, b))[..., :channels]
        # A low-contrast sample keeps the focus measure below saturation.
        # 低コントラストの入力でフォーカス指標の飽和を避ける。
        readonly = plane * .035
        readonly.flags.writeable = False
        cases = {
            "float64": plane.copy(),
            "float32": readonly.astype(np.float32),
            "float64-readonly": readonly,
            "float16": plane.astype(np.float16),
            "bool": plane > .55,
            "uint8": (plane * 255).astype(np.uint8),
            "int16": ((plane - .5) * 32767).astype(np.int16),
            "fortran": np.asfortranarray(plane),
            "strided": plane[::-2, 1::2],
            "wide-range": plane * 1.75 - .25,
        }
        for h in range(1, 4):
            for w in range(1, 4):
                cases[f"{h}x{w}"] = rng.random((h, w) + plane.shape[2:]) * .25
        for label, image in cases.items():
            yield (channels, label), image


def _capture(fs, image, name, policy, a):
    from fullseye import misfit

    fs.clear_fallbacks(reset_warnings=True)
    # Re-arm the public notice for each independent call. / 各呼び出しで通知を再び有効にする。
    misfit._LINES.clear()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        if name in {"polar_trans_image_inv", "polar_trans_region_inv"}:
            # OpenCV may leave samples outside the valid disk unwritten. The cast
            # precedes masking, so those samples can warn on conversion.
            # OpenCV が円盤の外を書かない場合、マスク前の型変換で警告が出る。
            warnings.filterwarnings("ignore", "invalid value encountered in cast", RuntimeWarning, module="backends_auto")
        try:
            value = np.asarray(fs.apply(image, name, a, on_error=policy, fast=False))
        except Exception as exc:
            # The native exception type is only available with cv2 installed.
            # ネイティブ例外の型は cv2 を導入した環境にのみ存在する。
            notice = getattr(exc, "_fullseye_misfit", None)
            value = ("refused", notice) if notice else (type(exc).__name__, str(exc))
    notes = [(w.category.__name__, str(w.message)) for w in caught]
    return value, notes


def _collect(mode, path, fallback_path=None):
    blocked = mode == "blocked"
    if blocked:
        sys.modules["cv2"] = None
    else:
        import cv2

        cv2.setNumThreads(1)
        cv2.ocl.setUseOpenCL(False)

    import fullseye as fs
    import ops

    assert Path(fs.__file__).resolve() == ROOT / "fullseye/__init__.py"
    assert module_available("cv2") != blocked
    # Both registries must expose a compatibility wrapper for it to have a fallback.
    # 互換ラッパーの自前経路があれば、どちらの台帳にも登録される。
    names = {op.name for op in ops.REGISTRY
             if op.name.startswith(("cv_", "xcv")) or getattr(unwrap(op.fn), "opencv_fallback", False)}
    if fallback_path is not None:
        with open(fallback_path, "rb") as stream:
            names = set(fs.op_names()) & pickle.load(stream)[0]
    rows = {}
    for (channels, label), image in _images():
        for name in sorted(names):
            # HSV is the mode with a numerical twin. / HSV モードに自前経路がある。
            knobs = (.125,) if name == "trans_from_rgb" else (.5, 1.)
            for a in knobs:
                for policy in ("fallback", "raise"):
                    rows[name, channels, label, a, policy] = _capture(fs, image, name, policy, a)
    with open(path, "wb") as stream:
        pickle.dump((names, rows), stream)


def _otsu_score(byte, mask):
    # Compare exact between-class variance ratios when native rounding breaks a tie.
    # 丸めが同点を分けた場合は、整数から求めたクラス間分散を比較する。
    weight = int(mask.sum())
    if weight in (0, byte.size):
        return Fraction(0)
    moment = int(byte[mask].sum())
    return Fraction((byte.size * moment - weight * int(byte.sum()))**2, weight * (byte.size - weight))


# The existing gray ground-truth tests allow interpolation and float32 rounding.
# 既存の白黒画像の真値テストは、補間と float32 の丸めの差を許容する。
ATOL = {
    "bilateral_filter": 1e-6,
    "cv_corner_harris": 3e-6,
    "cv_dist": 1e-5,
    "guided_filter": 1e-6,
    "polar_trans_image": 4e-4,
    "polar_trans_image_ext": 4e-4,
    "polar_trans_image_inv": 1e-3,
    "projective_trans_image": 3e-4,
    "projective_trans_image_size": 3e-4,
}


def test_opencv_fallback_parity(tmp_path):
    if not module_available("cv2"):
        pytest.skip("OpenCV is required as the reference backend")
    env = dict(os.environ, PYTHONPATH=str(ROOT), FULLSEYE_NO_BACKEND_PROBE_CACHE="1",
               OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    env.pop("FULLSEYE_QUIET_FALLBACK", None)
    script = [sys.executable, str(Path(__file__).resolve())]
    own_path, cv_path = tmp_path / "own.pkl", tmp_path / "cv.pkl"
    subprocess.run([*script, "blocked", str(own_path)], cwd=ROOT, env=env, check=True, timeout=180)
    subprocess.run([*script, "native", str(cv_path), str(own_path)], cwd=ROOT, env=env, check=True, timeout=180)
    _assert_parity(own_path, cv_path)


def _assert_parity(own_path, cv_path):
    with own_path.open("rb") as stream:
        own_names, own = pickle.load(stream)
    with cv_path.open("rb") as stream:
        cv_names, cv = pickle.load(stream)
    assert own_names and own_names == cv_names
    assert own.keys() == cv.keys()
    images = dict(_images())
    differences = []
    for key, (expected, expected_notes) in cv.items():
        name, channels, label, _, _ = key
        value, notes = own[key]
        try:
            assert notes == expected_notes, (notes, expected_notes)
            if isinstance(expected, tuple):
                assert isinstance(value, tuple) and value == expected, (value, expected)
            else:
                assert isinstance(value, np.ndarray), value
                assert value.shape == expected.shape, (value.shape, expected.shape)
                assert value.dtype == expected.dtype, (value.dtype, expected.dtype)
                if (name == "cv_otsu" and label.startswith(("1x", "2x", "3x"))
                        and not np.array_equal(value, expected)):
                    from backends import _u8

                    byte = _u8(images[channels, label]).reshape(expected.shape)
                    got, want = value.astype(bool), expected.astype(bool)
                    assert got.any() and want.any() and not got.all() and not want.all()
                    assert byte[~got].max() < byte[got].min()
                    assert _otsu_score(byte, got) == _otsu_score(byte, want)
                else:
                    np.testing.assert_allclose(value, expected, rtol=0, atol=ATOL.get(name, 1e-14))
        except AssertionError as exc:
            differences.append(f"{key}: {str(exc)[:450]}")
    assert not differences, f"{len(differences)} / {len(cv)} comparisons differ\n" + "\n".join(differences[:30])


if __name__ == "__main__":
    _collect(*sys.argv[1:])
