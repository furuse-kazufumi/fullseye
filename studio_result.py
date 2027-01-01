"""studio_result.py — the Qt-free *result layer* shared by Fullseye Studio and the engine.

Everything here is pure numpy / stdlib, so it runs outside the Qt UI — the browser
(Pyodide) Studio consumes the very same code the desktop app does. It holds three
things, all of which the Studio UX programme (2026-10-19) calls for:

* :func:`assess_validity` — a result's ``(valid, reasons)`` kept SEPARATE from "it ran
  without raising" (ideas 129 / 130). An op with no success information is *not judged*
  (``valid is None``), never reported green just because no exception happened; non-finite
  counts are named, never blanked. The layer **reports only** — it never changes or hides
  an op's numbers.
* :func:`input_reference` / :func:`resolve_input_ref` — a saved project's input is kept as a
  reference (path + sha256 + size + shape/dtype), so a reopened project can tell whether the
  input is the same file, a changed one, or missing, and offer to re-link it (idea 145).
* :class:`StageCache` — a memory-bounded, LRU stage-output cache (idea 113 "re-compute only
  from the edited stage"; idea 116 "let the user adjust the cache size"). Editing stage *k*
  invalidates *k..n* only; a byte budget bounds retained array memory.

studio.py re-exports the validity / input helpers, so ``studio.assess_validity`` etc. keep
working; engine.py builds its browser-facing ``run_cached`` / ``stepwise_states`` on them.
"""
from __future__ import annotations

import hashlib
import os
import re
import stat

import numpy as np

__all__ = [
    "assess_validity", "file_sha256", "input_reference", "resolve_input_ref",
    "StageCache", "array_nbytes", "CACHE_BUDGET_BYTES", "cache_summary_text",
]

#: Win32 がファイル名として扱えない文字。Invalid characters in a Win32 path component.
_WIN32_INVALID_NAME_CHARS = frozenset('<>"|?*')
#: 拡張子の有無にかかわらず Win32 が device と解釈する stem。Reserved Win32 device stems.
_WIN32_RESERVED_DEVICE_STEMS = frozenset(
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    | {"COM%d" % n for n in range(1, 10)}
    | {"LPT%d" % n for n in range(1, 10)}
    | {"COM%s" % n for n in "¹²³"}
    | {"LPT%s" % n for n in "¹²³"}
)
#: Windows の ``st_file_attributes`` で junction 等を表す bit。Reparse-point attribute bit.
_WINDOWS_REPARSE_POINT_FLAG = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
#: C0 と DEL はパス文字列に入れない。C0 and DEL are refused in saved paths.
_PATH_CONTROL_CODE_LIMIT = 32

# --------------------------------------------------------------------------- #
# 結果の妥当性(ran / valid / reasons を分けて持つ)。Studio は**報告するだけ**で、
# op の数値の問題を直したり隠したりしない。
# --------------------------------------------------------------------------- #
#: 結果の dict が持つ「妥当/非妥当」の明示欄(opsmultivar / lensopt / spc / drive* などの実在の名前)。
_VALIDITY_KEYS = ("converged", "valid", "guf_valid", "ok", "success")
#: ``status`` 欄の文字列のうち、失敗を意味するもの / 成功を意味するもの(出典タグの "primary" などは判定しない)。
_STATUS_BAD = frozenset({"failed", "failure", "error", "diverged", "not_converged", "nonconverged",
                         "max_iter", "maxiter", "max_iterations", "singular", "invalid", "degenerate"})
_STATUS_GOOD = frozenset({"converged", "ok", "success", "succeeded"})


def _is_binary(a):
    # ★2026-10-04: bool の配列(占有格子など、台帳の op が返す)は np.round が bool へ書き戻せず落ちた —— bool はそのまま二値
    if a.dtype == bool:
        return True
    a = np.asarray(a, dtype=np.float64) if a.dtype.kind in "iu" else a
    if a.size > 4096:
        sample = a.reshape(-1)[:4096]
        finite = sample[np.isfinite(sample)]
        if np.unique(finite).size > 2:
            return False
    if a.size > 4096 and a.dtype.kind == "f":                   # the same answer without sorting every pixel
        lo, hi = float(np.fmin.reduce(a, axis=None)), float(np.fmax.reduce(a, axis=None))
        if np.isfinite(lo) and np.isfinite(hi):
            if not np.all((a == lo) | (a == hi) | (a != a)):
                return False
            return {round(lo, 6), round(hi, 6)} <= {0.0, 1.0}
    u = np.unique(a[np.isfinite(a)]) if a.size else a
    return u.size <= 2 and set(np.round(u, 6).tolist()).issubset({0.0, 1.0})


