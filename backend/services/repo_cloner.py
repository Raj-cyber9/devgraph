import os
import shutil
from git import Repo, GitCommandError

# repos will be stored
REPOS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "repos")


def get_repo_name(github_url: str) -> str:
    """
    Extracts the repo name from a GitHub URL.
    e.g. https://github.com/pallets/flask  →  flask
    """
    return github_url.rstrip("/").split("/")[-1].replace(".git", "")


def clone_repo(github_url: str) -> dict:
    """
    Clones a GitHub repository to the local repos/ folder.
    Returns a dict with status and the local path.
    """

   
    os.makedirs(REPOS_DIR, exist_ok=True)

    repo_name = get_repo_name(github_url)
    local_path = os.path.join(REPOS_DIR, repo_name)

    # If already cloned, don't clone again — just return the path
    if os.path.exists(local_path):
        return {
            "status": "already_exists",
            "repo_name": repo_name,
            "local_path": local_path
        }

    try:
        print(f"Cloning {github_url} into {local_path} ...")
        Repo.clone_from(github_url, local_path)
        print("Clone complete.")
        return {
            "status": "cloned",
            "repo_name": repo_name,
            "local_path": local_path
        }

    except GitCommandError as e:
        # catch things like: repo not found, no internet, bad URL
        return {
            "status": "error",
            "repo_name": repo_name,
            "local_path": None,
            "error": str(e)
        }


def delete_repo(github_url: str) -> dict:
    """
    Deletes a cloned repo from disk.
    Useful for re-cloning or cleanup.
    """
    repo_name = get_repo_name(github_url)
    local_path = os.path.join(REPOS_DIR, repo_name)

    if not os.path.exists(local_path):
        return {"status": "not_found", "repo_name": repo_name}

    shutil.rmtree(local_path)
    return {"status": "deleted", "repo_name": repo_name}