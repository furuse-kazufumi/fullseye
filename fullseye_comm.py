"""fullseye_comm.py — communication transports & industrial protocols (a Channel registry).

★2026-10-07: 以前の名前は ``comm.py``(トップレベル ``comm``)。Jupyter / ipykernel が必ず入れる PyPI の
``comm`` パッケージと同じ名前で、同じ site-packages ではパッケージの方が勝つため、その環境では
``import fullseye`` が ``ImportError: cannot import name 'open_channel' from 'comm'`` で落ちていた
(PyPI の 0.5.0 + ``pip install comm`` で再現)。利用者の入口は ``fullseye.open_channel`` などの facade で、
そちらは変わらない。

The comms half of a machine-vision cell: push an inspection result to a PLC, read
a sensor register, hit a REST endpoint, subscribe to a broker. HALCON stops at raw
socket / serial; Fullseye adds **protocol-level device I/O** — a built-in,
dependency-free Modbus-TCP client (and a simulator to test against), plus a
registry of optional adapters for the rest — so a Studio pipeline can close the
loop with the line.

A Channel is opened from the registry and used uniformly::

    import fullseye
    with fullseye.open_channel("modbus-tcp", host="127.0.0.1", port=1502) as ch:
        ch.write("coil", 0, True)              # fire an ejector / set a lamp
        regs = ch.read("holding", 100, 2)      # read 2 holding registers
    fullseye.capabilities()                    # which protocols are installed / available

Native (stdlib — work out of the box): ``tcp``, ``udp``, ``http``, ``modbus-tcp``.
Optional (need a pip lib; using one without it raises a clear ``pip install X``):
``serial``, ``mqtt``, ``opcua`` and more — see :func:`capabilities`.
"""
from __future__ import annotations

import socket
import struct
from math import isfinite
from time import monotonic, sleep

__all__ = [
    "Channel", "open_channel", "protocols", "capabilities", "register", "unregister_protocol",
    "TcpChannel", "UdpChannel", "HttpChannel", "ModbusTcpChannel", "ModbusTcpServer",
    "ModbusRtuChannel", "ModbusRtuLoopback", "modbus_apply_pdu",
    "modbus_crc16", "modbus_rtu_frame", "modbus_rtu_unframe",
]


class CommError(RuntimeError):
    """A communication / protocol error."""


# --------------------------------------------------------------------------- #
# Channel base + registry
# --------------------------------------------------------------------------- #
class Channel:
    """Base class for a communication channel. Subclasses implement the subset
    they support; unsupported operations raise ``NotImplementedError``.

    Byte-stream protocols use :meth:`send` / :meth:`receive`; register / discrete-
    I/O protocols (Modbus, OPC-UA, …) use :meth:`read` / :meth:`write`."""

    def open(self):                                    # pragma: no cover - overridden
        return self

    def close(self):                                   # pragma: no cover - overridden
        pass

    def send(self, data):
        raise NotImplementedError("%s has no send()" % type(self).__name__)

    def receive(self, n: int = 4096):
        raise NotImplementedError("%s has no receive()" % type(self).__name__)

    def read(self, kind, addr, count=1):
        raise NotImplementedError("%s has no read()" % type(self).__name__)

    def write(self, kind, addr, value):
        raise NotImplementedError("%s has no write()" % type(self).__name__)

    def __enter__(self):
        # native channels connect in __init__ (connect=True); do not re-open here
        # or a `with` would create a second connection. Construct with connect=False
        # and call .open() explicitly for deferred opening.
        return self

    def __exit__(self, *exc):
        self.close()
        return False


_REGISTRY: dict = {}


def register(name, factory, native=False, pip=None, desc="", kind=None, probe=None,
             implemented=True):
    """Register a Channel factory under *name*. *factory(**opts)* returns an opened
    Channel. *native* = pure-stdlib; *pip* = the package an optional adapter needs;
    *kind* ∈ {"native","optional","scaffold"} (defaults from *native*); *probe* is
    the import name used to report availability; *implemented* = False for a cataloged
    protocol that Fullseye lists but cannot open itself (see :func:`capabilities`)."""
    if kind is None:
        kind = "native" if native else "optional"
    _REGISTRY[name] = {"factory": factory, "native": bool(native), "pip": pip,
                       "desc": desc, "kind": kind, "_probe": probe,
                       "implemented": bool(implemented)}


#: 同梱の protocol 名。``register`` が後から上書きしても、ここは import 時の
#: 顔ぶれを覚えている —— **配られた版に何が在るか**は利用者の登録で変わらない。
_SHIPPED: frozenset = frozenset()


def _freeze_shipped() -> None:
    """Called once at import, after the built-in catalogue is registered."""
    global _SHIPPED
    _SHIPPED = frozenset(_REGISTRY)


def unregister_protocol(name: str) -> bool:
    """Remove a protocol added by :func:`register`; ``True`` if one was removed.

    ★A shipped protocol cannot be removed — ``unregister_protocol("modbus-tcp")``
    raises
    :class:`KeyError` rather than quietly emptying the catalogue everyone reads.
    Unknown names return ``False``: undoing something that is not there is not an
    error. The twin of :func:`device.unregister_driver`, and named after it: a bare
    ``unregister`` on the facade would not say what it removes. (:func:`register` keeps
    its shorter historical name because it is already public.)
    """
    if name in _SHIPPED:
        raise KeyError("%r ships with Fullseye and cannot be unregistered; "
                       "register your own factory under the same name to replace it"
                       % name)
    return _REGISTRY.pop(name, None) is not None


