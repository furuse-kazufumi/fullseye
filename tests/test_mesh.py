"""Ground-truth tests for 3-D mesh / point-cloud import (mesh.py).

One known object — the unit cube (8 vertices, 12 triangles) — is hand-written as
a literal fixture in every supported format and read back. The comparison is on
*geometry*: the set of triangles as coordinate triples, so a reader is free to
order vertices differently or wind a face the other way and still be correct.
"""
import numpy as np
import pytest

import mesh

# --------------------------------------------------------------------------- #
# The reference object: the unit cube [0,1]^3 as 8 vertices + 12 triangles.    #
# --------------------------------------------------------------------------- #
CUBE_V = np.array([
    [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.0], [0.0, 1.0, 0.0],
    [0.0, 0.0, 1.0], [1.0, 0.0, 1.0], [1.0, 1.0, 1.0], [0.0, 1.0, 1.0],
])
CUBE_F = np.array([
    [0, 2, 1], [0, 3, 2],        # z = 0
    [4, 5, 6], [4, 6, 7],        # z = 1
    [0, 1, 5], [0, 5, 4],        # y = 0
    [1, 2, 6], [1, 6, 5],        # x = 1
    [2, 3, 7], [2, 7, 6],        # y = 1
    [3, 0, 4], [3, 4, 7],        # x = 0
])
CUBE_QUADS = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4],
              [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]


def tri_set(V, F):
    """Triangles as an order/winding-independent set of coordinate triples."""
    return {tuple(sorted(tuple(np.round(V[i], 9) + 0.0) for i in f)) for f in F}


REF = tri_set(CUBE_V, CUBE_F)


def assert_is_cube(V, F, nv=8):
    assert V.dtype == np.float64 and V.ndim == 2 and V.shape[1] == 3
    assert F.dtype == np.int64 and F.ndim == 2 and F.shape[1] == 3
    assert F.shape[0] == 12, "expected 12 triangles, got %d" % F.shape[0]
    assert tri_set(V, F) == REF
    used = np.unique(F)
    assert used.size == nv                       # every vertex referenced exactly once


# --------------------------------------------------------------------------- #
# Literal fixtures, one per format.                                           #
# --------------------------------------------------------------------------- #
OBJ_CUBE = """# unit cube, hand written
o cube
v 0 0 0
v 1 0 0
v 1 1 0
v 0 1 0
v 0 0 1
v 1 0 1
v 1 1 1
v 0 1 1
f 1 3 2
f 1 4 3
f 5 6 7
f 5 7 8
f 1 2 6
f 1 6 5
f 2 3 7
f 2 7 6
f 3 4 8
f 3 8 7
f 4 1 5
f 4 5 8
"""

# same cube as 6 quads (+ v/vt/vn index syntax) — exercises fan triangulation
OBJ_CUBE_QUADS = """v 0 0 0
v 1 0 0
v 1 1 0
v 0 1 0
v 0 0 1
v 1 0 1
v 1 1 1
v 0 1 1
vt 0 0
vn 0 0 1
f 1/1/1 4/1/1 3/1/1 2/1/1
f 5/1/1 6/1/1 7/1/1 8/1/1
f 1/1/1 2/1/1 6/1/1 5/1/1
f 2/1/1 3/1/1 7/1/1 6/1/1
f 3/1/1 4/1/1 8/1/1 7/1/1
f 4/1/1 1/1/1 5/1/1 8/1/1
"""

OFF_CUBE = """OFF
# unit cube
8 12 0
0 0 0
1 0 0
1 1 0
0 1 0
0 0 1
1 0 1
1 1 1
0 1 1
3 0 2 1
3 0 3 2
3 4 5 6
3 4 6 7
3 0 1 5
3 0 5 4
3 1 2 6
3 1 6 5
3 2 3 7
3 2 7 6
3 3 0 4
3 3 4 7
"""

PLY_ASCII_CUBE = """ply
format ascii 1.0
comment hand written unit cube
element vertex 8
property float x
property float y
property float z
element face 12
property list uchar int vertex_indices
end_header
0 0 0
1 0 0
1 1 0
0 1 0
0 0 1
1 0 1
1 1 1
0 1 1
3 0 2 1
3 0 3 2
3 4 5 6
3 4 6 7
3 0 1 5
3 0 5 4
3 1 2 6
3 1 6 5
3 2 3 7
3 2 7 6
3 3 0 4
3 3 4 7
"""


def _stl_ascii_cube() -> str:
    out = ["solid cube"]
    for f in CUBE_F:
        out.append("  facet normal 0 0 0")
        out.append("    outer loop")
        for i in f:
            out.append("      vertex %g %g %g" % tuple(CUBE_V[i]))
        out.append("    endloop")
        out.append("  endfacet")
    out.append("endsolid cube")
    return "\n".join(out) + "\n"


def _stl_binary_cube(count=None, ntri=None) -> bytes:
    """Binary STL per the 3D Systems spec: 80-byte header, uint32 count, 50 B/tri.
    *count* overrides the declared count (to forge a truncated file)."""
    tris = CUBE_F if ntri is None else CUBE_F[:ntri]
    dt = np.dtype([("normal", "<f4", (3,)), ("v", "<f4", (3, 3)), ("attr", "<u2")])
    rec = np.zeros(len(tris), dt)
    rec["v"] = CUBE_V[tris].astype("<f4")
    head = b"binary STL unit cube (fullseye test)".ljust(80, b"\0")
    n = len(tris) if count is None else count
    return head + np.array([n], "<u4").tobytes() + rec.tobytes()


def _ply_binary_cube(endian="<", nvert=8) -> bytes:
    fmt = "binary_little_endian" if endian == "<" else "binary_big_endian"
    header = ("ply\nformat %s 1.0\ncomment hand written unit cube\n"
              "element vertex %d\nproperty float x\nproperty float y\nproperty float z\n"
              "element face 12\nproperty list uchar int vertex_indices\n"
              "end_header\n" % (fmt, nvert)).encode("ascii")
    body = CUBE_V.astype(endian + "f4").tobytes()
    fdt = np.dtype([("n", "u1"), ("v", endian + "i4", (3,))])
    fa = np.zeros(12, fdt)
    fa["n"] = 3
    fa["v"] = CUBE_F
    return header + body + fa.tobytes()


def _write(tmp_path, name, content):
    p = tmp_path / name
    if isinstance(content, bytes):
        p.write_bytes(content)
    else:
        p.write_text(content, encoding="ascii")
    return str(p)


# --------------------------------------------------------------------------- #
# read_mesh — one test per format                                             #
# --------------------------------------------------------------------------- #
def test_read_obj_cube(tmp_path):
    V, F = mesh.read_mesh(_write(tmp_path, "cube.obj", OBJ_CUBE))
    assert_is_cube(V, F)


