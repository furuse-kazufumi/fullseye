"""FIXB regressions for fail-closed inputs and release metadata.

不正入力を fail-closed にし、互換入力とリリース台帳を固定する回帰試験。

The negative cases reproduce the silent values found in the 1.2.10 intake.
The positive cases pin the compatible 1.2.7-era calls alongside them.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pytest

import imgmetrics
import measuring1d
import ops


ROOT = Path(__file__).resolve().parents[1]


def _ssim_pair():
    """A deterministic, non-constant pair large enough for five MS-SSIM scales."""
    y, x = np.mgrid[0:176, 0:176].astype(np.float64)
    a = (x + 2.0 * y) / 528.0
    b = np.clip(a + 0.01 * np.sin(x / 7.0), 0.0, 1.0)
    return a, b


@pytest.mark.parametrize(
    "bad",
    [
        {"K1": -1.0},
        {"K2": -1.0},
        {"K1": float("nan")},
        {"K2": float("inf")},
    ],
)
def test_ssim_family_rejects_invalid_stabilisation_constants(bad):
    """Negative and non-finite K values must not turn into a score or NaN."""
    a, b = _ssim_pair()
    for fn in (imgmetrics.ssim, imgmetrics.ssim_map, imgmetrics.ms_ssim):
        with pytest.raises(ValueError, match=r"K[12].*non-negative finite"):
            fn(a, b, **bad)


@pytest.mark.parametrize(
    "constants",
    [
        {"K1": 0.0},
        {"K1": 0.0, "K2": 0.0},
        {"K1": 0.01, "K2": 0.03},
        {"K1": 0.02, "K2": 0.04},
    ],
)
def test_ssim_family_keeps_compatible_finite_constants(constants):
    """Finite non-negative constants, including K1=0, remain usable."""
    a, b = _ssim_pair()
    assert np.isfinite(imgmetrics.ssim(a, b, **constants))
    assert np.isfinite(imgmetrics.ssim_map(a, b, **constants)).all()
    assert np.isfinite(imgmetrics.ms_ssim(a, b, **constants))


@pytest.mark.parametrize(
    "entry", [ops.decode, ops.pipeline_str, ops.pipeline_stages, ops.run_genome, ops.apply_genome]
)
def test_genome_entries_reject_overlong_input(entry):
    """Genome readers must not silently discard values after the supported input."""
    genome = np.linspace(0.0, 1.0, 36)
    args = (genome,) if entry in (ops.decode, ops.pipeline_str) else (genome, np.zeros((8, 8)))
    with pytest.raises(ValueError, match=r"at most 19"):
        entry(*args)


@pytest.mark.parametrize(
    "entry", [ops.decode, ops.pipeline_str, ops.pipeline_stages, ops.run_genome, ops.apply_genome]
)
def test_genome_length_nineteen_remains_compatible(entry):
    """The accepted trailing value does not alter or break the six stages."""
    base = np.linspace(0.05, 0.95, ops.GENOME_LEN)
    extended = np.concatenate([base, [0.37]])
    assert len(extended) == 19
    if entry in (ops.decode, ops.pipeline_str, ops.pipeline_stages):
        assert entry(extended) == entry(base)
    else:
        image = np.zeros((8, 8))
        result = entry(extended, image)
        assert result is not None


def _measure_with_spacing(spacing):
    measure = measuring1d.gen_measure_rectangle2(20, 20, 0.0, 10, 1, (41, 41))
    measure["spacing"] = spacing
    return measure


@pytest.mark.parametrize("spacing", [0.0, -1.0, float("nan"), float("inf")])
def test_measure_pos_rejects_invalid_spacing(spacing):
    """A zero, negative, or non-finite pitch cannot produce a meaningful position."""
    with pytest.raises(ValueError, match="spacing must be a positive finite number"):
        measuring1d.measure_pos(np.zeros((41, 41)), _measure_with_spacing(spacing))


def test_measure_family_keeps_zero_radius_measure_compatibility():
    """A zero-radius measure keeps the 1.2.9 empty result through its public family."""
    measure = measuring1d.gen_measure_arc(20, 20, 0.0, 0.0, 1.0, 1, (41, 41))
    assert measure["spacing"] == 0.0
    image = np.zeros((41, 41))
    assert measuring1d.measure_pos(image, measure) == []
    assert measuring1d.measure_pairs(image, measure) == []
    assert measuring1d.fuzzy_measure_pairing(image, measure, pair_size=1.0) == []


@pytest.mark.parametrize("spacing", [0.5, 1.0, 2.0, 3.0, 4.0])
def test_measure_pos_keeps_positive_finite_spacing(spacing):
    """A positive finite pitch still permits the established empty-profile result."""
    measure = _measure_with_spacing(spacing)
    result = measuring1d.measure_pos(np.zeros((41, 41)), measure)
    assert result == []


def _row_fingerprint(row):
    payload = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# Fixed fingerprints cover every column of every recorded row through 1.2.7.
EXPECTED_HISTORY_FINGERPRINTS = {
    "0.1.0": "e5ba966917077b2ba158d05b1a9a30a57ee23291a237a1ccae26799d4b65c04e",
    "0.1.1": "41774b334905f653bd99225f7a3122f3d6d8de3315d3c8ad3377ad034957df90",
    "0.1.2": "bdd198c213aa672acde460c460bcb00985ad37a661f2b2769a12febeed6df80c",
    "0.1.3": "15dcf96d9c5447d6570d5465436663d723726c8661c867f9aa4bc0b3678c6502",
    "0.1.4": "4645e901cf2d494fc0234ce65c6421296fab8066a7fd64809b47a40dfcb545b5",
    "0.1.5": "16f6619dabd84ac3eb864bbfc8858c1dfd8c78538a9b2deadb7b0135d4aacba6",
    "0.1.6": "913ff483f6a48f6aeb896a9787cd10aaa8e5322a30b7e8bc5fbcbcb5b000012a",
    "0.1.7": "f76a3342946c66c924fa7341643a2b9fade66f532db782cfe313a76ea9c1eeac",
    "0.1.8": "3ecfdcc5d6309b209dce9643293cb7ef256fdc8a9c358650370dc21e1641a4ee",
    "0.1.9": "ef88a3b2f35b01e08c30e5ef1648e82f1bdb665cebdf705649c2e9bec249a9d6",
    "0.1.10": "71a6c5d9429c085232c1387fb87f8689d109f4306bd9ea211738ee08a42f05af",
    "0.1.11": "7ef6e617e8c908f073845a850730380783d1f0c348d702f6a08daa3afbc9cdab",
    "0.2.0": "c2e2d0d59d4d83ef410bdfec325320ada130fd129b47bf35ec111905124ccfb9",
    "0.2.1": "af43b2a934bd9d03a627678a7a8409a01c3a4ada55e2a21db20c04dfed878f68",
    "0.2.2": "50f50b2b31e970512281724b5ec0443107322d22516f9be4c1cae156478286e7",
    "0.2.3": "969221fcf5f5db7e7ae178a90b15f0ea03d3606b65bbb31a2f1502d0f3ea7776",
    "0.3.0": "3abe7b7b36cc1e96e3680e6ece47d934cf8eb11b5fbe428be7e7fa49495dcc69",
    "0.4.0": "4932c57f547d4bf9ccd704768df7288888de290e170071de04209e6149b1db1b",
    "0.5.0": "30e2e7c206e225e09d36f2bfffd093fa34ca62f0436fb73a7bb5cad1f1ae54ca",
    "0.6.0": "e94bf69b71090de49254212691a8762c8d3fb16c913992b08c86f98d75dbe61f",
    "0.7.0": "0df901cdbf805dbb240f8838992ca984445acb2fcf805f4806a11d732973a2fc",
    "0.7.1": "634f3fd18ca2390fa5c5740900aab492852b9c331c0fe7d205a662dfc7984ab0",
    "0.7.2": "896940a75877cd0105d1da2ccd9f21149c409bc5a5535f72a5fe104fd8118813",
    "0.8.0": "ca2b99650c09a0038036a6744fe1e27f830a4004face9b678dc7bca0648aa081",
    "0.8.1": "258c959bab07fb713587f8ebcd368dfe8e8807da7e320ecd780f53c11d130ed5",
    "0.9.0": "e6ef3deae03047dd8af67bd54d4288724113fc4feb92c6f53230ed0cff9d6435",
    "1.0.0": "fe17db3fe5430c405744d1248778061865c650c20843b0b1da7023a42e90e482",
    "1.1.0": "9ce2b1d9535a6b6af88fd23cc818f45002f104eafb9f11c9a9d9de98bde47695",
    "1.1.1": "8d5f0bcb91d3bf4cb251c168601a758a7510d75b51cd879eaf8a91b8bb842062",
    "1.2.0": "fe5fb93d63492bdfbe5c86115cc6fa341f9f05e44e3165e24c5ed70c21c100e3",
    "1.2.1": "bc267fc0c3698d6045452d6b4762aff74e374a7bf901c6e828667dcc8ab0e659",
    "1.2.2": "960f63f5bf912d584e594ba70094bade9ce83b54c752c8d874db1469f8064bd9",
    "1.2.3": "869539e82b0b5d58ea092e7b8ad4d8296076ce7488367653ccb86c5a36421e02",
    "1.2.4": "e7304c863c26aedea342ac390541bd7f3146044a5b4d13e73bd5b55e7c453a6a",
    "1.2.5": "18609f47101319be94b9d974c1a52890f0e7090732382539e300e8ca3d6c9c89",
    "1.2.6": "44c01bb2ef88ee4e148b414656378bfe9a0632c1cee75aa899047d1e8b422ca3",
    "1.2.7": "a7bede9828559d7159bf78e526c29e289bae9e5bc882e79db93f28ecd2c1e8e9",
}


def test_op_history_rows_through_1_2_7_are_append_only():
    """Deleting or editing any historical row changes its fixed fingerprint."""
    history = json.loads((ROOT / "docs" / "op_count_history.json").read_text(encoding="utf-8"))
    rows = [
        row for row in history["rows"]
        if tuple(map(int, row["version"].split("."))) <= (1, 2, 7)
    ]
    assert [row["version"] for row in rows] == list(EXPECTED_HISTORY_FINGERPRINTS)
    assert {row["version"]: _row_fingerprint(row) for row in rows} == EXPECTED_HISTORY_FINGERPRINTS


def test_release_metadata_uses_the_pyproject_version_everywhere():
    """The changelog and generated release facts share one release."""
    import tomllib
    import tools.gen_docs_index_ops as docs_index

    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    declared = re.search(r"^## (\d+\.\d+\.\d+)", changelog, re.MULTILINE)
    test_count = json.loads((ROOT / "docs" / "test_count.json").read_text(encoding="utf-8"))
    guide = (ROOT / "docs" / "C_API.md").read_text(encoding="utf-8")
    assert declared is not None and declared.group(1) == version
    assert test_count["version"] == version
    assert docs_index.CAPI_FACTS["release"] == version
    fix_release = docs_index.CAPI_FACTS["fix_release"]
    assert f"**{fix_release} からは" in guide and f"{version} でも継続" in guide
    assert f"**From {fix_release}," in guide and f"and {version})" in guide
