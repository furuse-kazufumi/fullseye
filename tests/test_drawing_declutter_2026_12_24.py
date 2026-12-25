"""_drawing_declutter の名前の置き方(第102回のレビューの指摘 R102_FOLDED)。"""
import optdraw as OD


def _drawing(entities, frame=(0.0, 0.0, 60.0, 60.0)):
    return {"kind": "optdraw", "entities": entities, "frame": list(frame), "scale": 1.0}


def _text(at, s, tag):
    return {"type": "text", "at": list(at), "text": s, "height": 3.5, "align": "left", "angle": 0.0,
            "tag": tag, "layer": "TEXT"}


def _line(a, b, tag):
    return {"type": "line", "layer": "PART", "points": [list(a), list(b)], "tag": tag}


def _cluster():
    # 固まった 5 つの名前と線 4 本。引き出し線どうしが交わらない置き場が足りない
    return _drawing([
        _line((28.707753905175856, 8.654175874660481), (46.55128437554167, 67.76573416104159), "l0"),
        _line((57.544048576955106, 52.89371332024771), (43.91485864339003, 65.10963580405827), "l1"),
        _line((78.99574921844948, 45.5600435218536), (7.57223267667273, 28.53005922965196), "l2"),
        _line((63.883121240297776, 58.256670878085366), (60.93701946733881, 13.677818306899745), "l3"),
        _text((42.93451894716266, 20.087423445690927), "Lens 0", "label:L0"),
        _text((41.97441265057198, 23.26141481136215), "BS:1", "label:L1"),
        _text((46.283376120752834, 19.688662008726507), "L2", "label:L2"),
        _text((42.83752259344765, 18.24639901452297), "L3", "label:L3"),
        _text((45.73778945232875, 23.161401244586994), "Lens 4", "label:L4"),
    ], frame=(0.0, 0.0, 80.0, 80.0))


def test_crossing_leaders_are_the_last_resort_not_a_reason_to_fail():
    # R102_FOLDED-1: 引き出し線の交差を避けるために、前は置けた名前で no free place を出さない
    out = OD._drawing_declutter(_cluster())
    assert out["meta"]["declutter"]["unplaced"] == []
    labels = [e for e in out["entities"] if e["type"] == "text"]
    boxes = [OD._text_box(e) for e in labels]
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            assert OD._sat_depth(boxes[i], boxes[j]) == 0.0, (labels[i]["text"], labels[j]["text"])


def test_leaders_still_avoid_each_other_when_they_can():
    out = OD._drawing_declutter(_cluster())
    lead = [e["points"] for e in out["entities"] if str(e.get("tag", "")).startswith("leader:")]
    n = sum(1 for i in range(len(lead)) for j in range(i + 1, len(lead))
            if OD._segs_cross(lead[i][0], lead[i][1], lead[j][0], lead[j][1]))
    assert n <= 1


def _epi(tilt, thick, t=30.0):
    import raytrace3d as R3
    return R3.noncoaxial_system([{"type": "plate", "thickness": thick, "n": "BK7", "tilt": (tilt, 0.0), "ap": 30.0,
                                  "beamsplitter": 0.5, "branch": "transmit", "t": t, "label": "BS"},
                                 {"R": 61.47, "t": 6.0, "n": "BK7", "ap": 12.5, "label": "L1"},
                                 {"R": -44.64, "t": 2.5, "n": "SF2", "label": "L2"},
                                 {"R": -129.94, "t": None, "n": 1.0}],
                                stop="L1", object_mm=150.0, field=(0.0, 0.0))


def test_surface_leaders_go_around_the_rays_when_a_farther_place_is_free():
    # R102_FOLDED-2: 板の名前の引き出し線が板に沿って全部の光線を横切っていた(傾き -20°、厚み 8)
    for rot in (0, 90, 270):
        d = OD.noncoaxial_drawing(_epi(-20.0, 8.0), rotate_deg=rot)
        ents = d["entities"]
        rays = [s for e in ents if str(e.get("layer", "")).startswith("RAY") for s in OD._segments(e)]
        assert rays
        for e in ents:
            if str(e.get("tag", "")).startswith("leader:"):
                a, b = e["points"][0], e["points"][-1]
                assert not any(OD._segs_cross(a, b, c, f) for c, f in rays), (rot, e["tag"])


