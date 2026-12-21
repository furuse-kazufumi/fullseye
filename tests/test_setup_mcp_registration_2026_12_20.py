"""``fullseye setup`` の MCP 登録を、どのフォルダ・どのシェルからでも繋がる形にする(2026-12-20 MCPREG)。

1.3.0 の setup は ``claude mcp add fullseye -- fullseye-mcp`` を ``--scope`` なしで回していた。
Claude Code の既定は local スコープなので、登録は setup を回したフォルダだけに入り、
しかも裸の名前 ``fullseye-mcp`` はクライアントの PATH で探されるため、venv を activate していない
シェルでは繋がらなかった。ここでは次を確かめる(本物の ``~/.claude.json`` には触れない)。

* 登録のコマンドは ``claude mcp add --scope user fullseye -- <絶対パス>``。
* console script が scripts フォルダに無ければ ``<python の絶対パス> -P -m fullseye.mcp`` に落ちる。
* 「登録済み」は user スコープ(最上位の ``mcpServers``)だけを数える。壊れた JSON は False。
* setup が表示する手書きのコマンドと JSON の例にも、裸の ``-- fullseye-mcp`` を残さない。
* 今のフォルダに 1.3.0 の形(command が裸の ``fullseye-mcp``)の local 登録があれば、消し方を添えて注意する。
"""
from __future__ import annotations

import io
import json
import os
import re
import sys
from pathlib import Path

import pytest

from fullseye import setup_cmd

SCRIPT_NAME = "fullseye-mcp" + (".exe" if sys.platform == "win32" else "")
BARE_TARGET = re.compile(r"--\s+fullseye-mcp(?:\s|$|\")")
CLAUDE = str(Path(os.sep, "fake-bin", "claude.exe" if sys.platform == "win32" else "claude"))


def _fake_scripts(monkeypatch, folder: Path, *, with_script: bool) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    script = folder / SCRIPT_NAME
    if with_script:
        script.write_bytes(b"")
    monkeypatch.setattr(setup_cmd, "_mcp_scripts_dir", lambda: folder)
    return script


def _fake_claude(monkeypatch, path=CLAUDE):
    monkeypatch.setattr(setup_cmd, "_path_executable", lambda name: path if name == "claude" else None)


def _info(*, mcp=False, claude=False, stale=False):
    probes = {name: {"installed": True, "version": "1.0"} for name, *_ in setup_cmd.PROBES}
    return {"python": "3.11.0", "executable": sys.executable, "venv": False, "fullseye": "1.3.1",
            "probes": probes, "qt": "ok", "skill": True, "mcp": mcp, "claude": claude,
            "shortcut": False, "mcp_local_stale": stale}


def _setup(argv, *, info, mcp_calls=None):
    out = io.StringIO()
    calls = [] if mcp_calls is None else mcp_calls
    rc = setup_cmd.main(
        argv, info=info, is_tty=False, out=out, cuda_fn=lambda: False,
        run_fn=lambda cmd: 0, mcp_fn=lambda cmd: (calls.append(cmd), 0)[1],
        shortcuts_fn=lambda desktop: ["menu"], rag_fn=lambda: "skill",
        launch_fn=lambda: (_ for _ in ()).throw(AssertionError("must not open Studio")))
    return rc, out.getvalue()


def _write_claude_json(home: Path, data) -> None:
    home.mkdir(parents=True, exist_ok=True)
    text = data if isinstance(data, str) else json.dumps(data)
    (home / ".claude.json").write_text(text, encoding="utf-8")


# --------------------------------------------------------------------------- mcp_add_command
def test_registration_command_is_user_scope_and_absolute_console_script(monkeypatch, tmp_path):
    _fake_claude(monkeypatch)
    script = _fake_scripts(monkeypatch, tmp_path / "Scripts", with_script=True)
    cmd = setup_cmd.mcp_add_command()
    assert cmd[:6] == [CLAUDE, "mcp", "add", "--scope", "user", "fullseye"]
    assert cmd[6] == "--"
    assert cmd[7:] == [str(script)]
    assert Path(cmd[7]).is_absolute()


def test_registration_falls_back_to_absolute_python_with_safe_path_flag(monkeypatch, tmp_path):
    _fake_claude(monkeypatch)
    _fake_scripts(monkeypatch, tmp_path / "EmptyScripts", with_script=False)
    cmd = setup_cmd.mcp_add_command()
    assert cmd[:7] == [CLAUDE, "mcp", "add", "--scope", "user", "fullseye", "--"]
    assert cmd[7:] == [os.path.abspath(sys.executable), "-P", "-m", "fullseye.mcp"]
    assert Path(cmd[7]).is_absolute()


def test_relative_python_and_scripts_dir_are_made_absolute(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "rel").mkdir()
    monkeypatch.setattr(setup_cmd, "_mcp_scripts_dir", lambda: Path("rel"))
    monkeypatch.setattr(setup_cmd.sys, "executable", os.path.join("venv", "python.exe"))
    target = setup_cmd.mcp_server_command()
    assert Path(target[0]).is_absolute() and target[1:] == ["-P", "-m", "fullseye.mcp"]
    (tmp_path / "rel" / SCRIPT_NAME).write_bytes(b"")
    target = setup_cmd.mcp_server_command()
    assert target == [str(tmp_path / "rel" / SCRIPT_NAME)] and Path(target[0]).is_absolute()


def test_a_directory_named_like_the_script_is_not_taken_for_the_script(monkeypatch, tmp_path):
    folder = tmp_path / "Scripts"
    (folder / SCRIPT_NAME).mkdir(parents=True)
    monkeypatch.setattr(setup_cmd, "_mcp_scripts_dir", lambda: folder)
    assert setup_cmd.mcp_server_command()[1:] == ["-P", "-m", "fullseye.mcp"]


def test_no_claude_on_path_still_means_no_command(monkeypatch):
    monkeypatch.setattr(setup_cmd, "_path_executable", lambda name: None)
    assert setup_cmd.mcp_add_command() is None


def test_setup_passes_the_user_scope_command_to_the_runner(monkeypatch, tmp_path):
    _fake_claude(monkeypatch)
    script = _fake_scripts(monkeypatch, tmp_path / "Scripts", with_script=True)
    calls = []
    rc, out = _setup(["--yes", "--lang", "en"], info=_info(claude=True), mcp_calls=calls)
    assert rc == 0
    assert calls == [[CLAUDE, "mcp", "add", "--scope", "user", "fullseye", "--", str(script)]]
    assert not BARE_TARGET.search(out), out


# --------------------------------------------------------------------------- _mcp_registered
def test_user_scope_registration_counts(tmp_path):
    _write_claude_json(tmp_path, {"mcpServers": {"fullseye": {"command": "x"}}})
    assert setup_cmd._mcp_registered(tmp_path) is True


def test_project_only_registration_does_not_count(tmp_path):
    _write_claude_json(tmp_path, {"mcpServers": {}, "projects": {
        "C:/work/a": {"mcpServers": {"fullseye": {"command": "fullseye-mcp", "args": []}}}}})
    assert setup_cmd._mcp_registered(tmp_path) is False


@pytest.mark.parametrize("payload", [
    "{not json", "[]", json.dumps({"mcpServers": ["fullseye"]}), json.dumps({"mcpServers": None}),
    json.dumps({"mcpServers": {"fullseye-old": {}}}),
])
def test_unreadable_or_odd_settings_are_not_registered(tmp_path, payload):
    _write_claude_json(tmp_path, payload)
    assert setup_cmd._mcp_registered(tmp_path) is False


def test_missing_settings_file_is_not_registered(tmp_path):
    assert setup_cmd._mcp_registered(tmp_path) is False


# --------------------------------------------------------------------------- hand-written commands
def test_guidance_shows_user_scope_and_no_bare_name(monkeypatch, tmp_path):
    for with_script in (True, False):
        _fake_scripts(monkeypatch, tmp_path / ("S%d" % with_script), with_script=with_script)
        for lang in setup_cmd.M:
            text = setup_cmd.guidance(lang)
            assert "claude mcp add --scope user fullseye --" in text, text
            assert not BARE_TARGET.search(text), text
            assert "claude mcp add fullseye" not in text, text


