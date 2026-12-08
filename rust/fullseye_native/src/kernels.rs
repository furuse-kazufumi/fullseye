//! Pure Rust kernels used by the PyO3 facade.
//!
//! The kernels operate on row-major, logical 2-D buffers.  The Python facade
//! copies a possibly-strided NumPy view into that representation first, so the
//! native code never assumes that a caller's input is writable or contiguous.

use rayon::prelude::*;
use wide::f32x8;

const GAUSSIAN_FIXED_SCALE: i64 = 1 << 14;

/// SciPy/Fullseye's `reflect` mode: `d c b a | a b c d | d c b a`.
#[inline]
pub(crate) fn reflect_index(index: isize, len: usize) -> usize {
    debug_assert!(len > 0);
    let period = (2 * len) as isize;
    let wrapped = index.rem_euclid(period);
    if wrapped < len as isize {
        wrapped as usize
    } else {
        (period - wrapped - 1) as usize
    }
}

#[inline]
fn clamp_index(index: isize, len: usize) -> usize {
    index.clamp(0, len as isize - 1) as usize
}

fn gaussian_kernel(sigma: f32) -> Vec<f32> {
    let radius = (4.0 * sigma + 0.5).floor() as isize;
    let sigma2 = sigma * sigma;
    let mut kernel: Vec<f32> = (-radius..=radius)
        .map(|offset| {
            let x = offset as f32;
            (-0.5 * x * x / sigma2).exp()
        })
        .collect();
    let sum: f32 = kernel.iter().sum();
    for value in &mut kernel {
        *value /= sum;
    }
    kernel
}

fn gaussian_fixed_kernel(sigma: f32) -> Vec<i32> {
    let radius = (4.0 * sigma + 0.5).floor() as isize;
    let sigma2 = f64::from(sigma) * f64::from(sigma);
    let weights: Vec<f64> = (-radius..=radius)
        .map(|offset| {
            let x = offset as f64;
            (-0.5 * x * x / sigma2).exp()
        })
        .collect();
    let normalizer: f64 = weights.iter().sum();
    let mut kernel: Vec<i32> = weights
        .iter()
        .map(|weight| (weight / normalizer * GAUSSIAN_FIXED_SCALE as f64).round() as i32)
        .collect();
    let correction = GAUSSIAN_FIXED_SCALE as i32 - kernel.iter().sum::<i32>();
    let center = kernel.len() / 2;
    kernel[center] += correction;
    kernel
}

fn gaussian_row_simd(input: &[f32], output: &mut [f32], width: usize, kernel: &[f32]) {
    let radius = (kernel.len() / 2) as isize;
    let mut col = 0;
    // `wide::f32x8` is stable Rust SIMD and keeps the arithmetic lane-local.
    while col + 8 <= width {
        let mut acc = f32x8::splat(0.0);
        for (tap, weight) in kernel.iter().enumerate() {
            let delta = tap as isize - radius;
            let values = f32x8::from([
                input[reflect_index(col as isize + delta, width)],
                input[reflect_index(col as isize + 1 + delta, width)],
                input[reflect_index(col as isize + 2 + delta, width)],
                input[reflect_index(col as isize + 3 + delta, width)],
                input[reflect_index(col as isize + 4 + delta, width)],
                input[reflect_index(col as isize + 5 + delta, width)],
                input[reflect_index(col as isize + 6 + delta, width)],
                input[reflect_index(col as isize + 7 + delta, width)],
            ]);
            acc += values * f32x8::splat(*weight);
        }
        output[col..col + 8].copy_from_slice(&acc.to_array());
        col += 8;
    }
    for (out_col, value) in output.iter_mut().enumerate().skip(col) {
        let mut acc = 0.0;
        for (tap, weight) in kernel.iter().enumerate() {
            let source = reflect_index(out_col as isize + tap as isize - radius, width);
            acc += input[source] * weight;
        }
        *value = acc;
    }
}

/// Separable float32 Gaussian; rows and columns are independent rayon bands.
pub(crate) fn gaussian_f32(input: &[f32], height: usize, width: usize, sigma: f32) -> Vec<f32> {
    let kernel = gaussian_kernel(sigma);
    let mut horizontal = vec![0.0; input.len()];
    horizontal
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output)| {
            gaussian_row_simd(
                &input[row * width..(row + 1) * width],
                output,
                width,
                &kernel,
            );
        });

    let mut output = vec![0.0; input.len()];
    output
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            let radius = (kernel.len() / 2) as isize;
            for (col, output) in output_row.iter_mut().enumerate() {
                let mut acc = 0.0;
                for (tap, weight) in kernel.iter().enumerate() {
                    let source_row = reflect_index(row as isize + tap as isize - radius, height);
                    acc += horizontal[source_row * width + col] * weight;
                }
                *output = acc;
            }
        });
    output
}

