//! `shapefeat._conv1`.

/// Convolve a picture with a 1-D kernel along one axis, using numpy's
/// `mode="symmetric"` padding: the edge pixel is mirrored and the mirroring
/// keeps going while the radius is larger than the picture.
///
/// `im` is the picture (`height * width` values, row by row), `k` the kernel of
/// odd length, `axis` the axis to convolve along and `out` the result, which is
/// written completely.  The taps are accumulated in the order of `k`, exactly
/// like the Python `out += w * shifted` loop.
pub(super) fn kernel(
    im: &[f64],
    height: usize,
    width: usize,
    k: &[f64],
    axis: usize,
    out: &mut [f64],
) {
    let rad = k.len() / 2;
    let n = if axis == 0 { height } else { width };
    let two_n = 2 * n;

    // `map[j]` is the offset into `im` that padded position `j` of the
    // convolution axis reads from.  Built once, not per pixel: the signed index
    // `i` becomes `m = i.rem_euclid(2n)` and then `2n - 1 - m` for `m >= n`.
    let map: Vec<usize> = (0..n + 2 * rad)
        .map(|j| {
            let i = j as isize - rad as isize;
            let m = i.rem_euclid(two_n as isize) as usize;
            let idx = if m >= n { two_n - 1 - m } else { m };
            if axis == 0 {
                idx * width
            } else {
                idx
            }
        })
        .collect();

    if axis == 0 {
        // A tap of row `r` reads a whole row, so the row offsets are shared.
        for r in 0..height {
            let taps = &map[r..r + k.len()];
            let base = r * width;
            for c in 0..width {
                let mut acc = 0.0;
                for (&w, &j) in k.iter().zip(taps.iter()) {
                    acc += w * im[j + c];
                }
                out[base + c] = acc;
            }
        }
    } else {
        for r in 0..height {
            let base = r * width;
            for c in 0..width {
                let mut acc = 0.0;
                for (&w, &j) in k.iter().zip(&map[c..c + k.len()]) {
                    acc += w * im[base + j];
                }
                out[base + c] = acc;
            }
        }
    }
}
