# -*- coding: utf-8 -*-
"""signal_verdict / signal_result: what a PLC can see on the lines, after every single write.

The table of what is expected (previous state x new verdict x which write fails):

| the new verdict | writes | the lines afterwards | the call |
|---|---|---|---|
| ok / ng / error / timeout | all succeed | only the line of the new verdict | returns it |
| not known (another word, None, a number, not in ``coils``) | all succeed | none | ValueError |
| any | one write that sets a line low fails, its second try succeeds | as if nothing had failed | as if nothing had failed |
| any | setting "ok" low fails for good | as before, nothing new is set high | DeviceError, "may still be high" |
| any | setting another line low fails for good | "ok" low, nothing new is set high | DeviceError |
| any | setting the new line high fails | that line is set low again | DeviceError |

and at every moment, whatever fails: "ok" is never high together with another line.
A write that fails may have been carried out all the same (the answer was lost); both are tried.
"""
import itertools

import numpy as np
import pytest

import device
from device import DeviceError

COILS = {"ok": 0, "ng": 1, "error": 2, "timeout": 3}
BEFORE = [None, "ok", "ng", "error", "timeout"]
UNKNOWN = ["unknown", "bogus", "", None, 123, object()]


class Lines:
    """Outputs that remember every write and what was high after it.  ``fails(n, pin, value)`` says which writes fail."""

    def __init__(self, before=None, fails=None, carried_out=False):
        self.high = set() if before is None else {before}
        self.fails, self.carried_out = fails or (lambda n, pin, value: False), carried_out
        self.writes, self.moments = [], [set(self.high)]

    def set(self, pin, value=True):
        n = len(self.writes)
        self.writes.append((pin, bool(value)))
        bad = self.fails(n, pin, bool(value))
        if not bad or self.carried_out:
            (self.high.add if value else self.high.discard)(pin)
        self.moments.append(set(self.high))
        if bad:
            raise OSError("write %d lost" % n)


def _never_good_and_something_else(io, ok_pin=0):
    assert all(not (ok_pin in m and len(m) > 1) for m in io.moments), io.moments


FAILS = {"none": lambda n, p, v: False}
for _k in range(6):
    FAILS["write %d" % _k] = lambda n, p, v, k=_k: n == k
    FAILS["from write %d on" % _k] = lambda n, p, v, k=_k: n >= k
for _p in range(4):
    FAILS["pin %d low" % _p] = lambda n, p, v, q=_p: p == q and not v
    FAILS["pin %d high" % _p] = lambda n, p, v, q=_p: p == q and v


def _check(io, call, target, before_ok, ok_pin=0):
    """One cell of the table; ``target`` is the pin that has to end up high, or None for a verdict nobody knows."""
    failed = []
    inner = io.fails
    io.fails = lambda n, p, v: bool(inner(n, p, v)) and (failed.append((p, v)) or True)
    error = None
    try:
        call()
    except (ValueError, DeviceError) as exc:
        error = exc
    _never_good_and_something_else(io, ok_pin)
    raised = [p for p, v in io.writes if v]
    lowered = [w for w in failed if not w[1]]
    assert sum(v for _, v in io.writes) <= 1                     # setting a line high is never repeated
    if not failed or (len(failed) == 1 and lowered and io.writes.count(lowered[0]) == 2):
        assert io.high == (set() if target is None else {target})
        assert (type(error) is ValueError) if target is None else error is None
        return
    assert isinstance(error, DeviceError)                        # a write that failed for good is never kept quiet
    assert isinstance(error.__cause__, OSError)
    if target is None or (lowered and not raised):
        assert not raised                                        # not all low for certain: nothing new goes high
    if ok_pin in io.high:                                        # only when "ok" could not be set low, and then it says so
        assert failed.count((ok_pin, False)) and "may still be high" in str(error)
        assert before_ok or target == ok_pin


@pytest.mark.parametrize("carried_out", [False, True])
@pytest.mark.parametrize("fails", list(FAILS))
@pytest.mark.parametrize("before", BEFORE)
def test_signal_verdict_table(before, fails, carried_out):
    for new in list(COILS) + UNKNOWN:
        io = Lines(None if before is None else COILS[before], FAILS[fails], carried_out)
        target = COILS.get(new) if isinstance(new, str) else None
        _check(io, lambda: device.signal_verdict(io, new), target, before == "ok")


