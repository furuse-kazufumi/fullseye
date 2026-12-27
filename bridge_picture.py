# -*- coding: utf-8 -*-
"""bridge_picture — one door for pictures that come from, or go to, other tools (OpenCV, Pillow, PyTorch, a camera).

Inside Fullseye a picture is ``(H, W)`` or ``(H, W, 3)``, red-green-blue, float64, 0 = black, 1 = white, row 0 on top.
Other tools keep other promises, and an array does not say which: OpenCV has blue first, a 12-bit camera has its white at
4095 in a 16-bit number, PyTorch has the colours on the first axis. So these two functions ask, and refuse to guess.

* :func:`picture_from` — a picture of another tool, as Fullseye has it.
* :func:`picture_to` — a picture of Fullseye, as another tool has it.
"""
from __future__ import annotations

from typing import Any, Optional

import numpy as np

__all__ = ["picture_from", "picture_to"]

_COLORS = {"gray": 1, "rgb": 3, "bgr": 3, "rgba": 4, "bgra": 4}
#: Pillow modes that say everything by themselves: (colors, white).
_PIL_MODES = {"1": ("gray", 1), "L": ("gray", 255), "RGB": ("rgb", 255), "RGBA": ("rgba", 255), "I;16": ("gray", 65535),
              "I;16L": ("gray", 65535), "I;16B": ("gray", 65535), "I;16N": ("gray", 65535)}     # the same numbers, the order of the bytes said


def _from_pillow(op, im, colors, top):
    turned = im.getexif().get(274, 1)
    if turned not in (0, 1):
        raise ValueError("%s: the file says that this picture has to be turned before it is looked at (EXIF orientation %s). "
                         "Pass PIL.ImageOps.exif_transpose(picture), or drop the EXIF data to keep the stored rows" % (op, turned))
    if im.mode == "P":
        im = im.convert("RGBA" if "transparency" in im.info else "RGB")
    if im.mode not in _PIL_MODES:
        raise ValueError("%s: a Pillow picture of mode %r has no fixed meaning here; convert it first, "
                         "e.g. picture.convert('RGB')" % (op, im.mode))
    own_colors, own_top = _PIL_MODES[im.mode]
    if colors not in (None, own_colors):
        raise ValueError("%s: the Pillow picture has mode %r, that is colors=%r, not %r" % (op, im.mode, own_colors, colors))
    return np.asarray(im), own_colors, own_top if top is None else top


