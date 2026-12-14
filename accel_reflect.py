"""Shared SciPy-style reflect indices for torch accelerator kernels."""
from __future__ import annotations

try:
    import torch
except Exception:  # pragma: no cover
    torch = None


def sym_idx(n, r, device):
    """Return indices for SciPy ``ndimage`` ``mode='reflect'`` padding."""
    if torch is None:  # pragma: no cover
        raise RuntimeError("torch is required for accelerator reflect indices")
    n = int(n)
    r = int(r)
    if n < 1 or r < 0:
        raise ValueError("reflect index requires n >= 1 and r >= 0")
    j = torch.arange(-r, n + r, device=device)
    m = torch.remainder(j, 2 * n)
    return torch.where(m >= n, 2 * n - 1 - m, m)


def reflect_idx(n, r, device):
    """Return indices for NumPy ``pad(..., mode='reflect')`` padding."""
    if torch is None:  # pragma: no cover
        raise RuntimeError("torch is required for accelerator reflect indices")
    n = int(n)
    r = int(r)
    if n < 1 or r < 0:
        raise ValueError("reflect index requires n >= 1 and r >= 0")
    if n == 1:
        return torch.zeros(n + 2 * r, dtype=torch.long, device=device)
    period = 2 * (n - 1)
    j = torch.arange(-r, n + r, device=device)
    m = torch.remainder(j, period)
    return torch.where(m >= n, period - m, m)
