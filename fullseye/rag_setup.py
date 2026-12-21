"""Install the Fullseye operator corpus as a Claude Code RAG skill (fullseye-rag).

Claude Code 向け RAG セットアップ(``fullseye-rag`` console script)。
同梱スキル(fullseye-ops)をユーザーの Claude Code スキルディレクトリへコピーし、
SKILL.md の ``FULLSEYE_REPO =`` 行をコーパスの実在パスに固定する。2 モード:

- **checkout モード**(git clone / ``pip install -e .``): リポジトリの
  ``docs/ops``(op ごとのノート。枚数は ``docs/ops/INDEX.md`` が数える)がフルコーパス。
- **wheel モード**(PyPI からの ``pip install fullseye``): インストール済み
  パッケージ内の ``OP_CATALOG.md``(AI 向け全 op カタログ)+ ``studio_assets``
  の help がコーパス。フルの per-op ノートはリポジトリ clone で得られる旨を
  スキルに明記する。

fail-closed: どちらのモードでもコーパス実体が見つからなければインストールを拒否。
ユーザーの既存環境(QSettings / 他のスキル)には触れない。

使い方::

    fullseye-rag                # インストール(再実行=更新)
    fullseye-rag --uninstall    # 退避してから削除
    fullseye-rag --target DIR   # テスト/別環境用
    fullseye-rag search "ノイズ除去"   # 意味で op を引く(ja/en/zh/tw/ko/de/hi、fullseye.opsearch)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parent           # installed (or checkout) fullseye package
SKILL_NAME = "fullseye-ops"
# install() が置く目印。``fullseye setup --uninstall`` は、既定の置き場の外にある skill を、この目印があるときだけ消す
# (台帳が書き換えられても、同名の別のフォルダを丸ごと消さない)。
MARKER_NAME = ".fullseye-installed"
MANIFEST_NAME = "RAG_MANIFEST.json"
_REPO_LINE = re.compile(r"^FULLSEYE_REPO = .*$", re.MULTILINE)

# wheel は 3,000 超の source note でなく小さな検索索引を同梱し、checkout は下の
# corpus 全体を持つ。manifest はこの境界を人と Claude skill に見える形で残す。
# The wheel deliberately carries compact retrieval indexes, not the 3,000+ source
# notes. A checkout carries every source corpus below; the manifest makes this boundary inspectable.
_WHEEL_INDEXES = (
    "OP_CATALOG.md", "SENSOR_PLAYBOOK.md", "data/OP_INDEX.json", "data/OP_NOTES.json",
    "data/OP_SEARCH.json", "data/OP_CARDS.json", "data/OP_PROBE.json", "data/SPEED_RULES.json", "data/RECIPE_INDEX.json",
    "data/OP_GRAPH.json", "data/OP_FAMILIES.json", "data/OP_SHAPES.json",
    "data/SYSTEM_PARAMS.json", "data/TUNING_CARDS.json", "data/DEVICE_RULES.json",
    "data/GPU_ACCEL_USE.json", "data/GPU_NATIVE.json", "data/MCP_INPUT_INDEPENDENT.json",
)
_REPO_CORPORA = (
    ("operator notes and family guides", "docs/ops"),
    ("capability recipes", "docs/capabilities"),
    ("machine-readable operator index", "docs/OP_INDEX.json"),
    ("worked examples", "examples"), ("3-D worked examples", "examples_3d"),
    ("exhibits", "docs/articles/exhibits"), ("literature", "docs/literature"),
)


class SkillLinkError(RuntimeError):
    """RAG skill の置き先が symlink/junction なので導入を拒否した。"""


def find_repo() -> Path | None:
    """checkout(または editable install)ならリポジトリ root、wheel なら None。"""
    cand = PKG.parent
    if ((cand / "docs" / "ops" / "INDEX.md").is_file()
            and (cand / "skills" / SKILL_NAME / "SKILL.md").is_file()):
        return cand
    return None


def default_target() -> Path:
    return Path.home() / ".claude" / "skills"


def _skill_source(repo: Path | None) -> Path:
    if repo is not None:
        src = repo / "skills" / SKILL_NAME
        if not (src / "SKILL.md").is_file():
            raise SystemExit(f"skill source not found: {src / 'SKILL.md'} (broken checkout?)")
        return src
    tmpl = PKG / "skill_template"
    if not (tmpl / "SKILL.md").is_file():
        raise SystemExit(f"skill template not shipped: {tmpl / 'SKILL.md'} (broken install)")
    return tmpl


def _pin_line(repo: Path | None) -> str:
    if repo is not None:
        if not (repo / "docs" / "ops" / "INDEX.md").is_file():
            raise SystemExit(
                f"op corpus not found: {repo / 'docs' / 'ops' / 'INDEX.md'} — "
                "run from a full repo checkout (the corpus is repo content)")
        return "FULLSEYE_REPO = %s" % repo.as_posix()
    if not (PKG / "OP_CATALOG.md").is_file():
        raise SystemExit(
            f"catalog not found: {PKG / 'OP_CATALOG.md'} (broken install) — "
            "reinstall fullseye, or clone the repo for the full corpus")
    return ("FULLSEYE_REPO = %s  (pip install: catalog = OP_CATALOG.md here; "
            "full per-op notes = clone the GitHub repo)" % PKG.as_posix())


def _entry(root: Path, title: str, rel: str) -> dict:
    """RAG 部品を実パス・ファイル数で棚卸しする / inventory components with paths and file counts."""
    path = root / rel
    if not path.exists():
        return {"name": title, "path": rel, "installed": False, "files": 0}
    if path.is_dir():
        files = sum(1 for p in path.rglob("*") if p.is_file())
    else:
        files = 1
    return {"name": title, "path": path.as_posix(), "installed": True, "files": files}


def inventory(repo: Path | None) -> dict:
    """skill が読める同梱物を返す / make the checkout-versus-wheel corpus boundary explicit."""
    if repo is not None:
        components = [_entry(repo, title, rel) for title, rel in _REPO_CORPORA]
        components += [_entry(PKG, "wheel retrieval index: " + rel, rel) for rel in _WHEEL_INDEXES]
        mode, root = "checkout", repo
    else:
        components = [_entry(PKG, "wheel retrieval index: " + rel, rel) for rel in _WHEEL_INDEXES]
        # ``examples`` is packaged; it is useful RAG evidence even in wheel mode.
        components += [_entry(PKG.parent, "packaged examples", "examples"),
                       _entry(PKG.parent, "Studio operator help", "studio_assets")]
        mode, root = "wheel", PKG
    return {"schema": 1, "mode": mode, "root": root.as_posix(), "components": components}


def _backup_existing(dest: Path) -> Path | None:
    """既存スキルをタイムスタンプ付きで退避し、退避先を返す(無ければ None)。

    再インストール(=更新)がユーザーの手編集を黙って消さないための関門。
    同一秒内の連続実行でも衝突しないよう、既存ならカウンタを足す。
    Back up an existing skill dir before overwrite so a reinstall never
    silently destroys the user's hand edits; collision-safe within a second."""
    if not dest.is_dir():
        return None
    import datetime
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = dest.with_name(f"{dest.name}.bak-{stamp}")
    n = 1
    while backup.exists():
        backup = dest.with_name(f"{dest.name}.bak-{stamp}-{n}")
        n += 1
    shutil.copytree(dest, backup)
    return backup


