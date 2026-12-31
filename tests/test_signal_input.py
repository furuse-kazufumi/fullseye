"""Signal acquisition with files and local fakes. / ファイルとローカルの模擬機器で信号入力を検証する。"""
import json
import struct
import wave

import numpy as np
import pytest

from fullseye import signal_input as si
from fullseye.signal_input_cli import main


def test_simulated_guide_example(capsys):
    from examples.read_simulated_signal import main as example

    example()
    assert "[0.0, 0.5, 0.0, -0.5] A" in capsys.readouterr().out


def test_simulated_signed_values_and_gap():
    with si.open_source("simulated", rate_hz=8, samples=9, block_samples=4,
                        voltage_scale=si.SignalScale.shunt(2), drop_at=4, drop_count=2,
                        overrange_at=7, disconnect_at=8) as source:
        first, second, end = list(source.stream(timeout=2))
        assert source.read() is None
        assert source.list_channels() == first.channels
    np.testing.assert_allclose(first.raw[:, 0], [0, 1, 0, -1], atol=1e-12)
    np.testing.assert_allclose(first.values[:, 0], [0, 0.5, 0, -0.5], atol=1e-12)
    np.testing.assert_allclose(first.values[:, 1], [0.25, 0, -0.25, 0], atol=1e-12)
    assert (first.source, first.rate_hz, first.clock_source) == ("simulated", 8, "simulated")
    assert (first.channels[0].unit, first.channels[0].range) == ("A", (-1, 1))
    assert not first.raw.flags.writeable
    assert second.start_time == 0.75 and second.lost_samples == 2
    assert second.raw[1, 0] == 3 and second.values[1, 0] == 1.5
    assert second.overrange.tolist() == [[False, False], [True, False]]
    assert end.disconnected and end.lost_samples is None and end.start_time is None
    assert end.values.shape == (0, 2)


def test_ring_reports_evictions_without_losing_the_source_gap():
    with si.open_source("simulated", realtime=True, rate_hz=1024, samples=16,
                        block_samples=4, ring_blocks=1, drop_at=4) as source:
        source._thread.join(1)
        block = source.read()
        assert source.read() is None
    assert block.start_time == 13 / 1024
    assert len(block.values) == 3 and block.dropped_samples == 12
    assert block.lost_samples == 1


def test_stall_and_stream_deadlines_end_wait():
    with si.open_source("simulated", stall_at=0) as source:
        with pytest.raises(TimeoutError, match="timed out reading"):
            source.read(timeout=0.02)
        with pytest.raises(TimeoutError, match="timed out reading"):
            list(source.stream(timeout=1, read_timeout=0.02))
        assert list(source.stream(timeout=0.02, read_timeout=1)) == []
    with pytest.raises(si.SignalInputError, match="closed"):
        source.read()


def test_metadata_and_limits_fail_closed():
    with pytest.raises(ValueError, match="memory limit"):
        si.open_source("simulated", block_samples=400_000, ring_blocks=2)
    with pytest.raises(ValueError, match="input unit"):
        si.SignalChannel("bad", "mA", (0, 20), si.SignalScale.clamp(0.2))
    with pytest.raises(ValueError, match="positive"):
        si.SignalScale.shunt(0)
    with pytest.raises(ValueError, match="finite"):
        si.open_source("simulated", open_timeout=float("nan"))


def test_csv_replay_scales_and_preserves_originals(tmp_path):
    csv = tmp_path / "recording.csv"
    csv.write_bytes(b"sample,loop,clamp\r\n0,4,-0.5\r\n1,12,1.0\r\n3,22,0\r\n")
    channels = [si.SignalChannel("loop", "mA", (0, 24), si.SignalScale.current_loop(-10, 30, "kPa")),
                si.SignalChannel("clamp", "V", (-5, 5), si.SignalScale.clamp(0.5))]
    with si.open_source("replay", path=csv, rate_hz=2, channels=channels,
                        start_time=12, ring_blocks=1) as source:
        first, second = list(source.stream(timeout=2))
    assert first.start_time == 12 and first.clock_source == "recording_supplied"
    np.testing.assert_allclose(first.values, [[-10, -1], [10, 2]])
    assert first.raw.tolist() == [[4, -0.5], [12, 1]]
    assert second.start_time == 13.5 and second.lost_samples == 1 and second.dropped_samples == 0
    assert second.values.tolist() == [[35, 0]] and second.overrange.tolist() == [[True, False]]
    csv.write_bytes(b"sample,loop,clamp\n0,4,0\n0,4,0\n")
    with si.open_source("replay", path=csv, rate_hz=2, channels=channels) as source:
        with pytest.raises(ValueError, match="strictly increasing"):
            source.read()


