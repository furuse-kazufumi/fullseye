//! Python entry points of `fullseye_kernels`.
//!
//! Outputs are written straight into the arrays of the caller, so a call copies
//! nothing. An array that is not contiguous or has another type is refused before
//! anything is written, and the Python side runs its own loop.

use std::panic::{catch_unwind, AssertUnwindSafe};

use fullseye_kernels::{
    camera, cloud, edges, flight, lists, pictures, raster, regions, shown, Error,
};
use numpy::ndarray::Dimension;
use numpy::{
    Element, PyArray1, PyArray2, PyArrayMethods, PyReadonlyArray, PyReadonlyArray1,
    PyReadonlyArray2, PyReadwriteArray, PyReadwriteArray1, PyReadwriteArray2, PyReadwriteArray3,
    PyUntypedArrayMethods,
};
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::PyTuple;

/// Runs a kernel without the interpreter lock. Ctrl+C ends it with KeyboardInterrupt,
/// a panic becomes a RuntimeError.
fn run(
    py: Python<'_>,
    kernel: impl FnOnce(&mut dyn FnMut() -> bool) -> Result<(), Error> + Send,
) -> PyResult<()> {
    let mut signal = None;
    let result = py.detach(|| {
        let mut go_on = || {
            signal = Python::attach(|py| py.check_signals()).err();
            signal.is_none()
        };
        catch_unwind(AssertUnwindSafe(|| kernel(&mut go_on)))
    });
    match (result, signal) {
        (_, Some(error)) => Err(error),
        (Ok(Ok(())), None) => Ok(()),
        (Ok(Err(error)), None) => Err(PyValueError::new_err(error.to_string())),
        (Err(payload), None) => {
            std::mem::forget(payload);
            Err(PyRuntimeError::new_err("panic in a native kernel"))
        }
    }
}

/// `render3d._raster_all`: draws into `zbuf`, `silhouette`, `normals` (and `face`, `bary`).
#[pyfunction]
#[pyo3(signature = (faces, u, v, depth, face_normals, zbuf, silhouette, normals, face=None, bary=None))]
#[allow(clippy::too_many_arguments)]
fn raster_mesh(
    py: Python<'_>,
    faces: PyReadonlyArray2<'_, i64>,
    u: PyReadonlyArray1<'_, f64>,
    v: PyReadonlyArray1<'_, f64>,
    depth: PyReadonlyArray1<'_, f64>,
    face_normals: PyReadonlyArray2<'_, f64>,
    mut zbuf: PyReadwriteArray2<'_, f64>,
    mut silhouette: PyReadwriteArray2<'_, f64>,
    mut normals: PyReadwriteArray3<'_, f64>,
    mut face: Option<PyReadwriteArray2<'_, i64>>,
    mut bary: Option<PyReadwriteArray3<'_, f64>>,
) -> PyResult<()> {
    let (height, width) = (zbuf.shape()[0], zbuf.shape()[1]);
    let mesh = raster::Mesh {
        faces: faces.rows()?,
        u: u.rows()?,
        v: v.rows()?,
        depth: depth.rows()?,
        normals: face_normals.rows()?,
    };
    let attributes = match (face.as_mut(), bary.as_mut()) {
        (Some(f), Some(b)) => Some((f.rows_mut()?, b.rows_mut()?)),
        (None, None) => None,
        _ => return Err(PyValueError::new_err("face and bary go together")),
    };
    let mut target = raster::Target {
        width,
        height,
        depth: zbuf.rows_mut()?,
        silhouette: silhouette.rows_mut()?,
        normals: normals.rows_mut()?,
        attributes,
    };
    run(py, move |go_on| {
        raster::rasterise(&mesh, &mut target, go_on)
    })
}

