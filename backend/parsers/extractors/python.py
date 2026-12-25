from .base import add_class, add_function, add_import, clip, finish, first_line, iter_nodes, new_result, text

# Statement containers we descend into so classes/functions declared inside
# `if`, `try`, `with`... are still found. Function bodies are deliberately not
# entered: nested helper functions are noise in an architecture graph.
CONTAINERS = {
    "module", "block", "if_statement", "elif_clause", "else_clause", "try_statement",
    "except_clause", "except_group_clause", "finally_clause", "with_statement",
    "for_statement", "while_statement", "match_statement", "case_clause",
}


def _docstring(body, src):
    if body is None or not body.named_children:
        return ""
    first = body.named_children[0]
    if first.type == "expression_statement" and first.named_children and first.named_children[0].type == "string":
        s = text(first.named_children[0], src).strip()
        s = s.lstrip("rRbBuUfF").strip("\"'").strip()
        return first_line(s)
    return ""


def _bases(cls, src):
    out = []
    sc = cls.child_by_field_name("superclasses")
    if sc is None:
        return out
    for c in sc.named_children:
        if c.type in ("identifier", "attribute"):
            out.append(text(c, src))
        elif c.type == "subscript":  # Generic[T], Base[int]
            v = c.child_by_field_name("value")
            if v is not None:
                out.append(text(v, src))
    return out


def _args(fn, src):
    params = fn.child_by_field_name("parameters")
    out = []
    if params is None:
        return out
    for c in params.named_children:
        t = c.type
        if t == "identifier":
            out.append(text(c, src))
        elif t in ("default_parameter", "typed_default_parameter"):
            n = c.child_by_field_name("name")
            if n is not None:
                out.append(text(n, src))
        elif t == "typed_parameter" and c.named_children:
            out.append(text(c.named_children[0], src))
        elif t in ("list_splat_pattern", "dictionary_splat_pattern"):
            out.append(text(c, src))
    return out


def extract(root, src):
    res = new_result("python")
    stack = [(c, None) for c in root.children]

    def define(d, anchor, decorators, owner):
        name_node = d.child_by_field_name("name")
        if name_node is None:
            return
        name = text(name_node, src)
        body = d.child_by_field_name("body")
        doc = _docstring(body, src)
        if d.type == "class_definition":
            add_class(res, name, "class", anchor, bases=_bases(d, src), decorators=decorators, doc=doc)
            if body is not None:
                stack.extend((c, name) for c in body.children)
        else:
            add_function(res, name, anchor, args=_args(d, src), owner=owner, decorators=decorators,
                         is_async=any(c.type == "async" for c in d.children), doc=doc)

    while stack:
        node, owner = stack.pop()
        t = node.type
        if t == "decorated_definition":
            decorators = [clip(text(c, src)) for c in node.children if c.type == "decorator"]
            d = node.child_by_field_name("definition")
            if d is not None:
                define(d, node, decorators, owner)
        elif t in ("function_definition", "class_definition"):
            define(node, node, [], owner)
        elif t in CONTAINERS:
            stack.extend((c, owner) for c in node.children)

    # imports can live anywhere (inside functions, try/except ImportError...)
    for n in iter_nodes(root):
        if n.type == "import_statement":
            for item in n.children_by_field_name("name"):
                target = item.child_by_field_name("name") if item.type == "aliased_import" else item
                add_import(res, text(target, src), kind="import")
        elif n.type == "import_from_statement":
            mod = n.child_by_field_name("module_name")
            if mod is None:
                continue
            module = text(mod, src)
            names = []
            for item in n.children_by_field_name("name"):
                target = item.child_by_field_name("name") if item.type == "aliased_import" else item
                names.append(text(target, src))
            if any(c.type == "wildcard_import" for c in n.children):
                names.append("*")
            add_import(res, module, names, kind="from", local=module.startswith("."))
    return finish(res)
