# -*- coding: utf-8 -*-
"""No NG and no unknown arrives as a good part: the review of the results and of their way to the factory's systems.

What is expected:

| what happens | what the receiver gets | what the sender says |
|---|---|---|
| the clock goes back, a restart, both | the order of send(), numbers that only grow | - |
| a stored file is damaged, empty, cut, foreign | all the others, in order | set_aside, never sent |
| the other side refuses one result for good | all the others, in order | set_aside, never sent |
| the other side is down or refuses everything | nothing | pending, not set aside |
| a confirmed file cannot be removed | it once; the later ones too | sent once |
| ... nor written down as sent | it once; the later ones wait | delivering False |
| ... and a restart | never again after a later one | - |
| results waited while the line was down | quality "old" for all but the last | - |
"""
import json
import os
import threading
import time
import warnings

import numpy as np
import pytest

import fullseye as fs

WHO = dict(device="s", pipeline="p", pipeline_version="1")


def _result(k, value=0):
    return fs.result_make({"n": value}, {"n": {"max": 0}}, {"n": "1"}, part="A-%d" % k, **WHO)


class Other:
    """The other side. ``refuse(result)`` raises or not."""

    def __init__(self, refuse=lambda r: None):
        self.o, self.client, self.refuse, self.got, self.up = {"password": "pw-77", "timeout": 1.0}, None, refuse, [], True

    def deliver(self, text):
        if not self.up:
            raise ConnectionError("down")
        self.client = self
        r = fs.result_read(text)
        self.refuse(r)
        self.got.append(r)

    def close(self):
        self.client = None

    @property
    def parts(self):
        return [int(r["part"]["number"][2:]) for r in self.got]


def _sender(folder, other, waits=(0.01,)):
    import bridge_send
    line = fs.ResultSender("mqtt://127.0.0.1:9/r", outbox=folder)
    line._line = other
    bridge_send._WAITS = waits
    return line


@pytest.fixture(autouse=True)
def _short_waits(monkeypatch):
    import bridge_send
    monkeypatch.setattr(bridge_send, "_WAITS", bridge_send._WAITS)


def _until(f, seconds=30):
    end = time.monotonic() + seconds
    while not f():
        assert time.monotonic() < end, "waited too long"
        time.sleep(0.01)


def _files(folder, start):
    return sorted(n for n in os.listdir(folder) if n.startswith(start))


@pytest.mark.parametrize("restart", [False, True])
def test_order_is_that_of_send_whatever_the_clock_says(tmp_path, monkeypatch, restart):
    other = Other()
    other.up = False
    line = _sender(tmp_path, other)
    real = time.time_ns
    for k in range(6):
        monkeypatch.setattr(time, "time_ns", lambda k=k: real() - k * 3600 * 10 ** 9)          # one hour back each time
        line.send(_result(k, value=k % 2))
        if restart:
            with pytest.warns(RuntimeWarning, match="NOT sent"):
                line.close(0)
            line = _sender(tmp_path, other)
    other.up = True
    assert line.flush(10)
    line.close()
    assert other.parts == list(range(6))
    assert [r["delivery"]["sequence"] for r in other.got] == [1, 2, 3, 4, 5, 6]
    assert [r["delivery"]["newer"] for r in other.got] == [5, 4, 3, 2, 1, 0]
    assert [r["delivery"]["quality"] for r in other.got] == ["old"] * 5 + ["latest"]
    with _sender(tmp_path, other) as line:                                                    # an empty folder: the numbers go on
        line.send(_result(6))
        assert line.flush(10)
    assert other.got[-1]["delivery"]["sequence"] == 7


