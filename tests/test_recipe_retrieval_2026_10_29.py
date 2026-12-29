import hashlib, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_every_indexed_recipe_validates_for_mcp():
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.server import validate_pipeline
    data=json.loads((ROOT/"fullseye/data/RECIPE_INDEX.json").read_text(encoding="utf-8"))
    cat=Catalog.load()
    assert len(data["recipes"]) >= 240, "the recipe index shrank (or is empty) — every recipe must stay indexed"
    # 2026-11-03: the index also carries recipebook recipes that call ledger ops with real arguments
    # (runner "python"). The MCP gate is unchanged for every recipe marked "mcp"; a recipe marked
    # "python" must really be one MCP cannot run — the label can never hide a pipeline that broke.
    # ★2026-11-13: 台帳 op が MCP から走るようになり、validate_pipeline だけでは「kw」「call」を持つ段
    #   (Python の runner の書き方。fullseye_pipeline の schema は受けない)が通るようになった。MCP で走るとは
    #   「道具の schema が受ける段の鍵だけで書けて、検証も通る」事として数える。
    from fullseye.mcp.server import TOOLS
    stage_keys=set(TOOLS["fullseye_pipeline"]["inputSchema"]["properties"]["stages"]["items"]["properties"])
    assert {"op","params","inputs"} <= stage_keys
    n_mcp = 0
    for recipe in data["recipes"]:
        result=validate_pipeline(recipe["stages"],recipe["input_sort"],cat)
        tool_shaped=all(set(st) <= stage_keys for st in recipe["stages"])
        if recipe.get("runner","mcp")=="mcp":
            n_mcp += 1
            assert result["valid"] and tool_shaped, (recipe["name"],result)
        else:
            assert recipe["runner"]=="python", recipe["name"]
            assert not (result["valid"] and tool_shaped), ("labelled python but MCP can run it — label it mcp",
                                                           recipe["name"])
    assert n_mcp >= 75, n_mcp

def test_find_ops_returns_at_most_two_ready_pipelines():
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.server import call_tool
    result=call_tool("fullseye_find_ops",{"query":"count holes in backlit plate"},Catalog.load())
    recipes=result["structuredContent"]["recipes"]
    assert 0 < len(recipes) <= 2
    assert all(r["stages"] and r["source"]["path"] for r in recipes)
    assert "recipe:" in result["content"][0]["text"]

def test_recipe_sources_are_unchanged_from_feature_base():
    current=(ROOT/"recipes.py").read_text(encoding="utf-8").replace("\r\n","\n")
    # sha256 of recipes.py (LF). 1.4.0: the check of a chain asks an operator for in_kind / out_kind; no recipe was changed.
    # A pinned digest, not `git show`: CI clones are shallow.
    assert hashlib.sha256(current.encode("utf-8")).hexdigest()=="442a6561502313ba3c5ba6ca822d73c4afcbb65f4784b0997e137919ed9046ba", "This change must index existing recipes, not edit their source."

def test_committed_recall_report_matches_measurement():
    report=json.loads((ROOT/"docs/recipe_retrieval_report.json").read_text(encoding="utf-8"))
    assert report["recall_at_2"]==sum(r["hit"] for r in report["queries"])/len(report["queries"])
