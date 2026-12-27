//! `_persistence_map`: the persistence of the peak that each pixel belongs to.

/// 0-dimensional persistence map: every pixel gets the persistence of the peak it
/// belongs to (threshold free), via a descending union-find over the values.
pub(super) fn kernel(
    x: &[f64],
    order: &[i64],
    height: usize,
    width: usize,
    a: f64,
    eight: bool,
    out: &mut [f64],
) {
    let n = height * width;
    if n == 0 {
        return;
    }
    let mut parent = vec![-1i64; n];
    let mut birth = vec![0.0f64; n];
    let mut pers = vec![0.0f64; n];
    let mut root_of = vec![-1i64; n];
    let mut low: Vec<i64> = (0..n as i64).collect();
    let mut seen = vec![false; n];
    let offs: [(i64, i64); 8] = [
        (-1, 0),
        (1, 0),
        (0, -1),
        (0, 1),
        (-1, -1),
        (-1, 1),
        (1, -1),
        (1, 1),
    ];
    let cnt = if eight { 8 } else { 4 };
    let (h, w) = (height as i64, width as i64);
    let mut start = 0;
    while start < n {
        let level = x[order[start] as usize];
        let mut stop = start + 1;
        while stop < n && x[order[stop] as usize] == level {
            stop += 1;
        }
        for t in start..stop {
            let p = order[t] as usize;
            let y0 = p as i64 / w;
            let x0 = p as i64 % w;
            parent[p] = p as i64;
            birth[p] = level;
            seen[p] = true;
            for k in 0..cnt {
                let (dy, dx) = offs[k];
                let (yy, xx) = (y0 + dy, x0 + dx);
                if yy < 0 || yy >= h || xx < 0 || xx >= w {
                    continue;
                }
                let q = (yy * w + xx) as usize;
                if !seen[q] {
                    continue;
                }
                let rp = find(&mut parent, p);
                let rq = find(&mut parent, q);
                if rp == rq {
                    continue;
                }
                let (keep, die) =
                    if birth[rp] > birth[rq] || (birth[rp] == birth[rq] && low[rp] < low[rq]) {
                        (rp, rq)
                    } else {
                        (rq, rp)
                    };
                pers[die] = birth[die] - level;
                parent[die] = keep as i64;
                if birth[keep] == level {
                    low[keep] = low[keep].min(low[die]);
                }
            }
        }
        for t in start..stop {
            let p = order[t] as usize;
            root_of[p] = find(&mut parent, p) as i64;
        }
        start = stop;
    }
    let mut mx = x[0];
    let mut mn = x[0];
    for i in 1..n {
        let v = x[i];
        if v.is_nan() || v > mx {
            mx = v;
        }
        if v.is_nan() || v < mn {
            mn = v;
        }
    }
    let span = mx - mn;
    for i in 0..n {
        if parent[i] == i as i64 && pers[i] == 0.0 {
            pers[i] = span;
        }
    }
    let floor = a.clamp(0.0, 1.0) * span;
    let denom = if 1e-12 > span { 1e-12 } else { span };
    for i in 0..n {
        let mut v = pers[root_of[i] as usize];
        if v < floor {
            v = 0.0;
        }
        if x[i] <= mn {
            v = 0.0;
        }
        out[i] = (v / denom).clamp(0.0, 1.0);
    }
}

fn find(parent: &mut [i64], mut i: usize) -> usize {
    while parent[i] != i as i64 {
        parent[i] = parent[parent[i] as usize];
        i = parent[i] as usize;
    }
    i
}
