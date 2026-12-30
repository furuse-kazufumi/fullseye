//! Optional Rust kernels for the native-kernel bake-off.
//!
//! The public functions are typed by NumPy dtype and always return a fresh
//! array.  Inputs may be strided and read-only.  The six operators use stable
//! `wide` SIMD where the arithmetic is lane-independent and rayon for row/line
//! parallelism; no nightly feature or mutation of the caller's array is needed.

use numpy::{PyArray2, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;

mod features;
mod filters;
mod functions;
mod kernels;
mod rank_window;

fn shape<T>(input: &PyReadonlyArray2<'_, T>, name: &str) -> PyResult<(usize, usize)>
where
    T: numpy::Element,
{
    let dims = input.shape();
    let height = dims[0];
    let width = dims[1];
    if height == 0 || width == 0 {
        return Err(PyValueError::new_err(format!(
            "{name}: input must be a non-empty 2-D image"
        )));
    }
    Ok((height, width))
}

fn copy_input<T>(input: &PyReadonlyArray2<'_, T>, name: &str) -> PyResult<(usize, usize, Vec<T>)>
where
    T: numpy::Element + Copy,
{
    let (height, width) = shape(input, name)?;
    let values = input.as_array().iter().copied().collect();
    Ok((height, width, values))
}

fn copy_f32_input(
    input: &PyReadonlyArray2<'_, f32>,
    name: &str,
) -> PyResult<(usize, usize, Vec<f32>)> {
    let (height, width, values) = copy_input(input, name)?;
    if values.iter().any(|value| !value.is_finite()) {
        return Err(PyValueError::new_err(format!(
            "{name}: input contains NaN or infinity"
        )));
    }
    Ok((height, width, values))
}

fn copy_f64_input(
    input: &PyReadonlyArray2<'_, f64>,
    name: &str,
) -> PyResult<(usize, usize, Vec<f64>)> {
    let (height, width, values) = copy_input(input, name)?;
    if values.iter().any(|value| !value.is_finite()) {
        return Err(PyValueError::new_err(format!(
            "{name}: input contains NaN or infinity"
        )));
    }
    Ok((height, width, values))
}

/// Float64 feature-stage Gaussian used by the parity harness.
#[pyfunction]
fn feature_gaussian_f64<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, f64>,
    sigma: f64,
    reflect: bool,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    if !sigma.is_finite() || sigma <= 0.0 {
        return Err(PyValueError::new_err(
            "feature_gaussian_f64: sigma must be finite and > 0",
        ));
    }
    let (height, width, values) = copy_f64_input(&input, "feature_gaussian_f64")?;
    let output = py.detach(|| features::gaussian(&values, height, width, sigma, reflect));
    if output.iter().any(|value| !value.is_finite()) {
        return Err(PyValueError::new_err(
            "feature_gaussian_f64: kernel output contains NaN or infinity",
        ));
    }
    output_array(py, height, width, output)
}

#[pyfunction]
fn feature_orientation_f64<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'_, f64>,
    y: usize,
    x: usize,
    sigma: f64,
) -> PyResult<Vec<f64>> {
    let (height, width, values) = copy_f64_input(&input, "feature_orientation_f64")?;
    if y >= height || x >= width {
        return Err(PyValueError::new_err(
            "feature_orientation_f64: point out of bounds",
        ));
    }
    Ok(py.detach(|| features::orientation(&values, height, width, y, x, sigma)))
}

#[pyfunction]
fn feature_sift_descriptor_f64<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'_, f64>,
    y: usize,
    x: usize,
    angle: f64,
    sigma: f64,
) -> PyResult<Option<Vec<f32>>> {
    let (height, width, values) = copy_f64_input(&input, "feature_sift_descriptor_f64")?;
    if y >= height || x >= width {
        return Err(PyValueError::new_err(
            "feature_sift_descriptor_f64: point out of bounds",
        ));
    }
    Ok(py.detach(|| {
        features::sift_descriptor(&values, height, width, y, x, angle, sigma).map(|v| v.to_vec())
    }))
}

