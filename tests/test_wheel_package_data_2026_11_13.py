# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""git で追跡している ``fullseye/`` の実行時データが wheel に入るか(2026-11-13、配布物の検証 S2)。

``fullseye/data/TUNING_CARDS.json`` は v1.1.0 から git で追跡されていたのに pyproject の package-data の列挙に無く、
1.1.0 / 1.1.1 の wheel では MCP の ``fullseye_find_ops`` / ``fullseye_plan`` が毎回 -32603 で落ちた。それまでの門は
**列挙した物だけ**を数えていた(目録・アイコン)ので、列挙から漏れた物には原理的に盲目だった。

ここで見るのは 3 つ:

1. checkout の側: git が追跡する ``fullseye/`` の .py 以外の全部が、package-data の ``"fullseye"`` のどれかに当たる
   (``tools/ci_wheel_check.py`` の ``NOT_SHIPPED`` に理由つきで挙げた物を除く)。wheel を組まずに速く落ちる。
2. checkout の側: package-data に**名前で**挙げた物(glob でない物)は checkout に在る。在りもしない名前は
   黙って空を通す(``data/OP_DEVICE.json`` など 3 つがそうだった)。
3. 門そのもの: ``tools/ci_wheel_check.py --package-data WHEEL`` が、追跡しているファイルの欠けた wheel・
   0 バイトのファイルを持つ wheel を NG(rc 1)にし、全部そろった wheel を OK(rc 0)にする。CI はこれを
   組んだ wheel に対して呼ぶ(``Wheel completeness`` の段)。
