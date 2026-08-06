import os
from neo4j import GraphDatabase
from dotenv import load_dotenv

load_dotenv()

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "devgraph123")


class GraphService:
    """
    Handles all communication with Neo4j.
    One instance of this class manages the connection for the whole app.
    """

    def __init__(self):
        self.driver = GraphDatabase.driver(
            NEO4J_URI,
            auth=(NEO4J_USER, NEO4J_PASSWORD)
        )
        print("Connected to Neo4j.")

    def close(self):
        self.driver.close()

    def run(self, query: str, parameters: dict = None):
        with self.driver.session() as session:
            result = session.run(query, parameters or {})
            return [record.data() for record in result]

    # ─────────────────────────────────────────────
    # PATH CLEANING — converts absolute system paths
    # into clean paths relative to the repo root
    # ─────────────────────────────────────────────

    @staticmethod
    def clean_path(file_path: str, repo_name: str) -> str:
        """
        Converts an absolute system path into a clean path relative
        to the repo root.

        Example:
        D:/code/devgraph/backend/../repos/flask/src/flask/app.py
            →  src/flask/app.py
        """
        normalized = file_path.replace("\\", "/")

        # Collapse "backend/../repos" style paths into a clean form
        normalized = os.path.normpath(normalized).replace("\\", "/")

        marker = f"/{repo_name}/"
        if marker in normalized:
            return normalized.split(marker, 1)[1]

        # Fallback: if the repo_name appears without surrounding slashes
        # (e.g. path starts with repo_name itself)
        if normalized.startswith(f"{repo_name}/"):
            return normalized[len(repo_name) + 1:]

        return normalized

    # ─────────────────────────────────────────────
    # WRITE operations — building the graph
    # ─────────────────────────────────────────────

    def create_repo_node(self, repo_name: str):
        self.run("""
            MERGE (r:Repository {name: $name})
            RETURN r
        """, {"name": repo_name})

    def create_file_node(self, repo_name: str, file_path: str):
        relative_path = self.clean_path(file_path, repo_name)

        self.run("""
            MERGE (r:Repository {name: $repo_name})
            MERGE (f:File {path: $path})
            SET f.name = $name
            MERGE (r)-[:CONTAINS]->(f)
        """, {
            "repo_name": repo_name,
            "path": relative_path,
            "name": relative_path.split("/")[-1]
        })

    def create_function_node(self, repo_name: str, file_path: str, function: dict):
        relative_path = self.clean_path(file_path, repo_name)

        self.run("""
            MERGE (f:File {path: $file_path})
            MERGE (fn:Function {
                name: $name,
                file_path: $file_path
            })
            SET fn.line = $line,
                fn.args = $args,
                fn.is_method = $is_method,
                fn.decorators = $decorators
            MERGE (f)-[:CONTAINS]->(fn)
        """, {
            "file_path": relative_path,
            "name": function["name"],
            "line": function["line"],
            "args": function["args"],
            "is_method": function["is_method"],
            "decorators": function["decorators"]
        })

        if function.get("class"):
            self.run("""
                MERGE (c:Class {name: $class_name, file_path: $file_path})
                MERGE (fn:Function {name: $func_name, file_path: $file_path})
                MERGE (c)-[:HAS_METHOD]->(fn)
            """, {
                "class_name": function["class"],
                "func_name": function["name"],
                "file_path": relative_path
            })

    def create_class_node(self, repo_name: str, file_path: str, cls: dict):
        relative_path = self.clean_path(file_path, repo_name)

        self.run("""
            MERGE (f:File {path: $file_path})
            MERGE (c:Class {name: $name, file_path: $file_path})
            SET c.line = $line,
                c.base_classes = $base_classes
            MERGE (f)-[:CONTAINS]->(c)
        """, {
            "file_path": relative_path,
            "name": cls["name"],
            "line": cls["line"],
            "base_classes": cls["base_classes"]
        })

        for base in cls["base_classes"]:
            self.run("""
                MERGE (c:Class {name: $child})
                MERGE (b:Class {name: $base})
                MERGE (c)-[:INHERITS_FROM]->(b)
            """, {"child": cls["name"], "base": base})

    def create_import_relationship(self, repo_name: str, file_path: str, imp: dict):
        relative_path = self.clean_path(file_path, repo_name)

        self.run("""
            MERGE (f:File {path: $file_path})
            MERGE (m:Module {name: $module})
            MERGE (f)-[:IMPORTS]->(m)
        """, {
            "file_path": relative_path,
            "module": imp["module"]
        })

    # ─────────────────────────────────────────────
    # READ operations — querying the graph
    # ─────────────────────────────────────────────

    def get_repo_summary(self, repo_name: str) -> dict:
        result = self.run("""
            MATCH (r:Repository {name: $name})-[:CONTAINS*]->(n)
            RETURN labels(n)[0] as type, count(n) as count
        """, {"name": repo_name})
        return {row["type"]: row["count"] for row in result}

    def get_file_structure(self, repo_name: str) -> list:
        return self.run("""
            MATCH (r:Repository {name: $name})-[:CONTAINS]->(f:File)
            OPTIONAL MATCH (f)-[:CONTAINS]->(fn:Function)
            OPTIONAL MATCH (f)-[:CONTAINS]->(c:Class)
            RETURN f.path as file,
                   collect(DISTINCT fn.name) as functions,
                   collect(DISTINCT c.name) as classes
            ORDER BY f.path
        """, {"name": repo_name})

    def get_imports_for_file(self, repo_name: str, file_path: str) -> list:
        relative_path = self.clean_path(file_path, repo_name)
        return self.run("""
            MATCH (f:File {path: $path})-[:IMPORTS]->(m:Module)
            RETURN m.name as module
            ORDER BY m.name
        """, {"path": relative_path})

    def find_function(self, function_name: str) -> list:
        return self.run("""
            MATCH (fn:Function {name: $name})
            RETURN fn.name as name,
                   fn.file_path as file,
                   fn.line as line,
                   fn.args as args
        """, {"name": function_name})

    def get_most_imported_modules(self, repo_name: str, limit: int = 10) -> list:
        return self.run("""
            MATCH (r:Repository {name: $name})-[:CONTAINS]->(f:File)
            MATCH (f)-[:IMPORTS]->(m:Module)
            RETURN m.name as module, count(f) as imported_by
            ORDER BY imported_by DESC
            LIMIT $limit
        """, {"name": repo_name, "limit": limit})

    def clear_repo(self, repo_name: str):
        self.run("""
            MATCH (r:Repository {name: $name})-[:CONTAINS*0..]->(n)
            DETACH DELETE n
        """, {"name": repo_name})
        self.run("MATCH (r:Repository {name: $name}) DETACH DELETE r",
                 {"name": repo_name})
        

    def get_graph_data(self, repo_name: str, limit: int = 150) -> dict:
        """
        Returns the repo's structure as nodes + links,
        shaped specifically for frontend graph visualization.
        Limited to avoid overwhelming the browser with huge repos.
        """
        nodes = {}
        links = []

        # File → Class relationships
        file_class_rows = self.run("""
            MATCH (r:Repository {name: $name})-[:CONTAINS]->(f:File)
            MATCH (f)-[:CONTAINS]->(c:Class)
            RETURN f.path as file_path, c.name as class_name
            LIMIT $limit
        """, {"name": repo_name, "limit": limit})

        for row in file_class_rows:
            file_id = f"file:{row['file_path']}"
            class_id = f"class:{row['class_name']}:{row['file_path']}"

            nodes[file_id] = {"id": file_id, "label": row["file_path"].split("/")[-1], "type": "File"}
            nodes[class_id] = {"id": class_id, "label": row["class_name"], "type": "Class"}
            links.append({"source": file_id, "target": class_id})

        # Class → Function (methods) relationships
        class_fn_rows = self.run("""
            MATCH (r:Repository {name: $name})-[:CONTAINS]->(f:File)
            MATCH (f)-[:CONTAINS]->(c:Class)-[:HAS_METHOD]->(fn:Function)
            RETURN f.path as file_path, c.name as class_name, fn.name as fn_name
            LIMIT $limit
        """, {"name": repo_name, "limit": limit})

        for row in class_fn_rows:
            class_id = f"class:{row['class_name']}:{row['file_path']}"
            fn_id = f"fn:{row['fn_name']}:{row['file_path']}"

            nodes[class_id] = {"id": class_id, "label": row["class_name"], "type": "Class"}
            nodes[fn_id] = {"id": fn_id, "label": row["fn_name"], "type": "Function"}
            links.append({"source": class_id, "target": fn_id})

        # File → standalone Function relationships (functions not in a class)
        file_fn_rows = self.run("""
            MATCH (r:Repository {name: $name})-[:CONTAINS]->(f:File)
            MATCH (f)-[:CONTAINS]->(fn:Function)
            WHERE fn.is_method = false
            RETURN f.path as file_path, fn.name as fn_name
            LIMIT $limit
        """, {"name": repo_name, "limit": limit})

        for row in file_fn_rows:
            file_id = f"file:{row['file_path']}"
            fn_id = f"fn:{row['fn_name']}:{row['file_path']}"

            nodes[file_id] = {"id": file_id, "label": row["file_path"].split("/")[-1], "type": "File"}
            nodes[fn_id] = {"id": fn_id, "label": row["fn_name"], "type": "Function"}
            links.append({"source": file_id, "target": fn_id})

        return {
            "nodes": list(nodes.values()),
            "links": links
        }