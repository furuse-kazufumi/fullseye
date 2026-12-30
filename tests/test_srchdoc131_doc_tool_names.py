"""SRCHDOC-131: the shipped AI-facing texts must name only tools that exist.

1.3.0 / 1.3.1 shipped a SKILL.md that recommended ``fullseye_plan_chain`` although the
server had already removed it from ``TOOLS`` (server.py pops it as an internal tool).
An AI that follows the skill calls a tool that does not exist. These tests read the
texts an AI is given (the two bundled SKILL.md copies and ``fullseye/llms.txt``) and
check every ``fullseye_*`` tool name against the full profile, with a lower bound on
the number of names so that an empty or unreadable file cannot pass.

They also pin the factual claims the 1.3.1 text fixes make (minimal-profile contents,
the language list of ``fullseye-rag search``), so the texts cannot drift from the code.
"""
from __future__ import annotations

import inspect
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SKILL_FILES = (REPO / "fullseye" / "skill_template" / "SKILL.md",
               REPO / "skills" / "fullseye-ops" / "SKILL.md")
LLMS_TXT = REPO / "fullseye" / "llms.txt"

# lower-case only: FULLSEYE_MCP_PROFILE and other environment variables are not tools.
_TOOL_RE = re.compile(r"(?<![A-Za-z0-9_])fullseye_[a-z0-9_]+")

# Lower bounds measured on 2026-12-20 (each SKILL.md names 10 distinct tools, llms.txt 24).
# They are floors, not exact counts: adding a tool name to a text must not break the test,
# but losing most of them (empty file, wrong path, regex broken) must.
MIN_SKILL_NAMES = 8
MIN_LLMS_NAMES = 18


def _tool_names(path: Path) -> set[str]:
    text = path.read_text(encoding="utf-8")
    return set(_TOOL_RE.findall(text))


@pytest.fixture(scope="module")
def server():
    from fullseye.mcp import server as srv
    return srv


@pytest.mark.parametrize("path", SKILL_FILES + (LLMS_TXT,), ids=lambda p: p.relative_to(REPO).as_posix())
def test_every_named_tool_exists_in_the_full_profile(server, path):
    names = _tool_names(path)
    floor = MIN_LLMS_NAMES if path == LLMS_TXT else MIN_SKILL_NAMES
    assert len(names) >= floor, (path, sorted(names))
    full = server._profile_tool_names("full")
    assert len(full) >= 20, sorted(full)
    missing = sorted(names - full)
    assert missing == [], "%s names tools the server does not have: %s" % (path.name, missing)


def test_removed_plan_chain_is_not_recommended(server):
    # the removed tool stays removed, and no AI-facing text points at it
    assert "fullseye_plan_chain" not in server.TOOLS
    for path in SKILL_FILES + (LLMS_TXT,):
        assert "fullseye_plan_chain" not in path.read_text(encoding="utf-8"), path


def test_skill_minimal_profile_sentence_matches_the_server(server):
    text = SKILL_FILES[0].read_text(encoding="utf-8")
    m = re.search(r"minimal MCP profile.*?it omits (.*?)\.", text, re.S)
    assert m, "the minimal-profile sentence is missing from SKILL.md"
    omitted = set(_TOOL_RE.findall(m.group(1)))
    assert len(omitted) >= 4, sorted(omitted)
    minimal = server._profile_tool_names("minimal")
    full = server._profile_tool_names("full")
    assert omitted <= full, sorted(omitted - full)
    assert not (omitted & minimal), sorted(omitted & minimal)
    # "does not advertise budget_tokens (still accepted)"
    assert "budget_tokens" in text
    assert "budget_tokens" not in server._advertised_schema("fullseye_op_cards", "minimal").get("properties", {})
    assert "budget_tokens" in server._advertised_schema("fullseye_op_cards", "full").get("properties", {})
    assert "lang" not in server._advertised_schema("fullseye_op_cards", "minimal").get("properties", {})
    assert "lang" in server._advertised_schema("fullseye_op_cards", "full").get("properties", {})


def test_skill_list_ops_example_uses_a_real_keyword():
    import fullseye
    text = SKILL_FILES[0].read_text(encoding="utf-8")
    assert "include_ledger=True" in text
    assert "include_ledger" in inspect.signature(fullseye.list_ops).parameters


