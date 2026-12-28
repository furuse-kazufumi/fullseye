//! `shapefeat._thin`.

/// Douglas–Peucker style thinning of a polyline.
///
/// `points` holds the vertices as consecutive pairs (x0, y0, x1, y1, ...).
/// `out` receives, in order: the number of kept vertices, the kept vertices as
/// pairs (in their original order) and -1.0 up to the end of the buffer.
pub(super) fn kernel(points: &[f64], tol: f64, out: &mut [f64]) {
    let n = points.len() / 2;
    if out.is_empty() {
        return;
    }
    if n == 0 {
        out[0] = 0.0;
        return;
    }

    // keep[[0, -1]] = True
    let mut keep = vec![false; n];
    keep[0] = true;
    keep[n - 1] = true;

    let mut todo: Vec<(usize, usize)> = Vec::new();
    todo.push((0, n - 1));

    while let Some((i, j)) = todo.pop() {
        if j - i < 2 {
            continue;
        }
        // v = P[j] - P[i], L = hypot(*v)
        let v0 = points[2 * j] - points[2 * i];
        let v1 = points[2 * j + 1] - points[2 * i + 1];
        let l = v0.hypot(v1);
        let scaled = l > 1e-9;

        // e over P[i+1:j] - P[i]; argmax takes the FIRST maximum.
        let mut best = f64::NEG_INFINITY;
        let mut k = 0usize;
        for t in (i + 1)..j {
            let d0 = points[2 * t] - points[2 * i];
            let d1 = points[2 * t + 1] - points[2 * i + 1];
            let e = if scaled {
                (v0 * d1 - v1 * d0).abs() / l
            } else {
                d0.hypot(d1)
            };
            if e > best {
                best = e;
                k = t - i - 1;
            }
        }

        if best > tol {
            let mid = i + 1 + k;
            keep[mid] = true;
            todo.push((i, mid));
            todo.push((mid, j));
        }
    }

    let mut count = 0usize;
    for flag in keep.iter() {
        if *flag {
            count += 1;
        }
    }
    out[0] = count as f64;

    let mut w = 1usize;
    for idx in 0..n {
        if keep[idx] {
            out[w] = points[2 * idx];
            out[w + 1] = points[2 * idx + 1];
            w += 2;
        }
    }
    for slot in out.iter_mut().skip(w) {
        *slot = -1.0;
    }
}
