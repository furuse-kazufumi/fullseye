import json
import math
import os
import subprocess
import sys
import threading
import time

import numpy as np
import pytest

import fullseye_time as times
from _view_desk import ai, desk, empty_clipboard  # noqa: F401
from _view_time import made


@pytest.fixture(scope="module")
def picture():
    return np.random.default_rng(1).random((96, 128))


# ---- numbers ------------------------------------------------------------------ #
@pytest.mark.parametrize("text, ms", [("20ms", 20), ("0.02 s", 20), ("800us", 0.8), ("800 µs", 0.8), ("2min", 120000), ("1.5S", 1500)])
def test_a_limit_with_its_unit(text, ms):
    assert times.parse_limit(text) == pytest.approx(ms)


@pytest.mark.parametrize("text", ["20", "", "ms", "-3ms", "0ms", "nanms", "1e999s", "20 px", None and "x"])
def test_a_limit_that_is_no_time_is_refused_with_an_example(text):
    if text is None:
        assert times.parse_limit(None) is None
    else:
        with pytest.raises(ValueError, match="20ms"):
            times.parse_limit(text)


@pytest.mark.parametrize("ms, text", [(12.4, "12.4 ms"), (0.482, "0.482 ms"), (0.00821, "8.21 µs"), (1240, "1.24 s"), (125000, "2 min 5 s"),
                                      (99.96, "100 ms"), (999.6, "1.00 s"), (0, "0 ms"), (None, "-"), (math.nan, "-"), (math.inf, "-"),
                                      (59_990, "1 min 0 s"), (7.2e6, "2 h 0 min")])
def test_times_have_three_digits_and_a_unit(ms, text):
    assert times.text_ms(ms) == text


def test_statistics_agree_with_numpy():
    values = list(np.random.default_rng(3).gamma(4, 3, 777))
    s = times.stats(values)
    assert (s["median"], s["q1"], s["q3"]) == pytest.approx(tuple(np.percentile(values, (50, 25, 75))))
    assert (s["min"], s["mean"], s["max"]) == pytest.approx((min(values), np.mean(values), max(values)))
    assert s["p99"] == np.percentile(values, 99, method="inverted_cdf")
    assert s["jitter"] == pytest.approx(np.abs(np.diff(values)).mean())


def test_many_values_give_the_same_numbers_as_few():
    values = list(np.random.default_rng(5).gamma(4, 3, 20_000)) + [math.nan, -1.0]
    fast, exact = times.stats(values), times._stats_of_many(np.array(values[:-2]))
    assert fast == exact and fast["runs"] == 20_000
    assert times.judge(values, fast["p99"])["pass"] and not times.judge(values, fast["p99"] * 0.999)["pass"]
    old, times._many = times._many, lambda _values: None
    try:
        slow = times.stats(values)
    finally:
        times._many = old
    assert fast == pytest.approx(slow, rel=1e-12)


def test_values_that_are_no_times_are_left_out():
    assert times.stats([math.nan, -1, None, "x", math.inf, 5.0])["runs"] == 1
    assert times.stats([]) is None and times.stats([math.nan]) is None
    assert times.stats([1e308, 1e308])["mean"] == pytest.approx(1e308)


def test_pass_needs_99_percent_of_the_runs():
    assert times.judge([1.0] * 99 + [50.0], 20)["pass"] is True
    assert times.judge([1.0] * 98 + [50.0] * 2, 20) == {"ms": 20, "pass": False, "over": 2, "runs": 100, "of": "compute", "rule": "p99", "value": 50.0}
    assert times.judge([1.0] * 7 + [50.0], 20)["pass"] is False   # few runs: every one counts
    assert times.judge([], 20) is None


@pytest.mark.parametrize("count", [200, 20_000])
def test_one_run_over_the_limit_can_be_enough_to_fail(count):
    np.zeros(1)                                                  # many values go the way through NumPy
    values = [10.0] * (count - 1) + [25.0]
    kept, once = times.judge(values, 20), times.judge(values, 20, rule="every")
    assert kept["pass"] and kept["value"] == 10.0 and kept["over"] == 1
    assert not once["pass"] and once["value"] == 25.0 and once["over"] == 1
    assert "pass (99 % of the runs must keep it, p99 10.0 ms, 1 of" in times.limit_text(kept)
    assert "FAIL (every run must keep it, longest 25.0 ms, 1 of" in times.limit_text(once)
    with pytest.raises(ValueError, match="p99"):
        times.judge(values, 20, rule="sometimes")


