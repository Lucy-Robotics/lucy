import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import github_api


def test_pages_are_joined_and_keep_the_query_of_the_path(monkeypatch):
    asked = []
    monkeypatch.setattr(github_api, "api", lambda path, *options: asked.append(path) or [[1, 2], [3]])
    assert github_api.pages("pulls/7/files") == [1, 2, 3]
    github_api.pages("pulls/comments?since=today")
    assert asked == ["pulls/7/files?per_page=100", "pulls/comments?since=today&per_page=100"]


def test_items_under_a_key_are_joined(monkeypatch):
    monkeypatch.setattr(github_api, "api", lambda *_: [{"jobs": ["a"]}, {"jobs": ["b"]}])
    assert github_api.pages("actions/runs/1/jobs", "jobs") == ["a", "b"]
