"""A request to show something other than a picture is answered, not a KeyError.

``search_ops("show the point cloud")`` failed with ``KeyError: 'show 3d'``: the
table of next tools knew the picture rows only.
"""
import pytest

from fullseye.opsearch import search_ops


@pytest.mark.parametrize("query", [
    "点群を見せて", "show the point cloud", "動画を見せて", "show the diagram",
    "show the lens", "show the timing chart", "図を見せて", "show the image",
])
def test_a_request_to_show_is_answered(query):
    found = search_ops(query, 3)
    assert found["ops"]
    assert found["next_tool"].startswith("fullseye_")
