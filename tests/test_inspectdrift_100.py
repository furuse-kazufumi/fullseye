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
    # brightness is measured on the parts: without a golden part another material would look the same
    assert r["state"] == "stop" and r["cause"] == "unknown" and s["direction"] == "up"
    assert abs(s["since"] - 150) <= 10 and s["first_stop"] >= 150
    assert "brightness" in r["can_say"][0]


def test_the_golden_part_tells_the_parts_from_the_imaging():
    rng = np.random.default_rng(4)
    b = D.drift_baseline({"score": _parts(1000, 0.02, rng)}, 2.5, golden={"score": rng.normal(1.0, 0.2, 20)})
    more = {"score": _parts(400, 0.12, rng)}
    r = D.drift_monitor(b, more, golden={"score": rng.normal(1.0, 0.2, 10)})
    assert r["cause"] == "parts" and r["since"] is not None
    r = D.drift_monitor(b, {"score": _parts(400, 0.02, rng) + 1.5}, golden={"score": rng.normal(2.5, 0.2, 10)})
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
    lambda b: D.drift_monitor(b, {"score": np.zeros(50)}, false_alarm_every=100, warn_every=1000),
    lambda b: D.drift_monitor(b, {"score": np.zeros(50)}, false_alarm_every=0),
    lambda b: D.drift_monitor(b, {"score": np.zeros(50)}, at=float("nan")),
    lambda b: D.drift_monitor(b, {"score": np.zeros(50)}, at=True),
    lambda b: D.drift_monitor(b, {"score": np.zeros(50)}, previous={"state": "stable"}),
    lambda b: D.drift_baseline({"score": np.arange(100.0), "reject_rate": np.arange(100.0)}, 1.0),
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


@pytest.mark.parametrize("draw", [
    lambda r, n: np.exp(r.normal(size=n)),
    lambda r, n: r.standard_t(3, n),
    lambda r, n: np.where(r.random(n) < 0.4, 0.0, r.exponential(1.0, n)),
], ids=["skewed", "heavy tails", "40 % exactly 0"])
def test_scores_that_are_not_normal_do_not_stop_a_good_line(draw):
    """With limits for normal values these stopped after 8 to 280 parts on average."""
    rng = np.random.default_rng(11)
    b = D.drift_baseline({"score": draw(rng, 1000)}, 8.0)
    r = D.drift_monitor(b, {"score": draw(rng, 5000)}, false_alarm_every=1e6)
    assert r["worst"] != "stop"


def test_the_asked_interval_sets_the_limits():
    rng = np.random.default_rng(12)
    b = D.drift_baseline({"score": rng.normal(size=1000)}, 2.5)
    x = {"score": rng.normal(size=20000)}
    often, seldom = (D.drift_monitor(b, x, false_alarm_every=e) for e in (300, 1000000))
    assert seldom["streams"]["score"]["limit_stop"][-1] > 1.3 * often["streams"]["score"]["limit_stop"][-1]
    starts = np.flatnonzero(np.diff((often["states"] == 2).astype(int)) == 1).size
    assert 20 <= starts <= 270 and seldom["worst"] != "stop"          # 67 expected at one in 300


def test_a_frozen_stream_is_stopped_and_named():
    rng = np.random.default_rng(13)
    b = D.drift_baseline({"score": rng.normal(size=500), "brightness": 100 + rng.normal(size=500)}, 2.5)
    br = 100 + rng.normal(size=300)
    br[200:] = 100.0                                                   # at the centre: no level moves
    r = D.drift_monitor(b, {"score": rng.normal(size=300), "brightness": br})
    assert r["streams"]["brightness"]["frozen_since"] == 200 and r["streams"]["brightness"]["first_stop"] <= 210
    assert len(r["can_say"]) >= 1
    assert any("repeats one value" in c for c in r["can_say"])


def test_a_score_that_is_often_exactly_0_is_not_frozen_at_0_but_is_at_another_value():
    rng = np.random.default_rng(21)

    def draw(n):
        return np.where(rng.random(n) < 0.7, 0.0, rng.exponential(1.0, n))
    b = D.drift_baseline({"score": draw(1000)}, 6.0)
    r = D.drift_monitor(b, {"score": draw(20000)}, false_alarm_every=1e6)
    assert r["streams"]["score"]["frozen_since"] is None              # runs of 0 up to about 25 are normal here
    x = draw(200)
    x[100:] = 0.31
    r = D.drift_monitor(b, {"score": x})
    assert r["streams"]["score"]["frozen_since"] == 100 and r["streams"]["score"]["first_stop"] <= 112


def test_a_missing_stream_is_not_passed_over():
    rng = np.random.default_rng(14)
    b = D.drift_baseline({"score": rng.normal(size=300), "focus": rng.normal(size=300)}, 2.5)
    with pytest.raises(ValueError, match="focus"):
        D.drift_monitor(b, {"score": rng.normal(size=60)})
    r = D.drift_monitor(b, {"score": rng.normal(size=60)}, allow_missing=True)
    assert r["missing"] == ["focus"] == r["audit"]["missing"] and any("focus" in c for c in r["cannot_say"])


