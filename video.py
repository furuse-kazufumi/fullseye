"""video.py — read/write video & GIF clips as numpy frames (numpy-native, optional deps).

The temporal companion to :mod:`imgio`. Where ``imgio`` moves a single image in
and out, this turns a rendered *clip* — an onocollo physics video, an evis / hillco
pose capture, a stereo-pair sequence — into the frame arrays the :mod:`flow`,
:mod:`motion` and tracking stack consume, and writes annotated results back out.

Frames are float64 in ``[0, 1]``: grayscale ``(H, W)`` by default (what
:func:`flow.optical_flow_lk` expects) or RGB ``(H, W, 3)`` with ``gray=False``.

Reading goes through ``imageio`` (mp4 via the bundled ``imageio-ffmpeg`` plugin,
GIF natively); if ``imageio`` is unavailable an OpenCV (``cv2``) fallback covers
mp4 reading. Writing uses ``imageio`` for mp4 and drives Pillow directly for GIF
(so duplicate frames are not merged away — see :func:`write_video`). Both are
optional — a clear ``RuntimeError`` is raised if neither is importable, so the
numpy-only core of the library never hard-depends on a video backend.

    import fullseye as fs
    frames = fs.read_frames("clip.mp4", max_frames=60, step=2)   # (T, H, W) gray [0,1]
    for a, b in fs.frame_pairs(frames):
        u, v = fs.optical_flow_lk(a, b)
"""
from __future__ import annotations

import os
import threading
import warnings

import numpy as np

__all__ = [
    "read_frames", "iter_frames", "frame_pairs", "write_video", "probe",
]

# Container extensions handled by the ffmpeg/video path (everything else that is
# writable — .gif — goes through the Pillow animation path).
_VIDEO_EXTS = (".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm")

# Rec. 601 luma weights — the same gray convention imgio / the op registry use.
_LUMA = np.array([0.299, 0.587, 0.114], np.float64)


def _imageio():
    try:
        import imageio.v2 as imageio  # stable get_reader/mimsave API
        return imageio
    except Exception:
        try:
            import imageio  # very old installs
            return imageio
        except Exception:
            return None


def _cv2():
    try:
        import cv2
        return cv2
    except Exception:
        return None


def _to01(a: np.ndarray) -> np.ndarray:
    """Scale a raw decoded frame to float64 ``[0, 1]`` honestly by dtype.

    Unsigned-integer frames divide by their dtype max (uint8 → /255, uint16 →
    /65535). Signed-integer frames divide by the max and then clip (a negative
    sample maps to 0). Float frames are assumed already scaled and are clipped.
    """
    a = np.asarray(a)
    if np.issubdtype(a.dtype, np.integer):
        return np.clip(a.astype(np.float64) / float(np.iinfo(a.dtype).max), 0.0, 1.0)
    return np.clip(a.astype(np.float64), 0.0, 1.0)


_GRAY_BACKENDS = ("auto", "cv2", "numpy", "integer", "float_direct")


def _gray_u8(a: np.ndarray, backend: str) -> np.ndarray:
    """RGB integer frame → gray in the **same integer dtype** (Rec. 601 weights).

    ``cv2.cvtColor`` (fixed-point, IPP; 0.4 ms for 1080p) when available and
    allowed, else integer numpy arithmetic ``(299R + 587G + 114B + 500) // 1000``.
    The two can differ by 1 LSB in rounding; both are the same luma convention
    :func:`_coerce` applies to float frames.
    """
    if backend not in _GRAY_BACKENDS:
        raise ValueError("gray_backend must be one of %r, got %r" % (_GRAY_BACKENDS, backend))
    if backend in ("auto", "cv2"):
        cv2 = _cv2()
        if cv2 is not None and a.dtype in (np.uint8, np.uint16):
            return cv2.cvtColor(np.ascontiguousarray(a), cv2.COLOR_RGB2GRAY)
        if backend == "cv2":
            raise RuntimeError("gray_backend='cv2' needs opencv-python and a uint8/uint16 frame")
    wide = a.astype(np.uint32) if a.dtype.itemsize <= 2 else a.astype(np.uint64)
    g = (299 * wide[:, :, 0] + 587 * wide[:, :, 1] + 114 * wide[:, :, 2] + 500) // 1000
    return g.astype(a.dtype)


