"""inspectdrift: drift of an inspection run at a fixed threshold, autocorrelation, a golden part and an audit."""
import hashlib
import json
import os
import subprocess
import sys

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


def _two(rng, shots, shift=0.0):
    """Two reference parts: one that scores like many parts, one near the threshold of 2.5."""
    return {"score": np.array([[1.0], [2.4]]) + shift + rng.normal(0, 0.2, (2, shots))}


def test_the_golden_parts_tell_the_parts_from_the_imaging():
    rng = np.random.default_rng(4)
    b = D.drift_baseline({"score": _parts(1000, 0.02, rng)}, 2.5, golden=_two(rng, 20))
    more = {"score": _parts(400, 0.12, rng)}
    r = D.drift_monitor(b, more, golden=_two(rng, 10))
    assert r["cause"] == "parts" and r["since"] is not None and len(r["golden"]["score"]["parts"]) == 2
    r = D.drift_monitor(b, {"score": _parts(400, 0.02, rng) + 1.5}, golden=_two(rng, 10, 1.5))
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


# ---- 1.3.8: one answer however the calls are cut, causes only where the golden shots reach, calibration ---------------
def _same(whole, last, at):
    """What a call says about the series: the same whether it saw all of it or only the parts from *at* on."""
    assert last["state"] == whole["state"] and last["cause"] == whole["cause"]
    assert last["cannot_say"] == whole["cannot_say"] and last["audit"]["streams_alarmed"] == whole["audit"][
        "streams_alarmed"]
    assert (last["since"] is None) == (whole["since"] is None)
    assert whole["since"] is None or last["since"] + at == whole["since"]
    assert len(whole["streams"]) == 5 and len(whole["threshold"]) >= 9
    for k, w in whole["streams"].items():
        v = last["streams"][k]
        assert (v["state"], v["direction"]) == (w["state"], w["direction"]), k
        for q in ("since", "frozen_since"):
            assert (None if v[q] is None else v[q] + at) == w[q], (k, q)
    for k, w in whole["threshold"].items():
        v = last["threshold"][k]
        assert v == w or (w != w and v != v), k


def _chunked(b, x, cuts, whole, **kw):
    prev, states, firsts, edges = None, [], {}, [0, *cuts, x["score"].size]
    for lo, hi in zip(edges[:-1], edges[1:]):
        prev = D.drift_monitor(b, {k: v[lo:hi] for k, v in x.items()}, previous=prev, **kw)
        states.append(prev["states"])
        for k, v in prev["streams"].items():
            for q in ("first_drifting", "first_stop"):
                if v[q] is not None:
                    firsts.setdefault((k, q), v[q] + lo)
    assert np.array_equal(np.concatenate(states), whole["states"])
    assert len(whole["streams"]) == 5
    for k, v in whole["streams"].items():
        for q in ("first_drifting", "first_stop"):
            assert firsts.get((k, q)) == v[q], (k, q)
    return prev, edges[-2]


def _histories(rng):
    """Six lines: unchanged, a step, a change that went away again, two changes far apart, frozen, more rejects."""
    n = 3000
    out = []
    for kind in range(6):
        x, br = _parts(n, 0.02, rng), 100 + rng.normal(size=n)
        if kind == 1:
            x[1900:] += 1.0
        if kind == 2:
            x[300:420] += 2.0
        if kind == 3:
            x[200:300] += 2.0
            br[2300:2500] -= 2.0
        if kind == 4:
            br[2500:2600] = br[2500]
        if kind == 5:
            x[2000:] = _parts(n - 2000, 0.15, rng)
        out.append({"score": x, "brightness": br})
    return out


def test_the_answer_does_not_depend_on_where_the_calls_are_cut():
    rng = np.random.default_rng(138)
    b = D.drift_baseline({"score": _parts(1000, 0.02, rng), "brightness": 100 + rng.normal(size=1000)}, 2.5,
                         golden=_two(rng, 20), defect_scores=rng.normal(4, 1, 200))
    gold = _two(rng, 10)
    seen, done = set(), 0
    for x in _histories(rng):
        whole = D.drift_monitor(b, x, golden=gold)
        seen.add((whole["cause"], whole["state"], whole["worst"]))
        for i in range(40):
            cuts = np.sort(rng.choice(np.arange(1, 3000), int(rng.integers(1, 25)), replace=False)).tolist()
            last, at = _chunked(b, x, cuts, whole, golden=gold)
            _same(whole, last, at)
            done += 1
    assert done == 240 and {c for c, _, _ in seen} >= {"none", "parts", "unknown"}


