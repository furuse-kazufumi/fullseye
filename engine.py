"""engine.py — the Fullseye runtime: load a saved pipeline and run it from code.

Fullseye Studio is where you *author* an image-operator pipeline; ``FullseyeEngine``
is where you *execute* one — the runtime counterpart, analogous to MVTec's
**HDevEngine** (design a procedure in the visual tool, then call the exported
procedure from your own application without rewriting it).

A pipeline is a list of ``(op, a, b)`` stages. The engine loads one from the JSON
Studio's "Save pipeline" writes, from an ``--ops`` string, or from a Python list,
then lets you inspect its input and output data kinds, tune each stage's knobs, and
execute it on a numpy frame (whole, up to a stage, or stage-by-stage). It also
``validate``-s the pipeline (unknown ops, sort mismatches) — the same check that
powers the Studio diagnostics panel.

    import fullseye
    eng = fullseye.FullseyeEngine.load("edge.json")     # or .from_ops("gaussian,sobel_amp,otsu")
    print(eng.input_kind(), "->", eng.output_kind())    # image -> region
    out = eng.run(frame)                                # numpy in, numpy out
    steps = eng.run_stepwise(frame)                     # intermediate result per stage
"""
from __future__ import annotations

import json
import os
from typing import Iterable

import numpy as np

import api
from _data_kind import _deprecated_name, _with_kind_keys
from fssystem import MAX_PROGRAM_STAGES, pipeline_stage_limit_message
from json_safety import _loads_limited
from json_strict import read_untrusted
from studio_result import StageCache, assess_validity

__all__ = ["FullseyeEngine", "diagnose_stages", "stage_name", "StageCache", "pipeline_states",
           "check_pipeline_header", "load_pipeline", "load_pipeline_text", "pipeline_interface",
           "PipelineFile", "pipeline_from_dict", "MAX_PROGRAM_STAGES"]


def _comma_ops(text):
    """Yield non-empty comma-separated op names without making a split list.

    The engine needs this small scanner before it can decide whether a text
    pipeline is inside :data:`MAX_PROGRAM_STAGES`; ``str.split`` would allocate
    one string per untrusted stage before that decision.
    """
    text, start = str(text), 0
    while True:
        end = text.find(",", start)
        part = text[start:] if end < 0 else text[start:end]
        part = part.strip()
        if part:
            yield part
        if end < 0:
            return
        start = end + 1


def _checked_op_names(ops):
    """Return at most the shared cap of op names, or reject before making a list."""
    source = ((str(item).strip() for item in ops) if isinstance(ops, (list, tuple))
              else _comma_ops(ops))
    count = sum(1 for name in source if name)
    if count > MAX_PROGRAM_STAGES:
        raise ValueError(pipeline_stage_limit_message(count))
    return ([str(item).strip() for item in ops if str(item).strip()]
            if isinstance(ops, (list, tuple)) else list(_comma_ops(ops)))


def _input_hash(image):
    """A content signature for the input array, used as the first part of a stage cache key.

    Different pixels -> different key -> the cache does not serve a stale result. Hashes shape,
    dtype and **every byte** with SHA-256 (paid once per ``run_cached`` call, not per stage; about
    2 ms for a 1024x1024 float64 frame, the same as the partial hash it replaced).

    ★2026-11-04 external audit E2: only the first and the last MiB were hashed, so two
    1024x1024 float64 frames that differed in the centre pixel got the same key and the cache
    served the first frame's result for the second. An object array has no byte content to key
    on and is refused."""
    import hashlib
    h = hashlib.sha256()
    _hash_into(h, image, 0)
    return h.hexdigest()


#: :func:`_hash_into` が降りる入れ子の深さの上限(XLD は 2 段: dict → list → 配列)。
_HASH_MAX_DEPTH = 32


def _hash_into(h, v, depth):
    """*v* の内容を正準な形で *h* に流し込む(型の名・形・dtype・全 byte、dict は鍵の順に依らない)。

    ★2026-11-05(敵対的検証 第 2 巡 T8): 以前は ``np.ascontiguousarray(image)`` だけで鍵を作り、XLD 輪郭
    (``{"shape": (H, W), "cs": [(N, 2) ...]}``)は object 配列になって **contour 始まりの鎖が全部 TypeError**
    だった(contour を取る registry op は 66 本、``run`` は通る)。dict / list / tuple / 数値・文字列の
    スカラーを降りて正準化する。object 配列・未知の型は従来どおり TypeError(鍵にできる内容が無い)。"""
    if depth > _HASH_MAX_DEPTH:
        raise TypeError("run_cached: input nests deeper than %d levels" % _HASH_MAX_DEPTH)
    if isinstance(v, np.ndarray):
        arr = np.ascontiguousarray(v)
        if arr.dtype.hasobject:
            raise TypeError("run_cached: cannot key the stage cache on an object array (dtype %s)" % arr.dtype)
        h.update(b"A" + str((arr.shape, arr.dtype.str)).encode())
        h.update(memoryview(arr).cast("B") if arr.size else b"")
        return
    if isinstance(v, dict):
        try:
            keys = sorted(v, key=lambda k: (type(k).__name__, repr(k)))
        except TypeError:
            raise TypeError("run_cached: cannot key the stage cache on this dict") from None
        h.update(b"D%d:" % len(keys))
        for k in keys:
            _hash_into(h, k, depth + 1)
            _hash_into(h, v[k], depth + 1)
        return
    if isinstance(v, (list, tuple)):
        h.update((b"L" if isinstance(v, list) else b"T") + b"%d:" % len(v))
        for x in v:
            _hash_into(h, x, depth + 1)
        return
    if v is None or isinstance(v, (bool, int, float, complex, str, bytes, np.generic)):
        h.update(b"S" + ("%s|%r" % (type(v).__name__, v)).encode("utf-8", "backslashreplace"))
        return
    if hasattr(v, "__array__") and not isinstance(v, (dict, list, tuple)):
        _hash_into(h, np.asarray(v), depth + 1)
        return
    raise TypeError("run_cached: cannot key the stage cache on a %s" % type(v).__name__)


def _detached(v):
    """呼び手に返す値をキャッシュから切り離す(配列は copy、dict / list は deepcopy)。

    ★2026-11-05(敵対的検証 第 2 巡 T1): run_cached は**キャッシュの中の配列そのもの**を返しており、
    利用者が結果を書き換える(``out[:] = 0``)と次の呼び出しがその書き換えた値を返した(同じ object)。"""
    import copy
    if isinstance(v, np.ndarray):
        return v.copy()
    if isinstance(v, (dict, list, tuple)):
        return copy.deepcopy(v)
    return v


