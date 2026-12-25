"""Turns import statements into file-to-file edges.

Only imports that clearly point at a file inside the repository are resolved.
Everything else (stdlib, third-party packages, path aliases) stays an external
module. Resolving nothing is better than resolving the wrong file.
"""
import posixpath
from collections import defaultdict

JS_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")


class Resolver:
    def __init__(self, files):
        self.files = {f["path"]: f for f in files}
        self.paths = set(self.files)
        self.py_index = defaultdict(list)  # "pkg.mod" -> [paths], for every dotted suffix
        self.by_suffix = defaultdict(list)  # "a/b/c.h" -> [paths], for every path suffix
        for p in self.paths:
            parts = p.split("/")
            for i in range(len(parts)):
                self.by_suffix["/".join(parts[i:])].append(p)
            if p.endswith(".py"):
                stem = p[:-3]
                if stem.endswith("/__init__") or stem == "__init__":
                    stem = stem[: -len("/__init__")] if "/" in stem else ""
                segs = [s for s in stem.split("/") if s]
                for i in range(len(segs)):
                    self.py_index[".".join(segs[i:])].append(p)

    # ---- per language -----------------------------------------------------
    def _python(self, src, imp):
        module, names = imp["module"], imp["names"]
        out = []
        if module.startswith("."):
            level = len(module) - len(module.lstrip("."))
            rest = module.lstrip(".")
            base = posixpath.dirname(src)
            for _ in range(level - 1):
                base = posixpath.dirname(base)
            targets = [posixpath.join(base, rest.replace(".", "/"))] if rest else [base]
            for t in targets:
                t = posixpath.normpath(t) if t else ""
                for cand in (f"{t}.py", f"{t}/__init__.py"):
                    if cand in self.paths:
                        out.append(cand)
                for n in names:  # `from . import sibling` imports a submodule
                    for cand in (f"{t}/{n}.py", f"{t}/{n}/__init__.py"):
                        if cand in self.paths:
                            out.append(cand)
            return out
        for dotted in [module] + [f"{module}.{n}" for n in names if n != "*"]:
            cands = self.py_index.get(dotted, [])
            if not cands:
                continue
            if "." not in dotted:  # single names like `utils` could be stdlib: only accept near the root
                cands = [c for c in cands if c in (f"{dotted}.py", f"{dotted}/__init__.py", f"src/{dotted}.py", f"src/{dotted}/__init__.py")]
                if not cands:
                    continue
            out.append(min(cands, key=lambda c: (c.count("/"), c)))
        return out

    def _js(self, src, imp):
        spec = imp["module"]
        if not spec.startswith("."):
            return []
        base = posixpath.normpath(posixpath.join(posixpath.dirname(src), spec))
        stem, ext = posixpath.splitext(base)
        tries = [base]
        if ext in (".js", ".jsx", ".mjs", ".cjs"):  # TS ESM style: import "./a.js" means a.ts
            tries += [stem + e for e in JS_EXTS]
        tries += [base + e for e in JS_EXTS] + [f"{base}/index{e}" for e in JS_EXTS]
        return [t for t in tries if t in self.paths][:1]

    def _c(self, src, imp):
        spec = imp["module"]
        local = posixpath.normpath(posixpath.join(posixpath.dirname(src), spec))
        if local in self.paths:
            return [local]
        if "/" not in spec and not imp.get("local"):
            return []  # <vector>, <stdio.h>
        cands = self.by_suffix.get(spec, [])
        return [min(cands, key=lambda c: (len(c), c))] if cands else []

    def _rust(self, src, imp):
        if imp["kind"] != "mod":
            return []
        d, name = posixpath.dirname(src), imp["module"]
        stem = posixpath.splitext(posixpath.basename(src))[0]
        tries = [f"{d}/{name}.rs", f"{d}/{name}/mod.rs"]
        if stem not in ("mod", "lib", "main"):
            tries += [f"{d}/{stem}/{name}.rs", f"{d}/{stem}/{name}/mod.rs"]
        return [t.lstrip("/") for t in tries if t.lstrip("/") in self.paths][:1]

    def _java(self, src, imp):
        segs = imp["module"].replace(".*", "").split(".")
        for k in range(len(segs), 1, -1):  # import static a.b.C.method -> try a/b/C.java
            cands = self.by_suffix.get("/".join(segs[:k]) + ".java", [])
            if cands:
                return [min(cands, key=lambda c: (len(c), c))]
        return []

    # ---- public -----------------------------------------------------------
    def resolve(self):
        """Returns (edges, imports_by_file).
        edges: sorted [(src_path, dst_path)]
        imports_by_file: path -> list of imports that stayed external (or unresolved)."""
        handlers = {
            "python": self._python, "javascript": self._js, "typescript": self._js,
            "c": self._c, "cpp": self._c, "rust": self._rust, "java": self._java,
        }
        edges, external = set(), {}
        for path, f in self.files.items():
            handler = handlers.get(f["language"])
            keep = []
            for imp in f["imports"]:
                dsts = [d for d in (handler(path, imp) if handler else []) if d != path]
                if dsts:
                    edges.update((path, d) for d in dsts)
                else:
                    keep.append(imp)
            external[path] = keep
        return sorted(edges), external
