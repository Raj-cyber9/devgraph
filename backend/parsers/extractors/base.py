"""Helpers shared by every language extractor.

Every extractor returns the same shape, so the graph layer never has to care
which language a file was written in:

    {
      "language": "python",
      "imports":   [{"module", "names", "kind", "local"}],
      "classes":   [{"name", "kind", "line", "end_line", "base_classes", "decorators", "doc"}],
      "functions": [{"name", "qualname", "owner", "line", "end_line", "args",
                     "decorators", "is_method", "is_async", "doc"}],
    }

`owner` is the name of the enclosing class (or the receiver type for Go/Rust/C++
methods that are defined outside the class body). The graph builder uses it to
create HAS_METHOD edges.
"""

MAX_DOC = 160
_SKIP_COMMENT_PREFIXES = ("eslint", "@ts-", "nolint", "noqa", "type:", "pylint", "prettier", "istanbul", "go:", "#!")


def text(node, src: bytes) -> str:
    return src[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def clip(s: str, n: int = 120) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


def iter_nodes(root):
    """Depth-first walk over every node without recursion (deep ASTs are common
    in generated code and would overflow Python's recursion limit)."""
    cursor = root.walk()
    descended = True
    while True:
        if descended:
            yield cursor.node
            descended = cursor.goto_first_child()
            if descended:
                continue
        if cursor.goto_next_sibling():
            descended = True
        elif cursor.goto_parent():
            descended = False
        else:
            return


def first_line(s: str) -> str:
    for line in s.splitlines():
        line = line.strip()
        if line:
            return clip(line, MAX_DOC)
    return ""


def leading_doc(node, src: bytes) -> str:
    """First meaningful line of the comment block directly above `node`."""
    blocks = []
    expected_row = node.start_point[0]
    prev = node.prev_sibling
    while prev is not None and "comment" in prev.type and prev.end_point[0] >= expected_row - 1:
        blocks.insert(0, text(prev, src))
        expected_row = prev.start_point[0]
        prev = prev.prev_sibling
    for raw in blocks:
        for line in raw.splitlines():
            s = line.strip().lstrip("/*#!").strip().rstrip("*/").strip()
            if s and not s.lower().startswith(_SKIP_COMMENT_PREFIXES):
                return clip(s, MAX_DOC)
    return ""


def new_result(language: str) -> dict:
    return {"language": language, "imports": [], "classes": [], "functions": []}


def add_import(res: dict, module: str, names=None, kind: str = "import", local: bool = False) -> None:
    module = (module or "").strip()
    if module:
        res["imports"].append({"module": module, "names": list(names or []), "kind": kind, "local": local})


def add_class(res, name, kind, node, bases=None, decorators=None, doc="") -> None:
    if not name:
        return
    res["classes"].append({
        "name": name,
        "kind": kind,
        "line": node.start_point[0] + 1,
        "end_line": node.end_point[0] + 1,
        "base_classes": list(dict.fromkeys(b for b in (bases or []) if b)),
        "decorators": list(decorators or []),
        "doc": doc,
    })


def add_function(res, name, node, args=None, owner=None, decorators=None, is_async=False, doc="") -> None:
    if not name:
        return
    res["functions"].append({
        "name": name,
        "qualname": f"{owner}.{name}" if owner else name,
        "owner": owner,
        "line": node.start_point[0] + 1,
        "end_line": node.end_point[0] + 1,
        "args": list(args or []),
        "decorators": list(decorators or []),
        "is_method": owner is not None,
        "is_async": bool(is_async),
        "doc": doc,
    })


def finish(res: dict) -> dict:
    res["classes"].sort(key=lambda c: c["line"])
    res["functions"].sort(key=lambda f: f["line"])
    return res
