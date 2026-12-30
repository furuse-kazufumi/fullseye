# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Read moving pictures frame by frame: video files, animated pictures, image sequences, stacks of numbers. No Qt.

Every reader has the same few things: ``count``, ``times`` (seconds of each frame, from 0), ``duration``, ``size`` (width, height, upright),
``kind`` (type of the numbers), ``note`` and ``read(n, cancelled)``. ``read(n)`` returns exactly frame *n* in the order in which the frames are
shown, also with a variable frame rate. OpenCV alone cannot do that: it computes the position from the mean rate, and with a variable
rate frame 150 may be frame 175. Therefore the times of all frames come from the file itself (:func:`mp4_index`: only the table of an MP4
or MOV; :func:`packet_index`: the packets, without decoding), a seek is checked by the time of the picture that really came, and corrected.
"""
from __future__ import annotations

import glob
import math
import os
import re
import struct
import subprocess
import sys
import time

import numpy as np

from fullseye_view_kinds import _guarded, _name_to_read

VIDEO = (".mp4", ".mov", ".m4v", ".3gp", ".avi", ".mkv", ".webm", ".mpg", ".mpeg", ".ts", ".mts", ".m2ts", ".wmv", ".flv", ".ogv", ".mjpeg", ".mjpg")
BOXED = (".mp4", ".mov", ".m4v", ".3gp")                         # ISO base media: the table of the frames can be read directly
MOVING = (".gif", ".webp", ".tif", ".tiff", ".png", ".apng")     # may hold several pictures
STILL = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".npy", ".pgm", ".ppm")
STILL_RATE = 10.0                                                # pictures per second when the source does not say it
MAX_FRAMES = 20_000_000
INSTALL = "pip install opencv-python-headless, or: pip install imageio imageio-ffmpeg"


class Cancelled(Exception):
    """A newer request makes this one useless."""


def _never():
    return False


def _cv2():
    """OpenCV when it is installed (``FULLSEYE_VIDEO_READER=ffmpeg`` or ``none`` leaves it out for reading files)."""
    try:
        import cv2
        return cv2
    except ImportError:
        return None


def ffmpeg_program():
    """The ffmpeg that comes with imageio, else one on the PATH, else ``None``."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:                                            # noqa: BLE001 - not installed, or installed without its program
        from backend_safe import which_outside_cwd
        return which_outside_cwd("ffmpeg")


def missing():
    """What reads video files here, and what is missing: ``(name or None, sentence)``."""
    asked = os.environ.get("FULLSEYE_VIDEO_READER", "").strip().lower()
    if asked in ("", "opencv", "cv2") and _cv2() is not None:
        return "opencv", ""
    if asked in ("", "ffmpeg", "imageio") and ffmpeg_program():
        return "ffmpeg", ""
    return None, ("video files need OpenCV or imageio with ffmpeg, and neither is installed. %s. Animated GIF, WebP and TIFF, "
                  "image sequences and arrays work without them" % INSTALL)