fn output_array<'py, T>(
    py: Python<'py>,
    _height: usize,
    width: usize,
    values: Vec<T>,
) -> PyResult<Bound<'py, PyArray2<T>>>
where
    T: numpy::Element + Clone,
{
    let rows: Vec<Vec<T>> = values.chunks(width).map(|row| row.to_vec()).collect();
    PyArray2::from_vec2(py, &rows).map_err(|error| PyValueError::new_err(error.to_string()))
}

fn validate_sigma(sigma: f64, name: &str) -> PyResult<f32> {
    if !sigma.is_finite() || sigma <= 0.0 {
        return Err(PyValueError::new_err(format!(
            "{name}: sigma must be finite and > 0"
        )));
    }
    let narrowed = sigma as f32;
    if !narrowed.is_finite() || narrowed <= 0.0 {
        return Err(PyValueError::new_err(format!(
            "{name}: sigma is below the finite f32 minimum"
        )));
    }
    Ok(narrowed)
}

fn validate_sigma_for_image(sigma: f64, height: usize, width: usize, name: &str) -> PyResult<f32> {
    let narrowed = validate_sigma(sigma, name)?;
    let max_dim = height.max(width);
    let max_radius = max_dim.checked_mul(4).unwrap_or((isize::MAX as usize) / 2);
    let radius = (4.0 * f64::from(narrowed) + 0.5).floor();
    if !radius.is_finite() || radius > max_radius as f64 {
        return Err(PyValueError::new_err(format!(
            "{name}: sigma-derived radius exceeds the image safety limit"
        )));
    }
    Ok(narrowed)
}

fn validate_f64_radius(sigma: f64, height: usize, width: usize, name: &str) -> PyResult<()> {
    if !sigma.is_finite() || sigma <= 0.0 {
        return Err(PyValueError::new_err(format!(
            "{name}: sigma must be finite and > 0"
        )));
    }
    let max_dim = height.max(width);
    let max_radius = max_dim.checked_mul(4).unwrap_or((isize::MAX as usize) / 2);
    let radius = (4.0 * sigma + 0.5).floor();
    if !radius.is_finite() || radius > max_radius as f64 {
        return Err(PyValueError::new_err(format!(
            "{name}: sigma-derived radius exceeds the image safety limit"
        )));
    }
    Ok(())
}

fn ensure_finite_f32(values: &[f32], name: &str) -> PyResult<()> {
    if values.iter().any(|value| !value.is_finite()) {
        return Err(PyValueError::new_err(format!(
            "{name}: kernel output contains NaN or infinity"
        )));
    }
    Ok(())
}

fn output_f32_array<'py>(
    py: Python<'py>,
    height: usize,
    width: usize,
    values: Vec<f32>,
    name: &str,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    ensure_finite_f32(&values, name)?;
    output_array(py, height, width, values)
}

fn validate_size(size: usize, name: &str) -> PyResult<usize> {
    if size == 0 || size.is_multiple_of(2) || size > 255 {
        return Err(PyValueError::new_err(format!(
            "{name}: window size must be an odd integer in 1..=255"
        )));
    }
    Ok(size)
}

fn validate_bilateral(
    diameter: usize,
    sigma_color: f64,
    sigma_space: f64,
    name: &str,
) -> PyResult<(usize, f32, f32)> {
    if diameter == 0 || diameter.is_multiple_of(2) || diameter > 255 {
        return Err(PyValueError::new_err(format!(
            "{name}: d must be an odd integer in 1..=255"
        )));
    }
    let color = validate_sigma(sigma_color, name)?;
    let space = validate_sigma(sigma_space, name)?;
    Ok((diameter, color, space))
}