def _coerce(frame, gray: bool, dtype: str = "float64", gray_backend: str = "auto") -> np.ndarray:
    """One decoded frame → the requested dtype; grayscale ``(H,W)`` or RGB ``(H,W,3)``.

    ``dtype="float64"`` (default) is the library contract ``[0, 1]``.
    ``dtype="uint8"`` / ``"uint16"`` pass an integer frame through **without
    conversion** (zero-copy for the gray→gray and RGB→RGB cases; measured
    18 → ~180 fps for 1080p, PERF_MEMORY_VIDEO_SURVEY §3.2) — a float frame
    asked for as integer is scaled and rounded, so the request is always
    honoured. Integer gray conversion uses :func:`_gray_u8`.
    """
    a = np.asarray(frame)
    if np.issubdtype(a.dtype, np.inexact) and not np.isfinite(a).all():
        raise ValueError("decoded frame contains NaN or infinity")
    if a.ndim == 3 and a.shape[2] == 4:          # RGBA → drop alpha
        a = a[:, :, :3]
    if dtype != "float64":
        if dtype not in ("uint8", "uint16"):
            raise ValueError("dtype must be 'float64', 'uint8' or 'uint16', got %r" % (dtype,))
        want = np.dtype(dtype)
        if a.dtype != want:
            if np.issubdtype(a.dtype, np.integer):
                a = np.round(_to01(a) * float(np.iinfo(want).max)).astype(want)
            else:
                a = np.round(np.clip(np.asarray(a, np.float64), 0.0, 1.0)
                             * float(np.iinfo(want).max)).astype(want)
        if gray:
            if a.ndim == 2:
                return a
            if a.ndim == 3 and a.shape[2] == 1:
                return a[:, :, 0]
            if a.ndim == 3 and a.shape[2] == 3:
                return _gray_u8(a, gray_backend)
            raise ValueError("unexpected frame shape %r" % (a.shape,))
        if a.ndim == 2:
            return np.repeat(a[:, :, None], 3, axis=2)
        if a.ndim == 3 and a.shape[2] == 1:
            return np.repeat(a, 3, axis=2)
        if a.ndim == 3 and a.shape[2] == 3:
            return a
        raise ValueError("unexpected frame shape %r" % (a.shape,))
    if (gray and gray_backend == "integer" and a.ndim == 3 and a.shape[2] == 3
            and np.issubdtype(a.dtype, np.integer)):
        return _to01(_gray_u8(a, "numpy"))
    if (gray and gray_backend == "float_direct" and a.ndim == 3
            and a.shape[2] == 3 and np.issubdtype(a.dtype, np.integer)):
        scale = float(np.iinfo(a.dtype).max)
        return (a[:, :, 0] * (_LUMA[0] / scale)
                + a[:, :, 1] * (_LUMA[1] / scale)
                + a[:, :, 2] * (_LUMA[2] / scale))
    a = _to01(a)
    if gray:
        if a.ndim == 2:
            return a
        if a.ndim == 3 and a.shape[2] == 1:
            return a[:, :, 0]
        if a.ndim == 3 and a.shape[2] == 3:
            return a @ _LUMA
        raise ValueError("unexpected frame shape %r" % (a.shape,))
    # colour requested
    if a.ndim == 2:
        return np.repeat(a[:, :, None], 3, axis=2)
    if a.ndim == 3 and a.shape[2] == 1:
        return np.repeat(a, 3, axis=2)
    if a.ndim == 3 and a.shape[2] == 3:
        return a
    raise ValueError("unexpected frame shape %r" % (a.shape,))


def _iter_cv2(path):
    """Fallback frame iterator via OpenCV (BGR uint8 → RGB). Callers check the
    file exists first, so an open failure here means undecodable, not missing."""
    cv2 = _cv2()
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError("could not decode %s (corrupt or unsupported format)" % path)
    try:
        while True:
            ok, bgr = cap.read()
            if not ok:
                break
            yield bgr[:, :, ::-1]                 # BGR → RGB
    finally:
        cap.release()


