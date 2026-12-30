//! Exact selection over padded image windows / 余白付き画像窓での厳密な順位選択。

use numpy::{ndarray::Array2, IntoPyArray, PyArray2, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::{exceptions::PyValueError, prelude::*};

type Span = (usize, usize);
type Step = (usize, usize, u8);
type Results<'py> = Vec<Bound<'py, PyArray2<f64>>>;

#[derive(Clone, Copy)]
struct Image {
    height: usize,
    width: usize,
    stride: usize,
}

impl Image {
    fn new(
        input: &PyReadonlyArray2<'_, f64>,
        (height, width): (usize, usize),
        kh: usize,
        kw: usize,
    ) -> PyResult<Self> {
        let shape = input.shape();
        if height == 0
            || width == 0
            || kh == 0
            || kw == 0
            || height.checked_add(kh - 1) != Some(shape[0])
            || width.checked_add(kw - 1) != Some(shape[1])
        {
            return Err(PyValueError::new_err(
                "rank window: incompatible padded shape",
            ));
        }
        Ok(Self {
            height,
            width,
            stride: shape[1],
        })
    }

    fn arrays<'py>(self, py: Python<'py>, values: Vec<Vec<f64>>) -> Results<'py> {
        values
            .into_iter()
            .map(|values| {
                Array2::from_shape_vec((self.height, self.width), values)
                    .expect("rank output dimensions")
                    .into_pyarray(py)
            })
            .collect()
    }
}

fn copied(input: &PyReadonlyArray2<'_, f64>) -> PyResult<Vec<f64>> {
    let values: Vec<f64> = if input.is_c_contiguous() {
        input.as_slice().expect("C-contiguous rank input").to_vec()
    } else {
        input.as_array().iter().copied().collect()
    };
    if values
        .iter()
        .any(|value| !value.is_finite() || value.to_bits() == (-0.0f64).to_bits())
    {
        return Err(PyValueError::new_err(
            "rank window: expected finite samples without negative zero",
        ));
    }
    Ok(values)
}

struct Network {
    offsets: Vec<usize>,
    steps: Vec<Step>,
    outputs: Vec<usize>,
}

fn scalar(wires: &mut [f64; 25], steps: &[Step]) {
    for &(lo, hi, writes) in steps {
        let a = wires[lo];
        let b = wires[hi];
        if writes & 1 != 0 {
            wires[lo] = if a < b { a } else { b };
        }
        if writes & 2 != 0 {
            wires[hi] = if a > b { a } else { b };
        }
    }
}

#[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
mod avx {
    #[cfg(target_arch = "x86")]
    use std::arch::x86::*;
    #[cfg(target_arch = "x86_64")]
    use std::arch::x86_64::*;

    use super::{Image, Network};

    /// The caller checks AVX2 and all lane accesses stay within each row.
    /// 呼び出し元で AVX2 を確認し、各レーンのアクセスは行内に収まる。
    #[target_feature(enable = "avx2")]
    pub(super) unsafe fn row(
        input: &[f64],
        image: Image,
        plan: &Network,
        output: &mut [Vec<f64>],
        y: usize,
    ) -> usize {
        let end = image.width / 4 * 4;
        let mut wires = [_mm256_setzero_pd(); 25];
        for x in (0..end).step_by(4) {
            let start = input.as_ptr().add(y * image.stride + x);
            for (wire, &offset) in wires.iter_mut().zip(&plan.offsets) {
                *wire = _mm256_loadu_pd(start.add(offset));
            }
            for &(lo, hi, writes) in &plan.steps {
                let a = wires[lo];
                let b = wires[hi];
                if writes & 1 != 0 {
                    wires[lo] = _mm256_min_pd(a, b);
                }
                if writes & 2 != 0 {
                    wires[hi] = _mm256_max_pd(a, b);
                }
            }
            for (dst, &wire) in output.iter_mut().zip(&plan.outputs) {
                _mm256_storeu_pd(dst.as_mut_ptr().add(y * image.width + x), wires[wire]);
            }
        }
        end
    }
}

/// Whether the processor can run the vector network / 比較網の SIMD 命令を実行できるかを返す。
#[pyfunction]
fn rank_network_simd() -> bool {
    #[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
    {
        is_x86_feature_detected!("avx2")
    }
    #[cfg(not(any(target_arch = "x86", target_arch = "x86_64")))]
    {
        false
    }
}