def _bool_verdict(x):
    """明示欄 1 つの判定: True / False / None(読めない)。大きい bool 配列は「有効が 1 つも無い」時だけ False。"""
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, np.ndarray) and x.dtype == bool and x.size:
        if x.size == 1:
            return bool(x.reshape(-1)[0])
        return None if x.any() else False
    return None


def assess_validity(val):
    """結果の妥当性を ``(valid, reasons)`` で返す。valid は True / False / None(未判定)。

    * 結果が dict で明示欄(``converged`` / ``valid`` / ``guf_valid`` / ``ok`` / ``success`` /
      ``status`` / ``n_iter`` と ``max_iter``)を持てば、それを写す。どれかが偽なら False。
    * 配列は、非有限値・空・(実数画像で)一定値のときだけ False。それ以外は**判定しない(None)**
      —— 妥当性の情報が無い結果に「OK」を出さない。
    報告するだけで、値は一切変えない。"""
    why = []
    if isinstance(val, dict):
        good = False
        for k in _VALIDITY_KEYS:
            if k not in val:
                continue
            r = _bool_verdict(val[k])
            if r is False:
                big = isinstance(val[k], np.ndarray) and val[k].size > 1
                why.append("%s is False%s" % (k, " (no valid entries)" if big else ""))
            elif r is True:
                good = True
        st = val.get("status")
        if isinstance(st, str):
            sl = st.strip().lower()
            if sl in _STATUS_BAD:
                why.append("status=%s" % st)
            elif sl in _STATUS_GOOD:
                good = True
        for ik in ("n_iter", "iterations"):
            mi = val.get("max_iter", val.get("max_iterations"))
            n = val.get(ik)
            if (isinstance(n, (int, np.integer)) and isinstance(mi, (int, np.integer))
                    and not isinstance(n, bool) and mi > 0 and n >= mi):
                why.append("reached max_iter (%d)" % int(mi))
                break
        if why:
            ir = val.get("invalid_reasons")
            if isinstance(ir, (list, tuple)):
                why.extend(str(x) for x in ir[:8])
            return False, why
        return (True, []) if good else (None, [])
    if isinstance(val, (float, complex, np.floating, np.complexfloating)):
        val = np.asarray(val)
    if not isinstance(val, np.ndarray):
        return None, []
    if val.size == 0:
        return False, ["empty result"]
    if val.dtype.kind in "fc":
        fin = np.isfinite(val)
        k = int(val.size - np.count_nonzero(fin))
        if k:
            why.append("%d non-finite values" % k)
        if val.ndim in (2, 3) and fin.any():
            num = np.abs(val[fin]) if val.dtype.kind == "c" else val[fin]
            if float(np.ptp(num)) == 0.0 and not _is_binary(val):
                why.append("constant image (all pixels equal)")
    return (False, why) if why else (None, [])


# --------------------------------------------------------------------------- #
# 入力画像の参照(project 保存)。path / sha256 / size(bytes)/ shape / dtype。
# --------------------------------------------------------------------------- #
def file_sha256(path):
    """ファイルのバイト列の sha256(16 進)。読めなければ OSError。"""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def input_reference(path, image=None):
    """project 保存に入れる入力画像の参照: path(与えられたまま)・sha256・size(bytes)・shape・dtype。

    ``size`` はファイルのバイト長(idea 145 "入力ファイルの指紋")。sha256 と合わせて、
    開き直したときに「同じファイルか / 中身が変わったか」を安く見分ける第一の手掛かりになる。"""
    from argcheck import check_path_order

    check_path_order("input_reference", path, image, "image")
    ref = {"path": str(path), "sha256": file_sha256(path)}
    try:
        ref["size"] = int(os.path.getsize(path))
    except OSError:
        pass
    if image is not None:
        arr = np.asarray(image)
        ref["shape"] = [int(v) for v in arr.shape]
        ref["dtype"] = str(arr.dtype)
    return ref


