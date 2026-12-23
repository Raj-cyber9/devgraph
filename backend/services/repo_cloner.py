import os                                                                                    # lets python interact with the operating system to create files
import shutil                                                                                # provides file management operations , used to delete a repo file in this code
from git import Repo, GitCommandError                                                        # git is a python package , repo is used to interact with the git repositories , 

# this is the folder repos will be stored
REPOS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "repos")                     # ".." means go up a level in the file , start from this file go up two levels and enter the repos folder


def get_repo_name(github_url: str) -> str:
    """
    Extracts the repo name from a GitHub URL.
    e.g. https://github.com/pallets/flask  →  flask
    """
    return github_url.rstrip("/").split("/")[-1].replace(".git", "")                         # https://github.com/pallets/flask.git/  -> https://github.com/pallets/flask.git -> flask.git -> flask                   


def clone_repo(github_url: str) -> dict:
    """
    Clones a GitHub repository to the local repos/ folder.
    Returns a dict with status and the local path.
    """

   
    os.makedirs(REPOS_DIR, exist_ok=True)                                                    # creates the folder on the REPOS_DIR path , checks for error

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