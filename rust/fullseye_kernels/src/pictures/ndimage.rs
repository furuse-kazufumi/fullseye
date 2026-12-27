//! Functions of `scipy.ndimage` for the kernels beside this file: within 2e-14 of scipy.

/// What lies outside the picture.
#[derive(Clone, Copy)]
pub enum Edge {
    /// The nearest pixel: a a a | a b c | c c c
    Nearest,
    /// Mirrored with the edge pixel repeated: c b a | a b c | c b a
    Reflect,
    /// The picture again: a b c | a b c | a b c
    Wrap,
}

/// Index inside 0..n for any index.
pub fn inside(i: i64, n: usize, edge: Edge) -> usize {
    let m = n as i64;
    match edge {
        Edge::Nearest => i.clamp(0, m - 1) as usize,
        Edge::Wrap => i.rem_euclid(m) as usize,
        Edge::Reflect => {
            let k = i.rem_euclid(2 * m);
            (if k >= m { 2 * m - 1 - k } else { k }) as usize
        }
    }
}

/// ndimage.map_coordinates(im, [[row], [col]], order=1, mode="nearest" or "reflect") for one place.
pub fn sample(im: &[f64], height: usize, width: usize, row: f64, col: f64, edge: Edge) -> f64 {
    let place = |x: f64, n: usize| {
        let last = (n - 1) as f64;
        let x = match edge {
            Edge::Nearest => x.clamp(0.0, last),
            _ => {
                let round = 2.0 * n as f64;
                let y = (x + 0.5).rem_euclid(round);
                (if y > n as f64 { round - y } else { y }) - 0.5
            }
        };
        let low = x.floor();
        (
            inside(low as i64, n, edge),
            inside(low as i64 + 1, n, edge),
            x - low,
        )
    };
    let ((r0, r1, y), (c0, c1, x)) = (place(row, height), place(col, width));
    im[r0 * width + c0] * (1.0 - y) * (1.0 - x)
        + im[r0 * width + c1] * (1.0 - y) * x
        + im[r1 * width + c0] * y * (1.0 - x)
        + im[r1 * width + c1] * y * x
}

/// ndimage.gaussian_filter(im, sigma, mode="reflect" (the default of scipy) or "nearest").
pub fn gaussian_filter(
    im: &[f64],
    height: usize,
    width: usize,
    sigma: f64,
    edge: Edge,
) -> Vec<f64> {
    if sigma <= 1e-15 {
        return im.to_vec();
    }
    let radius = (4.0 * sigma + 0.5) as i64;
    let mut weights: Vec<f64> = (-radius..=radius)
        .map(|x| (-0.5 / (sigma * sigma) * (x * x) as f64).exp())
        .collect();
    let sum: f64 = weights.iter().sum();
    weights.iter_mut().for_each(|w| *w /= sum);
    let mut half = vec![0.0; im.len()];
    let mut out = vec![0.0; im.len()];
    for r in 0..height {
        for (k, w) in weights.iter().enumerate() {
            let from = inside(r as i64 + k as i64 - radius, height, edge) * width;
            for c in 0..width {
                half[r * width + c] += w * im[from + c];
            }
        }
        for c in 0..width {
            let line = &half[r * width..(r + 1) * width];
            out[r * width + c] = weights
                .iter()
                .enumerate()
                .map(|(k, w)| w * line[inside(c as i64 + k as i64 - radius, width, edge)])
                .sum();
        }
    }
    out
}

/// ndimage.convolve(im, kernel, mode=...) with a kernel of `kh` x `kw` values (it is turned by 180 degrees, as a convolution does).
pub fn convolve(
    im: &[f64],
    height: usize,
    width: usize,
    kernel: &[f64],
    kh: usize,
    kw: usize,
    edge: Edge,
) -> Vec<f64> {
    let (cr, cc) = ((kh / 2) as i64, (kw / 2) as i64);
    let across: Vec<usize> = (0..width + kw)
        .map(|c| inside(c as i64 + cc - kw as i64 + 1, width, edge))
        .collect();
    let mut out = vec![0.0; im.len()];
    for r in 0..height {
        let line = &mut out[r * width..(r + 1) * width];
        for i in 0..kh {
            let from = inside(r as i64 + cr - i as i64, height, edge) * width;
            for j in (0..kw).filter(|j| kernel[i * kw + j] != 0.0) {
                let weight = kernel[i * kw + j];
                for (o, &c) in line.iter_mut().zip(&across[kw - 1 - j..]) {
                    *o += weight * im[from + c];
                }
            }
        }
    }
    out
}
