# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Whose windows are these? Finds the AI client or the terminal from which a call came. Standard library only.

A viewer window lives as long as the conversation it belongs to. The caller sends the chain of its parent
processes (process number, start time, name); the viewer process watches the nearest one that is an agent
client or a terminal. The script itself, the launchers of Python and a shell that runs one command
(``cmd /c``, ``powershell -Command``, ``bash -c``) end right after the call and do not count. A program that
is not known here counts when it still runs some time after the call; when it ends at once it was a wrapper
and the next one outward is watched.
"""
from __future__ import annotations

import os
import re
import sys
from contextlib import contextmanager

#: Programs that run an AI agent (lower case, without ``.exe``).
AGENTS = frozenset((
    "claude", "claude-code", "codex", "qwen", "gemini", "opencode", "crush", "goose", "goosed", "aider", "cline", "copilot",
    "kimi", "amp", "droid", "auggie", "kiro", "kiro-cli", "q", "cursor", "cursor-agent", "code", "code - insiders", "code-insiders",
    "code-tunnel", "codium", "vscodium", "windsurf", "trae", "zed", "antigravity", "void", "warp", "lm studio", "lmstudio",
    "jan", "cherry studio", "cherrystudio", "chatbox", "anythingllm", "msty", "5ire", "librechat", "open-webui", "witsy",
    "jetbrains", "idea64", "pycharm64", "webstorm64", "clion64", "rider64", "devenv"))
#: Script engines that agent clients are written for: an agent unless they only start another program.
ENGINES = frozenset(("node", "bun", "deno", "electron"))
_PACKAGE_RUNNER = re.compile(r"(npm-cli|npx-cli|npm-prefix|yarn|pnpm|corepack)(\.c?js)?\b", re.I)
#: Terminal programs (they end when the person closes them).
TERMINALS = frozenset((
    "windowsterminal", "wt", "conhost", "openconsole", "mintty", "alacritty", "wezterm-gui", "wezterm", "kitty", "ghostty",
    "conemu64", "conemu", "conemuc64", "hyper", "tabby", "gnome-terminal-", "gnome-terminal-server", "konsole", "xterm", "xfce4-terminal",
    "terminator", "tilix", "foot", "iterm2", "terminal", "tmux: server", "tmux", "screen", "sshd", "sshd-session"))
#: Small programs of a Unix-like shell that run another command and end: never the owner themselves.
WRAPPERS = frozenset(("env", "timeout", "xargs", "nohup", "time", "nice", "stdbuf", "setsid", "script", "make", "git", "busybox"))
SHELLS = frozenset(("cmd", "powershell", "pwsh", "bash", "sh", "zsh", "fish", "dash", "ash", "ksh", "nu", "tcsh", "csh", "xonsh"))
#: Ways to start Python: never the owner themselves.
LAUNCHERS = re.compile(r"^(python[\d.]*w?|py|pyw|pythonw[\d.]*|pypy[\d.]*|uv|uvx|uvw|pipx|poetry|hatch|pdm|conda|mamba|micromamba|rye"
                       r"|fullseye|fullseye-mcp|fullseye-studio|env|nohup|time|timeout|winpty|winpty-agent)$")
#: The session itself: whatever stands outside of these is not part of a conversation.
ROOTS = frozenset(("explorer", "services", "svchost", "wininit", "winlogon", "sihost", "taskeng", "taskhostw", "userinit", "csrss", "smss",
                   "system", "registry", "init", "systemd", "launchd", "launchservicesd", "kthreadd", "runtimebroker", "gnome-shell",
                   "plasmashell", "containerd-shim", "dockerd", "tini", "dumb-init", "sessionleader"))
_LIMIT = 40
#: One question and its answer (``qwen -p``, ``claude -p``, ``codex exec``): the program ends right after it, the person goes on in the terminal.
_ONE_SHOT_WORDS = {"claude": ("-p", "--print"), "qwen": ("-p", "--prompt"), "gemini": ("-p", "--prompt"), "codex": ("exec", "e"),
                   "opencode": ("run",), "crush": ("run",), "goose": ("run",), "copilot": ("-p", "--prompt")}


# --------------------------------------------------------------------------- #
# reading the processes
# --------------------------------------------------------------------------- #
def _windows_api():
    import ctypes
    from ctypes import wintypes as w

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.argtypes, k.OpenProcess.restype = (w.DWORD, w.BOOL, w.DWORD), w.HANDLE
    k.CloseHandle.argtypes = (w.HANDLE,)
    k.WaitForSingleObject.argtypes, k.WaitForSingleObject.restype = (w.HANDLE, w.DWORD), w.DWORD
    k.GetProcessTimes.argtypes = (w.HANDLE,) + (ctypes.POINTER(w.FILETIME),) * 4
    k.CreateToolhelp32Snapshot.argtypes, k.CreateToolhelp32Snapshot.restype = (w.DWORD, w.DWORD), w.HANDLE
    k.GetConsoleProcessList.argtypes, k.GetConsoleProcessList.restype = (ctypes.POINTER(w.DWORD), w.DWORD), w.DWORD
    return ctypes, w, k


def _windows_table():
    """``{pid: (parent pid, name)}`` of all processes."""
    ctypes, w, k = _windows_api()

    class Entry(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("usage", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_size_t), ("module", w.DWORD),
                    ("threads", w.DWORD), ("parent", w.DWORD), ("priority", w.LONG), ("flags", w.DWORD), ("name", w.WCHAR * 260)]
    snapshot = k.CreateToolhelp32Snapshot(2, 0)
    if snapshot in (None, w.HANDLE(-1).value):
        return {}
    table = {}
    try:
        k.Process32FirstW.argtypes = k.Process32NextW.argtypes = (w.HANDLE, ctypes.POINTER(Entry))
        entry = Entry()
        entry.size = ctypes.sizeof(Entry)
        more = k.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            table[entry.pid] = (entry.parent, entry.name)
            more = k.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        k.CloseHandle(snapshot)
    return table


def _windows_facts(pid, command=True):
    """``(start time, command line or None)`` of one process; ``None`` when it does not exist or may not be read."""
    ctypes, w, k = _windows_api()
    handle = k.OpenProcess(0x1000, False, pid)                    # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        return _windows_handle_facts(ctypes, w, k, handle, command)
    finally:
        k.CloseHandle(handle)


def _windows_handle_facts(ctypes, w, k, handle, command=True):
    """同じハンドルから生成時刻と引数を取る。 / Read creation time and command line on the same handle."""
    times = [w.FILETIME() for _ in range(4)]
    if not k.GetProcessTimes(handle, *map(ctypes.byref, times)):
        return None
    start = times[0].dwHighDateTime << 32 | times[0].dwLowDateTime
    line = None
    if command:
        query = ctypes.WinDLL("ntdll").NtQueryInformationProcess
        query.argtypes = (w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.ULONG, ctypes.POINTER(w.ULONG))
        need = w.ULONG(0)
        query(handle, 60, None, 0, ctypes.byref(need))             # ProcessCommandLineInformation
        if 0 < need.value <= 1 << 20:
            space = ctypes.create_string_buffer(need.value)
            if query(handle, 60, space, need.value, ctypes.byref(need)) >= 0:
                head = 2 * ctypes.sizeof(ctypes.c_void_p)         # UNICODE_STRING
                length = int.from_bytes(space.raw[:2], "little")
                line = space.raw[head:head + length].decode("utf-16-le", "replace")
    return start, line


def _windows_image(ctypes, w, k, handle):
    """実行ファイルの絶対パス。 / Full path of the process image."""
    size = w.DWORD(32768)
    space = ctypes.create_unicode_buffer(size.value)
    k.QueryFullProcessImageNameW.argtypes = (w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD))
    return os.path.normcase(space.value) if k.QueryFullProcessImageNameW(handle, 0, space, ctypes.byref(size)) else None


def _windows_argv(ctypes, w, k, line):
    """Windows の引用規則で引数を読む。 / Parse arguments using Windows quoting rules."""
    parse = ctypes.WinDLL("shell32").CommandLineToArgvW
    parse.argtypes, parse.restype = (w.LPCWSTR, ctypes.POINTER(ctypes.c_int)), ctypes.POINTER(w.LPWSTR)
    k.LocalFree.argtypes, k.LocalFree.restype = (w.HLOCAL,), w.HLOCAL
    count = ctypes.c_int()
    argv = parse(line, ctypes.byref(count)) if line else None
    if not argv:
        return []
    try:
        return argv[:count.value]
    finally:
        k.LocalFree(argv)


def _viewer_identity(instance):
    """起動したビューアーを記録する。 / Record the spawned viewer's identity."""
    if os.name == "nt":
        ctypes, w, k = _windows_api()
        k.GetCurrentProcess.restype = w.HANDLE
        handle = k.GetCurrentProcess()
        facts = _windows_handle_facts(ctypes, w, k, handle, command=False)
        start, image = facts[0] if facts else None, _windows_image(ctypes, w, k, handle)
    elif os.path.isdir("/proc/self"):
        facts = _proc_facts(os.getpid())
        start, image = facts[2] if facts else None, os.readlink("/proc/self/exe")
    else:
        start, image = myself()["start"], None
    return {"start": start, "image": image, "instance": instance}


