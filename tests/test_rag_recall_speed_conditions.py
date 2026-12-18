"""Speed evidence remains reachable through search, cards, and MCP / RAG 経路の検査。"""
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.server import call_tool
from fullseye.opsearch import op_cards, search_ops


def test_rag_search_and_cards_return_speed_conditions():
    result = search_ops("native 1024x1024", k=20, lang="en")
    names = {row["name"] for row in result["ops"]}
    assert names & {"median", "bilateral", "features_sift"}
    assert sum(bool(row.get("speed_conditions")) for row in result["ops"]) >= 3
    cards = op_cards(["median", "bilateral", "features_sift"], budget_tokens=4000)
    assert len(cards["cards"]) == 3
    assert all(card.get("speed_conditions") for card in cards["cards"])


def test_mcp_find_ops_exposes_speed_for_three_operators():
    catalog = Catalog.load()
    for name in ("median", "bilateral", "features_sift"):
        response = call_tool("fullseye_find_ops", {"query": name, "limit": 8}, catalog)
        structured = response["structuredContent"]
        row = next(item for item in structured["ops"] if item["name"] == name)
        native = next(rule for rule in row["speed_conditions"] if rule["id"] == f"native-{name}")
        assert native["classification"] == "unavailable_in_release"
        assert "ratios" not in native
        text = "".join(block.get("text", "") for block in response["content"] if block.get("type") == "text")
        assert "speed" in text.lower()
        assert "fullseye[native]" not in text
        assert "Fullseye 1.3.0 ships without the Rust/C core" in text


def test_mcp_find_ops_omits_the_speed_column_when_unmeasured():
    """Keep the compact format for unmeasured operators / 未計測 op の簡易表示を保つ。"""
    response = call_tool("fullseye_find_ops", {"query": "otsu threshold", "limit": 3}, Catalog.load())
    ops = response["structuredContent"]["ops"]
    assert ops
    assert all(not op.get("speed_conditions") for op in ops)
    lines = response["content"][0]["text"].splitlines()
    for op in ops:
        line = next(line for line in lines if line.split(" | ", 1)[0].split(" = ", 1)[0] == op["name"])
        assert len(line.split(" | ")) == 4
        assert " | next: " in line
