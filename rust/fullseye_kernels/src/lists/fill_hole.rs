//! `backends_inverse.iv_gradient_inpaint`: the pixels of a rectangle become the mean of their four neighbours, again and again.

/// The rectangle `top..top + rows`, `left..left + cols` does not touch the border of the picture. The number of rounds is fixed.
pub(super) fn kernel(
    im: &[f64],
    width: usize,
    [top, left, rows, cols]: [usize; 4],
    rounds: usize,
    out: &mut [f64],
) {
    out.copy_from_slice(im);
    let mut new = vec![0.0; cols];
    let mut above = vec![0.0; cols];
    for _ in 0..rounds {
        let first = (top - 1) * width + left;
        above.copy_from_slice(&out[first..first + cols]);
        for r in top..top + rows {
            let here = r * width + left;
            for (c, value) in new.iter_mut().enumerate() {
                let k = here + c;
                *value = (above[c] + out[k + width] + out[k - 1] + out[k + 1]) * 0.25;
            }
            above.copy_from_slice(&out[here..here + cols]);
            out[here..here + cols].copy_from_slice(&new);
        }
    }
}
