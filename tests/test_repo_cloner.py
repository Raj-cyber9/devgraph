import pytest

from backend.services import repo_cloner as rc


@pytest.mark.parametrize("url,slug", [
    ("https://github.com/pallets/flask", "pallets__flask"),
    ("https://github.com/pallets/flask.git", "pallets__flask"),
    ("https://github.com/pallets/flask/", "pallets__flask"),
    ("https://github.com/Pallets/Flask/tree/main/src", "pallets__flask"),
    ("github.com/raj/raj.github.io", "raj__raj.github.io"),
    ("http://www.github.com/a-b/c_d", "a-b__c_d"),
    ("  https://github.com/x/.github  ", "x__.github"),
])
def test_valid_urls(url, slug):
    assert rc.parse_github_url(url).slug == slug


@pytest.mark.parametrize("url", [
    "https://github.com/x/..", "https://github.com/x/.", "https://github.com/x/../..",
    "https://evil.com/pallets/flask", "file:///etc/passwd", "ext::sh -c 'rm -rf /'",
    "/home/user/repo", "https://github.com/pallets", "", "https://github.com/-bad/repo/../x",
    "https://github.com//flask",
])
def test_rejected_urls(url):
    with pytest.raises(rc.InvalidRepoURL):
        rc.parse_github_url(url)


def test_github_pages_repo_keeps_its_name():
    # the old code used .replace(".git", "") and turned this into "rajhub.io"
    assert rc.parse_github_url("https://github.com/raj/raj.github.io").name == "raj.github.io"


@pytest.mark.parametrize("slug", ["..", "../x", "a__b/../..", "pallets__flask/../..", "", "nounderscore", "A__b", "a__"])
def test_local_path_refuses_escapes(slug):
    with pytest.raises(rc.InvalidRepoURL):
        rc.local_path(slug)


def test_delete_cannot_leave_repos_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(rc, "REPOS_DIR", tmp_path / "repos")
    (tmp_path / "repos" / "a__b").mkdir(parents=True)
    precious = tmp_path / "precious.txt"
    precious.write_text("keep me")
    with pytest.raises(rc.InvalidRepoURL):
        rc.delete_repo("..")
    assert precious.exists()
    assert rc.delete_repo("a__b")["status"] == "deleted"
    assert rc.delete_repo("a__b")["status"] == "not_found"


def test_delete_handles_read_only_files(tmp_path, monkeypatch):
    import os, stat
    monkeypatch.setattr(rc, "REPOS_DIR", tmp_path / "repos")
    d = tmp_path / "repos" / "a__b" / ".git" / "objects"
    d.mkdir(parents=True)
    f = d / "pack"
    f.write_text("x")
    os.chmod(f, stat.S_IREAD)
    assert rc.delete_repo("a__b")["status"] == "deleted"
