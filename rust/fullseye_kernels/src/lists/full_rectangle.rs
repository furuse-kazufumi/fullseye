//! `arrayform.max_all_ones_rect`.

pub(super) fn kernel(m: &[i64], height: usize, width: usize, out: &mut [f64]) {
    let w = width;

    // `height` of the Python code: number of ones ending at each column of the row.
    let mut hist = vec![0i64; w];
    // stack of (start_col, bar_height); heights are non-increasing from bottom to top.
    let mut stack: Vec<(usize, i64)> = Vec::with_capacity(w + 1);
    // best = (area, top, left, bottom, right); None while no one was seen.
    let mut best: Option<(i64, i64, i64, i64, i64)> = None;

    for r in 0..height {
        let row = &m[r * w..(r + 1) * w];
        for (h, &v) in hist.iter_mut().zip(row) {
            *h = if v != 0 { *h + 1 } else { 0 };
        }

        stack.clear();
        for i in 0..=w {
            // `cur = int(height[i]) if i < w else 0`
            let cur: i64 = if i < w { hist[i] } else { 0 };
            let mut start = i;
            while !stack.is_empty() && stack[stack.len() - 1].1 > cur {
                let (idx, hgt) = match stack.pop() {
                    Some(top) => top,
                    None => break,
                };
                let area = hgt * (i - idx) as i64;
                if hgt > 0 && best.is_none_or(|b| area > b.0) {
                    best = Some((area, r as i64 - hgt + 1, idx as i64, r as i64, i as i64 - 1));
                }
                start = idx;
            }
            stack.push((start, cur));
        }
    }

    let values: [f64; 4] = match best {
        None => [-1.0; 4],
        Some((_, top, left, bottom, right)) => {
            [top as f64, left as f64, bottom as f64, right as f64]
        }
    };
    out.iter_mut().zip(values.iter()).for_each(|(o, &v)| *o = v);
}
