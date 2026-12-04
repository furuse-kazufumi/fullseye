#!/usr/bin/env python3
"""Build the short story GIFs used by the ViEW2026 2-D exhibits.

Frame selection is deliberately mechanical and reviewable.  The current exhibit media is
always frame 1 (the cover).  If the caption ledger lists ``story_figures`` (figure names),
those follow the cover in that order.  Otherwise, from the remaining raster figures, in ``figures.json`` order,
we keep the earliest scene/raw/input, process/intermediate, result/truth/error, and
limit/failure figure suggested by its file/name; unfilled slots are spread through the
remaining ordered figures.  Thus the cover still works when animation is stopped, while
the following frames read as scene -> processing -> result -> truth/error -> limit.  A
PoC with only one or two usable raster figures remains static; three figures are retained
when that is all the author supplied, rather than duplicating a frame to reach four.

Japanese and English paths are both made for the page contract, although the frames carry
no generated heading: the source figures already identify themselves.  Progress is shown
only by bitmap dots.  GIFs are only rewritten when the selected source digest changes,
avoiding Pillow-version byte drift while still making stale inputs regenerate.

English frames (2026-11-23).  Every page except the Japanese one shows the ``en`` GIF, and the
PoC figures carry Japanese labels.  For a PoC listed in ``docs/view2026/figure_text.json`` (made
by ``tools/audit_view2026_figure_text.py``, which runs the PoC and records the strings drawn
for each figure), the ``en`` GIF is chosen by the same rules from the figures whose text is
English, bilingual or absent.  A figure changed since the audit counts as not English-ready
(fail-closed).  With one or two such figures the ``en`` page shows the first of them as a
still; with none, the ``en`` page keeps the Japanese frames and the ledger states the
limitation (``en.text``).  PoCs not in the audit keep the Japanese frames (``not_audited``).
"""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageSequence

try:
    from tools.poc_collection import validate_view_roster
except ModuleNotFoundError:  # ``py tools/gen_view2026_story_gifs.py``
    from poc_collection import validate_view_roster  # type: ignore[no-redef]

try:
    from tools.gen_view2026_thumbs import (
        DOCS as THUMB_DOCS,
        SIZE as THUMB_SIZE,
        SPEC as THUMB_SPEC,
        _contain_square,
        _load as _load_thumb_source,
        _square,
        thumbnail_specs,
    )
except ModuleNotFoundError:  # ``py tools/gen_view2026_story_gifs.py``
    from gen_view2026_thumbs import (  # type: ignore[no-redef]
        DOCS as THUMB_DOCS,
        SIZE as THUMB_SIZE,
        SPEC as THUMB_SPEC,
        _contain_square,
        _load as _load_thumb_source,
        _square,
        thumbnail_specs,
    )
try:
    from tools.audit_view2026_figure_text import ENGLISH_READY
except ModuleNotFoundError:  # ``py tools/gen_view2026_story_gifs.py``
    from audit_view2026_figure_text import ENGLISH_READY  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
VIEW = ROOT / "docs" / "view2026"
ASSETS = ROOT / "docs" / "articles" / "assets" / "poc"
EXHIBITS = VIEW / "exhibits.json"
CAPTIONS = ROOT / "docs" / "articles" / "exhibits" / "poc_captions.json"
LEDGER = VIEW / "story_gifs.json"
#: 図ごとに描いた文字の監査(tools/audit_view2026_figure_text.py が書く)。英語版のコマ選びに使う。
FIGURE_TEXT = VIEW / "figure_text.json"
#: 英語版のコマの状態(台帳の ``en.text``)。
EN_NOT_AUDITED = "not_audited"
EN_FRAMES = "english_ready_frames"
EN_STILL = "english_ready_still"
EN_LIMITATION = "limitation_japanese_text_in_every_figure"
#: 英語版の GIF に要るコマの最少数(これ未満なら英語に読める最初の 1 枚を静止画で出す)。
EN_MIN_FRAMES = 3
#: 英語版の表紙を、日本語版の表紙もサムネイルの元も使えないときに名前で探す語。
EN_COVER_WORD = "cover"
WIDTH = 720
HEIGHT = 720
PROGRESS_HEIGHT = 30
CONTENT_HEIGHT = HEIGHT - PROGRESS_HEIGHT
MAX_BYTES = 2_500_000
MAX_FRAMES = 6
COLOR_MAD_LIMIT = 6.0
FIRST_MS = 2500
OTHER_MS = 1600
MIN_ASPECT = 0.42
MAX_ASPECT = 2.40
# 表・数表だけの図については、第3版で除外した30図を閾値変更後も復活させない。
PREVIOUS_MIN_ASPECT = 0.60
PREVIOUS_MAX_ASPECT = 1.67
END_BAND_FRACTION = 0.15
TITLE_BAND_FRACTION = 0.12
HIGH_FREQUENCY_THRESHOLD = 64
MIN_LAPLACIAN_DENSITY = 0.0005
MIN_CONTENT_FRACTION = 0.36
RASTER = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
#: カード媒体と物語の表紙を分ける例。偏光はカードで結果の3枚比較(09)を見せ、物語は320 pxでも読める2枚比較(10)から始める。
#: 動きが主の展示でも、静止画の表紙(サムネイルと同じ図)から物語の GIF を作る目玉(2026-11-23)。
MOTION_STORY_COVERS = {"poc_registration_basin": "07_real_scan_still.png",
                       "poc_interferometry_step": "10_csi_scan_still.png",
                       "poc_lidar_terrain_change": "15_real_dod_still.png"}