@pytest.mark.parametrize("damage", [b"\xff\xfe\x00", b"", b'{"format": "fullseye.insp', b"[]", "verdict"])
@pytest.mark.parametrize("which", [0, 1, 3])
def test_a_damaged_file_does_not_hold_up_the_others_and_is_said(tmp_path, caplog, damage, which):
    other = Other()
    other.up = False
    line = _sender(tmp_path, other)
    for k in range(4):
        line.send(_result(k, value=1))
    with pytest.warns(RuntimeWarning):
        line.close(0)
    p = tmp_path / _files(tmp_path, "r_")[which]
    if damage == "verdict":                                                                   # NG turned into OK on the disk
        damage = p.read_bytes().replace(b'"NG"', b'"OK"')
    p.write_bytes(damage)
    other.up = True
    line = _sender(tmp_path, other)
    assert line.flush(10)
    _until(lambda: line.status()["set_aside"] == 1)
    s = line.status()
    assert s["sent"] == 3 and s["pending"] == 0 and p.name in s["set_aside_why"]
    with pytest.warns(RuntimeWarning, match="1 results could not be sent"):
        line.close()
    assert other.parts == [k for k in range(4) if k != which] and all(r["verdict"] == "NG" for r in other.got)
    assert (tmp_path / ("bad_" + p.name)).read_bytes() == damage and "NOT sent" in caplog.text
    line = _sender(tmp_path, other)                                                           # it is still said after a restart, and not sent
    assert line.status()["set_aside"] == 1
    line.close()
    assert len(other.got) == 3


def test_one_that_the_other_side_never_takes(tmp_path):
    def refuse(r):
        if r["part"]["number"] == "A-1":
            raise ValueError("too large for pw-77")
    other = Other(refuse)
    line = _sender(tmp_path, other)
    for k in range(4):
        line.send(_result(k))
    assert line.flush(10)
    s = line.status()
    assert other.parts == [0, 2, 3] and s["sent"] == 3 and s["set_aside"] == 1
    assert "too large" in s["set_aside_why"] and "pw-77" not in s["set_aside_why"]
    with pytest.warns(RuntimeWarning, match="set aside"):
        line.close()


@pytest.mark.parametrize("down", ["connect", "refuses all"])
def test_a_line_that_is_down_sets_nothing_aside(tmp_path, down):
    def refuse(r):
        if other.closed:
            raise PermissionError("no access")
    other = Other(refuse)
    other.closed, other.up = True, down != "connect"
    line = _sender(tmp_path, other)
    for k in range(3):
        line.send(_result(k))
    time.sleep(1.5)
    _until(lambda: line.status()["delivering"] is False, 30)
    s = line.status()
    assert s["pending"] == 3 and s["set_aside"] == 0 and s["sent"] == 0 and s["delivering"] is False
    other.closed, other.up = False, True
    assert line.flush(10)
    line.close()
    assert other.parts == [0, 1, 2]


@pytest.mark.parametrize("mark_too", [False, True])
def test_a_confirmed_file_that_cannot_be_removed_is_not_sent_again(tmp_path, monkeypatch, mark_too):
    other = Other()
    line = _sender(tmp_path, other)
    remove, store = os.remove, line._store

    def held(path):
        if os.path.basename(path).startswith("r_%020d" % 1):
            raise PermissionError("in use")
        remove(path)
    rename = os.replace

    def held_too(path, to):                                                                   # Windows does not rename a file in use either
        if os.path.basename(path).startswith("r_%020d" % 1):
            raise PermissionError("in use")
        rename(path, to)
    monkeypatch.setattr(os, "remove", held)
    monkeypatch.setattr(os, "replace", held_too)
    if mark_too:
        def full(name, text):
            if name == "sent.json":
                raise OSError("disk full")
            store(name, text)
        monkeypatch.setattr(line, "_store", full)
    line.send(_result(0))
    _until(lambda: other.got)
    line.send(_result(1, value=1))
    if mark_too:
        time.sleep(1)
        _until(lambda: line.status()["delivering"] is False and "removed" in (line.status()["last_error"] or ""), 30)
        assert other.parts == [0] and line.status()["delivering"] is False and "removed" in line.status()["last_error"]
        monkeypatch.setattr(line, "_store", store)
    assert line.flush(10)
    line.close()
    assert other.parts == [0, 1]
    monkeypatch.setattr(os, "remove", remove)
    monkeypatch.setattr(os, "replace", rename)
    line = _sender(tmp_path, other)                                                           # before: the OK came again, after the NG
    assert line.flush(5)
    line.close()
    assert other.parts == [0, 1] and not _files(tmp_path, "r_")


