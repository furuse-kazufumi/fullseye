# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""``fullseye setup`` — 対話的な初期設定(環境を調べ、1 問ずつ聞いて、やったことと次の一手を出す)。

``pip install fullseye`` の後に「何をすれば使えるのか」が分からない、という声への答え。標準ライブラリだけで動く
(``input()`` と ``subprocess``)。

* まず環境を調べて表示する(doctor): Python / fullseye / Qt / 任意依存 / Claude Code の RAG skill と MCP。
* 次に 1 問ずつ聞く(Enter で既定): 用途 → Studio の登録 → 足りない依存 → AI 連携 → (最後に)Studio を開くか。
  pip は**実行するコマンドを見せてから**走らせる。黙って入れない。
* ``--yes`` は全部既定で無人実行(窓は開かない)、``--dry-run`` は何も変えず予定だけ表示。
  標準入力が端末でなく ``--yes`` / ``--dry-run`` も無いときは、質問せず案内だけ出して終了コード 0
  (CI やパイプで止まらない)。
* 表示は日本語 / 英語(ロケールで選び、``--lang`` か環境変数 ``FULLSEYE_LANG`` で上書き)。
"""
from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import os
import re
import subprocess
import sys
import sysconfig
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from fullseye.license_policy import STRONG_COPYLEFT_EXTRAS
from fullseye.shellquote import render_powershell_command

# (extra 名, import 名, pip の配布名, 説明 ja, 説明 en) — pyproject の extras と対応。
PROBES = [
    ("gui", "PySide6", "PySide6-Essentials", "Studio の画面(標準で導入)", "Studio GUI (installed by default)"),
    ("opencv", "cv2", "opencv-python", "OpenCV 系の op / 画像 I/O", "OpenCV ops / image I/O"),
    ("skimage", "skimage", "scikit-image", "scikit-image 系の op", "scikit-image ops"),
    ("pil", "PIL", "Pillow", "Pillow(画像の読み書き)", "Pillow (image read/write)"),
    ("wavelets", "pywt", "PyWavelets", "ウェーブレット", "wavelets"),
    ("gpu", "torch", "torch", "GPU / torch 系", "GPU / torch ops"),
    ("kornia", "kornia", "kornia", "torch 画像演算", "torch image ops"),
    ("cupy", "cupy", "cupy-cuda12x", "CUDA 配列", "CUDA arrays"),
    ("video", "imageio", "imageio", "動画入出力", "video I/O"),
    ("volume", "SimpleITK", "SimpleITK", "医用ボリューム入力", "volumetric import"),
    ("xlsx", "openpyxl", "openpyxl", "Excel レポート", "Excel reports"),
    ("gi", "mitsuba", "mitsuba", "大域照明レンダリング", "global-illumination rendering"),
    ("extra", "SimpleITK", "SimpleITK", "医用画像・追加画像処理", "medical imaging / extra image ops"),
    ("mahotas", "mahotas", "mahotas", "追加画像処理", "extra image ops"),
    ("handpose", "mediapipe", "mediapipe", "手の姿勢推定", "hand-pose estimation"),
    ("e57", "pye57", "pye57", "E57 点群入出力", "E57 point-cloud I/O"),
    ("astropy", "astropy", "astropy", "天文 FITS 検証", "astronomy/FITS verification"),
    ("plyfile", "plyfile", "plyfile", "PLY 検証用 reader", "PLY verification reader"),
]
# importlib.metadata で取れないとき(checkout 直読みなど)の代替。
_FALLBACK_REQ = {
    # gui is an empty compatibility extra, but keep the standard requirement here
    # so checkout-side diagnostics and regression tests share one exact constraint.
    "gui": ["PySide6-Essentials>=6.5,!=6.12.0"],
    "opencv": ["opencv-python>=4.10.0.84"],
    "wavelets": ["PyWavelets>=1.6"],
    "gpu": ["torch>=2.13", "kornia>=0.9", "cupy-cuda12x>=14; platform_system != 'Darwin'"],
    "gi": ["mitsuba>=3.5"],
    "extra": ["mahotas>=1.4", "SimpleITK>=2.2"],
    "handpose": ["mediapipe>=0.10.30"],
    "volume": ["SimpleITK>=2.2"],
    "e57": ["pye57>=0.4"],
    "export-verify": ["pye57>=0.4", "astropy>=7.0", "plyfile>=1.0"],
}
# 用途ごとの「入れておくと良い」軽い extras(torch / GPU は重いので勧めない。報告だけする)。
RECOMMENDED = {"studio": [], "python": ["opencv", "skimage"], "ai": []}

# ``fullseye setup`` の既定は「可能な限り全部入り」。一括の ``pip install
# fullseye[all]`` は、1 個の OS/Python 非対応 wheel が失敗した時に残りまで巻き込んで
# 止まる。そのため extra ごとに独立した pip を走らせ、成功・失敗・CUDA 不在を最後に表で
# 出す。size_mb は 2026-11-24 に PyPI の各 direct wheel から読んだ最大ダウンロード量の
# 目安(依存先の合計ではない)。
# The groups deliberately isolate failures: one unavailable wheel must not stop later
# extras.  ``size_mb`` is the measured largest direct wheel, not transitive size.
FULL_SETUP_GROUPS = (
    ("opencv", 80), ("wavelets", 5), ("gpu", 540), ("gi", 70),
    ("extra", 55), ("handpose", 45), ("volume", 55), ("e57", 20),
)
# GPL を含む検証専用 extra は、既定の全導入から外して明示指定だけを許す。
# A GPL-bearing verification extra is explicit opt-in, never part of default all-in setup.
RESTRICTED_SETUP_GROUPS = (("export-verify", 30),)

M = {
    "ja": {
        "hdr": "== Fullseye セットアップ ==",
        "env": "[環境]",
        "py": "Python",
        "fs": "fullseye",
        "qt": "Studio(Qt)",
        "qt_ok": "開けます(PySide6 %s)",
        "qt_no_dep": "開けません: 標準依存の PySide6-Essentials が見つかりません(Fullseye を再インストールしてください)",
        "qt_no_display": "PySide6 は有りますが、画面(DISPLAY)がありません",
        "opt": "[任意の依存]",
        "have": "あり",
        "miss": "なし",
        "ai": "[AI 連携]",
        "skill_yes": "Claude Code の RAG skill: 登録済み",
        "skill_no": "Claude Code の RAG skill: 未登録",
        "mcp_yes": "MCP: 登録済み(Claude の user スコープに fullseye あり)",
        "mcp_stale_local": ("注意: このフォルダには古い形の MCP 登録(local スコープ、"
                            "command が裸の fullseye-mcp)がある。local の登録は user より優先されるので、"
                            "このフォルダでは古い登録が使われる。消すには: claude mcp remove fullseye -s local"),
        "mcp_no": "MCP: 未登録",
        "sc": "[ショートカット]",
        "sc_yes": "Studio: 登録済み",
        "sc_no": "Studio: 未登録",
        "sc_na": "このOSはメニュー登録に対応していません",
        "q_use": "何に使いますか? 1=Studio で触る  2=Python から使う  3=AI から使う (複数可、既定=全部)",
        "q_sc": "Studio をスタートメニュー(アプリ一覧)に登録しますか?",
        "q_desktop": "デスクトップにも置きますか?",
        "q_dep": "足りない任意依存を可能な限り全部入れますか? (%s)",
        "q_rag": "Claude Code に fullseye の RAG skill を登録しますか? (~/.claude/skills)",
        "q_open": "いま Studio を開きますか?",
        "cmd": "実行するコマンド:",
        "plan": "[予定]",
        "dry": "(--dry-run: 何も変更していません)",
        "done_hdr": "[やったこと]",
        "next_hdr": "[次の一手]",
        "nothing": "(変更なし)",
        "p_dep": "依存を入れる: %s",
        "p_sc": "Studio をメニューに登録する(%s)",
        "p_rag": "RAG skill を登録する(%s)",
        "did_dep": "依存を入れた: %s",
        "fail_dep": "依存の導入に失敗(終了コード %s)。上のコマンドを手で実行してください",
        "did_sc": "Studio を登録: %s",
        "fail_sc": "Studio の登録に失敗: %s",
        "did_rag": "RAG skill を登録: %s",
        "fail_rag": "RAG skill の登録に失敗: %s",
        "did_open": "Studio を起動した",
        "fail_open": "Studio の起動に失敗: %s",
        "skip_yes_open": "(--yes では窓を開きません。開くには fullseye-studio)",
        "mcp_ex": "MCP の設定(Claude Code):",
        "mcp_auto": "Claude Code が見つかったので MCP を登録する",
        "mcp_manual": "Claude Code が見つからないため、MCP の登録コマンドだけを表示する",
        "mcp_cmd_unsafe": ("Claude Code は見つかったが、MCP は自動では登録しない: %(path)s に cmd.exe が特別に読む文字 "
                           "%(ch)s があり、claude.cmd を通すとパスがそこで切れるため。下の JSON の \"mcpServers\" の中身を "
                           "%(file)s の一番外の \"mcpServers\" に足すか、%(move)sをその文字が無いフォルダへ入れ直して "
                           "setup をもう一度回す"),
        "mcp_move_claude": "Claude Code(claude.cmd)",
        "mcp_move_fullseye": "Fullseye の入った Python 環境",
        "p_mcp_unsafe": "MCP は自動では登録しない(%(path)s の文字 %(ch)s で claude.cmd がパスを切るため)",
        "skip_mcp": "%(path)s の文字 %(ch)s で claude.cmd がパスを切る。上の JSON を %(file)s に足す",
        "p_mcp": "MCP を登録する(Claude Code の user スコープ %s。どのフォルダでも使える)",
        "did_mcp": "MCP を登録した",
        "fail_mcp": "MCP の登録に失敗: %s",
        "pip_hdr": "[依存の導入予定] (各行は独立に実行します。サイズは direct wheel の目安)",
        "result_hdr": "[導入結果]",
        "skip_gpu": "GPU(CUDA)が見つからないため GPU extra を飛ばした",
        "skip_gpl": STRONG_COPYLEFT_EXTRAS["export-verify"]["reason_ja"],
        "gpu_note": "GPU(torch)は CUDA を検出した環境でだけ全部入りに含めます。",
        "next_studio": "Studio を開く: スタートメニューの Fullseye Studio、または  fullseye-studio",
        "next_py": "Python から: import fullseye; fullseye.apply(img, \"sobel_amp\")   (README の Quickstart)",
        "next_ai": "AI から: Claude Code を開いて画像処理の質問をする / fullseye-rag search \"ノイズ除去\"",
        "next_ai_json": ("AI から: 上の JSON を %s に足してから、Claude Code を開いて画像処理の質問をする / "
                         "fullseye-rag search \"ノイズ除去\""),
        "next_help": "コマンド一覧: fullseye --help    もう一度: fullseye setup",
        "noninter": "標準入力が端末でないため質問しません(案内だけ表示)。対話するには端末で fullseye setup、"
                    "無人なら fullseye setup --yes。",
        "bad": "もう一度入力してください(Enter で既定)",
        "g_head": "Fullseye へようこそ。 全部入れる: fullseye setup --yes",
        "g_title": "使い方の入口(次の 3 手):",
        "g_1": "1. Studio を開く(画面で触る)",
        "g_1b": "   スタートメニューに登録",
        "g_2": "2. Python から 3 行で使う",
        "g_3": "3. AI から使う(Claude Code など)",
        "g_tail": "コマンド一覧: fullseye --help    演算子を探す: fullseye ops --search edge    (English: FULLSEYE_LANG=en)",
    },
    "en": {
        "hdr": "== Fullseye setup ==",
        "env": "[Environment]",
        "py": "Python",
        "fs": "fullseye",
        "qt": "Studio (Qt)",
        "qt_ok": "can open (PySide6 %s)",
        "qt_no_dep": "cannot open: the required PySide6-Essentials is missing (reinstall fullseye)",
        "qt_no_display": "PySide6 is installed but there is no display (DISPLAY)",
        "opt": "[Optional dependencies]",
        "have": "yes",
        "miss": "no",
        "ai": "[AI integration]",
        "skill_yes": "Claude Code RAG skill: registered",
        "skill_no": "Claude Code RAG skill: not registered",
        "mcp_yes": "MCP: registered (fullseye is in the Claude user scope)",
        "mcp_stale_local": ("Note: this folder has an old-form MCP registration "
                            "(local scope, bare command fullseye-mcp). Local registrations take precedence "
                            "over user ones, so this folder still uses the old one. "
                            "To remove it: claude mcp remove fullseye -s local"),
        "mcp_no": "MCP: not registered",
        "sc": "[Shortcuts]",
        "sc_yes": "Studio: registered",
        "sc_no": "Studio: not registered",
        "sc_na": "menu shortcuts are not supported on this OS",
        "q_use": "What will you use it for? 1=Studio (GUI)  2=from Python  3=from an AI (several ok; default=all)",
        "q_sc": "Add Studio to the Start menu / application menu?",
        "q_desktop": "Also put it on the desktop?",
        "q_dep": "Install every available optional dependency? (%s)",
        "q_rag": "Register the fullseye RAG skill with Claude Code? (~/.claude/skills)",
        "q_open": "Open Studio now?",
        "cmd": "Command to run:",
        "plan": "[Plan]",
        "dry": "(--dry-run: nothing was changed)",
        "done_hdr": "[What was done]",
        "next_hdr": "[Next steps]",
        "nothing": "(no changes)",
        "p_dep": "install dependencies: %s",
        "p_sc": "register Studio in the menu (%s)",
        "p_rag": "register the RAG skill (%s)",
        "did_dep": "installed dependencies: %s",
        "fail_dep": "dependency install failed (exit code %s). Run the command above by hand",
        "did_sc": "registered Studio: %s",
        "fail_sc": "could not register Studio: %s",
        "did_rag": "registered the RAG skill: %s",
        "fail_rag": "could not register the RAG skill: %s",
        "did_open": "started Studio",
        "fail_open": "could not start Studio: %s",
        "skip_yes_open": "(--yes never opens a window; run fullseye-studio to open it)",
        "mcp_ex": "MCP setup (Claude Code):",
        "mcp_auto": "Claude Code was found; register MCP",
        "mcp_manual": "Claude Code was not found; show the MCP command only",
        "mcp_cmd_unsafe": ("Claude Code was found, but MCP is not registered automatically: %(path)s has %(ch)s, a "
                           "character that cmd.exe treats specially, and claude.cmd would cut the path there. Add what "
                           "is inside \"mcpServers\" in the JSON below to the top-level \"mcpServers\" in %(file)s, or "
                           "reinstall %(move)s in a folder without that character and run setup again"),
        "mcp_move_claude": "Claude Code (claude.cmd)",
        "mcp_move_fullseye": "the Python environment that has Fullseye",
        "p_mcp_unsafe": "MCP is not registered automatically (claude.cmd would cut %(path)s at %(ch)s)",
        "skip_mcp": "claude.cmd would cut %(path)s at %(ch)s; add the JSON above to %(file)s",
        "p_mcp": "register MCP (Claude Code user scope in %s, used from every folder)",
        "did_mcp": "registered MCP",
        "fail_mcp": "could not register MCP: %s",
        "pip_hdr": "[Dependency plan] (each row runs independently; size is a direct-wheel estimate)",
        "result_hdr": "[Installation results]",
        "skip_gpu": "skipped the GPU extra because CUDA was not detected",
        "skip_gpl": STRONG_COPYLEFT_EXTRAS["export-verify"]["reason_en"],
        "gpu_note": "GPU (torch) is included only when CUDA is detected.",
        "next_studio": "Open Studio: 'Fullseye Studio' in the Start menu, or  fullseye-studio",
        "next_py": "From Python: import fullseye; fullseye.apply(img, \"sobel_amp\")   (README Quickstart)",
        "next_ai": "From an AI: open Claude Code and ask an image-processing question / fullseye-rag search \"remove noise\"",
        "next_ai_json": ("From an AI: add the JSON above to %s, then open Claude Code and ask an image-processing "
                         "question / fullseye-rag search \"remove noise\""),
        "next_help": "All commands: fullseye --help    Run again: fullseye setup",
        "noninter": "stdin is not a terminal, so no questions are asked (guidance only). For the interactive flow run "
                    "fullseye setup in a terminal; for unattended use fullseye setup --yes.",
        "bad": "Please try again (Enter for the default)",
        "g_head": "Welcome to Fullseye. Install everything: fullseye setup --yes",
        "g_title": "Where to start (next 3 steps):",
        "g_1": "1. Open Studio (the GUI)",
        "g_1b": "   Add it to the Start menu",
        "g_2": "2. Use it from Python in 3 lines",
        "g_3": "3. Use it from an AI (Claude Code etc.)",
        "g_tail": "All commands: fullseye --help    Find an operator: fullseye ops --search edge    (Japanese: FULLSEYE_LANG=ja)",
    },
}


# --------------------------------------------------------------------------- 言語
def detect_lang(env: Optional[Dict[str, str]] = None, override: Optional[str] = None) -> str:
    """ja / en。引数 > FULLSEYE_LANG > OS の表示言語 > LANG 系の環境変数。"""
    e = os.environ if env is None else env
    for v in (override, e.get("FULLSEYE_LANG")):
        if v and v.lower()[:2] in ("ja", "en"):
            return v.lower()[:2]
    if sys.platform == "win32" and env is None:
        try:
            import ctypes
            if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0xFF == 0x11:     # LANG_JAPANESE
                return "ja"
            return "en"
        except Exception:
            pass
    for k in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if (e.get(k) or "").lower().startswith("ja"):
            return "ja"
    return "en"


def guidance(lang: str) -> str:
    """引数なしの ``fullseye`` と、非端末の ``fullseye setup`` が出す案内。"""
    m = M[lang]
    register = claude_register_commands()
    alt = ["      or: " + command for command in register[1:]]
    return "\n".join([
        m["g_head"], "", m["g_title"],
        "  " + m["g_1"], "      fullseye-studio",
        "  " + m["g_1b"], "      fullseye-studio --install-shortcuts   (+ --desktop)",
        "  " + m["g_2"], "      import fullseye, numpy as np",
        "      img = np.random.rand(64, 64)",
        "      print(fullseye.apply(img, \"sobel_amp\").shape)",
        "  " + m["g_3"], "      fullseye-rag",
        "      " + register[0], *alt,
        "", m["g_tail"], ""])


# --------------------------------------------------------------------------- doctor
def _has(mod: str) -> bool:
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError, ValueError):
        return False


def _path_executable(name: str) -> Optional[str]:
    """PATH の絶対ディレクトリだけから実行物を探す(cwd は探索しない) / search absolute PATH entries only."""
    names = [name]
    if sys.platform == "win32" and not Path(name).suffix:
        # Windows は拡張子の無い名前(npm が置く sh の台本など)を起動できないので、PATHEXT の名前を先に探す。
        # Prefer PATHEXT names: npm puts an extensionless sh shim next to claude.cmd (WinError 193).
        # 項目の前後の空白は外す(".CMD " のままだと "claude.cmd " を返し、守りが .cmd と見なさない)。
        exts = [ext.strip() for ext in os.environ.get("PATHEXT", ".EXE;.CMD;.BAT").split(";")]
        names = [name + ext.lower() for ext in exts if ext] + names
    for raw in os.environ.get("PATH", "").split(os.pathsep):
        if not raw:
            continue
        base = Path(raw)
        if not base.is_absolute():
            continue
        for candidate_name in names:
            candidate = base / candidate_name
            try:
                if candidate.is_file() and (sys.platform == "win32" or os.access(candidate, os.X_OK)):
                    return str(candidate)
            except OSError:
                pass
    return None


def _ver(dist: str) -> str:
    try:
        return importlib.metadata.version(dist)
    except importlib.metadata.PackageNotFoundError:
        return ""


def _claude_json_path(home: Path) -> Path:
    """Claude Code の設定ファイル。``CLAUDE_CONFIG_DIR`` があればその下、無ければ ``<home>/.claude.json``。

    Claude Code は ``CLAUDE_CONFIG_DIR`` があると、user スコープも projects もその下の ``.claude.json`` に書く。
    Same file Claude Code uses: ``$CLAUDE_CONFIG_DIR/.claude.json`` when set, else ``~/.claude.json``.
    """
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(config_dir) if config_dir else home) / ".claude.json"


def _claude_json_shown() -> str:
    """予定の行に出す書き先(``CLAUDE_CONFIG_DIR`` があればその下の実パス)/ where the user scope lives, for display."""
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    return str(Path(config_dir) / ".claude.json") if config_dir else "~/.claude.json"


#: 設定の JSON の入れ子の上限。Python 3.14 の json は深い入れ子でも RecursionError を出さずに読むので、
#: 版によらず同じ結果になるよう、読む前に数えて断る / a version-independent nesting limit.
_CLAUDE_JSON_MAX_DEPTH = 512


def _json_depth_exceeds(text: str, limit: int) -> bool:
    """文字列の外の ``[`` と ``{`` の入れ子が ``limit`` を超えるか / bracket depth outside strings."""
    depth, in_str, esc = 0, False, False
    for ch in text:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch in "[{":
            depth += 1
            if depth > limit:
                return True
        elif ch in "]}":
            depth -= 1
    return False


def _read_claude_json(home: Path) -> Dict[str, object]:
    """Claude Code の設定(``_claude_json_path``)を読む。読めない・壊れている・深すぎる・dict でなければ空の dict / never raises."""
    try:
        text = _claude_json_path(home).read_text(encoding="utf-8")
        if _json_depth_exceeds(text, _CLAUDE_JSON_MAX_DEPTH):
            return {}
        data = json.loads(text)
    except (OSError, ValueError, RecursionError):      # 古い版の深すぎる入れ子は RecursionError / too deeply nested
        return {}
    return data if isinstance(data, dict) else {}


def _mcp_registered(home: Path, settings: Optional[Dict[str, object]] = None) -> bool:
    """Claude Code の user スコープ(``~/.claude.json`` の最上位の ``mcpServers``)に ``fullseye`` があるか。

    プロジェクト(local スコープ)だけにある登録は数えない。そのフォルダの外では繋がらないため。
    読めない・壊れた JSON は False(「登録済み」と誤って言わない向き)。
    Only the user scope counts; project-only (local) entries and unreadable settings are "not registered".
    ``settings`` は読み済みの設定(``collect_env`` が 1 回だけ読んで渡す)/ already-read settings, if any.
    """
    servers = (_read_claude_json(home) if settings is None else settings).get("mcpServers")
    return isinstance(servers, dict) and "fullseye" in servers


_BARE_MCP_COMMAND = re.compile(r"fullseye-mcp(?:\.exe|\.cmd|\.bat)?", re.IGNORECASE)


def _same_folder(a: str, b: str) -> bool:
    """Claude Code の projects のキー(ドライブ名とスラッシュの形)と今のフォルダを比べる / compare folder keys."""
    def norm(p: str) -> str:
        return os.path.normcase(os.path.normpath(os.path.abspath(p)))
    try:
        return norm(a) == norm(b)
    except (TypeError, ValueError, OSError):
        return False


def _git_root(folder: Path) -> Optional[Path]:
    """``folder`` から上へたどって、最初に ``.git`` がある所(git の根)。無ければ None / nearest ``.git`` folder."""
    for candidate in (folder, *folder.parents):
        try:
            if (candidate / ".git").exists():
                return candidate
        except OSError:
            return None
    return None


def _project_key_candidates(here: Path) -> List[str]:
    """Claude Code がこのフォルダで使うプロジェクトのキーの候補。

    Claude Code は、junction などをたどった実パスと、そこから上へたどった git の根をキーにする
    (2.1.351 で確かめた: git の下のフォルダで ``claude mcp add`` を回すと ``[project: <git の根>]``)。
    今のフォルダそのものも候補に残す。
    The folder itself, its real path, and the git root above either one.
    """
    here = Path(os.path.abspath(str(here)))
    folders = [here]
    try:
        real = Path(os.path.realpath(str(here)))
    except (OSError, ValueError):
        real = here
    if real not in folders:
        folders.append(real)
    for folder in list(folders):
        root = _git_root(folder)
        if root is not None and root not in folders:
            folders.append(root)
    return [str(folder) for folder in folders]


def _stale_local_mcp(home: Path, cwd: Optional[Path] = None,
                     settings: Optional[Dict[str, object]] = None) -> bool:
    """今のフォルダの local スコープに、1.3.0 の setup が書いた形(裸の ``fullseye-mcp``)の登録があるか。

    local の登録は user より優先されるので、あるとこのフォルダでは古い登録が使われ続ける。
    「今のフォルダ」のキーは Claude Code と同じく、実パスと git の根も候補にする(``_project_key_candidates``)。
    読むだけで、書き換えも削除もしない。読めない設定は False。
    Detect (never rewrite) an old local-scope ``fullseye`` entry whose command is the bare console name.
    ``settings`` は読み済みの設定(``collect_env`` が 1 回だけ読んで渡す)/ already-read settings, if any.
    """
    projects = (_read_claude_json(home) if settings is None else settings).get("projects")
    if not isinstance(projects, dict):
        return False
    try:
        candidates = _project_key_candidates(cwd if cwd is not None else Path.cwd())
    except (OSError, ValueError):
        return False
    for key, project in projects.items():
        if not isinstance(key, str) or not isinstance(project, dict):
            continue
        if not any(_same_folder(key, here) for here in candidates):
            continue
        servers = project.get("mcpServers")
        server = servers.get("fullseye") if isinstance(servers, dict) else None
        command = server.get("command") if isinstance(server, dict) else None
        if isinstance(command, str) and _BARE_MCP_COMMAND.fullmatch(command.strip()):
            return True
    return False


def collect_env(home: Optional[Path] = None) -> Dict[str, object]:
    """環境の事実を集める(``fullseye doctor`` 相当。何も変更しない)。"""
    home = home or Path.home()
    info: Dict[str, object] = {"python": sys.version.split()[0], "executable": sys.executable,
                               "venv": sys.prefix != getattr(sys, "base_prefix", sys.prefix)}
    try:
        import fullseye
        info["fullseye"] = fullseye.version()
    except Exception as e:      # noqa: BLE001 — 版が取れないことは報告に回す
        info["fullseye"] = "?(%s)" % type(e).__name__
    probes = {}
    for extra, mod, dist, *_ in PROBES:
        probes[extra] = {"installed": _has(mod), "version": _ver(dist) if _has(mod) else ""}
    info["probes"] = probes
    qt = probes["gui"]["installed"]
    display = sys.platform in ("win32", "darwin") or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
                                                          or os.environ.get("QT_QPA_PLATFORM"))
    info["qt"] = "ok" if qt and display else ("no_display" if qt else "no_dep")
    try:
        from fullseye import rag_setup
        info["skill"] = (rag_setup.default_target() / rag_setup.SKILL_NAME).exists()
    except Exception:           # noqa: BLE001
        info["skill"] = False
    claude_settings = _read_claude_json(home)          # 大きいことがあるので 1 回だけ読む / read once
    info["mcp"] = _mcp_registered(home, claude_settings)
    info["mcp_local_stale"] = _stale_local_mcp(home, settings=claude_settings)
    info["claude"] = _path_executable("claude") is not None
    try:
        from fullseye import shortcuts as sc
        plat = sc._platform()
        if plat == "win":
            info["shortcut"] = (sc.windows_dirs()["start_menu"] / (sc.APP_NAME + ".lnk")).is_file()
        elif plat == "linux":
            info["shortcut"] = (sc._xdg_data() / "applications" / "fullseye-studio.desktop").is_file()
        else:
            info["shortcut"] = None
    except Exception:           # noqa: BLE001
        info["shortcut"] = None
    return info


def format_report(info: Dict[str, object], lang: str) -> str:
    m = M[lang]
    L = [m["hdr"], "", m["env"],
         "  %-12s %s  (%s%s)" % (m["py"], info["python"], info["executable"], ", venv" if info["venv"] else ""),
         "  %-12s %s" % (m["fs"], info["fullseye"])]
    pr = info["probes"]
    if info["qt"] == "ok":
        L.append("  %-12s %s" % (m["qt"], m["qt_ok"] % (pr["gui"]["version"] or "?")))
    else:
        L.append("  %-12s %s" % (m["qt"], m["qt_no_display"] if info["qt"] == "no_display" else m["qt_no_dep"]))
    L += ["", m["opt"]]
    for extra, _mod, dist, ja, en in PROBES:
        p = pr[extra]
        L.append("  %-14s %-4s %s" % (dist, m["have"] if p["installed"] else m["miss"],
                                      (p["version"] + "  " if p["version"] else "") + (ja if lang == "ja" else en)))
    L += ["", m["ai"], "  " + (m["skill_yes"] if info["skill"] else m["skill_no"]),
          "  " + (m["mcp_yes"] if info["mcp"] else m["mcp_no"])]
    if info.get("mcp_local_stale"):
        L.append("  " + m["mcp_stale_local"])
    L += ["", m["sc"]]
    sc = info["shortcut"]
    L.append("  " + (m["sc_na"] if sc is None else (m["sc_yes"] if sc else m["sc_no"])))
    return "\n".join(L) + "\n"


# --------------------------------------------------------------------------- pip
def requirements_for(extras: Sequence[str]) -> List[str]:
    """extras に対応する任意要件(``opencv-python>=4.10.0.84`` など)。fullseye 自身は入れ直さない。"""
    out: List[str] = []
    try:
        reqs = importlib.metadata.requires("fullseye") or []
    except importlib.metadata.PackageNotFoundError:
        reqs = []
    for x in extras:
        if x in ("gui", "pil"):           # standard dependencies; these remain only as pip compatibility aliases
            continue
        found = []
        for r in reqs:
            if ";" in r:
                spec, marker = r.split(";", 1)
                # Keep platform markers (notably cupy on non-macOS) while making
                # the extra predicate true for this direct pip invocation.
                if re.search(r"\bextra\s*==\s*['\"]%s['\"]" % re.escape(x), marker):
                    clean = re.sub(r"\bextra\s*==\s*['\"]%s['\"]" % re.escape(x),
                                   "python_version >= '0'", marker)
                    found.append(spec.strip() + ";" + clean.strip())
        # editable install は pyproject 編集前の metadata を残しうる。チェックインした
        # fallback も併合し、古い metadata で明示 setup の依存を落とさない。
        # Editable installs can retain metadata from before a local pyproject edit;
        # merge the checked-in fallback so an explicit plan omits no declared package.
        for r in [*found, *_FALLBACK_REQ.get(x, [])]:
            if r not in out:
                out.append(r)
    return out


def pip_command(reqs: Sequence[str]) -> List[str]:
    return [sys.executable, "-m", "pip", "install", *reqs]


_GROUP_PROBES = {
    "opencv": ("opencv",), "wavelets": ("wavelets",),
    "gpu": ("gpu", "kornia", "cupy"), "gi": ("gi",),
    "extra": ("extra", "mahotas"), "handpose": ("handpose",),
    "volume": ("volume",), "e57": ("e57",), "export-verify": ("e57", "astropy", "plyfile"),
}


def cuda_available() -> bool:
    """CUDA を使えるときだけ GPU extra を予定に入れる。

    torch を import して初回セットアップを重くしない。NVIDIA の公式 CLI が応答した
    場合だけ True にするので、判定できない環境で巨大な GPU wheel を始めない。
    Return true only when ``nvidia-smi`` proves a CUDA GPU is usable; do not import torch.
    """
    exe = _path_executable("nvidia-smi")
    if not exe:
        return False
    try:
        return subprocess.run([exe, "--query-gpu=name", "--format=csv,noheader"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=5, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def planned_dependency_groups(info: Dict[str, object], *, has_cuda: Optional[bool] = None,
                              include: Sequence[str] = ()) -> List[tuple[str, int, List[str]]]:
    """未導入の全部入り extra を単位で返す / return missing all-in groups without propagating failures."""
    has_cuda = cuda_available() if has_cuda is None else has_cuda
    probes = info.get("probes", {})
    groups = []
    groups_to_consider = FULL_SETUP_GROUPS + tuple(
        group for group in RESTRICTED_SETUP_GROUPS if group[0] in set(include))
    for extra, size_mb in groups_to_consider:
        if extra == "gpu" and not has_cuda:
            continue
        names = _GROUP_PROBES[extra]
        missing = any(not bool((probes.get(name) or {}).get("installed")) for name in names)
        reqs = requirements_for([extra])
        if missing and reqs:
            groups.append((extra, size_mb, reqs))
    return groups


def full_install_ready(info: Optional[Dict[str, object]] = None, *, has_cuda: Optional[bool] = None) -> bool:
    """既定の全部入りが済んでいるか / whether environment-possible extras plus RAG are complete."""
    info = collect_env() if info is None else info
    if planned_dependency_groups(info, has_cuda=has_cuda):
        return False
    return bool(info.get("skill")) and (not info.get("claude") or bool(info.get("mcp")))


def full_install_hint(lang: str, info: Optional[Dict[str, object]] = None) -> str:
    """初回 CLI/Studio に 1 行だけ出す安全な全部入りコマンド / one safe one-line all-in command."""
    if full_install_ready(info):
        return ""
    return "fullseye setup --yes"


def _mcp_scripts_dir() -> Path:
    """いま動いている Python の scripts フォルダ / the running interpreter's console-script folder."""
    return Path(sysconfig.get_path("scripts"))


def _mcp_module_command() -> List[str]:
    """絶対パスの Python で ``-P -m fullseye.mcp`` を起動する形 / absolute interpreter + ``-P``.

    ``-P`` は外さない: クライアントはプロジェクトのフォルダでサーバーを起動するので、無いとそこの
    ``fullseye/`` フォルダを先に読む。Keep ``-P`` so a project-local ``fullseye/`` folder is never imported.
    """
    return [os.path.abspath(sys.executable), "-P", "-m", "fullseye.mcp"]


def mcp_server_command() -> List[str]:
    """MCP クライアントに登録するサーバーの起動コマンド(常に絶対パス、裸の名前は使わない)。

    scripts フォルダに console script ``fullseye-mcp`` が実在すればその絶対パス 1 つ、無ければ
    ``<python の絶対パス> -P -m fullseye.mcp``。クライアントの PATH や activate に依らずに繋がる。
    Absolute console script when it exists next to this interpreter, else the absolute ``-P -m`` form.
    """
    name = "fullseye-mcp" + (".exe" if sys.platform == "win32" else "")
    try:
        script = _mcp_scripts_dir() / name
        if script.is_file():
            return [os.path.abspath(str(script))]
    except (OSError, TypeError, KeyError):
        pass
    return _mcp_module_command()


def _claude_add_args(target: Sequence[str], claude: str = "claude") -> List[str]:
    """``claude mcp add --scope user fullseye -- <target>``(``--scope`` は名前の前)/ user scope add."""
    return [claude, "mcp", "add", "--scope", "user", "fullseye", "--", *target]


def claude_register_commands() -> List[str]:
    """Claude Code に貼る MCP 登録コマンド(user スコープ・絶対パス・PowerShell で貼れる引用)。

    1 つ目が既定(``fullseye-mcp`` の絶対パス。無ければ ``<python> -P -m fullseye.mcp``)、2 つ目は
    ``-P -m`` の代替(1 つ目と同じなら無い)。setup の案内・``fullseye-rag`` の最後の案内・``fullseye-mcp --help``
    が同じ形を出すための共通の組み立て(F2, 2026-12-21: 他の入口が 1.3.0 の裸の local 登録を勧めていた)。
    The pasteable Claude Code registration commands shared by setup, ``fullseye-rag`` and ``fullseye-mcp --help``.
    """
    target = mcp_server_command()
    module = _mcp_module_command()
    commands = [render_powershell_command(_claude_add_args(target))]
    if target != module:
        commands.append(render_powershell_command(_claude_add_args(module)))
    return commands


# cmd.exe が引数の中で特別に読む文字。.cmd/.bat(npm の claude.cmd など)は cmd.exe を通って起動するので、
# 引数にこれがあると、パスがそこで切れたり、後ろが別のコマンドとして走ったりする(BatBadBut の型)。
# Characters cmd.exe interprets in the arguments of a .cmd/.bat launcher: an unquoted & cuts the path there and
# runs the rest as another command; % and ! expand variables even inside quotes; " and ^ change the quoting.
_CMD_SPECIAL = frozenset('&|<>^%!"()\r\n')
# " で囲まれた部分の中でも危ない文字。subprocess.list2cmdline は空白かタブを含む引数を " で囲み、その中の
# & | < > ^ ( ) は cmd.exe に読まれない。% と ! は囲みの中でも変数として展開されうる。" と改行は囲みを壊す。
# Still special inside the double quotes list2cmdline puts around an argument with a space or a tab.
_CMD_SPECIAL_QUOTED = frozenset('%!"\r\n')
# claude.cmd 自身のパス。setup はいつも " で囲んで起動するが(_default_run)、npm のシムは自分のフォルダを
# ``SET dp0=%~dp0`` で囲まずに展開するので、( ) の他は切れる。( ) は、シムの中でも " の中でしか使われない。
# The launcher path itself: always started quoted, but npm's cmd-shim expands its folder unquoted (SET dp0=%~dp0).
_CMD_SPECIAL_LAUNCHER = _CMD_SPECIAL - frozenset("()")


def _is_cmd_launcher(path: str) -> bool:
    """.cmd/.bat か(cmd.exe を通って起動するか)。Windows と同じく、名前の後ろの空白と ``.`` は無視する。

    A ``.cmd``/``.bat`` launcher, ignoring trailing spaces and dots in the name as Windows does.
    """
    return os.path.splitext(str(path).rstrip(" ."))[1].lower() in (".cmd", ".bat")


def _cmd_shim_problem(cmd: Sequence[str]) -> Optional[Tuple[int, str, str]]:
    """cmd.exe が読み直してパスを切る ``(部分の番号, 部分, 文字)``。無ければ None / the part and character cmd.exe would cut.

    ``cmd[0]`` が .cmd/.bat の時だけ見る(.exe は cmd.exe を通らない)。部分ごとに、list2cmdline が " で囲むか
    (空白かタブを含むか)で危ない文字が変わる。``cmd[0]`` は ``_CMD_SPECIAL_LAUNCHER`` で見る。
    """
    if not cmd or not _is_cmd_launcher(cmd[0]):
        return None
    for i, part in enumerate(cmd):
        if i == 0:
            special = _CMD_SPECIAL_LAUNCHER
        elif " " in part or "\t" in part:       # list2cmdline と同じ条件で " で囲まれる / quoted by list2cmdline
            special = _CMD_SPECIAL_QUOTED
        else:
            special = _CMD_SPECIAL
        for ch in part:
            if ch in special:
                return i, part, ch
    return None


def _cmd_shim_would_split(cmd: Sequence[str]) -> bool:
    """``cmd[0]`` が .cmd/.bat で、cmd.exe が読み直してパスを切る部分があるか / a .cmd/.bat launch cmd.exe would re-parse.

    True の時は実行しない(fail-closed)。.exe は cmd.exe を通らないので対象外。
    """
    return _cmd_shim_problem(cmd) is not None


def _mcp_unsafe_fields(problem: Tuple[int, str, str], m: Dict[str, str]) -> Dict[str, str]:
    """断った理由の文に入れる値: 切れるパス・文字・JSON を足すファイル・入れ直す物 / fields for the refusal messages.

    入れ直す物は、原因が claude.cmd 自身のパス(番号 0)なら Claude Code、他の部分なら Fullseye の入った環境。
    What to reinstall: Claude Code when the cause is the claude.cmd path itself, else the Fullseye environment.
    """
    index, part, ch = problem
    return {"path": part.replace("\r", "\\r").replace("\n", "\\n"), "ch": repr(ch), "file": _claude_json_shown(),
            "move": m["mcp_move_claude"] if index == 0 else m["mcp_move_fullseye"]}


def mcp_add_command() -> Optional[List[str]]:
    """Claude Code 用の MCP 登録コマンド(user スコープ・絶対パス)。``claude`` が無ければ None。

    user スコープなので、どのフォルダで Claude Code を始めても繋がる。cwd の ``fullseye/`` は読まない。
    User scope + absolute server path: works from any folder and any shell, activated or not.
    """
    claude = _path_executable("claude")
    if not claude:
        return None
    return _claude_add_args(mcp_server_command(), claude)


def _default_run(cmd: List[str]) -> int:
    """コマンドを走らせる。Windows の .cmd/.bat は、``cmd[0]`` をいつも " で囲んだ 1 行で起動する。

    cmd.exe は囲まれていない名前を、空白とタブの他に U+3000・U+00A0・``,`` ``;`` ``=`` でも切り、その手前の名前
    (例えば隣の ``x.cmd``)を走らせる。list2cmdline は空白とタブの時しか囲まない。
    On Windows a .cmd/.bat is started with ``cmd[0]`` always in double quotes: cmd.exe also splits an unquoted
    command name at U+3000, U+00A0, ``,``, ``;`` and ``=``, which list2cmdline does not quote.
    """
    if sys.platform == "win32" and cmd and _is_cmd_launcher(cmd[0]):
        return subprocess.call('"%s" %s' % (cmd[0], subprocess.list2cmdline(cmd[1:])))
    return subprocess.call(cmd)


def _default_launch() -> None:
    exe = sys.executable
    kw: Dict[str, object] = {}
    if sys.platform == "win32":
        w = Path(exe).with_name("pythonw.exe")
        exe = str(w) if w.is_file() else exe
        kw["creationflags"] = 0x00000008 | 0x00000200       # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    from fullseye import shortcuts
    # -P: 作業フォルダ(sys.path[0])を足さない = ホームに置かれた別の studio.py を先に読まない。作業フォルダも setup フォルダ。
    subprocess.Popen([exe, "-P", "-m", "studio"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, cwd=str(shortcuts.launch_workdir()), **kw)


def _default_rag() -> str:
    from fullseye import rag_setup
    dest = rag_setup.install(rag_setup.default_target(), repo=rag_setup.find_repo(), _auto_repo=False)
    from fullseye import shortcuts
    shortcuts.ledger_record("claude_skill", dest)        # 消すときの台帳(推測で消さない)
    return str(dest)


def _default_shortcuts(desktop: bool) -> List[str]:
    from fullseye import shortcuts
    return [str(p) for p in shortcuts.install(desktop=desktop)]


def _stdin_is_terminal() -> bool:
    """標準入力が本物の端末か。Windows では NUL()も isatty() が True を返すので、
    GetConsoleMode で本当のコンソールかを確かめる(NUL を端末と誤認して質問・登録に進まないため)。"""
    if not (sys.stdin and sys.stdin.isatty()):
        return False
    if sys.platform == "win32":
        import ctypes
        import msvcrt
        h = msvcrt.get_osfhandle(sys.stdin.fileno())
        mode = ctypes.c_uint32()
        return bool(ctypes.windll.kernel32.GetConsoleMode(ctypes.c_void_p(h), ctypes.byref(mode)))
    return True


# --------------------------------------------------------------------------- 本体
def main(argv: Optional[Sequence[str]] = None, *, input_fn: Optional[Callable[[str], str]] = None,
         run_fn: Optional[Callable[[List[str]], int]] = None, launch_fn: Optional[Callable[[], None]] = None,
         rag_fn: Optional[Callable[[], str]] = None, shortcuts_fn: Optional[Callable[[bool], List[str]]] = None,
         mcp_fn: Optional[Callable[[List[str]], int]] = None, cuda_fn: Optional[Callable[[], bool]] = None,
         is_tty: Optional[bool] = None, out=None, info: Optional[Dict[str, object]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--uninstall" in argv:           # 後始末は fullseye/uninstall.py(台帳に載った物だけを消す)
        from fullseye import uninstall
        return uninstall.main(argv)
    ap = argparse.ArgumentParser(prog="fullseye setup", description="Interactive first-time setup for Fullseye.")
    ap.add_argument("--uninstall", action="store_true",
                    help="remove what setup created (shortcuts, Claude skill, 'Apps & features' entry); asks about "
                         "settings/cache and pip uninstall. Combine with --yes / --dry-run")
    ap.add_argument("--lang", choices=["ja", "en"], default=None, help="ja / en (default: from the locale)")
    ap.add_argument("--yes", "-y", action="store_true", help="accept every default, unattended (never opens a window)")
    ap.add_argument("--dry-run", "-n", action="store_true", help="show the plan only; change nothing")
    ap.add_argument("--include", action="append", choices=sorted(STRONG_COPYLEFT_EXTRAS), default=[],
                    help="explicitly include a restricted extra (for example: export-verify includes GPL-3.0 plyfile)")
    args = ap.parse_args(argv)
    out = out or sys.stdout
    try:
        out.reconfigure(errors="replace")       # cp932 の端末でも落ちない
    except Exception:       # noqa: BLE001
        pass
    lang = detect_lang(override=args.lang)
    m = M[lang]
    input_fn = input_fn or input
    run_fn = run_fn or _default_run
    launch_fn = launch_fn or _default_launch
    rag_fn = rag_fn or _default_rag
    shortcuts_fn = shortcuts_fn or _default_shortcuts
    mcp_fn = mcp_fn or _default_run
    cuda_fn = cuda_fn or cuda_available
    if is_tty is None:
        try:
            is_tty = _stdin_is_terminal()
        except Exception:       # noqa: BLE001
            is_tty = False

    def say(s: str = "") -> None:
        print(s, file=out)

    info = info or collect_env()
    say(format_report(info, lang))
    auto = args.yes or args.dry_run
    if not is_tty and not auto:
        say(m["noninter"])
        say()
        say(guidance(lang))
        return 0
    interactive = is_tty and not args.yes and not args.dry_run

    def ask(q: str, default: str) -> str:
        if not interactive:
            say("%s  -> %s" % (q, default))
            return default
        try:
            ans = input_fn("%s [%s] " % (q, default)).strip()
        except EOFError:
            return default
        return ans or default

    def yn(q: str, default: bool) -> bool:
        for _ in range(3):
            a = ask(q + (" (Y/n)" if default else " (y/N)"), "Y" if default else "N").lower()
            if a in ("y", "yes", "はい", "ｙ"):
                return True
            if a in ("n", "no", "いいえ", "ｎ"):
                return False
            say(m["bad"])
        return default

    # (1) 用途
    uses: List[str] = []
    for _ in range(3):
        raw = ask(m["q_use"], "1,2,3")
        picked = {"1": "studio", "2": "python", "3": "ai"}
        toks = [t for t in re.split(r"[,\s、]+", raw) if t]
        if toks and all(t in picked for t in toks):
            uses = [picked[t] for t in dict.fromkeys(toks)]
            break
        say(m["bad"])
    uses = uses or ["studio", "python", "ai"]

    plat_ok = info["shortcut"] is not None
    do_sc = do_desktop = False
    if "studio" in uses and plat_ok:
        do_sc = yn(m["q_sc"], True)
        if do_sc:
            do_desktop = yn(m["q_desktop"], False)

    has_cuda = bool(cuda_fn())
    groups = planned_dependency_groups(info, has_cuda=has_cuda, include=args.include) if "python" in uses else []
    do_pip = False
    if groups:
        say()
        say(m["pip_hdr"])
        for extra, size_mb, reqs in groups:
            cmd = pip_command(reqs)
            shown = render_powershell_command(cmd)
            say("  %-14s ~%s MiB  %s" % (extra, size_mb, shown))
        if not has_cuda:
            say("  %-14s %-7s %s" % ("gpu", "skip", m["skip_gpu"]))
        do_pip = yn(m["q_dep"] % ", ".join(x[0] for x in groups), True)
    if "python" in uses and "export-verify" not in args.include:
        # GPL を含む extra は既定から除く理由と明示の戻し方を、実行前にも必ず示す。
        # Explain both the GPL exclusion and the explicit opt-in before any pip command runs.
        say("  export-verify skip    " + m["skip_gpl"])

    do_rag = False
    if "ai" in uses:
        do_rag = (not info["skill"]) and yn(m["q_rag"], True)
    # Tests and embedders must explicitly report Claude Code as present; never let a
    # host executable turn a fake setup run into a real ~/.claude.json mutation.
    mcp_cmd = mcp_add_command() if "ai" in uses and not info["mcp"] and info.get("claude", False) else None
    # npm の claude.cmd は cmd.exe を通るので、パスに & などがあると cmd.exe がそこで切り、後ろを別のコマンドとして
    # 走らせうる。その時は実行せず、JSON の手順だけを出す(fail-closed)。
    # Never run a .cmd launcher whose arguments cmd.exe would re-parse; show the JSON instead.
    mcp_problem = _cmd_shim_problem(mcp_cmd) if mcp_cmd else None
    mcp_unsafe = mcp_problem is not None
    why: Dict[str, str] = _mcp_unsafe_fields(mcp_problem, m) if mcp_problem else {}
    if mcp_unsafe:
        mcp_cmd = None

    plan = []
    if do_pip:
        plan.append(m["p_dep"] % ", ".join(x[0] for x in groups))
    if do_sc:
        plan.append(m["p_sc"] % ("menu + desktop" if do_desktop else "menu"))
    if do_rag:
        plan.append(m["p_rag"] % "~/.claude/skills")
    if mcp_cmd:
        plan.append(m["p_mcp"] % _claude_json_shown())
    elif mcp_unsafe:                    # --dry-run でも理由が分かるように / the reason also shows in --dry-run
        plan.append(m["p_mcp_unsafe"] % why)
    say()
    say(m["plan"])
    for p in plan or [m["nothing"]]:
        say("  - " + p)
    if args.dry_run:
        say(m["dry"])
        return 0

    done: List[str] = []
    failures = 0                        # 失敗した段の数(1 つでもあれば終了コードは 1)
    results: List[tuple[str, str, str]] = []
    if "python" in uses and not has_cuda:
        results.append(("gpu", "skipped", m["skip_gpu"]))
    if "python" in uses and "export-verify" not in args.include:
        results.append(("export-verify", "skipped", m["skip_gpl"]))
    if do_pip:
        for extra, _size_mb, reqs in groups:
            rc = run_fn(pip_command(reqs))
            if rc == 0:
                done.append(m["did_dep"] % extra)
                results.append((extra, "installed", ", ".join(reqs)))
            else:
                done.append(m["fail_dep"] % rc)
                results.append((extra, "failed", "exit code %s" % rc))
                failures += 1
    if do_sc:
        try:
            made = shortcuts_fn(do_desktop)
            done.append(m["did_sc"] % ", ".join(made))
        except Exception as e:      # noqa: BLE001 — 理由を文にして続行
            done.append(m["fail_sc"] % e)
            failures += 1
    if do_rag:
        try:
            done.append(m["did_rag"] % rag_fn())
        except Exception as e:      # noqa: BLE001
            done.append(m["fail_rag"] % e)
            failures += 1
    if mcp_cmd:
        try:
            rc = mcp_fn(mcp_cmd)
            if rc == 0:
                done.append(m["did_mcp"])
                results.append(("mcp", "installed", " ".join(mcp_cmd)))
            else:
                done.append(m["fail_mcp"] % ("exit code %s" % rc))
                results.append(("mcp", "failed", "exit code %s" % rc))
                failures += 1
        except Exception as e:      # noqa: BLE001 -- do not stop other setup steps
            done.append(m["fail_mcp"] % e)
            results.append(("mcp", "failed", str(e)))
            failures += 1
    elif mcp_unsafe:
        results.append(("mcp", "skipped", m["skip_mcp"] % why))

    if "ai" in uses and not info["mcp"]:
        say()
        say(m["mcp_ex"])
        if mcp_cmd:
            say("  " + m["mcp_auto"])
            say("  " + render_powershell_command(mcp_cmd))
        else:
            say("  " + (m["mcp_cmd_unsafe"] % why if mcp_unsafe else m["mcp_manual"]))
            target = mcp_server_command()
            module = _mcp_module_command()
            if not mcp_unsafe:      # 同じ claude.cmd を通る手書きのコマンドは出さない / it would hit the same cmd.exe
                say("  " + render_powershell_command(_claude_add_args(target)))
                if target != module:
                    say("  or: " + render_powershell_command(_claude_add_args(module)))
            # ASCII だけで書く: UTF-8 でない出力(cp932 など)でも、貼れば元のパスに戻る / survives any encoding
            say("  " + json.dumps({"mcpServers": {"fullseye": {"command": target[0], "args": target[1:]}}},
                                  ensure_ascii=True))
    if info["probes"]["gpu"]["installed"] is False and "python" in uses:
        say()
        say(m["gpu_note"])

    if "studio" in uses:
        if args.yes:
            say()
            say(m["skip_yes_open"])
        elif yn(m["q_open"], True):
            try:
                launch_fn()
                done.append(m["did_open"])
            except Exception as e:      # noqa: BLE001
                done.append(m["fail_open"] % e)
                failures += 1

    say()
    if results:
        say(m["result_hdr"])
        say("  %-14s %-10s %s" % ("component", "result", "detail"))
        for name, status, detail in results:
            say("  %-14s %-10s %s" % (name, status, detail))
        say()
    say(m["done_hdr"])
    for d in done or [m["nothing"]]:
        say("  - " + d)
    say()
    say(m["next_hdr"])
    if "studio" in uses:
        say("  - " + m["next_studio"])
    if "python" in uses:
        say("  - " + m["next_py"])
    if "ai" in uses:
        say("  - " + (m["next_ai_json"] % _claude_json_shown() if mcp_unsafe else m["next_ai"]))
    say("  - " + m["next_help"])
    return 1 if failures else 0         # 0 = 選んだ段が全部できた(または何も選ばなかった)/ 1 = 失敗した段がある


if __name__ == "__main__":
    sys.exit(main())
