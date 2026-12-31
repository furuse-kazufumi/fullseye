"""Bit-depth-preserving raster I/O and metric depth import (numpy + backends).

The *import* side of the perception stack for images that carry more than 8 bits
per sample. The rest of the library (``imgio.py``, the operator suite) speaks
float64 in ``[0, 1]``; that is the right contract for display and for 8-bit
photographs, but it silently destroys the extra precision of the sensors a
physical-AI / inspection project actually feeds in:

  * a **16-bit PNG** (medical, microscopy, HDR intermediate) has 65 536 levels;
  * a **float32 / 16-bit / tiled / multi-sample TIFF** (scientific camera, GIS,
    a rendered radiance buffer) is not ``[0, 1]`` at all;
  * a **metric depth map** (RealSense / Kinect give integer millimetres in a
    16-bit PNG; a renderer gives float metres in a TIFF or PFM) must come back in
    metres with the invalid pixels marked, not scaled into ``[0, 1]``.

This module reads those *without* demoting them, and exposes normalisation as an
**explicit** step (:func:`to01`) so a caller who wants the raw values keeps them.

Backends (all already installed; none GPL, none added as a hard dependency):

  ``imageio`` (v2 API)  8-bit PNG/JPG/BMP and 16-bit *grayscale* PNG.
  ``tifffile``          TIFF: 8/16/32-bit, integer or float, multi-sample, tiled.
  ``opencv`` (``cv2``)  ``IMREAD_UNCHANGED`` keeps bit depth: the reader for any
                        PNG whose IHDR declares more than 8 bits per sample, and
                        the fallback decoder for everything else.

  ★2026-10-24: imageio's Pillow plugin returns a **16-bit RGB / RGBA / gray+alpha
  PNG as uint8** (Pillow has no 16-bit colour mode) without an error. A PNG whose
  IHDR declares > 8 bits per sample therefore goes to OpenCV first; when no
  reader keeps the depth the read is refused with a ``ValueError`` (fail-closed)
  instead of returning silently truncated samples.
  PFM                   read/written here in pure numpy (~40 lines, no backend).

Provenance of the formats:

  * PNG bit depth — the PNG (Portable Network Graphics) spec, W3C/ISO 15948;
    16-bit-per-sample grayscale/RGB is part of the base spec.
  * TIFF sample formats — Adobe *TIFF 6.0* specification (``SampleFormat`` =
    unsigned / signed / IEEE float; ``BitsPerSample`` 8/16/32).
  * PFM (Portable Float Map) — Paul Debevec's HDRShop format, as used by the
    Middlebury stereo benchmark: header ``PF``/``Pf``, ``W H``, a signed scale
    whose sign is the byte order (negative = little-endian), then IEEE-754
    float32 samples stored **bottom row first**.
  * Depth-as-16-bit-millimetres — the convention of the Intel RealSense SDK and
    Microsoft Kinect: an unsigned 16-bit image whose integer values are depth in
    millimetres, with ``0`` reserved for "no reading".

Honest limitations (nothing here claims more than a round-trip test proves):

  * :func:`read_raster` returns the sample values and channel order the backend
    hands back (e.g. imageio/PNG gives RGB, ``cv2`` is converted from BGR(A) to
    RGB(A) with alpha kept last; a 16-bit gray+alpha PNG comes back from OpenCV
    expanded to 4 channels; no colour-space management is done).
  * :func:`to01` divides integers by their dtype maximum; **float** inputs are
    assumed already normalised and are only clipped into ``[0, 1]`` — it does not
    rescale radiance/metric floats.
  * :func:`save16` writing a float array to a 16-bit PNG **quantises** it to
    65 536 levels (documented, lossy); a float array to a ``.tif`` is written as
    ``float32`` and keeps full precision. 32-bit-float PNG is not a standard PNG
    sample format and is **not** produced.
  * Fail-closed on untrusted files: the pixel count is capped
    (:data:`MAX_PIXELS`) *before* the array is allocated where the format lets us
    read the dimensions cheaply (PNG ``IHDR``, TIFF directory, PFM header); a
    missing file raises ``FileNotFoundError``; an unknown extension or an
    undecodable/oversized file raises ``ValueError`` naming the path.
"""
from __future__ import annotations

