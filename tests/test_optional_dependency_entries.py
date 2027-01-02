"""Run dependency failures in clean interpreters. / 任意依存が無い入口を別プロセスで検査する。"""
import os
from pathlib import Path
import subprocess
import sys
import time


_CHILD = r"""
import sys

mode = sys.argv[1]
dependencies = {
    "cv2": ("cv_hough_lines", "opencv"),
    "torch": ("dl_guided_filter", "gpu"),
    "kornia": ("xkor_laplacian", "gpu"),
    "mahotas": ("xmh_bernsen", "extra"),
    "SimpleITK": ("xsitk_curvature_flow", "extra"),
    "pywt": ("xwt_subband_tile", "wavelets"),
}
hidden = (*dependencies, "cupy", "yaml", "cascadio", "mitsuba", "mediapipe",
          "pye57", "astropy", "plyfile") if mode == "all" else (mode,)
sys.modules.update(dict.fromkeys(hidden))

from pathlib import Path
import numpy as np
import fullseye as fs
from api import _shipped_index
from fullseye.mcp.server import handle_tools_list
from fullseye.opsearch import search_ops
from studio_search import search_grouped

assert Path(fs.__file__).resolve().parent == Path.cwd() / "fullseye"
gray = (np.indices((24, 28)).sum(axis=0) % 17) / 16.0
binary = (gray > 0.5).astype(float)
color = np.stack((gray, gray[::-1], binary), axis=-1)
errors = []

def refusal(label, call, expected_type, module, extra):
    try:
        call()
    except Exception as exc:
        reason = str(exc)
        if (isinstance(exc, expected_type) and module.casefold() in reason.casefold()
                and f'pip install "fullseye[{extra}]"' in reason):
            return
        errors.append((label, type(exc).__name__, reason))
    else:
        errors.append((label, "unexpected success"))

for module in hidden:
    if module not in dependencies:
        continue
    name, extra = dependencies[module]
    package = {"cv2": "OpenCV", "pywt": "PyWavelets"}.get(module, module)
    prefix = {"kornia": "xkor_", "mahotas": "xmh_", "SimpleITK": "xsitk_", "pywt": "xwt_"}.get(module)
    names = {n for n in _shipped_index() if prefix and n.startswith(prefix)} - {"xmh_majority"}
    for op in sorted(names | {name}):
        for picture in (gray, binary, color):
            refusal((op, "apply"), lambda: fs.apply(picture, op), fs.MissingBackendError, package, extra)
            refusal((op, "fs.op"), lambda: fs.op[op](picture), AttributeError, package, extra)
            refusal((op, "run_pipeline"), lambda: fs.run_pipeline(picture, [op]), fs.MissingBackendError, package, extra)
    found = fs.op_find(name, 1)[0]
    assert found["op"] == name and f'pip install "fullseye[{extra}]"' in found["next_call"], found
    rows = search_ops(name, k=1)["ops"]
    assert rows[0]["name"] == name and rows[0]["next_call"] == rows[0]["unavailable"], rows
    assert f'pip install "fullseye[{extra}]"' in rows[0]["unavailable"], rows
    grouped = search_grouped(name, current_sort="image", k=1)
    assert not grouped["applicable"] and not grouped["needs_preprocessing"], grouped
    assert grouped["other"][0]["unavailable"] == rows[0]["unavailable"], grouped

listed = {item["name"] for item in fs.list_ops()}
assert {"threshold", "xmh_majority"} <= listed
assert not ({dependencies[module][0] for module in hidden if module in dependencies} & listed)
assert "fullseye_find_ops" in {tool["name"] for tool in handle_tools_list({})["tools"]}
for picture in (gray, binary):
    expected = (picture > 0.5).astype(float)
    assert np.array_equal(fs.apply(picture, "threshold"), expected)
    assert np.array_equal(fs.op.threshold(picture), expected)
    assert np.array_equal(fs.run_pipeline(picture, ["threshold"]), expected)
    # Count the clipped mask in each reflected neighbourhood. / 鏡映した近傍で二値画素を数える。
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(expected, 1, mode="symmetric"), (3, 3))
    majority = (windows.sum(axis=(-2, -1)) >= 5).astype(float)
    np.testing.assert_array_equal(fs.op.xmh_majority(picture, a=0.0), majority)
assert "pip install" not in fs.op_find("xmh_majority", 1)[0]["next_call"]

if "pywt" in hidden:
    assert "sk_wavelet" in listed
    for query in (fs.op_find("sk_wavelet", 1)[0], search_ops("sk_wavelet", k=1)["ops"][0]):
        assert 'pip install "fullseye[wavelets]"' in query["next_call"], query

if "torch" in hidden:
    import accel
    import accel_label

    label_names = {name for name, row in accel_label.table().items() if row[1] in accel_label.ADOPTED}
    for name in sorted(set(accel.ACCEL) | label_names):
        for picture in (gray, binary, color):
            run_batch = lambda: accel.run_batch(name, [picture])
            run_pipeline = lambda: accel.run_pipeline([(name, 0.5, 0.4)], [picture])
            if name in accel.ACCEL and accel.ACCEL[name][1] in accel._PRECISION_SENSITIVE_CORES | {"otsu"}:
                continue
            expected_type = KeyError if name in label_names else NameError
            refusal((name, "run_batch"), run_batch, expected_type, "torch", "gpu")
            refusal((name, "run_pipeline"), run_pipeline, expected_type, "torch", "gpu")
    np.testing.assert_array_equal(accel.run_batch("threshold", [gray])[0], binary)
    np.testing.assert_array_equal(accel.run_pipeline([("threshold", 0.5, 0.4)], [gray])[0], binary)
    np.testing.assert_array_equal(accel.run_pipeline([], [gray])[0], gray)
    assert accel.run_pipeline([("mean_box", 0.5, 0.4)], []) == []

assert not errors, errors
"""


