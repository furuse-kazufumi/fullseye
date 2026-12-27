//! `optscene._gauss_blur`.

/// Separable Gaussian blur matching numpy's `_gauss_blur`: blur along axis 0
/// (rows) first, then along axis 1 (columns), with numpy's 'reflect' padding.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, sigma: f64, out: &mut [f64]) {
    let r = ((3.0 * sigma) as usize).max(1);
    let n = 2 * r + 1;

    // k = np.exp(-0.5 * (x / sigma) ** 2); k /= k.sum()
    let mut k = vec![0.0; n];
    let mut sum = 0.0;
    for j in 0..n {
        let x = (j as i64 - r as i64) as f64;
        let t = x / sigma;
        let e = (-0.5 * (t * t)).exp();
        k[j] = e;
        sum += e;
    }
    for v in k.iter_mut() {
        *v /= sum;
    }

    // Source index of every padded position, computed once per axis.
    let row_map = reflect_map(height, r);
    let col_map = reflect_map(width, r);

    // Pass over axis 0: tmp[i, c] = sum_j k[j] * im[reflect(i - r + j), c].
    let mut tmp = vec![0.0; height * width];
    for i in 0..height {
        let base = i * width;
        for j in 0..n {
            let src = row_map[i + j] * width;
            let w = k[j];
            for c in 0..width {
                tmp[base + c] += w * im[src + c];
            }
        }
    }

    // Pass over axis 1: out[i, c] = sum_j k[j] * tmp[i, reflect(c - r + j)].
    for v in out.iter_mut() {
        *v = 0.0;
    }
    for i in 0..height {
        let base = i * width;
        for j in 0..n {
            let w = k[j];
            for c in 0..width {
                out[base + c] += w * tmp[base + col_map[c + j]];
            }
        }
    }
}

/// `map[p]` is the source index of padded index `p` under numpy's 'reflect'
/// mode: with logical index `i = p - r`, `m = i.rem_euclid(2n - 2)` and the
/// source is `2n - 2 - m` when `m >= n`, else `m`.
fn reflect_map(len: usize, r: usize) -> Vec<usize> {
    let total = len + 2 * r;
    let mut map = vec![0; total];
    if len <= 1 {
        return map;
    }
    let period = (2 * len - 2) as i64;
    for p in 0..total {
        let i = p as i64 - r as i64;
        let m = i.rem_euclid(period) as usize;
        map[p] = if m >= len { period as usize - m } else { m };
    }
    map
}
