"""Re-placed folded names are kept only if they are better, ties going to fewer unplaced names (review 078, R122_DIM-2)."""
import optdraw as D
import raytrace3d as R3


def _eleven_surfaces():
    S = []
    for k in range(11):
        i = k + 1
        e = {"R": 220.0 if k % 2 == 0 else -220.0, "n": "BK7" if k % 2 == 0 else 1.0, "t": 3.0 if k % 2 == 0 else 6.0,
             "label": ("Mirror%d" % i) if i % 3 == 0 else ("Lens%d" % i)}
        if k == 10:
            e["n"], e["t"] = 1.0, 45.0
        if k == 0:
            e["ap"] = 9.0
        S.append(e)
    return R3.noncoaxial_system(S, stop=0)


def test_a_tie_does_not_keep_one_more_unplaced_name():
    # re-placed: 2 unplaced + 4 overlaps + 2 in the ray bundle; plain: 1 + 2 + 5. Same sum, the plain one is kept.
    d = D.noncoaxial_drawing(_eleven_surfaces(), rotate_deg=90)
    assert [u["text"] for u in d["meta"]["declutter"]["unplaced"]] == ["Mirror6"]


def test_a_better_sum_still_keeps_the_re_placed_names():
    names = ["A1", "Relay-lens-2", "M3", "Tube lens 4", "L5", "Cold stop 6"]
    S = []
    for j in range(3):
        S.append({"R": 300.0, "t": 5.0, "n": "BK7", "ap": 24.0, "label": names[2 * j]})
        S.append({"R": -300.0, "t": 11.0 if j < 2 else None, "n": 1.0, "label": names[2 * j + 1]})
    d = D.noncoaxial_drawing(R3.noncoaxial_system(S, field=(0.0, 0.0)), rotate_deg=270)
    b = D._ray_bundles(d["entities"])
    inside = [e for e in d["entities"] if e["type"] == "text" and str(e.get("tag", "")).startswith("label:")
              and D._in_bundle(D._text_box(e), b)]
    assert len(inside) == 1                       # re-placed: 1 + 5 + 1 against plain 1 + 4 + 4
