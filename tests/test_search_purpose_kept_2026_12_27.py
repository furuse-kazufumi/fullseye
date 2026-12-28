"""The purpose of a row is found once per process; folding a text gives what looking at every character gave."""
import unicodedata

from fullseye import opsearch as O


def _fold_slowly(text):
    t = unicodedata.normalize("NFKD", O._norm(text))
    return "".join(c for c in t if not unicodedata.combining(c)).replace("ß", "ss")


def test_folding_is_the_same_for_every_text_of_the_index():
    for row in O.load_index()["rows"]:
        for text in list((row.get("s") or {}).values()) + [row.get("ja_index") or ""]:
            assert O._fold(text) == _fold_slowly(text)
    assert O._fold("Glättung Größe é が") == _fold_slowly("Glättung Größe é が")


def test_a_second_question_does_not_fold_the_rows_again(monkeypatch):
    q = "measure the width of a scratch"
    first = O.search_ops(q, k=10)
    seen = []
    real = O._fold
    monkeypatch.setattr(O, "_fold", lambda text: seen.append(1) or real(text))
    assert O.search_ops(q, k=10) == first
    assert len(seen) < 5000                          # it was 50 for each of 3,500 rows


def test_the_kept_purpose_is_not_part_of_an_answer():
    assert all("_purpose_groups" not in op for op in O.search_ops("measure the width of a scratch", k=20)["ops"])