def test_read_obj_quads_are_fan_triangulated(tmp_path):
    V, F = mesh.read_mesh(_write(tmp_path, "quads.obj", OBJ_CUBE_QUADS))
    assert F.shape == (12, 3)                    # 6 quads -> 12 triangles
    assert V.shape == (8, 3)
    np.testing.assert_array_equal(F, CUBE_F[[1, 0, *range(2, len(CUBE_F))]])
    # a fan of a planar quad covers the same surface: total area must match
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(B - A, C - A), axis=1).sum()
    assert abs(area - 6.0) < 1e-9                # unit cube surface area


def test_read_obj_negative_indices(tmp_path):
    """OBJ allows negative face indices, relative to the vertices seen so far."""
    txt = "v 0 0 0\nv 1 0 0\nv 0 1 0\nf -3 -2 -1\nv 0 0 1\nf -4 -3 -1\n"
    V, F = mesh.read_mesh(_write(tmp_path, "rel.obj", txt))
    assert V.shape == (4, 3)
    assert F.tolist() == [[0, 1, 2], [0, 1, 3]]


def test_read_off_cube(tmp_path):
    V, F = mesh.read_mesh(_write(tmp_path, "cube.off", OFF_CUBE))
    assert_is_cube(V, F)


def test_read_stl_ascii_cube(tmp_path):
    V, F = mesh.read_mesh(_write(tmp_path, "cube.stl", _stl_ascii_cube()))
    assert_is_cube(V, F)                         # per-corner soup welded back to 8 vertices


def test_read_stl_binary_cube(tmp_path):
    V, F = mesh.read_mesh(_write(tmp_path, "cube_bin.stl", _stl_binary_cube()))
    assert_is_cube(V, F)


@pytest.mark.parametrize("reverse", [False, True])
def test_concave_polygon_keeps_signed_area_and_winding(tmp_path, reverse):
    rows = ["v 0 0 0", "v 4 0 0", "v 4 1 0", "v 1 1 0", "v 1 4 0", "v 0 4 0"]
    corners = list("123456")
    if reverse:
        corners.reverse()
    vertices, faces = mesh.read_mesh(_write(tmp_path, "concave.obj", "\n".join(rows + ["f " + " ".join(corners)])))
    a, b, c = vertices[faces].transpose(1, 0, 2)
    signed_areas = np.cross(b - a, c - a)[:, 2] / 2
    sign = -1 if reverse else 1
    assert len(faces) == 4
    assert np.all(signed_areas * sign > 0)
    assert signed_areas.sum() == pytest.approx(sign * 7)


@pytest.mark.parametrize(("points", "error"), [
    (["0 0 0", "2 2 0", "0 2 0", "2 0 0"], "self-intersecting"),
    (["0 0 0", "3 2 0.1", "0 2 0", "2 0 0"], "self-intersecting"),
    (["0 0 0", "1 0 0", "2 0 0", "3 0 0"], "zero-area"),
])
def test_invalid_polygon_is_refused(tmp_path, points, error):
    rows = [f"v {point}" for point in points] + ["f 1 2 3 4"]
    with pytest.raises(ValueError, match=error):
        mesh.read_mesh(_write(tmp_path, "invalid.obj", "\n".join(rows)))


def _legacy_fans(polygons):
    return np.array([(p[0], p[i], p[i + 1]) for p in polygons for i in range(1, len(p) - 1)],
                    dtype=np.int64)


def _polygon_obj(vertices, polygons):
    return "".join(f"v {x} {y} {z}\n" for x, y, z in vertices) + "".join(
        "f " + " ".join(str(i + 1) for i in face) + "\n" for face in polygons)


@pytest.mark.parametrize("surface", ["torus", "rounded_torus", "wavy_sheet"])
def test_convex_surface_quads_keep_legacy_faces(tmp_path, surface):
    n, m = 48, 24
    i, j = np.indices((n, m))
    if surface == "wavy_sheet":
        x, y = i * 0.2, j * 0.2
        vertices = np.stack((x, y, np.sin(x) * np.cos(y)), axis=-1).reshape(-1, 3)
        i, j = i[:-1, :-1], j[:-1, :-1]
    else:
        u, v = 2 * np.pi * i / n, 2 * np.pi * j / m
        r = 3 + np.cos(v)
        vertices = np.stack((r * np.cos(u), r * np.sin(u), np.sin(v)), axis=-1).reshape(-1, 3)
        if surface == "rounded_torus":
            vertices = vertices.round(3)
    polygons = np.stack((i * m + j, ((i + 1) % n) * m + j,
                         ((i + 1) % n) * m + (j + 1) % m, i * m + (j + 1) % m),
                        axis=-1).reshape(-1, 4)
    path = _write(tmp_path, "quads.obj", _polygon_obj(vertices, polygons))
    actual_vertices, faces = mesh.read_mesh(path)
    np.testing.assert_array_equal(actual_vertices, vertices)
    assert faces.tobytes() == _legacy_fans(polygons).tobytes()


def test_star_prism_signed_volume_and_area(tmp_path):
    count, height = 10, 2.0
    angles = np.arange(count) * 2 * np.pi / count
    radius = np.where(np.arange(count) % 2, 1., 2.5)
    xy = np.c_[radius * np.cos(angles), radius * np.sin(angles)]
    vertices = np.r_[np.c_[xy, np.zeros(count)], np.c_[xy, np.full(count, height)]]
    sides = [(i, (i + 1) % count, (i + 1) % count + count, i + count) for i in range(count)]
    polygons = [list(reversed(range(count))), list(range(count, 2 * count)), *sides]
    path = _write(tmp_path, "star.obj", _polygon_obj(vertices, polygons))
    vertices, faces = mesh.read_mesh(path)
    a, b, c = vertices[faces].transpose(1, 0, 2)
    cross = np.cross(b - a, c - a)
    cap_area = 0.5 * count * radius[0] * radius[1] * np.sin(angles[1])
    perimeter = count * np.linalg.norm(xy[1] - xy[0])
    assert np.linalg.norm(cross, axis=1).sum() / 2 == pytest.approx(2 * cap_area + height * perimeter)
    assert np.sum(a * cross) / 6 == pytest.approx(height * cap_area)


def _reference_projection(vertices, polygon):
    """Project using the component formula and an orthonormal basis.
    成分ごとの法線計算と正規直交基底で投影する。
    """
    local = vertices - vertices[polygon].mean(axis=0)
    a, b = local[polygon], np.roll(local[polygon], -1, axis=0)
    yz, zx = [1, 2, 0], [2, 0, 1]
    normal = ((a[:, yz] - b[:, yz]) * (a[:, zx] + b[:, zx])).sum(axis=0)
    unit = normal / np.linalg.norm(normal)
    u = np.cross(unit, np.eye(3)[np.abs(unit).argmin()])
    u /= np.linalg.norm(u)
    return local @ np.stack((u, np.cross(unit, u)), axis=-1)


