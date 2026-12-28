//! `ocrclassic._capsule_coverage`.

use crate::Error;

/// Coverage of the capsules on the sub-pixel grid.
///
/// `caps` holds `x0, y0, x1, y1, radius` of every capsule, `ss` is the number of
/// sub-pixels per output pixel. `out` receives `hh`, `ww`, `r0`, `c0` and then the
/// coverage of every output pixel, row by row.
pub(super) fn kernel(caps: &[f64], ss: usize, out: &mut [f64]) -> Result<(), Error> {
    let n = caps.len() / 5;
    let mut xmin = f64::INFINITY;
    let mut xmax = f64::NEG_INFINITY;
    let mut ymin = f64::INFINITY;
    let mut ymax = f64::NEG_INFINITY;
    for k in 0..n {
        let x0 = caps[5 * k];
        let y0 = caps[5 * k + 1];
        let x1 = caps[5 * k + 2];
        let y1 = caps[5 * k + 3];
        let rad = caps[5 * k + 4];
        let a = x0.min(x1) - rad;
        let b = x0.max(x1) + rad;
        let c = y0.min(y1) - rad;
        let d = y0.max(y1) + rad;
        if a < xmin {
            xmin = a;
        }
        if b > xmax {
            xmax = b;
        }
        if c < ymin {
            ymin = c;
        }
        if d > ymax {
            ymax = d;
        }
    }
    if n == 0 {
        xmin = 0.0;
        xmax = 0.0;
        ymin = 0.0;
        ymax = 0.0;
    }
    let c0 = xmin.floor() as isize - 1;
    let c1 = xmax.ceil() as isize + 1;
    let r0 = ymin.floor() as isize - 1;
    let r1 = ymax.ceil() as isize + 1;
    let hh = (r1 - r0) as usize;
    let ww = (c1 - c0) as usize;
    if out.len() != 4 + hh * ww {
        return Err(Error::Length);
    }
    let ny = hh * ss;
    let nx = ww * ss;
    let ssf = ss as f64;
    let r0f = r0 as f64;
    let c0f = c0 as f64;
    // sample coordinates of the sub-pixel grid, computed once
    let mut ys = vec![0.0; ny];
    for i in 0..ny {
        ys[i] = r0f + (i as f64 + 0.5) / ssf;
    }
    let mut xs = vec![0.0; nx];
    for j in 0..nx {
        xs[j] = c0f + (j as f64 + 0.5) / ssf;
    }
    let mut mask = vec![false; ny * nx];
    for k in 0..n {
        let x0 = caps[5 * k];
        let y0 = caps[5 * k + 1];
        let x1 = caps[5 * k + 2];
        let y1 = caps[5 * k + 3];
        let rad = caps[5 * k + 4];
        let ia = (((y0.min(y1) - rad - r0f) * ssf).floor() as isize).max(0);
        let ib = (((y0.max(y1) + rad - r0f) * ssf).ceil() as isize + 1).min(ny as isize);
        let ja = (((x0.min(x1) - rad - c0f) * ssf).floor() as isize).max(0);
        let jb = (((x0.max(x1) + rad - c0f) * ssf).ceil() as isize + 1).min(nx as isize);
        if ia >= ib || ja >= jb {
            continue;
        }
        let ia = ia as usize;
        let ib = ib as usize;
        let ja = ja as usize;
        let jb = jb as usize;
        let dx = x1 - x0;
        let dy = y1 - y0;
        let l2 = dx * dx + dy * dy;
        let rr = rad * rad;
        if l2 <= 1e-12 {
            for i in ia..ib {
                let ey = ys[i] - y0;
                let base = ey * ey;
                let row = i * nx;
                for j in ja..jb {
                    let ex = xs[j] - x0;
                    if ex * ex + base < rr {
                        mask[row + j] = true;
                    }
                }
            }
        } else {
            for i in ia..ib {
                let yy = ys[i];
                let ey = yy - y0;
                let row = i * nx;
                for j in ja..jb {
                    let xx = xs[j];
                    let t = (((xx - x0) * dx + ey * dy) / l2).clamp(0.0, 1.0);
                    let ax = xx - (x0 + t * dx);
                    let ay = yy - (y0 + t * dy);
                    if ax * ax + ay * ay < rr {
                        mask[row + j] = true;
                    }
                }
            }
        }
    }
    // mean of every ss x ss block
    let denom = (ss * ss) as f64;
    for r in 0..hh {
        for c in 0..ww {
            let mut count = 0usize;
            for a in 0..ss {
                let base = (r * ss + a) * nx + c * ss;
                for b in 0..ss {
                    if mask[base + b] {
                        count += 1;
                    }
                }
            }
            out[4 + r * ww + c] = count as f64 / denom;
        }
    }
    out[0] = hh as f64;
    out[1] = ww as f64;
    out[2] = r0f;
    out[3] = c0f;
    Ok(())
}