/// Float64 filters matching the public `ops.py` image contract. / 公開 `ops.py` の画像契約に一致する float64 フィルタ。
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn filters_f64<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, f64>,
    op: &str,
    size: usize,
    border: &str,
    shape: &str,
    sigma: f64,
    sigma_color: f64,
    sigma_space: f64,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    let border = match border {
        "reflect" => filters::Border::Reflect,
        "nearest" => filters::Border::Nearest,
        "constant" => filters::Border::Constant,
        "wrap" => filters::Border::Wrap,
        _ => return Err(PyValueError::new_err("filters_f64: unknown border mode")),
    };
    let shape = match shape {
        "square" => filters::Shape::Square,
        "cross" => filters::Shape::Cross,
        "disc" => filters::Shape::Disc,
        "line" => filters::Shape::Line,
        _ => {
            return Err(PyValueError::new_err(
                "filters_f64: unknown structuring-element shape",
            ))
        }
    };
    if input.ndim() != 2 {
        return Err(PyValueError::new_err(
            "filters_f64: input must be a 2-D image",
        ));
    }
    if size == 0 || size.is_multiple_of(2) || size > 255 {
        return Err(PyValueError::new_err(
            "filters_f64: window size must be an odd integer in 1..=255",
        ));
    }
    let (height, width, values) = copy_input(&input, "filters_f64")?;
    let op = op.to_owned();
    validate_f64_radius(sigma, height, width, "filters_f64: sigma")?;
    validate_f64_radius(sigma_space, height, width, "filters_f64: sigma_space")?;
    if !sigma_color.is_finite()
        || (op == "bilateral" && sigma_color <= 0.0)
        || (op == "unsharp" && sigma_color < 0.0)
    {
        return Err(PyValueError::new_err(
            "filters_f64: sigma_color must be finite and valid for the selected operator",
        ));
    }
    if values.iter().any(|value| !value.is_finite()) {
        return Err(PyValueError::new_err(
            "filters_f64: input contains NaN or infinity",
        ));
    }
    let values = py
        .detach(|| {
            filters::apply(
                &values,
                height,
                width,
                &op,
                size,
                border,
                shape,
                sigma,
                sigma_color,
                sigma_space,
            )
        })
        .map_err(PyValueError::new_err)?;
    if values.iter().any(|value| !value.is_finite()) {
        return Err(PyValueError::new_err(
            "filters_f64: kernel output contains NaN or infinity",
        ));
    }
    output_array(py, height, width, values)
}

fn matrix_values(matrix: &PyReadonlyArray2<'_, f64>, name: &str) -> PyResult<[f64; 6]> {
    if matrix.shape() != [2, 3] {
        return Err(PyValueError::new_err(format!(
            "{name}: matrix must have shape (2, 3)"
        )));
    }
    let values: Vec<f64> = matrix.as_array().iter().copied().collect();
    if values.iter().any(|value| !value.is_finite()) {
        return Err(PyValueError::new_err(format!(
            "{name}: matrix must contain only finite values"
        )));
    }
    Ok(values.try_into().expect("shape checked above"))
}

/// uint8 Gaussian / uint8 ガウシアン。Fixed-point separable taps and reflect border.
#[pyfunction]
fn gaussian_u8<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, u8>,
    sigma: f64,
) -> PyResult<Bound<'py, PyArray2<u8>>> {
    let (height, width, values) = copy_input(&input, "gaussian_u8")?;
    let sigma = validate_sigma_for_image(sigma, height, width, "gaussian_u8")?;
    let output = py.detach(|| kernels::gaussian_u8(&values, height, width, sigma));
    output_array(py, height, width, output)
}

/// float32 Gaussian / float32 ガウシアン。Separable float32 taps and reflect border.
#[pyfunction]
fn gaussian_f32<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, f32>,
    sigma: f64,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let (height, width, values) = copy_f32_input(&input, "gaussian_f32")?;
    let sigma = validate_sigma_for_image(sigma, height, width, "gaussian_f32")?;
    let output = py.detach(|| kernels::gaussian_f32(&values, height, width, sigma));
    output_f32_array(py, height, width, output, "gaussian_f32")
}