def test_a_saved_report_is_judged_anew(tmp_path):
    cycles = times.Cycles(limit="20ms", rule="every")
    for at in range(201):
        cycles.tick(at * 10_000_000 + (12_000_000 if at == 200 else 0))
    path = str(tmp_path / "live.timing.json")
    cycles.report().save(path)
    assert not times.wire(cycles)["limit"]["pass"]
    limits = [times.pack(path, **o)["meta"]["now"]["data"]["limit"] for o in ({}, {"rule": "p99"}, {"limit": "9ms"}, {"limit": "30ms"})]
    assert [one["pass"] for one in limits] == [False, True, False, True] and limits[2]["rule"] == "every"


# ---- the clock ---------------------------------------------------------------- #
def test_the_parts_are_told_apart():
    clock = times.Clock()
    for kind, seconds in (("load", 0.01), ("read", 0.02), ("compute", 0.03), ("write", 0.015), ("display", 0.025)):
        with clock.step(kind, kind):
            time.sleep(seconds)
    time.sleep(0.02)
    phases = clock.report(first=True).data["phases"]
    for kind, seconds in (("load", 10), ("read", 20), ("compute", 30), ("write", 15), ("display", 25), ("other", 20)):
        assert seconds <= phases[kind] < seconds + 12, kind
    assert phases["whole"] == pytest.approx(sum(v for k, v in phases.items() if k != "whole"), abs=0.01)


def test_one_cold_run_is_never_the_speed():
    clock = times.Clock()
    with clock.step("median"):
        time.sleep(0.002)
    report = clock.report(picture=((10, 10), "uint8"), first=True)
    assert report.data["compute"]["median"] is None and report.data["compute"]["runs"] == 0 and report.data["compute"]["first"] > 2
    assert report.data["megapixels_per_second"] is None
    assert "cold" in report.line() and "median 2" not in report.line()
    assert report.wire()["first"] is True


def test_the_first_run_is_cold_and_the_next_one_is_not():
    def once(size):
        clock = times.Clock()
        with clock.step("only-in-this-test"):
            pass
        return clock.report(picture=((size, 7), "uint8")).data["compute"]
    assert once(5)["median"] is None
    assert once(5)["median"] is not None and once(5)["first"] is None
    assert once(6)["median"] is None                             # another size: other tables, other caches


def test_the_first_run_does_not_touch_the_median():
    compute = made(runs=8, cold=5000).data["compute"]
    assert compute["runs"] == 7 and compute["first"] > 5000 and compute["max"] < 90


def test_shares_and_the_slowest_step():
    steps = made().data["steps"]
    assert [s["slowest"] for s in steps] == [False, True, False]
    assert sum(s["share"] for s in steps) == pytest.approx(1) and steps[1]["share"] == pytest.approx(0.8)


def test_a_step_in_a_step_counts_once():
    clock = times.Clock()
    with clock.step("outer"):
        with clock.step("inner"):
            time.sleep(0.01)
    data = clock.report(first=True).data
    assert [s["name"] for s in data["steps"]] == ["outer"] and data["compute"]["first"] < 15