import io
import os

import numpy as np

__all__ = [
    "read_raster", "to01", "read_depth", "read_pfm", "write_pfm", "save16",
    "RASTER_FORMATS", "DEPTH_FORMATS", "MAX_PIXELS",
]

#: Extensions :func:`read_raster` accepts.
RASTER_FORMATS = (".png", ".tif", ".tiff", ".pfm", ".jpg", ".jpeg", ".bmp")
#: Extensions :func:`read_depth` accepts.
DEPTH_FORMATS = (".png", ".tif", ".tiff", ".pfm")
#: Refuse an image with more than this many pixels (H*W) before allocating it.
MAX_PIXELS = 1 << 28              # 268_435_456 px = a 16384 x 16384 image
#: Guard for whole-file reads (PFM is read whole to parse its header).
_MAX_FILE_BYTES = 1 << 30         # 1 GiB


# ---- low-level guards ------------------------------------------------------ #
def _ext(path) -> str:
    return os.path.splitext(str(path))[1].lower()


def _channels(a: np.ndarray) -> int:
    return 1 if a.ndim == 2 else int(a.shape[-1])


def _check_pixels(shape, src: str) -> int:
    """Refuse a declared image size over the cap *before* the buffer is made."""
    dims = [int(x) for x in shape]
    if len(dims) >= 2:
        px = dims[0] * dims[1]
    elif len(dims) == 1:
        px = dims[0]
    else:
        px = 1
    if px < 0:
        raise ValueError("%s: negative pixel count (%d)" % (src, px))
    if px > MAX_PIXELS:
        raise ValueError("%s: %d pixels over the %d cap (raster.MAX_PIXELS)"
                         % (src, px, MAX_PIXELS))
    return px


def _png_dims(path: str):
    """(h, w) from a PNG IHDR without decoding, or None if not a PNG header."""
    try:
        with open(path, "rb") as f:
            head = f.read(24)
    except OSError:
        return None
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        return None
    w = int.from_bytes(head[16:20], "big")
    h = int.from_bytes(head[20:24], "big")
    return (h, w)


def _declared_bits_per_sample(path: str):
    """Bits per sample the file *declares* (PNG and TIFF only), else ``None``.

    PNG: the IHDR bit depth (byte 24 of the file). TIFF: the largest value of
    tag 258 (``BitsPerSample``; absent means the TIFF default 1). Read from the
    header, not from the decoder, because a decoder that truncates (Pillow /
    imageio on 16-bit colour PNG) reports the truncated depth.

    ★2026-10-24: the same reader as ``imgio.native_bits_per_sample`` on the
    unmerged branch ``fix/minimal-install-ops-2026-10-24`` — to be unified into
    one helper when the two branches meet.
    """
    import struct
    try:
        with open(path, "rb") as f:
            head = f.read(32)
            if len(head) >= 25 and head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
                return int(head[24])
            if head[:4] not in (b"II*\x00", b"MM\x00*"):
                return None
            e = "<" if head[:2] == b"II" else ">"
            (ifd,) = struct.unpack(e + "I", head[4:8])
            f.seek(ifd)
            (n,) = struct.unpack(e + "H", f.read(2))
            for _ in range(min(int(n), 4096)):
                tag, typ, cnt, val = struct.unpack(e + "HHI4s", f.read(12))
                if tag != 258:
                    continue
                if typ != 3 or not 1 <= cnt <= 64:        # SHORT only, sane count
                    return None
                if cnt * 2 <= 4:
                    vals = struct.unpack(e + "%dH" % cnt, val[:cnt * 2])
                else:
                    (off,) = struct.unpack(e + "I", val)
                    f.seek(off)
                    vals = struct.unpack(e + "%dH" % cnt, f.read(cnt * 2))
                return int(max(vals))
            return 1                                       # TIFF default BitsPerSample
    except (OSError, struct.error):
        return None


def _cv2():
    try:
        import cv2
        return cv2
    except Exception:
        return None


