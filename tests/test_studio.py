"""Fullseye Studio: headless PipelineModel logic + an offscreen Qt smoke test."""
import json
import os
import time

import numpy as np
import pytest

import studio


def test_pipeline_model_build_and_evaluate():
    m = studio.PipelineModel(studio.demo_image(64))
    m.add_stage("gaussian", 0.4, 0.5)
    m.add_stage("sobel_amp", 0.5, 0.5)
    m.add_stage("otsu", 0.4, 0.5)
    assert len(m.stages) == 3
    # intermediate result after stage 0 differs from the final (region) result
    mid = m.result_upto(0)
    out = m.output()
    assert mid.shape == (64, 64)
    assert set(np.unique(out)).issubset({0.0, 1.0})           # otsu -> binary


def test_pipeline_model_edit_and_export():
    m = studio.PipelineModel(studio.demo_image(48))
    i = m.add_stage("gaussian")
    m.add_stage("otsu")
    m.set_knobs(i, a=0.7, b=0.3)
    assert m.stages[i] == ["gaussian", 0.7, 0.3]
    m.move_stage(0, 1)
    assert m.ops_string() == "otsu,gaussian"
    m.remove_stage(0)
    assert m.ops_string() == "gaussian"
    py = m.export_python()
    assert "fullseye.run_pipeline" in py and "gaussian" in py


def test_add_unknown_op_raises():
    m = studio.PipelineModel(studio.demo_image(32))
    with pytest.raises(KeyError):
        m.add_stage("no_such_op")


def test_result_upto_negative_is_raw_image():
    m = studio.PipelineModel(studio.demo_image(32))
    m.add_stage("invert")
    assert np.allclose(m.result_upto(-1), m.image)            # before any stage


def test_histogram_image():
    h = studio.histogram_image(studio.demo_image(64))
    assert h.shape == (64, 256)
    assert 0.0 <= h.min() and h.max() <= 1.0
    assert studio.histogram_image(np.full((32, 32), 0.5)).sum() > 0   # constant -> a bar
    assert studio.histogram_image(np.array([[np.inf, np.nan]])).sum() == 0  # no finite data


def test_inspect_result_by_sort():
    img = studio.demo_image(32)
    di = studio.inspect_result(img)
    assert di["kind"] == "image" and di["shape"] == (32, 32)
    region = (img > 0.6).astype(float)
    dr = studio.inspect_result(region)
    assert dr["kind"] == "region" and "regions" in dr and "area_fraction" in dr
    assert studio.inspect_result(3.5)["kind"] == "feature"
    assert studio.inspect_result({"cs": [1, 2]})["n_contours"] == 2


def test_model_load_recipe():
    import recipes
    m = studio.PipelineModel(studio.demo_image(48))
    name = recipes.names()[3]
    m.load_recipe(name)
    assert m.ops_string() == ",".join(s[0] for s in recipes.stages(name))


def test_apply_display_modes():
    img = studio.demo_image(32)
    assert studio.apply_display(img, "gray") is img
    assert studio.apply_display(img, "viridis").shape == (32, 32, 3)
    assert studio.apply_display(img, "shaded relief").shape == (32, 32)
    assert studio.apply_display(img, "height (color)").shape == (32, 32, 3)


def test_step_states_and_summary():
    m = studio.PipelineModel(studio.demo_image(32))
    m.add_stage("gaussian"); m.add_stage("otsu")
    ss = m.step_states()
    assert len(ss) == 2 and ss[0]["op"] == "gaussian"
    assert ss[1]["state"]["kind"] == "region"
    assert "region" in studio.step_summary(ss[1]["state"])
    assert "mean" in studio.step_summary(ss[0]["state"])


def test_pipeline_save_load_dict():
    m = studio.PipelineModel(studio.demo_image(32))
    m.add_stage("gaussian", 0.4, 0.5); m.add_stage("otsu", 0.3, 0.5)
    m2 = studio.PipelineModel(studio.demo_image(32))
    m2.load_dict(m.to_dict())
    assert m2.stages == m.stages and m2.ops_string() == m.ops_string()


def test_downsample_grid():
    g = studio._downsample_grid(np.zeros((300, 400)), max_side=100)
    assert max(g.shape) <= 160


def test_perception_model_two_frame_views():
    import studio
    from scipy import ndimage
    rng = np.random.default_rng(0)
    a = np.clip(ndimage.gaussian_filter(rng.random((64, 80)), 1.3), 0, 1)
    b = ndimage.shift(a, (0.0, 3.0), order=1, mode="nearest")   # a horizontal shift
    pm = studio.PerceptionModel(frame_b=b)
    for mode in studio.PerceptionModel.MODES:
        rgb = pm.view(mode, a)
        assert rgb.ndim == 3 and rgb.shape[2] == 3
        assert np.isfinite(rgb).all() and rgb.min() >= 0.0 and rgb.max() <= 1.0


def test_perception_model_requires_matching_second_frame():
    import studio
    import pytest
    a = np.zeros((16, 16))
    pm = studio.PerceptionModel()
    with pytest.raises(ValueError):
        pm.view("optical flow", a)                 # no frame B loaded
    pm.set_frame_b(np.zeros((8, 8)))
    with pytest.raises(ValueError):
        pm.view("optical flow", a)                 # size mismatch


def test_qt_window_builds_offscreen():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(64)))
    model.add_stage("gaussian")
    win, model2 = studio.build_window()      # default demo image
    assert win is not None and model2 is not None


def test_physical_ai_viewer_action_and_open():
    """Studio exposes the Physical-AI (evis RL walk, Fullseye perception) viewer and it opens
    without a perception GIF present (shows a hint) — a defensive, always-available entry."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])  # noqa: F841
    win, _model = studio.build_window()
    assert hasattr(win, "_act_physical_ai") and "evis" in win._act_physical_ai.text()
    assert hasattr(win, "_open_physical_ai_viewer") and hasattr(win, "_latest_evis_perception")
    dlg = win._open_physical_ai_viewer()          # must not raise whether or not a GIF exists
    assert dlg.windowTitle().startswith("Physical AI")


def test_eye_brain_panel_opens_and_responds_headless(tmp_path, monkeypatch):
    """Tools ▸ Compound eye → brain: キャッシュが無くても合成の代替で開き、柱を指すと波が走って色が変わる
    (2026-09-20)。データディレクトリは tmp に向ける(手元の MaleCNS キャッシュに依存しない)。"""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    monkeypatch.setenv("FULLSEYE_DATA_DIR", str(tmp_path))
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])  # noqa: F841
    win, _model = studio.build_window()
    assert hasattr(win, "_act_eye_brain") and "eye" in win._act_eye_brain.text().lower()
    dlg = win._open_eye_brain_panel()
    assert "synthetic surrogate" in dlg.windowTitle()
    eb = dlg._eyebrain
    before = dlg._viewer._colors.copy()
    dlg._on_move(5)                                    # 柱 5 を指す → 波が走る
    assert dlg._state["X"] is not None and dlg._state["X"].shape[1] == eb.n
    assert dlg._state["peak"] > 0.0
    dlg._tick(); dlg._tick()                           # イベントループ無しで 2 コマ進める
    assert dlg._state["k"] == 2
    assert not np.allclose(dlg._viewer._colors, before)          # 応答で色が動いた
    dlg._mode.setCurrentIndex(1)                       # image モード: Studio の現在の画像を眼に通す(combo → on_mode)
    assert dlg._state["signal"] is not None and dlg._state["signal"].shape == (len(eb.lattice["uv"]),)
    dlg.close()


def test_op_detail_and_tooltip():
    row = {"name": "gaussian", "halcon": "gauss_filter", "category": "filter",
           "in_sort": "image", "out_sort": "image"}
    d = studio.op_detail(row)
    assert "gaussian" in d and "image → image" in d and "gauss_filter" in d
    # an op with no HALCON alias -> no "HALCON:" suffix
    row2 = dict(row, halcon="")
    assert "HALCON" not in studio.op_detail(row2)
    tip = studio.op_tooltip(row)
    assert "gauss_filter" in tip and "image → image" in tip and "a:" in tip


def test_op_arg_roles_and_signature_detail():
    """v18.7 P2: the operator panel can now answer 'what do the arguments do?'
    — curated knob roles for common ops + the implementation source as a universal
    fallback (honest: shows exactly how a and b are used)."""
    a_role, b_role = studio.op_arg_roles("gaussian")
    assert a_role and "σ" in a_role                 # a controls the Gaussian sigma
    src = studio.op_impl_source("gaussian")
    assert "gaussian_filter" in src and "a" in src  # source shows a's actual use
    row = {"name": "gaussian", "halcon": "gauss_filter", "category": "smoothing",
           "in_sort": "image", "out_sort": "image"}
    detail = studio.op_signature_detail(row)
    assert "knob a" in detail and "impl:" in detail and "gauss_filter" in detail
    # an unknown op is handled gracefully
    assert studio.op_arg_roles("no_such_op_xyz") == (None, None)
    assert studio.op_impl_source("no_such_op_xyz") == ""
    # a real but uncurated op still gets a signature (impl source), never crashes
    other = next(n for n in studio.api.op_names() if n not in ("gaussian",))
    d2 = studio.op_signature_detail({"name": other, "halcon": "", "category": "x",
                                     "in_sort": "image", "out_sort": "image"})
    assert "knob a" in d2


def test_general_tier_row_is_readonly_signature():
    # P1.5b: the general-algorithm tier (algo.py) shows in the op browser as a
    # read-only seq/scalar op — _op_row falls back to it, and the signature/tooltip
    # say "general-algorithm" + provenance + how to run it, not image knobs.
    row = studio._op_row("gauss_solve")
    assert row is not None and row["backend"] == "general"
    assert row["category"] == "algo:numeric" and row["in_sort"] == "seq"
    detail = studio.op_signature_detail(row)
    assert "general-algorithm" in detail and "algo run gauss_solve" in detail
    assert "partial pivoting" in detail          # provenance shown
    tip = studio.op_tooltip(row)
    assert "general-algorithm" in tip and "algo run gauss_solve" in tip
    # an image op is unaffected (no backend key -> the normal image signature)
    img = studio._op_row("gaussian")
    assert "backend" not in img and "knob a" in studio.op_signature_detail(img)
    # a genuinely unknown name is still None
    assert studio._op_row("no_such_op_xyz") is None


def test_op_browser_general_tier_is_readonly_offscreen():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtCore, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])  # noqa: F841
    win, _model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    op_list, btns = win._op_list, win._op_buttons
    # 2026-11-13(S2): 「前段の出力を受けられる op だけ表示」が入っていると、最初の段でも画像を受けない
    # 一般アルゴリズムの op は隠れる。スイッチを切れば並ぶ(読み取り専用のまま)。
    win._ops_fit["check"].setChecked(False)
    names = [op_list.item(i).data(QtCore.Qt.UserRole) for i in range(op_list.count())]
    assert "gaussian" in names                   # image ops present
    assert "strfind" in names and "gauss_solve" in names   # general tier shown in the browser
    # selecting a general op makes the image-pipeline actions read-only
    op_list.setCurrentRow(names.index("strfind"))
    assert not btns["insert"].isEnabled()
    assert not btns["run_once"].isEnabled() and not btns["help"].isEnabled()
    # selecting an image op re-enables them
    op_list.setCurrentRow(names.index("gaussian"))
    assert btns["insert"].isEnabled() and btns["run_once"].isEnabled()
    # the pipeline model rejects a general op even if one is forced in by name
    with pytest.raises(KeyError):
        _model.add_stage("strfind")              # not an image-pipeline op


def test_hdev_program_rejects_general_tier_op():
    # P1.5b review: the code parser / autocomplete / Help picker must use IMAGE-only
    # names, so a general-algorithm op cannot become a valid image-pipeline token (which
    # apply_program would write straight into model.stages, bypassing add_stage's KeyError
    # backstop). An image op still parses; a general op is rejected with an error.
    import algo
    names = studio.api.op_names()                       # image REGISTRY names (what the window uses)
    assert not (set(names) & set(algo.algo_names()))    # no general op is a valid program token
    stages, errs = studio.parse_hdev_program("gaussian (0.4, 0.5)", names)
    assert not errs and stages[0][0] == "gaussian"
    for gop in ("strfind", "gauss_solve", "quicksort"):
        st, er = studio.parse_hdev_program(f"{gop} (0.5, 0.5)", names)
        assert er and not st, f"general op {gop!r} must be rejected by the image code parser"


def test_op_help_card_for_general_tier_is_not_knob_text():
    # Review finding: show_op_help(name) -> op_help_html falls through to the image-op card
    # ("Two knobs a, b in [0,1] tune this operator") for a general-tier op, which is false — it
    # is a seq/scalar CLI op whose a/b spinboxes are disabled. The card must instead show the
    # provenance + packed-input contract + CLI invocation. Verify for every P5 op (and an image op
    # still gets the knob card).
    import algo
    for name in ("gcd_seq", "sieve_primes", "pow_mod", "crc32", "rle_encode"):
        html = studio.op_help_html(name, "en", studio._op_row(name))
        assert "Two knobs" not in html, name                 # no false knob claim
        assert "general-algorithm tier" in html
        assert f"algo run {name}" in html                    # the real (CLI) way to run it
        assert algo.ALGO_BY_NAME[name].provenance.split(";")[0][:12] in html   # provenance shown
    # an image op is unaffected by the general-tier branch: it shows its own image-op help,
    # never the general-tier card. (Every image op now has a generated op_help/<name>.html
    # card from docs/ops via tools/opdocs.py, so it no longer falls through to the bare
    # "Two knobs" registry fallback — the property under test is that it isn't general-tier.)
    th = studio.op_help_html("threshold", "en", studio._op_row("threshold"))
    assert "general-algorithm tier" not in th
    assert "<h2" in th and "threshold" in th


def test_op_help_html_3d_reads_generated_and_falls_back():
    # 3-D op help is looked up by modality (op_help/3d/<name>.html), single-sourced from the
    # docs/ops/3d Markdown corpus, so it does not collide with the 2-D help of the same name.
    import ops3d
    h = studio.op_help_html_3d("points_to_voxel", ops3d.OPS3D.get("points_to_voxel"))
    assert "points_to_voxel" in h and "opdocs:generated" in h   # the generated 3-D page
    if "fill_holes" in ops3d.OPS3D:   # a name that exists in BOTH registries
        h3d = studio.op_help_html_3d("fill_holes", ops3d.OPS3D.get("fill_holes"))
        h2d = studio.op_help_html("fill_holes", "en", studio._op_row("fill_holes"))
        assert h3d != h2d, "3-D and 2-D help for a colliding op name must be distinct pages"
    # unknown op -> escaped registry-metadata fallback card, no generated marker
    f = studio.op_help_html_3d("__no_such_3d_op__", {"category": "x", "in": "points",
                                                     "out": "voxel", "doc": "a & <b>"})
    assert "· 3D" in f and "No help page has been written" in f      # P-07: 利用者向けの 1 文(開発者向けの手順は出さない)
    assert "&amp;" in f and "&lt;b&gt;" in f
    assert "opdocs:generated" not in f


def test_op_help_html_dim_param_delegates_to_3d():
    # op_help_html(dim="3d") is the single dim-aware entry point — it delegates to the 3-D
    # resolver so the shared help dialog can render either modality without the caller
    # reaching into two functions.
    import ops3d
    h3 = studio.op_help_html("points_to_voxel", dim="3d", meta=ops3d.OPS3D.get("points_to_voxel"))
    assert h3 == studio.op_help_html_3d("points_to_voxel", ops3d.OPS3D.get("points_to_voxel"))
    assert "points_to_voxel" in h3


def test_main_help_reference_is_dim_aware_offscreen():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    import ops3d
    from PySide6 import QtWidgets

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])  # noqa: F841
    win, _model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    entries = win._help["entries"]
    # the "jump to any operator" picker spans BOTH registries (2-D image + 3-D modality)
    d3 = [k for k, v in entries.items() if v[0] == "3d"]
    assert len(d3) == len(ops3d.OPS3D), "3-D ops missing from the operator help picker"
    assert all(k.endswith("(3D)") for k in d3)
    # dim-aware dispatch renders the 3-D help in the shared browser
    win._help["show"]("points_to_voxel", "3d")
    assert "points_to_voxel" in win._help["browser"].toHtml()
    # a name shared by a 2-D and a 3-D op resolves to the requested modality (no collision)
    if "fill_holes" in ops3d.OPS3D:
        win._help["show"]("fill_holes", "3d"); h3 = win._help["browser"].toHtml()
        win._help["show"]("fill_holes", "2d"); h2 = win._help["browser"].toHtml()
        assert h3 != h2

    # Selecting through the ACTUAL dropdown (currentTextChanged -> show_op_help) must render the
    # chosen op — not a swapped-argument fallback. Regression: the picker lambda unpacked the
    # (dim, name) entry straight into show_op_help(name, dim), swapping them, so every dropdown
    # pick showed a bogus card for an op literally named "2d"/"3d". Exercise the signal, not
    # show() directly (calling show() with correct args hid the bug).
    pick = win._help["pick"]
    pick.setCurrentText("threshold")
    ht = win._help["browser"].toHtml()
    assert "threshold" in ht, "dropdown-selecting a 2-D op must render that op's help"
    pick.setCurrentText("points_to_voxel  (3D)")
    hv = win._help["browser"].toHtml()
    assert "points_to_voxel" in hv, "dropdown-selecting a 3-D op must render that op's help"
    win._help["dialog"].close()


def test_studio_exposes_3d_operator_reference_offscreen():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    import ops3d
    from PySide6 import QtWidgets

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])  # noqa: F841
    win, _model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert hasattr(win, "_act_3d_ops"), "the '3-D Operators…' menu action is missing"
    win._act_3d_ops.trigger()                       # opens the 3-D operator reference dialog
    assert getattr(win, "_ops3d", None) is not None
    assert win._ops3d["list"].count() == len(ops3d.OPS3D), \
        "the 3-D op reference must list every ops3d operator"
    win._ops3d["show"]("points_to_voxel")           # selecting an op renders its help
    assert "points_to_voxel" in win._ops3d["browser"].toHtml()
    win._ops3d["dialog"].close()


def test_program_editor_and_help_exclude_general_tier_offscreen():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtCore, QtWidgets

    import algo
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])  # noqa: F841
    win, _model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    # the browser SHOWS the general tier (read-only) when the type switch is off (2026-11-13, S2) ...
    win._ops_fit["check"].setChecked(False)
    shown = [win._op_list.item(i).data(QtCore.Qt.UserRole) for i in range(win._op_list.count())]
    assert set(algo.algo_names()) <= set(shown)
    # ... but the code parser / autocomplete / Help picker names EXCLUDE it
    assert "gaussian" in win._op_names
    assert not (set(win._op_names) & set(algo.algo_names()))


def test_region_overlay_display_mode():
    """v18.7 P4b: 'region overlay' blends a binary region onto the source image
    (HDevelop's dev_display of a region on the current image)."""
    import numpy as np
    base = np.linspace(0, 1, 64 * 64).reshape(64, 64)          # grayscale source
    region = np.zeros((64, 64)); region[20:40, 20:40] = 1.0    # a binary region
    out = studio.apply_display(region, "region overlay", base=base)
    assert out.ndim == 3 and out.shape[:2] == (64, 64)          # RGB overlay
    inside = out[25:35, 25:35]
    assert inside[..., 0].mean() > inside[..., 2].mean()        # amber = more red than blue
    # no base -> falls back to the raw region (no crash)
    assert studio.apply_display(region, "region overlay", base=None).ndim == 2


def test_hdev_program_syntax_and_control_flow():
    """v18.7 P5: HDevelop-style program parsing — `op (a, b)`, `*`/`#` comments,
    `for N ... endfor` (loop unrolling) and `if ... else ... endif` (constant branch)."""
    names = studio.api.op_names()
    # paren syntax + terse syntax + * and # comments
    stages, errs = studio.parse_hdev_program(
        "* a comment\ngaussian (0.4, 0.5)\nsobel_mag 0.5 0.5   # inline\n", names)
    assert not errs and [s[0] for s in stages] == ["gaussian", "sobel_mag"]
    assert abs(stages[0][1] - 0.4) < 1e-6 and abs(stages[0][2] - 0.5) < 1e-6
    # for-loop unrolls the block N times
    st2, e2 = studio.parse_hdev_program("for 3\n  gaussian (0.5, 0.5)\nendfor", names)
    assert not e2 and len(st2) == 3 and all(s[0] == "gaussian" for s in st2)
    # if/else picks a branch by a constant condition
    st3, _ = studio.parse_hdev_program("if 1\n gaussian 0.5 0.5\nelse\n invert 0.5 0.5\nendif", names)
    assert [s[0] for s in st3] == ["gaussian"]
    st4, _ = studio.parse_hdev_program("if 0\n gaussian 0.5 0.5\nelse\n invert 0.5 0.5\nendif", names)
    assert [s[0] for s in st4] == ["invert"]
    # comparison condition + nested for
    st5, _ = studio.parse_hdev_program("if 2 > 1\n otsu 0.5 0.5\nendif", names)
    assert [s[0] for s in st5] == ["otsu"]
    st6, e6 = studio.parse_hdev_program("for 2\n for 2\n  invert 0.5 0.5\n endfor\nendfor", names)
    assert not e6 and len(st6) == 4
    # unsupported / malformed -> clear errors
    assert any("while" in e for e in studio.parse_hdev_program("while 1\n gaussian 0.5 0.5\nendwhile", names)[1])
    assert any("endfor" in e for e in studio.parse_hdev_program("for 3\n gaussian 0.5 0.5", names)[1])
    assert any("unknown op" in e for e in studio.parse_hdev_program("bogus_op (0.1, 0.2)", names)[1])


def test_window_actions_and_shortcuts():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    acts = win._actions
    for key in ("open_image", "save_result", "export", "remove", "fit",
                "run_all", "clear", "about"):
        assert key in acts and acts[key] is not None
    # keyboard shortcuts are actually assigned
    assert acts["open_image"].shortcut().toString() == "Ctrl+O"
    assert acts["run_all"].shortcut().toString() in ("Ctrl+Return", "Ctrl+Enter")
    # File / Edit / View / Run / Windows / Help
    # File / Edit / View / Run / Window / Tools / Help
    assert win.menuBar() is not None and len(win.menuBar().actions()) == 7
    menu_titles = [a.text() for a in win.menuBar().actions()]
    assert "&Window" in menu_titles and "&Tools" in menu_titles
    assert "&Windows" not in menu_titles         # singular per HIG, not the OS plural
    assert callable(win._flash)


def test_dockable_layout_and_program_editor():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    # every tool panel is a dockable/floatable window reachable from the Windows menu
    floatable = QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetFloatable
    for key in ("operators", "pipeline", "display", "program"):
        assert key in win._docks
        assert bool(win._docks[key].features() & floatable)
    assert isinstance(win.centralWidget(), QtWidgets.QMdiArea)     # graphics workspace
    assert callable(win._new_graphics_window) and callable(win._reset_layout)
    # multiple graphics windows can be opened (HDevelop allows several)
    n0 = len(win._graphics_windows)
    win._new_graphics_window()
    assert len(win._graphics_windows) == n0 + 1
    # the program/code editor round-trips code <-> pipeline and validates input
    prog = win._program
    prog["edit"].setPlainText("gaussian 0.4 0.5\nsobel_mag 0.5 0.5\n# a comment\notsu")
    prog["apply"]()
    win.quiesce()                                  # Apply uses the shared worker gate before a direct Program run
    assert [s[0] for s in model.stages] == ["gaussian", "sobel_mag", "otsu"]
    _stages, errs = prog["parse"]("gaussian 0.4 0.5\nbogus_op 0.1")
    assert errs and "bogus_op" in errs[0]
    # a breakpoint stops the timed run and records per-line timings
    prog["edit"].breakpoints = {2}
    prog["run"](True)
    assert set(prog["edit"].timings) == {1, 2} and prog["edit"]._exec_line == 2


def test_variables_window_lists_and_displays_stage_outputs():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    for op, a, b in (("gaussian", 0.4, 0.5), ("sobel_mag", 0.5, 0.5), ("otsu", 0.5, 0.5)):
        model.add_stage(op, a, b)
    v = win._variables
    model.step_states()                              # run first: the list/variables rebuild never computes (slice 2)
    v["refresh"]()
    # input + one row per stage, each labelled with the output sort (otsu -> region)
    labels = [v["list"].item(i).text() for i in range(v["list"].count())]
    assert v["list"].count() == 4
    assert labels[0].startswith("input") and "region" in labels[-1]
    n0 = len(win._graphics_windows)
    v["list"].setCurrentRow(3); v["display"](True)     # display a variable in a new graphics window
    assert len(win._graphics_windows) == n0 + 1


def test_i18n_from_file_and_dedicated_help_dialog():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    # localisation data comes from studio_assets/i18n.json (not hardcoded), en is the base
    assert "en" in studio.LANGUAGES and set(studio.LANGUAGES) >= {"en", "ja", "zh"}
    assert studio.TOOLTIPS_I18N, "tooltips should load from the i18n file"
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    b = win._buttons["save_result"]
    en = b.toolTip()
    win._apply_language("ja"); ja = b.toolTip()
    win._apply_language("zh"); zh = b.toolTip()
    win._apply_language("en")
    assert ja != en and zh != en and b.toolTip() == en   # switches and restores
    # op help is HTML, with a dedicated dialog + related-op / sample-load anchors
    html = studio.op_help_html("gaussian", "en", {"in_sort": "image", "out_sort": "image"})
    assert "<h2" in html and ("sample:" in html or "Load this pipeline" in html) and "op:" in html
    win._help["show"]("gaussian")
    assert win._help["dialog"].isVisible()
    # an operator with no authored file still gets a generated card (no crash)
    assert "<h2" in studio.op_help_html("percentile", "en", {"in_sort": "image", "out_sort": "image"})


def test_language_switch_preserves_filtered_operator_and_panel_selection():
    """Language-driven list rebuilds restore stable names instead of selecting row zero."""
    from PySide6 import QtCore, QtWidgets
    app = _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))

    win._search.setText("blur")
    app.processEvents()
    op_row = next(i for i in range(win._op_list.count())
                  if win._op_list.item(i).data(QtCore.Qt.UserRole) == "median")
    win._op_list.setCurrentRow(op_row)
    win._find_panel_dialog()
    panel_list = win._panel_search_dialog.findChild(QtWidgets.QListWidget)
    panel_row = next(i for i in range(panel_list.count())
                     if panel_list.item(i).data(QtCore.Qt.UserRole) == "operators")
    panel_list.setCurrentRow(panel_row)

    win._apply_language("ja")
    app.processEvents()

    assert win._op_list.currentItem().data(QtCore.Qt.UserRole) == "median"
    assert panel_list.currentItem().data(QtCore.Qt.UserRole) == "operators"


