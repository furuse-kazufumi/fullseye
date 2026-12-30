# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""MCP サーバが wheel から読む package-data を ``fullseye/data/`` に書く。

    py -3.11 tools/gen_mcp_data.py            # 書く
    py -3.11 tools/gen_mcp_data.py --check    # 書かずに、コミット済みと一致するか(exit 1 で不一致)

書くもの(2 つ、どちらも ``pyproject.toml`` の package-data に載っている):

* ``fullseye/data/OP_INDEX.json`` —— ``docs/OP_INDEX.json`` の**同一内容の複製**
  (正本は docs 側。``imgevolve.py index`` の後にこれを回す。順序は ``tools/regen_all.py``)。
* ``fullseye/data/OP_NOTES.json`` —— ``docs/ops/**/*.md`` の frontmatter のうち MCP が
* ``fullseye/data/op_knob.json`` —— ``docs/op_knob.json``(実測したつまみの表)の同一内容の複製。
  ``api.knob_summary`` / ``list_ops`` の ``knobs`` 欄が wheel から読む(2026-09-20)
  読む項目(``fullseye.mcp.catalog.NOTE_KEYS``: op / dim / category / in / out / halcon)
  + ノートの相対パス。**本文は入れない**(140 MB。本文は同梱の Studio help HTML が代わる)。
