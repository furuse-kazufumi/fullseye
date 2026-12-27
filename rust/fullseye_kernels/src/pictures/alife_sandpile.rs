//! `backends_alife2.alife_sandpile`.

/// Abelian sandpile relaxation of a picture: `a` sets the grain count, `b` the sweep count.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    const RELAX_CAP: i64 = 4000;
    const SANDPILE_BUDGET: i64 = 8_000_000;

    let size = height * width;
    let a = a.clamp(0.0, 1.0);
    let b = b.clamp(0.0, 1.0);
    // grains = 4 + int(a * 12); int() truncates towards zero, a * 12 >= 0.
    let grains = 4 + (a * 12.0) as i64;
    let grains_f = grains as f64;

    // h = np.rint(x * grains).astype(np.int64)
    let mut cur = vec![0i64; size];
    for (dst, &x) in cur.iter_mut().zip(im.iter()) {
        *dst = rint_ties_even(x * grains_f) as i64;
    }

    let cap: i64 = if b >= 0.9 {
        let n = if size == 0 { 1 } else { size as i64 };
        RELAX_CAP.min((SANDPILE_BUDGET / n).max(1))
    } else {
        1 + (b * 50.0) as i64
    };

    let mut nxt = vec![0i64; size];
    let mut u = vec![0i64; size];
    let mut used: i64 = 0;
    while used < cap {
        // unstable = h >= 4, computed once per cell
        let mut any = false;
        for (ui, &v) in u.iter_mut().zip(cur.iter()) {
            let flag = if v >= 4 { 1 } else { 0 };
            *ui = flag;
            any |= flag != 0;
        }
        if !any {
            break;
        }
        // h - 4*u + the four open (zero outside) shifts, read synchronously
        for r in 0..height {
            let base = r * width;
            let has_up = r != 0;
            let has_down = r + 1 != height;
            let up = if has_up { base - width } else { base };
            let down = if has_down { base + width } else { base };
            for c in 0..width {
                let i = base + c;
                let mut n = cur[i] - 4 * u[i];
                if has_up {
                    n += u[up + c];
                }
                if has_down {
                    n += u[down + c];
                }
                if c != 0 {
                    n += u[i - 1];
                }
                if c + 1 != width {
                    n += u[i + 1];
                }
                nxt[i] = n;
            }
        }
        std::mem::swap(&mut cur, &mut nxt);
        used += 1;
    }

    let mut mx: i64 = 0;
    for &v in cur.iter() {
        if v > mx {
            mx = v;
        }
    }
    if mx <= 0 {
        for o in out.iter_mut() {
            *o = 0.0;
        }
    } else {
        let m = mx as f64;
        for (o, &v) in out.iter_mut().zip(cur.iter()) {
            *o = (v as f64 / m).clamp(0.0, 1.0);
        }
    }
}

/// np.rint: halves go to the even neighbour.
fn rint_ties_even(x: f64) -> f64 {
    let f = x.floor();
    let frac = x - f;
    if frac < 0.5 {
        f
    } else if frac > 0.5 {
        f + 1.0
    } else if f % 2.0 == 0.0 {
        f
    } else {
        f + 1.0
    }
}
