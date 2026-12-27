//! `_tv_structure`: the cartoon part of a picture (Chambolle).

pub(super) fn kernel(
    im: &[f64],
    height: usize,
    width: usize,
    weight: f64,
    steps: usize,
    out: &mut [f64],
) {
    let n = height * width;
    let tau = 0.125_f64;
    if height < 2 || width < 2 {
        for i in 0..n {
            out[i] = im[i].clamp(0.0, 1.0);
        }
        return;
    }
    let fw: Vec<f64> = im.iter().map(|&x| x / weight).collect();
    let mut px = vec![0.0; n];
    let mut py = vec![0.0; n];
    let mut d = vec![0.0; n];
    for _ in 0..steps {
        for r in 0..height {
            let row = r * width;
            for c in 0..width {
                let i = row + c;
                let mut div = 0.0;
                if c == 0 {
                    div += px[i];
                } else if c == width - 1 {
                    div += -px[i - 1];
                } else {
                    div += px[i] - px[i - 1];
                }
                if r == 0 {
                    div += py[i];
                } else if r == height - 1 {
                    div += -py[i - width];
                } else {
                    div += py[i] - py[i - width];
                }
                d[i] = div - fw[i];
            }
        }
        for r in 0..height {
            let row = r * width;
            for c in 0..width {
                let i = row + c;
                let gx = if c < width - 1 { d[i + 1] - d[i] } else { 0.0 };
                let gy = if r < height - 1 {
                    d[i + width] - d[i]
                } else {
                    0.0
                };
                let gn = (gx * gx + gy * gy).sqrt();
                let denom = 1.0 + tau * gn;
                px[i] = (px[i] + tau * gx) / denom;
                py[i] = (py[i] + tau * gy) / denom;
            }
        }
    }
    for r in 0..height {
        let row = r * width;
        for c in 0..width {
            let i = row + c;
            let mut div = 0.0;
            if c == 0 {
                div += px[i];
            } else if c == width - 1 {
                div += -px[i - 1];
            } else {
                div += px[i] - px[i - 1];
            }
            if r == 0 {
                div += py[i];
            } else if r == height - 1 {
                div += -py[i - width];
            } else {
                div += py[i] - py[i - width];
            }
            let u = im[i] - weight * div;
            out[i] = u.clamp(0.0, 1.0);
        }
    }
}
