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
    stdout = _run([str(_executable(build))], cwd=tmp_path, env=_runtime_env_without_python_path(env)).stdout
    assert compare_all_values(stdout) == []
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
    "the Windows path form only: off Windows the shim records no backslash and file(TO_CMAKE_PATH) leaves the "
    "path as it is, so there is nothing to observe. The static gate in tests/test_c_api_sdk_static.py runs on "
    "every OS. / Windows の形のパスだけの門。ほかの OS の shim には \\ が無く、見る物が無い"))
@pytest.mark.parametrize("which", ("path", "visual-studio"))
def test_configure_accepts_the_backslash_paths_the_windows_shim_records(tmp_path, which):
    """A backslash shim configures with the CMake on PATH and with Visual Studio's / \\ 区切りの shim で configure が通る。

    2026-11-30 の実測: Visual Studio 2022 に同梱の CMake 3.31.6 は、shim が渡す ``C:\\...\\fullseye_c_api.cpp`` を
    add_library() で「Invalid character escape」と断って止まった(PyPI の 1.2.0 でも同じ。CMake 4.4.1 は通る)。
    Linux の CI で出なかったのは、パスに ``\\`` が無いから。PATH 上の CMake が 4 系の PC ではそちらの組は直しの
    有無に関わらず通るので、Visual Studio に同梱の CMake でも回す。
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
    version = subprocess.run([cmake, "--version"], capture_output=True, text=True, check=False,
                             timeout=60).stdout.splitlines()[:1]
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