@pytest.mark.parametrize("carried_out", [False, True])
@pytest.mark.parametrize("fails", list(FAILS))
@pytest.mark.parametrize("before", [None, 0, 1])
def test_signal_result_table(before, fails, carried_out):
    for new, target in [(True, 0), (False, 1), ("NG", None), (float("nan"), None)]:
        io = Lines(before, FAILS[fails], carried_out)
        _check(io, lambda: device.signal_result(io, new), target, before == 0)


@pytest.mark.parametrize("before, after", list(itertools.product(COILS, repeat=2)))
def test_order_all_low_then_one_high(before, after):
    io = Lines(COILS[before])
    assert device.signal_verdict(io, after) == after
    assert io.writes == [(0, False), (1, False), (2, False), (3, False), (COILS[after], True)]


def test_ok_goes_low_first_whatever_the_order_of_the_map():
    io = Lines(7)
    device.signal_verdict(io, "ng", coils={"ng": 5, "error": 6, "ok": 7})
    assert io.writes[0] == (7, False) and io.high == {5}


def test_a_state_that_the_map_does_not_have_leaves_no_ok():
    io = Lines(0)
    with pytest.raises(ValueError, match="set low"):
        device.signal_verdict(io, "error", coils={"ok": 0, "ng": 1})
    assert io.high == set()


def test_another_state_on_the_line_of_ok_is_refused_two_faults_may_share():
    io = Lines(0)
    with pytest.raises(ValueError, match="the same line"):
        device.signal_verdict(io, "ng", coils={"ok": 0, "ng": 0})
    assert io.high == set()
    io = Lines(0)
    with pytest.raises(ValueError, match="the same line"):
        device.signal_result(io, False, pass_pin=0, fail_pin=0)
    assert io.high == set()
    io = Lines(0)
    device.signal_verdict(io, "error", coils={"ok": 0, "ng": 1, "error": 2, "timeout": 2})
    assert io.high == {2}


def test_ok_that_cannot_go_low_is_said():
    io = Lines(0, lambda n, p, v: True)
    with pytest.raises(DeviceError, match="may still be high"):
        device.signal_verdict(io, "ng")
    assert io.high == {0} and not any(v for _, v in io.writes)
    assert issubclass(DeviceError, RuntimeError)


@pytest.mark.parametrize("ok, want", [(True, 0), (False, 1), (np.bool_(True), 0), (np.bool_(False), 1), (1, 0), (0, 1),
                                      (5, 0), (0.5, 0), (np.int64(0), 1), (np.array(True), 0), (np.array([False]), 1),
                                      (None, 1)])
def test_signal_result_takes_what_it_took(ok, want):
    io = Lines(1 - want)
    assert device.signal_result(io, ok) is (want == 0)
    assert io.high == {want}


class _Verdict:
    status = "ng"


@pytest.mark.parametrize("ok", ["OK", "NG", "unknown", "", _Verdict(), {"status": "ng"}, ["a scratch"], float("nan"),
                                np.nan, np.array([True, False]), object()])
def test_signal_result_refuses_what_is_no_yes_or_no(ok):
    """Every one of these but "" is true to Python, so an NG verdict drove the line of a good part."""
    io = Lines(0)
    with pytest.raises(ValueError, match="set low"):
        device.signal_result(io, ok)
    assert io.high == set()


def test_over_modbus_when_the_plc_is_gone():
    """The real client: ok, then the PLC no longer answers, then ng.  The call says that "ok" may still be high."""
    import fullseye_comm as comm
    srv = comm.ModbusTcpServer(port=0).start()
    try:
        io = device.DigitalIO("modbus", host="127.0.0.1", port=srv.port)
        device.signal_verdict(io, "ng")
        device.signal_verdict(io, "ok")
        assert [io.get(p) for p in range(4)] == [True, False, False, False]
        with pytest.raises(ValueError):
            device.signal_verdict(io, "unknown")
        assert not any(io.get(p) for p in range(4))
        device.signal_verdict(io, "ok")
        srv.stop()
        io._ch.sock.close()
        with pytest.raises(DeviceError, match="may still be high"):
            device.signal_verdict(io, "ng")
        io.close()
    finally:
        srv.stop()
