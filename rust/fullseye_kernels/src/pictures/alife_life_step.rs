//! `backends_alife.alife_life_step`.

/// Born-neighbour counts of the four rule sets (unused slots are never read).
const BORN: [[i64; 5]; 4] = [
    [3, 0, 0, 0, 0],
    [3, 6, 0, 0, 0],
    [3, 6, 7, 8, 0],
    [2, 0, 0, 0, 0],
];
/// Survive-neighbour counts of the four rule sets (rule 3 has an empty set).
const SURV: [[i64; 5]; 4] = [
    [2, 3, 0, 0, 0],
    [2, 3, 0, 0, 0],
    [3, 4, 6, 7, 8],
    [0, 0, 0, 0, 0],
];
const BORN_N: [usize; 4] = [1, 2, 4, 1];
const SURV_N: [usize; 4] = [2, 2, 5, 0];

/// `np.nan_to_num` followed by `np.clip(t, 0.0, 1.0)`.
fn knob(t: f64) -> f64 {
    let t = if t.is_nan() {
        0.0
    } else if t.is_infinite() {
        if t > 0.0 {
            1.0
        } else {
            0.0
        }
    } else {
        t
    };
    if t < 0.0 {
        0.0
    } else if t > 1.0 {
        1.0
    } else {
        t
    }
}

/// One "alife" life step: threshold the picture, then run the cellular automaton
/// with a wrapping (toroidal) Moore neighbourhood for `gens` generations.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    let a = knob(a);
    let b = knob(b);
    // min(int(a * 4), 3)
    let rule = (((a * 4.0) as i64).min(3).max(0)) as usize;
    // gens = 1 + int(b * 9)
    let gens = 1 + (((b * 9.0) as i64).max(0)) as usize;
    let born = &BORN[rule][..BORN_N[rule]];
    let surv = &SURV[rule][..SURV_N[rule]];

    let mut cur: Vec<f64> = vec![0.0; im.len()];
    let mut nxt = vec![0.0; im.len()];
    for (o, x) in cur.iter_mut().zip(im.iter()) {
        let v = (*x).clamp(0.0, 1.0);
        *o = if v > 0.5 { 1.0 } else { 0.0 };
    }

    for _ in 0..gens {
        for r in 0..height {
            let up = (if r == 0 { height - 1 } else { r - 1 }) * width;
            let mid = r * width;
            let dn = (if r == height - 1 { 0 } else { r + 1 }) * width;
            for c in 0..width {
                let l = if c == 0 { width - 1 } else { c - 1 };
                let rr = if c == width - 1 { 0 } else { c + 1 };
                // _moore_sum in the order of _MOORE (all taps are 0.0/1.0, so exact).
                let mut acc = 0.0;
                acc += cur[up + l];
                acc += cur[up + c];
                acc += cur[up + rr];
                acc += cur[mid + l];
                acc += cur[mid + rr];
                acc += cur[dn + l];
                acc += cur[dn + c];
                acc += cur[dn + rr];
                let n = acc as i64;
                let alive = cur[mid + c] > 0.5;
                let mut v = 0.0;
                if alive {
                    for &k in surv {
                        if n == k {
                            v = 1.0;
                            break;
                        }
                    }
                } else {
                    for &k in born {
                        if n == k {
                            v = 1.0;
                            break;
                        }
                    }
                }
                nxt[mid + c] = v;
            }
        }
        std::mem::swap(&mut cur, &mut nxt);
    }

    for (o, x) in out.iter_mut().zip(cur.iter()) {
        *o = (*x).clamp(0.0, 1.0);
    }
}
