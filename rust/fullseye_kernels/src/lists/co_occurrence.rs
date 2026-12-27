//! `numpy_twins.graycomatrix`.

/// `graycomatrix`: grey-level co-occurrence matrix of an integer picture.
///
/// `image` holds `height * width` values row by row; `out` receives
/// `levels * levels * offs.len()` entries, last index fastest.
pub(super) fn kernel(
    image: &[i64],
    height: usize,
    width: usize,
    offs: &[(i64, i64)],
    levels: usize,
    symmetric: bool,
    normed: bool,
    out: &mut [f64],
) {
    let n = offs.len();
    let nl = levels * levels;
    let rows = height as i64;
    let cols = width as i64;
    let w = width as i64;
    let lv = levels as i64;

    for x in out.iter_mut() {
        *x = 0.0;
    }

    // One histogram per distinct offset; equal offsets share it.
    let mut cnt = vec![0.0f64; nl];
    let mut seen: Vec<(i64, i64)> = Vec::new();
    for &off in offs {
        if seen.contains(&off) {
            continue;
        }
        seen.push(off);
        let (orow, ocol) = off;
        let r0 = 0.max(-orow);
        let r1 = rows.min(rows - orow);
        let c0 = 0.max(-ocol);
        let c1 = cols.min(cols - ocol);
        if r1 <= r0 || c1 <= c0 {
            continue;
        }
        cnt.fill(0.0);
        for r in r0..r1 {
            let here = r * w;
            let there = (r + orow) * w + ocol;
            for c in c0..c1 {
                let i = image[(here + c) as usize];
                let j = image[(there + c) as usize];
                if i >= 0 && i < lv && j >= 0 && j < lv {
                    cnt[(i * lv + j) as usize] += 1.0;
                }
            }
        }
        for k in 0..n {
            if offs[k] == off {
                for t in 0..nl {
                    out[t * n + k] = cnt[t];
                }
            }
        }
    }

    if symmetric {
        // P[i,j] += P[j,i], blockwise over the (distance, angle) pairs.
        for i in 0..levels {
            for j in 0..i {
                let p = (i * levels + j) * n;
                let q = (j * levels + i) * n;
                for t in 0..n {
                    let s = out[p + t] + out[q + t];
                    out[p + t] = s;
                    out[q + t] = s;
                }
            }
            let p = (i * levels + i) * n;
            for t in 0..n {
                out[p + t] *= 2.0;
            }
        }
    }

    if normed {
        for k in 0..n {
            let mut s = 0.0;
            for t in 0..nl {
                s += out[t * n + k];
            }
            if s == 0.0 {
                s = 1.0;
            }
            for t in 0..nl {
                out[t * n + k] /= s;
            }
        }
    }
}
