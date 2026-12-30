"""Exercise the CAIO ABI with local fakes. / CAIO の呼び出しを模擬ドライバーで検証する。"""
from collections import deque
import ctypes as ct
import json
import sys
from threading import Event

import pytest

from fullseye import signal_input as si
from fullseye._contec_signal import _ALLOWED_CALLS, _call
from fullseye.signal_input_cli import main


_OPEN_CALLS = (
    "AioInit", "AioGetAiMaxChannels", "AioGetAiStatus", "AioGetAiInputMethod", "AioSetAiInputMethod",
    "AioGetAiInputMethod", "AioGetAiMaxChannels", "AioSetAiChannels", "AioGetAiChannels",
    "AioGetAiRange", "AioGetAiRange", "AioSetAiRangeAll", "AioGetAiRange", "AioGetAiRange",
    "AioSetAiTransferMode", "AioSetAiMemoryType", "AioSetAiClockType", "AioSetAiSamplingClock",
    "AioGetAiSamplingClock", "AioSetAiStartTrigger", "AioSetAiStopTrigger", "AioResetAiStatus",
    "AioResetAiMemory", "AioStartAi",
)


def _write(pointer, kind, value):
    assert isinstance(pointer._obj, kind)
    ct.cast(pointer, ct.POINTER(kind))[0] = value


class _CAIO:
    def __init__(self):
        self.calls = []
        self.errors = {}
        self.name = b"AIO_TEST"
        self.method = 0
        self.maximum = 2
        self.configured = 1
        self.range_code = 0
        self.keep_range = False
        self.period = 10_000.0
        self.fifo = deque()
        self.running = False
        self.status = 0
        self.status_on_read = 0
        self.read_count = None
        self.empty_once = False
        self.idle = Event()
        self.stall = None

    def __getattr__(self, function):
        args_by_setter = {
            "AioSetAiTransferMode": (0,), "AioSetAiMemoryType": (0,),
            "AioSetAiClockType": (0,), "AioSetAiSamplingClock": (10_000.0,),
            "AioSetAiStartTrigger": (0,), "AioSetAiStopTrigger": (4,),
            "AioResetAiStatus": (), "AioResetAiMemory": (), "AioExit": (),
        }
        implementation = getattr(type(self), f"_{function}", None)
        if implementation is None and function not in args_by_setter:
            raise AttributeError(function)

        def entry(*args):
            self.calls.append(function)
            if function not in ("AioInit", "AioQueryDeviceName"):
                handle, *args = args
                assert isinstance(handle, ct.c_short) and handle.value == 17
            if function in self.errors:
                return self.errors[function]
            if implementation is not None:
                return implementation(self, *args)
            assert tuple(args) == args_by_setter[function]
            return 0

        return entry

    def _AioInit(self, name, handle):
        if name != self.name:
            return 10000
        _write(handle, ct.c_short, 17)
        return 0

    def _AioQueryDeviceName(self, index, name, model):
        assert len(name) == len(model) == 256
        if index:
            assert index == 1
            return 10006
        name.value = self.name
        model.value = b"TEST-BOARD"
        return 0

    def _AioGetAiInputMethod(self, output):
        _write(output, ct.c_short, self.method)
        return 0

    def _AioSetAiInputMethod(self, method):
        assert method == 1
        self.method = method
        return 0

    def _AioGetAiMaxChannels(self, output):
        _write(output, ct.c_short, self.maximum if self.method else self.maximum * 2)
        return 0

    def _AioSetAiChannels(self, count):
        assert 1 <= count <= self.maximum
        self.configured = count
        return 0

    def _AioGetAiChannels(self, output):
        _write(output, ct.c_short, self.configured)
        return 0

    def _AioGetAiRange(self, channel, output):
        assert 0 <= channel < self.configured
        _write(output, ct.c_short, self.range_code)
        return 0

    def _AioSetAiRangeAll(self, value):
        assert value in (1, 101)
        if not self.keep_range:
            self.range_code = value
        return 0

    def _AioGetAiSamplingClock(self, output):
        _write(output, ct.c_float, self.period)
        return 0

    def _AioStartAi(self):
        self.running = True
        return 0

    def _AioStopAi(self):
        self.running = False
        return 0

    def _AioGetAiStatus(self, output):
        _write(output, ct.c_long, self.status or int(self.running))
        return 0

    def _AioGetAiSamplingCount(self, output):
        assert self.running
        if not self.fifo:
            self.idle.set()
            if self.stall is not None:
                assert self.stall.wait(3)
        _write(output, ct.c_long, len(self.fifo))
        return 0

    def _AioGetAiSamplingDataEx(self, samples, data):
        count = samples._obj.value
        assert isinstance(data, ct.Array) and data._type_ is ct.c_float
        assert 0 < count <= len(self.fifo) and count * self.configured <= len(data)
        if self.empty_once:
            self.empty_once = False
            return 21885
        for row in range(count):
            for channel, value in enumerate(self.fifo.popleft()):
                data[row * self.configured + channel] = value
        _write(samples, ct.c_long, count if self.read_count is None else self.read_count)
        self.status = self.status_on_read
        return 0


