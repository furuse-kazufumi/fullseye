"""Data-kind names on the MCP wire / MCP のデータ種の名前と互換通知。"""

import json

from _data_kind import MISSING, PORT_NAMES, _deprecation_notice, _resolve_alias, _with_kind_keys


DATA_KIND_KEYS_META = "fullseye/dataKindKeys"
_ARGUMENT_NAMES = {"sort": "data_kind", "in_sort": "in_kind", "out_sort": "out_kind",
                   "start_sort": "start_kind", "goal_sort": "goal_kind"}
_RESPONSE_NAMES = {**_ARGUMENT_NAMES, **PORT_NAMES, "input_sort": "input_kind",
                   "output_sort": "output_kind", "sorts": "data_kinds",
                   "output_sorts": "output_kinds", "expected_sorts": "expected_kinds"}

# These fields hold server metadata. Payloads, literal values and params can
# contain application keys. / サーバーのメタデータだけをたどり、値や引数の木には入らない。
_METADATA_CHILDREN = frozenset({"ops", "retry_ops", "recipes", "alternatives", "cards", "card",
                                "variants", "candidates", "validation", "pipeline", "stages", "steps",
                                "inputs", "outputs", "input", "output", "errors", "error",
                                "description", "sort", "sorts", "plans", "dag", "windows", "handles", "field_handles",
                                "preview", "device", "device_decision", "acceleration"})


def _alias_pairs(schema):
    properties = schema.get("properties", {})
    return [(old, new) for old, new in _ARGUMENT_NAMES.items() if new in properties]


def _describes_data_kind(schema):
    return "data_kind" in schema.get("properties", {}).get("kind", {}).get("enum", ())


def note_legacy(notices, old, new):
    """Collect a structured notice / 旧名の通知をメタデータ用に集める。"""
    notice = _deprecation_notice("mcp", old, new)
    if notice is not None:
        notices.append(notice)


def normalize_arguments(schema, args, notices):
    """Normalize before strict validation / 厳密なスキーマ検査の前に新旧の引数を照合する。"""
    if not isinstance(args, dict):
        return args, False
    normalized = dict(args)
    pairs = _alias_pairs(schema)
    for old, new in pairs:
        if old in args:
            note_legacy(notices, old, new)
    for old, new in pairs:
        if old in args:
            normalized[new] = _resolve_alias(old, new, normalized.pop(old), args.get(new, MISSING))
    describes_kind = _describes_data_kind(schema)
    if describes_kind and args.get("kind") == "sort":
        note_legacy(notices, "sort", "data_kind")
        normalized["kind"] = "data_kind"
    preferred = any(new in args for _, new in pairs) or (describes_kind and args.get("kind") == "data_kind")
    return normalized, preferred


def schema_with_legacy_names(schema):
    """Advertise either spelling for required fields / 必須の引数には新旧どちらも広告する。"""
    pairs = _alias_pairs(schema)
    describes_kind = _describes_data_kind(schema)
    if not (pairs or describes_kind):
        return schema
    properties = dict(schema["properties"])
    required = list(schema.get("required", ()))
    all_of = list(schema.get("allOf", ()))
    for old, new in pairs:
        properties[old] = {**properties[new], "deprecated": True, "description": f"Deprecated. Use {new}."}
        if new in required:
            required.remove(new)
            all_of.append({"anyOf": [{"required": [new]}, {"required": [old]}]})
    if describes_kind:
        properties["kind"] = dict(properties["kind"], enum=[*properties["kind"]["enum"], "sort"])
    out = dict(schema, properties=properties)
    if "required" in schema:
        out["required"] = required
    if all_of:
        out["allOf"] = all_of
    return out


def attach_notices(result, notices):
    """Attach notices to MCP metadata / MCP のメタデータに通知を付ける。"""
    if notices:
        result.setdefault("_meta", {}).setdefault("fullseye", {})["deprecations"] = notices
    return result


def _kind_metadata(value):
    if isinstance(value, list):
        return [_kind_metadata(item) for item in value]
    if isinstance(value, dict):
        fields = {key: _kind_metadata(item) if key in _METADATA_CHILDREN else item for key, item in value.items()}
        return _with_kind_keys(fields, _RESPONSE_NAMES)
    return value


def _envelope_view(value):
    if isinstance(value, dict):
        return _with_kind_keys(value, {"fullseye_sort": "fullseye_data_kind"})
    return value


def publish_kind_keys(name, result, byte_limit):
    """Add requested metadata aliases within the result budget / 応答の上限内でデータ種の鍵を足す。"""
    body = result.get("structuredContent")
    if body is None:
        return result
    if name == "fullseye_export_json":
        updated = _envelope_view(body)
    else:
        updated = _kind_metadata(body)
        if name == "fullseye_import_json" and "value" in updated:
            updated["value"] = _envelope_view(updated["value"])
        if name in {"fullseye_apply", "fullseye_inspect", "fullseye_pipeline"} and "json" in updated:
            updated["json"] = _envelope_view(updated["json"])
    length = len(json.dumps(updated, ensure_ascii=False).encode("utf-8"))
    if length <= byte_limit:
        result["structuredContent"] = updated
    else:
        del result["structuredContent"]
        result["content"][0]["text"] += f"\n\n(structuredContent omitted: {length} bytes exceeds the {byte_limit}-byte limit)"
        result.setdefault("_meta", {}).setdefault("fullseye", {}).update(
            structured_dropped=True, bytes=length, limit=byte_limit)
    return result
