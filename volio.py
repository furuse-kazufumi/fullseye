"""Volumetric / medical volume readers and writers (the 3-D *import* side).

This module widens the data formats Fullseye can ingest to the volumetric world —
CT / MRI / PET stacks, microscopy z-stacks, and depth-cube ("evis") data — turning
each into the plain ``(D, H, W)`` float64 array the existing ``volume`` operator
sort already speaks. The ``vol_*`` ops in :mod:`ops` (``vol_gaussian`` /
``vol_median`` / ``vol_erode`` / ``vol_dilate`` / ``vol_threshold`` / ``vol_mip`` /
``vol_slice`` / ``vol_count``) consume exactly that array, so a volume read here
flows straight in::

    import volio, ops
    vol, meta = volio.read_volume("study/CT")          # a DICOM folder
    smoothed  = ops.RT["vol_gaussian"](vol, 0.5, 0.0)  # the existing 3-D op
    mip       = ops.RT["vol_mip"](vol, 0.0, 0.0)       # volume -> 2-D image (NORMALISED)

``vol_mip`` rescales the projection into ``[0, 1]`` for display. If you are
measuring a *ratio* — "how much of the full projection has this cumulative MIP
reached?" — take the raw projection ``vol.max(axis=0)`` instead: measured on the
bundled skeleton CT, a cumulative MIP that is by construction the complete
projection scores **122.6 %** against ``vol_mip`` and exactly **100.0 %** against
``vol.max(axis=0)``. See the :mod:`volops` module docstring for the full note.

Formats (dispatched by extension / by "is a directory"):

  * **DICOM** — Digital Imaging and Communications in Medicine, *PS3.10* (file
    set) / *PS3.3* (image module). A directory or a ``.dcm`` file is read as a
    **series** (all slices stacked) via SimpleITK's GDCM ``ImageSeriesReader``; a
    genuinely single-file DICOM falls back to ``sitk.ReadImage``.
  * **NIfTI-1** (``.nii`` / ``.nii.gz``) — Neuroimaging Informatics Technology
    Initiative file format (NIH).
  * **NRRD** (``.nrrd`` / ``.nhdr``) — Nearly Raw Raster Data (Teem / 3D Slicer).
  * **MetaImage** (``.mha`` / ``.mhd`` + ``.raw``) — ITK's MetaIO format.
  * **Analyze 7.5** (``.hdr`` + ``.img``) — Mayo Clinic Analyze format.
    (NIfTI/NRRD/MetaImage/Analyze all go through SimpleITK.)
  * **Volumetric TIFF** (``.tif`` / ``.tiff``) — Adobe *TIFF 6.0*; a multi-page /
    3-D TIFF is treated as ``(D, H, W)``. A 2-D TIFF is refused here — that is
    ordinary raster I/O and belongs in :mod:`imgio`, not this module.
  * **Headerless raw** (``.raw`` / ``.vol`` / ``.img`` with no sidecar) — requires
    explicit ``shape=(D, H, W)`` and ``dtype=`` because the bytes carry no
    dimensions; the file size is checked against ``prod(shape) * itemsize``.
  * **NumPy** (``.npy`` / ``.npz``) — a saved 3-D array (``.npz`` needs ``key=``
    unless it holds exactly one array).

Values are kept **raw**: a CT volume comes back in its native Hounsfield units,
never crushed into ``[0, 1]``. The ``vol_*`` ops operate on these values directly;
if you want a normalised volume that is an explicit, separate step (e.g.
``imgio.normalize(vol)``), because normalisation destroys medical intensity
semantics and is not always wanted.

Provenance is public for every format cited above; no proprietary or GPL parser is
required — SimpleITK (Apache-2.0) and tifffile (BSD) are the only backends, and
both are optional (a machine without them can still import this module; only the
affected reader raises a clear "pip install" error).

Honest limitations (nothing here claims more than a real round-trip test proves):

  * **Axis order.** ``spacing_mm`` is returned as ``(sz, sy, sx)`` so it lines up
    with the ``(D, H, W)`` array axes. ``origin`` and ``direction`` are returned in
    the file's own world ``(x, y, z)`` frame exactly as ITK reports them (they are
    *not* reordered); a non-axial acquisition therefore comes back in the file's
    native index order together with its direction-cosine matrix, rather than
    being resampled to an axial grid. Resampling to a canonical orientation is out
    of scope.
  * **Single component only.** RGB / vector / segmentation-label volumes and
    4-D (time-series / multi-channel) data are refused — this module returns a
    scalar 3-D field. A single 2-D slice is likewise refused as "not a volume".
  * **Multi-frame DICOM** (one file holding the whole stack) is read by
    ``sitk.ReadImage`` when a lone ``.dcm`` is passed; per-frame functional-group
    spacing is honoured only to the extent GDCM exposes it.
  * **Non-finite voxels are rejected** (NaN / Inf) — the ``vol_*`` ops would
    propagate them and silently corrupt a whole downstream pipeline.
  * TIFF spacing is not read from resolution tags (defaults to unit spacing);
    raw / NumPy inputs carry no geometry (unit spacing, zero origin, identity
    direction).

Every reader is fail-closed on untrusted input: the projected float64 size is
capped (``MAX_VOLUME_BYTES``) and checked *before* allocation, raw byte counts are
validated exactly, ``.npy`` / ``.npz`` are loaded with ``allow_pickle=False``, and
backend exceptions are wrapped into a ``ValueError`` / ``FileNotFoundError`` that
names the path — never a partially decoded volume.
"""
from __future__ import annotations

