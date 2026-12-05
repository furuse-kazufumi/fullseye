"""Round-trip + coercion tests for the video I/O module (``video.py``).

Video codecs are lossy, so the round-trip assertions check *structure* (shape,
dtype, value range, frame count, per-frame brightness ordering) rather than exact
pixels. The dtype/shape coercion helpers are unit-tested exactly. mp4 uses the
bundled imageio-ffmpeg plugin; gif goes through Pillow — both ship with the test
environment, so these do not need external assets."""
import numpy as np
import pytest

import video

# read/write need a video backend; the numpy-only install legitimately has none,
# so skip the round-trip tests there instead of failing them.
pytest.importorskip("imageio")


def _frames(t=6, h=32, w=40):
    """A clip whose per-frame mean brightness increases monotonically, with a
    moving bright block — survivable structure through lossy compression."""
    frames = []
    for i in range(t):
        f = np.full((h, w), 0.1 + 0.07 * i, np.float64)
        f[8:16, 4 + 3 * i: 10 + 3 * i] = 0.9
        frames.append(np.clip(f, 0, 1))
    return np.stack(frames)


# ---- exact unit tests of the coercion helpers ----------------------------- #
def test_to01_by_dtype():
    assert np.isclose(video._to01(np.array([255], np.uint8))[0], 1.0)
    assert np.isclose(video._to01(np.array([0], np.uint8))[0], 0.0)
    assert np.isclose(video._to01(np.array([65535], np.uint16))[0], 1.0)
    # a float frame is assumed already scaled — only clipped to [0, 1]
    assert np.allclose(video._to01(np.array([-0.5, 0.3, 2.0])), [0.0, 0.3, 1.0])


@pytest.mark.parametrize("suffix", [".gif", ".mp4"])
def test_write_video_rejects_rgba_for_both_encoders(tmp_path, suffix):
    rgba = np.zeros((2, 2, 4), dtype=np.uint8)
    with pytest.raises(ValueError, match="RGBA.*composite"):
        video.write_video(tmp_path / ("rgba" + suffix), [rgba], verify=False)


def test_gif_rejects_all_ragged_spatial_orders_before_creating_file(tmp_path):
    cases = [
        ("small_then_large", (2, 2), (3, 3)),
        ("large_then_small", (3, 3), (2, 2)),
        ("width_plus_one", (3, 3), (3, 4)),
    ]
    for name, first_shape, second_shape in cases:
        path = tmp_path / (name + ".gif")
        frames = [np.zeros(first_shape, dtype=np.float64), np.ones(second_shape, dtype=np.float64)]
        with pytest.raises(ValueError, match=r"frame 1.*\(.*\).*frame 0.*\(.*\)"):
            video.write_video(path, frames, verify=False)
        assert not path.exists()


def test_mp4_rejects_ragged_shapes_before_odd_padding(tmp_path):
    for name, first_shape, second_shape in (
        ("odd_padding_would_hide", (3, 3), (4, 4)),
        ("large_then_small", (4, 4), (3, 3)),
    ):
        path = tmp_path / (name + ".mp4")
        frames = [np.zeros(first_shape, dtype=np.float64), np.ones(second_shape, dtype=np.float64)]
        try:
            with pytest.raises(ValueError, match=r"frame 1.*\(.*\).*frame 0.*\(.*\)"):
                video.write_video(path, frames, verify=False)
        except RuntimeError as exc:
            pytest.skip("mp4 encoder unavailable: %s" % exc)


def test_coerce_gray_from_rgb_uses_luma():
    rgb = np.zeros((4, 5, 3), np.uint8)
    rgb[..., 0] = 255                                    # pure red
    g = video._coerce(rgb, gray=True)
    assert g.shape == (4, 5)
    assert np.allclose(g, 0.299)                         # Rec.601 luma of pure red


def test_coerce_gray_to_color_replicates():
    c = video._coerce(np.full((4, 5), 128, np.uint8), gray=False)
    assert c.shape == (4, 5, 3)
    assert np.allclose(c[..., 0], c[..., 1]) and np.allclose(c[..., 1], c[..., 2])


def test_coerce_rgba_drops_alpha():
    rgba = np.zeros((3, 3, 4), np.uint8)
    rgba[..., 3] = 255
    assert video._coerce(rgba, gray=False).shape == (3, 3, 3)


@pytest.mark.parametrize("dtype", ["float64", "uint8", "uint16"])
def test_coerce_rejects_nonfinite_decoded_samples(dtype):
    bad = np.array([[0.0, np.nan], [np.inf, -np.inf]], dtype=np.float64)
    with pytest.raises(ValueError, match="NaN or infinity"):
        video._coerce(bad, gray=True, dtype=dtype)


