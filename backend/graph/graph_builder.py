from backend.graph.graph_service import GraphService
from backend.parsers.python_parser import parse_repository


def build_graph_from_repo(repo_name: str, repo_path: str) -> dict:
    service = GraphService()

    print(f"\nBuilding graph for: {repo_name}")
    print("Step 1: Clearing any existing graph data for this repo...")
    service.clear_repo(repo_name)

    print("Step 2: Creating repository root node...")
    service.create_repo_node(repo_name)

    print("Step 3: Parsing source files...")
    parsed_files = parse_repository(repo_path)

    print(f"Step 4: Writing {len(parsed_files)} files to graph...")

    for parsed in parsed_files:
        file_path = parsed["file_path"]

        service.create_file_node(repo_name, file_path)

        for imp in parsed["imports"]:
            service.create_import_relationship(repo_name, file_path, imp)

        for cls in parsed["classes"]:
            service.create_class_node(repo_name, file_path, cls)
            for method in cls["methods"]:
                service.create_function_node(repo_name, file_path, method)

        for func in parsed["functions"]:
            service.create_function_node(repo_name, file_path, func)

    print("Graph build complete.")

    summary = service.get_repo_summary(repo_name)
    service.close()
    return summary