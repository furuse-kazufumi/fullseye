//! `segcontour._si`.

/// `_si(u)`: a pixel survives when one of the four 3 x 3 structure elements of
/// `_P2` fits around it. `ndi.binary_erosion` centres the element on the pixel
/// and treats everything outside the picture as 0, so a pixel is kept exactly
/// when it is set and one of the four lines through it (main diagonal, vertical,
/// anti-diagonal, horizontal) lies completely inside the picture.
///
/// The three rows involved are kept as rolling buffers, so every value of `u` is
/// read once per row it belongs to instead of being looked up again per pixel.
pub(super) fn kernel(u: &[f64], height: usize, width: usize, out: &mut [f64]) {
    let mut up = vec![false; width]; // row r - 1, all false above the picture
    let mut mid = vec![false; width]; // row r
    let mut down = vec![false; width]; // row r + 1, all false below the picture
    if height > 0 {
        load_row(u, 0, width, &mut mid);
    }
    if height > 1 {
        load_row(u, 1, width, &mut down);
    }
    for r in 0..height {
        let base = r * width;
        for c in 0..width {
            let hit = mid[c]
                && ((c >= 1 && c + 1 < width && up[c - 1] && down[c + 1]) // main diagonal
                    || (up[c] && down[c]) // vertical
                    || (c >= 1 && c + 1 < width && up[c + 1] && down[c - 1]) // anti-diagonal
                    || (c >= 1 && c + 1 < width && mid[c - 1] && mid[c + 1])); // horizontal
            out[base + c] = if hit { 1.0 } else { 0.0 };
        }
        // slide the window one row down: up <- mid, mid <- down, down <- row r + 2
        std::mem::swap(&mut up, &mut mid);
        std::mem::swap(&mut mid, &mut down);
        if r + 2 < height {
            load_row(u, r + 2, width, &mut down);
        } else {
            for x in down.iter_mut() {
                *x = false;
            }
        }
    }
}

/// Copies row `row` of the picture into `dst` as booleans (non-zero means set).
fn load_row(u: &[f64], row: usize, width: usize, dst: &mut [bool]) {
    let base = row * width;
    for (d, v) in dst.iter_mut().zip(&u[base..base + width]) {
        *d = *v != 0.0;
    }
}
