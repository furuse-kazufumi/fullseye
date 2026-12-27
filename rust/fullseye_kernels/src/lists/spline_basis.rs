//! `mvtext._basis`.

/// B-spline basis matrix (Cox–de Boor recursion) evaluated at the points `u`.
///
/// `out` is filled row by row: `out[r * n + i]` is basis function `i` at `u[r]`,
/// with `n = knots.len() - degree - 1` columns.
pub(super) fn kernel(u: &[f64], knots: &[f64], degree: usize, out: &mut [f64]) {
    let m = knots.len();
    let rows = u.len();
    let wide = m - 1; // columns of the level-0 matrix
    let mut cur = vec![0.0; rows * wide];
    let mut nxt = vec![0.0; rows * wide];

    // last = np.nonzero(t[:-1] < t[1:])[0][-1]
    let mut last = 0usize;
    for i in 0..wide {
        if knots[i] < knots[i + 1] {
            last = i;
        }
    }
    let tmax = knots[m - 1];

    // Level 0: the half-open indicator of every knot span.
    for r in 0..rows {
        let x = u[r];
        let base = r * wide;
        if x >= tmax {
            for i in 0..wide {
                cur[base + i] = 0.0;
            }
            cur[base + last] = 1.0;
        } else {
            for i in 0..wide {
                cur[base + i] = if x >= knots[i] && x < knots[i + 1] {
                    1.0
                } else {
                    0.0
                };
            }
        }
    }

    // Constants of the recursion: they depend on the knots only, not on the pixel.
    let mut tl = vec![0.0; wide];
    let mut tr = vec![0.0; wide];
    let mut d1 = vec![0.0; wide];
    let mut d2 = vec![0.0; wide];

    let mut cols = wide;
    for p in 1..=degree {
        let c = cols - 1;
        for i in 0..c {
            tl[i] = knots[i];
            tr[i] = knots[i + p + 1];
            d1[i] = knots[i + p] - knots[i];
            d2[i] = knots[i + p + 1] - knots[i + 1];
        }
        for r in 0..rows {
            let x = u[r];
            let here = r * cols;
            let there = r * c;
            for i in 0..c {
                let mut v = 0.0;
                if d1[i] > 0.0 {
                    v += (x - tl[i]) / d1[i] * cur[here + i];
                }
                if d2[i] > 0.0 {
                    v += (tr[i] - x) / d2[i] * cur[here + i + 1];
                }
                nxt[there + i] = v;
            }
        }
        std::mem::swap(&mut cur, &mut nxt);
        cols = c;
    }

    // `cur` now holds the rows with stride `cols == knots.len() - degree - 1`,
    // i.e. exactly the layout of `out`.
    for (o, c) in out.iter_mut().zip(cur.iter()) {
        *o = *c;
    }
}