fn round_ties_even(value: f32) -> u8 {
    let value = value.clamp(0.0, 255.0) as f64;
    let lower = value.floor();
    let fraction = value - lower;
    let rounded = if fraction < 0.5 {
        lower
    } else if fraction > 0.5 {
        lower + 1.0
    } else if (lower as u64).is_multiple_of(2) {
        lower
    } else {
        lower + 1.0
    };
    rounded as u8
}

fn round_fixed_ties_even(sum: i64, denominator: i64) -> u8 {
    let quotient = sum / denominator;
    let remainder = sum % denominator;
    let rounded = if remainder * 2 < denominator {
        quotient
    } else if remainder * 2 > denominator || quotient % 2 != 0 {
        quotient + 1
    } else {
        quotient
    };
    rounded.clamp(0, 255) as u8
}

/// Fixed-point separable uint8 Gaussian: integer taps, row then column, one final round.
pub(crate) fn gaussian_u8(input: &[u8], height: usize, width: usize, sigma: f32) -> Vec<u8> {
    let kernel = gaussian_fixed_kernel(sigma);
    let radius = (kernel.len() / 2) as isize;
    let mut horizontal = vec![0i32; input.len()];
    horizontal
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output)| {
            for (col, value) in output.iter_mut().enumerate() {
                let mut sum = 0i32;
                for (tap, &weight) in kernel.iter().enumerate() {
                    let source = reflect_index(col as isize + tap as isize - radius, width);
                    sum += i32::from(input[row * width + source]) * weight;
                }
                *value = sum;
            }
        });

    let denominator = GAUSSIAN_FIXED_SCALE * GAUSSIAN_FIXED_SCALE;
    let mut output = vec![0u8; input.len()];
    output
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            for (col, value) in output_row.iter_mut().enumerate() {
                let mut sum = 0i64;
                for (tap, &weight) in kernel.iter().enumerate() {
                    let source_row = reflect_index(row as isize + tap as isize - radius, height);
                    sum += i64::from(horizontal[source_row * width + col]) * i64::from(weight);
                }
                *value = round_fixed_ties_even(sum, denominator);
            }
        });
    output
}

#[inline]
fn compare_swap<T: Ord>(values: &mut [T], left: usize, right: usize) {
    if values[left] > values[right] {
        values.swap(left, right);
    }
}

fn median_3x3(values: &mut [u8; 9]) -> u8 {
    // Fixed 9-input sorting network: no data-dependent sort allocation.
    const NETWORK: &[(usize, usize)] = &[
        (0, 1),
        (1, 2),
        (0, 1),
        (3, 4),
        (4, 5),
        (3, 4),
        (6, 7),
        (7, 8),
        (6, 7),
        (0, 3),
        (3, 6),
        (0, 3),
        (1, 4),
        (4, 7),
        (1, 4),
        (2, 5),
        (5, 8),
        (2, 5),
        (2, 4),
        (4, 6),
        (2, 4),
    ];
    for &(left, right) in NETWORK {
        compare_swap(values, left, right);
    }
    values[4]
}

fn histogram_median(histogram: &[u32; 256], bins: &[u32; 16], rank: usize) -> u8 {
    let mut remaining = rank + 1;
    let mut bin = 0;
    while remaining > bins[bin] as usize {
        remaining -= bins[bin] as usize;
        bin += 1;
    }
    let start = bin * 16;
    for (value, &count) in histogram[start..start + 16].iter().enumerate() {
        if remaining <= count as usize {
            return (start + value) as u8;
        }
        remaining -= count as usize;
    }
    255
}

fn histogram_change(histogram: &mut [u32; 256], bins: &mut [u32; 16], value: u8, delta: i32) {
    let index = usize::from(value);
    let bin = index / 16;
    if delta > 0 {
        histogram[index] += delta as u32;
        bins[bin] += delta as u32;
    } else {
        histogram[index] -= (-delta) as u32;
        bins[bin] -= (-delta) as u32;
    }
}

fn median_u8_histogram_row(
    input: &[u8],
    output: &mut [u8],
    row: usize,
    height: usize,
    width: usize,
    size: usize,
) {
    let radius = (size / 2) as isize;
    let rank = size * size / 2;
    let mut histogram = [0u32; 256];
    let mut bins = [0u32; 16];
    for dy in -radius..=radius {
        let source_row = reflect_index(row as isize + dy, height);
        for dx in -radius..=radius {
            let value = input[source_row * width + reflect_index(dx, width)];
            histogram_change(&mut histogram, &mut bins, value, 1);
        }
    }
    output[0] = histogram_median(&histogram, &bins, rank);
    for (col, output_value) in output.iter_mut().enumerate().skip(1) {
        let outgoing = col as isize - radius - 1;
        let incoming = col as isize + radius;
        for dy in -radius..=radius {
            let source_row = reflect_index(row as isize + dy, height);
            let old_value = input[source_row * width + reflect_index(outgoing, width)];
            let new_value = input[source_row * width + reflect_index(incoming, width)];
            histogram_change(&mut histogram, &mut bins, old_value, -1);
            histogram_change(&mut histogram, &mut bins, new_value, 1);
        }
        *output_value = histogram_median(&histogram, &bins, rank);
    }
}

