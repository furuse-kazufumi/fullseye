"""The same helper is written once: copies of a function body must not grow again.

同じ中身の関数を増やさない。同じ直しを何か所にも入れる事になり、1 か所を忘れるため(2026-12-27)。
数え方: 一番外側の関数のうち 4 行以上の物を、説明文と型注釈を除いて比べ、名前まで同じ物を写しとみなす。
"""
import ast
import pathlib
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[1]
#: 今の写しの数。まとめたら下げる。上げない(同じ形でも意味が別なら、違いが分かる名前にする)。
COPIES_TODAY = 125


class _Bare(ast.NodeTransformer):
    def visit_FunctionDef(self, node):
        self.generic_visit(node)
        if ast.get_docstring(node) is not None and len(node.body) > 1:
            node.body = node.body[1:]
        node.returns = None
        return node

    def visit_arg(self, node):
        node.annotation = None
        return node


def copies():
    """``{body: [file:line, ...]}`` of the function bodies that are written more than once."""
    found = defaultdict(list)
    for path in sorted(ROOT.glob("*.py")):
        for node in ast.parse(path.read_text(encoding="utf-8-sig")).body:
            if isinstance(node, ast.FunctionDef):
                place = "%s:%d" % (path.name, node.lineno)
                text = ast.unparse(_Bare().visit(node))
                if text.count("\n") >= 3:
                    found[text].append(place)
    return {text: places for text, places in found.items() if len(places) > 1}


def test_copies_of_the_same_helper_do_not_grow():
    """A new copy fails here: put the body into argcheck / arrayform (or a module of its field) and import it."""
    groups = copies()
    extra = sum(len(places) - 1 for places in groups.values())
    listing = "\n".join("%s: %s" % (text.split("\n")[0], ", ".join(places)) for text, places in groups.items())
    assert extra <= COPIES_TODAY, "%d copies, %d were known:\n%s" % (extra, COPIES_TODAY, listing[:4000])
