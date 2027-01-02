# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Find operators by what they do, in any of the supported languages -> ranked rows.

意味で op を引く検索(RAG の入口)。``fullseye.search_ops("ノイズ除去")`` /
``fullseye-rag search "remove noise"`` / MCP ``fullseye_find_ops`` が同じ関数を呼ぶ。

**なぜ要るか(2026-10-07 実測)**: 知識層のノート ``docs/ops`` は本文が日本語なので、grep は
「Rauschen」「降噪」「잡음」で 0 件、「vanishing point」でも 0 件だった。op 名の部分一致
(MCP ``fullseye_search_ops``)は名前を知っている人にしか効かない。一方で全 op の要約は
``docs/i18n/op_summary.json`` に en / zh / tw / ko / de の訳がある —— それを検索面にする。

**何を照合するか**: op 名(``_`` で区切った語)・HALCON 名・族 / 分類・入出力の型と、
要約の多言語訳(ja 原文 + en / zh / tw / ko / de / hi)、索引専用の既存日本語ヘルプ本文、
それに人が書いた**文脈**(文献層のテーマ → op の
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

from _data_kind import (_add_kind_flag,
                        _deprecated_name,
                        _kind_keywords, _resolve_kind_flag,
                        _warn_legacy, _with_kind_keys)

import functools
import json
import math
import re
import time
import unicodedata
from collections import Counter
from difflib import SequenceMatcher, get_close_matches

__all__ = ["search_ops", "plan", "describe", "choose", "plan_chain", "op_cards", "tuning_cards", "choose_op", "required_inputs", "param_space",
           "pipeline_shape", "pattern_skeleton", "data_kind_guide", "sort_guide",
           "load_index", "tokenize", "detect_lang", "normalize_data_kind", "normalize_sort", "data_kind_aliases", "sort_aliases", "known_data_kinds", "known_sorts", "known_dims",
           "known_categories", "near_names", "known_vocab_preview", "check_vocab", "LANGS", "main"]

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
_RRF_K = 60.0
_RRF_BASE_WEIGHT = 3.0
_W_JA_SUMMARY = 2.0
#: 場ごとの重み: 名前に入っている語は要約の語より強い手掛かり
_W_NAME, _W_HALCON, _W_META, _W_SUMMARY, _W_IO = 3, 2, 1, 1, 3
#: 文脈(文献層のテーマ表で人がその op に書いた行)の重み。要約と同じ。
_W_CONTEXT = 1
# An explicit OpenCV spelling identifies a small semantic family, but it is
# evidence rather than an exact-name command.  Keep this below the ordinary
# purpose/summary evidence so a family member can still win on the rest of a
# query.
# 明示的な OpenCV 名は小さな意味の族を示すが、完全一致の命令ではない。
# 族の加点は普通の目的・要約の証拠より弱くし、残りの語で族内順位を決める。
_W_API_FAMILY = 10.0
_W_API_VARIANT = 20.0
_W_PURPOSE = 1.75
# Function words are discarded only while collapsing a matched compound phrase;
# the broader tokenizer contract remains unchanged for existing queries.
# 既存検索の契約を変えず、複合語を畳む場面だけ機能語を除く。
_COMPOUND_STOP = frozenset(("a", "an", "the", "after", "before"))
_NAME_ORDER_STOP = frozenset(("and", "from", "of", "the", "to"))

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

# ``difflib.get_close_matches`` compares each candidate against the query in
# that order, and its ratio is not perfectly symmetric.  At 0.60, unrelated
# ``nonsense`` -> ``jones`` still passes (0.615), while the useful secondary
# ``gauss_filtr`` -> ``std_filter`` / ``max_filter`` candidates score 0.667.
# Keep one public-boundary threshold between those measured values.
# ``difflib.get_close_matches`` は候補→入力の順で比較し、比率は完全な対称ではない。
# 実測した無関係な候補 0.615 を落とし、有用な候補 0.667 を残す共通閾値。
NAME_HINT_CUTOFF = 0.65


def _near_name_metrics(value: str, candidate: str):
    """Return normalized edit, run, prefix, and sequence metrics.

    The underscore-free form is only a spelling aid: the returned candidate is
    still the public spelling. / アンダースコアを無視した綴りの指標を返すが、
    返す候補そのものは公開名の綴りを保つ。
    """
    left = str(value).casefold().replace("_", "")
    right = str(candidate).casefold().replace("_", "")
    rows = list(range(len(right) + 1))
    for i, char in enumerate(left, 1):
        previous, rows[0] = rows[0], i
        for j, other in enumerate(right, 1):
            old = rows[j]
            rows[j] = min(rows[j] + 1, rows[j - 1] + 1, previous + (char != other))
            previous = old
    distance = rows[-1]
    match = SequenceMatcher(None, left, right)
    common = match.find_longest_match(0, len(left), 0, len(right)).size
    shorter = max(1, min(len(left), len(right)))
    prefix = 0
    for left_char, right_char in zip(left, right):
        if left_char != right_char:
            break
        prefix += 1
    return distance, common / shorter, prefix / shorter, match.ratio()


def _near_name_shape(value: str, candidate: str):
    """Return cheap normalized shape metrics before edit distance. / 編集距離前の軽い形状指標。"""
    left, right = (str(value).casefold().replace("_", ""),
                   str(candidate).casefold().replace("_", ""))
    shorter = max(1, min(len(left), len(right)))
    match = SequenceMatcher(None, left, right)
    common = match.find_longest_match(0, len(left), 0, len(right)).size
    prefix = 0
    for left_char, right_char in zip(left, right):
        if left_char != right_char:
            break
        prefix += 1
    return left, right, common / shorter, prefix / shorter, match.ratio()


def near_names(value: str, choices, limit: int = 3) -> list[str]:
    """Return genuinely close names through the shared public typo gate.

    One- and two-edit mistakes, case/underscore changes, and established token
    prefix forms are ranked first. Once one such match proves the query is a
    typo, the measured public threshold may add useful alternatives up to *limit*.
    1～2 文字の誤り・大小文字・下線・既知のトークン接頭辞形を先に順位付けし、
    誤記と確認できた時だけ共通閾値の補助候補を最大 *limit* 件まで足す。
    """
    if not isinstance(value, str) or not value or limit <= 0:
        return []
    pool = tuple(sorted({str(item) for item in choices if item is not None}))
    normalized = {candidate: candidate.casefold().replace("_", "") for candidate in pool}
    normalized_pool = sorted(set(normalized.values()))
    query_fold = value.casefold()
    query = query_fold.replace("_", "")
    query_tokens = tuple(token for token in query_fold.split("_") if len(token) >= 4)
    quick_names = set(get_close_matches(
        query, normalized_pool, n=max(20, int(limit) * 8), cutoff=0.45))
    for token in query_tokens:
        quick_names.update(get_close_matches(
            token, normalized_pool, n=max(20, int(limit) * 8), cutoff=0.45))
    quick_names.update(right for right in normalized.values()
                       if query.startswith(right) or right.startswith(query))
    quick_names.update(normalized[candidate] for candidate in pool
                       if (candidate.casefold().startswith(query_fold + "_")
                           or candidate.casefold().endswith("_" + query_fold)
                           or query_fold.startswith(candidate.casefold() + "_")
                           or query_fold.endswith("_" + candidate.casefold())))

    hits = []
    for candidate in pool:
        if candidate == value or normalized[candidate] not in quick_names:
            continue
        left, right, common_ratio, prefix_ratio, sequence_ratio = _near_name_shape(
            value, candidate)
        shorter = min(len(left), len(right))
        max_len = max(len(left), len(right), 1)
        candidate_fold = candidate.casefold()
        close_prefix = (shorter >= 4 and len(right) >= len(left)
                        and len(right) - len(left) <= 3 and prefix_ratio >= 0.75
                        and len(left) - int(prefix_ratio * shorter) <= 1)
        # Keep the established ``otsu_thresh`` -> ``otsu`` spelling hint, but
        # do not turn arbitrary interior substrings into suggestions.
        close_prefix_of_query = shorter >= 4 and left.startswith(right)
        # Preserve established token-prefix forms in both directions, including
        # ``canny`` <-> ``canny_edge`` and ``project`` <-> ``tb_project``.
        close_token_form = shorter >= 4 and (
            candidate_fold.startswith(query_fold + "_")
            or candidate_fold.endswith("_" + query_fold)
            or query_fold.startswith(candidate_fold + "_")
            or query_fold.endswith("_" + candidate_fold))
        token_typo = None
        for token in query_tokens:
            token_distance, token_common, token_prefix, token_sequence = _near_name_metrics(
                token, candidate)
            token_max_len = max(len(token.replace("_", "")), len(right), 1)
            if (abs(len(token.replace("_", "")) - len(right)) <= 2
                    and token_distance <= 2
                    and token_distance / token_max_len <= (1.0 / 3.0)
                    and token_common >= 0.25 and token_sequence >= 0.6):
                row = (token_distance / token_max_len, -token_sequence,
                       -token_prefix, -token_common)
                token_typo = row if token_typo is None else min(token_typo, row)
        possible_edit = (abs(len(left) - len(right)) <= 2
                         and common_ratio >= 0.25 and sequence_ratio >= 0.6)
        if not (close_prefix or close_prefix_of_query or close_token_form
                or token_typo is not None or possible_edit):
            continue
        distance, _common, _prefix, _sequence = _near_name_metrics(value, candidate)
        mismatches = [index for index, pair in enumerate(zip(left, right))
                      if pair[0] != pair[1]]
        adjacent_transposition = (
            len(left) == len(right) and len(mismatches) == 2
            and mismatches[1] == mismatches[0] + 1
            and left[mismatches[0]] == right[mismatches[1]]
            and left[mismatches[1]] == right[mismatches[0]])
        # A neighbouring swap is one human typo even though Levenshtein counts
        # two edits; keep short forms such as ``imgae`` -> ``image`` useful.
        close_edit = (distance <= 2
                      and (distance / max_len <= (1.0 / 3.0) or adjacent_transposition)
                      and common_ratio >= 0.25 and sequence_ratio >= 0.6)
        if close_edit or close_prefix or close_prefix_of_query or close_token_form or token_typo is not None:
            if left == right:
                rank = 0
            elif close_prefix_of_query or close_token_form:
                rank = 1
            elif close_edit or close_prefix:
                rank = 2
            else:
                rank = 3
            if token_typo is None:
                hits.append((rank, -sequence_ratio, distance / max_len,
                             -prefix_ratio, -common_ratio, candidate))
            else:
                token_distance_ratio, neg_sequence, neg_prefix, neg_common = token_typo
                hits.append((rank, neg_sequence, token_distance_ratio,
                             neg_prefix, neg_common, candidate))
    hits.sort()
    result = [candidate for *_metrics, candidate in hits[:int(limit)]]

    # FIXK measured 0.65 between a false ``nonsense`` match (0.615) and useful
    # secondary ``gauss_filtr`` matches (0.667). Only supplement a query after
    # the stricter edit/prefix gate found its primary candidate.
    if result and len(result) < int(limit):
        by_fold = {}
        for candidate in pool:
            if candidate != value:
                by_fold.setdefault(candidate.casefold(), candidate)
        extras = get_close_matches(value.casefold(), sorted(by_fold), n=int(limit),
                                   cutoff=NAME_HINT_CUTOFF)
        result.extend(by_fold[item] for item in extras if by_fold[item] not in result)
    return result[:int(limit)]


def known_vocab_preview(label: str, choices, limit: int = 7) -> list[str]:
    """Return useful known values when there is no honest close-name hint.

    近い候補が無い時の案内。sort は主要な画像処理型を先に見せる。
    """
    ordered = sorted({str(x).lower() for x in choices if x is not None})
    preferred = ("image", "region", "color", "volume", "signal", "points", "table") \
        if label in {"sort", "data kind", "data_kind"} else ()
    front = [x for x in preferred if x in ordered]
    return (front + [x for x in ordered if x not in front])[:limit]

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
    key = "runtime:" + PKG_GRAPH
    stored, derived = _CACHE.get(key, (None, None))
    if stored is not g:                                          # kept with the graph it was made from / 元の表が替われば作り直す
        from fullseye.mcp.tables import mesh_edges

        derived = dict(g, edges=mesh_edges(g))
        _CACHE[key] = (g, derived)
    return derived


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


def data_kind_aliases() -> dict[str, str]:
    """Data-kind aliases from OP_GRAPH / OP_GRAPH が持つデータ種の別名を返す。"""
    return dict(_graph().get("sort_aliases", {}))


def normalize_data_kind(value: str | None) -> str | None:
    """Canonicalize a data kind using OP_GRAPH / OP_GRAPH の別名表でデータ種を正規化する。"""
    if value is None:
        return None
    aliases = data_kind_aliases()
    return aliases.get(value.lower(), aliases.get(value, value))


def known_data_kinds() -> set[str]:
    """Data kinds declared by the typed graph / 型つきグラフが宣言するデータ種。"""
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
    return values | {normalize_data_kind(x) for x in values}


def known_dims() -> set[str]:
    """Return the generated operator-index dimension vocabulary / 次元語彙。"""
    return {str(row.get("d")).lower() for row in load_index().get("rows", ()) if row.get("d")}


def known_categories() -> set[str]:
    """Return sample-data manifest categories / サンプル台帳のカテゴリ語彙。"""
    import sample_data
    return {str(row.get("category")) for row in sample_data.MANIFEST if row.get("category")}


def _vocab_error(label: str, value: str, choices: set[str]) -> ValueError:
    close = near_names(value, choices)
    if close:
        # Do not print the same names once as "candidates" and again as a hint.
        detail = "did you mean: %s?" % ", ".join(repr(x) for x in close)
    else:
        known = known_vocab_preview(label, choices)
        detail = "known %s: %s" % ({"category": "categories"}.get(label, label + "s"), ", ".join(repr(x) for x in known))
    return ValueError("unknown %s %r (%s)" % (label, value, detail))


def check_vocab(value: str | None, field: str) -> str | None:
    """Validate and canonicalize a public filter vocabulary / 公開フィルタ語彙を検査する。"""
    if value is None or value == "":
        return value
    if not isinstance(value, str):
        raise ValueError("%s must be a string, got %r" % (field, value))
    label = "sort" if field.endswith("_sort") else field
    if label in {"sort", "data_kind", "in", "out", "start", "goal"} or field in {
            "in_kind", "out_kind", "start_kind", "goal_kind"}:
        canonical = normalize_data_kind(value.lower())
        if canonical == "any":
            return canonical
        choices = known_data_kinds() | {"seq"}  # algorithm-tier listing vocabulary
    elif label == "dim":
        canonical = value.lower()
        choices = known_dims()
    elif label == "category":
        canonical = value.lower()
        choices = known_categories()
    else:
        raise ValueError("unknown vocabulary field %r" % field)
    if canonical not in choices:
        raise _vocab_error("data kind" if field == "data_kind" or field.endswith("_kind") else label,
                           value, choices)
    return canonical


# Kept for internal callers and old imports; all boundaries use the same function.
_sort = normalize_data_kind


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
                      allow_sources: bool, legacy_spellings: bool = False) -> tuple[list[dict], dict]:
    """Knuth-style relaxation: retain bounded derivations per type, never type sets."""
    graph = _graph()
    score_rows = search_ops(query, k=len(graph["edges"]), _legacy_spellings=legacy_spellings)["ops"]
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
    edges = [{**e, "inputs": [normalize_data_kind(x) for x in e.get("inputs", ())],
              "output": normalize_data_kind(e.get("output"))}
             for e in graph["edges"] if (e.get("verified_executable") or not executable_only)
             and e["op"] not in blind
             and normalize_data_kind(e.get("output")) not in ("unknown", "any")
             and "unknown" not in {normalize_data_kind(x) for x in e.get("inputs", ())}]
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
         _validate_vocab: bool = True, _legacy_spellings: bool = False) -> dict:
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
                                        allow_sources=direction == "backward", legacy_spellings=_legacy_spellings)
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
        return near_names(name, known), known
    if kind == "op":
        names = {e.get("op") for e in _graph().get("edges", ()) if e.get("op")}
        names.update(row.get("n") for row in load_index().get("rows", ()) if row.get("n"))
        return near_names(name, names), []
    return [], []