def iter_frames(path: str, gray: bool = True, step: int = 1, start: int = 0,
                max_frames=None, dtype: str = "float64", gray_backend: str = "auto"):
    """Yield frames from *path* one at a time (memory-friendly for long clips).

    Parameters
    ----------
    path       : mp4 / gif / any container the backend supports.
    gray       : grayscale ``(H, W)`` (default) or RGB ``(H, W, 3)``.
    step       : keep every *step*-th frame (``step=2`` halves the frame rate).
    start      : skip this many leading frames before the first kept frame.
    max_frames : stop after yielding this many kept frames (``None`` = all).
    dtype      : ``"float64"`` (default, ``[0, 1]`` contract) or ``"uint8"`` /
                 ``"uint16"`` to pass decoded integer frames through untouched
                 (the streaming path: :class:`videostream.VideoPipeline` keeps
                 its ring in that dtype and converts once at the first op).
    gray_backend : ``"auto"``, ``"cv2"`` or ``"numpy"`` select integer gray
                 conversion. ``"integer"`` quantizes before scaling;
                 ``"float_direct"`` is the memory-saving float64 choice and
                 differs from the default by at most 2.22e-16 on measured
                 uint8/uint16 probes.

    Frames are float64 in ``[0, 1]`` unless *dtype* says otherwise. Being a generator, errors surface when it is
    iterated (not at call): ``FileNotFoundError`` for a missing path, and
    ``RuntimeError`` if no video backend is available or the file cannot be
    decoded. Accepts a ``str`` or ``os.PathLike``.

    Resource note: the underlying reader is released when iteration finishes, the
    generator is ``.close()``-d, or it is garbage-collected. If you abandon it
    early (``break``) and need the file handle freed at once — relevant on Windows
    — call ``.close()`` on the generator, or use the eager :func:`read_frames`.
    """
    path = os.fspath(path)                      # accept str or pathlib.Path
    step = max(1, int(step))
    start = max(0, int(start))
    cap = None if max_frames is None else max(0, int(max_frames))
    if dtype not in ("float64", "uint8", "uint16"):
        raise ValueError("dtype must be 'float64', 'uint8' or 'uint16', got %r" % (dtype,))
    if gray_backend not in _GRAY_BACKENDS:
        raise ValueError("gray_backend must be one of %r, got %r" % (_GRAY_BACKENDS, gray_backend))
    if cap == 0:
        return
    # a truly-missing file is FileNotFoundError; a file that exists but fails to
    # decode surfaces the backend's real error (not a misleading "not found").
    if not os.path.exists(path):
        raise FileNotFoundError(path)

    # ★2026-10-24: imageio (Pillow) decodes a 16-bit RGB/RGBA PNG to uint8 and the
    #   uint16 request then stretched those 8 bits (off by up to 237/65535). A still
    #   PNG declaring > 8 bits goes through raster.read_raster (OpenCV, or refused).
    if path.lower().endswith(".png"):
        import raster
        bits = raster._declared_bits_per_sample(path)
        if bits is not None and bits > 8:
            yield from _iter_deep_png(path, bits, gray, start, step, cap, dtype, gray_backend)
            return

    imageio = _imageio()
    if imageio is not None:
        reader = None
        try:
            reader = imageio.get_reader(path)
        except FileNotFoundError:
            raise
        except Exception as e:
            if _cv2() is None:
                raise RuntimeError("could not open %s: %s" % (path, e))
            reader = None                       # unopenable by imageio -> try cv2 below
        if reader is not None:
            kept = 0
            ok = True
            try:
                for i, fr in enumerate(reader):
                    if i < start or (i - start) % step:
                        continue
                    yield _coerce(fr, gray, dtype, gray_backend)
                    kept += 1
                    if cap is not None and kept >= cap:
                        break
            except ValueError:
                raise
            except Exception:
                ok = False                      # decode failure part-way through
            finally:
                reader.close()
            if ok:
                return
            if kept > 0:
                # already yielded frames — cannot cleanly restart from a different
                # backend without duplicating them, so surface the decode error.
                raise RuntimeError("decode error after %d frame(s) in %s" % (kept, path))
            # imageio decoded nothing before failing -> fall through to the cv2 path

    if _cv2() is not None:
        kept = 0
        for i, fr in enumerate(_iter_cv2(path)):
            if i < start or (i - start) % step:
                continue
            yield _coerce(fr, gray, dtype, gray_backend)
            kept += 1
            if cap is not None and kept >= cap:
                break
        return

    raise RuntimeError(
        "read_frames needs imageio (with imageio-ffmpeg for mp4) or opencv-python")


