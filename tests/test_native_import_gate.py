"""The native extension is loaded only on an eligible path / native import の条件を確認する。"""

import os
import subprocess
import sys

import pytest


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
'''


@pytest.mark.parametrize("calls", ["", FILTER_CALLS], ids=["import", "no-ledger"])
def test_native_is_not_imported(tmp_path, calls):
    marker = tmp_path / "native-imported"
    fake = tmp_path / "fullseye_native.py"
    fake.write_text(f"from pathlib import Path\nPath({str(marker)!r}).touch()\n", encoding="utf-8")
    env = {**os.environ, "FULLSEYE_FILTERS_BACKEND": "auto", "FULLSEYE_FEATURES_BACKEND": "auto",
           "FULLSEYE_NO_SHORTCUTS": "1"}
    code = f"import sys\nsys.path.insert(0, {str(tmp_path)!r})\nimport fullseye as fs\n" + calls
    completed = subprocess.run([sys.executable, "-B", "-c", code], cwd=tmp_path, env=env,
                               capture_output=True, text=True, timeout=60)
    assert completed.returncode == 0, completed.stderr
    assert not marker.exists()