@contextmanager
def _viewer_target(endpoint, state, *, legacy_executables=()):
    """確認したプロセスだけを指す終了関数を渡す。 / Yield an action bound to the verified process, or None."""
    pid, start, image, instance = (state.get(k) for k in ("pid", "start", "image", "instance"))
    legacy = os.name == "nt" and legacy_executables and all(k not in state for k in ("image", "instance", "heartbeat"))
    if (type(pid) is not int or not 0 < pid < 2**32 or pid == os.getpid() or type(start) is not int or start <= 0
            or not legacy and (not isinstance(image, str) or not isinstance(instance, str) or re.fullmatch(r"[0-9a-f]{32}", instance) is None)):
        yield None
        return
    args = ["-P", "-m", "fullseye_view_service", endpoint]
    if not legacy:
        args += ["--instance", instance]
    if os.name == "nt":
        ctypes, w, k = _windows_api()
        # 同一ハンドルで検査と終了。 / Keep the same handle for verification and termination.
        handle = k.OpenProcess(0x1000 | 0x00100000 | 1, False, pid)
        if not handle:
            yield None
            return
        try:
            k.TerminateProcess.argtypes = (w.HANDLE, w.UINT)
            facts = _windows_handle_facts(ctypes, w, k, handle)
            images = legacy_executables if legacy else (image,)
            actual = _windows_argv(ctypes, w, k, facts[1])[1:] if facts is not None else []
            if legacy and len(actual) == len(args) + 2 and actual[-2] == "--instance" and re.fullmatch(r"[0-9a-f]{32}", actual[-1]):
                actual = actual[:-2]                             # 古い本体を新しい呼び出し側が起動した / A newer client launched the older service.
            match = (facts is not None and facts[0] == start and actual == args
                     and _windows_image(ctypes, w, k, handle) in images and k.WaitForSingleObject(handle, 0) == 258)
            yield (lambda: bool(k.TerminateProcess(handle, 1)) and k.WaitForSingleObject(handle, 5000) == 0) if match else None
        finally:
            k.CloseHandle(handle)
        return
    import select
    import signal
    try:
        fd = os.pidfd_open(pid) if hasattr(signal, "pidfd_send_signal") else None
    except OSError:
        fd = None
    if fd is None:
        yield None
        return
    try:
        try:
            facts = _proc_facts(pid)
            with open("/proc/%d/cmdline" % pid, "rb") as file:
                words = file.read(1 << 20).rstrip(b"\0").split(b"\0")
            match = (facts is not None and facts[2] == start and os.stat("/proc/%d" % pid).st_uid == os.getuid()
                     and words[1:] == list(map(os.fsencode, args)) and os.readlink("/proc/%d/exe" % pid) == image)
        except OSError:
            match = False
        def terminate():
            wait = select.poll()
            wait.register(fd, select.POLLIN)
            try:
                signal.pidfd_send_signal(fd, signal.SIGKILL)
            except OSError:
                return False
            return bool(wait.poll(5000))
        yield terminate if match else None
    finally:
        os.close(fd)


