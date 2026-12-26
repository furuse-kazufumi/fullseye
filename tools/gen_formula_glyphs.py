# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""数式の字の線と寸法(``fullseye/data/FORMULA_GLYPHS.npz``)を STIX Two Math から作る。

    python tools/gen_formula_glyphs.py --font STIXTwoMath-Regular.otf --license OFL.txt

元の書体は repo に入れない。取り口と SHA-256 は下の 2 行が正本で、違うファイルは断る:

* https://raw.githubusercontent.com/stipub/stixfonts/v2.13b171/fonts/static_otf/STIXTwoMath-Regular.otf
* https://raw.githubusercontent.com/stipub/stixfonts/v2.13b171/OFL.txt

出来るデータは SIL OFL 1.1 の「Modified Version」(形を変えた物)なので、許諾文を隣に置き、npz の中にも著作権の行を
持たせる。予約名 "TM Math" は使わない。要る字だけを取り出し、線は 1/1000 em の整数のまま(丸めない)。

The glyph outlines and the measures of the OpenType MATH table that ``formula_set`` needs; no font reader at run time.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import zipfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "fullseye", "data", "FORMULA_GLYPHS.npz")
OUT_LICENSE = os.path.join(ROOT, "fullseye", "data", "FORMULA_GLYPHS_OFL.txt")
FONT_SHA256 = "3a5f3f26f40d5698b3c62dd085d48d6663696a3f80825aab8b553d5097518e8c"
LICENSE_SHA256 = "0c8825913b60d858aacdb33c4ca6660a7d64b0d6464702efbb19313f5765861a"

#: 取り出す字の範囲(両端を含む)。数式の英字は 斜体・立体太字・太字斜体・筆記体・二重線だけ(ドイツ文字などは入れない)。
RANGES = [(0x20, 0x7E), (0xA0, 0x17F), (0x370, 0x3FF), (0x2010, 0x2027), (0x2030, 0x203A), (0x2044, 0x2044), (0x20D7, 0x20D7),
          (0x300, 0x30C), (0x2032, 0x2034), (0x2100, 0x214F), (0x2190, 0x21FF), (0x2200, 0x22FF), (0x2308, 0x230B), (0x27E8, 0x27EB),
          (0x25A0, 0x25CF), (0x27C2, 0x27C2), (0x2A00, 0x2A02), (0x2A7D, 0x2A7E), (0x2070, 0x209C), (0x1D400, 0x1D503), (0x1D538, 0x1D56B), (0x1D6A8, 0x1D7CB), (0x1D7CE, 0x1D7E1)]
#: 字ごとの差し替え: 斜体の g は、既定の形(2 階建て)では立って見えるので、書体が持つ 1 階建ての形(ss02)にする。
#: プライムは、上の添字に置いた時に合う大きさの形(ssty)にする。
ALTERNATE = {0x1D454: ("ss02",), 0x2032: ("ssty",)}
OPS = "MLQCZ"


def _sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _alternate(font, glyph, tags):
    gsub = font["GSUB"].table
    for rec in gsub.FeatureList.FeatureRecord:
        if rec.FeatureTag in tags:
            for i in rec.Feature.LookupListIndex:
                for st in gsub.LookupList.Lookup[i].SubTable:
                    st = getattr(st, "ExtSubTable", st)
                    got = getattr(st, "mapping", {}).get(glyph) or getattr(st, "alternates", {}).get(glyph)
                    if got:
                        return got[0] if isinstance(got, list) else got
    raise SystemExit("the font has no alternate %s of %s" % ("/".join(tags), glyph))


def _outline(glyphs, name):
    """(命令の並び, 点の並び)。TrueType の 2 次曲線は線上の点を補って 1 本ずつに分ける。"""
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    pen = DecomposingRecordingPen(glyphs)
    glyphs[name].draw(pen)
    ops, pts = [], []
    for op, p in pen.value:
        if op == "qCurveTo":
            raise SystemExit("use the OpenType (.otf) file: its curves are cubic")
        ops.append(OPS.index({"moveTo": "M", "lineTo": "L", "curveTo": "C", "closePath": "Z", "endPath": "Z"}[op]))
        pts += p
    return ops, pts


