# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Run an operator or a pipeline on an image that does not fit in memory.

:func:`run_tiled` reads overlapping rectangles, runs the registered operators on them and writes the parts
without the overlap. The result has the same bits as ``fullseye.run_pipeline`` on the whole image, or the call is
refused with :class:`TilingError` before anything is written.

Which operator may run in tiles is data (``tile_data.py``), measured by ``tools/measure_tiling.py``, which the tests
run again. An operator without an entry there is refused: a new operator cannot run in tiles before it is measured.

``exact``     a result pixel depends on input pixels up to a fixed distance (the reach); one pass.
``two_pass``  the same once some numbers of the whole image (maximum, mean, histogram ...) are known. They are
              collected first, one pass each (``tilestat.py``).

:func:`volops.vol_tiled_map` is the counterpart for a volume in memory; it trusts the overlap the caller states.
"""
from __future__ import annotations

import math
import os
import tempfile
from defs_io import _open_temporary
import threading
import warnings
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

import numpy as np

import backend_safe as _bs
import ops as _ops
import tilestat as _ts
from fslib import FsValueError
from lazy_scipy import ndimage
from tile_data import REASONS, TILE_CLASSES

__all__ = ["run_tiled", "tile_info", "TilingError"]

#: Part of ``memory_limit`` that is planned for arrays. The rest covers what NumPy and SciPy allocate besides.
_PLANNED = 0.6
_MAX_CORE = 2048              # larger tiles only cost cache misses


class TilingError(ValueError):
    """The request cannot be done in tiles with the exact result (the message says why)."""


# ---- classification ------------------------------------------------------------------------------ #
def _module_of(name):
    """The module whose implementation of *name* is registered (a backend may replace a core operator)."""
    return _ops.OP_MODULE.get(name, "?")


def tile_info(name: str) -> dict:
    """How operator *name* behaves in :func:`run_tiled`.

    ``tile_class`` is ``"exact"`` (one pass), ``"two_pass"`` (needs numbers of the whole image first) or ``"refused"``;
    ``reason`` says why it is refused and what to use instead (else ``None``). ``reach``: how many pixels away an input
    pixel can still change the result, the largest over all ``a`` and ``b``. ``statistics``: number of whole-image
    numbers, one extra pass each. ``strips``: the tiles are full-width strips, because running sums go from one to the
    next. ``align``: tiles start at multiples of it. ``work``: bytes of work memory per pixel.
    """
    import api
    op = api._resolve(name)
    row = TILE_CLASSES.get(op.name)
    if row is None:
        flat = op.in_kind in ("image", "region") and op.out_kind in ("image", "region")
        row = ("refused", "unmeasured" if flat else "sort")
    elif row[0] != "refused" and row[7] != _module_of(op.name):
        row = ("refused", "unmeasured")
    if row[0] == "refused":
        return dict(name=op.name, tile_class="refused", reach=None, statistics=None, strips=0, align=1, work=None,
                    wraps=False, reason=REASONS[row[1]])
    cls, reach, align, stats, strips, wraps, work, _ = row
    return dict(name=op.name, tile_class=cls, reach=reach, statistics=stats, strips=strips, align=align, work=work,
                wraps=bool(wraps), reason=None)


# ---- sources and sinks: rectangles only, never the whole image -------------------------------------- #
class _File:
    """An open binary file that several threads read and write at given positions."""

    def __init__(self, file):
        self.file, self.lock = file, threading.Lock()

    def load(self, pos, array):
        view = memoryview(array).cast("B")
        with self.lock:
            self.file.seek(pos)
            while len(view):
                n = self.file.readinto(view)
                if not n:
                    raise OSError("run_tiled: the image file ends early")
                view = view[n:]
        return array

    def store(self, pos, array):
        view = memoryview(array).cast("B")
        with self.lock:
            self.file.seek(pos)
            while len(view):
                view = view[self.file.write(view):]

    def close(self):
        self.file.close()


class _Raw:
    """(H, W) or (H, W, C) pixels stored row after row in a file."""

    def __init__(self, file, offset, shape, dtype):
        self.file, self.offset, self.shape = _File(file), int(offset), tuple(shape)
        self.stored = np.dtype(dtype)
        self.dtype = self.stored.newbyteorder("=")
        self.pixel = self.stored.itemsize * math.prod(self.shape[2:])

    def _pieces(self, y0, x0, block):
        """``(position, contiguous part)``: whole rows in one piece, else row by row."""
        W = self.shape[1]
        rows = [block] if block.shape[1] == W else block
        for i, part in enumerate(rows):
            yield self.offset + ((y0 + i) * W + x0) * self.pixel, part

    def read(self, y0, y1, x0, x1):
        # Read as bytes: a buffer of a foreign byte order cannot be cast.
        block = np.empty((y1 - y0, x1 - x0, self.pixel), np.uint8)
        for pos, part in self._pieces(y0, x0, block):
            self.file.load(pos, part)
        return block.view(self.stored).reshape((y1 - y0, x1 - x0) + self.shape[2:]).astype(self.dtype, copy=False)

    def write(self, y0, x0, block):
        for pos, part in self._pieces(y0, x0, np.ascontiguousarray(block)):
            self.file.store(pos, part)

    def close(self):
        self.file.close()


class _Array:
    """A NumPy array, or anything else with ``shape``, ``dtype`` and ``[y0:y1, x0:x1]`` (zarr, h5py ...)."""

    def __init__(self, array):
        self.array, self.shape, self.dtype = array, tuple(array.shape), np.dtype(array.dtype)
        self.lock = threading.Lock()                 # h5py and others are not made for several threads

    def read(self, y0, y1, x0, x1):
        with self.lock:
            part = self.array[y0:y1, x0:x1]
        if np.ma.is_masked(part):                    # netCDF4 and others return masked arrays
            raise FsValueError("run_tiled: the input has masked values. The operators do not know masks and would use the "
                               "hidden values; fill them with a value of your choice first")
        return np.array(part, self.dtype.newbyteorder("="), subok=False)

    def write(self, y0, x0, block):
        with self.lock:
            self.array[y0:y0 + block.shape[0], x0:x0 + block.shape[1]] = block

    def close(self):
        if hasattr(self.array, "flush"):
            self.array.flush()


class _TiffSegments:
    """First page of a TIFF, decoded one strip or tile at a time; the last ones are kept."""

    def __init__(self, tif, page):
        self.tif, self.page, self.lock = tif, page, threading.Lock()
        self.shape, self.dtype = tuple(page.shape), np.dtype(page.dtype).newbyteorder("=")
        self.seg = ((page.tilelength, page.tilewidth) if page.is_tiled
                    else (min(page.rowsperstrip, page.shape[0]), page.shape[1]))
        self.segment_bytes = math.prod(self.seg + self.shape[2:]) * self.dtype.itemsize
        self.cache, self.cache_max = {}, 1

    def _segment(self, index):
        if index not in self.cache:
            page = self.page
            while len(self.cache) >= self.cache_max:
                self.cache.pop(next(iter(self.cache)))
            data, n = None, page.databytecounts[index]
            if n:
                self.tif.filehandle.seek(page.dataoffsets[index])
                data = self.tif.filehandle.read(n)
            seg = page.decode(data, index, **({} if page.jpegtables is None else {"jpegtables": page.jpegtables}))[0]
            if seg is None:                          # a sparse segment holds the no-data value
                seg = np.full((1,) + self.seg + (math.prod(self.shape[2:]),), page.nodata, self.dtype)
            self.cache[index] = seg.reshape(seg.shape[1:3] + self.shape[2:])
        return self.cache[index]

    def read(self, y0, y1, x0, x1):
        out = np.empty((y1 - y0, x1 - x0) + self.shape[2:], self.dtype)
        sh, sw = self.seg
        across = -(-self.shape[1] // sw)
        with self.lock:
            for r in range(y0 // sh, -(-y1 // sh)):
                for c in range(x0 // sw, -(-x1 // sw)):
                    a0, a1 = max(y0, r * sh), min(y1, (r + 1) * sh)
                    b0, b1 = max(x0, c * sw), min(x1, (c + 1) * sw)
                    out[a0 - y0:a1 - y0, b0 - x0:b1 - x0] = \
                        self._segment(r * across + c)[a0 - r * sh:a1 - r * sh, b0 - c * sw:b1 - c * sw]
        return out

    def close(self):
        self.cache.clear()
        self.tif.close()


def _open_tiff(path):
    import tifffile
    tif = tifffile.TiffFile(path)
    try:
        page = tif.pages[0]
        if len(tif.pages) > 1:
            raise TilingError("run_tiled: %s has %d pages; pass one of them, e.g. as a memmap" % (path, len(tif.pages)))
        if page.photometric not in (1, 2) or page.planarconfig != 1 or len(page.shape) not in (2, 3):
            raise TilingError("run_tiled: %s is not a plain grey (0 = black) or RGB image with the channels last "
                              "(photometric %s, shape %s)" % (path, page.photometric, page.shape))
        if not page.is_memmappable:
            return _TiffSegments(tif, page)
        raw = _Raw(open(path, "rb", buffering=0), page.dataoffsets[0], page.shape, page.dtype.newbyteorder(tif.byteorder))
    except BaseException:
        tif.close()
        raise
    tif.close()
    return raw


def _open_npy(path):
    file = open(path, "rb", buffering=0)
    try:
        version = np.lib.format.read_magic(file)
        read = np.lib.format.read_array_header_1_0 if version == (1, 0) else np.lib.format.read_array_header_2_0
        shape, fortran, dtype = read(file)
        if dtype.hasobject or (fortran and len(shape) > 1):
            raise TilingError("run_tiled: %s holds %s; save it in C order as numbers"
                              % (path, "Python objects" if dtype.hasobject else "columns first (Fortran order)"))
        return _Raw(file, file.tell(), shape, dtype)
    except BaseException:
        file.close()
        raise


def _suffix(path):
    return os.path.splitext(os.fspath(path))[1].lower()


def _is_path(x):
    return isinstance(x, (str, os.PathLike))


def _open_source(source):
    if _is_path(source):
        ext = _suffix(source)
        if ext not in (".tif", ".tiff", ".npy"):
            raise TilingError("run_tiled: only .tif, .tiff and .npy files can be read in parts, got %r. Convert the file, "
                              "or pass an array-like that reads parts (np.memmap, zarr, h5py)" % os.fspath(source))
        return _open_npy(source) if ext == ".npy" else _open_tiff(source)
    if not all(hasattr(source, k) for k in ("shape", "dtype", "__getitem__")):
        raise TypeError("run_tiled: source must be a .tif / .npy path or an array (NumPy, memmap, zarr, h5py), got %s"
                        % type(source).__name__)
    return _Array(source)


class _Output:
    """The place of the result. A file gets its name only when it is complete."""

    def __init__(self, out, shape, dtype):
        self.path = self.temp = None
        if out is None:
            out = np.empty(shape, dtype)
        self.result = out
        if not _is_path(out):
            if tuple(out.shape) != shape:
                raise TilingError("run_tiled: out has shape %s, the result has %s" % (tuple(out.shape), shape))
            self.sink = _Array(out)
            return
        self.path = os.fspath(out)
        folder, name = os.path.split(os.path.abspath(self.path))
        fd, self.temp = _open_temporary(prefix=name + ".", suffix=".partial", dir=folder)
        os.close(fd)
        try:
            if _suffix(out) == ".npy":
                with open(self.temp, "wb") as f:
                    np.lib.format.write_array_header_1_0(f, dict(descr=np.lib.format.dtype_to_descr(dtype),
                                                                 fortran_order=False, shape=shape))
                    offset = f.tell()
                    f.truncate(offset + math.prod(shape) * dtype.itemsize)
            else:
                import tifffile
                alpha = {"extrasamples": ["unassalpha"]} if shape[2:] == (4,) else {}
                mm = tifffile.memmap(self.temp, shape=shape, dtype=dtype, metadata=None,
                                     photometric="rgb" if len(shape) == 3 else "minisblack", **alpha)
                offset = mm.offset
                mm._mmap.close()
            self.sink = _Raw(open(self.temp, "r+b", buffering=0), offset, shape, dtype)
        except BaseException:
            os.unlink(self.temp)
            raise

    def finish(self, before_publish=None):
        self.sink.close()
        if self.temp is not None:
            if before_publish is not None:
                before_publish()
            os.replace(self.temp, self.path)

    def discard(self):
        if self.temp is not None:
            self.sink.close()
            os.unlink(self.temp)


def _reach(array, shape):
    """What ``array[...]`` covers in memory: a NumPy array over it, or None if the parts it returns are copies."""
    if isinstance(array, np.ndarray):
        return array
    if not hasattr(array, "__getitem__") or len(shape) < 2 or 0 in shape:
        return None
    try:
        first, down, right = (array[y:y + 1, x:x + 1] for y, x in ((0, 0), (shape[0] - 1, 0), (0, shape[1] - 1)))
    except Exception:                                # noqa: BLE001 - an output need not be readable
        return None
    if not all(isinstance(v, np.ndarray) and not v.flags.owndata and v.size for v in (first, down, right)):
        return None
    at = [v.__array_interface__["data"][0] for v in (first, down, right)]
    steps = [(a - at[0]) // max(n - 1, 1) for a, n in zip(at[1:], shape)]
    return np.lib.stride_tricks.as_strided(first, tuple(shape[:2]) + first.shape[2:], (*steps, *first.strides[2:]),
                                           writeable=False)


def _overlap(a, b):
    try:
        return np.shares_memory(a, b, max_work=10**6)
    except np.exceptions.TooHardError:
        return True


def _same_store(a, b, depth=3):
    """True if two array-likes are one: the same object, equal handles (h5py, zarr) or wrappers alike around the same."""
    if a is b:
        return True
    if isinstance(a, np.ndarray) and isinstance(b, np.ndarray):
        return a.size > 0 and _overlap(a, b)
    if type(a) is not type(b):
        return False
    try:
        if bool(a == b) is True:
            return True
    except Exception:                                # noqa: BLE001 - "==" may mean anything here
        pass
    mine, other = getattr(a, "__dict__", None), getattr(b, "__dict__", None)
    if not depth or not mine or not other or mine.keys() != other.keys():
        return False
    lock = (type(threading.Lock()), type(threading.RLock()))
    return all(isinstance(v, lock) or _same_store(v, other[k], depth - 1) for k, v in mine.items())


def _aliased(source, out):
    """True if a write to *out* can change what is read from *source*."""
    if _same_store(source, out):
        return True
    a, b = _reach(source, getattr(source, "shape", ())), _reach(out, getattr(out, "shape", ()))
    if a is not None and b is not None:
        return _overlap(a, b)
    # One of them hands out copies: look at the arrays that it holds.
    def held(x, seen):
        return [seen] if seen is not None else [v for v in getattr(x, "__dict__", {}).values() if isinstance(v, np.ndarray)]
    if (a is None) != (b is None):
        return any(_overlap(v, w) for v in held(source, a) for w in held(out, b))
    return False


def _file_of(x):
    """The file behind a path, a memmap, or a view or wrapper of one; else None."""
    if _is_path(x):
        return os.fspath(x)
    for _ in range(64):                              # np.asarray(memmap) knows its file only by its base
        if x is None or _is_path(getattr(x, "filename", None)):
            break
        inner = [v for v in getattr(x, "__dict__", {}).values() if isinstance(v, np.ndarray)]
        x = x.base if isinstance(x, np.ndarray) else inner[0] if len(inner) == 1 else None
    return None if x is None else getattr(x, "filename", None)


def _check_output(source, out):
    """Refuse an output that cannot be written or that would change the source, before any work is done."""
    if out is None:
        return
    if _is_path(out):
        if _suffix(out) not in (".tif", ".tiff", ".npy"):
            raise TilingError("run_tiled: only .tif, .tiff and .npy files can be written in parts, got %r" % os.fspath(out))
        if not os.path.isdir(os.path.dirname(os.path.abspath(out))):
            raise FileNotFoundError("run_tiled: the folder of %r does not exist" % os.fspath(out))
    elif not all(hasattr(out, k) for k in ("shape", "dtype", "__setitem__")):
        raise TypeError("run_tiled: out must be a .tif / .npy path or an array, got %s" % type(out).__name__)
    elif isinstance(out, np.ndarray) and not out.flags.writeable:
        raise TilingError("run_tiled: out is read-only")
    if getattr(out, "hardmask", False) and np.ma.is_masked(out):
        raise TilingError("run_tiled: out is a masked array that refuses values where it is masked")
    files = [_file_of(x) for x in (source, out)]
    if (_aliased(source, out)
            or (all(_is_path(f) and os.path.exists(f) for f in files) and os.path.samefile(*files))):
        raise TilingError("run_tiled: out is the source, or shares its memory or file; tiles would read results as input. "
                          "Give another array or file, or none")


# ---- statistics of the whole image ------------------------------------------------------------------ #
def _pairwise_sum(read, start, n, block):
    """Sum of ``read(start, n)`` with the additions in the order of ``np.add.reduce``.

    NumPy halves n (the left half rounded down to a multiple of 8) until 128 values are left. Every node of that
    tree is again a NumPy sum, so the recursion can stop as soon as a node fits in *block* values.
    """
    if n <= block:
        return np.add.reduce(read(start, n))
    half = n // 2
    half -= half % 8
    return _pairwise_sum(read, start, half, block) + _pairwise_sum(read, start + half, n - half, block)


def _temporary(folder):
    return tempfile.TemporaryFile(prefix="fullseye_tiled_", dir=folder, buffering=0)


class _Run:
    """One chain on one channel: the geometry and the statistics found so far."""

    def __init__(self, stages, shape, scratch_dir):
        self.stages, self.shape, self.scratch_dir = stages, shape, scratch_dir
        infos = [tile_info(op.name) for op, _, _ in stages]
        self.strips = any(i["strips"] for i in infos)
        # A tile's result is wrong near its cut edges; each stage widens that zone by its reach. A running sum can only
        # start where its input is valid, so such a stage widens it once more, and again if one sum feeds another.
        self.halo, self.starts = 0, []               # starts: (first level, step, levels) per stage
        for i in infos:
            self.starts.append((self.halo + i["reach"], i["reach"], i["strips"]))
            self.halo += i["reach"] * (1 + i["strips"])
        self.align = math.lcm(*[i["align"] for i in infos])
        self.work = max(i["work"] for i in infos)
        self.values = []                             # [(signature, value)] in the order of the calls
        self.sums, self.slots = None, {}             # file with the running sums at the top of each strip, one row each

    def window(self, lo, hi, n):
        """Rows (or columns) to read for the core ``[lo, hi)``.

        At least 2 * halo + 1, also for a thin tile at the border of the image: some operators need their whole window
        inside the image or shrink it to the size of the image.
        """
        a, b = max(0, lo - self.halo), min(n, hi + self.halo)
        need = min(n, 2 * self.halo + 1)
        a = max(0, min(a, b - need))
        return a - a % self.align, max(b, min(n, a + need))

    def put_sum(self, index, strip, row):
        if self.sums is None:
            self.sums = _File(_temporary(self.scratch_dir))
        slot = self.slots.setdefault((index, strip), len(self.slots))
        self.sums.store(slot * row.nbytes, row)

    def get_sum(self, index, strip):
        slot = self.slots.get((index, strip))
        row = np.empty(self.shape[1])
        return None if slot is None else self.sums.load(slot * row.nbytes, row)


class _Tile:
    """One tile while the operators run on it; ``tilestat`` asks it for the numbers of the whole image."""

    def __init__(self, run, core, rows, cols):
        self.run, self.core, self.rows = run, core, rows
        y0, y1, x0, x1 = core
        self.inner = (slice(y0 - rows[0], y1 - rows[0]), slice(x0 - cols[0], x1 - cols[0]))
        self.shape = (rows[1] - rows[0], cols[1] - cols[0])
        self.k = self.stage = self.sums_in_stage = 0

    def compute(self, v):
        with _ts.active(self):
            for stage, (op, a, b) in enumerate(self.run.stages):
                self.stage, self.sums_in_stage = stage, 0
                with _bs.current_op(op.name), _bs.strict_mode(True):
                    v = _ops.RT[op.name](v, a, b)
        v = np.asarray(v)
        if v.shape != self.shape:
            raise TilingError("run_tiled: %s changed the shape of a tile" % op.name)
        return v[self.inner]

    # -- called by tilestat
    def _next(self, *signature):
        i, self.k = self.k, self.k + 1
        if i == len(self.run.values):
            return i, signature, None, False
        known, value = self.run.values[i]
        if known != signature:
            raise TilingError("run_tiled: tiles asked for different statistics (%r, %r)" % (known, signature))
        return i, signature, value, True

    def _check(self, x, full_width=False):
        if np.shape(x) != self.shape or (full_width and self.shape[1] != self.run.shape[1]):
            raise TilingError("run_tiled: a statistic over shape %s inside a tile of shape %s" % (np.shape(x), self.shape))

    def stat(self, kind, extra, x, reduce):
        _, signature, value, known = self._next(kind, *extra)
        if known:
            return value
        self._check(x)
        core = np.asarray(x)[self.inner]
        raise _ts.Collected(signature, core.astype(np.float64) if reduce is None else reduce(core))

    def running_sum(self, x, size, mode):
        """``uniform_filter1d(x, size, axis=0)`` with the sum carried over from the strip above."""
        i, signature, _, known = self._next("running", size, mode)
        self._check(x, full_width=True)
        H, (p0, p1), half = self.run.shape[0], self.rows, size // 2
        base, step, levels = self.run.starts[self.stage]
        lead = base + step * min(self.sums_in_stage, levels - 1)
        self.sums_in_stage += 1
        first = 0 if p0 <= 0 else p0 + lead                   # first valid row of the image
        state = self.run.get_sum(i, self.core[0])
        low, high = half, size - 1 - half                     # samples before / after the centre
        top, bottom = (low if p0 == 0 else 0), (high if p1 == H else 0)
        if top or bottom:                                     # the image border, as SciPy extends it
            pad = {"reflect": "symmetric", "nearest": "edge", "constant": "constant", "wrap": "wrap"}[mode]
            x = np.pad(x, ((top, bottom), (0, 0)), mode=pad)
        at = first - p0 + top                                 # row *first* in the padded strip
        last = self.shape[0] + top + bottom - high            # one past the last computable row
        if state is None:
            if first > 0:
                raise TilingError("run_tiled: missing running sum")   # strips are visited in order
            state = np.zeros(x.shape[1])
            for r in range(at - low, at + high + 1):
                state = state + x[r]
        acc = np.empty((last - at, x.shape[1]))
        acc[0] = state
        np.subtract(x[at + high + 1:last + high], x[at - low:last - low - 1], out=acc[1:])
        np.add.accumulate(acc, axis=0, out=acc)
        if not known:
            below = self.core[1]
            if below < H:                                     # where the next strip starts to be valid
                q0 = self.run.window(below, min(H, below + self.run.height), H)[0]
                q = 0 if q0 <= 0 else q0 + lead
                self.run.put_sum(i, below, acc[q - first].copy())
            raise _ts.Collected(signature, None)
        out = np.zeros((self.shape[0], x.shape[1]))
        np.divide(acc, size, out=out[first - p0:first - p0 + len(acc)])
        return out

    def row_sum(self, x, size, mode):
        """The horizontal half of ``uniform_filter``: strips hold whole rows, so SciPy's own sum is right."""
        self._check(x, full_width=True)
        return ndimage.uniform_filter1d(x, size, axis=1, mode=mode)


