"""Release-candidate lens-file regressions / リリース候補版のレンズファイル回帰テスト。"""

from pathlib import Path
from time import perf_counter

import pytest

import lensconfig as LC
import lensfile as L
import raytrace as RT
from clockkit import limit


SINGLET = """VERS 0
MODE SEQ
NAME t
UNIT MM X W X CM MR CPMM
ENPD 10
FTYP 0 0 1 1 0 0 0
XFLN 0
YFLN 0
WAVM 1 0.58756 1
PWAV 1
SURF 0
  TYPE STANDARD
  CURV 0
  DISZ INFINITY
SURF 1
  STOP
  TYPE STANDARD
  CURV 0.02
  DISZ 5
  GLAS ___BLANK 1 0 1.5 0
SURF 2
  TYPE STANDARD
  CURV -0.02
  DISZ 40
SURF 3
  TYPE STANDARD
  CURV 0
  DISZ 0
"""


@pytest.mark.parametrize("record", ["CURV 1e154", "CURV 1e155", "CURV 1e200", "CURV 1e308",
                                    "CLAP 0 1e200 0", "PARM 1e308 0"])
def test_lens_file_out_of_domain_geometry_reports_the_source_line(record):
    if record.startswith("PARM"):
        original = (Path(__file__).parent / "data/lensfile/asphere_singlet.zmx").read_text(encoding="utf-8")
        source = original.replace("PARM 1 0", record)
    elif record.startswith("CLAP"):
        original = SINGLET.replace("DISZ 40", "DISZ 40\n  CLAP 0 10 0")
        source = original.replace("CLAP 0 10 0", record)
    else:
        original = SINGLET
        source = original.replace("CURV 0.02", record)
    line = next(i for i, entry in enumerate(source.splitlines(), 1) if entry.strip() == record)
    with pytest.raises(ValueError, match=rf"\bline {line}\b") as error:
        L.lens_file_read(source)
    report = L.lens_file_report(source)
    assert (report["importable"], report["needs_allow_partial"], report["error"]) == (False, False, str(error.value))
    assert L.lens_file_report(original)["importable"]
    parsed = L.lens_file_read(original)
    if record.startswith("PARM"):
        first_terms = [surface["parm"][1] for surface in parsed["surfaces"] if 1 in surface["parm"]]
        assert first_terms and 0.0 in first_terms
    elif record.startswith("CLAP"):
        assert parsed["system"]["surfaces"][1]["ap"] == 10.0
    else:
        assert parsed["system"]["surfaces"][0]["R"] == 50.0


def _vignetted_singlet(y, vdy, van=None):
    text = SINGLET.replace("ENPD 10", "ENPD 16").replace("FTYP 0 0 1 1", "FTYP 0 0 2 1")
    text = text.replace("XFLN 0", "XFLN 0 0").replace("YFLN 0", f"YFLN 0 {y}\nVCXN 0 0.1\nVCYN 0 0.3")
    if vdy is not None:
        text += f"VDYN 0 {vdy}\n"
    if van is not None:
        text += f"VANN 0 {van}\n"
    return text


@pytest.mark.parametrize("van", [None, 23])
def test_lf1_negative_y_vignetting_matches_mirror(van):
    text = _vignetted_singlet(-10, 0.3, van)
    mirrored = _vignetted_singlet(10, -0.3, -van if van is not None else None)
    if van is None:
        text, mirrored = (s.replace("VCXN 0 0.1\n", "") for s in (text, mirrored))
    p, q = map(L.lens_file_read, (text, mirrored))
    a, b = (RT.spot_stats(L.lens_file_system(r, 1), rings=8) for r in (p, q))
    assert a["rms_radius"] == pytest.approx(b["rms_radius"], abs=1e-12)
    assert abs(a["centroid_y"]) == pytest.approx(abs(b["centroid_y"]), abs=1e-12)
    if van is None:
        assert a["rms_radius"] == pytest.approx(0.583996, abs=5e-7)
        assert abs(a["centroid_y"]) == pytest.approx(7.253669, abs=5e-7)
    assert p["system"]["vignetting"] == q["system"]["vignetting"]
    assert p["fields"][1]["vdy"] == 0.3
    assert not p["approximate"] and p["report"]["unsupported"] == []
    plain = L.lens_file_write(p)["text"]
    edited = L.lens_file_write(p, system=p["system"])["text"]
    assert plain == edited
    assert L.lens_file_read(plain)["system"]["vignetting"] == p["system"]["vignetting"]


@pytest.mark.parametrize(("y", "vdy", "van"), [(10, 0.3, 23), (-10, None, None)])
def test_lf1_unaffected_meridional_fields(y, vdy, van):
    p = L.lens_file_read(_vignetted_singlet(y, vdy, van))
    assert p["fields"][1]["y"] == y
    assert p["system"]["vignetting"][1] == {
        "field": 10.0, "vdx": 0.0, "vdy": vdy or 0.0, "vcx": 0.1, "vcy": 0.3, "van": van or 0.0,
    }


