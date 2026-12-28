//! `backends_alife.alife_reaction_bz`.

/// BZ reaction: a three-state cellular automaton (rest / excited / refractory)
/// run on a torus. `a` sets how many excited neighbours wake a resting pixel,
/// `b` how many steps are taken.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    let n = height * width;
    if n == 0 {
        return;
    }
    let a = a.clamp(0.0, 1.0);
    let b = b.clamp(0.0, 1.0);
    let thr = 1 + (a * 3.0) as i64; // 1..4 excited neighbours needed to fire
    let steps = 1 + (b * 20.0) as i64; // 1..21 steps

    // states: 0 = rest, 1 = excited, 2 = refractory
    let mut cur = vec![0i64; n];
    for i in 0..n {
        let x = im[i].clamp(0.0, 1.0);
        cur[i] = if x > 2.0 / 3.0 {
            1
        } else if x > 1.0 / 3.0 {
            2
        } else {
            0
        };
    }
    let mut nxt = vec![0i64; n];
    // hor[r][c] = number of excited horizontal neighbours (left + right, wrapping)
    let mut hor = vec![0i64; n];

    for _ in 0..steps {
        for r in 0..height {
            let base = r * width;
            if width == 1 {
                hor[base] = 2 * on(cur[base]);
            } else {
                hor[base] = on(cur[base + width - 1]) + on(cur[base + 1]);
                for c in 1..width - 1 {
                    hor[base + c] = on(cur[base + c - 1]) + on(cur[base + c + 1]);
                }
                hor[base + width - 1] = on(cur[base + width - 2]) + on(cur[base]);
            }
        }
        for r in 0..height {
            let up = if r == 0 { height - 1 } else { r - 1 };
            let here = r;
            let down = if r + 1 == height { 0 } else { r + 1 };
            let upb = up * width;
            let hereb = here * width;
            let downb = down * width;
            for c in 0..width {
                // Moore neighbourhood with wrap-around: the four diagonal taps are
                // the horizontal counts of the rows above and below, the two
                // horizontal taps are the count of this row, and the two vertical
                // taps are the pixels directly above and below.
                let n_exc = hor[upb + c]
                    + hor[downb + c]
                    + hor[hereb + c]
                    + on(cur[upb + c])
                    + on(cur[downb + c]);
                nxt[hereb + c] = if cur[hereb + c] == 1 {
                    2
                } else if cur[hereb + c] == 2 {
                    0
                } else if n_exc >= thr {
                    1
                } else {
                    0
                };
            }
        }
        std::mem::swap(&mut cur, &mut nxt);
    }

    for (o, x) in out.iter_mut().zip(cur.iter()) {
        *o = (*x as f64) / 2.0;
    }
}

fn on(state: i64) -> i64 {
    i64::from(state == 1)
}
