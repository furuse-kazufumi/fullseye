//! `shapematch._nms_from_map`.

/// Column of the largest value of a row, the first one of equal values.
fn best_of(row: &[f64]) -> usize {
    let mut best = 0;
    for (c, v) in row.iter().enumerate() {
        if *v > row[best] {
            best = c;
        }
    }
    best
}

/// The best places of a map of scores, each at least `distance` away from the ones before. `out`: their number, then
/// score, row and column of each. Only the rows that a place has cleared are read again.
pub(super) fn kernel(map: &[f64], width: usize, least: f64, distance: usize, out: &mut [f64]) {
    let mut map = map.to_vec();
    let mut best: Vec<usize> = map.chunks_exact(width).map(best_of).collect();
    let most = (out.len() - 1) / 3;
    let mut count = 0;
    while count < most {
        let mut r = 0;
        for i in 1..best.len() {
            if map[i * width + best[i]] > map[r * width + best[r]] {
                r = i;
            }
        }
        let c = best[r];
        let score = map[r * width + c];
        if score < least.max(0.0) {
            break;
        }
        out[1 + 3 * count..4 + 3 * count].copy_from_slice(&[score, r as f64, c as f64]);
        count += 1;
        let columns = c.saturating_sub(distance)..c.saturating_add(distance + 1).min(width);
        let rows = r.saturating_sub(distance)..r.saturating_add(distance + 1).min(best.len());
        for i in rows {
            let row = &mut map[i * width..(i + 1) * width];
            row[columns.clone()].fill(-1.0);
            if columns.contains(&best[i]) {
                best[i] = best_of(row);
            }
        }
    }
    out[0] = count as f64;
}