def test_imageio_decode_rejects_nonfinite_frame(tmp_path, monkeypatch):
    class Reader:
        def __iter__(self):
            yield np.array([[0.0, np.nan], [np.inf, -np.inf]], dtype=np.float64)

        def close(self):
            pass

    class ImageIO:
        @staticmethod
        def get_reader(path):
            return Reader()

    path = tmp_path / "bad.gif"
    path.touch()
    monkeypatch.setattr(video, "_imageio", lambda: ImageIO)
    monkeypatch.setattr(video, "_cv2", lambda: None)
    with pytest.raises(ValueError, match="NaN or infinity"):
        video.read_frames(path, gray=True, dtype="uint8")


def test_cv2_decode_rejects_nonfinite_frame(tmp_path, monkeypatch):
    path = tmp_path / "bad.mp4"
    path.touch()
    bad = np.array([[0.0, np.nan], [np.inf, -np.inf]], dtype=np.float64)
    monkeypatch.setattr(video, "_imageio", lambda: None)
    monkeypatch.setattr(video, "_cv2", lambda: object())
    monkeypatch.setattr(video, "_iter_cv2", lambda ignored: iter([bad]))
    with pytest.raises(ValueError, match="NaN or infinity"):
        video.read_frames(path, gray=True, dtype="float64")


def test_deep_png_decode_rejects_nonfinite_frame(tmp_path, monkeypatch):
    import raster

    path = tmp_path / "bad.png"
    path.touch()
    bad = np.array([[0.0, np.nan], [np.inf, -np.inf]], dtype=np.float64)
    monkeypatch.setattr(raster, "_declared_bits_per_sample", lambda ignored: 16)
    monkeypatch.setattr(raster, "read_raster", lambda ignored, keep_dtype: (bad, {}))
    with pytest.raises(ValueError, match="NaN or infinity"):
        video.read_frames(path, gray=True, dtype="float64")


# ---- round-trip integration ---------------------------------------------- #
def test_roundtrip_gif(tmp_path):
    frames = _frames()
    p = str(tmp_path / "clip.gif")
    video.write_video(p, frames, fps=10)
    back = video.read_frames(p, gray=True)
    assert back.shape == frames.shape                    # gif preserves dims exactly
    assert back.dtype == np.float64
    assert back.min() >= 0.0 and back.max() <= 1.0
    means = back.reshape(len(back), -1).mean(1)
    assert np.all(np.diff(means) > -0.02)               # brightness ordering preserved


def test_roundtrip_mp4_preserves_dims(tmp_path):
    frames = _frames()                                   # 40x32, both even
    p = str(tmp_path / "clip.mp4")
    video.write_video(p, frames, fps=10)
    back = video.read_frames(p, gray=True)
    # macro_block_size=1 in write_video stops the silent ÷16 resize
    assert back.shape == frames.shape
    assert back.min() >= 0.0 and back.max() <= 1.0


def test_mp4_odd_dims_padded_not_resized(tmp_path):
    frames = _frames(t=4, h=31, w=41)                    # both odd
    p = str(tmp_path / "odd.mp4")
    video.write_video(p, frames, fps=10)
    back = video.read_frames(p, gray=True)
    # padded up by exactly one pixel per odd axis (not resized to a ÷16 multiple)
    assert back.shape == (4, 32, 42)


def test_read_step_start_maxframes(tmp_path):
    p = str(tmp_path / "clip.gif")
    video.write_video(p, _frames(t=10), fps=10)
    assert len(video.read_frames(p, max_frames=3)) == 3
    assert len(video.read_frames(p, step=2)) == 5        # 0,2,4,6,8
    assert len(video.read_frames(p, start=4, max_frames=2)) == 2


def test_iter_frames_matches_read(tmp_path):
    p = str(tmp_path / "clip.gif")
    video.write_video(p, _frames(t=5), fps=10)
    it = list(video.iter_frames(p, gray=True))
    rd = video.read_frames(p, gray=True)
    assert len(it) == len(rd) == 5
    assert np.array_equal(np.stack(it), rd)          # iter and read agree exactly


def test_gif_roundtrip_preserves_pixel_structure(tmp_path):
    frames = _frames(t=4)                             # bright block at rows 8:16
    p = str(tmp_path / "s.gif")
    video.write_video(p, frames, fps=10)
    f0 = video.read_frames(p, gray=True)[0]
    block = f0[8:16, 4:10].mean()                     # where the bright block sits
    bg = f0[8:16, 30:40].mean()                       # a far background region
    assert block > bg + 0.3                           # real content survived, not just shape


