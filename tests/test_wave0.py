"""Wave-0 safety gate — proves the evolutionary north-star is UNCHANGED.

These three additive Wave-0 changes must never move the current evolutionary
behavior in this (all-backends-installed) environment:

  (1) stable op slots + name-pinned champion records (ops.SLOTS / pipeline_stages
      / decode_by_names) — index-based decode() left byte-identical,
  (2) a third LOCKED holdout in evolve.run, evaluated exactly once, selection
      unchanged (train-only),
  (3) Problem.from_pairs — real (input, target) frames can drive evolution.

The gate: a fixed set of genomes must decode to the SAME pipeline_str across every
start sort, and the denoise/edge champions must score IDENTICALLY, versus values
captured from the PRE-CHANGE code (embedded below as PINS). The strict pins are
guarded by a registry fingerprint: on an install with a different backend set the
candidate counts differ, so the index-based pins are skipped (honestly — they are
install-specific) while the install-independent invariants still run.
"""
from __future__ import annotations

import json
import os

import numpy as np
import pytest

import evolve
import ops
import problems

# The Wave-0 north-star baseline lives in data/wave0_pins.json (regenerate with
# `py -3.11 recapture_wave0_pins.py --write` after a deliberate op-add). If these
# values change without a recapture, an "additive" edit silently altered
# decode/selection — the gate has caught a north-star regression.
_PINS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "data", "wave0_pins.json")
with open(_PINS_PATH, encoding="utf-8") as _f:
    PINS = json.load(_f)

SORTS = ["image", "region", "feature", "contour", "match", "volume", "any"]

# The index-based pins are only valid for the exact backend set they were captured
# on. Fingerprint the registry so a different install skips them cleanly.
_FINGERPRINT_OK = all(len(ops._candidates(s)) == PINS["cand_counts"][s] for s in SORTS)
_skip_install = pytest.mark.skipif(
    not _FINGERPRINT_OK,
    reason="registry candidate counts differ from the pinned all-backends install; "
           "index-based pins are install-specific (name-pinned invariants still run)")


# --------------------------------------------------------------------------- #
# Install-independent invariants (always run).                                #
# --------------------------------------------------------------------------- #
def test_slots_are_registration_order():
    """SLOTS freezes each op's registration-order index. A handful of names occur
    twice (core + a backend override); like RT/_BY_NAME, SLOTS resolves a name to
    its LAST (canonical) occurrence — the exact op that actually executes. And
    _candidates(sort) is the registration-order filter of REGISTRY (object order
    preserved), which is what decode() indexes into."""
    assert ops.SLOTS == {op.name: i for i, op in enumerate(ops.REGISTRY)}
    # SLOTS points at the canonical op the name resolves to (matches _BY_NAME/RT).
    for name, i in ops.SLOTS.items():
        assert ops.REGISTRY[i].name == name
        assert ops._BY_NAME[name] is ops.REGISTRY[i]
    # _candidates preserves REGISTRY order (deterministic within an install).
    # 2026-09-07: entry bridges (category "bridge", backends_bridge) are in
    # REGISTRY for the name path but are NOT candidates — that is exactly what
    # keeps every pinned candidate list (and so every genome -> op index) intact.
    # 新しい境界 op は名前で指定する。 / Select the new edge operators by name.
    named_only = {"edges_color_sub_pix_dizenzo", "edges_sub_pix_step"}
    assert {op.name for op in ops.REGISTRY[-len(named_only):]} == named_only
    for sort in [*SORTS, "color"]:
        expected = [op for op in ops.REGISTRY if op.in_sort in (sort, ops.ANY)
                    and op.category not in ops._NOT_A_CANDIDATE and op.name not in named_only]
        assert ops._candidates(sort) == expected
    assert not any(op.category in ops._NOT_A_CANDIDATE
                   for s_ in SORTS for op in ops._candidates(s_))


