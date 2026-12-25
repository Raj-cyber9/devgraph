from .base import add_class, add_function, add_import, clip, finish, iter_nodes, leading_doc, new_result, text

TYPE_DECLS = {
    "class_declaration": "class", "interface_declaration": "interface", "enum_declaration": "enum",
    "record_declaration": "record", "annotation_type_declaration": "annotation",
}
METHOD_DECLS = {"method_declaration", "constructor_declaration", "compact_constructor_declaration"}
BODY_TYPES = {"class_body", "interface_body", "enum_body", "enum_body_declarations", "annotation_type_body", "record_body"}


def _annotations(node, src):
    out = []
    for c in node.children:
        if c.type == "modifiers":
            out.extend(clip(text(a, src)) for a in c.children if a.type in ("marker_annotation", "annotation"))
    return out


def _type_names(node, src):
    out = []
    for c in node.named_children:
        if c.type == "type_list":
            out.extend(_type_names(c, src))
        elif c.type == "generic_type":
            inner = c.named_children[0] if c.named_children else None
            if inner is not None:
                out.append(text(inner, src).split(".")[-1])
        elif c.type in ("type_identifier", "scoped_type_identifier"):
            out.append(text(c, src).split(".")[-1])
    return out


def _bases(node, src):
    out = []
    for c in node.children:
        if c.type in ("superclass", "super_interfaces", "extends_interfaces"):
            out.extend(_type_names(c, src))
    return out


def _args(params, src):
    out = []
    if params is None:
        return out
    for c in params.named_children:
        if c.type == "formal_parameter":
            n = c.child_by_field_name("name")
            if n is not None:
                out.append(text(n, src))
        elif c.type == "spread_parameter":
            for d in c.named_children:
                if d.type == "variable_declarator":
                    n = d.child_by_field_name("name")
                    if n is not None:
                        out.append("..." + text(n, src))
    return out


def extract(root, src):
    res = new_result("java")
    stack = [(c, None) for c in root.children]
    while stack:
        node, owner = stack.pop()
        t = node.type
        if t in TYPE_DECLS:
            nm = node.child_by_field_name("name")
            if nm is None:
                continue
            name = text(nm, src)
            add_class(res, name, TYPE_DECLS[t], node, bases=_bases(node, src), decorators=_annotations(node, src), doc=leading_doc(node, src))
            body = node.child_by_field_name("body")
            if body is not None:
                stack.extend((c, name) for c in body.children)
        elif t in METHOD_DECLS:
            nm = node.child_by_field_name("name")
            if nm is not None:
                add_function(res, text(nm, src), node, args=_args(node.child_by_field_name("parameters"), src),
                             owner=owner, decorators=_annotations(node, src), doc=leading_doc(node, src))
        elif t in BODY_TYPES:
            stack.extend((c, owner) for c in node.children)

    for n in iter_nodes(root):
        if n.type == "import_declaration":
            ident = next((c for c in n.children if c.type in ("scoped_identifier", "identifier")), None)
            if ident is None:
                continue
            module = text(ident, src)
            if any(c.type == "asterisk" for c in n.children):
                module += ".*"
            add_import(res, module, [], kind="import")
    return finish(res)