def _assert_projected_partition(vertices, polygon, faces):
    """Check signed areas and disjoint scanline intervals against the outline.
    符号付き面積と走査線上の重ならない区間を外形と照合する。
    """
    xy = _reference_projection(vertices, polygon)
    outline = xy[polygon]
    a, b, c = xy[faces].transpose(1, 0, 2)
    ab, ac = b - a, c - a
    signed_areas = (ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]) / 2
    x, y = outline.T
    area = (x @ np.roll(y, -1) - y @ np.roll(x, -1)) / 2
    assert np.all(signed_areas > 0)
    assert signed_areas.sum() == pytest.approx(area, rel=1e-12)
    assert len(faces) == len(polygon) - 2

    def intersections(ring, x):
        a, b = ring, np.roll(ring, -1, axis=0)
        crosses = (a[:, 0] < x) != (b[:, 0] < x)
        a, b = a[crosses], b[crosses]
        return np.sort(a[:, 1] + (x - a[:, 0]) * (b[:, 1] - a[:, 1]) / (b[:, 0] - a[:, 0]))

    levels = np.unique(x)
    for mid in (levels[1:] + levels[:-1]) / 2:
        if mid in levels:
            continue
        expected = intersections(outline, mid)
        intervals = sorted(tuple(ys) for triangle in xy[faces] if len(ys := intersections(triangle, mid)))
        merged = []
        for low, high in intervals:
            if merged and np.isclose(low, merged[-1], atol=1e-12, rtol=0):
                merged[-1] = high
            else:
                assert not merged or merged[-1] < low
                merged.extend([low, high])
        np.testing.assert_allclose(merged, expected, rtol=0, atol=1e-12)


def test_quad_stays_convex_when_dropping_an_axis_would_cross(tmp_path):
    vertices = np.array([[-1, -1, 2], [1, -1, -2], [1, 1, 2], [-1, 1, -2]])
    vertices = vertices @ np.array([[0.8, 0, -0.6], [0, 1, 0], [0.6, 0, 0.8]])
    for polygon in ([0, 1, 2, 3], [3, 2, 1, 0]):
        path = _write(tmp_path, "saddle.obj", _polygon_obj(vertices, [polygon]))
        actual, triangles = mesh.read_mesh(path)
        assert triangles.tobytes() == _legacy_fans([polygon]).tobytes()
        _assert_projected_partition(actual, polygon, triangles)


@pytest.mark.parametrize("reverse", [False, True])
def test_concave_quad_picks_its_only_interior_diagonal(tmp_path, reverse):
    vertices = np.array([[0, 0, 0], [3, 0, 0.1], [1, 1, -0.1], [0, 3, 0.2]])
    polygon = np.arange(len(vertices))
    if reverse:
        polygon = polygon[::-1]
    for shift in range(len(polygon)):
        face = np.roll(polygon, shift)
        path = _write(tmp_path, "concave-quad.obj", _polygon_obj(vertices, [face]))
        actual, triangles = mesh.read_mesh(path)
        assert {tuple(sorted(tri)) for tri in triangles} == {(0, 1, 2), (0, 2, 3)}
        _assert_projected_partition(actual, face, triangles)


def test_bent_l_is_cyclically_stable_at_large_offsets(tmp_path):
    points = np.array([[0, 0, 0], [4, 0, 1], [4, 1, 0], [1, 1, -1], [1, 4, 0], [0, 4, 1]])
    vertices = points / 1024 + np.array([2e7, -3e7, 1e7])
    expected = None
    polygon = np.arange(len(vertices))
    for order in (polygon, polygon[::-1]):
        for shift in range(len(order)):
            face = np.roll(order, shift)
            path = _write(tmp_path, "bent-l.obj", _polygon_obj(vertices, [face]))
            actual, triangles = mesh.read_mesh(path)
            _assert_projected_partition(actual, face, triangles)
            topology = {tuple(sorted(tri)) for tri in triangles}
            if expected is None:
                expected = topology
            assert topology == expected


@pytest.mark.parametrize("reverse", [False, True])
def test_weakly_convex_faces_keep_legacy_zero_area_triangles(tmp_path, reverse):
    vertices = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0], [2, 2, 0], [0, 2, 0], [0, 0, 0]])
    polygons = [[0, 1, 2, 3, 4], [0, 1, 1, 2, 3, 4], [0, 1, 2, 3, 4, 0], [0, 2, 3, 4, 5],
                [0, 2, 3, 0], [0, 2, 3, 3]]
    if reverse:
        polygons = [p[::-1] for p in polygons]
    path = _write(tmp_path, "repeated.obj", _polygon_obj(vertices, polygons))
    _, faces = mesh.read_mesh(path)
    assert faces.tobytes() == _legacy_fans(polygons).tobytes()


def test_concave_with_collinear_and_repeated_corners(tmp_path):
    vertices = np.array([[4, 0, 0], [4, 1, 0], [1, 1, 0], [1, 4, 0], [0, 4, 0],
                         [0, 0, 0], [2, 0, 0], [1, 1, 0]])
    polygon = [0, 1, 2, 7, 3, 4, 5, 6]
    path = _write(tmp_path, "concave-repeated.obj", _polygon_obj(vertices, [polygon]))
    actual, faces = mesh.read_mesh(path)
    a, b, c = actual[faces].transpose(1, 0, 2)
    signed_areas = np.cross(b - a, c - a)[:, 2] / 2
    assert len(faces) == len(polygon) - 2
    assert np.count_nonzero(signed_areas == 0) == 1
    assert np.all(signed_areas >= 0)
    assert signed_areas.sum() == 7
    assert set(faces.ravel()) == set(polygon)


def test_star_with_crossing_edges_is_refused(tmp_path):
    angles = np.arange(5) * 2 * np.pi / 5
    vertices = np.c_[np.cos(angles), np.sin(angles), np.zeros(len(angles))]
    path = _write(tmp_path, "crossing.obj", _polygon_obj(vertices, [[0, 2, 4, 1, 3]]))
    with pytest.raises(ValueError, match="self-intersecting"):
        mesh.read_mesh(path)


def test_200_random_polygons_against_scanline_reference(tmp_path):
    rng = np.random.default_rng(20261228)
    for trial in range(200):
        n = int(rng.integers(4, 22))
        angles = (np.arange(n) + rng.uniform(-0.2, 0.2, n)) * (2 * np.pi / n)
        radii = rng.uniform(0.45, 1.55, n) if trial % 2 else np.ones(n)
        roughness = rng.uniform(-0.06, 0.06, n)
        vertices = np.c_[radii * np.cos(angles), radii * np.sin(angles), roughness]
        rotation, _ = np.linalg.qr(rng.normal(size=(3, 3)))
        vertices = vertices @ rotation
        polygon = np.roll(np.arange(n), int(rng.integers(n)))
        if trial % 3 == 0:
            polygon = polygon[::-1]
        path = _write(tmp_path, "random.obj", _polygon_obj(vertices, [polygon]))
        actual, faces = mesh.read_mesh(path)
        _assert_projected_partition(actual, polygon, faces)


def test_read_ply_ascii_cube(tmp_path):
    V, F = mesh.read_mesh(_write(tmp_path, "cube.ply", PLY_ASCII_CUBE))
    assert_is_cube(V, F)


def test_read_ply_binary_little_endian_cube(tmp_path):
    V, F = mesh.read_mesh(_write(tmp_path, "cube_le.ply", _ply_binary_cube("<")))
    assert_is_cube(V, F)