#: 太陽電池 EL はカードの図(6 枚組)の切り出しが説明の無い橙の大円になっていたので、PoC が書く
#: 日英併記の表紙(real_cover)から始める(2026-11-23)。
COVER_OVERRIDES = {"poc_polarization_specular": "10_glare_cover.png",
                   "poc_solar_el_inspection": "15_real_cover.png",
                   **MOTION_STORY_COVERS}
EYE_CATCHERS = """poc_phase_measuring_deflectometry poc_industrial_oct
poc_hyperspectral_foreign_matter poc_thin_film_reflectometry poc_cad_scan_deviation
poc_telecentric_metrology poc_tem_ctf_thon_rings poc_virtual_sem_kv_cd_bse
poc_dual_energy_xray poc_weld_radiograph_porosity poc_good_sample_variation_model
poc_code_matching_breakdown poc_fourier_ptychography poc_photoelasticity""".split()

ROLE_WORDS = (
    ("scene", "raw", "input", "sample", "photo", "image", "scan", "radiograph", "bscan"),
    ("process", "intermediate", "filter", "unwrap", "profile", "spectrum", "map", "recovery"),
    ("result", "detect", "recon", "measure", "output", "truth", "error", "residual", "compare", "vs"),
    ("limit", "failure", "break", "cliff", "ambigu", "bias", "noise", "sweep", "tradeoff"),
)


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _is_target(e: dict, caption: dict, figures: list[dict], excluded_anim3d: set[str]) -> bool:
    """2-D still-led exhibit, including motion cards whose caption ledger names a still."""
    ext = Path(e.get("media", "")).suffix.lower()
    named = caption.get("figure")
    named_still = any(f.get("name") == named and not f.get("animated") and
                      Path(f.get("file", "")).suffix.lower() in RASTER for f in figures)
    return e["id"] not in excluded_anim3d and (e["id"] in EYE_CATCHERS or
            e["id"] in MOTION_STORY_COVERS or not e.get("motion") or ext in RASTER or named_still)


def _usable(row: dict, folder: Path) -> bool:
    p = folder / row.get("file", "")
    return (not row.get("animated")) and p.suffix.lower() in RASTER and p.is_file()


def choose_frames(figures: list[dict], representative: str, folder: Path) -> list[dict]:
    """Choose cover first, then scene -> process -> result/truth/error -> limit.

    Figure order is the tie-breaker for every role.  Empty role slots are filled by
    evenly spaced figures in original order; the same file can never be selected twice.
    """
    usable = [f for f in figures if _usable(f, folder)]
    cover = next((f for f in figures if f.get("file") == representative and
                  (folder / f.get("file", "")).is_file()), None)
    if cover is None:
        return []
    rest = [f for f in usable if f is not cover]
    wanted: list[dict] = []
    for words in ROLE_WORDS:
        hit = next((f for f in rest if f not in wanted and any(
            w in (str(f.get("name", "")) + " " + str(f.get("file", ""))).lower() for w in words)), None)
        if hit is not None:
            wanted.append(hit)
    left = [f for f in rest if f not in wanted]
    room = MAX_FRAMES - 1 - len(wanted)
    if room > 0 and left:
        if len(left) <= room:
            wanted += left
        else:
            idx = [round(i * (len(left) - 1) / max(1, room - 1)) for i in range(room)]
            wanted += [left[i] for i in dict.fromkeys(idx)]
    order = {id(f): i for i, f in enumerate(figures)}
    return [cover] + sorted(wanted, key=lambda f: order[id(f)])[: MAX_FRAMES - 1]


