"""独立の点検で見つかった抜けの門(1.4.5)。 / Gates for what the independent review of 1.4.5 found."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import warnings
from pathlib import Path

import numpy as np
import pytest

import fullseye as fs
import ops
from fullseye._name_upgrades import canonical, routes, source_name

ROOT = Path(__file__).resolve().parents[1]
GENOMES = Path(__file__).parent / "data" / "genomes_without_opencv_1_4_4.json"
NEW = ("add_gaussian_noise", "band_threshold", "convex_fill_mask", "fft_log_magnitude", "fft_phase_display", "fft_real_magnitude",
       "meijering", "percentile_midpoint")


def _questions() -> list:
    """全 op の説明の 1 行目と名前から作る問い。 / One question from the help of every operator, and its name in words."""
    out = ["画像にノイズを足す", "領域の凸包で埋める", "pixels between two brightness limits", "phase of the image fourier transform",
           "細い血管を見つける", "midpoint between darkest and brightest", "real part of the fft", "power spectrum of an image"]
    for n, name in enumerate(fs.op_names()):
        doc = (ops._BY_NAME[source_name(name)].fn.__doc__ or "").strip().splitlines()
        shared = name in routes() or name in NEW                # 統合した名前は全部、ほかは 1/4
        if doc and (shared or n % 4 == 0):
            out.append(re.split(r"[。(（]", doc[0])[0][:80])
        if shared or n % 4 == 1:
            out.append(name.replace("_", " "))
    return out


def test_every_call_that_op_find_suggests_names_something_that_exists():
    questions, rows, wrong, callable_names = _questions(), 0, [], set(fs.op_names(include_nary=True))
    assert len(questions) > 400
    for q in questions:
        hits = fs.op_find(q, limit=5)
        names = [canonical(h["op"]) for h in hits if h["ledger"] == "ops"]
        if len(names) != len(set(names)):
            wrong.append((q, "twice", names))
        for h in hits:
            rows += 1
            call = h["next_call"]
            m = re.match(r"fullseye\.(?:apply|op_run)\(.*?'(\w+)'", call)
            if m:
                ok = m[1] in callable_names or h["ledger"] not in ("ops", "nary", None)
            else:
                obj = fs
                for part in re.match(r"fullseye((?:\.\w+)*)", call)[1].split(".")[1:]:
                    obj = getattr(obj, part, None)
                ok = obj is not None and obj is not fs
            if not ok:
                wrong.append((q, h["op"], call))
    assert rows > 1500 and not wrong, wrong[:10]


def test_the_lists_of_1_x_keep_every_old_name_and_add_the_new_ones():
    names, listed = fs.op_names(), {r["name"] for r in fs.list_ops()}
    old = {name for name, route in routes().items() if route.same_answer and name in ops._BY_NAME}
    assert len(old) >= 40
    for where in (set(names), listed, set(dir(fs.op)), set(ops.RT)):
        assert not (old | set(NEW)) - where and not {o.name for o in ops.REGISTRY} - where
    assert len(names) == len(set(names)) == len(fs.op)
    assert len(ops.REGISTRY) == ops.N_OPS and not set(NEW) & {o.name for o in ops.REGISTRY}   # slot は変えない


def test_tables_stages_and_the_c_interface_take_the_new_names():
    from fullseye import abi_bridge
    x = np.random.default_rng(0).random((20, 24))
    for name in NEW:
        old = source_name(name)
        value = (x > 0.5) * 1.0 if ops._BY_NAME[old].in_kind == "region" else x
        np.testing.assert_array_equal(ops.RT[name](value, 0.4, 0.6), ops.RT[old](value, 0.4, 0.6))
        new_stage, old_stage = ops.stage(name, 0.4, 0.6), ops.stage(old, 0.4, 0.6)
        assert new_stage.data_kind == old_stage.data_kind
        np.testing.assert_array_equal(ops.run_stages([new_stage], value), ops.run_stages([old_stage], value))
        assert fs.knob_summary(name) == fs.knob_summary(old)
        kind, op = abi_bridge._resolve(name)
        assert kind == "registry" and op.name == old


def test_cards_and_the_command_line_say_the_name_that_was_asked(tmp_path, capsys, monkeypatch):
    import imgevolve
    from fullseye.opsearch import op_cards
    for name in NEW:
        card = op_cards([name])["cards"][0]
        assert repr(name) in card["call"] and repr(source_name(name)) not in card["call"]
    source, out = tmp_path / "in.png", tmp_path / "out.png"
    fs.write_image(str(source), np.random.default_rng(0).random((20, 24)))
    monkeypatch.setattr(sys, "argv", ["imgevolve.py", "apply", "band_threshold", str(source), str(out)])
    assert imgevolve.main() in (0, None)
    assert "applied band_threshold" in capsys.readouterr().out


def _without_opencv(code: str) -> str:
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    done = subprocess.run([sys.executable, "-W", "ignore", "-c", "import sys; sys.modules['cv2'] = None\n" + code],
                          cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert done.returncode == 0, done.stderr[-2000:]
    return done.stdout


_DECODE = """
import json, zlib, numpy as np, ops
r, out = np.random.default_rng(145), []
for _ in range(300):
    g = r.random(ops.GENOME_LEN)
    out.append(zlib.crc32(json.dumps([[s.op, round(s.a, 9), round(s.b, 9)] for s in ops.decode(g)]).encode()))
