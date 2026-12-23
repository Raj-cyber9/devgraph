from fastapi import FastAPI
from pydantic import BaseModel
from backend.services.repo_cloner import clone_repo, delete_repo
from backend.parsers.python_parser import parse_repository
from backend.graph.graph_builder import build_graph_from_repo
from backend.graph.graph_service import GraphService
import os
from backend.ai.query_analyzer import analyze_query
from backend.ai.graph_retreiver import retrieve_context
from backend.ai.ai_answer import get_ai_answer
from fastapi.middleware.cors import CORSMiddleware



app = FastAPI(title="DevGraph API", version="0.1.0")
REPOS_DIR = os.path.join(os.path.dirname(__file__), "..", "repos")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
class RepoRequest(BaseModel):
    github_url: str


@app.get("/")
def root():
    return {"message": "DevGraph is running"}


@app.post("/repo/clone")
def clone(request: RepoRequest):
    return clone_repo(request.github_url)


@app.delete("/repo/delete")
def delete(request: RepoRequest):
    return delete_repo(request.github_url)


@app.post("/repo/parse")
def parse(request: RepoRequest):
    repo_name = request.github_url.rstrip("/").split("/")[-1]
    repo_path = os.path.join(REPOS_DIR, repo_name)
    if not os.path.exists(repo_path):
        return {"error": "Repo not found. Clone it first."}
    parsed = parse_repository(repo_path)
    return {
        "summary": {
            "files_parsed": len(parsed),
            "total_functions": sum(len(f["functions"]) for f in parsed),
            "total_classes": sum(len(f["classes"]) for f in parsed),
        },
        "files": parsed
    }


@app.post("/repo/build-graph")
def build_graph(request: RepoRequest):
    """
    Parses a cloned repo and stores everything in Neo4j.
    This is the main pipeline endpoint.
    """
    repo_name = request.github_url.rstrip("/").split("/")[-1]
    repo_path = os.path.join(REPOS_DIR, repo_name)

    if not os.path.exists(repo_path):
        return {"error": "Repo not found. Clone it first."}

    summary = build_graph_from_repo(repo_name, repo_path)
    return {"repo": repo_name, "graph_summary": summary}


@app.get("/repo/{repo_name}/structure")
def get_structure(repo_name: str):
    """Returns all files with their functions and classes."""
    service = GraphService()
    result = service.get_file_structure(repo_name)
    service.close()
    return result


@app.get("/repo/{repo_name}/dependencies")
def get_dependencies(repo_name: str):
    """Returns the most heavily imported modules in this repo."""
    service = GraphService()
    result = service.get_most_imported_modules(repo_name)
    service.close()
    return result


@app.get("/function/{function_name}")
def find_function(function_name: str):
    """Finds a function by name across all repos in the graph."""
    service = GraphService()
    result = service.find_function(function_name)
    service.close()
    return result

class QuestionRequest(BaseModel):
    question: str


@app.post("/repo/{repo_name}/ask")
def ask_question(repo_name: str, request: QuestionRequest):
    """
    The core DevGraph endpoint.
    Ask any natural language question about a repository.
    """

    # Step 1 — understand the question
    analysis = analyze_query(request.question)

    # Step 2 — fetch relevant graph data from Neo4j
    context = retrieve_context(repo_name, analysis)

    # Step 3 — send to Gemini and get an answer
    answer = get_ai_answer(repo_name, request.question, context)

    return {
        "question": request.question,
        "intent_detected": analysis["intent"],
        "keywords": analysis["keywords"],
        "answer": answer
    }


@app.get("/repo/{repo_name}/graph-data")
def get_graph_data(repo_name: str):
    """
    Returns the repo structure as nodes + links for visualization.
    """
    service = GraphService()
    result = service.get_graph_data(repo_name)
    service.close()
    return result