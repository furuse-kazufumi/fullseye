# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""移行表から Mermaid とヘルプの図を生成する。 / Generate the Mermaid file and help diagram from the name table."""
from collections import defaultdict
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START = "<!-- op-names-merge:start -->"
END = "<!-- op-names-merge:end -->"


def render():
    """版ごとに辺を並べる。 / Sort the edges within each version."""
    versions = defaultdict(list)
    table = ROOT / "fullseye/data/OP_NAME_UPGRADES.json"
    for row in json.loads(table.read_text(encoding="utf-8")):
        if row["status"] == "approved" and row["same_answer"] and not row.get("future"):
            versions[row["since"]].append("    {old} --> {keep}".format(**row))
    lines = ["flowchart LR"]
    for version in sorted(versions, key=lambda value: tuple(map(int, value.split(".")))):
        lines.extend((f"    %% {version}", *sorted(versions[version])))
    return "\n".join(lines) + "\n"


def main():
    diagram = render()
    docs = ROOT / "docs"
    page = docs / "OPERATOR_NAME_UPGRADES.md"
    text = page.read_text(encoding="utf-8")
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) >= text.index(END):
        raise ValueError("Expected one ordered pair of operator merge diagram markers in the help page")
    before = text.split(START, 1)[0]
    after = text.split(END, 1)[1]
    updated = f"{before}{START}\n\n```mermaid\n{diagram}```\n\n{END}{after}"
    (docs / "op_names_merge.mmd").write_text(diagram, encoding="utf-8", newline="\n")
    page.write_text(updated, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
