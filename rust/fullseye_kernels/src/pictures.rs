//! Kernels that take a picture (or a stack of them) and a few settings and fill a picture.
//!
//! They share one form, so that [`run`] and one function each for Python and C serve all
//! of them: a new kernel is a file in `pictures/` and an entry in [`KERNELS`]. Most were
//! first written by a local language model and accepted after the same tests as the rest.

// The kernels keep the shape of the Python loops that they are compared with.
#![allow(
    clippy::if_same_then_else,
    clippy::manual_clamp,
    clippy::manual_memcpy,
    clippy::needless_range_loop,
    clippy::neg_cmp_op_on_partial_ord,
    clippy::too_many_arguments
)]

mod alife_cyclic_ca;
mod alife_dla;
mod alife_langton_ant;
mod alife_lenia;
mod alife_life_step;
mod alife_reaction_bz;
mod alife_sandpile;
mod alife_turing;
mod alife_wolfram1d;
mod aug_barrel;
mod aug_motion_blur;
mod aug_rolling_shutter;
mod aug_vignette;
mod cubic_coefficients;
mod curvature_flow;
mod deform_ffd;
mod deform_mls;
mod drawn;
mod gauss_blur;
mod gray_scott;
mod heat_flow;
mod it_crop_part;
mod mean_curvature;
mod merge_moments;
pub(crate) mod ndimage;
mod perona_malik;
mod persistence;
mod reaction_diffusion;
mod skeletonize;
mod tf_log_polar;
mod tv_flow;
mod tv_structure;

use crate::Error;

/// What a kernel works on: `planes` pictures one after the other, row by row.
struct Work<'a> {
    values: &'a [f64],
    height: usize,
    width: usize,
    settings: &'a [f64],
}

impl Work<'_> {
    /// Setting `i` as a whole number.
    fn count(&self, i: usize) -> Result<usize, Error> {
        let x = self.settings[i];
        if x.fract() == 0.0 && (0.0..=1e9).contains(&x) {
            Ok(x as usize)
        } else {
            Err(Error::Number)
        }
    }

    fn plane(&self, i: usize) -> &[f64] {
        let n = self.height * self.width;
        &self.values[i * n..(i + 1) * n]
    }
}

type Kernel = fn(&Work, &mut [f64]) -> Result<(), Error>;

/// A kernel and the form of its input and output.
struct Entry {
    name: &'static str,
    /// Pictures in and pictures out.
    planes: (usize, usize),
    /// The fewest settings and the most.
    settings: (usize, usize),
    /// The fewest rows and columns.
    least: usize,
    kernel: Kernel,
}

const fn entry(name: &'static str, settings: usize, kernel: Kernel) -> Entry {
    Entry {
        name,
        planes: (1, 1),
        settings: (settings, settings),
        least: 1,
        kernel,
    }
}

/// The settings `a` and `b` of an operator, both 0..1.
const fn ab(name: &'static str, kernel: Kernel) -> Entry {
    entry(name, 2, kernel)
}