def test_rag_setup_and_mcp_help_show_the_same_register_commands_as_setup(monkeypatch, tmp_path, capsys):
    """F2 (2026-12-21): ``fullseye-rag`` ended with the 1.3.0 form ``claude mcp add fullseye -- fullseye-mcp`` and an
    unquoted python path, and ``fullseye-mcp --help`` showed the same bare form, while setup warns about it.
    / setup と同じ組み立て(user スコープ・絶対パス・引用符)を、rag の最後の案内と --help も出す。"""
    from fullseye import rag_setup, shortcuts
    from fullseye.mcp import server
    monkeypatch.setattr(shortcuts, "ledger_record", lambda *a, **k: None)     # no real ledger / 本物の台帳に書かない
    for with_script, folder in ((True, "S 1"), (False, "S 2")):      # a space in the path: it must be quoted
        script = _fake_scripts(monkeypatch, tmp_path / folder, with_script=with_script)
        register = setup_cmd.claude_register_commands()
        assert len(register) == (2 if with_script else 1), register
        target = setup_cmd.mcp_server_command()
        assert register[0] == setup_cmd.render_powershell_command(setup_cmd._claude_add_args(target))
        if with_script:
            assert target == [str(script)] and "'%s'" % script in register[0], register
        monkeypatch.setattr(rag_setup, "install", lambda *a, **k: _fake_skill(tmp_path / "skill"))
        assert rag_setup.main(["--target", str(tmp_path / "skill")]) == 0
        out = capsys.readouterr().out
        assert ("register MCP: %s" % register[0]) in out, out
        for command in register[1:]:
            assert ("alternative: %s" % command) in out, out
        helptext = server._arg_parser().format_help()
        for text in (out, helptext):
            assert not BARE_TARGET.search(text), text
            assert "claude mcp add fullseye" not in text, text
            assert all(command in text for command in register), text


def _fake_skill(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "RAG_MANIFEST.json").write_text(json.dumps({"components": [], "mode": "test"}), encoding="utf-8")
    return dest


@pytest.mark.parametrize("lang", sorted(setup_cmd.M))
def test_manual_setup_text_has_user_scope_absolute_command_and_json(monkeypatch, tmp_path, lang):
    script = _fake_scripts(monkeypatch, tmp_path / "Scripts", with_script=True)
    rc, out = _setup(["--yes", "--lang", lang], info=_info(claude=False))
    assert rc == 0
    assert not BARE_TARGET.search(out), out
    assert "claude mcp add fullseye" not in out, out
    assert "claude mcp add --scope user fullseye --" in out
    line = next(x for x in out.splitlines() if '"mcpServers"' in x)
    config = json.loads(line.strip())
    assert config["mcpServers"]["fullseye"]["command"] == str(script)
    assert Path(config["mcpServers"]["fullseye"]["command"]).is_absolute()


def test_manual_json_falls_back_to_python_module_form(monkeypatch, tmp_path):
    _fake_scripts(monkeypatch, tmp_path / "Empty", with_script=False)
    rc, out = _setup(["--yes", "--lang", "en"], info=_info(claude=False))
    line = next(x for x in out.splitlines() if '"mcpServers"' in x)
    server = json.loads(line.strip())["mcpServers"]["fullseye"]
    assert server == {"command": os.path.abspath(sys.executable), "args": ["-P", "-m", "fullseye.mcp"]}


# --------------------------------------------------------------------------- old local registration
def _project_entry(command):
    return {"mcpServers": {"fullseye": {"type": "stdio", "command": command, "args": []}}}


@pytest.mark.parametrize("command", ["fullseye-mcp", "fullseye-mcp.exe", "FULLSEYE-MCP"])
def test_old_bare_local_registration_in_this_folder_is_detected(tmp_path, command):
    cwd = tmp_path / "proj"
    cwd.mkdir()
    _write_claude_json(tmp_path / "home", {"projects": {cwd.as_posix(): _project_entry(command)}})
    assert setup_cmd._stale_local_mcp(tmp_path / "home", cwd) is True


@pytest.mark.parametrize("projects", [
    {},
    {"OTHER": _project_entry("fullseye-mcp")},                   # a different folder
    {"HERE": _project_entry("ABS")},                             # already absolute
    {"HERE": {"mcpServers": {"other": {"command": "fullseye-mcp"}}}},
    {"HERE": {"mcpServers": {"fullseye": "fullseye-mcp"}}},       # odd shape
])
def test_no_warning_when_this_folder_has_no_old_bare_registration(tmp_path, projects):
    cwd = tmp_path / "proj"
    cwd.mkdir()
    other = tmp_path / "other"
    absolute = str(tmp_path / "Scripts" / SCRIPT_NAME)
    real = {}
    for key, value in projects.items():
        value = json.loads(json.dumps(value).replace('"ABS"', json.dumps(absolute)))
        real[{"HERE": cwd.as_posix(), "OTHER": other.as_posix()}[key]] = value
    _write_claude_json(tmp_path / "home", {"projects": real})
    assert setup_cmd._stale_local_mcp(tmp_path / "home", cwd) is False


def test_broken_settings_never_raise_for_the_old_registration_check(tmp_path):
    _write_claude_json(tmp_path, "{broken")
    assert setup_cmd._stale_local_mcp(tmp_path, tmp_path) is False
    _write_claude_json(tmp_path, json.dumps({"projects": []}))
    assert setup_cmd._stale_local_mcp(tmp_path, tmp_path) is False


@pytest.mark.skipif(sys.platform != "win32", reason="Windows keys differ only by separators and case")
def test_old_registration_key_matches_with_backslashes_and_case(tmp_path):
    cwd = tmp_path / "Proj"
    cwd.mkdir()
    key = str(cwd).upper()
    _write_claude_json(tmp_path / "home", {"projects": {key: _project_entry("fullseye-mcp")}})
    assert setup_cmd._stale_local_mcp(tmp_path / "home", cwd) is True


def test_collect_env_reports_the_old_local_registration(monkeypatch, tmp_path):
    cwd = tmp_path / "proj"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    home = tmp_path / "home"
    _write_claude_json(home, {"mcpServers": {"fullseye": {"command": "abs"}},
                              "projects": {cwd.as_posix(): _project_entry("fullseye-mcp")}})
    info = setup_cmd.collect_env(home)
    assert info["mcp"] is True and info["mcp_local_stale"] is True


@pytest.mark.parametrize("lang", sorted(setup_cmd.M))
def test_setup_warns_about_the_old_local_registration_in_every_language(lang):
    assert setup_cmd.M[lang]["mcp_stale_local"].strip()
    for registered in (True, False):
        rc, out = _setup(["--yes", "--dry-run", "--lang", lang], info=_info(mcp=registered, stale=True))
        assert rc == 0
        assert "claude mcp remove fullseye -s local" in out, out
        assert setup_cmd.M[lang]["mcp_stale_local"] in out


def test_no_old_registration_warning_without_the_fact():
    rc, out = _setup(["--yes", "--dry-run", "--lang", "en"], info=_info(mcp=True, stale=False))
    assert "claude mcp remove fullseye" not in out
    info = _info(mcp=True)
    del info["mcp_local_stale"]                        # info built by older callers
    rc, out = _setup(["--yes", "--dry-run", "--lang", "en"], info=info)
    assert rc == 0 and "claude mcp remove fullseye" not in out


def test_setup_never_removes_or_rewrites_existing_registrations(monkeypatch, tmp_path):
    _fake_claude(monkeypatch)
    _fake_scripts(monkeypatch, tmp_path / "Scripts", with_script=True)
    calls = []
    _setup(["--yes", "--lang", "en"], info=_info(mcp=False, claude=True, stale=True), mcp_calls=calls)
    assert len(calls) == 1 and calls[0][1:4] == ["mcp", "add", "--scope"]
    assert not any("remove" in c for c in calls)


