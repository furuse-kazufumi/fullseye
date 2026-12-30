# -*- coding: utf-8 -*-
"""★PoC を**実際に走らせる**門。

## なぜ要るか(2026-09-06)

この日まで、`examples/poc_*.py` を実行するテストは 1 本も無かった。
`test_examples2d.py` は「登録と実体が一致するか」を見るだけ、
`test_example_figures.py` は「図の配線があるか」を静的に見るだけ。
つまり **32 本の看板作品が、誰にも走らされないまま置かれていた**。

結果として **4 本が exit 1 のまま気づかれずにいた** —— しかもどれも
「記録した穴が塞がったら鳴る」ように自分で仕掛けた assert で、
仕掛けは正しく鳴っていたのに、鳴らす人がいなかった:

* `poc_registration_basin` —— `surface_match(refine=False)` が有限の最近傍 RMSE を返すようになった(穴が塞がった)
* `poc_lightfield_depth` —— `disparity_subpixel` が divide 警告を出さなくなった
* `poc_dimensional_inspection` —— 届かないはずの 14 関数が公開経路から届くようになった
* `poc_ct_fidelity` —— 検出器数で質量欠損が動かなくなった(ランプの DC 項を直した副産物)

「登録済みを数える門は未登録に盲目」と同じ形で、**実行しない門は
実行時の壊れに盲目**だった。

## 費用

31 本を直列に走らせると 425 秒、6 並列なら **85 秒**(2026-09-06 実測、
この機械)。ここでは 1 つのセッション用フィクスチャで**まとめて並列に**
走らせ、各 PoC はその結果を見るだけにしてある —— こうすると
「どの PoC が落ちたか」が個別に出るのに、時間は 1 回ぶんで済む。
"""
from __future__ import annotations

import concurrent.futures
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest


def _size_floor(key):
    """``docs/COLLECTION_SIZES.json`` の記録値(床を 1 か所に集める)。

    ★2026-09-08 まで、ここは「昔の小さい定数」だった。台帳と門の詳細は
    ``tests/test_collection_sizes.py``。
    """
    import json as _json
    import os as _os
    _p = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)),
                       "..", "docs", "COLLECTION_SIZES.json")
    with open(_p, encoding="utf-8") as _fh:
        return _json.load(_fh)["sizes"][key]

ROOT = Path(__file__).resolve().parents[1]

#: 同時に走らせる本数。上げすぎると 1 本あたりが遅くなって timeout に近づく。
#: ★2026-09-08: 固定 6 をやめて **CPU 数に合わせる**。共有ランナー(2〜4 vCPU)では
#: 6 並列が 1 本ずつを遅くするだけで総時間が縮まらず、PoC が 84 本に増えたところで
#: **ジョブごと pytest の 900 秒 timeout に落ちた**(py3.10 / 3.12)。手元(12 コア)は
#: これまでどおり 6 以上で回る。
WORKERS = max(2, min(8, (os.cpu_count() or 4)))

#: 1 本あたりの上限[秒]。いちばん重い `poc_motion_magnification` が 62 秒
#: (単独)、6 並列だと 2 倍近くになるので余裕を持たせる。
#: ★2026-11-12: 600 → 1200。`poc_ct_casting_sparse_views`(単独 129 秒、reduced)が
#: 共有ランナー(4 vCPU に 4 本並列)で 600 秒を超えて落ちた(#308 の 3 周目)。
#: 門を削って軽くするのではなく、並列で遅くなる分の余裕を取る。
PER_SCRIPT_TIMEOUT = 1200


def _poc_paths() -> list[Path]:
    return sorted((ROOT / "examples").glob("poc_*.py"))


