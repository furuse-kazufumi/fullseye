"""The everyday filters stay runnable through MCP / よく使うフィルタが MCP から黙って外れない。

The graph closes an operator when a parameter of its function has the name of a file or a source. A private argument of ``median`` once
had such a name: the operator left MCP and two recipes fell back to "python", with every generated file still up to date.
"""
import json
from pathlib import Path

import pytest

_DATA = Path(__file__).resolve().parents[1] / "fullseye" / "data"
_EVERYDAY = ("median", "gaussian", "bilateral", "otsu", "gopen", "gclose", "gerode", "gdilate", "area_center", "estimate_noise")


@pytest.fixture(scope="module")
def edges():
    return {e["op"]: e for e in json.loads((_DATA / "OP_GRAPH.json").read_text(encoding="utf-8"))["edges"]}


@pytest.mark.parametrize("name", _EVERYDAY)
def test_an_everyday_operator_runs_through_mcp(edges, name):
    edge = edges[name]
    assert edge.get("verified_executable") is True, (name, edge.get("not_executable_in_mcp"), edge.get("mcp_rejection_detail"))


def test_no_argument_of_median_reads_like_a_file():
    from tools.gen_op_facets import _mcp_unsafe_parameter
    import inspect
    import ops

    names = [{"name": p} for p in inspect.signature(ops._median).parameters]
    assert _mcp_unsafe_parameter(names) is None
