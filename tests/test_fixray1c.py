import math

import numpy as np
import pytest

import lensfile as LF
import lensmerit as LM
import lenstol as LT
import linescan as LS
import raytrace as RT


GLASS = 1.5168


def _paraxial_ray(n_obj, n_img, r1, thickness, r2, y, nu):
    # 高さと換算傾角の屈折・並進。 / Refraction and translation in height and reduced slope.
    nu -= y * (GLASS - n_obj) / r1
    y += thickness * nu / GLASS
    nu -= y * (n_img - GLASS) / r2
    return y, nu


def _refract_sphere(point, direction, vertex, radius, n_before, n_after):
    # 頂点に近い球面交点でスネルの法則を適用。 / Apply Snell's law at the sphere hit nearest the vertex plane.
    center = np.array([0.0, vertex + radius])
    delta = point - center
    b = direction @ delta
    root = math.sqrt(b * b - (delta @ delta - radius * radius))
    hit = min((point + t * direction for t in (-b - root, -b + root)), key=lambda p: abs(p[1] - vertex))
    normal = (hit - center) / radius
    if normal @ direction > 0.0:
        normal = -normal
    eta = n_before / n_after
    ci = -(normal @ direction)
    transmitted = eta * direction + (eta * ci - math.sqrt(1.0 - eta**2 * (1.0 - ci**2))) * normal
    return hit, transmitted / np.linalg.norm(transmitted)


@pytest.fixture(params=[
    (10.0, 60.0, 4.0, -200.0, 1.0, 1.0, 0.2),
    (10.0, 60.0, 4.0, -200.0, 1.33, 1.33, 0.2),
    (10.0, 60.0, 4.0, -200.0, 1.0, 1.33, 0.2),
    (10.0, 60.0, 4.0, -200.0, 1.33, 1.0, 0.2),
    (10.0, 60.0, 4.0, -200.0, 1.33, 1.5, 0.2),
    (7.0, 45.0, 5.0, -120.0, 1.0, 1.0, 6.0),
    (7.0, 45.0, 5.0, -120.0, 1.0, 1.45, 6.0),
    (7.0, 45.0, 5.0, -120.0, 1.2, 1.0, 6.0),
], ids=["air", "equal-immersed", "immersed-image", "immersed-object", "unequal-immersed",
        "wide-air", "wide-immersed-image", "wide-immersed-object"])
def distortion_case(request):
    # 2 枚の処方を独立に追跡。 / Trace both reviewers' prescriptions independently.
    gap, r1, thickness, r2, n_obj, n_img, max_field = request.param
    system = RT.lens_system([(math.inf, gap, n_obj, 0, 3.0), (r1, thickness, (GLASS, 64.17)),
                             (r2, None, n_img)], stop=0, index_object=n_obj, field=max_field)
    fields = [0.0, max_field / 2.0, max_field]
    y, nu = _paraxial_ray(n_obj, n_img, r1, thickness, r2, 1.0, 0.0)
    image_z = gap + thickness - y * n_img / nu
    distortion = [0.0]
    for field in fields[1:]:
        theta = math.radians(field)
        direction = np.array([math.sin(theta), math.cos(theta)])
        p, d = _refract_sphere(np.zeros(2), direction, gap, r1, n_obj, GLASS)
        p, d = _refract_sphere(p, d, gap + thickness, r2, GLASS, n_img)
        actual = p[0] + (image_z - p[1]) * d[0] / d[1]
        ideal = n_obj / -nu * math.tan(theta)
        distortion.append(100.0 * (actual - ideal) / ideal)
    return system, fields, distortion


def test_dimx_uses_object_space_angular_scale(distortion_case):
    system, fields, expected = distortion_case
    result = LM.merit_evaluate(system, [{"op": "DIMX", "target": 0.0}], fields=fields)
    assert result["table"][0]["value"] == pytest.approx(max(map(abs, expected)), abs=1e-9)


def test_tolerance_distortion_uses_object_space_angular_scale(distortion_case):
    system, fields, expected = distortion_case
    criteria = LT.tolerance_criteria(distortion=True, fields=fields)
    nominal = LT.tolerance_sensitivity(system, [], criteria)["nominal"]
    assert nominal["distortion"] == pytest.approx(sum(expected) / len(expected), abs=1e-9)


def test_finite_object_distortion_uses_magnification():
    system = RT.lens_system([{"f": 50.0, "ap": 5.0}], object_mm=200.0)
    fields = [-8.0, 0.0, 5.0]
    merit = LM.merit_evaluate(system, [{"op": "DIMX", "target": 0.0}], fields=fields)
    criteria = LT.tolerance_criteria(distortion=True, fields=fields)
    assert merit["table"][0]["value"] == pytest.approx(0.0, abs=1e-9)
    assert LT.tolerance_sensitivity(system, [], criteria)["nominal"]["distortion"] == pytest.approx(0.0, abs=1e-9)