/// The loops of `ballistics.flight_ode` and `thrust_ode`: `state` holds position, velocity and spin and
/// is moved by `steps` steps; `path` takes the states on the way, `ball` is
/// (radius, mass, area, rho, g, drag, lift, lift_scale, spin_keep, thrust).
#[pyfunction]
#[allow(clippy::type_complexity)]
fn ball_flight(
    py: Python<'_>,
    ball: (
        f64,
        f64,
        f64,
        f64,
        f64,
        Option<f64>,
        Option<f64>,
        Option<f64>,
        Option<f64>,
        Option<[f64; 3]>,
    ),
    state: [f64; 9],
    h: f64,
    steps: usize,
    path: Option<(
        PyReadwriteArray2<'_, f64>,
        PyReadwriteArray2<'_, f64>,
        Option<PyReadwriteArray2<'_, f64>>,
    )>,
) -> PyResult<[f64; 9]> {
    let (radius, mass, area, rho, g, drag, lift, lift_scale, spin_keep, thrust) = ball;
    let ball = flight::Ball {
        radius,
        mass,
        area,
        rho,
        g,
        drag,
        lift,
        lift_scale,
        spin_keep,
        thrust,
    };
    let mut state = state;
    let mut path = path;
    let views = match path.as_mut() {
        None => None,
        Some((p, v, w)) => {
            let w = w.as_mut().map(|w| w.rows_mut()).transpose()?;
            Some(flight::Path {
                p: p.rows_mut()?,
                v: v.rows_mut()?,
                w,
            })
        }
    };
    let end = &mut state;
    run(py, move |go_on| {
        flight::fly(&ball, end, h, steps, views, go_on)
    })?;
    Ok(state)
}

/// `calib_lm._proj`: pixels of (n, 3) points; `jacobians` = arrays (n, 2, 4 or 5), (n, 2, 5), (n, 2, 3).
#[pyfunction]
#[allow(clippy::type_complexity)]
fn project_points(
    py: Python<'_>,
    intrinsics: [f64; 5],
    distortion: [f64; 5],
    points: PyReadonlyArray2<'_, f64>,
    uv: PyReadwriteArray2<'_, f64>,
    jacobians: Option<(
        PyReadwriteArray3<'_, f64>,
        PyReadwriteArray3<'_, f64>,
        PyReadwriteArray3<'_, f64>,
    )>,
) -> PyResult<()> {
    let camera = camera::Camera {
        intrinsics,
        distortion,
    };
    let (mut uv, mut jacobians) = (uv, jacobians);
    let views = match jacobians.as_mut() {
        None => None,
        Some((i, d, p)) => Some(camera::Jacobians {
            intrinsic_count: i.shape()[2],
            intrinsics: i.rows_mut()?,
            distortion: d.rows_mut()?,
            point: p.rows_mut()?,
        }),
    };
    let (points, uv) = (points.rows()?, uv.rows_mut()?);
    run(py, move |_| camera::project(&camera, points, uv, views))
}

/// `calib_lm._undistort_norm` for flat arrays.
#[pyfunction]
fn undistort_points(
    py: Python<'_>,
    distortion: [f64; 5],
    iterations: usize,
    xd: PyReadonlyArray1<'_, f64>,
    yd: PyReadonlyArray1<'_, f64>,
    x: PyReadwriteArray1<'_, f64>,
    y: PyReadwriteArray1<'_, f64>,
) -> PyResult<()> {
    let (mut x, mut y) = (x, y);
    let (from, to) = ((xd.rows()?, yd.rows()?), (x.rows_mut()?, y.rows_mut()?));
    run(py, move |go_on| {
        camera::undistort(&distortion, iterations, from, to, go_on)
    })
}