def _proc_facts(pid):
    """Linux: ``(parent, name, start, command line, state)`` from ``/proc``; ``None`` when the process is gone."""
    try:
        with open("/proc/%d/stat" % pid, "rb") as fh:
            text = fh.read().decode("utf-8", "replace")
        name = text[text.index("(") + 1:text.rindex(")")]
        rest = text[text.rindex(")") + 2:].split()
        if rest[0] in "ZX":                                      # it has ended; only its parent has not yet asked for the exit code
            return None
        with open("/proc/%d/cmdline" % pid, "rb") as fh:
            line = fh.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
        return int(rest[1]), name, int(rest[19]), line, rest[0]
    except (OSError, ValueError, IndexError):
        return None


def _ps_table():
    """Other systems: ``{pid: (parent, name, start, command line)}`` from one call of ``ps``."""
    import subprocess
    table = {}
    try:
        text = subprocess.run(["ps", "-axo", "pid=,ppid=,lstart=,command="], capture_output=True, text=True, timeout=5,
                              env={"LC_ALL": "C", "PATH": os.pathsep.join(("/bin", "/usr" + "/bin"))}).stdout
    except (OSError, subprocess.SubprocessError):
        return table
    for row in text.splitlines():
        part = row.split(None, 7)
        if len(part) == 8 and part[0].isdigit():
            line = part[7]
            table[int(part[0])] = (int(part[1]), os.path.basename(line.split(" ")[0]), " ".join(part[2:7]), line)
    return table


