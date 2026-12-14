"""GC10 documentation-lane regression tests / GC10 の文書レーン回帰試験。"""

import json
import re
from html import unescape
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
HELP_ROOT = ROOT / "studio_assets/op_help/astrostack"
TRANSLATED_LANGS = ("en", "zh", "tw", "ko", "de", "hi")
HELP_FILES = {
    "ja": HELP_ROOT / "frame_align.html",
    **{lang: HELP_ROOT / f"frame_align.{lang}.html" for lang in TRANSLATED_LANGS},
}
FALLBACK_MARKERS = {
    "en": "The detailed description below is the original text",
    "zh": "以下的详细说明为原文",
    "tw": "以下的詳細說明為原文",
    "ko": "아래 상세 설명은 원문입니다",
    "de": "Die ausführliche Beschreibung unten ist der Originaltext",
    "hi": "नीचे का विस्तृत विवरण मूल text में है",
}


def _plain(text):
    """Normalize Markdown/HTML spelling differences for contract checks."""
    text = unescape(text)
    text = re.sub(r"<[^>]*>", " ", text)
    text = text.replace("`", "")
    return re.sub(r"\s+", " ", text).strip()


def _assert_no_unsupported_contract(text):
    normalized = _plain(text)
    unsupported = (
        "vector_to_aniso・vector_to_hom_mat2d・vector_field_to_hom_mat2d",
        "model=\"affine\" で内点が 3 組未満または一直線の場合",
        "model=\"affine\" requires at least 3 inlier correspondences",
        "rejects collinear inliers",
    )
    for fragment in unsupported:
        assert fragment not in normalized, fragment


def test_fs_gc1_does_not_publish_cf1_affine_refusal_contract():
    """The lane must not promise affine refusals it does not implement.

    改行・バッククォート・HTML エスケープを正規化して、空振りの断片検査に
    ならないようにする。実際に禁止文を入れた陰性対照もここで検査する。
    """
    files = [
        ROOT / "CHANGELOG.md",
        ROOT / "astrostack.py",
        ROOT / "docs/ops/astrostack/align/frame_align.md",
        *HELP_FILES.values(),
    ]
    assert files
    for path in files:
        assert path.is_file(), path
        text = path.read_text(encoding="utf-8")
        assert text.strip(), path
        _assert_no_unsupported_contract(text)

    with pytest.raises(AssertionError):
        _assert_no_unsupported_contract(
            '<p>model=&quot;affine&quot;</code> で内点が\n 3 組未満または一直線の場合</p>'
        )


def test_frame_align_translations_are_current_and_not_fallbacks():
    """All six translation records and generated pages must be live.

    6 言語の対訳表が空でなく、再生成された各ページに日本語原文への
    フォールバック印が残っていないことを確かめる。
    """
    table = json.loads(
        (ROOT / "docs/i18n/op_rest.json").read_text(encoding="utf-8")
    )["bodies"]
    entry = table.get("astrostack/frame_align")
    assert entry is not None
    assert entry.get("fp") == "9c9da87edde4"
    for lang in TRANSLATED_LANGS:
        assert entry.get(lang, "").strip(), lang

    for lang, path in HELP_FILES.items():
        assert path.is_file(), path
        text = path.read_text(encoding="utf-8")
        assert text.strip(), path
        normalized = _plain(text)
        if lang in FALLBACK_MARKERS:
            assert FALLBACK_MARKERS[lang] not in normalized, path

    with pytest.raises(AssertionError):
        assert FALLBACK_MARKERS["en"] not in _plain(
            "> The detailed description below is the original text"
        )


def test_frame_align_behavioral_controls_cover_bad_and_valid_inputs():
    """Keep existing fail-closed and ordinary alignment behavior covered.

    既存契約の悪い入力拒否と、通常入力・端に近い正しい星野の両方を走らせる。
    """
    import astrostack as A

    normal, _ = A.synth_frame_series(
        shape=(64, 64), n_frames=2, dither_px=1.0, n_stars=12,
        sky=60.0, read_sigma=5.0, seed=13,
    )
    _, info = A.frame_align(normal[0], normal[1])
    assert info["n_inliers"] >= 3

    near_edge, _ = A.synth_frame_series(
        shape=(64, 64), n_frames=2, dither_px=0.5, n_stars=12,
        sky=60.0, read_sigma=5.0, margin_px=2.0, seed=17,
    )
    _, edge_info = A.frame_align(near_edge[0], near_edge[1])
    assert edge_info["n_inliers"] >= 3

    with pytest.raises(ValueError):
        A.frame_align(normal[0], normal[1][:, :-1])


def test_fs_gc1_keeps_the_claims_implemented_by_this_lane():
    """GC8's implemented contracts remain documented / 実装済みの契約は残す。"""
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "`vector_field_to_hom_mat2d` は 1 行/1 列の場を `ValueError`" in changelog
    assert "`point_line_to_hom_mat2d` はゼロ・非有限の方向を断る" in changelog