def test_decode_is_deterministic_across_sorts():
    """A fixed genome decodes to byte-identical stages on repeat — the property
    the holdout scoring's reproducibility rests on."""
    for g in PINS["genomes"]:
        for sort in SORTS:
            s1 = [(s.op, s.a, s.b, s.sort) for s in ops.decode(g, sort)]
            s2 = [(s.op, s.a, s.b, s.sort) for s in ops.decode(g, sort)]
            assert s1 == s2


def _out_equal(a, b):
    """Equality for any pipeline output sort — array (image/region/volume), contour
    dict, or scalar feature. A pin genome may decode to any sort once more ops widen
    the candidate sets, so the roundtrip check must not assume a 2-D array."""
    if isinstance(a, dict) or isinstance(b, dict):
        if not (isinstance(a, dict) and isinstance(b, dict)):
            return False
        if a.get("shape") != b.get("shape"):
            return False
        ca, cb = a.get("cs", []), b.get("cs", [])
        return len(ca) == len(cb) and all(
            np.array_equal(np.asarray(x, np.float64), np.asarray(y, np.float64))
            for x, y in zip(ca, cb))
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        return np.array_equal(np.asarray(a, np.float64), np.asarray(b, np.float64))
    return float(a) == float(b)


def test_decode_by_names_roundtrip_reconstructs_pipeline():
    """pipeline_stages() -> decode_by_names() rebuilds the exact same pipeline
    (name-pinned, index-independent) and runs to identical output."""
    img = np.clip(np.random.default_rng(1).random((32, 32)), 0, 1)
    for g in PINS["genomes"]:
        specs = ops.pipeline_stages(g, "image")
        rebuilt = ops.decode_by_names(specs)
        # same string form as the index-based decode (identity dropped)
        assert ops.stages_str(rebuilt) == ops.pipeline_str(g, "image")
        # and identical result when executed (any output sort)
        assert _out_equal(ops.run_genome(g, img, "image"), ops.run_stages(rebuilt, img))


# --------------------------------------------------------------------------- #
# Strict pins (guarded by the all-backends fingerprint).                      #
# --------------------------------------------------------------------------- #
@_skip_install
def test_pipeline_str_pinned_for_fixed_genomes_and_sorts():
    """>=5 fixed genomes x every start sort: pipeline_str is byte-identical to the
    pre-change capture. This is the decode-did-not-move gate."""
    assert len(PINS["genomes"]) >= 5
    for g, pin in zip(PINS["genomes"], PINS["pins"]):
        for sort in SORTS:
            assert ops.pipeline_str(g, sort) == pin[sort], f"decode moved for sort {sort}"


# --------------------------------------------------------------------------- #
# North-star = FIXED reference pipelines (name-pinned, core ops). Their score is
# invariant to op-adding (only that pipeline's own ops matter), so a mismatch means
# a building-block op changed behaviour — the real regression this gate must catch.
# Always runs (core ops are always present); regenerate with recapture_wave0_pins.py.
# (An evolved champion is deliberately NOT pinned: at gens=8 it is search-variance —
# adding an op remaps decode() indices so the tiny search finds a different pipeline.)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("prob_name", sorted(PINS["reference_pipelines"]))
def test_reference_pipeline_score_unchanged(prob_name):
    ref = PINS["reference_pipelines"][prob_name]
    prob = problems.PROBLEMS[prob_name]
    stages = ops.decode_by_names(ref["stages"])
    assert ops.stages_str(stages) == ref["pipeline"]
    tr = prob.make(14, 64, 0)
    ho = prob.make(8, 64, 10_000)
    assert round(prob.score_stages(stages, tr), 4) == ref["train"]
    assert round(prob.score_stages(stages, ho), 4) == ref["holdout"]


# --------------------------------------------------------------------------- #
# Evolution mechanism: a lightweight champion (gens=3) for the name-pin record and
# locked-holdout invariants — we test the machinery, not a fragile evolved score.
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def champ(tmp_path_factory):
    wd = tmp_path_factory.mktemp("wave0_champ")
    return evolve.run("denoise", workdir=str(wd), gens=3, pop=8, seed=0, verbose=False)