/// uint8 median: a 3x3 compare network, or Huang's moving histogram for larger windows.
pub(crate) fn median_u8(input: &[u8], height: usize, width: usize, size: usize) -> Vec<u8> {
    let radius = (size / 2) as isize;
    let mut output = vec![0u8; input.len()];
    if size == 3 {
        output
            .par_chunks_mut(width)
            .enumerate()
            .for_each(|(row, output_row)| {
                for (col, value) in output_row.iter_mut().enumerate() {
                    let mut window = [0u8; 9];
                    let mut n = 0;
                    for dy in -radius..=radius {
                        let source_row = reflect_index(row as isize + dy, height);
                        for dx in -radius..=radius {
                            window[n] =
                                input[source_row * width + reflect_index(col as isize + dx, width)];
                            n += 1;
                        }
                    }
                    *value = median_3x3(&mut window);
                }
            });
    } else {
        output
            .par_chunks_mut(width)
            .enumerate()
            .for_each(|(row, output_row)| {
                median_u8_histogram_row(input, output_row, row, height, width, size);
            });
    }
    output
}

pub(crate) fn median_f32(input: &[f32], height: usize, width: usize, size: usize) -> Vec<f32> {
    let radius = (size / 2) as isize;
    let mut output = vec![0.0; input.len()];
    output
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            let mut window = vec![0.0f32; size * size];
            for (col, output) in output_row.iter_mut().enumerate() {
                let mut n = 0;
                for dy in -radius..=radius {
                    let source_row = reflect_index(row as isize + dy, height);
                    for dx in -radius..=radius {
                        let source_col = reflect_index(col as isize + dx, width);
                        window[n] = input[source_row * width + source_col];
                        n += 1;
                    }
                }
                window.sort_by(f32::total_cmp);
                *output = window[window.len() / 2];
            }
        });
    output
}

/// Float64 median for the public filter path.
///
/// Windows up to 9x9 use an in-place order statistic and rayon row bands.  A
/// fixed stack buffer keeps the hot loop allocation-free while preserving the
/// exact selected value of SciPy's finite median oracle.
pub(crate) fn median_f64_reflect(
    input: &[f64],
    height: usize,
    width: usize,
    size: usize,
) -> Vec<f64> {
    let radius = (size / 2) as isize;
    let rank = size * size / 2;
    let mut output = vec![0.0; input.len()];
    output
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            let mut window = [0.0f64; 81];
            for (col, output) in output_row.iter_mut().enumerate() {
                let mut count = 0;
                for dy in -radius..=radius {
                    let source_row = reflect_index(row as isize + dy, height);
                    for dx in -radius..=radius {
                        window[count] =
                            input[source_row * width + reflect_index(col as isize + dx, width)];
                        count += 1;
                    }
                }
                let (_, middle, _) = window[..count].select_nth_unstable_by(rank, f64::total_cmp);
                *output = *middle;
            }
        });
    output
}

fn mean_line_f64(values: &[f64], size: usize) -> Vec<f64> {
    let mut output = Vec::with_capacity(values.len().saturating_sub(size - 1));
    let mut sum: f64 = values[..size].iter().sum();
    output.push(sum);
    for index in size..values.len() {
        sum += values[index] - values[index - size];
        output.push(sum);
    }
    output
}

/// Reflect-boundary box mean with contiguous horizontal and transposed
/// vertical passes.  The per-line sum order is unchanged from the reference.
pub(crate) fn mean_f64_reflect(
    input: &[f64],
    height: usize,
    width: usize,
    size: usize,
) -> Vec<f64> {
    let radius = (size / 2) as isize;
    let mut horizontal = vec![0.0; input.len()];
    horizontal
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            let line: Vec<f64> = (-radius..width as isize + radius)
                .map(|column| input[row * width + reflect_index(column, width)])
                .collect();
            let filtered = mean_line_f64(&line, size);
            output_row.copy_from_slice(&filtered);
        });

    let mut transposed = vec![0.0; input.len()];
    transposed
        .par_chunks_mut(height)
        .enumerate()
        .for_each(|(column, output_column)| {
            let line: Vec<f64> = (-radius..height as isize + radius)
                .map(|row| horizontal[reflect_index(row, height) * width + column])
                .collect();
            let filtered = mean_line_f64(&line, size);
            for (row, value) in output_column.iter_mut().enumerate() {
                *value = filtered[row] / (size * size) as f64;
            }
        });

    let mut output = vec![0.0; input.len()];
    output
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            for (column, value) in output_row.iter_mut().enumerate() {
                *value = transposed[column * height + row];
            }
        });
    output
}