def describe(kind: str, name: str, budget_tokens: int = 800, *, _surface: str = "python") -> dict:
    """Describe one data kind, op, or family / データ種、op、または族を一つ説明する。"""
    if kind == "sort":
        _warn_legacy("sort", "data_kind")
        kind = "data_kind"
    if kind == "data_kind":
        try:
            checked = check_vocab(name, "data_kind")
        except ValueError:
            near = near_names(name, known_data_kinds())
            return _result(False, "unknown name", hint="use fullseye_describe(kind='data_kind', name=...)" +
                           ("; near: " + ", ".join(near) if near else ""),
                           next_tool="find_ops", surface=_surface,
                           description={"found": False, "name": name, "near": near})
        r = data_kind_guide(checked)
    elif kind == "op":
        from fullseye._name_upgrades import canonical, notes, source_name

        name = canonical(name)
        source = source_name(name)
        edge = next((e for e in _graph()["edges"] if e["op"] == source), None)
        if edge is not None:
            indexed = next((row for row in load_index()["rows"] if row.get("n") == name), None)
            edge = dict(edge, op=name)
            edge["gpu"] = (indexed or {}).get("gpu", "なし")
            edge["gpu_paths"] = _gpu_paths(name)
        r = {"found": edge is not None, "op": edge, "param_space": param_space(source, {}) if edge else None}
        if migrations := notes(name, mark=""):
            r["name_upgrades"] = migrations
    elif kind == "family":
        fam = next((f for f in _load_json(PKG_FAMILIES)["families"] if f["name"] == name), None)
        r = {"found": fam is not None, "family": fam}
    else:
        return _result(False, "kind must be data_kind, op, or family", hint="choose a supported kind",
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


@_kind_keywords(goal_sort="goal_kind")
def required_inputs(goal_kind: str, max_depth: int = 4, k: int = 10) -> dict:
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
        goal_kind = check_vocab(goal_kind, "goal_sort")
    except ValueError as exc:
        return {"goal_sort": goal_kind, "solutions": [], "blocked_at": [goal_kind],
                 "reason": "unknown sort", "hint": str(exc)}
    sorts = {n["sort"] for n in g["nodes"]}
    if goal_kind not in sorts:
        return {"goal_sort": goal_kind, "solutions": [], "blocked_at": [goal_kind], "reason": "unknown sort"}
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

    raw = walk(goal_kind, max_depth, set())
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
    blocked = [] if sols else sorted({goal_kind} | {i for e in by_out.get(goal_kind, ()) for i in e["inputs"]
                                      if i not in acquirable and i not in by_out})
    return _result(bool(sols), "backward path found" if sols else "no acquisition-rooted path",
                   hint="inspect blocked_at" if not sols else "", next_tool="op_cards" if sols else "find_ops",
                   goal_sort=goal_kind, solutions=sols, blocked_at=blocked, semantics="transpose AND-OR search")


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


@_kind_keywords(start_sort="start_kind", goal_sort="goal_kind")
def pattern_skeleton(name: str, start_kind: str, goal_kind: str) -> dict:
    """Fill a typed pattern slot with candidates from the one op graph."""
    try:
        start = check_vocab(start_kind, "start_sort")
    except ValueError:
        start = start_kind
    try:
        goal = check_vocab(goal_kind, "goal_sort")
    except ValueError:
        goal = goal_kind
    return {"name":name,"found":False,"grounded":False,"start_sort":start,
            "goal_sort":goal,"candidates":[],
            "reason":"no mechanically verified pattern example in OP_GRAPH"}


@_kind_keywords(sort="data_kind")
def data_kind_guide(data_kind: str | None = None) -> dict:
    """Data-kind guidance and measured graph counts / データ種の説明とグラフ上の件数。"""
    rows = _graph().get("nodes") or []
    if data_kind is None:
        shown=rows[:20]
        return {"sorts": shown, "total":len(rows), "truncated":len(rows)>len(shown),
                "documented_choose_when": sum(r["choose_when"] != "undocumented" for r in rows),
                "undocumented_choose_when": sum(r["choose_when"] == "undocumented" for r in rows)}
    try:
        data_kind = check_vocab(data_kind, "sort")
    except ValueError as exc:
        return {"found": False, "sort": data_kind, "known": sorted(known_data_kinds()),
                "reason": "unknown sort", "hint": str(exc)}
    row = next((r for r in rows if r["sort"] == data_kind), None)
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


def _variant_input_key(label: str | None) -> str | None:
    """Normalize each input in order. / 入力型を順序どおり個別に正規化する。"""
    if label is None:
        return None
    return "×".join(normalize_data_kind(sort.strip()) for sort in label.split("×"))


def _variant_key(row: dict) -> tuple[str, str | None, str | None]:
    """Return the public identity of one generated operator variant.

    The generated tables contain several rows for one public name.  The input
    sort is the discriminant exposed by search and by the pipeline boundary;
    output data kind is retained as a defensive check when a table has two exits.
    """
    name = row.get("name", row.get("n", row.get("op")))
    in_sort = row.get("in_sort", row.get("i"))
    out_sort = row.get("out_sort", row.get("o"))
    return str(name), _variant_input_key(in_sort), normalize_data_kind(out_sort)


def _variant_rows(rows: list[dict]) -> dict[tuple[str, str | None, str | None], dict]:
    return {_variant_key(row): row for row in rows}


def _probe_map() -> dict:
    """Reuse the probe index by variant. / 実測表を型の組み合わせで索引化して再利用する。"""
    key = "variants:" + PKG_PROBE
    if key not in _CACHE:
        _CACHE[key] = _variant_rows(_load_data(PKG_PROBE)["ops"])
    return _CACHE[key]


def _with_probe(row: dict, probes: dict) -> dict:
    out = dict(row)
    key = _variant_key(row)
    probe = probes.get(key)
    if probe is None:
        # A legacy/custom table may contain only one untyped row.  It is safe
        # to use it only when the requested name has no typed alternative.
        candidates = [value for probe_key, value in probes.items() if probe_key[0] == key[0]]
        probe = candidates[0] if len(candidates) == 1 else None
    out["probe"] = probe or {"status": "not_in_registry", "reason": "not executable by fullseye.apply",
                              "in_sort": key[1], "out_sort": key[2]}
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
        executable = _search_row_runnable(row, runnable)
        ranked.append(((i + (0 if executable else slots), 0 if executable else 1, i), row, executable))
    return [dict(row, executable=executable) for _key, row, executable in sorted(ranked)[:limit]]


def _search_row_runnable(row, runnable):
    """公開名の実行先で照合する。 / Check the verified implementation of a public search name."""
    from fullseye._name_upgrades import source_name

    name, ins, outs = _variant_key(row)
    source = source_name(name)
    return not row.get("unavailable") and (name in runnable or (name, ins, outs) in runnable or (source, ins, outs) in runnable)


def mcp_search_pool(limit: int, slots: int = MCP_NONEXECUTABLE_DEMOTION_SLOTS) -> int:
    """有界な降格後の先頭 ``limit`` 行を決めるのに十分な検索数 ``limit + slots`` を返す。

    元の添字が ``limit + slots`` 以上の op は先頭 ``limit`` に入れない。その op の添字から
    ``slots`` を引いた所までの全 op のキーが、それ以下だからである。
    Return the sufficient search pool: no later row can reach the first ``limit`` positions."""
    return limit + slots


@_kind_keywords(in_sort="in_kind", out_sort="out_kind")
def mcp_unavailable(op: str, *, in_kind: str | None = None,
                    out_kind: str | None = None,
                    available_tools: set[str] | None = None) -> dict | None:
    """MCP で実行できない op の理由と代わりの手(実行できるなら ``None``)。

    返り値 ``{"op", "reason", "why", "instead": [1 行の手], "executable_alternatives": [同じ分類で走る op]}``。
    誤り文(fullseye_validate_pipeline / fullseye_pipeline / fullseye_apply)と find_ops の骨格が同じ物を使う。"""
    try:
        edges = _graph()["edges"]
    except (FileNotFoundError, ValueError):
        return None
    edge = _graph_edge_for_variant(op, in_kind, out_kind)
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
        card = _card_for_variant(op, in_kind, out_kind)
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
    """Match the entire ordered signature. / 入力順も含む型の組で実行先を引く。"""
    from fullseye._name_upgrades import source_name

    try:
        graph = _graph()
    except (FileNotFoundError, ValueError):
        return None
    stored, by_name = _CACHE.get("graph_edges_by_name", (None, None))
    if stored is not graph:
        by_name = {}
        for edge in graph["edges"]:
            by_name.setdefault(edge["op"], []).append(edge)
        _CACHE["graph_edges_by_name"] = (graph, by_name)
    in_sort, out_sort = _variant_input_key(in_sort), normalize_data_kind(out_sort)
    matches = []
    for edge in by_name.get(source_name(name), ()):
        inputs = _variant_input_key("×".join(edge.get("inputs", ()))) or None
        output = normalize_data_kind(edge.get("output"))
        # These identity edges preserve the incoming sort. / 恒等操作は入力型を保持する。
        if inputs == output == "poly" and name in ("identity", "show_image") and in_sort == out_sort:
            matches.append(edge)
            continue
        if in_sort is not None and in_sort != inputs:
            continue
        if out_sort is not None and output != out_sort:
            continue
        matches.append(edge)
    return matches[0] if len(matches) == 1 else None


def _mcp_runnable_variants() -> frozenset[tuple[str, str | None, str | None]]:
    """List public cards with a verified graph edge. / 実行を検証したカードの型一覧を返す。"""
    graph, cards = _graph(), _load_data(PKG_CARDS)
    old_graph, old_cards, runnable = _CACHE.get("runnable_variants", (None, None, None))
    if old_graph is not graph or old_cards is not cards:
        runnable = frozenset(key for row in cards["ops"]
                             if (_graph_edge_for_variant(*(key := _variant_key(row))) or {}).get("verified_executable"))
        _CACHE["runnable_variants"] = (graph, cards, runnable)
    return runnable


def _card_for_variant(name: str, in_sort: str | None = None,
                      out_sort: str | None = None) -> dict | None:
    rows = [row for row in _load_data(PKG_CARDS)["ops"] if row.get("name") == name]
    in_sort, out_sort = _variant_input_key(in_sort), normalize_data_kind(out_sort)
    matches = [row for row in rows
               if (in_sort is None or _variant_input_key(row.get("in_sort")) == in_sort)
               and (out_sort is None or normalize_data_kind(row.get("out_sort")) == out_sort)]
    return matches[0] if len(matches) == 1 else None


def _python_next_call_skeleton(row: dict) -> str:
    """Return a callable Python expression, without MCP-only loaders or tools."""
    op = row["name"]
    edge = _graph_edge_for_variant(op, normalize_data_kind(row.get("in_sort")), row.get("out_sort"))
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
    sort = normalize_data_kind(row.get("in_sort"))
    op = row["name"]
    if op in TEMPLATE_REQUIRED_OPS:
        return ("fullseye_load_image(path=<scene>) + fullseye_load_template(path=<template>) -> "
                "fullseye_pipeline(handle=<scene_handle>, template_handle=<template_handle>, "
                "stages=[{\"op\":%r}])" % op)
    if sort in ("seq<image>", "polsweep", "images"):
        loader = "fullseye_load_stack(paths=[...], data_kind=%r)" % sort
    elif sort in ("image", "color"):
        loader = "fullseye_load_image(path=...)"
    else:
        loader = "obtain handle of sort %s" % (sort or "required input")
    edge = _graph_edge_for_variant(op, sort, row.get("out_sort"))
    if edge is None:
        card = _card_for_variant(op, sort, row.get("out_sort"))
        if card is not None:
            return "call from Python: %s" % card["call"]
        return "type-specific variant %s(%s -> %s) has no verified execution edge" % (
            op, sort or "?", normalize_data_kind(row.get("out_sort")) or "?")
    # ★2026-11-03(完成度監査 A-2): MCP で実行できない op(``verified_executable`` でない = 台帳 op の大半)にも
    #   ``fullseye_pipeline(...)`` の骨格を付けていた。従うと ``fullseye_validate_pipeline`` が
    #   ``not_executable_in_mcp`` で拒む。MCP の外での呼び方(カードの ``call``)を返す。
    if edge is not None and (edge.get("executor") or {}).get("isolation") == "worker":
        # ★2026-11-13: 台帳 op(光学・照明・合成の入口)は pipeline から隔離した子プロセスで走る。実測で通った
        #   見本の段(入力を作る段も含む)をそのまま骨格にする。
        executor = edge["executor"]
        stages = (edge.get("example") or {}).get("stages") or [{"op": op}]
        data_names = executor.get("data_names", [])
        refs = stages[-1].get("inputs", [])
        if (len(stages) == 1 and len(set(refs)) < len(refs)
                and len(data_names) == len(edge["inputs"])):
            params = stages[-1].get("params", {})
            stage = {"op": op, "inputs": ["<%s_handle>" % name for name in data_names if name not in params]}
            if params:
                stage["params"] = params
            return "fullseye_pipeline(stages=%s)" % json.dumps([stage], ensure_ascii=False)
        needs = sorted({ref for st in stages for ref in st.get("inputs", []) if ref.startswith("have:")})
        body = json.dumps(stages, ensure_ascii=False, separators=(",", ":"))
        if needs:
            return ("obtain handle(s) for %s -> fullseye_pipeline(bindings={%s}, stages=%s)"
                    % (", ".join(needs), ", ".join('"%s":<handle>' % n for n in needs), body))
        return "fullseye_pipeline(stages=%s)" % body
    if edge is not None and not edge.get("verified_executable"):
        reason = edge.get("not_executable_in_mcp") or edge.get("executable_reason") or "not_verified"
        try:
            card = _card_for_variant(op, sort, row.get("out_sort"))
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
    refs = ["have:%s" % normalize_data_kind(s) for s in inputs]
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
    # General English vocabulary bridges compound terms and common operations.
    # 一般的な英語の語彙橋で、複合語とよく使う処理名をつなぐ。
    ("deskew", "straighten", "straightening"), ("light field", "lightfield"),
    ("unsharp mask", "sharpen", "sharpening"),
)
_W_SYNONYM = 0.6

