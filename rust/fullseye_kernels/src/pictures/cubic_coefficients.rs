//! `splinecoef._cubic_coefficients_reflect` along both axes.

/// Solve for `n` places ; the `wide` systems lie side by side.
fn solve(y: &mut [f64], n: usize, wide: usize) {
    if n == 1 {
        return;
    }
    for v in y.iter_mut() {
        *v *= 6.0;
    }
    let mut d = vec![4.0; n];
    d[0] = 5.0;
    d[n - 1] = 5.0;
    for i in 1..n {
        let w = 1.0 / d[i - 1];
        d[i] -= w;
        let (before, here) = y.split_at_mut(i * wide);
        for (h, b) in here[..wide].iter_mut().zip(&before[(i - 1) * wide..]) {
            *h -= w * b;
        }
    }
    for v in &mut y[(n - 1) * wide..] {
        *v /= d[n - 1];
    }
    for i in (0..n - 1).rev() {
        let (here, after) = y.split_at_mut((i + 1) * wide);
        for (h, a) in here[i * wide..].iter_mut().zip(&after[..wide]) {
            *h = (*h - a) / d[i];
        }
    }
}

pub(super) fn kernel(values: &[f64], height: usize, width: usize, out: &mut [f64]) {
    out.copy_from_slice(values);
    solve(out, height, width);
    for line in out.chunks_exact_mut(width) {
        solve(line, width, 1);
    }
}
