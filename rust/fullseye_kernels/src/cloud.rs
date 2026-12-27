//! Point clouds.

use crate::Error;

/// Whole cells from `origin`, or None outside the range where a double holds every whole number.
fn cell(p: &[f64], origin: &[f64; 3], side: f64) -> Option<[i64; 3]> {
    let mut key = [0; 3];
    for i in 0..3 {
        let x = ((p[i] - origin[i]) / side).floor();
        if !(-9e15..=9e15).contains(&x) {
            return None;
        }
        key[i] = x as i64;
    }
    Some(key)
}

/// The mean of the points (x, y, z one after the other) of every occupied cell of a grid with cells of `side`, in
/// the order of the cell numbers. The points of a cell are added in the order in which they come. `out` has room for
/// as many points as there are; the number of cells comes back.
pub fn thin(points: &[f64], origin: [f64; 3], side: f64, out: &mut [f64]) -> Result<usize, Error> {
    if !points.len().is_multiple_of(3)
        || out.len() != points.len()
        || u32::try_from(points.len() / 3).is_err()
    {
        return Err(Error::Length);
    }
    let mut keys = Vec::with_capacity(points.len() / 3);
    let (mut low, mut high) = ([i64::MAX; 3], [i64::MIN; 3]);
    for p in points.chunks_exact(3) {
        let key = cell(p, &origin, side).ok_or(Error::Number)?;
        for i in 0..3 {
            low[i] = low[i].min(key[i]);
            high[i] = high[i].max(key[i]);
        }
        keys.push(key);
    }
    if keys.is_empty() {
        return Ok(0);
    }
    let sides: Vec<u128> = (0..3).map(|i| (high[i] - low[i]) as u128 + 1).collect();
    // Below 2^64 cells the three numbers and the place of the point fit into one or two words.
    let cells = sides[0]
        .checked_mul(sides[1])
        .and_then(|n| n.checked_mul(sides[2]));
    let mut order: Vec<(u64, u32)>;
    let sorted: Vec<u32> = if cells.is_some_and(|n| n <= 1 << 64) {
        let (y, z) = (sides[1] as u64, sides[2] as u64);
        let word = |k: &[i64; 3]| {
            ((k[0] - low[0]) as u64 * y + (k[1] - low[1]) as u64) * z + (k[2] - low[2]) as u64
        };
        order = keys.iter().zip(0..).map(|(k, i)| (word(k), i)).collect();
        order.sort_unstable();
        order.iter().map(|o| o.1).collect()
    } else {
        let mut places: Vec<u32> = (0..keys.len() as u32).collect();
        places.sort_by_key(|&i| keys[i as usize]);
        places
    };
    let mut count = 0;
    let mut start = 0;
    while start < sorted.len() {
        let key = keys[sorted[start] as usize];
        let mut sum = [0.0; 3];
        let mut stop = start;
        while stop < sorted.len() && keys[sorted[stop] as usize] == key {
            let p = &points[3 * sorted[stop] as usize..][..3];
            for i in 0..3 {
                sum[i] += p[i];
            }
            stop += 1;
        }
        for i in 0..3 {
            out[3 * count + i] = sum[i] / (stop - start) as f64;
        }
        count += 1;
        start = stop;
    }
    Ok(count)
}
