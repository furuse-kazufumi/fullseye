"""リリース回答の比較条件を検証する。Check release answer coverage and approval rules."""

import json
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

    def comparison(old, new, *, void=False, image=None):
        image = np.ones((2, 3)) if image is None else image

        class CaseWorker:
            def __init__(self, tree, scratch):
                self.head = tree == head

            def get(self, label):
                if label == _ID:
                    assert self.request == ("capture", _ID)
                    return [(0, b"packet", self.answer(old), ({check: {} for check in (
                        "matrix", "operands", "connectivity", "graph_directions", "contrast_signs",
                    )}, has_input((image, 0.5), {}), True))]
                inventory = {_ID: (_ID, "image", void)}
                if self.head:
                    inventory[_NEW] = (_NEW, "image", False)
                return inventory

            def send(self, command, *args):
                self.request = (command, *args)

            def ask(self, command, *args):
                assert command == "replay" and args[-1] == [(0, b"packet")]
                return [self.answer(new)]

            def close(self):
                pass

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


def test_shards_apply_full_floors_when_merged(tmp_path, pair):
    base, head, _ = pair(np.array([1., 2.]), np.array([1., 2.]))
    paths = []
    for shard in range(2):
        data = conv_answers._compare(base, head, tmp_path, (shard, 2), [], 0) | {"base_tag": "v1.3.4"}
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
