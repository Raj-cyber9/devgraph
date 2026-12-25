# DevGraph

Ask a codebase questions in plain English, and explore it as a graph.

DevGraph clones a GitHub repository, parses its source with tree-sitter, stores the structure
(files, classes, functions, imports and how they connect) in a Neo4j knowledge graph, and answers
questions by retrieving from that graph. The same graph drives an interactive visual explorer.

**Languages:** Python, JavaScript, TypeScript (including JSX and TSX), Java, Go, Rust, C and C++.

## What it does

- **Parses 8 languages** with one shared output format, so the graph never cares what language a file is in.
- **Links files to files.** Relative and in-repo imports are resolved to the files they point at, which is what makes
  "what depends on this?" answerable. Python, JS/TS, Java, C/C++ and Rust (`mod`) are resolved today.
- **Keeps repositories separate.** Every node is scoped to `owner__repo`, so two projects with a `setup.py` never overwrite each other.
- **Answers questions** about a repo using graph retrieval plus Gemini.
- **Explores visually.** Hover a node to inspect it and light up its neighbourhood, click it to ask the chat about it,
  search, filter by node type, and watch nodes lean toward your cursor.

## Architecture

```
GitHub URL
   │  validated: only https://github.com/owner/repo is accepted
   ▼
repo_cloner      shallow clone into repos/owner__repo
   ▼
parsers          tree-sitter, one extractor per language  ->  classes, functions, imports
   ▼
resolver         imports -> file-to-file edges (anything unresolved stays an external module)
   ▼
graph_builder    pure function: parsed files -> rows      (unit-tested without a database)
   ▼
Neo4j            batched writes, uniqueness constraints on every node id
   ▼
query analyzer -> graph retriever -> Gemini              (the /ask endpoint)
   ▼
React + canvas   graph explorer and chat
```

Graph schema:

```
(Repository)-[:CONTAINS]->(File)-[:CONTAINS]->(Class | Function)
(Class)-[:HAS_METHOD]->(Function)        (Class)-[:INHERITS_FROM]->(Class)
(File)-[:IMPORTS_FILE]->(File)           (File)-[:IMPORTS]->(Module)   external packages
```

## Setup

Requirements: Python 3.10+, Node 18+, Git, [Neo4j Desktop](https://neo4j.com/download/) with a running local instance,
and a [Gemini API key](https://aistudio.google.com/apikey).

```bash
# backend
python -m venv venv
venv\Scripts\activate            # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env             # then fill in your Neo4j password and Gemini key
uvicorn backend.main:app --reload

# frontend (second terminal)
cd frontend
npm install
npm run dev
```

Open http://localhost:5173, paste a GitHub URL and press Run.
`GET http://localhost:8000/health` tells you whether the API and Neo4j are reachable.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest                 # parsers for every language, resolver, graph rows, API safety

cd frontend
npm install -D vitest jsdom @testing-library/react @testing-library/dom
npx vitest run --environment jsdom
```

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/repo/clone` | Clone a repository |
| POST | `/repo/build-graph` | Parse it and write the graph |
| POST | `/repo/{id}/ask` | Ask a question |
| GET | `/repo/{id}/graph-data` | Nodes and links for the explorer |
| GET | `/repo/{id}/structure` | Files with their classes and functions |
| GET | `/repo/{id}/dependencies` | Most imported external modules |
| GET | `/repos` | Analysed repositories |
| GET | `/health` | API and database status |
| DELETE | `/repo/delete` | Remove a clone and its graph |

Repository ids look like `pallets__flask`.

## Known limits

- Go imports are parsed but not yet linked to files. TypeScript path aliases (`@/x`) and Rust `use crate::...` are left as external.
- There is no call graph yet: the graph knows what exists and what imports what, not which function calls which.
- Prototype-style JavaScript (for example Express) has functions but no classes.
- Python function bodies are not entered, so nested helper functions are not recorded.

## Roadmap

- [ ] Assistant that can read source code and follow up across a conversation
- [ ] Call graph and impact analysis
- [ ] Switch to the supported Gemini SDK
- [ ] Multiple repositories in a sidebar
- [ ] Repo health: dead code, circular dependencies, hotspots

## License

MIT
