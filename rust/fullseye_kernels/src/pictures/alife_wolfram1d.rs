//! `backends_alife2.alife_wolfram1d`.

/// Elementary (Wolfram) one-dimensional cellular automaton grown down the rows of a picture.
///
/// The first picture row seeds the automaton (`> 0.5` is "alive"); if that row is empty a
/// single seed is placed in the middle column, and `b` additionally forces a block of
/// alive cells at the left.  Every following row is one circular elementary step.
const ELEMENTARY_RULES: [i64; 12] = [30, 90, 110, 184, 150, 250, 54, 60, 45, 105, 0, 255];

pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    if height == 0 || width == 0 {
        return;
    }

    // _knob: clip both settings into 0..1.
    let a = a.clamp(0.0, 1.0);
    let b = b.clamp(0.0, 1.0);

    // rule = _ELEMENTARY_RULES[min(int(a * len), len - 1)]
    let n_rules = ELEMENTARY_RULES.len();
    let rule = ELEMENTARY_RULES[((a * n_rules as f64) as usize).min(n_rules - 1)];

    // The 16 possible neighbourhoods 4*left + 2*centre + right, resolved once.
    let mut table = [0.0f64; 16];
    for k in 0..16usize {
        table[k] = if ((rule >> k) & 1) != 0 { 1.0 } else { 0.0 };
    }

    // row = x[0] > 0.5
    let mut cur = vec![0.0f64; width];
    let mut any = false;
    for i in 0..width {
        if im[i] > 0.5 {
            cur[i] = 1.0;
            any = true;
        }
    }
    if !any {
        cur[width / 2] = 1.0;
    }

    // b -> initial density: row[(arange(extra) * w) // extra] = True
    let extra = (b * (width / 2) as f64) as usize;
    if extra > 0 {
        for k in 0..extra {
            cur[(k * width) / extra] = 1.0;
        }
    }

    // out[0] = row
    for i in 0..width {
        out[i] = cur[i];
    }

    let mut nxt = vec![0.0f64; width];
    for t in 1..height {
        // _elementary_step with circular neighbours: read `cur`, write `nxt`.
        for i in 0..width {
            let left = if i == 0 { cur[width - 1] } else { cur[i - 1] };
            let right = if i == width - 1 { cur[0] } else { cur[i + 1] };
            let idx = (4.0 * left + 2.0 * cur[i] + right) as usize;
            nxt[i] = table[idx];
        }
        std::mem::swap(&mut cur, &mut nxt);
        let base = t * width;
        for i in 0..width {
            out[base + i] = cur[i];
        }
    }
}
