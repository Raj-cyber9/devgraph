"""One realistic snippet per language. These guard the bugs found in the review:
aliased/relative imports, decorated classes, classes inside if/try, and methods
defined outside their type."""
import pytest

from backend.parsers.parser import ParserPool, parse_source

POOL = ParserPool()


def parse(code, language, grammar=None):
    return parse_source(code.encode(), language, grammar or language, POOL)


def names(items, key="name"):
    return [i[key] for i in items]


def test_python_imports_include_aliases_and_relatives():
    r = parse("import os\nimport numpy as np\nimport a.b as ab\nfrom . import sibling\n"
              "from .utils import helper\nfrom ..core import engine as eng\nfrom pkg import (x, y as z)\nfrom m import *\n", "python")
    got = {(i["module"], tuple(i["names"])) for i in r["imports"]}
    assert ("numpy", ()) in got and ("a.b", ()) in got and ("os", ()) in got
    assert (".", ("sibling",)) in got and (".utils", ("helper",)) in got and ("..core", ("engine",)) in got
    assert ("pkg", ("x", "y")) in got and ("m", ("*",)) in got


def test_python_decorated_and_conditional_classes():
    r = parse("@dataclass\nclass Point(Base, Generic[T], metaclass=M):\n    '''A point.'''\n    def norm(self): ...\n"
              "try:\n    import fast\nexcept ImportError:\n    class Fallback: ...\nif X:\n    class Conditional: ...\n", "python")
    assert set(names(r["classes"])) == {"Point", "Fallback", "Conditional"}
    point = next(c for c in r["classes"] if c["name"] == "Point")
    assert point["base_classes"] == ["Base", "Generic"] and point["decorators"] == ["@dataclass"] and point["doc"] == "A point."
    assert "Point.norm" in names(r["functions"], "qualname")


def test_python_methods_async_and_lazy_imports():
    r = parse("class A:\n    async def go(self, a, *args, **kw):\n        import lazy\n    @property\n    def v(self): ...\n", "python")
    go = next(f for f in r["functions"] if f["name"] == "go")
    assert go["is_async"] and go["args"] == ["self", "a", "*args", "**kw"] and go["owner"] == "A"
    assert any(i["module"] == "lazy" for i in r["imports"])


def test_javascript_esm_cjs_and_prototype_style():
    r = parse("import d, {a as b} from './x';\nexport * from './y';\nconst f = require('fs');\nconst l = () => import('./lazy');\n"
              "export default class App extends React.Component { render() {} handle = async (e) => e }\n"
              "export const g = async (x, {y}, ...rest) => x;\nexports.foo = function (a) {};\nFoo.prototype.bar = function () {};\n", "javascript")
    assert {(i["module"], i["kind"]) for i in r["imports"]} >= {("./x", "import"), ("./y", "reexport"), ("fs", "require"), ("./lazy", "dynamic")}
    assert set(names(r["functions"], "qualname")) >= {"App.render", "App.handle", "g", "foo", "Foo.bar", "l"}
    assert r["classes"][0]["base_classes"] == ["React.Component"]


def test_typescript_interfaces_enums_namespaces_and_tsx():
    r = parse("export interface Repo<T> extends Base { find(id: string): T }\n"
              "export abstract class Svc<T> extends Base<T> implements Repo<T> { constructor(private a: A) {} async find(id: string) {} }\n"
              "export enum Color { Red }\nnamespace NS { export function inside() {} }\n"
              "export const Comp: React.FC = ({ a }) => <div/>;\n", "typescript", "tsx")
    kinds = {c["name"]: c["kind"] for c in r["classes"]}
    assert kinds == {"Repo": "interface", "Svc": "class", "Color": "enum"}
    assert {"Svc.find", "Svc.constructor", "inside", "Comp"} <= set(names(r["functions"], "qualname"))
    assert next(c for c in r["classes"] if c["name"] == "Svc")["base_classes"] == ["Base", "Repo"]


def test_java():
    r = parse("package a;\nimport java.util.List;\nimport static org.x.Assert.eq;\nimport a.b.*;\n"
              "@RestController\npublic class C extends B implements R, Cmp<U> {\n  @GetMapping(\"/u\") public List<U> list(int a, String... rest) {}\n"
              "  static class Inner { void go() {} }\n}\ninterface Repo extends Closeable { U find(long id); }\nrecord P(int x) {}\n", "java")
    assert {i["module"] for i in r["imports"]} == {"java.util.List", "org.x.Assert.eq", "a.b.*"}
    c = next(c for c in r["classes"] if c["name"] == "C")
    assert c["base_classes"] == ["B", "R", "Cmp"] and c["decorators"] == ["@RestController"]
    assert {"C.list", "Inner.go", "Repo.find"} <= set(names(r["functions"], "qualname"))
    assert {c["kind"] for c in r["classes"]} >= {"interface", "record"}