def test_lf1_opposite_vdy_fields_share_a_radial_record():
    text = (_vignetted_singlet(-10, 0.3)
            .replace("YFLN 0 -10", "YFLN 10 -10").replace("VDYN 0 0.3", "VDYN -0.3 0.3")
            .replace("VCXN 0 0.1", "VCXN 0.1 0.1").replace("VCYN 0 0.3", "VCYN 0.3 0.3"))
    p = L.lens_file_read(text)
    assert [f["field"] for f in p["fields"]] == [10, 10]
    assert len(p["system"]["vignetting"]) == 1
    assert p["system"]["vignetting"][0]["vdy"] == -0.3


def test_lf1_off_meridian_vignetting_still_requires_allow_partial():
    text = _vignetted_singlet(-10, 0.3).replace("XFLN 0 0", "XFLN 0 5")
    with pytest.raises(ValueError, match="off-meridian"):
        L.lens_file_read(text)
    p = L.lens_file_read(text, allow_partial=True)
    assert p["approximate"] and p["report"]["unsupported"][0]["approximable"]


def _floating_singlet():
    return SINGLET.replace("ENPD 10", "FLOA").replace("  CURV 0.02", "  CURV 0.02\n  DIAM 4 0 0 0 1")


@pytest.mark.parametrize(("stop", "radius"), [(0, 8.0), (1, 3.0)])
def test_lf2_edited_floating_stop_round_trips(stop, radius):
    p = L.lens_file_read(_floating_singlet())
    s = p["system"]
    surfaces = [dict(surf, ap=radius if i == stop else None) for i, surf in enumerate(s["surfaces"])]
    edited = RT.lens_system(surfaces, stop=stop, object_mm=s["object_mm"], wavelength_um=s["wavelength_um"])
    w = L.lens_file_write(p, system=edited)
    q = L.lens_file_read(w["text"])
    assert q["aperture"]["type"] == "FLOA" and w["dropped_solves"] == []
    assert q["system"]["stop"] == stop
    assert q["system"]["surfaces"][stop]["ap"] == radius


@pytest.mark.parametrize("aperture", ["FLOA", "ENPD", "FNUM"])
def test_lf2_unedited_apertures_keep_writer_behavior(aperture):
    text = {"FLOA": _floating_singlet(), "ENPD": SINGLET, "FNUM": SINGLET.replace("ENPD 10", "FNUM 5 0")}[aperture]
    p = L.lens_file_read(text)
    plain = L.lens_file_write(p)["text"]
    explicit = L.lens_file_write(p, system=p["system"])["text"]
    if aperture == "FNUM":
        # 明示系の既存契約どおり ENPD に変換する。 / The explicit-system contract converts FNUM to ENPD.
        epd = 2 * RT.paraxial_trace(p["system"])["ep_radius"]
        assert explicit == plain.replace("FNUM 5 0\n", f"ENPD {epd!r}\n", 1)
    else:
        assert explicit == plain
    for output in (plain, explicit):
        q = L.lens_file_read(output)
        assert q["system"]["surfaces"][0]["ap"] == pytest.approx(p["system"]["surfaces"][0]["ap"])


@pytest.mark.parametrize("name", ["MODEL_A.zmx", "SURFACE1.zmx", "VERSION2.zmx"])
@pytest.mark.parametrize("load", [L.lens_file_read, L.lens_file_report])
def test_lf3_keyword_prefix_paths(tmp_path, monkeypatch, name, load):
    (tmp_path / name).write_bytes(SINGLET.encode("ascii"))
    monkeypatch.chdir(tmp_path)
    result = load(name)
    assert result["source"] == name
    if load is L.lens_file_report:
        assert result["importable"] and result["error"] is None
    else:
        p1, p2 = (1.5 - 1.0) / 50.0, (1.0 - 1.5) / -50.0
        efl = 1.0 / (p1 + p2 - (5.0 / 1.5) * p1 * p2)
        assert RT.paraxial_trace(result["system"])["efl"] == pytest.approx(efl)


@pytest.mark.parametrize("prefix", ["VERS 0", "MODE SEQ", "SURF 0"])
def test_lf3_prescription_strings_keep_working(prefix):
    lines = SINGLET.splitlines()
    lines.remove(prefix)
    for separator in ("\n", "\r"):
        text = separator.join([prefix, *lines])
        result = L.lens_file_read(text)
        assert result["source"] == "<text>"
        assert result["surfaces"] == L.lens_file_read(SINGLET)["surfaces"]
        assert L.lens_file_report(text)["importable"]


