"""Adhesive beside the path: named in the notes, counted in beside_share, judged only when beside_tol is given."""
import numpy as np
import pytest

from final_genuine import apply_bead_inspection_model, create_bead_inspection_model

Y, X = np.mgrid[:80, :160]
BEAD = (Y >= 35) & (Y <= 40)
STRAND = (Y >= 44) & (Y <= 49)
DROP = (Y - 48) ** 2 + (X - 90) ** 2 <= 9                      # 29 pixels
SCENES = {"nothing": BEAD, "strand": BEAD | STRAND, "drop": BEAD | DROP}


def _inspect(im, polarity="light", rows=0, **options):
    model = create_bead_inspection_model([[37.5 - rows, 20], [37.5 - rows, 139]], width=6, tol=0.3)
    return apply_bead_inspection_model(model, im, thresh=0.5, width_tol=0.75, polarity=polarity, **options)


@pytest.mark.parametrize("polarity", ["light", "dark"])
@pytest.mark.parametrize("name", ["strand", "drop"])
def test_extra_adhesive_is_named_and_judged_on_request(name, polarity):
    im = np.where(SCENES[name], 0.9, 0.1)
    im = im if polarity == "light" else 1.0 - im
    r = _inspect(im, polarity)
    assert r["ok"] and r["defects"] == [] and r["unsure"] == [] and "extra" not in r["checked"]
    assert [b["kind"] for b in r["beside"]] == ["separate"]
    text = " ".join(r["notes"])
    assert "apart from the bead" in text and "uneven light" not in text and "polarity" not in text
    r = _inspect(im, polarity, beside_tol=0.0)
    assert r["verdict"] == "defect" and "extra" in r["checked"]
    assert [d["type"] for d in r["defects"]] == ["extra"]
    d = r["defects"][0]
    assert SCENES[name][int(d["row"]), int(d["column"])] and not BEAD[int(d["row"]), int(d["column"])]


def test_the_share_is_that_of_the_two_sides():
    r = _inspect(np.where(SCENES["strand"], 0.9, 0.1))
    # beside columns 20..139: 1 to 2 widths from the path (6 to 12 px, ends included) are 7 rows on each side; the strand fills 6 of the 14
    assert r["beside_share"] == pytest.approx(6 / 14, rel=2.3e-10)
    assert _inspect(np.where(SCENES["strand"], 0.9, 0.1), beside_tol=0.6)["ok"]


def test_a_bead_longer_than_the_path_is_nothing_extra():
    r = _inspect(np.where(BEAD, 0.9, 0.1), beside_tol=0.0)     # it runs from border to border, the path does not
    assert r["ok"] and r["beside_share"] == 0.0 and r["beside"] == [] and r["notes"] == []


def test_uneven_light_is_not_called_adhesive():
    im = np.where(BEAD, 0.9, 0.1) + 0.7 * Y / 79
    r = _inspect(im)
    assert {b["kind"] for b in r["beside"]} == {"gradual"}
    assert "uneven light" in " ".join(r["notes"]) and "adhesive" not in " ".join(r["notes"])
    r = _inspect(im, beside_tol=0.0)
    assert not r["ok"] and "extra" not in {d["type"] for d in r["defects"]}


def test_ground_out_of_view_is_not_clean_when_it_is_asked_for():
    im = np.where(BEAD, 0.9, 0.1)[31:]                         # 4 rows of ground above the bead
    assert _inspect(im, rows=31)["ok"]
    r = _inspect(im, rows=31, beside_tol=0.0)
    assert r["verdict"] == "unsure" and "outside the image or unreadable" in " ".join(r["notes"])
    im = np.where(BEAD, 0.9, 0.1)
    im[44:50, 60:70] = np.nan
    assert _inspect(im)["ok"] and _inspect(im, beside_tol=0.0)["verdict"] == "unsure"


@pytest.mark.parametrize("bad", [-0.1, 1.5, np.nan])
def test_beside_tol_out_of_range(bad):
    with pytest.raises(ValueError, match="beside_tol"):
        _inspect(np.where(BEAD, 0.9, 0.1), beside_tol=bad)
