//! `tools_geom.hough_line_trans_dir`.

/// `rows`, `cols`, `angles`: the edge pixels and the angle of their gradient. False when rounding decides a cell.
#[allow(clippy::too_many_arguments)]
pub(super) fn kernel(
    rows: &[f64],
    cols: &[f64],
    angles: &[f64],
    height: usize,
    width: usize,
    n_angle: usize,
    n_rho: usize,
    out: &mut [f64],
) -> bool {
    out.fill(0.0);
    let most = (height as f64).hypot(width as f64);
    let pi = std::f64::consts::PI;
    for ((y, x), angle) in rows.iter().zip(cols).zip(angles) {
        let ang = angle.rem_euclid(pi);
        let mut column = (ang / pi * n_angle as f64).round_ties_even() as usize;
        let mut rho = x * ang.cos() + y * ang.sin();
        if column >= n_angle {
            column = 0;
            rho = -rho;
        }
        let place = (rho + most) / (2.0 * most) * (n_rho - 1) as f64;
        // sine and cosine are exact here: no last digit that could differ
        let exact = ang == 0.0 || ang == pi / 2.0 || (*x == 0.0 && *y == 0.0);
        if !exact && (place.fract() - 0.5).abs() < 1e-9 {
            return false;
        }
        let row = place.round_ties_even() as usize;
        if row >= n_rho {
            return false;
        }
        out[row * n_angle + column] += 1.0;
    }
    true
}
