"""parse -> resolve -> write. `build_rows` is pure (no I/O) so it can be tested without Neo4j."""
import json
import posixpath
from collections import defaultdict

from backend.graph.graph_service import GraphService
from backend.parsers.parser import parse_repository
from backend.parsers.resolver import Resolver


def build_rows(repo: str, files: list, edges: list, external: dict) -> dict:
    uid_file = lambda path: f"{repo}|{path}"  # noqa: E731
    file_rows, class_rows, fn_rows, import_rows = [], [], [], []

    classes_in_file = defaultdict(list)  # (path, name) -> [(uid, line, end_line)]
    classes_in_dir = defaultdict(list)   # (dir, name)  -> [uid]
    classes_by_name = defaultdict(list)  # name -> [(uid, path, dir)]

    for f in files:
        path, d = f["path"], posixpath.dirname(f["path"])
        file_rows.append({"uid": uid_file(path), "path": path, "name": posixpath.basename(path), "dir": d,
                          "language": f["language"], "lines": f["lines"]})
        for c in f["classes"]:
            uid = f"{uid_file(path)}|class|{c['name']}|{c['line']}"
            class_rows.append({"uid": uid, "file_uid": uid_file(path), "path": path, "dir": d, "language": f["language"],
                               "name": c["name"], "kind": c["kind"], "line": c["line"], "end_line": c["end_line"],
                               "bases": c["base_classes"], "decorators": c["decorators"], "doc": c["doc"]})
            classes_in_file[(path, c["name"])].append((uid, c["line"], c["end_line"]))
            classes_in_dir[(d, c["name"])].append(uid)
            classes_by_name[c["name"]].append((uid, path, d))

    method_edges, inherit_edges = [], []
    for f in files:
        path, d = f["path"], posixpath.dirname(f["path"])
        for fn in f["functions"]:
            uid = f"{uid_file(path)}|fn|{fn['qualname']}|{fn['line']}"
            fn_rows.append({"uid": uid, "file_uid": uid_file(path), "path": path, "dir": d, "language": f["language"],
                            "name": fn["name"], "qualname": fn["qualname"], "owner": fn["owner"], "line": fn["line"],
                            "end_line": fn["end_line"], "args": fn["args"], "decorators": fn["decorators"],
                            "is_method": fn["is_method"], "is_async": fn["is_async"], "doc": fn["doc"]})
            owner = fn["owner"]
            if not owner:
                continue
            # 1) a class with that name in the same file (pick the one whose lines contain the method)
            cands = classes_in_file.get((path, owner), [])
            hit = next((u for u, a, b in cands if a <= fn["line"] <= b), cands[0][0] if cands else None)
            # 2) Go / Rust / C++ define methods outside the type: same directory is the package/module
            if hit is None:
                dcands = classes_in_dir.get((d, owner), [])
                hit = dcands[0] if len(dcands) == 1 else None
            if hit:
                method_edges.append({"class_uid": hit, "fn_uid": uid})

    for f in files:
        path, d = f["path"], posixpath.dirname(f["path"])
        for c in f["classes"]:
            child = next((u for u, a, b in classes_in_file[(path, c["name"])] if a == c["line"]), None)
            for base in c["base_classes"]:
                bname = base.split(".")[-1]
                cands = [x for x in classes_by_name.get(bname, []) if x[0] != child]
                same_file = [x for x in cands if x[1] == path]
                same_dir = [x for x in cands if x[2] == d]
                # closest scope wins, but only when it is unambiguous: never guess between two classes
                pool = next((level for level in (same_file, same_dir, cands) if len(level) == 1), None)
                if pool and child:
                    inherit_edges.append({"child": child, "parent": pool[0][0]})

    for path, imps in external.items():
        merged = {}
        for imp in imps:
            if imp.get("local"):  # looked like an in-repo import but matched no file: not a package
                continue
            merged.setdefault(imp["module"], set()).update(imp["names"])
        import_rows += [{"file_uid": uid_file(path), "module": m, "names": sorted(n)} for m, n in merged.items()]

    return {
        "files": file_rows, "classes": class_rows, "functions": fn_rows,
        "method_edges": method_edges, "inherit_edges": inherit_edges, "imports": import_rows,
        "file_edges": [{"src": uid_file(a), "dst": uid_file(b)} for a, b in edges],
    }


def build_graph_from_repo(ref, repo_path: str) -> dict:
    """ref is a RepoRef from repo_cloner. Returns a summary for the API."""
    files, stats = parse_repository(repo_path)
    if not files:
        raise ValueError("No supported source files were found in this repository.")
    edges, external = Resolver(files).resolve()
    data = build_rows(ref.slug, files, edges, external)

    meta = {"name": ref.slug, "owner": ref.owner, "display": ref.display,
            "url": f"https://github.com/{ref.owner}/{ref.name}", "languages": json.dumps(stats["by_language"])}
    GraphService().write_repo(meta, data)

    return {
        "graph_summary": {
            "File": len(data["files"]), "Class": len(data["classes"]), "Function": len(data["functions"]),
            "FileImports": len(data["file_edges"]), "ExternalModules": len({r["module"] for r in data["imports"]}),
        },
        "languages": stats["by_language"],
        "parse_errors": stats["error_count"],
        "skipped": stats["skipped"],
    }