_MERGE = {"max": max, "minmax": lambda a, b: (min(a[0], b[0]), max(a[1], b[1])), "sum": lambda a, b: a + b,
          "running": lambda a, b: None}


def _for_each(items, work, threads):
    """``work(item)`` for all items; an error stops the rest."""
    if threads == 1:
        for x in items:
            work(x)
        return
    with ThreadPoolExecutor(threads) as pool:
        running = set()
        try:
            for x in items:
                if len(running) >= threads:
                    ended, running = wait(running, return_when=FIRST_COMPLETED)
                    for f in ended:
                        f.result()
                running.add(pool.submit(work, x))
            for f in running:
                f.result()
        finally:
            for f in running:
                f.cancel()


def _collect(run, cores, compute, threads, block):
    """Statistics passes until a tile runs through; returns the dtype of the result."""
    H, W = run.shape
    while True:
        try:
            return compute(cores[0]).dtype           # one tile first: it tells which statistic is missing
        except _ts.Collected as c:
            signature = c.signature
        kind, found, lock, image = signature[0], [], threading.Lock(), None
        if kind == "mean":                           # NumPy's sum depends on the order of the pixels: keep them all
            image = _Raw(_temporary(run.scratch_dir), 0, (H, W), np.float64)

        def collect(core):
            try:
                compute(core)
            except _ts.Collected as c:
                if c.signature != signature:
                    raise TilingError("run_tiled: tiles asked for different statistics (%r, %r)"
                                      % (signature, c.signature)) from None
                partial = c.partial
            else:
                raise TilingError("run_tiled: tiles took different paths through the operator")
            if image is not None:
                image.write(core[0], core[2], partial)
                return
            with lock:
                found[:] = [_MERGE[kind](found[0], partial) if found else partial]

        try:
            # A running sum starts from the strip above, so that pass is sequential.
            _for_each(cores, collect, 1 if kind == "running" else threads)
            if image is not None:
                store = np.dtype(signature[1])       # added and divided in the type of the image, as np.mean does
                total = _pairwise_sum(lambda at, n: image.file.load(at * 8, np.empty(n)).astype(store, copy=False),
                                      0, H * W, block)
                found = [float(store.type(float(total) / (H * W)))]
        finally:
            if image is not None:
                image.close()
        run.values.append((signature, found[0]))