def test_a_confirmed_result_never_counts_as_waiting_again(tmp_path, monkeypatch):
    """The sender removes a confirmed file while status() reads the folder: before, that result was counted as pending once more."""
    other = Other()
    with _sender(tmp_path, other) as line:
        line.send(_result(0))
        assert line.flush(10)
        _until(lambda: not _files(tmp_path, "r_") and not line._done)
        name, listdir = "r_%020d.json" % 1, os.listdir
        (tmp_path / name).write_text("{}", encoding="utf-8")                                  # confirmed, and not removed yet
        line._done.add(name)

        def meanwhile(folder):
            names = listdir(folder)
            if name in names:
                os.remove(tmp_path / name)
                line._done.discard(name)
            return names
        monkeypatch.setattr(os, "listdir", meanwhile)
        s = line.status()
        assert name not in listdir(tmp_path) and s["pending"] == 0 and s["sent"] == 1 and s["set_aside"] == 0


@pytest.mark.parametrize("trouble", ["none", "down", "no marks", "no removal", "nothing written", "one refused", "one refused, next damaged"])
def test_no_result_is_called_settled_before_it_is(tmp_path, monkeypatch, trouble):
    """At every step of the sender on the disk and on the line, also after a restart: what the receiver does not have and what is not
    set aside is counted in pending, and sent is never more than the receiver has. (What the sender lists as set aside is believed: a
    result that is listed there for a moment by mistake is not found.)"""
    stored, wrong, reads, line, inside = set(), [], [], None, threading.local()

    def look(where):
        if line is None or getattr(inside, "on", False) or not hasattr(line, "_error_at"):
            return
        inside.on = True
        try:
            want = set(stored)                                                                # before the reading: later ones may be missing in it
            s = line.status()
            aside = {int(n.rsplit("r_", 1)[1][:20]) for n in _files(tmp_path, "bad_")}
            aside |= {int(n[2:22]) for n in line._not_sent if n != line._trial}
            open_ = want - {r["delivery"]["sequence"] for r in other.got} - aside
            reads.append(where)
            if s["pending"] < len(open_) or s["sent"] > len(other.got) - before:
                wrong.append((where, s["pending"], s["sent"], sorted(open_)))
        finally:
            inside.on = False

    def refuse(r):
        look("before the confirmation")
        if trouble.startswith("one refused") and r["part"]["number"] == "A-1":
            raise ValueError("too big for the other side")
    other, before = Other(refuse), 0
    deliver, store = other.deliver, fs.ResultSender._store

    def told(text):
        deliver(text)
        look("after the confirmation")
    other.deliver = told

    def write(self, name, text):
        if trouble in ("no marks", "nothing written") and name in ("sent.json", "copy_of_sent.json"):
            look("a mark fails")
            raise OSError("disk full")
        store(self, name, text)
        look("written")
    monkeypatch.setattr(fs.ResultSender, "_store", write)

    def step(name, fails):
        real = getattr(os, name)

        def wrapped(path, *more, **kw):
            mine = os.path.basename(str(path)).startswith("r_") and os.path.dirname(str(path)) == str(tmp_path)
            if mine:
                look("before " + name)
                if fails:
                    raise PermissionError("in use")
            out = real(path, *more, **kw)
            if mine:
                look("after " + name)
            return out
        monkeypatch.setattr(os, name, wrapped)
    step("remove", trouble in ("no removal", "nothing written"))
    step("replace", trouble == "nothing written")

    other.up = trouble != "down"
    line = _sender(tmp_path, other, waits=(0.01,))
    for k in range(4):
        r = line.send(_result(k))
        stored.add(k + 1)
        assert r["pending"] + r["sent"] + r["set_aside"] >= 0
        if k == 2 and trouble.endswith("damaged"):
            (tmp_path / _files(tmp_path, "r_%020d" % 3)[0]).write_text("{}", encoding="utf-8") if _files(tmp_path, "r_%020d" % 3) else None
        look("sent %d" % k)
    line.flush(1.0)
    look("flushed")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        line.close(0.2)
    look("closed")
    last, line = line, None
    before = len(other.got)
    line = _sender(tmp_path, other)                                                           # a restart, the line as before
    look("started again")
    other.up = True
    line.flush(1.0)
    look("flushed again")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        line.close(0.2)
    assert not wrong, wrong[:5]
    assert len(reads) >= 12 and last is not line
    if trouble in ("none", "down", "no removal", "no marks"):
        assert other.parts == [0, 1, 2, 3]


