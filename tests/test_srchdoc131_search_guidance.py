"""SRCHDOC-131 (M2): the first-run guide and the MCP tool descriptions say how to find an op.

An AI that read the 1.3.0 / 1.3.1 guide searched ``fullseye ops --search`` in Japanese, got
zero rows and concluded the op did not exist. The guide (``fullseye/first_run.py`` ->
``fullseye/llms.txt`` and the README block) and the full-profile MCP descriptions of
``fullseye_search_ops`` / ``fullseye_find_ops`` now say which entry matches what, that zero
hits does not mean absence, and how to widen the search.

Every claim the new text makes is checked against the code here, so the text cannot drift:
when the name search learns Japanese (FIND1, 1.3.2) these tests fail and point at the
sentences to rewrite (``git log --grep SRCHDOC-131``).

The minimal MCP profile must not change (its token budget is gated elsewhere): the new
sentences live after the first sentence, which is all the minimal profile advertises.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]

# Display names of the summary languages of ``fullseye-rag search`` (``fullseye.opsearch.LANGS``).
_LANG_NAMES = {"ja": ("Japanese", "日本語"), "en": ("English", "英語"), "zh": ("Chinese", "中国語"),
               "tw": ("Chinese", "中国語"), "ko": ("Korean", "韓国語"), "de": ("German", "ドイツ語"),
               "hi": ("Hindi", "ヒンディー語")}


def _run(*args: str) -> str:
    env = dict(__import__("os").environ, PYTHONIOENCODING="utf-8", FULLSEYE_LANG="en")
    env["PYTHONPATH"] = str(REPO) + (__import__("os").pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    result = subprocess.run([sys.executable, *args], cwd=REPO, stdin=subprocess.DEVNULL, capture_output=True,
                            encoding="utf-8", errors="replace", env=env, timeout=300)
    assert result.returncode == 0, (args, result.stdout[-2000:], result.stderr[-2000:])
    return result.stdout


def _flat(text: str) -> str:
    return " ".join(text.split())


@pytest.fixture(scope="module")
def first_run():
    from fullseye import first_run as module
    return module


@pytest.fixture(scope="module")
def server():
    from fullseye.mcp import server as module
    return module


@pytest.fixture(scope="module")
def catalog():
    from fullseye.mcp.catalog import Catalog
    return Catalog.load()


# --- first_run.py: the SEARCH step (``fullseye ops --search`` / ``fullseye has``) ---------------

def test_search_step_says_name_search_wants_one_english_word(first_run):
    en, ja = first_run.SEARCH.expected.en, first_run.SEARCH.expected.ja
    assert "one English word" in en and "exact operator name" in en, en
    assert "英語の 1 語" in ja and "正確な名前" in ja, ja
    recovery_en, recovery_ja = first_run.SEARCH.recovery.en, first_run.SEARCH.recovery.ja
    assert "Zero matches does not mean the operator is absent" in recovery_en, recovery_en
    assert 'fullseye-rag search "remove noise"' in recovery_en, recovery_en
    assert "0 件は演算子が無いという意味ではありません" in recovery_ja, recovery_ja
    assert 'fullseye-rag search "ノイズ除去"' in recovery_ja, recovery_ja


def test_search_step_claims_hold_for_the_cli():
    # "Japanese and phrases rarely match a name"; the answer by meaning follows the count
    assert "--- 0 ops match ---" in _run("-m", "fullseye", "ops", "--search", "テレセントリック")
    assert "--- 0 ops match ---" in _run("-m", "fullseye", "ops", "--search", "telecentric lens")
    hits = re.search(r"--- (\d+) ops match ---", _run("-m", "fullseye", "ops", "--search", "telecentric"))
    assert hits and int(hits[1]) >= 1


def test_search_step_says_names_use_halcon_spellings(first_run):
    # R1-handson-3: "subpixel" finds no ``*_sub_pix`` op; the names are spelled the HALCON way
    en, ja = first_run.SEARCH.expected.en, first_run.SEARCH.expected.ja
    assert "HALCON-style spellings" in en and "`sub_pix`" in en, en
    assert "HALCON 流の綴り" in ja and "`sub_pix`" in ja, ja
    assert "HALCON-style spellings" in _flat((REPO / "fullseye" / "llms.txt").read_text(encoding="utf-8"))
    halcon = _run("-m", "fullseye", "ops", "--search", "sub_pix")
    assert re.search(r"^edges_sub_pix ", halcon, re.M), halcon[-2000:]
    plain = _run("-m", "fullseye", "ops", "--search", "subpixel")
    count = lambda out: int(re.search(r"--- (\d+) ops match ---", out)[1])
    assert count(plain) < count(halcon), (count(plain), count(halcon))
    assert not re.search(r"^edges_sub_pix ", plain, re.M)


# --- first_run.py: the RAG step (``fullseye-rag search``) -----------------------------------------

def test_rag_step_names_the_languages_of_the_search_index(first_run):
    from fullseye.opsearch import LANGS

    assert len(LANGS) >= 7, LANGS
    en, ja = first_run.RAG.expected.en, first_run.RAG.expected.ja
    for code in LANGS:
        name_en, name_ja = _LANG_NAMES[code]
        assert name_en in en, (code, en)
        assert name_ja in ja, (code, ja)
    assert "by meaning" in en and "suggested next command" in en, en


def test_rag_step_examples_run_as_written(first_run):
    # the recovery text tells the reader to add ``-k 20``: the option exists and gives 20 rows
    assert "`-k 20`" in first_run.RAG.recovery.en and "`-k 20`" in first_run.RAG.recovery.ja
    out = _run("-c", "import sys; from fullseye.rag_setup import main; sys.argv[0] = 'fullseye-rag'; sys.exit(main())",
               "search", "edge detection", "-k", "20")
    rows = re.findall(r"^ *\d+\. \S+", out, re.M)
    assert len(rows) == 20, out[:2000]
    # the guide's Japanese example finds operators, prints the count and a next command
    out = _run("-c", "import sys; from fullseye.rag_setup import main; sys.argv[0] = 'fullseye-rag'; sys.exit(main())",
               "search", "ノイズ除去", "-k", "3")
    count = re.search(r"^(\d+) op", out, re.M)
    assert count and int(count[1]) >= 1, out[:2000]
    assert "next:" in out, out[:2000]


# --- first_run.py: the MCP workflow and the README line ------------------------------------------

def test_agent_workflow_says_how_to_search_and_check(first_run):
    en, ja = _flat(first_run.AGENT_WORKFLOW.en), _flat(first_run.AGENT_WORKFLOW.ja)
    for text in (en, ja):
        for tool in ("fullseye_find_ops", "fullseye_describe", "fullseye_op_cards", "fullseye_search_ops",
                     "fullseye_validate_pipeline", "fullseye_pipeline"):
            assert f"`{tool}`" in text, (tool, text[:300])
        assert "`limit`" in text and "`executable`" in text
    assert "thousands of operators" in en and "no tool lists them all" in en
    assert "Japanese and other languages work" in en
    assert "数千" in ja and "全部を並べるツールは無い" in ja
    # numbers are not written by hand (the count changes with every release)
    assert not re.search(r"\d[\d,]* operators", en), en


def test_agent_workflow_claims_hold_for_the_server(server):
    from fullseye.mcp.handles import HandleStore
    from fullseye.opsearch import known_sorts

    tools = server._profile_tool_names("full")
    minimal = server._profile_tool_names("minimal")
    assert {"fullseye_find_ops", "fullseye_describe", "fullseye_op_cards", "fullseye_search_ops",
            "fullseye_validate_pipeline", "fullseye_pipeline"} <= tools
    assert {"fullseye_find_ops", "fullseye_validate_pipeline", "fullseye_pipeline"} <= minimal
    light = SimpleNamespace(sorts=known_sorts())
    found = server.call_tool("fullseye_find_ops", {"query": "ノイズ除去"}, light, HandleStore(roots=[]))
    rows = found["structuredContent"]["ops"]
    assert not found.get("isError") and rows, found
    assert all("executable" in row for row in rows), rows[0]


def test_execute_step_validates_first_and_says_validate_takes_start_kind_not_handle(first_run, server, catalog,
                                                                                    tmp_path):
    # R1-handson-5: the step told the reader to run ``fullseye_pipeline`` and only then said "check the
    # stages with fullseye_validate_pipeline before running them"; read in order, the reader passed the
    # handle to validate_pipeline as well and was refused (-32602, unknown argument ``handle``).
    from fullseye.mcp.handles import SAMPLE_DIR, HandleStore

    llms = _flat((REPO / "fullseye" / "llms.txt").read_text(encoding="utf-8"))
    en, ja = _flat(first_run.AGENT_WORKFLOW.en), _flat(first_run.AGENT_WORKFLOW.ja)
    assert en in llms
    for text, head in ((en, "**Execute and inspect.**"), (ja, "**実行して点検する。**")):
        step = text[text.index(head):]
        assert step.index("`fullseye_validate_pipeline`") < step.index("`fullseye_pipeline`"), step
        assert "`start_kind`" in step and "`\"image\"`" in step, step
        # the handle is passed after the check, not to it
        check, run = step.split("`fullseye_validate_pipeline`", 1)[1].split("`fullseye_pipeline`", 1)[0], "`handle`"
        assert re.split(r"Then|次に", check)[0].count(run) == 0 and run in re.split(r"Then|次に", check)[1] + step.split(
            "`fullseye_pipeline`", 1)[1][:60], step

    # the claims hold: validate_pipeline has no ``handle`` argument, ``start_kind`` = the loaded data kind passes,
    # and the pipeline then runs the same stages from the handle
    schema = server.TOOLS["fullseye_validate_pipeline"]["inputSchema"]
    assert "start_kind" in schema["properties"] and "handle" not in schema["properties"]
    assert schema["additionalProperties"] is False
    store = HandleStore(roots=[SAMPLE_DIR], thumb_dir=str(tmp_path / "thumbs"))
    loaded = server.call_tool("fullseye_load_image", {"path": "coins"}, catalog, store)["structuredContent"]
    assert loaded["sort"] == "image", loaded
    stages = [{"op": "edges_sub_pix"}]
    with pytest.raises(server.ArgError, match="handle"):
        server.call_tool("fullseye_validate_pipeline", {"handle": loaded["handle"], "stages": stages},
                         catalog, store)
    for name in ("start_kind", "start_sort"):                     # the name used before 1.4.0 is taken as well
        checked = server.call_tool("fullseye_validate_pipeline", {name: loaded["sort"], "stages": stages}, catalog, store)
        assert not checked.get("isError") and checked["structuredContent"]["valid"], checked
    ran = server.call_tool("fullseye_pipeline", {"handle": loaded["handle"], "stages": stages}, catalog, store)
    assert not ran.get("isError"), ran["content"][0]["text"][:500]


def test_readme_line_points_at_the_meaning_search(first_run):
    line = "- Find operators by describing the task in words, in English or Japanese, with `fullseye-rag search"
    assert line in first_run.readme_section()
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    block = readme.split("<!-- first-run:start -->")[1].split("<!-- first-run:end -->")[0]
    assert line in block
    assert "Search the documentation with" not in block


def test_llms_txt_carries_the_new_guidance():
    text = _flat((REPO / "fullseye" / "llms.txt").read_text(encoding="utf-8"))
    assert "Zero matches does not mean the operator is absent" in text
    assert "`fullseye_validate_pipeline`" in text
    assert "thousands of operators" in text


# --- server.py TOOLS (full profile only) ----------------------------------------------------------

def test_search_ops_description_says_english_identifiers_and_how_to_widen(server):
    tool = server.TOOLS["fullseye_search_ops"]
    text = tool["description"]
    assert "英語の識別子" in text and "fullseye_find_ops" in text, text
    assert "0 件は op が無いという意味ではない" in text, text
    assert "truncated" in text and f"既定 20、最大 {server.MAX_SEARCH_LIMIT}" in text, text
    props = tool["inputSchema"]["properties"]
    assert "カンマ" in props["query"]["description"]
    assert "既定 20" in props["limit"]["description"]
    assert props["limit"]["maximum"] == server.MAX_SEARCH_LIMIT


def test_search_ops_description_claims_hold(server, catalog):
    from fullseye.mcp.handles import HandleStore

    store = HandleStore(roots=[])

    def call(args):
        result = server.call_tool("fullseye_search_ops", args, catalog, store)
        assert not result.get("isError"), result
        return result["structuredContent"]

    # English identifiers only: Japanese finds nothing, the English word does
    assert call({"query": "テレセントリック"})["total"] == 0
    assert call({"query": "telecentric"})["total"] >= 1
    # default 20 rows, truncated when there are more
    broad = call({"query": "gauss"})
    assert broad["total"] > 20 and broad["returned"] == 20 and broad["truncated"] is True
    # a comma separates words like a space
    assert call({"query": "gauss,2d"})["total"] == call({"query": "gauss 2d"})["total"] >= 1


def test_python_search_ops_is_said_to_be_the_meaning_search(server, catalog):
    # R1-handson-2: the Python ``fullseye.search_ops()`` and the MCP ``fullseye_search_ops`` share a
    # name but do different things. The texts that name both must say which one is which.
    import fullseye
    from fullseye.mcp.handles import HandleStore

    cue = "not the MCP name search `fullseye_search_ops`"
    changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    start = changelog.index("\n## 1.3.1 ")
    texts = {"SKILL.md": (REPO / "fullseye" / "skill_template" / "SKILL.md").read_text(encoding="utf-8"),
             "skills SKILL.md": (REPO / "skills" / "fullseye-ops" / "SKILL.md").read_text(encoding="utf-8"),
             "CHANGELOG 1.3.1": changelog[start:changelog.index("\n## ", start + 1)],
             "INTEGRATION.md": (REPO / "docs" / "INTEGRATION.md").read_text(encoding="utf-8")}
    for where, text in texts.items():
        assert cue in _flat(text), where
    # the claim: Python search_ops gives what MCP find_ops gives; MCP search_ops does not
    store = HandleStore(roots=[])
    python_total = fullseye.search_ops("テレセントリック")["total"]
    find = server.call_tool("fullseye_find_ops", {"query": "テレセントリック"}, catalog, store)["structuredContent"]
    names = server.call_tool("fullseye_search_ops", {"query": "テレセントリック"}, catalog, store)["structuredContent"]
    assert python_total >= 1 and python_total == find["total"], (python_total, find["total"])
    assert names["total"] == 0, names["total"]


def test_search_ops_description_says_tier_names_match_and_how_to_narrow(server, catalog):
    # R1-handson-4: "edge" also matches the tier name "ledger", so every typed-ledger op is a hit
    # and raising ``limit`` only adds ledger rows. The description says so and how to narrow.
    from fullseye.mcp.handles import HandleStore

    text = server.TOOLS["fullseye_search_ops"]["description"]
    assert "edge は ledger に含まれ" in text and "source・in_kind で絞る" in text, text
    store = HandleStore(roots=[])

    def total(args):
        result = server.call_tool("fullseye_search_ops", args, catalog, store)
        assert not result.get("isError"), result
        return result["structuredContent"]["total"]

    ledger = total({"query": "ledger"})
    edge = total({"query": "edge", "limit": server.MAX_SEARCH_LIMIT})
    assert ledger > server.MAX_SEARCH_LIMIT and edge >= ledger, (ledger, edge)
    for narrower in ({"query": "edge sub"}, {"query": "edge", "source": "registry"},
                     {"query": "edge", "in_sort": "image"}):
        assert 1 <= total(narrower) < edge, narrower


def test_find_ops_description_says_when_retry_runs_and_zero_is_not_absence(server):
    text = server.TOOLS["fullseye_find_ops"]["description"]
    for cue in ("数千", "retry_queries", "retry_ops", "in_kind", "out_kind", "0 件は op が無いという意味ではない",
                f"最大 {server.MAX_SEARCH_LIMIT}", "fullseye_search_ops"):
        assert cue in text, (cue, text)


def test_find_ops_retry_runs_only_when_the_description_says_so():
    # "直接 0 件で ... in_kind・out_kind がある時だけ ... 引き直す(retry_queries・retry_ops)"
    from fullseye.opsearch import search_ops

    typed = search_ops("zzqqxx", 3, out_sort="depth")
    assert not typed["ops"] and typed.get("retry_queries") and typed.get("retry_ops"), sorted(typed)
    bare = search_ops("zzqqxx", 3)
    assert not bare["ops"] and "retry_queries" not in bare and "retry_ops" not in bare, sorted(bare)


def test_minimal_profile_does_not_carry_the_new_sentences(server):
    tools = {tool["name"]: tool for tool in server.handle_tools_list({"profile": "minimal"})["tools"]}
    assert "fullseye_search_ops" not in tools
    find = tools["fullseye_find_ops"]["description"]
    assert "。" not in find and len(find) <= 120, find
    for cue in ("数千", "retry", "0 件"):
        assert cue not in find, (cue, find)
    assert "description" not in tools["fullseye_find_ops"]["inputSchema"]["properties"]["limit"]