def test_go_methods_embedding_and_import_aliases():
    r = parse('package m\nimport (\n "fmt"\n str "strings"\n _ "net/http/pprof"\n)\ntype S struct { Base; *Log; n int }\n'
              'type (\n H interface { Serve() }\n ID int\n)\nfunc (s *S) Start(p int, o ...string) error { return nil }\nfunc New(a, b string) *S { return nil }\n', "go")
    assert {i["module"] for i in r["imports"]} == {"fmt", "strings", "net/http/pprof"}
    s = next(c for c in r["classes"] if c["name"] == "S")
    assert s["kind"] == "struct" and s["base_classes"] == ["Base", "Log"]
    assert {c["name"]: c["kind"] for c in r["classes"]}.items() >= {"H": "interface", "ID": "type"}.items()
    start = next(f for f in r["functions"] if f["name"] == "Start")
    assert start["owner"] == "S" and start["args"] == ["p", "o"]


def test_rust_impl_trait_mod_and_use_lists():
    r = parse("use std::collections::{HashMap, HashSet};\nmod config;\nmod inline { pub fn deep() {} }\n#[derive(Debug)]\npub struct P { x: i32 }\n"
              "pub trait Shape { fn area(&self) -> f64; }\nimpl Shape for P { fn area(&self) -> f64 { 0.0 } }\nimpl P { pub async fn go(&self) {} }\n", "rust")
    assert ("config", "mod") in {(i["module"], i["kind"]) for i in r["imports"]}
    assert any(i["module"] == "std::collections" and i["names"] == ["HashMap", "HashSet"] for i in r["imports"])
    p = next(c for c in r["classes"] if c["name"] == "P")
    assert p["base_classes"] == ["Shape"] and p["decorators"] == ["#[derive(Debug)]"]
    assert {"deep", "P.go", "P.area"} <= set(names(r["functions"], "qualname"))
    assert next(f for f in r["functions"] if f["name"] == "go")["is_async"]


def test_cpp_out_of_class_methods_templates_and_includes():
    r = parse('#include <vector>\n#include "util/helper.h"\nnamespace app {\nclass Base { public: virtual ~Base(); virtual void run() = 0; };\n'
              'template <typename T> class Box : public Base, private Other<T> { public: Box(int a) {} T get() const { return v; } };\n'
              'void Base::run() {}\nint app::Util::count(const std::string &s) { return 1; }\n}\n'
              'template <class T> T max2(T a, T b) { return a; }\nint main(int argc, char **argv) { struct stat st; return 0; }\n'
              'extern "C" { void c_api(void) {} }\n', "cpp")
    assert {(i["module"], i["local"]) for i in r["imports"]} == {("vector", False), ("util/helper.h", True)}
    assert next(c for c in r["classes"] if c["name"] == "Box")["base_classes"] == ["Base", "Other"]
    q = set(names(r["functions"], "qualname"))
    assert {"Base.run", "Util.count", "Box.get", "max2", "main", "c_api"} <= q
    assert "stat" not in names(r["classes"])  # `struct stat st;` is a use, not a definition


def test_c_typedef_structs_and_pointer_returning_functions():
    r = parse('#include <stdio.h>\n#include "mylib.h"\ntypedef struct { int a; } Pt;\ntypedef struct Node { struct Node *next; } Node;\n'
              'static int add(int a, int b) { return a + b; }\nchar *dup(const char *s) { return 0; }\n', "c")
    assert set(names(r["classes"])) == {"Pt", "Node"}
    assert set(names(r["functions"])) == {"add", "dup"}


def test_leading_comments_become_docs():
    r = parse("/** Does the thing.\n * More. */\nfunction f() {}\n// eslint-disable-next-line\n// Other helper\nfunction g() {}\n", "javascript")
    docs = {f["name"]: f["doc"] for f in r["functions"]}
    assert docs == {"f": "Does the thing.", "g": "Other helper"}


def test_deeply_nested_expression_does_not_overflow_the_stack():
    expr = " + ".join(["1"] * 6000)
    r = parse(f"x = {expr}\nimport os\n", "python")
    assert any(i["module"] == "os" for i in r["imports"])


def test_broken_code_still_yields_what_it_can():
    r = parse("def ok(): pass\ndef broken(:\n    pass\nclass K: pass\n", "python")
    assert r["has_errors"] and "ok" in names(r["functions"]) and "K" in names(r["classes"])
