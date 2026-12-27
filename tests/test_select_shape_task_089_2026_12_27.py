"""R087 SELECT-SHAPE: a request to keep regions by area, circularity or size reaches select_shape."""
import pytest

import fullseye


@pytest.mark.parametrize("q", ["面積と円形度で領域を選ぶ", "円形度で選ぶ", "丸い物だけ残したい", "keep only round particles",
                               "select regions by area and circularity"])
def test_shape_selection_puts_select_shape_first(q):
    assert fullseye.search_ops(q, k=3)["ops"][0]["name"] == "select_shape"


@pytest.mark.parametrize("q", ["select the largest region", "画像のサイズだけ変えたい", "サイズだけ知りたい"])
def test_other_requests_are_not_taken(q):
    assert fullseye.search_ops(q, k=3)["ops"][0]["name"] != "select_shape"
