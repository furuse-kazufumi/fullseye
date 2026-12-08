# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Find operators by what they do, in any of the supported languages -> ranked rows.

意味で op を引く検索(RAG の入口)。``fullseye.search_ops("ノイズ除去")`` /
``fullseye-rag search "remove noise"`` / MCP ``fullseye_find_ops`` が同じ関数を呼ぶ。

**なぜ要るか(2026-10-07 実測)**: 知識層のノート ``docs/ops`` は本文が日本語なので、grep は
「Rauschen」「降噪」「잡음」で 0 件、「vanishing point」でも 0 件だった。op 名の部分一致
(MCP ``fullseye_search_ops``)は名前を知っている人にしか効かない。一方で全 op の要約は
``docs/i18n/op_summary.json`` に en / zh / tw / ko / de の訳がある —— それを検索面にする。

**何を照合するか**: op 名(``_`` で区切った語)・HALCON 名・族 / 分類・入出力の型と、
要約の多言語訳(ja 原文 + en / zh / tw / ko / de / hi)、それに人が書いた**文脈**(文献層のテーマ → op の
対応表の「テーマ: なぜ使うか」、日本語の原文 ``t`` と英訳 ``te``、2026-10-15)。順位は BM25(語の希少さで重み付け)。
文脈は要約と同じ重み —— 現場の言い方(「溶接ビード」/ "weld bead")を、表がその op に付けたときだけ拾う。

**語の切り方**(依存ゼロ・決定的): ラテン文字は語ごと(6 文字を超える語は先頭 6 文字に
縮めて ``denoise`` / ``denoising``、``segment`` / ``segmentation`` を同じ語にする)、漢字・仮名・
ハングルは 2 文字ずつ(分かち書きが無い言語でも部分一致が効く)。埋め込みは使わない ——
同義語(「ぼかし」と「平滑化」)は拾えないので、0 件なら別の言い方を試す(``hint`` に出す)。

**索引** ``fullseye/data/OP_SEARCH.json`` は ``tools/gen_mcp_data.py`` が書き、wheel に同梱する
(``pip install fullseye`` だけで動く)。checkout でも同じ複製を読む —— 生成物と正本の一致は
``regen_all --check`` が CI で数える。
"""
from __future__ import annotations

import json
import math
import re
import time
import unicodedata
from collections import Counter
from difflib import get_close_matches

__all__ = ["search_ops", "plan", "describe", "choose", "plan_chain", "op_cards", "tuning_cards", "choose_op", "required_inputs", "param_space",
           "pipeline_shape", "pattern_skeleton", "sort_guide",
           "load_index", "tokenize", "detect_lang", "normalize_sort", "sort_aliases", "known_sorts", "known_dims",
           "known_categories", "check_vocab", "LANGS", "main"]

#: 要約を持つ言語(ja = 原文)。表示言語の既定は問い合わせの文字種から決める(:func:`detect_lang`)。
LANGS = ("ja", "en", "zh", "tw", "ko", "de", "hi")
PKG_SEARCH = "OP_SEARCH.json"
PKG_CARDS = "OP_CARDS.json"
PKG_PROBE = "OP_PROBE.json"
PKG_GRAPH = "OP_GRAPH.json"
PKG_FAMILIES = "OP_FAMILIES.json"
PKG_SHAPES = "OP_SHAPES.json"
PKG_TUNING = "TUNING_CARDS.json"
TEMPLATE_REQUIRED_OPS = frozenset({"ncc_locate", "shape_locate"})
_STEM = 6
_K1, _B = 1.2, 0.75
#: 場ごとの重み: 名前に入っている語は要約の語より強い手掛かり
_W_NAME, _W_HALCON, _W_META, _W_SUMMARY = 3, 2, 1, 1
#: 文脈(文献層のテーマ表で人がその op に書いた行)の重み。要約と同じ。
_W_CONTEXT = 1

_LATIN = re.compile(r"[0-9a-zß-ɏ]+")
_CJK = re.compile(r"[぀-ヿ㐀-䶿一-鿿豈-﫿]+")
_HANGUL = re.compile(r"[가-힯ᄀ-ᇿ㄰-㆏]+")
_KANA = re.compile(r"[぀-ヿ]")
#: デーヴァナーガリー(ヒンディー語)。語は空白で区切られるので語ごとに切る(母音記号・virama も語の内側)
_DEVANAGARI = re.compile(r"[ऀ-ॿ꣠-ꣿ]+")
_GERMAN_WORDS = frozenset({
    "der", "die", "das", "und", "nicht", "mit", "ein", "eine", "eines", "einer",
    "ist", "sind", "war", "was", "auch", "will", "hat", "bild", "kante", "kanten",
    "erkennen", "rauschen", "filter", "glattung", "unterdrueckung",
})
# These short words are shared with English or are common English readings.
# Diese kurzen Wörter sind mit dem Englischen geteilt oder dort ebenfalls üblich.
_GERMAN_AMBIGUOUS = frozenset({
    "der", "die", "das", "und", "nicht", "mit", "ein", "eine", "eines", "einer",
    "war", "was", "auch", "will", "hat", "filter",
})
_ENGLISH_WORDS = frozenset({
    "a", "an", "and", "are", "also", "diameter", "dimensions", "edge", "find", "for",
    "has", "have", "inspection", "is", "measure", "measurement", "noise", "of", "the",
    "to", "was", "will", "with",
})
_GERMAN = re.compile(r"[äöüß]|\b(?:%s)\b" % "|".join(sorted(_GERMAN_WORDS)))

_CACHE: dict = {}

# Deterministic shop-floor vocabulary.  The Japanese terms come from the
# docs/ops descriptions/synonym table; the canonical operator vocabulary is
# also exercised by docs/ops/rag_benchmark.json.  A rule contributes a fixed
# number of points and is returned verbatim as planning evidence.
_GOAL_RULES = (
    {"terms": ("暗い欠陥", "暗い傷", "dark defect", "dark flaw"),
     "ops": ("bothat", "gray_bothat", "cv_blackhat"), "points": 80.0,
     "description": "black/bottom-hat: 周囲より暗い小さな欠陥を抽出",
     "source": "docs/ops/2d/morphology/bothat.md"},
    {"terms": ("照明むら", "照明ムラ", "uneven illumination", "illumination gradient"),
     "ops": ("sk_rolling_ball", "adaptive_gauss_thresh", "dyn_threshold"), "points": 80.0,
     "description": "rolling-ball/background estimate: 緩やかな照明むらを背景として除去",
     "source": "docs/ops/2d/smoothing/sk_rolling_ball.md"},
    {"terms": ("細い傷", "細線", "thin scratch", "fine scratch"),
     "ops": ("morph_grad", "lines_gauss", "canny"), "points": 80.0,
     "description": "line/gradient response: 細い線状欠陥を強調",
     "source": "docs/ops/2d/guides/gallery2d_contour_measure.md"},
)


def _goal_evidence(goal: str) -> dict[str, list[dict]]:
    """Return fixed semantic boosts keyed by op, including auditable evidence."""
    q = unicodedata.normalize("NFKC", str(goal or "")).lower()
    out: dict[str, list[dict]] = {}
    for rule in _GOAL_RULES:
        matched = next((term for term in rule["terms"]
                        if unicodedata.normalize("NFKC", term).lower() in q), None)
        if not matched:
            continue
        for op in rule["ops"]:
            out.setdefault(op, []).append({
                "term": matched, "op": op, "field": "docs/ops description",
                "matched_description": rule["description"],
                "points": rule["points"], "source": rule["source"],
            })
    return out


def _load_json(name: str) -> dict:
    """Load a non-op-list generated table, refusing missing or empty data."""
    key = "json:" + name
    if key in _CACHE:
        return _CACHE[key]
    from importlib.resources import files
    p = files("fullseye") / "data" / name
    if not p.is_file():
        raise FileNotFoundError("fullseye/data/%s is missing; run tools/gen_op_facets.py" % name)
    obj = json.loads(p.read_text(encoding="utf-8"))
    if not obj:
        raise ValueError("%s is empty" % name)
    _CACHE[key] = obj
    return obj


def _graph() -> dict:
    g = _load_json(PKG_GRAPH)
    if not g.get("nodes") or not g.get("edges"):
        raise ValueError("%s has an empty node or edge set" % PKG_GRAPH)
    return g


def _identity_tables() -> tuple[dict[str, str], dict[str, list[str]]]:
    """Return a stable semantic/runtime identity and its aliases for every op."""
    edges = {e["op"]: e for e in _graph()["edges"]}
    summaries = {r["name"]: r.get("summary", "") for r in _load_json(PKG_CARDS).get("ops", [])}
    keys = {name: "op:" + name for name in edges}
    for name in edges:
        text = summaries.get(name, "").lower()
        identical = re.search(r"identical to\s+`*([a-z0-9_]+)", text)
        if identical:
            keys[name] = "identical:" + identical.group(1)
    # Resolve 'identical to X' onto X's identity when possible.
    for name, key in list(keys.items()):
        if key.startswith("identical:") and key[10:] in keys:
            keys[name] = keys[key[10:]]
    groups = {}
    for name, key in keys.items():
        groups.setdefault(key, []).append(name)
    return keys, {key: sorted(names) for key, names in groups.items()}


def sort_aliases() -> dict[str, str]:
    """Return the generated OP_GRAPH sort aliases used at every public boundary."""
    return dict(_graph().get("sort_aliases", {}))


def normalize_sort(value: str | None) -> str | None:
    """Canonicalize a sort name with OP_GRAPH's generated alias table."""
    if value is None:
        return None
    aliases = sort_aliases()
    return aliases.get(value.lower(), aliases.get(value, value))


def known_sorts() -> set[str]:
    """Canonical sorts declared by the generated typed graph."""
    graph = _graph()
    values = {x for edge in graph["edges"] for x in [edge.get("output"), *edge.get("inputs", [])] if x}
    values |= {x["sort"] for x in graph.get("acquirable_sorts", []) if x.get("sort")}
    # Public listing/index rows also contain the legacy layer spellings
    # (``seq``, ``video``, ``mask`` …). They remain valid filter vocabulary;
    # graph planning still uses the canonical forms. / 台帳の実在語も門へ。
    try:
        values |= {row.get("i") for row in load_index().get("rows", ()) if row.get("i")}
        values |= {row.get("o") for row in load_index().get("rows", ()) if row.get("o")}
    except Exception:  # noqa: BLE001
        pass
    # Composite graph labels are internal hyperedge bookkeeping, not public
    # filter vocabulary (for example ``any × any``).
    values = {x for x in values if "×" not in str(x)}
    return values | {normalize_sort(x) for x in values}


def known_dims() -> set[str]:
    """Return the generated operator-index dimension vocabulary / 次元語彙。"""
    return {str(row.get("d")).lower() for row in load_index().get("rows", ()) if row.get("d")}


def known_categories() -> set[str]:
    """Return sample-data manifest categories / サンプル台帳のカテゴリ語彙。"""
    import sample_data
    return {str(row.get("category")) for row in sample_data.MANIFEST if row.get("category")}


def _vocab_error(label: str, value: str, choices: set[str]) -> ValueError:
    ordered = sorted(choices)
    close = get_close_matches(value.lower(), ordered, n=3, cutoff=0.4)
    detail = "; did you mean: %s?" % ", ".join(repr(x) for x in close) if close else ""
    candidates = ", ".join(repr(x) for x in (close or ordered[:3]))
    return ValueError("unknown %s %r (candidates: %s%s)" % (label, value, candidates, detail))


