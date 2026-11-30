"""Consumer-facing source SDK gates / 利用者視点のソース SDK 門。"""
from __future__ import annotations

import os
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import numpy as np
import pytest

import fslib
import fullseye
from fullseye import sdk
from fullseye.sdk import __main__ as sdk_cli

ROOT = Path(__file__).resolve().parents[1]


def _run(args: list[str], *, cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(args, cwd=cwd, env=env, text=True, capture_output=True, check=False, timeout=600)
    if result.returncode:
        raise AssertionError("consumer command failed (exit %d): %r\nstdout:\n%s\nstderr:\n%s" %
                             (result.returncode, args, result.stdout, result.stderr))
    return result


def _config_with_runtime_root(directory: Path, runtime_root: Path) -> Path:
    """Make a consumer Config shim for a selected root / 選んだ root 用 consumer Config。"""
    source, include = sdk.payload_paths()
    config = sdk.package_root() / "sdk" / "cmake" / "fullseyeConfig.cmake"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "fullseyeConfig.cmake").write_text("\n".join((
        "set(fullseye_PYTHON_EXECUTABLE %s)" % sdk_cli._bracket(str(Path(sys.executable).resolve())),
        "set(fullseye_PYTHON_RUNTIME_ROOT %s)" % sdk_cli._bracket(str(runtime_root)),
        "set(fullseye_PYTHON_HOME %s)" % sdk_cli._bracket(str(Path(sys.prefix).resolve())),
        "set(fullseye_SDK_ABI_VERSION %s)" % sdk_cli._bracket(sdk.abi_version()),
        "set(fullseye_SDK_SOURCE_FILE %s)" % sdk_cli._bracket(str(source.resolve())),
        "set(fullseye_SDK_INCLUDE_DIR %s)" % sdk_cli._bracket(str(include.resolve())),
        "include(%s)" % sdk_cli._bracket(str(config.resolve())),
        "",
    )), encoding="utf-8", newline="\n")
    return directory


def _runtime_env_without_python_path(env: dict[str, str]) -> dict[str, str]:
    """Keep Windows system DLL lookup only / Windows の system DLL 検索だけを残す。"""
    if sys.platform != "win32":
        return env
    isolated = env.copy()
    isolated["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")
    return isolated


def _executable(build: Path) -> Path:
    """Return the consumer binary of a single- or multi-config build tree / 単一構成でも複数構成でも実行ファイルを返す。

    Ninja と Makefiles は ``build/`` に、Visual Studio(複数構成のジェネレータ)は ``build/<構成>/`` に置く。
    2026-11-30 の実測: ``build/app.exe`` の決め打ちは、``CMAKE_GENERATOR=Visual Studio 17 2022`` で通ったビルドを
    FileNotFoundError にしていた(試験の側の不具合)。単一構成(Linux の CI)では今までどおり ``build/app`` を返す。
    ``fullseye_runtime.json`` と CPython の DLL は実行ファイルの横に置かれるので、どちらも ``.parent`` から探す。
    """
    name = "app.exe" if sys.platform == "win32" else "app"
    direct = build / name
    if direct.is_file():
        return direct
    nested = sorted(path for path in build.glob("*/" + name) if path.is_file())
    assert len(nested) == 1, (
        "expected the consumer executable at %s or in exactly one configuration directory below it, found %s"
        % (direct, [str(path) for path in nested]))
    return nested[0]


def _detected_compilers(build: Path) -> dict[str, str]:
    """What CMake itself recorded for this build tree / CMake がこのビルドで実際に見つけたコンパイラ。

    CI の job の名前(「MSVC」「MinGW」)は札でしかない。``CMakeFiles/<版>/CMake<言語>Compiler.cmake`` を読む。
    """
    found: dict[str, str] = {}
    for path in sorted((build / "CMakeFiles").glob("*/CMake*Compiler.cmake")):
        text = path.read_text(encoding="utf-8", errors="replace")
        for language, key, value in re.findall(r'set\(CMAKE_(C|CXX)_COMPILER_(ID|VERSION) "([^"]*)"\)', text):
            found["%s_%s" % (language, key)] = value
    return found


def _assert_expected_compiler(build: Path) -> None:
    """Fail when a CI job built with another compiler than it names / 札と違うコンパイラで組んだ job を落とす。

    ``FULLSEYE_EXPECT_CXX_COMPILER_ID``(``MSVC`` / ``GNU`` …)が在るときだけ見る。無ければ何もしない
    (手元と Linux の job の動きは変わらない)。
    """
    expected = os.environ.get("FULLSEYE_EXPECT_CXX_COMPILER_ID")
    if not expected:
        return
    detected = _detected_compilers(build)
    assert detected.get("CXX_ID") == expected, (
        "this run must build with %s, but CMake detected %s" % (expected, detected))
    print("fullseye consumer compiler: %s %s" % (detected["CXX_ID"], detected.get("CXX_VERSION", "?")))


