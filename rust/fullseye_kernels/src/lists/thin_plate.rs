//! `backends_deform._tps_eval`.

/// Number of points handled at once, as in the Python code.
const CHUNK: usize = 32768;

/// `_tps_kernel`: `0.5 * r2 * log(r2)` where `r2 > 0`, else `0`.
fn tps_kernel(r2: f64) -> f64 {
    if r2 > 0.0 {
        0.5 * r2 * r2.ln()
    } else {
        0.0
    }
}

pub(super) fn kernel(src: &[f64], weights: &[f64], affine: &[f64], pts: &[f64], out: &mut [f64]) {
    let n_src = src.len() / 2;
    let n_pts = pts.len() / 2;
    // `affine` is 3 x 2 and `lin = [1, x, y]`, so row j of `affine` holds the
    // coefficients of the j-th column of `lin` for the two output columns.
    let (c0, c1) = (affine[0], affine[1]); // coefficient of 1
    let (x0, x1) = (affine[2], affine[3]); // coefficient of x
    let (y0, y1) = (affine[4], affine[5]); // coefficient of y
    let mut s = 0;
    while s < n_pts {
        let e = (s + CHUNK).min(n_pts);
        for i in s..e {
            let qx = pts[2 * i];
            let qy = pts[2 * i + 1];
            let mut u0 = 0.0;
            let mut u1 = 0.0;
            for k in 0..n_src {
                let dx = qx - src[2 * k];
                let dy = qy - src[2 * k + 1];
                let w = tps_kernel(dx * dx + dy * dy);
                u0 += w * weights[2 * k];
                u1 += w * weights[2 * k + 1];
            }
            out[2 * i] = u0 + (c0 + qx * x0 + qy * y0);
            out[2 * i + 1] = u1 + (c1 + qx * x1 + qy * y1);
        }
        s = e;
    }
}
