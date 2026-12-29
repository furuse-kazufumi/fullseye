# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Qt の描画エラーを呼び出し元か通知先へ渡す。 / Deliver Qt paint errors to the caller or reporter."""

from contextlib import contextmanager
from contextvars import ContextVar
import functools
import sys


_capture_errors = ContextVar("capture_errors", default=None)
_reporter = ContextVar("paint_error_reporter", default=None)


@contextmanager
def _paint_error_reporter(report):
    """すべての描画エラーとログの要否を通知する。 / Observe every uncaught paint error and whether to log it."""
    token = _reporter.set(report)
    try:
        yield
    finally:
        _reporter.reset(token)


def _grab_picture(widget, *args):
    """Qt の描画終了後に失敗を送出する。 / Raise paint failures after Qt finishes drawing."""
    errors = []
    token = _capture_errors.set(errors)
    try:
        picture = widget.grab(*args)
    finally:
        _capture_errors.reset(token)
    if errors:
        raise errors.pop()
    return picture


def _guard_paint(paint):
    """成功まで同じ描画失敗のログを抑える。 / Log each paint failure once until a successful paint."""
    return _wrap_paint(paint)


def _guard_item_paint(paint):
    """行の成功で記録を消さない。 / Log each item paint failure once per view, across rows and repaints."""
    def view(delegate, painter, option, index):
        return option.widget or delegate

    return _wrap_paint(paint, item_view=view)


def _wrap_paint(paint, item_view=None):
    failed = "_paint_failed_" + paint.__qualname__

    @functools.wraps(paint)
    def draw(self, *args, **kwargs):
        try:
            result = paint(self, *args, **kwargs)
        except Exception as exc:
            errors = _capture_errors.get()
            if errors is not None:
                # Qt が借りた描画器を片付けてから返す。 / Let Qt release its painters first.
                if not errors:
                    errors.append(exc)
                return None
            view = self if item_view is None else item_view(self, *args, **kwargs)
            marks = getattr(view, failed, None)
            if marks is None:
                marks = set()
                setattr(view, failed, marks)
            mark = type(exc), str(exc)
            fresh = mark not in marks
            marks.add(mark)
            reporter = _reporter.get()
            if reporter is not None:
                reporter(*sys.exc_info(), report=fresh)
            elif fresh:
                sys.excepthook(*sys.exc_info())
            return None
        if item_view is None and hasattr(self, failed):
            delattr(self, failed)
        return result

    return draw
