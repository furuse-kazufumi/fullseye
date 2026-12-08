"""Create a native dependency license report from cargo metadata. / cargo metadata からライセンス表を作る。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess


def main() -> None:
    """Write package names, versions, and licenses reported by Cargo. / Cargo の報告を Markdown にする。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest-path", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raw = subprocess.check_output(
        ["cargo", "metadata", "--format-version", "1", "--locked", "--manifest-path",
         str(args.manifest_path)],
        text=True,
    )
    packages = json.loads(raw)["packages"]
    rows = sorted((str(p["name"]), str(p["version"]), str(p.get("license") or "UNKNOWN"))
                  for p in packages)
    lines = ["# Native dependency licenses", "", "Generated from `cargo metadata --locked`.", "",
             "| Crate | Version | License |", "|---|---:|---|"]
    lines.extend("| %s | %s | %s |" % row for row in rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
