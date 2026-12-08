"""Hash native filter output for one rayon setting / rayon の設定ごとに核の出力をハッシュする。"""

from __future__ import annotations

import hashlib
import json
import os

import numpy as np

import fullseye


OPS = (
    "median", "gdilate", "gerode", "gopen", "gclose", "bothat",
    "gray_tophat", "mean_box", "gauss_filter", "bilateral", "unsharp",
)


def main() -> None:
    """Print signed output hashes; compare separate runs with 1 and default threads."""
    os.environ["FULLSEYE_FILTERS_BACKEND"] = "native"
    rng = np.random.default_rng(1208)
    image = rng.random((67, 71), dtype=np.float64)
    hashes = {}
    for name in OPS:
        output = np.ascontiguousarray(fullseye.apply(image, name, 0.6, 0.4))
        hashes[name] = hashlib.sha256(output.tobytes()).hexdigest()
    print(json.dumps(hashes, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