import contextlib
import os
import math
import re
import shutil
import tempfile
import gzip
import zipfile
import zlib
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

import defs_io
from backend_safe import require_int_param

__all__ = [
    "read_volume", "write_volume", "list_dicom_series", "VolumeMeta",
    "VOLUME_FORMATS", "MAX_VOLUME_BYTES",
    "SITK_FORMATS", "DICOM_FORMATS", "TIFF_FORMATS", "RAW_FORMATS", "NUMPY_FORMATS",
]

# ---- introspectable format tables ------------------------------------------ #
#: NIfTI / NRRD / MetaImage / Analyze — everything read through SimpleITK.
SITK_FORMATS = (".nii", ".nii.gz", ".nrrd", ".nhdr", ".mha", ".mhd", ".hdr")
#: DICOM single-file extensions (a *directory* is also accepted as a series).
DICOM_FORMATS = (".dcm", ".dicom")
#: Volumetric (multi-page) TIFF.
TIFF_FORMATS = (".tif", ".tiff")
#: Headerless raw cubes — need explicit ``shape=`` + ``dtype=``. ``.img`` is raw
#: only when it has no Analyze ``.hdr`` sidecar (otherwise it is read as Analyze).
RAW_FORMATS = (".raw", ".vol", ".img")
#: Saved NumPy arrays.
NUMPY_FORMATS = (".npy", ".npz")

#: Every extension :func:`read_volume` recognises (a directory reads as DICOM too).
VOLUME_FORMATS = tuple(sorted(set(
    SITK_FORMATS + DICOM_FORMATS + TIFF_FORMATS + RAW_FORMATS + NUMPY_FORMATS)))

#: Refuse a volume whose float64 representation would exceed this many bytes.
#: 4 GiB = 512 M voxels; checked against the header *before* any allocation so an
#: untrusted or decompression-bomb file cannot exhaust memory.
MAX_VOLUME_BYTES = 4 * (1 << 30)


@dataclass
class VolumeMeta:
    """Geometry + provenance carried alongside a volume.

    ``spacing_mm`` is ordered ``(sz, sy, sx)`` to match the ``(D, H, W)`` array
    axes. ``origin`` (3,) and ``direction`` (3, 3) are in the file's world
    ``(x, y, z)`` frame as reported by ITK — see the module's "Honest limitations".
    ``dtype`` is the *original* on-disk dtype (values are never rescaled).
    ``n_series`` / ``modality`` are filled in for DICOM when known.
    """
    spacing_mm: tuple = (1.0, 1.0, 1.0)
    origin: np.ndarray = field(default_factory=lambda: np.zeros(3, np.float64))
    direction: np.ndarray = field(default_factory=lambda: np.eye(3, dtype=np.float64))
    dtype: str = ""
    n_series: Optional[int] = None
    modality: Optional[str] = None
    source_format: str = ""


# ---- low-level helpers ----------------------------------------------------- #
def _suffix(path: str) -> str:
    """Lower-cased extension, treating ``.nii.gz`` as a single suffix."""
    low = os.path.basename(str(path)).lower()
    if low.endswith(".nii.gz"):
        return ".nii.gz"
    return os.path.splitext(low)[1]


def _missing(human: str, pip_name: str, err: Exception) -> ImportError:
    return ImportError("%s is required for this volume format — `pip install %s` (%s)"
                       % (human, pip_name, err))


def _sitk():
    """SimpleITK, or a clear install error (all of DICOM / NIfTI / NRRD / MetaImage
    / Analyze are read through it)."""
    try:
        import SimpleITK as sitk
    except Exception as e:  # pragma: no cover - only when the extra is absent
        raise _missing("SimpleITK", "SimpleITK", e) from None
    return sitk


def _tifffile():
    """tifffile, or a clear install error (volumetric TIFF)."""
    try:
        import tifffile
    except Exception as e:  # pragma: no cover - only when the extra is absent
        raise _missing("tifffile", "tifffile", e) from None
    return tifffile


def _bad_read(path: str, err: Exception) -> ValueError:
    return ValueError("%s: could not be read as a volume (%s: %s)"
                      % (path, type(err).__name__, err))


def _bad_write(path: str, err: Exception) -> ValueError:
    return ValueError("%s: could not write volume (%s: %s)"
                      % (path, type(err).__name__, err))


def _check_voxel_budget(nvox: int, src: str) -> None:
    """Refuse a volume whose float64 form would exceed ``MAX_VOLUME_BYTES``,
    *before* it is allocated."""
    nvox = int(nvox)
    nbytes = nvox * 8
    if nbytes > MAX_VOLUME_BYTES:
        raise ValueError("%s: a %d-voxel volume needs %d bytes as float64, over the "
                         "%d-byte cap (volio.MAX_VOLUME_BYTES) — refusing before allocation"
                         % (src, nvox, nbytes, MAX_VOLUME_BYTES))


def _checked_nvox(shape, src: str) -> int:
    """Return an exact Python-integer product of a declared shape.

    A shape comes from an untrusted file header on several volume paths.  Convert
    each dimension before multiplying so a NumPy int64 product cannot wrap around
    and bypass :data:`MAX_VOLUME_BYTES`.  Zero-dimensional and empty dimensions
    retain their existing product semantics; only negative dimensions are rejected.
    """
    try:
        dims = tuple(int(dim) for dim in shape)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("%s: shape has non-integer dimensions: %r" % (src, shape)) from None
    for axis, dim in enumerate(dims):
        if dim < 0:
            raise ValueError("%s: shape dimension %d is negative (%d)" % (src, axis, dim))
    return math.prod(dims)


