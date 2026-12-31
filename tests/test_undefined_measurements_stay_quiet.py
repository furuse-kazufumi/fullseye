"""Measurements on degenerate shapes answer as in 1.4.2: value, warnings, ledger and strict calls.
退化した形の測定は 1.4.2 と同じ: 値・警告の数・劣化の台帳の数・strict の断り。

The advance notice of 2.0.0 for undefined measurements has its own rules (once per process, not in the ledger of
fallbacks, with the number of pictures) and is not here yet. Branches older than 1.4.2 carry another form of it; this
test stops them. The record comes from a27d96dd8d: ``python tests/test_undefined_measurements_stay_quiet.py <file>``.
"""
import json
import sys
import warnings
from pathlib import Path

import numpy as np

from conftest import _have_backend

RECORD = Path(__file__).parent / "fixtures" / "undefined_measurements_1_4_2.json"

#: answers that 1.4.3 changes on purpose: name/input -> (the new answer, why) / 1.4.3 でわざと変えた答えと理由
CHANGED = {
    "xsk3_estimate_sigma | empty": (0.0, "the noise of a picture of one value is 0; 1.4.2 gave 1.0, the top of the scale"),
}

#: operators of the record that are not registered without an optional package (in 1.4.2 too): name -> what they need
#: 任意の部品が無いと登録されない op(1.4.2 も同じ)
NEEDS = {"xcv3_agast_count": "cv2.xfeatures2d", "xcv3_brisk_count": "cv2.xfeatures2d", "xmh_pftas": "mahotas", "xmh_zernike": "mahotas"}


def _inputs():
    def mask(*boxes):
        m = np.zeros((24, 32))
        for r0, r1, c0, c1 in boxes:
            m[r0:r1, c0:c1] = 1.0
        return m

    def contour(*points):
        return {"shape": (24, 32), "cs": [np.array(points, float)] if points else []}

    regions = {"empty": mask(), "one pixel": mask((9, 10, 12, 13)), "two pixels": mask((9, 10, 12, 14)),
               "row": mask((9, 10, 5, 25)), "column": mask((4, 20, 12, 13)), "square": mask((6, 16, 10, 20)),
               "full": mask((0, 24, 0, 32)), "bar": mask((8, 13, 4, 26))}
    contours = {"none": contour(), "one point": contour((5, 5)), "two points": contour((5, 5), (9, 14)),
                "three points": contour((5, 5), (9, 14), (16, 6)), "line": contour(*[(4 + k, 3 + 2 * k) for k in range(10)]),
                "same point": contour(*[(7, 7)] * 8),
                "square": contour((5, 5), (5, 10), (5, 15), (10, 15), (15, 15), (15, 10), (15, 5), (10, 5), (5, 5))}
    return {"region": regions, "contour": contours, "image": regions}


def _parts():
    """Label images: the regions above, and the same square turned by 24 angles. / 上の領域と、24 の角度に回した正方形。"""
    parts = {name: (m > 0).astype(np.int32) for name, m in _inputs()["region"].items() if m.any()}
    r, c = np.mgrid[-14:15, -14:15].astype(float)
    turned = [np.maximum(abs(r * np.cos(t) + c * np.sin(t)), abs(c * np.cos(t) - r * np.sin(t))) <= 7.3
              for t in np.arange(24) * np.pi / 48]
    parts["turned squares"] = np.hstack([m * np.int32(k + 1) for k, m in enumerate(turned)])
    return parts


def _plain(v):
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, (str, bool, type(None))):
        return v
    a = np.asarray(v)
    if a.size > 16:
        return ["array", list(a.shape), str(a.dtype), float(np.nansum(a)), float(np.nanmax(np.abs(a)))]
    return a.astype(float).tolist() if a.dtype.kind in "biuf" else str(a.tolist())


def measure():
    """name/input -> [value, warnings, ledger rows, strict answer] of every registry operator that measures a shape."""
    import fullseye
    import ops

    rows, inputs = {}, _inputs()
    for op in sorted(ops.REGISTRY, key=lambda o: o.name):
        if op.in_kind not in inputs or op.out_kind not in ("feature", "match"):
            continue
        for label, value in inputs[op.in_kind].items():
            row = []
            for strict in (False, True):
                fullseye.clear_fallbacks(reset_warnings=True)
                with warnings.catch_warnings(record=True) as told:
                    warnings.simplefilter("always")
                    try:
                        answer = _plain(fullseye.apply(value, op.name, **({"on_error": "raise"} if strict else {})))
                    except Exception as exc:  # noqa: BLE001 (which error it is, is the record)
                        answer = "refused: " + type(exc).__name__
                row += [answer, sum("ullseye" in w.category.__name__ for w in told), len(fullseye.fallbacks())]
            rows["%s | %s" % (op.name, label)] = row
    for label, value in _parts().items():
        fullseye.clear_fallbacks(reset_warnings=True)
        with warnings.catch_warnings(record=True) as told:
            warnings.simplefilter("always")
            table = fullseye.object_table(value, features="all")
        for name in table["columns"]:
            column = np.asarray(table[name])
            if column.dtype.kind in "biuf":
                rows["object_table.%s | %s" % (name, label)] = [column.astype(float).tolist(), len(told), len(fullseye.fallbacks())]
    fullseye.clear_fallbacks(reset_warnings=True)
    return rows


def _same(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, float) and isinstance(b, float):
        return a == b or (a != a and b != b) or abs(a - b) <= max(2.3e-10 * max(abs(a), abs(b)), 1e-12)
    return a == b


def test_degenerate_shapes_answer_as_in_1_4_2():
    old = json.loads(RECORD.read_text(encoding="utf-8"))
    now = json.loads(json.dumps(measure()))
    assert len(old) > 1000
    for key, (answer, why) in CHANGED.items():
        assert why and old[key][0] != answer, key
        old[key] = [answer, *old[key][1:3], answer, *old[key][4:]]
    absent = {op for op, needed in NEEDS.items() if not _have_backend(needed)}
    gone = sorted(k for k in old.keys() - now.keys() if k.split(" | ")[0] not in absent)
    # An ellipse fitted to points on one line has no unique answer: its direction moves by 1e-4 with the processor (1.4.2 too).
    # 一直線の点に当てた楕円は一意に決まらず、向きが CPU によって 1e-4 ほど動く。
    line = "orientation_xld | line"
    for row in (old[line], now[line]):
        assert abs(row[0] - 0.5 - np.arctan(2) / np.pi) < 2e-4 and abs(row[3] - row[0]) < 2e-4
        row[0] = row[3] = None
    changed = {k: (old[k], now[k]) for k in old if k in now and not _same(old[k], now[k])}
    assert not gone and not changed, "%d changed, %d gone: %s" % (len(changed), len(gone), (list(changed.items())[:6], gone[:6]))


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(json.dumps(measure(), ensure_ascii=False, separators=(",", ":")).replace('],"', '],\n"') + "\n",
                                 encoding="utf-8", newline="\n")
