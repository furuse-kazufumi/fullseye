//! The sum over the paths of `stereo._aggregate_dir_into`.

/// The smaller of two finite values, in the form that the compiler turns into vector instructions.
fn smaller(a: f64, b: f64) -> f64 {
    if a < b {
        a
    } else {
        b
    }
}

/// One step along the path: `d` disparities of each of the `rows` pixels side by side.
fn sgm_step(
    prev: &[f64],
    cost: &[f64],
    cur: &mut [f64],
    off: usize,
    stride: usize,
    p1: f64,
    p2: f64,
    rows: usize,
    d: usize,
) {
    for r in 0..rows {
        let before = &prev[r * d..(r + 1) * d];
        let here = &cost[off + r * stride..][..d];
        let now = &mut cur[r * d..(r + 1) * d];
        let least = before.iter().copied().fold(f64::INFINITY, smaller);
        for (n, b) in now.iter_mut().zip(before) {
            *n = smaller(*b, least + p2);
        }
        for (n, b) in now[1..].iter_mut().zip(before) {
            *n = smaller(*n, *b + p1);
        }
        for (n, b) in now.iter_mut().zip(&before[1..]) {
            *n = smaller(*n, *b + p1);
        }
        for (n, c) in now.iter_mut().zip(here) {
            *n = *c + (*n - least);
        }
    }
}

/// Walk along one direction and add the costs to `out`. A walk is `n` steps of `line` values, from `first` on; the
/// `rows` pixels of a step lie `stride` values apart.
struct Walk {
    first: usize,
    n: usize,
    line: usize,
    rows: usize,
    stride: usize,
    back: bool,
}

fn walk(cost: &[f64], d: usize, p1: f64, p2: f64, way: &Walk, out: &mut [f64]) {
    let Walk { rows, stride, .. } = *way;
    let mut prev = vec![0.0; rows * d];
    let mut cur = vec![0.0; rows * d];
    for i in 0..way.n {
        let place = if way.back { way.n - 1 - i } else { i };
        let off = way.first + place * way.line;
        if i == 0 {
            for r in 0..rows {
                cur[r * d..(r + 1) * d].copy_from_slice(&cost[off + r * stride..][..d]);
            }
        } else {
            sgm_step(&prev, cost, &mut cur, off, stride, p1, p2, rows, d);
        }
        for (r, values) in cur.chunks_exact(d).enumerate() {
            for (o, v) in out[off + r * stride..][..d].iter_mut().zip(values) {
                *o += v;
            }
        }
        std::mem::swap(&mut prev, &mut cur);
    }
}

/// `cost`: (height, width, depth). The paths go right and left, with `four` also down and up.
pub(super) fn kernel(
    cost: &[f64],
    height: usize,
    width: usize,
    d: usize,
    four: bool,
    p1: f64,
    p2: f64,
    out: &mut [f64],
) {
    out.fill(0.0);
    for back in [false, true] {
        for r in 0..height {
            let way = Walk {
                first: r * width * d,
                n: width,
                line: d,
                rows: 1,
                stride: 0,
                back,
            };
            walk(cost, d, p1, p2, &way, out);
        }
    }
    for back in [false, true] {
        if four {
            let way = Walk {
                first: 0,
                n: height,
                line: width * d,
                rows: width,
                stride: d,
                back,
            };
            walk(cost, d, p1, p2, &way, out);
        }
    }
}
