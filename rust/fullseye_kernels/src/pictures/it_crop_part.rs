//! `backends_imgtools.it_crop_part`.

use super::ndimage::*;

/// Python's `round` on a float: a half goes to the even neighbour.
fn py_round(x: f64) -> i64 {
    let low = x.floor();
    let rest = x - low;
    if rest > 0.5 {
        (low + 1.0) as i64
    } else if rest < 0.5 {
        low as i64
    } else if (low as i64) % 2 == 0 {
        low as i64
    } else {
        (low + 1.0) as i64
    }
}

/// `np.linspace(start, stop, n)`: `n` evenly spaced values, the last one exactly `stop`.
fn linspace(start: f64, stop: f64, n: usize) -> Vec<f64> {
    match n {
        0 => Vec::new(),
        1 => vec![start],
        _ => {
            let step = (stop - start) / (n - 1) as f64;
            let mut v: Vec<f64> = (0..n).map(|i| start + i as f64 * step).collect();
            v[n - 1] = stop;
            v
        }
    }
}

/// One axis of the sampling grid: `(n - 1) / 2.0 + np.linspace(-(m - 1) / 2.0, (m - 1) / 2.0, n)`,
/// where `n` is the size of the picture and `m` the size of the kept part.
fn axis(n: usize, m: usize) -> Vec<f64> {
    let half = (m as f64 - 1.0) / 2.0;
    let off = (n as f64 - 1.0) / 2.0;
    linspace(-half, half, n)
        .into_iter()
        .map(|v| off + v)
        .collect()
}

/// Crop to `frac` of the rows and columns (bilinear, replicated border) and resample
/// back to the original size. `b` is unused, as in the Python original.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    let _ = b;
    let frac = a.clamp(0.05, 1.0);
    let ch = py_round(height as f64 * frac).max(1) as usize;
    let cw = py_round(width as f64 * frac).max(1) as usize;

    // Nothing to do: the crop keeps every row and every column.
    if ch == height && cw == width {
        for (o, v) in out.iter_mut().zip(im) {
            *o = v.clamp(0.0, 1.0);
        }
        return;
    }

    let x: Vec<f64> = im.iter().map(|v| v.clamp(0.0, 1.0)).collect();

    // The sample positions of each axis, computed once per axis and not per pixel.
    let rr = axis(height, ch);
    let cc = axis(width, cw);

    for r in 0..height {
        let row = rr[r];
        let here = r * width;
        for c in 0..width {
            out[here + c] = sample(&x, height, width, row, cc[c], Edge::Nearest).clamp(0.0, 1.0);
        }
    }
}
