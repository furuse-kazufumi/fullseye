#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0.
"""Generate the post-ViEW PoC collection pages in Japanese and English."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from poc_collection import POST_DATA, VIEW_DATA, load, post_exhibits, validate_split  # noqa: E402
from poc_collection_pages import render_post_view_page, sync_pages  # noqa: E402

OUT = ROOT / "docs" / "pocs"


def main(argv=None) -> int:
    """Validate ownership before writing either language page."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="do not write; fail on stale pages")
    args = ap.parse_args(argv)
    view, post = load(VIEW_DATA), load(POST_DATA)
    bad = validate_split(view, post)
    if bad:
        print("PoC collection split failed:\n  " + "\n  ".join(bad), file=sys.stderr)
        return 1
    post["exhibits"] = post_exhibits(post)
    pages = {
        OUT / "index.md": render_post_view_page(post, "ja", depth=0),
        OUT / "en" / "index.md": render_post_view_page(post, "en", depth=1),
    }
    drift = sync_pages(pages, check=args.check, root=ROOT)
    if args.check and drift:
        print("generated post-ViEW pages are stale: %s" % ", ".join(drift), file=sys.stderr)
        return 1
    print("ok: post-ViEW pages current" if args.check else "wrote post-ViEW pages: %s" % ", ".join(drift))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