def check_vocab(value: str | None, field: str) -> str | None:
    """Validate and canonicalize a public filter vocabulary / 公開フィルタ語彙を検査する。"""
    if value is None or value == "":
        return value
    if not isinstance(value, str):
        raise ValueError("%s must be a string, got %r" % (field, value))
    label = "sort" if field.endswith("_sort") else field
    if label in {"sort", "in", "out", "start", "goal"}:
        canonical = normalize_sort(value.lower())
        if canonical == "any":
            return canonical
        choices = known_sorts() | {"seq"}  # algorithm-tier listing vocabulary
    elif label == "dim":
        canonical = value.lower()
        choices = known_dims()
    elif label == "category":
        canonical = value.lower()
        choices = known_categories()
    else:
        raise ValueError("unknown vocabulary field %r" % field)
    if canonical not in choices:
        raise _vocab_error(label, value, choices)
    return canonical


# Kept for internal callers and old imports; all boundaries use the same function.
_sort = normalize_sort


def _result(ok: bool, reason: str, *, hint: str = "", next_tool: str | None = None,
            surface: str = "python", **data) -> dict:
    names={"plan":"fullseye_plan","find_ops":"fullseye_find_ops","describe":"fullseye_describe",
           "choose":"fullseye_choose","op_cards":"fullseye_op_cards"}
    # 1.2.5 compatibility: every surface keeps the ``next_tool`` key with the MCP tool name.
    # 1.2.5 互換: どの面でも ``next_tool`` 鍵を MCP の道具名で返す(鍵を消すと 1.2.5 の呼び出し側が壊れる)。
    del surface
    return {"ok": ok, "reason": reason, "hint": hint, "next_tool": names.get(next_tool, next_tool), **data}


def _plan_dag(root: dict) -> tuple[list[dict], list[str]]:
    """Flatten one derivation tree into a dependency DAG with stable references."""
    stages, seen = [], {}
    def emit(node):
        if node.get("base") is not None:
            return "have:%s" % node["base"]
        key = node["signature"]
        if key in seen:
            return seen[key]
        refs = [emit(child) for child in node["children"]]
        ref = "stage:%d" % (len(stages) + 1)
        seen[key] = ref
        stages.append({"id": ref, "op": node["edge"]["op"], "inputs": refs,
                       "in_sorts": node["edge"]["inputs"], "out_sort": node["sort"],
                       "params": {}})
        return ref
    output = emit(root)
    return stages, [output]


def _hypergraph_plans(starts: list[str], want: str, query: str, *, executable_only: bool,
                      k: int, max_depth: int, max_expansions: int, max_generated: int,
                      timeout_ms: int,
                      allow_sources: bool) -> tuple[list[dict], dict]:
    """Knuth-style relaxation: retain bounded derivations per type, never type sets."""
    graph = _graph()
    score_rows = search_ops(query, k=len(graph["edges"]))["ops"]
    scores = {r["name"]: r["score"] for r in score_rows}
    semantic = _goal_evidence(query)
    for op, rows in semantic.items():
        scores[op] = scores.get(op, 0.0) + sum(float(row["points"]) for row in rows)
    identities, groups = _identity_tables()
    # Search presents one representative per implementation, but planning
    # still needs the representative's relevance on every executable alias.
    for row in score_rows:
        for alias in groups.get(identities.get(row["name"]), ()):
            scores.setdefault(alias, row["score"])
    # Generated ledgers can lag behind the canonical sort vocabulary (for
    # example OP_SEARCH used ``images`` while OP_GRAPH used ``seq<image>``).
    # Normalize both graph sides here, rather than relying on every generator
    # having changed spelling in lockstep.
    # ★2026-11-13(AI の役での検証、報告 3): 型の直し方の候補に hx_gen_empty_region(入力を形のためだけに読み、
    #   中身を見ない生成の op)が出て、従うと count_obj = 0 が判定 ok で返った。入力の中身を読まない op
    #   (MCP_INPUT_INDEPENDENT.json、採点が断る一覧と同じ)は経路の途中に置かない。
    blind = _input_independent_names()
    edges = [{**e, "inputs": [normalize_sort(x) for x in e.get("inputs", ())],
              "output": normalize_sort(e.get("output"))}
             for e in graph["edges"] if (e.get("verified_executable") or not executable_only)
             and e["op"] not in blind
             and normalize_sort(e.get("output")) not in ("unknown", "any")
             and "unknown" not in {normalize_sort(x) for x in e.get("inputs", ())}]
    import heapq
    import itertools
    by_input = {}
    for edge in edges:
        for sort in set(edge.get("inputs", ())):
            by_input.setdefault(sort, []).append(edge)
    best = {s: [{"base": s, "sort": s, "cost": 0.0, "depth": 0,
                 "signature": "have:%s" % s, "consumed": frozenset({s})}] for s in starts}
    started=time.monotonic(); expanded=0; generated=0; capped=None; heap=[]; queued=set(); serial=0
    generation_stopped=max_generated<=0
    if generation_stopped: capped="max_generated"
    def enqueue(edge):
        nonlocal capped, generated, generation_stopped, serial
        if generation_stopped:
            return
        ins=edge.get("inputs",[])
        if not ins:
            combos=[()] if allow_sources and edge.get("type_semantics")=="source" else []
        elif "poly" in ins or any(not best.get(inp) for inp in ins):
            combos=[]
        else:
            combos=itertools.islice(itertools.product(*(best[inp][:k] for inp in ins)),k*k)
        for children0 in combos:
            if generation_stopped:
                return
            children=list(children0); depth=1+max((x["depth"] for x in children),default=0)
            if depth>max_depth: continue
            out=edge["output"]
            if out=="poly": out=children[0]["sort"] if children else "unknown"
            consumed=frozenset().union(*(x["consumed"] for x in children)) if children else frozenset()
            if not consumed and not allow_sources: continue
            sig="%s(%s)"%(edge["op"],",".join(x["signature"] for x in children))
            if sig in queued: continue
            queued.add(sig); relevance=max(0.0,scores.get(edge["op"],0.0))
            cost=sum(x["cost"] for x in children)+1.0/(1.0+relevance)
            row={"sort":out,"cost":cost,"depth":depth,"edge":edge,"children":children,
                 "signature":sig,"consumed":consumed}
            serial+=1; heapq.heappush(heap,(cost,depth,serial,row)); generated+=1
            if generated>=max_generated:
                # JA: 上限件目は積み、以後の生成だけを止める。積み済みheapは決定的な順で
                # 最後まで展開し、その中から結果を返すため、部分探索でも既知の候補を捨てない。
                # EN: Push the limit-th candidate, disable further generation, then drain the
                # already-queued deterministic heap so partial searches still return known results.
                capped="max_generated"; generation_stopped=True; return
    for edge in edges: enqueue(edge)
    while heap:
        if expanded>=max_expansions:
            if capped is None: capped="max_expansions"
            break
        if (time.monotonic()-started)*1000>=timeout_ms: capped="timeout_ms"; break
        _cost,_depth,_serial,row=heapq.heappop(heap); expanded+=1
        rows=best.setdefault(row["sort"],[])
        if any(x["signature"]==row["signature"] for x in rows): continue
        rows.append(row); rows.sort(key=lambda x:(x["cost"],x["depth"],x["signature"]))
        # Seven-proposal mode needs an over-complete pool for diversity, but only
        # at the wanted sort where the Jaccard filter picks the final plans.
        # Widening every intermediate sort made the search ~15x slower; the bounded
        # beam also keeps the deterministic expansion budget useful.
        # JA: 中間型を広げないことで、決定的な展開数予算の範囲に探索を保つ。
        # Explicit legacy k values stay ranking-compatible with their old beam.
        del rows[(k * 8 if k == 7 and row["sort"] == want else k):]
        # The extra pool only feeds the final diversity filter; expanding further
        # from it would re-create the wide beam downstream.
        if row not in rows[:k]: continue
        for edge in by_input.get(row["sort"],[]): enqueue(edge)
    plans = []
    selected=[]
    for root in best.get(want, []):
        if root.get("base") is not None or not root["consumed"]:
            continue
        stages, outputs = _plan_dag(root)
        ops=frozenset(x["op"] for x in stages)
        # Do not return near-copies which merely change the final edge.  A
        # Jaccard ceiling keeps genuinely different approaches available.
        if selected and any((len(ops & old) / len(ops | old)) >= 0.70 for old in selected):
            continue
        selected.append(ops)
        edge_by_name = {e["op"]: e for e in graph["edges"]}
        traits = []
        for op in [x["op"] for x in stages]:
            e = edge_by_name.get(op, {})
            trait = e.get("family") or e.get("category") or op
            if trait not in traits:
                traits.append(trait)
        difference = ", ".join(str(x) for x in traits[:3]) or "typed route"
        plans.append({"dag": {"stages": stages, "outputs": outputs},
                      "ops": [x["op"] for x in stages], "weight": round(root["cost"], 6),
                      "depth": root["depth"], "consumed_have": sorted(root["consumed"]),
                      "evidence": [item for op in [x["op"] for x in stages]
                                   for item in semantic.get(op, ())],
                      "difference": difference,
                      "line": "%s | %s -> %s" % (" -> ".join(x["op"] for x in stages),
                                                    ",".join(starts), want)})
        if len(plans) == k:
            break
    meta = {"expanded": expanded, "generated": generated,
            "elapsed_ms": round((time.monotonic() - started) * 1000, 3),
            "limit_reached": capped, "deterministic": capped != "timeout_ms",
            "unknown_edges_excluded": sum(
                e.get("output") in ("unknown", "any") or "unknown" in e.get("inputs", ())
                for e in graph["edges"])}
    return plans, meta


def plan(have, want: str, direction: str = "forward", pattern: str | None = None,
         constraints: dict | None = None, goal: str | None = None, *, _surface: str = "python",
         _validate_vocab: bool = True) -> dict:
    """Find minimum-cost typed hypergraph derivations and return dependency DAGs."""
    constraints = constraints or {}
    from fssystem import PLAN_MAX_GENERATED_DEFAULT, get_system
    if direction not in ("forward", "backward"):
        return _result(False, "direction must be forward or backward", hint="use direction='forward' or 'backward'",
                       next_tool="plan", surface=_surface)
    if _validate_vocab:
        try:
            want = check_vocab(want, "sort")
            starts = [check_vocab(x, "sort") for x in (have if isinstance(have, (list, tuple, set)) else [have]) if x]
        except ValueError as exc:
            return _result(False, "unknown sort", hint=str(exc), next_tool="find_ops", surface=_surface,
                           have=list(have) if isinstance(have, (list, tuple, set)) else [have],
                           want=want, direction=direction, partial=None, blocked_at=[])
    else:
        # Internal search explanations may contain composite hyperedge labels
        # such as ``image × image``. They are not public vocabulary input.
        starts = list(have if isinstance(have, (list, tuple, set)) else [have])
    query = str(goal or constraints.get("goal") or constraints.get("query") or want)
    max_depth = int(constraints.get("max_depth", get_system("plan_max_depth")))
    k = int(constraints.get("k", get_system("plan_k")))
    executable_only = constraints.get("executable_only", True)
    if direction == "backward":
        starts = sorted({check_vocab(x["sort"], "sort") for x in _graph().get("acquirable_sorts", [])})
    solutions, meta = _hypergraph_plans(starts, want, query, executable_only=executable_only, k=k,
                                        max_depth=max_depth,
                                        max_expansions=int(constraints.get("max_expansions", get_system("plan_max_expansions"))),
                                        max_generated=max(0, min(
                                            int(constraints.get("max_generated", PLAN_MAX_GENERATED_DEFAULT)),
                                            PLAN_MAX_GENERATED_DEFAULT,
                                        )),
                                        timeout_ms=int(constraints.get("timeout_ms", get_system("plan_timeout_ms"))),
                                        allow_sources=direction == "backward")
    if not solutions:
        return _result(False, "no executable typed path", hint="inspect blocked_at or broaden have",
                       next_tool="find_ops", surface=_surface,
                       have=starts, want=want, direction=direction, partial=meta, blocked_at=[want])
    solutions = _normalized_threshold_alternative(solutions, starts, want, k, query)
    cards = tuning_cards(query, [op for p in solutions for op in p.get("ops", ())], limit=3)
    result = _result(True, "executable typed path found", next_tool="op_cards", surface=_surface, have=starts, want=want,
                     goal=query, direction=direction, pattern=pattern, executable_only=executable_only,
                     search=meta, plans=solutions, tuning_cards=cards)
    # A bounded search may find a route before exhausting the frontier.  Keep
    # the partial-search contract visible even in that successful case.
    # 上限到達前に経路が見つかっても、未探索部分がある事実を応答から落とさない。
    if meta["limit_reached"]:
        result["partial"] = meta
    return result


