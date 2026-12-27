//! `_merge_central_moments`: central moments of windows from those of their parts.

/// Symmetric-pad index map: logical index `i` (may be negative or >= n) -> real index.
fn sym(i: isize, n: usize) -> usize {
    let m = i.rem_euclid((2 * n) as isize) as usize;
    if m >= n {
        2 * n - 1 - m
    } else {
        m
    }
}

/// Merge `win` centred windows of one 1-D line of length `n` (mirrored border).
/// `src` holds the four input lines back to back, `dst` the four results.
/// `at[i + t]`: the place of sample `i` of the window around `t`.
fn merge_line(src: &[f64], dst: &mut [f64], n: usize, win: usize, at: &[usize]) {
    let mut mu = vec![0.0; n];
    for t in 0..n {
        let mut s = 0.0;
        for i in 0..win {
            s += src[at[i + t]];
        }
        mu[t] = s / (win as f64);
    }
    let mut o2 = vec![0.0; n];
    let mut o3 = vec![0.0; n];
    let mut o4 = vec![0.0; n];
    for i in 0..win {
        for t in 0..n {
            let k = at[i + t];
            let d = src[k] - mu[t];
            let q2 = src[n + k];
            let q3 = src[2 * n + k];
            let p4 = src[3 * n + k];
            let dd = d * d;
            o2[t] += q2 + dd;
            o3[t] += q3 + d * (3.0 * q2 + dd);
            o4[t] += p4 + 4.0 * d * q3 + dd * (6.0 * q2 + dd);
        }
    }
    let w = win as f64;
    for t in 0..n {
        dst[t] = mu[t];
        dst[n + t] = o2[t] / w;
        dst[2 * n + t] = o3[t] / w;
        dst[3 * n + t] = o4[t] / w;
    }
}

pub(super) fn kernel(
    mean: &[f64],
    c2: &[f64],
    c3: &[f64],
    c4: &[f64],
    height: usize,
    width: usize,
    win: usize,
    axis: usize,
    out: &mut [f64],
) {
    let hw = height * width;
    let n = if axis == 0 { height } else { width };
    let lines = if axis == 0 { width } else { height };
    let mut src = vec![0.0; 4 * n];
    let mut dst = vec![0.0; 4 * n];
    let at: Vec<usize> = (0..n + win)
        .map(|i| sym(i as isize - (win / 2) as isize, n))
        .collect();
    for l in 0..lines {
        for t in 0..n {
            let (r, c) = if axis == 0 { (t, l) } else { (l, t) };
            let p = r * width + c;
            src[t] = mean[p];
            src[n + t] = c2[p];
            src[2 * n + t] = c3[p];
            src[3 * n + t] = c4[p];
        }
        merge_line(&src, &mut dst, n, win, &at);
        for t in 0..n {
            let (r, c) = if axis == 0 { (t, l) } else { (l, t) };
            let p = r * width + c;
            out[p] = dst[t];
            out[hw + p] = dst[n + t];
            out[2 * hw + p] = dst[2 * n + t];
            out[3 * hw + p] = dst[3 * n + t];
        }
    }
}
