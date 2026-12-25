"""All Neo4j access. Every node carries the `repo` it belongs to and a `uid`
that starts with the repo slug, so repositories can never overwrite each other.

Schema
  (Repository {name})-[:CONTAINS]->(File {uid, repo, path, name, dir, language, lines})
  (File)-[:CONTAINS]->(Class {uid, repo, name, kind, file_path, line, end_line, base_classes, doc})
  (File)-[:CONTAINS]->(Function {uid, repo, name, qualname, owner, file_path, line, end_line, args, is_method, doc})
  (Class)-[:HAS_METHOD]->(Function)
  (Class)-[:INHERITS_FROM]->(Class)
  (File)-[:IMPORTS_FILE]->(File)       import that resolves to a file inside the repo
  (File)-[:IMPORTS]->(Module {name})   external package / unresolved import
"""
import os
import threading

from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv()

_driver = None
_lock = threading.Lock()
BATCH = 1000

SCHEMA = [
    "CREATE CONSTRAINT repository_name IF NOT EXISTS FOR (n:Repository) REQUIRE n.name IS UNIQUE",
    "CREATE CONSTRAINT file_uid IF NOT EXISTS FOR (n:File) REQUIRE n.uid IS UNIQUE",
    "CREATE CONSTRAINT class_uid IF NOT EXISTS FOR (n:Class) REQUIRE n.uid IS UNIQUE",
    "CREATE CONSTRAINT function_uid IF NOT EXISTS FOR (n:Function) REQUIRE n.uid IS UNIQUE",
    "CREATE CONSTRAINT module_name IF NOT EXISTS FOR (n:Module) REQUIRE n.name IS UNIQUE",
    "CREATE INDEX file_repo IF NOT EXISTS FOR (n:File) ON (n.repo)",
    "CREATE INDEX class_repo IF NOT EXISTS FOR (n:Class) ON (n.repo)",
    "CREATE INDEX function_repo IF NOT EXISTS FOR (n:Function) ON (n.repo)",
]


def get_driver():
    """One connection pool for the whole app (the old code opened a new one per request)."""
    global _driver
    if _driver is None:
        with _lock:
            if _driver is None:
                password = os.getenv("NEO4J_PASSWORD")
                if not password:
                    raise RuntimeError("NEO4J_PASSWORD is not set. Copy .env.example to .env and fill it in.")
                _driver = GraphDatabase.driver(
                    os.getenv("NEO4J_URI", "bolt://localhost:7687"),
                    auth=(os.getenv("NEO4J_USER", "neo4j"), password),
                )
    return _driver


def close_driver():
    global _driver
    with _lock:
        if _driver is not None:
            _driver.close()
            _driver = None