def test_read_ply_binary_big_endian_cube(tmp_path):
    """The header declares the byte order and the reader must honour it — the same
    bytes read little-endian would be astronomically large floats."""
    V, F = mesh.read_mesh(_write(tmp_path, "cube_be.ply", _ply_binary_cube(">")))
    assert_is_cube(V, F)


def test_all_formats_agree(tmp_path):
    files = {"cube.obj": OBJ_CUBE, "cube.off": OFF_CUBE, "cube.ply": PLY_ASCII_CUBE,
             "a.stl": _stl_ascii_cube(), "b.stl": _stl_binary_cube(),
             "le.ply": _ply_binary_cube("<"), "be.ply": _ply_binary_cube(">")}
    sets = [tri_set(*mesh.read_mesh(_write(tmp_path, k, v))) for k, v in files.items()]
    assert all(s == REF for s in sets)


# --------------------------------------------------------------------------- #
# write_mesh round-trip                                                        #
# --------------------------------------------------------------------------- #
# .obj / .off / .ply(ascii) / .ply(binary) all keep vertex order and float64 value.
@pytest.mark.parametrize("name,binary", [
    ("out.obj", False), ("out.off", False), ("out.ply", False), ("out.ply", True)])
def test_write_mesh_roundtrip(tmp_path, name, binary):
    p = str(tmp_path / name)
    mesh.write_mesh(p, CUBE_V, CUBE_F, binary=binary)
    V, F = mesh.read_mesh(p)
    assert_is_cube(V, F)
    assert np.array_equal(V, CUBE_V)             # order and float64 value preserved
    assert np.array_equal(F, CUBE_F)


def test_write_mesh_stl_binary_roundtrip(tmp_path):
    """STL has no vertex sharing, so the writer's per-triangle corners are welded
    back to 8 vertices on read; the unit cube is exact in float32."""
    p = str(tmp_path / "out.stl")
    mesh.write_mesh(p, CUBE_V, CUBE_F)
    V, F = mesh.read_mesh(p)
    assert_is_cube(V, F)


def test_write_mesh_every_read_format_round_trips(tmp_path):
    """Import/export symmetry: everything read_mesh reads, write_mesh writes."""
    for name, binary in [("c.obj", False), ("c.off", False), ("c.stl", False),
                         ("c.ply", False), ("cb.ply", True)]:
        p = str(tmp_path / name)
        mesh.write_mesh(p, CUBE_V, CUBE_F, binary=binary)
        assert tri_set(*mesh.read_mesh(p)) == REF, name


@pytest.mark.parametrize("binary", [False, True])
def test_write_mesh_preserves_float64_precision(tmp_path, binary):
    V = CUBE_V + np.pi / 7.0                     # coordinates that float32 cannot hold
    p = str(tmp_path / "prec.ply")
    mesh.write_mesh(p, V, CUBE_F, binary=binary)
    back, _ = mesh.read_mesh(p)
    assert np.array_equal(back, V)               # ASCII 17-digit and binary double both exact


def test_write_mesh_rejects_bad_extension_and_indices(tmp_path):
    with pytest.raises(ValueError, match="unsupported mesh write format"):
        mesh.write_mesh(str(tmp_path / "x.gltf"), CUBE_V, CUBE_F)     # .stl is now supported
    with pytest.raises(ValueError):
        mesh.write_mesh(str(tmp_path / "x.obj"), CUBE_V, np.array([[0, 1, 99]]))


# --------------------------------------------------------------------------- #
# read_points                                                                  #
# --------------------------------------------------------------------------- #
XYZ_TEXT = """# x y z
0.5 -1.25 3.0
-2.0 0.0 0.125
1.0 2.0 3.0
"""

XYZ_RGB_TEXT = """0.5 -1.25 3.0 255 0 0
-2.0 0.0 0.125 0 128 255
"""

PLY_POINTS = """ply
format ascii 1.0
element vertex 3
property float x
property float y
property float z
property uchar red
property uchar green
property uchar blue
end_header
0.5 -1.25 3 255 0 0
-2 0 0.125 0 128 255
1 2 3 51 102 153
"""

PCD_ASCII = """# .PCD v0.7 - Point Cloud Data file format
VERSION 0.7
FIELDS x y z
SIZE 4 4 4
TYPE F F F
COUNT 1 1 1
WIDTH 3
HEIGHT 1
VIEWPOINT 0 0 0 1 0 0 0
POINTS 3
DATA ascii
0.5 -1.25 3
-2 0 0.125
1 2 3
"""

EXPECT_P = np.array([[0.5, -1.25, 3.0], [-2.0, 0.0, 0.125], [1.0, 2.0, 3.0]])


def test_read_points_xyz_exact(tmp_path):
    P = mesh.read_points(_write(tmp_path, "cloud.xyz", XYZ_TEXT))
    assert P.dtype == np.float64
    assert np.array_equal(P, EXPECT_P)


def test_read_points_xyz_colors_roundtrip(tmp_path):
    P, C = mesh.read_points(_write(tmp_path, "rgb.xyz", XYZ_RGB_TEXT), with_colors=True)
    assert np.array_equal(P, EXPECT_P[:2])
    assert C.shape == (2, 3) and C.min() >= 0.0 and C.max() <= 1.0
    assert np.allclose(C[0], [1.0, 0.0, 0.0])
    assert np.allclose(C[1], [0.0, 128 / 255.0, 1.0])


def test_read_points_ply_exact_with_colors(tmp_path):
    p = _write(tmp_path, "cloud.ply", PLY_POINTS)
    P = mesh.read_points(p)
    assert np.array_equal(P, EXPECT_P)
    P2, C = mesh.read_points(p, with_colors=True)
    assert np.array_equal(P2, EXPECT_P)
    assert np.allclose(C, np.array([[255, 0, 0], [0, 128, 255], [51, 102, 153]]) / 255.0)


def test_read_points_without_colors_returns_none(tmp_path):
    _, C = mesh.read_points(_write(tmp_path, "plain.xyz", XYZ_TEXT), with_colors=True)
    assert C is None


def test_read_points_pcd_ascii(tmp_path):
    P = mesh.read_points(_write(tmp_path, "cloud.pcd", PCD_ASCII))
    assert np.array_equal(P, EXPECT_P)


def _pcd_binary_bytes(P, rgb=None, rgb_type="U") -> bytes:
    """A tiny uncompressed binary PCD (packed little-endian records)."""
    n = P.shape[0]
    P = P.astype("<f4")
    if rgb is None:
        head = ("VERSION 0.7\nFIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nCOUNT 1 1 1\n"
                "WIDTH %d\nHEIGHT 1\nPOINTS %d\nDATA binary\n" % (n, n))
        dt = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4")])
        rec = np.zeros(n, dt)
    else:
        head = ("VERSION 0.7\nFIELDS x y z rgb\nSIZE 4 4 4 4\nTYPE F F F %s\n"
                "COUNT 1 1 1 1\nWIDTH %d\nHEIGHT 1\nPOINTS %d\nDATA binary\n"
                % (rgb_type, n, n))
        rt = "<u4" if rgb_type == "U" else "<f4"
        dt = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("rgb", rt)])
        rec = np.zeros(n, dt)
        rec["rgb"] = (np.asarray(rgb, np.uint32) if rgb_type == "U"
                      else np.asarray(rgb, np.uint32).view(np.float32))
    rec["x"], rec["y"], rec["z"] = P[:, 0], P[:, 1], P[:, 2]
    return head.encode("ascii") + rec.tobytes()