# OpenCV spellings are user vocabulary, not additional operators.  Keep this
# table explicit and point every entry at an operator shipped by the index.
# OpenCV の API 名は op ではなく利用者の語彙なので、索引にある実在 op だけへ明示的に対応づける。
_API_ALIASES = {
    "cv2bilateralfilter": ("cv_bilateral", "bilateral_filter", "bilateral", "xkor_bilateral"),
    "bilateralfilter": ("cv_bilateral", "bilateral_filter", "bilateral", "xkor_bilateral"),
    "cv2canny": ("cv_canny", "canny", "sk_canny", "xkor_canny"),
    "canny": ("cv_canny", "canny", "sk_canny", "xkor_canny"),
    "cv2threshold": ("threshold", "binary_threshold", "bin_threshold", "otsu", "sk_otsu", "cv_otsu", "cv_trunc"),
    "threshold": ("threshold", "binary_threshold", "bin_threshold", "otsu", "sk_otsu", "cv_otsu", "cv_trunc"),
    "cv2adaptivethreshold": ("cv_adaptive_mean", "cv_adaptive_gauss", "adaptive_gauss_thresh", "local_threshold", "dyn_threshold"),
    "adaptivethreshold": ("cv_adaptive_mean", "cv_adaptive_gauss", "adaptive_gauss_thresh", "local_threshold", "dyn_threshold"),
    "cv2findcontours": ("sk_find_contours",), "findcontours": ("sk_find_contours",),
    "cv2houghcircles": ("cv_hough_circles", "hough_circle_trans"), "houghcircles": ("cv_hough_circles", "hough_circle_trans"),
    "cv2houghlines": ("cv_hough_lines", "hough_line_trans"), "houghlines": ("cv_hough_lines", "hough_line_trans"),
    "cv2houghlinesp": ("cv_hough_lines", "hough_line_trans"), "houghlinesp": ("cv_hough_lines", "hough_line_trans"),
    "cv2goodfeaturestotrack": ("cv_good_features", "cv_min_eigen", "xkor_gftt", "cv_corner_harris", "cv_precorner"),
    "goodfeaturestotrack": ("cv_good_features", "cv_min_eigen", "xkor_gftt", "cv_corner_harris", "cv_precorner"),
    "cv2connectedcomponents": ("label_components", "blob_label", "connect_and_holes", "count_obj", "blob_count", "cv_cc_count"),
    "connectedcomponents": ("label_components", "blob_label", "connect_and_holes", "count_obj", "blob_count", "cv_cc_count"),
    "cv2connectedcomponentswithstats": ("label_components", "blob_label", "connect_and_holes", "count_obj", "blob_count", "cv_cc_count"),
    "connectedcomponentswithstats": ("label_components", "blob_label", "connect_and_holes", "count_obj", "blob_count", "cv_cc_count"),
    "cv2distancetransform": ("cv_dist", "distance_transform", "dist_transform", "dist_transform_abs"),
    "distancetransform": ("cv_dist", "distance_transform", "dist_transform", "dist_transform_abs"),
    "cv2warpperspective": ("projective_trans_image", "vx_warp_perspective"),
    "warpperspective": ("projective_trans_image", "vx_warp_perspective"),
    "cv2calibratecamera": ("camera_calibration", "camera_calibration_lm"),
    "calibratecamera": ("camera_calibration", "camera_calibration_lm"),
    "cv2matchtemplate": ("ncc_locate", "scc_match", "correlation_score"),
    "matchtemplate": ("ncc_locate", "scc_match", "correlation_score"),
    "cv2fastnlmeansdenoising": ("cv_nlmeans", "sk_nlm"), "fastnlmeansdenoising": ("cv_nlmeans", "sk_nlm"),
    "cv2findfundamentalmat": ("ransac_fundamental",), "findfundamentalmat": ("ransac_fundamental",),
    "cv2findhomography": ("ransac_homography",), "findhomography": ("ransac_homography",),
    "cv2solvepnp": ("pnp_ransac",), "solvepnp": ("pnp_ransac",),
    "cv2solvepnpransac": ("pnp_ransac",), "solvepnpransac": ("pnp_ransac",),
    "cv2fitellipse": ("elliptic_axis_xld", "elliptic_axis"), "fitellipse": ("elliptic_axis_xld", "elliptic_axis"),
    "cv2inpaint": ("xcv3_inpaint_ns", "xcv_inpaint", "xsk_inpaint"), "inpaint": ("xcv3_inpaint_ns", "xcv_inpaint", "xsk_inpaint"),
    "cv2createclahe": ("cv_clahe", "clahe", "sk_adapthist", "xkor_clahe"), "createclahe": ("cv_clahe", "clahe", "sk_adapthist", "xkor_clahe"),
    "cv2gaussianblur": ("cv_gaussian", "gauss_filter", "smooth_image", "gaussian"), "gaussianblur": ("cv_gaussian", "gauss_filter", "smooth_image", "gaussian"),
    "cv2medianblur": ("cv_median", "median_image", "median", "sk_median_disk"), "medianblur": ("cv_median", "median_image", "median", "sk_median_disk"),
    "cv2laplacian": ("cv_laplacian", "laplace", "xsp_morph_laplace", "xkor_laplacian", "xcv2_lap_var"), "laplacian": ("cv_laplacian", "laplace", "xsp_morph_laplace", "xkor_laplacian", "xcv2_lap_var"),
    "cv2scharr": ("cv_scharr", "sk_scharr"), "scharr": ("cv_scharr", "sk_scharr"),
    "cv2erode": ("cv_erode", "erosion_circle", "erosion_rectangle1", "reg_erode"), "erode": ("cv_erode", "erosion_circle", "erosion_rectangle1", "reg_erode"),
    "cv2dilate": ("cv_dilate", "dilation_circle", "dilation_rectangle1", "reg_dilate"), "dilate": ("cv_dilate", "dilation_circle", "dilation_rectangle1", "reg_dilate"),
    "cv2pyrmeanshiftfiltering": ("xcv2_meanshift",), "pyrmeanshiftfiltering": ("xcv2_meanshift",),
    "cv2msercreate": ("segment_image_mser",), "msercreate": ("segment_image_mser",),
    "cv2warppolar": ("polar_trans_image", "polar_trans_image_inv", "polar_trans_image_ext", "polar_trans_region_inv"),
    "warppolar": ("polar_trans_image", "polar_trans_image_inv", "polar_trans_image_ext", "polar_trans_region_inv"),
    "cv2convexhull": ("shape_trans_xld", "convex_hull", "get_region_convex"), "convexhull": ("shape_trans_xld", "convex_hull", "get_region_convex"),
    "cv2moments": ("moments_xld", "xg_moments"), "moments": ("moments_xld", "xg_moments"),
    "cv2humoments": ("xcv3_gray_hu1",), "humoments": ("xcv3_gray_hu1",),
    "cv2fastfeaturedetector": ("xcv2_fast_count",), "fastfeaturedetector": ("xcv2_fast_count",),
    "cv2agastcreate": ("xcv3_agast_count",), "agastcreate": ("xcv3_agast_count",),
    "cv2briskcreate": ("xcv3_brisk_count",), "briskcreate": ("xcv3_brisk_count",),
    "cv2siftcreate": ("xcv3_sift_count", "features_sift"), "siftcreate": ("xcv3_sift_count", "features_sift"),
    "cv2orbcreate": ("xcv_orb_count", "xsk_orb_count", "features_orb"), "orbcreate": ("xcv_orb_count", "xsk_orb_count", "features_orb"),
    "cv2createlinesegmentdetector": ("xcv3_lsd_count",), "createlinesegmentdetector": ("xcv3_lsd_count",),
    "cv2denoisetvl1": ("xcv3_denoise_tvl1", "sk_tv", "sk_tv_bregman"), "denoisetvl1": ("xcv3_denoise_tvl1", "sk_tv", "sk_tv_bregman"),
    "cv2detailenhance": ("xcv_detail_enhance", "xpil_detail"), "detailenhance": ("xcv_detail_enhance", "xpil_detail"),
    "cv2edgepreservingfilter": ("xcv_edge_preserving",), "edgepreservingfilter": ("xcv_edge_preserving",),
    "cv2pencilsketch": ("xcv_pencil_sketch",), "pencilsketch": ("xcv_pencil_sketch",),
    "cv2stylization": ("xcv_stylization",), "stylization": ("xcv_stylization",),
}

