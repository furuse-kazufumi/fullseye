//! `backends_alife.alife_turing`.

// Gray–Gray style reaction–diffusion ("alife" Turing) kernel.
//
// The picture is `height * width` values, row by row.  The Laplacian uses
// `np.roll`, i.e. a periodic (torus) boundary: element i of a rolled axis is
// element i-1 and element 0 is the last one.  Every step reads the previous
// step, so both fields are double buffered.

pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    let n = height * width;
    if n == 0 {
        return;
    }

    // _knob: nan_to_num then clip to [0, 1]
    let a = a.clamp(0.0, 1.0);
    let b = b.clamp(0.0, 1.0);

    // loop invariant scalars, computed once
    let d_a = 0.02;
    let d_h = 0.15 + 1.05 * a;
    let rho = 0.05;
    let rho0 = 0.01;
    let mu_a = 0.10;
    let mu_h = 0.12;
    let dt = 0.1;
    let steps = 5 + (b * 25.0) as usize; // int() truncates towards zero

    // act = 0.5 + 0.5 * clip(x, 0, 1);  inh = ones
    let mut act = vec![0.0; n];
    let mut inh = vec![1.0; n];
    for (o, &x) in act.iter_mut().zip(im.iter()) {
        *o = 0.5 + 0.5 * x.clamp(0.0, 1.0);
    }
    let mut act_n = vec![0.0; n];
    let mut inh_n = vec![0.0; n];

    for _ in 0..steps {
        for r in 0..height {
            let here = r * width;
            // np.roll(..., 1, axis=0): row r-1 with wrap around
            let up = if r == 0 {
                (height - 1) * width
            } else {
                here - width
            };
            // np.roll(..., -1, axis=0): row r+1 with wrap around
            let down = if r + 1 == height { 0 } else { here + width };
            for c in 0..width {
                let left = if c == 0 { width - 1 } else { c - 1 };
                let right = if c + 1 == width { 0 } else { c + 1 };

                let x = act[here + c];
                let h = inh[here + c];
                let a2 = x * x;

                // _lap: shift(+1,0) + shift(-1,0) + shift(0,1) + shift(0,-1) - 4*x
                let lap_a =
                    act[up + c] + act[down + c] + act[here + left] + act[here + right] - 4.0 * x;
                let lap_h =
                    inh[up + c] + inh[down + c] + inh[here + left] + inh[here + right] - 4.0 * h;

                let ra2 = rho * a2;
                act_n[here + c] =
                    (x + dt * (d_a * lap_a + ra2 / (h + 1e-6) - mu_a * x + rho0)).clamp(0.0, 10.0);
                inh_n[here + c] = (h + dt * (d_h * lap_h + ra2 - mu_h * h)).clamp(1e-3, 50.0);
            }
        }
        std::mem::swap(&mut act, &mut act_n);
        std::mem::swap(&mut inh, &mut inh_n);
    }

    // _norm01: global min / max of the activator field
    let mut lo = act[0];
    let mut hi = act[0];
    for &v in act.iter() {
        if v < lo {
            lo = v;
        }
        if v > hi {
            hi = v;
        }
    }
    let range = hi - lo;
    if range <= 1e-9 {
        for (o, &v) in out.iter_mut().zip(act.iter()) {
            *o = v.clamp(0.0, 1.0);
        }
    } else {
        for (o, &v) in out.iter_mut().zip(act.iter()) {
            *o = ((v - lo) / range).clamp(0.0, 1.0);
        }
    }
}