def test_sdk_cli_reports_the_active_python_and_a_complete_config():
    """The Config records build inputs but never bakes a runtime root / build 入力だけを記録する。"""
    result = _run([sys.executable, "-m", "fullseye.sdk", "--cmakedir"], cwd=ROOT)
    cmake_dir = Path(result.stdout.strip())
    config = cmake_dir / "fullseyeConfig.cmake"
    assert config.is_file()
    text = config.read_text(encoding="utf-8")
    assert str(Path(sys.executable).resolve()) in text
    assert str(sdk.package_root().parent) in text
    assert "fullseye_PYTHON_HOME" in text
    assert sdk.abi_version() in text
    assert _run([sys.executable, "-m", "fullseye.sdk", "--python"], cwd=ROOT).stdout.strip() == sys.executable
    assert Path(_run([sys.executable, "-m", "fullseye.sdk", "--includedir"], cwd=ROOT).stdout.strip()).is_dir()


def test_relink_rewrites_a_runtime_manifest_without_running_cmake(tmp_path):
    """Relink updates all portable manifest facts / relink は再 configure なしで manifest を更新する。"""
    target = tmp_path / "app"
    target.mkdir()
    manifest = target / "fullseye_runtime.json"
    assert _run([sys.executable, "-m", "fullseye.sdk", "relink", str(target)], cwd=ROOT).stdout.strip() == str(manifest)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert data["python_executable"] == str(Path(sys.executable).resolve())
    assert data["runtime_root"] == str(sdk.package_root().parent)
    assert data["sdk_abi_version"] == sdk.abi_version()
    assert data["created_at"].endswith("Z")
    assert _run([sys.executable, "-m", "fullseye.sdk", "relink", str(manifest)], cwd=ROOT).returncode == 0


def test_doctor_reports_a_hidden_pybind11_dependency(monkeypatch, capsys):
    """Doctor names pybind11 instead of pretending a native build can work / 不足を明示する。"""
    monkeypatch.setitem(sys.modules, "pybind11", None)
    assert sdk_cli._doctor() == 1
    captured = capsys.readouterr()
    assert "pybind11" in captured.err and "MISSING:" in captured.err


@pytest.mark.parametrize("example", ("hello_cpp", "hello_c"))
def test_external_consumer_uses_default_runtime_and_matches_python(tmp_path, example):
    """Build C and C++ outside the checkout without an env var / 外部 C/C++ consumer 差分門。"""
    cmake = shutil.which("cmake")
    if cmake is None:
        raise AssertionError("CMake is required for the standard C/C++ SDK gate")
    cmake_dir = _run([sys.executable, "-m", "fullseye.sdk", "--cmakedir"], cwd=ROOT).stdout.strip()
    build = tmp_path / example / "build"
    env = os.environ.copy()
    env.pop("FULLSEYE_PYTHON_ROOT", None)
    _run([cmake, "-S", str(ROOT / "examples" / "c_api" / example), "-B", str(build),
          "-Dfullseye_DIR=" + cmake_dir], cwd=tmp_path, env=env)
    _assert_expected_compiler(build)
    _run([cmake, "--build", str(build)], cwd=tmp_path, env=env)
    executable = _executable(build)
    manifest = executable.parent / "fullseye_runtime.json"
    recorded = json.loads(manifest.read_text(encoding="utf-8"))
    assert recorded["runtime_root"] == str(sdk.package_root().parent)
    assert recorded["sdk_abi_version"] == sdk.abi_version()
    run_env = _runtime_env_without_python_path(env)
    if sys.platform == "win32":
        dll = executable.parent / ("python%d%d.dll" % sys.version_info[:2])
        assert dll.is_file(), "CMake must deploy CPython beside the consumer executable"
    actual = _run([str(executable)], cwd=tmp_path, env=run_env).stdout.strip()
    pixels = np.array([[0.0, 0.2, 0.0], [0.2, 1.0, 0.2], [0.0, 0.2, 0.0]])
    expected = float(np.asarray(fullseye.apply(pixels, "gaussian", 0.5, 0.5)).sum())
    fields = dict(part.split("=", 1) for part in actual.split())
    assert fields["result_count"] == "1"
    assert float(fields["output_sum"]) == expected


_ALL_VALUES_H, _ALL_VALUES_W = 12, 16
#: op -> Python の入口 ``fullseye.apply(image, 名前, a, b)`` に渡す (a, b)。C の側(tests/c_api_all_values/main.c)は
#: 同じ値を JSON で渡す(書いていない方は既定の 0.5)。
_ALL_VALUES_OPS = {"registry:gaussian": (0.5, 0.5), "registry:median": (0.3, 0.7),
                   "registry:invert": (0.5, 0.5), "registry:threshold": (0.5, 0.5)}


def _all_values_image() -> np.ndarray:
    """tests/c_api_all_values/main.c と同じ式の入力(12×16、値は 0〜1)。"""
    return np.array([[((row * 37 + column * 101 + row * column * 7) % 256) / 255.0
                      for column in range(_ALL_VALUES_W)] for row in range(_ALL_VALUES_H)], dtype=np.float64)


