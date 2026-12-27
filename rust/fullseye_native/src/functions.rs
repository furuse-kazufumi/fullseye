//! Python entry points of `fullseye_kernels`.
//!
//! Outputs are written straight into the arrays of the caller, so a call copies
//! nothing. An array that is not contiguous or has another type is refused before
//! anything is written, and the Python side runs its own loop.

use std::panic::{catch_unwind, AssertUnwindSafe};

use fullseye_kernels::{flight, raster, Error};
use numpy::{
    PyReadonlyArray1, PyReadonlyArray2, PyReadwriteArray2, PyReadwriteArray3, PyUntypedArrayMethods,
};
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;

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
        faces: faces.as_slice()?,
        u: u.as_slice()?,
        v: v.as_slice()?,
        depth: depth.as_slice()?,
        normals: face_normals.as_slice()?,
    };
    let attributes = match (face.as_mut(), bary.as_mut()) {
        (Some(f), Some(b)) => Some((f.as_slice_mut()?, b.as_slice_mut()?)),
        (None, None) => None,
        _ => return Err(PyValueError::new_err("face and bary go together")),
    };
    let mut target = raster::Target {
        width,
        height,
        depth: zbuf.as_slice_mut()?,
        silhouette: silhouette.as_slice_mut()?,
        normals: normals.as_slice_mut()?,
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
            let w = w.as_mut().map(|w| w.as_slice_mut()).transpose()?;
            Some(flight::Path {
                p: p.as_slice_mut()?,
                v: v.as_slice_mut()?,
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

/// Adds the kernels and the tuple of their names, `KERNELS`.
pub fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(raster_mesh, m)?)?;
    m.add_function(wrap_pyfunction!(ball_flight, m)?)?;
    m.add("KERNELS", ("raster_mesh", "ball_flight"))
}