# --------------------------------------------------------------------------- #
# what a video file is
# --------------------------------------------------------------------------- #
_HEAD = 1 << 20                                                  # as many bytes as FFmpeg looks at to tell the format
_BOX = (b"ftyp", b"moov", b"mdat", b"free", b"skip", b"wide", b"pnot", b"uuid", b"styp", b"moof", b"sidx")
_MARKS = (b"\x1a\x45\xdf\xa3",                                  # Matroska, WebM
          b"\x30\x26\xb2\x75\x8e\x66\xcf\x11", b"FLV\x01", b"OggS\x00",                # WMV, Flash, Ogg
          b"\x00\x00\x01", b"\x00\x00\x00\x01",                # MPEG program and elementary streams, H.264, H.265
          b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF8")      # Motion JPEG, pictures
_TEXT = bytes(range(32, 127)) + b"\t\r\n"


def _holds_video(head, size):
    """Does a file of *size* bytes that begins with *head* hold the pictures themselves? Known by the mark of the container alone.

    Everything else is refused, and so are all formats that only list other files or addresses: they are text."""
    if head[:3] == b"ID3" or re.search(rb"(?:^|\n)\r?c=IN IP", head):    # FFmpeg looks behind an ID3 tag, and for a session description in every line
        return False
    if head[4:8] in _BOX:
        length = int.from_bytes(head[:4], "big")
        return length < 2 or 8 <= length <= size
    if head[:4] == b"RIFF":
        return head[8:12] in (b"AVI ", b"AVIX", b"AVI\x19", b"AMV ", b"CDXA")
    if head.startswith(_MARKS):
        return True
    rest = head.lstrip(b"\x00")
    if len(head) - len(rest) >= 2 and rest[:2] in (b"\x01\xba", b"\x01\xb3"):         # MPEG behind a filling of zeros
        return True
    return _in_packets(head, size)


def _binary(part):
    return any(b < 32 and b not in b"\t\r\n" for b in part)      # text, XML too, has none of these


def _in_packets(head, size):
    """An MPEG transport stream: the mark 0x47 at the start of every packet. A recording may begin in the middle of a packet."""
    for step, first in ((188, 0), (192, 4), (204, 0)):
        marks = head[first:first + 12 * step:step]
        if len(marks) >= min(3, max(1, size // step)) and not marks.strip(b"G"):
            return _binary(head[:4 * step])
    if not head[:7].translate(None, _TEXT) or head[:4] == b"MLVI":        # the rest of a packet stands first: no word may, as every list has one there
        return False
    for step in (188, 192, 204):
        for first in range(min(step, len(head))):
            marks, kinds = head[first:first + 64 * step:step], head[first + 3:first + 64 * step:step]
            if head[first] == 71 and len(marks) >= 5 and not marks.strip(b"G") and all(k & 0x30 for k in kinds):
                return _binary(head[first:first + 4 * step])
    return False


def _film(path, strict=False):
    """The path that a video reader may open. For the MCP server the file must hold the pictures itself: FFmpeg tells the format from the content,
    so that a list of other files opens them, whatever its own name is. *strict*: the server has sent the film to this process, which holds the
    windows. For a person everything is as it was."""
    if not (strict or _guarded()):
        return path
    path = _name_to_read(path)
    with open(path, "rb") as file:
        head, size = file.read(_HEAD), os.fstat(file.fileno()).st_size
    numbered = "%" in str(path) and not str(path).lower().endswith(VIDEO[:-2])     # FFmpeg reads pic%03d.jpg as a row of files
    if numbered or not _holds_video(head, size):
        raise ValueError("%s is no video file that is read here: it does not begin like %s" % (os.path.basename(path), "MP4, MOV, AVI, MKV, WebM, MPEG, WMV, "
                         "FLV, Ogg or Motion JPEG" + (", or its name has a % in it" if numbered else "")))
    return path


# --------------------------------------------------------------------------- #
# the times of the frames
# --------------------------------------------------------------------------- #
def _finds_frames(path):
    """Does the container lead ffmpeg to the frame of a given time? MP4, MOV, Matroska and WebM do. In a transport stream, for example, ffmpeg begins
    at some later key frame and does not say so: there the frames are counted from the beginning, which is slower."""
    with open(path, "rb") as file:
        head = file.read(8)
    return head[4:] in _BOX or head[:4] == _MARKS[0]


def _boxes(data, start=0, end=None):
    end = len(data) if end is None else end
    while start + 8 <= end:
        size, name = struct.unpack_from(">I4s", data, start)
        head = 8
        if size == 1 and start + 16 <= end:
            size, head = struct.unpack_from(">Q", data, start + 8)[0], 16
        elif size == 0:
            size = end - start
        if size < head or start + size > end:
            return
        yield name, start + head, start + size
        start += size


def _child(data, span, *names):
    for name in names:
        span = next(((a, b) for n, a, b in _boxes(data, *span) if n == name), None)
        if span is None:
            return None
    return span


def _movie_table(path):
    with open(path, "rb") as file:
        end, at = os.fstat(file.fileno()).st_size, 0
        while at + 8 <= end:
            file.seek(at)
            head = file.read(16)
            if len(head) < 8:
                return None
            size, name = struct.unpack(">I4s", head[:8])
            skip = 8
            if size == 1 and len(head) == 16:
                size, skip = struct.unpack(">Q", head[8:])[0], 16
            elif size == 0:
                size = end - at
            if size < skip or not name.strip().isalnum() and at == 0:
                return None
            if name == b"moov":
                if size > 512 << 20:
                    return None
                file.seek(at + skip)
                return file.read(size - skip)
            at += size
    return None


def mp4_index(path):
    """``{"times", "keys", "turn"}`` from the table of an MP4 or MOV, or ``None`` when it has none that is complete (fragments, damage).

    Reads a few MB also for a film of hours. *times*: seconds in the order of showing, from 0; *keys*: frames that can be decoded alone;
    *turn*: degrees clockwise by which the pictures must be turned to stand upright (the rotation flag of phones)."""
    try:
        data = _movie_table(path)
        if data is None or _child(data, (0, len(data)), b"mvex") is not None:
            return None
        found = [t for n, a, b in _boxes(data) if n == b"trak" for t in [_track(data, (a, b))] if t]
    except (OSError, struct.error, ValueError, IndexError, MemoryError):
        return None
    return max(found, key=lambda t: len(t["times"]), default=None)


def _track(data, trak):
    handler = _child(data, trak, b"mdia", b"hdlr")
    if handler is None or data[handler[0] + 8:handler[0] + 12] != b"vide":
        return None
    movie = _child(data, (0, len(data)), b"mvhd")[0]
    movie_rate = struct.unpack_from(">I", data, movie + (20 if data[movie] == 1 else 12))[0]
    media = _child(data, trak, b"mdia", b"mdhd")[0]
    rate = struct.unpack_from(">I", data, media + (20 if data[media] == 1 else 12))[0]
    table = _child(data, trak, b"mdia", b"minf", b"stbl")

    def numbers(name, columns, skip=8, kind=">i8"):
        span = _child(data, table, name)
        if span is None:
            return None
        count = struct.unpack_from(">I", data, span[0] + skip - 4)[0]
        if count * columns * 4 > span[1] - span[0] - skip:
            raise ValueError("damaged table")
        return np.frombuffer(data, ">u4", count * columns, span[0] + skip).reshape(count, columns).astype(np.int64)
    steps = numbers(b"stts", 2)
    if steps is None or not len(steps) or not rate:
        return None
    count = int(steps[:, 0].sum())
    if not 0 < count <= MAX_FRAMES:
        return None
    lengths = np.repeat(steps[:, 1], steps[:, 0])
    stamps = np.concatenate(([0], np.cumsum(lengths)[:-1]))
    shifts = numbers(b"ctts", 2)
    if shifts is not None and len(shifts):
        shift = np.repeat(np.where(shifts[:, 1] >= 1 << 31, shifts[:, 1] - (1 << 32), shifts[:, 1]), shifts[:, 0])
        stamps[:len(shift)] += shift[:count]
    first, last = None, None
    edits = _child(data, trak, b"edts", b"elst")
    if edits is not None:
        wide, number = data[edits[0]] == 1, struct.unpack_from(">I", data, edits[0] + 4)[0]
        form = ">Qq" if wide else ">Ii"
        step = struct.calcsize(form) + 4
        parts = [struct.unpack_from(form, data, edits[0] + 8 + i * step) for i in range(number)]
        parts = [p for p in parts if p[1] >= 0]                  # an empty edit only shifts the whole film
        if len(parts) > 1:
            return None                                          # cut without copying: the packets tell the truth
        if parts:
            first = parts[0][1]
            last = first + parts[0][0] * rate / movie_rate if parts[0][0] and movie_rate else None
    order = np.argsort(stamps, kind="stable")
    keys = numbers(b"stss", 1)
    key = np.ones(count, bool) if keys is None else np.isin(np.arange(1, count + 1), keys[:, 0])
    shown, key = stamps[order], key[order]
    good = np.ones(count, bool)
    if first is not None:
        good &= shown >= first
        if last is not None:
            good &= shown < last
    if not good.any():
        return None
    shown, key = shown[good], key[good]
    head = _child(data, trak, b"tkhd")[0]
    matrix = struct.unpack_from(">4i", data, head + (52 if data[head] == 1 else 40)), struct.unpack_from(">2i", data, head + (52 if data[head] == 1 else 40) + 12)
    a, b = matrix[0][0], matrix[0][1]
    turn = int(round(math.degrees(math.atan2(b, a)) / 90.0)) * 90 % 360 if a or b else 0
    length = float(lengths[order][good][-1])                     # the last frame may stay longer than the others
    if length <= 0:
        length = float(np.median(np.diff(shown))) if len(shown) > 1 else 1.0
    end = float(shown[-1]) + max(length, 1.0)
    if last is not None and abs(last - end) > rate / movie_rate:  # the edit list says it, too, in coarser steps: only a true difference counts
        end = max(last, float(shown[-1]) + 1.0)
    return {"times": (shown - shown[0]) / rate, "keys": np.flatnonzero(key), "turn": turn, "duration": (end - float(shown[0])) / rate}


def _from_stamps(stamps, key, lengths=None):
    """*lengths*: seconds of each packet, 0 where the file does not say it; only that of the last frame is needed."""
    stamps = np.asarray(stamps, np.float64)
    order = np.argsort(stamps, kind="stable")
    times = stamps[order] - stamps[order[0]]
    if len(times) > 1 and not np.all(np.diff(times) > 0):        # no usable times in the file: a constant rate takes their place
        return None
    length = float(lengths[order[-1]]) if lengths is not None else 0.0
    if length <= 0:
        length = float(np.median(np.diff(times))) if len(times) > 1 else 1 / STILL_RATE
    return {"times": times, "keys": np.flatnonzero(np.asarray(key, bool)[order]), "turn": 0, "duration": float(times[-1]) + length}


def packet_index(path, cancelled=_never, strict=False):
    """As :func:`mp4_index` for every other container: OpenCV hands out the packets with their times, nothing is decoded."""
    cv2 = _cv2()
    film = cv2.VideoCapture(_film(path, strict), cv2.CAP_FFMPEG)
    try:
        if not film.isOpened() or not film.set(cv2.CAP_PROP_FORMAT, -1):
            return None
        stamps, key = [], []
        while film.grab():
            if len(stamps) % 256 == 0 and cancelled():
                raise Cancelled
            stamps.append(film.get(cv2.CAP_PROP_POS_MSEC) / 1000.0)
            key.append(film.get(cv2.CAP_PROP_LRF_HAS_KEY_FRAME) > 0)
        return _from_stamps(stamps, key) if stamps else None
    finally:
        film.release()


# --------------------------------------------------------------------------- #
# readers
# --------------------------------------------------------------------------- #
class Reader:
    """What all readers share."""

    count, duration, turn, note, name = 0, 0.0, 0, "", ""
    keys = None
    exact = True                                                 # are ``times`` and ``count`` the true ones, or an estimate until the file is indexed?
    passed = (0, 0.0)                                            # frames that the last read had to go through, and the seconds for it

    def _timing(self, times, duration):
        self.times, self.duration = np.asarray(times, np.float64), float(duration)
        self.count = len(self.times)

    def _constant(self, count, rate):
        rate = rate if rate and math.isfinite(rate) and 0 < rate < 1e6 else STILL_RATE
        self._timing(np.arange(count) / rate, count / rate)

    def _told(self, count, rate, times):
        """The times that the caller gives, else a constant rate."""
        if times is None:
            return self._constant(count, rate)
        times = np.asarray(times, np.float64)
        if times.shape != (count,) or not np.isfinite(times).all() or (np.diff(times) <= 0).any():
            raise ValueError("times needs %d rising numbers in seconds, one for each frame" % count)
        return self._timing(times - times[0], times[-1] - times[0] + (np.median(np.diff(times)) if len(times) > 1 else 1 / STILL_RATE))

    def check(self, n):
        if not 0 <= n < self.count:
            raise IndexError("frame %d does not exist: the frames are 0 to %d" % (n, self.count - 1))

    def close(self):
        pass


class CvReader(Reader):
    """Video files through OpenCV."""

    name = "OpenCV"

    def __init__(self, path, index=True, cancelled=_never, strict=False):
        self.cv2, self.path, self.strict = _cv2(), path, strict
        self._open()
        cv2, film = self.cv2, self.film
        flag = getattr(cv2, "CAP_PROP_ORIENTATION_META", None)
        turn = int(round((film.get(flag) if flag is not None else 0) / 90.0)) * 90 % 360
        width, height = int(film.get(cv2.CAP_PROP_FRAME_WIDTH)), int(film.get(cv2.CAP_PROP_FRAME_HEIGHT))
        told, rate = film.get(cv2.CAP_PROP_FRAME_COUNT), film.get(cv2.CAP_PROP_FPS)
        self.at, self.last, self.start = -1, None, None          # frame decoded last, its picture, the time of frame 0 in the file
        found = mp4_index(path) if path.lower().endswith(BOXED) else None
        self.exact = found is not None
        if found is None and index:
            found = packet_index(path, cancelled, strict)
            self.exact = found is not None
        if found:
            self._timing(found["times"], found["duration"])
            self.keys = found["keys"]
            turn = turn or found["turn"]
        else:
            self._constant(max(1, int(told)) if 0 < told < MAX_FRAMES else 1, rate)
            self.note = "" if not index else "the file does not tell the times of its frames: a constant rate is assumed"
        self.turn = turn
        self.size = (height, width) if turn in (90, 270) else (width, height)
        self.kind = "uint8"

    def _open(self):
        cv2 = self.cv2
        self.film = cv2.VideoCapture(_film(self.path, self.strict), cv2.CAP_FFMPEG)
        if not self.film.isOpened() and not (self.strict or _guarded()):  # the other readers of OpenCV also look for files with similar names
            self.film = cv2.VideoCapture(self.path)
        if not self.film.isOpened():
            raise ValueError("%s cannot be read as a video: OpenCV %s does not know its format, or the file is damaged" % (self.path, cv2.__version__))
        if hasattr(cv2, "CAP_PROP_ORIENTATION_AUTO"):
            self.film.set(cv2.CAP_PROP_ORIENTATION_AUTO, 0)      # turned here, in the same way for every version
        self.at, self.last = -1, None

    def _grab(self):
        """One picture further; ``self.at`` is then the number that the time of this picture has."""
        if not self.film.grab():
            return False
        now = self.film.get(self.cv2.CAP_PROP_POS_MSEC) / 1000.0
        self.last = None
        if not self.exact:                                       # the times are assumed, only counting tells the number
            self.at, self.start = self.at + 1, 0.0
            return True
        if self.start is None:
            self.start = now if self.at == -1 else 0.0
        self.at = self._number(now - self.start)
        return True

    def _number(self, time):
        i = int(np.searchsorted(self.times, time))
        if i > 0 and (i == self.count or time - self.times[i - 1] < self.times[i] - time):
            i -= 1
        return i

    def _forward(self, n, cancelled):
        first, start = self.at, time.perf_counter()
        while self.at < n:
            if cancelled():
                raise Cancelled
            before = self.at
            if not self._grab():
                raise ValueError("frame %d cannot be decoded: the file ends or is damaged after frame %d" % (n, before))
            if self.at < before:                                 # a time that runs backwards: count instead
                self.at = before + 1
        self.passed = (n - first, time.perf_counter() - start)

    def _near(self, n):
        """Is it quicker to go on from here than to jump? A jump begins at the key frame before frame n - 16 (OpenCV wants that)."""
        if self.at > n or not self.exact:
            return self.at <= n
        if self.keys is None or not len(self.keys):
            return n - self.at < 100
        place = int(np.searchsorted(self.keys, max(0, n - 16), side="right")) - 1
        return self.at >= (self.keys[place] if place >= 0 else 0)

    def read(self, n, cancelled=_never):
        self.check(n)
        if self.start is None:
            self._grab() or self._broken()
        if not self._near(n):
            self._jump(n, cancelled)
        self._forward(n, cancelled)
        if self.at != n:                                         # two frames with one time, or a jump that went wrong
            self._open()
            self._forward(n, cancelled)
            if self.at != n:
                raise ValueError("frame %d is missing in the file: the next one is frame %d" % (n, self.at))
        if self.last is None:
            good, picture = self.film.retrieve()
            if not good or picture is None:
                raise ValueError("frame %d cannot be decoded" % n)
            cv2 = self.cv2
            picture = cv2.cvtColor(picture, cv2.COLOR_BGR2RGB if picture.ndim == 3 and picture.shape[2] == 3 else cv2.COLOR_GRAY2RGB)
            how = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(self.turn)
            self.last = picture if how is None else cv2.rotate(picture, how)
        return self.last

    def _broken(self):
        raise ValueError("%s holds no picture that can be decoded" % self.path)

    def _jump(self, n, cancelled):
        for margin in (0, 2, 12, 60, 250) if self.exact else ():
            if cancelled():
                raise Cancelled
            goal = max(0, n - margin)
            if goal == 0:
                break
            if self.film.set(self.cv2.CAP_PROP_POS_MSEC, (self.start + self.times[goal]) * 1000.0) and self._grab() and self.at <= n:
                return
        self._open()                                             # from the beginning: slow, but always right
        self._forward(0, cancelled)

    def close(self):
        self.film.release()


class FfmpegReader(Reader):
    """Video files through the ffmpeg program of imageio (or one on the PATH): one process that writes pictures into a pipe."""

    name = "ffmpeg"

    def __init__(self, path, index=True, cancelled=_never, strict=False):
        path, self.strict = _film(path, strict), strict
        self.jumps = _finds_frames(path)
        self.path, self.program, self.pipe, self.at, self.last = path, ffmpeg_program(), None, -1, None
        head = self._run("-i", path, "-map", "0:v:0", "-frames:v", "1", "-f", "image2pipe", "-c:v", "ppm", "-")
        size = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", head)    # upright: ffmpeg turns the pictures by itself
        if not size:
            raise ValueError("%s cannot be read as a video: ffmpeg does not know its format, or the file is damaged" % path)
        self.size, self.kind = (int(size[1]), int(size[2])), "uint8"
        found = mp4_index(path) if path.lower().endswith(BOXED) else None
        lead = self._packets(path, "-frames:v", "1")
        self.lead = lead[0][0] if lead else 0.0                  # the sound may begin before the picture
        if found is None and index:
            lines = self._packets(path)
            found = _from_stamps(*zip(*lines)) if lines else None
        self.exact = found is not None
        if found:
            self._timing(found["times"], found["duration"])
            self.keys = found["keys"]
        else:
            self._constant(1, None)
            self.note = "the file does not tell the times of its frames: only the first one is shown" if index else ""

    def _run(self, *words):
        return subprocess.run([self.program, "-v", "error", "-nostdin", *words], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, **_quiet()).stdout

    def _packets(self, path, *more):
        text = self._run("-i", path, "-map", "0:v:0", "-c", "copy", *more, "-f", "framecrc", "-").decode("ascii", "replace")
        base = re.search(r"#tb 0: (\d+)/(\d+)", text)
        unit = int(base[1]) / int(base[2]) if base else 1.0
        lines = [line.split(",") for line in text.splitlines() if line and line[0] != "#"]
        return [(int(p[2]) * unit, not any("F=" in q for q in p[6:]), int(p[3]) * unit) for p in lines if len(p) >= 6]

    def read(self, n, cancelled=_never):
        self.check(n)
        if self.last is not None and self.at == n:
            return self.last
        width, height = self.size
        jumps = self.jumps and self.exact
        if self.pipe is None or not self.at < n or jumps and n > self.at + 40:
            self._start(n if jumps else 0)
        first, start = self.at, time.perf_counter()
        while self.at < n:
            if cancelled():
                raise Cancelled
            picture = np.empty(width * height * 3, np.uint8)
            space, got = memoryview(picture), 0
            while got < len(space):
                more = self.pipe.stdout.readinto(space[got:])
                if not more:
                    break
                got += more
            if got == len(space):
                self.at, self.last = self.at + 1, None           # stopped here, the picture read before is not that of this number
            elif self.jumped:                                    # nothing there after a jump: count from the beginning
                self._start(0)
            else:
                raise ValueError("frame %d cannot be decoded: the file ends or is damaged after frame %d" % (n, self.at))
        self.passed = (n - first, time.perf_counter() - start)
        self.last = picture.reshape(height, width, 3)
        return self.last

    def _start(self, n):
        """Let ffmpeg begin with frame *n*. Only 0 is certain in every container.

        A file is searched in the order of decoding, up to 16 frames away from the order of showing. Asked for the frame itself, ffmpeg may begin at a
        key frame behind it. So it begins earlier, and the frames before *n* are dropped by their times."""
        self.close()
        early = n if self.keys is not None and len(self.keys) == self.count else max(0, n - 17)
        n, jump = (n if early else 0), []
        if n:
            here, there = (self.times[i] - (self.times[i] - self.times[i - 1]) / 2 for i in (early, n))
            jump = ["-ss", "%.6f" % (self.lead + here), "-i", _film(self.path, self.strict), "-vf", "trim=start=%.6f" % (there - here)]
        self.pipe = subprocess.Popen([self.program, "-v", "error", "-nostdin", *(jump or ["-i", _film(self.path, self.strict)]), "-map", "0:v:0", "-fps_mode", "passthrough",
                                      "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, bufsize=0, **_quiet())
        self.at, self.jumped = n - 1, n > 0

    def close(self):
        if self.pipe is not None:
            self.pipe.kill()
            self.pipe.stdout.close()
            self.pipe.wait()
            self.pipe = None
        self.at, self.last = -1, None


def _quiet():
    return {"creationflags": 0x08000000} if os.name == "nt" else {}  # no black console window


def _pillow_array(im):
    """The numbers of a Pillow picture: 8 bit grey, RGB or RGBA; 16 bit and float stay as they are."""
    if im.mode in ("P", "PA", "LA", "La"):
        im = im.convert("RGBA" if "transparency" in im.info or im.mode != "P" else "RGB")
    elif im.mode not in ("1", "L", "RGB", "RGBA", "F", "I") and not im.mode.startswith("I;16"):
        im = im.convert("RGB")
    array = np.array(im)
    if im.mode == "I" and im.format == "TIFF" and (im.tag_v2.get(339) or (1,))[0] == 1:
        return array.astype(np.uint32)                           # Pillow has no type for it and shows the upper half as negative numbers
    return array.astype(np.uint16, copy=False) if im.mode.startswith("I;16") else array


def _moving_frames(im):
    """``(number of frames, pictures before them)`` of a Pillow picture: an animated PNG may begin with one for programs that do not know animation."""
    skip = int(im.format == "PNG" and bool(getattr(im, "default_image", False)))
    return max(1, getattr(im, "n_frames", 1) - skip), skip


class PillowReader(Reader):
    """Animated GIF, WebP and PNG, and TIFF with several pages."""

    name = "Pillow"

    def __init__(self, path, rate=None, index=True, cancelled=_never, times=None):
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        self.im, self.path = Image.open(path), path
        self.size = self.im.size
        count, self.skip = _moving_frames(self.im)
        first = self.read(0)
        self.kind = str(first.dtype)
        own = times is None and not rate and self.im.format != "TIFF"      # does the file say how long each picture stays?
        self.exact = index or not own
        if index and own:
            lengths = []
            for n in range(count):
                if cancelled():
                    raise Cancelled
                self.im.seek(n + self.skip)
                self.im.load()                                   # WebP tells the length only then
                lengths.append(float(self.im.info.get("duration") or 100.0) / 1000.0)
            ends = np.cumsum(lengths)
            self._timing(np.concatenate(([0.0], ends[:-1])), ends[-1])
        else:
            self._told(count, rate, times)

    def read(self, n, cancelled=_never):
        if self.count:
            self.check(n)
        try:
            if n + self.skip < self.im.tell() and self.im.format == "PNG":   # Pillow loses count of the parts when it goes back in an animated PNG
                from PIL import Image
                self.im.close()
                self.im = Image.open(self.path)
            self.im.seek(n + self.skip)
            if self.im.format == "TIFF" and self.im.mode in ("RGB", "RGBA") and max(self.im.tag_v2.get(258) or (8,)) == 16:
                deep = self._deep(n)
                if deep is not None:
                    return deep
            return _pillow_array(self.im)
        except (EOFError, OSError, SyntaxError) as exc:
            raise ValueError("frame %d of %s cannot be read: %s" % (n, self.path, exc)) from None

    def _deep(self, n):
        """Read one 16-bit colour page from a Python file / Python で開いた TIFF の深い色を保つ。"""
        cv2 = _cv2()
        decoder = getattr(cv2, "imdecodemulti", None)
        if decoder is not None:
            with open(self.path, "rb") as stream:
                data = stream.read()
            from raster import _tiff_first_page
            if _tiff_first_page(data).get(284) != 2:
                good, pages = decoder(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED,
                                      range=(n, n + 1))
                if good and pages:
                    page = pages[0]
                    if page.dtype == np.uint16 and page.ndim == 3 and page.shape[-1] in (3, 4):
                        return page[..., [2, 1, 0, 3] if page.shape[-1] == 4 else [2, 1, 0]]
        try:
            import tifffile
        except ImportError:
            return None
        with open(self.path, "rb") as stream, tifffile.TiffFile(stream) as book:
            info = book.pages[n]
            page = info.asarray()
            if info.planarconfig == 2:
                page = np.moveaxis(page, 0, -1)
        if page.dtype == np.uint16 and page.ndim == 3 and page.shape[-1] in (3, 4):
            return page
        return None

    def close(self):
        self.im.close()


class FilesReader(Reader):
    """One picture file per frame."""

    name = "files"

    def __init__(self, paths, rate=None, times=None):
        self.paths = list(paths)
        self._told(len(self.paths), rate, times)
        first = self._load(0)
        self.size, self.kind = (first.shape[1], first.shape[0]), str(first.dtype)

    def _load(self, n):
        path = self.paths[n]
        try:
            if path.lower().endswith(".npy"):
                return frame_shape(np.load(path, allow_pickle=False), "frame %d (%s)" % (n, path))
            from PIL import Image, ImageOps
            Image.MAX_IMAGE_PIXELS = None
            with Image.open(path) as im:
                return _pillow_array(ImageOps.exif_transpose(im))
        except (OSError, ValueError, SyntaxError) as exc:
            raise ValueError("frame %d cannot be read: %s" % (n, exc)) from None

    def read(self, n, cancelled=_never):
        self.check(n)
        array = self._load(n)
        if (array.shape[1], array.shape[0]) != self.size:
            raise ValueError("frame %d has %d x %d pixels, the first one %d x %d" % (n, array.shape[1], array.shape[0], *self.size))
        return array


class ArrayReader(Reader):
    """A stack of numbers (time, height, width) or (time, height, width, channels), in memory or mapped from an .npy file."""

    name = "array"

    def __init__(self, array, rate=None, times=None):
        self.array = stack_shape(array)
        self._told(len(self.array), rate, times)
        self.size, self.kind = (self.array.shape[2], self.array.shape[1]), str(self.array.dtype)

    def read(self, n, cancelled=_never):
        self.check(n)
        return np.asarray(self.array[n])


class NpyReader(ArrayReader):
    """The stack in an .npy file. The file is open only while one frame is read: a file that stays mapped could not be written anew on Windows."""

    def __init__(self, path, rate=None, times=None):
        self.path = path
        super().__init__(np.load(path, mmap_mode="r", allow_pickle=False), rate, times)
        self.shape, self.array = self.array.shape, None

    def read(self, n, cancelled=_never):
        self.check(n)
        stack = stack_shape(np.load(self.path, mmap_mode="r", allow_pickle=False))
        if stack.shape != self.shape:
            raise ValueError("%s has changed: %s, not %s" % (self.path, "x".join(map(str, stack.shape)), "x".join(map(str, self.shape))))
        return np.array(stack[n])


def frame_shape(array, what):
    if array.dtype.kind not in "buif":
        raise ValueError("%s holds %s, and numbers are needed" % (what, array.dtype))
    if array.ndim == 3 and array.shape[2] == 1:
        array = array[:, :, 0]
    if array.size == 0 or array.ndim != 2 and not (array.ndim == 3 and array.shape[2] in (3, 4)):
        raise ValueError("%s has the shape %s; expected (height, width) or (height, width, 3)" % (what, "x".join(map(str, array.shape))))
    return array


def stack_shape(array):
    """Check a stack: errors say what was expected."""
    shape = "x".join(map(str, array.shape)) or "one number"
    if array.dtype.kind not in "buif":
        raise ValueError("an array of %s is no sequence of pictures: numbers or bool are needed" % array.dtype)
    if array.size == 0:
        raise ValueError("the array is empty (%s): there is no frame to show" % shape)
    if array.ndim not in (3, 4) or array.ndim == 4 and array.shape[3] not in (1, 3, 4):
        raise ValueError("an array of %s is no sequence of pictures: expected (time, height, width) or (time, height, width, channels) with 1, 3 or 4 "
                         "channels" % shape)
    return array[..., 0] if array.ndim == 4 and array.shape[3] == 1 else array


# --------------------------------------------------------------------------- #
# which reader
# --------------------------------------------------------------------------- #
def _natural(name):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", name)]


def files_of(value):
    """The picture files meant by a folder, a pattern (``shots/*.png``, ``shot_%04d.png``) or a list, in the order of their numbers."""
    if isinstance(value, (list, tuple)):
        paths = [_name_to_read(os.path.abspath(os.path.expanduser(os.fspath(v)))) for v in value]
        gone = [p for p in paths if not os.path.isfile(p)]
        if gone:
            raise FileNotFoundError("no file %s (%d of %d files are missing)" % (gone[0], len(gone), len(paths)))
        return paths
    path = _name_to_read(os.path.abspath(os.path.expanduser(os.fspath(value))))
    if os.path.isdir(path):
        found = [os.path.join(path, n) for n in os.listdir(path) if n.lower().endswith(STILL)]
        what = "the folder %s holds no pictures (%s)" % (path, ", ".join(STILL))
    else:
        found, what = glob.glob(re.sub(r"%0?\d*d", "[0-9]*", path)), "no file fits %s" % path
        found = [f for f in found if f.lower().endswith(STILL)]
    if not found:
        raise FileNotFoundError(what)
    found = [_name_to_read(f) for f in found]
    return sorted(found, key=lambda p: _natural(os.path.basename(p)))


def is_pattern(path):
    return not os.path.exists(path) and bool(re.search(r"[*?]|%0?\d*d", os.path.basename(path)))


def open_source(source, index=True, cancelled=_never):
    """The reader for ``{"sort": "video" | "moving" | "files" | "npy", "path" or "paths", "rate", "times"}``. *index* false: only what the first
    picture needs (quick); true: exact times of all frames. ``"strict"`` in it: it comes from the MCP server, see :func:`_film`."""
    sort, rate = source["sort"], source.get("rate")
    if sort == "files":
        return FilesReader([_name_to_read(p) for p in source["paths"]], rate, source.get("times"))
    if sort == "npy":
        return NpyReader(_name_to_read(source["path"]), rate, source.get("times"))
    if sort == "moving":
        return PillowReader(_name_to_read(source["path"]), rate, index, cancelled, source.get("times"))
    if source.get("times") is not None:
        raise ValueError("a video file has its own times: times is for pictures, files and arrays")
    name, why = missing()
    if name is None:
        raise ValueError(why)
    return (CvReader if name == "opencv" else FfmpegReader)(_name_to_read(source["path"]), index, cancelled, bool(source.get("strict")))


# --------------------------------------------------------------------------- #
# numbers of a frame
# --------------------------------------------------------------------------- #
def resized(array, size):
    """*array* made smaller to *size* (width, height), every pixel being the mean of those it stands for."""
    height, width = array.shape[:2]
    wide, high = max(1, int(size[0])), max(1, int(size[1]))
    if wide >= width and high >= height:
        return array
    cv2 = _cv2() if "cv2" in sys.modules or os.environ.get("FULLSEYE_VIDEO_CHILD") else None
    if array.dtype == bool:                                      # the part that is white, 0..1, as the range of bool says
        return resized(array.astype(np.uint8) * 255, size) / np.float32(255)
    if cv2 is not None and array.dtype in (np.uint8, np.uint16, np.float32, np.float64):
        part = min(width / wide, height / high)
        if part >= 2 and part - int(part) > 0.01:      # whole steps are many times quicker; the small rest is interpolated
            array = cv2.resize(array, (max(wide, width // int(part)), max(high, height // int(part))), interpolation=cv2.INTER_AREA)
            return cv2.resize(array, (wide, high), interpolation=cv2.INTER_LINEAR)
        return cv2.resize(array, (wide, high), interpolation=cv2.INTER_AREA)
    if array.dtype == np.uint8:
        from PIL import Image
        return np.asarray(Image.fromarray(array).resize((wide, high), Image.Resampling.BOX, reducing_gap=1.01))
    rows, columns = np.arange(high) * height // high, np.arange(wide) * width // wide
    rest = np.add.reduceat(np.add.reduceat(array.astype(np.float64), rows, 0), columns, 1)
    area = np.diff(np.append(rows, height))[:, None] * np.diff(np.append(columns, width))[None, :]
    return rest / (area[..., None] if array.ndim == 3 else area)


def _fitted(size, shape):
    """Where a result of *shape* lies over an original of *size* (width, height): ``(x, y, width, height)`` in pixels of the original. The same
    proportions, within 2 %: exactly over it. Turned or cut by the processing: as large as it fits, in the middle. Drawing, reading and cutting use this."""
    (width, height), (high, wide) = size, shape[:2]
    if abs(wide * height - high * width) <= 0.02 * wide * height:
        return 0.0, 0.0, float(width), float(height)
    part = min(width / wide, height / high)
    return (width - wide * part) / 2, (height - high * part) / 2, wide * part, high * part


def _pixel_under(size, shape, x, y):
    """``(row, column)`` of the result under the point *x, y* of the original (pixel 0 goes from 0 to 1), or ``None`` beside the result."""
    left, top, wide, high = _fitted(size, shape)
    across, down = (x - left) / wide, (y - top) / high
    if not (0 <= across < 1 and 0 <= down < 1):
        return None
    return min(shape[0] - 1, int(down * shape[0] + 1e-9)), min(shape[1] - 1, int(across * shape[1] + 1e-9))


def _part_under(size, shape, area):
    """The rows and columns, as slices, of the result under *area* (x, y, width, height) of the original."""
    left, top, wide, high = _fitted(size, shape)
    spans = []
    for start, length, begin, whole, count in ((area[1], area[3], top, high, shape[0]), (area[0], area[2], left, wide, shape[1])):
        a, b = max(0.0, (start - begin) / whole * count), min(float(count), (start + length - begin) / whole * count)
        if b <= a:
            raise ValueError("the marked part lies beside the result, which has %d x %d pixels" % (shape[1], shape[0]))
        first = min(count - 1, int(a + 1e-9))
        spans.append(slice(first, max(first + 1, int(b + 1e-9))))
    return tuple(spans)


def value_range(array):
    """``(low, high)`` for black and white: 8 bit and 0..1 as they are, everything else from the smallest to the largest number."""
    if array.dtype == bool:
        return 0.0, 1.0
    if array.dtype == np.uint8:
        return 0.0, 255.0
    colour = array[..., :3] if array.ndim == 3 and array.shape[2] == 4 else array
    low, high = float(colour.min()), float(colour.max())
    if not (math.isfinite(low) and math.isfinite(high)):         # NaN or infinite numbers: look only at the others
        good = colour[np.isfinite(colour)]
        if good.size == 0:
            return 0.0, 1.0
        low, high = float(good.min()), float(good.max())
    if array.dtype.kind == "f" and low >= -1e-6 and high <= 1 + 1e-6:
        return 0.0, 1.0
    room = max(1.0, abs(low) * 1e-3)                             # one number everywhere is grey, also when it is a huge one
    return (low, high) if high > low else (low - room, high + room)


def eight_bit(array, low, high):
    """What is drawn: uint8, grey or RGB. NaN and infinite numbers are black; transparent parts lie on light grey."""
    if array.dtype == bool:
        array, low, high = array.astype(np.uint8), 0.0, 1.0
    if array.ndim == 3 and array.shape[2] == 4:
        colour, full = array[..., :3], 255.0 if array.dtype == np.uint8 else max(1.0, high)
        part = np.clip(array[..., 3:].astype(np.float32) / full, 0, 1)
        return (eight_bit(colour, low, high) * part + 208 * (1 - part)).astype(np.uint8)
    if array.dtype == np.uint8 and (low, high) == (0.0, 255.0):
        return array
    values = array.astype(np.float64 if array.dtype.itemsize > 4 or abs(high) > 1e30 or abs(low) > 1e30 else np.float32)
    half = 0.5 if abs(high) > 1e300 or abs(low) > 1e300 else 1.0  # the difference itself would be infinite
    with np.errstate(all="ignore"):
        values = (values * half - low * half) * (255.0 / ((high * half - low * half) or 1.0))
        values = np.where(np.isfinite(values), values, 0.0)
    return np.clip(np.rint(values), 0, 255).astype(np.uint8)


def grey(array):
    """Grey as the reader of files makes it (the same rounding for 8 bit)."""
    if array.ndim == 2:
        return array
    colour = array[..., :3]
    if array.dtype in (np.uint8, np.uint16):
        cv2 = _cv2()
        if cv2 is not None:
            return cv2.cvtColor(np.ascontiguousarray(colour), cv2.COLOR_RGB2GRAY)
        if array.dtype == np.uint8:
            from PIL import Image
            return np.asarray(Image.fromarray(np.ascontiguousarray(colour)).convert("L"))
    return colour @ np.array([0.299, 0.587, 0.114])


def mean_grey(array):
    cv2 = _cv2()
    if array.dtype == np.uint8 and cv2 is not None:
        parts = cv2.mean(array)[:3]
    elif array.ndim == 3:
        parts = [float(array[..., c].mean(dtype=np.float64)) for c in range(3)]
    else:
        good = array[np.isfinite(array)] if array.dtype.kind == "f" else array
        return float(good.mean(dtype=np.float64)) if good.size else math.nan
    return float(parts[0] if array.ndim == 2 else 0.299 * parts[0] + 0.587 * parts[1] + 0.114 * parts[2])


def difference(array, before):
    """Mean absolute difference to the frame before, over all pixels and channels."""
    if before is None or before.shape != array.shape:
        return math.nan
    cv2 = _cv2()
    if array.dtype == before.dtype == np.uint8 and cv2 is not None:
        parts = cv2.mean(cv2.absdiff(array, before))
        return float(np.mean(parts[:array.shape[2] if array.ndim == 3 else 1]))
    kind = np.result_type(np.uint8, array, before)
    if kind.kind in "ui":                                        # larger minus smaller, without a sign: exact for every size of whole numbers
        array, before, plain = array.astype(kind, copy=False), before.astype(kind, copy=False), np.dtype("u%d" % kind.itemsize)
        return float((np.maximum(array, before).astype(plain) - np.minimum(array, before).astype(plain)).mean(dtype=np.float64))
    return float(np.abs(array.astype(np.float64) - before.astype(np.float64)).mean())


def objects(array, low, high):
    """Number of connected parts (8 neighbours) that are brighter than the middle between black and white."""
    mask = np.ascontiguousarray(grey(array) > (low + high) / 2).astype(np.uint8)
    cv2 = _cv2()
    if cv2 is not None:
        return float(cv2.connectedComponents(mask, connectivity=8)[0] - 1)
    from scipy import ndimage
    return float(ndimage.label(mask, np.ones((3, 3)))[1])