def compare_all_values(stdout: str) -> list[str]:
    """Compare the all-values consumer's stdout with Python, value by value / C の出力の全値を Python と突き合わせる。

    返すのは食い違いの一覧(空なら一致)。照合の相手は公開の入口 ``fullseye.apply`` で、橋の Python 側の半分は使わない。
    画像はビット列の完全一致に加えて「入力と違うこと」を見る(入力をそのまま返す橋を通さない)。領域は run の一覧と
    マスクの両方を見て、全面でも空でもないことを確かめる。
    """
    image = _all_values_image()
    problems: list[str] = []
    seen: list[str] = []
    rejected = None
    for line in stdout.splitlines():
        fields = dict(part.split("=", 1) for part in line.split() if "=" in part)
        if line.startswith("op="):
            op = fields["op"]
            seen.append(op)
            a, b = _ALL_VALUES_OPS[op]
            expected = np.asarray(fullseye.apply(image.copy(), op.split(":", 1)[1], a, b))
            if fields["kind"] == "image":
                words = fields["data"].split(",")
                shape = (int(fields["h"]), int(fields["w"]))
                if shape != expected.shape or len(words) != expected.size or expected.dtype != np.float64:
                    problems.append("%s: shape %s with %d values, Python has %s %s"
                                    % (op, shape, len(words), expected.shape, expected.dtype))
                    continue
                actual = np.array([int(word, 16) for word in words], dtype=np.uint64).reshape(shape)
                wanted = np.ascontiguousarray(expected).view(np.uint64)
                differing = int(np.count_nonzero(actual != wanted))
                if differing:
                    problems.append("%s: %d of %d values differ from Python in their bits" % (op, differing, actual.size))
                if np.array_equal(actual.view(np.float64), image):
                    problems.append("%s: the output equals the input (nothing was filtered)" % op)
            elif fields["kind"] == "region":
                runs = [tuple(int(value) for value in run.split(":")) for run in fields["runs"].split(",") if run]
                mask = np.zeros(image.shape, dtype=bool)
                for row, begin, end in runs:
                    mask[row, begin:end] = True
                wanted_mask = expected > 0.5
                wanted_runs = [tuple(int(value) for value in run) for run in fslib.Region(wanted_mask).runs()]
                if not np.array_equal(mask, wanted_mask):
                    problems.append("%s: the region covers other pixels than Python's" % op)
                if runs != wanted_runs:
                    problems.append("%s: the run list differs from Python's" % op)
                if not 0 < int(mask.sum()) < mask.size:
                    problems.append("%s: the region is empty or full (%d pixels)" % (op, int(mask.sum())))
            else:
                problems.append("%s: unexpected kind %s" % (op, fields["kind"]))
        elif line.startswith("reject"):
            rejected = fields
    if sorted(seen) != sorted(_ALL_VALUES_OPS):
        problems.append("operators in the output: %s, expected each of %s once" % (seen, sorted(_ALL_VALUES_OPS)))
    if rejected != {"unknown_op": "1", "bad_params": "1"}:
        problems.append("the unknown operator / unknown parameter were not rejected with their own status: %s" % rejected)
    return problems


def test_c_consumer_matches_python_on_every_value_of_ops_that_change_the_image(tmp_path):
    """C で得た全値が Python と一致する(出力が入力と違う op で) / every value from C equals Python's.

    2026-11-30 の実測の報告: 上の試験の期待値 ``output_sum == 1.8`` は入力の総和と同じ値なので、フィルタを通さず
    入力を返す橋でも通る。ここでは gaussian・median・invert の全画素のビット列と、threshold の run の一覧を照合する。
    """
    cmake = shutil.which("cmake")
    if cmake is None:
        raise AssertionError("CMake is required for the standard C/C++ SDK gate")
    cmake_dir = _run([sys.executable, "-m", "fullseye.sdk", "--cmakedir"], cwd=ROOT).stdout.strip()
    build = tmp_path / "all-values" / "build"
    env = os.environ.copy()
    env.pop("FULLSEYE_PYTHON_ROOT", None)
    _run([cmake, "-S", str(ROOT / "tests" / "c_api_all_values"), "-B", str(build),
          "-Dfullseye_DIR=" + cmake_dir], cwd=tmp_path, env=env)
    _assert_expected_compiler(build)
    _run([cmake, "--build", str(build)], cwd=tmp_path, env=env)
    ran = _run([str(_executable(build))], cwd=tmp_path, env=_runtime_env_without_python_path(env))
    stdout = ran.stdout
    assert compare_all_values(stdout) == []
    # 2026-11-30(PR #384 の windows-2022 の CI): venv に入れた fullseye を C から動かすと、埋め込んだ Python が venv の
    # site-packages を読まず `No module named 'numpy'` で落ちた(手元では素の Python の numpy が隠していた)。
    # ビルドを設定した Python が venv の物なら、ブリッジはその venv を使ったと stderr に書く。素の Python なら書かない。
    venv_line = "Fullseye runtime: venv: "
    if sys.prefix != sys.base_prefix:
        lines = [line for line in ran.stderr.splitlines() if line.startswith(venv_line)]
        assert len(lines) == 1, ran.stderr
        assert os.path.normcase(os.path.abspath(lines[0][len(venv_line):])) == os.path.normcase(os.path.abspath(sys.prefix)), lines
    else:
        assert venv_line not in ran.stderr, ran.stderr
    # 照合そのものが利くこと: 1 ビットの違い・入力そのまま・op の欠け・断られなかった呼び出しを、どれも食い違いと言う
    lines = stdout.splitlines()
    assert len(lines) == len(_ALL_VALUES_OPS) + 1, lines
    gaussian = next(line for line in lines if line.startswith("op=registry:gaussian "))
    head, data = gaussian.rsplit("data=", 1)
    words = data.split(",")
    flipped = ["%016x" % (int(words[0], 16) ^ 1)] + words[1:]
    one_bit = stdout.replace(gaussian, head + "data=" + ",".join(flipped))
    assert compare_all_values(one_bit) == ["registry:gaussian: 1 of %d values differ from Python in their bits" % len(words)]
    identity = ",".join("%016x" % int(word) for word in _all_values_image().view(np.uint64).ravel())
    passthrough = compare_all_values(stdout.replace(gaussian, head + "data=" + identity))
    assert len(passthrough) == 2 and passthrough[1] == "registry:gaussian: the output equals the input (nothing was filtered)", (
        passthrough)
    missing = compare_all_values("\n".join(line for line in lines if line != gaussian))
    assert len(missing) == 1 and missing[0].startswith("operators in the output: "), missing
    unrejected = compare_all_values(stdout.replace("unknown_op=1", "unknown_op=0"))
    assert len(unrejected) == 1 and unrejected[0].startswith("the unknown operator / unknown parameter were not rejected"), (
        unrejected)


