//! `ph_perona_malik`.

/// `steps` steps of Perona-Malik anisotropic diffusion; neighbours outside the
/// picture are the nearest pixel inside (replicated / no-flux border).
pub(super) fn kernel(
    im: &[f64],
    height: usize,
    width: usize,
    steps: usize,
    k: f64,
    out: &mut [f64],
) {
    let mut old = im.to_vec();
    let mut new = vec![0.0; im.len()];
    let lam = 0.20_f64;
    for _ in 0..steps {
        for r in 0..height {
            let up = r.saturating_sub(1) * width;
            let here = r * width;
            let down = (r + 1).min(height - 1) * width;
            for c in 0..width {
                let left = c.saturating_sub(1);
                let right = (c + 1).min(width - 1);
                let x = old[here + c];
                // _shift(x, -1, 0) is the row above, (1,0) the row below,
                // (0,1) the column to the right, (0,-1) the column to the left.
                let dn = old[up + c] - x;
                let ds = old[down + c] - x;
                let de = old[here + right] - x;
                let dw = old[here + left] - x;
                let cn = 1.0 / (1.0 + (dn / k) * (dn / k));
                let cs = 1.0 / (1.0 + (ds / k) * (ds / k));
                let ce = 1.0 / (1.0 + (de / k) * (de / k));
                let cw = 1.0 / (1.0 + (dw / k) * (dw / k));
                let sum = ((cn * dn + cs * ds) + ce * de) + cw * dw;
                new[here + c] = x + lam * sum;
            }
        }
        std::mem::swap(&mut old, &mut new);
    }
    for (o, x) in out.iter_mut().zip(&old) {
        *o = x.clamp(0.0, 1.0);
    }
}