# ---- the conversions of the first stage ------------------------------------------------------------- #
def _entry(op, source, channel, coerce, block, from_file):
    """``api._pipeline_entry`` for tiles: what it decides from the whole image is decided here, once."""
    import api
    kind = source.dtype.kind
    region = op.in_kind == "region" and coerce and op.name not in api._LABEL_READING_OPS
    image = op.in_kind in api._DTYPE_CONTRACT_SORTS
    scale, binarise = api._DTYPE_FULL_SCALE.get(source.dtype.name) if image and kind in "iu" else 1.0, False
    if (region and kind != "b") or scale is None:
        lo, hi, two_levels = _scan(op, source, channel, block)
        binarise = region and (lo < 0 or hi > 1 or not two_levels)
        if scale is None:
            scale = 1.0 if lo >= 0 and hi <= 1 else float(np.iinfo(source.dtype).max)
    if image and kind in "bui" and not from_file:    # one entry for the image, not one per tile; a file is simply read so
        how = "bool -> float64 {0,1}" if kind == "b" else "%s -> float64 (/%g)" % (source.dtype, scale)
        _bs.record(op.name, ValueError("dtype_converted: %s; the contract is float64 in [0,1]" % how),
                   op.out_kind, source="input")

    def convert(v):
        if kind == "f" and not np.isfinite(v).all():
            raise FsValueError("%s: input contains NaN or infinity" % op.name)
        if binarise:
            return (v.astype(np.float64) > 0.5).astype(np.float64)
        if image or (region and kind in "bui"):
            v = v.astype(np.float64)
            if scale != 1.0:
                v /= scale
        error = api._check_input_range(v, op)
        if error is not None:
            raise error
        return v
    return convert


