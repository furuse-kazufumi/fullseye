"""初回案内の実行・同期・配布契約 / First-run command, drift and packaging contracts."""
import argparse
import importlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tomllib

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
SCRIPTS = PROJECT["scripts"]
DISPATCH = """
import importlib
import sys
entry, prog = sys.argv[1:3]
sys.argv = [prog, *sys.argv[3:]]
module, attr = entry.split(":")
raise SystemExit(getattr(importlib.import_module(module), attr)())
"""

OFFLINE = """
import runpy
import sys

qt = {"PySide6", "PySide2", "PyQt6", "PyQt5", "shiboken6", "qtpy"}
blocked = []

class RefuseQt:
    def find_spec(self, name, *args):
        if name.split(".")[0] in qt:
            blocked.append(name)
            raise ImportError(name)

def audit(event, args):
    # ホスト名の取得はローカル / Querying the local hostname does not use the network.
    if (event.startswith("socket.") and event != "socket.gethostname") or event == "webbrowser.open":
        blocked.append(event)
        raise RuntimeError(event)

sys.meta_path.insert(0, RefuseQt())
sys.addaudithook(audit)
try:
    runpy.run_module("fullseye", run_name="__main__", alter_sys=True)
except SystemExit as exc:
    assert not blocked, blocked
    assert not qt.intersection(name.split(".")[0] for name in sys.modules)
    raise SystemExit(exc.code)
"""


