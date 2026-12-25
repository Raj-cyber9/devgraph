from backend.graph.graph_service import GraphService


def retrieve_context(repo_name: str, analysis: dict) -> dict:
    """
    Takes the analyzed question and fetches relevant data from Neo4j.
    Different intents trigger different graph queries.
    Returns a context dict with everything the AI will need.
    """
    service = GraphService()
    intent = analysis["intent"]
    keywords = analysis["keywords"]
    entities = analysis["entities"]

    context = {
        "intent": intent,
        "keywords": keywords,
        "entities": entities,
        "graph_data": {}
    }

    try:
        if intent == "explain_concept":
            context["graph_data"] = _get_concept_context(service, repo_name, keywords)

        elif intent == "find_location":
            context["graph_data"] = _get_location_context(service, repo_name, keywords, entities)

        elif intent == "find_dependencies":
            context["graph_data"] = _get_dependency_context(service, repo_name, keywords, entities)

        elif intent == "find_classes":
            context["graph_data"] = _get_class_context(service, repo_name, keywords, entities)

        elif intent == "find_functions":
            context["graph_data"] = _get_function_context(service, repo_name, keywords, entities)

        elif intent == "impact_analysis":
            context["graph_data"] = _get_impact_context(service, repo_name, keywords, entities)

        else:
            # General fallback — give a broad overview
            context["graph_data"] = _get_general_context(service, repo_name, keywords)

    finally:
        service.close()

    return context


def _get_concept_context(service, repo_name, keywords):
    """For 'how does X work' questions — find files and functions related to the concept."""
    results = {}

    for keyword in keywords[:3]:  # limit to top 3 keywords
        # Find functions whose name contains the keyword
        functions = service.run("""
            MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
            MATCH (f)-[:CONTAINS]->(fn:Function)
            WHERE toLower(fn.name) CONTAINS toLower($keyword)
            RETURN f.name as file, fn.name as function,
                   fn.line as line, fn.args as args
            LIMIT 10
        """, {"repo": repo_name, "keyword": keyword})

        # Find classes whose name contains the keyword
        classes = service.run("""
            MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
            MATCH (f)-[:CONTAINS]->(c:Class)
            WHERE toLower(c.name) CONTAINS toLower($keyword)
            MATCH (c)-[:HAS_METHOD]->(fn:Function)
            RETURN c.name as class_name, f.name as file,
                   collect(fn.name) as methods
            LIMIT 5
        """, {"repo": repo_name, "keyword": keyword})

        if functions or classes:
            results[keyword] = {
                "functions": functions,
                "classes": classes
            }

    return results


def _get_location_context(service, repo_name, keywords, entities):
    """For 'where is X' / 'which files handle X' questions."""
    results = {}
    search_terms = keywords + [e.lower() for e in entities]

    for term in search_terms[:4]:
        # 1. Search file paths (original behavior)
        files_by_path = service.run("""
            MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
            WHERE toLower(f.path) CONTAINS toLower($term)
            OPTIONAL MATCH (f)-[:CONTAINS]->(fn:Function)
            OPTIONAL MATCH (f)-[:CONTAINS]->(c:Class)
            RETURN f.path as path,
                   collect(DISTINCT fn.name)[..5] as sample_functions,
                   collect(DISTINCT c.name) as classes
            LIMIT 5
        """, {"repo": repo_name, "term": term})

        # 2. ✅ NEW — Search function names, return their containing file
        files_by_function = service.run("""
            MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
            MATCH (f)-[:CONTAINS]->(fn:Function)
            WHERE toLower(fn.name) CONTAINS toLower($term)
            RETURN DISTINCT f.path as path,
                   collect(DISTINCT fn.name)[..8] as matching_functions
            LIMIT 8
        """, {"repo": repo_name, "term": term})

        # 3. ✅ NEW — Search class names, return their containing file
        files_by_class = service.run("""
            MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
            MATCH (f)-[:CONTAINS]->(c:Class)
            WHERE toLower(c.name) CONTAINS toLower($term)
            RETURN DISTINCT f.path as path,
                   collect(DISTINCT c.name) as matching_classes
            LIMIT 8
        """, {"repo": repo_name, "term": term})

        # 4. ✅ NEW — Search imported module names (e.g. "routing" → werkzeug.routing)
        files_by_import = service.run("""
            MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
            MATCH (f)-[:IMPORTS]->(m:Module)
            WHERE toLower(m.name) CONTAINS toLower($term)
            RETURN DISTINCT f.path as path,
                   collect(DISTINCT m.name) as matching_imports
            LIMIT 8
        """, {"repo": repo_name, "term": term})

        if files_by_path or files_by_function or files_by_class or files_by_import:
            results[term] = {
                "matched_by_path": files_by_path,
                "matched_by_function_name": files_by_function,
                "matched_by_class_name": files_by_class,
                "matched_by_import": files_by_import
            }

    return results