"""
from __future__ import annotations

import ast
import fnmatch
import functools
import importlib.util
import os
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "tools" / "ci_wheel_check.py"
#: git が追跡する fullseye/ の .py 以外の床(2026-11-13 の実数は 28)。読み方が壊れて 0 件で緑、を止める。
_FLOOR = 20
#: 現在の実木から見つかる runtime 資産の床(2026-11-22 の実測は 16)。表と検出が一緒に縮むのを止める。
_EXAMPLE_RUNTIME_PATH_FLOOR = 16
_KNOWN_SOURCE_REFERENCES = {
    "examples/data/ai_inspection_recipes_2026_11_08.json",
    "examples/data/ai_inspection_scores_2026_11_08.json",
    "examples/data/fintraffic_sun_2026_09_20.json",
    "examples/data/fp64_emulation_measured_2026_10_05.json",
    "examples/data/hokusai_great_wave_met_dp130155.png",
    "examples/data/ngs_geodetic_benchmarks_2026_09_22.json",
    "examples_3d/_gallery/showcase_turntable_pod.gif",
    "data/fileio_real",
    "data/tum_rgbd_fr1_xyz",
}


@functools.lru_cache(maxsize=1)
def _load_checker_module():
    """cwd / sys.path を変える checker を、呼出し元の状態を戻して読む。"""
    cwd = Path.cwd()
    search_path = sys.path[:]
    try:
        spec = importlib.util.spec_from_file_location("_fullseye_ci_wheel_check", CHECK)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        os.chdir(cwd)
        sys.path[:] = search_path


def test_example_runtime_data_is_discovered_from_example_sources():
    """既知の9参照を床にし、手書き目録だけを数えて0件で緑になる門を断る。"""
    checker = _load_checker_module()
    found = set(checker._example_runtime_paths(str(ROOT)))
    assert len(found) >= _EXAMPLE_RUNTIME_PATH_FLOOR, sorted(found)
    assert _KNOWN_SOURCE_REFERENCES <= found, sorted(_KNOWN_SOURCE_REFERENCES - found)
    classified = set(checker.EXAMPLE_SHIPPED) | set(checker.EXAMPLE_NOT_SHIPPED)
    assert found <= classified, sorted(found - classified)
    reasons = tuple(checker.EXAMPLE_NOT_SHIPPED.values())
    assert reasons
    assert not [reason for reason in reasons if not reason]


def test_example_runtime_data_finds_direct_calls_and_nested_assignments(tmp_path):
    """直接の読取り引数と各制御構文の内側も、作り物の examples 木から見つける。"""
    checker = _load_checker_module()
    examples = tmp_path / "examples"
    data = examples / "data"
    data.mkdir(parents=True)
    expected = {
        "examples/data/direct.json",
        "examples/data/joined.npy",
        "examples/data/try.json",
        "examples/data/with.json",
        "examples/data/for.json",
        "examples/data/while.json",
        "examples/data/match.json",
    }
    for rel in expected:
        path = tmp_path / rel
        path.write_bytes(b"data")
    (examples / "synthetic.py").write_text(
        "from pathlib import Path\n"
        "import os\n"
        "import numpy as np\n"
        "ROOT = Path(__file__).resolve().parent\n"
        "open(ROOT / 'data' / 'direct.json')\n"
        "np.load(os.path.join(ROOT, 'data', 'joined.npy'))\n"
        "try:\n"
        "    TRY_PATH = ROOT / 'data' / 'try.json'\n"
        "except OSError:\n"
        "    pass\n"
        "with open(ROOT / 'data' / 'direct.json'):\n"
        "    WITH_PATH = ROOT / 'data' / 'with.json'\n"
        "for _item in [1]:\n"
        "    FOR_PATH = ROOT / 'data' / 'for.json'\n"
        "while False:\n"
        "    WHILE_PATH = ROOT / 'data' / 'while.json'\n"
        "match 1:\n"
        "    case 1:\n"
        "        MATCH_PATH = ROOT / 'data' / 'match.json'\n",
        encoding="utf-8",
    )
    found = set(checker._example_runtime_paths(str(tmp_path)))
    assert found == expected


@pytest.mark.parametrize(("syntax", "body"), [
    ("try", "try:\n    {call}\nexcept OSError:\n    pass\n"),
    ("with", "with {call}:\n    pass\n"),
    ("for", "for _item in [1]:\n    {call}\n"),
    ("while", "while False:\n    {call}\n"),
    ("match", "match 1:\n    case 1:\n        {call}\n"),
])
def test_wheel_gate_rejects_a_missing_asset_referenced_inside_control_flow(
        tmp_path, monkeypatch, syntax, body):
    """各制御構文内の直書き資産が合成 wheel に無ければ門を閉じる。"""
    checker = _load_checker_module()
    examples = tmp_path / "examples"
    data = examples / "data"
    data.mkdir(parents=True)
    asset = "examples/data/%s.json" % syntax
    (tmp_path / asset).write_bytes(b"data")
    call = "open(ROOT / 'data' / %r)" % (syntax + ".json")
    (examples / "synthetic.py").write_text(
        "from pathlib import Path\n"
        "ROOT = Path(__file__).resolve().parent\n" + body.format(call=call),
        encoding="utf-8",
    )
    wheel = tmp_path / (syntax + ".whl")
    tracked = "fullseye/data/synthetic.json"
    with zipfile.ZipFile(wheel, "w") as zf:
        zf.writestr(tracked, b"{}")
    monkeypatch.setattr(checker, "_tracked_package_files", lambda _repo: [tracked])
    monkeypatch.setattr(checker, "NOT_SHIPPED", {})
    monkeypatch.setattr(checker, "EXAMPLE_SHIPPED", (asset,))
    monkeypatch.setattr(checker, "EXAMPLE_NOT_SHIPPED", {})

    assert checker._package_data(str(wheel), repo=str(tmp_path)) == 1


def _example_runtime_data() -> dict:
    """checker が同梱扱いにした集合から偽 wheel 用の中身を作る。"""
    return {path: b"example-data" for path in _load_checker_module().EXAMPLE_SHIPPED}


def _tracked() -> list:
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--", "fullseye"],
                             capture_output=True, check=True, timeout=120).stdout
    except (OSError, subprocess.SubprocessError) as e:
        pytest.skip("git ls-files が使えない(checkout ではない): %s" % e)
    names = [p for p in out.decode("utf-8").split("\0") if p]
    return sorted(p for p in names if not p.endswith((".py", ".pyc")) and "/__pycache__/" not in p)


def _not_shipped() -> dict:
    """``tools/ci_wheel_check.py`` の ``NOT_SHIPPED``(import すると chdir するので AST で読む)。"""
    tree = ast.parse(CHECK.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "NOT_SHIPPED" for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError("tools/ci_wheel_check.py に NOT_SHIPPED が無い")


def _package_data() -> dict:
    with open(ROOT / "pyproject.toml", "rb") as f:
        return tomllib.load(f)["tool"]["setuptools"]["package-data"]


def _matches(rel: str, pattern: str) -> bool:
    """setuptools の package-data の glob と同じく、``*`` は ``/`` を跨がない(区切りごとに比べる)。"""
    a, b = rel.split("/"), pattern.split("/")
    return len(a) == len(b) and all(fnmatch.fnmatchcase(x, y) for x, y in zip(a, b))


def test_every_tracked_runtime_file_under_fullseye_is_declared_in_package_data():
    tracked = _tracked()
    assert len(tracked) >= _FLOOR, tracked
    globs = _package_data()["fullseye"]
    skip = _not_shipped()
    undeclared = [p for p in tracked if p not in skip
                  and not any(_matches(p[len("fullseye/"):], g) for g in globs)]
    assert not undeclared, ("git で追跡している fullseye/ の実行時データが package-data に無い(wheel に入らない): %s"
                            " —— pyproject の [tool.setuptools.package-data] の \"fullseye\" に足すか、"
                            "同梱しない理由を tools/ci_wheel_check.py の NOT_SHIPPED に書く" % undeclared)
    stale = sorted(p for p in skip if p not in tracked)
    assert not stale, "NOT_SHIPPED に挙げたのに git が追跡していない: %s" % stale


def test_tuning_cards_and_gpu_roster_ship_for_wheel_runtime():
    """S2 の当事者を名指しで固定し、wheel の index が GPU 台帳を読めることを確認する。"""
    globs = _package_data()["fullseye"]
    assert "data/TUNING_CARDS.json" in globs
    assert "data/gpu_required.json" in globs
    assert "fullseye/data/gpu_required.json" not in _not_shipped()
    readers = [p.relative_to(ROOT).as_posix() for p in sorted(ROOT.glob("*.py"))
               if "gpu_required" in p.read_text(encoding="utf-8")]
    assert "gpu_tier_rules.py" in readers, "wheel runtime の gpu_tier_rules.py が正本名簿を読まない: %s" % readers


def test_explicitly_named_package_data_entries_exist_in_the_checkout():
    entries = [(pkg, e) for pkg, globs in _package_data().items() for e in globs
               if not any(ch in e for ch in "*?[")]
    assert len(entries) >= _FLOOR, entries
    absent = ["%s/%s" % (pkg.replace(".", "/"), e) for pkg, e in entries
              if not (ROOT / pkg.replace(".", "/") / e).is_file()]
    assert not absent, "package-data に名前で挙げたのに checkout に無い(列挙は黙って空を通す): %s" % absent


def _wheel(tmp_path: Path, name: str, files: dict) -> Path:
    (tmp_path / name).mkdir()
    whl = tmp_path / name / "fullseye-0.0.0-py3-none-any.whl"
    with zipfile.ZipFile(whl, "w") as zf:
        zf.writestr("fullseye/__init__.py", "")
        for name, data in files.items():
            zf.writestr(name, data)
    return whl


def _gate(whl: Path):
    return subprocess.run([sys.executable, str(CHECK), "--package-data", str(whl)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=300, cwd=str(ROOT),
                          env=dict(os.environ, PYTHONUTF8="1"))


def test_the_wheel_gate_fails_on_a_missing_or_empty_file_and_passes_a_complete_wheel(tmp_path):
    tracked = _tracked()
    assert len(tracked) >= _FLOOR
    want = [p for p in tracked if p not in _not_shipped()]
    full = {**{p: b"{}" for p in want}, **_example_runtime_data()}
    target = "fullseye/data/TUNING_CARDS.json"
    assert target in full

    ok = _gate(_wheel(tmp_path, "ok", full))
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "OK:" in ok.stdout and "%d 件" % len(tracked) in ok.stdout

    miss = _gate(_wheel(tmp_path, "miss", {k: v for k, v in full.items() if k != target}))
    assert miss.returncode == 1 and target in miss.stdout and "NG:" in miss.stdout, miss.stdout + miss.stderr

    empty = _gate(_wheel(tmp_path, "empty", dict(full, **{target: b""})))
    assert empty.returncode == 1 and "0 バイト" in empty.stdout and target in empty.stdout, empty.stdout

    gone = _gate(tmp_path / "no_such.whl")
    assert gone.returncode == 1 and "NG:" in gone.stdout and "Traceback" not in gone.stderr, gone.stdout + gone.stderr


def test_the_wheel_gate_fails_when_an_example_runtime_asset_is_missing(tmp_path):
    """``python -m examples.<name>`` が読む同梱データの欠けを wheel の側で見つける。"""
    tracked = _tracked()
    files = {p: b"{}" for p in tracked if p not in _not_shipped()}
    required = _example_runtime_data()
    complete = _gate(_wheel(tmp_path, "examples_ok", {**files, **required}))
    assert complete.returncode == 0, complete.stdout + complete.stderr
    target = "examples/data/ai_inspection_recipes_2026_11_08.json"
    missing = _gate(_wheel(tmp_path, "examples_missing", {**files, **{k: v for k, v in required.items() if k != target}}))
    assert missing.returncode == 1 and target in missing.stdout and "NG:" in missing.stdout, missing.stdout + missing.stderr
