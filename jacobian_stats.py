"""Shared, unit-aware Jacobian rank and covariance calculations.

単位の異なるパラメータ列を正規化して観測可能性を調べ、共分散を元の単位へ戻す。
This module depends only on NumPy so calibration and estimation can share it safely.
"""
from __future__ import annotations

import numpy as np


def scaled_jacobian_covariance(J, variance, *, parameter_names=None, op="estimation"):
    """Return ``(rank, covariance)`` using column-normalized Jacobian rank.

    列ノルムが0の自由パラメータは明示的に退化として拒否する。
    The covariance is transformed back with ``D⁻¹ (JnᵀJn)⁻¹ D⁻¹``.
    """
    J = np.asarray(J, dtype=np.float64)
    if J.ndim != 2 or not np.isfinite(J).all():
        raise ValueError("%s: Jacobian must be a finite 2-D array" % op)
    variance = float(variance)
    if not np.isfinite(variance) or variance < 0.0:
        raise ValueError("%s: variance must be finite and non-negative" % op)
    n_params = J.shape[1]
    if parameter_names is None:
        names = ["parameter[%d]" % k for k in range(n_params)]
    else:
        names = list(parameter_names)
        if len(names) != n_params:
            raise ValueError("%s: parameter_names length does not match Jacobian columns" % op)
    scales = np.linalg.norm(J, axis=0)
    for k, scale in enumerate(scales):
        if not np.isfinite(scale) or scale <= 0.0:
            raise ValueError("%s: Jacobian column for %s has zero or non-finite norm; "
                             "the parameter is unobservable" % (op, names[k]))
    inv_scales = 1.0 / scales
    Jn = J * inv_scales[None, :]
    rank = int(np.linalg.matrix_rank(Jn))
    if rank < n_params:
        raise ValueError("%s: Jacobian is rank deficient (rank %d < %d)" %
                         (op, rank, n_params))
    normal = Jn.T @ Jn
    if not np.isfinite(normal).all():
        raise ValueError("%s: normalized J.T @ J is non-finite" % op)
    try:
        normalized_cov = np.linalg.inv(normal)
    except np.linalg.LinAlgError:
        raise ValueError("%s: normalized J.T @ J is singular; covariance is undefined" % op) from None
    cov = variance * (inv_scales[:, None] * normalized_cov * inv_scales[None, :])
    if not np.isfinite(cov).all():
        raise ValueError("%s: covariance is non-finite" % op)
    return rank, cov