def test_clear_action_empties_pipeline():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("gaussian"); m.add_stage("otsu")
    win, model = studio.build_window(m)
    assert len(model.stages) == 2
    win._actions["clear"].trigger()
    assert model.stages == []


def test_remove_keeps_a_neighbour_selected():
    """Codex #11: after deleting a stage the operation target is kept — the neighbour
    (the stage now at the deleted index, or the new last one) is selected, so the knobs
    describe that surviving stage rather than being left with nothing selected."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("gaussian"); m.add_stage("otsu")
    win, model = studio.build_window(m)
    win._stage_list.setCurrentRow(1)                     # select the last stage (otsu)
    # 2026-11-13(初回起動の点検 M3): otsu は a も b も読まないので、生の 0..1 の欄も含めて止まる
    # (以前は生の欄だけ動かせた)。残った段(gaussian)を選ぶと動く。
    sa, sb = (r.raw for r in win._knob_rows)
    assert not sa.isEnabled() and not sb.isEnabled()
    win._actions["remove"].trigger()                     # remove it
    # neighbour (now the last, index 0) stays selected; knobs describe it
    assert win._stage_list.currentRow() == 0
    assert sa.isEnabled() and sb.isEnabled()
    assert win._knob_rows[0].slider.isEnabled()           # gaussian a (blur σ) is a live slider
    win._actions["remove"].trigger()                     # remove the last remaining stage
    # nothing left -> no selection, knobs off
    assert win._stage_list.currentRow() == -1
    assert not sa.isEnabled() and not sb.isEnabled()
    assert not win._knob_rows[0].slider.isEnabled()


def test_reset_shows_raw_image():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    import numpy as np
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("invert")                                # a visibly different single stage
    win, model = studio.build_window(m)
    win._actions["run_all"].trigger()                    # show the final (inverted) result
    _wait_studio_worker(win)
    win._actions["reset"].trigger()                      # Reset must show the RAW image
    assert win._state["view_raw"] is True
    assert np.allclose(win._state["raw"], model.result_upto(-1))   # the pre-pipeline image


def test_stage_list_drag_reorder_enabled():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert win._stage_list.dragDropMode() == QtWidgets.QAbstractItemView.InternalMove


def test_scalar_result_shows_message_not_crash():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("otsu"); m.add_stage("count_obj")        # -> region -> scalar feature
    win, model = studio.build_window(m)
    win._stage_list.setCurrentRow(1)                     # select the feature stage
    # a non-raster (scalar) result shows a message, not an image, and does not crash
    assert win._state["result"] is None


def test_palette_filter_ranking():
    labels = ["op: gaussian", "▸ Open image", "op: median", "op: gauss_deriv"]
    got = [labels[i] for i in studio.palette_filter(labels, "gauss")]
    assert "op: gaussian" in got and "op: gauss_deriv" in got
    assert "op: median" not in got                       # non-matching filtered out
    assert studio.palette_filter(labels, "") == list(range(len(labels)))  # empty -> all
    # prefix beats word-start beats bare substring
    order = studio.palette_filter(["gaussian", "a gaussian", "xgaussian"], "gauss")
    assert order[0] == 0


def test_command_palette_action_wired():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert "palette" in win._actions
    assert win._actions["palette"].shortcut().toString() == "Ctrl+P"


def test_shortcut_table_dedup_and_drop_empty():
    items = [("Open image…", "Ctrl+O"), ("About", ""),
             ("Open image…", "Ctrl+O"), ("Fit", "Ctrl+0")]
    rows = studio.shortcut_table(items)
    assert ("Open image", "Ctrl+O") in rows and ("Fit", "Ctrl+0") in rows
    assert all(sc for _, sc in rows)            # empties dropped
    assert len(rows) == 2                         # duplicate collapsed


def test_shortcuts_help_action_wired():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert "shortcuts" in win._actions
    # 2026-11-13(初回起動の点検): F1 は選んでいる op のヘルプ。ショートカットの一覧は Ctrl+F1
    assert win._actions["shortcuts"].shortcut().toString() == "Ctrl+F1"
    # 2026-11-22 統合: キーの設定が初回の枝の selected_help を help_here として採る(WIRING 1 章 / studio_keymap.ADOPTED)
    assert win._actions["help_here"].shortcut().toString() == "F1"


def test_sample_code_helper():
    import recipes
    name = recipes.names()[0]
    ops, py = studio.sample_code(name)
    assert isinstance(ops, str) and ops                      # a comma-joined ops string
    compile(py, "<sample>", "exec")                          # the Python is valid
    assert "run_pipeline" in py
    assert studio.sample_code("no such recipe") is None


def test_sample_thumb_path_helper():
    # every shipped recipe has a pre-rendered result thumbnail (input -> output PNG)
    # under studio_assets/sample_thumbs/ — regenerate with tools/gen_sample_thumbs.py
    import recipes
    for name in recipes.names():
        p = studio.sample_thumb_path(name)
        assert p is not None and os.path.exists(p), name
        assert os.path.basename(os.path.dirname(p)) == "sample_thumbs"
    assert studio.sample_thumb_path("no such recipe") is None


def test_help_op_reference_and_samples_wired():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert "op_reference" in win._actions and "samples" in win._actions
    assert win._actions["op_reference"].shortcut().toString() == "Shift+F1"


def test_step_states_robust_to_failing_stage():
    # a stage that raises must not blank the whole step summary (silent-bug fix)
    m = studio.PipelineModel(studio.demo_image(32))
    m.stages = [["gaussian", 0.5, 0.5], ["nope_op", 0.5, 0.5]]   # 2nd op unknown
    ss = m.step_states()                                          # must NOT raise
    assert len(ss) == 2
    assert ss[0]["state"]["kind"] != "error"                     # good stage still summarized
    assert ss[1]["state"]["kind"] == "error"                     # bad stage flagged
    assert "ERROR" in studio.step_summary(ss[1]["state"])


def test_problems_panel_flags_unknown_op():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    m = studio.PipelineModel(studio.demo_image(32))
    m.stages = [["gaussian", 0.5, 0.5], ["nope_op", 0.5, 0.5]]
    win, _ = studio.build_window(m)
    texts = [win._problems_list.item(i).text() for i in range(win._problems_list.count())]
    assert any("nope_op" in t for t in texts)


def test_problems_panel_clean_says_no_problems():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    m = studio.PipelineModel(studio.demo_image(32))
    m.add_stage("gaussian"); m.add_stage("otsu")
    win, _ = studio.build_window(m)
    texts = [win._problems_list.item(i).text() for i in range(win._problems_list.count())]
    assert texts == ["no problems"]


# --------------------------------------------------------------------------- #
# Regression tests for the 2026-08-14 UI review (docs/STUDIO_REVIEW_2026_08_14.md)
# --------------------------------------------------------------------------- #
def _app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _wait_studio_worker(win, timeout=10.0):
    """Wait for the asynchronous Studio completion signal before reading UI state.

    非同期 Studio worker の完了通知を受けてから UI の状態を読む。
    """
    app = _app()
    deadline = time.monotonic() + timeout
    while win._run_controller.running and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert not win._run_controller.running


def _slider_handle_amber_px(enabled):
    """Render a themed QSlider and count enabled-handle pixels (the scheme's accent colour;
    2026-11-12: the handle moved from amber — a state colour — to the accent)."""
    from PySide6 import QtWidgets, QtGui, QtCore
    app = _app()
    w = QtWidgets.QWidget()
    w.setStyleSheet(studio.THEME)
    lay = QtWidgets.QVBoxLayout(w)
    s = QtWidgets.QSlider(QtCore.Qt.Horizontal)
    s.setRange(0, 100); s.setValue(50); s.setEnabled(enabled)
    lay.addWidget(s)
    w.resize(200, 60); w.show(); app.processEvents()
    img = w.grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)
    arr = np.frombuffer(img.constBits(), np.uint8).reshape(
        img.height(), img.bytesPerLine() // 4, 4)
    import studio_theme
    h = studio_theme.PALETTES[studio_theme.DEFAULT_THEME]["accent"].lstrip("#")
    r_, g_, b_ = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    amber = ((np.abs(arr[:, :, 2].astype(int) - r_) < 12)
             & (np.abs(arr[:, :, 1].astype(int) - g_) < 12)
             & (np.abs(arr[:, :, 0].astype(int) - b_) < 12))
    w.hide()
    return int(amber.sum())


def test_disabled_slider_handle_actually_reads_disabled():
    """V2: `QSlider:disabled::handle:horizontal` never matched (Qt QSS wants the
    sub-control BEFORE the pseudo-state), so a disabled knob still painted the
    amber 'live' handle."""
    _app()
    assert "QSlider::handle:horizontal:disabled" in studio.THEME
    assert "QSlider:disabled::handle:horizontal" not in studio.THEME   # the broken form
    assert _slider_handle_amber_px(enabled=True) > 0                   # enabled: amber
    assert _slider_handle_amber_px(enabled=False) == 0                 # disabled: not amber


def test_theme_has_visible_focus_indicators():
    """C12/V1: the blanket `* { outline:none; }` erased every focus ring."""
    assert "* { outline:none; }" not in studio.THEME
    for sel in ("QPushButton:focus", "QToolButton:focus", "QListWidget:focus",
                "QComboBox:focus", "QLineEdit:focus", "QSlider::handle:horizontal:focus"):
        assert sel in studio.THEME, sel


def test_validate_pipeline_dict_rejects_malformed_payloads():
    """C11/H: a bad pipeline file must raise a readable ValueError, not IndexError."""
    good = {"fullseye_pipeline": 1, "stages": [["gaussian", 0.4, 0.5]]}
    assert studio.validate_pipeline_dict(good) == [["gaussian", 0.4, 0.5]]
    for bad in ([], {"stages": [["gaussian"]]}, {"stages": "abc"}, {"stages": [None]},
                {"nope": 1}, {"stages": [["gaussian", "x", 0.5]]},
                {"stages": [["no_such_op", 0.5, 0.5]]}, {"stages": [[7, 0.5, 0.5]]}):
        with pytest.raises(ValueError):
            studio.validate_pipeline_dict(bad)


def test_load_dict_keeps_current_pipeline_on_bad_payload():
    """H: validation happens into a temporary list -> the live pipeline survives."""
    m = studio.PipelineModel(studio.demo_image(32))
    m.add_stage("gaussian"); m.add_stage("otsu")
    before = [list(s) for s in m.stages]
    with pytest.raises(ValueError):
        m.load_dict({"stages": [["gaussian"]]})
    assert m.stages == before


def test_truncate_shortens_long_error_text():
    """C13/P9: raw backend errors must not be pasted whole into a tooltip."""
    assert studio.truncate("short") == "short"
    long = "x" * 500
    assert len(studio.truncate(long)) == 160
    assert studio.truncate(long).endswith("…")
    assert studio.truncate("a\n  b\tc") == "a b c"          # whitespace collapsed


def test_failing_stage_tooltip_is_truncated():
    _app()
    m = studio.PipelineModel(studio.demo_image(32))
    m.stages = [["gaussian", .5, .5], ["nope_" + "x" * 400, .5, .5]]
    win, _ = studio.build_window(m)
    m.step_states()                                  # run first: the list rebuild itself never computes (slice 2)
    win._refresh_stage_list()
    assert len(win._stage_list.item(1).toolTip()) < 200
    assert all(len(win._problems_list.item(i).text()) < 220
               for i in range(win._problems_list.count()))


def test_knob_tick_costs_one_pipeline_evaluation():
    """C2: a knob tick used to run step_states() (every prefix, O(n^2)) plus two
    renders. It must now cost exactly one evaluation, with the summaries debounced."""
    _app()
    m = studio.PipelineModel(studio.demo_image(48))
    for _ in range(6):
        m.add_stage("gaussian")
    win, model = studio.build_window(m)
    win._stage_list.setCurrentRow(3)
    calls = {"n": 0}
    orig = model.result_upto
    model.result_upto = lambda i: (calls.__setitem__("n", calls["n"] + 1), orig(i))[1]
    sa, sb = win._knob_sliders
    sa.setValue(sa.value() + 7)
    assert calls["n"] == 1, "expected 1 pipeline evaluation per knob tick, got %d" % calls["n"]
    # the slider spans gaussian's DISPLAYED σ range (param_specs); map its position back
    # 2026-11-13(L6): スライダの値は、同じ目盛り・同じ表示になる最短の小数で持つ(コードに 0.8466666666666667 と出ない)
    ka = win._knob_rows[0]
    assert model.stages[3][1] == ka.short_knob(ka.pos_to_knob(sa.value()))
    assert model.stages[3][1] == pytest.approx(ka.pos_to_knob(sa.value()), abs=0.005)
    assert win._state["dirty"] is True
    # the debounce timer carries the (expensive) per-stage summary refresh
    assert win._knob_timer.isActive()
    win._knob_timer.stop()


def test_dev_update_gates_and_resumes_display():
    """HDevelop dev_update_{window,var,pc,time}: turning updates off suppresses the
    auto-refresh (the display cost), turning them back on refreshes to the current
    state (as HDevelop updates when execution stops). Backs View > Display updates and
    the script ops dev_update_off/on."""
    _app()
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("gaussian"); m.add_stage("otsu")
    win, model = studio.build_window(m)
    win._stage_list.setCurrentRow(0)
    st = win._state
    sa, _sb = win._knob_sliders

    # window ON (default): a knob tick renders
    n0 = st["renders"]
    sa.setValue(sa.value() + 5)
    assert st["renders"] > n0
    win._knob_timer.stop()

    # window OFF: the same edit still updates the model but does NOT render
    win._set_dev_update("window", False)
    assert st["dev_update"]["window"] is False
    assert win._dev_update_actions["window"].isChecked() is False
    n1 = st["renders"]
    a_before = model.stages[0][1]
    sa.setValue(sa.value() + 5)
    win._knob_timer.stop()
    assert st["renders"] == n1                       # display frozen
    assert model.stages[0][1] != a_before            # the edit itself still happened

    # turning it back on refreshes to the current state exactly once
    win._set_dev_update("window", True)
    assert st["renders"] == n1 + 1
    assert win._dev_update_actions["window"].isChecked() is True

    # 'all' toggles every flag and the toolbar mirror
    win._set_dev_update("all", False)
    assert all(v is False for v in st["dev_update"].values())
    assert win._dev_update_actions["_toolbar"].isChecked() is False
    assert win._dev_update_actions["pc"].isChecked() is False
    assert win._update_label.text() != ""            # a frozen display is surfaced, not silent
    win._set_dev_update("all", True)
    assert all(v is True for v in st["dev_update"].values())
    assert win._dev_update_actions["_toolbar"].isChecked() is True
    assert win._update_label.text() == ""            # cleared when everything auto-updates


def test_dev_directives_recognized_excluded_and_extracted():
    """HDevelop dev_* display directives in a Program are recognized (not 'unknown op'),
    excluded from the pipeline stages, and extractable in source order; an unsupported
    dev_ op is an honest error."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    parse = win._program["parse"]
    stages, errs = parse("dev_update_off ()\ngaussian (0.5, 0.5)\n"
                         "dev_set_part (0, 0, 20, 20)\ndev_update_on ()")
    assert not errs
    assert [s[0] for s in stages] == ["gaussian"]          # dev_* are directives, not stages
    _s, e2 = parse("dev_bogus ('x')")
    assert any("unsupported dev_" in x for x in e2)
    dirs = studio.extract_dev_directives(
        "dev_update_window ('off')\ngaussian 0.5 0.5\ndev_set_part (1, 2, 30, 40)")
    assert dirs == [("dev_update_window", ["off"]), ("dev_set_part", [1.0, 2.0, 30.0, 40.0])]


def test_apply_program_applies_dev_update_directives():
    """A Program's dev_update_off/on set the session display flags on apply."""
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._program["edit"].setPlainText("dev_update_off ()\ngaussian (0.5, 0.5)")
    win._program["apply"]()
    assert [s[0] for s in model.stages] == ["gaussian"]
    assert all(v is False for v in win._state["dev_update"].values())    # dev_update_off applied
    win._program["edit"].setPlainText("dev_update_on ()\ngaussian (0.5, 0.5)")
    win._program["apply"]()
    assert all(v is True for v in win._state["dev_update"].values())


def test_dev_set_part_zooms_current_view():
    """dev_set_part(Row1,Col1,Row2,Col2) fits the current view to that image part;
    a smaller part zooms in further; a negative value fits the whole image."""
    from PySide6 import QtGui
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(64)))
    view = win._current_view()
    view.set_pixmap(QtGui.QPixmap(64, 64))                 # deterministic content
    win._set_part(0, 0, 63, 63)
    m_full = view.transform().m11()
    win._set_part(0, 0, 8, 8)                              # small part -> more zoom
    m_zoom = view.transform().m11()
    assert m_zoom > m_full
    win._set_part(-1, -1, -1, -1)                          # fit whole, must not crash
    assert view.transform().m11() == pytest.approx(m_full, rel=0.05)


def test_dev_set_lut_and_clear_window_directives():
    """dev_set_lut(name) maps a HALCON LUT name to a Studio display mode (only known
    ones are honoured); dev_clear_window() clears the current graphics window."""
    from PySide6 import QtGui
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._apply_dev_directives("dev_set_lut ('jet')")
    assert win._display_actions["jet"].isChecked()
    prev = next(m for m, a in win._display_actions.items() if a.isChecked())
    win._apply_dev_directives("dev_set_lut ('temperature_no_such')")     # unknown -> no-op
    assert next(m for m, a in win._display_actions.items() if a.isChecked()) == prev
    view = win._current_view()
    view.set_pixmap(QtGui.QPixmap(16, 16))
    assert not view._item.pixmap().isNull()
    win._apply_dev_directives("dev_clear_window ()")
    assert view._item.pixmap().isNull()


@pytest.fixture(autouse=True)
def _hermetic_qsettings(tmp_path, monkeypatch):
    """Point QSettings at a throwaway INI: without this, offscreen tests write the USER'S
    real registry (measured residue: Fullseye/Studio/system/operator_timeout_ms=300) and a
    later real Studio start restores a timeout nobody chose."""
    # ★`setDefaultFormat` は引数なしコンストラクタにしか効かず、Studio の
    # `QSettings("Fullseye", "Studio")` はレジストリ固定だった —— この fixture は
    # 何も隔離していなかった(2026-09-05、レジストリに pytest のパスが残っていた)。
    # 本体側の入口 `studio._settings()` を環境変数で ini に向ける。
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio_settings.ini"))
    yield


def test_system_settings_get_set_persist_and_fail_closed():
    """HALCON set_system-style config: thread_num applies to OpenCV, operator_timeout
    is stored, an unknown parameter is fail-closed, and the settings persist."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    import cv2
    win._set_system_param("thread_num", 3)
    assert cv2.getNumThreads() == 3
    assert win._get_system_param("thread_num") == 3
    assert win._set_system_param("operator_timeout", 250) == 250
    assert win._get_system_param("operator_timeout") == 250
    assert win._state["system"]["operator_timeout_ms"] == 250
    assert win._get_system_param("check") == "on"          # runtime is fail-closed
    with pytest.raises(ValueError):
        win._set_system_param("operator_timeout", -1)
    with pytest.raises(ValueError):                        # unknown name -> fail-closed
        win._set_system_param("bogus_param", 1)
    with pytest.raises(ValueError):
        win._get_system_param("bogus_param")
    # persistence: a fresh window restores the stored timeout (redirected to a temp INI by the fixture)
    win2, _ = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    assert win2._get_system_param("operator_timeout") == 250


def test_system_settings_dialog_constructs_headless():
    """Tools > System settings builds without blocking (exec stubbed to Cancel)."""
    from PySide6 import QtWidgets
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    orig = QtWidgets.QDialog.exec
    QtWidgets.QDialog.exec = lambda self: QtWidgets.QDialog.Rejected
    try:
        win._open_system_settings()
    finally:
        QtWidgets.QDialog.exec = orig
    assert win._system_dialog is not None
    assert win._act_system_settings.text().startswith("System settings")


def test_set_system_program_directive():
    """HALCON set_system(param, value) in a Program is a config directive (not a
    pipeline stage) and applies the setting."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    stages, errs = win._program["parse"]("set_system ('thread_num', 2)\ngaussian (0.5, 0.5)")
    assert not errs
    assert [s[0] for s in stages] == ["gaussian"]         # set_system is a directive, not a stage
    win._apply_dev_directives("set_system ('operator_timeout', 300)")
    assert win._get_system_param("operator_timeout") == 300
    assert studio.extract_dev_directives("set_system ('thread_num', 4)") == \
        [("set_system", ["thread_num", 4.0])]