fn gaussian_kernel_f64(sigma: f64) -> Vec<f64> {
    let radius = (4.0 * sigma + 0.5).floor() as isize;
    let mut kernel: Vec<f64> = (-radius..=radius)
        .map(|offset| (-0.5 * (offset as f64 / sigma).powi(2)).exp())
        .collect();
    let sum: f64 = kernel.iter().sum();
    kernel.iter_mut().for_each(|value| *value /= sum);
    kernel
}

fn gaussian_line_f64(values: &[f64], output: &mut [f64], kernel: &[f64], reflect: bool) {
    let radius = (kernel.len() / 2) as isize;
    for (column, output) in output.iter_mut().enumerate() {
        let mut sum = 0.0;
        for (tap, weight) in kernel.iter().enumerate() {
            let position = column as isize + tap as isize - radius;
            let source = if reflect {
                reflect_index(position, values.len())
            } else {
                clamp_index(position, values.len())
            };
            sum += values[source] * weight;
        }
        *output = sum;
    }
}

/// Cache-friendly float64 Gaussian with selectable reflect/clamp borders.
///
/// The horizontal pass uses contiguous row bands and the vertical pass uses
/// transposed columns, matching the SPD7b kernel while preserving the original
/// per-line accumulation order.
pub(crate) fn gaussian_f64(
    input: &[f64],
    height: usize,
    width: usize,
    sigma: f64,
    reflect: bool,
) -> Vec<f64> {
    let kernel = gaussian_kernel_f64(sigma);
    let mut horizontal = vec![0.0; input.len()];
    horizontal
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            let line = &input[row * width..(row + 1) * width];
            gaussian_line_f64(line, output_row, &kernel, reflect);
        });

    let mut transposed = vec![0.0; input.len()];
    transposed
        .par_chunks_mut(height)
        .enumerate()
        .for_each(|(column, output_column)| {
            let line: Vec<f64> = (0..height)
                .map(|row| horizontal[row * width + column])
                .collect();
            gaussian_line_f64(&line, output_column, &kernel, reflect);
        });

    let mut output = vec![0.0; input.len()];
    output
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            for (column, value) in output_row.iter_mut().enumerate() {
                *value = transposed[column * height + row];
            }
        });
    output
}

/// Reflect-boundary float64 Gaussian / 反射境界の float64 ガウシアン。
pub(crate) fn gaussian_f64_reflect(
    input: &[f64],
    height: usize,
    width: usize,
    sigma: f64,
) -> Vec<f64> {
    gaussian_f64(input, height, width, sigma, true)
}

/// Float64 bilateral with a precomputed spatial table and parallel row bands.
pub(crate) fn bilateral_f64(
    input: &[f64],
    height: usize,
    width: usize,
    diameter: usize,
    sigma_color: f64,
    sigma_space: f64,
) -> Vec<f64> {
    let radius = (diameter / 2) as isize;
    let space_denominator = 2.0 * sigma_space * sigma_space;
    let spatial: Vec<f64> = (-radius..=radius)
        .flat_map(|dy| {
            (-radius..=radius)
                .map(move |dx| (-((dx * dx + dy * dy) as f64) / space_denominator).exp())
        })
        .collect();
    let color_denominator = 2.0 * sigma_color * sigma_color;
    let mut output = vec![0.0; input.len()];
    output
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            for (column, output) in output_row.iter_mut().enumerate() {
                let center = input[row * width + column];
                let mut weighted = 0.0;
                let mut weights = 0.0;
                for dy in -radius..=radius {
                    let source_row = clamp_index(row as isize + dy, height);
                    for dx in -radius..=radius {
                        let source_column = clamp_index(column as isize + dx, width);
                        let sample = input[source_row * width + source_column];
                        let table_index =
                            ((dy + radius) as usize) * diameter + (dx + radius) as usize;
                        let difference = sample - center;
                        let weight = spatial[table_index]
                            * (-(difference * difference) / color_denominator).exp();
                        weighted += weight * sample;
                        weights += weight;
                    }
                }
                *output = weighted / weights.max(1e-300);
            }
        });
    output
}

struct BilateralLuts {
    spatial: Vec<f32>,
    range_u8: Vec<f32>,
}

