//! Float64 image filters with the contracts used by `ops.py` / `ops.py` の契約に合わせた float64 画像フィルタ。
//!
//! The Python side owns knob decoding and route selection.  This module only
//! implements finite, row-major 2-D arrays with the same local border rules.

use std::cmp::Ordering;
use std::collections::VecDeque;

#[derive(Clone, Copy)]
pub(crate) enum Border {
    Reflect,
    Nearest,
    Constant,
    Wrap,
}

#[derive(Clone, Copy)]
pub(crate) enum Shape {
    Square,
    Cross,
    Disc,
    Line,
}

fn rem_euclid(value: isize, modulus: isize) -> isize {
    ((value % modulus) + modulus) % modulus
}

fn index(value: isize, length: usize, border: Border) -> Option<usize> {
    let n = length as isize;
    if n == 0 {
        return None;
    }
    match border {
        Border::Reflect => {
            if n == 1 {
                Some(0)
            } else {
                let period = 2 * n;
                let p = rem_euclid(value, period);
                Some(if p < n { p } else { period - 1 - p } as usize)
            }
        }
        Border::Nearest => Some(value.clamp(0, n - 1) as usize),
        Border::Constant => (0..n).contains(&value).then_some(value as usize),
        Border::Wrap => Some(rem_euclid(value, n) as usize),
    }
}

fn pixel(input: &[f64], height: usize, width: usize, y: isize, x: isize, border: Border) -> f64 {
    let Some(yy) = index(y, height, border) else {
        return 0.0;
    };
    let Some(xx) = index(x, width, border) else {
        return 0.0;
    };
    input[yy * width + xx]
}

fn gaussian_weights(sigma: f64) -> Vec<f64> {
    let radius = (4.0 * sigma + 0.5).floor() as isize;
    let mut weights = Vec::with_capacity((2 * radius + 1) as usize);
    for i in -radius..=radius {
        weights.push((-0.5 * (i as f64 / sigma).powi(2)).exp());
    }
    let sum: f64 = weights.iter().sum();
    weights.iter_mut().for_each(|weight| *weight /= sum);
    weights
}

fn gaussian_axis(
    input: &[f64],
    height: usize,
    width: usize,
    weights: &[f64],
    horizontal: bool,
    border: Border,
) -> Vec<f64> {
    let radius = (weights.len() / 2) as isize;
    let mut output = vec![0.0; input.len()];
    for y in 0..height {
        for x in 0..width {
            let mut sum = 0.0;
            for (offset, weight) in weights.iter().enumerate() {
                let d = offset as isize - radius;
                let (yy, xx) = if horizontal {
                    (y as isize, x as isize + d)
                } else {
                    (y as isize + d, x as isize)
                };
                sum += weight * pixel(input, height, width, yy, xx, border);
            }
            output[y * width + x] = sum;
        }
    }
    output
}

pub(crate) fn gaussian(
    input: &[f64],
    height: usize,
    width: usize,
    sigma: f64,
    border: Border,
) -> Vec<f64> {
    let weights = gaussian_weights(sigma);
    let horizontal = gaussian_axis(input, height, width, &weights, true, border);
    gaussian_axis(&horizontal, height, width, &weights, false, border)
}

fn window_values(
    input: &[f64],
    height: usize,
    width: usize,
    y: usize,
    x: usize,
    radius: isize,
    border: Border,
    shape: Shape,
) -> Vec<f64> {
    let mut values = Vec::new();
    for dy in -radius..=radius {
        for dx in -radius..=radius {
            let include = match shape {
                Shape::Square => true,
                Shape::Cross => dx == 0 || dy == 0,
                Shape::Disc => dx * dx + dy * dy <= radius * radius,
                Shape::Line => dy == 0,
            };
            if include {
                values.push(pixel(
                    input,
                    height,
                    width,
                    y as isize + dy,
                    x as isize + dx,
                    border,
                ));
            }
        }
    }
    values
}

