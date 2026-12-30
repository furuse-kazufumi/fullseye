"""能力ページの Python をそのまま実行する / Run the Python blocks from capability pages as written."""
from pathlib import Path
import re
import warnings

import pytest


PAGES = Path(__file__).resolve().parents[1] / "docs" / "capabilities"
PYTHON_BLOCK = re.compile(r"^```python[ \t]*\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)
OUTPUT_COMMENT = re.compile(r"# Output: (.+)")

# 標準インストール以外の前提 / Requirements beyond a standard installation.
OPTIONAL = {
    "fix-text-in-images": "requires a system CJK font accepted by glyphops",
}


def _blocks():
    """ブロックごとに分割する / Give each block its own test and working directory."""
    for page in sorted(PAGES.glob("*.md")):
        blocks = PYTHON_BLOCK.findall(page.read_text(encoding="utf-8"))
        assert blocks, f"No Python block in {page.name}"
        for i, block in enumerate(blocks, 1):
            yield pytest.param(page.stem, block, id=f"{page.stem}-{i}")


@pytest.mark.parametrize(("page", "block"), list(_blocks()))
def test_capability_block(page, block, tmp_path, monkeypatch, capsys):
    if page in OPTIONAL:
        import glyphops

        if not glyphops.available_fonts():
            pytest.skip(OPTIONAL[page])

    monkeypatch.chdir(tmp_path)
    with warnings.catch_warnings():
        warnings.filterwarnings("error", message=r"fullseye 2\.0\.0 will not read the template", category=FutureWarning)
        exec(compile(block, f"{page}.md", "exec"), {"__name__": "__main__"})
    stdout = capsys.readouterr().out

    # 出力の順番と符号も照合し、配列表示の空白だけを無視する。
    # Check output order and signs. Ignore differences in array whitespace.
    lines = iter(" ".join(line.split()) for line in stdout.splitlines())
    for expected in OUTPUT_COMMENT.findall(block):
        assert " ".join(expected.split()) in lines, stdout
