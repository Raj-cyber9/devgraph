import pytest
from fastapi.testclient import TestClient

from backend import main
from backend.services import repo_cloner as rc


class FakeGraph:
    cleared = []

    def __init__(self):
        pass

    def verify(self):
        pass

    def ensure_schema(self):
        pass

    def clear_repo(self, repo):
        FakeGraph.cleared.append(repo)

    def get_graph_data(self, repo):
        return {"nodes": [], "links": [], "truncated": False}

    def list_repos(self):
        return []


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(rc, "REPOS_DIR", tmp_path / "repos")
    monkeypatch.setattr(main, "GraphService", FakeGraph)
    FakeGraph.cleared = []
    with TestClient(main.app) as c:
        yield c, tmp_path


def test_root_lists_supported_languages(client):
    c, _ = client
    r = c.get("/").json()
    assert {"python", "typescript", "go", "rust", "java", "cpp", "c", "javascript"} <= set(r["languages"])


@pytest.mark.parametrize("url", ["https://evil.com/a/b", "file:///etc/passwd", "ext::sh -c id", "https://github.com/x/.."])
def test_clone_rejects_bad_urls_with_400(client, url):
    c, _ = client
    r = c.post("/repo/clone", json={"github_url": url})
    assert r.status_code == 400 and "GitHub repository URL" in r.json()["detail"] or r.status_code == 400


def test_delete_with_dotdot_url_cannot_touch_anything(client):
    c, tmp = client
    (tmp / "precious.txt").write_text("keep")
    r = c.request("DELETE", "/repo/delete", json={"github_url": "https://github.com/x/.."})
    assert r.status_code == 400 and (tmp / "precious.txt").exists() and FakeGraph.cleared == []


def test_delete_removes_folder_and_graph_for_a_valid_repo(client):
    c, tmp = client
    (tmp / "repos" / "pallets__flask").mkdir(parents=True)
    r = c.request("DELETE", "/repo/delete", json={"github_url": "https://github.com/pallets/flask.git"})
    assert r.json()["status"] == "deleted" and FakeGraph.cleared == ["pallets__flask"]


@pytest.mark.parametrize("bad", ["flask", "..", "a__b%2F..%2F..", "UPPER", "x"])
def test_repo_id_in_path_is_validated(client, bad):
    c, _ = client
    assert c.get(f"/repo/{bad}/graph-data").status_code in (404, 422)


def test_graph_data_endpoint_accepts_a_real_id(client):
    c, _ = client
    assert c.get("/repo/pallets__flask/graph-data").json() == {"nodes": [], "links": [], "truncated": False}


def test_build_graph_on_a_local_repo_end_to_end(client, monkeypatch):
    """Parse a tiny repo on disk and capture what would be written to Neo4j."""
    c, tmp = client
    repo = tmp / "repos" / "acme__demo"
    (repo / "pkg").mkdir(parents=True)
    (repo / "pkg" / "__init__.py").write_text("")
    (repo / "pkg" / "a.py").write_text("from .b import helper\nimport requests\n\nclass A(Base):\n    def run(self): ...\n")
    (repo / "pkg" / "b.py").write_text("def helper(): ...\nclass Base: ...\n")
    (repo / "web.ts").write_text("import { x } from './util';\nexport class W {}\n")
    (repo / "util.ts").write_text("export const x = () => 1;\n")
    written = {}

    class Capture(FakeGraph):
        def write_repo(self, meta, data):
            written.update(meta=meta, data=data)

    import backend.graph.graph_builder as gb
    monkeypatch.setattr(gb, "GraphService", Capture)
    r = c.post("/repo/build-graph", json={"github_url": "https://github.com/acme/demo"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["repo"] == "acme__demo" and body["display"] == "acme/demo"
    assert body["languages"] == {"python": 2, "typescript": 2}  # the empty __init__.py is skipped on purpose
    d = written["data"]
    assert {(e["src"], e["dst"]) for e in d["file_edges"]} == {("acme__demo|pkg/a.py", "acme__demo|pkg/b.py"), ("acme__demo|web.ts", "acme__demo|util.ts")}
    assert [m["module"] for m in d["imports"]] == ["requests"]
    assert len(d["method_edges"]) == 1 and len(d["inherit_edges"]) == 1


def test_build_graph_with_no_source_files_is_a_clear_422(client):
    c, tmp = client
    (tmp / "repos" / "acme__empty").mkdir(parents=True)
    (tmp / "repos" / "acme__empty" / "README.md").write_text("hi")
    r = c.post("/repo/build-graph", json={"github_url": "https://github.com/acme/empty"})
    assert r.status_code == 422 and "No supported source files" in r.json()["detail"]
