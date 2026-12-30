"""Exercise the CAIO ABI with local fakes. / CAIO の呼び出しを模擬ドライバーで検証する。"""
from collections import deque
import ctypes as ct
import json
from pathlib import Path
import re
import sys
from threading import Event

import pytest

from fullseye import signal_input as si
from fullseye._contec_signal import _ALLOWED_CALLS, _call
from fullseye.signal_input_cli import main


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
        self.period = 20_000.0
        self.period_override = None
        self.settings = dict(TransferMode=1, MemoryType=1, ClockType=1, StartTrigger=1, StopTrigger=0)
        self.fifo = deque()
        self.stored = deque()
        self.running = False
        self.status = 0
        self.status_on_start = 0
        self.status_on_read = 0
        self.read_count = None
        self.read_code = 0
        self.empty_once = False
        self.idle = Event()
        self.stall = None

    def __getattr__(self, function):
        simples = {"AioExit"}
        setting = function[8:]
        implementation = getattr(type(self), f"_{function}", None)
        if implementation is None and function not in simples and setting not in self.settings:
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
            if setting in self.settings:
                if function.startswith("AioGet"):
                    _write(args[0], ct.c_short, self.settings[setting])
                else:
                    self.settings[setting] = args[0]
            else:
                assert not args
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
        assert method in (0, 1)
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
        assert 0 <= channel < (self.maximum if self.method else self.maximum * 2)
        _write(output, ct.c_short, self.range_code)
        return 0

    def _AioSetAiRangeAll(self, value):
        assert value in (0, 1, 101)
        if not self.keep_range:
            self.range_code = value
        return 0

    def _AioGetAiSamplingClock(self, output):
        _write(output, ct.c_float, self.period)
        return 0

    def _AioSetAiSamplingClock(self, period):
        self.period = self.period_override if period == 10_000 and self.period_override else period
        return 0

    def _AioResetAiMemory(self):
        self.stored.clear()
        return 0

    def _AioResetAiStatus(self):
        self.status = 0
        return 0

    def _AioStartAi(self):
        self.running = True
        self.status = self.status_on_start
        return 0

    def _AioStopAi(self):
        self.running = False
        return 0

    def _AioGetAiStatus(self, output):
        _write(output, ct.c_long, self.status or int(self.running))
        return 0

    def _AioGetAiSamplingCount(self, output):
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
        actual = min(count, self.read_count) if self.read_count is not None else count
        for row in range(actual):
            for channel, value in enumerate(self.fifo.popleft()):
                data[row * self.configured + channel] = value
        _write(samples, ct.c_long, count if self.read_count is None else self.read_count)
        self.status = self.status_on_read
        return self.read_code


@pytest.fixture
def caio(monkeypatch):
    sdk = _CAIO()
    monkeypatch.setitem(sys.modules, "caio", sdk)
    monkeypatch.setattr(si, "platform", "linux")
    return sdk


def _open(*, count=2, allow_reconfigure=True, **options):
    config = dict(device="AIO_TEST", rate_hz=100, input_method="differential", block_samples=2,
                  channels=[si.SignalChannel(f"ai{i}", "V", (-5, 5)) for i in range(count)],
                  allow_reconfigure=allow_reconfigure)
    return si.open_source("contec", **(config | options))


def test_review_contec_channels_does_not_configure_start_or_consume(caio, tmp_path, capsys):
    caio.stored.append((1.5,))
    caio.errors.update(AioInit=20003, AioExit=10004)
    options = tmp_path / "board.json"
    options.write_text(json.dumps({"device": "AIO_TEST", "rate_hz": 100, "channels": [
        {"name": "battery", "raw_unit": "V", "raw_range": [-5, 5]}]}), encoding="utf-8")
    assert main(["channels", "contec", "--config", str(options)]) == 0
    assert caio.calls == ["AioQueryDeviceName", "AioQueryDeviceName"]
    assert caio.range_code == 0 and list(caio.stored) == [(1.5,)]
    result = json.loads(capsys.readouterr().out)
    assert result["devices"] == [{"name": "AIO_TEST", "model": "TEST-BOARD"}]
    assert result["channels"] == [dict(name="battery", raw_unit=None, raw_range=None, range_code=None)]
    assert result["input_method"] is None and result["active_channel_count"] is None
    assert "AioInit can reset settings" in result["detail"]