def _iter_deep_png(path, bits, gray, start, step, cap, dtype, gray_backend):
    """The one frame of a PNG that declares > 8 bits per sample, depth kept.

    Refuses (``RuntimeError``) an animated PNG — the depth-keeping reader decodes
    only the first frame — and a still nobody can read without truncation.
    """
    import raster
    try:
        from PIL import Image
        with Image.open(path) as im:
            n = int(getattr(im, "n_frames", 1))
    except Exception:
        n = 1
    if n > 1:
        raise RuntimeError("%s: %d-bit animated PNG (%d frames) — no installed reader keeps "
                           "the depth of every frame; refusing rather than truncating to 8 bit"
                           % (path, bits, n))
    try:
        arr, _meta = raster.read_raster(path, keep_dtype=True)
    except ValueError as e:
        raise RuntimeError("%s: %d-bit PNG cannot be read without losing depth (%s)"
                           % (path, bits, e)) from None
    if start > 0 or cap == 0:
        return
    a = np.asarray(arr)
    if a.ndim == 3 and a.shape[2] == 2:                # gray + alpha -> gray
        a = a[:, :, 0]
    if not gray and a.ndim == 2:
        a = np.repeat(a[:, :, None], 3, axis=2)
    yield _coerce(a, gray, dtype, gray_backend)


def read_frames(path: str, gray: bool = True, step: int = 1, start: int = 0,
                max_frames=None, dtype: str = "float64", gray_backend: str = "auto",
                method: str = "exact") -> np.ndarray:
    """Read a clip into a single array: ``(T, H, W)`` gray or ``(T, H, W, 3)`` RGB.

    A thin eager wrapper over :func:`iter_frames` (same arguments, including
    ``dtype="uint8"`` for an integer clip that is 8× smaller than float64). Use
    :func:`iter_frames` instead when a clip will not fit comfortably in memory.
    Raises ``ValueError`` if the clip decodes to zero frames or the frames are
    not all the same shape.
    """
    if method not in ("exact", "preallocate"):
        raise ValueError("method must be 'exact' or 'preallocate'")
    iterator = iter_frames(path, gray=gray, step=step, start=start,
                           max_frames=max_frames, dtype=dtype, gray_backend=gray_backend)
    if method == "preallocate":
        count = _count_stored_frames(os.fspath(path))
        if count is not None:
            available = max(0, count - max(0, int(start)))
            expected = (available + max(1, int(step)) - 1) // max(1, int(step))
            if max_frames is not None:
                expected = min(expected, max(0, int(max_frames)))
            first = next(iterator, None)
            if first is None:
                raise ValueError("no frames read from %s" % path)
            out = np.empty((max(1, expected),) + first.shape, dtype=first.dtype)
            out[0] = first
            used = 1
            for frame in iterator:
                if frame.shape != first.shape:
                    raise ValueError("frames have differing shapes")
                if used == len(out):
                    out = np.resize(out, (max(used + 1, used * 2),) + first.shape)
                out[used] = frame
                used += 1
            return out[:used]
    frames = list(iterator)
    if not frames:
        raise ValueError("no frames read from %s" % path)
    shapes = {f.shape for f in frames}
    if len(shapes) != 1:
        raise ValueError("frames have differing shapes: %r" % (sorted(shapes),))
    return np.stack(frames, axis=0)


def frame_pairs(frames):
    """Yield consecutive ``(prev, nxt)`` frame pairs from a sequence/array.

    ``for a, b in frame_pairs(read_frames("clip.mp4")): flow(a, b)`` — the
    canonical two-frame loop the flow/motion functions consume.
    """
    seq = frames if hasattr(frames, "__len__") else list(frames)
    for i in range(len(seq) - 1):
        yield seq[i], seq[i + 1]


