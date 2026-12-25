"""_drawing_declutter の寸法の数字の独立レビュー(DIM-1・-2・-3)の試験。"""
import pytest

import optdraw as OD
import optscene as OS


def _vision(lights, WD):
    sensor = OS.sensor_spec(pixel_um=3.45, resolution=(1024, 768))
    lens = OS.lens_spec(focal_mm=25.0, f_number=4.0, working_distance_mm=WD)
    return OD.vision_setup_drawing(OS.vision_layout(sensor, lens, lights))


def _ring(R, H, WD):
    return _vision([OS.light_spec("ring", radius_mm=R, height_mm=H, n=12)], WD)


def _dim_texts(d):
    return [e for e in d["entities"] if e["type"] == "text" and str(e.get("tag", "")).startswith("dim:")]


def _assert_clean(out):
    ents = out["entities"]
    frame = tuple(float(v) for v in out["frame"])
    segs = [(a, b) for e in ents if e["type"] != "text" and e.get("tag") != "frame" for a, b in OD._segments(e)]
    boxes = {id(e): OD._text_box(e) for e in ents if e["type"] == "text" and e["text"].strip()}
    dims = _dim_texts(out)
    assert dims
    assert segs
    for e in dims:
        q = boxes[id(e)]
        others = [b for k, b in boxes.items() if k != id(e)]
        assert not OD._text_collides(e, q, others, segs, frame, 0.15), e["text"]
        for f in ents:                                     # 延ばした自分の弧も数字に掛からない(R103-3)
            if f is not e and f.get("tag") == e["tag"] and f["type"] == "arc":
                assert not any(OD._seg_hits_poly(a, b, q) for a, b in OD._segments(f)), e["text"]


@pytest.mark.parametrize("R,H,WD", [(14, 90, 200), (18, 110, 200), (18, 110, 250), (20, 100, 200), (22, 130, 200),
                                    (22, 130, 250), (22, 130, 300), (14, 100, 200), (18, 90, 200)])
def test_steep_ring_angles_are_placed(R, H, WD):
    # DIM-1: 仰角 79〜82 度の ring で "no free place" の ValueError になっていた
    out = OD._drawing_declutter(_ring(R, H, WD), tags=("dim:",))
    assert out["meta"]["declutter"]["unplaced"] == []
    _assert_clean(out)


def test_three_lights_are_placed():
    # DIM-2: bar+ring+bar の 3 灯で 'H 25.00'・'45.0°' が置けなかった
    R, H = 25.0, 25.0
    lights = [OS.light_spec("bar", radius_mm=R, height_mm=H, n=12),
              OS.light_spec("ring", radius_mm=R * 1.5, height_mm=H * 1.3, n=12),
              OS.light_spec("bar", radius_mm=R * 2.0, height_mm=H * 1.6, n=12)]
    out = OD._drawing_declutter(_vision(lights, 100.0), tags=("dim:",))
    assert out["meta"]["declutter"]["unplaced"] == []
    _assert_clean(out)


def test_an_extended_arc_stops_before_its_number():
    # 延ばした弧が数字に掛かる候補は、捨てずに弧を数字の手前で止める
    out = OD._drawing_declutter(_ring(20, 100, 200), tags=("dim:",))
    for e in _dim_texts(out):
        q = OD._text_box(e)
        for f in out["entities"]:
            if f is not e and f.get("tag") == e["tag"] and f["type"] == "arc":
                assert not any(OD._seg_hits_poly(a, b, q) for a, b in OD._segments(f))


def test_a_value_between_other_arrows_is_not_placed_silently():
    # DIM-3: ring R40 H15 WD150 の '20.6°' が、引き出し線なしで別の寸法線の矢印の間に置かれた
    out = OD._drawing_declutter(_ring(40, 15, 150), tags=("dim:",))
    e = next(x for x in _dim_texts(out) if x["text"] == "20.6°")
    arc = next(f for f in out["entities"] if f.get("tag") == e["tag"] and f["type"] == "arc")
    others = [(a, b) for f in out["entities"] if f["type"] == "line" and str(f.get("tag", "")).startswith("dim:")
              and f.get("tag") != e["tag"] for a, b in OD._segments(f)]
    linked = any(m["tag"] == e["tag"] and m["leader"] for m in out["meta"]["declutter"]["moved"])
    assert linked or not OD._nearer_other_dim(OD._text_box(e), arc, [], others)


def test_the_last_resort_is_listed(monkeypatch):
    # DIM-3: 最後の手段(引き出し線を引けない置き場)を使った数字は meta に挙げる
    d = _vision([OS.light_spec("bar", radius_mm=10, height_mm=40, n=12)], 500.0)
    fr = d["frame"]
    monkeypatch.setattr(OD, "_arc_link", lambda q, arc: [[fr[0], fr[1]], [fr[2], fr[3]]])
    out = OD._drawing_declutter(d, tags=("dim:",))
    lr = out["meta"]["declutter"].get("last_resort", [])
    assert lr
    assert all(set(x) == {"tag", "text"} for x in lr)
    with_leader = {m["tag"] for m in out["meta"]["declutter"]["moved"] if m["leader"]}
    for x in lr:
        assert x["tag"] not in with_leader


def _thin3():
    import raytrace3d as R3
    names = ["Lens1", "Lens2", "Mirror3", "Lens4", "Lens5", "Mirror6"]
    surf = []
    for i in range(3):
        surf.append({"R": 220.0, "t": 3.0, "n": "BK7", "ap": 20.0, "label": names[2 * i]})
        surf.append({"R": -220.0, "t": 10.0 if i < 2 else None, "n": 1.0, "label": names[2 * i + 1]})
    return R3.noncoaxial_system(surf, field=(0.0, 0.0))


def _in_bundle(d):
    ents = d["entities"]
    b = OD._ray_bundles(ents)
    return sum(1 for e in ents if e["type"] == "text" and str(e.get("tag", "")).startswith("label:")
               and OD._in_bundle(OD._text_box(e), b))


@pytest.mark.parametrize("rot,most", [(270, 1), (90, 2)])
def test_one_unplaced_name_does_not_send_the_whole_drawing_back(rot, most):
    # FOLDED-1: 置き直しで名前が 1 つ置けないと、図全体が置き直さない配置に戻り、束の中の名前が 3 つになった
    d = OD.noncoaxial_drawing(_thin3(), rotate_deg=rot)
    assert _in_bundle(d) <= most
    assert d["meta"]["declutter"]["unplaced"] == []