def _cv2_read_rgb(path: str):
    """``cv2.imread(IMREAD_UNCHANGED)`` with BGR(A) -> RGB(A), or ``None``.

    Alpha stays the **last** channel (a plain ``[:, :, ::-1]`` turned BGRA into
    ARGB). ``np.fromfile`` + ``imdecode`` so a non-ASCII Windows path works.
    """
    cv2 = _cv2()
    if cv2 is None:
        return None
    from imgio import _read_pixels
    return _read_pixels(path)


# ---- normalisation (explicit, never automatic) ----------------------------- #
def to01(arr, meta=None) -> np.ndarray:
    """Return a float64 view of *arr* in ``[0, 1]`` **without** touching the raw
    read.

    Unsigned integer samples are divided by their dtype maximum (``uint16`` ->
    /65535, ``uint8`` -> /255); **signed** integers map their full dtype range
    affinely onto [0, 1] (``int16 -32768 -> 0``, ``32767 -> 1``, the same rule as
    ``imgio.to_float01``); ``bool`` maps to 0/1, and **float** samples are assumed
    already normalised and merely clipped into ``[0, 1]`` (see the module
    limitations — this does not rescale metric/radiance floats). *meta* is
    accepted for symmetry with :func:`read_raster` but the dtype of *arr* is
    authoritative.
    """
    a = np.asarray(arr)
    if a.dtype == bool:
        return a.astype(np.float64)
    if a.dtype.kind == "u":
        return a.astype(np.float64) / float(np.iinfo(a.dtype).max)
    if a.dtype.kind == "i":
        # ★ /iinfo.max put a signed image in [-1, 1] (int16 -32768 -> -1.00003)
        info = np.iinfo(a.dtype)
        lo, hi = float(info.min), float(info.max)
        return (a.astype(np.float64) - lo) / (hi - lo)
    return np.clip(a.astype(np.float64), 0.0, 1.0)


