"""The sentence about a colour picture in calls without ``apply``, and ``fullseye.signal_input`` after a plain import."""
import subprocess
import sys

import numpy as np
import pytest

import backend_safe
import fullseye as fs
import ops


@pytest.mark.parametrize("channels", [3, 4])
@pytest.mark.parametrize("call", [lambda v: fs.find_op("edges_sub_pix").fn(v, 0.5, 0.5), lambda v: ops.RT["edges_sub_pix"](v, 0.5, 0.5)],
                         ids=["find_op", "RT"])
def test_direct_edges_sub_pix_says_the_same_as_apply(call, channels):
    picture = np.random.default_rng(1).random((20, 24, channels))
    with pytest.raises(ValueError) as by_apply:
        fs.apply(picture, "edges_sub_pix", on_error="raise")
    with backend_safe.strict_mode(), pytest.raises(ValueError) as direct:
        call(picture)
    assert str(direct.value) == str(by_apply.value)
    assert str(direct.value).startswith("Not computed: this is a colour picture and 'edges_sub_pix' works on grey ones")
    assert type(direct.value) is type(by_apply.value)
    assert not getattr(by_apply.value, "__notes__", None)          # said once, not again as a note


def test_signal_input_is_loaded_on_first_use():
    code = ("import sys, fullseye\n"
            "assert 'fullseye.signal_input' not in sys.modules\n"
            "assert 'signal_input' in dir(fullseye)\n"
            "first = fullseye.signal_input\n"
            "import fullseye.signal_input as again\n"
            "assert first is again and first.open_source\n")
    subprocess.run([sys.executable, "-c", code], check=True, timeout=120)
