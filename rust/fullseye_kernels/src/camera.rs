//! The camera model of `calib_lm`: projection with its derivatives, removal of the lens
//! distortion, and the residuals of a calibration with their Jacobian.

use crate::Error;

const POINTS_PER_CHECK: usize = 1 << 16;

/// Camera with the Brown-Conrady lens model.
#[derive(Clone, Copy, Debug)]
pub struct Camera {
    /// Focal lengths, principal point and skew in pixels: fx, fy, cx, cy, skew.
    pub intrinsics: [f64; 5],
    /// Lens distortion: k1, k2, p1, p2, k3.
    pub distortion: [f64; 5],
}

/// Derivatives of one projected point; the rows are u and v.
#[derive(Clone, Copy, Debug)]
pub struct Derivatives {
    /// By fx, fy, cx, cy and skew.
    pub intrinsics: [[f64; 5]; 2],
    /// By k1, k2, p1, p2 and k3.
    pub distortion: [[f64; 5]; 2],
    /// By the point in the camera frame.
    pub point: [[f64; 3]; 2],
}

impl Camera {
    /// The radial factor and the distorted normalised position of (x, y).
    fn distort(&self, x: f64, y: f64) -> (f64, f64, f64, f64) {
        let [k1, k2, p1, p2, k3] = self.distortion;
        let r2 = x * x + y * y;
        let rad = 1.0 + k1 * r2 + k2 * (r2 * r2) + k3 * (r2 * r2 * r2);
        let xd = x * rad + 2.0 * p1 * x * y + p2 * (r2 + 2.0 * x * x);
        let yd = y * rad + p1 * (r2 + 2.0 * y * y) + 2.0 * p2 * x * y;
        (r2, rad, xd, yd)
    }

    /// Pixel (u, v) of a point in the camera frame.
    pub fn project(&self, p: [f64; 3]) -> [f64; 2] {
        let [fx, fy, cx, cy, skew] = self.intrinsics;
        let (_, _, xd, yd) = self.distort(p[0] / p[2], p[1] / p[2]);
        [fx * xd + skew * yd + cx, fy * yd + cy]
    }

    /// Pixel of a point in the camera frame, with the derivatives.
    pub fn project_with_derivatives(&self, p: [f64; 3]) -> ([f64; 2], Derivatives) {
        let [fx, fy, cx, cy, skew] = self.intrinsics;
        let [k1, k2, p1, p2, k3] = self.distortion;
        let z = p[2];
        let (x, y) = (p[0] / z, p[1] / z);
        let (r2, rad, xd, yd) = self.distort(x, y);
        let (r4, r6) = (r2 * r2, r2 * r2 * r2);
        let dxd = [x * r2, x * r4, 2.0 * x * y, r2 + 2.0 * x * x, x * r6];
        let dyd = [y * r2, y * r4, r2 + 2.0 * y * y, 2.0 * x * y, y * r6];
        let rp = k1 + 2.0 * k2 * r2 + 3.0 * k3 * r4;
        let dxx = rad + 2.0 * x * x * rp + 2.0 * p1 * y + 6.0 * p2 * x;
        let dxy = 2.0 * x * y * rp + 2.0 * p1 * x + 2.0 * p2 * y;
        let dyy = rad + 2.0 * y * y * rp + 6.0 * p1 * y + 2.0 * p2 * x;
        let row = |a: f64, b: f64| [a / z, b / z, -(a * p[0] + b * p[1]) / (z * z)];
        let derivatives = Derivatives {
            intrinsics: [[xd, 0.0, 1.0, 0.0, yd], [0.0, yd, 0.0, 1.0, 0.0]],
            distortion: [
                [0, 1, 2, 3, 4].map(|i| fx * dxd[i] + skew * dyd[i]),
                dyd.map(|d| fy * d),
            ],
            point: [
                row(fx * dxx + skew * dxy, fx * dxy + skew * dyy),
                row(fy * dxy, fy * dyy),
            ],
        };
        ([fx * xd + skew * yd + cx, fy * yd + cy], derivatives)
    }
}

/// Where the derivatives of [`project`] go.
pub struct Jacobians<'a> {
    /// `2 * intrinsic_count` values per point.
    pub intrinsics: &'a mut [f64],
    /// 10 values per point.
    pub distortion: &'a mut [f64],
    /// 6 values per point.
    pub point: &'a mut [f64],
    /// 4, or 5 with the skew.
    pub intrinsic_count: usize,
}