fn network(input: &[f64], image: Image, plan: &Network) -> Vec<Vec<f64>> {
    let mut output = vec![vec![0.0; image.height * image.width]; plan.outputs.len()];
    #[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
    let avx2 = rank_network_simd();
    let mut wires = [0.0; 25];
    for y in 0..image.height {
        #[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
        let start = if avx2 {
            // Both the feature and the validated padded dimensions hold here.
            // ここでは命令セットと余白付き寸法を確認済み。
            unsafe { avx::row(input, image, plan, &mut output, y) }
        } else {
            0
        };
        #[cfg(not(any(target_arch = "x86", target_arch = "x86_64")))]
        let start = 0;
        for x in start..image.width {
            let base = y * image.stride + x;
            for (wire, &offset) in wires.iter_mut().zip(&plan.offsets) {
                *wire = input[base + offset];
            }
            scalar(&mut wires, &plan.steps);
            for (dst, &wire) in output.iter_mut().zip(&plan.outputs) {
                dst[y * image.width + x] = wires[wire];
            }
        }
    }
    output
}

/// Select one or two wires of a supplied small-window network / 小窓の比較網から指定の順位を選ぶ。
/// Input is a finite float64 padded image, without negative zero.
/// 入力は負のゼロを含まない有限の float64 余白付き画像。
#[pyfunction]
fn rank_network_f64<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, f64>,
    shape: (usize, usize),
    size: (usize, usize),
    columns: Vec<Span>,
    steps: Vec<Step>,
    outputs: Vec<usize>,
) -> PyResult<Results<'py>> {
    let (kh, kw) = size;
    let image = Image::new(&input, shape, kh, kw)?;
    if kh > 5
        || kw > 5
        || columns.len() != kw
        || columns.iter().any(|&(start, end)| start >= end || end > kh)
    {
        return Err(PyValueError::new_err(
            "rank window: invalid network columns",
        ));
    }
    let offsets: Vec<_> = columns
        .iter()
        .enumerate()
        .flat_map(|(x, &(start, end))| (start..end).map(move |y| y * image.stride + x))
        .collect();
    if !(1..=2).contains(&outputs.len())
        || outputs.iter().any(|&wire| wire >= offsets.len())
        || steps.iter().any(|&(lo, hi, writes)| {
            lo >= offsets.len() || hi >= offsets.len() || lo == hi || !(1..=3).contains(&writes)
        })
    {
        return Err(PyValueError::new_err("rank window: invalid network wires"));
    }
    let plan = Network {
        offsets,
        steps,
        outputs,
    };
    let values = copied(&input)?;
    Ok(image.arrays(py, py.detach(|| network(&values, image, &plan))))
}

struct Histogram {
    counts: Vec<u16>,
    bits: [Vec<u64>; 3],
}

impl Histogram {
    fn new(size: usize) -> Self {
        let words = size.div_ceil(64);
        let groups = words.div_ceil(64);
        Self {
            counts: vec![0; size],
            bits: [
                vec![0; words],
                vec![0; groups],
                vec![0; groups.div_ceil(64)],
            ],
        }
    }

    #[inline]
    fn add(&mut self, rank: usize) {
        self.counts[rank] += 1;
        if self.counts[rank] == 1 {
            let (word, group) = (rank >> 6, rank >> 12);
            if self.bits[0][word] == 0 {
                if self.bits[1][group] == 0 {
                    self.bits[2][group >> 6] |= 1 << (group & 63);
                }
                self.bits[1][group] |= 1 << (word & 63);
            }
            self.bits[0][word] |= 1 << (rank & 63);
        }
    }

    #[inline]
    fn remove(&mut self, rank: usize) {
        self.counts[rank] -= 1;
        if self.counts[rank] == 0 {
            let (word, group) = (rank >> 6, rank >> 12);
            self.bits[0][word] &= !(1 << (rank & 63));
            if self.bits[0][word] == 0 {
                self.bits[1][group] &= !(1 << (word & 63));
                if self.bits[1][group] == 0 {
                    self.bits[2][group >> 6] &= !(1 << (group & 63));
                }
            }
        }
    }

    /// Find the next or previous occupied rank through the summary words.
    /// 上位ビット表をたどって次または前の使用中順位を探す。
    #[inline]
    fn occupied<const BACK: bool>(&self, mut index: usize) -> usize {
        let mut level = 0;
        loop {
            let (word, bit) = (index >> 6, index & 63);
            let mask = if BACK {
                u64::MAX >> (63 - bit)
            } else {
                u64::MAX << bit
            };
            let available = self.bits[level].get(word).copied().unwrap_or(0) & mask;
            if available != 0 {
                let edge = |bits: u64| {
                    if BACK {
                        63 - bits.leading_zeros()
                    } else {
                        bits.trailing_zeros()
                    }
                };
                index = word * 64 + edge(available) as usize;
                while level > 0 {
                    level -= 1;
                    index = index * 64 + edge(self.bits[level][index]) as usize;
                }
                return index;
            }
            if level < 2 {
                index = if BACK { word - 1 } else { word + 1 };
                level += 1;
            } else {
                index = if BACK { word * 64 - 1 } else { (word + 1) * 64 };
            }
        }
    }
}

#[derive(Clone, Copy, Default)]
struct Cursor {
    rank: usize,
    below: usize,
}