def test_going_on_after_a_restart_from_plain_text_and_in_another_process():
    rng = np.random.default_rng(139)
    base = _parts(400, 0.05, rng)
    x = np.concatenate([_parts(700, 0.05, rng), _parts(300, 0.05, rng) + 1.2])
    b = D.drift_baseline({"score": base}, 2.5)
    whole = D.drift_monitor(b, {"score": x})
    first = D.drift_monitor(b, {"score": x[:830]})
    kept = json.dumps({"carry": first["carry"], "audit": first["audit"]})
    code = ("import json, sys, inspectdrift as D\nq = json.load(sys.stdin)\n"
            "b = D.drift_baseline({'score': q['base']}, 2.5)\n"
            "r = D.drift_monitor(b, {'score': q['x']}, previous=q['kept'])\n"
            "print(json.dumps([r['states'].tolist(), r['since'], r['cause'], r['threshold']['reject_rate_recent'], "
            "r['threshold']['reject_rate_if_imaging_moved']]))")
    root = os.path.dirname(os.path.abspath(D.__file__))
    run = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=120,
                         input=json.dumps({"base": base.tolist(), "x": x[830:].tolist(), "kept": json.loads(kept)}))
    assert run.returncode == 0, run.stderr
    states, since, cause, counted, est = json.loads(run.stdout.splitlines()[-1])
    assert states == whole["states"][830:].tolist() and since + 830 == whole["since"] and cause == whole["cause"]
    assert [counted, est] == [whole["threshold"][k] for k in ("reject_rate_recent", "reject_rate_if_imaging_moved")]


def test_the_recent_rejects_are_counted_over_the_calls():
    rng = np.random.default_rng(140)
    b = D.drift_baseline({"score": rng.normal(size=1000)}, 0.25)
    x, r = rng.normal(size=240), None
    for i in range(0, 240, 6):
        r = D.drift_monitor(b, {"score": x[i:i + 6]}, previous=r)
    assert r["threshold"]["n_recent"] == 50
    assert r["threshold"]["reject_rate_recent"] == sum(v >= 0.25 for v in x[-50:]) / 50


@pytest.mark.parametrize("other", [{"threshold": 0.5}, {"version": "B"}])
def test_a_history_is_not_carried_over_to_another_threshold_or_version(other):
    rng = np.random.default_rng(141)
    s = {"score": rng.normal(size=500)}
    old = {"threshold": 0.25, "version": "A"}
    r = D.drift_monitor(D.drift_baseline(s, **old), {"score": rng.normal(size=60)})
    b = D.drift_baseline(s, **dict(old, **other))
    with pytest.raises(ValueError, match="another " + next(iter(other))):
        D.drift_monitor(b, {"score": [0.75]}, previous=r)
    fresh = D.drift_monitor(b, {"score": [0.75]}, audit_prev=r["audit"]["hash"])
    assert D.drift_audit_check([r["audit_line"], fresh["audit_line"]])["ok"]
    again = D.drift_baseline(s, **old, golden={"score": rng.normal(1, 0.1, 10)})     # golden shots added: same history
    assert D.drift_monitor(again, {"score": [0.75]}, previous=r)["audit"]["continued"]


def _restless(n, rng):
    """Signs independent, sizes in calm and restless stretches."""
    return rng.choice([-1.0, 1.0], n) * np.exp(0.5 * _ar(n, 0.8, rng))


def test_no_earlier_call_changes_an_answer():
    rng = np.random.default_rng(142)
    s, x = {"score": _restless(1000, rng)}, {"score": 1.5 * _restless(600, rng)}
    calls = [dict(), dict(autocorrelation=False), dict(lam=0.3), dict(window=80), dict(threshold=2.0),
             dict(false_alarm_every=1000)]

    def ask(kw):
        kw = dict(kw)
        r = D.drift_monitor(D.drift_baseline(s, kw.pop("threshold", 100.0)), x, **kw)
        return [r["audit"]["hash"]] + [v["limit_stop"].tolist() for v in r["streams"].values() if "limit_stop" in v] + [
            r["streams"]["reject_rate"]["count_stop"]]
    fresh = []
    for kw in calls:
        D._SIM.clear()
        fresh.append(ask(kw))
    assert fresh[0][1:] != fresh[1][1:]
    D._SIM.clear()
    for order in (range(6), reversed(range(6))):
        for i in order:
            assert ask(calls[i]) == fresh[i], calls[i]


def test_calm_and_restless_stretches_of_an_unchanged_line_do_not_stop_it():
    """Before 1.3.8 every one of these stopped, after about 130 parts, although the promise is one in 100 000."""
    rng = np.random.default_rng(143)
    stopped = 0
    for _ in range(10):
        b = D.drift_baseline({"score": _restless(1000, rng)}, 100.0)
        stopped += D.drift_monitor(b, {"score": _restless(1000, rng)})["worst"] == "stop"
    assert stopped <= 1
    x = np.concatenate([_restless(300, rng), 3 * _restless(700, rng)])
    assert D.drift_monitor(b, {"score": x})["worst"] == "stop"