def test_an_error_while_setting_aside_does_not_leave_a_trial_open(tmp_path, monkeypatch):
    def refuse(r):
        if r["part"]["number"] == "A-0":
            raise ValueError("too big for the other side")
    other, failed = Other(refuse), []
    other.up = False
    line = _sender(tmp_path, other)
    real = line._set_aside

    def broken(name, why):
        if not failed:
            failed.append(name)
            raise RuntimeError("no memory")
        real(name, why)
    monkeypatch.setattr(line, "_set_aside", broken)
    for k in range(2):
        line.send(_result(k))
    other.up = True
    line._wake.set()
    _until(lambda: failed and line._trial is None)
    line.send(_result(2))
    assert line.flush(10)
    s = line.status()
    assert other.parts == [1, 2] and s["pending"] == 0 and s["set_aside"] == 1 and s["sent"] == 2
    line.close()


MARKS = {"fits": None, "gone": "gone", "empty": "", "cut": '{"sequence": 5, "conf', "no list": '{"sequence": 5}', "text": '{"sequence": "5", "not_sent": [], "confirmed": []}',
         "negative": '{"sequence": -1, "not_sent": [], "confirmed": []}', "huge": '{"sequence": %d, "not_sent": [], "confirmed": []}' % 10 ** 30,
         "ahead": '{"sequence": 1000, "not_sent": [], "confirmed": []}', "turned back": '{"sequence": 2, "not_sent": [], "confirmed": []}',
         "foreign names": '{"sequence": 5, "not_sent": ["x"], "confirmed": ["r_1.json", 7]}'}


@pytest.mark.parametrize("waiting", ["own", "copied", "both"])
@pytest.mark.parametrize("mark", list(MARKS))
def test_nothing_that_was_not_confirmed_ever_disappears(tmp_path, mark, waiting):
    """What waits x what sent.json says: every result has arrived, or is in the folder as bad_... and counted. Nothing arrives after a newer own one."""
    a, b, other = tmp_path / "a", tmp_path / "b", Other()
    other.up = False
    line = _sender(b, other)                                                                  # another PC: three NG that never went out
    for k in (101, 102, 103):
        line.send(_result(k, value=1))
    with pytest.warns(RuntimeWarning):
        line.close(0)
    other.up = True
    with _sender(a, other) as line:
        for k in range(5):
            line.send(_result(k))
        assert line.flush(10)
    want = set()
    if waiting != "copied":
        other.up = False
        line = _sender(a, other)
        for k in (5, 6):
            line.send(_result(k, value=1))
        with pytest.warns(RuntimeWarning):
            line.close(0)
        want |= {5, 6}
        other.up = True
    if waiting != "own":
        for n in _files(b, "r_"):
            (a / n).write_bytes((b / n).read_bytes())
        want |= {101, 102, 103}
    if mark == "gone":
        (a / "sent.json").unlink()
    elif mark != "fits":
        (a / "sent.json").write_text(MARKS[mark], encoding="utf-8")
    other.got.clear()
    line = _sender(a, other)
    assert line.flush(10)
    s = line.status()
    bad = [json.loads((a / n).read_text(encoding="utf-8"))["part"]["number"] for n in _files(a, "bad_")]
    assert sorted(other.parts + [int(x[2:]) for x in bad]) == sorted(want)
    assert s["sent"] == len(other.got) and s["set_aside"] == len(bad) and s["pending"] == 0
    assert bool(s["set_aside_why"]) == bool(bad)
    if mark == "fits":
        assert set(other.parts) == want & {5, 6}
    assert [k for k in other.parts if k < 100] == sorted(k for k in other.parts if k < 100)
    assert all(r["delivery"]["quality"] == "old" for r in other.got[:-1])
    line.send(_result(7))
    assert line.flush(10) and other.parts[-1] == 7 and other.got[-1]["delivery"]["quality"] == "latest"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        line.close()