fn bilateral_luts(diameter: usize, sigma_color: f32, sigma_space: f32) -> BilateralLuts {
    let radius = (diameter / 2) as isize;
    let space_denominator = 2.0 * sigma_space * sigma_space;
    let spatial = (-radius..=radius)
        .flat_map(|dy| {
            (-radius..=radius)
                .map(move |dx| (-((dx * dx + dy * dy) as f32) / space_denominator).exp())
        })
        .collect();
    let color_denominator = 2.0 * sigma_color * sigma_color;
    let range_u8 = (0..=255)
        .map(|difference| {
            let delta = difference as f32 / 255.0;
            (-(delta * delta) / color_denominator).exp()
        })
        .collect();
    BilateralLuts { spatial, range_u8 }
}

/// Bilateral f32 with a spatial LUT; the continuous range term remains f32.
pub(crate) fn bilateral_f32(
    input: &[f32],
    height: usize,
    width: usize,
    diameter: usize,
    sigma_color: f32,
    sigma_space: f32,
) -> Vec<f32> {
    let radius = (diameter / 2) as isize;
    let luts = bilateral_luts(diameter, sigma_color, sigma_space);
    let mut output = vec![0.0; input.len()];
    output
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            for (col, output) in output_row.iter_mut().enumerate() {
                let center = input[row * width + col];
                let mut weighted_sum = 0.0;
                let mut weight_sum = 0.0;
                for dy in -radius..=radius {
                    let source_row = clamp_index(row as isize + dy, height);
                    for dx in -radius..=radius {
                        let source_col = clamp_index(col as isize + dx, width);
                        let sample = input[source_row * width + source_col];
                        let lut_index =
                            ((dy + radius) as usize) * diameter + (dx + radius) as usize;
                        let difference = sample - center;
                        let range =
                            (-(difference * difference) / (2.0 * sigma_color * sigma_color)).exp();
                        let weight = luts.spatial[lut_index] * range;
                        weighted_sum += weight * sample;
                        weight_sum += weight;
                    }
                }
                *output = weighted_sum / weight_sum;
            }
        });
    output
}

/// uint8 bilateral with spatial and 256-entry value-difference LUTs.
pub(crate) fn bilateral_u8(
    input: &[u8],
    height: usize,
    width: usize,
    diameter: usize,
    sigma_color: f32,
    sigma_space: f32,
) -> Vec<u8> {
    let radius = (diameter / 2) as isize;
    let luts = bilateral_luts(diameter, sigma_color, sigma_space);
    let mut output = vec![0u8; input.len()];
    output
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            for (col, output) in output_row.iter_mut().enumerate() {
                let center = input[row * width + col];
                let mut weighted_sum = 0.0f32;
                let mut weight_sum = 0.0f32;
                for dy in -radius..=radius {
                    let source_row = clamp_index(row as isize + dy, height);
                    for dx in -radius..=radius {
                        let source_col = clamp_index(col as isize + dx, width);
                        let sample = input[source_row * width + source_col];
                        let lut_index =
                            ((dy + radius) as usize) * diameter + (dx + radius) as usize;
                        let difference = usize::from(sample.abs_diff(center));
                        let weight = luts.spatial[lut_index] * luts.range_u8[difference];
                        weighted_sum += weight * f32::from(sample);
                        weight_sum += weight;
                    }
                }
                *output = round_ties_even(weighted_sum / weight_sum);
            }
        });
    output
}

fn extreme<T: Copy + PartialOrd>(left: T, right: T, minimum: bool) -> T {
    if minimum {
        if left < right {
            left
        } else {
            right
        }
    } else if left > right {
        left
    } else {
        right
    }
}

/// One line of the van Herk/Gil-Werman O(1)-per-sample min/max algorithm.
fn van_herk_line<T: Copy + PartialOrd>(line: &[T], size: usize, minimum: bool) -> Vec<T> {
    let radius = size / 2;
    let padded_len = line.len() + 2 * radius;
    let padded: Vec<T> = (0..padded_len)
        .map(|index| line[reflect_index(index as isize - radius as isize, line.len())])
        .collect();
    let mut forward = vec![padded[0]; padded_len];
    let mut backward = vec![padded[0]; padded_len];
    for index in 0..padded_len {
        forward[index] = if index % size == 0 {
            padded[index]
        } else {
            extreme(forward[index - 1], padded[index], minimum)
        };
    }
    for index in (0..padded_len).rev() {
        backward[index] = if index == padded_len - 1 || (index + 1) % size == 0 {
            padded[index]
        } else {
            extreme(backward[index + 1], padded[index], minimum)
        };
    }
    (0..line.len())
        .map(|start| extreme(backward[start], forward[start + size - 1], minimum))
        .collect()
}