# OpenCV constants are useful variant evidence, not standalone operators.
# OpenCV の定数は単独の op ではなく、族内の変種を選ぶ証拠として扱う。
_API_FLAG_ALIASES = {
    "adaptivethreshgaussianc": ("cv_adaptive_gauss", "adaptive_gauss_thresh"),
    "adaptivethreshmeanc": ("cv_adaptive_mean",),
    "threshotsu": ("cv_otsu", "otsu", "sk_otsu", "binary_threshold", "bin_threshold"),
    "threshtrunc": ("cv_trunc",),
    "morphtophat": ("cv_tophat",), "morphblackhat": ("cv_blackhat",),
    "morphopen": ("cv_open",), "morphclose": ("cv_close",), "morphgradient": ("cv_gradient",),
    "tmccoeffnormed": ("ncc_locate", "scc_match", "correlation_score"),
    "inpaintns": ("xcv3_inpaint_ns",), "inpainttelea": ("xcv_inpaint", "xsk_inpaint"),
}
# Unprefixed API names are accepted only when their original spelling is a
# non-ordinary compound.  Keep the compact keys here because the lookup also
# accepts harmless punctuation and underscores around an identifier.
# 接頭辞なしで受けるのは、元の綴りが普通の単語でない複合名だけにする。
_API_COMPOUND_ALIASES = frozenset(
    key for key in _API_ALIASES
    if not key.startswith("cv2")
)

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
    # General measurement and imaging vocabulary; these are not benchmark-query phrases.
    # 特定の設問ではなく、計測・画像処理で一般的な語だけを英語術語へ橋渡しする。
    ("深度", "深度画像", "深度マップ", "depth", "depth map"),
    ("内部パラメータ", "カメラ内部パラメータ", "intrinsics", "camera intrinsics"),
    ("三次元", "3次元", "three dimensional", "3d"),
    ("点群", "ポイントクラウド", "point cloud", "pointcloud"),
    ("干渉計", "interferometer"), ("波面", "wavefront"), ("ツェルニケ", "Zernike"),
    ("フィッティング", "fitting", "fit"), ("多項式", "polynomial"),
    ("天体", "天体写真", "astronomy", "astronomical", "astro"),
    ("人工衛星", "satellite"),
    ("軌跡", "trail", "trails"), ("スタック", "stack", "stacking"),
    ("外れ値", "outlier", "outliers", "clipping", "clip"),
    ("異常検知", "異常", "anomaly detection", "anomaly"),
    ("画素レベル", "pixel level", "pixel"), ("評価", "evaluate", "evaluation"),
    ("成分", "component", "components"), ("分け", "分ける", "split", "separate"),
    ("拡散反射", "拡散", "diffuse reflection", "diffuse"),
    ("鏡面反射", "specular reflection", "specular"),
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


def _ja_query(query: str, tokenizer=None) -> tuple[str, list[str], set[str]]:
    """日本語の問い合わせから、依頼の言い回しを外した本文・橋渡しの英語の語・外す片仮名の切れ端を作る。"""
    if tokenizer is None:
        tokenizer = tokenize
    normalized = _norm(query)
    has_japanese_bridge = any(
        not word.isascii() and _fold(word) in _fold(normalized)
        for group in JA_TERMS for word in group
    )
    if not _KANA.search(normalized) and not has_japanese_bridge:
        return query, [], set()
    body = _JA_REQUEST.sub(" ", normalized)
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
                bridged.extend(tokenizer(w))
        for w in hits:
            drop |= set(tokenizer(w))
            if _KATAKANA_WORD.fullmatch(w) and len(w) >= 4:
                drop |= set(tokenizer(w))         # 片仮名の語の 2 文字の切れ端は使わない(英語の語で引く)
    return body, list(dict.fromkeys(bridged)), drop


