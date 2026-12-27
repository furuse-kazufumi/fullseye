//! Loops of Fullseye functions, written once and used by the Python extension
//! (`fullseye_native`) and by the C interface (`fullseye_kernels_capi`).
//!
//! A kernel takes slices and numbers and keeps no state. The Python function stays
//! the reference: it checks the input, words the errors, and runs when a kernel is
//! absent or answers with an [`Error`]. A kernel checks only what it needs to stay
//! inside its slices, before it writes anything.
#![forbid(unsafe_code)]
#![warn(missing_docs)]

pub mod camera;
pub mod cloud;
pub mod edges;
pub mod flight;
pub mod lists;
pub mod pictures;
pub mod raster;
pub mod regions;
pub mod shown;

use std::fmt;

/// Why a kernel did not run or did not finish.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    /// A slice does not have the length that the sizes ask for. Nothing was written.
    Length,
    /// An index points outside its table. Nothing was written.
    Index,
    /// A division by zero or a result that is not finite; Python decides what that means.
    Number,
    /// The caller asked to stop; the output is incomplete.
    Stopped,
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            Error::Length => "a buffer has the wrong length",
            Error::Index => "an index is out of range",
            Error::Number => "a division by zero or a result that is not finite",
            Error::Stopped => "stopped by the caller",
        })
    }
}

impl std::error::Error for Error {}
