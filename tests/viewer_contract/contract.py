# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Does a viewer keep to docs/VIEWER_PROTOCOL.md? The same questions for a viewer in any language.

    python tests/viewer_contract/contract.py --start "python tests/viewer_contract/python_viewer.py {endpoint}"

The command must start a viewer that listens at ``{endpoint}``. What is sent and what must come back stands in ``cases/*.json``; this file
only carries it out. It uses nothing of Fullseye: it speaks the protocol by itself (standard library, NumPy, Pillow).

One step of a case is a dict. What is done: ``send`` (a message, with ``picture`` or ``item`` as its content), ``raw`` (bytes that are no proper
message), ``together`` (steps at the same time), ``kill``, ``start``, ``second`` (another viewer at the same name), ``end`` (the program
that owns a conversation ends), ``wait``. What must be true after it: ``expect`` (a part of the answer, see :func:`match`), ``error`` (a regular
expression for the error), ``data`` (the bytes that come back are those of this picture), ``canvas`` and ``file`` (see :func:`look`).
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
QUIET = {"creationflags": 0x08000000} if os.name == "nt" else {}
START, ANSWER = 120.0, 90.0                                      # seconds; generous: a busy PC is no fault of the viewer


class Wrong(AssertionError):
    """The viewer did something else than the case says."""


# --------------------------------------------------------------------------- #
# pictures as data
# --------------------------------------------------------------------------- #
def picture(spec):
    """The array for a description that every language can follow.

    ``shape``, ``dtype`` and one of ``values`` (a flat list; "nan", "inf", "-inf" are allowed), ``mod`` = [ax, ay, ac, start, modulus]: the value at column x,
    row y, channel c is ``(ax*x + ay*y + ac*c + start) mod modulus``, times ``scale``, or ``fill``. Then ``boxes``: [x, y, width, height, value or values]."""
    shape, kind = tuple(spec["shape"]), np.dtype(spec["dtype"])
    if "values" in spec:
        out = np.array([float(v) if isinstance(v, str) else v for v in spec["values"]], kind).reshape(shape)
    elif "mod" in spec:
        ax, ay, ac, start, modulus = spec["mod"]
        y, x, c = np.indices(shape if len(shape) == 3 else (*shape, 1), dtype=np.int64)
        out = ((ax * x + ay * y + ac * c + start) % modulus).reshape(shape)
        out = (out * spec["scale"] if "scale" in spec else out).astype(kind)
    else:
        out = np.full(shape, spec.get("fill", 0), kind)
    for x, y, width, height, value in spec.get("boxes", ()):
        out[y:y + height, x:x + width] = value
    return np.ascontiguousarray(out)


def item(spec):
    """``(item for the header, arrays)`` of a picture or of any other content."""
    arrays = [picture(a) for a in spec["arrays"]] if "arrays" in spec else [picture(spec)]
    return {"kind": spec.get("kind", "picture"), "label": spec.get("label", ""), "meta": spec.get("meta", {}),
            "arrays": [{"dtype": a.dtype.str, "shape": list(a.shape)} for a in arrays]}, arrays


# --------------------------------------------------------------------------- #
# what must be in an answer
# --------------------------------------------------------------------------- #
def match(want, got, where="answer"):
    """*want* is a part of *got*: of a dict only the named keys, of a list all of it, numbers and texts exactly. Special dicts:
    ``{"about": 4, "within": 0.1}``, ``{"text": "regular expression"}``, ``{"has": [...]}`` (a list with these, in any order), ``{"count": 3}``,
    ``{"not": ...}``; ``"(absent)"`` = the key is not there, ``"(any)"`` = it is there."""
    if isinstance(want, dict):
        if "about" in want:
            if isinstance(want["about"], list):
                if not isinstance(got, list) or len(got) != len(want["about"]):
                    raise Wrong("%s: %r, expected about %r" % (where, got, want["about"]))
                for i, (a, b) in enumerate(zip(want["about"], got)):
                    match({"about": a, "within": want["within"]}, b, "%s[%d]" % (where, i))
            elif isinstance(got, bool) or not isinstance(got, (int, float)) or abs(got - want["about"]) > want["within"]:
                raise Wrong("%s: %r, expected %r within %r" % (where, got, want["about"], want["within"]))
            return
        if "text" in want:
            if not isinstance(got, str) or not re.search(want["text"], got):
                raise Wrong("%s: %r does not match /%s/" % (where, got, want["text"]))
            return
        if "has" in want:
            for one in want["has"]:
                if not isinstance(got, list) or not any(_fits(one, g) for g in got):
                    raise Wrong("%s: %r has no %r" % (where, got, one))
            return
        if "count" in want:
            if not isinstance(got, (list, dict)) or len(got) != want["count"]:
                raise Wrong("%s: %r, expected %d entries" % (where, got, want["count"]))
            return
        if "not" in want:
            if _fits(want["not"], got):
                raise Wrong("%s: must not be %r" % (where, got))
            return
        if not isinstance(got, dict):
            raise Wrong("%s: %r is no object" % (where, got))
        for key, value in want.items():
            if value == "(absent)":
                if key in got:
                    raise Wrong("%s.%s: is there (%r)" % (where, key, got[key]))
            elif key not in got:
                raise Wrong("%s.%s: is missing in %s" % (where, key, json.dumps(got, ensure_ascii=False)[:400]))
            elif value != "(any)":
                match(value, got[key], "%s.%s" % (where, key))
    elif isinstance(want, list):
        if not isinstance(got, list) or len(got) != len(want):
            raise Wrong("%s: %r, expected %r" % (where, got, want))
        for i, (a, b) in enumerate(zip(want, got)):
            match(a, b, "%s[%d]" % (where, i))
    elif want != got or isinstance(want, bool) != isinstance(got, bool):
        raise Wrong("%s: %r, expected %r" % (where, got, want))


def _fits(want, got):
    try:
        match(want, got)
    except Wrong:
        return False
    return True


# --------------------------------------------------------------------------- #
# what must be seen
# --------------------------------------------------------------------------- #
class Seen:
    """An image of the drawing area, and where the picture lies in it: ``x -> left + x * zoom``."""

    def __init__(self, image, facts, size):
        self.image, self.zoom = image.astype(np.int16), float(facts["zoom"])
        middle = []
        for axis in (0, 1):
            room, whole = image.shape[1 - axis], size[axis] * self.zoom
            start, length = facts["area"][axis], facts["area"][axis + 2]
            if whole <= room + 1:                                # all of it is there: in the middle
                middle.append((room - whole) / 2)
                continue
            if facts.get("at"):                                  # the position that was asked for is in the middle ...
                left = room / 2 - facts["at"][axis] * self.zoom
            elif start <= 0:
                left = 0.0
            elif start + length >= size[axis]:
                left = room - whole
            else:
                left = room / 2 - (start + length / 2) * self.zoom
            middle.append(min(0.0, max(room - whole, left)))     # ... but no side of a picture that is larger comes away from its border
        self.left, self.top, self.size = middle[0], middle[1], size

    def place(self, x, y):
        return self.left + x * self.zoom, self.top + y * self.zoom

    def part(self, x, y, width, height):
        """The pixels of the image that belong to a box of the picture."""
        (x0, y0), (x1, y1) = self.place(x, y), self.place(x + width, y + height)
        rows, columns = self.image.shape[:2]
        return (slice(max(0, round(y0)), min(rows, round(y1))), slice(max(0, round(x0)), min(columns, round(x1))))


def look(check, seen, pictures, kept, folder, record):
    """One check of what is seen. Letters may differ between viewers, so no check asks for them.

    ``pixels``: every pixel of the named picture (its colours, 8 bit) is where it belongs: compared are the middle and four points 2 screen pixels
    inside of its corners, so that the whole may lie 1 screen pixel elsewhere, not more. ``box`` with ``colour``: the middle colour of a part.
    ``changed`` = name of a kept image: ``least`` screen pixels differ inside of ``inside`` (boxes, in picture pixels), at most ``most`` elsewhere
    (``beside``: boxes that are not judged).
    ``like`` = a file with the part ``box`` as it should look: each pixel finds its colour within 1 pixel, but for the share ``most``."""
    tolerance = check.get("within", 6)
    if "pixels" in check:
        want = picture(pictures[check["pixels"]]).astype(np.int16)
        want = np.repeat(want[:, :, None], 3, 2) if want.ndim == 2 else want[:, :, :3]
        z, rows, columns = seen.zoom, *seen.image.shape[:2]
        inset, tested = 2.0 / z, 0
        if z < 7:
            raise Wrong("a check of pixels needs a zoom of 7 at least, not %g" % z)
        for fx, fy in ((0.5, 0.5), (inset, inset), (1 - inset, inset), (inset, 1 - inset), (1 - inset, 1 - inset)):
            y, x = np.mgrid[:want.shape[0], :want.shape[1]]
            sx, sy = np.floor(seen.left + (x + fx) * z).astype(int), np.floor(seen.top + (y + fy) * z).astype(int)
            good = (sx >= 0) & (sy >= 0) & (sx < columns) & (sy < rows)
            tested += int(good.sum())
            off = np.abs(seen.image[sy[good], sx[good]] - want[good]).max(axis=1)
            if (off > tolerance).any():
                worst = int(np.argmax(off))
                px, py = int(x[good][worst]), int(y[good][worst])
                raise Wrong("pixel (%d, %d) of %s is seen as %s, expected %s (%d of %d points are wrong)" % (
                    px, py, check["pixels"], seen.image[sy[good][worst], sx[good][worst]].tolist(), want[py, px].tolist(), int((off > tolerance).sum()), off.size))
        if tested < check.get("least", 5 * want.shape[0] * want.shape[1]):
            raise Wrong("only %d points of the picture are visible" % tested)
        return
    if "colour" in check:
        part = seen.image[seen.part(*check["box"])]
        if not part.size:
            raise Wrong("the part %s is not visible" % check["box"])
        got = part.reshape(-1, 3).mean(axis=0)
        if np.abs(got - check["colour"]).max() > tolerance:
            raise Wrong("the part %s is seen as %s, expected %s" % (check["box"], got.round().tolist(), check["colour"]))
        return
    if "changed" in check:
        before = kept[check["changed"]]
        if before.image.shape != seen.image.shape:
            raise Wrong("the drawing area has another size than before: %s, %s" % (seen.image.shape, before.image.shape))
        other = np.abs(before.image - seen.image).max(axis=2) > check.get("within", 24)
        free = other.copy()
        for box in check.get("inside", ()):
            where = seen.part(*box)
            free[where] = False
            if int(other[where].sum()) < check.get("least", 1):
                raise Wrong("nothing new is seen in %s (%d pixels)" % (box, int(other[where].sum())))
        for box in check.get("beside", ()):
            free[seen.part(*box)] = False
        if int(free.sum()) > check.get("most", 0):
            y, x = np.argwhere(free)[0]
            raise Wrong("%d pixels changed elsewhere, the first at picture position (%.1f, %.1f)" % (
                int(free.sum()), (x - seen.left) / seen.zoom, (y - seen.top) / seen.zoom))
        return
    if "like" in check:
        part, path = seen.image[seen.part(*check["box"])].astype(np.uint8), HERE / "cases" / check["like"]
        if record:
            Image.fromarray(part).save(path)
        want = np.asarray(Image.open(path).convert("RGB")).astype(np.int16)
        if abs(want.shape[0] - part.shape[0]) > 1 or abs(want.shape[1] - part.shape[1]) > 1:
            raise Wrong("the part has the size %s, expected %s" % (part.shape, want.shape))
        height, width = min(want.shape[0], part.shape[0]), min(want.shape[1], part.shape[1])
        for a, b, words in ((want, part.astype(np.int16), "missing"), (part.astype(np.int16), want, "too much")):
            best = np.full((height - 2, width - 2), 999)
            for dy in (0, 1, 2):
                for dx in (0, 1, 2):
                    best = np.minimum(best, np.abs(a[1:height - 1, 1:width - 1] - b[dy:height - 2 + dy, dx:width - 2 + dx]).max(axis=2))
            share = float((best > check.get("within", 60)).mean())
            if share > check.get("most", 0.01):
                raise Wrong("%.1f %% of %s are %s (at most %.1f %%)" % (100 * share, check["like"], words, 100 * check.get("most", 0.01)))
        return
    raise KeyError("unknown check %r" % (check,))


# --------------------------------------------------------------------------- #
# the wire
# --------------------------------------------------------------------------- #
class Line:
    """One connection to the viewer."""

    def __init__(self, endpoint):
        if os.name == "nt":
            end = time.monotonic() + 10
            while True:
                try:
                    self.pipe = open("\\\\.\\pipe\\" + endpoint, "r+b", buffering=0)        # noqa: SIM115
                    break
                except OSError as exc:                           # all instances are taken for a moment
                    if getattr(exc, "winerror", None) != 231 and exc.errno != 22 or time.monotonic() > end:
                        raise
                    time.sleep(0.02)
            self.write, self.read = self.pipe.write, lambda: self.pipe.read(1 << 20)
        else:
            import socket
            self.pipe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.pipe.settimeout(ANSWER)
            self.pipe.connect(endpoint)
            self.write, self.read = self.pipe.sendall, lambda: self.pipe.recv(1 << 20)

    def send(self, data, step=1 << 20):
        for at in range(0, len(data), step):
            piece = memoryview(data)[at:at + step]
            while len(piece):                                    # a pipe may take less than it was given
                piece = piece[self.write(piece) or len(piece):]

    def answer(self):
        """``(answer, body)``; the wait has a limit, whatever the system does."""
        found = {}

        def work():
            try:
                data = b""
                while b"\n" not in data:
                    more = self.read()
                    if not more:
                        raise ConnectionError("the viewer closed the connection without an answer")
                    data += more
                first, rest = data.split(b"\n", 1)
                reply, parts, size = json.loads(first), [rest], len(rest)
                while size < reply.get("bytes", 0):
                    more = self.read()
                    if not more:
                        raise ConnectionError("the viewer closed the connection before the end of the data")
                    parts.append(more)
                    size += len(more)
                found["answer"] = reply, b"".join(parts)
            except (OSError, ValueError) as exc:
                found["error"] = exc
        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        thread.join(ANSWER)
        if "answer" in found:
            return found["answer"]
        raise Wrong("no answer: %s" % found.get("error", "none in %d seconds" % ANSWER))

    def close(self):
        self.pipe.close()


class Viewer:
    """The program under test, with a name, a folder and settings of its own: it never meets the windows or the settings of the person."""

    def __init__(self, command):
        self.command, self.process, self.token = command, None, secrets.token_hex(24)
        self.folder = tempfile.mkdtemp(prefix="fsc")
        name = "fullseye-view-" + secrets.token_hex(10)
        self.endpoint = name if os.name == "nt" else os.path.join(self.folder, "own", name)
        self.log = open(os.path.join(self.folder, "log.txt"), "wb")          # noqa: SIM115
        self.owners = {}

    def environment(self):
        env = {**os.environ, "TEMP": self.folder, "TMP": self.folder, "TMPDIR": self.folder, "QT_QPA_PLATFORM": "offscreen",
               "FULLSEYE_VIEW_OFFSCREEN": "1", "FULLSEYE_LANG": "en", "FULLSEYE_VIEW_TEST": self.token,
               "FULLSEYE_WINDOWS": os.path.join(self.folder, "windows.json"),
               "FULLSEYE_STUDIO_SETTINGS": os.path.join(self.folder, "studio.ini"),
               "XDG_RUNTIME_DIR": self.folder}
        env.pop("PYTEST_CURRENT_TEST", None)
        return env

    def run(self):
        words = [w.replace("{endpoint}", self.endpoint) for w in self.command]
        return subprocess.Popen(words, env=self.environment(), stdin=subprocess.DEVNULL, stdout=self.log, stderr=self.log, **QUIET)

    def start(self):
        begin, self.process = time.monotonic(), self.run()
        while True:
            try:                                                 # it is there when it answers; a call that comes while it opens its door may be lost
                line = Line(self.endpoint)
                try:
                    line.send(b"?\n")
                    line.answer()
                    return time.monotonic() - begin
                finally:
                    line.close()
            except (OSError, Wrong):
                pass
            if self.process.poll() is not None:
                raise Wrong("the viewer ended with the code %s: %s" % (self.process.returncode, self.said()))
            if time.monotonic() - begin > START:
                raise Wrong("the viewer does not listen after %d seconds: %s" % (START, self.said()))
            time.sleep(0.05)

    def said(self):
        self.log.flush()
        return Path(self.log.name).read_text("utf-8", "replace")[-1500:]

    def owner(self, name, client):
        """Somebody to whom windows belong: a program that waits until it is told to end."""
        if name not in self.owners:
            one = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE, **QUIET)
            self.owners[name] = one, {"key": "contract-%s-%d" % (name, one.pid), "name": "contract", "client": client,
                                      "watch": [{"pid": one.pid, "start": 0, "name": "contract", "kind": "agent"}]}
        return self.owners[name][1]

    def end(self, name):
        one = self.owners[name][0]
        one.stdin.close()
        one.wait(20)

    def kill(self):
        if self.process is not None and self.process.poll() is None:
            self.process.kill()
            self.process.wait(20)

    def close(self):
        self.kill()
        for one, _ in self.owners.values():
            if one.poll() is None:
                one.stdin.close()
                one.wait(20)
        self.log.close()
        shutil.rmtree(self.folder, ignore_errors=True)


# --------------------------------------------------------------------------- #
# cases
# --------------------------------------------------------------------------- #
class Run:
    """One case on a running viewer."""

    def __init__(self, viewer, case, pictures, number, record=False):
        self.viewer, self.case, self.pictures, self.number, self.record = viewer, case, pictures, number, record
        self.kept, self.values, self.talks = {}, {}, set()
        self.folder = os.path.join(viewer.folder, "c%d" % number)
        os.makedirs(self.folder, exist_ok=True)

    def fill(self, thing):
        """``${tmp}``, ``${token}`` and remembered values in the texts of a message."""
        if isinstance(thing, str):
            for key, value in {"tmp": self.folder.replace("\\", "/"), "token": self.viewer.token, **self.values}.items():
                if thing == "${%s}" % key:
                    return value
                thing = thing.replace("${%s}" % key, str(value))
            return thing
        if isinstance(thing, dict):
            return {k: self.fill(v) for k, v in thing.items()}
        return [self.fill(v) for v in thing] if isinstance(thing, list) else thing

    def message(self, step):
        """``(header, body)``."""
        who, header, arrays = step.get("as", "A"), self.fill(step["send"]), []
        self.talks.add(who)
        client = self.case.get("clients", {}).get(who, "T%d%s" % (self.number, who))
        header = {"v": 1, "owner": self.viewer.owner("%d%s" % (self.number, who), client), **header}
        if "picture" in step or "item" in step:
            header["item"], arrays = item(self.pictures[step.get("picture") or step["item"]])
            header["item"].update(step.get("with", {}))
            header["item"]["meta"] = self.fill({**header["item"]["meta"], **step.get("meta", {})})
        body = b"".join(a.tobytes() for a in arrays)
        header.setdefault("bytes", len(body))
        return {k: v for k, v in header.items() if v != "(absent)"}, body

    def ask(self, step, line=None):
        header, body = self.message(step)
        own = line or Line(self.viewer.endpoint)
        try:
            data = json.dumps(header).encode("ascii") + b"\n" + body
            if "pause" in step:                                  # a slow sender: a part, silence, the rest
                cut = len(data) // 2
                own.send(data[:cut])
                time.sleep(step["pause"])
                own.send(data[cut:])
            else:
                own.send(data, step.get("pieces", 1 << 20))
            return own.answer()
        finally:
            if line is None:
                own.close()

    def step(self, step):
        end = time.monotonic() + step.get("until", 0)            # "until": seconds in which it must become true
        while True:
            try:
                return self.once(step)
            except (Wrong, OSError) as exc:
                if time.monotonic() >= end:
                    raise exc if isinstance(exc, Wrong) else Wrong("%s: %s" % (type(exc).__name__, exc)) from None
                time.sleep(0.2)

    def once(self, step):
        viewer = self.viewer
        if "wait" in step:
            return time.sleep(step["wait"])
        if "kill" in step:
            return viewer.kill()
        if "start" in step:
            return viewer.start()
        if "end" in step:
            return viewer.end("%d%s" % (self.number, step["end"]))
        if "gone" in step:                                       # the program ends by itself, and leaves nothing behind
            try:
                code = viewer.process.wait(step["gone"])
            except subprocess.TimeoutExpired:
                raise Wrong("the viewer still runs after %d seconds" % step["gone"]) from None
            left = [n for n in os.listdir(viewer.folder) if n.startswith("fullseye")] + (
                os.listdir(os.path.dirname(viewer.endpoint)) if os.name != "nt" and os.path.isdir(os.path.dirname(viewer.endpoint)) else [])
            left = [n for n in left if n.startswith("fullseye-view-")]
            if code != 0 or left:
                raise Wrong("it ended with the code %d and left %s" % (code, left))
            return None
        if "second" in step:
            other = viewer.run()
            try:
                match(step["second"], other.wait(60), "exit code")
            except subprocess.TimeoutExpired:
                raise Wrong("two viewers run with the same name") from None
            finally:
                if other.poll() is None:
                    other.kill()
            return None
        if "private" in step:
            return private(viewer.endpoint)
        if "together" in step:
            return self.together(step["together"])
        if "same_line" in step:                                  # several messages, one after the other, over one connection
            line = Line(viewer.endpoint)
            try:
                for one in step["same_line"]:
                    self.judge(one, *self.ask(one, line))
            finally:
                line.close()
            return None
        if "raw" in step:
            line = Line(viewer.endpoint)
            try:
                line.send((step["raw"] * step.get("times", 1)).encode("utf-8"))
                return self.judge(step, *line.answer())
            finally:
                line.close()
        return self.judge(step, *self.ask(step))

    def together(self, steps):
        """All at the same time; each has an answer of its own."""
        trouble, begin = [], time.monotonic()

        def work(one):
            try:
                self.step(one)
                if "before" in one and time.monotonic() - begin > one["before"]:
                    raise Wrong("the answer came after %.1f seconds: one call waits for another" % (time.monotonic() - begin))
            except Exception as exc:                             # noqa: BLE001 - told by the caller
                trouble.append(exc)
        for one in steps:
            self.message(one)                                    # the owners start before the clock does
        begin = time.monotonic()
        threads = [threading.Thread(target=work, args=(one,), daemon=True) for one in steps]
        [t.start() for t in threads]
        [t.join(ANSWER + 30) for t in threads]
        if any(t.is_alive() for t in threads):
            raise Wrong("no answer to one of %d calls at the same time" % len(steps))
        if trouble:
            raise trouble[0]

    def judge(self, step, answer, body):
        if "error" in step:
            if "error" not in answer:
                raise Wrong("no error, but %s" % json.dumps(answer)[:400])
            match({"text": step["error"]}, answer["error"], "error")
        elif "error" in answer:
            raise Wrong("error: %s" % answer["error"])
        if "expect" in step:
            match(self.fill(step["expect"]), answer)
        for name, path in step.get("remember", {}).items():
            value = answer
            for part in path.split("."):
                value = value[int(part)] if isinstance(value, list) else value[part]
            self.values[name] = value
        if "data" in step:
            wanted = [step["data"]] if isinstance(step["data"], str) else step["data"]
            arrays = [picture(self.pictures[n]) for n in wanted]
            match([[a.dtype.str, list(a.shape)] for a in arrays], answer.get("arrays"), "arrays")
            if body != b"".join(a.tobytes() for a in arrays):
                raise Wrong("the data that came back are not the same bits")
        if "canvas" in step or "keep" in step:
            shown = np.asarray(Image.open(io.BytesIO(base64.b64decode(answer["png"]))).convert("RGB"))
            self.see(step, shown, {**answer["facts"], "at": step.get("at")})
        for one in [step["file"]] if isinstance(step.get("file"), dict) else step.get("file", ()):
            self.file(one)

    def see(self, step, image, facts):
        size = facts.get("picture") or facts["size"]
        seen = Seen(image, facts, size)
        if "keep" in step:
            self.kept[step["keep"]] = seen
        for check in step.get("canvas", ()):
            look(check, seen, self.pictures, self.kept, self.folder, self.record)

    def file(self, want):
        """A file that the viewer has written."""
        path = self.fill(want["path"])
        if want.get("missing"):
            if os.path.exists(path):
                raise Wrong("%s was written" % want["path"])
            return
        if not os.path.exists(path):
            raise Wrong("%s was not written" % want["path"])
        if "text" in want:
            with open(path, encoding="utf-8-sig", newline="") as file:
                match({"text": want["text"]}, file.read(), want["path"])
            return
        if "json" in want:
            with open(path, encoding="utf-8") as file:
                match(want["json"], json.load(file), want["path"])
            return
        array = np.load(path, allow_pickle=False) if path.endswith(".npy") else np.asarray(Image.open(path))
        if "canvas" in want or "keep" in want:                                     # saved as it is seen
            facts = {"zoom": want["zoom"], "area": want["area"], "picture": want["size"], "at": want.get("at")}
            return self.see(want, array[:, :, :3] if array.ndim == 3 else np.repeat(array[:, :, None], 3, 2), facts)
        right = picture(self.pictures[want["is"]])
        if array.shape != right.shape or not np.array_equal(array, right.astype(bool) if array.dtype == bool else right):
            raise Wrong("%s does not hold the numbers of %s (%s %s)" % (want["path"], want["is"], array.dtype, array.shape))

    def all(self):
        for number, step in enumerate(self.case["steps"], 1):
            try:
                self.step(step)
            except (Wrong, KeyError, IndexError, TypeError, ValueError) as exc:
                raise Wrong("step %d (%s): %s%s" % (number, step.get("note") or json.dumps(step.get("send") or list(step)[:1])[:110],
                                                    "" if isinstance(exc, Wrong) else type(exc).__name__ + " ", exc)) from exc

    def tidy(self):
        """No window stays for the next case."""
        for who in sorted(self.talks):
            try:
                self.ask({"as": who, "send": {"do": "windows", "action": "close", "window": "all"}})
            except (Wrong, OSError):
                pass


def private(endpoint):
    """Nobody but this person may use the pipe or the socket."""
    if os.name != "nt":
        for path in (os.path.dirname(endpoint), endpoint):
            facts = os.lstat(path)
            if facts.st_uid != os.getuid() or facts.st_mode & 0o077:
                raise Wrong("%s is open to others (owner %d, mode %o)" % (path, facts.st_uid, facts.st_mode & 0o7777))
        return
    import ctypes
    from ctypes import wintypes as w
    line = Line(endpoint)
    try:
        import msvcrt
        a = ctypes.WinDLL("advapi32")
        a.GetSecurityInfo.argtypes = (w.HANDLE, ctypes.c_int, w.DWORD, *(ctypes.POINTER(ctypes.c_void_p),) * 5)
        a.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = (ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.POINTER(w.LPWSTR), ctypes.c_void_p)
        whole, text = ctypes.c_void_p(), w.LPWSTR()
        if a.GetSecurityInfo(msvcrt.get_osfhandle(line.pipe.fileno()), 6, 4, None, None, None, None, ctypes.byref(whole)):
            raise Wrong("the rights of the pipe cannot be read")
        a.ConvertSecurityDescriptorToStringSecurityDescriptorW(whole, 1, 4, ctypes.byref(text), None)
        # WD everyone, AN anonymous, AU signed in, BU users, NU network, IU at the desk, BG guests
        others = re.findall(r"\(A;[^)]*;(WD|AN|AU|BU|NU|IU|BG|S-1-1-0)\)", text.value or "")
        if others or "D:" not in (text.value or "") or "NO_ACCESS_CONTROL" in text.value:
            raise Wrong("others may use the pipe: %s" % text.value)
    finally:
        line.close()


def files(wanted=()):
    """The files with cases, all or those whose names are given."""
    return [p for p in sorted((HERE / "cases").glob("*.json")) if json.loads(p.read_text("utf-8")).get("cases") and (not wanted or p.stem in wanted)]


def door(viewer):
    """Has this viewer the door for tests (section "Input for tests" of the protocol)?"""
    line = Line(viewer.endpoint)
    try:
        line.send(json.dumps({"v": 1, "do": "input", "token": viewer.token, "bytes": 0,
                              "owner": {"key": "door", "client": "door", "watch": []}}).encode() + b"\n")
        return "unknown request" not in line.answer()[0].get("error", "")
    finally:
        line.close()


def run(command, wanted=(), only="", big=False, record=False, tell=print, stop_early=False, strict=False):
    """Run the cases. ``[(file, case, "passed" | "not run" | "failed", why)]``."""
    results, number = [], 0
    for path in files(wanted):
        book = json.loads(path.read_text("utf-8"))
        pictures = dict(book.get("pictures", {}))
        for name in book.get("uses", ()):
            pictures.update(json.loads((HERE / "cases" / name).read_text("utf-8"))["pictures"])
        viewer, there = None, False
        for case in book["cases"]:
            if only and not re.search(only, case["name"]):
                continue
            number += 1
            state, why, begin = "passed", "", time.monotonic()
            try:
                if viewer is None or case.get("fresh"):
                    if viewer is not None:
                        viewer.close()
                    viewer = Viewer(command)
                    viewer.start()
                    there = door(viewer)
                if "input" in case.get("needs", ()) and not there:
                    state, why = "not run", "this viewer has no input for tests"
                elif "strict" in case.get("needs", ()) and not strict:
                    state, why = "not run", "only with --strict"
                elif "big" in case.get("needs", ()) and not big:
                    state, why = "not run", "only with --big"
                else:
                    one = Run(viewer, case, pictures, number, record)
                    one.all()
                    one.tidy()
            except Wrong as exc:
                state, why = "failed", str(exc)
            if state == "failed" or case.get("fresh"):
                viewer.close()
                viewer = None
            results.append((path.stem, case["name"], state, why))
            tell("%-8s %5.1f s  %s: %s%s" % (state, time.monotonic() - begin, path.stem, case["name"], "\n         " + why if why else ""))
            if state == "failed" and stop_early:
                return results
        if viewer is not None:
            viewer.close()
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--start", required=True, help="the command that starts the viewer; {endpoint} stands for the name of its pipe or socket")
    parser.add_argument("--only", default="", help="only cases whose name matches this regular expression")
    parser.add_argument("--file", action="append", default=[], help="only this file of cases (its name without .json); may be repeated")
    parser.add_argument("--big", action="store_true", help="also the cases that need some GB of memory")
    parser.add_argument("--strict", action="store_true", help="also the cases that the Python viewer of today is known to fail; a new viewer has to pass them")
    parser.add_argument("--record", action="store_true", help="write the reference pictures anew from this viewer: look at each of them afterwards")
    args = parser.parse_args(argv)
    command = shlex.split(args.start, posix=os.name != "nt") if os.name != "nt" else [w.strip('"') for w in shlex.split(args.start, posix=False)]
    results = run(command, args.file, args.only, args.big, args.record, strict=args.strict)
    count = {s: sum(r[2] == s for r in results) for s in ("passed", "failed", "not run")}
    print("%(passed)d passed, %(failed)d failed, %(not run)d not run" % count)
    return 1 if count["failed"] or not count["passed"] else 0


if __name__ == "__main__":
    sys.exit(main())
