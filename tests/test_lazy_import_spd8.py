"""SPD8 startup-import and representative lazy-backend checks.

起動時の optional import 遅延と、代表 operator の実行時解決を確認する。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


_COUNT_INVARIANT = """
import imgops_nary
import ops
from fullseye._name_upgrades import canonical
listed = fullseye.list_ops()
expected = len({n for o in ops.REGISTRY for n in (o.name, canonical(o.name))}) + len(imgops_nary.build_nary())   # old and new names
assert len(listed) == expected, (len(listed), expected)
if len(ops.REGISTRY) == 949:
    assert len(listed) == 974
"""


def test_fullseye_import_does_not_load_heavy_optional_families():
    """The public import keeps optional image/scipy families unloaded."""
    # 初回だけの backend 探針を隔離済み cache に記録する / prime the isolated probe cache.
    warmup = subprocess.run(
        [sys.executable, "-c", "import fullseye\n" + _COUNT_INVARIANT],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert warmup.returncode == 0, warmup.stderr or warmup.stdout

    code = """
import sys
targets = ('numpy.testing', 'scipy.stats', 'scipy.optimize', 'scipy.spatial',
           'scipy.signal', 'SimpleITK', 'cv2', 'skimage.morphology')
import fullseye
""" + _COUNT_INVARIANT + """
assert all(name not in sys.modules for name in targets), {
    name: name in sys.modules for name in targets if name in sys.modules}
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr or result.stdout


def test_the_number_written_out_is_the_one_of_scipy():
    from scipy import special

    import measuring1d
    assert abs(measuring1d._WIDTH_POWER_Z - float(special.ndtri(0.95))) <= 2.3e-10


def test_lazy_backend_representatives_resolve_on_first_call():
    """Representative skimage/OpenCV/scipy operators still execute correctly."""
    code = """
import sys
import numpy as np
import fullseye
from ops import RT
image = np.linspace(0.0, 1.0, 32 * 32).reshape(32, 32)
for name in ('sk_canny', 'cv_gaussian', 'xsk2_rank_geomean'):
    out = np.asarray(RT[name](image, 0.5, 0.5))
    assert out.shape == image.shape and np.isfinite(out).all(), name
assert 'skimage' in sys.modules
assert 'cv2' in sys.modules
    """
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr or result.stdout