@pytest.fixture
def caio(monkeypatch):
    sdk = _CAIO()
    monkeypatch.setitem(sys.modules, "caio", sdk)
    monkeypatch.setattr(si, "platform", "linux")
    return sdk


def _open(*, count=2, **options):
    config = dict(device="AIO_TEST", rate_hz=100, input_method="differential", block_samples=2,
                  channels=[si.SignalChannel(f"ai{i}", "V", (-5, 5)) for i in range(count)])
    return si.open_source("contec", **(config | options))


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_fifo_call_order_scan_layout_rate_and_teardown(caio, monkeypatch, platform):
    monkeypatch.setattr(si, "platform", platform)
    caio.period = 10_240.0
    caio.empty_once = True
    caio.fifo.extend([(-1.5, 4.0), (5.0, -2.5), (-5.0, 2.0)])
    with _open() as source:
        first = source.read()
        tail = source.read()
        assert tuple(channel.name for channel in source.list_channels()) == ("ai0", "ai1")
    assert tuple(caio.calls[:len(_OPEN_CALLS)]) == _OPEN_CALLS
    assert caio.calls[-2:] == ["AioStopAi", "AioExit"]
    assert first.raw.tolist() == [[-1.5, 4.0], [5.0, -2.5]]
    assert first.overrange.tolist() == [[False, False], [True, False]]
    assert tail.values.tolist() == [[-5.0, 2.0]] and tail.overrange.tolist() == [[True, False]]
    assert first.rate_hz == 97.65625 and tail.rate_hz == first.rate_hz
    assert tail.start_time - first.start_time == pytest.approx(0.02048, abs=1e-6)
    assert first.lost_samples == tail.lost_samples == 0


def test_read_only_sdk_allowlist(caio):
    expected = set(_OPEN_CALLS) | {"AioQueryDeviceName", "AioGetAiSamplingCount",
                                   "AioGetAiSamplingDataEx", "AioStopAi", "AioExit"}
    assert _ALLOWED_CALLS == expected
    for disallowed in ("AioSingleAoEx", "AioOutputDoByte", "AioResetDevice", "AioSetEcuSignal"):
        with pytest.raises(si.SignalInputError, match="outside the input allowlist"):
            _call(caio, disallowed)
    assert caio.calls == []


def test_missing_name_lists_registered_names_without_opening_them(caio):
    with pytest.raises(si.SignalInputError, match="10000.*device name.*AIO_TEST.*TEST-BOARD"):
        _open(device="missing")
    assert caio.calls == ["AioInit", "AioQueryDeviceName", "AioQueryDeviceName"]


def test_channel_limit_comes_from_selected_input_method(caio):
    with pytest.raises(si.SignalInputError, match="requested 3 channels.*reports 2 for differential"):
        _open(count=3)
    assert "AioSetAiChannels" not in caio.calls
    assert caio.calls[-1] == "AioExit"


def test_board_without_analog_input_is_refused_before_configuration(caio):
    caio.maximum = 0
    with pytest.raises(si.SignalInputError, match="reports no analog input channels"):
        _open()
    assert caio.calls == ["AioInit", "AioGetAiMaxChannels", "AioExit"]


@pytest.mark.parametrize("code", [21060, 21061, 0])
def test_range_refusal_reports_active_range_and_vendor_code(caio, code):
    caio.keep_range = True
    caio.errors["AioSetAiRangeAll"] = code
    expected = r"requested -5 to 5 V.*ai0 -10 to 10 V" if not code else rf"{code}.*ai0 -10 to 10 V"
    with pytest.raises(si.SignalInputError, match=f"(?i){expected}"):
        _open()
    assert "AioStartAi" not in caio.calls and caio.calls[-1] == "AioExit"