/// Projects `points` (x, y, z each) into `uv` (two values each).
///
/// [`Error::Number`] means a pixel or derivative that is not finite.
pub fn project(
    camera: &Camera,
    points: &[f64],
    uv: &mut [f64],
    jacobians: Option<Jacobians>,
) -> Result<(), Error> {
    let n = points.len() / 3;
    if points.len() != 3 * n || uv.len() != 2 * n {
        return Err(Error::Length);
    }
    let mut finite = true;
    let points = points.chunks_exact(3).map(|p| [p[0], p[1], p[2]]);
    match jacobians {
        None => {
            for (p, out) in points.zip(uv.chunks_exact_mut(2)) {
                out.copy_from_slice(&camera.project(p));
            }
        }
        Some(j) => {
            let m = j.intrinsic_count;
            if !(m == 4 || m == 5)
                || j.intrinsics.len() != 2 * m * n
                || j.distortion.len() != 10 * n
                || j.point.len() != 6 * n
            {
                return Err(Error::Length);
            }
            for (i, (p, out)) in points.zip(uv.chunks_exact_mut(2)).enumerate() {
                let (pixel, d) = camera.project_with_derivatives(p);
                out.copy_from_slice(&pixel);
                for k in 0..2 {
                    let at = 2 * i + k;
                    j.intrinsics[at * m..(at + 1) * m].copy_from_slice(&d.intrinsics[k][..m]);
                    j.distortion[at * 5..(at + 1) * 5].copy_from_slice(&d.distortion[k]);
                    j.point[at * 3..(at + 1) * 3].copy_from_slice(&d.point[k]);
                    finite &= d.distortion[k]
                        .iter()
                        .chain(&d.point[k])
                        .all(|x| x.is_finite());
                }
            }
        }
    }
    finite &= uv.iter().all(|x| x.is_finite());
    if finite {
        Ok(())
    } else {
        Err(Error::Number)
    }
}

/// Removes the lens distortion from normalised positions by `iterations` fixed-point steps.
///
/// [`Error::Number`] means a position that is not finite.
pub fn undistort(
    distortion: &[f64; 5],
    iterations: usize,
    (xd, yd): (&[f64], &[f64]),
    (x, y): (&mut [f64], &mut [f64]),
    go_on: &mut dyn FnMut() -> bool,
) -> Result<(), Error> {
    let n = xd.len();
    if yd.len() != n || x.len() != n || y.len() != n {
        return Err(Error::Length);
    }
    let [k1, k2, p1, p2, k3] = *distortion;
    for i in 0..n {
        if i % POINTS_PER_CHECK == POINTS_PER_CHECK - 1 && !go_on() {
            return Err(Error::Stopped);
        }
        let (mut a, mut b) = (xd[i], yd[i]);
        for _ in 0..iterations {
            let r2 = a * a + b * b;
            let rad = 1.0 + k1 * r2 + k2 * (r2 * r2) + k3 * (r2 * r2 * r2);
            let dx = 2.0 * p1 * a * b + p2 * (r2 + 2.0 * a * a);
            let dy = p1 * (r2 + 2.0 * b * b) + 2.0 * p2 * a * b;
            let next = ((xd[i] - dx) / rad, (yd[i] - dy) / rad);
            if next == (a, b) {
                break; // every further step gives the same
            }
            (a, b) = next;
        }
        if !(a.is_finite() && b.is_finite()) {
            return Err(Error::Number);
        }
        (x[i], y[i]) = (a, b);
    }
    Ok(())
}

/// A rotation (row by row) and a translation.
#[derive(Clone, Copy, Debug)]
pub struct Pose {
    /// Rotation matrix.
    pub r: [f64; 9],
    /// Translation.
    pub t: [f64; 3],
}

impl Pose {
    fn turn(&self, p: [f64; 3]) -> [f64; 3] {
        let r = &self.r;
        [0, 3, 6].map(|k| p[0] * r[k] + p[1] * r[k + 1] + p[2] * r[k + 2])
    }
    fn shift(&self, p: [f64; 3]) -> [f64; 3] {
        [p[0] + self.t[0], p[1] + self.t[1], p[2] + self.t[2]]
    }
}

/// A calibration with one or two cameras and a board seen in every pose by every camera.
pub struct Calibration<'a> {
    /// Points of the board, three values each.
    pub board: &'a [f64],
    /// Observed pixels: camera, pose, point, (u, v).
    pub seen: &'a [f64],
    /// One or two cameras.
    pub cameras: &'a [Camera],
    /// Board to first camera.
    pub poses: &'a [Pose],
    /// First to second camera.
    pub relative: Option<Pose>,
    /// Which distortion coefficients are free, as indices.
    pub free: &'a [usize],
    /// The cameras are fixed; only poses are free.
    pub fixed_cameras: bool,
}

