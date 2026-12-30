"""「できること」台帳と「PoC が上げた堅牢性」台帳を、実物に照らして落とす門。

この 2 つは**説明を貯める場所**なので、放っておくと真っ先に現実から離れる ——
[[feedback_gates_go_stale_not_missing]] の型そのもの。ここで見るのは 3 つ:

1. **書いた op が実在するか**。`fs.` / `fs.op.` / `fs.ledger.` / `op_find` の
   4 層すべてを引く(1 層だけ見て「無い」と言ったことも、「在る」と言ったことも
   過去にある)。
2. **挙げた例が実際に在るか**。ファイルが消えた能力書きは、能力ではない。
3. **生成した索引がコミット済みのものと一致するか**(drift)。生成物を
   コミットしておきながら誰も突き合わせない、が起きないように。

★堅牢性台帳には 4 つめがある: **`status: fixed` なら `gate` に実在する試験関数を
書いていること**。「直した」という記録だけが残って再発を止められない状態を、
記録の側が作らないため。
"""
import io
import os
import importlib.util
import re
import subprocess
import sys
import wave

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import gen_capabilities_index as CAP                                # noqa: E402
import gen_hardening_index as HARD                                  # noqa: E402


# --------------------------------------------------------------------------- #
# 共通ヘルパ
# --------------------------------------------------------------------------- #
def _op_exists(name: str) -> bool:
    """4 層すべてを引く。1 つでも当たれば実在。"""
    import fullseye as fs

    if hasattr(fs, name) or hasattr(fs.ledger, name) or hasattr(fs.op, name):
        return True
    try:
        return any(h["op"] == name for h in fs.op_find(name))
    except Exception:                                                # noqa: BLE001
        return False


def _example_exists(name: str) -> bool:
    """`examples/<name>.py` か `examples_3d/<name>.py`(拡張子つきの相対指定も可)。"""
    if name.endswith(".py") and os.path.isfile(os.path.join(ROOT, name)):
        return True
    return any(os.path.isfile(os.path.join(ROOT, d, name + ".py"))
               for d in ("examples", "examples_3d"))


def _test_function_names() -> set:
    names = set()
    tdir = os.path.join(ROOT, "tests")
    for fn in os.listdir(tdir):
        if not (fn.startswith("test_") and fn.endswith(".py")):
            continue
        text = io.open(os.path.join(tdir, fn), encoding="utf-8").read()
        names.update(re.findall(r"^\s*def (test_\w+)", text, re.M))
    return names


def _run(script: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, os.path.join(ROOT, "tools", script), "--check"],
                          capture_output=True, text=True, cwd=ROOT, env=env)


# --------------------------------------------------------------------------- #
# できること台帳
# --------------------------------------------------------------------------- #
def test_every_capability_names_operators_that_exist():
    """能力の裏づけに挙げた op が 4 層のどこかに実在すること。"""
    bad = []
    for cap in CAP.load_all():
        if not cap["ops"]:
            bad.append((cap["id"], "ops が空"))
        for op in cap["ops"]:
            if not _op_exists(op):
                bad.append((cap["id"], op))
    assert not bad, "実在しない op を挙げている能力: %s" % bad[:8]


def test_every_capability_points_at_something_that_runs():
    bad = []
    for cap in CAP.load_all():
        if not cap["examples"]:
            bad.append((cap["id"], "examples が空"))
        for ex in cap["examples"]:
            if not _example_exists(ex):
                bad.append((cap["id"], ex))
    assert not bad, "実在しない例を挙げている能力: %s" % bad[:8]


def test_the_capability_index_is_not_stale():
    r = _run("gen_capabilities_index.py")
    assert r.returncode == 0, (r.stdout + r.stderr)[-800:]


# --------------------------------------------------------------------------- #
# 堅牢性台帳
# --------------------------------------------------------------------------- #
def test_every_hardening_entry_was_found_by_a_real_poc():
    bad = [(h["id"], h["found_by"]) for h in HARD.load_all()
           if not _example_exists(h["found_by"])]
    assert not bad, "実在しない PoC を『見つけた』と書いている: %s" % bad