def _lzf_compress_literal(data: bytes) -> bytes:
    """A valid LZF stream using only literal runs (no back-references) — the
    simplest correct encoding, enough to exercise the reader's decompress +
    structure-of-arrays de-interleave path."""
    out, i, n = bytearray(), 0, len(data)
    while i < n:
        run = min(32, n - i)
        out.append(run - 1)
        out += data[i:i + run]
        i += run
    return bytes(out)


def _pcd_binary_compressed_bytes(P, usize_override=None) -> bytes:
    n = P.shape[0]
    P = P.astype("<f4")
    soa = P[:, 0].tobytes() + P[:, 1].tobytes() + P[:, 2].tobytes()     # structure-of-arrays
    comp = _lzf_compress_literal(soa)
    head = ("VERSION 0.7\nFIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nCOUNT 1 1 1\n"
            "WIDTH %d\nHEIGHT 1\nPOINTS %d\nDATA binary_compressed\n" % (n, n))
    usize = len(soa) if usize_override is None else usize_override
    body = np.array([len(comp), usize], "<u4").tobytes() + comp
    return head.encode("ascii") + body


def test_read_points_pcd_binary_roundtrip(tmp_path):
    """Binary PCD is now read (it used to be refused). Coords are exact in f32."""
    raw = _pcd_binary_bytes(EXPECT_P)
    P = mesh.read_points(_write(tmp_path, "bin.pcd", raw))
    assert np.array_equal(P, EXPECT_P)


def test_read_points_pcd_binary_rgb(tmp_path):
    rgb = np.array([255 * 65536 + 128 * 256 + 64, 0, 51 * 65536 + 102 * 256 + 153])
    raw = _pcd_binary_bytes(EXPECT_P, rgb=rgb, rgb_type="U")
    P, C = mesh.read_points(_write(tmp_path, "brgb.pcd", raw), with_colors=True)
    assert np.array_equal(P, EXPECT_P)
    assert np.allclose(C[0], [1.0, 128 / 255.0, 64 / 255.0])
    assert np.allclose(C[2], [51 / 255.0, 102 / 255.0, 153 / 255.0])


def test_read_points_pcd_binary_compressed_roundtrip(tmp_path):
    """binary_compressed = LZF over a structure-of-arrays buffer; the reader
    decompresses and de-interleaves it back to (N, 3)."""
    raw = _pcd_binary_compressed_bytes(EXPECT_P)
    P = mesh.read_points(_write(tmp_path, "bc.pcd", raw))
    assert np.array_equal(P, EXPECT_P)


def test_read_points_pcd_binary_truncated_raises(tmp_path):
    raw = _pcd_binary_bytes(EXPECT_P)[:-8]           # drop two points' worth of bytes
    with pytest.raises(ValueError, match="bytes"):
        mesh.read_points(_write(tmp_path, "trunc.pcd", raw))


def test_read_points_pcd_binary_compressed_bad_size_raises(tmp_path):
    raw = _pcd_binary_compressed_bytes(EXPECT_P, usize_override=999)
    with pytest.raises(ValueError, match="uncompressed size"):
        mesh.read_points(_write(tmp_path, "badbc.pcd", raw))


def test_lzf_decompress_literal_and_back_reference():
    # literal run of 3 bytes
    assert mesh._lzf_decompress(bytes([0x02, 1, 2, 3]), 3, "t") == bytes([1, 2, 3])
    # 'ABC' then a back-reference copying 6 bytes from distance 3 -> 'ABCABCABC'
    stream = bytes([0x02, 65, 66, 67, 0x80, 0x02])
    assert mesh._lzf_decompress(stream, 9, "t") == b"ABCABCABC"


def test_lzf_decompress_rejects_malformed():
    with pytest.raises(ValueError):                             # literal run past the data
        mesh._lzf_decompress(bytes([0x05, 1, 2]), 6, "t")
    with pytest.raises(ValueError, match="declared"):          # ends short of the length
        mesh._lzf_decompress(bytes([0x02, 1, 2, 3]), 99, "t")
    with pytest.raises(ValueError, match="before the output start"):
        mesh._lzf_decompress(bytes([0x80, 0x02]), 9, "t")     # back-reference before start


def test_read_points_obj_uses_vertices_only(tmp_path):
    P = mesh.read_points(_write(tmp_path, "cube.obj", OBJ_CUBE))
    assert P.shape == (8, 3)
    assert np.array_equal(np.unique(P, axis=0), np.unique(CUBE_V, axis=0))


def test_read_ply_binary_ragged_faces(tmp_path):
    """Mixed face degrees defeat the uniform-stride fast path — the sequential
    fallback must read the same pyramid (1 quad base + 4 triangles -> 6 tris)."""
    V = np.array([[0.0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0.5, 0.5, 1.0]])
    faces = [[0, 1, 2, 3], [0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]]
    head = ("ply\nformat binary_little_endian 1.0\nelement vertex 5\n"
            "property float x\nproperty float y\nproperty float z\n"
            "element face 5\nproperty list uchar int vertex_indices\n"
            "end_header\n").encode("ascii")
    body = V.astype("<f4").tobytes()
    for f in faces:
        body += np.array([len(f)], "u1").tobytes() + np.array(f, "<i4").tobytes()
    Vr, Fr = mesh.read_mesh(_write(tmp_path, "pyramid.ply", head + body))
    assert Vr.shape == (5, 3) and Fr.shape == (6, 3)
    assert np.allclose(Vr, V)
    assert tri_set(Vr, Fr) == tri_set(V, np.array([[0, 1, 2], [0, 2, 3], [0, 1, 4],
                                                   [1, 2, 4], [2, 3, 4], [3, 0, 4]]))


PLY_EXTRA_PROPS = """ply
format ascii 1.0
element vertex 3
property float x
property float y
property float z
property float nx
property uchar red
property uchar green
property uchar blue
property uchar alpha
element face 1
property list uchar int vertex_indices
property uchar flags
element edge 2
property int v1
property int v2
end_header
0 0 0 1 255 0 0 255
1 0 0 1 0 255 0 255
0 1 0 1 0 0 255 255
3 0 1 2 7
0 1
1 2
"""


def test_ply_extra_properties_and_elements_are_skipped(tmp_path):
    """Normals/alpha/per-face flags and a trailing 'edge' element are parsed for
    layout and dropped; geometry and colours still come out exactly."""
    p = _write(tmp_path, "extra.ply", PLY_EXTRA_PROPS)
    V, F = mesh.read_mesh(p)
    assert V.shape == (3, 3) and F.tolist() == [[0, 1, 2]]
    P, C = mesh.read_points(p, with_colors=True)
    assert np.array_equal(P, V)
    assert np.allclose(C, np.eye(3))


