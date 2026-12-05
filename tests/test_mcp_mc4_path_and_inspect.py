import io
import json
import os

import numpy as np
import pytest

from fullseye.mcp import Catalog, call_tool, dispatch
from fullseye.mcp import handles as handles_module
from fullseye.mcp.handles import HandleStore, safe_exception_detail
from fullseye.mcp.opworker import OpWorker, OpWorkerError
from fullseye.mcp.server import tool_result, write_message


def test_mc4_image_errors_redact_paths_through_call_and_dispatch(tmp_path):
    root = tmp_path / "private-root"
    root.mkdir()
    path = root / "corrupt.png"
    path.write_bytes(b"not an image")
    cat = Catalog.load()
    store = HandleStore(roots=[str(root)], thumb_dir=str(tmp_path / "thumbs"))

    with pytest.raises(Exception) as caught:
        call_tool("fullseye_load_image", {"path": str(path), "vision": "none"}, cat, store)
    message = str(caught.value)
    assert str(path) not in message
    assert str(tmp_path) not in message
    assert "<root>/corrupt.png" in message
    assert "unsupported or corrupt image format" in message

    response = dispatch({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "fullseye_load_image",
                    "arguments": {"path": str(path), "vision": "none"},
                    }}, cat, store)
    assert response["error"]["code"] == -32602
    assert str(path) not in json.dumps(response)
    assert "<root>/corrupt.png" in response["error"]["message"]