def test_dev_region_draw_style_directives():
    """dev_set_draw / dev_set_color / dev_set_line_width change how a region result is
    drawn in the 'region overlay' display mode (HDevelop visualization ops)."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._apply_dev_directives(
        "dev_set_draw ('margin')\ndev_set_color ('red')\ndev_set_line_width (3)")
    d = win._state["draw"]
    assert d["mode"] == "margin"
    assert d["color"] == (1.0, 0.0, 0.0)
    assert d["line_width"] == 3
    win._apply_dev_directives("dev_set_draw ('fill')")
    assert win._state["draw"]["mode"] == "fill"


def test_apply_display_region_margin_vs_fill():
    """apply_display colours fewer pixels for a 'margin' region (boundary only) than a
    'fill' region, and both are non-empty."""
    base = np.zeros((40, 40), float)
    reg = np.zeros((40, 40), float); reg[10:30, 10:30] = 1.0        # a 20x20 filled square
    fill = studio.apply_display(reg, "region overlay", base=base,
                                draw={"mode": "fill", "color": (1, 0, 0), "alpha": 0.5})
    margin = studio.apply_display(reg, "region overlay", base=base,
                                  draw={"mode": "margin", "color": (1, 0, 0), "alpha": 0.5,
                                        "line_width": 1})
    n_fill = int((fill[..., 0] > 0.1).sum())
    n_margin = int((margin[..., 0] > 0.1).sum())
    assert 0 < n_margin < n_fill


def test_dev_disp_text_annotation():
    """dev_disp_text adds text annotations to the current window; a fresh render (or
    dev_clear_window) clears them, and it is a directive, not a pipeline stage."""
    from PySide6 import QtGui
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    view = win._current_view()
    view.set_pixmap(QtGui.QPixmap(48, 48))
    win._apply_text_directives("dev_disp_text ('OK', 5, 10)\ndev_disp_text ('pass')")
    assert len(view._text_items) == 2
    view.set_pixmap(QtGui.QPixmap(48, 48))                  # a fresh render clears stale text
    assert len(view._text_items) == 0
    stages, errs = win._program["parse"]("gaussian (0.5, 0.5)\ndev_disp_text ('hi', 2, 2)")
    assert not errs and [s[0] for s in stages] == ["gaussian"]   # directive, not a stage
    win._disp_text(3, 3, "x")
    assert len(view._text_items) == 1
    view.clear()
    assert len(view._text_items) == 0


def test_region_style_menu_syncs_with_draw_state():
    """View > Region style checkmarks track state['draw'] (set from menu or directive)."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    assert win._draw_mode_actions["fill"].isChecked()          # default
    win._set_draw_style(mode="margin", color=(0.0, 1.0, 0.0))
    assert win._draw_mode_actions["margin"].isChecked()
    assert win._draw_color_actions["green"].isChecked()
    assert win._state["draw"]["mode"] == "margin"


def test_sample_images_and_dev_visual_demo():
    """The collected license-clean sample images load, and the dev_* visualization
    demo loads a real image + a Program that actually USES the dev_* ops."""
    import sample_images
    assert "coins" in sample_images.names() and "blobs" in sample_images.names()
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    win._load_sample_image("blobs")
    assert model.image is not None and model.image.shape[:2] == (256, 256)
    win._load_visual_demo()
    assert [s[0] for s in model.stages] == ["gaussian", "otsu"]     # dev_* are directives
    assert win._state["draw"]["mode"] == "margin"                   # dev_set_draw applied
    assert win._state["draw"]["color"] == (0.0, 1.0, 1.0)           # dev_set_color('cyan')


def test_mutations_render_exactly_once():
    """C3: refresh_stage_list() used to re-select the row with signals unblocked,
    so every edit rendered twice (currentRowChanged + the caller's show_result)."""
    _app()
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("gaussian"); m.add_stage("invert"); m.add_stage("otsu")
    win, model = studio.build_window(m)
    win._stage_list.setCurrentRow(1)
    for label, act in (("move_up", "move_up"), ("move_down", "move_down")):
        win._state["renders"] = 0
        win._actions[act].trigger()
        assert win._state["renders"] == 1, "%s rendered %d times" % (label, win._state["renders"])
    win._state["renders"] = 0
    win._actions["remove"].trigger()
    assert win._state["renders"] == 1


def test_actions_track_selection_and_result():
    """C7: Remove/Up/Down need a selected stage; Save-result/3D need a raster."""
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    for key in ("remove", "move_up", "move_down"):
        assert not win._actions[key].isEnabled()            # empty pipeline, no selection
    assert not win._buttons["remove"].isEnabled()
    assert not win._actions["export"].isEnabled()           # nothing to export
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("gaussian"); m.add_stage("invert")
    win, model = studio.build_window(m)
    win._stage_list.setCurrentRow(0)
    assert win._actions["remove"].isEnabled()
    assert not win._actions["move_up"].isEnabled()          # already first
    assert win._actions["move_down"].isEnabled()
    win._stage_list.setCurrentRow(1)
    assert win._actions["move_up"].isEnabled()
    assert not win._actions["move_down"].isEnabled()        # already last
    assert win._actions["save_result"].isEnabled()          # a raster result is displayed
    assert win._buttons["surface_3d"].isEnabled()


def test_scalar_result_disables_save_and_3d():
    """C7: a scalar feature is not saveable/3D-able -> those must go dim."""
    _app()
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("otsu"); m.add_stage("count_obj")
    win, _ = studio.build_window(m)
    win._stage_list.setCurrentRow(1)
    assert win._state["result"] is None
    assert not win._actions["save_result"].isEnabled()
    assert not win._actions["surface_3d"].isEnabled()


def test_editing_shortcuts_are_scoped_to_the_pipeline_list():
    """C8/P10: Ctrl+Up / Ctrl+Down were WindowShortcut and fired while the user
    was typing in the operator search box (a QLineEdit does not claim them)."""
    from PySide6 import QtCore
    _app()
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("gaussian"); m.add_stage("otsu")
    win, model = studio.build_window(m)
    scoped = win._stage_list.actions()
    for key in ("remove", "move_up", "move_down", "step", "reset"):
        act = win._actions[key]
        assert act.shortcutContext() == QtCore.Qt.WidgetWithChildrenShortcut, key
        assert act in scoped, key
    # global (menu/toolbar) actions keep window scope
    for key in ("open_image", "save_result", "export", "clear", "palette", "run_all"):
        assert win._actions[key].shortcutContext() == QtCore.Qt.WindowShortcut, key
    # the action is still owned by its menu (menu entry unchanged) as well as by
    # the pipeline list, and still works when triggered directly
    assoc = {type(o).__name__ for o in win._actions["remove"].associatedObjects()}
    assert "QMenu" in assoc and "QListWidget" in assoc, assoc
    win._stage_list.setCurrentRow(1)
    win._actions["remove"].trigger()
    assert model.ops_string() == "gaussian"


def test_command_palette_runs_the_command_once():
    """C9/P11: a double-click emits BOTH itemDoubleClicked and itemActivated; both
    were wired to run_sel(), so the chosen command ran twice."""
    from PySide6 import QtWidgets
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    orig_exec = QtWidgets.QDialog.exec
    QtWidgets.QDialog.exec = lambda self: None          # open the palette non-modally
    try:
        win._actions["palette"].trigger()
    finally:
        QtWidgets.QDialog.exec = orig_exec
    pal = win._palette
    pal["edit"].setText("op: gaussian")
    lst = pal["list"]
    assert lst.count() >= 1
    lst.setCurrentRow(0)
    before = len(model.stages)
    lst.itemDoubleClicked.emit(lst.item(0))             # what one real double-click
    lst.itemActivated.emit(lst.item(0))                 # delivers to the widget
    pal["run"]()                                        # and an extra explicit run
    assert len(model.stages) == before + 1
    assert pal["state"]["ran"] is True


def test_dirty_flag_and_confirm_before_destructive_replace():
    """C6/P4: clearing / loading over an edited pipeline used to discard it silently."""
    _app()
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("gaussian"); m.add_stage("otsu")
    win, model = studio.build_window(m)
    assert win._state["dirty"] is False                 # freshly built == clean
    assert win._confirm_discard("x") is True            # nothing to lose -> no prompt
    win._stage_list.setCurrentRow(0)
    win._actions["move_down"].trigger()                 # a mutation
    assert win._state["dirty"] is True

    asked = []
    orig = studio.CONFIRM_HOOK
    studio.CONFIRM_HOOK = lambda parent, title, text: (asked.append(title), False)[1]
    try:
        win._actions["clear"].trigger()                 # user says "cancel"
        assert asked, "no confirmation was requested"
        assert len(model.stages) == 2, "pipeline was cleared despite cancelling"
        studio.CONFIRM_HOOK = lambda parent, title, text: True
        win._actions["clear"].trigger()                 # user says "discard"
        assert model.stages == []
    finally:
        studio.CONFIRM_HOOK = orig


def test_close_event_is_vetoed_while_dirty():
    """C6/P4: closing the window with unsaved edits must ask first."""
    from PySide6 import QtGui, QtWidgets
    _app()
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("gaussian"); m.add_stage("otsu")
    win, model = studio.build_window(m)
    win._stage_list.setCurrentRow(0)
    win._actions["move_down"].trigger()
    orig = studio.CONFIRM_HOOK
    studio.CONFIRM_HOOK = lambda parent, title, text: False      # "cancel"
    try:
        ev = QtGui.QCloseEvent(); ev.accept()
        QtWidgets.QApplication.sendEvent(win, ev)
        assert not ev.isAccepted(), "close was not vetoed while dirty"
        studio.CONFIRM_HOOK = lambda parent, title, text: True   # "discard"
        ev = QtGui.QCloseEvent(); ev.accept()
        QtWidgets.QApplication.sendEvent(win, ev)
        assert ev.isAccepted()
    finally:
        studio.CONFIRM_HOOK = orig


def test_file_io_errors_are_reported_not_raised(tmp_path, monkeypatch):
    """C5/P5: a missing image / malformed JSON / unwritable path must not crash."""
    from PySide6 import QtWidgets
    _app()
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("gaussian")
    win, model = studio.build_window(m)
    errs = win._state["errors"]
    monkeypatch.setattr(studio, "ERROR_HOOK", lambda *a: None)   # no modal in tests

    missing = str(tmp_path / "no_such.png")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: (missing, "")))
    win._actions["open_image"].trigger()                          # must not raise
    assert errs and "Could not open image" in errs[-1][0]

    bad = tmp_path / "bad.json"
    bad.write_text("{ this is not json", encoding="utf-8")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: (str(bad), "")))
    win._actions["open_pipeline"].trigger()
    assert "Could not open pipeline" in errs[-1][0]
    assert model.ops_string() == "gaussian"                       # pipeline intact

    schema = tmp_path / "schema.json"
    schema.write_text('{"stages": [["gaussian"]]}', encoding="utf-8")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: (str(schema), "")))
    win._actions["open_pipeline"].trigger()
    assert "Could not open pipeline" in errs[-1][0]
    assert model.ops_string() == "gaussian"

    # imgio.save() delegates to cv2.imwrite(), which returns False rather than
    # raising on a bad path, so force a real exception to exercise the wrapper.
    out_png = str(tmp_path / "out.png")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (out_png, "")))
    monkeypatch.setattr(studio.imgio, "save",
                        lambda p, a: (_ for _ in ()).throw(OSError("disk on fire")))
    win._stage_list.setCurrentRow(0)
    assert win._state["result"] is not None
    win._actions["save_result"].trigger()
    assert "Could not save result" in errs[-1][0]

    # save_pipeline uses open()/json directly, which does raise on a missing dir

    unpipe = str(tmp_path / "nope_dir" / "p.json")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (unpipe, "")))
    win._actions["save_pipeline"].trigger()
    assert "Could not save pipeline" in errs[-1][0]


def test_save_pipeline_clears_the_dirty_flag(tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    _app()
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("gaussian"); m.add_stage("otsu")
    win, model = studio.build_window(m)
    win._stage_list.setCurrentRow(0)
    win._actions["move_down"].trigger()
    assert win._state["dirty"] is True
    out = tmp_path / "pipe.json"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(out), "")))
    win._actions["save_pipeline"].trigger()
    assert win._state["dirty"] is False
    assert studio.validate_pipeline_dict(json.loads(out.read_text(encoding="utf-8"))) == model.stages


def test_perception_error_reaches_problems_and_inspector():
    """C15: a perception failure was only a 6-second status-bar flash."""
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._perception["run"]()                        # no frame B loaded -> ValueError
    texts = [win._problems_list.item(i).text() for i in range(win._problems_list.count())]
    assert any("perception" in t for t in texts), texts
    assert "perception failed" in win._inspector.toPlainText()
    # a successful run clears it again
    from scipy import ndimage
    a = model.image
    win._perception["model"].set_frame_b(ndimage.shift(a, (0.0, 2.0), order=1, mode="nearest"))
    win._perception["mode"].setCurrentText("optical flow")
    win._perception["run"]()
    texts = [win._problems_list.item(i).text() for i in range(win._problems_list.count())]
    assert not any("perception" in t for t in texts), texts


def test_show_result_survives_a_display_failure(monkeypatch):
    """C4: only the pipeline call was guarded — inspect/display/histogram ran
    unguarded on backend output and could escape the Qt callback."""
    _app()
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("gaussian")
    win, model = studio.build_window(m)
    monkeypatch.setattr(studio, "ERROR_HOOK", lambda *a: None)
    monkeypatch.setattr(studio, "apply_display",
                        lambda v, mode: (_ for _ in ()).throw(ValueError("boom in display")))
    win._stage_list.setCurrentRow(-1)
    win._stage_list.setCurrentRow(0)                 # must not raise out of the slot
    assert any("Display error" in t for t, _ in win._state["errors"])
    assert "display error" in win._inspector.toPlainText()


def test_primary_controls_have_accessible_names():
    """C13/P8: screen readers had nothing but the (often empty) visual label."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    sa, sb = win._knob_sliders
    assert sa.accessibleName() and sb.accessibleName()
    assert win._stage_list.accessibleName() and win._problems_list.accessibleName()
    for b in win._buttons.values():
        assert b.accessibleName(), b.text()


def test_drag_reorder_keeps_model_in_step_with_the_view():
    """C10/P3: the reviewers called the UserRole remap race-prone. Exercise the
    exact call QListWidget.dropEvent makes (model().moveRow) for every single-row
    move and assert the model order always equals the visible order."""
    from PySide6 import QtCore
    _app()
    ops = ["gaussian", "invert", "sobel_amp", "otsu", "median"]
    bad = []
    for src in range(len(ops)):
        for dst in range(len(ops) + 1):
            m = studio.PipelineModel(studio.demo_image(32))
            for op in ops:
                m.add_stage(op)
            win, model = studio.build_window(m)
            sl = win._stage_list
            sl.setCurrentRow(src)
            if not sl.model().moveRow(QtCore.QModelIndex(), src, QtCore.QModelIndex(), dst):
                continue
            visual = ",".join(sl.item(r).text().split(". ")[1].split(" (")[0]
                              for r in range(sl.count()))
            if visual != model.ops_string():
                bad.append((src, dst, visual, model.ops_string()))
    assert not bad, bad


def test_layout_presets_save_apply_delete():
    """v18.6 window freedom: named layout presets round-trip (save -> apply -> delete)
    and the Windows ▸ Layouts menu rebuilds to expose saved presets."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert callable(win._save_layout_preset) and callable(win._apply_layout_preset)
    assert win._save_layout_preset("wide-graphics") is True
    assert "wide-graphics" in win._preset_store
    # a blank name is rejected; unknown names apply/delete to False (no crash)
    assert win._save_layout_preset("   ") is False
    assert win._apply_layout_preset("wide-graphics") is True
    assert win._apply_layout_preset("nope") is False
    # the Layouts menu rebuilt without error and exposes the saved preset as flat
    # apply/delete actions (built-ins are always present too)
    texts = [a.text() for a in win._layouts_menu.actions()]
    assert "Balanced (default)" in texts and "Save current layout as…" in texts
    assert "Apply layout: wide-graphics" in texts
    assert "Delete layout: wide-graphics" in texts
    assert win._delete_layout_preset("wide-graphics") is True
    assert "Apply layout: wide-graphics" not in [a.text() for a in win._layouts_menu.actions()]
    assert "wide-graphics" not in win._preset_store
    assert win._delete_layout_preset("wide-graphics") is False


def test_builtin_layout_arrangements():
    """Built-in layouts deterministically arrange the tool docks (hide/show state is
    independent of top-level visibility, so it is assertable offscreen)."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._apply_builtin_layout("Graphics focus")
    assert win._docks["operators"].isHidden() and win._docks["display"].isHidden()
    assert not win._docks["pipeline"].isHidden()
    win._apply_builtin_layout("Code focus")
    assert win._docks["operators"].isHidden() and not win._docks["program"].isHidden()
    win._apply_builtin_layout("Balanced (default)")
    assert not any(win._docks[k].isHidden()
                   for k in ("operators", "pipeline", "display", "program", "variables"))


def test_detach_and_reattach_graphics_window():
    """A *non-primary* graphics window can be popped OUT of the MDI workspace into an
    independent top-level window and returned. The primary (resident) window refuses
    to detach — it hosts the always-present view + the global controls."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    n_sub0 = len(win._graphics_windows)
    assert n_sub0 >= 1 and not win._detached_graphics
    # the resident primary window cannot be detached (that would take the global
    # Load/Demo/Save/Zoom controls out of the workspace and could destroy them)
    assert win._detach_graphics(win._primary_gsub) is None
    assert len(win._graphics_windows) == n_sub0 and not win._detached_graphics
    # a second, disposable graphics window detaches and reattaches cleanly
    sub2 = win._new_graphics_window()
    n_sub1 = len(win._graphics_windows)
    assert n_sub1 == n_sub0 + 1
    top = win._detach_graphics(sub2)
    assert top is not None and top.isWindow()               # a real independent window
    assert len(win._detached_graphics) == 1
    assert len(win._graphics_windows) == n_sub1 - 1
    sub = win._reattach_graphics()
    assert sub is not None and not win._detached_graphics
    assert len(win._graphics_windows) == n_sub1
    # reattaching with nothing detached is a safe no-op
    assert win._reattach_graphics() is None


def test_primary_graphics_window_is_resident_and_uncloseable():
    """The primary graphics sub-window is the HDevelop-style resident window: closing
    it (its close button / system menu / Ctrl+W all route through a Close event) is
    vetoed so the image view + global controls are never destroyed."""
    from PySide6 import QtGui, QtWidgets
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    gsub = win._primary_gsub
    assert gsub.widget().objectName() == "graphics_primary"
    # a Close request must be ignored and the window must stay in the MDI
    ev = QtGui.QCloseEvent()
    QtWidgets.QApplication.sendEvent(gsub, ev)
    assert not ev.isAccepted(), "primary graphics window close was not vetoed"
    assert gsub in win._mdi.subWindowList()
    # calling close() likewise leaves it open
    assert gsub.close() is False
    assert gsub in win._mdi.subWindowList()


def test_secondary_graphics_close_releases_qt_objects_and_tracking():
    """A normal close deletes each secondary subwindow, view, and strip-ledger entry."""
    import shiboken6
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    closed = [win._new_graphics_window(title="close-%d" % i) for i in range(12)]
    assert all(closed)
    views = [sub.widget() for sub in closed]
    for sub in closed:
        sub.close()
    _app().processEvents()

    assert len(win._graphics_windows) == 1
    assert all(not shiboken6.isValid(sub) for sub in closed)
    assert all(not shiboken6.isValid(view) for view in views)
    assert all(entry["shape"] not in views
               for entry in win._panels["strips"])


def test_update_actions_survives_a_deleted_control():
    """A queued action-sync must not raise if one of the tracked controls' C++ object
    was torn down (a graphics window closing can destroy an embedded button)."""
    import shiboken6
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    b = win._buttons["save_result"]
    # force the C++ object away, mimicking a torn-down window's child button
    shiboken6.delete(b)
    assert not shiboken6.isValid(b)
    win._update_actions()                     # must not raise despite the dead button


def test_function_key_shortcuts_step_from_any_panel():
    """F5 / F6 / Shift+F5 drive run-all / step / reset like a debugger, and fire even
    when a non-pipeline widget (here the Program editor) holds focus — unlike the
    Ctrl+Arrow keys which are scoped to the pipeline list."""
    from PySide6 import QtCore, QtGui, QtWidgets
    from PySide6.QtTest import QTest
    _app()
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("gaussian"); m.add_stage("otsu"); m.add_stage("sobel_mag")
    win, model = studio.build_window(m)
    win.show(); QtWidgets.QApplication.processEvents()
    assert win._actions["dbg_step"].shortcut() == QtGui.QKeySequence("F6")
    assert win._actions["dbg_run"].shortcut() == QtGui.QKeySequence("F5")
    assert win._actions["dbg_reset"].shortcut() == QtGui.QKeySequence("Shift+F5")
    # focus a NON-pipeline widget to prove the key works window-wide
    editor = win._program["edit"]
    editor.setFocus(); QtWidgets.QApplication.processEvents()
    win._stage_list.setCurrentRow(-1)
    QTest.keyClick(editor, QtCore.Qt.Key_F6); QtWidgets.QApplication.processEvents()
    assert win._stage_list.currentRow() == 0, "F6 did not step to stage 1"
    QTest.keyClick(editor, QtCore.Qt.Key_F6); QtWidgets.QApplication.processEvents()
    assert win._stage_list.currentRow() == 1, "F6 did not step to stage 2"
    QTest.keyClick(editor, QtCore.Qt.Key_F5); QtWidgets.QApplication.processEvents()
    assert win._stage_list.currentRow() == len(model.stages) - 1, "F5 did not run all"


def test_current_graphics_window_model():
    """HDevelop current-window model: a variable "current" display and Run once target
    the CURRENT graphics window (not always a fresh one), handles are stable + rising,
    and the current pointer follows freshly-opened windows and heals to the primary."""
    _app()
    m = studio.PipelineModel(studio.demo_image(48))
    m.add_stage("gaussian"); m.add_stage("otsu")
    from PySide6 import QtCore
    win, model = studio.build_window(m)
    # this test picks ops regardless of the previous stage's output (Run once on the raw image /
    # insertion mechanics): switch the browser's type filter (018, default on) off
    win._ops_fit["check"].setChecked(False)
    disp = win._variables["display"]; lst = win._variables["list"]
    win._variables["refresh"](); lst.setCurrentRow(1)          # an iconic variable
    # current defaults to the resident primary window (handle 1)
    assert win._current_gfx is win._primary_gsub and win._current_handle() == 1
    g0 = len(win._graphics_windows)
    disp("current")                                            # → current window, no new window
    assert len(win._graphics_windows) == g0
    # opening a window makes it current with a fresh, higher handle
    sub2 = win._new_graphics_window()
    assert win._current_gfx is sub2 and win._current_handle() == 2
    g1 = len(win._graphics_windows)
    disp("current")                                            # reuses the secondary window
    assert len(win._graphics_windows) == g1
    # Run once reuses the current (secondary) window instead of spawning one
    ol = win._op_list
    idx = next(i for i in range(ol.count()) if ol.item(i).data(QtCore.Qt.UserRole) == "gaussian")
    ol.setCurrentRow(idx)
    win._run_op_once()
    assert len(win._graphics_windows) == g1
    # back on the primary, Run once opens a fresh scratch window (never clobbers the result)
    win._set_current_gfx(win._primary_gsub)
    assert win._current_handle() == 1
    win._run_op_once()
    assert len(win._graphics_windows) == g1 + 1
    # explicit "new" always opens a window
    disp("new")
    assert len(win._graphics_windows) == g1 + 2
    # legacy booleans still work (True→new, False→main view = no new window)
    g2 = len(win._graphics_windows)
    disp(False)
    assert len(win._graphics_windows) == g2


