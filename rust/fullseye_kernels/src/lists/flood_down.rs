//! `blob2d._flood_from_the_top`.

use std::cmp::Ordering;
use std::collections::BinaryHeap;

/// One entry of the priority queue: the Python tuple `(level, age, index)`.
struct Entry {
    level: f64,
    age: usize,
    index: usize,
}

impl PartialEq for Entry {
    fn eq(&self, other: &Self) -> bool {
        self.cmp(other) == Ordering::Equal
    }
}

impl Eq for Entry {}

impl PartialOrd for Entry {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        Some(self.cmp(other))
    }
}

impl Ord for Entry {
    // Reversed on purpose: `BinaryHeap` is a max-heap, so with this order the
    // smallest `(level, age, index)` tuple is the one that gets popped first.
    fn cmp(&self, other: &Self) -> Ordering {
        other
            .level
            .total_cmp(&self.level)
            .then_with(|| other.age.cmp(&self.age))
            .then_with(|| other.index.cmp(&self.index))
    }
}

/// Flood the background (`local == 0` and `allowed == 1`) from every labelled
/// pixel: each background pixel receives the label of the first pixel that
/// reaches it, "first" being the order of the `(level, age)` queue.
pub(super) fn kernel(
    local: &[i64],
    allowed: &[i64],
    f: &[f64],
    height: usize,
    width: usize,
    out: &mut [f64],
) {
    let row = width + 2; // padded row length: one pixel of border on every side
    let n = (height + 2) * row;
    let mut free = vec![false; n];
    let mut lab = vec![0i64; n];
    let mut level = vec![0.0f64; n];

    for r in 0..height {
        for c in 0..width {
            let src = r * width + c;
            let k = (r + 1) * row + (c + 1);
            let v = local[src];
            lab[k] = v;
            // + 0.0 turns -0.0 into 0.0: Python's tuples hold the two for one height, `total_cmp` does not,
            // and then the queue would not go by age.
            level[k] = -f[src] + 0.0;
            free[k] = allowed[src] != 0 && v == 0;
        }
    }

    let ri = row as isize;
    let steps = [-ri, -1, 1, ri, -ri - 1, -ri + 1, ri - 1, ri + 1];

    let mut heap = BinaryHeap::new();
    let mut age = 0usize;
    for k in 0..n {
        if lab[k] != 0 {
            heap.push(Entry {
                level: level[k],
                age,
                index: k,
            });
            age += 1;
        }
    }

    while let Some(entry) = heap.pop() {
        let here = entry.level;
        let i = entry.index;
        for &step in steps.iter() {
            let j = (i as isize + step) as usize;
            if free[j] {
                free[j] = false;
                lab[j] = lab[i];
                let l = if level[j] > here { level[j] } else { here };
                heap.push(Entry {
                    level: l,
                    age,
                    index: j,
                });
                age += 1;
            }
        }
    }

    for r in 0..height {
        for c in 0..width {
            out[r * width + c] = lab[(r + 1) * row + (c + 1)] as f64;
        }
    }
}