def pipeline_states(stages, image, coerce=True):
    """Per-stage ``{index, op, a, b, ran, valid, reasons}`` for a list of ``(op, a, b)`` stages.

    The browser-consumable result state (ideas 129 / 130), Qt-free. ``ran`` is True when the stage
    produced a value without raising; ``valid`` is True / False / None (not judged, from
    :func:`studio_result.assess_validity`) — an op with no success information is never reported
    valid just because it ran, and non-finite counts appear in ``reasons`` rather than being blanked.
    A stage that raises (and every stage after it) gets ``ran=False`` and an ``error`` message. No
    automatic "fix and rerun" is offered — the state only reports."""
    # ★2026-11-05(敵対的検証 C13): 以前は ``tuple(st)[1:3]`` で段を読み、dict 段は鍵の名前
    #   ("op" / "a")を float にしようとして ValueError、``(name, {"a": ..})`` は float(dict) の TypeError
    #   だった(run_pipeline は同じ段を受ける)。名前は stage_name、ノブは api._normalise_stage の 1 本。
    norm = [(stage_name(st), *api._normalise_stage(i, st, 0.5, 0.5)[1:]) for i, st in enumerate(stages)]
    out = []
    if not norm or image is None:
        return [{"index": i, "op": n, "a": a, "b": b, "ran": False, "valid": None, "reasons": []}
                for i, (n, a, b, *_) in enumerate(norm)]
    policy = api._policy(None)
    try:
        img, prep, ops_ = api._prepare_pipeline(image, norm, 0.5, 0.5, policy)
        steps = iter(api._pipeline_steps(img, prep, ops_, coerce, policy, api._fast_on(None)))
    except Exception as e:                           # refused before any stage ran (e.g. sort mismatch)
        return [{"index": i, "op": n, "a": a, "b": b, "ran": False, "valid": None,
                 "reasons": [], "error": str(e)} for i, (n, a, b, *_) in enumerate(norm)]
    err = None
    for i, (n, a, b, *_) in enumerate(norm):
        if err is not None:
            out.append({"index": i, "op": n, "a": a, "b": b, "ran": False, "valid": None,
                        "reasons": [], "error": err})
            continue
        try:
            val = next(steps)
        except StopIteration:
            err = "pipeline produced no value for this stage"
            out.append({"index": i, "op": n, "a": a, "b": b, "ran": False, "valid": None,
                        "reasons": [], "error": err})
            continue
        except Exception as e:                       # this op failed on its input
            err = str(e)
            out.append({"index": i, "op": n, "a": a, "b": b, "ran": False, "valid": None,
                        "reasons": [], "error": err})
            continue
        valid, reasons = assess_validity(val)
        out.append({"index": i, "op": n, "a": a, "b": b, "ran": True, "valid": valid, "reasons": reasons})
    return out

# Sorts that thread cleanly into one another; "any" pairs with everything.
_ANY = "any"


def _compatible(out_sort: str, in_sort: str, op_name: str | None = None) -> bool:
    # 一部の色 op にはグレー画像も渡せる。 / Some color ops also accept grayscale.
    return (out_sort == in_sort or out_sort == _ANY or in_sort == _ANY
            or (out_sort == "image" and op_name in api._GREYSCALE_COLOR_OPS))


def _chain_remedy(out_sort: str, in_sort: str, name: str) -> str:
    """What to do when a stage gives *out_sort* and the next one, *name*, takes *in_sort*. A mask counts as a picture only in a new call."""
    if out_sort == "region" and in_sort == "image":
        return ("a mask can be used as an image only in a separate call: end this pipeline before %s, then apply %s to its result (the saved "
                "file, or the returned array)" % (name, name))
    return "insert an op that converts %s -> %s between them" % (out_sort, in_sort)


def _file_input_kind(operators):
    """Look through leading pass-through stages to choose file channels / 通過段の先を見て色数を選ぶ。"""
    for op in operators:
        if op is not None and op.in_kind != _ANY:
            return op.in_kind
    return "image"


def _thread_sort(cur, op) -> str:
    """The sort flowing OUT of *op* when *cur* flows in (mirrors ``ops._effective_out_sort``).

    An op whose ``out_sort`` is ``"any"`` (``identity``) passes its input through,
    so it KEEPS the incoming sort rather than resetting it to "matches everything".
    Reading the declaration literally made ``diagnose_stages`` go blind after an
    identity stage (``[gaussian, identity, vol_gaussian]`` -> no warning while
    ``[gaussian, vol_gaussian]`` warns) and ``output_kind()`` report ``"any"``
    for a pipeline that plainly produces an image (2026-09-02 review)."""
    if op.out_kind == _ANY and cur is not None:
        return cur
    return op.out_kind


_STAGE_FORMS = "'name', (name, a, b), (name, {'a': .., 'b': ..}) or {'op': name, 'a': .., 'b': ..}"


def stage_name(stage) -> str:
    """段の書き方 5 形から **op 名だけ** を取り出す。engine / :func:`diagnose_stages` / ``unified.Pipeline``
    が共有する唯一の入口 —— 名前の取り出し方が 3 箇所で別々だと、同じ段が場所によって別の意味になる。

    受ける形: ``"gaussian"`` / ``("gaussian", 0.3, 0.5)`` / ``("gaussian", {"a": 0.3})`` /
    ``{"op": "gaussian", "a": 0.3}``(``op`` か ``name``)。ノブの読み方は呼ぶ側の仕事(engine は a / b、
    unified は kwargs)で、ここは名前の規則だけを持つ。

    ★2026-09-20(GenSpark 第 53 報 N179 / N181、設計パターン提案 ②): ``diagnose_stages`` は dict 段を
    ``st[0] if tuple else st`` で読んで **dict そのものを op 名にし**「unknown operator {'op': 'otsu'}」と
    答えていた(Studio が保存する形なのに)。``unified.Pipeline`` は dict / list 段を registry の鍵にして
    ``unhashable type: 'dict'`` で落ちた。engine の ``__init__`` と ``api._normalise_stages`` だけが正しく、
    3 本目・4 本目が別の規則で読んでいた —— 同型の入口は数えて 1 本に寄せる。
    """
    if isinstance(stage, str):
        name = stage
    elif isinstance(stage, dict):
        name = stage.get("op", stage.get("name"))
        if name is None:
            raise TypeError("a dict stage needs 'op' (or 'name'), got keys %s" % sorted(stage))
    elif isinstance(stage, (tuple, list)) and len(stage) > 0:
        name = stage[0]
    else:
        name = None
    if not isinstance(name, str) or not name.strip():
        raise TypeError("the op must be a non-empty name: a stage is %s, got %r" % (_STAGE_FORMS, stage))
    return name.strip()



