import numpy as np
import pytest

import matching
from matching import _f, _ncc_candidates, _ncc_map, _ncc_model_arrays

def _previous_find_ncc_model(model, image, min_score: float = 0.5, *, num_matches=1,
                   max_overlap=0.5, subpixel="none", angle_start=None,
                   angle_extent=None, num_levels=None, min_distance=None) -> dict:
    unsupported = {"angle_start": angle_start, "angle_extent": angle_extent,
                   "num_levels": num_levels}
    for name, value in unsupported.items():
        if value is not None:
            raise NotImplementedError(
                f"find_ncc_model: {name} is not implemented in this version — "
                "rotation search and pyramids are tracked as H07 stage 2"
            )
    if int(num_matches) != num_matches or num_matches < 1:
        raise ValueError("num_matches must be a positive integer")
    if not 0.0 <= max_overlap <= 1.0:
        raise ValueError("max_overlap must be between 0 and 1")
    if subpixel not in {"none", "interpolation"}:
        raise ValueError("subpixel must be 'none' or 'interpolation'")
    if isinstance(model, dict):
        model = _ncc_model_arrays(model)
        t = model["template"]
    else:
        t = _f(model)
    m = _ncc_map(model if isinstance(model, dict) else t, image)
    if m.size == 0:
        return {"row": -1, "col": -1, "column": -1, "score": 0.0,
                "found": False, "matches": []}
    idx = np.unravel_index(int(np.argmax(m)), m.shape)
    score = float(m[idx])
    # **基準点はテンプレート中心**。_ncc_map の添字は左上なので中心へ直す。
    # HALCON の find_ncc_model が返すのはモデルの原点(既定 = 中心)であり、
    # 同じ物を探しても形状マッチ側 (find_shape_model) とテンプレート半分だけ
    # 座標がずれていた(実測: 中心 (60,150) に対し (40,130) を返していた)。
    # 左上が要る呼び出しのために row_tl/col_tl も併記する。
    r0, c0 = int(idx[0]), int(idx[1])
    origin = model.get("origin", (t.shape[0] // 2, t.shape[1] // 2)) \
        if isinstance(model, dict) else (t.shape[0] // 2, t.shape[1] // 2)
    r, c = r0 + origin[0], c0 + origin[1]
    candidate_threshold = -np.inf if int(num_matches) == 1 else min_score
    matches = list(_ncc_candidates(m, t.shape, candidate_threshold, int(num_matches),
                                   max_overlap, min_distance, subpixel, origin))
    result = {"row": r, "col": c, "column": c, "row_tl": r0, "col_tl": c0,
              "score": score, "found": score >= min_score, "matches": matches}
    if subpixel == "interpolation":
        if matches and matches[0]["row_tl"] == r0 and matches[0]["col_tl"] == c0:
            result["row_sub"] = matches[0]["row_sub"]
            result["col_sub"] = matches[0]["col_sub"]
        else:
            result["row_sub"] = float(r)
            result["col_sub"] = float(c)
    return result


@pytest.mark.parametrize("seed", range(28))
def test_single_ncc_match_preserves_previous_sort(seed):
    rng = np.random.default_rng(seed)
    image = rng.random((32, 64))[:, ::2]
    template = image[6:11, 4:11].copy()
    image[22:27, 21:28] = template
    kwargs = {"subpixel": "interpolation" if seed % 2 == 0 else "none",
              "num_matches": 1 if seed < 24 else 3, "min_score": 1.1 if seed % 3 == 0 else 0.0}
    kind = seed % 8
    if kind == 0:
        image.fill(0)
    elif kind == 1:
        image = image[::-1].astype(">f8")
    elif kind == 2:
        image = image[:1, :1]
    elif kind == 3:
        image = image[:0]
    elif kind == 4:
        image[0, 0] = np.nan
    elif kind == 5:
        image = np.ma.array(image, mask=(image > 0.9))
    image.setflags(write=False)
    model = matching.create_ncc_model(template)
    if seed % 3 == 0:
        model = {**model, "origin": [1.5, 2.25]}
    if kind == 4:
        with pytest.raises(ValueError) as old:
            _previous_find_ncc_model(model, image, **kwargs)
        with pytest.raises(type(old.value)) as new:
            matching.find_ncc_model(model, image, **kwargs)
        assert str(new.value) == str(old.value)
    else:
        assert matching.find_ncc_model(model, image, **kwargs) == _previous_find_ncc_model(model, image, **kwargs)
