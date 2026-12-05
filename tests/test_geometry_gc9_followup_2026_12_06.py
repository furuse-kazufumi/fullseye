"""GC9 documentation-lane regression tests / GC9 の文書レーン回帰試験。"""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_fs_gc1_does_not_publish_cf1_affine_refusal_contract():
    """The lane must not promise affine refusals it does not implement.

    このレーンのコードにない affine の拒否条件を CHANGELOG とヘルプへ
    再び書き戻さないことを確かめる。
    """
    files = [
        ROOT / "CHANGELOG.md",
        ROOT / "astrostack.py",
        ROOT / "docs/ops/astrostack/align/frame_align.md",
        *sorted((ROOT / "studio_assets/op_help/astrostack").glob("frame_align*.html")),
    ]
    unsupported = (
        "vector_to_aniso`・`vector_to_hom_mat2d`・`vector_field_to_hom_mat2d`",
        "model=\"affine\" で内点が 3 組未満または一直線の場合",
        "model=&quot;affine&quot;</code> requires at least 3 inlier correspondences",
    )
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert not any(fragment in text for fragment in unsupported), path


def test_fs_gc1_keeps_the_claims_implemented_by_this_lane():
    """GC8's implemented contracts remain documented / 実装済みの契約は残す。"""
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "`vector_field_to_hom_mat2d` は 1 行/1 列の場を `ValueError`" in changelog
    assert "`point_line_to_hom_mat2d` はゼロ・非有限の方向を断る" in changelog