# --------------------------------------------------------------------------- shapes written by the real Claude Code
# M2(2026-12-20)の端から端までの確認で、Claude Code 2.1.351 が偽の home の ``~/.claude.json`` に
# 実際に書いた形をそのまま写した。フォルダ名に日本語と空白を含めた。キーは ``E:/x/y`` の形(前向きの斜線)。
# Shapes recorded from Claude Code 2.1.351 in the M2 sandbox (user-scope add, then a 1.3.0-style local add).
def _recorded_server(command):
    return {"type": "stdio", "command": command, "args": [], "env": {}}


def _recorded_settings(tmp_path, *, user=True, local_command="fullseye-mcp"):
    setup_dir, other, stale = tmp_path / "作業 dir", tmp_path / "other_project", tmp_path / "stale_project"
    for folder in (setup_dir, other, stale):
        folder.mkdir()
    data = {"projects": {
        setup_dir.as_posix(): {"hasTrustDialogAccepted": True},
        other.as_posix(): {"hasTrustDialogAccepted": True},
        stale.as_posix(): {"hasTrustDialogAccepted": True, "mcpServers": (
            {"fullseye": _recorded_server(local_command)} if local_command else {})},
    }}
    if user:
        data["mcpServers"] = {"fullseye": _recorded_server(str(tmp_path / "venv" / "Scripts" / SCRIPT_NAME))}
    _write_claude_json(tmp_path / "home", data)
    return tmp_path / "home", setup_dir, other, stale


def test_recorded_claude_code_settings_after_the_new_setup(tmp_path):
    home, setup_dir, other, stale = _recorded_settings(tmp_path)
    assert setup_cmd._mcp_registered(home) is True
    assert setup_cmd._stale_local_mcp(home, setup_dir) is False
    assert setup_cmd._stale_local_mcp(home, other) is False
    assert setup_cmd._stale_local_mcp(home, stale) is True        # 1.3.0 の local 登録が残るフォルダだけ


def test_recorded_claude_code_settings_left_by_the_old_setup_are_not_registered(tmp_path):
    # 1.3.0 の setup だけを回した後: local の登録しか無い。新しい setup は user スコープに登録し直す必要がある。
    home, _setup_dir, _other, stale = _recorded_settings(tmp_path, user=False)
    assert setup_cmd._mcp_registered(home) is False
    assert setup_cmd._stale_local_mcp(home, stale) is True


def test_recorded_claude_code_settings_after_removing_the_local_entry(tmp_path):
    # ``claude mcp remove fullseye -s local`` の後、Claude Code は空の mcpServers を残す。
    home, _setup_dir, _other, stale = _recorded_settings(tmp_path, local_command=None)
    assert setup_cmd._mcp_registered(home) is True
    assert setup_cmd._stale_local_mcp(home, stale) is False


# --------------------------------------------------------------------------- R1 review: which project key Claude Code uses
# Claude Code は、git の中の下のフォルダで ``claude mcp add`` を回すと、キーを git の根にする
# (2.1.351 で ``[project: <git の根>]``)。junction の下では、キーを実パス(junction の先)にする。
# 1.3.0 の setup を下のフォルダで回した人にも、同じ下のフォルダで注意が出ること(R1-brief-1 / R1-regress-2 / R1-failclosed-1)。
# Claude Code keys a folder inside a git repository by the repository root, and a junction by its real path.
def _git_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    deeper = repo / "sub" / "deeper"
    deeper.mkdir(parents=True)
    return repo, repo / "sub", deeper


@pytest.mark.parametrize("where", ["root", "sub", "deeper"])
def test_old_registration_under_the_git_root_is_detected_from_a_subfolder(tmp_path, where):
    repo, sub, deeper = _git_repo(tmp_path)
    home = tmp_path / "home"
    _write_claude_json(home, {"projects": {repo.as_posix(): _project_entry("fullseye-mcp")}})
    cwd = {"root": repo, "sub": sub, "deeper": deeper}[where]
    assert setup_cmd._stale_local_mcp(home, cwd) is True


def test_git_root_entry_that_is_already_absolute_is_not_warned_about(tmp_path):
    repo, sub, _deeper = _git_repo(tmp_path)
    home = tmp_path / "home"
    absolute = str(tmp_path / "Scripts" / SCRIPT_NAME)
    _write_claude_json(home, {"projects": {repo.as_posix(): _project_entry(absolute)}})
    assert setup_cmd._stale_local_mcp(home, sub) is False


def test_folders_above_the_git_root_are_not_used(tmp_path):
    # git の根より上のフォルダの登録は、Claude Code はこのフォルダでは使わない。注意も出さない。
    outer = tmp_path / "outer"
    repo = outer / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "sub").mkdir()
    home = tmp_path / "home"
    _write_claude_json(home, {"projects": {outer.as_posix(): _project_entry("fullseye-mcp")}})
    assert setup_cmd._stale_local_mcp(home, repo / "sub") is False


def test_without_git_a_parent_folder_entry_is_not_used(tmp_path):
    parent = tmp_path / "plain"
    (parent / "child").mkdir(parents=True)
    home = tmp_path / "home"
    _write_claude_json(home, {"projects": {parent.as_posix(): _project_entry("fullseye-mcp")}})
    assert setup_cmd._stale_local_mcp(home, parent / "child") is False


def test_collect_env_reports_the_old_registration_from_a_git_subfolder(monkeypatch, tmp_path):
    repo, sub, _deeper = _git_repo(tmp_path)
    monkeypatch.chdir(sub)
    home = tmp_path / "home"
    _write_claude_json(home, {"mcpServers": {"fullseye": {"command": "abs"}},
                              "projects": {repo.as_posix(): _project_entry("fullseye-mcp")}})
    info = setup_cmd.collect_env(home)
    assert info["mcp"] is True and info["mcp_local_stale"] is True


@pytest.mark.skipif(sys.platform != "win32", reason="NTFS junction")
def test_old_registration_under_the_real_path_of_a_junction_is_detected(tmp_path):
    import _winapi
    real = tmp_path / "realdir"
    real.mkdir()
    junction = tmp_path / "junc"
    _winapi.CreateJunction(str(real), str(junction))
    try:
        home = tmp_path / "home"
        _write_claude_json(home, {"projects": {real.as_posix(): _project_entry("fullseye-mcp")}})
        assert setup_cmd._stale_local_mcp(home, junction) is True
    finally:
        os.rmdir(junction)


# --------------------------------------------------------------------------- R1 review: CLAUDE_CONFIG_DIR
# Claude Code は ``CLAUDE_CONFIG_DIR`` があると、user スコープも projects も ``$CLAUDE_CONFIG_DIR/.claude.json``
# に書く(2.1.351 で確かめた)。setup も同じ所を読まないと、2 回目の setup が「未登録」と誤って
# ``claude mcp add --scope user`` を回し、'already exists in user config' で exit 1 になる(R1-regress-1)。
# With CLAUDE_CONFIG_DIR, Claude Code keeps ``.claude.json`` there; setup must read the same file.
def test_user_scope_registration_is_read_from_claude_config_dir(monkeypatch, tmp_path):
    home, config = tmp_path / "home", tmp_path / "cfg"
    _write_claude_json(config, {"mcpServers": {"fullseye": {"command": "abs"}}})
    home.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    assert setup_cmd._mcp_registered(home) is True


def test_with_claude_config_dir_the_home_file_is_not_used(monkeypatch, tmp_path):
    # Claude Code はこの時 ``~/.claude.json`` を読まない。そこにある登録で「登録済み」とは言わない。
    home, config = tmp_path / "home", tmp_path / "cfg"
    _write_claude_json(home, {"mcpServers": {"fullseye": {"command": "abs"}}})
    config.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    assert setup_cmd._mcp_registered(home) is False


def test_empty_claude_config_dir_means_the_home_file(monkeypatch, tmp_path):
    _write_claude_json(tmp_path, {"mcpServers": {"fullseye": {"command": "abs"}}})
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "")
    assert setup_cmd._mcp_registered(tmp_path) is True


def test_old_local_registration_is_read_from_claude_config_dir(monkeypatch, tmp_path):
    cwd = tmp_path / "proj"
    cwd.mkdir()
    home, config = tmp_path / "home", tmp_path / "cfg"
    home.mkdir()
    _write_claude_json(config, {"projects": {cwd.as_posix(): _project_entry("fullseye-mcp")}})
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    assert setup_cmd._stale_local_mcp(home, cwd) is True


