# -*- coding: utf-8 -*-
"""Sending results: only to this PC unless told, never holding up the inspection, never losing one silently. All traffic stays on 127.0.0.1."""
import json
import os
import socket
import struct
import threading
import time
import warnings

import pytest

import fullseye as fs


def _result(k=0):
    return fs.result_make({"n": k}, {"n": {"min": 0}}, {"n": "1"}, part="A-%d" % k, device="s", pipeline="p", pipeline_version="1")


def _read(text):
    """What arrived, without the part that the sender adds."""
    r = fs.result_read(text)
    assert set(r.pop("delivery")) == {"sequence", "stored", "sent", "newer", "quality"}
    return r


class Broker:
    """The part of an MQTT 3.1.1 broker that takes results: CONNECT, PUBLISH QoS 1, PINGREQ. Written from the public standard."""

    def __init__(self, port=0, user=None, confirm=True):
        self.user, self.confirm, self.got, self.conns = user, confirm, [], []
        self.s = socket.create_server(("127.0.0.1", port))
        self.port = self.s.getsockname()[1]
        self.t = threading.Thread(target=self._accept, daemon=True)
        self.t.start()

    def _accept(self):
        while True:
            try:
                c, _ = self.s.accept()
            except OSError:
                return
            self.conns.append(c)
            threading.Thread(target=self._talk, args=(c,), daemon=True).start()

    @staticmethod
    def _read(f):
        head, n, shift = f.read(1), 0, 0
        if not head:
            raise EOFError
        while True:
            b = f.read(1)[0]
            n |= (b & 127) << shift
            shift += 7
            if b < 128:
                return head[0], f.read(n)

    def _talk(self, c):
        try:
            f = c.makefile("rb")
            while True:
                head, b = self._read(f)
                if head >> 4 == 1:
                    p, words = 10, []
                    while p < len(b):
                        n = struct.unpack_from(">H", b, p)[0]
                        words.append(b[p + 2:p + 2 + n].decode())
                        p += 2 + n
                    good = self.user is None or words[1:] == list(self.user)
                    c.sendall(bytes([0x20, 2, 0, 0 if good else 5]))
                elif head >> 4 == 3:
                    n = struct.unpack_from(">H", b)[0]
                    assert head & 6 == 2 and not head & 1                     # QoS 1, not retained
                    self.got.append((b[2:2 + n].decode(), b[4 + n:].decode("utf-8")))
                    if self.confirm:
                        c.sendall(b"\x40\x02" + b[2 + n:4 + n])
                elif head >> 4 == 12:
                    c.sendall(b"\xd0\x00")
        except (OSError, EOFError, IndexError):
            pass

    def close(self):
        try:
            self.s.shutdown(socket.SHUT_RDWR)                             # Linux: a port stays taken while a thread waits in accept()
        except OSError:
            pass
        self.s.close()
        self.t.join(5)
        for c in self.conns:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            c.close()


def _free_port():
    with socket.create_server(("127.0.0.1", 0)) as s:
        return s.getsockname()[1]


def _until(f, seconds=30):
    end = time.monotonic() + seconds
    while not f():
        assert time.monotonic() < end, "waited too long"
        time.sleep(0.02)


def test_mqtt_delivers_in_order_and_empties_the_outbox(tmp_path):
    b = Broker()
    want = [_result(k) for k in range(20)]
    with fs.ResultSender("mqtt://127.0.0.1:%d/line%%201/results" % b.port, outbox=tmp_path / "o") as line:
        for r in want:
            assert line.send(r)["state"] == "stored"
        assert line.flush(10)
        s = line.status()
    assert s["delivering"] is True and s["pending"] == 0 and s["sent"] == 20 and s["last_error"] is None
    assert [t for t, _ in b.got] == ["line 1/results"] * 20
    assert [_read(x) for _, x in b.got] == want
    b.close()


def test_line_down_does_not_hold_up_and_is_said_and_made_good(tmp_path):
    port = _free_port()
    line = fs.ResultSender("mqtt://127.0.0.1:%d/r" % port, outbox=tmp_path / "o", timeout=5)
    t0 = time.monotonic()
    want = [_result(k) for k in range(10)]
    for r in want:
        line.send(r)
    assert time.monotonic() - t0 < 40                           # waiting for the network would take 10 x 5 s
    _until(lambda: line.status()["delivering"] is False)
    s = line.status()
    assert s["pending"] == 10 and s["sent"] == 0 and s["last_error"] and s["last_error_at"]
    with pytest.warns(RuntimeWarning, match="10 results were NOT sent"):
        line.close(0.1)
    b = Broker(port)                                                      # a new program with the same folder goes on where the other stopped
    with fs.ResultSender("mqtt://127.0.0.1:%d/r" % port, outbox=tmp_path / "o") as line:
        assert line.flush(20)
    assert [json.loads(x)["id"] for _, x in b.got] == [r["id"] for r in want]
    b.close()