def test_copied_into_the_folder_while_it_is_in_use(tmp_path):
    other = Other()
    line = _sender(tmp_path / "a", other)
    for k in range(3):
        line.send(_result(k))
    assert line.flush(10)
    other2 = Other()
    other2.up = False
    b = _sender(tmp_path / "b", other2)
    b.send(_result(100))
    with pytest.warns(RuntimeWarning):
        b.close(0)
    n = _files(tmp_path / "b", "r_")[0]
    os.replace(tmp_path / "b" / n, tmp_path / "a" / n)
    line.send(_result(3))
    assert line.flush(10)
    _until(lambda: line.status()["set_aside"] == 1)
    assert other.parts == [0, 1, 2, 3]
    with pytest.warns(RuntimeWarning, match="set aside"):
        line.close()


def test_a_file_with_the_name_of_another_result_is_not_sent_nor_deleted(tmp_path):
    other = Other()
    other.up = False
    line = _sender(tmp_path, other)
    line.send(_result(0))
    line.send(_result(1, value=1))
    with pytest.warns(RuntimeWarning):
        line.close(0)
    x, y = _files(tmp_path, "r_")
    (tmp_path / y).write_bytes((tmp_path / x).read_bytes())                                   # the OK of part 0 under the name of the NG of part 1
    (tmp_path / ("bad_" + y)).write_bytes(b"an older one")
    other.up = True
    line = _sender(tmp_path, other)
    assert line.flush(10)
    _until(lambda: line.status()["set_aside"] == 2)
    with pytest.warns(RuntimeWarning):
        line.close()
    assert other.parts == [0] and (tmp_path / ("bad_" + y)).read_bytes() == b"an older one" and len(_files(tmp_path, "bad_bad_")) == 1


def test_one_sender_per_folder(tmp_path):
    line = _sender(tmp_path, Other())
    with pytest.raises(ValueError, match="another sender"):
        fs.ResultSender("mqtt://127.0.0.1:9/r", outbox=tmp_path)
    line.close()
    fs.ResultSender("mqtt://127.0.0.1:9/r", outbox=tmp_path).close()


def test_the_folder_is_gone(tmp_path):
    import shutil
    line = _sender(tmp_path / "o", Other())
    line._held.close()                                                                        # Windows does not remove an open file
    shutil.rmtree(tmp_path / "o")
    assert line.flush(0.2) is False and line.status()["pending"] == -1
    with pytest.warns(RuntimeWarning, match="NOT stored"):
        assert line.send(_result(0))["state"] == "lost"
    with pytest.warns(RuntimeWarning, match="is gone"):
        line.close(0)


@pytest.mark.parametrize("address", ["mqtt://line:Se/cret@127.0.0.1/r", "mqtt://line:12/cret@127.0.0.1/r", "mqtt://line:Se?cret@127.0.0.1/r",
                                     "mqtt://line:Se#cret@127.0.0.1/r", "mqtt://line:Se[cret@127.0.0.1/r", "mqtt://line:Se\u2100cret@127.0.0.1/r",
                                     "mqtt://127.0.0.1:Secret/r", "opc.tcp://line:Se/cret@127.0.0.1:4840", "mqtt://localhost:12/cret@127.0.0.1/r"])