def picture_from(picture: Any, *, colors: Optional[str] = None, top: Optional[float] = None, axes: str = "HWC",
                 alpha: str = "error") -> np.ndarray:
    """Take over a picture of another tool: colours to red-green-blue, values to 0..1, colours on the last axis.

    Parameters
    ----------
    picture : array or PIL.Image.Image
        ``(H, W)``, ``(H, W, C)`` or, with ``axes="CHW"``, ``(C, H, W)``. A PyTorch tensor works when it is on the CPU.
    colors : {"gray", "rgb", "bgr", "rgba", "bgra"}, optional
        Order of the colours. Has to be said for an array with colours: OpenCV (``cv2.imread``) is ``"bgr"``; scikit-image,
        imageio, Matplotlib and PyTorch are ``"rgb"``. A Pillow picture says it by itself.
    top : float, optional
        The value of white. 255 is taken for 8-bit and 1 for floating numbers. It has to be said for 16 bits: 65535 for a PNG or
        TIFF that uses the full range, 4095 for a 12-bit camera, 1023 for 10 bits.
    axes : {"HWC", "CHW"}
        Where the colours are; ``"CHW"`` for PyTorch.
    alpha : {"error", "drop"}
        What to do with a transparency that is really used. An opaque one is left out, as nothing is lost.

    Returns
    -------
    ndarray
        float64, ``(H, W)`` for grey, ``(H, W, 3)`` red-green-blue otherwise, 0 to 1. A new array; the input is not changed.

    Raises
    ------
    ValueError
        When something has to be said, and when the values do not fit what was said (above ``top``, below 0, not finite).

    Examples
    --------
    >>> import numpy as np
    >>> blue_first = np.zeros((2, 2, 3), np.uint8); blue_first[..., 0] = 255      # blue, as cv2.imread gives it
    >>> picture_from(blue_first, colors="bgr")[0, 0].tolist()
    [0.0, 0.0, 1.0]
    """
    op = "picture_from"
    if colors is not None and colors not in _COLORS:
        raise ValueError("%s: colors must be one of %s, got %r" % (op, ", ".join(_COLORS), colors))
    if axes not in ("HWC", "CHW") or alpha not in ("error", "drop"):
        raise ValueError("%s: axes must be 'HWC' or 'CHW' and alpha 'error' or 'drop', got %r and %r" % (op, axes, alpha))
    if hasattr(picture, "getexif") and hasattr(picture, "mode"):                     # Pillow, without importing it
        if axes != "HWC":
            raise ValueError("%s: a Pillow picture has no axes to choose; leave axes out" % op)
        a, colors, top = _from_pillow(op, picture, colors, top)
    else:
        a = np.asarray(picture.detach() if hasattr(picture, "detach") else picture)
    if a.dtype.kind not in "buif" or a.ndim not in (2, 3) or a.size == 0:
        raise ValueError("%s: a picture is (H, W) or (H, W, C) of numbers, got %s of shape %s" % (op, a.dtype, a.shape))
    if a.ndim == 3 and axes == "CHW":
        a = np.moveaxis(a, 0, -1)
    if a.ndim == 3 and a.shape[2] == 1:
        a = a[..., 0]
    have = 1 if a.ndim == 2 else a.shape[2]
    if have not in (1, 3, 4):
        hint = "; the first axis looks like the colours: axes='CHW'" if axes == "HWC" and a.shape[0] in (1, 3, 4) else ""
        raise ValueError("%s: 1, 3 or 4 colours expected on the %s axis, got %d%s"
                         % (op, "last" if axes == "HWC" else "first", have, hint))
    if colors is None:
        if have > 1:
            raise ValueError("%s: an array does not say in which order its colours are. Say colors='bgr' (OpenCV) or 'rgb' "
                             "(scikit-image, imageio, Matplotlib, PyTorch)%s" % (op, ", with 'a' at the end" if have == 4 else ""))
        colors = "gray"
    if _COLORS[colors] != have:
        raise ValueError("%s: colors=%r needs %d values per pixel, the picture has %d" % (op, colors, _COLORS[colors], have))
    if top is None:
        if a.dtype.kind in "ui" and a.dtype != np.uint8:
            raise ValueError("%s: the white of %s numbers is not known. Say top=65535 (the full 16 bits), 4095 (a 12-bit camera) "
                             "or 1023 (10 bits); the largest value here is %s" % (op, a.dtype, a.max()))
        top = 255 if a.dtype == np.uint8 else 1
    if not np.isfinite(top) or top <= 0:
        raise ValueError("%s: top must be a number above 0, got %r" % (op, top))
    low, high = a.min(), a.max()
    if not (np.isfinite(low) and np.isfinite(high)):
        raise ValueError("%s: the picture has values that are not finite" % op)
    if low < 0 or high > top:
        raise ValueError("%s: the values go from %g to %g, outside 0..%g. Say the value of white with top=, e.g. top=255"
                         % (op, low, high, top))
    if have == 4:
        if alpha == "error" and (a[..., 3] != top).any():
            raise ValueError("%s: %d pixels are transparent, which would be lost. Put the picture on a background first, or say "
                             "alpha='drop'" % (op, int((a[..., 3] != top).sum())))
        a = a[..., :3]
    if colors.startswith("bgr"):
        a = a[..., ::-1]
    return np.ascontiguousarray(a.astype(np.float64) / top)