def diagnose_stages(stages) -> list[dict]:
    """Validate a list of ``(op, a, b)`` stages without running them.

    Returns a list of problem dicts ``{"index", "op", "severity", "message"}``
    (``severity`` = ``"error"`` for an unknown operator **and** for a sort
    mismatch between adjacent stages). A sort-mismatch dict additionally
    carries ``"kind": "sort_mismatch"`` and ``"prev_index"`` / ``"prev_op"`` —
    the upstream stage that produced the incompatible sort. An empty list means
    the pipeline is structurally sound. Pure / Qt-free — reused by the Studio
    diagnostics panel.

    **A sort mismatch is an error (2026-10-11).** It used to be a ``"warning"``,
    so :meth:`FullseyeEngine.is_runnable` said True for ``[gaussian,
    vol_gaussian]`` and :meth:`FullseyeEngine.run` executed it (the result was a
    plausible-looking array). ``api.run_pipeline`` now refuses such a chain
    before any stage runs (``api._check_chain_sorts``), so the validator says
    the same thing the runtime does.

    **Numbering (2026-09-02).** ``index`` / ``prev_index`` are **0-based**
    (they index *stages* directly, so they can be used to select a row).
    ``message`` is prose meant for a human and numbers stages **1-based** —
    the same numbering Studio's Problems panel and the Program view show. The
    two used to be mixed inside a single rendered line ("stage 5
    (circularity_xld): stage 3 (sk_clear_border) ...", where sk_clear_border is
    the 4th stage on screen), which sent readers to the wrong stage. Format the
    dict yourself from ``prev_index`` if you need a different convention.
    """
    problems = []
    prev_out = None
    prev_name = None
    prev_index = None
    for i, st in enumerate(stages):
        try:
            name = stage_name(st)
        except TypeError as e:
            # 壊れた段は検証器の答え(error 行)であって例外ではない —— Studio の Problems 欄に出す
            problems.append({"index": i, "op": repr(st), "severity": "error", "message": "stage %d: %s" % (i + 1, e)})
            prev_out, prev_name, prev_index = _ANY, repr(st), i
            continue
        op = api.find_op(name)
        if op is None:
            # ★backend が入っていないだけの名前は「unknown」でなく不足 extra を言う(api._resolve と同じ門、2026-09-19)
            hint = api._explain_unregistered(name) if isinstance(name, str) else None
            problems.append({"index": i, "op": name, "severity": "error",
                             "message": hint or "unknown operator %r" % name})
            prev_out = _ANY            # don't cascade sort warnings past an unknown op
            prev_name = name
            prev_index = i
            continue
        if prev_out is not None and not _compatible(prev_out, op.in_kind, op.name):
            problems.append({
                "index": i, "op": op.name, "severity": "error", "kind": "sort_mismatch",
                "prev_index": prev_index, "prev_op": prev_name,
                # 1-based in the prose, to match the Problems-panel heading that
                # renders this same line's own index as index+1.
                "message": "stage %d (%s) outputs '%s' but %s expects '%s'"
                           % (prev_index + 1, prev_name, prev_out, op.name, op.in_kind)
                           + ("; " + _chain_remedy(prev_out, op.in_kind, op.name) if prev_out == "region" and op.in_kind == "image" else "")})
        prev_out = _thread_sort(prev_out, op)
        prev_name = op.name
        prev_index = i
    return problems


#: パイプラインのファイル(``to_dict`` / Studio の Save pipeline が書く JSON)の版。印 ``fullseye_pipeline`` の値。
PIPELINE_FORMAT_VERSION = 1

# Saved Studio pipelines are control-plane JSON, never image payloads.  Bound
# files at the public file entry before decoding them so a mistaken image path
# or an untrusted file cannot allocate without limit. / Studio 保存 pipeline は
# 画素でなく制御用 JSON なので、公開ファイル入口で復号前に上限を掛け、画像を
# 間違えて渡した場合や信頼できないファイルで無制限に確保しない。
MAX_PIPELINE_FILE_BYTES = 1024 * 1024
_PIPELINE_FILE_KEYS = frozenset((
    "fullseye_pipeline", "name", "stages",
    # Studio round-trip metadata.  These are the only non-runtime keys emitted by
    # PipelineModel.to_dict / PipelineFile.save; arbitrary keys remain fail-closed.
    "directives", "input", "pinned",
    # defs_io's self-describing envelope.
    "fullseye_kind", "version", "created_by",
))


def check_pipeline_header(d, *, where: str = "pipeline file") -> None:
    """パイプラインのファイルの **版の印** を読むときに検査する(各読み手がここを呼ぶ。形式は変えない)。

    - ``fullseye_pipeline`` があるとき、値は整数の :data:`PIPELINE_FORMAT_VERSION`(= 1)でなければ ``ValueError``
      (``99``・``"banana"``・``1.0``・``True`` は断る。何を期待し何が来たかを言う)。**整数は Python の ``int``**:
      JSON から読んだ値はそのまま通るが、Python で dict を組む利用者は ``np.int64(1)`` を ``int()`` に通す。
    - 別の種類の印(``fullseye_graph``)を持つファイルは断る(グラフは ``FullseyeGraph.from_dict``)。``fullseye_pipeline: 1``
      と ``fullseye_graph`` の **両方** を持つ dict も断る(どちらのファイルか決められない)。
    - 印が無い古いファイル(``stages`` だけ)は今までどおり読む(警告は付けない。既存の読み手に警告の流儀が無い)。
    - dict でない入力はここでは見ない(各読み手が自分の言葉で断る)。印以外のキー(``fullseye_kind`` など)も見ない。
    """
    if not isinstance(d, dict):
        return
    if "fullseye_pipeline" in d and "fullseye_graph" in d:
        raise ValueError("%s: ambiguous file: it has both 'fullseye_pipeline' and 'fullseye_graph' (a pipeline file or a graph file, not both)"
                         % where)
    if "fullseye_pipeline" in d:
        v = d["fullseye_pipeline"]
        if type(v) is not int or v != PIPELINE_FORMAT_VERSION:
            hint = " (a numpy integer: pass int(value))" if type(v).__module__ == "numpy" else ""
            raise ValueError("%s: expected 'fullseye_pipeline': %d (a Python/JSON integer), got %r (%s)%s"
                             % (where, PIPELINE_FORMAT_VERSION, v, type(v).__name__, hint))
    elif "fullseye_graph" in d:
        raise ValueError("%s: expected a pipeline file ('fullseye_pipeline': %d), got a graph file ('fullseye_graph': %r)"
                         " -- load graphs with FullseyeGraph.from_dict"
                         % (where, PIPELINE_FORMAT_VERSION, d["fullseye_graph"]))


class _hybridmethod:
    """classmethod としてもインスタンスメソッドとしても呼べる ``load`` / ``from_dict`` / ``from_ops``。

    ★2026-09-20(GenSpark 第 16 報 N37 / N39): ``e = FullseyeEngine(); e.load(path)`` と書くと、classmethod の
    ``load`` は**新しい**エンジンを返して捨てられ、``e`` は空のまま —— ``e.run(img)`` は入力をそのまま返し、
    ``e.describe()`` は ``[]``、``e.validate()`` も ``[]``。第三者はこれを「JSON を検証せず黙って結果を返す」と
    観測した。自然な書き方なので、インスタンスに対して呼ばれたら**そのインスタンスに読み込んで self を返す**。
    """

    def __init__(self, f):
        self.f = f
        self.__doc__ = f.__doc__

    def __get__(self, obj, cls):
        import functools
        return functools.partial(self.f, cls, obj)