def test_a_password_in_the_address_is_not_shown(tmp_path, address):
    import traceback
    with pytest.raises(ValueError) as e:
        fs.ResultSender(address, outbox=tmp_path / "o", allow_remote=True, allow_plain=True, **({"node": "i=1"} if "opc" in address else {}))
    shown = "".join(traceback.format_exception(None, e.value, None))
    assert "cret" not in shown and "Se" not in shown.replace("ResultSender", "")
    assert not (tmp_path / "o").exists()


PROXIES = ("mqtt_proxy", "mqtts_proxy", "all_proxy", "http_proxy", "https_proxy", "socks_proxy", "opc_tcp_proxy", "opc.tcp_proxy")


@pytest.fixture
def trap(monkeypatch):
    """A proxy on this PC that nobody allowed, in every variable of the environment. Gives the list of who came to it."""
    import socket
    import threading
    came = []
    s = socket.create_server(("127.0.0.1", 0))

    def accept():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            came.append("connected")
            c.close()
    threading.Thread(target=accept, daemon=True).start()
    for name in PROXIES:
        for n in (name, name.upper()):
            monkeypatch.setenv(n, "http://127.0.0.1:%d" % s.getsockname()[1])
    monkeypatch.setenv("no_proxy", "")
    monkeypatch.setenv("NO_PROXY", "")
    yield came, s.getsockname()[1]
    s.close()


@pytest.mark.parametrize("how", ["environment", "default of PySocks"])
def test_mqtt_does_not_use_a_proxy(tmp_path, monkeypatch, trap, how):
    """PySocks need not be installed: a stand-in for it goes to the proxy that paho asks for."""
    import socket
    import types
    mqtt = pytest.importorskip("paho.mqtt.client")
    from test_bridge_send_2026_12_27 import Broker
    came, port = trap

    def through(addr, timeout=None, source_address=None, proxy_addr=None, proxy_port=None, **_):
        return socket.create_connection((proxy_addr, proxy_port), timeout)
    default = (3, "127.0.0.1", port, True, None, None) if how != "environment" else None
    monkeypatch.setattr(mqtt, "socks", types.SimpleNamespace(HTTP=3, SOCKS5=2, SOCKS4=1, create_connection=through,
                                                             get_default_proxy=lambda: default), raising=False)
    if how != "environment":
        for name in PROXIES:
            monkeypatch.delenv(name, raising=False)
            monkeypatch.delenv(name.upper(), raising=False)
    b = Broker()
    plain = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2) if hasattr(mqtt, "CallbackAPIVersion") else mqtt.Client()
    try:
        plain.connect("127.0.0.1", b.port)
    except Exception:                                                                         # noqa: BLE001 (the trap hangs up)
        pass
    _until(lambda: came)                                                                      # the trap works: paho itself goes to it
    came.clear()
    with fs.ResultSender("mqtt://127.0.0.1:%d/r" % b.port, outbox=tmp_path) as line:
        line.send(_result(0))
        assert line.flush(10), line.status()
    assert not came and len(b.got) == 1
    b.close()


def test_a_paho_that_cannot_be_kept_from_a_proxy_is_not_used(tmp_path, monkeypatch, trap):
    mqtt = pytest.importorskip("paho.mqtt.client")
    monkeypatch.delattr(mqtt.Client, "_get_proxy")
    line = fs.ResultSender("mqtt://127.0.0.1:9/r", outbox=tmp_path)
    line.send(_result(0))
    _until(lambda: line.status()["last_error"])
    assert "mqtt_proxy" in line.status()["last_error"] and line.status()["pending"] == 1 and not trap[0]
    with pytest.warns(RuntimeWarning):
        line.close(0)


def test_opcua_does_not_use_a_proxy(tmp_path, trap):
    import warnings
    sync = pytest.importorskip("asyncua.sync")
    from test_bridge_send_2026_12_27 import _free_port
    url = "opc.tcp://127.0.0.1:%d/" % _free_port()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        server = sync.Server()
        server.set_endpoint(url)
        var = server.nodes.objects.add_variable(server.register_namespace("urn:test"), "Result", "")
        var.set_writable()
        server.start()
    try:
        with fs.ResultSender(url, outbox=tmp_path, node=var.nodeid.to_string()) as line:
            line.send(_result(0))
            assert line.flush(20), line.status()
        assert fs.result_read(var.read_value())["part"]["number"] == "A-0" and not trap[0]
    finally:
        server.stop()


