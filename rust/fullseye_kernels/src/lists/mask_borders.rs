//! `contours_xld._trace_mask_boundaries`.

pub(super) fn kernel(mask: &[f64], height: usize, width: usize, out: &mut [f64]) {
    let h = height;
    let w = width;
    if out.is_empty() {
        return;
    }
    // Padded grid (H+2) x (W+2); the border ring stays False.
    let pw = w + 2;
    let mut pad = vec![false; (h + 2) * pw];
    for r in 0..h {
        for c in 0..w {
            if mask[r * w + c] != 0.0 {
                pad[(r + 1) * pw + (c + 1)] = true;
            }
        }
    }
    // Directed boundary edges grouped by their start corner. BTreeMap keeps the
    // start keys in sorted order, exactly like `sorted(out_edges)` in Python.
    let mut map: std::collections::BTreeMap<(usize, usize), Vec<(usize, usize)>> =
        std::collections::BTreeMap::new();
    for pr in 1..=h {
        for pc in 1..=w {
            if !pad[pr * pw + pc] {
                continue;
            }
            // top edge: (pr,pc) -> (pr,pc+1)
            if !pad[(pr - 1) * pw + pc] {
                map.entry((pr, pc)).or_default().push((pr, pc + 1));
            }
            // right edge: (pr,pc+1) -> (pr+1,pc+1)
            if !pad[pr * pw + (pc + 1)] {
                map.entry((pr, pc + 1)).or_default().push((pr + 1, pc + 1));
            }
            // bottom edge: (pr+1,pc+1) -> (pr+1,pc)
            if !pad[(pr + 1) * pw + pc] {
                map.entry((pr + 1, pc + 1)).or_default().push((pr + 1, pc));
            }
            // left edge: (pr+1,pc) -> (pr,pc)
            if !pad[pr * pw + (pc - 1)] {
                map.entry((pr + 1, pc)).or_default().push((pr, pc));
            }
        }
    }
    for v in map.values_mut() {
        v.sort();
    }
    let starts: Vec<(usize, usize)> = map.keys().copied().collect();
    let mut loops: Vec<Vec<(f64, f64)>> = Vec::new();
    for &start in &starts {
        while !map[&start].is_empty() {
            let mut cur = start;
            let mut prev_dir: Option<(isize, isize)> = None;
            let mut loop_pts: Vec<(usize, usize)> = vec![start];
            while let Some(cands) = map.get_mut(&cur) {
                if cands.is_empty() {
                    break;
                }
                let nxt = if let (Some((dr, dc)), true) = (prev_dir, cands.len() > 1) {
                    let mut best = 0usize;
                    let mut best_val = isize::MIN;
                    for i in 0..cands.len() {
                        // Python: prev_dir[1]*(row diff) - prev_dir[0]*(col diff)
                        let val = dc * (cands[i].0 as isize - cur.0 as isize)
                            - dr * (cands[i].1 as isize - cur.1 as isize);
                        if val > best_val {
                            best_val = val;
                            best = i;
                        }
                    }
                    cands.remove(best)
                } else {
                    cands.remove(0)
                };
                prev_dir = Some((
                    nxt.0 as isize - cur.0 as isize,
                    nxt.1 as isize - cur.1 as isize,
                ));
                loop_pts.push(nxt);
                cur = nxt;
                if cur == start {
                    break;
                }
            }
            if loop_pts.len() >= 4 && loop_pts[0] == loop_pts[loop_pts.len() - 1] {
                loops.push(
                    loop_pts
                        .iter()
                        .map(|&(r, c)| ((r as f64) - 1.5, (c as f64) - 1.5))
                        .collect(),
                );
            }
        }
    }
    // Shoelace area of each loop; sort loops by area, largest first (stable).
    let mut areas: Vec<f64> = Vec::with_capacity(loops.len());
    for lp in &loops {
        let n = lp.len();
        let mut s1 = 0.0f64;
        let mut s2 = 0.0f64;
        for i in 0..n {
            let j = (i + 1) % n;
            s1 += lp[i].1 * lp[j].0;
            s2 += lp[j].1 * lp[i].0;
        }
        areas.push((s1 - s2).abs());
    }
    let mut order: Vec<usize> = (0..loops.len()).collect();
    order.sort_by(|&a, &b| {
        areas[b]
            .partial_cmp(&areas[a])
            .unwrap_or(std::cmp::Ordering::Equal)
    });
    // Layout: [n_loops, then per loop: n_points, row, col, row, col, ...], -9.0 to the end.
    for o in out.iter_mut() {
        *o = -9.0;
    }
    out[0] = loops.len() as f64;
    let mut pos = 1usize;
    for &li in &order {
        let lp = &loops[li];
        if pos < out.len() {
            out[pos] = lp.len() as f64;
            pos += 1;
        }
        for &(r, c) in lp {
            if pos < out.len() {
                out[pos] = r;
                pos += 1;
            }
            if pos < out.len() {
                out[pos] = c;
                pos += 1;
            }
        }
    }
}
