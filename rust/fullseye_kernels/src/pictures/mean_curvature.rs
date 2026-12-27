//! `ph_mean_curvature_motion`.

/// `steps` steps of mean-curvature (curve-shortening) flow; neighbours outside the
/// picture are the nearest pixel inside (index clamped, rows and columns separately).
pub(super) fn kernel(im: &[f64], height: usize, width: usize, steps: usize, out: &mut [f64]) {
    let dt = 0.20_f64;
    let eps = 1e-9_f64;
    let mut old = im.to_vec();
    let mut new = vec![0.0; im.len()];
    for _ in 0..steps {
        for r in 0..height {
            let up = if r == 0 { 0 } else { (r - 1) * width };
            let here = r * width;
            let down = if r + 1 >= height {
                (height - 1) * width
            } else {
                (r + 1) * width
            };
            for c in 0..width {
                let left = if c == 0 { 0 } else { c - 1 };
                let right = if c + 1 >= width { width - 1 } else { c + 1 };
                let x = old[here + c];
                let l = old[here + left];
                let rt = old[here + right];
                let u = old[up + c];
                let d = old[down + c];
                let ul = old[up + left];
                let ur = old[up + right];
                let dl = old[down + left];
                let dr = old[down + right];
                // _grad_central: ix along columns, iy along rows.
                let ix = 0.5 * (rt - l);
                let iy = 0.5 * (d - u);
                let ixx = rt - 2.0 * x + l;
                let iyy = d - 2.0 * x + u;
                let ixy = 0.25 * ((dr - dl) - ur + ul);
                let num = ixx * iy * iy - 2.0 * ix * iy * ixy + iyy * ix * ix;
                let den = ix * ix + iy * iy + eps;
                let v = x + dt * (num / den);
                new[here + c] = v.clamp(0.0, 1.0);
            }
        }
        std::mem::swap(&mut old, &mut new);
    }
    for (o, x) in out.iter_mut().zip(&old) {
        *o = x.clamp(0.0, 1.0);
    }
}
