# Fullseye C/C++ SDK

The pybind11 C SDK is first published as ABI 0.2 and extended compatibly in
ABI 0.3. It is a development SDK: set
`fs_init_options_t.runtime_root` (with `runtime_root_bytes` for 0.2) or
`FULLSEYE_PYTHON_ROOT` to an environment containing the `fullseye` package.

| Surface | Version | Result lifetime |
| --- | --- | --- |
| `fullseye_abi.h` public L1 contract | published 0.1 | Each function's declared opaque handle |
| `fs_runtime_create`, `fs_find_ops_json`, `fs_call`, and pointer accessors | C SDK 0.2 | `fs_result_t *`, released by `fs_result_release` |
| `fs_find_ops_json_n`, `fs_call_id_n`, and ID accessors | C SDK 0.2 | `fs_result_id_t`, released by `fs_result_release_n` |
| `fs_input_n_t` contour/points tail and coordinate result accessors | C SDK 0.3 | Borrowed coordinate views, valid until `fs_result_release_n` |

<a id="compilers"></a>

## 対応コンパイラと確認の状況 / Compilers and how each was checked

SDK は pybind11 で **CPython 3.11 を利用側のプロセスに埋め込む**。DLL は配らず、利用者のコンパイラが
ブリッジをビルドする。だから「どのコンパイラで実際に確かめたか」を、確かめ方と一緒に書く。
**この表に版が無い組み合わせは、確かめていない**(CI の行は除く。CI の行はランナーに入っている版で回り、版は job の
ログに出る)。

| 環境 / Platform | コンパイラ / Compiler | CMake とジェネレータ / CMake and generator | 確かめ方 / How it was checked |
| --- | --- | --- | --- |
| Linux(ubuntu-latest) | GCC(ランナーの既定) | ランナーの CMake、既定のジェネレータ | **CI**(`.github/workflows/c-api-natural.yml`)が push と PR のたびに `hello_c`・`hello_cpp`・`hello_pipeline` をビルド・実行し、Python と照合する / built, run and compared with Python by CI on every push and pull request |
| Windows Server 2022(`windows-2022` のランナー) | MSVC(Visual Studio 2022)と MinGW-w64 gcc(どちらもランナーに入っている版) | ランナーの CMake(4.0 より前)、`Visual Studio 17 2022` と `MinGW Makefiles` | **CI**(同じ workflow)が push と PR のたびに、Linux と同じ利用側の試験でビルド・実行し、Python と照合する / built, run and compared with Python by CI on every push and pull request |
| Windows 11 x64 | MSVC 19.38.33145(Visual Studio 2022 17.14、toolset 14.38) | CMake 4.4.1、`Visual Studio 17 2022`(Release と Debug) | **実測 2026-11-30、1 台**: `hello_c`・`hello_cpp` をビルド・実行し、出力が Python と一致 / measured on one PC |
| Windows 11 x64 | MSVC 19.44.35228(Build Tools 2022 17.14、toolset 14.44) | CMake 4.4.1、Ninja + `vcvars64` と `Visual Studio 17 2022`(Release と Debug) | 同上 / same |
| Windows 11 x64 | MinGW-w64 gcc 16.1.0(WinLibs、POSIX スレッド・UCRT・SEH) | CMake 4.4.1、`MinGW Makefiles`(既定・Release・Debug)と Ninja | 同上。ソースにも CMake にも手を入れていない / same, with no change to the sources or the CMake files |
| Windows 11 x64(参考 / for reference) | clang-cl・clang++ 22.1.8(`x86_64-pc-windows-msvc`) | CMake 4.4.1、Ninja + `vcvars64`、Release | 同じ日に 1 回通った(非推奨の警告が出る)。継続しては見ていない / passed once on the same day with deprecation warnings; not watched |

- **実測の条件**: Windows 11 Pro x64、CPython 3.11.9 x64(python.org のインストーラ)、Fullseye 1.2.0(SDK ABI 0.3)、
  pybind11 2.13.6、numpy 2.4.6、CMake 4.4.1(WinLibs に同梱の物。Kitware の配布物では測っていない)。
  PyPI の wheel 1.2.0 に入っている SDK のファイルでも同じ結果だった(依存の導入は除く)。
- **一致の中身**: `hello_c`・`hello_cpp` の出力(`result_count=1 output_sum=1.8`)が、Python の `fullseye.apply` の
  結果と厳密に一致。加えて、gaussian・median・invert・threshold の出力の全値が、C からも C++ からも Python と
  ビット単位で一致した(12×16 の画像)。