def test_optional_dependency_failures_have_install_instructions(tmp_path):
    """Check missing libraries without changing the parent registry. / 親の登録表を保ったまま依存欠けを調べる。"""
    root = Path(__file__).resolve().parents[1]
    environ = dict(os.environ, PYTHONPATH=str(root), PYTHONUTF8="1", OMP_NUM_THREADS="1",
                   QT_QPA_PLATFORM="offscreen", CI="1", FULLSEYE_CACHE_DIR=str(tmp_path))
    deadline = time.monotonic() + 55
    for mode in ("all", "torch", "mahotas", "kornia", "cv2"):
        result = subprocess.run([sys.executable, "-c", _CHILD, mode], cwd=root, env=environ,
                                capture_output=True, text=True, timeout=max(0.0, deadline - time.monotonic()))
        assert result.returncode == 0, (mode, result.stdout, result.stderr)


def test_op_find_keeps_a_runnable_alternative_for_missing_kornia(tmp_path):
    """残った候補を実行する。 / Execute a retained alternative alongside the install advice."""
    root = Path(__file__).resolve().parents[1]
    environ = dict(os.environ, PYTHONPATH=str(root), PYTHONUTF8="1", OMP_NUM_THREADS="1",
                   QT_QPA_PLATFORM="offscreen", CI="1", FULLSEYE_CACHE_DIR=str(tmp_path))
    child = """
import sys
sys.modules['kornia'] = None

import fullseye as fs
import numpy as np

rows = fs.op_find('xkor_laplacian', 6)
assert rows[0]['op'] == 'xkor_laplacian', rows
assert 'pip install "fullseye[gpu]"' in rows[0]['next_call'], rows
alternative = next((row for row in rows[1:] if row['op'] == 'cv_laplacian'), None)
assert alternative is not None, rows
assert alternative['call'] == 'apply', alternative
image = np.zeros((9, 9))
image[4, 4] = 1
actual = fs.apply(image, alternative['op'])
expected = np.zeros_like(image)
expected[4, 4] = 1
expected[3, 4] = expected[5, 4] = expected[4, 3] = expected[4, 5] = 0.25
np.testing.assert_array_equal(actual, expected)
assert len(fs.op_find('xkor_laplacian', 1)) == 1
canny = fs.op_find('xkor_canny', 6)
assert canny[0]['op'] == 'xkor_canny', canny
assert any(row['op'] == 'sk_canny' and row['call'] == 'apply' for row in canny[1:]), canny

from importlib.machinery import ModuleSpec
from fullseye.opsearch import search_ops

class DiscoverableBackend:
    def find_spec(self, fullname, path=None, target=None):
        if fullname in ('torch', 'kornia'):
            return ModuleSpec(fullname, loader=None)
        return None

sys.meta_path.insert(0, DiscoverableBackend())
del sys.modules['kornia']
for row in (fs.op_find('xkor_laplacian', 1)[0], search_ops('xkor_laplacian', k=1)['ops'][0]):
    assert 'Start a new Fullseye process' in row['next_call'], row
"""
    result = subprocess.run([sys.executable, "-c", child], cwd=root, env=environ,
                            capture_output=True, text=True, timeout=55)
    assert result.returncode == 0, (result.stdout, result.stderr)


def test_search_refreshes_optional_dependency_availability(monkeypatch, tmp_path):
    """Reflect a package appearing, being hidden and restored. / 依存の追加・遮断・復帰を検索に反映する。"""
    from importlib.machinery import ModuleSpec

    import fullseye as fs
    from fullseye.opsearch import search_ops
    from studio_search import search_grouped

    package = tmp_path / "mediapipe"

    class LocalPackage:
        def find_spec(self, fullname, path=None, target=None):
            if fullname == "mediapipe":
                if not package.exists():
                    raise ModuleNotFoundError(fullname)
                return ModuleSpec(fullname, loader=None, is_package=True)
            return None

    monkeypatch.delitem(sys.modules, "mediapipe", raising=False)
    monkeypatch.setattr(sys, "meta_path", [LocalPackage(), *sys.meta_path])

    def advice():
        found = fs.op_find("hand_landmarks", 1)[0]
        searched = search_ops("hand_landmarks", k=1)["ops"][0]
        grouped = search_grouped("hand_landmarks", current_sort="image", k=1)
        studio = next(row for group in ("applicable", "needs_preprocessing", "other")
                      for row in grouped[group] if row["name"] == "hand_landmarks")
        assert found["op"] == searched["name"] == "hand_landmarks"
        return ('fullseye[handpose]' in found["next_call"],
                'fullseye[handpose]' in searched["next_call"], "unavailable" in studio)

    assert advice() == (True, True, True)
    package.mkdir()
    assert advice() == (False, False, False)
    with monkeypatch.context() as hidden:
        hidden.setitem(sys.modules, "mediapipe", None)
        assert advice() == (True, True, True)
    assert advice() == (False, False, False)
