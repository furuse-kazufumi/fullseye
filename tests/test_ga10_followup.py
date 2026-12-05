"""GA10 follow-up regression gates / GA10 追補の回帰門。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_gpu_generators_import_route_from_this_checkout():
    """Direct generator execution must not import a different installation / 生成器は別インストールを読まない。"""
    probe = (
        "import runpy, sys; "
        "runpy.run_path(sys.argv[1], run_name='ga10_import_probe'); "
        "print(sys.modules['gpu_route'].__file__)"
    )
    for script in (ROOT / "tools" / "gen_device_rules.py",
                   ROOT / "tools" / "gpu_auto_report.py"):
        result = subprocess.run(
            [sys.executable, "-I", "-c", probe, str(script)],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        assert Path(result.stdout.strip()).resolve() == (ROOT / "gpu_route.py").resolve()
