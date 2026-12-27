# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Ranges for the columns of the regions window from good and bad samples (the Mahalanobis-Taguchi method of ``mtmethod``). No Qt in here.

:func:`able` says whether it can be used, :class:`Job` computes beside the window and can be stopped, :func:`sample_counts` counts at any time what the
condition of the window does to the samples."""
import ctypes
import importlib.util
import math
import threading

import numpy as np

import fullseye_view_conditions as conditions

GOOD_AT_LEAST = 5                                                # mtmethod refuses fewer


def able():
    return importlib.util.find_spec("mtmethod") is not None


def groups(model):
    """Numbers of the regions marked good (to keep) and bad (to drop)."""
    return tuple([n for n, keep in model.samples.items() if keep is want] for want in (True, False))


def sample_counts(model):
    """``{"good", "bad": how many, "dropped", "missed": numbers}``: good samples that the condition drops, bad ones that it keeps, and
    ``unknown``: good ones outside of the ranges of the good samples; ``outside``: bad ones there, which are bad and
    not unknown. ``None`` without samples."""
    good, bad = groups(model)
    if not good and not bad:
        return None
    stays, inside = (dict(zip(model.numbers.tolist(), of.tolist())) for of in (model.passing, model.in_known))
    return {"good": len(good), "bad": len(bad), "dropped": [n for n in good if not stays[n] and inside[n]], "missed": [n for n in bad if stays[n]],
            "unknown": [n for n in good if not inside[n]], "outside": [n for n in bad if not inside[n]]}


def table_of(model):
    """The columns that say what kind of thing a region is, in the units of the window, under the names of ``object_table``."""
    out = {"label": model.numbers.copy()}
    for key in model.keys:
        item = conditions.ITEM_OF.get(key)
        if item and key not in conditions._PLACES and model.count:
            out[item] = np.array(model.value(key), float)
    return out


def _ours(where):
    """A condition in the names of the window."""
    if not where:
        return ""
    import selectcond
    return str(selectcond.condition(where).renamed(lambda name: conditions._COLUMN_OF.get(name, name)))


def _said(answer, model):
    """What the window shows of an answer of ``mt_optimize``."""
    where, known = _ours(answer["where"]), _ours(answer["where_known"])
    who = answer["suspects"] or {"label": [], "md_sq": []}
    far = sorted(zip(map(float, who["md_sq"]), map(int, who["label"])), reverse=True)      # the farthest first
    held = answer["compare"]["held_back"]
    box = held["box"] if held else None
    items = answer["items"]
    order = [] if items is None else [(conditions._COLUMN_OF.get(n, n), float(g)) for n, g in zip(items["item"], items["gain"]) if math.isfinite(g) and g > 0][:4]
    return {"where": where, "held": None if box is None else (len(box["dropped_good"]), len(box["missed_bad"])), "order": order, "advice": answer["advice"],
            "sure": bool(answer["ranges"].get("sure", True)) and held is not None, "known": known, "suspects": [n for _, n in far],
            "unknown": {k: [int(n) for n in answer["unknown"][k]] for k in ("good", "bad")},
            "notes": list(answer["notes"])}


class Stopped(BaseException):
    """Thrown into the thread of a job that is not wanted any more."""


class Job:
    """One calculation. ``done`` becomes true at its end; then ``answer`` or ``error`` is there. :meth:`stop` ends it, between two steps of Python."""

    def __init__(self, model, miss_cost=5.0):
        good, bad = groups(model)
        if len(good) < GOOD_AT_LEAST or not bad:
            raise ValueError("mark at least %d good regions and one bad one" % GOOD_AT_LEAST)
        self.model, self.samples, self.table = model, dict(model.samples), table_of(model)      # the numbers are copied: the window goes on
        self.good, self.bad, self.cost = good, bad, float(miss_cost)
        self.answer, self.error, self.stopped, self.done = None, "", False, False
        self.thread = threading.Thread(target=self._run, daemon=True, name="mt_optimize")
        self.thread.start()

    def _run(self):
        try:
            from mtmethod import mt_optimize
            answer = _said(mt_optimize(self.table, self.good, self.bad, miss_cost=self.cost), self.model)
            if not self.stopped:
                self.answer = answer
        except Stopped:
            pass
        except np.linalg.LinAlgError:
            self.error = "the features of these samples depend on each other exactly: mark more samples, with more differences between them"
        except Exception as exc:                                 # noqa: BLE001 - said in the window
            self.error = str(exc) or type(exc).__name__
        finally:
            self.done = True

    def stop(self):
        self.stopped = True
        if not self.done and self.thread.ident:
            ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(self.thread.ident), ctypes.py_object(Stopped))

    def fits(self, model):
        """Is the answer still about this table and these samples?"""
        return model is self.model and model.samples == self.samples