def _windows_climb(pid, table):
    """The process *pid* and its parents in *table*, as far as they still run."""
    result, seen, young = [], set(), None
    while pid and pid not in seen and len(result) < _LIMIT and pid in table:
        seen.add(pid)
        facts = _windows_facts(pid)
        if facts is None:
            break
        if young is not None and facts[0] > young:               # the number was given to a new process: the parent is gone
            break
        young = facts[0]
        result.append({"pid": pid, "start": facts[0], "name": _plain(table[pid][1]), "command": facts[1]})
        pid = table[pid][0]
    return result


def _console_processes():
    """The numbers of the processes that share the console of this one (Windows)."""
    ctypes, w, k = _windows_api()
    space = (w.DWORD * 256)()
    count = k.GetConsoleProcessList(space, 256)
    return list(space[:count]) if 0 < count <= 256 else []


#: Shells that start a program through a copy of themselves (fork): the copy has their command line and ends with the program.
_FORKING = SHELLS - {"cmd", "powershell", "pwsh", "nu", "xonsh"}


def without_copies(entries):
    """*entries* without the copies that a shell makes of itself: of the same shell with the same command line, one directly inside the
    other, only the outermost counts. Git Bash keeps such a copy for each program, a subshell of Linux looks the same. A shell that was
    started by hand has a command line of its own (``bash`` inside ``bash --login -i``) and stays; of several that cannot be told apart
    the outermost keeps the windows, so they never close too early."""
    result = []
    for entry in entries:
        if result and entry["name"] in _FORKING and entry.get("command") and entry["name"] == result[-1]["name"] \
                and entry["command"] == result[-1].get("command"):
            result.pop()
        result.append(entry)
    return result


