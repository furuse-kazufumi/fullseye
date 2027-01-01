# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""op のカタログと知識層の引き当て(MCP サーバの中身。プロトコルは知らない)。

★**1 つの正本に寄せない。** 2026-09-15 の実測で、``docs/OP_INDEX.json`` は 918 op、
``ops.REGISTRY`` は 901 op、``docs/ops/**/*.md`` のノートは 1943 枚、そのうち
索引に無いノートが 1022 枚あり、**541 個は ``fullseye`` facade に実在する関数**だった。
索引だけを見る検索は、実在する 541 個の機能を LLM から構造的に隠す ——
[[feedback_registered_only_gates_miss_unregistered]](登録済みを数える門は未登録に
盲目)と符号が逆の同じ形。だから **4 層(索引 / レジストリ / ノート / facade)を
別々に数え、返り値に出どころを付ける**。LLM は「索引にあるが facade に無い」
「ノートだけある」を区別して読める。
(同日の続き: 索引の生成器が台帳 33 族を数えるようになり、索引は 1,939 op。
ノートを持つ名前は全部索引に入った。層を分けて数える設計はそのまま —— 索引に
無い facade 関数がまだ 448 ある。)

知識層のノートは開発 checkout の Markdown(frontmatter つき)を正本にし、無ければ
wheel に同梱される ``studio_assets/op_help/<op>.html`` に落ちる。**どちらを使ったかは
返り値に書く**(黙って代替に落ちない)。

**wheel から動く(0.2.0)。** 0.1.11 までは索引 ``docs/OP_INDEX.json`` とノートを
リポジトリ相対で読んでいたので、``pip install fullseye`` した環境からは
``CatalogError`` で止まった(理由つきで止まるのは正しいが、動かない)。いまは
``tools/gen_mcp_data.py`` が索引の複製と**ノートの frontmatter だけ**(MCP が読む
6 項目)を ``fullseye/data/`` に書き、package-data として wheel に入れる。読む順は

* 索引: パッケージ内(``importlib.resources``)→ リポジトリの ``docs/OP_INDEX.json``
  → **無ければ CatalogError**(黙って空の索引で動かない)。
* ノート: リポジトリの ``docs/ops/**/*.md``(正本、本文も読める)→ パッケージ内の
  frontmatter 複製(本文は ``studio_assets/op_help`` の HTML に落ちる)→ CatalogError。