class FullseyeEngine:
    """Load a Fullseye pipeline and execute it programmatically.

    Construct with :meth:`load` (JSON file), :meth:`from_ops` (an ``--ops``
    string), :meth:`from_dict`, or directly from a list of ``(op, a, b)`` stages.
    """

    def __init__(self, stages: Iterable | None = None, name: str = "pipeline"):
        self.name = str(name)
        self.stages: list[list] = []
        for i, st in enumerate(stages or []):
            if isinstance(st, (tuple, list)) and len(st) == 0:
                continue                             # skip an empty/malformed stage entry
            if len(self.stages) >= MAX_PROGRAM_STAGES:
                raise ValueError(pipeline_stage_limit_message(len(self.stages) + 1))
            # ★op 名は文字列でなければならない(2026-09-20): 以前は str() で何でも名前にしていたので、
            # {"op": "gaussian"} が "{'op': 'gaussian'}" という op 名になり、run で unknown operator になっていた。
            # 名前の規則は stage_name の 1 本(diagnose_stages / unified.Pipeline と共有)。
            try:
                op = stage_name(st)
            except TypeError as e:
                raise ValueError("stage %d: %s" % (i, e)) from None
            # ★2026-11-05(敵対的検証 C3): ノブの読み方は run_pipeline と同じ api._normalise_stage 1 本。
            #   以前はここだけ別の読み方で、dict 段の未知キー({"op": "threshold", "A": 0.9} の打ち間違い)と
            #   4 要素目(("threshold", 0.9, 0.5, 0.1))を黙って捨て、文字列ノブ "0.9" を float() で通していた
            #   —— run_pipeline は同じ段を TypeError で断る。同じ段は入口によらず同じ意味・同じ拒否。
            _, *values = api._normalise_stage(i, st, 0.5, 0.5)
            self.stages.append([op, *values])

    # ------------------------------------------------------------------ load --
    def _adopt(self, other: "FullseyeEngine") -> "FullseyeEngine":
        """*other* の中身をこのインスタンスに移す(インスタンスに対する load / from_* 用)。"""
        self.name, self.stages = other.name, list(other.stages)
        return self

    @_hybridmethod
    def from_dict(cls, self, d: dict, name: str = "pipeline") -> "FullseyeEngine":
        """Build from ``{"stages": [...], "name": ...}`` (what :meth:`to_dict` returns). On an instance,
        loads INTO that instance and returns it."""
        check_pipeline_header(d, where="from_dict")
        if not isinstance(d, dict) or "stages" not in d:
            raise ValueError("not a Fullseye pipeline dict (missing 'stages')")
        if d["stages"] is None or isinstance(d["stages"], (int, float, bool)):
            # ★2026-09-20(GenSpark 第 30 報 N107): {"stages": None} が 0 段のエンジンになり、run が入力をそのまま
            # 返していた(壊れた設定が「成功」)。[] は文書どおり恒等、None / 数値は設定の壊れ。
            raise ValueError("not a Fullseye pipeline dict: 'stages' must be a list of stages (or an ops string), got %r"
                             % (d["stages"],))
        stages = d["stages"]
        if isinstance(stages, str):
            # ★2026-09-20(GenSpark 第 30 報 N107 の 'x' の行): 文字列は 1 文字ずつ段になっていた。from_ops と同じ ops 文字列。
            stages = _checked_op_names(stages)
        elif isinstance(stages, (list, tuple)) and len(stages) > MAX_PROGRAM_STAGES:
            # Refuse the decoded list before __init__ normalises a stage or builds
            # the engine's own list. A rejected file never leaves a partial pipeline.
            raise ValueError(pipeline_stage_limit_message(len(stages)))
        built = cls(stages, name=d.get("name", name))
        return self._adopt(built) if self is not None else built

    @_hybridmethod
    def load(cls, self, path: str) -> "FullseyeEngine":
        """Load a pipeline from the JSON that Studio's "Save pipeline" writes.
        ``FullseyeEngine.load(path)`` returns a new engine; ``engine.load(path)`` loads into ``engine``.

        This legacy engine method intentionally keeps accepting in-memory Studio
        metadata used by older GUI files.  New application/file boundaries
        should use :func:`load_pipeline`, the closed-schema gate shared by the
        CLI and C/C++ SDK.
        """
        path = os.fspath(path)
        d = read_untrusted(path, label="pipeline JSON")
        built = cls.from_dict(d, name=os.path.splitext(os.path.basename(path))[0])
        return self._adopt(built) if self is not None else built

    @_hybridmethod
    def from_ops(cls, self, ops, a: float = 0.5, b: float = 0.5,
                 name: str = "pipeline") -> "FullseyeEngine":
        """Build from a comma-separated ``--ops`` string, or a list of names (shared knobs)."""
        names = _checked_op_names(ops)
        built = cls([(n, a, b) for n in names], name=name)
        return self._adopt(built) if self is not None else built

    # --------------------------------------------------------- introspection --
    def __len__(self):
        return len(self.stages)

    def op_names(self) -> list[str]:
        return [s[0] for s in self.stages]

    def describe(self) -> list[dict]:
        """Per-stage metadata including data kinds / 段ごとのデータ種を含むメタデータ。"""
        out = []
        for i, (name, a, b, *_) in enumerate(self.stages):
            op = api.find_op(name)
            out.append(_with_kind_keys({
                "index": i, "op": name, "a": a, "b": b,
                "in_sort": op.in_kind if op else None,
                "out_sort": op.out_kind if op else None,
                "halcon": (op.halcon or None) if op else None,
                "known": op is not None,
            }))
        return out

    def input_kind(self):
        """The first known operator’s input data kind / 最初の既知の op の入力データ種。"""
        if "input_sort" in vars(self) or type(self).input_sort is not FullseyeEngine.input_sort:
            return self.input_sort()
        return self._infer_input_kind()

    def _infer_input_kind(self):
        for name, *_ in self.stages:
            op = api.find_op(name)
            if op is not None:
                return op.in_kind
        return None

    def output_kind(self):
        """The data kind after the last known operator / 最後の既知の op を通ったデータ種。

        A pass-through op such as ``identity`` keeps its input data kind.
        そのまま通す op は入力データ種を引き継ぎ、先頭では ``"any"`` になる。
        """
        if "output_sort" in vars(self) or type(self).output_sort is not FullseyeEngine.output_sort:
            return self.output_sort()
        return self._infer_output_kind()

    def _infer_output_kind(self):
        cur = None
        for name, *_ in self.stages:
            op = api.find_op(name)
            if op is not None:
                cur = _thread_sort(cur, op)
        return cur

    input_sort = _deprecated_name(_infer_input_kind, "input_sort", "input_kind")
    output_sort = _deprecated_name(_infer_output_kind, "output_sort", "output_kind")

    def validate(self) -> list[dict]:
        """Structural problems (unknown ops / sort mismatches); [] if sound."""
        return diagnose_stages(self.stages)

    def is_runnable(self) -> bool:
        """True if every stage resolves to a known operator and adjacent stages agree on
        their sort (no errors from :meth:`validate`) — exactly when :meth:`run` will
        execute the chain instead of refusing it."""
        return not any(p["severity"] == "error" for p in self.validate())

    # ------------------------------------------------------------- parameters --
    def get_knobs(self, i: int) -> tuple:
        return (self.stages[i][1], self.stages[i][2])

    def set_knobs(self, i: int, a: float | None = None, b: float | None = None) -> "FullseyeEngine":
        """Tune stage *i*'s knobs in place; returns self for chaining."""
        # 兄弟(C3): 段の作成と同じ型の規則(数値と bool のみ、"0.9" は TypeError)
        if a is not None:
            self.stages[i][1] = api._stage_knob(i, self.stages[i][0], "a", a)
        if b is not None:
            self.stages[i][2] = api._stage_knob(i, self.stages[i][0], "b", b)
        return self

    # -------------------------------------------------------------- execution --
    def _stage_tuples(self, upto=None):
        if upto is None:
            return [tuple(s) for s in self.stages]
        # ★範囲外は断る(2026-09-20、GenSpark N40): --upto 9 / -1 が黙って全段 / 0 段になっていた
        if not isinstance(upto, (int,)) or isinstance(upto, bool) or not (0 <= int(upto) < len(self.stages)):
            raise ValueError("upto=%r: must be a stage index 0..%d (inclusive; 'run stages 0..upto')"
                             % (upto, len(self.stages) - 1))
        return [tuple(s) for s in self.stages[: int(upto) + 1]]

    def run(self, image, upto: int | None = None, coerce: bool = True,
            channel_mode: str | None = None):
        """Execute the pipeline on *image* (numpy in, result out).

        *upto* runs only stages ``0..upto`` (default: all); a pipeline with no
        stages returns the input unchanged. Raises ``KeyError`` if a stage names
        an unknown operator and ``ValueError`` if adjacent stages disagree on their
        sort or a knob is non-finite — both **before** any stage runs (call
        :meth:`validate` / :meth:`is_runnable` first to check). Runs through
        ``api.run_pipeline`` (dtype contract, knob check, fallback guard), which also
        defines *channel_mode* (``"split"``: the chain once per colour channel). A saved
        pipeline file does not hold the mode: give it with every run."""
        api._check_channel_mode(channel_mode)        # also when there is no stage to run
        stages = self._stage_tuples(upto)
        if not stages:
            return image                             # no stages -> the input, unchanged
        return api.run_pipeline(image, stages, coerce=coerce, channel_mode=channel_mode)

    def run_stepwise(self, image, coerce: bool = True, *, upto: int | None = None) -> list:
        """Return the intermediate result after each stage (length = #stages).

        *upto* selects an inclusive prefix / 終点を含む前置き。

        The step-through a debugger shows: ``steps[i]`` is the value after stage
        ``i``. Efficient — threads the array through once rather than re-running
        each prefix.

        Shares :meth:`run`'s stage runner (``api._prepare_pipeline`` +
        ``api._pipeline_steps``), so ``run_stepwise(x)[-1]`` equals ``run(x)``: the
        same up-front checks (sort chain, knobs), dtype contract and fallback guard.
        (2026-10-11: it called ``RT`` directly, so a uint8 frame skipped ``/255``
        and the last step disagreed with :meth:`run`.)"""
        stages = self._stage_tuples(upto)
        if not stages:
            return []
        policy = api._policy(None)
        img, norm, ops_ = api._prepare_pipeline(image, stages, 0.5, 0.5, policy)
        return list(api._pipeline_steps(img, norm, ops_, coerce, policy, api._fast_on(None)))

    def run_cached(self, image, cache: "StageCache | None" = None):
        """Run the pipeline through a :class:`studio_result.StageCache`, recomputing only the stages a
        knob/edit changed since the last call with the SAME cache. Returns the final value.

        The engine-layer twin of the Studio stage cache, for use outside the Qt UI (the browser
        version). Pass a cache in and reuse it across calls to keep stage outputs hot; its byte
        budget bounds memory (LRU eviction). Editing stage k reuses stages 0..k-1 and recomputes
        k..n. Equivalent to :meth:`run` (per-stage threading, ``coerce`` on the first stage)."""
        if cache is None:
            cache = StageCache()
        stages = self._stage_tuples()
        if not stages or image is None:
            return image
        # ★2026-11-04 external audit E4: each stage used to go through ``run_pipeline(prev, [st])`` on
        # its own, so the chain-wide checks of :meth:`run` (sort chain, knobs, non-finite entry) never
        # saw the whole pipeline -- ``otsu,invert`` ran here while ``run`` refuses it. Prepare the
        # whole chain first (runs nothing), then resume stage by stage on the same runner Studio's
        # stage cache uses (``entry`` only for the first stage).
        policy = api._policy(None)
        fast = api._fast_on(None)
        img, norm, ops_ = api._prepare_pipeline(image, stages, 0.5, 0.5, policy)
        # ★2026-11-05(敵対的検証 C6): (1) 入口の契約(uint8 の /255 と台帳記録、extra_checks の値域、
        #   strict での拒否)は**キャッシュに当たっても毎回**通す —— 以前は第 1 段が当たると飛び、
        #   strict + extra_checks="on" で run() が断る画像を暖まった run_cached() は返していた。
        #   (2) 結果を変える状態を鍵に入れる: 照合用テンプレート(ops._MATCH_CTX、スレッドローカル)と
        #   fssystem の全パラメータ —— 以前はテンプレート A の答えをテンプレート B で返した。
        #   (3) 計算中に劣化台帳へ記録が残った段はキャッシュしない(当たると記録が消え、fallback の値が
        #   「成功」に見えた)。次の呼び出しでもう一度計算され、同じ記録が残る。
        import backend_safe
        import fssystem
        import ops as _rt_ops
        v0 = api._pipeline_entry(img, ops_[0], True, policy)
        template = _rt_ops._MATCH_CTX.get("template")
        prefix = (_input_hash(img), policy, fast,
                  None if template is None else _input_hash(template),
                  repr(sorted(fssystem.system_snapshot().items())))
        if samples := api._op_options.file_samples(img):
            prefix += (repr(samples),)
        prev = v0
        for i, st in enumerate(norm):
            prefix = prefix + (tuple(st[:3]) + (_input_hash(st[3]),) if len(st) > 3 else tuple(st),)
            hit = cache.get(prefix)
            if hit is not None:
                prev = hit
                continue
            mark = backend_safe.mark()
            val = next(iter(api._pipeline_steps(prev, [st], [ops_[i]], True, policy, fast, entry=False)))
            if backend_safe.events_since(mark):
                prev = val                            # degraded: recompute (and re-record) next time
            else:
                prev = cache.put(prefix, val, protect=[prefix])
        return _detached(prev)        # T1: never hand out the cached object itself

    def stepwise_states(self, image, coerce: bool = True) -> list:
        """Per-stage ``ran`` / ``valid`` / ``reasons`` for this pipeline on *image*.

        Thin wrapper over :func:`pipeline_states` — the browser-consumable result state. A completed
        run is not reported valid merely for not raising; an op with no success information is left
        ``valid=None`` (not judged), and non-finite counts are named in ``reasons``."""
        return pipeline_states(self.stages, image, coerce=coerce)

    def run_file(self, in_path: str, out_path: str | None = None,
                 upto: int | None = None, channel_mode: str | None = None):
        """Read an image file, run the pipeline, optionally write the result.

        Returns the raw result. If *out_path* is given and the result is a raster
        (2-D/3-D) it is saved (a scalar/feature result is returned only).

        The file is read as RGB for a colour operator, or with ``channel_mode="split"``: then a colour
        file is read as RGB, and one with an alpha channel is refused."""
        import imgio
        split = api._check_channel_mode(channel_mode)
        kind = _file_input_kind(api.find_op(s[0]) for s in self._stage_tuples(upto))
        color = imgio._file_is_color(os.fspath(in_path)) if split else kind == "color"
        samples = {}
        img = imgio.load(os.fspath(in_path), color=color, _sample_info=samples)
        api._op_options.remember_samples(img, samples)
        result = self.run(img, upto=upto, channel_mode=channel_mode)
        if out_path is not None and isinstance(result, np.ndarray) and result.ndim in (2, 3):
            imgio.save(os.fspath(out_path), result)
        return result

    # ----------------------------------------------------------------- export --
    def to_dict(self) -> dict:
        return {"fullseye_pipeline": 1, "name": self.name,
                "stages": [_saved_stage(s) for s in self.stages]}

    def to_ops(self) -> str:
        return ",".join(s[0] for s in self.stages)

    def _check_exportable(self, where: str) -> None:
        """書き出す前に、全段の op 名が registry に在ることを確かめる(無ければ ValueError、何も書かない)。

        ★2026-11-05(敵対的検証 C5): ``to_python`` は op 名を ``# --ops "..."`` の注釈行へ素のまま
        書いていたので、信頼できない pipeline JSON の段名に改行を入れると(``"gaussian\nimport os; ..."``)
        **書き出したスクリプトを import しただけで任意のコードが走った**。registry の名前は識別子なので、
        在る名前だけを書き出せば注入は起きない —— 在らない名前の書き出しはどのみち動かないスクリプトになる。"""
        bad = [(i, name) for i, (name, *_) in enumerate(self.stages) if api.find_op(name) is None]
        if bad:
            raise ValueError("%s: stage(s) %s name operator(s) that are not in the registry -- refusing to "
                             "write them into generated code (check validate() first)"
                             % (where, ", ".join("%d %r" % (i, n) for i, n in bad)))

    def to_python(self) -> str:
        """The pipeline as a standalone Python function (same as Studio export).

        Every stage must name a registered operator (``ValueError`` otherwise, nothing is
        generated); the ``# --ops`` comment line is written JSON-escaped so it can never
        span more than one line."""
        self._check_exportable("to_python")
        lines = ["# -*- coding: utf-8 -*-",
                 '# --ops %s   (the same pipeline as a CLI string: fullseye run "<ops>" in.png --out out.png)'
                 % json.dumps(",".join(str(s[0]) for s in self.stages), ensure_ascii=True),
                 "import fullseye, numpy as np", "",
                 "# pipeline %r - %d stage(s); rows run top to bottom, each op reads the "
                 "previous op's output (a/b = that op's two knobs)" % (
                     self.name, len(self.stages)),
                 "def %s(frame):" % _py_ident(self.name),
                 "    return fullseye.run_pipeline(frame, ["]
        for name, a, b, *options in self.stages:
            lines.append("        # %s" % _stage_comment(name))
            lines.append("        (%r, %s, %s%s)," %
                         (name, _knob_literal(a), _knob_literal(b), ", %r" % options[0] if options else ""))
        lines += ["    ])"]
        return "\n".join(lines) + "\n"

    def to_python_staged(self) -> str:
        """The pipeline as STEP-BY-STEP Python — the staged twin of ``to_python``.

        One call per stage with its generated comment above it and the running signal
        in ``x``, so a single stage can be copied out on its own, or your own if/for
        can branch BETWEEN stages (the two-tier interface rule: every sample exists
        both as a one-liner and as a staged form). Same name check as :meth:`to_python`
        (op names are written with ``%r``, which cannot break a line either)."""
        self._check_exportable("to_python_staged")
        fn = _py_ident(self.name)
        lines = ["# -*- coding: utf-8 -*-", "import fullseye, numpy as np", "",
                 "# pipeline %r - STAGED form: x is the running signal; copy any single" % self.name,
                 "# stage on its own, or insert your own if/for between stages.",
                 "def %s_staged(frame):" % fn,
                 "    x = frame"]
        for name, a, b, *options in self.stages:
            lines.append("    # %s" % _stage_comment(name))
            lines.append("    x = fullseye.run_pipeline(x, [(%r, %s, %s%s)])"
                         % (name, _knob_literal(a), _knob_literal(b), ", %r" % options[0] if options else ""))
        lines += ["    return x"]
        return chr(10).join(lines) + chr(10)

    def save(self, path: str) -> None:
        path = os.fspath(path)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2)

    def __repr__(self):
        return "FullseyeEngine(%r, %d stages: %s)" % (
            self.name, len(self.stages), self.to_ops() or "<empty>")