def _to_finite_f64(arr, src: str) -> np.ndarray:
    """Coerce to contiguous float64 and reject NaN/Inf (a poisoned voxel would
    corrupt every downstream ``vol_*`` result)."""
    vol = np.ascontiguousarray(arr, dtype=np.float64)
    if not np.isfinite(vol).all():
        n = int((~np.isfinite(vol)).sum())
        raise ValueError("%s: volume has %d non-finite voxel(s) (NaN/Inf) — refusing "
                         "(the vol_* ops would propagate them)" % (src, n))
    return vol


# ---- SimpleITK image -> (vol, meta) ---------------------------------------- #
def _meta_from_sitk(img, dtype: str, src_fmt: str,
                    n_series: Optional[int], modality: Optional[str]) -> "VolumeMeta":
    spacing = tuple(float(s) for s in img.GetSpacing())      # (sx, sy, sz)
    origin = np.asarray(img.GetOrigin(), np.float64)         # (ox, oy, oz)
    direction = np.asarray(img.GetDirection(), np.float64)
    # the caller has already refused a non-3-D image; never invent a geometry for one
    if direction.size != 9 or len(spacing) != 3 or origin.size != 3:
        raise ValueError("%s: %d-D image geometry where a 3-D volume was expected"
                         % (src_fmt, len(spacing)))
    direction = direction.reshape(3, 3)
    spacing_mm = (spacing[2], spacing[1], spacing[0])        # -> (sz, sy, sx)
    return VolumeMeta(spacing_mm=spacing_mm, origin=origin, direction=direction,
                      dtype=dtype, n_series=n_series, modality=modality,
                      source_format=src_fmt)


def _finish_sitk(img, src: str, src_fmt: str = "sitk",
                 n_series: Optional[int] = None, modality: Optional[str] = None):
    """A decoded SimpleITK image -> validated ``(vol, meta)``."""
    sitk = _sitk()
    if img.GetNumberOfComponentsPerPixel() != 1:
        raise ValueError("%s: multi-component (RGB / vector) volume is out of scope — "
                         "this module returns a scalar 3-D field" % src)
    arr = sitk.GetArrayFromImage(img)                        # (z, y, x) for a 3-D scalar
    if arr.ndim == 2:
        raise ValueError("%s: this is a single 2-D slice, not a volume — pass the DICOM "
                         "directory (or a 3-D file) to read the whole stack" % src)
    if arr.ndim != 3:
        raise ValueError("%s: expected a 3-D volume, got a %d-D array "
                         "(4-D time-series / multi-channel is out of scope)" % (src, arr.ndim))
    _check_voxel_budget(arr.size, src)
    vol = _to_finite_f64(arr, src)
    meta = _meta_from_sitk(img, str(arr.dtype), src_fmt, n_series, modality)
    return vol, meta


def _check_nifti_complete(path: str) -> None:
    """Refuse a NIfTI file with fewer samples than its header declares; the library behind the reader fills the rest with zeros.

    欠けた標本は背後のライブラリが 0 で埋めて返すので、読む前にヘッダの大きさとファイルの長さを比べる。
    """
    import struct
    low = path.lower()
    if not low.endswith((".nii", ".nii.gz", ".hdr")):
        return
    with open(path, "rb") as f:
        packed = f.read(2) == b"\x1f\x8b"
    opener = gzip.open if packed else open
    try:
        with opener(path, "rb") as f:
            head = f.read(540)
            order = next((o for o in "<>" if len(head) >= 4 and struct.unpack_from(o + "i", head)[0] in (348, 540)), None)
            if order is None:
                return                                       # no NIfTI header: the reader says so itself
            if struct.unpack_from(order + "i", head)[0] == 348:
                if len(head) < 348:
                    raise ValueError("%s: the file ends inside its header; it is damaged or cut off" % path)
                dims, bits = struct.unpack_from(order + "8h", head, 40), struct.unpack_from(order + "h", head, 72)[0]
                offset = struct.unpack_from(order + "f", head, 108)[0]
            else:
                if len(head) < 540:
                    raise ValueError("%s: the file ends inside its header; it is damaged or cut off" % path)
                dims, bits = struct.unpack_from(order + "8q", head, 16), struct.unpack_from(order + "h", head, 14)[0]
                offset = struct.unpack_from(order + "q", head, 168)[0]
            if not 1 <= dims[0] <= 7 or bits <= 0 or not 0 <= offset < 2 ** 62:
                return
            count = 1
            for n in dims[1:dims[0] + 1]:
                count *= max(1, n)
            data = (count * bits + 7) // 8
            if low.endswith(".hdr"):                         # header and samples in two files
                image = next((path[:-4] + e for e in (".img", ".IMG") if os.path.exists(path[:-4] + e)), None)
                if image is None:
                    return
                with open(image, "rb") as g:
                    if g.read(2) == b"\x1f\x8b":
                        return
                there, need = os.path.getsize(image), int(offset) + data
            elif not packed:
                there, need = os.path.getsize(path), int(offset) + data
            else:
                need = int(offset) + data
                with open(path, "rb") as g:
                    g.seek(-4, 2)
                    if struct.unpack("<I", g.read(4))[0] == need % 2 ** 32:
                        return                               # the length at the end of the gzip data is the expected one
                there = len(head)
                while there < need:
                    part = f.read(min(1 << 20, need - there))
                    if not part:
                        break
                    there += len(part)
    except (EOFError, zlib.error, gzip.BadGzipFile) as e:
        raise ValueError("%s: the compressed data are damaged or cut off (%s)" % (path, e)) from None
    if there < need:
        raise ValueError("%s: the header declares %s samples of %d bits (%d bytes with the header), but only %d bytes are there; the file is "
                         "damaged or cut off" % (path, " x ".join(str(n) for n in dims[1:dims[0] + 1]), bits, need, there))