fn morph_impl<T: Copy + PartialOrd + Send + Sync>(
    input: &[T],
    height: usize,
    width: usize,
    size: usize,
    minimum: bool,
) -> Vec<T> {
    let mut horizontal = vec![input[0]; input.len()];
    horizontal
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            let source = &input[row * width..(row + 1) * width];
            output_row.copy_from_slice(&van_herk_line(source, size, minimum));
        });

    // Transposing makes vertical lines contiguous, so rayon can split columns
    // without sharing writable rows or changing the per-line reduction order.
    let mut vertical_transposed = vec![input[0]; input.len()];
    vertical_transposed
        .par_chunks_mut(height)
        .enumerate()
        .for_each(|(col, output_col)| {
            let source: Vec<T> = (0..height)
                .map(|row| horizontal[row * width + col])
                .collect();
            output_col.copy_from_slice(&van_herk_line(&source, size, minimum));
        });
    let mut output = vec![input[0]; input.len()];
    output
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            for (col, output) in output_row.iter_mut().enumerate() {
                *output = vertical_transposed[col * height + row];
            }
        });
    output
}

pub(crate) fn erode_u8(input: &[u8], height: usize, width: usize, size: usize) -> Vec<u8> {
    morph_impl(input, height, width, size, true)
}

pub(crate) fn dilate_u8(input: &[u8], height: usize, width: usize, size: usize) -> Vec<u8> {
    morph_impl(input, height, width, size, false)
}

pub(crate) fn erode_f32(input: &[f32], height: usize, width: usize, size: usize) -> Vec<f32> {
    morph_impl(input, height, width, size, true)
}

pub(crate) fn dilate_f32(input: &[f32], height: usize, width: usize, size: usize) -> Vec<f32> {
    morph_impl(input, height, width, size, false)
}

pub(crate) fn erode_f64_reflect(
    input: &[f64],
    height: usize,
    width: usize,
    size: usize,
) -> Vec<f64> {
    morph_impl(input, height, width, size, true)
}

pub(crate) fn dilate_f64_reflect(
    input: &[f64],
    height: usize,
    width: usize,
    size: usize,
) -> Vec<f64> {
    morph_impl(input, height, width, size, false)
}

#[inline]
fn bilinear_sample(
    input: &[f32],
    height: usize,
    width: usize,
    source_x: f64,
    source_y: f64,
) -> f32 {
    let x_floor = source_x.floor() as isize;
    let y_floor = source_y.floor() as isize;
    let x_alpha = (source_x - x_floor as f64) as f32;
    let y_alpha = (source_y - y_floor as f64) as f32;
    let top_left = input[reflect_index(y_floor, height) * width + reflect_index(x_floor, width)];
    let top_right =
        input[reflect_index(y_floor, height) * width + reflect_index(x_floor + 1, width)];
    let bottom_left =
        input[reflect_index(y_floor + 1, height) * width + reflect_index(x_floor, width)];
    let bottom_right =
        input[reflect_index(y_floor + 1, height) * width + reflect_index(x_floor + 1, width)];
    (1.0 - x_alpha) * (1.0 - y_alpha) * top_left
        + x_alpha * (1.0 - y_alpha) * top_right
        + (1.0 - x_alpha) * y_alpha * bottom_left
        + x_alpha * y_alpha * bottom_right
}

/// Fast bilinear inverse affine warp.  The strict entry point below is cubic.
pub(crate) fn warp_affine_f32_fast(
    input: &[f32],
    height: usize,
    width: usize,
    matrix: [f64; 6],
) -> Vec<f32> {
    let mut output = vec![0.0; input.len()];
    output
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            for (col, output) in output_row.iter_mut().enumerate() {
                let x = col as f64;
                let y = row as f64;
                let source_x = matrix[0] * x + matrix[1] * y + matrix[2];
                let source_y = matrix[3] * x + matrix[4] * y + matrix[5];
                *output = bilinear_sample(input, height, width, source_x, source_y);
            }
        });
    output
}

fn spline_prefilter_line(input: &[f64]) -> Vec<f64> {
    if input.len() == 1 {
        return input.to_vec();
    }
    // This is SciPy's stable causal/anti-causal cubic B-spline recurrence.
    // Keeping it here avoids a platform-specific interpolation library while
    // retaining the exact reflect boundary initialization.
    let n = input.len();
    let pole = -0.267_949_192_431_122_7f64;
    let gain = (1.0 - pole) * (1.0 - 1.0 / pole);
    let mut coefficients: Vec<f64> = input.iter().map(|value| value * gain).collect();

    let pole_n = pole.powi(n as i32);
    let mut sum = coefficients[0] + pole_n * coefficients[n - 1];
    let mut pole_i = pole;
    for index in 1..n {
        sum += pole_i * (coefficients[index] + pole_n * coefficients[n - 1 - index]);
        pole_i *= pole;
    }
    coefficients[0] += sum * pole / (1.0 - pole_n * pole_n);
    for index in 1..n {
        coefficients[index] += pole * coefficients[index - 1];
    }
    coefficients[n - 1] *= pole / (pole - 1.0);
    for index in (0..n - 1).rev() {
        coefficients[index] = pole * (coefficients[index + 1] - coefficients[index]);
    }
    coefficients
}