def test_mc4_safe_exception_detail_handles_repr_and_home_forms(tmp_path, monkeypatch):
    root = tmp_path / "root"
    root.mkdir()
    store = HandleStore(roots=[str(root)], thumb_dir=str(tmp_path / "thumbs"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    home = tmp_path / "home"
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    root_file = str(root / "nested" / "locked.npy")
    home_file = str(home / "nested" / "home.npy")
    forms = (
        ("raw", root_file),
        ("slash", root_file.replace(os.sep, "/")),
        ("repr", repr(root_file)),
        ("escaped", root_file.replace("\\", "\\\\")),
        ("home-slash", home_file.replace(os.sep, "/")),
        ("home-repr", repr(home_file)),
    )
    for label, form in forms:
        detail = store.safe_exception_detail(PermissionError("denied %s" % form))
        assert form not in detail, (label, form, detail)
        assert str(root) not in detail and str(home) not in detail, (label, detail)
        assert "PermissionError" in detail
        assert ("home.npy" if "home" in label else "locked.npy") in detail


@pytest.mark.parametrize("form_kind", ["raw", "slash", "repr", "escaped", "home"])
def test_mc6_loader_permission_error_redacts_each_path_form_and_keeps_decoder_context(
        tmp_path, monkeypatch, form_kind):
    root = tmp_path / "private-root"
    root.mkdir()
    path = root / "permission.npy"
    np.save(path, np.zeros((2, 2), dtype=np.float64))
    home = tmp_path / "home"
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    forms = {
        "raw": str(path),
        "slash": str(path).replace(os.sep, "/"),
        "repr": repr(str(path)),
        "escaped": str(path).replace("\\", "\\\\"),
        "home": str(home / "permission.npy").replace(os.sep, "/"),
    }

    def denied_load(_path, **_kwargs):
        raise PermissionError("cannot read %s" % forms[form_kind])

    monkeypatch.setattr(handles_module.np, "load", denied_load)
    store = HandleStore(roots=[str(root)], thumb_dir=str(tmp_path / "thumbs"))
    with pytest.raises(Exception) as caught:
        store.load(str(path))
    message = str(caught.value)
    assert forms[form_kind] not in message, (form_kind, message)
    assert str(path) not in message and str(home) not in message
    assert "PermissionError" in message
    assert "読めない画像" in message
    assert "permission.npy" in message
    expected_label = "<home>" if form_kind == "home" else "<root>"
    assert "cannot read" in message and expected_label in message
    assert "details omitted" not in message


@pytest.mark.parametrize("message", [
    "HTTP Error 404: http://localhost:8000/load?path=/Users/alice/x.npy",
    "tried https://mirror.example/w.onnx,/Users/alice/.cache/w.onnx",
    "cannot open file:///home/alice/secret.npy",
    "git+file:///home/alice/repo",
    "cannot open //fileserver/share/alice/secret.npy",
    "[Errno 2] No such file or directory: '//srv/data/bob/x.npy'",
    "No such file:/home/alice/secret.npy",
    "searched LD_LIBRARY_PATH:/home/alice/lib",
    "cannot open smb://nas/home/alice/secret.npy",
    "cannot open sftp://buildhost/home/alice/secret.npy",
    "Error.../home/alice/secret.npy",
    "model.onnx./home/alice/secret.npy",
    "https://example.com/a,/home/alice/secret.npy",
])
def test_mc8_embedded_absolute_path_forms_remain_fail_closed(message):
    assert safe_exception_detail(OSError(message), roots=[], include_type=False) == "details omitted"


@pytest.mark.parametrize("message", [
    "see https://example.com",
    "see https://example.com:8443?ok=1",
    "see ../some/rel/path",
    "ordinary input.npy",
])
def test_mc8_http_host_and_relative_names_remain_details(message):
    assert safe_exception_detail(ValueError(message), roots=[], include_type=False,
                                 max_chars=400) == message


def test_mc7_worker_detail_uses_the_400_character_bound(tmp_path):
    worker = OpWorker()
    try:
        with pytest.raises(OpWorkerError) as caught:
            worker.run({"ledger_module": "mcp_worker_fixture_ledger", "ledger_table": "TABLE",
                        "key": "raise_long", "data_names": []}, [], {"chars": 1000},
                       time_limit_s=30, max_rss=1 << 30)
        assert caught.value.error_type == "ValueError"
        assert len(str(caught.value)) == 400
    finally:
        worker.close()


def test_mc5_unknown_absolute_exception_detail_fails_closed(tmp_path):
    root = tmp_path / "root"
    store = HandleStore(roots=[str(root)], thumb_dir=str(tmp_path / "thumbs"))
    unknown = os.path.join(tmp_path.anchor or os.sep, "unconfigured", "secret.npy")
    detail = safe_exception_detail(OSError("cannot open " + unknown), roots=store.roots)
    assert detail == "OSError: details omitted"


def test_mc6_worker_exception_detail_keeps_type_separate_and_reason_bounded(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    exc = ValueError("could not convert; see https://example.com and ../relative")
    typed = safe_exception_detail(exc, roots=[str(root)])
    message = safe_exception_detail(exc, roots=[str(root)], include_type=False, max_chars=400)
    assert typed.startswith("ValueError: ")
    assert not message.startswith("ValueError:")
    assert message == str(exc)
    assert "https://example.com" in message and "../relative" in message
    unknown = safe_exception_detail(
        exc.__class__("cannot open " + str(tmp_path.anchor or os.sep) + "unconfigured/data.bin"),
        roots=[str(root)], include_type=False, max_chars=400)
    assert unknown == "details omitted"


def test_mc6_worker_error_keeps_exception_type_in_metadata_only(tmp_path):
    target = str(tmp_path / "outside" / "secret.npy")
    worker = OpWorker()
    try:
        with pytest.raises(OpWorkerError) as caught:
            worker.run({"ledger_module": "mcp_worker_fixture_ledger", "ledger_table": "TABLE",
                        "key": "read_outside", "data_names": []}, [], {"target": target},
                       time_limit_s=30, max_rss=1 << 30)
        assert caught.value.error_type == "PermissionError"
        assert not str(caught.value).startswith("PermissionError:")
        assert "worker does not read files outside" in str(caught.value)
        assert target not in str(caught.value)
    finally:
        worker.close()


def test_mc6_in_process_pipeline_exception_redacts_path_without_double_type(tmp_path, monkeypatch):
    import fullseye

    image = np.zeros((4, 4), dtype=np.float64)
    store = HandleStore(roots=[str(tmp_path)], max_bytes=1_000_000, thumb_dir=str(tmp_path / "thumbs"))
    source = store.put(image, sort="image", provenance=[])["handle"]
    secret = str(tmp_path / "private" / "input.npy")

    def fail_in_process(*_args, **_kwargs):
        raise PermissionError("cannot read " + secret + " " + "p" * 500)

    monkeypatch.setattr(fullseye, "apply", fail_in_process)
    result = dispatch({
        "jsonrpc": "2.0", "id": 6, "method": "tools/call",
        "params": {"name": "fullseye_pipeline", "arguments": {
            "handle": source,
            "stages": [{"op": "threshold", "a": 0.5, "b": 0.5}],
            "vision": "none"}}}, Catalog.load(), store)
    assert result["result"]["isError"] is True
    stage = result["result"]["structuredContent"]["stages"][0]
    assert stage["error"]["type"] == "PermissionError"
    assert stage["error"]["message"].replace("\\", "/").startswith("cannot read <root>/private/input.npy ")
    assert len(stage["error"]["message"]) == 300
    assert "PermissionError: PermissionError" not in json.dumps(result)
    assert secret not in json.dumps(result)


def test_mc7_in_process_apply_exception_redacts_path_and_bounds_detail(tmp_path, monkeypatch):
    import fullseye

    image = np.zeros((4, 4), dtype=np.float64)
    store = HandleStore(roots=[str(tmp_path)], max_bytes=1_000_000, thumb_dir=str(tmp_path / "thumbs"))
    source = store.put(image, sort="image", provenance=[])["handle"]
    secret = str(tmp_path / "private" / "input.npy")

    def fail_in_process(*_args, **_kwargs):
        raise PermissionError("cannot read " + secret + " " + "r" * 500)

    monkeypatch.setattr(fullseye, "apply", fail_in_process)
    result = dispatch({
        "jsonrpc": "2.0", "id": 7, "method": "tools/call",
        "params": {"name": "fullseye_apply", "arguments": {
            "handle": source, "op": "threshold", "a": 0.5, "b": 0.5,
            "vision": "none"}}}, Catalog.load(), store)
    payload = json.dumps(result, ensure_ascii=False)
    assert result["result"]["isError"] is True
    error = result["result"]["structuredContent"]["error"]
    assert error["type"] == "PermissionError"
    assert error["message"].replace("\\", "/").startswith("cannot read <root>/private/input.npy ")
    assert len(error["message"]) == 400
    assert secret not in payload
    assert "PermissionError: PermissionError" not in payload


def test_mc8_in_process_apply_degraded_event_redacts_path_in_record_and_text(tmp_path, monkeypatch):
    import backend_safe
    import fullseye

    image = np.zeros((4, 4), dtype=np.float64)
    store = HandleStore(roots=[str(tmp_path)], max_bytes=1_000_000, thumb_dir=str(tmp_path / "thumbs"))
    source = store.put(image, sort="image", provenance=[]) ["handle"]
    secret = str(tmp_path / "private" / "input.npy")

    def degraded_apply(arr, *_args, **_kwargs):
        backend_safe.record("threshold", PermissionError("cannot read " + secret), source="op")
        return arr

    backend_safe.clear_fallbacks()
    monkeypatch.setattr(fullseye, "apply", degraded_apply)
    try:
        result = dispatch({
            "jsonrpc": "2.0", "id": 8, "method": "tools/call",
            "params": {"name": "fullseye_apply", "arguments": {
                "handle": source, "op": "threshold", "a": 0.5, "b": 0.5,
                "allow_degraded": True, "vision": "none"}}}, Catalog.load(), store)
    finally:
        backend_safe.clear_fallbacks()
    payload = json.dumps(result, ensure_ascii=False)
    assert result["result"]["isError"] is False
    event = result["result"]["structuredContent"]["degraded"][0]
    assert event["error"].replace("\\", "/") == "PermissionError: cannot read <root>/private/input.npy"
    assert "劣化 1 件" in result["result"]["content"][0]["text"]
    assert secret not in payload


@pytest.fixture
def mc5_bad_files(tmp_path):
    root = tmp_path / "private-root"
    root.mkdir()
    files = {
        "bad_png": b"not an image",
        "truncated_png": b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR",
        "truncated_jpeg": b"\xff\xd8\xff\xe0\x00\x10JFIF",
        "npy_magic": b"not an npy file",
        "npy_truncated": b"\x93NUMPY\x01\x00",
    }
    paths = {}
    for name, payload in files.items():
        suffix = ".npy" if name.startswith("npy_") else ".png" if "png" in name else ".jpg"
        path = root / (name + suffix)
        path.write_bytes(payload)
        paths[name] = path
    object_path = root / "npy_unreadable.npy"
    np.save(object_path, np.array([{"not": "numeric"}], dtype=object), allow_pickle=True)
    paths["npy_unreadable"] = object_path
    return tmp_path, root, paths


@pytest.mark.parametrize("tool", ["fullseye_load_image", "fullseye_load_stack"])
@pytest.mark.parametrize("kind", ["bad_png", "truncated_png", "truncated_jpeg",
                                   "npy_magic", "npy_truncated", "npy_unreadable"])
def test_mc5_all_loader_error_paths_are_redacted_in_call_and_dispatch(tool, kind, mc5_bad_files):
    tmp_path, root, paths = mc5_bad_files
    cat = Catalog.load()
    store = HandleStore(roots=[str(root)], thumb_dir=str(tmp_path / "thumbs"))
    path = paths[kind]
    for supplied_path in (str(path), path.name):
        arguments = ({"path": supplied_path, "vision": "none"} if tool.endswith("image") else
                     {"paths": [supplied_path], "sort": "images"})
        with pytest.raises(Exception) as caught:
            call_tool(tool, arguments, cat, store)
        message = str(caught.value)
        assert str(path) not in message
        assert str(tmp_path) not in message
        assert "<root>/" + path.name in message

        response = dispatch({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": tool, "arguments": arguments}}, cat, store)
        payload = json.dumps(response, ensure_ascii=False)
        assert response["error"]["code"] == -32602
        assert str(path) not in payload
        assert str(tmp_path) not in payload
        assert "<root>/" + path.name in payload


def test_mc4_inspect_normalizes_nested_primitive_values_without_new_handles(tmp_path):
    cat = Catalog.load()
    store = HandleStore(roots=[], max_bytes=1_000_000, thumb_dir=str(tmp_path))
    value = (np.array([1, 2], dtype=np.int64), {"score": np.float64(1.5)},
             np.complex64(2 + 3j))
    handle = store.put(value, sort="primitive", provenance=[])["handle"]
    alive = store.stats()["alive"]

    result = call_tool("fullseye_inspect", {"handle": handle, "vision": "none"},
                       cat, store)
    assert not result.get("isError")
    assert store.stats()["alive"] == alive
    assert result["structuredContent"]["value"] == [[1, 2], {"score": 1.5},
                                                       {"re": 2.0, "im": 3.0}]


def test_mc4_inspect_maps_nonfinite_values_to_null_and_records_them(tmp_path):
    cat = Catalog.load()
    store = HandleStore(roots=[], max_bytes=1_000_000, thumb_dir=str(tmp_path))
    handle = store.put((np.array([np.nan]), np.float64(np.inf)), sort="primitive",
                       provenance=[])["handle"]
    result = call_tool("fullseye_inspect", {"handle": handle, "vision": "none"}, cat, store)
    structured = result["structuredContent"]
    assert structured["value"] == [[None], None]
    assert structured["non_finite"] == ["value[0][0]", "value[1]"]
    json.dumps(structured, allow_nan=False)


def test_mc4_large_inspect_value_is_dropped_before_list_materialization(tmp_path):
    cat = Catalog.load()
    store = HandleStore(roots=[], max_bytes=10_000_000, thumb_dir=str(tmp_path))
    handle = store.put((np.arange(10_000, dtype=np.int64),), sort="primitive",
                       provenance=[])["handle"]
    result = call_tool("fullseye_inspect", {"handle": handle, "vision": "none"},
                       cat, store, max_structured_bytes=512)
    assert "structuredContent" not in result
    assert result["_meta"]["fullseye"]["structured_dropped"] is True
    assert result["_meta"]["fullseye"]["limit"] == 512
    assert "omitted" in result["content"][0]["text"]


def test_mc4_serialization_guard_converts_unserializable_response_to_internal_error():
    out = io.BytesIO()
    write_message(out, {"jsonrpc": "2.0", "id": 7,
                        "result": {"value": np.array([1])}}, framing="lines")
    response = json.loads(out.getvalue())
    assert response["error"]["code"] == -32603


@pytest.mark.parametrize("value", [
    {np.int64(1): "numpy key"},
    {np.bool_(True): "numpy bool key"},
    {(1, 2): "tuple key"},
])
def test_mc5_inspect_unrepresentable_keys_is_fail_soft(value, tmp_path):
    store = HandleStore(roots=[], max_bytes=1_000_000, thumb_dir=str(tmp_path))
    handle = store.put(value, sort="primitive", provenance=[]) ["handle"]
    result = call_tool("fullseye_inspect", {"handle": handle, "vision": "none"},
                       Catalog.load(), store)
    assert result.get("isError") is not True
    assert result["structuredContent"]["value"] == {str(key): value[key] for key in value}
    json.dumps(result["structuredContent"], allow_nan=False)
    response = dispatch({
        "jsonrpc": "2.0", "id": 8, "method": "tools/call",
        "params": {"name": "fullseye_inspect",
                    "arguments": {"handle": handle, "vision": "none"}}},
        Catalog.load(), store)
    assert response.get("error") is None, response
    output = io.BytesIO()
    write_message(output, response, framing="lines")
    assert json.loads(output.getvalue()) == response


def test_mc5_inspect_cyclic_value_is_fail_soft(tmp_path):
    value = []
    value.append(value)
    store = HandleStore(roots=[], max_bytes=1_000_000, thumb_dir=str(tmp_path))
    handle = store.put(value, sort="primitive", provenance=[]) ["handle"]
    result = call_tool("fullseye_inspect", {"handle": handle, "vision": "none"},
                       Catalog.load(), store)
    assert result.get("isError") is not True
    assert "structuredContent" not in result
    assert result["_meta"]["fullseye"]["structured_dropped"] is True
    response = dispatch({
        "jsonrpc": "2.0", "id": 9, "method": "tools/call",
        "params": {"name": "fullseye_inspect",
                    "arguments": {"handle": handle, "vision": "none"}}},
        Catalog.load(), store)
    assert response.get("error") is None, response
    output = io.BytesIO()
    write_message(output, response, framing="lines")
    assert json.loads(output.getvalue()) == response


@pytest.mark.parametrize("value", [1.5, {"answer": 3}])
def test_mc5_existing_float_and_dict_inspect_shapes_remain_stable(value, tmp_path):
    store = HandleStore(roots=[], max_bytes=1_000_000, thumb_dir=str(tmp_path))
    handle = store.put(value, sort="primitive", provenance=[]) ["handle"]
    result = call_tool("fullseye_inspect", {"handle": handle, "vision": "none"},
                       Catalog.load(), store)
    assert result["structuredContent"]["value"] == value


def test_mc5_dispatch_inspect_can_be_serialized_on_the_wire(tmp_path):
    store = HandleStore(roots=[], max_bytes=1_000_000, thumb_dir=str(tmp_path))
    handle = store.put({"answer": 3}, sort="primitive", provenance=[]) ["handle"]
    response = dispatch({
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "fullseye_inspect",
                    "arguments": {"handle": handle, "vision": "none"}}},
        Catalog.load(), store)
    output = io.BytesIO()
    write_message(output, response, framing="lines")
    assert json.loads(output.getvalue()) == response


def test_mc5_pipeline_fit_plane_value_handle_can_be_inspected_via_dispatch(tmp_path):
    points = np.array([[x, y, 0.5 * x + 0.2 * y + 1.0]
                       for x, y in ((0, 0), (1, 0), (0, 1), (1, 1), (2, 0), (0, 2))])
    store = HandleStore(roots=[], max_bytes=10_000_000, thumb_dir=str(tmp_path))
    source = store.put(points, sort="points", provenance=[]) ["handle"]
    pipeline = dispatch({
        "jsonrpc": "2.0", "id": 4, "method": "tools/call",
        "params": {"name": "fullseye_pipeline",
                    "arguments": {"handle": source,
                                  "stages": [{"op": "fit_plane_3d"}],
                                  "vision": "none"}}}, Catalog.load(), store)
    assert pipeline["result"]["isError"] is False, pipeline
    value_handle = pipeline["result"]["structuredContent"]["stages"][0]["value_handle"]
    inspected = dispatch({
        "jsonrpc": "2.0", "id": 5, "method": "tools/call",
        "params": {"name": "fullseye_inspect",
                    "arguments": {"handle": value_handle, "vision": "none"}}},
        Catalog.load(), store)
    assert inspected["result"]["isError"] is False, inspected
    assert inspected["result"]["structuredContent"]["value"][-1] < 1e-6


def test_mc5_tool_result_drops_nan_structured_content_without_rpc_failure():
    result = tool_result("ok", {"value": float("nan")})
    assert result["isError"] is False
    assert "structuredContent" not in result
    assert result["_meta"]["fullseye"]["structured_dropped"] is True
    json.dumps(result, allow_nan=False)