_RAW_GLOBAL_THRESHOLDS = frozenset({
    "threshold", "otsu", "auto_threshold", "binary_threshold", "bin_threshold",
    "cv_otsu", "sk_otsu", "sk_li", "sk_yen", "threshold_triangle",
    "threshold_isodata", "threshold_kittler", "threshold_kapur",
})


def _normalized_threshold_alternative(solutions: list[dict], starts: list[str], want: str,
                                      k: int, query: str = "") -> list[dict]:
    """Replace the least-ranked near-duplicate with one explicit normalize→kσ route."""
    if not solutions or "image" not in starts or want not in ("mask", "region"):
        return solutions
    query_words = set(_norm(query).split())
    raw_threshold_request = "threshold" in query_words and bool(
        query_words.intersection({"raw", "fixed", "global", "intensity"})
    )
    if not raw_threshold_request and not any(
        _RAW_GLOBAL_THRESHOLDS.intersection(p.get("ops", ())) for p in solutions
    ):
        return solutions
    if any("image_standardize" in p.get("ops", ()) for p in solutions):
        return solutions
    edges = {e["op"]: e for e in _graph()["edges"]}
    standardize, threshold = edges.get("image_standardize"), edges.get("sigma_threshold")
    if not standardize or not threshold or not standardize.get("verified_executable") or not threshold.get("verified_executable"):
        return solutions
    stages = [
        {"id": "stage:1", "op": "image_standardize", "inputs": ["have:image"],
         "in_sorts": standardize.get("inputs", ["image"]), "out_sort": standardize.get("output", "image"),
         "params": {"method": "robust"}},
        {"id": "stage:2", "op": "sigma_threshold", "inputs": ["stage:1"],
         "in_sorts": threshold.get("inputs", ["image"]), "out_sort": threshold.get("output", want),
         "params": {"k": 3.0, "polarity": "bright", "standardization": "none"}},
    ]
    alt = {"dag": {"stages": stages, "outputs": ["stage:2"]},
           "ops": ["image_standardize", "sigma_threshold"],
           "weight": round(max(float(p.get("weight", 0.0)) for p in solutions) + 0.001, 6),
           "depth": 2, "consumed_have": ["image"],
           "difference": "robust normalization, threshold in sigma units",
           "alternative_kind": "normalized_threshold",
           "line": "image_standardize -> sigma_threshold | image -> %s" % want}
    out = list(solutions)
    if len(out) >= k:
        out[-1] = alt
    else:
        out.append(alt)
    return out


def _gpu_paths(name: str) -> dict | None:
    """op の GPU 版の有無・種類・倍率(AI が実行前に CPU / GPU を選ぶため)。:func:`gpu_route.describe`。

    台帳が読めなければ ``None``(説明そのものは返す)。
    """
    try:
        import gpu_route
        return gpu_route.describe(name)
    except Exception:  # noqa: BLE001 - 付記の失敗で説明を落とさない
        return None


def _name_suggestions(kind: str, name: str) -> tuple[list[str], list[str]]:
    """Return up to three close names and the known family list for failed describes."""
    if kind == "family":
        known = sorted(f["name"] for f in _load_json(PKG_FAMILIES).get("families", []))
        return get_close_matches(name, known, n=3, cutoff=0.6), known
    if kind == "op":
        names = {e.get("op") for e in _graph().get("edges", ()) if e.get("op")}
        names.update(row.get("n") for row in load_index().get("rows", ()) if row.get("n"))
        from api import near_op_names
        return near_op_names(name, candidates=names, n=3), []
    return [], []


def describe(kind: str, name: str, budget_tokens: int = 800, *, _surface: str = "python") -> dict:
    """Describe one sort, op, or family; never dump the complete inventory."""
    if kind == "sort":
        try:
            checked = check_vocab(name, "sort")
        except ValueError:
            return _result(False, "unknown name", hint="use fullseye_describe(kind='sort', name=...)" +
                           ("; near: " + ", ".join(get_close_matches(name, sorted(known_sorts()), n=3, cutoff=.6))
                            if get_close_matches(name, sorted(known_sorts()), n=3, cutoff=.6) else ""),
                           next_tool="find_ops", surface=_surface,
                           description={"found": False, "name": name, "near": []})
        r = sort_guide(checked)
    elif kind == "op":
        edge = next((e for e in _graph()["edges"] if e["op"] == name), None)
        if edge is not None:
            indexed = next((row for row in load_index()["rows"] if row.get("n") == name), None)
            edge = dict(edge)
            edge["gpu"] = (indexed or {}).get("gpu", "なし")
            edge["gpu_paths"] = _gpu_paths(name)
        r = {"found": edge is not None, "op": edge, "param_space": param_space(name, {}) if edge else None}
    elif kind == "family":
        fam = next((f for f in _load_json(PKG_FAMILIES)["families"] if f["name"] == name), None)
        r = {"found": fam is not None, "family": fam}
    else:
        return _result(False, "kind must be sort, op, or family", hint="choose a supported kind",
                       next_tool="describe", surface=_surface)
    found = bool(r.get("found", True))
    next_step = "choose"
    hint = ""
    if not found:
        near, known = _name_suggestions(kind, name)
        if near:
            hint = "近い名前: " + ", ".join(near)
        elif kind == "family":
            hint = "既知の族: " + ", ".join(known)
        if kind == "family":
            r["known"] = known
        r["near"] = near
        next_step = "find_ops"
    return _result(found, "description found" if found else "unknown name", hint=hint,
                   next_tool=next_step, surface=_surface, description=r, budget_tokens=budget_tokens)


_CHOICE_CONSTRAINT_HINT = "使える鍵 / allowed keys: device, batch, time_budget_ms, exact, edge_preserving, stable"


def choose(candidates: list[str], constraints: dict | None = None, *, _surface: str = "python") -> dict:
    """Filter candidates using only measured facts; reject unknown constraints."""
    allowed = {"device", "batch", "time_budget_ms", "exact", "edge_preserving", "stable"}
    unknown = sorted(set(constraints or {}) - allowed)
    if unknown:
        return _result(False, "unknown constraint keys", hint=_CHOICE_CONSTRAINT_HINT + "; remove: " + ", ".join(unknown),
                       next_tool="describe", surface=_surface)
    rows, missing_facts = [], []
    for name in candidates:
        edge = next((e for e in _graph()["edges"] if e["op"] == name), None)
        if edge:
            missing=[]
            if constraints and constraints.get("device") == "cuda" and edge.get("gpu_timing") in (None,"unmeasured"):
                missing.append("cuda timing")
            if constraints and "time_budget_ms" in constraints and edge.get("cpu_timing_ms") is None:
                missing.append("cpu timing")
            if missing:
                missing_facts.append({"op":name,"missing":missing})
                continue
            rows.append({"op": name, "eligible": edge.get("verified_executable", False), "ranked": False,
                         "reason": "no comparable measurement"})
    return _result(bool(rows), "candidates filtered; not ranked without measurements" if rows else "no measured candidate satisfies constraints",
                   next_tool="op_cards", surface=_surface, candidates=rows, missing_measurements=missing_facts)


def choose_op(family: str, constraints: dict | None = None) -> dict:
    """Filter a hand-ledger family; rank only when comparable measurements exist."""
    constraints = constraints or {}
    fs = _load_json(PKG_FAMILIES).get("families") or []
    fam = next((x for x in fs if x.get("name") == family), None)
    if fam is None:
        return _result(False,"unknown family",hint="choose one of: "+", ".join(sorted(x["name"] for x in fs)),
                       next_tool="describe",family=family,matches=[],families=sorted(x["name"] for x in fs),fail_closed=True)
    allowed={"time_budget_ms","exact","edge_preserving","stable","device","batch","pixels"}
    unknown=sorted(set(constraints)-allowed)
    if unknown:
        return _result(False,"unknown constraint keys",hint="remove: "+", ".join(unknown),next_tool="describe",
                       family=family,matches=[],fail_closed=True)
    graph = {e["op"]: e for e in _graph()["edges"]}
    missing, ranked = [], []
    fact_constraints = {"time_budget_ms", "exact", "edge_preserving", "stable"} & set(constraints)
    for row in fam["ops"]:
        e = graph[row["op"]]
        reasons = ["member of %s by hand ledger: %s" % (family,row.get("membership_source"))]
        lacks = []
        if fact_constraints:
            lacks.extend(sorted(fact_constraints))
        device = constraints.get("device")
        if device == "cuda" and e.get("gpu_timing") in (None, "unmeasured"):
            lacks.append("cuda timing")
        if lacks:
            missing.extend("%s: %s" % (row["op"], x) for x in lacks)
            continue
        ranked.append({"op": row["op"], "ranked": row.get("complexity_exponent") is not None, "reasons": reasons,
                       "device": device or "unspecified", "batch": constraints.get("batch", 1)})
    return _result(bool(ranked),"measured candidates filtered" if ranked else "no candidate satisfies measured constraints",
                   hint="inspect missing measurements",next_tool="op_cards",family=family,constraints=constraints,
                   matches=ranked,missing=sorted(set(missing)),fail_closed=not bool(ranked))


def required_inputs(goal_sort: str, max_depth: int = 4, k: int = 10) -> dict:
    """Search the transposed typed hypergraph (AND inputs, OR producing edges)."""
    def integer_knob(name, value, minimum):
        if isinstance(value, bool):
            raise ValueError("%s must be a finite integer >= %d" % (name, minimum))
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("%s must be a finite integer >= %d" % (name, minimum)) from None
        if not math.isfinite(number) or number < minimum or not number.is_integer():
            raise ValueError("%s must be a finite integer >= %d" % (name, minimum))
        return int(number)

    max_depth = integer_knob("max_depth", max_depth, 0)
    k = integer_knob("k", k, 1)
    g = _graph()
    try:
        goal_sort = check_vocab(goal_sort, "goal_sort")
    except ValueError as exc:
        return {"goal_sort": goal_sort, "solutions": [], "blocked_at": [goal_sort],
                 "reason": "unknown sort", "hint": str(exc)}
    sorts = {n["sort"] for n in g["nodes"]}
    if goal_sort not in sorts:
        return {"goal_sort": goal_sort, "solutions": [], "blocked_at": [goal_sort], "reason": "unknown sort"}
    by_out = {}
    for e in g["edges"]:
        by_out.setdefault(e["output"], []).append(e)
        if e["output"] == "any":
            for s in sorts:
                by_out.setdefault(s, []).append(e)
    acquirable = {r["sort"]: r["source"] for r in g.get("acquirable_sorts", [])}

    def walk(sort, depth, seen):
        if sort in acquirable:
            return [({sort}, ["acquire:%s" % sort], 0.0)]
        if depth == 0 or sort in seen:
            return []
        out = []
        for edge in by_out.get(sort, ()):                       # OR: any producer
            combos = [(set(), [], 0.0)]
            for inp in edge["inputs"]:                          # AND: every input
                if inp == "any":
                    inp = sort
                branches = walk(inp, depth - 1, seen | {sort})
                if not branches:
                    combos = []
                    break
                combos = [(a | b, pa + pb, wa + wb) for a, pa, wa in combos
                          for b, pb, wb in branches][:k * 4]
            out.extend((s, p + [edge["op"]], w + 1.0) for s, p, w in combos)
        return out

    raw = walk(goal_sort, max_depth, set())
    uniq = {}
    for inputs, path, weight in raw:
        seen_acquire=set()
        path=[step for step in path if not step.startswith("acquire:") or not (step in seen_acquire or seen_acquire.add(step))]
        key = tuple(sorted(inputs))
        old = uniq.get(key)
        if old is None or (weight, path) < (old[2], old[1]): uniq[key] = (inputs, path, weight)
    sols = [{"inputs": sorted(v[0]), "path": v[1], "weight": v[2],
             "acquisition": [{"sort": x, "source": acquirable.get(x)} for x in sorted(v[0])]}
            for v in sorted(uniq.values(), key=lambda x: (len(x[0]), x[2], sorted(x[0])))[:k]]
    blocked = [] if sols else sorted({goal_sort} | {i for e in by_out.get(goal_sort, ()) for i in e["inputs"]
                                      if i not in acquirable and i not in by_out})
    return _result(bool(sols), "backward path found" if sols else "no acquisition-rooted path",
                   hint="inspect blocked_at" if not sols else "", next_tool="op_cards" if sols else "find_ops",
                   goal_sort=goal_sort, solutions=sols, blocked_at=blocked, semantics="transpose AND-OR search")


