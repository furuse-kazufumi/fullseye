# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0.
"""Shared multilingual page plumbing for the two PoC collections.

The ViEW generator and the post-ViEW generator use the same byte-stable file
synchronisation helper.  The post-ViEW page renderer is intentionally small because
its ledger contains only collection entries, while the ViEW page has its historic
paper, viewer, video, and ask sections.
"""
from __future__ import annotations

import html
import json
from pathlib import Path


def sync_pages(pages: dict[Path, str], *, check: bool = False, root: Path | None = None) -> list[str]:
    """Synchronise generated pages and return repo-relative paths that would change."""
    root = root or Path(__file__).resolve().parents[1]
    drift: list[str] = []
    for path, text in pages.items():
        old = path.read_text(encoding="utf-8") if path.is_file() else None
        if old != text:
            drift.append(path.relative_to(root).as_posix())
        if not check:                                            # the same text too: tools/regen_all.py takes the write for the proof of the run
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
    return drift


def _front_matter(title: str, description: str, lang: str) -> list[str]:
    """Build the common Jekyll metadata block."""
    return ["---", "layout: default", "title: %s" % json.dumps(title, ensure_ascii=False),
            "description: %s" % json.dumps(description, ensure_ascii=False),
            "lang: %s" % lang, "---", ""]


def render_post_view_page(data: dict, lang: str, *, depth: int = 0) -> str:
    """Render one post-ViEW collection page from the shared two-language ledger.

    ``depth`` is the number of URL path components between the page and ``docs/``;
    it keeps asset links correct for ``docs/pocs/index.md`` and ``docs/pocs/en/index.md``.
    """
    if lang not in data["langs"]:
        raise ValueError("post-ViEW ledger has no language: %s" % lang)
    title = data["title"][lang]
    description = data["description"][lang]
    lines = _front_matter(title, description, lang)
    lines += ["# " + title, "", data["intro"][lang], ""]
    rows = data["exhibits"]
    if not rows:
        lines += [data["empty"][lang], ""]
        return "\n".join(lines)
    by_category: dict[str, list[dict]] = {}
    for row in rows:
        by_category.setdefault(row["category"], []).append(row)
    docs_up = "../" * (depth + 1)
    for category, entries in by_category.items():
        lines += ["## " + category, ""]
        for row in entries:
            label = html.escape(row["title"][lang])
            source = row.get("source_url") or (
                "https://github.com/furuse-kazufumi/fullseye/blob/master/examples/%s.py" % row["id"])
            lines += ['<a id="%s"></a>' % html.escape(row["id"], quote=True), "",
                      "### %s" % label, "", row["summary"][lang], "",
                      "- [`%s`](%s)" % (row["id"], source)]
            if row.get("media_path"):
                media = docs_up + row["media_path"]
                lines.append("- [Figure](%s)" % media)
            lines.append("")
    return "\n".join(lines)
