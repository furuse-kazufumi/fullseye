# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""旧名を各入口で呼び、答えか断りかを書き出す。 / Record what every entry point does with each legacy operator name.

``python operator_alias_backends_probe.py MODE NAMES.json OUT.json`` を、比べたい木を PYTHONPATH に置いて走らせる。
Only the interface of 1.4.1 is used here, so the same file runs against an older tree. That is how
``data/operator_alias_backends_1_4_1.json`` was recorded: ``summary`` of the tables of 1.4.1, one per mode.
"""
import contextlib
import hashlib
import io
import json
import os
import random
import sys
import tempfile
import time
import warnings

BLOCKED = {"all": (), "noski": ("skimage",), "nocv": ("cv2",), "nosci": ("scipy", "cv2", "skimage")}
#: 任意の計算の部品が無い環境(CI の 3.12・3.14)。 / Environments without the optional backends.
BLOCKED.update({mode + "_notorch": (*BLOCKED[mode], "torch", "kornia", "mahotas") for mode in ("all", "noski", "nocv")})
#: 断り方だけを見る環境では省く、時間のかかる検索。 / Slow searches, left out where only refusals matter.
SLOW = {"op_find", "search_ops", "mcp_pipeline"}


def outcome(old, seen):
    """1 つの結果を、版と環境によらない形にする。 / Reduce one result to what must stay the same between versions."""
    if seen[0] == "answer":
        return "answer"
    if seen[0] == "refused":
        # 呼んだ綴りが文に出ること。大文字とハイフンの綴りも同じ名前。 / The text has to name the caller's spelling.
        named = old in seen[2].lower().replace("-", "_")
        return "refused %s%s" % (seen[1], "" if named else " without the name")
    value = seen[1]
    if isinstance(value, list) and len(value) == 2 and value[0] == "error":
        text = " ".join(value[1]) if isinstance(value[1], list) else value[1]
        return "refused %s" % ("with the name" if old in text else "without the name")
    if isinstance(value, list) and len(value) == 2 and isinstance(value[1], list) and value[1] \
            and isinstance(value[1][0], str):          # 解析の誤り。候補の名前は比べない。 / Parser error; suggestions vary.
        return [value[0], "error with the name" if old in value[1][0].split(" — ")[0] else "error without the name"]
    return value


def summary(table):
    """旧名を ``<old>`` に置き、入口ごとに多い結果と例外に分ける。 / The common result per entry point, then the exceptions."""
    seen = {}
    for old, row in table.items():
        for entry, result in row.items():
            text = json.dumps(outcome(old, result), ensure_ascii=False).replace('"%s"' % old, '"<old>"')
            seen.setdefault(entry, {}).setdefault(text, []).append(old)
    result = {}
    for entry, groups in sorted(seen.items()):
        usual = max(sorted(groups), key=lambda text: len(groups[text]))
        result[entry] = {"usual": usual, "except": {old: text for text, names in sorted(groups.items())
                                                    if text != usual for old in sorted(names)}}
    return result


def main(mode, names_path, out_path):
    """1 つの環境で全部の旧名を調べる。 / Probe every name with the packages of one mode hidden."""
    for package in BLOCKED[mode]:
        sys.modules[package] = None
    warnings.simplefilter("ignore")
    import numpy as np

    import fullseye as fs
    import accel
    import api
    import engine
    import imgevolve
    import ops
    import studio
    import studio_program
    from fullseye import opsearch, recipebook
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.server import call_tool

    y, x = np.indices((13, 19))
    gray = ((3 * x + 5 * y) % 23) / 28.0
    gray[3:10, 4:11] = .91
    gray[5:8, 6:9] = .08
    mask = np.zeros_like(gray)
    mask[2:11, 1:10] = 1
    mask[4:9, 3:8] = 0
    pictures = {"region": mask, "image": gray, "color": np.dstack((gray, gray[:, ::-1] * .6, .9 - gray * .7)),
                "contour": {"shape": gray.shape, "cs": [np.array([[1.25, 2.5], [1.5, 9.25], [7.5, 5.0]])]}}
    with open(names_path, encoding="utf-8") as stream:
        names = json.load(stream)          # old -> [kept name, input kind]

    def digest(value):
        if isinstance(value, dict):
            parts = [digest(value[key]) for key in sorted(value, key=str)]
        elif isinstance(value, (list, tuple)):
            parts = [digest(item) for item in value]
        else:
            array = np.asarray(value)
            parts = [str(array.dtype), str(array.shape), hashlib.sha256(array.tobytes()).hexdigest()]
        return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]

    folder = tempfile.mkdtemp(prefix="fullseye_alias_probe_")
    catalog = Catalog.load()
    store = HandleStore(roots=[folder], thumb_dir=os.path.join(folder, "thumbs"))
    listed = {row["name"] for row in fs.list_ops()}
    public = set(fs.op_names())
    table, spent = {}, {}
    for old, (kept, kind) in names.items():
        value = pictures.get(kind, gray)
        row = table[old] = {}

        def record(entry, call):
            if mode.startswith("noski") and entry in SLOW:
                return
            started = time.perf_counter()
            random.seed(5)
            np.random.seed(5)
            fs.clear_fallbacks(reset_warnings=True)
            try:
                result = call()
            except (Exception, SystemExit) as exc:  # noqa: BLE001 - 断りの型と文を表に残す。 / Refusals are the data.
                row[entry] = ["refused", type(exc).__name__, str(exc).replace(folder, "<folder>")]
            else:
                row[entry] = ["said", result[1]] if isinstance(result, tuple) and result[:1] == ("say",) else [
                    "answer", digest(result)]
            spent[entry] = spent.get(entry, 0) + time.perf_counter() - started

        def say(call):
            return lambda: ("say", call())

        def mcp(tool, **args):
            handle = store.put(value, data_kind=kind, provenance=[])["handle"]
            reply = call_tool(tool, dict(args, handle=handle, vision="none"), catalog, store)
            if reply["isError"]:
                return "say", ["error", reply["content"][0]["text"]]
            body = reply["structuredContent"]
            return store.get(body["handle"])[1] if body.get("handle") else ("say", body.get("value"))

        def studio_text(names_known):
            stages, errors = studio.parse_hdev_program(old + " (.23, .78)", names_known)
            return [[list(stage) for stage in stages], errors]

        def studio_run(text, syntax):
            done = studio_program.run_program(text, value, syntax=syntax)
            if not done.ok:
                return "say", ["error", [str(getattr(e, "message", e)) for e in done.errors]]
            return done.output

        def command(*args):
            output, before = io.StringIO(), sys.argv
            sys.argv = ["fullseye", *args]
            try:
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                    code = imgevolve.main()
            finally:
                sys.argv = before
            text = output.getvalue()
            return "say", [code, "IMPLEMENTED" in text, "EXISTS but not available" in text and repr(old) in text]

        def encoded():
            genome = ops.genome_for_names([(old, .23, .78)], start=kind)
            return None if genome is None else [round(float(v), 12) for v in genome[1:3]]

        record("apply", lambda: fs.apply(value, old, .23, .78, on_error="raise"))
        record("apply_upper", lambda: fs.apply(value, old.upper().replace("_", "-"), .23, .78, on_error="raise"))
        record("apply_fallback", lambda: fs.apply(value, old, .23, .78, on_error="fallback"))
        for label, bad in (("empty", gray[:0]), ("nan", np.full((5, 6), np.nan)), ("text", "picture"), ("volume", np.zeros((3, 4, 5, 6)))):
            record("apply_" + label, lambda bad=bad: fs.apply(bad, old, .23, .78, on_error="raise"))
        record("apply_nan_allowed", lambda: fs.apply(np.full((5, 6), np.nan), old, on_error="raise", allow_nonfinite=True))
        record("op", lambda: getattr(fs.op, old)(value, .23, .78))
        record("find_op", say(lambda: fs.find_op(old) is not None))
        record("pipeline", lambda: fs.run_pipeline(value, [(old, .23, .78)], on_error="raise"))
        record("accel_batch", lambda: accel.run_batch(old, [value], .23, .78))
        record("accel_pipeline", lambda: accel.run_pipeline([(old, .23, .78)], [value]))
        record("runtime_table", say(lambda: old in ops.RT))
        record("saved_json", say(lambda: [list(s) for s in engine.pipeline_from_dict({"stages": [[old, .23, .78]]}).stages]))
        record("decoded", lambda: ops.run_stages(ops.decode_by_names([(old, .23, .78)]), value))
        record("encoded", say(encoded))
        graph = fs.FullseyeGraph().add("out", old, "$in", .23, .78)
        record("graph_check", say(lambda: [p["msg"] for p in graph.validate()]))
        record("graph", lambda: graph.run({"$in": value}, terminal="out", on_error="raise"))
        recipe = {"name": "probe", "input_sort": kind, "stages": [{"op": old, "a": .23, "b": .78}]}
        record("recipe", lambda: recipebook.run(recipe, value)[0])
        record("recipe_links", say(lambda: [recipebook.connections(recipe), recipebook.is_mcp_runnable(recipe)]))
        record("studio_hdev", say(lambda: studio_text(listed)))
        record("studio_hdev_all", say(lambda: studio_text(listed | set(ops.RT))))
        record("studio_hdev_run", lambda: studio_run(old + " (.23, .78)", "hdev"))
        record("studio_python", lambda: studio_run("out = %s(img, .23, .78)" % old, "python"))
        record("studio_python_op", lambda: studio_run("out = op(%r, img, .23, .78)" % old, "python"))
        record("mcp_apply", lambda: mcp("fullseye_apply", op=old, a=.23, b=.78))
        record("mcp_pipeline", lambda: mcp("fullseye_pipeline", stages=[{"op": old, "a": .23, "b": .78}]))
        record("command_has", lambda: command("has", old))
        record("command_pipeline", lambda: command("pipeline", os.path.join(folder, "none.png"),
                                                   os.path.join(folder, "out.png"), "--ops", old))
        # 一覧と検索は、旧名か残す名のどちらかが見つかればよい。 / Either spelling counts as found.
        both = {old, kept}
        record("list_ops", say(lambda: bool(both & listed)))
        record("op_names", say(lambda: bool(both & public)))
        record("list_search", say(lambda: bool(both & {r["name"] for r in fs.list_ops(search=old)})))
        record("op_find", say(lambda: bool(both & {r["op"] for r in fs.op_find(old, limit=3)})))
        record("search_ops", say(lambda: bool(both & {r["name"] for r in fs.search_ops(old, k=3)["ops"]})))
        record("mcp_search", say(lambda: bool(both & {r["name"] for r in catalog.search(old, limit=3)["ops"]})))
        record("mcp_help", say(lambda: bool(catalog.help(old)["found"])))
        record("describe", say(lambda: bool(opsearch.describe("op", old).get("ok"))))
    with open(out_path, "w", encoding="utf-8", newline="\n") as stream:
        json.dump({"file": api.__file__, "table": table, "seconds": spent}, stream, ensure_ascii=False)


if __name__ == "__main__":
    main(*sys.argv[1:4])
