"""R087, 11 findings, item 06: sk_sauvola's window stops at 15 px, too small for thick strokes; the docstring says so.

The mapping of ``a`` to the window (3..15) stays as it is; ``b`` above 0.5 widens the window
(tests/test_sk_sauvola_wide_window_091_2026_12_27.py).
"""
import backends


def test_sauvola_docstring_gives_the_window_limit_and_the_measured_loss():
    doc = backends.DOCS["sk_sauvola"]
    assert "窓は最大 15 px" in doc and "99.9" in doc and "window_size" in doc