def test_default_layout_is_image_dominant():
    """v18.8 (user-directed): the image (central MDI) is the largest surface and the
    Program panel is the second; op selection + Variables/Objects are compact panels.
    Every tool dock sits in the RIGHT column so the image keeps the whole left+centre,
    Program is its own (tall) panel, and the op/var panels are tabbed together (short)."""
    from PySide6 import QtCore, QtWidgets
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert isinstance(win.centralWidget(), QtWidgets.QMdiArea)          # image workspace is central
    # Program (code) = wide bottom strip; Operators = compact right column
    assert win.dockWidgetArea(win._docks["program"]) == QtCore.Qt.BottomDockWidgetArea
    assert win.dockWidgetArea(win._docks["operators"]) == QtCore.Qt.RightDockWidgetArea
    assert not win._docks["program"].isHidden()
    # 2026-11-13 (stage 2): the image and the code are the principals; EVERY other panel starts
    # hidden and comes from the panel bar (one always-visible icon button each). This replaces the
    # 2026-11-12 exception (P-15: the Pipeline · Parameters tab shown from the first launch so a
    # first-time user finds the knobs) -- the knobs are now one click away on the bar instead.
    for key in ("operators", "variables", "pipeline", "display"):
        assert win.dockWidgetArea(win._docks[key]) == QtCore.Qt.RightDockWidgetArea, key
        assert win._docks[key].isHidden(), "%s should start hidden (on the panel bar)" % key
        assert win._panels["buttons"][key].toolTip().startswith(win._docks[key].windowTitle())
    assert len(win._panels["buttons"]) == len(win._docks) == 8          # + the Project dock (integration)
    # each on-demand panel has a toggle action (toolbar + Window ▸ Panels) to bring it back
    for key in ("variables", "pipeline", "display"):
        assert win._docks[key].toggleViewAction() is not None


def test_operator_arg_labels_reflect_selected_op():
    """v18.8 P2b': the a/b knob labels name each argument's role for the selected op,
    a knob the op curates as unused is disabled, and an un-curated op keeps generic
    (never-falsely-unused) labels — so the user can judge what a/b do before setting them."""
    from PySide6 import QtCore
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    ol = win._op_list
    lbl_a, lbl_b = win._op_arg_labels
    sa, sb = win._op_arg_spins

    def select(op):
        idx = next(i for i in range(ol.count()) if ol.item(i).data(QtCore.Qt.UserRole) == op)
        ol.setCurrentRow(idx)

    select("gaussian")                     # a = blur amount (named), b = border handling (it does change the edges)
    assert "a ·" in lbl_a.text() and lbl_a.text() != "a"
    assert lbl_b.text().startswith("b · border handling") and sb.isEnabled() and sa.isEnabled()
    select("bilateral")                    # both used + named + enabled
    assert "a ·" in lbl_a.text() and "b ·" in lbl_b.text()
    assert sa.isEnabled() and sb.isEnabled()
    select("otsu")                         # curated as both-unused
    assert lbl_a.text() == "a (–)" and lbl_b.text() == "b (–)"
    assert not sa.isEnabled() and not sb.isEnabled()
    # an un-curated op keeps the plain letters and both knobs enabled (one with no knob spec either:
    # 2026-11-13 the list starts from the staples, and sobel_amp now has a source-checked "unused" spec)
    import param_specs
    noncur = next(ol.item(i).data(QtCore.Qt.UserRole) for i in range(ol.count())
                  if ol.item(i).data(QtCore.Qt.UserRole) not in studio._ARG_ROLES
                  and all(param_specs.is_generic(param_specs.spec_for(ol.item(i).data(QtCore.Qt.UserRole))[k])
                          for k in "ab"))
    select(noncur)
    assert lbl_a.text() == "a" and lbl_b.text() == "b"
    assert sa.isEnabled() and sb.isEnabled()


def test_program_editor_tracks_unapplied_edits():
    """Codex #9: hand-written Program edits are not silently lost — typing marks the
    editor dirty, a pipeline refresh won't overwrite it, the discard guard warns about
    it, and Apply clears the flag."""
    import studio as S
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    prog = win._program
    ed = prog["edit"]
    assert not win._state["code_dirty"]
    ed.setPlainText("gaussian (2, 0)\n")                      # simulate typing
    assert win._state["code_dirty"] is True
    model.add_stage("otsu")                                   # a pipeline change...
    win._code_sync()                                         # ...must NOT clobber the edits
    assert "gaussian (2, 0)" in ed.toPlainText()
    assert win._state["code_dirty"] is True
    orig = S.CONFIRM_HOOK; asked = []
    S.CONFIRM_HOOK = lambda p, t, txt: (asked.append(txt), False)[1]
    try:
        assert win._confirm_discard("Quit") is False         # guard fires...
        assert asked and "unapplied Program edits" in asked[-1]
    finally:
        S.CONFIRM_HOOK = orig
    prog["apply"]()                                           # applying clears the flag
    assert win._state["code_dirty"] is False


def test_step_through_marks_variable_frontier():
    """Codex #8: during step-through, variables for stages past the current step read as
    'pending' (greyed) so future outputs don't look already-computed."""
    from PySide6 import QtCore
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    ol, ins = win._op_list, win._op_buttons["insert"]
    for op in ("gaussian", "invert", "otsu"):
        idx = next(i for i in range(ol.count()) if ol.item(i).data(QtCore.Qt.UserRole) == op)
        ol.setCurrentRow(idx); ins.click()
    win._variables["refresh"]()
    lst = win._variables["list"]                              # rows: 0=input,1=st0,2=st1,3=st2
    win._step_to(0)                                           # frontier = stage 0
    texts = [lst.item(r).text() for r in range(lst.count())]
    assert "pending" not in texts[0] and "pending" not in texts[1]   # input + stage0 live
    assert "pending" in texts[2] and "pending" in texts[3]           # stage1, stage2 pending
    win._step_to(2)                                           # advance the frontier to the end
    texts = [lst.item(r).text() for r in range(lst.count())]
    assert not any("pending" in t for t in texts)                    # all live now


def test_undo_redo_pipeline_edits():
    """Codex #10: pipeline edits (insert / remove) can be undone and redone, and a fresh
    edit forks history (clears the redo stack)."""
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    ol, ins = win._op_list, win._op_buttons["insert"]

    def insert(op):
        from PySide6 import QtCore
        idx = next(i for i in range(ol.count()) if ol.item(i).data(QtCore.Qt.UserRole) == op)
        ol.setCurrentRow(idx); ins.click()

    insert("gaussian"); insert("otsu")
    assert [s[0] for s in model.stages] == ["gaussian", "otsu"]
    assert win._actions["undo"].isEnabled() and not win._actions["redo"].isEnabled()
    win._actions["undo"].trigger()                       # undo the otsu insert
    assert [s[0] for s in model.stages] == ["gaussian"]
    assert win._actions["redo"].isEnabled()
    win._actions["undo"].trigger()                       # undo the gaussian insert
    assert model.stages == []
    win._actions["redo"].trigger(); win._actions["redo"].trigger()   # redo both
    assert [s[0] for s in model.stages] == ["gaussian", "otsu"]
    # a fresh edit after an undo forks history: redo becomes unavailable
    win._actions["undo"].trigger()                       # -> [gaussian]
    insert("invert")
    assert [s[0] for s in model.stages] == ["gaussian", "invert"]
    assert not win._actions["redo"].isEnabled()
    # remove is undoable too
    win._stage_list.setCurrentRow(1); win._actions["remove"].trigger()
    assert [s[0] for s in model.stages] == ["gaussian"]
    win._actions["undo"].trigger()
    assert [s[0] for s in model.stages] == ["gaussian", "invert"]


def test_holdout_metric_psnr_and_iou():
    """holdout_metric: PSNR for intensity images, IoU for binary masks, None when the
    pair can't be compared (so nothing is over-claimed)."""
    import numpy as np
    g = np.linspace(0, 1, 256).reshape(16, 16)
    assert studio.holdout_metric(g, g) >= 90                      # identical intensity -> ~99 dB
    b = np.zeros((16, 16)); b[:8] = 1.0
    c = np.zeros((16, 16)); c[:8] = 1.0
    assert studio.holdout_metric(b, c) == 1.0                     # identical binary -> IoU 1
    d = np.zeros((16, 16)); d[:4] = 1.0
    assert 0 < studio.holdout_metric(b, d) < 1                    # partial overlap
    assert studio.holdout_metric(g, np.zeros((8, 8))) is None     # shape mismatch -> None


def test_holdout_validation_runs_pipeline_over_a_folder(tmp_path):
    """Codex #12: run_holdout applies the pipeline to a validation image set, reporting
    per-image ran/failed + timing (and a metric when aligned ground truth is given), and
    a bad image is recorded rather than aborting the batch."""
    import numpy as np
    imgdir = tmp_path / "val"; imgdir.mkdir()
    paths = []
    for i in range(3):
        p = str(imgdir / ("img%d.png" % i))
        studio.api.write_image(p, np.random.default_rng(i).random((32, 32)))
        paths.append(p)
    stages = [("gaussian", 0.4, 0.5)]
    s = studio.run_holdout(stages, paths)
    assert s["n"] == 3 and s["n_ok"] == 3 and s["n_err"] == 0
    assert s["mean_ms"] >= 0 and s["mean_metric"] is None         # no ground truth -> no metric
    s2 = studio.run_holdout(stages, paths + [str(imgdir / "missing.png")])
    assert s2["n_ok"] == 3 and s2["n_err"] == 1                   # bad path recorded, batch survived
    s3 = studio.run_holdout(stages, paths, gt_paths=paths)        # aligned ground truth
    assert s3["mean_metric"] is not None and s3["metric_kind"] in ("PSNR(dB)", "IoU")


def test_holdout_action_and_report_are_wired():
    """The Studio exposes a holdout action + a report renderer over the summary."""
    from PySide6 import QtCore, QtGui, QtWidgets
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert win._actions["holdout"].shortcut() == QtGui.QKeySequence("Ctrl+Alt+H")  # WIRING 4 章 D11
    assert callable(win._show_holdout)
    # the report renderer builds a table from a summary (dismiss the modal via a timer)
    summary = {"n": 2, "n_ok": 1, "n_err": 1, "mean_ms": 1.2, "mean_metric": 0.5,
               "metric_kind": "IoU",
               "results": [{"path": "a.png", "ok": True, "error": "", "ms": 1.2, "metric": 0.5},
                           {"path": "b.png", "ok": False, "error": "boom", "ms": 0.0, "metric": None}]}
    QtCore.QTimer.singleShot(0, lambda: (win._holdout_dialog.accept()
                                         if getattr(win, "_holdout_dialog", None) else None))
    win._show_holdout_report(summary)
    assert win._holdout_dialog is not None


def test_3d_surface_degrades_without_opengl(monkeypatch):
    """Offscreen (and any GL-less display session) has no usable OpenGL context, where
    Q3DSurface would segfault. show_3d_surface must return None instead, and open_3d
    must report it rather than crash."""
    _app()
    assert studio._opengl_available() is False           # offscreen platform
    assert studio.show_3d_surface(studio.demo_image(32)) is None
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._flash("clear")
    win._actions["surface_3d"].trigger()                 # must not crash
    # a message was flashed telling the user 3-D needs OpenGL
    assert "OpenGL" in win.statusBar().currentMessage() or win._surf is None


def test_float_single_panel():
    """Per-panel float control floats/re-docks one tool panel at a time."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert win._float_panel("operators", True) is True
    assert win._docks["operators"].isFloating() is True
    assert win._float_panel("operators", False) is True
    assert win._docks["operators"].isFloating() is False
    assert win._float_panel("no-such-panel", True) is False


def test_window_menu_is_grouped_into_submenus():
    """v18.7: the once-overloaded Window menu is now 3 clean submenus, not a flat wall."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    wmenu = win._menus["window"]
    # derive submenus fresh from the parent at access time (a separately-stored
    # submenu wrapper can go stale under shiboken's multi-wrapper handling)
    sub_by_title = {a.text(): a.menu() for a in wmenu.actions() if a.menu()}
    assert list(sub_by_title) == ["Panels", "Graphics windows", "Layout"]
    assert not [a for a in wmenu.actions() if not a.menu() and not a.isSeparator()]  # nothing flat
    panel_items = [a.text() for a in sub_by_title["Panels"].actions()]
    assert "Separate window: Operators" in panel_items and "Float all panels (multi-display)" in panel_items
    assert not [t for t in panel_items if t.startswith("Float: ")]      # D100: one word, one entry per panel
    assert "Reset panel layout" in panel_items
    gfx_items = [a.text() for a in sub_by_title["Graphics windows"].actions()]
    assert "New graphics window" in gfx_items and "Detach graphics window" in gfx_items


def test_view_display_mode_menu_syncs_with_combo():
    """v18.7: colormap/display mode is reachable from View (was right-panel combo only)
    and the menu checkmark tracks the combo."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert win._display_menu is not None and "gray" in win._display_actions
    win._set_display_mode("gray")
    assert win._display_actions["gray"].isChecked()
    other = next(m for m in win._display_actions if m != "gray")
    win._set_display_mode(other)
    assert win._display_actions[other].isChecked() and not win._display_actions["gray"].isChecked()


def test_operator_panel_args_insert_and_run_once():
    """v18.7 P2b: the operator panel takes a, b arguments, inserts WITH them, and
    runs the op once (single-shot) showing the result in a graphics window without
    touching the pipeline (HDevelop operator-window flow)."""
    from PySide6 import QtCore
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    a_spin, b_spin = win._op_arg_spins
    ol = win._op_list
    idx = next(i for i in range(ol.count()) if ol.item(i).data(QtCore.Qt.UserRole) == "gaussian")
    ol.setCurrentRow(idx)                                  # selecting enables insert + run-once
    assert win._op_buttons["insert"].isEnabled() and win._op_buttons["run_once"].isEnabled()
    a_spin.setValue(0.80); b_spin.setValue(0.30)
    # Insert uses the entered args
    n0 = len(model.stages)
    win._op_buttons["insert"].click()
    assert len(model.stages) == n0 + 1
    assert model.stages[-1][0] == "gaussian"
    assert abs(model.stages[-1][1] - 0.80) < 1e-6 and abs(model.stages[-1][2] - 0.30) < 1e-6
    # Run once = single-shot preview: opens a graphics window, pipeline unchanged
    g0 = len(win._graphics_windows); s0 = len(model.stages)
    win._run_op_once()
    assert len(win._graphics_windows) == g0 + 1        # result shown in a new graphics window
    assert len(model.stages) == s0                     # pipeline NOT modified
    assert win._last_run_once["op"] == "gaussian" and abs(win._last_run_once["a"] - 0.80) < 1e-6


def test_operator_autocomplete_selects_op():
    """v18.7 P2b: HDevelop-style autocomplete — the search field completes op names
    and picking a completion selects that operator in the list."""
    from PySide6 import QtCore
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    comp = win._op_completer
    assert comp is not None and comp.filterMode() == QtCore.Qt.MatchContains
    # the completion model covers real op names
    model_strs = [comp.model().data(comp.model().index(i, 0))
                  for i in range(comp.model().rowCount())]
    assert "gaussian" in model_strs
    # selecting a completion selects that op in the list
    assert win._select_op_in_list("gaussian") is True
    cur = win._op_list.currentItem()
    assert cur is not None and cur.data(QtCore.Qt.UserRole) == "gaussian"


def test_sample_pipeline_loads_and_gallery_reachable():
    """v18.7 P3: picking a sample loads it into the pipeline; the code gallery is
    reachable from the panel (not only the Help menu)."""
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    combo = win._samples
    assert combo.count() > 1                       # placeholder + real recipes
    win._state["dirty"] = False                    # nothing to discard -> no confirm dialog
    combo.setCurrentIndex(1)                        # fires load_sample
    assert len(model.stages) >= 1                   # the sample populated the pipeline
    assert win._browse_samples is not None and callable(win._show_samples)


def test_variable_window_thumbnails_and_iconic_control():
    """v18.7 P4a: iconic variables (image/region) show a shape thumbnail and are
    tagged iconic vs control — HDevelop's Variable Window model."""
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    for op in ("gaussian", "otsu"):
        model.add_stage(op)
    v = win._variables
    model.step_states()                              # run first: the variables rebuild never computes (slice 2)
    v["refresh"]()
    lst = v["list"]
    n_icon = sum(1 for i in range(lst.count()) if not lst.item(i).icon().isNull())
    assert n_icon >= 2                                   # input + stage outputs are iconic
    texts = [lst.item(i).text() for i in range(lst.count())]
    assert any("iconic" in t for t in texts)


def test_contour_variable_gets_a_polyline_thumbnail():
    """A contour (XLD) variable is iconic in HDevelop — it now renders its polylines
    as a thumbnail instead of reading as an opaque 'control'. Non-null icon for a
    real contour set, still a (blank) icon for an empty one, and no crash on a
    degenerate contour (single point / wrong shape)."""
    import numpy as np
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    ci = win._contour_icon
    square = np.array([[4, 4], [4, 40], [40, 40], [40, 4], [4, 4]], float)   # (row,col)
    ic = ci({"shape": (48, 48), "cs": [square]})
    assert not ic.isNull()
    assert not ic.pixmap(44, 44).isNull()
    # empty XLD -> an honest blank thumbnail (still a valid icon, not None)
    assert not ci({"shape": (10, 10), "cs": []}).isNull()
    # degenerate contours must not crash the thumbnail
    assert not ci({"shape": (10, 10), "cs": [np.array([[1, 1]], float), np.zeros((0, 2))]}).isNull()


def test_contour_variable_is_tagged_iconic_in_the_list():
    """End-to-end: a pipeline ending in a contour op yields a variable row that is
    tagged 'iconic' and carries a (non-null) icon.

    2026-10-11: the chain was ``otsu -> sk_find_contours`` (region into an op that
    takes an image) -- type-mismatched, and it only passed because mismatched chains
    used to run. The runner now refuses it before running, so use a sort-valid chain
    (image -> image -> contour)."""
    from PySide6 import QtCore
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    ol, ins = win._op_list, win._op_buttons["insert"]
    for op in ("gaussian", "sk_find_contours"):
        idx = next((i for i in range(ol.count())
                    if ol.item(i).data(QtCore.Qt.UserRole) == op), None)
        if idx is None:
            import pytest
            pytest.skip("op %s not in registry" % op)
        ol.setCurrentRow(idx); ins.click()
    win._variables["refresh"]()
    lst = win._variables["list"]
    texts = [lst.item(i).text() for i in range(lst.count())]
    # the last variable is the contour output -> iconic, with an icon
    assert "iconic" in texts[-1]
    assert not lst.item(lst.count() - 1).icon().isNull()


def test_step_execution_syncs_variable_window():
    """v18.7 P4c: stepping to a stage highlights that stage's output variable in the
    Variable window (row 0 = input, row i+1 = stage i output) — HDevelop step sync."""
    from PySide6 import QtCore
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    ol, ins = win._op_list, win._op_buttons["insert"]
    for op in ("gaussian", "invert", "otsu"):
        idx = next(i for i in range(ol.count()) if ol.item(i).data(QtCore.Qt.UserRole) == op)
        ol.setCurrentRow(idx); ins.click()
    win._step_to(1)
    assert win._stage_list.currentRow() == 1
    assert win._variables["list"].currentRow() == 2         # stage 1 output = variable row 2


def test_context_menus_on_lists():
    """v18.7 P4d: right-click context menus on the core lists (dev-IDE density —
    'act where you point', as the user asked)."""
    from PySide6 import QtCore
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert win._op_list.contextMenuPolicy() == QtCore.Qt.CustomContextMenu
    assert win._stage_list.contextMenuPolicy() == QtCore.Qt.CustomContextMenu
    assert win._variables["list"].contextMenuPolicy() == QtCore.Qt.CustomContextMenu
    # operator context menu offers insert / run-once / help when an op is selected
    idx = next(i for i in range(win._op_list.count())
               if win._op_list.item(i).data(QtCore.Qt.UserRole) == "gaussian")
    win._op_list.setCurrentRow(idx)
    olabels = [lbl for lbl, _ in win._ctx["operators"]()]
    assert "Run once (preview)" in olabels and any("Insert" in l for l in olabels)
    # pipeline context menu offers stage edits when a stage exists (add via the UI so
    # the stage list is populated, then select it)
    win._op_buttons["insert"].click()
    win._stage_list.setCurrentRow(0)
    slabels = [lbl for lbl, _ in win._ctx["pipeline"]()]
    assert "Remove stage" in slabels and "Run to here" in slabels
    # empty selection -> empty menu (no crash)
    win._op_list.setCurrentRow(-1)
    assert win._ctx["operators"]() == []


