"""Which files DevGraph understands, and how to parse them."""
import importlib
import os

# extension -> (language shown to users, tree-sitter grammar key)
EXTENSIONS = {
    ".py": ("python", "python"),
    ".js": ("javascript", "javascript"), ".jsx": ("javascript", "javascript"),
    ".mjs": ("javascript", "javascript"), ".cjs": ("javascript", "javascript"),
    ".ts": ("typescript", "typescript"), ".mts": ("typescript", "typescript"), ".cts": ("typescript", "typescript"),
    ".tsx": ("typescript", "tsx"),
    ".java": ("java", "java"),
    ".go": ("go", "go"),
    ".rs": ("rust", "rust"),
    ".c": ("c", "c"),
    ".cpp": ("cpp", "cpp"), ".cc": ("cpp", "cpp"), ".cxx": ("cpp", "cpp"),
    ".hpp": ("cpp", "cpp"), ".hh": ("cpp", "cpp"), ".hxx": ("cpp", "cpp"),
    ".h": ("cpp", "cpp"),  # headers: the C++ grammar also parses plain C
}

# grammar key -> (python module, function returning the grammar pointer)
GRAMMARS = {
    "python": ("tree_sitter_python", "language"),
    "javascript": ("tree_sitter_javascript", "language"),
    "typescript": ("tree_sitter_typescript", "language_typescript"),
    "tsx": ("tree_sitter_typescript", "language_tsx"),
    "java": ("tree_sitter_java", "language"),
    "go": ("tree_sitter_go", "language"),
    "rust": ("tree_sitter_rust", "language"),
    "c": ("tree_sitter_c", "language"),
    "cpp": ("tree_sitter_cpp", "language"),
}

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "venv", ".venv", "env", "__pycache__", ".tox", ".nox",
    ".mypy_cache", ".pytest_cache", ".idea", ".vscode", "dist", "build", "target", "out", "vendor",
    "site-packages", "bower_components", ".next", ".nuxt", "coverage", "third_party", "thirdparty",
}
MAX_FILE_BYTES = 1_000_000
MAX_AVG_LINE = 300  # longer than this on average means minified or generated


def language_for(filename: str):
    """Returns (language, grammar_key) or None if the file isn't supported."""
    lower = filename.lower()
    if lower.endswith((".min.js", ".bundle.js", ".d.ts")):
        return None
    return EXTENSIONS.get(os.path.splitext(lower)[1])


def load_grammar(grammar_key: str):
    """Returns a tree-sitter Language, or None if the grammar package isn't installed."""
    from tree_sitter import Language

    module_name, fn_name = GRAMMARS[grammar_key]
    try:
        module = importlib.import_module(module_name)
    except ImportError:
        return None
    return Language(getattr(module, fn_name)())


def supported_languages():
    return sorted({lang for lang, _ in EXTENSIONS.values()})