def test_read_points_pcd_packed_rgb(tmp_path):
    """PCL packs r,g,b into the bits of one float32 'rgb' field."""
    packed = np.array([255 * 65536 + 128 * 256 + 64], np.uint32).view(np.float32)[0]
    txt = ("VERSION 0.7\nFIELDS x y z rgb\nSIZE 4 4 4 4\nTYPE F F F F\nCOUNT 1 1 1 1\n"
           "WIDTH 1\nHEIGHT 1\nPOINTS 1\nDATA ascii\n0 1 2 %.9g\n" % packed)
    P, C = mesh.read_points(_write(tmp_path, "packed.pcd", txt), with_colors=True)
    assert np.array_equal(P, [[0.0, 1.0, 2.0]])
    assert np.allclose(C, [[1.0, 128 / 255.0, 64 / 255.0]])


def test_read_points_ply_binary(tmp_path):
    P = mesh.read_points(_write(tmp_path, "cube_le.ply", _ply_binary_cube("<")))
    assert np.array_equal(np.unique(P, axis=0), np.unique(CUBE_V, axis=0))


# --------------------------------------------------------------------------- #
# sample_surface / mesh_to_points                                              #
# --------------------------------------------------------------------------- #
def _on_cube_surface(P, tol=1e-9):
    """Distance to the nearest of the six cube planes, per point."""
    return np.minimum(np.abs(P), np.abs(P - 1.0)).min(axis=1) <= tol


def test_sample_surface_points_lie_on_the_surface():
    P = mesh.sample_surface(CUBE_V, CUBE_F, 3000, seed=0)
    assert P.shape == (3000, 3) and P.dtype == np.float64
    assert P.min() >= -1e-12 and P.max() <= 1 + 1e-12          # inside the bbox
    assert _on_cube_surface(P).all()                            # and on a face plane


def test_sample_surface_is_deterministic_per_seed():
    a = mesh.sample_surface(CUBE_V, CUBE_F, 500, seed=7)
    b = mesh.sample_surface(CUBE_V, CUBE_F, 500, seed=7)
    assert np.array_equal(a, b)
    assert not np.array_equal(a, mesh.sample_surface(CUBE_V, CUBE_F, 500, seed=8))


def test_sample_surface_is_area_uniform_across_faces():
    n = 6000
    P = mesh.sample_surface(CUBE_V, CUBE_F, n, seed=1)
    # six equal-area faces -> ~n/6 points each (binomial sigma ~29, so +/-20% is ~7 sigma)
    d = np.stack([P[:, 0], 1 - P[:, 0], P[:, 1], 1 - P[:, 1], P[:, 2], 1 - P[:, 2]], axis=1)
    counts = np.bincount(np.argmin(d, axis=1), minlength=6)
    assert counts.sum() == n
    assert counts.min() > 0.8 * n / 6 and counts.max() < 1.2 * n / 6, counts.tolist()


def test_sample_surface_weights_by_area_not_by_triangle():
    # one big triangle + one tiny one: 99% of the area must draw ~99% of the points
    V = np.array([[0.0, 0, 0], [10.0, 0, 0], [0.0, 10, 0], [0.0, 0, 1], [0.1, 0, 1], [0, 0.1, 1]])
    F = np.array([[0, 1, 2], [3, 4, 5]])
    P = mesh.sample_surface(V, F, 4000, seed=2)
    on_small = P[:, 2] > 0.5
    assert on_small.mean() < 0.01


def test_mesh_to_points_is_sample_surface():
    assert np.array_equal(mesh.mesh_to_points(CUBE_V, CUBE_F, 200, seed=3),
                          mesh.sample_surface(CUBE_V, CUBE_F, 200, seed=3))


def test_sample_surface_edge_cases():
    assert mesh.sample_surface(CUBE_V, CUBE_F, 0).shape == (0, 3)
    with pytest.raises(ValueError):
        mesh.sample_surface(CUBE_V, CUBE_F, -1)
    with pytest.raises(ValueError):                 # degenerate (zero-area) mesh
        mesh.sample_surface(np.zeros((3, 3)), np.array([[0, 1, 2]]), 10)
    with pytest.raises(ValueError):                 # no faces
        mesh.sample_surface(CUBE_V, np.zeros((0, 3), np.int64), 10)


# --------------------------------------------------------------------------- #
# voxelize                                                                     #
# --------------------------------------------------------------------------- #
def test_voxelize_unit_cube_shell_count():
    occ, origin = mesh.voxelize(CUBE_V, CUBE_F, 0.25)
    assert occ.dtype == bool
    assert occ.shape == (5, 5, 5)                  # [0,1] at pitch .25 -> indices 0..4
    assert np.allclose(origin, [0.0, 0.0, 0.0]) and origin.dtype == np.float64
    # surface voxelization: the 5x5x5 box minus its 3x3x3 interior
    assert int(occ.sum()) == 125 - 27
    assert not occ[1:4, 1:4, 1:4].any()            # interior stays empty (hollow shell)
    assert occ[0].all() and occ[-1].all()          # the x=0 / x=1 faces are solid slabs


def test_voxelize_coarser_pitch():
    occ, origin = mesh.voxelize(CUBE_V, CUBE_F, 0.5)
    assert occ.shape == (3, 3, 3)
    assert int(occ.sum()) == 26                    # 27 minus the single interior cell
    assert not occ[1, 1, 1]


def test_voxelize_origin_follows_the_mesh():
    occ, origin = mesh.voxelize(CUBE_V - 3.0, CUBE_F, 0.25)
    assert np.allclose(origin, [-3.0, -3.0, -3.0])
    assert occ.shape == (5, 5, 5) and int(occ.sum()) == 98


def test_voxelize_rejects_bad_pitch_and_oversized_grid():
    for bad in (0.0, -0.1, np.nan):
        with pytest.raises(ValueError):
            mesh.voxelize(CUBE_V, CUBE_F, bad)
    with pytest.raises(ValueError, match="MAX_VOXELS"):
        mesh.voxelize(CUBE_V, CUBE_F, 1e-4)        # 10001^3 cells
    with pytest.raises(ValueError, match="MAX_VOXELS"):
        mesh.voxelize(CUBE_V, CUBE_F, 1e-30)       # cell count overflows int64 if unguarded


# --------------------------------------------------------------------------- #
# helpers                                                                      #
# --------------------------------------------------------------------------- #
def test_bounds_recenter_normalize_scale():
    V = CUBE_V * np.array([2.0, 4.0, 1.0]) + 5.0
    lo, hi = mesh.bounds(V)
    assert np.allclose(lo, [5, 5, 5]) and np.allclose(hi, [7, 9, 6])
    c = mesh.recenter(V)
    assert np.allclose(c.mean(axis=0), 0.0)
    assert np.allclose(mesh.bounds(c)[1] - mesh.bounds(c)[0], [2, 4, 1])   # shape kept
    s = mesh.normalize_scale(c, size=1.0)
    ext = mesh.bounds(s)[1] - mesh.bounds(s)[0]
    assert abs(ext.max() - 1.0) < 1e-12
    assert np.allclose(ext, [0.5, 1.0, 0.25])                              # aspect kept
    assert abs((mesh.bounds(mesh.normalize_scale(c, size=3.0))[1]
                - mesh.bounds(mesh.normalize_scale(c, size=3.0))[0]).max() - 3.0) < 1e-12