- **Windows の CI の job**: 同じ workflow が、push と PR のたびに `windows-2022` のランナーでも同じ利用側の試験を回し、
  ビルド・実行して Python と照合する(2026-11-30 に追加。MSVC = `Visual Studio 17 2022` のジェネレータ、ランナーに
  入っている MinGW-w64 の gcc = `MinGW Makefiles`。Fullseye は venv に入れる)。この job が見るのはランナーに入っている
  版で、上の表の版ではない(版は job のログに出る)。下の「CMake の版」の不具合が出る条件で回すために、ランナーの
  CMake が 4.0 より前であることも確かめる(4 系に上がると、job は落ちて知らせる)。

**確かめていない物 / Not verified**(動くとも動かないとも言えない):

- MSYS2 の環境(MINGW64・UCRT64・CLANG64)のコンパイラ
- MSVCRT 系の MinGW-w64、16.1.0 より古い gcc(Windows。CI のランナーに入っている版は除く)
- Visual Studio 2019 以前
- ARM64
- macOS(Apple Clang)、Linux の Clang
- Python 3.12 以降 —— Config は Python 3.11 を `EXACT` で求めるので、configure が通らないはず(確かめてはいない)
- Windows の CMake のうち、4.4.1 と 3.31.6(下の「CMake の版」)以外の版

**対応していない物 / Not supported**: 32 bit(`-A Win32`)。64 bit の Python とリンクできず、LNK2019 で止まる
(2026-11-30 に確認)。

**既知の制約 / Known limitation**: SDK のソースの置き場(Fullseye を入れた Python 環境の中。ユーザー名が日本語の PC の、
ユーザーごとの Python や venv など)のパスに ASCII 以外の文字が在ると、`MinGW Makefiles` はビルドで止まる
(`mingw32-make: stat: …: Illegal byte sequence`)。2026-11-30 に、SDK のソースとヘッダを日本語を含むフォルダへ置いて
確かめた(gcc 16.1.0、コードページ 932、CMake 4.4.1 と 3.31.6)。下の「CMake の版」の直しとは関係が無く、直す前の
Config でも同じ所で止まる(CMake 4.4.1 で確認)。