def test_tools_menu_holds_palette_and_language():
    """v18.7: Command palette (was in Run) and Language (was in Help) move to Tools."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    ttexts = [a.text() for a in win._menus["tools"].actions()]
    assert any("palette" in t.lower() for t in ttexts)
    assert any("Language" in t for t in ttexts)
    assert not any("palette" in a.text().lower() for a in win._menus["run"].actions())
    assert not any("Language" in a.text() for a in win._menus["help"].actions())


def test_3d_examples_dialog_filter_and_run_wiring():
    """3-D Examples gallery (discoverability layer): the dialog lists every registered
    example, the filter box narrows the list, and a Run button + Output tab are wired so
    a user can execute an example in place (QProcess) — not just read it. The subprocess
    run itself is exercised by a separate offscreen smoke, kept out of the fast suite."""
    from PySide6 import QtWidgets, QtCore
    _app()
    import examples3d as EX
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._act_3d_examples.trigger()
    dlg = win._ex3d_dlg
    assert dlg is not None
    lst = dlg.findChildren(QtWidgets.QListWidget)[0]
    filt = dlg.findChildren(QtWidgets.QLineEdit)[0]
    tabs = dlg.findChildren(QtWidgets.QTabWidget)
    btns = {b.text() for b in dlg.findChildren(QtWidgets.QPushButton)}
    assert lst.count() == len(EX.names()) >= 20
    assert len(tabs) == 1 and {"Run", "Copy code"} <= btns
    # filter narrows to the itokawa subset and clearing restores the full list
    filt.setText("itokawa")
    n = lst.count()
    assert 0 < n < len(EX.names())
    for i in range(n):
        assert "itokawa" in EX.get(lst.item(i).data(QtCore.Qt.UserRole))["data"].lower() \
            or "itokawa" in lst.item(i).text().lower()
    filt.clear()
    assert lst.count() == len(EX.names())


def test_drag_and_drop_loads_image_and_pipeline(tmp_path):
    """Usability: dropping a file onto the window loads it — an image becomes the base
    frame, a .json becomes the pipeline, anything else flashes a hint (no crash). Covers
    the dispatcher and the real QDropEvent path."""
    import io, json
    import numpy as np
    from PySide6 import QtWidgets, QtCore, QtGui
    _app()
    import imgio
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert win.acceptDrops() is True and getattr(win, "drop_handler", None) is not None

    img = (np.arange(32 * 32).reshape(32, 32) % 255).astype(np.uint8)
    imgp = str(tmp_path / "drop.png"); imgio.save(imgp, img)
    win.drop_handler([imgp])
    assert model.image.shape == (32, 32)

    pj = str(tmp_path / "pipe.json")
    io.open(pj, "w", encoding="utf-8").write(json.dumps({"stages": [["gaussian", 0.5, 0.5]]}))
    win.drop_handler([pj])
    assert len(model.stages) == 1 and model.stages[0][0] == "gaussian"

    bad = str(tmp_path / "x.zip"); io.open(bad, "w").write("x")
    win.drop_handler([bad])          # unsupported -> no exception

    # real drag-enter/drop events flow through to the handler
    mime = QtCore.QMimeData(); mime.setUrls([QtCore.QUrl.fromLocalFile(imgp)])
    de = QtGui.QDragEnterEvent(QtCore.QPoint(5, 5), QtCore.Qt.CopyAction, mime,
                               QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
    win.dragEnterEvent(de)
    assert de.isAccepted()
    model.set_image(studio.demo_image(48))
    drop = QtGui.QDropEvent(QtCore.QPointF(5, 5), QtCore.Qt.CopyAction, mime,
                            QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
    win.dropEvent(drop)
    assert model.image.shape == (32, 32)


def test_stage_editing_gestures_and_empty_hint():
    """Usability: duplicate-stage + move-to-top/bottom editing gestures, an app-wide
    Ctrl+F focus-search shortcut, and an onboarding hint row on the empty pipeline."""
    from PySide6 import QtCore
    import api
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    # empty state shows a non-selectable onboarding hint
    sl = win._stage_list
    assert sl.count() == 1 and "empty" in sl.item(0).text().lower()
    assert not (sl.item(0).flags() & QtCore.Qt.ItemIsSelectable)
    # model duplicate inserts a copy right after
    ops = []
    for i in range(win._op_list.count()):
        n = win._op_list.item(i).data(QtCore.Qt.UserRole)
        if isinstance(n, str) and api.find_op(n) is not None:
            ops.append(n)
        if len(ops) == 3:
            break
    for op in ops:
        model.add_stage(op)
    j = model.duplicate_stage(1)
    assert j == 2 and model.stages[1][0] == model.stages[2][0] == ops[1]
    # actions exist, are registered, and the stage-edit ones are scoped to the list
    assert win._actions["focus_search"].shortcut().toString() == "Ctrl+F"
    assert win._actions["focus_search"] in win.actions()          # app-wide
    for k in ("duplicate_stage", "move_top", "move_bottom"):
        assert win._actions[k] in win._stage_list.actions()       # scoped to pipeline list


def test_window_title_and_recent_files(tmp_path):
    """Usability: the title bar names the current pipeline/image with an unsaved-changes
    star, and File > Open Recent (QSettings-backed) remembers loaded/saved files."""
    import io, json
    import numpy as np
    from PySide6 import QtWidgets, QtCore
    import imgio, api
    _app()
    # ★`QSettings("Fullseye", "Studio")` を直に組むと隔離を迂回して**利用者の
    # レジストリ**に書く(2026-09-05 の監査で実害を確認)。設定入口は 1 つに保つ。
    S = studio._settings()
    saved = S.value("recent_files", []); S.setValue("recent_files", [])
    try:
        win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
        assert win.windowTitle() == "untitled — Fullseye Studio"
        op = next(o for i in range(win._op_list.count())
                  for o in [win._op_list.item(i).data(QtCore.Qt.UserRole)]
                  if isinstance(o, str) and api.find_op(o) is not None)
        imgp = str(tmp_path / "cell.png")
        imgio.save(imgp, (np.arange(32 * 32).reshape(32, 32) % 255).astype(np.uint8))
        pj = str(tmp_path / "myflow.json")
        io.open(pj, "w", encoding="utf-8").write(json.dumps({"stages": [[op, 0.5, 0.5]]}))

        win.drop_handler([imgp])
        assert "cell.png" in win.windowTitle()
        win.drop_handler([pj])
        t = win.windowTitle()
        assert t.startswith("myflow.json") and "cell.png" in t and "*" not in t.split("—")[0]

        win._stage_list.setCurrentRow(0)
        win._actions["duplicate_stage"].trigger()          # an edit -> unsaved star
        assert win.windowTitle().startswith("myflow.json*")

        labels = [a.text() for a in win._recent_menu.actions()]
        assert any("myflow.json" in l for l in labels) and any("cell.png" in l for l in labels)
        assert "Clear recent" in labels
        asked = []
        old_hook = studio.CONFIRM_ACTION_HOOK                       # 2026-11-13: 一覧を消す前に聞く(戻せないので)
        studio.CONFIRM_ACTION_HOOK = lambda parent, title, text, action: asked.append(title) or True
        try:
            next(a for a in win._recent_menu.actions() if a.text() == "Clear recent").trigger()
        finally:
            studio.CONFIRM_ACTION_HOOK = old_hook
        assert asked == ["Clear recent"]
        assert win._recent_menu.actions()[0].text() == "(no recent files)"
    finally:
        S.setValue("recent_files", saved)


def test_image_info_summary_pure():
    """The status-bar one-liner mirrors inspect_result across result kinds."""
    f = studio.image_info_summary
    assert f({"kind": "image", "shape": (256, 256), "dtype": "float64",
              "min": 0.0, "max": 1.0, "nonfinite": 0}) == "256×256 float64 [0, 1]"
    assert "3 obj" in f({"kind": "region", "shape": (32, 32), "dtype": "bool",
                         "min": 0, "max": 1, "regions": 3, "nonfinite": 0})
    assert "non-finite" in f({"kind": "image", "shape": (8, 8), "dtype": "float64",
                              "min": 0.0, "max": 1.0, "nonfinite": 5})
    assert f({"kind": "feature", "value": 3.14}) == "scalar = 3.14"
    assert f({"kind": "none"}) == "no image"


def test_status_info_help_copy_and_export_buttons():
    """Usability batch3: a permanent status read-out of the current result, a Copy-signature
    button in Operator Help, and Copy / Save-.py buttons in the (now non-modal) Export dialog."""
    from PySide6 import QtWidgets, QtCore
    import api
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    # status read-out populated after the first render
    assert "48" in win._img_info.text() and "float" in win._img_info.text().lower()
    # Operator Help carries a Copy-signature button that copies a non-empty signature
    op = next(o for i in range(win._op_list.count())
              for o in [win._op_list.item(i).data(QtCore.Qt.UserRole)]
              if isinstance(o, str) and api.find_op(o) is not None)
    win._help["show"](op)
    hb = win._help["dialog"].findChildren(QtWidgets.QPushButton)
    assert "Copy sig" in [b.text() for b in hb]
    next(b for b in hb if b.text() == "Copy sig").click()
    assert QtWidgets.QApplication.clipboard().text()
    # Export dialog is non-modal and offers Copy + Save .py
    model.add_stage(op)
    a = win._actions["export"]; a.setEnabled(True); a.trigger()
    btns = [b.text() for b in win._export_dlg.findChildren(QtWidgets.QPushButton)]
    assert "Copy" in btns and "Save .py…" in btns
    next(b for b in win._export_dlg.findChildren(QtWidgets.QPushButton)
         if b.text() == "Copy").click()
    clip = QtWidgets.QApplication.clipboard().text()
    assert "--ops" in clip and "def pipeline" in clip


def test_precise_numeric_knob_entry(tmp_path):
    """Usability batch4: each selected stage exposes two spin boxes for exact knob entry.
    The spin box is the precise source (the coarse 0.01 slider would round); typing 0.375
    keeps 0.375 in the model, survives reselection, and slider drags sync the spin box back."""
    import io, json
    from PySide6 import QtWidgets, QtCore
    import api
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    import param_specs
    # a GENERIC op (no param_specs entry): its slider is the raw 0..100 knob. A spec'd
    # op's slider spans the displayed range instead (tests/test_studio_params.py).
    op = next(o for i in range(win._op_list.count())
              for o in [win._op_list.item(i).data(QtCore.Qt.UserRole)]
              if isinstance(o, str) and api.find_op(o) is not None
              and o not in param_specs.PARAM_SPECS and o not in param_specs.seeded_ops())
    pj = str(tmp_path / "p.json")
    io.open(pj, "w", encoding="utf-8").write(
        json.dumps({"stages": [[op, 0.5, 0.5], [op, 0.5, 0.5]]}))
    win.drop_handler([pj])
    sl = win._stage_list
    sl.setCurrentRow(0)
    spins = [w for w in win.findChildren(QtWidgets.QDoubleSpinBox)
             if "type an exact value" in (w.toolTip() or "")]
    assert len(spins) == 2 and all(w.isEnabled() for w in spins)
    sa_spin = next(w for w in spins if "Knob a" in w.toolTip())
    sa_spin.setValue(0.375)
    assert abs(model.stages[0][1] - 0.375) < 1e-9          # precise, not rounded to 0.38
    sl.setCurrentRow(1); sl.setCurrentRow(0)
    assert abs(sa_spin.value() - 0.375) < 1e-9             # survives reselection
    # a coarse slider drag flows back into the spin box (two-way, no signal loop)
    sldr = next(w for w in win.findChildren(QtWidgets.QSlider) if w.isEnabled())
    sldr.setValue(70)
    assert abs(sa_spin.value() - 0.70) < 1e-9


def test_per_stage_timing_is_accurate_and_shown(tmp_path):
    """Usability: the pipeline list shows each stage's own wall-clock cost. step_times
    applies each stage once to the previous result (O(n)); the honesty guarantee is that
    this incremental result equals the full-pipeline result, so the per-stage number is
    the stage's real marginal work — not a noisy delta of two independent re-runs."""
    import io, json
    import numpy as np
    from PySide6 import QtWidgets, QtCore
    import api
    _app()
    img = studio.demo_image(64)
    # find 3 ops that produce an image so we can compare arrays
    picked = []
    win, _ = studio.build_window(studio.PipelineModel(img))
    for i in range(win._op_list.count()):
        n = win._op_list.item(i).data(QtCore.Qt.UserRole)
        if not (isinstance(n, str) and api.find_op(n) is not None):
            continue
        try:
            out = api.run_pipeline(img, [(n, 0.5, 0.5)])
        except Exception:
            continue
        if isinstance(out, np.ndarray) and out.ndim in (2, 3):
            picked.append(n)
        if len(picked) == 3:
            break
    assert len(picked) == 3
    m = studio.PipelineModel(img)
    for n in picked:
        m.add_stage(n)
    # honesty: incremental (timing path) == full pipeline
    full = api.run_pipeline(img, [tuple(s) for s in m.stages])
    incr = img
    for s in m.stages:
        incr = api.run_pipeline(incr, [tuple(s)])
    if isinstance(full, np.ndarray) and isinstance(incr, np.ndarray):
        assert full.shape == incr.shape and np.allclose(full, incr, atol=1e-9)
    times = m.step_times()
    assert len(times) == 3 and all(isinstance(t, float) for t in times)
    # rows display the per-stage ms
    pj = str(tmp_path / "p.json")
    io.open(pj, "w", encoding="utf-8").write(
        json.dumps({"stages": [[picked[0], 0.5, 0.5], [picked[1], 0.5, 0.5]]}))
    win.drop_handler([pj])
    win._do_run_all()                                # run first: the list rebuild itself never computes (slice 2)
    rows = [win._stage_list.item(i).text() for i in range(win._stage_list.count())]
    assert rows and all("ms" in r for r in rows)


# --------------------------------------------------------------------------- #
# UX round-2 batch A: shortcuts, keyboard op insertion, palette, clipboard,   #
# zoom preservation.                                                          #
# --------------------------------------------------------------------------- #
def test_no_ambiguous_shortcuts_and_ctrl_d_duplicate():
    """Ctrl+D used to be on BOTH Synthetic-demo and Duplicate-stage (ambiguous ->
    neither fired when the stage list had focus). Duplicate keeps Ctrl+D; demo is freed."""
    from collections import Counter
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    acts = win._actions
    assert acts["demo"].shortcut().toString() == ""
    assert acts["duplicate_stage"].shortcut().toString() == "Ctrl+D"
    from PySide6 import QtCore
    scs = [a.shortcut().toString() for a in acts.values()
           if a.shortcut().toString() and a.shortcutContext() != QtCore.Qt.WidgetShortcut]     # 欄の中だけのキーは別の文脈
    dups = [s for s, c in Counter(scs).items() if c > 1]
    assert not dups, "ambiguous shortcuts across actions: %s" % dups


def test_op_list_activated_inserts_single_stage():
    """Enter (and double-click) on the op list inserts exactly one stage via itemActivated."""
    from PySide6 import QtCore
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    op_list = win._op_list
    names = [op_list.item(i).data(QtCore.Qt.UserRole) for i in range(op_list.count())]
    op_list.setCurrentRow(names.index("gaussian"))
    before = len(model.stages)
    op_list.itemActivated.emit(op_list.currentItem())      # what Enter / dbl-click delivers
    assert len(model.stages) == before + 1                 # exactly one, no double-insert


def test_search_enter_inserts_first_match():
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    before = len(model.stages)
    win._search.setText("invert")                          # filters the op list
    win._search.returnPressed.emit()                       # Enter -> insert first match
    assert len(model.stages) == before + 1


def test_copy_result_action_puts_image_on_clipboard():
    from PySide6 import QtWidgets
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert "copy_result" in win._actions
    QtWidgets.QApplication.clipboard().clear()
    win._actions["copy_result"].trigger()
    assert not QtWidgets.QApplication.clipboard().image().isNull()


def test_palette_lists_samples_and_skips_disabled_actions():
    from PySide6 import QtWidgets
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert not win._actions["undo"].isEnabled()            # nothing to undo on a fresh window
    orig = QtWidgets.QDialog.exec
    QtWidgets.QDialog.exec = lambda self: None
    try:
        win._actions["palette"].trigger()
    finally:
        QtWidgets.QDialog.exec = orig
    labels = win._palette["labels"]
    assert any(l.startswith("sample: ") for l in labels)   # sample pipelines runnable by name
    assert not any(l.startswith("▸ Undo") for l in labels)  # disabled action skipped


def test_image_view_preserves_zoom_on_same_size_repaint():
    """A re-render (knob tweak) keeps zoom/pan; only a size change asks the caller to refit."""
    from PySide6 import QtWidgets, QtGui, QtCore
    _app()
    IV = studio._image_view_class(QtWidgets, QtGui, QtCore)
    v = IV()
    pm1 = QtGui.QPixmap(100, 80); pm1.fill(QtGui.QColor("black"))
    pm2 = QtGui.QPixmap(100, 80); pm2.fill(QtGui.QColor("white"))
    pm3 = QtGui.QPixmap(50, 40); pm3.fill(QtGui.QColor("black"))
    assert v.set_pixmap_keep_view(pm1) is False            # first paint (was empty) -> fit
    assert v.set_pixmap_keep_view(pm2) is True             # same size -> zoom/pan preserved
    assert v.set_pixmap_keep_view(pm3) is False            # size changed -> caller refits


def test_2d_examples_dialog_lists_geometric_samples():
    """2-D Examples gallery (discoverability layer): the dialog lists every registered
    examples2d entry (morph / shape descriptors / drawing) with Run + Copy, and the filter
    narrows the list. The 3-D gallery is unaffected."""
    from PySide6 import QtWidgets, QtCore
    _app()
    import examples2d as EX
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._act_2d_examples.trigger()
    dlg = win._ex2d_dlg
    assert dlg is not None
    lst = dlg.findChildren(QtWidgets.QListWidget)[0]
    filt = dlg.findChildren(QtWidgets.QLineEdit)[0]
    btns = {b.text() for b in dlg.findChildren(QtWidgets.QPushButton)}
    assert lst.count() == len(EX.names()) and len(EX.names()) >= 3
    assert {"Run", "Copy code"} <= btns
    ids = [lst.item(i).data(QtCore.Qt.UserRole) for i in range(lst.count())]
    assert "image_morph" in ids and "draw_annotate" in ids
    filt.setText("morph")
    assert 0 < lst.count() < len(EX.names())
    filt.clear()
    assert lst.count() == len(EX.names())


def test_python_editor_opens_edits_and_runs():
    """Python Editor (IDE layer): the File-menu action opens a tabbed editor seeded
    with a runnable template, typing marks the tab/title dirty, and the Run button
    (real click -> QProcess subprocess) streams the current tab's stdout into the
    console with a PASS verdict. Unsaved buffers run from a scratch copy, so Run
    never forces a Save."""
    import time

    from PySide6 import QtWidgets
    app = _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._act_pyedit.trigger()
    dlg = win._pyedit_dlg
    assert dlg is not None
    pe = win._pyedit
    assert "fullseye" in pe["editor"]().toPlainText()        # template seeds tab 1
    tbs = [t for t in dlg.findChildren(QtWidgets.QToolButton) if t.text().startswith("Samples")]
    assert tbs and tbs[0].menu() is not None and tbs[0].menu().actions()   # sample browser wired
    pe["editor"]().setPlainText("print('hello from the studio editor')")
    assert dlg.windowTitle().endswith("*")                   # dirty marker
    btns = {b.text(): b for b in dlg.findChildren(QtWidgets.QPushButton)}
    btns["Run (F5)"].click()                                 # real signal path, not a direct call
    deadline = time.time() + 90
    while dlg._proc is not None and time.time() < deadline:
        app.processEvents(); time.sleep(0.02)
    assert dlg._proc is None, "editor subprocess did not finish in time"
    assert "hello from the studio editor" in pe["output"].toPlainText()
    assert pe["status"].text().startswith("PASS")


def test_python_editor_multi_document_tabs():
    """HDevelop-style main + sub-scripts: several scripts stay open and editable at
    once, each in its own tab with independent content, dirty state and title; the
    close button removes only its tab."""
    from PySide6 import QtWidgets
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._act_pyedit.trigger()
    pe = win._pyedit
    tabs = pe["tabs"]
    n0 = tabs.count()
    e1 = pe["open_tab"]("print('main')", "main.py")
    e2 = pe["open_tab"]("print('sub')", "sub.py")
    assert tabs.count() == n0 + 2
    assert e1.toPlainText() == "print('main')" and e2.toPlainText() == "print('sub')"
    assert pe["editor"]() is e2                              # newest tab is current
    e1.setPlainText("print('main edited')")                  # editing a BACKGROUND tab
    assert e2.toPlainText() == "print('sub')"                # does not leak across tabs
    assert tabs.tabText(tabs.indexOf(e1)).endswith("*")      # its own dirty marker
    tabs.setCurrentWidget(e1)
    assert win._pyedit_dlg.windowTitle().endswith("*")       # title follows current tab
    e2._dirty = False                                        # close without confirm dialog
    pe["close_tab"](tabs.indexOf(e2))
    assert tabs.count() == n0 + 1 and tabs.indexOf(e1) >= 0


def test_python_editor_opens_gallery_sample_as_editable():
    """The 2-D gallery's "Open in editor" button hands the selected example's code to
    the Python Editor as an editable, path-less NEW TAB (Save routes to Save-as, so a
    shipped validate()-checked example can't be overwritten by accident)."""
    from PySide6 import QtCore, QtWidgets
    _app()
    import examples2d as EX
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._act_2d_examples.trigger()
    g = win._ex2d_dlg
    lst = g.findChildren(QtWidgets.QListWidget)[0]
    assert lst.currentItem() is not None
    i = lst.currentItem().data(QtCore.Qt.UserRole)
    btns = {b.text(): b for b in g.findChildren(QtWidgets.QPushButton)}
    btns["Open in editor"].click()
    dlg = win._pyedit_dlg
    assert dlg is not None
    ed = win._pyedit["editor"]()
    assert ed.toPlainText() == EX.code(i)
    assert ed._path is None and i in dlg.windowTitle()