fn rank_filter(
    input: &[f64],
    height: usize,
    width: usize,
    size: usize,
    border: Border,
    shape: Shape,
    maximum: bool,
) -> Vec<f64> {
    if matches!(shape, Shape::Square) {
        return separable_extrema(input, height, width, size, border, maximum);
    }
    let radius = (size / 2) as isize;
    let mut output = vec![0.0; input.len()];
    for y in 0..height {
        for x in 0..width {
            let values = window_values(input, height, width, y, x, radius, border, shape);
            output[y * width + x] = if maximum {
                values.into_iter().fold(f64::NEG_INFINITY, f64::max)
            } else {
                values.into_iter().fold(f64::INFINITY, f64::min)
            };
        }
    }
    output
}

fn line_extrema(values: &[f64], size: usize, maximum: bool) -> Vec<f64> {
    let mut deque: VecDeque<(usize, f64)> = VecDeque::with_capacity(size);
    let mut output = Vec::with_capacity(values.len().saturating_sub(size - 1));
    for (i, &value) in values.iter().enumerate() {
        while deque.front().is_some_and(|(index, _)| *index + size <= i) {
            deque.pop_front();
        }
        while deque.back().is_some_and(|(_, previous)| {
            if maximum {
                *previous <= value
            } else {
                *previous >= value
            }
        }) {
            deque.pop_back();
        }
        deque.push_back((i, value));
        if i + 1 >= size {
            output.push(deque.front().expect("a complete window exists").1);
        }
    }
    output
}

fn separable_extrema(
    input: &[f64],
    height: usize,
    width: usize,
    size: usize,
    border: Border,
    maximum: bool,
) -> Vec<f64> {
    let radius = (size / 2) as isize;
    let mut horizontal = vec![0.0; input.len()];
    for y in 0..height {
        let line: Vec<f64> = (-radius..width as isize + radius)
            .map(|x| pixel(input, height, width, y as isize, x, border))
            .collect();
        let filtered = line_extrema(&line, size, maximum);
        horizontal[y * width..(y + 1) * width].copy_from_slice(&filtered);
    }
    let mut output = vec![0.0; input.len()];
    for x in 0..width {
        let line: Vec<f64> = (-radius..height as isize + radius)
            .map(|y| pixel(&horizontal, height, width, y, x as isize, border))
            .collect();
        let filtered = line_extrema(&line, size, maximum);
        for y in 0..height {
            output[y * width + x] = filtered[y];
        }
    }
    output
}

fn median(input: &[f64], height: usize, width: usize, size: usize, border: Border) -> Vec<f64> {
    if size > 9 {
        return median_allocating(input, height, width, size, border);
    }
    let radius = (size / 2) as isize;
    let mut output = vec![0.0; input.len()];
    for y in 0..height {
        for x in 0..width {
            let mut values = [0.0_f64; 81];
            let mut count = 0;
            for dy in -radius..=radius {
                for dx in -radius..=radius {
                    values[count] = pixel(
                        input,
                        height,
                        width,
                        y as isize + dy,
                        x as isize + dx,
                        border,
                    );
                    count += 1;
                }
            }
            values[..count].sort_by(|a, b| a.partial_cmp(b).unwrap_or(Ordering::Equal));
            output[y * width + x] = values[count / 2];
        }
    }
    output
}

fn median_allocating(
    input: &[f64],
    height: usize,
    width: usize,
    size: usize,
    border: Border,
) -> Vec<f64> {
    let radius = (size / 2) as isize;
    let mut output = vec![0.0; input.len()];
    for y in 0..height {
        for x in 0..width {
            let mut values =
                window_values(input, height, width, y, x, radius, border, Shape::Square);
            values.sort_by(|a, b| a.partial_cmp(b).unwrap_or(Ordering::Equal));
            output[y * width + x] = values[values.len() / 2];
        }
    }
    output
}

fn mean_box(input: &[f64], height: usize, width: usize, size: usize, border: Border) -> Vec<f64> {
    let radius = (size / 2) as isize;
    let mut horizontal = vec![0.0; input.len()];
    for y in 0..height {
        let line: Vec<f64> = (-radius..width as isize + radius)
            .map(|x| pixel(input, height, width, y as isize, x, border))
            .collect();
        let filtered = line_mean(&line, size);
        for x in 0..width {
            horizontal[y * width + x] = filtered[x];
        }
    }
    let mut output = vec![0.0; input.len()];
    for x in 0..width {
        let line: Vec<f64> = (-radius..height as isize + radius)
            .map(|y| pixel(&horizontal, height, width, y, x as isize, border))
            .collect();
        let filtered = line_mean(&line, size);
        for y in 0..height {
            output[y * width + x] = filtered[y] / (size * size) as f64;
        }
    }
    output
}