/// uint8 median / uint8 メディアン。3x3 network, larger windows histogram.
#[pyfunction]
fn median_u8<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, u8>,
    size: usize,
) -> PyResult<Bound<'py, PyArray2<u8>>> {
    let size = validate_size(size, "median_u8")?;
    let (height, width, values) = copy_input(&input, "median_u8")?;
    let output = py.detach(|| kernels::median_u8(&values, height, width, size));
    output_array(py, height, width, output)
}

/// float32 median / float32 メディアン。The window is a positive odd integer.
#[pyfunction]
fn median_f32<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, f32>,
    size: usize,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let size = validate_size(size, "median_f32")?;
    let (height, width, values) = copy_f32_input(&input, "median_f32")?;
    let output = py.detach(|| kernels::median_f32(&values, height, width, size));
    output_f32_array(py, height, width, output, "median_f32")
}

/// uint8 bilateral / uint8 バイラテラル。Uses spatial and 256-entry range LUTs.
#[pyfunction]
fn bilateral_u8<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, u8>,
    d: usize,
    sigma_color: f64,
    sigma_space: f64,
) -> PyResult<Bound<'py, PyArray2<u8>>> {
    let (d, color, space) = validate_bilateral(d, sigma_color, sigma_space, "bilateral_u8")?;
    let (height, width, values) = copy_input(&input, "bilateral_u8")?;
    let output = py.detach(|| kernels::bilateral_u8(&values, height, width, d, color, space));
    output_array(py, height, width, output)
}

/// float32 bilateral / float32 バイラテラル。Uses a spatial LUT and continuous range term.
#[pyfunction]
fn bilateral_f32<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, f32>,
    d: usize,
    sigma_color: f64,
    sigma_space: f64,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let (d, color, space) = validate_bilateral(d, sigma_color, sigma_space, "bilateral_f32")?;
    let (height, width, values) = copy_f32_input(&input, "bilateral_f32")?;
    let output = py.detach(|| kernels::bilateral_f32(&values, height, width, d, color, space));
    output_f32_array(py, height, width, output, "bilateral_f32")
}

/// uint8 rectangular erosion / uint8 矩形収縮。van Herk/Gil-Werman, reflect border.
#[pyfunction]
fn erode_u8<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, u8>,
    size: usize,
) -> PyResult<Bound<'py, PyArray2<u8>>> {
    let size = validate_size(size, "erode_u8")?;
    let (height, width, values) = copy_input(&input, "erode_u8")?;
    let output = py.detach(|| kernels::erode_u8(&values, height, width, size));
    output_array(py, height, width, output)
}

/// uint8 rectangular dilation / uint8 矩形膨張。van Herk/Gil-Werman, reflect border.
#[pyfunction]
fn dilate_u8<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, u8>,
    size: usize,
) -> PyResult<Bound<'py, PyArray2<u8>>> {
    let size = validate_size(size, "dilate_u8")?;
    let (height, width, values) = copy_input(&input, "dilate_u8")?;
    let output = py.detach(|| kernels::dilate_u8(&values, height, width, size));
    output_array(py, height, width, output)
}

/// float32 rectangular erosion / float32 矩形収縮。Finite input, odd window.
#[pyfunction]
fn erode_f32<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, f32>,
    size: usize,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let size = validate_size(size, "erode_f32")?;
    let (height, width, values) = copy_f32_input(&input, "erode_f32")?;
    let output = py.detach(|| kernels::erode_f32(&values, height, width, size));
    output_f32_array(py, height, width, output, "erode_f32")
}

/// float32 rectangular dilation / float32 矩形膨張。Finite input, odd window.
#[pyfunction]
fn dilate_f32<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, f32>,
    size: usize,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let size = validate_size(size, "dilate_f32")?;
    let (height, width, values) = copy_f32_input(&input, "dilate_f32")?;
    let output = py.detach(|| kernels::dilate_f32(&values, height, width, size));
    output_f32_array(py, height, width, output, "dilate_f32")
}

