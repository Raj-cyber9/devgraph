"""JavaScript, JSX, TypeScript and TSX share one extractor: the TypeScript
grammar is a superset of the JavaScript one."""
from .base import add_class, add_function, add_import, clip, finish, iter_nodes, new_result, text

FUNC_VALUES = {"arrow_function", "function_expression", "function", "generator_function"}
CLASS_NODES = {"class_declaration", "abstract_class_declaration", "class"}
CONTAINERS = {
    "statement_block", "if_statement", "else_clause", "try_statement", "catch_clause", "finally_clause",
    "for_statement", "for_in_statement", "while_statement", "do_statement", "switch_statement",
    "switch_body", "switch_case", "switch_default", "labeled_statement", "ambient_declaration",
}
METHOD_NODES = {"method_definition", "method_signature", "abstract_method_signature"}
FIELD_NODES = {"field_definition", "public_field_definition"}


def _unquote(s: str) -> str:
    return s.strip().strip("\"'`")


def _args(params, src):
    out = []
    if params is None:
        return out
    for c in params.named_children:
        t = c.type
        if t == "identifier":
            out.append(text(c, src))
        elif t in ("required_parameter", "optional_parameter"):
            p = c.child_by_field_name("pattern")
            if p is not None:
                out.append(text(p, src) if p.type in ("identifier", "rest_pattern") else "{…}")
        elif t == "assignment_pattern":
            left = c.child_by_field_name("left")
            if left is not None:
                out.append(text(left, src) if left.type == "identifier" else "{…}")
        elif t == "rest_pattern":
            out.append(text(c, src))
        elif t in ("object_pattern", "array_pattern"):
            out.append("{…}")
    return out


def _type_name(n, src):
    if n.type == "generic_type":
        inner = n.child_by_field_name("name") or (n.named_children[0] if n.named_children else None)
        return text(inner, src) if inner is not None else ""
    return text(n, src)


def _bases(cls, src):
    out = []
    for ch in cls.children:
        if ch.type == "class_heritage":
            for h in ch.children:
                if h.type in ("extends_clause", "implements_clause"):
                    for x in h.named_children:
                        if x.type in ("identifier", "type_identifier", "member_expression", "nested_type_identifier", "generic_type"):
                            out.append(_type_name(x, src))
                elif h.type in ("identifier", "member_expression"):
                    out.append(text(h, src))
                elif h.type == "call_expression":  # mixins: class A extends Mixin(B)
                    f = h.child_by_field_name("function")
                    if f is not None:
                        out.append(text(f, src))
        elif ch.type == "extends_type_clause":  # interface A extends B, C
            out.extend(_type_name(x, src) for x in ch.named_children if x.type in ("type_identifier", "generic_type", "nested_type_identifier"))
    return out


