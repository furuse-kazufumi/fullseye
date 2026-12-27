//! `blob2d._reconstruct_by_dilation`.

/// Neighbours used by the forward raster scan: the row above and the left one.
const BEFORE: [(i64, i64); 4] = [(-1, -1), (-1, 0), (-1, 1), (0, -1)];
/// Neighbours used by the backward raster scan: the right one and the row below.
const AFTER: [(i64, i64); 4] = [(0, 1), (1, -1), (1, 0), (1, 1)];
/// All eight neighbours, in the order the Python builds them.
const ALL: [(i64, i64); 8] = [
    (-1, -1),
    (-1, 0),
    (-1, 1),
    (0, -1),
    (0, 1),
    (1, -1),
    (1, 0),
    (1, 1),
];

pub(super) fn kernel(seed: &[f64], mask: &[f64], height: usize, width: usize, out: &mut [f64]) {
    let h = height as i64;
    let w = width as i64;
    let n = height * width;
    // out = np.minimum(seed, mask)
    for i in 0..n {
        out[i] = seed[i].min(mask[i]);
    }
    if width == 0 {
        return;
    }
    // Forward raster scan: every pixel takes the largest value already reached
    // at its upper/left neighbours, limited by its own mask value.
    for r in 0..height {
        let here = r * width;
        let row = r as i64;
        for c in 0..width {
            let i = here + c;
            let mut value = out[i];
            for &(dr, dc) in BEFORE.iter() {
                let rr = row + dr;
                let cc = c as i64 + dc;
                if rr >= 0 && rr < h && cc >= 0 && cc < w {
                    let v = out[rr as usize * width + cc as usize];
                    if v > value {
                        value = v;
                    }
                }
            }
            if value > out[i] {
                out[i] = value.min(mask[i]);
            }
        }
    }
    // Backward raster scan, same with the lower/right neighbours.
    for r in (0..height).rev() {
        let here = r * width;
        let row = r as i64;
        for c in (0..width).rev() {
            let i = here + c;
            let mut value = out[i];
            for &(dr, dc) in AFTER.iter() {
                let rr = row + dr;
                let cc = c as i64 + dc;
                if rr >= 0 && rr < h && cc >= 0 && cc < w {
                    let v = out[rr as usize * width + cc as usize];
                    if v > value {
                        value = v;
                    }
                }
            }
            if value > out[i] {
                out[i] = value.min(mask[i]);
            }
        }
    }
    // Seed the FIFO with the pixels that have a neighbour still below them.
    let mut queued = vec![false; n];
    let mut queue: std::collections::VecDeque<usize> = std::collections::VecDeque::new();
    for r in 0..height {
        let row = r as i64;
        for c in 0..width {
            let i = row as usize * width + c;
            let value = out[i];
            for &(dr, dc) in ALL.iter() {
                let rr = row + dr;
                let cc = c as i64 + dc;
                if rr < 0 || rr >= h || cc < 0 || cc >= w {
                    continue;
                }
                let j = rr as usize * width + cc as usize;
                if out[j] < value && out[j] < mask[j] {
                    queue.push_back(i);
                    queued[i] = true;
                    break;
                }
            }
        }
    }
    // Grow: a pixel spreads min(its value, mask of the neighbour) outwards.
    while let Some(i) = queue.pop_front() {
        queued[i] = false;
        let value = out[i];
        let row = (i / width) as i64;
        let col = (i % width) as i64;
        for &(dr, dc) in ALL.iter() {
            let rr = row + dr;
            let cc = col + dc;
            if rr < 0 || rr >= h || cc < 0 || cc >= w {
                continue;
            }
            let j = rr as usize * width + cc as usize;
            let grown = value.min(mask[j]);
            if grown > out[j] {
                out[j] = grown;
                if !queued[j] {
                    queue.push_back(j);
                    queued[j] = true;
                }
            }
        }
    }
}