def param_space(op: str, input_context: dict | None = None) -> dict:
    """Return context-narrowed normalized knob ranges without inventing physical units."""
    input_context = input_context or {}
    edge = next((e for e in _graph()["edges"] if e["op"] == op), None)
    if edge is None:
        try:
            from api import _did_you_mean
            hint = _did_you_mean(op)
        except Exception:  # noqa: BLE001
            hint = ""
        raise ValueError("unknown op: %s%s" % (op, hint))
    params = {}
    for name, meta in edge.get("parameters", {}).items():
        rec = dict(meta)
        if not rec.get("used"):
            rec.update({"search": False, "reason": "measured unused knob" if rec.get("source") != "unmeasured" else "no measured effect"})
        else:
            lo, hi = 0.0, 1.0
            reasons = ["measured normalized range"]
            width_value = input_context.get("width", input_context.get("image_width"))
            height_value = input_context.get("height", input_context.get("image_height"))
            value_range = input_context.get("value_range")
            bundle_n = max(1, int(input_context.get("N", input_context.get("bundle_n", 1))))
            family = edge.get("family")
            physical = rec.get("physical_values")
            if physical and width_value is not None and height_value is not None:
                side=max(1,min(int(width_value),int(height_value)))
                allowed=[v for v in physical if v <= side]
                rec["allowed_physical_values"]=allowed
                reasons.append("docstring physical values fitted to image side %d" % side)
                if not allowed:
                    hi=lo
                elif len(allowed)<len(physical):
                    hi=len(allowed)/len(physical)
            if family == "thresholding" and value_range and len(value_range) == 2:
                reasons.append("threshold constrained to input value range %s" % list(value_range))
            if family == "fringe_phase" and bundle_n == 1:
                hi = 0.0; reasons.append("N=1 cannot vary a phase-shift bundle parameter")
            rec.update({"search": hi > lo, "min": lo, "max": hi,
                        "reason": "; ".join(reasons), "rule_source": "family context rules 2026-10-28"})
            if physical:
                allowed=rec.get("allowed_physical_values",physical)
                rec["enum"]=[(i+.5)/len(physical) for i in range(len(allowed))]
                rec.pop("discrete",None)
            elif rec.get("discrete"):
                rec["enum"]=sorted(set([lo]+[x for x in rec.pop("discrete") if lo<=x<=hi]+[hi]))
        params[name] = rec
    return {"op": op, "input_context": input_context, "parameters": params,
            "source_graph": PKG_GRAPH}


def system_params() -> dict:
    """Return the human-controlled system settings hidden from AI tool schemas."""
    return _load_json("SYSTEM_PARAMS.json")


def pipeline_shape(input_form: str, output_form: str) -> dict:
    """Describe execution topology implied by input/output forms."""
    rows = _load_json(PKG_SHAPES).get("shapes") or []
    exact = [r for r in rows if r["input_form"] == input_form and r["output_form"] == output_form]
    if not exact:
        return {"input_form": input_form, "output_form": output_form, "found": False,
                "known_input_forms": sorted({r["input_form"] for r in rows}),
                "known_output_forms": sorted({r["output_form"] for r in rows})}
    out = dict(exact[0]); out["found"] = True
    return out


def pattern_skeleton(name: str, start_sort: str, goal_sort: str) -> dict:
    """Fill a typed pattern slot with candidates from the one op graph."""
    try:
        start = check_vocab(start_sort, "start_sort")
    except ValueError:
        start = start_sort
    try:
        goal = check_vocab(goal_sort, "goal_sort")
    except ValueError:
        goal = goal_sort
    return {"name":name,"found":False,"grounded":False,"start_sort":start,
            "goal_sort":goal,"candidates":[],
            "reason":"no mechanically verified pattern example in OP_GRAPH"}


def sort_guide(sort: str | None = None) -> dict:
    """Return node/container guidance and graph-derived producer/consumer counts."""
    rows = _graph().get("nodes") or []
    if sort is None:
        shown=rows[:20]
        return {"sorts": shown, "total":len(rows), "truncated":len(rows)>len(shown),
                "documented_choose_when": sum(r["choose_when"] != "undocumented" for r in rows),
                "undocumented_choose_when": sum(r["choose_when"] == "undocumented" for r in rows)}
    try:
        sort = check_vocab(sort, "sort")
    except ValueError as exc:
        return {"found": False, "sort": sort, "known": sorted(known_sorts()),
                "reason": "unknown sort", "hint": str(exc)}
    row = next((r for r in rows if r["sort"] == sort), None)
    return {"found": row is not None, "sort": row, "known": [] if row else [r["sort"] for r in rows]}


def _load_data(name: str) -> dict:
    """Load a generated AI-facing table from package data, fail-closed."""
    key = "data:" + name
    if key in _CACHE:
        return _CACHE[key]
    from importlib.resources import files
    p = files("fullseye") / "data" / name
    if not p.is_file():
        raise FileNotFoundError("fullseye/data/%s is missing; run tools/gen_mcp_data.py" % name)
    obj = json.loads(p.read_text(encoding="utf-8"))
    if not obj.get("ops"):
        raise ValueError("%s contains no operators" % name)
    _CACHE[key] = obj
    return obj


def _probe_map() -> dict:
    return {r["name"]: r for r in _load_data(PKG_PROBE)["ops"]}


def _with_probe(row: dict, probes: dict) -> dict:
    out = dict(row)
    out["probe"] = probes.get(row["name"], {"status": "not_in_registry", "reason": "not executable by fullseye.apply"})
    return out


#: MCP で実行できない理由(OP_GRAPH の ``mcp_probe`` / ``not_executable_in_mcp``)→ 人が読む 1 文。
#: 符号は tools/mcp_isolated_probe.py と tools/gen_op_facets.py が付ける。知らない符号は符号のまま返す。
MCP_UNAVAILABLE_REASONS = {
    "io_side_effect": "takes a file, URL or callable argument; MCP ops never touch files",
    "io_parameter": "takes a file, URL or callable argument; MCP ops never touch files",
    "sample_run_failed": "the automatic MCP check could not run it on a sample input "
                         "(its inputs need a person or a specific producing op to build)",
    "no_sample_input": "the automatic MCP check has no sample for one of its input types",
    "nonfinite_output": "returned NaN or infinity on the sample input, so it did not pass the bounded check",
    "output_type_differs_from_declared": "its return value did not match its declared output type",
    "time_limit": "exceeded the 5 s check limit even on the sample input",
    "memory_limit": "exceeded the 1 GiB check limit even on the sample input",
    "unsupported_value": "returns objects that cannot cross the MCP boundary (only numeric arrays and JSON trees do)",
    "input_count_differs_from_graph": "its ledger and the type graph disagree on the number of inputs",
    "example_chain_too_long": "a runnable example needs more than 12 stages including the stages that build its inputs",
    "mcp_pipeline_failed": "its example did not pass through the MCP pipeline tool (handle shape or response limits)",
    "not_in_ledger": "it is not in an op ledger, so MCP has no verified way to call it",
    "not_verified": "it has not passed the MCP execution check",
}


#: MCP find_ops では、MCP で走らない op を走る op に対してこの数だけ後ろへ動かす。消さず、
#: ``executable: false`` と印を付けて見せる。走る op が追い越せる走らない op は最大この数で、既定の
#: op 5 行なら元の上位 3 の走らない op は必ず残る。実測では 1 / 2 / 3 の全てが日本語評価の例を戻し、
#: 新しい走らない op が 2 個、走る op の上に増える余裕として 2 を選んだ。
MCP_NONEXECUTABLE_DEMOTION_SLOTS: int = 2


def prefer_mcp_executable(rows: list[dict], runnable, limit: int,
                          slots: int = MCP_NONEXECUTABLE_DEMOTION_SLOTS) -> list[dict]:
    """MCP で走る行を、走らない行の有界な降格だけで優先する。

    各組の中の相対順は保つ。``slots=0`` は元の順を保ち、切り詰めと ``executable`` の印だけを行う。
    Prefer MCP-executable rows only through bounded demotion; preserve relative order within each class.
    入力の行は変更せず、``limit`` は正の int、``slots`` は 0 以上の int だけを受ける。"""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        raise ValueError("limit must be an int greater than 0")
    if isinstance(slots, bool) or not isinstance(slots, int) or slots < 0:
        raise ValueError("slots must be an int greater than or equal to 0")
    ranked = []
    for i, row in enumerate(rows):
        executable = row["name"] in runnable
        ranked.append(((i + (0 if executable else slots), 0 if executable else 1, i), row, executable))
    return [dict(row, executable=executable) for _key, row, executable in sorted(ranked)[:limit]]


def mcp_search_pool(limit: int, slots: int = MCP_NONEXECUTABLE_DEMOTION_SLOTS) -> int:
    """有界な降格後の先頭 ``limit`` 行を決めるのに十分な検索数 ``limit + slots`` を返す。

    元の添字が ``limit + slots`` 以上の op は先頭 ``limit`` に入れない。その op の添字から
    ``slots`` を引いた所までの全 op のキーが、それ以下だからである。
    Return the sufficient search pool: no later row can reach the first ``limit`` positions."""
    return limit + slots


