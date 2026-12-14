"""MT3 追跡修正の回帰試験 / Regression coverage for the MT3 follow-up fixes."""

from __future__ import annotations

from pathlib import Path

import pxrd


def test_form_factor_provenance_comment_stays_attached_to_constant():
    source = Path(pxrd.__file__).read_text(encoding="utf-8")
    marker = (
        "#: 原子(イオン)の散乱因子の 5 ガウス近似: 名前 → "
        "(原子番号, (a1..a5, c, b1..b5))。``f₀(s) = c + Σ aᵢ exp(−bᵢ s²)``、\n"
        "#: ``s = sin θ / λ`` [Å⁻¹]。Waasmaier & Kirfel 1995"
        "(DABAX の f0_WaasKirf.dat から機械的に写した、手で打っていない)。\n"
    )
    marker_at = source.index(marker)
    constant_at = source.index("FORM_FACTORS = {", marker_at)
    assert marker_at < constant_at
    assert source[marker_at + len(marker):constant_at].strip() == ""