fn spline_prefilter(input: &[f32], height: usize, width: usize) -> Vec<f64> {
    let mut horizontal = vec![0.0f64; input.len()];
    horizontal
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output)| {
            let source: Vec<f64> = input[row * width..(row + 1) * width]
                .iter()
                .map(|&value| f64::from(value))
                .collect();
            output.copy_from_slice(&spline_prefilter_line(&source));
        });

    let mut vertical_transposed = vec![0.0f64; input.len()];
    vertical_transposed
        .par_chunks_mut(height)
        .enumerate()
        .for_each(|(col, output)| {
            let source: Vec<f64> = (0..height)
                .map(|row| horizontal[row * width + col])
                .collect();
            output.copy_from_slice(&spline_prefilter_line(&source));
        });
    vertical_transposed
}

#[inline]
fn cubic_weights(fraction: f64) -> [f64; 4] {
    let f2 = fraction * fraction;
    let f3 = f2 * fraction;
    [
        (1.0 - fraction).powi(3) / 6.0,
        (3.0 * f3 - 6.0 * f2 + 4.0) / 6.0,
        (-3.0 * f3 + 3.0 * f2 + 3.0 * fraction + 1.0) / 6.0,
        f3 / 6.0,
    ]
}

#[inline]
fn reflect_coordinate(coordinate: f64, len: usize) -> f64 {
    let period = 2.0 * len as f64;
    let wrapped = coordinate.rem_euclid(period);
    if wrapped < len as f64 {
        wrapped
    } else {
        period - wrapped - 1.0
    }
}

#[inline]
fn cubic_sample(
    coefficients: &[f64],
    height: usize,
    width: usize,
    source_x: f64,
    source_y: f64,
) -> f32 {
    let source_x = reflect_coordinate(source_x, width);
    let source_y = reflect_coordinate(source_y, height);
    let x_floor = source_x.floor() as isize;
    let y_floor = source_y.floor() as isize;
    let x_weights = cubic_weights(source_x - x_floor as f64);
    let y_weights = cubic_weights(source_y - y_floor as f64);
    let mut result = 0.0;
    for (dy, &y_weight) in y_weights.iter().enumerate() {
        let source_row = reflect_index(y_floor + dy as isize - 1, height);
        for (dx, &x_weight) in x_weights.iter().enumerate() {
            let source_col = reflect_index(x_floor + dx as isize - 1, width);
            result += y_weight * x_weight * coefficients[source_col * height + source_row];
        }
    }
    result as f32
}

/// Strict cubic inverse affine warp matching Fullseye/SciPy order=3 reflect.
pub(crate) fn warp_affine_f32(
    input: &[f32],
    height: usize,
    width: usize,
    matrix: [f64; 6],
) -> Vec<f32> {
    let coefficients = spline_prefilter(input, height, width);
    let mut output = vec![0.0; input.len()];
    output
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            for (col, output) in output_row.iter_mut().enumerate() {
                let x = col as f64;
                let y = row as f64;
                let source_x = matrix[0] * x + matrix[1] * y + matrix[2];
                let source_y = matrix[3] * x + matrix[4] * y + matrix[5];
                *output = cubic_sample(&coefficients, height, width, source_x, source_y);
            }
        });
    output
}

pub(crate) fn warp_affine_u8(
    input: &[u8],
    height: usize,
    width: usize,
    matrix: [f64; 6],
) -> Vec<u8> {
    let normalized: Vec<f32> = input.iter().map(|&value| value as f32 / 255.0).collect();
    warp_affine_f32(&normalized, height, width, matrix)
        .into_iter()
        .map(|value| round_ties_even(value * 255.0))
        .collect()
}

pub(crate) fn warp_affine_u8_fast(
    input: &[u8],
    height: usize,
    width: usize,
    matrix: [f64; 6],
) -> Vec<u8> {
    let normalized: Vec<f32> = input.iter().map(|&value| value as f32 / 255.0).collect();
    warp_affine_f32_fast(&normalized, height, width, matrix)
        .into_iter()
        .map(|value| round_ties_even(value * 255.0))
        .collect()
}