def test_second_setup_with_claude_config_dir_does_not_add_again(monkeypatch, tmp_path):
    # 1 回目の setup が user スコープに書いた後(Claude Code はそれを CLAUDE_CONFIG_DIR の下に書く)、
    # 別のフォルダでの 2 回目は「登録済み」と数えて claude mcp add を回さない。
    home, config, other = tmp_path / "home", tmp_path / "cfg", tmp_path / "d2"
    home.mkdir()
    other.mkdir()
    _write_claude_json(config, {"mcpServers": {"fullseye": {"type": "stdio", "command": "abs", "args": []}}})
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    monkeypatch.chdir(other)
    _fake_claude(monkeypatch)
    _fake_scripts(monkeypatch, tmp_path / "Scripts", with_script=True)
    info = setup_cmd.collect_env(home)
    assert info["mcp"] is True and info["claude"] is True
    calls = []
    rc, out = _setup(["--yes", "--lang", "en"], info=info, mcp_calls=calls)
    assert rc == 0 and calls == [], out


@pytest.fixture(autouse=True)
def _no_claude_config_dir(monkeypatch):
    """この試験ファイルは、利用者の ``CLAUDE_CONFIG_DIR`` に依らない / ignore the caller's CLAUDE_CONFIG_DIR."""
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)


# --------------------------------------------------------------------------- R1 review: read the settings once
# collect_env は fullseye setup・doctor・引数なしの Studio の起動から呼ばれる。大きい ``.claude.json``
# (数 MB)を 2 回読むと起動が遅くなるので、1 回だけ読む(R1-regress-4)。
def test_collect_env_reads_the_claude_settings_once(monkeypatch, tmp_path):
    cwd = tmp_path / "proj"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    home = tmp_path / "home"
    _write_claude_json(home, {"mcpServers": {"fullseye": {"command": "abs"}},
                              "projects": {cwd.as_posix(): _project_entry("fullseye-mcp")}})
    reads = []
    real_read = setup_cmd._read_claude_json
    monkeypatch.setattr(setup_cmd, "_read_claude_json", lambda h: (reads.append(h), real_read(h))[1])
    info = setup_cmd.collect_env(home)
    assert info["mcp"] is True and info["mcp_local_stale"] is True
    assert reads == [home]


# --------------------------------------------------------------------------- R1 review: the real scripts folder
# 他の試験は ``_mcp_scripts_dir`` を差し替えている。依頼文 1. の選び方(いま動いている Python の
# ``sysconfig.get_path("scripts")``)そのものを確かめる(R1-brief-2)。
def test_scripts_dir_is_the_running_interpreters_scripts_path():
    import sysconfig
    assert setup_cmd._mcp_scripts_dir() == Path(sysconfig.get_path("scripts"))


# --------------------------------------------------------------------------- R1 review: the shown lines name the absolute target
# setup が表示する ``claude mcp add`` の行(引数なしの案内と、Claude Code が無い時の手書きの案内)は、
# 登録に使う ``mcp_server_command()`` と同じ絶対パスでなければならない。1.3.0 では表示の文が登録と
# 別に手で書かれていて食い違った(R1-tests-1)。行全体を比べ、相対の ``python`` や裸の ``fullseye-mcp.exe`` を落とす。
def _shown_add_lines(script: Path, with_script: bool):
    from fullseye.shellquote import quote_powershell_arg
    head = "claude mcp add --scope user fullseye -- "
    module = head + " ".join([quote_powershell_arg(os.path.abspath(sys.executable)), "-P", "-m", "fullseye.mcp"])
    if not with_script:
        return [module]
    return [head + quote_powershell_arg(str(script)), "or: " + module]


@pytest.mark.parametrize("with_script", [True, False])
@pytest.mark.parametrize("lang", sorted(setup_cmd.M))
def test_guidance_add_lines_name_the_absolute_target(monkeypatch, tmp_path, lang, with_script):
    script = _fake_scripts(monkeypatch, tmp_path / "Scripts", with_script=with_script)
    lines = [x.strip() for x in setup_cmd.guidance(lang).splitlines() if "mcp add" in x]
    assert lines == _shown_add_lines(script, with_script)


@pytest.mark.parametrize("with_script", [True, False])
@pytest.mark.parametrize("lang", sorted(setup_cmd.M))
def test_manual_add_lines_name_the_absolute_target(monkeypatch, tmp_path, lang, with_script):
    script = _fake_scripts(monkeypatch, tmp_path / "Scripts", with_script=with_script)
    rc, out = _setup(["--yes", "--lang", lang], info=_info(claude=False))
    assert rc == 0
    lines = [x.strip() for x in out.splitlines() if "mcp add" in x]
    assert lines == _shown_add_lines(script, with_script), out


# --------------------------------------------------------------------------- R1 review: reading never rewrites ~/.claude.json
# 依頼文 4.: 既にある登録は書き換えない・消さない。collect_env は setup のたび(--dry-run を含む)と
# 初回の案内で呼ばれるので、設定ファイルのバイト列が前後で同じことを確かめる(R1-tests-2)。
def _settings_with_everything(cwd: Path) -> bytes:
    data = {"mcpServers": {"fullseye": {"command": "abs"}, "other": {"command": "x"}},
            "projects": {cwd.as_posix(): _project_entry("fullseye-mcp"),
                         "C:/elsewhere": {"mcpServers": {"another": {"command": "y"}}}},
            "someUserSetting": 1}
    return json.dumps(data, indent=2).encode("utf-8")


def test_reading_the_claude_settings_never_rewrites_them(monkeypatch, tmp_path):
    cwd = tmp_path / "proj"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    home = tmp_path / "home"
    home.mkdir()
    raw = _settings_with_everything(cwd)
    (home / ".claude.json").write_bytes(raw)
    assert setup_cmd._stale_local_mcp(home, cwd) is True
    assert setup_cmd._mcp_registered(home) is True
    info = setup_cmd.collect_env(home)
    assert info["mcp"] is True and info["mcp_local_stale"] is True
    assert (home / ".claude.json").read_bytes() == raw
    assert sorted(p.name for p in home.iterdir()) == [".claude.json"]


@pytest.mark.parametrize("argv", [["--yes", "--dry-run"], ["--yes"]])
def test_setup_run_leaves_the_claude_settings_file_byte_for_byte(monkeypatch, tmp_path, argv):
    cwd = tmp_path / "proj"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    home = tmp_path / "home"
    home.mkdir()
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    raw = _settings_with_everything(cwd)
    (home / ".claude.json").write_bytes(raw)
    _fake_claude(monkeypatch)
    _fake_scripts(monkeypatch, tmp_path / "Scripts", with_script=True)
    calls = []
    out = io.StringIO()
    rc = setup_cmd.main(
        argv + ["--lang", "en"], is_tty=False, out=out, cuda_fn=lambda: False,
        run_fn=lambda cmd: 0, mcp_fn=lambda cmd: (calls.append(cmd), 0)[1],
        shortcuts_fn=lambda desktop: [], rag_fn=lambda: "skill", launch_fn=lambda: None)
    assert rc == 0, out.getvalue()
    assert "claude mcp remove fullseye -s local" in out.getvalue()
    assert calls == []                          # fullseye is already in the user scope
    assert (home / ".claude.json").read_bytes() == raw


# --------------------------------------------------------------------------- R1 review: the JSON example survives any output encoding
# 出力が UTF-8 でない(cp932・cp1252 のシェルやファイルへの書き出し)と、表示できない文字は ``?`` になる。
# JSON の例は ASCII だけで書く(``\\u`` の形)ので、貼れば元のパスに戻る(R1-failclosed-3)。
@pytest.mark.parametrize("encoding", ["cp932", "cp1252"])
def test_manual_json_example_round_trips_through_a_non_utf8_output(monkeypatch, tmp_path, encoding):
    script = _fake_scripts(monkeypatch, tmp_path / "José 山田 한글" / "Scripts", with_script=True)
    raw = io.BytesIO()
    out = io.TextIOWrapper(raw, encoding=encoding, errors="strict", newline="")
    rc = setup_cmd.main(
        ["--yes", "--lang", "en"], info=_info(claude=False), is_tty=False, out=out, cuda_fn=lambda: False,
        run_fn=lambda cmd: 0, mcp_fn=lambda cmd: 0, shortcuts_fn=lambda desktop: [], rag_fn=lambda: "skill",
        launch_fn=lambda: None)
    out.flush()
    assert rc == 0
    line = next(x for x in raw.getvalue().decode(encoding).splitlines() if '"mcpServers"' in x)
    assert line.strip().isascii(), line
    assert json.loads(line.strip())["mcpServers"]["fullseye"]["command"] == str(script)