_ANALYZE_SIDE_EXTS = (".img", ".IMG", ".img.gz", ".IMG.GZ")
_DETACHED_DATA_FIELD = re.compile(rb"^(?:ElementDataFile[ \t]*=|data file:)[ \t]*([^\r\n]+)",
                                  re.MULTILINE | re.IGNORECASE)


def _link_or_copy(source, target):
    """Stage a local file across filesystems / 別のファイルシステムでもファイルを一時配置する。"""
    try:
        os.link(source, target)
    except OSError:
        shutil.copyfile(source, target)


def _stage_detached_header(path, alone):
    """Stage the single payload named by a detached header / 分離ヘッダと単一の標本ファイルを一時配置する。"""
    with open(path, "rb") as fh:
        header = fh.read()
    field = _DETACHED_DATA_FIELD.search(header)
    if field is None:
        raise ValueError("%s: detached header must name a data file" % path)
    source = os.path.join(os.path.dirname(path), os.fsdecode(field[1].strip()))
    payload = "volume.raw"
    _link_or_copy(source, os.path.join(os.path.dirname(alone), payload))
    with open(alone, "wb") as fh:
        fh.write(header[:field.start(1)] + payload.encode("ascii") + header[field.end(1):])


@contextlib.contextmanager
def _file_for_sitk(path: str):
    """The path to give to SimpleITK so that it reads the samples of *path* and of no neighbour.

    ``a.nii.gz`` を渡すと、背後の NIfTI ライブラリはヘッダだけをそこから読み、標本は拡張子を外した名前で探し直す。
    順番は ``a.nii`` が先なので、隣に ``a.nii`` があるとその中身が黙って返る。その時だけ、隣の無いフォルダに置いて読む。
    ``a.hdr`` の相手の ``a.img`` が無いときも ``a.nii`` / ``a.nii.gz`` に落ちるので、読まずに断る。
    On Windows, native readers also use ASCII staging for a Unicode volume path.
    Windows で Unicode 名のボリュームを読むときも ASCII 名で一時配置する。
    """
    low = path.lower()
    suf = _suffix(path)
    side_ext = None
    if suf == ".hdr":
        stem = path[:-4]
        side_ext = next((ext for ext in _ANALYZE_SIDE_EXTS if os.path.exists(stem + ext)), None)
        if side_ext is None:
            raise ValueError("%s: the image file %s.img that belongs to this header is missing" % (path, stem))
    has_neighbour = low.endswith(".nii.gz") and any(os.path.exists(path[:-7] + e) for e in (".nii", ".NII", ".Nii"))
    unicode_path = os.name == "nt" and suf in SITK_FORMATS and not os.path.abspath(path).isascii()
    if not (has_neighbour or unicode_path):
        yield path
        return
    with tempfile.TemporaryDirectory(prefix="fullseye-read-") as folder:
        alone = os.path.join(folder, "volume" + suf)
        if suf in (".mhd", ".nhdr"):
            _stage_detached_header(path, alone)
        else:
            _link_or_copy(path, alone)
            if side_ext:
                _link_or_copy(stem + side_ext, os.path.join(folder, "volume" + side_ext.lower()))
        yield alone


def _read_single_sitk(path: str, src_fmt: str = "sitk", n_series: Optional[int] = None):
    """Header-first single-file read: check the voxel budget from the header, then
    decode. Used for NIfTI/NRRD/MetaImage/Analyze and single-file DICOM."""
    sitk = _sitk()
    _check_nifti_complete(str(path))
    try:
        with _file_for_sitk(str(path)) as name:
            return _read_named_sitk(sitk, name, path, src_fmt, n_series)
    except OSError as exc:
        raise _bad_read(str(path), exc) from None


def _read_named_sitk(sitk, name: str, path: str, src_fmt: str, n_series: Optional[int]):
    """Read the file *name*; messages speak of *path*, the file that was asked for."""
    reader = sitk.ImageFileReader()
    reader.SetFileName(name)
    try:
        reader.ReadImageInformation()
    except Exception as e:
        raise _bad_read(str(path), e) from None
    size = reader.GetSize()                                  # (x, y[, z])
    if size:
        _check_voxel_budget(_checked_nvox(size, str(path)), str(path))
    modality = None
    try:
        modality = (reader.GetMetaData("0008|0060").strip() or None)   # (0008,0060) Modality
    except Exception:
        modality = None
    try:
        img = reader.Execute()
    except Exception as e:
        raise _bad_read(str(path), e) from None
    return _finish_sitk(img, str(path), src_fmt=src_fmt, n_series=n_series, modality=modality)


# ---- DICOM ----------------------------------------------------------------- #
def _series_ids(directory: str):
    sitk = _sitk()
    try:
        return list(sitk.ImageSeriesReader.GetGDCMSeriesIDs(str(directory)))
    except Exception:
        return []


