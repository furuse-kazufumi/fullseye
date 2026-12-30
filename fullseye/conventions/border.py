"""境界語彙とライブラリの引数への写像。Border vocabulary and backend mappings."""

from typing import Literal

Border = Literal["reflect", "mirror", "nearest", "wrap", "constant",
                 "periodic", "background", "none", "n/a", "ignore", "unbounded"]
BORDER_MODES = frozenset(("reflect", "mirror", "nearest", "wrap", "constant",
                          "periodic", "background", "none", "n/a", "ignore", "unbounded"))
_PAD = {
    "numpy": {"reflect": "symmetric", "mirror": "reflect", "nearest": "edge",
              "wrap": "wrap", "constant": "constant"},
    "scipy": {"reflect": "reflect", "mirror": "mirror", "nearest": "nearest",
              "wrap": "wrap", "constant": "constant"},
    "torch": {"mirror": "reflect", "nearest": "replicate", "wrap": "circular",
              "constant": "constant"},
}
_CV2 = {"reflect": "BORDER_REFLECT", "mirror": "BORDER_REFLECT_101",
        "nearest": "BORDER_REPLICATE", "wrap": "BORDER_WRAP", "constant": "BORDER_CONSTANT"}
CV_GAUSSIAN_MODES = ("constant", "mirror", "nearest", "reflect")
_BACKENDS = {"np.pad": "numpy", "numpy.pad": "numpy", "scipy.ndimage": "scipy",
             "ndimage": "scipy", "opencv": "cv2", "torch.nn.functional": "torch"}


def smoothing_modes():
    """平滑化で使える境界名。 / Border names accepted by smoothing operators."""
    return tuple(sorted(_PAD["scipy"]))


def validate_cv_gaussian_border(mode):
    """OpenCV のガウシアンで使える境界名を検証する。 / Check OpenCV Gaussian border support."""
    if not isinstance(mode, str) or mode not in CV_GAUSSIAN_MODES:
        error = ValueError(
            f"cv_gaussian: unsupported border {mode!r}. Choose from {', '.join(CV_GAUSSIAN_MODES)}. "
            "For border='wrap', use gaussian."
        )
        error._fullseye_fail_closed = True
        raise error


def fs_border(mode: Border, lib: str, interpolating: bool = False) -> str | int:
    """境界を変換し、表せない組合せは断る。Translate a border or reject unsupported pairs.

    実数ランの語彙はそのまま渡す。Pass the real-run vocabulary through directly.
    """
    lib = _BACKENDS.get(lib, lib)
    if not isinstance(mode, str) or mode not in BORDER_MODES:
        raise ValueError(f"unknown border mode: {mode!r}; choose from {', '.join(_PAD.get(lib, _CV2))}")
    if lib == "realrun" and mode in ("ignore", "unbounded", "background"):
        return mode
    if lib == "scipy" and interpolating and mode in ("wrap", "constant"):
        return f"grid-{mode}"
    if lib == "cv2" and mode in _CV2:
        import cv2
        return getattr(cv2, _CV2[mode])
    try:
        return _PAD[lib][mode]
    except KeyError:
        raise ValueError(f"{lib!r} does not support border mode {mode!r}; "
                         f"choose from {', '.join(_PAD.get(lib, _CV2))}") from None


def border_from_knob(b) -> str:
    """既存のパイプラインと同じ境目を使う。Use the legacy pipeline's exact knob mapping."""
    from ops import _border
    return _border(b)