def test_helpers_reject_degenerate_input():
    with pytest.raises(ValueError):
        mesh.bounds(np.zeros((0, 3)))
    with pytest.raises(ValueError):
        mesh.normalize_scale(np.ones((4, 3)))          # all vertices coincident
    with pytest.raises(ValueError):
        mesh.normalize_scale(CUBE_V, size=0.0)


# --------------------------------------------------------------------------- #
# fail-closed on untrusted files                                              #
# --------------------------------------------------------------------------- #
def test_truncated_binary_stl_raises(tmp_path):
    """Header claims 12 triangles, the file carries 2 — must refuse, not read junk."""
    raw = _stl_binary_cube(count=12, ntri=2)
    with pytest.raises(ValueError, match="declares 12 triangles"):
        mesh.read_mesh(_write(tmp_path, "trunc.stl", raw))


def test_garbage_binary_file_raises(tmp_path):
    junk = np.random.default_rng(0).integers(0, 256, 300, dtype=np.uint8).tobytes()
    for name in ("junk.ply", "junk.stl", "junk.off", "junk.obj"):
        with pytest.raises(ValueError):
            mesh.read_mesh(_write(tmp_path, name, junk))


def test_oversized_declared_count_raises(tmp_path):
    """A declared element count that cannot fit in the file is refused up front."""
    head = ("ply\nformat binary_little_endian 1.0\nelement vertex 100000\n"
            "property float x\nproperty float y\nproperty float z\n"
            "end_header\n").encode("ascii") + b"\0" * 24
    with pytest.raises(ValueError, match="bytes remain"):
        mesh.read_mesh(_write(tmp_path, "big.ply", head))
    # and one past the hard cap is refused while still parsing the header
    huge = ("ply\nformat ascii 1.0\nelement vertex 999999999\n"
            "property float x\nproperty float y\nproperty float z\nend_header\n0 0 0\n")
    with pytest.raises(ValueError, match="MAX_ELEMENTS"):
        mesh.read_mesh(_write(tmp_path, "huge.ply", huge))
    off = OFF_CUBE.replace("8 12 0", "80 12 0")
    with pytest.raises(ValueError, match="data lines"):
        mesh.read_mesh(_write(tmp_path, "big.off", off))


def test_nan_vertex_raises(tmp_path):
    bad_obj = OBJ_CUBE.replace("v 1 1 0", "v 1 nan 0")
    with pytest.raises(ValueError, match="non-finite"):
        mesh.read_mesh(_write(tmp_path, "nan.obj", bad_obj))
    bad_ply = PLY_ASCII_CUBE.replace("1 1 0\n", "1 inf 0\n", 1)
    with pytest.raises(ValueError, match="non-finite"):
        mesh.read_mesh(_write(tmp_path, "inf.ply", bad_ply))
    with pytest.raises(ValueError, match="non-finite"):
        mesh.write_mesh(str(tmp_path / "nan.obj"), CUBE_V * np.nan, CUBE_F)


def test_out_of_range_face_index_raises(tmp_path):
    with pytest.raises(ValueError, match="out of range"):
        mesh.read_mesh(_write(tmp_path, "bad.off", OFF_CUBE.replace("3 0 2 1", "3 0 2 99")))
    with pytest.raises(ValueError, match="out of range"):
        mesh.read_mesh(_write(tmp_path, "bad.obj", OBJ_CUBE.replace("f 1 3 2", "f 1 3 99")))


def test_malformed_headers_raise(tmp_path):
    cases = {
        "noply.ply": "notply\nformat ascii 1.0\nend_header\n",
        "noend.ply": "ply\nformat ascii 1.0\nelement vertex 1\nproperty float x\n",
        "badfmt.ply": PLY_ASCII_CUBE.replace("format ascii 1.0", "format binary_middle 1.0"),
        "nomagic.off": OFF_CUBE.replace("OFF\n", "NOTOFF\n"),
        "shortface.off": OFF_CUBE.replace("3 0 2 1", "3 0 2"),
        "degenerate.off": OFF_CUBE.replace("3 0 2 1", "2 0 2"),
    }
    for name, txt in cases.items():
        with pytest.raises(ValueError):
            mesh.read_mesh(_write(tmp_path, name, txt))


def test_ascii_stl_with_partial_triangle_raises(tmp_path):
    txt = _stl_ascii_cube().replace("      vertex 0 0 0\n", "", 1)     # 35 vertices left
    with pytest.raises(ValueError, match="multiple of 3"):
        mesh.read_mesh(_write(tmp_path, "odd.stl", txt))


def test_empty_and_missing_files_raise(tmp_path):
    with pytest.raises(ValueError, match="empty"):
        mesh.read_mesh(_write(tmp_path, "empty.obj", ""))
    with pytest.raises(FileNotFoundError):
        mesh.read_mesh(str(tmp_path / "nope.ply"))


def test_unsupported_extension_raises(tmp_path):
    p = _write(tmp_path, "cube.gltf", "{}")
    with pytest.raises(ValueError, match="unsupported mesh format"):
        mesh.read_mesh(p)
    with pytest.raises(ValueError, match="unsupported point format"):
        mesh.read_points(p)


def test_ragged_xyz_and_pcd_rows_raise(tmp_path):
    with pytest.raises(ValueError, match="columns"):
        mesh.read_points(_write(tmp_path, "ragged.xyz", "1 2 3\n4 5\n"))
    with pytest.raises(ValueError, match="values"):
        mesh.read_points(_write(tmp_path, "ragged.pcd", PCD_ASCII.replace("1 2 3\n", "1 2\n")))
    with pytest.raises(ValueError, match="expected numbers"):
        mesh.read_points(_write(tmp_path, "words.xyz", "1 2 3\na b c\n"))


# --------------------------------------------------------------------------- #
# NPY / NPZ point clouds  (read + write_points)                                #
# --------------------------------------------------------------------------- #
CLOUD_P = np.array([[0.5, -1.25, 3.0], [-2.0, 0.0, 0.125], [1.0, 2.0, 3.0]])
CLOUD_C = np.array([[1.0, 0.0, 0.0], [0.0, 0.5, 1.0], [0.2, 0.4, 0.6]])


@pytest.mark.parametrize("ext", [".npy", ".npz"])
def test_write_read_points_numpy_roundtrip_exact(tmp_path, ext):
    """numpy formats round-trip coordinates AND colours exactly (float, not 8-bit)."""
    p = str(tmp_path / ("cloud" + ext))
    mesh.write_points(p, CLOUD_P, CLOUD_C)
    P, C = mesh.read_points(p, with_colors=True)
    assert np.array_equal(P, CLOUD_P)
    assert np.array_equal(C, CLOUD_C)
    # and without colours -> (N, 3), C is None
    q = str(tmp_path / ("plain" + ext))
    mesh.write_points(q, CLOUD_P)
    P2, C2 = mesh.read_points(q, with_colors=True)
    assert np.array_equal(P2, CLOUD_P) and C2 is None