def test_the_executable_is_found_in_single_and_multi_configuration_build_trees(tmp_path):
    """``_executable`` を、偽のビルドの配置で確かめる(どの OS でも走る) / the lookup on mock build trees.

    複数構成の配置(``build/<構成>/app``)を実際に作るのは Visual Studio のジェネレータだけで、それを回すのは CI の
    Windows の MSVC の脚 1 つ。2026-11-30 の独立レビューで、探し方を ``*/*/*/`` に壊した写しが、既定のジェネレータ
    (単一構成)の試験では緑のままだった。ここでは配置を手で作って、探し方そのものを見る。
    """
    name = "app.exe" if sys.platform == "win32" else "app"

    def tree(label: str, *places: str) -> Path:
        build = tmp_path / label
        (build / "CMakeFiles" / "4.4.1").mkdir(parents=True)            # 実行ファイルの無い、隣のフォルダ
        for place in places:
            (build / place).mkdir(parents=True, exist_ok=True)
            (build / place / name).write_bytes(b"")
        return build

    single = tree("single", ".")
    assert _executable(single) == single / name
    multi = tree("multi", "Release")
    assert _executable(multi) == multi / "Release" / name
    debug = tree("debug", "Debug")
    assert _executable(debug) == debug / "Debug" / name
    # 単一構成の置き場に在れば、そちらを返す(構成のフォルダは見ない)
    both = tree("both", ".", "Release")
    assert _executable(both) == both / name
    # 2 つの構成が並ぶと 1 つに決められない。1 段より深い所は探さない。無ければ失敗(どれも黙って別の物を返さない)
    for label, places in (("two", ("Debug", "Release")), ("deep", ("x64/Release",)), ("deeper", ("a/b/c",)), ("none", ())):
        with pytest.raises(AssertionError, match="exactly one configuration directory"):
            _executable(tree(label, *places))
    # 実行ファイルの名前のフォルダは、実行ファイルではない
    folder = tree("folder")
    (folder / "Release" / name).mkdir(parents=True)
    with pytest.raises(AssertionError, match="exactly one configuration directory"):
        _executable(folder)


def test_the_all_values_gate_covers_the_four_operators_the_guide_names():
    """全値の試験が見る op は、文書が名前を挙げる 4 つ / the four operators are pinned here, apart from main.c.

    全値の試験は、C の側(tests/c_api_all_values/main.c)が出した op と、この試験の表 ``_ALL_VALUES_OPS`` を突き合わせる。
    2026-11-30 の独立レビュー: invert を main.c と表の両方から抜くと、突き合わせは合ったまま緑になった。
    op の名前は、ここに 3 つ目の写しとして書き下す(表からも main.c からも作らない)。docs/C_API.md は同じ 4 つを
    「全値がビット単位で一致した」と書いている。
    """
    fixed = ["registry:gaussian", "registry:invert", "registry:median", "registry:threshold"]
    assert sorted(_ALL_VALUES_OPS) == fixed
    main_c = (ROOT / "tests" / "c_api_all_values" / "main.c").read_text(encoding="utf-8")
    assert sorted(re.findall(r'run_op\(runtime, &image, "(registry:[a-z_0-9]+)"', main_c)) == fixed
    guide = (ROOT / "docs" / "C_API.md").read_text(encoding="utf-8")
    assert "gaussian・median・invert・threshold の出力の全値" in guide
    assert "every output value of gaussian, median, invert and threshold matched Python bit for bit" in guide


def _cmake_version(cmake: str) -> tuple[int, ...]:
    """The version ``cmake --version`` prints / ``cmake --version`` の版(``3.31.6-msvc6`` なら ``(3, 31, 6)``)。"""
    first = subprocess.run([cmake, "--version"], capture_output=True, text=True, check=False,
                           timeout=60).stdout.splitlines()[:1]
    found = re.match(r"cmake version (\d+)\.(\d+)\.(\d+)", first[0]) if first else None
    assert found, "could not read the version of %s: %r" % (cmake, first)
    return tuple(int(part) for part in found.groups())