/// `calib_lm._Problem.residual_jac`: a camera is (intrinsics, distortion), a pose (rotation, translation).
#[pyfunction]
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
fn calibration_residuals(
    py: Python<'_>,
    board: PyReadonlyArray2<'_, f64>,
    seen: PyReadonlyArray1<'_, f64>,
    cameras: Vec<([f64; 5], [f64; 5])>,
    poses: Vec<([f64; 9], [f64; 3])>,
    relative: Option<([f64; 9], [f64; 3])>,
    free: Vec<usize>,
    fixed_cameras: bool,
    residuals: PyReadwriteArray1<'_, f64>,
    jacobian: Option<PyReadwriteArray2<'_, f64>>,
) -> PyResult<()> {
    let cameras: Vec<_> = cameras
        .into_iter()
        .map(|(intrinsics, distortion)| camera::Camera {
            intrinsics,
            distortion,
        })
        .collect();
    let poses: Vec<_> = poses
        .into_iter()
        .map(|(r, t)| camera::Pose { r, t })
        .collect();
    let (mut residuals, mut jacobian) = (residuals, jacobian);
    let problem = camera::Calibration {
        board: board.rows()?,
        seen: seen.rows()?,
        cameras: &cameras,
        poses: &poses,
        relative: relative.map(|(r, t)| camera::Pose { r, t }),
        free: &free,
        fixed_cameras,
    };
    if jacobian
        .as_ref()
        .is_some_and(|j| j.shape()[1] != problem.parameters())
    {
        return Err(PyValueError::new_err(
            "the Jacobian has another number of columns",
        ));
    }
    let r = residuals.rows_mut()?;
    let j = jacobian.as_mut().map(|j| j.rows_mut()).transpose()?;
    run(py, move |go_on| problem.residuals(r, j, go_on))
}

/// The values of an array, row after row. `as_slice` of numpy also gives those of an array that lies column after column,
/// in that order; here such an array is refused.
trait Rows<T> {
    fn rows(&self) -> PyResult<&[T]>;
}

trait RowsMut<T> {
    fn rows_mut(&mut self) -> PyResult<&mut [T]>;
}

fn row_after_row(yes: bool) -> PyResult<()> {
    if yes {
        Ok(())
    } else {
        Err(PyValueError::new_err(
            "the array does not lie row after row",
        ))
    }
}

impl<T: Element, D: Dimension> Rows<T> for PyReadonlyArray<'_, T, D> {
    fn rows(&self) -> PyResult<&[T]> {
        row_after_row(self.is_c_contiguous())?;
        Ok(self.as_slice()?)
    }
}

impl<T: Element, D: Dimension> RowsMut<T> for PyReadwriteArray<'_, T, D> {
    fn rows_mut(&mut self) -> PyResult<&mut [T]> {
        row_after_row(self.is_c_contiguous())?;
        Ok(self.as_slice_mut()?)
    }
}

type Table<'py> = (Bound<'py, PyArray2<i64>>, Bound<'py, PyArray2<f64>>);

/// One row per region: (number, first row, first column, end row, end column, area, holes, parts, hull pixels) and
/// (row, column, moments of columns, rows, mixed, perimeter, major, minor, angle, eccentricity).
fn table<'py>(py: Python<'py>, shapes: &[regions::Shape]) -> PyResult<Table<'py>> {
    let whole: Vec<i64> = shapes.iter().flat_map(regions::Shape::integers).collect();
    let real: Vec<f64> = shapes.iter().flat_map(regions::Shape::reals).collect();
    let n = shapes.len();
    Ok((
        PyArray1::from_vec(py, whole).reshape([n, regions::INTEGERS])?,
        PyArray1::from_vec(py, real).reshape([n, regions::REALS])?,
    ))
}

/// Shapes of the regions of a label image; `wanted[label]` chooses labels.
#[pyfunction]
fn label_shapes<'py>(
    py: Python<'py>,
    labels: PyReadonlyArray2<'py, i32>,
    highest: usize,
    wanted: Option<PyReadonlyArray1<'py, bool>>,
) -> PyResult<Table<'py>> {
    let (height, width) = (labels.shape()[0], labels.shape()[1]);
    let pixels = labels.rows()?;
    let wanted = wanted.as_ref().map(|w| w.rows()).transpose()?;
    let mut shapes = Vec::new();
    let out = &mut shapes;
    run(py, move |go_on| {
        *out = regions::measure_labels(pixels, height, width, highest, wanted, go_on)?;
        Ok(())
    })?;
    table(py, &shapes)
}