def test_contec_channels_with_consent_labels_post_init_settings(caio, tmp_path, capsys):
    config = tmp_path / "board.json"
    config.write_text(json.dumps(dict(device="AIO_TEST", allow_reconfigure=True)), encoding="utf-8")
    assert main(["channels", "contec", "--config", str(config)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["channels"][0]["raw_range"] == [-10, 10]
    assert result["detail"] == "Settings after AioInit"
    assert caio.calls[0] == "AioInit" and caio.calls[-1] == "AioExit"


def test_review_contec_read_requires_consent_before_any_mutation(caio):
    with pytest.raises(si.SignalInputError, match="allow_reconfigure"):
        with _open(allow_reconfigure=False):
            pass
    assert not any(call.startswith(("AioSet", "AioReset", "AioStart", "AioStop")) for call in caio.calls)


def test_review_contec_restores_previous_settings(caio):
    settings = caio.settings.copy()
    caio.stored.append((1.5,))
    with _open():
        assert (caio.method, caio.configured, caio.range_code) == (1, 2, 1)
        assert caio.period == 10_000 and caio.settings != settings
    assert (caio.method, caio.configured, caio.range_code) == (0, 1, 0)
    assert caio.period == 20_000 and caio.settings == settings and not caio.stored


@pytest.mark.parametrize("code", [21881, 21886])
def test_review_contec_reduced_read_preserves_scan_and_count(caio, code):
    caio.fifo.extend([(-1.5, 2), (3, -4)])
    caio.read_count, caio.read_code = 1, code
    with _open() as source:
        first, second = source.read(), source.read()
    assert first.raw.tolist() == [[-1.5, 2]]
    assert second.raw.tolist() == [[3, -4]]
    assert first.lost_samples == second.lost_samples == 0


@pytest.mark.parametrize("when", ["start", "read"])
def test_review_contec_overflow_drains_valid_fifo_before_marking_loss(caio, when):
    setattr(caio, f"status_on_{when}", 0x10000)
    caio.fifo.extend([(-1.5, 2), (3, -4), (-5, 4)])
    with _open() as source:
        first, second, fault = source.read(), source.read(), source.read()
        assert source.read() is None
    assert first.raw.tolist() == [[-1.5, 2], [3, -4]]
    assert second.raw.tolist() == [[-5, 4]]
    assert fault.raw.shape == (0, 2) and fault.lost_samples is None and "AIS_OFERR" in fault.detail


def test_contec_refuses_busy_or_armed_board_even_with_consent(caio):
    caio.status = 0x2
    with pytest.raises(si.SignalInputError, match="already running"):
        _open()
    assert caio.calls == ["AioInit", "AioGetAiMaxChannels", "AioGetAiStatus", "AioExit"]


def test_contec_restores_settings_when_open_fails_after_changes(caio):
    caio.errors["AioResetAiStatus"] = 20003
    settings = caio.settings.copy()
    with pytest.raises(si.SignalInputError, match="20003.*another process"):
        _open()
    assert (caio.method, caio.configured, caio.range_code, caio.period) == (0, 1, 0, 20_000)
    assert caio.settings == settings
    assert "AioStartAi" not in caio.calls and caio.calls[-1] == "AioExit"


def test_review_contec_guide_lists_registered_names_then_reads(caio, tmp_path, capsys, monkeypatch):
    guide = (Path(__file__).resolve().parents[1] / "docs/SIGNAL_INPUT.md").read_text(encoding="utf-8")
    section = guide.split("## CONTEC board checklist")[1]
    channels, read = re.findall(r"`python -m fullseye\.signal_input_cli ([^`]+)`", section)
    discovery, battery = re.findall(r"```json\n(.*?)\n *```", section, re.S)
    caio.name = b"AIO000"
    caio.errors["AioSetAiRangeAll"] = 21060
    board = tmp_path / "board.json"
    board.write_text(discovery, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert main(channels.split()) == 0
    reported = json.loads(capsys.readouterr().out)
    assert reported["devices"][0]["name"] == json.loads(battery)["device"]
    assert not reported["channels"] and reported["active_channel_count"] is None
    assert caio.calls == ["AioQueryDeviceName", "AioQueryDeviceName"]
    config = tmp_path / "battery.json"
    config.write_text(battery, encoding="utf-8")
    caio.fifo.append((1.5,))
    assert main(read.split()) == 0
    assert json.loads(capsys.readouterr().out)["values"] == [[1.5]]


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_fifo_call_order_scan_layout_rate_and_teardown(caio, monkeypatch, platform):
    from fullseye import _contec_signal

    monkeypatch.setattr(si, "platform", platform)
    if platform == "linux" or sys.platform == "win32":
        monkeypatch.setattr(_contec_signal, "platform", platform)
    caio.period_override = 10_240.0
    caio.empty_once = True
    caio.fifo.extend([(-1.5, 4.0), (5.0, -2.5), (-5.0, 2.0)])
    with _open() as source:
        first = source.read()
        tail = source.read()
        assert tuple(channel.name for channel in source.list_channels()) == ("ai0", "ai1")
    order = ["AioInit", "AioGetAiStatus", "AioSetAiInputMethod", "AioSetAiChannels", "AioSetAiRangeAll",
             "AioSetAiTransferMode", "AioSetAiMemoryType", "AioSetAiSamplingClock",
             "AioResetAiStatus", "AioResetAiMemory", "AioStartAi", "AioGetAiSamplingDataEx", "AioStopAi", "AioExit"]
    assert [caio.calls.index(call) for call in order] == sorted(caio.calls.index(call) for call in order)
    assert first.raw.tolist() == [[-1.5, 4.0], [5.0, -2.5]]
    assert first.overrange.tolist() == [[False, False], [True, False]]
    assert tail.values.tolist() == [[-5.0, 2.0]] and tail.overrange.tolist() == [[True, False]]
    assert first.rate_hz == 97.65625 and tail.rate_hz == first.rate_hz
    assert tail.start_time - first.start_time == pytest.approx(0.02048, abs=1e-6)
    assert first.lost_samples == tail.lost_samples == 0


def test_read_only_sdk_allowlist(caio):
    expected = {"AioInit", "AioExit", "AioQueryDeviceName", "AioGetAiMaxChannels", "AioGetAiStatus",
                "AioGetAiSamplingCount", "AioGetAiSamplingDataEx", "AioStopAi", "AioStartAi",
                "AioResetAiStatus", "AioResetAiMemory", "AioSetAiRangeAll"}
    expected.update(f"Aio{verb}Ai{setting}" for verb in ("Get", "Set") for setting in
                    ("InputMethod", "Channels", "Range", "TransferMode", "MemoryType", "ClockType",
                     "SamplingClock", "StartTrigger", "StopTrigger"))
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
    assert "AioStartAi" not in caio.calls and caio.configured == 1 and caio.method == 0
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


@pytest.mark.parametrize("status,label", [(0x20000, "sampling clock period error"),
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
    assert any("10004" in note for note in failure.value.__notes__)
    assert caio.calls[-1] == "AioExit" and "AioStopAi" in caio.calls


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
    assert caio.calls[-1] == "AioExit" and "AioStopAi" in caio.calls


def test_invalid_returned_scan_count_is_never_read_from_buffer(caio):
    caio.fifo.append((1.0, 2.0))
    caio.read_count = 3
    with _open() as source:
        with pytest.raises(si.SignalInputError, match="invalid number of scans read"):
            source.read()


def test_contec_flushes_a_partial_block_by_age(caio, monkeypatch):
    from fullseye import _contec_signal

    now = 1000.0
    get_count = _CAIO._AioGetAiSamplingCount
    read_scans = _CAIO._AioGetAiSamplingDataEx

    def count(device, output):
        nonlocal now
        now += 0.01
        return get_count(device, output)

    def read(device, samples, data):
        assert 1000.19 <= now <= 1000.23
        return read_scans(device, samples, data)

    monkeypatch.setattr(_contec_signal, "monotonic", lambda: now)
    monkeypatch.setattr(_CAIO, "_AioGetAiSamplingCount", count)
    monkeypatch.setattr(_CAIO, "_AioGetAiSamplingDataEx", read)
    caio.fifo.append((-1.5, 4.0))
    with _open() as source:
        assert source.read().raw.tolist() == [[-1.5, 4.0]]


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
                                  "allow_reconfigure": True,
                                  "channels": [{"name": "battery", "raw_unit": "V", "raw_range": [-5, 5]}]}),
                      encoding="utf-8")
    assert main(["read", "contec", "--config", str(config)]) == 0
    block = json.loads(capsys.readouterr().out)
    assert block["source"] == "contec" and block["raw"] == [[1.5]] and block["rate_hz"] == 100