def test_more_spread_alone_is_found():
    rng = np.random.default_rng(15)
    b = D.drift_baseline({"score": rng.normal(size=1000)}, 9.0)
    r = D.drift_monitor(b, {"score": np.concatenate([rng.normal(size=300), rng.normal(0, 2, 500)])})
    s = r["streams"]["score:spread"]
    assert s["direction"] == "up" and 300 <= s["first_stop"] <= 450


def test_small_lots_that_go_on_from_each_other_are_one_long_series():
    rng = np.random.default_rng(16)
    b = D.drift_baseline({"score": _parts(1000, 0.02, rng)}, 2.5)
    x = np.concatenate([_parts(300, 0.02, rng), _parts(700, 0.02, rng) + 1.0])
    whole = D.drift_monitor(b, {"score": x})
    r, states, begin = None, [], 0
    for i in range(0, 1000, 20):
        r = D.drift_monitor(b, {"score": x[i:i + 20]}, previous=r)
        states.append(r["states"])
        if r["worst"] == "stop" and not begin:
            begin = i + r["streams"]["score"]["since"] if r["streams"]["score"]["since"] is not None else 0
    assert np.array_equal(np.concatenate(states), whole["states"]) and whole["worst"] == "stop"
    assert abs(begin - 300) <= 20
    with pytest.raises(ValueError, match="other settings"):
        D.drift_monitor(b, {"score": x[:20]}, previous=r, window=60)


def test_the_estimate_is_contradicted_by_the_count_when_the_parts_changed():
    rng = np.random.default_rng(17)
    b = D.drift_baseline({"score": _parts(2000, 0.02, rng)}, 2.5)
    t = D.drift_monitor(b, {"score": _parts(600, 0.12, rng)}, window=400)
    assert t["threshold"]["estimate_agrees"] is False and any("counted" in c for c in t["cannot_say"])
    t = D.drift_monitor(b, {"score": 1.1 * _parts(600, 0.02, rng) + 0.5}, window=400)
    assert t["threshold"]["estimate_agrees"] is True


def test_golden_shots_too_coarse_to_exclude_the_imaging_leave_the_cause_open():
    rng = np.random.default_rng(18)
    b = D.drift_baseline({"score": rng.normal(size=1000)}, 2.5, golden={"score": rng.normal(1, 1, 20)})
    r = D.drift_monitor(b, {"score": rng.normal(0.8, 1, 500)}, golden={"score": rng.normal(1, 1, 5)})
    assert r["worst"] == "stop" and r["cause"] == "unknown" and any("more often" in c for c in r["cannot_say"])


def test_a_baseline_with_strong_autocorrelation_or_slow_swings_says_so():
    rng = np.random.default_rng(19)
    b = D.drift_baseline({"score": _ar(1000, 0.9, rng)}, 2.5)
    assert any("autocorrelation" in x for x in b["notes"]) and any("independent" in x for x in b["notes"])
    b = D.drift_baseline({"score": rng.normal(size=1000) + np.repeat([0.0, 0.8], 500)}, 2.5)
    assert len(b["notes"]) >= 1
    assert any("whole cycles" in x for x in b["notes"])


def test_the_audit_check_finds_what_a_chain_can_find_and_says_what_it_cannot():
    rng = np.random.default_rng(20)
    b = D.drift_baseline({"score": rng.normal(size=200)}, 2.5, version="\u7248 3")
    r, lines = None, []
    for i in range(5):
        r = D.drift_monitor(b, {"score": rng.normal(size=30)}, at="\u671d %d" % i, previous=r)
        lines.append(r["audit_line"])
    last = r["audit"]["hash"]
    assert D.drift_audit_check(lines, last_hash=last)["ok"]
    assert D.drift_audit_check(lines[:2] + lines[3:])["first_bad"] == 2
    assert D.drift_audit_check([lines[0], lines[2], lines[1]] + lines[3:])["first_bad"] == 1
    assert D.drift_audit_check(lines[:3] + [lines[3].replace('"n": 30', '"n": 31')] + lines[4:])["first_bad"] == 3
    cut = D.drift_audit_check(lines[:3])
    assert cut["ok"] and "cannot be told" in cut["says"]
    assert not D.drift_audit_check(lines[:3], last_hash=last)["ok"]


def test_the_fingerprint_is_of_the_values_not_of_the_machine():
    x = np.array([0.0, 1.5, -2.25])
    want = hashlib.sha256(b"5:3:score" + x.astype("<f8").tobytes()).hexdigest()
    assert D._fingerprint({"score": x}) == want == D._fingerprint({"score": np.array([-0.0, 1.5, -2.25]).astype(">f8")})