どちらを使ったかは ``Catalog.index_source`` / ``notes_source`` に残り、
``coverage()`` の返り値にも出る。
"""
from __future__ import annotations

import glob
import inspect
import json
import os
import re
from dataclasses import dataclass, field

from _data_kind import _kind_fields, _kind_keywords, _warn_legacy

# fullseye/mcp/catalog.py -> fullseye/ -> repo root
_PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(_PKG)
DOCS = os.path.join(ROOT, "docs")
OPS_DOCS = os.path.join(DOCS, "ops")
FIG_DIR = os.path.join(OPS_DOCS, "_fig")
OP_INDEX = os.path.join(DOCS, "OP_INDEX.json")
OP_KNOB = os.path.join(DOCS, "op_knob.json")
STUDIO_HELP = os.path.join(ROOT, "studio_assets", "op_help")


def _help_html_root():
    """op ヘルプ HTML の根(checkout はディレクトリ、wheel は書庫を展開したキャッシュ —— helpstore)。"""
    try:
        import helpstore
        return helpstore.html_root()
    except Exception:
        return STUDIO_HELP
#: wheel に同梱する図(2-D op の「入力 → 出力」だけ。docs/ops/_fig の掃引図は入らない)
STUDIO_FIG = os.path.join(STUDIO_HELP, "fig")

#: package-data の名前(``fullseye/data/`` 直下。生成は ``tools/gen_mcp_data.py``)
PKG_INDEX = "OP_INDEX.json"
PKG_NOTES = "OP_NOTES.json"
PKG_KNOBS = "op_knob.json"       # 実測したつまみの表(api.knob_summary が読む)

#: ノートの frontmatter のうち MCP が読む項目(これだけを package-data に写す)。
#: ★``dim`` は **docs/ops の族ディレクトリ名**(``2d`` / ``3d`` / ``oned`` のほか ``optics`` / ``annotate`` …
#: 31 種)で、厳密な次元ではない —— volume を取る registry op は ``2d/3d/`` の下にあり ``dim: 2d``。
#: 次元は ``in`` / ``out`` の sort から読む(2026-09-20、GenSpark 第 31 報 N109。族と次元の分離は 0.2.2)。
NOTE_KEYS = ("op", "dim", "category", "in", "out", "halcon", "speed")


def _packaged(name: str) -> str | None:
    """``fullseye/data/<name>`` の実パス。無ければ None(例外は握らず None に写す:
    「無い」は正当な状態で、呼ぶ側が次の候補へ進む)。"""
    try:
        from importlib.resources import files
        p = files("fullseye") / "data" / name
        return str(p) if p.is_file() else None
    except Exception:                                   # noqa: BLE001
        return None


def scan_notes(ops_docs: str = OPS_DOCS) -> dict[str, list[dict]]:
    """``docs/ops/**/*.md`` の frontmatter を ``{op: [meta, ...]}`` に。

    ``meta`` は :data:`NOTE_KEYS` + ``path``(リポジトリ相対、``/`` 区切り)。
    frontmatter に ``op:`` の無い md(ガイド・INDEX)は入らない。生成器
    (``tools/gen_mcp_data.py``)と実行時(checkout)で**同じ関数**を使う ——
    別々に書くと wheel だけ違う集合になる。
    """
    out: dict[str, list[dict]] = {}
    speed_by_op: dict[str, list[dict]] = {}
    speed_path = _packaged("SPEED_RULES.json")
    if speed_path:
        try:
            with open(speed_path, encoding="utf-8") as f:
                speed = json.load(f)
            by_id = {row.get("id"): row for row in speed.get("rules") or ()}
            for name, ids in (speed.get("by_operator") or {}).items():
                speed_by_op[name] = [{"id": rule_id, "classification": by_id[rule_id].get("classification"),
                                      "summary": by_id[rule_id].get("summary"),
                                      "conditions": by_id[rule_id].get("conditions"),
                                      "ratios": by_id[rule_id].get("ratios"),
                                      "parity": by_id[rule_id].get("parity")} for rule_id in ids if rule_id in by_id]
        except (OSError, ValueError, KeyError, TypeError):
            speed_by_op = {}
    # ★2026-10-02: 区切り文字を "/" にそろえてから並べる。素の sorted() は Windows の "\\"(0x5C)と
    #   Linux の "/"(0x2F)で順序が変わり、``segmentation/watershed/`` と ``segmentation/watershed3d/`` の
    #   前後が入れ替わって OP_NOTES.json の鍵の順が OS ごとに違った(手元の regen は緑、CI の --check が赤)。
    paths = glob.glob(os.path.join(ops_docs, "**", "*.md"), recursive=True)
    for p in sorted(paths, key=lambda q: q.replace(os.sep, "/")):
        if os.sep + "_fig" + os.sep in p:
            continue
        # ★frontmatter は閉じ線まで読む(2026-10-02): 先頭 1200 文字で切っていたら、examples: の行が 44 本に伸びた
        #   text_box の閉じ線が範囲の外に出て「op の無いノート」に見え、索引の op がノートから引けなくなった。
        with open(p, encoding="utf-8") as f:
            fm = _frontmatter(_read_frontmatter_block(f))
        name = fm.get("op")
        if not name:
            continue
        meta = {k: fm.get(k) for k in NOTE_KEYS[:-1] if fm.get(k)}
        if speed_by_op.get(name):
            meta["speed"] = speed_by_op[name]
        meta["path"] = os.path.relpath(p, os.path.dirname(os.path.dirname(ops_docs))).replace(os.sep, "/")
        out.setdefault(name, []).append(meta)
    return out

#: 図の変種 -> 説明。順序は「見せる価値」の順(入出力対比が最初)。
FIGURE_KINDS = (
    (".png", "入力 → 出力(合成入力 128x128、左が入力・右が出力)"),
    (".a.jpg", "つまみ a の掃引(0.1 / 0.5 / 0.9、b は既定)"),
    (".b.jpg", "つまみ b の掃引(0.1 / 0.5 / 0.9、a は既定)"),
    (".inputs.jpg", "別の入力(合成シーン / 写真 / 硬貨)での出力"),
    (".chain.jpg", "前置きの op と繋いだ段階図"),
    (".gif", "動画 / 体積 / ライトフィールドの補助アニメーション"),
)

#: ★5 層。最初は 4 層で組み、「索引にもレジストリにも facade にも無いノート」が
#: 480 枚残った。残骸かと思ったら **480 / 480 が ``fullseye.ledger`` で解決**した
#: (型付き台帳。レジストリでは ``tb_project``、台帳では ``project`` のように接頭辞が
#: 違う)。「無い」と言う前に全層を引く —— 4 層目まで引いて止めていたら、実在する
#: 480 個の機能を残骸と呼んでいた。
SOURCES = ("index", "registry", "ledger", "note", "facade")

# The three overloaded legacy facade names are intentionally different from
# their registry/ledger namesakes.  Their canonical aliases identify the
# measured facade contract; keep that contract beside source assignment so it
# cannot leak to another typed variant. / 同名の別 op がある facade 3 件の実契約。
_OVERLOADED_FACADE_CONTRACTS = {
    "signal_lowpass": ("signal", "signal"),
    "signal_highpass": ("signal", "signal"),
    "mesh_fill_holes": ("mesh", "mesh"),
}

_FM_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.S)


class CatalogError(RuntimeError):
    """カタログを組めない(正本が無い等)。黙って空のカタログにしない。"""


def _read_frontmatter_block(f, limit: int = 1 << 20) -> str:
    """先頭の ``---`` から閉じの ``---`` の行までを読む(本文は読まない)。閉じ線が無ければ ``limit`` 文字で打ち切る。"""
    first = f.readline()
    if first.strip() != "---":
        return first
    buf = [first]
    n = len(first)
    for line in f:
        buf.append(line)
        n += len(line)
        if line.strip() == "---" or n > limit:
            break
    return "".join(buf)


def _frontmatter(text: str) -> dict[str, str]:
    m = _FM_RE.match(text)
    if not m:
        return {}
    out: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" not in line or line[:1].isspace():
            continue
        k, _, v = line.partition(":")
        # `version: 0.1.11  # fullseye lib version ...` の末尾コメントを落とす
        v = v.split("#", 1)[0].strip()
        out[k.strip()] = v
    return out


@_kind_fields(in_sort="in_kind", out_sort="out_kind")
@dataclass
class Variant:
    """One typed declaration belonging to a public operator name."""

    in_sort: str | None = None
    out_sort: str | None = None
    category: str | None = None
    tier: str | None = None
    halcon: str | None = None
    dim: str | None = None
    sources: set = field(default_factory=set)
    note_paths: list = field(default_factory=list)
    note_refs: list = field(default_factory=list)

    def key(self) -> tuple[str | None, str | None]:
        return self.in_kind, self.out_kind

    def row(self, name: str, entry_sources: set) -> dict:
        return {
            "name": name,
            "sources": sorted(self.sources or entry_sources),
            "in_sort": self.in_kind, "out_sort": self.out_kind,
            "category": self.category, "tier": self.tier,
            "halcon": self.halcon, "dim": self.dim,
            "has_note": bool(self.note_refs),
        }


@_kind_fields(in_sort="in_kind", out_sort="out_kind")
@dataclass
class Entry:
    name: str
    sources: set = field(default_factory=set)
    in_sort: str | None = None
    out_sort: str | None = None
    category: str | None = None
    tier: str | None = None
    halcon: str | None = None
    dim: str | None = None
    #: ノートの実ファイル(絶対パス。checkout でだけ埋まる = 本文が読める)
    note_paths: list = field(default_factory=list)
    #: ノートの所在(リポジトリ相対 ``docs/ops/...``。wheel でも埋まる = 在ることは分かる)
    note_refs: list = field(default_factory=list)
    #: 同じ公開名に複数の入出力型があるときの型付き宣言。
    variants: list[Variant] = field(default_factory=list)

    @_kind_keywords(in_sort="in_kind", out_sort="out_kind")
    def variant(self, in_kind: str | None = None, out_kind: str | None = None) -> Variant | None:
        matches = [v for v in self.variants
                   if (in_kind is None or v.in_kind == in_kind)
                   and (out_kind is None or v.out_kind == out_kind)]
        return matches[0] if len(matches) == 1 else None

    @_kind_keywords(in_sort="in_kind", out_sort="out_kind")
    def add_variant(self, *, source: str, in_kind: str | None = None,
                    out_kind: str | None = None, category: str | None = None,
                    tier: str | None = None, halcon: str | None = None,
                    dim: str | None = None, note_ref: str | None = None,
                    note_path: str | None = None) -> Variant:
        # Keep catalog rows on the same canonical sort boundary as search/cards.
        # 検索・カードと同じ正規化済み sort 境界にそろえる。
        from fullseye.opsearch import normalize_data_kind
        in_kind, out_kind = normalize_data_kind(in_kind), normalize_data_kind(out_kind)
        key = (in_kind, out_kind)
        v = next((candidate for candidate in self.variants if candidate.key() == key), None)
        if v is None:
            v = Variant(in_kind=in_kind, out_kind=out_kind)
            self.variants.append(v)
        self.in_kind = self.in_kind or in_kind
        self.out_kind = self.out_kind or out_kind
        self.category = self.category or category
        self.tier = self.tier or tier
        self.halcon = self.halcon or halcon
        self.dim = self.dim or dim
        v.sources.add(source)
        v.category = v.category or category
        v.tier = v.tier or tier
        v.halcon = v.halcon or halcon
        v.dim = v.dim or dim
        if note_ref and note_ref not in v.note_refs:
            v.note_refs.append(note_ref)
            if note_ref not in self.note_refs:
                self.note_refs.append(note_ref)
        if note_path and note_path not in v.note_paths:
            v.note_paths.append(note_path)
            if note_path not in self.note_paths:
                self.note_paths.append(note_path)
        return v

    def quality(self) -> int:
        """並べ替えに使う「揃っている性質」の数(0..3): 索引に載る / ノートがある /
        呼べる(registry か ledger か facade のどれか)。

        ★以前は ``len(sources)`` だった。索引が台帳 33 族を数えるようになった
        2026-09-15、"gauss" で `gaussian_beam`(facade+index+ledger+note の 4 層)が
        `gaussian`(index+note+registry の 3 層)を追い越した —— 台帳 op は facade にも
        出ているので**呼べる層が 2 重に数えられる**。呼べるかどうかは 1 つの性質。
        """
        s = self.sources
        return (("index" in s) + ("note" in s)
                + (bool(s & {"registry", "ledger", "facade"})))

    def row(self) -> dict:
        variants = [v.row(self.name, self.sources) for v in self.variants]
        chosen = variants[0] if len(variants) == 1 else None
        row = {
            "name": self.name,
            "sources": sorted(self.sources),
            "in_sort": chosen["in_sort"] if chosen else self.in_kind,
            "out_sort": chosen["out_sort"] if chosen else self.out_kind,
            "category": chosen["category"] if chosen else self.category,
            "tier": chosen["tier"] if chosen else self.tier,
            "halcon": chosen["halcon"] if chosen else self.halcon,
            "dim": chosen["dim"] if chosen else self.dim,
            "has_note": bool(self.note_refs) or any(v["has_note"] for v in variants),
        }
        if len(variants) > 1:
            row["variants"] = variants
        return row


class Catalog:
    """5 層を合わせた op の一覧。``load()`` で組む。"""

    @_kind_keywords(sorts="data_kinds")
    def __init__(self, entries: dict[str, Entry], data_kinds: list[str], *,
                 index_source: str = "", notes_source: str = ""):
        self.entries = entries
        self.data_kinds = data_kinds
        #: 索引をどこから読んだか(``package:<path>`` / ``docs:<path>``)
        self.index_source = index_source
        #: ノートをどこから読んだか(``docs:<dir>`` = 本文あり / ``package:<path>`` = frontmatter のみ)
        self.notes_source = notes_source

    @property
    def data_kinds(self):
        """Data kinds known to this catalog / カタログが扱うデータ種。"""
        return vars(self)["sorts"]

    @data_kinds.setter
    def data_kinds(self, values):
        vars(self)["sorts"] = values

    @property
    def sorts(self):
        _warn_legacy("sorts", "data_kinds")
        return self.data_kinds

    @sorts.setter
    def sorts(self, values):
        _warn_legacy("sorts", "data_kinds")
        self.data_kinds = values

    # ------------------------------------------------------------------ build
    @staticmethod
    def _load_index() -> tuple[dict, str]:
        """索引: パッケージ内 → リポジトリの docs → CatalogError。"""
        pkg = _packaged(PKG_INDEX)
        if pkg:
            with open(pkg, encoding="utf-8") as f:
                return json.load(f), "package:" + pkg
        if os.path.exists(OP_INDEX):
            with open(OP_INDEX, encoding="utf-8") as f:
                return json.load(f), "docs:" + OP_INDEX
        raise CatalogError(
            "OP_INDEX.json が無い(パッケージ内 fullseye/data/%s にも、リポジトリの %s にも)。"
            "インストール版ではパッケージの壊れ(`pip install --force-reinstall fullseye`)、ソースの checkout なら "
            "`py -3.11 imgevolve.py index` と `py -3.11 tools/gen_mcp_data.py` で作る。"
            "無いまま空のカタログを返すと、検索が『該当なし』を正直に見せかける"
            % (PKG_INDEX, OP_INDEX))

    @staticmethod
    def _load_notes() -> tuple[dict[str, list[dict]], str]:
        """ノート: リポジトリの docs/ops(正本、本文あり)→ パッケージ内の frontmatter 複製
        → CatalogError。索引だけあってノート層が黙って空だと、被覆 tool が
        「索引の全 op にノートが無い」という嘘を正直に見せかける。"""
        if os.path.isdir(OPS_DOCS):
            notes = scan_notes(OPS_DOCS)
            if notes:
                return notes, "docs:" + OPS_DOCS
        pkg = _packaged(PKG_NOTES)
        if pkg:
            with open(pkg, encoding="utf-8") as f:
                data = json.load(f)
            notes = data.get("notes") or {}
            if not notes:
                raise CatalogError("パッケージ内の %s にノートが 0 枚(生成が壊れている)" % pkg)
            return notes, "package:" + pkg
        raise CatalogError(
            "知識層のノートが無い(リポジトリの %s にも、パッケージ内 fullseye/data/%s にも)。"
            "checkout なら `py -3.11 tools/opdocs.py all` と `py -3.11 tools/gen_mcp_data.py` で作る"
            % (OPS_DOCS, PKG_NOTES))

    @classmethod
    def load(cls, *, with_facade: bool = True) -> "Catalog":
        idx, index_source = cls._load_index()
        if not idx.get("ops"):
            raise CatalogError("索引 %s の ops が空(生成が壊れている)" % index_source)
        entries: dict[str, Entry] = {}

        def ent(name: str) -> Entry:
            e = entries.get(name)
            if e is None:
                e = entries[name] = Entry(name=name)
            return e

        # 1. 索引(機械可読。in/out データ種 と tier の正本)
        for o in idx["ops"]:
            e = ent(o["name"])
            e.sources.add("index")
            e.add_variant(source="index", in_kind=o.get("in_sort"), out_kind=o.get("out_sort"),
                          category=o.get("category"), tier=o.get("tier"), halcon=o.get("halcon"),
                          dim=o.get("dim"))

        # 2. レジストリ(`fullseye.apply` が実行できるもの)
        try:
            import ops as _ops
            for o in _ops.REGISTRY:
                e = ent(o.name)
                e.sources.add("registry")
                e.add_variant(source="registry", in_kind=o.in_kind, out_kind=o.out_kind,
                              category=getattr(o, "category", None))
        except Exception as exc:                              # noqa: BLE001
            raise CatalogError("ops.REGISTRY を読めない: %r" % exc) from exc

        # 3. ノート(知識層。frontmatter の `op:` を持つ md だけ。ガイドは除外される)
        notes, notes_source = cls._load_notes()
        for name, metas in notes.items():
            e = ent(name)
            e.sources.add("note")
            for fm in metas:
                p = os.path.join(ROOT, *fm["path"].split("/"))
                e.add_variant(source="note", in_kind=fm.get("in"), out_kind=fm.get("out"),
                              category=fm.get("category"), halcon=fm.get("halcon"), dim=fm.get("dim"),
                              note_ref=fm["path"], note_path=p if os.path.isfile(p) else None)

        # 4. facade(`import fullseye` で呼べる名前)+ 5. 型付き台帳(`fullseye.ledger.<name>`)
        if with_facade:
            import fullseye
            import opnames

            def _entry_pair(candidate):
                """Return one declared contract; 宣言が一意なときだけ型組を返す。"""
                pairs = {(v.in_kind, v.out_kind) for v in candidate.variants
                         if v.in_kind is not None or v.out_kind is not None}
                if len(pairs) == 1:
                    return next(iter(pairs))
                if not candidate.variants and (candidate.in_kind or candidate.out_kind):
                    return candidate.in_kind, candidate.out_kind
                return None

            def _ledger_input_sort(value):
                """Join declared argument sorts / 宣言された全引数の型を結合する。"""
                if not isinstance(value, (list, tuple)):
                    return value if isinstance(value, str) else None
                if not value:
                    return None
                if not all(isinstance(sort, str) for sort in value):
                    return None
                return " × ".join(value)

            for n in getattr(fullseye, "__all__", ()):
                # ★2026-09-20(GenSpark 第 41 報 N141): 「callable なら op」でクラス 41 個(Image / Pipeline /
                #   MissingBackendError / TcpChannel …)が facade 層に op として混ざり、`fullseye_search_ops`
                #   の検索面を汚していた。クラスとモジュールは型・器であって op ではない。関数(生 / builtin /
                #   functools.partial)だけを op として数える。同じ報の「facade 表に無い 474 件」は
                #   halcon_facade_map.json(HALCON 対応表、鍵は `camera.xxx` の名前空間つき)との比較で、
                #   残る 460 件は `import fullseye` で呼べる実関数 —— 表の目的が違うので設計のまま。
                # Discover real callables without reading deprecated constants / 旧定数の属性フックは呼ばない。
                obj = vars(fullseye).get(n)
                if callable(obj) and not inspect.isclass(obj) and not inspect.ismodule(obj):
                    e = ent(n)
                    e.sources.add("facade")
                    canonical = opnames.RENAMED.get(n, {}).get("facade")
                    pair = _OVERLOADED_FACADE_CONTRACTS.get(canonical)
                    if pair is None:
                        pair = _entry_pair(entries[canonical]) if canonical in entries else _entry_pair(e)
                    if pair is None:
                        e.add_variant(source="facade")
                    else:
                        e.add_variant(source="facade", in_kind=pair[0], out_kind=pair[1])
            led = getattr(fullseye, "ledger", None)
            if led is not None:
                for n in dir(led):
                    if not n.startswith("_"):
                        e = ent(n)
                        e.sources.add("ledger")
                        _module, declaration, _key = led._resolve(n)
                        if isinstance(declaration, dict):
                            e.add_variant(source="ledger",
                                          in_kind=_ledger_input_sort(declaration.get("in")),
                                          out_kind=declaration.get("out")
                                          if isinstance(declaration.get("out"), str) else None)
                        else:
                            e.add_variant(source="ledger")

        from fullseye.opsearch import normalize_data_kind
        sorts = sorted({normalize_data_kind(sort) for sort in (idx.get("sorts") or [])} |
                       {e.in_kind for e in entries.values() if e.in_kind} |
                       {e.out_kind for e in entries.values() if e.out_kind})
        return cls(entries, sorts, index_source=index_source, notes_source=notes_source)

    # ----------------------------------------------------------------- search
    @_kind_keywords(in_sort="in_kind", out_sort="out_kind")
    def search(self, query: str = "", *, in_kind: str | None = None,
               out_kind: str | None = None, source: str | None = None,
               limit: int = 20) -> dict:
        """部分一致検索。完全一致 > 前置き一致 > 部分一致 の順に並べる。

        返り値には**層別の内訳**(``by_sources``)を付ける —— 「該当 5 件」だけでは
        その 5 件が実行できる op なのかノートだけなのか分からない。
        """
        from fullseye.opsearch import normalize_data_kind
        from fullseye._name_upgrades import alias_text, canonical, discovery_rows, environment, names_for

        in_kind, out_kind = normalize_data_kind(in_kind), normalize_data_kind(out_kind)
        q = (query or "").strip().lower()
        preferred = canonical(q)
        toks = [t for t in re.split(r"[\s,]+", q) if t]
        special = environment().special
        hits = []
        for e in self.entries.values():
            variants = e.variants or [Variant(in_kind=e.in_kind, out_kind=e.out_kind,
                                               category=e.category, tier=e.tier, halcon=e.halcon,
                                               dim=e.dim, sources=set(e.sources),
                                               note_paths=list(e.note_paths), note_refs=list(e.note_refs))]
            for v in variants:
                if in_kind and v.in_kind != in_kind:
                    continue
                if out_kind and v.out_kind != out_kind:
                    continue
                variant_sources = v.sources or e.sources
                if source and source not in variant_sources:
                    continue
                # fullseye.fill_holes (a mesh function) is not the old operator name fill_holes / 公開関数は旧名の op とは別物
                if e.name in special and variant_sources != {"facade"}:
                    shown = [row["name"] for row in discovery_rows(
                        ({"name": e.name, "dim": v.dim or "2d", "tier": v.tier},), query=q)]
                else:
                    shown = (e.name,)
                for name in shown:
                    names = names_for(name) if name in special and v.dim == "2d" else name
                    hay = " ".join([x for x in (names, v.halcon, v.category, v.dim, v.tier) if x]).lower()
                    if toks and (toks[0] not in hay or not all(t in hay for t in toks)):
                        continue
                    if q and name == preferred:
                        rank = -1
                    elif q and (q in names.lower().split() or (v.halcon or "").lower() == q):
                        rank = 0
                    else:
                        rank = 1 if q and name.lower().startswith(q) else 2
                    halcon_match = 0 if v.halcon == name else 1
                    hits.append(((rank, halcon_match, -e.quality(), name, v.in_kind or "", v.out_kind or ""),
                                 e, v, name))
        hits.sort(key=lambda t: t[0])
        total = len(hits)
        rows = [v.row(name, e.sources) for _, e, v, name in hits[:limit]]
        for row in rows:
            if row.get("dim") == "2d" and (label := alias_text(row["name"], query=q)):
                row["alias_note"] = label
        by_sources: dict[str, int] = {}
        for _, e, v, _ in hits:
            k = "+".join(sorted(v.sources or e.sources))
            by_sources[k] = by_sources.get(k, 0) + 1
        return {"query": query, "total": total, "returned": len(rows),
                "truncated": total > len(rows), "by_sources": by_sources, "ops": rows}

    # ---------------------------------------------------------------- nearest
    def nearest(self, name: str, n: int = 5) -> list[str]:
        """typo に効く近い名前(編集距離)。

        ★最初は部分一致検索を流用していて、``gaussy`` → ``[]`` だった。部分一致は
        「打ち間違い」という**いちばん使う場面で必ず空**になる(2026-09-15 の実 stdio
        往復で発覚)。名前の完全一致は ``entries`` が答え、近さは編集距離が答える。
        """
        import api
        from fullseye._name_upgrades import canonical
        from fullseye.opsearch import near_names
        if name != api._SHOW and api.near_op_names(name) == [api._SHOW]:       # imshow, display, view, plot, ...
            return [api._SHOW]
        pool = list(self.entries)
        return list(dict.fromkeys(canonical(match) for match in near_names(name, pool, n)))

    # ------------------------------------------------------------------- help
    @_kind_keywords(in_sort="in_kind", out_sort="out_kind")
    def help(self, name: str, *, in_kind: str | None = None,
             out_kind: str | None = None) -> dict:
        """知識層のノートと図を引く。曖昧な型は版一覧を返す。"""
        from fullseye.opsearch import normalize_data_kind
        from fullseye._name_upgrades import canonical, notes, source_name

        in_kind, out_kind = normalize_data_kind(in_kind), normalize_data_kind(out_kind)
        original = self.entries.get(name)
        other_variant = original is not None and (in_kind or out_kind) and any(
            v.dim != "2d" and (in_kind is None or v.in_kind == in_kind)
            and (out_kind is None or v.out_kind == out_kind) for v in original.variants
        )
        # 旧名が別の op の名でもある時(fill_holes)は、型なしでは 1.4.4 と同じく版一覧を返す。
        # An old name that is also another op lists its variants when no type is given.
        shared = (original is not None and not in_kind and not out_kind and canonical(name) != name
                  and {v.dim == "2d" for v in original.variants} == {True, False})
        if not (other_variant or shared):
            name = canonical(name)
        entry_name = source_name(name)
        e = self.entries.get(entry_name)
        if e is None:
            return {"found": False, "name": name,
                    "reason": "どの層にも無い op 名(%s)" % " / ".join(SOURCES),
                    "nearest": self.nearest(name)}
        variants = e.variants or [Variant(in_kind=e.in_kind, out_kind=e.out_kind,
                                          category=e.category, tier=e.tier, halcon=e.halcon,
                                          dim=e.dim, sources=set(e.sources),
                                          note_paths=list(e.note_paths), note_refs=list(e.note_refs))]
        selected = [v for v in variants
                    if (in_kind is None or v.in_kind == in_kind)
                    and (out_kind is None or v.out_kind == out_kind)]
        if in_kind is None and out_kind is None and len(selected) > 1:
            # note_refs も見る: wheel にはノート本文(note_paths)が無く、checkout では選べる版が wheel では選べなかった。
            # A wheel ships note_refs only, so reading them makes both layouts pick the same variant.
            noted = [v for v in selected if v.note_paths or v.note_refs]
            if len(noted) == 1:
                selected = noted
        if len(selected) != 1:
            return {"found": False, "name": name,
                    "reason": ("型を指定しないと版を選べない" if len(selected) > 1
                               else "指定された型の版が無い"),
                    "variants": [v.row(name, e.sources) for v in variants]}
        variant = selected[0]
        out: dict = {"found": True, **variant.row(name, e.sources)}
        if variant.dim == "2d" and (migrations := notes(name, mark="")):
            out["name_upgrades"] = migrations
        body, fmt, src = None, None, None
        # Entry.note_paths is also the compatibility switch for HTML fallback.
        # Entry.note_paths は HTML フォールバックを試す互換スイッチでもある。
        note_paths = variant.note_paths if e.note_paths else []
        if note_paths:
            p = note_paths[0]
            with open(p, encoding="utf-8") as f:
                text = f.read()
            fm = _frontmatter(text)
            if entry_name != name and "op" in fm:
                fm["op"] = name
            body = _FM_RE.sub("", text, count=1)
            fmt, src = "markdown", os.path.relpath(p, ROOT).replace(os.sep, "/")
            out["frontmatter"] = fm
            if len(note_paths) > 1:
                out["other_notes"] = [os.path.relpath(x, ROOT).replace(os.sep, "/")
                                      for x in note_paths[1:]]
        else:
            # wheel: ノート本文は同梱されない。同梱の Studio help HTML(2-D は直下、
            # 台帳族は op_help/<dim>/)に落ち、**落ちたことと本文の在り処**を書く。
            # 2026-10-01: wheel の HTML は固め書きの書庫(helpstore)。報告する在り処はパッケージ内の論理的な場所のまま。
            hroot = _help_html_root()
            html = os.path.join(hroot, entry_name + ".html")
            if not os.path.exists(html) and variant.dim:
                html = os.path.join(hroot, variant.dim, entry_name + ".html")
            if os.path.exists(html):
                with open(html, encoding="utf-8") as f:
                    body = f.read()
                fmt, src = "html", "studio_assets/op_help/" + os.path.relpath(html, hroot).replace(os.sep, "/")
            if variant.note_refs:
                out["note_refs"] = list(variant.note_refs)
                out["note_body_unavailable"] = (
                    "ノート本文(%s)はこの環境に無い(wheel には frontmatter だけ同梱)。"
                    "本文は同名の HTML か、公開 docs / リポジトリの docs/ops で読む" % variant.note_refs[0])
        if not body and "registry" in variant.sources:
            # 生成ノートが無い登録済み op には実行時の契約を使う。
            # Use the registered contract when no generated note is available.
            from api import find_op

            op = find_op(name)
            if op is not None and (op.in_kind, op.out_kind) == (variant.in_kind, variant.out_kind):
                body = inspect.getdoc(op.fn) or op.doc
                if body:
                    fmt, src = "text", "registry:" + op.name
        out["body"] = body
        out["body_format"] = fmt
        out["body_source"] = src
        out["body_chars"] = len(body) if body else 0
        figs = []
        for ext, desc in FIGURE_KINDS:
            p = os.path.join(FIG_DIR, name + ext)
            if os.path.exists(p):
                figs.append({"path": p, "kind": ext, "description": desc,
                             "bytes": os.path.getsize(p)})
        if not figs and not os.path.isdir(FIG_DIR):
            # wheel: docs/ops/_fig は入らない。同梱の Studio 図(入力 → 出力の 1 枚だけ)へ
            p = os.path.join(STUDIO_FIG, name + ".png")
            if os.path.exists(p):
                figs.append({"path": p, "kind": ".png", "description": FIGURE_KINDS[0][1],
                             "bytes": os.path.getsize(p), "source": "studio_assets/op_help/fig"})
        out["figures"] = figs
        return out

    # --------------------------------------------------------------- coverage
    def coverage(self) -> dict:
        """4 層の交差を数える。**検索がどれだけ信用できるか**を LLM にも見せる。"""
        by = {s: {e.name for e in self.entries.values() if s in e.sources} for s in SOURCES}
        idx, reg, led, note, fac = by["index"], by["registry"], by["ledger"], by["note"], by["facade"]
        callable_ = idx | reg | led | fac
        note_only = sorted(note - callable_)
        return {
            "total_names": len(self.entries),
            "index_source": self.index_source,
            "notes_source": self.notes_source,
            "per_source": {s: len(v) for s, v in by.items()},
            "index_without_note": sorted(idx - note),
            "registry_not_in_index": sorted(reg - idx),
            "index_not_in_registry": sorted(idx - reg),
            "ledger_without_note": sorted(led - note),
            "facade_not_in_index": len(fac - idx),
            "note_only": len(note_only),
            "note_only_names": note_only,
        }
