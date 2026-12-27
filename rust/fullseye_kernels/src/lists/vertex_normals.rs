//! `render3d._vertex_normals`.

/// Vertex normals: for every vertex the sum of the normals of all faces that use
/// it, normalised; a vertex whose sum is ~0 gets (0, 0, 1).
pub(super) fn kernel(v: &[f64], faces: &[i64], out: &mut [f64]) {
    let nvert = v.len() / 3;
    let nfaces = faces.len() / 3;
    let mut vn = vec![0.0; v.len()];
    let mut fnorm = vec![0.0; faces.len()];

    // fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    for f in 0..nfaces {
        let i0 = faces[3 * f] as usize;
        let i1 = faces[3 * f + 1] as usize;
        let i2 = faces[3 * f + 2] as usize;
        let x0 = v[3 * i0];
        let y0 = v[3 * i0 + 1];
        let z0 = v[3 * i0 + 2];
        let x1 = v[3 * i1];
        let y1 = v[3 * i1 + 1];
        let z1 = v[3 * i1 + 2];
        let x2 = v[3 * i2];
        let y2 = v[3 * i2 + 1];
        let z2 = v[3 * i2 + 2];
        let ax = x1 - x0;
        let ay = y1 - y0;
        let az = z1 - z0;
        let bx = x2 - x0;
        let by = y2 - y0;
        let bz = z2 - z0;
        fnorm[3 * f] = ay * bz - az * by;
        fnorm[3 * f + 1] = az * bx - ax * bz;
        fnorm[3 * f + 2] = ax * by - ay * bx;
    }

    // for k in range(3): np.add.at(vn, Ff[:, k], fn)
    // np.add.at accumulates in index order, so the k loop must be the outer one.
    for k in 0..3 {
        for f in 0..nfaces {
            let i = faces[3 * f + k] as usize;
            vn[3 * i] += fnorm[3 * f];
            vn[3 * i + 1] += fnorm[3 * f + 1];
            vn[3 * i + 2] += fnorm[3 * f + 2];
        }
    }

    for i in 0..nvert {
        let x = vn[3 * i];
        let y = vn[3 * i + 1];
        let z = vn[3 * i + 2];
        let n = (x * x + y * y + z * z).sqrt();
        if n > 1e-15 {
            out[3 * i] = x / n;
            out[3 * i + 1] = y / n;
            out[3 * i + 2] = z / n;
        } else {
            out[3 * i] = 0.0;
            out[3 * i + 1] = 0.0;
            out[3 * i + 2] = 1.0;
        }
    }
}
