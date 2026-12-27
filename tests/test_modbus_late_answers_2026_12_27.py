# -*- coding: utf-8 -*-
"""Modbus: an answer counts only for the request it belongs to.  The PLC here is a fake on 127.0.0.1 that answers as told.

| the PLC | the call | the connection | the next call |
|---|---|---|---|
| answers late (after the timeout) | CommError and TimeoutError, "not known whether" | closed | on a new connection, its own answer |
| other number / unit / function / address / value / length | CommError | closed | on a new connection |
| closes in the middle of an answer, or stops there | CommError | closed | on a new connection |
| refuses (exception answer) | CommError without "not known" | stays | on the same connection |
"""
import socket
import struct
import threading
import time

import pytest

import device
from fullseye_comm import CommError, ModbusRtuChannel, ModbusRtuLoopback, ModbusTcpChannel, modbus_build_pdu, modbus_rtu_frame


class Plc:
    """``script(n, frame, answer)`` returns what is sent for the n-th request: bytes, a list of (wait, bytes), or None to hang up."""

    def __init__(self, script=lambda n, f, a: a):
        self.script, self.coils, self.regs, self.n, self.log, self.conns = script, {}, {0: 11, 1: 22}, 0, [], 0
        self.s = socket.create_server(("127.0.0.1", 0))
        self.port = self.s.getsockname()[1]
        self.socks = []
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                c, _ = self.s.accept()
            except OSError:
                return
            self.conns += 1
            self.socks.append(c)
            threading.Thread(target=self._talk, args=(c, self.conns), daemon=True).start()

    def _talk(self, c, conn):
        try:
            while True:
                f = c.recv(300)
                if not f:
                    return
                n, self.n = self.n, self.n + 1
                fc, addr, val = struct.unpack(">BHH", f[7:12])
                self.log.append((conn, fc, addr, val))
                if fc == 5:
                    pdu = f[7:12]
                    self.coils[addr] = val == 0xFF00
                elif fc == 1:
                    pdu = bytes([1, 1, sum(self.coils.get(addr + i, False) << i for i in range(val))])
                else:
                    pdu = bytes([fc, 2 * val]) + b"".join(struct.pack(">H", self.regs.get(addr + i, 0)) for i in range(val))
                out = self.script(n, f, _frame(f, pdu))
                if out is None:
                    return
                for wait, data in out if isinstance(out, list) else [(0, out)]:
                    time.sleep(wait)
                    c.sendall(data)
        except OSError:
            pass
        finally:
            c.close()

    def close(self):
        try:
            self.s.shutdown(socket.SHUT_RDWR)                             # Linux: close() alone lets the waiting accept() take one more
        except OSError:
            pass                                                          # Windows: not connected; there close() is enough
        self.s.close()


def _frame(request, pdu, **other):
    tid, unit = other.get("tid", struct.unpack(">H", request[:2])[0]), other.get("unit", request[6])
    return struct.pack(">HHHB", tid, other.get("proto", 0), len(pdu) + 1, unit) + pdu


@pytest.fixture
def plc():
    made = []

    def make(script):
        p = Plc(script)
        made.append(p)
        return p, ModbusTcpChannel("127.0.0.1", p.port, timeout=1.0)
    yield make
    for p in made:
        p.close()


def test_late_answer_is_not_the_answer_to_the_next_write(plc):
    """Before: the second write was refused by the PLC and came back as True."""
    p, ch = plc(lambda n, f, a: [(1.5, a)] if n == 0 else _frame(f, bytes([f[7] | 0x80, 4])))
    with pytest.raises(CommError, match="not known whether") as e:
        ch.write("coil", 9, True)
    assert isinstance(e.value, TimeoutError)
    time.sleep(1.0)
    with pytest.raises(CommError, match="exception 0x04") as e:
        ch.write("coil", 0, False)
    assert "not known" not in str(e.value)
    assert [x[0] for x in p.log] == [1, 2]


def test_late_answer_is_not_the_answer_to_the_next_read(plc):
    p, ch = plc(lambda n, f, a: [(1.5, a)] if n == 0 else a)
    with pytest.raises(TimeoutError, match="nothing was read"):
        ch.read("holding", 0, 1)
    time.sleep(1.0)
    assert ch.read("holding", 1, 1) == [22]
    assert p.conns == 2


