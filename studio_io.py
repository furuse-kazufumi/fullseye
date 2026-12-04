"""Shared safe file writes for Studio.

Studio の利用者向けファイル保存を一か所に集約する。
Keep every replacement atomic: write a sibling temporary file, fsync it, then replace.
"""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
from typing import Callable


def atomic_write(path: str | os.PathLike, writer: Callable[[str], object], *, suffix: str | None = None):
    """Write *path* through a same-directory temporary file and replace it atomically.

    *writer* receives the temporary path and must close any file it opens.  The
    target is resolved before replacement so saving through a file symlink updates
    its referent and leaves the link in place.  Any writer, fsync, or replace
    failure removes only the temporary file and leaves the old target untouched.
    """
    requested = os.fspath(path)
    target = Path(os.path.realpath(requested))
    directory = target.parent
    temp_suffix = suffix if suffix is not None else (target.suffix or ".tmp")
    fd, temporary = tempfile.mkstemp(prefix=".fullseye-write-", suffix=temp_suffix,
                                     dir=str(directory))
    os.close(fd)
    try:
        writer(temporary)
        with open(temporary, "r+b") as handle:
            os.fsync(handle.fileno())
        os.replace(temporary, str(target))
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return requested