def _told(entry_of):
    """The Claude Code that says of itself that it has started this program (``CLAUDE_PID``), as an entry, else ``None``.

    Only a number is read, and it counts only when a program with this number runs that is Claude and is older than this one. Another
    agent that was started from there says so with a variable of its own: then nothing is known."""
    number = os.environ.get("CLAUDE_PID", "").strip()
    if not number.isdigit() or any(os.environ.get(name) for name in _OTHER_AGENTS):
        return None
    entry = entry_of(int(number))
    if entry is None or kind_of(entry) != "agent" or client_name(entry["name"], entry.get("command")) != "Claude":
        return None
    own = entry_of(os.getpid())
    return entry if own is not None and entry["start"] <= own["start"] else None


#: What other agents set for the programs that they start.
_OTHER_AGENTS = ("QWEN_CODE", "GEMINI_CLI", "CODEX_SANDBOX", "CODEX_THREAD_ID", "CODEX_CI", "OPENCODE", "CURSOR_AGENT", "CLINE_ACTIVE",
                 "COPILOT_CLI", "GOOSE_TERMINAL", "AUGMENT_AGENT")


def bridge(entries, others):
    """*entries*, continued when their last parent has ended before anybody was found who can be an owner.

    The programs of Git Bash (MSYS) start others through a process of their own that ends at once: ``bash x.sh``, ``timeout 20 python``
    and ``xargs python`` have a parent that is gone. The shell that the person or the AI client has started still sits at the same
    console. *others* are the chains of the processes at this console; the agent or terminal that **all** of the leading ones have in
    common is the owner. A program whose own chain is broken, too (``tail`` in ``bash x.sh | tail``), says nothing. When they do not
    agree nothing is added: a wrong owner would show the windows to another conversation.
    """
    if any(kind_of(e) in ("agent", "terminal", "root") for e in entries):
        return entries
    known, found, unnamed = {e["pid"] for e in entries}, [], []
    for one in others:
        one = [e for e in without_copies(one) if e["pid"] not in known]
        at = next((i for i, e in enumerate(one) if kind_of(e) == "agent"), None)
        if at is None:
            at = next((i for i, e in enumerate(one) if kind_of(e) == "terminal"), None)
        if at is not None:
            found.append((at, one))
            continue                                             # else: a program that is not in the lists has started the shell
        at = next((i for i, e in enumerate(one) if i and kind_of(e) == "unknown" and e["name"] not in SHELLS and e["name"] not in WRAPPERS), None)
        if at is not None:
            unnamed.append((at, one))
    found = found or unnamed
    found.sort(key=lambda pair: pair[0])
    for at, one in found:
        if all(any(e["pid"] == one[at]["pid"] for e in other) for _, other in found):
            return entries + one
    return entries


def chain():
    """The own process and its parents, nearest first: ``[{"pid", "start", "name", "command"}, ...]``."""
    result, seen, pid = [], set(), os.getpid()
    try:
        if os.name == "nt":
            table = _windows_table()
            result = _windows_climb(pid, table)
            if not any(kind_of(e) in ("agent", "terminal", "root") for e in result):
                result = bridge(result, [_windows_climb(other, table) for other in _console_processes() if other != pid])
            if not any(kind_of(e) in ("agent", "terminal", "root") for e in result):
                told = _told(lambda number: (_windows_climb(number, table) or [None])[0])
                result += [told] if told else []
        elif os.path.isdir("/proc/self"):
            while pid > 0 and pid not in seen and len(result) < _LIMIT:
                seen.add(pid)
                facts = _proc_facts(pid)
                if facts is None:
                    break
                result.append({"pid": pid, "start": facts[2], "name": _plain(facts[1]), "command": facts[3]})
                pid = facts[0]
        else:
            table = _ps_table()
            while pid in table and pid not in seen and len(result) < _LIMIT:
                seen.add(pid)
                parent, name, start, line = table[pid]
                result.append({"pid": pid, "start": start, "name": _plain(name), "command": line})
                pid = parent
    except Exception:                                            # noqa: BLE001 - without a chain the viewer falls back to its time limit
        pass
    return result


