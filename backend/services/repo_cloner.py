"""Cloning, and the one place that decides what a repository is called.

A repository is identified by a slug, `owner__repo` (lower-case). GitHub user
names can't contain underscores, so the first `__` always separates the two.
Every other module (graph, API, frontend) uses this slug, which means two
repositories with the same name from different owners never collide.
"""
import os
import re
import shutil
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

from git import GitCommandError, Repo

REPOS_DIR = (Path(__file__).resolve().parent.parent.parent / "repos")

SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,38})__[a-z0-9._-]{1,100}$")
_URL_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?github\.com/"
    r"(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/"
    r"(?P<repo>[A-Za-z0-9._-]+?)(?:\.git)?(?:[/?#].*)?$"
)


class InvalidRepoURL(ValueError):
    pass


class CloneError(RuntimeError):
    pass


@dataclass(frozen=True)
class RepoRef:
    owner: str
    name: str

    @property
    def slug(self) -> str:
        return f"{self.owner}__{self.name}".lower()

    @property
    def display(self) -> str:
        return f"{self.owner}/{self.name}"

    @property
    def clone_url(self) -> str:
        return f"https://github.com/{self.owner}/{self.name}.git"


def parse_github_url(url: str) -> RepoRef:
    """Accepts https://github.com/owner/repo (with or without .git, a trailing
    slash, or a /tree/... suffix). Anything else is rejected, which also rules
    out local paths and exotic git transports."""
    m = _URL_RE.match((url or "").strip())
    if not m:
        raise InvalidRepoURL("Enter a GitHub repository URL like https://github.com/owner/repo")
    owner, name = m.group("owner"), m.group("repo")
    if not name.strip(".") or len(name) > 100:
        raise InvalidRepoURL("That repository name is not valid")
    return RepoRef(owner=owner, name=name)


def local_path(slug: str) -> Path:
    """Folder for a slug. Refuses anything that could point outside repos/."""
    if not SLUG_RE.match(slug or ""):
        raise InvalidRepoURL("Invalid repository id")
    root = REPOS_DIR.resolve()
    path = (root / slug).resolve()
    if path.parent != root:
        raise InvalidRepoURL("Invalid repository id")
    return path


def _force_remove(func, path, *_):
    """Windows keeps .git objects read-only, which makes rmtree fail."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _rmtree(path: Path) -> None:
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_force_remove)
    else:
        shutil.rmtree(path, onerror=_force_remove)


def clone_repo(url: str) -> dict:
    ref = parse_github_url(url)
    path = local_path(ref.slug)
    base = {"repo": ref.slug, "repo_name": ref.slug, "display": ref.display, "local_path": str(path)}
    if path.exists():
        return {**base, "status": "already_exists"}

    REPOS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        # shallow: we only analyse the latest code, and it is far faster
        Repo.clone_from(ref.clone_url, str(path), depth=1, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except GitCommandError as exc:
        if path.exists():
            _rmtree(path)
        detail = (exc.stderr or str(exc)).strip().splitlines()
        raise CloneError(detail[-1] if detail else "git clone failed") from exc
    return {**base, "status": "cloned"}


def delete_repo(slug: str) -> dict:
    path = local_path(slug)
    if not path.exists():
        return {"status": "not_found", "repo": slug}
    _rmtree(path)
    return {"status": "deleted", "repo": slug}
