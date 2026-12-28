//! `backends_aug.aug_vignette`.

/// Vignette: darken the picture towards its borders with a radial falloff.
///
/// `fall = 1 / (1 + (r / R)^2)^2` with `r` the distance from the picture centre
/// normalised by the centre-to-corner distance, and `R = 0.35 + 1.15 * b`.
/// Every pixel is multiplied by `1 - a + a * fall` and clipped to 0..1.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    // _k(): finite knob clamped into 0..1
    let a = a.max(0.0).min(1.0);
    let b = b.max(0.0).min(1.0);

    let cy = (height as f64 - 1.0) / 2.0;
    let cx = (width as f64 - 1.0) / 2.0;
    let scale = cy.max(1e-6).hypot(cx.max(1e-6));
    let rr = 0.35 + 1.15 * b;

    for row in 0..height {
        let dy = row as f64 - cy;
        let base = row * width;
        for col in 0..width {
            let dx = col as f64 - cx;
            let r = dy.hypot(dx) / scale;
            let q = r / rr;
            let d = 1.0 + q * q;
            let fall = 1.0 / (d * d);
            let v = im[base + col];
            out[base + col] = (v * (1.0 - a + a * fall)).max(0.0).min(1.0);
        }
    }
}
