"""Truth: the delay in the file bytes, unit 1/100 s (GIF89a, section 23), nearest whole number."""
import ast
import inspect
import pathlib
import warnings

import numpy as np
import pytest
import video

FRAMES = np.random.default_rng(0).random((4, 8, 8))


def _delays(path):
    b, out, i = pathlib.Path(path).read_bytes(), [], 0
    while (i := b.find(b"\x21\xf9\x04", i)) >= 0:
        out.append(int.from_bytes(b[i + 4:i + 6], "little"))
        i += 8
    return out


@pytest.mark.parametrize("fps, want", [(8, 12), (10, 10), (15, 7), (24, 4), (25, 4), (30, 3), (50, 2), (60, 2), (100, 1), (240, 1)])
def test_write_video(tmp_path, fps, want):
    p = str(tmp_path / "a.gif")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        video.write_video(p, FRAMES, fps=fps)
    assert set(_delays(p)) == {want}


def test_video_write_gif_and_save_gif(tmp_path, monkeypatch):
    import examplefig
    import videocube
    videocube.video_write_gif(FRAMES, str(tmp_path / "b.gif"), fps=15)
    assert set(_delays(tmp_path / "b.gif")) == {7}
    monkeypatch.setenv("FULLSEYE_FIGURE_DIR", str(tmp_path / "fig"))
    examplefig.save_gif("c", list(FRAMES), fps=15)
    made = list((tmp_path / "fig").rglob("*.gif"))
    assert len(made) == 1 and set(_delays(made[0])) == {7}


def test_warning_only_when_far_off():
    with pytest.warns(UserWarning, match="cannot hold 60 fps"):
        video.gif_delay_ms(60)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert [video.gif_delay_ms(f) for f in (10, 15, 24, 25, 30, 50, 100)] == [100, 70, 40, 40, 30, 20, 10]


@pytest.mark.parametrize("name", ["pick_render", "world_render", "bin_pick", "walk_physics", "evis_fullseye_bridge",
                                  "learn_evis", "learn_figure8"])
def test_the_simulation_renderers_use_the_same_delay(name):
    # these need MuJoCo to run; read their source: no GIF delay is computed by cutting 1000/fps
    path = pathlib.Path(inspect.getfile(video)).with_name(name + ".py")
    calls = [k.value for c in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(c, ast.Call)
             for k in c.keywords if k.arg == "duration"]
    assert calls and all(isinstance(v, ast.Call) and v.func.id == "gif_delay_ms" for v in calls)

