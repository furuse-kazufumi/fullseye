"""inspectdrift: drift of an inspection run at a fixed threshold, autocorrelation, a golden part and an audit."""
import hashlib
import json

import numpy as np
import pytest

import inspectdrift as D


def _ar(n, phi, rng):
    e = rng.normal(size=n)
    x = np.empty(n)
    x[0] = e[0]
    for i in range(1, n):
        x[i] = phi * x[i - 1] + np.sqrt(1 - phi * phi) * e[i]
    return x


def _parts(n, rate, rng):
    d = rng.random(n) < rate
    return np.where(d, rng.normal(4, 1, n), rng.normal(0, 1, n))


def test_a_stable_line_stays_stable():
    rng = np.random.default_rng(1)
    b = D.drift_baseline({"score": _ar(500, 0.3, rng), "brightness": 100 + rng.normal(0, 1, 500)}, 2.5)
    r = D.drift_monitor(b, {"score": _ar(400, 0.3, rng), "brightness": 100 + rng.normal(0, 1, 400)})
    assert r["state"] == "stable" and r["since"] is None and r["cause"] == "none"


def test_autocorrelated_values_need_wider_limits():
    rng = np.random.default_rng(2)
    b = D.drift_baseline({"score": _ar(500, 0.8, rng)}, 2.5)
    x = {"score": _ar(1000, 0.8, rng)}
    assert D.drift_monitor(b, x)["streams"]["score"]["first_stop"] is None
    assert D.drift_monitor(b, x, autocorrelation=False)["streams"]["score"]["first_stop"] is not None


def test_a_brightness_step_points_at_the_imaging_and_since_when():
    rng = np.random.default_rng(3)
    b = D.drift_baseline({"score": _parts(800, 0.02, rng), "brightness": 100 + rng.normal(0, 1, 800)}, 2.5)
    br = 100 + rng.normal(0, 1, 400)
    br[150:] += 2.0
    r = D.drift_monitor(b, {"score": _parts(400, 0.02, rng), "brightness": br})
    s = r["streams"]["brightness"]
    assert r["state"] == "stop" and r["cause"] == "imaging" and s["direction"] == "up"
    assert abs(s["since"] - 150) <= 10 and s["first_stop"] >= 150
    assert "brightness" in r["can_say"][0]


def test_the_golden_part_tells_the_parts_from_the_imaging():
    rng = np.random.default_rng(4)
    b = D.drift_baseline({"score": _parts(1000, 0.02, rng)}, 2.5, golden={"score": rng.normal(1.0, 0.2, 20)})
    more = {"score": _parts(400, 0.12, rng)}
    r = D.drift_monitor(b, more, golden={"score": rng.normal(1.0, 0.2, 10)})
    assert r["cause"] == "parts" and r["since"] is not None
    r = D.drift_monitor(b, {"score": _parts(400, 0.02, rng) + 1.5}, golden={"score": rng.normal(1.5, 0.2, 10)})
    assert r["cause"] == "imaging" and r["golden"]["score"]["moved"]
    r = D.drift_monitor(b, more)
    assert r["cause"] == "unknown" and any("golden" in c for c in r["cannot_say"])


def test_what_the_threshold_now_does_when_the_imaging_moved():
    rng = np.random.default_rng(5)
    b = D.drift_baseline({"score": _parts(4000, 0.02, rng)}, 2.5, defect_scores=rng.normal(4, 1, 400))
    r = D.drift_monitor(b, {"score": 1.1 * _parts(1000, 0.02, rng) + 0.5}, window=1000)
    big = 1.1 * _parts(200000, 0.02, rng) + 0.5
    t = r["threshold"]
    assert abs(t["reject_rate_if_imaging_moved"] - float((big >= 2.5).mean())) < 0.012
    assert t["reject_rate_baseline"] < t["reject_rate_if_imaging_moved"]
    assert t["miss_rate_if_imaging_moved"] < t["miss_rate_baseline"] and "assumption" in t


def test_more_rejects_raise_the_reject_rate_stream():
    rng = np.random.default_rng(6)
    b = D.drift_baseline({"score": _parts(1000, 0.02, rng)}, 2.5)
    r = D.drift_monitor(b, {"score": _parts(300, 0.15, rng)})
    assert r["streams"]["reject_rate"]["first_stop"] is not None


def test_the_audit_lines_chain():
    rng = np.random.default_rng(7)
    b = D.drift_baseline({"score": _ar(200, 0.0, rng)}, 2.5, version="model 3")
    x = {"score": _ar(100, 0.0, rng)}
    r1 = D.drift_monitor(b, x, at="batch 1", audit_prev="")
    r2 = D.drift_monitor(b, {"score": x["score"] + 0.01}, at="batch 2", audit_prev=r1["audit"]["hash"])
    for r in (r1, r2):
        rec = json.loads(r["audit_line"])
        h = rec.pop("hash")
        assert h == hashlib.sha256(json.dumps(rec, sort_keys=True, ensure_ascii=True).encode("ascii")).hexdigest()
        assert rec["version"] == "model 3" and rec["threshold"] == 2.5
    assert json.loads(r2["audit_line"])["prev"] == r1["audit"]["hash"]
    assert r1["audit"]["input_sha256"] != r2["audit"]["input_sha256"]


@pytest.mark.parametrize("call", [
    lambda b: D.drift_monitor(b, {"focus": np.zeros(50)}),
    lambda b: D.drift_monitor(b, {"score": np.zeros(50), "other": np.zeros(50)}),
    lambda b: D.drift_monitor(b, {"score": np.array([0.0, np.nan] * 10)}),
    lambda b: D.drift_monitor(b, {"score": np.zeros(50)}, warn=4.0, stop=3.0),
    lambda b: D.drift_monitor(b, {"score": np.zeros(50)}, lam=0.0),
    lambda b: D.drift_monitor(b, {"score": np.zeros(50)}, golden={"score": np.zeros(10)}),
    lambda b: D.drift_monitor({"kind": "x"}, {"score": np.zeros(50)}),
    lambda b: D.drift_baseline({"score": np.zeros(10)}, 1.0),
    lambda b: D.drift_baseline({"score": np.zeros(100)}, 1.0),
    lambda b: D.drift_baseline({"brightness": np.ones(100)}, 1.0),
    lambda b: D.drift_baseline({"score": np.arange(100.0), "focus": np.arange(50.0)}, 1.0),
])
def test_refusals(call):
    rng = np.random.default_rng(8)
    b = D.drift_baseline({"score": rng.normal(size=200)}, 2.0)
    with pytest.raises(ValueError):
        call(b)
