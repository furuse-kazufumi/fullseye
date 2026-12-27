//! `ocrclassic._line_rows`.

/// `np.median`: the middle value for an odd count, the mean of the two middle
/// values for an even count.
fn median(vals: &mut [f64]) -> f64 {
    if vals.is_empty() {
        return f64::NAN;
    }
    vals.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let n = vals.len();
    if !n.is_multiple_of(2) {
        vals[n / 2]
    } else {
        (vals[n / 2 - 1] + vals[n / 2]) / 2.0
    }
}

/// One entry of the row profile `v[r] = max(ink[r, c0:c1])`.
/// Only the rows that are really asked for are scanned, so no row is reduced twice.
fn row_max(ink: &[f64], height: usize, width: usize, c0: usize, c1: usize, r: i64) -> f64 {
    if r < 0 || r as usize >= height || c0 >= c1 {
        return 0.0;
    }
    let base = r as usize * width;
    let mut m = ink[base + c0];
    for c in (c0 + 1)..c1 {
        let x = ink[base + c];
        if x > m {
            m = x;
        }
    }
    m
}

/// Median top / median bottom line of every tall enough box.
pub(super) fn kernel(ink: &[f64], height: usize, width: usize, boxes: &[i64], out: &mut [f64]) {
    let n = boxes.len() / 4;

    // hmax = max(b[2] - b[0]) over all boxes: computed once, not per box.
    let mut hmax: i64 = i64::MIN;
    for i in 0..n {
        let d = boxes[4 * i + 2] - boxes[4 * i];
        if d > hmax {
            hmax = d;
        }
    }
    let limit = 0.75 * hmax as f64;

    let mut tops: Vec<f64> = Vec::with_capacity(n);
    let mut bots: Vec<f64> = Vec::with_capacity(n);

    for i in 0..n {
        let br0 = boxes[4 * i];
        let bc0 = boxes[4 * i + 1];
        let br1 = boxes[4 * i + 2];
        let bc1 = boxes[4 * i + 3];
        if ((br1 - br0) as f64) < limit {
            continue;
        }
        let c0 = bc0.clamp(0, width as i64) as usize;
        let c1 = bc1.clamp(0, width as i64) as usize;

        let rt = br0;
        let rl = br1 - 1;

        // v0 = v[rt - 1] if rt > 0 else 0.0 ; v1 = v[rt]
        let v0 = if rt > 0 {
            row_max(ink, height, width, c0, c1, rt - 1)
        } else {
            0.0
        };
        let v1 = row_max(ink, height, width, c0, c1, rt);
        let top = if v1 > v0 {
            (rt as f64 - 0.5) + (0.5 - v0) / (v1 - v0)
        } else {
            rt as f64
        };
        tops.push(top.clamp(rt as f64 - 0.5, rt as f64 + 0.5));

        // w1 = v[rl] ; w2 = v[rl + 1] if rl + 1 < H else 0.0
        let w1 = row_max(
            ink,
            height,
            width,
            c0,
            c1,
            if rl < 0 { height as i64 - 1 } else { rl },
        );
        let w2 = if (rl + 1) < height as i64 {
            row_max(ink, height, width, c0, c1, rl + 1)
        } else {
            0.0
        };
        let bot = if w1 > w2 {
            (rl as f64 + 0.5) + (w1 - 0.5) / (w1 - w2)
        } else {
            (rl + 1) as f64
        };
        bots.push(bot.clamp(rl as f64 + 0.5, rl as f64 + 1.5));
    }

    out[0] = median(&mut tops);
    out[1] = median(&mut bots);
}