fn line_mean(values: &[f64], size: usize) -> Vec<f64> {
    let mut output = Vec::with_capacity(values.len().saturating_sub(size - 1));
    let mut sum: f64 = values[..size].iter().sum();
    output.push(sum);
    for i in size..values.len() {
        sum += values[i] - values[i - size];
        output.push(sum);
    }
    output
}

fn bilateral(
    input: &[f64],
    height: usize,
    width: usize,
    diameter: usize,
    sigma_color: f64,
    sigma_space: f64,
) -> Vec<f64> {
    let radius = (diameter / 2) as isize;
    let color_denominator = 2.0 * sigma_color * sigma_color;
    let space_denominator = 2.0 * sigma_space * sigma_space;
    let mut output = vec![0.0; input.len()];
    for y in 0..height {
        for x in 0..width {
            let center = input[y * width + x];
            let mut weighted = 0.0;
            let mut weights = 0.0;
            for dy in -radius..=radius {
                for dx in -radius..=radius {
                    let neighbour = pixel(
                        input,
                        height,
                        width,
                        y as isize + dy,
                        x as isize + dx,
                        Border::Nearest,
                    );
                    let spatial = (-(dx * dx + dy * dy) as f64 / space_denominator).exp();
                    let range = -((neighbour - center) * (neighbour - center)) / color_denominator;
                    let weight = spatial * range.exp();
                    weighted += weight * neighbour;
                    weights += weight;
                }
            }
            output[y * width + x] = weighted / weights.max(1e-300);
        }
    }
    output
}

fn normalise(input: Vec<f64>) -> Vec<f64> {
    let maximum = input
        .iter()
        .map(|value| value.abs())
        .fold(0.0_f64, f64::max);
    if maximum > 1e-8 {
        input.into_iter().map(|value| value / maximum).collect()
    } else {
        input
    }
}

pub(crate) fn apply(
    input: &[f64],
    height: usize,
    width: usize,
    op: &str,
    size: usize,
    border: Border,
    shape: Shape,
    sigma: f64,
    sigma_color: f64,
    sigma_space: f64,
) -> Result<Vec<f64>, &'static str> {
    let result = match op {
        "gauss_filter" => gaussian(input, height, width, sigma, border),
        "mean_box" => mean_box(input, height, width, size, border),
        "median" => median(input, height, width, size, border),
        "bilateral" => bilateral(input, height, width, size, sigma_color, sigma_space),
        "gerode" => rank_filter(input, height, width, size, border, shape, false),
        "gdilate" => rank_filter(input, height, width, size, border, shape, true),
        "gopen" => {
            let eroded = rank_filter(input, height, width, size, border, shape, false);
            rank_filter(&eroded, height, width, size, border, shape, true)
        }
        "gclose" => {
            let dilated = rank_filter(input, height, width, size, border, shape, true);
            rank_filter(&dilated, height, width, size, border, shape, false)
        }
        "tophat" => {
            let opened = {
                let eroded = rank_filter(input, height, width, size, border, shape, false);
                rank_filter(&eroded, height, width, size, border, shape, true)
            };
            normalise(
                input
                    .iter()
                    .zip(opened)
                    .map(|(raw, opened)| raw - opened)
                    .collect(),
            )
        }
        "bothat" => {
            let closed = {
                let dilated = rank_filter(input, height, width, size, border, shape, true);
                rank_filter(&dilated, height, width, size, border, shape, false)
            };
            normalise(
                closed
                    .into_iter()
                    .zip(input)
                    .map(|(closed, raw)| closed - raw)
                    .collect(),
            )
        }
        "unsharp" => {
            let blurred = gaussian(input, height, width, sigma, border);
            input
                .iter()
                .zip(blurred)
                .map(|(raw, blurred)| (raw + sigma_color * (raw - blurred)).clamp(0.0, 1.0))
                .collect()
        }
        _ => return Err("unknown filter operator"),
    };
    Ok(result)
}
