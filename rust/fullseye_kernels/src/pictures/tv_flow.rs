//! `ph_total_variation_flow`.

/// `steps` steps of total-variation (ROF) flow; neighbours outside the picture are the nearest pixel inside.
pub(super) fn kernel(
    im: &[f64],
    height: usize,
    width: usize,
    steps: usize,
    lam: f64,
    out: &mut [f64],
) {
    let beta = 0.04f64;
    let dt = 0.008f64;
    let i0 = im.to_vec();
    let mut cur = im.to_vec();
    let mut nxt = vec![0.0; im.len()];
    let mut curv = vec![0.0; im.len()];
    let mut px = vec![0.0; im.len()];
    let mut py = vec![0.0; im.len()];
    let signs = [1i32, -1];
    for _ in 0..steps {
        for v in curv.iter_mut() {
            *v = 0.0;
        }
        for &sc in &signs {
            for &sr in &signs {
                for r in 0..height {
                    for c in 0..width {
                        let i = r * width + c;
                        (px[i], py[i]) = grad(&cur, height, width, r, c, sc, sr, beta);
                    }
                }
                // The flux through the side of the neighbour behind; none where that neighbour is outside.
                for r in 0..height {
                    let up = if sr > 0 {
                        r.checked_sub(1)
                    } else {
                        Some(r + 1).filter(|&n| n < height)
                    };
                    for c in 0..width {
                        let i = r * width + c;
                        let left = if sc > 0 {
                            c.checked_sub(1)
                        } else {
                            Some(c + 1).filter(|&n| n < width)
                        };
                        let fx = left.map_or(0.0, |n| px[r * width + n]);
                        let fy = up.map_or(0.0, |n| py[n * width + c]);
                        curv[i] += sc as f64 * (px[i] - fx) + sr as f64 * (py[i] - fy);
                    }
                }
            }
        }
        for r in 0..height {
            let here = r * width;
            for c in 0..width {
                let x = cur[here + c];
                let t = lam * (x - i0[here + c]);
                let u = curv[here + c] * 0.25 - t;
                nxt[here + c] = (x + dt * u).clamp(0.0, 1.0);
            }
        }
        std::mem::swap(&mut cur, &mut nxt);
    }
    for (o, x) in out.iter_mut().zip(&cur) {
        *o = x.clamp(0.0, 1.0);
    }
}

/// (px, py) = ((sc * (x[r, c+sc] - x[r, c])) / mag, (sr * (x[r+sr, c] - x[r, c])) / mag),
/// with row and column indices clamped to the picture (replicated Neumann border).
fn grad(
    im: &[f64],
    height: usize,
    width: usize,
    r: usize,
    c: usize,
    sc: i32,
    sr: i32,
    beta: f64,
) -> (f64, f64) {
    let cn = ((c as i32 + sc).clamp(0, width as i32 - 1)) as usize;
    let rn = ((r as i32 + sr).clamp(0, height as i32 - 1)) as usize;
    let x = im[r * width + c];
    let ix = sc as f64 * (im[r * width + cn] - x);
    let iy = sr as f64 * (im[rn * width + c] - x);
    let mag = ((ix * ix + iy * iy) + beta * beta).sqrt();
    (ix / mag, iy / mag)
}
