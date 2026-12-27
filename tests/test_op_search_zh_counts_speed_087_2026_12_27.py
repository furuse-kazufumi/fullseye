"""Review 087 SEARCH-SPEED: the Chinese summaries are tokenized once, with the same counts as before."""
from collections import Counter

from fullseye import opsearch


def test_cached_counts_equal_the_per_row_counts():
    opsearch.search_ops("去除图像噪声", k=3)
    ix = opsearch.load_index()
    docs = ix["_zh_summary_counts"]
    q, _ = opsearch._query_tokens("去除图像噪声")
    assert len(docs) == len(ix["rows"]) > 500
    for row, doc in zip(ix["rows"][:500], docs[:500]):
        toks = opsearch.tokenize((row.get("s") or {}).get("zh", ""))
        assert doc == Counter(toks)
        assert sum(doc.get(t, 0) for t in q) == sum(toks.count(t) for t in q)


def test_a_kanji_search_does_not_tokenize_every_summary_again(monkeypatch):
    opsearch.search_ops("边缘检测", k=3)
    calls = []
    real = opsearch.tokenize
    monkeypatch.setattr(opsearch, "tokenize", lambda t: calls.append(1) or real(t))
    opsearch.search_ops("去除图像噪声", k=3)
    assert len(calls) < 1000                       # was about 6,500 per search
