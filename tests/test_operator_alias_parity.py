# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""別名の入出力契約を比較する。 / Compare the input and output contracts of aliases."""
import copy
import itertools
import random
import re
import warnings

import numpy as np
import pytest

import fullseye as fs
from fullseye._name_upgrades import canonical, routes, source_name
from precision_union import PrecisionUnion


def pictures():
    y, x = np.indices((13, 19))
    rng = np.random.default_rng(68129)
    gray = ((3 * x + 5 * y) % 23) / 28 + rng.uniform(0, .12, x.shape)
    gray[3:10, 4:11] = .91
    gray[5:8, 6:9] = .08
    gray[1:4, 15:18] = .79
    RGB = np.dstack((gray, gray[:, ::-1] * .63, .9 - gray * .73))
    mask = np.zeros_like(gray)
    mask[2:11, 1:10] = 1
    mask[4:9, 3:8] = 0
    mask[1:4, 14:17] = 1
    mask[10:12, 15:18] = 1
    labels = (mask * np.where(x < 10, 2, 5)).astype(np.int32)
    nan = gray.copy()
    nan[1, 4] = np.nan
    infinite = gray.copy()
    infinite[2, 7] = np.inf
    gray_signed = gray * 2 - 1
    dtypes = {"bool": mask.astype(bool)}
    for dtype in (np.uint8, np.uint16, np.uint32, np.uint64, np.int8, np.int16, np.int32, np.int64):
        info = np.iinfo(dtype)
        dtypes[info.dtype.name] = ((gray if info.min == 0 else gray_signed) * (.99 * info.max)).astype(dtype)
    for dtype in (np.float16, np.float32, np.float64, np.complex64, np.complex128):
        dt = np.dtype(dtype)
        dtypes[dt.name] = (gray if dt.kind == "f" else gray + .13j * gray_signed).astype(dt)
    return {
        "gray": gray, "mask": mask, "labels": labels, "rgb": RGB, "rgba": np.dstack((RGB, .5 * gray)),
        "tiny": np.array([[.71]]), "tiny_zero": np.zeros((1, 1)), "row": gray[5:6].copy(),
        "column": gray[:, 6:7].copy(), "empty": gray[:0].copy(), "nan": nan,
        "all_nan": np.full((2, 3), np.nan), "inf": infinite, "signed": gray_signed,
        "longdouble": gray.astype(np.longdouble), "clongdouble": (gray + .13j * gray_signed).astype(np.clongdouble),
        "transpose": gray.T, "union_float": PrecisionUnion.from_array(gray),
        "union_u16": PrecisionUnion.from_array(dtypes["uint16"]),
        "uint16_be": dtypes["uint16"].astype(">u2"), "float32_be": gray.astype(">f4"),
        "xld": {"shape": gray.shape, "cs": [np.array([[1.25, 2.5], [1.5, 9.25], [7.5, 5.0]])]},
        **dtypes,
    }


def value_signature(value):
    kind = type(value).__module__ + "." + type(value).__qualname__
    if isinstance(value, (np.ndarray, np.generic)):
        if value.dtype.hasobject:
            return kind, value.dtype.str, value.shape, value_signature(value.tolist())
        bits = value.tobytes()
        if value.dtype.kind in "fc" and np.finfo(value.dtype).nmant == 63:
            # x87 のパディングは格納値ではない。 / x87 padding is outside the stored value.
            width = np.dtype(np.longdouble).itemsize
            components = np.frombuffer(bits, dtype=np.uint8).reshape(-1, width)
            bits = components[:, :10].tobytes()
        return kind, value.dtype.str, value.shape, bits
    if type(value) in (float, complex):
        return kind, np.asarray(value).tobytes()
    if type(value) in (list, tuple):
        return kind, tuple(map(value_signature, value))
    if isinstance(value, dict):
        return kind, tuple((value_signature(key), value_signature(item)) for key, item in value.items())
    if type(value) in (bool, int, str, bytes, type(None)):
        return kind, value
    if hasattr(value, "to_dense"):
        return kind, value_signature(value.to_dense())
    raise TypeError(f"No fingerprint for {kind}")



def _observe(image, name, a, b, policy, mode, allow_nonfinite):
    random.seed(56323)
    np.random.seed(79611)
    fs.clear_fallbacks(reset_warnings=True)
    # 共有本体の診断名も同じ演算子を指す。 / The shared implementation's label also names this operator.
    keep = canonical(name)
    labels = "|".join(map(re.escape, sorted({name, keep, source_name(keep)}, key=len, reverse=True)))

    def diagnostic(text):
        text = re.sub(r"(?<!\w)(?:" + labels + r")(?!\w)", "<operator>", str(text))
        return re.sub(r"(did you mean )(?:'[^']+'(?:, | or )?)+", r"\1<suggestions>", text)

    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            output = fs.apply(copy.deepcopy(image), name, a, b, on_error=policy,
                              device="cpu", fast=False, channel_mode=mode, allow_nonfinite=allow_nonfinite)
        except Exception as exc:  # noqa: BLE001 - 拒否の型と文面を比較する。 / Compare refusal type and text.
            result = type(exc), diagnostic(exc)
        else:
            result = None, value_signature(output)
        return result, [(warning.category, diagnostic(warning.message)) for warning in seen]


@pytest.mark.parametrize("old", [old for old, route in routes().items() if route.same_answer])
def test_same_answer_profiles(old, monkeypatch):
    # この試験の通知状態を他の試験に渡さない。 / Isolate this test's notice state.
    from fullseye import _name_upgrades

    monkeypatch.setattr(_name_upgrades, "_WARNED", set())
    route = routes()[old]
    inputs = pictures()
    assert len(inputs) == 36
    corners = tuple(itertools.product((0., .5, 1.), repeat=2))
    for profile, image in inputs.items():
        levels = (0., .25, .5, .75, 1.) if profile in {"gray", "mask", "rgb"} else (0., .5, 1.)
        calls = [(a, b, "raise", None, False) for a, b in itertools.product(levels, repeat=2)]
        calls.extend((a, b, "fallback", None, False) for a, b in ((.23, .78), (1., 0.), (0., 1.)))
        if profile in {"rgb", "rgba"}:
            calls.extend((a, b, "raise", "split", False) for a, b in corners)
        if profile in {"nan", "all_nan", "inf"}:
            calls.extend((.23, .78, policy, None, True) for policy in ("raise", "fallback"))
        for a, b, policy, mode, allow_nonfinite in calls:
            left = _observe(image, old, a, b, policy, mode, allow_nonfinite)
            ka, kb = (b, a) if route.swap else (a, b)
            right = _observe(image, route.keep, ka, kb, policy, mode, allow_nonfinite)
            if left != right:
                pytest.fail(f"{old} -> {route.keep} differs for {profile}, a={a}, b={b}, {policy}, {mode}, "
                            f"allow_nonfinite={allow_nonfinite}")
