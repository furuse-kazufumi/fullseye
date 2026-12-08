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
    parser.add_argument("--sbom-output", type=Path)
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
    if args.sbom_output is not None:
        metadata = json.loads(raw)
        package_by_id = {package["id"]: package for package in packages}
        root_id = metadata["resolve"]["root"]
        root = package_by_id[root_id]
        components = []
        for package in sorted(packages, key=lambda item: (item["name"], item["version"])):
            component = {
                "type": "library",
                "bom-ref": "pkg:cargo/%s@%s" % (package["name"], package["version"]),
                "name": package["name"],
                "version": package["version"],
                "purl": "pkg:cargo/%s@%s" % (package["name"], package["version"]),
            }
            if package.get("license"):
                component["licenses"] = [{"license": {"id": package["license"]}}]
            components.append(component)
        dependencies = []
        for entry in sorted(metadata["resolve"]["nodes"], key=lambda item: item["id"]):
            package = package_by_id[entry["id"]]
            dependencies.append({
                "ref": "pkg:cargo/%s@%s" % (package["name"], package["version"]),
                "dependsOn": sorted(
                    "pkg:cargo/%s@%s" % (package_by_id[dependency_id]["name"], package_by_id[dependency_id]["version"])
                    for dependency_id in entry.get("dependencies", [])
                    if dependency_id in package_by_id
                ),
            })
        sbom = {
            "bomFormat": "CycloneDX",
            "specVersion": "1.6",
            "version": 1,
            "metadata": {
                "component": {
                    "type": "library",
                    "bom-ref": "pkg:cargo/%s@%s" % (root["name"], root["version"]),
                    "name": root["name"],
                    "version": root["version"],
                    "purl": "pkg:cargo/%s@%s" % (root["name"], root["version"]),
                },
            },
            "components": components,
            "dependencies": dependencies,
        }
        args.sbom_output.parent.mkdir(parents=True, exist_ok=True)
        args.sbom_output.write_text(json.dumps(sbom, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