# --------------------------------------------------------------------------- R1 review: very deep JSON is "unreadable", not a crash
# json は深い入れ子で ValueError でなく RecursionError を出す。読めない設定は {} として扱い、
# 未登録・注意なしで続ける(R1-failclosed-5)。
@pytest.mark.parametrize("payload", ["[" * 100000 + "]" * 100000, '{"a":' * 100000 + "1" + "}" * 100000])
def test_very_deeply_nested_settings_are_unreadable_not_a_crash(monkeypatch, tmp_path, payload):
    cwd = tmp_path / "proj"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    home = tmp_path / "home"
    _write_claude_json(home, payload)
    assert setup_cmd._read_claude_json(home) == {}
    assert setup_cmd._mcp_registered(home) is False
    assert setup_cmd._stale_local_mcp(home, cwd) is False
    info = setup_cmd.collect_env(home)
    assert info["mcp"] is False and info["mcp_local_stale"] is False


# --------------------------------------------------------------------------- R1 review: the plan names the user scope
# MCP には y/n の問いが無く、--yes でも Claude Code の user スコープ(全部のフォルダ)に書く。
# --dry-run の予定だけで書き先が分かるように、予定の行に user スコープと設定ファイルを出す(R1-failclosed-6)。
def _plan_lines(out: str):
    lines = out.splitlines()
    start = next(i for i, x in enumerate(lines) if x.strip() in (setup_cmd.M["ja"]["plan"], setup_cmd.M["en"]["plan"]))
    return [x.strip() for x in lines[start + 1:] if x.strip().startswith("- ")]


@pytest.mark.parametrize("lang", sorted(setup_cmd.M))
def test_plan_line_for_mcp_names_the_user_scope_and_the_settings_file(monkeypatch, tmp_path, lang):
    _fake_claude(monkeypatch)
    _fake_scripts(monkeypatch, tmp_path / "Scripts", with_script=True)
    rc, out = _setup(["--yes", "--dry-run", "--lang", lang], info=_info(claude=True))
    assert rc == 0
    mcp = [x for x in _plan_lines(out) if "MCP" in x]
    assert len(mcp) == 1, out
    assert "user" in mcp[0] and "~/.claude.json" in mcp[0], mcp
    cfg = tmp_path / "cfg"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    rc, out = _setup(["--yes", "--dry-run", "--lang", lang], info=_info(claude=True))
    mcp = [x for x in _plan_lines(out) if "MCP" in x]
    assert len(mcp) == 1 and str(cfg / ".claude.json") in mcp[0], mcp


def test_no_mcp_plan_line_when_already_registered(monkeypatch, tmp_path):
    _fake_claude(monkeypatch)
    _fake_scripts(monkeypatch, tmp_path / "Scripts", with_script=True)
    rc, out = _setup(["--yes", "--dry-run", "--lang", "en"], info=_info(claude=True, mcp=True))
    assert rc == 0 and not [x for x in _plan_lines(out) if "MCP" in x], out


# --------------------------------------------------------------------------- R1 review: npm's extensionless sh shim
# npm で入れた Claude Code は、同じフォルダに ``claude``(sh の台本)・``claude.cmd``・``claude.ps1`` を置く。
# Windows は拡張子の無い ``claude`` を起動できない(WinError 193)ので、PATHEXT の名前を先に選ぶ(R1-failclosed-7)。
@pytest.mark.skipif(sys.platform != "win32", reason="PATHEXT is Windows only")
def test_npm_style_folder_picks_the_cmd_shim_not_the_sh_script(monkeypatch, tmp_path):
    npm = tmp_path / "npm"
    npm.mkdir()
    (npm / "claude").write_bytes(b"#!/bin/sh\nexec node cli.js \"$@\"\n")
    (npm / "claude.cmd").write_bytes(b"@echo off\r\n")
    (npm / "claude.ps1").write_bytes(b"")
    monkeypatch.setenv("PATH", str(npm))
    monkeypatch.setenv("PATHEXT", ".COM;.EXE;.BAT;.CMD;.VBS;.JS")
    assert setup_cmd._path_executable("claude") == str(npm / "claude.cmd")


@pytest.mark.skipif(sys.platform != "win32", reason="PATHEXT is Windows only")
def test_path_search_keeps_the_folder_order_and_the_old_fallbacks(monkeypatch, tmp_path):
    first, second = tmp_path / "a", tmp_path / "b"
    first.mkdir()
    second.mkdir()
    (second / "claude.exe").write_bytes(b"")
    monkeypatch.setenv("PATHEXT", ".COM;.EXE;.BAT;.CMD")
    monkeypatch.setenv("PATH", os.pathsep.join([str(first), str(second)]))
    assert setup_cmd._path_executable("claude") == str(second / "claude.exe")
    (first / "claude.cmd").write_bytes(b"")
    assert setup_cmd._path_executable("claude") == str(first / "claude.cmd")       # earlier folder wins
    only_bare = tmp_path / "bare"
    only_bare.mkdir()
    (only_bare / "claude").write_bytes(b"")
    monkeypatch.setenv("PATH", str(only_bare))
    assert setup_cmd._path_executable("claude") == str(only_bare / "claude")        # unchanged when nothing else
    assert setup_cmd._path_executable("claude.exe") is None


# --------------------------------------------------------------------------- R1 review: sysconfig decides the scripts folder
# 依頼文 1. は scripts フォルダを ``sysconfig.get_path("scripts")`` と名指ししている。上の試験は本物の環境と
# 比べるので、venv の中では「``sys.executable`` のフォルダ」と区別できない。偽の sysconfig の答えを使い、
# 本物の環境に依らずに、選び方と ``mcp_server_command()`` がそこを使う事を確かめる(R1-tests-3)。
def test_scripts_dir_and_server_command_follow_sysconfig_scripts(monkeypatch, tmp_path):
    fake = tmp_path / "From sysconfig" / "Scripts"
    fake.mkdir(parents=True)
    (fake / SCRIPT_NAME).write_bytes(b"")
    real_get_path = setup_cmd.sysconfig.get_path

    def get_path(name, *args, **kwargs):
        return str(fake) if name == "scripts" else real_get_path(name, *args, **kwargs)

    monkeypatch.setattr(setup_cmd.sysconfig, "get_path", get_path)
    assert setup_cmd._mcp_scripts_dir() == fake
    assert setup_cmd.mcp_server_command() == [os.path.abspath(str(fake / SCRIPT_NAME))]


# --------------------------------------------------------------------------- R1 review: the note is in each language
# 上の試験は期待値を実装の辞書 ``M[lang]`` から取るので、ja の文が英語でも通った。依頼文 4. は
# 「setup の既存の言語で」と求めるので、ja の注意が日本語(かな・漢字を含む)で、en と違う事を見る(R1-tests-5)。
JAPANESE = re.compile(r"[぀-ヿ一-鿿]")


def test_old_registration_note_is_japanese_in_ja_and_differs_from_en():
    ja, en = setup_cmd.M["ja"]["mcp_stale_local"], setup_cmd.M["en"]["mcp_stale_local"]
    assert ja != en
    assert JAPANESE.search(ja), ja
    assert not JAPANESE.search(en), en
    for lang in setup_cmd.M:
        if lang != "en":
            assert setup_cmd.M[lang]["mcp_stale_local"] != en, lang
    rc, out = _setup(["--yes", "--dry-run", "--lang", "ja"], info=_info(mcp=True, stale=True))
    note = [x for x in out.splitlines() if "claude mcp remove fullseye -s local" in x]
    assert rc == 0 and len(note) == 1 and JAPANESE.search(note[0]), out


