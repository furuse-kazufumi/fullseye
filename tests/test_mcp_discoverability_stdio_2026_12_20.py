# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""FIND1 M4(F7・F5): 本物の標準入出力で、説明だけを読んだ AI が op の探し方を知れること。

サーバを子プロセスで起こし、JSON-RPC で initialize → tools/list → find_ops → search_ops → op_help → op_cards。

* ``initialize`` の ``instructions``: op の本数(``OP_INDEX.json`` の名前の数)・探し方・0 件は無いではない。
  直す前は ``instructions`` が無かった。
* profile ``full``・``minimal``・知らない profile(``Full``)。minimal は広告しない道具の名前を書かず、
  ``tools/list`` の見積りは 1,500 トークン未満のまま。知らない profile でも ``initialize`` は通り(道具の名前なしの
  短い文)、``tools/list`` は今どおり -32602。
* ``tools/list`` の schema は土台(``b4db8d4550``、検索と MCP の部分は ``dc76d90b0c`` と同じ)の schema に足した
  だけ。消えた鍵・変わった型・変わった値が無い。``find_ops`` の ``limit`` の ``default``(7 → 12)だけを名指しで許す。
  土台の schema は ``tests/data/find1_tools_list_base_2026_12_20.json``(土台の写しで ``handle_tools_list`` を
  呼んで取った物)。

