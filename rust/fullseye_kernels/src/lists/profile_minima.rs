//! `ocrclassic._profile_minima`.

/// Places of the profile minima.
///
/// `out[0]` holds how many minima were found, `out[1..]` their places, and every
/// remaining slot of `out` gets the `-1.0` terminator.
pub(super) fn kernel(prof: &[f64], out: &mut [f64]) {
    let n = prof.len();
    let mut places: Vec<usize> = Vec::new();

    let mut q = 1usize;
    // Python's `q < n - 1` is `q + 1 < n` here, and also holds for n == 0.
    while q + 1 < n {
        let here = prof[q];
        if here < prof[q - 1] {
            let mut e = q;
            while e + 1 < n && prof[e + 1] == here {
                e += 1;
            }
            if e + 1 < n && prof[e + 1] > here {
                places.push((q + e) / 2);
            }
            q = e + 1;
        } else {
            q += 1;
        }
    }

    out[0] = places.len() as f64;
    for (slot, p) in out.iter_mut().skip(1).zip(places.iter()) {
        *slot = *p as f64;
    }
    for slot in out.iter_mut().skip(1 + places.len()) {
        *slot = -1.0;
    }
}
