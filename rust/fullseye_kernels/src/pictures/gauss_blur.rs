//! `_gauss_blur`: with the values outside multiplied by a parity.

/// Separable Gaussian blur with numpy's 'symmetric' padding.
///
/// `k` holds the normalised 1-D weights (odd length 2r+1); `parity` multiplies
/// every sample taken from outside the picture. The row pass reads `x` into `tmp`,
/// the column pass reads `tmp` into `out`, so no value is read after it is written.
pub(super) fn kernel(
    x: &[f64],
    height: usize,
    width: usize,
    k: &[f64],
    parity: f64,
    out: &mut [f64],
) {
    let r = k.len() / 2;
    let mut tmp = vec![0.0; height * width];

    // Pass 1 (rows): tmp[i, j] = sum_off k[off] * (sign_row * x[i + off, j]).
    // `sign` is padded only along the rows, so its factor depends on the row alone.
    for i in 0..height {
        let row = &mut tmp[i * width..(i + 1) * width];
        for (t, w) in k.iter().enumerate() {
            let li = i as isize + t as isize - r as isize;
            let s = sign(li, height, parity);
            let base = mirror(li, height) * width;
            for j in 0..width {
                row[j] += w * (s * x[base + j]);
            }
        }
    }

    // Pass 2 (columns): out[i, j] = sum_off k[off] * (tmp[i, j + off] * sign_col).
    for v in out.iter_mut() {
        *v = 0.0;
    }
    let across: Vec<(usize, f64)> = (0..width + k.len())
        .map(|n| n as isize - r as isize)
        .map(|n| (mirror(n, width), sign(n, width, parity)))
        .collect();
    for i in 0..height {
        let src = &tmp[i * width..(i + 1) * width];
        let dst = &mut out[i * width..(i + 1) * width];
        for (t, w) in k.iter().enumerate() {
            for j in 0..width {
                let (at, s) = across[j + t];
                dst[j] += w * (src[at] * s);
            }
        }
    }
}

/// numpy 'symmetric' index: fold the signed offset `i` into 0..n, mirroring
/// repeatedly so that a radius larger than the picture still lands inside.
fn mirror(i: isize, n: usize) -> usize {
    if n == 0 {
        return 0;
    }
    let n = n as isize;
    let m = i.rem_euclid(2 * n);
    if m >= n {
        (2 * n - 1 - m) as usize
    } else {
        m as usize
    }
}

/// The padding sign: 1.0 for a sample inside the picture, `parity` outside.
fn sign(i: isize, n: usize, parity: f64) -> f64 {
    if i >= 0 && (i as usize) < n {
        1.0
    } else {
        parity
    }
}