def extract(root, src, language="javascript"):
    res = new_result(language)
    # (node, owner, anchor): anchor is the outer node whose range/leading comment
    # describe the declaration (e.g. the `export` statement around it).
    stack = [(c, None, c) for c in root.children]

    def fn_from(name, value, anchor, owner, node_for_range=None):
        add_function(res, name, node_for_range or anchor, args=_args(value.child_by_field_name("parameters"), src)
                     if value.child_by_field_name("parameters") is not None else _single_param(value, src),
                     owner=owner, is_async=any(c.type == "async" for c in value.children),
                     doc=_doc(anchor))

    def _single_param(value, src):  # x => x
        p = value.child_by_field_name("parameter")
        return [text(p, src)] if p is not None else []

    from .base import leading_doc

    def _doc(anchor):
        return leading_doc(anchor, src)

    def klass(node, anchor, name=None):
        name = name or (text(node.child_by_field_name("name"), src) if node.child_by_field_name("name") is not None else "default")
        add_class(res, name, "class", anchor, bases=_bases(node, src), doc=_doc(anchor))
        body = node.child_by_field_name("body")
        if body is not None:
            stack.extend((c, name, c) for c in body.children)

    while stack:
        node, owner, anchor = stack.pop()
        t = node.type

        if t == "export_statement":
            decl = node.child_by_field_name("declaration")
            val = node.child_by_field_name("value")
            if decl is not None:
                stack.append((decl, owner, node))
            elif val is not None:
                if val.type in FUNC_VALUES:
                    nm = val.child_by_field_name("name")
                    fn_from(text(nm, src) if nm is not None else "default", val, node, None)
                elif val.type in CLASS_NODES:
                    klass(val, node)

        elif t in CLASS_NODES and owner is None:
            klass(node, anchor)

        elif t == "interface_declaration":
            name = text(node.child_by_field_name("name"), src)
            add_class(res, name, "interface", anchor, bases=_bases(node, src), doc=_doc(anchor))
            body = node.child_by_field_name("body")
            if body is not None:
                stack.extend((c, name, c) for c in body.children)

        elif t == "enum_declaration":
            add_class(res, text(node.child_by_field_name("name"), src), "enum", anchor, doc=_doc(anchor))

        elif t in ("function_declaration", "generator_function_declaration"):
            nm = node.child_by_field_name("name")
            if nm is not None:
                fn_from(text(nm, src), node, anchor, None)

        elif t in ("lexical_declaration", "variable_declaration"):
            for d in node.named_children:
                if d.type != "variable_declarator":
                    continue
                nm, val = d.child_by_field_name("name"), d.child_by_field_name("value")
                if nm is None or val is None or nm.type != "identifier":
                    continue
                if val.type in FUNC_VALUES:
                    fn_from(text(nm, src), val, anchor, None, node_for_range=anchor)
                elif val.type in CLASS_NODES:
                    klass(val, anchor, name=text(nm, src))

        elif t in METHOD_NODES and owner is not None:
            nm = node.child_by_field_name("name")
            if nm is not None:
                add_function(res, text(nm, src), node, args=_args(node.child_by_field_name("parameters"), src), owner=owner,
                             is_async=any(c.type == "async" for c in node.children), doc=_doc(node))

        elif t in FIELD_NODES and owner is not None:  # handler = () => {...}
            nm = node.child_by_field_name("name") or node.child_by_field_name("property")
            val = node.child_by_field_name("value")
            if nm is not None and val is not None and val.type in FUNC_VALUES:
                fn_from(text(nm, src), val, node, owner)

        elif t == "expression_statement" and node.named_children and node.named_children[0].type in ("internal_module", "module"):
            stack.append((node.named_children[0], owner, anchor))  # TS: namespace Foo { ... }

        elif t == "expression_statement" and node.named_children and node.named_children[0].type == "assignment_expression":
            # CommonJS style:  exports.foo = function () {}   /   Foo.prototype.bar = () => {}   /   app.use = function use() {}
            asg = node.named_children[0]
            left, right = asg.child_by_field_name("left"), asg.child_by_field_name("right")
            if left is not None and right is not None and right.type in FUNC_VALUES and left.type == "member_expression":
                prop, obj = left.child_by_field_name("property"), left.child_by_field_name("object")
                full = text(left, src)
                if full in ("module.exports", "exports"):
                    nm = right.child_by_field_name("name")
                    fn_from(text(nm, src) if nm is not None else "default", right, node, None)
                elif prop is not None and obj is not None:
                    parts = [p for p in text(obj, src).split(".") if p != "prototype"]
                    own = parts[-1] if parts and parts[-1] not in ("module", "exports") else None
                    fn_from(text(prop, src), right, node, own)

        elif t in ("internal_module", "module"):
            body = node.child_by_field_name("body")
            if body is not None:
                stack.extend((c, owner, c) for c in body.children)

        elif t in CONTAINERS:
            stack.extend((c, owner, c) for c in node.children)

    for n in iter_nodes(root):
        t = n.type
        if t == "import_statement":
            source = n.child_by_field_name("source")
            if source is None:
                continue
            module = _unquote(text(source, src))
            names = []
            for clause in n.children:
                if clause.type != "import_clause":
                    continue
                for c in clause.children:
                    if c.type == "identifier":
                        names.append(text(c, src))
                    elif c.type == "named_imports":
                        for spec in c.named_children:
                            nm = spec.child_by_field_name("name")
                            if nm is not None:
                                names.append(text(nm, src))
                    elif c.type == "namespace_import":
                        names.append("*")
            add_import(res, module, names, kind="import", local=module.startswith("."))
        elif t == "export_statement":
            source = n.child_by_field_name("source")
            if source is not None:
                module = _unquote(text(source, src))
                add_import(res, module, [], kind="reexport", local=module.startswith("."))
        elif t == "call_expression":
            fn = n.child_by_field_name("function")
            args = n.child_by_field_name("arguments")
            if fn is None or args is None or not args.named_children:
                continue
            first = args.named_children[0]
            if first.type != "string":
                continue
            if (fn.type == "identifier" and text(fn, src) == "require") or fn.type == "import":
                module = _unquote(text(first, src))
                add_import(res, module, [], kind="require" if fn.type == "identifier" else "dynamic", local=module.startswith("."))
    return finish(res)