# --------------------------------------------------------------------------- R1 review: branches without a test
# 裸の名前の .cmd/.bat と前後の空白、sysconfig が答えられない時、今のフォルダが消えている時、
# 比べられないキーの時。どれも外すと落ちるように固める(R1-tests-6)。
@pytest.mark.parametrize("command", ["fullseye-mcp.cmd", "fullseye-mcp.bat", " fullseye-mcp ", "fullseye-mcp.EXE\t"])
def test_other_bare_forms_of_the_old_local_registration_are_detected(tmp_path, command):
    cwd = tmp_path / "proj"
    cwd.mkdir()
    _write_claude_json(tmp_path / "home", {"projects": {cwd.as_posix(): _project_entry(command)}})
    assert setup_cmd._stale_local_mcp(tmp_path / "home", cwd) is True


@pytest.mark.parametrize("command", ["fullseye-mcp.sh", "fullseye-mcp-old", "x fullseye-mcp"])
def test_names_that_only_start_like_the_bare_command_are_not_the_old_form(tmp_path, command):
    cwd = tmp_path / "proj"
    cwd.mkdir()
    _write_claude_json(tmp_path / "home", {"projects": {cwd.as_posix(): _project_entry(command)}})
    assert setup_cmd._stale_local_mcp(tmp_path / "home", cwd) is False


@pytest.mark.parametrize("error", [OSError("no scripts"), KeyError("scripts"), None])
def test_server_command_falls_back_when_the_scripts_folder_cannot_be_named(monkeypatch, error):
    real_get_path = setup_cmd.sysconfig.get_path

    def get_path(name, *args, **kwargs):
        if name != "scripts":
            return real_get_path(name, *args, **kwargs)
        if error is None:
            return None                                       # Path(None) -> TypeError
        raise error

    monkeypatch.setattr(setup_cmd.sysconfig, "get_path", get_path)
    assert setup_cmd.mcp_server_command() == [os.path.abspath(sys.executable), "-P", "-m", "fullseye.mcp"]


def test_a_vanished_current_folder_means_no_old_registration_warning(monkeypatch, tmp_path):
    _write_claude_json(tmp_path / "home", {"projects": {tmp_path.as_posix(): _project_entry("fullseye-mcp")}})

    def cwd(cls):
        raise FileNotFoundError("the current folder was removed")

    monkeypatch.setattr(Path, "cwd", classmethod(cwd))
    assert setup_cmd._stale_local_mcp(tmp_path / "home") is False


def test_folder_keys_that_cannot_be_compared_are_not_the_same_folder(tmp_path):
    assert setup_cmd._same_folder(None, str(tmp_path)) is False
    assert setup_cmd._same_folder(str(tmp_path), b"bytes") is False
    assert setup_cmd._same_folder(str(tmp_path), str(tmp_path)) is True


# --------------------------------------------------------------------------- R1 review: the note does not guess who wrote the entry
# README・INSTALLATION.md のとおりに手で ``claude mcp add fullseye -- fullseye-mcp`` を打った人にも同じ注意が出る。
# 注意は「古い形(裸の fullseye-mcp)の local 登録」とだけ言い、版や setup を出所と決めつけない(R1-handson-5)。
@pytest.mark.parametrize("lang", sorted(setup_cmd.M))
def test_old_registration_note_names_the_form_not_a_version(lang):
    note = setup_cmd.M[lang]["mcp_stale_local"]
    assert not re.search(r"\d+\.\d+\.\d+", note), note
    assert "setup" not in note, note
    assert "fullseye-mcp" in note and "local" in note
    assert "claude mcp remove fullseye -s local" in note


# --------------------------------------------------------------------------- claude.cmd and cmd.exe (N3)
# npm の claude.cmd は cmd.exe を通る。cmd.exe は引数を読み直すので、パスの & で切れて後ろが別のコマンドになる。
NPM_CLAUDE = str(Path(os.sep, "fake-npm", "claude.cmd"))
# Windows のフォルダ名に使える特別な文字だけ(| < > " は名前に使えないので、下の関数の試験で見る)
FOLDER_SPECIALS = ["R&D", "a^b", "100%", "a!b", "a(1)"]


@pytest.mark.parametrize("folder", FOLDER_SPECIALS)
@pytest.mark.parametrize("lang", sorted(setup_cmd.M))
def test_claude_cmd_is_not_run_when_the_path_has_a_cmd_special_character(monkeypatch, tmp_path, folder, lang):
    _fake_claude(monkeypatch, NPM_CLAUDE)
    # 空白の無いパスに固定する(空白があると list2cmdline が " で囲み、& ^ ( ) は cmd.exe に読まれない)
    # Keep the path free of spaces: a quoted part would hand & ^ ( ) over whole (see the MCPREG2 R1 tests below).
    script = Path(os.sep, "work", folder, "Scripts", SCRIPT_NAME)
    monkeypatch.setattr(setup_cmd, "mcp_server_command", lambda: [str(script)])
    calls = []
    rc, out = _setup(["--yes", "--lang", lang], info=_info(claude=True), mcp_calls=calls)
    assert rc == 0
    assert calls == []
    assert len(_refused_lines(out, lang)) == 1, out
    assert setup_cmd.M[lang]["mcp_auto"] not in out, out
    assert "claude mcp add" not in out, out      # a hand-run add would go through the same claude.cmd
    line = next(x for x in out.splitlines() if x.strip().startswith('{"mcpServers"'))     # the reason names it too
    assert json.loads(line.strip())["mcpServers"]["fullseye"]["command"] == str(script)


@pytest.mark.parametrize("folder", ["Taro Yamada", "plain"])
def test_claude_cmd_with_an_ordinary_path_is_still_run(monkeypatch, tmp_path, folder):
    _fake_claude(monkeypatch, NPM_CLAUDE)
    script = _fake_scripts(monkeypatch, tmp_path / folder / "Scripts", with_script=True)
    calls = []
    rc, out = _setup(["--yes", "--lang", "en"], info=_info(claude=True), mcp_calls=calls)
    assert rc == 0
    assert calls == [[NPM_CLAUDE, "mcp", "add", "--scope", "user", "fullseye", "--", str(script)]]
    assert not _refused_lines(out, "en"), out


def test_claude_exe_is_run_even_when_the_path_has_an_ampersand(monkeypatch, tmp_path):
    # claude.exe は cmd.exe を通らないので、& はそのまま 1 つの引数として届く
    _fake_claude(monkeypatch, CLAUDE)
    script = _fake_scripts(monkeypatch, tmp_path / "R&D" / "Scripts", with_script=True)
    calls = []
    rc, _out = _setup(["--yes", "--lang", "en"], info=_info(claude=True), mcp_calls=calls)
    assert rc == 0
    assert calls == [[CLAUDE, "mcp", "add", "--scope", "user", "fullseye", "--", str(script)]]


@pytest.mark.parametrize("special", sorted(set('&|<>^%!"()') | {"\r", "\n"}))
@pytest.mark.parametrize("launcher", ["claude.cmd", "claude.CMD", "claude.bat"])
def test_cmd_special_characters_anywhere_in_a_cmd_launch_are_unsafe(launcher, special):
    target = "C:\\x\\a" + special + "b\\fullseye-mcp.exe"
    assert setup_cmd._cmd_shim_would_split(["C:\\npm\\" + launcher, "mcp", "add", "--", target])
    # the launcher's own folder goes through cmd.exe too (npm's shim expands it unquoted: SET dp0=%~dp0).
    # ( ) are fine there, because setup always starts the launcher quoted (MCPREG2 R1 tests below).
    if special not in "()":
        assert setup_cmd._cmd_shim_would_split(["C:\\n" + special + "m\\" + launcher, "mcp", "add", "--",
                                                "C:\\ok.exe"])


@pytest.mark.parametrize("cmd", [
    ["C:\\npm\\claude.cmd", "mcp", "add", "--scope", "user", "fullseye", "--", "C:\\Users\\Taro Yamada\\x.exe"],
    ["C:\\bin\\claude.exe", "mcp", "add", "--", "C:\\R&D\\x.exe"],
    ["/usr/local/bin/claude", "mcp", "add", "--", "/home/r&d/x"],
    [],
])
def test_launches_that_cmd_exe_does_not_reparse_are_safe(cmd):
    assert not setup_cmd._cmd_shim_would_split(cmd)


