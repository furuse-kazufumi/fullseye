"""灰色計測の公開オプション。 / Public choices for grey measurement pipelines."""

from contextlib import contextmanager
from contextvars import ContextVar
import weakref

import numpy as np

COLOUR = frozenset({"rgb1_to_gray", "rgb3_to_gray"})
SMOOTHING = frozenset({
    "gaussian", "cv_gaussian", "gauss_filter", "gauss_image", "smooth_image", "mean_image",
    "mean_box", "mean_box_wh", "binomial_filter", "median", "median_image",
    "median_rect", "median_separate",
})
MEASUREMENT = frozenset({"object_table", "gray_features", "area_center_gray"})
LEDGER = {
    "object_table": ("objtable", "labels2d", "table"),
    "gray_features": ("image_gray", "image", "table"),
    "area_center_gray": ("image_gray", "image", "table"),
    "blob_label": ("blob2d", "region", "labels2d"),
}
_DATA_OPTIONS = {
    "object_table": {"image", "features", "spacing", "only", "sort", "pattern"},
    "gray_features": {"region"},
    "area_center_gray": {"region"},
}
_METHODS = ("bt601", "bt709", "mean", "custom")
_CHOICES = {
    "method": {"kind": "text", "choices": list(_METHODS)},
    "weights": {"kind": "list[number]", "length": 3},
    "border": {"kind": "text"},
    "full_scale": {"kind": "number"},
    "check_connectivity": {"kind": "bool"},
    "connectivity": {"kind": "int", "choices": [4, 8], "default": 8},
}
_SAMPLE_FORMAT = ContextVar("grey_sample_format", default=None)
_FILE_SAMPLES = {}


def schema(op):
    """呼び出しとヘルプの共通定義。 / Shared definition for callers and help."""
    from backend_safe import _COUNT_OPS

    if op in COLOUR:
        names = ("method", "weights")
    elif op in SMOOTHING:
        names = ("border",)
    elif op in MEASUREMENT:
        names = ("full_scale",)
    elif op == "blob_label":
        names = ("connectivity", "check_connectivity")
    elif op in _COUNT_OPS:
        names = ("check_connectivity",)
    else:
        names = ()
    result = {name: {"name": name, "required": False, **_CHOICES[name]} for name in names}
    if "border" in result:
        from fullseye.conventions.border import CV_GAUSSIAN_MODES, smoothing_modes

        result["border"]["choices"] = list(CV_GAUSSIAN_MODES if op == "cv_gaussian" else smoothing_modes())
    return result


def validate(op, options):
    """値を検証し、各実装に渡す。 / Check and return the keyword options."""
    allowed = set(schema(op)) | _DATA_OPTIONS.get(op, set())
    if set(options) - allowed:
        raise ValueError(f"{op}: unknown named parameters {sorted(set(options) - allowed)}; allowed: {sorted(allowed)}")
    if "method" in options or "weights" in options:
        from imgio import _grey_weights

        _grey_weights(options.get("method"), options.get("weights"))
    if "border" in options:
        from fullseye.conventions.border import fs_border, validate_cv_gaussian_border

        if op == "cv_gaussian":
            validate_cv_gaussian_border(options["border"])
        else:
            fs_border(options["border"], "scipy")
    if "full_scale" in options:
        full_scale_value(options["full_scale"], op)
    if "check_connectivity" in options and not isinstance(options["check_connectivity"], (bool, np.bool_)):
        raise ValueError(f"{op}: check_connectivity must be a boolean")
    if "connectivity" in options:
        value = options["connectivity"]
        if not isinstance(value, (int, np.integer)) or value not in (4, 8):
            raise ValueError(f"{op}: connectivity must be 4 or 8")
    return dict(options)


def full_scale_value(value, op):
    """正の有限な上限。 / A positive finite sample ceiling."""
    if (isinstance(value, (bool, np.bool_))
            or not isinstance(value, (int, float, np.integer, np.floating))
            or not np.isfinite(value) or value <= 0):
        raise ValueError(f"{op}: full_scale must be a positive finite number")
    return value


def choice_record(op, b, options=None):
    """既定値も記録する。 / Record resolved choices, including defaults."""
    options = options or {}
    if op in COLOUR:
        from imgio import _grey_weights

        weights = options.get("weights")
        method = options.get("method") or ("custom" if weights is not None else "bt601")
        return {"method": method, "weights": list(_grey_weights(method, weights))}
    if op in SMOOTHING:
        from fullseye.conventions.border import border_from_knob

        default = border_from_knob(b) if op in {"gaussian", "mean_box", "median"} else "reflect"
        if op == "cv_gaussian":
            default = "mirror"
        return {"border": options.get("border", default)}
    if op == "blob_label":
        return {"connectivity": options.get("connectivity", 8),
                "check_connectivity": options.get("check_connectivity", False)}
    return {}


def sample_format(dtype, *, normalized):
    """格納型と白レベルを記録する。 / Describe the stored type and its white level."""
    dtype = np.dtype(dtype)
    info = np.iinfo(dtype) if dtype.kind in "iu" else None
    return {"dtype": dtype.name, "full_scale": int(info.max) if info else None,
            "black_level": int(info.min) if info else None, "normalized": normalized}


def remember_samples(image, info):
    """配列の型を保ったまま格納情報を関連付ける。 / Associate storage info with an unchanged ndarray."""
    if info:
        key = id(image)

        def forget(reference):
            if (entry := _FILE_SAMPLES.get(key)) is not None and entry[0] is reference:
                _FILE_SAMPLES.pop(key, None)

        _FILE_SAMPLES[key] = (weakref.ref(image, forget), dict(info))
    return image


def file_samples(image):
    """元の配列だけが格納情報を持つ。 / Only the associated array carries its storage info."""
    entry = _FILE_SAMPLES.get(id(image))
    return entry[1] if entry is not None and entry[0]() is image else None


@contextmanager
def sample_units(info):
    """計測中だけファイル単位を参照する。 / Make file sample units available during measurement."""
    token = _SAMPLE_FORMAT.set(info)
    try:
        yield
    finally:
        _SAMPLE_FORMAT.reset(token)


def rail(raw, full_scale, name):
    """画素単位の比較値、元の上限、指定の有無。 / Comparison level, stored ceiling and explicitness."""
    explicit = full_scale is not None
    if explicit:
        full_scale_value(full_scale, name)
    info = _SAMPLE_FORMAT.get()
    if info is None and _FILE_SAMPLES:
        info = file_samples(raw)
    if info and info["normalized"] and info["full_scale"] is not None:
        top, low = info["full_scale"], info["black_level"]
        stored = full_scale if explicit else top
        return (stored - low) / (top - low), stored, explicit
    if not explicit and (kind := raw.dtype.kind) in "iu":
        value_bits = raw.dtype.itemsize * 8 - (kind == "i")
        full_scale = (1 << value_bits) - 1
    return full_scale, full_scale, explicit