@pytest.mark.parametrize("wrong", [
    lambda f, a: _frame(f, a[7:], tid=7777), lambda f, a: _frame(f, a[7:], unit=9), lambda f, a: _frame(f, a[7:], proto=1),
    lambda f, a: _frame(f, b"\x06" + a[8:]), lambda f, a: _frame(f, a[7:8] + b"\x00\x63" + a[10:]),
    lambda f, a: _frame(f, a[7:10] + b"\x12\x34"), lambda f, a: _frame(f, a[7:11]), lambda f, a: _frame(f, a[7:] + b"\0"),
    lambda f, a: _frame(f, b"\x86\x02"), lambda f, a: a[:4] + b"\0\0" + a[6:], lambda f, a: a[:4] + b"\xff\xff" + a[6:],
    lambda f, a: [(0, a[:9]), (2.0, a[9:])]],
    ids=["number", "unit", "protocol", "function", "address", "value", "short", "long", "refusal of another function", "length 0",
         "length 65535", "stops in the middle"])
@pytest.mark.parametrize("what", ["write", "read"])
def test_an_answer_that_does_not_fit(plc, wrong, what, request):
    p, ch = plc(lambda n, f, a: wrong(f, a) if n == 0 else a)
    call = (lambda: ch.write("coil", 3, True)) if what == "write" else (lambda: ch.read("holding", 0, 2))
    with pytest.raises(CommError, match="not known whether" if what == "write" else "nothing was read"):
        call()
    assert ch.sock is None
    assert call() == (True if what == "write" else [11, 22])
    assert p.conns == 2


def test_cut_in_the_middle_and_gone_for_good(plc):
    p, ch = plc(lambda n, f, a: None if n == 0 else a)
    with pytest.raises(CommError, match="not known whether"):
        ch.write("coil", 3, True)
    p.close()
    time.sleep(0.05)
    with pytest.raises(CommError, match="nothing was sent") as e:
        ch.write("coil", 3, True)
    assert isinstance(e.value, OSError)
    ch.close()
    with pytest.raises(CommError, match="not open"):                      # closed by the caller: it stays closed
        ch.write("coil", 3, True)


def test_a_refusal_keeps_the_connection(plc):
    p, ch = plc(lambda n, f, a: _frame(f, bytes([f[7] | 0x80, 2])) if n == 0 else a)
    with pytest.raises(CommError, match="exception 0x02"):
        ch.write("coil", 3, True)
    assert ch.write("coil", 3, True) is True and p.conns == 1


def test_the_second_try_to_lower_ok_is_on_a_new_connection(plc):
    hang = {4 + 1}                                                        # "ok" takes 5 writes; the next one is ok -> low
    p, ch = plc(lambda n, f, a: [(1.5, a)] if n in hang else a)
    io = device.DigitalIO("memory")
    io.backend, io._ch = "modbus", ch
    device.signal_verdict(io, "ok")
    with pytest.raises(device.DeviceError, match="not known whether"):
        device.signal_verdict(io, "ng")
    assert p.log[5:] == [(1, 5, 0, 0), (2, 5, 0, 0)]                      # twice "ok" low, the second on connection 2, no "ng"
    assert not any(p.coils.values())
    assert device.signal_verdict(io, "ng") == "ng" and p.coils[1] and not p.coils[0]


class LatePlc(Plc):
    """A device that carries out a request without an answer only later, when ``carry_out`` is called."""

    def __init__(self, silent):
        self.kept = []

        def script(n, f, a):
            if n not in silent:
                return a
            addr, val = struct.unpack(">HH", f[8:12])
            self.coils[addr] = self.before.get(addr, False)               # not carried out yet
            self.kept.append((addr, val == 0xFF00))
            return b""
        self.before = {}
        super().__init__(script)

    def carry_out(self):
        for addr, on in self.kept:
            self.coils[addr] = on