def _valid_input_ref(d):
    """保存ファイルの ``input`` 欄を読む。壊れていたら None(古い形と同じ扱い。読み込みは落とさない)。"""
    if not isinstance(d, dict) or not isinstance(d.get("path"), str) or not d["path"]:
        return None
    if not isinstance(d.get("sha256"), str):
        return None
    ref = {"path": d["path"], "sha256": d["sha256"]}
    if isinstance(d.get("size"), int) and not isinstance(d.get("size"), bool):
        ref["size"] = d["size"]
    if isinstance(d.get("shape"), list) and all(isinstance(v, int) and not isinstance(v, bool) for v in d["shape"]):
        ref["shape"] = list(d["shape"])
    if isinstance(d.get("dtype"), str):
        ref["dtype"] = d["dtype"]
    return ref


def _network_or_device_problem(path):
    """UNC/device 形なら理由を返す。Return a reason for lexical UNC/device forms."""
    value = str(path)
    slash = value.replace("\\", "/")
    if len(value) >= 2 and value[0] in "/\\" and value[1] in "/\\":
        return "network/device path"
    if slash.startswith("/??/"):
        return "network/device path"
    return None


def _plain_relative_path_problem(path):
    """普通の相対 path でなければ短い英語の理由を返す。Lexically validate a plain relative path.

    A single ``.`` component and a single trailing separator are harmless and
    accepted. Empty interior components are refused so Win32 aliases do not get
    silently normalised before the safety decision.
    """
    value = str(path)
    if not value:
        return "file path is empty"
    if any(ord(ch) < _PATH_CONTROL_CODE_LIMIT or ord(ch) == 127 for ch in value):
        return "file path contains a control character"
    problem = _network_or_device_problem(value)
    if problem:
        return problem
    slash = value.replace("\\", "/")
    if re.match(r"^[A-Za-z]:", slash):
        return "absolute path" if slash[2:3] == "/" else "drive-qualified paths are refused"
    if slash.startswith("/"):
        return "rooted paths are refused"
    if ":" in value:
        return "file path contains a colon"
    parts = slash.split("/")
    if parts[-1] == "":
        parts.pop()
    if not parts:
        return "file path is empty"
    for component in parts:
        if component == "":
            return "file path contains an empty component"
        if component == "..":
            return "path leaves the pipeline folder"
        if component == ".":
            continue
        if component.endswith((" ", ".")):
            return "a path component ends with a space or period"
        if any(ch in _WIN32_INVALID_NAME_CHARS for ch in component):
            return "a path component contains a Win32-invalid character"
        stem = component.split(".", 1)[0].upper()
        if stem in _WIN32_RESERVED_DEVICE_STEMS:
            return "a path component is a reserved device name"
    return None


def _folder_problem(folder):
    """pipeline folder の UNC/device 形を字句だけで拒む。Refuse lexical UNC/device folders."""
    problem = _network_or_device_problem(folder)
    if problem:
        return "the pipeline folder is on a network/device path"
    return None


def _plain_name(path):
    """両 separator で切った安全な末尾名を返す。Return a safe lexical basename for relinking."""
    value = str(path)
    name = re.split(r"[\\/]", value)[-1]
    if re.match(r"^[A-Za-z]:", name):
        name = name[2:]
    if not name or _plain_relative_path_problem(name) is not None:
        return ""
    return name


def _walk_inside(folder, rel):
    """folder から各要素を lstat し link を追わずに歩く。Walk components with lstat, never links.

    ``(joined_path, None)`` means every component was inspected. A missing
    component, symlink, reparse point, or inspection error returns ``(None,
    reason)`` and no deeper component is touched.
    """
    current = os.fspath(folder)
    parts = [part for part in str(rel).replace("\\", "/").split("/") if part not in ("", ".")]
    for component in parts:
        current = os.path.join(current, component)
        try:
            info = os.lstat(current)
        except (FileNotFoundError, NotADirectoryError):
            return None, "missing component: %s" % component
        except OSError as exc:
            return None, "could not inspect component %s: %s" % (component, exc)
        attrs = int(getattr(info, "st_file_attributes", 0) or 0)
        if stat.S_ISLNK(info.st_mode):
            return None, "path component is a symbolic link: %s" % component
        if attrs & _WINDOWS_REPARSE_POINT_FLAG:
            return None, "path component is a reparse point: %s" % component
    return current, None


def _needs_confirmation(given, reason):
    """確認待ち結果を一形にする。Build the single needs-confirmation result shape."""
    return {"status": "needs_confirmation", "path": None, "given": given, "reason": reason,
            "message": "input was not read automatically (%s): %s" % (reason, given)}