def test_every_hardening_entry_names_files_and_ops_that_exist():
    bad = []
    for h in HARD.load_all():
        for w in h["where"]:
            if not os.path.exists(os.path.join(ROOT, w)):
                bad.append((h["id"], "where", w))
        for op in h["ops"]:
            if not _op_exists(op):
                bad.append((h["id"], "ops", op))
    assert not bad, "実在しない対象を挙げている記録: %s" % bad[:8]


def test_a_fixed_finding_names_a_gate_that_actually_exists():
    """★『直した』の隣に、再発を止める試験の実名があること。

    これが無いと、台帳は武勇伝置き場になる。ここで見るのは「書いてあるか」では
    なく「**その名前の試験が本当に在るか**」。
    """
    have = _test_function_names()
    bad = []
    for h in HARD.load_all():
        if h["status"] != "fixed":
            continue
        for g in h["gate"]:
            if g not in have:
                bad.append((h["id"], g))
    assert not bad, "実在しない試験を門として挙げている: %s" % bad


def test_the_hardening_index_is_not_stale():
    r = _run("gen_hardening_index.py")
    assert r.returncode == 0, (r.stdout + r.stderr)[-800:]


# --------------------------------------------------------------------------- #
# トップページからの導線(ユーザー要望: 一覧へのリンクを「はじめの方」に置く)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("path,head_lines", [
    ("README.md", 40),
    (os.path.join("docs", "README.md"), 30),
])
def test_the_top_pages_link_to_both_ledgers_near_the_top(path, head_lines):
    """★リンクは**先頭付近**に在ること。下の方に在るのは「無い」とほぼ同じ。"""
    text = io.open(os.path.join(ROOT, path), encoding="utf-8").read()
    lines = text.split("\n")
    # ★Jekyll の front matter(--- で挟んだ題・説明)は画面に出ないので数えない
    #   (2026-11-29、ページごとの title を足して docs/README.md の本文が 6 行下がった)。
    if lines and lines[0].strip() == "---":
        end = lines.index("---", 1)
        lines = lines[end + 1:]
    assert lines, path
    head = "\n".join(lines[:head_lines])
    for target in ("CAPABILITIES", "HARDENING"):
        assert target in head, (
            "%s の先頭 %d 行に %s へのリンクが無い" % (path, head_lines, target))


# --------------------------------------------------------------------------- #
# 「最初の 1 本」を実際に走らせる
# --------------------------------------------------------------------------- #
# ★2026-09-24 に見つけた穴: 既存の門は frontmatter の `ops:` に書いた名前が実在
#   するかは見るが、**本文のコードは一度も実行していなかった**。だから
#   `measure_pos(img, row=32, col0=0, col1=127)`(実際の引数は測定線ハンドル)、
#   `fs.frame_align([a, b])`(実際は (reference, frame) の 2 引数)、
#   `fs.ledger.blob_count(mask)`(blob_count は台帳ではなく 2-D の進化 op)が
#   3 本とも**走らないまま出荷**されていた。名前の実在と呼び方の正しさは別物で、
#   前者だけの門は後者に構造的に盲目([[feedback_registered_only_gates_miss_unregistered]])。
#
# 走らないことが正しい例もある —— 利用者自身の写真や校正板の角点が要るもの。
# それは**理由つきで名指し**する。名指しの無いものが 1 本でも落ちたら赤。
# 「ファイルが無いから仕方ない」を既定にすると、呼び方の誤りがそこに紛れる。
NEEDS_USER_INPUT = {
    "camera-intrinsics-calibration": "校正板を撮った各視点の角点 pts_view0..3",
    "estimate-lens-distortion": "補正したい実写画像 img",
    "fix-text-in-images": "report_figure.png",
    "golden-compare": "golden.png",
    #: ★2026-09-25: `io` は例のなかで `fs.open_driver("io-memory")` から開く
    #:   ようにしたので、免除の理由は**ロット画像だけ**に縮んだ。
    "inspection-workflow": "ロット画像の入った lot_0001/",
    "lens-distortion-correction": "wide_angle.png",
    "one-stroke-drawing": "photo.png",
    "polarization-imaging": "polarcam_frame.npy",
    "raw-to-display-isp": "frame_rggb.npy",
    "xlsx-report": "part.png",
}

_PY_BLOCK = re.compile(r"```python\n(.*?)```", re.S)


