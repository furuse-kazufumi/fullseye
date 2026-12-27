//! `qrsym._cluster`.

/// Greedy one-pass clustering of the candidate points.
///
/// `cands` holds four values per candidate (r, c, th, tv). A candidate joins the
/// first cluster whose mean position is closer than `2.0 * max(ms, mean_h+v)`
/// (with `ms = (th + tv) / 14.0`), otherwise it starts a new cluster.
///
/// `out` receives the number of clusters in `out[0]`, then five values per
/// cluster (mean_r, mean_c, mean_h, mean_v, count) and 0.0 up to the end.
pub(super) fn kernel(cands: &[f64], out: &mut [f64]) {
    let n_cand = cands.len() / 4;

    // clusters: [sum_r, sum_c, sum_h, sum_v, count]
    let mut sum_r: Vec<f64> = Vec::new();
    let mut sum_c: Vec<f64> = Vec::new();
    let mut sum_h: Vec<f64> = Vec::new();
    let mut sum_v: Vec<f64> = Vec::new();
    let mut count: Vec<usize> = Vec::new();

    for i in 0..n_cand {
        let r = cands[4 * i];
        let c = cands[4 * i + 1];
        let th = cands[4 * i + 2];
        let tv = cands[4 * i + 3];
        let ms = (th + tv) / 14.0;

        let mut joined = false;
        for k in 0..count.len() {
            let n = count[k] as f64;
            let dr = sum_r[k] / n - r;
            let dc = sum_c[k] / n - c;
            let lim = 2.0 * ms.max((sum_h[k] + sum_v[k]) / (14.0 * n));
            if dr.hypot(dc) < lim {
                sum_r[k] += r;
                sum_c[k] += c;
                sum_h[k] += th;
                sum_v[k] += tv;
                count[k] += 1;
                joined = true;
                break;
            }
        }
        if !joined {
            sum_r.push(r);
            sum_c.push(c);
            sum_h.push(th);
            sum_v.push(tv);
            count.push(1);
        }
    }

    for x in out.iter_mut() {
        *x = 0.0;
    }
    if out.is_empty() {
        return;
    }
    out[0] = count.len() as f64;
    for k in 0..count.len() {
        let n = count[k] as f64;
        let base = 1 + 5 * k;
        out[base] = sum_r[k] / n;
        out[base + 1] = sum_c[k] / n;
        out[base + 2] = sum_h[k] / n;
        out[base + 3] = sum_v[k] / n;
        out[base + 4] = n;
    }
}
