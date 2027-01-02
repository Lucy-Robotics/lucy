"""Call the GitHub API on this repository, through the gh command of the runner."""

from __future__ import annotations

import json
import os
import subprocess
import uuid


def api(path: str, *options: str, payload: dict | None = None) -> dict | list:
    command = ["gh", "api", *options, f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}"]
    data = json.dumps(payload) if payload else None
    return json.loads(subprocess.run(command, check=True, capture_output=True, text=True, input=data).stdout)


def pages(path: str, key: str | None = None) -> list:
    """Every item of a list, or of the list each page holds under a key."""
    found = api(f"{path}{'&' if '?' in path else '?'}per_page=100", "--paginate", "--slurp")
    return [item for page in found for item in (page[key] if key else page)]


def graphql(query: str, **variables: str | int) -> dict:
    data = json.dumps({"query": query, "variables": variables})
    command = ["gh", "api", "graphql", "--input", "-"]
    return json.loads(subprocess.run(command, check=True, capture_output=True, text=True, input=data).stdout)["data"]


def write_outputs(outputs: dict[str, str]) -> None:
    end = uuid.uuid4().hex
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
        file.writelines(f"{name}<<{end}\n{value}\n{end}\n" for name, value in outputs.items())