def mcp_unavailable(op: str, *, in_sort: str | None = None,
                    out_sort: str | None = None,
                    available_tools: set[str] | None = None) -> dict | None:
    """MCP で実行できない op の理由と代わりの手(実行できるなら ``None``)。

    返り値 ``{"op", "reason", "why", "instead": [1 行の手], "executable_alternatives": [同じ分類で走る op]}``。
    誤り文(fullseye_validate_pipeline / fullseye_pipeline / fullseye_apply)と find_ops の骨格が同じ物を使う。"""
    try:
        edges = _graph()["edges"]
    except (FileNotFoundError, ValueError):
        return None
    edge = next((e for e in edges if e["op"] == op), None)
    if edge is None or edge.get("verified_executable"):
        return None
    reason = edge.get("mcp_probe") or edge.get("not_executable_in_mcp") or edge.get("executable_reason") or "not_verified"
    category = edge.get("category")
    words = set(op.split("_"))
    # 同じ分類で走る op を、名前の語(lens / file / illumination …)を多く共有する順に
    # 名前の語を 1 つも共有しない op は並べない(optics の 300 個から abc 順の 5 個を出すと、手がかりにならない)
    alternatives = [name for shared, name in sorted(
        (-len(words & set(e["op"].split("_"))), e["op"]) for e in edges
        if category and e.get("category") == category and e.get("verified_executable") and e["op"] != op)
        if shared < 0][:5]
    try:
        card = next((c for c in _load_data(PKG_CARDS)["ops"] if c["name"] == op), None)
    except (FileNotFoundError, ValueError):
        card = None
    if available_tools is None or "fullseye_op_help" in available_tools:
        instead = ["read it: fullseye_op_help(name=%r)" % op]
    elif "fullseye_op_cards" in available_tools:
        instead = ["read it: fullseye_op_cards(names=[%r])" % op]
    else:
        instead = []
    if (card or {}).get("call"):
        instead.append("run it outside MCP from Python: %s" % card["call"])
    if alternatives:
        instead.append("ops in the same category (%s) that MCP can run: %s" % (category, ", ".join(alternatives)))
    return {"op": op, "reason": reason, "why": MCP_UNAVAILABLE_REASONS.get(reason, reason), "instead": instead,
            "executable_alternatives": alternatives}


def mcp_unavailable_text(op: str, *, available_tools: set[str] | None = None) -> str:
    """:func:`mcp_unavailable` を 1 行の文にする(実行できる op なら空文字)。"""
    info = mcp_unavailable(op, available_tools=available_tools)
    if info is None:
        return ""
    text = "%s is not executable in MCP (%s: %s). Instead: %s" % (
        op, info["reason"], info["why"], "; ".join(info["instead"]))
    if available_tools is not None and "fullseye_op_help" not in available_tools:
        text += ". fullseye_op_help is available with FULLSEYE_MCP_PROFILE=full"
    return text


def _input_independent_names() -> frozenset:
    """出力が入力の中身に依存しない op(tools/gen_mcp_input_independent.py → MCP_INPUT_INDEPENDENT.json)。"""
    try:
        return frozenset((_load_data("MCP_INPUT_INDEPENDENT.json").get("ops") or {}))
    except (FileNotFoundError, ValueError):
        return frozenset()


def _graph_edge_for_variant(name: str, in_sort: str | None = None,
                            out_sort: str | None = None) -> dict | None:
    """Return only the graph edge matching a row's typed variant."""
    try:
        edges = [e for e in _graph()["edges"] if e["op"] == name]
    except (FileNotFoundError, ValueError):
        return None
    in_sort, out_sort = normalize_sort(in_sort), normalize_sort(out_sort)
    matches = []
    for edge in edges:
        inputs = [normalize_sort(value) for value in edge.get("inputs", ())]
        output = normalize_sort(edge.get("output"))
        if in_sort is not None and in_sort not in inputs:
            continue
        if out_sort is not None and output != out_sort:
            continue
        matches.append(edge)
    return matches[0] if len(matches) == 1 else None


def _card_for_variant(name: str, in_sort: str | None = None,
                      out_sort: str | None = None) -> dict | None:
    rows = [row for row in _load_data(PKG_CARDS)["ops"] if row.get("name") == name]
    in_sort, out_sort = normalize_sort(in_sort), normalize_sort(out_sort)
    matches = [row for row in rows
               if (in_sort is None or normalize_sort(row.get("in_sort")) == in_sort)
               and (out_sort is None or normalize_sort(row.get("out_sort")) == out_sort)]
    return matches[0] if len(matches) == 1 else None


def _python_next_call_skeleton(row: dict) -> str:
    """Return a callable Python expression, without MCP-only loaders or tools."""
    op = row["name"]
    edge = _graph_edge_for_variant(op, normalize_sort(row.get("in_sort")), row.get("out_sort"))
    if edge is not None and (edge.get("executor") or {}).get("kind") == "registry":
        if op in TEMPLATE_REQUIRED_OPS:
            return "fullseye.apply(img, %r, template=template)" % op
        return "fullseye.apply(img, %r)" % op
    card = _card_for_variant(op, row.get("in_sort"), row.get("out_sort"))
    call = (card or {}).get("call")
    if call and call.startswith("fullseye."):
        return call.replace("<image>", "img")
    return "fullseye.ledger.%s(...)" % op


def _next_call_skeleton(row: dict, surface: str = "mcp") -> str:
    """One-line loader + executable pipeline skeleton for a search candidate."""
    if surface == "python":
        return _python_next_call_skeleton(row)
    if surface == "cli":
        return "fullseye has %s" % row["name"]
    sort = normalize_sort(row.get("in_sort"))
    op = row["name"]
    if op in TEMPLATE_REQUIRED_OPS:
        return ("fullseye_load_image(path=<scene>) + fullseye_load_template(path=<template>) -> "
                "fullseye_pipeline(handle=<scene_handle>, template_handle=<template_handle>, "
                "stages=[{\"op\":%r}])" % op)
    if sort in ("seq<image>", "polsweep", "images"):
        loader = "fullseye_load_stack(paths=[...], sort=%r)" % sort
    elif sort in ("image", "color"):
        loader = "fullseye_load_image(path=...)"
    else:
        loader = "obtain handle of sort %s" % (sort or "required input")
    try:
        edge = next((e for e in _graph()["edges"] if e["op"] == op), None)
    except (FileNotFoundError, ValueError):
        edge = None
    # ★2026-11-03(完成度監査 A-2): MCP で実行できない op(``verified_executable`` でない = 台帳 op の大半)にも
    #   ``fullseye_pipeline(...)`` の骨格を付けていた。従うと ``fullseye_validate_pipeline`` が
    #   ``not_executable_in_mcp`` で拒む。MCP の外での呼び方(カードの ``call``)を返す。
    if edge is not None and (edge.get("executor") or {}).get("isolation") == "worker":
        # ★2026-11-13: 台帳 op(光学・照明・合成の入口)は pipeline から隔離した子プロセスで走る。実測で通った
        #   見本の段(入力を作る段も含む)をそのまま骨格にする。
        stages = (edge.get("example") or {}).get("stages") or [{"op": op}]
        needs = sorted({ref for st in stages for ref in st.get("inputs", []) if ref.startswith("have:")})
        body = json.dumps(stages, ensure_ascii=False, separators=(",", ":"))
        if needs:
            return ("obtain handle(s) for %s -> fullseye_pipeline(bindings={%s}, stages=%s)"
                    % (", ".join(needs), ", ".join('"%s":<handle>' % n for n in needs), body))
        return "fullseye_pipeline(stages=%s)" % body
    if edge is not None and not edge.get("verified_executable"):
        reason = edge.get("not_executable_in_mcp") or edge.get("executable_reason") or "not_verified"
        try:
            card = next((c for c in _load_data(PKG_CARDS)["ops"] if c["name"] == op), None)
        except (FileNotFoundError, ValueError):
            card = None
        call = (card or {}).get("call") or "see fullseye_op_cards"
        why = MCP_UNAVAILABLE_REASONS.get(edge.get("mcp_probe") or reason)
        return "not executable in MCP (%s%s); call from Python: %s" % (
            edge.get("mcp_probe") or reason, (": " + why) if why else "", call)
    inputs = list((edge or {}).get("inputs") or ([sort] if sort else []))
    if len(inputs) <= 1:
        stage = '{"op":%r}' % op
        return "%s -> fullseye_pipeline(handle=<handle>, stages=[%s])" % (loader, stage)
    refs = ["have:%s" % normalize_sort(s) for s in inputs]
    stage = '{"op":%r,"inputs":%r}' % (op, refs)
    return "%s -> fullseye_pipeline(bindings={<typed handles>}, stages=[%s])" % (loader, stage)

#: 同じ言語の中の言い換え(手で書いた表、2026-10-07)。要約の 6 言語は**言語をまたぐ**対応は持っているが、
#: 同じ言語の別の言い方(「檢測」と「偵測」、「校正」と「キャリブレーション」)は持たない。問い合わせにどれかが
#: あれば残りを弱い重み(:data:`_W_SYNONYM`)で足す。表に無い言い換えは拾わない(``hint`` で案内する)。
SYNONYMS: tuple = (
    ("ノイズ除去", "雑音除去", "デノイズ", "ノイズ低減"), ("平滑化", "ぼかし", "スムージング"),
    ("二値化", "しきい値", "閾値"), ("校正", "較正", "キャリブレーション"), ("エッジ", "縁"),
    ("検出", "抽出"), ("点群", "ポイントクラウド"), ("位置合わせ", "レジストレーション", "整列"),
    ("去噪", "降噪", "除噪"), ("边缘", "边沿"), ("二值化", "阈值"), ("标定", "校准"), ("检测", "提取"),
    ("檢測", "偵測"), ("雜訊", "噪聲", "噪訊"), ("邊緣", "邊沿"), ("校正", "標定", "校準"), ("閾值", "臨界值"),
    ("잡음", "노이즈"), ("에지", "엣지"), ("검출", "탐지", "추출"), ("보정", "교정", "캘리브레이션"),
    ("이진화", "임계값"), ("평활화", "스무딩", "블러"),
    ("kante", "kanten"), ("rauschen", "entrauschen", "rauschunterdruckung"), ("glattung", "glatten", "weichzeichnen"),
    ("kalibrierung", "kalibrieren"), ("schwellwert", "schwelle", "binarisierung"),
    ("denoise", "noise", "despeckle"), ("blur", "smooth", "smoothing"), ("threshold", "binarize", "binarization"),
    ("calibration", "calibrate"), ("edge", "edges"), ("detect", "detection"),
    ("registration", "align", "alignment"),
)
_W_SYNONYM = 0.6

# Failed shop-floor phrasings -> deterministic English retries.  Type names are
# added separately below, so this table describes intent rather than topology.
_BUSINESS_RETRIES = (
    (("部品", "製品", "ワーク"), ("object", "component", "connected components")),
    (("個数", "何個", "総数", "数えて", "員数"), ("count objects", "component count")),
    (("領域化", "自動二値化"), ("automatic threshold", "segmentation")),
    (("角点", "コーナー"), ("good corner features", "corner detection")),
    (("偏光度", "線偏光度"), ("degree of linear polarization", "polarization dolp map")),
    (("縞画像", "位相シフト"), ("phase shift fringe", "wrapped phase")),
    (("登録見本", "見本"), ("template matching", "normalized correlation")),
)

_SORT_RETRY_TERMS = {
    "image": "image grayscale", "color": "color image", "region": "binary region mask",
    "seq<image>": "image sequence frames", "polsweep": "polarization sweep frames",
    "feature": "feature points", "match": "match position", "depth": "depth height map",
}

#: ヒンディー語の機能語(後置詞・助動詞・代名詞)。どの要約にも出るので、残すと「का」1 語で 1,000 op が当たる
#: (2026-10-07 実測: 「किनारे का पता लगाना」が 1,226 件・上位は無関係)。索引と問い合わせの両方から外す。
_HI_STOP = frozenset("""के का की को में से पर है हैं था थे थी और या एक यह वह ये वे जो तो भी ही
    कर करता करती करते करें करना किया होता होती होते होना हो गया गई गए वाला वाली वाले लिए साथ तक द्वारा
    इस उस इन उन कि नहीं न अपने अपना अपनी लगाना पता""".split())