def list_dicom_series(path: str):
    """Return the DICOM Series Instance UIDs present in a folder (or in the folder
    containing a ``.dcm`` file). Empty list if the folder holds no DICOM series.

    Pass one of these UIDs as ``series_id=`` to :func:`read_volume` to disambiguate
    a study directory that stores several series side by side.
    """
    p = str(path)
    d = p if os.path.isdir(p) else (os.path.dirname(os.path.abspath(p)) or ".")
    if not os.path.isdir(d):
        raise FileNotFoundError(d)
    return _series_ids(d)


def _read_series(files, src: str, n_series: Optional[int]):
    sitk = _sitk()
    files = list(files)
    if not files:
        raise ValueError("%s: DICOM series has no files" % src)
    # Budget from the first slice's (x, y) size x slice count, before Execute().
    try:
        fr = sitk.ImageFileReader()
        fr.SetFileName(files[0])
        fr.ReadImageInformation()
        sz = fr.GetSize()
    except Exception:
        sz = None
    if sz:
        _check_voxel_budget(_checked_nvox(tuple(sz[:2]) + (len(files),), src), src)
    reader = sitk.ImageSeriesReader()
    reader.SetFileNames(files)
    try:
        reader.MetaDataDictionaryArrayUpdateOn()
        reader.LoadPrivateTagsOn()
    except Exception:
        pass
    try:
        img = reader.Execute()
    except Exception as e:
        raise _bad_read(src, e) from None
    modality = None
    try:
        modality = (reader.GetMetaData(0, "0008|0060").strip() or None)
    except Exception:
        modality = None
    return _finish_sitk(img, src, src_fmt="dicom", n_series=n_series, modality=modality)


def _read_dicom_dir(directory: str, series_id: Optional[str]):
    d = str(directory)
    ids = _series_ids(d)
    if not ids:
        raise ValueError("%s: no DICOM series found in this directory" % d)
    if series_id is None:
        if len(ids) > 1:
            raise ValueError("%s: %d DICOM series are present — choose one via "
                             "series_id=<uid>. Available: %s" % (d, len(ids), ", ".join(ids)))
        series_id = ids[0]
    elif series_id not in ids:
        raise ValueError("%s: series_id %r not found. Available: %s"
                         % (d, series_id, ", ".join(ids)))
    sitk = _sitk()
    files = sitk.ImageSeriesReader.GetGDCMSeriesFileNames(d, series_id)
    return _read_series(files, d, n_series=len(ids))


def _read_dicom_file(path: str, series_id: Optional[str]):
    """A ``.dcm`` path: read the whole series it belongs to (so pointing at any
    slice yields the volume); fall back to a single-file read if it stands alone."""
    sitk = _sitk()
    p = str(path)
    d = os.path.dirname(os.path.abspath(p)) or "."
    uid = series_id
    if uid is None:
        try:
            fr = sitk.ImageFileReader()
            fr.SetFileName(p)
            fr.ReadImageInformation()
            uid = (fr.GetMetaData("0020|000e").strip() or None)   # (0020,000E) SeriesInstanceUID
        except Exception:
            uid = None
    files = []
    if uid:
        try:
            files = list(sitk.ImageSeriesReader.GetGDCMSeriesFileNames(d, uid))
        except Exception:
            files = []
    n_series = len(_series_ids(d)) or 1
    if len(files) > 1:
        return _read_series(files, p, n_series=n_series)
    return _read_single_sitk(p, src_fmt="dicom", n_series=n_series)


# ---- TIFF ------------------------------------------------------------------ #
def _read_tiff(path: str):
    tf = _tifffile()
    p = str(path)
    from raster import _check_tiff_complete
    try:
        with tf.TiffFile(p) as t:
            _check_tiff_complete(t, p)
            shp = tuple(int(s) for s in t.series[0].shape)
    except ValueError as e:
        if p in str(e):
            raise
        raise _bad_read(p, e) from None
    except Exception as e:
        raise _bad_read(p, e) from None
    if len(shp) == 2:
        raise ValueError("%s: this TIFF is a single 2-D image, not a volume — 2-D raster "
                         "I/O is out of scope here (use imgio.load for that)" % p)
    if len(shp) != 3:
        raise ValueError("%s: TIFF series has shape %r; only a 3-D (D, H, W) volume is "
                         "supported (4-D / RGB stacks are out of scope)" % (p, shp))
    _check_voxel_budget(_checked_nvox(shp, p), p)
    try:
        arr = np.asarray(tf.imread(p))
    except Exception as e:
        raise _bad_read(p, e) from None
    if arr.ndim != 3:
        raise ValueError("%s: TIFF decoded to a %d-D array, expected a 3-D volume"
                         % (p, arr.ndim))
    vol = _to_finite_f64(arr, p)
    return vol, VolumeMeta(dtype=str(arr.dtype), source_format="tiff")


# ---- headerless raw -------------------------------------------------------- #
def _read_raw(path: str, shape, dtype):
    p = str(path)
    if shape is None or dtype is None:
        raise ValueError("%s: a headerless raw volume needs explicit shape=(D, H, W) and "
                         "dtype= — the file carries no dimensions" % p)
    try:
        shape_values = tuple(shape)
    except (TypeError, ValueError):
        raise ValueError("%s: shape must be an iterable of 3 ints (D, H, W), got %r"
                         % (p, (shape,))) from None
    if len(shape_values) != 3:
        raise ValueError("%s: shape must be 3 positive ints (D, H, W), got %r" % (p, shape_values))
    shp = tuple(require_int_param(s, "shape", p, minimum=1) for s in shape_values)
    dt = np.dtype(dtype)
    nvox = _checked_nvox(shp, p)
    _check_voxel_budget(nvox, p)                             # float64 output cap first
    expected = nvox * dt.itemsize
    size = os.path.getsize(p)
    if size != expected:
        raise ValueError("%s: raw file is %d bytes, but shape %r as %s is %d bytes "
                         "(%d voxels x %d) — size mismatch, refusing"
                         % (p, size, shp, dt.name, expected, nvox, dt.itemsize))
    arr = np.fromfile(p, dtype=dt)
    if arr.size != nvox:
        raise ValueError("%s: raw read %d values, expected %d" % (p, arr.size, nvox))
    vol = _to_finite_f64(arr.reshape(shp), p)
    return vol, VolumeMeta(dtype=dt.name, source_format="raw")


