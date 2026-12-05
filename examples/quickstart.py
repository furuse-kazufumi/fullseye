"""imgevolve quickstart — the whole workflow in one runnable file.

    py -3.11 examples/quickstart.py

Shows: (1) the operator registry, (2) applying a typed hand pipeline, (3) decoding
a genome, (4) scoring on a task, (5) running the evolution driver, (6) codegen +
differential test. Run from the repo root (so `import ops` resolves).
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ops  # noqa: E402
import problems  # noqa: E402

PY = sys.executable
EXAMPLES_DIR = Path(__file__).resolve().parent
ROOT = EXAMPLES_DIR.parent
CHECKOUT_STAGES = ("baseline.py", "evolve.py", "codegen.py", "difftest.py")


def main() -> None:
    seed = int(os.environ.get("FULLSEYE_QUICKSTART_SEED", "0"))
    ci = os.environ.get("CI", "") == "1"
    # 1. what's in the registry
    cats = ops.categories()
    print(f"registry: {ops.N_OPS} ops, {len(cats)} categories, "
          f"sorts={sorted({o.in_sort for o in ops.REGISTRY} | {o.out_sort for o in ops.REGISTRY})}")

    # 2. apply a typed HAND pipeline (image -> image): edge-preserving denoise
    img = problems._make_denoise(1, 64, 0)["input"][0]
    stages = [ops.stage("median", 0.3, 0.0), ops.stage("bilateral", 0.4, 0.1)]
    out = ops.run_stages(stages, img)
    print("hand pipeline:", " -> ".join(s.op for s in stages),
          f"| shape {out.shape}, mean {out.mean():.3f}")

    # 3. a full HALCON-shaped chain image -> region -> feature (count blobs)
    chain = [ops.stage("gaussian", 0.3, 0), ops.stage("otsu", 0, 0),
             ops.stage("remove_small", 0.2, 0), ops.stage("blob_count", 0, 0)]
    print("count chain:", " -> ".join(s.op for s in chain), "=>", float(ops.run_stages(chain, img)))

    # 4. an XLD contour chain image -> contour -> region
    xld = [ops.stage("edges_sub_pix", 0.2, 0), ops.stage("select_contours", 0.2, 0),
           ops.stage("contours_to_region", 0.3, 0)]
    reg = ops.run_stages(xld, img)
    print("XLD chain:", " -> ".join(s.op for s in xld), f"| region pixels {int(reg.sum())}")

    # 5. score a random genome on a task, then decode it to a readable pipeline
    prob = problems.PROBLEMS["count"]
    data = prob.make(6, 64, 0)

    # In the CI smoke mode, force the real-input branch that needs OpenCV.  A
    # zero-contour availability probe cannot exercise this branch, so the
    # individual-scoring path must do it and print its diagnostic notice.
    # CI の縮小実行では OpenCV を要する実入力経路を必ず通し、個体評価の通知を確認できるようにする。
    if ci:
        probe = ops.genome_for_names([
            {"op": "edges_sub_pix", "a": 0.2, "b": 0.0},
            {"op": "convexity_xld", "a": 0.0, "b": 0.0},
        ], prob.in_sort)
        if probe is None:
            raise SystemExit("quickstart: dependency probe pipeline is not representable")
        probe_score = prob.score(probe, prob.make(1, 64, seed))
        if not np.isfinite(probe_score):
            notice = ops.runtime_unavailable_summary()
            if notice is None:
                raise SystemExit("quickstart: dependency probe failed without a notice")
            print("dependency probe:", notice)

    g = np.random.default_rng(seed).random(ops.GENOME_LEN)
    print(f"random genome scores {prob.score(g, data):.3f} {prob.unit} | pipeline: {ops.pipeline_str(g)}")

    # 6. drive evolve -> codegen -> difftest (writes into a scratch workdir)
    # These four programs belong to a source checkout, not to the wheel's examples.
    wd = ROOT / "out" / "quickstart"
    missing = [name for name in CHECKOUT_STAGES if not (ROOT / name).is_file()]
    if missing:
        print("\nquickstart: checkout-only stages skipped (not present beside examples): "
              + ", ".join(missing))
        print("PASS: registry/API stages completed; the wheel has no checkout-only evolution scripts.")
        return

    baseline_args = ["baseline.py", "--problem", "edge", "--workdir", str(wd),
                     "--seed", str(seed)]
    evolve_args = ["evolve.py", "--problem", "edge", "--workdir", str(wd),
                   "--gens", "2" if ci else "8", "--seed", str(seed)]
    if ci:
        # CI=1 keeps every workflow stage but bounds the smoke-run workload.
        # CI=1 でも全 stage を実行しつつ、smoke test の仕事量だけを抑える。
        baseline_args += ["--n-train", "4", "--n-holdout", "3", "--size", "32",
                          "--random-samples", "24"]
        evolve_args += ["--pop", "8"]
    stage_args = (baseline_args,
                  # ★世代は 8(以前は 30)。見せるのは 4 段が通ることで、探索の質ではない。
                  #   30 世代は進化だけで手元 147 秒、CI の py3.12/3.14 では例全体が 600 秒を超えた(2026-11-04)。
                  evolve_args,
                  ["codegen.py", "--problem", "edge", "--workdir", str(wd)],
                  ["difftest.py", "--problem", "edge", "--workdir", str(wd)])
    for argv in stage_args:
        script = ROOT / argv[0]  # Resolve from this file, never from the caller's cwd.
        r = subprocess.run([PY, str(script), *argv[1:]], cwd=str(ROOT), capture_output=True, text=True)
        print("  " + (r.stdout.strip().splitlines() or [""])[-1])
        # **終了コードを見る。** 4 段すべてが落ちても空行を出して exit 0 にしない。
        if r.returncode != 0:
            tail = (r.stderr.strip().splitlines() or [""])[-1]
            raise SystemExit(
                f"quickstart: {argv[0]} が exit {r.returncode} で失敗しました\n  {tail}")

    for f in ("gen_edge.py", "gen_edge.c"):
        if not (wd / f).exists():
            raise SystemExit(f"quickstart: 生成されるはずの {f} がありません ({wd})")

    print("\ngenerated backend:", wd / "gen_edge.py", "(+ gen_edge.c). See docs/EXAMPLES.md for library recipes.")
    print("PASS: baseline -> evolve -> codegen -> difftest の 4 段が exit 0 で通り、"
          "生成物 gen_edge.py / gen_edge.c が揃っている")


if __name__ == "__main__":
    main()