impl Calibration<'_> {
    /// Number of free parameters: per camera fx, fy, cx, cy and the free distortion, then six
    /// per pose, then six for the relative pose.
    pub fn parameters(&self) -> usize {
        self.cameras.len() * self.per_camera()
            + 6 * (self.poses.len() + usize::from(self.relative.is_some()))
    }

    fn per_camera(&self) -> usize {
        if self.fixed_cameras {
            0
        } else {
            4 + self.free.len()
        }
    }

    /// Writes the residuals (as many as `seen`) and, if wanted, the Jacobian row by row.
    ///
    /// [`Error::Number`] means a point that is not in front of a camera, or a residual that is not finite.
    pub fn residuals(
        &self,
        r: &mut [f64],
        mut jacobian: Option<&mut [f64]>,
        go_on: &mut dyn FnMut() -> bool,
    ) -> Result<(), Error> {
        let n = self.board.len() / 3;
        let (width, per_camera, cameras) =
            (self.parameters(), self.per_camera(), self.cameras.len());
        let views = cameras.checked_mul(self.poses.len()).ok_or(Error::Length)?;
        let rows = views.checked_mul(2 * n).ok_or(Error::Length)?;
        let cells = rows.checked_mul(width).ok_or(Error::Length)?;
        if self.board.len() != 3 * n
            || self.seen.len() != rows
            || r.len() != rows
            || jacobian.as_ref().is_some_and(|j| j.len() != cells)
            || cameras > 2
            || (cameras == 2 && self.relative.is_none())
        {
            return Err(Error::Length);
        }
        if self.free.iter().any(|&k| k >= 5) {
            return Err(Error::Index);
        }
        if let Some(j) = jacobian.as_deref_mut() {
            j.fill(0.0);
        }
        let mut row = 0;
        for (c, camera) in self.cameras.iter().enumerate() {
            let relative = if c == 1 { self.relative } else { None };
            for (i, pose) in self.poses.iter().enumerate() {
                if !go_on() {
                    return Err(Error::Stopped);
                }
                for p in self.board.chunks_exact(3) {
                    let turned = pose.turn([p[0], p[1], p[2]]);
                    let first = pose.shift(turned);
                    let second = relative.map(|rel| rel.turn(first));
                    let here = match (relative, second) {
                        (Some(rel), Some(q)) => rel.shift(q),
                        _ => first,
                    };
                    if here[2].is_nan() || here[2] <= 0.0 {
                        return Err(Error::Number);
                    }
                    let Some(j) = jacobian.as_deref_mut() else {
                        let uv = camera.project(here);
                        r[row] = uv[0] - self.seen[row];
                        r[row + 1] = uv[1] - self.seen[row + 1];
                        row += 2;
                        continue;
                    };
                    let (uv, d) = camera.project_with_derivatives(here);
                    for (k, pixel) in uv.iter().enumerate() {
                        r[row] = pixel - self.seen[row];
                        let line = &mut j[row * width..(row + 1) * width];
                        if per_camera > 0 {
                            let own = &mut line[c * per_camera..(c + 1) * per_camera];
                            own[..4].copy_from_slice(&d.intrinsics[k][..4]);
                            for (o, &f) in own[4..].iter_mut().zip(self.free) {
                                *o = d.distortion[k][f];
                            }
                        }
                        let by_point = d.point[k];
                        // The row times the rotation of the second camera.
                        let by_first = match relative {
                            Some(rel) => [0, 1, 2].map(|m| {
                                by_point[0] * rel.r[m]
                                    + by_point[1] * rel.r[3 + m]
                                    + by_point[2] * rel.r[6 + m]
                            }),
                            None => by_point,
                        };
                        let at = cameras * per_camera + 6 * i;
                        line[at..at + 3].copy_from_slice(&by_turn(by_first, turned));
                        line[at + 3..at + 6].copy_from_slice(&by_first);
                        if let Some(q) = second {
                            let at = cameras * per_camera + 6 * self.poses.len();
                            line[at..at + 3].copy_from_slice(&by_turn(by_point, q));
                            line[at + 3..at + 6].copy_from_slice(&by_point);
                        }
                        row += 1;
                    }
                }
            }
        }
        let finite = |a: &[f64]| a.iter().all(|x| x.is_finite());
        if finite(r) && jacobian.is_none_or(|j| finite(j)) {
            Ok(())
        } else {
            Err(Error::Number)
        }
    }
}

/// Derivative by a small rotation in front of the turned point `q`: `-j [q]x`.
fn by_turn(j: [f64; 3], q: [f64; 3]) -> [f64; 3] {
    [
        j[2] * q[1] - j[1] * q[2],
        j[0] * q[2] - j[2] * q[0],
        j[1] * q[0] - j[0] * q[1],
    ]
}