def build(font_path):
    from fontTools.ttLib import TTFont
    font = TTFont(font_path)
    if font["head"].unitsPerEm != 1000:
        raise SystemExit("1000 units per em expected")
    cmap, glyphs, math = dict(font.getBestCmap()), font.getGlyphSet(), font["MATH"].table
    for cp, tags in ALTERNATE.items():
        cmap[cp] = _alternate(font, cmap[cp], tags)
    chars = [cp for a, b in RANGES for cp in range(a, b + 1) if cp in cmap]
    names, index = [], {}

    def add(name):
        if name not in index:
            index[name] = len(names)
            names.append(name)
        return index[name]

    char_glyph = [add(cmap[cp]) for cp in chars]
    mv = math.MathVariants
    grow = {}
    for key, cover, con in (("v", mv.VertGlyphCoverage, mv.VertGlyphConstruction), ("h", mv.HorizGlyphCoverage, mv.HorizGlyphConstruction)):
        table = dict(zip(cover.glyphs, con))
        grow[key] = {}
        for name in list(names):
            c = table.get(name)
            if c is None:
                continue
            sizes = [add(r.VariantGlyph) for r in c.MathGlyphVariantRecord]
            parts = [[add(p.glyph), p.StartConnectorLength, p.EndConnectorLength, p.FullAdvance, p.PartFlags & 1]
                     for p in c.GlyphAssembly.PartRecords] if c.GlyphAssembly else []
            grow[key][str(index[name])] = [sizes, parts]
    info = math.MathGlyphInfo
    ic = dict(zip(info.MathItalicsCorrectionInfo.Coverage.glyphs, [v.Value for v in info.MathItalicsCorrectionInfo.ItalicsCorrection]))
    top = dict(zip(info.MathTopAccentAttachment.TopAccentCoverage.glyphs, [v.Value for v in info.MathTopAccentAttachment.TopAccentAttachment]))
    kern = {}                                                            # 添字を寄せる量: 角ごとに [高さの境...], [量...](量は 1 つ多い)
    if info.MathKernInfo:
        for name, rec in zip(info.MathKernInfo.MathKernCoverage.glyphs, info.MathKernInfo.MathKernInfoRecords):
            if name in index:
                got = {k: getattr(rec, a) for k, a in (("tr", "TopRightMathKern"), ("br", "BottomRightMathKern"), ("tl", "TopLeftMathKern"), ("bl", "BottomLeftMathKern"))}
                kern[str(index[name])] = {k: [[h.Value for h in v.CorrectionHeight], [x.Value for x in v.KernValue]] for k, v in got.items() if v is not None}
    ops, pts, op_end, pt_end = [], [], [], []
    for name in names:
        o, p = _outline(glyphs, name)
        ops += o
        pts += p
        op_end.append(len(ops))
        pt_end.append(len(pts))
    xy = np.array(pts, dtype=np.int64)
    if np.abs(xy - np.rint(xy)).max() > 0 or np.abs(xy).max() > 32000:
        raise SystemExit("outline points are not small whole numbers")
    # 差で持つと縮みがよい(1 割強)。戻すのは np.cumsum だけ
    delta = np.diff(xy, axis=0, prepend=0)
    constants = {k: getattr(v, "Value", v) for k, v in vars(math.MathConstants).items()}
    meta = {"source": font["name"].getDebugName(4) + ", " + font["name"].getDebugName(5), "sha256": _sha(font_path),
            "copyright": font["name"].getDebugName(0), "license": "SIL Open Font License 1.1, see FORMULA_GLYPHS_OFL.txt",
            "units_per_em": 1000, "constants": constants, "overlap": mv.MinConnectorOverlap, "grow": grow, "kern": kern}
    return {"chars": np.array(chars, np.int32), "char_glyph": np.array(char_glyph, np.int16),
            "advance": np.array([round(glyphs[n].width) for n in names], np.int16),
            "italic": np.array([ic.get(n, 0) for n in names], np.int16),
            "top": np.array([top.get(n, -32768) for n in names], np.int16),
            "ops": np.array(ops, np.uint8), "op_end": np.array(op_end, np.int32),
            "points": delta.astype(np.int32 if np.abs(delta).max() > 32767 else np.int16), "point_end": np.array(pt_end, np.int32),
            "meta": np.frombuffer(json.dumps(meta, sort_keys=True).encode("utf-8"), np.uint8)}


def save(path, arrays):
    """同じ中身なら同じバイトになる npz(時刻を入れない)。"""
    import io
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(arrays):
            buf = io.BytesIO()
            np.lib.format.write_array(buf, arrays[name], allow_pickle=False)
            item = zipfile.ZipInfo(name + ".npy", (1980, 1, 1, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.create_system = 3
            z.writestr(item, buf.getvalue())


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--font", required=True)
    ap.add_argument("--license", required=True)
    args = ap.parse_args()
    for path, want in ((args.font, FONT_SHA256), (args.license, LICENSE_SHA256)):
        if _sha(path) != want:
            raise SystemExit("%s is not the file this tool was written for (SHA-256 differs)" % path)
    arrays = build(args.font)
    save(OUT, arrays)
    with open(args.license, "rb") as src, open(OUT_LICENSE, "wb") as dst:
        dst.write(src.read())
    print("%s: %d characters, %d glyphs, %.0f KB" % (os.path.relpath(OUT, ROOT), len(arrays["chars"]), len(arrays["advance"]), os.path.getsize(OUT) / 1024))


if __name__ == "__main__":
    main()