/// Strict cubic affine warp / 厳密 3 次 affine warp。Finite 2x3 matrix, reflect border.
#[pyfunction]
fn warp_affine_u8<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, u8>,
    matrix: PyReadonlyArray2<'py, f64>,
) -> PyResult<Bound<'py, PyArray2<u8>>> {
    let matrix = matrix_values(&matrix, "warp_affine_u8")?;
    let (height, width, values) = copy_input(&input, "warp_affine_u8")?;
    let output = py.detach(|| kernels::warp_affine_u8(&values, height, width, matrix));
    output_array(py, height, width, output)
}

/// Strict cubic affine warp / 厳密 3 次 affine warp for float32.
#[pyfunction]
fn warp_affine_f32<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, f32>,
    matrix: PyReadonlyArray2<'py, f64>,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let matrix = matrix_values(&matrix, "warp_affine_f32")?;
    let (height, width, values) = copy_f32_input(&input, "warp_affine_f32")?;
    let output = py.detach(|| kernels::warp_affine_f32(&values, height, width, matrix));
    output_f32_array(py, height, width, output, "warp_affine_f32")
}

/// Fast bilinear affine warp / 高速双線形 affine warp for uint8.
#[pyfunction]
fn warp_affine_u8_fast<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, u8>,
    matrix: PyReadonlyArray2<'py, f64>,
) -> PyResult<Bound<'py, PyArray2<u8>>> {
    let matrix = matrix_values(&matrix, "warp_affine_u8_fast")?;
    let (height, width, values) = copy_input(&input, "warp_affine_u8_fast")?;
    let output = py.detach(|| kernels::warp_affine_u8_fast(&values, height, width, matrix));
    output_array(py, height, width, output)
}

/// Fast bilinear affine warp / 高速双線形 affine warp for float32.
#[pyfunction]
fn warp_affine_f32_fast<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, f32>,
    matrix: PyReadonlyArray2<'py, f64>,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let matrix = matrix_values(&matrix, "warp_affine_f32_fast")?;
    let (height, width, values) = copy_f32_input(&input, "warp_affine_f32_fast")?;
    let output = py.detach(|| kernels::warp_affine_f32_fast(&values, height, width, matrix));
    output_f32_array(py, height, width, output, "warp_affine_f32_fast")
}

/// Normalized Sobel magnitude / 正規化 Sobel 勾配強度 for uint8.
#[pyfunction]
fn sobel_mag_u8<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, u8>,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let (height, width, values) = copy_input(&input, "sobel_mag_u8")?;
    let output = py.detach(|| kernels::sobel_mag_u8(&values, height, width));
    output_f32_array(py, height, width, output, "sobel_mag_u8")
}

/// Normalized Sobel magnitude / 正規化 Sobel 勾配強度 for float32.
#[pyfunction]
fn sobel_mag_f32<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, f32>,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let (height, width, values) = copy_f32_input(&input, "sobel_mag_f32")?;
    let output = py.detach(|| kernels::sobel_mag_f32(&values, height, width));
    output_f32_array(py, height, width, output, "sobel_mag_f32")
}