#: 日本語の現場の言い方 → 英語の術語(★2026-11-13、報告 12)。optics・照明・計測の op の要約は英語だけの物が多く、
#: 「照明」「液面」「サーモグラフィ」で引いても当たらなかった(英語に直すと当たる)。問い合わせにある語の組は、
#: 英語の語を**問い合わせの語として**足す(言い換えの弱い重みではない)。片仮名の語は、その 2 文字の切れ端を
#: 検索語から外す(「サーモグラフィ」の「グラ」「ラフ」が「ホモグラフィ」に当たっていた)。
JA_TERMS: tuple = (
    ("照明", "ライティング", "光源", "illumination", "lighting", "light"),
    ("同軸照明", "coaxial"), ("暗視野", "darkfield", "dark field"), ("明視野", "bright field"),
    ("ドーム照明", "dome"), ("リング照明", "ring light"), ("光沢", "鏡面", "glossy", "specular"),
    ("傷", "キズ", "scratch"), ("欠陥", "defect"), ("かすれ", "faint", "missing ink"), ("印字", "印刷", "print"),
    ("液面", "fill level", "liquid level"), ("瓶", "ボトル", "bottle"), ("透明", "transparent"),
    ("ステレオ", "stereo", "binocular"), ("視差", "disparity"), ("2台のカメラ", "二台のカメラ", "stereo", "binocular"),
    ("レンズ", "lens"), ("焦点距離", "focal length"), ("被写界深度", "depth of field"), ("倍率", "magnification"),
    ("視野", "field of view"), ("センサ", "センサー", "sensor"), ("画素分解能", "pixel size", "mm per px"),
    ("サーモグラフィ", "サーモグラフィー", "熱画像", "thermography", "thermal", "lockin"),
    ("赤外線", "infrared"), ("熱拡散", "thermal diffusion"), ("穴", "hole"), ("直径", "diameter"),
    ("精度", "accuracy", "uncertainty"), ("ムラ", "むら", "shading", "uneven background"),
    # ★2026-11-15(独立レビュー): 「ピクセルをミリメートルに変換したい」で pixel_to_world / mm_per_px_from_reference が
    #   上位 5 件に出ず、「各ピクセル」を含む sk_sauvola などが来た。片仮名の語に英語の語の橋を足す
    #   (評価: tools/mcp_find_ops_eval.py。この問いは合わせるのに使ったので tuned と書いてある)。
    ("ピクセル", "pixel", "px"), ("ミリメートル", "mm", "millimetre"),
)
_KATAKANA_WORD = __import__("re").compile("[\u30a0-\u30ff]+")
#: 依頼の言い回し(何を探すかでなく、探したいという言い方)。検索語にすると「見つける」を含む要約が上位に来た。
_JA_REQUEST = __import__("re").compile(
    r"(?:を|が|に)?(?:見つけ|探し|調べ|知り|決め|選び|使い|やり|し)(?:たい|てほしい|て|る)|"
    r"(?:測り|はかり)たい|測るのに|どの|どれ|どう|要るか|必要か|でしょうか|ですか|ますか|できるか|ために|には|のに|"
    r"(?:の)?当て方|やり方|方法")


def _ja_query(query: str) -> tuple[str, list[str], set[str]]:
    """日本語の問い合わせから、依頼の言い回しを外した本文・橋渡しの英語の語・外す片仮名の切れ端を作る。"""
    if not _KANA.search(_norm(query)):
        return query, [], set()
    body = _JA_REQUEST.sub(" ", _norm(query))
    body = body.replace("測りたい", "測定")
    bridged: list[str] = []
    drop: set[str] = set()
    fq = _fold(body)
    for group in JA_TERMS:
        hits = [w for w in group if not w.isascii() and _fold(w) in fq]
        if not hits:
            continue
        for w in group:
            if w.isascii():
                bridged.extend(tokenize(w))
        for w in hits:
            if _KATAKANA_WORD.fullmatch(w) and len(w) >= 4:
                drop |= set(tokenize(w))         # 片仮名の語の 2 文字の切れ端は使わない(英語の語で引く)
    return body, list(dict.fromkeys(bridged)), drop


#: ヒンディー語の日常語 → 英語の術語(訳の方針で術語は英語のまま書いたので、日常語で引いても当たるように)。
#: 言語をまたぐ組はこの表だけ(他の言語は要約自体が訳語で書かれている)。
HI_TERMS: tuple = (
    ("किनारा", "किनारे", "किनारों", "edge"), ("शोर", "noise"), ("पहचान", "पहचानना", "detect"),
    ("धुंधला", "blur"), ("चिकना", "smooth"), ("रंग", "color", "colour"), ("सीमा", "threshold"),
    ("कोना", "कोने", "corner"), ("गहराई", "depth"), ("मापना", "माप", "measure"), ("आकार", "shape"),
    ("बिंदु", "point"), ("रेखा", "line"), ("वृत्त", "circle"), ("प्रकाश", "light"), ("कैमरा", "camera"),
)


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKC", text or "").lower()


def tokenize(text: str) -> list[str]:
    """検索語に切る: ラテン文字は語(長い語は先頭 6 文字)、漢字・仮名・ハングルは 2 文字ずつ。"""
    t = _norm(text).replace("_", " ")
    out: list[str] = []
    for w in _LATIN.findall(t):
        out.append(w[:_STEM] if len(w) > _STEM else w)
    out.extend(w for w in _DEVANAGARI.findall(t) if w not in ("।", "॥") and w not in _HI_STOP)
    for rx in (_CJK, _HANGUL):
        for run in rx.findall(t):
            if len(run) == 1:
                out.append(run)
            else:
                out.extend(run[i:i + 2] for i in range(len(run) - 1))
    return out


def detect_lang(query: str) -> str:
    """問い合わせの文字種から表示言語を推す: ハングル → ko、仮名 → ja、漢字だけ → zh、
    ドイツ語の印(ウムラウト・ß・複数語・語彙点)→ de、それ以外 → en。
    German's common ``die`` alone is not decisive; tw は推せないので ``lang="tw"`` で。
    """
    q = _norm(query)
    if _DEVANAGARI.search(q):
        return "hi"
    if _HANGUL.search(q):
        return "ko"
    if _KANA.search(q):
        return "ja"
    if _CJK.search(q):
        return "zh"
    # Umlauts and ß are unambiguous; ordinary German words need corroboration.
    # ウムラウトと ß は決め手、通常語は別の語または語彙点で裏付ける。
    words = re.findall(r"\b[a-zäöüß]+\b", q)
    german_words = [word for word in words if word in _GERMAN_WORDS]
    # Words shared with English ("filter", "was", "will", "die" ...) do not
    # count toward the two-word rule: "what filter will remove noise" is English.
    # 英語と共通の語は 2 語の規則に数えない(英語の文をドイツ語と誤判定しない)。
    distinct_german = [word for word in german_words if word not in _GERMAN_AMBIGUOUS]
    if re.search(r"[äöüß]", q) or len(distinct_german) >= 2:
        return "de"
    german_score = sum(word not in _GERMAN_AMBIGUOUS for word in german_words)
    english_score = sum(word in _ENGLISH_WORDS for word in words)
    if german_score > english_score and german_score > 0:
        return "de"
    return "en"


def _fold(text: str) -> str:
    """言い換え表の照合用: NFKC・小文字・ウムラウトを落とす(Glättung → glattung)。"""
    t = unicodedata.normalize("NFKD", _norm(text))
    return "".join(c for c in t if not unicodedata.combining(c)).replace("ß", "ss")


def _synonym_tokens(query: str, have: set) -> list[str]:
    """問い合わせに含まれる言い換え表の語について、同じ組の他の語の検索語(既にあるものは除く)。"""
    fq = _fold(query)
    out: list[str] = []
    for group in SYNONYMS + HI_TERMS:
        if any(_fold(w) in fq for w in group):
            for w in group:
                for tok in tokenize(w):
                    if tok not in have and tok not in out:
                        out.append(tok)
    return out


def _pick_lang(query: str, qtok: list, top_rows: list) -> str:
    """表示言語: ハングル → ko、仮名 → ja は文字で決まる。それ以外(漢字だけ・ラテン文字)は
    文字種では ja / zh / tw、en / de を分けられないので、**上位の op の要約のうち問い合わせの語を
    いちばん多く含む言語**を採る(同点は :func:`detect_lang` の推定を優先)。"""
    guess = detect_lang(query)
    if guess in ("ko", "ja", "hi") or not top_rows:
        return guess
    # Latin text is English unless the query itself carries a German marker.
    # German summaries must not outvote an ordinary English query by BM25 noise.
    cands = ("ja", "zh", "tw") if guess == "zh" else (("de",) if guess == "de" else ("en",))
    qs = set(qtok)
    best, best_n = guess, -1
    for lang in sorted(cands, key=lambda x: x != guess):
        n = sum(len(qs & set(tokenize((r.get("s") or {}).get(lang, "")))) for r in top_rows)
        # 推定と違う言語へ乗り換えるのは**はっきり多い**ときだけ(語幹が同じ "skeleton" / "Skelett" で揺れない)
        if best_n < 0 or n > best_n * 1.5 + 1:
            best, best_n = lang, n
    return best