def open_channel(protocol: str, **opts) -> Channel:
    """Open a channel for *protocol* (see :func:`protocols`). Extra keyword args are
    passed to the adapter (e.g. ``host``, ``port``, ``unit``)."""
    if protocol not in _REGISTRY:
        raise KeyError("unknown protocol %r; known: %s" % (protocol, ", ".join(sorted(_REGISTRY))))
    return _REGISTRY[protocol]["factory"](**opts)


def protocols() -> list:
    """All registered protocol names."""
    return sorted(_REGISTRY)


def _importable(mod: str) -> bool:
    import importlib.util
    try:
        return importlib.util.find_spec(mod) is not None
    except Exception:
        return False


def capabilities() -> list:
    """Per-protocol availability: ``{name, kind, native, implemented, available, pip, desc}``.

    ``kind`` ∈ native / optional / scaffold. ``available`` is True for native
    protocols and for optional/scaffold ones whose pip package is importable — so
    you see at a glance what this install can talk to and what a ``pip install``
    would unlock. ★``implemented`` answers the **other** question: whether Fullseye
    itself can open it (:func:`open_channel` returns a Channel). A cataloged
    protocol whose library is installed is ``available`` but not ``implemented`` ——
    reachable with that library directly, not *through* Fullseye."""
    out = []
    for name in sorted(_REGISTRY):
        e = _REGISTRY[name]
        avail = True if e["native"] else (_importable(e["_probe"]) if e.get("_probe") else False)
        out.append({"name": name, "kind": e.get("kind", "optional"), "native": e["native"],
                    "implemented": bool(e.get("implemented", True)),
                    "available": avail, "pip": e["pip"], "desc": e["desc"]})
    return out


