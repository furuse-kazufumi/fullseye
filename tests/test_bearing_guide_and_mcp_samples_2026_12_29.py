"""The guide for bearings gives the defect frequency, and four operators have a sample that runs / 軸受の手引きの順番と、MCP の見本。"""
import re
from pathlib import Path

import numpy as np
import pytest

import acoustics
import dsp
from fullseye.mcp import opworker

ROOT = Path(__file__).resolve().parents[1]


def test_the_guide_takes_the_envelope_once():
    guides = sorted((ROOT / "docs" / "capabilities").glob("*.md"))
    assert len(guides) > 20
    for guide in guides:
        steps = re.search(r"^pipeline: \[(.*)\]", guide.read_text(encoding="utf-8"), re.M)
        steps = [s.strip() for s in steps[1].split(",")] if steps else []
        if "envelope_spectrum" in steps:
            assert not {"envelope", "bandpass"} & set(steps[:steps.index("envelope_spectrum")]), guide.name


def test_the_steps_of_the_guide_find_the_defect_and_a_second_envelope_does_not():
    rate, defect = 8000.0, 107.0
    x = acoustics.synthesize_bearing_signal(rate, 1.0, carrier_hz=2000.0, defect_hz=defect, noise_sigma=0.05, seed=1)
    x = np.asarray(x["x"] if isinstance(x, dict) else x)
    band = acoustics.spectral_kurtosis(x, rate)
    assert band["band_lo"] < band["band_hi"]
    once = acoustics.envelope_spectrum(x, rate, 1500.0, 2500.0)
    assert once["peak_freq"] == pytest.approx(defect, abs=1.5)
    twice = acoustics.envelope_spectrum(dsp.envelope(dsp.bandpass(x, rate, 1500.0, 2500.0)), rate, 1500.0, 2500.0)
    assert abs(twice["peak_freq"] - defect) > 5.0


def test_words_of_a_result_cross_the_worker_as_a_list(tmp_path):
    value = {"status": np.array(["good", "suspect"]), "width": np.array([1.0, 2.0])}
    back = opworker.decode_tree(opworker.encode_tree(value, str(tmp_path)), str(tmp_path))
    assert back["status"] == ["good", "suspect"]
    np.testing.assert_array_equal(back["width"], [1.0, 2.0])
    with pytest.raises(TypeError, match="only numeric arrays"):
        opworker.encode_tree(np.array([object()]), str(tmp_path))


@pytest.mark.parametrize("name", ["bandpass", "envelope_spectrum", "order_spectrum", "apply_metrology_model_select"])
def test_the_sample_of_the_probe_runs(name, monkeypatch):
    import opassist
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    import mcp_isolated_probe
    sample = mcp_isolated_probe._example(name)
    result = opassist._ledger_entry(name)[1]["func"](*sample["args"], **sample.get("kwargs", {}))
    if name == "envelope_spectrum":
        assert result["peak_freq"] == pytest.approx(100.0, abs=2.0)
    elif name == "order_spectrum":
        assert result["peak_order"] == pytest.approx(40.0, abs=0.5)       # 2000 Hz at 50 turns a second
    elif name == "apply_metrology_model_select":
        assert result[0]["params"]["radius"] == pytest.approx(8.0, abs=0.1)
    else:
        assert np.ptp(result) > 1.0