def test_broker_that_comes_back(tmp_path):
    b = Broker()
    with fs.ResultSender("mqtt://127.0.0.1:%d/r" % b.port, outbox=tmp_path / "o", timeout=1) as line:
        line.send(_result(1))
        assert line.flush(10)
        b.close()
        line.send(_result(2))
        _until(lambda: line.status()["delivering"] is False)
        assert line.status()["pending"] == 1
        b2 = Broker(b.port)
        assert line.flush(20)
        assert line.status()["delivering"] is True
    assert json.loads(b2.got[-1][1])["part"]["number"] == "A-2"
    b2.close()


def test_without_confirmation_it_stays(tmp_path):
    b = Broker(confirm=False)
    line = fs.ResultSender("mqtt://127.0.0.1:%d/r" % b.port, outbox=tmp_path / "o", timeout=0.5)
    line.send(_result())
    _until(lambda: line.status()["delivering"] is False)
    assert line.status()["pending"] == 1 and "confirm" in line.status()["last_error"]
    with pytest.warns(RuntimeWarning, match="NOT sent"):
        line.close(0.1)
    b.close()


def test_sign_in_and_the_password_is_nowhere(tmp_path, caplog):
    b = Broker(user=("line", "pw-7731"))
    url, box = "mqtt://127.0.0.1:%d/r" % b.port, tmp_path / "o"
    with fs.ResultSender(url, outbox=box, username="line", password="pw-7731") as line:
        line.send(_result())
        assert line.flush(10)
    bad = fs.ResultSender(url, outbox=box, username="line", password="pw-wrong", timeout=1)
    bad.send(_result())
    _until(lambda: bad.status()["delivering"] is False)
    seen = repr(bad) + str(bad.status()) + caplog.text + "".join(p.read_text(encoding="utf-8") for p in box.iterdir())
    assert "pw-" not in seen and "refused" in seen
    with pytest.warns(RuntimeWarning):
        bad.close(0)
    b.close()


@pytest.mark.parametrize("url, more, text", [
    ("mqtt://192.0.2.1/r", {}, "not this PC"), ("mqtts://broker.invalid/r", {}, "not this PC"), ("mqtt://localhost.invalid/r", {}, "not this PC"),
    ("mqtt://0.0.0.0/r", {}, "not this PC"), ("mqtt://192.0.2.1/r", {"allow_remote": True}, "without encryption"),
    ("opc.tcp://192.0.2.1:4840", {"allow_remote": True, "node": "ns=2;s=R"}, "without encryption"),
    ("mqtt://u:p@127.0.0.1/r", {}, "apart from the address"), ("mqtt://127.0.0.1", {}, "topic"), ("mqtt://127.0.0.1/a/%23", {}, "topic"),
    ("mqtt://127.0.0.1/$SYS/x", {}, "topic"), ("http://127.0.0.1/r", {}, "mqtt://"), ("", {}, "mqtt://"), (None, {}, "mqtt://"),
    ("opc.tcp://127.0.0.1:4840", {}, "node="), ("mqtt://127.0.0.1/r", {"password": "x"}, "username"), ("mqtt://127.0.0.1/r", {"ca_file": "a"}, "mqtts"),
    ("mqtts://127.0.0.1/r", {"cert_file": "a"}, "belong together"),
    ("opc.tcp://127.0.0.1", {"node": "i=1", "cert_file": "a", "key_file": "b"}, "who answers")])
def test_refuses_an_address(tmp_path, url, more, text):
    with pytest.raises(ValueError, match=text) as e:
        fs.ResultSender(url, outbox=tmp_path / "o", **more)
    assert "u:p" not in str(e.value)
    assert not (tmp_path / "o").exists()


def test_a_folder_belongs_to_one_address(tmp_path):
    fs.ResultSender("mqtt://127.0.0.1:1/a", outbox=tmp_path / "o").close(0)
    with pytest.raises(ValueError, match="belongs to"):
        fs.ResultSender("mqtt://127.0.0.1:1/b", outbox=tmp_path / "o")


