"""CLI の案内と配布索引の回帰 / Regression tests for CLI guidance and the shipped index."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

from fullseye import first_run, rag_setup


ROOT = Path(__file__).resolve().parents[1]


def test_checkout_coverage_names_the_scraper(tmp_path, monkeypatch, capsys):
    import honest_summary

    monkeypatch.setattr(honest_summary, "HERE", str(tmp_path))
    assert honest_summary.main() == 0
    output = capsys.readouterr().out
    for expected in ("data/halcon_operators.json", "halcon_scrape.py", "network",
                     "fullseye ops", "fullseye has", "fullseye doctor"):
        assert expected in output
    assert "run coverage from a repository checkout" not in output


def test_guide_warns_before_printing_the_refused_mcp_config(tmp_path):
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONUTF8="1")
    guide = subprocess.run([sys.executable, "-m", "fullseye", "guide", "--mcp-config", "generic"],
                           cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8",
                           timeout=30, check=True)
    config = json.loads(guide.stdout)
    server = subprocess.run([config["command"], *config["args"], "--help"], cwd=tmp_path,
                            env=env, capture_output=True, text=True, encoding="utf-8", timeout=30)
    # CI の editable install も処理する / Also cover CI with this checkout installed.
    if server.returncode:
        assert "refusing to start fullseye MCP" in server.stderr
        assert "refusing to start fullseye MCP" in guide.stderr
        assert "pip install -e ." in guide.stderr
    else:
        assert guide.stderr == ""


@pytest.mark.parametrize("installed", [True, False])
def test_guide_always_prints_the_same_json(monkeypatch, capsys, installed):
    import argparse
    import fullseye

    roots = {os.path.normcase(str(ROOT / "fullseye"))} if installed else set()
    monkeypatch.setattr(fullseye, "_distribution_package_roots", lambda: roots)
    args = argparse.Namespace(mcp_config="generic")
    assert first_run.show(args) == 0
    output = capsys.readouterr()
    if installed:
        assert output.err == ""
    else:
        assert "refusing to start fullseye MCP" in output.err
        assert "pip install -e ." in output.err
    entry = {"command": str(Path(sys.executable).absolute()), "args": ["-P", "-m", "fullseye.mcp"]}
    assert output.out == json.dumps(entry, indent=2) + "\n"


def test_readme_and_rag_search_report_the_same_operator_count(capsys):
    index = json.loads((ROOT / "docs/OP_INDEX.json").read_text(encoding="utf-8"))
    search_index = json.loads((ROOT / "fullseye/data/OP_SEARCH.json").read_text(encoding="utf-8"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    names = {row["name"] for row in index["ops"]}
    assert names == {row["n"] for row in search_index["ops"]}
    assert rag_setup.main(["search", "gaussian", "--lang", "en", "-k", "1"]) == 0
    text = capsys.readouterr().out
    headline = re.search(r"\*\*([\d,]+) typed operators\*\*", readme).group(1)
    intro = re.search(r"the operator index \(([\d,]+)\s+operators", readme).group(1)
    count = re.search(r"\(index (\d+) ops,", text).group(1)
    assert int(count) == len(names) == index["n_ops"] == search_index["n_ops"]
    assert int(headline.replace(",", "")) == int(intro.replace(",", "")) == int(count)
