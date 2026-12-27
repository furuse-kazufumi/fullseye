//! `perpetual._splat`.

/// Bilinear splat of scattered samples into a `height` x `width` picture.
///
/// Every sample `(ys[i], xs[i])` with weight `w[i]` is spread over the four pixels
/// around it. Each of the four passes `(dy, dx)` is summed on its own first (that is
/// what `np.bincount` does: one accumulator per bin, filled in sample order) and the
/// four partial sums are then added to `acc` in the order (0,0), (0,1), (1,0), (1,1).
pub(super) fn kernel(
    height: usize,
    width: usize,
    ys: &[f64],
    xs: &[f64],
    weight: &[f64],
    out: &mut [f64],
) {
    let n = height * width;
    for o in out.iter_mut() {
        *o = 0.0;
    }
    if n == 0 {
        return;
    }
    // `ok` mask: 0 <= ys < h - 1 and 0 <= xs < w - 1.
    let hlim = (height - 1) as f64;
    let wlim = (width - 1) as f64;
    let m = ys.len().min(xs.len());
    let wl = weight.len();
    // Per sample the four bilinear products `wt * wy * wx`, computed once.
    let mut v00 = vec![0.0f64; m];
    let mut v01 = vec![0.0f64; m];
    let mut v10 = vec![0.0f64; m];
    let mut v11 = vec![0.0f64; m];
    let mut row = vec![0usize; m];
    let mut col = vec![0usize; m];
    let mut keep = vec![false; m];
    for i in 0..m {
        let (y, x) = (ys[i], xs[i]);
        if !(y >= 0.0 && y < hlim && x >= 0.0 && x < wlim) {
            continue;
        }
        let yi = y.floor() as usize;
        let xi = x.floor() as usize;
        let fy = y - yi as f64;
        let fx = x - xi as f64;
        let wt = if wl == m {
            weight[i]
        } else if wl > 0 {
            weight[0]
        } else {
            1.0
        };
        let wy0 = 1.0 - fy;
        let wy1 = fy;
        let wx0 = 1.0 - fx;
        let wx1 = fx;
        let a0 = wt * wy0;
        let a1 = wt * wy1;
        v00[i] = a0 * wx0;
        v01[i] = a0 * wx1;
        v10[i] = a1 * wx0;
        v11[i] = a1 * wx1;
        row[i] = yi;
        col[i] = xi;
        keep[i] = true;
    }
    // One accumulator per pass, each filled in sample order like `bincount`.
    let mut b0 = vec![0.0f64; n];
    let mut b1 = vec![0.0f64; n];
    let mut b2 = vec![0.0f64; n];
    let mut b3 = vec![0.0f64; n];
    for i in 0..m {
        if !keep[i] {
            continue;
        }
        let base = row[i] * width + col[i];
        b0[base] += v00[i];
        b1[base + 1] += v01[i];
        b2[base + width] += v10[i];
        b3[base + width + 1] += v11[i];
    }
    for p in 0..n {
        out[p] += b0[p];
        out[p] += b1[p];
        out[p] += b2[p];
        out[p] += b3[p];
    }
}
