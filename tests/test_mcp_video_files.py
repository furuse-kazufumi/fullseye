# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Inside of the MCP server a video file holds the pictures itself / サーバーの中で動画として開くのは、絵そのものが入ったファイルだけ。

FFmpeg tells the format from the content, so that a list of other files opens them, whatever the name of the list is."""

import json
import os
import subprocess
import threading

import numpy as np
import pytest

import fullseye_view_kinds as kinds
import fullseye_view_video_source as src
from fullseye_view_video_work import Host
from test_mcp_checked_readers import looks  # noqa: F401 - fixture
from test_mcp_network_names import _ask, asked, cat, root, store, window  # noqa: F401 - fixtures

cv2 = pytest.importorskip("cv2")
FFMPEG = src.ffmpeg_program()
needs_ffmpeg = pytest.mark.skipif(FFMPEG is None, reason="needs the ffmpeg program")
CODECS = {".mp4": "mp4v", ".mov": "mp4v", ".avi": "MJPG", ".mkv": "mp4v", ".webm": "VP80"}
#: Written by ffmpeg: the words after the input / ffmpeg で作る種類
WORDS = {".m4v": ["-c:v", "mpeg4"], ".3gp": ["-c:v", "mpeg4"], ".mpg": ["-c:v", "mpeg1video"], ".mpeg": ["-c:v", "mpeg2video"],
         ".ts": ["-c:v", "mpeg2video"], ".mts": ["-c:v", "mpeg2video", "-mpegts_m2ts_mode", "1", "-f", "mpegts"],
         ".m2ts": ["-c:v", "mpeg2video", "-mpegts_m2ts_mode", "1", "-f", "mpegts"], ".wmv": ["-c:v", "wmv2"], ".flv": ["-c:v", "flv"],
         ".ogv": ["-c:v", "ffv1", "-f", "matroska"], ".mjpeg": ["-c:v", "mjpeg", "-pix_fmt", "yuvj420p"], ".mjpg": ["-c:v", "mjpeg", "-pix_fmt", "yuvj420p", "-f", "mjpeg"],
         ".fragments.mp4": ["-c:v", "mpeg4", "-movflags", "frag_keyframe+empty_moov"], ".faststart.mov": ["-c:v", "mpeg4", "-movflags", "+faststart"],
         ".live.webm": ["-c:v", "libvpx", "-f", "webm", "-live", "1"], ".h264.mp4": ["-c:v", "libx264"]}


def _make(path, ending, frames=6, more=()):
    if ending in CODECS:
        film = cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*CODECS[ending]), 25, (64, 48))
        if not film.isOpened():
            pytest.skip("this OpenCV writes no " + ending)
        for n in range(6):
            film.write(np.full((48, 64, 3), 30 * n, np.uint8))
        film.release()
    elif ending == ".gif":
        from PIL import Image
        first, *more = [Image.fromarray(np.full((48, 64), 30 * n, np.uint8)) for n in range(6)]
        first.save(path, save_all=True, append_images=more, duration=40)
    else:
        if FFMPEG is None:
            pytest.skip("needs the ffmpeg program")
        done = subprocess.run([FFMPEG, "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "testsrc=size=176x144:rate=25", "-frames:v", str(frames),
                               *WORDS[ending], *more, str(path)], capture_output=True, stdin=subprocess.DEVNULL)
        if done.returncode:
            pytest.skip("this ffmpeg writes no %s: %s" % (ending, done.stderr[-200:]))


def _frame(film, n):
    """The picture, or the words of the reader that cannot jump there / 絵か、そこへ飛べない読み手の言葉。"""
    try:
        return film.read(n)
    except ValueError as exc:
        assert n > 0, exc
        return str(exc)


def _long(path, ending):
    """A film with many packets, that can be decoded from every fifth frame / どこから切っても、すぐ次から絵になる動画。"""
    _make(path, ending, 60, ("-g", "5"))
    assert path.stat().st_size > 5000


def _same(source, path):
    plain = src.open_source(source)
    with kinds._checked_files(lambda name, endings: name):
        film = src.open_source(source)
        assert (film.count, film.size, film.exact) == (plain.count, plain.size, plain.exact)
        assert film.count > 1 or path.suffix in (".mpg", ".mpeg")  # ffmpeg tells no times for this one
        for n in (0, film.count - 1, min(1, film.count - 1)):
            assert np.array_equal(_frame(film, n), _frame(plain, n))
    film.close(), plain.close()


def _opens_as_for_a_person(cat, store, window, path):  # noqa: F811
    source = {"sort": "moving" if path.suffix == ".gif" else "video", "path": str(path)}
    for reader in ["opencv"] + ["ffmpeg"] * (FFMPEG is not None):
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("FULLSEYE_VIDEO_READER", reader)
            _same(source, path)
    _ok, answer = _ask(cat, store, "show", {"path": path.name})
    assert any(message.get("do") != "ready" and "video" in str(message)[:4000] for message in window), answer


def _lists(name):
    """Files that hold only the names of others / ほかのファイルの名前だけが入ったもの。"""
    hls = "#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\n%s\n#EXT-X-ENDLIST\n" % name
    dash = ('<MPD xmlns="urn:mpeg:dash:schema:mpd:2011" profiles="urn:mpeg:dash:profile:isoff-on-demand:2011" type="static" mediaPresentationDuration="PT1S">'
            '<Period><AdaptationSet mimeType="video/mp4"><Representation id="1" bandwidth="1"><BaseURL>%s</BaseURL></Representation></AdaptationSet></Period></MPD>' % name)
    sdp = "v=0\no=- 0 0 IN IP4 127.0.0.1\ns=x\nc=IN IP4 127.0.0.1\nt=0 0\nm=video 0 RTP/AVP 96\n"
    row = bytearray(b"<!--G" + b"." * 187 + b"G" + b"." * 187 + b" " * 4 + b"G" + b"." * 700 + b"-->" + dash.encode())
    row[196], row[388] = 71, 71
    tag = b"ID3\x04G\x00\x00\x00\x08\x00"
    behind = bytearray(tag + b"\x01" * 1024 + hls.encode() + b"\n" * 2048)
    behind[196], behind[388] = 71, 71
    zeros, packet, words = b"\x00" * 2048, b"G\x40\x11\x10" + b"\xff" * 184, b"G..1" + b"." * 184
    marked = {"%s and packets" % n: start + b"\n#" + b"." * 40 + packet * 40 + b"\n" + start for n, start in
              (("hls", hls.encode()), ("concat", b"ffconcat version 1.0\nfile '%s'" % name.encode()), ("index", b"# VobSub index file, v7"), ("other film", b"MLVI\x34\x00\x00\x00"),
               ("dash", dash.encode()))}
    padded = {"zeros and " + n: zeros + start for n, start in (("hls", hls.encode()), ("concat", b"ffconcat version 1.0\nfile '%s'\n" % name.encode()),
                                                              ("dash", dash.encode()), ("sdp", sdp.encode()), ("nothing", b""), ("one", b"\x01"))}
    return {**marked, **padded, "words in packets": b"." * 60 + words * 40, "marked dash": b"\xef\xbb\xbf<!--" + b"." * 60 + words * 40 + b"-->" + dash.encode(),
            "one mark": b"\xff" * 60 + packet + b"\xff" * 9000, "four marks": b"\xff" * 60 + packet * 4 + b"\xff" * 9000,
            "marks without packets": (b"\xff" * 60 + (b"G" + b"\x01" * 187) * 40), "concat": b"ffconcat version 1.0\nfile '%s'\n" % name.encode(), "hls": hls.encode(), "dash": b'<?xml version="1.0"?>' + dash.encode(),
            "imf": b'<?xml version="1.0"?><CompositionPlaylist xmlns="http://www.smpte-ra.org/schemas/2067-3/2016"/>', "sdp": sdp.encode(),
            "sdp behind a mark": b"\xff\xd8\xff\n" + sdp.encode(), "dash in packets": bytes(row), "hls behind a tag": bytes(behind),
            "index": b"# VobSub index file, v7 (do not modify this line!)\n", "script": b'AviSource("%s")\n' % name.encode(), "address": b"[InternetShortcut]\nURL=x\n",
            "boxes": b"zzzzfree" + hls.encode(), "words": b"no film", "one letter": b"G"}


LISTS = sorted(_lists("x"))


@pytest.fixture
def far(root):  # noqa: F811
    """A real film outside of the open folder / 開けたフォルダの外の本物の動画。"""
    _make(root.parent / "outside" / "far.mp4", ".mp4")
    return root.parent / "outside" / "far.mp4"


@pytest.fixture
def opened(monkeypatch):
    """Every file that is handed to OpenCV or to ffmpeg / OpenCV と ffmpeg に渡ったファイル。"""
    seen, real, start = [], cv2.VideoCapture, subprocess.Popen

    def capture(*args):
        seen.append(args[0])
        return real(*args)

    def run(words, *args, **kwargs):
        if "-i" in words:
            seen.append(words[words.index("-i") + 1])
        return start(words, *args, **kwargs)
    monkeypatch.setattr(cv2, "VideoCapture", capture)
    monkeypatch.setattr(subprocess, "Popen", run)
    return seen


@pytest.mark.parametrize("ending", [".mp4", ".avi", ".ts"])
@pytest.mark.parametrize("form", LISTS)
def test_a_list_of_files_is_no_video_in_the_server(cat, store, root, window, asked, looks, far, opened, form, ending):  # noqa: F811
    (root / ("a" + ending)).write_bytes(_lists(far.as_posix())[form])
    looks.clear()
    ok, answer = _ask(cat, store, "show", {"path": "a" + ending})
    assert opened == [] and looks == [] and asked == []
    assert not ok and all(m.get("do") == "ready" for m in window) and "is no video file that is read here" in answer, answer
    assert str(root.parent) not in answer and far.as_posix() not in answer


@pytest.mark.parametrize("reader", ["packets", "opencv", pytest.param("ffmpeg", marks=needs_ffmpeg)])
@pytest.mark.parametrize("form", LISTS)
def test_no_reader_opens_a_list_behind_the_check(root, far, opened, form, reader):  # noqa: F811
    path = root / "a.mkv"
    path.write_bytes(_lists(far.as_posix())[form])
    call = {"packets": src.packet_index, "opencv": src.CvReader, "ffmpeg": src.FfmpegReader}[reader]
    with kinds._checked_files(lambda name, endings: name), pytest.raises(ValueError, match="is no video file that is read here"):
        call(str(path))
    assert opened == []


@pytest.mark.parametrize("reader", ["opencv", pytest.param("ffmpeg", marks=needs_ffmpeg)])
def test_a_person_opens_a_list_as_before(root, far, reader):  # noqa: F811
    os.replace(far, root / "far.mp4")
    (root / "a.mkv").write_text("ffconcat version 1.0\nfile far.mp4\n", "utf-8")
    film = {"opencv": src.CvReader, "ffmpeg": src.FfmpegReader}[reader](str(root / "a.mkv"))
    assert film.read(0).shape == (48, 64, 3)
    film.close()


CUTS = {"ts": (".ts", 1000), "ts, one byte": (".ts", 1), "ts, almost a packet": (".ts", 187), "m2ts": (".m2ts", 1000), "m2ts, in the time": (".m2ts", 194), "204": (".ts", 700)}


@pytest.mark.parametrize("cut", sorted(CUTS))
def test_a_recording_that_begins_inside_of_a_packet_opens(cat, store, root, window, cut):  # noqa: F811
    ending, first = CUTS[cut]
    whole, path = root / ("whole" + ending), root / ("a" + ending)
    _long(whole, ending)
    data = whole.read_bytes()
    if cut == "204":                                             # with 16 bytes for the correction of errors
        data = b"".join(data[i:i + 188] + b"\xff" * 16 for i in range(0, len(data), 188))
    path.write_bytes(data[first:])
    _opens_as_for_a_person(cat, store, window, path)


@pytest.mark.parametrize("ending, zeros", [(".mpg", 2), (".mpg", 2048), (".mpeg", 5000)])
def test_a_film_behind_zeros_opens(cat, store, root, window, ending, zeros):  # noqa: F811
    path = root / ("a" + ending)
    _long(path, ending)
    path.write_bytes(b"\x00" * zeros + path.read_bytes())
    _opens_as_for_a_person(cat, store, window, path)


@pytest.mark.parametrize("ending", [".mp4", ".mkv", ".mpg"])
def test_a_list_that_names_files_through_a_link_is_refused(cat, store, root, window, far, opened, ending):  # noqa: F811
    """A name in the folder whose folder leads out of it / 中の名前だが、途中のフォルダが外へ向いている。"""
    link, path = root / "link", root / ("a" + ending)
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(far.parent), str(link))
    else:
        os.symlink(far.parent, link)
    try:
        path.write_text("ffconcat version 1.0\nfile link/far.mp4\n", "utf-8")
        film = src.CvReader(str(path))                           # OpenCV follows it for a person: this is what the server must not do
        assert film.read(0).shape == (48, 64, 3)
        film.close()
        opened.clear()
        ok, answer = _ask(cat, store, "show", {"path": path.name})
        assert opened == [] and not ok and "is no video file that is read here" in answer, answer
        assert all(m.get("do") == "ready" for m in window)
    finally:
        (os.rmdir if os.name == "nt" else os.unlink)(link)


@pytest.mark.parametrize("reader", ["opencv", pytest.param("ffmpeg", marks=needs_ffmpeg)])
def test_the_process_of_the_windows_keeps_the_rule(root, far, opened, monkeypatch, reader):  # noqa: F811
    """The film is a list by the time when the other process opens it / 別プロセスが開く時に一覧へ変わっていても断る。"""
    monkeypatch.setenv("FULLSEYE_VIDEO_READER", reader)
    path = root / "a.mp4"
    _make(path, ".mp4")
    with kinds._checked_files(lambda name, endings: name):
        sent = json.loads(json.dumps(kinds.pack(str(path), "video")["meta"]["sequence"]))
    own = kinds.pack(str(path), "video")["meta"]["sequence"]
    assert sent.get("strict") is True and "strict" not in own
    host = Host()
    assert host.handle({"do": "open", "source": sent})[0]["size"] == [64, 48]
    os.replace(far, root / "far.mp4")
    list_file = b"ffconcat version 1.0\nfile far.mp4\n"
    path.write_bytes(list_file)
    opened.clear()
    with pytest.raises(ValueError, match="is no video file that is read here"):
        host.reader._open() if reader == "opencv" else host.reader.read(5)
    host.close()
    with pytest.raises(ValueError, match="is no video file that is read here"):
        Host().handle({"do": "open", "source": sent})
    assert opened == []
    person = Host()                                              # a person's own window opens the list as before
    assert person.handle({"do": "open", "source": own})[0]["size"] == [64, 48]
    person.close()


@pytest.mark.parametrize("ending", [*CODECS, *WORDS, ".gif"])
def test_a_real_video_opens_as_before(cat, store, root, window, ending):  # noqa: F811
    path = root / ("film" + ending)
    _make(path, ending)
    _opens_as_for_a_person(cat, store, window, path)


def test_a_name_with_a_number_pattern_is_no_row_of_files(root, opened):  # noqa: F811
    from PIL import Image
    for name in ("pic%03d.jpg", "pic001.jpg"):
        Image.new("RGB", (16, 16)).save(root / name)
    with kinds._checked_files(lambda name, endings: name), pytest.raises(ValueError, match="has a % in it"):
        src.CvReader(str(root / "pic%03d.jpg"))
    assert opened == []
    _make(root / "100%done.mp4", ".mp4")
    with kinds._checked_files(lambda name, endings: name):
        assert src.CvReader(str(root / "100%done.mp4")).count == 6


SOURCES = {"video": lambda f: {"sort": "video", "path": f + "far.mp4"}, "moving": lambda f: {"sort": "moving", "path": f + "p.png"},
           "npy": lambda f: {"sort": "npy", "path": f + "p.npy"}, "files": lambda f: {"sort": "files", "paths": [f + "p.png", f + "p.png"]}}
CALLS = {**{"open " + sort: lambda f, s=sort: src.open_source(SOURCES[s](f)) for sort in SOURCES}, "folder": lambda f: src.files_of(f),
         "pattern": lambda f: src.files_of(f + "p*.png"), "numbers": lambda f: src.files_of(f + "p%03d.png"), "list": lambda f: src.files_of([f + "p.png"])}


@pytest.mark.parametrize("way", sorted(CALLS))
def test_without_a_check_the_server_reads_no_sequence(root, far, looks, opened, way):  # noqa: F811
    folder = str(root.parent / "outside") + os.sep
    looks.clear()
    with kinds._serving(), pytest.raises(ValueError, match="no file is read by its name here"):
        CALLS[way](folder)
    assert looks == [] and opened == []


def test_every_file_that_a_folder_holds_is_checked(root):  # noqa: F811
    asked_for = []

    def check(name, endings):
        asked_for.append(os.path.basename(name))
        if name.endswith("1.png"):
            raise ValueError("not this one")
        return name
    for value in (str(root), str(root / "*.png")):
        asked_for.clear()
        with kinds._checked_files(check), pytest.raises(ValueError, match="not this one"):
            src.files_of(value)
        assert len(asked_for) > 1
        assert [os.path.basename(p) for p in src.files_of(value)][-1] == "写真 1.png"


def test_servers_that_overlap_are_counted():
    """The one that began first ends first / 先に始めた方が先に終わっても、残りが動く間は守りが続く。"""
    first, second = kinds._serving(), kinds._serving()
    first.__enter__()
    second.__enter__()
    first.__exit__(None, None, None)
    assert kinds._guarded()
    with pytest.raises(ValueError, match="no file is read by its name here"):
        kinds._name_to_read("p.png")
    second.__exit__(None, None, None)
    assert not kinds._guarded() and kinds._name_to_read("p.png") == "p.png"


def test_servers_in_many_threads_are_counted():
    unguarded, gate = [], threading.Barrier(8)

    def serve():
        gate.wait()
        for _ in range(300):
            with kinds._serving():
                unguarded.extend([] if kinds._guarded() else [1])
    threads = [threading.Thread(target=serve) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert unguarded == [] and not kinds._guarded()
