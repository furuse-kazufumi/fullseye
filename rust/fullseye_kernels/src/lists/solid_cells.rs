//! `render3d._interior_mask`.

const BARY_EPS: f64 = 1e-9;
const DET_EPS: f64 = 1e-12;
const EPS_P: f64 = 0.00019;
const EPS_Q: f64 = 0.00037;

/// Marks the voxels whose centre line along `axis` pierces an odd number of
/// triangles (even-odd rule); 1.0 = inside, 0.0 = outside.
pub(super) fn kernel(
    a: &[f64],
    b: &[f64],
    c: &[f64],
    origin: &[f64],
    dims: &[i64],
    pitch: f64,
    axis: usize,
    out: &mut [f64],
) -> bool {
    let n = [dims[0] as usize, dims[1] as usize, dims[2] as usize];
    let ax = axis;
    let (p, q) = if ax == 0 {
        (1, 2)
    } else if ax == 1 {
        (0, 2)
    } else {
        (0, 1)
    };
    let (np, nq, na) = (n[p], n[q], n[ax]);
    let nt = a.len() / 3;

    // _prepare_line_crossings: per triangle, everything independent of the probe line.
    let mut e1: Vec<[f64; 3]> = Vec::with_capacity(nt);
    let mut e2: Vec<[f64; 3]> = Vec::with_capacity(nt);
    let mut hv: Vec<[f64; 3]> = Vec::with_capacity(nt);
    let mut inv: Vec<f64> = Vec::with_capacity(nt);
    let mut nonpar: Vec<bool> = Vec::with_capacity(nt);
    let mut d = [0.0f64; 3];
    d[ax] = 1.0;
    for i in 0..nt {
        let av = [a[3 * i], a[3 * i + 1], a[3 * i + 2]];
        let bv = [b[3 * i], b[3 * i + 1], b[3 * i + 2]];
        let cv = [c[3 * i], c[3 * i + 1], c[3 * i + 2]];
        let e1v = [bv[0] - av[0], bv[1] - av[1], bv[2] - av[2]];
        let e2v = [cv[0] - av[0], cv[1] - av[1], cv[2] - av[2]];
        let h = [
            d[1] * e2v[2] - d[2] * e2v[1],
            d[2] * e2v[0] - d[0] * e2v[2],
            d[0] * e2v[1] - d[1] * e2v[0],
        ];
        let det = e1v[0] * h[0] + e1v[1] * h[1] + e1v[2] * h[2];
        let ok = det.abs() > DET_EPS;
        e1.push(e1v);
        e2.push(e2v);
        hv.push(h);
        nonpar.push(ok);
        inv.push(if ok { 1.0 / det } else { 0.0 });
    }

    let mut centers = vec![0.0; na];
    for i in 0..na {
        centers[i] = origin[ax] + (i as f64 + 0.5) * pitch;
    }

    // C-ordered out: the axis `ax` runs with this stride, the other two are fixed.
    let stride = if ax == 0 {
        n[1] * n[2]
    } else if ax == 1 {
        n[2]
    } else {
        1
    };
    let mut coords: Vec<f64> = Vec::new();
    for ip in 0..np {
        let cp = origin[p] + (ip as f64 + 0.5) * pitch + EPS_P * pitch;
        for iq in 0..nq {
            let cq = origin[q] + (iq as f64 + 0.5) * pitch + EPS_Q * pitch;
            let mut o = [0.0f64; 3];
            o[p] = cp;
            o[q] = cq;
            coords.clear();
            for i in 0..nt {
                if !nonpar[i] {
                    continue;
                }
                let s = [o[0] - a[3 * i], o[1] - a[3 * i + 1], o[2] - a[3 * i + 2]];
                let h = hv[i];
                let u = (s[0] * h[0] + s[1] * h[1] + s[2] * h[2]) * inv[i];
                let (e1v, e2v) = (e1[i], e2[i]);
                let w = [
                    s[1] * e1v[2] - s[2] * e1v[1],
                    s[2] * e1v[0] - s[0] * e1v[2],
                    s[0] * e1v[1] - s[1] * e1v[0],
                ];
                let v = w[ax] * inv[i];
                let t = (e2v[0] * w[0] + e2v[1] * w[1] + e2v[2] * w[2]) * inv[i];
                let near = |a: f64, b: f64| (a - b).abs() < 1e-11;
                if [u, v, u + v]
                    .iter()
                    .any(|&w| near(w, -BARY_EPS) || near(w, 1.0 + BARY_EPS))
                {
                    // rounding decides whether the line hits the triangle
                    return false;
                }
                if (-BARY_EPS..=1.0 + BARY_EPS).contains(&u)
                    && v >= -BARY_EPS
                    && u + v <= 1.0 + BARY_EPS
                {
                    let coord = o[ax] + t;
                    if coord.is_finite() {
                        coords.push(coord);
                    }
                }
            }
            coords.sort_by(|x, y| x.total_cmp(y));
            let base = if ax == 0 {
                ip * n[2] + iq
            } else {
                ip * n[1] * n[2] + if ax == 1 { iq } else { iq * n[2] }
            };
            for k in 0..na {
                let cnt = coords.partition_point(|&x| x < centers[k]);
                let near = |i: usize| {
                    coords
                        .get(i)
                        .is_some_and(|x| (x - centers[k]).abs() <= 1e-9 * pitch.abs())
                };
                if near(cnt) || (cnt > 0 && near(cnt - 1)) {
                    // rounding decides on which side of the centre the surface lies
                    return false;
                }
                out[base + k * stride] = if cnt % 2 == 1 { 1.0 } else { 0.0 };
            }
        }
    }
    true
}
