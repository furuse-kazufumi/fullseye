"""RG6 Japanese auxiliary-index retrieval gates."""

import json

from fullseye import opsearch


def _row(name, *, summary="", detail="", display="", english=""):
    return {
        "n": name,
        "d": "2d",
        "c": "synthetic",
        "i": "image",
        "o": "image",
        "s": {"ja": display, "en": english},
        "ja_summary": summary,
        "ja_detail": detail,
        "ja_index": "\n\n".join(x for x in (summary, detail) if x),
    }


def _index(tmp_path, rows):
    path = tmp_path / "rg6-search.json"
    path.write_text(json.dumps({"languages": ["ja", "en"], "n_ops": len(rows), "ops": rows}, ensure_ascii=False),
                    encoding="utf-8")
    return str(path)


def test_japanese_query_fuses_normal_and_auxiliary_layers(tmp_path):
    path = _index(tmp_path, [
        _row("normal_first", display="通常語を処理する"),
        _row("normal_second", display="通常語を記録する"),
        _row("auxiliary_only", summary="補助語を処理する"),
    ])
    result = opsearch.search_ops("通常語 補助語", k=3, index_path=path)
    names = [row["name"] for row in result["ops"]]
    assert "auxiliary_only" in names
    assert len(names) == 3


def test_japanese_summary_field_has_more_weight_than_long_detail(tmp_path):
    path = _index(tmp_path, [
        _row("summary_match", summary="要約語 要約語", detail="補足説明 " * 80),
        _row("detail_match", summary="別の語", detail=("要約語 補足説明 " * 80)),
    ])
    result = opsearch.search_ops("要約語", k=2, index_path=path)
    assert [row["name"] for row in result["ops"]][0] == "summary_match"


def test_search_normalization_is_shared_by_long_and_small_kana_spellings():
    assert opsearch._search_norm("フリッカー") == opsearch._search_norm("フリッカ")
    assert opsearch.tokenize("フリッカー") == opsearch.tokenize("フリッカ")


def test_english_ranking_keeps_rg5_order():
    # 1.3.5: the operators of the recognised task come first; behind them the ranking by words is as before.
    names = [row["name"] for row in opsearch.search_ops("remove noise", k=7)["ops"]]
    # 1.4.5: remove_noise_region is listed as opening_circle, so the next names move up by one.
    assert names[:6] == ["median_image", "bilateral", "macro_denoise",
                         "xcv3_denoise_tvl1", "sk_nlm", "tb_mls_smooth"]
