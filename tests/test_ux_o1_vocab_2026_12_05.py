"""UX-O1 vocabulary gates across Python, CLI, and MCP / 語彙門の横断試験。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

import fullseye
from fullseye.mcp import server as mcp_server
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.handles import HandleStore
from fullseye.opsearch import check_vocab, op_cards, search_ops


ROOT = Path(__file__).resolve().parents[1]


def test_shared_gate_normalizes_and_suggests_only_close_choices() -> None:
    """Known values normalize; unknown values fail closed with close choices."""
    assert check_vocab("2D", "dim") == "2d"
    assert check_vocab("IMAGE", "sort") == "image"
    with pytest.raises(ValueError, match=r"unknown sort 'regoin'.*region"):
        check_vocab("regoin", "sort")
    with pytest.raises(ValueError, match=r"unknown category 'imgae'.*image"):
        check_vocab("imgae", "category")
    with pytest.raises(ValueError) as unrelated:
        check_vocab("nonsense", "sort")
    assert "image" in str(unrelated.value) and "did you mean" not in str(unrelated.value)


def test_python_search_and_listing_fail_closed_with_zero_results() -> None:
    """Python search preserves the 1.2.5 empty-result compatibility shape."""
    result = search_ops("edge", in_sort="regoin")
    assert result["total"] == 0 and result["ops"] == [] and "region" in result["hint"]
    assert search_ops("edge", dim="2D")["total"] > 0
    with pytest.raises(ValueError, match=r"unknown sort 'regoin'.*region"):
        fullseye.list_ops(sort="regoin")


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update({
        "PYTHONPATH": str(ROOT),
        "FULLSEYE_NO_SHORTCUTS": "1",
        "PYTHONWARNINGS": "ignore",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMBA_NUM_THREADS": "1",
    })
    return subprocess.run([sys.executable, *args], cwd=ROOT, env=env,
                          text=True, capture_output=True, timeout=60)


@pytest.mark.parametrize(
    "args,needle",
    [
        (("imgevolve.py", "ops", "--sort", "regoin"), "unknown sort 'regoin'"),
        (("-m", "fullseye.opsearch", "remove noise", "--dim", "2dd"), "unknown dim '2dd'"),
        (("imgevolve.py", "samples", "list", "--category", "imgae"), "unknown category 'imgae'"),
    ],
)
def test_cli_vocabulary_errors_are_exit_two_and_one_line(args: tuple[str, ...], needle: str) -> None:
    """CLI filter typos are concise exit-2 diagnostics with a near value."""
    result = _run_cli(*args)
    assert result.returncode == 2
    assert len(result.stderr.splitlines()) == 1
    assert needle in result.stderr
    assert "did you mean" in result.stderr


def test_cli_dim_case_fold_and_sample_category() -> None:
    """Valid folded dimension/category filters remain usable."""
    rag = _run_cli("-m", "fullseye.opsearch", "remove noise", "--lang", "en", "--dim", "2D")
    assert rag.returncode == 0
    assert "opening_circle" in rag.stdout                # 1.4.4: remove_noise_region
    samples = _run_cli("imgevolve.py", "samples", "list", "--category", "image")
    assert samples.returncode == 0
    assert "image" in samples.stdout


def test_mcp_plan_and_describe_return_tool_errors_for_unknown_sorts() -> None:
    """MCP keeps the 1.2.5 tool-result error shape for plan/describe sorts."""
    cat = Catalog.load()
    store = HandleStore(roots=[])
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "fullseye_plan", "arguments": {"have": "image", "want": "regoin"}},
    }
    response = mcp_server.dispatch(request, cat, store)
    assert response["result"]["isError"] is True
    assert "region" in response["result"]["content"][0]["text"]

    for name, args in (
        ("fullseye_suggest_pipeline", {"query": "edge", "start_sort": "imag", "goal_sort": "region"}),
        ("fullseye_find_ops", {"query": "edge", "in_sort": "regoin"}),
        ("fullseye_describe", {"kind": "sort", "name": "regoin"}),
    ):
        if name == "fullseye_describe":
            result = mcp_server.call_tool(name, args, cat, store)
            assert result["isError"] is True and "did you mean" in result["content"][0]["text"]
        else:
            with pytest.raises(mcp_server.ArgError, match="did you mean"):
                mcp_server.call_tool(name, args, cat, store)

    found = mcp_server.call_tool("fullseye_find_ops", {"query": "edge", "dim": "2D"}, cat, store)
    assert found["structuredContent"]["total"] > 0


def test_mcp_unrelated_sort_lists_known_values_without_a_false_hint() -> None:
    """MCP uses Python's honest threshold and fallback vocabulary.

    MCP も Python と同じ閾値と既知語を使う。
    """
    with pytest.raises(mcp_server.ArgError) as caught:
        mcp_server._check_vocab("nonsense", "in_sort")
    assert caught.value.data["candidates"] == []
    assert "image" in str(caught.value) and "did you mean" not in str(caught.value)


def test_op_cards_use_the_shared_name_hint_threshold() -> None:
    """Card hints reject noise and keep measured close names / カード候補も共通閾値に従う。"""
    unrelated = op_cards(["banana_widget_zeppelin"], 1000)["missing"]
    assert unrelated == [{"name": "banana_widget_zeppelin", "reason": "unknown_op", "near": []}]
    typo = op_cards(["gauss_filtr"], 1000)["missing"]
    assert typo == [{"name": "gauss_filtr", "reason": "unknown_op",
                     "near": ["gauss_filter", "std_filter", "max_filter"]}]


def test_mcp_schema_exposes_sort_and_dimension_filters() -> None:
    """The advertised MCP schemas include the shared typed filter vocabulary."""
    listed = mcp_server.handle_tools_list({})
    by_name = {tool["name"]: tool for tool in listed["tools"]}
    for name in ("fullseye_search_ops", "fullseye_find_ops"):
        props = by_name[name]["inputSchema"]["properties"]
        assert {"in_sort", "out_sort", "dim"} <= set(props)
