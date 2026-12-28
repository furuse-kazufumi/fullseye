//! `backends_alife2.alife_langton_ant`.

/// Langton's ant walking over a thresholded picture.
///
/// `grid[r, c] = im[r * width + c] > 0.5`; the ant starts in the middle, makes
/// `1 + int(a * 400)` steps, starting with heading `min(int(b * 4), 3)`
/// (0 = up, 1 = right, 2 = down, 3 = left) and wraps around the border.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    let h = height;
    let w = width;
    let n = h * w;

    // grid = (x > 0.5).astype(np.int64)
    let mut grid = vec![0i64; n];
    for (g, &x) in grid.iter_mut().zip(im.iter()) {
        *g = if x > 0.5 { 1 } else { 0 };
    }

    let a = knob(a);
    let b = knob(b);
    let steps = 1 + (a * 400.0) as usize; // int(a * 400), a is in 0..1
    let mut head = ((b * 4.0) as usize).min(3);

    let mut r = h / 2;
    let mut c = w / 2;

    for _ in 0..steps {
        let idx = r * w + c;
        if grid[idx] == 0 {
            head = (head + 1) % 4; // white -> turn right
            grid[idx] = 1;
        } else {
            head = (head + 3) % 4; // black -> turn left, Python's % stays >= 0
            grid[idx] = 0;
        }
        // _ANT_DIRS = ((-1, 0), (0, 1), (1, 0), (0, -1))
        match head {
            0 => r = if r == 0 { h - 1 } else { r - 1 },
            1 => c = (c + 1) % w,
            2 => r = (r + 1) % h,
            _ => c = if c == 0 { w - 1 } else { c - 1 },
        }
    }

    for (o, &g) in out.iter_mut().zip(grid.iter()) {
        *o = g as f64;
    }
}

/// `np.clip(np.nan_to_num(t, nan=0.0, posinf=1.0, neginf=0.0), 0.0, 1.0)`
fn knob(t: f64) -> f64 {
    if t.is_nan() {
        0.0
    } else if t.is_infinite() {
        if t > 0.0 {
            1.0
        } else {
            0.0
        }
    } else {
        t.clamp(0.0, 1.0)
    }
}