print(json.dumps(out))
"""


def test_without_opencv_300_saved_genomes_read_as_in_1_4_4():
    now, then = json.loads(_without_opencv(_DECODE)), json.loads(GENOMES.read_text(encoding="utf-8"))
    assert len(then) == len(now) == 300 and len(set(then)) > 290
    assert sum(a != b for a, b in zip(now, then, strict=True)) == 0


def test_without_opencv_the_18_operators_still_run_by_name():
    out = json.loads(_without_opencv("""
import json, numpy as np, fullseye as fs, ops
names = sorted(ops._BY_NAME_WITHOUT_OPENCV)
x = np.random.default_rng(0).random((32, 32))
ran = [n for n in names if np.asarray(fs.apply((x > .5) * 1. if ops._BY_NAME[n].in_kind == "region" else x, n)).shape[:2] == (32, 32)]
print(json.dumps([names, ran, [n for n in names if any(n == o.name for o in ops._candidates(ops._BY_NAME[n].in_kind))]]))
"""))
    assert len(out[0]) == 18 and out[1] == out[0] and out[2] == []


def test_generated_code_follows_the_saved_names_when_the_genome_reads_differently(tmp_path):
    import codegen
    genome = ops.genome_for_names([("gaussian", 0.3, 0.5), ("sobel_amp", 0.5, 0.5), ("otsu", 0.5, 0.5)])
    champion = {"problem": "edge", "pipeline": "saved", "genome": list(map(float, genome)), "pipeline_stages": ops.pipeline_stages(genome)}
    assert codegen._champion_stages(champion, ops.IMAGE) == ops.decode(genome)          # 同じ環境では今までと同じ
    saved = [{"op": "median_image", "a": 0.2, "b": 0.5}, {"op": "otsu", "a": 0.5, "b": 0.5}]
    (tmp_path / "champion_edge.json").write_text(json.dumps(dict(champion, pipeline_stages=saved)), encoding="utf-8")
    assert codegen.emit("edge", tmp_path)["ops_used"] == ["median_image", "otsu"]
    del champion["pipeline_stages"]
    assert codegen._champion_stages(champion, ops.IMAGE) == ops.decode(genome)


@pytest.mark.parametrize("words", [
    "clean the noise", "noise clean", "cleaning image noise", "clean up a noisy image", "make a noisy image clean", "remove noise", "remove image noise",
    "tidy up image noise", "tidy the noise", "wipe noise off the image", "get rid of noise", "suppress noise in a picture", "erase noise from picture",
    "画像のノイズをきれいにする", "ノイズをきれいにしたい", "ノイズを綺麗に", "ノイズを取りたい", "画像のノイズを落とす", "画像の雑音を消す",
    "画像のノイズを片付ける", "ノイズの掃除 画像", "ざらざらをなくす"])
def test_a_wish_to_remove_noise_does_not_start_with_the_operator_that_adds_it(words):
    from fullseye.opsearch import search_ops
    for first in (fs.op_find(words, limit=5)[0]["op"], search_ops(words, k=5)["ops"][0]["name"]):
        assert first != "add_gaussian_noise" and not first.startswith(("add_noise", "aug_")), first


def test_adding_noise_is_still_found():
    for words in ("add noise to an image", "画像にノイズを足す", "make a synthetic noisy image"):
        assert fs.op_find(words, limit=5)[0]["op"] == "add_gaussian_noise"


def test_permanent_aliases_are_not_announced_as_changes_of_2_0():
    ledger = {r["id"] for r in json.loads((ROOT / "docs/changes_2_0.json").read_text(encoding="utf-8"))["changes"]}
    guide = (ROOT / "docs/UPGRADE_2_0.md").read_text(encoding="utf-8")
    permanent = [old for old, route in routes().items() if route.same_answer]
    assert len(permanent) >= 40
    for old in permanent:
        assert f"operator_name_{old}" not in ledger and f"operator_name_{old}`" not in guide, old
    assert "merged_operator_listing" in ledger


def test_the_notes_of_1_4_4_name_an_argument_that_read_image_has(tmp_path):
    import inspect
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").split("## 1.4.4")[1].split("\n## ")[0]
    said = re.search(r"on a colour PFM file.*?pass `(\w+)=\"(\w+)\"`", text, re.S)
    assert said and said[1] in inspect.signature(fs.read_image).parameters
    path = tmp_path / "colour.pfm"
    path.write_bytes(b"PF\n3 2\n-1.0\n" + np.full(18, 0.5, "<f4").tobytes())
    assert fs.read_image(str(path)).shape == (2, 3) and fs.read_image(str(path), **{said[1]: said[2]}).shape == (2, 3, 3)


def test_the_four_announced_operators_are_named_in_the_changelog():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").split("## 1.4.5")[1].split("\n## ")[0]
    future = [old for old, route in routes().items() if route.future]
    assert len(future) == 4 and all(f"`{name}`" in text for name in future)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert fs.apply(np.zeros((8, 8)), "gen_gabor") is not None