def test_gif_timing_respects_fps(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    p = str(tmp_path / "t.gif")
    video.write_video(p, _frames(t=4), fps=5)         # 200 ms per frame
    im = Image.open(p)
    durs = []
    try:
        while True:
            durs.append(im.info.get("duration")); im.seek(im.tell() + 1)
    except EOFError:
        pass
    present = [d for d in durs if d]                   # first frame's delay may be None
    assert len(present) >= 2                           # fps is honoured, not dropped to 0
    assert all(abs(d - 200) <= 40 for d in present)


def test_write_video_rejects_nonfinite_or_nonpositive_fps(tmp_path):
    frames = _frames(t=2)
    for fps in (float("inf"), float("nan"), 0, -1):
        with pytest.raises(ValueError, match="fps"):
            video.write_video(str(tmp_path / ("bad_%s.gif" % str(fps))), frames, fps=fps)


def test_accepts_pathlib(tmp_path):
    p = tmp_path / "pth.gif"                           # a pathlib.Path, not a str
    video.write_video(p, _frames(t=3), fps=10)
    back = video.read_frames(p, gray=True)
    assert back.shape[0] == 3
    assert video.probe(p)["size"] is not None         # gif size is reported now


def test_frame_pairs():
    fr = _frames(t=4)
    pairs = list(video.frame_pairs(fr))
    assert len(pairs) == 3
    assert pairs[0][0].shape == fr[0].shape
    # pairs are (prev, nxt): the second element of pair i is the first of pair i+1
    assert np.array_equal(pairs[0][1], pairs[1][0])


def test_color_read_roundtrip(tmp_path):
    rgb = np.random.default_rng(0).random((5, 16, 20, 3))
    p = str(tmp_path / "c.gif")
    video.write_video(p, rgb, fps=10)
    back = video.read_frames(p, gray=False)
    assert back.shape == (5, 16, 20, 3)


@pytest.mark.parametrize("rgb_first", [False, True])
def test_gif_gray_rgb_mixture_roundtrips_without_pixel_loss(tmp_path, rgb_first):
    gray = np.array([[0, 85, 170], [255, 0, 85]], dtype=np.uint8)
    rgb = np.stack([gray, np.roll(gray, 1, axis=1), np.flipud(gray)], axis=-1)
    frames = [gray, rgb] if not rgb_first else [rgb, gray]
    path = tmp_path / ("mixed_rgb_first_%s.gif" % rgb_first)
    video.write_video(path, frames, fps=10)
    back = video.read_frames(path, gray=False, dtype="uint8")
    expected = np.stack([np.repeat(f[..., None], 3, axis=-1) if f.ndim == 2 else f for f in frames])
    assert np.array_equal(back, expected)
    assert np.abs(back.astype(np.int16) - expected.astype(np.int16)).max() == 0


def test_probe_keys(tmp_path):
    p = str(tmp_path / "clip.mp4")
    video.write_video(p, _frames(), fps=12)
    meta = video.probe(p)
    assert set(meta) == {"fps", "size", "nframes"}
    assert meta["fps"] == pytest.approx(12.0, abs=0.5)
    assert meta["size"] == (40, 32)                      # (width, height)


def test_probe_missing_file_is_safe():
    meta = video.probe("does_not_exist.mp4")
    assert meta == {"fps": None, "size": None, "nframes": None}


def test_errors(tmp_path):
    with pytest.raises(FileNotFoundError):
        video.read_frames(str(tmp_path / "nope.mp4"))    # truly missing -> FileNotFoundError
    with pytest.raises(ValueError):
        video.write_video(str(tmp_path / "empty.gif"), [])


def test_corrupt_file_not_reported_as_missing(tmp_path):
    p = tmp_path / "bad.mp4"
    p.write_bytes(b"this is not a video file")
    # a file that exists but cannot be decoded must NOT masquerade as "not found"
    with pytest.raises(Exception) as ei:
        video.read_frames(str(p))
    assert not isinstance(ei.value, FileNotFoundError)


def test_max_frames_zero_returns_empty(tmp_path):
    p = str(tmp_path / "clip.gif")
    video.write_video(p, _frames(t=5), fps=10)
    assert list(video.iter_frames(p, max_frames=0)) == []


# ---- frame-count preservation (duplicate frames must not be merged) ------- #
def _held(t=5, h=24, w=32, level=0.04):
    """*t* pixel-identical frames — what a "held beat" in an exhibit clip is."""
    return [np.full((h, w), float(level)) for _ in range(t)]


def test_gif_keeps_identical_frames(tmp_path):
    """Pillow's animated-GIF writer merges a frame into an identical predecessor,
    which used to collapse 18 written frames down to 1 with no warning."""
    p = str(tmp_path / "dup.gif")
    video.write_video(p, _held(t=18, h=32, w=32), fps=10)
    assert video.read_frames(p).shape == (18, 32, 32)


def test_mp4_keeps_identical_frames(tmp_path):
    p = str(tmp_path / "dup.mp4")
    video.write_video(p, _held(t=18, h=32, w=40), fps=10)
    assert video.read_frames(p).shape[0] == 18


def test_gif_keeps_leading_and_trailing_beats(tmp_path):
    """A clip padded with a held still at each end: both the frame count and the
    per-frame content survive the round trip."""
    base = np.full((24, 32), 0.2)
    moving = []
    for i in range(5):
        f = base.copy()
        f[6:14, 4 + 4 * i: 10 + 4 * i] = 0.9          # a block that walks right
        moving.append(f)
    clip = _held(t=5) + moving + [moving[-1].copy() for _ in range(5)]
    p = str(tmp_path / "beat.gif")
    video.write_video(p, clip, fps=10)
    back = video.read_frames(p, gray=True)

    assert back.shape == (15, 24, 32)                  # 5 + 5 + 5, nothing folded
    # content survives: only 8-bit quantisation of the source floats
    assert np.abs(back - np.stack(clip)).max() <= 2.0 / 255
    for i in range(5):                                 # leading beat still held
        assert np.array_equal(back[i], back[0])
    for i in range(10, 15):                            # trailing beat still held
        assert np.array_equal(back[i], back[9])
    for i in range(5, 9):                              # the middle really moves
        assert not np.array_equal(back[i], back[i + 1])
    assert not np.array_equal(back[4], back[5])        # beat -> motion transition


def test_gif_duplicate_frames_keep_per_frame_delay(tmp_path):
    """Preserving the frames must not also collapse the timing: 6 held frames at
    5 fps stay 6 x 200 ms rather than becoming one 1200 ms frame."""
    Image = pytest.importorskip("PIL.Image")
    p = str(tmp_path / "durdup.gif")
    video.write_video(p, _held(t=6, h=16, w=16), fps=5)
    im = Image.open(p)
    durs = []
    try:
        while True:
            durs.append(im.info.get("duration"))
            im.seek(im.tell() + 1)
    except EOFError:
        pass
    assert len(durs) == 6
    assert all(abs(d - 200) <= 40 for d in durs if d)


def test_write_video_verifies_frame_count(tmp_path, monkeypatch):
    """The read-back check must actually fire. Stand in a writer that merges
    duplicates (exactly what plain ``imageio.mimsave`` does) and confirm
    write_video raises instead of silently losing frames."""
    imageio = pytest.importorskip("imageio.v2")
    monkeypatch.setattr(
        video, "_write_gif_all_frames",
        lambda path, seq, duration_ms, loop=0: imageio.mimsave(
            path, seq, duration=duration_ms))
    p = str(tmp_path / "collapse.gif")
    with pytest.raises(RuntimeError) as ei:
        video.write_video(p, _held(t=18, h=16, w=16), fps=10)
    assert "18" in str(ei.value)                       # says how many were written


def test_verify_false_skips_the_check(tmp_path, monkeypatch):
    imageio = pytest.importorskip("imageio.v2")
    monkeypatch.setattr(
        video, "_write_gif_all_frames",
        lambda path, seq, duration_ms, loop=0: imageio.mimsave(
            path, seq, duration=duration_ms))
    p = str(tmp_path / "collapse_ok.gif")
    video.write_video(p, _held(t=18, h=16, w=16), fps=10, verify=False)
    assert video._count_stored_frames(p) == 1          # frames really were lost


def test_verify_raises_when_file_cannot_be_read_back(tmp_path, monkeypatch):
    """An unverifiable write is an error, not a silent pass."""
    monkeypatch.setattr(video, "_count_stored_frames", lambda path: None)
    with pytest.raises(RuntimeError):
        video.write_video(str(tmp_path / "unreadable.gif"), _held(t=3, h=8, w=8))


def test_count_stored_frames_matches_reader(tmp_path):
    p = str(tmp_path / "count.gif")
    video.write_video(p, _frames(t=7), fps=10)
    assert video._count_stored_frames(p) == 7 == len(video.read_frames(p))
    p2 = str(tmp_path / "count.mp4")
    video.write_video(p2, _frames(t=7), fps=10)
    assert video._count_stored_frames(p2) == 7 == len(video.read_frames(p2))
