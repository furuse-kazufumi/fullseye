"""S1 — the evolution core (memetic, per problem).

Evolves typed-pipeline genomes with a (mu+lambda) ES plus a light memetic local
refinement on the elite. Fitness is the TRAIN score only; the HOLDOUT score is
tracked every generation but NEVER used for selection — the honest guard against
the 'pseudo-equation trap'. Deterministic given --seed.

Writes pareto_<problem>.json and champion_<problem>.json into the shared workdir.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from fslib import FsValueError, check_count, check_nonnegative_count
import baseline
import ops
import problems


def _refine(genome, fit_fn, rng, steps=15, sigma=0.05):
    g = genome.copy()
    best = fit_fn(g)
    for _ in range(steps):
        j = int(rng.integers(0, ops.GENOME_LEN))
        cand = g.copy()
        cand[j] = float(np.clip(cand[j] + rng.normal(0, sigma), 0.0, 1.0))
        s = fit_fn(cand)
        if s > best:
            g, best = cand, s
    return g, best


def _score_champion(prob, genome, data):
    """Score a final champion as a fixed pipeline and propagate backend failures."""
    return prob.score_stages(ops.decode(genome, prob.in_sort), data)


def _json_score(value):
    """Round finite scores; represent non-finite history values as JSON null."""
    return round(value, 4) if np.isfinite(value) else None


def run(problem, workdir="out/worklog/imgevolve", gens=50, pop=24, seed=0, out=None,
        verbose=True, seed_baselines=False):
    """Evolve one problem for one seed; write champion/pareto; return the champion dict.

    Selection is on TRAIN only; HOLDOUT is tracked but never selected on (honest
    guard against the pseudo-equation trap).

    ``problem`` may be a registered problem NAME (str) or a Problem instance
    (e.g. one built by ``Problem.from_pairs`` from real frames) — the latter lets
    real-data problems drive evolution without registering them globally.

    ``seed_baselines`` (default **off**, so existing runs are byte-identical) seeds
    two individuals of the initial population with the trivial (all-identity) and
    hand pipelines. It exists because on a **narrow** start sort the chance that
    random initialisation even *finds* the trivial pipeline is
    ``(1/candidates)**N_SLOTS`` — measured 2026-09-01 on the new ``points`` data kind:
    25 candidates, 6 slots, 4e-9. A 3200-evaluation search there returned a locked
    score of 0.436 against 0.675 for doing nothing, i.e. evolution could not reach
    the baseline it is supposed to be judged against, which makes the comparison
    vacuous rather than merely disappointing. Seeding does NOT weaken the honesty
    guard: selection is still train-only and the locked split is still untouched;
    it only starts the search from a known point instead of from noise.
    """
    pop = check_count(pop, "pop", "evolve.run")
    gens = check_nonnegative_count(gens, "gens", "evolve.run")
    if isinstance(problem, problems.Problem):
        prob = problem
        problem = prob.name
    else:
        prob = problems.PROBLEMS[problem]
    # A failed optional branch is recorded only for this evolution run.
    # 依存欠けをこの進化実行だけの通知用に記録し、候補列は変えない。
    ops.reset_runtime_unavailable()
    wd = Path(workdir); wd.mkdir(parents=True, exist_ok=True)
    bpath = wd / f"baseline_{problem}.json"
    base = json.loads(bpath.read_text(encoding="utf-8")) if bpath.exists() else {}
    cfg = baseline.validate_cfg(base.get("config", baseline.DEFAULT_CFG), "evolve.run")

    tr = prob.make(cfg["n_train"], cfg["size"], cfg["seed"])
    ho = prob.make(cfg["n_holdout"], cfg["size"], cfg["seed"] + 10_000)
    # THIRD split — a LOCKED holdout, distinct from both train (seed) and the
    # per-gen search-validation holdout (seed+10000). It is evaluated EXACTLY ONCE
    # on the final champion (below), never per-gen and never for selection, so it
    # is the strongest honesty guard against the pseudo-equation trap. Selection is
    # unchanged (train-only); adding this split cannot move the champion. Backward
    # compatible: the existing "holdout" key keeps its meaning; "locked_holdout" is
    # additive. Size defaults to n_holdout; override via config "n_locked".
    n_locked = cfg.get("n_locked", cfg["n_holdout"])
    locked = prob.make(n_locked, cfg["size"], cfg["seed"] + 20_000)
    n_nonfinite_train = 0

    def train_fit(g):
        nonlocal n_nonfinite_train
        value = prob.score(g, tr)
        if not np.isfinite(value):
            n_nonfinite_train += 1
            return -np.inf
        return value

    holdout_fit = lambda g: prob.score(g, ho)  # noqa: E731

    rng = np.random.default_rng(seed)
    mu = max(1, min(pop - 1, max(2, pop // 4))) if pop > 1 else 1  # keep >=1 child slot for tiny pops
    popm = rng.random((pop, ops.GENOME_LEN))
    rg = base.get("random", {}).get("genome")
    if rg and len(rg) == ops.GENOME_LEN:
        popm[0] = np.asarray(rg, np.float64)
    if seed_baselines and pop >= 3:
        # 既知の baseline を初期集団に置く(狭い sort では乱数では届かないため)。
        # 表現できない baseline は None が返るので黙って飛ばす — 近い op で
        # 代用したら種が別物になり、実験の意味が変わる。
        for slot, spec in ((1, []), (2, prob.hand_stages())):
            g = ops.genome_for_names(
                [{"op": s.op, "a": s.a, "b": s.b} for s in spec], prob.in_sort)
            if g is not None:
                popm[slot] = g

    # 初期集団も世代 0 の選抜対象である。gens=0 でも全個体を採点し、
    # Initial members are candidates even when no offspring generation is requested.
    fits = np.array([train_fit(g) for g in popm])
    initial_best = int(np.argmax(fits))
    champ, champ_tr = popm[initial_best].copy(), float(fits[initial_best])
    history = []
    for gen in range(gens):
        elite = popm[np.argsort(-fits)[:mu]].copy()
        best_g, best_s = _refine(elite[0].copy(), train_fit, rng)
        if best_s > champ_tr:
            champ, champ_tr = best_g.copy(), best_s
        elite[0] = best_g
        children = []
        while len(children) < pop - mu:
            parent = elite[int(rng.integers(0, mu))]
            children.append(np.clip(parent + rng.normal(0, 0.12, ops.GENOME_LEN), 0.0, 1.0))
        popm = np.vstack([elite, np.array(children)]) if children else elite.copy()
        history.append({"gen": gen, "best_train": _json_score(champ_tr),
                        "best_holdout": _json_score(holdout_fit(champ))})
        if gen + 1 < gens:
            fits = np.array([train_fit(g) for g in popm])
        if verbose and (gen % 10 == 0 or gen == gens - 1):
            print(f"  [{problem}] gen {gen:3d} train {champ_tr:.3f} holdout {holdout_fit(champ):.3f}", flush=True)

    # Touch the LOCKED holdout exactly once, on the final champion only.
    holdout_value = _score_champion(prob, champ, ho)
    locked_value = _score_champion(prob, champ, locked)
    bad_scores = [("train", champ_tr), ("holdout", holdout_value),
                  ("locked_holdout", locked_value)]
    bad = [(name, value) for name, value in bad_scores if not np.isfinite(value)]
    if bad:
        fields = ", ".join(f"{name}={value!r}" for name, value in bad)
        raise FsValueError(
            "evolve.run: champion has non-finite score(s) "
            f"({fields}); n_nonfinite_train={n_nonfinite_train}. "
            "Review the metric or targets before writing artifacts"
        )

    locked_holdout = round(locked_value, 4)
    champion = {
        "problem": problem, "unit": prob.unit,
        "input_sort": prob.in_sort,
        "genome": champ.tolist(), "pipeline": ops.pipeline_str(champ, prob.in_sort),
        # Name-pinned, index-independent champion record (cross-install reload via
        # ops.decode_by_names) — additive; does not affect selection or scoring.
        "pipeline_stages": ops.pipeline_stages(champ, prob.in_sort),
        "train": round(champ_tr, 4), "holdout": round(holdout_value, 4),
        "locked_holdout": locked_holdout,
        "config": cfg, "seed": seed, "gens": gens, "pop": pop,
    }
    if n_nonfinite_train:
        champion["n_nonfinite_train"] = n_nonfinite_train
    pareto = {"problem": problem, "config": cfg, "seed": seed, "history": history, "champion": champion}
    if n_nonfinite_train:
        pareto["n_nonfinite_train"] = n_nonfinite_train
    champion_json = json.dumps(champion, indent=2, allow_nan=False)
    pareto_json = json.dumps(pareto, indent=2, allow_nan=False)
    out_json = json.dumps(pareto, indent=2, allow_nan=False) if out else None
    (wd / f"champion_{problem}.json").write_text(champion_json, encoding="utf-8")
    (wd / f"pareto_{problem}.json").write_text(pareto_json, encoding="utf-8")
    if out:
        p = out if out.endswith(".json") else out + ".json"
        Path(p).write_text(out_json, encoding="utf-8")
    if verbose:
        print(f"[evolve:{problem}] champion: {champion['pipeline']} | train {champ_tr:.3f} "
              f"holdout {champion['holdout']:.3f} ({prob.unit})")
        if (notice := ops.runtime_unavailable_summary()) is not None:
            print(f"[evolve:{problem}] {notice}")
    return champion


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--problem", default="denoise", choices=list(problems.PROBLEMS))
    ap.add_argument("--workdir", default="out/worklog/imgevolve")
    ap.add_argument("--gens", type=int, default=50)
    ap.add_argument("--pop", type=int, default=24)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    try:
        pop = check_count(a.pop, "pop", "evolve.main")
        gens = check_nonnegative_count(a.gens, "gens", "evolve.main")
    except FsValueError as exc:
        ap.error(str(exc))
    run(a.problem, a.workdir, gens, pop, a.seed, a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
