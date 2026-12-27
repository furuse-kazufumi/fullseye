"""R087, 11 findings, item 06: sk_sauvola's window stops at 15 px, too small for thick strokes; the docstring says so.

The mapping of ``a`` to the window (3..15) and the unused ``b`` stay as they are, so the answers do not change.
"""
import backends


def test_sauvola_docstring_gives_the_window_limit_and_the_measured_loss():
    doc = backends.DOCS["sk_sauvola"]
    assert "窓は最大 15 px" in doc and "99.9" in doc and "window_size" in doc