def test_a_device_that_carries_out_an_old_request_later():
    """Part 1: "ok" high gets no answer.  Part 2, ng: the first "ok" low gets none either.  Then the old requests come through.

    Expected: neither call says that all went well, so nobody takes the lines [1, ...] for a good part.
    """
    p = LatePlc({4, 6})                                                   # 0-3 low, 4 "ok" high, 5 "ok" low again, 6 "ok" low of part 2
    try:
        with device.DigitalIO("modbus", host="127.0.0.1", port=p.port, timeout=1.0) as io:
            with pytest.raises(device.DeviceError, match="can still set it high"):
                device.signal_verdict(io, "ok")
            with pytest.raises(device.DeviceError, match="second try only"):
                device.signal_verdict(io, "ng")
            p.carry_out()
            assert not any(p.coils.get(k) for k in (1, 2, 3))             # never "ok" and another line after a call that said it went well
            assert device.signal_verdict(io, "ng") == "ng" and p.coils == {0: False, 1: True, 2: False, 3: False}
    finally:
        p.close()


@pytest.mark.parametrize("verdict", ["ok", "ng"])
def test_a_plc_that_closed_an_idle_connection_costs_no_verdict(plc, verdict):
    p, ch = plc(lambda n, f, a: a)
    ch.close()
    with device.DigitalIO("modbus", host="127.0.0.1", port=p.port, timeout=1.0) as io:
        device.signal_verdict(io, "ok")
        p.socks[-1].shutdown(socket.SHUT_RDWR)
        time.sleep(0.1)
        assert device.signal_verdict(io, verdict) == verdict
    assert p.coils == {k: k == ("ok", "ng").index(verdict) for k in range(4)}


def test_setting_high_is_not_repeated_and_the_late_request_is_named(plc):
    p, ch = plc(lambda n, f, a: [(2.0, a)] if n == 4 else a)
    ch.close()
    with device.DigitalIO("modbus", host="127.0.0.1", port=p.port, timeout=1.0) as io:
        with pytest.raises(device.DeviceError, match="can still set it high"):
            device.signal_verdict(io, "ok")
    assert [x[2:] for x in p.log if x[3]] == [(0, 0xFF00)] and not p.coils[0]


def test_the_timeout_of_digital_io_counts(plc):
    p, ch = plc(lambda n, f, a: [(3.0, a)])
    ch.close()
    t0 = time.monotonic()
    with device.DigitalIO("modbus", host="127.0.0.1", port=p.port, timeout=0.2) as io:
        with pytest.raises(CommError, match="0.2 s"):
            io.get(0)
    assert time.monotonic() - t0 < 2.5
    with device.DigitalIO("modbus", host="127.0.0.1", port=p.port) as io:
        assert io._ch.timeout == 3.0


class _Serial(ModbusRtuLoopback):
    """The device on a serial line; ``swap(n, answer)`` changes the n-th answer: (what comes now, what comes late)."""

    def __init__(self, swap, **kw):
        super().__init__(unit=1, **kw)
        self.swap, self.n, self.late = swap, 0, b""

    def write(self, data):
        self._out += self.late                                            # the late answer is there before the new one
        self.late, before = b"", bytes(self._out)
        self._out = type(self._out)()
        done = super().write(data)
        now, self.late = self.swap(self.n, bytes(self._out))
        self._out = type(self._out)(before + now)
        self.n += 1
        return done

    def read(self, n):
        if not self._out and self.late:
            self._out, self.late = type(self._out)(self.late), b""
            return b""
        return super().read(n)


def test_serial_late_answer(plc):
    line = _Serial(lambda n, a: (b"", a) if n == 0 else (a, b""), registers={0: 11, 1: 22})
    ch = ModbusRtuChannel(transport=line, unit=1, timeout=0.01)
    with pytest.raises(CommError, match="nothing was read"):
        ch.read("holding", 0, 1)
    assert ch.read("holding", 1, 1) == [22]                               # before: 11, the value of the other address


def test_serial_answer_to_another_write():
    other = modbus_rtu_frame(1, modbus_build_pdu(0x05, 9, True))
    line = _Serial(lambda n, a: (other, b"") if n == 0 else (a, b""))
    ch = ModbusRtuChannel(transport=line, unit=1, timeout=0.01)
    with pytest.raises(CommError, match="not known whether"):
        ch.write("coil", 0, False)
    assert ch.write("coil", 0, False) is True
    assert ch.write("coil", 0, [True, False, True]) is True and ch.read("coil", 0, 3) == [True, False, True]
    assert ch.write("holding", 4, [1, 2]) is True and ch.read("holding", 4, 2) == [1, 2]
