"""Gate the checkout against the last public release. / 最後の公開版を基準に候補版を検査する。"""
import os
from pathlib import Path
import subprocess
import sys

from conftest import requires_full_registry
from tools import release_diff

ROOT = Path(__file__).resolve().parents[1]


def test_public_release_surface():
    requires_full_registry()
    result = subprocess.run(
        [sys.executable, "tools/release_diff.py", "--source", ".", "--against",
         "tools/release_baseline.json", "--allow", "tools/release_diff_allow.json"],
        cwd=ROOT, env=dict(os.environ, PYTHONPATH=str(ROOT), CUDA_VISIBLE_DEVICES="-1"),
        capture_output=True, text=True, encoding="utf-8", timeout=55,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "0 unexplained, 0 inventory errors" in result.stdout


def test_the_allowed_search_losses_cover_one_query_and_two_names(monkeypatch, capsys):
    """許しの 2 行は、その問い・その名前だけに効く。 / The two allowed lines excuse nothing else."""
    query, merged = "binarize an image with an automatic threshold", ["auto_threshold", "bin_threshold"]
    allow = release_diff._read_json(ROOT / "tools/release_diff_allow.json")
    assert sorted(k for k in allow if any(n in k for n in merged)) == [f'Search "{query}" top 3 removed: {n}' for n in merged]

    def unexplained(changes):
        new = release_diff._read_json(ROOT / "tools/release_baseline.json")
        for where, hits in changes.items():
            new["search"][where] = hits
        monkeypatch.setattr(release_diff, "_snapshot", lambda source: new)
        code = release_diff.main(["--against", str(ROOT / "tools/release_baseline.json"),
                                  "--allow", str(ROOT / "tools/release_diff_allow.json")])
        out = capsys.readouterr().out
        return code, [line.strip() for line in out.splitlines() if line.strip().startswith("FAIL")]

    old = release_diff._read_json(ROOT / "tools/release_baseline.json")["search"]
    assert set(merged) <= set(old[query])
    kept = [n for n in old[query] if n not in merged]
    assert unexplained({query: ["otsu", *kept]}) == (0, [])
    lost = [f'FAIL Search "{query}" top 3 removed: {n}' for n in merged]
    assert unexplained({query: kept}) == (1, lost)                                                                  # otsu も消えた
    assert unexplained({query: ["otsu"]}) == (1, [f'FAIL Search "{query}" top 3 removed: {n}' for n in kept])      # 別の op
    other = next(q for q in sorted(old) if q != query and old[q])
    code, lines = unexplained({other: old[other][1:]})                                                              # 別の問い
    assert code == 1 and lines == [f'FAIL Search {release_diff._json(other)} top 3 removed: {old[other][0]}']


def test_release_diff_reports_losses_and_additions(tmp_path, monkeypatch, capsys):
    old = release_diff._read_json(ROOT / "tools/release_baseline.json")
    new = release_diff._read_json(ROOT / "tools/release_baseline.json")
    old_api, new_api = "apply", "example_added_api"
    new["api"].remove(old_api)
    new["api"].append(new_api)
    new["mcp"]["median"] = "unsafe parameter: byte_source"
    next(p for p in new["operators"]["median"] if p[0] == "a")[2] = 0.75
    query = "edge detection"
    old_result = new["search"][query].pop()
    new["search"][query].insert(0, "example_added_result")

    losses, additions = release_diff._compare(old, new)
    assert losses == {
        "API name removed: apply": "",
        "MCP operator became unusable: median": "unsafe parameter: byte_source",
        "Operator median parameter default changed: a 0.5 -> 0.75": "",
        f'Search "edge detection" top 3 removed: {old_result}': "",
    }
    assert additions == [f"API name added: {new_api}", 'Search "edge detection" top 3 added: example_added_result']

    monkeypatch.setattr(release_diff, "_snapshot", lambda source: new)
    args = ["--against", str(ROOT / "tools/release_baseline.json")]
    assert release_diff.main(args) == 1
    assert "4 unexplained" in capsys.readouterr().out
    allow = tmp_path / "allow.json"
    allow.write_text(release_diff._json(dict.fromkeys(losses, "Reviewed in the test fixture")), encoding="utf-8")
    assert release_diff.main([*args, "--allow", str(allow)]) == 0
    assert "0 unexplained" in capsys.readouterr().out

    new["operators"] = {"median": new["operators"]["median"]}
    new["recipes"] = []
    assert release_diff._sanity(new, old) == [
        f"operator inventory shrank from {len(old['operators'])} to 1",
        "MCP recipe inventory is empty",
    ]
    assert release_diff.main([*args, "--allow", str(allow)]) == 1