/// Sobel magnitude with Fullseye's reflect border and per-image normalization.
pub(crate) fn sobel_mag_f32(input: &[f32], height: usize, width: usize) -> Vec<f32> {
    let mut output = vec![0.0; input.len()];
    output
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            for (col, output) in output_row.iter_mut().enumerate() {
                let r = row as isize;
                let c = col as isize;
                let sample = |dy: isize, dx: isize| {
                    input[reflect_index(r + dy, height) * width + reflect_index(c + dx, width)]
                };
                let gx = sample(-1, 1) + 2.0 * sample(0, 1) + sample(1, 1)
                    - sample(-1, -1)
                    - 2.0 * sample(0, -1)
                    - sample(1, -1);
                let gy = sample(1, -1) + 2.0 * sample(1, 0) + sample(1, 1)
                    - sample(-1, -1)
                    - 2.0 * sample(-1, 0)
                    - sample(-1, 1);
                *output = gx.hypot(gy);
            }
        });
    normalize_magnitude(&mut output);
    output
}

fn normalize_magnitude(output: &mut [f32]) {
    let maximum = output.par_iter().copied().reduce(|| 0.0, f32::max);
    if maximum > 1.0e-8 {
        output.par_iter_mut().for_each(|value| *value /= maximum);
    }
}

/// uint8 Sobel uses signed int16 gradients before float32 magnitude.
pub(crate) fn sobel_mag_u8(input: &[u8], height: usize, width: usize) -> Vec<f32> {
    let mut output = vec![0.0; input.len()];
    output
        .par_chunks_mut(width)
        .enumerate()
        .for_each(|(row, output_row)| {
            for (col, output) in output_row.iter_mut().enumerate() {
                let r = row as isize;
                let c = col as isize;
                let sample = |dy: isize, dx: isize| -> i16 {
                    i16::from(
                        input[reflect_index(r + dy, height) * width + reflect_index(c + dx, width)],
                    )
                };
                let gx: i16 = sample(-1, 1) + 2 * sample(0, 1) + sample(1, 1)
                    - sample(-1, -1)
                    - 2 * sample(0, -1)
                    - sample(1, -1);
                let gy: i16 = sample(1, -1) + 2 * sample(1, 0) + sample(1, 1)
                    - sample(-1, -1)
                    - 2 * sample(-1, 0)
                    - sample(-1, 1);
                *output = f32::from(gx).hypot(f32::from(gy));
            }
        });
    normalize_magnitude(&mut output);
    output
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reflect_matches_the_half_pixel_edge_rule() {
        let got: Vec<usize> = (-4..8).map(|i| reflect_index(i, 4)).collect();
        assert_eq!(got, vec![3, 2, 1, 0, 0, 1, 2, 3, 3, 2, 1, 0]);
    }

    #[test]
    fn gaussian_constant_is_constant() {
        let input = vec![0.25f32; 3 * 5];
        let output = gaussian_f32(&input, 3, 5, 1.0);
        assert!(output.iter().all(|&x| (x - 0.25).abs() < 1.0e-6));
        let integer = gaussian_u8(&[127; 15], 3, 5, 3.0);
        assert!(integer.iter().all(|&x| x == 127));
    }

    #[test]
    fn median_and_morphology_keep_a_single_pixel_image_valid() {
        let input = [127u8];
        assert_eq!(median_u8(&input, 1, 1, 5), input);
        assert_eq!(erode_u8(&input, 1, 1, 15), input);
        assert_eq!(dilate_u8(&input, 1, 1, 15), input);
    }

    #[test]
    fn affine_identity_and_signed_translation_are_defined() {
        let input = [1.0f32, 2.0, 3.0, 4.0];
        assert_eq!(
            warp_affine_f32(&input, 2, 2, [1.0, 0.0, 0.0, 0.0, 1.0, 0.0]),
            input
        );
        let translated = warp_affine_f32_fast(&input, 2, 2, [1.0, 0.0, -1.0, 0.0, 1.0, 0.0]);
        assert_eq!(translated, vec![1.0, 1.0, 3.0, 3.0]);
    }

    #[test]
    fn sobel_constant_has_zero_signed_response_before_normalization() {
        let input = vec![0.5f32; 9];
        assert!(sobel_mag_f32(&input, 3, 3).iter().all(|&x| x == 0.0));
    }

    #[test]
    fn van_herk_matches_direct_extrema_on_a_short_signed_line() {
        let input = [3i16, -2, 7, 1, 4];
        for minimum in [true, false] {
            let got = van_herk_line(&input, 3, minimum);
            let expected: Vec<i16> = (0..input.len())
                .map(|center| {
                    (-1..=1)
                        .map(|offset| input[reflect_index(center as isize + offset, input.len())])
                        .reduce(|left, right| extreme(left, right, minimum))
                        .expect("non-empty window")
                })
                .collect();
            assert_eq!(got, expected);
        }
    }
}
