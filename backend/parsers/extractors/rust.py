from .base import add_class, add_function, add_import, clip, finish, iter_nodes, leading_doc, new_result, text

TYPE_ITEMS = {"struct_item": "struct", "enum_item": "enum", "trait_item": "trait", "union_item": "union"}


def _args(params, src):
    out = []
    if params is None:
        return out
    for c in params.named_children:
        if c.type == "self_parameter":
            out.append("self")
        elif c.type == "parameter":
            p = c.child_by_field_name("pattern")
            if p is not None:
                out.append(text(p, src))
    return out


def _impl_type(impl, src):
    t = impl.child_by_field_name("type")
    if t is None:
        return None
    if t.type == "generic_type":
        inner = t.child_by_field_name("type")
        t = inner if inner is not None else t
    return text(t, src).split("::")[-1]


def _attrs(node, src):
    out, prev = [], node.prev_sibling
    while prev is not None and prev.type == "attribute_item":
        out.insert(0, clip(text(prev, src)))
        prev = prev.prev_sibling
    return out


def extract(root, src):
    res = new_result("rust")
    stack = list(root.children)
    pending_traits = []  # (type name, trait name) for `impl Trait for Type`
    while stack:
        node = stack.pop()
        t = node.type
        if t in TYPE_ITEMS:
            nm = node.child_by_field_name("name")
            if nm is not None:
                add_class(res, text(nm, src), TYPE_ITEMS[t], node, decorators=_attrs(node, src), doc=leading_doc(node, src))
                if t == "trait_item":
                    body = node.child_by_field_name("body")
                    if body is not None:
                        for f in body.children:
                            if f.type in ("function_item", "function_signature_item"):
                                fn = f.child_by_field_name("name")
                                if fn is not None:
                                    add_function(res, text(fn, src), f, args=_args(f.child_by_field_name("parameters"), src),
                                                 owner=text(nm, src), doc=leading_doc(f, src))
        elif t == "function_item":
            nm = node.child_by_field_name("name")
            if nm is not None:
                add_function(res, text(nm, src), node, args=_args(node.child_by_field_name("parameters"), src),
                             decorators=_attrs(node, src), is_async=any(c.type == "function_modifiers" and b"async" in src[c.start_byte:c.end_byte] for c in node.children),
                             doc=leading_doc(node, src))
        elif t == "impl_item":
            owner = _impl_type(node, src)
            trait = node.child_by_field_name("trait")
            if owner and trait is not None:
                pending_traits.append((owner, text(trait, src).split("::")[-1].split("<")[0]))
            body = node.child_by_field_name("body")
            if owner and body is not None:
                for f in body.children:
                    if f.type == "function_item":
                        fn = f.child_by_field_name("name")
                        if fn is not None:
                            add_function(res, text(fn, src), f, args=_args(f.child_by_field_name("parameters"), src), owner=owner,
                                         decorators=_attrs(f, src), is_async=any(c.type == "function_modifiers" and b"async" in src[c.start_byte:c.end_byte] for c in f.children),
                                         doc=leading_doc(f, src))
        elif t == "mod_item":
            body = node.child_by_field_name("body")
            if body is not None:
                stack.extend(body.children)
            else:  # `mod foo;` pulls in foo.rs / foo/mod.rs
                nm = node.child_by_field_name("name")
                if nm is not None:
                    add_import(res, text(nm, src), [], kind="mod", local=True)

    by_name = {c["name"]: c for c in res["classes"]}
    for owner, trait in pending_traits:
        if owner in by_name and trait not in by_name[owner]["base_classes"]:
            by_name[owner]["base_classes"].append(trait)

    for n in iter_nodes(root):
        if n.type == "use_declaration":
            arg = n.child_by_field_name("argument")
            if arg is None:
                continue
            if arg.type == "scoped_use_list":
                path = arg.child_by_field_name("path")
                lst = arg.child_by_field_name("list")
                names = [text(x, src) for x in (lst.named_children if lst is not None else [])]
                add_import(res, text(path, src) if path is not None else "", names, kind="use")
            elif arg.type == "use_as_clause":
                path = arg.child_by_field_name("path")
                add_import(res, text(path, src) if path is not None else "", [], kind="use")
            else:
                add_import(res, text(arg, src), [], kind="use")
    return finish(res)
