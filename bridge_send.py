# -*- coding: utf-8 -*-
"""bridge_send — send inspection results over MQTT or OPC UA, without ever holding up the inspection.

:class:`ResultSender` writes each result to a folder on this PC first (the *outbox*), and a thread of its own delivers it from there. A result leaves
the outbox only when the other side has confirmed it. When the line is down, results collect in the folder, also across a restart, and
:meth:`ResultSender.status` says so: ``delivering`` is False, ``pending`` how many are waiting, ``last_error`` why.

Safe by default: the address has to be written by you, only this PC (127.0.0.1) is allowed until you say ``allow_remote=True``, and a remote address needs
encryption until you say ``allow_plain=True``. Proxies of the environment (``mqtt_proxy``, ...) are not used. Passwords are never written to the outbox, to messages or to the log.

Results are delivered in the order of :meth:`ResultSender.send`, by a running number and never by the clock. Every delivered result has a part
``delivery``: ``sequence`` (the running number), ``stored`` and ``sent`` (times), ``newer`` (how many later results were already waiting when it was sent)
and ``quality``: ``"latest"``, or ``"old"`` when there are later ones.

What a receiver has to do:

* A result can arrive twice, when the confirmation got lost: compare the ``id``.
* **While the line is down, a variable of OPC UA keeps the result of an earlier part**, and nothing on this side can change that. A result counts for a
  part only when its ``part.serial`` is that of the part (or, without serial numbers, its ``sequence`` is not the one of the part before) and its
  ``quality`` is ``"latest"``. When that does not come in time, there is no verdict: not a good part.
* A gap in ``sequence`` means that a result was lost or set aside.
"""
from __future__ import annotations

import datetime as _dt
import errno
import ipaddress
import json
import logging
import os
import re
import threading
import time
import uuid
import warnings
from typing import Any, Optional
from urllib.parse import unquote, urlsplit

__all__ = ["ResultSender"]

_log = logging.getLogger("fullseye.send")
_PORTS = {"mqtt": 1883, "mqtts": 8883, "opc.tcp": 4840}
_WAITS = (0.5, 1, 2, 5, 10, 30, 60)
_NAME = re.compile(r"r_(\d{20})_([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\.json\Z")     # running number, id of the result
_MARKS = ("sent.json", "copy_of_sent.json")                                      # the last number that was confirmed, twice
_TRIES = 3                                                                    # so often the first in the row may fail before the next one is tried