# ---- NumPy ----------------------------------------------------------------- #
def _read_npy(path: str):
    p = str(path)
    try:
        arr = np.load(p, mmap_mode="r", allow_pickle=False)
    except Exception as e:
        raise _bad_read(p, e) from None
    if not isinstance(arr, np.ndarray):                      # np.load looks at the content, not at the name
        arr.close()
        raise ValueError("%s: the content is an .npz archive, not an .npy array; rename the file to .npz" % p)
    if arr.ndim != 3:
        raise ValueError("%s: .npy holds a %d-D array; a volume must be 3-D (D, H, W)"
                         % (p, arr.ndim))
    _check_voxel_budget(int(arr.size), p)
    dtype = str(arr.dtype)
    try:
        # A dtype conversion already allocates an owning array.  A float64 memmap
        # needs the explicit copy so no caller can retain the file mapping.
        vol = np.asarray(arr, dtype=np.float64)
        if not vol.flags.owndata:
            vol = vol.copy()
        vol = _to_finite_f64(vol, p)
    finally:
        mmap = getattr(arr, "_mmap", None)
        if mmap is not None:
            mmap.close()
    return vol, VolumeMeta(dtype=dtype, source_format="npy")


def _read_npz(path: str, key):
    p = str(path)
    try:
        return _read_npz_member(p, key)
    except ValueError as e:
        if p in str(e):
            raise
        raise _bad_read(p, e) from None
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, NotImplementedError, RuntimeError) as e:   # damaged or encrypted member
        raise _bad_read(p, e) from None


def _read_npz_member(p: str, key):
    try:
        zf = zipfile.ZipFile(p, "r")
    except Exception as e:
        raise _bad_read(p, e) from None
    try:
        members = [name for name in zf.namelist() if name.endswith(".npy")]
        keys = [name[:-4] for name in members]
        if not keys:
            raise ValueError("%s: .npz contains no arrays" % p)
        if key is None:
            if len(keys) != 1:
                raise ValueError("%s: .npz holds %d arrays %r — pass key= to choose one"
                                 % (p, len(keys), keys))
            key = keys[0]
        elif key not in keys:
            raise ValueError("%s: key %r not in .npz (have %s)" % (p, key, ", ".join(keys)))
        member = members[keys.index(key)]
        with zf.open(member, "r") as stream:
            version = np.lib.format.read_magic(stream)
            if version == (1, 0):
                shape, _fortran, dtype = np.lib.format.read_array_header_1_0(stream)
            elif version in ((2, 0), (3, 0)):
                shape, _fortran, dtype = np.lib.format.read_array_header_2_0(stream)
            else:
                raise ValueError("unsupported .npy format version %r" % (version,))
        if len(shape) != 3:
            raise ValueError("%s: array %r in .npz is %d-D; a volume must be 3-D (D, H, W)"
                             % (p, key, len(shape)))
        nvox = _checked_nvox(shape, p)
        if dtype.kind not in "biufc":
            raise ValueError("%s: array %r has non-numeric dtype %s; refusing before allocation"
                             % (p, key, dtype))
        _check_voxel_budget(nvox, p)
        raw_nbytes = nvox * dtype.itemsize
        if raw_nbytes > MAX_VOLUME_BYTES:
            raise ValueError("%s: array %r needs %d raw bytes for dtype %s, over the "
                             "%d-byte cap (volio.MAX_VOLUME_BYTES) — refusing before allocation"
                             % (p, key, raw_nbytes, dtype, MAX_VOLUME_BYTES))
        with zf.open(member, "r") as stream:
            arr = np.lib.format.read_array(stream, allow_pickle=False)
    finally:
        zf.close()
    if arr.ndim != 3:
        raise ValueError("%s: array %r in .npz is %d-D; a volume must be 3-D (D, H, W)"
                         % (p, key, arr.ndim))
    vol = _to_finite_f64(arr, p)
    return vol, VolumeMeta(dtype=str(arr.dtype), source_format="npz")


