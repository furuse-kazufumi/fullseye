//! Edges on short lines across a contour: the search of `metrology.apply_metrology_model`.
//!
//! The order of every sum is that of `scipy.ndimage`, because the strongest of two nearly equal
//! gradients is chosen: other last bits would choose another one.

use crate::Error;

const LINES_PER_CHECK: usize = 1 << 14;
const MOST_SAMPLES: usize = 1 << 24;

/// How a line is searched.
#[derive(Clone, Copy, Debug)]
pub struct Search<'a> {
    /// Samples at -half..=half pixels from the centre of the line.
    pub half: usize,
    /// Weights of the smoothing, symmetric and of odd number; empty for none.
    pub weights: &'a [f64],
}

/// Grey value between the pixels, bilinear; outside, the nearest pixel.
fn sample(image: &[f64], height: usize, width: usize, row: f64, col: f64) -> f64 {
    let place = |x: f64, n: usize| {
        let x = x.max(0.0).min((n - 1) as f64);
        let low = x.floor();
        (low as usize, x - low)
    };
    let ((r, y), (c, x)) = (place(row, height), place(col, width));
    let (r1, c1) = ((r + 1).min(height - 1), (c + 1).min(width - 1));
    let at = |r: usize, c: usize| image[r * width + c];
    let mut sum = 0.0;
    sum += at(r, c) * (1.0 - y) * (1.0 - x);
    sum += at(r, c1) * (1.0 - y) * x;
    sum += at(r1, c) * y * (1.0 - x);
    sum += at(r1, c1) * y * x;
    sum
}

/// Looks for the strongest edge on each line. `lines`: row, column and direction (row, column) of each;
/// `out`: row, column and grey difference of the edge, not-a-number three times where there is none.
///
/// [`Error::Number`]: a grey value or a position on a line that is not finite.
pub fn find(
    image: &[f64],
    (height, width): (usize, usize),
    lines: &[f64],
    search: &Search,
    out: &mut [f64],
    go_on: &mut dyn FnMut() -> bool,
) -> Result<(), Error> {
    let radius = search.weights.len() / 2;
    let count = search
        .half
        .checked_mul(2)
        .and_then(|n| n.checked_add(1))
        .ok_or(Error::Length)?;
    let whole = lines.len() / 4;
    if height.checked_mul(width) != Some(image.len())
        || image.is_empty()
        || lines.len() != 4 * whole
        || out.len() != 3 * whole
        || !(3..=MOST_SAMPLES).contains(&count)
        || (!search.weights.is_empty() && search.weights.len() != 2 * radius + 1)
    {
        return Err(Error::Length);
    }
    let (mut grey, mut smooth, mut slope) = (vec![0.0; count], vec![0.0; count], vec![0.0; count]);
    for (i, (line, out)) in lines
        .chunks_exact(4)
        .zip(out.chunks_exact_mut(3))
        .enumerate()
    {
        if i % LINES_PER_CHECK == LINES_PER_CHECK - 1 && !go_on() {
            return Err(Error::Stopped);
        }
        let step = |k: usize| k as f64 - search.half as f64;
        for (k, g) in grey.iter_mut().enumerate() {
            let (r, c) = (line[0] + step(k) * line[2], line[1] + step(k) * line[3]);
            if !(r.is_finite() && c.is_finite()) {
                return Err(Error::Number);
            }
            *g = sample(image, height, width, r, c);
            if !g.is_finite() {
                return Err(Error::Number);
            }
        }
        if search.weights.is_empty() {
            smooth.copy_from_slice(&grey);
        } else {
            for (k, s) in smooth.iter_mut().enumerate() {
                let mut sum = grey[k] * search.weights[radius];
                for j in (1..=radius).rev() {
                    let pair = grey[k.saturating_sub(j)] + grey[(k + j).min(count - 1)];
                    sum += pair * search.weights[radius - j];
                }
                *s = sum;
            }
        }
        slope[0] = smooth[1] - smooth[0];
        slope[count - 1] = smooth[count - 1] - smooth[count - 2];
        for k in 1..count - 1 {
            slope[k] = (smooth[k + 1] - smooth[k - 1]) / 2.0;
        }
        out.copy_from_slice(
            &strongest(&smooth, &slope, step).map_or([f64::NAN; 3], |(t, height)| {
                [line[0] + t * line[2], line[1] + t * line[3], height]
            }),
        );
    }
    Ok(())
}

/// Place of the strongest slope, to a fraction of a pixel, and the grey difference over it.
fn strongest(smooth: &[f64], slope: &[f64], step: impl Fn(usize) -> f64) -> Option<(f64, f64)> {
    let size = |k: usize| slope[k].abs();
    let last = slope.len() - 1;
    let best = (1..=last).fold(0, |b, k| if size(k) > size(b) { k } else { b });
    if best == 0 || best == last || size(best) < 1e-12 {
        return None;
    }
    let (before, top, after) = (size(best - 1), size(best), size(best + 1));
    let bend = before - 2.0 * top + after;
    let shift = if bend.abs() > 1e-12 {
        0.5 * (before - after) / bend
    } else {
        0.0
    };
    let (mut low, mut high) = (best, best);
    while low > 0 && size(low - 1) < size(low) && size(low - 1) > 0.01 * top {
        low -= 1;
    }
    while high < last && size(high + 1) < size(high) && size(high + 1) > 0.01 * top {
        high += 1;
    }
    let height = if high > low {
        smooth[high] - smooth[low]
    } else {
        slope[best]
    };
    Some((step(best) + shift.clamp(-1.0, 1.0), height))
}
