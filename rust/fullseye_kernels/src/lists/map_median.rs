//! `shapefeat._points_blur`.

/// `np.median`: the middle value, or the mean of the two middle ones.
fn median(v: &mut [f64]) -> f64 {
    v.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let n = v.len();
    if !n.is_multiple_of(2) {
        v[n / 2]
    } else {
        (v[n / 2 - 1] + v[n / 2]) / 2.0
    }
}

/// Median of the blur map over the 3x3 neighbourhood of every point.
///
/// `map` is the blur map (`height * width`, row by row), `points` holds the x, y
/// coordinates of the points, `blur` is the fallback used when fewer than eight
/// finite values survive.
pub(super) fn kernel(
    map: &[f64],
    height: usize,
    width: usize,
    points: &[f64],
    blur: f64,
    out: &mut [f64],
) {
    let w = width as f64;
    let h = height as f64;
    let n = points.len() / 2;
    let mut vals: Vec<f64> = Vec::with_capacity(9 * n);
    for i in 0..n {
        // B = np.rint(B).astype(int): the coordinates are rounded, halves to even.
        let bx = points[2 * i].round_ties_even();
        let by = points[2 * i + 1].round_ties_even();
        for dy in -1i32..=1 {
            let y = by + dy as f64;
            if y < 0.0 || y >= h {
                continue;
            }
            for dx in -1i32..=1 {
                let x = bx + dx as f64;
                if x >= 0.0 && x < w {
                    let v = map[(y as usize) * width + x as usize];
                    if v.is_finite() {
                        vals.push(v);
                    }
                }
            }
        }
    }
    let result = if vals.len() >= 8 {
        median(&mut vals)
    } else {
        blur
    };
    for o in out.iter_mut() {
        *o = result;
    }
}