@pytest.mark.parametrize("lam", [0.9, 1.0])
def test_hardly_any_memory_neither_crashes_nor_breaks_the_promise(lam):
    rng = np.random.default_rng(144)
    b = D.drift_baseline({"score": rng.permutation(np.repeat([0.0, 1.0], 500))}, 0.5)
    r = D.drift_monitor(b, {"score": rng.integers(0, 2, 100).astype(float)}, lam=lam)
    assert r["states"].shape == (100,) and r["worst"] == "stable"
    r = D.drift_monitor(b, {"score": np.ones(100)}, lam=lam)            # the other charts still watch
    assert r["worst"] == "stop" and r["streams"]["score"]["frozen_since"] == 0
    b = D.drift_baseline({"score": rng.normal(size=1000)}, 9.0)
    r = D.drift_monitor(b, {"score": rng.normal(size=20000)}, lam=lam)
    assert r["worst"] != "stop" and (lam < 1 or any("smaller lam" in q for q in r["notes"]))


def test_a_gain_about_the_golden_score_is_not_called_a_change_of_the_parts():
    rng = np.random.default_rng(145)
    said = []
    for _ in range(10):
        s, g = rng.normal(3, 1, 1000), 1 + rng.normal(0, 0.005, 40)
        b = D.drift_baseline({"score": s}, 3.0, golden={"score": g})
        r = D.drift_monitor(b, {"score": 1 + 2 * (s - 1)}, golden={"score": 1 + 2 * (g - 1)}, window=1000)
        said.append((r["worst"], r["cause"]))
    assert said == [("stop", "unknown")] * 10
    two = np.array([[1.0], [2.9]]) + rng.normal(0, 0.05, (2, 20))
    b = D.drift_baseline({"score": s}, 3.0, golden={"score": two})
    assert D.drift_monitor(b, {"score": 1 + 2 * (s - 1)}, golden={"score": 1 + 2 * (two - 1)})["cause"] == "imaging"


def test_a_golden_brightness_alone_says_nothing_about_the_threshold():
    rng = np.random.default_rng(146)
    s, g = rng.normal(3, 1, 1000), 1 + rng.normal(0, 0.005, 40)
    b = D.drift_baseline({"score": s}, 3.0, golden={"brightness": g})
    r = D.drift_monitor(b, {"score": s}, golden={"brightness": g + 0.1})
    assert r["state"] == "stable" and r["golden"]["brightness"]["moved"]
    assert len(r["can_say"]) >= 1 and len(r["cannot_say"]) >= 1
    assert not any("threshold" in c for c in r["can_say"]) and any("threshold" in c for c in r["cannot_say"])
    r = D.drift_monitor(b, {"score": s + 1}, golden={"brightness": g + 0.1})          # the scores moved: by what?
    assert r["worst"] == "stop" and r["cause"] == "unknown"


def test_an_imaging_change_that_is_over_is_not_blamed_on_the_parts():
    rng = np.random.default_rng(147)
    b = D.drift_baseline({"score": _parts(1000, 0.02, rng)}, 2.5, golden=_two(rng, 20))
    x = _parts(600, 0.02, rng)
    x[100:250] += 2.0
    r = D.drift_monitor(b, {"score": x}, golden=_two(rng, 10))
    assert r["worst"] == "stop" and r["cause"] == "unknown" and any("is over" in q for q in r["notes"])


def test_a_score_frozen_by_the_camera_is_not_a_change_of_the_parts():
    rng = np.random.default_rng(148)
    b = D.drift_baseline({"score": _parts(1000, 0.02, rng)}, 2.5, golden=_two(rng, 20))
    x = _parts(400, 0.02, rng)
    x[100:] = 2.0
    r = D.drift_monitor(b, {"score": x}, golden=_two(rng, 10))
    assert r["streams"]["score"]["frozen_since"] == 100 and r["cause"] == "unknown"


def test_a_constant_stream_beside_the_score_does_not_stop_the_monitor():
    rng = np.random.default_rng(149)
    s, flat = rng.normal(size=1000), np.full(1000, 100.0)
    b = D.drift_baseline({"score": s, "brightness": flat}, 3.0, golden={"score": 1 + rng.normal(0, 0.1, 10),
                                                                        "brightness": np.full(10, 90.0)})
    assert len(b["notes"]) >= 1
    assert any("brightness" in q for q in b["notes"])
    alone = D.drift_baseline({"score": s}, 3.0)
    x = np.concatenate([rng.normal(size=200), rng.normal(1.5, 1, 200)])
    r = D.drift_monitor(b, {"score": x, "brightness": flat[:400]},
                        golden={"score": 1 + rng.normal(0, 0.1, 10), "brightness": np.full(10, 90.0)})
    assert np.array_equal(r["states"], D.drift_monitor(alone, {"score": x})["states"]) and r["worst"] == "stop"
    assert r["streams"]["brightness"]["state"] is None and r["golden"]["brightness"]["moved"] is None
    assert len(r["cannot_say"]) >= 1
    assert any("brightness" in q and "not watched" in q for q in r["cannot_say"])
    more = D.drift_monitor(b, {"score": x[:50], "brightness": flat[:50]}, previous=r)
    assert more["audit"]["continued"]
