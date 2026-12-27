//! `blob2d._monotone_chain`.

/// Convex hull of a point cloud (Andrew's monotone chain), the twin of
/// `_monotone_chain`.
///
/// `points` holds the input points as flat (x, y) pairs. `out` receives the
/// number of corners, their coordinates and -99.0 up to its end.
pub(super) fn kernel(points: &[f64], out: &mut [f64]) {
    let n = points.len() / 2;
    let mut pts: Vec<(f64, f64)> = Vec::with_capacity(n);
    for i in 0..n {
        pts.push((points[2 * i], points[2 * i + 1]));
    }
    // np.unique(axis=0): lexicographic order by (x, y), duplicates dropped.
    pts.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let mut p: Vec<(f64, f64)> = Vec::with_capacity(pts.len());
    for q in pts {
        let seen = match p.last() {
            Some(&(x, y)) => x == q.0 && y == q.1,
            None => false,
        };
        if !seen {
            p.push(q);
        }
    }

    let mut hull: Vec<(f64, f64)> = Vec::new();
    if p.len() < 3 {
        hull = p;
    } else {
        let mut lower: Vec<(f64, f64)> = Vec::new();
        half(&p, &mut lower);
        let mut upper: Vec<(f64, f64)> = Vec::new();
        let rev: Vec<(f64, f64)> = p.iter().rev().copied().collect();
        half(&rev, &mut upper);
        hull.extend_from_slice(&lower[..lower.len() - 1]);
        hull.extend_from_slice(&upper[..upper.len() - 1]);
    }

    let k = hull.len();
    if !out.is_empty() {
        out[0] = k as f64;
    }
    for i in 0..k {
        out[1 + 2 * i] = hull[i].0;
        out[2 + 2 * i] = hull[i].1;
    }
    for o in out.iter_mut().skip(1 + 2 * k) {
        *o = -99.0;
    }
}

/// One monotone chain half: append `q`, popping every non-left turn first.
fn half(seq: &[(f64, f64)], out: &mut Vec<(f64, f64)>) {
    for &q in seq {
        while out.len() >= 2 {
            let o = out[out.len() - 2];
            let t = out[out.len() - 1];
            let cross = (t.0 - o.0) * (q.1 - o.1) - (t.1 - o.1) * (q.0 - o.0);
            if cross <= 0.0 {
                out.pop();
            } else {
                break;
            }
        }
        out.push(q);
    }
}