def test_lf3_bytes_and_non_prescription_strings():
    result = L.lens_file_read(SINGLET.encode("utf-16"))
    assert result["source"] == "<bytes>" and result["encoding"] == "utf-16"
    assert result["surfaces"] == L.lens_file_read(SINGLET)["surfaces"]
    with pytest.raises(ValueError, match="neither an existing .zmx file nor prescription text"):
        L.lens_file_read("not_a_prescription.zmx")


def _finite_infrared_singlet():
    return RT.lens_system([{"R": 80.0, "t": 4.0, "n": 1.45, "ap": 6.0},
                           {"R": -80.0, "t": None, "n": 1.0}],
                          stop=0, object_mm=300.0, wavelength_um=1.55, field=2.0)


def test_lf4_bare_coaxial_writer_uses_its_own_header():
    text = L.lens_file_write(system=_finite_infrared_singlet())["text"]
    p = L.lens_file_read(text)
    assert [w["um"] for w in p["wavelengths"]] == [1.55]
    assert p["primary"] == 0 and p["field_type"] == "object_height"
    assert [(f["x"], f["y"]) for f in p["fields"]] == [(0.0, 2.0)]
    assert p["system"]["object_mm"] == 300.0
    assert not any(line.startswith(("NAME ", "NOTE ")) for line in text.splitlines())


def test_lf4_default_and_explicit_prescription_headers():
    p = L.lens_file_read()
    default = L.lens_file_write()["text"]
    assert default == L.lens_file_write(p)["text"]
    edited = L.lens_file_write(p, system=_finite_infrared_singlet())["text"]
    keys = ("NAME ", "NOTE ", "FTYP ", "XFLN ", "YFLN ", "FWGN ", "WAVM ", "PWAV ")
    assert [line for line in edited.splitlines() if line.startswith(keys)] == [
        line for line in default.splitlines() if line.startswith(keys)
    ]


@pytest.mark.parametrize("load", [L.lens_file_read, L.lens_file_report])
@pytest.mark.parametrize(("original", "replacement", "keyword"), [
    ("CURV -0.02", "CURV -0.02 4", "CURV"),
    ("NAME t", 'NAME t\nNOTE 0 FULLSEYE-SOLVE {"surface":1e400,"rule":{}}', "FULLSEYE-SOLVE"),
    ("NAME t", 'NAME t\nNOTE 0 FULLSEYE-SOLVE {"surface":0,"rule":'
     + "[" * 200000 + "]" * 200000 + "}", "FULLSEYE-SOLVE"),
    ("NAME t", 'NAME t\nNOTE 0 FULLSEYE-SOLVE {"surface":0,"rule":{"kind":["a"]}}', "FULLSEYE-SOLVE"),
    ("ENPD 10", "ENPD 1e300", "ENPD"),
], ids=["missing-pickup-source", "overflowing-solve-surface", "deep-solve-note", "non-string-rule-kind", "huge-enpd"])
def test_lf5_malformed_files_fail_with_keyword(original, replacement, keyword, load):
    text = SINGLET.replace(original, replacement)
    if load is L.lens_file_read:
        with pytest.raises(ValueError, match=keyword):
            load(text)
    else:
        report = load(text)
        assert not report["importable"] and not report["needs_allow_partial"]
        assert keyword in report["error"]


@pytest.mark.parametrize("load", [L.lens_file_read, L.lens_file_report])
def test_lf5_excessive_configuration_count_is_refused(load):
    text = SINGLET + "MNUM 1001 1\n"
    started = perf_counter()
    if load is L.lens_file_read:
        with pytest.raises(ValueError, match="MNUM"):
            load(text)
    else:
        report = load(text)
        assert not report["importable"] and not report["needs_allow_partial"]
        assert "MNUM" in report["error"]
    assert perf_counter() - started < limit(1.0)


def test_lf5_normal_enpd_and_curvature_pickup():
    p = L.lens_file_read(SINGLET.replace("CURV -0.02", "CURV -0.02 4 1 -1 0"))
    assert p["aperture"]["value"] == 10.0
    assert p["system"]["surfaces"][p["system"]["stop"]]["ap"] == 5.0
    s = p["system"]["surfaces"][1]
    assert s["R"] == -50.0 and s["solve"]["kind"] == "pickup" and s["solve"]["source"] == 0


@pytest.mark.parametrize("count", [2, 20])
def test_lf5_multi_configuration_files_with_rows(count):
    text = SINGLET + f"MNUM {count} 2\n" + "".join(f"THIC 1 {k} {4 + k}\n" for k in range(1, count + 1))
    p = L.lens_file_read(text)
    assert p["n_configurations"] == count and p["active_configuration"] == 1
    assert p["system"]["surfaces"][0]["t"] == 6.0
    assert [s["surfaces"][0]["t"] for s in LC.lens_configurations(p["system"])] == list(range(5, 5 + count))
