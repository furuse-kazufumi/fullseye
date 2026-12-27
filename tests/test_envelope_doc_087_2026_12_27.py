"""R087 ENVELOPE-DOC: envelope_spectrum says a large local prominence is a real line, not a fault."""
import acoustics


def test_docstring_warns_that_a_real_line_is_not_a_defect():
    doc = acoustics.envelope_spectrum.__doc__
    assert "not that the machine is faulty" in doc
    assert "shaft harmonics" in doc