/// Shapes of regions that are given as runs, sorted by region, row and start; `lines` = (row, start, end), all int32 or
/// all int64. The arrays are read where they are.
#[pyfunction]
fn run_shapes<'py>(
    py: Python<'py>,
    region: PyReadonlyArray1<'py, i64>,
    lines: Lines<'py>,
    size: (usize, usize),
) -> PyResult<Table<'py>> {
    match &lines {
        Lines::Small(row, start, end) => shapes_of(py, &region, (row, start, end), size),
        Lines::Large(row, start, end) => shapes_of(py, &region, (row, start, end), size),
    }
}

type Line<'py, T> = PyReadonlyArray1<'py, T>;

#[derive(FromPyObject)]
enum Lines<'py> {
    Small(Line<'py, i32>, Line<'py, i32>, Line<'py, i32>),
    Large(Line<'py, i64>, Line<'py, i64>, Line<'py, i64>),
}

fn shapes_of<'py, T: numpy::Element + Copy + Into<i64> + Sync>(
    py: Python<'py>,
    region: &Line<'py, i64>,
    (row, start, end): (&Line<'py, T>, &Line<'py, T>, &Line<'py, T>),
    size: (usize, usize),
) -> PyResult<Table<'py>> {
    let runs = regions::Runs {
        region: region.rows()?,
        row: row.rows()?,
        start: start.rows()?,
        end: end.rows()?,
    };
    let mut shapes = Vec::new();
    let out = &mut shapes;
    run(py, move |go_on| {
        *out = regions::measure_runs(&runs, size.0, size.1, go_on)?;
        Ok(())
    })?;
    table(py, &shapes)
}

/// `metrology.apply_metrology_model`: the strongest edge on each line (row, column, direction) of `lines`.
#[pyfunction]
fn line_edges(
    py: Python<'_>,
    image: PyReadonlyArray2<'_, f64>,
    lines: PyReadonlyArray2<'_, f64>,
    half: usize,
    weights: PyReadonlyArray1<'_, f64>,
    out: PyReadwriteArray2<'_, f64>,
) -> PyResult<()> {
    let mut out = out;
    let size = (image.shape()[0], image.shape()[1]);
    let search = edges::Search {
        half,
        weights: weights.rows()?,
    };
    let (image, lines, out) = (image.rows()?, lines.rows()?, out.rows_mut()?);
    run(py, move |go_on| {
        edges::find(image, size, lines, &search, out, go_on)
    })
}

/// Metrology's interior fast path with the fitted-position half-width.
#[pyfunction]
fn line_edges_window(
    py: Python<'_>,
    image: PyReadonlyArray2<'_, f64>,
    lines: PyReadonlyArray2<'_, f64>,
    half: f64,
    weights: PyReadonlyArray1<'_, f64>,
    out: PyReadwriteArray2<'_, f64>,
) -> PyResult<()> {
    let mut out = out;
    let size = (image.shape()[0], image.shape()[1]);
    let search = edges::Search {
        half: half.ceil() as usize,
        weights: weights.rows()?,
    };
    let (image, lines, out) = (image.rows()?, lines.rows()?, out.rows_mut()?);
    run(py, move |go_on| edges::find_in_window(image, size, lines, &search, out, go_on, half))
}

macro_rules! by_type {
    ($array:expr, $error:expr, [$($kind:ty),*], $values:ident => $work:expr) => {
        $(if let Ok(array) = $array.cast::<PyArray1<$kind>>() {
            let array = array.readonly();
            let $values = array.rows()?;
            return $work;
        })*
        return Err(PyValueError::new_err($error))
    };
}

/// The values `low..high` as bytes 0..255; `values` is flat.
#[pyfunction]
fn stretch_bytes(
    py: Python<'_>,
    values: &Bound<'_, PyAny>,
    low: f64,
    high: f64,
    out: PyReadwriteArray1<'_, u8>,
) -> PyResult<()> {
    let mut out = out;
    let out = out.rows_mut()?;
    by_type!(values, "this type of pixel has no kernel", [u8, f32, f64, u16, i16, i32, i64, i8, u32], values => {
        run(py, move |_| shown::stretch(values, low, high, out))
    });
}

