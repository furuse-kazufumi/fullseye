"""Practical series 1: count the things in one photo, measure them, sort good from bad, write the report.

    python examples/practical/count_and_sort.py photo.jpg
    python examples/practical/count_and_sort.py                      # a drawn sample with a known answer
    python examples/practical/count_and_sort.py photo.jpg --accept "area > 900 and circularity > 0.85" --set min_area=80

    import count_and_sort as c
    r = c.run("photo.jpg", accept="circularity > 0.85")
    r["count"], r["good"], r["bad"], r["cut"], r["warnings"], r["decided"]

Nothing here is a new algorithm: ``stages()`` is a list of existing ops in the form of the MCP tool ``fullseye_pipeline``, and
``pipeline.json`` in the output folder is that list with the values that were used. An AI that runs it gets the same regions.
The guide is docs/practical/count_and_sort.md. The study behind it: examples/poc_cell_counting.py, examples/poc_particle_sizing.py.
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import re
import sys
from pathlib import Path

import numpy as np

import fullseye as fs

NAMES = ("objects", "smooth", "flatten", "split", "min_area")        # what --set can fix; the rest follows from these


# ---- the steps: existing ops, in the form of fullseye_pipeline ----

def stages(v: dict, accept: str = "", spacing: float | None = None) -> list[dict]:
    """The ops with the decided values ``v``. The last but one says what is counted, the last what is good."""
    out = []

    def add(op, inputs=None, **params):
        out.append({"op": op, "inputs": inputs or (["stage:%d" % len(out)] if out else ["have:image"]), **({"params": params} if params else {})})
        return "stage:%d" % len(out)

    if v["objects"] == "dark":
        add("invert_image")
    add("gaussian", sigma_px=v["smooth"])
    if v["flatten"]:
        add("background_flatten", degree=2)
        add("scale_image_max")
    add("otsu")
    mask = add("fill_up")
    pieces = add("blob_label", [mask])
    depth = add("blob_distance", [mask])
    seeds = add("blob_seeds", [depth], h=v["split"])
    parts = add("blob_split", [pieces, seeds, depth])
    size = {"spacing": spacing} if spacing else {}
    count = "area >= %.12g" % (v["min_area"] * (spacing or 1.0) ** 2)
    add("object_select", [parts], where=count, **size)
    if accept:                                                        # what the edge cuts is no measure for the others: left out first
        items = fs.object_items(ndim=2)
        bright = {n for n, g in zip(items["name"], items["group"]) if g in ("gray", "texture")} & set(re.findall(r"\w+", accept))
        picture = {"image": {"ref": "have:image"}} if bright else {}
        add("object_select", [parts], where="%s and not touches_border then %s" % (count, accept), **size, **picture)
    return out


def execute(image, steps: list[dict]) -> list:
    """Run the list on ``image``; every intermediate result is kept, so that one can see where it went wrong."""
    got = {"have:image": image}
    for k, s in enumerate(steps, 1):
        args = [got[name] for name in s["inputs"]]
        p = {name: got[x["ref"]] if isinstance(x, dict) and "ref" in x else x for name, x in s.get("params", {}).items()}
        if s["op"] in fs.op:
            got["stage:%d" % k] = fs.apply(args[0], s["op"], a=(p["sigma_px"] - 0.3) / 2.7 if "sigma_px" in p else 0.5, device="cpu")
        else:
            got["stage:%d" % k] = getattr(fs.ledger, s["op"])(*args, **p)
    return [got["stage:%d" % k] for k in range(1, len(steps) + 1)]


def _by_op(steps, results) -> dict:
    return {s["op"]: r for s, r in zip(steps, results)}


# ---- what a person would otherwise have to guess ----

def decide(image, fixed: dict) -> tuple[dict, list[dict], dict]:
    """The values for ``stages``: each measured in the picture, with the reason. ``fixed`` overrides."""
    unknown = sorted(set(fixed) - set(NAMES))
    if unknown:
        raise ValueError("unknown setting %s: use %s" % (", ".join(unknown), ", ".join(NAMES)))
    if fixed.get("objects", "auto") not in ("auto", "bright", "dark"):
        raise ValueError("objects is auto, bright or dark, got %r" % (fixed["objects"],))
    fixed = {k: x for k, x in fixed.items() if not (k == "objects" and x == "auto")}
    v, why, facts = {}, [], {}

    def settle(name, value, ja, en):
        v[name] = fixed.get(name, value)
        why.append({"name": name, "value": v[name], "auto": value, "given": name in fixed, "ja": ja, "en": en})

    first = fs.apply(fs.apply(image, "gaussian", a=0.7 / 2.7), "otsu") > 0
    edge = max(2, min(image.shape) // 50)
    ring = np.ones(image.shape, bool)
    ring[edge:-edge, edge:-edge] = False
    share = float(first[ring].mean())
    facts["edge_bright_share"] = share
    settle("objects", "dark" if share > 0.5 else "bright",
           "画像の縁は背景と考える。縁の %.0f %% が明るい側" % (100 * share),
           "the rim of the picture is taken as background; %.0f %% of it is on the bright side" % (100 * share))
    settle("smooth", 1.0, "1 画素の雑音を消す最小のぼかし(σ、画素)", "the least blur that removes single-pixel noise (sigma, px)")

    front = first if v["objects"] == "bright" else ~first
    contrast = abs(float(np.median(image[front])) - float(np.median(image[~front]))) if front.any() and not front.all() else 0.0
    if contrast < 0.02:
        raise ValueError("no object found: the picture is the same brightness everywhere (step %.3f of 1)" % contrast)
    lit = fs.apply(image, "gaussian", a=1.0)
    blocks = [np.median(b[~m]) for row, mrow in zip(np.array_split(lit, 6), np.array_split(front, 6))
              for b, m in zip(np.array_split(row, 6, 1), np.array_split(mrow, 6, 1)) if (~m).mean() > 0.2]
    uneven = float(np.ptp(blocks) / contrast) if len(blocks) > 1 and contrast > 0 else 0.0
    facts.update(contrast=contrast, unevenness=uneven)
    settle("flatten", uneven > 0.1,
           "背景の明るさの差は、物と背景の差の %.0f %%(10 %% を超えたら均す)" % (100 * uneven),
           "the background varies by %.0f %% of the step from background to object (above 10 %%: flattened)" % (100 * uneven))

    trial = _by_op(*(lambda s: (s, execute(image, s)))(stages({**v, "split": 1.0, "min_area": 0})[:-4]))
    peaks = fs.ledger.blob_count_interval(trial["fill_up"])["peaks"]
    tall = np.sort(np.asarray(peaks["height"], float)[np.asarray(peaks["status"]) == 2])
    if not tall.size:
        raise ValueError("no object found: nothing stands out from the background (give --set objects=bright or dark, or a better photo)")
    # the typical object is where the area is, not where the specks are: median of the radii weighted by the area
    radius = float(tall[np.searchsorted(np.cumsum(tall ** 2), 0.5 * np.sum(tall ** 2))])
    facts["radius"] = radius
    settle("split", round(max(1.0, 0.1 * radius), 2),
           "くびれの深さ(画素)。物の半径 %.1f 画素の 1 割より浅いくびれでは割らない" % radius,
           "depth of a neck (px): pieces are cut only at necks deeper than a tenth of the typical radius, %.1f px" % radius)
    settle("min_area", int(round(0.1 * np.pi * radius ** 2)),
           "ふつうの物(半径 %.1f 画素の円)の面積の 1 割より小さい物はごみ" % radius,
           "below a tenth of the area of a typical object (a circle of radius %.1f px) it is dirt" % radius)
    return v, why, facts


# ---- the whole job ----

def run(source, accept: str | None = None, out=None, show: bool = False, spacing: float | None = None, unit: str = "mm",
        lang: str = "ja", **fixed) -> dict:
    """Count, measure, sort; ``source`` is a file or a grey picture 0..1. ``fixed``: objects, smooth, flatten, split, min_area.

    ``accept`` is a condition over the features (``fs.object_items()``). Without it only objects of an unusual size are marked.
    An object that the edge of the picture cuts is counted apart: its size is not known, so it is neither good nor bad.
    """
    image = np.asarray(fs.imgio.load(str(source)) if isinstance(source, (str, Path)) else source, float)
    if image.ndim != 2:
        raise ValueError("a grey picture (H, W) is needed, got shape %s; a file is turned grey on reading" % (image.shape,))
    values, decided, facts = decide(image, fixed)
    rule = accept or "not outlier(area, 5)"
    steps = stages(values, rule, spacing)
    results = execute(image, steps)
    labels, chosen = np.asarray(results[-2]["regions"]), results[-1]
    if not labels.any():
        raise ValueError("no object of at least %g pixels found: give a smaller --set min_area" % values["min_area"])

    table = fs.ledger.object_table(labels, image=image, spacing=spacing, features="basic equiv_diameter circularity mean_gray touches_border")
    good, undecided = {int(n) for n in chosen["labels"]}, {int(n) for n in chosen["undecided"]}
    verdict = {int(n): "cut" if cut else "good" if n in good else "unclear" if n in undecided else "bad"
               for n, cut in zip(table["label"], table["touches_border"])}

    band = fs.ledger.blob_count_interval(labels > 0)
    result = {"count": len(verdict), "low": band["lo"], "high": band["hi"], "labels": labels, "table": table, "verdict": verdict,
              "reasons": {int(k): t for k, t in chosen["reasons"].items() if verdict.get(int(k)) in ("bad", "unclear")}, "accept": rule, "accept_given": bool(accept),
              "values": values, "decided": decided, "facts": facts, "stages": steps, "results": results, "image": image,
              "spacing": spacing, "unit": unit if spacing else "px", **{k: sum(x == k for x in verdict.values()) for k in ("good", "bad", "cut", "unclear")}}
    result["warnings"] = warnings(result)
    if out:
        result["files"] = write(result, Path(out), lang)
    if show:
        fs.show(labels, "count_and_sort", kind="features", options={"image": image, "where": steps[-1]["params"]["where"], **({"scale": spacing, "unit": unit} if spacing else {})})
    return result


def warnings(r: dict) -> list[dict]:
    """When the answer should not simply be believed. (First set; the limits are still to be measured on real pictures.)"""
    out, n, f = [], r["count"], r["facts"]

    def warn(code, ja, en):
        out.append({"code": code, "ja": ja, "en": en})
    if 0.25 < f["edge_bright_share"] < 0.75:
        warn("background", "画像の縁に背景と物が混じり、どちらが物か決めにくい。--set objects=bright か dark で指定してください",
             "the rim shows background and objects mixed; say which is the object with --set objects=bright or dark")
    if f["contrast"] < 0.15:
        warn("contrast", "物と背景の明るさが近い(差 %.2f)。背景の色を変えて撮り直してください" % f["contrast"],
             "object and background are nearly equally bright (step %.2f); use a background of another colour" % f["contrast"])
    if f["radius"] < 5:
        warn("small", "物が小さい(半径 %.1f 画素)。近づいて撮ってください" % f["radius"],
             "the objects are small (radius %.1f px); take the photo from nearer" % f["radius"])
    low, high = min(n, r["low"]), None if r["high"] is None else max(n, r["high"])      # a second way of counting
    if low != high:
        warn("touching", "触れ合いの深い所があり、数は %s〜%s のどれか。物を離して撮ると決まります" % (low, high or "?"),
             "some touch deeply: the count is between %s and %s; spread the objects" % (low, high or "?"))
    if r["cut"]:
        warn("cut", "%d 個が画像の端で切れている。数には入れ、合否は付けていない" % r["cut"],
             "%d objects are cut by the edge: counted, but not judged" % r["cut"])
    return out


# ---- pictures and files ----

COLOURS = {"good": (0.0, 0.62, 0.45), "bad": (0.90, 0.35, 0.0), "cut": (0.55, 0.55, 0.55), "unclear": (0.94, 0.78, 0.1)}
WORDS = {"good": ("合格", "good"), "bad": ("不合格", "bad"), "cut": ("端で切れた", "cut by the edge"), "unclear": ("決められない", "unclear")}
TITLES = {"handle": ("入力", "input"), "invert_image": ("明暗を反転", "inverted"), "gaussian": ("雑音を消す", "smoothed"),
          "scale_image_max": ("背景を均す", "background flattened"), "fill_up": ("物と背景", "object or background"),
          "blob_label": ("つながった塊", "connected pieces"), "blob_split": ("触れ合いを割る", "touching ones cut"),
          "object_select": ("ごみを除く", "dirt removed")}


def _rgb(a):
    return np.repeat(np.clip(np.asarray(a, float), 0, 1)[..., None], 3, 2)


def answer_picture(r: dict) -> np.ndarray:
    """The photo with every object outlined in the colour of its verdict, and its number."""
    pic, t = _rgb(r["image"]), r["table"]
    for word, colour in COLOURS.items():
        mask = np.isin(r["labels"], [n for n, w in r["verdict"].items() if w == word])
        if mask.any():
            line = fs.ledger.blob_boundaries(np.where(mask, r["labels"], 0)) > 0
            pic[np.maximum.reduce([np.roll(line, (i, j), (0, 1)) for i in (0, 1) for j in (0, 1)]) & mask] = colour
    size = max(10, min(18, int(r["facts"]["radius"] * 0.6)))
    for n, y, x in zip(t["label"], t["row"], t["col"]):
        pic = fs.annotate.text_box(pic, str(int(n)), (float(x), float(y)), anchor="cm", font_size=size, pad=2, box_alpha=0.6)
    return pic


def step_picture(r: dict, lang: str = "ja") -> np.ndarray:
    """One small picture per step: the first one that looks wrong is the step to correct."""
    k, panels, captions = lang != "ja", [_rgb(r["image"])], [TITLES["handle"][lang != "ja"]]
    for i, (s, x) in enumerate(zip(r["stages"], r["results"]), 1):
        if s["op"] in TITLES:
            x = x["regions"] if s["op"] == "object_select" else x
            if i == len(r["stages"]):
                panels.append(answer_picture(r))
                captions.append("%d %s: %s" % (i, ("合否", "good or bad")[k], s["op"]))
                break
            panels.append(fs.annotate.overlay_labels(_rgb(r["image"]), np.asarray(x), alpha=0.6) if s["op"] in ("blob_label", "blob_split", "object_select") else _rgb(x))
            captions.append("%d %s: %s" % (i, TITLES[s["op"]][k], s["op"]))
    return fs.annotate.annotate_figure_grid(panels, captions, ncols=3, letters=False)


def rows(r: dict, lang: str = "ja") -> list[dict]:
    """The table as a person reads it: one row per object, the verdict and the reason."""
    k, t, u = lang != "ja", r["table"], r["unit"]
    return [{("番号", "number")[k]: int(n), ("判定", "verdict")[k]: WORDS[r["verdict"][int(n)]][k],
             ("面積", "area")[k] + " [%s²]" % u: round(float(t["area"][i]), 3),
             ("直径", "diameter")[k] + " [%s]" % u: round(float(t["equiv_diameter"][i]), 3),
             ("円形度", "circularity")[k]: round(float(t["circularity"][i]), 3), ("明るさ", "brightness")[k]: round(float(t["mean_gray"][i]), 3),
             ("理由", "reason")[k]: str(r["reasons"].get(int(n), ""))} for i, n in enumerate(t["label"])]


def write(r: dict, folder: Path, lang: str = "ja") -> dict:
    """report.html (one file, pictures inside), report.xlsx, table.csv, pipeline.json, answer.png and steps.png."""
    import csv
    folder.mkdir(parents=True, exist_ok=True)
    k, files = lang != "ja", {n: folder / f for n, f in (("answer", "answer.png"), ("steps", "steps.png"), ("table", "table.csv"),
                                                        ("pipeline", "pipeline.json"), ("html", "report.html"))}
    answer, table = answer_picture(r), rows(r, lang)
    fs.imgio.save(str(files["answer"]), answer)
    fs.imgio.save(str(files["steps"]), step_picture(r, lang))
    with open(files["table"], "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, list(table[0]))
        w.writeheader()
        w.writerows(table)
    files["pipeline"].write_text(json.dumps({"stages": r["stages"]}, ensure_ascii=False, indent=1), "utf-8")
    decided = [{("値の名前", "setting")[k]: d["name"], ("値", "value")[k]: str(d["value"]),
                ("決め方", "how")[k]: ("指定", "given")[k] if d["given"] else ("自動", "automatic")[k], ("理由", "why")[k]: d["en" if k else "ja"]}
               for d in r["decided"]]
    head = {("数", "count")[k]: r["count"], **{WORDS[w][k]: r[w] for w in WORDS if r[w] or w in ("good", "bad")}}
    title = ("数えて分ける", "Count and sort")[k]
    files["html"].write_text(_html(title, head, r, table, decided, files, k), "utf-8")
    try:
        from fullseye.xlsxio import save_xlsx_report
        files["xlsx"] = folder / "report.xlsx"
        save_xlsx_report([(("結果", "result")[k], [head], "table"), (("注意", "warnings")[k], [{"": w["en" if k else "ja"]} for w in r["warnings"]] or [{"": "-"}], "table"),
                          (("絵", "picture")[k], answer, "color"), (("1 個ずつ", "each object")[k], table, "table"),
                          (("決めた値", "settings")[k], decided, "table")], str(files["xlsx"]), title=title, max_rows=10 ** 6)
    except ImportError:
        files.pop("xlsx", None)
        print(("Excel は書いていません: pip install \"fullseye[xlsx]\"", "no Excel file: pip install \"fullseye[xlsx]\"")[k], file=sys.stderr)
    return {n: str(p) for n, p in files.items()}


def _html(title, head, r, table, decided, files, k) -> str:
    def cells(data):
        names = list(data[0])
        return "<table><tr>%s</tr>%s</table>" % ("".join("<th>%s</th>" % html.escape(n) for n in names),
                                                "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % html.escape(str(x)) for x in d.values()) for d in data))

    def picture(name):
        return "<img alt='%s' src='data:image/png;base64,%s'>" % (name, base64.b64encode(files[name].read_bytes()).decode())
    notes = "".join("<li>%s</li>" % html.escape(w["en" if k else "ja"]) for w in r["warnings"])
    rule = r["accept"] + ("" if r["accept_given"] else ("(指定なし: 大きさが他と違う物だけを不合格にした)", " (none given: only an unusual size is bad)")[k])
    return ("<!doctype html><html lang='%s'><meta charset='utf-8'><title>%s</title><style>body{font:15px/1.6 'Yu Gothic UI',sans-serif;max-width:1000px;"
            "margin:2em auto;padding:0 1em;color:#222}img{max-width:100%%}table{border-collapse:collapse;margin:.6em 0}td,th{border-bottom:1px solid #ccc;"
            "padding:.2em .8em;text-align:left}.n{display:inline-block;margin-right:2em}.n b{display:block;font-size:2.2em;line-height:1.2}"
            ".w{background:#fff4d6;padding:.5em 1em .5em 2em}</style><h1>%s</h1><p>%s</p>%s<p>%s: <code>%s</code></p>%s<h2>%s</h2>%s<h2>%s</h2>%s<h2>%s</h2>%s</html>" % (
                ("ja", "en")[k], title, title, "".join("<span class='n'><b>%s</b>%s</span>" % (x, html.escape(n)) for n, x in head.items()),
                "<ul class='w'>%s</ul>" % notes if notes else "", ("合格の条件", "accepted if")[k], html.escape(rule), picture("answer"),
                ("1 個ずつ", "Each object")[k], cells(table), ("自動で決めた値", "Settings")[k], cells(decided),
                ("途中の絵(おかしくなった最初の段を直す)", "Step by step (correct the first one that looks wrong)")[k], picture("steps")))


# ---- the sample, and the command ----

def sample(seed: int = 1) -> tuple[np.ndarray, dict]:
    """Drawn tablets under uneven light: (picture, truth). 24 tablets, 3 of them broken, some touching, one cut by the edge."""
    rng = np.random.default_rng(seed)
    h, w, rad = 480, 640, 27.0
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    centres = [(70 + 95 * i + rng.uniform(-9, 9), 75 + 98 * j + rng.uniform(-9, 9)) for i in range(4) for j in range(6)]
    for a, b in ((0, 1), (8, 14), (16, 17)):                          # these three pairs touch
        d = np.subtract(centres[b], centres[a])
        centres[b] = tuple(np.add(centres[a], d / np.hypot(*d) * 2 * rad * 0.97))
    centres[18] = (centres[18][0], 14.0)                              # cut by the left edge
    pic = 0.30 + 0.16 * xx / w + 0.10 * yy / h                        # light from the lower right
    truth = np.zeros((h, w), int)
    for n, (cy, cx) in enumerate(centres, 1):
        d = np.hypot(yy - cy, xx - cx)
        cover = np.clip(rad - d + 0.5, 0, 1)
        if n in (4, 13, 21):                                          # broken: a piece is missing
            cover = np.minimum(cover, np.clip((xx - cx) * np.cos(n) + (yy - cy) * np.sin(n) + 8, 0, 1))
        shade = 0.80 + 0.10 * xx / w - 0.08 * np.clip(d / rad, 0, 1) ** 4
        pic = pic * (1 - cover) + shade * cover
        truth[(cover > 0.5) & (truth == 0)] = n
    pic = fs.apply(np.clip(pic, 0, 1), "gaussian", a=0.2)
    return np.clip(pic + rng.normal(0, 0.012, pic.shape), 0, 1), {"count": len(centres), "broken": 3, "cut": 1, "labels": truth}


def _value(text: str):
    name, _, x = text.partition("=")
    if name not in NAMES or not x:
        raise argparse.ArgumentTypeError("write NAME=VALUE with one of %s, got %r" % (", ".join(NAMES), text))
    if name == "objects":
        return name, x
    if name == "flatten":
        if x.lower() not in ("yes", "no", "true", "false"):
            raise argparse.ArgumentTypeError("flatten is yes or no, got %r" % x)
        return name, x.lower() in ("yes", "true")
    try:
        return name, float(x)
    except ValueError:
        raise argparse.ArgumentTypeError("%s needs a number, got %r" % (name, x)) from None


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("photo", nargs="?", help="left out: a drawn sample with a known answer")
    p.add_argument("--accept", help="condition for a good object, e.g. \"area > 900 and circularity > 0.85\"")
    p.add_argument("--set", action="append", type=_value, default=[], metavar="NAME=VALUE", help="override a setting: %s" % ", ".join(NAMES))
    p.add_argument("--spacing", type=float, help="size of a pixel, for sizes in --unit")
    p.add_argument("--unit", default="mm")
    p.add_argument("--out", default="count_and_sort_out", help="folder for the report (default: count_and_sort_out)")
    p.add_argument("--show", action="store_true", help="also open the picture and its table in a window")
    p.add_argument("--lang", choices=("ja", "en"), default="ja")
    a = p.parse_args(argv)
    try:
        source = a.photo
        if source is None:
            Path(a.out).mkdir(parents=True, exist_ok=True)
            source = str(Path(a.out) / "sample.png")
            fs.imgio.save(source, sample()[0])
        r = run(source, a.accept, a.out, a.show, a.spacing, a.unit, a.lang, **dict(a.set))
    except (ValueError, OSError) as e:
        print("count_and_sort: %s" % e, file=sys.stderr)
        return 2
    k = a.lang != "ja"
    print(("数 %d(合格 %d、不合格 %d、端で切れた %d、決められない %d)", "count %d (good %d, bad %d, cut by the edge %d, unclear %d)")[k]
          % (r["count"], r["good"], r["bad"], r["cut"], r["unclear"]))
    for w in r["warnings"]:
        print(("注意: ", "note: ")[k] + w["en" if k else "ja"])
    for d in r["decided"]:
        print("  %s = %s  (%s)" % (d["name"], d["value"], d["en" if k else "ja"]))
    print(("報告書: ", "report: ")[k] + r["files"]["html"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
