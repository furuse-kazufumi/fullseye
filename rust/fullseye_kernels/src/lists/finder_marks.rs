//! `qrsym._finder_candidates`.

const TOL: f64 = 0.6;
const TOLC: f64 = 0.4;

/// `_ratio_ok` on five run lengths; `tot` is their sum (computed once by the caller).
fn tol_ok(l5: &[i64], tot: f64) -> bool {
    if tot < 7.0 {
        return false;
    }
    let u = tot / 7.0;
    let t = TOL * u;
    let three_u = 3.0 * u;
    let three_tolc_u = 3.0 * TOLC * u;
    (l5[0] as f64 - u).abs() < t
        && (l5[1] as f64 - u).abs() < t
        && (l5[2] as f64 - three_u).abs() < three_tolc_u
        && (l5[3] as f64 - u).abs() < t
        && (l5[4] as f64 - u).abs() < t
}

/// `np.searchsorted(st, pos, side="right") - 1`: last run start <= pos.
fn run_index(st: &[i64], pos: f64) -> Option<usize> {
    let mut lo = 0usize;
    let mut hi = st.len();
    while lo < hi {
        let mid = (lo + hi) / 2;
        if (st[mid] as f64) <= pos {
            lo = mid + 1;
        } else {
            hi = mid;
        }
    }
    if lo == 0 {
        None
    } else {
        Some(lo - 1)
    }
}

pub(super) fn kernel(b: &[i64], height: usize, width: usize, out: &mut [f64]) {
    let mut results: Vec<(f64, f64, f64, f64)> = Vec::new();
    if height > 0 && width > 0 {
        // Row runs, row-major: rr, cc, ln, colv.
        let mut rr: Vec<i64> = Vec::new();
        let mut cc: Vec<i64> = Vec::new();
        let mut ln: Vec<i64> = Vec::new();
        let mut colv: Vec<i64> = Vec::new();
        let mut row_ptr: Vec<i64> = Vec::with_capacity(height + 1);
        row_ptr.push(0);
        for r in 0..height {
            let base = r * width;
            let mut c = 0usize;
            while c < width {
                let v = b[base + c];
                let mut len = 1usize;
                while c + len < width && b[base + c + len] == v {
                    len += 1;
                }
                rr.push(r as i64);
                cc.push(c as i64);
                ln.push(len as i64);
                colv.push(v);
                c += len;
            }
            row_ptr.push(rr.len() as i64);
        }
        let n = rr.len();
        // Column runs for every column, computed once.
        let mut col_st: Vec<Vec<i64>> = vec![Vec::new(); width];
        let mut col_ln: Vec<Vec<i64>> = vec![Vec::new(); width];
        let mut col_val: Vec<Vec<i64>> = vec![Vec::new(); width];
        for c in 0..width {
            let mut st = Vec::new();
            let mut lns = Vec::new();
            let mut vals = Vec::new();
            let mut r = 0usize;
            while r < height {
                let v = b[r * width + c];
                let mut len = 1usize;
                while r + len < height && b[(r + len) * width + c] == v {
                    len += 1;
                }
                st.push(r as i64);
                lns.push(len as i64);
                vals.push(v);
                r += len;
            }
            col_st[c] = st;
            col_ln[c] = lns;
            col_val[c] = vals;
        }

        for kk in 0..n.saturating_sub(4) {
            if rr[kk] != rr[kk + 4] || colv[kk] != 1 {
                continue;
            }
            let tot = (ln[kk] + ln[kk + 1] + ln[kk + 2] + ln[kk + 3] + ln[kk + 4]) as f64;
            if !tol_ok(&ln[kk..kk + 5], tot) {
                continue;
            }
            let r = rr[kk];
            let cx = cc[kk + 2] as f64 + (ln[kk + 2] as f64 - 1.0) / 2.0;
            let th = tot;
            let c = (cx.round_ties_even() as i64).clamp(0, (width - 1) as i64) as usize;
            // _cross_check on column c at row r.
            let cst = &col_st[c];
            let cln = &col_ln[c];
            let cval = &col_val[c];
            let idx = match run_index(cst, r as f64) {
                Some(i) => i,
                None => continue,
            };
            if idx < 2 || idx + 2 >= cst.len() || cval[idx] != 1 {
                continue;
            }
            let tv = (cln[idx - 2] + cln[idx - 1] + cln[idx] + cln[idx + 1] + cln[idx + 2]) as f64;
            if !tol_ok(&cln[idx - 2..idx + 3], tv) {
                continue;
            }
            let cy = cst[idx] as f64 + (cln[idx] as f64 - 1.0) / 2.0;
            if !(0.5 < tv / th && tv / th < 2.0) {
                continue;
            }
            let r2 = (cy.round_ties_even() as i64).clamp(0, (height - 1) as i64) as usize;
            let a0 = row_ptr[r2] as usize;
            let a1 = row_ptr[r2 + 1] as usize;
            // _cross_check on row r2 at column cx.
            let idx2 = match run_index(&cc[a0..a1], cx) {
                Some(i) => i,
                None => continue,
            };
            if idx2 < 2 || idx2 + 2 >= a1 - a0 || colv[a0 + idx2] != 1 {
                continue;
            }
            let th2 = (ln[a0 + idx2 - 2]
                + ln[a0 + idx2 - 1]
                + ln[a0 + idx2]
                + ln[a0 + idx2 + 1]
                + ln[a0 + idx2 + 2]) as f64;
            if !tol_ok(&ln[a0 + idx2 - 2..a0 + idx2 + 3], th2) {
                continue;
            }
            let cx2 = cc[a0 + idx2] as f64 + (ln[a0 + idx2] as f64 - 1.0) / 2.0;
            if !(0.5 < th2 / tv && th2 / tv < 2.0) {
                continue;
            }
            results.push((cy, cx2, th2, tv));
        }
    }

    let count = results.len();
    if !out.is_empty() {
        out[0] = count as f64;
        let cap = (out.len() - 1) / 4;
        let written = count.min(cap);
        for i in 0..written {
            let (cy, cx2, th2, tv) = results[i];
            out[1 + 4 * i] = cy;
            out[2 + 4 * i] = cx2;
            out[3 + 4 * i] = th2;
            out[4 + 4 * i] = tv;
        }
        for v in out.iter_mut().skip(1 + 4 * written) {
            *v = 0.0;
        }
    }
}
