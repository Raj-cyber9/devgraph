from backend.graph.graph_builder import build_rows
from backend.parsers.resolver import Resolver


def f(path, language, imports=(), classes=(), functions=()):
    return {"path": path, "language": language, "lines": 10, "imports": list(imports),
            "classes": list(classes), "functions": list(functions)}


def imp(module, names=(), kind="import", local=False):
    return {"module": module, "names": list(names), "kind": kind, "local": local}


def cls(name, line=1, end=50, bases=()):
    return {"name": name, "kind": "class", "line": line, "end_line": end, "base_classes": list(bases), "decorators": [], "doc": ""}


def fn(name, owner=None, line=2):
    return {"name": name, "qualname": f"{owner}.{name}" if owner else name, "owner": owner, "line": line,
            "end_line": line + 3, "args": [], "decorators": [], "is_method": owner is not None, "is_async": False, "doc": ""}


def edges_of(files):
    edges, external = Resolver(files).resolve()
    return set(edges), external


def test_python_relative_and_absolute_imports_resolve_to_files():
    files = [
        f("src/pkg/__init__.py", "python"),
        f("src/pkg/app.py", "python", [imp(".utils", ["helper"], "from", True), imp(".", ["sibling"], "from", True),
                                       imp("..core", ["engine"], "from", True), imp("pkg.models", [], "import"),
                                       imp("os"), imp("requests")]),
        f("src/pkg/utils.py", "python"), f("src/pkg/sibling.py", "python"),
        f("src/core/engine.py", "python"), f("src/core/__init__.py", "python"), f("src/pkg/models.py", "python"),
    ]
    edges, external = edges_of(files)
    assert {("src/pkg/app.py", d) for d in ("src/pkg/utils.py", "src/pkg/sibling.py", "src/pkg/models.py")} <= edges
    assert ("src/pkg/app.py", "src/core/__init__.py") in edges or ("src/pkg/app.py", "src/core/engine.py") in edges
    assert {i["module"] for i in external["src/pkg/app.py"]} == {"os", "requests"}  # stdlib/third-party stay external


def test_python_stdlib_name_does_not_match_a_deep_file():
    files = [f("a.py", "python", [imp("json")]), f("tools/vendor/json.py", "python")]
    edges, external = edges_of(files)
    assert not edges and external["a.py"]


def test_js_relative_index_and_ts_esm_extension():
    files = [
        f("src/a.ts", "typescript", [imp("./b.js", [], "import", True), imp("./lib", [], "import", True), imp("react"), imp("@/alias", [], "import")]),
        f("src/b.ts", "typescript"), f("src/lib/index.ts", "typescript"),
    ]
    edges, external = edges_of(files)
    assert edges == {("src/a.ts", "src/b.ts"), ("src/a.ts", "src/lib/index.ts")}
    assert {i["module"] for i in external["src/a.ts"]} == {"react", "@/alias"}


def test_cpp_includes_and_rust_mods_and_java_imports():
    files = [
        f("src/main.cpp", "cpp", [imp("util.h", [], "include", True), imp("proj/core.h", [], "include", False), imp("vector", [], "include", False)]),
        f("src/util.h", "cpp"), f("include/proj/core.h", "cpp"),
        f("src/main.rs", "rust", [imp("config", [], "mod", True)]), f("src/config.rs", "rust"),
        f("src/com/x/Svc.java", "java", [imp("com.x.Repo"), imp("java.util.List"), imp("com.x.Repo.find")]), f("src/com/x/Repo.java", "java"),
    ]
    edges, external = edges_of(files)
    assert ("src/main.cpp", "src/util.h") in edges and ("src/main.cpp", "include/proj/core.h") in edges
    assert ("src/main.rs", "src/config.rs") in edges and ("src/com/x/Svc.java", "src/com/x/Repo.java") in edges
    assert [i["module"] for i in external["src/main.cpp"]] == ["vector"]
    assert [i["module"] for i in external["src/com/x/Svc.java"]] == ["java.util.List"]


def test_no_self_edges():
    assert not edges_of([f("a.py", "python", [imp(".a", [], "from", True)])])[0]


def test_two_repos_never_share_node_ids():
    files = [f("setup.py", "python", classes=[cls("Setup")], functions=[fn("main")])]
    a = build_rows("alice__proj", files, [], {"setup.py": []})
    b = build_rows("bob__proj", files, [], {"setup.py": []})
    ids = lambda d: {r["uid"] for k in ("files", "classes", "functions") for r in d[k]}  # noqa: E731
    assert ids(a).isdisjoint(ids(b)) and all(i.startswith("alice__proj|") for i in ids(a))


def test_methods_link_to_their_class_same_file_then_same_directory():
    files = [
        f("pkg/a.py", "python", classes=[cls("A", 1, 10), cls("A2", 12, 30)], functions=[fn("m", "A2", 14)]),
        f("srv/server.go", "go", classes=[cls("Server")]), f("srv/handlers.go", "go", functions=[fn("Start", "Server")]),
        f("other/x.go", "go", classes=[cls("Server")]),
        f("lonely/y.rs", "rust", functions=[fn("orphan", "Missing")]),
    ]
    rows = build_rows("o__r", files, [], {})
    by_uid = {r["uid"]: r for r in rows["classes"] + rows["functions"]}
    pairs = {(by_uid[e["class_uid"]]["name"], by_uid[e["class_uid"]]["path"], by_uid[e["fn_uid"]]["name"]) for e in rows["method_edges"]}
    assert pairs == {("A2", "pkg/a.py", "m"), ("Server", "srv/server.go", "Start")}  # picked the right class, skipped the orphan


def test_inheritance_resolves_by_name_and_skips_ambiguous():
    files = [
        f("a.py", "python", classes=[cls("Base"), cls("Child", 20, 30, ["Base", "models.Model", "Dup"])]),
        f("b.py", "python", classes=[cls("Dup")]), f("c.py", "python", classes=[cls("Dup")]),
        f("d.py", "python", classes=[cls("Model")]),
    ]
    rows = build_rows("o__r", files, [], {})
    names = {r["uid"]: r["name"] for r in rows["classes"]}
    got = {(names[e["child"]], names[e["parent"]]) for e in rows["inherit_edges"]}
    assert got == {("Child", "Base"), ("Child", "Model")}  # `Dup` exists twice elsewhere: no guess


def test_unresolved_local_imports_are_not_turned_into_fake_modules():
    files = [f("a.py", "python")]
    external = {"a.py": [imp("requests", ["get"]), imp(".missing", [], "from", True), imp("requests", ["post"])]}
    rows = build_rows("o__r", files, [], external)
    assert rows["imports"] == [{"file_uid": "o__r|a.py", "module": "requests", "names": ["get", "post"]}]
