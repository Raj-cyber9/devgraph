"""Walks a repository and turns every supported source file into structured data."""
import os
from collections import Counter

from tree_sitter import Parser

from .extractors import cpp, go, java, javascript, python, rust
from .languages import MAX_AVG_LINE, MAX_FILE_BYTES, SKIP_DIRS, language_for, load_grammar

# language -> function(root, src) -> result
_EXTRACTORS = {
    "python": python.extract,
    "javascript": lambda root, src: javascript.extract(root, src, "javascript"),
    "typescript": lambda root, src: javascript.extract(root, src, "typescript"),
    "java": java.extract,
    "go": go.extract,
    "rust": rust.extract,
    "c": lambda root, src: cpp.extract(root, src, "c"),
    "cpp": lambda root, src: cpp.extract(root, src, "cpp"),
}


class ParserPool:
    """One tree-sitter Parser per grammar. Parsers are not thread-safe, so a
    pool lives for a single repository parse instead of being a global."""

    def __init__(self):
        self._parsers = {}

    def get(self, grammar_key):
        if grammar_key not in self._parsers:
            lang = load_grammar(grammar_key)
            self._parsers[grammar_key] = Parser(lang) if lang is not None else None
        return self._parsers[grammar_key]


def parse_source(src: bytes, language: str, grammar_key: str, pool: ParserPool | None = None) -> dict:
    pool = pool or ParserPool()
    parser = pool.get(grammar_key)
    if parser is None:
        raise RuntimeError(f"grammar for {grammar_key} is not installed")
    root = parser.parse(src).root_node
    result = _EXTRACTORS[language](root, src)
    result["has_errors"] = root.has_error
    return result


def parse_file(abs_path: str, rel_path: str, pool: ParserPool | None = None) -> dict | None:
    """Parses one file. Returns None when the file should be skipped."""
    spec = language_for(os.path.basename(abs_path))
    if spec is None:
        return None
    language, grammar_key = spec
    if os.path.getsize(abs_path) > MAX_FILE_BYTES:
        return None
    with open(abs_path, "rb") as f:
        src = f.read()
    if not src.strip():
        return None
    lines = src.count(b"\n") + 1
    if len(src) / lines > MAX_AVG_LINE:
        return None
    result = parse_source(src, language, grammar_key, pool)
    result.update(path=rel_path.replace(os.sep, "/"), lines=lines)
    return result


def parse_repository(repo_path: str):
    """Returns (files, stats). A file that fails to parse is reported, never fatal."""
    pool = ParserPool()
    files, errors = [], []
    skipped = Counter()

    for root_dir, dirs, names in os.walk(repo_path):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") or d == ".github")
        for name in sorted(names):
            if language_for(name) is None:
                continue
            abs_path = os.path.join(root_dir, name)
            rel = os.path.relpath(abs_path, repo_path)
            try:
                parsed = parse_file(abs_path, rel, pool)
            except Exception as exc:  # one bad file must not sink the whole repo
                errors.append({"path": rel.replace(os.sep, "/"), "error": f"{type(exc).__name__}: {exc}"})
                continue
            if parsed is None:
                skipped["too_large_or_generated"] += 1
            else:
                files.append(parsed)

    by_language = Counter(f["language"] for f in files)
    stats = {
        "files": len(files),
        "by_language": dict(by_language.most_common()),
        "classes": sum(len(f["classes"]) for f in files),
        "functions": sum(len(f["functions"]) for f in files),
        "skipped": dict(skipped),
        "errors": errors[:20],
        "error_count": len(errors),
    }
    return files, stats
