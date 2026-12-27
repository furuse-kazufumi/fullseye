//! C interface of `fullseye_kernels`. No Python is involved.
//!
//! `include/fullseye_kernels.h` is generated from this file by `tools/gen_kernels_header.py`:
//! the constants `FSK_*`, and every `extern "C"` function with its comment.
//!
//! This crate is the only place of the kernels with `unsafe`. It turns pointers and sizes
//! into slices; no panic leaves it.

use std::panic::{catch_unwind, AssertUnwindSafe};

use fullseye_kernels::{raster, Error};

/// The function did its work.
pub const FSK_OK: i32 = 0;
/// A pointer that is needed is null. Nothing was written.
pub const FSK_E_NULL: i32 = -1;
/// A size is negative or too large. Nothing was written.
pub const FSK_E_SIZE: i32 = -2;
/// An index is out of range. Nothing was written.
pub const FSK_E_INDEX: i32 = -3;
/// An error inside the library. The output is unspecified.
pub const FSK_E_PANIC: i32 = -8;

fn finish(work: impl FnOnce() -> Result<(), i32>) -> i32 {
    match catch_unwind(AssertUnwindSafe(work)) {
        Ok(Ok(())) => FSK_OK,
        Ok(Err(code)) => code,
        Err(payload) => {
            std::mem::forget(payload); // dropping it could panic again
            FSK_E_PANIC
        }
    }
}

fn code(error: Error) -> i32 {
    match error {
        Error::Length => FSK_E_SIZE,
        Error::Index => FSK_E_INDEX,
        Error::Stopped => FSK_E_PANIC, // no function here asks to stop
    }
}

/// Elements of a buffer from its sides, if the bytes fit into the address space.
fn size(sides: &[i64]) -> Result<usize, i32> {
    let mut n = 1usize;
    for &side in sides {
        n = usize::try_from(side)
            .ok()
            .and_then(|s| n.checked_mul(s))
            .ok_or(FSK_E_SIZE)?;
    }
    if n > isize::MAX as usize / 8 {
        return Err(FSK_E_SIZE);
    }
    Ok(n)
}

/// # Safety
/// `p` is null or valid for reading `n` values that nobody changes meanwhile.
unsafe fn input<'a, T>(p: *const T, n: usize) -> Result<&'a [T], i32> {
    if n == 0 {
        return Ok(&[]);
    }
    if p.is_null() {
        return Err(FSK_E_NULL);
    }
    Ok(unsafe { std::slice::from_raw_parts(p, n) })
}

/// # Safety
/// `p` is null or valid for reading and writing `n` values that nobody else uses meanwhile.
unsafe fn output<'a, T>(p: *mut T, n: usize) -> Result<&'a mut [T], i32> {
    if n == 0 {
        return Ok(&mut []);
    }
    if p.is_null() {
        return Err(FSK_E_NULL);
    }
    Ok(unsafe { std::slice::from_raw_parts_mut(p, n) })
}

/// Draws triangles into a depth picture, the nearest one wins; on equal depth the first one stays.
///
/// `faces`: 3 vertex indices per triangle. `u`, `v`: column and row of every vertex in pixels,
/// pixel centres at whole numbers. `depth`: distance in front of the camera. `face_normals`: 3 values
/// per triangle. The pictures are row by row, `width * height` pixels: `zbuf` (start it with the
/// largest depth or infinity), `silhouette` (set to 1 where drawn), `normals` (3 values per pixel).
/// `face` (index of the triangle) and `bary` (3 vertex weights per pixel) go together or are both NULL.
///
/// # Safety
/// Every pointer is null or valid for the stated number of values, and the outputs overlap nothing.
#[no_mangle]
pub unsafe extern "C" fn fsk_raster_mesh(
    faces: *const i64,
    n_faces: i64,
    u: *const f64,
    v: *const f64,
    depth: *const f64,
    n_vertices: i64,
    face_normals: *const f64,
    width: i64,
    height: i64,
    zbuf: *mut f64,
    silhouette: *mut f64,
    normals: *mut f64,
    face: *mut i64,
    bary: *mut f64,
) -> i32 {
    finish(|| {
        let (corners, vertices) = (size(&[n_faces, 3])?, size(&[n_vertices])?);
        let (pixels, values) = (size(&[width, height])?, size(&[width, height, 3])?);
        if face.is_null() != bary.is_null() {
            return Err(FSK_E_NULL);
        }
        // SAFETY: the sizes are those that the caller promises.
        unsafe {
            let mesh = raster::Mesh {
                faces: input(faces, corners)?,
                u: input(u, vertices)?,
                v: input(v, vertices)?,
                depth: input(depth, vertices)?,
                normals: input(face_normals, corners)?,
            };
            let attributes = if face.is_null() {
                None
            } else {
                Some((output(face, pixels)?, output(bary, values)?))
            };
            let mut target = raster::Target {
                width: width as usize,
                height: height as usize,
                depth: output(zbuf, pixels)?,
                silhouette: output(silhouette, pixels)?,
                normals: output(normals, values)?,
                attributes,
            };
            raster::rasterise(&mesh, &mut target, &mut || true).map_err(code)
        }
    })
}