def picture_to(image: Any, *, colors: str, top: float = 255, axes: str = "HWC", clip: bool = False, pillow: bool = False) -> Any:
    """Hand a picture over to another tool, in the order of colours, the range and the type that it expects.

    Parameters
    ----------
    image : array
        ``(H, W)`` or ``(H, W, 3)`` red-green-blue, 0 to 1, or a mask.
    colors : {"gray", "rgb", "bgr"}
        ``"bgr"`` for OpenCV (``cv2.imshow``, ``cv2.imwrite``), ``"rgb"`` for the others. Grey is repeated for a tool that
        wants colours; colours are not made grey here, as there are several ways to do it.
    top : float
        The value of white: 255 gives uint8, up to 65535 (4095, 65535) uint16, 1 float32.
    axes : {"HWC", "CHW"}
        ``"CHW"`` for PyTorch.
    clip : bool
        Values outside 0..1 are refused; with ``clip=True`` they are cut off.
    pillow : bool
        Return a ``PIL.Image.Image``. Needs ``top=255`` and ``"gray"`` or ``"rgb"``.

    Returns
    -------
    ndarray or PIL.Image.Image
        A new array in one piece of memory, as OpenCV needs it to draw into. Rounded to the nearest number; a picture that came
        in with 8 or 16 bits goes out with exactly the same values.

    Examples
    --------
    >>> import numpy as np
    >>> red = np.zeros((2, 2, 3)); red[..., 0] = 1.0
    >>> out = picture_to(red, colors="bgr"); out[0, 0].tolist(), out.dtype.name
    ([0, 0, 255], 'uint8')
    """
    op = "picture_to"
    if colors not in ("gray", "rgb", "bgr") or axes not in ("HWC", "CHW"):
        raise ValueError("%s: colors must be 'gray', 'rgb' or 'bgr' and axes 'HWC' or 'CHW', got %r and %r" % (op, colors, axes))
    if not (top == 1 or (float(top).is_integer() and 1 < top <= 65535)):
        raise ValueError("%s: top must be 1 or a whole number up to 65535, got %r" % (op, top))
    if pillow and (top != 255 or colors == "bgr" or axes != "HWC"):
        raise ValueError("%s: a Pillow picture is top=255, colors 'gray' or 'rgb', axes 'HWC'" % op)
    a = np.asarray(image)
    if a.dtype.kind not in "bf" and not (a.dtype.kind in "ui" and a.size and a.max() <= 1):
        raise ValueError("%s: a picture of Fullseye has values from 0 to 1, this one is %s; bring it in with picture_from first"
                         % (op, a.dtype))
    if a.ndim not in (2, 3) or a.size == 0 or (a.ndim == 3 and a.shape[2] != 3):
        raise ValueError("%s: image must be (H, W) or (H, W, 3), got %s" % (op, a.shape))
    a = a.astype(np.float64)
    low, high = a.min(), a.max()
    if not (np.isfinite(low) and np.isfinite(high)):
        raise ValueError("%s: the picture has values that are not finite" % op)
    if low < 0 or high > 1:
        if not clip:
            raise ValueError("%s: the values go from %g to %g, outside 0..1. Scale them, or cut them off with clip=True" % (op, low, high))
        a = np.clip(a, 0, 1)
    if colors == "gray" and a.ndim == 3:
        raise ValueError("%s: the picture has colours; make it grey first with the operation you want" % op)
    if colors != "gray" and a.ndim == 2:
        a = np.repeat(a[..., None], 3, axis=2)
    if colors == "bgr":
        a = a[..., ::-1]
    if axes == "CHW":
        a = np.moveaxis(a, -1, 0) if a.ndim == 3 else a[None]
    a = a.astype(np.float32) if top == 1 else np.rint(a * top).astype(np.uint8 if top <= 255 else np.uint16)
    a = np.ascontiguousarray(a)
    if pillow:
        try:
            from PIL import Image
        except ImportError as exc:
            raise ImportError("picture_to(pillow=True) needs Pillow: pip install Pillow") from exc
        return Image.fromarray(a)
    return a