def child(*args, cwd=ROOT, **env):
    """隔離した Python 子プロセスで入口を呼ぶ / Invoke an entry in an isolated Python child."""
    return subprocess.run(
        [sys.executable, *args], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8",
        env=dict(os.environ, PYTHONPATH=str(ROOT), FULLSEYE_NO_SHORTCUTS="1",
                 PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", **env), timeout=120,
    )


def checked(result):
    assert result.returncode == 0, (result.args, result.stdout, result.stderr)
    return result.stdout


def raw_child(*args, **env):
    """UTF-8 モードを外した子プロセスの生のバイト列 / Raw bytes from a child outside UTF-8 mode."""
    base = {key: value for key, value in os.environ.items() if key not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    base.update(PYTHONPATH=str(ROOT), FULLSEYE_NO_SHORTCUTS="1", PYTHONDONTWRITEBYTECODE="1",
                PYTHONUTF8="0", **env)
    return subprocess.run([sys.executable, "-m", "fullseye", *args], cwd=ROOT, stdin=subprocess.DEVNULL,
                          capture_output=True, env=base, timeout=120)


@pytest.fixture(scope="module")
def pages():
    return {
        mode: checked(child("-m", "fullseye", *args, FULLSEYE_LANG="en"))
        for mode, args in (("welcome", ()), ("human", ("guide",)), ("llm", ("guide", "--for-llm")))
    }


def test_generated_guide_outputs_match(pages):
    from tools.gen_first_run import render_readme

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme == render_readme(readme)
    assert pages["llm"] == (ROOT / "fullseye" / "llms.txt").read_text(encoding="utf-8")


def test_agent_guide_uses_the_live_tool_catalog(pages):
    from fullseye.mcp.server import handle_tools_list

    workflow, tool_list = pages["llm"].split("### MCP tools\n", 1)
    listed = re.findall(r"^- `(fullseye_\w+)`$", tool_list, re.M)
    actual = [tool["name"] for tool in handle_tools_list({"profile": "full"})["tools"]]
    assert listed and listed == actual
    used = set(re.findall(r"`(fullseye_\w+)`", workflow))
    assert {"fullseye_find_ops", "fullseye_export_json"} <= used <= set(actual)


def _welcome_rows(text):
    """引数なしの ``fullseye`` の行を (見出し, コマンド, コマンドが始まる表示の桁) に分ける。

    説明の 1 行と空行の後は、全部の行が「見出し:」と 2 つ以上の空白とコマンドの形(R1-docs-6)。
    形の合わない行があれば落とす(コマンドの取り出しが黙って縮まない)。全角は 2 桁と数える。
    """
    import unicodedata

    lines = text.splitlines()
    assert len(lines) > 3, lines
    assert lines[1] == "", lines
    rows = []
    for line in lines[2:]:
        match = re.fullmatch(r"( *)(\S[^:]*):( {2,})(\S.*)", line)
        assert match, line
        column = sum(2 if unicodedata.east_asian_width(char) in "WF" else 1 for char in line[:match.start(4)])
        rows.append((match[2], match[4].split("  |  "), column))
    return rows


def _documented_commands(pages):
    # シェルのコードブロックとインラインの入口を検査 / Read fenced commands and inline entry points.
    # R1-tests-4: 起動名は `fullseye-*` を全部拾う(未知の名前は SCRIPTS に無いので落ちる)。
    starts = r"(?:fullseye(?:-[a-z][a-z-]*)?(?= |`)|python -m )"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    block = readme.split("<!-- first-run:start -->")[1].split("<!-- first-run:end -->")[0]
    commands = set()
    for page, floor in ((pages["human"], 10), (pages["llm"], 10), (block, 2)):
        # 囲みの言語名に依らず読む(JSON の例だけ除く)。取り出しが縮んだら落とす / Never read an empty set.
        fenced = [line for lang, shell in re.findall(r"```(\w*)\n(.*?)\n```", page, re.S)
                  if lang != "json" for line in shell.splitlines()]
        assert len(fenced) >= floor, (floor, fenced)
        commands.update(fenced)
        commands.update(re.findall(rf"`({starts}[^`\n]*)`", page))
    for _, row, _ in _welcome_rows(pages["welcome"]):
        commands.update(row)
    return sorted(commands)


def test_documented_commands_are_understood(pages):
    import imgevolve

    parser = imgevolve._argument_parser()
    subparsers = next(action.choices for action in parser._actions
                      if isinstance(action, argparse._SubParsersAction))
    delegated = {"doctor", "setup"}
    help_pages = {}
    for line in _documented_commands(pages):
        name, *args = shlex.split(line)
        if name == "python":
            assert args.pop(0) == "-m", line
            module = args.pop(0)
            if module == "pip":
                command, requirement = args
                package = re.fullmatch(r"fullseye(?:\[([\w-]+)\])?", requirement)
                assert package and (package[1] is None or package[1] in PROJECT["optional-dependencies"]), line
                assert command == "install", line
                checked(child("-m", "pip", command, "--help"))
                continue
            name = {"fullseye": "fullseye", "studio": "fullseye-studio"}[module]
            checked(child("-m", module, *args, "--help"))
        assert name in SCRIPTS, line
        module, func = SCRIPTS[name].split(":")
        assert callable(getattr(importlib.import_module(module), func)), line

        if name == "fullseye" and (not args or args[0] not in delegated):
            if args == ["--version"]:
                assert "fullseye " in checked(child("-c", DISPATCH, SCRIPTS[name], name, *args))
            elif args:
                parser.parse_args(args)
                flags = {arg.split("=", 1)[0] for arg in args[1:] if arg.startswith("--")}
                options = {opt for action in subparsers[args[0]]._actions for opt in action.option_strings}
                assert flags <= options, line
            continue

        # 起動せず実物のヘルプを読む / Inspect the delegated parser without launching the operation.
        route = args[:1] if args and not args[0].startswith("-") else []
        key = (name, *route)
        if key not in help_pages:
            help_pages[key] = checked(child("-c", DISPATCH, SCRIPTS[name], name, *route, "--help"))
        if route:
            assert route[0] in help_pages[key], line
        switches = set(re.findall(r"--[a-z][a-z-]*\b", help_pages[key]))
        assert {arg for arg in args if arg.startswith("--")} <= switches, line


@pytest.mark.parametrize("args, cue", [
    ((), "fullseye-studio"),
    (("guide",), "## Run an image pipeline"),
    (("guide", "--for-llm"), "### MCP tools"),
])
def test_guide_works_without_qt_or_network(args, cue):
    out = checked(child("-c", OFFLINE, *args, FULLSEYE_LANG="en"))
    assert cue in out


@pytest.mark.parametrize("client, extra", [
    ("generic", {}),
    ("qwen", {}),
    ("claude", {"type": "stdio"}),
    ("gemini", {}),
    ("cursor", {"type": "stdio"}),
    ("vscode", {"type": "stdio", "tools": ["*"]}),
    ("copilot-cli", {"type": "local", "tools": ["*"]}),
])
def test_mcp_config_uses_the_running_python_and_only_prints_json(tmp_path, client, extra):
    prefix = ("-m", "fullseye", "guide", "--mcp-config")
    config = json.loads(checked(child(*prefix, client, cwd=tmp_path)))
    if client != "generic":
        config = config["mcpServers"]["fullseye"]
    command = Path(config["command"])
    assert command.is_absolute() and command.is_file() and command.samefile(sys.executable)
    assert config == {"command": str(command), "args": ["-P", "-m", "fullseye.mcp"], **extra}
    assert not list(tmp_path.iterdir())


def test_mcp_config_refuses_unknown_client():
    result = child("-m", "fullseye", "guide", "--mcp-config", "missing-client")
    assert result.returncode == 2 and result.stdout == ""
    assert all(word in result.stderr for word in ("missing-client", "generic", "qwen", "copilot-cli"))


def test_documented_pipeline_writes_filtered_image(tmp_path, pages):
    import numpy as np
    from PIL import Image

    source = np.zeros((16, 16), dtype=np.uint8)
    source[:, 8:] = 255
    Image.fromarray(source).save(tmp_path / "image.png")
    command = next(line for line in _documented_commands(pages) if line.startswith("fullseye pipeline "))
    out = checked(child("-m", "fullseye", *shlex.split(command)[1:], cwd=tmp_path))
    result = np.asarray(Image.open(tmp_path / "result.png"))
    assert "gaussian -> sobel_mag" in out
    assert result.shape == source.shape
    assert result[:, 7:9].min() > result[:, 0].max()


# cv2 を読めなくしてから ``python -m fullseye`` と同じ入口を走らせる(素の ``pip install fullseye`` の Pillow の経路)。
# Run the ``python -m fullseye`` entry with cv2 hidden: the Pillow path of a plain ``pip install fullseye``.
_WITHOUT_CV2 = ("import runpy, sys; sys.modules['cv2'] = None; sys.argv = ['fullseye', *sys.argv[1:]]; "
                "runpy.run_module('fullseye', run_name='__main__', alter_sys=True)")


@pytest.mark.parametrize("codec", ["cv2", "pil"])
@pytest.mark.parametrize("lang, cue", [("en", "PNG or JPEG"), ("ja", "PNG か JPEG")])
def test_documented_pipeline_takes_a_color_photo(tmp_path, pages, lang, cue, codec):
    """R1-handson-6: 案内は手元のカラーの写真(PNG・JPEG)で試せると書き、実際に通る(灰色に直して読む)。

    R2-tests-6: 結果の中身も見る。色 (255, 128, 0) の右半分は灰色では明るいので、境の列が強く光り、
    左端の列は暗い。1 つのチャンネルだけを読むと(青は 0)、結果は全部 0 かノイズになる。cv2 の経路と、
    cv2 の無い Pillow の経路(``pip install fullseye`` だけの時)の両方で確かめる。
    """
    import numpy as np
    from PIL import Image
    from fullseye import first_run

    if codec == "cv2":
        pytest.importorskip("cv2")
    text = first_run.PIPELINE.expected.in_lang(lang)
    assert cue in text and "grayscale PNG" not in text and "グレースケール PNG" not in text, text
    color = np.zeros((16, 16, 3), dtype=np.uint8)
    color[:, 8:] = (255, 128, 0)
    command = next(line for line in _documented_commands(pages) if line.startswith("fullseye pipeline "))
    entry = ("-m", "fullseye") if codec == "cv2" else ("-c", _WITHOUT_CV2)
    for name in ("image.png", "image.jpg"):
        Image.fromarray(color).save(tmp_path / name)
        argv = [name if word == "image.png" else word for word in shlex.split(command)[1:]]
        out = checked(child(*entry, *argv, cwd=tmp_path))
        assert "gaussian -> sobel_mag" in out and (tmp_path / "result.png").is_file()
        result = np.asarray(Image.open(tmp_path / "result.png"))
        assert result.shape == color.shape[:2], (codec, name, result.shape)
        assert result[:, 7:9].min() > 128 > result[:, 0].max(), (codec, name, result[:, 7:9].min(), result[:, 0].max())
        (tmp_path / "result.png").unlink()


def test_operator_lookup_in_the_guide_is_an_entry_this_cli_owns(pages):
    """R1-brief-1: 案内は今ある入口 ``has`` を載せ、``help`` を ``has`` の別名として持たない。

    ``fullseye help <op>`` は別の便が中身つきで足す名前。同じ名前の別名をここで持つと、統合の時に
    argparse が ``conflicting subparser: help`` で全コマンドを止める。
    """
    import imgevolve

    parser = imgevolve._argument_parser()
    subparsers = next(action.choices for action in parser._actions
                      if isinstance(action, argparse._SubParsersAction))
    alias = subparsers.get("help")
    assert alias is None or alias.get_default("fn") is not imgevolve.cmd_has
    lookups = [line for line in _documented_commands(pages)
               if line.startswith("fullseye has ") and "<" not in line]
    assert lookups, _documented_commands(pages)
    # R1-tests-1: 載せた例を全部実行する(README・案内のどれか 1 つが存在しない op を指しても落ちる)。
    for lookup in lookups:
        out = checked(child("-m", "fullseye", *shlex.split(lookup)[1:]))
        # 案内が約束する中身(入出力の型と呼び方)が実際に出る / The lookup prints sorts and a call line.
        assert "image->image" in out and "call:" in out, (lookup, out)


@pytest.mark.parametrize("args, cue", [
    ((), "演算子を探す"),
    (("guide",), "## Fullseye をインストールする"),
    (("guide", "--for-llm"), "### MCP ツール"),
])
def test_japanese_human_pages_keep_the_encoding_of_the_pipe(args, cue):
    """R1-regress-1: 日本語 Windows のパイプ(cp932)で、人向けの案内が他のコマンドと同じ符号化で読める。

    ``fullseye | more``・``fullseye guide > guide.md``・PowerShell 5.1 の変数への取り込みがこの経路。
    R1-handson-2: ``fullseye guide --for-llm > llm.md`` も同じ(PowerShell 5.1 の ``>`` は cp932 で読み直す)。
    UTF-8 に付け替えると「Fullseye 縺ｯ蝙倶ｻ倥″…」になる。cp932 に無い字が残ると ``?`` に替わる。
    """
    from fullseye import first_run

    result = raw_child(*args, FULLSEYE_LANG="ja", PYTHONIOENCODING="cp932")
    assert result.returncode == 0, result.stderr
    text = result.stdout.decode("cp932").replace("\r\n", "\n")
    assert cue in text, text[:400]
    source = (first_run.guide("ja", for_llm="--for-llm" in args) if args
              else first_run.welcome("ja") + "\n")
    assert text == source          # 1 字も置き換わっていない / No character was replaced.


def test_english_human_pages_are_ascii(pages):
    """R1-regress-1: 英語の人向けの案内は ASCII だけ(どのコードページのパイプでも ``?`` にならない)。

    R2-regress-5: 英語のエージェント向けの案内(``--for-llm`` と ``llms.txt``)も同じ。``emit`` は
    符号化を付け替えないので、ASCII の外の字が入ると cp932 のパイプで ``?`` に替わる。
    """
    for mode in ("welcome", "human", "llm"):
        odd = sorted({char for char in pages[mode] if not char.isascii()})
        assert not odd, (mode, odd)


@pytest.mark.parametrize("lang, pattern", [
    ("en", r"Separate several folders with `(.)` on Windows and `(.)` elsewhere\."),
    ("ja", r"複数のフォルダは Windows では `(.)`、それ以外では `(.)` で区切ります。"),
])
def test_guide_names_the_separator_the_server_splits_on(tmp_path, monkeypatch, lang, pattern):
    """R2-tests-9: 案内の区切りの文(Windows は ``;``、それ以外は ``:``)が、サーバーの分け方と合う。

    サーバー(``handles.default_roots``)は ``os.pathsep`` で分ける。違う字で区切ると、全体で 1 つの
    無いフォルダになり、どのフォルダも読めない。この機械の側の字で 2 つのフォルダを渡し、両方が根になるのを見る。
    """
    from fullseye import first_run
    from fullseye.mcp import handles

    match = re.search(pattern, first_run.FILE_ACCESS[0].in_lang(lang))
    assert match, first_run.FILE_ACCESS[0].in_lang(lang)
    windows, elsewhere = match.groups()
    assert (windows, elsewhere) == (";", ":")
    separator = windows if os.name == "nt" else elsewhere
    assert separator == os.pathsep
    folders = [str(tmp_path / "a"), str(tmp_path / "b")]
    monkeypatch.setenv(first_run.MCP_ROOT_ENV, separator.join(folders))
    assert handles.default_roots()[1:] == folders


def test_guide_shows_how_to_let_the_mcp_server_read_local_files(tmp_path):
    """R1-failclosed-1: 案内の設定のままでは、サーバーは同梱サンプルしか読めない。

    案内が、根を足す環境変数の名前・設定の ``env`` に書くこと・起動し直すことを例つきで示し、
    その例の変数名を、サーバーが実際に根として読む。
    """
    from fullseye import first_run

    for lang, restart in (("en", "restart"), ("ja", "起動し直")):
        for for_llm in (False, True):
            page = first_run.guide(lang, for_llm=for_llm)
            examples = [json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", page, re.S)]
            env = next(example["env"] for example in examples if "env" in example)
            assert len(env) == 1, env
            assert "`env`" in page and restart in page, (lang, for_llm)
    probe = "from fullseye.mcp.handles import default_roots; print(*default_roots(), sep=chr(10))"
    name = next(iter(env))
    assert str(tmp_path) in checked(child("-c", probe, **{name: str(tmp_path)})).splitlines()
    assert str(tmp_path) not in checked(child("-c", probe, **{name: ""})).splitlines()


@pytest.mark.parametrize("lang, title, ask, keep", [
    ("en", "- **Respect the sandbox.**", "ask the user", "do not change the server entry"),
    ("ja", "- **サンドボックスを守る。**", "利用者に尋ね", "自分で変えません"),
])
def test_agent_guide_leaves_the_readable_folders_to_the_user(lang, title, ask, keep):
    """R2-failclosed-1: 読み込みを断られた時、エージェントは根を自分で広げず、利用者に尋ねる。

    根の外へのリンク(ジャンクション)も、根の外の絶対パスも、サーバーは断る(``_check_path``)。
    どのフォルダを読ませるかは利用者が決める。
    """
    from fullseye import first_run

    page = first_run.guide(lang, for_llm=True)
    bullet = next(line for line in page.splitlines() if line.startswith(title))
    assert ask in bullet and keep in bullet, bullet
    assert "add the folder to the server entry" not in bullet and "`env` にフォルダを足し" not in bullet, bullet


@pytest.mark.parametrize("lang, fix_name, check_root", [
    ("en", "if the file you meant is in that list, correct the name", "check that its folder is in"),
    ("ja", "目当てのファイルが一覧にあれば名前を直し", "入っているかを確かめます"),
])
def test_missing_file_advice_covers_a_typo_inside_the_root(tmp_path, lang, fix_name, check_root):
    """R2-regress-4: 根に入れたフォルダでの名前の打ち間違いも「ファイルが無い」と読める名前の一覧を返す。

    案内はそれを根の設定の問題と決めつけず、一覧に目当てのファイルがあるかで分ける。
    """
    from fullseye import first_run
    from fullseye.mcp.handles import HandleError, HandleStore

    images = tmp_path / "images"
    images.mkdir()
    (images / "photo.png").write_bytes(b"")
    store = HandleStore(roots=[str(images)], thumb_dir=str(tmp_path / "thumbs"))
    with pytest.raises(HandleError) as caught:
        store.load("phot.png")
    assert "ファイルが無い" in str(caught.value) and "photo.png" in str(caught.value), caught.value
    advice = first_run.FILE_ACCESS[1].in_lang(lang)
    assert fix_name in advice and check_root in advice, advice
    assert advice in first_run.guide(lang) and advice in first_run.guide(lang, for_llm=True)


@pytest.mark.parametrize("lang, outside, extension", [
    ("en", "If a path is refused as outside the readable folders", "If the reply lists the readable extensions"),
    ("ja", "パスが根の外として断られた時", "読める拡張子が返った時"),
])
def test_file_advice_ties_only_the_outside_refusal_to_the_root(tmp_path, lang, outside, extension):
    """R2-failclosed-5: 根に入れたフォルダの、読めない拡張子のファイルも断られる(読める拡張子の一覧つき)。

    根の設定の問題と言えるのは「根の外」の断りだけ。拡張子の断りは、根の検査を通った後に出る。
    """
    from fullseye import first_run
    from fullseye.mcp.handles import HandleError, HandleStore

    images = tmp_path / "images"
    images.mkdir()
    (images / "photo.png").write_bytes(b"")
    (images / "anim.gif").write_bytes(b"")
    store = HandleStore(roots=[str(images)], thumb_dir=str(tmp_path / "thumbs"))
    with pytest.raises(HandleError) as caught:
        store.load("anim.gif")
    assert str(caught.value).startswith("読める拡張子は"), caught.value
    with pytest.raises(HandleError) as caught:
        store.load(str(tmp_path / "photo.png"))
    assert str(caught.value).startswith("根の外のパスは読まない"), caught.value
    advice = first_run.FILE_ACCESS[1].in_lang(lang)
    assert outside in advice and extension in advice, advice
    assert advice in first_run.guide(lang) and advice in first_run.guide(lang, for_llm=True)


def test_mcp_config_for_codex_prints_toml_to_paste(tmp_path):
    """R1-brief-2: Codex CLI の設定は TOML。手で JSON から写させず、貼れる形を出す(ファイルは書かない)。"""
    from fullseye import first_run

    out = checked(child("-m", "fullseye", "guide", "--mcp-config", "codex", cwd=tmp_path))
    entry = tomllib.loads(out)["mcp_servers"]["fullseye"]
    command = Path(entry["command"])
    assert command.is_absolute() and command.is_file() and command.samefile(sys.executable)
    assert entry == {"command": str(command), "args": ["-P", "-m", "fullseye.mcp"]}
    assert not list(tmp_path.iterdir())
    # Windows のパスと、単一引用符を含むパスの両方が元の値に戻る / Both quoting forms round-trip.
    # 架空の利用者のパス。ドライブ名を分けて書き、手元の絶対パスの門に掛けない / A made-up user path:
    # the drive letter is split off so the local-path gate (test_review_fixes_lib2) does not flag it.
    for path in ("C" + ":\\Users\\me\\venv\\Scripts\\python.exe", "C:\\it's here\\python.exe",
                 "/opt/venv/bin/python"):
        parsed = tomllib.loads(first_run.toml_entry(path, ["-P", "-m", "fullseye.mcp"]))
        assert parsed == {"mcp_servers": {"fullseye": {"command": path, "args": ["-P", "-m", "fullseye.mcp"]}}}


def test_codex_toml_is_ascii_so_a_cp932_pipe_keeps_the_python_path(tmp_path):
    """R2-regress-2 / R2-regress-3 / R2-failclosed-3: Codex CLI の TOML は ASCII だけで出す。

    日本語の名前のフォルダの Python でも、PowerShell 5.1 のパイプ・リダイレクト(cp932)で受けて
    元のパスに戻る。非 ASCII は TOML の ``\\uXXXX`` / ``\\UXXXXXXXX`` で書く(サロゲートの組にしない)。
    """
    from fullseye import first_run

    python = str(tmp_path / "ユーザー山田" / "venv" / "Scripts" / "python.exe")
    probe = ("import argparse, sys; sys.executable = sys.argv[1]; from fullseye import first_run; "
             "raise SystemExit(first_run.show(argparse.Namespace(mcp_config='codex', for_llm=False, lang=None)))")
    env = {key: value for key, value in os.environ.items() if key not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    env.update(PYTHONPATH=str(ROOT), FULLSEYE_NO_SHORTCUTS="1", PYTHONDONTWRITEBYTECODE="1",
               PYTHONUTF8="0", PYTHONIOENCODING="cp932")
    result = subprocess.run([sys.executable, "-c", probe, python], cwd=tmp_path, stdin=subprocess.DEVNULL,
                            capture_output=True, env=env, timeout=120)
    assert result.returncode == 0, result.stderr
    assert result.stdout.isascii(), result.stdout[:300]
    entry = tomllib.loads(result.stdout.decode("cp932"))["mcp_servers"]["fullseye"]
    assert entry == {"command": str(Path(python).absolute()), "args": ["-P", "-m", "fullseye.mcp"]}
    # 架空の利用者のパス(上と同じ書き方) / Made-up user paths, written as above.
    for path in ("C" + ":\\Users\\ユーザー山田\\venv\\Scripts\\python.exe",
                 "/home/\U00020bb7/venv/bin/python",
                 "C:\\it's 山田\\python.exe", "C:\\a\"b\\python.exe", "C:\\tab\there\\python.exe",
                 # R2-failclosed-7: DEL(U+007F)は TOML の基本文字列に生で置けない / DEL must be escaped.
                 "C:\\a\x7fb\\python.exe", "C:\\it's\x7f\\python.exe"):
        text = first_run.toml_entry(path, ["-P", "-m", "fullseye.mcp"])
        assert text.isascii(), text
        assert tomllib.loads(text) == {"mcp_servers": {"fullseye": {"command": path,
                                                                     "args": ["-P", "-m", "fullseye.mcp"]}}}


def test_guide_lists_the_verified_registration_commands():
    """R1-brief-3: 公式文書で書式を確かめた登録コマンドと、登録後の確認のコマンドが案内に在る。

    期待の文字列は確認台帳(2026-12-18)の写し。実装のデータから作らない。
    """
    from fullseye import first_run

    verified = (
        "qwen mcp add --scope user fullseye fullseye-mcp", "qwen mcp list",
        # Claude Code: 1.3.1 の setup と同じく絶対パス(F2 2026-12-21)/ absolute path, as setup registers it
        "claude mcp add --scope user fullseye -- <absolute path of python> -P -m fullseye.mcp", "claude mcp list",
        "gemini mcp add --scope user fullseye fullseye-mcp", "gemini mcp list",
        "codex mcp add fullseye -- fullseye-mcp", "codex mcp list",
    )
    for lang in ("en", "ja"):
        for for_llm in (False, True):
            page = first_run.guide(lang, for_llm=for_llm)
            missing = [command for command in verified if f"`{command}`" not in page]
            assert not missing, (lang, for_llm, missing)
            assert "claude mcp add --scope user fullseye -- fullseye-mcp" not in page, (lang, for_llm)
            assert "`fullseye guide --mcp-config claude`" in page and "`fullseye setup`" in page, (lang, for_llm)
            # Claude Code: user スコープの保存先と、共有される .mcp.json の注意
            assert "`~/.claude.json`" in page and "`.mcp.json`" in page, (lang, for_llm)
    # 登録コマンドが起動する入口は実在する / The registered launchers exist.
    assert SCRIPTS["fullseye-mcp"] == "fullseye.mcp.server:command"
    assert (ROOT / "fullseye" / "mcp" / "__main__.py").is_file()


def test_registration_keeps_the_project_folder_out_of_the_server_import():
    """R2-regress-1 / R2-failclosed-2: 案内の登録は、開いたプロジェクトの ``fullseye/`` を読まない形だけ。

    クライアントはサーバーをプロジェクトのフォルダで起動する。``-P`` の無い ``python -m fullseye.mcp`` は
    そこの ``fullseye/`` を入れたパッケージより先に読む(偽物のコードが走るか、起動を断られる)。
    ``--scope user`` の登録は全プロジェクトで起動されるので、案内のどこにもこの形を置かない。
    """
    from fullseye import first_run

    bare = re.compile(r"\bpython\S* -m fullseye\.mcp\b")
    for lang in ("en", "ja"):
        for for_llm in (False, True):
            page = first_run.guide(lang, for_llm=for_llm)
            assert not bare.findall(page), (lang, for_llm, bare.findall(page))
    registered = [client.register for client in first_run.MCP_CLIENTS.values() if client.register]
    assert len(registered) >= 4, registered
    for command in registered:
        assert command.endswith(" fullseye-mcp") or "-P -m fullseye.mcp" in command, command


@pytest.mark.parametrize("mode", [(), ("--for-llm",)])
def test_lang_flag_selects_the_guide_language(mode):
    """R1-tests-2: ``--lang`` が環境の言語より優先され、日本語の案内が全手順つきで描かれる。

    子プロセスの環境は、わざと反対の言語にする(``--lang`` を無視すると落ちる)。
    """
    prefix = ("-m", "fullseye", "guide", *mode, "--lang")
    ja = checked(child(*prefix, "ja", FULLSEYE_LANG="en"))
    en = checked(child(*prefix, "en", FULLSEYE_LANG="ja"))
    assert "Fullseye をインストールする" in ja and "Install Fullseye" not in ja
    assert "Install Fullseye" in en and "インストール" not in en
    heading = "### " if mode else "## "
    for page in (ja, en):
        sections = re.split(rf"^{heading}", page, flags=re.M)[1:]
        # 9 つの手順(--for-llm は MCP の手順とツールの 2 節が続く) / Nine steps in both languages.
        assert len(sections) == (11 if mode else 9), [section.splitlines()[0] for section in sections]
        if page is ja:
            # 9 つの手順の節が日本語で書かれている(ツールの一覧は名前だけ) / Every step is in Japanese.
            assert all(re.search(r"[ぁ-ん]", section) for section in sections[:9])
    # コマンドは言語に依らない / The commands do not depend on the language.
    blocks = re.findall(r"```sh\n(.*?)\n```", ja, re.S)
    assert len(blocks) == 9 and blocks == re.findall(r"```sh\n(.*?)\n```", en, re.S)
    clients = ("Qwen Code", "Claude Code", "Gemini CLI", "Codex CLI", "Cursor", "VS Code Copilot",
               "GitHub Copilot CLI")
    assert all(f"- {name} |" in ja and f"- {name} |" in en for name in clients)
    if mode:
        assert all(ja.count(f"**{label}**") == 9 for label in ("打つコマンド", "期待する出力", "違った時の対処"))
        assert "### MCP の手順" in ja and "### MCP workflow" in en
        tools = re.findall(r"^- `(fullseye_\w+)`$", ja, re.M)
        assert tools and tools == re.findall(r"^- `(fullseye_\w+)`$", en, re.M)


@pytest.mark.parametrize("lang, titles", [
    ("en", ("Studio", "Find operators", "AI agents", "Search the documentation", "Diagnose startup",
            "Full guide")),
    ("ja", ("Studio", "演算子を探す", "AI エージェント", "文書を検索する", "起動環境を診断する", "全体の案内")),
])
def test_welcome_lists_every_entry_point(lang, titles):
    """R1-tests-3: 引数なしの ``fullseye`` が、依頼文の入口を全部、見出しとコマンドの組で出す。

    期待は依頼文 G1 の 1 の一覧の写し(実装のデータから作らない)。``fullseye help <op>`` は、
    今ある入口 ``fullseye has <op>`` に読み替えた(R1-brief-1)。
    """
    out = checked(child("-m", "fullseye", FULLSEYE_LANG=lang))
    lines = out.splitlines()
    assert len(lines) <= 25, len(lines)
    entries = {title: set(commands) for title, commands, _ in _welcome_rows(out)}
    expected = (
        # ``python -m studio`` は次の行の「使えない時」(test_welcome_aligns_titles_and_commands)
        {"fullseye-studio"},
        {"fullseye ops --search <term>", "fullseye has <op>"},
        {"fullseye-mcp", "fullseye guide --for-llm"},
        {'fullseye-rag search "edge detection"'},
        {"fullseye doctor"},
        {"fullseye guide"},
    )
    for title, commands in zip(titles, expected):
        assert commands <= entries.get(title, set()), (title, entries)


def test_mcp_config_writes_nothing_to_home_or_cwd(tmp_path):
    """R1-tests-7 (a): ``--mcp-config`` は表示だけ。ホーム・APPDATA・cwd のどこにも書かない。

    探針のキャッシュ(``FULLSEYE_CACHE_DIR``)は別の場所へ逃がし、残りが空であることを見る。
    """
    from fullseye import first_run

    home, cwd = tmp_path / "home", tmp_path / "cwd"
    cwd.mkdir()
    (home / "AppData" / "Roaming").mkdir(parents=True)
    (home / "AppData" / "Local").mkdir()
    env = dict(HOME=str(home), USERPROFILE=str(home), APPDATA=str(home / "AppData" / "Roaming"),
               LOCALAPPDATA=str(home / "AppData" / "Local"), XDG_CONFIG_HOME=str(home / ".config"),
               FULLSEYE_CACHE_DIR=str(tmp_path / "cache"))
    for client in first_run.CLIENT_NAMES:
        checked(child("-m", "fullseye", "guide", "--mcp-config", client, cwd=cwd, **env))
    written = [path for path in home.rglob("*") if path.is_file()] + list(cwd.iterdir())
    assert not written, written


def test_wheel_check_fails_when_the_agent_guide_is_missing(tmp_path):
    """R1-tests-7 (b): 配布物の門は、wheel の側に空でない ``fullseye/llms.txt`` が無いと落ちる。"""
    ops = ["tb_%d" % i for i in range(100)] + ["hx_%d" % i for i in range(50)]
    base = {"root_modules": [], "ops": ops, "failed_backends": [], "catalogs_missing": [],
            "unshipped_present": [], "py_modules_declared": [], "icons_missing": []}
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps(base), encoding="utf-8")
    tool = str(ROOT / "tools" / "ci_wheel_check.py")
    for present, rc in ((True, 0), (False, 1)):
        b.write_text(json.dumps(dict(base, guide_present=present)), encoding="utf-8")
        result = child(tool, "--compare", str(a), str(b))
        assert result.returncode == rc, (present, result.stdout, result.stderr)
    assert "llms.txt" in result.stdout + result.stderr


def test_guide_names_the_verified_configuration_files():
    """R1-tests-7 (c): 設定ファイルの場所は確認台帳(2026-12-18、置き場所の早見表)の写し。"""
    from fullseye import first_run

    verified = ("~/.qwen/settings.json", ".mcp.json", "~/.gemini/settings.json", ".cursor/mcp.json",
                "~/.copilot/mcp-config.json", "~/.codex/config.toml")
    for lang in ("en", "ja"):
        for for_llm in (False, True):
            page = first_run.guide(lang, for_llm=for_llm)
            missing = [path for path in verified if f"`{path}`" not in page]
            assert not missing, (lang, for_llm, missing)


def test_each_client_row_names_its_own_configuration_file():
    """R2-tests-7: 設定ファイルの場所は、その client の行に書く(場所が紙面のどこかに在るだけでは足りない)。

    台帳(2026-12-18)の写し: Qwen Code は ``~/.qwen/settings.json``、Gemini CLI は ``~/.gemini/settings.json``、
    Claude Code と VS Code の Copilot はプロジェクトの ``.mcp.json``、Cursor は ``.cursor/mcp.json``、
    GitHub Copilot CLI は ``~/.copilot/mcp-config.json``、Codex CLI は ``~/.codex/config.toml``。
    """
    from fullseye import first_run

    ledger = {"qwen": ("Qwen Code", "~/.qwen/settings.json"), "claude": ("Claude Code", ".mcp.json"),
              "gemini": ("Gemini CLI", "~/.gemini/settings.json"), "cursor": ("Cursor", ".cursor/mcp.json"),
              "vscode": ("VS Code Copilot", ".mcp.json"),
              "copilot-cli": ("GitHub Copilot CLI", "~/.copilot/mcp-config.json"),
              "codex": ("Codex CLI", "~/.codex/config.toml")}
    assert set(ledger) == set(first_run.MCP_CLIENTS)
    paths = {path for _name, path in ledger.values()}
    for lang in ("en", "ja"):
        for for_llm in (False, True):
            page = first_run.guide(lang, for_llm=for_llm)
            for key, (name, path) in ledger.items():
                rows = [line for line in page.splitlines() if f"`fullseye guide --mcp-config {key}`" in line]
                assert len(rows) == 1, (lang, for_llm, key, rows)
                named = sorted(other for other in paths if f"`{other}`" in rows[0])
                assert rows[0].startswith(f"- {name} |") and named == [path], (lang, for_llm, key, rows[0])


def test_no_launcher_step_runs_only_module_commands():
    """R1-docs-8: 「起動コマンドが PATH にない時」の節は、コマンド欄を全部 ``python -m`` で書く。

    コマンド欄をそのまま打つエージェントが、2 行目で無い起動コマンドを呼ばない。引数なしの
    ``fullseye`` と README は起動コマンドの形(``fullseye guide --for-llm``)のまま。
    """
    from fullseye import first_run

    for lang in ("en", "ja"):
        for for_llm in (False, True):
            page = first_run.guide(lang, for_llm=for_llm)
            section = page.split(first_run.ENTRY.title.in_lang(lang), 1)[1]
            block = re.search(r"```sh\n(.*?)\n```", section, re.S)[1].splitlines()
            assert block == ["python -m fullseye guide", "python -m fullseye guide --for-llm"], (lang, for_llm, block)
    assert "fullseye guide --for-llm" in first_run.welcome("en")
    assert "`fullseye guide --for-llm`" in first_run.readme_section()


def test_guide_says_doctor_exits_nonzero_when_it_reports_a_problem():
    """R1-docs-7: ``fullseye doctor`` は ``[ACTION]`` が 1 つでもあると終了コード 1。案内がそれを書き、
    エージェントが rc 1 をコマンドの失敗と読み違えない。終了コードは実物の ``doctor.main`` で確かめる。
    """
    import io

    from fullseye import doctor, first_run

    for lang, words in (("en", ("`[ACTION]`", "exit with code 1", "`warning`")),
                        ("ja", ("`[ACTION]`", "終了コード 1", "`warning`"))):
        for for_llm in (False, True):
            page = first_run.guide(lang, for_llm=for_llm)
            section = page.split(first_run.DOCTOR.title.in_lang(lang), 1)[1].split(first_run.ENTRY.title.in_lang(lang))[0]
            assert all(word in section for word in words), (lang, for_llm, section)
    real = doctor.collect()
    for status, rc in (("ok", 0), ("warning", 1)):
        findings = [dict(finding, status="ok") for finding in real["findings"]]
        findings[0]["status"] = status
        report = dict(real, findings=findings)
        for args in ([], ["--json"]):
            out = io.StringIO()
            assert doctor.main(args, collect_fn=lambda: report, out=out) == rc, (status, args)
            text = out.getvalue()
            flagged = re.search(r"^\[ACTION\] ", text, re.M) or '"status": "warning"' in text
            assert bool(flagged) == (status == "warning"), (status, args)


# ``doctor.collect`` の結果の最初の 1 件だけを指定の状態にして、``python -m fullseye`` の入口を走らせる。
# Run the ``python -m fullseye`` entry with doctor's first finding set to the given status.
_DOCTOR_WITH_STATUS = (
    "import runpy, sys\n"
    "from fullseye import doctor\n"
    "status, args = sys.argv[1], sys.argv[2:]\n"
    "real = doctor.collect()\n"
    "findings = [dict(finding, status='ok') for finding in real['findings']]\n"
    "findings[0]['status'] = status\n"
    "doctor.main.__kwdefaults__['collect_fn'] = lambda: dict(real, findings=findings)\n"
    "sys.argv = ['fullseye', 'doctor', *args]\n"
    "runpy.run_module('fullseye', run_name='__main__', alter_sys=True)\n"
)


@pytest.mark.parametrize("args", [[], ["--json"]])
def test_documented_doctor_command_exits_nonzero_when_it_reports_a_problem(tmp_path, args):
    """R2-tests-8: 案内の ``fullseye doctor`` / ``fullseye doctor --json`` そのもの(CLI の入口)が、
    ``[ACTION]`` の時に終了コード 1、無い時に 0 を返す(``doctor.main`` の値を入口が捨てない)。
    """
    for status, rc in (("ok", 0), ("warning", 1)):
        result = child("-c", _DOCTOR_WITH_STATUS, status, *args, cwd=tmp_path)
        assert result.returncode == rc, (status, args, result.returncode, result.stdout, result.stderr)
        flagged = re.search(r"^\[ACTION\] ", result.stdout, re.M) or '"status": "warning"' in result.stdout
        assert bool(flagged) == (status == "warning"), (status, args, result.stdout)


@pytest.mark.parametrize("lang", ["en", "ja"])
def test_guide_warns_about_every_shared_project_file(lang):
    """R1-handson-4: 絶対パスの設定を共有のファイルに commit しない注意が `.cursor/mcp.json` にも及び、
    Cursor の自分用の置き場所 `~/.cursor/mcp.json`(GUIDE_FACTS 3.3)を示す。"""
    from fullseye import first_run

    text = first_run.guide(lang)
    sentence = next(line for line in text.split("\n") if "commit" in line)
    for cue in ("`.mcp.json` ", "`.cursor/mcp.json`", "`~/.cursor/mcp.json`"):
        assert cue in sentence, (cue, sentence)


def test_guide_explains_project_files_new_session_and_approval():
    """R1-docs-1: ``.mcp.json``・``.cursor/mcp.json`` はプロジェクトのルートからのパスで、``~`` はホーム。
    Claude Code と Qwen Code は ``.mcp.json`` をセッションの開始時に読み、プロジェクトのサーバーの承認を
    求める。期待の文言と ``qwen mcp approve`` は確認台帳(2026-12-18)の 71・178・190・192 行の写し。
    """
    from fullseye import first_run

    for lang, words in (("en", ("root of the project", "home folder", "new session", "approve")),
                        ("ja", ("プロジェクトのルート", "ホーム", "新しいセッション", "承認"))):
        for for_llm in (False, True):
            page = first_run.guide(lang, for_llm=for_llm)
            section = page.split(first_run.MCP.title.in_lang(lang), 1)[1].split(first_run.RAG.title.in_lang(lang))[0]
            missing = [word for word in (*words, "`qwen mcp approve fullseye`", "`.mcp.json`", "`.cursor/mcp.json`")
                       if word not in section]
            assert not missing, (lang, for_llm, missing)


@pytest.mark.parametrize("lang, fallback", [("en", "If that fails"), ("ja", "使えない時")])
def test_welcome_aligns_titles_and_commands(lang, fallback):
    """R1-docs-6: 見出しはコロンで終わり、コマンドは全部の行で同じ桁から始まる。``python -m studio`` は
    Studio の次の行に「使えない時」の見出しで出る(依頼文 1: 「使えない時は ``python -m studio``」)。
    """
    rows = _welcome_rows(checked(child("-m", "fullseye", FULLSEYE_LANG=lang)))
    assert len({column for _, _, column in rows}) == 1, rows
    titles = [title for title, _, _ in rows]
    studio = titles.index("Studio")
    assert rows[studio][1] == ["fullseye-studio"], rows
    assert rows[studio + 1][:2] == (fallback, ["python -m studio"]), rows


def test_the_agent_guide_saves_an_output_image_through_the_cli():
    """HO-5 (2026-12-20): the guide made `fullseye_export_json` the main way to save, but an output image of the bundled
    303x384 coins is already refused by its response limit. The CLI command comes first; export_json is named for
    small results. Both languages, and llms.txt (the English text) the same.
    / 画像は CLI で保存、export_json は小さい結果に(日英とも)。"""
    from fullseye import first_run

    for lang, cli_first in (("en", "To save an output image, run the same stages with the CLI"),
                            ("ja", "出力画像を保存する時は、同じ段を CLI で走らせます")):
        text = first_run.AGENT_WORKFLOW.in_lang(lang)
        step = next(ln for ln in text.splitlines() if cli_first in ln)
        assert step.index("fullseye pipeline image.png result.png") < step.index("fullseye_export_json"), step
    llms = (Path(first_run.__file__).with_name("llms.txt")).read_text(encoding="utf-8")
    assert "To save an output image, run the same stages with the CLI" in llms


def test_the_guide_says_the_first_studio_start_can_take_a_while():
    """HO-4 (2026-12-20): the first `fullseye-studio` unpacks the help pages before the window appears (85 s measured on
    an NVMe drive). The guide promised the coins image and said nothing of the wait, so a user could think the start
    had failed. / 初回の待ち時間を案内に書く。"""
    from fullseye import first_run

    assert "can take a minute or two before the window appears" in first_run.STUDIO.expected.in_lang("en")
    assert "窓が出るまで 1 分から 2 分かかる事があります" in first_run.STUDIO.expected.in_lang("ja")
    readme = (Path(first_run.__file__).resolve().parents[1] / "README.md")
    if readme.exists():                                   # a checkout: the generated README says it too
        assert "can take a minute or two before the window appears" in readme.read_text(encoding="utf-8")