/// The mean of the points of every occupied cell; `points` and `out` are flat. The number of cells comes back.
#[pyfunction]
fn thin_points(
    py: Python<'_>,
    points: PyReadonlyArray1<'_, f64>,
    origin: [f64; 3],
    side: f64,
    out: PyReadwriteArray1<'_, f64>,
) -> PyResult<usize> {
    let mut out = out;
    let (points, out) = (points.rows()?, out.rows_mut()?);
    let mut count = 0;
    let write = &mut count;
    run(py, move |_| {
        *write = cloud::thin(points, origin, side, out)?;
        Ok(())
    })?;
    Ok(count)
}

/// The kernel `name` of `PICTURES`; `values` and `out` are flat, one picture after the other.
#[pyfunction]
fn picture(
    py: Python<'_>,
    name: &str,
    values: PyReadonlyArray1<'_, f64>,
    shape: (usize, usize),
    settings: Vec<f64>,
    out: PyReadwriteArray1<'_, f64>,
) -> PyResult<()> {
    let mut out = out;
    let (values, out) = (values.rows()?, out.rows_mut()?);
    run(py, move |_| {
        pictures::run(name, values, shape, &settings, out)
    })
}

/// The kernel `name` of `LISTS`; the lists and `out` are flat.
#[pyfunction]
#[pyo3(name = "lists")]
fn run_lists(
    py: Python<'_>,
    name: &str,
    values: Vec<PyReadonlyArray1<'_, f64>>,
    settings: Vec<f64>,
    out: PyReadwriteArray1<'_, f64>,
) -> PyResult<()> {
    let mut out = out;
    let values = values
        .iter()
        .map(|v| v.rows())
        .collect::<PyResult<Vec<&[f64]>>>()?;
    let out = out.rows_mut()?;
    run(py, move |_| lists::run(name, &values, &settings, out))
}

/// The colour of each label from a table of (red, green, blue); `labels` is flat.
#[pyfunction]
fn paint_labels(
    py: Python<'_>,
    labels: &Bound<'_, PyAny>,
    table: Vec<[u8; 3]>,
    out: PyReadwriteArray1<'_, u8>,
) -> PyResult<()> {
    let mut out = out;
    let out = out.rows_mut()?;
    by_type!(labels, "this type of label has no kernel", [i32, i64, u8, u16, i16, u32], labels => {
        run(py, move |_| shown::paint_labels(labels, &table, out))
    });
}

/// Adds the kernels and the tuple of their names, `KERNELS`.
pub fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(raster_mesh, m)?)?;
    m.add_function(wrap_pyfunction!(ball_flight, m)?)?;
    m.add_function(wrap_pyfunction!(project_points, m)?)?;
    m.add_function(wrap_pyfunction!(undistort_points, m)?)?;
    m.add_function(wrap_pyfunction!(calibration_residuals, m)?)?;
    m.add_function(wrap_pyfunction!(label_shapes, m)?)?;
    m.add_function(wrap_pyfunction!(run_shapes, m)?)?;
    m.add_function(wrap_pyfunction!(line_edges, m)?)?;
    m.add_function(wrap_pyfunction!(line_edges_window, m)?)?;
    m.add_function(wrap_pyfunction!(stretch_bytes, m)?)?;
    m.add_function(wrap_pyfunction!(paint_labels, m)?)?;
    m.add_function(wrap_pyfunction!(picture, m)?)?;
    m.add_function(wrap_pyfunction!(thin_points, m)?)?;
    m.add_function(wrap_pyfunction!(run_lists, m)?)?;
    m.add("LISTS", lists::names().collect::<Vec<_>>())?;
    m.add("PICTURES", pictures::names().collect::<Vec<_>>())?;
    m.add(
        "KERNELS",
        PyTuple::new(
            m.py(),
            [
                "raster_mesh",
                "ball_flight",
                "project_points",
                "undistort_points",
                "calibration_residuals",
                "label_shapes",
                "run_shapes",
                "line_edges",
                "stretch_bytes",
                "paint_labels",
                "picture",
                "lists",
                "thin_points",
            ],
        )?,
    )
}