def _capability_samples():
    out = []
    for cap in CAP.load_all():
        src = io.open(cap["_path"], encoding="utf-8").read()
        for i, code in enumerate(_PY_BLOCK.findall(src)):
            out.append((cap["id"], i, code))
    return out


def _missing_optional_dependency(exc):
    """例が ImportError で落ち、その原因の任意の依存がこの環境に本当に無いなら、その名前を返す。

    fullseye の optional 依存は ``ImportError("<機能> needs <module> — install with: ...")`` の形で
    落ちる。メッセージの名前を ``importlib.util.find_spec`` で確かめ、入っているのに落ちたもの
    (= 呼び方の誤り)は None を返して赤にする。
    """
    if not isinstance(exc, ImportError):
        return None
    m = re.search(r"needs ([A-Za-z_][A-Za-z0-9_]*)", str(exc))
    name = m.group(1) if m else getattr(exc, "name", None)
    if not name:
        return None
    try:
        present = importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        present = False
    return None if present else name


def test_every_capability_sample_actually_runs(tmp_path, monkeypatch):
    """能力ノートの python ブロックを全部実行する。"""
    monkeypatch.chdir(tmp_path)          # 書き出す例があっても repo を汚さない
    monkeypatch.setenv("FULLSEYE_VIEW_OFFSCREEN", "1")
    with wave.open("recording.wav", "wb") as wav:      # the recording that the sound note opens / 音のノートが開く録音
        wav.setparams((2, 2, 8000, 0, "NONE", ""))
        wav.writeframes((np.sin(np.arange(48000) / 3) * 9000).astype("<i2").tobytes())
    samples = _capability_samples()
    assert len(samples) >= 30, "能力ノートの例が極端に少ない: %d" % len(samples)

    broke, ran, optional_missing = [], 0, []
    for cap_id, i, code in samples:
        try:
            exec(compile(code, "%s[%d]" % (cap_id, i), "exec"),
                 {"__name__": "__capability_sample__"})
            ran += 1
        except Exception as exc:                                    # noqa: BLE001
            if cap_id in NEEDS_USER_INPUT:
                continue                 # 名指し済み: 利用者の入力が要る例
            missing = _missing_optional_dependency(exc)
            if missing is not None:
                # 任意の依存(extras)がこの環境に**本当に無い**ときだけ数え分ける(2026-10-26 の
                # nightly shuffle は openpyxl 無しで inspection-fixture が落ちた)。入っている環境では必ず走る。
                optional_missing.append((cap_id, i, missing))
                continue
            broke.append((cap_id, i, "%s: %s" % (type(exc).__name__, exc)[:120]))
    assert not broke, (
        "能力ノートのコード例が走らない(名指しされていない): %s" % broke[:6])
    assert ran + len(optional_missing) >= len(samples) - len(NEEDS_USER_INPUT), (
        "走った例が想定より少ない: %d / %d(任意の依存が無く飛ばした %d)" % (ran, len(samples), len(optional_missing)))


def test_the_needs_user_input_list_has_no_dead_entries():
    """名指しの一覧に、もう落ちない能力が残っていないこと(免除は縮める側)。"""
    ids = {cap["id"] for cap in CAP.load_all()}
    ghosts = sorted(set(NEEDS_USER_INPUT) - ids)
    assert not ghosts, "存在しない能力を免除している: %s" % ghosts


# --------------------------------------------------------------------------- #
# 用途 → op 連鎖のレシピ欄(2026-09-15、2026-10-15 に移植)
# --------------------------------------------------------------------------- #
def test_every_capability_has_a_type_checked_pipeline():
    """★`pipeline` の op が全部索引に在り、**型が前段から後段へ繋がる**こと。

    「ノート単体は正確だが用途から op へ辿る地図が無い」(Codex / Copilot が一致)
    への答えがこの欄で、繋がらない連鎖を載せたら地図が嘘になる。同一視は
    `gen_capabilities_index.SORT_ALIASES` の 4 組だけ(緩めるなら理由を書く)。
    """
    caps = CAP.load_all()
    errs = CAP.all_pipeline_errors(caps)
    assert not errs, "型が繋がらない / 索引に無い op を pipeline に書いている:\n  " + "\n  ".join(errs)
    assert len(CAP.SORT_ALIASES) == 4, "同一視の組を増やすなら gen_capabilities_index の注記を更新すること"