/// Native SIFT feature extraction / Rust-native SIFT 特徴抽出。
///
/// The result is a dict of NumPy arrays so the Python adapter can preserve the
/// established ``featmatch`` table contract.  This is intentionally exposed
/// as a raw, explicit entry point; the Python layer decides whether its parity
/// gate permits making it the default route.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn features_sift_raw<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, f64>,
    n_octaves: Option<usize>,
    n_scales: usize,
    sigma: f64,
    contrast_threshold: f64,
    edge_threshold: f64,
    max_features: usize,
    double_image: bool,
) -> PyResult<Bound<'py, PyDict>> {
    let (height, width, values) = copy_f64_input(&input, "features_sift_raw")?;
    validate_f64_radius(sigma, height, width, "features_sift: sigma")?;
    if n_scales == 0
        || !sigma.is_finite()
        || sigma <= 1.0
        || !contrast_threshold.is_finite()
        || contrast_threshold <= 0.0
        || !edge_threshold.is_finite()
        || edge_threshold <= 0.0
        || max_features == 0
    {
        return Err(PyValueError::new_err(
            "features_sift: invalid positive parameter",
        ));
    }
    let result = py.detach(|| {
        features::sift(
            &values,
            height,
            width,
            n_octaves,
            n_scales,
            sigma,
            contrast_threshold,
            edge_threshold,
            max_features,
            double_image,
        )
    });
    ensure_finite_f32(&result.descriptors, "features_sift")?;
    let out = PyDict::new(py);
    out.set_item("xy", array2_f64(py, result.xy, 2)?)?;
    out.set_item("scale", numpy::PyArray1::from_vec(py, result.scale))?;
    out.set_item("angle", numpy::PyArray1::from_vec(py, result.angle))?;
    out.set_item("response", numpy::PyArray1::from_vec(py, result.response))?;
    out.set_item("octave", numpy::PyArray1::from_vec(py, result.octave))?;
    out.set_item("descriptors", array2_f32(py, result.descriptors, 128)?)?;
    Ok(out)
}

/// Native ORB feature extraction / Rust-native ORB 特徴抽出。
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn features_orb_raw<'py>(
    py: Python<'py>,
    input: PyReadonlyArray2<'py, f64>,
    pattern: PyReadonlyArray2<'py, f64>,
    n_features: usize,
    n_levels: usize,
    scale_factor: f64,
    fast_threshold: f64,
    harris_k: f64,
) -> PyResult<Bound<'py, PyDict>> {
    let (height, width, values) = copy_f64_input(&input, "features_orb_raw")?;
    if pattern.shape() != [256, 4] {
        return Err(PyValueError::new_err(
            "features_orb: pattern must have shape (256, 4)",
        ));
    }
    let pattern_values: Vec<f64> = pattern.as_array().iter().copied().collect();
    if pattern_values
        .iter()
        .any(|value| !value.is_finite() || value.round().abs() > 13.0)
    {
        return Err(PyValueError::new_err(
            "features_orb: pattern coordinates must be finite and round into [-13, 13]",
        ));
    }
    let pairs = features::parse_orb_pairs(&pattern_values)
        .ok_or_else(|| PyValueError::new_err("features_orb: invalid pattern"))?;
    if n_features == 0
        || n_levels == 0
        || !scale_factor.is_finite()
        || scale_factor <= 1.0
        || !fast_threshold.is_finite()
        || fast_threshold < 0.0
        || !harris_k.is_finite()
        || harris_k <= 0.0
    {
        return Err(PyValueError::new_err("features_orb: invalid parameter"));
    }
    let result = py.detach(|| {
        features::orb(
            &values,
            height,
            width,
            &pairs,
            n_features,
            n_levels,
            scale_factor,
            fast_threshold,
            harris_k,
        )
    });
    let out = PyDict::new(py);
    out.set_item("xy", array2_f64(py, result.xy, 2)?)?;
    out.set_item("scale", numpy::PyArray1::from_vec(py, result.scale))?;
    out.set_item("angle", numpy::PyArray1::from_vec(py, result.angle))?;
    out.set_item("response", numpy::PyArray1::from_vec(py, result.response))?;
    out.set_item("octave", numpy::PyArray1::from_vec(py, result.octave))?;
    out.set_item("descriptors", array2_u8(py, result.descriptors, 32)?)?;
    Ok(out)
}

