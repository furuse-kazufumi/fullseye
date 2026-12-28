//! Flight of a ball: the Runge-Kutta loops of `ballistics.flight_ode`, `flight_state_at`
//! and `thrust_ode`.

use crate::Error;

const NU_AIR: f64 = 1.5e-5;
const STEPS_PER_CHECK: usize = 1 << 19;

/// Ball, air and drive. The numbers are those of `ballistics.ball_params`.
#[derive(Clone, Copy, Debug)]
pub struct Ball {
    /// Radius in m.
    pub radius: f64,
    /// Mass in kg.
    pub mass: f64,
    /// Cross-section in m^2.
    pub area: f64,
    /// Density of the air in kg/m^3.
    pub rho: f64,
    /// Gravity in m/s^2, along -z.
    pub g: f64,
    /// Drag coefficient; `None` takes the curve of a smooth sphere over the Reynolds number.
    pub drag: Option<f64>,
    /// Lift coefficient; `None` takes it from the ratio of spin to speed.
    pub lift: Option<f64>,
    /// Factor on the lift coefficient.
    pub lift_scale: Option<f64>,
    /// Factor on the spin after every step.
    pub spin_keep: Option<f64>,
    /// Constant acceleration on top, in m/s^2.
    pub thrust: Option<[f64; 3]>,
}

/// Where the states of a path go: three values for the start and for every step.
pub struct Path<'a> {
    /// Positions.
    pub p: &'a mut [f64],
    /// Velocities.
    pub v: &'a mut [f64],
    /// Spins, if they are wanted.
    pub w: Option<&'a mut [f64]>,
}

/// `ballistics.drag_coefficient_sphere` for one Reynolds number.
fn sphere_drag(reynolds: f64) -> f64 {
    let re = reynolds.max(1e-9);
    let (a, b, c) = (re / 5.0, re / 263000.0, re / 1e6);
    24.0 / re
        + 2.6 * a / (1.0 + a.powf(1.52))
        + 0.411 * b.powf(-7.94) / (1.0 + b.powf(-8.0))
        + 0.25 * c / (1.0 + c)
}

type V3 = [f64; 3];

/// Gravity, drag and Magnus force per mass. Python raises where this divides by zero.
fn acceleration(v: V3, w: V3, ball: &Ball) -> Result<V3, Error> {
    let mut a = [0.0, 0.0, -ball.g];
    let speed = (v[0] * v[0] + v[1] * v[1] + v[2] * v[2]).sqrt();
    if !(speed <= 0.0 || ball.rho <= 0.0) {
        if ball.mass == 0.0 {
            return Err(Error::Number);
        }
        let k = 0.5 * ball.rho * ball.area / ball.mass;
        let cd = ball
            .drag
            .unwrap_or_else(|| sphere_drag(2.0 * ball.radius * speed / NU_AIR));
        for i in 0..3 {
            a[i] -= k * cd * speed * v[i];
        }
        let spin = (w[0] * w[0] + w[1] * w[1] + w[2] * w[2]).sqrt();
        if spin > 0.0 {
            let mut cl = match ball.lift {
                Some(cl) => cl,
                None => {
                    let ratio = ball.radius * spin / speed;
                    let below = 2.0 + 1.0 / ratio;
                    if ratio == 0.0 || below == 0.0 {
                        return Err(Error::Number);
                    }
                    1.0 / below
                }
            };
            if let Some(scale) = ball.lift_scale {
                cl *= scale;
            }
            let f = k * cl * speed / spin;
            a[0] += f * (w[1] * v[2] - w[2] * v[1]);
            a[1] += f * (w[2] * v[0] - w[0] * v[2]);
            a[2] += f * (w[0] * v[1] - w[1] * v[0]);
        }
    }
    if let Some(thrust) = ball.thrust {
        for i in 0..3 {
            a[i] += thrust[i];
        }
    }
    Ok(a)
}

/// One step of length `h`: new position and velocity.
fn step(p: V3, v: V3, w: V3, h: f64, ball: &Ball) -> Result<(V3, V3), Error> {
    let ahead = |by: f64, a: V3| [v[0] + by * a[0], v[1] + by * a[1], v[2] + by * a[2]];
    let a1 = acceleration(v, w, ball)?;
    let v2 = ahead(0.5 * h, a1);
    let a2 = acceleration(v2, w, ball)?;
    let v3 = ahead(0.5 * h, a2);
    let a3 = acceleration(v3, w, ball)?;
    let v4 = ahead(h, a3);
    let a4 = acceleration(v4, w, ball)?;
    let h6 = h / 6.0;
    let mean = |s: V3, k1: V3, k2: V3, k3: V3, k4: V3| {
        [0, 1, 2].map(|i| s[i] + h6 * (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i]))
    };
    Ok((mean(p, v, v2, v3, v4), mean(v, a1, a2, a3, a4)))
}

/// Moves `state` (position, velocity, spin: nine values) by `steps` steps of `h` seconds and
/// writes the states on the way into `path`.
///
/// [`Error::Number`] means a division by zero or a state that is not finite; the state is then
/// unchanged and the path is unspecified.
pub fn fly(
    ball: &Ball,
    state: &mut [f64; 9],
    h: f64,
    steps: usize,
    mut path: Option<Path>,
    go_on: &mut dyn FnMut() -> bool,
) -> Result<(), Error> {
    if let Some(path) = &path {
        let n = steps
            .checked_add(1)
            .and_then(|n| n.checked_mul(3))
            .ok_or(Error::Length)?;
        if path.p.len() != n || path.v.len() != n || path.w.as_ref().is_some_and(|w| w.len() != n) {
            return Err(Error::Length);
        }
    }
    let [px, py, pz, vx, vy, vz, wx, wy, wz] = *state;
    let (mut p, mut v, mut w) = ([px, py, pz], [vx, vy, vz], [wx, wy, wz]);
    for i in 0..=steps {
        if i > 0 {
            if i % STEPS_PER_CHECK == 0 && !go_on() {
                return Err(Error::Stopped);
            }
            (p, v) = step(p, v, w, h, ball)?;
            if let Some(keep) = ball.spin_keep {
                w = w.map(|x| x * keep);
            }
        }
        if let Some(path) = &mut path {
            path.p[3 * i..3 * i + 3].copy_from_slice(&p);
            path.v[3 * i..3 * i + 3].copy_from_slice(&v);
            if let Some(out) = &mut path.w {
                out[3 * i..3 * i + 3].copy_from_slice(&w);
            }
        }
    }
    // A number that is not finite stays so in the position, or in the velocity that made it.
    if p.iter().chain(&v).chain(&w).any(|x| !x.is_finite()) {
        return Err(Error::Number);
    }
    *state = [p[0], p[1], p[2], v[0], v[1], v[2], w[0], w[1], w[2]];
    Ok(())
}
