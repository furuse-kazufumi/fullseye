//! Triangles to a depth picture: the loop of `render3d._raster_all`.

use crate::Error;

const NEAR_EPS: f64 = 1e-9;
const DET_EPS: f64 = 1e-12;
const BARY_EPS: f64 = 1e-9;
/// Pixels between two questions to the caller whether to go on.
const PIXELS_PER_CHECK: usize = 1 << 24;

/// What the triangles are made of. `vertices` numbers in `u`, `v`, `depth`;
/// three numbers per triangle in `faces` and `normals`.
pub struct Mesh<'a> {
    /// Three vertex indices per triangle.
    pub faces: &'a [i64],
    /// Column of every vertex on the picture, in pixels.
    pub u: &'a [f64],
    /// Row of every vertex on the picture, in pixels.
    pub v: &'a [f64],
    /// Distance of every vertex in front of the camera.
    pub depth: &'a [f64],
    /// Normal of every triangle.
    pub normals: &'a [f64],
}

/// The pictures that are drawn into, `width * height` pixels, row by row.
pub struct Target<'a> {
    /// Columns.
    pub width: usize,
    /// Rows.
    pub height: usize,
    /// Nearest depth so far; a triangle must be strictly nearer to replace it.
    pub depth: &'a mut [f64],
    /// Set to 1 where a triangle was drawn.
    pub silhouette: &'a mut [f64],
    /// Normal of the triangle, three values per pixel.
    pub normals: &'a mut [f64],
    /// Index of the triangle, and its three perspective-correct vertex weights per pixel.
    pub attributes: Option<(&'a mut [i64], &'a mut [f64])>,
}

/// `numpy.nanmin` / `nanmax` of three values: NaN only if all are NaN.
fn low(a: [f64; 3]) -> f64 {
    a[0].min(a[1]).min(a[2])
}
fn high(a: [f64; 3]) -> f64 {
    a[0].max(a[1]).max(a[2])
}

/// Draws every triangle in the order of `faces`.
///
/// Pixel centres are at whole coordinates. A triangle with a vertex at or behind the
/// camera, or with no area on the picture, is left out. On equal depth the first
/// triangle stays. `go_on` is asked now and then; `false` ends the work with
/// [`Error::Stopped`].
pub fn rasterise(
    mesh: &Mesh,
    target: &mut Target,
    go_on: &mut dyn FnMut() -> bool,
) -> Result<(), Error> {
    let (w, h) = (target.width, target.height);
    let pixels = w
        .checked_mul(h)
        .filter(|n| *n <= isize::MAX as usize / 32)
        .ok_or(Error::Length)?;
    let vertices = mesh.u.len();
    let fits = mesh.v.len() == vertices
        && mesh.depth.len() == vertices
        && mesh.faces.len().is_multiple_of(3)
        && mesh.normals.len() == mesh.faces.len()
        && target.depth.len() == pixels
        && target.silhouette.len() == pixels
        && target.normals.len() == 3 * pixels
        && target
            .attributes
            .as_ref()
            .is_none_or(|(f, b)| f.len() == pixels && b.len() == 3 * pixels);
    if !fits {
        return Err(Error::Length);
    }
    if mesh
        .faces
        .iter()
        .any(|&i| i < 0 || i as u64 >= vertices as u64)
    {
        return Err(Error::Index);
    }
    if pixels == 0 {
        return Ok(());
    }
    let (right, bottom) = ((w - 1) as f64, (h - 1) as f64);
    let mut since_check = 0;
    for (t, (face, normal)) in mesh
        .faces
        .chunks_exact(3)
        .zip(mesh.normals.chunks_exact(3))
        .enumerate()
    {
        let corner = |table: &[f64]| {
            [
                table[face[0] as usize],
                table[face[1] as usize],
                table[face[2] as usize],
            ]
        };
        let d = corner(mesh.depth);
        if !(d[0] > NEAR_EPS && d[1] > NEAR_EPS && d[2] > NEAR_EPS) {
            continue;
        }
        let (u, v) = (corner(mesh.u), corner(mesh.v));
        let bounds = [
            low(u).floor(),
            high(u).ceil(),
            low(v).floor(),
            high(v).ceil(),
        ];
        let denominator = (v[1] - v[2]) * (u[0] - u[2]) + (u[2] - u[1]) * (v[0] - v[2]);
        if bounds.iter().any(|x| !x.is_finite())
            || !denominator.is_finite()
            || denominator.abs() < DET_EPS
        {
            continue;
        }
        // Left of or above the picture the last column or row is -1 and nothing is left.
        let (c0, c1) = (bounds[0].clamp(0.0, right), bounds[1].clamp(-1.0, right));
        let (r0, r1) = (bounds[2].clamp(0.0, bottom), bounds[3].clamp(-1.0, bottom));
        if c0 > c1 || r0 > r1 {
            continue;
        }
        let (c0, c1, r0, r1) = (c0 as usize, c1 as usize, r0 as usize, r1 as usize);
        let inverse = 1.0 / denominator;
        let (a0, b0) = (v[1] - v[2], u[2] - u[1]);
        let (a1, b1) = (v[2] - v[0], u[0] - u[2]);
        for r in r0..=r1 {
            since_check += c1 - c0 + 1;
            if since_check >= PIXELS_PER_CHECK {
                since_check = 0;
                if !go_on() {
                    return Err(Error::Stopped);
                }
            }
            let down = r as f64 - v[2];
            let (row0, row1) = (b0 * down, b1 * down);
            for c in c0..=c1 {
                let across = c as f64 - u[2];
                let l0 = (a0 * across + row0) * inverse;
                let l1 = (a1 * across + row1) * inverse;
                let l2 = 1.0 - l0 - l1;
                if !(l0 >= -BARY_EPS && l1 >= -BARY_EPS && l2 >= -BARY_EPS) {
                    continue;
                }
                let z = 1.0 / (l0 / d[0] + l1 / d[1] + l2 / d[2]);
                let p = r * w + c;
                let nearer = z < target.depth[p]; // false for a NaN in the picture
                if !z.is_finite() || !nearer {
                    continue;
                }
                target.depth[p] = z;
                target.silhouette[p] = 1.0;
                target.normals[3 * p..3 * p + 3].copy_from_slice(normal);
                if let Some((index, weights)) = target.attributes.as_mut() {
                    index[p] = t as i64;
                    weights[3 * p..3 * p + 3].copy_from_slice(&[
                        l0 * z / d[0],
                        l1 * z / d[1],
                        l2 * z / d[2],
                    ]);
                }
            }
        }
    }
    Ok(())
}
