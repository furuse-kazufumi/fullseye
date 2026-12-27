//! `anomaly_patch._lbp_riu2`.

/// Index map of numpy's `reflect` padding: -1 -> 1, n -> n - 2, ...
fn mirror(i: i64, n: i64) -> i64 {
    if i < 0 {
        -i
    } else if i >= n {
        2 * (n - 1) - i
    } else {
        i
    }
}

/// Rotation-invariant uniform LBP: the number of "1" bits among the eight
/// neighbours when the pattern is uniform (at most two 0/1 transitions), else 9.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, r: usize, out: &mut [f64]) {
    let h = height as i64;
    let w = width as i64;
    // r = min(max(1, int(r)), min(h, w) - 1)
    let rr = (r as i64).max(1).min(h.min(w).max(1) - 1);

    // The eight sampling offsets, computed exactly as the Python code does.
    let mut dys = [0i64; 8];
    let mut dxs = [0i64; 8];
    for a in 0..8 {
        let ang = 2.0 * std::f64::consts::PI * (a as f64) / 8.0;
        dys[a] = (-(rr as f64) * ang.sin()).round_ties_even() as i64;
        dxs[a] = ((rr as f64) * ang.cos()).round_ties_even() as i64;
    }

    // Mirrored source row / column of every tap, computed once.
    let mut rows = vec![0i64; height * 8];
    for i in 0..height {
        for a in 0..8 {
            rows[i * 8 + a] = mirror(i as i64 + dys[a], h);
        }
    }
    let mut cols = vec![0i64; width * 8];
    for j in 0..width {
        for a in 0..8 {
            cols[j * 8 + a] = mirror(j as i64 + dxs[a], w);
        }
    }

    for i in 0..height {
        let base = i * width;
        let mut row_base = [0usize; 8];
        for a in 0..8 {
            row_base[a] = rows[i * 8 + a] as usize * width;
        }
        for j in 0..width {
            let center = im[base + j];
            let mut bits = [0i64; 8];
            let mut sum = 0i64;
            for a in 0..8 {
                let v = im[row_base[a] + cols[j * 8 + a] as usize];
                let b = if v >= center { 1 } else { 0 };
                bits[a] = b;
                sum += b;
            }
            let mut trans = 0;
            for a in 0..8 {
                if bits[a] != bits[(a + 1) % 8] {
                    trans += 1;
                }
            }
            out[base + j] = if trans <= 2 { sum as f64 } else { 9.0 };
        }
    }
}
