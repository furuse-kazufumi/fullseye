//! `backends_transform2.tf_log_polar`.

use super::ndimage::*;

/// Log-polar resampling: the rows of the picture become log-spaced radii around the
/// centre, the columns become evenly spaced angles (turned by `b`). Sampling is bilinear
/// (`order=1`) with replicated borders (`mode="nearest"`).
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    // A picture thinner than 3 pixels in either direction is returned unchanged.
    if height < 3 || width < 3 {
        for (o, x) in out.iter_mut().zip(im.iter()) {
            *o = x.clamp(0.0, 1.0);
        }
        return;
    }

    let cy = (height as f64 - 1.0) / 2.0;
    let cx = (width as f64 - 1.0) / 2.0;

    let mut rmax = 0.5 * (height.min(width) as f64) * (0.4 + 0.6 * a.clamp(0.0, 1.0));
    rmax = rmax.max(2.0);
    let rmin = 1.0;

    // Log-spaced radii, one per row: rr[i] = rmin * (rmax / rmin) ** (i / (H - 1)).
    let denom = (height - 1) as f64;
    let mut rr = vec![0.0; height];
    for i in 0..height {
        rr[i] = rmin * (rmax / rmin).powf(i as f64 / denom);
    }

    // Angles, one per column: th[j] = 2*pi*(j / W) + 2*pi*clip(b, 0, 1).
    let two_pi = 2.0 * std::f64::consts::PI;
    let shift = two_pi * b.clamp(0.0, 1.0);
    let mut sin_t = vec![0.0; width];
    let mut cos_t = vec![0.0; width];
    for j in 0..width {
        let th = two_pi * (j as f64 / width as f64) + shift;
        sin_t[j] = th.sin();
        cos_t[j] = th.cos();
    }

    for r in 0..height {
        let here = r * width;
        let rad = rr[r];
        for c in 0..width {
            // ys = cy + R * sin(TH), xs = cx + R * cos(TH)
            let row = cy + rad * sin_t[c];
            let col = cx + rad * cos_t[c];
            let v = sample(im, height, width, row, col, Edge::Nearest);
            out[here + c] = v.clamp(0.0, 1.0);
        }
    }
}
