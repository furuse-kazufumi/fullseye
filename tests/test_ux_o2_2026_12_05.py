"""UX-O2 regression gates for surface-specific guidance / 面ごとの案内の回帰門。"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from fullseye.mcp import server
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.handles import HandleStore
from fullseye.opsearch import choose, describe, search_ops


ROOT = Path(__file__).resolve().parents[1]
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uac00-\ud7af]")


def _mcp_call(name: str, args: dict, monkeypatch: pytest.MonkeyPatch, profile: str = "full") -> dict:
    monkeypatch.setenv("FULLSEYE_MCP_PROFILE", profile)
    return server.call_tool(name, args, Catalog.load(), HandleStore(roots=[]))


def test_python_search_uses_only_python_calls() -> None:
    """Python search returns callable Python guidance / Python 検索は呼べる Python 案内だけを返す。"""
    result = search_ops("edge detection", k=3, lang="en")
    # 1.2.5 compatibility: the key stays (1.2.5 callers read result["next_tool"]).
    assert result["next_tool"] == "fullseye_plan"
    ops = result["ops"]
    assert len(ops) == 3
    assert all(row["next_call"].startswith(("fullseye.apply(", "fullseye.ledger."))
               for row in ops)
    assert all("fullseye_load_" not in row["next_call"] and "fullseye_pipeline" not in row["next_call"]
               for row in ops)
    assert "fullseye_plan" not in result["hint"]


def test_cli_english_format_and_hint_are_english_and_runnable() -> None:
    """CLI English output has no CJK labels / CLI の英語出力に CJK の見出しを混ぜない。"""
    env = os.environ.copy()
    env.update({"PYTHONPATH": str(ROOT), "FULLSEYE_NO_SHORTCUTS": "1",
                "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "NUMBA_NUM_THREADS": "1"})
    result = subprocess.run(
        [sys.executable, "-m", "fullseye.opsearch", "edge detection", "--lang", "en", "--in-sort", "volume"],
        cwd=ROOT, env=env, text=True, capture_output=True, timeout=60,
    )
    assert result.returncode == 1
    assert result.stdout.startswith("0 ops matched (index ")
    assert "hint: next: fullseye-rag search" in result.stdout
    assert not _CJK.search(result.stdout)


def test_mcp_describe_suggests_names_and_minimal_guidance_stays_inside_profile(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unknown names and minimal fixes are executable / 未知名と minimal の直し方が実行可能。"""
    failed = _mcp_call("fullseye_describe", {"kind": "op", "name": "otsuu"}, monkeypatch)
    assert failed["isError"]
    desc = failed["structuredContent"]["description"]
    assert len(desc["near"]) == 3 and "otsu" in desc["near"]
    assert failed["structuredContent"]["next_tool"] == "fullseye_find_ops"

    family = _mcp_call("fullseye_describe", {"kind": "family", "name": "threshold"}, monkeypatch)
    assert "thresholding" in family["structuredContent"]["description"]["near"]
    assert family["structuredContent"]["description"]["known"]

    listed = {row["name"]: row for row in server.handle_tools_list({"profile": "minimal"})["tools"]}
    assert "fullseye_load_template" in listed
    assert "fullseye_choose" not in listed
    minimal_desc = _mcp_call("fullseye_describe", {"kind": "op", "name": "otsuu"}, monkeypatch, "minimal")
    assert minimal_desc["structuredContent"]["next_tool"] in listed
    missing = _mcp_call("fullseye_pipeline", {"stages": [{"op": "ncc_locate"}]}, monkeypatch, "minimal")
    assert missing["structuredContent"]["fixes"][0]["tool"] in listed


def test_mcp_schema_and_errors_name_choose_constraints(monkeypatch: pytest.MonkeyPatch) -> None:
    """Constraint keys are advertised and typos explain the valid set / 制約鍵を schema と誤りに出す。"""
    monkeypatch.setenv("FULLSEYE_MCP_PROFILE", "full")
    tool = next(row for row in server.handle_tools_list({})["tools"] if row["name"] == "fullseye_choose")
    props = tool["inputSchema"]["properties"]["constraints"]["properties"]
    assert set(props) == {"device", "batch", "time_budget_ms", "exact", "edge_preserving", "stable"}
    response = _mcp_call("fullseye_choose", {"candidates": ["otsu"], "constraints": {"fast": True}}, monkeypatch)
    assert "unknown constraint keys" in response["structuredContent"]["reason"]
    assert "time_budget_ms" in response["structuredContent"]["hint"]
    good = _mcp_call("fullseye_choose", {"candidates": ["otsu"],
                                          "constraints": {"device": "cpu", "batch": 1,
                                                          "time_budget_ms": 10, "exact": True,
                                                          "edge_preserving": False, "stable": True}}, monkeypatch)
    assert "no measured candidate" in good["structuredContent"]["reason"]


def test_mcp_unavailable_help_uses_name_and_profile_denials_explain_full(monkeypatch: pytest.MonkeyPatch) -> None:
    """MCP help calls match the schema / MCP の help 引数名を schema と一致させる。"""
    checked = server.validate_pipeline([{"op": "lens_file_read"}], None, Catalog.load())
    error = next(row for row in checked["errors"] if row["reason"] == "not_executable_in_mcp")
    assert "fullseye_op_help(name=" in error["instead"][0]
    assert "op=" not in error["instead"][0]
    monkeypatch.setenv("FULLSEYE_MCP_PROFILE", "minimal")
    with pytest.raises(server.ArgError, match="FULLSEYE_MCP_PROFILE=full"):
        server.call_tool("fullseye_choose", {"candidates": ["otsu"]}, Catalog.load(), HandleStore(roots=[]))
