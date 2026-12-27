# -*- coding: utf-8 -*-
"""bridge_send — send inspection results over MQTT or OPC UA, without ever holding up the inspection.

:class:`ResultSender` writes each result to a folder on this PC first (the *outbox*), and a thread of its own delivers it from there. A result leaves
the outbox only when the other side has confirmed it. When the line is down, results collect in the folder, also across a restart, and
:meth:`ResultSender.status` says so: ``delivering`` is False, ``pending`` how many are waiting, ``last_error`` why.

Safe by default: the address has to be written by you, only this PC (127.0.0.1) is allowed until you say ``allow_remote=True``, and a remote address needs
encryption until you say ``allow_plain=True``. Passwords are never written to the outbox, to messages or to the log.

A result can arrive twice, when the confirmation got lost. Its ``id`` tells the receiver.
"""
from __future__ import annotations

import datetime as _dt
import ipaddress
import json
import logging
import os
import re
import threading
import time
import warnings
from typing import Any, Optional
from urllib.parse import unquote, urlsplit

__all__ = ["ResultSender"]

_log = logging.getLogger("fullseye.send")
_PORTS = {"mqtt": 1883, "mqtts": 8883, "opc.tcp": 4840}
_WAITS = (0.5, 1, 2, 5, 10, 30, 60)


def _here(host: str) -> bool:
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class _Mqtt:
    """One connection to a broker; ``deliver`` returns only after the broker has confirmed (QoS 1)."""

    def __init__(self, host, port, topic, o):
        try:
            import paho.mqtt.client as mqtt
        except ImportError as exc:
            raise ImportError("sending over MQTT needs paho-mqtt: pip install paho-mqtt") from exc
        self.mqtt, self.host, self.port, self.topic, self.o, self.client = mqtt, host, port, topic, o, None

    def _connect(self):
        o, mqtt = self.o, self.mqtt
        new = getattr(mqtt, "CallbackAPIVersion", None)                               # paho 2 has it, paho 1 does not
        c = mqtt.Client(new.VERSION2, client_id=o["client_id"]) if new else mqtt.Client(client_id=o["client_id"])
        if o["username"] is not None:
            c.username_pw_set(o["username"], o["password"])
        if o["secure"]:
            c.tls_set(ca_certs=o["ca_file"], certfile=o["cert_file"], keyfile=o["key_file"])
        answer: list = []
        up = threading.Event()

        def on_connect(client, userdata, flags, code, *more):
            answer.append(code)
            up.set()
        c.on_connect = on_connect
        c.connect_timeout = o["timeout"]
        c.connect(self.host, self.port, keepalive=30)
        c.loop_start()
        if not up.wait(o["timeout"]) or getattr(answer[0], "is_failure", answer[0] != 0):
            c.loop_stop()
            c.disconnect()
            raise ConnectionError("the broker refused the connection: %s" % answer[0] if answer else "the broker does not answer")
        self.client = c

    def deliver(self, text):
        if self.client is None:
            self._connect()
        sent = self.client.publish(self.topic, text.encode("utf-8"), qos=1, retain=False)
        if sent.rc != self.mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError(self.mqtt.error_string(sent.rc))
        sent.wait_for_publish(self.o["timeout"])
        if not sent.is_published():
            raise TimeoutError("the broker did not confirm within %g s" % self.o["timeout"])

    def close(self):
        if self.client is not None:
            c, self.client = self.client, None
            c.loop_stop()
            c.disconnect()


