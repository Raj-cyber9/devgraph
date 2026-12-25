from .base import add_class, add_function, add_import, finish, iter_nodes, leading_doc, new_result, text


def _args(params, src):
    out = []
    if params is None:
        return out
    for c in params.named_children:
        if c.type in ("parameter_declaration", "variadic_parameter_declaration"):
            out.extend(text(n, src) for n in c.children_by_field_name("name"))
    return out


def _receiver_type(fn, src):
    recv = fn.child_by_field_name("receiver")
    if recv is None:
        return None
    for p in recv.named_children:
        t = p.child_by_field_name("type")
        if t is None:
            continue
        while t is not None and t.type in ("pointer_type", "generic_type", "parenthesized_type"):
            inner = t.child_by_field_name("type") if t.type == "generic_type" else (t.named_children[0] if t.named_children else None)
            t = inner
        if t is not None:
            return text(t, src)
    return None


def extract(root, src):
    res = new_result("go")
    for node in root.children:
        t = node.type
        if t == "function_declaration":
            nm = node.child_by_field_name("name")
            if nm is not None:
                add_function(res, text(nm, src), node, args=_args(node.child_by_field_name("parameters"), src), doc=leading_doc(node, src))
        elif t == "method_declaration":
            nm = node.child_by_field_name("name")
            if nm is not None:
                add_function(res, text(nm, src), node, args=_args(node.child_by_field_name("parameters"), src),
                             owner=_receiver_type(node, src), doc=leading_doc(node, src))
        elif t == "type_declaration":
            for spec in node.named_children:
                if spec.type not in ("type_spec", "type_alias"):
                    continue
                nm, ty = spec.child_by_field_name("name"), spec.child_by_field_name("type")
                if nm is None:
                    continue
                kind, bases = "type", []
                if ty is not None and ty.type == "struct_type":
                    kind = "struct"
                    for f in iter_nodes(ty):
                        if f.type == "field_declaration" and f.child_by_field_name("name") is None:
                            tt = f.child_by_field_name("type")
                            if tt is not None:  # embedded struct = Go's inheritance
                                bases.append(text(tt, src).lstrip("*").split(".")[-1])
                elif ty is not None and ty.type == "interface_type":
                    kind = "interface"
                add_class(res, text(nm, src), kind, node if len(node.named_children) == 1 else spec, bases=bases,
                          doc=leading_doc(node if len(node.named_children) == 1 else spec, src))

    for n in iter_nodes(root):
        if n.type == "import_spec":
            path = n.child_by_field_name("path")
            if path is not None:
                add_import(res, text(path, src).strip('"`'), [], kind="import")
    return finish(res)
