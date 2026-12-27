//! `shapefeat._ell_foot`.

/// Foot point of the points on the ellipse described by `q`.
///
/// `q` = [x, y, phi, a, b]; `points` = x, y of every point (row by row).
/// `out` = [a, b, all u, all v, all t, all fu, all fv].
///
/// The points are rotated into the ellipse frame (u, v); three Newton-like
/// steps map them onto the ellipse (fu, fv) and record the parameter t.
pub(super) fn kernel(q: &[f64], points: &[f64], out: &mut [f64]) {
    // Constants of the ellipse: computed once, not per point.
    let c = q[2].cos();
    let s = q[2].sin();
    let a = q[3].abs().max(1e-9);
    let b = q[4].abs().max(1e-9);

    let n = points.len() / 2;

    out[0] = a;
    out[1] = b;

    let mut u = vec![0.0; n];
    let mut v = vec![0.0; n];
    let mut fu = vec![0.0; n];
    let mut fv = vec![0.0; n];
    let mut t = vec![0.0; n];

    for i in 0..n {
        let dx = points[2 * i] - q[0];
        let dy = points[2 * i + 1] - q[1];
        u[i] = dx * c + dy * s;
        v[i] = -dx * s + dy * c;
        fu[i] = u[i];
        fv[i] = v[i];
    }

    for _ in 0..3 {
        for i in 0..n {
            let ti = (fv[i] / b).atan2(fu[i] / a);
            let eu = a * ti.cos();
            let ev = b * ti.sin();
            let tu = -a * ti.sin();
            let tv = b * ti.cos();
            let denom = (tu * tu + tv * tv).max(1e-12);
            let k = ((u[i] - eu) * tu + (v[i] - ev) * tv) / denom;
            let tn = ti + k;
            t[i] = tn;
            fu[i] = a * tn.cos();
            fv[i] = b * tn.sin();
        }
    }

    let mut o = 2;
    for arr in [&u, &v, &t, &fu, &fv] {
        for (j, x) in arr.iter().enumerate() {
            out[o + j] = *x;
        }
        o += arr.len();
    }
}