def test_steps_in_threads_overlap_and_the_whole_is_not_their_sum():
    clock = times.Clock()

    def work():
        with clock.step("wait"):
            time.sleep(0.05)
    threads = [threading.Thread(target=work) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    report = clock.report(first=True)
    assert 50 <= report.data["compute"]["first"] < 120 and len(report.data["steps"]) == 4 and report.trace["lanes"] == 4
    assert len(report.data["steps"]) == 4
    assert all((s["computing"] or 0) < 0.3 for s in report.data["steps"])            # they have waited, not computed


def test_waiting_and_computing():
    clock = times.Clock()
    with clock.step("busy"):
        end = time.process_time() + 12 * max(0.004, times.CPU_TICK_MS / 1000)
        while time.process_time() < end:
            pass
    with clock.step("sleep"):
        time.sleep(12 * max(0.004, times.CPU_TICK_MS / 1000))
    busy, sleep = clock.report(first=True).data["steps"]
    assert busy["computing"] > 0.4 and sleep["computing"] < 0.2


def test_start_of_the_process():
    code = ("import time; time.sleep(0.2); import fullseye_time as t; c = t.Clock.of_process(); r = c.report(); "
            "print(r.data['phases']['whole'], r.data['phases'].get('start'))")
    begin = time.perf_counter()
    whole, start = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.split()
    waited = (time.perf_counter() - begin) * 1000
    if start != "None":
        assert 190 < float(start) <= float(whole) < waited + 15


def test_an_error_in_a_step_goes_on_to_the_caller_and_the_time_is_kept():
    clock = times.Clock()
    with pytest.raises(ZeroDivisionError):
        with clock.step("bad"):
            raise ZeroDivisionError
    assert clock.report(first=True).data["steps"][0]["name"] == "bad"


# ---- repeats ------------------------------------------------------------------ #
def test_repeats_until_seven_runs_and_the_time():
    count = []

    def run(clock):
        count.append(clock.run)
        with clock.step("x"):
            time.sleep(0.001)
        return 5
    clock, first, notes = times.measure(run, seconds=0.05)
    assert first == 5 and not notes and count == list(range(len(count))) and len(count) >= 8
    assert sum(s[3] - s[2] for s in clock.spans if s[7]) / 1e6 >= 30
    clock, _first, notes = times.measure(run, seconds=0.0)
    assert clock.report(first=True).data["compute"]["runs"] == 7


def test_long_work_stops_at_the_budget_and_says_so():
    def run(clock):
        with clock.step("x"):
            time.sleep(0.02)
    clock, _first, notes = times.measure(run, seconds=0.01, budget=0.03)
    assert clock.run < 7 and "repeats" in notes[0]


def test_a_result_that_changes_from_run_to_run_is_told():
    def run(clock):
        with clock.step("noise"):
            return np.random.random(3)
    assert "not give the same" in times.measure(run, seconds=0, runs=1)[2][0]


def test_remaining_time_only_when_it_can_be_known():
    progress = times.Progress(10)
    assert progress.left() is None
    progress.done, progress.spent = 2, 1.0
    assert progress.left() is None
    progress.done, progress.spent = 5, 1.0
    assert progress.left() == pytest.approx(1.0)
    assert times.Progress().left() is None
    known = times.Progress(expected=[1.0, 2.0, 3.0])
    known.done = 1
    assert known.left(in_step=0.5) == pytest.approx(4.5)


def test_long_work_is_told_with_its_step_and_ends():
    told, clock = [], times.Clock()
    with times.Watch(clock, told.append, of=2, after=0.02, every=0.01):
        for name in ("first", "second"):
            with clock.step(name):
                time.sleep(0.08)
    assert [f.get("step") for f in told if "elapsed" in f and "step" in f] == ["first", "second"]
    assert told[0]["of"] == 2 and "left" not in told[0] and told[-1] == {"done": True}


def test_short_work_tells_nobody():
    told, clock = [], times.Clock()
    with times.Watch(clock, told.append, after=0.5):
        pass
    assert told == []


# ---- live --------------------------------------------------------------------- #
def test_cycles():
    cycles = times.Cycles(keep=100, limit="25ms")
    for number in range(151):
        cycles.tick(number * 20_000_000 + (3_000_000 if number % 2 else 0))
    n = cycles.numbers()
    assert (n["min"], n["max"]) == (17, 23) and n["mean"] == pytest.approx(20) and n["jitter"] == pytest.approx(6)
    assert n["pictures_per_second"] == pytest.approx(50) and n["runs"] == 100 and n["total"] == 150
    assert cycles.report().data["limit"]["pass"] and "50 pictures/s" in cycles.report().line()


def test_cycles_before_the_first_picture():
    assert times.Cycles().numbers() is None and times.wire(times.Cycles()) is None


# ---- JSON, console, two runs ---------------------------------------------------- #
def test_json_and_back(tmp_path):
    report = made(limit=20)
    path = tmp_path / "a.timing.json"
    report.save(path)
    again = times.Report.load(path)
    assert again.line() == report.line() and again.as_dict(True) == report.as_dict(True)
    assert "NaN" not in path.read_text("utf-8")


@pytest.mark.parametrize("text", ["", "{", "[]", '{"a": 1}', '{"fullseye_timing": 1}', '{"fullseye_timing": 1, "compute": 5}',
                                  '{"fullseye_timing": 1, "compute": {}, "steps": [3]}', '{"fullseye_timing": 99}',
                                  '{"fullseye_timing": 1, "compute": {}, "trace": {"start": [1], "names": []}}'])
def test_a_damaged_file_gives_one_sentence(tmp_path, text):
    path = tmp_path / "bad.timing.json"
    path.write_text(text, "utf-8")
    with pytest.raises(ValueError, match="bad.timing.json"):
        times.Report.load(path)


def test_one_short_line():
    line = made(limit=20).line()
    assert "\n" not in line and len(line) < 260
    for part in ("compute median 78.0 ms", "7 runs", "first 175 ms", "slowest median 80 %", "640 x 480 uint8", "MP/s", "cpu", "limit 20 ms: FAIL (every run must keep it, longest 80.2 ms, 7 of 7 over)"):
        assert part in line


def test_two_runs():
    before, now = made(), made(steps=(("gaussian", 10.0), ("median", 20.0), ("otsu", 5.0)))
    result = times.compare(before, now)
    assert result["verdict"] == "faster" and result["ratio"] == pytest.approx(75 / 35, rel=1e-3)
    assert [s["verdict"] for s in result["steps"]] == ["same", "faster", "same"]
    assert times.compare(now, before)["verdict"] == "slower"
    assert times.compare(before, before)["sentence"] == "no clear difference to before"


def test_too_few_runs_are_not_compared():
    assert times.compare(made(runs=1), made())["verdict"] == "unknown"
    assert "too few" in times.compare(made(runs=4), made(runs=4))["sentence"]


def test_different_conditions_are_told():
    other = made()
    other.data["picture"] = times._size(((10, 10), "float64"))
    assert times.compare(made(), other)["differs"] == ["picture size", "data type"]


# ---- off, identical, cheap -------------------------------------------------------- #
def test_off_by_option_and_by_variable(monkeypatch):
    assert times.clock(False) is times.NOTHING and isinstance(times.clock(True), times.Clock)
    monkeypatch.setenv("FULLSEYE_TIME", "off")
    clock = times.clock()
    with clock.step("x"):
        pass
    assert not clock and clock.spans == ()


STAGES = [[("gaussian", 0.3, 0.5), ("median", 0.1, 0.5), ("otsu", 0.5, 0.5)], [("sobel_amp", 0.5, 0.5), ("gaussian", 0.7, 0.5)],
          [("gaussian", 0.2, 0.5), ("otsu", 0.5, 0.5), ("count_obj", 0.5, 0.5)]]


@pytest.mark.parametrize("stages", STAGES)
def test_results_are_the_same_bit_by_bit(picture, stages):
    import api
    before = picture.copy()
    plain = api.run_pipeline(picture, stages, on_error="raise")
    timed = times.run_steps(picture, stages, times.Clock())
    off = times.run_steps(picture, stages, times.NOTHING)
    assert times.same(plain, timed) and times.same(plain, off) and times.same(before, picture)


def test_a_wrong_pipeline_is_refused_as_without_times(picture):
    import api
    for stages in (["no_such_op"], ["count_obj", "gaussian"]):
        errors = []
        for call in (lambda: api.run_pipeline(picture, stages, on_error="raise"), lambda: times.run_steps(picture, stages, times.Clock())):
            with pytest.raises(Exception) as caught:
                call()
            errors.append((caught.type, str(caught.value)))
        assert errors[0] == errors[1]


def test_overhead_below_a_tenth_of_a_millisecond():
    clock, costs = times.Clock(), []
    for _ in range(3000):
        begin = time.perf_counter_ns()
        with clock.step("x"):
            pass
        costs.append(time.perf_counter_ns() - begin)
    assert np.median(costs) < 100_000 and np.percentile(costs, 99) < 100_000


def test_the_measuring_part_loads_neither_qt_nor_numpy():
    code = "import sys, fullseye_time; print([m for m in ('PySide6', 'numpy', 'cv2') if m in sys.modules])"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip() == "[]"


# ---- words ------------------------------------------------------------------------ #
def test_every_word_has_seven_languages_and_the_same_places():
    from fullseye_time_words import LANGUAGES, REVIEWED, WORDS, tr
    assert REVIEWED == () and LANGUAGES == ("en", "ja", "zh", "tw", "ko", "de", "fr")
    for word, others in WORDS.items():
        assert len(others) == 6 and all(others), word
        assert {w.replace("%%", "").count("%s") for w in others} == {word.replace("%%", "").count("%s")}, word
    assert tr("Copy table", "de") == "Tabelle kopieren" and tr("Copy table", "hi") == tr("Copy table") == "Copy table"


def test_every_word_that_is_asked_for_is_in_the_table():
    import re

    HERE = os.path.dirname(times.__file__)
    from fullseye_time_words import WORDS
    for name in ("fullseye_time_pane.py", "fullseye_time_widget.py"):
        with open(os.path.join(HERE, name), encoding="utf-8") as file:
            asked = re.findall(r'\btr\("([^"]+)"(?: if [^)]*? else "([^"]+)")?\)', file.read())
        assert len(asked) >= 3, name
        for word in filter(None, (w for pair in asked for w in pair)):
            assert word in WORDS or word == "%%s × %s than before", word


# ---- the command and the MCP server --------------------------------------------------- #
@pytest.fixture(scope="module")
def plate(tmp_path_factory):
    from PIL import Image
    path = tmp_path_factory.mktemp("in") / "plate.png"
    Image.fromarray((np.random.default_rng(2).random((60, 80)) * 255).astype(np.uint8)).save(path)
    return str(path)


def command(*words, **env):
    return subprocess.run([sys.executable, "-m", "imgevolve", *words], capture_output=True, text=True, encoding="utf-8",
                          env=dict(os.environ, PYTHONIOENCODING="utf-8", **env))


def test_command_line_and_json(plate, tmp_path):
    out = str(tmp_path / "out.png")
    done = command("pipeline", plate, out, "--ops", "gaussian,otsu", "--timing", out + ".timing.json", "--time", "--limit", "10s")
    assert done.returncode == 0, done.stderr
    timing = json.loads(open(out + ".timing.json", encoding="utf-8").read())
    assert timing["compute"]["runs"] >= 7 and timing["limit"]["pass"] and {"start", "read", "whole"} <= timing["phases"].keys()
    lines = [line for line in done.stderr.splitlines() if line.startswith("time: ")]
    median = timing["compute"]["median"]                              # rounded in the JSON, so its third digit may round the other way
    assert len(lines) == 1 and any("median " + times.text_ms(median * k) in lines[0] for k in (1, 0.997, 1.003)), (median, lines)


def test_the_command_saves_the_same_file_with_and_without_times(plate, tmp_path):
    files = [str(tmp_path / n) for n in ("a.png", "b.png", "c.png")]
    assert command("apply", "gaussian", plate, files[0], "--a", "0.3", "--mps").returncode == 0
    off = command("apply", "gaussian", plate, files[1], "--a", "0.3", "--no-time")
    assert off.returncode == 0 and "time:" not in off.stderr
    subprocess.run([sys.executable, "-m", "fullseye", "apply", "gaussian", plate, files[2], "--a", "0.3"], check=True, capture_output=True)
    assert len({open(f, "rb").read() for f in files}) == 1


def test_a_missed_limit_has_an_exit_code_of_its_own(plate):
    done = command("apply", "gaussian", plate, plate + ".out.png", "--limit", "1us")
    assert done.returncode == 4 and "FAIL" in done.stderr
    assert command("apply", "gaussian", plate, plate + ".out.png", "--limit", "20").returncode == 2
    assert "switched off" in command("apply", "gaussian", plate, plate + ".out.png", "--time", FULLSEYE_TIME="off").stderr


def test_wrong_input_of_the_command(tmp_path):
    empty = tmp_path / "empty.png"
    empty.write_bytes(b"")
    for words in (("apply", "gaussian", str(tmp_path / "none.png"), "o.png", "--time"), ("apply", "gaussian", str(empty), "o.png", "--time"), ("apply", "no_such", str(empty), "o.png", "--time")):
        done = command(*words)
        assert done.returncode != 0 and "Traceback" not in done.stderr


def test_the_mcp_server_gives_the_times_when_asked(ai, picture):
    np.save(ai.root / "p.npy", picture)
    handle = ai.call("fullseye_load_image", path="p.npy")[0]["structuredContent"]["handle"]
    results = []
    for more in ({}, {"timing": True}):
        one = ai.call("fullseye_apply", handle=handle, op="gaussian", **more)
        many = ai.call("fullseye_pipeline", handle=handle, stages=[{"op": "gaussian"}, {"op": "otsu"}], **more)
        assert not one[0]["isError"] and not many[0]["isError"]
        results.append((one, many))
    (one, _), (timed, timed_many) = results
    assert "timing" not in one[0]["structuredContent"] and "time:" not in one[1]
    assert [s["name"] for s in timed_many[0]["structuredContent"]["timing"]["steps"]] == ["gaussian", "otsu"]
    assert timed[0]["structuredContent"]["timing"]["compute"]["median"] is None and "time: compute" in timed[1]