# ---- TIFF ------------------------------------------------------------------ #
def _check_tiff_page(page, src, number):
    """One page of :func:`_check_tiff_complete`."""
    key = getattr(page, "keyframe", None) or page
    size = page.parent.filehandle.size
    offsets, counts = tuple(page.dataoffsets), tuple(page.databytecounts)
    width, length, depth = int(key.imagewidth), int(key.imagelength), int(getattr(key, "imagedepth", 1) or 1)
    samples, planes = int(key.samplesperpixel), 1
    if samples > 1 and int(key.planarconfig or 1) == 2:
        samples, planes = 1, samples
    bits = key.bitspersample
    # An uncompressed page says by itself how many bytes each strip or tile needs. Reduced colour resolution (YCbCr) does not.
    plain = int(key.compression) == 1 and isinstance(bits, int) and int(key.photometric or 0) != 6
    if key.is_tiled:
        tile_w, tile_l, tile_d = int(key.tilewidth), int(key.tilelength), int(getattr(key, "tiledepth", 1) or 1)
        expected = -(-width // tile_w) * -(-length // tile_l) * -(-depth // tile_d) * planes
        whole = (tile_w * samples * bits + 7) // 8 * tile_l * tile_d if plain else 0

        def need(_i):
            return whole
    else:
        rows = min(int(key.rowsperstrip or length), length) or 1
        per_plane = -(-length // rows)
        expected = per_plane * depth * planes
        plain = plain and depth == 1
        row = (width * samples * bits + 7) // 8 if plain else 0

        def need(i):
            return row * min(rows, length - i % per_plane * rows)
    if len(offsets) < expected or len(counts) < len(offsets):
        raise ValueError("cannot decode TIFF: %s: page %d lists %d of its %d strips or tiles; the file is damaged"
                         % (src, number, min(len(offsets), len(counts)), expected))
    for i, (offset, count) in enumerate(zip(offsets, counts)):
        if count <= 0:                                   # a sparse file leaves out empty tiles on purpose: offset 0, length 0
            continue
        there = min(count, max(0, size - offset))
        wanted = need(i) if plain and i < expected else count
        if there < wanted:
            raise ValueError("cannot decode TIFF: %s: page %d needs %d bytes at byte %d for strip or tile %d of %d, but %d are there "
                             "(file size %d); the file is damaged or cut off" % (src, number, wanted, offset, i + 1, len(offsets), there, size))


def _check_tiff_complete(tif, src) -> None:
    """Refuse an open ``tifffile.TiffFile`` when pixel data of its first series are missing from the file.

    Newer ``tifffile`` versions fill missing strips and tiles with zeros and only write a log line, so a file that was cut off came back as
    a complete picture with black parts. Tiles that a sparse file leaves out on purpose are accepted.
    新しい tifffile は欠けた部分を 0 で埋めて返すので、読む前に標本がファイルに在るかを確かめる。
    """
    if not len(tif.pages) or not tif.series:
        raise ValueError("cannot decode TIFF: %s: the file has no picture in it; it is damaged or cut off" % src)
    series = tif.series[0]
    if series.dataoffset is not None:                    # one block for the whole series (ImageJ writes one page for all of them)
        size = series.pages[0].parent.filehandle.size
        if series.dataoffset + series.nbytes > size:
            raise ValueError("cannot decode TIFF: %s: the samples need %d bytes from byte %d, but the file has %d bytes; it is damaged or "
                             "cut off" % (src, series.nbytes, series.dataoffset, size))
        return                                           # ImageJ lists only the first of the strips
    for number, page in enumerate(series.pages, 1):
        if page is not None:                             # None: a picture that the metadata names but the file does not hold
            _check_tiff_page(page, src, number)


def _tiff_first_page(data) -> dict:
    """The whole-number tags of the first page of a TIFF given as bytes: ``{tag: first value}``; empty when it is no TIFF."""
    import struct
    head = bytes(data[:16])
    order = {b"II": "<", b"MM": ">"}.get(head[:2])
    if order is None or len(head) < 16:
        return {}
    version = struct.unpack_from(order + "H", head, 2)[0]
    if version not in (42, 43):
        return {}
    big = version == 43
    at = struct.unpack_from(order + ("Q" if big else "I"), head, 8 if big else 4)[0]
    count_size, entry_size, value_at = (8, 20, 12) if big else (2, 12, 8)
    if at + count_size > len(data):
        return {}
    n = struct.unpack_from(order + ("Q" if big else "H"), data, at)[0]
    tags = {}
    for k in range(min(n, 4096)):
        entry = at + count_size + k * entry_size
        if entry + entry_size > len(data):
            break
        tag, kind = struct.unpack_from(order + "HH", data, entry)
        code, size = {3: ("H", 2), 4: ("I", 4)}.get(kind, (None, 0))
        if code is None:
            continue
        number = struct.unpack_from(order + ("Q" if big else "I"), data, entry + 4)[0]
        place = entry + value_at
        if number * size > entry_size - value_at:                        # too long for the entry: it holds the place of the values
            place = struct.unpack_from(order + ("Q" if big else "I"), data, place)[0]
        if number and place + size <= len(data):
            tags[tag] = struct.unpack_from(order + code, data, place)[0]
    return tags


def _deep_planar_tiff(data, src, *, normalize=True, report=None, sample_info=None):
    """Samples (H, W, channels) in ``[0, 1]`` of a colour TIFF that stores its channels one after another with more than 8 bits; else ``None``.

    OpenCV 5.1 returns such a file without an error, but with memory that it never wrote: every read gave another picture. *data* are the bytes
    of the file, *src* its name for messages.
    OpenCV は「チャンネルごとに分けて格納した 16 bit/float の TIFF」に未初期化の値を返すので、そこだけ tifffile で読む。
    """
    tags = _tiff_first_page(data)
    if tags.get(284) != 2 or tags.get(277, 1) < 2 or tags.get(258, 1) <= 8:
        return None
    try:
        import tifffile
    except ImportError as e:
        raise ValueError("cannot decode TIFF: %s stores its colour channels one after another with %d bits; this needs the package tifffile "
                         "(pip install tifffile)" % (src, tags[258])) from e
    import io
    try:
        with tifffile.TiffFile(io.BytesIO(bytes(data))) as tf:
            _check_tiff_complete(tf, src)
            page = tf.pages[0]
            height, width, samples = int(page.imagelength), int(page.imagewidth), int(page.samplesperpixel)
            _check_pixels((height, width), src)
            if int(page.photometric) not in (1, 2):
                raise ValueError("cannot decode TIFF: %s: colour model %s with separate channels is not supported" % (src, page.photometric))
            arr = np.asarray(page.asarray())
            bits = page.bitspersample
    except ValueError as e:
        if str(src) in str(e):
            raise
        raise ValueError("cannot decode TIFF: %s (%s)" % (src, e)) from e
    except Exception as e:
        raise ValueError("cannot decode TIFF: %s (%s: %s)" % (src, type(e).__name__, e)) from e
    arr = np.moveaxis(arr.reshape(samples, height, width), 0, -1)
    if not normalize:
        return arr
    if sample_info is not None:
        from operator_options import sample_format

        sample_info.update(sample_format(arr.dtype, normalized=True))
    if arr.dtype.kind == "u" and isinstance(bits, int) and bits < 8 * arr.dtype.itemsize:      # 10, 12 or 14 bits in a 16-bit box
        ceiling = 2 ** bits - 1
        if report is not None:
            report(arr, bits)
        if sample_info is not None:
            sample_info["full_scale"] = ceiling
        return arr.astype(np.float64) / float(ceiling)
    if report is not None:
        report(arr, None)
    return to01(arr)


def _read_tiff(path: str):
    import tifffile
    try:
        tf = tifffile.TiffFile(path)
    except Exception as e:
        raise ValueError("cannot open TIFF: %s (%s)" % (path, e))
    try:
        try:
            _check_tiff_complete(tf, path)
        except ValueError:
            raise
        except Exception as e:
            raise ValueError("cannot decode TIFF: %s (%s: %s)" % (path, type(e).__name__, e)) from e
        series = tf.series[0]
        _check_pixels(series.shape, path)          # ValueError on oversize
        page = tf.pages[0]
        photometric, resolution = None, None
        try:
            photometric = int(page.photometric)
        except Exception:
            pass
        try:
            xr = page.tags.get("XResolution")
            yr = page.tags.get("YResolution")
            if xr is not None:
                resolution = (xr.value, yr.value if yr is not None else None)
        except Exception:
            pass
        try:
            arr = series.asarray()
        except Exception as e:
            raise ValueError("cannot decode TIFF: %s (%s)" % (path, e))
    finally:
        tf.close()
    arr = np.asarray(arr)
    meta = {"src_dtype": str(arr.dtype), "channels": _channels(arr),
            "shape": tuple(int(x) for x in arr.shape), "backend": "tifffile"}
    if photometric is not None:
        meta["photometric"] = photometric
    if resolution is not None:
        meta["resolution"] = resolution
    return arr, meta


# ---- imageio / cv2 (PNG, JPG, BMP) ----------------------------------------- #
def _read_imageio(path: str, ext: str):
    # Cheap pixel pre-check where the header exposes the dimensions.
    dims = None
    try:
        import imageio.v3 as iio3
        dims = tuple(int(x) for x in iio3.improps(path).shape)
    except Exception:
        dims = _png_dims(path) if ext == ".png" else None
    if dims is not None:
        _check_pixels(dims, path)                  # ValueError on oversize

    # ★2026-10-24: imageio (Pillow) returns a 16-bit RGB/RGBA/gray+alpha PNG as
    #   uint8 without an error. Read the declared depth from the IHDR and, when it
    #   is > 8, try the depth-keeping reader (OpenCV IMREAD_UNCHANGED) first.
    bits = _declared_bits_per_sample(path) if ext == ".png" else None
    deep = bits is not None and bits > 8

    def _via_imageio():
        try:
            import imageio.v2 as iio
            return np.asarray(iio.imread(path))
        except (FileNotFoundError, PermissionError, IsADirectoryError):
            raise
        except Exception:
            return None

    arr, backend = None, None
    readers = (("opencv", lambda: _cv2_read_rgb(path)), ("imageio", _via_imageio)) if deep \
        else (("imageio", _via_imageio), ("opencv", lambda: _cv2_read_rgb(path)))
    lost = []
    for name, read in readers:
        got = read()
        if got is None:
            continue
        if deep and got.dtype.itemsize < 2:            # truncated to 8 bits: never return it
            lost.append("%s gave %s" % (name, got.dtype))
            continue
        arr, backend = got, name
        break
    if arr is None:
        if deep:
            raise ValueError(
                "cannot read %s without losing depth: the PNG declares %d-bit samples but no "
                "reader keeps more than 8 bit (%s); install opencv-python (IMREAD_UNCHANGED keeps "
                "16-bit colour) — refusing rather than returning truncated samples"
                % (path, bits, "; ".join(lost) if lost else "no backend could decode it"))
        raise ValueError("cannot decode image: %s (no imageio / opencv backend "
                         "could read it)" % path)
    _check_pixels(arr.shape, path)                 # post-decode safety net
    meta = {"src_dtype": str(arr.dtype), "channels": _channels(arr),
            "shape": tuple(int(x) for x in arr.shape), "backend": backend}
    if bits is not None:
        meta["declared_bits"] = bits
    return arr, meta


# ---- public raster reader --------------------------------------------------- #
def read_raster(path, keep_dtype: bool = True):
    """Read a raster **preserving its native bit depth** -> ``(arr, meta)``.

    16-bit PNG — grayscale, RGB, RGBA or gray+alpha — comes back as ``uint16``
    (not demoted to ``uint8``; a 16-bit colour PNG needs OpenCV and is refused
    with ``ValueError`` when no installed reader keeps its depth); a float or
    16-bit or tiled or multi-sample TIFF comes back in its own dtype; PFM comes
    back as ``float32``. *meta* is a dict with ``src_dtype``, ``channels``,
    ``shape`` and ``backend`` (plus ``photometric`` / ``resolution`` for TIFF and
    ``pfm_scale`` for PFM when available).

    With ``keep_dtype=False`` the array is passed through :func:`to01` and
    returned as float64 ``[0, 1]`` (``meta['normalized']`` is set); the default
    ``keep_dtype=True`` never rescales — call :func:`to01` yourself.

    Raises ``FileNotFoundError`` for a missing file, ``ValueError`` for an
    unsupported extension, an undecodable file, or a pixel count over
    :data:`MAX_PIXELS`.
    """
    from argcheck import check_path

    p = check_path(path, "read_raster")
    ext = _ext(p)
    if ext not in RASTER_FORMATS:
        raise ValueError("unsupported raster format %r for %s — read_raster handles %s"
                         % (ext, p, ", ".join(RASTER_FORMATS)))
    if not os.path.isfile(p):
        raise FileNotFoundError(p)
    if ext == ".pfm":
        arr, scale = read_pfm(p)
        meta = {"src_dtype": str(arr.dtype), "channels": _channels(arr),
                "shape": tuple(int(x) for x in arr.shape), "backend": "pfm",
                "pfm_scale": scale}
    elif ext in (".tif", ".tiff"):
        arr, meta = _read_tiff(p)
    else:
        arr, meta = _read_imageio(p, ext)
    if not keep_dtype:
        arr = to01(arr, meta)
        meta = dict(meta, normalized=True)
    return arr, meta


# ---- metric depth ----------------------------------------------------------- #
def read_depth(path, scale: float = 0.001, invalid_value=0):
    """Read a metric depth map -> ``(depth, valid)``.

    *depth* is float64 ``(H, W)`` in metres with ``NaN`` at invalid pixels;
    *valid* is a bool mask (``True`` where a real reading exists).

    Handled by extension:

      * **16-bit PNG** — integer *millimetres* (the RealSense / Kinect
        convention). Values are multiplied by *scale* (default ``0.001`` =
        mm -> m); pixels equal to *invalid_value* (default ``0``) become ``NaN``.
      * **TIFF** — a float TIFF is already metric and is passed through; an
        integer TIFF is treated like the PNG case (scaled by *scale*).
      * **PFM** — already-metric float32 (a renderer's depth buffer), passed
        through.

    Non-finite samples and samples equal to *invalid_value* are always marked
    invalid. A multi-channel source uses channel 0.
    """
    from argcheck import check_path

    p = check_path(path, "read_depth")
    ext = _ext(p)
    if ext not in DEPTH_FORMATS:
        raise ValueError("unsupported depth format %r for %s — read_depth handles %s"
                         % (ext, p, ", ".join(DEPTH_FORMATS)))
    if ext == ".pfm":
        arr, _ = read_pfm(p)
        src_int = False
    else:
        arr, _ = read_raster(p, keep_dtype=True)
        src_int = np.asarray(arr).dtype.kind in "ui"
    a = np.asarray(arr)
    if a.ndim == 3:                                # depth is single-channel
        a = a[..., 0]
    if a.ndim != 2:
        raise ValueError("%s: expected a 2-D depth image, got shape %r" % (p, (a.shape,)))

    if src_int:
        invalid = (a == invalid_value)
        depth = a.astype(np.float64) * float(scale)
    else:
        depth = a.astype(np.float64)
        invalid = (depth == float(invalid_value))
    invalid = invalid | ~np.isfinite(depth)
    depth = depth.copy()
    depth[invalid] = np.nan
    return depth, ~invalid


# ---- PFM (Portable Float Map, pure numpy) ---------------------------------- #
def read_pfm(path):
    """Read a PFM (Portable Float Map) -> ``(arr, scale)``.

    *arr* is float32 ``(H, W)`` for a ``Pf`` (grayscale) file or ``(H, W, 3)`` for
    a ``PF`` (colour) file, restored to **top-to-bottom** row order (PFM stores
    the bottom row first). *scale* is the header's absolute scale factor; the
    header's *sign* selects the byte order (negative = little-endian) per the
    Debevec / Middlebury spec and is consumed here.

    Fail-closed: a bad identifier, a non-integer/non-positive dimension, a
    zero/non-finite scale, a pixel count over :data:`MAX_PIXELS`, or a declared
    size larger than the bytes actually present all raise ``ValueError``. A
    missing file raises ``FileNotFoundError``.
    """
    from argcheck import check_path

    p = check_path(path, "read_pfm")
    if not os.path.isfile(p):
        raise FileNotFoundError(p)
    size = os.path.getsize(p)
    if size == 0:
        raise ValueError("%s: empty PFM file" % p)
    if size > _MAX_FILE_BYTES:
        raise ValueError("%s: %d bytes over the %d-byte cap (raster)" % (p, size, _MAX_FILE_BYTES))
    with open(p, "rb") as fh:
        raw = fh.read()
    return _parse_pfm(raw, p)


def _parse_pfm(raw, p):
    """The bytes of a PFM file -> ``(arr, scale)``; *p* is the name used in the messages."""
    f = io.BytesIO(raw)

    ident = f.readline().strip()
    if ident == b"PF":
        channels = 3
    elif ident == b"Pf":
        channels = 1
    else:
        raise ValueError("%s: not a PFM file (identifier %r, expected 'PF' or 'Pf')"
                         % (p, ident[:8]))

    dim_toks = f.readline().decode("ascii", "replace").split()
    if len(dim_toks) != 2:
        raise ValueError("%s: malformed PFM dimension line %r" % (p, dim_toks))
    try:
        w, h = int(dim_toks[0]), int(dim_toks[1])
    except ValueError:
        raise ValueError("%s: non-integer PFM dimensions %r" % (p, dim_toks)) from None
    if w <= 0 or h <= 0:
        raise ValueError("%s: non-positive PFM dimensions %d x %d" % (p, w, h))
    _check_pixels((h, w), p)

    scale_tok = f.readline().decode("ascii", "replace").strip()
    try:
        scale = float(scale_tok)
    except ValueError:
        raise ValueError("%s: non-numeric PFM scale %r" % (p, scale_tok)) from None
    if not np.isfinite(scale) or scale == 0.0:
        raise ValueError("%s: invalid PFM scale %r (must be non-zero and finite)" % (p, scale))

    endian = "<" if scale < 0 else ">"
    count = w * h * channels
    need = count * 4
    data = raw[f.tell():]
    if len(data) < need:
        raise ValueError("%s: PFM declares %dx%dx%d (%d float bytes) but only %d bytes remain"
                         % (p, h, w, channels, need, len(data)))
    flat = np.frombuffer(data[:need], dtype=endian + "f4")
    arr = np.array(flat, dtype=np.float32)         # owned, native-endian float32
    arr = arr.reshape(h, w, channels) if channels == 3 else arr.reshape(h, w)
    arr = np.ascontiguousarray(arr[::-1])          # bottom-to-top on disk -> top-to-bottom
    return arr, abs(scale)


def write_pfm(path, arr, scale: float = 1.0) -> None:
    """Write a PFM (Portable Float Map). *arr* is ``(H, W)`` (writes ``Pf``) or
    ``(H, W, 3)`` (writes ``PF``); it is cast to float32.

    The **sign of** *scale* selects the byte order written (negative =
    little-endian, positive = big-endian, per the Debevec / Middlebury spec); its
    magnitude is the scale factor recorded in the header. Rows are written
    bottom-first, so :func:`read_pfm` restores the original orientation exactly.
    """
    from argcheck import check_path_order

    check_path_order("write_pfm", path, arr, "arr", error=ValueError)
    a = np.asarray(arr)
    if a.dtype != np.float32:
        a = a.astype(np.float32)
    if a.ndim == 2:
        color = False
    elif a.ndim == 3 and a.shape[2] == 3:
        color = True
    else:
        raise ValueError("write_pfm needs (H, W) or (H, W, 3), got %r" % (a.shape,))
    if not np.isfinite(scale) or scale == 0.0:
        raise ValueError("write_pfm scale must be non-zero and finite, got %r" % (scale,))
    little = scale < 0.0
    endian = "<" if little else ">"
    signed = -abs(float(scale)) if little else abs(float(scale))
    # ★2026-11-05 redteam I22: "%f" kept 6 decimals -- -1.23456789 came back 1.234568 and
    # 1e-07 / 2.5e-07 were written as 0.000000 (an invalid zero scale the reader refuses).
    # repr is the shortest decimal that reads back as the same float.
    header = ("PF\n" if color else "Pf\n") + ("%d %d\n" % (a.shape[1], a.shape[0])) \
        + (repr(signed) + "\n")
    body = np.ascontiguousarray(a[::-1], dtype=endian + "f4")   # bottom row first
    with open(str(path), "wb") as fh:
        fh.write(header.encode("ascii"))
        fh.write(body.tobytes())


# ---- 16-bit / float writer -------------------------------------------------- #
def save16(path, arr) -> None:
    """Write *arr* at high precision, choosing the container by extension.

    ``.png`` -> a 16-bit PNG (``imageio``). A ``uint16`` array is written as-is; a
    float array in ``[0, 1]`` is scaled to ``uint16`` (``round(x * 65535)``) —
    this **quantises** to 65 536 levels (documented, lossy).

    ``.tif`` / ``.tiff`` -> a TIFF (``tifffile``). A float array is written as
    ``float32`` and keeps full precision; a ``uint16`` array is written as
    ``uint16``.

    32-bit-float PNG is not a standard PNG sample format and is not produced —
    use a ``.tif`` to keep float precision.
    """
    from argcheck import check_path, check_path_order

    check_path_order("save16", path, arr, "arr", error=ValueError)
    p = check_path(path, "save16")
    ext = _ext(p)
    a = np.asarray(arr)
    if ext == ".png":
        import imageio.v2 as iio
        if a.dtype == np.uint16:
            out = a
        elif a.dtype == np.uint8:
            out = a.astype(np.uint16) * 257                     # 0..255 -> 0..65535
        elif a.dtype.kind == "f":
            out = (np.clip(a, 0.0, 1.0) * 65535.0 + 0.5).astype(np.uint16)
        else:
            out = np.clip(a, 0, 65535).astype(np.uint16)
        iio.imwrite(p, out)
    elif ext in (".tif", ".tiff"):
        import tifffile
        if a.dtype.kind == "f":
            out = a.astype(np.float32)                          # preserve precision
        elif a.dtype == np.uint16:
            out = a
        else:
            out = a.astype(np.uint16)
        tifffile.imwrite(p, out)
    else:
        raise ValueError("unsupported save16 format %r for %s — save16 handles "
                         ".png (16-bit), .tif/.tiff (16-bit or float32)" % (ext, p))