def test_skill_scopes_no_tool_lists_them_all_to_mcp(server):
    # R1-handson-1 / R1-docs-2: "no tool lists them all" was false for the shell and Python
    # (``fullseye ops --include-ledger`` and ``list_ops(include_ledger=True)`` list every op).
    # Only MCP has no tool that lists them all (its searches stop at MAX_SEARCH_LIMIT rows).
    import subprocess
    import sys
    import fullseye

    for path in SKILL_FILES:
        flat = " ".join(path.read_text(encoding="utf-8").split())
        assert "no tool lists them all" not in flat.replace("no MCP tool lists them all", ""), path
        assert "no MCP tool lists them all" in flat, path
        assert "`fullseye ops --include-ledger`" in flat and "`fullseye.list_ops(include_ledger=True)`" in flat, path
    every = len(fullseye.list_ops(include_ledger=True))
    assert every > 10 * server.MAX_SEARCH_LIMIT, every
    env = dict(__import__("os").environ, PYTHONIOENCODING="utf-8", FULLSEYE_LANG="en")
    env["PYTHONPATH"] = str(REPO) + (__import__("os").pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    out = subprocess.run([sys.executable, "-m", "fullseye", "ops", "--include-ledger"], cwd=REPO,
                         stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                         env=env, timeout=300)
    assert out.returncode == 0, out.stderr[-2000:]
    assert "--- %d ops match ---" % every in out.stdout, out.stdout[-500:]


def test_skill_and_llms_give_the_same_order_after_the_search():
    # R1-handson-6: SKILL.md said "search with find_ops (or plan), then follow the order below" and the
    # order below began with plan; llms.txt said find_ops, then describe or op_cards. A reader could not
    # tell whether plan is a step after find_ops. Both now give one order: find_ops or plan (when the
    # input and goal data kinds are known), then op_cards (or describe for one op), validate, pipeline.
    import fullseye.first_run as first_run

    def flat(text: str) -> str:
        return " ".join(text.split())

    passages = {}
    for path in SKILL_FILES:
        text = flat(path.read_text(encoding="utf-8"))
        assert "Prefer `fullseye_plan` →" not in text, path
        start = text.index("# Typed op selection")
        passages[str(path)] = text[start:text.index("Treat unmeasured timing", start)]
    workflow = flat(first_run.AGENT_WORKFLOW.en)
    assert workflow in flat(LLMS_TXT.read_text(encoding="utf-8"))
    passages["AGENT_WORKFLOW.en"] = workflow
    order = ("`fullseye_find_ops`", "`fullseye_plan`", "`fullseye_op_cards`", "`fullseye_validate_pipeline`",
             "`fullseye_pipeline`")
    for where, passage in passages.items():
        found = [passage.find(name) for name in order]
        assert -1 not in found and found == sorted(found), (where, dict(zip(order, found)), passage)
        assert "when the input and goal data kinds are known" in passage, (where, passage)
        assert "`fullseye_describe`" in passage, (where, passage)
    ja = flat(first_run.AGENT_WORKFLOW.ja)
    found = [ja.find(name) for name in order]
    assert -1 not in found and found == sorted(found), (dict(zip(order, found)), ja)
    assert "入力と目標のデータ種が分かっている時" in ja, ja


def test_rag_setup_language_lists_match_the_search_index():
    from fullseye.opsearch import LANGS
    assert len(LANGS) >= 7, LANGS
    src = (REPO / "fullseye" / "rag_setup.py").read_text(encoding="utf-8")
    lists = re.findall(r"\bja/en(?:/[a-z]{2})+", src)
    assert len(lists) >= 2, lists
    for found in lists:
        assert found == "/".join(LANGS), (found, LANGS)


def test_integration_doc_points_at_the_shipped_skill_and_ledger_tier():
    text = (REPO / "docs" / "INTEGRATION.md").read_text(encoding="utf-8")
    assert "`fullseye-ops` skill" in text
    assert "~/.claude/skills/image-processing/" not in text
    assert "fs.list_ops(include_ledger=True)" in text
    assert "9 tools, not" not in text


def test_integration_doc_keeps_exact_name_has_out_of_the_meaning_search():
    # R1-handson-8: "to find an op by what it does, fs.search_ops(...) / imgevolve.py has <halcon_op> /
    # docs/OP_INDEX.json" read as if ``has`` searched by meaning; it checks one exact name, and pip users
    # have the console command ``fullseye`` (imgevolve:main), not imgevolve.py.
    import subprocess
    import sys
    import tomllib

    flat = " ".join((REPO / "docs" / "INTEGRATION.md").read_text(encoding="utf-8").split())
    start = flat.index("to find an op by what it does, ")
    meaning = flat[start:flat.index(";", start)]
    assert "fs.search_ops(" in meaning and " has " not in meaning and "OP_INDEX" not in meaning, meaning
    assert "to check one exact name, `fullseye has <halcon_op>`" in flat, flat[start:start + 600]
    assert "`py -3.11 imgevolve.py has <halcon_op>` in a source checkout" in flat
    scripts = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["scripts"]
    assert scripts["fullseye"] == "imgevolve:main", scripts
    env = dict(__import__("os").environ, PYTHONIOENCODING="utf-8", FULLSEYE_LANG="en")
    env["PYTHONPATH"] = str(REPO) + (__import__("os").pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    for argv in (["-m", "fullseye"], ["imgevolve.py"]):
        out = subprocess.run([sys.executable, *argv, "has", "edges_sub_pix"], cwd=REPO, stdin=subprocess.DEVNULL,
                             capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=300)
        assert out.returncode == 0 and out.stdout.startswith("IMPLEMENTED"), (argv, out.stdout[-500:],
                                                                            out.stderr[-500:])


def test_changelog_131_known_limitations_intro_counts_the_bullets():
    # R1-docs-1: a bullet was added and the intro still said "The first four"
    text = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    start = text.index("\n## 1.3.1 ")
    end = text.index("\n## ", start + 1)
    section = text[start:end]
    limits = section[section.index("\n### Known limitations"):]
    bullets = re.findall(r"^- ", limits, re.M)
    words = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}
    intro = " ".join(limits.split("\n- ", 1)[0].split())
    # Two wordings are accepted: "The first N are unchanged from 1.3.0. The last one is ..." when the
    # last bullet is new in 1.3.1, and "All N are unchanged from 1.3.0." when none is. Either way N must
    # match the bullets below the intro.
    assert len(bullets) >= 2, limits
    # Bullets new in 1.3.1 may each get a sentence between the two, e.g. "The seventh is ...".
    m = re.search(r"The first (\w+) are unchanged from 1\.3\.0\.(.*?) The last one is", intro)
    if m:
        assert m[1] in words, intro
        middle = len(re.findall(r" The \w+ is ", m[2]))
        assert words[m[1]] + middle + 1 == len(bullets), (m[1], middle, len(bullets))
    else:
        m = re.search(r"\bAll (\w+) are unchanged from 1\.3\.0\.", intro)
        assert m and m[1] in words, intro
        assert words[m[1]] == len(bullets), (m[1], len(bullets))


def test_changelog_131_documentation_records_the_srchdoc_fixes():
    # R1-docs-3: the user-visible text fixes of this branch are listed under Documentation
    text = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    start = text.index("\n## 1.3.1 ")
    end = text.index("\n## ", start + 1)
    section = text[start:end]
    docs = " ".join(section[section.index("\n### Documentation"):section.index("\n### ", section.index(
        "\n### Documentation") + 1)].split())
    for cue in ("`fullseye_plan_chain`", "`fullseye_plan`", "`fullseye_find_ops`", "`fullseye_search_ops`",
                "`docs/MCP.md`", "Hindi", "`docs/INTEGRATION.md`", "`~/.claude/skills/image-processing/`"):
        assert cue in docs, cue


def test_changelog_131_says_name_search_is_english_only():
    text = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    start = text.index("\n## 1.3.1 ")
    end = text.index("\n## ", start + 1)
    section = " ".join(text[start:end].split())   # the entries are wrapped at ~100 columns
    assert "read English identifiers only" in section
    assert "fullseye_find_ops" in section
    assert "usually finds nothing" in section
