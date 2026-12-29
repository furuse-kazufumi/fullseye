# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The redaction of the suggestion box as it was up to 1.4.0, for comparison only: its answers are right, its time grows with the square of the length.
Used by ``test_suggest_redact_speed_2026_12_30.py``."""
import re

import fullseye_suggest as now
import studio_ask
from studio_ask import (_DRIVE_AT, _FILE_TYPES, _FIRST_SEGMENT, _NAME_END, _PATH_NAME, _QUOTED_NAME, _QUOTES, _START, _TERMINATOR, _USER_ROOTS, _WEB_URL,
                        PATH_MARK, _closing_quote, _looks_like_a_folder)

MARK, _SECRET_NAME, _OWN_PLACES = now.MARK, now._SECRET_NAME, now._OWN_PLACES
_BEARER, _VARIABLE, _IP, _own_names, _secret_values = now._BEARER, now._VARIABLE, now._IP, now._own_names, now._secret_values
_SEPARATORS = re.compile(r"[\\/]+")
_BARE_NAME = re.compile(r"[^\s\"'`「」『』“”‘’«»/\\:;,()\[\]{}<>|=]+\.(?:%s)(?![A-Za-z0-9_(])" % _FILE_TYPES, re.I)
_SECRETS = (
    re.compile(r"-----BEGIN [A-Z ]+-----.*?(?:-----END [A-Z ]+-----|\Z)", re.S),
    re.compile(r"\b(?:sk|pk|rk|ghp|gho|ghs|ghu|github_pat|glpat|xox[a-z]|hf|pypi|AKIA|ASIA|AIza|ya29)[\-_.]?[A-Za-z0-9_\-.]{12,}"),
    re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}[A-Za-z0-9_\-.]*"),
    re.compile(r"(?<![A-Za-z0-9])(?=[A-Za-z+/_\-]*[0-9])[A-Za-z0-9+/_\-]{32,}={0,2}(?![A-Za-z0-9])"),
)
_NAMED_SECRET = re.compile(r"((?<![A-Za-z])[\w\-]*%s[\w\-]*[\"']?\s*(?:[:=]|は|is\b)\s*)(\"[^\"\n]*\"|'[^'\n]*'|[^\s,;]+)" % _SECRET_NAME, re.I)
_MAIL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
_LINK = re.compile(r"\b(?!file:)[A-Za-z][A-Za-z0-9+.\-]*://[^\s<>\"'`「」、。]+", re.I)
_BACKSLASHED = re.compile(r"[^\s\"'`<>|()\[\]{},;]*\w\\+\w[^\s\"'`<>|()\[\]{},;]*")
_RELATIVE_FILE = re.compile(r"[^\s\"'`<>|()\[\]{},;=]*/[^\s\"'`<>|()\[\]{},;=/]*\.(?:%s)(?![A-Za-z0-9_])" % _FILE_TYPES, re.I)
_FOLDERS = re.compile(r"(?<![\w/.])[\w.\-]+(?:/[\w.\-]+){2,}/?")


def _parent_name(path_head: str) -> str:
    parts = [p for p in _SEPARATORS.split(path_head) if p]
    return parts[-1].lower() if parts else ""


def _hide_in_line(line: str) -> tuple:
    """1 行の中の手元のパスを ``<…>/ファイル名`` にする。返すのは ``(行, 落としたパスの数)``。"""
    if "/" not in line and "\\" not in line:
        return line, 0
    urls = [m.span() for m in _WEB_URL.finditer(line)]
    starts = [m for m in _START.finditer(line) if not any(a <= m.start() < b for a, b in urls)]
    if not starts:
        return line, 0
    out, pos, count = [], 0, 0
    for i, m in enumerate(starts):
        if m.start() < pos:
            continue                                         # 前のパスの中だった
        root_end = m.end()
        windows = m.lastgroup in ("drive", "dev") or "\\" in m.group(0)
        if m.lastgroup in ("file", "dev"):                   # file: の URL・長いパスの頭: 続くドライブまでが頭
            drive = _DRIVE_AT.match(line, root_end)
            if drive:
                root_end, windows = drive.end(), True
        elif m.lastgroup == "drive":
            # 書式の文字列("x:" + 改行の表記 など)を、できるだけパスと見ない: 最初の名前が 1 字で、そこで文字列が終わる
            first = _FIRST_SEGMENT.match(line, root_end)
            if len(first.group(0)) <= 1 and line[first.end():first.end() + 1] in ("", "'", '"', "`"):
                continue
        close = _QUOTES.get(line[m.start() - 1:m.start()]) if m.start() > 0 else None
        quoted_end = _closing_quote(line, root_end, close) if close else -1
        if quoted_end >= 0:                                  # 引用符の中: 閉じる引用符までがパス
            limit = quoted_end
            body = line[root_end:limit]
            last = max(body.rfind("\\"), body.rfind("/"))
            dirs_end = root_end + last + 1
        else:
            limit = len(line)
            stop = _TERMINATOR.search(line, root_end)
            if stop:
                limit = stop.start()
            for later in starts[i + 1:]:                     # 同じ行の次のパス
                if later.start() > root_end:
                    limit = min(limit, later.start())
                    break
            for a, _b in urls:                               # 同じ行の後ろの URL
                if a > root_end:
                    limit = min(limit, a)
                    break
            body = line[root_end:limit]
            # Windows のパス: 逆斜線は、行の中に在るかぎりパスの区切り(そこまで全部を落とす)。文の中に、パスでない
            # 逆斜線はまず無い。POSIX のパス(/ や ~/ で始まる)では、逆斜線を区切りに数えない。
            at = body.rfind("\\") + 1 if windows else 0
            while True:                                      # 「/」は、前がフォルダ名らしい間だけ
                nxt = body.find("/", at)
                if nxt < 0:
                    break
                after_user_root = _parent_name(line[m.start():root_end + at]) in _USER_ROOTS
                if not after_user_root and not _looks_like_a_folder(body[at:nxt]):
                    break                                    # 利用者名の位置は、文らしく見えても落とす(残さない側へ倒す)
                at = nxt + 1
            dirs_end = root_end + at
        rest = line[dirs_end:limit]
        end = dirs_end
        if _parent_name(line[m.start():dirs_end]) in _USER_ROOTS:
            # パスの最後が利用者名(…/Users/<名前>): ファイル名として残さない
            end = limit if quoted_end >= 0 else dirs_end + _NAME_END.search(rest).start()
            mark = PATH_MARK
        elif rest and not rest[0].isspace():
            mark = PATH_MARK + "/"
        else:
            mark = PATH_MARK
        out.append(line[pos:m.start()])
        out.append(mark)
        pos = end
        count += 1
    out.append(line[pos:])
    return "".join(out), count


def _hide(text: str) -> tuple:
    """``(手元のパスを落とした文, 落とした数)``。*text* は整えた後の文(改行は ``\\n``)。"""
    if "/" not in text and "\\" not in text:
        return text, 0
    lines, total = [], 0
    for line in text.split("\n"):
        line, n = _hide_in_line(line)
        lines.append(line)
        total += n
    return "\n".join(lines), total


def _hide_file_names(text: str, file: str) -> tuple:
    """``(ファイル名も伏せた文, 伏せた数)``。*text* は :func:`_hide` を通した文、*file* は名前の代わりに書く語。

    伏せる物: ``<…>/`` の後ろの名前、引用符の中のファイル名(空白を含んでいてよい)、知られた拡張子の付いた語。引用符も
    フォルダも無い、空白を含む名前(``Yamada Taro.png``)は、どこから名前か決められないので、最後の語だけになる。"""
    mark = PATH_MARK + "/" + file
    text, a = _PATH_NAME.subn(lambda _m: "\0", text)
    text, b = _QUOTED_NAME.subn(lambda m: m.group(1) + "\0", text)
    text, c = _BARE_NAME.subn(lambda _m: "\0", text)
    return text.replace("\0", mark), a + b + c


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
    text, _ = _hide(text)
    text = studio_ask._PATH_NAME.sub(MARK, text)
    for pattern in (_BACKSLASHED, _RELATIVE_FILE, *((_FOLDERS,) if strict else ())):     # whole, before only the last name of them is seen
        text = pattern.sub(MARK, text)
    text, _ = _hide_file_names(text, "file")
    text = text.replace(studio_ask.PATH_MARK + "/file", MARK)
    for pattern in (*_SECRETS, _IP):
        text = pattern.sub(MARK, text)
    names = _own_names() | {str(n).strip() for n in private if n and len(str(n).strip()) >= 2}
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(name), lambda _m: MARK, text, flags=re.I)
    text = re.sub("\x01(\\d+)\x01", lambda m: kept[int(m.group(1))], text)
    return re.sub(r"(?:%s[\\/]*){2,}" % re.escape(MARK), MARK, text)


# -- the draft ---------------------------------------------------------------------------- #