子プロセスは ``python -m fullseye.mcp`` でなく ``main`` を直接呼ぶ(``-m`` は editable でない checkout で起動を
断るため。``fullseye/__init__.py`` の ``_refuse_untrusted_package_for_mcp_server``)。
"""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fullseye import opdiscover as OD  # noqa: E402
from fullseye.mcp.server import read_message  # noqa: E402

BASE_SCHEMA = os.path.join(ROOT, "tests", "data", "find1_tools_list_base_2026_12_20.json")
TOOL_NAME = re.compile(r"fullseye_[a-z_]+")
#: 土台から値が変わってよい場所(F5 そのもの)。
ALLOWED_CHANGES = {("fullseye_find_ops", "properties", "limit", "default"): (7, 12)}


def _frame(msg: dict) -> bytes:
    body = json.dumps(msg, ensure_ascii=False).encode("utf-8")
    return b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body


def _req(i, method, **params):
    return {"jsonrpc": "2.0", "id": i, "method": method, "params": params}


def _call(i, tool, **args):
    return _req(i, "tools/call", name=tool, arguments=args)


def _parse_all(buf: bytes) -> tuple[list[dict], bytes]:
    stream = io.BytesIO(buf)
    out = []
    while True:
        pos = stream.tell()
        msg = read_message(stream)
        if msg is None:
            return out, buf[pos:]
        out.append(msg)


def _serve(profile: str, messages: list[dict]) -> list[dict]:
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", FULLSEYE_MCP_PROFILE=profile,
               PYTHONPATH=ROOT, QT_QPA_PLATFORM="offscreen")
    payload = b"".join(_frame(m) for m in messages)
    p = subprocess.run([sys.executable, "-P", "-c",
                        "import sys; from fullseye.mcp.server import main; sys.exit(main([]))"],
                       input=payload, capture_output=True, cwd=ROOT, env=env, timeout=600)
    assert p.returncode == 0, p.stderr.decode("utf-8", "replace")[-2000:]
    msgs, rest = _parse_all(p.stdout)
    assert rest.strip() == b"", rest[:200]
    return msgs


def _start(protocol="2025-06-18"):
    return [_req(1, "initialize", protocolVersion=protocol, capabilities={},
                 clientInfo={"name": "pytest", "version": "0"}),
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            _req(2, "tools/list")]


def _n_text() -> str:
    return "{:,}".format(OD.op_count())


def _superset(base, now, path=()):
    """*now* が *base* に足しただけか(消えた鍵・変わった型・変わった値の場所の list を返す)。"""
    bad = []
    if isinstance(base, dict):
        if not isinstance(now, dict):
            return [path]
        for k, v in base.items():
            if k not in now:
                bad.append(path + (k,))
            elif k == "description" and isinstance(v, str):
                if not isinstance(now[k], str):
                    bad.append(path + (k,))
            else:
                bad.extend(_superset(v, now[k], path + (k,)))
        return bad
    allowed = ALLOWED_CHANGES.get(path)
    if allowed is not None:
        return [] if (base, now) == allowed else [path]
    if type(base) is not type(now) or base != now:
        return [path]
    return []


@pytest.fixture(scope="module")
def full_run():
    return _serve("full", _start() + [
        _call(3, "fullseye_find_ops", query="edge detection"),
        _call(4, "fullseye_search_ops", query="gauss", limit=5),
        _call(5, "fullseye_op_help", name="gaussian"),
        _call(6, "fullseye_op_cards", names=["gaussian"]),
    ])


def test_full_profile_round_trip(full_run):
    msgs = {m["id"]: m for m in full_run}
    assert sorted(msgs) == [1, 2, 3, 4, 5, 6]
    instructions = msgs[1]["result"]["instructions"]
    assert instructions == OD.how_to_find("mcp_instructions", profile="full")
    assert _n_text() in instructions
    assert len(OD.index_names()) == OD.op_count()
    tools = {t["name"] for t in msgs[2]["result"]["tools"]}
    assert set(TOOL_NAME.findall(instructions)) <= tools
    found = msgs[3]["result"]
    assert not found["isError"]
    sc = found["structuredContent"]
    assert len(sc["ops"]) == 10 and len(sc["proposals"]) == 12
    assert sc["returned"] == 10 and sc["truncated"] is True and sc["more"] and sc["n_ops"] == OD.op_count()
    assert "more: " + sc["more"] in found["content"][0]["text"]
    s = msgs[4]["result"]
    assert not s["isError"] and s["structuredContent"]["ops"]
    h = msgs[5]["result"]
    assert not h["isError"] and h["structuredContent"]["found"] is True
    c = msgs[6]["result"]
    assert not c["isError"] and c["structuredContent"]["cards"]


@pytest.mark.parametrize("profile", ["full", "minimal"])
def test_tools_list_schema_only_adds_to_the_base(profile):
    with open(BASE_SCHEMA, encoding="utf-8") as f:
        base = json.load(f)["profiles"][profile]
    msgs = {m["id"]: m for m in _serve(profile, _start())}
    rows = {t["name"]: t["inputSchema"] for t in msgs[2]["result"]["tools"]}
    assert set(base) <= set(rows), sorted(set(base) - set(rows))
    bad = []
    for name, schema in base.items():
        bad.extend(_superset(schema, rows[name], (name,)))
    assert bad == []
    assert rows["fullseye_find_ops"]["properties"]["limit"]["default"] == 12


def test_minimal_profile_names_only_advertised_tools_and_stays_under_budget():
    msgs = {m["id"]: m for m in _serve("minimal", _start() + [
        _call(3, "fullseye_find_ops", query="edge detection")])}
    instructions = msgs[1]["result"]["instructions"]
    listed = msgs[2]["result"]
    tools = {t["name"] for t in listed["tools"]}
    assert _n_text() in instructions
    assert set(TOOL_NAME.findall(instructions)) <= tools
    assert "fullseye_search_ops" not in instructions and "fullseye_op_help" not in instructions
    assert listed["estimated_tokens"] < 1500, listed["estimated_tokens"]
    find = next(t for t in listed["tools"] if t["name"] == "fullseye_find_ops")
    assert find["description"].endswith(OD.how_to_find("mcp_tool"))
    for t in listed["tools"]:
        assert set(TOOL_NAME.findall(t["description"])) <= tools, t["name"]
    sc = msgs[3]["result"]["structuredContent"]
    assert len(sc["ops"]) == 10 and sc["truncated"] is True


def test_unknown_profile_still_initializes_without_tool_names():
    msgs = {m["id"]: m for m in _serve("Full", _start())}
    init = msgs[1]["result"]
    assert init["serverInfo"]["name"] == "fullseye"
    assert init["instructions"] and _n_text() in init["instructions"]
    assert TOOL_NAME.findall(init["instructions"]) == []
    assert msgs[2]["error"]["code"] == -32602
