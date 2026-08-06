import os
import tree_sitter_python
from tree_sitter import Language, Parser, Node

PYTHON_LANGUAGE = Language(tree_sitter_python.language())


def get_node_text(node: Node, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte:node.end_byte].decode("utf-8")


def extract_imports(tree_root: Node, source_bytes: bytes) -> list[dict]:
    imports = []

    def walk(node):
        if node.type == "import_statement":
            for child in node.children:
                if child.type == "dotted_name":
                    imports.append({
                        "type": "import",
                        "module": get_node_text(child, source_bytes)
                    })

        elif node.type == "import_from_statement":
            module = ""
            names = []
            for child in node.children:
                if child.type == "dotted_name" and not module:
                    module = get_node_text(child, source_bytes)
                elif child.type in ("import_from_names", "dotted_name"):
                    for name_node in child.children:
                        if name_node.type == "identifier":
                            names.append(get_node_text(name_node, source_bytes))
            if module:
                imports.append({
                    "type": "from_import",
                    "module": module,
                    "names": names
                })

        for child in node.children:
            walk(child)

    walk(tree_root)
    return imports


def extract_functions_from_node(node: Node, source_bytes: bytes, class_name: str = None) -> list[dict]:
    """
    Recursively walks any node and extracts all function definitions.
    This handles functions at module level, inside classes, and nested.
    """
    functions = []

    for child in node.children:
        # Handle decorated functions like @app.route(...)
        if child.type == "decorated_definition":
            decorator_names = []
            actual_func = None

            for subchild in child.children:
                if subchild.type == "decorator":
                    decorator_names.append(get_node_text(subchild, source_bytes))
                elif subchild.type == "function_definition":
                    actual_func = subchild

            if actual_func:
                func_data = _parse_function_node(actual_func, source_bytes, class_name, decorator_names)
                if func_data:
                    functions.append(func_data)

        # Handle plain function definitions
        elif child.type == "function_definition":
            func_data = _parse_function_node(child, source_bytes, class_name, [])
            if func_data:
                functions.append(func_data)

        # Recurse into block nodes (class bodies, if blocks, etc.)
        elif child.type == "block":
            functions.extend(extract_functions_from_node(child, source_bytes, class_name))

    return functions


def _parse_function_node(node: Node, source_bytes: bytes, class_name: str, decorators: list) -> dict:
    """Extracts data from a single function_definition node."""
    func_name = ""
    args = []

    for child in node.children:
        if child.type == "identifier" and not func_name:
            func_name = get_node_text(child, source_bytes)
        elif child.type == "parameters":
            for param in child.children:
                if param.type == "identifier":
                    args.append(get_node_text(param, source_bytes))

    if not func_name:
        return None

    return {
        "name": func_name,
        "line": node.start_point[0] + 1,
        "args": args,
        "class": class_name,
        "decorators": decorators,
        "is_method": class_name is not None
    }


def extract_classes(tree_root: Node, source_bytes: bytes) -> list[dict]:
    classes = []

    for node in tree_root.children:
        if node.type == "class_definition":
            class_name = ""
            base_classes = []
            methods = []

            for child in node.children:
                if child.type == "identifier":
                    class_name = get_node_text(child, source_bytes)

                elif child.type == "argument_list":
                    for arg in child.children:
                        if arg.type == "identifier":
                            base_classes.append(get_node_text(arg, source_bytes))

                # ✅ This is the fix — we now correctly recurse into the block
                elif child.type == "block":
                    methods = extract_functions_from_node(child, source_bytes, class_name=class_name)

            if class_name:
                classes.append({
                    "name": class_name,
                    "line": node.start_point[0] + 1,
                    "base_classes": base_classes,
                    "methods": methods
                })

    return classes


def parse_python_file(file_path: str) -> dict:
    with open(file_path, "rb") as f:
        source_bytes = f.read()

    parser = Parser(PYTHON_LANGUAGE)
    tree = parser.parse(source_bytes)
    root = tree.root_node

    return {
        "file_path": file_path,
        "imports": extract_imports(root, source_bytes),
        "functions": extract_functions_from_node(root, source_bytes),
        "classes": extract_classes(root, source_bytes)
    }


def parse_repository(repo_path: str) -> list[dict]:
    results = []

    for root_dir, dirs, files in os.walk(repo_path):
        dirs[:] = [
            d for d in dirs
            if not d.startswith(".")
            and d not in ("venv", "__pycache__", "node_modules", ".git")
        ]

        for filename in files:
            if filename.endswith(".py"):
                file_path = os.path.join(root_dir, filename)
                try:
                    result = parse_python_file(file_path)
                    results.append(result)
                except Exception as e:
                    print(f"  Skipped {file_path}: {e}")

    print(f"Parsed {len(results)} Python files in {repo_path}")
    return results