def resolve_input_ref(ref, base_dir):
    """保存された入力参照を今の環境へ当てる。``{"status", "path", "message"}`` を返す。

    status: ``ok``(ある・sha256 一致 = 黙って読む)/ ``changed``(ある・不一致 = 読むが警告)/
    ``relinked``(元の場所を自動読取りせず、.json の隣の同じ名前で見つかった・一致)/ ``missing``
    (安全な相対 path が見つからない)/ ``needs_confirmation``(絶対・UNC・folder 外なので自動では読まない)。
    自動読取りするのは、字句上安全で、各要素を lstat して link/reparse point が無い
    .json folder 内の相対 path だけ。No ``realpath`` call is made here.
    """
    given = str(ref["path"])
    base = os.fspath(base_dir)
    base_problem = _folder_problem(base)
    if base_problem:
        return _needs_confirmation(given, base_problem)
    unsafe_reason = _plain_relative_path_problem(given)

    def _same(p):
        try:
            return file_sha256(p) == ref.get("sha256")
        except OSError:
            return None

    if unsafe_reason is None:
        candidate, stopped = _walk_inside(base, given)
        if candidate is not None and os.path.isfile(candidate):
            same = _same(candidate)
            if same:
                return {"status": "ok", "path": candidate, "message": ""}
            if same is not None:
                return {"status": "changed", "path": candidate,
                        "message": "input file changed since save: %s" % given}
        if stopped and not stopped.startswith("missing component:"):
            return _needs_confirmation(given, stopped)
        return {"status": "missing", "path": None, "message": "input not found: %s" % given}

    name = _plain_name(given)
    if name:
        alt, _stopped = _walk_inside(base, name)
    else:
        alt = None
    if alt is not None and os.path.isfile(alt):
        same = _same(alt)
        if same:
            return {"status": "relinked", "path": alt,
                    "message": "input relinked by file name: %s -> %s" % (given, alt)}
        if same is not None:
            return {"status": "changed", "path": alt,
                    "message": "input file changed since save: %s (found next to the project file)" % given}
    return _needs_confirmation(given, unsafe_reason)


def _read_confirmed_input(ref, base_dir):
    """利用者の確認後だけ saved input を一度読む。Read a saved input once, only after consent.

    The returned ``data`` bytes are both hashed here and decoded by Studio, so
    there is no hash-then-reopen TOCTOU window. Drive-qualified and rooted paths
    are used as written; other relative paths are joined to the pipeline folder.
    """
    given = str(ref["path"])
    slash = given.replace("\\", "/")
    as_written = bool(re.match(r"^[A-Za-z]:", slash) or slash.startswith("/"))
    path = given if as_written else os.path.join(os.fspath(base_dir), given)
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except FileNotFoundError as exc:
        return {"status": "missing", "path": None, "given": given,
                "message": "input could not be read after confirmation: %s" % given,
                "error": exc}
    except OSError as exc:
        return {"status": "unreadable", "path": None, "given": given,
                "message": "input could not be read after confirmation: %s (%s)" % (given, exc),
                "error": exc}
    digest = hashlib.sha256(data).hexdigest()
    if digest == ref.get("sha256"):
        return {"status": "ok", "path": path, "given": given, "data": data, "message": ""}
    return {"status": "changed", "path": path, "given": given, "data": data,
            "message": "input file changed since save: %s" % given}


# --------------------------------------------------------------------------- #
# ステージ結果キャッシュ(メモリ上限つき LRU)。engine 層に置き、Qt の外(ブラウザ版)からも使える。
# --------------------------------------------------------------------------- #
#: 既定のキャッシュ予算(bytes)。保持する段の出力配列の合計をこの範囲に収める。
#: 512x512 float64 1 枚 = 2 MB、20 段で ~42 MB。既定 256 MB なら通常のパイプラインは全段を保持し、
#: 大画像・長いパイプラインでだけ古い段から捨てる。利用者は :meth:`StageCache.set_budget` で変えられる(idea 116)。
CACHE_BUDGET_BYTES = 256 * 1024 * 1024


def array_nbytes(v):
    """値が保持するバイト数(ndarray のみ数える。スカラー・dict は ~0)。"""
    return int(v.nbytes) if isinstance(v, np.ndarray) else 0


def over_budget(total_bytes, budget_bytes, kept):
    """予算超過かを 1 箇所で判定(StageCache と PipelineModel が同じ規則を使う単一の入口)。

    ``kept`` は現在値を保持している段の数。予算を超えていても **最低 1 段は残す**
    (1 段の出力だけで予算を超える場合に空にして毎回再計算する事故を避ける)。"""
    return total_bytes > budget_bytes and kept > 1