def test_python_editor_save_and_reopen_roundtrip(tmp_path):
    """save_to clears the current tab's dirty flag and retitles; open_path loads the
    file back into a new tab with its path attached (so a plain Save then writes in
    place, no dialog)."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._act_pyedit.trigger()
    pe, dlg = win._pyedit, win._pyedit_dlg
    e1 = pe["open_tab"]("x = 1\n", "t.py")
    p = str(tmp_path / "t.py")
    assert pe["save_to"](p) is True
    assert e1._dirty is False and dlg.windowTitle().endswith("t.py")
    pe["open_path"](p)                                       # opens a NEW tab from disk
    e2 = pe["editor"]()
    assert e2 is not e1
    assert e2.toPlainText() == "x = 1\n" and e2._path == p


def test_variable_watch_expressions_evaluate_live():
    """Variable-window watch (user spec 2026-08-30: the variable window was weak):
    an expression added through the real input box + button evaluates against the
    SELECTED variable, re-evaluates on selection change, and a failing expression
    reports its error in place without crashing the panel."""
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    model.add_stage("gaussian")
    model.step_states()                                      # run first: the variables rebuild never computes (slice 2)
    win._variables["refresh"]()
    lst = win._variables["list"]
    lst.setCurrentRow(0)                                     # the input frame
    w = win._watch
    w["table"].setRowCount(0)                                # hermetic: drop persisted rows
    w["input"].setText("float(np.nanmean(v))")
    w["input"].returnPressed.emit()                          # real add path (Enter)
    assert w["table"].rowCount() == 1
    val = w["table"].item(0, 1).text()
    assert not val.startswith("⚠")                      # evaluated, no error marker
    expect = float(np.nanmean(model.result_upto(lst.item(0).data(_qt_userrole()))))
    assert abs(float(val) - expect) < 1e-9
    lst.setCurrentRow(1)                                     # stage 1 output -> re-evaluates
    val2 = w["table"].item(0, 1).text()
    expect2 = float(np.nanmean(model.result_upto(lst.item(1).data(_qt_userrole()))))
    assert abs(float(val2) - expect2) < 1e-9
    w["add"]("no_such_name + 1")                             # broken watch: reports, no crash
    assert w["table"].item(1, 1).text().startswith("⚠")
    w["table"].setCurrentCell(1, 0); w["remove"]()
    assert w["table"].rowCount() == 1


def _qt_userrole():
    from PySide6 import QtCore
    return QtCore.Qt.UserRole


def test_code_windows_open_multiple_samples_in_mdi():
    """MDI usability (user spec 2026-08-30): "Open in window" puts a sample's code in
    its own MDI subwindow, so several samples sit side by side; fragments are
    selectable/copyable and "Open in editor" hands the text to a new editor tab."""
    from PySide6 import QtCore, QtWidgets
    _app()
    import examples2d as EX
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._act_2d_examples.trigger()
    g = win._ex2d_dlg
    lst = g.findChildren(QtWidgets.QListWidget)[0]
    btns = {b.text(): b for b in g.findChildren(QtWidgets.QPushButton)}
    lst.setCurrentRow(0); i0 = lst.currentItem().data(QtCore.Qt.UserRole)
    btns["Open in window"].click()
    lst.setCurrentRow(1); i1 = lst.currentItem().data(QtCore.Qt.UserRole)
    btns["Open in window"].click()
    subs = win._code_windows
    assert len(subs) == 2 and all(s in win._mdi.subWindowList() for s in subs)
    titles = {s.windowTitle() for s in subs}
    assert titles == {i0 + ".py", i1 + ".py"}
    # the second window's "Open in editor" lands that sample in a new editor tab
    inner = subs[1].widget()
    ed_btns = {b.text(): b for b in inner.findChildren(QtWidgets.QPushButton)}
    ed_btns["Open in editor"].click()
    assert win._pyedit["editor"]().toPlainText() == EX.code(i1)


def test_program_continue_and_run_from_line():
    """HDevelop-grade execution control (user spec 2026-08-30): a gutter breakpoint
    pauses the run, Continue resumes from the execution line (not line 1), and
    run_from restarts at an arbitrary line — the API the stage context menu calls."""
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    model.add_stage("gaussian"); model.add_stage("sobel_amp"); model.add_stage("otsu")
    ed = win._program["edit"]
    ed.breakpoints.add(2)                      # "pause" after line 2
    win._program["run"](True)
    assert ed._exec_line == 2                  # stopped at the breakpoint, not the end
    ed.breakpoints.clear()
    win._program["continue"]()                 # "resume" -> runs 3..end
    assert ed._exec_line == 3
    win._program["run_from"](2)                # "restart from line 2"
    assert ed._exec_line == 3                  # re-ran 2..3 to the end
    labels = [lbl for lbl, _ in win._ctx["pipeline"]()]
    if labels:                                 # a stage row is selected -> entries exposed
        assert "Run from here" in labels and "Continue (to breakpoint / end)" in labels


def test_variable_inspect_popup_shows_contents():
    """Right-click a variable -> see its contents (user spec 2026-08-30): the popup
    carries the sort-aware inspection plus percentiles and a raw-value preview."""
    from PySide6 import QtWidgets
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    model.add_stage("gaussian")
    win._variables["refresh"]()
    win._variables["list"].setCurrentRow(1)    # stage 1 output (an image)
    labels = [lbl for lbl, _ in win._ctx["variables"]()]
    assert labels and labels[0].startswith("Inspect in popup")
    dlg = win._variables["popup"]()
    assert dlg is win._last_var_popup and dlg.isVisible()
    txt = dlg.findChildren(QtWidgets.QPlainTextEdit)[0].toPlainText()
    assert "kind" in txt and "percentiles" in txt and "preview" in txt


def test_dev_window_management_directives():
    """HDevelop-style multi-window scripting (user spec 2026-08-30): dev_open_window
    opens+places+selects a graphics window, dev_set_window selects by handle,
    dev_set_window_extents moves the current window (-1 keeps), dev_close_window
    closes it (the resident primary is protected) — and re-Applying the same program
    REUSES the same window instead of multiplying them."""
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._program["edit"].setPlainText("dev_open_window (10, 20, 300, 240)\ngaussian (0.5, 0.5)\n")
    win._program["apply"]()
    subs = [s for s in win._graphics_windows
            if getattr(s, "_fs_directive_slot", None) == 1]
    assert len(subs) == 1
    sub = subs[0]
    assert win._current_gfx is sub
    assert (sub.geometry().x(), sub.geometry().y()) == (20, 10)   # col->x, row->y
    assert (sub.width(), sub.height()) == (300, 240)
    n0 = len([s for s in win._graphics_windows if s in win._mdi.subWindowList()])
    win._program["apply"]()                      # re-Apply: same window, not another one
    n1 = len([s for s in win._graphics_windows if s in win._mdi.subWindowList()])
    assert n1 == n0
    win._apply_dev_directives("dev_set_window (%d)" % sub._fs_handle)
    assert win._current_gfx is sub
    win._apply_dev_directives("dev_set_window_extents (50, 60, -1, -1)")
    assert (sub.geometry().x(), sub.geometry().y()) == (60, 50)
    assert (sub.width(), sub.height()) == (300, 240)              # -1 keeps the size
    win._apply_dev_directives("dev_close_window")
    assert sub not in win._mdi.subWindowList()
    assert win._current_gfx is win._primary_gsub
    win._apply_dev_directives("dev_close_window")                 # resident refuses to close
    assert win._primary_gsub in win._mdi.subWindowList()


def test_graphics_window_cap_is_fail_closed_and_configurable():
    """max_graphics_windows (user spec 2026-08-30, default 256, settable in System
    settings / set_system): at the cap new_graphics_window refuses (returns None)
    on every path — including the dev_open_window program directive — instead of
    flooding the MDI."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    assert win._get_system_param("max_graphics_windows") == 256      # default
    win._set_system_param("max_graphics_windows", 2)                 # resident + 1 extra
    s1 = win._new_graphics_window()
    assert s1 is not None
    assert win._new_graphics_window() is None                        # cap reached
    n0 = len([s for s in win._graphics_windows if s in win._mdi.subWindowList()])
    win._apply_dev_directives("dev_open_window (0, 0, 200, 150)")    # directive path capped too
    n1 = len([s for s in win._graphics_windows if s in win._mdi.subWindowList()])
    assert n1 == n0
    import pytest as _pytest
    with _pytest.raises(ValueError):
        win._set_system_param("max_graphics_windows", 0)             # fail-closed bound
    win._set_system_param("max_graphics_windows", 256)


def test_editor_font_size_applies_and_persists():
    """System settings: the monospace font size applies live to the program editor and
    open Python Editor tabs, and a NEWLY constructed editor picks the persisted value."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._act_pyedit.trigger()
    try:
        win._apply_mono_font(14)
        # The size is delivered as a WIDGET-level stylesheet rule (it outranks the app
        # QSS in Qt's cascade). The offscreen platform ships no fonts at all, so
        # fontInfo() cannot resolve here — assert the mechanism, not the rasterizer.
        assert "font-size:14pt" in win._program["edit"].styleSheet()
        assert "font-size:14pt" in win._pyedit["editor"]().styleSheet()
        e2 = win._pyedit["open_tab"]("x = 1", "later.py")        # constructed AFTER the change
        assert "font-size:14pt" in e2.styleSheet()               # persisted value picked up
    finally:
        win._apply_mono_font(10)


def test_system_settings_dialog_tree_and_pages():
    """System settings is a category tree (left, whole-picture) + one page per
    category (right), Qt Creator preferences style; selecting a tree item switches
    the page (user spec 2026-08-30)."""
    from PySide6 import QtWidgets
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    orig = QtWidgets.QDialog.exec
    QtWidgets.QDialog.exec = lambda self: QtWidgets.QDialog.Rejected
    try:
        win._open_system_settings()
    finally:
        QtWidgets.QDialog.exec = orig
    dlg = win._system_dialog
    titles = [dlg._tree.topLevelItem(i).text(0) for i in range(dlg._tree.topLevelItemCount())]
    assert titles == ["Execution", "Windows", "Display", "Editor"]
    assert dlg._stack.count() == 4
    dlg._tree.setCurrentItem(dlg._tree.topLevelItem(2))
    assert dlg._stack.currentIndex() == 2                     # tree drives the page


def test_feedback_action_links_issue_tracker():
    """Release feedback loop (user spec 2026-08-30): Help carries one entry to the GitHub tracker,
    since 1.4.0 the suggestion box. Presence only — no browser launch."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    import fullseye_suggest
    assert win._act_feedback.text() == "Suggestion box…" and win._act_feedback in win._more_menu.actions()
    assert fullseye_suggest.ISSUES.startswith("https://github.com/") and fullseye_suggest.ISSUES.endswith("/issues")


def test_ui_language_table_switches_labels_ja():
    """メッセージ表示の日英対応 (user spec 2026-08-30): 対訳は i18n.json の 'strings'
    テーブル一箇所にあり、言語切替でメニュー・ボタン・遅延ダイアログのラベルが
    差し替わる。未訳の文字列は英語のまま (graceful fallback)、en へ戻せば原文復元。"""
    from PySide6 import QtWidgets
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    win._act_pyedit.trigger()                        # lazy dialog registered via _localize
    dlg = win._pyedit_dlg
    btns = {b.text(): b for b in dlg.findChildren(QtWidgets.QPushButton)}
    run_btn = btns["Run (F5)"]
    win._apply_language("ja")
    assert win._menus["file"].title() == "ファイル(&F)"
    assert win._act_pyedit.text() == "Python エディタ…"
    assert run_btn.text() == "実行 (F5)"
    assert studio.tr("Run (F5)") == "実行 (F5)"       # module-level table lookup
    assert studio.tr("no-such-string-xyz") == "no-such-string-xyz"   # graceful fallback
    win._apply_language("en")                         # round-trip restores the baseline
    assert win._menus["file"].title() == "&File"
    assert run_btn.text() == "Run (F5)"
    assert win._act_pyedit.text() == "Python Editor…"


def test_system_settings_pages_localized_at_build():
    """環境設定はビルド時 tr() 翻訳 (毎回再構築なので registry 不要): 日本語で開くと
    カテゴリツリーが日本語になる。"""
    from PySide6 import QtWidgets
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    win._apply_language("ja")
    orig = QtWidgets.QDialog.exec
    QtWidgets.QDialog.exec = lambda self: QtWidgets.QDialog.Rejected
    try:
        win._open_system_settings()
    finally:
        QtWidgets.QDialog.exec = orig
    dlg = win._system_dialog
    titles = [dlg._tree.topLevelItem(i).text(0) for i in range(dlg._tree.topLevelItemCount())]
    assert titles == ["実行", "ウィンドウ", "表示", "エディタ"]
    win._apply_language("en")


def test_quit_confirms_when_python_editor_tab_is_dirty():
    """公開前レビュー回帰(high): パイプラインがクリーンでも Python Editor に未保存
    タブがあれば、アプリ終了(closeEvent)は確認を出す — 黙ってデータを捨てない。
    Regression: app-quit must prompt for unsaved Python-Editor tabs too."""
    from PySide6 import QtGui, QtWidgets
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._act_pyedit.trigger()
    pe = win._pyedit
    pe["open_tab"]("print('draft')", "draft.py")
    ed = pe["editor"]()
    ed.insertPlainText("# edited\n")                      # → _dirty
    assert getattr(ed, "_dirty", False)
    orig = studio.CONFIRM_HOOK
    studio.CONFIRM_HOOK = lambda parent, title, text: False       # "cancel"
    try:
        ev = QtGui.QCloseEvent(); ev.accept()
        QtWidgets.QApplication.sendEvent(win, ev)
        assert not ev.isAccepted(), "quit discarded a dirty editor tab without asking"
        studio.CONFIRM_HOOK = lambda parent, title, text: True    # "discard"
        ev = QtGui.QCloseEvent(); ev.accept()
        QtWidgets.QApplication.sendEvent(win, ev)
        assert ev.isAccepted()
    finally:
        studio.CONFIRM_HOOK = orig


def test_reapply_with_fewer_dev_windows_reclaims_stale_slots():
    """公開前レビュー回帰(medium): dev_open_window を 2→1 に減らして再 Apply したら
    旧スロットの窓は閉じる(窓リーク防止)。スニペットの直接適用(reclaim_stale 無し)
    ではプログラム窓を誤回収しない。"""
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._program["edit"].setPlainText(
        "dev_open_window (10, 20, 200, 160)\n"
        "dev_open_window (10, 240, 200, 160)\n"
        "gaussian (0.5, 0.5)\n")
    win._program["apply"]()
    slots = {getattr(s, "_fs_directive_slot", None)
             for s in win._graphics_windows if s in win._mdi.subWindowList()}
    assert {1, 2} <= slots
    win._program["edit"].setPlainText(
        "dev_open_window (10, 20, 200, 160)\ngaussian (0.5, 0.5)\n")
    win._program["apply"]()                                # fewer slots → slot 2 closes
    slots = {getattr(s, "_fs_directive_slot", None)
             for s in win._graphics_windows if s in win._mdi.subWindowList()}
    assert 1 in slots and 2 not in slots, "stale directive window leaked after re-Apply"
    # 直接適用(スニペット)は回収しない — slot 1 は残る
    win._apply_dev_directives("dev_set_lut (gray)")
    assert 1 in {getattr(s, "_fs_directive_slot", None)
                 for s in win._graphics_windows if s in win._mdi.subWindowList()}


def test_dev_directive_lines_survive_apply_roundtrip():
    """公開前レビューの根本原因回帰: Apply 後の sync_program がエディタ本文を
    モデルから再生成しても、適用済み dev_* / set_system 行は消えない(以前は
    消えて「再 Apply=ディレクティブ無し」に化けていた)。"""
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._program["edit"].setPlainText(
        "dev_open_window (10, 20, 300, 240)\ngaussian (0.5, 0.5)\n")
    win._program["apply"]()
    text = win._program["edit"].toPlainText()
    assert "dev_open_window" in text, "applied dev_* line vanished from the editor"
    win._program["apply"]()                    # 再 Apply — 窓は同スロット再利用で維持
    subs = [s for s in win._graphics_windows
            if getattr(s, "_fs_directive_slot", None) == 1
            and s in win._mdi.subWindowList()]
    assert len(subs) == 1


# --------------------------------------------------------------------------- #
# Feature inspection (2-D regions / 3-D clusters) + interactive 3-D viewer +
# disp_* program directives (2026-08-30).
# --------------------------------------------------------------------------- #
def _shapes_image():
    """Known shapes for feature checks: a filled circle r=20 at (40, 40) and a
    30-row x 10-col rectangle at rows 80:110, cols 90:100."""
    img = np.zeros((128, 128))
    yy, xx = np.mgrid[0:128, 0:128]
    img[(yy - 40) ** 2 + (xx - 40) ** 2 <= 20 * 20] = 1.0
    img[80:110, 90:100] = 1.0
    return img


def test_region_feature_table_known_shapes():
    """The 2-D feature core, checked against geometry ground truth: circle area
    ≈ πr², circularity near 1 for the circle and clearly lower for the bar,
    bbox width/height exact, centroids at the shape centres."""
    img = _shapes_image()
    objs, mode = studio.region_feature_objects(img)
    assert mode == "labels" and len(objs) == 2            # binary keeps its labeling
    headers, rows = studio.region_feature_table(
        objs, ["area", "row", "col", "width", "height", "circularity"], image=img)
    assert headers == ["#", "area", "row", "col", "width", "height", "circularity"]
    circle = next(r for r in rows if r[1] > 1000)          # largest = the circle
    bar = next(r for r in rows if r is not circle)
    assert abs(circle[1] - np.pi * 20 * 20) / (np.pi * 400) < 0.05
    assert abs(circle[2] - 40) < 1 and abs(circle[3] - 40) < 1
    assert circle[6] > 0.85 and bar[6] < 0.8               # circularity separates them
    assert (bar[4], bar[5]) == (10.0, 30.0)                # bbox width (cols) x height (rows)
    # unknown feature names are dropped, not errors
    h2, _ = studio.region_feature_table(objs, ["area", "no_such_feature"])
    assert h2 == ["#", "area"]


def test_region_feature_gray_values_and_auto_otsu():
    """Gray input auto-segments (Otsu) and the *_gray features come from
    image_gray.gray_features over each region's mask."""
    img = _shapes_image() * 0.8                            # fg 0.8 on bg 0 — gray, not binary
    objs, mode = studio.region_feature_objects(img)
    assert mode == "otsu" and len(objs) == 2
    headers, rows = studio.region_feature_table(objs, ["area", "mean_gray"], image=img)
    assert all(abs(r[2] - 0.8) < 1e-6 for r in rows)
    # without an image the gray columns are dropped silently
    h2, _ = studio.region_feature_table(objs, ["area", "mean_gray"])
    assert h2 == ["#", "area"]


def test_feature_csv_label_at_and_highlight():
    img = _shapes_image()
    objs, _ = studio.region_feature_objects(img)
    headers, rows = studio.region_feature_table(objs, ["area"])
    csv = studio.feature_table_csv(headers, rows)
    lines = csv.splitlines()
    assert lines[0] == "#,area" and len(lines) == 1 + len(objs)
    ci = studio.region_label_at(objs, 40, 40)              # circle centre
    assert ci is not None and objs[ci]["mask"][40, 40]
    assert studio.region_label_at(objs, 5, 120) is None    # background
    rgb = studio.region_highlight_rgb(img, objs, selected=ci)
    assert rgb.shape == (128, 128, 3) and 0.0 <= rgb.min() and rgb.max() <= 1.0
    # the selected region is amber-dominant (R > B), the others are teal-ish (B/G > R)
    other = objs[1 - ci]["mask"]
    assert rgb[40, 40, 0] > rgb[40, 40, 2]
    oy, ox = np.argwhere(other)[0]
    assert rgb[oy, ox, 1] >= rgb[oy, ox, 0]


def test_cluster_feature_table_known_box():
    """3-D feature core against a known box: a 1.0 x 0.5 x 0.25 grid cloud has
    those extents, OBB side lengths (sorted) and OBB volume = their product."""
    xs = np.linspace(0, 1.0, 11)
    ys = np.linspace(0, 0.5, 6)
    zs = np.linspace(0, 0.25, 4)
    P = np.array([(x, y, z) for x in xs for y in ys for z in zs])
    headers, rows = studio.cluster_feature_table(P, [np.arange(P.shape[0])])
    assert headers[0] == "#" and len(rows) == 1
    r = dict(zip(headers, rows[0]))
    assert r["n_points"] == P.shape[0]
    assert abs(r["centroid_x"] - 0.5) < 1e-6 and abs(r["centroid_z"] - 0.125) < 1e-6
    assert abs(r["extent_x"] - 1.0) < 1e-6 and abs(r["extent_y"] - 0.5) < 1e-6
    assert abs(r["obb_length"] - 1.0) < 0.02 and abs(r["obb_height"] - 0.25) < 0.02
    assert abs(r["obb_volume"] - 0.125) < 0.01
    # a 1-point cluster cannot carry an OBB -> NaN, not an exception
    _, tiny = studio.cluster_feature_table(P, [np.array([0])])
    assert np.isnan(dict(zip(headers, tiny[0]))["obb_volume"])


def test_viewer3d_camera_math_pins_known_vertices():
    """Orbit camera + orthographic projection, pinned numerically: at yaw=0 /
    pitch=0 the camera looks along +y with +z up-screen, so +x maps right,
    +z maps up, and +y is the FAR depth direction (depth grows away from
    the camera)."""
    cam = studio.viewer3d_camera(0, 0)
    xy, depth = studio.viewer3d_project(
        np.array([[0.0, 0, 0], [1.0, 0, 0], [0, 0, 1.0], [0, 1.0, 0]]),
        cam, (0, 0, 0), 1.0, 1.0, (0, 0), 100)
    assert np.allclose(xy[0], [50, 50])                     # centre stays centred
    assert np.allclose(xy[1], [95, 50])                     # +x -> right by 0.45*size
    assert np.allclose(xy[2], [50, 5])                      # +z -> up (screen y shrinks)
    assert depth[3] > depth[0]                    # +y is away from the camera (larger depth = farther)
    # yaw=90 turns +x into the depth axis
    xy2, d2 = studio.viewer3d_project(np.array([[1.0, 0, 0]]),
                                      studio.viewer3d_camera(90, 0),
                                      (0, 0, 0), 1.0, 1.0, (0, 0), 100)
    assert abs(xy2[0, 0] - 50) < 1e-6 and d2[0] > 0.99
    # zoom and pan are linear in screen space
    xy3, _ = studio.viewer3d_project(np.array([[1.0, 0, 0]]), cam,
                                     (0, 0, 0), 1.0, 2.0, (10, -5), 100)
    assert np.allclose(xy3[0], [1.0 * 0.45 * 100 * 2 + 50 + 10, 45])


def test_render_points_frame_and_cluster_colors():
    P, k = studio.demo_cluster_cloud()
    img = studio.render_points_frame(P, size=160)
    assert img.shape == (160, 160, 3) and 0.0 <= img.min() and img.max() <= 1.0
    assert (img != img[0, 0]).any(), "no points were splatted"
    # a single red point lands at the view centre
    one = studio.render_points_frame(np.zeros((1, 3)), colors=np.array([[1.0, 0, 0]]),
                                     size=64, center=(0, 0, 0), radius=1.0)
    assert one[32, 32, 0] == 1.0 and one[32, 32, 2] == 0.0
    C = studio.cluster_colors(P.shape[0], [np.arange(10), np.arange(10, 20)], selected=1)
    assert np.allclose(C[10], [0.96, 0.65, 0.14])           # selected -> amber accent
    assert C[0].max() < 0.3                                 # non-selected dimmed


def test_mesh_helpers_normals_and_edges():
    V = np.array([[0.0, 0, 0], [1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]])
    F = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]])
    N = studio.mesh_vertex_normals(V, F)
    assert N.shape == (4, 3)
    assert np.allclose(np.linalg.norm(N, axis=1), 1.0)
    E = studio.mesh_edges(F)
    assert E.shape == (6, 2)                                # tetrahedron: 6 unique edges
    assert studio.mesh_edges(F, cap=3) is None              # over the wireframe cap


def test_feature_inspection_dialog_2d_bidirectional_offscreen():
    """Ctrl+F5 dialog: the current binary result fills a sortable table; selecting
    a row re-renders the highlight overlay; clicking a region pixel selects its
    row; Copy-as-CSV fills the clipboard."""
    _app()
    from PySide6 import QtWidgets
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(64)))
    model.add_stage("otsu")
    win._actions["run_all"].trigger()
    win._actions["feature_inspection"].trigger()
    dlg = win._feature_inspection["dialog"]()
    assert dlg is not None
    f = dlg._feat
    table, feat = f["table"], f["state"]
    assert table.rowCount() == len(feat["objs"]) > 0
    assert table.columnCount() == len(feat["headers"]) >= 2
    table.selectRow(0)                                      # row -> highlight render
    assert f["view"]._data is not None
    cy, cx = feat["objs"][0]["centroid"]                    # image click -> row select
    table.clearSelection()
    f["click"](int(cx), int(cy))
    rows = {i.row() for i in table.selectedIndexes()}
    assert len(rows) == 1
    it = table.item(rows.pop(), 0)
    assert feat["objs"][it.data(_qt_userrole())]["mask"][int(cy), int(cx)]
    f["copy_csv"]()
    assert QtWidgets.QApplication.clipboard().text().startswith("#,")
    dlg.close()


def _qt_userrole():
    from PySide6 import QtCore
    return QtCore.Qt.UserRole


def test_feature_inspection_dialog_3d_clusters_offscreen():
    """3-D tab: the demo cloud clusters into 3, the table carries the cluster
    features, and selecting a row highlights that cluster in the embedded
    interactive viewer (amber accent in its color array)."""
    _app()
    from PySide6 import QtWidgets
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._feature_inspection["open"]()
    dlg = win._feature_inspection["dialog"]()
    f = dlg._feat
    P, k = studio.demo_cluster_cloud()
    f["set_cloud"](P, label="demo")
    assert f["table3"].rowCount() == k == 3
    f["table3"].selectRow(1)
    v3 = f["viewer3"]
    sel = v3._selected
    assert sel is not None
    C = studio.cluster_colors(P.shape[0], v3._clusters, sel)
    assert np.allclose(C[np.asarray(v3._clusters[sel], int)[0]], [0.96, 0.65, 0.14])
    f["copy_csv3"]()
    assert QtWidgets.QApplication.clipboard().text().splitlines()[0].startswith("#,n_points")
    dlg.close()


def test_viewer3d_widget_offscreen_points_mesh_and_keys():
    """The interactive viewer renders points and meshes through the same headless
    software path offscreen; R resets the camera, W toggles the wireframe, a
    wheel event zooms."""
    _app()
    from PySide6 import QtCore, QtGui, QtWidgets
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    v = win._viewer3d_class()
    v.resize(300, 300)
    P, _k = studio.demo_cluster_cloud()
    v.set_points(P)
    assert v.info["kind"] == "points" and v.info["n_points"] == P.shape[0]
    fr = v.frame_rgb()
    assert fr.shape[0] == fr.shape[1] and fr.shape[2] == 3
    v._yaw, v._pitch, v._zoom = 120.0, -40.0, 3.0
    v.keyPressEvent(QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_R,
                                    QtCore.Qt.NoModifier))
    assert (v._yaw, v._pitch, v._zoom) == (35.0, 25.0, 1.0)
    V = np.array([[0.0, 0, 0], [1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]])
    F = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]])
    v.set_mesh(V, F)
    assert v.info["kind"] == "mesh" and v.info["n_faces"] == 4
    assert v.info["wireframe_available"]
    v.keyPressEvent(QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_W,
                                    QtCore.Qt.NoModifier))
    assert v._wire is True
    v.deleteLater()


