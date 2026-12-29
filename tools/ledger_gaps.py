# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Three gaps the mutation probe found NO gate for (2026-10-11), as ratchets.

g) ``description`` -- every typed-ledger op, every n-ary op (``imgops_nary._DEFS``) and
   every public function / class in ``fullseye.__all__`` says what it does: not empty, a
   head of at least 20 characters, not just its own name (the rules of
   ``tests/test_op_descriptions.py``, which only looked at ``ops.REGISTRY``).
h) ``empty_input`` -- a ledger op whose docstring promises a ``ValueError`` (or says it
   rejects / 拒否) on empty input really raises ``ValueError`` when its first data argument
   is an empty value of the same kind. ★2026-10-12 policy A (owner's decision): an op
   that RETURNS a value for an empty first argument must either refuse it (named
   ``ValueError``) or state the opposite in its docstring, naming the parameter and the
   reason (:func:`documents_empty_result`: ``空の入力(``x`` が 0 要素)は空を返す(理由: …)``).
   A silent return is a gap (``silent_on_empty``), and so is a raw non-``ValueError``
   exception (``raw_<Type>``: it never says what is empty), and so is a stated
   "returns empty" that raises (``accept_promise_broken``).
f) ``dead_knob`` -- for each numeric keyword parameter with a default, the op is called
   with the default halved and doubled (0 -> 0.5 / 1); a knob whose change never changes
   the output on the probe input is flagged. False positives are expected (a knob that
   only matters for some inputs) and carry a reason category.

(h) and (f) piggy-back on the contract probe (:func:`ledger_contracts.run` with
``hooks=``): they reuse its arguments and its result, so the probe runs once.

