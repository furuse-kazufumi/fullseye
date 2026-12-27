//! `matching._ncc_exact_windows`.

/// Normalised cross-correlation of every window listed in `coordinates` with the
/// template `t0`.
///
/// `img` holds `height * width` values row by row, so pixel (r, c) is
/// `img[r * width + c]`.  Window `i` starts at the top left pixel
/// `(coordinates[2*i], coordinates[2*i+1])` and spans `h` rows and `w` columns;
/// its values are read row-major, exactly like `t0`.  `out[i]` receives the NCC
/// of that window (0.0 when the window is constant, i.e. max == min).
pub(super) fn kernel(
    img: &[f64],
    height: usize,
    width: usize,
    t0: &[f64],
    h: usize,
    w: usize,
    coordinates: &[i64],
    out: &mut [f64],
) -> bool {
    let _ = height; // rows are reached through `width`, so `height` is not needed
    let n = coordinates.len() / 2;
    let area = h * w;
    // 8.0 * np.finfo(np.float64).eps
    let eps8 = 8.0 * f64::EPSILON;

    // One scratch buffer for the whole call: the window is gathered once and the
    // mean, the extremes and both reductions are derived from that single pass.
    let mut work = vec![0.0; area];

    for i in 0..n {
        let r = coordinates[2 * i] as usize;
        let c = coordinates[2 * i + 1] as usize;

        // Gather the h x w window (row-major) and reduce it in the same sweep.
        let mut sum = 0.0;
        let mut hi = f64::NEG_INFINITY;
        let mut lo = f64::INFINITY;
        for dr in 0..h {
            let row = (r + dr) * width + c;
            for dc in 0..w {
                let v = img[row + dc];
                work[dr * w + dc] = v;
                sum += v;
                if v > hi {
                    hi = v;
                }
                if v < lo {
                    lo = v;
                }
            }
        }

        // work.mean(axis=1)
        let mean = sum / area as f64;
        // np.max(flat) == np.min(flat)
        let constant = hi == lo;

        // centered = work - mean, then the norm and the numerator of the ratio.
        let mut sq = 0.0;
        let mut num = 0.0;
        for k in 0..area {
            let centered = work[k] - mean;
            sq += centered * centered;
            num += centered * t0[k];
        }
        let norm = sq.sqrt();
        if !constant && norm <= 1e-5 * mean.abs() * (area as f64).sqrt() {
            // nearly without contrast: rounding decides the answer
            return false;
        }

        // np.divide(..., out=zeros, where=(norm != 0) & ~constant)
        let mut value = 0.0;
        if norm != 0.0 && !constant {
            value = num / norm;
        }
        if (value - 1.0).abs() <= eps8 {
            value = 1.0;
        }
        if (value + 1.0).abs() <= eps8 {
            value = -1.0;
        }
        out[i] = value;
    }
    true
}
