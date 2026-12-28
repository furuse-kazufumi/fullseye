//! `numpy_twins.skeletonize`.

const ZHANG_LUT: [u8; 256] = [
    0, 0, 0, 1, 0, 0, 1, 3, 0, 0, 3, 1, 1, 0, 1, 3, 0, 0, 0, 0, 0, 0, 0, 0, 2, 0, 2, 0, 3, 0, 3, 3,
    0, 0, 0, 0, 0, 0, 0, 0, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 3, 0, 2, 2,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    2, 0, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 2, 0, 0, 0, 3, 0, 0, 0, 0, 0, 0, 0, 3, 0, 0, 0, 3, 0, 2, 0,
    0, 0, 3, 1, 0, 0, 1, 3, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1,
    3, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    2, 3, 1, 3, 0, 0, 1, 3, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    2, 3, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 3, 3, 0, 1, 0, 0, 0, 0, 2, 2, 0, 0, 2, 0, 0, 0,
];

pub(super) fn kernel(mask: &[f64], height: usize, width: usize, out: &mut [f64]) {
    let w = width + 2;
    // np.pad(x, 1) with the default (zero) mode: one ring of zeros around the picture.
    let mut sk = vec![0u8; (height + 2) * w];
    for r in 0..height {
        let src = r * width;
        let dst = (r + 1) * w + 1;
        for c in 0..width {
            sk[dst + c] = if mask[src + c] != 0.0 { 1 } else { 0 };
        }
    }

    // Kill flags of the current sub-step; the whole sub-step reads one state.
    let mut kill = vec![false; height * width];
    let mut removed = true;
    while removed {
        removed = false;
        for first in [true, false] {
            let target: u8 = if first { 1 } else { 2 };
            let mut any = false;
            for r in 0..height {
                let up = r * w; // sk row r      == sk[:-2, ...]
                let mid = up + w; // sk row r + 1  == sk[1:-1, ...]
                let down = mid + w; // sk row r + 2  == sk[2:,  ...]
                let row = r * width;
                for c in 0..width {
                    // idx = P2 + 2*P3 + 4*P4 + 8*P5 + 16*P6 + 32*P7 + 64*P8 + 128*P9
                    let idx = (sk[up + c] as usize)
                        + 2 * (sk[up + c + 1] as usize)
                        + 4 * (sk[up + c + 2] as usize)
                        + 8 * (sk[mid + c + 2] as usize)
                        + 16 * (sk[down + c + 2] as usize)
                        + 32 * (sk[down + c + 1] as usize)
                        + 64 * (sk[down + c] as usize)
                        + 128 * (sk[mid + c] as usize);
                    let v = ZHANG_LUT[idx];
                    let k = sk[mid + c + 1] == 1 && (v == 3 || v == target);
                    kill[row + c] = k;
                    if k {
                        any = true;
                    }
                }
            }
            if any {
                removed = true;
                for r in 0..height {
                    let row = r * width;
                    let dst = (r + 1) * w + 1;
                    for c in 0..width {
                        if kill[row + c] {
                            sk[dst + c] = 0;
                        }
                    }
                }
            }
        }
    }

    for r in 0..height {
        let src = (r + 1) * w + 1;
        let dst = r * width;
        for c in 0..width {
            out[dst + c] = if sk[src + c] != 0 { 1.0 } else { 0.0 };
        }
    }
}