* ``fullseye/data/OP_SEARCH.json`` —— 意味で op を引く検索(``fullseye.opsearch``)の索引: op ごとに名前・族・分類・
  入出力の型・HALCON 名・ノートの相対パスと、要約の 6 言語(ja 原文 = ``tools/opdocs.py`` の要約、5 訳 =
  ``docs/i18n/op_summary.json`` のうち原文の指紋が今の要約と一致するもの)。古い訳は入れない(2026-10-07)。
  さらに op ごとの**文脈**(``t``): 文献層のテーマ → op の対応表(``tools/gen_literature_notes.py`` の ``THEME_TABLES``)と
  厳選の層の軸(``docs/literature/curated/*.json``)で、人がその op に書いた「テーマ: なぜ使うか」(2026-10-15)と、
  その英訳(``te``)。英訳は対訳表 ``docs/i18n/op_context.json``(原文の句 → en)から組み、欠けた句があれば止まる。

なぜ複製か: ``docs/`` はパッケージの外にあり、flat layout の wheel には乗らない。
0.1.11 の MCP は ``docs/OP_INDEX.json`` をリポジトリ相対で読んでいたので
``pip install fullseye`` した環境では ``CatalogError`` で止まった(2026-09-15 実測)。
生成物を 2 か所に持つ代わりに、``--check`` と ``tests/test_mcp_server.py`` が
「複製が正本と一致する」ことを数える(``regen_all --check`` が CI で回す)。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from fullseye.mcp.catalog import NOTE_KEYS, OP_INDEX, OP_KNOB, OPS_DOCS, PKG_INDEX, PKG_KNOBS, PKG_NOTES, scan_notes  # noqa: E402
from fullseye.opsearch import PKG_CARDS, PKG_PROBE, PKG_SEARCH, PKG_TUNING, normalize_data_kind  # noqa: E402

DATA_DIR = os.path.join(_ROOT, "fullseye", "data")
TUNING_SOURCE = os.path.join(_ROOT, "docs", "ops", "segmentation", "guides",
                             "normalized_threshold_tuning_cards.json")
SPEED_SOURCE = os.path.join(DATA_DIR, "SPEED_RULES.json")

# Operational limits kept short for tool clients. / ツールの短いカードに載せる動作上の制約。
CARD_SUMMARIES = {
    "scale_sensor_signal": "Use well-conditioned calibration endpoints. In-range open wires can read ok.",
}

CARD_CAUTIONS = {
    "waveform_edges": [
        "Pulse presence is screened first at a 1% false-alarm bound under independent Gaussian white noise.",
        "Read shape, levels, and edges for truncated, unequal-height, or three-level records.",
        "Crossing bounds use local averages and slopes. A precursor can widen them.",
        "A wandering baseline can mimic a pulse. Overshoot, undershoot and settling are provisional.",
    ],
    "waveform_harmonics": [
        "Uniform sampling required; rate is in Hz.",
        "Tone presence is screened at a 1% false-alarm bound under independent Gaussian white noise.",
        "The tone must also clear the 1/f and random-walk screens.",
        "Competing bases and strong departures from a stable tone can cause refusal. Weak interference can still bias the fit.",
        "Near Nyquist the interval includes numerical uncertainty and can reach the sampling boundary.",
        "Collisions at aliases, DC or Nyquist have null amplitudes.",
        "THD needs a measurable fundamental. Supply fundamental_hz for subperiod records or a weaker fundamental.",
    ],
    "waveform_envelope_check": [
        "Read the reachable false_alarm_bound and summary before using the band result. "
        "Without independent calibration or continuous coverage, status is cannot_tell.",
        "For absolute timing keep max_shift=0. Shifts can hide a timing fault; see unaligned_peak_excess.",
        "For separate grids with zero calibrated half-width, adc_step adds one ADC count in the input value units.",
    ],
    "align_signals": [
        "Use shared seconds and rates in Hz.",
        "Check a_end_offset_s and b_end_offset_s for off-grid tails. Gaps stay missing. No anti-alias filter.",
        "A gap-edge sample within timestamp rounding and a millionth of its clock tick is retained.",
    ],
    "table_read_csv": [
        "Use plain=true for a UTF-8 header like time,volts followed by data rows. Units and metadata will be empty.",
        "Default: header time,volts, then # units:,s,V, then # source: ..., # generated_at: YYYY-MM-DD, "
        "and # coordinate_meaning: ... on separate lines before the data.",
    ],
}


def _speed_by_operator() -> dict[str, list[dict]]:
    """Return compact measured speed evidence for search/cards / 実測速度証拠を返す。"""
    with open(SPEED_SOURCE, encoding="utf-8") as f:
        ledger = json.load(f)
    by_id = {}
    for row in ledger.get("rules") or ():
        rid = row["id"]
        item = {"id": rid, "summary": row.get("summary")}
        if row.get("available_in_release") is False:
            # Keep benchmark ratios in the ledger / 実測比は台帳にだけ残す。
            item["classification"] = "unavailable_in_release"
        else:
            item.update({key: row.get(key) for key in ("classification", "conditions", "ratios", "parity")})
        by_id[rid] = item
    return {name: [by_id[rid] for rid in ids if rid in by_id]
            for name, ids in (ledger.get("by_operator") or {}).items()}


def build_tuning(index: dict) -> dict:
    """Validate and package the single hand-written source of normalized-threshold cards."""
    with open(TUNING_SOURCE, encoding="utf-8") as f:
        source = json.load(f)
    cards = source.get("cards") or []
    if not 6 <= len(cards) <= 10:
        raise SystemExit("normalized threshold tuning cards must contain 6..10 cards")
    required = {"id", "situation", "normalization", "knob", "typical", "ops", "reference"}
    known = {row["name"] for row in index["ops"]}
    seen = set()
    for card in cards:
        missing = required - set(card)
        if missing or not all(card.get(key) for key in required):
            raise SystemExit("incomplete tuning card %r: missing/empty %s" % (card.get("id"), sorted(missing)))
        if card["id"] in seen:
            raise SystemExit("duplicate tuning card id: %s" % card["id"])
        seen.add(card["id"])
        unknown = sorted(set(card["ops"]) - known)
        if unknown:
            raise SystemExit("tuning card %s names unknown ops: %s" % (card["id"], unknown))
    return {"generated_by": "tools/gen_mcp_data.py", "source": os.path.relpath(TUNING_SOURCE, _ROOT).replace("\\", "/"),
            "title": source.get("title"), "n_cards": len(cards), "cards": cards}


def build_notes() -> dict:
    notes = scan_notes(OPS_DOCS)
    if not notes:
        raise SystemExit("docs/ops にノートが 1 枚も無い(%s)。先に `py -3.11 tools/opdocs.py all`" % OPS_DOCS)
    n_files = sum(len(v) for v in notes.values())
    return {"generated_by": "tools/gen_mcp_data.py", "source": "docs/ops/**/*.md",
            "keys": list(NOTE_KEYS) + ["path"],
            "n_ops": len(notes), "n_notes": n_files, "notes": notes}