def _scan(op, source, channel, block):
    """Minimum and maximum of one channel, and whether it has at most two levels."""
    H, W = source.shape[:2]
    rows, lo, hi, levels = max(1, block // W), math.inf, -math.inf, set()
    for y in range(0, H, rows):
        for x in range(0, W, block):
            v = channel(source.read(y, min(H, y + rows), x, min(W, x + block)))
            mn, mx = v.min(), v.max()
            if not (np.isfinite(mn) and np.isfinite(mx)):
                raise FsValueError("%s: input contains NaN or infinity" % op.name)
            lo, hi = min(lo, mn), max(hi, mx)
            if len(levels) <= 2:
                levels |= {mn, mx} if ((v == mn) | (v == mx)).all() else {mn, mx, None}
    return lo, hi, len(levels) <= 2


# ---- geometry from the memory limit ------------------------------------------------------------------ #
def _geometry(run, per_pixel, budget, memory_limit, threads, tile):
    """``(rows, columns)`` of a tile such that *threads* tiles with their overlap fit into *budget* bytes."""
    H, W = run.shape

    def need(th, tw):
        h = min(H, th + 2 * run.halo + run.align - 1)
        w = W if run.strips else min(W, tw + 2 * run.halo + run.align - 1)
        return h * w * per_pixel * threads

    def fit(n):
        return min(n, H), W if run.strips else min(n, W)

    if tile is not None:
        th, tw = (int(tile),) * 2 if np.ndim(tile) == 0 else (int(t) for t in tile)
        if th < 1 or tw < 1:
            raise TilingError("run_tiled: tile must be positive, got %r" % (tile,))
        size = min(th, H), W if run.strips else min(tw, W)
    else:
        n = _MAX_CORE
        while n > 16 and need(*fit(n)) > budget:
            n = n * 7 // 8
        size = fit(n)
    if need(*size) > budget:
        raise TilingError("run_tiled: memory_limit=%d bytes is too small: tiles of %d x %d with an overlap of %d need about "
                          "%d bytes with %d thread(s)" % ((memory_limit,) + size + (
                              run.halo, memory_limit + (need(*size) - budget) / _PLANNED, threads)))
    return size


# ---- public entry ------------------------------------------------------------------------------------ #
def run_tiled(source, stages, a: float = 0.5, b: float = 0.5, *, out=None, memory_limit: int = 256 * 2**20,
              channel_mode: str | None = None, threads: int = 1, tile=None, coerce: bool = True, scratch_dir=None,
              _before_publish=None):
    """Run one operator or a pipeline on an image that does not fit in memory, tile by tile.

    Use it when the image, or the 8 bytes per pixel and stage of the ordinary call, do not fit. When they fit,
    :func:`run_pipeline` is simpler and does every operator. The result has the same bits as ``run_pipeline(image,
    stages, a, b, channel_mode=channel_mode)`` on the CPU. An operator for which that cannot be done raises
    :class:`TilingError` before anything is written and names an alternative; :func:`tile_info` tells it beforehand.
    In tiles: filters, grey and binary morphology, edges, thresholds, point operations. Not: connected components,
    distances, watersheds, Fourier transforms, geometry.

    *source*: a ``.tif`` or ``.npy`` file (read in parts), or an array-like with ``shape``, ``dtype`` and slicing
    (NumPy array, memmap, zarr, h5py). *stages*: as in :func:`run_pipeline`; one name is one operator. *out*: a ``.tif``
    or ``.npy`` file to write, or an array-like of the size of the result; ``None`` returns an array, which must fit in
    *memory_limit*. The result is float64, 8 bytes per pixel; an *out* array of another dtype is accepted if it holds
    every value exactly (``uint8`` for a region). An output file gets its name only when it is complete: after an error
    the old file, if any, is still there. An *out* array is incomplete after an error.

    *memory_limit*: bytes that this call may add to the process, over all *threads*; arrays that you pass in are not
    counted. *tile*: size ``n`` or ``(rows, columns)`` instead of the largest that fits. *scratch_dir*: folder for
    temporary files (8 bytes per pixel, for operators that need the mean of the image).

    ``channel_mode="split"`` runs every colour channel by itself, as in :func:`apply`. Without it only grey images are
    accepted. ``b > 5/6`` gives ``gaussian``, ``median`` and ``mean_box`` a periodic border, which is refused here.
    A stage that would fall back to a substitute result raises, as with ``on_error="raise"``.
    """
    import api
    memory_limit, threads = int(memory_limit), int(threads)
    if threads < 1:
        raise TilingError("run_tiled: threads must be at least 1, got %d" % threads)
    split = api._check_channel_mode(channel_mode)
    chain = []
    for name, sa, sb in api._normalise_stages(None, stages, a, b):
        op = api._resolve(name)
        sa, sb = api._check_call_args(source, op.name, sa, sb, "raise")
        info = tile_info(op.name)
        reason = info["reason"]
        if info["wraps"] and _ops._border(sb) == "wrap":
            reason = "b=%g gives it a periodic border: the left edge reads the right edge. Instead: b <= 0.8" % sb
        if reason:
            raise TilingError("run_tiled: %s cannot run in tiles: %s" % (op.name, reason))
        chain.append((op, sa, sb))
    if not chain:
        raise TilingError("run_tiled: no stage given")
    api._check_chain_sorts([c[0] for c in chain], where="run_tiled")
    api._refuse_masked(source, "run_tiled")
    _check_output(source, out)
    src = _open_source(source)
    try:
        return _run(src, _is_path(source), chain, out, memory_limit, split, threads, tile, coerce, scratch_dir, _before_publish)
    finally:
        if _is_path(source):
            src.close()


def _run(src, from_file, chain, out, memory_limit, split, threads, tile, coerce, scratch_dir, before_publish):
    import api
    shape, ops_ = src.shape, [op for op, _, _ in chain]
    if src.dtype.kind not in "buif":
        raise TypeError("run_tiled: op %r expects a real numeric image, got dtype %s" % (ops_[0].name, src.dtype))
    if len(shape) != 2 and not split:
        raise TilingError("run_tiled: expected a grey image (H, W), got shape %s; channel_mode='split' runs every colour "
                          "channel by itself" % (shape,))
    if 0 in shape:
        raise TilingError("run_tiled: the image is empty %s" % (shape,))
    alpha = api._check_split(shape, ops_) if split else False
    H, W = shape[:2]
    count = shape[2] if len(shape) == 3 else 1
    # What is left for tiles: the result in memory and the decoded TIFF segments are paid first.
    budget = memory_limit * _PLANNED - (H * W * count * 8 if out is None else 0)
    if budget < memory_limit * _PLANNED / 2:
        raise TilingError("run_tiled: the result (%s) does not fit in memory_limit; give out= (a .tif or .npy file, or "
                          "an array on disk)" % " x ".join(map(str, shape)))
    if isinstance(src, _TiffSegments):
        if src.segment_bytes > budget / 4:
            raise TilingError("run_tiled: one strip or tile of the TIFF decodes to %.0f MiB, too much for memory_limit; raise "
                              "the limit or rewrite the file with smaller strips or tiles" % (src.segment_bytes / 2**20))
        src.cache_max = max(1, int(budget / 8 // src.segment_bytes))
        budget -= (src.cache_max + 2) * src.segment_bytes    # one more segment is alive, compressed and decoded
    block = max(1024, int(memory_limit * _PLANNED / 64))     # pixels per sequential read
    runs = [_Run(chain, (H, W), scratch_dir) for _ in range(count - alpha)]
    run = runs[0]
    th, tw = _geometry(run, src.dtype.itemsize * count + 8 * count + run.work + 24 * run.strips, budget, memory_limit,
                       threads, tile)
    cores = [(y, min(H, y + th), x, min(W, x + tw)) for y in range(0, H, th) for x in range(0, W, tw)]

    def pick(c):
        return (lambda v: v) if len(shape) == 2 else (lambda v: v[..., c])

    output = None
    try:
        entries = [_entry(ops_[0], src, pick(c), coerce, block, from_file) for c in range(len(runs))]
        if alpha:                                    # not processed, only brought to the scale of the result
            entries.append(_entry(ops_[0], src, pick(3), False, block, True))

        def compute(core, channels):
            """The results of *channels* on *core*, and the alpha of that part if there is one."""
            rows, cols = run.window(*core[:2], H), run.window(*core[2:], W)
            v, results = src.read(*rows, *cols), []
            for c in channels:
                t = _Tile(runs[c], core, rows, cols)
                results.append(t.compute(entries[c](np.ascontiguousarray(pick(c)(v)))))
            if alpha and len(channels) == len(runs):
                results.append(entries[3](pick(3)(v[t.inner])))
            return results

        for c, r in enumerate(runs):
            r.height = th
        dtype = np.result_type(*[_collect(r, cores, lambda core, c=c: compute(core, [c])[0], threads, block)
                                 for c, r in enumerate(runs)])
        output = _Output(out, shape, dtype)
        target = output.sink.dtype

        def write(core):
            results = compute(core, range(len(runs)))
            part = results[0] if len(shape) == 2 else np.stack(results, axis=-1)
            if part.dtype != target:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", RuntimeWarning)
                    cast = part.astype(target)
                if not np.array_equal(cast, part):
                    raise TilingError("run_tiled: out has dtype %s, which cannot hold the %s result exactly"
                                      % (target, part.dtype))
                part = cast
            output.sink.write(core[0], core[2], part)

        _for_each(cores, write, threads)
        output.finish(before_publish)
        return output.result
    except BaseException:
        if output is not None:
            output.discard()
        raise
    finally:
        for r in runs:
            if r.sums is not None:
                r.sums.close()
