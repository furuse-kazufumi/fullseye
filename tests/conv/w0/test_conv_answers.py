"""リリース回答の比較条件を検証する。Check release answer coverage and approval rules."""

import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from tools import conv_answers
from tools.conv_answer_values import empty_answer, has_input, snapshot


_ID = "registry:example"
_NEW = "registry:added"


def test_release_inventory_accepts_legacy_operator_declarations():
    from tools.conv_answer_fixtures import _declared_kinds

    legacy = SimpleNamespace(in_sort="image", out_sort="region")
    modern = SimpleNamespace(in_kind="image", out_kind="region")
    legacy_nary = SimpleNamespace(in_sorts=["image", "region"], out_sort="image")
    modern_nary = SimpleNamespace(in_kinds=["image", "region"], out_kind="image")
    assert _declared_kinds(legacy) == _declared_kinds(modern) == (("image",), "region")
    assert (_declared_kinds(legacy_nary, nary=True) == _declared_kinds(modern_nary, nary=True)
            == (("image", "region"), "image"))


@pytest.fixture
def pair(tmp_path, monkeypatch):
    base, head = tmp_path / "old", tmp_path / "new"
    for tree in (base, head):
        (tree / "fullseye").mkdir(parents=True)
        (tree / "fullseye" / "__init__.py").touch()
        (tree / "api.py").touch()
    ledger = head / conv_answers._APPROVALS
    ledger.parent.mkdir()
    ledger.write_text("[]", encoding="utf-8")
    (head / "pyproject.toml").write_text('[project]\nversion = "2.0.0"\n', encoding="utf-8")

    def comparison(old, new, *, void=False, image=None, late=None, attempts=None):
        image = np.ones((2, 3)) if image is None else image
        active = set()

        class CaseWorker:
            def __init__(self, tree, scratch):
                self.head = tree == head
                active.add(self)

            def get(self, label, timeout=None):
                if label == _ID:
                    assert self.request == ("capture", _ID)
                    self.delay("capture", timeout)
                    return [(0, b"packet", self.answer(old), ({check: {} for check in (
                        "matrix", "operands", "connectivity", "graph_directions", "contrast_signs",
                    )}, has_input((image, 0.5), {}), True))]
                inventory = {_ID: (_ID, "image", void)}
                if self.head:
                    inventory[_NEW] = (_NEW, "image", False)
                return inventory

            def send(self, command, *args):
                self.request = (command, *args)

            def ask(self, command, *args, timeout=None):
                if command == "capture":
                    self.send(command, *args)
                    return self.get(args[0], timeout)
                assert command == "replay" and args[-1] == [(0, b"packet")]
                self.delay("replay", timeout)
                return [self.answer(new)]

            def delay(self, command, timeout):
                if late == command:
                    attempts.append((timeout, len(active)))
                    if timeout is None or old == new:
                        raise conv_answers.WorkerTimeout(command)

            def close(self):
                active.remove(self)

            @staticmethod
            def answer(value):
                return {"status": "ok", "empty_answer": empty_answer(value), "value": snapshot(value)}

        monkeypatch.setattr(conv_answers, "Worker", CaseWorker)
        return base, head, ledger

    return comparison


@pytest.mark.parametrize("empty", [None, np.empty((0, 2))])
def test_paired_empty_answers_have_their_own_uncovered_reason(tmp_path, pair, empty):
    base, head, _ = pair(empty, empty)
    path = tmp_path / "answers.json"
    assert conv_answers.main([str(base), str(head), "--id", _ID, "--work", str(tmp_path), "--report", str(path)]) == 1
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["covered"] == report["differences"] == {}
    assert report["outcomes"]["empty_answer_pairs"] == 1
    assert report["uncovered"] == {_ID: [f"Case 1 paired empty answers for non-empty input "
                                        f"({empty_answer(empty)} / {empty_answer(empty)})"]}


@pytest.mark.parametrize(("void", "image"), [(True, np.ones((2, 3))), (False, np.empty((0, 2)))])
def test_none_is_an_answer_for_empty_input_or_a_void_procedure(tmp_path, pair, void, image):
    base, head, _ = pair(None, None, void=void, image=image)
    report = conv_answers._compare(base, head, tmp_path, (0, 1), [_ID], 0)
    assert report["covered"] == {_ID: 1}
    assert report["outcomes"] == {"calls_compared": 1, "answer_pairs": 1}