class GraphService:
    def __init__(self):
        self.driver = get_driver()

    def close(self):
        """Kept so existing callers still work. The shared pool is closed on app shutdown."""

    def run(self, query: str, parameters: dict | None = None):
        with self.driver.session() as session:
            return [record.data() for record in session.run(query, parameters or {})]

    def _batched(self, query: str, rows: list, **params):
        for i in range(0, len(rows), BATCH):
            self.run(query, {"rows": rows[i:i + BATCH], **params})

    def verify(self):
        self.driver.verify_connectivity()

    def ensure_schema(self):
        for stmt in SCHEMA:
            self.run(stmt)

    # ------------------------------------------------------------------ write
    def clear_repo(self, repo: str):
        for label in ("Function", "Class", "File"):  # constants, never user input
            while True:
                rows = self.run(
                    f"MATCH (n:{label} {{repo: $repo}}) WITH n LIMIT 5000 DETACH DELETE n RETURN count(*) AS deleted",
                    {"repo": repo},
                )
                if not rows or rows[0]["deleted"] == 0:
                    break
        self.run("MATCH (r:Repository {name: $repo}) DETACH DELETE r", {"repo": repo})
        self.run("MATCH (m:Module) WHERE NOT (m)<--() DELETE m")  # modules no repo uses any more

    def write_repo(self, meta: dict, data: dict):
        repo = meta["name"]
        self.clear_repo(repo)
        self.run(
            """
            MERGE (r:Repository {name: $name})
            SET r.owner = $owner, r.display = $display, r.url = $url,
                r.languages = $languages, r.analyzed_at = datetime()
            """,
            meta,
        )
        self._batched(
            """
            MATCH (r:Repository {name: $repo})
            UNWIND $rows AS row
            MERGE (f:File {uid: row.uid})
            SET f.repo = $repo, f.path = row.path, f.name = row.name, f.dir = row.dir,
                f.language = row.language, f.lines = row.lines
            MERGE (r)-[:CONTAINS]->(f)
            """,
            data["files"], repo=repo,
        )
        self._batched(
            """
            UNWIND $rows AS row
            MATCH (f:File {uid: row.file_uid})
            MERGE (c:Class {uid: row.uid})
            SET c.repo = $repo, c.name = row.name, c.kind = row.kind, c.file_path = row.path, c.dir = row.dir,
                c.language = row.language, c.line = row.line, c.end_line = row.end_line,
                c.base_classes = row.bases, c.decorators = row.decorators, c.doc = row.doc
            MERGE (f)-[:CONTAINS]->(c)
            """,
            data["classes"], repo=repo,
        )
        self._batched(
            """
            UNWIND $rows AS row
            MATCH (f:File {uid: row.file_uid})
            MERGE (fn:Function {uid: row.uid})
            SET fn.repo = $repo, fn.name = row.name, fn.qualname = row.qualname, fn.owner = row.owner,
                fn.file_path = row.path, fn.dir = row.dir, fn.language = row.language,
                fn.line = row.line, fn.end_line = row.end_line, fn.args = row.args,
                fn.decorators = row.decorators, fn.is_method = row.is_method,
                fn.is_async = row.is_async, fn.doc = row.doc
            MERGE (f)-[:CONTAINS]->(fn)
            """,
            data["functions"], repo=repo,
        )
        self._batched(
            """
            UNWIND $rows AS row
            MATCH (c:Class {uid: row.class_uid})
            MATCH (fn:Function {uid: row.fn_uid})
            MERGE (c)-[:HAS_METHOD]->(fn)
            """,
            data["method_edges"],
        )
        self._batched(
            """
            UNWIND $rows AS row
            MATCH (c:Class {uid: row.child})
            MATCH (p:Class {uid: row.parent})
            MERGE (c)-[:INHERITS_FROM]->(p)
            """,
            data["inherit_edges"],
        )
        self._batched(
            """
            UNWIND $rows AS row
            MATCH (f:File {uid: row.file_uid})
            MERGE (m:Module {name: row.module})
            MERGE (f)-[i:IMPORTS]->(m)
            SET i.names = row.names
            """,
            data["imports"],
        )
        self._batched(
            """
            UNWIND $rows AS row
            MATCH (a:File {uid: row.src})
            MATCH (b:File {uid: row.dst})
            MERGE (a)-[:IMPORTS_FILE]->(b)
            """,
            data["file_edges"],
        )

    # ------------------------------------------------------------------- read
    def list_repos(self) -> list:
        return self.run(
            "MATCH (r:Repository) RETURN r.name AS name, r.display AS display, r.languages AS languages, "
            "toString(r.analyzed_at) AS analyzed_at ORDER BY r.analyzed_at DESC"
        )

    def get_repo_summary(self, repo: str) -> dict:
        out = {}
        for label in ("File", "Class", "Function"):
            rows = self.run(f"MATCH (n:{label} {{repo: $repo}}) RETURN count(n) AS c", {"repo": repo})
            out[label] = rows[0]["c"] if rows else 0
        rows = self.run("MATCH (:File {repo: $repo})-[e:IMPORTS_FILE]->() RETURN count(e) AS c", {"repo": repo})
        out["FileImports"] = rows[0]["c"] if rows else 0
        return out

    def get_file_structure(self, repo: str) -> list:
        return self.run(
            """
            MATCH (f:File {repo: $repo})
            OPTIONAL MATCH (f)-[:CONTAINS]->(fn:Function)
            OPTIONAL MATCH (f)-[:CONTAINS]->(c:Class)
            RETURN f.path AS file, f.language AS language,
                   collect(DISTINCT fn.name) AS functions, collect(DISTINCT c.name) AS classes
            ORDER BY f.path
            """,
            {"repo": repo},
        )

    def get_most_imported_modules(self, repo: str, limit: int = 10) -> list:
        return self.run(
            """
            MATCH (f:File {repo: $repo})-[:IMPORTS]->(m:Module)
            RETURN m.name AS module, count(f) AS imported_by
            ORDER BY imported_by DESC LIMIT $limit
            """,
            {"repo": repo, "limit": limit},
        )

    def find_function(self, name: str, repo: str | None = None) -> list:
        return self.run(
            """
            MATCH (fn:Function {name: $name})
            WHERE $repo IS NULL OR fn.repo = $repo
            RETURN fn.name AS name, fn.repo AS repo, fn.file_path AS file, fn.line AS line,
                   fn.end_line AS end_line, fn.args AS args
            LIMIT 50
            """,
            {"name": name, "repo": repo},
        )

    def get_graph_data(self, repo: str, max_functions: int = 4000, max_classes: int = 2000) -> dict:
        """Nodes and links for the frontend graph. Ids are the stored uids."""
        nodes, links = [], []

        files = self.run(
            "MATCH (f:File {repo: $repo}) RETURN f.uid AS id, f.name AS label, f.path AS path, f.language AS language",
            {"repo": repo},
        )
        file_ids = {f["id"] for f in files}
        nodes += [{**f, "type": "File"} for f in files]

        classes = self.run(
            """
            MATCH (c:Class {repo: $repo})
            RETURN c.uid AS id, c.name AS label, c.file_path AS path, c.kind AS kind, c.language AS language
            LIMIT $limit
            """,
            {"repo": repo, "limit": max_classes},
        )
        class_ids = set()
        for c in classes:
            file_id = f"{repo}|{c['path']}"
            if file_id in file_ids:
                nodes.append({**c, "type": "Class"})
                class_ids.add(c["id"])
                links.append({"source": file_id, "target": c["id"], "kind": "contains"})

        fns = self.run(
            """
            MATCH (fn:Function {repo: $repo})
            OPTIONAL MATCH (c:Class)-[:HAS_METHOD]->(fn)
            RETURN fn.uid AS id, fn.name AS label, fn.file_path AS path, fn.language AS language, c.uid AS class_id
            LIMIT $limit
            """,
            {"repo": repo, "limit": max_functions},
        )
        for fn in fns:
            parent = fn["class_id"] if fn["class_id"] in class_ids else f"{repo}|{fn['path']}"
            if parent in class_ids or parent in file_ids:
                nodes.append({k: v for k, v in fn.items() if k != "class_id"} | {"type": "Function"})
                links.append({"source": parent, "target": fn["id"], "kind": "contains"})

        for e in self.run(
            "MATCH (a:File {repo: $repo})-[:IMPORTS_FILE]->(b:File) RETURN a.uid AS source, b.uid AS target",
            {"repo": repo},
        ):
            links.append({**e, "kind": "imports"})

        return {"nodes": nodes, "links": links, "truncated": len(fns) >= max_functions or len(classes) >= max_classes}
