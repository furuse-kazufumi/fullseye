"""名刺の絵から ViEW2026 の展示へ辿る導線の回帰試験。"""
from __future__ import annotations

import json
import re
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
VIEW = DOCS / "view2026"
DATA = VIEW / "exhibits.json"
LANGS = ("ja", "en", "zh", "tw", "ko", "de", "hi", "fr")
NEW_EXHIBITS = ("anatomical_hand", "science_dino_three_views")
SECTION_ID = "business-card-pictures"


def _data() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def _page(lang: str) -> str:
    path = VIEW / "more.md" if lang == "ja" else VIEW / lang / "more.md"
    return path.read_text(encoding="utf-8")


def _section(page: str) -> str:
    start = page.index(f'<section id="{SECTION_ID}"')
    return page[start:page.index("</section>", start) + len("</section>")]


def test_business_card_ledger_preserves_twelve_positions_and_fail_closed_exclusion() -> None:
    rows = _data()["business_cards"]
    assert [row["position"] for row in rows] == list(range(1, 13))
    assert len({row["position"] for row in rows}) == 12

    excluded = [row for row in rows if not row["published"]]
    assert [(row["position"], row["id"]) for row in excluded] == [(6, "bin_picking"), (11, "fly_xray")]
    assert "Fullseye" in excluded[0]["reason_ja"]
    assert "Franka Panda" in excluded[0]["reason_ja"]
    assert "公開展示が無い" in excluded[1]["reason_ja"]
    assert all("target_id" not in row and "thumb_path" not in row for row in excluded)


def test_no_card_picture_shows_media_that_fullseye_did_not_process() -> None:
    """700 筋の活性の絵は再エンコードだけで Fullseye の処理を通っていない(tools/gen_evis_media.py の legacy)。
    ViEW のページは Fullseye の事例だけを載せるので、名刺の絵でも出さない。同じヒューマノイドの展示の絵で結ぶ。"""
    row = [r for r in _data()["business_cards"] if r["position"] == 7][0]
    assert row["published"] and row["target_id"] == "evis_stereo_depth"
    assert row["thumb_path"] == "view2026/thumbs/evis_stereo_depth.jpg"
    assert "Fullseye の処理を通っていない" in row["source_note_ja"]
    legacy = (ROOT / "tools" / "gen_evis_media.py").read_text(encoding="utf-8")
    assert "no Fullseye processing" in legacy, "legacy の断り書きが変わった。7 枚目の扱いを見直す"
    for lang in LANGS:
        assert "evis_muscle_heatmap" not in _page(lang), lang


def test_published_card_pictures_link_to_real_exhibits_in_every_language() -> None:
    data = _data()
    rows = [row for row in data["business_cards"] if row["published"]]
    assert len(rows) == 10
    for lang in LANGS:
        page = _page(lang)
        section = _section(page)
        assert data["ui"]["business_cards_h"][lang] in section
        assert data["ui"]["business_cards_intro"][lang] in section
        assert section.count('class="vcard-picture"') == len(rows)
        for row in rows:
            anchor = row["target_anchor"]
            assert f'href="#{anchor}"' in section, (lang, row["position"])
            assert page.count(f'id="{anchor}"') == 1, (lang, row["position"], anchor)


def test_card_thumbnails_are_lazy_sized_and_under_400_kb() -> None:
    rows = [row for row in _data()["business_cards"] if row["published"]]
    total = 0
    for row in rows:
        path = DOCS / row["thumb_path"]
        assert path.is_file(), path
        total += path.stat().st_size
        with Image.open(path) as image:
            assert image.width > 0 and image.height > 0
    assert total <= 400_000, total

    for lang in LANGS:
        section = _section(_page(lang))
        images = re.findall(r"<img [^>]+>", section)
        assert len(images) == len(rows)
        assert all('loading="lazy"' in image for image in images)
        assert all('width="200"' in image and 'height="200"' in image for image in images)


def test_new_card_exhibits_use_existing_assets_and_short_visible_copy() -> None:
    data = _data()
    exhibits = {row["id"]: row for row in data["exhibits"]}
    for exhibit_id in NEW_EXHIBITS:
        row = exhibits[exhibit_id]
        assert row["tier"] == "more"
        assert row["source_url"].startswith(
            "https://github.com/furuse-kazufumi/fullseye/blob/master/"
        )
        assert (DOCS / row["media_path"]).is_file()
        assert (VIEW / "thumbs" / f"{exhibit_id}.jpg").is_file()
        assert set(row["label"]) == set(LANGS)
        assert set(row["lead"]) == set(LANGS)
        assert set(row["see"]) == set(LANGS)
        for lang in LANGS:
            ceiling = 120 if lang == "ja" else 240
            visible = re.split(r"(?<=[.!?。！？।])\s*", row["lead"][lang], maxsplit=1)[0]
            assert len(visible) <= ceiling, (exhibit_id, lang, len(visible))


def test_dinosaur_exhibit_keeps_three_views_and_bin_pick_stays_unpublished() -> None:
    data = _data()
    exhibits = {row["id"]: row for row in data["exhibits"]}
    dinosaur = exhibits["science_dino_three_views"]
    paths = [dinosaur["media_path"]] + [item["path"] for item in dinosaur["detail_media"]]
    assert paths == [
        "articles/assets/science_dino_terrain.png",
        "articles/assets/science_dino_xray.png",
        "articles/assets/science_dino_skeleton.png",
    ]
    assert all((DOCS / path).is_file() for path in paths)

    assert "phai_bin_pick" not in {row["id"] for row in data["exhibits"]}
    for lang in LANGS:
        page = _page(lang)
        assert "phai_bin_pick_still.png" not in page
        assert "phai_bin_pick.mp4" not in page
        block_start = page.index('id="d-science-dino-three-views"')
        block = page[block_start:page.find('\n<a id="d-', block_start + 1)]
        for path in paths:
            assert path in block