def _get_dependency_context(service, repo_name, keywords, entities):
    """For 'what does X depend on' questions."""
    results = {}
    search_terms = keywords + [e.lower() for e in entities]

    for term in search_terms[:3]:
        # Search by file name
        deps_by_file = service.run("""
            MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
            WHERE toLower(f.name) CONTAINS toLower($term)
            MATCH (f)-[:IMPORTS]->(m:Module)
            RETURN f.name as file, collect(DISTINCT m.name) as imports
            LIMIT 5
        """, {"repo": repo_name, "term": term})

        # ✅ NEW — also search by class name, then find what ITS file imports
        deps_by_class = service.run("""
            MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
            MATCH (f)-[:CONTAINS]->(c:Class)
            WHERE toLower(c.name) CONTAINS toLower($term)
            MATCH (f)-[:IMPORTS]->(m:Module)
            RETURN c.name as class_name, f.name as file,
                   collect(DISTINCT m.name) as imports
            LIMIT 5
        """, {"repo": repo_name, "term": term})

        # in-repo dependencies: which files this one imports, and who imports it
        deps_files = service.run("""
            MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
            WHERE toLower(f.path) CONTAINS toLower($term)
            RETURN f.path AS file,
                   [(f)-[:IMPORTS_FILE]->(d:File) | d.path][..30] AS imports_files,
                   [(u:File)-[:IMPORTS_FILE]->(f) | u.path][..30] AS imported_by_files
            LIMIT 5
        """, {"repo": repo_name, "term": term})

        if deps_by_file or deps_by_class or deps_files:
            results[term] = {
                "by_file": deps_by_file,
                "by_class": deps_by_class,
                "in_repo_files": deps_files,
            }

    results["most_imported"] = service.run("""
        MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
        MATCH (f)-[:IMPORTS]->(m:Module)
        RETURN m.name as module, count(f) as used_by
        ORDER BY used_by DESC LIMIT 10
    """, {"repo": repo_name})

    return results


def _get_class_context(service, repo_name, keywords, entities):
    """For 'tell me about classes' questions."""
    search_terms = (keywords + [e.lower() for e in entities]) or [""]

    results = {}
    for term in search_terms[:3]:
        classes = service.run("""
            MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
            MATCH (f)-[:CONTAINS]->(c:Class)
            WHERE $term = '' OR toLower(c.name) CONTAINS toLower($term)
            OPTIONAL MATCH (c)-[:HAS_METHOD]->(fn:Function)
            OPTIONAL MATCH (c)-[:INHERITS_FROM]->(parent:Class)
            RETURN c.name as name, f.name as file,
                   collect(DISTINCT fn.name) as methods,
                   collect(DISTINCT parent.name) as inherits_from
            LIMIT 8
        """, {"repo": repo_name, "term": term})

        if classes:
            results[term or "all"] = classes

    return results


def _get_function_context(service, repo_name, keywords, entities):
    """For 'find function X' questions."""
    search_terms = keywords + [e.lower() for e in entities]
    results = {}

    for term in search_terms[:4]:
        fns = service.run("""
            MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
            MATCH (f)-[:CONTAINS]->(fn:Function)
            WHERE toLower(fn.name) CONTAINS toLower($term)
            RETURN fn.name as name, f.name as file,
                   fn.line as line, fn.args as args,
                   fn.is_method as is_method
            LIMIT 10
        """, {"repo": repo_name, "term": term})

        if fns:
            results[term] = fns

    return results