def test_the_segment_prefilter_keeps_every_segment_that_can_touch_the_box():
    # R102_FOLDED-6: 当たり判定の前ふるいは結果を変えない(外接矩形が離れた線だけを外す)
    import numpy as np
    rng = np.random.default_rng(20261224)
    for _ in range(200):
        segs = [(list(rng.uniform(0, 50, 2)), list(rng.uniform(0, 50, 2))) for _ in range(40)]
        e = _text(list(rng.uniform(5, 40, 2)), "Lens 3", "label:x")
        e["angle"] = float(rng.uniform(0, 360))
        box = OD._text_box(e, -0.15 * 3.5)
        full = [s for s in segs if OD._seg_hits_poly(s[0], s[1], box)]
        near = [s for s in OD._segs_near(segs, box) if OD._seg_hits_poly(s[0], s[1], box)]
        assert full == near


def test_surface_names_that_fall_back_stay_out_of_the_ray_bundle():
    # R102_FOLDED-3: 置き直せなかった面の名前が、普通のずらし方で光線の束の中に置かれていた。引き出し線も
    # 面の途中(元の文字の中心)から出ていた
    for args in ((-15.0, 2.0, 45.0), (-14.0, 2.5, 44.0), (10.0, 5.0, 45.0)):
        d = OD.noncoaxial_drawing(_epi(*args), rotate_deg=270)
        bundles = OD._ray_bundles(d["entities"])
        for e in d["entities"]:
            if e["type"] == "text" and str(e.get("tag", "")).startswith("label:"):
                assert not OD._in_bundle(OD._text_box(e), bundles), (args, e["text"])


def _vision(kind, R, H, WD):
    import optscene as OS
    sensor = OS.sensor_spec(pixel_um=3.45, resolution=(1024, 768))
    lens = OS.lens_spec(focal_mm=25.0, f_number=4.0, working_distance_mm=WD)
    return OD.vision_setup_drawing(OS.vision_layout(sensor, lens, [OS.light_spec(kind, radius_mm=R, height_mm=H, n=12)]))


def test_blocked_angle_values_are_still_placed_when_no_link_is_clear():
    # R103-1: 弧から数字への線がほかの文字を横切る時も、置けた数字を断らない(線を引かずに最後の手段で置く)
    for args in (("bar", 10, 40, 500), ("ring", 10, 20, 500), ("ring", 10, 100, 500), ("bar", 75, 60, 150)):
        out = OD._drawing_declutter(_vision(*args), tags=("dim:",))
        assert out["meta"]["declutter"]["unplaced"] == [], args


def test_an_angle_value_does_not_sit_on_its_own_extended_arc():
    # R103-3: 弧を延ばした位置で、数字が延ばした自分の弧に重なっていた
    for args in (("ring", 10, 90, 480), ("ring", 15, 120, 400), ("ring", 15, 120, 250)):
        out = OD._drawing_declutter(_vision(*args), tags=("dim:",))
        for e in out["entities"]:
            if e["type"] != "text" or not str(e.get("tag", "")).startswith("dim:"):
                continue
            q = OD._text_box(e)
            for f in out["entities"]:
                if f is not e and f.get("tag") == e["tag"] and f["type"] == "arc":
                    assert not any(OD._seg_hits_poly(a, b, q) for a, b in OD._segments(f)), (args, e["text"])


def test_an_angle_value_nearer_another_dimension_line_gets_a_link():
    # R103-6: 弧を延ばして届く位置で、角度の数字がほかの寸法線(半径)のすぐ上にあり、その値に読めた
    out = OD._drawing_declutter(_vision("ring", 50, 15, 150), tags=("dim:",))
    ents = out["entities"]
    links = {str(x.get("tag", ""))[len("leader:"):] for x in ents if str(x.get("tag", "")).startswith("leader:")}
    for e in ents:
        if e["type"] != "text" or not str(e.get("tag", "")).startswith("dim:"):
            continue
        arcs = [f for f in ents if f.get("tag") == e["tag"] and f["type"] == "arc"]
        if not arcs or e["tag"] in links:
            continue
        other = [(a, b) for f in ents if f["type"] == "line" and str(f.get("tag", "")).startswith("dim:")
                 and f["tag"] != e["tag"] for a, b in OD._segments(f)]
        m = OD._text_box(e).mean(axis=0)
        own = min(OD._point_seg_dist(m, a, b) for f in arcs for a, b in OD._segments(f))
        assert not other or min(OD._point_seg_dist(m, a, b) for a, b in other) >= own, e["text"]