class _Timed(subprocess.Popen):
    """A child whose processor time is kept (``cpu``, seconds; ``None`` when the system does not tell).

    その子が起こした子の分も入る(Linux と macOS では、待った物だけ)。
    """

    cpu = None

    def _try_wait(self, wait_flags):                       # the place where POSIX collects the child; Windows never comes here
        try:
            pid, status, used = os.wait4(self.pid, wait_flags)
        except ChildProcessError:
            return self.pid, 0
        if pid == self.pid:
            self.cpu = used.ru_utime + used.ru_stime
        return pid, status

    def watch_windows(self):
        """Put the child into a job, which counts it and all that it starts: ``python.exe`` of a venv only starts the real one."""
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32")
        k.CreateJobObjectW.restype, k.CreateJobObjectW.argtypes = wintypes.HANDLE, [ctypes.c_void_p, wintypes.LPCWSTR]
        k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        job = k.CreateJobObjectW(None, None)
        watched = bool(job) and bool(k.AssignProcessToJobObject(job, int(self._handle)))

        def ask():
            told = (ctypes.c_int64 * 6)()                  # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION: user and kernel time come first
            if watched and k.QueryInformationJobObject(job, 1, told, ctypes.sizeof(told), None):
                self.cpu = (told[0] + told[1]) / 1e7
            if job:
                k.CloseHandle(job)
        return ask


def _run_timed(command, name, *, timeout, **options) -> subprocess.CompletedProcess:
    """``subprocess.run`` with the output kept and no input; the seconds go to :data:`SECONDS`, also when the time runs out."""
    start = time.perf_counter()
    with _Timed(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options) as child:
        ask = child.watch_windows() if os.name == "nt" else lambda: None
        try:
            out, err = child.communicate(timeout=timeout)
        except BaseException:
            child.kill()
            child.wait()
            raise
        finally:
            ask()
            SECONDS[name] = (child.cpu, time.perf_counter() - start)
    return subprocess.CompletedProcess(command, child.returncode, out, err)


def _run_one(path: Path) -> tuple[str, int, str]:
    # ★``PYTHONPATH`` は**渡さない**(2026-09-09)。長らく ``PYTHONPATH=<repo>`` を
    # 渡していたが、それは利用者がしない設定で、門が事故の起きる場所から 1 歩ずれる
    # ことを意味していた —— 同じ盲点で `examples/piv_flow_from_particles.py` などが
    # 「チェックアウトからそのまま走らせると ModuleNotFoundError」のまま残っていた
    # (あちらは走らせる門すら無かったので気づかれなかった。`test_example_scripts_run.py`)。
    # PoC 側は 116 本中 108 本が自分で repo 直下を ``sys.path`` に足しており、残り 8 本は
    # ``fullseye`` しか import しないので、外しても全数が通る(実測済み)。
    env = dict(os.environ, PYTHONUTF8="1")
    env.pop("PYTHONPATH", None)
    # 図は書かせない(この門が見るのは数値の側。図の配線は
    # `test_example_figures.py` が別に見る)。
    env.pop("FULLSEYE_FIGURE_DIR", None)
    env["FULLSEYE_FIGURES"] = "off"                 # 既定の out/figures にも書かせない(2026-09-20)
    # ★実データを読んだ印(realdata.mark_read)を集める(2026-11-05、敵対的検証 第 2 巡 D6)。
    #   成熟度台帳が「門の実行で実データを読む」とする例が、本当に読んだかを下の門で照合する。
    logdir = tempfile.mkdtemp(prefix="poc_realdata_")
    env[REAL_DATA_LOG_ENV] = os.path.join(logdir, "read.log")
    try:
        # ★stdin は /dev/null(2026-10-23)。渡さないと子は親(xdist の worker)の stdin = execnet の
        #   パイプを継ぐ。worker が死んだあとも子がそのパイプを握り、controller が「node down」の後に
        #   固まる形になりうる(手元で torch+libiomp5md の子が消えないゾンビになった日に疑った経路。
        #   再現はしなかったが、子に親の制御パイプを継がせる理由は無い)。
        r = _run_timed([sys.executable, str(path)], path.name, env=env, cwd=str(path.parent), timeout=PER_SCRIPT_TIMEOUT)
    except subprocess.TimeoutExpired:
        shutil.rmtree(logdir, ignore_errors=True)
        return path.name, -1, "%d 秒で返ってこなかった" % PER_SCRIPT_TIMEOUT
    try:
        with open(env[REAL_DATA_LOG_ENV], encoding="utf-8") as fh:
            read = sorted({ln.strip() for ln in fh if ln.strip()})
    except OSError:
        read = []
    shutil.rmtree(logdir, ignore_errors=True)
    # ★失敗時は stdout の末尾も返す。PoC は所見と「どの検査が落ちたか」を
    # stdout に印字して SystemExit(1) するので、stderr だけだと**空のまま
    # 「exit 1」しか分からない**(2026-09-07 の CI、py3.10 の poc_ct_fidelity)。
    # ★stdout は 4000 文字残す。1200 だと**章の後ろだけ**が見えて、前半で
    #   落ちた検査の実測値が CI から読めない(2026-09-24、poc_endless_zoom の
    #   10 番目が落ちたとき「NG が残っている(10 番目)」しか分からなかった)。
    tail = (r.stderr.decode("utf-8", "replace")[-1200:]
            + chr(10) + "--- stdout(末尾) ---" + chr(10)
            + r.stdout.decode("utf-8", "replace")[-4000:]
            + chr(10) + REAL_DATA_SECTION + chr(10) + chr(10).join(read))
    if r.returncode == 0:
        out = r.stdout.decode("utf-8", "replace")
        if "\nPASS" not in out:
            # ★2026-09-07: ここは長らく **0 を返していた** ので、下の
            # `assert code == 0` を素通りしていた —— 合否を計算した直後に
            # 捨てる門(実測: PASS を一度も印字しない PoC が 3 本 ——
            # poc_dic_strain / poc_photoelasticity / poc_thermography_ndt)。
            # -2 を返して落ちるようにする。
            return path.name, -2, ("exit 0 だが PASS を印字していない"
                                   + chr(10) + "--- stdout(末尾) ---"
                                   + chr(10) + out[-1200:])
    return path.name, r.returncode, tail