def _to_uint8_frame(f, *, report=None) -> np.ndarray:
    """A gray/RGB/RGBA frame → uint8 for encoding.

    受け付ける形は gray ``(H, W)``、単一チャネル ``(H, W, 1)``、RGB
    ``(H, W, 3)``、RGBA ``(H, W, 4)`` です。単一チャネルは gray に、RGBA は
    RGB に正規化します / Accepted shapes are gray ``(H, W)``, ``(H, W, 1)``
    (squeezed), RGB ``(H, W, 3)`` and RGBA ``(H, W, 4)`` (alpha dropped).

    uint8 passes through; any other integer dtype (uint16, int) is scaled by its
    dtype range (so a real 16-bit frame is not silently crushed to 0/1); a float
    frame is treated as already in ``[0, 1]`` and clipped.
    """
    a = np.asarray(f)
    if a.ndim == 3 and a.shape[-1] == 1:
        a = a[..., 0]
    if np.issubdtype(a.dtype, np.inexact) and not np.isfinite(a).all():
        raise ValueError("video frames must contain only finite values")
    if a.dtype == np.uint8:
        return a
    if report is not None and a.dtype.kind == "f" and a.size:
        from imgio import _save_tolerance

        tolerance = _save_tolerance(a.dtype)
        if a.min() < -tolerance or a.max() > 1 + tolerance:
            report()
    a01 = _to01(a) if np.issubdtype(a.dtype, np.integer) else np.clip(
        np.asarray(a, np.float64), 0.0, 1.0)
    return np.round(a01 * 255.0).astype(np.uint8)


# Pillow's GIF encoder is patched in-process for the duration of one save (see
# _write_gif_all_frames); serialise those saves so concurrent writers cannot see
# a half-installed patch.
_GIF_PATCH_LOCK = threading.Lock()


def gif_delay_ms(fps: float) -> int:
    """The GIF frame delay for *fps*, in ms: the nearest whole 1/100 s, at least one.

    GIF stores the delay in 1/100 s and Pillow cuts what does not fit, so 60 fps
    (16.7 ms) became 10 ms = 100 fps. Warns if the stored rate is more than 15 % off.
    """
    fps = float(fps)
    hundredths = max(1, int(np.ceil(100.0 / fps - 0.5)))        # a tie (8 fps) stays at the shorter
    if abs(100.0 / hundredths / fps - 1.0) > 0.15:
        warnings.warn("GIF cannot hold %g fps (its delays are whole 1/100 s); stored as %g fps"
                      % (fps, 100.0 / hundredths), UserWarning, stacklevel=3)
    return 10 * hundredths


def _write_gif_all_frames(path: str, seq, duration_ms: float, loop: int = 0) -> None:
    """Write an animated GIF that keeps **every** frame, duplicates included.

    Pillow's animated-GIF writer merges a frame that is pixel-identical to its
    predecessor into that predecessor (adding the delays together) — see
    ``PIL.GifImagePlugin._write_multiple_frames``: "This frame is identical to the
    previous frame". The merge keeps the *timing* but destroys the *frame count*,
    so a clip that holds a still for 18 frames comes back as one frame. There is
    no Pillow or imageio keyword that switches it off (``optimize=False``,
    ``subrectangles=False``, ``disposal=`` and the legacy ``GIF-PIL`` plugin were
    all measured to be inert or broken), so the merge is defeated at its source:
    ``_getbbox`` reports the changed region between consecutive frames, and an
    empty region is what triggers the merge. Reporting the *full frame* instead
    makes Pillow encode a normal full-frame image — everything else (palette
    normalisation, delta cropping for frames that do differ) is untouched.

    The patch is installed only around the one ``save()`` call and is always
    restored. If a future Pillow drops ``_getbbox`` the save still runs unpatched
    and :func:`write_video`'s read-back check turns the frame loss into an error
    instead of silent truncation.
    """
    from PIL import Image
    from PIL import GifImagePlugin

    ims = [Image.fromarray(a) for a in seq]
    original = getattr(GifImagePlugin, "_getbbox", None)

    def _full_frame_bbox(base_im, im_frame):
        delta, bbox = original(base_im, im_frame)
        if not bbox:                       # identical to the previous frame
            bbox = (0, 0) + im_frame.size  # encode it in full instead of merging
        return delta, bbox

    with _GIF_PATCH_LOCK:
        if original is not None:
            GifImagePlugin._getbbox = _full_frame_bbox
        try:
            ims[0].save(path, format="GIF", save_all=True, append_images=ims[1:],
                        duration=duration_ms, loop=int(loop))
        finally:
            if original is not None:
                GifImagePlugin._getbbox = original


