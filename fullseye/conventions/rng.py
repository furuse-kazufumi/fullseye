"""乱数の種の契約。Random seed contract."""

from numbers import Integral

import numpy as np


def seed_issue(seed) -> str | None:
    """警告に使う理由を返す。Return a reason for warning predicates without raising."""
    if seed is None:
        return "seed must be explicit; None was supplied"
    if isinstance(seed, (bool, np.bool_)):
        return "seed must be an integer, not a boolean"
    if not isinstance(seed, Integral):
        return "seed must be an integer"
    if seed < 0:
        return "seed must be non-negative"
    return None


def check_seed(seed) -> int:
    """非負整数を精度を保って返す。Return a non-negative integer without loss of precision."""
    reason = seed_issue(seed)
    if reason is not None:
        if seed is None or isinstance(seed, Integral) and not isinstance(seed, bool):
            raise ValueError(reason)
        raise TypeError(reason)
    return int(seed)


def make_rng(seed) -> np.random.Generator:
    """検査済みの種から生成器を作る。Create a generator from a checked seed."""
    return np.random.default_rng(check_seed(seed))
