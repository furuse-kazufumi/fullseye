//! `occupancy.query_distance`.

use crate::Error;

/// Sample a scalar field given on a regular grid at arbitrary world points.
///
/// `grid` holds `res[0] * res[1] * res[2]` values, last axis running fastest;
/// `bounds` holds xmin, xmax, ymin, ymax, zmin, zmax; `points` holds x, y, z of
/// every query point; `out` receives one value per point. `nearest` picks the
/// closest node, otherwise the trilinear interpolation of the surrounding box.
pub(super) fn kernel(
    grid: &[f64],
    bounds: &[f64],
    res: &[i64],
    points: &[f64],
    nearest: bool,
    out: &mut [f64],
) -> Result<(), Error> {
    let n = [res[0], res[1], res[2]];
    let hi = [res[0] - 1, res[1] - 1, res[2] - 1];
    let lo = [bounds[0], bounds[2], bounds[4]];
    let span = [
        bounds[1] - bounds[0],
        bounds[3] - bounds[2],
        bounds[5] - bounds[4],
    ];
    let m = points.len() / 3;
    for q in 0..m {
        // c = (Q - lo) / span * r - 0.5, axis by axis, same order of operations.
        let mut c = [0.0f64; 3];
        for a in 0..3 {
            c[a] = (points[3 * q + a] - lo[a]) / span[a] * n[a] as f64 - 0.5;
        }
        if !c.iter().all(|x| x.abs() < 9e15) {
            return Err(Error::Number); // the casts of numpy and Rust differ out there
        }
        if nearest {
            let mut idx = [0i64; 3];
            for a in 0..3 {
                let v = c[a].round_ties_even() as i64;
                idx[a] = if v < 0 {
                    0
                } else if v > hi[a] {
                    hi[a]
                } else {
                    v
                };
            }
            let flat = idx[0] * n[1] * n[2] + idx[1] * n[2] + idx[2];
            out[q] = grid[flat as usize];
        } else {
            // ix[axis] = (clip(c0, 0, hi), clip(c0 + 1, 0, hi)), wt[axis] = (1 - t, t)
            let mut ix = [[0i64; 2]; 3];
            let mut wt = [[0.0f64; 2]; 3];
            for a in 0..3 {
                let f = c[a].floor();
                let base = f as i64;
                let t = c[a] - f;
                ix[a][0] = if base < 0 {
                    0
                } else if base > hi[a] {
                    hi[a]
                } else {
                    base
                };
                ix[a][1] = if base + 1 < 0 {
                    0
                } else if base + 1 > hi[a] {
                    hi[a]
                } else {
                    base + 1
                };
                wt[a][0] = 1.0 - t;
                wt[a][1] = t;
            }
            let mut block = 0.0;
            for dx in 0..2 {
                for dy in 0..2 {
                    for dz in 0..2 {
                        let flat = ix[0][dx] * n[1] * n[2] + ix[1][dy] * n[2] + ix[2][dz];
                        let v = grid[flat as usize];
                        block += wt[0][dx] * wt[1][dy] * wt[2][dz] * v;
                    }
                }
            }
            out[q] = block;
        }
    }
    Ok(())
}