def _utc():
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _lock_folder(path):
    """An open file that nobody else can lock, or None when somebody has it. The lock ends with the process, also when it is killed."""
    f = open(path, "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(1 << 30)                                                   # far behind the end: the file stays readable
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK, getattr(errno, "EDEADLOCK", errno.EDEADLK)):
            f.close()
            return None
        _log.warning("the folder of %s cannot be locked (%s): make sure that only one sender uses it", path, exc)
    return f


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

    def _direct(self):
        """The client of paho without its proxies: it would take one from the environment, and results would go to an address nobody allowed."""
        base = self.mqtt.Client
        if not hasattr(base, "_get_proxy"):                                           # another paho: do not guess what it does
            import urllib.request
            if "mqtt" in urllib.request.getproxies():
                raise ConnectionError("mqtt_proxy is set in the environment, and this version of paho-mqtt cannot be kept from using it; unset it")
            return base

        class Direct(base):
            def _get_proxy(self):
                return None
        return Direct

    def _connect(self):
        o, mqtt = self.o, self.mqtt
        new = getattr(mqtt, "CallbackAPIVersion", None)                               # paho 2 has it, paho 1 does not
        client = self._direct()
        c = client(new.VERSION2, client_id=o["client_id"]) if new else client(client_id=o["client_id"])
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
    it threw a result away because the topic is forbidden: look once at the receiving end after setting up. A method of OPC UA counts as done when the
    call succeeds (status Good); a ``False`` that it returns is not looked at. One sender per folder at a time; a second one is refused.

    A stored result that cannot be read any more (a damaged file), or that the other side does not take while it takes the next one, is **set aside**: it
    stays in the folder as ``bad_...``, is not counted as sent, is written to the log, and ``status()["set_aside"]`` counts it. It does not hold up the
    others. The same happens to a file whose number was already passed, for example one copied from another folder: sent now, an old result would come
    after a newer one. **A result is deleted only when the other side has confirmed this very result.** The folder also holds ``sent.json`` (the last
    number that was confirmed), its copy ``copy_of_sent.json`` and ``address.json``: leave them there. When ``sent.json`` cannot be written (a full disk, a
    locked file), the file of the last confirmed result stays as ``sent_...`` until it can: it keeps the number, so that a restart does not use it again.
    When one of the two copies is damaged, the other one is used. When neither can be read, the sender does not start (``ValueError``, which says what to
    do): numbers that begin at 1 again would name two results.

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
        try:                                                                      # errors of urlsplit show parts of the address, perhaps a password
            u = urlsplit(address) if isinstance(address, str) else None
            port = u.port if u is not None else None
        except ValueError:
            raise ValueError("%s: the host or the port of the address cannot be read (the address is not shown, in case it has a password); give "
                             "username= and password= apart from it" % op) from None
        if u is not None and "@" in u.path:
            raise ValueError("%s: an @ after the host. Give username= and password= apart from the address; an @ in a topic is written %%40" % op)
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
        port = port or _PORTS[u.scheme]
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
        self._lock, self._wake, self._stop = threading.Lock(), threading.Event(), threading.Event()
        self._put = threading.Lock()                                              # number and file of one result belong together
        self._done: set = set()                                                   # confirmed, and still in the folder
        self._kept: set = set()                                                   # sent_...: confirmed, and the only trace of their number
        self._not_sent: set = set()                                               # set aside, and could not be renamed
        self._trial: Optional[str] = None                                         # in _not_sent, but only until it is known whether the next one goes
        self._fails: dict = {}
        self._aside, self._aside_why, self._sent_at = 0, None, None
        self._unwritten = False                                                   # said already that sent.json cannot be written
        self._held = _lock_folder(os.path.join(self.outbox, "lock"))
        if self._held is None:
            raise ValueError("%s: another sender is using the folder %s; close it first, or take another folder" % (op, self.outbox))
        try:
            self._claim(op)
            self._recover()
        except BaseException:
            self._held.close()
            raise
        self._sent = self._lost = self._tries = 0
        self._good: Optional[bool] = None
        self._error: Optional[str] = None
        self._error_at: Optional[str] = None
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

    def _recover(self):
        """Go on where the last sender with this folder stopped: the next number, and what is confirmed but still there."""
        self._upto, not_sent, confirmed = self._read_marks()
        names = os.listdir(self.outbox)
        self._kept = {n for n in names if n.startswith("sent_") and _NAME.match(n[5:])}
        self._upto = max([self._upto] + [int(_NAME.match(n[5:]).group(1)) for n in self._kept])
        numbers = [int(m.group(1)) for m in (_NAME.match(re.sub(r"^(bad_)+", "", n)) for n in names) if m]
        self._number = max([self._upto] + numbers)
        for name in sorted(names):
            m = _NAME.match(name)
            if not m:
                continue                                                          # not ours; what begins with r_ is looked at when it is its turn
            if name in confirmed:                                                 # this very result, by number and id
                self._done.add(name)
            elif name in not_sent:
                self._set_aside(name, "it was set aside before")
            elif int(m.group(1)) <= self._upto:
                self._set_aside(name, self._passed(name))
        try:
            self._tidy()
        except OSError as exc:
            _log.warning("%s: %s", self.outbox, exc)

    def _read_marks(self):
        """(last number, not sent, confirmed) from sent.json and its copy. Both are written before a confirmed result is deleted, so either one is enough.
        When there is something, but nothing that can be read, the last number is not known: to start at 1 would give a number twice."""
        good, bad, gone = [], [], []
        for name in _MARKS:
            try:
                with open(os.path.join(self.outbox, name), encoding="utf-8") as f:
                    mark = json.load(f)
                upto, lists = mark["sequence"], (mark.get("not_sent", []), mark.get("confirmed", []))      # the number alone is enough
                if type(upto) is not int or not 0 <= upto < 10 ** 18 or not all(isinstance(x, list) for x in lists):
                    raise ValueError("not a file of this sender")
                good.append((upto, len(mark), *lists))
            except FileNotFoundError:
                gone.append(name)
            except OSError as exc:                                                # held by another program
                raise ValueError("ResultSender: %s in %s cannot be read now (%s), and with it the last number; try again" % (name, self.outbox, exc)) from exc
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
                bad.append("%s (%s)" % (name, exc))
        if not good and not bad:                                                  # nothing was confirmed yet
            return 0, [], []
        if not good:
            known = [int(m.group(1)) for m in (_NAME.match(re.sub(r"^(sent_|(bad_)+)", "", n)) for n in os.listdir(self.outbox)) if m]
            raise ValueError(
                "ResultSender: the last number that was confirmed cannot be read any more in %s: %s. To start at 1 again would give the numbers of earlier "
                "results to other ones. Do one of these: (1) take another, empty folder as outbox=; its numbers begin at 1, and what waits here stays here. "
                "(2) Look up the highest delivery.sequence that the receiver has, and write it into sent.json in this folder, in place of N: "
                '{"sequence": N}. Results with a higher number that wait here are then sent.%s'
                % (self.outbox, "; ".join(bad), " The highest number in this folder is %d." % max(known) if known else ""))
        upto, _, *lists = max(good, key=lambda m: m[:2])                          # the same number: the one with the lists, else sent.json, which is written first
        if bad:
            _log.warning("%s: %s cannot be read; the other copy is used, the last number is %d", self.outbox, "; ".join(bad), upto)
        if bad or gone:
            try:
                self._store_marks(upto, *lists)
            except OSError as exc:
                _log.warning("%s: %s", self.outbox, exc)
        return (upto, *lists)

    def _passed(self, name):
        return ("number %d was already passed (%d), and nothing says that this result was confirmed; perhaps it was copied from another folder"
                % (int(_NAME.match(name).group(1)), self._upto))

    def _folder(self):
        """(names that wait, names set aside). The two sets are copied before the folder is read: a confirmed file is removed first and leaves
        its set after that, so a name read in between would look as if it still waited. A result on trial is not decided: it waits."""
        with self._lock:
            done, not_sent = set(self._done), self._not_sent - {self._trial}
        names = os.listdir(self.outbox)
        return (sorted(f for f in names if f.startswith("r_") and f.endswith(".json") and f not in done and f not in not_sent),
                [f for f in names if f.startswith("bad_") or f in not_sent])

    def _waiting(self):
        return self._folder()[0]

    def _mark(self):
        self._store_marks(self._upto, sorted(self._not_sent), sorted(self._done))

    def _store_marks(self, upto, not_sent, confirmed):
        for name in _MARKS:                                                       # one after the other: a stop in between leaves one that is whole
            self._store(name, json.dumps({"sequence": upto, "confirmed": confirmed, "not_sent": not_sent}))

    def _tidy(self):
        """Remove what is confirmed, but only once its number is written down: a restart would use the number again for another result. When that cannot be
        written, the file is renamed to sent_..., which says the same. Before anything later is sent, one of the two has to be done: else a restart
        would send it after a later one."""
        if not self._done and not self._kept:
            return
        error = None
        try:
            self._mark()
        except OSError as exc:
            error = exc
        for name in sorted(self._done):
            path = os.path.join(self.outbox, name)
            try:
                if error is None:
                    os.remove(path)
                else:
                    os.replace(path, os.path.join(self.outbox, "sent_" + name))
                    self._kept.add("sent_" + name)
            except OSError as exc:
                if error is not None:
                    raise OSError("a result is confirmed, but can neither be written down as sent nor renamed or removed; later ones wait: %s" % exc) from error
                if not isinstance(exc, FileNotFoundError):
                    continue
            self._done.discard(name)
        if error is not None and not self._unwritten:
            _log.warning("%s: sent.json cannot be written (%s); the last confirmed result stays there as sent_... until it can", self.outbox, error)
        self._unwritten = error is not None
        for name in sorted(self._kept)[:None if error is None else -1]:           # the names sort by number: the last one is enough
            try:
                os.remove(os.path.join(self.outbox, name))
            except FileNotFoundError:
                pass
            except OSError:
                continue
            self._kept.discard(name)

    def _set_aside(self, name, why):
        with self._lock:
            self._aside += 1
            self._aside_why = "%s: %s" % (name, self._clean(str(why)))
        self._not_sent.add(name)
        try:
            new = os.path.join(self.outbox, "bad_" + name)
            while os.path.exists(new):                                            # never over another one that was set aside
                new = os.path.join(self.outbox, "bad_" + os.path.basename(new))
            os.replace(os.path.join(self.outbox, name), new)
            self._not_sent.discard(name)
        except OSError:
            try:
                self._mark()                                                      # it keeps its name: write down that it was not sent
            except OSError as exc:
                _log.warning("%s: %s", self.outbox, exc)
        self._fails.pop(name, None)
        _log.error("a result was NOT sent to %s and is set aside in %s: %s", self.address, self.outbox, self._aside_why)

    def _load(self, name):
        from bridge_result import result_read
        if not _NAME.match(name):
            raise ValueError("not a file of this sender")
        with open(os.path.join(self.outbox, name), "rb") as f:
            result = result_read(f.read())
        if "delivery" not in result or str(uuid.UUID(result["id"])) != _NAME.match(name).group(2):
            raise ValueError("not a file of this sender")
        return result

    def send(self, result: Any) -> dict:
        """Hand over one result (:func:`result_make`); comes back at once, whether the line is up or not.

        Raises ``ValueError`` when it is not a valid result, which is a fault of the program. A line that is down or a full disk raises
        nothing: the answer is :meth:`status` with ``state`` ``"stored"``, or ``"lost"`` when even the folder could not be written.
        """
        from bridge_result import result_check, result_read, result_text
        result = result_check(result)
        if self._stop.is_set():
            raise ValueError("ResultSender: it is closed")
        with self._put:
            number = self._number + 1
            text = result_text({**result, "delivery": {"sequence": number, "stored": _utc(), "sent": None, "newer": 0, "quality": "old"}})
            result_read(text)                                                     # what the receiver could not read is refused here, not later
            self._number = number                                                 # also when it gets lost: the gap shows it
            name = "r_%020d_%s.json" % (number, uuid.UUID(result["id"]))
            try:
                self._store(name, text)
                lost = None
            except OSError as exc:
                # an error after the file was in place: it is stored, perhaps even sent. Called lost, it would be sent again under another number
                lost = None if self._upto >= number or os.path.exists(os.path.join(self.outbox, name)) else exc
        if lost is not None:
            with self._lock:
                self._lost += 1
            self._failed("the outbox cannot be written: %s" % lost)
            warnings.warn("a result was NOT stored and will not be sent: %s" % lost, RuntimeWarning, stacklevel=2)
            return {"state": "lost", "id": result["id"], **self.status()}
        self._wake.set()
        return {"state": "stored", "id": result["id"], **self.status()}

    def status(self) -> dict:
        """What the line does: ``delivering`` (True after a confirmation, False after a failed try, None before the first; it says how the
        last try went, not whether the line is up now), ``pending`` (not confirmed yet), ``sent``, ``lost``, ``set_aside`` (files in
        the folder that could not be sent, see the class) and ``set_aside_why`` (the last one), ``last_sent_at``, ``last_error``, ``last_error_at``, ``address``, ``outbox``."""
        try:
            pending, aside = map(len, self._folder())
        except OSError:                                                           # the folder is gone
            pending = aside = -1
        with self._lock:
            return {"delivering": self._good, "pending": pending, "sent": self._sent, "lost": self._lost, "set_aside": aside, "set_aside_why": self._aside_why, "last_sent_at": self._sent_at,
                    "last_error": self._error, "last_error_at": self._error_at, "address": self.address, "outbox": self.outbox}

    def flush(self, timeout: float = 10.0) -> bool:
        """Wait until everything is confirmed, at most *timeout* seconds. True when nothing is waiting any more; what was set aside does not wait,
        see ``set_aside`` in :meth:`status`."""
        end = time.monotonic() + timeout
        self._wake.set()
        try:
            while self._waiting():
                if time.monotonic() > end or not self._thread.is_alive():
                    return False
                time.sleep(0.02)
        except OSError:                                                           # the folder is gone, and what waited in it
            return False
        return True

    def close(self, timeout: float = 5.0) -> dict:
        """Try for *timeout* seconds to deliver what waits, then stop. Warns when results stay in the folder; the next sender with it goes on."""
        if not self._stop.is_set():
            self.flush(timeout)
            self._stop.set()
            self._wake.set()
            self._thread.join(self._line.o["timeout"] + 5)
            left = self.status()
            if left["pending"] < 0:
                warnings.warn("the folder %s is gone; whether results were left in it is not known" % self.outbox, RuntimeWarning, stacklevel=2)
            if self._aside:
                warnings.warn("%d results could not be sent to %s and were set aside in %s (%s)"
                              % (self._aside, self.address, self.outbox, left["set_aside_why"]), RuntimeWarning, stacklevel=2)
            if left["pending"] > 0:
                warnings.warn("%d results were NOT sent to %s and wait in %s (%s)"
                              % (left["pending"], self.address, self.outbox, left["last_error"]), RuntimeWarning, stacklevel=2)
        return self.status()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _clean(self, text):
        secret = self._line.o["password"]
        return text.replace(secret, "***") if secret else text

    def _failed(self, text):
        text = self._clean(text)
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
        self._held.close()                                                        # the next sender may have the folder

    def _deliver_all(self):
        self._tidy()
        while not self._stop.is_set():
            names = self._waiting()
            if not names:
                break
            for k, name in enumerate(names):
                if self._stop.is_set():
                    return
                if name in self._not_sent:                                        # set aside a moment ago
                    continue
                try:
                    self._deliver(name, len(names) - k - 1)
                except Exception as exc:                                          # noqa: BLE001 (whatever the library raises)
                    if not self._only_this_one(name, names[k + 1:], exc):
                        raise
                    self._tidy()
                    break                                                         # the next one is delivered already: look again what waits
                self._tidy()

    def _deliver(self, name, later):
        from bridge_result import result_text
        try:
            result = self._load(name)
        except ValueError as exc:
            self._set_aside(name, exc)
            return
        number = int(_NAME.match(name).group(1))
        if number <= self._upto:                                                  # copied into the folder while it is in use
            self._set_aside(name, self._passed(name))
            return
        newer = max(self._number - number, later)
        result["delivery"].update(sequence=number, sent=_utc(), newer=newer, quality="old" if newer else "latest")
        self._line.deliver(result_text(result))
        self._upto = max(self._upto, number)
        self._fails.pop(name, None)
        self._tries = 0
        with self._lock:
            back, self._error, self._good = self._error is not None, None, True
            self._sent += 1
            self._sent_at = _utc()
        self._done.add(name)                                                      # after the count: when nothing waits any more, sent is complete
        if back:
            _log.warning("results are being sent to %s again", self.address)

    def _only_this_one(self, name, later, exc):
        """Is it this result that does not go through, and not the line? It failed several times with the line up, and the next one is taken."""
        if self._line.client is None and not isinstance(exc, PermissionError):    # not even connected: the line
            return False
        self._fails[name] = self._fails.get(name, 0) + 1
        if self._fails[name] < _TRIES or not later:
            return False
        self._hang_up()
        with self._lock:                                                          # first: a stop right after the next one must not take it for sent
            self._trial = name
            self._not_sent.add(name)
        try:
            sent = self._sent
            self._deliver(later[0], len(later) - 1)
            taken = self._sent > sent
        except Exception:                                                         # noqa: BLE001
            taken = False
        if not taken:
            with self._lock:
                self._not_sent.discard(name)
                self._trial = None
            return False
        try:
            self._set_aside(name, "it failed %d times, and the next result was taken: %s: %s" % (_TRIES, type(exc).__name__, exc))
        finally:
            self._trial = None
        return True

    def _hang_up(self):
        try:
            self._line.close()
        except Exception as exc:                                                  # noqa: BLE001 (closing a line that is gone)
            _log.debug("closing the line: %s", exc)
