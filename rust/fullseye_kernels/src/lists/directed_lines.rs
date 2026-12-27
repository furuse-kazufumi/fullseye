//! `tools_geom.hough_line_trans_dir`.

/// `rows`, `cols`, `angles`: the edge pixels and the angle of their gradient. A pixel whose cell is decided by rounding is not counted:
/// it gets a 1 behind the table, and the caller counts it.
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
    let (table, left) = out.split_at_mut(n_rho * n_angle);
    let most = (height as f64).hypot(width as f64);
    let pi = std::f64::consts::PI;
    for (((y, x), angle), left) in rows.iter().zip(cols).zip(angles).zip(left) {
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
            *left = 1.0;
            continue;
        }
        let row = place.round_ties_even() as usize;
        if row >= n_rho {
            return false;
        }
        table[row * n_angle + column] += 1.0;
    }
    true
}