@pytest.mark.parametrize("distance", [200.0, 400.0], ids=["pupil-behind", "pupil-ahead"])
def test_linescan_thin_lens_flux_window(distance):
    system = RT.lens_system([{"f": 50.0, "t": 60.0}, (math.inf, None, 1.0, 0, 0.5)],
                            stop=1, object_mm=distance, field=1.0)
    object_heights = np.array([0.0, -2.0, -5.0, -8.0])
    image_heights = object_heights * (-50.0 / (distance - 50.0))
    profile = LS.lens_field_profile(system, image_heights, frequencies_lp_mm=(10.0,), grid=128)
    # 査読者の広い 900×900 方向余弦格子で独立に数えた光束。 / Independent wide-grid flux counts from the review.
    flux = [1.0, 0.9995, 0.9957, 0.9878]
    np.testing.assert_array_equal(profile["covered"], [True] * len(image_heights))
    np.testing.assert_allclose(profile["chief_image_mm"], image_heights, atol=1e-10)
    np.testing.assert_allclose(profile["flux_ratio"], flux, atol=0.004, rtol=0.0)
    np.testing.assert_allclose(profile["relative_illumination"], flux, atol=0.004, rtol=0.0)


def test_linescan_refracting_lens_flux_with_pupil_behind_object():
    system = RT.lens_system([(60.0, 4.0, (GLASS, 64.17), 0, 14.0), (-200.0, 100.0, 1.0),
                             (math.inf, None, 1.0, 0, 0.5)], stop=2, object_mm=300.0, field=1.0)
    y, nu = _paraxial_ray(1.0, 1.0, 60.0, 4.0, -200.0, 1.0, 1.0 / 300.0)
    parallel_y, parallel_nu = _paraxial_ray(1.0, 1.0, 60.0, 4.0, -200.0, 1.0, 0.0)
    mag = parallel_y - parallel_nu * y / nu
    profile = LS.lens_field_profile(system, -mag * np.array([0.0, 3.0, 6.0, 8.0]),
                                    frequencies_lp_mm=(10.0,), grid=128)
    # 実レンズも広い独立格子の光束と比較。 / Compare with the review's wide-grid count for the refracting lens.
    np.testing.assert_array_equal(profile["covered"], [True, True, True, True])
    np.testing.assert_allclose(profile["flux_ratio"], [1.0, 1.0849, 1.4306, 0.2534], atol=0.02, rtol=0.0)


def _zmx(n_obj, n_img, image_distance, field_type, distance):
    object_glass = f"  GLAS ___BLANK 1 0 {n_obj} 55\n" if n_obj != 1.0 else ""
    image_glass = f"  GLAS ___BLANK 1 0 {n_img} 55\n" if n_img != 1.0 else ""
    return f"""VERS 0
MODE SEQ
UNIT MM
ENPD 6
FTYP {field_type} 0 3 1 0 0 0
XFLN 0 0 0
YFLN 0 0.5 2.0
FWGN 1 1 1
WAVM 1 0.58756 1
PWAV 1
SURF 0
  TYPE STANDARD
  CURV 0
  DISZ {distance}
{object_glass}SURF 1
  STOP
  TYPE STANDARD
  CURV {1.0 / 60.0}
  DISZ 4
  GLAS ___BLANK 1 0 {GLASS} 64.17
  DIAM 5
SURF 2
  TYPE STANDARD
  CURV {-1.0 / 200.0}
  DISZ {image_distance}
{image_glass}  DIAM 5
SURF 3
  TYPE STANDARD
  CURV 0
  DISZ 0
"""


@pytest.mark.parametrize("field_type", [2, 3], ids=["paraxial", "real-approximation"])
@pytest.mark.parametrize("n_obj,n_img,object_distance", [
    (1.0, 1.0, math.inf), (1.33, 1.33, math.inf), (1.0, 1.33, math.inf),
    (1.33, 1.5, math.inf), (1.0, 1.33, 400.0),
], ids=["air", "equal-immersed", "immersed-image", "unequal-immersed", "finite-object"])
def test_zmx_image_height_fields_use_the_conjugate_scale(field_type, n_obj, n_img, object_distance):
    y, nu = _paraxial_ray(n_obj, n_img, 60.0, 4.0, -200.0, 1.0, n_obj / object_distance)
    image_distance = -y * n_img / nu
    distance = "INFINITY" if math.isinf(object_distance) else object_distance
    text = _zmx(n_obj, n_img, image_distance, field_type, distance)
    if field_type == 3:
        with pytest.raises(ValueError, match="allow_partial=True"):
            LF.lens_file_read(text)
    result = LF.lens_file_read(text, allow_partial=field_type == 3)
    assert result["approximate"] is (field_type == 3)
    for i, height in enumerate((0.0, 0.5, 2.0)):
        system = LF.lens_file_system(result, field_index=i)
        if math.isinf(object_distance):
            theta = math.atan(height * -nu / n_obj)
            assert system["field"] == pytest.approx(math.degrees(theta), abs=1e-12)
            # 絞りは第１頂点。実光線はスネルの法則で比較。 / The stop is at the first vertex. Compare with exact Snell tracing.
            sin_glass = n_obj / GLASS * math.sin(theta)
            direction = np.array([sin_glass, math.sqrt(1.0 - sin_glass**2)])
            p, d = _refract_sphere(np.zeros(2), direction, 4.0, -200.0, GLASS, n_img)
            actual = p[0] + (4.0 + image_distance - p[1]) * d[0] / d[1]
            assert RT.chief_ray(system)["image_y"] == pytest.approx(actual, abs=1e-10)
        else:
            parallel_y, parallel_nu = _paraxial_ray(n_obj, n_img, 60.0, 4.0, -200.0, 1.0, 0.0)
            magnification = parallel_y + image_distance * parallel_nu / n_img
            assert system["field"] == pytest.approx(height / abs(magnification), abs=1e-12)
