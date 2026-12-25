from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Path, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from neo4j.exceptions import AuthError, ServiceUnavailable
from pydantic import BaseModel

from backend.ai.ai_answer import get_ai_answer
from backend.ai.graph_retreiver import retrieve_context
from backend.ai.query_analyzer import analyze_query
from backend.graph.graph_builder import build_graph_from_repo
from backend.graph.graph_service import GraphService, close_driver
from backend.parsers.languages import supported_languages
from backend.parsers.parser import parse_repository
from backend.services.repo_cloner import (
    SLUG_RE, CloneError, InvalidRepoURL, clone_repo, delete_repo, local_path, parse_github_url,
)

# A repository id always looks like `owner__repo`. Validating it here keeps odd values out of every query.
RepoId = Path(..., pattern=SLUG_RE.pattern, description="Repository id, e.g. pallets__flask")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        service = GraphService()
        service.verify()
        service.ensure_schema()
        print("Neo4j connected, schema ready.")
    except Exception as exc:  # the API still starts, so /health can explain what is wrong
        print(f"WARNING: Neo4j is not ready: {exc}")
    yield
    close_driver()


app = FastAPI(title="DevGraph API", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ServiceUnavailable)
@app.exception_handler(AuthError)
async def neo4j_down(_: Request, exc: Exception):
    hint = "wrong Neo4j password in .env" if isinstance(exc, AuthError) else "Neo4j is not running"
    return JSONResponse(status_code=503, content={"detail": f"Cannot use the graph database: {hint}."})


class RepoRequest(BaseModel):
    github_url: str


class QuestionRequest(BaseModel):
    question: str


def _ref(url: str):
    try:
        return parse_github_url(url)
    except InvalidRepoURL as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/")
def root():
    return {"message": "DevGraph is running", "languages": supported_languages()}


@app.get("/health")
def health():
    try:
        GraphService().verify()
        neo4j = "ok"
    except Exception as exc:
        neo4j = f"unavailable: {type(exc).__name__}"
    return {"api": "ok", "neo4j": neo4j}


@app.post("/repo/clone")
def clone(request: RepoRequest):
    try:
        return clone_repo(request.github_url)
    except InvalidRepoURL as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except CloneError as exc:
        raise HTTPException(status_code=502, detail=f"Could not clone that repository: {exc}")


@app.delete("/repo/delete")
def delete(request: RepoRequest):
    ref = _ref(request.github_url)
    result = delete_repo(ref.slug)
    GraphService().clear_repo(ref.slug)
    return result


@app.post("/repo/parse")
def parse(request: RepoRequest):
    """Debug helper: parse without touching the database."""
    ref = _ref(request.github_url)
    path = local_path(ref.slug)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Clone the repository first.")
    files, stats = parse_repository(str(path))
    return {"repo": ref.slug, "stats": stats,
            "files": [{"path": f["path"], "language": f["language"], "classes": len(f["classes"]),
                       "functions": len(f["functions"]), "imports": len(f["imports"])} for f in files]}


@app.post("/repo/build-graph")
def build_graph(request: RepoRequest):
    ref = _ref(request.github_url)
    try:
        clone_repo(request.github_url)  # no-op when it is already on disk
        result = build_graph_from_repo(ref, str(local_path(ref.slug)))
    except CloneError as exc:
        raise HTTPException(status_code=502, detail=f"Could not clone that repository: {exc}")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {"repo": ref.slug, "display": ref.display, **result}


@app.get("/repos")
def repos():
    return GraphService().list_repos()


@app.get("/repo/{repo_name}/structure")
def get_structure(repo_name: str = RepoId):
    return GraphService().get_file_structure(repo_name)


@app.get("/repo/{repo_name}/dependencies")
def get_dependencies(repo_name: str = RepoId):
    return GraphService().get_most_imported_modules(repo_name)


@app.get("/repo/{repo_name}/graph-data")
def get_graph_data(repo_name: str = RepoId):
    return GraphService().get_graph_data(repo_name)


@app.get("/function/{function_name}")
def find_function(function_name: str, repo: str | None = None):
    return GraphService().find_function(function_name, repo)


@app.post("/repo/{repo_name}/ask")
def ask_question(request: QuestionRequest, repo_name: str = RepoId):
    analysis = analyze_query(request.question)
    context = retrieve_context(repo_name, analysis)
    answer = get_ai_answer(repo_name, request.question, context)
    return {
        "question": request.question,
        "intent_detected": analysis["intent"],
        "keywords": analysis["keywords"],
        "answer": answer,
    }
