"""The native extension is loaded only on an eligible path / native import の条件を確認する。"""

import os
import subprocess
import sys

import numpy as np
import pytest

import featmatch
import fullseye as fs
import native_gate


FILTER_CALLS = '''
from pathlib import Path
import numpy as np
import native_filters
import native_gate

native_gate.LEDGER_PATH = Path("absent-auto-gate.json")
rng = np.random.default_rng(130)
image = rng.random((24, 24))
assert len(native_filters._SUPPORTED) == 11
for op in native_filters._SUPPORTED:
    result = fs.apply(image, op)
    assert result.shape == image.shape, op
sift = fs.ledger.features_sift(image)
orb = fs.ledger.features_orb(image)
assert sift["kind"] == orb["kind"] == "features"
assert fs.ledger.features_match(orb, orb)["kind"] == "feature_matches"

assert fs.native_route_status()["available"] is False
assert fs.native_routes()
for op in (*native_filters._SUPPORTED, "features_sift", "features_orb", "features_match"):
    assert any(row["op"] == op for row in fs.op_find(op)), op

def requires_core(fn, *args):
    try:
        fn(*args)
    except RuntimeError as exc:
        assert "auto gate ledger unavailable" in str(exc)
    else:
        raise AssertionError(f"{fn.__name__} accepted an unavailable backend")

for fast, args in ((fs.features_sift_fast, (image,)), (fs.features_orb_fast, (image,)),
                   (fs.features_match_fast, (orb, orb))):
    requires_core(fast, *args)

import os
os.environ["FULLSEYE_FEATURES_BACKEND"] = "native"
os.environ["FULLSEYE_FILTERS_BACKEND"] = "native"
requires_core(fs.ledger.features_sift, image)
requires_core(fs.ledger.features_orb, image)
requires_core(fs.ledger.features_match, orb, orb)
requires_core(fs.apply, image, "median")
assert "fullseye_native" not in sys.modules
'''


@pytest.mark.parametrize("calls", ["", FILTER_CALLS], ids=["import", "no-ledger"])
def test_native_is_not_imported(tmp_path, calls):
    marker = tmp_path / "native-imported"
    fake = tmp_path / "fullseye_native.py"
    fake.write_text(f"from pathlib import Path\nPath({str(marker)!r}).touch()\n", encoding="utf-8")
    env = {**os.environ, "FULLSEYE_FILTERS_BACKEND": "auto", "FULLSEYE_FEATURES_BACKEND": "auto",
           "FULLSEYE_KERNELS_BACKEND": "python",      # the small kernels need no ledger; this is about the filters and features
           "FULLSEYE_NO_SHORTCUTS": "1"}
    code = f"import sys\nsys.path.insert(0, {str(tmp_path)!r})\nimport fullseye as fs\n" + calls
    completed = subprocess.run([sys.executable, "-B", "-c", code], cwd=tmp_path, env=env,
                               capture_output=True, text=True, timeout=60)
    assert completed.returncode == 0, completed.stderr
    assert not marker.exists()


@pytest.fixture(params=["checkout", "wheel"])
def without_native(request, tmp_path, monkeypatch):
    monkeypatch.setattr(native_gate, "_native_discoverable", lambda: False)
    monkeypatch.setattr(native_gate, "_native_result", None)
    if request.param == "wheel":
        monkeypatch.setattr(native_gate, "LEDGER_PATH", tmp_path / "missing.json")


@pytest.mark.parametrize("op", ["gaussian", "median", "mean_box", "gerode", "gdilate", "bilateral"])
@pytest.mark.parametrize("mode", [None, "auto", "python", "native", "bogus", " NATIVE "])
def test_apply_native_configuration(without_native, op, mode, monkeypatch):
    if mode is None:
        monkeypatch.delenv("FULLSEYE_FILTERS_BACKEND", raising=False)
    else:
        monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", mode)
    image = np.random.default_rng(130).random((24, 24))
    if mode == "bogus":
        with pytest.raises(ValueError, match="FULLSEYE_FILTERS_BACKEND"):
            fs.apply(image, op)
    elif mode is not None and mode.strip().lower() == "native":
        with pytest.raises(RuntimeError, match="native filter backend requested"):
            fs.apply(image, op)
    else:
        result = fs.apply(image, op)
        monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "python")
        np.testing.assert_array_equal(result, fs.apply(image, op))
        assert not np.array_equal(result, image)


@pytest.mark.parametrize("entry", ["direct", "ledger", "op_run"])
@pytest.mark.parametrize("mode", ["native", "bogus", " NATIVE "])
def test_features_native_configuration(without_native, entry, mode, monkeypatch):
    monkeypatch.setenv("FULLSEYE_FEATURES_BACKEND", mode)
    image = np.random.default_rng(130).random((24, 24))
    for op, args in (("features_sift", (image,)), ("features_orb", (image,)),
                     ("features_match", (None, None))):
        error, message = ((ValueError, "FULLSEYE_FEATURES_BACKEND") if mode == "bogus"
                          else (RuntimeError, "native feature backend requested"))
        with pytest.raises(error, match=message):
            if entry == "op_run":
                fs.op_run(op, *args)
            else:
                call = getattr(featmatch if entry == "direct" else fs.ledger, op)
                call(*args)
