# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Qt の描画エラーを既存の通知先に渡す。 / Send Qt paint errors to the existing exception hook."""

import functools
import sys


def guard_paint(paint):
    """連続する描画失敗は一度だけ通知し、成功後は再び通知する。

    Report consecutive paint failures once, and report again after a successful paint.
    Use at the Qt callback boundary, after painter scopes have unwound.
    """
    failed = "_paint_failed_" + paint.__qualname__

    @functools.wraps(paint)
    def draw(self, *args, **kwargs):
        try:
            result = paint(self, *args, **kwargs)
        except Exception:
            if not getattr(self, failed, False):
                setattr(self, failed, True)
                sys.excepthook(*sys.exc_info())
            return None
        if getattr(self, failed, False):
            delattr(self, failed)
        return result

    return draw
