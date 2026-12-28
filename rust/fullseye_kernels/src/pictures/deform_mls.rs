//! `backends_deform.deform_mls`.

use super::ndimage::*;

const CHUNK: usize = 32768;
const GRID: usize = 5;
const EPS: f64 = 1e-8;
const DET: f64 = 1e-12;
const TWO_PI: f64 = 2.0 * std::f64::consts::PI;

/// Moving-least-squares warp of a picture in 0..1, resampled bilinearly (reflect border).
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    let (h, w) = (height, width);
    let a = a.clamp(0.0, 1.0);
    let b = b.clamp(0.0, 1.0);
    if h < 2 || w < 2 {
        for (o, x) in out.iter_mut().zip(im.iter()) {
            *o = x.max(0.0).min(1.0);
        }
        return;
    }
    // _grid_points: linspace rows and columns of the GRID x GRID control grid.
    let n = GRID;
    let np = n * n;
    let mut py = vec![0.0; n];
    let mut px = vec![0.0; n];
    let sy = (h - 1) as f64 / (n - 1) as f64;
    let sx = (w - 1) as f64 / (n - 1) as f64;
    for i in 0..n {
        py[i] = sy * i as f64;
        px[i] = sx * i as f64;
    }
    py[n - 1] = (h - 1) as f64;
    px[n - 1] = (w - 1) as f64;
    let amp = 0.12 * a * (h.min(w)) as f64;
    let alpha = 0.5 + 1.5 * b;
    // q[:,0] = p_row + amp*sin(2*pi*p_col/(w-1)), q[:,1] = p_col + amp*cos(2*pi*p_row/(h-1))
    let mut p_y = vec![0.0; np];
    let mut p_x = vec![0.0; np];
    let mut q_y = vec![0.0; np];
    let mut q_x = vec![0.0; np];
    for i in 0..n {
        let cy = amp * (TWO_PI * (py[i] / (h - 1) as f64)).cos();
        for j in 0..n {
            let cx = amp * (TWO_PI * (px[j] / (w - 1) as f64)).sin();
            p_y[i * n + j] = py[i];
            p_x[i * n + j] = px[j];
            q_y[i * n + j] = py[i] + cx;
            q_x[i * n + j] = px[j] + cy;
        }
    }
    let total = h * w;
    let mut wt = [0.0; GRID * GRID];
    for s in (0..total).step_by(CHUNK) {
        let m = CHUNK.min(total - s);
        for t in 0..m {
            let idx = s + t;
            let (ry, rx) = ((idx / w) as f64, (idx % w) as f64);
            let mut sw = 0.0;
            for i in 0..np {
                let dy = ry - q_y[i];
                let dx = rx - q_x[i];
                wt[i] = 1.0 / ((dy * dy + dx * dx + EPS).powf(alpha));
                sw += wt[i];
            }
            if !(sw > 0.0) {
                sw = 1.0;
            }
            // pstar is the weighted mean of the displaced points, qstar of the plain grid.
            let (mut psy, mut psx, mut qsy, mut qsx) = (0.0, 0.0, 0.0, 0.0);
            for i in 0..np {
                psy += wt[i] * q_y[i];
                psx += wt[i] * q_x[i];
                qsy += wt[i] * p_y[i];
                qsx += wt[i] * p_x[i];
            }
            let (psy, psx, qsy, qsx) = (psy / sw, psx / sw, qsy / sw, qsx / sw);
            let (mut a11, mut a12, mut a22) = (0.0, 0.0, 0.0);
            let (mut b11, mut b12, mut b21, mut b22) = (0.0, 0.0, 0.0, 0.0);
            for i in 0..np {
                let wi = wt[i];
                let hpy = q_y[i] - psy;
                let hpx = q_x[i] - psx;
                let hqy = p_y[i] - qsy;
                let hqx = p_x[i] - qsx;
                a11 += wi * hpy * hpy;
                a12 += wi * hpy * hpx;
                a22 += wi * hpx * hpx;
                b11 += wi * hpy * hqy;
                b12 += wi * hpy * hqx;
                b21 += wi * hpx * hqy;
                b22 += wi * hpx * hqx;
            }
            let det = a11 * a22 - a12 * a12;
            let (m11, m12, m21, m22) = if det.abs() > DET {
                (
                    (a22 * b11 - a12 * b21) / det,
                    (a22 * b12 - a12 * b22) / det,
                    (a11 * b21 - a12 * b11) / det,
                    (a11 * b22 - a12 * b12) / det,
                )
            } else {
                (1.0, 0.0, 0.0, 1.0)
            };
            let ry = ry - psy;
            let rx = rx - psx;
            let row = ry * m11 + rx * m21 + qsy;
            let col = ry * m12 + rx * m22 + qsx;
            out[idx] = sample(im, h, w, row, col, Edge::Reflect).clamp(0.0, 1.0);
        }
    }
}
