//! `ph_reaction_diffusion`.

/// Gray-Scott reaction-diffusion: 30 explicit steps of the coupled u/v PDE.
/// Neighbours outside the picture are the nearest pixel inside (replicated border).
pub(super) fn kernel(
    im: &[f64],
    height: usize,
    width: usize,
    feed: f64,
    kill: f64,
    out: &mut [f64],
) {
    const EPS: f64 = 1e-9;
    let n = height * width;
    if n == 0 {
        return;
    }
    let du = 0.16_f64;
    let dv = 0.08_f64;
    let dt = 1.0_f64;
    let fk = feed + kill;

    // Seed: u = 1.0 - 0.5*im, w = 0.25*im
    let mut u = vec![0.0; n];
    let mut w = vec![0.0; n];
    for i in 0..n {
        u[i] = 1.0 - 0.5 * im[i];
        w[i] = 0.25 * im[i];
    }
    let mut u2 = vec![0.0; n];
    let mut w2 = vec![0.0; n];

    for _ in 0..30 {
        for r in 0..height {
            let up = r.saturating_sub(1) * width;
            let here = r * width;
            let down = (r + 1).min(height - 1) * width;
            for c in 0..width {
                let left = c.saturating_sub(1);
                let right = (c + 1).min(width - 1);
                let x = u[here + c];
                let y = w[here + c];
                let uvv = x * y * y;
                // 5-point Laplacian, no-flux border: up + down + left + right - 4*x
                let lap_u = u[up + c] + u[down + c] + u[here + left] + u[here + right] - 4.0 * x;
                let lap_w = w[up + c] + w[down + c] + w[here + left] + w[here + right] - 4.0 * y;
                let nu = x + dt * (du * lap_u - uvv + feed * (1.0 - x));
                let nw = y + dt * (dv * lap_w + uvv - fk * y);
                u2[here + c] = nu.clamp(0.0, 1.0);
                w2[here + c] = nw.clamp(0.0, 1.0);
            }
        }
        std::mem::swap(&mut u, &mut u2);
        std::mem::swap(&mut w, &mut w2);
    }

    let mut mx = 0.0_f64;
    for &x in w.iter() {
        if x > mx {
            mx = x;
        }
    }
    for (o, &x) in out.iter_mut().zip(w.iter()) {
        let v = if mx > EPS { x / mx } else { x };
        *o = v.clamp(0.0, 1.0);
    }
}
