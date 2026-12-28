//! `mvmorph._same_value_components`.

use crate::regions::root;

/// Connected components of equally labelled pixels that are set in `mask`.
///
/// Two pixels are joined when they touch — the four offsets (0,1), (1,0), (1,1), (1,-1)
/// together cover all eight neighbours — and both of them are inside the mask with the
/// same `lab` value. Components are numbered from 0 in the order of their first pixel,
/// row by row; a pixel without a neighbour of its own (in particular every pixel outside
/// the mask) is a component of its own.
pub(super) fn kernel(lab: &[i64], mask: &[i64], height: usize, width: usize, out: &mut [f64]) {
    let n = height * width;
    let mut parent: Vec<usize> = (0..n).collect();
    let mut rank: Vec<u8> = vec![0; n];

    for r in 0..height {
        let base = r * width;
        let down = base + width;
        let has_down = r + 1 < height;
        for c in 0..width {
            let i = base + c;
            if mask[i] == 0 {
                continue;
            }
            let li = lab[i];
            // offset (0, 1): the pixel to the right in the same row.
            if c + 1 < width {
                let j = i + 1;
                if mask[j] != 0 && lab[j] == li {
                    unite(&mut parent, &mut rank, i, j);
                }
            }
            if has_down {
                // offset (1, 0): the pixel below.
                let j = down + c;
                if mask[j] != 0 && lab[j] == li {
                    unite(&mut parent, &mut rank, i, j);
                }
                // offset (1, 1): below and to the right.
                if c + 1 < width {
                    let j = down + c + 1;
                    if mask[j] != 0 && lab[j] == li {
                        unite(&mut parent, &mut rank, i, j);
                    }
                }
                // offset (1, -1): below and to the left.
                if c > 0 {
                    let j = down + c - 1;
                    if mask[j] != 0 && lab[j] == li {
                        unite(&mut parent, &mut rank, i, j);
                    }
                }
            }
        }
    }

    // Number the components by their first pixel, row by row.
    let mut first: Vec<i64> = vec![-1; n];
    let mut next: i64 = 0;
    for i in 0..n {
        if mask[i] == 0 {
            out[i] = next as f64;
            next += 1;
            continue;
        }
        let first_of = root(&mut parent, i);
        if first[first_of] < 0 {
            first[first_of] = next;
            next += 1;
        }
        out[i] = first[first_of] as f64;
    }
}

/// Representative of the set of `x`, with path halving.
fn unite(parent: &mut [usize], rank: &mut [u8], a: usize, b: usize) {
    let ra = root(parent, a);
    let rb = root(parent, b);
    if ra == rb {
        return;
    }
    if rank[ra] < rank[rb] {
        parent[ra] = rb;
    } else if rank[ra] > rank[rb] {
        parent[rb] = ra;
    } else {
        parent[rb] = ra;
        rank[ra] += 1;
    }
}