#: realdata.REAL_DATA_LOG_ENV と同じ名前(門は realdata を import しない: 子プロセスの環境だけを作る)。
REAL_DATA_LOG_ENV = "FULLSEYE_REAL_DATA_LOG"
#: 抜粋の末尾に付ける、実データの印の節の見出し。
REAL_DATA_SECTION = "--- real-data read ---"


def _recorded_real_reads() -> dict:
    """``docs/real_data_runs.json``: 門と同じ条件で実データを読んだと記録された例 -> データ名。"""
    with open(ROOT / "docs" / "real_data_runs.json", encoding="utf-8") as fh:
        runs = json.load(fh)["examples"]
    return {k + ".py": v["datasets_read"] for k, v in runs.items() if v["datasets_read"]}


#: 名前 -> (CPU 秒 または None, 壁の秒)。_run_one が書く。
SECONDS: dict[str, tuple] = {}


def _seconds_lines(names) -> list[str]:
    """``PoC seconds | 名前 | cpu 秒 | wall 秒`` を 1 本 1 行、長い順に。"""
    rows = sorted(((n, *SECONDS[n]) for n in names if n in SECONDS), key=lambda r: (-r[2], r[0]))
    return ["PoC seconds | %s | cpu %s | wall %.1f" % (n, "?" if cpu is None else "%.1f" % cpu, wall) for n, cpu, wall in rows]


class _OnDemand(dict):
    """``{名前: (exit, 抜粋)}`` を**引かれたときに 1 本ずつ**走らせて埋める辞書(xdist のワーカー用)。"""

    def __init__(self, run):
        super().__init__()
        self._run = run

    def __missing__(self, name):
        self[name] = self._run(name)
        return self[name]


def _selected(session, func_name: str) -> list[str]:
    """このセッションで**実際に走る**パラメータ名(pytest-split / -k / --deselect で外れたものは入らない)。"""
    return sorted({it.callspec.params["name"] for it in session.items
                   if getattr(it, "originalname", None) == func_name and hasattr(it, "callspec")})


