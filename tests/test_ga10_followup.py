"""GA10 follow-up regression gates / GA10 追補の回帰門。"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _has_optional_torch_guard(source: str) -> bool:
    tree = ast.parse(source)
    return any(
        isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "torch" for target in node.targets)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Attribute)
        and isinstance(node.value.func.value, ast.Name)
        and node.value.func.value.id == "pytest"
        and node.value.func.attr == "importorskip"
        and len(node.value.args) == 1
        and isinstance(node.value.args[0], ast.Constant)
        and node.value.args[0].value == "torch"
        for node in tree.body
    )


# 作業パスの綴りを試験の文字列に直に書かない(手元の絶対パスの門がこのファイル自体を拾う)。
_WORK_ROOT = "C:" + "/dev"


def _changelog_is_anonymous(text: str) -> bool:
    return _WORK_ROOT not in text and "<drive>:/" in text and r"<drive>:\\..." in text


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


def test_ga11_validation_module_guards_optional_torch():
    """torch 未導入なら GA11 モジュールを収集時に skip する / Skip GA11 collection without torch."""
    source = (ROOT / "tests" / "test_ga11_polar_gpu_validation.py").read_text(
        encoding="utf-8"
    )
    assert _has_optional_torch_guard(source)
    assert not _has_optional_torch_guard(source.replace(
        'torch = pytest.importorskip("torch")', "import torch"
    ))


def test_changelog_keeps_historical_drive_examples_anonymous():
    """公開履歴は作業パスでなく一般化したドライブ例を保つ / Keep drive examples generic."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert _changelog_is_anonymous(text)
    assert not _changelog_is_anonymous("最初に " + _WORK_ROOT + " だけを探した。")
