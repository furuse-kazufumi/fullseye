//! `fit_primitives_ext._axial_radial`: the place along an axis and the distance from it.

/// `points`: x, y, z of each point; `out`: all places, then all distances.
pub(super) fn kernel(points: &[f64], v: &[f64], d: &[f64], out: &mut [f64]) {
    let (along, away) = out.split_at_mut(points.len() / 3);
    for ((p, a), r) in points.chunks_exact(3).zip(along).zip(away) {
        let w = [p[0] - v[0], p[1] - v[1], p[2] - v[2]];
        *a = w[0] * d[0] + w[1] * d[1] + w[2] * d[2];
        let q = [w[0] - *a * d[0], w[1] - *a * d[1], w[2] - *a * d[2]];
        *r = (q[0] * q[0] + q[1] * q[1] + q[2] * q[2]).sqrt();
    }
}