def _plain(name):
    name = os.path.basename(str(name)).strip().lower().lstrip("-")
    return name[:-4] if name.endswith((".exe", ".com")) else name


# --------------------------------------------------------------------------- #
# who counts
# --------------------------------------------------------------------------- #
def one_command(name, command):
    """Does this shell run one command and end? ``None`` when that cannot be said."""
    if command is None:
        return None
    words = re.sub(r'^\s*("[^"]*"|\S+)', "", command.lower()).split()
    if name == "cmd":
        for word in words:
            if word.startswith("/k"):
                return False
            if word.startswith("/c") or word.endswith("/c"):
                return True
        return False
    if name in ("powershell", "pwsh"):
        if "-noexit" in words:
            return False
        return any(re.match(r"[-/](c(o(m(m(a(n(d)?)?)?)?)?)?|e|ec|en(c(odedcommand)?)?|f(i(l(e)?)?)?|noni\w*)$", w) for w in words)
    for word in words:
        if word.startswith("--"):
            continue
        if re.match(r"-[a-z]*c[a-z]*$", word):
            return True
        if not word.startswith(("-", "+")):
            return None                                          # a script file: a wrapper or a long job
    return False


def kind_of(entry):
    """``"agent"``, ``"terminal"``, ``"skip"``, ``"root"`` or ``"unknown"`` for one entry of :func:`chain`."""
    name, command = entry["name"], entry.get("command")
    if name in ROOTS or entry["pid"] in (0, 1, 4) or name.startswith(("init(", "relay(")):       # the last two: WSL
        return "root"
    if name in AGENTS:
        return "agent"
    if name in ENGINES:
        return "unknown" if command and _PACKAGE_RUNNER.search(command) else "agent"
    if name in TERMINALS:
        return "terminal"
    if name in SHELLS:
        single = one_command(name, command)
        return "skip" if single else "terminal" if single is False else "unknown"
    return "unknown"


#: How a client is called in front of the number of its windows: the first word found in what the program says about itself.
_NICE = (("qwen", "Qwen"), ("claude", "Claude"), ("codex", "Codex"), ("gemini", "Gemini"), ("copilot", "Copilot"), ("opencode", "OpenCode"),
         ("cursor", "Cursor"), ("windsurf", "Windsurf"), ("cline", "Cline"), ("lmstudio", "LM Studio"), ("lm studio", "LM Studio"),
         ("lm-studio", "LM Studio"), ("visual studio code", "VS Code"), ("vscode", "VS Code"), ("jetbrains", "JetBrains"), ("kimi", "Kimi"),
         ("goose", "Goose"), ("crush", "Crush"), ("aider", "Aider"), ("inspector", "Inspector"), ("powershell", "PowerShell"),
         ("pwsh", "PowerShell"))


def _known(name, command):
    """The nice name when the program (or the script that an engine runs) is a known client, else ``None``."""
    low, line = name.strip().lower(), (command or "").lower()
    return next((nice for word, nice in _NICE if word in low or low in ENGINES and word in line), None)


def client_name(name, command=""):
    """``"qwen-cli-mcp-client"`` and ``node .../qwen-code/cli.js`` are both "Qwen"; a program that is not known keeps its own name."""
    name = str(name)
    low, nice = name.strip().lower(), _known(name, command)
    if nice:
        return nice
    package = re.findall(r"node_modules[\\/](?:@[^\\/]+[\\/])?([^\\/\s\"]+)", command or "") if low in ENGINES else ()
    if package:
        name = package[-1]
    if low in ("code", "code - insiders", "code-insiders", "code-tunnel"):
        return "VS Code"
    if low in TERMINALS:
        return "Terminal"
    words = [w for w in re.split(r"[^\w]+|_", name.strip()) if w and w.lower() not in ("mcp", "client", "cli", "server", "app", "the")]
    text = re.sub(r"\s+(\d+)$", r"\1", " ".join(words))[:20].strip()
    return (text[:1].upper() + text[1:]) if any(c.isalpha() for c in text) else "Python"