# ---- public reader --------------------------------------------------------- #
def read_volume(path: str, series_id: Optional[str] = None,
                shape=None, dtype=None, key: Optional[str] = None):
    """Read a volumetric file -> ``(vol, meta)``.

    *vol* is a ``(D, H, W)`` float64 array with **raw** intensities (CT Hounsfield
    units, MRI signal, etc. are not rescaled). *meta* is a :class:`VolumeMeta`.

    The format is chosen from the path: a **directory** (or a ``.dcm`` file) reads
    as a DICOM series; ``.nii/.nii.gz/.nrrd/.nhdr/.mha/.mhd/.hdr`` go through
    SimpleITK; ``.tif/.tiff`` read a multi-page TIFF; ``.raw/.vol/.img`` (no
    sidecar) need ``shape=(D, H, W)`` and ``dtype=``; ``.npy/.npz`` load a saved
    3-D array (``.npz`` also takes ``key=``).

    ``series_id`` picks one series from a multi-series DICOM directory (list them
    with :func:`list_dicom_series`); if a directory holds several series and none
    is chosen, a ``ValueError`` lists the available UIDs.

    Raises ``FileNotFoundError`` for a missing path, and ``ValueError`` for an
    unsupported extension, an over-budget size, a raw size mismatch, a 2-D "not a
    volume" input, or a non-finite voxel — never a partially decoded volume.
    """
    from argcheck import check_path

    p = check_path(path, "read_volume")
    if os.path.isdir(p):
        return _read_dicom_dir(p, series_id)
    if not os.path.exists(p):
        raise FileNotFoundError(p)

    suf = _suffix(p)
    if suf in DICOM_FORMATS:
        return _read_dicom_file(p, series_id)
    if suf in (".nii", ".nii.gz", ".nrrd", ".nhdr", ".mha", ".mhd", ".hdr"):
        return _read_single_sitk(p, src_fmt="sitk")
    if suf == ".img":
        # Analyze .img is read via its .hdr sidecar; a lone .img is headerless raw.
        hdr = p[:-4] + ".hdr"
        if os.path.isfile(hdr):
            return _read_single_sitk(hdr, src_fmt="analyze")
        return _read_raw(p, shape, dtype)
    if suf in TIFF_FORMATS:
        return _read_tiff(p)
    if suf in (".raw", ".vol"):
        return _read_raw(p, shape, dtype)
    if suf == ".npy":
        return _read_npy(p)
    if suf == ".npz":
        return _read_npz(p, key)
    raise ValueError("unsupported volume format %r for %s — read_volume handles %s "
                     "(or a DICOM directory)" % (suf, p, ", ".join(VOLUME_FORMATS)))


# ---- writers --------------------------------------------------------------- #
def _checked_geometry(meta: "VolumeMeta", src: str):
    """``meta``'s ``(spacing_zyx, origin_xyz, direction_3x3)``, validated -- or ``ValueError``.

    ★2026-11-05 redteam I12: each of the three used to sit in ``try: ... except Exception: pass``
    (and a length test), so a zero / negative / NaN spacing, a 2-element spacing, a singular or
    wrong-shaped direction and a NaN origin were silently replaced by ITK's defaults (or written
    as NaN) and the file claimed a geometry nobody asked for. Fail closed instead."""
    try:
        sp = np.asarray(meta.spacing_mm, np.float64)
        origin = np.asarray(meta.origin, np.float64)
        direction = np.asarray(meta.direction, np.float64)
    except (TypeError, ValueError) as e:
        raise ValueError("%s: VolumeMeta geometry is not numeric (%s)" % (src, e)) from None
    if sp.shape != (3,) or not np.isfinite(sp).all() or (sp <= 0).any():
        raise ValueError("%s: spacing_mm must be three finite positive (sz, sy, sx) values, got %r"
                         % (src, meta.spacing_mm))
    if origin.shape != (3,) or not np.isfinite(origin).all():
        raise ValueError("%s: origin must be three finite (x, y, z) values, got %r" % (src, meta.origin))
    if direction.shape != (3, 3) or not np.isfinite(direction).all():
        raise ValueError("%s: direction must be a finite 3x3 matrix, got shape %r"
                         % (src, direction.shape))
    # a direction cosine matrix has |det| = 1; reject one whose columns are (near-)dependent
    if abs(float(np.linalg.det(direction))) <= 1e-6 * max(1.0, float(np.abs(direction).max()) ** 3):
        raise ValueError("%s: direction matrix is singular (det = %.3g) — its axes do not span 3-D"
                         % (src, float(np.linalg.det(direction))))
    return sp, origin, direction