impl Cursor {
    fn seek(&mut self, hist: &Histogram, target: usize) -> usize {
        while self.below > target {
            self.rank = hist.occupied::<true>(self.rank - 1);
            self.below -= hist.counts[self.rank] as usize;
        }
        loop {
            let at = hist.counts[self.rank] as usize;
            if self.below + at > target {
                return self.rank;
            }
            self.below += at;
            self.rank = hist.occupied::<false>(self.rank + 1);
        }
    }
}

fn compress(values: &[f64]) -> (Vec<f64>, Vec<u32>) {
    let mut indices: Vec<_> = values
        .iter()
        .enumerate()
        .map(|(i, value)| {
            let bits = value.to_bits();
            let key = if bits >> 63 == 0 {
                bits ^ (1 << 63)
            } else {
                !bits
            };
            (key, i as u32)
        })
        .collect();
    indices.sort_unstable_by_key(|&(key, _)| key);
    let mut levels = Vec::new();
    let mut codes = vec![0; values.len()];
    for (_, index) in indices {
        let i = index as usize;
        if levels.last() != Some(&values[i]) {
            levels.push(values[i]);
        }
        codes[i] = (levels.len() - 1) as u32;
    }
    (levels, codes)
}

fn histogram<const N: usize>(
    input: &[f64],
    image: Image,
    spans: &[Span],
    kw: usize,
    ranks: &[usize],
) -> Vec<Vec<f64>> {
    let mut output = vec![vec![0.0; image.height * image.width]; N];
    for top in (0..image.height).step_by(64) {
        let height = 64.min(image.height - top);
        for left in (0..image.width).step_by(256) {
            let width = 256.min(image.width - left);
            let stride = width + kw - 1;
            let mut tile = Vec::with_capacity((height + spans.len() - 1) * stride);
            for y in top..top + height + spans.len() - 1 {
                let offset = y * image.stride + left;
                tile.extend_from_slice(&input[offset..offset + stride]);
            }
            let (levels, codes) = compress(&tile);
            let mut hist = Histogram::new(levels.len());
            for y in 0..height {
                let codes = &codes[y * stride..];
                let mut cursors = [Cursor::default(); N];
                for (row, &(start, end)) in spans.iter().enumerate() {
                    for &rank in &codes[row * stride + start..row * stride + end] {
                        hist.add(rank as usize);
                    }
                }
                for x in 0..width {
                    for (i, cursor) in cursors.iter_mut().enumerate() {
                        let selected = cursor.seek(&hist, ranks[i]);
                        output[i][(top + y) * image.width + left + x] = levels[selected];
                    }
                    if x + 1 == width {
                        break;
                    }
                    for (row, &(start, end)) in spans.iter().enumerate() {
                        let base = row * stride + x;
                        let outgoing = codes[base + start] as usize;
                        let incoming = codes[base + end] as usize;
                        if outgoing == incoming {
                            continue;
                        }
                        hist.remove(outgoing);
                        hist.add(incoming);
                        for cursor in &mut cursors {
                            cursor.below += usize::from(incoming < cursor.rank);
                            cursor.below -= usize::from(outgoing < cursor.rank);
                        }
                    }
                }
                for (row, &(start, end)) in spans.iter().enumerate() {
                    let base = row * stride + width - 1;
                    for &rank in &codes[base + start..base + end] {
                        hist.remove(rank as usize);
                    }
                }
            }
        }
    }
    output
}

/// Select ranks using a sliding histogram of dense ranks / 密な順位の移動ヒストグラムで順位を選ぶ。
/// Each window row supplies one half-open span, and ranks are zero-based.
/// 窓の各行に半開区間を指定し、順位はゼロ始まり。
#[pyfunction]
fn rank_histogram_f64<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, f64>,
    shape: (usize, usize),
    kw: usize,
    spans: Vec<Span>,
    ranks: Vec<usize>,
) -> PyResult<Results<'py>> {
    let image = Image::new(&input, shape, spans.len(), kw)?;
    if kw > 31 || spans.len() > 31 || spans.iter().any(|&(start, end)| start >= end || end > kw) {
        return Err(PyValueError::new_err(
            "rank window: invalid histogram spans",
        ));
    }
    let area: usize = spans.iter().map(|&(start, end)| end - start).sum();
    if !(1..=2).contains(&ranks.len()) || ranks.iter().any(|&rank| rank >= area) {
        return Err(PyValueError::new_err("rank window: invalid histogram rank"));
    }
    let values = copied(&input)?;
    let output = py.detach(|| {
        if ranks.len() == 1 {
            histogram::<1>(&values, image, &spans, kw, &ranks)
        } else {
            histogram::<2>(&values, image, &spans, kw, &ranks)
        }
    });
    Ok(image.arrays(py, output))
}

pub(super) fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(rank_network_simd, m)?)?;
    m.add_function(wrap_pyfunction!(rank_network_f64, m)?)?;
    m.add_function(wrap_pyfunction!(rank_histogram_f64, m)?)?;
    Ok(())
}