def _pipeline_problem(where: str, problem: dict) -> ValueError:
    """Make structural rejection useful at every file-reading entry / 構造拒否を全入口で親切にする。"""
    stage = int(problem.get("index", -1)) + 1
    op = problem.get("op", "<unknown>")
    message = str(problem.get("message", "invalid pipeline stage"))
    if "sort_mismatch" == problem.get("kind"):
        fix = "Make the preceding stage produce the input data kind this operator expects, or insert a converting operator."
    elif "unknown operator" in message:
        fix = "Choose an operator listed by fullseye.list_ops() and save the pipeline again from Studio."
    else:
        fix = "Correct this stage in Studio, save the pipeline again, then reload the file."
    return ValueError(
        "%s: stage %d (%s) is invalid: %s. The file is refused before execution because a saved "
        "pipeline must have one unambiguous, type-safe meaning. %s" % (where, stage, op, message, fix))


def _validate_file_pipeline_dict(value: object, *, where: str) -> dict:
    """Reject non-Studio keys and malformed documents before constructing an engine.

    ``FullseyeEngine.from_dict`` remains the in-memory construction API.  This
    narrower gate is for JSON files/text crossing an application boundary, and
    is shared by CLI, Python, C and C++ so they cannot disagree about a saved
    Studio pipeline. / ``from_dict`` はメモリ上の構築 API のままとし、この狭い
    門はアプリ境界を越す JSON 用で、CLI/Python/C/C++ が同じ Studio 保存物を同じ
    ように拒否する。
    """
    if not isinstance(value, dict):
        raise ValueError("%s: expected a JSON object with 'stages', got %s. A Studio pipeline is an object; save it "
                         "again with Studio's Save pipeline command." % (where, type(value).__name__))
    check_pipeline_header(value, where=where)
    extra = sorted(set(value) - _PIPELINE_FILE_KEYS)
    if extra:
        raise ValueError("%s: unsupported key(s): %s. They are refused because a saved pipeline has a closed schema; "
                         "remove the key(s) or save the pipeline again from Studio." %
                         (where, ", ".join(repr(key) for key in extra)))
    if "stages" not in value:
        raise ValueError("%s: missing required key 'stages'. The file cannot name work to run; save the pipeline again "
                         "from Studio." % where)
    if "name" in value and not isinstance(value["name"], str):
        raise ValueError(
            "%s: 'name' must be a JSON string, got %r (%s). It is refused because converting it with str() would "
            "change the saved pipeline's declared identity. Set 'name' to a string such as \"inspection\", then "
            "save and retry. / %s: 'name' は JSON 文字列である必要がありますが、%r (%s) でした。str() への変換で保存 "
            "pipeline の宣言名が変わるため拒否します。'name' を \"inspection\" のような文字列にして保存し直してください。"
            % (where, value["name"], type(value["name"]).__name__, where, value["name"], type(value["name"]).__name__))
    return value


