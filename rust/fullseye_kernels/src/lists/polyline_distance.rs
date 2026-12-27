//! `shapefeat._dist_to_polyline`.

/// Distance from every point of `q` to the polyline given by the points of `b`.
///
/// `q` and `b` hold points as (x, y) pairs, one point after the other; `out`
/// receives one value per point of `q`: the smallest distance to any of the
/// segments `B[i] -> B[i+1]`.
pub(super) fn kernel(q: &[f64], b: &[f64], out: &mut [f64]) {
    // A = B[:-1], D = B[1:] - B[:-1], L2 = max(sum(D*D), 1e-18): once per segment.
    // A polyline of n points has n - 1 segments.
    let nseg = (b.len() / 2).saturating_sub(1);
    let mut ax: Vec<f64> = Vec::with_capacity(nseg);
    let mut ay: Vec<f64> = Vec::with_capacity(nseg);
    let mut dx: Vec<f64> = Vec::with_capacity(nseg);
    let mut dy: Vec<f64> = Vec::with_capacity(nseg);
    let mut l2: Vec<f64> = Vec::with_capacity(nseg);
    for i in 0..nseg {
        let x0 = b[2 * i];
        let y0 = b[2 * i + 1];
        let x1 = b[2 * i + 2];
        let y1 = b[2 * i + 3];
        let ex = x1 - x0;
        let ey = y1 - y0;
        ax.push(x0);
        ay.push(y0);
        dx.push(ex);
        dy.push(ey);
        l2.push((ex * ex + ey * ey).max(1e-18));
    }

    let nq = q.len() / 2;
    for k in 0..nq {
        let qx = q[2 * k];
        let qy = q[2 * k + 1];
        let mut best = f64::INFINITY;
        for i in 0..nseg {
            let rx = qx - ax[i];
            let ry = qy - ay[i];
            // t = clip(sum((q - A) * D) / L2, 0.0, 1.0)
            let mut t = (rx * dx[i] + ry * dy[i]) / l2[i];
            t = t.clamp(0.0, 1.0);
            // q - A - t * D, then hypot of the two components
            let px = rx - t * dx[i];
            let py = ry - t * dy[i];
            let d = px.hypot(py);
            if d < best {
                best = d;
            }
        }
        out[k] = best;
    }
}
