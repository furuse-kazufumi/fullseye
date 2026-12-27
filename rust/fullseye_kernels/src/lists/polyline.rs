//! `imagedraw._polyline_mask`: the pixels on straight lines between points.

/// `points`: x, y of each point. False when a line has more steps than a float can count.
pub(super) fn kernel(points: &[f64], height: usize, width: usize, out: &mut [f64]) -> bool {
    out.fill(0.0);
    let (h, w) = (height as f64, width as f64);
    for (p, q) in points.chunks_exact(2).zip(points.chunks_exact(2).skip(1)) {
        let ((x0, y0), (dx, dy)) = ((p[0], p[1]), (q[0] - p[0], q[1] - p[1]));
        let steps = dx.abs().max(dy.abs()).ceil();
        // also false for nan
        let countable = steps < 1e15;
        if !countable {
            return false;
        }
        let Some((t0, t1)) = clip(x0, y0, dx, dy, w, h) else {
            continue;
        };
        let (from, to) = if steps < 1.0 {
            (0.0, 0.0)
        } else {
            (
                (t0 * steps).floor().max(0.0),
                (t1 * steps).ceil().min(steps),
            )
        };
        let mut k = from;
        while k <= to {
            let t = if steps < 1.0 { 0.0 } else { k / steps };
            let x = (x0 + t * dx).round_ties_even();
            let y = (y0 + t * dy).round_ties_even();
            if x >= 0.0 && x < w && y >= 0.0 && y < h {
                out[y as usize * width + x as usize] = 1.0;
            }
            k += 1.0;
        }
    }
    true
}

/// The part of the line inside the picture (Liang-Barsky), as two values between 0 and 1.
fn clip(x0: f64, y0: f64, dx: f64, dy: f64, w: f64, h: f64) -> Option<(f64, f64)> {
    let (mut t0, mut t1) = (0.0, 1.0);
    let sides = [
        (-dx, x0 + 0.5),
        (dx, w - 0.5 - x0),
        (-dy, y0 + 0.5),
        (dy, h - 0.5 - y0),
    ];
    for (p, q) in sides {
        if p == 0.0 {
            if q < 0.0 {
                return None;
            }
            continue;
        }
        let r = q / p;
        if p < 0.0 {
            if r > t1 {
                return None;
            }
            if r > t0 {
                t0 = r;
            }
        } else {
            if r < t0 {
                return None;
            }
            if r < t1 {
                t1 = r;
            }
        }
    }
    Some((t0, t1))
}