/// Every kernel of this form. The settings, in order, stand beside each.
const KERNELS: &[Entry] = &[
    ab("aug_vignette", |w, out| {
        aug_vignette::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("alife_cyclic_ca", |w, out| {
        alife_cyclic_ca::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("alife_reaction_bz", |w, out| {
        alife_reaction_bz::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("alife_langton_ant", |w, out| {
        alife_langton_ant::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("alife_life_step", |w, out| {
        alife_life_step::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("alife_wolfram1d", |w, out| {
        alife_wolfram1d::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("alife_turing", |w, out| {
        alife_turing::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("it_crop_part", |w, out| {
        it_crop_part::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("tf_log_polar", |w, out| {
        tf_log_polar::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("aug_rolling_shutter", |w, out| {
        aug_rolling_shutter::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("aug_barrel", |w, out| {
        aug_barrel::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("alife_lenia", |w, out| {
        alife_lenia::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("aug_motion_blur", |w, out| {
        aug_motion_blur::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("alife_dla", |w, out| {
        alife_dla::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("alife_sandpile", |w, out| {
        alife_sandpile::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("deform_ffd", |w, out| {
        deform_ffd::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    ab("deform_mls", |w, out| {
        deform_mls::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    // not 0 = set
    entry("skeletonize", 0, |w, out| {
        skeletonize::kernel(w.values, w.height, w.width, out);
        Ok(())
    }),
    entry("cubic_coefficients", 0, |w, out| {
        cubic_coefficients::kernel(w.values, w.height, w.width, out);
        Ok(())
    }),
    // half axes along the rows and the columns; only the size of the picture counts
    entry("ellipse", 2, |w, out| {
        drawn::ellipse(w.height, w.width, w.settings[0], w.settings[1], out);
        Ok(())
    }),
    // cosine, sine, half length, half width; only the size of the picture counts
    entry("rectangle", 4, |w, out| {
        drawn::rectangle(w.height, w.width, w.settings, out);
        Ok(())
    }),
    // steps
    entry("heat_flow", 1, |w, out| {
        heat_flow::kernel(w.values, w.height, w.width, w.count(0)?, out);
        Ok(())
    }),
    // weight, steps
    Entry {
        least: 2,
        ..entry("tv_structure", 2, |w, out| {
            tv_structure::kernel(w.values, w.height, w.width, w.settings[0], w.count(1)?, out);
            Ok(())
        })
    },
    // steps
    entry("mean_curvature", 1, |w, out| {
        mean_curvature::kernel(w.values, w.height, w.width, w.count(0)?, out);
        Ok(())
    }),
    // steps, weight of the fidelity
    entry("tv_flow", 2, |w, out| {
        tv_flow::kernel(w.values, w.height, w.width, w.count(0)?, w.settings[1], out);
        Ok(())
    }),
    // feed, kill
    entry("reaction_diffusion", 2, |w, out| {
        reaction_diffusion::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            out,
        );
        Ok(())
    }),
    // feed, kill, steps
    entry("gray_scott", 3, |w, out| {
        gray_scott::kernel(
            w.values,
            w.height,
            w.width,
            w.settings[0],
            w.settings[1],
            w.count(2)?,
            out,
        );
        Ok(())
    }),
    // steps, time step
    entry("curvature_flow", 2, |w, out| {
        curvature_flow::kernel(w.values, w.height, w.width, w.count(0)?, w.settings[1], out);
        Ok(())
    }),
    // steps, edge sensitivity
    entry("perona_malik", 2, |w, out| {
        perona_malik::kernel(w.values, w.height, w.width, w.count(0)?, w.settings[1], out);
        Ok(())
    }),
    // Planes: the picture, the pixels from bright to dark. Settings: threshold, 1 for eight neighbours.
    Entry {
        planes: (2, 1),
        ..entry("persistence", 2, |w, out| {
            let (picture, places) = (w.plane(0), w.plane(1));
            let mut order = Vec::with_capacity(places.len());
            let mut used = vec![false; places.len()];
            for &p in places {
                let free = used
                    .get_mut(p as usize)
                    .filter(|u| !**u && p >= 0.0)
                    .ok_or(Error::Index)?;
                *free = true;
                order.push(p as i64);
            }
            persistence::kernel(
                picture,
                &order,
                w.height,
                w.width,
                w.settings[0],
                w.count(1)? != 0,
                out,
            );
            Ok(())
        })
    },
    // Planes: mean and central moments 2, 3, 4 in and out. Settings: the odd window, the axis.
    Entry {
        planes: (4, 4),
        ..entry("merge_moments", 2, |w, out| {
            let (win, axis) = (w.count(0)?, w.count(1)?);
            if win % 2 == 0 || axis > 1 {
                return Err(Error::Number);
            }
            let p = |i| w.plane(i);
            merge_moments::kernel(p(0), p(1), p(2), p(3), w.height, w.width, win, axis, out);
            Ok(())
        })
    },
    // parity, then the odd number of weights
    Entry {
        settings: (2, 1 << 20),
        ..entry("gauss_blur", 2, |w, out| {
            if w.settings.len() % 2 != 0 {
                return Err(Error::Length);
            }
            gauss_blur::kernel(
                w.values,
                w.height,
                w.width,
                &w.settings[1..],
                w.settings[0],
                out,
            );
            Ok(())
        })
    },
];

/// The names that [`run`] knows.
pub fn names() -> impl Iterator<Item = &'static str> {
    KERNELS.iter().map(|k| k.name)
}

/// Pictures that the kernel `name` takes and gives back; None for an unknown name.
pub fn planes(name: &str) -> Option<(usize, usize)> {
    KERNELS.iter().find(|k| k.name == name).map(|k| k.planes)
}

/// Fill `out` with the result of the kernel `name`. Values that are not finite are refused: Python decides about them.
pub fn run(
    name: &str,
    values: &[f64],
    (height, width): (usize, usize),
    settings: &[f64],
    out: &mut [f64],
) -> Result<(), Error> {
    let k = KERNELS
        .iter()
        .find(|k| k.name == name)
        .ok_or(Error::Index)?;
    let n = height.checked_mul(width).ok_or(Error::Length)?;
    if height.min(width) < k.least
        || n.checked_mul(k.planes.0) != Some(values.len())
        || n.checked_mul(k.planes.1) != Some(out.len())
        || !(k.settings.0..=k.settings.1).contains(&settings.len())
    {
        return Err(Error::Length);
    }
    if !values.iter().chain(settings).all(|x| x.is_finite()) {
        return Err(Error::Number);
    }
    (k.kernel)(
        &Work {
            values,
            height,
            width,
            settings,
        },
        out,
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wrong_input_is_refused_before_anything_is_written() {
        let mut out = [7.0; 4];
        let x = [0.5; 4];
        assert_eq!(
            run("no such kernel", &x, (2, 2), &[1.0], &mut out),
            Err(Error::Index)
        );
        assert_eq!(
            run("heat_flow", &x, (2, 3), &[1.0], &mut out),
            Err(Error::Length)
        );
        assert_eq!(
            run("heat_flow", &x, (2, 2), &[], &mut out),
            Err(Error::Length)
        );
        assert_eq!(
            run("heat_flow", &x, (2, 2), &[1.5], &mut out),
            Err(Error::Number)
        );
        assert_eq!(
            run("heat_flow", &[f64::NAN; 4], (2, 2), &[1.0], &mut out),
            Err(Error::Number)
        );
        assert_eq!(
            run("tv_structure", &x, (1, 4), &[0.1, 2.0], &mut out),
            Err(Error::Length)
        );
        for order in [
            [0.0, 1.0, 2.0, 4.0],
            [0.0, 1.0, 1.0, 2.0],
            [-1.0, 0.0, 1.0, 2.0],
        ] {
            let both: Vec<f64> = x.iter().chain(&order).copied().collect();
            assert_eq!(
                run("persistence", &both, (2, 2), &[0.0, 1.0], &mut out),
                Err(Error::Index)
            );
        }
        assert_eq!(out, [7.0; 4]);
    }
}