def _count_stored_frames(path: str):
    """How many frames the file at *path* actually holds, or ``None`` if unknown.

    Deliberately cheap: it counts frames without converting pixels (Pillow's
    ``n_frames`` for GIF, the backend's own frame count for video, and only then
    a bare iteration of the reader)."""
    if not path.lower().endswith(_VIDEO_EXTS):
        try:
            from PIL import Image
            with Image.open(path) as im:
                return int(getattr(im, "n_frames", 1))
        except Exception:
            pass                                    # fall through to the backend
    imageio = _imageio()
    if imageio is None:
        return None
    try:
        reader = imageio.get_reader(path)
    except Exception:
        return None
    try:
        try:
            n = reader.count_frames()
            if isinstance(n, int) and n > 0:
                return n
        except Exception:
            pass
        return sum(1 for _ in reader)
    except Exception:
        return None
    finally:
        reader.close()


def write_video(path: str, frames, fps: float = 30.0, verify: bool = True) -> None:
    """Encode a sequence of frames to *path* (``.mp4`` or ``.gif``).

    *frames* is any iterable of gray ``(H, W)``, single-channel ``(H, W, 1)``, RGB
    ``(H, W, 3)`` or RGBA ``(H, W, 4)`` arrays, each
    float ``[0, 1]`` or already uint8. Every frame must have the same spatial
    ``(H, W)`` shape; a mismatch raises ``ValueError`` with the frame index and
    both shapes before that frame is encoded. GIF may mix gray and RGB frames
    of that spatial size (gray is expanded to RGB without losing pixels).
    GIF and mp4 both accept RGBA after dropping alpha. mp4 needs even width/height
    (H.264): odd
    dimensions are padded by one pixel (edge-replicated) after the spatial
    check. A mid-stream mp4 error may leave a partial file, as with other
    encoding errors.

    **Every frame is kept.** Pillow's GIF writer normally merges a frame that is
    pixel-identical to its predecessor into it, which silently collapses a held
    still — the leading/trailing "beats" of an exhibit animation — down to a
    single frame. That merging is disabled here (see
    :func:`_write_gif_all_frames`), so ``read_frames`` returns as many frames as
    were written, duplicates and all. The cost is a larger file: a repeated frame
    is stored again rather than folded into one longer delay. GIFs are written
    with ``loop=0`` (loop forever).

    A GIF holds the frame time in whole 1/100 s, so *fps* is stored as the nearest of
    100, 50, 33.3, 25, 20, ... fps (30 plays at 33.3, 60 at 50; a warning tells when
    the difference is above 15 %). mp4 keeps *fps*.

    With ``verify=True`` (the default) the file is read back and its frame count
    is compared against the number of frames written; a mismatch raises
    ``RuntimeError`` rather than being dropped silently. The comparison is
    **exact for both GIF and mp4** — the mp4 path (libx264 via imageio-ffmpeg,
    ``macro_block_size=1``) was measured to round-trip the frame count exactly for
    1–61 identical and varying frames at 10 and 30 fps, so no tolerance is
    allowed. ``RuntimeError`` is also raised if the file cannot be read back at
    all, since that leaves the guarantee unchecked. Pass ``verify=False`` to skip
    the read-back on very large clips where the extra decode is too expensive.

    Raises ``RuntimeError`` if imageio is unavailable and ``ValueError`` for an
    empty sequence.
    """
    from argcheck import argument_repr, check_path_order

    check_path_order("write_video", path, frames, "frames")
    if isinstance(fps, (bool, np.bool_)):
        raise ValueError("fps must be a finite positive number, got %s" % argument_repr(fps))
    try:
        fps = float(fps)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("fps must be a finite positive number, got %s" % argument_repr(fps)) from None
    if not np.isfinite(fps) or fps <= 0.0:
        raise ValueError("fps must be a finite positive number, got %s" % argument_repr(fps))
    path = os.fspath(path)
    imageio = _imageio()
    if imageio is None:
        raise RuntimeError("write_video needs imageio (with imageio-ffmpeg for mp4)")
    from imgio import _warn_image_save

    affected = 0
    def report():
        nonlocal affected
        affected += 1

    if path.lower().endswith(_VIDEO_EXTS):
        writer = imageio.get_writer(path, fps=fps, macro_block_size=1)
        n_written = 0
        expected_shape = None
        try:
            for frame in frames:
                a = _to_uint8_frame(frame, report=report)
                if expected_shape is None:
                    expected_shape = a.shape[:2]
                elif a.shape[:2] != expected_shape:
                    raise ValueError(
                        "write_video: frame %d is %r but frame 0 is %r; all frames "
                        "must share (H, W) (a video encoder cannot preserve ragged frames)"
                        % (n_written, a.shape[:2], expected_shape)
                    )
                ph = a.shape[0] % 2
                pw = a.shape[1] % 2
                if ph or pw:
                    pad = [(0, ph), (0, pw)] + ([(0, 0)] if a.ndim == 3 else [])
                    a = np.pad(a, pad, mode="edge")
                writer.append_data(a)
                n_written += 1
        finally:
            writer.close()
        if not n_written:
            raise ValueError("no frames to write")
    else:
        seq = [_to_uint8_frame(f, report=report) for f in frames]
        if not seq:
            raise ValueError("no frames to write")
        n_written = len(seq)
        # GIF: the per-frame delay is `duration` in MILLISECONDS. Passing
        # duration=1/fps (seconds) truncates to a 0 ms delay (fps inert); `fps=`
        # works but is deprecated in imageio 2.28+. Convert explicitly. Pillow is
        # driven directly (not via imageio.mimsave) so the duplicate-frame merge
        # can be switched off — imageio forwards no keyword that does it.
        duration_ms = gif_delay_ms(fps)
        try:
            _write_gif_all_frames(path, seq, duration_ms)
        except ImportError:                          # no Pillow: imageio's own path
            imageio.mimsave(path, seq, duration=duration_ms)

    if affected:
        _warn_image_save(path, f"write_video: clipped samples outside [0, 1] in {affected} of {n_written} frames. "
                         "Use np.clip(frames, 0, 1) first for display.")
    if not verify:
        return
    n_stored = _count_stored_frames(path)
    if n_stored is None:
        raise RuntimeError(
            "wrote %d frame(s) to %s but could not read the file back to verify the "
            "frame count (pass verify=False to skip this check)" % (n_written, path))
    if n_stored != n_written:
        raise RuntimeError(
            "frame count not preserved: wrote %d frame(s) to %s but the file holds "
            "%d" % (n_written, path, n_stored))


