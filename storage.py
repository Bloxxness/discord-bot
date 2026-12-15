"""JSON storage in a GitHub repo, or local files if GITHUB_TOKEN is unset."""
import json
from pathlib import Path

from github import Auth, Github, UnknownObjectException

import config

_repo = None
if config.GITHUB_TOKEN:
    _repo = Github(auth=Auth.Token(config.GITHUB_TOKEN)).get_repo(config.MEMORY_REPO)


def load(name):
    # Only "file doesn't exist" means empty. Other errors must stop startup,
    # otherwise the next save would overwrite real data with nothing.
    if _repo is None:
        path = Path(name)
        return json.loads(path.read_text("utf-8")) if path.exists() else {}
    try:
        return json.loads(_repo.get_contents(name).decoded_content)
    except UnknownObjectException:
        return {}


def save(name, text):
    """Blocking. Call through asyncio.to_thread."""
    if _repo is None:
        tmp = Path(name + ".tmp")
        tmp.write_text(text, "utf-8")
        tmp.replace(name)
        return
    try:
        sha = _repo.get_contents(name).sha
    except UnknownObjectException:
        _repo.create_file(name, f"Create {name}", text)
    else:
        _repo.update_file(name, f"Update {name}", text, sha)