def _get_impact_context(service, repo_name, keywords, entities):
    """For 'what breaks if I change X' questions."""
    search_terms = keywords + [e.lower() for e in entities]
    results = {}

    for term in search_terms[:3]:
        # Find what imports a module matching this term
        dependents = service.run("""
            MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
            MATCH (f)-[:IMPORTS]->(m:Module)
            WHERE toLower(m.name) CONTAINS toLower($term)
            RETURN m.name as module,
                   collect(f.name) as imported_by
            LIMIT 5
        """, {"repo": repo_name, "term": term})

        # files that import a file matching the term: the real blast radius of a change
        dependent_files = service.run("""
            MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
            WHERE toLower(f.path) CONTAINS toLower($term)
            RETURN f.path AS file,
                   [(u:File)-[:IMPORTS_FILE]->(f) | u.path][..40] AS imported_by_files
            LIMIT 5
        """, {"repo": repo_name, "term": term})

        if dependents or dependent_files:
            results[term] = {"modules": dependents, "files": dependent_files}

    return results


def _get_general_context(service, repo_name, keywords):
    """Fallback — return a broad overview of the repo."""
    summary = service.run("""
        MATCH (n)
        RETURN labels(n)[0] as type, count(n) as count
    """)

    top_files = service.run("""
        MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
        OPTIONAL MATCH (f)-[:CONTAINS]->(fn:Function)
        RETURN f.name as file, count(fn) as functions
        ORDER BY functions DESC LIMIT 10
    """, {"repo": repo_name})

    return {
        "summary": summary,
        "top_files": top_files
    }

def retrieve_context(repo_name: str, analysis: dict) -> dict:
    service = GraphService()
    intent = analysis["intent"]
    keywords = analysis["keywords"]
    entities = analysis["entities"]

    context = {
        "intent": intent,
        "keywords": keywords,
        "entities": entities,
        "graph_data": {}
    }

    try:
        if intent == "explain_file":
            context["graph_data"] = _get_file_detail_context(service, repo_name, analysis["original_question"])

        elif intent == "explain_concept":
            context["graph_data"] = _get_concept_context(service, repo_name, keywords)

        elif intent == "find_location":
            context["graph_data"] = _get_location_context(service, repo_name, keywords, entities)

        elif intent == "find_dependencies":
            context["graph_data"] = _get_dependency_context(service, repo_name, keywords, entities)

        elif intent == "find_classes":
            context["graph_data"] = _get_class_context(service, repo_name, keywords, entities)

        elif intent == "find_functions":
            context["graph_data"] = _get_function_context(service, repo_name, keywords, entities)

        elif intent == "impact_analysis":
            context["graph_data"] = _get_impact_context(service, repo_name, keywords, entities)

        else:
            context["graph_data"] = _get_general_context(service, repo_name, keywords)

    finally:
        service.close()

    return context


def _get_file_detail_context(service, repo_name, question):
    """
    For questions about a specific file: finds the file name in the question
    and returns everything we know about that file, including which other
    files it imports and which files import it.
    """
    import re
    from backend.parsers.languages import EXTENSIONS

    exts = "|".join(sorted((e[1:] for e in EXTENSIONS), key=len, reverse=True))
    file_matches = re.findall(rf'[\w./-]+\.(?:{exts})\b', question)

    if not file_matches:
        return {}

    results = {}
    for filename in file_matches[:2]:
        name = filename.split("/")[-1]

        # pattern comprehensions keep this to one row per file (the old chain of
        # OPTIONAL MATCHes multiplied rows for every function x class x import)
        file_info = service.run("""
            MATCH (r:Repository {name: $repo})-[:CONTAINS]->(f:File)
            WHERE toLower(f.path) ENDS WITH toLower($name)
            RETURN f.path AS path, f.language AS language, f.lines AS lines,
                   [(f)-[:CONTAINS]->(c:Class) | c.name + " (" + coalesce(c.kind, "class") + ")"][..40] AS classes,
                   [(f)-[:CONTAINS]->(fn:Function) | fn.qualname][..80] AS functions,
                   [(f)-[:IMPORTS]->(m:Module) | m.name][..40] AS external_imports,
                   [(f)-[:IMPORTS_FILE]->(d:File) | d.path][..30] AS imports_files,
                   [(u:File)-[:IMPORTS_FILE]->(f) | u.path][..30] AS imported_by_files
            LIMIT 3
        """, {"repo": repo_name, "name": name})

        if file_info:
            results[name] = file_info if len(file_info) > 1 else file_info[0]

    return results
