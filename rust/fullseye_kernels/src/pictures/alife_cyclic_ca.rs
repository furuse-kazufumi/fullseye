//! `backends_alife.alife_cyclic_ca`.

/// Cyclic (toroidal) cellular automaton, the Rust twin of `alife_cyclic_ca`.
///
/// The picture is quantised to `n_states = 3 + int(a * 9)` levels, then `steps`
/// synchronous updates are applied: a pixel takes the value `(s + 1) % n_states`
/// as soon as at least one of its eight Moore neighbours already holds that
/// value, otherwise it keeps its own. Neighbourhoods wrap around (np.roll).
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    let h = height;
    let w = width;
    let n = h * w;
    if n == 0 {
        return;
    }

    // _knob: nan_to_num then clip to 0..1
    let a = a.clamp(0.0, 1.0);
    let b = b.clamp(0.0, 1.0);
    let n_states = 3 + (a * 9.0) as usize; // 3 + int(a * 9)
    let steps = 1 + (b * 15.0) as usize; // 1 + int(b * 15)
    let ns = n_states as i64;

    // s = np.clip((x * n_states).astype(int64), 0, n_states - 1)
    let mut s = vec![0i64; n];
    let nf = n_states as f64;
    for i in 0..n {
        let q = im[i].clamp(0.0, 1.0) * nf;
        s[i] = (q as i64).clamp(0, ns - 1);
    }

    // Wrap-around neighbour tables: computed once, not per pixel.
    let mut row_up = vec![0usize; h];
    let mut row_dn = vec![0usize; h];
    for r in 0..h {
        row_up[r] = if r == 0 { h - 1 } else { r - 1 } * w;
        row_dn[r] = if r + 1 == h { 0 } else { r + 1 } * w;
    }
    let mut col_l = vec![0usize; w];
    let mut col_r = vec![0usize; w];
    for c in 0..w {
        col_l[c] = if c == 0 { w - 1 } else { c - 1 };
        col_r[c] = if c + 1 == w { 0 } else { c + 1 };
    }

    let mut t = vec![0i64; n];
    for _ in 0..steps {
        for r in 0..h {
            let up = row_up[r];
            let here = r * w;
            let dn = row_dn[r];
            for c in 0..w {
                let v = s[here + c];
                let tgt = (v + 1) % ns;
                let l = col_l[c];
                let rr = col_r[c];
                // _moore_count_equal: how many of the 8 wrapped neighbours equal tgt
                let mut cnt = 0i64;
                cnt += (s[up + l] == tgt) as i64;
                cnt += (s[up + c] == tgt) as i64;
                cnt += (s[up + rr] == tgt) as i64;
                cnt += (s[here + l] == tgt) as i64;
                cnt += (s[here + rr] == tgt) as i64;
                cnt += (s[dn + l] == tgt) as i64;
                cnt += (s[dn + c] == tgt) as i64;
                cnt += (s[dn + rr] == tgt) as i64;
                t[here + c] = if cnt >= 1 { tgt } else { v };
            }
        }
        std::mem::swap(&mut s, &mut t);
    }

    // np.clip(s / float(max(n_states - 1, 1)), 0.0, 1.0)
    let denom = (ns - 1).max(1) as f64;
    for i in 0..n {
        out[i] = ((s[i] as f64) / denom).clamp(0.0, 1.0);
    }
}
