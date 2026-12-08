"""Static gates for C ABI exception boundaries / C ABI 例外境界の静的門。"""

from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "native" / "fullseye_c_api.cpp"
MIN_FS_API_FUNCTIONS = 48

# These are the operations that can allocate or throw in the pre-try scan.
# The noexcept validation helpers (set_error, valid_utf8 and
# legacy_c_string_bytes) are intentionally not in this list.
RISKY_PRETRY_PATTERNS = (
    "std::string",
    "std::vector",
    "std::unordered",
    "std::make_unique",
    "std::make_shared",
    "copy_text_span",
    ".assign(",
    ".push_back(",
    ".emplace_back(",
    "new ",
)


def _body_end(source: str, opening: int) -> int:
    depth = 1
    quote = None
    escaped = False
    line_comment = False
    block_comment = False
    i = opening
    while i < len(source):
        char = source[i]
        next_char = source[i + 1] if i + 1 < len(source) else ""
        if line_comment:
            if char == "\n":
                line_comment = False
        elif block_comment:
            if char == "*" and next_char == "/":
                block_comment = False
                i += 1
        elif quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char == "/" and next_char == "/":
            line_comment = True
            i += 1
        elif char == "/" and next_char == "*":
            block_comment = True
            i += 1
        elif char in ('"', "'"):
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise AssertionError("unterminated FS_API function body")


def _functions() -> list[tuple[str, str]]:
    source = SOURCE.read_text(encoding="utf-8")
    pattern = re.compile(
        r"FS_API\s+[^;{}]+?\s+FS_CALL\s+(\w+)\s*\([^;{}]*?\)\s*\{", re.S
    )
    functions = []
    for match in pattern.finditer(source):
        end = _body_end(source, match.end())
        functions.append((match.group(1), source[match.end():end]))
    return functions


def _pre_try(body: str) -> str:
    return body.split("try {", 1)[0]


def test_every_exported_c_function_is_present_before_the_boundary_scan():
    functions = _functions()
    assert len(functions) >= MIN_FS_API_FUNCTIONS, len(functions)
    violations = {
        name: [pattern for pattern in RISKY_PRETRY_PATTERNS if pattern in _pre_try(body)]
        for name, body in functions
    }
    violations = {name: patterns for name, patterns in violations.items() if patterns}
    assert not violations, violations


def test_the_static_guard_catches_the_known_regression_shape():
    seeded = """
    FS_API fs_status_t FS_CALL seeded(const char *text) {
        std::string json(text);
        try { return FS_OK; } catch (...) { return FS_E_INTERNAL; }
    }
    """
    assert "std::string" in [
        pattern for pattern in RISKY_PRETRY_PATTERNS if pattern in _pre_try(seeded)
    ]