def test_current_scaling_uses_sdk_milliamps_and_fixed_range(caio):
    caio.range_code = 101
    caio.fifo.extend([(4.0,), (12.0,), (20.0,)])
    channel = si.SignalChannel("loop", "mA", (4, 20), si.SignalScale.current_loop(-10, 10, "kPa"))
    with _open(channels=[channel]) as source:
        first, tail = source.read(), source.read()
    assert first.raw.tolist() == [[4.0], [12.0]] and first.values.tolist() == [[-10.0], [0.0]]
    assert tail.values.tolist() == [[10.0]]
    assert "AioSetAiRangeAll" not in caio.calls


def test_range_without_an_sdk_code_reports_board_range(caio):
    with pytest.raises(si.SignalInputError, match="no CAIO range code.*-2 to 2.*ai0 -10 to 10 V"):
        _open(channels=[si.SignalChannel("ai0", "V", (-2, 2))])
    assert "AioSetAiRangeAll" not in caio.calls and caio.calls[-1] == "AioExit"


@pytest.mark.parametrize("status,label", [(0x10000, "FIFO overflow"), (0x20000, "sampling clock period error"),
                                          (0x40000, "analog conversion error")])
def test_terminal_status_discards_unverified_samples_and_marks_unknown_loss(caio, status, label):
    caio.status_on_read = status
    caio.fifo.extend([(-1.5, 2.0)])
    with _open() as source:
        fault = source.read()
        assert source.read() is None
    assert label in fault.detail and f"0x{status:08X}" in fault.detail
    assert fault.raw.shape == (0, 2) and fault.lost_samples is None and not fault.disconnected


def test_link_failure_and_close_errors_keep_vendor_codes(caio):
    caio.errors.update(AioGetAiSamplingCount=64, AioStopAi=21480, AioExit=10004)
    with pytest.raises(si.SignalInputError, match="21480.*stop conversion") as failure:
        with _open() as source:
            block = source.read()
            assert block.disconnected and block.lost_samples is None and "64: USB communication" in block.detail
    assert "10004" in failure.value.__notes__[0]
    assert caio.calls[-2:] == ["AioStopAi", "AioExit"]


def test_fifo_empty_respects_timeout_and_open_task_is_exclusive(caio):
    caio.stall = Event()
    with _open() as source:
        try:
            assert caio.idle.wait(1)
            with pytest.raises(TimeoutError, match="reading signal source contec"):
                source.read(timeout=0.02)
            with pytest.raises(si.SignalInputError, match="already has an open"):
                _open()
        finally:
            caio.stall.set()
    assert caio.calls.count("AioInit") == 1
    assert caio.calls[-2:] == ["AioStopAi", "AioExit"]


def test_invalid_returned_scan_count_is_never_read_from_buffer(caio):
    caio.fifo.append((1.0, 2.0))
    caio.read_count = 3
    with _open() as source:
        with pytest.raises(si.SignalInputError, match="invalid number of scans read"):
            source.read()


def test_catalog_discovery_has_no_sdk_import_and_interface_names_its_drivers(monkeypatch):
    monkeypatch.setattr(si, "find_spec", lambda name: object() if name == "caio" else None)
    monkeypatch.setattr(si, "platform", "win32")

    def unexpected_import(name):
        pytest.fail(f"Unexpected SDK import: {name}")

    monkeypatch.setattr(si, "import_module", unexpected_import)
    rows = {row["name"]: row for row in si.capabilities()}
    assert rows["contec"]["implemented"] and rows["contec"]["available"]
    assert not rows["contec"]["tested_on_real_hardware"]
    assert not rows["interface"]["implemented"] and not rows["interface"]["available"]
    with pytest.raises(si.SignalInputError, match=r"Interface Corporation GPC-3100.*GPG-3100"):
        si.open_source("interface")
    monkeypatch.setattr(si, "platform", "darwin")
    assert not next(row for row in si.capabilities() if row["name"] == "contec")["available"]
    with pytest.raises(si.SignalInputError, match="Windows or Linux"):
        _open()


def test_battery_cli_config(caio, tmp_path, capsys):
    caio.name = b"AIO000"
    caio.fifo.append((1.5,))
    config = tmp_path / "battery.json"
    config.write_text(json.dumps({"device": "AIO000", "rate_hz": 100, "input_method": "single-ended",
                                  "channels": [{"name": "battery", "raw_unit": "V", "raw_range": [-5, 5]}]}),
                      encoding="utf-8")
    assert main(["read", "contec", "--config", str(config)]) == 0
    block = json.loads(capsys.readouterr().out)
    assert block["source"] == "contec" and block["raw"] == [[1.5]] and block["rate_hz"] == 100