@pytest.mark.skipif(sys.platform != "win32", reason="cmd.exe only")
def test_a_path_with_a_space_reaches_a_real_cmd_launcher_whole(tmp_path):
    # The guard lets a path with spaces through: make sure cmd.exe really hands it over in one piece.
    folder = tmp_path / "bin"
    folder.mkdir()
    shim = folder / "claude.cmd"
    shim.write_bytes(b'@echo off\r\necho [%*]>"%~dp0args.txt"\r\n')
    target = str(tmp_path / "Taro Yamada" / "Scripts" / "fullseye-mcp.exe")
    cmd = [str(shim), "mcp", "add", "--scope", "user", "fullseye", "--", target]
    assert not setup_cmd._cmd_shim_would_split(cmd)
    assert setup_cmd._default_run(cmd) == 0
    seen = (folder / "args.txt").read_text(errors="replace").strip()
    assert seen == '[mcp add --scope user fullseye -- "%s"]' % target, seen


# --------------------------------------------------------------------------- MCPREG2 R1: what cmd.exe really cuts
# 守りは「list2cmdline が " で囲む部分(空白かタブを含む部分)」と「囲まない部分」を分けて見る。囲まれた部分の中では
# & | < > ^ ( ) は cmd.exe に読まれず、% ! " と改行だけが危ない。claude.cmd 自身のパスは、いつも " で囲んで起動する
# (cmd.exe は囲まれていない名前を、空白とタブの他に U+3000・U+00A0・, ; = でも切る)。npm のシムは自分のフォルダを
# ``SET dp0=%~dp0`` で囲まずに展開するので、claude.cmd のフォルダでは ( ) の他の特別な文字を断る。
def _npm_like_shim(folder: Path) -> Path:
    """npm の cmd-shim と同じ骨組み(``SET dp0=%~dp0`` を囲まずに展開し、``%*`` をそのまま渡す)で、届いた引数を
    自分のフォルダの args.txt に書く偽の claude.cmd / a fake claude.cmd shaped like npm's cmd-shim."""
    folder.mkdir(parents=True, exist_ok=True)
    shim = folder / "claude.cmd"
    shim.write_bytes(b"@ECHO off\r\nGOTO start\r\n:find_dp0\r\nSET dp0=%~dp0\r\nEXIT /b\r\n:start\r\nSETLOCAL\r\n"
                     b"CALL :find_dp0\r\necho [%*]>\"%dp0%args.txt\"\r\n")
    return shim


@pytest.mark.skipif(sys.platform != "win32", reason="cmd.exe only")
@pytest.mark.parametrize("ch", [",", ";", "=", "\u3000", "\u00a0", "(", ")"])
def test_claude_cmd_in_a_folder_cmd_exe_would_cut_is_started_whole(tmp_path, ch):
    # R1-failclosed-1: 囲まずに起動すると、cmd.exe は <case>\x までを名前と見なし、隣の x.cmd(身代わり)を走らせた。
    case = tmp_path / "case"
    shim = _npm_like_shim(case / ("x%sy" % ch))
    (case / "x.cmd").write_bytes(b"@echo off\r\necho ran>\"%~dp0CANARY.txt\"\r\n")
    target = str(tmp_path / "venv" / "Scripts" / "fullseye-mcp.exe")
    cmd = [str(shim), "mcp", "add", "--scope", "user", "fullseye", "--", target]
    assert not setup_cmd._cmd_shim_would_split(cmd)
    assert setup_cmd._default_run(cmd) == 0
    assert not (case / "CANARY.txt").exists(), "cmd.exe cut the claude.cmd path and ran the decoy"
    seen = (shim.parent / "args.txt").read_text(errors="replace").strip()
    assert seen == "[mcp add --scope user fullseye -- %s]" % target, seen


def test_default_run_quotes_the_cmd_launcher_and_leaves_other_commands_alone(monkeypatch):
    seen = []
    monkeypatch.setattr(setup_cmd.sys, "platform", "win32")
    monkeypatch.setattr(setup_cmd.subprocess, "call", lambda arg: (seen.append(arg), 0)[1])
    shim = "C:\\x,y\\claude.cmd"
    assert setup_cmd._default_run([shim, "mcp", "add", "--", "C:\\Taro Yamada\\x.exe"]) == 0
    assert seen[-1] == '"C:\\x,y\\claude.cmd" mcp add -- "C:\\Taro Yamada\\x.exe"'
    exe = ["C:\\py\\python.exe", "-m", "pip", "install", "x"]
    assert setup_cmd._default_run(exe) == 0
    assert seen[-1] == exe


NPM_X86 = "C:\\Program Files (x86)\\nodejs\\claude.cmd"
NPM_PLAIN = "C:\\Users\\taro\\AppData\\Roaming\\npm\\claude.cmd"


def _add(launcher, *target):
    return [launcher, "mcp", "add", "--scope", "user", "fullseye", "--", *target]


@pytest.mark.parametrize("cmd", [
    _add(NPM_X86, "C:\\venv\\Scripts\\fullseye-mcp.exe"),
    _add(NPM_PLAIN, "C:\\Program Files (x86)\\Python311-32\\Scripts\\fullseye-mcp.exe"),
    _add(NPM_PLAIN, "C:\\Program Files (x86)\\Python311-32\\python.exe", "-P", "-m", "fullseye.mcp"),
    _add("C:\\Users\\Taro (Work)\\AppData\\Roaming\\npm\\claude.cmd",
         "C:\\Users\\Taro (Work)\\venv\\Scripts\\fullseye-mcp.exe"),
    _add(NPM_PLAIN, "C:\\work\\R&D Projects\\venv\\Scripts\\fullseye-mcp.exe"),
    _add(NPM_PLAIN, "C:\\Users\\taro\\OneDrive - R & D Lab\\venv\\Scripts\\fullseye-mcp.exe"),
    _add(NPM_PLAIN, "C:\\Users\\taro\\My Projects (2024)\\venv\\Scripts\\fullseye-mcp.exe"),
    _add(NPM_PLAIN, "C:\\Users\\taro\\a ^b\\venv\\Scripts\\fullseye-mcp.exe"),
    _add("C:\\a(1)\\npm\\claude.cmd", "C:\\venv\\Scripts\\fullseye-mcp.exe"),
])
def test_paths_cmd_exe_hands_over_whole_are_not_refused(cmd):
    # R1-failclosed-2 / R1-regress-1 / R1-handson-1: 土台は本物の cmd.exe でこれらを丸ごと届けて登録できた。
    assert not setup_cmd._cmd_shim_would_split(cmd), cmd


@pytest.mark.parametrize("cmd", [
    _add(NPM_PLAIN, "C:\\work\\R&D\\venv\\Scripts\\fullseye-mcp.exe"),        # & outside the quotes
    _add(NPM_PLAIN, "C:\\x\\a^b\\fullseye-mcp.exe"),
    _add(NPM_PLAIN, "C:\\x\\a(1)\\fullseye-mcp.exe"),
    _add(NPM_PLAIN, "C:\\x %OS% y\\fullseye-mcp.exe"),                        # % expands inside quotes too
    _add(NPM_PLAIN, "C:\\x !y\\fullseye-mcp.exe"),
    _add(NPM_PLAIN, "C:\\a b\r\nx\\fullseye-mcp.exe"),
    _add("C:\\R&D x\\npm\\claude.cmd", "C:\\venv\\Scripts\\fullseye-mcp.exe"),  # SET dp0=%~dp0 is not quoted
    _add("C:\\a ^b\\npm\\claude.cmd", "C:\\venv\\Scripts\\fullseye-mcp.exe"),
    _add("C:\\100% x\\npm\\claude.cmd", "C:\\venv\\Scripts\\fullseye-mcp.exe"),
])
def test_paths_cmd_exe_would_cut_are_still_refused(cmd):
    assert setup_cmd._cmd_shim_would_split(cmd), cmd


