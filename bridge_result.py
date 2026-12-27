# -*- coding: utf-8 -*-
"""bridge_result — the result of one inspection in one form (JSON), for files, databases, MQTT, OPC UA.

One part, one result: what was inspected and when, with which device, pictures and pipeline; every measured value with its unit, limits and
verdict; the verdict of the part; the reasons where there is none. There are three verdicts:

* ``"OK"`` — every item with limits was measured and is inside.
* ``"NG"`` — everything was measured, and at least one item is outside.
* ``"unknown"`` — something could not be measured or decided. It is never a good part. ``reasons`` says what happened.

The items are judged by :func:`fullseye.judge.judge` and by nothing else, so a result and a signal to the PLC (``signal_verdict``) cannot differ:
``ok`` is ``OK``, ``ng`` is ``NG``, ``error`` and ``timeout`` are ``unknown``. ``signal_verdict(io, result["verdict"])`` with ``unknown`` sets all lines
low and raises ``ValueError``; no line high is not a good part.

Give a serial number or an order number as a text, not as a number: Fullseye compares whole numbers of any length exactly, but many programs that
read JSON keep only about 16 digits.

* :func:`result_make`, :func:`result_check` — make one, check one that came from outside.
* :func:`result_text`, :func:`result_read` — to and from JSON.
* :func:`result_table` — many results as a table, for Excel (:func:`table_save`).
* :func:`result_schema` — the form as a JSON Schema (draft 2020-12), for the program at the other end.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import math
import os
import re
import unicodedata
import uuid
from typing import Any, Mapping, Optional

import numpy as np

__all__ = ["result_make", "result_check", "result_text", "result_read", "result_table", "result_schema", "RESULT_FORMAT", "RESULT_VERSION"]

RESULT_FORMAT, RESULT_VERSION = "fullseye.inspection-result", "1.0"
_VERDICTS = {"ok": "OK", "ng": "NG", "error": "unknown", "timeout": "unknown"}
_KEYS = {"format", "format_version", "id", "part", "time", "device", "images", "items", "verdict", "reasons", "pipeline", "software", "notes"}
_LIMITS = {"min", "max", "nominal", "tol", "eq", "in"}
_SHA = re.compile(r"[0-9a-f]{64}\Z")


def _shows(c):
    return c.isprintable() or unicodedata.category(c) == "Zs"                     # the wide space of Japanese is a letter like any other


def _free(op, what, v):
    """A reason or a remark, often the text of an error: line breaks and tabs become spaces, so that no result is lost for them."""
    if isinstance(v, BaseException):
        v = "%s: %s" % (type(v).__name__, v)
    if not isinstance(v, str):
        raise ValueError("%s: %s must be a text, got %r" % (op, what, v))
    return " ".join("".join(c if _shows(c) else " " for c in v).split()) or "no reason given"


def _text(op, what, v, empty=False):
    if v is None and empty:
        return None
    if not isinstance(v, str) or not v.strip() or not all(map(_shows, v)):
        raise ValueError("%s: %s must be a text, got %r" % (op, what, v))
    return v


def _plain(op, what, v):
    """A value that JSON holds: numbers of numpy become plain, NaN and infinity become None."""
    if v is np.ma.masked or type(v).__name__ in ("NAType", "NaTType"):                 # a gap of numpy.ma or pandas; item() would make 0 of the first
        return None
    if isinstance(v, np.generic) or (isinstance(v, np.ndarray) and v.ndim == 0):
        v = v.item()
    if isinstance(v, str) and any("\ud800" <= c <= "\udfff" for c in v):
        raise ValueError("%s: %s has a character that cannot be written (half of a pair)" % (op, what))
    if v is None or isinstance(v, (bool, str)):
        return v
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    raise ValueError("%s: %s must be a number, a text or yes/no, got %s" % (op, what, type(v).__name__))


def _json(op, what, v, depth=0):
    if depth > 20:
        raise ValueError("%s: %s is nested too deeply" % (op, what))
    if isinstance(v, Mapping):
        return {_text(op, what + ": a name", k): _json(op, "%s.%s" % (what, k), x, depth + 1) for k, x in v.items()}
    if isinstance(v, (list, tuple)) or (isinstance(v, np.ndarray) and v.ndim):
        return [_json(op, what, x, depth + 1) for x in v]
    out = _plain(op, what, v)
    if out is None and v is not None:
        raise ValueError("%s: %s is not finite" % (op, what))
    return out


def _moment(op, what, t):
    if isinstance(t, str):
        try:
            t = _dt.datetime.fromisoformat(t)
        except ValueError:
            raise ValueError("%s: %s must be a time such as 2026-12-27T14:03:05+09:00, got %r" % (op, what, t)) from None
    if not isinstance(t, _dt.datetime) or t.utcoffset() is None:
        raise ValueError("%s: %s needs a time with its zone, e.g. datetime.now(timezone.utc), got %r" % (op, what, t))
    return t


def _image(op, v):
    if isinstance(v, Mapping):
        name, sha = v.get("name"), v.get("sha256")
        if set(v) != {"name", "sha256"} or not isinstance(sha, str) or not _SHA.match(sha):
            raise ValueError("%s: a picture is a path, or {'name', 'sha256'} with 64 hexadecimal digits, got %r" % (op, v))
        return {"name": _text(op, "name of a picture", name), "sha256": sha}
    path, h = os.fspath(v), hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return {"name": os.path.basename(path), "sha256": h.hexdigest()}


def _settings_sha(settings):
    return hashlib.sha256(json.dumps(settings, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
                          .encode("utf-8")).hexdigest()


def _judged(items, refused):
    """Verdict of each item and of the part, both from ``judge``."""
    from fullseye.judge import judge
    limits = {i["name"]: i["limits"] for i in items if i["limits"]}
    values = {i["name"]: float("nan") if i["value"] is None else i["value"] for i in items if i["limits"]}
    each = {}
    for name in limits:
        v = judge({name: values[name]}, {name: limits[name]})
        each[name] = (_VERDICTS[v.status], v.detail.split(": ", 1)[-1])
    if refused:
        return each, "unknown"
    return each, _VERDICTS[judge(values, limits).status] if limits else "unknown"


def result_make(values: Mapping[str, Any], limits: Mapping[str, Mapping[str, Any]], units: Mapping[str, str], *, part: str, device: str,
                pipeline: str, pipeline_version: str, settings: Optional[Mapping[str, Any]] = None, images: Any = (), lot: Optional[str] = None,
                serial: Optional[str] = None, reasons: Optional[Mapping[str, str]] = None, refused: Any = None, started: Any = None,
                finished: Any = None, notes: Any = ()) -> dict:
    """The result of the inspection of one part: values, units, limits, verdicts, and where they came from.

    Parameters
    ----------
    values : dict
        ``{item: value}``: numbers, texts, yes/no. ``nan`` or ``None`` = could not be measured.
    limits : dict
        ``{item: rule}`` as for ``judge``: ``{"min", "max"}``, ``{"nominal", "tol"}``, ``{"eq"}``, ``{"in"}``. Limits belong to the item. An item
        without a rule is reported, and not judged. An item with a rule and without a value makes the result ``unknown``.
    units : dict
        ``{item: unit}`` for every number, for example ``"mm"``; ``"1"`` for a ratio or a count. Not guessed.
    part : str
        Number of the part (type). ``lot`` and ``serial`` are its lot and the single piece, when known.
    device : str
        Name of the station or camera.
    pipeline, pipeline_version : str
        What was run, and its version.
    settings : dict, optional
        The settings of the pipeline. They are sent along: leave out passwords and paths.
    images : list, optional
        Paths (name and SHA-256 are kept, the folder is not), or ``{"name", "sha256"}``.
    reasons : dict, optional
        ``{item: why it has no value}``, for example from ``missing`` of :func:`object_table`.
    refused : str or list, optional
        Why the whole inspection was refused (too dark, no part found), also an exception. The result is then ``unknown`` whatever the values, also
        with an empty text, True or a number but 0. None, False, 0 and an empty list mean: not refused.
    started, finished : datetime or str, optional
        With their time zone. ``finished`` is now by default.
    notes : list of str, optional
        Remarks that do not change the verdict.

    Returns
    -------
    dict
        The result, ready for :func:`result_text`, :func:`result_table` and the senders. ``id`` is new and unique; a receiver uses it to recognise a
        result that arrives twice.

    Examples
    --------
        >>> r = result_make({"width": 3.02, "holes": 4}, {"width": {"nominal": 3.0, "tol": 0.05}, "holes": {"eq": 4}},
        ...                 {"width": "mm", "holes": "1"}, part="A-100", device="station 1", pipeline="washer", pipeline_version="3")
        >>> r["verdict"], [i["verdict"] for i in r["items"]]
        ('OK', ['OK', 'OK'])
    """
    op = "result_make"
    if not isinstance(values, Mapping) or not isinstance(limits, Mapping) or not isinstance(units, Mapping):
        raise ValueError("%s: values, limits and units must be dicts {item: ...}" % op)
    if limits:
        from fullseye.judge import _validate_spec
        limits = _validate_spec(dict(limits))
    why = dict(reasons or {})
    names = list(limits) + [n for n in values if n not in limits]
    stray = [n for n in list(units) + list(why) if n not in names]
    if stray:
        raise ValueError("%s: %r has a unit or a reason, but neither a value nor limits" % (op, stray[0]))
    if isinstance(refused, np.ndarray):
        refused = refused.tolist()                                                    # an array without axes becomes its value
    refused = [v.item() if isinstance(v, np.generic) else v for v in (refused if isinstance(refused, (list, tuple)) else [refused])]
    refused = [_free(op, "refused", "" if isinstance(v, (bool, int, float)) else v) for v in refused   # yes, or a number but 0: no reason said
               if v is not None and not (isinstance(v, (bool, int, float)) and v == 0)]
    items = []
    for name in names:
        value, rule = _plain(op, "the value of %r" % name, values.get(name)), limits.get(name)
        rule = None if rule is None else {k: _json(op, "limits of %r" % name, v) for k, v in rule.items()}
        number = isinstance(value, (int, float)) and not isinstance(value, bool)
        if name not in units and (number or (rule and {"min", "max", "nominal"} & set(rule))):
            raise ValueError("%s: no unit for %r; say 'mm', '%%', ... or '1' for a count or a ratio" % (op, name))
        items.append({"name": _text(op, "the name of an item", name), "value": value,
                      "unit": _text(op, "the unit of %r" % name, units.get(name), True), "limits": rule, "verdict": None, "reason": None})
    each, verdict = _judged(items, refused)
    for i in items:
        if i["name"] in each:
            i["verdict"], text = each[i["name"]]
            i["reason"] = None if i["verdict"] == "OK" else text
        if i["value"] is None:
            i["reason"] = _free(op, "the reason for %r" % i["name"], why.get(i["name"], "not measured"))
        elif i["name"] in why:
            raise ValueError("%s: %r has a value and a reason why it has none" % (op, i["name"]))
    end = _dt.datetime.now(_dt.timezone.utc) if finished is None else _moment(op, "finished", finished)
    begin = None if started is None else _moment(op, "started", started)
    if begin is not None and begin > end:
        raise ValueError("%s: started is later than finished" % op)
    settings = _json(op, "settings", settings or {})
    from execution_record import _fullseye_version
    try:
        version = _fullseye_version()
    except Exception:                                              # noqa: BLE001 (a copy without its metadata still inspects)
        version = "unknown"
    why_not = list(refused)
    why_not += ["%s: %s" % (i["name"], i["reason"]) for i in items if i["verdict"] == "unknown"]
    if verdict == "unknown" and not why_not:
        why_not = ["no item has limits, so nothing was judged"]
    return {"format": RESULT_FORMAT, "format_version": RESULT_VERSION, "id": str(uuid.uuid4()),
            "part": {"number": _text(op, "part", part), "lot": _text(op, "lot", lot, True), "serial": _text(op, "serial", serial, True)},
            "time": {"started": begin and begin.isoformat(), "finished": end.isoformat()}, "device": _text(op, "device", device),
            "images": [_image(op, v) for v in images], "items": items, "verdict": verdict, "reasons": why_not,
            "pipeline": {"name": _text(op, "pipeline", pipeline), "version": _text(op, "pipeline_version", pipeline_version), "settings": settings,
                         "settings_sha256": _settings_sha(settings)},
            "software": {"name": "fullseye", "version": version}, "notes": [_free(op, "a note", v) for v in ([notes] if isinstance(notes, str) else notes)]}


def _delivery(op, d):
    """What :class:`ResultSender` adds, so that a reader knows an old result from the newest one."""
    whole = [isinstance(d[k], int) and not isinstance(d[k], bool) and d[k] >= low for k, low in (("sequence", 1), ("newer", 0))]
    if set(d) != {"sequence", "stored", "sent", "newer", "quality"} or not all(whole) or d["quality"] not in ("latest", "old") \
            or (d["quality"] == "latest") != (d["newer"] == 0 and d["sent"] is not None):
        raise ValueError("%s: 'delivery' is not one: %.300r" % (op, d))
    _moment(op, "delivery.stored", d["stored"])
    if d["sent"] is not None:
        _moment(op, "delivery.sent", d["sent"])


def result_check(result: Any) -> dict:
    """Check a result that came from outside: is everything there, and do the verdicts follow from the values and limits?

    Parameters
    ----------
    result : dict
        What :func:`result_make` or :func:`result_read` returned, or another program.

    Returns
    -------
    dict
        The same result. Raises ``ValueError`` when a part is missing or has the wrong kind, when the settings do not fit their SHA-256, and when a
        verdict is not the one that the values and limits give, or ``OK`` / ``NG`` although a reason says that nothing could be decided. A later version 1.x may have more keys at the top; they are kept.

    Examples
    --------
        >>> r = result_make({"w": 3.2}, {"w": {"max": 3.0}}, {"w": "mm"}, part="A", device="s", pipeline="p", pipeline_version="1")
        >>> r["verdict"] = "OK"
        >>> try: result_check(r)
        ... except ValueError as e: print(str(e)[:52])
        result_check: the verdict is 'OK', but the values an
    """
    op = "result_check"
    if not isinstance(result, Mapping) or result.get("format") != RESULT_FORMAT:
        raise ValueError("%s: this is not a %s" % (op, RESULT_FORMAT))
    v = re.fullmatch(r"(\d+)\.(\d+)", str(result.get("format_version")))
    if not v or v.group(1) != "1":
        raise ValueError("%s: version %r is not read; 1.x is" % (op, result.get("format_version")))
    lack, more = _KEYS - set(result), set(result) - _KEYS - {"delivery"}
    if lack or (more and v.group(2) == "0"):
        raise ValueError("%s: %s" % (op, "it lacks " + ", ".join(sorted(lack)) if lack else "unknown: " + ", ".join(sorted(map(str, more)))))
    try:
        uuid.UUID(result["id"])
        p, t, pipe = result["part"], result["time"], result["pipeline"]
        _text(op, "part.number", p["number"])
        for k in ("lot", "serial"):
            _text(op, "part." + k, p[k], True)
        end = _moment(op, "time.finished", t["finished"])
        if t["started"] is not None and _moment(op, "time.started", t["started"]) > end:
            raise ValueError("%s: started is later than finished" % op)
        for what, x in (("device", result["device"]), ("pipeline.name", pipe["name"]), ("pipeline.version", pipe["version"]),
                        ("software.name", result["software"]["name"]), ("software.version", result["software"]["version"])):
            _text(op, what, x)
        if _settings_sha(_json(op, "settings", pipe["settings"])) != pipe["settings_sha256"]:
            raise ValueError("%s: the settings of the pipeline are not those of settings_sha256" % op)
        for m in result["images"]:
            if not isinstance(m, Mapping):
                raise ValueError("%s: a picture is {'name', 'sha256'}, got %r" % (op, m))
            _image(op, m)
        for k in ("reasons", "notes"):
            if not isinstance(result[k], list) or not all(isinstance(x, str) for x in result[k]):
                raise ValueError("%s: %s must be a list of texts" % (op, k))
        items, seen = result["items"], set()
        for i in items:
            if set(i) != {"name", "value", "unit", "limits", "verdict", "reason"} or i["name"] in seen:
                raise ValueError("%s: the item %r is not complete, or comes twice" % (op, i.get("name")))
            seen.add(_text(op, "the name of an item", i["name"]))
            if isinstance(i["value"], float) and not math.isfinite(i["value"]) or not isinstance(i["value"], (int, float, str, type(None))):
                raise ValueError("%s: the value of %r is not one" % (op, i["name"]))
            _text(op, "the unit of %r" % i["name"], i["unit"], True)
            if i["unit"] is None and isinstance(i["value"], (int, float)) and not isinstance(i["value"], bool):
                raise ValueError("%s: %r is a number without a unit" % (op, i["name"]))
            if i["limits"] is not None and (not isinstance(i["limits"], Mapping) or not i["limits"]):
                raise ValueError("%s: the limits of %r are empty; without limits it is null" % (op, i["name"]))
            if i["value"] is None:
                _text(op, "the reason why %r has no value" % i["name"], i["reason"])
            elif i["verdict"] == "OK" and i["reason"] is not None:
                raise ValueError("%s: %r is 'OK', but has a reason why not: %.200r" % (op, i["name"], i["reason"]))
        each, verdict = _judged(items, False)
        for i in items:
            want = each.get(i["name"], (None,))[0]
            if i["verdict"] != want:
                raise ValueError("%s: the verdict of %r is %r, but its value and limits give %r" % (op, i["name"], i["verdict"], want))
        if result["verdict"] != verdict and result["verdict"] != "unknown":
            raise ValueError("%s: the verdict is %r, but the values and limits give %r" % (op, result["verdict"], verdict))
        if result["verdict"] == "unknown" and not result["reasons"]:
            raise ValueError("%s: the verdict is unknown, and no reason is given" % op)
        if result["verdict"] != "unknown" and result["reasons"]:
            raise ValueError("%s: the verdict is %r, but a reason says that it is unknown: %.200r" % (op, result["verdict"], result["reasons"][0]))
        if "delivery" in result:
            _delivery(op, result["delivery"])
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("%s: a part of the result is missing or of the wrong kind: %s %s" % (op, type(exc).__name__, exc)) from exc
    return dict(result)


def result_text(result: Any) -> str:
    """A result as JSON text, checked first; one line, UTF-8 characters kept, no NaN.

    Parameters
    ----------
    result : dict
        From :func:`result_make`.

    Returns
    -------
    str
        The text that the senders send. The same result gives the same text.

    Examples
    --------
        >>> r = result_make({}, {}, {}, part="A", device="s", pipeline="p", pipeline_version="1", refused="too dark")
        >>> result_read(result_text(r)) == r
        True
    """
    return json.dumps(result_check(result), ensure_ascii=False, allow_nan=False)


def result_read(text: Any) -> dict:
    """Read a result from JSON text and check it, see :func:`result_check`.

    Parameters
    ----------
    text : str or bytes
        One result, at most 2 MiB.

    Returns
    -------
    dict
        The result.

    Examples
    --------
        >>> r = result_make({"n": 4}, {"n": {"eq": 4}}, {"n": "1"}, part="A", device="s", pipeline="p", pipeline_version="1")
        >>> result_read(result_text(r))["verdict"]
        'OK'
    """
    from json_strict import loads_untrusted
    if not isinstance(text, (str, bytes)):
        raise ValueError("result_read: a text or bytes are needed, got %s" % type(text).__name__)
    return result_check(loads_untrusted(text))


def _float(v):
    try:
        return float(v)
    except OverflowError:
        return math.nan


def result_table(results: Any) -> dict:
    """Many results as one table, a row per measured item, for :func:`table_save` and :func:`select_rows`.

    Parameters
    ----------
    results : list of dict
        Results of :func:`result_make` or :func:`result_read`.

    Returns
    -------
    dict
        Columns ``id``, ``finished``, ``part``, ``lot``, ``serial``, ``device``, ``item``, ``value`` (``nan`` when it is not a number), ``text`` (a value that is not a
        number, and a whole number too long for the column ``value``), ``unit``, ``lower``, ``upper``, ``verdict``, ``part_verdict``, ``reason``. A result without items has one row with an empty ``item``, so no
        refused part gets lost.

    Examples
    --------
        >>> r = result_make({"w": 3.2}, {"w": {"max": 3.0}}, {"w": "mm"}, part="A", device="s", pipeline="p", pipeline_version="1")
        >>> t = result_table([r]); t["value"].tolist(), t["upper"].tolist(), t["part_verdict"].tolist()
        ([3.2], [3.0], ['NG'])
    """
    from fullseye.judge import nominal_limits
    names = ("id", "finished", "part", "lot", "serial", "device", "item", "value", "text", "unit", "lower", "upper", "verdict", "part_verdict", "reason")
    rows = []
    for r in [results] if isinstance(results, Mapping) else results:
        r = result_check(r)
        nothing = {"name": "", "value": None, "unit": None, "limits": None, "verdict": None, "reason": "; ".join(r["reasons"])}
        for i in r["items"] or [nothing]:
            v, rule = i["value"], i["limits"] or {}
            number = isinstance(v, (int, float)) and not isinstance(v, bool)
            long = isinstance(v, int) and number and _float(v) != v
            around = nominal_limits(rule["nominal"], rule["tol"]) if rule.get("nominal") is not None else (None, None)
            lower = [x for x in (rule.get("min"), around[0]) if x is not None]
            upper = [x for x in (rule.get("max"), around[1]) if x is not None]
            rows.append((r["id"], r["time"]["finished"], r["part"]["number"], r["part"]["lot"] or "", r["part"]["serial"] or "", r["device"], i["name"],
                         _float(v) if number else math.nan, "" if v is None or (number and not long) else str(v), i["unit"] or "",
                         _float(max(lower)) if lower else math.nan, _float(min(upper)) if upper else math.nan, i["verdict"] or "", r["verdict"], i["reason"] or ""))
    cols = {n: np.array([row[k] for row in rows], float if n in ("value", "lower", "upper") else str) for k, n in enumerate(names)}
    units = {n: "see unit" if n in ("value", "lower", "upper") else "-" for n in names}
    return {"n": len(rows), "columns": list(names), "units": units, "spacing": None, **cols, "missing": {}, "notes": []}


def result_schema() -> dict:
    """The form of a result as a JSON Schema (draft 2020-12), to check results in another language.

    Returns
    -------
    dict
        The schema. It checks the form; that the verdicts follow from the values is checked by :func:`result_check` only.

    Examples
    --------
    >>> result_schema()["properties"]["verdict"]["enum"]
    ['OK', 'NG', 'unknown']
    """
    text, maybe = {"type": "string", "minLength": 1}, {"type": ["string", "null"], "minLength": 1}
    time = {"type": "string", "format": "date-time"}

    def thing(props, need=None):
        return {"type": "object", "properties": props, "required": list(need or props), "additionalProperties": False}
    sha = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    num = {"type": "number"}
    limits = {"type": ["object", "null"], "minProperties": 1, "additionalProperties": False, "dependentRequired": {"nominal": ["tol"], "tol": ["nominal"]},
              "properties": {"min": num, "max": num, "nominal": num, "tol": {"type": "number", "minimum": 0}, "eq": {"type": ["number", "string", "boolean"]},
                             "in": {"type": "array", "items": {"type": ["number", "string", "boolean"]}}}}
    item = thing({"name": text, "value": {"type": ["number", "string", "boolean", "null"]}, "unit": maybe, "limits": limits,
                  "verdict": {"enum": ["OK", "NG", "unknown", None]}, "reason": maybe})
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Fullseye inspection result", "type": "object", "required": sorted(_KEYS),
            "properties": {
                "format": {"const": RESULT_FORMAT}, "format_version": {"type": "string", "pattern": "^1\\.[0-9]+$"}, "id": {"type": "string", "format": "uuid"},
                "part": thing({"number": text, "lot": maybe, "serial": maybe}), "time": thing({"started": {"anyOf": [time, {"type": "null"}]}, "finished": time}),
                "device": text, "images": {"type": "array", "items": thing({"name": text, "sha256": sha})}, "items": {"type": "array", "items": item},
                "verdict": {"enum": ["OK", "NG", "unknown"]}, "reasons": {"type": "array", "items": {"type": "string"}},
                "pipeline": thing({"name": text, "version": text, "settings": {"type": "object"}, "settings_sha256": sha}),
                "delivery": thing({"sequence": {"type": "integer", "minimum": 1}, "stored": time, "sent": {"anyOf": [time, {"type": "null"}]},
                                   "newer": {"type": "integer", "minimum": 0}, "quality": {"enum": ["latest", "old"]}}),
                "software": thing({"name": text, "version": text}), "notes": {"type": "array", "items": {"type": "string"}}},
            "if": {"properties": {"verdict": {"const": "unknown"}}}, "then": {"properties": {"reasons": {"minItems": 1}}}, "else": {"properties": {"reasons": {"maxItems": 0}}}}
