//! `complexops.phase_unwrap`.

use crate::regions::root;

const TWO_PI: f64 = std::f64::consts::TAU;
const PI: f64 = std::f64::consts::PI;

/// `_wrap`: map a phase into (-pi, pi].
fn wrap(x: f64) -> f64 {
    let y = x - TWO_PI * ((x + PI) / TWO_PI).floor();
    if y <= -PI {
        y + TWO_PI
    } else {
        y
    }
}

/// `int(round(x))`: numpy rounds halves to even.
fn round_i(x: f64) -> i64 {
    let f = x.floor();
    let d = x - f;
    if d < 0.5 {
        f as i64
    } else if d > 0.5 {
        f as i64 + 1
    } else {
        let h = f as i64;
        if h % 2 == 0 {
            h
        } else {
            h + 1
        }
    }
}

/// `_herraez_reliability`: 1 / max(sqrt(energy), 1e-12) on the interior, 0 on the border.
fn reliability(phi: &[f64], height: usize, width: usize) -> Vec<f64> {
    let mut r = vec![0.0; phi.len()];
    if height < 3 || width < 3 {
        return r;
    }
    for i in 1..height - 1 {
        for j in 1..width - 1 {
            let c = phi[i * width + j];
            let mut energy = 0.0;
            for (l, rr) in [
                (phi[i * width + j - 1], phi[i * width + j + 1]),
                (phi[(i - 1) * width + j], phi[(i + 1) * width + j]),
                (phi[(i - 1) * width + j - 1], phi[(i + 1) * width + j + 1]),
                (phi[(i - 1) * width + j + 1], phi[(i + 1) * width + j - 1]),
            ] {
                let t = wrap(l - c) - wrap(c - rr);
                energy += t * t;
            }
            r[i * width + j] = 1.0 / energy.sqrt().max(1e-12);
        }
    }
    r
}

pub(super) fn kernel(im: &[f64], height: usize, width: usize, out: &mut [f64]) {
    let n = height * width;
    let phi: Vec<f64> = im.iter().map(|&x| wrap(x)).collect();

    if n <= 1 {
        out.copy_from_slice(&phi);
        return;
    }
    if height == 1 || width == 1 {
        // np.unwrap along the long axis: every step adds a difference wrapped to (-pi, pi].
        let mut acc = phi[0];
        out[0] = acc;
        for k in 1..n {
            let (prev, cur) = if height == 1 {
                (k - 1, k)
            } else {
                ((k - 1) * width, k * width)
            };
            acc += wrap(phi[cur] - phi[prev]);
            out[k] = acc;
        }
        return;
    }

    let r = reliability(&phi, height, width);

    // Edge list, in the order of the Python code: horizontal edges row by row, then vertical.
    let mut edge_a: Vec<usize> = Vec::with_capacity(n);
    let mut edge_b: Vec<usize> = Vec::with_capacity(n);
    for i in 0..height {
        let base = i * width;
        for j in 0..width - 1 {
            edge_a.push(base + j);
            edge_b.push(base + j + 1);
        }
    }
    for i in 0..height - 1 {
        let (top, bot) = (i * width, (i + 1) * width);
        for j in 0..width {
            edge_a.push(top + j);
            edge_b.push(bot + j);
        }
    }
    let m = edge_a.len();
    let edge_rel: Vec<f64> = (0..m).map(|e| r[edge_a[e]] + r[edge_b[e]]).collect();

    // Stable sort on -edge_rel: most reliable edge first, equal ones keep their order.
    let mut order: Vec<usize> = (0..m).collect();
    order.sort_by(|&x, &y| edge_rel[y].total_cmp(&edge_rel[x]));

    // Weighted union-find. `pot[x]` is inc(x) - inc(root(x)); the member lists of a
    // component are merged small into large, so every value is rewritten O(log n) times.
    let mut parent: Vec<usize> = (0..n).collect();
    let mut size: Vec<usize> = vec![1; n];
    let mut pot: Vec<i64> = vec![0; n];
    let mut members: Vec<Vec<usize>> = (0..n).map(|i| vec![i]).collect();
    let inv_two_pi = 1.0 / TWO_PI;
    let mut merges = 0usize;
    for &e in &order {
        let (a, b) = (edge_a[e], edge_b[e]);
        let ra = root(&mut parent, a);
        let rb = root(&mut parent, b);
        if ra == rb {
            continue;
        }
        // enforce inc(a) - inc(b) = M so the merged phase difference lands in (-pi, pi]
        let m = round_i((phi[b] - phi[a]) * inv_two_pi);
        let (big, small, shift) = if size[ra] >= size[rb] {
            (ra, rb, pot[a] - pot[b] - m)
        } else {
            (rb, ra, pot[b] - pot[a] + m)
        };
        parent[small] = big;
        for &x in &members[small] {
            pot[x] += shift;
        }
        let mut moved = std::mem::take(&mut members[small]);
        members[big].append(&mut moved);
        size[big] += size[small];
        merges += 1;
        if merges == n - 1 {
            break;
        }
    }

    // out = phi + 2*pi*inc, inc being each pixel's increment to its group root.
    for i in 0..n {
        out[i] = phi[i] + TWO_PI * (pot[i] as f64);
    }
}