# --------------------------------------------------------------------------- #
# Native transports
# --------------------------------------------------------------------------- #
class TcpChannel(Channel):
    """A TCP client socket. ``send`` bytes/str, ``receive`` bytes."""

    def __init__(self, host="127.0.0.1", port=502, timeout=3.0, connect=True):
        self.host, self.port, self.timeout = host, int(port), float(timeout)
        self.sock = None
        if connect:
            self.open()

    def open(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        return self

    def send(self, data):
        if isinstance(data, str):
            data = data.encode()
        self.sock.sendall(data)
        return len(data)

    def receive(self, n: int = 4096):
        return self.sock.recv(n)

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            finally:
                self.sock = None


class UdpChannel(Channel):
    """A UDP socket. ``send`` datagrams to (host, port); ``receive`` one datagram."""

    def __init__(self, host="127.0.0.1", port=0, timeout=3.0, bind=None):
        self.host, self.port, self.timeout = host, int(port), float(timeout)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(self.timeout)
        if bind is not None:
            self.sock.bind(tuple(bind))

    def send(self, data):
        if isinstance(data, str):
            data = data.encode()
        return self.sock.sendto(data, (self.host, self.port))

    def receive(self, n: int = 4096):
        data, _addr = self.sock.recvfrom(n)
        return data

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            finally:
                self.sock = None


class HttpChannel(Channel):
    """A minimal HTTP/REST client (stdlib ``urllib``). ``send`` POSTs the payload;
    :meth:`request` does an arbitrary method. Returns the response body (bytes)."""

    def __init__(self, base_url="http://127.0.0.1", timeout=5.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = float(timeout)

    def request(self, method="GET", path="/", data=None, headers=None):
        import urllib.request
        url = self.base_url + (path if path.startswith("/") else "/" + path)
        if isinstance(data, str):
            data = data.encode()
        req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return r.read()

    def send(self, data, path="/"):
        return self.request("POST", path, data)

    def receive(self, path="/"):
        return self.request("GET", path)


# --------------------------------------------------------------------------- #
# Modbus TCP — pure-Python client (the built-in PLC / I-O differentiator)
# --------------------------------------------------------------------------- #
# Function codes
_FC_READ_COILS = 0x01
_FC_READ_DISCRETE = 0x02
_FC_READ_HOLDING = 0x03
_FC_READ_INPUT = 0x04
_FC_WRITE_COIL = 0x05
_FC_WRITE_REGISTER = 0x06
_FC_WRITE_COILS = 0x0F
_FC_WRITE_REGISTERS = 0x10

_KIND_FC_READ = {"coil": _FC_READ_COILS, "discrete": _FC_READ_DISCRETE,
                 "holding": _FC_READ_HOLDING, "input": _FC_READ_INPUT}


def modbus_build_pdu(fc: int, addr: int, arg) -> bytes:
    """Build a Modbus request PDU (function code + data). Pure — unit-tested.

    *arg* is a count (reads / multi-writes take a count) or a value (single writes)."""
    if fc in (_FC_READ_COILS, _FC_READ_DISCRETE, _FC_READ_HOLDING, _FC_READ_INPUT):
        return struct.pack(">BHH", fc, addr, int(arg))
    if fc == _FC_WRITE_COIL:
        return struct.pack(">BHH", fc, addr, 0xFF00 if arg else 0x0000)
    if fc == _FC_WRITE_REGISTER:
        return struct.pack(">BHH", fc, addr, int(arg) & 0xFFFF)
    if fc == _FC_WRITE_COILS:
        vals = list(arg)
        nbytes = (len(vals) + 7) // 8
        buf = bytearray(nbytes)
        for i, v in enumerate(vals):
            if v:
                buf[i // 8] |= 1 << (i % 8)
        return struct.pack(">BHHB", fc, addr, len(vals), nbytes) + bytes(buf)
    if fc == _FC_WRITE_REGISTERS:
        vals = [int(v) & 0xFFFF for v in arg]
        return struct.pack(">BHHB", fc, addr, len(vals), len(vals) * 2) + b"".join(
            struct.pack(">H", v) for v in vals)
    raise ValueError("unsupported function code 0x%02X" % fc)


def modbus_parse_response(fc: int, pdu: bytes):
    """Parse a Modbus response PDU for request function code *fc*. Pure.

    Returns a list (reads) or True (writes). Raises :class:`CommError` on a Modbus
    exception response (function code with the high bit set)."""
    if not pdu:
        raise CommError("empty Modbus response")
    resp_fc = pdu[0]
    if resp_fc == (fc | 0x80):
        exc = pdu[1] if len(pdu) > 1 else 0
        raise CommError("Modbus exception 0x%02X for FC 0x%02X" % (exc, fc))
    if resp_fc != fc:
        raise CommError("Modbus FC mismatch: sent 0x%02X got 0x%02X" % (fc, resp_fc))
    if fc in (_FC_READ_COILS, _FC_READ_DISCRETE):
        n = pdu[1]
        bits = []
        for byte in pdu[2:2 + n]:
            bits.extend((byte >> i) & 1 for i in range(8))
        return [bool(b) for b in bits]
    if fc in (_FC_READ_HOLDING, _FC_READ_INPUT):
        n = pdu[1]
        data = pdu[2:2 + n]
        return [struct.unpack(">H", data[i:i + 2])[0] for i in range(0, len(data), 2)]
    return True                                        # write echoes -> ok


class _NoAnswer(CommError, TimeoutError):
    """No answer in time; still a TimeoutError for programs that caught that."""


class _LineBroken(CommError, ConnectionError):
    """The connection broke or could not be made; still an OSError for programs that caught that."""


def _unknown_whether(pdu: bytes) -> str:
    """What a request without a usable answer means: nobody knows whether a write was carried out."""
    if pdu[0] in _KIND_FC_READ.values():
        return "nothing was read"
    return "it is not known whether the value was written: it may have been, or may still be"


def _check_reply(pdu: bytes, resp: bytes) -> None:
    """Is *resp* the answer to the request *pdu*? Function, address and value (or count) have to be those that were asked.

    An answer that came late to an earlier request looks like a good one; taken for the answer to this one, a write that the
    device refused would count as done. A refusal of this function passes; :func:`modbus_parse_response` raises it.
    """
    fc = pdu[0]
    if len(resp) == 2 and resp[0] == (fc | 0x80):
        return
    if fc in _KIND_FC_READ.values():
        count = struct.unpack(">H", pdu[3:5])[0]
        n = (count + 7) // 8 if fc in (_FC_READ_COILS, _FC_READ_DISCRETE) else 2 * count
        good = len(resp) == 2 + n and resp[0] == fc and resp[1] == n
    else:
        good = resp == pdu[:5]                         # a write is answered with its address and its value or count
    if not good:
        raise CommError("the Modbus answer %s does not belong to the request %s" % (resp[:16].hex(" "), pdu[:16].hex(" ")))


class ModbusTcpChannel(Channel):
    """A built-in Modbus-TCP client (no third-party library).

    Uniform API: ``read(kind, addr, count)`` with *kind* ∈
    {"coil","discrete","holding","input"} → list; ``write(kind, addr, value)`` with
    *kind* ∈ {"coil","holding"} and *value* a bool/int or a list → True.

    An answer counts only when its transaction number, unit, function, address and value are those of the request.
    After a timeout, a broken connection or an answer that does not fit, :class:`CommError` is raised and the connection
    is closed, so that a late answer is never taken for the next one; the next call makes a new connection by itself.
    So does a call that finds, before it sends anything, that the device has closed the idle connection.
    **A write that timed out may have been carried out**; the message says so. A refusal by the device is certain: the
    value was not written, and the connection stays.
    """

    def __init__(self, host="127.0.0.1", port=502, unit=1, timeout=3.0, connect=True):
        self.host, self.port, self.unit = host, int(port), int(unit)
        self.timeout = float(timeout)
        self.sock = None
        self._tid = 0
        self._lost = False                             # closed by a failure, not by the caller: open again when needed
        if connect:
            self.open()

    def open(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        self._lost = False
        return self

    def close(self):
        self._lost = False
        if self.sock is not None:
            try:
                self.sock.close()
            finally:
                self.sock = None

    def _transact(self, pdu: bytes) -> bytes:
        if self.sock is not None and self._closed_by_device():     # nothing was sent yet, so a new connection is safe
            self.close()
            self._lost = True
        if self.sock is None:
            if not self._lost:
                raise CommError("the Modbus connection is not open")
            try:
                self.open()
            except OSError as e:
                raise _LineBroken("no new Modbus connection to %s:%d, nothing was sent: %s" % (self.host, self.port, e)) from e
        try:
            return self._exchange(pdu)
        except BaseException as e:                     # also Ctrl+C: an answer may still be on its way
            self.close()
            self._lost = True
            text = "Modbus %s:%d: %%s; %s. The connection was closed." % (
                self.host.replace("%", "%%"), self.port, _unknown_whether(pdu))
            if isinstance(e, TimeoutError):            # socket.timeout is the same class since Python 3.10
                raise _NoAnswer(text % ("no answer within %g s" % self.timeout)) from e
            if isinstance(e, OSError) and not isinstance(e, CommError):
                raise _LineBroken(text % e) from e
            if isinstance(e, CommError):
                raise CommError(text % e) from e
            raise

    def _closed_by_device(self) -> bool:
        """Has the other side closed the connection while nothing was going on? Asked before a request is sent."""
        try:
            self.sock.setblocking(False)
            try:
                return self.sock.recv(1, socket.MSG_PEEK) == b""
            finally:
                self.sock.settimeout(self.timeout)
        except (BlockingIOError, InterruptedError):                # nothing to read: open and quiet
            return False
        except OSError:
            return True

    def _exchange(self, pdu: bytes) -> bytes:
        self._tid = (self._tid + 1) & 0xFFFF
        self.sock.sendall(struct.pack(">HHHB", self._tid, 0, len(pdu) + 1, self.unit & 0xFF) + pdu)
        tid, proto, length, unit = struct.unpack(">HHHB", self._recv_exactly(7))       # MBAP header
        if (tid, proto, unit) != (self._tid, 0, self.unit & 0xFF) or not 3 <= length <= 254:
            raise CommError("an answer with number %d, unit %d, length %d came to the request with number %d, unit %d"
                            % (tid, unit, length, self._tid, self.unit & 0xFF))
        body = self._recv_exactly(length - 1)          # length counts the unit byte
        _check_reply(pdu, body)
        return body

    def _recv_exactly(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise CommError("Modbus connection closed mid-frame")
            buf += chunk
        return buf

    def read(self, kind="holding", addr=0, count=1):
        if kind not in _KIND_FC_READ:
            raise ValueError("read kind must be one of %s" % list(_KIND_FC_READ))
        fc = _KIND_FC_READ[kind]
        resp = self._transact(modbus_build_pdu(fc, addr, count))
        vals = modbus_parse_response(fc, resp)
        return vals[:count]

    def write(self, kind="holding", addr=0, value=0):
        if kind == "coil":
            if isinstance(value, (list, tuple)):
                fc = _FC_WRITE_COILS
            else:
                fc = _FC_WRITE_COIL
        elif kind == "holding":
            if isinstance(value, (list, tuple)):
                fc = _FC_WRITE_REGISTERS
            else:
                fc = _FC_WRITE_REGISTER
        else:
            raise ValueError("write kind must be 'coil' or 'holding'")
        resp = self._transact(modbus_build_pdu(fc, addr, value))
        return modbus_parse_response(fc, resp)


#: ★CRC は**公表された検査値**で裏を取る。CRC-16/MODBUS の諸元は
#: ``width=16 poly=0x8005 init=0xffff refin=true refout=true xorout=0x0000
#: check=0x4b37``(CRC catalogue)—— ``check`` は ASCII ``"123456789"`` の CRC である。
#: 自分で作った入力の往復だけで試すと、**反射入力と反射出力を同時に取り違えた実装が
#: 緑になる**(自分で包んで自分で開けるので、向きの誤りが打ち消し合う)。
#: 外の値と突き合わせて初めて、線の向こうの装置と話が通じることが言える。
_CRC16_POLY_REFLECTED = 0xA001                     # 0x8005 を反射したもの


def modbus_crc16(data: bytes) -> int:
    """CRC-16/MODBUS of *data* (init 0xFFFF, reflected poly 0xA001, no final xor).

    ``modbus_crc16(b"123456789") == 0x4B37`` — the published catalogue check value.
    """
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ _CRC16_POLY_REFLECTED if crc & 1 else crc >> 1
    return crc & 0xFFFF


def modbus_rtu_frame(unit: int, pdu: bytes) -> bytes:
    """Wrap a PDU for a serial line: address + PDU + CRC (low byte first)."""
    body = bytes([int(unit) & 0xFF]) + pdu
    return body + struct.pack("<H", modbus_crc16(body))


def modbus_rtu_unframe(frame: bytes, unit=None) -> bytes:
    """Unwrap an RTU frame and return the PDU.

    **Fail-closed**: a bad CRC, or a reply carrying another slave's address,
    raises :class:`CommError` instead of returning plausible-looking bytes —— a
    mis-addressed reply on a shared RS-485 line is exactly what the checksum is
    there to catch, and half a frame read as data is worse than no reading.
    """
    if len(frame) < 4:
        raise CommError("Modbus RTU frame too short (%d bytes)" % len(frame))
    body, crc = frame[:-2], struct.unpack("<H", frame[-2:])[0]
    want = modbus_crc16(body)
    if crc != want:
        raise CommError("Modbus RTU CRC mismatch: frame 0x%04X, computed 0x%04X"
                        % (crc, want))
    if unit is not None and body[0] != (int(unit) & 0xFF):
        raise CommError("Modbus RTU address mismatch: asked unit %d, answered %d"
                        % (int(unit), body[0]))
    return body[1:]


#: 応答の長さは**関数コードで決まる**(RTU の框には長さ欄が無い)。先頭 2 バイト
#: (アドレス + FC)を読んでから、残りが何バイトかを決める。
_RTU_FIXED_TAIL = {_FC_WRITE_COIL: 4, _FC_WRITE_REGISTER: 4,
                   _FC_WRITE_COILS: 4, _FC_WRITE_REGISTERS: 4}


def _open_serial_passive(sdk, port, **options):
    line = sdk.Serial(port=None, **options)
    try:
        line.dtr = line.rts = False
        line.port = port
        line.open()
    except BaseException:
        line.close()
        raise
    return line


class _RtuCancelled(CommError):
    pass


_RTU_IO_POLL = 0.05


class ModbusRtuChannel(Channel):
    """A built-in Modbus **RTU** client — the same PDU as :class:`ModbusTcpChannel`,
    framed with a unit address and a CRC-16 for a serial line.

    Uniform API: ``read(kind, addr, count)`` / ``write(kind, addr, value)``::

        ch = fullseye.open_channel("modbus-rtu", port="COM3", baudrate=19200, unit=1)

    *transport* accepts any object with ``write(bytes)`` / ``read(n) -> bytes`` /
    ``close()`` instead of a serial port — an RS-485-over-Ethernet gateway, or
    :class:`ModbusRtuLoopback` for tests and dry runs. Without it the port is
    opened with ``pyserial``, whose absence is reported by name.

    Before sending, the client drains pending input and waits for frame silence.
    On the first request and after a failure it also allows a full response
    window. Set *timeout* to cover device and bridge latency. Wire time at the
    selected baud rate is added. Same-unit, same-function, same-width read
    replies have no address or transaction number and can still be ambiguous.

    全ての要求前に残った受信データを捨て、開始時と通信失敗後は応答時間も待つ。同じ局番・機能・長さの
    読み取り応答は区別できないため、機器と変換器の遅延を考慮して待ち時間を設定する。
    """

    def __init__(self, port="COM1", baudrate=9600, unit=1, timeout=1.0,
                 transport=None, **kw):
        self.unit = int(unit)
        self.timeout = float(timeout)
        self._late = True
        self.discarded_input = False
        baudrate = int(baudrate)
        if baudrate <= 0 or not isfinite(self.timeout) or self.timeout <= 0:
            raise ValueError("Modbus RTU baudrate and timeout must be finite and positive")
        bits = max(11, 1 + kw.get("bytesize", 8) + (kw.get("parity", "N") != "N") + kw.get("stopbits", 1))
        self._byte_time = bits / baudrate
        self._silence = 0.00175 if baudrate > 19200 else 3.5 * bits / baudrate
        if transport is not None:
            self._t = transport
        else:
            try:
                import serial
            except Exception as e:
                raise CommError(
                    "protocol 'modbus-rtu' needs 'serial' (pip install pyserial): %s" % e)
            self._t = _open_serial_passive(serial, port, baudrate=baudrate, timeout=self.timeout, **kw)
    def _read_chunk(self, size, wait, stop):
        if stop is not None and stop.is_set():
            raise _RtuCancelled()
        if hasattr(self._t, "timeout"):
            self._t.timeout = wait
        return self._t.read(size)

    def _drain(self, window, stop):
        # 受信済みの重複と遅れて届くフレームを捨てる。 / Discard queued duplicates and in-flight frames.
        now = monotonic()
        earliest = now + (window if self._late else self._silence)
        quiet_until = earliest
        deadline = earliest + window
        self.discarded_input = False
        while True:
            poll = min(_RTU_IO_POLL, self._silence)
            chunk = self._read_chunk(256, min(poll, max(0, quiet_until - now)), stop)
            now = monotonic()
            if chunk:
                self.discarded_input = True
                quiet_until = max(earliest, now + self._silence)
            elif now >= quiet_until:
                return
            if now >= deadline:
                raise CommError("the Modbus line does not get quiet; nothing was sent")
            if not chunk:
                wait = min(poll, quiet_until - now)
                sleep(wait)

    def close(self):
        if getattr(self, "_t", None) is not None:
            transport, self._t = self._t, None
            try:
                transport.close()
            except OSError:
                pass

    # ------------------------------------------------------------------ wire --
    def _read_exactly(self, n: int, deadline, stop) -> bytes:
        buf = b""
        while len(buf) < n:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise CommError("Modbus RTU timed out after %d of %d bytes" % (len(buf), n))
            poll = min(remaining, _RTU_IO_POLL)
            until = monotonic() + poll
            chunk = self._read_chunk(n - len(buf), poll, stop)
            if not chunk:
                if not hasattr(self._t, "timeout"):
                    raise CommError("Modbus RTU timed out after %d of %d bytes" % (len(buf), n))
                if (wait := until - monotonic()) > 0:
                    sleep(wait)
            buf += chunk
        return buf

    def _transact(self, pdu: bytes, stop=None) -> bytes:
        if self._t is None:
            raise CommError("the Modbus line is not open")
        request = modbus_rtu_frame(self.unit, pdu)
        count = int.from_bytes(pdu[3:5], "big")
        if pdu[0] in (_FC_READ_COILS, _FC_READ_DISCRETE):
            reply_size = 5 + (count + 7) // 8
        elif pdu[0] in (_FC_READ_HOLDING, _FC_READ_INPUT):
            reply_size = 5 + count * 2
        else:
            reply_size = 8
        window = self.timeout + (len(request) + reply_size) * self._byte_time + self._silence
        self._drain(window, stop)
        self._late = True
        try:
            resp = self._exchange(request, window, stop)
            _check_reply(pdu, resp)
        except _RtuCancelled:
            raise
        except CommError as e:
            raise CommError("%s; %s" % (e, _unknown_whether(pdu))) from e
        self._late = False
        return resp

    def _exchange(self, request: bytes, window, stop) -> bytes:
        if stop is not None and stop.is_set():
            raise _RtuCancelled()
        if stop is not None and hasattr(self._t, "write_timeout"):
            self._t.write_timeout = min(window, 0.1)
        self._t.write(request)
        deadline = monotonic() + window
        head = self._read_exactly(2, deadline, stop)
        fc = head[1]
        if fc & 0x80:
            tail = self._read_exactly(1 + 2, deadline, stop)
        elif fc in _RTU_FIXED_TAIL:
            tail = self._read_exactly(_RTU_FIXED_TAIL[fc] + 2, deadline, stop)
        else:
            nb = self._read_exactly(1, deadline, stop)
            tail = nb + self._read_exactly(nb[0] + 2, deadline, stop)
        return modbus_rtu_unframe(head + tail, self.unit)

    def read(self, kind="holding", addr=0, count=1, *, stop=None):
        if kind not in _KIND_FC_READ:
            raise ValueError("read kind must be one of %s" % list(_KIND_FC_READ))
        fc = _KIND_FC_READ[kind]
        return modbus_parse_response(
            fc, self._transact(modbus_build_pdu(fc, addr, count), stop))[:count]

    def write(self, kind="holding", addr=0, value=0):
        if kind == "coil":
            fc = _FC_WRITE_COILS if isinstance(value, (list, tuple)) else _FC_WRITE_COIL
        elif kind == "holding":
            fc = _FC_WRITE_REGISTERS if isinstance(value, (list, tuple)) else _FC_WRITE_REGISTER
        else:
            raise ValueError("write kind must be 'coil' or 'holding'")
        return modbus_parse_response(
            fc, self._transact(modbus_build_pdu(fc, addr, value)))


class ModbusRtuLoopback:
    """The **device** at the other end of the wire, in-process (no serial port).

    The serial-line twin of :class:`ModbusTcpServer`: it holds a coil map and a
    register map and answers real RTU frames, so a line handshake can be built
    and tested without hardware::

        dev = fullseye.ModbusRtuLoopback(unit=1, registers={100: 7})
        ch = fullseye.ModbusRtuChannel(transport=dev, unit=1)
        ch.read("holding", 100, 1)            # -> [7]

    ★A frame addressed to another unit is answered with **silence**, the way a
    real slave behaves (the client then times out) — not with a plausible reply.
    A simulator that answers everything hides the one bug a shared RS-485 bus
    actually produces.
    """

    def __init__(self, unit=1, coils=None, registers=None):
        self.unit = int(unit)
        self.coils = dict(coils or {})
        self.registers = dict(registers or {})
        self._out = b""

    def write(self, data) -> int:
        data = bytes(data)
        pdu = modbus_rtu_unframe(data)                 # CRC はここで確かめる
        if data[0] != (self.unit & 0xFF):
            return len(data)                           # 自分宛でない -> 黙る
        self._out += modbus_rtu_frame(
            self.unit, modbus_apply_pdu(pdu, self.coils, self.registers))
        return len(data)

    def read(self, n: int = 1) -> bytes:
        out, self._out = self._out[:n], self._out[n:]
        return out

    def close(self):
        self._out = b""


class ModbusTcpServer:
    """A tiny in-process Modbus-TCP **simulator** (threaded) for tests & dev.

    Serves a coil map and a holding-register map so you can exercise a
    pipeline→PLC handshake without hardware. Start it, point a
    :class:`ModbusTcpChannel` at ``(host, port)``, and stop it when done::

        srv = ModbusTcpServer(port=0); srv.start()           # port 0 = auto
        ch = ModbusTcpChannel("127.0.0.1", srv.port)
        ...
        srv.stop()

    Supports FC 1–6, 15, 16. Not a full Modbus stack — a faithful stand-in for the
    common coil/register reads and writes.
    """

    def __init__(self, host="127.0.0.1", port=0, coils=None, registers=None):
        self.host = host
        self.port = int(port)
        self.coils = dict(coils or {})
        self.registers = dict(registers or {})
        self._srv = None
        self._thread = None
        self._stop = False

    def start(self):
        import threading
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind((self.host, self.port))
        self.port = self._srv.getsockname()[1]
        self._srv.listen(4)
        self._srv.settimeout(0.3)
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        return self

    def _serve(self):
        while not self._stop:
            try:
                conn, _ = self._srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                conn.settimeout(1.0)
                try:
                    while not self._stop:
                        header = self._recv(conn, 7)
                        if not header:
                            break
                        tid, proto, length, unit = struct.unpack(">HHHB", header)
                        pdu = self._recv(conn, length - 1)
                        if not pdu:
                            break
                        resp_pdu = self._handle(pdu)
                        frame = struct.pack(">HHHB", tid, 0, len(resp_pdu) + 1, unit) + resp_pdu
                        conn.sendall(frame)
                except (OSError, struct.error):
                    pass

    @staticmethod
    def _recv(conn, n):
        buf = b""
        while len(buf) < n:
            try:
                chunk = conn.recv(n - len(buf))
            except socket.timeout:
                return b""
            if not chunk:
                return b""
            buf += chunk
        return buf

    def _handle(self, pdu: bytes) -> bytes:
        #: ★表は 1 つに畳む —— 同じ PDU 処理を RTU の装置役
        #: (:class:`ModbusRtuLoopback`)でも使う。2 つ書くと、FC を足した
        #: ときに片方だけ増える。
        return modbus_apply_pdu(pdu, self.coils, self.registers)

    def stop(self):
        self._stop = True
        if self._srv is not None:
            try:
                self._srv.close()
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=2.0)


def modbus_apply_pdu(pdu: bytes, coils: dict, registers: dict) -> bytes:
    """Apply a request *pdu* to a coil/register store; return the response PDU.

    The **device** half of Modbus, shared by the TCP simulator
    (:class:`ModbusTcpServer`) and the serial-line loopback
    (:class:`ModbusRtuLoopback`). Supports FC 1-6, 15 and 16; any other
    function answers "illegal function" (0x01) rather than staying silent.
    """
    fc = pdu[0]
    try:
        if fc in (_FC_READ_COILS, _FC_READ_DISCRETE):
            addr, count = struct.unpack(">HH", pdu[1:5])
            nbytes = (count + 7) // 8
            buf = bytearray(nbytes)
            for i in range(count):
                if coils.get(addr + i, False):
                    buf[i // 8] |= 1 << (i % 8)
            return struct.pack(">BB", fc, nbytes) + bytes(buf)
        if fc in (_FC_READ_HOLDING, _FC_READ_INPUT):
            addr, count = struct.unpack(">HH", pdu[1:5])
            data = b"".join(struct.pack(">H", registers.get(addr + i, 0) & 0xFFFF)
                            for i in range(count))
            return struct.pack(">BB", fc, len(data)) + data
        if fc == _FC_WRITE_COIL:
            addr, val = struct.unpack(">HH", pdu[1:5])
            coils[addr] = (val == 0xFF00)
            return pdu[:5]
        if fc == _FC_WRITE_REGISTER:
            addr, val = struct.unpack(">HH", pdu[1:5])
            registers[addr] = val
            return pdu[:5]
        if fc == _FC_WRITE_COILS:
            addr, count, nbytes = struct.unpack(">HHB", pdu[1:6])
            data = pdu[6:6 + nbytes]
            for i in range(count):
                coils[addr + i] = bool((data[i // 8] >> (i % 8)) & 1)
            return struct.pack(">BHH", fc, addr, count)
        if fc == _FC_WRITE_REGISTERS:
            addr, count, nbytes = struct.unpack(">HHB", pdu[1:6])
            data = pdu[6:6 + nbytes]
            for i in range(count):
                registers[addr + i] = struct.unpack(">H", data[2 * i:2 * i + 2])[0]
            return struct.pack(">BHH", fc, addr, count)
    except struct.error:
        pass
    return struct.pack(">BB", fc | 0x80, 0x01)     # illegal function


# --------------------------------------------------------------------------- #
# Optional adapters — lazy factories that name the pip package they need
# --------------------------------------------------------------------------- #
def _optional_factory(name, module, pip, builder):
    def factory(**opts):
        import importlib
        try:
            mod = importlib.import_module(module)
        except Exception as e:
            raise CommError("protocol %r needs '%s' (pip install %s): %s"
                            % (name, module, pip, e))
        return builder(mod, **opts)
    return factory


class _SerialChannel(Channel):
    def __init__(self, serial_mod, port="COM1", baudrate=9600, timeout=1.0, **kw):
        self.ser = serial_mod.Serial(port=port, baudrate=int(baudrate), timeout=float(timeout), **kw)

    def send(self, data):
        if isinstance(data, str):
            data = data.encode()
        return self.ser.write(data)

    def receive(self, n=4096):
        return self.ser.read(n)

    def close(self):
        try:
            self.ser.close()
        except Exception:
            pass


# ---- native transports (real uniform-Channel adapters, work out of the box) -- #
register("tcp", lambda **o: TcpChannel(**o), native=True, desc="raw TCP client socket")
register("udp", lambda **o: UdpChannel(**o), native=True, desc="UDP socket")
register("http", lambda **o: HttpChannel(**o), native=True, desc="HTTP/REST client")
register("modbus-tcp", lambda **o: ModbusTcpChannel(**o), native=True,
         desc="Modbus TCP client (PLC / I-O; built-in, no deps)")
# serial has a real uniform-Channel adapter, gated on pyserial
register("serial",
         _optional_factory("serial", "serial", "pyserial",
                           lambda mod, **o: _SerialChannel(mod, **o)),
         native=False, pip="pyserial", kind="optional", probe="serial",
         desc="RS-232/485 serial port (send/receive)")
#: ★``modbus-rtu`` は 2026-09-25 まで「名簿に載るだけ」の行で、開こうとすると
#: 「pymodbus を入れて直接使え」と断っていた。だが RTU は Modbus TCP と**同じ PDU**
#: を別の框で包んだものにすぎず、その PDU の組み立てと解釈は**既にここに在って
#: 単体試験も付いていた**。足りなかったのは框(アドレス + CRC)と線の口だけで、
#: 断り続ける理由は無かった —— **名簿は「持っていないもの」だけでなく、
#: 「持っているのに繋いでいないもの」も隠す。**
register("modbus-rtu", lambda **o: ModbusRtuChannel(**o),
         native=False, pip="pyserial", kind="optional", probe="serial",
         desc="Modbus RTU on a serial line (built-in; pyserial for a real port)")


# ---- cataloged protocols (comprehensive menu; a first-class Channel adapter is
# on the roadmap — capabilities() reports them so you know the exact lib + kind).
#: ★**断り文句が「install 'None'」と言っていた。** `cclink` は pure-python の
#: master が存在しないので pip 名も import 名も持たない —— そこを場合分けせずに
#: 書式へ流し込んだ結果、`open_channel("cclink")` は
#: 「install 'None' and use the None client directly」と答えていた。
#: **入っていないものを名指しする口は、名指しできない相手で必ず崩れる。**
#: 2026-09-25、`device.open_driver` を足すときに同じ分岐を書いて気づいた(隣の
#: 層を直したら、元の層を読み返すこと)。
#: ★もう 1 つ: 相手が**入っている**ときに「install しろ」と言っていた。入って
#: いるのに入れろと言う案内は、読んだ人をそこで止める。
def _cataloged_factory(name, pip, module, desc=""):
    def factory(**opts):
        avail = _importable(module) if module else False
        if not module or not pip:
            raise CommError(
                "protocol %r has no pure-python client on PyPI%s — see "
                "docs/CONNECTIVITY.md for how to reach it." % (name, " (%s)" % desc if desc else ""))
        if not avail:
            raise CommError("protocol %r needs %r (pip install %s)" % (name, module, pip))
        raise CommError(
            "protocol %r is cataloged and %r is installed — talk to it with that client "
            "directly, or see docs/CONNECTIVITY.md; a first-class Fullseye Channel "
            "adapter is on the roadmap." % (name, module))
    return factory


# (name, module-to-probe, pip, kind, one-line desc)
_CATALOG = [
    # --- IIoT / messaging ---
    ("mqtt", "paho.mqtt.client", "paho-mqtt", "optional", "MQTT pub/sub (IIoT broker)"),
    ("opcua", "asyncua", "asyncua", "optional", "OPC-UA client (industrial servers)"),
    ("sparkplug", "pysparkplug", "pysparkplug", "optional", "Sparkplug B over MQTT"),
    ("websocket", "websocket", "websocket-client", "optional", "WebSocket client"),
    ("zmq", "zmq", "pyzmq", "optional", "ZeroMQ messaging"),
    # --- PLC / fieldbus (register/tag read-write) ---
    ("ethernet-ip", "pycomm3", "pycomm3", "optional", "EtherNet/IP + CIP (Allen-Bradley Logix)"),
    ("s7", "snap7", "python-snap7", "optional", "Siemens S7 (S7comm) — DB/Merker/I/O"),
    ("slmp", "pymcprotocol", "pymcprotocol", "optional", "Mitsubishi MC protocol / SLMP (MELSEC)"),
    ("fins", "fins", "fins-driver", "optional", "Omron FINS (CIO/DM areas)"),
    ("bacnet", "BAC0", "BAC0", "optional", "BACnet/IP (building automation)"),
    ("can", "can", "python-can", "optional", "raw CAN bus"),
    # --- scaffold (special hardware / real-time / native SDK) ---
    ("ethercat", "pysoem", "pysoem", "scaffold", "EtherCAT master (RT NIC + slaves; the motion bus)"),
    ("profinet", "pnio_dcp", "pnio-dcp", "scaffold", "PROFINET DCP commissioning (RT via gateway)"),
    ("profibus", "pyprofibus", "pyprofibus", "scaffold", "PROFIBUS DP (RS-485 PHY, GSD)"),
    ("dnp3", "pydnp3", "pydnp3", "scaffold", "DNP3 / IEEE 1815 (SCADA/utility)"),
    ("iec61850", "iec61850", "pyiec61850-ng", "scaffold", "IEC 61850 MMS/GOOSE (substation)"),
    ("cclink", None, None, "scaffold", "CC-Link IE (no pure-python master; reach via SLMP)"),
]
for _name, _module, _pip, _kind, _desc in _CATALOG:
    register(_name, _cataloged_factory(_name, _pip, _module, _desc),
             native=False, pip=_pip, kind=_kind, probe=_module, desc=_desc,
             implemented=False)

#: ★同梱の顔ぶれを**ここで**凍らせる(名簿を全部登録し終えた後)。これより前に
#: 呼ぶと空を覚えてしまい、``unregister`` が同梱の protocol を消せてしまう。
_freeze_shipped()