def _write_sitk(path: str, vol: np.ndarray, meta: Optional["VolumeMeta"]) -> None:
    sitk = _sitk()
    suf = _suffix(path)
    # ITK has no bool, no 16-bit float and no foreign byte order; these conversions are exact
    if vol.dtype.kind == "b":
        vol = vol.astype(np.uint8)
    elif vol.dtype.kind == "f" and vol.dtype.itemsize == 2:
        vol = vol.astype(np.float32)
    vol = vol.astype(vol.dtype.newbyteorder("="), copy=False)
    try:
        img = sitk.GetImageFromArray(np.ascontiguousarray(vol))   # (D,H,W) -> image, depth=D
    except TypeError:
        raise ValueError("%s: dtype %s cannot be written to this format — use bool, an 8..64-bit integer, "
                         "float16, float32 or float64" % (path, vol.dtype)) from None
    if meta is not None:
        sp, o, d = _checked_geometry(meta, str(path))         # sp = (sz, sy, sx)
        if suf in (".nii", ".nii.gz", ".hdr") and not np.allclose(d.T @ d, np.eye(3), rtol=0, atol=1e-6):
            raise ValueError("%s: NIfTI/Analyze requires orthonormal direction axes; use .nrrd to preserve the geometry"
                             % path)
        img.SetSpacing((float(sp[2]), float(sp[1]), float(sp[0])))   # -> ITK (sx, sy, sz)
        img.SetOrigin((float(o[0]), float(o[1]), float(o[2])))
        img.SetDirection(tuple(float(x) for x in d.ravel()))
    side_suffix = {".hdr": ".img", ".mhd": ".raw", ".nhdr": ".raw"}.get(suf)
    def _write(tmp_main, tmp_side=None):
        # ネイティブ実装へ ASCII 名を渡す。Give the native writer an ASCII staging name.
        if os.name == "nt" and not tmp_main.isascii():
            with tempfile.TemporaryDirectory(prefix="fullseye-volume-") as folder:
                native_stem = os.path.join(folder, "volume")
                sitk.WriteImage(img, native_stem + suf)
                shutil.copyfile(native_stem + suf, tmp_main)
                if tmp_side is not None:
                    shutil.copyfile(native_stem + side_suffix, tmp_side)
                    return b"volume" + side_suffix.encode("ascii")
        else:
            sitk.WriteImage(img, str(tmp_main))
            if tmp_side is not None:
                return os.fsencode(os.path.basename(tmp_side))

    try:
        if side_suffix is None:
            defs_io.atomic_write(path, _write)
        else:
            stem = os.path.splitext(str(path))[0]
            final_side = stem + side_suffix
            # a.mhd と a.nhdr はどちらも a.raw を使う。相手のヘッダが既にあれば、その標本を上書きしない名前にする。
            other = {".mhd": ".nhdr", ".nhdr": ".mhd"}.get(suf)
            if other and os.path.exists(stem + other) and os.path.exists(final_side):
                final_side = str(path) + side_suffix

            def _write_pair(tmp_main, tmp_side):
                staged_name = _write(tmp_main, tmp_side)
                if side_suffix == ".raw":
                    with open(tmp_main, "rb") as fh:
                        header = fh.read()
                    header = header.replace(staged_name, os.fsencode(os.path.basename(final_side)))
                    with open(tmp_main, "wb") as fh:
                        fh.write(header)
                        fh.flush()
                        os.fsync(fh.fileno())

            defs_io.atomic_write_pair(path, final_side, _write_pair)
    except Exception as e:
        raise _bad_write(str(path), e) from None


def _write_tiff(path: str, vol: np.ndarray) -> None:
    tf = _tifffile()
    try:
        defs_io.atomic_write(path, lambda tmp: tf.imwrite(str(tmp), np.ascontiguousarray(vol)))
    except Exception as e:
        raise _bad_write(str(path), e) from None


def write_volume(path: str, vol, meta: Optional["VolumeMeta"] = None) -> None:
    """Write a ``(D, H, W)`` volume, format chosen from the extension.

    ``.nii/.nii.gz/.nrrd/.nhdr/.mha/.mhd/.hdr`` are written through SimpleITK,
    carrying ``meta``'s spacing / origin / direction so ``read_volume`` round-trips
    the geometry; ``.tif/.tiff`` write a multi-page TIFF via tifffile; ``.npy`` and
    ``.npz`` save the array with NumPy (the ``.npz`` key is ``"volume"``).

    The SimpleITK NIfTI/Analyze writer requires orthonormal direction axes.
    Use ``.nrrd`` for a sheared grid. NIfTI/Analyze の方向軸は正規直交が必要。
    せん断を含む格子は ``.nrrd`` で保存する。

    The array is written in its own dtype (RGB / multi-component volumes are not
    supported), except that the SimpleITK formats store ``bool`` as ``uint8`` and ``float16``
    as ``float32``; no value changes. DICOM *series* writing and headerless raw writing are intentionally
    out of scope (they need per-slice tags / an external sidecar) and raise
    ``ValueError``. A non-finite voxel is refused, and so is a ``meta`` whose spacing is not three
    finite positive values, whose origin is not three finite values or whose direction is not a
    finite non-singular 3x3 matrix (checked for every format, before anything is written).
    """
    from argcheck import check_path, check_path_order

    check_path_order("write_volume", path, vol, "vol", error=ValueError)
    p = check_path(path, "write_volume")
    v = np.asarray(vol)
    if v.ndim != 3:
        raise ValueError("%s: write_volume needs a 3-D (D, H, W) array, got a %d-D array"
                         % (p, v.ndim))
    if not np.isfinite(np.asarray(v, np.float64)).all():
        raise ValueError("%s: refusing to write a volume with non-finite (NaN/Inf) voxels" % p)
    if meta is not None:
        _checked_geometry(meta, p)       # every format: a bad geometry is a caller error, not ignorable

    suf = _suffix(p)
    if suf in (".nii", ".nii.gz", ".nrrd", ".nhdr", ".mha", ".mhd", ".hdr"):
        _write_sitk(p, v, meta)
    elif suf in TIFF_FORMATS:
        _write_tiff(p, v)
    elif suf == ".npy":
        # suffix: NumPy appends a second one to a temporary name ending in ".NPY" and leaves it empty
        defs_io.atomic_write(p, lambda tmp: np.save(tmp, v), suffix=".npy")
    elif suf == ".npz":
        defs_io.atomic_write(p, lambda tmp: np.savez(tmp, volume=v), suffix=".npz")
    elif suf in DICOM_FORMATS:
        raise ValueError("%s: DICOM series writing is out of scope for write_volume — "
                         "write NIfTI / NRRD / MetaImage instead" % p)
    elif suf in (".raw", ".vol", ".img"):
        raise ValueError("%s: headerless raw writing is out of scope (dimensions would be "
                         "lost) — write NIfTI / NRRD / MetaImage / .npy instead" % p)
    else:
        raise ValueError("unsupported write format %r for %s — write_volume handles "
                         ".nii/.nii.gz/.nrrd/.nhdr/.mha/.mhd/.hdr, .tif/.tiff, .npy, .npz"
                         % (suf, p))