def load_index(path: str | None = None) -> dict:
    """同梱の索引を読んで BM25 の表を組む(1 プロセスで 1 回)。

    無ければ ``FileNotFoundError`` —— 空の索引で「該当なし」を返すと、検索層が自分の
    範囲について嘘をつく(``docs/AI_RAG_GUIDE.md`` の教訓)。"""
    key = path or "<package>"
    if key in _CACHE:
        return _CACHE[key]
    if path is None:
        from importlib.resources import files
        p = files("fullseye") / "data" / PKG_SEARCH
        if not p.is_file():
            raise FileNotFoundError(
                "fullseye/data/%s が無い。checkout なら `py -3.11 tools/gen_mcp_data.py` で作る" % PKG_SEARCH)
        raw = json.loads(p.read_text(encoding="utf-8"))
    else:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    rows = raw.get("ops") or []
    if not rows:
        raise ValueError("%s に op が 0 件(生成が壊れている)" % PKG_SEARCH)
    docs: list[Counter] = []
    df: Counter = Counter()
    for r in rows:
        tf: Counter = Counter()
        for tok in tokenize(r["n"]):
            tf[tok] += _W_NAME
        for tok in tokenize(r.get("h") or ""):
            tf[tok] += _W_HALCON
        for tok in tokenize(" ".join(x for x in (r.get("d"), r.get("c"), r.get("i"), r.get("o")) if x)):
            tf[tok] += _W_META
        for txt in (r.get("s") or {}).values():
            for tok in tokenize(txt):
                tf[tok] += _W_SUMMARY
        for txt in list(r.get("t") or ()) + list(r.get("te") or ()):
            for tok in tokenize(txt):
                tf[tok] += _W_CONTEXT
        for speed in r.get("speed_conditions") or ():
            summary = speed.get("summary") or ""
            texts = summary.values() if isinstance(summary, dict) else (summary,)
            for txt in texts:
                for tok in tokenize(str(txt)):
                    tf[tok] += _W_CONTEXT
        docs.append(tf)
        df.update(tf.keys())
    lens = [sum(tf.values()) for tf in docs]
    avg = sum(lens) / len(lens)
    n = len(rows)
    idf = {t: math.log(1.0 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
    names, aliases = _name_tables(rows)
    built = {"rows": rows, "docs": docs, "lens": lens, "avg": avg, "idf": idf, "names": names,
             "aliases": aliases,
             "n_ops": n, "languages": raw.get("languages") or list(LANGS)}
    _CACHE[key] = built
    return built


def _name_tables(rows: list) -> tuple[dict, dict]:
    """完全一致で先頭に上げる表を 2 枚: op 名そのもの → 行、HALCON 別名 → 行。

    ★2026-10-11: 1 枚の表に op 名と別名を「先に出た行が勝つ」で混ぜていたので、
    ``gauss_filter`` を問うと、その名前を**別名として**名乗る前の行 ``cv_gaussian`` が先頭に
    来た(op ``gauss_filter`` 自身は 4 位)。38 op が自分の名前で引けなかった。
    名前は op 名の表を先に引き、別名は ``api.find_op`` の規則(完全一致 → ``name == halcon``
    → ``_ALIAS_CANONICAL``)が選ぶ op —— ``fullseye.apply(x, 別名)`` が実際に走らせる op —— に
    だけ与える。registry に無い別名(他の層)は従来どおり先に出た行。
    """
    names: dict = {}
    for i, r in enumerate(rows):
        names.setdefault(_norm(r["n"]), i)
    try:
        import api as _api
        find_op = _api.find_op
    except Exception:  # noqa: BLE001 - the index must stay usable without the facade
        find_op = None
    aliases: dict = {}
    for i, r in enumerate(rows):
        h = r.get("h")
        if not h:
            continue
        key = _norm(h)
        if key in aliases:
            continue
        canon = None
        if find_op is not None:
            try:
                op = find_op(h)
            except Exception:  # noqa: BLE001
                op = None
            if op is not None:
                canon = names.get(_norm(op.name))
        if canon is None:
            canon = i
        aliases[key] = canon
    return names, aliases


def _cli_search_hint(query: str, ops: list[dict], *, in_sort: str | None,
                     out_sort: str | None, dim: str | None,
                     alternatives: list[dict] | None = None) -> str:
    if ops:
        return "next: fullseye has %s" % ops[0]["name"]
    if alternatives and in_sort:
        target = next((row.get("in_sort") for row in alternatives if row.get("in_sort") not in (None, in_sort)), None)
        if target:
            return "next: fullseye-rag search %s --in-sort %s" % (
                json.dumps(query, ensure_ascii=False), target)
    if not alternatives:
        return "broaden the query or remove the filter; no indexed operator matched the query"
    parts = ["fullseye-rag search", json.dumps(query, ensure_ascii=False)]
    if in_sort:
        parts += ["--in-sort", in_sort]
    if out_sort:
        parts += ["--out-sort", out_sort]
    if dim:
        parts += ["--dim", dim]
    return "next: " + " ".join(parts)


def search_ops(query: str, k: int | None = None, *, lang: str | None = None, in_sort: str | None = None,
               out_sort: str | None = None, dim: str | None = None, index_path: str | None = None,
               _rescue: bool = True, _surface: str = "python") -> dict:
    """``query``(:data:`LANGS` のどの言語でも)に合う op を順位つきで返す。

    返り: ``{"query", "lang", "total", "ops": [{"name", "dim", "category", "in_sort", "out_sort",
    "halcon", "note", "summary", "score"}], "hint"}``。``summary`` は ``lang``(既定は問い合わせから
    推した言語)の要約、無ければ en → ja。``total`` は語が 1 つでも当たった op の数。

    >>> r = search_ops("remove noise", k=3)
    >>> [o["name"] for o in r["ops"]]                       # doctest: +SKIP
    """
    if k is None:
        from fssystem import get_system
        k = int(get_system("find_ops_k"))
    if not isinstance(query, str) or not query.strip():
        raise ValueError("search_ops: query must be a non-empty string")
    if lang is not None and lang not in LANGS:
        raise ValueError("search_ops: lang must be one of %s, got %r" % (LANGS, lang))
    if not (isinstance(k, int) and k > 0):
        raise ValueError("search_ops: k must be a positive int, got %r" % (k,))
    try:
        in_sort, out_sort = check_vocab(in_sort, "in_sort"), check_vocab(out_sort, "out_sort")
        dim = check_vocab(dim, "dim")
    except ValueError as exc:
        hint = str(exc)
        result = {"ok": False, "reason": "no matching operator", "query": query,
                  "lang": lang or detect_lang(query), "total": 0,
                  "n_ops_indexed": load_index(index_path)["n_ops"], "ops": [], "hint": hint,
                  "next_tool": "fullseye_find_ops"}
        return result
    ix = load_index(index_path)
    body, bridged, drop = _ja_query(query)
    q = [t for t in dict.fromkeys(tokenize(body) + bridged) if t not in drop]
    if not q:                                            # 言い回しだけの問い合わせ: 元の語で引く
        q = list(dict.fromkeys(tokenize(query)))
    extra = _synonym_tokens(query, set(q))
    rows, docs, lens, avg, idf = ix["rows"], ix["docs"], ix["lens"], ix["avg"], ix["idf"]
    scores: dict[int, float] = {}
    matched: Counter = Counter()
    for tok in q:
        w = idf.get(tok)
        if w is None:
            continue
        for i, tf in enumerate(docs):
            f = tf.get(tok)
            if f:
                scores[i] = scores.get(i, 0.0) + w * f * (_K1 + 1) / (f + _K1 * (1 - _B + _B * lens[i] / avg))
                matched[i] += 1
    for tok in extra:
        w = idf.get(tok)
        if w is None:
            continue
        for i, tf in enumerate(docs):
            f = tf.get(tok)
            if f:
                scores[i] = scores.get(i, 0.0) + _W_SYNONYM * w * f * (_K1 + 1) / (
                    f + _K1 * (1 - _B + _B * lens[i] / avg))
    # 語を多く含む op を上に(一般語 1 つだけで当たった op が、語を全部含む op を追い越さない)。
    # 言い換えだけで当たった op も 0 にはしない(問い合わせの語が索引に無い言い方でも引けるように)
    for i in scores:
        scores[i] *= max(matched[i], 0.5) / max(len(q), 1)
    key = _norm(query.strip()).replace(" ", "_")
    exact = ix["names"].get(key)                                       # op 名そのものが先
    if exact is None:
        exact = ix.get("aliases", {}).get(key)                         # 次に、apply が走らせる別名先
    if exact is not None:
        scores[exact] = scores.get(exact, 0.0) + 1e6                   # 名前そのものなら先頭
    hits = []
    for i, s in scores.items():
        r = rows[i]
        if in_sort and normalize_sort(r.get("i")) != in_sort:
            continue
        if out_sort and normalize_sort(r.get("o")) != out_sort:
            continue
        if dim and r.get("d") != dim:
            continue
        hits.append((-s, r["n"], i))
    hits.sort()
    show = lang or _pick_lang(query, q, [rows[i] for _, _, i in hits[:10]])
    out = []
    identity, groups = _identity_tables()
    seen_identity = set()
    for neg, _, i in hits:
        r = rows[i]
        ident = identity.get(r["n"], "op:" + r["n"])
        if ident in seen_identity:
            continue
        seen_identity.add(ident)
        summ = r.get("s") or {}
        summary = summ.get(show) or summ.get("en") or summ.get("ja") or ""
        summary = summary.replace("\n", " ")
        if len(summary) > 160:
            summary = summary[:157] + "..."
        row = {"name": r["n"], "dim": r.get("d"), "category": r.get("c"),
               "in_sort": normalize_sort(r.get("i")), "out_sort": normalize_sort(r.get("o")), "halcon": r.get("h"),
               "note": r.get("p"), "summary": summary,
               "score": round(-neg, 3)}
        if r.get("speed_conditions"):
            row["speed_conditions"] = r["speed_conditions"]
        ctx = (r.get("t") if show == "ja" else (r.get("te") or r.get("t"))) or ()
        if ctx:                                                        # 人が書いた文脈(どの場面で使う op か)
            row["contexts"] = [str(ctx[0])[:160]]
        same = [name for name in groups.get(ident, ()) if name != r["n"]]
        if same:
            row["same_as"] = same
        out.append(row)
        if len(out) == k:
            break
    try:
        probes = _probe_map()
    except (FileNotFoundError, ValueError):
        probes = {}
    out = [dict(_with_probe(r, probes), next_call=_next_call_skeleton(r, surface=_surface)) for r in out]
    hint = None
    near = []
    alternatives = []
    conversion_paths = []
    retry_queries: list[str] = []
    retry_ops: list[dict] = []
    if not out:
        try:
            from api import near_op_names
            near = near_op_names(query)
        except Exception:  # noqa: BLE001 - search suggestions are best effort / 検索案内の失敗で本体を隠さない
            near = []
        known = [t for t in q if t in ix["idf"]]
        ui_lang = "ja" if show == "ja" else "en"
        hint = (("どの語も索引に無い。別の言い方・英語・op 名の一部を試す"
                 if ui_lang == "ja" else
                 "No query terms matched the index; try another wording, English, or part of an op name.")
                if not known else
                ("語は当たったが絞り込み(in_sort / out_sort / dim)で 0 件"
                 if ui_lang == "ja" else
                 "Terms matched, but the in_sort / out_sort / dim filters left no results."))
        if known and (in_sort or out_sort or dim):
            broad = search_ops(query, 3, lang=lang, index_path=index_path)
            alternatives = [{key: row.get(key) for key in ("name", "in_sort", "out_sort")}
                            for row in broad["ops"]]
            if in_sort:
                targets = list(dict.fromkeys(row["in_sort"] for row in alternatives
                                             if row.get("in_sort") not in (None, "any", in_sort)
                                             and "×" not in str(row.get("in_sort"))))
                for target in targets:
                    route = plan(in_sort, target, constraints={"k": 1, "max_depth": 4,
                                                                "max_expansions": 2000},
                                 _validate_vocab=False)
                    if route["ok"]:
                        stages = route["plans"][0]["dag"]["stages"]
                        conversion_paths.append({"from": in_sort, "to": target,
                                                 "ops": [stage["op"] for stage in stages]})
                    if len(conversion_paths) == 2:
                        break
        if _rescue:
            fq = _fold(query)
            for triggers, replacements in _BUSINESS_RETRIES:
                if any(_fold(term) in fq for term in triggers):
                    retry_queries.extend(replacements)
            typed = " ".join(x for x in (_SORT_RETRY_TERMS.get(in_sort or ""),
                                           _SORT_RETRY_TERMS.get(out_sort or "")) if x)
            if typed:
                retry_queries.append((query + " " + typed).strip())
            retry_queries = list(dict.fromkeys(q for q in retry_queries if _fold(q) != fq))[:6]
            seen = set()
            for retry in retry_queries:
                rr = search_ops(retry, k, lang=lang, in_sort=in_sort, out_sort=out_sort,
                                dim=dim, index_path=index_path, _rescue=False, _surface=_surface)
                for row in rr["ops"]:
                    if row["name"] in seen:
                        continue
                    seen.add(row["name"])
                    retry_ops.append(dict(row, retry_query=retry))
                    if len(retry_ops) == k:
                        break
                if len(retry_ops) == k:
                    break
    shown_ops = out or retry_ops
    if _surface == "mcp":
        hint_value = hint or "call fullseye_plan with the selected input/output sorts"
    elif _surface == "cli":
        hint_value = _cli_search_hint(query, shown_ops, in_sort=in_sort, out_sort=out_sort, dim=dim,
                                      alternatives=alternatives)
    elif shown_ops:
        hint_value = shown_ops[0].get("next_call", "use the selected Python call")
    else:
        hint_value = hint or "use another query or filter"
    result = {"ok": bool(out or retry_ops),
             "reason": ("operators found" if out else
                        "operators found by deterministic retry" if retry_ops else "no matching operator"),
             "query": query, "lang": show, "total": len(hits), "n_ops_indexed": ix["n_ops"],
            "ops": out, "hint": hint_value}
    # 1.2.5 compatibility: the key is present on every surface / 1.2.5 互換: 鍵はどの面にも残す。
    result["next_tool"] = "fullseye_plan" if (out or retry_ops) else "fullseye_find_ops"
    if alternatives:
        result["unfiltered_top"] = alternatives
    if conversion_paths:
        result["conversion_paths"] = conversion_paths
    if retry_queries:
        result["retry_queries"] = retry_queries
    if retry_ops:
        result["retry_ops"] = retry_ops
    if near:
        result["near"] = near
    return result


def plan_chain(query: str, start_sort: str, goal_sort: str, k: int = 5, max_depth: int = 4,
               *, lang: str | None = None, index_path: str | None = None) -> dict:
    """Backward-compatible view of :func:`plan` over executable hyperedges."""
    if not isinstance(start_sort, str) or not start_sort or not isinstance(goal_sort, str) or not goal_sort:
        raise ValueError("plan_chain: start_sort and goal_sort must be non-empty strings")
    if not isinstance(max_depth, int) or not 1 <= max_depth <= 16:
        raise ValueError("plan_chain: max_depth must be in 1..16")
    if not isinstance(k, int) or not 1 <= k <= 100:
        raise ValueError("plan_chain: k must be in 1..100")
    # Legacy retrieval surface historically covered the full knowledge ledger.
    # The new plan() API defaults to executable_only=True.
    try:
        r = plan(start_sort, goal_sort, constraints={"query": query, "k": k, "max_depth": max_depth,
                                                      "executable_only": False})
    except ValueError as exc:
        return {"query": query, "start_sort": start_sort, "goal_sort": goal_sort,
                "found": False, "break_at": [start_sort, goal_sort],
                "reason": "unknown sort", "hint": str(exc)}
    if not r["ok"]:
        return {"query": query, "start_sort": _sort(start_sort), "goal_sort": _sort(goal_sort),
                "found": False, "break_at": r.get("blocked_at", []), "reason": r["reason"]}
    edges = {e["op"]: e for e in _graph()["edges"]}
    ops = r["plans"][0]["ops"]
    alternatives=[]
    for p in r["plans"]:
        for n in p["ops"]:
            if n not in alternatives: alternatives.append(n)
    probes = _probe_map()
    stages = [{"stage": i, "in_sort": edges[n]["inputs"], "out_sort": edges[n]["output"],
               "candidates": ([_with_probe({"name": x, "score": 0.0}, probes) for x in alternatives[:k]] if i==1 else
                              [_with_probe({"name": n, "score": round(1.0 / max(r["plans"][0]["weight"], 1e-9), 3)}, probes)])}
              for i, n in enumerate(ops, 1)]
    return {"query": query, "start_sort": _sort(start_sort), "goal_sort": _sort(goal_sort), "found": True,
            "depth": len(ops), "stages": stages, "plans": r["plans"]}


def op_cards(names: list[str], budget_tokens: int = 500) -> dict:
    """Return complete short cards without splitting a card at the token budget."""
    if not isinstance(names, list) or not names or not all(isinstance(n, str) and n for n in names):
        raise ValueError("op_cards: names must be a non-empty list of strings")
    if not isinstance(budget_tokens, int) or budget_tokens < 1:
        raise ValueError("op_cards: budget_tokens must be a positive int")
    table = {r["name"]: r for r in _load_data(PKG_CARDS)["ops"]}
    try:
        from param_specs import _mcp_physical_param_specs
        physical = _mcp_physical_param_specs()
    except (ImportError, KeyError):
        physical = {}
    edges={e["op"]:e for e in _graph()["edges"]}
    cards, missing, omitted = [], [], []
    for n_name, name in enumerate(names):
        card = table.get(name)
        if card is None:
            from api import near_op_names
            missing.append({"name":name,"reason":"unknown_op",
                            "near":near_op_names(name, candidates=table, n=3)})
            continue
        card=dict(card); edge=edges.get(name,{})
        # ★2026-11-13(報告 5): executable は「Python の関数として呼べるか」で、MCP で走るかと食い違っていた
        #   (true のカードの op を pipeline に渡すと not_executable_in_mcp)。executable = MCP で走るか、
        #   以前の意味は python_executable に残す。
        card.update({"inputs":edge.get("inputs",[]),"output":edge.get("output"),
                     "executable":bool(edge.get("verified_executable")),
                     "python_executable":bool(edge.get("executable")),
                     "executable_reason":edge.get("executable_reason"),
                     "parameters":edge.get("parameter_schema",[])})
        if not edge.get("verified_executable"):
            info = mcp_unavailable(name) or {}
            card["mcp_unavailable"] = {k: info.get(k) for k in ("reason", "why")}
        if name in physical:
            card["named_physical_parameters"] = physical[name]
        executor=edge.get("executor")
        if executor and executor.get("kind")=="python":
            card["python_call"]="%s.%s(%s)"%(executor["module"],executor["callable"],
                ", ".join(edge.get("inputs",[])+[p["name"]+"=..." for p in edge.get("parameter_schema",[])]))
        # The stored estimate predates the execution/type fields added above.
        # Recompute the complete card cost to a fixed point (the token count is
        # itself part of the card), including the JSON list boundary returned by
        # this API.  A card is either included whole or not included at all.
        card["tokens"] = 0
        for _ in range(4):
            cost=math.ceil(len(json.dumps([card],ensure_ascii=False,separators=(",",":")))/4)
            if card["tokens"] == cost:
                break
            card["tokens"] = cost
        prospective=math.ceil(len(json.dumps(cards+[card],ensure_ascii=False,separators=(",",":")))/4)
        if prospective > budget_tokens:
            # 上限で落とした名前(この名前と、まだ見ていない残り)も missing に書く(黙って切り詰めない)
            omitted = [x for x in names[n_name:] if x in table]
            missing += [{"name": x, "reason": "budget_tokens", "card_tokens": card["tokens"] if x == name else None}
                        for x in omitted]
            from api import near_op_names
            missing += [{"name": x, "reason": "unknown_op", "near": near_op_names(x, candidates=table, n=3)}
                        for x in names[n_name:] if x not in table]
            break
        cards.append(card)
    actual_tokens=(math.ceil(len(json.dumps(cards,ensure_ascii=False,separators=(",",":")))/4)
                   if cards else 0)
    return {"cards": cards, "used_tokens": actual_tokens, "budget_tokens": budget_tokens,
            "truncated": bool(omitted), "omitted_for_budget": omitted, "missing": missing}


def tuning_cards(query: str, op_names: list[str] | None = None, limit: int = 3) -> list[dict]:
    """Return sourced normalize-then-tune cards by deterministic token/op overlap."""
    if not isinstance(query, str) or not query.strip():
        return []
    if not isinstance(limit, int) or limit < 1:
        raise ValueError("tuning_cards: limit must be a positive int")
    rows = _load_json(PKG_TUNING).get("cards") or []
    q = set(tokenize(query))
    names = set(op_names or ())
    ranked = []
    for row in rows:
        text = " ".join(str(row.get(key, "")) for key in
                        ("id", "situation", "normalization", "knob", "typical", "reference"))
        overlap = len(q & set(tokenize(text)))
        op_overlap = len(names & set(row.get("ops") or ()))
        score = overlap + 4 * op_overlap
        if score:
            ranked.append((-score, row["id"], row))
    ranked.sort(key=lambda item: (item[0], item[1]))
    return [dict(row) for _score, _id, row in ranked[:limit]]


_FORMAT_LABELS = {
    "ja": {"header": "%d op が当たった(索引 %d op、表示言語 %s)",
           "same": "同じもの: ", "top": "絞らない上位: ", "conversion": "変換: ", "speed": "速度条件: "},
    "en": {"header": "%d ops matched (index %d ops, display language %s)",
           "same": "same as: ", "top": "top without filters: ", "conversion": "conversions: ", "speed": "speed conditions: "},
}


def _format(res: dict) -> str:
    labels = _FORMAT_LABELS["ja" if res.get("lang") == "ja" else "en"]
    lines = [labels["header"] % (res["total"], res["n_ops_indexed"], res["lang"])]
    for j, o in enumerate(res["ops"], 1):
        sort = "%s -> %s" % (o["in_sort"], o["out_sort"]) if o["in_sort"] or o["out_sort"] else ""
        lines.append("%2d. %s  [%s/%s] %s" % (j, o["name"], o["dim"], o["category"], sort))
        if o["summary"]:
            s = o["summary"].replace("\n", " ")
            lines.append("    " + (s if len(s) <= 160 else s[:157] + "..."))
        if o.get("same_as"):
            lines.append("    " + labels["same"] + ", ".join(o["same_as"]))
        if o["note"]:
            lines.append("    note: " + o["note"])
        for speed in o.get("speed_conditions") or ():
            summary = speed.get("summary") or {}
            key = "ja" if res.get("lang") == "ja" else "en"
            lines.append("    " + labels["speed"] + str(summary.get(key, summary) if isinstance(summary, dict) else summary))
    if res.get("unfiltered_top"):
        rows = res["unfiltered_top"][:3]
        lines.append(labels["top"] + ", ".join(
            "%s(%s→%s)" % (o["name"], o.get("in_sort") or "?", o.get("out_sort") or "?")
            for o in rows))
    if res.get("conversion_paths"):
        paths = res["conversion_paths"][:2]
        lines.append(labels["conversion"] + "; ".join(
            (("%s → %s は %s" if labels is _FORMAT_LABELS["ja"] else "from %s to %s via %s") %
             (path["from"], path["to"], " → ".join(path["ops"])))
            for path in paths))
    if res.get("hint"):
        lines.append("hint: " + res["hint"])
    return "\n".join(lines)


def _vocab_arg(field):
    """Return an argparse adapter for the shared vocabulary gate / CLI共通語彙検査。"""
    import argparse
    def parse(value):
        try:
            return check_vocab(value, field)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(str(exc)) from None
    return parse


def main(argv=None) -> int:
    """``fullseye-rag search <query>`` / ``py -m fullseye.opsearch <query>`` の本体。"""
    import argparse
    def positive_k(value):
        try:
            value = int(value)
        except (TypeError, ValueError):
            raise argparse.ArgumentTypeError("-k must be an integer greater than or equal to 1") from None
        if value < 1:
            raise argparse.ArgumentTypeError("-k must be greater than or equal to 1")
        return value

    class _VocabularyArgumentParser(argparse.ArgumentParser):
        """Emit one concise validation line / 語彙エラーを一行で出力する。"""
        def error(self, message):
            if "unknown sort" in message or "unknown dim" in message or "unknown category" in message:
                self.exit(2, "%s: error: %s\n" % (self.prog, message))
            super().error(message)

    ap = _VocabularyArgumentParser(prog="fullseye-rag search",
                                 description="Find Fullseye operators by what they do (ja/en/zh/tw/ko/de/hi).")
    ap.add_argument("query", nargs="+", help="what you want to do, in any supported language")
    ap.add_argument("-k", type=positive_k, default=None, help="how many diverse rows (must be at least 1)")
    ap.add_argument("--lang", choices=LANGS, default=None, help="summary language (default: from the query)")
    ap.add_argument("--in-sort", type=_vocab_arg("in_sort"), default=None,
                     help="input sort (choices: %s)" % ", ".join(sorted(known_sorts() | {"any"})))
    ap.add_argument("--out-sort", type=_vocab_arg("out_sort"), default=None,
                     help="output sort (choices: %s)" % ", ".join(sorted(known_sorts() | {"any"})))
    ap.add_argument("--dim", type=_vocab_arg("dim"), default=None,
                     help="family (choices: %s)" % ", ".join(sorted(known_dims())))
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    a = ap.parse_args(argv)
    res = search_ops(" ".join(a.query), a.k, lang=a.lang, in_sort=a.in_sort, out_sort=a.out_sort, dim=a.dim,
                     _surface="cli")
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        import sys
        text = _format(res)
        try:
            print(text)
        except UnicodeEncodeError:                      # cp932 等の端末: 落とさず置換して出す
            sys.stdout.buffer.write((text + "\n").encode(sys.stdout.encoding or "utf-8", "replace"))
    return 0 if res["ops"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
