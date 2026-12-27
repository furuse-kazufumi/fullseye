//! `ocrclassic._otsu`.

/// Otsu's threshold of a picture (or any set of values): the bin edge that splits the
/// histogram into the two classes with the largest between-class variance.
///
/// `values` holds the picture row by row (pixel (r, c) is `values[r * width + c]`);
/// `out` gets the single result.  The histogram uses `nbins` bins over
/// `[min(values), max(values)]`, exactly like `np.histogram(values, bins=nbins,
/// range=(lo, hi))`: bin of x is `floor((x - lo) / (hi - lo) * nbins)`, and
/// `x == hi` lands in the last bin.
pub(super) fn kernel(values: &[f64], nbins: usize, out: &mut [f64]) {
    if out.is_empty() || nbins == 0 {
        return;
    }

    // lo, hi = float(values.min()), float(values.max())   (once, not per pixel)
    let mut lo = f64::INFINITY;
    let mut hi = f64::NEG_INFINITY;
    for &v in values {
        if v < lo {
            lo = v;
        }
        if v > hi {
            hi = v;
        }
    }

    // if hi - lo < 1e-12: return lo
    if hi - lo < 1e-12 {
        out[0] = lo;
        return;
    }

    let span = hi - lo;
    let n = nbins as f64;
    let step = span / n; // np.histogram's edges: lo + k * step, last edge exactly hi

    // hist, edges = np.histogram(values, bins=nbins, range=(lo, hi))
    let mut hist = vec![0.0f64; nbins];
    for &v in values {
        // bin of x = floor((x - lo) / (hi - lo) * n); x == hi belongs to the last bin
        let mut k = ((v - lo) / span * n) as usize; // int() cuts towards zero
        if k >= nbins {
            k = nbins - 1;
        }
        // like numpy: a value that rounding has put into the wrong bin goes to the one between whose edges it lies
        if v < lo + step * (k as f64) {
            k -= 1;
        } else if k + 1 != nbins && v >= lo + step * ((k + 1) as f64) {
            k += 1;
        }
        hist[k] += 1.0;
    }

    // mids = 0.5 * (edges[:-1] + edges[1:])
    let mut mids = vec![0.0f64; nbins];
    for k in 0..nbins {
        let e0 = lo + step * (k as f64);
        let e1 = if k + 1 == nbins {
            hi
        } else {
            lo + step * ((k + 1) as f64)
        };
        mids[k] = 0.5 * (e0 + e1);
    }

    // w0 = cumsum(hist), w1 = w0[-1] - w0, m0 = cumsum(hist * mids), mt = m0[-1]
    let mut total = 0.0f64;
    let mut mt = 0.0f64;
    for k in 0..nbins {
        total += hist[k];
        mt += hist[k] * mids[k];
    }

    let mut w0 = 0.0f64;
    let mut m0 = 0.0f64;
    let mut best = f64::NEG_INFINITY;
    let mut kbest = 0usize;
    for k in 0..nbins {
        w0 += hist[k];
        let w1 = total - w0; // w0[-1] - w0
        m0 += hist[k] * mids[k];
        // with np.errstate(divide="ignore", invalid="ignore"): 0/0 -> NaN, x/0 -> inf
        let mu0 = m0 / w0;
        let mu1 = (mt - m0) / w1;
        let d = mu0 - mu1;
        let between = w0 * w1 * (d * d); // (w0 * w1) * (mu0 - mu1) ** 2
        let value = if between.is_finite() { between } else { -1.0 };
        if value > best {
            best = value; // np.argmax keeps the FIRST place of the largest value
            kbest = k;
        }
    }

    // return float(edges[k + 1])
    out[0] = if kbest + 1 == nbins {
        hi
    } else {
        lo + step * ((kbest + 1) as f64)
    };
}