/// Native exact-contract descriptor matching / Rust-native 記述子照合。
#[pyfunction]
fn match_l2<'py>(
    py: Python<'py>,
    a: PyReadonlyArray2<'py, f32>,
    b: PyReadonlyArray2<'py, f32>,
    ratio: f64,
    mutual: bool,
    max_distance: Option<f64>,
) -> PyResult<Bound<'py, PyDict>> {
    if a.ndim() != 2 || b.ndim() != 2 || a.shape()[1] != b.shape()[1] {
        return Err(PyValueError::new_err(
            "match_l2: descriptor dimensions differ",
        ));
    }
    let av: Vec<f32> = a.as_array().iter().copied().collect();
    let bv: Vec<f32> = b.as_array().iter().copied().collect();
    if av.iter().any(|value| !value.is_finite()) || bv.iter().any(|value| !value.is_finite()) {
        return Err(PyValueError::new_err(
            "match_l2: descriptors must contain only finite values",
        ));
    }
    let na = a.shape()[0];
    let nb = b.shape()[0];
    let dim = a.shape()[1];
    let result =
        py.detach(|| features::match_l2(&av, &bv, na, nb, dim, ratio, mutual, max_distance))?;
    match_result_dict(py, result, "l2")
}

#[pyfunction]
fn match_l2_f64<'py>(
    py: Python<'py>,
    a: PyReadonlyArray2<'py, f64>,
    b: PyReadonlyArray2<'py, f64>,
    ratio: f64,
    mutual: bool,
    max_distance: Option<f64>,
) -> PyResult<Bound<'py, PyDict>> {
    if a.ndim() != 2 || b.ndim() != 2 || a.shape()[1] != b.shape()[1] {
        return Err(PyValueError::new_err(
            "match_l2_f64: descriptor dimensions differ",
        ));
    }
    let av: Vec<f64> = a.as_array().iter().copied().collect();
    let bv: Vec<f64> = b.as_array().iter().copied().collect();
    if av.iter().any(|value| !value.is_finite()) || bv.iter().any(|value| !value.is_finite()) {
        return Err(PyValueError::new_err(
            "match_l2_f64: descriptors must contain only finite values",
        ));
    }
    let na = a.shape()[0];
    let nb = b.shape()[0];
    let dim = a.shape()[1];
    let result =
        py.detach(|| features::match_l2_f64(&av, &bv, na, nb, dim, ratio, mutual, max_distance))?;
    match_result_dict(py, result, "l2")
}

/// Native Hamming descriptor matching / Rust-native ハミング照合。
#[pyfunction]
fn match_hamming<'py>(
    py: Python<'py>,
    a: PyReadonlyArray2<'py, u8>,
    b: PyReadonlyArray2<'py, u8>,
    ratio: f64,
    mutual: bool,
    max_distance: Option<f64>,
) -> PyResult<Bound<'py, PyDict>> {
    if a.ndim() != 2 || b.ndim() != 2 || a.shape()[1] != b.shape()[1] {
        return Err(PyValueError::new_err(
            "match_hamming: descriptor dimensions differ",
        ));
    }
    let av: Vec<u8> = a.as_array().iter().copied().collect();
    let bv: Vec<u8> = b.as_array().iter().copied().collect();
    let na = a.shape()[0];
    let nb = b.shape()[0];
    let dim = a.shape()[1];
    let result =
        py.detach(|| features::match_hamming(&av, &bv, na, nb, dim, ratio, mutual, max_distance))?;
    match_result_dict(py, result, "hamming")
}

fn array2_f64<'py>(
    py: Python<'py>,
    values: Vec<f64>,
    cols: usize,
) -> PyResult<Bound<'py, numpy::PyArray2<f64>>> {
    if values.is_empty() {
        return Ok(numpy::PyArray2::zeros(py, [0, cols], false));
    }
    let rows: Vec<Vec<f64>> = values.chunks(cols).map(|row| row.to_vec()).collect();
    numpy::PyArray2::from_vec2(py, &rows).map_err(|error| PyValueError::new_err(error.to_string()))
}

fn array2_f32<'py>(
    py: Python<'py>,
    values: Vec<f32>,
    cols: usize,
) -> PyResult<Bound<'py, numpy::PyArray2<f32>>> {
    if values.is_empty() {
        return Ok(numpy::PyArray2::zeros(py, [0, cols], false));
    }
    let rows: Vec<Vec<f32>> = values.chunks(cols).map(|row| row.to_vec()).collect();
    numpy::PyArray2::from_vec2(py, &rows).map_err(|error| PyValueError::new_err(error.to_string()))
}