def test_read_points_npy_xyzrgb_and_255_scale(tmp_path):
    A = np.array([[0.0, 0, 0, 255, 0, 0], [1, 1, 1, 0, 128, 255]])
    p = str(tmp_path / "a.npy")
    np.save(p, A)
    P, C = mesh.read_points(p, with_colors=True)
    assert np.array_equal(P, A[:, :3])
    assert np.allclose(C, [[1.0, 0.0, 0.0], [0.0, 128 / 255.0, 1.0]])   # max>1 => 0..255


def test_read_points_npz_key_selection(tmp_path):
    sole = str(tmp_path / "sole.npz")
    np.savez(sole, whatever=CLOUD_P)
    assert np.array_equal(mesh.read_points(sole), CLOUD_P)              # sole array
    keyed = str(tmp_path / "keyed.npz")
    np.savez(keyed, points=CLOUD_P + 9.0, xyz=CLOUD_P)                  # 'xyz' wins over 'points'
    assert np.array_equal(mesh.read_points(keyed), CLOUD_P)
    withcol = str(tmp_path / "withcol.npz")
    np.savez(withcol, xyz=CLOUD_P, colors=CLOUD_C)                      # separate colours key
    P, C = mesh.read_points(withcol, with_colors=True)
    assert np.array_equal(P, CLOUD_P) and np.allclose(C, CLOUD_C)


def test_read_points_npy_rejects_bad_shape_and_nonfinite(tmp_path):
    bad = str(tmp_path / "bad.npy")
    np.save(bad, np.zeros((4, 4)))                                     # 4 columns: neither 3 nor 6
    with pytest.raises(ValueError, match="N, 3"):
        mesh.read_points(bad)
    nan = str(tmp_path / "nan.npy")
    np.save(nan, np.array([[0.0, 0.0, np.nan]]))
    with pytest.raises(ValueError, match="non-finite"):
        mesh.read_points(nan)


def test_read_points_npz_ambiguous_raises(tmp_path):
    p = str(tmp_path / "amb.npz")
    np.savez(p, a=CLOUD_P, b=CLOUD_P)                                  # 2 arrays, no xyz/points
    with pytest.raises(ValueError, match="sole array"):
        mesh.read_points(p)


def test_read_points_npy_rejects_pickle(tmp_path):
    """allow_pickle=False: an object array (which would need pickle) is refused."""
    p = str(tmp_path / "obj.npy")
    np.save(p, np.array([{"x": 1}, {"y": 2}], dtype=object), allow_pickle=True)
    with pytest.raises(ValueError, match="not a readable .npy"):
        mesh.read_points(p)


# --------------------------------------------------------------------------- #
# write_points: xyz / ply                                                      #
# --------------------------------------------------------------------------- #
def test_write_points_xyz_roundtrip(tmp_path):
    p = str(tmp_path / "cloud.xyz")
    mesh.write_points(p, CLOUD_P, CLOUD_C)
    P, C = mesh.read_points(p, with_colors=True)
    assert np.array_equal(P, CLOUD_P)                # 17-digit text: exact coords
    assert np.allclose(C, CLOUD_C)                   # floats in [0,1]: exact colours


@pytest.mark.parametrize("binary", [True, False])
def test_write_points_ply_roundtrip(tmp_path, binary):
    p = str(tmp_path / ("pts_%s.ply" % binary))
    mesh.write_points(p, CLOUD_P, CLOUD_C, binary=binary)
    P, C = mesh.read_points(p, with_colors=True)
    assert np.array_equal(P, CLOUD_P)                # double xyz: exact coords
    assert np.allclose(C, CLOUD_C, atol=1.5 / 255)   # uchar colour: 8-bit quantised
    # no-colour PLY reads back coords with C is None
    q = str(tmp_path / ("plain_%s.ply" % binary))
    mesh.write_points(q, CLOUD_P, binary=binary)
    P2, C2 = mesh.read_points(q, with_colors=True)
    assert np.array_equal(P2, CLOUD_P) and C2 is None


def test_write_points_rejects_bad_extension_and_shapes(tmp_path):
    with pytest.raises(ValueError, match="unsupported point write format"):
        mesh.write_points(str(tmp_path / "c.gltf"), CLOUD_P)
    with pytest.raises(ValueError, match="colours"):
        mesh.write_points(str(tmp_path / "c.npy"), CLOUD_P, np.ones((2, 3)))   # wrong count
    with pytest.raises(ValueError, match="non-finite"):
        mesh.write_points(str(tmp_path / "c.xyz"), CLOUD_P * np.nan)


def test_write_points_all_formats_recover_coords(tmp_path):
    """Every write_points format hands back the same coordinates."""
    for name in ("c.npy", "c.npz", "c.xyz", "c.ply"):
        p = str(tmp_path / name)
        mesh.write_points(p, CLOUD_P, CLOUD_C)
        assert np.array_equal(mesh.read_points(p), CLOUD_P), name


# --------------------------------------------------------------------------- #
# wiring: the facade and the rest of the perception stack                      #
# --------------------------------------------------------------------------- #
def test_mesh_reachable_through_facade(tmp_path):
    import fullseye as fs
    p = _write(tmp_path, "cube.obj", OBJ_CUBE)
    V, F = fs.read_mesh(p)
    assert_is_cube(V, F)
    assert fs.sample_surface(V, F, 64, seed=0).shape == (64, 3)
    assert fs.mesh_to_points(V, F, 8, seed=0).shape == (8, 3)
    occ, origin = fs.voxelize(V, F, 0.5)
    assert occ.shape == (3, 3, 3) and origin.shape == (3,)
    assert np.allclose(fs.bounds(V)[1], [1, 1, 1])
    assert np.allclose(fs.recenter(V).mean(axis=0), 0.0)
    assert abs(fs.normalize_scale(V, 2.0).max() - 2.0) < 1e-12
    q = str(tmp_path / "again.ply")
    fs.write_mesh(q, V, F)
    assert np.array_equal(fs.read_points(q), V)


def test_imported_mesh_feeds_the_pointcloud_stack():
    """The deliverable claim: an imported object becomes a cloud the existing
    perception modules consume (normals for grasp approach, voxel downsampling)."""
    import fullseye as fs
    P = fs.sample_surface(CUBE_V, CUBE_F, 2000, seed=4)
    n = fs.estimate_normals(P, k=12)
    assert n.shape == P.shape and np.allclose(np.linalg.norm(n, axis=1), 1.0)
    # cube normals are axis-aligned: one component ~1, the others ~0
    assert np.median(np.abs(n).max(axis=1)) > 0.95
    assert fs.voxel_downsample(P, voxel=0.25).shape[0] < P.shape[0]


def test_mesh_module_exports_match_all():
    for name in mesh.__all__:
        assert hasattr(mesh, name), name
