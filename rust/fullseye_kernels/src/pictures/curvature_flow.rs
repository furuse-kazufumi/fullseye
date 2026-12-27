//! `alife_curvature_flow`.

/// Mean-curvature motion / level-set smoothing (curve-shortening flow) on a
/// toroidal lattice: `steps` explicit Euler updates with time step `dt`.
pub(super) fn kernel(
    im: &[f64],
    height: usize,
    width: usize,
    steps: usize,
    dt: f64,
    out: &mut [f64],
) {
    let n = im.len();
    let mut old = im.to_vec();
    let mut new = vec![0.0; n];
    for _ in 0..steps {
        for r in 0..height {
            let up = ((r + height - 1) % height) * width;
            let here = r * width;
            let down = ((r + 1) % height) * width;
            for c in 0..width {
                let left = (c + width - 1) % width;
                let right = (c + 1) % width;
                let x = old[here + c];
                let l = old[here + left];
                let rr = old[here + right];
                let u = old[up + c];
                let d = old[down + c];
                let ul = old[up + left];
                let ur = old[up + right];
                let dl = old[down + left];
                let dr = old[down + right];
                // _shift(x, 0, -1) is the right neighbour, _shift(x, 0, 1) the left one,
                // _shift(x, -1, 0) the row below and _shift(x, 1, 0) the row above.
                let ix = 0.5 * (rr - l);
                let iy = 0.5 * (d - u);
                // keep the Python association: (left - 2x) + right, (up - 2x) + down
                let ixx = (l - 2.0 * x) + rr;
                let iyy = (u - 2.0 * x) + d;
                let ixy = 0.25 * (((ul - ur) - dl) + dr);
                let num = ((ixx * iy * iy) - ((2.0 * ix) * iy * ixy)) + (iyy * ix * ix);
                let den = (ix * ix) + (iy * iy) + 1e-9;
                let v = x + dt * (num / den);
                new[here + c] = v.clamp(0.0, 1.0);
            }
        }
        std::mem::swap(&mut old, &mut new);
    }
    for (o, x) in out.iter_mut().zip(old.iter()) {
        *o = x.clamp(0.0, 1.0);
    }
}