def test_viewer3d_window_rides_graphics_window_system():
    """View ▸ 3D viewer windows join the SAME handle numbering / cap /
    dev_set_window machinery as 2-D graphics windows."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    sub = win._open_viewer3d_window(None)                   # demo cloud
    assert sub is not None and sub in win._mdi.subWindowList()
    assert getattr(sub, "_fs_handle", None) is not None
    assert win._current_gfx is sub
    v3 = sub._fs_viewer3d
    assert v3.info["kind"] == "points" and v3.info["n_points"] > 0
    win._apply_dev_directives("dev_set_window (1)")         # back to the primary
    assert win._current_gfx is win._primary_gsub
    win._apply_dev_directives("dev_set_window (%d)" % sub._fs_handle)
    assert win._current_gfx is sub
    sub.close()


def test_disp_directives_parse_and_apply(tmp_path):
    """disp_* program directives: they are display directives (never pipeline
    stages), disp_image/disp_region draw into the current window, disp_points3d
    opens a slot-reused 3-D viewer window, a bad file logs+flashes instead of
    raising, and an unknown disp_ op is a program error."""
    _app()
    import api as _api
    names = {r["name"] for r in _api.list_ops()}
    stages, errs = studio.parse_hdev_program(
        "disp_image (1)\ngaussian (0.5, 0.5)\ndisp_points3d ('x.ply')", names)
    assert [s[0] for s in stages] == ["gaussian"] and errs == []
    _, errs2 = studio.parse_hdev_program("disp_bogus (1)", names)
    assert errs2 and "disp_bogus" in errs2[0]

    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    model.add_stage("otsu")
    win._apply_dev_directives("disp_image (1)")
    win._apply_dev_directives("disp_region")
    log = win._state["disp_log"]
    assert [r["op"] for r in log[-2:]] == ["disp_image", "disp_region"]
    assert all(r["ok"] for r in log[-2:])

    pts = tmp_path / "cloud.xyz"
    pts.write_text("\n".join("%f %f %f" % tuple(p)
                             for p in studio.demo_cluster_cloud(n_per=40)[0]))
    prog = "disp_points3d ('%s')\ngaussian (0.5, 0.5)\n" % str(pts).replace("\\", "/")
    win._program["edit"].setPlainText(prog)
    win._program["apply"]()
    subs = [s for s in win._graphics_windows
            if getattr(s, "_fs_disp3d_slot", None) == 1 and s in win._mdi.subWindowList()]
    assert len(subs) == 1 and subs[0]._fs_viewer3d.info["kind"] == "points"
    n0 = len([s for s in win._graphics_windows if s in win._mdi.subWindowList()])
    win._program["apply"]()                                 # re-Apply reuses the slot window
    n1 = len([s for s in win._graphics_windows if s in win._mdi.subWindowList()])
    assert n1 == n0
    assert "disp_points3d" in win._program["edit"].toPlainText()   # directive line survives
    win._program["edit"].setPlainText("gaussian (0.5, 0.5)\n")
    win._program["apply"]()                                 # fewer disp slots -> reclaimed
    assert not [s for s in win._graphics_windows
                if getattr(s, "_fs_disp3d_slot", None) == 1 and s in win._mdi.subWindowList()]

    win._apply_dev_directives("disp_points3d ('no_such_file_xyz.ply')")
    bad = win._state["disp_log"][-1]
    assert bad["op"] == "disp_points3d" and bad["ok"] is False and "error" in bad


def test_disp3d_python_api_headless_contract():
    """studio.disp_points3d / disp_mesh3d (the single implementation behind the
    program directives' viewer): with a running offscreen QApplication they
    return the live widget (non-blocking); the info record says what was shown."""
    _app()
    P, _k = studio.demo_cluster_cloud(n_per=30)
    w = studio.disp_points3d(P)
    assert w.info["kind"] == "points" and w.info["n_points"] == P.shape[0]
    assert w.info.get("shown") is True
    w.close(); w.deleteLater()
    V = np.array([[0.0, 0, 0], [1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]])
    F = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]])
    m = studio.disp_mesh3d(V, F)
    assert m.info["kind"] == "mesh" and m.info["n_faces"] == 4
    m.close(); m.deleteLater()


def test_suggest_cluster_tol_scales_with_spacing():
    g = np.stack(np.meshgrid(np.arange(5.0), np.arange(5.0), np.arange(5.0)),
                 axis=-1).reshape(-1, 3)                    # unit-spaced grid
    t1 = studio.suggest_cluster_tol(g)
    t2 = studio.suggest_cluster_tol(g * 10.0)               # 10x spacing -> 10x tol
    assert abs(t2 / t1 - 10.0) < 0.5
    assert studio.suggest_cluster_tol(np.zeros((1, 3))) == 0.05


# --------------------------------------------------------------------------- #
# Regression tests for the 2026-08-30 adversarial review (3-D viewer / disp_*)
# --------------------------------------------------------------------------- #
def _uv_sphere_red_near_blue_far():
    """UV sphere whose NEAR hemisphere (y < 0 at yaw=0/pitch=0, camera looks
    along +y) is red and whose far hemisphere is blue."""
    u = np.linspace(0, 2 * np.pi, 200, endpoint=False)
    v = np.linspace(1e-3, np.pi - 1e-3, 100)
    uu, vv = np.meshgrid(u, v)
    P = np.stack([np.sin(vv) * np.cos(uu), np.sin(vv) * np.sin(uu),
                  np.cos(vv)], axis=-1).reshape(-1, 3)
    C = np.where((P[:, 1] < 0)[:, None], [[1.0, 0.0, 0.0]], [[0.0, 0.0, 1.0]])
    return P, C


def test_render_points_frame_occlusion_near_over_far():
    """Painter's-algorithm regression (2026-08-30 finding: depth sort was
    inverted, far points overwrote near ones): on a red-near / blue-far UV
    sphere the visible pixels must be overwhelmingly red."""
    P, C = _uv_sphere_red_near_blue_far()
    img = studio.render_points_frame(P, colors=C, yaw=0.0, pitch=0.0, size=240,
                                     center=(0, 0, 0), radius=1.0)
    red = int(((img[:, :, 0] > 0.9) & (img[:, :, 2] < 0.1)).sum())
    blue = int(((img[:, :, 2] > 0.9) & (img[:, :, 0] < 0.1)).sum())
    assert red > 10 * max(blue, 1), "near hemisphere must occlude the far one"


def test_render_points_frame_nan_vertices_silent_and_filtered():
    """Non-finite vertices are dropped up front - no per-frame RuntimeWarning
    from the float->int splat cast, and finite points still render."""
    import warnings
    P = np.array([[0.0, 0.0, 0.0], [np.nan, 0.0, 0.0], [0.0, np.inf, 0.0]])
    C = np.array([[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        img = studio.render_points_frame(P, colors=C, size=64,
                                         center=(0, 0, 0), radius=1.0)
    assert img[32, 32, 0] == 1.0                            # finite red point survived
    # all-NaN cloud renders the empty background without warnings
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        empty = studio.render_points_frame(np.full((4, 3), np.nan), size=32)
    assert np.allclose(empty, empty[0, 0])


def test_validate_mesh_faces_contract():
    V = np.array([[0.0, 0, 0], [1.0, 0, 0], [0, 1.0, 0]])
    Vv, Ff = studio.validate_mesh_faces(V, np.array([[0, 1, 2]]))
    assert Vv.shape == (3, 3) and Ff.shape == (1, 3)
    with pytest.raises(ValueError):
        studio.validate_mesh_faces(V, np.array([[0, 1, 99]]))   # out of range
    with pytest.raises(ValueError):
        studio.validate_mesh_faces(V, np.array([[0, 1, -7]]))   # negative
    with pytest.raises(ValueError):
        studio.validate_mesh_faces(V, np.array([[0, 1]]))       # wrong shape


def test_disp_mesh3d_corrupt_faces_fail_soft(tmp_path):
    """A mesh file whose faces reference nonexistent vertices must log+flash
    (ok=False) instead of crashing the directive pass (2026-08-30 finding)."""
    _app()
    bad = tmp_path / "bad.obj"
    bad.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 100\n")
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._apply_dev_directives("disp_mesh3d ('%s')" % str(bad).replace("\\", "/"))
    rec = win._state["disp_log"][-1]
    assert rec["op"] == "disp_mesh3d" and rec["ok"] is False
    assert "error" in rec


def test_disp_image_zero_means_final_result():
    """Contract fix (2026-08-30): 'disp_image (0)' = the FINAL result exactly
    like an omitted argument (0-1=-1 used to show the raw input image)."""
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    model.add_stage("gaussian")
    model.add_stage("otsu")
    win._apply_dev_directives("disp_image (0)")
    win._apply_dev_directives("disp_image")
    win._apply_dev_directives("disp_image (1)")
    zero, omitted, one = win._state["disp_log"][-3:]
    assert zero["ok"] and omitted["ok"] and one["ok"]
    assert zero["stage"] == omitted["stage"] == len(model.stages)   # final
    assert one["stage"] == 1


def test_disp3d_relative_path_resolves_from_cwd(tmp_path, monkeypatch):
    """Relative disp_* paths resolve against the process cwd first (2026-08-30
    finding: they used to resolve only against the studio.py directory)."""
    _app()
    P = studio.demo_cluster_cloud(n_per=25)[0]
    (tmp_path / "cloud.xyz").write_text(
        "\n".join("%f %f %f" % tuple(p) for p in P))
    monkeypatch.chdir(tmp_path)
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    win._apply_dev_directives("disp_points3d ('cloud.xyz')")
    rec = win._state["disp_log"][-1]
    assert rec["op"] == "disp_points3d" and rec["ok"] is True
    assert rec["n_points"] == P.shape[0]


def test_disp3d_can_create_app_judgment(monkeypatch):
    """Headless judgment (2026-08-30 finding: QT_QPA_PLATFORM=='offscreen' was
    the only check; a display-less Linux would abort in QApplication())."""
    import sys as _sys
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setattr(_sys, "platform", "linux")
    assert studio._disp3d_can_create_app() is False         # no display -> unsafe
    monkeypatch.setenv("DISPLAY", ":0")
    assert studio._disp3d_can_create_app() is True          # X11 display
    monkeypatch.delenv("DISPLAY")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    assert studio._disp3d_can_create_app() is True          # wayland display
    monkeypatch.delenv("WAYLAND_DISPLAY")
    monkeypatch.setenv("QT_QPA_PLATFORM", "minimal")
    assert studio._disp3d_can_create_app() is True          # explicit platform
    monkeypatch.delenv("QT_QPA_PLATFORM")
    monkeypatch.setattr(_sys, "platform", "win32")
    assert studio._disp3d_can_create_app() is True          # Windows has a display


def test_disp3d_keepalive_registry_and_block_param():
    """Public API contract (2026-08-30 finding): under an existing QApplication
    a discarded return value must NOT let GC close the window - the viewer is
    registered in a module keepalive and released on close. block= is accepted."""
    _app()
    P = studio.demo_cluster_cloud(n_per=20)[0]
    w = studio.disp_points3d(P, block=False)
    assert w in studio._DISP3D_KEEPALIVE
    w.close()
    assert w not in studio._DISP3D_KEEPALIVE                # close releases the ref
    w.deleteLater()
    V = np.array([[0.0, 0, 0], [1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]])
    F = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]])
    m = studio.disp_mesh3d(V, F)
    assert m in studio._DISP3D_KEEPALIVE
    m.close(); m.deleteLater()
    assert m not in studio._DISP3D_KEEPALIVE


def test_viewer3d_wheel_event_zooms_and_resize_invalidates():
    """Real-event coverage (2026-08-30 gap): a QWheelEvent through the widget
    changes _zoom; a QResizeEvent invalidates the cached frame."""
    _app()
    from PySide6 import QtCore, QtGui, QtWidgets
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    v = win._viewer3d_class()
    v.resize(300, 300)
    v.set_points(studio.demo_cluster_cloud(n_per=30)[0])
    z0 = v._zoom
    ev = QtGui.QWheelEvent(
        QtCore.QPointF(150, 150), QtCore.QPointF(150, 150),
        QtCore.QPoint(0, 0), QtCore.QPoint(0, 120),
        QtCore.Qt.NoButton, QtCore.Qt.NoModifier,
        QtCore.Qt.ScrollUpdate, False)
    QtWidgets.QApplication.sendEvent(v, ev)
    assert v._zoom > z0                                     # wheel-up zooms in
    ev2 = QtGui.QWheelEvent(
        QtCore.QPointF(150, 150), QtCore.QPointF(150, 150),
        QtCore.QPoint(0, 0), QtCore.QPoint(0, -120),
        QtCore.Qt.NoButton, QtCore.Qt.NoModifier,
        QtCore.Qt.ScrollUpdate, False)
    QtWidgets.QApplication.sendEvent(v, ev2)
    assert abs(v._zoom - z0) < 1e-9                         # wheel-down zooms back out
    v._frame = np.zeros((4, 4, 3))
    QtWidgets.QApplication.sendEvent(
        v, QtGui.QResizeEvent(QtCore.QSize(320, 320), QtCore.QSize(300, 300)))
    assert v._frame is None                                 # resize invalidates the frame
    v.deleteLater()


def test_viewer3d_interaction_decimation_hits_budget():
    """Decimation honesty (2026-08-30 finding: stride thinning drew far fewer
    points than the advertised budget - 500,001 -> 166,667). The uniform pick
    must draw exactly DRAG_BUDGET points during a drag AND a wheel burst,
    and the full count at rest."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    v = win._viewer3d_class()
    v.resize(300, 300)
    rng = np.random.default_rng(0)
    v.set_points(rng.normal(size=(5001, 3)))
    v.DRAG_BUDGET = 1000                                    # instance override for speed
    v._drag = ("orbit", None)
    v.frame_rgb()
    assert v._n_drawn == 1000                               # exactly the budget
    v._drag = None
    v._wheeling = True                                      # wheel burst decimates too
    v.frame_rgb()
    assert v._n_drawn == 1000
    v._wheeling = False
    v.frame_rgb()
    assert v._n_drawn == 5001                               # full res at rest
    v.deleteLater()


def test_viewer3d_first_person_math_pins_known_geometry():
    """First-person camera + perspective projection, pinned numerically: a point
    straight ahead lands at the frame centre, a point behind the eye is clipped,
    perspective magnifies near offsets, and yaw=90 keeps the right-handed frame
    (right -> -y, up-screen -> +z)."""
    cam = studio.viewer3d_camera_fp(0, 0)
    xy, depth, ok = studio.viewer3d_project_persp(
        np.array([[0.0, 5.0, 0.0]]), cam, (0, 0, 0), 70.0, 100)
    assert ok[0] and np.allclose(xy[0], [50, 50]) and abs(depth[0] - 5.0) < 1e-12
    # behind the eye -> near-clipped out
    _, _, ok2 = studio.viewer3d_project_persp(
        np.array([[0.0, -5.0, 0.0]]), cam, (0, 0, 0), 70.0, 100)
    assert not ok2[0]
    # perspective: the SAME lateral offset subtends more screen when nearer
    xyn, _, _ = studio.viewer3d_project_persp(
        np.array([[1.0, 2.0, 0.0], [1.0, 8.0, 0.0]]), cam, (0, 0, 0), 70.0, 100)
    assert (xyn[0, 0] - 50) > (xyn[1, 0] - 50) > 0
    # yaw=90: +x becomes the look direction; right maps to -y, +z stays up-screen
    cam90 = studio.viewer3d_camera_fp(90, 0)
    xy9, d9, ok9 = studio.viewer3d_project_persp(
        np.array([[5.0, 0, 0], [5.0, -1.0, 0], [5.0, 0, 1.0]]),
        cam90, (0, 0, 0), 70.0, 100)
    assert ok9.all() and np.allclose(xy9[0], [50, 50]) and abs(d9[0] - 5.0) < 1e-12
    assert xy9[1, 0] > 50                                   # -y is screen-right at yaw=90
    assert xy9[2, 1] < 50                                   # +z is up (screen y shrinks)
    # the eye translates the world: same point, eye moved forward -> depth shrinks
    _, dmov, _ = studio.viewer3d_project_persp(
        np.array([[0.0, 5.0, 0.0]]), cam, (0, 2.0, 0), 70.0, 100)
    assert abs(dmov[0] - 3.0) < 1e-12


def test_viewer3d_fp_axes_follow_camera():
    """WASD basis tracks the camera: forward is the full look direction (pitch
    included), right stays horizontal regardless of pitch, up is world +z."""
    fwd, right, up = studio.viewer3d_fp_axes(0, 0)
    assert np.allclose(fwd, [0, 1, 0]) and np.allclose(right, [1, 0, 0])
    assert np.allclose(up, [0, 0, 1])
    fwd9, right9, _ = studio.viewer3d_fp_axes(90, 0)
    assert np.allclose(fwd9, [1, 0, 0]) and np.allclose(right9, [0, -1, 0])
    fwd60, right60, _ = studio.viewer3d_fp_axes(0, 60)
    c60, s60 = np.cos(np.radians(60)), np.sin(np.radians(60))
    assert np.allclose(fwd60, [0, c60, s60])                # positive pitch looks UP
    assert np.allclose(right60, [1, 0, 0])                  # strafe stays horizontal
    for v in (fwd, right, up, fwd9, right9, fwd60):
        assert abs(np.linalg.norm(v) - 1.0) < 1e-12


def test_render_points_frame_fp_splats_and_depth_cue():
    """The first-person rasteriser: a point straight ahead splats at the frame
    centre, a cloud entirely behind the eye leaves the background untouched, and
    the brightness depth cue makes the SAME red point dimmer when farther."""
    red = np.array([[1.0, 0, 0]])
    near = studio.render_points_frame_fp(np.array([[0.0, 1.0, 0.0]]), colors=red,
                                         eye=(0, 0, 0), yaw=0, pitch=0,
                                         size=64, radius=5.0)
    assert near.shape == (64, 64, 3)
    assert near[32, 32, 0] > 0.9 and near[32, 32, 2] < 0.1  # centre splat, red, barely dimmed
    far = studio.render_points_frame_fp(np.array([[0.0, 12.0, 0.0]]), colors=red,
                                        eye=(0, 0, 0), yaw=0, pitch=0,
                                        size=64, radius=5.0)
    assert 0.0 < far[32, 32, 0] < near[32, 32, 0]           # farther -> dimmer, still visible
    behind = studio.render_points_frame_fp(np.array([[0.0, -3.0, 0.0]]), colors=red,
                                           eye=(0, 0, 0), yaw=0, pitch=0,
                                           size=64, radius=5.0)
    assert np.allclose(behind, behind[0, 0])                # nothing splatted


def test_render_points_frame_fp_is_scale_free_for_tiny_scenes():
    """Regression (2026-08-31 adversarial review): the FP near plane carried an
    absolute ``max(1e-9, ...)`` floor, so a cloud of extent below ~1e-9 world
    units was entirely near-clipped (the entrance eye stands 1.5 * radius out,
    max scene depth ~2.5 * radius < 1e-9) and the walkthrough rendered
    permanently blank while the scale-free orbit view showed the same cloud
    fine. The near plane must scale with the scene radius."""
    rng = np.random.default_rng(1)
    P = rng.normal(scale=1e-12, size=(200, 3))
    c = 0.5 * (P.min(axis=0) + P.max(axis=0))
    r = float(np.linalg.norm(P - c, axis=1).max())
    assert r < 1e-9                                          # genuinely tiny scene
    eye = c - studio.viewer3d_camera_fp(0, 0)[2] * (1.5 * r)  # _fp_home placement
    img = studio.render_points_frame_fp(P, eye=eye, yaw=0, pitch=0,
                                        size=64, radius=r)
    bg = studio.render_points_frame_fp(np.zeros((0, 3)), size=64)
    assert np.isfinite(img).all()
    assert not np.allclose(img, bg)                          # something splats
    # and the huge-scale twin stays visible too (scale-free both ways)
    Pb = P * 1e24
    cb = 0.5 * (Pb.min(axis=0) + Pb.max(axis=0))
    rb = float(np.linalg.norm(Pb - cb, axis=1).max())
    eyeb = cb - studio.viewer3d_camera_fp(0, 0)[2] * (1.5 * rb)
    imgb = studio.render_points_frame_fp(Pb, eye=eyeb, yaw=0, pitch=0,
                                         size=64, radius=rb)
    assert np.isfinite(imgb).all() and not np.allclose(imgb, bg)


def test_viewer3d_first_person_widget_toggle_move_look():
    """The widget mode: F enters walking at the scene perimeter continuing the
    orbit line of sight, WASD moves along the camera axes (radius/50 per press,
    x4 with Shift), the wheel tunes the walk speed instead of zooming, drag
    looks around with the pitch clamped, R returns to the entrance, F resumes
    orbit untouched."""
    _app()
    from PySide6 import QtCore, QtGui, QtWidgets
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    v = win._viewer3d_class()
    v.resize(300, 300)
    v.set_points(studio.demo_cluster_cloud(n_per=30)[0])
    orbit0 = (v._yaw, v._pitch, v._zoom, list(v._pan))

    def key(k, mod=QtCore.Qt.NoModifier):
        v.keyPressEvent(QtGui.QKeyEvent(QtCore.QEvent.KeyPress, k, mod))

    key(QtCore.Qt.Key_F)                                    # enter first-person
    assert v._fp is True
    assert (v._fp_yaw, v._fp_pitch) == (v._yaw, v._pitch)   # continues the orbit view
    cam = studio.viewer3d_camera_fp(v._fp_yaw, v._fp_pitch)
    home = v._center - cam[2] * (1.5 * v._radius)
    assert np.allclose(v._eye, home)                        # entrance on the perimeter
    fr = v.frame_rgb()
    assert fr.shape[0] == fr.shape[1] and fr.shape[2] == 3  # perspective path renders
    step = v._radius / 50.0
    fwd, right, up = studio.viewer3d_fp_axes(v._fp_yaw, v._fp_pitch)
    key(QtCore.Qt.Key_W)                                    # forward follows the camera
    assert np.allclose(v._eye, home + fwd * step)
    key(QtCore.Qt.Key_S)                                    # and back
    assert np.allclose(v._eye, home)
    key(QtCore.Qt.Key_D, QtCore.Qt.ShiftModifier)           # Shift = x4 strafe
    assert np.allclose(v._eye, home + right * 4 * step)
    key(QtCore.Qt.Key_A, QtCore.Qt.ShiftModifier)
    key(QtCore.Qt.Key_Q)                                    # down = -world z
    assert np.allclose(v._eye, home - up * step)
    key(QtCore.Qt.Key_Space)                                # Space = up, back home
    assert np.allclose(v._eye, home)
    # turn the camera: W now moves along the NEW look direction
    v._fp_yaw, v._fp_pitch = 90.0, 0.0
    key(QtCore.Qt.Key_W)
    assert np.allclose(v._eye, home + np.array([step, 0.0, 0.0]))
    # wheel tunes the walk speed, NOT the orbit zoom
    ev = QtGui.QWheelEvent(
        QtCore.QPointF(150, 150), QtCore.QPointF(150, 150),
        QtCore.QPoint(0, 0), QtCore.QPoint(0, 120),
        QtCore.Qt.NoButton, QtCore.Qt.NoModifier,
        QtCore.Qt.ScrollUpdate, False)
    QtWidgets.QApplication.sendEvent(v, ev)
    assert v._fp_speed > 1.0 and v._zoom == orbit0[2]

    class _Move:                                            # minimal mouse-move stand-in
        def __init__(self, x, y):
            self._p = QtCore.QPointF(x, y)

        def position(self):
            return self._p

    v._fp_yaw, v._fp_pitch = 0.0, 0.0
    v._drag = ("orbit", QtCore.QPoint(10, 10))
    v.mouseMoveEvent(_Move(30, 4))                          # drag right+up
    assert abs(v._fp_yaw - 0.35 * 20) < 1e-9                # turns right
    assert abs(v._fp_pitch - 0.35 * 6) < 1e-9               # looks up
    v._fp_pitch = 88.0
    v.mouseMoveEvent(_Move(30, -400))
    assert v._fp_pitch == 89.0                              # pitch clamp
    v._drag = None
    key(QtCore.Qt.Key_R)                                    # R = back to the entrance
    assert np.allclose(v._eye, home) and v._fp is True
    key(QtCore.Qt.Key_F)                                    # leave: orbit untouched
    assert v._fp is False
    assert (v._yaw, v._pitch, v._zoom, list(v._pan)) == orbit0
    v.deleteLater()