class StageCache:
    """線形パイプライン用の、メモリ上限つき LRU なステージ出力キャッシュ(engine 層・Qt 非依存)。

    鍵は **prefix key**: 入力の同一性ハッシュ + その段までの各段の ``(op, a, b, bypass)`` 列。
    段 *k* を編集すると *k..n* の prefix key が変わって一致しなくなり再計算対象になる。*0..k-1* は残る。

    バイト予算が保持配列メモリの総量を抑える。超えると least-recently-used な段の **値** を捨てる
    (時間などのメタは残す)。予算は 1 段を下回らず、``protect`` に渡した鍵(直後に読む段)は捨てない。
    報告のための :meth:`stats` を持つ(idea 114 段ごとの時間とメモリ)。
    """

    def __init__(self, budget_bytes=CACHE_BUDGET_BYTES):
        self._d = {}          # key -> [value, ms, nbytes]
        self._order = []      # keys, least-recently-used first (most-recently-used last)
        self._bytes = 0
        self.budget_bytes = int(budget_bytes)

    def __len__(self):
        return len(self._d)

    def __contains__(self, key):
        return key in self._d

    def nbytes(self):
        """現在保持している配列メモリの合計(bytes)。"""
        return self._bytes

    def clear(self):
        self._d.clear()
        self._order.clear()
        self._bytes = 0

    def set_budget(self, budget_bytes):
        """予算を変えて、必要なら即座に LRU で切り詰める(idea 116 利用者がキャッシュ量を調整)。"""
        self.budget_bytes = int(budget_bytes)
        self._enforce(protect=())
        return self.budget_bytes

    def get(self, key, default=None):
        """値を返し、その段を most-recently-used にする。無ければ *default*。"""
        rec = self._d.get(key)
        if rec is None:
            return default
        try:
            self._order.remove(key)
        except ValueError:
            pass
        self._order.append(key)
        return rec[0]

    def ms(self, key):
        """その段の最後の計算の所要 ms(無ければ None)。LRU 順は変えない。"""
        rec = self._d.get(key)
        return None if rec is None else rec[1]

    def put(self, key, value, ms=0.0, protect=()):
        """段の出力を入れ、予算を超えたら LRU で古い段の値を捨てる。

        *protect* に渡した鍵(と今入れた鍵)は捨てない —— 呼び手が直後に読む段を守る。"""
        if key in self._d:
            self._bytes -= self._d[key][2]
            try:
                self._order.remove(key)
            except ValueError:
                pass
        nb = array_nbytes(value)
        self._d[key] = [value, round(float(ms), 1), nb]
        self._order.append(key)
        self._bytes += nb
        self._enforce(protect=tuple(protect) + (key,))
        return value

    def _enforce(self, protect):
        protect = set(protect)
        i = 0
        while over_budget(self._bytes, self.budget_bytes, len(self._order)):
            if i >= len(self._order):
                break
            key = self._order[i]
            if key in protect:
                i += 1
                continue
            rec = self._d.pop(key)
            self._bytes -= rec[2]
            self._order.pop(i)

    def stats(self):
        """報告用: 保持段数・合計バイト・予算。"""
        return {"entries": len(self._d), "bytes": self._bytes, "budget_bytes": self.budget_bytes}


def cache_summary_text(summary):
    """キャッシュの要約 1 行(idea 114 段ごとの時間とメモリ / 113 キャッシュの範囲も表示)。Qt 非依存。

    ``summary`` は ``PipelineModel.cache_summary()`` か ``StageCache.stats()`` の dict。
    例: ``"cache 8.4 / 256.0 MB · live 4/20 · evicted 16"``(evicted は 0 なら省く)。数字は報告だけで、
    何も変えない。"""
    mb = 1024.0 * 1024.0
    used = float(summary.get("bytes", 0)) / mb
    budget = float(summary.get("budget_bytes", 0)) / mb
    live = summary.get("live", summary.get("entries", 0))
    total = summary.get("stages")
    s = "cache %.1f / %.1f MB" % (used, budget)
    s += (" \u00b7 live %d/%d" % (live, total)) if total is not None else (" \u00b7 live %d" % live)
    ev = int(summary.get("evicted", 0) or 0)
    if ev:
        s += " \u00b7 evicted %d" % ev
    return s
