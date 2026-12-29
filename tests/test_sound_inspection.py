"""Independent WAV headers and analytic signals. / 独立な WAV ヘッダーと解析信号で照合する。"""

import json
import math
import struct
import wave

import numpy as np
import pytest

import dsp
import fullseye as fs
import opassist


def _chunk(kind, payload):
    return struct.pack("<4sI", kind, len(payload)) + payload + b"\0" * (len(payload) % 2)


def _riff(*chunks):
    body = b"WAVE" + b"".join(chunks)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def _fmt(bits=16, tag=1, channels=2, rate=8000, align=None, byte_rate=None):
    align = channels * (bits // 8) if align is None else align
    return struct.pack("<HHIIHH", tag, channels, rate, rate * align if byte_rate is None else byte_rate, align, bits)


def _extensible(bits, subtype, valid, mask=3):
    guid = struct.pack("<IHH8s", subtype, 0, 0x10, b"\x80\x00\x00\xaa\x00\x38\x9b\x71")
    return _fmt(bits, tag=0xFFFE) + struct.pack("<HHI", 22, valid, mask) + guid


@pytest.mark.parametrize("bits", [8, 16, 24, 32])
def test_signed_pcm_and_clipped_endpoints(bits):
    limit = 2 ** (bits - 1)
    words = (-limit, limit - 1, -3, 2, 0, -1)
    if bits == 8:
        raw = bytes(v + limit for v in words)
    else:
        raw = b"".join(v.to_bytes(bits // 8, "little", signed=True) for v in words)
    audio = fs.read_wav_channels(_riff(_chunk(b"fmt ", _fmt(bits)), _chunk(b"JUNK", b"x"), _chunk(b"data", raw)))
    assert audio["encoding"] == f"PCM_{bits}"
    assert audio["rate"] == 8000
    assert audio["time_origin"] == 0.0
    assert audio["channel_count"] == 2
    np.testing.assert_array_equal(audio["channel_1"], np.array([-1, -3 / limit, 0]))
    np.testing.assert_array_equal(audio["channel_2"], np.array([1 - 1 / limit, 2 / limit, -1 / limit]))


@pytest.mark.parametrize("extensible", [False, True])
def test_float32_signed_and_beyond_full_scale(extensible):
    fmt = _extensible(32, 3, 32) if extensible else _fmt(32, tag=3) + b"\0\0"
    data = struct.pack("<ffff", -1.75, 2.5, 0.125, -0.375)
    value = fs.read_wav_channels(_riff(_chunk(b"fmt ", fmt), _chunk(b"data", data)))
    assert value["encoding"] == "FLOAT"
    assert value["channel_mask"] == (3 if extensible else 0)
    np.testing.assert_array_equal(value["channel_1"], [-1.75, 0.125])
    np.testing.assert_array_equal(value["channel_2"], [2.5, -0.375])


def test_extensible_valid_bits():
    fmt = _extensible(32, 1, 24)
    data = struct.pack("<iiii", -(1 << 31), (1 << 31) - 256, -256, 512)
    value = fs.read_wav_channels(_riff(_chunk(b"fmt ", fmt), _chunk(b"data", data)))
    assert value["valid_bits"] == 24
    np.testing.assert_array_equal(value["channel_1"], [-1, -1 / (1 << 23)])
    np.testing.assert_array_equal(value["channel_2"], [1 - 1 / (1 << 23), 2 / (1 << 23)])
    with pytest.raises(ValueError, match="padding bits"):
        fs.read_wav_channels(_riff(_chunk(b"fmt ", fmt), _chunk(b"data", data[:-4] + struct.pack("<i", 513))))


def test_wave_writer_stereo_cancellation_and_legacy(tmp_path):
    p = tmp_path / "opposed.wav"
    words = np.array([-16000, 0, 32000, 17])
    with wave.open(str(p), "wb") as stream:
        stream.setparams((2, 2, 16000, 0, "NONE", ""))
        stream.writeframes(np.column_stack((words, -words)).astype("<i2").tobytes())
    audio = fs.ledger.read_wav_channels(p)
    np.testing.assert_array_equal(fs.ledger.table_field_signal(audio, "channel_1"), words / 32768)
    np.testing.assert_array_equal(audio["channel_2"], -words / 32768)
    for read in [fs.read_wav, fs.read_audio]:
        mono, rate = read(p)
        np.testing.assert_array_equal(mono, [0., 0., 0., 0.])
        assert rate == 16000


def test_wave_writer_last_odd_sample(tmp_path):
    p = tmp_path / "odd.wav"
    with wave.open(str(p), "wb") as stream:
        stream.setparams((1, 1, 8000, 0, "NONE", ""))
        stream.writeframes(bytes([0, 128, 255]))
    np.testing.assert_array_equal(fs.read_wav_channels(p)["channel_1"], [-1, 0, 127 / 128])


@pytest.mark.parametrize(("fmt", "match"), [
    (_fmt(channels=0), "zero channel"),
    (_fmt(rate=0), "zero channel"),
    (_fmt(align=2), "block size"),
    (_fmt(byte_rate=1), "byte rate"),
    (_fmt() + b"\x01\x00", "extension size"),
    (_extensible(16, 1, 16, mask=1), "mask"),
    (_extensible(16, 1, 17), "valid bits"),
    (_extensible(16, 1, 16)[:-1] + b"\1", "GUID"),
])
def test_invalid_format(fmt, match):
    with pytest.raises(ValueError, match=match):
        fs.read_wav_channels(_riff(_chunk(b"fmt ", fmt), _chunk(b"data", b"\0" * 4)))


def test_invalid_envelopes_and_samples():
    fmt = _chunk(b"fmt ", _fmt())
    data = _chunk(b"data", b"\0" * 4)
    cases = [
        (b"not a recording", "RIFF/WAVE"),
        (_riff(fmt, data)[:-1], "RIFF size"),
        (_riff(fmt, data) + b"\0", "RIFF size"),
        (_riff(fmt, data[:-1]), "truncated chunk"),
        (_riff(fmt, data, b"xx"), "truncated chunk"),
        (_riff(fmt, data, data), "repeated"),
        (_riff(data, fmt), "out-of-order"),
        (_riff(fmt, _chunk(b"data", b"\0" * 3)), "inside a sample block"),
        (_riff(fmt, _chunk(b"fact", struct.pack("<I", 2)), data), "frame counts"),
        (_riff(_chunk(b"fmt ", _fmt(32, 3)), _chunk(b"data", struct.pack("<ff", 0, float("nan")))), "non-finite"),
    ]
    for payload, match in cases:
        with pytest.raises(ValueError, match=match):
            fs.read_wav_channels(payload)


def test_reader_limits(tmp_path, monkeypatch):
    path = tmp_path / "oversize.wav"
    with path.open("wb") as stream:
        stream.truncate(dsp.MAX_WAV_BYTES + 1)
    with pytest.raises(ValueError, match="16 MiB"):
        fs.read_wav_channels(path)
    monkeypatch.setattr(dsp, "MAX_WAV_SAMPLES", 1)
    with pytest.raises(ValueError, match="decoded sample limit"):
        fs.read_wav_channels(_riff(_chunk(b"fmt ", _fmt()), _chunk(b"data", b"\0" * 4)))


def test_optional_soundfile_double():
    pytest.importorskip("soundfile")
    data = struct.pack("<dddd", -1.125, 1.25, 0.375, -0.5)
    audio = fs.read_wav_channels(_riff(_chunk(b"fmt ", _fmt(64, 3)), _chunk(b"data", data)))
    assert audio["encoding"] == "DOUBLE"
    np.testing.assert_array_equal(audio["channel_1"], [-1.125, 0.375])
    np.testing.assert_array_equal(audio["channel_2"], [1.25, -0.5])


def _audio(x, rate, **columns):
    return {"kind": "wav_channels", "unit": "FS", "channel_1": x, "channel_count": 1 + len(columns),
            "time_origin": 0.0, "rate": rate, **columns}


@pytest.mark.parametrize("win", [64, 126, 256])
def test_peak_scaling_dc_nyquist_and_time_centre(win):
    rate, hop, k = 8000, 7, 5
    n = np.arange(win + hop)
    x = -0.12 + 0.37 * np.sin(2 * np.pi * k * n / win + 0.2) - 0.23 * (-1.0) ** n
    audio = _audio(np.zeros_like(x), rate, channel_2=x)
    audio["time_origin"] = 0.25
    result = fs.spectrogram_calibrated(audio, channel=2, win=win, hop=hop, db_ref=0.5, db_floor=-80)
    assert result["unit"] == "FS"
    assert result["db_ref"] == 0.5
    assert result["freqs"][k] == pytest.approx(k * rate / win)
    np.testing.assert_allclose(result["times"], 0.25 + (np.array([0, hop]) + (win - 1) / 2) / rate, rtol=0, atol=1e-15)
    np.testing.assert_allclose(result["magnitude"][[0, k, -1]], [[0.12] * 2, [0.37] * 2, [0.23] * 2],
                               rtol=0, atol=1e-14)
    np.testing.assert_allclose(result["db"][k], [20 * math.log10(0.37 / 0.5)] * 2, rtol=0, atol=1e-12)
    np.testing.assert_array_equal(result["db"][k + 3], [-80, -80])


def test_chirp_and_parseval():
    rate, win, hop = 4096, 256, 128
    t = np.arange(rate) / rate
    x = 0.65 * np.sin(2 * np.pi * (200 * t + 300 * t**2))
    result = fs.spectrogram_calibrated(_audio(x, rate), win=win, hop=hop)
    peak = result["freqs"][result["magnitude"].argmax(axis=0)]
    np.testing.assert_allclose(peak, 200 + 600 * result["times"], rtol=0, atol=rate / win / 2)
    w = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(win) / win)
    frames = np.stack([x[k:k + win] for k in range(0, x.size - win + 1, hop)])
    powers = result["magnitude"]**2
    recovered = (powers[0] + powers[-1] + powers[1:-1].sum(axis=0) / 2) * (w.sum() / win)**2
    np.testing.assert_allclose(recovered, np.mean((frames * w)**2, axis=1), rtol=0, atol=1e-15)


def test_between_bins_the_peak_underreads():
    win = 256
    n = np.arange(win)
    x = 0.4 * np.sin(2 * np.pi * 40.5 * n / win)
    result = fs.spectrogram_calibrated(_audio(x, 8000))
    k = result["magnitude"][:, 0].argmax()
    assert k in (40, 41)
    assert 0.33 < result["magnitude"][k, 0] < 0.35


@pytest.mark.parametrize("options", [{"win": 65}, {"win": 258}, {"hop": 257}, {"channel": 2}, {"db_ref": -1},
                                     {"db_floor": 0}, {"db_ref": float("inf")}])
def test_spectrogram_rejects_invalid_input(options):
    with pytest.raises(ValueError):
        fs.spectrogram_calibrated(_audio(np.zeros(256), 8000), **options)


def test_spectrogram_cell_limit(monkeypatch):
    monkeypatch.setattr(dsp, "MAX_SPECTROGRAM_CELLS", 128)
    with pytest.raises(ValueError, match="cell limit"):
        fs.spectrogram_calibrated(_audio(np.zeros(256), 8000))


def test_offscreen_existing_graph_and_picture(monkeypatch):
    import fullseye_view
    import fullseye_view_kinds as view

    monkeypatch.setenv("FULLSEYE_SHOW", "off")
    recording = opassist.sample_input("read_wav_channels")[0][0]
    audio = fs.read_wav_channels(recording)
    graph = fullseye_view.pack(audio, data_kind="table")
    assert graph["kind"] == "graph"
    body = json.loads(graph["arrays"][0].tobytes())
    assert body["xlabel"] == "Time [s]"
    assert body["ylabel"] == "Amplitude [FS]"
    left, right = body["series"]
    assert [left["name"], right["name"]] == ["Channel 1", "Channel 2"]
    np.testing.assert_array_equal(graph["arrays"][right["y"]][:4], [-0.25, 0.0, 0.25, 0.0])
    np.testing.assert_allclose(graph["arrays"][left["x"]][:4], np.arange(4) / 8000, rtol=1e-7, atol=0)
    result = fs.spectrogram_calibrated(audio, db_ref=1.0)
    figure = view._spectrogram_picture(result)
    ax, colorbar = figure.axes
    assert ax.get_xlabel() == "Frame centre time [s]"
    assert ax.get_ylabel() == "Frequency [Hz]"
    assert colorbar.get_ylabel() == "Peak amplitude [dB re 1 FS]"
    assert ax.images[0].get_clim() == (-120, 0)
    assert fullseye_view.pack(result, data_kind="table")["kind"] == "picture"
    assert fs.show(result)["picture"] == [800, 450]


def test_mcp_sample_local_path_and_search(tmp_path, monkeypatch):
    import fullseye_view
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.server import ArgError, call_tool

    catalog = Catalog.load()
    root = tmp_path / "open"
    root.mkdir()
    store = HandleStore(roots=[str(root)], thumb_dir=str(root))
    (root / "local.wav").write_bytes(opassist.sample_input("read_wav_channels")[0][0].tobytes())
    for query, name in [("open stereo WAV recording", "read_wav_channels"),
                        ("how loud each frequency is over time in WAV", "spectrogram_calibrated")]:
        result = fs.search_ops(query, k=8, lang="en")
        assert name in {row["name"] for row in result["ops"]}
        result = call_tool("fullseye_find_ops", {"query": query, "limit": 8, "executable_only": True}, catalog, store)
        assert name in {row["name"] for row in result["structuredContent"]["ops"]}, result
    shown = []

    def capture(header, arrays):
        shown.append(header["item"]["kind"])
        return {"shown": True}

    monkeypatch.setattr(fullseye_view, "why_not", lambda: None)
    monkeypatch.setattr(fullseye_view, "request", capture)
    for path in ["sample:stereo.wav", "local.wav"]:
        loaded = call_tool("fullseye_load_image", {"path": path}, catalog, store)
        handle = loaded["structuredContent"]["handle"]
        answer = call_tool("fullseye_pipeline", {"handle": handle, "vision": "none",
                           "stages": [{"op": "read_wav_channels"}, {"op": "spectrogram_calibrated"}]}, catalog, store)
        assert not answer["isError"], answer
        stages = answer["structuredContent"]["stages"]
        result = store.get(stages[-1]["value_handle"])[1]
        np.testing.assert_allclose(result["magnitude"][64], [0.25] * 3, rtol=0, atol=1e-15)
        for stage in stages:
            result = call_tool("fullseye_show", {"handle": stage["value_handle"]}, catalog, store)
            assert not result["isError"], result
    assert shown == ["graph", "picture", "graph", "picture"]
    with pytest.raises(ArgError, match="Cannot open WAV"):
        call_tool("fullseye_load_image", {"path": "../outside.wav"}, catalog, store)
