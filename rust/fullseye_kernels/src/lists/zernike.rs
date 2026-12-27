//! `match3d._zernike_eval`.

/// Zernike radial polynomials, evaluated exactly as `_zernike_eval` does.
/// `k!` as an `f64` (exact for the small arguments used here).
fn fact(n: u64) -> f64 {
    let mut r = 1.0f64;
    let mut i = 2u64;
    while i <= n {
        r *= i as f64;
        i += 1;
    }
    r
}

/// Coefficients of `R_n^{|m|}(rho) = sum_k c_k * rho^(n - 2k)`, ordered by
/// increasing `k`, built with the same operations as the Python code.
fn radial_coeffs(n: usize, am: usize) -> Vec<(f64, usize)> {
    let mut coeffs = Vec::new();
    let kmax = (n - am) / 2;
    for k in 0..=kmax {
        let sign = if k % 2 == 0 { 1.0 } else { -1.0 };
        let num = sign * fact((n - k) as u64);
        let den =
            fact(k as u64) * fact(((n + am) / 2 - k) as u64) * fact(((n - am) / 2 - k) as u64);
        coeffs.push((num / den, n - 2 * k));
    }
    coeffs
}

/// First result of `_zernike_eval`, row by row: for every `(n, m)` with
/// `n = 0..n_max` and `m = -n, -n+2, ..., n` the row holds
/// `R_n^{|m|}(rho) * cos(|m|*theta)` for `m >= 0`, else `... * sin(|m|*theta)`.
pub(super) fn kernel(rho: &[f64], theta: &[f64], n_max: usize, out: &mut [f64]) {
    let npix = rho.len();
    // One radial polynomial per (n, |m|); `rows` maps each output row to one of
    // them (m = +am and m = -am share the same radial part).
    let mut groups: Vec<(usize, Vec<(f64, usize)>)> = Vec::new();
    let mut rows: Vec<(usize, bool)> = Vec::new();
    for n in 0..=n_max {
        let mut seen: Vec<(usize, usize)> = Vec::new();
        let mut m = -(n as i64);
        while m <= n as i64 {
            let am = if m < 0 { (-m) as usize } else { m as usize };
            let g = match seen.iter().position(|&(a, _)| a == am) {
                Some(j) => seen[j].1,
                None => {
                    groups.push((am, radial_coeffs(n, am)));
                    seen.push((am, groups.len() - 1));
                    groups.len() - 1
                }
            };
            rows.push((g, m >= 0));
            m += 2;
        }
    }
    let ntab = n_max + 1;
    let mut cos_tab = vec![0.0; ntab];
    let mut sin_tab = vec![0.0; ntab];
    for i in 0..npix {
        let r = rho[i];
        let t = theta[i];
        for a in 0..ntab {
            let x = a as f64 * t;
            cos_tab[a] = x.cos();
            sin_tab[a] = x.sin();
        }
        for (row, &(g, use_cos)) in rows.iter().enumerate() {
            let (am, coeffs) = &groups[g];
            let mut acc = 0.0;
            for &(c, p) in coeffs {
                acc += c * r.powf(p as f64);
            }
            let ang = if use_cos { cos_tab[*am] } else { sin_tab[*am] };
            out[row * npix + i] = acc * ang;
        }
    }
}
