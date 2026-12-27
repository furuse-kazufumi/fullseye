//! `stereo.census_transform`.

/// Census transform with a replicated (edge) border.
///
/// Every pixel becomes the rank code of its `window x window` neighbourhood:
/// bit `k` is 1 when the centre pixel is strictly greater than the `k`-th
/// neighbour, the neighbours being visited row by row of the window and the
/// centre pixel itself being skipped.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, window: usize, out: &mut [f64]) {
    let w = window;
    let pad = w / 2;
    let pad_is = pad as isize;
    let h_last = height as isize - 1;
    let w_last = width as isize - 1;

    // `starts[dy]` is the offset of the dy-th window row inside `im`,
    // `cols[dx]` the column of the dx-th window column. Both are edge-clamped.
    let mut starts = vec![0usize; w];
    let mut cols = vec![0usize; w];

    for r in 0..height {
        for dy in 0..w {
            let row = ((r as isize + dy as isize - pad_is).clamp(0, h_last)) as usize;
            starts[dy] = row * width;
        }
        let here = r * width;
        for c in 0..width {
            let base = c as isize - pad_is;
            for dx in 0..w {
                cols[dx] = (base + dx as isize).clamp(0, w_last) as usize;
            }
            let x = im[here + c];
            let mut code = 0u64;
            let mut k = 0u32;
            for dy in 0..w {
                let row = &im[starts[dy]..];
                let centre_row = dy == pad;
                for dx in 0..w {
                    if centre_row && dx == pad {
                        continue;
                    }
                    code |= ((x > row[cols[dx]]) as u64) << k;
                    k += 1;
                }
            }
            out[here + c] = code as f64;
        }
    }
}