# ---- the verdict ---------------------------------------------------------- #
def test_ok_with_a_reason_why_not_is_refused():
    r = fs.result_make({"n": 0}, {"n": {"max": 0}}, {"n": "1"}, part="A", refused="no part in the picture", **WHO)
    assert r["verdict"] == "unknown"
    for v in ("OK", "NG"):
        with pytest.raises(ValueError):
            fs.result_check({**r, "verdict": v})
    r = _result(0)
    r["items"][0]["reason"] = "could not be measured"
    with pytest.raises(ValueError, match="reason"):
        fs.result_check(r)


@pytest.mark.parametrize("refused, text", [
    ("a\nb\tc", "a b c"), ("", "no reason given"), ("\n", "no reason given"), (True, "no reason given"), (ValueError("x\ny"), "ValueError: x y"),
    (ValueError(), "ValueError:"), (["a", "b\r\n"], "a"), ("暗い\u3000写真", "暗い 写真")])
def test_a_refused_part_always_has_a_result(refused, text):
    r = fs.result_make({"n": 0}, {"n": {"max": 0}}, {"n": "1"}, part="A", refused=refused, **WHO)
    assert r["verdict"] == "unknown" and r["reasons"][0] == text
    assert fs.result_read(fs.result_text(r)) == r


@pytest.mark.parametrize("refused", [np.True_, np.bool_(1), 1, np.int64(2), 0.5, np.float32(1), np.array(True), np.array([True]), [np.False_, np.True_], float("nan"),
                                     np.str_("too dark"), np.array(["too dark"])])
def test_refused_from_numpy(refused):
    r = fs.result_make({"n": 0}, {"n": {"max": 0}}, {"n": "1"}, part="A", refused=refused, **WHO)
    assert r["verdict"] == "unknown" and r["reasons"] == ["too dark" if "dark" in str(refused) else "no reason given"]
    assert fs.result_read(fs.result_text(r)) == r


def test_the_other_fields_take_numpy():
    r = fs.result_make({"n": np.float32(2), "b": np.True_, "k": np.array(3), "t": np.str_("A")},
                       {"n": {"nominal": np.float64(2), "tol": np.float32(0.5)}, "b": {"eq": np.True_}, "k": {"in": np.array([3, 4])}, "t": {"eq": np.str_("A")}},
                       {"n": "mm", "k": "1"}, part=np.str_("A"), settings={"on": np.False_, "k": np.arange(3), "g": np.float32(0.5)},
                       notes=np.array(["x"]), **WHO)
    assert r["verdict"] == "OK" and r["pipeline"]["settings"] == {"on": False, "k": [0, 1, 2], "g": 0.5} and r["notes"] == ["x"]
    assert fs.result_read(fs.result_text(r)) == r


@pytest.mark.parametrize("refused", [None, False, [], (), 0, np.False_, np.bool_(0), np.int64(0), np.array(False), [np.False_], np.array([])])
def test_not_refused(refused):
    assert fs.result_make({"n": 0}, {"n": {"max": 0}}, {"n": "1"}, part="A", refused=refused, **WHO)["verdict"] == "OK"


def test_names_with_a_wide_space_and_reasons_with_line_breaks():
    r = fs.result_make({"幅\u3000左": None}, {"幅\u3000左": {"max": 1}}, {"幅\u3000左": "mm"}, part="部品\u3000A", reasons={"幅\u3000左": "no\nedge"},
                       notes=["a\nb"], **WHO)
    assert r["part"]["number"] == "部品\u3000A" and r["items"][0]["reason"] == "no edge" and r["notes"] == ["a b"]
    assert fs.result_read(fs.result_text(r)) == r
    with pytest.raises(ValueError):
        fs.result_make({}, {}, {}, part="A\n1", **WHO)                                       # a number of a part is not changed in silence