def test_champion_carries_name_pinned_record_and_roundtrips(champ):
    assert champ.get("pipeline_stages")
    rebuilt = ops.decode_by_names(champ["pipeline_stages"])
    assert ops.stages_str(rebuilt) == champ["pipeline"]
    # executes to the same result as the index-based genome decode
    img = np.clip(np.random.default_rng(2).random((48, 48)), 0, 1)
    g = np.asarray(champ["genome"], np.float64)
    assert _out_equal(ops.run_genome(g, img, "image"), ops.run_stages(rebuilt, img))


def test_locked_holdout_is_recorded_and_recomputable(champ):
    assert "locked_holdout" in champ
    # It must equal a fresh score on the seed+20000 split — proof it is a real
    # single evaluation of that third split, recorded once.
    prob = problems.PROBLEMS["denoise"]
    cfg = champ["config"]
    n_locked = cfg.get("n_locked", cfg["n_holdout"])
    locked = prob.make(n_locked, cfg["size"], cfg["seed"] + 20_000)
    recomputed = round(prob.score(np.asarray(champ["genome"], np.float64), locked), 4)
    assert recomputed == champ["locked_holdout"]


def test_locked_split_is_distinct_from_train_and_holdout():
    prob = problems.PROBLEMS["denoise"]
    tr = prob.make(14, 64, 0)
    ho = prob.make(8, 64, 10_000)
    lk = prob.make(8, 64, 20_000)
    assert not np.array_equal(lk["input"], tr["input"][: lk["input"].shape[0]])
    assert not np.array_equal(lk["input"], ho["input"])


# --------------------------------------------------------------------------- #
# (3) Problem.from_pairs — real frames drive evolution.                       #
# --------------------------------------------------------------------------- #
def test_from_pairs_make_score_and_evolve_accepts_it(tmp_path):
    rng = np.random.default_rng(7)
    clean = np.stack([np.clip(rng.random((32, 32)), 0, 1) for _ in range(6)])
    noisy = np.clip(clean + rng.normal(0, 0.15, clean.shape), 0, 1)
    prob = problems.Problem.from_pairs(noisy, clean, name="realpairs", unit="dB PSNR")

    # make/score work
    data = prob.make(4, 0, 0)
    assert data["input"].shape[0] == 4 and data["items"].shape[0] == 4
    g = rng.random(ops.GENOME_LEN)
    assert isinstance(prob.score(g, data), float)

    # evolve.run accepts a Problem instance (not just a registered name)
    champ = evolve.run(prob, workdir=str(tmp_path), gens=3, pop=6, seed=0, verbose=False)
    assert champ["problem"] == "realpairs"
    assert "pipeline_stages" in champ and "locked_holdout" in champ
    # reproducible given seed
    champ2 = evolve.run(prob, workdir=str(tmp_path / "b"), gens=3, pop=6, seed=0, verbose=False)
    assert champ["genome"] == champ2["genome"] and champ["train"] == champ2["train"]


def test_from_pairs_scalar_targets_and_default_metric(tmp_path):
    rng = np.random.default_rng(9)
    imgs = np.stack([np.clip(rng.random((24, 24)), 0, 1) for _ in range(4)])
    counts = np.array([1.0, 2.0, 3.0, 4.0])  # scalar targets -> 1/(1+err) default
    prob = problems.Problem.from_pairs(imgs, counts, name="cnt")
    data = prob.make(4, 0, 0)
    assert 0.0 <= prob.score(rng.random(ops.GENOME_LEN), data) <= 1.0


def test_from_pairs_rejects_empty_or_mismatched():
    with pytest.raises(ValueError):
        problems.Problem.from_pairs(np.zeros((0, 8, 8)), np.zeros((0, 8, 8)))
    with pytest.raises(ValueError):
        problems.Problem.from_pairs(np.zeros((3, 8, 8)), np.zeros((2, 8, 8)))