class _OpcUa:
    """One session with an OPC UA server; the result is the argument of a method, or the value of a variable."""

    def __init__(self, url, o):
        try:
            from asyncua import sync
        except ImportError as exc:
            raise ImportError("sending over OPC UA needs asyncua: pip install asyncua") from exc
        self.sync, self.url, self.o, self.client = sync, url, o, None

    def _connect(self):
        o = self.o
        loop = self.sync.ThreadLoop(4 * o["timeout"])
        loop.daemon = True                                                        # a sender that was not closed does not keep the program alive
        loop.start()
        try:
            c = self.sync.Client(self.url, timeout=o["timeout"], tloop=loop)
            if o["username"] is not None:
                c.set_user(o["username"])
                c.set_password(o["password"] or "")
            if o["secure"]:
                c.set_security_string(",".join(["Basic256Sha256", "SignAndEncrypt", o["cert_file"], o["key_file"], o["ca_file"]]))
            c.connect()
        except BaseException:
            loop.stop()
            raise
        self.client = c

    def deliver(self, text):
        if self.client is None:
            self._connect()
        from asyncua import ua
        node = self.client.get_node(ua.NodeId.from_string(self.o["node"]))
        if self.o["method"]:
            node.call_method(ua.NodeId.from_string(self.o["method"]), text)
        else:
            # without a time of our own: some PLCs refuse a write that carries one
            node.write_attribute(ua.AttributeIds.Value, ua.DataValue(ua.Variant(text, ua.VariantType.String)))

    def close(self):
        if self.client is not None:
            c, self.client = self.client, None
            try:
                c.disconnect()
            finally:
                c.tloop.stop()