def _load_pipeline_text(text: str | bytes, *, where: str = "pipeline JSON") -> PipelineFile:
    """Load, validate and prepare a Studio pipeline JSON document without running it.

    Unknown operators, bad stage keys and sort mismatches are rejected here,
    before the first operator can run.  This is the canonical saved-pipeline
    gate used by :func:`load_pipeline`, the CLI and the native SDK bridge.
    """
    if not isinstance(text, (str, bytes)):
        raise TypeError("%s: expected UTF-8 JSON text, got %s. Pass the contents of a Studio .json file."
                        % (where, type(text).__name__))
    from json_strict import UntrustedJSONError, loads_untrusted
    try:
        document = loads_untrusted(text, label=where, max_bytes=MAX_PIPELINE_FILE_BYTES)
    except UnicodeDecodeError as exc:
        raise ValueError("%s: bytes are not valid UTF-8 (%s). Save the Studio pipeline as UTF-8 JSON and retry."
                         % (where, exc)) from exc
    except json.JSONDecodeError as exc:
        raise ValueError("%s: not valid JSON (line %d, column %d: %s)"
                         % (where, exc.lineno, exc.colno, exc.msg)) from None
    except UntrustedJSONError as exc:
        raise ValueError("%s: %s" % (where, exc)) from None
    return pipeline_from_dict(document, where=where)


