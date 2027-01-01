# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""fullseye の MCP(Model Context Protocol)サーバ —— stdio / JSON-RPC 2.0。

器は llmesh の ``llmesh/mcp/stdio_server.py`` から借りた(Content-Length フレーミング、
``initialize`` / ``tools/list`` / ``tools/call``、protocol ``2025-06-18``)。
中身は :mod:`fullseye.mcp.catalog`(op と知識層)、:mod:`fullseye.mcp.handles`
(画像のハンドルとサンドボックス)、:mod:`fullseye.mcp.diagnose`(自己診断と対比図)。

設計の柱(2026-09-15、RAD と TRIZ の結果):
- **918 op を 918 個の tool にしない。** op はデータで、tool は検索・引き当て・読み込み・
  実行・観察の 7 つだけ(TheMCPCompany: 18,000 tool は retrieval 無しでは使えない)。
- **fail-closed。** 未知の tool / method / op 名 / ハンドル / 根の外のパス / 型違い /
  範囲外 / 余計なキー / **in_sort の不一致**はすべて理由つきで拒否する。近い名前に
  黙って倒さない(Function Hijacking への構造的な緩和でもある)。
- **黙って劣化しない。** 既定は strict(``on_error="raise"``)。``allow_degraded`` を
  明示したときだけ fail-soft を許し、**劣化台帳を必ず結果に載せる**(空でも ``[]``)。
  ``structuredContent`` が上限を超えたら落とすが、落としたことを本文と ``_meta`` に書く。
- **画像は在らず、必要なときだけ在る。** 返り値は数値 + 判定(必ず併記)。判定が ok で
  ないときだけ入出力対比の小図を ``resource_link`` で**自動昇格**する(TRIZ 時間分離 /
  #22 災い転じて福)。``vision`` で強制も抑止もできる。
- **stdout はプロトコル専用。** ログ・監査は stderr。
"""
from __future__ import annotations

import contextlib
import difflib
import json
import math
import os
import pathlib
import queue
import re
import sys
import threading
import time
import warnings
from contextvars import ContextVar
from typing import Any

import numpy as np
import operator_options
from objruns import _integral_labels

from json_safety import MAX_JSON_DEPTH, _json_depth as json_depth, reject_duplicate_keys
from _data_kind import _AliasConflict, _kind_keywords
import fullseye_time
import fullseye_view_kinds
from fssystem import MAX_PROGRAM_STAGES, get_system, pipeline_stage_limit_message

from .catalog import Catalog, CatalogError, SOURCES
from ._data_kinds import (DATA_KIND_KEYS_META, attach_notices, normalize_arguments,
                          note_legacy, publish_kind_keys, schema_with_legacy_names)
from .diagnose import side_by_side, stats_of, verdict_of
from . import files
from .handles import IMAGE_EXT, PREFIX, HandleError, HandleStore, safe_exception_detail, value_nbytes
from . import tables
from fullseye.opsearch import TEMPLATE_REQUIRED_OPS

#: Supported revisions live here so discovery, rejection, and legacy negotiation
#: cannot drift / 対応版はここだけに置き、発見・拒否・旧版交渉の食い違いを防ぐ。
MODERN_VERSIONS = ("2026-07-28",)
LEGACY_VERSIONS = ("2025-06-18", "2025-11-25")
#: Backward-compatible name used by the demo and downstream imports.  It means
#: the newest initialize-era revision / demo と外部 import 用の旧名。initialize 世代の最新版。
PROTOCOL_VERSION = LEGACY_VERSIONS[-1]
PROTOCOL_VERSION_META = "io.modelcontextprotocol/protocolVersion"
CLIENT_CAPABILITIES_META = "io.modelcontextprotocol/clientCapabilities"
CLIENT_INFO_META = "io.modelcontextprotocol/clientInfo"
LOG_LEVEL_META = "io.modelcontextprotocol/logLevel"
SERVER_INFO_META = "io.modelcontextprotocol/serverInfo"
DISCOVERY_TTL_MS = 300_000
CACHE_SCOPE = "public"
SERVER_NAME = "fullseye"
#: llmesh/mcp/validator.py の ``_MAX_RAW_BYTES`` と同じ。超えたら typed tree を落とす。
MAX_STRUCTURED_BYTES = int(get_system("mcp_response_budget"))   # import 時の既定(schema の説明用)


def _response_budget(value=None) -> int:
    """structuredContent の上限(byte)。*value* が None なら**呼ぶたびに** fssystem の
    ``mcp_response_budget`` を読む。

    ★2026-11-05(敵対的検証 第 2 巡 T4): 以前は import 時に 1 回だけ定数にして既定引数へ焼いていたので、
    ``with fssystem.system(mcp_response_budget=16000)`` が MCP の応答に効かなかった(40 kB を返した)。"""
    return int(get_system("mcp_response_budget")) if value is None else int(value)


def _normalize_pipeline_ref(ref):
    """Canonicalize a ``have:<data_kind>`` reference / ``have`` 参照を正規化する。"""
    if isinstance(ref, str) and ref.startswith("have:"):
        from fullseye.opsearch import normalize_data_kind
        return "have:%s" % normalize_data_kind(ref.split(":", 1)[1])
    return ref


def _estimated_json_bytes(value, sort, *, readable=False) -> int | None:
    """Return a JSON-size upper bound without materialising a Python list.

    符号化形式の値・区切り・shape・封筒を数える / Count values, separators,
    shape, and envelope for each encoding.  The result is at least the byte
    length of the supported compact JSON representation.
    """
    if not isinstance(value, np.ndarray):
        return None

    def envelope_bytes(payload, *, nonfinite=False):
        import fullseye.jsonio as _jsonio

        env = {"fullseye_sort": sort, "version": _jsonio.VERSION, "payload": payload}
        if nonfinite:
            env["nonfinite"] = True
        return len(json.dumps(env, ensure_ascii=False).encode("utf-8"))

    def nested_list_bytes(shape, scalar_bytes):
        # ``ndarray.tolist()`` nests one JSON list per non-empty prefix.
        nodes = 1
        structural = 0
        for size in shape:
            structural += 2 * nodes                              # [ and ]
            structural += 2 * nodes * max(0, int(size) - 1)     # ", "
            nodes *= int(size)
            if nodes == 0:
                break
        return structural + scalar_bytes

    n = int(value.size)
    if sort in ("region", "mask"):
        flat = value.reshape(-1) > 0.5
        if n:
            changes = np.flatnonzero(flat[1:] != flat[:-1]) + 1
            runs = np.diff(np.concatenate(([0], changes, [n])))
            run_count = int(runs.size) + int(bool(flat[0]))
            digit_bytes = sum(len(str(int(run))) for run in runs)
            if flat[0]:
                digit_bytes += 1                                # leading zero run
            runs_bytes = 2 + digit_bytes + 2 * max(0, run_count - 1)
        else:
            runs_bytes = 2                                      # []
        payload = {"encoding": "rle", "shape": list(value.shape), "runs": None}
        return envelope_bytes(payload) - 4 + runs_bytes

    kind = value.dtype.kind
    if kind not in "biuf":
        return None
    nonfinite = kind == "f" and not np.isfinite(value).all()
    use_list = readable and not nonfinite
    if use_list:
        if kind == "b":
            true_count = int(np.count_nonzero(value))
            scalar_bytes = 4 * true_count + 5 * (n - true_count)
        elif kind in "iu":
            scalar_bytes = sum(len(str(int(item))) for item in value.flat)
        else:
            scalar_bytes = sum(len(repr(float(item))) for item in value.flat)
        data_bytes = nested_list_bytes(value.shape, scalar_bytes)
        payload = {"encoding": "list", "dtype": str(value.dtype),
                   "shape": list(value.shape), "data": None}
        return envelope_bytes(payload) - 4 + data_bytes

    raw_bytes = n if kind == "b" else 8 * n
    data_chars = 4 * ((raw_bytes + 2) // 3)
    encoding = {"b": "b64u8", "i": "b64i64", "u": "b64i64", "f": "b64f64"}[kind]
    payload = {"encoding": encoding, "dtype": str(value.dtype),
               "shape": list(value.shape), "data": ""}
    return envelope_bytes(payload, nonfinite=nonfinite) + data_chars

def _execution_policy() -> dict:
    return {"status":"declared_not_applied"}
#: 検索 1 回で返す上限。文脈経済のため(MCP-Universe: 歩数とともに入力が急増)。
MAX_SEARCH_LIMIT = 100
VISION = ("auto", "none", "thumb")

# --------------------------------------------------------------------------- #
# tool の宣言(入力スキーマは additionalProperties: false で余計なキーを拒む)     #
# --------------------------------------------------------------------------- #
_DATA_KIND_DESC = "Data kind / データ種 (image / region / points / volume …)"
_HANDLE = {"type": "string", "maxLength": 120, "description": "fullseye://img/<16 hex>、または window:<名前>(その窓の絵)"}
#: 人の画面の窓(★2026-12-25): fullseye_load_image / fullseye_apply / fullseye_pipeline と fullseye_show / fullseye_windows で同じ書き方。
_SHOW = {"oneOf": [{"type": "boolean"}, {"type": "string", "enum": ["steps"]}],
         "description": "true = 結果を人の画面の窓に表示する(show the result) / \"steps\" = 途中の段も全部"}
_WINDOW = {"type": "string", "maxLength": 80,
           "description": "窓の名前(before、after)か番号(W2)。省くと main。1 つの名前に 1 枚で、次の絵はそこで入れ替わる"}
_PLACE = {"type": "string", "maxLength": 80,
          "description": "窓の場所: left right top bottom top-left top-right bottom-left bottom-right center full、"
                         "または \"x,y,幅,高さ\"(画素、または画面の割合 0〜1)"}
#: 計算と同じ呼び出しで見せる時の 3 つ(詳しい書き方は fullseye_show に)。
_TIMING = {"type": "boolean", "description": "true: 計算の時間を段ごとに返す(初回は cold、次から warm)"}
_SHOW_ARGS = {"show": _SHOW,
              "window": {"type": "string", "maxLength": 80, "description": "見せる窓の名前(fullseye_show と同じ)"},
              "place": {"type": "string", "maxLength": 80, "description": "見せる窓の場所(left、right など)"},
              "lut": {"type": "string", "maxLength": 20,
                      "description": "見せる絵に擬似カラーと色の帯を付ける(数値は変えない): viridis cividis inferno gray turbo coolwarm(0 が中央) twilight(角度) auto"},
              "range": {"type": "string", "maxLength": 60, "description": "lut の両端の値 \"0,2.5\" か \"2%,98%\""}}
#: 絵のほかに見せられる物(中身の書き方と検査は fullseye_view_text)。単位や限度は値の中に書くのが形で、値の横に書いても通る。
_CONTENT = {
    "text": {"type": "string",
             "description": "文字を色つきで見せる。Markdown(# 見出し、**太字**、- 箇条書き、`コード`、| 表 |)、"
                            "<span style=\"color:red\">色</span>、ANSI の色、ただの文"},
    "table": {"description": "表を見せる。行 [{\"grain\": 1, \"area\": 812.4}, ...]、列 {\"grain\": [1, 2], \"area\": [812.4, 640]}、表のハンドル、"
                             "CSV のファイル。単位と限度: {\"rows\": [...], \"units\": {\"area\": \"px\"}, \"limits\": {\"area\": [0, 800]}}"
                             "(限度の外の行に NG の印が付く)。CSV の読み方が違う時は encoding \"cp1252\"、delimiter、decimal \",\"、header(見出しの行番号か false)、"
                             "skip_footer を横に書く"},
    "number": {"description": "1 つか数個の値を大きな字で見せる。3.02、または {\"name\": \"Width\", \"value\": 3.02, \"unit\": \"mm\", "
                              "\"limits\": [2.95, 3.05]}、またはその列"},
    "graph": {"description": "グラフを見せる。[3, 5, 4]、{\"before\": [3, 5, 4], \"after\": [2, 2, 1]}、または {\"x\": [0, 1, 2], \"y\": [3, 5, 4], "
                             "\"style\": \"line\", \"xlabel\": \"time [s]\"}。style は line、steps、bars、histogram、points"},
    "append": {"type": "boolean", "description": "true = 窓の中身に足す(文字は末尾、表は行、線は点)。省くと入れ替え"},
}
_SCREEN = {"type": "integer", "minimum": 1, "description": "画面の番号(fullseye_windows の一覧に出る)"}
_ZOOM = {"type": "string", "maxLength": 20, "description": "fit(全体)、1:1(実寸)、または倍率(4 など)"}
_AT = {"oneOf": [{"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 3}, {"type": "string", "enum": ["here"]}],
       "description": "窓の中央に置く画素 [x, y](3-D は [x, y, z])、または \"here\"(人が印を付けた所)"}
_VIEW = {"type": "string", "maxLength": 40,
         "description": "3-D を見る向き: oblique front back left right top bottom、または \"30,20\"(30 度回して 20 度上から)"}
_AREA = {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4,
         "description": "窓いっぱいに見せる範囲 [x, y, 幅, 高さ](画素)"}
#: 段(stage)の引数の 1 行の説明(fullseye_pipeline と fullseye_validate_pipeline で同じ)。★2026-11-13(報告 7)
_STAGE_INPUTS = {"type": "array", "items": {"type": "string"}, "description": "入力: handle / have:<型> / stage:N"}
_STAGE_PARAMS = {"type": "object", "description": "名前つき引数(op_cards)。数表は .npy のパスかハンドル。"}
_KNOB_DESC = "互換用つまみ0〜1(物理量はparams)"
_VISION = {"type": "string", "enum": list(VISION),
           "description": "auto=判定が ok でないときだけ対比の小図を出す / none=出さない / thumb=必ず出す"}

TOOLS: dict[str, dict] = {
    "fullseye_plan": {
        "description": "型付き経路を計画する。入力と欲しい型が分かったら使い、次に fullseye_op_cards を呼ぶ。",
        "inputSchema": {"type":"object","properties":{"have":{"oneOf":[{"type":"string"},{"type":"array","items":{"type":"string"}}],
                                                               "description":"持っている型(例 image)"},
            "want":{"type":"string","description":"欲しい型(例 table)"},
            "goal":{"type":"string","maxLength":400,"description":"やりたい事(候補の順位に使う)"},
            "direction":{"type":"string","enum":["forward","backward"]},
            "pattern":{"type":"string"}},"required":["have","want"],"additionalProperties":False}},
    "fullseye_describe": {
        "description": "データ種・op・族を説明する。データ種には kind=data_kind を使う。候補の詳細が必要なときに使い、full profile では次に fullseye_choose、minimal profile では fullseye_op_cards を呼ぶ。",
        "inputSchema":{"type":"object","properties":{"kind":{"type":"string","enum":["data_kind","op","family"]},"name":{"type":"string"}},
                       "required":["kind","name"],"additionalProperties":False}},
    "fullseye_choose": {
        "description": "候補を測定済み制約だけで絞る。候補名が揃った後に使い、次に fullseye_op_cards を呼ぶ。",
        "inputSchema":{"type":"object","properties":{"candidates":{"type":"array","items":{"type":"string"},"minItems":1},
                       "constraints":{"type":"object", "description":"測定済みの絞り込み条件 / measured selection constraints",
                                      "properties":{
                                          "device":{"type":"string", "description":"実行装置 / execution device (cpu or cuda)"},
                                           # These are advisory measured-fact
                                           # filters.  ``choose`` historically
                                           # accepted legacy scalar values and
                                           # performs the semantic filtering it
                                           # can actually justify.
                                           "batch":{"description":"バッチ数 / batch size"},
                                           "time_budget_ms":{"description":"許容時間(ms) / time budget in milliseconds"},
                                           "exact":{"description":"厳密さを優先 / prefer exactness"},
                                           "edge_preserving":{"description":"輪郭保持を優先 / prefer edge preservation"},
                                           "stable":{"description":"安定性を優先 / prefer stability"},
                                      }}},"required":["candidates"],"additionalProperties":False}},
    "fullseye_search_ops": {
        "description": (
            "fullseye の op を名前の一部で探す。名前・HALCON 名・カテゴリ・次元・層の部分一致で、英語の識別子だけを見る(例: gauss、telecentric)。"
            "返り値の sources が出どころ: index=機械可読索引 / registry=fullseye_apply で"
            "実行できる / ledger=型付き台帳 / note=知識層ノートあり / facade=import fullseye で"
            "呼べる関数。by_sources に層別の内訳が出る。日本語ややりたい事の文では当たらないので fullseye_find_ops を使う。0 件は op が無いという意味ではない。truncated が真なら limit(既定 20、最大 100)を上げる。"
            "層の名前にも当たる(例: edge は ledger に含まれ、台帳の op が全部当たる)。total が最大を大きく超える時は、limit でなく語を足すか source・in_kind で絞る。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "maxLength": 200,
                          "description": "空白かカンマで区切った英語の語。全部の語を含む op が該当"},
                "in_kind": {"type": "string", "description": _DATA_KIND_DESC},
                "out_kind": {"type": "string", "description": _DATA_KIND_DESC},
                "dim": {"type": "string", "description": "operator dimension (2d / 3d / optics / piv)"},
                "source": {"type": "string", "enum": list(SOURCES),
                           "description": "この層に居る op だけに絞る"},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_SEARCH_LIMIT, "description": "返す行の数(既定 20)"},
            },
            "additionalProperties": False,
        },
    },
    "fullseye_find_ops": {
        "description": (
            "やりたい事から op を探す。日本語・英語・中文・한국어・Deutsch・हिन्दीで検索できる。"
            "順位・要約・ノートの場所と次の呼び出しの骨格を返す(MCP で走らない op は理由つき)。op は数千本あり、全部を並べる道具は無いのでここで探す。直接 0 件で、決まった現場の言い方か in_kind・out_kind がある時だけ、英語の言い換えと型の同義語で引き直す(retry_queries・retry_ops)。0 件は op が無いという意味ではない。言い換える・英語にする・limit(最大 100)を上げる。名前の一部が分かっているなら fullseye_search_ops。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 200,
                          "description": "やりたいこと(例: ノイズ除去 / remove noise / 边缘检测)"},
                "in_kind": {"type": "string", "description": _DATA_KIND_DESC},
                "out_kind": {"type": "string", "description": _DATA_KIND_DESC},
                "dim": {"type": "string", "description": "operator dimension (2d / 3d / optics / piv)"},
                "limit": {"type":"integer","minimum":1,"maximum":MAX_SEARCH_LIMIT,"default":7},
                "detail": {"type":"boolean","default":False,
                           "description":"true なら候補の要約・出典を本文にも展開する"},
                # ★2026-11-05(敵対的検証 第 2 巡 D10): ハンドラは a.get("lang") を読むのに schema に無く、
                #   additionalProperties: false で渡せなかった。要約の言語(既定は問い合わせから判定)。
                "lang": {"type": "string", "enum": ["ja", "en", "zh", "tw", "ko", "de", "hi"],
                         "description": "要約の言語(省略時は問い合わせの文字から判定)"},
                "executable_only": {"type": "boolean", "default": False,
                                    "description": "true なら MCP で実行できる op だけを返す"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    "fullseye_plan_chain": {
        "description": "Plan a type-compatible op chain without execution. Use before op_cards, validate_pipeline, then pipeline.",
        "inputSchema": {"type": "object", "properties": {
            "query": {"type": "string", "minLength": 1, "maxLength": 200},
            "start_kind": {"type": "string"}, "goal_kind": {"type": "string"},
            "k": {"type": "integer", "minimum": 1, "maximum": 100},
            "max_depth": {"type": "integer", "minimum": 1, "maximum": 16}},
            "required": ["query", "start_kind", "goal_kind"], "additionalProperties": False},
    },
    "fullseye_choose_op": {
        "description": "族の候補を実測済みの事実だけで絞る。族を選んだ後に使い、次に fullseye_op_cards を呼ぶ。",
        "inputSchema": {"type": "object", "properties": {
            "family": {"type": "string"}, "constraints": {"type": "object"}},
            "required": ["family"], "additionalProperties": False},
    },
    "fullseye_required_inputs": {
        "description": "Search the transposed AND-OR op graph from a desired output to sets of required input data kinds.",
        "inputSchema": {"type": "object", "properties": {
            "goal_kind": {"type": "string"}, "max_depth": {"type": "integer", "minimum": 0, "maximum": 16},
            "k": {"type": "integer", "minimum": 1, "maximum": 100}},
            "required": ["goal_kind"], "additionalProperties": False},
    },
    "fullseye_param_space": {
        "description": "入力文脈と実測からopのつまみ範囲を返す。op決定後に使い、次に validate_pipeline を呼ぶ。",
        "inputSchema": {"type": "object", "properties": {
            "op": {"type": "string"}, "input_context": {"type": "object"}},
            "required": ["op"], "additionalProperties": False},
    },
    "fullseye_pipeline_shape": {
        "description": "グラフから入出力形に合う構造を調べる。形が分かるときに使い、次に fullseye_plan を呼ぶ。",
        "inputSchema": {"type":"object","properties":{"input_form":{"type":"string"},"output_form":{"type":"string"}},
                       "required":["input_form","output_form"],"additionalProperties":False},
    },
    "fullseye_patterns": {
        "description": "Return a typed design-pattern skeleton whose candidates come from plan_chain.",
        "inputSchema": {"type":"object","properties":{"name":{"type":"string"},"start_kind":{"type":"string"},"goal_kind":{"type":"string"}},
                       "required":["name","start_kind","goal_kind"],"additionalProperties":False},
    },
    "fullseye_data_kind_guide": {
        "description": "Explain a data kind as a computer-science container with graph-derived counts.",
        "inputSchema": {"type":"object","properties":{"data_kind":{"type":"string"}},"additionalProperties":False},
    },
    "fullseye_op_cards": {
        "description": "op のカード(型・引数・MCP で走るか)をトークンの上限内で返す。途中で切らず、収まらない名前は missing に書く。",
        "inputSchema": {"type": "object", "properties": {
            "names": {"type": "array", "minItems": 1, "maxItems": 100, "items": {"type": "string"}},
            "lang": {"type": "string", "enum": ["ja", "en", "zh", "tw", "ko", "de", "hi"], "default": "en"},
            # ★2026-11-13: ハンドラは budget_tokens を読むのに schema に無く、上限を上げる手が無かった
            "budget_tokens": {"type": "integer", "minimum": 1, "maximum": 20000, "default": 500,
                              "description": "token budget for all cards; names that do not fit are listed in missing"}},
            "required": ["names"], "additionalProperties": False},
    },
    "fullseye_compare_recordings": {
        "description": "校正済みの 2 録音(Pa、モノラル)を帯域ごとに比べ、検出できる差と共通の変化を返す。 "
                       "Compare two calibrated mono recordings in Pa. Report band detection limits and common shift.",
        "inputSchema": {"type": "object", "properties": {
            "before": _HANDLE, "after": _HANDLE,
            "rate": {"type": "number", "description": "Sample rate in Hz"},
            "after_rate": {"type": "number", "description": "Second recording's declared sample rate in Hz"},
            "edges_hz": {"type": "array", "minItems": 4, "items": {"type": "number"}},
            "false_alarm_rate": {"type": "number", "default": 0.05},
            "min_change_db": {"type": "number", "default": 0.75},
            "frame_stride": {"type": "integer", "default": 1},
        }, "required": ["before", "after", "rate", "edges_hz"], "additionalProperties": False},
    },
    "fullseye_suggest_pipeline": {
        "description": (
            "検索候補が一意なときだけ、その op のカードと fail-closed 検証済み一段 pipeline 案を"
            "1 回で返す。曖昧なら候補を返すだけで勝手に選ばない。次に fullseye_pipeline を呼ぶ。"),
        "inputSchema": {"type":"object","properties":{
            "query":{"type":"string","minLength":1,"maxLength":200},
            "start_kind":{"type":"string"},"goal_kind":{"type":"string"}},
            "required":["query","start_kind","goal_kind"],"additionalProperties":False},
    },
    "fullseye_validate_pipeline": {
        "description": "パイプラインを検査する。実行前に op・引数・段数・データ種の連鎖を確認し、不合格は段ごとに理由を返す。",
        "inputSchema": {"type": "object", "properties": {
            "start_kind": {"type": "string"},
            "bindings": {"type":"object","additionalProperties":_HANDLE},
            "stages": {"type": "array", "minItems": 1, "maxItems": MAX_PROGRAM_STAGES, "items": {"type": "object",
                "properties": {"op": {"type": "string", "maxLength": 120},
                               "inputs": _STAGE_INPUTS,
                               "params": _STAGE_PARAMS,
                               "allow_reuse":{"type":"boolean"},
                               "a": {"type": "number", "description": _KNOB_DESC}, "b": {"type": "number"}},
                "required": ["op"], "additionalProperties": False}}},
            "required": ["stages"], "additionalProperties": False},
    },
    "fullseye_op_help": {
        "description": (
            "op の知識層ノート(使い方・つまみ a/b の実効・HALCON 相当・関連ガイド)と、"
            "既に生成済みで実行が検証された図(入出力対比 / つまみ掃引 / 別入力)を返す。"
            "図は resource_link で、本文には載せない。"),
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string", "maxLength": 120}},
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    "fullseye_catalog_coverage": {
        "description": (
            "カタログ 5 層(index / registry / ledger / note / facade)の交差を数える。"
            "検索がどれだけの機能を見えているか、ノートの無い op はどれかを返す。既定は件数だけ。"),
        "inputSchema": {"type": "object", "properties": {
            "detail": {"type": "boolean", "default": False, "description": "true なら op 名の一覧も返す"}},
            "additionalProperties": False},
    },
    "fullseye_list_samples": {
        "description": "読める画像名(files=作業場所、samples=同梱)。load_image の path に渡す。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    "fullseye_load_image": {
        "description": (
            "画像・メッシュ・点群を読む。メッシュは全体・頂点・面のハンドルを返す。"
            ".npy の数表は kind=table、点群は kind=points。 "
            "Load .wav, .rf64 or .w64 (or sample:stereo.wav) as a file handle for read_wav_channels. "
            "Load STL, OBJ, OFF, PLY, self-contained GLB or STEP (.step/.stp). STEP reports its reader and a tessellation target "
            "that the real surface deviation can exceed. STEP part transforms use mm in the source coordinate frame. "
            "STEP also reports part and solid counts, volume in mm³ and centroid in source mm, or why volume and centroid are unavailable. "
            "To open and flatten a tube, load it with this tool, then call "
            "fullseye_pipeline(handle=<mesh.handle>, stages=[{\"op\":\"mesh_cut_open\"},{\"op\":\"mesh_unfold\"}]). "
            "Then call fullseye_show(handle=<result.handle>, window='Flat') and "
            "fullseye_windows(action='save', window='Flat', path='flat.png'). "
            "See fullseye_op_cards for mesh_unfold orientation and mesh_unfold_raster."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "maxLength": 1024},
                "kind": {"type": "string", "enum": ["table", "points"]},
                "unit": {"type": "string", "enum": list(tables.MESH_UNITS),
                         "description": "Declare the source mesh unit. GLB uses m and STEP is read in mm."},
                "up": {"type": "string", "enum": list(tables.MESH_UP_AXES),
                       "description": "Declare the source mesh up axis. GLB is Y-up."},
                "target_unit": {"type": "string", "enum": list(tables.MESH_UNITS),
                                "description": "Explicitly rescale to this unit. Requires a known source unit."},
                "target_up": {"type": "string", "enum": list(tables.MESH_UP_AXES),
                              "description": "Explicitly rotate to this up axis. Requires a known source up axis."},
                "vision": _VISION,
                "color": {"type": "boolean", "description": "true なら (H,W,3) の color として読む"},
                "force_color": {"type": "boolean", "description": "灰色ファイルも明示的に3チャンネル color として読む"},
                "method": {"type": "string", "enum": ["bt601", "bt709", "mean", "custom"],
                           "description": "Convert decoded RGB to grey with this formula."},
                "weights": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3,
                            "description": "Custom RGB weights summing to 1."},
                **_SHOW_ARGS,
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    "fullseye_show": {
        "description": (
            "絵(handle か path)、文字、表、数、グラフを人の画面の窓に表示する(show): "
            "text=\"**5** NG\"、table=[{\"a\": 1}]、number=3.02、graph=[3, 5, 4]。"
            "人に見えるのは、これか show=true で出した物だけ。1 回に 1 つ。"
            "handle は前の結果(絵・メッシュ・表・数など)、path は画像・3-D・.csv・.md・.txt のファイル(読める場所は fullseye_load_image と同じ)。"
            " Mesh and unfold handles are displayable. An unfold handle opens flat from above. Give the window a name to save it with fullseye_windows. "
            "window を省くと絵は main、ほかは text、table、number、graph という窓に出て、次に出した物と入れ替わる。"
            "並べる時は window に名前、place に left や right を渡す。"
            "窓は会話が終わるまで残り、終わると自分で閉じる。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "handle": _HANDLE,
                "path": {"type": "string", "maxLength": 1024, "description": "Image, 3-D (e.g. STL), .csv, .md or .txt file. A mesh path returns a mesh handle."},
                **_CONTENT,
                "window": _WINDOW, "place": _PLACE, "screen": _SCREEN,
                "title": {"type": "string", "maxLength": 200, "description": "窓の題(省ける)"},
                "zoom": _ZOOM, "at": _AT, "area": _AREA, "view": _VIEW,
                "kind": {"type": "string", "maxLength": 20,
                         "description": "値やファイルから分からない時の種類: 点群は points、高さは height、深度の絵は depth。数式は formula(text に LaTeX、値は options の values {\"A\": 812.4})"},
                "insets": {"description":
                           "絵の上の小窓。指す所まで線を引く。[{\"target\": [x,y,幅,高さ], \"title\": \"傷\", \"blocks\": [{\"zoom\": {}}, {\"table\": [[\"長さ\", 0.42, \"mm\", \"ng\"]]}, "
                           "{\"text\": \"...\"}], \"source\": \"数の出どころ(op と列)\"}]。target は画素で [x,y]、{\"circle\": [x,y,半径]}、点の列でもよい。表の 4 つ目は ok、ng、warning。"
                           "別の結果の同じ場所は {\"zoom\": {\"of\": handle, \"name\": \"処理後\"}}、画像は {\"image\": handle}、グラフは {\"scene\": {\"chart\": handle, \"view\": \"histogram\"}}。"
                           "保存した \"part.insets.json\" も渡せる(別の絵なら断る)。後から変えるのは fullseye_windows の do、\"inset help\""},
                "options": {"type": "object", "description": "その種類の設定。3-D: unit、up(z y x camera)、spacing \"x,y,z\"、exaggerate、origin(upper lower)。絵: lut \"turbo\"、range \"0,2.5\"、unit、steps。領域の表: labels [3,7]。どれも: overlays \"none\"(重ねた物を隠す)"},
            },
            "additionalProperties": False,
        },
    },
    "fullseye_windows": {
        "description": (
            "出した窓を調べる・動かす・並べる・閉じる(list, place, front, tile, zoom, save, close)。"
            "action を省くと一覧: 番号 W1 と名前、中身、場所と大きさ、倍率、人が印を付けた所(marked。人の「ここ」)、画面の大きさ。"
            "close は window の 1 枚、window=\"all\" で全部。tile は全部を横に並べる。front は隠れた窓を前に出す。save は窓の絵を path に書く。"
            "ピン留めした窓(pinned)は絵だけ替わり、動かず閉じない。外す・閉じるは人だけ。"
            "do は窓の中の操作を what の文で行う(図・グラフ・レンズ・動画など、\"help\" で一覧)。"
            "overlays は中身に重ねた物(印・番号・凡例・色の帯・目盛の棒など)を what で出し隠し: none、back、all、tidy(画面を撮る用)、\"legend off\"。"
            "応答しないビューアーは一覧の unresponsive に出る。人に頼まれた時だけ、force-close と pid を指定して閉じる窓を確認し、"
            "返された confirm を同じ pid と渡して終了する。同じプロセスの全会話の窓が閉じる。"
            "For an unresponsive viewer, preview force-close with its PID, then pass its confirm token with the same PID only at the person's request. "
            "This closes every window of that process across conversations. "
            "pin、front の on(いつも手前)、copy(クリップボードへ)は人に頼まれた時だけ。新しい窓は fullseye_show が開く。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string",
                           "enum": ["list", "place", "front", "pin", "tile", "zoom", "copy", "save", "rename", "close", "do", "overlays", "force-close"]},
                "pid": {"type": "integer", "minimum": 1, "maximum": 4294967295,
                        "description": "force-close: the unresponsive viewer PID from the list"},
                "confirm": {"type": "string", "minLength": 64, "maxLength": 64,
                            "description": "force-close: confirmation token from a preview for this PID"},
                "window": {"type": "string", "maxLength": 80,
                           "description": "番号(W2)、名前、題の一部、または all。窓が 1 枚だけなら省ける。"
                                          "rename で client とすると、この会話の名前(窓の題の先頭)を変える"},
                "place": _PLACE, "screen": _SCREEN, "zoom": _ZOOM, "at": _AT, "area": _AREA, "view": _VIEW,
                "pivot": {"type": "string", "maxLength": 60, "description": "3-D の回転の中心: view(見えている中央) object origin mark、または \"x,y,z\""},
                "name": {"type": "string", "maxLength": 40, "description": "rename の新しい名前"},
                "path": {"type": "string", "maxLength": 1024, "description": "save の書き先(例 result.png、見えているとおりなら result.seen.png か .svg、小窓つきの報告書は .html .docx .pptx、小窓だけは part.insets.json、表は .csv も、文字は .md .txt も)"},
                "what": {"type": "string", "maxLength": 4000,
                         "description": "do の命令(窓の中でマウスでできることを文で。例 \"find camera\"、\"where area > 200\"。\"help\" で一覧)。または copy の中身。絵: picture(全体)、visible(見えているとおり)、original(元の絵)、value(印の画素の位置と値)。"
                                        "表: cells(Excel)、tsv、table(Word)、markdown、csv。文字: text(色つき)、plain。どれも picture か light(明るい色の絵)"},
                "on": {"type": "boolean", "description": "front: true でいつも手前、false でやめる"},
            },
            "additionalProperties": False,
        },
    },
    "fullseye_load_template": {
        "description": (
            "位置決め用の登録見本を画像ハンドルとして読む。返った handle は fullseye_pipeline の"
            "template_handle に必ず渡す。パス制約・画素上限・型検査は load_image と同じ。"),
        "inputSchema": {
            "type":"object","properties":{"path":{"type":"string","maxLength":1024},
            "vision":_VISION},"required":["path"],"additionalProperties":False},
    },
    "fullseye_measure_size": {
        "description": (
            "写真の部品の穴の径・幅・間隔(mm)を、寸法の分かっている見本(マスター)の写真と比べて測り、公差と比べて OK / NG / unknown を返す。"
            "見本は置き直して撮った 5 枚以上。items の場所は見本の 1 枚目の画素。人へ伝える時は verdict でなく verdict_text をそのまま使う"
            "(edge_tol や height_tol が無い時の『面取りと厚みの違いは見ていない』を落とさない)。masters が無ければ目安だけで、合否は出ない。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "maxLength": 1024, "description": "部品の写真(作業場所の中)"},
                "masters": {"type": "array", "maxItems": 50, "items": {"type": "string"}, "description": "見本の写真。5 枚以上"},
                "items": {"type": "array", "minItems": 1, "maxItems": 100, "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "circle": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number"}, "description": "だいたいの x, y, 半径(px)"},
                        "across": {"type": "array", "minItems": 4, "maxItems": 4, "items": {"type": "number"}, "description": "端から端 x1, y1, x2, y2(px)"},
                        "between": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string"}, "description": "2 つの穴の name"},
                        "outer": {"type": "boolean"}, "master": {"type": "number", "description": "見本の校正値 mm"},
                        "u_master": {"type": "number", "description": "その標準不確かさ mm"}, "nominal": {"type": "number"}, "tol": {"type": "number"},
                        "min": {"type": "number"}, "max": {"type": "number"}},
                    "required": ["name"], "additionalProperties": False}},
                "edge_tol": {"type": "number", "minimum": 0, "description": "面取り・縁の丸みが見本と部品で違ってよい量 mm。知らなければ人に聞く"},
                "height_tol": {"type": "number", "minimum": 0, "description": "厚みが見本と部品で違ってよい量 mm。distance と両方要る。知らなければ人に聞く"},
                "distance": {"type": "number", "exclusiveMinimum": 0, "description": "カメラから部品までの距離 mm"},
                "lens": {"type": "number", "minimum": 0, "maximum": 20, "description": "写真の隅での歪み %(レンズの仕様書)。無ければ 3 と見込む"},
                "anchor": {"type": "array", "minItems": 4, "maxItems": 20, "items": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number"}},
                           "description": "治具の上の動かない丸い目印 x, y, 半径(px)を 4 つ以上"},
                "mm_per_px": {"type": "number", "description": "見本が無い時の目安に使う"},
                "lang": {"type": "string", "enum": ["ja", "en"]}},
            "required": ["path", "items"], "additionalProperties": False},
    },
    "fullseye_load_stack": {
        "description": "作業場所の画像を何枚か読み、多フレームの op が受ける列のハンドル(seq<image> など)にする。",
        "inputSchema": {"type":"object","properties":{
            "paths":{"type":"array","minItems":1,"maxItems":256,"items":{"type":"string"}},
            "data_kind":{"type":"string","enum":["seq<image>","images","polsweep"]},
            "color":{"type":"boolean"},"force_color":{"type":"boolean"}},
            "required":["paths","data_kind"],"additionalProperties":False},
    },
    "fullseye_apply": {
        "description": (
            "ハンドルの画像に op を 1 つ適用し、出力ハンドル + 数値統計 + 判定 + 劣化台帳を返す。"
            "既定は strict(op が劣化したら拒否)。allow_degraded=true で fail-soft を許し、"
            "degraded に何が起きたかを載せる。判定が ok でなければ入出力対比の小図を自動で付ける。"
            "op の in_kind とハンドルのデータ種が違えば拒否する。"
            "入力の無い台帳 op(abbe_number・illumination_design など)は handle を省ける。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "handle": _HANDLE,
                "op": {"type": "string", "maxLength": 120},
                "a": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                "b": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                "params": _STAGE_PARAMS,
                "allow_degraded": {"type": "boolean"},
                "device": {"type":"string","enum":["auto","cpu","cuda"]},
                "parity_check": {"type":"boolean"},
                "channel_mode": {"type":"string","enum":["split"], "description": (
                    "color ハンドルに灰色用の op を掛ける: 色ごとに別々に走らせる(画像は重ね、数は [R, G, B])")},
                "vision": _VISION,
                "timing": _TIMING,
                **_SHOW_ARGS,
            },
            # ★2026-11-15(独立レビュー): 入力の無い台帳 op も handle を必須にしていて、docs/MCP.md の
            #   「apply から呼べる」と合わなかった。handle が要るかは op で決まるので、_apply / _apply_isolated で断る。
            "required": ["op"],
            "additionalProperties": False,
        },
    },
    "fullseye_inspect": {
        "description": "ハンドルの数値統計と判定。vision=thumb で小図(1 枚)を resource_link で返す。",
        "inputSchema": {
            "type": "object",
            "properties": {"handle": _HANDLE, "vision": _VISION},
            "required": ["handle"],
            "additionalProperties": False,
        },
    },
    "fullseye_pipeline": {
        "description": (
            "op を順に適用する。段ごとに数値統計・判定・劣化台帳を記録し、最終ハンドル(と最後が"
            "計測なら値)を返す。走らせる前に段間の型連鎖(前段の out_kind = 次段の in_kind)を検査し、"
            "破れていれば 1 段も走らせず拒否。strict(既定)では劣化した段で止まり、どこまで走ったかを"
            "返す。判定が最初に割れた段の入出力対比の小図を自動で付ける。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "handle": _HANDLE,
                "template_handle": _HANDLE,
                "bindings": {"type":"object","additionalProperties":_HANDLE},
                "outputs": {"type":"array","items":{"type":"string"}},
                "vision": _VISION,
                "device": {"type":"string","enum":["auto","cpu","cuda"]},
                "parity_check": {"type":"boolean"},
                "dry_run": {"type":"boolean", "description": (
                    "true なら 1 段も走らせず、経路の検査だけを返す(段ごとの path/reason、型の切れ目、"
                    "区間、切り替わり、n_transfers)。入力の形は handle の配列から取る")},
                "assume_cuda": {"type":"boolean", "description": (
                    "dry_run のとき、GPU の無い機械でも CUDA・CuPy のある機械として経路表だけで決める")},
                "stages": {
                    "type": "array", "minItems": 1, "maxItems": MAX_PROGRAM_STAGES,
                    "items": {
                        "type": "object",
                            "properties": {
                                "op": {"type": "string", "maxLength": 120},
                                "inputs": _STAGE_INPUTS,
                                "params": _STAGE_PARAMS,
                                "allow_reuse":{"type":"boolean"},
                            "a": {"type": "number", "minimum": 0.0, "maximum": 1.0, "description": _KNOB_DESC},
                            "b": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                        },
                        "required": ["op"],
                        "additionalProperties": False,
                    },
                    "description": "[{op, params?, inputs?}, …]。入力の無いopだけならhandle不要",
                },
                "timing": _TIMING,
                **_SHOW_ARGS,
            },
            "required": ["stages"],
            "additionalProperties": False,
        },
    },
    "fullseye_run_tiled": {
        "description": (
            "メモリに載らない大きな画像ファイル(fullseye_load_image が断る物、約 100 メガ画素以上)に op を順に掛け、"
            "分けて読み書きして新しいファイルに書く。答えは画像全体を処理したときと同じビット。入力は .tif/.tiff/.npy、"
            "出力は .tif/.npy、ハンドルは使わない。できるのはフィルタ・形態学・エッジ・しきい値など。ほかの op は、"
            "書く前に理由と代わりを添えて断る。普通の大きさの画像は fullseye_load_image と fullseye_pipeline で。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "maxLength": 1024},
                "out": {"type": "string", "maxLength": 1024, "description": "新しいファイル(例: result.tif)"},
                "stages": {"type": "array", "minItems": 1, "maxItems": MAX_PROGRAM_STAGES, "items": {
                    "type": "object",
                    "properties": {
                        "op": {"type": "string", "maxLength": 120},
                        "a": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                        "b": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                    },
                    "required": ["op"], "additionalProperties": False}},
                "channel_mode": {"type": "string", "enum": ["split"], "description": "カラー画像: 色ごとに別々に走らせる"},
                "memory_mib": {"type": "integer", "minimum": 16, "maximum": 65536, "description": "使うメモリの上限(MiB、既定 256)"},
            },
            "required": ["path", "out", "stages"],
            "additionalProperties": False,
        },
    },
    "fullseye_fix_text": {
        "description": (
            "画像の中の文字を「本当はこう書いてあるべき文字列」に合わせて直す(生成 AI が出した"
            "レポート用画像・看板の誤字を再生成せずに直す用途)。ハンドルは color(HxWx3)。"
            "items は行ごとに {text, bbox:[x,y,w,h]}(bbox は省略可: 行を自動検出)。mode=repair_flagged(既定)は床を超えた字だけ"
            "置き換え正しい字に触らない / mode=rewrite_line は bbox の行を同じ書体で丸ごと描き直す"
            "(見逃し・字数違いも直るが書体は変わる)。返り値: 直した画像のハンドル + 全解像度 PNG の"
            " resource_link + 行ごとの status(ok/replaced/failed_verification/skipped/rewritten)、"
            "skipped の reason_code、mismatch(typo=誤字 / unrelated=元の字が指示と無関係な疑い)。"
            "直せなかった行はそのまま残し、検証を通らない置換は元に戻す —— 黙って壊した絵は返さない。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "handle": _HANDLE,
                "items": {
                    "type": "array", "minItems": 1, "maxItems": 64,
                    "items": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string", "maxLength": 200,
                                     "description": "その行に本当に書いてあるべき文字列"},
                            "bbox": {"type": "array", "minItems": 4, "maxItems": 4,
                                     "items": {"type": "number"},
                                     "description": "[x, y, w, h] 画素。行に密着した箱。省くと暗い字の"
                                                    "行を上から検出して items の順に当てる(全行そろえて"
                                                    "付けるか省く)。版面が取れなければ isError で断る"},
                        },
                        "required": ["text"],
                        "additionalProperties": False,
                    },
                },
                "mode": {"type": "string", "enum": ["repair_flagged", "rewrite_line"]},
                "threshold": {"type": "number", "minimum": 0.0, "maximum": 10.0,
                              "description": "省略すれば環境の書体の散らばりから床を測る(推奨)"},
                "vision": _VISION,
            },
            "required": ["handle", "items"],
            "additionalProperties": False,
        },
    },
    "fullseye_import_json": {
        "description": (
            "型付きの値を JSON 封筒で受け取り、以後の op が使えるハンドルにする。"
            "データ種の鍵は fullseye_data_kind か fullseye_sort (fullseye.to_json / to_jsonable の保存形式)。"
            "version と payload を含む封筒を、文字列なら json= に、オブジェクトなら envelope= に"
            "渡す(どちらか一方)。image / color / region / points / matrix / signal … の配列のデータ種は"
            "ハンドルにして返す(handle + データ種 + shape)。feature / contour / table は配列でないので"
            "ハンドルにせず値を structuredContent に返す。壊れた封筒・未知のデータ種・形の不一致は"
            "-32602 で断る(fail-closed、推測しない)。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "json": {"type": "string", "maxLength": MAX_STRUCTURED_BYTES,
                         "description": "fullseye.to_json が作る JSON 文字列(封筒)"},
                "envelope": {"type": "object",
                             "description": "fullseye.to_jsonable が作る封筒(オブジェクト)。json とは排他"},
            },
            "additionalProperties": False,
        },
    },
    "fullseye_export_json": {
        "description": (
            "ハンドルの中身(型付きの値)を JSON 封筒として取り出す(MCP の外へ値を持ち出す出口)。"
            "structuredContent に fullseye.to_jsonable の封筒(fullseye.from_jsonable で bit そのまま"
            "戻せる)、本文に fullseye.to_markdown の読める描画(表または 1 行要約)を返す。"
            "readable=true なら封筒の数を base64 でなくリストにする(人が読める・往復は厳密)。"
            "封筒が上限(%d バイト)を超える大きな画像は isError で断る —— 画像はハンドルか小図で"
            "扱うこと。データ種が JSON にできないハンドルも断る。" % MAX_STRUCTURED_BYTES),
        "inputSchema": {
            "type": "object",
            "properties": {
                "handle": _HANDLE,
                "readable": {"type": "boolean",
                             "description": "数を base64 でなくリストで出す(小さい値向け・往復は厳密)"},
            },
            "required": ["handle"],
            "additionalProperties": False,
        },
    },
    "fullseye_estimate_distortion": {
        "description": (
            "本来まっすぐな線群の点列から Brown–Conrady 歪み係数 dist=[k1,k2,p1,p2,k3] を推定する"
            "(plumb-line 法、チェッカーボード不要)。lines は各線の点列 [[x,y],…](x=col,y=row)を"
            "並べた配列(2 本以上・各線 3 点以上、向きの違う線を混ぜる)、K は 3x3 内部行列"
            "(主点=歪み中心で固定)。radial=1/2/3 で放射次数、tangential で p1,p2 の有無。返す dist は"
            "undistort_image / undistort_points にそのまま渡せる。lines/K は信頼境界で再検証し、"
            "形が違えば -32602、推定不能は isError で断る(fail-closed、推測しない)。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "lines": {"type": "array", "minItems": 2,
                          "description": "各線の点列 [[x,y],…](x=col,y=row)。2 本以上、各線 3 点以上"},
                "K": {"type": "array", "minItems": 3, "maxItems": 3,
                      "description": "3x3 内部行列(行の配列)。主点が歪み中心"},
                "radial": {"type": "integer", "minimum": 1, "maximum": 3,
                           "description": "放射次数(1=k1 / 2=k1,k2 / 3=k1,k2,k3)。既定 2"},
                "tangential": {"type": "boolean", "description": "p1,p2 も推定するか。既定 true"},
            },
            "required": ["lines", "K"],
            "additionalProperties": False,
        },
    },
    "fullseye_write_viewer": {
        "description": (
            "PoC の結果を、自己完結した 1 枚の HTML ビューア(タブ・正直なバッジ・3-D の点群/メッシュ・"
            "2-D 動画・前後の分割・動く 3-D(kind anim3d: 物体ごとの剛体姿勢の再生 + 同じ時間軸の 2-D)・"
            "言語切り替え)にして書く。spec は fullseye.viewer_spec が作る辞書と同じ形の"
            "JSON(配列は入れ子の数値リスト)、lang は言語の配列(ja/en/zh/tw/ko/de/hi/fr、先頭が既定)。"
            "文字列は要求した全言語ぶんが要る(足りなければ欠けた鍵を並べて -32602、他言語で補わない)。"
            "バッジは passed / limit / null の 3 種。HTML は MCP のサンドボックスの作業ディレクトリに"
            "書き、resource_link で返す(任意のパスへは書かない)。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object",
                         "description": "{id, title, subtitle, hint, tabs:[{id,label,badge,text,numbers,kind,...}], credit?}。"
                                        "kind は mesh / points / frames / split。各文字列は {言語: 文}"},
                "lang": {"type": "array", "minItems": 1, "maxItems": 8,
                         "description": "言語の配列。既定 [\"ja\"]。先頭が既定の表示言語"},
                "name": {"type": "string", "maxLength": 64,
                         "description": "ファイル名の素(英数字と _ - だけ)。既定は spec.id"},
            },
            "required": ["spec"],
            "additionalProperties": False,
        },
    },
}


# ★2026-11-09: 真値付きの課題を作る道具と、組んだ処理を真値で採点する道具(full プロファイルだけ)。
#   「LLM が組む → 型の門 → 実行」の後ろに「真値で採点 → 合否 → 直させる」を足して輪を閉じる。
#   真値はサーバ側(fullseye/mcp/tasks.py の TaskStore)に task_id で持ち、返り値には載せない。
from .tasks import FAMILIES as _TASK_FAMILIES, MAX_SEED as _TASK_MAX_SEED  # noqa: E402

TOOLS["fullseye_make_task"] = {
    "description": (
        "真値付きの課題を作る(真値はサーバが持ち、返さない)。kind=族、seed=乱数の種(同じ kind・seed・"
        "params からは同じ課題)、params=族ごとの難度つまみ(省略は既定値)。入力画像のハンドル・課題文・"
        "出力の型と単位・指標と許容範囲・task_id を返す。採点の回数は (kind, seed) ごとに数える。"
        "族: %s。次に fullseye_score_pipeline を呼ぶ。"
        % ", ".join("%s(%s)" % (k, f.field) for k, f in sorted(_TASK_FAMILIES.items()))),
    "inputSchema": {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": sorted(_TASK_FAMILIES)},
            "seed": {"type": "integer", "minimum": 0, "maximum": _TASK_MAX_SEED},
            "params": {"type": "object",
                       "description": "族ごとの難度つまみ(真値を決めない量だけ)。知らない名前・範囲外は -32602"},
        },
        "required": ["kind", "seed"],
        "additionalProperties": False,
    },
}
TOOLS["fullseye_score_pipeline"] = {
    "description": (
        "fullseye_make_task の課題を、組んだ処理(fullseye_pipeline と同じ形の stages)で解かせて真値で採点する。"
        "入力は課題の画像に固定(handle は渡さない)。実行の前に型の門を通し、最終段の出力を族ごとの指標で"
        "真値と比べ、指標ごとの誤差の大きさ・許容範囲・合否と外れ方の説明を返す(真値と誤差の符号は返さない)。"
        "段が読めるのは have:<課題の入力の型> と stage:N だけ(他のハンドルは foreign_input で断る)。"
        "例外・型の不一致・NaN/空/定数の出力・知らない/期限切れの task_id は合格を返さず reason を書く。"
        "feedback=detailed/coarse/pass_fail で返す細かさを選ぶ(サーバの上限まで)。"),
    "inputSchema": {
        "type": "object",
        "properties": {
            "task_id": {"type": "string", "maxLength": 64,
                        "description": "fullseye://task/<16 hex>。fullseye_make_task が返す"},
            "stages": TOOLS["fullseye_pipeline"]["inputSchema"]["properties"]["stages"],
            "feedback": {"type": "string", "enum": ["detailed", "coarse", "pass_fail"],
                         "description": "detailed=誤差の大きさ / coarse=許容の何倍かの段階 / pass_fail=合否だけ"},
        },
        "required": ["task_id", "stages"],
        "additionalProperties": False,
    },
}


class ArgError(ValueError):
    """入力スキーマ違反。JSON-RPC の -32602 に写す。"""

    def __init__(self, message: str, *, data: dict | None = None):
        super().__init__(message)
        self.data = data
        self.deprecations: list[dict] = []


def _check_vocab(value: str | None, field: str) -> str | None:
    """Apply the shared public vocabulary gate / 共通公開語彙ゲートを適用する。"""
    if value is None or value == "":
        return value
    from fullseye.opsearch import (check_vocab, known_data_kinds, known_vocab_preview,
                                   near_names)
    try:
        return check_vocab(value, field)
    except ValueError as exc:
        label = field.removesuffix("_sort").removesuffix("_kind")
        is_data_kind = field == "data_kind" or label in {"sort", "in", "out", "start", "goal"}
        if is_data_kind:
            choices = known_data_kinds()
            noun = "データ種"
        elif label == "dim":
            from fullseye.opsearch import known_dims
            choices = known_dims()
            noun = "次元"
        else:
            choices = None
            noun = label
        message = str(exc)
        data = {"field": field, "value": value}
        if choices is not None:
            data["candidates"] = near_names(value, choices)
            close = data["candidates"]
            if close:
                message = "知らない種別(%s) %r。近い%s: %s" % (noun, value, noun, ", ".join(close))
            else:
                known = known_vocab_preview("data_kind" if is_data_kind else label, choices)
                message = "知らない種別(%s) %r。利用できる%s: %s" % (
                    noun, value, noun, ", ".join(known))
            if close:
                message += " (did you mean)"
        raise ArgError(message, data=data) from None


class ProtocolRequestError(ValueError):
    """Modern MCP protocol rejection / modern MCP のプロトコル拒否。"""

    def __init__(self, code: int, message: str, *, data: dict | None = None):
        super().__init__(message)
        self.code = code
        self.data = data


MAX_SCHEMA_DEPTH = 64


_SCHEMA_ONE_OF = "{path} must match exactly one of the oneOf schemas (received: {received})"
_SCHEMA_TYPE = "{path} must have type {expected} (received: {received})"
_SCHEMA_UNKNOWN_ARGUMENT = (
    "{path} has unknown argument(s): {extra}; allowed arguments: {allowed}{near}"
)
_SCHEMA_REQUIRED = "{path}.{name} is required (received: missing)"
_SCHEMA_MIN_ITEMS = "{path} must contain at least {minimum} {unit} (received: {received})"
_SCHEMA_MAX_ITEMS = (
    "{path} contains {received} {unit}; the maximum is {maximum} {unit}"
)
_SCHEMA_ENUM = "{path} must be one of {allowed} (received: {received})"
_SCHEMA_MINIMUM = "{path} must be at least {minimum} (received: {received})"
_SCHEMA_MAXIMUM = "{path} must be at most {maximum} (received: {received})"
_SCHEMA_MIN_LENGTH = (
    "{path} must contain at least {minimum} characters (received: {received})"
)
_SCHEMA_MAX_LENGTH = (
    "{path} must contain at most {maximum} characters (received: {received})"
)


def _schema_message(template: str, **values: object) -> str:
    """Translate one MCP schema diagnostic before formatting it."""
    # MCP retained Japanese as its implicit 1.2.4 language.  The library-wide
    # fsi18n default remains English; only an explicit MCP language selection
    # changes this surface. / MCP の既定言語だけを互換維持する。
    import fsi18n
    lang = os.environ.get("FULLSEYE_LANG", "").strip().lower() or "ja"
    if lang == "en":
        text = template
    else:
        try:
            table_path = pathlib.Path(__file__).resolve().parents[1] / "i18n" / (lang + ".json")
            table = json.loads(table_path.read_text(encoding="utf-8"))
            text = table.get(template, template) if isinstance(table, dict) else template
        except Exception:  # noqa: BLE001 - diagnostics must never mask the input error
            text = template
    try:
        rendered = text.format(**values)
        if lang == "en":
            rendered = re.sub(r"(?<!\d)1 (items|stages)\b",
                              lambda match: "1 " + match.group(1)[:-1], rendered)
        return rendered
    except Exception:
        return template.format(**values)


def _json_value(value: object) -> str:
    """Render an untrusted schema value without locale-dependent repr output."""
    # Error text is part of the model-facing response budget. Never echo an
    # attacker-controlled megabyte string or list verbatim.
    try:
        if isinstance(value, str) and len(value) > 60:
            suffix = "…(全%d文字)" if os.environ.get("FULLSEYE_LANG", "").lower() != "en" else "…(%d chars)"
            value = value[:60] + (suffix % len(value))
        elif isinstance(value, (list, tuple)) and len(value) > 8:
            suffix = "…(全%d個)" if os.environ.get("FULLSEYE_LANG", "").lower() != "en" else "…(%d items)"
            value = list(value[:8]) + [suffix % len(value)]
        rendered = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
        if len(rendered) > 240:
            suffix = "…(省略)" if os.environ.get("FULLSEYE_LANG", "").lower() != "en" else "…(truncated)"
            rendered = json.dumps(rendered[:180] + suffix, ensure_ascii=False)
        return rendered
    except Exception:  # noqa: BLE001
        return json.dumps(str(value)[:180], ensure_ascii=False)


def _validate(schema: dict, args: Any) -> dict:
    """Recursively validate the JSON-schema subset used by MCP tools."""
    def check(spec, value, path, depth=0):
        if depth > MAX_SCHEMA_DEPTH:
            raise ArgError("%s exceeds maximum nesting depth %d" % (path, MAX_SCHEMA_DEPTH))
        if "oneOf" in spec:
            matches = 0
            for choice in spec["oneOf"]:
                try:
                    check(choice, value, path, depth); matches += 1
                except ArgError:
                    pass
            if matches != 1:
                raise ArgError(_schema_message(
                    _SCHEMA_ONE_OF, path=path, received=_json_value(value)))
            return
        kind = spec.get("type")
        predicates = {
            "object": lambda x: isinstance(x, dict), "array": lambda x: isinstance(x, list),
            "string": lambda x: isinstance(x, str), "boolean": lambda x: isinstance(x, bool),
            "integer": lambda x: isinstance(x, int) and not isinstance(x, bool),
            "number": lambda x: isinstance(x, (int, float)) and not isinstance(x, bool),
        }
        if kind in predicates and not predicates[kind](value):
            labels={name: _schema_message(name) for name in predicates}
            raise ArgError(_schema_message(
                _SCHEMA_TYPE, path=path, expected=labels[kind], received=_json_value(value)))
        if isinstance(value, float) and not math.isfinite(value):
            raise ArgError("%s は有限値でなければならない (must be finite)" % path)
        if kind == "object":
            props = spec.get("properties", {}); additional = spec.get("additionalProperties", True)
            extra = set(value) - set(props)
            if additional is False and extra:
                allowed = list(props)
                near = []
                for name in sorted(extra):
                    near.extend(difflib.get_close_matches(name, allowed, n=3, cutoff=0.5))
                near = list(dict.fromkeys(near))
                near_text = (_schema_message("; close names: {names}", names=", ".join(near))
                             if near else "")
                raise ArgError(_schema_message(
                    _SCHEMA_UNKNOWN_ARGUMENT, path=path, extra=_json_value(sorted(extra)),
                    allowed=_json_value(allowed), near=near_text))
            for name in spec.get("required", ()):
                if name not in value:
                    raise ArgError(_schema_message(
                        _SCHEMA_REQUIRED, path=path, name=name))
            for name, item in value.items():
                child = props.get(name, additional if isinstance(additional, dict) else {})
                check(child, item, "%s.%s" % (path, name), depth + 1)
        elif kind == "array":
            if len(value) < spec.get("minItems", 0):
                unit = _schema_message("stages" if path.split(".")[-1] == "stages" else "items")
                raise ArgError(_schema_message(
                    _SCHEMA_MIN_ITEMS, path=path, minimum=spec["minItems"],
                    received=len(value), unit=unit))
            if len(value) > spec.get("maxItems", 10**9):
                if path.split(".")[-1] == "stages" and spec["maxItems"] == MAX_PROGRAM_STAGES:
                    raise ArgError(pipeline_stage_limit_message(len(value)))
                unit = _schema_message("stages" if path.split(".")[-1] == "stages" else "items")
                raise ArgError(_schema_message(
                    _SCHEMA_MAX_ITEMS, path=path, received=len(value),
                    maximum=spec["maxItems"], unit=unit))
            for i, item in enumerate(value):
                check(spec.get("items", {}), item, "%s[%d]" % (path, i), depth + 1)
        elif not kind:
            if isinstance(value, dict):
                for name, item in value.items(): check({}, item, "%s.%s" % (path, name), depth + 1)
            elif isinstance(value, list):
                for i, item in enumerate(value): check({}, item, "%s[%d]" % (path, i), depth + 1)
        if "enum" in spec and value not in spec["enum"]:
            raise ArgError(_schema_message(
                _SCHEMA_ENUM, path=path, allowed=_json_value(spec["enum"]),
                received=_json_value(value)))
        if "minimum" in spec and value < spec["minimum"]:
            raise ArgError(_schema_message(
                _SCHEMA_MINIMUM, path=path, minimum=spec["minimum"], received=_json_value(value)))
        if "maximum" in spec and value > spec["maximum"]:
            raise ArgError(_schema_message(
                _SCHEMA_MAXIMUM, path=path, maximum=spec["maximum"], received=_json_value(value)))
        if "minLength" in spec and len(value) < spec["minLength"]:
            raise ArgError(_schema_message(
                _SCHEMA_MIN_LENGTH, path=path, minimum=spec["minLength"], received=len(value)))
        if "maxLength" in spec and len(value) > spec["maxLength"]:
            raise ArgError(_schema_message(
                _SCHEMA_MAX_LENGTH, path=path, maximum=spec["maxLength"], received=len(value)))
    check(schema, args, "arguments")
    return args


# --------------------------------------------------------------------------- #
# 転送(llmesh から移植)                                                        #
# --------------------------------------------------------------------------- #
class FramingError(ValueError):
    """フレームは来たが JSON として読めない(EOF とは区別する)。

    ``framing`` は、壊れた 1 通の枠の種類が分かればその種類(:data:`FRAMING_LINES` / :data:`FRAMING_HEADERS`)、
    分からなければ None。-32700 の返事をその枠で書く。"""

    def __init__(self, message: str, framing: str | None = None):
        super().__init__(message)
        self.framing = framing


#: 枠の種類。``FRAMING_LINES`` = MCP の stdio の決まり(1 行 1 通、改行区切りの JSON)、
#: ``FRAMING_HEADERS`` = Content-Length 枠(LSP 風。1.1.0 までの唯一の形で、自前のクライアントが使う)。
FRAMING_LINES = "lines"
FRAMING_HEADERS = "content-length"

#: 1 通の上限(バイト)。改行区切りの 1 行と、Content-Length 枠の本文の両方に効く。これを超える物は読まずに断る
#: (メモリを相手に握らせない)。
MAX_LINE_BYTES = 64 * 1024 * 1024

#: Content-Length 枠のヘッダ(見出し)の塊の上限: 行の数とバイトの総量。LSP 風の枠の見出しは Content-Length と
#: Content-Type の 2 行(数十バイト)。
MAX_HEADER_LINES = 16
MAX_HEADER_BYTES = 8 * 1024
_HEADER_NAME = re.compile(rb"[A-Za-z0-9][A-Za-z0-9-]*")
_DECIMAL = re.compile(rb"[0-9]{1,20}")
_SURROGATE_ESCAPE = re.compile(rb"\\u[dD][89a-fA-F]")

#: 断った Content-Length 枠の本文を読み捨てる 1 回の上限。本文全体は持たない。
_DISCARD_CHUNK = 1 << 20

def _refuse_constant(token: str):
    """``NaN`` / ``Infinity`` / ``-Infinity`` は JSON に無い(RFC 8259)。json.loads の既定は受けるので断る。"""
    raise ValueError("JSON に無い数 %s" % token)


def _refuse_duplicate_keys(pairs: list) -> dict:
    """同じ鍵が 2 回ある辞書は断る(json.loads の既定は後の方を取り、前の方を見た中継と解釈が割れる)。"""
    return reject_duplicate_keys(pairs)


def _has_unpaired_surrogate(value) -> bool:
    """読んだ JSON の文字列(dict の鍵も)に、対になっていないサロゲートがあるか。再帰しない。"""
    todo = [value]
    while todo:
        item = todo.pop()
        if isinstance(item, str):
            try:
                item.encode("utf-8")
            except UnicodeEncodeError:
                return True
        elif isinstance(item, dict):
            todo.extend(item.keys())
            todo.extend(item.values())
        elif isinstance(item, list):
            todo.extend(item)
    return False


def _loads_body(body: bytes):
    """本文を JSON として読む。読めない・深すぎる入れ子・NaN / Infinity・重複した鍵は FramingError(→ -32700)。

    ★2026-11-15(外部レビュー、Codex): json.loads の既定のまま読んでいて、``NaN`` / ``Infinity`` を数として受け、
    重複した鍵は後の方を取っていた。id が NaN の要求には、返事の側で ``"id": NaN``(JSON でない)を書いた。"""
    # ★2026-11-15: 深い入れ子を「json.loads の RecursionError を受ける」で断っていたが、Python 3.14 の json.loads は
    #   10 万段でも RecursionError を出さずに読む(同じ 1 通が 3.11 では -32700、3.14 では巨大な入れ子の値として
    #   先へ進み -32602 になった —— master の CI の py3.14 で発覚)。版に頼らず、読む前に深さを数えて断る。
    #   開き括弧の総数が上限以下なら深さも上限以下なので、数えない(普通の 1 通はここで終わる)。
    if isinstance(body, str):
        body = body.encode("utf-8", "surrogatepass")
    if body.count(b"[") + body.count(b"{") > MAX_JSON_DEPTH and json_depth(body) > MAX_JSON_DEPTH:
        raise FramingError("本文の入れ子が深すぎる(上限 %d 段)" % MAX_JSON_DEPTH)
    try:
        value = json.loads(body, parse_constant=_refuse_constant, object_pairs_hook=_refuse_duplicate_keys)
        # ★2026-11-22(独立レビュー): ``"\ud800"`` のような JSON は json.loads が文字列として
        #   返すが、応答の UTF-8 には書けない。本文にサロゲートの escape がある時だけ、
        #   木全体を明示のスタックで見る。
        if _SURROGATE_ESCAPE.search(body) and _has_unpaired_surrogate(value):
            raise FramingError("本文の文字列に対になっていないサロゲートがある")
        return value
    except RecursionError as exc:
        # ★2026-11-13: 3,000 段の入れ子 1 通でサーバが落ちていた(json.loads の RecursionError を受けていなかった)。
        raise FramingError("本文の入れ子が深すぎる") from exc
    except UnicodeDecodeError as exc:
        raise FramingError("本文が UTF-8 でない: %s" % exc) from exc
    except ValueError as exc:                          # JSONDecodeError と、上の 2 つの拒否
        raise FramingError("本文が JSON でない: %s" % exc) from exc


def read_framed(stdin) -> tuple[object, str] | None:
    """1 通を読み、``(本文, 枠の種類)`` を返す。EOF は None、壊れた 1 通は FramingError。

    ★2026-11-13: MCP の stdio の決まりは「1 行 1 通の JSON(改行区切り)」で、公式のクライアント
    (Claude Code / Claude Desktop / mcp の Python SDK)はこの形で話す。1.1.0 までは Content-Length 枠
    しか読まず、公式のクライアントの initialize に応えなかった。先頭の行が ``{`` か ``[`` で始まれば
    改行区切り、そうでなければ Content-Length 枠として読む(両方に応える)。

    本文は dict とは限らない(``null`` や配列も JSON として正しい)。型の検査は呼び出し側が行う ——
    ここで None を返すのは EOF だけ(``null`` の本文を EOF と取り違えて黙って終了していた)。

    Content-Length 枠の見出しは :data:`MAX_HEADER_LINES` 行・:data:`MAX_HEADER_BYTES` バイトまで、本文は改行区切りと
    同じ :data:`MAX_LINE_BYTES` まで。見出しは「名前: 値」の形で、同じ名前は 1 回だけ(大文字小文字を区別しない)。"""
    headers: dict[bytes, bytes] = {}
    content_lengths: list[bytes] = []
    head_lines = head_bytes = 0
    bad = None
    started = over_limit = False
    while True:
        # ★2026-11-22(独立レビュー): 1 行目が見出しでも 64 MiB まで読んでいた。まず見出しの
        #   上限まで読み、空白後の先頭が ``{`` / ``[`` の時だけ改行区切りの上限まで読み足す。
        raw = stdin.readline(MAX_HEADER_BYTES + 1)
        if not raw:
            return None
        line = raw.strip()
        if not started and line[:1] in (b"{", b"["):
            chunks = [raw]
            total = len(raw)
            while not raw.endswith(b"\n") and total <= MAX_LINE_BYTES:
                raw = stdin.readline(MAX_LINE_BYTES + 1 - total)
                if not raw:
                    break
                chunks.append(raw)
                total += len(raw)
            message_raw = b"".join(chunks)
            line_bytes = len(message_raw) - (2 if message_raw.endswith(b"\r\n") else
                                             1 if message_raw.endswith(b"\n") else 0)
            if line_bytes > MAX_LINE_BYTES:
                raise FramingError("1 通が長すぎる(上限 %d バイト)" % MAX_LINE_BYTES, FRAMING_LINES)
            try:
                return _loads_body(message_raw.strip()), FRAMING_LINES
            except FramingError as exc:
                exc.framing = FRAMING_LINES
                raise
        if not line:
            if not started:
                continue
            break
        if not started:
            first_name, first_sep, _first_value = line.partition(b":")
            if not first_sep or not _HEADER_NAME.fullmatch(first_name.strip().lower()):
                # ★2026-11-22(独立レビュー 2 回目): JSON object / array でない壊れた 1 行を見出しの
                #   塊の始まりとして、後続の改行区切り要求まで空行なしに読み捨てていた。この物理行の
                #   残りだけを捨てて断り、次の行は新しい 1 通として読む。
                while raw and not raw.endswith(b"\n"):
                    raw = stdin.readline(MAX_HEADER_BYTES + 1)
                raise FramingError("1 行目が JSON object / array でも「名前: 値」の見出しでもない")
        started = True
        head_lines += 1
        head_bytes += len(raw)
        complete_line = raw.endswith(b"\n")
        if not complete_line:
            while raw and not raw.endswith(b"\n"):
                raw = stdin.readline(MAX_HEADER_BYTES + 1)
        if head_lines > MAX_HEADER_LINES or head_bytes > MAX_HEADER_BYTES or not complete_line:
            if bad is None:
                bad = "Content-Length 枠の見出しが大きすぎる(上限 %d 行・%d バイト)" \
                      % (MAX_HEADER_LINES, MAX_HEADER_BYTES)
            over_limit = True
        if over_limit:
            continue
        name, sep, value = line.partition(b":")
        name = name.strip().lower()
        if not sep or not _HEADER_NAME.fullmatch(name):
            bad = bad or "見出しの行が「名前: 値」の形でない"
            continue
        value = value.strip()
        if name == b"content-length":
            content_lengths.append(value)
        if name in headers:
            bad = bad or "見出し %s が 2 回ある" % name.decode("ascii")
        else:
            headers[name] = value

    # ★2026-11-22(独立レビュー): 断った枠の本文を次の改行区切り要求として実行し、Content-Length
    #   の相手とも以後ずっと位置がずれた。形の正しい Content-Length が 1 つの値に決まる時は、
    #   上限外でも小さな塊でその本文を読み捨ててから断る。値が無い・非 10 進・複数に分かれる時は、
    #   本文の終わりを決められないので読み捨てない(fail-closed で -32700 にはする)。
    known_length = None
    if content_lengths and all(_DECIMAL.fullmatch(value) for value in content_lengths):
        lengths = {int(value) for value in content_lengths}
        if len(lengths) == 1:
            known_length = next(iter(lengths))
    if len(content_lengths) > 1:
        bad = bad or "見出し content-length が 2 回ある"
    if not content_lengths:
        bad = bad or "Content-Length ヘッダが無い"
    elif not all(_DECIMAL.fullmatch(value) for value in content_lengths):
        bad = bad or "Content-Length が 10 進の整数でない"
    length = known_length
    if length is not None and length <= 0:
        bad = bad or "Content-Length が正でない(%d)" % length
    if length is not None and length > MAX_LINE_BYTES:
        bad = bad or "1 通が長すぎる(Content-Length %d、上限 %d バイト)" % (length, MAX_LINE_BYTES)
    if bad is not None:
        remaining = max(0, length or 0)
        while remaining:
            chunk = stdin.read(min(remaining, _DISCARD_CHUNK))
            if not chunk:
                break
            remaining -= len(chunk)
        raise FramingError(bad, FRAMING_HEADERS)
    assert length is not None
    body = stdin.read(length)
    if len(body) < length:
        return None
    try:
        return _loads_body(body), FRAMING_HEADERS
    except FramingError as exc:
        exc.framing = FRAMING_HEADERS
        raise


def read_message(stdin) -> dict | None:
    """1 通を読む(枠の種類は返さない、従来の入口)。EOF は None、壊れた 1 通は FramingError。

    ★llmesh 版は両方 None にしていた。それだと「相手が切った」と「相手が壊れた JSON を
    送った」が同じに見え、後者に -32700 を返せない。"""
    got = read_framed(stdin)
    if got is None:
        return None
    msg, _framing = got
    if msg is None:
        raise FramingError("本文が JSON の null(要求でも通知でもない)")
    return msg


def write_message(stdout, msg: dict, *, framing: str = FRAMING_HEADERS) -> None:
    """1 通を書く。``framing`` が ``FRAMING_LINES`` なら 1 行の JSON + 改行(MCP の stdio の決まり)、
    既定は Content-Length 枠。**JSON に無い NaN / ±inf のトークンは決して書かない**(fail-closed)。

    ★2026-11-05(敵対的検証): ``json.dumps`` の既定 ``allow_nan=True`` は ``NaN`` / ``Infinity`` を
    そのまま出し、厳密な JSON の相手には壊れた本文になる。非有限の値が混ざった応答は、同じ id の
    -32603(内部エラー)に置き換えて書く(値を黙って null にもしない)。"""
    try:
        body = json.dumps(msg, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        _log("write_message", "non-finite value in response refused: %s" % exc)
        # ★2026-11-15(外部レビュー、Codex): この最後の網が allow_nan の既定(True)のままで、id が NaN の要求には
        #   ``"id": NaN`` をまた書いた。id は JSON-RPC の形(文字列・数・null)の時だけ返し、網も厳密に書く。
        message = ("内部エラー: 応答に UTF-8 で表せない文字が含まれていた" if isinstance(exc, UnicodeEncodeError)
                   else "内部エラー: 応答に JSON で表せない非有限の値(NaN / inf)が含まれていた")
        # ★2026-11-22(独立レビュー): 最後の網もサロゲートの id を再利用し、2 回目の符号化で落ちた。
        #   検査済み id で一度だけ作り、それでも書けなければ id null の固定 ASCII の -32603 に倒す。
        try:
            body = json.dumps(_err(_reply_id(msg.get("id") if isinstance(msg, dict) else None), -32603, message),
                              ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (ValueError, UnicodeEncodeError, TypeError):
            body = (b'{"jsonrpc":"2.0","id":null,"error":{"code":-32603,'
                    b'"message":"internal error: response was not UTF-8 JSON"}}')
    if framing == FRAMING_LINES:
        # json.dumps は改行をエスケープするので、本文に生の改行は入らない(1 行 1 通が保たれる)。
        stdout.write(body + b"\n")
    else:
        stdout.write(b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n")
        stdout.write(body)
    stdout.flush()


def _valid_id(req_id) -> bool:
    """JSON-RPC 2.0 の id の形(文字列・数・null)か。真偽値は数に数えない。float は有限の物だけ。"""
    if req_id is None:
        return True
    if isinstance(req_id, str):
        try:
            req_id.encode("utf-8")
        except UnicodeEncodeError:
            return False
        return True
    if isinstance(req_id, bool):
        return False
    if isinstance(req_id, int):
        return True
    return isinstance(req_id, float) and math.isfinite(req_id)


def _reply_id(req_id):
    """返事に書く id: 形の正しい id はそのまま、それ以外は null(JSON-RPC 2.0 の決まり)。"""
    return req_id if _valid_id(req_id) else None


def _ok(req_id, result) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _err(req_id, code: int, message: str, *, data: dict | None = None) -> dict:
    error = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": error}


def _log(*parts) -> None:
    """監査は stderr へ。stdout はプロトコル専用。"""
    print("[fullseye-mcp]", *parts, file=sys.stderr, flush=True)


# --------------------------------------------------------------------------- #
# tool の結果                                                                   #
# --------------------------------------------------------------------------- #
def _structured_summary(value: dict) -> str:
    """Make structured results useful to text-only MCP clients in at most 3 lines."""
    ok = value.get("ok", value.get("valid", value.get("verdict", "ok") not in ("failed", "error")))
    reason = value.get("reason") or value.get("verdict")
    first = ("ok" if ok else "error") + ((": " + str(reason)) if reason else "")
    lines = [first]
    missing = value.get("missing")
    if isinstance(missing, list) and missing:
        dropped = []
        for item in missing[:4]:
            if isinstance(item, dict):
                name = item.get("name", "?")
                reason_text = item.get("reason", "omitted")
                near = item.get("near") or []
                suffix = ("; near=" + ",".join(map(str, near[:3]))) if near else ""
                dropped.append("%s(%s%s)" % (name, reason_text, suffix))
            else:
                dropped.append(str(item))
        lines.append("missing=" + "/".join(dropped))
    count_parts = []
    for key in ("total", "returned", "count"):
        if key in value:
            count_parts.append("%s=%s" % (key, value[key]))
    for key in ("ops", "plans", "stages", "samples", "cards"):
        rows = value.get(key)
        if isinstance(rows, list):
            count_parts.append("%s=%d" % (key, len(rows)))
            names = [row.get("name") if isinstance(row, dict) else row for row in rows[:3]]
            names = [str(name) for name in names if name]
            if names:
                count_parts.append("top=" + ",".join(names))
            if key == "cards" and rows and isinstance(rows[0], dict):
                card = rows[0]
                if card.get("in_sort") or card.get("out_sort"):
                    count_parts.append("sort=%s→%s" % (card.get("in_sort", "?"), card.get("out_sort", "?")))
                if card.get("call"):
                    count_parts.append("call=" + str(card["call"]))
            break
    if value.get("op"):
        count_parts.append("op=" + str(value["op"]))
    candidates = value.get("candidates")
    if isinstance(candidates, list):
        names = []
        for candidate in candidates[:3]:
            if isinstance(candidate, dict):
                candidate = candidate.get("name") or candidate.get("op")
            if candidate:
                names.append(str(candidate))
        if names:
            count_parts.append("candidates=" + ",".join(names))
    if count_parts:
        lines.append(" ".join(count_parts))
    handle = value.get("handle")
    sort = value.get("sort") or value.get("out_sort")
    tail = [x for x in (("handle=" + str(handle)) if handle else "",
                        ("sort=" + str(sort)) if sort else "") if x]
    if value.get("hint"):
        tail.append("hint=" + str(value["hint"]))
    if value.get("next_tool"):
        tail.append("next_tool=" + str(value["next_tool"]))
    if value.get("next_call"):
        tail.append("next_call=" + str(value["next_call"]))
    error = value.get("error")
    if not isinstance(error, dict):
        errors = value.get("errors")
        error = errors[0] if isinstance(errors, list) and errors and isinstance(errors[0], dict) else None
    if isinstance(error, dict):
        tail.append("error=" + str(error.get("reason") or error.get("type") or "error"))
        if error.get("instead"):
            tail.append("instead=" + ",".join(map(str, error["instead"][:3])))
    fixes = value.get("fixes")
    if isinstance(fixes, list) and fixes and isinstance(fixes[0], dict) and fixes[0].get("call"):
        tail.append("fix=" + str(fixes[0]["call"]))
    if tail:
        lines.append(" ".join(tail))
    return "\n".join(lines[:4])


def tool_result(text: str, structured: dict | None, *, links: list | None = None,
                max_structured_bytes: int | None = None) -> dict:
    """本文(text)は必ず付け、typed tree は上限内なら付ける。超えたら**落としたと書く**。"""
    max_structured_bytes = _response_budget(max_structured_bytes)
    compact = get_system("mcp_body_mode") == "compact"
    is_card_listing = isinstance(structured, dict) and "cards" in structured and "missing" in structured
    if structured is not None and compact and (text.lstrip().startswith(("{","[")) or is_card_listing):
        text = _structured_summary(structured)
        if is_card_listing and structured.get("missing"):
            def _missing_line(item):
                near = item.get("near") or []
                suffix = ("。近い名前: " + ", ".join(map(str, near[:3]))) if near else ""
                if item.get("reason") == "budget_tokens":
                    return "%s(budget_tokens=%s に収まらない)" % (item.get("name"), structured.get("budget_tokens"))
                return "%s(知らない op%s)" % (item.get("name"), suffix)
            text = "落とした名前: " + " / ".join(
                _missing_line(x) for x in structured["missing"][:4]) + "\n" + text
    content: list[dict] = [{"type": "text", "text": text}]
    for lk in links or ():
        content.append(lk)
    result: dict = {"content": content, "isError": False}
    if structured is not None:
        try:
            encoded = json.dumps(structured, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (TypeError, ValueError, OverflowError) as exc:
            content[0]["text"] += "\n\n(structuredContent omitted: JSON encoding failed: %s)" % type(exc).__name__
            result["_meta"] = {"fullseye": {"structured_dropped": True,
                                             "reason": "json_encoding_failed"}}
            return result
        n = len(encoded)
        if n <= max_structured_bytes:
            result["structuredContent"] = structured
        else:
            note = ("\n\n(structuredContent は %d バイトで上限 %d を超えたため落とした。"
                    "本文と resource_link だけを返している —— 黙って切り詰めてはいない)"
                    % (n, max_structured_bytes))
            content[0]["text"] += note
            result["_meta"] = {"fullseye": {"structured_dropped": True, "bytes": n,
                                            "limit": max_structured_bytes}}
    return result


def _tool_error(text: str, structured: dict | None = None, *,
                max_structured_bytes: int | None = None) -> dict:
    max_structured_bytes = _response_budget(max_structured_bytes)
    if structured is not None and get_system("mcp_body_mode") == "compact" and text.lstrip().startswith(("{", "[")):
        text = _structured_summary(structured)
    r: dict = {"content": [{"type": "text", "text": text}], "isError": True}
    if structured is not None:
        n = len(json.dumps(structured, ensure_ascii=False).encode("utf-8"))
        if n <= max_structured_bytes:
            r["structuredContent"] = structured
        else:
            r["content"][0]["text"] += (
                "\n\n(structuredContent は %d バイトで上限 %d を超えたため落とした。"
                "本文だけを返している)" % (n, max_structured_bytes))
            r["_meta"] = {"fullseye": {"structured_dropped": True, "bytes": n,
                                        "limit": max_structured_bytes}}
    return r


def _file_link(path: str, name: str, mime: str, description: str) -> dict:
    return {"type": "resource_link", "uri": pathlib.Path(path).as_uri(),
            "name": name, "mimeType": mime, "description": description}


def _figure_link(fig: dict) -> dict:
    ext = fig["kind"]
    mime = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif"}[ext.rsplit(".", 1)[-1]]
    return _file_link(fig["path"], os.path.basename(fig["path"]), mime, fig["description"])


def _search_text(r: dict) -> str:
    lines = ["検索 %r: 該当 %d 件(%d 件返却%s)" % (
        r["query"], r["total"], r["returned"], "、切り詰め" if r["truncated"] else "")]
    lines.append("層別: " + ", ".join("%s=%d" % kv for kv in sorted(r["by_sources"].items())))
    for o in r["ops"]:
        io = ("%s → %s" % (o["in_sort"], o["out_sort"])) if o["in_sort"] or o["out_sort"] else "(型なし)"
        lines.append("- %s  [%s]  %s  %s%s" % (
            o["name"], "+".join(o["sources"]), io,
            ("halcon=%s " % o["halcon"]) if o["halcon"] else "",
            "ノートあり" if o["has_note"] else "ノートなし"))
        if o.get("next_call"):
            lines.append("  " + o["next_call"])
    return "\n".join(lines)


def _everyday_first(r: dict) -> None:
    """「PNG を表示する」「save the image」のような問いなら、その道具の呼び方を先頭に置く。ほかの問いは変えない。"""
    import fullseye_view_words
    from fullseye.opsearch import detect_lang
    rows = fullseye_view_words.rows(r.get("query") or "", "mcp", detect_lang(r["query"])) if (r.get("query") or "").strip() else []
    if rows:
        known = {row["name"]: row for row in r["ops"]}
        front = [dict(known.get(row["name"]) or {"name": row["name"], "sources": ["tool"], "in_sort": row["in_sort"], "out_sort": row["out_sort"],
                                                 "category": row["category"], "tier": "tool", "halcon": None, "dim": row["dim"], "has_note": False},
                      next_call=row["next_call"]) for row in rows]
        r["total"] += sum(row["name"] not in known for row in rows)
        if any(row["name"] not in known for row in rows):
            r["by_sources"] = dict(r["by_sources"], tool=sum(row["name"] not in known for row in rows))
        r["ops"] = front + [row for row in r["ops"] if row["name"] not in {x["name"] for x in rows}]


def _help_text(h: dict) -> str:
    if not h["found"]:
        if h.get("variants"):                      # the name exists, only the type is open: name the types
            return "%s: %s。版: %s" % (h["name"], h["reason"], ", ".join(
                "%s → %s" % (v["in_sort"], v["out_sort"]) for v in h["variants"]))
        return "%s: %s。近い名前: %s" % (h["name"], h["reason"], h.get("nearest") or [])
    head = "# %s  [%s]  %s → %s\n(本文 %d 文字、%s、出典 %s。図 %d 枚は resource_link)\n\n" % (
        h["name"], "+".join(h["sources"]), h["in_sort"], h["out_sort"],
        h["body_chars"], h["body_format"] or "本文なし", h["body_source"] or "-", len(h["figures"]))
    return head + (h["body"] or "(この op にはノートも Studio ヘルプも無い)")


def _help_of_every_variant(h: dict, cat, max_structured_bytes) -> dict:
    """One name, several typed operators (``fill_holes``: region or depth): the help of each of them.

    The tool takes only a name, so a refusal would leave the caller without a next step."""
    pages = [cat.help(h["name"], in_kind=v["in_sort"], out_kind=v["out_sort"]) for v in h["variants"]]
    pages = [p for p in pages if p["found"]]
    if not pages:
        return _tool_error(_help_text(h))
    texts, seen = [], set()
    for page in pages:
        same = page["body_source"] is not None and page["body_source"] in seen
        texts.append(_help_text(dict(page, body="(本文は上と同じ / same text as above)") if same else page))
        seen.add(page["body_source"])
    figures = {f["path"]: f for page in pages for f in page["figures"]}
    structured = {"found": True, "name": h["name"],
                  "variants": [{k: v for k, v in page.items() if k != "body"} for page in pages]}
    return tool_result("%s: 型の違う op が %d 個ある。全部を示す。\n\n" % (h["name"], len(pages)) + "\n\n".join(texts), structured,
                       links=[_figure_link(f) for f in figures.values()], max_structured_bytes=max_structured_bytes)


def _public_source(source: str) -> str:
    """``package:<絶対パス>`` / ``docs:<絶対パス>`` を、置き場所の名前とパッケージ・リポジトリの中の相対の場所にする。

    ★2026-11-13(報告 9): ホストの絶対パス(利用者名を含む)を MCP の相手に返していた。"""
    kind, _, path = str(source).partition(":")
    norm = path.replace("\\", "/")
    for marker in ("fullseye/data/", "docs/"):
        at = norm.rfind("/" + marker)
        if at >= 0:
            return "%s:%s" % (kind, norm[at + 1:])
    return "%s:%s" % (kind, os.path.basename(norm.rstrip("/")) or "?")


def _public_coverage(c: dict, *, detail: bool) -> dict:
    """catalog_coverage の応答: 既定は件数だけ(名前の一覧は detail=true)、出どころは相対の場所。"""
    out = dict(c, index_source=_public_source(c["index_source"]), notes_source=_public_source(c["notes_source"]))
    if not detail:
        for key in ("index_without_note", "registry_not_in_index", "index_not_in_registry", "ledger_without_note"):
            out[key] = len(c[key])
        out.pop("note_only_names", None)
    out["detail"] = detail
    return out


def _coverage_text(c: dict) -> str:
    return ("op 名 %d。層別: %s。索引にあってノート無し %d / レジストリにあって索引無し %d / "
            "索引にあってレジストリ無し %d / facade にあって索引無し %d / ノートだけ %d"
            % (c["total_names"], c["per_source"], *(
                v if isinstance(v, int) else len(v) for v in (
                    c["index_without_note"], c["registry_not_in_index"], c["index_not_in_registry"])),
               c["facade_not_in_index"], c["note_only"]))


def _stats_line(st: dict, vd: dict) -> str:
    if st.get("kind") == "array" and "min" in st:
        nums = "shape=%s min=%.4g max=%.4g mean=%.4g std=%.4g nonfinite=%d" % (
            st["shape"], st["min"], st["max"], st["mean"], st["std"], st["nonfinite"])
    elif st.get("kind") == "scalar":
        nums = "value=%g" % st["value"]
    else:
        nums = json.dumps({k: v for k, v in st.items() if k != "kind"}, ensure_ascii=False)[:160]
    return "判定=%s(%s)  %s" % (vd["verdict"], "; ".join(vd["reasons"]), nums)


# --------------------------------------------------------------------------- #
# 画像を扱う tool の本体                                                         #
# --------------------------------------------------------------------------- #
def _describe(meta: dict, arr, *, op_name=None, out_sort=None) -> tuple[dict, dict]:
    st = stats_of(arr)
    vd = verdict_of(st, op_name=op_name, out_sort=out_sort or meta.get("sort"))
    return st, vd


def _maybe_thumb(store: HandleStore, meta: dict, inp, out, *, vision: str, escalate: bool,
                 quantity: bool, tag: str) -> list[dict]:
    """自動昇格: auto は判定が ok でないときだけ、thumb は必ず、none は出さない。"""
    if vision == "none" or (vision == "auto" and not escalate):
        return []
    rgb = side_by_side(inp, out, out_is_quantity=quantity) if inp is not None else side_by_side(out, None, out_is_quantity=quantity)
    if rgb is None:
        return []
    path = store.write_thumb(meta["handle"], rgb, tag)
    why = "判定が ok でないので自動で付けた" if vision == "auto" else "要求により付けた"
    desc = ("入出力の対比(左が入力・右が出力、高さ %d px、%s)。%s"
            % (rgb.shape[0], "出力は viridis の疑似カラー" if quantity else "グレーのまま", why))
    return [_file_link(path, os.path.basename(path), "image/png", desc)]


def _read_image(a: dict, store: HandleStore) -> tuple[dict, object, dict, dict]:
    """Read and describe an image without changing the handle store / 登録前に読み、記述する。"""
    loaded = store.load(a["path"], color=bool(a.get("color", False)),
                        force_color=bool(a.get("force_color", False)), _register=False,
                        method=a.get("method"), weights=a.get("weights"))
    arr = loaded["_value"]
    _enforce_pixel_limit(arr, "load_image")
    st, vd = _describe(loaded, arr)
    return loaded, arr, st, vd


def _commit_loaded(store: HandleStore, loaded: dict) -> dict:
    """Register a successfully validated read / 検証済みの読み込みだけを登録する。"""
    meta = store.put(loaded["_value"], data_kind=loaded["sort"], provenance=loaded["provenance"],
                     sample_info=loaded.get("sample_info"))
    store.remember_source(meta["handle"], loaded)
    if loaded.get("note"):
        meta["note"] = loaded["note"]
        store._meta[meta["handle"]]["note"] = loaded["note"]
    return meta


def _image_result(a: dict, store: HandleStore, meta: dict, arr, st: dict, vd: dict) -> dict:
    links = _maybe_thumb(store, meta, None, arr, vision=a.get("vision", "auto"),
                         escalate=vd["escalate"], quantity=False, tag="load")
    structured = {"handle": meta["handle"], "sort": meta["sort"], "shape": meta["shape"],
                  "dtype": meta["dtype"], "provenance": meta["provenance"],
                  "stats": st, **vd, "dedup": bool(meta.get("dedup", False))}
    if meta.get("sample_info"):
        structured["sample_info"] = meta["sample_info"]
    if meta.get("note"):
        structured["note"] = meta["note"]
    text = "%s  sort=%s\n%s" % (meta["handle"], meta["sort"], _stats_line(st, vd))
    if meta.get("note"):
        text = _told_first(text, [meta["note"]])
    return tool_result(text, structured, links=links)


def _colour_file(path: str, store: HandleStore) -> bool:
    """画像ファイルが色を持つか(見出しだけを読む。分からなければ False)。"""
    try:
        from PIL import Image
        with Image.open(store._check_path(path)) as im:
            return im.mode in ("RGB", "RGBA", "CMYK", "YCbCr", "LAB", "HSV")
    except Exception:  # noqa: BLE001 - 言い添えるためだけの検査
        return False


_GREY_NOTE = ("the file is in colour; this handle is its grey version, with which most ops compute. "
              "For colour: fullseye_load_image(path=..., color=true)")


def _load_data(a: dict, store: HandleStore) -> dict:
    """Register numeric file contents together / 数値ファイルの中身をまとめて登録する。"""
    if a.get("color") or a.get("force_color") or a.get("show") or "method" in a or "weights" in a:
        raise ArgError("Color and show options are for pictures. Load a table or geometry file without them.")
    path, kind = a["path"], a.get("kind")
    ext = os.path.splitext(path)[1].lower()
    coordinates = {key: a[key] for key in ("unit", "up", "target_unit", "target_up") if key in a}
    if coordinates and (kind == "table" or ext not in tables._MESH_FORMATS):
        raise ArgError("Unit and up-axis options require a mesh file.")
    geometry = {}
    coordinate_system = None
    if kind == "table":
        value, label = tables.read_table(store, path, "The table")
        values = {"table": value}
    elif kind == "points" and path.lower().endswith(".npy"):
        value, label = tables.read_table(store, path, "The point cloud", kind="number", shape=(None, 3))
        values = {"points": value}
    else:
        values, label = tables.read_geometry(store, path)
        if "vertices" in values:
            step = values.pop("step", None)
            if step is not None:
                ext = tables.STEP_FORMATS[0]
            values["vertices"], coordinate_system = tables.mesh_coordinates(values["vertices"], ext, **coordinates)
            geometry = {**coordinate_system, "boundary_edges": values.pop("boundary_edges")}
            if step is not None:
                geometry["step"] = step
            if "omitted_attributes" in values:
                geometry["omitted_attributes"] = values.pop("omitted_attributes")
        if kind == "points" and "vertices" in values:
            values = {"points": values["vertices"]}
    if sum(value.nbytes for value in values.values()) > store.max_bytes:
        raise ArgError(f"The file's arrays together exceed the handle byte limit of {store.max_bytes}.")
    slots = len(values) + ("faces" in values)
    if slots > store.max_items:
        raise ArgError(f"The file needs {slots} handle slots. The store allows {store.max_items}.")
    sorts = {"vertices": "points", "faces": "matrix", "points": "points", "table": "matrix"}
    with store.transaction():
        result = {key: store.put(value, data_kind=sorts[key], provenance=[{"load": label, "field": key}],
                                 coordinates=coordinate_system if key in ("vertices", "points") else None)
                  for key, value in values.items()}
        if "faces" in values:
            # Reuse the part arrays already held by the store / 保存済みの頂点と面の配列を共有する。
            parts = tuple(store.get(result[key]["handle"])[1] for key in ("vertices", "faces"))
            result["mesh"] = store.put(parts, data_kind="mesh", provenance=[{"load": label}], coordinates=coordinate_system)
    text = "\n".join(f"{key}: {meta['handle']} ({meta['dtype']}, shape {meta['shape']})" for key, meta in result.items())
    structured = next(iter(result.values())) if len(result) == 1 else result
    if "mesh" in result:
        structured = {**result, "handle": result["mesh"]["handle"], "sort": "mesh"}
    if geometry:
        text += (f"\nMesh coordinates: unit {geometry['unit']}, up {geometry['up']}. "
                 f"Boundary edges: {geometry['boundary_edges']}.")
    if geometry.get("omitted_attributes"):
        text += "\nOmitted PLY attributes: " + json.dumps(geometry["omitted_attributes"], ensure_ascii=False)
    if "step" in geometry:
        step = geometry["step"]
        text += "\n" + "\n".join(_step_summary(step))
    return tool_result(text, {**structured, **geometry})


_WAV_SUFFIXES = (".wav", ".rf64", ".w64")


def _load_image(a: dict, store: HandleStore, course=None) -> dict:
    path = a["path"]
    import fullseye_view
    data_options = a.get("kind") or any(key in a for key in ("unit", "up", "target_unit", "target_up"))
    # A window may be named after its file (window:part.stl) / 窓の名前はファイル名と同じ事がある。
    if fullseye_view.source_window(path) is not None:
        if data_options:
            raise ArgError("The kind, unit and up-axis options are for files. Load a window without them.")
    elif not data_options and path.lower().endswith(_WAV_SUFFIXES):
        return _load_wav(a, store)
    elif data_options or os.path.splitext(path)[1].lower() in tables.GEOMETRY_FORMATS:
        return _load_data(a, store)
    said = []
    handle = _window_handle(a["path"], store, "color" if a.get("color") or a.get("force_color") else "image", said)
    if handle != a["path"]:                                      # path="window:before": その窓の絵
        if "method" in a or "weights" in a:
            raise ArgError("Load the window in color and apply rgb1_to_gray to choose a grey formula.")
        meta, arr = store.get(handle)
        if meta["sort"] in ("signal", "matrix") or meta["sort"] in _WINDOW_3D:
            size = " and ".join(" x ".join(map(str, np.shape(part))) for part in (arr if isinstance(arr, tuple) else (arr,)))
            raise ArgError("%s shows no picture. Its numbers have the handle %s (%s, %s)" % (a["path"], handle, meta["sort"], size))
        result = _image_result(a, store, meta, arr, *_describe(meta, arr))
        if said:
            result["structuredContent"]["note"] = "; ".join(said)
            result["content"][0]["text"] += "\nNote: %s." % "; ".join(said)
        view = arr
    else:
        try:
            loaded, arr, st, vd = _read_image(a, store)
            with store.transaction():
                meta = _commit_loaded(store, loaded)
                result = _image_result(a, store, meta, arr, st, vd)
        except (HandleError, ArgError) as exc:
            if "byte limit" not in str(exc) and "exceeds limit" not in str(exc):
                raise
            raise ArgError("%s. This limit is for pictures to compute with: %s. To show the file to the person in full: "
                           "fullseye_show(path=...)" % (exc, "without color=true (grey) it needs a third of it" if a.get("color")
                                                        or a.get("force_color") else "make the picture smaller first, or run the operators on "
                                                        "the file part by part with fullseye_run_tiled")) from None
        named = next((r["path"] for r in store.samples() if r["name"] == a["path"]), a["path"])
        if not a.get("color") and not a.get("force_color") and np.ndim(arr) == 2 and _colour_file(named, store):
            result["structuredContent"]["note"] = _GREY_NOTE
            result["content"][0]["text"] += "\nNote: " + _GREY_NOTE
        # 人にはファイルの絵をそのまま(色、透明、16 bit)見せる。ハンドルは灰色で読んでいることがある
        view = _viewable(a["path"], arr, store) if course is not None else None
    if course is not None:
        course.add(view, _provenance_label(meta) if handle != a["path"] else os.path.basename(str(a["path"])), source=meta["handle"])
    return result


def _load_wav(a: dict, store: HandleStore) -> dict:
    """Load WAV bytes under the checked roots. / 検査済みの根の下から WAV のバイト列を読む。"""
    import dsp

    if a.get("color") or a.get("force_color") or a.get("show"):
        raise ArgError("Load WAV without picture options, then apply read_wav_channels to the returned handle.")
    path = a["path"]
    if path == "sample:stereo.wav":
        import opassist

        recording = opassist.sample_input("read_wav_channels")[0][0]
        label = path
    else:
        try:
            stream, real = store.open_file(path)
        except files.Refused as exc:
            raise ArgError("Cannot open WAV: " + str(exc)) from None
        with stream:
            if not real.lower().endswith(_WAV_SUFFIXES):
                raise ArgError("The checked WAV path must end in .wav, .rf64 or .w64.")
            try:
                recording = np.frombuffer(dsp._read_wav_bytes(stream), dtype=np.uint8)
            except (OSError, ValueError) as exc:
                raise ArgError(safe_exception_detail(exc, roots=store.roots, include_type=False)) from None
        label = store.display_path(real)
    meta = store.put(recording, data_kind="file", provenance=[{"load": label}])
    return tool_result("WAV %s: pass this file handle to read_wav_channels." % meta["handle"], meta)


def _load_template(a: dict, store: HandleStore) -> dict:
    """Load a 2-D registration template without hidden global registration."""
    image_args = {"path": a["path"], "vision": a.get("vision", "auto")}
    loaded, arr, st, vd = _read_image(image_args, store)
    if loaded["sort"] != "image" or len(loaded["shape"]) != 2:
        raise ArgError("template must be a 2-D grayscale image; got sort=%s shape=%s" %
                       (loaded["sort"], loaded["shape"]))
    with store.transaction():
        meta = _commit_loaded(store, loaded)
        result = _image_result(image_args, store, meta, arr, st, vd)
    structured = result["structuredContent"]
    structured["role"] = "template"
    structured["next_call"] = ("fullseye_pipeline(handle=<scene_handle>, "
                               "template_handle=%s, stages=[{op:ncc_locate}])" %
                               structured["handle"])
    result["content"][0]["text"] += "\nrole=template; pass this handle as pipeline.template_handle"
    return result

def _measure_size(a: dict, store: HandleStore) -> dict:
    """The practical job ``fullseye size``: the same answer as the command, as JSON."""
    from fullseye.practical import size
    photo, *masters = [np.asarray(store.load(q, color=False, _register=False)["_value"]) for q in [a["path"], *a.get("masters", [])]]
    scale = {"mm_per_px": a["mm_per_px"]} if "mm_per_px" in a and not masters else None
    try:
        r = size.run(photo, a["items"], scale, masters or None, a.get("edge_tol"), a.get("anchor"), a.get("height_tol"), a.get("distance"), a.get("lens"))
    except ValueError as e:
        raise ArgError("fullseye_measure_size: %s" % size.say(e, a.get("lang", "ja"))) from e
    answer = size.plain(r, a.get("lang", "ja"))
    lines = [answer["verdict_text"]] + ["%s: %s  %s  %s" % (i["name"], i["value_text"], i["verdict_text"], i["reason"]) for i in answer["items"]] + answer["notes"]
    return {"content": [{"type": "text", "text": "\n".join(lines)}], "structuredContent": answer, "isError": False}


def _load_stack(a: dict, store: HandleStore) -> dict:
    arrays, provenance, notes, shapes = [], [], [], []
    pixels = 0; limit = int(get_system("mcp_stack_max_pixels"))
    for path in a["paths"]:
        meta = store.load(path, color=bool(a.get("color", False)),
                          force_color=bool(a.get("force_color", False)), _register=False)
        arr = meta["_value"]
        if np.ndim(arr) != 2:                                    # every sort of this tool is a list of (H,W) frames
            raise ArgError("load_stack: %s has the shape %s, but every frame of %s is one grey picture (H,W). For a picture file leave out "
                           "color and force_color; for a .npy with colours save one (H,W) array per frame, for example its grey version"
                           % (path, list(np.shape(arr)), a["data_kind"]))
        arrays.append(arr); provenance.extend(meta["provenance"])
        shapes.append((path, tuple(np.asarray(arr).shape)))
        if meta.get("note"):
            notes.append(meta["note"])
        pixels += int(np.asarray(arr).size)
        if pixels > limit:
            raise ArgError("load_stack total pixels %d exceeds limit %d" % (pixels,limit))
    if len({shape for _, shape in shapes}) > 1:
        details = ", ".join("%s=%s" % (path, list(shape)) for path, shape in shapes)
        raise ArgError(_schema_message(
            "Stack images have different shapes: {details} (pass images with one shape)",
            details=details))
    stack = np.stack(arrays)
    from fullseye.opsearch import normalize_data_kind
    sort = normalize_data_kind(a["data_kind"])
    meta = store.put(stack, data_kind=sort, provenance=provenance + [{"load_stack":len(arrays)}])
    if notes:
        meta["note"] = notes[0] if len(notes) == len(arrays) else "%d/%d files were gray and read as image" % (len(notes), len(arrays))
    return tool_result("%s sort=%s shape=%s" % (meta["handle"],sort,meta["shape"]), meta)


def _array_pixels(value) -> int:
    """Count ndarray elements in a possibly nested operation result once each."""
    seen: set[int] = set()

    def count(item) -> int:
        oid = id(item)
        if oid in seen:
            return 0
        if isinstance(item, np.ndarray):
            seen.add(oid)
            return int(item.size)
        if isinstance(item, dict):
            seen.add(oid)
            return sum(count(v) for v in item.values())
        if isinstance(item, (list, tuple)):
            seen.add(oid)
            return sum(count(v) for v in item)
        return 0

    return count(value)


def _value_nbytes(value) -> int:
    """Bounded-accounting size for a pipeline intermediate, including nested arrays.

    ハンドル置き場の上限と同じ数え方(:func:`fullseye.mcp.handles.value_nbytes`。2026-11-15 に置き場の側が
    ``len(repr(...))`` で表の中の配列を数えていなかったので、1 つにまとめた)。"""
    return value_nbytes(value)


def _enforce_pixel_limit(value, where: str) -> None:
    pixels = _array_pixels(value)
    limit = int(get_system("mcp_stack_max_pixels"))
    if pixels > limit:
        raise ArgError("%s output pixels %d exceeds limit %d" % (where, pixels, limit))


def _resolve_op(name: str, cat: Catalog, *, stage: int | None = None):
    """registry 層の op に解決する。無ければ近い名前を添えて拒否(黙って倒さない)。"""
    import ops
    from fullseye._name_upgrades import resolve
    from fullseye.opsearch import mcp_unavailable_text
    op, _ = resolve(name, ops._BY_NAME.get)
    if op is None:
        where = "段 %d: " % stage if stage else ""
        # ★2026-11-13: 台帳にある op にも「registry 層に無い」とだけ返し、「近い名前」に同じ名前を出していた。
        why = mcp_unavailable_text(
            name, available_tools=_profile_tool_names(os.environ.get("FULLSEYE_MCP_PROFILE", "full")))
        near = [x for x in cat.nearest(name) if x != name]
        raise ArgError("%sfullseye_apply で実行できる op ではない: %r(registry 層に無い)。%s%s"
                       % (where, name, (why + "。") if why else "", ("近い名前: %s" % near) if near else ""))
    from fullseye.opsearch import _graph
    edge = next((e for e in _graph()["edges"] if e["op"] == op.name), None)
    if edge is None or not edge.get("verified_executable"):
        where = "stage %d: " % stage if stage else ""
        reason = (edge or {}).get("not_executable_in_mcp", "not verified")
        raise ArgError("%sop is not verified for MCP execution: %r (%s)" % (where, name, reason))
    return ops._with_diagnostic_name(op, name)


def _check_sort(op, cur_sort: str, *, stage: int | None = None, prev: str = "ハンドル") -> None:
    """型契約を境界で守る。in_sort が合わなければ走らせない。"""
    from api import _GREYSCALE_COLOR_OPS

    if op.in_kind in ("any", cur_sort) or (cur_sort == "image" and op.name in _GREYSCALE_COLOR_OPS):
        return
    where = "(段 %d)" % stage if stage else ""
    fixes = _sort_mismatch_fixes(cur_sort, op.in_kind)
    candidates = [fix.get("stage") or fix.get("call") for fix in fixes
                  if fix.get("stage") or fix.get("call")]
    detail = ("。" + _schema_message(
        "Repair candidates: {candidates}", candidates=" / ".join(dict.fromkeys(candidates)))) if candidates else ""
    raise ArgError(
        "型の不一致%s: %s は %s を受けるが、%s は %s(変換 op を先に挟むこと)%s"
        % (where, op.diagnostic_name, op.in_kind, prev, cur_sort, detail),
        data={"reason": "sort_mismatch", "actual": [cur_sort], "expected": [op.in_kind],
              "fixes": fixes},
    )


def _out_sort(op, in_sort: str | None) -> str:
    """op が出す型。``out_sort == "any"``(素通し)は受けた型を保つ(engine._thread_sort と同じ)。"""
    if op.out_kind == "any" and in_sort:
        return in_sort
    return op.out_kind


def _resolve_pipeline_ref(ref: str, values: dict, store: HandleStore | None):
    """Resolve one pipeline reference for both validation and execution."""
    if not isinstance(ref, str):
        raise ArgError("pipeline reference must be a string: %r" % (ref,))
    if ref in values:
        return values[ref]
    if ref.startswith("fullseye://") and store is not None:
        return store.get(ref)
    raise ArgError("unknown pipeline reference: %s" % ref)


def physical_parameter_catalog() -> dict[str, dict[str, dict]]:
    """Named physical controls, mechanically enumerated from param_specs' op ledger."""
    from param_specs import _mcp_physical_param_specs
    return _mcp_physical_param_specs()


def _physical_value_to_knob(op: str, name: str, value: Any, spec: dict) -> float:
    """Validate a displayed physical value before converting it to an a/b knob."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ArgError(_schema_message(
            "{op}.{name} must be a finite number in {allowed} {unit}", op=op, name=name,
            allowed=_json_value(spec.get("choices") or [spec.get("min"), spec.get("max")]),
            unit=spec.get("unit") or ""))
    shown = float(value)
    choices = spec.get("choices")
    if choices:
        allowed = [float(x) for x in choices]
        if shown not in allowed:
            raise ArgError(_schema_message(
                "{op}.{name}={value} is outside the documented choices {allowed} {unit}; values are not rounded",
                op=op, name=name, value=_json_value(value), allowed=_json_value(allowed),
                unit=spec.get("unit") or ""))
        # 等幅でない choice(param_specs の half_then_thirds など)でも狂わないよう、param_specs の逆写像を通す(display = choice の添字)
        from param_specs import display_to_knob
        return display_to_knob(spec, allowed.index(shown))
    lo, hi = float(spec["min"]), float(spec["max"])
    if shown < lo or shown > hi:
        raise ArgError(_schema_message(
            "{op}.{name}={value} is outside the documented range (min={minimum}, max={maximum}) {unit}; values are not clipped",
            op=op, name=name, value=_json_value(value), minimum=lo, maximum=hi,
            unit=spec.get("unit") or ""))
    if spec.get("kind") == "int" and shown != round(shown):
        raise ArgError(_schema_message(
            "{op}.{name}={value} must be an integer in (min={minimum}, max={maximum}) {unit}",
            op=op, name=name, value=_json_value(value), minimum=int(lo), maximum=int(hi),
            unit=spec.get("unit") or ""))
    from param_specs import display_to_knob
    return display_to_knob(spec, shown)


def _named_knobs(op: str, params: dict | None, a: float = 0.5,
                 b: float = 0.5) -> tuple[float, float, dict]:
    """Resolve named physical params to knobs; unknown/conflicting values fail closed."""
    params = {key: value for key, value in (params or {}).items() if key not in operator_options.schema(op)}
    catalog = physical_parameter_catalog()
    declared = catalog.get(op, {})
    named = {key: value for key, value in params.items() if key in declared}
    unknown = sorted(set(params) - set(declared))
    if unknown:
        raise ArgError("%s has unknown named parameters %s; physical parameters are %s" %
                       (op, unknown, sorted(declared)))
    if not named:
        return float(a), float(b), {}
    knobs = {"a": float(a), "b": float(b)}
    used = {}
    for name, value in named.items():
        spec = declared[name]
        knob = spec["knob"]
        knobs[knob] = _physical_value_to_knob(op, name, value, spec)
        used[name] = {"value": value, "unit": spec.get("unit"), "knob": knob,
                      "range": spec.get("choices") or [spec.get("min"), spec.get("max")]}
    return knobs["a"], knobs["b"], used


def _public_options(op, params):
    options = {k: v for k, v in (params or {}).items() if k in operator_options.schema(op)}
    return operator_options.validate(op, options) if options else {}


def _check_by_default(op, options):
    from backend_safe import _COUNT_OPS

    if op in _COUNT_OPS:
        options.setdefault("check_connectivity", True)
    return options


def _count_obj_record(op, options):
    """MCP の個数を記録する。 / Collect MCP counts and apply the area cutoff to automatic notices."""
    if op != "count_obj" or options.get("check_connectivity") is False:
        return contextlib.nullcontext()
    from backend_safe import component_count_record

    return component_count_record(min_area=0 if options.get("check_connectivity") else 20)


#: 数 1 個を受ける入力(``measurement``)に繋げる型。registry の計測 op は ``feature`` で数を返す。
_SCALAR_INPUT_SORTS = frozenset({"measurement", "scalar"})
_SCALAR_COMPATIBLE_SORTS = frozenset({"measurement", "scalar", "feature"})
#: 台帳 op の文字列の引数に書ける文字(パスの区切り・ドライブ名・親フォルダを書けない)。
_ISOLATED_TEXT_RX = __import__("re").compile(r"[\w .+\-()%,=µ°]{1,80}")
_ISOLATED_MAX_ELEMENTS = 4096
_ISOLATED_MAX_DEPTH = 4
#: 画像の列の型。MCP の handle では (T,H,W) の配列、台帳 op の引数と返り値では 2-D 配列の list。
_SEQUENCE_SORTS = frozenset({"seq<image>", "images"})
#: ラベルの型。台帳 op は整数の配列だけを受ける(実数のラベルは閾値の前の画像の取り違えとして断る)。
_LABEL_SORTS = frozenset({"labels", "labels2d"})


def _stack_sequence(value, op: str):
    """台帳 op が返した画像の列(2-D 配列の list)を、MCP の handle の形 (T,H,W) にまとめる。

    形の揃わない列・2-D でない要素は、まとめずにそのまま返す(後の出力の検査が invalid_output で断る)。"""
    if isinstance(value, (list, tuple)) and value and all(
            isinstance(frame, np.ndarray) and frame.ndim == 2 and frame.dtype.kind in "biuf"
            and frame.shape == value[0].shape for frame in value):
        return np.stack([np.asarray(frame, dtype=np.float64) for frame in value])
    return value


def _is_isolated(edge: dict | None) -> bool:
    """隔離した子プロセス(:mod:`fullseye.mcp.opworker`)で走らせる台帳 op か。"""
    return bool(edge) and (edge.get("executor") or {}).get("isolation") == "worker"


def _isolated_limits() -> dict:
    """隔離実行 1 回の上限(呼ぶたびに fssystem を読む)。"""
    return {"time_limit_s": float(get_system("mcp_op_time_limit_s")),
            "memory_limit_bytes": int(get_system("mcp_op_memory_limit_bytes")),
            "max_pixels": int(get_system("mcp_stack_max_pixels")),
            "max_result_bytes": int(get_system("mcp_pipeline_max_intermediate_bytes"))}


_TEXT_NUMERIC_KINDS = {"text_or_number": "number", "text_or_int": "int"}

#: 出力の NaN が op の説明どおりの値である台帳 op(R077-MCP)。ray_fan: ケラレた光線の行は NaN
_NAN_IS_A_VALUE_OPS = frozenset({"ray_fan", "object_table", "object_select"})  # object_*: a region too small for the item, with the reason

#: 台帳の kind では op が受ける形を書ききれない引数(R077-MCP)。text は知らない照準の名前を通し、text_or_list は厚みつきの
#: 層の列と {"R": r} を断る。形はここで持ち、kind が何であっても op と引数の名前で引く。
#: The ledger kind cannot spell these forms, so they are looked up by op and parameter name whatever the kind is.
#: aim: raytrace の照準の名前。coating(s): raytrace3d の膜の指定(名前・層の列・{"R": r} など)
_AIM_PARAMS = frozenset({("spot_stats", "aim"), ("spot_diagram", "aim"), ("ray_fan", "aim"), ("ray_bundle", "aim"),
                         ("opd_samples", "aim")})
_AIM_MODES = ("paraxial", "stop")
#: 条件の文(object_select の where)は短い名前の規則にない < > [ ] ! を使う。使える文字と長さを決め、文としても自前の読み取り
#: (selectcond。eval は使わない)で読めた物だけを通す / A condition needs < > [ ] !: limited characters and length, and it must parse.
_CONDITION_PARAMS = frozenset({("object_select", "where")})
_CONDITION_RX = __import__("re").compile(r"[A-Za-z0-9_ .,+\-*%()\[\]<>=!]{1,400}")
_COATING_PARAMS = frozenset({("surface_reflectance", "coating"), ("ghost_analysis", "coatings"),
                             ("ghost_image", "coatings")})
_COATING_FORMS = ('None, "bare", a material name (a quarter-wave layer, e.g. "MGF2"), a layer list '
                  '[["MGF2", 100.0], ...] (material, thickness in nm, from the incident side, at most %d layers), '
                  '{"R": r} with r in 0 .. 1, or {"quarter_wave": material, "design_wavelength_um": w}'
                  % _ISOLATED_MAX_ELEMENTS)


def _coating_problem(value, per_record: bool) -> bool:
    """True when *value* is not a coating form that raytrace3d takes (or, with *per_record*, {record index: form})."""
    def name_ok(v):
        return isinstance(v, str) and bool(_ISOLATED_TEXT_RX.fullmatch(v)) and ".." not in v

    def num_ok(v, lo=None, hi=None):
        # NaN・無限大・1e15 を超える数を断る(float() を通さないので巨大な整数でもあふれない)
        # Refuses NaN, infinity and |v| > 1e15 without float(), which a huge integer would overflow.
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not abs(v) <= 1e15:
            return False
        return (lo is None or v >= lo) and (hi is None or v <= hi)

    def one(v):
        if v is None or name_ok(v):
            return True
        if isinstance(v, dict):
            if set(v) == {"R"}:
                return num_ok(v["R"], 0.0, 1.0)
            if "quarter_wave" in v and set(v) <= {"quarter_wave", "design_wavelength_um"}:
                return name_ok(v["quarter_wave"]) and ("design_wavelength_um" not in v
                                                       or num_ok(v["design_wavelength_um"], 0.0) and v["design_wavelength_um"] > 0)
            return False
        if isinstance(v, list):
            return len(v) <= _ISOLATED_MAX_ELEMENTS and all(
                isinstance(l, list) and len(l) == 2 and name_ok(l[0]) and num_ok(l[1], 0.0) for l in v)
        return False

    if one(value):
        return False
    if per_record and isinstance(value, dict) and value:
        return not all(isinstance(k, str) and k.isdecimal() and one(v) for k, v in value.items())
    return True


def _check_isolated_param(op: str, row: dict, value) -> str | None:
    """台帳 op の引数 1 個を、台帳の仕様(``opassist.param_spec`` 由来の kind / choices / 単位)で検査する。

    問題が無ければ None、あれば理由の文。信頼境界: 数は有限、列は 4096 要素・4 段まで、文字列は短い名前だけ
    (パスを書けない)。値は丸めず・切り詰めず、合わなければ断る。"""
    kind = row.get("kind") or "number"
    unit = (" [%s]" % row["unit"]) if row.get("unit") else ""
    name = "%s.%s" % (op, row["name"])
    if (op, row.get("name")) in _AIM_PARAMS:
        if value is None or value in _AIM_MODES:
            return None
        # 短い名前だけを書き戻す(断りの文の長さを値に任せない) / Echo a short name only: the value must not size the text.
        got = "=%r" % value if isinstance(value, str) and _ISOLATED_TEXT_RX.fullmatch(value) else ""
        return "%s%s is not one of %s (or null for the system's own aim)" % (name, got, list(_AIM_MODES))
    if (op, row.get("name")) in _COATING_PARAMS:
        if not _coating_problem(value, per_record=row.get("name") == "coatings"):
            return None
        return "%s must be %s%s" % (name, _COATING_FORMS,
                                    ", or {record index: one of these}" if row.get("name") == "coatings" else "")
    if (op, row.get("name")) in _CONDITION_PARAMS:
        if not isinstance(value, str) or not _CONDITION_RX.fullmatch(value):
            return ('%s must be a condition as text, e.g. "area > 200 and circularity > 0.8" (names, numbers, < <= > >= == !=, in [a, b], '
                    "and, or, not, parentheses; at most 400 characters)" % name)
        import selectcond
        try:
            selectcond.condition(value)
        except ValueError as e:
            return "%s: %s" % (name, str(e)[:300])
        return None
    if value is None:
        if row.get("required") or row.get("default", None) is not None:
            return "%s must not be null (omit it to use the default %r)" % (name, row.get("default"))
        return None
    if row.get("name") == "device" and value != "cpu":
        # GPU のメモリは子の見張り(作業プロセスのメモリの増分)では縛れないので、MCP からは CPU だけ
        return "%s=%r: the MCP op worker runs on the CPU only (omit it or pass \"cpu\")" % (name, value)
    if kind == "choice":
        choices = list(row.get("choices") or [])
        return None if value in choices else "%s=%r is not one of %s" % (name, value, choices)
    if kind == "bool":
        return None if isinstance(value, bool) else "%s must be true or false" % name
    if kind in _TEXT_NUMERIC_KINDS:
        kind = "text" if isinstance(value, str) else _TEXT_NUMERIC_KINDS[kind]
    if kind in ("text", "text_list", "text_or_list"):
        def short_name(item):
            return isinstance(item, str) and _ISOLATED_TEXT_RX.fullmatch(item) and ".." not in item

        if kind != "text_list" and short_name(value):
            return None
        if kind != "text":
            if isinstance(value, list) and len(value) <= _ISOLATED_MAX_ELEMENTS and all(map(short_name, value)):
                return None
            allowed = "a short name or a list of short names" if kind == "text_or_list" else "a list of short names"
            return "%s must be %s (at most %d list elements)" % (name, allowed, _ISOLATED_MAX_ELEMENTS)
        return ("%s must be a short name (letters, digits, space, _ . + - ( ) %% , =; at most 80 characters); "
                "default %r" % (name, row.get("default")))
    if kind not in ("int", "number"):
        return "%s cannot be passed as an MCP parameter with a non-null value" % name
    count = [0]

    def numeric(item, depth) -> bool:
        if isinstance(item, bool):
            return False
        if isinstance(item, int) and abs(item) > 10 ** 15:       # before float(): a number of 400 digits does not fit there
            return False
        if isinstance(item, (int, float)):
            count[0] += 1
            if kind == "int" and not (isinstance(item, int) or float(item).is_integer()):
                return False
            return math.isfinite(float(item)) and abs(float(item)) <= 1e15 and count[0] <= _ISOLATED_MAX_ELEMENTS
        if isinstance(item, list) and depth < _ISOLATED_MAX_DEPTH:
            return all(numeric(x, depth + 1) for x in item)
        return False

    if numeric(value, 0):
        return None
    return ("%s must be a finite %s%s, or a list of them (at most %d elements, %d levels); default %r"
            % (name, "integer" if kind == "int" else "number", unit, _ISOLATED_MAX_ELEMENTS, _ISOLATED_MAX_DEPTH,
               row.get("default")))


def _scalar_of(value, where: str) -> float:
    """数 1 個を受ける入力へ渡す値を、有限の数 1 個として取り出す(合わなければ ArgError)。"""
    if isinstance(value, dict) and set(value) >= {"value"} and len(value) <= 3:
        value = value["value"]
    arr = np.asarray(value)
    if arr.dtype.kind not in "biuf" or arr.size != 1:
        raise ArgError("%s must be one number; got %s with %d element(s)" % (where, arr.dtype, arr.size))
    number = float(arr.reshape(-1)[0])
    if not math.isfinite(number):
        raise ArgError("%s must be finite" % where)
    if arr.dtype.kind in "iu" and int(number) != int(arr.reshape(-1)[0]):
        raise ArgError("%s = %d cannot be handed on exactly: this input is a decimal number, and whole numbers are exact there up to "
                       "2**53" % (where, int(arr.reshape(-1)[0])))
    return number


_UNIT_SUFFIXES = (("_per_mm", "1/mm"), ("_um", "µm"), ("_nm", "nm"), ("_mm", "mm"), ("_cm", "cm"), ("_deg", "°"),
                  ("_px", "px"), ("_hz", "Hz"), ("_ms", "ms"), ("_s", "s"), ("_rad", "rad"))


def _unit_of_key(key: str) -> str | None:
    """結果の表の鍵の名前から単位を読む(``height_mm`` → mm、``mm_per_px`` → mm/px)。名前に無ければ None。"""
    if "_per_" in key:
        head, _, tail = key.rpartition("_per_")
        num = head.rsplit("_", 1)[-1]
        if num in ("mm", "um", "nm", "px", "deg", "cm", "m", "lp", "cycles") and tail.isalpha():
            return "%s/%s" % (num, tail)
    for suffix, unit in sorted(_UNIT_SUFFIXES, key=lambda kv: -len(kv[0])):
        if key.endswith(suffix):
            return unit
    return None


def _array_field_sort(arr: np.ndarray) -> str:
    """表の中の配列に付ける型(次の pipeline の handle に渡せるように)。決められない形は ``any``。"""
    if arr.dtype.kind == "f" and arr.ndim == 2:
        return "image"
    if arr.dtype.kind == "f" and arr.ndim == 3 and arr.shape[-1] == 3:
        return "color"
    if arr.dtype.kind == "f" and arr.ndim == 1:
        return "signal"
    return "any"


def _summarize_value(value, store: HandleStore, *, provenance: list, max_bytes: int = 6000,
                     preserve_handle: str | None = None) -> dict:
    """台帳 op の結果(表・数・配列の木)を、上限つきの JSON の要約にする。

    返り値 ``{"value": 木, "units": {鍵: 単位}, "handles": [{key, handle, sort, shape}], "truncated": bool}``。
    数は有限だけを書く(非有限は ``null`` にして ``non_finite`` に鍵を残す)。17 要素以上の配列は値を載せず、
    形・最小・最大とハンドル(2-D の実数配列は ``image`` なので、次の pipeline の handle に渡せる)を返す。"""
    units: dict[str, str] = {}
    handles: list[dict] = []
    non_finite: list[str] = []
    state = {"rows": 10, "keys": 48, "truncated": False}

    def conv(item, key: str, depth: int):
        if isinstance(item, np.generic):
            item = item.item()
        if item is None or isinstance(item, (bool, str)):
            return item if not isinstance(item, str) or len(item) <= 200 else item[:200] + "…"
        if isinstance(item, int):
            return item
        if isinstance(item, float):
            if not math.isfinite(item):
                non_finite.append(key)
                return None
            return item
        if isinstance(item, complex):
            return {"re": conv(item.real, key, depth), "im": conv(item.imag, key, depth)}
        if isinstance(item, np.ndarray):
            if item.size <= 16 and item.dtype.kind in "biuf":
                return conv(item.tolist(), key, depth)
            desc: dict = {"array": list(item.shape), "dtype": str(item.dtype)}
            if item.size and item.dtype.kind in "biuf":
                finite = item[np.isfinite(item)] if item.dtype.kind == "f" else item
                if finite.size:
                    desc["min"], desc["max"] = float(finite.min()), float(finite.max())
            sort = _array_field_sort(item)
            # Keep the complete pipeline value alive when the quota is too
            # small for optional field handles.  The fields remain readable
            # through fullseye_inspect(value_handle).
            if preserve_handle is not None:
                available = int(store.max_items) - len(store._meta)
                if available <= 0 or preserve_handle not in store._meta:
                    desc["handle"] = None
                    desc["handle_reason"] = "quota_reserved_for_value_handle"
                    return desc
                checkpoint = store.checkpoint()
            try:
                meta = store.put(item, data_kind=sort, provenance=provenance + [{"field": key}])
                if preserve_handle is not None and preserve_handle not in store._meta:
                    store.restore(checkpoint)
                    desc["handle"] = None
                    desc["handle_reason"] = "quota_reserved_for_value_handle"
                    return desc
                desc["handle"], desc["sort"] = meta["handle"], sort
                handles.append({"key": key, "handle": meta["handle"], "sort": sort, "shape": list(item.shape)})
            except HandleError:
                desc["handle"] = None
            return desc
        if isinstance(item, dict):
            if depth >= 6:
                state["truncated"] = True
                return {"_omitted": "nested table"}
            out = {}
            for n, (k, v) in enumerate(item.items()):
                k = str(k)
                if n >= state["keys"]:
                    out["_omitted_keys"] = len(item) - n
                    state["truncated"] = True
                    break
                unit = _unit_of_key(k)
                if unit:
                    units[k] = unit
                out[k] = conv(v, k, depth + 1)
            return out
        if isinstance(item, (list, tuple)):
            if depth >= 6:
                state["truncated"] = True
                return ["…"]
            rows = [conv(v, key, depth + 1) for v in item[:state["rows"]]]
            if len(item) > state["rows"]:
                rows.append({"_omitted_rows": len(item) - state["rows"]})
                state["truncated"] = True
            return rows
        state["truncated"] = True
        return "<%s>" % type(item).__name__

    for rows, keys in ((10, 48), (4, 24), (2, 12)):
        state.update(rows=rows, keys=keys, truncated=False)
        units.clear(); del handles[:]; del non_finite[:]
        tree = conv(value, "value", 0)
        if len(json.dumps(tree, ensure_ascii=False).encode("utf-8")) <= max_bytes:
            break
    else:
        tree = {"_omitted": "result is larger than %d bytes; read it with fullseye_inspect / fullseye_export_json "
                            "on value_handle" % max_bytes}
        state["truncated"] = True
    out = {"value": tree, "units": dict(units), "handles": list(handles), "truncated": bool(state["truncated"])}
    if non_finite:
        out["non_finite"] = sorted(set(non_finite))
    return out


def _compare_recordings(a: dict, store: HandleStore, max_structured_bytes: int) -> dict:
    """Lead with the comparison decision and sensitivity. / 比較結果と検出限界を先に示す。"""
    from acoustics import compare_recordings

    before, after = (store.get(a[key]) for key in ("before", "after"))
    if before[0]["sort"] != "signal" or after[0]["sort"] != "signal":
        raise ArgError("Pass two signal handles containing calibrated mono samples in Pa.")
    params = {key: a[key] for key in a.keys() - {"before", "after"}}
    try:
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always", UserWarning)
            out = compare_recordings(before[1], after[1], **params)
    except (ValueError, OverflowError) as exc:
        raise ArgError(str(exc)) from exc

    if out["status"] == "ok":
        common = "Common shift found." if out["common_changed"] else "No common shift found."
        lines = [out["summary"], common]
    else:
        lines = [f"Cannot tell. {out['reason']} Statistical minimum per recording: {out['required_duration_s']:g} s."]
    if "notice" in out:
        lines.append(out["notice"])
    lines.extend(str(warning.message) for warning in captured)
    lines.append("Each band in Hz | smallest resolvable rise / fall in dB (strict thresholds):")
    omitted = 0
    limit = max_structured_bytes - sum(len(line) + 1 for line in lines)
    for low, high, rise, fall in zip(a["edges_hz"][:-1], a["edges_hz"][1:], out["rise_limit_db"],
                                     out["fall_limit_db"], strict=True):
        thresholds = f"> {rise:+.9g} / < {fall:+.9g}" if np.isfinite(rise) else "unavailable"
        row = f"{low:.9g}–{high:.9g} | {thresholds}"
        if limit < len(row.encode("utf-8")) + 1:
            omitted += 1
            continue
        limit -= len(row.encode("utf-8")) + 1
        lines.append(row)

    with store.transaction():
        provenance = [{"tool": "fullseye_compare_recordings", "inputs": [a["before"], a["after"]]}]
        handle = store.put(out, data_kind="table", provenance=provenance)["handle"]
        summary = _summarize_value(out, store, provenance=provenance, preserve_handle=handle)
        if omitted:
            lines.append(f"{omitted} more bands in the complete result.")
        lines.append(f"Complete result: {handle}")
        structured = {"status": out["status"], "value_handle": handle, **summary}
        return tool_result("\n".join(lines), structured, max_structured_bytes=max_structured_bytes)


def _summary_lines(summary: dict, limit: int = 40) -> list[str]:
    """:func:`_summarize_value` の要約を、人と文字だけのクライアントが読める行にする(単位つき)。"""
    units = summary.get("units", {})
    lines: list[str] = []

    def cell(v) -> str:
        if isinstance(v, float):
            return "%.6g" % v
        if isinstance(v, dict) and "array" in v:
            rng = (" min=%.4g max=%.4g" % (v["min"], v["max"])) if "min" in v else ""
            return "array shape=%s%s%s" % (v["array"], rng,
                                           (" handle=%s sort=%s" % (v["handle"], v.get("sort"))) if v.get("handle") else "")
        if isinstance(v, (dict, list)):
            return json.dumps(v, ensure_ascii=False)[:160]
        return str(v)

    tree = summary.get("value")
    if isinstance(tree, dict):
        for key, v in tree.items():
            unit = (" " + units[key]) if key in units and not isinstance(v, (dict, list)) else ""
            if isinstance(v, list) and v and all(isinstance(r, dict) for r in v):
                lines.append("%s (%d rows shown):" % (key, sum("_omitted_rows" not in r for r in v)))
                for n, row in enumerate(v[:5], 1):
                    if "_omitted_rows" in row:
                        lines.append("  … +%d rows" % row["_omitted_rows"])
                    else:
                        lines.append("  %d. %s" % (n, ", ".join(
                            "%s=%s%s" % (k, cell(x), (" " + units[k]) if k in units else "")
                            for k, x in list(row.items())[:8])))
            else:
                lines.append("%s = %s%s" % (key, cell(v), unit))
    else:
        lines.append("value = %s%s" % (cell(tree), (" " + units["value"]) if units.get("value") else ""))
    if summary.get("truncated"):
        lines.append("(要約は一部を省いた。全体は value_handle を fullseye_inspect / fullseye_export_json で読む)")
    return lines[:limit]


#: 本文に値を書く配列の大きさの上限(要素の数)。これより大きい配列は形と範囲だけを書く。
_ARRAY_TEXT_MAX_VALUES = 128


def _array_lines(out: np.ndarray, sort: str) -> list[str]:
    """配列を返した台帳 op の結果の本文の行: 型・形・値の範囲、小さい配列は値(6 桁)も。

    ★2026-11-15: 配列の結果の本文は「判定=ok value=None」だけで、値は structuredContent にしか無かった
    (lighting_sweep の角度とコントラストの組が本文から読めない)。handle は呼ぶ側が、残る物にだけ書き足す。"""
    head = "%s shape=%s" % (sort, list(out.shape))
    numeric = out.dtype.kind in "biuf"
    listed = numeric and 0 < out.size <= _ARRAY_TEXT_MAX_VALUES
    finite = out
    if out.dtype.kind == "f" and not np.isfinite(out).all():
        finite = out[np.isfinite(out)]
    if numeric and finite.size:
        head += " min=%.6g max=%.6g" % (float(finite.min()), float(finite.max()))
    if numeric and finite.size < out.size:                                  # R077-MCP: ray_fan の NaN の行
        head += " nonfinite=%d%s" % (out.size - finite.size, " (null below)" if listed else "")
    lines = [head]
    if listed:
        exact = out.dtype.kind in "iu" and max(abs(int(out.min())), abs(int(out.max()))) > 2 ** 53     # a label of 64 bits
        lines.append("values = %s" % json.dumps(_nan_as_null((out if exact else np.round(out.astype(np.float64), 6)).tolist()),
                                                separators=(",", ":")))
    return lines


def _nan_as_null(item):
    """tolist() の木の NaN・無限大を None にする(JSON に書けるように。R077-MCP)。"""
    if isinstance(item, list):
        return [_nan_as_null(x) for x in item]
    if isinstance(item, float) and not math.isfinite(item):
        return None
    return item


#: 数 1 個を返す台帳 op の値の単位(鍵の名前から読めない物)。
_ISOLATED_VALUE_UNITS = {"pixel_to_world": "mm", "mm_per_px_from_reference": "mm/px"}
#: registry の計測 op の値の単位(OP_CARDS の要約の言い方から読む。読めなければ書かない)。
_SUMMARY_UNIT_RULES = ((__import__("re").compile(r"\bin pixels\b|\[px\]|distance .* in pixels", __import__("re").I), "px"),
                       (__import__("re").compile(r"number of connected components", __import__("re").I), "count"))


def _largest_component_only(op) -> bool:
    """registry の領域特徴の op が、最大の連結成分 1 つだけを測るか(ops の領域特徴の工場の metric で決まる)。"""
    fn = op.fn
    for _ in range(4):                      # _safe(...) などの包みを、閉包の fn をたどって外す
        code = getattr(fn, "__code__", None)
        if code is None or not fn.__closure__ or "metric" in code.co_freevars or "fn" not in code.co_freevars:
            break
        fn = fn.__closure__[code.co_freevars.index("fn")].cell_contents
    code = getattr(fn, "__code__", None)
    if code is None or "metric" not in code.co_freevars or not fn.__closure__:
        return False
    metric = fn.__closure__[code.co_freevars.index("metric")].cell_contents
    # count / area_center / area は領域全体、それ以外は _largest_label の最大の成分だけ(ops.py の工場)
    return isinstance(metric, str) and metric not in ("count", "area_center", "area")


def _measure_note(op_name: str, args: list) -> dict:
    """registry の計測 op の値に付ける意味・単位・測った範囲(★2026-11-13、報告 8: 46.3 が単位も意味も無く返り、
    それが 10 片に切れた傷の最大の 1 片の弦だと結果からは分からなかった)。"""
    import ops
    op = ops._BY_NAME.get(op_name)
    if op is None:
        return {}
    note: dict = {}
    summary = _op_summary(op_name) or ""
    if summary:
        note["meaning"] = summary.split(" — ")[0].split(". ")[0][:200]
    for rx, unit in _SUMMARY_UNIT_RULES:
        if rx.search(summary):
            note["unit"] = unit
            break
    if _largest_component_only(op) and args and isinstance(args[0], np.ndarray) and args[0].ndim == 2:
        from scipy import ndimage
        n = int(ndimage.label(args[0] > 0.5, structure=np.ones((3, 3)))[1])
        note["measured"] = {"scope": "largest_connected_component", "components_in_input": n}
    return note


#: 判定 ok の範囲(★2026-11-13、C)。同じ画像に 4 通りの処理で 1.0 / 46.3 / 75.0 / 1285.0 が全部 ok で返り、
#: ok が「値が正しい」と読まれていた。判定は出力の形だけを見る。
def _verdict_scope_text(profile: str | None = None) -> str:
    """Describe the shape-only verdict without advertising tools outside the profile."""
    profile = profile or os.environ.get("FULLSEYE_MCP_PROFILE", "full")
    base = "判定 ok は出力の形(有限・空でない・定数でない)を見ただけで、値の正しさではない"
    if profile == "full":
        return base + "(利用者の画像に真値は無い。真値で確かめるのは fullseye_make_task / fullseye_score_pipeline の合成の課題)"
    return base + "(利用者の画像に真値は無い。真値で確かめる道具は full profile にあり、FULLSEYE_MCP_PROFILE=full で使える)"


def _ok_cautions(records: list, a: dict, store: HandleStore) -> list[str]:
    """判定 ok の結果に付ける注意(明らかな異常だけ。見つからなければ空)。"""
    from .handles import HandleError
    cautions: list[str] = []
    ok = [r for r in records if r.get("status") == "ok"]
    blind = _input_independent_ops()
    for r in ok:
        cautions.extend(_unused_knob_cautions(r.get("op"), r.get("a", 0.5), r.get("b", 0.5)))
        if a.get("handle") and r.get("op") in blind:
            cautions.append("段 %d %s は入力の中身を読まない op(結果は入力の画像に依らない)" % (r["stage"], r["op"]))
    last = next((r for r in reversed(ok) if r.get("value_handle")), None)
    if last is not None and last.get("unit") == "px" and a.get("handle"):
        try:
            value = float(np.asarray(store.get(last["value_handle"])[1], dtype=np.float64).reshape(-1)[0])
            shape = np.shape(store.get(a["handle"])[1])
        except (HandleError, TypeError, ValueError, IndexError):
            return cautions
        if len(shape) >= 2:
            diagonal = math.hypot(shape[0], shape[1])
            if math.isfinite(value) and value >= 0.9 * diagonal:
                cautions.append("値 %.1f px は画像の対角 %.1f px とほぼ同じ(物ではなく画像全体や枠を測った疑い)"
                                % (value, diagonal))
    return cautions


def _op_summary(name: str) -> str | None:
    """op の 1 行の説明(OP_CARDS の summary)。結果に「何を計算したか」を添えるのに使う。"""
    try:
        from fullseye.opsearch import PKG_CARDS, _load_data
        key = "cards_by_name"
        cache = _op_summary.__dict__
        if key not in cache:
            cache[key] = {c["name"]: c.get("summary") for c in _load_data(PKG_CARDS)["ops"]}
        return cache[key].get(name)
    except (FileNotFoundError, ValueError, KeyError):
        return None


def _run_isolated_stage(edge: dict, args: list, params: dict, *, sample_info=None):
    """隔離した子プロセスで台帳 op を 1 つ走らせる。``(値, 情報)`` を返す。上限と失敗は例外で返す。"""
    from .opworker import OpWorkerError, run_isolated
    executor = edge["executor"]
    limits = _isolated_limits()
    for arg in args:
        _enforce_pixel_limit(arg, "input of %s" % edge["op"])
    # ★2026-11-15(独立レビュー): 結果の大きさは作業プロセスの側で数えて断る(以前は .npy を全部読んでから
    #   _enforce_pixel_limit が断っていた。親に同じくらいの一時的な確保と、一時フォルダへの書き込みが起きた)。
    job = {"ledger_module": executor["ledger_module"], "ledger_table": executor["ledger_table"],
           "key": executor["key"], "data_names": list(executor.get("data_names") or []),
           "max_elements": limits["max_pixels"], "max_result_bytes": limits["max_result_bytes"]}
    if edge["op"] in operator_options.LEDGER:
        job.update(measurement_notices=True, sample_info=sample_info)
    _log("isolated", edge["op"], "start", "time<=%.0fs" % limits["time_limit_s"],
         "memory<=%dMiB" % (limits["memory_limit_bytes"] >> 20))
    try:
        value, info = run_isolated(job, args, params, time_limit_s=limits["time_limit_s"],
                                   max_rss=limits["memory_limit_bytes"])
    except OpWorkerError as exc:
        if edge["op"] == "read_wav_channels" and exc.reason == "op_error" and exc.error_type == "ValueError":
            raise ArgError(str(exc)) from None
        raise
    _log("isolated", edge["op"], "done", "%.2fs" % info.get("elapsed_s", 0.0))
    return value, dict(info, **limits)


_SORT_MISMATCH_CACHE: dict[tuple[str, str], list[dict]] = {}


def _sort_mismatch_fixes(actual: str, expected: str) -> list[dict]:
    """Concrete, bounded repair candidates for a structured type mismatch."""
    key = (actual, expected)
    cached = _SORT_MISMATCH_CACHE.get(key)
    if cached is not None:
        return [dict(item) for item in cached]
    fixes = []
    if actual == "color" and expected == "image":
        fixes.append({"kind":"channel_mode", "tool":"fullseye_apply",
                      "call":"fullseye_apply(op=..., handle=..., channel_mode='split')"})
    if actual == "image" and expected == "region":
        # The common image→region recipes are more useful than a generic
        # graph walk for object-counting requests. Keep both measured
        # threshold entrances visible. / 個数計測の定番を先に示す。
        fixes.extend({"kind": "conversion", "ops": [op], "stage": op}
                     for op in ("otsu", "threshold"))
    if expected in ("image", "color"):
        fixes.append({"kind":"loader", "tool":"fullseye_load_image",
                      "call":"fullseye_load_image(path=..., color=%s)" % (expected == "color")})
    elif expected in ("seq<image>", "polsweep"):
        fixes.append({"kind":"loader", "tool":"fullseye_load_stack",
                      "call":"fullseye_load_stack(paths=[...], data_kind=%r)" % expected})
    try:
        from fullseye.opsearch import plan
        # 拒否文は従来の候補名で組み立てる。 / Keep the spelling and ranking of repair suggestions in refusals.
        route = plan(actual, expected, constraints={"k":3, "max_depth":3,
                     "max_expansions":1000}, _legacy_spellings=True)
        if route.get("ok") and route.get("plans"):
            for proposal in route["plans"][:3]:
                ops = proposal["ops"]
                fixes.append({"kind":"conversion", "ops":ops,
                              "stage":" -> ".join(ops)})
    except (TypeError, ValueError, FileNotFoundError):
        pass
    if actual == "image" and expected == "region":
        regular = [item for item in fixes if item.get("stage") not in ("otsu", "threshold")]
        recipes = [item for item in fixes if item.get("stage") in ("otsu", "threshold")]
        fixes = regular[:1] + recipes + regular[1:]
    fixes = fixes[:3]
    _SORT_MISMATCH_CACHE[key] = [dict(item) for item in fixes]
    return fixes


def _error_line(err: dict, stages: list) -> str:
    """検証の誤り 1 件を 1 行にする(段番号・op・機械が読む符号・人が読む理由・直し方)。"""
    stage = err.get("stage") or 0
    op = stages[stage - 1].get("op") if 0 < stage <= len(stages) and isinstance(stages[stage - 1], dict) else None
    head = ("段 %d %s" % (stage, op)) if stage else "pipeline"
    reason = str(err.get("reason"))
    short = lambda v: json.dumps(v, ensure_ascii=False)[:200]   # noqa: E731
    if reason == "sort_mismatch":
        body = "入力の型が違う(来たのは %s、要るのは %s)" % (
            ", ".join(map(str, err.get("actual", []))), ", ".join(map(str, err.get("expected", []))))
        fixes = [f.get("stage") or f.get("call") for f in err.get("fixes", []) if f.get("stage") or f.get("call")]
        if fixes:
            body += "。直し方の候補: " + " / ".join(dict.fromkeys(fixes))
    elif reason == "unknown_op":
        near = err.get("candidates") or []
        body = "知らない op" + (("。近い名前: " + ", ".join(near[:5])) if near else "")
    elif reason in ("ambiguous_op_variant", "no_executable_variant"):
        variants = err.get("variants") or []
        choices = ["%s -> %s" % (v.get("in_sort") or "?", v.get("out_sort") or "?")
                   for v in variants]
        body = ("型を指定して版を選ぶ" if reason == "ambiguous_op_variant"
                else "この入力の型に対応する実行辺が無い")
        if choices:
            body += "。版: " + ", ".join(choices)
    elif reason == "not_executable_in_mcp":
        body = "MCP では実行できない(%s%s)" % (err.get("probe_reason") or err.get("detail"),
                                              (": " + err["why"]) if err.get("why") else "")
        if err.get("instead"):
            body += "。代わりに: " + " / ".join(err["instead"])
    elif reason == "unknown_parameter":
        body = "知らない引数 %s。使える名前: %s" % (short(err.get("value")), short(err.get("candidates")))
        if err.get("detail"):
            body += "。" + str(err["detail"])
    elif reason == "missing_parameter":
        body = "必須の引数が無い: %s" % short(err.get("value"))
    elif reason == "input_arity_mismatch":
        body = "入力の本数が違う(渡したのは %s 本、要るのは %s 本%s)" % (
            err.get("value"), err.get("expected"),
            (": " + ", ".join(err["expected_sorts"])) if err.get("expected_sorts") else "")
    elif err.get("detail"):
        body = str(err["detail"])
    elif "value" in err:
        body = short(err["value"]) + ((" (expected %s)" % short(err["expected"])) if "expected" in err else "")
    else:
        body = ""
    return "%s: %s%s" % (head, reason, (" — " + body) if body else "")


def _validation_text(checked: dict, stages: list) -> str:
    """検証の結果の本文。合否と、誤りごとの段番号と理由を 1 行ずつ(structuredContent を読めない相手にも届く)。

    ★2026-11-13(AI の役での検証): 理由が structuredContent にしか無く、本文は「error」の 1 語だった。"""
    if checked.get("valid"):
        lines = ["検証: 合格(%d 段、1 段も走らせていない)。最終の型 %s" % (len(checked["stages"]), checked.get("out_sort"))]
        lines += ["段 %d %s: %s -> %s" % (s["stage"], s["op"], ", ".join(s.get("in_sorts") or []) or "(入力なし)",
                                           s["out_sort"]) for s in checked["stages"]]
        lines += [_caution_line(caution) for caution in checked.get("cautions", [])]
        return "\n".join(lines)
    errors = checked.get("errors", [])
    lines = ["検証: 不合格(誤り %d 件、1 段も走らせていない)" % len(errors)]
    lines += [_error_line(e, stages) for e in errors]
    lines += [_caution_line(caution) for caution in checked.get("cautions", [])]
    return "\n".join(lines)


_TEMPLATE_REQUIRED_OPS = TEMPLATE_REQUIRED_OPS
_UNUSED_KNOB_CAUTION = "{knob} is unused by {op} (the result does not change)."


# The generated graph is static between registry/catalog changes, but its
# normalization used to be repeated for every validation request.  Keep one
# complete replacement object so concurrent readers never see a half-built
# dictionary. / 生成グラフは登録簿・カタログが変わるまで静的なので、検証ごとの
# 正規化を繰り返さず、完成品を丸ごと差し替えて並行読み取りを安全にする。
_NORMALIZED_GRAPH_LOCK = threading.Lock()
_NORMALIZED_GRAPH_KEY = None
_NORMALIZED_GRAPH_EDGES = None


def _registry_graph_fingerprint() -> tuple:
    """Return the live registry identity relevant to MCP graph validation.

    The registry has no public generation counter.  Include its size, declared
    edge fields, and callable identity so appending, editing, or replacing an
    operator cannot leave a stale normalized graph behind.
    / 登録簿には公開版番号がないため、件数・宣言・実体の識別子を鍵にする。
    """
    import ops as runtime_ops

    rows = getattr(runtime_ops, "REGISTRY", ())
    return (len(rows), tuple(
        (op.name, op.in_kind, op.out_kind, getattr(op, "halcon", None),
         getattr(op, "category", None), id(getattr(op, "fn", None)))
        for op in rows
    ))


def _catalog_graph_fingerprint(cat: Catalog) -> tuple:
    """Return catalog data that can affect unknown-op and sort validation."""
    entries = getattr(cat, "entries", {})
    kinds = cat.data_kinds if isinstance(cat, Catalog) else getattr(cat, "sorts", ())
    return (
        tuple(sorted(
            (name, tuple(sorted(getattr(entry, "sources", ()))),
             getattr(entry, "in_kind", None), getattr(entry, "out_kind", None),
             getattr(entry, "category", None), getattr(entry, "tier", None),
             getattr(entry, "halcon", None), getattr(entry, "dim", None))
            for name, entry in entries.items()
        )),
        tuple(kinds),
        getattr(cat, "index_source", None), getattr(cat, "notes_source", None),
    )


def _normalized_graph_edges(cat: Catalog) -> dict[str, tuple[dict, ...]]:
    """Return the normalized static graph, rebuilding only after a fingerprint change.

    Building occurs under the lock and the completed dictionary is published in
    one assignment.  The returned edge records are not mutated by validation.
    """
    global _NORMALIZED_GRAPH_KEY, _NORMALIZED_GRAPH_EDGES
    key = (_registry_graph_fingerprint(), _catalog_graph_fingerprint(cat))
    cached = _NORMALIZED_GRAPH_EDGES
    if cached is not None and key == _NORMALIZED_GRAPH_KEY:
        return cached
    with _NORMALIZED_GRAPH_LOCK:
        if key == _NORMALIZED_GRAPH_KEY and _NORMALIZED_GRAPH_EDGES is not None:
            return _NORMALIZED_GRAPH_EDGES
        from fullseye.opsearch import _graph
        graph = _graph()
        aliases = dict(graph.get("sort_aliases", {}))

        def normal(value):
            if value is None:
                return None
            return aliases.get(value.lower(), aliases.get(value, value))

        grouped = {}
        for edge in graph["edges"]:
            grouped.setdefault(edge["op"], []).append({
                **edge,
                "inputs": [normal(value) for value in edge.get("inputs", ())],
                "output": normal(edge.get("output")),
            })
        rebuilt = {name: tuple(edges) for name, edges in grouped.items()}
        _NORMALIZED_GRAPH_KEY = key
        _NORMALIZED_GRAPH_EDGES = rebuilt
        return rebuilt


def _caution_line(caution: str) -> str:
    return _schema_message("Caution: {caution}", caution=caution)


def _template_required_ops(stages: list[dict]) -> set[str]:
    """Return the template-dependent ops used by a pipeline or apply call."""
    return {stage.get("op") for stage in stages if stage.get("op") in _TEMPLATE_REQUIRED_OPS}


def _template_gate(stages: list[dict], template_handle: str | None, store: HandleStore) -> tuple[dict | None, object | None]:
    """Share the template requirement and diagnostic between pipeline and apply."""
    matching = _template_required_ops(stages)
    if not matching:
        return None, None
    if not template_handle:
        detail = {"valid": False, "reason": "missing_template_handle",
                  "actual": None, "expected": "2-D image template handle",
                  "fixes": [{"tool": "fullseye_load_template",
                             "call": "fullseye_load_template(path=<template path>)"},
                            {"tool": "fullseye_pipeline",
                             "call": "fullseye_pipeline(template_handle=<template_handle>, stages=[...])"}]}
        return detail, None
    tmeta, template_value = store.get(template_handle)
    if tmeta.get("sort") != "image" or np.asarray(template_value).ndim != 2:
        detail = {"valid": False, "reason": "template_sort_mismatch",
                  "actual": tmeta.get("sort"), "expected": "image",
                  "fixes": [{"tool": "fullseye_load_template",
                             "call": "fullseye_load_template(path=<template path>)"}]}
        return detail, None
    return None, template_value


def _op_card_knobs(op_name: str) -> dict:
    """Read the generated op-card knob declarations without duplicating them here."""
    from fullseye._name_upgrades import source_name

    cache = _op_card_knobs.__dict__
    cards = cache.get("cards")
    if cards is None:
        from fullseye.opsearch import PKG_CARDS, _load_data
        cards = {row["name"]: row.get("knobs", {}) for row in _load_data(PKG_CARDS)["ops"]}
        cache["cards"] = cards
    return cards.get(source_name(op_name), {})


def _unused_knob_cautions(op_name: str, a: object = 0.5, b: object = 0.5, *, call_name=None) -> list[str]:
    """Warn only when a generated card marks a supplied knob unused and non-default."""
    cautions = []
    for knob, value in (("a", a), ("b", b)):
        if _op_card_knobs(op_name).get(knob) != "unused":
            continue
        try:
            non_default = float(value) != 0.5
        except (TypeError, ValueError):
            continue
        if non_default:
            cautions.append(_schema_message(_UNUSED_KNOB_CAUTION, knob=knob, op=call_name or op_name))
    return cautions


def _unused_knob_cautions_for_stages(stages: list[dict]) -> list[str]:
    cautions = []
    for stage in stages:
        cautions.extend(_unused_knob_cautions(stage.get("op"), stage.get("a", 0.5), stage.get("b", 0.5)))
    return cautions


@_kind_keywords(start_sort="start_kind")
def validate_pipeline(stages: list[dict], start_kind: str | None, cat: Catalog, *,
                      max_stages: int | None = None, bindings: dict | None = None,
                      store: HandleStore | None = None, outputs: list[str] | None = None,
                      binding_values: dict | None = None,
                      available_tools: set[str] | None = None,
                      table_values: dict | None = None) -> dict:
    """Shared non-executing pipeline validator used by both MCP entry points."""
    # The system parameter may make the MCP boundary stricter, but no caller can
    # loosen the shared Studio/engine hard cap.
    max_stages = min(int(max_stages or get_system("pipeline_max_stages")), MAX_PROGRAM_STAGES)
    if available_tools is None:
        available_tools = _profile_tool_names(os.environ.get("FULLSEYE_MCP_PROFILE", "full"))
    errors, normalized = [], []
    table_bytes = 0
    table_limit = int(get_system("mcp_pipeline_max_intermediate_bytes"))
    from fullseye._name_upgrades import resolve
    from fullseye.opsearch import known_data_kinds, normalize_data_kind
    try:
        start_kind = _check_vocab(start_kind, "start_sort")
    except ArgError as exc:
        errors.append({"layer": "pipeline", "stage": 0, "reason": "unknown_sort", "value": start_kind,
                       "candidates": (exc.data or {}).get("candidates", []), "detail": str(exc)})
        start_kind = normalize_data_kind(start_kind)
    bindings = {
        _normalize_pipeline_ref(ref): handle
        for ref, handle in dict(bindings or {}).items()
    }
    if start_kind is not None and start_kind not in known_data_kinds() and not any(e.get("reason") == "unknown_sort" for e in errors):
        errors.append({"layer": "pipeline", "stage": 0, "reason": "unknown_sort", "value": start_kind,
                       "candidates": []})
    if not stages:
        errors.append({"layer": "pipeline", "stage": 0, "reason": "empty_pipeline", "candidates": []})
    if len(stages) > max_stages:
        errors.append({"layer": "pipeline", "stage": 0, "reason": "too_many_stages",
                       "value": len(stages), "limit": max_stages, "candidates": [],
                       "detail": pipeline_stage_limit_message(len(stages), max_stages)})
    graph_edges = _normalized_graph_edges(cat)

    def graph_edge_for_variant(name, input_sort, input_sorts=None, params=()):
        all_candidates = list(resolve(name, graph_edges.get, equivalent=True)[0] or ())

        def sort_matches(expected, actual):
            return expected in ("unknown", "any") or expected == actual

        def edge_matches(edge):
            if input_sorts is not None:
                wanted = edge["inputs"]
                if len(input_sorts) != len(wanted) and _is_isolated(edge):
                    # a number that the call gives by name in params is not among the references
                    executor = edge["executor"]
                    by_name = {n for n in executor.get("literal_inputs", []) if n in params}
                    wanted = [s for n, s in zip(executor.get("data_names", []), wanted) if n not in by_name]
                return (len(input_sorts) == len(wanted)
                        and all(sort_matches(expected, actual)
                                for expected, actual in zip(wanted, input_sorts)))
            if input_sort is None:
                return True
            actual = normalize_data_kind(input_sort)
            return any(sort_matches(expected, actual) for expected in edge["inputs"])

        candidates = [e for e in all_candidates if edge_matches(e)]
        catalog_name = all_candidates[0]["op"] if all_candidates else name
        entry = getattr(cat, "entries", {}).get(catalog_name)
        declared = entry.variants if entry is not None else []
        # A name-only stage may select a graph edge only when its catalog name
        # is unambiguous. Explicit typed references can select the matching edge.
        if input_sort is None and input_sorts is None and len(declared) > 1:
            return None
        # Preserve the established sort_mismatch diagnostic for an
        # unambiguous name; overloaded names must never borrow another edge.
        if not candidates and len(declared) <= 1 and len(all_candidates) == 1:
            return all_candidates[0]
        return candidates[0] if len(candidates) == 1 else None
    physical_catalog = physical_parameter_catalog()
    provided_values = dict(binding_values or {})
    binding_sorts = {}; binding_values = {}
    for ref, handle in bindings.items():
        if not ref.startswith("have:"):
            errors.append({"layer":"binding","stage":0,"reason":"invalid_binding_name","value":ref,"candidates":[]})
        elif ref in provided_values:
            binding_values[ref] = provided_values[ref]
            binding_sorts[ref] = normalize_data_kind(binding_values[ref][0]["sort"])
            declared=normalize_data_kind(ref.split(":",1)[1])
            if declared != binding_sorts[ref]:
                errors.append({"layer":"binding","stage":0,"reason":"binding_sort_mismatch",
                               "value":binding_sorts[ref],"expected":declared,"candidates":[]})
        elif store is None:
            binding_sorts[ref] = ref.split(":",1)[1]
            binding_values[ref] = ({"sort":binding_sorts[ref],"handle":handle},None)
        else:
            try:
                binding_values[ref] = store.get(handle)
                binding_sorts[ref] = normalize_data_kind(binding_values[ref][0]["sort"])
                declared=normalize_data_kind(ref.split(":",1)[1])
                if declared != binding_sorts[ref]:
                    errors.append({"layer":"binding","stage":0,"reason":"binding_sort_mismatch",
                                   "value":binding_sorts[ref],"expected":declared,"candidates":[]})
            except HandleError as exc:
                errors.append({"layer":"binding","stage":0,"reason":"invalid_handle","value":handle,
                               "detail":str(exc),"candidates":[]})
    if start_kind is not None:
        binding_sorts.setdefault("have:%s" % start_kind, start_kind)
        binding_values.setdefault("have:%s" % start_kind,({"sort":start_kind,"handle":None},None))
    indexed = {"stage:%d" % i: (i, spec) for i, spec in enumerate(stages[:max_stages], 1)}
    deps = {ref: ({x for x in spec.get("inputs", []) if isinstance(x,str) and x.startswith("stage:")} |
                  {v["ref"] for v in spec.get("params",{}).values()
                   if isinstance(v,dict) and isinstance(v.get("ref"),str) and v["ref"].startswith("stage:")})
            for ref,(_i,spec) in indexed.items()}
    def takes_data(spec):
        # 入力を書いていない段が前の段の出力を受けるか(入力の無い op と、数を params に書いた op は受けない)
        for edge in graph_edges.get(spec.get("op"), ()):
            executor = edge.get("executor") or {}
            if not _is_isolated(edge):
                if edge["inputs"]:
                    return True
            elif any(n not in executor.get("literal_inputs", []) or n not in spec.get("params", {})
                     for n, _sort in zip(executor.get("data_names", []), edge["inputs"])):
                return True
        return False

    for ref, (i, spec) in indexed.items():
        if i > 1 and spec.get("inputs") is None and takes_data(spec):
            deps[ref].add("stage:%d" % (i - 1))
    ordered=[]; pending=dict(indexed)
    while pending:
        ready=sorted((ref for ref in pending if deps[ref].isdisjoint(pending)), key=lambda x:int(x.split(":")[1]))
        if not ready:
            errors.append({"layer":"pipeline","stage":0,"reason":"dependency_cycle","value":sorted(pending),"candidates":[]})
            break
        for ref in ready: ordered.append(pending.pop(ref));
    cur = start_kind
    stage_sorts = {}
    for i, spec in ordered:
        name = spec.get("op")
        refs = spec.get("inputs")
        if refs is not None:
            refs = [_normalize_pipeline_ref(ref) for ref in refs]
        else:                                                    # 受け取るのは番号が 1 つ前の段の出力(直前に走った段とは限らない)
            cur = start_kind if i == 1 else stage_sorts.get("stage:%d" % (i - 1), cur)
        input_sorts = None
        if refs is not None:
            # Resolve explicit handles/stage references before selecting an overloaded
            # graph edge.  A handle is the caller's typed choice even when the catalog
            # carries additional note/index rows for the same public name.
            # 明示されたハンドル/段参照を多重定義のグラフ辺選択より先に解決する。
            # カタログに同名の補助行があっても、ハンドルの型が呼出し版を決める。
            resolved_sorts = []
            known = {**binding_values,
                     **{r: ({"sort": s, "handle": r}, None)
                        for r, s in stage_sorts.items()}}
            for ref in refs:
                try:
                    meta, _value = _resolve_pipeline_ref(ref, known, store)
                except (ArgError, HandleError):
                    resolved_sorts = []
                    break
                resolved_sorts.append(normalize_data_kind(meta["sort"]))
            if len(resolved_sorts) == len(refs):
                input_sorts = resolved_sorts
        edge = graph_edge_for_variant(name, cur, input_sorts, spec.get("params") or {})
        isolated = _is_isolated(edge)
        literal_names = []
        expected_inputs = list(edge["inputs"]) if edge else []
        if isolated:
            # 数 1 個を受けるデータ入力(measurement)は、名前で params に書ける(数、または {"ref": …})。
            executor = edge["executor"]
            literal_names = [n for n in executor.get("literal_inputs", []) if n in spec.get("params", {})]
            expected_inputs = [s for n, s in zip(executor.get("data_names", []), edge["inputs"])
                               if n not in literal_names]
        if refs is None:
            refs = [] if not edge or not expected_inputs else (["stage:%d"%(i-1)] if i>1 else
                    (["have:%s"%start_kind] if start_kind else []))
        if refs is not None:
            prior_unresolved = any(e.get("stage", 0) < i and e.get("reason") in
                                   {"unknown_op", "no_executable_variant", "ambiguous_op_variant"}
                                   for e in errors)
            if prior_unresolved and spec.get("inputs") is None and i > 1:
                # Do not invent a dependency error for a stage whose implicit
                # predecessor never resolved. / 前段の失敗を二重に報告しない。
                continue
            if edge is None:
                entry = getattr(cat, "entries", {}).get(name)
                if entry is not None:
                    variants = [v.row(name, entry.sources) for v in entry.variants]
                    reason = "ambiguous_op_variant" if len(variants) > 1 and cur is None else "no_executable_variant"
                    errors.append({"layer":"stage","stage":i,"reason":reason,"value":name,
                                   "input_sort":cur,"variants":variants,"candidates":[]})
                else:
                    errors.append({"layer":"stage","stage":i,"reason":"unknown_op","value":name,
                                   "candidates":[x for x in cat.nearest(name) if x != name]})
                continue
            if not edge.get("verified_executable"):
                from fullseye.opsearch import mcp_unavailable
                info = mcp_unavailable(name, available_tools=available_tools) or {}
                errors.append({"layer":"stage","stage":i,"reason":"not_executable_in_mcp","value":name,
                               "detail":edge.get("not_executable_in_mcp", edge.get("executable_reason","no verified executor")),
                               "why":info.get("why"),"probe_reason":info.get("reason"),
                               "instead":info.get("instead", []),
                               "candidates":info.get("executable_alternatives", [])})
                continue
            if len(refs) != len(expected_inputs):
                err = {"layer":"stage","stage":i,"reason":"input_arity_mismatch","value":len(refs),
                       "expected":len(expected_inputs),"expected_sorts":list(expected_inputs),"candidates":[]}
                if isolated and edge.get("example"):
                    err["example"] = edge["example"]
                errors.append(err)
            actual=[]; resolved=[]
            for ref in refs:
                known={**binding_values,**{r:({"sort":s,"handle":r},None) for r,s in stage_sorts.items()}}
                try:
                    meta,_value=_resolve_pipeline_ref(ref,known,store)
                    actual.append(normalize_data_kind(meta["sort"])); resolved.append(meta.get("handle") or ref)
                except (ArgError,HandleError) as exc:
                    actual.append("unknown"); resolved.append(ref)
                    available = sorted(binding_sorts.values())
                    have_hint = ", ".join("have:%s" % sort for sort in dict.fromkeys(available))
                    if i <= 1:
                        reference_hint = "最初の段は have:<data_kind> を使う"
                    else:
                        reference_hint = "stage references are stage:1 through stage:%d (1-based)" % (i - 1)
                    detail = ("%s; %s; input handles use have:<data_kind>%s" %
                              (str(exc), reference_hint, (" (%s)" % have_hint) if have_hint else ""))
                    if i <= 1:
                        detail = "stage:1; " + detail
                    errors.append({"layer":"stage","stage":i,"reason":"unknown_input_ref",
                                   "value":ref,"detail":detail,"candidates":[]})
            from api import _GREYSCALE_COLOR_OPS

            mismatches=[{"input":j,"actual":a,"expected":b} for j,(a,b) in enumerate(zip(actual,expected_inputs))
                        if a != "unknown" and b not in ("poly",a)
                        and not (a == "image" and b == "color" and name in _GREYSCALE_COLOR_OPS)
                        and not (a == "points" and b == "mesh" and edge["executor"].get("mesh_parts"))
                        and not (isolated and b in _SCALAR_INPUT_SORTS and a in _SCALAR_COMPATIBLE_SORTS)]
            if mismatches:
                for mismatch in mismatches:
                    mismatch["fixes"] = _sort_mismatch_fixes(mismatch["actual"], mismatch["expected"])
                errors.append({"layer":"stage","stage":i,"reason":"sort_mismatch",
                               "actual":[m["actual"] for m in mismatches],
                               "expected":[m["expected"] for m in mismatches],
                               "value":mismatches,
                               "fixes":[fix for m in mismatches for fix in m["fixes"]],
                               "candidates":[]})
            roles=edge.get("input_roles",[])
            if len(set(resolved)) != len(resolved) and len(set(roles)) > 1 and not spec.get("allow_reuse",False):
                errors.append({"layer":"stage","stage":i,"reason":"distinct_role_reuses_reference",
                               "value":list(zip(roles,refs)),"candidates":[]})
            schema={p["name"]:p for p in edge.get("parameter_schema",[])}
            physical = physical_catalog.get(name, {})
            public = operator_options.schema(name)
            schema_names = set(schema) | set(physical) | set(public)
            try:
                _public_options(name, spec.get("params"))
            except (TypeError, ValueError) as exc:
                errors.append({"layer": "stage", "stage": i, "reason": "parameter_type_mismatch",
                               "detail": str(exc), "candidates": sorted(public)})
            if isolated:
                schema_names |= set(edge["executor"].get("literal_inputs", []))
            unknown_params=sorted(set(spec.get("params",{}))-schema_names)
            if unknown_params:
                err = {"layer":"stage","stage":i,"reason":"unknown_parameter","value":unknown_params,
                       "candidates":sorted(schema_names)}
                if {"a", "b"} & set(unknown_params):
                    # ★2026-11-08: a/b を params の中に入れた形は、知らない引数として断るだけでは直し方が分からない
                    err["detail"] = "a と b は params の中ではなく段の直下に書く: {\"op\": ..., \"a\": 0.5}"
                errors.append(err)
            missing=[n for n,p in schema.items() if p.get("required") and n not in spec.get("params",{})]
            if (edge["executor"].get("mesh_parts") and (actual == ["points"] or "vertices" in literal_names)
                    and "faces" not in spec.get("params", {})):
                missing.append("faces")
            if missing:
                errors.append({"layer":"stage","stage":i,"reason":"missing_parameter","value":missing,"candidates":[]})
            for pname,pvalue in spec.get("params",{}).items():
                if pname in physical or pname in public:
                    continue
                if isolated and pname in literal_names and not edge["executor"].get("mesh_parts"):
                    # 数 1 個の入力: 有限の数か、数を返した段への参照
                    if isinstance(pvalue, dict) and set(pvalue) == {"ref"}:
                        known={**binding_values,**{r:({"sort":s,"handle":r},None) for r,s in stage_sorts.items()}}
                        try:
                            ref_sort=normalize_data_kind(_resolve_pipeline_ref(_normalize_pipeline_ref(pvalue["ref"]),known,store)[0]["sort"])
                        except (ArgError,HandleError) as exc:
                            ref_hint = ("最初の段は have:<data_kind> を使う" if i <= 1 else
                                        "stage references are stage:1 through stage:%d (1-based)" % (i - 1))
                            errors.append({"layer":"stage","stage":i,"reason":"unknown_parameter_ref",
                                           "value":pvalue["ref"],"detail":str(exc) + "; " + ref_hint,
                                           "candidates":[]})
                            continue
                        if ref_sort not in _SCALAR_COMPATIBLE_SORTS:
                            errors.append({"layer":"stage","stage":i,"reason":"parameter_ref_sort_mismatch",
                                           "value":ref_sort,"expected":sorted(_SCALAR_COMPATIBLE_SORTS),"candidates":[]})
                    elif (isinstance(pvalue, bool) or not isinstance(pvalue, (int, float))
                          or not math.isfinite(float(pvalue))):
                        errors.append({"layer":"stage","stage":i,"reason":"parameter_type_mismatch","value":pname,
                                       "detail":"%s.%s must be one finite number or {\"ref\": \"stage:N\"}" % (name, pname),
                                       "candidates":[]})
                    continue
                table_ref = pvalue
                if isinstance(pvalue, dict) and set(pvalue) == {"ref"}:
                    ref = pvalue["ref"]
                    if isinstance(ref, str) and ref.startswith("fullseye://"):
                        table_ref = ref
                if isolated and pname in schema and isinstance(table_ref, str):
                    row = schema[pname]
                    signature = tables.table_parameter(edge, row)
                    if signature is not None:
                        problem = None
                        if store is not None:
                            try:
                                kind, shape = signature
                                value = tables.resolve_table(store, table_ref, f"{name}.{pname}", kind, shape)
                                if table_values is not None:
                                    table_bytes += value.nbytes
                                    if table_bytes > table_limit:
                                        raise HandleError(f"The pipeline's table parameters exceed the byte limit of {table_limit}.")
                                    table_values[i, pname] = value
                            except HandleError as exc:
                                problem = str(exc)
                        if problem:
                            errors.append({"layer":"stage","stage":i,"reason":"parameter_type_mismatch",
                                           "value":pname,"detail":problem,"candidates":[]})
                        continue
                if isolated and pname in schema and not (isinstance(pvalue, dict) and ("ref" in pvalue or "profile" in pvalue)):
                    problem = _check_isolated_param(name, schema[pname], pvalue)
                    if problem:
                        errors.append({"layer":"stage","stage":i,"reason":"parameter_type_mismatch","value":pname,
                                       "detail":problem,"expected":{k: schema[pname].get(k) for k in
                                                                    ("kind","unit","choices","default") if schema[pname].get(k) is not None},
                                       "candidates":[]})
                    continue
                if isinstance(pvalue,dict) and "ref" in pvalue:
                    expected=edge.get("ref_parameters",{}).get(pname)
                    known={**binding_values,**{r:({"sort":s,"handle":r},None) for r,s in stage_sorts.items()}}
                    param_ref = _normalize_pipeline_ref(pvalue["ref"])
                    try: actual_sort=normalize_data_kind(_resolve_pipeline_ref(param_ref,known,store)[0]["sort"])
                    except (ArgError,HandleError) as exc:
                        actual_sort=None
                        ref_hint = ("最初の段は have:<data_kind> を使う" if i <= 1 else
                                    "stage references are stage:1 through stage:%d (1-based)" % (i - 1))
                        errors.append({"layer":"stage","stage":i,"reason":"unknown_parameter_ref",
                                       "value":pvalue["ref"],"detail":str(exc) + "; " + ref_hint,
                                       "candidates":[]})
                    if expected is None:
                        errors.append({"layer":"stage","stage":i,"reason":"parameter_ref_not_declared",
                                       "value":pname,"candidates":sorted(edge.get("ref_parameters",{}))})
                    elif actual_sort not in (expected, None) and not (name == "object_table" and pname == "image" and actual_sort == "color"):
                        errors.append({"layer":"stage","stage":i,"reason":"parameter_ref_sort_mismatch",
                                       "value":actual_sort,"expected":expected,"candidates":[]})
                elif isinstance(pvalue,dict) and "profile" in pvalue:
                    from fssystem import resolve_profile
                    try: profile_value=resolve_profile(pvalue["profile"])
                    except (TypeError,ValueError) as exc:
                        errors.append({"layer":"stage","stage":i,"reason":"unknown_profile",
                                       "value":pvalue.get("profile"),"detail":str(exc),"candidates":[]})
                    else:
                        # ★2026-11-15: 台帳 op(隔離して走る)は、profile から引いた値も台帳の仕様で検査する。
                        #   直に書いた値だけを検査していて、profile を経た値は型も大きさも見ずに作業プロセスへ渡っていた
                        #   (数の引数に文字列の profile を渡すと検証は通り、走らせてから op が断った)。
                        problem = (_check_isolated_param(name, schema[pname], profile_value)
                                   if isolated and pname in schema else None)
                        if problem:
                            errors.append({"layer":"stage","stage":i,"reason":"parameter_type_mismatch","value":pname,
                                           "detail":problem,"profile":pvalue.get("profile"),"candidates":[]})
            # ★2026-11-08(AI が組んだ検査の PoC、作者と独立の検証): 検証は a/b の範囲を見ておらず、
            #   pipeline の入力スキーマ(0〜1)が断る値(threshold の a=128)を「正しい」と返していた。同じ規則で断る。
            knob_bad = {}
            for knob in ("a", "b"):
                if knob in spec:
                    v = spec[knob]
                    if isinstance(v, bool) or not isinstance(v, (int, float)) or not (0.0 <= float(v) <= 1.0):
                        knob_bad[knob] = v
            if knob_bad:
                errors.append({"layer":"stage","stage":i,"reason":"knob_out_of_range","value":knob_bad,
                               "detail":"a と b は 0〜1 の数(つまみの位置)。物理量で渡すなら op カードの名前つき params",
                               "candidates":[]})
            ka = 0.5 if "a" in knob_bad else float(spec.get("a", 0.5))
            kb = 0.5 if "b" in knob_bad else float(spec.get("b", 0.5))
            named_used = {}
            if physical:
                conflicts = sorted(name0 for name0, ps in physical.items()
                                   if name0 in spec.get("params", {}) and ps["knob"] in spec)
                if conflicts:
                    errors.append({"layer":"stage","stage":i,"reason":"conflicting_parameter_forms",
                                   "value":conflicts,"detail":"use named params or a/b, not both",
                                   "candidates":sorted(physical)})
                if not unknown_params:
                    try:
                        ka, kb, named_used = _named_knobs(name, spec.get("params"), ka, kb)
                    except ArgError as exc:
                        bad_types = any(
                            pname in physical and (
                                isinstance(pvalue, bool) or
                                not isinstance(pvalue, (int, float)) or
                                not math.isfinite(float(pvalue)))
                            for pname, pvalue in spec.get("params", {}).items())
                        errors.append({"layer":"stage","stage":i,
                                       "reason":"parameter_type_mismatch" if bad_types else "physical_parameter_out_of_range",
                                       "value":dict(spec.get("params",{})),"detail":str(exc),
                                       "candidates":physical})
            out = actual[0] if edge["output"] == "poly" and actual else edge["output"]
            ref="stage:%d"%i; stage_sorts[ref]=out; cur=out
            normalized_params = dict(spec.get("params",{}))
            for pname, pvalue in list(normalized_params.items()):
                if isinstance(pvalue, dict) and "ref" in pvalue:
                    normalized_params[pname] = dict(pvalue)
                    normalized_params[pname]["ref"] = _normalize_pipeline_ref(pvalue["ref"])
            normalized.append({"stage":i,"op":name,"inputs":list(refs),"params":normalized_params,
                               "a":ka,"b":kb,"named_params":named_used,
                               "in_sorts":edge["inputs"],"out_sort":out})
            if isolated:
                normalized[-1].update({"isolated":True,"literal_inputs":list(literal_names)})
            continue
    known_outputs={**binding_values,**{r:({"sort":s,"handle":r},None) for r,s in stage_sorts.items()}}
    normalized_outputs = [_normalize_pipeline_ref(ref) for ref in (outputs or [])]
    for ref in normalized_outputs:
        try: _resolve_pipeline_ref(ref,known_outputs,store)
        except (ArgError,HandleError) as exc:
            errors.append({"layer":"pipeline","stage":0,"reason":"unknown_output_ref",
                           "value":ref,"detail":str(exc),"candidates":[]})
    result = {"valid": not errors, "start_sort": start_kind, "bindings": bindings,
              "out_sort": stage_sorts.get("stage:%d" % len(stages), cur),
              "stages": normalized, "outputs": normalized_outputs,
              "execution_order": [x[0] for x in ordered], "errors": errors}
    cautions = _unused_knob_cautions_for_stages(stages)
    if cautions:
        result["cautions"] = cautions
    return result


def _python_stage_inputs(args, in_sorts, name):
    """``python`` 実行器の段(型つきの関数を直に呼ぶ段)へ渡す入力に、``fullseye.apply`` の入口の契約を当てる。

    ★2026-11-05(外部監査 F2 の兄弟、nary-guard): ``registry`` の段は ``fullseye.apply(on_error="raise")``
    を通る(敵対的検証 C2)のに、``python`` の段(``phase_correlation_shift`` / ``polarization_render`` /
    ``deflectometry_phase_to_slope`` の 2 入力と ``fringe_ftp_phase`` など)は値をそのまま関数に渡していた ——
    ``.npy`` から読んだ uint8 のハンドルが、同じパイプラインの ``gauss_filter`` では拒否されるのに、
    こちらでは 0..255 の値のまま黙って計算された。入力ごとに、宣言データ種 が dtype 契約の対象
    (``image`` / ``color`` / ``volume``)なら :func:`api._contract_dtype` を strict で当て(整数・bool は拒否、
    float16/32 は float64 へ無損失に昇格)、非有限値は ``fullseye.apply`` と同じ文で拒否する。
    それ以外の sort(``points`` / ``seq<image>`` / ``polsweep`` ...)は型つきの値の表現が別なので触らない。
    """
    import api
    sorts = list(in_sorts or ())
    out = []
    for k, x in enumerate(args):
        srt = sorts[k] if k < len(sorts) else None
        if srt in api._DTYPE_CONTRACT_SORTS and isinstance(x, np.ndarray):
            x = api._contract_dtype(x, api._NaryInput(name, srt, srt), "raise")
            api._refuse_nonfinite(x, name)
        out.append(x)
    return out


def _redact_backend_events(events, roots):
    """Redact backend event text before it reaches MCP / MCP 応答へ渡す前に backend event を伏せる。"""
    for event in events:
        event["error"] = safe_exception_detail(
            RuntimeError(event.get("error", "")), roots=roots,
            include_type=False, max_chars=400)
    return events


def _reemit_redacted_fallback_warnings(records, roots):
    """Re-emit captured fallback warnings after sanitising their text.

    MCP owns a stdio host boundary, so a warning that bypasses the response can
    still disclose a local path in the host's stderr log.  Capture only the
    fallback-warning category, redact it with the same fail-closed path policy,
    and then restore the warning channel / MCP の stdio 境界を越える警告も同じ伏せ字を通す。
    """
    for record in records:
        detail = safe_exception_detail(
            RuntimeError(str(record.message)), roots=roots,
            include_type=False, max_chars=400)
        try:
            warnings.warn(detail, record.category, stacklevel=3)
        except Exception:                         # noqa: BLE001 - warning filters must not leak text
            pass


def _timed_picture(a, store):
    """The input of a tool call, for its size and type beside the time; ``None`` when it has none."""
    try:
        value = store.get(a["handle"])[1]
    except (KeyError, HandleError):
        return None
    return value if hasattr(value, "shape") else None


def _misfit_of(exc) -> dict:
    """形の合わない入力が原因なら、利用者の言葉の 1 文。 / The user's sentence when the input was of the wrong form."""
    notice = getattr(exc, "_fullseye_misfit", None)
    return {"notice": notice} if notice else {}


def _told_first(text: str, notices) -> str:
    """答えの代わりの値だという知らせは、本文の先頭に置く。 / A stand-in is said before the answer."""
    return "".join("注意: %s\n" % n for n in dict.fromkeys(notices)) + text


def _run_op(arr, op, ka: float, kb: float, allow: bool, device: str = "cpu", *,
            roots=(), channel_mode=None, options=None, connectivity=None, call_name=None):
    """1 op を走らせる。strict で失敗したら (None, degraded, err)。"""
    import backend_safe
    import fullseye
    # ★2026-11-05(敵対的検証、契約の疑い「台帳の並行消去」を探針で確認): 以前は clear_fallbacks() で
    #   **プロセス全体の台帳を消して**から fallbacks() を読んでいた —— MCP を同じプロセスで呼ぶ利用者の
    #   台帳が 1 回の fullseye_apply で空になり、別スレッドの記録がこの呼び出しの degraded に混ざった。
    #   印(mark)からこのスレッドの記録だけを読む(台帳は消さない)。
    mark = backend_safe.mark()
    warning_records = []
    options = dict(options or {})
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("always", fullseye.FullseyeFallbackWarning)
            original_showwarning = warnings.showwarning

            def capture_warning(message, category, filename, lineno, file=None, line=None):
                if issubclass(category, fullseye.FullseyeFallbackWarning):
                    warning_records.append(
                        warnings.WarningMessage(message, category, filename, lineno, file, line)
                    )
                else:
                    original_showwarning(message, category, filename, lineno, file, line)

            warnings.showwarning = capture_warning
            with fullseye_time.step(op.name), _count_obj_record(op.name, options) as counts:
                out = fullseye.apply(arr, call_name or op.name, ka, kb, device=device,
                                     on_error=("fallback" if allow else "raise"), channel_mode=channel_mode,
                                     params=_check_by_default(op.name, options))
    except Exception as exc:                                    # noqa: BLE001
        _reemit_redacted_fallback_warnings(warning_records, roots)
        degraded = _redact_backend_events(backend_safe.events_since(mark), roots)
        return None, degraded, {
            "type": type(exc).__name__,
            "message": safe_exception_detail(exc, roots=roots, include_type=False, max_chars=400),
            **_misfit_of(exc),
        }
    _reemit_redacted_fallback_warnings(warning_records, roots)
    degraded = _redact_backend_events(backend_safe.events_since(mark), roots)
    if connectivity is not None and counts:
        connectivity.update(counts)
    return out, degraded, None


def _stage(store: HandleStore, meta: dict, arr, op, ka: float, kb: float, allow: bool, *,
           vision: str, thumb_allowed: bool, tag: str, device: str = "cpu", channel_mode: str | None = None, options=None,
           call_name: str | None = None):
    """apply 1 段ぶん: 記録(数値 + 判定 + 劣化台帳)と、必要なら小図。
    返り値 = (record, links, out_meta | None, out_value)。out_meta は配列のときだけ。"""
    import numpy as np
    import ops
    counts = {} if op.name == "count_obj" else None
    import backend_safe

    advice_mark = backend_safe.advice_mark()
    out, degraded, err = _run_op(arr, op, ka, kb, allow, device=device, roots=store.roots,
                                 channel_mode=channel_mode, options=options, connectivity=counts, call_name=call_name)
    split = channel_mode is not None and meta.get("sort") in _COLOUR_SORTS
    out_sort = meta["sort"] if split and op.out_kind == "image" else _out_sort(op, meta.get("sort"))
    rec: dict = {"op": op.diagnostic_name, "a": ka, "b": kb, "handle_in": meta.get("handle"),
                 "in_sort": op.in_kind, "out_sort": out_sort,
                 "degraded": degraded, "strict": not allow}
    if counts:
        rec["connectivity"] = counts
    choices = operator_options.choice_record(op.name, kb, options)
    if choices:
        rec["choices"] = choices
    if options:
        rec["params"] = options
    if err is not None:
        rec["error"] = err
        return rec, [], None, None
    _enforce_pixel_limit(out, "op %s" % op.name)
    st = stats_of(np.asarray(out) if split else out)             # split: one number per channel is a list
    vd = verdict_of(st, op_name=op.name, out_sort=out_sort)
    if degraded:
        vd = dict(vd, escalate=True,
                  reasons=vd["reasons"] + ["劣化 %d 件(degraded を見ること)" % len(degraded)])
    rec.update({"stats": st, **vd})
    if advice := backend_safe.advice_since(advice_mark):          # computed as asked: no escalation / 値は計算どおり
        rec["advice"] = advice
    prov = list(meta.get("provenance", [])) + [
        {"apply": op.name, "a": ka, "b": kb, **({"channel_mode": channel_mode} if channel_mode else {})}]
    links: list[dict] = []
    m2 = None
    if isinstance(out, np.ndarray):
        m2 = store.put(out, data_kind=out_sort, provenance=prov,
                       sample_info=meta.get("sample_info") if out is arr else None)
        rec["handle"] = m2["handle"]
        if thumb_allowed:
            links = _maybe_thumb(store, m2, arr, out, vision=vision, escalate=vd["escalate"],
                                 quantity=op.name in ops.UNIT_RANGE_IS_NOT_THE_CONTRACT, tag=tag)
    elif isinstance(out, dict) and "cs" in out:
        rec["handle"] = None
        rec["contour"] = {"n": st.get("n_contours"), "points": st.get("n_points")}
        m2 = {"handle": None, "sort": out_sort, "provenance": prov}   # 連鎖用の疑似メタ
    else:
        rec["handle"] = None
        rec["value"] = [float(v) for v in out] if split else st.get("value")
    return rec, links, m2, out


def _stage_text(rec: dict) -> str:
    if "error" in rec:
        text = "%s(a=%.2f, b=%.2f) → strict で拒否: %s: %s" % (
            rec["op"], rec["a"], rec["b"], rec["error"]["type"], rec["error"]["message"][:200])
        return _told_first(text, [rec["error"]["notice"]["ja"]] if "notice" in rec["error"] else [])
    head = "%s(a=%.2f, b=%.2f) → %s" % (
        rec["op"], rec["a"], rec["b"],
        rec.get("handle") or ("value=%s" % rec.get("value") if "value" in rec else "contour"))
    text = head + "\n" + _stats_line(rec["stats"], rec)
    if rec.get("choices"):
        text += "\n" + json.dumps(rec["choices"], ensure_ascii=False)
    if rec["degraded"]:
        from fullseye.misfit import notes

        told = notes(rec["degraded"])
        if told:
            text += "\n" + "\n".join(told)
        text += "\n劣化 %d 件: " % len(rec["degraded"]) + "; ".join(
            "%s@%s: %s" % (d["name"], d["source"], d["error"][:80]) for d in rec["degraded"][:5])
    from fullseye.misfit import notes
    return _told_first(text, notes([*rec["degraded"], *rec.get("advice", ())]))


#: JSON 添付を**しない** sort。画素・場・ボリューム系は大きく、ハンドル/小図で扱う
#: (export_json と同じ判断)。ここに無い小さい型(scalar/feature/table/points/matrix/
#: signal/vector/keypoints/counts/contour)だけ、結果に封筒 + Markdown を添える。
_BULKY_SORTS = frozenset({"image", "image2d", "rgb", "rgbimage", "color", "mask",
                          "region", "volume", "rgbvolume", "stokes", "polsweep"})


def _typed_json_addon(arr, sort, max_bytes):
    """小さい型付き結果なら ``(envelope, markdown)`` を返す。大きい画素/場や JSON 化
    できないものは ``None``(添付しない)。純粋に追加情報 —— 既存の結果は変えない。"""
    import json as _json

    import fullseye
    if sort not in fullseye.JSON_DATA_KINDS or sort in _BULKY_SORTS:
        return None
    estimated = _estimated_json_bytes(arr, sort, readable=True)
    if estimated is not None and estimated > max_bytes:
        return None
    try:
        env = fullseye.to_jsonable(arr, sort, readable=True)
    except Exception:                                           # noqa: BLE001 (添付は best-effort)
        return None
    if len(_json.dumps(env, ensure_ascii=False).encode("utf-8")) > max_bytes:
        return None                                            # 上限超過は添付しない(export_json 同様)
    try:
        md = fullseye.to_markdown(arr, sort)
    except Exception:                                           # noqa: BLE001
        md = None
    return env, md


def _pipeline_json_value(value, store: HandleStore, *, sort: str, provenance: list,
                         max_bytes: int = 2048, preserve_handle: str | None = None):
    """Return a bounded, genuinely JSON-serializable pipeline value.

    Registry value outputs sometimes contain ndarrays inside dictionaries.  ``repr``
    is useful for diagnostics but must never be used as proof that the original tree
    can be put in ``structuredContent``.  Small arrays are described inline; larger
    arrays get their own handle.  Unsupported/cyclic/oversized trees are omitted and
    remain available through the value handle created by the caller.
    """
    active: set[int] = set()

    def convert(item):
        if item is None or isinstance(item, (str, bool, int)):
            return item
        if isinstance(item, float):
            # ★2026-11-05(敵対的検証): 非有限を黙って null にしない(fail-closed)。木ごと省き、
            #   値はハンドル(value_handle)から読む —— 他の経路(write_message)と同じく NaN を JSON に書かない。
            if not math.isfinite(item):
                raise ValueError("value holds a non-finite number")
            return item
        if isinstance(item, np.generic):
            return convert(item.item())
        if isinstance(item, np.ndarray):
            desc = {"shape": list(item.shape), "dtype": str(item.dtype)}
            try:
                listed = item.tolist()
                candidate = dict(desc, value=listed)
                if len(json.dumps(candidate, ensure_ascii=False).encode("utf-8")) <= max_bytes:
                    return candidate
            except (TypeError, ValueError, OverflowError):
                pass
            checkpoint = store.checkpoint() if preserve_handle is not None else None
            if preserve_handle is not None and (
                    int(store.max_items) <= len(store._meta) or preserve_handle not in store._meta):
                raise HandleError("quota reserved for value handle")
            meta = store.put(item, data_kind=sort, provenance=provenance)
            if preserve_handle is not None and preserve_handle not in store._meta:
                store.restore(checkpoint)
                raise HandleError("quota reserved for value handle")
            return dict(desc, handle=meta["handle"])
        if isinstance(item, dict):
            oid = id(item)
            if oid in active or not all(isinstance(k, str) for k in item):
                raise ValueError("value is not a JSON tree")
            active.add(oid)
            try:
                return {k: convert(v) for k, v in item.items()}
            finally:
                active.remove(oid)
        if isinstance(item, (list, tuple)):
            oid = id(item)
            if oid in active:
                raise ValueError("value is cyclic")
            active.add(oid)
            try:
                return [convert(v) for v in item]
            finally:
                active.remove(oid)
        raise ValueError("unsupported value type %s" % type(item).__name__)

    try:
        normalized = convert(value)
        encoded = json.dumps(normalized, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, OverflowError, HandleError):
        return None
    return normalized if len(encoded) <= max_bytes else None


class _InspectValueIssue(Exception):
    """Internal fail-soft marker for values that cannot be JSON-shaped."""


def _estimate_inspect_json_bytes(value, limit: int, active: set[int] | None = None) -> int:
    """Return a lower bound before materializing nested ndarray values.

    JSON の最小表現幅を使い、structuredContent に収まる値を先に捨てない。
    """
    if limit < 0:
        return limit + 1
    active = set() if active is None else active
    if isinstance(value, np.ndarray):
        if value.dtype.kind == "O":
            oid = id(value)
            if oid in active:
                return limit + 1
            active.add(oid)
            try:
                return (2 + sum(_estimate_inspect_json_bytes(x, limit, active)
                                for x in value.flat)
                        + 2 * max(0, int(value.size) - 1))
            finally:
                active.remove(oid)
        n = int(value.size)
        if not n:
            return 2
        if value.dtype.kind in "iu":
            item_bytes = n
        elif value.dtype.kind == "b":
            item_bytes = 4 * n
        elif value.dtype.kind == "f":
            finite = int(np.count_nonzero(np.isfinite(value)))
            item_bytes = 3 * finite + 4 * (n - finite)
        elif value.dtype.kind == "c":
            real_finite = int(np.count_nonzero(np.isfinite(value.real)))
            imag_finite = int(np.count_nonzero(np.isfinite(value.imag)))
            item_bytes = (16 + 3 * (real_finite + imag_finite)
                          + 4 * (2 * n - real_finite - imag_finite))
        else:
            return 0
        # ``tolist`` followed by json.dumps uses two bytes for each separator.
        return 2 + item_bytes + 2 * (n - 1)
    if isinstance(value, np.generic):
        return _estimate_inspect_json_bytes(value.item(), limit, active)
    if value is None:
        return 4
    if isinstance(value, bool):
        return 4
    if isinstance(value, int):
        return 1
    if isinstance(value, float):
        return 4 if not math.isfinite(value) else 3
    if isinstance(value, complex):
        real = 4 if not math.isfinite(value.real) else 3
        imag = 4 if not math.isfinite(value.imag) else 3
        return 16 + real + imag
    if isinstance(value, str):
        return len(value.encode("utf-8", "replace")) + 2
    if isinstance(value, (dict, list, tuple)):
        oid = id(value)
        if oid in active:
            return limit + 1
        active.add(oid)
        try:
            if isinstance(value, dict):
                return 2 + sum(len(str(k).encode("utf-8", "replace")) +
                               _estimate_inspect_json_bytes(v, limit, active) + 4
                               for k, v in value.items()) + 2 * max(0, len(value) - 1)
            return (2 + sum(_estimate_inspect_json_bytes(v, limit, active)
                            for v in value)
                    + 2 * max(0, len(value) - 1))
        finally:
            active.remove(oid)
    return 0


def _inspect_json_value(value, max_bytes: int):
    """Convert primitive values to strict JSON without allocating oversized lists."""
    estimated = _estimate_inspect_json_bytes(value, max_bytes)
    if estimated > max_bytes:
        return None, [], "value exceeds the structuredContent limit", estimated
    non_finite: list[str] = []
    active: set[int] = set()

    def convert(item, path: str):
        if isinstance(item, np.ndarray):
            try:
                item = item.tolist()
            except (TypeError, ValueError, OverflowError) as exc:
                raise _InspectValueIssue("array conversion failed (%s)" % type(exc).__name__) from None
        if isinstance(item, np.generic):
            item = item.item()
        if item is None or isinstance(item, (bool, str, int)):
            return item
        if isinstance(item, float):
            if not math.isfinite(item):
                non_finite.append(path)
                return None
            return item
        if isinstance(item, complex):
            return {"re": convert(float(item.real), path + ".re"),
                    "im": convert(float(item.imag), path + ".im")}
        if isinstance(item, dict):
            oid = id(item)
            if oid in active:
                raise _InspectValueIssue("value is cyclic")
            active.add(oid)
            try:
                return {str(key): convert(sub, "%s.%s" % (path, key))
                        for key, sub in item.items()}
            finally:
                active.remove(oid)
        if isinstance(item, (list, tuple)):
            oid = id(item)
            if oid in active:
                raise _InspectValueIssue("value is cyclic")
            active.add(oid)
            try:
                return [convert(sub, "%s[%d]" % (path, index))
                        for index, sub in enumerate(item)]
            finally:
                active.remove(oid)
        raise _InspectValueIssue("unsupported value type %s" % type(item).__name__)

    try:
        normalized = convert(value, "value")
        encoded = json.dumps(normalized, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except _InspectValueIssue as exc:
        return None, non_finite, str(exc), estimated
    except (TypeError, ValueError, OverflowError) as exc:
        return None, non_finite, "JSON conversion failed (%s)" % type(exc).__name__, estimated
    if len(encoded) > max_bytes:
        return None, non_finite, "value exceeds the structuredContent limit", len(encoded)
    return normalized, non_finite, None, len(encoded)


def _inspect_text_value(value) -> str:
    """Render an inspect value for text without allowing hostile keys/cycles to raise."""
    try:
        return json.dumps(value, ensure_ascii=False, default=repr)[:2000]
    except (TypeError, ValueError, OverflowError):
        try:
            return repr(value)[:2000]
        except Exception:                                         # noqa: BLE001 - untrusted value repr
            return "<value could not be rendered>"


def _apply_isolated(a: dict, edge: dict, cat: Catalog, store: HandleStore, *,
                    max_structured_bytes: int | None = None, course=None) -> dict:
    """台帳 op(隔離して走る物)の fullseye_apply: 1 段の fullseye_pipeline と同じ経路・同じ検査で走らせる。"""
    if a.get("device") not in (None, "cpu", "auto"):
        raise ArgError("%s runs in the MCP op worker on the CPU only; omit device or pass \"cpu\"" % edge["op"])
    for key in ("a", "b", "allow_degraded", "parity_check", "channel_mode"):
        if key in a:
            raise ArgError("%s is a ledger op: use named params (%s), not %s" % (
                edge["op"], ", ".join(r["name"] for r in edge.get("parameter_schema", [])) or "none", key))
    executor = edge["executor"]
    params = dict(a.get("params") or {})
    data_inputs = [n for n in executor.get("data_names", edge["inputs"]) if n not in params]
    if len(data_inputs) > 1:
        raise ArgError("%s takes %d inputs (%s); fullseye_apply carries one handle. Use fullseye_pipeline with "
                       "stages=[{\"op\":%r,\"inputs\":[<handle>, ...]}]" % (
                           edge["op"], len(data_inputs), ", ".join(edge["inputs"]), edge["op"]))
    if data_inputs and "handle" not in a:
        raise ArgError("fullseye_apply.handle が要る: %s は入力 %s を取る(fullseye_load_image などでハンドルを作る。"
                       "入力の無い台帳 op だけ handle を省ける)" % (edge["op"], ", ".join(edge["inputs"])))
    stage = {"op": edge["op"]}
    if params:
        stage["params"] = params
    args = {"stages": [stage], "vision": a.get("vision", "auto")}
    if data_inputs:
        args["handle"] = a["handle"]
    return _pipeline(args, cat, store, max_structured_bytes=max_structured_bytes, course=course)


#: ``channel_mode="split"`` が色ごとに分けるハンドルの sort。
_COLOUR_SORTS = frozenset({"color", "rgba"})

_SPLIT_LOSES_BALANCE = ("channel_mode=split ran every channel by itself, and %s scales to the range of its input or ignores "
                        "the level: the ratios between R, G and B are lost. Do not read colour, hue or white balance from it")


def _check_split(op, meta) -> None:
    """``channel_mode="split"`` を MCP で受けられる組か。断るときは MCP で呼べる道を言う。"""
    if meta["sort"] not in _COLOUR_SORTS:
        return _check_sort(op, meta["sort"], prev="ハンドル %s" % meta["handle"])
    if op.in_kind in _COLOUR_SORTS:
        raise ArgError("channel_mode=split: %s is meant for colour and needs all channels together; call it without "
                       "channel_mode" % op.diagnostic_name)
    if op.in_kind not in ("image", "region", "any") or op.out_kind not in ("image", "any", "feature"):
        raise ArgError("channel_mode=split: %s (%s -> %s) does not give one picture or one number per channel. For one channel "
                       "at a time: fullseye_apply(op=\"access_channel\", handle=..., a=0 / 0.5 / 1) gives R / G / B as an image, "
                       "then %s on it"
                       % (op.diagnostic_name, op.in_kind, op.out_kind, op.diagnostic_name))


def _apply(a: dict, cat: Catalog, store: HandleStore, *,
           max_structured_bytes: int | None = None, course=None) -> dict:
    max_structured_bytes = _response_budget(max_structured_bytes)
    template_detail, _ = _template_gate([{"op": a["op"]}], None, store)
    if template_detail is not None:
        return _tool_error(json.dumps(template_detail, ensure_ascii=False), template_detail,
                           max_structured_bytes=max_structured_bytes)
    import ops
    if a["op"] not in ops._BY_NAME:
        from fullseye.opsearch import _graph
        edge = next((e for e in _graph()["edges"] if e["op"] == a["op"]), None)
        if edge and (_is_isolated(edge) or a["op"] in operator_options.LEDGER) and edge.get("verified_executable"):
            # ★2026-11-13: 台帳 op(光学・照明・合成の入口 …)も fullseye_apply から呼べる(pipeline と同じ経路)
            return _apply_isolated(a, edge, cat, store, max_structured_bytes=max_structured_bytes, course=course)
    try:
        op = _resolve_op(a["op"], cat)
    except ArgError as exc:
        text = str(exc)
        reason = "unknown_op" if "registry" in text or "unknown" in text.lower() else "not_executable_in_mcp"
        data = dict(exc.data or {})
        data.update({"reason": reason, "errors": [{"reason": reason, "detail": text}]})
        raise ArgError(text, data=data) from None
    if "handle" not in a:
        raise ArgError("fullseye_apply.handle が要る: %s は画像のハンドルを取る(fullseye_load_image などで作る。"
                       "入力の無い台帳 op だけ handle を省ける)" % op.diagnostic_name)
    meta, arr = store.get(a["handle"])
    channel_mode = a.get("channel_mode")
    if channel_mode is None:
        _check_sort(op, meta["sort"], prev="ハンドル %s" % meta["handle"])
    else:
        _check_split(op, meta)
    physical = physical_parameter_catalog().get(op.name, {})
    conflicts = sorted(name for name, spec in physical.items()
                       if name in a.get("params", {}) and spec["knob"] in a)
    if conflicts:
        text = "%s: use named params or a/b, not both (%s)" % (op.diagnostic_name, conflicts)
        raise ArgError(text, data={"reason": "conflicting_parameter_forms",
                                   "errors": [{"reason": "conflicting_parameter_forms", "detail": text}],
                                   "conflicts": conflicts})
    ka, kb, named = _named_knobs(op.name, a.get("params"),
                                  float(a.get("a", 0.5)), float(a.get("b", 0.5)))
    try:
        options = _public_options(op.name, a.get("params"))
    except (TypeError, ValueError) as exc:
        raise ArgError(str(exc)) from exc
    allow = bool(a.get("allow_degraded", False))
    rec, links, _, out = _stage(store, meta, arr, op, ka, kb, allow, vision=a.get("vision", "auto"),
                                thumb_allowed=True, tag=op.name, device=a.get("device", "cpu"),
                                channel_mode=channel_mode, options=options, call_name=a["op"])
    if "error" in rec:
        rec["reason"] = "execution_failed"
        rec["errors"] = [{"reason": "execution_failed", "detail": rec["error"].get("message", "")}]
        text = _stage_text(rec) + "\n(allow_degraded=true で fail-soft を許せるが、劣化は degraded に載る)"
        return _tool_error(text, rec, max_structured_bytes=max_structured_bytes)
    if course is not None:
        course.add(arr, "input", source=meta["handle"], labels=meta["sort"] in _LABEL_SORTS, data_kind=meta["sort"])
        course.add(out, _step_label(op.name, ka, kb, named), source=rec["handle"], labels=rec["out_sort"] in _LABEL_SORTS,
                   data_kind=rec["out_sort"])
    if named:
        rec["named_params"] = named
    import fullseye
    rec["acceleration"] = _acceleration_record(a.get("device", "cpu"), op.name, np.shape(arr),
                                               rec.get("degraded"))
    effective = rec["acceleration"]["device"]
    # CPU 参照との照合は求められた時だけ(既定で毎回 2 回走らせると GPU の意味が無い)
    if effective == "cuda" and bool(a.get("parity_check", False)) and isinstance(out, np.ndarray):
        cpu = fullseye.apply(arr, a["op"], ka, kb, device="cpu", on_error="raise",
                             channel_mode=channel_mode, params=options)
        if isinstance(cpu, np.ndarray) and cpu.shape == out.shape:
            rec["acceleration"]["max_abs_diff_vs_cpu"] = float(
                np.max(np.abs(np.asarray(out, np.float64) - np.asarray(cpu, np.float64))))
    text = _stage_text(rec)
    cautions = _unused_knob_cautions(op.name, ka, kb, call_name=op.diagnostic_name)
    if channel_mode is not None:
        import api
        rec["channel_mode"] = channel_mode
        if meta["sort"] in _COLOUR_SORTS and op.name in api._LEVEL_BLIND_OPS:
            cautions.append(_SPLIT_LOSES_BALANCE % op.diagnostic_name)
    if cautions:
        rec["cautions"] = cautions
        text += "\n" + "\n".join(_caution_line(caution) for caution in cautions)
    addon = _typed_json_addon(out, _out_sort(op, meta["sort"]), max_structured_bytes)
    if addon is not None:
        env, md = addon
        rec["json"] = env                                       # 追加: bit そのまま戻せる封筒
        if md:
            text += "\n\n" + md                                # 追加: 人が読める Markdown
    return tool_result(text, rec, links=links, max_structured_bytes=max_structured_bytes)


def _acceleration_record(requested, op_name: str, shape, degraded=None) -> dict:
    """``acceleration`` の中身(MCP の結果)。従来の ``requested`` / ``device`` / ``approximate`` に、
    ``path``(``accel`` / ``allow_single`` / ``cpu`` …)・``reason``(CPU を選んだ理由)・``resolved`` /
    ``source`` と、見たときは ``vram_free_mb`` / ``vram_min_free_mb`` を足す(追加のみ)。

    直前の ``fullseye.apply`` が使った選択(:func:`api.last_device_decision`)を優先し、無ければ同じ入力で
    :func:`api.explain_device` を引く。GPU で走らせて失敗し CPU で続いた記録が台帳にあれば
    ``device="cpu"`` / ``reason="gpu_failed"`` に直す(選んだ装置でなく、走った装置を返す)。
    """
    import api
    dec = api.last_device_decision()
    if dec is None or dec.get("requested") != str(requested):
        dec = api.explain_device(requested, stages=(op_name,), shape=shape)
    out = {"requested": requested, "device": dec["device"], "approximate": dec["device"] == "cuda",
           "path": dec.get("path"), "reason": dec.get("reason"), "resolved": dec.get("resolved"),
           "source": dec.get("source")}
    for key in ("vram_free_mb", "vram_min_free_mb"):
        if key in dec:
            out[key] = dec[key]
    if out["device"] == "cuda" and any(isinstance(d, dict) and d.get("source") == "gpu" for d in degraded or ()):
        out.update(device="cpu", approximate=False, path="cpu", reason="gpu_failed")
    return out


def _pipeline(a: dict, cat: Catalog, store: HandleStore, *,
              max_structured_bytes: int | None = None, course=None) -> dict:
    max_structured_bytes = _response_budget(max_structured_bytes)
    return _pipeline_dag(a,cat,store,max_structured_bytes=max_structured_bytes,course=course)


def _pipeline_dry_run(a: dict, cat: Catalog, store: HandleStore, max_structured_bytes: int) -> dict:
    """``dry_run``: 走らせずに経路を検査する(:func:`fullseye.explain_pipeline`)。

    つながりは実行の前と同じ検査(:func:`validate_pipeline`)に通し、実行が断る並びは dry_run でも断る。入力を渡していない時は、
    最初の段が受ける型の入力があるものとして検査し、そう書く(``assumed_input``)。"""
    import fullseye
    shape = start_sort = None
    bindings = dict(a.get("bindings") or {})
    if a.get("handle"):
        meta, value = store.get(a["handle"])
        shape, start_sort = getattr(np.asarray(value), "shape", None) if not isinstance(value, (tuple, dict)) else None, meta["sort"]
        bindings.setdefault("have:%s" % start_sort, a["handle"])
    stages = a["stages"]
    plan = fullseye.explain_pipeline([s.get("op") for s in stages], shape, device=a.get("device", "cpu"),
                                     assume_cuda=bool(a.get("assume_cuda", False)))
    assumed = None
    if start_sort is None and not bindings and (stages[0].get("inputs") is None or any(
            str(ref).startswith("have:") for spec in stages for ref in spec.get("inputs") or ())):
        from fullseye.opsearch import known_data_kinds, normalize_data_kind
        assumed = next((e["inputs"][0] for e in _normalized_graph_edges(cat).get(stages[0].get("op"), ()) if e["inputs"]), None)
        if assumed is not None:
            assumed = normalize_data_kind(assumed) if normalize_data_kind(assumed) in known_data_kinds() and assumed not in ("any", "poly") else "image"
    checked = validate_pipeline(stages, start_sort or assumed, cat, bindings=bindings, store=store, outputs=a.get("outputs"),
                                available_tools=_profile_tool_names(os.environ.get("FULLSEYE_MCP_PROFILE", "full")))
    errors = list(checked["errors"])
    template_detail, _ = _template_gate(stages, a.get("template_handle"), store)
    if template_detail is not None:
        errors.append(dict(template_detail, layer="pipeline", stage=0, candidates=[]))
        checked = dict(checked, valid=False, errors=errors)
    # explain_pipeline は段を 1 列とみなし、registry の op だけを知る。切れ目は、検査でもその段が断られた時だけ残す
    wrong = {e.get("stage"): e for e in errors if e.get("reason") in ("sort_mismatch", "unknown_op")}
    refused = {e.get("stage") for e in errors}
    breaks = [br for br in plan["type_breaks"] if br["index"] + 1 in refused]
    seen = {br["index"] + 1 for br in breaks}
    breaks += [{"index": i - 1, "op": stages[i - 1].get("op"), "reason": e["reason"],
                "expected": (e.get("expected") or [None])[0], "got": (e.get("actual") or [None])[0]}
               for i, e in wrong.items() if i and i not in seen]
    plan = dict(plan, type_breaks=sorted(breaks, key=lambda br: br["index"]))
    lines = ["dry_run: %d 段 / GPU %d 段 / 切り替わり %d / 往復の見込み %d" % (
        len(plan["stages"]), plan["n_gpu_stages"], plan["n_switches"], plan["n_transfers"])]
    for sw in plan["switches"]:
        lines.append("  段 %d %s: %s -> %s (%s)" % (sw["at"] + 1, sw["op"], sw["from"], sw["to"], sw["reason"]))
    for br in plan["type_breaks"]:
        lines.append("  型の切れ目 段 %d %s: %s" % (br["index"] + 1, br["op"], br["reason"]))
    result = {"dry_run": True, "valid": bool(checked["valid"]), "errors": errors, "execution_order": checked["execution_order"], "plan": plan}
    if assumed is not None:
        result["assumed_input"] = assumed
        lines.append("  入力の handle が無いので、型 %s の入力があるものとして検査した" % assumed)
    if not checked["valid"]:
        lines += ["この並びは走らない / this pipeline would be refused:"] + [
            _error_line(e, stages) if e is not errors[-1] or template_detail is None else json.dumps(template_detail, ensure_ascii=False)
            for e in errors]
        return _tool_error("\n".join(lines), result, max_structured_bytes=max_structured_bytes)
    return tool_result("\n".join(lines), result, max_structured_bytes=max_structured_bytes)


_CANCELLATION = ContextVar("mcp_cancellation", default=None)


def _check_cancelled():
    """Stop at a stage boundary / 段の境界で中止する。"""
    event = _CANCELLATION.get()
    if event is not None and event.is_set():
        raise ProtocolRequestError(-32800, "Request cancelled")


def _pipeline_dag(a: dict, cat: Catalog, store: HandleStore, *, max_structured_bytes: int, course=None) -> dict:
    """Run a pipeline transactionally / 失敗時は生成物と追い出しを元に戻す。"""
    checkpoint = store.begin_transaction()
    try:
        _check_cancelled()
        result = _pipeline_dag_impl(a, cat, store, max_structured_bytes=max_structured_bytes, course=course)
        _check_cancelled()
    except BaseException:
        store.restore(checkpoint)
        raise
    if result.get("isError"):
        store.restore(checkpoint)
        structured = result.get("structuredContent")
        if isinstance(structured, dict):
            structured["outputs"] = []
            for key in ("handle", "last_array_handle", "out_sort", "output_ref", "value"):
                structured.pop(key, None)
            for row in structured.get("stages", []):
                if isinstance(row, dict):
                    for key in ("handle", "value_handle", "field_handles"):
                        row.pop(key, None)
    else:
        store.commit(checkpoint)
    return result


# 各 op の再試行を検査で実行する / The retry tests execute a returned call for each operator.
_NARROW_WEDGE_RETRY_OPS = frozenset({
    "radon_transform", "radon_volume", "backproject_sinogram", "ellipse_sinogram",
    "fbp_volume", "filtered_backprojection", "metal_trace_interpolate",
})


def _pipeline_dag_impl(a: dict, cat: Catalog, store: HandleStore, *, max_structured_bytes: int, course=None) -> dict:
    """Execute the same reference vocabulary emitted by the planner."""
    import importlib
    import backend_safe
    import fullseye
    from fullseye._name_upgrades import resolve
    if a.get("dry_run"):
        return _pipeline_dry_run(a, cat, store, max_structured_bytes)
    from fullseye.opsearch import _graph
    edges={e["op"]:e for e in _graph()["edges"]}
    policy=_execution_policy()
    pipeline_decision=fullseye.explain_device(a.get("device", "cpu"))
    device=pipeline_decision["resolved"]
    gpu_effective=pipeline_decision["device"] == "cuda"     # resolved cuda かつ CUDA が在る
    stage_devices=[]                      # 段ごとの装置・経路・理由(acceleration.stages)
    parity_check=bool(a.get("parity_check", False))
    explicit=bool(a.get("bindings") or a.get("outputs") or any("inputs" in s or "params" in s for s in a["stages"]))
    start_sort=store.get(a["handle"])[0]["sort"] if a.get("handle") else None
    bindings=dict(a.get("bindings",{}))
    if a.get("handle") and start_sort:
        bindings.setdefault("have:%s"%start_sort,a["handle"])
    template_detail, template_value = _template_gate(a["stages"], a.get("template_handle"), store)
    if template_detail is not None:
        return _tool_error(json.dumps(template_detail, ensure_ascii=False), template_detail,
                           max_structured_bytes=max_structured_bytes)
    table_values = {}
    checked=validate_pipeline(a["stages"],start_sort,cat,bindings=bindings,store=store,table_values=table_values,
                              outputs=a.get("outputs"),
                              available_tools=_profile_tool_names(os.environ.get("FULLSEYE_MCP_PROFILE", "full")))
    if not checked["valid"]:
        argument_reasons={"unknown_input_ref","unknown_parameter_ref","unknown_profile",
                          "unknown_output_ref","invalid_handle","invalid_binding_name","binding_sort_mismatch"}
        if any(e.get("reason") in argument_reasons for e in checked["errors"]):
            message = "\n".join(_error_line(e, a["stages"]) for e in checked["errors"])
            if not explicit:
                raise ArgError(message, data=checked)
            # Explicit profile/parameter/output arguments are request-shape
            # errors and retain the JSON-RPC -32602 contract. A bad stage
            # input reference is kept as a tool result because it is an
            # actionable pipeline diagnostic with checked data.
            if all(e.get("reason") != "unknown_input_ref" for e in checked["errors"]):
                raise ArgError(message, data=checked)
            return _tool_error(message, checked, max_structured_bytes=max_structured_bytes)
        if not explicit:
            first=checked["errors"][0]
            label="型の不一致: " if first.get("reason")=="sort_mismatch" else ""
            # 本文(-32602 の message)は段番号と理由を 1 行ずつ。機械が読む全体は error.data に載る。
            raise ArgError(label + "\n".join(_error_line(e, a["stages"]) for e in checked["errors"])
                           + "\n(1 段も走らせていない)", data=checked)
        return _tool_error(_validation_text(checked, a["stages"]), checked,
                           max_structured_bytes=max_structured_bytes)
    bindings = checked["bindings"]
    outputs=checked.get("outputs") or (["stage:%d"%len(a["stages"])] if a["stages"] else [])
    from collections import Counter
    remaining=Counter(outputs)
    for normalized_stage in checked["stages"]:
        remaining.update(normalized_stage["inputs"])
        remaining.update(v["ref"] for v in normalized_stage.get("params",{}).values()
                         if isinstance(v,dict) and "ref" in v)
    values={ref:store.get(handle) for ref,handle in bindings.items()}; records=[]; failed=set(); links=[]
    if course is not None and a.get("handle"):
        start_meta, start_value = store.get(a["handle"])
        course.add(start_value, "input", source=start_meta["handle"], labels=start_meta["sort"] in _LABEL_SORTS, data_kind=start_meta["sort"])
    narrow_wedges = []
    forced = {}                                                   # vision="thumb": 見せる絵の候補(出力の段、無ければ最後の配列の段)
    intermediate_bytes=0
    intermediate_limit=int(get_system("mcp_pipeline_max_intermediate_bytes"))

    def release(refs):
        for used_ref in refs:
            remaining[used_ref]-=1
            if remaining[used_ref] <= 0 and used_ref.startswith("stage:"):
                values.pop(used_ref,None)

    normalized_by_stage={s["stage"]:s for s in checked["stages"]}
    for i in checked["execution_order"]:
        _check_cancelled()
        normalized_spec=normalized_by_stage[i]
        spec=normalized_spec
        name = spec["op"]
        edge, _ = resolve(name, edges.get, equivalent=True)
        use_spelling = edge["op"] != name
        if use_spelling:
            edge = dict(edge, op=name)
        args=[]; metas=[]
        refs=normalized_spec["inputs"]
        param_refs=[v["ref"] for v in normalized_spec.get("params",{}).values()
                    if isinstance(v,dict) and "ref" in v]
        blocked=[ref for ref in refs + param_refs if ref in failed]
        if blocked:
            failed.add("stage:%d"%i)
            records.append({"stage":i,"ref":"stage:%d"%i,"op":edge["op"],"status":"skipped",
                            "reason":"dependency_failed","blocked_by":blocked})
            release(refs + param_refs)
            continue
        for ref in refs:
            meta,value=_resolve_pipeline_ref(ref,values,store)
            values.setdefault(ref,(meta,value))
            metas.append(meta); args.append(value)
        params=dict(spec.get("params",{}))
        sample_info = metas[0].get("sample_info") if metas else None
        for pname,pvalue in list(params.items()):
            if (i, pname) in table_values:
                continue
            if isinstance(pvalue,dict) and "ref" in pvalue:
                source, params[pname] = _resolve_pipeline_ref(pvalue["ref"], values, store)
                if edge["op"] == "object_table" and pname == "image":
                    sample_info = source.get("sample_info")
            elif isinstance(pvalue,dict) and "profile" in pvalue:
                from fssystem import resolve_profile
                try: params[pname]=resolve_profile(pvalue["profile"])
                except ValueError as exc: raise ArgError(str(exc)) from exc
        parity_meta = None
        isolated_info = None
        coordinates = metas[0].get("coordinates") if metas else None
        told = []
        advice_mark, advice = backend_safe.advice_mark(), []
        counts = None
        options = _public_options(edge["op"], params)
        count_record = _count_obj_record(edge["op"], options)
        _check_by_default(edge["op"], options)
        try:
            executor=edge["executor"]
            if edge["op"] == "mesh_unfold_raster" and coordinates and coordinates["unit"] not in ("mm", "unknown"):
                raise ArgError('mesh_unfold_raster uses millimetres. Reload with target_unit="mm", then unfold again.')
            if _is_isolated(edge):
                # 台帳 op(光学・照明・合成の入口): 隔離した子プロセスで、時間とメモリの上限つきで走らせる。
                #   引数は validate_pipeline が台帳の仕様で検査済み。ここでは境界を越える直前にもう一度見る。
                call_params = {}
                literal = {}
                public = operator_options.schema(edge["op"])
                params.update(options)
                for pname, pvalue in params.items():
                    if pname in public or (pname in edge.get("ref_parameters", {})
                                           and isinstance(pvalue, np.ndarray)):
                        call_params[pname] = pvalue
                        continue
                    if (i, pname) in table_values:
                        call_params[pname] = table_values.pop((i, pname))
                        continue
                    if pname in normalized_spec.get("literal_inputs", ()) and not executor.get("mesh_parts"):
                        literal[pname] = _scalar_of(pvalue, "%s.%s" % (edge["op"], pname))
                        continue
                    row = next((r for r in edge.get("parameter_schema", []) if r["name"] == pname), None)
                    # ★2026-11-15: 解決した後の値を必ず検査する(以前は {"ref"} / {"profile"} で書いた引数を飛ばしていた)。
                    #   profile の値は仕様に合えば通る。ref の先(配列・表)は台帳 op の引数にできないので、ここで断る
                    #   (数 1 個の入力は上の literal_inputs の道で受ける)。
                    if row is None or _check_isolated_param(edge["op"], row, pvalue):
                        raise ArgError("stage %d (%s): parameter %r failed re-validation" % (i, edge["op"], pname))
                    if pname in executor.get("array_params", ()) and isinstance(pvalue, list):
                        # 見本で配列だった引数(K など)は、JSON の list のままでは op が添字で読めない。型は台帳の種で決め、値の
                        #   見た目では決めない: 番号の表(faces など、kind=int)は整数、行列や座標は 1 や 0 だけで書かれていても小数
                        pvalue = np.asarray(pvalue, dtype=np.int64 if row.get("kind") == "int" else np.float64)
                    call_params[pname] = pvalue
                data_args = []
                supplied = iter(args)
                for dname, dsort in zip(executor.get("data_names", []), edge["inputs"]):
                    if dname in literal:
                        data_args.append(literal[dname])
                    elif dname in normalized_spec.get("literal_inputs", ()) and executor.get("mesh_parts"):
                        data_args.append(call_params.pop(dname))
                    else:
                        item = next(supplied)
                        if dsort == "file":
                            # A file handle carries checked bytes, never a path to open in the worker.
                            # ワーカーには検査済みのバイト列を渡し、パスを開かせない。
                            if not isinstance(item, np.ndarray) or item.ndim != 1 or item.dtype != np.uint8:
                                raise ArgError("Use a WAV file handle from fullseye_load_image.")
                        elif dsort in _SCALAR_INPUT_SORTS:
                            item = _scalar_of(item, "%s.%s" % (edge["op"], dname))
                        elif dsort in _SEQUENCE_SORTS and isinstance(item, np.ndarray) and item.ndim == 3:
                            # MCP の handle は (T,H,W) の配列。台帳 op は 2-D の list を受ける(3-D は意味が曖昧なので断る)
                            item = [np.ascontiguousarray(frame) for frame in item]
                        elif dsort in _LABEL_SORTS:
                            item = _integral_labels(item)
                        data_args.append(item)
                if ("vertices" in executor.get("literal_inputs", ()) and executor.get("mesh_parts")
                        and isinstance(data_args[0], (list, tuple))):
                    if len(data_args[0]) != 2 or "faces" in call_params:
                        raise ArgError("Use a mesh handle by itself, or pass a points handle with params.faces.")
                    vertices, faces = data_args[0]
                    data_args = [vertices]
                    call_params["faces"] = faces
                with fullseye_time.step(edge["op"]):
                    out, isolated_info = _run_isolated_stage(edge, data_args, call_params, sample_info=sample_info)
                advice = isolated_info.pop("measurement_notices", [])
                if edge["output"] in _SEQUENCE_SORTS:
                    out = _stack_sequence(out, edge["op"])
            elif executor["kind"]=="identity":                      # show_image: the picture goes on unchanged
                out=args[0]
                if course is not None:
                    course.now(out, _provenance_label(metas[0]), source=metas[0].get("handle"),
                               labels=metas[0]["sort"] in _LABEL_SORTS)
            elif executor["kind"]=="registry":
                import ops as runtime_ops
                incoming=args if len(args)>1 else args[0]
                registered=runtime_ops._BY_NAME[executor["alias"]]
                call_name = name if use_spelling else executor["alias"]
                actual=(registered.fn.__module__,registered.fn.__qualname__)
                expected=(executor["module"],executor["callable"])
                if actual != expected:
                    raise RuntimeError("registry target mismatch: %r != %r"%(actual,expected))
                with backend_safe.strict_mode(True), backend_safe.current_op(edge["op"]):
                    # ★2026-11-05(敵対的検証 C2): 以前は CPU の段が registered.fn を直接呼び、fullseye_apply
                    #   (fullseye.apply(on_error="raise"))が持つ入口の契約(dtype、非有限、ノブ、空・次元、
                    #   extra_checks)を全部飛ばしていた —— uint8 200 のハンドルに gaussian が uint8 200 を返した。
                    #   全段を同じ入口に通す。テンプレートも apply(template=...) で同じ検査を受ける。
                    stage_template = template_value if edge["op"] in _TEMPLATE_REQUIRED_OPS else None
                    # 段ごとに転送するので、規則も段ごとに通す(auto のときだけ CPU に残ることがある)
                    if device == "cuda" and len(args) == 1:
                        stage_decision=fullseye.explain_device(a.get("device", "cpu"), stages=(edge["op"],),
                                                               shape=np.shape(incoming))
                        stage_device=stage_decision["resolved"]
                    else:
                        stage_decision={"device":"cpu","path":"cpu",
                                        "reason":(pipeline_decision.get("reason") if device != "cuda"
                                                  else "multi_input")}
                        stage_device=device if len(args) == 1 else "cpu"
                    if options:
                        stage_decision = {"device": "cpu", "resolved": "cpu", "path": "cpu", "reason": "explicit_options"}
                        stage_device = "cpu"
                    stage_devices.append({"stage":i,"op":edge["op"],
                                          "device":stage_decision["device"] if stage_device == "cuda" else "cpu",
                                          "path":stage_decision.get("path") if stage_device == "cuda" else "cpu",
                                          "reason":stage_decision.get("reason")})
                    stage_mark = backend_safe.mark()
                    with fullseye_time.step(edge["op"]), count_record as counts:
                        out=fullseye.apply(incoming, call_name, float(normalized_spec["a"]),
                                           float(normalized_spec["b"]),
                                           device=(stage_device if len(args) == 1 else "cpu"),
                                           on_error="raise", template=stage_template,
                                           params=options)
                    told = [e for e in _redact_backend_events(backend_safe.events_since(stage_mark), store.roots)
                            if e.get("notice")]
                    if gpu_effective and stage_device == "cuda" and parity_check and len(args) == 1 \
                            and isinstance(out, np.ndarray):
                        cpu=fullseye.apply(incoming,call_name,float(normalized_spec["a"]),
                                           float(normalized_spec["b"]),device="cpu",on_error="raise",
                                           template=stage_template)
                        if isinstance(cpu,np.ndarray) and cpu.shape == out.shape:
                            parity_meta={"approximate":True,"max_abs_diff_vs_cpu":float(
                                np.max(np.abs(np.asarray(out,np.float64)-np.asarray(cpu,np.float64))))}
            else:
                fn=getattr(importlib.import_module(executor["module"]),executor["callable"])
                args=_python_stage_inputs(args, normalized_spec.get("in_sorts") or edge["inputs"], edge["op"])
                with fullseye_time.step(edge["op"]), operator_options.sample_units(sample_info):
                    if edge["op"] == "blob_label":
                        params.update(options)
                    out=fn(*args,**params)
        except Exception as exc:  # noqa: BLE001
            if edge["op"] == "read_wav_channels" and isinstance(exc, ArgError):
                raise
            failed.add("stage:%d"%i)
            reason = "execution_failed"
            error = {"type": type(exc).__name__,
                     "message": safe_exception_detail(exc, roots=store.roots,
                                                       include_type=False, max_chars=300), **_misfit_of(exc)}
            if getattr(exc, "reason", None) in ("time_limit", "memory_limit", "output_limit"):
                # 隔離実行の上限: どの上限に当たったかと、その値を返す(黙って長く走らせない)
                reason = "resource_limit"
                error.update({"limit": exc.reason, **_isolated_limits()})
            elif getattr(exc, "reason", None) == "op_error" and getattr(exc, "error_type", None):
                error["type"] = exc.error_type
            if getattr(exc, "reason", None):
                _log("isolated", edge["op"], "failed", exc.reason)
            failed_rec = {"stage":i,"ref":"stage:%d"%i,"op":edge["op"],
                          "a": normalized_spec.get("a", 0.5), "b": normalized_spec.get("b", 0.5),
                          "status":"failed",
                          "reason":reason,"error":error}
            if _is_isolated(edge):
                wedge = re.match(r"^(\w+: the \d+ angles span only \d+\.\d+ degrees), a deliberately narrow scan wedge",
                                 error["message"]) if error["type"] == "ValueError" else None
                if wedge and any(row["name"] == "allow_narrow_wedge" for row in edge["parameter_schema"]):
                    if edge["op"] in _NARROW_WEDGE_RETRY_OPS:
                        narrow_wedges.append(i)
                    elif edge["op"] == "sinogram_center_of_rotation":
                        error["message"] = (wedge[1] + ". Use a wider span in degrees. For an intentional narrow "
                                            "scan, pass allow_narrow_wedge=true and choose a min_condition "
                                            "appropriate to the scan's conditioning.")
                elif edge.get("example"):
                    failed_rec["example"] = edge["example"]
            records.append(failed_rec)
            release(refs + param_refs)
            continue
        out_sort=metas[0]["sort"] if edge["output"]=="poly" and metas else edge["output"]
        ref="stage:%d"%i
        produced_bytes=_value_nbytes(out)
        intermediate_bytes+=produced_bytes
        try:
            _enforce_pixel_limit(out,"stage %d (%s)"%(i,edge["op"]))
            if intermediate_bytes > intermediate_limit:
                raise ArgError("pipeline intermediate bytes %d exceeds limit %d at stage %d (%s)" %
                               (intermediate_bytes,intermediate_limit,i,edge["op"]))
        except ArgError as exc:
            failed.add(ref)
            records.append({"stage":i,"ref":ref,"op":edge["op"],
                            "a": normalized_spec.get("a", 0.5), "b": normalized_spec.get("b", 0.5),
                            "status":"failed",
                            "reason":"resource_limit","bytes":produced_bytes,
                            "cumulative_bytes":intermediate_bytes,"error":{
                                "type":type(exc).__name__,"message":str(exc)}})
            release(refs + param_refs)
            del out
            continue
        array_sorts={"image","color","region","images","seq<image>","points","volume","depth","normalmap"}
        invalid=(out_sort in array_sorts and not isinstance(out,np.ndarray))
        if isinstance(out,np.ndarray) and out.dtype.kind in "fc" and edge["op"] in _NAN_IS_A_VALUE_OPS:
            # R077-MCP: NaN は op の説明どおりの値(ケラレた光線)。無限大だけを不正な出力とする
            invalid=invalid or bool(np.isinf(out).any())
        else:
            invalid=invalid or (isinstance(out,np.ndarray) and out.dtype.kind in "fc" and not np.isfinite(out).all())
        if invalid:
            failed.add(ref); records.append({"stage":i,"ref":ref,"op":edge["op"],
                    "a": normalized_spec.get("a", 0.5), "b": normalized_spec.get("b", 0.5),
                    "status":"failed",
                    "reason":"invalid_output","out_sort":out_sort})
            release(refs + param_refs)
            continue
        output_coordinates = coordinates if edge["op"] in ("mesh_cut_open", "mesh_unfold") else None
        if output_coordinates is not None and edge["op"] == "mesh_unfold":
            output_coordinates = dict(output_coordinates, up="z")
        unchanged_samples = metas[0].get("sample_info") if args and out is args[0] else None
        meta=store.put(out,data_kind=out_sort,provenance=[{"pipeline":edge["op"],"inputs":refs}],
                       coordinates=output_coordinates, sample_info=unchanged_samples)
        values[ref]=(meta,out); handle=meta["handle"]
        st=stats_of(out) if isinstance(out,np.ndarray) else {"kind":type(out).__name__}
        vd=verdict_of(st,op_name=edge["op"],out_sort=out_sort) if isinstance(out,np.ndarray) else {
            "verdict":"value","escalate":False,"reasons":[]}
        rec={"stage":i,"ref":ref,"op":edge["op"],"inputs":refs,
             "a": normalized_spec.get("a", 0.5), "b": normalized_spec.get("b", 0.5),
             "status":"ok",
             "params":spec.get("params",{}),"out_sort":out_sort,"handle":handle,"stats":st,**vd,"degraded":told}
        if advice := [*advice, *backend_safe.advice_since(advice_mark)]:
            rec["advice"] = advice
        if counts:
            rec["connectivity"] = counts
        choices = operator_options.choice_record(edge["op"], normalized_spec.get("b", 0.5), options)
        if choices:
            rec["choices"] = choices
        if told:
            reason = "入力の形が合わず、値は計算結果ではない"
            rec.update(escalate=True, reasons=list(vd["reasons"]) + [reason])
        if parity_meta is not None:
            rec["parity"] = parity_meta
        if isinstance(out, np.ndarray) and out_sort not in _BULKY_SORTS and out.size <= 256:
            # ★2026-11-13: 複素数の配列(Jones ベクトルなど)をそのまま tolist すると JSON にできず、道具ごと落ちた
            rec["value"] = ({"re": out.real.tolist(), "im": out.imag.tolist()} if out.dtype.kind == "c"
                            else _nan_as_null(out.tolist()))
            if out.dtype.kind == "f" and not np.isfinite(out).all():
                rec["value_null"] = "null marks a NaN of the op's own result (a vignetted ray)"
        if normalized_spec.get("named_params"):
            rec["named_params"] = normalized_spec["named_params"]
        if isinstance(out,np.ndarray) and vd.get("escalate") and not links and a.get("vision","auto")!="none":
            links=_maybe_thumb(store,meta,args[0] if args else None,out,vision=a.get("vision","auto"),
                               escalate=True,quantity=False,tag="stage%d_%s"%(i,edge["op"]))
            for link in links: link["description"]="段 %d(%s): "% (i,edge["op"])+link["description"]
        if isinstance(out,np.ndarray) and a.get("vision") == "thumb" and not links:
            forced["output" if ref in outputs else "stage"]=(meta,args[0] if args else None,out,i,edge["op"])
        if isolated_info is not None:
            rec["isolated"] = {"elapsed_s": round(isolated_info.get("elapsed_s", 0.0), 3),
                               "time_limit_s": isolated_info["time_limit_s"],
                               "memory_limit_bytes": isolated_info["memory_limit_bytes"]}
            if isolated_info.get("warnings"):
                rec["warnings"] = isolated_info["warnings"]
            meaning = _op_summary(edge["op"])
            if meaning:
                rec["meaning"] = meaning
            used = {}
            for row in edge.get("parameter_schema", []):
                if row["name"] in spec.get("params", {}) and row.get("unit") not in (None, "", "undocumented"):
                    used[row["name"]] = row["unit"]
            if used:
                rec["param_units"] = used
        if not isinstance(out,np.ndarray):
            rec["value_handle"],rec["handle"]=handle,None
            if isolated_info is not None:
                summary=_summarize_value(out,store,provenance=[{"pipeline_value":edge["op"],"stage":i}],
                                          preserve_handle=handle)
                if edge["op"] == "signal_level_intervals":
                    summary["units"].update(start="s", end="s", duration="s",
                                            peak="input level", mean="input level")
                if edge["op"] == "calibrate_sound_pressure":
                    summary["units"].update({key: unit for key, unit in {
                        "pressure_pa": "Pa", "pa_per_unit": "Pa per input unit", "tone_rms": "input sample units",
                        "fit_uncertainty_db": "dB", "uncertainty_db": "dB", "gain_spread_db": "dB",
                    }.items() if key in out})
                    warnings = list(out.get("warnings", []))
                    if not out["valid"]:
                        warnings.insert(0, "Calibration invalid: " + out["reason"])
                    else:
                        from acoustics import _CALIBRATION_FIT_USE, _CALIBRATION_INTERVAL_USE

                        warnings.extend((_CALIBRATION_INTERVAL_USE, _CALIBRATION_FIT_USE))
                    if warnings:
                        rec.setdefault("notices", []).extend(warnings)
                if edge["op"] == "read_wav_channels":
                    summary["units"].update(rate="Hz", time_origin="s", recording_duration="s")
                    if out.get("notice"):
                        rec.setdefault("notices", []).append(out["notice"])
                if edge["op"] in _ISOLATED_VALUE_UNITS and not isinstance(summary["value"], dict):
                    summary["units"]["value"] = _ISOLATED_VALUE_UNITS[edge["op"]]
                if edge["op"] == "mesh_volume" and coordinates and coordinates["unit"] != "unknown":
                    summary["units"]["value"] = coordinates["unit"] + "³"
                rec["value"]=summary["value"]; rec["units"]=summary["units"]
                rec["field_handles"]=summary["handles"]; rec["value_truncated"]=summary["truncated"]
                if summary.get("non_finite"):
                    rec["non_finite"]=summary["non_finite"]
                rec["_lines"]=_summary_lines(summary)
            else:
                normalized=_pipeline_json_value(
                    out,store,sort=out_sort,
                    provenance=[{"pipeline_value":edge["op"],"stage":i}],max_bytes=2048,
                    preserve_handle=handle)
                if normalized is not None:
                    rec["value"]=normalized
                if edge["executor"]["kind"] == "registry" and out_sort in ("feature", "measurement"):
                    rec.update(_measure_note(edge["op"], args))
        elif isolated_info is not None:
            rec["_array_lines"] = _array_lines(out, out_sort)
        records.append(rec)
        if course is not None and edge["executor"]["kind"] != "identity":
            course.add(out, _step_label(edge["op"], rec["a"], rec["b"], rec.get("named_params") or params),
                       source=handle, labels=out_sort in _LABEL_SORTS, data_kind=out_sort)
        release(refs + param_refs)
        if remaining[ref] <= 0:
            values.pop(ref,None)
    if not links and not failed:                                  # どの段も割れていなくても、頼まれた小図は付ける
        import ops as runtime_ops
        for key in ("output","stage"):
            if key in forced and not links:
                meta,shown_in,out,i,op_name=forced[key]
                links=_maybe_thumb(store,meta,shown_in,out,vision="thumb",escalate=False,
                                   quantity=op_name in runtime_ops.UNIT_RANGE_IS_NOT_THE_CONTRACT,tag="stage%d_%s"%(i,op_name))
                for link in links: link["description"]="段 %d(%s): "% (i,op_name)+link["description"]
    output_rows=[{"ref":ref,"handle":values[ref][0]["handle"],"sort":values[ref][0]["sort"]}
                 for ref in outputs if ref in values]
    first_failed=next((r["stage"] for r in records if r.get("status")=="failed"),None)
    visible_records=records if explicit else [r for r in records if r.get("status")!="skipped"]
    linear_specs=[(s["op"], s["a"], s["b"]) for s in checked["stages"]]
    try:
        import accel_bridge
        acceleration=accel_bridge.coverage(linear_specs)
    except Exception:  # noqa: BLE001 - metadata must not change execution outcome
        acceleration={"n_gpu_segments":0,"segments":[],"n_transfers":0}
    acceleration["requested"] = a.get("device", "cpu")
    on_gpu=[s for s in stage_devices if s["device"] == "cuda"]
    # MCP の pipeline は段ごとに fullseye.apply を呼ぶ(段の間は host に戻る)。だから転送は GPU で走った
    # 段ごとに往復 1 回。coverage の n_gpu_segments は常駐で繋いだ場合の値で、ここでは参考。
    acceleration["device"] = "cuda" if gpu_effective and on_gpu else "cpu"
    acceleration["n_transfers"] = 2 * len(on_gpu) if gpu_effective else 0
    paths=sorted({s["path"] for s in stage_devices}) or ["cpu"]
    acceleration["path"] = paths[0] if len(paths) == 1 else "mixed"
    acceleration["reason"] = (None if acceleration["device"] == "cuda"
                              else next((s["reason"] for s in stage_devices if s["reason"]),
                                        pipeline_decision.get("reason")))
    acceleration["stages"] = stage_devices
    for key in ("vram_free_mb", "vram_min_free_mb"):
        if key in pipeline_decision:
            acceleration[key] = pipeline_decision[key]
    result={"completed":sum(r.get("status")=="ok" for r in records),"failed":sum(r.get("status")=="failed" for r in records),
            "stopped_at":first_failed,"strict":True,"stages":visible_records,"outputs":output_rows,
            "intermediate_bytes":intermediate_bytes,"intermediate_byte_limit":intermediate_limit,
            "system_policy":policy,"acceleration":acceleration}
    stage_warnings = [message for record in records for message in record.get("warnings", [])]
    notices = [message for record in records for message in record.get("notices", [])]
    if notices:
        result["notices"] = notices
    if stage_warnings:
        result["warnings"] = stage_warnings
    missing_outputs=[ref for ref in outputs if ref not in values]
    if missing_outputs and not failed:
        result["missing_outputs"] = missing_outputs
        return _tool_error("pipeline output reference could not be resolved: %s" % ", ".join(missing_outputs), result,
                           max_structured_bytes=max_structured_bytes)
    if len(output_rows)==1:
        result.update({"handle":output_rows[0]["handle"],"out_sort":output_rows[0]["sort"],
                       "output_ref":output_rows[0]["ref"]})
    if not explicit and records:
        # handle・out_sort・output_ref・value・json は全部、同じ 1 つの出力(最後の段)の物。値が数なら handle もその数で、
        # 最後の配列(数えた領域など)は last_array_handle に別に書く。
        final=next((r for r in records if r.get("status")=="ok" and r.get("ref")==outputs[0]),None)
        last_array=next((r["handle"] for r in reversed(records)
                         if r.get("status")=="ok" and r.get("handle")),None)
        if last_array is not None and last_array != result.get("handle"):
            result["last_array_handle"]=last_array
        if final is not None and final.get("value_handle"):
            if "value" in final:
                result["value"]=final["value"]
            try: last_value=store.get(final["value_handle"])[1]
            except HandleError: last_value=None
            addon=_typed_json_addon(last_value,final.get("out_sort"),max_structured_bytes) if last_value is not None else None
            if addon is not None: result["json"]=addon[0]
    if failed:
        for r in records:
            r.pop("_lines", None)
            r.pop("_array_lines", None)
        bad=next(r for r in records if r.get("status")=="failed")
        # 本文は段ごとに 1 行(★2026-11-13: 以前は結果の JSON を丸ごと 1 行に繋いでいて、どの段がなぜ
        #   止まったかを本文から読めなかった)。
        lines = ["段 %d %s failed in strict mode: %s" % (bad["stage"], bad["op"], bad.get("reason"))]
        for r in records:
            err = r.get("error") or {}
            if r.get("status") == "ok":
                lines.append("段 %d %s: ok -> %s" % (r["stage"], r["op"], r.get("out_sort")))
            elif r.get("status") == "failed":
                detail = ("%s: %s" % (err.get("type"), err.get("message"))) if err else (r.get("out_sort") or "")
                lines.append("段 %d %s: 失敗 %s — %s" % (r["stage"], r["op"], r.get("reason"), detail))
                if err.get("limit"):
                    lines.append("  上限: %s(時間 %s 秒、メモリ %s MiB)" % (
                        err["limit"], err.get("time_limit_s"), int(err.get("memory_limit_bytes", 0)) >> 20))
                if r.get("example"):
                    lines.append("  動く見本: fullseye_pipeline(stages=%s)" % json.dumps(
                        r["example"]["stages"], ensure_ascii=False, separators=(",", ":"))[:400])
            else:
                lines.append("段 %d %s: 走らせていない(%s、止めたのは %s)" % (
                    r["stage"], r["op"], r.get("reason"), ", ".join(r.get("blocked_by", []))))
        if narrow_wedges and len(narrow_wedges) == result["failed"]:
            # 角度や入出力をそのまま再試行する / Keep the original angles and input/output references.
            stages = list(a["stages"])
            for index in narrow_wedges:
                stage = stages[index - 1]
                stages[index - 1] = dict(stage, params=dict(stage.get("params", {}), allow_narrow_wedge=True))
            retry_args = dict(a, stages=stages)
            change = ("If the narrow degree span is intentional, set only allow_narrow_wedge=true "
                      "in stage(s) %s. Angles stay in degrees." % ", ".join(map(str, narrow_wedges)))
            result["retry"] = {"tool": "fullseye_pipeline", "arguments": retry_args, "change": change}
            lines.append("  " + change)
            lines.append("  fullseye_pipeline " + json.dumps(retry_args, ensure_ascii=False, separators=(",", ":")))
        lines.extend(_caution_line(message) for message in stage_warnings)
        said = [r["error"]["notice"]["ja"] for r in records if "notice" in (r.get("error") or {})]
        return _tool_error(_told_first("\n".join(notices + lines), said), result, max_structured_bytes=max_structured_bytes)
    text=(("パイプライン %d 段 完走: "%sum(r.get("status")=="ok" for r in records)) +
          " -> ".join(r["op"] for r in records if r.get("status")=="ok"))
    table_lines = []
    # 配列の結果に書く handle は、応答の後も残る物だけ(最後の出力と、名指しした outputs)。途中の段の handle は捨てられる
    kept = {row["handle"] for row in output_rows} | {result.get("handle"), result.get("last_array_handle")}
    last_ok = next((r for r in reversed(records) if r.get("status") == "ok"), None)
    summarized_last = bool(last_ok and last_ok.get("_lines"))       # 最後の段が表・数の要約(本文に全部出る)
    for r in records:
        lines = r.pop("_lines", None)
        array_lines = r.pop("_array_lines", None)
        if r.get("status") != "ok" or not (lines or array_lines):
            continue
        table_lines.append("段 %d %s%s" % (r["stage"], r["op"], (": " + r["meaning"]) if r.get("meaning") else ""))
        if lines:
            table_lines.extend("  " + ln for ln in lines)
        else:
            table_lines.append("  " + array_lines[0] + ((" handle=%s" % r["handle"]) if r.get("handle") in kept else ""))
            table_lines.extend("  " + ln for ln in array_lines[1:])
    if table_lines:
        text += "\n" + "\n".join(table_lines)
    if not summarized_last:
        # 最後の段が配列か registry の値: 従来どおり、判定とその範囲を書く(★2026-11-15: 以前は、途中に表を返す
        #   台帳 op が 1 つでもあると、最後の値と判定の範囲が本文から落ちた)。
        text += "\n判定=ok value=%s" % result.get("value")
        text += "\n" + _verdict_scope_text()
        result["verdict_scope"] = "shape_only"
        last = next((r for r in reversed(records) if r.get("status") == "ok" and r.get("value_handle")), None)
        if last is not None and (last.get("meaning") or last.get("unit")):
            text += "\n値の意味(段 %d %s): %s%s" % (last["stage"], last["op"], last.get("meaning", ""),
                                                ("。単位 %s" % last["unit"]) if last.get("unit") else "")
        if (last is not None and last.get("measured", {}).get("scope") == "largest_connected_component"
                and last["measured"]["components_in_input"] > 1):
            # 成分が 1 個(select_largest の後など)なら全体を測ったのと同じなので、本文の注意は出さない
            n = last["measured"]["components_in_input"]
            text += "\n注意: 入力の領域の連結成分 %d 個のうち、最大の 1 つだけを測った値" % n + (
                "(他の %d 個は数に入っていない)" % (n - 1) if n > 1 else "")
        cautions = _ok_cautions(records, a, store)
        if cautions:
            result["cautions"] = cautions
            text += "".join("\n" + _caution_line(c) for c in cautions)
    text += "".join("\n" + _caution_line(message) for message in stage_warnings)
    from fullseye.misfit import notes
    text = _told_first("\n".join([*notices, text]), [n for r in records for n in notes([*(r.get("degraded") or ()), *r.get("advice", ())])])
    return tool_result(text,result,links=links,max_structured_bytes=max_structured_bytes)


def _fix_text(a: dict, store: HandleStore) -> dict:
    with store.transaction():
        return _fix_text_impl(a, store)


def _fix_text_impl(a: dict, store: HandleStore) -> dict:
    """:func:`glyphops.correct_spec` を MCP から。**color ハンドル以外は拒否**し、
    直した画像はハンドルと全解像度 PNG(resource_link)の両方で返す —— 呼ぶ側(LLM)は
    画素を見られないので、ファイルとして受け取れる形が要る。"""
    import glyphops
    meta, arr = store.get(a["handle"])
    if meta["sort"] != "color":
        raise ArgError("fix_text は color(HxWx3)のハンドルを取る(いま %s)。"
                       "load_image を color=true で読み直す" % meta["sort"])
    policy: dict = {"mode": a.get("mode", "repair_flagged")}
    if "threshold" in a:
        policy["threshold"] = float(a["threshold"])
    rgb = np.asarray(arr, np.float64)
    if rgb.max() > 1.0:
        rgb = rgb / 255.0
    has = [("bbox" in it) for it in a["items"]]
    if any(has) and not all(has):
        raise ArgError("bbox は全部の行に付けるか、全部省く(混在は不可: 検出した行と与えた箱の"
                       "対応が決まらない)")
    layout = None
    if not any(has):
        # ★bbox が無いときは glyphops.make_spec に任せる。版面が取れなければ items に bbox が
        #   入らない = 黙って外れた箱で直すことは起きない。ここでは理由を付けて断る。
        spec = glyphops.make_spec(rgb, [it["text"] for it in a["items"]], policy)
        layout = spec["layout"]
        if layout["status"] != "ok":
            return _tool_error("fix_text: 行の位置が取れない —— %s。bbox を与えて呼び直す"
                               % layout["reason"], {"layout": layout})
    else:
        spec = {"items": [{"text": it["text"], "bbox": [float(v) for v in it["bbox"]]}
                          for it in a["items"]], "policy": policy}
    try:
        out, rep = glyphops.correct_spec(rgb, spec)
    except (RuntimeError, ValueError, FileNotFoundError) as exc:
        return _tool_error("fix_text: %s" % exc, {"error": str(exc)})
    prov = list(meta["provenance"]) + [{"fix_text": {
        "mode": rep["mode"], "items": len(spec["items"]),
        "threshold": rep["threshold"], "floor_source": rep["floor_source"]}}]
    om = store.put(out, data_kind="color", provenance=prov)
    full = store.write_thumb(om["handle"], out, "fixed")
    links = [_file_link(full, os.path.basename(full), "image/png",
                        "直した画像そのもの(全解像度、縮小していない)")]
    fine = ("ok", "replaced", "rewritten")
    bad = [it for it in rep["items"] if it["status"] not in fine]
    suspicious = any(it.get("mismatch") == "unrelated" for it in rep["items"])
    vision = a.get("vision", "auto")
    if vision == "thumb" or (vision == "auto" and (bad or suspicious)):
        sbs = side_by_side(rgb, out, out_is_quantity=False)
        if sbs is not None:
            pth = store.write_thumb(om["handle"], sbs, "before_after")
            links.append(_file_link(pth, os.path.basename(pth), "image/png",
                                    "前後の対比(左が入力・右が出力)"))
    marks = {"ok": "・", "replaced": "◆", "rewritten": "◆", "failed_verification": "×",
             "skipped": "?"}
    lines = ["fix_text(mode=%s, 床=%.4f from %s, 書体 %d 本) → %s" % (
        rep["mode"], rep["threshold"], rep["floor_source"], rep["fonts"], om["handle"])]
    for it in rep["items"]:
        cells = "".join(marks.get(c.get("status", ""), "?") for c in it.get("cells", ()))
        extra = ""
        if it.get("reason"):
            extra += "  %s[%s]" % (it["reason"], it.get("reason_code", ""))
        if it.get("mismatch") in ("typo", "unrelated"):
            extra += "  mismatch=%s(壊れ %.0f %%, 距離 %.3f)" % (
                it["mismatch"], 100 * it.get("mismatch_fraction", 0.0), it.get("mismatch_distance", 0.0))
        lines.append("- %-19s %-16s %s%s" % (it["status"], it["text"], cells, extra))
    lines.append("記号: ・無事 ◆直した ×検証不通過(元に戻した) ?直せない。"
                 "unrelated は「元の字が指示と無関係」の疑い —— 指示か画像のどちらかを確かめる")
    structured = {"handle": om["handle"], "sort": "color", "shape": om["shape"],
                  "provenance": prov, "report": rep, "fixed_png": full,
                  "items": spec["items"]}                      # 使った bbox(自動検出なら検出値)
    if layout is not None:
        structured["layout"] = layout
        lines.insert(1, "bbox は自動検出(%d 行): %s" % (
            layout["n_lines"], ", ".join(str(it["bbox"]) for it in spec["items"])))
    return tool_result("\n".join(lines), structured, links=links)


def _inspect(a: dict, store: HandleStore, *,
             max_structured_bytes: int | None = None) -> dict:
    max_structured_bytes = _response_budget(max_structured_bytes)
    meta, arr = store.get(a["handle"])
    if not isinstance(arr, np.ndarray):
        normalized, non_finite, issue, measured = _inspect_json_value(arr, max_structured_bytes)
        text = "%s sort=%s value=%s" % (meta["handle"], meta["sort"],
                                         _inspect_text_value(arr))
        if issue is not None:
            text += "\nvalue omitted from structuredContent: %s" % issue
            result = tool_result(text, dict(meta), max_structured_bytes=max_structured_bytes)
            result.pop("structuredContent", None)
            result.setdefault("_meta", {}).setdefault("fullseye", {}).update(
                {"structured_dropped": True, "reason": issue,
                 "bytes": measured, "limit": max_structured_bytes})
            return result
        structured = {**meta, "value": normalized}
        if non_finite:
            structured["non_finite"] = non_finite
        return tool_result(text, structured, max_structured_bytes=max_structured_bytes)
    last_op = next((p["apply"] for p in reversed(meta["provenance"]) if "apply" in p), None)
    st, vd = _describe(meta, arr, op_name=last_op)
    import ops
    quantity = last_op in ops.UNIT_RANGE_IS_NOT_THE_CONTRACT
    links = _maybe_thumb(store, meta, None, arr, vision=a.get("vision", "auto"),
                         escalate=vd["escalate"], quantity=quantity, tag="inspect")
    structured = {**meta, "stats": st, **vd}
    text = "%s  sort=%s  来歴=%s\n%s" % (meta["handle"], meta["sort"],
                                          json.dumps(meta["provenance"], ensure_ascii=False)[:200],
                                          _stats_line(st, vd))
    addon = _typed_json_addon(arr, meta["sort"], max_structured_bytes)   # 小さい型付きなら封筒 + Markdown
    if addon is not None:
        env, md = addon
        structured["json"] = env
        if md:
            text += "\n\n" + md
    return tool_result(text, structured, links=links, max_structured_bytes=max_structured_bytes)


# --------------------------------------------------------------------------- #
# 人の画面の窓                                                                  #
# --------------------------------------------------------------------------- #
#: show / window / place を受ける道具と、窓の道具。
_SHOWING_TOOLS = frozenset({"fullseye_load_image", "fullseye_apply", "fullseye_pipeline"})
_WINDOW_TOOLS = frozenset({"fullseye_show", "fullseye_windows"})
#: 絵の型。小さい配列や N x 2 の配列でも、この型なら絵として見せる。
_PICTURE_SORTS = frozenset({"image", "image2d", "color", "rgb", "rgbimage", "rgba", "region", "mask", "labels", "labels2d", "depth"})
#: 道具の説明を読まない模型にも「人には見せた物しか見えない」を伝える(initialize と server/discover)。
INSTRUCTIONS = (
    "Search the Fullseye catalog before selecting and calling image operators. "
    "Use data_kind, in_kind and out_kind for data-kind arguments. Request both spellings in structured results "
    "with params._meta['fullseye/dataKindKeys']=true. "
    "The person sees only what you show: pass show=true to fullseye_load_image, fullseye_apply or fullseye_pipeline, or call "
    "fullseye_show(handle=...), fullseye_show(text=...), (table=...), (number=...) or (graph=...). "
    "fullseye_windows lists, arranges, saves and closes the windows. For an image file that you have "
    "written yourself, also with cv2 or matplotlib, run in the shell: fullseye show out.png")
_MYSELF: dict | None = None
_READY = False
_CLIENT_INFO: dict = {}


def _remember_client(info: Any) -> None:
    """clientInfo.name(窓の題の先頭に出る、会話の名前の元)。"""
    if isinstance(info, dict) and isinstance(info.get("name"), str) and info["name"].strip():
        _CLIENT_INFO["name"] = info["name"][:200]


def _myself() -> dict:
    """このサーバのプロセスと、つないでいるクライアントの呼び名。窓はこのプロセスと一緒に閉じる。"""
    global _MYSELF
    import fullseye_view_owner
    if _MYSELF is None:
        _MYSELF = fullseye_view_owner.myself()
    return dict(_MYSELF, client=fullseye_view_owner.client_name(_CLIENT_INFO["name"]) if _CLIENT_INFO else None)


def _get_ready() -> None:
    """最初の道具の呼び出しで 1 回: 窓のプロセスを裏で用意し、最初の絵を待たせない。画面の無い所・試験の中では何もしない。
    失敗しても何も言わない(理由は最初の表示の答えに出る)。"""
    global _READY
    if _READY:
        return
    _READY = True

    def work():
        try:
            import fullseye_view
            if not fullseye_view.why_not():
                fullseye_view.prepare(_myself())
        except Exception as exc:  # noqa: BLE001 - 道具の答えには関わらない
            _log("viewer", "not ready", type(exc).__name__)

    threading.Thread(target=work, name="fullseye-viewer", daemon=True).start()


def _close_windows() -> None:
    """接続が終わった: このサーバが開いた窓を閉じる。"""
    if _MYSELF is not None:
        import fullseye_view
        fullseye_view.bye(_MYSELF)


def _plain_view_args(name: str, args: Any) -> Any:
    """窓の引数の書き方の揺れ(show="true"、window=2、place=[0,0,0.5,1]、zoom=4、at="10,20"、null)を、広告している形に揃える。"""
    if name not in _SHOWING_TOOLS | _WINDOW_TOOLS or not isinstance(args, dict):
        return args
    import fullseye_view
    keys = {"show", "window", "place", "screen", "zoom", "at", "area", "title", "name", "what", "action", "view", "kind", "options", *_CONTENT}
    a = {k: v for k, v in args.items() if v is not None or k not in keys}
    if name == "fullseye_show":
        import fullseye_view_text
        try:
            a = fullseye_view_text.fold(a)                       # units=... の横書きも通す
        except ValueError as exc:
            raise ArgError(str(exc)) from None
        if isinstance(a.get("append"), str):
            a["append"] = a["append"].strip().lower() in ("true", "yes", "1", "on")
    if isinstance(a.get("show"), str):
        word = a["show"].strip().lower()
        a["show"] = {"true": True, "yes": True, "on": True, "1": True, "result": True, "": False, "false": False, "no": False,
                     "off": False, "0": False, "step": "steps", "all": "steps", "every": "steps"}.get(word, word)
        if a["show"] not in (True, False, "steps"):
            raise ArgError('arguments.show is true (the result) or "steps" (every step in the same window), not %s'
                           % _json_value(args["show"]))
    if name == "fullseye_show":                                 # 設定を options の外に書いても通す
        known = {"labels"}.union(*(fullseye_view_kinds.options_of(k) for k in fullseye_view_kinds.KINDS))      # labels: [3, 7]
        beside = {k: a.pop(k) for k in list(a) if k in known and k not in TOOLS[name]["inputSchema"]["properties"]}
        if beside and isinstance(a.get("options", {}), dict):
            a["options"] = {**beside, **a.get("options", {})}
    for key in ("window", "zoom"):
        if isinstance(a.get(key), (int, float)) and not isinstance(a[key], bool):
            a[key] = "%g" % a[key]
    if isinstance(a.get("view"), list) and all(isinstance(v, (int, float)) for v in a["view"]):    # [30, 20] と書かれても "30,20" と同じ
        a["view"] = ",".join("%.10g" % v for v in a["view"])
    place = a.get("place")
    if isinstance(place, dict):
        place = [place.get(k, "?") for k in ("x", "y", "width", "height")]
    if isinstance(place, list):
        a["place"] = ",".join("%.10g" % v if isinstance(v, (int, float)) else str(v) for v in place)
    for key in ("at", "area"):
        if isinstance(a.get(key), str):
            try:
                a[key] = [float(v) for v in re.split(r"[\s,;x()\[\]]+", a[key]) if v]
            except ValueError:
                pass
    if isinstance(a.get("action"), str):
        a["action"] = fullseye_view.action_word(a["action"])
        if a["action"] in ("show", "open", "display", "view", "new"):
            raise ArgError("fullseye_windows opens no window: call fullseye_show(handle=..., window=..., place=...)")
    return a


def _check_view_words(a: dict, computes: bool = True) -> None:
    """窓の名前と場所の言葉を、計算や読み込みの前に調べる(違えば正しい言葉を添えて断る)。

    *computes*: 処理を伴う道具。数だけの window(「9 の窓」か「9 px」か分からない)と、開いていない番号は、計算の前に断る。"""
    import fullseye_view
    import fullseye_view_place
    try:
        fullseye_view_place.parse(a.get("place"))
        if a.get("window") is not None:
            a["window"] = fullseye_view.target(a["window"], _myself()) if computes else fullseye_view.window_word(a["window"])
    except ValueError as exc:
        raise ArgError(str(exc)) from None


def _course(a: dict):
    """見せることを頼まれた呼び出しの :class:`fullseye_view.Steps`。頼まれていなければ None(窓の名前か場所を書いたら、頼まれている)。

    段 ``show_image`` を持つ pipeline は、その段の絵だけを見せる(``show`` も書けば結果も)。"""
    asked = bool(a.get("show") or a.get("show") is None and (a.get("window") or a.get("place") or a.get("lut") or a.get("range")))
    inside = any(isinstance(s, dict) and s.get("op") == "show_image" for s in a.get("stages") or ()) and not a.get("dry_run")
    if not (asked or inside):
        return None
    import fullseye_view
    _check_view_words(a)
    course = fullseye_view.Steps(a.get("show") or True, window=a.get("window"), place=a.get("place"), server=_myself(),
                                 colours={"lut": a.get("lut"), "range": a.get("range")})
    course.asked = asked
    return course


def _step_label(op: str, a, b, params: dict | None) -> str:
    """``"gaussian sigma_px=2"`` / ``"otsu a=0.5"``: 窓の題と段の帯に書く、op の名前と使った値。"""
    if params:
        used = ["%s=%s" % (k, "%.4g" % v if isinstance(v, float) else v) for k, v in params.items()
                if isinstance(v, (int, float, str, bool))]
        return " ".join([op] + used)[:120]
    import api
    import ops
    return api._stage_label(op, float(a), float(b)) if op in ops._BY_NAME else op


def _provenance_file(meta: dict) -> str | None:
    """ハンドルがファイルをそのまま読んだ物なら、その場所(人に見せる形)。"""
    last = (meta.get("provenance") or [{}])[-1]
    return str(last["load"]) if last.get("load") else None


def _provenance_label(meta: dict) -> str:
    """ハンドルの絵を何と呼ぶか: 読んだファイルの名前か、最後の op の名前(分かれば使った値も)。"""
    last = (meta.get("provenance") or [{}])[-1]
    if last.get("load"):
        return os.path.basename(str(last["load"]))
    if last.get("apply"):
        return _step_label(last["apply"], last.get("a", 0.5), last.get("b", 0.5), None)
    return str(last.get("pipeline") or meta.get("sort") or "picture")


def _viewable(path: str, arr, store: HandleStore):
    """窓に出す物: 窓の側の読み手が読んだファイルの絵(パスの検査は load_image と同じ)。読めなければ、読み込んである配列。"""
    import fullseye_view
    real = store._check_path(next((r["path"] for r in store.samples() if r["name"] == path), path))
    try:
        return fullseye_view.pack(real)
    except Exception:  # noqa: BLE001 - 理由は問わない。配列は読めている
        return arr


def _shown_facts(answer: dict, store: HandleStore) -> dict:
    """窓の答えのうち、MCP の結果に載せる形(ホストのパスは出さない)。"""
    facts = {k: v for k, v in answer.items() if v not in (None, "")}
    for row in [facts, *facts.get("windows", ())]:
        for key in ("file", "source"):
            if isinstance(row.get(key), str) and os.path.isabs(row[key]):
                row[key] = store.display_path(row[key])
    return facts


def _with_shown(result: dict, course, store: HandleStore) -> dict:
    """見せた結果(出せたか、出せなければ理由、いま開いている窓)を道具の答えに足す。"""
    if course is None or result.get("isError") and not (course.every and course.answer):
        return result
    answer = course.done()
    structured = result.get("structuredContent")
    handle = structured.get("last_array_handle") or structured.get("handle") if isinstance(structured, dict) else None
    if not answer.get("shown") and handle:
        answer["hint"] = 'fullseye_inspect(handle="%s", vision="thumb") gives a small PNG' % handle
    answer.update(_shown_facts(answer, store))
    result["content"][0]["text"] += "\n" + str(answer)
    if isinstance(structured, dict):
        structured["shown"] = _shown_part(answer)
    return result


def _shown_part(answer: dict) -> dict:
    """答えの ``shown``: 見せた結果。どの道具でも同じ形(dict)。"""
    part = {k: answer[k] for k in ("shown", "reason", "window", "name", "title", "steps", "dropped", "dropped_why", "remark", "covered", "left_pinned",
                                   "lost", "closed_by_person", "viewer", "state_warning") if answer.get(k) is not None}
    if "viewer" not in part:                                    # 窓のプロセスが答えていない(画面が無い、など)
        import fullseye_view
        part["viewer"] = {"version": fullseye_view.version(), "kinds": list(fullseye_view.KINDS)}
    return part


def _tell_unseen(result: dict, store: HandleStore) -> dict:
    """新しい絵を返したが見せていない: 人にはまだ見えていないことと、見せる呼び出しを 1 行で書く(窓を開けない所では書かない)。"""
    structured = result.get("structuredContent")
    handle = (structured.get("last_array_handle") or structured.get("handle")
              if isinstance(structured, dict) and not result.get("isError") else None)
    if isinstance(handle, str) and handle in store._meta:
        import fullseye_view
        if not fullseye_view.why_not() and fullseye_view.picture_rank(store._arr[handle], store._meta[handle].get("sort")) == 2:
            result["content"][0]["text"] += ("\n人にはまだ見えていない / the person does not see it yet: "
                                             "fullseye_show(handle=\"%s\") or show=true" % handle)
    return result


#: 窓の中身のうち、絵でない 3-D の型と、表・グラフの窓。絵を受ける op には、絵に直さずその型のまま渡す(op が型で断る)。
_WINDOW_3D = frozenset({"points", "mesh"})
_WINDOW_NUMBERS = frozenset({"text", "table", "number", "graph"})


def _put_3d(value, sort: str, provenance: list, store: HandleStore) -> tuple[dict, str]:
    """点群・メッシュ・高さをハンドルにする。返り値は (meta, 言い添える文)。

    points / mesh を受ける op は座標(と面)だけを取るので、色や値は別のハンドルにして ``meta["attributes"]`` に書く。黙って捨てない。"""
    parts = value if isinstance(value, tuple) else (value,)
    n = 2 if sort == "mesh" else 1
    more = {}
    for part in parts[n:]:
        key, kind = ("values", "signal") if part.ndim == 1 else ("colors", "matrix")
        more[key] = store.put(part, data_kind=kind, provenance=provenance + [{"attribute": key}])["handle"]
    meta = store.put(parts[:2] if sort == "mesh" else parts[0], data_kind=sort, provenance=provenance)
    more = {key: handle for key, handle in more.items() if handle in store._meta}
    if len(parts) == n:
        return meta, ""
    if not more:
        return meta, "the handle holds the coordinates only: there was no room for the colours or values"
    meta["attributes"] = more
    return meta, ("the handle %s holds the coordinates only; %s. To show them together: fullseye_show(handle=\"%s\", options=%s)" % (
        meta["handle"], " and ".join("the %s are in %s, in the same order" % (key, handle) for key, handle in more.items()),
        meta["handle"], json.dumps(more)))


def _window_handle(value, store: HandleStore, want: str | None = None, said: list | None = None, split: bool = False):
    """``window:before`` / ``window:W2`` をその窓の絵のハンドルにする。ほかの値はそのまま。

    *want* は受け手の op の入力の型。値はファイルから読んだ時と同じ(``fullseye_view.window_image``)。色の窓から灰色を作った時は
    *said* に書く(黙って変えない)。*split*(``channel_mode="split"``): op は 1 色ずつ受けるので、色の窓は色のまま渡す。"""
    import fullseye_view
    name = fullseye_view.source_window(value)
    if name is None:
        return value
    try:
        array, facts = fullseye_view.window_data(name, _myself())
        called, colour = "%s: %s" % (facts["window"], facts["name"]), not isinstance(array, tuple) and array.ndim == 3
        if split and colour and want in ("image", "region"):
            want = "color"
        turned = "%s shows a colour picture; it was computed with its grey version" % called
        own = store._meta.get(facts.get("source"))
        if own is not None and (want not in ("image", "color") or split and own["sort"] in _COLOUR_SORTS or own["sort"] == want or own["sort"] not in ("image", "color", "rgba")
                                or want == "color" and not colour):
            if colour and own["sort"] == "image" and said is not None:
                said.append(turned)
            return own["handle"]                                # このサーバの結果: 型も来歴もそのまま
        numbers = facts.get("sort") in _WINDOW_3D or facts.get("kind") in _WINDOW_NUMBERS and np.ndim(array) == 2
        if want in ("image", "color", "region") and not numbers and not facts.get("labels") and (colour or array.dtype.kind != "b" or want != "region"):
            value, facts = fullseye_view.window_image(name, want, _myself(), readable=store._inside_roots)
            if facts["grey_from_colour"] and said is not None:
                said.append(turned)
            return store.put(value, data_kind=want, provenance=[{"window": "%s %s" % (facts["window"], facts["name"])}])["handle"]
    except (ValueError, fullseye_view.ViewError) as exc:
        raise ArgError(str(exc)) from None
    if facts.get("sort"):                                        # 3-D: 点群、メッシュ(頂点と面)、高さ
        meta, note = _put_3d(array, facts["sort"], [{"window": "%s %s" % (facts["window"], facts["name"])}], store)
        if note and said is not None:
            said.append(note)
        return meta["handle"]
    if facts.get("kind") in ("text", "table", "number", "graph"):   # the numbers of a table or a graph are no picture
        return store.put(array, data_kind="signal" if array.ndim == 1 else "matrix", provenance=[{"window": "%s %s" % (facts["window"], facts["name"])}])["handle"]
    if array.ndim < 2:
        raise ArgError("the window %s shows a %s, which holds no picture" % (facts["window"], facts.get("kind")))
    sort = ("labels" if facts.get("labels") else "region" if array.dtype.kind == "b" else "image" if array.ndim == 2
            else {3: "color", 4: "rgba"}.get(array.shape[2], "any"))
    return store.put(array, data_kind=sort, provenance=[{"window": "%s %s" % (facts["window"], facts["name"])}])["handle"]


def _with_said(result: dict, said: list, envelope: bool = False) -> dict:
    """窓から入力を作った時の言い添え(灰色にした、色は別のハンドル)を答えに足す。*envelope*: 構造の側は封筒そのものなので本文だけ。"""
    if said:
        result["content"][0]["text"] += "\nNote: %s." % "; ".join(said)
        if isinstance(result.get("structuredContent"), dict) and not envelope:
            result["structuredContent"]["input_note"] = "; ".join(said)
    return result


def _input_sort(name, index: int = 0) -> str | None:
    """op の *index* 番目の入力の型(image / color / region の時だけ。ほかと、知らない op は None)。"""
    from fullseye.opsearch import _graph
    edge = next((e for e in _graph()["edges"] if e["op"] == name), None)
    sorts = (edge or {}).get("inputs") or []
    found = sorts[index] if index < len(sorts) else None
    return {"image2d": "image", "rgbimage": "color", "rgb": "color"}.get(found, found) if found in (
        "image", "image2d", "color", "rgb", "rgbimage", "region") else None


def _windows_as_handles(a: dict, store: HandleStore, name: str = "") -> tuple[dict, list]:
    """引数のうちハンドルを書く所にある ``window:名前`` を、全部ハンドルに直す。返り値は (引数, 言い添える文)。

    結果を見せる呼び出しで、元の絵が 1 つの窓だけから来て、行き先を書いていなければ、結果はその窓に出す。"""
    import fullseye_view
    a, said = dict(a), []
    stages = [s for s in a.get("stages") or () if isinstance(s, dict)] if isinstance(a.get("stages"), list) else []
    if name in _SHOWING_TOOLS | {"fullseye_show"}:
        values = [a.get("handle"), a.get("path"), *(a["bindings"].values() if isinstance(a.get("bindings"), dict) else ()),
                  *(v for s in stages if isinstance(s.get("inputs"), list) for v in s["inputs"])]
        sources = {s for s in map(fullseye_view.source_window, values) if s}
        shows = name == "fullseye_show" or a.get("show") or any(s.get("op") == "show_image" for s in stages) or a.get("op") == "show_image"
        if len(sources) == 1 and shows and not a.get("window") and not a.get("place") and not a.get("screen") and not a.get("dry_run"):
            try:
                a["window"] = fullseye_view.target("window:" + sources.pop(), _myself(), must=True)
            except ValueError as exc:
                raise ArgError(str(exc)) from None
    first = stages[0].get("op") if stages else a.get("op")
    want = _input_sort(first) if name in ("fullseye_apply", "fullseye_pipeline") else None
    for key in ("handle", "template_handle"):
        if key in a:
            a[key] = _window_handle(a[key], store, want if key == "handle" else "image", said,
                                    split=key == "handle" and name == "fullseye_apply" and a.get("channel_mode") == "split")
    if isinstance(a.get("bindings"), dict):
        a["bindings"] = {k: _window_handle(v, store, k if k in ("image", "color", "region") else want, said) for k, v in a["bindings"].items()}
    if stages:
        a["stages"] = [dict(s, inputs=[_window_handle(v, store, _input_sort(s.get("op"), i), said) for i, v in enumerate(s["inputs"])])
                       if isinstance(s, dict) and isinstance(s.get("inputs"), list) else s for s in a["stages"]]
    return a, list(dict.fromkeys(said))


def _step_summary(step: dict) -> list[str]:
    """Describe STEP counts and mass properties / STEP の部品数、ソリッド数、体積と重心を説明する。"""
    parts, solids = step["part_count"], step["solids"]
    part_text = f"{parts} {'part' if parts == 1 else 'parts'}"
    solid_text = "unknown solid count" if solids is None else f"{solids} {'solid' if solids == 1 else 'solids'}"
    lines = [f"STEP read by {step['backend']} ({part_text}, {solid_text})."]
    reason = step["mass_properties_reason"]
    if reason is not None:
        lines.append(f"Volume and centroid unavailable ({reason}).")
        return lines + [warning for warning in step["warnings"] if warning not in reason]
    centroid = ", ".join(f"{coordinate:.6g}" for coordinate in step["centroid_mm"])
    lines.append(f"Volume is {step['volume_mm3']:.6g} mm³. Centroid is ({centroid}) mm in the source coordinates.")
    return lines + step["warnings"]


def _load_3d(path: str, store: HandleStore, more: dict):
    """3-D のファイル(読める場所は絵と同じ)を窓に出す物と、続きの処理に使えるハンドルにする。3 つ目は言い添える文。"""
    import fullseye_view
    import fullseye_view3d
    real = path if path.lower().endswith(tables.STEP_FORMATS) else store._check_path(path, fullseye_view3d.FILES)
    if real.lower().endswith(tables.STEP_FORMATS):
        loaded, label = tables.read_geometry(store, path)
        step = loaded.get("step")
        if step is None:
            raise ArgError("The opened file is not a STEP file.")
        value = loaded["vertices"], loaded["faces"]
        options = {"unit": "mm", **more}
        item = fullseye_view.pack(value, **options)
        meta = store.put(value, sort="mesh", provenance=[{"load": label}], coordinates={"unit": "mm", "up": "unknown"})
        return item, meta, " ".join(_step_summary(step))
    if real.lower().endswith((".glb", ".gltf")):
        store.check_gltf_buffers(real)
    try:
        item = fullseye_view.pack(real, **more)
    except (TypeError, ValueError, OSError) as exc:
        raise ArgError(str(exc).replace(real, store.display_path(real))) from None
    what = item["meta"]["what"]
    return (item, *_put_3d(fullseye_view3d.unpack(item), {"height": "depth"}.get(what, what), [{"load": store.display_path(real)}], store))


def _show(a: dict, store: HandleStore, max_structured_bytes: int | None = None) -> dict:
    """fullseye_show: ハンドル、ファイル、または文字・表・数・グラフを窓に出す。中身の種類は fullseye_view_kinds の表にある物の全部。"""
    import fullseye_view
    import fullseye_view3d
    import fullseye_view_text
    from .handles import PREFIX
    if any(a.get(k) is not None for k in fullseye_view_text.KINDS):
        if a.get("handle") is not None or a.get("path") is not None:
            raise ArgError("fullseye_show shows one thing in one call: call it once for each, they get windows of their own")
        if a.get("insets") is not None:
            raise ArgError("insets lie over a picture: give them together with its handle or path")
        if str(a.get("kind") or "").strip().casefold() == "formula" and isinstance(a.get("text"), str):
            return _show_formula(a, store, max_structured_bytes)
        return _show_content(a, store, max_structured_bytes)
    handle, path, said = a.get("handle"), a.get("path"), []
    if path is None and handle is not None and not handle.startswith(PREFIX):
        handle, path = None, handle                             # 小さい模型は handle と path を取り違える
    elif handle is None and path is not None:
        path = _window_handle(path, store, "any", said)
        if path.startswith(PREFIX):
            handle, path = path, None
    if (handle is None) == (path is None):
        last = next(reversed(store._meta), None)
        raise ArgError("fullseye_show needs %s: handle (a result) or path (an image file), or text, table, number or graph%s" % (
            "one of the two" if handle is None else "only one of the two", ". The last result is %s" % last if last else ""))
    _check_view_words(a, computes=False)
    ending = os.path.splitext(path)[1].lower() if path is not None else ""
    if ending in fullseye_view_text.TABLE_FILES + fullseye_view_text.TEXT_FILES and a.get("kind") in (None, "table", "text"):
        return _show_content(dict(a, path=None, **{"table" if ending in fullseye_view_text.TABLE_FILES else "text": path}), store, max_structured_bytes)
    note, more = "; ".join(said), _kind_options(a, store)
    if path is not None:
        if path.lower().endswith(fullseye_view3d.FILES):
            value, meta, note = _load_3d(path, store, more)
            more = {}
        elif more or ending not in IMAGE_EXT and any(ending in fullseye_view_kinds.files_of(k) for k in fullseye_view.KINDS):
            return _show_kind_file(a, path, more, store, max_structured_bytes)
        else:
            return _show_file(a, path, store, max_structured_bytes)
    else:
        meta, value = store.get(handle)
        for key, setting in meta.get("coordinates", {}).items():
            if setting != "unknown":
                more.setdefault(key, setting)
        rank = 2 if more.get("kind") else fullseye_view.picture_rank(value, meta["sort"])
        if not rank or rank == 1 and meta["sort"] not in _PICTURE_SORTS:
            kind = fullseye_view_text.of_result(value, meta["sort"])   # 表、数、数の列、文字
            if kind is not None:
                return _show_content(dict(a, handle=None, title=a.get("title") or _provenance_label(meta), **{kind: meta["handle"]}), store, max_structured_bytes)
            raise ArgError("%s holds no picture (sort=%s%s): show the picture that it was computed from" % (
                meta["handle"], meta["sort"], ", shape=%s" % (meta["shape"],) if meta.get("shape") else ""))
    chosen = more.pop("labels", None)                           # 番号を言われたら、その領域だけの表
    try:
        answer = fullseye_view.show(
            value, title=a.get("title") or None, label=_provenance_label(meta), labels=meta["sort"] in _LABEL_SORTS if chosen is None else chosen, data_kind=meta["sort"],
            source=meta["handle"], file=_provenance_file(meta), server=_myself(),
            **{k: a.get(k) for k in ("window", "place", "screen", "zoom", "at", "area")}, **more)
    except (OSError, TypeError, ValueError) as exc:
        raise ArgError(str(exc)) from None
    return _show_result(answer, meta, note, store, max_structured_bytes)


def _kind_options(a: dict, store: HandleStore) -> dict:
    """``kind`` と ``options``: 窓の種類とその設定。ハンドルは値に、ファイル名は開いてよい場所か確かめてから渡す。"""
    more = {**(a.get("options") or {}), **{k: a[k] for k in ("kind", "view", "insets") if a.get(k) is not None}}
    for key, value in more.items():
        if key == "insets":
            more[key] = _insets(value, store)
        elif isinstance(value, str) and value.startswith(PREFIX):
            more[key] = store.get(value)[1]
        elif key in fullseye_view_kinds.FILE_OPTIONS and isinstance(value, str) and value.lower().startswith("window:"):
            continue                                             # 開いている窓の名前。ファイルではない
        elif key in fullseye_view_kinds.FILE_OPTIONS and isinstance(value, str):
            more[key] = store._check_path(value)
        elif key in fullseye_view_kinds.FILE_OPTIONS and isinstance(value, list):
            more[key] = [store.get(v)[1] if isinstance(v, str) and v.startswith(PREFIX) else store._check_path(v) if isinstance(v, str) else v
                         for v in value]
    return more


def _insets(value, store: HandleStore):
    """絵の上の小窓: 中のハンドルは値に、ファイル名は開いてよい場所か確かめてから渡す。"""
    from .handles import PREFIX

    def saved(name):
        """The document in a file. What it names is checked like the words of the caller / ファイルの中に書いた名前も、呼び出しの字と同じに確かめる。"""
        import fullseye_view_insets_files as inset_files
        try:
            document = inset_files.read_file(store._check_path(name, (".json",)))
        except HandleError:
            raise
        except (OSError, ValueError) as exc:
            raise ArgError(safe_exception_detail(exc, roots=store.roots, include_type=False)) from None
        return dict(document, insets=_insets(document["insets"], store)) if isinstance(document.get("insets"), list) else document
    if isinstance(value, str):
        return saved(value)
    if isinstance(value, dict) and "file" in value:
        if not isinstance(value["file"], str):
            raise ArgError('insets from a file: {"file": "part.insets.json", "anyway": true}')
        return dict(value, file=saved(value["file"]))

    def got(v):
        if not isinstance(v, str):
            return v
        v = _window_handle(v, store, "any", [])
        if not v.startswith(PREFIX):
            raise ArgError("a picture inside of insets is a handle (fullseye://img/...), not %s" % _json_value(v))
        return store.get(v)[1]

    def block(b):
        if not isinstance(b, dict):
            return b
        b = dict(b)
        if isinstance(b.get("zoom"), dict) and "of" in b["zoom"]:
            b["zoom"] = dict(b["zoom"], of=got(b["zoom"]["of"]))
        if "image" in b:
            b["image"] = got(b["image"])
        if isinstance(b.get("scene"), dict) and "chart" in b["scene"]:
            chart = b["scene"]["chart"]
            b["scene"] = dict(b["scene"], chart=[got(v) for v in chart] if isinstance(chart, list) else got(chart))
        if isinstance(b.get("scene"), dict) and "plot" in b["scene"]:                      # 測った値のグラフ: 値・表のファイル・部品の番号の絵
            plot = dict(b["scene"])
            if isinstance(plot["plot"], str):
                plot["plot"] = store.get(plot["plot"])[1] if plot["plot"].startswith(PREFIX) else store._check_path(plot["plot"], (".csv", ".tsv"))
            for name in ("image", "regions"):
                if isinstance(plot.get(name), str) and not (name == "image" and plot[name].lower().startswith("window:")):
                    plot[name] = store.get(plot[name])[1] if plot[name].startswith(PREFIX) else store._check_path(plot[name])
            b["scene"] = plot
        return b
    listed = [value] if isinstance(value, dict) else value
    if not isinstance(listed, list):
        raise ArgError("insets is a list such as [{\"target\": [x, y, width, height], \"title\": \"...\"}]")
    return [dict(i, blocks=[block(b) for b in ([i["blocks"]] if isinstance(i["blocks"], dict) else i["blocks"])])
            if isinstance(i, dict) and isinstance(i.get("blocks"), (list, dict)) else i for i in listed]


def _show_kind_file(a: dict, path: str, more: dict, store: HandleStore, max_structured_bytes: int | None) -> dict:
    """ファイルを、名前か設定で決まる種類の窓に出す(深度の絵、図、レンズ、動画など)。計算用のハンドルは作らない。"""
    import fullseye_view
    path = next((r["path"] for r in store.samples() if r["name"] == path), path)
    real = store._check_path(path, tuple(e for k in fullseye_view.KINDS for e in fullseye_view_kinds.files_of(k)) + IMAGE_EXT)
    if real.lower().endswith(tables.STEP_FORMATS):
        return _show({**a, "handle": None, "path": real}, store, max_structured_bytes)
    try:
        answer = fullseye_view.show(real, title=a.get("title") or None, server=_myself(),
                                    **{k: a.get(k) for k in ("window", "place", "screen", "zoom", "at", "area")}, **more)
    except (OSError, TypeError, ValueError) as exc:
        raise ArgError(str(exc).replace(real, store.display_path(real))) from None
    answer.update(_shown_facts(answer, store))
    return tool_result(str(answer), {**answer, "shown": _shown_part(answer)}, max_structured_bytes=max_structured_bytes)


def _show_formula(a: dict, store: HandleStore, max_structured_bytes: int | None) -> dict:
    """``text`` の LaTeX を数式の窓に出す(kind="formula" と言われた時だけ)。並びにして渡すので、.tex で終わる字でもファイルは読まない。"""
    import fullseye_view
    import fullseye_view_formula_model
    try:
        formulas, note = fullseye_view_formula_model.read_tex(a["text"])
        answer = fullseye_view.show(formulas, title=a.get("title") or None, server=_myself(),
                                    **{k: a.get(k) for k in ("window", "place", "screen", "zoom")}, **_kind_options(a, store))
    except (OSError, TypeError, ValueError) as exc:
        raise ArgError(str(exc)) from None
    if note:
        answer["note"] = note
    answer.update(_shown_facts(answer, store))
    return tool_result(str(answer) + (". " + note if note and note not in str(answer) else ""), {**answer, "shown": _shown_part(answer)}, max_structured_bytes=max_structured_bytes)


def _show_file(a: dict, path: str, store: HandleStore, max_structured_bytes: int | None) -> dict:
    """画像ファイルをそのまま(色、16 bit、透明も)窓に出し、計算に使う灰色のハンドルを添える。

    見せられる大きさは Python の ``fullseye.show`` と同じ。計算用の置き場の上限を超える絵はハンドルを作らず、そう書く。"""
    import fullseye_view
    path = next((r["path"] for r in store.samples() if r["name"] == path), path)
    real = store._check_path(path)
    meta, note, value = None, "", None
    try:
        meta = store.load(path)
    except HandleError as exc:
        note = ("There is no handle for computing: %s. The window shows the whole file; to compute, make the picture smaller first" % exc)
    try:
        value = fullseye_view.pack(real)
    except Exception as exc:  # noqa: BLE001 - 計算用の読み手だけが読める形式もある
        if meta is None:
            raise ArgError("読めない画像: %s(%s)" % (store.display_path(real), store.safe_exception_detail(exc))) from None
        value = store.get(meta["handle"])[1]
    if meta is not None and meta["sort"] == "image" and isinstance(value, dict) and value["arrays"][0].ndim == 3:
        note = "The window shows it in colour; " + _GREY_NOTE.replace("the file is in colour; this handle", "this handle")
    try:
        answer = fullseye_view.show(
            value, title=a.get("title") or None, label=os.path.basename(path), source=meta["handle"] if meta else None,
            file=store.display_path(real), server=_myself(), **{k: a.get(k) for k in ("window", "place", "screen", "zoom", "at", "area")})
    except (TypeError, ValueError) as exc:
        raise ArgError(str(exc)) from None
    return _show_result(answer, meta, note, store, max_structured_bytes)


def _show_result(answer, meta: dict | None, note: str, store: HandleStore, max_structured_bytes: int | None) -> dict:
    """fullseye_show の答え。``structuredContent.shown`` は、ほかの道具と同じ dict。"""
    if not answer.get("shown") and meta:
        answer["hint"] = 'fullseye_inspect(handle="%s", vision="thumb") gives a small PNG' % meta["handle"]
    answer.update(_shown_facts(answer, store))
    text = str(answer) + ("\n%s." % note if note else "")
    structured = {"shown": _shown_part(answer), **{k: answer[k] for k in ("windows", "client", "picture", "type", "file") if k in answer}}
    if note:
        structured["note"] = note
    if meta:
        text += "\nhandle=%s  sort=%s" % (meta["handle"], meta["sort"])
        structured.update(handle=meta["handle"], sort=meta["sort"], **{k: meta[k] for k in ("attributes",) if k in meta})
    return tool_result(text, structured, max_structured_bytes=max_structured_bytes)


def _run_tiled(a: dict, store: HandleStore) -> dict:
    """fullseye_run_tiled: a file in, a file out, never the whole picture in memory."""
    import fullseye
    source = store._check_path(a["path"], _TILED_EXT)
    out = _save_path(a["out"], store, _TILED_EXT)
    stages = [(s["op"], s.get("a", 0.5), s.get("b", 0.5)) for s in a["stages"]]
    try:
        _check_cancelled()
        fullseye.run_tiled(source, stages, out=out, channel_mode=a.get("channel_mode"),
                           memory_limit=a.get("memory_mib", 256) * 2 ** 20,
                           _before_publish=_check_cancelled)
    except ProtocolRequestError:
        raise
    except (ValueError, TypeError, KeyError, RuntimeError, OSError) as exc:
        return _tool_error("not done, nothing was written: %s" % store.safe_exception_detail(exc))
    store.saved.add(os.path.normcase(out))
    shown = store.display_path(out)
    return tool_result("wrote %s: %s" % (shown, " -> ".join(s[0] for s in stages)),
                       {"out": shown, "bytes": os.path.getsize(out), "stages": [list(s) for s in stages]})


#: Files that ``fullseye_run_tiled`` can read and write in parts.
_TILED_EXT = (".tif", ".tiff", ".npy")


def _show_content(a: dict, store: HandleStore, max_structured_bytes: int | None = None) -> dict:
    """fullseye_show の文字・表・数・グラフ: 値そのもの、ハンドル、開いてあるフォルダのファイルのどれでもよい。"""
    import fullseye_view
    import fullseye_view_text as content
    _check_view_words(a)
    try:
        kind, value, options = content.from_call(a, handle=lambda h: store.get(h)[1],
                                                path=lambda p: store._check_path(p, (*content.TABLE_FILES, *content.TEXT_FILES, ".json")))
        answer = fullseye_view.show(title=a.get("title") or None, append=bool(a.get("append")), server=_myself(), **{kind: value}, **options,
                                    **{k: a.get(k) for k in ("window", "place", "screen", "zoom", "at")})
    except (OSError, TypeError, ValueError) as exc:
        raise ArgError(str(exc)) from None
    answer.update(_shown_facts(answer, store))
    return tool_result(str(answer), {**answer, "shown": _shown_part(answer)}, max_structured_bytes=max_structured_bytes)


def _save_path(path: str | None, store: HandleStore, kinds: tuple | None = None) -> str:
    """fullseye_windows(action="save") の書き先: 人が開けたフォルダの中だけ。この会話が書いた物でないファイルは上書きしない。"""
    from .handles import IMAGE_EXT, SAMPLE_DIR, drive_hint
    if not path or not path.strip():
        raise ArgError('save needs a file name, for example path="result.png"')
    # Linux and macOS: backslashes are letters of a plain name there. Reading refuses such a name, so saving does, too.
    # Windows: locate() below decides, it also knows an open folder that is written \\?\C:\... or lies on a server.
    if os.name != "nt" and path[:1] == "\\" and files.is_network(path):
        raise ArgError("saving is possible only inside the folders in FULLSEYE_MCP_ROOT; a name such as result.png goes there")
    roots = [r for r in store.roots if os.path.normcase(r) != os.path.normcase(os.path.realpath(SAMPLE_DIR))]
    if not roots:
        raise ArgError("no folder is open for writing: the environment variable FULLSEYE_MCP_ROOT of this server names the folders. "
                       "The person can press Save in the window, or the shell can run: fullseye windows save main result.png")
    if os.name == "nt" and os.path.basename(path).endswith((".", " ")):
        raise ArgError("a file name for saving must end with its extension, without a trailing dot or space")
    try:
        name = path if os.path.isabs(path) else os.path.join(roots[0], path)
        real = os.path.realpath(files.locate(name, store.roots, store._spelled))
    except files.Refused as exc:
        if exc.reason not in ("invalid", "unreadable"):
            raise ArgError("saving is possible only inside the folders in FULLSEYE_MCP_ROOT; a name such as result.png goes there") from None
        raise ArgError("this is no file name for saving: %s%s" % (_json_value(path), drive_hint(path))) from None
    except (ValueError, OSError):
        raise ArgError("this is no file name for saving: %s" % _json_value(path)) from None
    if not any(os.path.normcase(real).startswith(os.path.normcase(r).rstrip("\\/") + os.sep) for r in roots):
        raise ArgError("saving is possible only inside the folders in FULLSEYE_MCP_ROOT; a name such as result.png goes there")
    if "%" in os.path.basename(real):                            # name_%04d.png would write files that nobody has checked
        raise ArgError("a file name without %% is needed here, not %s" % _json_value(os.path.basename(real)))
    # 表と文字、図とグラフ、レンズ、動画の窓、窓の一覧。合わない組み合わせは窓が断る
    endings = (*IMAGE_EXT, ".csv", ".tsv", ".md", ".txt", ".ini", ".svg", ".pdf", ".json", ".html", ".docx", ".pptx", ".zmx", ".gif", ".mp4", ".avi")
    if kinds is not None:
        if os.path.splitext(real)[1].lower() not in kinds:
            raise ArgError("the file name ends in %s, not %s" % (" ".join(kinds), _json_value(os.path.basename(real))))
    elif os.path.splitext(real)[1].lower() not in endings:
        raise ArgError("the file name ends in %s (a picture), .csv .tsv .md (a table), .md .txt (a text), .svg .pdf .json (a drawing), .html .docx .pptx (a picture with its small windows as a report), .zmx (a lens), .gif .mp4 .avi "
                       "(a film) or .ini (the list of the windows), not %s"
                       % (" ".join(IMAGE_EXT), _json_value(os.path.basename(real))))
    if os.path.lexists(real) and os.path.normcase(real) not in store.saved:
        stem, ext = os.path.splitext(real)
        free = next(n for n in range(2, 10 ** 6) if not os.path.lexists("%s-%d%s" % (stem, n, ext)))
        raise ArgError("%s exists already and is not overwritten: take another name, for example %s-%d%s"
                       % (store.display_path(real), os.path.basename(stem), free, ext))
    return real


def _without_roots(value, store):
    """*value* with ``<root>`` in place of the whole path of an open folder, in every text of it / 答えの中の絶対パスを根の印に。"""
    if isinstance(value, dict):
        return {_without_roots(k, store): _without_roots(v, store) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_without_roots(v, store) for v in value]
    if isinstance(value, str):
        for folder in sorted({str(r) for r in store.roots} | {os.path.realpath(r) for r in store.roots}, key=len, reverse=True):
            for form in {folder, folder.replace("\\", "/"), folder.replace("\\", "\\\\")}:
                value = re.sub(re.escape(form.rstrip("/\\")) + r"(?=[/\\]|$)", "<root>", value, flags=re.I if os.name == "nt" else 0)
    return value


def _windows(a: dict, store: HandleStore, max_structured_bytes: int | None = None) -> dict:
    """fullseye_windows: 窓の一覧、場所、整列、倍率、保存、名前、閉じる。"""
    import fullseye_view
    options = {k: a.get(k) for k in ("window", "place", "screen", "zoom", "at", "area", "view", "pivot", "name", "what", "on")}
    options.update({k: a[k] for k in ("pid", "confirm") if k in a})
    if a.get("action") == "force-close" and "path" in a:
        raise ArgError("force-close accepts only a PID and a confirmation token")
    real = _save_path(a.get("path"), store) if a.get("action") == "save" else None
    try:
        answer = fullseye_view.windows(a.get("action"), path=real, server=_myself(), **options)
    except ValueError as exc:
        raise ArgError(_without_roots(str(exc), store)) from None
    except fullseye_view.ViewError as exc:
        return _tool_error("the viewer cannot be reached: %s" % exc)
    for key in [k for k in answer if a.get("action") == "do" and k != "windows"]:
        answer[key] = _without_roots(answer[key], store)
    if real is not None:
        store.saved.add(os.path.normcase(real))
        answer["done"] = str(answer.get("done", "")).replace(real, store.display_path(real))
    answer.update(_shown_facts(answer, store))
    result = tool_result("windows", dict(answer), max_structured_bytes=max_structured_bytes)
    text = str(answer)
    for viewer in answer.get("unresponsive", ()):
        text += '\nPreview with fullseye_windows(action="force-close", pid=%d).' % viewer["pid"]
    preview = answer.get("force_close")
    if preview is not None and not preview["closed"]:
        text += '\nConfirm with fullseye_windows(action="force-close", pid=%d, confirm="%s").' % (preview["pid"], preview["confirm"])
    result["content"][0]["text"] = text + result["content"][0]["text"][len("windows"):]   # an ini text begins with [ like JSON
    return result


# --------------------------------------------------------------------------- #
# ディスパッチ                                                                  #
# --------------------------------------------------------------------------- #
def handle_initialize(params: dict) -> dict:
    """Negotiate an initialize-era revision / initialize 世代の版を交渉する。

    Revision 2025-11-25 adds optional icons, URL elicitation, sampling tools, and
    tasks; Fullseye advertises none of those optional capabilities.  Its advertised
    tool schemas are valid JSON Schema objects and use the required 2020-12 default,
    so no mandatory 2025-11-25 field is omitted.  Input-schema failures keep the
    established legacy response behavior here; the 2026 modern route maps them to
    tool execution errors without changing existing clients.

    2025-11-25 で増えた icons・URL elicitation・sampling tools・tasks は任意で、
    Fullseye はそれらを広告しない。広告する tool schema は有効な JSON Schema object で
    必須の既定 dialect 2020-12 を使うため、2025-11-25 の必須項目は欠けない。
    既存 client の互換のため legacy の入力違反応答は維持し、modern 経路だけ tool error にする。
    """
    _remember_client(params.get("clientInfo"))
    requested = params.get("protocolVersion")
    negotiated = requested if requested in LEGACY_VERSIONS else LEGACY_VERSIONS[-1]
    return {"protocolVersion": negotiated,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": _version()},
            "instructions": INSTRUCTIONS}


def _server_info() -> dict:
    """Return stateless server identity / 状態に依存しない server identity を返す。"""
    return {"name": SERVER_NAME, "version": _version()}


def _modern_version(params: dict) -> str | None:
    """Return a validated modern revision, or None for an unmarked legacy request.

    ``_meta`` が無い、または protocolVersion key が無い要求だけ legacy とみなす。
    key がある要求は型・必須能力・対応版を要求ごとに fail-closed で検査する。
    """
    if "_meta" not in params:
        return None
    meta = params["_meta"]
    if not isinstance(meta, dict):
        raise ProtocolRequestError(-32602, "params._meta must be an object")
    if PROTOCOL_VERSION_META not in meta:
        return None
    version = meta[PROTOCOL_VERSION_META]
    if not isinstance(version, str):
        raise ProtocolRequestError(-32602, "%s must be a string" % PROTOCOL_VERSION_META)
    capabilities = meta.get(CLIENT_CAPABILITIES_META)
    if not isinstance(capabilities, dict):
        detail = "is required" if CLIENT_CAPABILITIES_META not in meta else "must be an object"
        raise ProtocolRequestError(-32602, "%s %s" % (CLIENT_CAPABILITIES_META, detail))
    if CLIENT_INFO_META in meta and not isinstance(meta[CLIENT_INFO_META], dict):
        raise ProtocolRequestError(-32602, "%s must be an object" % CLIENT_INFO_META)
    _remember_client(meta.get(CLIENT_INFO_META))
    if LOG_LEVEL_META in meta and not isinstance(meta[LOG_LEVEL_META], str):
        raise ProtocolRequestError(-32602, "%s must be a string" % LOG_LEVEL_META)
    if version not in MODERN_VERSIONS:
        raise ProtocolRequestError(
            -32022, "Unsupported protocol version",
            data={"supported": list(MODERN_VERSIONS), "requested": version})
    return version


def handle_server_discover(params: dict) -> dict:
    """Build the cacheable 2026 discovery result / 2026 discovery 結果を作る。"""
    extra = set(params) - {"_meta"}
    if extra:
        raise ProtocolRequestError(-32602, "server/discover params only accepts _meta")
    return {
        "resultType": "complete",
        "supportedVersions": list(MODERN_VERSIONS),
        "capabilities": {"tools": {}},
        "_meta": {SERVER_INFO_META: _server_info()},
        "instructions": INSTRUCTIONS,
        "ttlMs": DISCOVERY_TTL_MS,
        "cacheScope": CACHE_SCOPE,
    }


def _modern_result(result: dict, *, cacheable_list: bool = False) -> dict:
    """Add fields required on modern results / modern 結果の必須 field を加える。"""
    modern = dict(result)
    modern["resultType"] = "complete"
    meta = dict(modern.get("_meta") or {})
    meta[SERVER_INFO_META] = _server_info()
    modern["_meta"] = meta
    if cacheable_list:
        modern["ttlMs"] = DISCOVERY_TTL_MS
        modern["cacheScope"] = CACHE_SCOPE
    return modern


def _version() -> str:
    try:
        import fullseye
        return str(getattr(fullseye, "__version__", "0"))
    except Exception:                                           # noqa: BLE001
        return "0"


MINIMAL_TOOLS = {"fullseye_find_ops", "fullseye_plan", "fullseye_describe", "fullseye_op_cards",
                 "fullseye_validate_pipeline", "fullseye_pipeline", "fullseye_load_image",
                 "fullseye_load_template", "fullseye_load_stack", "fullseye_list_samples", "fullseye_inspect",
                 "fullseye_show", "fullseye_windows"}
for _internal_tool in ("fullseye_patterns", "fullseye_plan_chain", "fullseye_required_inputs",
                       "fullseye_pipeline_shape", "fullseye_data_kind_guide", "fullseye_param_space",
                       "fullseye_choose_op"):
    TOOLS.pop(_internal_tool, None)

OP_EXECUTION_TOOLS = frozenset({"fullseye_apply", "fullseye_pipeline"})

def _profile_tool_names(profile: str) -> set[str]:
    if profile == "minimal":
        return set(MINIMAL_TOOLS)
    if profile == "full":
        return set(TOOLS)
    raise ArgError("unknown MCP tool profile: %r" % profile)

# minimal プロファイルの広告スキーマから隠す上級引数(受け付けは常に可。full では見せる)。
# 2026-11-02: device / parity_check を足した分で minimal が 1,500 トークンの予算を超えたため。
# 2026-11-04(統合 GPU): 第 5 便の dry_run / assume_cuda で再び 1,500 を超えた(1,588)ので同じ扱いにする。
# 2026-11-05(敵対的検証 D10): find_ops の lang を schema に足した分で 1,531 になったので lang も隠す。
#   plan の want の空・空白はハンドラが ArgError(-32602)で断る(minLength は空白だけを止められず、予算も食う)。
# 2026-11-13: op_cards の budget_tokens を schema に足した(ハンドラは読むのに渡せなかった)分も同じ扱い。
# 2026-12-25: 窓の 2 道具を足した。読み込みと pipeline では show だけを見せ、窓の名前と場所は fullseye_show に書かせる。
MINIMAL_HIDDEN_ARGS: dict[str, tuple[str, ...]] = {
    "fullseye_pipeline": ("device", "parity_check", "dry_run", "assume_cuda", "window", "place", "timing", "lut", "range"),
    "fullseye_load_image": ("window", "place", "lut", "range", "unit", "up", "target_unit", "target_up"),
    "fullseye_show": ("screen", "title", "at", "area", "append", "options", "view", "zoom"),
    "fullseye_windows": ("screen", "at", "area", "view", "pivot", "on"),
    "fullseye_find_ops": ("lang", "executable_only"),
    "fullseye_op_cards": ("budget_tokens", "lang")}


def _advertised_schema(name: str, profile: str) -> dict:
    schema = TOOLS[name]["inputSchema"]
    # Both profiles accept the pipeline object returned by suggest_pipeline.
    # どちらのプロファイルでも suggest_pipeline が返すパイプラインを受け付ける。
    if profile == "full":
        return schema_with_legacy_names(schema)
    if name == "fullseye_validate_pipeline":
        schema = schema_with_legacy_names(schema)
        schema["properties"]["start_sort"].pop("deprecated")
        return schema
    hidden = MINIMAL_HIDDEN_ARGS.get(name, ()) if profile == "minimal" else ()
    if not hidden:
        return schema
    import copy
    schema = copy.deepcopy(schema)
    for k in hidden:
        schema.get("properties", {}).pop(k, None)
    return schema


def handle_tools_list(params: dict) -> dict:
    profile = params.get("profile") or os.environ.get("FULLSEYE_MCP_PROFILE", "full")
    names = _profile_tool_names(profile)
    import copy
    import re
    rows = []
    for n in sorted(names):
        description = TOOLS[n]["description"]
        schema = _advertised_schema(n, profile)
        if profile == "minimal":
            # Keep the minimal advertisement callable under its fixed context
            # budget. Detailed property prose remains in the full profile.
            description = re.sub(r"fullseye_[a-z_]+", "the next tool", description)
            description = description.split("。", 1)[0][:120]
            schema = copy.deepcopy(schema)
            def trim(node):
                if isinstance(node, dict):
                    node.pop("description", None)
                    # Length limits are still checked on every call; the full profile lists them.
                    # 長さの上限は呼び出しごとに検査する。一覧では full だけに載せる。
                    for key in ("minLength", "maxLength", "minItems", "maxItems"):
                        if isinstance(node.get(key), int):
                            del node[key]
                    for child in node.values():
                        trim(child)
                elif isinstance(node, list):
                    for child in node:
                        trim(child)
            trim(schema)
        rows.append({"name": n, "description": description, "inputSchema": schema})
    return {"tools": rows, "profile": profile,
            "estimated_tokens": math.ceil(len(json.dumps(rows, ensure_ascii=False)) / 4)}


def _has_non_finite(value, depth: int = 0) -> bool:
    """JSON の木に非有限の数があるか(深さ 64 まで。それより深い木は from_jsonable が断る)。"""
    if isinstance(value, float):
        return not math.isfinite(value)
    if depth > 64:
        return False
    if isinstance(value, dict):
        return any(_has_non_finite(v, depth + 1) for v in value.values())
    if isinstance(value, (list, tuple)):
        return any(_has_non_finite(v, depth + 1) for v in value)
    return False


def _non_finite_count(value) -> int:
    """Count non-finite values in decoded arrays and nested containers / 復号後の木を数える。"""
    import numpy as np

    if isinstance(value, np.ndarray):
        if value.dtype.kind in "fc":
            return int(np.count_nonzero(~np.isfinite(value)))
        if value.dtype.kind == "O":
            return sum(_non_finite_count(item) for item in value.flat)
        return 0
    if isinstance(value, dict):
        return sum(_non_finite_count(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return sum(_non_finite_count(item) for item in value)
    if isinstance(value, (float, np.floating, complex, np.complexfloating)):
        return int(not bool(np.isfinite(value)))
    return 0


def _import_json(a: dict, store: HandleStore, notices, max_structured_bytes: int) -> dict:
    """JSON 封筒(引数)→ 配列 sort はハンドル、非配列は値。壊れた封筒は -32602。"""
    import numpy as np
    import fullseye

    has_json = a.get("json") is not None
    has_env = a.get("envelope") is not None
    if has_json == has_env:
        raise ArgError("json(文字列)か envelope(オブジェクト)のどちらか一方を渡すこと")
    # T4 の兄弟: schema の maxLength は import 時の既定。いまの mcp_response_budget で呼ぶたびに測る。
    if has_json and isinstance(a["json"], str) and len(a["json"]) > _response_budget():
        raise ArgError("json は %d 文字で、上限 mcp_response_budget=%d を超える" % (len(a["json"]), _response_budget()))
    # ★2026-11-05(敵対的検証 C10): 宣言された形を、確保する**前**にサーバの上限で検査する
    #   (116 バイトの RLE 封筒で 576 MB を確保してから HandleStore.put が断っていた)。
    limits = {"max_bytes": int(store.max_bytes), "max_pixels": int(get_system("mcp_stack_max_pixels"))}
    envelope = a.get("envelope")
    # ★2026-11-13(報告 10 / S6): NaN・Infinity(JSON の決まりに無い定数、または封筒の中の非有限の数)を受けていた。
    #   取り込みの前に断る(他の入口と同じく、非有限は受けない)。
    if has_json and isinstance(a["json"], str):
        # ★2026-11-15: json(文字列)の中の深い入れ子。1 通の枠の深さの上限(MAX_JSON_DEPTH)は文字列の中の括弧を
        #   数えないので、同じ上限をここでも読む前に当てる。当てる前は版で答えが割れ、どちらも -32603(内部エラー)
        #   だった: py3.11 は約 1,000 段から RecursionError、py3.14 は 10 万段で Stack overflow(実測)。
        if json_depth(a["json"].encode("utf-8", "surrogatepass")) > MAX_JSON_DEPTH:
            raise ArgError("json の入れ子が深すぎる(上限 %d 段)" % MAX_JSON_DEPTH)

        def _no_constants(token):
            raise ArgError("json に %s がある(JSON の決まりに無い非有限の定数は取り込まない)" % token)
        try:
            envelope = json.loads(a["json"], parse_constant=_no_constants)
        except json.JSONDecodeError:
            pass                                                 # 形の崩れは from_json が理由つきで断る
    if has_env and _has_non_finite(a["envelope"]):
        raise ArgError("envelope に非有限の数(NaN / Infinity)がある。取り込まない")
    if isinstance(envelope, dict) and "fullseye_sort" in envelope:
        note_legacy(notices, "fullseye_sort", "fullseye_data_kind")
    try:
        value, sort = (fullseye.from_json(a["json"], strict=True, **limits) if has_json
                       else fullseye.from_jsonable(a["envelope"], **limits))
    except ValueError as exc:                                    # 信頼境界: 封筒を再検証
        raise ArgError("JSON 封筒が読めない: %s" % exc) from None
    nonfinite_count = _non_finite_count(value)
    if nonfinite_count:
        raise ArgError("取り込む配列に非有限の値(NaN / Inf)が %d 個ある。取り込まない(有限の値にしてから渡す)"
                       % nonfinite_count)
    if isinstance(value, np.ndarray):
        meta = store.put(value, data_kind=sort, provenance=[{"import_json": sort}])
        text = "取り込んだ: %s  sort=%s  shape=%s%s" % (
            meta["handle"], sort, meta["shape"], "  (既出=同じ内容)" if meta.get("dedup") else "")
        body = {"handle": meta["handle"], "sort": sort,
                "shape": meta["shape"], "dedup": bool(meta.get("dedup"))}
    else:
        # Return non-array values inline / feature・contour・table の値は直接返す。
        env = fullseye.to_jsonable(value, sort)
        text = (fullseye.to_markdown(value, sort)
                + "\n\n(%s は配列でないのでハンドルにしない。値を structuredContent に返す)" % sort)
        body = {"sort": sort, "handle": None, "value": env}
    result = tool_result(text, body)
    if isinstance(envelope, dict) and "fullseye_data_kind" in envelope:
        result = publish_kind_keys("fullseye_import_json", result, max_structured_bytes)
    return result


def _export_json(a: dict, store: HandleStore, *, max_structured_bytes: int) -> dict:
    """ハンドルの中身 → JSON 封筒(structuredContent)+ Markdown(本文)。上限超過は isError。"""
    import json as _json
    import fullseye

    meta, arr = store.get(a["handle"])                           # 未知ハンドルは HandleError→ArgError
    sort = meta["sort"]
    if sort not in fullseye.JSON_DATA_KINDS:
        return _tool_error(
            "handle の sort=%r は JSON 橋が無い(JSON にできるのは %s)。"
            % (sort, ", ".join(fullseye.JSON_DATA_KINDS)))
    estimated = _estimated_json_bytes(arr, sort, readable=bool(a.get("readable", False)))
    if estimated is not None and estimated > max_structured_bytes:
        return _tool_error(
            "estimated JSON size %d bytes exceeds limit %d (sort=%s, shape=%s); "
            "response limit (上限) exceeded; keep the value as a handle or inspect a summary"
            % (estimated, max_structured_bytes, sort, meta["shape"]))
    try:
        env = fullseye.to_jsonable(arr, sort, readable=bool(a.get("readable", False)))
    except ValueError as exc:
        return _tool_error("JSON 化できない(%s): %s" % (sort, exc))
    n = len(_json.dumps(env, ensure_ascii=False).encode("utf-8"))
    if n > max_structured_bytes:
        return _tool_error(
            "この値の JSON は %d バイトで上限 %d を超える(sort=%s, shape=%s)。"
            "大きな画像はハンドルのまま扱うか小図で見ること —— JSON では持ち出さない。"
            % (n, max_structured_bytes, sort, meta["shape"]))
    text = (fullseye.to_markdown(arr, sort, title="%s  sort=%s" % (meta["handle"], sort))
            + "\n\n(structuredContent が JSON 封筒。fullseye.from_jsonable で bit そのまま戻せる)")
    return tool_result(text, env, max_structured_bytes=max_structured_bytes)


def _estimate_distortion(a: dict) -> dict:
    """直線群の点列(JSON)+ K → 歪み係数 dist。lines/K は信頼境界で再検証する。"""
    import numpy as np
    import fullseye

    try:                                                         # 信頼境界: 生配列を再検証
        K = np.asarray(a["K"], dtype=float)
        if K.shape != (3, 3) or not np.all(np.isfinite(K)):
            raise ValueError("K must be a finite 3x3 matrix")
        if K[0, 0] <= 0.0 or K[1, 1] <= 0.0:
            return _tool_error(
                "歪み係数を推定できない: K focal lengths fx and fy must be positive"
            )
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", RuntimeWarning)
                determinant_sign, log_abs_determinant = np.linalg.slogdet(K)
        except (np.linalg.LinAlgError, RuntimeWarning):
            return _tool_error("歪み係数を推定できない: K must be non-singular")
        if determinant_sign == 0.0 or not np.isfinite(log_abs_determinant):
            return _tool_error("歪み係数を推定できない: K must be non-singular")
        lines = []
        for i, ln in enumerate(a["lines"]):
            arr = np.asarray(ln, dtype=float)
            if arr.ndim != 2 or arr.shape[1] != 2:
                raise ValueError("lines[%d] must be an (N, 2) point array" % i)
            if not np.all(np.isfinite(arr)):
                raise ValueError("lines[%d] contains a non-finite value" % i)
            lines.append(arr)
    except (ValueError, TypeError) as exc:
        raise ArgError("cannot read lines / K: %s" % exc) from None

    radial = int(a.get("radial", 2))
    tangential = bool(a.get("tangential", True))
    try:
        with warnings.catch_warnings():
            # warning の既定表示はソースの絶対パスを含む / default warnings leak source paths.
            warnings.simplefilter("error", RuntimeWarning)
            dist = fullseye.estimate_distortion(
                lines, K, radial=radial, tangential=tangential
            )
    except RuntimeWarning:
        return _tool_error("歪み係数を推定できない: 数値計算で警告が発生した")
    except np.linalg.LinAlgError:
        return _tool_error("歪み係数を推定できない: 数値計算が収束しなかった")
    except ValueError as exc:                                    # 線 2 本未満・各線 3 点未満など
        return _tool_error("歪み係数を推定できない: %s" % exc)
    d = [float(x) for x in dist]
    text = ("推定した歪み係数 dist = [k1, k2, p1, p2, k3]\n"
            "  k1=%.6g  k2=%.6g  p1=%.6g  p2=%.6g  k3=%.6g\n"
            "(undistort_image / undistort_points にそのまま渡せる。主点=歪み中心は K 固定、"
            "線 %d 本から推定)" % (d[0], d[1], d[2], d[3], d[4], len(lines)))
    return tool_result(text, {"dist": d, "radial": radial, "tangential": tangential,
                              "n_lines": len(lines)})


_TASK_STORE_LOCK = __import__("threading").Lock()


def _task_store(store: HandleStore):
    """``store`` に付いた課題の保管庫(1 つの MCP セッション = 1 つの store = 1 つの保管庫)。"""
    tasks = getattr(store, "_fullseye_tasks", None)
    if tasks is None:
        with _TASK_STORE_LOCK:                                  # 遅延生成の取り合いで 2 つ作らない
            tasks = getattr(store, "_fullseye_tasks", None)
            if tasks is None:
                from .tasks import TaskStore
                try:
                    tasks = TaskStore()
                except ValueError as exc:                       # 実験モードの設定の不備は fail-closed
                    raise ArgError("課題の保管庫を作れない(設定の不備): %s" % exc) from None
                if tasks.audit_path and any(
                        os.path.realpath(tasks.audit_path) == r or
                        os.path.realpath(tasks.audit_path).startswith(r + os.sep) for r in store.roots):
                    raise ArgError("FULLSEYE_TASK_AUDIT_PATH が MCP の根の中にある(load_image で読めてしまう)")
                store._fullseye_tasks = tasks
    return tasks


_INPUT_INDEPENDENT: frozenset | None = None


def _input_independent_ops() -> frozenset:
    """出力が入力の中身に依存しない op の一覧(tools/gen_mcp_input_independent.py が機械的に作る)。"""
    global _INPUT_INDEPENDENT
    if _INPUT_INDEPENDENT is None:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "MCP_INPUT_INDEPENDENT.json")
        try:
            with open(path, encoding="utf-8") as fh:
                _INPUT_INDEPENDENT = frozenset(json.load(fh)["ops"])
        except (OSError, ValueError, KeyError) as exc:          # 一覧が無ければ採点しない(fail-closed)
            raise ArgError("入力に依存しない op の一覧が読めない: %s" % exc) from None
    return _INPUT_INDEPENDENT


def _bad_params(stages: list) -> list[dict]:
    """採点で許す params の値は 数・文字列・真偽・null と ``{"ref": …}`` だけ。配列・入れ子の辞書は断る。

    ★2026-11-10(独立レビュー第 2 巡 N3): ``decode_fringe`` の ``ref_phase`` に 64x96 の配列をそのまま
    書くと受け付けられ、出力 = 復号 − 書いた配列 になって、答えを注入して合格できた。
    """
    bad = []
    for i, stage in enumerate(stages, 1):
        for name, value in (stage.get("params") or {}).items():
            if value is None or isinstance(value, (bool, int, float, str)):
                continue
            if isinstance(value, dict) and set(value) == {"ref"}:
                continue
            bad.append({"stage": i, "op": stage.get("op"), "param": name, "type": type(value).__name__})
    return bad


def _same_output(a, b) -> bool:
    """2 つの出力がバイト単位で同じか(配列・辞書・点列・スカラー)。"""
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray) or isinstance(a, np.generic) or isinstance(b, np.generic):
        a, b = np.asarray(a), np.asarray(b)
        return a.shape == b.shape and a.dtype == b.dtype and np.array_equal(a, b)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same_output(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_same_output(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def _make_task(a: dict, store: HandleStore) -> dict:
    """真値付きの課題を作る。真値は保管庫に残し、返り値には入力のハンドルと課題文だけを載せる。"""
    from .tasks import FAMILIES, TaskError, public_task
    tasks = _task_store(store)
    checkpoint = tasks.checkpoint()
    try:
        rec = tasks.make(a["kind"], a["seed"], a.get("params"))
    except TaskError as exc:                                 # 知らない族・つまみ・範囲外は引数違反
        raise ArgError("%s: %s" % (exc.reason, exc)) from None
    fam = FAMILIES[rec.kind]
    try:
        meta = store.put(rec.input, data_kind=fam.input_sort, provenance=[{"task": rec.task_id}])
    except BaseException:
        tasks.restore(checkpoint)
        raise
    body = public_task(rec, tasks.ttl_s, tasks.max_attempts)
    body["input"]["handle"] = meta["handle"]
    body["attempts_used"] = rec.attempts
    body["mode"] = tasks.mode
    body["feedback_cap"] = tasks.feedback_cap
    body["scoring_version"] = tasks.scoring_version
    body["next_call"] = {"tool": "fullseye_score_pipeline",
                         "arguments": {"task_id": rec.task_id, "stages": [{"op": "<op>"}]}}
    metrics = ", ".join("%s<=%g %s" % (m["name"], m["tolerance"], m["unit"]) for m in body["metrics"])
    text = ("課題 %s(%s, seed=%d): %s\n入力: %s %s handle=%s(段の inputs は have:%s か stage:N だけ)\n"
            "出力: %s(%s)\n許容: %s\n次: fullseye_score_pipeline(task_id=%s, stages=[...])"
            % (rec.kind, fam.field, rec.seed, fam.statement, fam.input_sort, list(fam.shape),
               meta["handle"], fam.input_sort, fam.output_form, "/".join(fam.output_sorts), metrics, rec.task_id))
    _log("task", rec.task_id, rec.kind, "seed=%d" % rec.seed, "mode=%s" % tasks.mode)
    return tool_result(text, body)


def _foreign_refs(stages: list, input_sort: str) -> list[dict]:
    """課題の入力(``have:<input_sort>``)と前段(``stage:N``)以外を読む参照を全部挙げる。

    ★2026-11-10(独立レビュー F1): 以前は段の ``inputs`` に任意の ``fullseye://`` ハンドルを
    書けた。``fullseye_import_json`` で取り込んだ答えや他の課題の入力を ``identity`` /
    ``count_obj`` に通すだけで、画像処理をせずに合格できた(2 回の問い合わせで偽造)。
    """
    import re
    have = "have:%s" % input_sort
    bad = []
    for i, stage in enumerate(stages, 1):
        refs = [("inputs", r) for r in stage.get("inputs", []) or []]
        refs += [("params.%s" % k, v["ref"]) for k, v in (stage.get("params") or {}).items()
                 if isinstance(v, dict) and "ref" in v]
        for where, ref in refs:
            if not (isinstance(ref, str) and (ref == have or re.fullmatch(r"stage:[1-9][0-9]*", ref))):
                bad.append({"stage": i, "op": stage.get("op"), "where": where, "ref": ref})
    return bad


def _depends_on_input(checked: dict, stages: list, input_sort: str) -> tuple[bool, list[int]]:
    """最終段が課題の入力に(依存の経路をたどって)依存しているか。入力の無い段(生成源)も返す。"""
    have = "have:%s" % input_sort
    rows = {s["stage"]: s for s in checked["stages"]}
    sources = [n for n, s in rows.items() if not s.get("inputs")]
    memo: dict[int, bool] = {}

    def dep(n: int) -> bool:
        if n in memo:
            return memo[n]
        memo[n] = False                                         # 循環は validate が先に断る。保険
        refs = list(rows[n].get("inputs") or [])
        refs += [v["ref"] for v in (stages[n - 1].get("params") or {}).values()
                 if isinstance(v, dict) and "ref" in v]
        ok = False
        for ref in refs:
            if ref == have:
                ok = True
            elif isinstance(ref, str) and ref.startswith("stage:") and int(ref[6:]) in rows:
                ok = ok or dep(int(ref[6:]))
        memo[n] = ok
        return ok
    return dep(len(stages)), sources


def _score_pipeline(a: dict, cat: Catalog, store: HandleStore) -> dict:
    """採点専用のハンドルを呼び手のストアに残さず課題を採点する / Score without retaining scratch handles."""
    checkpoint = store.begin_transaction()
    try:
        return _score_pipeline_impl(a, cat, store)
    finally:
        store.restore(checkpoint)


def _score_pipeline_impl(a: dict, cat: Catalog, store: HandleStore) -> dict:
    """組んだ処理を課題の入力で走らせ、最終段の出力を真値で採点する(fail-closed)。

    合格は「段が課題の入力と前段だけを読み、型の門を通り、例外なく走り、出力が有限・非空・非定数で、
    全指標が許容内」のときだけ。それ以外は ``passed: false`` と ``reason``(機械が読む符号)を返す。
    採点が成り立った不合格(``out_of_tolerance``)は ``isError: false``、採点が成り立たなかった不合格は
    ``isError: true``。返り値に載せるのは段ごとの op・状態・型だけで、段の出力の値や統計は載せない
    (正しい処理の出力は真値そのものに近いので、載せると採点の返り値から真値が読める)。
    指標の詳しい値は ``feedback`` の段階に関わらず監査ログ(stderr)に残す。
    """
    from .tasks import (FAMILIES, TaskError, effective_feedback, render_feedback, score_output)
    tasks = _task_store(store)
    task_id = a["task_id"]
    try:
        level, capped = effective_feedback(a.get("feedback"), tasks.feedback_cap)
    except TaskError as exc:
        raise ArgError("%s: %s" % (exc.reason, exc)) from None

    def refuse(reason: str, message: str, **extra) -> dict:
        body = {"task_id": task_id, "passed": False, "reason": reason, "message": message,
                "feedback_level": level, **extra}
        _log("score", task_id, "refused", reason)
        try:
            tasks.audit({"task_id": task_id, "passed": False, "reason": reason, "attempt": extra.get("attempts_used"),
                         "mode": tasks.mode, "stages": a.get("stages"), "time": time.time()})
        except TaskError as exc:
            if exc.reason != "audit_store_unavailable":
                raise
            body["reason"] = exc.reason
            body["message"] = str(exc)
            return _tool_error("採点を開始できない(%s): %s" % (exc.reason, exc), body)
        return _tool_error("不合格(%s): %s" % (reason, message), body)

    try:
        # 走らせる前の検査(入力の縛り・引数・入力を読まない op・型の門)は回数を取らずに行い、通ったら claim する
        rec = tasks.peek(task_id)
    except TaskError as exc:
        return refuse(exc.reason, str(exc))
    fam = FAMILIES[rec.kind]
    base = {"kind": rec.kind, "attempts_used": rec.attempts, "max_attempts": tasks.max_attempts,
            "mode": tasks.mode, "scoring_version": tasks.scoring_version}
    if capped:
        base["feedback_capped"] = True
    stages = a["stages"]
    base["attempt_counted"] = False                   # 型の門までの拒否は回数に数えない(報告 11)
    # 0. 課題の入力に縛る(F1): 段が読めるのは have:<入力の型> と stage:N だけ
    foreign = _foreign_refs(stages, fam.input_sort)
    if foreign:
        return refuse("foreign_input", "段が課題の入力と前段以外を読もうとした(読めるのは have:%s と stage:N だけ)"
                      % fam.input_sort, refs=foreign, **base)
    literal = _bad_params(stages)
    if literal:
        return refuse("param_not_allowed", "params に書けるのは 数・文字列・真偽・{\"ref\": …} だけ"
                      "(配列や入れ子の辞書でデータを持ち込めない)", params=literal, **base)
    # 0b. 入力の中身に依存しない op(生成の op など)を断る(N1、機械的に作った一覧)
    independent = [{"stage": i, "op": st.get("op")} for i, st in enumerate(stages, 1)
                   if st.get("op") in _input_independent_ops()]
    if independent:
        return refuse("input_independent", "入力の中身を読まない op がある(生成の op など): %s"
                      % ", ".join("段 %d %s" % (r["stage"], r["op"]) for r in independent),
                      ops=independent, **base)
    input_meta = {"sort": fam.input_sort, "handle": None,
                  "shape": list(np.shape(rec.input)), "dtype": str(rec.input.dtype)}
    # 1. 型の門(1 段も走らせない)。fullseye_pipeline と同じ検査器・同じ束縛名を使う。
    checked = validate_pipeline(stages, fam.input_sort, cat,
                                bindings={"have:%s" % fam.input_sort: None},
                                binding_values={"have:%s" % fam.input_sort: (input_meta, rec.input)},
                                store=store)
    if not checked["valid"]:
        return refuse("type_gate", "型の門で不合格(1 段も走らせていない。採点の回数に数えない)",
                      errors=checked["errors"], **base)
    try:
        tasks.ensure_audit_available()
    except TaskError as exc:
        return refuse(exc.reason, str(exc), **base)
    handle = store.put(rec.input, data_kind=fam.input_sort, provenance=[{"task": rec.task_id}])["handle"]
    try:
        rec = tasks.claim(task_id)                    # ここから 1 回に数える(従来どおり、出力の型の検査も含む)
    except TaskError as exc:
        return refuse(exc.reason, str(exc))
    base["attempts_used"] = rec.attempts
    base["attempt_counted"] = True
    if checked.get("out_sort") not in fam.output_sorts:
        return refuse("output_sort_mismatch", "最終段の型 %s は採点できない(要るのは %s)"
                      % (checked.get("out_sort"), "/".join(fam.output_sorts)), **base)
    depends, sources = _depends_on_input(checked, stages, fam.input_sort)
    if sources:
        return refuse("foreign_input", "入力を読まない段(生成源)がある: 段 %s" % sources, **base)
    if not depends:
        return refuse("foreign_input", "最終段が課題の入力に依存していない", **base)
    # 2. 実行(fullseye_pipeline と同じ実行器。返り値は内部でだけ使うので上限で落とさない)
    try:
        res = _pipeline_dag({"handle": handle, "stages": stages, "vision": "none"}, cat, store,
                            max_structured_bytes=1 << 30)
    except ArgError as exc:
        return refuse("pipeline_refused", str(exc)[:400], **base)
    except Exception as exc:                                    # noqa: BLE001 - 例外は不合格の理由
        return refuse("exception", "%s: %s" % (type(exc).__name__, str(exc)[:300]), **base)
    sc = res.get("structuredContent") or {}
    summary = [{k: r[k] for k in ("stage", "op", "status", "out_sort", "reason") if r.get(k) is not None}
               for r in sc.get("stages", [])]
    if res.get("isError"):
        bad = next((r for r in sc.get("stages", []) if r.get("status") == "failed"), {})
        err = bad.get("error") or {}
        reason = "invalid_output" if bad.get("reason") == "invalid_output" else "execution_failed"
        return refuse(reason, "段 %s %s が失敗(%s%s)" % (
            bad.get("stage"), bad.get("op"), bad.get("reason"),
            (": %s: %s" % (err.get("type"), str(err.get("message"))[:200])) if err else ""),
            stages=summary, **base)
    rows = sc.get("outputs") or []
    if not rows:
        return refuse("empty_output", "最終段の出力が無い", stages=summary, **base)
    try:
        value = store.get(rows[-1]["handle"])[1]
    except HandleError as exc:
        return refuse("empty_output", str(exc), stages=summary, **base)
    # 3. 真値と比べる
    try:
        metrics = score_output(rec, value)
    except TaskError as exc:
        return refuse(exc.reason, str(exc), stages=summary, **base)
    except Exception as exc:                                    # noqa: BLE001 - 採点できない形は不合格
        return refuse("unscorable_output", "%s: %s" % (type(exc).__name__, str(exc)[:200]),
                      stages=summary, **base)
    # 3b. (採点できる形の出力だけ)隠れた双子の課題で同じ処理を走らせる(N1・R2、実行時の検査)
    #   - 出力がバイト単位で同じ → 入力を読んでいない(input_independent)
    #   - 本体が合格したなら、双子でもその真値に合格しなければならない(hidden_check_failed)。
    #     固定の答えは真値の違う 2 つの課題の両方には合格できない。双子の誤差は返さない。
    try:
        alt_rec = tasks.alternate(rec)
        alt = alt_rec.input
        alt_handle = store.put(alt, data_kind=fam.input_sort, provenance=[{"task_alt": rec.task_id}])["handle"]
        alt_res = _pipeline_dag({"handle": alt_handle, "stages": stages, "vision": "none"}, cat, store,
                                max_structured_bytes=1 << 30)
        alt_rows = (alt_res.get("structuredContent") or {}).get("outputs") or []
        alt_value = store.get(alt_rows[-1]["handle"])[1] if (alt_rows and not alt_res.get("isError")) else None
    except Exception as exc:                                    # noqa: BLE001 - 検査できなければ採点しない
        return refuse("input_check_failed", "入力を変えた写しで走らせられなかった(%s)" % type(exc).__name__,
                      stages=summary, **base)
    if alt_value is None:
        return refuse("input_check_failed", "入力を変えた写しでは処理が走り切らなかった", stages=summary, **base)
    if _same_output(value, alt_value):
        return refuse("input_independent", "入力を変えても最終段の出力が同じ(入力の中身を読んでいない)",
                      stages=summary, **base)
    hidden_passed = None
    twin_metrics = None
    if all(m["passed"] for m in metrics):
        try:
            twin_metrics = score_output(alt_rec, alt_value)
            hidden_passed = all(m["passed"] for m in twin_metrics)
        except Exception:                                       # noqa: BLE001 - 双子で採点できない形も不合格
            hidden_passed = False
        try:
            tasks.audit({"task_id": task_id, "hidden_seed_check": "passed" if hidden_passed else "failed",
                         "attempt": rec.attempts, "time": time.time()})
        except TaskError as exc:
            return refuse(exc.reason, str(exc), stages=summary, **base)
        if not hidden_passed and level == "detailed":
            return refuse("hidden_check_failed", "隠れた双子の課題(真値の違う同じ族)では合格しなかった"
                          "(固定の答え・課題の 1 枚にだけ合う処理は合格にしない)", stages=summary, **base)
    passed = all(m["passed"] for m in metrics) and hidden_passed is not False
    # ★2026-11-10(独立レビュー第 4 巡): pass_fail / coarse では、双子で落ちたことを返り値で区別しない
    #   (reason は out_of_tolerance、形も許容外の不合格と同じ)。区別すると「本体には合っていた」ことが分かり、
    #   本体と双子の探索を 2 回に分けられた(計数の 13/20 が 20 回以内に合格)。区別は監査記録にだけ残す。
    #   coarse で見せる段階は、落ちた側(双子)の指標から作る。
    shown_source = metrics if hidden_passed is not False else (twin_metrics or [
        dict(m, passed=False, ratio=None) for m in metrics])
    # 監査: 詳しい値は FULLSEYE_TASK_AUDIT_PATH の記録にだけ書く。stderr には合否と回数だけ
    # ★2026-11-10(独立レビュー第 2 巡 N2): 以前は stderr の score-audit 行に誤差を書いていた。MCP の
    #   クライアントは stdio サーバの stderr をファイルに残すので、ファイルを読める agent が pass_fail の
    #   上限を迂回して誤差を読めた。
    try:
        tasks.audit({"task_id": task_id, "kind": rec.kind, "seed": rec.seed, "mode": tasks.mode,
                     "attempt": rec.attempts, "passed": passed, "feedback_level": level,
                     "metrics": [{k: m[k] for k in ("name", "error", "tolerance", "passed")} for m in metrics],
                     "stages": stages, "time": time.time()})
    except TaskError as exc:
        return refuse(exc.reason, str(exc), stages=summary, **base)
    _log("score", task_id, "attempt=%d" % rec.attempts, "passed" if passed else "failed")
    shown, explanation = render_feedback(shown_source, level)
    body = {"task_id": task_id, "passed": passed, "feedback_level": level, "metrics": shown,
            "explanation": explanation, "stages": summary, **base}
    if not passed:
        body["reason"] = "out_of_tolerance"
    text = ("合格" if passed else "不合格(許容外)") + "(%s、試行 %d/%d、feedback=%s)" % (
        rec.kind, rec.attempts, tasks.max_attempts, level)
    if explanation:
        text += "\n" + "\n".join(explanation)
    return tool_result(text, body)


def _write_viewer(a: dict, store: HandleStore) -> dict:
    """spec(JSON)→ 自己完結 HTML。書く先はサンドボックスの作業ディレクトリだけ(名前は検査する)。"""
    import re
    import pocviewer

    spec = a["spec"]
    if not isinstance(spec, dict):
        raise ArgError("spec はオブジェクトでなければならない(%s)" % type(spec).__name__)
    langs = a.get("lang", ["ja"])
    if not all(isinstance(x, str) for x in langs):
        raise ArgError("lang は文字列の配列でなければならない")
    name = a.get("name") or str(spec.get("id", "viewer"))
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
        raise ArgError("name は英数字と _ - だけ(64 文字まで): %r" % name)
    # ★2026-11-22(独立レビュー): Windows の予約デバイス名を HTML の名前として通した。
    if re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])", name):
        raise ArgError("name に Windows の予約デバイス名は使えない: %r" % name)
    try:                                                   # 信頼境界: spec は untrusted、形違いは -32602
        text = pocviewer._build_html(spec, langs)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise ArgError("spec が不正: %s" % exc) from None
    # ★2026-11-15(外部レビュー、Codex): 名前を変えれば何枚でも書け、サーバが終わるまで残った(200 枚で 11.8 MB)。
    #   置き場が新しい物から max_viewer_files 枚・max_viewer_bytes バイトまでを持ち、超えたら古い物から消す。
    path = store.write_viewer(name, text)
    size = len(text.encode("utf-8"))
    tabs = [t["id"] for t in spec["tabs"]]
    body = ("ビューアを書いた: %s(%.2f MB、タブ %d 本: %s、言語 %s)。ブラウザで開くだけで動く"
            "(外部の読み込み無し)。URL の ?lang=xx で開く言語、?tab=<id> で開くタブを選べる。"
            "置き場のビューアは新しい %d 枚・%d MiB まで(超えると古い物から消す)。"
            % (os.path.basename(path), size / 1e6, len(tabs), ", ".join(tabs), "/".join(langs),
               store.max_viewer_files, store.max_viewer_bytes >> 20))
    return tool_result(body, {"path": path, "bytes": size, "tabs": tabs, "lang": list(langs)},
                       links=[_file_link(path, os.path.basename(path), "text/html", "自己完結の HTML ビューア")])


def _refuse_swapped(a: dict) -> None:
    """op と handle を取り違えた呼び出しに、直した書き方を言う(ハンドルでも window:名前 でも)。"""
    import fullseye_view
    from .handles import PREFIX
    op, handle = a.get("op"), a.get("handle")
    if isinstance(op, str) and isinstance(handle, str) and (op.startswith(PREFIX) or fullseye_view.source_window(op) is not None) and not (
            handle.startswith(PREFIX) or fullseye_view.source_window(handle) is not None):
        raise ArgError("op and handle look swapped: fullseye_apply(op=%s, handle=%s)" % (_json_value(handle), _json_value(op)))


def call_tool(name: str, args: Any, cat: Catalog, store: HandleStore | None = None, *,
              max_structured_bytes: int | None = None, data_kind_keys: bool = False) -> dict:
    """tool 本体。引数違反は ArgError(= -32602)、実行の失敗は isError の結果。"""
    if name not in TOOLS:
        raise ArgError("知らない tool: %r(あるのは %s)" % (name, sorted(TOOLS)))
    profile = os.environ.get("FULLSEYE_MCP_PROFILE", "full")
    if name not in _profile_tool_names(profile):
        raise ArgError("tool %r is not available in MCP profile %r; set FULLSEYE_MCP_PROFILE=full to use it"
                       % (name, profile))
    notices: list[dict] = []
    schema = TOOLS[name]["inputSchema"]
    budget = _response_budget(max_structured_bytes)
    store = store if store is not None else HandleStore()

    def check(name, endings):
        return store._check_path(name, endings)
    # Every tool runs in here, so a name that a window finds in a value or in a file is checked too, whoever calls the window
    # 道具は全部この中で走る。値やファイルの中に窓が見つけた名前も、どこから呼んでも同じ検査を通る
    try:
        try:
            normalized, preferred = normalize_arguments(schema, args, notices)
        except _AliasConflict as exc:
            raise ArgError(str(exc), data={"field": exc.new, "legacy_field": exc.old}) from None
        with fullseye_view_kinds._checked_files(check):
            a = _validate(schema, _plain_view_args(name, normalized) if normalized is not None else {})
            result = _call_tool(name, a, cat, store, profile=profile, max_structured_bytes=budget, notices=notices)
    except ArgError as exc:
        exc.deprecations = notices
        raise
    if preferred or data_kind_keys:
        result = publish_kind_keys(name, result, budget)
    return attach_notices(result, notices)


def _call_tool(name: str, a: dict, cat: Catalog, store: HandleStore, *, profile: str,
               max_structured_bytes: int, notices: list[dict]) -> dict:
    """The tool itself, behind the check of :func:`call_tool` / 検査の内側の本体。"""
    if name == "fullseye_apply":
        _refuse_swapped(a)
    a, said = _windows_as_handles(a, store, name)
    if name in ("fullseye_plan", "fullseye_describe", "fullseye_choose"):
        from fullseye.opsearch import plan, describe, choose
        if name == "fullseye_plan":
            # ★2026-11-05(敵対的検証 第 2 巡 D10): schema を通る want="" / goal="   " が search_ops の
            #   ValueError のまま抜けて -32603(内部エラー)になっていた。空白だけの語は引数違反(-32602)。
            for key in ("want", "goal"):
                if isinstance(a.get(key), str) and not a[key].strip():
                    raise ArgError("%s が空(空白だけ)の文字列" % key)
            try:
                a["want"] = _check_vocab(a["want"], "sort")
                a["have"] = ([_check_vocab(value, "sort") for value in a["have"]]
                              if isinstance(a["have"], list) else _check_vocab(a["have"], "sort"))
            except ArgError as exc:
                error = {"ok": False, "reason": "invalid sort", "hint": str(exc),
                         "next_tool": "fullseye_find_ops"}
                return _tool_error(str(exc), error, max_structured_bytes=max_structured_bytes)
            r = plan(a["have"], a["want"], a.get("direction", "forward"), a.get("pattern"),
                     goal=a.get("goal"), _surface="mcp")
        elif name == "fullseye_describe":
            try:
                if a["kind"] == "data_kind":
                    a["name"] = _check_vocab(a["name"], "data_kind")
            except ArgError as exc:
                error = {"ok": False, "reason": "invalid sort", "hint": str(exc),
                         "next_tool": "fullseye_find_ops"}
                return _tool_error(str(exc), error, max_structured_bytes=max_structured_bytes)
            r = describe(a["kind"], a["name"], _surface="mcp")
        else:
            r = choose(a["candidates"], a.get("constraints"), _surface="mcp")
        available = _profile_tool_names(profile)
        if r.get("next_tool") not in (None, *available):
            fallback = "fullseye_op_cards" if "fullseye_op_cards" in available else "fullseye_find_ops"
            r["next_tool"] = fallback
            r["hint"] = (r.get("hint", "") + "; " if r.get("hint") else "") + \
                        "use %s in this profile" % fallback
        if name == "fullseye_plan" and r.get("ok"):
            lines = []
            for number, proposal in enumerate(r.get("plans", ()), 1):
                stages = " -> ".join(proposal.get("ops", ()))
                types = "%s -> %s" % (",".join(r.get("have", ())), r.get("want"))
                evidence = ", ".join("%s→%s +%g" %
                                     (ev["term"], ev["op"], ev["points"])
                                     for ev in proposal.get("evidence", ()))
                lines.append("%d | %s | %s%s" %
                             (number, stages, types, " | evidence: " + evidence if evidence else ""))
            text = "\n".join(lines)
        else:
            text = json.dumps(r, ensure_ascii=False, indent=2)
        return tool_result(text, r, max_structured_bytes=max_structured_bytes) if r["ok"] else _tool_error(text, r)
    if name in ("fullseye_search_ops", "fullseye_find_ops"):
        # ★2026-10-11: find_ops は「既知の種別以外は拒否する」と書きながら typo を受け、
        # 0 件を返していた。search_ops と同じ門を通す。
        from fullseye.opsearch import known_data_kinds, normalize_data_kind
        for k in ("in_kind", "out_kind"):
            a[k] = _check_vocab(a.get(k), k)
        a["dim"] = _check_vocab(a.get("dim"), "dim")
        for k in ("in_kind", "out_kind"):
            if a.get(k):
                a[k] = normalize_data_kind(a[k])
            if a.get(k) and a[k] not in known_data_kinds():
                raise ArgError("%s=%r は知らないデータ種(あるのは %s)" % (k, a[k], sorted(known_data_kinds())))
    if name == "fullseye_search_ops":
        limit = a.get("limit", 20)
        r = cat.search(a.get("query", ""), in_kind=a.get("in_kind"), out_kind=a.get("out_kind"),
                       source=a.get("source"), limit=max(limit, len(cat.entries) * 2))
        if a.get("dim"):
            filtered = [row for row in r.get("ops", [])
                        if str(row.get("dim", row.get("d", ""))).lower() == a["dim"]]
            r["total"] = len(filtered)
            r["returned"] = min(limit, len(filtered))
            r["truncated"] = len(filtered) > r["returned"]
            r["ops"] = filtered[:limit]
            from collections import Counter
            r["by_sources"] = dict(Counter("+".join(sorted(row.get("sources", [])))
                                              for row in filtered))
        else:
            if not (a.get("in_kind") or a.get("out_kind") or a.get("source")):
                _everyday_first(r)
            r["ops"] = r.get("ops", [])[:limit]
            r["returned"] = len(r["ops"])
            r["truncated"] = r["total"] > r["returned"]
        return tool_result(_search_text(r), r, max_structured_bytes=max_structured_bytes)
    if name == "fullseye_find_ops":
        from fullseye.opsearch import (_format, _mcp_runnable_variants, _search_row_runnable, _sound_examples, mcp_search_pool,
                                      prefer_mcp_executable, search_ops, tuning_cards)
        # 走る op の集合は try の外で読む(グラフの読み込みの ValueError を引数違反 -32602 にしない)。
        # The five names are answered by tools of this server, see next_call.
        runnable = _mcp_runnable_variants() | {"show_image", "show", "windows", "read_image", "write_image"}

        def row_runnable(row):
            return _search_row_runnable(row, runnable)
        try:
            total_limit = int(a.get("limit", get_system("find_ops_k")))
            # limit = the total number of proposals (ops + recipes) for every value,
            # not only the default.  Recipes take at most find_ops_recipe_max slots
            # and always leave one for an operator; the rest are operator rows.  The
            # split depends on limit alone, so a larger limit never returns fewer
            # ops (red-team 2026-11-05: limit 5/6/7/8 gave 5/6/5/8 ops, because only
            # a limit equal to the default reserved the recipe slots).
            recipe_limit = max(0, min(get_system("find_ops_recipe_max"), total_limit - 1))
            # R087 FIND-OPS-SLOTS: the recipe slots are kept only for recipes that were found. Before, a
            # question with no recipe still lost them, so limit=5 returned 3 operators and nothing else.
            # The number found depends on the query alone, so a larger limit still never returns fewer ops.
            from fullseye.recipesearch import find_recipes
            recipes = find_recipes(a["query"], limit=recipe_limit, lang=a.get("lang"),
                                   in_kind=a.get("in_kind"), out_kind=a.get("out_kind"), runner="mcp")
            op_limit = total_limit - len(recipes)
            executable_only = bool(a.get("executable_only", False))
            # ★2026-11-22: 呼び手は結果を MCP で走らせる。PR #322 の heightmap_depth_camera(光線が
            #   当たらない所は NaN)が、走る binocular_disparity_ms を上位 5 件から押し出したため、MCP の
            #   経路だけで有界に降格する。search_ops と tools/opsearch_eval.py の順位は変えない。
            # executable_only: 多めに引いて MCP で走る op だけを残す(順位は検索のまま)
            r = search_ops(a["query"], min(MAX_SEARCH_LIMIT, op_limit * 8) if executable_only
                           else mcp_search_pool(op_limit),
                           lang=a.get("lang"), in_kind=a.get("in_kind"), out_kind=a.get("out_kind"),
                           dim=a.get("dim"), _surface="mcp")
            if executable_only:
                r["ops"] = [dict(row, executable=True) for row in r["ops"]
                            if row_runnable(row)][:op_limit]
                # ★2026-11-22(独立レビュー): retry_ops は op_limit で切っていなかった(search_ops は k = op_limit*8 まで
                #   retry 行を作るので、既定で最大 40 行が返り、proposals とも食い違った)。
                r["retry_ops"] = [dict(row, executable=True) for row in r.get("retry_ops", [])
                                  if row_runnable(row)][:op_limit]
                r["executable_only"] = True
            else:
                r["ops"] = prefer_mcp_executable(r["ops"], runnable, op_limit)
                if r.get("retry_ops"):
                    r["retry_ops"] = prefer_mcp_executable(r["retry_ops"], runnable, op_limit)
        except ValueError as exc:                          # 空の問い合わせ等は引数違反(-32602)
            raise ArgError(str(exc)) from exc
        # ★2026-11-03: 索引に Python で呼ぶレシピ(台帳 op、kw 引数つき)が入った。MCP の pipeline で
        #   走らないレシピを出すと、組めない手順を勧めることになるので runner="mcp" だけを返す。
        r["recipes"] = recipes
        examples = _sound_examples(a["query"])
        if examples:
            r["examples"] = examples
        r["tuning_cards"] = tuning_cards(a["query"], [row["name"] for row in r["ops"]], limit=3)
        if executable_only:
            # 索引検索の total はフィルタ前の件数。MCP の実行可能フィルタ後は、次のツールへ渡せる候補だけを報告する。
            # The search total describes unfiltered index hits; after MCP filtering, report only passable candidates.
            r["raw_total"] = r.get("total", 0)
            candidate_total = (len(r["ops"]) + len(r.get("retry_ops", [])) +
                               len(r["recipes"]))
            r["total"] = candidate_total
            r["ok"] = bool(candidate_total)
            r["reason"] = ("executable operators or recipes found" if candidate_total
                            else "no executable operator or recipe")
            r["next_tool"] = "fullseye_plan" if candidate_total else "fullseye_find_ops"
            if not candidate_total:
                r["hint"] = "retry with executable_only=False or broaden the query"
        if a.get("detail"):
            text = _format(r)
            for recipe in r["recipes"]:
                text += "\nrecipe: %s [%s -> %s] %s" % (recipe["name"], recipe["input_sort"], recipe["output_sort"], recipe["when"])
        else:
            lines = []
            for op in r["ops"]:
                purpose = " ".join(op.get("summary", "").replace("\n", " ").split()[:12]) or "目的説明なし"
                speed = op.get("speed_conditions") or []
                speed_parts = []
                for row in speed:
                    summary = str((row.get("summary") or {}).get("en", row.get("summary", "")))
                    package = str((row.get("conditions") or {}).get("native_package", ""))
                    speed_parts.append((package + ": " if package and package not in summary else "") + summary)
                speed_text = " | speed: " + " / ".join(speed_parts) if speed_parts else ""
                aliases = op.get("same_as") or []
                alias_text = (" = " + " = ".join(aliases)) if aliases else ""
                if op.get("alias_note"):
                    alias_text += " (" + op["alias_note"] + ")"
                lines.append("%s%s | %s → %s | %s | next: %s" %
                             (op["name"], alias_text, op.get("in_sort") or "?",
                              op.get("out_sort") or "?", purpose + speed_text, op.get("next_call", "?")))
            for op in r.get("retry_ops", []):
                lines.append("retry[%s]: %s | %s → %s | next: %s" %
                             (op["retry_query"], op["name"], op.get("in_sort") or "?",
                              op.get("out_sort") or "?", op.get("next_call", "?")))
            for recipe in r["recipes"]:
                ops = [stage[0] if isinstance(stage, list) else stage.get("op", "?")
                       for stage in recipe.get("stages", [])]
                lines.append("recipe: %s | %d stages | %s" %
                             (recipe["name"], len(ops), " → ".join(ops)))
            text = "\n".join(lines) or _format(r)
        # ★2026-11-13(報告 6): proposals は ops / retry_ops / recipes の行を丸ごと写していて、応答の半分が重複だった
        #   (検証の 1 回で ops 2.6 KB に proposals 4.3 KB)。順番と種類だけの参照にする(中身は元の一覧を読む)。
        r["proposals"] = ([{"kind": "op", "name": row["name"], "executable": row_runnable(row)}
                           for row in r["ops"]] +
                          [{"kind": "retry_op", "name": row["name"], "executable": row_runnable(row)}
                           for row in r.get("retry_ops", [])] +
                          [{"kind": "recipe", "name": row["name"], "executable": row.get("runner", "mcp") == "mcp"}
                           for row in r["recipes"]])[:total_limit]
        if examples:
            text = "\n".join(["Python example: {path} ({function})".format(**row) for row in examples] + [text])
            if profile == "full" and any(row["function"] == "compare_recordings" for row in examples):
                r["next_tool"] = "fullseye_compare_recordings"
                text = "Compare signal handles with fullseye_compare_recordings.\n" + text
        return tool_result(text, r, max_structured_bytes=max_structured_bytes)
    if name == "fullseye_suggest_pipeline":
        from fullseye.opsearch import search_ops, op_cards
        start, goal = _check_vocab(a["start_kind"], "start_sort"), _check_vocab(a["goal_kind"], "goal_sort")
        if not a["query"].strip():                       # D10: blank query = -32602, not an internal error
            raise ArgError("query が空白だけの文字列")
        found = search_ops(a["query"], 5, in_kind=start, out_kind=goal, _surface="mcp")
        candidates = found["ops"] or found.get("retry_ops", [])
        qkey = a["query"].strip().lower().replace(" ", "_")
        exact = [row for row in candidates if qkey in
                 {str(row.get("name", "")).lower(), str(row.get("halcon", "")).lower()}]
        unique = len(candidates) == 1 or len(exact) == 1
        chosen = exact[0] if len(exact) == 1 else (candidates[0] if len(candidates) == 1 else None)
        result = {"ok": bool(chosen), "unique": bool(chosen), "query": a["query"],
                  "start_sort": start, "goal_sort": goal,
                  "candidates": [{k: row.get(k) for k in ("name","in_sort","out_sort","score")}
                                 for row in candidates[:5]]}
        if chosen is not None:
            stages = [{"op": chosen["name"]}]
            checked = validate_pipeline(stages, start, cat)
            all_cards = op_cards([chosen["name"]])["cards"]
            chosen_card = next((card for card in all_cards
                                if card.get("in_sort") == start and card.get("out_sort") == goal),
                               all_cards[0] if all_cards else None)
            result.update({"op": chosen["name"], "pipeline": {"start_sort":start,"stages":stages},
                           "validation": checked, "card": chosen_card,
                           "next_call": chosen.get("next_call")})
            if not checked["valid"]:
                result["ok"] = result["unique"] = False
                result["reason"] = "validation_failed"
                result["error"] = (checked.get("errors") or [None])[0]
        else:
            result["reason"] = "candidate_not_unique"
        text = json.dumps(result, ensure_ascii=False, indent=2)
        # A deterministic retry result is an informational suggestion: it has
        # not been chosen for execution, but it is still a valid response with
        # candidates.  Keep the legacy wire shape (isError=False) for this
        # path; direct ambiguous matches remain fail-closed for callers that
        # already rely on the M1 error envelope. / 再試行候補は助言なので旧 shape を保つ。
        if not result["ok"] and found.get("retry_ops"):
            return tool_result(text, result, max_structured_bytes=max_structured_bytes)
        return (tool_result(text, result, max_structured_bytes=max_structured_bytes)
                if result["ok"] else _tool_error(text, result,
                                                   max_structured_bytes=max_structured_bytes))
    if name == "fullseye_plan_chain":
        from fullseye.opsearch import plan_chain
        a["start_kind"] = _check_vocab(a["start_kind"], "start_sort")
        a["goal_kind"] = _check_vocab(a["goal_kind"], "goal_sort")
        try:
            r = plan_chain(a["query"], a["start_kind"], a["goal_kind"], a.get("k", 5), a.get("max_depth", 4))
        except ValueError as exc:
            raise ArgError(str(exc)) from exc
        return tool_result(json.dumps(r, ensure_ascii=False, indent=2), r, max_structured_bytes=max_structured_bytes)
    if name in ("fullseye_choose_op", "fullseye_required_inputs", "fullseye_param_space"):
        from fullseye.opsearch import choose_op, required_inputs, param_space
        try:
            if name == "fullseye_choose_op":
                r = choose_op(a["family"], a.get("constraints"))
            elif name == "fullseye_required_inputs":
                a["goal_kind"] = _check_vocab(a["goal_kind"], "goal_sort")
                r = required_inputs(a["goal_kind"], a.get("max_depth", 4), a.get("k", 10))
            else:
                r = param_space(a["op"], a.get("input_context"))
        except ValueError as exc:
            raise ArgError(str(exc)) from exc
        text = json.dumps(r, ensure_ascii=False, separators=(",", ":"))
        failed = r.get("fail_closed") or (name == "fullseye_required_inputs" and not r.get("solutions"))
        return _tool_error(text, r) if failed else tool_result(text, r, max_structured_bytes=max_structured_bytes)
    if name in ("fullseye_pipeline_shape", "fullseye_patterns", "fullseye_data_kind_guide"):
        from fullseye.opsearch import pipeline_shape, pattern_skeleton, data_kind_guide
        if name == "fullseye_pipeline_shape":
            r = pipeline_shape(a["input_form"], a["output_form"])
        elif name == "fullseye_patterns":
            a["start_kind"] = _check_vocab(a["start_kind"], "start_sort")
            a["goal_kind"] = _check_vocab(a["goal_kind"], "goal_sort")
            r = pattern_skeleton(a["name"], a["start_kind"], a["goal_kind"])
        else:
            r = data_kind_guide(_check_vocab(a.get("data_kind"), "sort") if a.get("data_kind") else None)
        text = json.dumps(r, ensure_ascii=False, indent=2)
        return (_tool_error(text, r) if r.get("found") is False else
                tool_result(text, r, max_structured_bytes=max_structured_bytes))
    if name == "fullseye_op_cards":
        from fullseye.opsearch import op_cards
        try:
            r = op_cards(a["names"], a.get("budget_tokens", 500), lang=a.get("lang", "en"))
        except ValueError as exc:
            raise ArgError(str(exc)) from exc
        text = json.dumps(r, ensure_ascii=False, indent=2)
        if r["missing"]:
            # ★2026-11-13(報告 5): 落とした名前が structuredContent の奥にしか無かった。本文の先頭に 1 行で書く
            def _why(m):
                if m["reason"] == "budget_tokens":
                    return "%s(budget_tokens=%d に収まらない。上げるか、名前を減らす)" % (m["name"], r["budget_tokens"])
                return "%s(知らない op%s)" % (m["name"], ("。近い名前: " + ", ".join(m["near"])) if m.get("near") else "")
            text = "落とした名前: " + " / ".join(_why(m) for m in r["missing"]) + "\n" + text
        reply = tool_result(text, r, max_structured_bytes=max_structured_bytes)
        if get_system("mcp_body_mode") == "compact":
            for card in r["cards"]:
                if card["name"] == "compare_recordings":
                    reply["content"][0]["text"] += "\n" + card["mcp_tool"] + "\n" + card["mcp_usage"]
        return reply
    if name == "fullseye_validate_pipeline":
        # ★2026-11-05(敵対的検証 第 2 巡 T3): 上限 64 を固定で渡しており(schema に max_stages は無い)、
        #   pipeline_max_stages=16 の下で validate tool は 40 段を valid、pipeline tool は拒否と割れた。
        #   None = validate_pipeline が fssystem の pipeline_max_stages を読む(pipeline と同じ上限)。
        r = validate_pipeline(a["stages"], a.get("start_kind"), cat, max_stages=None,
                              bindings=a.get("bindings"),store=store,
                              available_tools=_profile_tool_names(profile))
        text = _validation_text(r, a["stages"])
        return (tool_result(text, r, max_structured_bytes=max_structured_bytes) if r["valid"]
                else _tool_error(text, r))
    if name == "fullseye_op_help":
        if a["name"] == "compare_recordings":
            from acoustics import compare_recordings

            help_text = "Use fullseye_compare_recordings with two calibrated signal handles.\n\n" + (
                compare_recordings.__doc__ or "")
            return tool_result(help_text, {"found": True, "name": a["name"], "tool": "fullseye_compare_recordings"},
                               max_structured_bytes=max_structured_bytes)
        h = cat.help(a["name"])
        if not h["found"] and h.get("variants"):
            return _help_of_every_variant(h, cat, max_structured_bytes)
        if not h.get("body"):
            from fullseye import taskwords
            function = taskwords.function_row(a["name"], "en", "mcp") if not h.get("in_sort") else None
            if function is not None:                       # exists, but is no operator: say how it is called, not an empty page
                return tool_result("%s is a Python function, not an operator. %s\n%s" % (a["name"], function["summary"], function["next_call"]),
                                   {"found": True, "name": a["name"], "kind": "function", "summary": function["summary"],
                                    "next_call": function["next_call"]}, max_structured_bytes=max_structured_bytes)
        if not h["found"]:
            return _tool_error(_help_text(h))
        links = [_figure_link(f) for f in h["figures"]]
        structured = {k: v for k, v in h.items() if k != "body"}   # 本文は text 側に
        return tool_result(_help_text(h), structured, links=links,
                           max_structured_bytes=max_structured_bytes)
    if name == "fullseye_catalog_coverage":
        c = _public_coverage(cat.coverage(), detail=bool(a.get("detail", False)))
        return tool_result(_coverage_text(c), c, max_structured_bytes=max_structured_bytes)
    if name == "fullseye_list_samples":
        rows = store.samples()
        names=[r["name"] for r in rows]
        files = store.root_files()
        # ★2026-11-13(報告 13): 名前だけで、来歴・ライセンス・何が写っているかが分からなかった。
        #   samples(名前の一覧)は従来どおり、詳しい行は sample_details に足す(ホストのパスは出さない)。
        details = [{"name": r["name"], "what": r.get("description"),
                    "what_ja": r.get("description_ja"), "source": r.get("source"),
                    "licence": r.get("licence"), "has_truth": bool(r.get("has_truth"))} for r in rows]

        def _line(d):
            lang = os.environ.get("FULLSEYE_LANG", "").strip().lower()
            source = d["what_ja"] if lang == "ja" and d.get("what_ja") else d["what"]
            what = " ".join(str(source).split())[:110] if source else "(説明なし)"
            return "- %s: %s [%s%s]" % (d["name"], what, d["licence"] or "licence unknown",
                                        "; 真値あり" if d["has_truth"] else "")
        text = ("files: " + (", ".join(files) if files else "(なし)") + "\nsamples: " + ", ".join(names)
                + "\n" + "\n".join(_line(d) for d in details))
        return tool_result(text, {"files": files, "samples": names, "sample_details": details},
                           max_structured_bytes=max_structured_bytes)
    try:
        if name == "fullseye_compare_recordings":
            return _compare_recordings(a, store, max_structured_bytes)
        if name == "fullseye_apply" and a.get("op") == "show_image":
            return _show({k: a[k] for k in ("handle", "window", "place") if k in a}, store, max_structured_bytes)
        if name in _SHOWING_TOOLS:
            course = _course(a)
            if name == "fullseye_load_image":
                result = _load_image(a, store, course)
            else:
                run = _apply if name == "fullseye_apply" else _pipeline
                with fullseye_time.tool_call(a.pop("timing", False) is True) as call:       # measures nothing when it is not asked for
                    result = call.attach(run(a, cat, store, max_structured_bytes=max_structured_bytes, course=course),
                                         picture=_timed_picture(a, store), room=max_structured_bytes)
            result = _tell_unseen(result, store) if course is None else _with_shown(result, course, store)
            return _with_said(result, said)
        if name == "fullseye_show":
            return _with_said(_show(a, store, max_structured_bytes), said)
        if name == "fullseye_windows":
            return _windows(a, store, max_structured_bytes)
        if name == "fullseye_load_template":
            return _load_template(a, store)
        if name == "fullseye_load_stack":
            return _load_stack(a, store)
        if name == "fullseye_measure_size":
            return _measure_size(a, store)
        if name == "fullseye_inspect":
            return _with_said(_inspect(a, store, max_structured_bytes=max_structured_bytes), said)
        if name == "fullseye_run_tiled":
            return _run_tiled(a, store)
        if name == "fullseye_fix_text":
            return _tell_unseen(_fix_text(a, store), store)
        if name == "fullseye_import_json":
            return _tell_unseen(_import_json(a, store, notices, max_structured_bytes), store)
        if name == "fullseye_export_json":
            return _with_said(_export_json(a, store, max_structured_bytes=max_structured_bytes), said, envelope=True)
        if name == "fullseye_estimate_distortion":
            return _estimate_distortion(a)
        if name == "fullseye_write_viewer":
            return _write_viewer(a, store)
        if name == "fullseye_make_task":
            return _make_task(a, store)
        if name == "fullseye_score_pipeline":
            return _score_pipeline(a, cat, store)
    except HandleError as exc:
        raise ArgError(str(exc)) from exc
    raise ArgError("未実装の tool: %r" % name)                 # TOOLS に足して本体を忘れた


def dispatch(msg: dict, cat: Catalog, store: HandleStore | None = None) -> dict | None:
    """Route one request by its own era metadata; never reply to notifications.

    各要求自身の ``_meta`` で modern / legacy を判定する。initialize の有無など
    connection state は modern の意味を変えず、通知(id 無し)には返さない。
    """
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return _err(_reply_id(msg.get("id")) if isinstance(msg, dict) else None, -32600, "JSON-RPC 2.0 でない")
    req_id = msg.get("id")
    if not _valid_id(req_id):
        # ★2026-11-15(外部レビュー、Codex): 配列・辞書・真偽値の id をそのまま返していた。JSON-RPC 2.0 の id は
        #   文字列・数・null だけ。形の違う id の要求は、id を null にして -32600 で断る。
        return _err(None, -32600, "id は文字列・数・null のどれか(受け取った型: %s)" % type(req_id).__name__)
    method = msg.get("method")
    params = msg.get("params")
    is_notification = "id" not in msg
    # ★2026-10-11: params が配列 / 文字列、name が配列 / dict のとき、.get や辞書引きの
    # AttributeError / TypeError が run_stdio_server のループまで抜け、サーバが死んでいた
    # (後続の正しい要求にも返事が無い)。型は境界で検査して -32602、残りは最後の網で -32603。
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return None if is_notification else _err(
            req_id, -32602, "params はオブジェクトでなければならない(%s)" % type(params).__name__)
    try:
        modern_version = _modern_version(params)
        modern = modern_version is not None
        _log("request", "era=modern" if modern else "era=legacy",
             ("version=" + modern_version) if modern_version else "version=initialize-era", repr(method))
        if modern and method == "server/discover":
            res = handle_server_discover(params)
        elif modern and method not in ("tools/list", "tools/call"):
            if is_notification:
                return None
            _log("reject", "era=modern", repr(method), "-32601 method not available")
            return _err(req_id, -32601, "method is not available in modern MCP: %r" % method)
        elif method == "initialize":
            res = handle_initialize(params)
        elif method == "ping":
            res = {}
        elif method == "tools/list":
            if modern and "cursor" in params and not isinstance(params["cursor"], str):
                raise ProtocolRequestError(-32602, "params.cursor must be a string")
            res = handle_tools_list(params)
            if modern:
                res = _modern_result(res, cacheable_list=True)
        elif method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str):
                raise ArgError("params.name は tool 名の文字列でなければならない(%s)"
                               % type(name).__name__)
            arguments = params.get("arguments")
            if modern and arguments is not None and not isinstance(arguments, dict):
                raise ProtocolRequestError(-32602, "params.arguments must be an object")
            if modern and (name not in TOOLS or name not in _profile_tool_names(
                    os.environ.get("FULLSEYE_MCP_PROFILE", "full"))):
                raise ProtocolRequestError(-32602, "unknown or unavailable tool: %r" % name)
            data_kind_keys = params.get("_meta", {}).get(DATA_KIND_KEYS_META, False)
            if not isinstance(data_kind_keys, bool):
                raise ProtocolRequestError(-32602, "%s must be a boolean" % DATA_KIND_KEYS_META)
            _get_ready()
            try:
                with store.holding() if store is not None else contextlib.nullcontext():
                    res = call_tool(name, arguments, cat, store, data_kind_keys=data_kind_keys)
            except HandleError as exc:                  # a file that changed until the end of the call
                raise ArgError(str(exc)) from None
            except ArgError as exc:
                if not modern:
                    raise
                _log("tools/call", name, "era=modern", "isError", str(exc)[:200])
                res = _tool_error(str(exc), {"error": "invalid_arguments", **(exc.data or {})})
                attach_notices(res, exc.deprecations)
            if modern:
                res = _modern_result(res)
            _log("tools/call", name, "ok" if not res.get("isError") else "isError")
        elif method in ("notifications/initialized", "notifications/cancelled"):
            return None
        else:
            if is_notification:
                return None
            return _err(req_id, -32601, "知らない method: %r" % method)
    except ProtocolRequestError as exc:
        _log("reject", "era=modern", repr(method), exc.code, str(exc)[:200])
        return None if is_notification else _err(req_id, exc.code, str(exc), data=exc.data)
    except ArgError as exc:
        _log("tools/call", repr(params.get("name"))[:80], "-32602", str(exc)[:200])
        return None if is_notification else attach_notices(_err(req_id, -32602, str(exc), data=exc.data), exc.deprecations)
    except CatalogError as exc:
        return None if is_notification else _err(req_id, -32603, "カタログ: %s" % exc)
    except Exception as exc:                                    # noqa: BLE001 - 最後の網: ループを殺さない
        _log(str(method)[:40], "-32603", type(exc).__name__)
        return None if is_notification else _err(
            req_id, -32603, "内部エラー(%s)" % type(exc).__name__)
    return None if is_notification else _ok(req_id, res)


def _private_stdin():
    """Return a private copy of the request stream of this process, or ``None`` when one thread must do everything.

    The interpreter waits for its own ``sys.stdin`` when it ends, so a helper thread must not read that object. On Windows a
    DLL that starts up in one thread also asks the standard input for its type and waits for a read in another: the first
    import of ``scipy.ndimage`` then never ends. An empty input takes its place there, for this process and its children.
    終了処理は ``sys.stdin`` を待つので、補助のスレッドには写しを読ませる。Windows では DLL の初期化も標準入力に触れて
    止まるため、元の場所は空の入力に替える。標準入力と出力が 1 本の双方向パイプの時は読みが書きを止めるので写さない。
    """
    if sys.stdin is not sys.__stdin__ or sys.stdout is not sys.__stdout__:      # replaced by a host
        return None
    try:
        if sys.stdin.fileno() != 0 or sys.stdout.fileno() != 1:
            return None
        if os.name != "nt":
            return os.fdopen(os.dup(0), "rb")
        import ctypes
        import msvcrt
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        same = ctypes.WinDLL("kernelbase").CompareObjectHandles
        same.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        kernel.SetStdHandle.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        for other in (1, 2):
            try:
                handle = msvcrt.get_osfhandle(other)
            except OSError:                                                   # not open: nothing to share
                continue
            if same(msvcrt.get_osfhandle(0), handle):
                return None
        requests = os.fdopen(os.dup(0), "rb")
        empty = os.open(os.devnull, os.O_RDONLY)
        os.dup2(empty, 0)
        os.close(empty)
        # A program without a console (pythonw) keeps the old handle, which is closed now: a child could not start with it.
        kernel.SetStdHandle(ctypes.c_uint32(-10 & 0xFFFFFFFF), msvcrt.get_osfhandle(0))
        return requests
    except (AttributeError, OSError, ValueError):
        return None


class _Inbox:
    """The requests of one stream, in order.

    The calling thread reads them itself. Only while a tool runs for longer than a moment, a helper thread reads on, so that
    a cancellation reaches the tool; what else it reads waits here. A short call costs no change of threads.
    普段は呼んだスレッドが読む。道具が一定の時間を超えて走る間だけ、補助のスレッドが読み進めて中止を届ける。
    """

    TICK = 0.05                              # seconds: the helper looks at the running call this often
    REST = 40                                # ticks without a call until the helper sleeps for good

    def __init__(self, stream, *, cancellable):
        self.stream, self.cancellable = stream, cancellable
        self.framing = FRAMING_HEADERS       # 相手が最後に使った枠で返す(最初の 1 通が来るまでは従来の形)
        self.waiting, self.lock, self.turn = queue.SimpleQueue(), threading.Lock(), threading.Semaphore(0)
        self.pending = {}
        self.helper = None
        self.busy = None                     # the cancellation event of the running call
        self.reading = self.ended = False
        self.asleep = True

    def _read(self):
        """``(framing, cancellation event, message or FramingError)``, or ``None`` at the end of the input."""
        while True:
            try:
                got = read_framed(self.stream)
            except FramingError as exc:
                # ★2026-11-15(外部レビューの直しの検証): 最初の 1 通が読めない時、-32700 を Content-Length 枠で返していた
                #   (枠が決まるのは読めた 1 通から)。壊れた 1 通の枠が分かれば、その枠で返す。
                self.framing = exc.framing or self.framing
                return self.framing, None, exc
            if got is None:
                self.ended = True
                return None
            msg, self.framing = got
            event = None
            if self.cancellable and isinstance(msg, dict) and msg.get("jsonrpc") == "2.0":
                if msg.get("method") == "notifications/cancelled" and "id" not in msg:
                    params = msg.get("params")
                    if isinstance(params, dict) and "requestId" in params and _valid_id(params["requestId"]):
                        with self.lock:
                            for call in self.pending.get(params["requestId"], ()):
                                call.set()
                    continue
                if msg.get("method") == "tools/call" and "id" in msg and _valid_id(msg["id"]):
                    event = threading.Event()
                    with self.lock:
                        self.pending.setdefault(msg["id"], set()).add(event)
            return self.framing, event, msg

    def _help(self):
        while True:
            self.turn.acquire()
            seen, quiet = None, 0
            while True:
                time.sleep(self.TICK)
                with self.lock:
                    long = self.busy is not None and self.busy is seen and not self.ended
                    seen = self.busy
                    quiet = 0 if seen is not None else quiet + 1
                    if quiet > self.REST:
                        self.asleep = True
                        break
                    self.reading = long
                while long:
                    try:
                        item = self._read()
                    except BaseException as exc:  # noqa: BLE001 - raised again by the thread that asks for the next request
                        item, self.ended = exc, True
                    with self.lock:
                        long = self.busy is not None and not self.ended
                        self.waiting.put(item)
                        self.reading = long                      # last: next() looks at it without the lock

    def next(self):
        if not self.reading and self.waiting.empty():        # no call runs now, so the helper starts no read
            return None if self.ended else self._read()
        while True:
            try:                             # Windows shows Ctrl+C to a waiting thread only when the wait ends
                item = self.waiting.get(timeout=0.5 if os.name == "nt" else None)
                break
            except queue.Empty:
                continue
        if isinstance(item, BaseException):
            raise item
        return item

    @contextlib.contextmanager
    def running(self, event, request_id):
        """Listen for the cancellation of this call while it runs / 実行中は中止を受け付ける。"""
        with self.lock:
            self.busy = event
            wake, self.asleep = self.asleep, False
        if wake:
            if self.helper is None:
                self.helper = threading.Thread(target=self._help, name="fullseye-mcp-input", daemon=True)
                self.helper.start()
            self.turn.release()
        token = _CANCELLATION.set(event)
        try:
            yield
        finally:
            _CANCELLATION.reset(token)
            with self.lock:
                self.busy = None
                events = self.pending[request_id]
                events.remove(event)
                if not events:
                    del self.pending[request_id]


@fullseye_view_kinds._serving()
def _serve(inbox, stdout, cat, store) -> int:
    # ★2026-09-20(GenSpark 第 38 報 N135): 「2390 names」が op 数と読まれた —— 数えているのは op 名 + HALCON 別名。
    _log("ready: %d catalog names (op names + HALCON aliases; ops = fullseye_catalog_coverage), %d data kinds, roots=%s"
         % (len(cat.entries), len(cat.data_kinds), store.roots))
    while (item := inbox.next()) is not None:
        framing, event, msg = item
        if isinstance(msg, FramingError):
            write_message(stdout, _err(None, -32700, str(msg)), framing=framing)
            continue
        if not isinstance(msg, dict):
            # ★2026-11-13: 本文が null の 1 通で黙って終了していた。要求の形でない本文は -32600 を返して続ける
            # (配列 = JSON-RPC のバッチは受け付けない)。
            write_message(stdout, _err(None, -32600, "要求は JSON のオブジェクトで送る(受け取った型: %s)"
                                       % type(msg).__name__), framing=framing)
            continue
        if event is None:
            resp = dispatch(msg, cat, store)
        else:
            with inbox.running(event, msg["id"]):
                resp = dispatch(msg, cat, store)
        if resp is not None:
            write_message(stdout, resp, framing=framing)
    _close_windows()
    return 0


def run_stdio_server(stdin=None, stdout=None, *, catalog: Catalog | None = None,
                     store: HandleStore | None = None) -> int:
    """EOF まで回す。壊れたフレームには -32700 を返して続ける。

    One thread reads and answers, so a cancellation is read only after the call it names has ended. The server started
    as its own process (``python -m fullseye.mcp`` or ``fullseye-mcp``) also listens while a tool runs.
    呼び出したプロセスの中では 1 本で読み書きし、実行中の中止は効かない。中止は、独立したプロセスとして起動した時に効く。
    """
    return _serve(_Inbox(stdin if stdin is not None else sys.stdin.buffer, cancellable=False),
                  stdout if stdout is not None else sys.stdout.buffer,
                  catalog if catalog is not None else Catalog.load(), store if store is not None else HandleStore())


def command() -> int:
    """Run ``fullseye-mcp`` / ``python -m fullseye.mcp``: this process belongs to the server alone.

    A program that wraps the server calls ``main()``: this function cannot use what the program has already read ahead
    from the standard input. / 自分のプログラムで包む時は ``main()`` を呼ぶ(ここでは標準入力の先読みを使えない)。
    """
    return main(_own_process=True)


def demo() -> int:
    """自分を subprocess で起動し、samples → load → pipeline → inspect を叩いて表示する。

    docs/MCP.md の Quickstart はこれ。「貼る前に実行」(CONTRIBUTING)を機械化したもので、
    テストからも呼ぶ。stdout はこの関数の**外**(人向け)にしか書かない。
    """
    import subprocess
    from .catalog import ROOT
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    p = subprocess.Popen([sys.executable, "-m", "fullseye.mcp"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=ROOT, env=env)
    seq = 0

    def call(method, *, allow_error=False, **params):
        nonlocal seq
        seq += 1
        write_message(p.stdin, {"jsonrpc": "2.0", "id": seq, "method": method, "params": params})
        r = read_message(p.stdout)
        if r is None:
            raise RuntimeError("MCP の返事が無いか error: %r" % (r,))
        if "error" in r:
            if allow_error:
                return {"_rpc_error": r["error"]}
            raise RuntimeError("MCP の返事が無いか error: %r" % (r,))
        return r["result"]

    def tool(name, *, expect_refusal=False, **a):
        r = call("tools/call", name=name, arguments=a, allow_error=expect_refusal)
        rpc_error = r.get("_rpc_error")
        text = rpc_error.get("message", repr(rpc_error)) if rpc_error else r["content"][0]["text"]
        links = [] if rpc_error else [c["name"] for c in r["content"] if c["type"] == "resource_link"]
        refused = bool(rpc_error or r.get("isError"))
        print("--- %s%s" % (name, "  [refused]" if refused else ""))
        print(text if len(text) < 1200 else text[:1200] + " …")
        if links:
            print("resource_link:", ", ".join(links))
        if expect_refusal and not refused:
            raise RuntimeError("expected refusal was not returned by %s" % name)
        if refused and not expect_refusal:
            raise RuntimeError("unexpected tool failure in %s: %s" % (name, text[:300]))
        if expect_refusal:
            print("(expected refusal)")
        return r

    failed = False
    try:
        ini = call("initialize", protocolVersion=PROTOCOL_VERSION, capabilities={},
                   clientInfo={"name": "fullseye-demo", "version": "0"})
        print("server:", ini["serverInfo"], "protocol:", ini["protocolVersion"])
        tools = call("tools/list")["tools"]
        print("tools:", ", ".join(t["name"] for t in tools))
        s = tool("fullseye_list_samples")
        coins = "coins"
        tool("fullseye_search_ops", query="threshold", limit=5)
        h = tool("fullseye_load_image", path=coins)["structuredContent"]["handle"]
        pipe = tool("fullseye_pipeline", handle=h,
                    stages=[{"op": "gaussian", "a": 0.3}, {"op": "otsu"}, {"op": "count_obj"}])
        seg = pipe["structuredContent"]["last_array_handle"]                    # 数えた領域。handle は個数の方
        tool("fullseye_inspect", handle=seg, vision="thumb")
        # JSON で値を注入 → ハンドル → JSON で取り出す(引数で JSON / MCP でも使う)。
        env = {"fullseye_sort": "points", "version": 1,
               "payload": {"encoding": "list", "dtype": "float64",
                           "shape": [2, 2], "data": [[1.5, 2.0], [3.25, 4.0]]}}
        jh = tool("fullseye_import_json", envelope=env)["structuredContent"]["handle"]
        tool("fullseye_export_json", handle=jh, readable=True)     # 封筒 + Markdown で返る
        # 直線群から歪み係数を推定(lines/K を JSON で渡す)。既知の樽型を回収してみせる。
        import numpy as _np
        import fullseye as _fs
        _K = _fs.intrinsic_matrix(0.95 * 200, 0.95 * 200, 99.5, 99.5)
        _true = [-0.24, 0.06, 0.0, 0.0, 0.0]
        _span = _np.linspace(12, 188, 30)
        _lines = ([_fs.distort_points(_np.column_stack([_span, _np.full(30, y)]), _K, _true).tolist()
                   for y in (40, 100, 160)]
                  + [_fs.distort_points(_np.column_stack([_np.full(30, x), _span]), _K, _true).tolist()
                     for x in (40, 100, 160)])
        tool("fullseye_estimate_distortion", lines=_lines, K=_K.tolist(), radial=2, tangential=False)
        tool("fullseye_apply", handle=h, op="count_obj", expect_refusal=True)  # 型不一致 → 拒否される見本
    except RuntimeError as exc:
        failed = True
        print("demo failed:", str(exc)[:300], file=sys.stderr)
    finally:
        try:
            p.stdin.close()
        except OSError:
            pass
        rc = p.wait(timeout=120)
    print("server exit:", rc)
    return 0 if rc == 0 and not failed else 1


def _argparse_literal(text):
    """argparse は説明文に ``%(prog)`` がある時だけ ``%`` で整形する。その時だけ ``%`` を逃がす。
    argparse %-formats a description or epilog only when it contains ``%(prog)``, so escape ``%`` only then;
    an unconditional escape printed a path such as ``C:\\a%b`` as ``C:\\a%%b``."""
    return text.replace("%", "%%") if "%(prog)" in text else text


def _arg_parser():
    """``fullseye-mcp`` の引数 / arguments (ASCII help works through cp932 pipes).

    ★2026-11-13(配布物の検証 M7): ``--coverage`` / ``--demo`` しか見ておらず、``--help`` を付けても stdio サーバとして
    入力を待った(端末で打つと黙って止まる)。``-h`` / ``--help`` は使い方を出して 0、知らない引数は使い方と理由を
    標準エラーに出して 2(argparse の約束)。引数なしは従来どおり stdio サーバ。 Before the 2026-11-13 fix,
    ``--help`` waited for stdio input; now help exits 0, unknown arguments exit 2, and no arguments run the server.
    """
    import argparse
    try:        # setup と同じ組み立て(user スコープ・絶対パス)/ the same commands `fullseye setup` shows (F2)
        from fullseye.setup_cmd import claude_register_commands
        register = claude_register_commands()
    except Exception:       # noqa: BLE001 -- the help must still print
        register = ["fullseye setup"]
    epilog = ["register it with Claude Code (user scope, absolute path; `fullseye setup` runs this):",
              "  " + register[0]]
    for command in register[1:]:
        epilog += ["or, with Python safe-path mode:", "  " + command]
    epilog += ["try it without a client:", "  fullseye-mcp --demo"]
    ap = argparse.ArgumentParser(
        prog="fullseye-mcp",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=("Fullseye MCP server (Model Context Protocol: JSON-RPC 2.0 over stdio).\n\n"
                     "With no arguments it runs as an MCP stdio server: it waits for messages on stdin\n"
                     "(newline-delimited JSON, or Content-Length framing) and answers on stdout until EOF.\n"
                     "An MCP client starts it; typed at a terminal it just waits for input."),
        epilog=_argparse_literal("\n".join(epilog)))
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--demo", action="store_true",
                   help="start a server, run a short scripted session against it, print it and exit")
    g.add_argument("--coverage", action="store_true",
                   help="print the coverage of the catalog layers as JSON and exit (no server)")
    return ap


def main(argv: list[str] | None = None, *, _own_process: bool = False) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        # 人が読む文を出す道だけ(引数なし = stdio サーバの道では stdout はプロトコル専用なので触らない)
        for name, handler in (("stdout", "replace"), ("stderr", "backslashreplace")):
            stream = getattr(sys, name, None)
            if stream is not None and getattr(stream, "errors", None) in ("strict", "surrogateescape"):
                try:
                    stream.reconfigure(errors=handler)
                except (AttributeError, ValueError, OSError):
                    pass
    try:
        ns = _arg_parser().parse_args(argv)
    except SystemExit as e:              # -h / --help は 0、知らない引数は 2(使い方は argparse が出した)
        return e.code if isinstance(e.code, int) else 2
    if ns.coverage:
        # 起動せずに被覆だけ標準出力へ(人が読む用。プロトコルではない)
        print(json.dumps(Catalog.load().coverage(), ensure_ascii=False, indent=1))
        return 0
    if ns.demo:
        return demo()
    requests = _private_stdin() if _own_process else None
    if requests is not None:
        return _serve(_Inbox(requests, cancellable=True), sys.stdout.buffer, Catalog.load(), HandleStore())
    return run_stdio_server()
