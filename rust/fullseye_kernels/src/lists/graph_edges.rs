//! `pose_graph.pose_graph_residuals`.

type Mat = [[f64; 3]; 3];
type Vec3 = [f64; 3];

/// `Rotation.from_rotvec(r).as_matrix()`
fn rvec_to_r(r: &[f64]) -> Mat {
    let t = (r[0] * r[0] + r[1] * r[1] + r[2] * r[2]).sqrt();
    let s = if t <= 1e-3 {
        let t2 = t * t;
        0.5 - t2 / 48.0 + t2 * t2 / 3840.0
    } else {
        (t / 2.0).sin() / t
    };
    let (x, y, z, w) = (r[0] * s, r[1] * s, r[2] * s, (t / 2.0).cos());
    [
        [
            1.0 - 2.0 * y * y - 2.0 * z * z,
            2.0 * x * y - 2.0 * w * z,
            2.0 * x * z + 2.0 * w * y,
        ],
        [
            2.0 * x * y + 2.0 * w * z,
            1.0 - 2.0 * x * x - 2.0 * z * z,
            2.0 * y * z - 2.0 * w * x,
        ],
        [
            2.0 * x * z - 2.0 * w * y,
            2.0 * y * z + 2.0 * w * x,
            1.0 - 2.0 * x * x - 2.0 * y * y,
        ],
    ]
}

/// `Rotation.from_matrix(m).as_rotvec()`
fn r_to_rvec(m: &Mat) -> Option<Vec3> {
    let (m00, m01, m02) = (m[0][0], m[0][1], m[0][2]);
    let (m10, m11, m12) = (m[1][0], m[1][1], m[1][2]);
    let (m20, m21, m22) = (m[2][0], m[2][1], m[2][2]);
    let trace = m00 + m11 + m22;
    let (mut x, mut y, mut z, mut w) = if trace > 0.0 {
        let s = (trace + 1.0).sqrt() * 2.0;
        ((m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s, 0.25 * s)
    } else if m00 > m11 && m00 > m22 {
        let s = (1.0 + m00 - m11 - m22).sqrt() * 2.0;
        (0.25 * s, (m01 + m10) / s, (m02 + m20) / s, (m21 - m12) / s)
    } else if m11 > m22 {
        let s = (1.0 + m11 - m00 - m22).sqrt() * 2.0;
        ((m01 + m10) / s, 0.25 * s, (m12 + m21) / s, (m02 - m20) / s)
    } else {
        let s = (1.0 + m22 - m00 - m11).sqrt() * 2.0;
        ((m02 + m20) / s, (m12 + m21) / s, 0.25 * s, (m10 - m01) / s)
    };
    let n = (x * x + y * y + z * z + w * w).sqrt();
    x /= n;
    y /= n;
    z /= n;
    w /= n;
    if w.abs() < 1e-9 {
        return None;
    }
    let (x, y, z, w) = if w < 0.0 {
        (-x, -y, -z, -w)
    } else {
        (x, y, z, w)
    };
    let t = 2.0 * (x * x + y * y + z * z).sqrt().atan2(w);
    let f = if t <= 1e-3 {
        let t2 = t * t;
        2.0 + t2 / 12.0 + 7.0 * t2 * t2 / 2880.0
    } else {
        t / (t / 2.0).sin()
    };
    Some([x * f, y * f, z * f])
}

/// `_invert`: the transpose and `-Rt @ t`.
fn invert(m: &Mat, t: &[f64]) -> (Mat, Vec3) {
    let rt = [
        [m[0][0], m[1][0], m[2][0]],
        [m[0][1], m[1][1], m[2][1]],
        [m[0][2], m[1][2], m[2][2]],
    ];
    let v = [-dot(&rt[0], t), -dot(&rt[1], t), -dot(&rt[2], t)];
    (rt, v)
}

/// `_compose`: `Ra @ Rb` and `Ra @ tb + ta`.
fn compose(a: &Mat, ta: &[f64], b: &Mat, tb: &[f64]) -> (Mat, Vec3) {
    let m = mul(a, b);
    let t = [
        dot(&a[0], tb) + ta[0],
        dot(&a[1], tb) + ta[1],
        dot(&a[2], tb) + ta[2],
    ];
    (m, t)
}

fn dot(a: &[f64], b: &[f64]) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

fn mul(a: &Mat, b: &Mat) -> Mat {
    let mut c = [[0.0; 3]; 3];
    for i in 0..3 {
        for j in 0..3 {
            c[i][j] = a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j];
        }
    }
    c
}

/// Six values per edge: the rotation part times `sqrt(w_rot)` and the translation
/// part times `sqrt(w_trans)` of `measured⁻¹ ∘ predicted`.
/// False when an edge is turned by half a turn: rounding decides the sign of its rotation there.
pub(super) fn kernel(
    poses: &[f64],
    first: &[i64],
    second: &[i64],
    measured: &[f64],
    weights: &[f64],
    out: &mut [f64],
) -> bool {
    for e in 0..first.len() {
        let i = first[e] as usize;
        let j = second[e] as usize;
        let ri = rvec_to_r(&poses[i * 6..i * 6 + 3]);
        let rj = rvec_to_r(&poses[j * 6..j * 6 + 3]);
        let ti = [poses[i * 6 + 3], poses[i * 6 + 4], poses[i * 6 + 5]];
        let tj = [poses[j * 6 + 3], poses[j * 6 + 4], poses[j * 6 + 5]];
        let (rii, tii) = invert(&ri, &ti);
        let (rij, tij) = compose(&rii, &tii, &rj, &tj);
        let rm = rvec_to_r(&measured[6 * e..6 * e + 3]);
        let tm = [
            measured[6 * e + 3],
            measured[6 * e + 4],
            measured[6 * e + 5],
        ];
        let (rmi, tmi) = invert(&rm, &tm);
        let (rerr, terr) = compose(&rmi, &tmi, &rij, &tij);
        let Some(rot) = r_to_rvec(&rerr) else {
            return false;
        };
        let (wr, wt) = (weights[2 * e].sqrt(), weights[2 * e + 1].sqrt());
        for k in 0..3 {
            out[6 * e + k] = rot[k] * wr;
            out[6 * e + 3 + k] = terr[k] * wt;
        }
    }
    true
}