# Public spelling kept as an alias so the repository has exactly one
# ``def load_pipeline...`` definition: the file/recipe entry below.
load_pipeline_text = _load_pipeline_text
load_pipeline_text.__name__ = "load_pipeline_text"


def pipeline_interface(pipeline: FullseyeEngine) -> dict:
    """Return the single named input/output interface of a Studio linear pipeline.

    Studio's saved linear pipeline format has one value flowing from its first
    stage to its last.  Name those endpoints explicitly for language bindings
    instead of making C/C++ callers guess positional conventions.
    """
    if not isinstance(pipeline, FullseyeEngine) or not pipeline.stages:
        raise ValueError("pipeline interface needs a validated, non-empty Studio pipeline. Load it with fullseye.load_pipeline().")
    input_sort, output_sort = pipeline.input_kind(), pipeline.output_kind()
    if input_sort == "any" or output_sort == "any" or input_sort is None or output_sort is None:
        raise ValueError("pipeline %r has no concrete input/output data kind (input=%r, output=%r). Start and end with "
                         "operators that declare a concrete data kind before embedding it." %
                         (pipeline.name, input_sort, output_sort))
    return {"inputs": [{"name": "image", "sort": input_sort}],
            "outputs": [{"name": "result", "sort": output_sort}]}


def _knob_literal(v) -> str:
    """A knob as Python source that evaluates to the SAME float (``repr`` = shortest round trip).

    ★2026-11-04 external audit E3: the exporters wrote ``%.3f``, so a 0.123456 knob ran as 0.123
    in the generated code (Studio's own export already used ``repr``). Non-finite values are
    written as ``float('nan')`` / ``float('inf')`` so the script still parses (and is refused by
    ``run_pipeline`` exactly as :meth:`FullseyeEngine.run` refuses it)."""
    f = float(v)
    if f != f or f in (float("inf"), float("-inf")):
        return "float(%r)" % repr(f)
    return repr(f)


def _stage_comment(name: str) -> str:
    """One generated comment line describing pipeline op *name* (category, HALCON
    counterpart, signal sorts, and the op's one-line doc). Studio's sample code must
    explain itself, so the GENERATOR emits the comments and every recipe, sample and
    export gets them for free. Fail-safe: lookup trouble degrades to a generic note."""
    try:
        op = api.find_op(name)
        doc = (getattr(op.fn, "__doc__", "") or "").strip().splitlines()
        doc1 = doc[0].strip() if doc else ""
        halcon = " (HALCON: %s)" % op.halcon if getattr(op, "halcon", None) else ""
        sorts = "%s -> %s" % (op.in_kind, op.out_kind)
        return " | ".join(x for x in ("%s%s" % (op.category, halcon), sorts, doc1) if x)
    except Exception:
        return "pipeline op"


def _py_ident(name: str) -> str:
    """A safe Python function name from a pipeline name (ASCII, non-keyword)."""
    import keyword
    s = "".join(c if (c.isascii() and (c.isalnum() or c == "_")) else "_" for c in str(name))
    if not s or not s.isidentifier() or keyword.iskeyword(s):
        s = "pipeline_" + s
    if not s.isidentifier() or keyword.iskeyword(s):    # e.g. a leading digit remained
        s = "pipeline"
    return s


# --------------------------------------------------------------------------- #
# パイプラインのファイル(Studio の「Save pipeline」の JSON)を読み書きする公開の入口 #
# 種類に依らない部分(印・版・原子的な書き込み・JSON の値)は defs_io にある。       #
# --------------------------------------------------------------------------- #
PIPELINE_KIND = "pipeline"


class PipelineFile(FullseyeEngine):
    """Studio が保存したパイプライン(``PipelineModel.to_dict`` の JSON)を、読んだ形のまま持つ
    :class:`FullseyeEngine`。

    * ``stages`` は**走る段**(切った段 = 4 番目が ``true`` の段を除く)。Studio の画面の結果と同じ。
    * ``save(path)`` は読んだ辞書の他の鍵(``directives`` / ``input`` / ``pinned`` …)と切った段を
      そのまま残し、印(``fullseye_kind`` / ``version`` / ``created_by``)を付けて原子的に書く。
      段は正本の形 ``[op, a, b(, true)]`` で書く。
    * ``p(img)`` は ``p.run(img)`` と同じ(``api.run_pipeline``)。
    * 読み込みは**データだけ**: JSON を ``json.load`` で読み、op 名は台帳に在る物だけを受け付ける。
      pickle も eval も使わない。"""

    def __init__(self, stages=None, name: str = "pipeline", source: dict | None = None,
                 path: str | None = None):
        all_stages = [list(s) for s in (stages or [])]
        live = [s for s in all_stages if s[-1] is not True]
        super().__init__(live, name=name)
        # super() は段を作り直すので、走る段と全体の列の対応を取り直す(set_knobs が両方に効くように)
        it = iter(self.stages)
        self._all = []
        for s in all_stages:
            if s[-1] is True:
                self._all.append(s)
            else:
                self._all.append(next(it))
        self.source = dict(source or {})
        self.path = path

    def __call__(self, image, channel_mode: str | None = None):
        return self.run(image, channel_mode=channel_mode)

    def to_dict(self) -> dict:
        d = dict(self.source) if self.source else {"fullseye_pipeline": 1, "name": self.name}
        d["stages"] = [_saved_stage(s) for s in self._all]
        return d

    def save(self, path: str) -> None:
        import defs_io
        defs_io.write_json_atomic(path, defs_io.stamp(self.to_dict(), PIPELINE_KIND))


def _pipeline_legacy_version(d):
    """印(``fullseye_kind``)の無い辞書がパイプラインなら版 0 を返す(違えば None)。

    ``fullseye_pipeline`` の鍵があるのに整数 1 でなければ断る(99・"banana" を受理していた穴、
    DEFS_IO_SURVEY §4 D)。鍵が無く ``stages`` の列だけがある古い書き出しも版 0。"""
    import defs_io
    if not isinstance(d, dict):
        return None
    if "fullseye_pipeline" in d:
        # 版の印の検査は check_pipeline_header の 1 本(FullseyeEngine.from_dict と同じ文と同じ規則)
        try:
            check_pipeline_header(d, where="pipeline file")
        except ValueError as e:
            raise defs_io.DefinitionError("%s — 'fullseye_pipeline' is not a version this Fullseye reads" % e) from None
        return 0
    return 0 if isinstance(d.get("stages"), list) else None