def test_setup_runs_claude_cmd_for_a_server_under_program_files_x86(monkeypatch, tmp_path):
    _fake_claude(monkeypatch, NPM_CLAUDE)
    script = _fake_scripts(monkeypatch, tmp_path / "Program Files (x86)" / "Python311-32" / "Scripts",
                           with_script=True)
    calls = []
    rc, out = _setup(["--yes", "--lang", "en"], info=_info(claude=True), mcp_calls=calls)
    assert rc == 0
    assert calls == [[NPM_CLAUDE, "mcp", "add", "--scope", "user", "fullseye", "--", str(script)]]
    assert "not registered automatically" not in out, out


@pytest.mark.skipif(sys.platform != "win32", reason="cmd.exe only")
@pytest.mark.parametrize("launcher_folder", ["npm", "Program Files (x86)/nodejs"])
def test_a_quoted_path_with_specials_reaches_a_real_cmd_launcher_whole(tmp_path, launcher_folder):
    shim = _npm_like_shim(tmp_path.joinpath(*launcher_folder.split("/")))
    target = str(tmp_path / "work" / "R&D Projects (2024) a ^b" / "Scripts" / "fullseye-mcp.exe")
    cmd = [str(shim), "mcp", "add", "--scope", "user", "fullseye", "--", target]
    assert not setup_cmd._cmd_shim_would_split(cmd)
    assert setup_cmd._default_run(cmd) == 0
    seen = (shim.parent / "args.txt").read_text(errors="replace").strip()
    assert seen == '[mcp add --scope user fullseye -- "%s"]' % target, seen


def _refused_lines(out: str, lang: str):
    head = setup_cmd.M[lang]["mcp_cmd_unsafe"].split("%")[0]
    return [x for x in out.splitlines() if head in x]


@pytest.mark.parametrize("lang", sorted(setup_cmd.M))
def test_refusal_names_the_path_the_character_and_the_settings_file(monkeypatch, tmp_path, lang):
    # R1-failclosed-3: 原因が claude.cmd のパスなら、そのパスを名指す(サーバーのパスを入れ直しても直らない)。
    launcher = str(Path(os.sep, "R&D", "npm", "claude.cmd"))
    _fake_claude(monkeypatch, launcher)
    monkeypatch.setattr(setup_cmd, "mcp_server_command", lambda: [str(Path(os.sep, "venv", SCRIPT_NAME))])
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    rc, out = _setup(["--yes", "--lang", lang], info=_info(claude=True), mcp_calls=[])
    lines = _refused_lines(out, lang)
    assert len(lines) == 1, out
    assert launcher in lines[0] and "'&'" in lines[0] and "~/.claude.json" in lines[0], lines
    # 原因がサーバーのパスなら、そのパスを名指す。CLAUDE_CONFIG_DIR があれば、その下のファイルを名指す。
    _fake_claude(monkeypatch, NPM_CLAUDE)
    server = str(Path(os.sep, "work", "a^b", SCRIPT_NAME))
    monkeypatch.setattr(setup_cmd, "mcp_server_command", lambda: [server])
    cfg = tmp_path / "cfg"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    rc, out = _setup(["--yes", "--lang", lang], info=_info(claude=True), mcp_calls=[])
    lines = _refused_lines(out, lang)
    assert len(lines) == 1, out
    assert server in lines[0] and "'^'" in lines[0] and str(cfg / ".claude.json") in lines[0], lines
    assert NPM_CLAUDE not in lines[0], lines


@pytest.mark.parametrize("lang", sorted(setup_cmd.M))
def test_refusal_is_in_the_results_table_and_the_next_steps(monkeypatch, lang):
    # R1-failclosed-5: 断った事が結果の表にも残り、次の手順は登録されていない前提で書く。
    _fake_claude(monkeypatch, NPM_CLAUDE)
    server = str(Path(os.sep, "work", "R&D", SCRIPT_NAME))
    monkeypatch.setattr(setup_cmd, "mcp_server_command", lambda: [server])
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    rc, out = _setup(["--yes", "--lang", lang], info=_info(claude=True), mcp_calls=[])
    assert rc == 0
    lines = out.splitlines()
    rows = [x for x in lines if x.strip().startswith("mcp ")]
    assert len(rows) == 1 and rows[0].split()[1] == "skipped" and server in rows[0], out
    next_lines = lines[lines.index(setup_cmd.M[lang]["next_hdr"]) + 1:]
    assert "  - " + setup_cmd.M[lang]["next_ai"] not in next_lines, next_lines
    assert any("~/.claude.json" in x for x in next_lines), next_lines


@pytest.mark.parametrize("lang", sorted(setup_cmd.M))
def test_dry_run_plan_says_why_mcp_is_not_registered(monkeypatch, lang):
    # R1-regress-2: --dry-run の計画にも、MCP を自動で登録しない理由を 1 行出す。
    _fake_claude(monkeypatch, NPM_CLAUDE)
    server = str(Path(os.sep, "work", "R&D", SCRIPT_NAME))
    monkeypatch.setattr(setup_cmd, "mcp_server_command", lambda: [server])
    calls = []
    rc, out = _setup(["--yes", "--dry-run", "--lang", lang], info=_info(claude=True), mcp_calls=calls)
    assert rc == 0 and calls == []
    mcp = [x for x in _plan_lines(out) if "MCP" in x]
    assert len(mcp) == 1 and server in mcp[0] and "'&'" in mcp[0], out


@pytest.mark.parametrize("launcher", ["C:\\npm\\claude.cmd ", "C:\\npm\\claude.cmd.", "C:\\npm\\claude.bat . "])
def test_guard_sees_a_cmd_launcher_with_trailing_spaces_or_dots(launcher):
    # R1-failclosed-4: Windows は名前の後ろの空白と . を無視して claude.cmd を cmd.exe で起動する。
    assert setup_cmd._cmd_shim_would_split([launcher, "mcp", "add", "--", "C:\\work\\R&D\\x.exe"])


@pytest.mark.skipif(sys.platform != "win32", reason="PATHEXT is Windows only")
def test_pathext_entries_with_spaces_still_find_the_plain_name(monkeypatch, tmp_path):
    npm = tmp_path / "npm"
    npm.mkdir()
    (npm / "claude.cmd").write_bytes(b"@echo off\r\n")
    monkeypatch.setenv("PATH", str(npm))
    monkeypatch.setenv("PATHEXT", ".EXE; .CMD ")
    assert setup_cmd._path_executable("claude") == str(npm / "claude.cmd")


@pytest.mark.parametrize("lang", sorted(setup_cmd.M))
def test_refusal_says_which_install_to_move(monkeypatch, lang):
    # R1-handson-4: 原因が claude.cmd のパスなら Claude Code を、サーバーのパスなら Fullseye の環境を入れ直すと言う
    # (claude.cmd の側に文字がある時に Fullseye を入れ直しても直らない)。
    # Say what to reinstall: Claude Code when its claude.cmd path is the cause, the Fullseye environment otherwise.
    m = setup_cmd.M[lang]
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    _fake_claude(monkeypatch, str(Path(os.sep, "R&D", "npm", "claude.cmd")))
    monkeypatch.setattr(setup_cmd, "mcp_server_command", lambda: [str(Path(os.sep, "venv", SCRIPT_NAME))])
    rc, out = _setup(["--yes", "--lang", lang], info=_info(claude=True), mcp_calls=[])
    lines = _refused_lines(out, lang)
    assert rc == 0 and len(lines) == 1, out
    assert m["mcp_move_claude"] in lines[0] and m["mcp_move_fullseye"] not in lines[0], lines
    _fake_claude(monkeypatch, NPM_CLAUDE)
    monkeypatch.setattr(setup_cmd, "mcp_server_command", lambda: [str(Path(os.sep, "work", "R&D", SCRIPT_NAME))])
    rc, out = _setup(["--yes", "--lang", lang], info=_info(claude=True), mcp_calls=[])
    lines = _refused_lines(out, lang)
    assert rc == 0 and len(lines) == 1, out
    assert m["mcp_move_fullseye"] in lines[0] and m["mcp_move_claude"] not in lines[0], lines
