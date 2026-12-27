//! `qrsym._penalty`.

/// Rule 3 pattern: the finder-like line `1 0 1 1 1 0 1 0 0 0 0`.
const P1: [i64; 11] = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0];

/// Rules 1 and 3 for one line of the picture (a row of `m` or a column of `m`).
fn line_score(line: &[i64]) -> i64 {
    let n = line.len();
    let mut score: i64 = 0;
    // Rule 1: every run of equal values of length >= 5 adds (length - 2).
    let mut i = 0;
    while i < n {
        let mut j = i + 1;
        while j < n && line[j] == line[i] {
            j += 1;
        }
        let len = (j - i) as i64;
        if len >= 5 {
            score += len - 2;
        }
        i = j;
    }
    // Rule 3: 11 wide windows equal to the pattern or to its mirror image.
    if n >= 11 {
        let mut mirror = [0i64; 11];
        for k in 0..11 {
            mirror[k] = P1[10 - k];
        }
        let p1: &[i64] = &P1;
        let mirror: &[i64] = &mirror;
        for s in 0..=(n - 11) {
            let w = &line[s..s + 11];
            if w == p1 || w == mirror {
                score += 40;
            }
        }
    }
    score
}

/// Penalty of a square picture of `size * size` values 0/1, stored row by row.
pub(super) fn kernel(m: &[i64], size: usize, out: &mut [f64]) {
    let n = size;
    let mut score: i64 = 0;
    if n == 0 {
        for o in out.iter_mut() {
            *o = 0.0;
        }
        return;
    }
    // Rules 1 and 3 for the rows and for the columns of the picture.
    let mut column = vec![0i64; n];
    for i in 0..n {
        score += line_score(&m[i * n..i * n + n]);
        for r in 0..n {
            column[r] = m[r * n + i];
        }
        score += line_score(&column);
    }
    // Rule 2: 2x2 blocks of one colour.
    let mut blocks: i64 = 0;
    for r in 0..n - 1 {
        for c in 0..n - 1 {
            let a = m[r * n + c];
            if a == m[(r + 1) * n + c] && a == m[r * n + c + 1] && a == m[(r + 1) * n + c + 1] {
                blocks += 1;
            }
        }
    }
    score += 3 * blocks;
    // Rule 4: deviation of the dark proportion from one half.
    let dark: i64 = m.iter().sum();
    let nn = (n * n) as i64;
    let k = (dark * 20 - nn * 10).abs() / nn;
    score += 10 * k;
    for o in out.iter_mut() {
        *o = score as f64;
    }
}
