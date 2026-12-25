"""C and C++."""
import re

from .base import add_class, add_function, add_import, clip, finish, iter_nodes, leading_doc, new_result, text

CLASS_NODES = {"class_specifier": "class", "struct_specifier": "struct", "union_specifier": "union", "enum_specifier": "enum"}
WRAPPERS = {"pointer_declarator", "reference_declarator", "parenthesized_declarator", "array_declarator", "attributed_declarator"}
_TEMPLATE_ARGS = re.compile(r"<[^<>]*>")


def _strip_templates(s: str) -> str:
    prev = None
    while prev != s:
        prev, s = s, _TEMPLATE_ARGS.sub("", s)
    return s


def _unwrap(d):
    """Peel pointer/reference wrappers; returns (function_declarator or None, terminal declarator)."""
    fdecl = None
    while d is not None:
        if d.type == "function_declarator":
            fdecl = fdecl or d
            d = d.child_by_field_name("declarator")
        elif d.type in WRAPPERS:
            nxt = d.child_by_field_name("declarator")
            d = nxt if nxt is not None else (d.named_children[0] if d.named_children else None)
        else:
            break
    return fdecl, d


def _param_names(plist, src):
    out = []
    if plist is None:
        return out
    for p in plist.named_children:
        if p.type in ("parameter_declaration", "optional_parameter_declaration", "variadic_parameter_declaration"):
            _, term = _unwrap(p.child_by_field_name("declarator"))
            if term is not None and term.type in ("identifier", "field_identifier"):
                out.append(text(term, src))
    return out


def _bases(cls, src):
    out = []
    for c in cls.children:
        if c.type == "base_class_clause":
            for b in c.named_children:
                if b.type in ("type_identifier", "qualified_identifier", "template_type"):
                    out.append(_strip_templates(text(b, src)).split("::")[-1])
    return out


def extract(root, src, language="cpp"):
    res = new_result(language)
    stack = [(c, None, c) for c in root.children]

    def func(node, owner, anchor):
        fdecl, term = _unwrap(node.child_by_field_name("declarator"))
        if term is None:
            return
        raw = _strip_templates(text(term, src))
        name, qual_owner = raw, None
        if term.type == "qualified_identifier":
            parts = [p for p in raw.split("::") if p]
            name = parts[-1] if parts else raw
            qual_owner = parts[-2] if len(parts) > 1 else None
        elif term.type not in ("identifier", "field_identifier", "destructor_name", "operator_name", "operator_cast"):
            return
        add_function(res, name, anchor, args=_param_names(fdecl.child_by_field_name("parameters") if fdecl is not None else None, src),
                     owner=qual_owner or owner, doc=leading_doc(anchor, src))

    def klass(node, anchor, name=None):
        body = node.child_by_field_name("body")
        if body is None:  # forward declaration or `struct stat st;` usage
            return None
        nm = node.child_by_field_name("name")
        name = name or (_strip_templates(text(nm, src)) if nm is not None else None)
        if not name:
            return None
        add_class(res, name, CLASS_NODES[node.type], anchor, bases=_bases(node, src), doc=leading_doc(anchor, src))
        stack.extend((c, name, c) for c in body.children)
        return name

    while stack:
        node, owner, anchor = stack.pop()
        t = node.type
        if t in ("namespace_definition", "linkage_specification"):
            body = node.child_by_field_name("body")
            if body is not None:
                stack.extend((c, owner, c) for c in body.children)
        elif t in ("declaration_list", "field_declaration_list"):
            stack.extend((c, owner, c) for c in node.children)
        elif t == "template_declaration":
            stack.extend((c, owner, node) for c in node.named_children if c.type != "template_parameter_list")
        elif t in CLASS_NODES:
            klass(node, anchor)
        elif t == "type_definition":  # typedef struct { ... } Name;
            ty = node.child_by_field_name("type")
            decl = node.child_by_field_name("declarator")
            if ty is not None and ty.type in CLASS_NODES and decl is not None:
                klass(ty, anchor, name=ty.child_by_field_name("name") is None and text(decl, src) or None)
        elif t == "function_definition":
            func(node, owner, anchor)
        elif t in ("declaration", "field_declaration"):
            # `class Foo {..};` can arrive wrapped in a declaration
            for c in node.named_children:
                if c.type in CLASS_NODES:
                    klass(c, anchor)

    for n in iter_nodes(root):
        if n.type == "preproc_include":
            path = n.child_by_field_name("path")
            if path is None:
                continue
            raw = text(path, src)
            local = path.type == "string_literal"
            add_import(res, raw.strip('"<>'), [], kind="include", local=local)
    return finish(res)
