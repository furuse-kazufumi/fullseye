//! `matching3d._descriptors`.

/// Descriptors of the keypoints.
///
/// `kps` holds (row, column) pairs. A point is kept when its patch fits inside the
/// picture, i.e. `h <= r < height - h` and `h <= c < width - h` with `h = patch / 2`.
/// For every kept point the (2h+1) x (2h+1) patch is written row by row, standardised
/// as `(p - mean) / (std + 1e-9)` (std with ddof = 0, i.e. divided by the number of
/// values). `out` receives the number of kept points, then the descriptors, then -9.0.
pub(super) fn kernel(
    im: &[f64],
    height: usize,
    width: usize,
    kps: &[i64],
    patch: usize,
    out: &mut [f64],
) -> bool {
    let h = (patch / 2) as i64;
    let side = (2 * h + 1) as usize; // side length of the patch actually read
    let n = side * side; // number of values per descriptor
    let hh = height as i64;
    let ww = width as i64;

    let mut buf = vec![0.0f64; n];
    let mut count: i64 = 0;
    let mut pos: usize = 1; // out[0] holds the number of kept points
    let np = kps.len() / 2;

    for i in 0..np {
        let r = kps[2 * i];
        let c = kps[2 * i + 1];
        if h <= r && r < hh - h && h <= c && c < ww - h {
            let r0 = (r - h) as usize;
            let c0 = (c - h) as usize;

            // gather the patch and its sum in one pass
            let mut sum = 0.0;
            for dr in 0..side {
                let base = (r0 + dr) * width + c0;
                let row = dr * side;
                for dc in 0..side {
                    let v = im[base + dc];
                    buf[row + dc] = v;
                    sum += v;
                }
            }

            let mean = sum / n as f64;

            let mut var = 0.0;
            for k in 0..n {
                let d = buf[k] - mean;
                var += d * d;
            }
            if (var / n as f64).sqrt() <= 1e-5 * mean.abs() {
                // nearly without contrast: rounding decides the answer
                return false;
            }
            let denom = (var / n as f64).sqrt() + 1e-9;

            for k in 0..n {
                if pos < out.len() {
                    out[pos] = (buf[k] - mean) / denom;
                    pos += 1;
                }
            }
            count += 1;
        }
    }

    let mut i = pos;
    while i < out.len() {
        out[i] = -9.0;
        i += 1;
    }
    if !out.is_empty() {
        out[0] = count as f64;
    }
    true
}