def test_full_disk_is_said_and_does_not_raise(tmp_path, monkeypatch):
    line = fs.ResultSender("mqtt://127.0.0.1:%d/r" % _free_port(), outbox=tmp_path / "o")

    def full(*_):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(line, "_store", full)
    with pytest.warns(RuntimeWarning, match="NOT stored"):
        s = line.send(_result())
    assert s["state"] == "lost" and s["lost"] == 1 and s["delivering"] is False
    with pytest.raises(ValueError):
        line.send({"verdict": "OK"})
    line.close(0)


def test_mqtt_with_encryption_checks_who_answers(tmp_path):
    """The certificate of the broker is checked: with its own CA it is taken, with that of the system it is not."""
    import ssl
    ca, key = _certificate(tmp_path)
    plain = Broker()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(ca, key)
    plain.s.close()
    b = Broker.__new__(Broker)
    b.user, b.confirm, b.got, b.conns = None, True, [], []
    b.s = ctx.wrap_socket(socket.create_server(("127.0.0.1", 0)), server_side=True)
    b.port = b.s.getsockname()[1]

    def accept():
        while True:
            try:
                c, _ = b.s.accept()
            except ssl.SSLError:
                continue
            except OSError:
                return
            b.conns.append(c)
            threading.Thread(target=b._talk, args=(c,), daemon=True).start()
    b.t = threading.Thread(target=accept, daemon=True)
    b.t.start()
    with fs.ResultSender("mqtts://127.0.0.1:%d/r" % b.port, outbox=tmp_path / "o", ca_file=ca) as line:
        line.send(_result())
        assert line.flush(10), line.status()
    assert len(b.got) == 1
    line = fs.ResultSender("mqtts://127.0.0.1:%d/r" % b.port, outbox=tmp_path / "p", timeout=2)
    line.send(_result())
    _until(lambda: line.status()["delivering"] is False)
    assert "CERTIFICATE" in line.status()["last_error"].upper() and len(b.got) == 1
    with pytest.warns(RuntimeWarning):
        line.close(0)
    b.close()


def _certificate(folder, uri=None):
    pytest.importorskip("cryptography")
    import datetime as dt
    import ipaddress
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(65537, 2048)
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "test")])
    now = dt.datetime.now(dt.timezone.utc)
    alt = [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))] + ([x509.UniformResourceIdentifier(uri)] if uri else [])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName(alt), False).add_extension(x509.BasicConstraints(True, None), True).sign(key, hashes.SHA256()))
    a, b = os.path.join(folder, "cert.pem"), os.path.join(folder, "key.pem")
    with open(a, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    with open(b, "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return a, b


def test_opcua_variable_and_method(tmp_path):
    sync = pytest.importorskip("asyncua.sync")
    from asyncua import ua, uamethod
    port, got = _free_port(), []

    @uamethod
    def take(parent, text):
        got.append(text)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        server = sync.Server()
        server.set_endpoint("opc.tcp://127.0.0.1:%d/" % port)
        ns = server.register_namespace("urn:test")
        thing = server.nodes.objects.add_object(ns, "Line")
        var = thing.add_variable(ns, "Result", "")
        var.set_writable()
        m = thing.add_method(ns, "Take", take, [ua.Argument(Name="result", DataType=ua.NodeId(ua.ObjectIds.String), ValueRank=-1)], [])
        locked = thing.add_variable(ns, "Locked", "")
        server.start()
    try:
        r, url = _result(5), "opc.tcp://127.0.0.1:%d/" % port
        with fs.ResultSender(url, outbox=tmp_path / "v", node=var.nodeid.to_string()) as line:
            line.send(r)
            assert line.flush(20), line.status()
        assert _read(var.read_value()) == r
        want = [_result(k) for k in range(5)]
        with fs.ResultSender(url, outbox=tmp_path / "m", node=thing.nodeid.to_string(), method=m.nodeid.to_string()) as line:
            for x in want:
                line.send(x)
            assert line.flush(20), line.status()
        assert [_read(x) for x in got] == want
        line = fs.ResultSender(url, outbox=tmp_path / "w", node=locked.nodeid.to_string())
        line.send(r)
        _until(lambda: line.status()["delivering"] is False)
        assert line.status()["pending"] == 1
        with pytest.warns(RuntimeWarning):
            line.close(0)
    finally:
        server.stop()
