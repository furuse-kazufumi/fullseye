"""A sentence names the region or group as the person does, also where numbers and rows differ / 断りの文は行でなく番号を言う。"""
import numpy as np
import pytest

import cloudsel
import selectcond
from fullseye_view_conditions import Condition

NUMBERS = np.array([7, 12, 41, 58, 90])
TABLE = {"area": np.array([10.0, 11.0, np.nan, 30.0, 31.0]), "width": np.array([1.0, 2.0, 3.0, 4.0, 5.0])}


def _window(text):
    return Condition(text, {k: k for k in TABLE}).test(TABLE.__getitem__, len(NUMBERS), NUMBERS)


@pytest.mark.parametrize("text", ["like(41, 10%, area)", "nearest(41, 2, area)", "not like(41, 10%, area)", "width > 0 and nearest(41, 2, width, area)",
                                  "width > 0 then like(41, 10%, area)"])
def test_the_window_names_the_region(text):
    with pytest.raises(ValueError, match=r"sample region 41 has no finite value for area"):
        _window(text)


def test_the_window_compares_with_the_region_of_that_number():
    assert _window("like(58, 10%, area)").tolist() == [False, False, False, True, True]
    assert _window("nearest(12, 2, area)").tolist() == [True, True, False, False, False]
    assert _window("outlier(width, 100)").tolist() == [False] * 5
    with pytest.raises(ValueError, match="there is no region 2 "):         # 2 is a row, and no region
        _window("like(2, 10%, area)")


def test_a_plain_table_still_speaks_of_rows():
    with pytest.raises(ValueError, match="sample row 2 has no finite value for area"):
        selectcond.select_rows(TABLE, "like(2, 10%, area)")


def test_missing_values_and_reasons_name_the_number():
    with pytest.raises(ValueError, match="1 regions have no value.*; region 41: "):
        selectcond._select(TABLE, "area > 5", "error", numbers=NUMBERS, each="region")
    told = selectcond._select(TABLE, "like(58, 10%, area)", numbers=NUMBERS, each="region").reasons([0])[0]
    assert "like(58, 10%, area)" in told


def test_groups_of_a_cloud_are_named_by_their_number():
    rng = np.random.default_rng(3)
    sizes = {41: 30, 58: 31, 90: 80}
    cloud = {"points": np.concatenate([rng.normal(size=(n, 3)) + 20 * k for k, n in enumerate(sizes.values())]),
             "attributes": {"label": np.repeat(list(sizes), list(sizes.values()))}}
    got = cloudsel.cloud_select_groups(cloud, "like(58, 10%, points)")
    assert "like(58, 10%, points)" in str(got) and "like(1," not in str(got)
    with pytest.raises(ValueError, match="group 2, which is not in the cloud"):
        cloudsel.cloud_select_groups(cloud, "like(2, 10%, points)")