The committed debt is ``docs/LEDGER_GAP_DEBT.json`` (``{gap: {key: category}}``), same
rules as ``LEDGER_CONTRACT_DEBT.json``: a new failure fails, a listed key that now passes
fails, so the debt can only shrink. ``py -3.11 tools/ledger_gaps.py --write`` rewrites it.
"""
from __future__ import annotations

import importlib
import inspect
import json
import numbers
import os
import re
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (ROOT, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ledger_contracts as lc  # noqa: E402

DEBT = os.path.join(ROOT, "docs", "LEDGER_GAP_DEBT.json")
GAPS = ("description", "empty_input", "dead_knob")


# --------------------------------------------------------------------------- #
# g) descriptions                                                              #
# --------------------------------------------------------------------------- #
def _head(doc: str) -> str:
    """First line of the docstring -- the same rule as tests/test_op_descriptions.py."""
    return (doc or "").strip().split("\n")[0].strip()


def thin(name: str, doc: str):
    """Reason category when *doc* is not a description, else ``None``."""
    if not (doc or "").strip():
        return "missing"
    head = _head(doc)
    if head.strip(" .。") == name:
        return "name_only"
    if len(head) < 20:
        return "short_head"
    return None


def description_targets():
    """``[(key, name, doc)]`` for the three tiers (``key`` = ``tier:name``)."""
    import api
    import opassist
    out = []
    tables = dict(opassist._LEDGERS)
    for r in api.ledger_rows():
        e = getattr(importlib.import_module(r["ledger"]), tables[r["ledger"]])[r["name"]]
        doc = (e.get("doc") or "") or (getattr(e.get("func"), "__doc__", None) or "")
        out.append(("ledger:" + r["name"], r["name"], doc))
    import imgops_nary
    for d in imgops_nary._DEFS:
        out.append(("nary:" + d[0], d[0], d[6] or ""))
    import fullseye
    for n in fullseye.__all__:
        o = getattr(fullseye, n, None)
        if not (inspect.isfunction(o) or inspect.isbuiltin(o) or inspect.isclass(o)
                or (callable(o) and not inspect.ismodule(o) and hasattr(o, "__wrapped__"))):
            continue
        doc = o.__doc__ or ""
        if inspect.isclass(o) and doc == (type(o).__doc__ or ""):
            doc = ""
        out.append(("facade:" + n, n, doc))
    return out


def description_audit():
    """``{key: category}`` for every target that is not a description, plus the scope."""
    targets = description_targets()
    bad = {k: c for k, n, d in targets for c in [thin(n, d)] if c}
    scope = {}
    for k, _n, _d in targets:
        tier = k.split(":", 1)[0]
        scope[tier] = scope.get(tier, 0) + 1
    return bad, scope


# --------------------------------------------------------------------------- #
# h) empty input                                                               #
# --------------------------------------------------------------------------- #
_NOT_EMPTY = "間気白洞港中想全腹"            # 空間 / 空気 / 空白 … are not "empty"
_PROMISE = (
    re.compile(r"(?i)(empty|zero[- ]length)[^.\n]{0,80}(ValueError|raise|reject|refus)"),
    re.compile(r"(?i)(ValueError|raises?\b|reject\w*|refus\w*)[^.\n]{0,100}\b(empty|zero[- ]length)\b"),
    re.compile(r"(?<!非)空(?![%s])[^。\n]{0,40}(ValueError|拒否|拒む|例外|断る)" % _NOT_EMPTY),
    re.compile(r"(ValueError|拒否|拒む|断る)[^。\n]{0,60}(?<!非)空(?![%s])" % _NOT_EMPTY),
)


#: The docstring says empty input is ACCEPTED (returns empty / zeros / no exception). It
#: wins over a promise: 2026-10-11 the first reader flagged 10 ops, and all 10 were
#: misreads of this kind or of a promise about ANOTHER argument (``pts1 が空``).
_ACCEPTS = (
    re.compile(r"空[^。\n]{0,24}(を返す|は空|が返る|例外(は|に)(出さ|し|出)ない|例外にはしない)"),
    re.compile(r"例外(は|に)(出さ|し|出)ない|例外にはしない"),
    re.compile(r"(?i)\bempty\b[^.\n]{0,40}(->|returns?\b|gives\b|yields\b|is returned)"),
    re.compile(r"(?i)(returns?|yields?) (an )?empty\b"),
)


def promises_empty_refusal(doc: str, first=None, others=()) -> bool:
    """Does *doc* promise a refusal of an EMPTY first argument?

    A promise that names another parameter right next to the empty-word (``pts1 が空``) is
    about that parameter, not the first one; a docstring that says empty input is accepted
    is not a promise at all -- unless a promise names the first parameter itself
    (``空の入力(``vertices`` が 0 要素)は ValueError`` beside "empty FACES are accepted").
    """
    d = re.sub(r"\s+", " ", doc or "")
    if first:
        named = re.compile(r"((?<!非)空(?![%s])の入力[(（]|(?i:\bempty input) \()``%s``"
                           % (_NOT_EMPTY, re.escape(first)))
        if any(named.search(d[m.start():m.end()]) for p in _PROMISE for m in p.finditer(d)):
            return True
    if any(p.search(d) for p in _ACCEPTS):
        return False
    for p in _PROMISE:
        for m in p.finditer(d):
            # whose emptiness? the parameter named just before the empty-word
            tok = re.search(r"(?<!非)空(?![%s])|(?i:\bempty\b)" % _NOT_EMPTY, d[m.start():m.end()])
            pos = m.start() + (tok.start() if tok else 0)
            before = d[max(0, pos - 12):pos]
            if any(o and re.search(r"\b%s\b" % re.escape(o), before) for o in others) \
                    and not (first and re.search(r"\b%s\b" % re.escape(first), before)):
                continue
            return True
    return False


#: The named "empty in, empty out" statement (policy A, 2026-10-12): the first parameter in
#: ``…``, then "returns", then a REASON. Deliberately narrow -- the loose ``_ACCEPTS`` readers
#: above also match sentences about the RESULT ("no pair -> empty list"), which say nothing
#: about an empty input; a gate that took those would let a silent op through.
_ACCEPT_NAMED_JA = r"(?<!非)空の入力[(（]``%s``[^)）]{0,20}[)）]は[^。]{0,40}を返す[(（]理由"
_ACCEPT_NAMED_EN = r"(?i)\bempty input \(``%s``[^)]{0,30}\) returns\b[^.]{0,60}\(reason:"


def documents_empty_result(doc: str, first) -> bool:
    """Does *doc* state, naming *first*, that an empty *first* is accepted -- with a reason?"""
    if not first:
        return False
    d = re.sub(r"\s+", " ", doc or "")
    p = re.escape(first)
    return bool(re.search(_ACCEPT_NAMED_JA % p, d) or re.search(_ACCEPT_NAMED_EN % p, d))


def empty_like(v):
    """An empty value of the same kind as *v*, or ``None`` when emptiness has no meaning."""
    v = lc._to_numpy(v)
    if isinstance(v, np.ndarray):
        return v[:0] if v.ndim >= 1 else None
    if isinstance(v, (list, tuple)):
        return type(v)() if isinstance(v, list) else ()
    if isinstance(v, dict):
        return {}
    if isinstance(v, str):
        return ""
    return None


class EmptyInputHook:
    """Calls the op once more with its first data argument emptied."""
    key = "empty"

    def __call__(self, name, ins, fn, args, kwargs, res, verdict):
        if not ins or not args:
            return None
        e = empty_like(args[0])
        if e is None:
            return {"outcome": "n/a"}
        try:
            pnames = [p.name for p in inspect.signature(fn).parameters.values()]
        except (TypeError, ValueError):
            pnames = []
        doc = fn.__doc__ or ""
        first = pnames[0] if pnames else None
        promised = promises_empty_refusal(doc, first, pnames[1:])
        accepted = (not promised) and documents_empty_result(doc, first)
        try:
            lc._call(fn, [e] + list(args[1:]), kwargs)
        except Exception as exc:                 # noqa: BLE001
            if lc.optional_missing(exc):
                return {"outcome": "skip", "promised": promised, "accepted": accepted}
            kind = "value_error" if isinstance(exc, ValueError) else "raw_" + type(exc).__name__
            return {"outcome": kind, "promised": promised, "accepted": accepted}
        return {"outcome": "returned", "promised": promised, "accepted": accepted}


def empty_failure(g):
    """Debt category for one empty-input observation (``None`` = passes / not judged).

    * promised a refusal: anything but ``ValueError`` fails (``returns_on_empty`` / ``raw_*``);
    * stated "empty in, empty out" (:func:`documents_empty_result`): it must return
      (``accept_promise_broken`` otherwise);
    * said nothing (★policy A, 2026-10-12): returning is ``silent_on_empty``, a raw
      non-``ValueError`` exception is ``raw_<Type>``; an unpromised ``ValueError`` passes
      (it is a refusal, even if the docstring does not say so).
    """
    if not g or g.get("outcome") in (None, "skip", "n/a"):
        return None
    out = g["outcome"]
    if g.get("promised"):
        if out == "value_error":
            return None
        return "returns_on_empty" if out == "returned" else out
    if g.get("accepted"):
        return None if out == "returned" else "accept_promise_broken"
    if out == "returned":
        return "silent_on_empty"
    return None if out == "value_error" else out


# --------------------------------------------------------------------------- #
# f) dead knobs                                                                #
# --------------------------------------------------------------------------- #
#: Parameters that do not shape the output by design (where / how it runs, not what).
_NOT_A_KNOB = {"verbose", "seed", "random_state", "n_jobs", "workers", "threads", "device",
               "chunk", "chunk_size", "batch", "batch_size", "cache", "progress"}
_TOL = re.compile(r"(^|_)(tol|atol|rtol|eps|epsilon|max_iter|iters?|iterations|n_iter|maxiter|"
                  r"max_steps|patience|precision)($|_)")

#: Ops not swept for dead knobs because one call costs > 0.25 s on the probe (measured
#: 2026-10-11; each knob costs 1-2 more calls). A FIXED list, not a timing test: a timing
#: threshold made the swept set depend on the machine -- an op slow here but fast on CI
#: would be judged only on CI and fail there with "new" dead knobs.
KNOB_SKIP_SLOW = frozenset({
    "distance_peaks", "dynsys_lyapunov_spectrum", "perpetual_chaos_game",
    "perpetual_flow_field", "perpetual_harmonograph", "perpetual_loop", "perpetual_plasma",
    "perpetual_reaction_diffusion", "physarum_route", "piv_streamline_image", "psf_fit",
    "rally_simulate", "register_fpfh", "register_spin", "render_beauty",
    "render_through_lens", "smallest_box3", "tf_impulse_response", "tf_step_response",
    "tid2013_compare", "watershed_vol",
})

# These parameters deliberately change acceptance rather than the value returned
# for accepted input.  KnobHook ignores rejected variants, so sweeping them cannot
# establish liveness from output comparison.  Keep this list narrow and reviewed.
KNOB_EXEMPT = {
    ("bent_sheet", "thickness_tol"):
        "rejects excess thickness variation, 厚さ差の許容 (tests/test_sectiondims_noise.py::test_sheet_tolerances_change_acceptance)",
    ("bent_sheet", "straight_tol_deg"):
        "rejects angular disagreement between faces, 面の角度差の許容 (tests/test_sectiondims_noise.py::test_sheet_tolerances_change_acceptance)",
    ("good_shape_inspect", "max_unmeasured"):
        "acts only where points are NaN; the probe's part is complete (tests/test_goodshape_107.py::test_unmeasured_points)",
    # 1.3.8: each of them changes an answer in the test that is named
    ("arm_free_path", "clearance_m"):
        "decides whether a way exists and how near it passes; the probe has no things in the way (tests/test_knobs_138_2026_12_28.py::test_free_path_limits)",
    ("arm_free_path", "max_nodes"):
        "limit of the search: it only stops a search that is not done, and `why` names it (tests/test_knobs_138_2026_12_28.py::test_free_path_limits)",
    ("arm_free_path", "max_rows"):
        "limit of the search: it only stops a search that is not done, and `why` names it (tests/test_knobs_138_2026_12_28.py::test_free_path_limits)",
    ("arm_free_path", "max_s"):
        "limit of the search: it only stops a search that is not done, and `why` names it (tests/test_knobs_138_2026_12_28.py::test_free_path_limits)",
    ("arm_free_path", "tool_radius_m"):
        "thickness of a straight tool; the arm of the probe has none (tests/test_knobs_138_2026_12_28.py::test_a_thicker_tool_is_nearer)",
    ("arm_motion_clearance", "tool_radius_m"):
        "thickness of a straight tool; the arm of the probe has none (tests/test_knobs_138_2026_12_28.py::test_a_thicker_tool_is_nearer)",
    # labels opened flat (2026-12-28): the probe is a round, upright cylinder and three pictures that lie on each other
    ("cylinder_from_edges", "label_down"):
        "the way the label runs; the probe's runs down already (tests/test_labelflatten_rev139e.py::test_1_an_upright_label_away_from_the_middle_stays_upright)",
    ("surface_from_edges", "label_down"):
        "the way the label runs; the probe's runs down already (tests/test_labelflatten_rev139e.py::test_1_an_upright_label_away_from_the_middle_stays_upright)",
    ("cone_flatten", "label_down"):
        "the way the label runs; the probe's runs down already (tests/test_labelflatten_rev139e.py::test_1_an_upright_label_away_from_the_middle_stays_upright)",
    ("cylinder_stitch", "max_shift_px"):
        "limit above which a note is written; it never changes a number (tests/test_labelflatten_107.py::test_limits_of_the_label_ops_change_the_answer)",
    ("cylinder_stitch", "search_deg"):
        "how far a wrong turn is looked for; the probe's turns are not wrong (tests/test_labelflatten_107.py::test_limits_of_the_label_ops_change_the_answer)",
    ("surface_from_edges", "cone_sd"):
        "limit between a cylinder and a cone; the probe is far on the cylinder's side (tests/test_labelflatten_107.py::test_limits_of_the_label_ops_change_the_answer)",
    ("surface_from_edges", "max_rim_oval_pct"):
        "limit between an oval rim and a cone; the probe is a cylinder with a round rim (tests/test_labelflatten_107.py::test_limits_of_the_label_ops_change_the_answer)",
    ("surface_from_edges", "min_half_angle_deg"):
        "limit between a cylinder and a cone; the probe is far on the cylinder's side (tests/test_labelflatten_107.py::test_limits_of_the_label_ops_change_the_answer)",
    ("mesh_unfold", "iters"):
        "the probe is a bent sheet, exact from the start (tests/test_meshunfold_181.py::test_the_settings_that_the_ledger_probe_can_not_move)",
    ("mesh_unfold", "tol"):
        "the probe is a bent sheet, exact from the start (tests/test_meshunfold_181.py::test_the_settings_that_the_ledger_probe_can_not_move)",
    ("arm_reach", "tool_radius_m"):
        "thickness of a straight tool; the arm of the probe has none (tests/test_knobs_138_2026_12_28.py::test_a_thicker_tool_is_nearer)",
    ("arm_scene_write", "tool_radius_m"):
        "thickness of a straight tool; the arm of the probe has none (tests/test_knobs_138_2026_12_28.py::test_a_thicker_tool_is_nearer)",
    ("arm_motion_clearance", "leave_gap_m"):
        "read only with leaving=; the probe gives none (tests/test_knobs_138_2026_12_28.py::test_leaving_gap)",
    ("arm_reach", "reasons"):
        "how many dropped poses are explained; the probe drops none (tests/test_knobs_138_2026_12_28.py::test_reach_rolls_and_reasons)",
    ("arm_reach", "rolls"):
        "read only with task='axis'; the probe asks for whole poses (tests/test_knobs_138_2026_12_28.py::test_reach_rolls_and_reasons)",
    ("illuminant_estimate", "p"):
        "read only by method='shades_of_gray' and 'gray_edge' (tests/test_knobs_138_2026_12_28.py::test_light_estimates)",
    ("illuminant_estimate", "sigma"):
        "read only by method='gray_edge' (tests/test_knobs_138_2026_12_28.py::test_light_estimates)",
    ("illuminant_estimate", "mixed_deg"):
        "how far apart two lights must be to be called mixed; the probe has one light (tests/test_knobs_138_2026_12_28.py::test_light_estimates)",
    ("surface_image", "levels"):
        "steps of the roughness; the surface of the probe has one roughness (tests/test_knobs_138_2026_12_28.py::test_surface_levels_and_drain_steps)",
    ("tank_drain", "n_steps"):
        "the first number of steps, more are added where a function bends; the straight tank of the probe is exact with any (tests/test_knobs_138_2026_12_28.py::test_surface_levels_and_drain_steps)",
    ("soft_solid_mesh", "max_repair_s"):
        "time limit of the repair; the probe's mesh needs none (tests/test_softbody.py, max_repair_s=0 and 5)",
    ("region_select_at", "tol"):
        "acts only when the point hits nothing (tests/test_click_select_angle_2026_12_27.py); the probe hits a region so that "
        "connectivity shows",
    ("fit_circle_geometric", "radius_limit_factor"):
        "safety bound: changing it only accepts or rejects a line-like circle fit",
    ("archive_extract", "max_members"):
        "safety bound: changing it only accepts or rejects an archive member count",
    ("archive_extract", "max_total_bytes"):
        "safety bound: changing it only accepts or rejects an expanded byte count",
    ("center_from_symmetric_edges", "min_span"):
        "acceptance bound: changing it only admits or rejects short edge pairs",
    # opsmatchreg (2026-11-03): floors that turn a weak answer into a ValueError instead of a
    # plausible-looking one. They never change an accepted result (tests/test_featmatch.py and
    # tests/test_intensityreg.py exercise the refusal side).
    ("ransac_homography", "min_inliers"):
        "acceptance floor: too few inliers raises 'no consensus', otherwise the H is unchanged",
    ("ransac_fundamental", "min_inliers"):
        "acceptance floor: too few inliers raises 'no consensus', otherwise the F is unchanged",
    ("register_ecc", "min_rho"):
        "acceptance floor: a final correlation below it raises, otherwise the warp is unchanged",
    ("register_mi", "min_overlap"):
        "overlap guard: warps that leave less overlap score worst and a final overlap below it "
        "raises; on any pair that aligns the optimum keeps more overlap than the guard",
    # opssymbol (2026-11-03): reader policies -- they accept or refuse a read, the text of
    # an accepted read does not depend on them.
    ("decode_barcode_profile", "itf_min_length"):
        "reader policy: refuses ITF reads shorter than this (short-read guard); EAN probe",
    ("read_barcode1d", "itf_min_length"):
        "reader policy: refuses ITF reads shorter than this (short-read guard); EAN probe",
    ("read_barcode1d", "min_agree"):
        "reader policy: refuses a read when fewer scan lines agree; all lines agree on the probe",
    ("ocr_classify", "k"):
        "vote count: a clean probe glyph wins the k-NN vote at any k",
    ("ocr_render_text", "stroke_width"):
        "font-specific: only the stroke font has strokes; the probe renders dot5x7",
    ("symbol_read_trials", "rotate_jitter_deg"):
        "nuisance spread: moves outcomes only near the read limit; the probe levels are far from it",
    ("capture_degrade", "defocus_px"):
        "sub-pixel: a defocus disc of diameter <= 1 px centred on a pixel stays inside it "
        "(area-integrated kernel = identity); the probe sweeps 0.5 / 1 px from the default 0",
    ("ct_scan_geometry", "pitch"):
        "read only by scan='helical'; the probe runs the default circular cone orbit",
    ("ct_scan_geometry", "tilt_deg"):
        "read only by the laminography scans; the probe runs the default circular cone orbit",
    # terrain(2026-11-06): the ground model is chosen by ``ground``; trim is read by 'plane'
    # (probed, live) and ground_radius by 'opening' only (tests/test_terrain.py covers it).
    ("detect_obstacles", "ground_radius"):
        "read only by ground='opening'; the probe runs the default robust-plane ground",
    # hull3d(2026-11-15): Wolfe's minimum-norm point reaches the exact corral in a few steps, so the
    # stopping rules do not move a converged answer. tol also sets the contact threshold (gap <= tol);
    # tests/test_convex_hull_gap.py shows it live on a 1e-10 gap.
    # soft bodies (2026-12-27)
    ("soft_equilibrium", "max_stress_jump"):
        "acceptance limit: it refuses a mesh that is too coarse and never changes an answer (tests/test_softbody.py)",
    ("soft_equilibrium", "tol"):
        "stopping tolerance of Newton's method, which converges quadratically: the answer moves by rounding only",
    # rolling shutter (2026-12-28); tests/test_rollingshutter_100.py shows both live
    ("rs_correct", "depth_tolerance_px"):
        "read only with depth=; the probe corrects a flat part without a depth map",
    ("rs_estimate_from_line", "angle_error_deg"):
        "belongs to true_angle_deg (refused without it); the probe reads a vibration only",
    ("soft_grip", "max_stress_jump"):
        "acceptance limit, as in soft_equilibrium",
    ("soft_solid_mesh", "feature_angle_deg"):
        "the probe meshes a cube, whose edges all bend by 90 degrees; tests/test_softbody.py shows it live on a cylinder",
    ("soft_solid_mesh", "max_volume_error"):
        "acceptance limit: a cube is met exactly; tests/test_softbody.py shows it refuses a coarse cylinder",
    # stress from photographs (2026-12-27)
    ("dic_displacement", "max_passes"):
        "cap on the passes: the probe pair is matched before the cap (tests/test_dic_displacement.py)",
    ("dic_displacement", "motion_tolerance_px"):
        "acceptance limit: a point that still moves more is NaN; it never changes a given value",
    ("dic_displacement", "residual_limit"):
        "acceptance limit: a window that matches worse is NaN; it never changes a given value",
    ("strain_from_displacement", "min_fraction"):
        "read only with region=; the probe gives none. With a region it decides which points get a value (tests/test_dic_displacement.py)",
    # cables (2026-12-27)
    ("cable_shape", "steps"):
        "only the way there: the holds are carried to their places in this many steps, the resting shape is the same (tests/test_softrod.py)",
    ("cable_stiffness_from_shape", "max_error"):
        "acceptance limit: a less certain value is not given; it never changes a given one (tests/test_softrod.py)",
    ("convex_hull_gap", "tol"):
        "stopping tolerance / contact threshold: the probe's 0.25 gap converges exactly at any tol",
    ("convex_hull_gap", "max_iter"):
        "iteration cap: the probe converges in a few Wolfe steps, far below the cap",
    # drivelateral(2026-11-15): the blend into a terrain grid is read only when terrain= is given; the probe runs
    # the default (no terrain). tests/test_road_surface_heightmap.py exercises the blend.
    ("road_surface_heightmap", "blend_start"):
        "read only when terrain is given; the probe runs without a terrain grid",
    ("road_surface_heightmap", "blend_width"):
        "read only when terrain is given; the probe runs without a terrain grid",
    # shapefeat(2026-12-24): the cap on the rows kept; the probe image has three shapes, far below the
    # probe's 100 / 400, and tests/test_shapefeat.py::test_the_limits_are_reported_not_hidden shows it live.
    ("detect_shapes", "max_shapes"):
        "row cap: changes only how many rows are kept; the probe's three shapes stay under 100",
    # posetree(2026-12-27): 受けるか断るかだけを変え、受けた答えは変えない。両側を見る試験は
    # tests/test_posetree.py::test_the_rotation_tolerance_only_accepts_or_refuses。
    ("frame_pose", "rotation_tol"):
        "acceptance bound: changing it only accepts or refuses a rounded matrix; an accepted pose is unchanged",
    # posefit(2026-12-27): 同上。試験は tests/test_posefit.py::test_pairs_must_be_of_one_moment。
    ("frame_hand_eye", "time_tol"):
        "acceptance bound: changing it only accepts or refuses pairs of different moments; the answer is unchanged",
    ("recover_pose", "planar_tol"):
        "acceptance bound: changing it only accepts or rejects a near-planar pair; "
        "an accepted pose is unchanged",
}


def knob_variants(default):
    """Two in-range alternatives to a numeric default."""
    if isinstance(default, bool) or not isinstance(default, numbers.Real):
        return []
    if isinstance(default, numbers.Integral):
        d = int(default)
        return [1, 2] if d == 0 else sorted({max(1, d // 2), d * 2} - {d}) if d > 0 else [d * 2, d // 2]
    d = float(default)
    if not np.isfinite(d):
        return []
    return [0.5, 1.0] if d == 0.0 else [d * 0.5, d * 2.0]


def _numbers(x, depth=0):
    """Every float in *x* (arrays, scalars, containers) as one flat array."""
    x = lc._to_numpy(x)
    if depth > 4:
        return []
    if isinstance(x, np.ndarray) and x.dtype.kind in "biuf":
        return [x.astype(np.float64).ravel()]
    if isinstance(x, (bool, np.bool_)):
        return []
    if isinstance(x, numbers.Real):
        return [np.array([float(x)])]
    if isinstance(x, dict):
        return [a for v in x.values() for a in _numbers(v, depth + 1)]
    if isinstance(x, (list, tuple)):
        return [a for v in x for a in _numbers(v, depth + 1)]
    return []


def degenerate(res):
    """The probe output is constant (e.g. an all-black render): no knob can show itself.

    ★2026-10-11: ``grating_rgb.strength`` multiplies the colour -- but the probe's colour
    was all zero, so ×0.1 … ×100 changed nothing. A dead knob on such an output says more
    about the probe than about the op; it gets its own category.
    """
    parts = [a for a in _numbers(res) if a.size]
    if not parts:
        return False
    v = np.concatenate(parts)
    v = v[np.isfinite(v)]
    return v.size > 1 and float(np.ptp(v)) == 0.0


def knob_category(param):
    if _TOL.search(param):
        return "tolerance_or_iterations"
    if re.search(r"(^|_)(n|num|count|size|len|length|max|min|k|levels?|order|degree|bins?)($|_)", param):
        return "size_or_count"
    if re.search(r"(sigma|radius|width|window|scale|alpha|beta|gamma|weight|thresh|threshold|gain)", param):
        return "smoothing_or_threshold"
    return "other"


class KnobHook:
    """Varies every numeric keyword default; reports the ones that never change the output."""
    key = "knobs"

    def __call__(self, name, ins, fn, args, kwargs, res, verdict):
        if name in KNOB_SKIP_SLOW:
            return {"slow": True}
        if "nondeterministic" in (verdict.get("check") or ()):
            return {}                            # two calls already differ: nothing to compare
        try:
            params = inspect.signature(fn).parameters.values()
        except (TypeError, ValueError):
            return {}
        base = lc._stable(name, res)
        adapter = lc._cf().ADAPTERS.get(name)
        out = {}
        if degenerate(base):
            out["__degenerate__"] = True
        for p in params:
            if p.default is inspect.Parameter.empty or p.name in _NOT_A_KNOB \
                    or p.kind not in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY):
                continue
            if (name, p.name) in KNOB_EXEMPT:
                # The public summary has three states; an explicitly reviewed
                # acceptance-only knob belongs to the unmeasured state, not debt.
                out[p.name] = "unmeasured"
                continue
            if p.name in kwargs:
                default = kwargs[p.name]
            else:
                default = p.default
            variants = knob_variants(default)
            if not variants:
                continue
            ran, changed, grey = 0, False, False
            for val in variants:
                kw = dict(kwargs)
                kw[p.name] = val
                try:
                    r = lc._call(fn, list(args), kw)
                    if adapter is not None:
                        r = adapter(r)
                except Exception:                # noqa: BLE001 - an out-of-range variant
                    continue
                ran += 1
                d = _differs(base, lc._stable(name, r))
                if d is None:
                    grey = True
                elif d:
                    changed = True
                    break
            out[p.name] = ("live" if changed else "unmeasured" if (grey or not ran) else "dead")
        return out


def _flat_numbers(x, out, depth=0):
    """Every number in a result, in order (None when the structure is not numeric)."""
    if depth > 8:
        return out
    if isinstance(x, dict):
        for k in sorted(x, key=str):
            if _flat_numbers(x[k], out, depth + 1) is None:
                return None
        return out
    if isinstance(x, (list, tuple)):
        for v in x:
            if _flat_numbers(v, out, depth + 1) is None:
                return None
        return out
    a = np.asarray(x) if not isinstance(x, (str, bytes)) else None
    if a is None or a.dtype.kind not in "biufc":
        return None
    out.extend(np.asarray(a, np.complex128).ravel().tolist())
    return out


def _differs(base, r):
    """Did turning the knob change the output **beyond rounding**? ``True`` / ``False`` / ``None``.

    ★2026-10-11: ``foe_from_flow.iters`` は探針の入力で 1 巡目に収束し、巡回を増やした差は丸めの屑だけ。
    手元(Windows の BLAS)は最後の桁が動いて「効く」、CI(Linux)は完全一致で「効かない」—— 厳密一致の
    比較だと判定が環境で割れて CI だけ赤になった。相対 1e-9 より小さい差は「変わっていない」と数える。
    ★同じ日の 2 度目: 1e-9 の 1 本の線にすると、線のすぐ上にいる op(``flight_fit.dt``: 当てはめが真値へ
    ~1e-9 で戻る)が Python の版ごとに線の上下へ振れた。線を帯にする —— 1e-9 未満は「変わらない」、
    1e-6 超は「変わる」、その間は**判定しない**(None → "unmeasured"、どちらの台帳にも入れない)。
    """
    if lc.same(base, r) is True:
        return False
    a, b = _flat_numbers(base, []), _flat_numbers(r, [])
    if a is None or b is None or len(a) != len(b) or not a:
        return True
    a, b = np.asarray(a), np.asarray(b)
    fin = np.isfinite(a) & np.isfinite(b)
    if not np.array_equal(fin, np.isfinite(a)) or not np.array_equal(fin, np.isfinite(b)):
        return True
    if np.any(a[~fin] != b[~fin]) and not np.all(np.isnan(a[~fin]) & np.isnan(b[~fin])):
        return True
    # ★2026-10-14: 絶対許容差 1e-12 は、出力が 1e-21 の桁(重力波のひずみ ``chirp_newtonian``)だと
    # どのノブも「変化なし」にする。出力の最大絶対値が 1 より小さいときは、その大きさで許容差を縮める
    # (1 以上の出力では以前と同じ)。
    scale = float(max(np.max(np.abs(a[fin])), np.max(np.abs(b[fin])))) if fin.any() else 1.0
    shrink = min(1.0, scale) if scale > 0.0 else 1.0
    if np.allclose(a[fin], b[fin], rtol=1e-9, atol=1e-12 * shrink):
        return False
    if not np.allclose(a[fin], b[fin], rtol=1e-6, atol=1e-9 * shrink):
        return True
    return None


def knob_failures(name, g):
    """``{"op.param": category}`` for the dead knobs of one op."""
    if not g or g.get("slow"):
        return {}
    deg = bool(g.get("__degenerate__"))
    return {"%s.%s" % (name, p): ("degenerate_output" if deg else knob_category(p))
            for p, s in g.items() if s == "dead"}


# --------------------------------------------------------------------------- #
# the whole audit                                                              #
# --------------------------------------------------------------------------- #
def hooks():
    """The probe hooks of (h) and (f), for ``ledger_contracts.run(hooks=...)``."""
    return [EmptyInputHook(), KnobHook()]


def run(ops=None, verbose=False):
    """Contract probe + the (h) / (f) hooks → the verdict (each carries ``"gaps"``)."""
    return lc.run(ops=ops, verbose=verbose, hooks=hooks())


def load_debt():
    with open(DEBT, encoding="utf-8") as f:
        return json.load(f)["debt"]


def observed(verdict, descriptions=True):
    """``{gap: {key: category}}`` observed now, plus ``scope`` counts."""
    found = {g: {} for g in GAPS}
    scope = {}
    if descriptions:
        bad, dscope = description_audit()
        found["description"] = bad
        scope["description"] = dscope
    emp = {"judged": 0, "promised": 0, "accepted": 0, "returned_unpromised": 0, "skip": 0}
    knobs = {"ops": 0, "params": 0, "live": 0, "dead": 0, "unmeasured": 0, "slow_ops": 0}
    for name, v in sorted(verdict.items()):
        g = (v.get("gaps") or {})
        e = g.get("empty")
        if e and e["outcome"] != "n/a":
            emp["judged"] += 1
            emp["skip"] += e["outcome"] == "skip"
            emp["promised"] += bool(e.get("promised"))
            emp["accepted"] += bool(e.get("accepted"))
            emp["returned_unpromised"] += (e["outcome"] == "returned" and not e.get("promised")
                                           and not e.get("accepted"))
            c = empty_failure(e)
            if c:
                found["empty_input"][name] = c
        k = g.get("knobs")
        if k is not None:
            if k.get("slow"):
                knobs["slow_ops"] += 1
                continue
            knobs["ops"] += 1
            for p, s in k.items():
                if p.startswith("__"):
                    continue
                knobs["params"] += 1
                knobs[s] += 1
            found["dead_knob"].update(knob_failures(name, k))
    scope["empty_input"] = emp
    scope["dead_knob"] = knobs
    return found, scope


def new_gaps(found, debt, gaps=GAPS):
    """``[(gap, key, category)]`` observed now but not in the debt ledger."""
    return [(g, k, c) for g in gaps for k, c in sorted(found[g].items()) if k not in debt.get(g, {})]


def stale_gaps(found, debt, verdict=None, gaps=GAPS):
    """Debt rows that no longer fail. Probe-based rows of an op that was not judged here
    (skipped for a missing backend) are kept, so the ledger is the same in every environment."""
    out = []
    for g in gaps:
        for k in sorted(debt.get(g, {})):
            if k in found[g]:
                continue
            if g != "description" and verdict is not None:
                op = k.split(".", 1)[0] if g == "dead_knob" else k
                v = verdict.get(op)
                if v is None:
                    out.append((g, k, "not in the ledger tier any more"))
                    continue
                gg = v.get("gaps") or {}
                if g == "empty_input" and (gg.get("empty") or {}).get("outcome") in (None, "skip"):
                    continue
                if g == "dead_knob":
                    kn = gg.get("knobs")
                    if kn is None or kn.get("slow") or kn.get(k.split(".", 1)[1]) in (None, "unmeasured"):
                        continue
            out.append((g, k, "passes now"))
    return out


def write_debt(found):
    doc = {"_note": "記述・空入力・効かないノブの既存分(tests/test_op_descriptions.py と "
                    "tests/test_ledger_contracts.py のラチェット)。"
                    "増えたら落ち、直って通るようになっても落ちる(= 縮むしかない)。key -> 理由の区分。",
           "_written": time.strftime("%Y-%m-%d"),
           "counts": {g: len(found[g]) for g in GAPS},
           "debt": found}
    with open(DEBT, "w", encoding="utf-8", newline="\r\n") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")


def summary(found, scope):
    lines = []
    for g in GAPS:
        cats = {}
        for c in found[g].values():
            cats[c] = cats.get(c, 0) + 1
        lines.append("  %-12s %4d  %s  scope=%s" % (g, len(found[g]), dict(sorted(cats.items())), scope.get(g)))
    return "\n".join(lines)


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description="Description / empty-input / dead-knob gaps of the ledger.")
    p.add_argument("--write", action="store_true", help="rewrite docs/LEDGER_GAP_DEBT.json (only to shrink it)")
    p.add_argument("--json", help="dump the observed gaps and scopes to this path")
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args(argv)
    t0 = time.perf_counter()
    verdict = run(verbose=a.verbose)
    found, scope = observed(verdict)
    print(summary(found, scope))
    print("(%.1f s)" % (time.perf_counter() - t0))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"found": found, "scope": scope,
                       "gaps": {n: v.get("gaps") for n, v in verdict.items()}},
                      f, ensure_ascii=False, indent=1, default=str)
    if a.write:
        write_debt(found)
    return 0


if __name__ == "__main__":
    sys.exit(main())