def _pipeline_v0_to_v1(d: dict) -> dict:
    """版 0(印の無い今までの Studio のファイル)→ 版 1。中身は同じ(印は書くときに付く)。"""
    return dict(d)


#: 段の形の正本は ``[op, a, b]``(切った段は ``[op, a, b, true]``)。読むときに寄せる形の表。
#: ``api._normalise_stage`` が読む形(Engine の 5 形)を受け、つまみの範囲は Studio と同じ 0..1 を強制する。
STAGE_FORMS = (
    ("[op, a, b] / [op, a, b, bypass]", "the canonical form (Studio's save file)"),
    ('{"op": op, "a": a, "b": b} / {"name": op, ...}', "dict form (Engine, MCP a/b) -> canonical"),
    ('"op"', "a bare name: a = b = 0.5 -> canonical"),
    ('[op, {"a": a, "b": b}]', "name + knob dict (Engine) -> canonical"),
    ('{"op": op, "params": {...}}', "operator choices declared for the selected operator"),
)


def _saved_stage(stage):
    """名前付きの選択を JSON に保持する。 / Preserve named choices in pipeline JSON."""
    name, a, b, *extra = stage
    if extra and isinstance(extra[0], dict):
        return {"op": name, "a": a, "b": b, "params": extra[0],
                **({"bypass": True} if extra[-1] is True else {})}
    return list(stage)


def _canonical_stage(i: int, s, where: str) -> list:
    """段 1 つを正本の ``[op, a, b(, true)]`` へ寄せる。読めない形・範囲外のつまみは DefinitionError。"""
    import math
    import defs_io
    bypass = False
    if isinstance(s, list) and len(s) == 4 and isinstance(s[0], str):
        if not isinstance(s[3], bool):
            raise defs_io.DefinitionError("%s: stage %d: the bypass flag must be true or false" % (where, i))
        bypass, s = s[3], s[:3]
    if isinstance(s, dict) and "bypass" in s:
        b = s["bypass"]
        if not isinstance(b, bool):
            raise defs_io.DefinitionError("%s: stage %d: the bypass flag must be true or false" % (where, i))
        bypass = b
        s = {k: v for k, v in s.items() if k != "bypass"}
    try:
        name, a, b, *options = api._normalise_stage(i - 1, s, 0.5, 0.5)
    except (TypeError, ValueError) as e:
        raise defs_io.DefinitionError("%s: stage %d: %s" % (where, i, e)) from None
    if not isinstance(name, str):
        raise defs_io.DefinitionError("%s: stage %d: operator name must be text" % (where, i))
    op = api.find_op(name)
    if op is None:
        raise defs_io.DefinitionError(
            "%s: stage %d: unknown operator %r. Choose an operator listed by fullseye.list_ops() "
            "and save the pipeline again from Studio." % (where, i, name))
    for label, v in (("a", a), ("b", b)):
        if not math.isfinite(v) or not 0.0 <= v <= 1.0:
            raise defs_io.DefinitionError("%s: stage %d (%s): knob %s must be in [0, 1], got %r"
                                          % (where, i, op.name, label, v))
    from fullseye._name_upgrades import has_upgrade

    return [name if has_upgrade(name) else op.name, float(a), float(b), *options] + ([True] if bypass else [])


def pipeline_from_dict(d, where: str = "pipeline") -> PipelineFile:
    """パイプラインの辞書を検査して :class:`PipelineFile` にする。誤りは ``where`` つきの ValueError
    (``defs_io.DefinitionError``)。

    印(版)の検査と移行は ``defs_io.check_marker``(版の検査の正本)。段は :data:`STAGE_FORMS` の形を
    正本 ``[op, a, b(, true)]`` へ寄せ、op は台帳に在る物(別名は正規の名前へ)、つまみは有限で 0..1。"""
    import defs_io
    # Graph files keep the established header diagnostic used by the CLI/C API;
    # defs_io then owns the newer kind/version envelope checks for definitions.
    if isinstance(d, dict) and "fullseye_graph" in d:
        check_pipeline_header(d, where=where)
    _kind, d = defs_io.check_marker(d, where, PIPELINE_KIND)
    d = _validate_file_pipeline_dict(d, where=where)
    raw = d.get("stages")
    if not isinstance(raw, list):
        raise defs_io.DefinitionError("%s: 'stages' must be a list, got %s" % (where, type(raw).__name__))
    out = [_canonical_stage(i, s, where) for i, s in enumerate(raw, 1)]
    src = {k: v for k, v in d.items() if k not in defs_io.MARKER_KEYS}
    pipeline = PipelineFile(out, name=d.get("name") or "pipeline", source=src)
    problems = pipeline.validate()
    if problems:
        raise _pipeline_problem(where, problems[0])
    return pipeline


def _pipeline_reader(d: dict, where: str) -> PipelineFile:
    p = pipeline_from_dict(d, where=where)
    if not d.get("name"):
        p.name = os.path.splitext(os.path.basename(where))[0]
    p.path = where
    return p


def _pipeline_writer(obj) -> dict:
    return obj.to_dict()


def load_pipeline(path, search_dirs=None) -> PipelineFile:
    """パイプラインを名前で読み、全公開入口と同じ fail-closed の門を通す。

    *path* が ``.json`` なら Studio が保存したファイル、そうでなければ ``fullseye.recipes`` のレシピ名。
    相対パスは *search_dirs* の順に探す(既定: 走っているスクリプトの場所 → 今の作業場所)。Studio の
    Python のモードは「そのプログラムのファイルの場所 → 今のプロジェクトの場所」を渡す。見つからなければ
    探した場所を全部書いた ``FileNotFoundError``。壊れた JSON・未知の op・版の違い・範囲外のつまみは
    ファイル名つきの ``ValueError``(``fullseye.DefinitionError``)。読み込みは JSON のデータだけ。

        import fullseye as fs
        p = fs.load_pipeline("inspect.json")
        out = p(img)                 # = fs.run_pipeline(img, p.stages)
        x2 = p.run(img, upto=1)      # 0..1 段目まで
        steps = p.run_stepwise(img)  # 段ごとの結果"""
    import defs_io
    import recipes
    name = os.fspath(path)
    if not name.lower().endswith(".json"):
        st = recipes.stages(name)
        if st is not None:
            return PipelineFile([list(s) for s in st], name=name)
        raise FileNotFoundError("no pipeline file or recipe named %r (pipeline files end in .json; "
                                "recipes: fullseye.recipes.names())" % name)
    if search_dirs is None:
        import sys
        main = getattr(sys.modules.get("__main__"), "__file__", None)
        search_dirs = ([os.path.dirname(os.path.abspath(main))] if main else []) + [os.getcwd()]
    found = defs_io.find_file(name, search_dirs)
    try:
        with open(found, "rb") as source:
            body = source.read(MAX_PIPELINE_FILE_BYTES + 1)
    except OSError as exc:
        raise ValueError("pipeline file %r cannot be read: %s. Check the path and permissions, then retry."
                         % (found, exc)) from exc
    pipeline = load_pipeline_text(body, where="pipeline file %s" % found)
    if not pipeline.source.get("name"):
        pipeline.name = os.path.splitext(os.path.basename(found))[0]
    pipeline.path = found
    return pipeline