@pytest.fixture(scope="session")
def poc_results(request) -> dict:
    """このセッションで走る PoC を走らせ、``{名前: (exit, 抜粋)}`` を返す。"""
    # ★2026-10-07: 以前は**全本を**走らせていた。session fixture はセッションごと(CI のシャードごと・
    #   xdist のワーカーごと)に作られるので、CI では 4 シャード × 3 版 = 12 回、全本を走らせていた
    #   (シャードあたり 21〜41 分、run 37474292595)。手元の -n 6 では 6 ワーカーがそれぞれ全本を
    #   WORKERS 並列で回し、最大 48 本が同時に走って単独 286 秒の PoC が 600 秒を超えていた。
    #   いまは (1) xdist のワーカーでは引かれた 1 本だけを走らせ、並列は xdist に任せる
    #   (2) それ以外(CI のシャード)では、このセッションに残ったテストの分だけをまとめて並列に走らせる。
    if os.environ.get("PYTEST_XDIST_WORKER"):
        return _OnDemand(lambda name: _run_one(ROOT / "examples" / name)[1:])
    paths = [ROOT / "examples" / n for n in _selected(request.session, "test_the_poc_runs_clean")]
    out: dict = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for name, code, tail in ex.map(_run_one, paths):
            out[name] = (code, tail)
    if paths:                                              # 合格した例の秒数も CI の記録に残す(pytest は合格した試験の出力を見せない)
        capture = request.config.pluginmanager.getplugin("capturemanager")
        with capture.global_and_fixture_disabled() if capture else contextlib.nullcontext():
            print(chr(10) + chr(10).join(_seconds_lines({p.name for p in paths})), flush=True)
    return out


# ★この門は 84 本の PoC を**まとめて 1 回**走らせる(session fixture)。その時間は
# 最初のテストに計上されるので、pyproject の既定 timeout(900 秒)では共有ランナーで
# 落ちる。ここだけ広げる —— 既定を緩めると他のテストのハング検出まで鈍る。
@pytest.mark.timeout(5400)
@pytest.mark.parametrize("name", [p.name for p in _poc_paths()])
def test_the_poc_runs_clean(poc_results, name):
    """★PoC は 1 本残らず exit 0 で終わり、``PASS`` を印字すること。

    落ちたときは**直す前に読むこと**: この repo の PoC は「いま在る穴」を
    assert で固定してある。だから落ちた理由は 2 つに 1 つで、
    **穴が塞がった**(所見と assert を書き換える)か、
    **本当に壊れた**(実装を直す)。assert を消して通すのは**どちらでもない**。
    """
    code, tail = poc_results[name]
    assert code == 0, "%s が exit %d:\n%s" % (name, code, tail)
    # ★成熟度台帳が「門の実行で実データを読む」とした例は、この実行でも同じデータを読んでいること
    #   (2026-11-05、敵対的検証 第 2 巡 D6)。逆向き(台帳は読まないが手元のキャッシュで読めた)は
    #   許す —— 台帳は CI と同じくキャッシュ無しで測った控えめな側。
    want = _recorded_real_reads().get(name, [])
    if want:
        got = {ln.strip() for ln in tail.split(REAL_DATA_SECTION)[-1].splitlines() if ln.strip()}
        assert set(want) <= got, (
            "%s: docs/real_data_runs.json は実データ %s を読むとしているが、この実行の印は %s —— "
            "`py -3.11 tools/record_real_data_runs.py %s` で測り直す"
            % (name, want, sorted(got), name[:-3]))


def test_the_seconds_of_a_script_are_kept(tmp_path):
    """合格しても、時間切れでも、名前と CPU 秒と壁の秒が 1 行になる。"""
    busy = "import time\nend = time.process_time() + 0.5\nwhile time.process_time() < end: pass\n"
    (tmp_path / "busy.py").write_text(busy + "print('PASS')\n", encoding="utf-8")
    (tmp_path / "idle.py").write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    try:
        done = _run_timed([sys.executable, str(tmp_path / "busy.py")], "busy.py", timeout=60)
        assert done.returncode == 0 and done.stdout.strip() == b"PASS"
        cpu, wall = SECONDS["busy.py"]
        assert 0.45 <= cpu <= 5.0 and wall >= 0.45
        with pytest.raises(subprocess.TimeoutExpired):
            _run_timed([sys.executable, str(tmp_path / "idle.py")], "idle.py", timeout=2)
        lines = _seconds_lines({"busy.py", "idle.py", "never.py"})
        assert len(lines) == 2 and all(re.fullmatch(r"PoC seconds \| \w+\.py \| cpu \d+\.\d \| wall \d+\.\d", s) for s in lines), lines
        assert SECONDS["idle.py"][0] < SECONDS["idle.py"][1]
    finally:
        for name in ("busy.py", "idle.py"):
            SECONDS.pop(name, None)


def test_the_gate_actually_sees_all_of_them():
    """門が空振りしていないこと(数える側の検算)。"""
    assert len(_poc_paths()) >= _size_floor("examples_poc_files"), \
        [p.name for p in _poc_paths()]
