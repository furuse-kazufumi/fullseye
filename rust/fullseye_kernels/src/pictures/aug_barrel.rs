//! `backends_aug.aug_barrel`.

use super::ndimage::*;

/// Barrel distortion of a picture: `a` sets the strength, `b` the direction.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    // _k: a non-finite knob becomes 0.0, a finite one is clamped to 0..1.
    let a = if a.is_finite() {
        a.clamp(0.0, 1.0)
    } else {
        0.0
    };
    let b = if b.is_finite() {
        b.clamp(0.0, 1.0)
    } else {
        0.0
    };

    // Too small a picture or no distortion: the clipped picture itself.
    if height < 2 || width < 2 || a <= 1e-9 {
        for (o, x) in out.iter_mut().zip(im.iter()) {
            *o = x.clamp(0.0, 1.0);
        }
        return;
    }

    let k = 0.6 * a * (if b < 0.5 { 1.0 } else { -1.0 });
    let cy = (height as f64 - 1.0) / 2.0;
    let cx = (width as f64 - 1.0) / 2.0;
    let scale = 1e-6_f64.max(cy.max(1e-6).hypot(cx.max(1e-6)));

    // dy only depends on the row, dx only on the column, so both are built once.
    let dy: Vec<f64> = (0..height).map(|r| ((r as f64) - cy) / scale).collect();
    let dx: Vec<f64> = (0..width).map(|c| ((c as f64) - cx) / scale).collect();
    let dy2: Vec<f64> = dy.iter().map(|y| y * y).collect();

    for r in 0..height {
        let (dyr, dyr2) = (dy[r], dy2[r]);
        let here = r * width;
        for c in 0..width {
            let dxc = dx[c];
            let r2 = dyr2 + dxc * dxc;
            let f = 1.0 + k * r2;
            let src_y = cy + dyr * f * scale;
            let src_x = cx + dxc * f * scale;
            out[here + c] = sample(im, height, width, src_y, src_x, Edge::Reflect).clamp(0.0, 1.0);
        }
    }
}