def build_index() -> dict:
    if not os.path.exists(OP_INDEX):
        raise SystemExit("docs/OP_INDEX.json が無い。先に `py -3.11 imgevolve.py index`")
    with open(OP_INDEX, encoding="utf-8") as f:
        idx = json.load(f)
    if not idx.get("ops"):
        raise SystemExit("docs/OP_INDEX.json の ops が空 —— 複製しない")
    # Package data is a generated public boundary, so do not copy legacy aliases
    # into it even while docs/OP_INDEX.json still contains them.
    # 配布用の生成物は公開境界なので、docs 側に旧別名が残っていても写さない。
    out = dict(idx)
    out["sorts"] = sorted({normalize_data_kind(sort) for sort in (idx.get("sorts") or [])})
    ops = []
    for row in idx["ops"]:
        item = dict(row)
        for key in ("in_sort", "out_sort"):
            if key in item:
                item[key] = normalize_data_kind(item[key])
        if "in_sorts" in item:
            item["in_sorts"] = [normalize_data_kind(sort) for sort in item["in_sorts"]]
        ops.append(item)
    out["ops"] = ops
    return out


def build_knobs() -> list:
    """``docs/op_knob.json``(tools/impl2/knob_probe.py の実測)の同一内容の複製。空なら複製しない。"""
    if not os.path.exists(OP_KNOB):
        raise SystemExit("docs/op_knob.json が無い(tools/impl2/knob_probe.py の実測が正本)")
    with open(OP_KNOB, encoding="utf-8") as f:
        rows = json.load(f)
    if not isinstance(rows, list) or not rows:
        raise SystemExit("docs/op_knob.json が空 —— 複製しない")
    return rows


#: 文脈の句(テーマ名・「なぜ使うか」)の対訳表。キーは原文(日本語)の句そのもの —— 原文を書き換えれば
#: キーが外れて「訳なし」になり、:func:`op_contexts_en` が止まる(古い訳を黙って出さない)。
CONTEXT_I18N = os.path.join(_ROOT, "docs", "i18n", "op_context.json")