def test_only_exact_reasoned_approvals_apply_and_new_ids_are_notices(tmp_path, pair):
    base, head, ledger = pair(np.array([0.1, -0.2]), np.array([-0.1, 0.2]))
    report = conv_answers._compare(base, head, tmp_path, (0, 1), [], 0)
    assert report["notices"] == {_NEW: "New in the head tree without release-answer coverage"}
    observed = report["changes"][_ID]
    assert observed["locations"] == ["Case 1 $.value[1]"]
    row = {"id": _ID, "version": "2.0.0", "reason": "Use signed sensor coordinates.",
           "old_fingerprint": observed["old_fingerprint"], "new_fingerprint": observed["new_fingerprint"]}
    ledger.write_text(json.dumps([row]), encoding="utf-8")
    report = conv_answers._compare(base, head, tmp_path, (0, 1), [_ID], 0)
    assert report["differences"] == report["unmatched_approvals"] == {}
    assert report["approvals"] == {_ID: row | {"locations": observed["locations"]}}
    ledger.write_text(json.dumps([row | {"id": _NEW}, row | {"version": "1.4.0"}]), encoding="utf-8")
    report = conv_answers._compare(base, head, tmp_path, (0, 1), [], 0)
    assert set(report["unmatched_approvals"]) == {_ID, _NEW}
    assert report["differences"] == {_ID: observed["locations"]}


def test_an_approval_of_cases_ignores_the_digits_of_the_others_and_nothing_more():
    def row(change, **more):
        return {"id": _ID, "version": "2.0.0", "reason": "Say what to do.", "cases": [2],
                "old_fingerprint": change["old_cases_fingerprint"], "new_fingerprint": change["new_cases_fingerprint"]} | more

    change = conv_answers._change(["Case 2 $"], [(0, .1), (1, "a")], [(0, .1), (1, "b")], [2])
    other_cpu = conv_answers._change(["Case 2 $"], [(0, .1 + 2e-17), (1, "a")], [(0, .1 + 2e-17), (1, "b")], [2])
    other_cpu["old_fingerprint"] = "0" * 64                            # case 1 has other last digits there
    for seen in (change, other_cpu):
        pending, approved, unmatched = conv_answers._approve({_ID: seen}, {_ID: row(change)}, "2.0.0")
        assert pending == unmatched == {} and set(approved) == {_ID}
    more = conv_answers._change(["Case 1 $", "Case 2 $"], [(0, .1), (1, "a")], [(0, .2), (1, "b")], [1, 2])
    another = conv_answers._change(["Case 2 $"], [(0, .1), (1, "a")], [(0, .1), (1, "c")], [2])
    missing = conv_answers._change(["present"], ("present",), ("absent",))
    for seen in (more, another, missing):
        pending, approved, unmatched = conv_answers._approve({_ID: seen}, {_ID: row(change)}, "2.0.0")
        assert approved == {} and set(pending) == set(unmatched) == {_ID}


def test_the_fingerprint_does_not_see_shared_objects():
    text, copy = "".join(["val", "ue"]), "".join(["va", "lue"])
    assert text is not copy
    assert conv_answers._fingerprint([(0, text), (1, text)]) == conv_answers._fingerprint([(0, text), (1, copy)])
    one, other = snapshot(np.arange(3.)), snapshot(np.arange(3.))
    assert conv_answers._fingerprint([one, one]) == conv_answers._fingerprint([one, other])
    assert conv_answers._fingerprint([one, one]) != conv_answers._fingerprint([one, snapshot(np.arange(3.) + 1)])


