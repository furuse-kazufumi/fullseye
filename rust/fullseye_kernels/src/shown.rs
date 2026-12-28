//! From the values of a picture to the bytes on the screen.

use crate::Error;

/// A type of pixel with the precision in which it is stretched.
pub trait Pixel: Copy {
    /// `(value - low) * factor`, rounded to a byte (half to even); not-a-number and infinite give 0.
    fn byte(self, low: f64, factor: f64) -> u8;
}

macro_rules! pixel {
    ($precise:ty: $($kind:ty),*) => {$(
        impl Pixel for $kind {
            #[inline]
            fn byte(self, low: f64, factor: f64) -> u8 {
                let x = ((self as $precise - low as $precise) * factor as $precise).round_ties_even();
                if x.is_finite() { x as u8 } else { 0 } // `as` keeps to 0..=255
            }
        }
    )*};
}
pixel!(f32: u8, i8, u16, i16, f32);
pixel!(f64: i32, u32, i64, f64);

/// Stretches `low..high` to 0..255; everything is 0 when `high` is not above `low`.
pub fn stretch<T: Pixel>(values: &[T], low: f64, high: f64, out: &mut [u8]) -> Result<(), Error> {
    if values.len() != out.len() {
        return Err(Error::Length);
    }
    let factor = if high > low {
        255.0 / (high - low)
    } else {
        0.0
    };
    for (o, v) in out.iter_mut().zip(values) {
        *o = v.byte(low, factor);
    }
    Ok(())
}

/// Colour of each label: 0 and below take the first colour, the others go round the rest of the table.
pub fn paint_labels<T: Copy + Into<i64>>(
    labels: &[T],
    table: &[[u8; 3]],
    out: &mut [u8],
) -> Result<(), Error> {
    if labels.len().checked_mul(3) != Some(out.len()) || table.len() < 2 {
        return Err(Error::Length);
    }
    let around = table.len() as i64 - 1;
    for (o, &label) in out.chunks_exact_mut(3).zip(labels) {
        let label: i64 = label.into();
        let at = if label > 0 {
            (label - 1) % around + 1
        } else {
            0
        };
        o.copy_from_slice(&table[at as usize]);
    }
    Ok(())
}