class ResultSender:
    """Deliver inspection results to an MQTT broker or an OPC UA server; keep them on this PC until they are confirmed.

    Parameters
    ----------
    address : str
        ``"mqtt://127.0.0.1:1883/line1/results"`` (the path is the topic), ``"mqtts://..."`` with encryption, or ``"opc.tcp://127.0.0.1:4840"``.
    outbox : str
        Folder for the results that are not confirmed yet. Made when it is not there. One folder belongs to one address.
    username, password : str, optional
        Sign-in. Not allowed inside ``address``.
    ca_file, cert_file, key_file : str, optional
        MQTT: the certificate that signed the broker's (without it, those of the system), and your own certificate and key when the broker asks
        for them. OPC UA: all three together turn on ``SignAndEncrypt``; ``ca_file`` is the certificate of the server.
    allow_remote : bool
        Must be True for any other address than this PC.
    allow_plain : bool
        Must be True to send to another PC without encryption: everybody on the network can then read and change the results.
    node, method : str, optional
        OPC UA: ``node`` is the variable (a text) that gets the result, e.g. ``"ns=2;s=Line1.Result"``. A variable holds one value, so a slow reader misses
        results; when the server offers a method, give its object as ``node`` and the ``method``: then every result is handed over.
    timeout : float
        Seconds to wait for the other side, in the thread that delivers.

    Notes
    -----
    :meth:`send` takes the time of writing one small file. MQTT is sent with QoS 1, not retained. A broker of MQTT 3.1.1 has no way to say that
    it threw a result away because the topic is forbidden: look once at the receiving end after setting up. Use one sender per folder at a time.

    Examples
    --------
    Nothing listens here, so the result waits in the folder, and the sender says so:

        >>> import warnings
        >>> from bridge_result import result_make
        >>> r = result_make({"n": 4}, {"n": {"eq": 4}}, {"n": "1"}, part="A", device="s", pipeline="p", pipeline_version="1")
        >>> line = ResultSender("mqtt://127.0.0.1:9/line1/results", outbox="outbox")
        >>> line.send(r)["state"], line.flush(0.1), line.status()["pending"]
        ('stored', False, 1)
        >>> with warnings.catch_warnings():
        ...     warnings.simplefilter("ignore")
        ...     line.close(0)["sent"]
        0
    """

    def __init__(self, address: str, *, outbox: str, username: Optional[str] = None, password: Optional[str] = None, ca_file: Optional[str] = None,
                 cert_file: Optional[str] = None, key_file: Optional[str] = None, allow_remote: bool = False, allow_plain: bool = False,
                 node: Optional[str] = None, method: Optional[str] = None, timeout: float = 5.0):
        op = "ResultSender"
        u = urlsplit(address) if isinstance(address, str) else None
        if u is None or u.scheme not in _PORTS or not u.hostname:
            raise ValueError("%s: the address must be mqtt://, mqtts:// or opc.tcp:// with a host" % op)
        if u.username is not None or u.password is not None or u.query or u.fragment:
            raise ValueError("%s: give username= and password= apart from the address, and nothing after ? or #" % op)
        opc = u.scheme == "opc.tcp"
        if (cert_file is None) != (key_file is None):
            raise ValueError("%s: cert_file and key_file belong together" % op)
        if opc and ca_file and not cert_file or opc and cert_file and not ca_file:
            raise ValueError("%s: encrypted OPC UA needs all three: cert_file, key_file, and ca_file, the certificate of the server; without "
                             "the last nobody checks who answers" % op)
        if opc and any("," in x or "::" in x for x in (ca_file, cert_file, key_file) if x):
            raise ValueError("%s: a path of a certificate must not have ',' or '::'" % op)
        if password is not None and username is None:
            raise ValueError("%s: a password needs a username" % op)
        if not timeout > 0:
            raise ValueError("%s: timeout must be above 0" % op)
        secure = cert_file is not None if opc else u.scheme == "mqtts"
        if u.scheme == "mqtt" and (ca_file or cert_file):
            raise ValueError("%s: certificates are for mqtts://, this address is not encrypted" % op)
        if not _here(u.hostname):
            if not allow_remote:
                raise ValueError("%s: %s is not this PC. Results of an inspection would leave it; say allow_remote=True if that is wanted"
                                 % (op, u.hostname))
            if not secure and not allow_plain:
                raise ValueError("%s: this would send without encryption. Use %s, or say allow_plain=True"
                                 % (op, "cert_file and key_file" if opc else "mqtts://"))
        o = {"username": username, "password": password, "ca_file": ca_file, "cert_file": cert_file, "key_file": key_file, "secure": secure,
             "timeout": float(timeout), "node": node, "method": method, "client_id": "fullseye-%d-%s" % (os.getpid(), os.urandom(4).hex())}
        port = u.port or _PORTS[u.scheme]
        host = "[%s]" % u.hostname if ":" in u.hostname else u.hostname
        if opc:
            if not node:
                raise ValueError("%s: OPC UA needs node=, the variable (or, with method=, the object) that takes the result" % op)
            self._line: Any = _OpcUa("opc.tcp://%s:%d%s" % (host, port, u.path), o)
            self.address = "opc.tcp://%s:%d%s %s" % (host, port, u.path, method or node)
        else:
            if node or method:
                raise ValueError("%s: node and method are for OPC UA" % op)
            topic = unquote(u.path[1:])
            if not topic or re.search(r"[+#\0]", topic) or topic.startswith("$"):
                raise ValueError("%s: the address needs the topic after the host, without + # and not beginning with $, e.g. mqtt://127.0.0.1/line1/results" % op)
            self._line = _Mqtt(u.hostname, port, topic, o)
            self.address = "%s://%s:%d/%s" % (u.scheme, host, port, topic)
        self.outbox = os.path.abspath(os.fspath(outbox))
        os.makedirs(self.outbox, exist_ok=True)
        self._claim(op)
        self._lock, self._wake, self._stop = threading.Lock(), threading.Event(), threading.Event()
        self._sent = self._lost = self._tries = 0
        self._good: Optional[bool] = None
        self._error: Optional[str] = None
        self._error_at: Optional[str] = None
        self._count = 0
        self._thread = threading.Thread(target=self._run, name="fullseye-send", daemon=True)
        self._thread.start()
        if self._waiting():
            self._wake.set()

    def __repr__(self):
        return "ResultSender(%r, outbox=%r)" % (self.address, self.outbox)

    def _claim(self, op):
        """The folder remembers its address, so results that wait for one line never go to another."""
        mark = os.path.join(self.outbox, "address.json")
        try:
            with open(mark, encoding="utf-8") as f:
                owner = json.load(f)["address"]
        except FileNotFoundError:
            if self._waiting():
                raise ValueError("%s: %s holds results, but not for which address" % (op, self.outbox)) from None
            self._store("address.json", json.dumps({"address": self.address}))
            return
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError("%s: %s cannot be read" % (op, mark)) from exc
        if owner != self.address:
            raise ValueError("%s: the folder %s belongs to %s; take another folder for %s" % (op, self.outbox, owner, self.address))

    def _store(self, name, text):
        from defs_io import atomic_write

        def put(tmp):
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
        atomic_write(os.path.join(self.outbox, name), put, suffix=".json")

    def _waiting(self):
        return sorted(f for f in os.listdir(self.outbox) if f.startswith("r_") and f.endswith(".json"))

    def send(self, result: Any) -> dict:
        """Hand over one result (:func:`result_make`); comes back at once, whether the line is up or not.

        Raises ``ValueError`` when it is not a valid result, which is a fault of the program. A line that is down or a full disk raises
        nothing: the answer is :meth:`status` with ``state`` ``"stored"``, or ``"lost"`` when even the folder could not be written.
        """
        from bridge_result import result_text
        text = result_text(result)
        if self._stop.is_set():
            raise ValueError("ResultSender: it is closed")
        with self._lock:
            self._count += 1
            name = "r_%020d_%06d_%s.json" % (time.time_ns(), self._count, result["id"][:8])
        try:
            self._store(name, text)
        except OSError as exc:
            with self._lock:
                self._lost += 1
            self._failed("the outbox cannot be written: %s" % exc)
            warnings.warn("a result was NOT stored and will not be sent: %s" % exc, RuntimeWarning, stacklevel=2)
            return {"state": "lost", "id": result["id"], **self.status()}
        self._wake.set()
        return {"state": "stored", "id": result["id"], **self.status()}

    def status(self) -> dict:
        """What the line does: ``delivering`` (True after a confirmation, False after a failed try, None before the first), ``pending`` (not confirmed yet), ``sent``, ``lost``, ``last_error``,
        ``last_error_at``, ``address``, ``outbox``."""
        try:
            pending = len(self._waiting())
        except OSError:
            pending = -1
        with self._lock:
            return {"delivering": self._good, "pending": pending, "sent": self._sent, "lost": self._lost,
                    "last_error": self._error, "last_error_at": self._error_at, "address": self.address, "outbox": self.outbox}

    def flush(self, timeout: float = 10.0) -> bool:
        """Wait until everything is confirmed, at most *timeout* seconds. True when nothing is waiting any more."""
        end = time.monotonic() + timeout
        self._wake.set()
        while self._waiting():
            if time.monotonic() > end or not self._thread.is_alive():
                return False
            time.sleep(0.02)
        return True

    def close(self, timeout: float = 5.0) -> dict:
        """Try for *timeout* seconds to deliver what waits, then stop. Warns when results stay in the folder; the next sender with it goes on."""
        if not self._stop.is_set():
            self.flush(timeout)
            self._stop.set()
            self._wake.set()
            self._thread.join(self._line.o["timeout"] + 5)
            left = self.status()
            if left["pending"]:
                warnings.warn("%d results were NOT sent to %s and wait in %s (%s)"
                              % (left["pending"], self.address, self.outbox, left["last_error"]), RuntimeWarning, stacklevel=2)
        return self.status()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _failed(self, text):
        secret = self._line.o["password"]
        text = text.replace(secret, "***") if secret else text
        with self._lock:
            first, self._error, self._good = self._error is None, text, False
            self._error_at = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
        if first:
            _log.warning("results are not being sent to %s: %s; they are kept in %s", self.address, text, self.outbox)

    def _run(self):
        while not self._stop.is_set():
            self._wake.wait(None if self._error is None else _WAITS[min(self._tries, len(_WAITS) - 1)])
            self._wake.clear()
            try:
                self._deliver_all()
            except Exception as exc:                                              # noqa: BLE001 (whatever the library raises: keep, try again)
                self._tries += 1
                self._failed("%s: %s" % (type(exc).__name__, exc))
                self._hang_up()
                self._stop.wait(min(0.2, _WAITS[0]))                                # a call of send() does not make it hammer the other side
        self._hang_up()

    def _deliver_all(self):
        while not self._stop.is_set():
            names = self._waiting()
            if not names:
                break
            for name in names:
                if self._stop.is_set():
                    return
                path = os.path.join(self.outbox, name)
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                self._line.deliver(text)
                os.remove(path)
                self._tries = 0
                with self._lock:
                    back, self._error, self._good = self._error is not None, None, True
                    self._sent += 1
                if back:
                    _log.warning("results are being sent to %s again", self.address)

    def _hang_up(self):
        try:
            self._line.close()
        except Exception as exc:                                                  # noqa: BLE001 (closing a line that is gone)
            _log.debug("closing the line: %s", exc)