@pytest.mark.parametrize("cases", [[], [0], [2, 1], [1, 1], [True], ["1"], 1, None])
def test_an_approval_needs_plain_ascending_case_numbers(tmp_path, cases):
    path = tmp_path / "approvals.json"
    path.write_text(json.dumps([{"id": _ID, "version": "2.0.0", "reason": "x", "cases": cases,
                                 "old_fingerprint": "0" * 64, "new_fingerprint": "1" * 64}]), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid or duplicate"):
        conv_answers._read_approvals(path)


def test_shards_apply_full_floors_when_merged(tmp_path, pair):
    base, head, _ = pair(np.array([1., 2.]), np.array([1., 2.]))
    paths = []
    for shard in range(2):
        data = conv_answers._compare(base, head, tmp_path, (shard, 2), [], 0) | _tree_identity()
        assert data["coverage_floor"] == {}
        path = tmp_path / f"shard-{shard}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        paths.append(path)
    report = conv_answers._merge(paths)
    assert report["coverage_floor"]["registry"] == 1 and report["shortfalls"] == {}
    assert report["shipped"] == {"registry": 2} and report["covered"] == {_ID: 1}
    with pytest.raises(ValueError, match="every shard exactly once"):
        conv_answers._merge(paths[:1])
    measured = conv_answers._REFERENCE_COVERAGE
    floor = conv_answers._floors({tier: count for tier, (_, count) in measured.items()})
    assert all(100 * (floor[tier] - 1) < 97 * covered <= 100 * floor[tier]
               for tier, (covered, _) in measured.items())


def test_early_failure_still_writes_json(tmp_path):
    path = tmp_path / "reports" / "answers.json"
    with pytest.raises(SystemExit) as error:
        conv_answers.main([str(tmp_path / "missing"), str(tmp_path), "--work", str(tmp_path), "--report", str(path)])
    assert error.value.code == 1
    assert "Expected a Fullseye source tree" in json.loads(path.read_text(encoding="utf-8"))["error"]


def _tree_identity():
    return {"base_tag": "v1.3.4", "base_commit": "a" * 40, "head_commit": "b" * 40, "head_clean": True,
            "self_check": False}


def test_same_resolved_tree_requires_self_check_and_cannot_be_merged(tmp_path, pair, capsys):
    base, head, _ = pair(2, 2)
    path = tmp_path / "answer.json"
    args = [str(head), str(base / ".." / head.name), "--work", str(tmp_path), "--report", str(path)]
    with pytest.raises(SystemExit) as error:
        conv_answers.main(args)
    assert error.value.code == 1
    assert "resolve to the same tree" in json.loads(path.read_text(encoding="utf-8"))["error"]
    assert conv_answers.main(args + ["--self-check", "--id", _ID]) == 0
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["self_check"] and report["release_evidence"] is False
    assert "Ineligible as release evidence" in capsys.readouterr().err
    with pytest.raises(ValueError, match="Self-check report cannot be merged"):
        conv_answers._merge([path])


@pytest.fixture
def git_pair(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "empty-git-config"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    base, head = tmp_path / "base", tmp_path / "head"
    base.mkdir()
    conv_answers._git_output(base, "init", "--template=")
    (base / "api.py").write_text("value = 1\n", encoding="utf-8")
    conv_answers._git_output(base, "add", "api.py")
    conv_answers._git_output(base, "-c", "user.name=Answer Test", "-c", "user.email=answer@example.invalid",
                             "commit", "-m", "Initial fixture")
    commit = conv_answers._revision(base)
    conv_answers._git_output(base, "worktree", "add", "--detach", str(head), commit)
    return base, head, commit


def test_same_commit_is_rejected_only_when_content_matches(git_pair):
    base, head, commit = git_pair
    with pytest.raises(ValueError, match="same commit and content"):
        conv_answers._identify_trees(base, head, None, False)
    (head / "api.py").write_text("value = -2\n", encoding="utf-8")
    report = conv_answers._identify_trees(base, head, None, False)
    assert report["base_commit"] == report["head_commit"] == commit
    assert report["head_clean"] is False
    (base / "api.py").write_text("value = -2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="same commit and content"):
        conv_answers._identify_trees(base, head, None, False)
    (head / "extra.py").write_text("extra = True\n", encoding="utf-8")
    assert conv_answers._identify_trees(base, head, None, False)["self_check"] is False


def test_base_tag_must_exist_and_its_checkout_must_match(git_pair, monkeypatch):
    base, head, commit = git_pair
    (head / "api.py").write_text("value = -2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="does not exist in the base checkout"):
        conv_answers._identify_trees(base, head, "missing", False)
    revision = conv_answers._revision

    def with_tag(tree, ref="HEAD"):
        if ref == "refs/tags/v1.3.4":
            assert tree == base
            return commit
        return revision(tree, ref)

    monkeypatch.setattr(conv_answers, "_revision", with_tag)
    assert conv_answers._identify_trees(base, head, "v1.3.4", False)["base_commit"] == commit
    (base / "api.py").write_text("value = -3\n", encoding="utf-8")
    with pytest.raises(ValueError, match="content does not match tag"):
        conv_answers._identify_trees(base, head, "v1.3.4", False)
    (base / "api.py").write_text("value = 1\n", encoding="utf-8")
    (base / "extra.py").touch()
    with pytest.raises(ValueError, match="content does not match tag"):
        conv_answers._identify_trees(base, head, "v1.3.4", False)


@pytest.mark.parametrize("late", ["capture", "replay"])
def test_late_worker_is_retried_alone_and_can_still_find_differences(tmp_path, pair, late):
    attempts = []
    base, head, _ = pair(3, -3, late=late, attempts=attempts)
    data = conv_answers._compare(base, head, tmp_path, (0, 1), [_ID], 0)
    assert attempts == [(None, 2), (conv_answers._RETRY_TIMEOUT, 1)]
    assert conv_answers._RETRY_TIMEOUT > conv_answers._CALL_TIMEOUT
    assert data["differences"] == {_ID: ["Case 1 $.value"]}
    assert data["not_compared"] == {}


def test_repeat_timeout_has_a_distinct_status_and_fails_for_floors_or_previous_coverage(
        tmp_path, pair, monkeypatch, capsys):
    attempts = []
    base, head, _ = pair(3, 3, late="replay", attempts=attempts)
    identity = _tree_identity()
    monkeypatch.setattr(conv_answers, "_identify_trees", lambda *args: identity)
    path = tmp_path / "answer.json"
    args = [str(base), str(head), "--work", str(tmp_path), "--report", str(path)]
    assert conv_answers.main(args + ["--id", _ID]) == 0
    assert attempts == [(None, 2), (conv_answers._RETRY_TIMEOUT, 1)]
    assert f"{_ID}: not compared: too slow" in capsys.readouterr().err
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["not_compared"] == {_ID: "too slow"}
    assert report["uncovered"] == {_ID: ["not compared: too slow"]}
    assert report["differences"] == report["covered"] == {}
    assert report["compared_targets"] == 0
    assert conv_answers.main(args) == 1
    assert json.loads(path.read_text(encoding="utf-8"))["shortfalls"] == {"registry": 1}

    prior = tmp_path / "prior.json"
    previous = {"head_commit": identity["base_commit"], "shard": [1, 1], "release_evidence": True, "covered": {_ID: 1}}
    prior.write_text(json.dumps(previous), encoding="utf-8")
    assert conv_answers.main(args + ["--id", _ID, "--previous-report", str(prior)]) == 1
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["previously_covered_timeouts"] == [_ID]
    assert report["shortfalls"] == report["differences"] == {}

    previous["covered"] = {_NEW: 1}
    prior.write_text(json.dumps(previous), encoding="utf-8")
    assert conv_answers.main(args + ["--id", _ID, "--previous-report", str(prior)]) == 0
    previous["self_check"] = True
    prior.write_text(json.dumps(previous), encoding="utf-8")
    with pytest.raises(ValueError, match="complete release evidence report"):
        conv_answers._previous_coverage(prior, identity)


def test_merge_checks_previous_coverage_for_timeouts_from_all_shards(tmp_path, pair, monkeypatch):
    base, head, _ = pair(3, 3, late="capture", attempts=[])
    identity = _tree_identity()
    paths = []
    for shard in range(2):
        report = conv_answers._compare(base, head, tmp_path, (shard, 2), [], 0) | identity
        path = tmp_path / f"shard-{shard}.json"
        path.write_text(json.dumps(report), encoding="utf-8")
        paths.append(str(path))

    prior = tmp_path / "prior.json"
    prior.write_text(json.dumps({"head_commit": identity["base_commit"], "shard": [1, 1], "release_evidence": True,
                                 "covered": {_ID: 1}}), encoding="utf-8")
    merged = tmp_path / "merged.json"
    args = ["--merge", *paths, "--report", str(merged)]
    monkeypatch.setattr(conv_answers, "_floors", lambda _: {"registry": 0})
    assert conv_answers.main(args) == 0
    assert conv_answers.main(args + ["--previous-report", str(prior)]) == 1
    report = json.loads(merged.read_text(encoding="utf-8"))
    assert report["not_compared"] == {_ID: "too slow"}
    assert report["previously_covered_timeouts"] == [_ID]
    assert report["differences"] == report["shortfalls"] == {}
    assert report["release_evidence"] is False


def test_only_documented_release_values_are_compared_by_shape():
    from api import version
    from tools.conv_answer_values import difference

    old, new = "1.3.4", "1.4.0rc1"
    expected = conv_answers._sample_value(version, old)
    assert expected == ("release version", "builtins.str")
    assert difference(expected, conv_answers._sample_value(version, new)) is None
    for invalid in (b"1.4.0", 1, "", "1.4.0oops"):
        assert difference(expected, conv_answers._sample_value(version, invalid)) is not None

    def other_version():
        return new

    assert conv_answers._sample_value(other_version, new) == new


def test_text_and_json_report_the_tracked_grading(tmp_path, pair, capsys):
    base, head, _ = pair(2, 2)
    path = tmp_path / "answer.json"
    assert conv_answers.main([str(base), str(head), "--work", str(tmp_path), "--report", str(path)]) == 0
    report = json.loads(path.read_text(encoding="utf-8"))
    measured = conv_answers._measurement()
    assert report["measured_strength"] == measured
    assert measured["detected_percent"] == round(100 * measured["caught"] / measured["drawn"])
    assert measured["recorded_on"] and len(measured["baseline_commit"]) == 40
    output = capsys.readouterr()
    assert output.out == ""
    assert conv_answers._strength_text(measured) in output.err


def test_fixture_audit_requires_actual_asymmetry_and_success():
    from tools.conv_answer_fixtures import Target, _adjacency_mask, _algorithm_case, _event_pair
    from tools.conv_fixture_audit import assess, measure

    def compare_inputs(A, B, mask, connectivity):
        return A @ B, mask, connectivity

    target = Target(compare_inputs, "ledger", "example")
    identity = np.eye(3)
    weak = measure(target, (identity, identity.copy(), np.ones((7, 10, 13), dtype=bool), 6), {})
    result = assess([(1, weak, False)], ["The call refused"])
    assert result["successful_call"] == ["The call refused"]
    assert result["matrix"]["A"] == [{"case": 1, "successful": False, "shape": [3, 3],
                                     "nonidentity": False, "nonsymmetric": False}]
    assert result["operands"]["A/B"][0]["distinct"] is False
    assert result["connectivity"]["foreground"][0]["counts"] == [1, 1, 1]

    asym = np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]])
    measured = [measure(target, (asym, asym.T, _adjacency_mask(i, 3), setting), {})
                for i, setting in enumerate((6, 26))]
    assert measured[0]["connectivity"]["foreground"]["counts"] == [4, 3, 2]
    assert assess([(i+1, metrics, True) for i, metrics in enumerate(measured)], []) == {
        "matrix": {}, "operands": {}, "connectivity": {}, "successful_call": [],
    }

    graph = Target(lambda seq: seq, "algo", "graph_dijkstra")
    packed, kw = _algorithm_case(graph.name, None, 0)
    directions = measure(graph, packed, kw)["graph_directions"]["edges"]
    assert directions["forward"] > 0 and directions["backward"] > 0
    events = Target(lambda prev, nxt, thr=0.12: nxt - prev, "ledger", "event_count")
    signs = measure(events, _event_pair(0), {})["contrast_signs"]["contrast"]
    assert signs["positive"] and signs["negative"]


def test_file_inputs_must_exist_under_the_current_trial(tmp_path):
    from tools.conv_answer_fixtures import Target, check_file_inputs

    previous, current = tmp_path / "previous", tmp_path / "current"
    previous.mkdir()
    current.mkdir()
    stale = previous / "data.csv"
    fresh = current / stale.name
    stale.write_bytes(b"old,data\n")
    fresh.write_bytes(b"new,data\n")
    reader = Target(lambda path: path.read_text(encoding="utf-8"), "ledger", "data_read")
    sources = conv_answers._files(current)
    with pytest.raises(ValueError, match="was not created in the case folder"):
        check_file_inputs(reader, (stale,), {}, current, sources)
    check_file_inputs(reader, (fresh,), {}, current, sources)
    assert sources == {"data.csv": b"new,data\n"}


def test_registered_blob_count_fixture_respects_the_wrapper_signature():
    import ops
    from tools.conv_answer_fixtures import Fixtures, Target
    from tools.conv_fixture_audit import measure

    target = Target(ops.RT["blob_count"], "registry", "blob_count", ("region",), "feature")
    results = []
    for i in range(2):
        fixture = Fixtures.__new__(Fixtures)
        args, kw = fixture._operator(target, np.random.default_rng(i), i)
        record = measure(target, args, kw)["connectivity"]["foreground"]
        assert not record["selectable"] and len(set(record["counts"])) == 2
        results.append(target.fn(*args, **kw))
    assert results == [2., 3.]


def test_only_the_release_of_a_template_is_left_out():
    """The version field may change with a release; any other field is still a changed answer. / 除くのは版の欄だけ。"""
    import numpy as np

    from matching import create_ncc_model as make

    model = make(np.random.default_rng(0).random((9, 9)))
    seen = conv_answers._sample_value(make, model)
    assert seen["version"] == ("release version", "builtins.str") and len(seen) == len(model) >= 10
    assert conv_answers._sample_value(make, {**model, "version": "9.9.9"})["version"] == seen["version"]
    for key in model.keys() - {"version"}:
        changed = conv_answers._sample_value(make, {**model, key: "another"})
        assert changed[key] == "another" and seen[key] is model[key], key
    assert conv_answers._sample_value(make, {**model, "version": "no release"})["version"] == "no release"
    assert conv_answers._sample_value(make, {"version": "1.4.1", "area": 3}) == {"version": "1.4.1", "area": 3}


@pytest.mark.parametrize("cores, features, words", [
    ({"numpy": "Haswell", "scipy": "SkylakeX"}, {"X86_V3"}, "scipy runs SkylakeX"),
    ({"numpy": "Haswell"}, {"X86_V3"}, "found 1"),
    ({"numpy": "Haswell", "scipy": "Haswell"}, set(), "lacks AVX2"),
    ({"numpy": "Haswell", "scipy": "Haswell"}, {"X86_V3", "X86_V4"}, "still uses X86_V4")])
def test_the_gate_stops_when_the_kernels_are_not_the_fixed_ones(cores, features, words, capsys):
    conv_answers._require_kernels("Haswell", {"numpy": "Haswell", "scipy": "haswell"}, {"X86_V3"})
    assert "Kernels of the answer gate" in capsys.readouterr().err
    with pytest.raises(ValueError, match=words):
        conv_answers._require_kernels("Haswell", cores, features)


def test_the_gate_stops_with_another_c_library(capsys):
    conv_answers._require_libc("glibc-2.39", "glibc-2.39", "any")
    assert "glibc-2.39; processor any" in capsys.readouterr().err
    for used in ("glibc-2.43", "unknown"):
        with pytest.raises(ValueError, match=used):
            conv_answers._require_libc("glibc-2.39", used, "any")
    used, processor = conv_answers._c_library()
    assert processor and (used.startswith("glibc-2.") if sys.platform == "linux" else used)


def test_the_workflow_fixes_the_kernels_and_the_c_library():
    text = (Path(__file__).resolve().parents[3] / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    job = text[text.index("  answer-shards:"):].split("upload-artifact")[0]
    assert "runs-on: ubuntu-24.04" in job and "--require-kernels Haswell --require-libc glibc-2.39" in job


def test_the_kernels_in_use_are_read_from_the_libraries():
    script = ("from tools import conv_answers as c; cores = c._blas_cores(); assert len(cores) >= 2 and all(cores.values()), cores\n"
              "assert 'X86_V3' not in c._cpu_features(); c._require_kernels('Nehalem', cores, {'AVX2'})")
    if platform.machine().lower() not in {"amd64", "x86_64"} or not list((Path(np.__file__).resolve().parents[1] / "numpy.libs").glob(
            "*openblas*")):
        pytest.skip("needs an x86-64 NumPy with an OpenBLAS of its own")
    run = subprocess.run([sys.executable, "-c", script], cwd=conv_answers._ROOT, capture_output=True, text=True,
                         env=os.environ | {"OPENBLAS_CORETYPE": "Nehalem", "NPY_DISABLE_CPU_FEATURES": "X86_V3"})
    assert run.returncode == 0, run.stderr
    assert "Nehalem" in run.stderr
