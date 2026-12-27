//! `backends_transform2.tf_radon_sinogram`: the column sums of a picture turned by many angles.

/// `turns`: for each angle the matrix (row by row) and the shift that lead from the turned picture back to `im`.
/// Bilinear; a place outside of the picture gives 0, as `scipy.ndimage.affine_transform(order=1, mode="constant")`.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, turns: &[f64], out: &mut [f64]) {
    out.fill(0.0);
    let (last_row, last_col) = ((height - 1) as f64, (width - 1) as f64);
    for (m, sums) in turns.chunks_exact(6).zip(out.chunks_exact_mut(width)) {
        for i in 0..height {
            let i = i as f64;
            let (r0, c0) = (m[4] + i * m[0], m[5] + i * m[2]);
            for (j, sum) in sums.iter_mut().enumerate() {
                let (r, c) = (r0 + j as f64 * m[1], c0 + j as f64 * m[3]);
                if r < 0.0 || r > last_row || c < 0.0 || c > last_col {
                    continue;
                }
                let (a, b) = (r as usize, c as usize);
                let (fr, fc) = (r - a as f64, c - b as f64);
                let (up, down) = (a * width, (a + 1).min(height - 1) * width);
                let right = (b + 1).min(width - 1);
                *sum += im[up + b] * (1.0 - fr) * (1.0 - fc)
                    + im[up + right] * (1.0 - fr) * fc
                    + im[down + b] * fr * (1.0 - fc)
                    + im[down + right] * fr * fc;
            }
        }
    }
}