def _config_path_conversion_commands() -> str:
    """The Config's path-conversion commands / Config の「パスを直す」所の命令(注記を除く)。

    必須の変数の確認(最上位の ``endforeach()``)の後から、ソースの存在確認(``if(NOT EXISTS …``)の手前まで。
    その間に在る命令を、形を問わず全部取る(``file(TO_CMAKE_PATH)`` に戻した写しでも、その命令が実行される)。
    """
    config = (sdk.package_root() / "sdk" / "cmake" / "fullseyeConfig.cmake").read_text(encoding="utf-8")
    _head, found, rest = config.partition("\nendforeach()\n")
    block, found_end, _tail = rest.partition('\nif(NOT EXISTS "${fullseye_SDK_SOURCE_FILE}"')
    assert found and found_end, "the two anchors around the path conversion are not in the Config"
    code = [line for line in block.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    assert code, "the Config has no command between the required-variable check and the payload check"
    return "\n".join(code)


def run_path_conversion(cmake: str, work: Path, commands: str, *, windows_host: bool, source: str,
                        include: str) -> dict[str, tuple[int, str]]:
    """Run only the conversion commands in CMake's script mode / 変換の命令だけを CMake の script mode で実行する。

    ``CMAKE_HOST_WIN32`` は普通の変数なので、実行の前に置き換えて「Windows のホスト」と「そうでないホスト」の両方を
    どの OS の上でも通す。返すのは ``{"SOURCE": (リストの要素数, 値), "INCLUDE": (…)}``。
    """
    work.mkdir(parents=True, exist_ok=True)
    script = work / "convert.cmake"
    script.write_text("\n".join((
        "set(fullseye_SDK_SOURCE_FILE %s)" % sdk_cli._bracket(source),
        "set(fullseye_SDK_INCLUDE_DIR %s)" % sdk_cli._bracket(include),
        "set(CMAKE_HOST_WIN32 %s)" % ("1" if windows_host else '""'),
        commands,
        "list(LENGTH fullseye_SDK_SOURCE_FILE _fullseye_n_source)",
        "list(LENGTH fullseye_SDK_INCLUDE_DIR _fullseye_n_include)",
        'message(STATUS "SOURCE[${_fullseye_n_source}]=${fullseye_SDK_SOURCE_FILE}")',
        'message(STATUS "INCLUDE[${_fullseye_n_include}]=${fullseye_SDK_INCLUDE_DIR}")',
        "",
    )), encoding="utf-8", newline="\n")
    done = subprocess.run([cmake, "-P", str(script)], cwd=work, text=True, capture_output=True, check=False, timeout=120)
    assert done.returncode == 0, "cmake -P stopped (exit %d):\n%s\n%s" % (done.returncode, done.stdout, done.stderr)
    found = re.findall(r"^-- (SOURCE|INCLUDE)\[(\d+)\]=(.*)$", done.stdout + "\n" + done.stderr, flags=re.M)
    assert sorted(key for key, _count, _value in found) == ["INCLUDE", "SOURCE"], (done.stdout, done.stderr)
    return {key: (int(count), value) for key, count, value in found}


#: Windows 以外の形のパス: 「:」と「\」と空白を名前に含む(どれも Linux・macOS ではファイル名に使える字)。
_POSIX_PAYLOAD = "/opt/py:3.11/odd\\name dir/site-packages/fullseye/sdk"
#: Windows の形のパス(shim が記録する綴り)。
_WINDOWS_PAYLOAD = "C:\\Program Files\\Py 3.11\\Lib\\site-packages\\fullseye\\sdk"


@pytest.mark.parametrize("windows_host", (False, True), ids=("other-host", "windows-host"))
def test_the_config_converts_backslashes_on_a_windows_host_only_and_never_splits_a_path(tmp_path, windows_host):
    """The conversion commands, run by CMake: a Windows host gets ``/``, any other host keeps the path byte for byte.

    2026-11-30 の独立レビュー: 最初の直し ``file(TO_CMAKE_PATH)`` は、Windows 以外で導入先の ``:`` を区切りとして割り
    (2 要素のリストになり、直後の存在確認で「payload is missing」)、``\\`` を含む名前も書き換える。Windows の不具合の
    直しが、ほかの OS の挙動を変えていた。ここでは Config の変換の命令だけを取り出して CMake に実行させる:

    * Windows でないホスト: ``:`` も ``\\`` も空白もそのまま、要素は 1 つ(Linux の CI では、これが本物のホスト)。
    * Windows のホスト: ``\\`` だけが ``/`` になり、``:`` はそのまま、要素は 1 つ(Windows の CI では、これが本物)。

    本物でない側は ``CMAKE_HOST_WIN32`` を置き換えて通す。これは命令の分岐を見る門で、``:`` を含む導入先からの
    configure とビルドの全体を Linux で回した物ではない(その実走は、どの CI にも手元にも無い)。
    """
    cmake = shutil.which("cmake")
    if cmake is None:
        raise AssertionError("CMake is required for the standard C/C++ SDK gate")
    commands = _config_path_conversion_commands()
    for label, payload, separator in (("posix", _POSIX_PAYLOAD, "/"), ("windows", _WINDOWS_PAYLOAD, "\\")):
        source = payload + separator + "src" + separator + "fullseye_c_api.cpp"
        include = payload + separator + "include"
        got = run_path_conversion(cmake, tmp_path / label, commands, windows_host=windows_host, source=source,
                                  include=include)
        wanted = (source.replace("\\", "/"), include.replace("\\", "/")) if windows_host else (source, include)
        assert got == {"SOURCE": (1, wanted[0]), "INCLUDE": (1, wanted[1])}, (label, got)
        assert ":" in got["SOURCE"][1] and ":" in got["INCLUDE"][1], "the ':' of the path must survive"


def _visual_studio_cmake() -> Path | None:
    """The CMake that ships inside Visual Studio, if any / Visual Studio に同梱の CMake(在れば)。

    Visual Studio 2022 17.14 の同梱は 3.31 系で、``\\`` 区切りのパスを add_library() が断る版に当たる。場所は
    vswhere(既定の場所)に聞く。見つからなければ None。
    """
    base = os.environ.get("ProgramFiles(x86)") or os.environ.get("ProgramFiles") or ""
    vswhere = Path(base) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not base or not vswhere.is_file():
        return None
    listed = subprocess.run([str(vswhere), "-products", "*", "-property", "installationPath", "-utf8", "-nologo"],
                            capture_output=True, text=True, encoding="utf-8", check=False, timeout=60)
    for root in listed.stdout.splitlines():
        candidate = (Path(root.strip()) / "Common7" / "IDE" / "CommonExtensions" / "Microsoft" / "CMake" / "CMake"
                     / "bin" / "cmake.exe")
        if root.strip() and candidate.is_file():
            return candidate
    return None


def configure_from_a_native_path_shim(cmake: str, config: Path, work: Path) -> subprocess.CompletedProcess[str]:
    """Configure hello_c through a shim that records native (backslash) paths / OS の形のパスの shim から configure する。

    *config* は shim が include する Config(本物は ``fullseye/sdk/cmake/fullseyeConfig.cmake``)。直しを外した写しを
    渡すと、4.0 より前の CMake では止まる —— この試験が利くことは、そうやって確かめてある。
    """
    source, include = sdk.payload_paths()
    native_source = str(source.resolve())
    assert "\\" in native_source, "the shim must record a backslash path for this gate to mean anything"
    shim = work / "native-path-config"
    shim.mkdir(parents=True)
    (shim / "fullseyeConfig.cmake").write_text("\n".join((
        "set(fullseye_PYTHON_EXECUTABLE %s)" % sdk_cli._bracket(str(Path(sys.executable).resolve())),
        "set(fullseye_PYTHON_RUNTIME_ROOT %s)" % sdk_cli._bracket(str(sdk.package_root().parent)),
        "set(fullseye_PYTHON_HOME %s)" % sdk_cli._bracket(str(Path(sys.base_prefix).resolve())),
        "set(fullseye_SDK_ABI_VERSION %s)" % sdk_cli._bracket(sdk.abi_version()),
        "set(fullseye_SDK_SOURCE_FILE %s)" % sdk_cli._bracket(native_source),
        "set(fullseye_SDK_INCLUDE_DIR %s)" % sdk_cli._bracket(str(include.resolve())),
        "include(%s)" % sdk_cli._bracket(str(config.resolve())),
        "",
    )), encoding="utf-8", newline="\n")
    env = os.environ.copy()
    env.pop("FULLSEYE_PYTHON_ROOT", None)
    return subprocess.run([cmake, "-S", str(ROOT / "examples" / "c_api" / "hello_c"), "-B", str(work / "build"),
                           "-Dfullseye_DIR=" + str(shim)], cwd=work, env=env, text=True, capture_output=True,
                          check=False, timeout=600)


@pytest.mark.skipif(sys.platform != "win32", reason=(
    "the Windows path form only: off Windows the shim records no backslash and the Config converts nothing, "
    "so there is nothing to observe. The static gate in tests/test_c_api_sdk_static.py and the script-mode gate "
    "above run on every OS; this one runs in the Windows job of c-api-natural.yml. / Windows の形のパスだけの門。"
    "ほかの OS の shim には \\ が無く、見る物が無い(CI では c-api-natural.yml の Windows の job が回す)"))
@pytest.mark.parametrize("which", ("path", "visual-studio"))
def test_configure_accepts_the_backslash_paths_the_windows_shim_records(tmp_path, which):
    """A backslash shim configures with the CMake on PATH and with Visual Studio's / \\ 区切りの shim で configure が通る。

    2026-11-30 の実測: Visual Studio 2022 に同梱の CMake 3.31.6 は、shim が渡す ``C:\\...\\fullseye_c_api.cpp`` を
    add_library() で「Invalid character escape」と断って止まった(PyPI の 1.2.0 でも同じ。CMake 4.4.1 は通る)。
    Linux の CI で出なかったのは、パスに ``\\`` が無いから。PATH 上の CMake が 4 系の PC ではそちらの組は直しの
    有無に関わらず通るので、Visual Studio に同梱の CMake でも回す。

    2026-11-30 の独立レビュー: CI のランナーの CMake が 4 系だけなら、この門は直しを消しても緑のまま(空振り)。
    だから使った CMake の版を出力に出し(``-s`` で CI のログに残る)、``FULLSEYE_EXPECT_CMAKE_BEFORE_4=1`` が在る
    とき(CI の Windows の job)は、その版が 4.0 より前でなければ失敗にする。ランナーの CMake が 4 系に上がったら、
    黙って素通りせずにここで落ちる(そのときは、4.0 より前の CMake を job に用意する)。
    """
    if which == "path":
        cmake = shutil.which("cmake")
        if cmake is None:
            raise AssertionError("CMake is required for the standard C/C++ SDK gate")
    else:
        bundled = _visual_studio_cmake()
        if bundled is None:
            pytest.skip("no CMake bundled with a Visual Studio installation was found through vswhere / "
                        "Visual Studio に同梱の CMake が見つからない")
        cmake = str(bundled)
    version = _cmake_version(cmake)
    print("fullseye backslash-shim cmake (%s): %s at %s" % (which, ".".join(str(part) for part in version), cmake))
    if os.environ.get("FULLSEYE_EXPECT_CMAKE_BEFORE_4") == "1":
        assert version < (4, 0), (
            "this run must exercise the backslash fix with a CMake older than 4.0 (the versions that stopped), but "
            "the %s CMake is %s at %s. A CMake 4.x passes with or without the fix, so this gate would prove nothing; "
            "give the job a CMake older than 4.0." % (which, ".".join(str(part) for part in version), cmake))
    config = sdk.package_root() / "sdk" / "cmake" / "fullseyeConfig.cmake"
    result = configure_from_a_native_path_shim(cmake, config, tmp_path)
    assert result.returncode == 0, "configure stopped with %s (%s):\n%s\n%s" % (cmake, version, result.stdout, result.stderr)
    assert "Invalid character escape" not in result.stdout + result.stderr
    assert (tmp_path / "build" / "CMakeCache.txt").is_file()


def test_cpp_saved_pipeline_reloads_replaced_studio_json_without_rebuilding(tmp_path):
    """The same executable follows a replacement Studio save / JSON 差し替えで答えが変わる門。"""
    cmake = shutil.which("cmake")
    if cmake is None:
        raise AssertionError("CMake is required for the standard C/C++ SDK gate")
    cmake_dir = _run([sys.executable, "-m", "fullseye.sdk", "--cmakedir"], cwd=ROOT).stdout.strip()
    build = tmp_path / "hello-pipeline" / "build"
    env = os.environ.copy()
    env.pop("FULLSEYE_PYTHON_ROOT", None)
    _run([cmake, "-S", str(ROOT / "examples" / "c_api" / "hello_pipeline"), "-B", str(build),
          "-Dfullseye_DIR=" + cmake_dir], cwd=tmp_path, env=env)
    _run([cmake, "--build", str(build)], cwd=tmp_path, env=env)
    executable = _executable(build)
    pipeline_path = build / "inspect.json"
    pixels = np.array([[0.0, 0.2, 0.0], [0.2, 1.0, 0.2], [0.0, 0.2, 0.0]], dtype=np.float64)

    def run_same_binary() -> tuple[dict[str, str], int]:
        text = _run([str(executable)], cwd=build, env=_runtime_env_without_python_path(env)).stdout.strip()
        fields = dict(part.split("=", 1) for part in text.split())
        expected = fullseye.load_pipeline(pipeline_path).run(pixels.copy())
        return fields, len(fslib.Region(np.asarray(expected) > 0.5).runs())

    first, first_python = run_same_binary()
    assert first["input"] == "image" and first["output"] == "result"
    assert int(first["run_count"]) == first_python
    document = json.loads(pipeline_path.read_text(encoding="utf-8"))
    document["stages"][0][1] = 0.1
    pipeline_path.write_text(json.dumps(document), encoding="utf-8")
    second, second_python = run_same_binary()
    assert int(second["run_count"]) == second_python
    assert second["run_count"] != first["run_count"]


def test_external_consumer_uses_a_non_ascii_runtime_root(tmp_path):
    """The Config passes a Japanese UTF-8 path byte-for-byte / 日本語・空白 path の門。"""
    cmake = shutil.which("cmake")
    if cmake is None:
        raise AssertionError("CMake is required for the standard C/C++ SDK gate")
    unicode_root = tmp_path / "日本語 runtime root"
    if sys.platform == "win32":
        created = subprocess.run(["cmd", "/c", "mklink", "/J", str(unicode_root), str(ROOT)],
                                 text=True, capture_output=True, timeout=30)
        assert created.returncode == 0, created.stderr
    else:
        unicode_root.symlink_to(ROOT, target_is_directory=True)
    cmake_dir = _config_with_runtime_root(tmp_path / "unicode-config", unicode_root)
    build = tmp_path / "unicode-consumer" / "build"
    env = os.environ.copy()
    env.pop("FULLSEYE_PYTHON_ROOT", None)
    if sys.platform != "win32":
        # The runtime root must remain UTF-8 even when a service starts under
        # the portable POSIX C locale. / POSIX C locale でも UTF-8 root を保つ。
        env["LC_ALL"] = "C"
        env["LANG"] = "C"
    _run([cmake, "-S", str(ROOT / "examples" / "c_api" / "hello_cpp"), "-B", str(build),
          "-Dfullseye_DIR=" + str(cmake_dir)], cwd=tmp_path, env=env)
    _run([cmake, "--build", str(build)], cwd=tmp_path, env=env)
    executable = _executable(build)
    assert "result_count=1" in _run([str(executable)], cwd=tmp_path,
                                      env=_runtime_env_without_python_path(env)).stdout


def test_moved_runtime_root_is_repaired_by_relink_without_rebuilding(tmp_path):
    """A moved venv is repaired by relink alone / 移動済み venv は relink だけで直る。"""
    cmake = shutil.which("cmake")
    if cmake is None:
        raise AssertionError("CMake is required for the standard C/C++ SDK gate")
    cmake_dir = _config_with_runtime_root(tmp_path / "moved-config", tmp_path / "moved environment")
    build = tmp_path / "moved-consumer" / "build"
    env = os.environ.copy()
    env.pop("FULLSEYE_PYTHON_ROOT", None)
    _run([cmake, "-S", str(ROOT / "examples" / "c_api" / "hello_cpp"), "-B", str(build),
          "-Dfullseye_DIR=" + str(cmake_dir)], cwd=tmp_path, env=env)
    _run([cmake, "--build", str(build)], cwd=tmp_path, env=env)
    executable = _executable(build)
    manifest = executable.parent / "fullseye_runtime.json"
    assert json.loads(manifest.read_text(encoding="utf-8"))["runtime_root"] != str(sdk.package_root().parent)
    # This changes only the sidecar: no CMake configure/build invocation follows.
    _run([sys.executable, "-m", "fullseye.sdk", "relink", str(executable.parent)], cwd=ROOT)
    assert json.loads(manifest.read_text(encoding="utf-8"))["runtime_root"] == str(sdk.package_root().parent)
    assert "result_count=1" in _run([str(executable)], cwd=tmp_path,
                                      env=_runtime_env_without_python_path(env)).stdout


def test_missing_manifest_uses_environment_and_abi_mismatch_is_rejected(tmp_path):
    """Deleted sidecars fall back; a wrong ABI sidecar is never selected / 消去後探索と ABI 不一致拒否。"""
    cmake = shutil.which("cmake")
    if cmake is None:
        raise AssertionError("CMake is required for the standard C/C++ SDK gate")
    cmake_dir = _run([sys.executable, "-m", "fullseye.sdk", "--cmakedir"], cwd=ROOT).stdout.strip()
    build = tmp_path / "automatic" / "build"
    env = os.environ.copy()
    env.pop("FULLSEYE_PYTHON_ROOT", None)
    _run([cmake, "-S", str(ROOT / "examples" / "c_api" / "hello_cpp"), "-B", str(build),
          "-Dfullseye_DIR=" + cmake_dir], cwd=tmp_path, env=env)
    _run([cmake, "--build", str(build)], cwd=tmp_path, env=env)
    executable = _executable(build)
    manifest = executable.parent / "fullseye_runtime.json"
    manifest.unlink()
    automatic = _runtime_env_without_python_path(env)
    automatic["FULLSEYE_PYTHON_ROOT"] = str(sdk.package_root().parent)
    automatic["VIRTUAL_ENV"] = str(Path(sys.prefix).resolve())
    result = _run([str(executable)], cwd=tmp_path, env=automatic)
    assert "result_count=1" in result.stdout
    assert "FULLSEYE_PYTHON_ROOT" in result.stderr
    data = {
        "python_executable": str(Path(sys.executable).resolve()),
        "python_home": str(Path(sys.prefix).resolve()),
        "runtime_root": str(sdk.package_root().parent),
        "sdk_abi_version": "999.0",
        "created_at": "2026-11-24T00:00:00Z",
    }
    manifest.write_text(json.dumps(data), encoding="utf-8")
    result = _run([str(executable)], cwd=tmp_path, env=automatic)
    assert "result_count=1" in result.stdout
    assert "FULLSEYE_PYTHON_ROOT" in result.stderr
    assert "adjacent fullseye_runtime.json" not in result.stderr


def test_missing_every_candidate_explains_what_happened_and_how_to_fix(tmp_path):
    """The C error gives attempts and paste-ready repairs / C の失敗は探索履歴と修復コマンドを返す。"""
    cmake = shutil.which("cmake")
    if cmake is None:
        raise AssertionError("CMake is required for the standard C/C++ SDK gate")
    cmake_dir = _run([sys.executable, "-m", "fullseye.sdk", "--cmakedir"], cwd=ROOT).stdout.strip()
    build = tmp_path / "failure" / "build"
    env = os.environ.copy()
    _run([cmake, "-S", str(ROOT / "examples" / "c_api" / "hello_cpp"), "-B", str(build),
          "-Dfullseye_DIR=" + cmake_dir], cwd=tmp_path, env=env)
    _run([cmake, "--build", str(build)], cwd=tmp_path, env=env)
    executable = _executable(build)
    manifest = executable.parent / "fullseye_runtime.json"
    manifest.write_text(json.dumps({"runtime_root": str(tmp_path / "gone"), "sdk_abi_version": "0.2"}),
                        encoding="utf-8")
    failed = _runtime_env_without_python_path(env)
    failed["FULLSEYE_PYTHON_ROOT"] = str(tmp_path / "no-fullseye")
    failed["VIRTUAL_ENV"] = str(tmp_path / "no-venv")
    failed["CONDA_PREFIX"] = str(tmp_path / "no-conda")
    result = subprocess.run([str(executable)], cwd=tmp_path,
                            env=failed, text=True, capture_output=True, check=False, timeout=120)
    assert result.returncode != 0
    for text in ("FS_E_NO_PYTHON", "Tried:", "FULLSEYE_PYTHON_ROOT", "fullseye_runtime.json",
                 "Fix in PowerShell:", "py -3.11 -m pip install fullseye",
                 "py -3.11 -m fullseye.sdk relink .\\build", "Fix in bash:",
                 "python3 -m fullseye.sdk relink ./build"):
        assert text in result.stderr