- 同じ置き場で、Visual Studio のジェネレータはビルド・実行できた。
- Ninja は字による: 「日本語」を含むパスは通り、「表」「ソ」「能」を含むパスは止まった(コードページ 932 で 2 バイト目が
  `\` と同じ値になる字)。
- Python の環境だけが日本語のパスに在り、SDK のソースが ASCII のパスに在る場合(editable 導入)は、3 つとも通った。

直し方は [うまく動かないとき](#troubleshooting) の「導入先のパスに日本語などが在ると」の項。

### Windows の最短の手順 / Shortest path on Windows

1.2.1 からは、Visual Studio 2022 に同梱の CMake でもよい。1.2.0 では、先に `cmake --version` が 4 系であることを
確かめる(理由は下の「CMake の版」)。
`CMakeLists.txt` とソースは [`examples/c_api/hello_c`](../examples/c_api/hello_c) か
[`examples/c_api/hello_cpp`](../examples/c_api/hello_cpp) を写す。

MSVC(Visual Studio 2022 か Build Tools 2022。`cl` を PATH に置かない素の PowerShell から通った):

```powershell
py -3.11 -m pip install fullseye
cmake -S . -B build -G "Visual Studio 17 2022" -A x64 "-Dfullseye_DIR=$(py -3.11 -m fullseye.sdk --cmakedir)"
cmake --build build --config Release
.\build\Release\app.exe
```

MinGW-w64(`gcc`・`g++`・`mingw32-make` が PATH に在ること):

```powershell
py -3.11 -m pip install fullseye
cmake -S . -B build -G "MinGW Makefiles" -DCMAKE_BUILD_TYPE=Release "-Dfullseye_DIR=$(py -3.11 -m fullseye.sdk --cmakedir)"
cmake --build build
.\build\app.exe
```

どちらも `hello_cpp` と `hello_c` の写しで `result_count=1 output_sum=1.8` が出た。`pip install` の行そのものは
測っていない(wheel 1.2.0 を依存なしで入れた venv で測った。ただし 1.2.0 では、C から動いた Python は venv の
site-packages を読まず、素の Python の site-packages を読んでいた —— この PC の素の Python に numpy が入っていたので
通った。下の「venv に入れたとき」の項)。

### CMake の版 / CMake version

- **1.2.1 からは、Visual Studio 2022 に同梱の CMake 3.31.6 でも使える。** この修正は 1.2.8、1.2.9、1.2.10、1.2.11、1.3.0、1.3.1、1.3.2、1.3.3、1.3.4、1.3.5、1.3.6、1.3.7、1.3.8、1.3.9、1.3.10、1.3.11、1.3.12、1.4.0、1.4.1、1.4.2、1.4.3、1.4.4、1.4.5、1.4.6 でも継続している。
  Visual Studio のジェネレータ(Debug と Release、MSVC 19.38.33145)と `MinGW Makefiles`(gcc 16.1.0)で
  `hello_c`・`hello_cpp` がビルド・実行でき、Python と一致した(2026-11-30、同じ PC)。Windows の CI の job も、
  4.0 より前の CMake で回す。
- **1.2.0 は、Windows では CMake 4 系で使う。** 確かめたのは 4.4.1。Visual Studio 2022 に同梱の CMake 3.31.6 は、
  1.2.0 では configure が `Invalid character escape` で止まる(どのコンパイラでも同じ)。原因は Fullseye の側で、
  Config が `\` 区切りのパスをそのまま `add_library()` に渡していた。Linux のパスには `\` が無いので、Linux の CI
  では出なかった。
- 1.2.0 のまま 3.31 系を使う回避は、[うまく動かないとき](#troubleshooting) の `Invalid character escape` の項。
- 例の `CMakeLists.txt` は `cmake_minimum_required` で下限を宣言しているが、その下限の版で確かめたわけではない。

### 実行にも Python が要る / Python is needed at run time too

ブリッジは、利用側のプロセスの中で CPython 3.11 を動かす(純 C の実装ではない)。ビルドした実行ファイルを動かす PC
にも、CPython 3.11(x64)と、Fullseye を入れた Python 環境が要る。Windows ではビルドのときに `python311.dll` が
実行ファイルの横へ写される。どの Python 環境を使うかは、実行ファイルの横の `fullseye_runtime.json` が持つ
(下の「SDK CLI」)。

### venv に入れたとき / When Fullseye is installed in a venv

ビルドを設定した Python(`fullseye_runtime.json` の `python_executable`)が venv の物なら、ブリッジは CPython を素の
Python から起動したうえで、その venv の `site-packages` を `sys.path` の先頭に置く(`.pth` も読むので editable install も
効く)。`pyvenv.cfg` が `include-system-site-packages = true` でなければ、素の Python の `site-packages` は外す(venv の
python.exe と同じ見え方)。使った venv は、起動時に stderr へ `Fullseye runtime: venv: <venv の場所>` と書く。

**1.2.0 ではこれが無く**、C から動いた Python は venv の `site-packages` を読まなかった。素の Python に numpy などが
入っていなければ `FS_E_NO_PYTHON: ModuleNotFoundError: No module named 'numpy'` で止まり、入っていれば素の Python の
版を黙って使う(2026-11-30、Windows の CI の初回の実走で見つかった)。直しは 1.2.3 に入った。1.2.0 で venv を使うときは、
venv でなく素の Python に `pip install fullseye` する。

Linux・macOS の venv では、`python_executable` が素の Python を指す(venv の `bin/python` はリンクなので、記録するときに
辿られる)ことが在り、その場合は venv を見つけられない。Linux・macOS の venv での実走は確かめていない。

ソースツリーの CTest がチェックアウトを `runtime_root` として明示する場合、埋め込み先はリンクした CPython の環境です。
`VIRTUAL_ENV` だけでは切り替わらないため、NumPy などの実行時依存をその CPython の `site-packages` に入れ、
その Python で `import numpy` が通ることを確認してから CTest を実行してください。
Linux で共有ライブラリを標準検索パスの外に置き、ローダーが見つけられない場合は、
`libpython3.11.so.1.0` を置いたディレクトリを `LD_LIBRARY_PATH` に加えてください。

Source-tree CTest executables that pass the checkout as `runtime_root` use the linked CPython installation.
Install NumPy and the other runtime dependencies into that interpreter's `site-packages` and verify `import numpy`
there before running CTest. Setting `VIRTUAL_ENV` alone does not select the venv for these executables.
On Linux, if the loader cannot find the shared CPython library, add the directory containing
`libpython3.11.so.1.0` to `LD_LIBRARY_PATH`.

### Debug の成果物と、MinGW の成果物が読む DLL / Debug builds and DLL dependencies

- MSVC の **Debug 構成**の成果物は、Debug 用のランタイム(`MSVCP140D.dll`・`ucrtbased.dll` など)を読む。Visual Studio
  を入れた PC に在る物なので、ほかの PC へ持って行くと起動しない。ほかの PC で動かすのは Release の成果物。
  Debug でも Python の側は Release の `python311.dll` にリンクする(`python311_d.lib` は要らない)。
- MinGW-w64(WinLibs の gcc 16.1.0)で作った `libfullseye.dll` が読むのは、`python311.dll`・`KERNEL32`・`ADVAPI32`・
  `api-ms-win-crt-*` だけ(`libstdc++-6.dll`・`libgcc_s_seh-1.dll` には依存しない)。`libwinpthread-1.dll` は Config が
  実行ファイルの横へ置く。実行のときに MinGW を PATH に置かなくてよい。

**In English.** The SDK embeds CPython 3.11 in your process through pybind11, so a Python 3.11 (x64) environment with
Fullseye installed is needed to build *and* to run; this is not a pure-C implementation. The checked combinations are
the rows of the table: GCC on Linux by CI on every push and pull request; on Windows 11 x64, MSVC 19.38.33145 and
19.44.35228 (Release and Debug) and MinGW-w64 gcc 16.1.0 (WinLibs, UCRT), measured on one PC on 2026-11-30 with
CPython 3.11.9, pybind11 2.13.6 and CMake 4.4.1; `hello_c` and `hello_cpp` printed exactly what Python computes, and
every output value of gaussian, median, invert and threshold matched Python bit for bit. On every push and pull
request, the same workflow also runs these consumer tests on a windows-2022 runner (added on 2026-11-30), with MSVC
(the `Visual Studio 17 2022` generator) and with the runner's MinGW-w64 gcc (`MinGW Makefiles`), and compares the
output with Python; it sees the versions installed on the runner, not the ones in the table, and it fails when the
 runner's CMake is 4.0 or newer, so that the fix described below stays exercised. **From 1.2.1, the CMake 3.31.6
bundled with Visual Studio 2022 works too** (the fixed Config was checked with it on the same PC and remains in 1.2.8,
1.2.9, 1.2.10, 1.2.11, 1.3.0, 1.3.1, 1.3.2, 1.3.3, 1.3.4, 1.3.5, 1.3.6, 1.3.7, 1.3.8, 1.3.9, 1.3.10, 1.3.11, 1.3.12, 1.4.0, 1.4.1, 1.4.2, 1.4.3, 1.4.4, 1.4.5, and 1.4.6). **With 1.2.0 on
Windows, use CMake 4.x**: 3.31.6 stops at configure with `Invalid character escape`. Not verified: MSYS2, MSVCRT-based MinGW-w64, gcc older than 16.1.0 on Windows (apart from the CI runner's), Visual
Studio 2019 or older, ARM64, macOS, Clang on Linux, Python 3.12 or newer. Not supported: 32-bit builds (`-A Win32`
cannot link against a 64-bit Python). Known limitation: when the SDK sources sit under a path with non-ASCII
characters (a Python environment below a Japanese user name, for example), `MinGW Makefiles` stops at build time;
the Visual Studio generators built and ran from the same place, and Ninja depends on the characters. MSVC Debug
binaries need the debug runtime (`MSVCP140D.dll`, `ucrtbased.dll`) and are not meant for another PC.

## 5 分で動かす / Five-minute start

`pip install fullseye` だけで C/C++ 用のヘッダ、pybind11 ブリッジのソース、CMake
Config、SDK 検出 CLI が入る。pip の導入時にも `import fullseye` 時にもネイティブコードを
ビルド・読込しない。利用者の CMake が、その利用者のコンパイラと Python 環境に合わせて
ブリッジをビルドする。

```text
pip install fullseye
cmake -S . -B build -Dfullseye_DIR="$(python -m fullseye.sdk --cmakedir)"
cmake --build build
```

PowerShell では `python` の代わりに導入した Python を明示してもよい。

## Typed operator reachability

`fs_call_id_n` derives its callable operators from the contract and registry
type ledgers. An operator is callable when both its declared input and output
are one of `image`, `region`, `color`, `volume`, scalar `feature`, `contour`,
or `points`; a row
with another sort is rejected as `FS_E_UNSUPPORTED` with the declared-sort
reason. This is fail-closed: it does not substitute an image or tuple for an
unrepresentable value.

`fs_input_n_t` carries direct `image`, `color`, `volume`, and `feature` inputs.
Color uses a 3-D `(H, W, 3)` `fs_array_view_t`; volume uses a dense 3-D or 4-D
`fs_array_view_t`. Shape and stride slots after `ndim` must be zero, and every
axis after the first must be contiguous for all four supported dtypes. Feature
is a finite `double`. Use `fs_result_array_n`
for color or volume outputs and `fs_result_real_n` for feature outputs. The
machine-readable ledger and complete help are generated in
[`fullseye/data/C_API_OPS.json`](../fullseye/data/C_API_OPS.json) and
[`C_API_OPS.md`](C_API_OPS.md); regenerate both with
`py -3.11 tools/gen_c_api_ops.py`.

ABI 0.3 appends `contour` and `points` fields to `fs_input_n_t`; no existing
field or numeric enum value moved. `fs_points_view_t` is the same stable array
layout as `fs_array_view_t`, restricted on direct input to a dense `(N,2)` or
`(N,3)` matrix with `N > 0`; C ABI results must also contain at least one
non-empty point sequence, so empty `(0,2)` or `(0,3)` results are rejected with
`FS_E_UNSUPPORTED` and no result ID is created.
A direct contour input is an image `(height,width)` plus one or more
`fs_contour_part_t` values; C ABI operator results must contain at least one
part, so a result with no parts is rejected with `FS_E_UNSUPPORTED` and no
result ID is created. Every part is a non-empty `(N,2)` coordinate matrix and
carries an explicit `closed` flag.
Blank or otherwise good images can legitimately produce zero contour sequences
or zero points, so this rejection is not limited to malformed input. The
`fs_last_error` text distinguishes that ordinary empty result from an actually
unsupported operator: look for `returned 0 contour sequences` or
`returned points shape (0, ...)`.
`contours_bytes` and `contour_stride_bytes` bound the descriptor array. The flag is semantic: a
closed C contour has an implicit last-to-first segment. The bridge maps it to
the Python contour convention by repeating the first point when needed, and
removes a repeated endpoint from a part explicitly marked open.

Coordinate views apply the same fail-closed checks as color and volume:
supported dtype, positive dimensions and strides, zero unused shape/stride
slots, contiguous inner axis, sufficient byte extent, alignment, and no NaN or
infinity. Direct input memory is borrowed only during `fs_call_id_n`. Use
`fs_result_points_n`, or `fs_result_contour_shape_n`,
`fs_result_contour_count_n`, and `fs_result_contour_n` for borrowed outputs.
## Five-minute start (continued)

```powershell
py -3.11 -m pip install fullseye
cmake -S . -B build "-Dfullseye_DIR=$(py -3.11 -m fullseye.sdk --cmakedir)"
cmake --build build
```

Linux/macOS では次のとおり。

```sh
python3.11 -m pip install fullseye
cmake -S . -B build -Dfullseye_DIR="$(python3.11 -m fullseye.sdk --cmakedir)"
cmake --build build
./build/app
```

利用側の `CMakeLists.txt` はこれだけでよい。

```cmake
find_package(fullseye CONFIG REQUIRED)
add_executable(app main.cpp)
target_link_libraries(app PRIVATE fullseye::fullseye)
fullseye_deploy_runtime(app)
```

`main.cpp` は借用かコピーかを選んで既存の連続 `double` バッファを渡せる。名前に scope を
書かない場合、C++ 層は registry の実在 op として解決する。C ABI 自体では曖昧さを防ぐため
`registry:gaussian` のような scope が必須である。

```cpp
#include <fullseye.hpp>
#include <array>

int main() {
  fullseye::Runtime fs;  // CMake を設定した Python 環境を既定で使う
  std::array<double, 9> pixels{0, .2, 0, .2, 1, .2, 0, .2, 0};
  auto image = fullseye::Image::from_buffer(pixels.data(), 3, 3);
  auto matches = fs.find("gaussian");
  const fullseye::Runtime::Parameter blur{"a", 0.5};
  auto out = fs.call("gaussian", image, {blur});
  return out.size() == 1 ? 0 : 1;
}
```

そのままコピーして使える C++ と C の consumer project は
[`examples/c_api/hello_cpp`](../examples/c_api/hello_cpp) と
[`examples/c_api/hello_c`](../examples/c_api/hello_c) にある。

## Studio の保存を C++ で動かす / Run a saved Studio pipeline from C++

Studio で pipeline を作り、Problems が空であることを確認して **Save pipeline** を選ぶ。
保存された UTF-8 JSON をアプリの実行時 working directory に `inspect.json` として置けば、
アプリ側は次だけで入力名・型を読み、実行できる。

```cpp
fullseye::Runtime fs;
auto image = fullseye::Image::from_buffer(pixels.data(), height, width);
fullseye::Pipeline p = fs.load_pipeline("inspect.json");
auto input = p.input();       // {"image", FS_VALUE_IMAGE}
auto output = p.output();     // 例: {"result", FS_VALUE_REGION}
const fullseye::PipelineInput pipeline_input{"image", image};
auto out = p.run({pipeline_input});
```

`Pipeline` と `Result` は move-only RAII 型で、結果 ID と pipeline handle を自動で解放する。
`out.image()` は画像の借用 view、`out.region_runs()` は region の run list のコピー、
`out.real()` はスカラーを返す。入力名・型、出力名・型が違う場合は実行前に拒否され、
例外にはどの stage / op / 型が合わないかと Studio での直し方が入る。

`examples/c_api/hello_pipeline` は `inspect.json` を Studio 保存物として C++ から読む完全な
consumer project である。最初の CMake build の後は JSON の stage や knob を保存し直して
アプリを再起動するだけでよい。C++ を再コンパイルする必要はない。

C では同じ Python 実行器の上にある `fs_pipeline_load_path_n` または
`fs_pipeline_load_json_n` を使う。`fs_pipeline_input_info` / `fs_pipeline_output_info` が
名前と `fs_value_kind_t` を返し、`fs_pipeline_run_n` は `fs_pipeline_input_n_t` の名前付き
入力から通常の generation-tagged `fs_result_id_t` を返す。パスは 98,301 UTF-8 bytes、
JSON と pipeline file は 1 MiB を上限として、ファイルを開く・解析する前に拒否する。
未知 op、型連鎖の不一致、余計な JSON key も同じ読み込み時に fail-closed となる。

Python でも同じ入口を使える。

```python
import fullseye

p = fullseye.load_pipeline("inspect.json")
result = p.run(image.copy())
```

CLI の `fullseye run inspect.json ...`、Python、C、C++ はこの同じ保存 JSON 検証を共有する。

## SDK CLI

```text
python -m fullseye.sdk --cmakedir    # find_package 用の Config directory
python -m fullseye.sdk --includedir  # <fullseye.hpp> がある directory
python -m fullseye.sdk --python      # Config が使う Python executable
python -m fullseye.sdk --doctor      # compiler / Python headers / pybind11 / example build
python -m fullseye.sdk relink ./build # 実行ファイル横の runtime manifest を更新する
```

`fullseye_deploy_runtime(app)` はビルド時に、`app` の横へ UTF-8 の
`fullseye_runtime.json` を置く。中身は Python executable、runtime root、SDK ABI 版、作成日時
であり、runtime root を DLL/SO に焼き込まない。したがって、仮想環境を移動した後も新しい
Python から `relink` を一度実行すれば、CMake の configure や再ビルドは不要である。

起動時は、候補を Python process として起動せず、`fullseye/__init__.py` と
`fullseye/sdk/ABI_VERSION` の存在・ABI を確認して次の順に選ぶ。選んだ場所は stderr に出る。

1. `fs_init_options_t.runtime_root` の明示値
2. `FULLSEYE_PYTHON_ROOT`
3. 実行ファイル横の `fullseye_runtime.json`
4. `VIRTUAL_ENV`、`CONDA_PREFIX`
5. Windows の PEP 514 registry、Linux/macOS の `PATH` 上の `python3`
6. 古い build-time fallback（存在する旧 binary だけ）

SDK ABI が違う候補、`fullseye` の無い候補は使わない。`Runtime::diagnose()` と
`fs_runtime_diagnose()` は CPython を起動せずに同じ探索表を返す。

`--doctor` は CMake、コンパイラ、Python 開発ヘッダ、同梱 pybind11 を確認し、temp directory
で consumer C++ project を configure、build、run する。失敗時は不足した部品ごとに
Windows/Linux/macOS の導入コマンドを stderr に出す。CMake configure 自体でも同じく、
compiler、Python 開発ヘッダ、pybind11 が無い理由と導入コマンドを出して止まる。

1.2.0 の `--doctor` は、コンパイラを PATH の `cl`・`g++`・`clang++` だけで探す。Visual Studio だけを入れた PC の素の
PowerShell では「MISSING: a C++ compiler」と出るが、Visual Studio のジェネレータでのビルドは通る(上の「Windows の
最短の手順」)。1.2.1 からは、PATH に無ければ vswhere で Visual Studio の C++ の toolset を探し、見つけた物を
`C++ compiler:` の行に出す。vswhere は、Visual Studio Installer が置く決まった場所
(`%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe`)の物だけを使う。PATH や作業フォルダに在る
`vswhere` は実行しない。

## C SDK のテスト / Testing the C SDK

`FULLSEYE_BUILD_TESTS` (default `ON`) enables CTest. The `sdk-core` group
(5 tests) does not require installing NumPy or the Fullseye Python package.
Building the bridge still requires CPython 3.11 (including development headers
and the embedding library) and pybind11. Use the same CMake Python and pybind11
settings as for a normal SDK build.

```sh
cmake -S . -B build-core -DFULLSEYE_BUILD_INTEGRATION_TESTS=OFF
cmake --build build-core
ctest --test-dir build-core -L '^sdk-core$' --no-tests=error --output-on-failure
```

`FULLSEYE_BUILD_INTEGRATION_TESTS` defaults to `ON`. The 9 `sdk-integration`
tests need a working Fullseye Python runtime with its dependencies. If
`FULLSEYE_TEST_RUNTIME_ROOT` is empty, they still use the source checkout
as before. To test an installed wheel instead, pass its `site-packages`
directory, not the venv directory itself. The selected directory must contain
`fullseye/c_api_bridge.py`. For example, with a Python 3.11 venv containing the
wheel (adjust the executable path on Windows):

```sh
runtime_root=$(/path/to/venv/bin/python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
cmake -S . -B build-wheel -DFULLSEYE_TEST_RUNTIME_ROOT="$runtime_root"
cmake --build build-wheel
ctest --test-dir build-wheel -L '^sdk-integration$' --no-tests=error --output-on-failure
```

For multi-config generators, pass the same configuration to `cmake --build`
(`--config Release`) and `ctest` (`-C Release`). Missing runtime dependencies
fail the integration tests; they are not silently skipped. A wheel test uses
the installed Python bridge, so also run the integration group against the
checkout when testing changes to the source Python bridge.

<a id="troubleshooting"></a>

## うまく動かないとき / Troubleshooting

まず、実行ファイルと同じ directory を指定して manifest を更新する。これは再ビルドではない。

```powershell
py -3.11 -m pip install fullseye
py -3.11 -m fullseye.sdk relink .\build
```

```sh
python3 -m pip install fullseye
python3 -m fullseye.sdk relink ./build
```

それでも `fs_runtime_create` が `FS_E_NO_PYTHON` を返すとき、`fs_last_error` には試行した
全候補と結果（無い、`fullseye` が無い、ABI 版違い）が並ぶ。C++ では同じ本文が
`fullseye::Error` に入り、アプリを起動せず表示したいときは
`fullseye::Runtime::diagnose()` を呼ぶ。Windows で Python DLL や build tool が見つからない
場合は `py -3.11 -m fullseye.sdk --doctor` を実行する。ただし **1.2.0 の `--doctor` は、PATH にコンパイラ
(`cl`・`g++`・`clang++`)が無いと、Visual Studio が入っていても「MISSING: a C++ compiler」と言う**(Visual Studio の
ジェネレータでのビルドは通る)。そのときは Build Tools を入れ直さず、上の「Windows の最短の手順」でビルドする。
1.2.1 からは、PATH に無ければ Visual Studio を探す(上の「SDK CLI」)。

### `Invalid character escape` で configure が止まる(Windows)

```text
CMake Error at …/fullseyeConfig.cmake:72 (add_library):
  Syntax error in cmake code when parsing string
    …\fullseye_c_api.cpp
  Invalid character escape '\U'.
```

Fullseye 1.2.0 と、4.0 より前の CMake(Visual Studio 2022 に同梱の 3.31.6 など)の組み合わせで出る。`\` の後の 1 文字は
パスによって変わる。コンパイラの問題ではなく、MSVC でも MinGW でも同じ所で止まる。直し方は 3 つ。

1. CMake 4 系を使う(`cmake --version` で確かめる。確かめた版は 4.4.1)。
2. Fullseye 1.2.1 以降を使う(この直しが入っている)。
3. 1.2.0 のまま回避する: `--cmakedir` が返すフォルダの `fullseyeConfig.cmake` を写し、ソースとインクルードの 2 行の
   `\` を `/` に直して、写した場所を `-Dfullseye_DIR` に渡す(2026-11-30 に、wheel 1.2.0 と CMake 3.31.6 で確認)。

```powershell
$shim = py -3.11 -m fullseye.sdk --cmakedir
New-Item -ItemType Directory -Force fullseye-cmake | Out-Null
Get-Content (Join-Path $shim fullseyeConfig.cmake) -Encoding UTF8 | ForEach-Object {
  if ($_ -match '^set\(fullseye_SDK_(SOURCE_FILE|INCLUDE_DIR) ') { $_ -replace '\\', '/' } else { $_ }
} | Set-Content fullseye-cmake\fullseyeConfig.cmake -Encoding UTF8
cmake -S . -B build "-Dfullseye_DIR=$PWD\fullseye-cmake"
cmake --build build --config Release
```

### 導入先のパスに日本語などが在ると `MinGW Makefiles` のビルドが止まる(Windows)

```text
mingw32-make: stat: …: Illegal byte sequence
```

SDK のソースの置き場(Fullseye を入れた Python 環境の中)のパスに ASCII 以外の文字が在るときに出る。ユーザー名が日本語の
PC で、ユーザーごとの Python や、その下の venv に Fullseye を入れた場合が当たる。configure は通り、ビルドで止まる。
Fullseye の Config の直しとは関係が無い(直す前から同じ。確かめた範囲は「対応コンパイラと確認の状況」の「既知の制約」)。
回避は 2 つ。

1. Visual Studio のジェネレータでビルドする(`-G "Visual Studio 17 2022" -A x64`。日本語を含む置き場でビルド・実行
   できた)。
2. Fullseye を入れる Python 環境(venv)を、ASCII の文字だけのパスに作る(上の表の実測は、この形)。

Ninja に替えるだけでは足りないことが在る: 「日本語」を含むパスは通ったが、「表」「ソ」「能」を含むパスは
`ninja: error: … missing and no known rule to make it` で止まった。

## C API

C でも同じ Config target を link する。`examples/c_api/hello_c/hello.c` は、環境変数も
Python のパスの手書きもせず `fs_runtime_create`、`registry:gaussian`、結果の解放までを示す。
入力バッファは `fs_call` / `fs_call_id_n` が戻るまで借用される。結果の borrowed view は対応する
`fs_result_release*` まで有効で、library が確保した文字列は `fs_free` で解放する。

C ABI は fail-closed である。scope の無い op 名、未知の JSON key、NaN/Inf、形状・stride・
buffer length の不整合は状態コードと `fs_last_error` で拒否する。既存の ABI 0.1 関数と
`fullseye_abi.h` は互換のまま残る。

## Rust の第 2 実装 / Rust second implementation

`rust/fullseye_core` は仕様差分を見つけるための第 2 実装で、`fullseye_abi.h` と同じ L1 ABI 0.3
を名乗る。pybind11 C SDK の Studio pipeline 拡張 (`fs_pipeline_*`) は Rust 側に未実装なので、
Rust library を pipeline consumer として使ってはならない。

この部分集合には image / region / objectset / tuple の基本関数、`fs_gauss`、`fs_threshold`、
`fs_connection`、`fs_measure_all`、`fs_select_shape` と `fs_apply` が含まれる。ABI parity test は
Rust が名乗る L1 ABI 版がヘッダと一致すること、この実装済み関数集合だけを export すること、
pipeline API を export しないことを検証する。

### Gaussian domain and allocation contract / Gaussian の定義域と確保失敗

Rust の `fs_gauss` は `4.0 * sigma + 0.5 < 2^31` を満たさない有限の `sigma` を
`FS_E_INVALID_ARG` として拒否する。カーネルと作業用バッファの容量計算および予約に
失敗した場合は `FS_E_OUT_OF_MEMORY` を返し、`out` は NULL のままにする。定義域内の
大きな `sigma` は、画像サイズに応じて相当な時間とメモリを必要とする。

Rust `fs_gauss` rejects finite `sigma` unless `4.0 * sigma + 0.5 < 2^31`.
Kernel and working-buffer sizing or reservation failures return
`FS_E_OUT_OF_MEMORY` with `out` left NULL. A large in-domain `sigma` may still
require substantial time and memory proportional to the image and kernel size.

## C++ の寿命・エラー・OpenCV

`Runtime` と `Result` は move-only RAII 型で、例外 `fullseye::Error` は C status と op 名を含む
メッセージを返す。C++20 では `Image::from_buffer(std::span<const double>, h, w)` も使える。
`BufferOwnership::copy` を渡すと入力を所有し、既定の `borrow` は呼出し中だけ caller の buffer を
借用する。

OpenCV は必須依存にしない。OpenCV を link する target だけが `FULLSEYE_WITH_OPENCV` を定義して
`<fullseye_opencv.hpp>` を include すると、連続した `CV_64FC1` の `cv::Mat` を
`fullseye::image_from_mat` で borrow/copy できる。

## 配布の理由と限界

wheel は pure Python のまま、ヘッダと bridge source を同梱する。利用者側でビルドするので
MSVC、MinGW、GCC、Clang 間の C++ ABI 差を配布 DLL に持ち込まず、platform-specific wheel も
不要になる。pybind11 はヘッダだけの固定依存だが、CMake とコンパイラは C/C++ 利用時だけ必要で、
Python 利用だけなら増えない。

この bridge は同一プロセスの CPython を呼ぶ。Python/ネイティブ拡張のクラッシュは host process
も終了させるため、未信頼の op を隔離する用途には別 process の経路を使う。Python runtime の
上書きは最初の `Runtime` 初期化前に行い、同じ process で複数の異なる runtime root は使えない。
