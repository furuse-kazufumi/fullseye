//! The steps of `alife_gray_scott`; the caller stretches the result.

/// Gray-Scott reaction-diffusion on a torus, seeded by the picture `im`.
pub(super) fn kernel(
    im: &[f64],
    height: usize,
    width: usize,
    feed: f64,
    kill: f64,
    steps: usize,
    out: &mut [f64],
) {
    let n = height * width;
    if n == 0 {
        return;
    }
    let du = 0.16_f64;
    let dv = 0.08_f64;
    let dt = 1.0_f64;
    // Seed: u = 1 - 0.5x, w = 0.25 + 0.5x where x > 1e-9 else 0.
    let mut u = vec![0.0; n];
    let mut w = vec![0.0; n];
    for i in 0..n {
        let x = im[i];
        u[i] = 1.0 - 0.5 * x;
        w[i] = if x > 1e-9 { 0.25 + 0.5 * x } else { 0.0 };
    }
    let mut nu = vec![0.0; n];
    let mut nw = vec![0.0; n];
    for _ in 0..steps {
        for r in 0..height {
            // Toroidal row taps: row -1 is the last row, row height is row 0.
            let up = if r == 0 { height - 1 } else { r - 1 } * width;
            let here = r * width;
            let down = if r + 1 == height { 0 } else { r + 1 } * width;
            for c in 0..width {
                let left = if c == 0 { width - 1 } else { c - 1 };
                let right = if c + 1 == width { 0 } else { c + 1 };
                let u0 = u[here + c];
                let w0 = w[here + c];
                let uvv = u0 * w0 * w0;
                // _shift(x,1,0) + _shift(x,-1,0) + _shift(x,0,1) + _shift(x,0,-1) - 4x
                let lap_u = u[up + c] + u[down + c] + u[here + left] + u[here + right] - 4.0 * u0;
                let lap_w = w[up + c] + w[down + c] + w[here + left] + w[here + right] - 4.0 * w0;
                nu[here + c] = (u0 + dt * (du * lap_u - uvv + feed * (1.0 - u0))).clamp(0.0, 1.0);
                nw[here + c] = (w0 + dt * (dv * lap_w + uvv - (feed + kill) * w0)).clamp(0.0, 1.0);
            }
        }
        std::mem::swap(&mut u, &mut nu);
        std::mem::swap(&mut w, &mut nw);
    }
    for (o, x) in out.iter_mut().zip(w.iter()) {
        *o = x.clamp(0.0, 1.0);
    }
}
