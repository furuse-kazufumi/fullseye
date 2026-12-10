"""SPD8 gates for the normalized MCP graph cache."""

from copy import copy

from fullseye.mcp import server


def test_normalized_graph_is_reused_until_catalog_changes():
    catalog = server.Catalog.load()
    first = server._normalized_graph_edges(catalog)
    second = server._normalized_graph_edges(catalog)
    assert first is second

    changed = copy(catalog)
    changed.sorts = list(catalog.sorts) + ["spd8_test_sort"]
    rebuilt = server._normalized_graph_edges(changed)
    assert rebuilt is not first
    assert rebuilt == first


def test_normalized_graph_rebuilds_after_registry_shape_changes(monkeypatch):
    catalog = server.Catalog.load()
    first = server._normalized_graph_edges(catalog)
    import ops

    original = ops.REGISTRY
    try:
        monkeypatch.setattr(ops, "REGISTRY", list(original) + [original[0]])
        rebuilt = server._normalized_graph_edges(catalog)
        assert rebuilt is not first
        assert rebuilt == first
    finally:
        monkeypatch.setattr(ops, "REGISTRY", original)
