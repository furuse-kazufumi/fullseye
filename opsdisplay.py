# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Typed ledger for what a person sees on the screen."""
from __future__ import annotations

import fullseye_view

_CATALOG = {
    "window": [
        ("show_image", ["image2d"], "image2d"),
    ],
}


def _build():
    result = {}
    for category, entries in _CATALOG.items():
        for name, inputs, output in entries:
            fn = getattr(fullseye_view, name, None)
            doc = fn.__doc__.strip().splitlines()[0] if fn is not None and fn.__doc__ else ""
            result[name] = {"category": category, "module": "fullseye_view", "in": inputs, "out": output, "func": fn, "doc": doc}
    return result


OPSDISPLAY = _build()


def call(name, *args, **kwargs):
    return OPSDISPLAY[name]["func"](*args, **kwargs)


def list_ops(category=None):
    return [name for name, info in OPSDISPLAY.items() if category is None or info["category"] == category]


def categories():
    return list(_CATALOG)


def get(name):
    return OPSDISPLAY[name]["func"]


def info(name):
    return OPSDISPLAY[name]


def missing():
    return [name for name, info in OPSDISPLAY.items() if info["func"] is None]