def one_shot(name, command):
    """Does this agent answer one question and end? Then the windows belong to the terminal (or the agent) from which it was started."""
    parts = [p.strip('"') for p in re.findall(r'"[^"]*"|\S+', command or "")][1:]
    if name in ENGINES:
        while parts and parts[0].startswith("-"):                # options of the engine, then the script
            parts = parts[1:]
        script, parts = (parts[0].lower() if parts else ""), parts[1:]
        known = next((words for word, words in _ONE_SHOT_WORDS.items() if word in script), ())
    else:
        known = _ONE_SHOT_WORDS.get(name, ())
    first = next((p for p in parts if not p.startswith("-")), "")
    return any(p.split("=")[0] in known for p in parts if p.startswith("-")) or first in known


def _group():
    """A key that all calls from the same terminal share, where no program can be found that owns them."""
    import hashlib
    for name in ("WT_SESSION", "TERM_SESSION_ID", "WINDOWID", "ConEmuPID", "WEZTERM_PANE", "TMUX_PANE"):
        if os.environ.get(name):
            return "terminal-" + hashlib.sha256((name + "=" + os.environ[name]).encode("utf-8", "replace")).hexdigest()[:16]
    return "alone"


def owner(entries=None):
    """``{"key", "name", "client", "watch": [entry, ...]}`` for the caller; an empty ``watch`` when nobody could be found.

    ``key`` names the conversation: the nearest agent client, else the nearest terminal, else the outermost
    program below the desktop; where only shells and wrappers are left whose own parent has ended, a key that stands for the terminal
    (the windows then close after the time limit). ``client`` is its name for people. ``watch`` is the agent client; where none is known, the programs that
    may be one or only a wrapper, nearest first, up to the terminal. ``FULLSEYE_VIEW_OWNER=<process number>`` names the owner outright.
    """
    entries = without_copies(chain() if entries is None else entries)
    asked = os.environ.get("FULLSEYE_VIEW_OWNER", "").strip()
    if asked.isdigit():
        named = next((dict(e) for e in entries if e["pid"] == int(asked)), None) or process(int(asked))
        if named:
            named["kind"] = "agent"
            return _owner([named], named)
    watch, best, program, terminal, rooted, shot = [], None, False, False, False, None
    for index, entry in enumerate(entries):
        kind = kind_of(entry)
        if kind == "root":
            rooted = True
            break
        if kind == "agent" and one_shot(entry["name"], entry.get("command")):
            program, shot = True, shot or client_name(entry["name"], entry.get("command"))
            continue
        if LAUNCHERS.match(entry["name"]) and kind == "unknown" and not program:
            continue                                             # the script itself and the launchers that started it
        if kind == "skip":
            program = True                                       # behind this shell another program begins
            continue
        if index == 0:
            continue
        program = True
        engine = kind == "agent" and entry["name"] in ENGINES and not _known(entry["name"], entry.get("command"))
        entry = {"pid": entry["pid"], "start": entry["start"], "name": entry["name"], "kind": "unknown" if engine else kind,
                 "client": client_name(entry["name"], entry.get("command"))}
        if kind == "agent" and not engine:
            return _owner([entry], entry, shot)
        if not terminal:
            watch.append(entry)
        terminal = terminal or kind == "terminal"
        if best is None and (engine or terminal):                # an unknown script may be the agent itself
            best = entry
    transient = not rooted and not terminal and all(e["name"] in SHELLS or e["name"] in WRAPPERS for e in watch)
    if not watch or transient:                                   # what is known has already ended, or ends with this call
        key = _group()
        return {"key": key, "name": "", "client": "Python" if key == "alone" else "Terminal", "watch": []}
    return _owner(watch, best or watch[-1], shot)