def probe(path: str) -> dict:
    """Best-effort clip metadata: ``{"fps", "size" (w, h), "nframes"}``.

    Values the container/plugin does not advertise are ``None`` — ``nframes`` is
    commonly ``None`` for mp4 (the backend will not count without decoding the
    whole stream). For GIF, ``fps`` is derived from the per-frame delay and
    ``size`` from the first frame. Never raises: an unreadable/absent path yields
    all-``None`` rather than an error. Accepts a ``str`` or ``os.PathLike``.
    """
    out = {"fps": None, "size": None, "nframes": None}
    imageio = _imageio()
    if imageio is None:
        return out
    try:
        reader = imageio.get_reader(os.fspath(path))
    except Exception:
        return out
    try:
        meta = reader.get_meta_data() or {}
        fps = meta.get("fps")
        if not fps and meta.get("duration"):        # GIF: per-frame delay in ms
            try:
                fps = 1000.0 / float(meta["duration"])
            except Exception:
                fps = None
        out["fps"] = float(fps) if fps else None
        size = meta.get("size")
        if not size:                                # GIF meta often lacks size
            try:
                fr = np.asarray(reader.get_data(0))
                size = (fr.shape[1], fr.shape[0])   # (width, height)
            except Exception:
                size = None
        out["size"] = (int(size[0]), int(size[1])) if size else None
        n = meta.get("nframes")
        if isinstance(n, (int, float)) and np.isfinite(n) and n > 0:
            out["nframes"] = int(n)
    except Exception:
        pass
    finally:
        reader.close()
    return out