def test_fp_headless_math_fov_move_and_edge_clip():
    """Headless first-person math: FOV clamp, held-key-set movement vector,
    wireframe near-plane edge clip."""
    # FOV: one keypress adds FP_FOV_STEP, clamped into [FP_FOV_MIN, FP_FOV_MAX]
    assert studio.fp_fov_adjust(70, 5) == 75.0
    assert studio.fp_fov_adjust(98, 5) == studio.FP_FOV_MAX == 100.0
    assert studio.fp_fov_adjust(42, -5) == studio.FP_FOV_MIN == 40.0
    assert studio.FP_FOV_MIN <= studio.FP_FOV_DEFAULT <= studio.FP_FOV_MAX
    # movement: sum of FP_MOVES over the held set, in the fp (fwd, right, up) basis
    fwd, right, up = studio.viewer3d_fp_axes(30.0, 10.0)
    assert np.allclose(studio.fp_move_vector({"W"}, 30.0, 10.0), fwd)
    assert np.allclose(studio.fp_move_vector({"W", "S"}, 30.0, 10.0), 0.0)
    assert np.allclose(studio.fp_move_vector({"W", "D"}, 30.0, 10.0), fwd + right)
    assert np.allclose(studio.fp_move_vector({"Space", "Q"}, 30.0, 10.0), 0.0)
    assert np.allclose(studio.fp_move_vector(set(), 0.0, 0.0), 0.0)
    assert np.allclose(studio.fp_move_vector({"nope"}, 0.0, 0.0), 0.0)  # unknown: ignored
    # wireframe clip: an edge survives only when BOTH endpoints are visible
    edges = np.array([[0, 1], [1, 2], [2, 0]])
    vis = np.array([True, True, False])
    assert studio.fp_visible_edge_mask(edges, vis).tolist() == [True, False, False]
    assert studio.fp_visible_edge_mask(np.zeros((0, 2), int), vis).shape == (0,)


def test_viewer3d_fp_fov_keys_and_reset():
    """Widget FOV wiring: +/- (and [ ] / unshifted =) adjust the walkthrough
    FOV inside 40°-100°, the perspective render actually uses it, and R (the
    entrance reset) restores the default."""
    _app()
    from PySide6 import QtCore, QtGui
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    v = win._viewer3d_class()
    v.resize(240, 240)
    v.set_points(studio.demo_cluster_cloud(n_per=40)[0])

    def key(k, mod=QtCore.Qt.NoModifier):
        v.keyPressEvent(QtGui.QKeyEvent(QtCore.QEvent.KeyPress, k, mod))

    key(QtCore.Qt.Key_F)                                    # enter first-person
    assert v._fp_fov == studio.FP_FOV_DEFAULT
    key(QtCore.Qt.Key_Plus)
    assert v._fp_fov == studio.FP_FOV_DEFAULT + studio.FP_FOV_STEP
    key(QtCore.Qt.Key_BracketLeft)                          # [ narrows too
    key(QtCore.Qt.Key_Minus)
    assert v._fp_fov == studio.FP_FOV_DEFAULT - studio.FP_FOV_STEP
    for _ in range(30):
        key(QtCore.Qt.Key_Minus)
    assert v._fp_fov == studio.FP_FOV_MIN                   # clamped at the bottom
    narrow = v.frame_rgb()
    for _ in range(30):
        key(QtCore.Qt.Key_Equal)                            # unshifted + on US layouts
    assert v._fp_fov == studio.FP_FOV_MAX                   # clamped at the top
    wide = v.frame_rgb()
    assert not np.array_equal(narrow, wide)                 # the render uses the FOV
    key(QtCore.Qt.Key_R)                                    # entrance reset includes FOV
    assert v._fp_fov == studio.FP_FOV_DEFAULT
    key(QtCore.Qt.Key_F)                                    # orbit mode: keys untouched
    v.deleteLater()


def test_viewer3d_fp_smooth_walk_timer_key_set():
    """Smooth walking: a press gives one immediate step and joins the held-key
    set driving the ~30 ms timer; auto-repeat events are ignored; a release
    empties the set and stops the timer; focus loss or leaving first-person
    can never leave a key stuck."""
    _app()
    from PySide6 import QtCore, QtGui
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    v = win._viewer3d_class()
    v.resize(240, 240)
    v.set_points(studio.demo_cluster_cloud(n_per=40)[0])

    def key(k, mod=QtCore.Qt.NoModifier, autorep=False, release=False):
        t = QtCore.QEvent.KeyRelease if release else QtCore.QEvent.KeyPress
        ev = QtGui.QKeyEvent(t, k, mod, "", autorep)
        (v.keyReleaseEvent if release else v.keyPressEvent)(ev)

    key(QtCore.Qt.Key_F)                                    # enter first-person
    home = v._eye.copy()
    step = v._radius / 50.0
    fwd, right, _up = studio.viewer3d_fp_axes(v._fp_yaw, v._fp_pitch)
    key(QtCore.Qt.Key_W)                                    # immediate first step
    assert np.allclose(v._eye, home + fwd * step)
    assert v._fp_keys == {"W"} and v._move_timer.isActive()
    key(QtCore.Qt.Key_W, autorep=True)                      # OS auto-repeat: ignored
    assert np.allclose(v._eye, home + fwd * step)
    key(QtCore.Qt.Key_D)                                    # second held key
    assert v._fp_keys == {"W", "D"}
    v._move_timer.stop()                                    # Stop the real 30 ms timer / 手動 tick と競合させない
    eye0 = v._eye.copy()
    v._move_tick()                                          # one tick walks the diagonal
    assert np.allclose(v._eye, eye0 + (fwd + right) * step)
    v._fp_mods = QtCore.Qt.ShiftModifier                    # Shift boost applies per tick
    eye1 = v._eye.copy()
    v._move_tick()
    assert np.allclose(v._eye, eye1 + (fwd + right) * 4 * step)
    v._fp_mods = QtCore.Qt.NoModifier
    v._move_timer.start()                                   # Resume for the held-key contract / timer の契約検査を続ける
    key(QtCore.Qt.Key_D, release=True)
    assert v._fp_keys == {"W"} and v._move_timer.isActive()
    key(QtCore.Qt.Key_W, release=True, autorep=True)        # auto-repeat release: ignored
    assert v._fp_keys == {"W"}
    key(QtCore.Qt.Key_W, release=True)
    assert v._fp_keys == set() and not v._move_timer.isActive()
    key(QtCore.Qt.Key_W)                                    # stuck-key guard: focus loss
    v.focusOutEvent(QtGui.QFocusEvent(QtCore.QEvent.FocusOut))
    assert v._fp_keys == set() and not v._move_timer.isActive()
    key(QtCore.Qt.Key_S)
    key(QtCore.Qt.Key_F)                                    # leaving FP releases all
    assert v._fp is False
    assert v._fp_keys == set() and not v._move_timer.isActive()
    v.deleteLater()


def test_viewer3d_fp_wireframe_perspective_and_near_clip():
    """The mesh wireframe overlay now draws in first-person (perspective
    projection), and a mesh entirely behind the eye draws no wire at all —
    the per-segment near-plane clip, end to end through paintEvent."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    v = win._viewer3d_class()
    v.resize(240, 240)
    V = np.array([[0.0, 0, 0], [1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]])
    F = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]])
    v.set_mesh(V, F)
    v.toggle_first_person()
    assert v._fp is True
    base = v.grab().toImage()
    v._wire = True
    v._repaint()
    wired = v.grab().toImage()
    assert wired != base                        # wire overlay visible while walking
    # walk far past the mesh, keep looking forward: every vertex is now behind
    # the eye, so every segment is near-clipped and the wire adds nothing
    fwd, _r, _u = studio.viewer3d_fp_axes(v._fp_yaw, v._fp_pitch)
    v._eye = v._center + fwd * (3.0 * v._radius)
    v._wire = False
    v._repaint()
    plain_behind = v.grab().toImage()
    v._wire = True
    v._repaint()
    wired_behind = v.grab().toImage()
    assert wired_behind == plain_behind
    v.deleteLater()


def test_viewer3d_height_ramp_cached_and_bit_identical():
    """Plain-cloud height ramp: computed once per cloud in the widget (it cost
    a measured 7.4 ms per frame at 100k pts — 28% of the frame — when
    recomputed inside every render), with the full-resolution frame
    bit-identical to the renderer's own internal ramp path, invalidation on a
    new cloud, and NaN vertices unable to poison the normalization."""
    _app()
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    v = win._viewer3d_class()
    v.resize(200, 200)
    rng = np.random.default_rng(5)
    P = rng.normal(size=(500, 3))
    v.set_points(P)                                        # no colors: height ramp
    frame = v.frame_rgb()
    assert v._ramp is not None and v._ramp.shape == (500, 3)
    size = max(64, min(v.width(), v.height()) or 480)
    direct = studio.render_points_frame(
        P, colors=None, yaw=v._yaw, pitch=v._pitch, zoom=v._zoom,
        pan=v._pan, size=size, point_px=2, center=v._center, radius=v._radius)
    assert np.array_equal(frame, direct)                   # bit-identical output
    ramp0 = v._ramp
    v.frame_rgb()
    assert v._ramp is ramp0                                # cached, not recomputed
    v.set_points(P * 2.0)                                  # new cloud invalidates
    assert v._ramp is None
    v.frame_rgb()
    assert v._ramp is not None
    Pn = P.copy(); Pn[0] = np.nan                          # NaN vertex in the cloud
    v.set_points(Pn)
    f = v.frame_rgb()
    assert np.isfinite(f).all()
    ref = studio.render_points_frame(
        Pn, colors=None, yaw=v._yaw, pitch=v._pitch, zoom=v._zoom,
        pan=v._pan, size=size, point_px=2, center=v._center, radius=v._radius)
    assert np.array_equal(f, ref)                          # still matches in-render ramp
    v.deleteLater()


def test_feature_inspection_reopen_releases_old_dialog():
    """Leak regression (2026-08-30 finding): Ctrl+F5 reopen must destroy the
    previous dialog (WA_DeleteOnClose + deleteLater), not stack hidden copies
    holding their feature dicts."""
    _app()
    import shiboken6
    from PySide6 import QtCore
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    model.add_stage("otsu")
    win._actions["run_all"].trigger()
    d1 = win._feature_inspection["open"]()
    d2 = win._feature_inspection["open"]()
    assert win._feature_inspection["dialog"]() is d2
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    assert not shiboken6.isValid(d1), "reopen must destroy the previous dialog"
    assert shiboken6.isValid(d2)
    d2.close()                                              # WA_DeleteOnClose set
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    assert not shiboken6.isValid(d2)
    assert win._feature_inspection["dialog"]() is None      # stale ref cleared


def _qt_descending():
    from PySide6 import QtCore
    return QtCore.Qt.DescendingOrder


def test_feature_inspection_sorted_table_keeps_region_mapping():
    """Row<->region integrity after a column sort (2026-08-30 gap, previously
    verified by hand): sorting the table must keep every row's UserRole obj
    index, the amber highlight must land on the SELECTED region's pixels, and
    an image click must select the matching (sorted) row."""
    _app()
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(64)))
    model.add_stage("otsu")
    win._actions["run_all"].trigger()
    win._feature_inspection["open"]()
    dlg = win._feature_inspection["dialog"]()
    f = dlg._feat
    table, feat = f["table"], f["state"]
    assert table.rowCount() >= 2
    area_col = feat["headers"].index("area")
    table.sortItems(area_col, _qt_descending())             # sort by area, descending
    # every row still maps to the right object: the row's area cell must equal
    # the mapped object's area
    for r in range(table.rowCount()):
        idx = table.item(r, 0).data(_qt_userrole())
        assert float(table.item(r, area_col).data(_qt_editrole())) == pytest.approx(
            float(feat["objs"][idx]["area"]), rel=1e-4)
    table.selectRow(table.rowCount() - 1)                   # smallest region
    sel = table.item(table.rowCount() - 1, 0).data(_qt_userrole())
    rgb = f["view"]._data
    cy, cx = (int(c) for c in feat["objs"][sel]["centroid"])
    # amber highlight actually rendered on the selected region (not just any render)
    assert rgb is not None and rgb[cy, cx, 0] > rgb[cy, cx, 2]
    other = next(i for i in range(len(feat["objs"])) if i != sel)
    oy, ox = (int(c) for c in feat["objs"][other]["centroid"])
    assert rgb[oy, ox, 1] >= rgb[oy, ox, 0]                 # others stay teal-ish
    # image click selects the sorted row that carries this obj index
    table.clearSelection()
    f["click"](cx, cy)
    rows = {i.row() for i in table.selectedIndexes()}
    assert len(rows) == 1
    assert table.item(rows.pop(), 0).data(_qt_userrole()) == sel
    dlg.close()


def _qt_editrole():
    from PySide6 import QtCore
    return QtCore.Qt.EditRole


# --------------------------------------------------------------------------- #
# volume_to_shell_points — CT/volume file -> walkable shell cloud (headless)   #
# --------------------------------------------------------------------------- #
def test_volume_to_shell_points_ball_geometry():
    """A bright ball becomes a shell of points on (near) the sphere surface,
    in physical units, with intensity colors."""
    z, y, x = np.mgrid[0:48, 0:48, 0:48].astype(np.float64)
    ball = (((z - 24) ** 2 + (y - 24) ** 2 + (x - 24) ** 2) <= 14.0 ** 2)
    vol = np.where(ball, 1.0, 0.0)
    P, C, info = studio.volume_to_shell_points(vol, spacing=(2.0, 1.0, 1.0))
    assert P.shape[1] == 3 and C.shape == (len(P), 3)
    assert info["downsampled_by"] == 1 and info["n_points"] == len(P)
    # points come back in WORLD (x, y, z) order, so the sz=2 spacing stretches
    # the THIRD component (world up), not the first.
    center = P.mean(axis=0)
    assert np.allclose(center, [24.0, 24.0, 24 * 2.0], atol=0.5)
    assert abs(float(P[:, 2].max() - P[:, 2].min()) - 2.0 * 28.0) < 4.5
    assert abs(float(P[:, 1].max() - P[:, 1].min()) - 28.0) < 2.5
    assert abs(float(P[:, 0].max() - P[:, 0].min()) - 28.0) < 2.5
    assert np.all((C >= 0.0) & (C <= 1.0))


def test_volume_to_shell_points_decimates_and_reports():
    """An over-budget shell triggers factor-2 pooling, reported in info."""
    z, y, x = np.mgrid[0:64, 0:64, 0:64].astype(np.float64)
    ball = (((z - 32) ** 2 + (y - 32) ** 2 + (x - 32) ** 2) <= 24.0 ** 2)
    vol = np.where(ball, 1.0, 0.0)
    P, _C, info = studio.volume_to_shell_points(vol, max_points=500)
    assert info["downsampled_by"] >= 2
    assert len(P) <= 4000                          # far below the raw ~7k shell


def test_volume_to_shell_points_fail_closed():
    with pytest.raises(ValueError, match="3-D"):
        studio.volume_to_shell_points(np.zeros((4, 4)))
    with pytest.raises(ValueError, match="constant"):
        studio.volume_to_shell_points(np.full((6, 6, 6), 0.5))
    bad = np.zeros((4, 4, 4)); bad[0, 0, 0] = np.nan
    with pytest.raises(ValueError, match="non-finite"):
        studio.volume_to_shell_points(bad)


def test_volume_to_shell_points_returns_world_xyz_not_array_zyx():
    """Regression (2026-09-02): the shell cloud came back in the volume's ARRAY
    order (z, y, x) while every consumer — viewer3d_project / _persp,
    render_points_frame's height ramp, viewer3d_fp_axes (world up = +z) — reads
    the THIRD component as world up. A volume that is tall in z therefore
    displayed lying on its side.

    Measured before the fix, for the 40x8x8 pillar below:
        P.max(0) - P.min(0) == [39, 1, 1]   (long axis first = (z, y, x))
    after:
        P.max(0) - P.min(0) == [1, 1, 39]   (long axis on world up)
    """
    vol = np.zeros((40, 8, 8), np.float32)
    vol[:, 3:5, 3:5] = 1.0                              # a pillar 40 voxels tall in z
    P, _C, info = studio.volume_to_shell_points(vol)
    extent = P.max(axis=0) - P.min(axis=0)
    assert info["axis_order"] == "xyz"                  # the convention is assertable
    # world up (component 3) is the LONG axis; the two horizontal axes are thin
    assert extent[2] == pytest.approx(39.0)
    assert extent[0] < 2.0 and extent[1] < 2.0
    assert int(np.argmax(extent)) == 2


def test_volume_to_shell_points_spacing_is_reversed_with_the_indices():
    """Anisotropic spacing must follow the (z,y,x)->(x,y,z) flip: sz scales the
    world-up extent, sx the world-x extent. Reversing only one of the two would
    silently scale the wrong axis (a plausible-looking but wrong size)."""
    vol = np.zeros((40, 8, 8), np.float32)
    vol[:, 3:5, 3:5] = 1.0
    P, _C, _i = studio.volume_to_shell_points(vol, spacing=(3.0, 1.0, 5.0))
    extent = P.max(axis=0) - P.min(axis=0)
    assert extent[2] == pytest.approx(39.0 * 3.0)       # sz -> world z
    assert extent[0] == pytest.approx(1.0 * 5.0)        # sx -> world x
    assert extent[1] == pytest.approx(1.0)              # sy -> world y


def test_volume_to_shell_points_height_ramp_follows_the_tall_axis():
    """Consumer-level proof: render_points_frame's default (colors=None) height
    ramp reads P[:, 2]. With the old (z, y, x) order the ramp coloured by the
    x index, which for this pillar spans 2 voxels -> 2 distinct colours;
    with world (x, y, z) it spans the 40 slices -> 40 distinct colours."""
    import imgio
    vol = np.zeros((40, 8, 8), np.float32)
    vol[:, 3:5, 3:5] = 1.0
    P, _C, _i = studio.volume_to_shell_points(vol)
    z = P[:, 2]
    t = (z - z.min()) / (z.max() - z.min())
    ramp = imgio.apply_cmap(t.reshape(1, -1), name="viridis")[0]
    assert len(np.unique(ramp, axis=0)) == 40           # was 2 before the fix
    # and the rendered frame is genuinely non-empty (the cloud reaches the canvas)
    img = studio.render_points_frame(P, size=64, point_px=1)
    assert img.shape == (64, 64, 3) and len(np.unique(img.reshape(-1, 3), axis=0)) > 1


def test_volume_to_shell_points_rejects_bad_spacing():
    """fail-closed: the axis flip multiplies index by spacing axis-for-axis, so a
    wrong-length / non-positive spacing must raise instead of broadcasting."""
    vol = np.zeros((16, 16, 16), np.float32)
    vol[4:12, 4:12, 4:12] = 1.0
    with pytest.raises(ValueError, match="length 3"):
        studio.volume_to_shell_points(vol, spacing=(1.0, 1.0))
    with pytest.raises(ValueError, match="finite and positive"):
        studio.volume_to_shell_points(vol, spacing=(1.0, 0.0, 1.0))
    with pytest.raises(ValueError, match="finite and positive"):
        studio.volume_to_shell_points(vol, spacing=(1.0, -2.0, 1.0))
    with pytest.raises(ValueError, match="length-3"):
        studio.volume_to_shell_points(vol, spacing="abc")


def test_volume_to_shell_points_reports_original_shape_for_list_input():
    """Regression: info['shape'] fell back to `v.shape` for inputs without a
    .shape attribute — but `v` had been reassigned by the decimation loop, so
    a list input reported the DOWNSAMPLED shape instead of the original."""
    vol = np.zeros((32, 32, 32))
    vol[8:24, 8:24, 8:24] = 1.0
    _P, _C, info = studio.volume_to_shell_points(vol.tolist(), max_points=10)
    assert info["downsampled_by"] >= 2                 # decimation genuinely ran
    assert info["shape"] == (32, 32, 32)               # original, not downsampled


def test_video_cube_panel_opens_and_responds_headless(tmp_path, monkeypatch):
    """Tools ▸ Video cube: デモのクリップで立方体が描かれ、ドラッグで視点が変わり、断面のクリックでフレームが飛ぶ。"""
    import numpy as np
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])  # noqa: F841
    win, _model = studio.build_window()
    assert hasattr(win, "_act_video_cube") and "cube" in win._act_video_cube.text().lower()
    dlg = win._open_video_cube_panel()
    st = dlg._state
    assert st["clip"].shape == (48, 96, 128) and st["A"].shape == st["clip"].shape
    assert st["A"].max() == 1.0
    yaw0 = st["yaw"]
    dlg._on_drag(40.0, -10.0)
    assert st["yaw"] != yaw0 and 0.0 <= st["pitch"] <= 89.0
    dlg._show_frame(17)
    assert st["t"] == 17
    dlg._plane.setCurrentIndex(0); dlg._pos.setValue(25)
    assert st["cut"].shape == (48, 128)
    dlg._mode.setCurrentIndex(1)                                   # dark = z-stack reading of the same clip
    assert st["A"].shape == st["clip"].shape
    p = tmp_path / "clip.npy"
    np.save(p, np.random.default_rng(0).random((6, 20, 24)))
    clip, name = dlg._load_file(str(p))
    assert clip.shape == (6, 20, 24) and name == "clip.npy"
    dlg.close()

def test_inspect_result_shows_tables_tuples_and_series_not_contours():
    """dict は「輪郭 0 本」ではなく表として欄ごとに出す(台帳 op の大半は表を返す)。組・列・その他も種類で出す。"""
    t = studio.inspect_result({"distance": np.arange(6.0).reshape(2, 3), "t": 0.25, "ok": True})
    assert t["kind"] == "table" and t["n_fields"] == 3
    assert t["fields"]["distance"].startswith("array 2×3 float64") and t["fields"]["t"] == "0.25"
    assert studio.image_info_summary(t).startswith("table · 3 fields: distance, t, ok")
    assert "  distance: array 2×3" in studio.format_inspection(t)
    assert studio.inspect_result({"cs": [1, 2]})["kind"] == "contour"
    m = studio.inspect_result((np.zeros((4, 3)), np.zeros((2, 3), int)))
    assert m["kind"] == "tuple" and m["n_items"] == 2
    s = studio.inspect_result(np.arange(5.0))
    assert s["kind"] == "series" and s["length"] == 5
    assert studio.inspect_result("abc")["kind"] == "object"
