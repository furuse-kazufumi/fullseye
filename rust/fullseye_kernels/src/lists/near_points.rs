//! The nearest neighbours of every point of a cloud, with a k-d tree (`cKDTree(P).query(P, k)`).

/// Points in one leaf of the tree at most.
const LEAF: usize = 10;

struct Node {
    axis: usize,
    /// The largest coordinate on the left and the smallest on the right.
    low: f64,
    high: f64,
    /// Where the right half begins in the list of nodes; the left half follows the node.
    right: usize,
    /// The points of a leaf; `end` is 0 for a node with two halves.
    start: usize,
    end: usize,
}

struct Tree {
    nodes: Vec<Node>,
    /// The points in the order of the leaves, and their numbers in the cloud.
    points: Vec<[f64; 3]>,
    names: Vec<u32>,
}

fn build(all: &mut [([f64; 3], u32)], start: usize, nodes: &mut Vec<Node>) {
    let here = nodes.len();
    nodes.push(Node {
        axis: 0,
        low: 0.0,
        high: 0.0,
        right: 0,
        start,
        end: start + all.len(),
    });
    if all.len() <= LEAF {
        return;
    }
    let (mut least, mut most) = (all[0].0, all[0].0);
    for (p, _) in all.iter() {
        for i in 0..3 {
            least[i] = least[i].min(p[i]);
            most[i] = most[i].max(p[i]);
        }
    }
    let mut axis = 0;
    for i in 1..3 {
        if most[i] - least[i] > most[axis] - least[axis] {
            axis = i;
        }
    }
    let half = all.len() / 2;
    all.select_nth_unstable_by(half, |a, b| a.0[axis].total_cmp(&b.0[axis]));
    let (left, right) = all.split_at_mut(half);
    let low = left.iter().fold(f64::NEG_INFINITY, |m, p| m.max(p.0[axis]));
    let high = right[0].0[axis];
    build(left, start, nodes);
    let place = nodes.len();
    build(right, start + half, nodes);
    nodes[here] = Node {
        axis,
        low,
        high,
        right: place,
        start,
        end: 0,
    };
}

/// The best points so far, the nearest first; it always holds `size` of them, at first at an infinite distance.
struct Best {
    found: Vec<(f64, u32)>,
}

impl Best {
    fn worst(&self) -> f64 {
        self.found[self.found.len() - 1].0
    }

    fn offer(&mut self, d2: f64, name: u32) {
        let mut i = self.found.len() - 1;
        while i > 0 && self.found[i - 1].0 > d2 {
            self.found[i] = self.found[i - 1];
            i -= 1;
        }
        self.found[i] = (d2, name);
    }
}

impl Tree {
    /// `away`: the squared distance from `p` to the box of the node, one part for each axis.
    fn visit(&self, node: usize, p: &[f64; 3], away: [f64; 3], best: &mut Best) {
        let n = &self.nodes[node];
        if n.end > 0 {
            for (q, &name) in self.points[n.start..n.end]
                .iter()
                .zip(&self.names[n.start..n.end])
            {
                let (x, y, z) = (p[0] - q[0], p[1] - q[1], p[2] - q[2]);
                let d2 = x * x + y * y + z * z;
                if d2 < best.worst() {
                    best.offer(d2, name);
                }
            }
            return;
        }
        let x = p[n.axis];
        let left = x - n.low < n.high - x;
        let (near, far, gap) = if left {
            (node + 1, n.right, n.high - x)
        } else {
            (n.right, node + 1, x - n.low)
        };
        self.visit(near, p, away, best);
        let mut beyond = away;
        if gap > 0.0 {
            beyond[n.axis] = beyond[n.axis].max(gap * gap);
        }
        // a little room, so that rounding never leaves out a point
        if (beyond[0] + beyond[1] + beyond[2]) * (1.0 - 1e-12) <= best.worst() {
            self.visit(far, p, beyond, best);
        }
    }
}

/// `out`: the `k` distances of each point, then, when there is room for them, the `k` numbers of each point. A point with two neighbours at the same
/// distance (then the order is a matter of the tree) has -1 as its first number. False when this is so for many points.
pub(super) fn kernel(points: &[f64], k: usize, out: &mut [f64]) -> bool {
    let n = points.len() / 3;
    let mut all: Vec<([f64; 3], u32)> = points
        .chunks_exact(3)
        .zip(0..)
        .map(|(p, i)| ([p[0], p[1], p[2]], i))
        .collect();
    let mut nodes = Vec::new();
    build(&mut all, 0, &mut nodes);
    let tree = Tree {
        nodes,
        points: all.iter().map(|a| a.0).collect(),
        names: all.iter().map(|a| a.1).collect(),
    };
    let (distances, numbers) = out.split_at_mut(n * k);
    let mut best = Best { found: Vec::new() };
    let named = !numbers.is_empty();
    let mut ties = 0;
    // one more than asked for shows whether the last one has an equal outside
    let size = (k + 1).min(n);
    for (done, (p, &name)) in tree.points.iter().zip(&tree.names).enumerate() {
        best.found.clear();
        best.found.resize(size, (f64::INFINITY, u32::MAX));
        tree.visit(0, p, [0.0; 3], &mut best);
        let at = name as usize * k;
        for (i, &(d2, other)) in best.found[..k].iter().enumerate() {
            distances[at + i] = d2.sqrt();
            if named {
                numbers[at + i] = f64::from(other);
            }
        }
        if named && best.found.windows(2).any(|w| w[0].0 == w[1].0) {
            numbers[at] = -1.0;
            ties += 1;
            if ties > 50 + done / 4 {
                return false;
            }
        }
    }
    true
}