def _api_family(query: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return ``(family, preferred_variants)`` for an explicit API spelling.

    The first tuple contains every indexed operator that performs the API's
    documented job; the second contains members selected by flags such as
    ``ADAPTIVE_THRESH_GAUSSIAN_C``.  Ordinary words still need the same
    prefix/camel-case guard as :func:`_api_alias`.
    明示的な API 名から「同じ働きの op の族」と「定数が選ぶ変種」を返す。
    普通の単語には従来どおり接頭辞または camelCase 複合名を要求する。
    """
    families: list[tuple[str, ...]] = []
    preferred: list[str] = []

    # A dotted cv/cv2 prefix is the unambiguous signal that an ordinary word
    # is meant as an OpenCV API name.  Match the identifier before tokenizing
    # so ``cv2.Canny`` and ``cv.threshold`` remain usable.
    for match in re.finditer(r"(?<![A-Za-z0-9_])cv(?:2)?\.([A-Za-z][A-Za-z0-9_]*)", query):
        alias = "cv2" + re.sub(r"[^a-z0-9]+", "", _fold(match.group(1)))
        family = _API_ALIASES.get(alias)
        if family is not None:
            families.append(family)

    # Without the prefix, require the original identifier to show a
    # camel-case compound.  Lowercasing first would make ordinary words such
    # as ``canny`` indistinguishable from API spellings.
    for identifier in re.findall(r"[A-Za-z][A-Za-z0-9_]*", query):
        if not re.search(r"[a-z][A-Z]", identifier):
            continue
        alias = re.sub(r"[^a-z0-9]+", "", _fold(identifier))
        family = _API_ALIASES.get(alias) if alias in _API_COMPOUND_ALIASES else None
        if family is not None:
            families.append(family)

    for identifier in re.findall(r"[A-Za-z][A-Za-z0-9_]*", query):
        flag = re.sub(r"[^a-z0-9]+", "", _fold(identifier))
        preferred.extend(_API_FLAG_ALIASES.get(flag, ()))

    family_out = tuple(dict.fromkeys(op for family in families for op in family))
    preferred_out = tuple(dict.fromkeys(preferred))
    if not family_out and preferred_out:
        family_out = preferred_out
    return family_out, preferred_out


def _api_alias(query: str) -> str | None:
    """Return a shipped operator for an explicit OpenCV/API spelling.

    API names are matched only against the vetted table; arbitrary identifiers
    still have to earn their rank from the search index.
    明示表にある API 名だけを解決し、任意の識別子は索引で順位を得る。
    """
    family, preferred = _api_family(query)
    return (preferred[0] if preferred else family[0]) if family else None


# Purpose words are deliberately small, reusable groups rather than entries
# for individual benchmark questions.  Their bonus is stronger than a word
# bridge but weaker than an exact op name, so ``detect`` can beat a generic
# bridge while an explicit API family remains context-ranked.
# 目的語は個別設問の表ではなく再利用できる小さな組にする。橋より強く、
# op 名の完全一致より弱い加点なので、検出などの目的が一般語橋に負けない。
_PURPOSE_GROUPS = (
    ("align", ("位置合わせ", "レジストレーション", "整列", "照合", "合わせる", "align", "alignment", "registration", "register")),
    ("detect", ("検出", "見つけ", "探す", "detect", "detection", "find")),
    ("remove", ("除去", "取り除", "除く", "消し", "remove", "denoise", "inpaint")),
    ("measure", ("測定", "計測", "測り", "measure", "measurement")),
    ("count", ("数え", "個数", "count", "number of")),
    ("transform", ("変換", "convert", "transform", "warp")),
    ("fit", ("当てはめ", "フィット", "fit", "fitting")),
    ("calibrate", ("校正", "較正", "calibrat")),
    ("estimate", ("推定", "求め", "estimate", "recover", "solve")),
    ("split", ("分ける", "分離", "split", "separate")),
)

_ACTION_PURPOSES = frozenset(("align", "detect", "remove", "count", "transform", "split"))
_METRIC_NAME = re.compile(
    r"(?:^|_)(?:error|metric|score|quality|similarity|mutual_information|"
    r"measure|measurement|residual|loss|rmse|mae|mse|correlation)(?:_|$)"
)
_METRIC_TEXT = re.compile(
    r"(?:\u6307\u6a19|\u985e\u4f3c\u5ea6|\u76f8\u4e92\u60c5\u5831\u91cf|\u504f\u5dee|\u5e73\u5766\u5ea6|"
    r"\u8a55\u4fa1|\u8ddd\u96e2|\u30b9\u30b3\u30a2|\u985e\u4f3c|metric|similarity|"
    r"mutual information|deviation|distance|score|quality|error|residual)", re.IGNORECASE
)


def _is_metric_operator(row: dict) -> bool:
    """Classify measurement/score operators from their reusable name shape.

    This deliberately uses suffix families rather than a list of operator names,
    so a newly added ``*_metric`` or ``*_error`` op receives the same ordering
    rule.  指標・誤差の名前の型だけで判定し、個別 op 名の表は持たない。
    """
    if _METRIC_NAME.search(_norm(str(row.get("n") or ""))):
        return True
    text = " ".join(str(x) for x in ((row.get("s") or {}).values()))
    text += " " + str(row.get("ja_index") or "")
    return bool(_METRIC_TEXT.search(text))


def _purpose_groups(query: str) -> tuple[str, ...]:
    """Find reusable purpose groups present in a query / 問いの目的語の組を拾う。"""
    q = _fold(_norm(query))
    return tuple(name for name, terms in _PURPOSE_GROUPS
                 if any(_fold(term) in q for term in terms))


def _row_purpose_groups(row: dict) -> set[str]:
    """Return purpose groups stated by an op's summaries and context / op の目的語を返す。

    The answer is kept in the row of the index: folding the text of every row again took 0.7 s of each question that names a purpose."""
    kept = row.get("_purpose_groups")
    if kept is not None:
        return kept
    text = " ".join(str(x) for x in ((row.get("s") or {}).values()))
    text += " " + str(row.get("ja_index") or "")
    text += " " + " ".join(str(x) for x in (row.get("t") or ()))
    text += " " + " ".join(str(x) for x in (row.get("te") or ()))
    folded = _fold(text)
    kept = row["_purpose_groups"] = {name for name, terms in _folded_purpose_groups() if any(term in folded for term in terms)}
    return kept


@functools.lru_cache(maxsize=1)
def _folded_purpose_groups() -> tuple:
    return tuple((name, tuple(_fold(term) for term in terms)) for name, terms in _PURPOSE_GROUPS)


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


_SEARCH_KANA = str.maketrans({
    **dict(zip("ぁぃぅぇぉっゃゅょゎゕゖ", "あいうえおつやゆよわかけ")),
    **dict(zip("ァィゥェォッャュョヮヵヶ", "アイウエオツヤユヨワカケ")),
    "ー": None,
})


def _search_norm(text: str) -> str:
    """Normalize Japanese length/small-kana spelling for both sides of search.

    This is orthographic normalization, not a vocabulary or synonym table:
    ``ー`` is omitted and small kana use their ordinary kana form.  The same
    function is called while indexing and querying.  索引と問い合わせの
    両方に同じ長音・小書き仮名の正規化をかけ、語彙表は持たない。
    """
    return _norm(text).translate(_SEARCH_KANA)


def tokenize(text: str) -> list[str]:
    """検索語に切る: ラテン文字は語(長い語は先頭 6 文字)、漢字・仮名・ハングルは 2 文字ずつ。"""
    t = _search_norm(text).replace("_", " ")
    out: list[str] = []
    for w in _LATIN.findall(t):
        if w.isdigit():
            continue
        out.append(w[:_STEM] if len(w) > _STEM else w)
    out.extend(w for w in _DEVANAGARI.findall(t) if w not in ("।", "॥") and w not in _HI_STOP)
    for rx in (_CJK, _HANGUL):
        for run in rx.findall(t):
            if len(run) == 1:
                out.append(run)
            else:
                out.extend(run[i:i + 2] for i in range(len(run) - 1))
    return out


def _legacy_tokenize(text: str) -> list[str]:
    """Tokenize the established general layer without spelling folding.

    既存の通常層の順位を保つため、正規化前の分割を使う。
    """
    t = _norm(text).replace("_", " ")
    out: list[str] = []
    for w in _LATIN.findall(t):
        if not w.isdigit():
            out.append(w[:_STEM] if len(w) > _STEM else w)
    out.extend(w for w in _DEVANAGARI.findall(t) if w not in ("।", "॥") and w not in _HI_STOP)
    for rx in (_CJK, _HANGUL):
        for run in rx.findall(t):
            if len(run) == 1:
                out.append(run)
            else:
                out.extend(run[i:i + 2] for i in range(len(run) - 1))
    return out


def _kana_head_query(query: str, tokens: list[str]) -> list[str]:
    """For a standalone kana word, keep only its word-head n-gram.

    A short interior kana fragment is not enough evidence for a Japanese query.
    The public tokenizer remains backward-compatible for mixed Japanese text;
    this guard applies the boundary rule where the query itself is one kana
    word.  単独のかな語では語頭だけを証拠にし、既存の混在文の分割契約は保つ。
    """
    if not re.fullmatch(r"[぀-ヿ\s]+", _norm(query)):
        return tokens
    runs = re.findall(r"[぀-ヿ]+", _norm(query))
    if not runs or any(len(run) < 4 for run in runs):
        return tokens
    return [run[:2] if len(run) > 1 else run for run in runs]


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
    if any(
        not word.isascii() and _fold(word) in _fold(q)
        for group in JA_TERMS for word in group
    ):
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
    marks = [c for c in set(t) if unicodedata.combining(c)]        # look at every character once, not at every place it stands
    if marks:
        t = t.translate(dict.fromkeys(map(ord, marks)))
    return t.replace("ß", "ss")


#: R087 SEARCH-PLAIN: weight of the words that the everyday-word table (``data/PLAIN_WORDS.json``) adds to a
#: query, relative to a word of the query itself.
_W_PLAIN = 1.0


def _plain_word_tokens(query: str, have: set, tokenizer=tokenize) -> list[str]:
    """R087 SEARCH-PLAIN: the search words of the technical terms that ``data/PLAIN_WORDS.json`` gives for the
    everyday words found in *query* (``ぼけた`` -> deblur, deconvolution ...), those already in *have* left out.

    The table holds words and short phrases, never whole questions; add to it without touching the code."""
    try:
        table = _load_json("PLAIN_WORDS.json")["entries"]
    except (FileNotFoundError, ValueError, KeyError):
        return []
    fq = _fold(query)
    out: list[str] = []
    for entry in table:
        if any(_fold(w) in fq for w in entry.get("plain", ())):
            for term in entry.get("terms", ()):
                for tok in tokenizer(term):
                    if tok not in have and tok not in out:
                        out.append(tok)
    return out


def _synonym_tokens(query: str, have: set, tokenizer=tokenize) -> list[str]:
    """問い合わせに含まれる言い換え表の語について、同じ組の他の語の検索語(既にあるものは除く)。"""
    fq = _fold(query)
    out: list[str] = []
    for group in SYNONYMS + HI_TERMS:
        if any(_fold(w) in fq for w in group):
            for w in group:
                for tok in tokenizer(w):
                    if tok not in have and tok not in out:
                        out.append(tok)
    return out


def _phrase_tokens(query: str, have: set, tokenizer=tokenize) -> list[str]:
    """Return full-weight tokens for a matched compound synonym.

    A compound such as ``light field`` should count as one semantic bridge,
    not merely as two weak words that lose to a longer summary.
    「light field」のような複合語は、長い要約に負けないよう通常の重みで橋渡しする。
    """
    fq = _fold(query)
    out: list[str] = []
    for group in SYNONYMS:
        if not any(" " in word and _fold(word) in fq for word in group):
            continue
        for word in group:
            if " " in word and _fold(word) in fq:
                continue
            for tok in tokenizer(word):
                if tok not in have and tok not in out:
                    out.append(tok)
    return out


def _phrase_parts(query: str, tokenizer=tokenize) -> set[str]:
    """Return component tokens replaced by a matched compound synonym.

    This prevents ``light`` + ``field`` from outranking the exact ``lightfield``
    metadata match merely because another summary happens to contain both words.
    複合語の構成片を置き換え、別の要約に同じ 2 語があるだけで上位になるのを防ぐ。
    """
    fq = _fold(query)
    parts: set[str] = set()
    for group in SYNONYMS:
        for word in group:
            if " " in word and _fold(word) in fq:
                parts.update(tokenizer(word))
    return parts


def _query_tokens(query: str, tokenizer=tokenize, plain_words: bool = True) -> tuple[list[str], list[str]]:
    """Build query tokens for one layer using its tokenizer; without *plain_words* the table of everyday words adds nothing.

    層ごとの tokenizer を使って検索語を組み立てる。
    """
    body, bridged, drop = _ja_query(query, tokenizer=tokenizer)
    q = [t for t in dict.fromkeys(tokenizer(body) + bridged) if t not in drop]
    q = _kana_head_query(query, q)
    if not q:
        q = list(dict.fromkeys(tokenizer(query)))
    phrase_parts = _phrase_parts(query, tokenizer=tokenizer)
    if phrase_parts:
        q = [token for token in q if token not in phrase_parts and token not in _COMPOUND_STOP]
    q.extend(_phrase_tokens(query, set(q), tokenizer=tokenizer))
    q = list(dict.fromkeys(q))
    plain = _plain_word_tokens(query, set(q), tokenizer=tokenizer) if plain_words else []
    if _W_PLAIN >= 1.0:
        q.extend(plain)
        plain = []
    return q, list(dict.fromkeys(_synonym_tokens(query, set(q), tokenizer=tokenizer) + plain))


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


def _row_terms(r: dict) -> tuple:
    """索引の 1 行の語と重み(全言語の表、日本語の説明を足した表)。 / Weighted words of one index row."""
    tf: Counter = Counter()
    for tok in _legacy_tokenize(r["n"]):
        tf[tok] += _W_NAME
    for tok in _legacy_tokenize(r.get("h") or ""):
        tf[tok] += _W_HALCON
    for tok in _legacy_tokenize(" ".join(x for x in (r.get("d"), r.get("c")) if x)):
        tf[tok] += _W_META
    for tok in _legacy_tokenize(" ".join(x for x in (r.get("i"), r.get("o")) if x)):
        tf[tok] += _W_IO
    for txt in (r.get("s") or {}).values():
        for tok in _legacy_tokenize(txt):
            tf[tok] += _W_SUMMARY
    for txt in list(r.get("t") or ()) + list(r.get("te") or ()):
        for tok in _legacy_tokenize(txt):
            tf[tok] += _W_CONTEXT
    for speed in r.get("speed_conditions") or ():
        summary = speed.get("summary") or ""
        texts = summary.values() if isinstance(summary, dict) else (summary,)
        for txt in texts:
            for tok in tokenize(str(txt)):
                tf[tok] += _W_CONTEXT
    ja_tf = tf.copy()
    for tok in _legacy_tokenize(r.get("ja_index") or ""):
        ja_tf[tok] += _W_SUMMARY
    return tf, ja_tf


def _merged_rows(every, rows, tables) -> dict:
    """統合で一覧から外れた旧名の行を、残した名前の行の別の説明として持つ。 / Keep the rows of merged spellings as further descriptions.

    点数は行ごとに旧名の語と長さで付け、残した名前は大きい方を取る(``_bm25_scores``)。平均の長さと件数には入れないので、
    ほかの行の点数は同じまま。
    Each is scored with its own words and length, and the operator that stayed takes the best score. They do not enter
    the averages and counts, so no other row gets another score.
    """
    from fullseye._name_upgrades import canonical

    place = {r["n"]: i for i, r in enumerate(rows) if r.get("d") == "2d"}
    out: dict = {field: [] for field in tables}
    for old in every:
        i = place.get(canonical(old["n"]))
        if i is None or old["n"] in place or old.get("d") != "2d":
            continue
        words = {"docs": _row_terms(old)[0], "ja_summary_docs": Counter(tokenize(old.get("ja_summary") or "")),
                 "ja_detail_docs": Counter(tokenize(old.get("ja_detail") or ""))}
        for field, df in tables.items():
            out[field].append((i, words[field], sum(words[field].values())))
            for tok in words[field]:
                df.setdefault(tok, 1)
    return out


def load_index(path: str | None = None, *, _legacy_spellings: bool = False) -> dict:
    """同梱の索引を読んで BM25 の表を組む(1 プロセスで 1 回)。

    無ければ ``FileNotFoundError`` —— 空の索引で「該当なし」を返すと、検索層が自分の
    範囲について嘘をつく(``docs/AI_RAG_GUIDE.md`` の教訓)。"""
    key = (path or "<package>", _legacy_spellings)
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
    from fullseye._name_upgrades import discovery_rows

    if not _legacy_spellings:
        rows = list(discovery_rows(rows, "n"))
    # 画面に見せる op は、問い全体がそう読める時だけ先頭に置く(fullseye_view_words)。その語(画像・窓・結果・picture)は
    # ほかの多くの問いの語でもあるので、順位の計算には入れない: ほかの問いの答えは、この op が無い時と同じ。
    import fullseye_view_words
    unranked = [r for r in rows if r["n"] in fullseye_view_words.NAMES]
    rows = [r for r in rows if r["n"] not in fullseye_view_words.NAMES]
    docs: list[Counter] = []
    ja_docs: list[Counter] = []
    ja_summary_docs: list[Counter] = []
    ja_detail_docs: list[Counter] = []
    ja_summary_df: Counter = Counter()
    ja_detail_df: Counter = Counter()
    df: Counter = Counter()
    for r in rows:
        tf, ja_tf = _row_terms(r)
        docs.append(tf)
        ja_docs.append(ja_tf)
        ja_summary_tf = Counter(tokenize(r.get("ja_summary") or ""))
        ja_detail_tf = Counter(tokenize(r.get("ja_detail") or ""))
        ja_summary_docs.append(ja_summary_tf)
        ja_detail_docs.append(ja_detail_tf)
        ja_summary_df.update(ja_summary_tf.keys())
        ja_detail_df.update(ja_detail_tf.keys())
        df.update(ja_tf.keys())
    lens = [sum(tf.values()) for tf in docs]
    avg = sum(lens) / len(lens)
    ja_summary_lens = [sum(x.values()) for x in ja_summary_docs]
    ja_detail_lens = [sum(x.values()) for x in ja_detail_docs]
    ja_summary_avg, ja_detail_avg = sum(ja_summary_lens) / len(rows), sum(ja_detail_lens) / len(rows)
    merged = {} if _legacy_spellings else _merged_rows(
        raw["ops"], rows, {"docs": df, "ja_summary_docs": ja_summary_df, "ja_detail_docs": ja_detail_df})
    # Keep the historical BM25 document length.  The detailed Japanese help is
    # an auxiliary retrieval field, not a reason to dilute the established
    # name/summary ranking for every Japanese query.
    ja_lens = lens
    n = len(rows)
    idf = {t: math.log(1.0 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
    ja_summary_idf = {t: math.log(1.0 + (n - c + 0.5) / (c + 0.5))
                      for t, c in ja_summary_df.items()}
    ja_detail_idf = {t: math.log(1.0 + (n - c + 0.5) / (c + 0.5))
                     for t, c in ja_detail_df.items()}
    names, aliases = _name_tables(rows + unranked)
    built = {"rows": rows + unranked, "merged": merged, "docs": docs, "lens": lens, "avg": avg, "idf": idf, "names": names,
             "ja_docs": ja_docs, "ja_lens": ja_lens,
             "ja_summary_docs": ja_summary_docs, "ja_summary_lens": ja_summary_lens,
             "ja_summary_avg": ja_summary_avg,
             "ja_summary_idf": ja_summary_idf,
             "ja_detail_docs": ja_detail_docs, "ja_detail_lens": ja_detail_lens,
             "ja_detail_avg": ja_detail_avg,
             "ja_detail_idf": ja_detail_idf,
             "aliases": aliases,
             # 同名の別ファミリーも検索するが件数は名前で数える。 / Search every family row and count unique names.
             # 統合した旧名も索引には残る。 / Merged spellings stay in the index and in its count.
             "n_ops": len({r["n"] for r in raw["ops"]}), "languages": raw.get("languages") or list(LANGS)}
    for _row in unranked:
        for field in ("docs", "ja_docs", "ja_summary_docs", "ja_detail_docs"):
            built[field].append(Counter())
        for field in ("lens", "ja_summary_lens", "ja_detail_lens"):          # ja_lens is the list "lens"
            built[field].append(0)
    _CACHE[key] = built
    return built


def _bm25_scores(docs: list[Counter], lens: list[int], avg: float, idf: dict,
                 q: list[str], extra: list[str] | tuple[str, ...] = (),
                 merged: list | tuple = ()) -> tuple[dict[int, float], Counter]:
    """Score one retrieval field with deterministic BM25.

    1 つの索引欄を既存の決定的な BM25 規則で採点する。``merged`` = 統合した旧名の行(``_merged_rows``)。
    """
    n_rows = len(docs)
    if merged:
        docs, lens = docs + [doc for _, doc, _ in merged], lens + [size for _, _, size in merged]
    scores: dict[int, float] = {}
    matched: Counter = Counter()
    avg = max(float(avg), 1e-12)
    for tok in q:
        w = idf.get(tok)
        if w is None:
            continue
        for i, tf in enumerate(docs):
            f = tf.get(tok)
            if f:
                scores[i] = scores.get(i, 0.0) + w * f * (_K1 + 1) / (
                    f + _K1 * (1 - _B + _B * lens[i] / avg))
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
    for at, (i, _, _) in enumerate(merged, n_rows):
        score, hits = scores.pop(at, 0.0), matched.pop(at, 0)
        if score * max(hits, 0.5) > scores.get(i, 0.0) * max(matched[i], 0.5):
            scores[i], matched[i] = score, hits
    return scores, matched


def _apply_search_boosts(scores: dict[int, float], matched: Counter, rows: list[dict], q: list[str],
                         query: str, purpose: set[str], exact: int | None,
                         api_family: tuple[tuple[str, ...], tuple[str, ...]]) -> None:
    """Apply ranking adjustments shared by both layers.

    通常層と日本語層に共通する順位補正を適用する。
    """
    for i in scores:
        scores[i] *= max(matched[i], 0.5) / max(len(q), 1)
    for i in scores:
        name_terms = [tok for tok in _legacy_tokenize(rows[i]["n"]) if tok not in _NAME_ORDER_STOP]
        pos = -1
        ordered = 0
        for term in name_terms:
            try:
                pos = q.index(term, pos + 1)
            except ValueError:
                break
            ordered += 1
        if ordered >= 2:
            scores[i] += 10.0 * (ordered - 1)
    if purpose:
        for i in scores:
            scores[i] += _W_PURPOSE * len(purpose & _row_purpose_groups(rows[i]))
    query_mentions_metric = bool(_METRIC_TEXT.search(query) or _METRIC_NAME.search(_norm(query)))
    action_intent = purpose & _ACTION_PURPOSES
    if action_intent and (query_mentions_metric or len(action_intent) >= 2):
        for i in scores:
            if _is_metric_operator(rows[i]) and matched[i] >= 2:
                scores[i] *= 0.75
    if exact is not None:
        scores[exact] = scores.get(exact, 0.0) + 1e6
    preferred = set(api_family[1])
    if exact is None and api_family[0]:
        for api_op in api_family[0]:
            api_i = next((i for i, row in enumerate(rows) if _norm(row["n"]) == _norm(api_op)), None)
            if api_i is not None:
                scores[api_i] = scores.get(api_i, 0.0) + _W_API_FAMILY
                if api_op in preferred:
                    scores[api_i] += _W_API_VARIANT


def _filtered_order(scores: dict[int, float], rows: list[dict], in_sort: str | None,
                    out_sort: str | None, dim: str | None) -> list[int]:
    """Return stable relevance order after public filters.

    公開の型・次元フィルタを適用した決定的な関連度順を返す。
    """
    return sorted(
        (i for i in scores
         if (not in_sort or normalize_data_kind(rows[i].get("i")) == in_sort)
         and (not out_sort or normalize_data_kind(rows[i].get("o")) == out_sort)
         and (not dim or rows[i].get("d") == dim)),
        key=lambda i: (-scores[i], rows[i]["n"], i),
    )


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
    from fullseye._name_upgrades import canonical, routes

    for old in routes():
        if (index := names.get(_norm(canonical(old)))) is not None:
            names.setdefault(_norm(old), index)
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
            return "next: fullseye-rag search %s --in-kind %s" % (
                json.dumps(query, ensure_ascii=False), target)
    if not alternatives:
        return "broaden the query or remove the filter; no indexed operator matched the query"
    parts = ["fullseye-rag search", json.dumps(query, ensure_ascii=False)]
    if in_sort:
        parts += ["--in-kind", in_sort]
    if out_sort:
        parts += ["--out-kind", out_sort]
    if dim:
        parts += ["--dim", dim]
    return "next: " + " ".join(parts)


def _everyday_rows(query: str, surface: str, lang: str, score: float) -> list[dict]:
    """"PNG を表示する" / "save the image": the function for the screen or a file, in the form of a result row.

    画像処理ではない問い(見せる・読む・保存する・窓を閉じる)は語の順位では当たらない。問い全体がそう読める時だけ、
    その関数を先頭に置く。ほかの問いの結果は変えない(:mod:`fullseye_view_words`)。
    """
    import fullseye_view_words
    return [{"name": row["name"], "dim": row["dim"], "category": row["category"], "in_sort": row["in_sort"], "out_sort": row["out_sort"],
             "halcon": None, "note": None, "summary": row["summary"], "score": score, "next_call": row["next_call"]}
            for row in fullseye_view_words.rows(query, "python" if surface not in ("mcp", "cli") else surface, lang)]


#: The ops of a recognised task that go in front of the ranking by words. Three, so that the ranking keeps places among the first five.
_TASK_ROWS = 3


def _tasks_first(query: str, hits: list, rows: list, ix: dict, *, known: bool, fits, functions: bool, lang: str,
                 surface: str) -> tuple[list, list]:
    """Put the operators of the task that *query* names (:mod:`fullseye.taskwords`) in front of *hits*.

    Returns the new *hits* and ``[(place, row)]`` for functions that are no operators. *known* = the query is already answered exactly
    (the name of an op, an OpenCV name, a question about windows): then nothing changes.
    作業として読めた問いだけ、その op を先頭に置く。読めない問い・名前そのものの問いは今までと同じ順。
    """
    from fullseye import taskwords
    if known:
        return hits, []
    own = taskwords.function_row(query.strip().removeprefix("fullseye.").removesuffix("()"), lang, surface) if functions else None
    if own is not None:
        return hits, [(0, own)]
    front, extra = [], []
    for name in taskwords.ops_for(query):
        if len(front) + len(extra) == _TASK_ROWS:
            break
        i = ix["names"].get(_norm(name))
        if i is not None and fits(i):
            front.append(i)
        elif i is None and functions:
            row = taskwords.function_row(name, lang, surface)
            if row is not None:
                extra.append((len(front) + len(extra), row))
    if not front:
        return hits, extra
    top = max(-hits[0][0] if hits else 0.0, 1.0)
    first = [(-(top + 0.001 * (len(front) - n)), rows[i]["n"], i) for n, i in enumerate(front)]
    return first + [hit for hit in hits if hit[2] not in set(front)], extra


#: An operator is named by the question's own words when its name and summary hold this share of what the words say ...
_NAMED_SHARE = 0.5
#: ... and this much in all (sum of the idf: two or three rare words). A question of one or two common words ("resize the image") is
#: covered by many operators and stays with the tables. Both values lie on a plateau (0.5 to 0.7, 15 to 20).
_NAMED_INFORMATION = 20.0


def _own_word_share(query_tokens: list, row: dict, idf: dict, lang: str) -> tuple[float, float]:
    """``(share, sum)`` of the idf of *query_tokens* that the name and the summaries of *row* hold. An unknown word counts as a rare one."""
    summaries = row.get("s") or {}
    text = set(tokenize(" ".join((row["n"].replace("_", " "), (row.get("ja_summary") or "") if lang == "ja" else "",
                                  summaries.get(lang) or "", summaries.get("en") or ""))))
    rare = max(idf.values())
    weights = [(t, idf.get(t, rare)) for t in query_tokens]
    held = sum(w for t, w in weights if t in text)
    return held / max(sum(w for _, w in weights), 1e-9), held


def _named_op_stays_first(query: str, own_hits: list, word_hits: list, hits: list, functions: list, rows: list, ix: dict,
                          lang: str) -> tuple[list, list]:
    """Keep the operator that the question's own words name in front of what the two tables of everyday words put there.

    The tables answer a question that shares no word with an operator. When a detailed question does ("moment-preserving threshold"),
    a table row for the general task ("threshold") used to push that operator back (1.3.5). The tables' answers follow it.
    日常の言葉の 2 つの表は、語が op と重ならない問いのための物。問いの語そのものが op を言い当てている時は、その op が先頭に残る。
    """
    if not own_hits or (hits is word_hits and not functions and word_hits[0][2] == own_hits[0][2]):
        return hits, functions
    first = own_hits[0][2]
    if hits and hits[0][2] == first and not (functions and functions[0][0] == 0):
        return hits, functions
    from fullseye import taskwords
    if rows[first]["n"] in taskwords.ops_for(query):                # the table knows this operator, too, and orders its own answers
        return hits, functions
    tokens = list(dict.fromkeys(tokenize(query)))
    share, held = _own_word_share(tokens, rows[first], ix["idf"], lang)
    if share < _NAMED_SHARE or held < _NAMED_INFORMATION:
        return hits, functions
    if hits and _own_word_share(tokens, rows[hits[0][2]], ix["idf"], lang)[0] > share:
        return hits, functions
    top = max(-hits[0][0] if hits else 0.0, 1.0) + 0.001
    return ([(-top, rows[first]["n"], first)] + [hit for hit in hits if hit[2] != first],
            [(place + 1, row) for place, row in functions])


#: MCP の道具: 見せる・読む・保存する問いの次の一手。表に無い名前("show 3d"・"show film" など)は、どれも見せる頼みなので fullseye_show。
_EVERYDAY_TOOLS = {"show_image": "fullseye_show", "show": "fullseye_show", "windows": "fullseye_windows", "read_image": "fullseye_load_image",
                   "write_image": "fullseye_windows"}


@_kind_keywords(in_sort="in_kind", out_sort="out_kind")
def search_ops(query: str, k: int | None = None, *, lang: str | None = None, in_kind: str | None = None,
               out_kind: str | None = None, dim: str | None = None, index_path: str | None = None,
               _rescue: bool = True, _surface: str = "python", _legacy_spellings: bool = False) -> dict:
    """``query``(:data:`LANGS` のどの言語でも)に合う op を順位つきで返す。

    Rank operators by purpose and optionally filter by input and output data kind.

    返り: ``{"query", "lang", "total", "ops": [{"name", "dim", "category", "in_kind", "out_kind",
    "halcon", "note", "summary", "score"}], "hint"}``。``summary`` は ``lang``(既定は問い合わせから
    推した言語)の要約、無ければ en → ja。``total`` は語が 1 つでも当たった op の数。

    >>> r = search_ops("remove noise", k=3)
    >>> [o["name"] for o in r["ops"]]                       # doctest: +SKIP
    """
    from fullseye._name_upgrades import alias_text, canonical, visible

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
        in_kind, out_kind = check_vocab(in_kind, "in_sort"), check_vocab(out_kind, "out_sort")
        dim = check_vocab(dim, "dim")
    except ValueError as exc:
        hint = str(exc)
        result = {"ok": False, "reason": "no matching operator", "query": query,
                  "lang": lang or detect_lang(query), "total": 0,
                  "n_ops_indexed": load_index(index_path)["n_ops"], "ops": [], "hint": hint,
                  "next_tool": "fullseye_find_ops"}
        return result
    ix = load_index(index_path, _legacy_spellings=_legacy_spellings)
    q, extra = _query_tokens(query)
    base_q, base_extra = _query_tokens(query, tokenizer=_legacy_tokenize)
    rows = ix["rows"]
    inferred_lang = detect_lang(query)
    ja_cjk_evidence = False
    if lang is None and inferred_lang == "zh":
        ja_hits = sum(sum(doc.get(token, 0) for token in q) for doc in ix["ja_summary_docs"])
        # R087 SEARCH-SPEED: the Chinese summaries are tokenized once per process, not once per row and query
        # word (that was two thirds of the time of a search with kanji); the counts are the same.
        zh_docs = ix.get("_zh_summary_counts")
        if zh_docs is None:
            zh_docs = [Counter(tokenize((row.get("s") or {}).get("zh", ""))) for row in rows]
            ix["_zh_summary_counts"] = zh_docs
        zh_hits = sum(sum(doc.get(token, 0) for token in q) for doc in zh_docs)
        # Kanji-only Japanese cannot be separated from Chinese by character
        # class; choose the side whose generated language fields contain more
        # evidence.  Explicit ``lang="zh"`` remains Chinese-only.
        ja_cjk_evidence = ja_hits > zh_hits
    use_ja_index = (lang == "ja" or
                    (lang is None and (inferred_lang == "ja" or ja_cjk_evidence)))
    key = _norm(query.strip()).replace(" ", "_")
    alias = key if _legacy_spellings else canonical(key)
    migrated = ix["names"].get(alias) if alias != key else None
    if migrated is not None and not _filtered_order({migrated: 1.0}, rows, in_kind, out_kind, dim):
        migrated = None
    exact = migrated if migrated is not None else ix["names"].get(key)
    if exact is None:
        exact = ix.get("aliases", {}).get(key)                         # 次に、apply が走らせる別名先
    api_family, preferred = _api_family(query)
    purpose = set(_purpose_groups(query))
    def ranked(q, extra, base_q, base_extra):
        base_scores, base_matched = _bm25_scores(ix["docs"], ix["lens"], ix["avg"], ix["idf"], base_q, base_extra,
                                                 ix["merged"].get("docs", ()))
        _apply_search_boosts(base_scores, base_matched, rows, base_q, query, purpose, exact, (api_family, preferred))
        base_order = _filtered_order(base_scores, rows, in_kind, out_kind, dim)
        if use_ja_index:
            # Japanese queries always consult both layers.  Summary/detail are
            # independent BM25 fields; the short summary has a stable, general
            # weight instead of relying on per-operator vocabulary exceptions.
            # 日本語の問いでは通常層と補助層を常に引き、要約を重くして融合する。
            # Keep the ordinary score as the prior in the auxiliary layer.  This
            # lets Japanese evidence add candidates without discarding strong
            # name/type/purpose evidence that both layers already share.
            ja_scores: dict[int, float] = dict(base_scores)
            ja_matched: Counter = Counter(base_matched)
            for field, weight in (("ja_summary", _W_JA_SUMMARY), ("ja_detail", 1.0)):
                part, field_matched = _bm25_scores(
                    ix[field + "_docs"], ix[field + "_lens"], ix[field + "_avg"],
                    ix[field + "_idf"], q, extra, ix["merged"].get(field + "_docs", ()))
                for i, value in part.items():
                    coverage = max(field_matched[i], 0.5) / max(len(q), 1)
                    ja_scores[i] = ja_scores.get(i, 0.0) + weight * value * coverage
                    ja_matched[i] += field_matched[i]
            ja_order = _filtered_order(ja_scores, rows, in_kind, out_kind, dim)
            fused: dict[int, float] = {}
            for rank, i in enumerate(base_order, 1):
                fused[i] = fused.get(i, 0.0) + _RRF_BASE_WEIGHT / (_RRF_K + rank)
            for rank, i in enumerate(ja_order, 1):
                fused[i] = fused.get(i, 0.0) + 1.0 / (_RRF_K + rank)
            return sorted((-score, rows[i]["n"], i) for i, score in fused.items())
        return [(-base_scores[i], rows[i]["n"], i) for i in base_order]

    hits = ranked(q, extra, base_q, base_extra)
    show = lang or _pick_lang(query, q, [rows[i] for _, _, i in hits[:10]])
    everyday = [] if in_kind or out_kind or dim else _everyday_rows(query, _surface, show, 1.0)
    own_q, own_extra = _query_tokens(query, plain_words=False)
    own_hits = hits if own_q == q and own_extra == extra else ranked(
        own_q, own_extra, *_query_tokens(query, tokenizer=_legacy_tokenize, plain_words=False))
    word_hits = hits
    hits, functions = _tasks_first(query, hits, rows, ix, known=exact is not None or bool(api_family) or bool(everyday),
                                   fits=lambda i: bool(_filtered_order({i: 1.0}, rows, in_kind, out_kind, dim)),
                                   functions=not (in_kind or out_kind or dim), lang=show, surface=_surface)
    if not functions or functions[0][1]["name"].casefold() != key:
        hits, functions = _named_op_stays_first(query, own_hits, word_hits, hits, functions, rows, ix, show)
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
               "in_sort": normalize_data_kind(r.get("i")), "out_sort": normalize_data_kind(r.get("o")), "halcon": r.get("h"),
               "note": r.get("p"), "summary": summary,
               "score": round(-neg, 3)}
        if r.get("speed_conditions"):
            row["speed_conditions"] = r["speed_conditions"]
        ctx = (r.get("t") if show == "ja" else (r.get("te") or r.get("t"))) or ()
        if ctx:                                                        # 人が書いた文脈(どの場面で使う op か)
            row["contexts"] = [str(ctx[0])[:160]]
        same = [name for name in groups.get(ident, ()) if name != r["n"] and visible(name)]
        if same:
            row["same_as"] = same
        if r.get("d") == "2d" and (label := alias_text(r["n"], query=query)):
            row["alias_note"] = label
        out.append(row)
        if len(out) == k:
            break
    best_score = out[0]["score"] if out else 1.0
    try:
        probes = _probe_map()
    except (FileNotFoundError, ValueError):
        probes = {}
    from api import _operator_dependency_hint
    from lazy_optional import _availability_for_search

    available = _availability_for_search()
    hint = None
    for place, row in functions:                    # functions for a whole task are no operators: they have no row in the index
        out.insert(min(place, len(out)), dict(row, score=best_score))
    out = out[:k]
    if everyday:
        everyday = [dict(row, score=best_score) for row in everyday]
        first = {row["name"] for row in everyday}
        total_everyday = len(first - {rows[i]["n"] for _, _, i in hits})
        out = (everyday + [r for r in out if r["name"] not in first])[:k]
    else:
        total_everyday = 0
    for index, row in enumerate(out):
        operator_row = "next_call" not in row
        if operator_row:
            out[index] = row = _with_probe(row, probes)
        if (unavailable := _operator_dependency_hint(row["name"], available=available)) is not None:
            row.update(unavailable=unavailable, next_call=unavailable)
        elif operator_row:
            row["next_call"] = _next_call_skeleton(row, surface=_surface)
    if everyday:
        hint = "next: " + out[0]["next_call"] if _surface == "cli" else out[0]["next_call"]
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
                ("語は当たったが絞り込み(in_kind / out_kind / dim)で 0 件"
                 if ui_lang == "ja" else
                 "Terms matched, but the in_kind / out_kind / dim filters left no results."))
        if known and (in_kind or out_kind or dim):
            broad = search_ops(query, 3, lang=lang, index_path=index_path)
            alternatives = [{key: row.get(key) for key in ("name", "in_sort", "out_sort")}
                            for row in broad["ops"]]
            if in_kind:
                targets = list(dict.fromkeys(row["in_sort"] for row in alternatives
                                             if row.get("in_sort") not in (None, "any", in_kind)
                                             and "×" not in str(row.get("in_sort"))))
                for target in targets:
                    route = plan(in_kind, target, constraints={"k": 3, "max_depth": 4,
                                                               "max_expansions": 2000},
                                 _validate_vocab=False)
                    if route["ok"]:
                        plans = [candidate for candidate in route["plans"]
                                 if not any(_operator_dependency_hint(name, available=available)
                                            for name in candidate.get("ops", ()))]
                        if not plans:
                            continue
                        # Prefer the explicit RGB-to-gray converter for this
                        # colour conversion; generic channel access is a less
                        # informative rescue path. / 色変換では明示的な RGB→gray を優先し、
                        # 汎用チャンネル取得より利用者に伝わる経路を返す。
                        preferred = next((candidate for candidate in plans
                                          if "rgb1_to_gray" in candidate.get("ops", ())), None)
                        stages = (preferred or plans[0])["dag"]["stages"]
                        conversion_paths.append({"from": in_kind, "to": target,
                                                 "ops": [stage["op"] for stage in stages]})
                    if len(conversion_paths) == 2:
                        break
        if _rescue:
            fq = _fold(query)
            for triggers, replacements in _BUSINESS_RETRIES:
                if any(_fold(term) in fq for term in triggers):
                    retry_queries.extend(replacements)
            typed = " ".join(x for x in (_SORT_RETRY_TERMS.get(in_kind or ""),
                                           _SORT_RETRY_TERMS.get(out_kind or "")) if x)
            if typed:
                retry_queries.append((query + " " + typed).strip())
            retry_queries = list(dict.fromkeys(q for q in retry_queries if _fold(q) != fq))[:6]
            seen = set()
            for retry in retry_queries:
                rr = search_ops(retry, k, lang=lang, in_kind=in_kind, out_kind=out_kind,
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
    if everyday:
        hint_value = hint
    elif shown_ops and shown_ops[0].get("unavailable"):
        hint_value = shown_ops[0]["unavailable"]
    elif _surface == "mcp":
        hint_value = hint or "call fullseye_plan with the selected input and output data kinds"
    elif _surface == "cli":
        hint_value = _cli_search_hint(query, shown_ops, in_sort=in_kind, out_sort=out_kind, dim=dim,
                                      alternatives=alternatives)
    elif shown_ops:
        hint_value = shown_ops[0].get("next_call", "use the selected Python call")
    else:
        hint_value = hint or "use another query or filter"
    result = {"ok": bool(out or retry_ops),
             "reason": ("operators found" if out else
                        "operators found by deterministic retry" if retry_ops else "no matching operator"),
             "query": query, "lang": show, "total": len(hits) + total_everyday + len(functions), "n_ops_indexed": ix["n_ops"],
            "ops": [_with_kind_keys(row) for row in out] if _surface == "python" else out, "hint": hint_value}
    # 1.2.5 compatibility: the key is present on every surface / 1.2.5 互換: 鍵はどの面にも残す。
    result["next_tool"] = ("fullseye_plan" if (out or retry_ops) else "fullseye_find_ops") if not everyday else _EVERYDAY_TOOLS.get(everyday[0]["name"], "fullseye_show")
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


@_kind_keywords(start_sort="start_kind", goal_sort="goal_kind")
def plan_chain(query: str, start_kind: str, goal_kind: str, k: int = 5, max_depth: int = 4,
               *, lang: str | None = None, index_path: str | None = None) -> dict:
    """Backward-compatible view of :func:`plan` over executable hyperedges."""
    if not isinstance(start_kind, str) or not start_kind or not isinstance(goal_kind, str) or not goal_kind:
        raise ValueError("plan_chain: start_sort and goal_sort must be non-empty strings")
    if not isinstance(max_depth, int) or not 1 <= max_depth <= 16:
        raise ValueError("plan_chain: max_depth must be in 1..16")
    if not isinstance(k, int) or not 1 <= k <= 100:
        raise ValueError("plan_chain: k must be in 1..100")
    # Legacy retrieval surface historically covered the full knowledge ledger.
    # The new plan() API defaults to executable_only=True.
    try:
        r = plan(start_kind, goal_kind, constraints={"query": query, "k": k, "max_depth": max_depth,
                                                      "executable_only": False})
    except ValueError as exc:
        return {"query": query, "start_sort": start_kind, "goal_sort": goal_kind,
                "found": False, "break_at": [start_kind, goal_kind],
                "reason": "unknown sort", "hint": str(exc)}
    if not r["ok"]:
        return {"query": query, "start_sort": _sort(start_kind), "goal_sort": _sort(goal_kind),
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
    return {"query": query, "start_sort": _sort(start_kind), "goal_sort": _sort(goal_kind), "found": True,
            "depth": len(ops), "stages": stages, "plans": r["plans"]}


_SOUND_EXAMPLE = {"name": "machine_sound_changes", "runner": "python",
                  "path": "examples/machine_sound_changes.py"}
_SOUND_EXAMPLE_TOPICS = {
    "compare_recordings": ({"compare", "machine", "sound"}, {"compare", "calibrated", "recordings"},
                           {"compare", "machine", "recordings"}),
    "measure_leak": ({"air", "leak"}, {"leak", "interval"}, {"pneumatic", "hiss", "begin", "end"}),
}


def _sound_examples(query: str) -> list[dict]:
    """Find the sound example by function, script, or task. / 関数名・スクリプト名・目的で音の実例を探す。"""
    words = set(re.findall(r"\w+", query.lower()))
    return [dict(_SOUND_EXAMPLE, function=name) for name, topics in _SOUND_EXAMPLE_TOPICS.items()
            if words & {name, _SOUND_EXAMPLE["name"]} or any(topic <= words for topic in topics)]


_EXTRA_MCP_USAGE = {
    "calibrate_sound_pressure": "Pass the measurement, then the calibrator tone: same sample units, rate and gain. Output in Pa.\n"
                                "tone_rms_interval: nominal 95% RMS range. fit_uncertainty_db: much wider fit allowance.",
    "read_wav_channels": "The output table gives rate in Hz, time_origin in seconds for the first selected frame, "
                         "and recording_duration in seconds for the whole recording. Channel samples are in FS.",
    "section_wall_thickness": "On sharp-cornered shapes even tiny noise (0.002 mm or less) can widen the interval of the "
                              "minimum down to 0. The maximum hardly changes.",
    "bent_sheet": "Round bends only. With noise of 0.01 mm or more the developed length is declined more often.",
    "table_field_signal": "Pass the read_wav_channels table (previous stage or its value_handle) and set "
                          "params.key to the channel name. This also works for channels beyond the preview.",
}


def op_cards(names: list[str], budget_tokens: int = 500, *, lang: str = "en") -> dict:
    """Return complete short cards, with summaries in the requested language when available.

    指定言語に訳があれば使う。予算内に収まるカードだけ返す。
    """
    from fullseye._name_upgrades import alias_text, source_name

    if not isinstance(names, list) or not names or not all(isinstance(n, str) and n for n in names):
        raise ValueError("op_cards: names must be a non-empty list of strings")
    if not isinstance(budget_tokens, int) or budget_tokens < 1:
        raise ValueError("op_cards: budget_tokens must be a positive int")
    if lang not in LANGS:
        raise ValueError("op_cards: unsupported language %r" % lang)
    summaries = {}
    if lang != "en":
        sources = {source_name(name) for name in names}
        summaries = {(r["n"], r.get("i"), r.get("o")): (
            r.get("ja_summary") if lang == "ja" else (r.get("s") or {}).get(lang))
                     for r in _load_data(PKG_SEARCH)["ops"] if r["n"] in sources}
    table: dict[str, list[dict]] = {}
    for row in _load_data(PKG_CARDS)["ops"]:
        table.setdefault(row["name"], []).append(row)
    for name in names:
        source = source_name(name)
        if name != source and source in table:
            # 呼び方も、聞かれた名前で書く。 / The call is written with the name that was asked for.
            table[name] = [dict(row, name=name, **({"call": row["call"].replace(repr(source), repr(name))} if row.get("call") else {}))
                           for row in table[source]]
    if "compare_recordings" in names:
        table["compare_recordings"] = [{"name": "compare_recordings", "in_sort": "signal", "out_sort": "table"}]
    try:
        from param_specs import _mcp_physical_param_specs
        physical = _mcp_physical_param_specs()
    except (ImportError, KeyError):
        physical = {}
    cards, missing, omitted, examples = [], [], [], []
    for n_name, name in enumerate(names):
        variants = table.get(name)
        is_sound_example = name in {*_SOUND_EXAMPLE_TOPICS, _SOUND_EXAMPLE["name"]}
        if is_sound_example:
            examples.extend(example for example in _sound_examples(name) if example not in examples)
        if variants is None:
            if is_sound_example:
                continue
            missing.append({"name":name,"reason":"unknown_op",
                            "near":near_names(name, table)})
            continue
        for variant_index, source_card in enumerate(variants):
            card=dict(source_card)
            translated = summaries.get((source_name(name), card.get("in_sort"), card.get("out_sort")))
            if translated:
                card["summary"] = translated[:220]
            if label := alias_text(name):
                card["alias_note"] = label
            edge = _graph_edge_for_variant(name, card.get("in_sort"), card.get("out_sort"))
            # ★2026-11-13(報告 5): executable は「Python の関数として呼べるか」で、MCP で走るかと食い違っていた
            #   (true のカードの op を pipeline に渡すと not_executable_in_mcp)。executable = MCP で走るか、
            #   以前の意味は python_executable に残す。型の違う graph edge は混ぜない。
            edge = edge or {}
            executor = edge.get("executor") or {}
            parameters = edge.get("parameter_schema", [])
            if executor.get("kind") == "registry":
                # Registry knobs take normalized numbers. / registry のノブには正規化した数を渡す。
                parameters = [{"name": key, "type": "number", "kind": "number", "required": False,
                               "range": row["normalized"], "unit": "dimensionless", "default": 0.5}
                              for key, row in edge.get("parameters", {}).items() if row.get("used")]
            card.update({"inputs": edge.get("inputs", [card.get("in_sort")]),
                         "output": edge.get("output") or card.get("out_sort"),
                         "executable":bool(edge.get("verified_executable")),
                         "python_executable":bool(edge.get("executable")),
                         "executable_reason":edge.get("executable_reason"),
                         "parameters":parameters})
            usage = edge.get("mcp_usage") or _EXTRA_MCP_USAGE.get(name)
            if usage:
                card["mcp_usage"] = usage
            if not edge.get("verified_executable"):
                info = mcp_unavailable(name, in_kind=card.get("in_sort"),
                                       out_kind=card.get("out_sort")) or {}
                card["mcp_unavailable"] = {k: info.get(k) for k in ("reason", "why")}
            if name in physical:
                card["named_physical_parameters"] = physical[name]
            if executor.get("kind") == "python":
                if len(edge.get("inputs", [])) > 1 and executor.get("data_names"):
                    card["input_names"] = executor["data_names"]
                card["python_call"]="%s.%s(%s)"%(executor["module"],executor["callable"],
                    ", ".join(edge.get("inputs",[])+[p["name"]+"=..." for p in edge.get("parameter_schema",[])]))
            if name == "compare_recordings":
                from acoustics import _RECORDING_COMPARISON_GUIDANCE

                card.pop("mcp_unavailable", None)
                card.update(inputs=["signal", "signal"], python_executable=True,
                            executable_reason="dedicated_mcp_tool", mcp_tool="fullseye_compare_recordings",
                            mcp_profile="full",
                            mcp_usage="Pass two calibrated mono signal handles in Pa and the band edges in Hz. "
                            "Read the signed detection limits for each band. " + _RECORDING_COMPARISON_GUIDANCE)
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
                # 上限で落とした名前(この変種と、まだ見ていない残り)も missing に書く(黙って切り詰めない)
                remaining = [(x, j) for x in names[n_name:] if x in table
                             for j in range(len(table[x]))]
                omitted = [x for x, _ in remaining]
                missing += [{"name": x, "reason": "budget_tokens",
                             "card_tokens": card["tokens"] if x == name and j == variant_index else None}
                            for x, j in remaining]
                missing += [{"name": x, "reason": "unknown_op", "near": near_names(x, table)}
                            for x in names[n_name:] if x not in table]
                break
            cards.append(card)
        if omitted:
            break
    actual_tokens=(math.ceil(len(json.dumps(cards,ensure_ascii=False,separators=(",",":")))/4)
                   if cards else 0)
    return {"cards": cards, "used_tokens": actual_tokens, "budget_tokens": budget_tokens,
            "truncated": bool(omitted), "omitted_for_budget": omitted, "missing": missing,
            **({"examples": examples} if examples else {})}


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
        if o.get("alias_note"):
            lines.append("    " + o["alias_note"])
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
            if any(label in message for label in ("unknown sort", "unknown data kind", "unknown dim", "unknown category")):
                self.exit(2, "%s: error: %s\n" % (self.prog, message))
            super().error(message)

    ap = _VocabularyArgumentParser(prog="fullseye-rag search",
                                 description="Find Fullseye operators by what they do (ja/en/zh/tw/ko/de/hi).")
    ap.add_argument("query", nargs="+", help="what you want to do, in any supported language")
    ap.add_argument("-k", type=positive_k, default=None, help="how many diverse rows (must be at least 1)")
    ap.add_argument("--lang", choices=LANGS, default=None, help="summary language (default: from the query)")
    choices = ", ".join(sorted(known_data_kinds() | {"any"}))
    _add_kind_flag(ap, "--in-sort", "--in-kind", value_type=_vocab_arg("in_kind"),
                   legacy_type=_vocab_arg("in_sort"), old_prefixes=("--i", "--in", "--in-"),
                   help_text="input data kind (choices: %s)" % choices)
    _add_kind_flag(ap, "--out-sort", "--out-kind", value_type=_vocab_arg("out_kind"),
                   legacy_type=_vocab_arg("out_sort"), old_prefixes=("--o", "--out", "--out-"),
                   help_text="output data kind (choices: %s)" % choices)
    ap.add_argument("--dim", type=_vocab_arg("dim"), default=None,
                     help="family (choices: %s)" % ", ".join(sorted(known_dims())))
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    a = ap.parse_args(argv)
    _resolve_kind_flag(ap, a, "--in-sort", "--in-kind")
    _resolve_kind_flag(ap, a, "--out-sort", "--out-kind")
    res = search_ops(" ".join(a.query), a.k, lang=a.lang, in_kind=a.in_kind, out_kind=a.out_kind, dim=a.dim,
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


sort_guide = _deprecated_name(data_kind_guide, "sort_guide")
normalize_sort = _deprecated_name(normalize_data_kind, "normalize_sort")
sort_aliases = _deprecated_name(data_kind_aliases, "sort_aliases")
known_sorts = _deprecated_name(known_data_kinds, "known_sorts")


if __name__ == "__main__":
    raise SystemExit(main())