def chosen_frames(figures: list[dict], representative: str, folder: Path,
                  story_figures=None) -> list[dict]:
    """台帳(poc_captions.json)が ``story_figures`` で図の名前を順に指定していれば、表紙の後ろを
    その順で並べる(★2026-11-08: 実写に作り直した PoC で、名前の役割語で選ぶと合成の図が先に
    拾われ、表紙だけ実写で 2 コマ目以降が合成に戻った)。指定が無ければ :func:`choose_frames`。
    指定した名前が無い・使えない図・表紙と同じ図・重複・表紙の後ろに入りきらない個数
    (``MAX_FRAMES - 1`` を超える)は、黙って飛ばしたり切り捨てたりせず止める。
    """
    if not story_figures:
        return choose_frames(figures, representative, folder)
    cover = next((f for f in figures if f.get("file") == representative and
                  (folder / f.get("file", "")).is_file()), None)
    if cover is None:
        return []
    names = list(story_figures)
    if len(names) > MAX_FRAMES - 1:
        raise SystemExit("story_figures が %d 個(表紙の後ろは %d 個まで、黙って切り捨てない): %s"
                         % (len(names), MAX_FRAMES - 1, folder))
    if len(set(names)) != len(names):
        raise SystemExit("story_figures に同じ名前が重なっている: %s (%s)" % (names, folder))
    out = [cover]
    for name in names:
        hit = next((f for f in figures if f.get("name") == name), None)
        if hit is None or not _usable(hit, folder) or hit is cover:
            raise SystemExit("story_figures の %r が figures.json に無いか使えない(%s)" % (name, folder))
        out.append(hit)
    return out


def _cover_file(exhibit: dict, caption: dict, figures: list[dict], folder: Path) -> str | None:
    """Prefer the current still media, then the caption ledger's principal still, then figure 1."""
    override = COVER_OVERRIDES.get(exhibit.get("id"))
    exact_override = next((f for f in figures if f.get("file") == override and _usable(f, folder)), None)
    if exact_override:
        return exact_override["file"]
    media = exhibit.get("media", "")
    exact = next((f for f in figures if f.get("file") == media and _usable(f, folder)), None)
    if exact:
        return exact["file"]
    named = next((f for f in figures if f.get("name") == caption.get("figure") and _usable(f, folder)), None)
    if named:
        return named["file"]
    stem = Path(media).stem
    animated = next((f for f in figures if Path(f.get("file", "")).stem == stem and
                     (folder / f.get("file", "")).is_file()), None)
    if animated:
        return animated["file"]
    first = next((f for f in figures if _usable(f, folder)), None)
    return first["file"] if first else None


def _prepared_image(path: Path, crop: list[int] | tuple[int, int, int, int] | None = None) -> Image.Image:
    with Image.open(path) as im:
        im = im.convert("RGB")
        if crop is not None:
            x, y, w, h = crop
            im = im.crop((x, y, x + w, y + h))
        scale = min(WIDTH / im.width, CONTENT_HEIGHT / im.height)
        size = (max(1, round(im.width * scale)), max(1, round(im.height * scale)))
        if size != im.size:
            im = im.resize(size, Image.Resampling.LANCZOS)
        return im.copy()


def _laplacian(gray: np.ndarray) -> np.ndarray:
    """4近傍 Laplacian の絶対値。外周は文字判定にも使わないので0にする。"""
    lap = np.zeros(gray.shape, dtype=np.int32)
    lap[1:-1, 1:-1] = np.abs(
        4 * gray[1:-1, 1:-1] - gray[:-2, 1:-1] - gray[2:, 1:-1]
        - gray[1:-1, :-2] - gray[1:-1, 2:]
    )
    return lap