def install(target_dir: Path, repo: Path | None = None, _auto_repo: bool = True,
            backup: bool = True) -> Path:
    """スキルをコピーし FULLSEYE_REPO 行を固定して dest を返す(fail-closed)。

    既定で、既存インストールがあれば上書き前にバックアップを残す
    (``backup=False`` は呼び出し側が独自にバックアップ済みの場合のみ)。"""
    if repo is None and _auto_repo:
        repo = find_repo()
    src_dir = _skill_source(repo)
    pinned = _pin_line(repo)
    dest = target_dir / SKILL_NAME
    if _is_install_link(dest):
        raise SkillLinkError(
            "RAG skill destination is a link to %s; remove the link or choose a different "
            "--target" % os.path.realpath(dest))
    dest_was_absent = not os.path.lexists(dest)
    if backup:
        saved = _backup_existing(dest)
        if saved is not None:
            print("existing skill backed up to: %s" % saved)
    else:
        saved = None
    from defs_io import write_output

    def _cleanup_new_destination() -> None:
        if dest_was_absent:
            try:
                shutil.rmtree(dest)
            except OSError:
                pass

    try:
        dest.mkdir(parents=True, exist_ok=True)
        for src in src_dir.rglob("*"):
            rel = src.relative_to(src_dir)
            if src.is_dir():
                (dest / rel).mkdir(parents=True, exist_ok=True)
                continue
            target = dest / rel
            if src.name == "SKILL.md":
                text = src.read_text(encoding="utf-8")
                text, n = _REPO_LINE.subn(pinned, text, count=1)
                if n != 1:
                    raise SystemExit("SKILL.md has no 'FULLSEYE_REPO =' line to pin (template drift)")
                write_output(target, lambda temporary: Path(temporary).write_text(
                    text, encoding="utf-8", newline="\n"))
            else:
                write_output(target, lambda temporary, source=src: shutil.copy2(source, temporary))
        # The marker is deliberately last: its presence means the whole install completed.
        write_output(dest / MANIFEST_NAME, lambda temporary: Path(temporary).write_text(
            json.dumps(inventory(repo), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"))
        write_output(dest / MARKER_NAME, lambda temporary: Path(temporary).write_text(
            "installed by fullseye-rag; fullseye setup --uninstall may remove this folder\n",
            encoding="utf-8"))
    except Exception as exc:
        _cleanup_new_destination()
        if saved is not None:
            print("RAG skill install failed after backing up the previous version to %s: %s; "
                  "run fullseye-rag again to retry" % (saved, exc), file=sys.stderr)
        raise
    except SystemExit as exc:
        _cleanup_new_destination()
        if saved is not None:
            print("RAG skill install failed after backing up the previous version to %s: %s; "
                  "run fullseye-rag again to retry" % (saved, exc), file=sys.stderr)
        raise
    return dest


def is_link(p: Path) -> bool:
    """シンボリックリンクか、Windows のジャンクション(再解析ポイント)か。

    Python 3.11 の ``Path.is_symlink()`` はジャンクションで False を返す(3.12 の ``is_junction`` が追加された理由)。
    ``st_file_attributes`` の FILE_ATTRIBUTE_REPARSE_POINT(0x400)で見る。"""
    if p.is_symlink():
        return True
    try:
        return bool(os.lstat(p).st_file_attributes & 0x400)        # Windows だけにある属性
    except (OSError, AttributeError):
        return False


def _is_install_link(p: Path) -> bool:
    """導入先自身の symlink/junction だけを検出する(祖先は辿ってよい)。"""
    if p.is_symlink():
        return True
    try:
        st = os.lstat(p)
    except (OSError, AttributeError):
        return False
    return getattr(st, "st_reparse_tag", None) in (0xA0000003, 0xA000000C)


def remove_link(p: Path) -> None:
    """リンク / ジャンクションそのものだけを外す(指す先の中身は消さない)。"""
    try:
        os.rmdir(p)                     # Windows のジャンクション・ディレクトリのシンボリックリンク
    except OSError:
        os.unlink(p)                    # POSIX のシンボリックリンク


def skill_edited(dest: Path) -> bool:
    """インストールしたスキルが、同梱の原本から手で変えられているか(FULLSEYE_REPO の行は見ない)。

    **判定できないときは True(編集済み = 残す・確認に倒す)**。次のどれかなら True:
    同梱の原本が見つからない / SKILL.md が読めない・原本と違う / フォルダに、原本に無いファイルがある
    (利用者が足した my_notes.md など。``fullseye-rag`` が置く目印だけは除く)。
    直接の ``fullseye-rag --uninstall`` は編集済みなら skills フォルダの外へ退避してから消す。
    ``fullseye setup --uninstall`` は編集済みの skill を既定(``--yes`` を含む)で残す。
    リンク(ジャンクション)は外すだけなので False。"""
    if is_link(dest):
        return False
    cur = dest / "SKILL.md"
    if not cur.is_file():
        return True                     # SKILL.md が無い(壊れた・別物)= 判定できない
    try:
        src_dir = _skill_source(find_repo())
        text = cur.read_text(encoding="utf-8")
        orig = (src_dir / "SKILL.md").read_text(encoding="utf-8")
        shipped = {p.relative_to(src_dir).as_posix() for p in src_dir.rglob("*") if p.is_file()}
        present = {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}
    except (OSError, SystemExit, ValueError):
        return True                     # 原本が見つからない等: 判定できない → 編集済み扱い
    norm = lambda s: _REPO_LINE.sub("FULLSEYE_REPO = <pinned>", s.replace("\r\n", "\n"), count=1)    # noqa: E731
    if norm(text) != norm(orig):
        return True
    return bool(present - shipped - {MARKER_NAME, MANIFEST_NAME})


def uninstall(target_dir: Path) -> bool:
    dest = target_dir / SKILL_NAME
    if is_link(dest):                   # リンク(ジャンクション)なら中身ではなくリンクだけを外す
        remove_link(dest)
        return True
    if dest.is_dir():
        shutil.rmtree(dest)
        return True
    return False


def _backup_for_cli_uninstall(dest: Path, target_dir: Path) -> Path:
    """編集済み skill を skills フォルダの外へ、リンクを辿らず退避する。"""
    import datetime
    root = target_dir.parent / "fullseye-skill-backups"
    root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = root / f"{SKILL_NAME}-{stamp}"
    n = 1
    while backup.exists():
        backup = root / f"{SKILL_NAME}-{stamp}-{n}"
        n += 1
    shutil.copytree(dest, backup, symlinks=True)
    return backup


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["search"]:
        from fullseye.opsearch import main as _search_main
        return _search_main(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 epilog='search: fullseye-rag search "<what you want to do>" [-k N] [--lang ja|en|zh|tw|ko|de|hi]')
    ap.add_argument("--uninstall", action="store_true",
                    help="remove the installed skill (back up edited content outside the skills folder first)")
    ap.add_argument("--target", type=Path, default=None,
                    help="skill directory (default: ~/.claude/skills)")
    args = ap.parse_args(argv)
    target = args.target if args.target is not None else default_target()
    if args.uninstall:
        dest = target / SKILL_NAME
        try:
            if is_link(dest):
                removed = uninstall(target)
            elif not dest.is_dir():
                removed = False
            elif skill_edited(dest):
                backup_path = _backup_for_cli_uninstall(dest, target)
                shutil.rmtree(dest)
                print("edited skill backed up to: %s" % backup_path)
                removed = True
            else:
                removed = uninstall(target)
        except Exception as exc:       # noqa: BLE001 — failed backup must leave the skill and ledger intact
            print("cannot uninstall %s: %s" % (dest, exc), file=sys.stderr)
            return 1
        if removed or not dest.exists():
            try:
                from fullseye import shortcuts as _sc
                _sc.ledger_forget("claude_skill", dest)
                _sc.ledger_gc()
            except Exception:       # noqa: BLE001
                pass
        print("removed: %s" % (target / SKILL_NAME) if removed
              else "not installed: %s" % (target / SKILL_NAME))
        return 0
    repo = find_repo()
    try:
        dest = install(target, repo=repo, _auto_repo=False)
    except SkillLinkError as exc:
        print("fullseye-rag: %s" % exc, file=sys.stderr)
        return 2
    print("installed Claude Code RAG skill: %s" % dest)
    try:        # 後で `fullseye setup --uninstall` が「作った物だけ」を消せるよう台帳に書く
        from fullseye import shortcuts as _sc
        _sc.ledger_record("claude_skill", dest)
    except Exception:       # noqa: BLE001 — 台帳が書けなくても登録自体は成功させる
        pass
    if repo is not None:
        print("corpus pinned to: %s (full per-op notes)" % (repo / "docs" / "ops"))
    else:
        print("corpus pinned to: %s (pip install — OP_CATALOG.md; "
              "clone the repo for the full per-op notes)" % PKG)
    manifest = json.loads((dest / MANIFEST_NAME).read_text(encoding="utf-8"))
    available = sum(1 for x in manifest["components"] if x["installed"])
    print("RAG inventory: %d/%d components installed (%s) — %s" %
          (available, len(manifest["components"]), manifest["mode"], dest / MANIFEST_NAME))
    print("next: open Claude Code anywhere and ask an image-processing question — "
          "the 'fullseye-ops' skill routes it through the corpus")
    # setup と同じ組み立て(user スコープ・絶対パス・引用符)/ the same commands `fullseye setup` shows (F2)
    try:
        from fullseye.setup_cmd import claude_register_commands
        register = claude_register_commands()
    except Exception:       # noqa: BLE001 -- the skill is installed; only the hint falls back
        register = ["fullseye setup"]
    print("register MCP: %s   (or run `fullseye setup`)" % register[0] if register[0] != "fullseye setup"
          else "register MCP: fullseye setup")
    for command in register[1:]:
        print("alternative: %s" % command)
    print('try:  fullseye-rag search "remove noise"   (any of ja/en/zh/tw/ko/de/hi)')
    return 0


if __name__ == "__main__":
    sys.exit(main())