fn array2_u8<'py>(
    py: Python<'py>,
    values: Vec<u8>,
    cols: usize,
) -> PyResult<Bound<'py, numpy::PyArray2<u8>>> {
    if values.is_empty() {
        return Ok(numpy::PyArray2::zeros(py, [0, cols], false));
    }
    let rows: Vec<Vec<u8>> = values.chunks(cols).map(|row| row.to_vec()).collect();
    numpy::PyArray2::from_vec2(py, &rows).map_err(|error| PyValueError::new_err(error.to_string()))
}

fn match_result_dict<'py>(
    py: Python<'py>,
    result: features::MatchResult,
    metric: &str,
) -> PyResult<Bound<'py, PyDict>> {
    let out = PyDict::new(py);
    out.set_item("idx", array2_i64(py, result.idx, 2)?)?;
    out.set_item("distance", numpy::PyArray1::from_vec(py, result.distance))?;
    out.set_item(
        "ratio_value",
        numpy::PyArray1::from_vec(py, result.ratio_value),
    )?;
    out.set_item("metric", metric)?;
    Ok(out)
}

fn array2_i64<'py>(
    py: Python<'py>,
    values: Vec<i64>,
    cols: usize,
) -> PyResult<Bound<'py, numpy::PyArray2<i64>>> {
    if values.is_empty() {
        return Ok(numpy::PyArray2::zeros(py, [0, cols], false));
    }
    let rows: Vec<Vec<i64>> = values.chunks(cols).map(|row| row.to_vec()).collect();
    numpy::PyArray2::from_vec2(py, &rows).map_err(|error| PyValueError::new_err(error.to_string()))
}

#[pymodule]
fn fullseye_native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    m.add("CONTRACT_VERSION", "1")?;
    functions::register(m)?;
    rank_window::register(m)?;
    m.add_function(wrap_pyfunction!(filters_f64, m)?)?;
    m.add_function(wrap_pyfunction!(gaussian_u8, m)?)?;
    m.add_function(wrap_pyfunction!(gaussian_f32, m)?)?;
    m.add_function(wrap_pyfunction!(median_u8, m)?)?;
    m.add_function(wrap_pyfunction!(median_f32, m)?)?;
    m.add_function(wrap_pyfunction!(bilateral_u8, m)?)?;
    m.add_function(wrap_pyfunction!(bilateral_f32, m)?)?;
    m.add_function(wrap_pyfunction!(erode_u8, m)?)?;
    m.add_function(wrap_pyfunction!(dilate_u8, m)?)?;
    m.add_function(wrap_pyfunction!(erode_f32, m)?)?;
    m.add_function(wrap_pyfunction!(dilate_f32, m)?)?;
    m.add_function(wrap_pyfunction!(warp_affine_u8, m)?)?;
    m.add_function(wrap_pyfunction!(warp_affine_f32, m)?)?;
    m.add_function(wrap_pyfunction!(warp_affine_u8_fast, m)?)?;
    m.add_function(wrap_pyfunction!(warp_affine_f32_fast, m)?)?;
    m.add_function(wrap_pyfunction!(sobel_mag_u8, m)?)?;
    m.add_function(wrap_pyfunction!(sobel_mag_f32, m)?)?;
    m.add_function(wrap_pyfunction!(features_sift_raw, m)?)?;
    m.add_function(wrap_pyfunction!(features_orb_raw, m)?)?;
    m.add_function(wrap_pyfunction!(feature_gaussian_f64, m)?)?;
    m.add_function(wrap_pyfunction!(feature_orientation_f64, m)?)?;
    m.add_function(wrap_pyfunction!(feature_sift_descriptor_f64, m)?)?;
    m.add_function(wrap_pyfunction!(match_l2, m)?)?;
    m.add_function(wrap_pyfunction!(match_l2_f64, m)?)?;
    m.add_function(wrap_pyfunction!(match_hamming, m)?)?;
    Ok(())
}
