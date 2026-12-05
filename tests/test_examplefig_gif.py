# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""動く図(`examplefig.save_gif`)の門(著者の要望 2026-09-08)。

    「そういうものは AnimationGIF とかでも結果表示できるよね。」

★一番の落とし穴は**コマごとに別の尺度で正規化すること**。`_to_rgb8` は 1 枚
ずつ min-max で伸ばすので、そのまま並べると**中身が動いていなくても明るさが
ちらつき**、逆に本当に動いた量が見えなくなる([[feedback_ran_is_not_meaningful_output]]
の「尺度違い」)。ここでは「動いていないものは動いて見えない」ことを画素で見る。
"""
import io
import json
import os

import numpy as np
import pytest

import examplefig as figs


@pytest.fixture(autouse=True)
def _fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("FULLSEYE_FIGURE_DIR", str(tmp_path))
    figs.reset()
    yield tmp_path
    figs.reset()


def _open(path):
    from PIL import Image
    return Image.open(str(path))


def test_every_frame_shares_one_scale(_fresh):
    """★尺度は全コマで 1 つ。1 枚だけ外れ値が入っても、他のコマは動かない。

    コマごとに min-max で伸ばしていると、外れ値のあるコマが混ざった瞬間に
    **他の全コマの明るさが変わる**(中身は何も動いていないのに)。
    """
    rng = np.random.default_rng(0)
    base = rng.random((24, 32)) * 0.4 + 0.3
    frames = []
    for i in range(5):
        f = base.copy()
        f[0, 0] = 0.3 + 0.02 * i          # コマごとに 1 画素だけ違う(畳ませない)
        frames.append(f)
    frames[2][23, 31] += 3.0              # ★1 コマだけ外れ値(尺度を動かす罠)
    p = figs.save_gif("scale", frames, fps=5)
    assert p is not None and p.suffix == ".gif"
    im = _open(p)
    assert im.n_frames == 5
    seen = []
    for i in range(5):
        im.seek(i)
        seen.append(np.asarray(im.convert("L"), dtype=np.int16))
    body = np.s_[1:23, 1:31]              # 仕掛けた 2 画素を外した本体
    for k in (1, 3, 4):
        assert np.array_equal(seen[0][body], seen[k][body]), k


def test_identical_frames_are_merged_by_pillow_and_the_ledger_says_so(_fresh):
    """★Pillow は**直前と同じコマを 1 枚に畳む**(その分の時間は前に足される)。

    畳まれること自体は害が無い(動きの速さは変わらない)が、「72 コマの GIF」と
    言いながら中身が 40 コマ、を黙って通さないために**両方**記録する。
    """
    figs.save_gif("still", [np.zeros((8, 8))] * 5, fps=5)
    m = figs.manifest()[-1]
    assert m["frames"] == 5
    assert m["frames_written"] < 5              # 実測: 畳まれる
    assert _open(figs.target_dir() / m["file"]).n_frames == m["frames_written"]


def test_frames_of_different_sizes_are_refused_not_padded(_fresh):
    """★GIF は黙って詰める。ここで止めないと、後半のコマだけ左上に寄る。"""
    assert figs.save_gif("ragged", [np.zeros((8, 8)), np.zeros((8, 9))]) is None
    assert any("そろっていない" in e for e in figs.errors()), figs.errors()


def test_an_empty_or_too_long_sequence_is_refused(_fresh):
    assert figs.save_gif("none", []) is None
    assert figs.save_gif("many", [np.zeros((4, 4))] * (figs.MAX_GIF_FRAMES + 1)) is None
    assert figs.save_gif("badfps", [np.zeros((4, 4))] * 2, fps=0) is None
    assert len(figs.errors()) == 3


def test_the_manifest_records_it_as_animated(_fresh):
    figs.save("still_one", np.zeros((8, 8)))
    figs.save_gif("moving", [np.zeros((8, 8)), np.ones((8, 8))], fps=4)
    man = figs.manifest()
    assert [m["file"] for m in man] == ["01_still_one.png", "02_moving.gif"]
    assert man[0].get("animated") is None and man[1]["animated"] is True
    assert man[1]["frames"] == 2 and man[1]["fps"] == 4.0
    assert man[1]["frames_written"] == 2      # 中身が違うので畳まれない
    on_disk = json.loads(io.open(os.path.join(str(_fresh), "figures.json"),
                                 encoding="utf-8").read())
    assert on_disk == man                        # figures.json と一致している


def test_it_does_nothing_without_a_target_dir(monkeypatch):
    monkeypatch.delenv("FULLSEYE_FIGURE_DIR", raising=False)
    figs.reset()
    assert figs.save_gif("nowhere", [np.zeros((4, 4))]) is None
    assert figs.errors() == []                   # 設定が無いのはエラーではない


def test_poc_scripts_get_a_default_figure_dir_when_run_directly(monkeypatch, tmp_path):
    """素で examples/poc_x.py を走らせた人にも図が出る(2026-09-20): 環境変数が無ければ
    <repo>/out/figures/<PoC 名> を既定にし、FULLSEYE_FIGURES=off で止まり、pytest の中では何もしない。"""
    import sys
    import examplefig

    monkeypatch.delenv(examplefig.ENV_DIR, raising=False)
    monkeypatch.delenv(examplefig.ENV_SWITCH, raising=False)
    repo = tmp_path / "repo"
    work = tmp_path / "work"
    fake = repo / "examples" / "poc_fake.py"
    fake.parent.mkdir(parents=True)
    fake.write_text("", encoding="utf-8")
    (repo / "pyproject.toml").write_text("[build-system]\n", encoding="utf-8")
    work.mkdir()
    monkeypatch.chdir(work)
    stale = repo / "out" / "figures" / "poc_fake"
    stale.mkdir(parents=True)
    (stale / "01_old.png").write_bytes(b"x"); (stale / "figures.json").write_text("[]"); (stale / "notes.txt").write_text("keep")
    monkeypatch.setattr(sys, "argv", [str(fake)])
    examplefig._auto_default()
    assert os.environ[examplefig.ENV_DIR] == str(stale)
    assert sorted(f.name for f in stale.iterdir()) == ["notes.txt"]          # 前回の番号つき図と台帳は消える、他は残る
    assert not (work / "out").exists()
    monkeypatch.delenv(examplefig.ENV_DIR, raising=False)
    monkeypatch.setenv(examplefig.ENV_SWITCH, "off")
    examplefig._auto_default()
    assert examplefig.ENV_DIR not in os.environ
    monkeypatch.delenv(examplefig.ENV_SWITCH, raising=False)
    monkeypatch.setattr(sys, "argv", ["pytest"])                 # テストの中では発動しない
    examplefig._auto_default()
    assert examplefig.ENV_DIR not in os.environ
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "repo" / "examples" / "demo_not_poc.py")])
    examplefig._auto_default()
    assert examplefig.ENV_DIR not in os.environ


def test_poc_scripts_from_wheel_layout_write_default_figures_to_cwd(monkeypatch, tmp_path):
    """wheel 風の配置では site-packages ではなく作業フォルダへ図を置く。

    An installation has no checkout marker, so the caller's working directory
    is the safe default. / wheel 風の配置には目印が無く、呼び出し側へ書く。
    """
    import sys
    import examplefig

    monkeypatch.delenv(examplefig.ENV_DIR, raising=False)
    monkeypatch.delenv(examplefig.ENV_SWITCH, raising=False)
    site_packages = tmp_path / "site-packages"
    fake = site_packages / "examples" / "poc_fake.py"
    fake.parent.mkdir(parents=True)
    fake.write_text("", encoding="utf-8")
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    stale = work / "out" / "figures" / "poc_fake"
    stale.mkdir(parents=True)
    (stale / "01_old.png").write_bytes(b"x"); (stale / "figures.json").write_text("[]"); (stale / "notes.txt").write_text("keep")
    monkeypatch.setattr(sys, "argv", [str(fake)])

    examplefig._auto_default()

    assert os.environ[examplefig.ENV_DIR] == str(stale)
    assert sorted(f.name for f in stale.iterdir()) == ["notes.txt"]
    assert not (site_packages / "out").exists()


# ─────────────────────────────── 動画(MP4 + 軽い GIF の対) ───────────────────────────────

def _moving_dot(n=24, h=45, w=61):
    out = []
    for k in range(n):
        a = np.zeros((h, w, 3))
        a[20:25, 2 + 2 * k:7 + 2 * k] = (1.0, 0.5, 0.1)
        out.append(a)
    return out


def test_video_frame_returns_rgb8_without_losing_the_picture():
    ramp = np.tile(np.linspace(0.0, 1.0, 128), (96, 1))
    frame = figs.video_frame(ramp, "ramp", size=(256, 192), gray=True)
    assert frame.dtype == np.uint8 and frame.shape == (192, 256, 3)
    assert np.ptp(frame[48:]) >= 100
    assert np.unique(frame[48:, :, 0]).size >= 100
    assert np.any(np.all(frame[:48] == 0, axis=2))
    assert np.any(np.all(frame[:48] == 255, axis=2))


def test_save_video_writes_a_gif_row_that_points_to_the_mp4(_fresh):
    """figures.json には GIF の 1 行だけが載り、"video" が同じ番号の MP4 を指す(MP4 自体は行を持たない)。奇数の辺でも書ける。"""
    pytest.importorskip("imageio_ffmpeg")
    p = figs.save_video("dot", _moving_dot(), caption="動く点", fps=24.0, gif_every=2, gif_width=None)
    assert p is not None and p.name == "01_dot.gif", figs.errors()
    man = json.loads((_fresh / "figures.json").read_text(encoding="utf-8"))
    assert len(man) == 1 and man[0]["file"] == "01_dot.gif"
    assert man[0]["video"] == "01_dot.mp4" and man[0]["video_frames"] == 24 and man[0]["frames"] == 12
    assert (_fresh / "01_dot.mp4").stat().st_size > 0
    import imageio.v2 as iio
    r = iio.get_reader(str(_fresh / "01_dot.mp4"))
    try:
        assert r.count_frames() == 24
    finally:
        r.close()
    assert not figs.errors()


def test_save_video_does_nothing_without_the_directory(monkeypatch):
    monkeypatch.delenv("FULLSEYE_FIGURE_DIR", raising=False)
    monkeypatch.setenv("FULLSEYE_FIGURES", "off")
    figs.reset()
    assert figs.save_video("dot", _moving_dot()) is None


def test_save_video_rejects_bad_arguments(_fresh):
    assert figs.save_video("dot", [], fps=24.0) is None
    assert figs.save_video("dot2", _moving_dot(), fps=0.0) is None
    assert len(figs.errors()) == 2
