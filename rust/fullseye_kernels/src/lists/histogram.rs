//! The counts of `numpy.histogram` for bars of equal width and a given range.

/// `edges`: the borders from numpy, one more than bars. A value counts in the bar with `edge[i] <= value < edge[i + 1]`, the last bar
/// also takes its upper border; other values and not-a-number do not count. False when the bars are too narrow to be told apart safely.
pub(super) fn kernel(values: &[f64], edges: &[f64], out: &mut [f64]) -> bool {
    let bars = out.len();
    let (first, last) = (edges[0], edges[bars]);
    let width = (last - first) / bars as f64;
    // The place from the division is then off by one bar at most, and the borders decide, as in numpy.
    if !(width.is_finite() && width > 1e-9 * first.abs().max(last.abs()) && width > 1e-250) {
        return false;
    }
    let scale = bars as f64 / (last - first);
    // Four tables in turn: equal neighbours do not wait for each other.
    let mut tables = vec![0u64; bars * 4];
    let (a, rest) = tables.split_at_mut(bars);
    let (b, rest) = rest.split_at_mut(bars);
    let (c, d) = rest.split_at_mut(bars);
    let add = |table: &mut [u64], x: f64| {
        if x >= first && x <= last {
            let mut i = (((x - first) * scale) as usize).min(bars - 1);
            if x < edges[i] {
                i -= 1; // not below edges[0], so i > 0
            } else if i + 1 < bars && x >= edges[i + 1] {
                i += 1;
            }
            table[i] += 1;
        }
    };
    let mut fours = values.chunks_exact(4);
    for v in &mut fours {
        add(a, v[0]);
        add(b, v[1]);
        add(c, v[2]);
        add(d, v[3]);
    }
    for &x in fours.remainder() {
        add(a, x);
    }
    for (i, o) in out.iter_mut().enumerate() {
        *o = (a[i] + b[i] + c[i] + d[i]) as f64;
    }
    true
}