def _has_text_like_detail(gray: np.ndarray, minimum_tiles: int = 3) -> bool:
    """一様な背景上に並ぶ、文字らしい小さく疎な高周波の塊を見る。"""
    if min(gray.shape, default=0) < 3:
        return False
    strong = _laplacian(gray) >= HIGH_FREQUENCY_THRESHOLD
    # 画像解像度に比例した小区画で見る。文字は同色の地に疎な字画が並ぶ。
    # 写真の粒・物体の輪郭は、地が一様でないか、小区画が列を作らない。
    tile = max(6, min(gray.shape) // 24)
    height = (strong.shape[0] // tile) * tile
    width = (strong.shape[1] // tile) * tile
    if height == 0 or width == 0:
        return False
    shape = (height // tile, tile, width // tile, tile)
    counts = strong[:height, :width].reshape(shape).sum(axis=(1, 3))
    samples = gray[:height, :width].reshape(shape).transpose(0, 2, 1, 3)
    median = np.median(samples, axis=(2, 3), keepdims=True)
    uniform_background = (np.abs(samples - median) <= 12).mean(axis=(2, 3)) >= 0.65
    small_blobs = ((counts >= 2) & (counts <= max(3, tile * tile // 2)) &
                   uniform_background)
    if int(small_blobs.sum()) < minimum_tiles:
        return False
    # 3字画以上が近接して横書きまたは縦書きの列を作ることを要求する。
    for line in small_blobs:
        if len(line) >= 3 and np.convolve(line, np.ones(min(5, len(line)), dtype=int),
                                          mode="valid").max(initial=0) >= 3:
            return True
    for line in small_blobs.T:
        if len(line) >= 3 and np.convolve(line, np.ones(min(5, len(line)), dtype=int),
                                          mode="valid").max(initial=0) >= 3:
            return True
    return False


def _dense_crop(im: Image.Image) -> tuple[list[int] | None, float, str | None]:
    """極端比率の図から、題と端の文字を守った内容量最大の窓を選ぶ。"""
    gray = np.asarray(im.convert("L"), dtype=np.int16)
    h, w = gray.shape
    lap = _laplacian(gray)
    if w / h > MAX_ASPECT:
        crop_w = min(w, max(1, int(MAX_ASPECT * h)))
        scores = np.convolve(lap.sum(axis=0, dtype=np.int64),
                             np.ones(crop_w, dtype=np.int64), mode="valid")
        band = max(1, round(END_BAND_FRACTION * w))
        title_h = max(1, round(TITLE_BAND_FRACTION * h))
        protect_left = _has_text_like_detail(gray[title_h:, :band])
        protect_right = _has_text_like_detail(gray[title_h:, w - band:])
        if protect_left and protect_right:
            return None, 0.0, "protected_both_edges"
        x = 0 if protect_left else w - crop_w if protect_right else int(np.argmax(scores))
        y, crop_h = 0, h
        score = int(scores[x])
    elif w / h < MIN_ASPECT:
        crop_h = min(h, max(1, int(w / MIN_ASPECT)))
        scores = np.convolve(lap.sum(axis=1, dtype=np.int64),
                             np.ones(crop_h, dtype=np.int64), mode="valid")
        band = max(1, round(END_BAND_FRACTION * h))
        protect_top = _has_text_like_detail(gray[:band, :])
        protect_bottom = _has_text_like_detail(gray[h - band:, :])
        if protect_top and protect_bottom:
            return None, 0.0, "protected_both_edges"
        y = 0 if protect_top else h - crop_h if protect_bottom else int(np.argmax(scores))
        x, crop_w = 0, w
        score = int(scores[y])
    else:
        return None, 0.0, None
    # 全高を残す横長図でも、内容量だけで左右を選ぶと中央の題が丸ごと窓外に
    # なることがある。縦長図では上端を切り得るので同じ検査がそのまま効く。
    title_h = max(1, round(TITLE_BAND_FRACTION * h))
    source_has_title = _has_text_like_detail(gray[:title_h, :], minimum_tiles=24)
    crop_has_title = y < title_h and _has_text_like_detail(
        gray[y:min(y + crop_h, title_h), x:x + crop_w], minimum_tiles=24)
    if source_has_title and not crop_has_title:
        return None, 0.0, "title_band_missing"
    density = score / (1020.0 * crop_w * crop_h)
    return [x, y, crop_w, crop_h], density, None


def _text_only_name(row: dict) -> bool:
    """切り出すと列や文章の断片にしかならない明示的な表・数表を見分ける。"""
    tokens = set(Path(row.get("file", "")).stem.lower().split("_"))
    return bool(tokens & {"table", "numbers"})


def _plan_rows(pid: str, rows: list[dict], thumbnail: bool = True) -> tuple[list[dict], list[dict]]:
    """先頭にサムネ仕様を付け(``thumbnail=False`` なら付けない)、以後の極端比率だけ内容の濃い窓へ切り出す。"""
    specs, contained = thumbnail_specs()
    by_id = {thumb_pid: (rel, frame, crop) for thumb_pid, rel, frame, crop in specs}
    planned = [dict(rows[0])]
    if thumbnail and pid in by_id:
        rel, frame, crop = by_id[pid]
        planned[0]["_thumbnail"] = {
            "source": rel,
            "frame": frame,
            "crop": list(crop) if crop is not None else None,
            "mode": "contain" if pid in contained else "square",
            "rendered": "view2026/thumbs/%s.jpg" % pid,
        }
    excluded = []
    for row in rows[1:]:
        candidate = dict(row)
        with Image.open(ASSETS / pid / row["file"]) as source:
            ratio = source.width / source.height
            if ratio < MIN_ASPECT or ratio > MAX_ASPECT:
                crop, density, contain_reason = _dense_crop(source)
            else:
                crop, density, contain_reason = None, 0.0, None
        was_previous_crop = ratio < PREVIOUS_MIN_ASPECT or ratio > PREVIOUS_MAX_ASPECT
        if was_previous_crop and _text_only_name(row):
            excluded.append({"file": row["file"], "reason": "crop_text_only",
                             "source_aspect": round(ratio, 6)})
            continue
        if crop is not None and density < MIN_LAPLACIAN_DENSITY:
            excluded.append({"file": row["file"], "reason": "crop_content_below_threshold",
                             "source_aspect": round(ratio, 6),
                             "laplacian_density": round(density, 8)})
            continue
        if crop is not None:
            candidate["crop"] = crop
            candidate["source_aspect"] = round(ratio, 6)
            candidate["laplacian_density"] = round(density, 8)
        elif was_previous_crop:
            candidate["contain_reason"] = contain_reason or "aspect_within_2_4"
            candidate["source_aspect"] = round(ratio, 6)
        planned.append(candidate)
    return planned, excluded


def _prepared_row(row: dict, folder: Path) -> Image.Image:
    thumb = row.get("_thumbnail")
    if thumb:
        source = _load_thumb_source(THUMB_DOCS / thumb["source"], thumb["frame"])
        if thumb["mode"] == "contain":
            preview = _contain_square(source, THUMB_SIZE)
        else:
            preview = _square(source, thumb["crop"], THUMB_SIZE)
        # JPEG 圧縮後のサムネそのものを拡大し、320 px に戻したときの色も揃える。
        rendered = THUMB_DOCS / thumb["rendered"]
        with Image.open(rendered) as saved:
            saved = saved.convert("RGB")
            if saved.size != preview.size:
                raise ValueError("サムネイルの寸法が仕様と違う: %s" % rendered)
            return saved.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    return _prepared_image(folder / row["file"], row.get("crop"))


def _progress_dot(filled: bool, size: int = 11) -> Image.Image:
    """Return a tiny deterministic bitmap circle without invoking a text/drawing API."""
    centre = (size - 1) / 2
    outer2 = centre * centre
    inner2 = (centre - 2) * (centre - 2)
    dark, white = (35, 42, 55), (255, 255, 255)
    pixels = []
    for y in range(size):
        for x in range(size):
            radius2 = (x - centre) ** 2 + (y - centre) ** 2
            pixels.append(dark if radius2 <= outer2 and (filled or radius2 >= inner2) else white)
    dot = Image.new("RGB", (size, size), white)
    dot.putdata(pixels)
    return dot


def _render(rows: list[dict], folder: Path) -> tuple[list[Image.Image], list[dict]]:
    pictures = [_prepared_row(r, folder) for r in rows]
    frames, meta = [], []
    for i, (row, picture) in enumerate(zip(rows, pictures)):
        canvas = Image.new("RGB", (WIDTH, HEIGHT), "white")
        if row.get("_thumbnail"):
            x, y = (WIDTH - picture.width) // 2, (HEIGHT - picture.height) // 2
        else:
            x, y = (WIDTH - picture.width) // 2, (CONTENT_HEIGHT - picture.height) // 2
        canvas.paste(picture, (x, y))
        dot_size, gap = 11, 7
        strip_width = len(rows) * dot_size + (len(rows) - 1) * gap
        dot_x = (WIDTH - strip_width) // 2
        dot_y = CONTENT_HEIGHT + (PROGRESS_HEIGHT - dot_size) // 2
        for j in range(len(rows)):
            canvas.paste(_progress_dot(j <= i, dot_size), (dot_x + j * (dot_size + gap), dot_y))
        frames.append(canvas)
        item = {"file": row["file"], "content_box": [x, y, picture.width, picture.height]}
        if row.get("crop") is not None:
            item.update(crop=row["crop"], source_aspect=row["source_aspect"],
                        laplacian_density=row["laplacian_density"])
        elif row.get("contain_reason"):
            item.update(contain_reason=row["contain_reason"], source_aspect=row["source_aspect"])
        if row.get("_thumbnail"):
            item["thumbnail"] = row["_thumbnail"]
        meta.append(item)
    return frames, meta


def _encode(frames: list[Image.Image]) -> bytes:
    pal = [f.quantize(colors=256, method=Image.Quantize.MEDIANCUT,
                      dither=Image.Dither.NONE) for f in frames]
    out = io.BytesIO()
    pal[0].save(out, format="GIF", save_all=True, append_images=pal[1:], loop=0,
                duration=[FIRST_MS] + [OTHER_MS] * (len(pal) - 1), disposal=2,
                optimize=True, comment=b"ViEW2026 story GIF")
    return out.getvalue()


def _decoded(blob: bytes) -> list[Image.Image]:
    with Image.open(io.BytesIO(blob)) as im:
        return [f.convert("RGB").copy() for f in ImageSequence.Iterator(im)]


def _mad(a: Image.Image, b: Image.Image) -> float:
    aa, bb = a.tobytes(), b.tobytes()
    return sum(abs(x - y) for x, y in zip(aa, bb)) / len(aa)


def _content_mads(decoded: list[Image.Image], meta: list[dict], folder: Path) -> list[float]:
    """Measure palette loss on the source-picture rectangle, never diluted by white padding."""
    out = []
    for frame, row in zip(decoded, meta):
        x, y, w, h = row["content_box"]
        prepared = dict(row)
        if "thumbnail" in prepared:
            prepared["_thumbnail"] = prepared["thumbnail"]
        source = _prepared_row(prepared, folder)
        out.append(_mad(source, frame.crop((x, y, x + w, y + h))))
    return out


def _digest(rows: list[dict], folder: Path, lang: str, version: str = "story-v9-protected-crop") -> str:
    h = hashlib.sha256()
    h.update((lang + "|" + version + "|" + json.dumps(rows, ensure_ascii=False, sort_keys=True)).encode("utf-8"))
    for row in rows:
        h.update((folder / row["file"]).read_bytes())
        if row.get("_thumbnail"):
            h.update((THUMB_DOCS / row["_thumbnail"]["source"]).read_bytes())
            h.update((THUMB_DOCS / row["_thumbnail"]["rendered"]).read_bytes())
    return h.hexdigest()


def _write_gif(path: Path, rows: list[dict], folder: Path, lang: str,
               old: dict | None) -> tuple[dict | None, str | None, list[dict]]:
    digest = _digest(rows, folder, lang)
    if (old and old.get("source_sha256") == digest and path.is_file() and
            [x.get("file") for x in old.get("frames", [])] == [x["file"] for x in rows] and
            all("label" not in x and "shown_label" not in x for x in old.get("frames", []))):
        decoded = _decoded(path.read_bytes())
        if len(decoded) == len(rows) and all(x.size == (WIDTH, HEIGHT) for x in decoded):
            diffs = _content_mads(decoded, old["frames"], folder)
            if max(diffs, default=0.0) > COLOR_MAD_LIMIT:
                return None, "color_mad_over_%.1f" % COLOR_MAD_LIMIT, rows
            # ★キャッシュ命中時は台帳の数値を書き換えない。color_mad は commit 済み GIF を復号して
            #   元図を再標本化した差で、Pillow の版が違う CI では 4 桁目が動き、台帳だけが drift した
            #   (PR #227、2026-11-01: 手元は差ゼロ、CI は story_gifs.json だけ食い違う)。
            #   ここでは限度を越えていないことだけ確かめ、数値は描画した機械の値を保つ。
            return dict(old, source_sha256=digest), None, rows
    frames, meta = _render(rows, folder)
    blob = _encode(frames)
    while len(blob) > MAX_BYTES and len(rows) > 3:
        rows = rows[:-1]
        frames, meta = _render(rows, folder)
        blob = _encode(frames)
        digest = _digest(rows, folder, lang)
    if len(blob) > MAX_BYTES:
        return None, "capacity_over_2_5_mb", rows
    decoded = _decoded(blob)
    diffs = _content_mads(decoded, meta, folder)
    if len(decoded) != len(frames):
        return None, "gif_frame_coalescing", rows
    if max(diffs, default=0.0) > COLOR_MAD_LIMIT:
        return None, "color_mad_over_%.1f" % COLOR_MAD_LIMIT, rows
    path.write_bytes(blob)
    return {"path": path.relative_to(ROOT / "docs").as_posix(), "frames": meta,
            "frame_count": len(meta), "durations_ms": [FIRST_MS] + [OTHER_MS] * (len(meta) - 1),
            "bytes": len(blob), "color_mad": [round(x, 4) for x in diffs],
            "max_color_mad": round(max(diffs, default=0.0), 4), "source_sha256": digest}, None, rows


def _english_ready(pid: str, text_ledger: dict) -> dict[str, str] | None:
    """図の名前 -> 監査の区分。英語に読める図だけでなく全図を返す(除いた理由を台帳に書くため)。

    監査していない PoC は ``None``。監査の後に図のバイトが変わったものは ``changed_since_audit``、
    監査の実行が描いた図と repo の図のバイトが違ったもの(記録した文字が repo の図の文字だと言えない)は
    ``not_reproduced_by_audit`` にする(どちらも英語に読めるとは数えない = fail-closed)。
    """
    entry = text_ledger.get(pid)
    if entry is None:
        return None
    out = {}
    for name, row in entry.get("figures", {}).items():
        path = ASSETS / pid / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row.get("sha256"):
            out[name] = "changed_since_audit"
        elif row.get("same_bytes_as_audit_run") is not True:
            out[name] = "not_reproduced_by_audit"
        else:
            out[name] = str(row.get("class"))
    return out


def _thumb_source_file(pid: str) -> str | None:
    """サムネイルの元がこの PoC の図ならその名前。別の場所の画像か、仕様が無ければ ``None``。"""
    specs, _contained = thumbnail_specs()
    prefix = "articles/assets/poc/%s/" % pid
    for thumb_pid, rel, _frame, _crop in specs:
        if thumb_pid == pid:
            return rel[len(prefix):] if rel.startswith(prefix) else None
    return None


def _has_thumb_spec(pid: str) -> bool:
    specs, _contained = thumbnail_specs()
    return any(thumb_pid == pid for thumb_pid, _rel, _frame, _crop in specs)


def _english_rows(pid: str, cover: str, figures: list[dict], folder: Path, caption: dict,
                  classes: dict[str, str]) -> tuple[list[dict], list[dict]]:
    """英語版のコマ(計画済み)と、計画で外れたコマ。英語に読める図だけで同じ規則で選ぶ。"""
    ready = {name for name, cls in classes.items() if cls in ENGLISH_READY}
    ok_figs = [f for f in figures if f.get("file") in ready]
    usable_ready = [f["file"] for f in ok_figs if _usable(f, folder)]
    # 表紙の順: 日本語版と同じ表紙 > サムネイルの元 > 名前が表紙(cover)の図 > 図の順で最初の図。
    # (照明の円錐は日英併記の表紙 07_cone_cover が英語に読めるのに、図の順の最初の 04 が表紙になっていた)
    thumb_source = _thumb_source_file(pid)
    candidates = ([cover] if cover in ready else []) + \
        [x for x in (thumb_source,) if x in usable_ready] + \
        [x for x in usable_ready if EN_COVER_WORD in x.lower()] + usable_ready
    en_cover = candidates[0] if candidates else None
    if en_cover is None:
        return [], []
    by_name = {f.get("name"): f.get("file") for f in figures}
    story = [n for n in (caption.get("story_figures") or [])
             if by_name.get(n) in ready and by_name.get(n) != en_cover]
    rows = chosen_frames(ok_figs, en_cover, folder, story or None)
    if not rows:
        return [], []
    use_thumb = en_cover == cover and (not _has_thumb_spec(pid) or thumb_source in ready)
    return _plan_rows(pid, rows, thumbnail=use_thumb)


def main() -> int:
    data = _json(EXHIBITS)
    bad_roster = validate_view_roster(data)
    if bad_roster:
        raise SystemExit("ViEW2026 roster validation failed: " + "; ".join(bad_roster))
    all_rows = {e["id"]: e for e in data["all"]}
    cap_rows = {x["id"]: x for x in _json(CAPTIONS)["exhibits"]}
    excluded_anim3d = {e["id"] for e in data["exhibits"] if e.get("category") == "anim3d"}
    figure_rows = {}
    for e in data["all"]:
        p = ASSETS / e["id"] / "figures.json"
        figure_rows[e["id"]] = _json(p) if p.is_file() else []
    targets = [e for e in data["all"] if _is_target(
        e, cap_rows.get(e["id"], {}), figure_rows[e["id"]], excluded_anim3d)]
    rank = {name: i for i, name in enumerate(EYE_CATCHERS)}
    targets.sort(key=lambda e: (rank.get(e["id"], len(rank)), list(all_rows).index(e["id"])))
    old = _json(LEDGER).get("entries", {}) if LEDGER.is_file() else {}
    text_ledger = _json(FIGURE_TEXT).get("entries", {}) if FIGURE_TEXT.is_file() else {}
    entries = {}
    for exhibit in targets:
        pid, folder = exhibit["id"], ASSETS / exhibit["id"]
        base = {"representative": exhibit.get("media", ""), "status": "static"}
        fig_path = folder / "figures.json"
        if not fig_path.is_file():
            entries[pid] = {**base, "reason": "figures_json_missing"}; continue
        figures = figure_rows[pid]
        cover = _cover_file(exhibit, cap_rows.get(pid, {}), figures, folder)
        selected = chosen_frames(figures, cover or "", folder, cap_rows.get(pid, {}).get("story_figures"))
        if len(selected) <= 2:
            entries[pid] = {**base, "reason": "two_or_fewer_raster_figures", "usable_figures": len(selected)}; continue
        if not selected:
            entries[pid] = {**base, "reason": "representative_not_a_static_figure"}; continue
        selected, excluded_frames = _plan_rows(pid, selected)
        if len(selected) <= 2:
            for lang in ("ja", "en"):
                path = folder / ("story.%s.gif" % lang)
                if path.exists():
                    path.unlink()
            entries[pid] = {**base, "reason": "two_or_fewer_readable_frames_after_crop",
                            "selected": [x["file"] for x in selected],
                            "excluded_frames": excluded_frames,
                            "usable_figures": len(selected)}
            continue
        item = {**base, "selected": [x["file"] for x in selected],
                "excluded_frames": excluded_frames, "variants": {}}
        if selected[0].get("_thumbnail"):
            item["thumbnail"] = selected[0]["_thumbnail"]
        # 英語版(日本語以外の全ページ)のコマ。監査の無い PoC は日本語版と同じコマ。
        classes = _english_ready(pid, text_ledger)
        en_excluded: list[dict] = []
        if classes is None:
            en_rows, en_text = selected, EN_NOT_AUDITED
        else:
            en_rows, en_excluded = _english_rows(pid, selected[0]["file"], figures, folder,
                                                 cap_rows.get(pid, {}), classes)
            if not en_rows:
                en_rows, en_text = selected, EN_LIMITATION
            elif len(en_rows) < EN_MIN_FRAMES:
                en_text = EN_STILL
            else:
                en_text = EN_FRAMES
        rows_by_lang = {"ja": selected, "en": en_rows}
        failed = None
        for lang in ("ja", "en"):
            path = folder / ("story.%s.gif" % lang)
            rows = rows_by_lang[lang]
            if lang == "en" and en_text == EN_STILL:
                if path.exists():
                    path.unlink()
                item["variants"][lang] = {
                    "path": (folder / rows[0]["file"]).relative_to(ROOT / "docs").as_posix(),
                    "static": True, "frame_count": 1}
                rows_by_lang[lang] = rows[:1]
                continue
            variant, reason, used = _write_gif(path, rows, folder, lang,
                                               old.get(pid, {}).get("variants", {}).get(lang))
            if reason:
                failed = reason; break
            if len(used) < len(rows):
                dropped = [{"file": row["file"], "reason": "capacity_limit"} for row in rows[len(used):]]
                if lang == "ja":
                    item["excluded_frames"].extend(dropped)
                    item["selected"] = [x["file"] for x in used]
                    selected = used
                else:
                    en_excluded.extend(dropped)
                rows_by_lang[lang] = used
            item["variants"][lang] = variant
        en_files = [x["file"] for x in rows_by_lang["en"]]
        item["en"] = {"text": en_text, "selected": en_files, "excluded_frames": en_excluded,
                      "not_english_ready": [] if classes is None else [
                          {"file": x["file"], "class": classes.get(x["file"], "unaudited")}
                          for x in selected if classes.get(x["file"], "unaudited") not in ENGLISH_READY]}
        if failed:
            for lang in ("ja", "en"):
                path = folder / ("story.%s.gif" % lang)
                if path.exists():
                    path.unlink()
            item = {**base, "reason": failed}
        else:
            cap = cap_rows.get(pid, {})
            representative = selected[0]

            def still_of(rows: list[dict]) -> str:
                return (folder / next((f["file"] for f in rows if _usable(f, folder)),
                                      rows[0]["file"])).relative_to(ROOT / "docs").as_posix()

            item.update(status="gif", reason=None,
                        cover=representative["file"],
                        still=still_of(selected),
                        stills={"ja": still_of(selected), "en": still_of(rows_by_lang["en"])},
                        alt={"ja": representative.get("caption") or exhibit["label"]["ja"],
                             "en": cap.get("lead_en") or cap.get("title_en") or exhibit["label"]["en"]})
        entries[pid] = item
    ledger = {"_": "Generated by tools/gen_view2026_story_gifs.py; do not edit.",
              "schema": 3, "width": WIDTH, "height": HEIGHT, "max_bytes": MAX_BYTES,
              "color_metric": "mean absolute RGB channel difference inside the source-image content box",
              "color_mad_limit": COLOR_MAD_LIMIT, "first_duration_ms": FIRST_MS,
              "other_duration_ms": OTHER_MS, "target_count": len(targets),
              "crop_aspect_range": [MIN_ASPECT, MAX_ASPECT],
              "crop_metric": "maximum summed absolute 4-neighbour Laplacian",
              "crop_end_text_protection_fraction": END_BAND_FRACTION,
              "crop_title_band_fraction": TITLE_BAND_FRACTION,
              "min_laplacian_density": MIN_LAPLACIAN_DENSITY,
              "min_content_fraction": MIN_CONTENT_FRACTION,
              "english_frames": {"figure_text": FIGURE_TEXT.relative_to(ROOT).as_posix(),
                                 "english_ready_classes": sorted(ENGLISH_READY),
                                 "min_frames": EN_MIN_FRAMES},
              "manual_thumbnail_spec_count": len(THUMB_SPEC), "entries": entries}
    text = json.dumps(ledger, ensure_ascii=False, indent=2) + "\n"
    LEDGER.write_text(text, encoding="utf-8", newline="\n")
    made = sum(x["status"] == "gif" for x in entries.values())
    print("ViEW2026 story GIFs: %d animated, %d static" % (made, len(entries) - made))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
