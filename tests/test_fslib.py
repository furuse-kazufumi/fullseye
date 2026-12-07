"""L1 contracts — the typed model, backend selection, and the differential gate.

These tests are the de-risking evidence for ``docs/FSCRIPT_DECISION.md``: they
prove that a native backend can be swapped in behind the same operator name and
*proven equivalent* to the numpy reference, which is the mechanism the whole
staged-native plan rests on.  If this stops holding, the plan's kill criteria
(section 6 of the decision doc) are triggered.
"""
from __future__ import annotations

import numpy as np
import pytest

import fslib
from fslib import FImage, Region, FsBackendError, FsTypeError, FsValueError  # noqa: F401

HAVE_CV2 = "cv2" in fslib.backends_for("gauss")
needs_cv2 = pytest.mark.skipif(not HAVE_CV2, reason="OpenCV not installed")


def scene(h=256, w=256, n=12, seed=3):
    """Bright discs on a gradient — deterministic, 8-bit like a real camera."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    img = 40 + 20 * (xx / (w - 1))
    cols = int(np.ceil(np.sqrt(n)))
    rows = int(np.ceil(n / cols))
    k = 0
    for r in range(rows):
        for c in range(cols):
            if k >= n:
                break
            cy, cx = (r + 0.5) * h / rows, (c + 0.5) * w / cols
            rr = 7 * rng.uniform(0.8, 1.3)
            img[(yy - cy) ** 2 + (xx - cx) ** 2 <= rr * rr] = 220
            k += 1
    return FImage.from_u8(np.clip(img, 0, 255).astype(np.uint8))


# --------------------------------------------------------------------------- #
# Claim 1: the sort and the value range are carried, not guessed
# --------------------------------------------------------------------------- #
def _measured_part_area(frame: np.ndarray) -> float:
    """Area of the largest object — what an inspection actually reports."""
    objs = fslib.connection(fslib.threshold(FImage.from_u8(frame), 0.4, 1.0))
    areas, _, _ = fslib.region_features(objs)
    return float(areas.max())


def test_threshold_is_independent_of_unrelated_bright_pixels():
    """The defect `fscript._norm01` has (area 256 -> 1), fixed by construction.

    A hot pixel is still *detected* — that is correct, it is above threshold.
    What must not happen is the threshold's meaning shifting, which is what
    dividing by the frame maximum does: it rescales every other pixel.
    """
    part = np.zeros((32, 32), dtype=np.uint8); part[8:24, 8:24] = 120
    hot = part.copy(); hot[0, 0] = 250
    assert _measured_part_area(part) == 16 * 16
    assert _measured_part_area(hot) == 16 * 16, (
        "a hot pixel elsewhere in the frame must not change the measured part")

    # …and the language layer now shares this typed model (fscript loads onto
    # fslib), so the same recipe run through fscript AGREES: the measured part is
    # 256 whether or not a hot pixel is present.  (An executable cross-check of
    # the L1/L2 boundary, not a claim about fslib.)
    import fscript
    src = ("R := threshold(Image, 0.4, 1.0)\nObjs := connection(R)\n"
           "Big := select_shape(Objs, 'area', 50, 1000000)\n"
           "A := area(select_obj(Big, 0))")
    part_area = fscript.run(src, images={"Image": FImage.from_u8(part)}).vars["A"]
    hot_area = fscript.run(src, images={"Image": FImage.from_u8(hot)}).vars["A"]
    assert part_area == hot_area == 16 * 16


def test_value_range_comes_from_the_sensor_not_the_content():
    dark = np.full((8, 8), 100, dtype=np.uint8)
    img = FImage.from_u8(dark)
    assert img.absolute(0.5) == pytest.approx(127.5)      # 0..255, not 0..100


def test_a_binary_valued_image_is_still_an_image():
    binary_looking = np.zeros((16, 16), dtype=np.uint8); binary_looking[4:8, 4:8] = 255
    img = FImage.from_u8(binary_looking)
    assert isinstance(img, FImage) and not isinstance(img, Region)


@pytest.mark.parametrize("value", ["image", "region", "objectset"])
def test_iconic_values_have_no_truth_value(value):
    img = scene(64, 64, 4)
    v = {"image": img,
         "region": fslib.threshold(img, 0.5, 1.0),
         "objectset": fslib.connection(fslib.threshold(img, 0.5, 1.0))}[value]
    with pytest.raises(FsTypeError):
        bool(v)


def test_operators_reject_the_wrong_sort():
    img = scene(64, 64, 4)
    with pytest.raises(FsTypeError):
        fslib.connection(img)                      # an image is not a Region
    with pytest.raises(FsTypeError):
        fslib.gauss(fslib.threshold(img, 0.5, 1.0), 1.0)   # a Region is not an image


def test_gauss_rejects_out_of_domain_sigma_before_backend(monkeypatch):
    img = fslib.FImage(np.ones((2, 2)), value_range=(0.0, 1.0))

    def unexpected_backend_call(*args, **kwargs):
        raise AssertionError("gauss backend was called for an invalid radius")

    monkeypatch.setattr(fslib.ndi, "gaussian_filter", unexpected_backend_call)
    with fslib.profile("reference"):
        for sigma in (2.0e18, 1.0e300):
            with pytest.raises(FsValueError, match="2\\^31"):
                fslib.gauss(img, sigma)


def test_gauss_preserves_backend_behavior_outside_the_radius_check():
    """Only the finite radius limit is new; old backend results remain valid. / 半径の有限値域だけを追加し、従来の backend の結果を保つ。"""
    pixels = np.array([[1.0, 2.0], [3.0, 4.0]])
    img = fslib.FImage(pixels, value_range=(0.0, 1.0))
    with fslib.profile("reference"):
        for sigma in (0.0, -1.0, float("nan")):
            got = fslib.gauss(img, sigma)
            np.testing.assert_array_equal(got.pixels, pixels)


# --------------------------------------------------------------------------- #
# Claim 2: one operator, several backends, selected by profile
# --------------------------------------------------------------------------- #
def test_studio_runs_what_the_line_will_run():
    """What the designer sees must be what ships — studio prefers the native
    backend, not the oracle."""
    assert fslib.current_profile() == "studio"
    if HAVE_CV2:
        with fslib.profile("studio"):
            assert fslib.gauss(scene(64, 64, 4), 1.0).pixels is not None
        # studio and industrial must select the same backend when one exists
        img = scene(128, 128, 6)
        with fslib.profile("studio"):
            a = fslib.gauss(img, 1.5).pixels
        with fslib.profile("industrial"):
            b = fslib.gauss(img, 1.5).pixels
        assert np.array_equal(a, b), "studio must not diverge from what ships"


def test_reference_profile_is_the_oracle():
    with fslib.profile("reference"):
        assert fslib.gauss(scene(64, 64, 4), 1.0) is not None


@needs_cv2
def test_industrial_profile_uses_the_native_backend():
    with fslib.profile("industrial"):
        assert fslib.gauss(scene(64, 64, 4), 1.0) is not None


def test_industrial_profile_refuses_to_degrade_silently():
    """An operator with no native backend must fail loudly, not run slowly."""
    @fslib.op("numpy_only_demo", "numpy")
    def _impl(img):
        return img
    try:
        with fslib.profile("industrial"):
            with pytest.raises(FsBackendError, match="no backend for profile"):
                fslib._dispatch("numpy_only_demo", scene(32, 32, 1))
    finally:
        fslib._REGISTRY.pop("numpy_only_demo", None)


def test_profile_is_restored_after_the_block():
    with fslib.profile("industrial"):
        pass
    assert fslib.current_profile() == "studio"


# --------------------------------------------------------------------------- #
# Fail-closed vs fail-open — the difference between a search engine and a line
# --------------------------------------------------------------------------- #
def test_the_evolution_registry_is_fail_open_and_fslib_must_not_be():
    """The 650-op registry deliberately swallows op failures.

    ``backends._safe`` wraps every op in ``except Exception: out = None`` and
    ``backend_safe.sanitize`` then returns a *valid, benign value of the declared
    sort* — for a region that is an empty region.  For the evolution search this
    is right: a candidate that raises should score badly, not kill the run.

    On a production line the same behaviour means a missing dependency or a
    degenerate frame silently reports **no defects found**, and every part
    passes.  That is fail-open on the judgement itself.

    This test pins both halves: the registry's behaviour (so a change is noticed)
    and fslib's opposite guarantee.
    """
    import backend_safe

    # The registry's contract: a failed op becomes an empty region, not an error.
    empty = backend_safe.sanitize(None, np.zeros((16, 16)), "region")
    assert isinstance(empty, np.ndarray) and empty.sum() == 0.0
    assert backend_safe.fallback(np.zeros((16, 16)), "feature") == 0.0

    # fslib's contract: no result is an error, never a benign-looking value.
    # (see also test_missing_dependency_degrades_studio_but_stops_the_line)
    @fslib.op("always_raises_demo", "numpy")
    def _boom(img):
        raise RuntimeError("backend exploded")
    try:
        with fslib.profile("reference"):
            with pytest.raises(RuntimeError):
                fslib._dispatch("always_raises_demo", scene(32, 32, 1))
    finally:
        fslib._REGISTRY.pop("always_raises_demo", None)


# --------------------------------------------------------------------------- #
# Load-time self-check — a runtime must verify a working backend for every op a
# recipe uses BEFORE it becomes READY (docs/FSCRIPT_DECISION.md 1.6b / R-4).
# Name existence is not availability.
# --------------------------------------------------------------------------- #
def test_require_ready_passes_when_every_op_has_a_backend():
    # numpy is always importable, so the reference profile is always ready.
    # (These are the dispatchable primitives; select_shape is a composite over
    # measure_all, not a registry op, so it is not part of the backend check.)
    ops = ["gauss", "threshold", "connection", "measure_all"]
    assert fslib.unmet_ops(ops, "reference") == []
    fslib.require_ready(ops, "reference")               # must not raise


def test_require_ready_refuses_a_recipe_with_an_unbacked_op():
    """The industrial profile has no numpy fallback, so a numpy-only op is unmet
    there and the runtime refuses to start — while studio degrades to numpy."""
    @fslib.op("numpy_only_demo", "numpy")
    def _impl(img):
        return img
    try:
        assert "numpy_only_demo" in fslib.unmet_ops(["numpy_only_demo"], "industrial")
        assert fslib.unmet_ops(["numpy_only_demo"], "studio") == []   # numpy fallback
        with pytest.raises(fslib.FsBackendError, match="not ready"):
            fslib.require_ready(["numpy_only_demo"], "industrial")
    finally:
        fslib._REGISTRY.pop("numpy_only_demo", None)


def test_unmet_ops_flags_an_unregistered_name():
    assert fslib.unmet_ops(["definitely_not_an_op"], "reference") == ["definitely_not_an_op"]


def test_readiness_report_names_the_backend_each_op_would_use():
    rep = fslib.readiness_report(["gauss", "definitely_not_an_op"], "reference")
    assert rep["gauss"] == "numpy"
    assert rep["definitely_not_an_op"] is None


def test_the_self_check_rejects_an_unknown_profile():
    with pytest.raises(fslib.FsBackendError, match="unknown profile"):
        fslib.unmet_ops(["gauss"], "nonexistent")


# --------------------------------------------------------------------------- #
# Claim 3: the numpy implementation is the oracle — native must agree with it
# --------------------------------------------------------------------------- #
@needs_cv2
@pytest.mark.parametrize("sigma", [0.8, 1.5, 3.0])
def test_differential_gauss_native_agrees_with_oracle(sigma):
    img = scene(256, 256, 12)
    with fslib.profile("reference"):
        ref = fslib.gauss(img, sigma).pixels.astype(np.float64)
    with fslib.profile("industrial"):
        nat = fslib.gauss(img, sigma).pixels.astype(np.float64)
    # 8-bit rounding plus a different kernel truncation — the gate is a declared
    # tolerance, not bit-equality, and it is part of the operator's contract.
    assert np.max(np.abs(ref - nat)) <= 2.0


@needs_cv2
def test_differential_connection_and_features_agree_with_oracle():
    img = scene(256, 256, 12)
    reg = fslib.threshold(img, 0.5, 1.0)

    with fslib.profile("reference"):
        objs_ref = fslib.connection(reg)
        a_ref, r_ref, c_ref = fslib.region_features(objs_ref)
    with fslib.profile("industrial"):
        objs_nat = fslib.connection(reg)
        a_nat, r_nat, c_nat = fslib.region_features(objs_nat)

    assert len(objs_ref) == len(objs_nat) == 12

    # Label numbering differs between backends, so compare the feature SETS.
    def sort_key(a, r, c):
        order = np.lexsort((c, r))
        return a[order], r[order], c[order]

    a1, r1, c1 = sort_key(a_ref, r_ref, c_ref)
    a2, r2, c2 = sort_key(a_nat, r_nat, c_nat)
    assert np.array_equal(a1, a2)
    assert np.allclose(r1, r2, atol=1e-6)
    assert np.allclose(c1, c2, atol=1e-6)


@needs_cv2
def test_differential_select_shape_agrees_with_oracle():
    img = scene(256, 256, 12)
    reg = fslib.threshold(img, 0.5, 1.0)
    counts = []
    for prof in ("reference", "industrial"):
        with fslib.profile(prof):
            objs = fslib.connection(reg)
            counts.append(len(fslib.select_shape(objs, "area", 80, 1e12)))
    assert counts[0] == counts[1]


# --------------------------------------------------------------------------- #
# ObjectSet: masks are materialised only on demand
# --------------------------------------------------------------------------- #
def test_objectset_does_not_materialise_masks_up_front():
    img = scene(128, 128, 9)
    objs = fslib.connection(fslib.threshold(img, 0.5, 1.0))
    assert len(objs) == 9
    # the whole set is one label image, not nine masks
    assert objs.labels.shape == img.shape
    assert isinstance(objs.region(0), Region)


def test_select_shape_filters_ids_and_keeps_the_label_image():
    img = scene(128, 128, 9)
    objs = fslib.connection(fslib.threshold(img, 0.5, 1.0))
    kept = fslib.select_shape(objs, "area", 1e9, 1e12)      # impossible area
    assert len(kept) == 0
    assert kept.labels is objs.labels                       # no copy


def test_missing_dependency_degrades_studio_but_stops_the_line(monkeypatch):
    """A customer machine missing OpenCV must not quietly run a different pipeline.

    This is the direct answer to the registry's fail-open hazard: the designer can
    keep working (studio falls back to the numpy reference), but the line refuses
    to start rather than silently running a backend nobody validated.
    """
    monkeypatch.setattr(fslib, "_have_cv2", lambda: False)
    img = scene(64, 64, 4)

    with fslib.profile("studio"):
        assert isinstance(fslib.gauss(img, 1.5), FImage)      # degrades, keeps working

    with fslib.profile("industrial"):
        with pytest.raises(FsBackendError, match="no backend for profile"):
            fslib.gauss(img, 1.5)                             # refuses to run


# --------------------------------------------------------------------------- #
# backend 横断の一致 —— ★2026-09-14 に実際に壊れていたところ
# --------------------------------------------------------------------------- #
def _checkerboard(n: int = 8):
    """市松模様。**4 連結なら n*n/2 個、8 連結なら 1 個**になる形。

    連結性の取り違えを一発で出す探針で、乱数では絶対に出ない
    (feedback_random_test_data_hides_structural_defects)。
    """
    import numpy as np
    return (np.indices((n, n)).sum(axis=0) % 2).astype(float)


def test_connection_is_eight_connected_on_every_backend():
    """`fs_connection` は 8 連結(fullseye_abi.h)。backend で変わってはいけない。

    ここは実際に壊れていた: numpy backend が `ndi.label` の既定(4 連結)、
    cv2 backend が 8 連結で、**同じレシピが backend 次第で 32 個と 1 個を返した**。
    """
    import numpy as np
    import fslib
    img = fslib.FImage(_checkerboard(8), value_range=(0.0, 1.0))
    reg = fslib.threshold(img, 0.5, 1.0)
    # `_REGISTRY` は {op 名: {backend 名: 実装}} の二段。**片方の backend しか
    # 引けないまま緑になる**ことがないよう、引けた数も検査する。
    impls = fslib._REGISTRY["connection"]
    backends = fslib.backends_for("connection")
    counts = {be: len(impls[be](reg).ids) for be in backends if be in impls}
    assert len(counts) == len(backends) >= 2, (
        "backend を全部引けていない(引けた %s / 在る %s)—— この門は "
        "**複数の backend を突き合わせること**が目的なので、1 つしか動かないなら無意味"
        % (sorted(counts), backends))
    assert set(counts.values()) == {1}, (
        "8x8 の市松模様は 8 連結なら 1 個。backend ごとの物体数 %s —— "
        "4 連結の backend が混じっている" % counts)


def test_threshold_rejects_an_inverted_interval():
    """lo > hi は失敗であって「空を寄こせ」ではない(ABI R-1)。

    種別は **`FS_E_INVALID_ARG`**(引数が定義域の外)であって `FS_E_TYPE` ではない。
    `FsValueError` を足すまで両方 `FsTypeError` だったので、Rust が 1 を返すのに
    Python は 2 相当を投げる **状態コードの食い違い**が残っていた。
    """
    import numpy as np
    import pytest
    import fslib
    img = fslib.FImage(np.full((4, 4), 0.5), value_range=(0.0, 1.0))
    with pytest.raises(fslib.FsValueError):
        fslib.threshold(img, 0.8, 0.2)
    # 型の誤りと混ざらないこと(混ざると 10 種に分けた意味が消える)
    assert not issubclass(fslib.FsValueError, fslib.FsTypeError)


@pytest.mark.parametrize("relative", [-1.0, 2.0])
def test_finite_relative_image_values_are_not_clipped(relative):
    """Finite relative image values stay finite outside [0, 1] / 有限値は範囲外でも通す。"""
    img = fslib.FImage(np.full((2, 2), 0.5), value_range=(100.0, 300.0))
    assert img.absolute(relative) == pytest.approx(-100.0 if relative == -1.0 else 500.0)
    threshold_img = fslib.FImage(np.array([[100.0, 300.0]]), value_range=(100.0, 300.0))
    assert fslib.threshold(threshold_img, -1.0, 2.0).area() == 2


@pytest.mark.parametrize("relative", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite_relative_image_values_fail_closed(relative):
    """Non-finite relative values remain invalid / 非有限値は拒否する。"""
    img = fslib.FImage(np.full((2, 2), 0.5), value_range=(100.0, 300.0))
    with pytest.raises(fslib.FsValueError):
        img.absolute(relative)
    with pytest.raises(fslib.FsValueError):
        fslib.threshold(img, relative, 1.0)


def test_relative_image_boundaries_are_accepted():
    """The relative boundaries remain valid / 相対値の両端は受け付ける。"""
    img = fslib.FImage(np.array([[100.0, 300.0]]), value_range=(100.0, 300.0))
    assert img.absolute(0.0) == 100.0
    assert img.absolute(1.0) == 300.0
    assert fslib.threshold(img, 0.0, 1.0).area() == 2


def test_select_shape_rejects_an_inverted_interval():
    """`threshold` で直したのと**同じ欠陥が兄弟に残っていた**(R-1)。

    面積の下限と上限を取り違えたレシピが、黙って「該当なし」= 良品として通る。
    Rust 実装が `FS_E_INVALID_ARG` を返すのに `fslib` が 0 個を返す差分で発見。
    """
    import numpy as np
    import pytest
    import fslib
    a = np.zeros((12, 12))
    a[1:4, 1:4] = 1.0
    objs = fslib.connection(fslib.threshold(
        fslib.FImage(a, value_range=(0.0, 1.0)), 0.5, 1.0))
    with pytest.raises(fslib.FsValueError):
        fslib.select_shape(objs, "area", 20.0, 5.0)
    # 知らない feature も「引数が定義域の外」= FS_E_INVALID_ARG
    with pytest.raises(fslib.FsValueError):
        fslib.select_shape(objs, "perimeter", 0.0, 1.0)


def test_connection_orders_objects_by_their_first_run_on_every_backend():
    """`fs_connection` の並びは契約の一部 —— 最初の run の (row, col) 昇順。

    呼び手は `fs_objectset_region(objs, i)` と**添字で引く**ので、並びが違えば
    指す物体が変わる。「面積が最大の不良を 1 番目に」のようなレシピが、backend や
    実装を差し替えた途端に別の物体を指してしまう。

    ここも実際に壊れていた: `ndi.label` も `cv2.connectedComponentsWithStats` も
    **自分の走査順**でラベル番号を振るだけで、契約の順序ではない。下の盤面は
    差分ファジングが実際に出した反例(値域 (-1,1)、しきい値を通すと物体は
    (row=0,col=3) 面積 2 と (row=1,col=1) 面積 1)。
    """
    import numpy as np
    import fslib
    a = np.array([[0.0, 0.0, 0.0, 1.0, 0.0],
                  [0.0, 1.0, 0.0, 1.0, 0.0]])
    img = fslib.FImage(a, value_range=(0.0, 1.0))
    reg = fslib.threshold(img, 0.5, 1.0)
    impls = fslib._REGISTRY["connection"]
    backends = fslib.backends_for("connection")
    seen = {}
    for be in backends:
        if be not in impls:
            continue
        objs = impls[be](reg)
        firsts = []
        for i, _id in enumerate(objs.ids):
            rs, cs = np.nonzero(objs.labels == _id)
            k = np.lexsort((cs, rs))
            firsts.append((int(rs[k[0]]), int(cs[k[0]])))
        seen[be] = firsts
    assert len(seen) == len(backends) >= 2, (
        "backend を全部引けていない(引けた %s / 在る %s)" % (sorted(seen), backends))
    for be, firsts in seen.items():
        assert firsts == sorted(firsts), (
            "backend %s の物体の並びが契約どおりでない: 最初の run は %s で、"
            "(row, col) 昇順になっていない" % (be, firsts))
        assert firsts == [(0, 3), (1, 1)], (
            "backend %s の並びが期待と違う: %s(契約の昇順なら [(0,3), (1,1)])"
            % (be, firsts))


def test_gauss_agrees_to_the_border_on_every_backend():
    """`fs_gauss` は backend で変わってはいけない —— **端の画素も含めて**。

    ここも実際に壊れていた: numpy backend は `ndi.gaussian_filter` の既定
    `mode='reflect'`(`d c b a | a b c d`、境界の**上**で折り返す)、cv2 backend は
    `GaussianBlur` の既定 `BORDER_REFLECT_101`(`d c b | a b c d`、境界画素を
    重複させない)。**同じ「reflect」という語が別物を指していた**。
    実測(32x32 乱数, sigma=1.0): 内部は 4.6e-08 まで一致するのに端は最大 0.13、
    つまり値域の 13%。**内部だけを見る検査では原理的に出ない**ので、ここでは
    端を明示的に見る([[feedback_drift_gate_passes_empty_output]] の「図が数値
    テストの盲点(端だけ壊れる)を暴く」と同じ場所)。
    """
    import numpy as np
    import fslib
    rng = np.random.default_rng(0)
    img = fslib.FImage(rng.random((32, 32)), value_range=(0.0, 1.0))
    impls = fslib._REGISTRY["gauss"]
    backends = [b for b in fslib.backends_for("gauss") if b in impls]
    outs = {b: np.asarray(impls[b](img, 1.0).pixels, dtype=np.float64) for b in backends}
    assert len(outs) == len(fslib.backends_for("gauss")) >= 2, (
        "backend を全部引けていない(引けた %s)—— 突き合わせが目的の門なので "
        "1 つしか動かないなら無意味" % sorted(outs))
    ref_name, ref = next(iter(outs.items()))
    border = np.ones(ref.shape, dtype=bool)
    border[5:-5, 5:-5] = False          # sigma=1.0 のカーネル半径 4 より外
    for b, v in outs.items():
        d = np.abs(v - ref)
        assert d[border].max() < 1e-5, (
            "backend %s と %s が**端で** %.3g 違う(内部は %.3g)—— 折り返しの流儀が "
            "違う。契約は numpy 側(既存レシピのオラクル)の `reflect` = "
            "cv2 の BORDER_REFLECT" % (b, ref_name, d[border].max(), d[~border].max()))
