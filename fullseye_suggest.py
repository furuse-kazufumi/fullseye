# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""fullseye_suggest — the suggestion box: from a few words of a person to a draft for GitHub or for a mail to the author.

Standard library only, no window, no network. This module returns text and links. The window is ``fullseye_suggest_qt``; what is sent, the person sends with
their own browser or mail program.

What may go in: the words of the person, the versions of Fullseye, Python and the system, the name of the operator, plain settings (numbers, on/off, short
words) and the text of an error. What is taken out of all of it (:func:`redact`, written as ``[…]``): paths, names of files and folders, the names of the
person and of the computer, values of environment variables with a secret, other secrets, mail and network addresses, links to other places than Fullseye.
When in doubt it is taken out. Pictures and arrays never go in.

A text that does not fit into a link is never cut: :func:`links` says so (``whole`` is False), and the window puts the text on the clipboard instead.
"""

import argparse
import getpass
import os
import platform
import re
import sys
from collections import namedtuple
from urllib.parse import quote

import studio_ask

REPOSITORY = "https://github.com/furuse-kazufumi/fullseye"
ISSUES = REPOSITORY + "/issues"
#: The kinds, and the form in ``.github/ISSUE_TEMPLATE`` for each.
KINDS = ("trouble", "wish", "praise")
FORMS = {"trouble": "bug_report.md", "wish": "wish_or_praise.md", "praise": "wish_or_praise.md"}
#: What stands before the title, and the heading over the words of the person. They are the headings of the forms, in both languages of the forms.
TITLES = {"trouble": "[Trouble / 困った] ", "wish": "[Wish / ほしい] ", "praise": "[Praise / よかった] "}
HEADINGS = {"trouble": "What happened / 何が起きたか", "wish": "In your own words / ひとこと", "praise": "In your own words / ひとこと"}
ENVIRONMENT = "Environment / 環境"
#: Where a mail to the author goes, as parts: (name, domain, top-level domain). Empty: there is no address, and no button for a mail. Only the window shows
#: it. It is kept in parts so that simple collectors of addresses do not find it; that does not hide it from anybody who reads this file.
AUTHOR_PARTS = ()
MARK = "[…]"
TITLE_MAX = 70
#: So much of an error goes in; the text says when it was cut.
MESSAGE_MAX = 4000

_Draft = namedtuple("Draft", "kind title body")
_Links = namedtuple("Links", "url whole")


class _SuggestError(ValueError):
    """There is nothing to write yet, or the kind is unknown."""


# -- what does not go in ------------------------------------------------------------------ #
_SECRET_NAME = r"(?:pass(?:word|wd|phrase)?|pwd|secret|token|api[_\- ]?key|access[_\- ]?key|private[_\- ]?key|credentials?|auth(?:orization)?|パスワード|暗証番号|密码|密碼|비밀번호|passwort|पासवर्ड)"
_SECRETS = (
    re.compile(r"-----BEGIN [A-Z ]+-----.*?(?:-----END [A-Z ]+-----|\Z)", re.S),
    re.compile(r"\b(?:sk|pk|rk|ghp|gho|ghs|ghu|github_pat|glpat|xox[a-z]|hf|pypi|AKIA|ASIA|AIza|ya29)[\-_.]?[A-Za-z0-9_\-.]{12,}"),
    re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}[A-Za-z0-9_\-.]*"),
    re.compile(r"(?<![A-Za-z0-9])(?=[A-Za-z+/_\-]*[0-9])[A-Za-z0-9+/_\-]{32,}={0,2}(?![A-Za-z0-9])"),
)
_BEARER = re.compile(r"\b(Bearer|Basic)\s+[^\s\"',;]+", re.I)
_NAMED_SECRET = re.compile(r"((?<![A-Za-z])[\w\-]*%s[\w\-]*[\"']?\s*(?:[:=]|は|is\b)\s*)(\"[^\"\n]*\"|'[^'\n]*'|[^\s,;]+)" % _SECRET_NAME, re.I)
_VARIABLE = re.compile(r"(?<![\w.])(\$env:\w+\s*=\s*|[A-Z][A-Z0-9]*_[A-Z0-9_]+=)(\"[^\"\n]*\"|'[^'\n]*'|[^\s,;]+)")
_MAIL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
_LINK = re.compile(r"\b(?!file:)[A-Za-z][A-Za-z0-9+.\-]*://[^\s<>\"'`「」、。]+", re.I)
_IP = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?![\w.])|(?<![\w:])(?:[0-9a-f]{1,4}:){4,7}[0-9a-f]{1,4}(?![\w:])", re.I)
_BACKSLASHED = re.compile(r"[^\s\"'`<>|()\[\]{},;]*\w\\+\w[^\s\"'`<>|()\[\]{},;]*")
_RELATIVE_FILE = re.compile(r"[^\s\"'`<>|()\[\]{},;=]*/[^\s\"'`<>|()\[\]{},;=/]*\.(?:%s)(?![A-Za-z0-9_])" % studio_ask._FILE_TYPES, re.I)
_FOLDERS = re.compile(r"(?<![\w/.])[\w.\-]+(?:/[\w.\-]+){2,}/?")
_OWN_PLACES = (REPOSITORY, "https://furuse.work/", "https://pypi.org/project/fullseye")


def _own_names():
    """Names of this person and this computer, in every form in which the system knows them."""
    found = [os.environ.get(k) for k in ("USERNAME", "USER", "LOGNAME", "COMPUTERNAME", "HOSTNAME", "USERDOMAIN", "SUDO_USER")]
    found.append(os.path.basename(os.path.expanduser("~").rstrip("\\/")))
    for ask in (platform.node, getpass.getuser):
        try:
            found.append(ask())
        except Exception:                                        # noqa: BLE001 - no such name on this system
            pass
    found += [part for name in found if name for part in re.split(r"[\s.@\\]+", name) if len(part) >= 3]
    return {n.strip() for n in found if n and len(n.strip()) >= 2 and n.strip() != "~"}


def _secret_values():
    return {v.strip() for k, v in os.environ.items() if len(v.strip()) >= 6 and re.search(_SECRET_NAME, k, re.I)}


def _redact(text, private=(), strict=False):
    """*text* without what must not go out. *private*: more names to take out (of a window, a file). *strict* is for the text of an error and for settings:
    there also ``one/two/three`` is taken for folders; in the words of a person it may be a list. Doing it twice changes nothing."""
    text = studio_ask._clean(text)
    for value in sorted(_secret_values(), key=len, reverse=True):
        text = text.replace(value, MARK)
    text = _LINK.sub(lambda m: m.group(0) if m.group(0).startswith(_OWN_PLACES) and "@" not in m.group(0) and "?" not in m.group(0) else MARK, text)
    text = _MAIL.sub(MARK, text)
    kept = []                                                    # links to Fullseye itself are not paths

    def keep(match):
        kept.append(match.group(0))
        return "\x01%d\x01" % (len(kept) - 1)
    text = _LINK.sub(keep, text)
    text = _BEARER.sub(r"\1 " + MARK, text)
    text = _NAMED_SECRET.sub(lambda m: m.group(1) + MARK, text)
    text = _VARIABLE.sub(lambda m: m.group(1) + MARK, text)
    text, _ = studio_ask._hide(text)
    text = studio_ask._PATH_NAME.sub(MARK, text)
    for pattern in (_BACKSLASHED, _RELATIVE_FILE, *((_FOLDERS,) if strict else ())):     # whole, before only the last name of them is seen
        text = pattern.sub(MARK, text)
    text, _ = studio_ask._hide_file_names(text, "file")
    text = text.replace(studio_ask.PATH_MARK + "/file", MARK)
    for pattern in (*_SECRETS, _IP):
        text = pattern.sub(MARK, text)
    names = _own_names() | {str(n).strip() for n in private if n and len(str(n).strip()) >= 2}
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(name), lambda _m: MARK, text, flags=re.I)
    text = re.sub("\x01(\\d+)\x01", lambda m: kept[int(m.group(1))], text)
    return re.sub(r"(?:%s[\\/]*){2,}" % re.escape(MARK), MARK, text)


# -- the draft ---------------------------------------------------------------------------- #
def _versions():
    """``[(name, value)]``: Fullseye, the system and Python. Numbers only, because a kernel may carry the name of a computer."""
    own = "unknown"
    try:                                                         # a folder with the sources knows it better than what is installed besides
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pyproject.toml"), encoding="utf-8") as f:
            text = f.read()
        found = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M) if re.search(r'^name\s*=\s*"fullseye"', text, re.M) else None
    except OSError:
        found = None
    try:
        from importlib.metadata import version
        own = found.group(1) if found else version("fullseye")
    except Exception:                                            # noqa: BLE001 - not installed
        pass
    # Windows 11 calls itself release 10: there the build tells it
    # Three numbers: the four of some kernels (6.6.87.2) look like a network address and would be taken out.
    release = re.match(r"[0-9]+(?:\.[0-9]+){0,2}", platform.version() if platform.system() == "Windows" else platform.release())
    system = " ".join(v for v in (platform.system() or "unknown", release.group(0) if release else "") if v)
    return [("fullseye", own), ("OS", system), ("Python", platform.python_version())]


def _setting(value, private):
    """A setting as text, or None when it is nothing that goes in."""
    if value is None or isinstance(value, (bool, int)):
        return str(value)
    if isinstance(value, float):
        return "%.6g" % value
    if isinstance(value, str) and len(value) <= 80 and "\n" not in value:
        return _redact(value, private, strict=True)
    if isinstance(value, (list, tuple)) and len(value) <= 8:
        parts = [_setting(v, private) for v in value]
        return None if None in parts else "(%s)" % ", ".join(parts)
    return None


def _fenced(text):
    """In a block of code: there GitHub calls nobody whose name stands after an "@", and reads no marks."""
    longest = max([len(m) for m in re.findall(r"`+", text)] or [0])
    fence = "`" * max(3, longest + 1)
    return "%s\n%s\n%s" % (fence, text, fence)


def _draft(kind, comment="", *, operator=None, settings=None, message=None, context=True, private=()):
    """The title and the text, as a :class:`Draft`. *context* False: only the words of the person. Nothing to say at all is a :class:`SuggestError`."""
    if kind not in KINDS:
        raise _SuggestError("unknown kind: %r (one of %s)" % (kind, ", ".join(KINDS)))
    said = _redact(comment or "", private).strip()
    operator = str(operator or "")
    operator = operator if context and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", operator) else ""
    message = _redact(message or "", private, strict=True).strip() if context else ""
    if not said and not message:
        raise _SuggestError("write a word first")
    first = next((ln.strip() for ln in (said or message).split("\n") if ln.strip()), "")
    title = re.sub(r"\s+", " ", first)
    if len(title) > TITLE_MAX:
        title = title[:TITLE_MAX].rstrip() + "…"                 # the whole sentence stands in the text
    parts = ["## " + HEADINGS[kind], "", said or "(no words / 記入なし)"]
    if message:
        if len(message) > MESSAGE_MAX:
            message = message[:MESSAGE_MAX].rstrip() + "\n(cut here: the first %d characters / ここで切りました)" % MESSAGE_MAX
        parts += ["", "## Message / 出た言葉", "", _fenced(message)]
    if context:
        lines = ["%s: %s" % row for row in _versions()]
        lines += ["operator: " + operator] if operator else []
        for key, value in (settings or {}).items():
            told = _setting(value, private)
            if told is not None and re.fullmatch(r"[A-Za-z_]\w{0,40}", str(key)) and not re.search(_SECRET_NAME + "|path|file|dir|folder|user|host", str(key), re.I):
                lines.append("%s = %s" % (key, told))
        parts += ["", "## " + ENVIRONMENT, "", _fenced("\n".join(lines))]
    return _Draft(kind, TITLES[kind] + title, "\n".join(parts) + "\n")


def _checked(made, private=()):
    """The draft as a person has changed it, once more without what must not go out."""
    title = re.sub(r"\s+", " ", _redact(made.title, private)).strip()
    return _Draft(made.kind, title, _redact(made.body, private).strip() + "\n")


# -- the links ---------------------------------------------------------------------------- #
def _quoted(text):
    return quote(studio_ask._clean(text), safe="")


def _github_link(made, platform=None):
    """:class:`Links`: the form on GitHub, filled in. When it would be too long for a link, the empty form and ``whole`` False."""
    form = "%s/new?template=%s" % (ISSUES, FORMS[made.kind])
    url = "%s&title=%s&body=%s" % (form, _quoted(made.title), _quoted(made.body))
    return _Links(url, True) if len(url) < studio_ask.url_max(platform) else _Links(form, False)


def _author_address():
    """The address of the author, or "" while there is none."""
    return "%s@%s" % (AUTHOR_PARTS[0], ".".join(AUTHOR_PARTS[1:])) if len(AUTHOR_PARTS) >= 3 else ""


def _mail_link(made, platform=None):
    """:class:`Links`: a mail to the author, filled in; too long: a mail without text and ``whole`` False. None while there is no address."""
    address = _author_address()
    if not address:
        return None
    to = "mailto:%s" % quote(address, safe="@")
    url = "%s?subject=%s&body=%s" % (to, _quoted(made.title), _quoted(made.body.rstrip("\n")).replace("%0A", "%0D%0A"))
    return _Links(url, True) if len(url) < studio_ask.url_max(platform) else _Links(to, False)


def _as_text(made):
    """What "copy" copies."""
    return "%s\n\n%s" % (made.title, made.body)


# -- the command -------------------------------------------------------------------------- #
def _main(argv=None):
    """``fullseye suggest``: the window; with ``--print`` the draft as text. Nothing is sent."""
    parser = argparse.ArgumentParser(prog="fullseye suggest", description="The suggestion box: write what is troublesome, what you wish for or what you like. "
                                     "It makes a draft; nothing is sent until you send it yourself.")
    parser.add_argument("words", nargs="*", help="your words, in any language")
    parser.add_argument("--kind", choices=KINDS, default="trouble")
    parser.add_argument("--op", help="the name of the operator that it is about")
    parser.add_argument("--print", action="store_true", dest="text", help="print the draft and the link instead of opening the window")
    args = parser.parse_args(argv)
    words = " ".join(args.words)
    if not args.text:
        try:
            import fullseye_suggest_qt
        except ImportError:
            print("The window needs PySide6 (pip install PySide6). The draft as text: fullseye suggest --print \"your words\"", file=sys.stderr)
            return 1
        return fullseye_suggest_qt._run(args.kind, words, operator=args.op)
    try:
        made = _draft(args.kind, words, operator=args.op)
    except _SuggestError as exc:
        print("fullseye suggest: %s" % exc, file=sys.stderr)
        return 2
    link = _github_link(made)
    print(_as_text(made))
    print("Everybody can read what is written on GitHub. Nothing has been sent. / GitHub に書くと誰でも読めます。まだ何も送っていません。")
    print(link.url if link.whole else "Too long for a link: copy the text above into %s" % link.url)
    return 0