def _context_pairs() -> list:
    """``[(op, テーマ, なぜ), …]`` —— 文献層のテーマ表と厳選の層の軸を、書かれた順に。"""
    tools_dir = os.path.join(_ROOT, "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import gen_literature_notes as GL
    out = []
    for table in GL.THEME_TABLES.values():
        for th in table:
            for op, why in th["ops"]:
                out.append((op, th["theme"], why))
    for name, rel in sorted(GL.CURATED.items()):
        with open(os.path.join(_ROOT, rel), encoding="utf-8") as f:
            cur = json.load(f)
        for ax in cur.get("axes") or ():
            for op, why in ax.get("ops") or ():
                out.append((op, ax["name"], why))
    return out


def context_phrases() -> list:
    """訳が要る原文の句(テーマ名と「なぜ使うか」)の一覧(重複なし、出てきた順)。"""
    seen = []
    for _op, theme, why in _context_pairs():
        for s in (theme, why):
            if s not in seen:
                seen.append(s)
    return seen


def load_context_i18n() -> dict:
    """``{原文の句: {"en": 訳}}``。"""
    with open(CONTEXT_I18N, encoding="utf-8") as f:
        return json.load(f)["phrases"]


def op_contexts_en() -> dict:
    """:func:`op_contexts` の英語版(同じ op・同じ並び)。訳の無い句があれば止まる(fail-closed)。

    ★2026-10-15: 文脈が日本語だけだったので、英語の問い合わせ(評価問題集の外れ 12 問のうち 8 問)は伸びなかった。
    """
    tr = load_context_i18n()
    missing = [s for s in context_phrases() if not (tr.get(s) or {}).get("en")]
    if missing:
        raise SystemExit("文脈の句に英訳が無い(docs/i18n/op_context.json に足す): %d 句、例 %s" % (len(missing), missing[:3]))
    ctx: dict = {}
    for op, theme, why in _context_pairs():
        line = "%s: %s" % (tr[theme]["en"], tr[why]["en"])
        lst = ctx.setdefault(op, [])
        if line not in lst:
            lst.append(line)
    return ctx


def op_contexts() -> dict:
    """op 名 → 人が書いた文脈の行 ``["テーマ: なぜ使うか", …]``(文献層のテーマ表 + 厳選の層の軸)。

    ★2026-10-15: 「溶接ビードの高さ」「研磨でどれだけ削れるか」「X 線回折で相の割合」のような**現場の言い方**は
    op の要約(1 段落の docstring)に出てこないので、検索が 0 件か無関係の op を返していた(評価問題集で hit@5 0.52)。
    その言い方と op の対応は文献層のテーマ表が**人の手で**既に持っている —— ただし文献層はファイルとして読む層で、
    この検索(MCP / fullseye-rag)からは引けなかった(同じ問いに答える入口が 2 つあり、片方にだけ知識が在った)。
    語の一致で op を引くのではない: どの op に付けるかは表が決め、検索はその文を op の索引語に足すだけ。
    """
    tools_dir = os.path.join(_ROOT, "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import gen_literature_notes as GL
    ctx: dict = {}

    def add(op, line):
        lst = ctx.setdefault(op, [])
        if line not in lst:
            lst.append(line)

    for table in GL.THEME_TABLES.values():
        for th in table:
            for op, why in th["ops"]:
                add(op, "%s: %s" % (th["theme"], why))
    for name, rel in sorted(GL.CURATED.items()):
        with open(os.path.join(_ROOT, rel), encoding="utf-8") as f:
            cur = json.load(f)
        for ax in cur.get("axes") or ():
            for op, why in ax.get("ops") or ():
                add(op, "%s: %s" % (ax["name"], why))
    if not ctx:
        raise SystemExit("文献層のテーマ表から op の文脈が 0 件 —— 検索索引を書かない")
    return ctx


def build_search() -> dict:
    """Build the search index from the existing operator help fields.

    ``ja_summary`` and ``ja_detail`` are separate retrieval fields.  The
    compatibility field ``ja_index`` keeps their concatenation for consumers
    that only need to inspect the Japanese coverage; result display remains
    the short ``s`` summary.  日本語の要約と詳細は検索時の重みを分けるため、
    既存のヘルプから別々の欄として出力する。
    """
    tools_dir = os.path.join(_ROOT, "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import opdocs as OD
    ctx = op_contexts()
    ctx_en = op_contexts_en()
    from fullseye.opsearch import LANGS
    recs = OD._records()[0]
    si = OD.summary_i18n()
    notes = scan_notes(OPS_DOCS)
    speed = _speed_by_operator()
    rows, n_tr = [], {lang: 0 for lang in LANGS}
    for r in recs:
        src = (OD.summary_and_rest(r.get("doc"))[0] or "").strip()
        ja_summary = OD.op_summary(r, "ja")[0].strip()
        ja_rest = OD.op_rest(r, "ja")[0].strip()
        # ``ja_summary`` is the current Japanese summary, including the source
        # text when that source is already Japanese.  Keep the detail separate
        # so long bodies cannot dilute the summary field at retrieval time.
        # ``ja_index`` retains RG5's non-duplicating compatibility payload so
        # the normal BM25 layer keeps its established document statistics.
        ja_summary_extra = ja_summary if ja_summary != src else ""
        ja_index = "\n\n".join(x for x in (ja_summary_extra, ja_rest) if x)
        summ = {}
        if src:
            summ["ja"] = src
            e = si.get("%s/%s" % (r["dim"], r["name"])) or {}
            if e.get("fp") == OD.fingerprint(src):
                for lang in LANGS[1:]:
                    if e.get(lang):
                        summ[lang] = e[lang]
        for lang in summ:
            n_tr[lang] += 1
        path = None
        for fm in notes.get(r["name"]) or ():
            if fm.get("dim") == r["dim"]:
                path = fm["path"]
                break
        row = {"n": r["name"], "d": r["dim"], "c": r.get("category"),
               "i": normalize_data_kind(r.get("in")), "o": normalize_data_kind(r.get("out")),
               "h": r.get("halcon") or None, "p": path, "s": summ, "t": ctx.get(r["name"]) or None,
               "te": ctx_en.get(r["name"]) or None, "gpu": r.get("gpu_status", "なし"),
               "ja_summary": ja_summary or None, "ja_detail": ja_rest or None,
               "ja_index": ja_index or None}
        if speed.get(r["name"]):
            row["speed_conditions"] = speed[r["name"]]
        rows.append({k: v for k, v in row.items() if v not in (None, "", {})})
    if not rows:
        raise SystemExit("opdocs の記録が 0 件 —— 検索索引を書かない")
    rows.sort(key=lambda x: (x["d"], x["n"]))
    unknown = sorted(set(ctx) - {r["n"] for r in rows})
    if unknown:                                        # 表が名指しする op は実在する(gen_literature_notes と同じ規約)
        raise SystemExit("文献層の表に実在しない op: %s" % ", ".join(unknown))
    return {"generated_by": "tools/gen_mcp_data.py", "languages": list(LANGS), "n_ops": len(rows),
            "summaries_per_language": n_tr,
            "japanese_index_chars": {"total": sum(len(r.get("ja_index") or "") for r in rows),
                                     "with_text": sum(bool(r.get("ja_index")) for r in rows),
                                     "summary": sum(len(r.get("ja_summary") or "") for r in rows),
                                     "detail": sum(len(r.get("ja_detail") or "") for r in rows),
                                     "summary_with_text": sum(bool(r.get("ja_summary")) for r in rows),
                                     "detail_with_text": sum(bool(r.get("ja_detail")) for r in rows)},
            "ops_with_context": sum(1 for r in rows if r.get("t")),
            "ops": rows}


#: ``fullseye.apply`` で呼ぶ op の階層(レジストリと n 項)。それ以外の台帳 op は ``fullseye.op_run``。
_APPLY_TIERS = ("registry", "nary")
#: テンプレートを別に受け取る照合 op(``apply(..., template=...)``)。``api.apply`` の docstring と同じ 2 本。
from fullseye.opsearch import TEMPLATE_REQUIRED_OPS
_TEMPLATE_OPS = tuple(sorted(TEMPLATE_REQUIRED_OPS))


def _op_tiers() -> dict:
    """op 名 -> その名前を持つ階層の集合(``fullseye.list_ops`` が正本)。"""
    import fullseye
    tiers: dict = {}
    for d in fullseye.list_ops(include_ledger=True, include_algo=True):
        tiers.setdefault(d["name"], set()).add(d.get("tier"))
    return tiers


def card_call(name: str, in_sort, tiers: dict) -> dict:
    """op カードの呼び出し例を、**実際にその op を受け付ける入口**の署名から組む。

    ★2026-11-03(完成度監査 A-2): 以前は全 op に一律 ``fullseye.apply(value, name, 0.5, 0.5)`` と書いていた。
    台帳 op(2,684 件)は ``apply`` が KeyError(「typed-ledger operator ... run it with fullseye.op_run」)で
    拒むので、``fullseye_op_cards`` だけが誤った呼び方を LLM に渡していた。

    返り値: ``{"entry": "apply" | "op_run", "call": <1 行>}``。``<...>`` は値を入れる場所で、中身は型
    (データは sort、つまみは kind)。台帳の呼び方は ``opassist.param_spec`` の**必須**引数だけを並べる
    (省略できるものは既定値で走る)。``op_run`` は ``(result, notes)`` を返す。

    Raises:
        SystemExit: どちらの入口でも呼べない op(カードに呼び方を書けない = 生成を止める、fail-closed)。
    """
    import opassist
    t = tiers.get(name) or set()
    if t & set(_APPLY_TIERS):
        parts = [s.strip() for s in str(in_sort or "image").split("×")]
        value = ("[%s]" % ", ".join("<%s>" % s for s in parts)) if ("nary" in t and len(parts) > 1) else "<%s>" % parts[0]
        extra = ", template=<image>" if name in _TEMPLATE_OPS else ""
        return {"entry": "apply", "call": "fullseye.apply(%s, %r, 0.5, 0.5%s)" % (value, name, extra)}
    if "ledger" in t:
        if opassist._ledger_entry(name)[1] is None:
            raise SystemExit("op カード: %s は list_ops で ledger だが op_run が引けない" % name)
        spec = opassist.param_spec(name)
        data = ["<%s>" % (sp.get("sort") or sp["name"]) for sp in spec if sp["kind"] == "data" and sp.get("required")]
        kw = ["%s=<%s>" % (sp["name"], "text" if sp["kind"] == "text_or_list" else sp["kind"])
              for sp in spec if sp["kind"] != "data" and sp.get("required")]
        return {"entry": "op_run", "call": "fullseye.op_run(%s)" % ", ".join([repr(name)] + data + kw)}
    raise SystemExit("op カード: %s を呼べる入口が無い(list_ops の階層 %s)" % (name, sorted(map(str, t))))


def build_cards(search: dict, knobs: list) -> dict:
    """Build compact, stable cards for small-context models."""
    import opdocs as OD

    acquisition_cautions = {name: {lang: OD.T(text, lang) for lang in OD.LANGS}
                            for name, text in OD.OP_CAUTIONS.items()}
    kt = {r.get("op"): r for r in knobs}
    tiers = _op_tiers()
    rows = []
    for r in search["ops"]:
        name, kr = r["n"], kt.get(r["n"]) or {}
        how = card_call(name, r.get("i"), tiers)
        summaries = r.get("s") or {}
        summary = CARD_SUMMARIES.get(name) or summaries.get("en") or summaries.get("ja") or ""
        card = {"name": name, "in_sort": r.get("i"), "out_sort": r.get("o"),
                "summary": summary[:220]}
        if r.get("speed_conditions"):
            # Cards have a 500-token default budget.  Keep the bilingual measured
            # condition summary here; OP_SEARCH/OP_NOTES retain full ratios and
            # bucket detail. / カードは要約、詳細は検索・ノートに残す。
            card["speed_conditions"] = [{"id": speed.get("id"),
                                         "classification": speed.get("classification"),
                                         "summary": speed.get("summary")}
                                        for speed in r["speed_conditions"]]
        if how["entry"] == "apply":          # a/b は apply の 0..1 つまみ。op_run は名前つきの引数を取る
            card["knobs"] = {"a": kr.get("a_kind") or "unspecified",
                             "b": "unused" if kr.get("b_used") is False else "unspecified"}
        card["cautions"] = ((["type metadata is incomplete"] if not r.get("i") or not r.get("o") else []) +
                            (["knob probe: %s" % kr["status"]] if kr.get("status") not in (None, "determined") else []) +
                            (["op_run returns (result, notes)"] if how["entry"] == "op_run" else []) +
                            CARD_CAUTIONS.get(name, []))
        if name in acquisition_cautions:
            card["cautions"].append(acquisition_cautions[name]["en"])
        card.update(how)
        card["tokens"] = max(1, (len(json.dumps(card, ensure_ascii=False)) + 3) // 4)
        rows.append(card)
    n_entry = {e: sum(1 for c in rows if c["entry"] == e) for e in ("apply", "op_run")}
    return {"generated_by": "tools/gen_mcp_data.py", "n_ops": len(rows), "n_by_entry": n_entry,
            "acquisition_cautions": acquisition_cautions, "ops": rows}


def build_probe(search: dict) -> dict:
    """Publish a CPU-only one-shot probe for each ``(name, input sort)`` variant.

    A registry name can have only one implementation while the search ledger
    also documents typed Python-only variants.  Such a variant is retained as
    ``not_in_registry`` with its own type metadata instead of inheriting the
    registry implementation's probe.
    """
    import warnings
    import numpy as np
    import op_probe
    import ops
    os.environ.setdefault("CUDA_VISIBLE_DEVICES", "-1")
    registry = {o.name: o for o in ops.REGISTRY}
    out = []
    rows = sorted({(r["n"], r.get("i"), r.get("o")): r for r in search["ops"]}.values(),
                  key=lambda r: (r["n"], r.get("i") or "", r.get("o") or ""))
    for row in rows:
        name, in_sort, out_sort = row["n"], row.get("i"), row.get("o")
        op = registry.get(name)
        if op is None or op.in_sort != in_sort or op.out_sort != out_sort:
            out.append({"name": name, "status": "not_in_registry", "in_sort": in_sort,
                        "out_sort": out_sort, "reason": "not executable by fullseye.apply"})
            continue
        input_error = None
        try:
            value = op_probe.sample_input(in_sort, np.random.default_rng(20261028), structured=True)
        except Exception as exc:
            value, input_error = None, "%s: %s" % (type(exc).__name__, str(exc)[:160])
        if value is None:
            out.append({"name": name, "status": "input_unavailable", "in_sort": in_sort,
                        "out_sort": out_sort,
                        "reason": input_error or "no representative input for this sort"})
            continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                result = op.fn(value, 0.5, 0.5)
            arrays = ([result] if isinstance(result, np.ndarray) else
                      [v for v in result.values() if isinstance(v, np.ndarray)] if isinstance(result, dict) else [])
            bad = any(a.dtype.kind in "fc" and not np.isfinite(a).all() for a in arrays)
            status, reason = (("nonfinite", "representative input produced NaN or infinity") if bad else
                              ("shape_mismatch", "representative input produced no value") if result is None else ("ok", None))
        except Exception as exc:
            status, reason = "exception", "%s: %s" % (type(exc).__name__, str(exc)[:240])
        row = {"name": name, "status": status, "in_sort": in_sort, "out_sort": out_sort,
               "probe_input": "op_probe.sample_input(%r, structured=True)" % in_sort}
        if reason:
            row["reason"] = reason
        out.append(row)
    return {"generated_by": "tools/gen_mcp_data.py", "probe": "CPU, a=b=0.5, representative input",
            "n_ops": len(out), "ops": out}


def _dump_compact(obj) -> str:
    # 1 op 1 行(差分が読める)で、行の中は詰める —— indent=1 だと 6 言語ぶんで wheel が太る
    head = {k: v for k, v in obj.items() if k != "ops"}
    lines = [json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in obj["ops"]]
    return json.dumps(head, ensure_ascii=False)[:-1] + ', "ops": [\n' + ",\n".join(lines) + "\n]}\n"


def _dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="書かずに一致を確かめる(不一致で exit 1)")
    a = ap.parse_args(argv)
    search, knobs = build_search(), build_knobs()
    index = build_index()
    targets = {PKG_INDEX: _dump(index), PKG_NOTES: _dump(build_notes()),
               PKG_KNOBS: _dump(knobs), PKG_SEARCH: _dump_compact(search),
               PKG_CARDS: _dump_compact(build_cards(search, knobs)),
               PKG_PROBE: _dump_compact(build_probe(search)),
               PKG_TUNING: _dump(build_tuning(index))}
    os.makedirs(DATA_DIR, exist_ok=True)
    rc = 0
    for name, text in targets.items():
        path = os.path.join(DATA_DIR, name)
        if a.check:
            cur = open(path, encoding="utf-8").read() if os.path.exists(path) else None
            if cur != text:
                print("★%s が古い(`py -3.11 tools/gen_mcp_data.py` で書き直す)" % os.path.relpath(path, _ROOT))
                rc = 1
            continue
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("[gen_mcp_data] %s (%.0f KB)" % (os.path.relpath(path, _ROOT), len(text.encode("utf-8")) / 1024))
    if not a.check:
        idx, notes = json.loads(targets[PKG_INDEX]), json.loads(targets[PKG_NOTES])
        knobs = json.loads(targets[PKG_KNOBS])
        print("[gen_mcp_data] index %d op / notes %d op (%d 枚) / knobs %d op"
              % (idx["n_ops"], notes["n_ops"], notes["n_notes"], len(knobs)))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
