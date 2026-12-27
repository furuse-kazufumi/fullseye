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
import time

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


def _until(f, seconds=10):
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
    monkeypatch.setattr(os, "remove", held)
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
        assert other.parts == [0] and line.status()["delivering"] is False and "removed" in line.status()["last_error"]
        monkeypatch.setattr(line, "_store", store)
    assert line.flush(10)
    line.close()
    assert other.parts == [0, 1]
    monkeypatch.setattr(os, "remove", remove)
    line = _sender(tmp_path, other)                                                           # before: the OK came again, after the NG
    assert line.flush(5)
    line.close()
    assert other.parts == [0, 1] and not _files(tmp_path, "r_")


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


@pytest.mark.parametrize("refused", [None, False, [], ()])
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
    (10 ** 400, {"max": 5}, "NG"), (10 ** 400, {"eq": 10 ** 400}, "OK"), (10 ** 400, {"nominal": 0.5, "tol": 1.0}, "unknown"),
    (4, {"eq": 4.0}, "OK"), (4.0, {"eq": 4}, "OK"), (np.float32(0.5), {"eq": 0.5}, "OK"), (3.05, {"nominal": 3.0, "tol": 0.05}, None),
    (True, {"eq": 1}, "NG"), (1, {"eq": True}, "NG"), (True, {"eq": True}, "OK"), (np.True_, {"eq": True}, "OK"), (False, {"in": [0, 1]}, "NG"),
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