def test_paced_wav_replay_preserves_stereo_pcm24(tmp_path):
    wav = tmp_path / "recording.wav"
    raw = [[-8388608, 8388607], [-256, 512], [256, -512]]
    with wave.open(str(wav), "wb") as out:
        out.setparams((2, 3, 2, 0, "NONE", "not compressed"))
        out.writeframes(b"".join(x.to_bytes(3, "little", signed=True) for row in raw for x in row))
    with si.open_source("replay", path=wav, realtime=True, block_samples=2) as source:
        with pytest.raises(TimeoutError):
            source.read(timeout=0.02)
        first = source.read()
        tail = source.read()
        assert source.read() is None
    assert first.raw.tolist() == raw[:2] and tail.raw.tolist() == raw[2:]
    assert first.values[0, 0] == -1 and first.values[1, 1] == 512 / 8388608
    assert first.overrange.tolist() == [[True, True], [False, False]]
    assert first.start_time == 0 and tail.start_time == 1 and tail.rate_hz == 2
    wav.write_bytes(wav.read_bytes()[:-1])
    with pytest.raises(si.SignalInputError, match="truncated"):
        si.open_source("replay", path=wav)


def test_float_wav_keeps_out_of_range_samples(tmp_path):
    wav = tmp_path / "float.wav"
    fmt = struct.pack("<HHIIHH", 3, 1, 8, 32, 4, 32)
    raw = struct.pack("<ff", -0.25, 1.25)
    payload = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(raw)) + raw
    wav.write_bytes(b"RIFF" + struct.pack("<I", len(payload)) + payload)
    with si.open_source("replay", path=wav) as source:
        block = source.read()
    assert block.raw.tolist() == [[-0.25], [1.25]] and block.values.tolist() == block.raw.tolist()
    assert block.overrange.tolist() == [[False], [True]] and block.channels[0].raw_unit == "FS"


@pytest.mark.parametrize("line", [b"0,1", b"0,nan\n", b"0,1e309\n", b"-1,1\n", b"00,1\n",
                                  b"0, 1\n", b"0,1,2\n", b"0,1\r\r\n", b"0,__import__\n",
                                  b"0,\xff\n", b"0," + b"1" * 8192 + b"\n"])
def test_serial_rejects_invalid_lines(line):
    with pytest.raises(ValueError):
        si.parse_serial_line(line, 1)


def test_catalog_distinguishes_sdk_presence_and_implementation(monkeypatch):
    monkeypatch.setattr(si, "find_spec", lambda name: object() if name in {"picosdk", "sounddevice"} else None)
    rows = {row["name"]: row for row in si.capabilities()}
    assert rows["sound"]["available"] and rows["sound"]["implemented"]
    assert rows["picoscope"]["available"] and not rows["picoscope"]["implemented"]
    assert rows["ni-daqmx"]["implemented"] and not rows["ni-daqmx"]["available"]
    assert not any(row["tested_on_real_hardware"] for row in rows.values())
    for name, package in [("picoscope", "picosdk"), ("mcc", "mcculw"),
                          ("labjack", "labjack-ljm"), ("scpi", "PyVISA")]:
        with pytest.raises(si.SignalInputError, match=package):
            si.open_source(name)
    with pytest.raises(TypeError, match="device"):
        si.open_source("sound", rate_hz=8000, channel_count=1)
    with pytest.raises(ValueError, match="Choose from"):
        si.open_source("missing")


def test_cli_catalog_and_simulated_json(tmp_path, capsys):
    assert main(["catalog"]) == 0
    catalog = json.loads(capsys.readouterr().out)
    assert catalog[0]["name"] == "simulated"
    cards = {card["name"]: card for card in catalog}
    for name, limit in {"serial": "whole row", "modbus": "timeout changes", "ni-daqmx": "host estimates",
                        "sound": "AC-coupled", "contec": "close can raise"}.items():
        assert cards[name]["validation"] == "Not yet tried on real hardware / 実機では未確認"
        assert limit in cards[name]["limits"]
    config = tmp_path / "simulation.json"
    config.write_text('{"rate_hz":8,"block_samples":4,"voltage_scale":{"kind":"shunt","ohms":2}}',
                      encoding="utf-8")
    assert main(["channels", "simulated", "--config", str(config)]) == 0
    assert json.loads(capsys.readouterr().out)[0]["unit"] == "A"
    assert main(["read", "simulated", "--config", str(config)]) == 0
    block = json.loads(capsys.readouterr().out)
    assert block["raw"][3][0] == -1 and block["values"][3][0] == -0.5
    assert block["start_time"] == 0 and block["dropped_samples"] == 0