BIG = 123456789012345678


@pytest.mark.parametrize("value, rule, want", [
    (BIG, {"eq": BIG}, "OK"), (BIG + 1, {"eq": BIG}, "NG"), (np.int64(BIG + 1), {"eq": BIG}, "NG"), (np.int64(BIG), {"eq": BIG}, "OK"),
    (BIG + 1, {"in": [BIG, BIG + 2]}, "NG"), (BIG + 2, {"in": [BIG, BIG + 2]}, "OK"), (BIG + 1, {"max": BIG}, "NG"), (BIG - 1, {"min": BIG}, "NG"),
    (BIG + 2, {"nominal": BIG, "tol": 1}, "NG"), (BIG + 1, {"nominal": BIG, "tol": 1}, "OK"),
    (10 ** 400, {"max": 5}, "NG"), (10 ** 400, {"eq": 10 ** 400}, "OK"), (10 ** 400, {"nominal": 0.5, "tol": 1.0}, "NG"),
    (4, {"eq": 4.0}, "OK"), (4.0, {"eq": 4}, "OK"), (np.float32(0.5), {"eq": 0.5}, "OK"), (3.05, {"nominal": 3.0, "tol": 0.05}, None),
    (True, {"eq": 1}, "OK"), (1, {"eq": True}, "OK"), (True, {"eq": True}, "OK"), (np.True_, {"eq": True}, "OK"), (np.True_, {"eq": 1}, "OK"),
    (False, {"eq": 0}, "OK"), (False, {"in": [0, 1]}, "OK"), (np.False_, {"in": [0]}, "OK"), (1.0, {"eq": True}, "OK"),
    (False, {"eq": 1}, "NG"), (np.False_, {"eq": True}, "NG"), (True, {"eq": 0}, "NG"), (2, {"eq": True}, "NG"), (True, {"min": 0}, "unknown"),
    ("A", {"in": ["A", "B"]}, "OK"), ("A", {"eq": 1}, "NG")])
def test_numbers_are_compared_exactly(value, rule, want):
    v = fs.judge({"n": value}, {"n": rule})
    if want is None:                                                                          # as before, whatever the last bit says
        assert v.status == ("ok" if abs(3.05 - 3.0) <= 0.05 else "ng")
        return
    assert {"ok": "OK", "ng": "NG", "error": "unknown"}[v.status] == want
    r = fs.result_make({"n": value}, {"n": rule}, {"n": "1"}, part="A", **WHO)
    assert r["verdict"] == want
    back = fs.result_read(fs.result_text(r))
    assert back["verdict"] == want
    t = fs.result_table(back)
    assert t["part_verdict"][0] == want
    if isinstance(value, int) and value > 2 ** 53 and float(min(value, 2 ** 1000)) != value:
        assert t["text"][0] == str(value)


@pytest.mark.parametrize("text", [None, 5, {}, "\ud800", '{"a": 1e999}'])
def test_read_refuses_with_one_kind_of_error(text):
    with pytest.raises(ValueError):
        fs.result_read(text)


def test_schema_knows_the_new_rules():
    jsonschema = pytest.importorskip("jsonschema")
    v = jsonschema.Draft202012Validator(fs.result_schema())
    r = json.loads(fs.result_text(_result(0)))
    d = {"sequence": 3, "stored": "2026-12-27T10:00:00+00:00", "sent": "2026-12-27T10:00:01+00:00", "newer": 0, "quality": "latest"}
    v.validate({**r, "delivery": d})
    fs.result_check({**r, "delivery": d})
    assert not v.is_valid({**r, "reasons": ["too dark"]})
    for bad in ({"newer": 2}, {"sequence": 0}, {"sequence": True}, {"quality": "good"}, {"sent": "now"}, {"more": 1}):
        with pytest.raises(ValueError):
            fs.result_check({**r, "delivery": {**d, **bad}})