def test_every_capability_pipeline_and_alternatives_exist_in_all_four_tiers():
    """pipeline / alternatives の op も、`ops` と同じ 4 層の実在検査を通ること。"""
    bad = []
    for cap in CAP.load_all():
        for key in ("pipeline", "alternatives"):
            for op in cap[key]:
                if not _op_exists(op):
                    bad.append((cap["id"], key, op))
    assert not bad, "実在しない op: %s" % bad[:8]


def test_every_capability_states_limits_and_calibration():
    """limits / calibration は 1 行の欄と本文の節の**両方**に在ること(「動く」と
    「その条件で測れる」は別。実寸校正が不要ならその理由を書く)。"""
    bad = []
    for cap in CAP.load_all():
        if cap["id"] in CAP.NO_RECIPE_YET:
            continue                     # 名指しの免除(下の門が縮むことを見る)
        if len(cap["limits"]) < 20 or len(cap["calibration"]) < 12:
            bad.append((cap["id"], "欄が短い"))
        for sec in ("## 推奨パイプライン", "## 代替", "## 限界", "## 実寸校正"):
            if sec not in cap["_body"]:
                bad.append((cap["id"], sec))
        chain = " → ".join("`%s`" % o for o in cap["pipeline"])
        if chain not in cap["_body"]:
            bad.append((cap["id"], "本文の推奨パイプラインが frontmatter の pipeline と一致しない"))
    assert not bad, bad


def test_the_capability_count_did_not_shrink():
    """一致の門は空を通す —— 中身の量を別に数える(2026-09-15 実測 24 件、2026-10-15 は能力 56 件の
    うちレシピ欄つき 24 件)。"""
    caps = CAP.load_all()
    assert len(caps) >= 56
    with_recipe = [c for c in caps if c["pipeline"]]
    assert len(with_recipe) >= 24, len(with_recipe)


def test_the_no_recipe_yet_list_only_names_real_capabilities_without_a_recipe():
    """★レシピ欄は 9/15 の 24 件に付けた。その後に足された能力 32 件は欄が無いまま移植した
    (2026-10-15)。それを**理由つきで名指し**して、黙った穴にしない。免除は縮める側 ——
    欄を埋めたら一覧から消す(消し忘れは load_all が落とす)、存在しない id を残さない。"""
    ids = {c["id"] for c in CAP.load_all()}
    ghosts = sorted(set(CAP.NO_RECIPE_YET) - ids)
    assert not ghosts, "存在しない能力を免除している: %s" % ghosts
    assert all(len(r) >= 10 for r in CAP.NO_RECIPE_YET.values()), "免除には理由を書く"


def test_the_rag_guide_and_the_op_index_point_at_the_capabilities_first():
    """★AI が「入口は 3 つ」と誤認した原因: `AI_RAG_GUIDE.md` にも `docs/ops/INDEX.md` にも
    用途索引(CAPABILITIES)と op 探索 API への導線が無かった。7 言語すべてで、
    先頭 60 行以内に CAPABILITIES が現れ、探索 API 5 本と CLI が本文に在ること。"""
    langs = ["", "en", "zh", "tw", "ko", "de", "hi"]
    for lang in langs:
        name = "AI_RAG_GUIDE.md" if not lang else "AI_RAG_GUIDE.%s.md" % lang
        text = io.open(os.path.join(ROOT, "docs", name), encoding="utf-8").read()
        head = "\n".join(text.split("\n")[:60])
        assert "CAPABILITIES" in head, "%s の先頭 60 行に CAPABILITIES への導線が無い" % name
        for api in ("op_find", "op_assist", "op_path", "op_producers", "op_accepts", "fullseye has"):
            assert api in text, "%s に %s への導線が無い" % (name, api)
        idx = "INDEX.md" if not lang else "INDEX.%s.md" % lang
        itext = io.open(os.path.join(ROOT, "docs", "ops", idx), encoding="utf-8").read()
        assert "CAPABILITIES" in itext, "docs/ops/%s に CAPABILITIES への導線が無い" % idx