def _owner(watch, best, shot=None):
    """*shot*: the name of the agent that answers one question only; its windows stay with whoever has started it."""
    return {"key": "%s-%s" % (best["pid"], best["start"]), "name": best["name"], "watch": watch, **({"stay": True} if shot else {}),
            "client": best.get("client") or client_name(best["name"], best.get("command"))}


def inside(entries):
    """Where the window may be in which the person types, nearest first (for ``fullseye_view_terminal.find``): the processes of
    :func:`chain` up to the desktop; ``window`` = a client or a terminal, whose own window counts, of the others only the console."""
    entries = without_copies(entries)
    result = [{"x11": int(os.environ["WINDOWID"])}] if os.name != "nt" and os.environ.get("WINDOWID", "").isdigit() else []
    for entry in entries:
        kind = kind_of(entry)
        if kind == "root":
            break
        result.append({"pid": entry["pid"], "window": kind in ("agent", "terminal")})
    return result


def process(pid):
    """One entry like those of :func:`chain` for any process number, or ``None``."""
    if os.name == "nt":
        facts = _windows_facts(pid, command=False)
        name = _windows_table().get(pid, (0, ""))[1] if facts else ""
        return {"pid": pid, "start": facts[0], "name": _plain(name)} if facts else None
    if os.path.isdir("/proc/self"):
        facts = _proc_facts(pid)
        return {"pid": pid, "start": facts[2], "name": _plain(facts[1])} if facts else None
    row = _ps_table().get(pid)
    return {"pid": pid, "start": row[2], "name": _plain(row[1])} if row else None


def myself():
    """The own process as a keeper of windows (the MCP server: its windows end with it)."""
    return dict(process(os.getpid()) or {"pid": os.getpid(), "start": 0, "name": _plain(sys.executable)}, kind="agent")


# --------------------------------------------------------------------------- #
# watching (viewer process)
# --------------------------------------------------------------------------- #
def processor_seconds(pid):
    """Processor time that a process has used so far; ``None`` when that cannot be found out."""
    if os.name == "nt":
        ctypes, w, k = _windows_api()
        handle = k.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return None
        try:
            times = [w.FILETIME() for _ in range(4)]
            if not k.GetProcessTimes(handle, *map(ctypes.byref, times)):
                return None
            return sum(t.dwHighDateTime << 32 | t.dwLowDateTime for t in times[2:]) / 1e7      # kernel and user, in 100 ns
        finally:
            k.CloseHandle(handle)
    try:
        with open("/proc/%d/stat" % int(pid), "rb") as fh:
            parts = fh.read().rsplit(b")", 1)[1].split()
        return (int(parts[11]) + int(parts[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError):
        return None


def alive(entry):
    """Does this very process (number and start time) still run? In doubt ``True``."""
    pid, start = int(entry["pid"]), entry.get("start")
    if os.name == "nt":
        ctypes, w, k = _windows_api()
        handle = k.OpenProcess(0x1000 | 0x00100000, False, pid)   # QUERY_LIMITED_INFORMATION | SYNCHRONIZE
        if not handle:
            return ctypes.get_last_error() == 5                   # access denied: it is there; no such number: it is gone
        try:
            times = [w.FILETIME() for _ in range(4)]
            if start and k.GetProcessTimes(handle, *map(ctypes.byref, times)):
                if times[0].dwHighDateTime << 32 | times[0].dwLowDateTime != start:
                    return False
            return k.WaitForSingleObject(handle, 0) != 0
        finally:
            k.CloseHandle(handle)
    if os.path.isdir("/proc/self"):
        facts = _proc_facts(pid)
        return facts is not None and facts[4] not in "ZX" and (not start or facts[2] == start)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass
    return True
