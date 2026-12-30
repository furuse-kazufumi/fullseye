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


def _chunk(kind, payload, size=None):
    return struct.pack("<4sI", kind, len(payload) if size is None else size) + payload + b"\0" * (len(payload) % 2)


def _riff(*chunks):
    body = b"WAVE" + b"".join(chunks)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def _fmt(bits=16, tag=1, channels=2, rate=8000, align=None, byte_rate=None):
    align = channels * (bits // 8) if align is None else align
    return struct.pack("<HHIIHH", tag, channels, rate, rate * align if byte_rate is None else byte_rate, align, bits)


def _extensible(bits, subtype, valid, mask=3):
    guid = struct.pack("<IHH8s", subtype, 0, 0x10, b"\x80\x00\x00\xaa\x00\x38\x9b\x71")
    return _fmt(bits, tag=0xFFFE) + struct.pack("<HHI", 22, valid, mask) + guid


def _rf64(fmt, payload, frames, data_size=None):
    info = _chunk(b"fmt ", fmt) + _chunk(b"JUNK", b"abc", 0xFFFFFFFF)
    data = _chunk(b"data", payload, 0xFFFFFFFF)
    riff_size = 4 + 48 + len(info) + len(data)
    ds64 = struct.pack("<QQQI4sQ", riff_size, len(payload) if data_size is None else data_size,
                       frames, 1, b"JUNK", 3)
    return b"RF64" + b"\xff" * 4 + b"WAVE" + _chunk(b"ds64", ds64) + info + data


def _wave64(fmt, payload, *, final_pad=True):
    tail = bytes.fromhex("f3acd3118cd100c04f8edb8a")

    def chunk(kind, value):
        return kind + tail + struct.pack("<Q", 24 + len(value)) + value + b"\0" * (-len(value) % 8)

    body = b"wave" + tail + chunk(b"fmt ", fmt) + chunk(b"junk", b"x") + chunk(b"data", payload)
    if not final_pad and len(payload) % 8:
        body = body[:-(-len(payload) % 8)]
    return b"riff" + bytes.fromhex("2e91cf11a5d628db04c10000") + struct.pack("<Q", 24 + len(body)) + body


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


def test_riff_cut_short_and_unknown_sample_or_pad():
    fmt = _chunk(b"fmt ", _fmt())
    pcm = struct.pack("<8h", -1, 3, 12, -13, -32768, 16384, 4, -5)
    audio = fs.read_wav_channels(_riff(fmt, _chunk(b"data", pcm))[:-4])
    np.testing.assert_array_equal(audio["channel_1"], np.array([-1, 12, -32768]) / 32768)
    assert audio["notice"] == "WAV cut short: 3 of 4 frames."
    mono = _chunk(b"fmt ", _fmt(bits=8, channels=1))
    padded = b"\x80\xc0\x40"
    with pytest.raises(ValueError, match="sample or pad"):
        fs.read_wav_channels(_riff(mono, _chunk(b"data", padded, size=0)))
    fact = _chunk(b"fact", struct.pack("<I", 3))
    audio = fs.read_wav_channels(_riff(mono, fact, _chunk(b"data", padded, size=0)))
    np.testing.assert_array_equal(audio["channel_1"], [0.0, 0.5, -0.5])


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
        (_riff(fmt, data)[:-1], "partial frame"),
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
    fmt = _chunk(b"fmt ", _fmt(64, tag=3, rate=8192))
    payload_size = dsp.MAX_WAV_BYTES + 16
    header = struct.pack("<4sI4s", b"RIFF", 4 + len(fmt) + 8 + payload_size, b"WAVE")
    header += fmt + struct.pack("<4sI", b"data", payload_size)
    with path.open("wb") as stream:
        stream.write(header)
        stream.seek(len(header) + payload_size - 32)
        stream.write(struct.pack("<4d", -2.5, 1.25, -0.25, 0.125))
    frames = payload_size // 16
    with pytest.raises(ValueError, match=r"128\.000122 s.*16 MiB.*128 s.*duration=1\.0"):
        fs.read_wav_channels(path)

    reads = []

    class RecordedReads:
        def __init__(self, *args, **kw):
            self.stream = open(*args, **kw)

        def __enter__(self):
            return self

        def __exit__(self, *exc_info):
            self.stream.close()

        def __getattr__(self, name):
            return getattr(self.stream, name)

        def read(self, length):
            reads.append((self.stream.tell(), length))
            return self.stream.read(length)

    monkeypatch.setattr(dsp, "open", RecordedReads, raising=False)
    origin = (frames - 2) / 8192
    audio = fs.read_wav_channels(path, start=origin, duration=3 / 8192)
    assert audio["time_origin"] == origin
    assert audio["recording_duration"] == frames / 8192
    assert [(offset, length) for offset, length in reads if offset >= len(header)] == [(len(header) + payload_size - 32, 32)]
    np.testing.assert_array_equal(audio["channel_1"], [-2.5, -0.25])
    np.testing.assert_array_equal(audio["channel_2"], [1.25, 0.125])
    monkeypatch.setattr(dsp, "MAX_WAV_SAMPLES", 1)
    with pytest.raises(ValueError, match="decoded sample limit"):
        fs.read_wav_channels(_riff(_chunk(b"fmt ", _fmt()), _chunk(b"data", b"\0" * 4)))


def test_float64_signed():
    data = struct.pack("<dddd", -1.125, 1.25, 0.375, -0.5)
    audio = fs.read_wav_channels(_riff(_chunk(b"fmt ", _fmt(64, 3)), _chunk(b"data", data)))
    assert audio["encoding"] == "DOUBLE"
    np.testing.assert_array_equal(audio["channel_1"], [-1.125, 0.375])
    np.testing.assert_array_equal(audio["channel_2"], [1.25, -0.5])


@pytest.mark.parametrize("options", [{"start": -1}, {"start": 1}, {"start": float("nan")},
                                     {"duration": -1}, {"duration": float("inf")}, {"duration": 10**400}])
def test_invalid_excerpt(options):
    raw = _riff(_chunk(b"fmt ", _fmt()), _chunk(b"data", b"\0" * 4))
    with pytest.raises(ValueError, match=next(iter(options))):
        fs.read_wav_channels(raw, **options)


def test_excerpt_rounds_to_frames_in_strided_buffer():
    raw = _riff(_chunk(b"fmt ", _fmt(rate=8192)), _chunk(b"data", struct.pack("<8h", -1, 2, -3, 4, -5, 6, -7, 8)))
    buffer = np.zeros(2 * len(raw), dtype=np.uint8)
    buffer[::2] = np.frombuffer(raw, dtype=np.uint8)
    audio = fs.read_wav_channels(buffer[::2], start=1.75 / 8192, duration=2.5 / 8192)
    assert audio["time_origin"] == 1 / 8192
    assert audio["recording_duration"] == 4 / 8192
    assert audio["size_from_file"] is False
    np.testing.assert_array_equal(audio["channel_1"], [-3 / 32768, -5 / 32768])
    np.testing.assert_array_equal(audio["channel_2"], [4 / 32768, 6 / 32768])
    empty = fs.read_wav_channels(raw, start=4 / 8192)
    assert empty["time_origin"] == 4 / 8192
    assert empty["channel_1"].size == 0


def test_excerpt_preserves_a_frame_timestamp_through_float_rounding():
    rate = 44100
    raw = _riff(_chunk(b"fmt ", _fmt(channels=1, rate=rate)), _chunk(b"data", struct.pack("<16h", *range(16))))
    boundary = 15 / rate
    at_frame = fs.read_wav_channels(raw, start=boundary)
    before_frame = fs.read_wav_channels(raw, start=math.nextafter(boundary, 0.0))
    assert at_frame["time_origin"] == boundary
    np.testing.assert_array_equal(at_frame["channel_1"], [15 / 32768])
    np.testing.assert_array_equal(before_frame["channel_1"], [14 / 32768, 15 / 32768])


@pytest.mark.parametrize("declared", [0, 0xFFFFFFFF, 0x7FFFFFFF, 1000])
def test_unusable_riff_size_requires_a_terminal_whole_frame_payload(declared):
    fmt = _chunk(b"fmt ", _fmt())
    pcm = struct.pack("<6h", -32768, 32767, -11, 42, 15, -40)
    chunk = _chunk(b"data", pcm, declared)
    raw = _riff(fmt, chunk)
    for riff_size in (len(raw) - 8, declared, len(_riff(fmt, _chunk(b"data", b""))) - 8):
        audio = fs.read_wav_channels(raw[:4] + struct.pack("<I", riff_size) + raw[8:])
        assert audio["size_from_file"] is True
        assert "inferred" in audio["notice"]
        assert audio["recording_duration"] == 3 / 8000
        np.testing.assert_array_equal(audio["channel_1"], [-1, -11 / 32768, 15 / 32768])
        np.testing.assert_array_equal(audio["channel_2"], [32767 / 32768, 42 / 32768, -40 / 32768])
    with pytest.raises(ValueError, match="following chunks"):
        fs.read_wav_channels(_riff(fmt, chunk, _chunk(b"LIST", b"INFO"), _chunk(b"ABCD", b"abc")))
    with pytest.raises(ValueError, match="partial frame"):
        fs.read_wav_channels(_riff(fmt, _chunk(b"data", pcm + b"\1\2", declared)))


def test_declared_riff_data_preserves_following_metadata():
    pcm = struct.pack("<4h", -32768, 32767, 0, -1)
    raw = _riff(_chunk(b"fmt ", _fmt()), _chunk(b"data", pcm), _chunk(b"LIST", b"INFO"))
    audio = fs.read_wav_channels(raw)
    assert audio["size_from_file"] is False
    np.testing.assert_array_equal(audio["channel_1"], [-1, 0])
    np.testing.assert_array_equal(audio["channel_2"], [32767 / 32768, -1 / 32768])


@pytest.mark.parametrize("container", ["RF64", "Wave64"])
def test_large_file_containers(container, tmp_path, monkeypatch):
    fmt = _fmt(24, channels=1, rate=4096)
    pcm = bytes.fromhex("000080 ffff7f 010000")
    raw = _rf64(fmt, pcm, 3) if container == "RF64" else _wave64(fmt, pcm)
    path = tmp_path / "extended.wav"
    path.write_bytes(raw)
    for source in (raw, path):
        audio = fs.read_wav_channels(source, start=1 / 4096, duration=1 / 4096)
        assert audio["time_origin"] == 1 / 4096
        assert audio["recording_duration"] == 3 / 4096
        assert audio["size_from_file"] is False
        np.testing.assert_array_equal(audio["channel_1"], [1 - 2**-23])
    monkeypatch.setattr(dsp, "MAX_WAV_SAMPLES", 2)
    with pytest.raises(ValueError, match=rf"{container}.*decoded sample limit.*Convert to a shorter RIFF/WAVE PCM"):
        fs.read_wav_channels(path)
    with pytest.raises(ValueError, match=container):
        fs.read_wav_channels(raw[:-1])
    if container == "RF64":
        with pytest.raises(ValueError, match="ds64"):
            fs.read_wav_channels(_rf64(fmt, pcm, 5))
        with pytest.raises(ValueError, match="truncated chunk"):
            fs.read_wav_channels(_rf64(fmt, pcm, 3, data_size=200))
    else:
        audio = fs.read_wav_channels(_wave64(fmt, pcm, final_pad=False), duration=2 / 4096)
        np.testing.assert_array_equal(audio["channel_1"], [-1, 1 - 2**-23])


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
    loss = 20 * math.log10(result["magnitude"][k, 0] / 0.4)
    assert loss == pytest.approx(-1.4, abs=0.03)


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


def test_linear_spectrogram_marks_amplitudes_over_the_colour_range():
    import fullseye_view_colours
    import fullseye_view_kinds as view

    win = 256
    tone = np.tile([1., 0., -1., 0.], win // 4)
    spec = fs.spectrogram_calibrated(_audio(np.r_[tone, 1.5 * tone], 8192), win=win, hop=win)
    np.testing.assert_array_equal(spec["magnitude"][win // 4], [1., 1.5])
    ax, colorbar = view._spectrogram_picture(spec).axes
    image = ax.images[0]
    assert image.get_clim() == (0, 1)
    assert colorbar.get_ylabel() == "Peak amplitude [FS] (range 0–1)"
    top, over = image.to_rgba(spec["magnitude"][win // 4])
    assert tuple(over[:3]) == fullseye_view_colours.outside("viridis")["over"]
    assert not np.array_equal(top, over)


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
        channel = next(field for field in stages[0]["field_handles"] if field["key"] == "channel_2")
        assert channel["sort"] == "signal"
        np.testing.assert_array_equal(store.get(channel["handle"])[1][:4], [-0.25, 0.0, 0.25, 0.0])
        for stage in stages:
            result = call_tool("fullseye_show", {"handle": stage["value_handle"]}, catalog, store)
            assert not result["isError"], result
    assert shown == ["graph", "picture", "graph", "picture"]
    with pytest.raises(ArgError, match="Cannot open WAV"):
        call_tool("fullseye_load_image", {"path": "../outside.wav"}, catalog, store)


def test_mcp_wav_refusals_are_argument_errors(tmp_path):
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.server import dispatch

    catalog = Catalog.load()
    store = HandleStore(roots=[str(tmp_path)], thumb_dir=str(tmp_path))

    def rpc(name, **arguments):
        return dispatch({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                         "params": {"name": name, "arguments": arguments}}, catalog, store)

    with (tmp_path / "big.wav").open("wb") as stream:
        stream.truncate(dsp.MAX_WAV_BYTES + 1)
    error = rpc("fullseye_load_image", path="big.wav")["error"]
    assert error["code"] == -32602 and "16 MiB" in error["message"]

    fmt = _fmt(channels=1)
    pcm = struct.pack("<2h", -16384, 8192)
    for name, raw in [("format.rf64", _rf64(fmt, pcm, 2)), ("format.w64", _wave64(fmt, pcm))]:
        (tmp_path / name).write_bytes(raw)
        handle = rpc("fullseye_load_image", path=name)["result"]["structuredContent"]["handle"]
        reply = rpc("fullseye_pipeline", handle=handle, vision="none", stages=[{"op": "read_wav_channels"}])
        stage = reply["result"]["structuredContent"]["stages"][0]
        np.testing.assert_array_equal(store.get(stage["value_handle"])[1]["channel_1"], [-0.5, 0.25])

    (tmp_path / "bad.wav").write_bytes(_riff(_chunk(b"fmt ", _fmt()), _chunk(b"data", b"\0" * 3)))
    handle = rpc("fullseye_load_image", path="bad.wav")["result"]["structuredContent"]["handle"]
    for name, args in [("fullseye_apply", {"op": "read_wav_channels"}),
                       ("fullseye_pipeline", {"stages": [{"op": "read_wav_channels"}]})]:
        error = rpc(name, handle=handle, **args)["error"]
        assert error["code"] == -32602 and "partial frame" in error["message"]
    handle = rpc("fullseye_load_image", path="sample:stereo.wav")["result"]["structuredContent"]["handle"]
    excerpt = rpc("fullseye_pipeline", handle=handle, vision="none",
                  stages=[{"op": "read_wav_channels", "params": {"start": 2 / 8000, "duration": 2 / 8000}}])
    stage = excerpt["result"]["structuredContent"]["stages"][0]
    audio = store.get(stage["value_handle"])[1]
    assert audio["time_origin"] == 2 / 8000
    assert stage["units"] == {"rate": "Hz", "time_origin": "s", "recording_duration": "s"}
    np.testing.assert_array_equal(audio["channel_1"], [-0.25, 0.0])
    imported = rpc("fullseye_import_json", envelope=fs.to_jsonable(stage["value"]["channel_2"], "signal"))
    signal = imported["result"]["structuredContent"]["handle"]
    np.testing.assert_array_equal(store.get(signal)[1], [0.25, 0.0])
    path = tmp_path / "cut.wav"
    path.write_bytes(_riff(_chunk(b"fmt ", _fmt()), _chunk(b"data", b"\0" * 16))[:-4])
    cut = rpc("fullseye_load_image", path="cut.wav")["result"]["structuredContent"]["handle"]
    reply = rpc("fullseye_pipeline", handle=cut, stages=[{"op": "read_wav_channels"}])["result"]
    assert reply["content"][0]["text"].startswith("WAV cut short: 3 of 4 frames.")
    error = rpc("fullseye_apply", op="read_wav_channels", handle=handle, params={"start": 1.0})["error"]
    assert error["code"] == -32602 and "beyond the recording duration" in error["message"]


def test_mcp_extracts_last_wav_channel_beyond_preview(tmp_path):
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.server import dispatch

    catalog = Catalog.load()
    store = HandleStore(roots=[str(tmp_path)], thumb_dir=str(tmp_path))

    def rpc(name, **arguments):
        reply = dispatch({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                          "params": {"name": name, "arguments": arguments}}, catalog, store)
        assert "result" in reply, reply
        return reply["result"]

    pcm = np.zeros((2048, 48), dtype="<i2")
    pcm[:, -2] = 12345
    pcm[:, -1] = np.arange(pcm.shape[0]) * 31 - 32768
    expected = pcm[:, -1] / 32768
    path = tmp_path / "many.wav"
    path.write_bytes(_riff(_chunk(b"fmt ", _fmt(channels=48)), _chunk(b"data", pcm.tobytes())))
    handle = rpc("fullseye_load_image", path=path.name)["structuredContent"]["handle"]
    card, = rpc("fullseye_op_cards", names=["table_field_signal"])["structuredContent"]["cards"]
    assert card["executable"] and "params.key" in card["mcp_usage"] and "value_handle" in card["mcp_usage"]
    pick = {"op": "table_field_signal", "params": {"key": "channel_48"}}
    reply = rpc("fullseye_pipeline", handle=handle, vision="none", stages=[{"op": "read_wav_channels"}, pick])
    assert not reply["isError"], reply
    wav, signal = reply["structuredContent"]["stages"]
    assert "channel_48" not in wav["value"]
    assert "channel_48" not in {field["key"] for field in wav["field_handles"]}
    assert signal["out_sort"] == "signal"
    np.testing.assert_array_equal(store.get(signal["handle"])[1], expected)
    reply = rpc("fullseye_pipeline", handle=wav["value_handle"], vision="none", stages=[pick])
    assert not reply["isError"], reply
    signal, = reply["structuredContent"]["stages"]
    np.testing.assert_array_equal(store.get(signal["handle"])[1], expected)
    missing = {"op": "table_field_signal", "params": {"key": "channel_49"}}
    reply = rpc("fullseye_pipeline", handle=wav["value_handle"], vision="none", stages=[missing])
    assert reply["isError"]
    stage, = reply["structuredContent"]["stages"]
    assert stage["error"]["type"] == "ValueError" and "channel_49" in stage["error"]["message"]


def test_mcp_sound_card_parameter_units():
    from fullseye.opsearch import op_cards

    expected = {
        "spectrum": {"rate": "Hz"},
        "stft": {"rate": "Hz", "win": "samples", "hop": "samples", "nfft": "samples"},
        "resample": {"rate": "Hz", "new_rate": "Hz"},
        "rms": {"frame": "samples", "hop": "samples"},
        "equivalent_level": {"rate": "Hz", "ref": "input sample units", "floor_db": "dB"},
        "signal_features": {"rate": "Hz"},
        "spectrogram": {"rate": "Hz", "win": "samples", "hop": "samples"},
        "spectrogram_calibrated": {"channel": "1-based index", "win": "samples", "hop": "samples",
                                   "db_ref": "FS", "db_floor": "dB"},
    }
    cards = op_cards(list(expected), budget_tokens=6000)["cards"]
    assert len(cards) == len(expected)
    assert {row["name"] for row in cards} == expected.keys()
    for card in cards:
        units = {row["name"]: row["unit"] for row in card["parameters"]}
        assert {name: units[name] for name in expected[card["name"]]} == expected[card["name"]]
