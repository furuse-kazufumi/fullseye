//! `backends_halcon_ext._gen_ellipse` and `_gen_rectangle2`: 1 inside the shape around the centre of the picture.

/// The half axes `ra` along the rows and `rb` along the columns.
pub(super) fn ellipse(height: usize, width: usize, ra: f64, rb: f64, out: &mut [f64]) {
    let (cy, cx) = (middle(height), middle(width));
    let square = |x: f64| x * x;
    let across: Vec<f64> = (0..width).map(|c| square((c as f64 - cx) / ra)).collect();
    for (r, line) in out.chunks_exact_mut(width).enumerate() {
        let y = square((r as f64 - cy) / rb);
        for (o, x) in line.iter_mut().zip(&across) {
            *o = f64::from(x + y <= 1.0);
        }
    }
}

/// `settings`: cosine and sine of the direction, half length, half width.
pub(super) fn rectangle(height: usize, width: usize, settings: &[f64], out: &mut [f64]) {
    let (cy, cx) = (middle(height), middle(width));
    let (cos, sin) = (settings[0], settings[1]);
    for (r, line) in out.chunks_exact_mut(width).enumerate() {
        let dy = r as f64 - cy;
        for (c, o) in line.iter_mut().enumerate() {
            let dx = c as f64 - cx;
            let (along, side) = (cos * dx + sin * dy, -sin * dx + cos * dy);
            *o = f64::from(along.abs() <= settings[2] && side.abs() <= settings[3]);
        }
    }
}

fn middle(n: usize) -> f64 {
    (n - 1) as f64 / 2.0
}
