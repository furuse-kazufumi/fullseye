"""A lens file that was cut off is refused; before, the rest was read as another lens (fault search h03 on 1.3.2)."""
import pytest

import lensfile


def _written():
    return lensfile.lens_file_write(lensfile.lens_file_read())["text"]


def test_no_cut_between_two_lines_gives_a_lens():
    lines = _written().splitlines()
    assert len(lensfile.lens_file_read("\n".join(lines) + "\n")["surfaces"]) == 8
    last = max(i for i, line in enumerate(lines) if line.strip().startswith("DISZ"))
    for n in range(max(i for i, line in enumerate(lines) if line.startswith("SURF 0")) + 1, last + 1):
        with pytest.raises(ValueError):
            lensfile.lens_file_read("\n".join(lines[:n]) + "\n")


@pytest.mark.parametrize("partial", [False, True])
def test_the_message_names_what_is_missing(partial):
    text = _written()
    with pytest.raises(ValueError, match="ends inside surface 4.*DISZ.*cut off"):
        lensfile.lens_file_read(text[:text.index("SURF 4") + 7], allow_partial=partial)
    with pytest.raises(ValueError, match="surface 4 .*last one of the file.*image surface after it is missing"):
        lensfile.lens_file_read(text[:text.index("SURF 5")], allow_partial=partial)


def test_a_file_that_only_leaves_out_defaults_is_still_read():
    text = _written()
    full = lensfile.lens_file_read(text)["surfaces"]
    lines = text.splitlines()
    no_type = "\n".join(line for line in lines if line.strip() != "TYPE STANDARD") + "\n"      # as in 107 of 1964 real files
    got = lensfile.lens_file_read(no_type)["surfaces"]
    assert [(s["type"], s["curv"], s["disz"], s["glass"]) for s in got] == [(s["type"], s["curv"], s["disz"], s["glass"]) for s in full]
    image = text.index("SURF 7")
    for tail in ("SURF 7\n  DISZ 0\n", "SURF 7\n  CURV 0\n  DISZ 2.6E-15\n", "SURF 7\n  DISZ INFINITY\n"):
        assert len(lensfile.lens_file_read(text[:image] + tail)["surfaces"]) == 8
