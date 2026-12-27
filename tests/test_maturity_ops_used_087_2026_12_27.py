"""R087 MATURITY-OPS: "validated on public real data" needs a real-data example that uses the capability's ops.

The inner-diameter capability was ranked validated on real data through the coin example, which reads
real photographs but calls none of the capability's four operators.
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

G = pytest.importorskip("gen_maturity")


@pytest.fixture(scope="module")
def rows():
    return {r["id"]: r for r in G.collect()["capabilities"]}


def test_every_real_data_claim_uses_an_operator_of_its_capability(rows):
    for r in rows.values():
        if r.get("status_from_repository", r["status"]) != "validated-public-real-data":
            continue
        assert any(e["data"] == "real" and e.get("real_data_read_in_gate") and e.get("capability_ops_used")
                   for e in r["examples"]), r["id"]


def test_the_inner_diameter_capability_is_not_claimed_on_the_coin_example(rows):
    r = rows["inner-diameter-in-mm"]
    coin = [e for e in r["examples"] if e["id"] == "poc_real_coin_metrology"][0]
    assert coin["capability_ops_used"] == []
    assert r.get("status_from_repository", r["status"]) != "validated-public-real-data"
