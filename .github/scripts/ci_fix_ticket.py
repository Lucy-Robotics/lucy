#!/usr/bin/env python3
"""Create the OpenProject ticket of a fix and print its link: ci_fix_ticket.py <subject> <description>."""

from __future__ import annotations

import base64
import json
import os
import re
import sys
import urllib.request

HOST = "https://projects.lucy-robotics.com"
FIX_TYPE = "/api/v3/types/10"
VERSION = re.compile(r"v?(\d+(?:\.\d+)*)")


def newest_open_version(versions: list[dict]) -> str | None:
    numbered = [
        ([int(part) for part in found[1].split(".")], version["_links"]["self"]["href"])
        for version in versions
        if version["status"] == "open" and (found := VERSION.fullmatch(version["name"]))
    ]
    return max(numbered)[1] if numbered else None


def api(path: str, payload: dict | None = None) -> dict:
    key = base64.b64encode(f"apikey:{os.environ['OPENPROJECT_TOKEN']}".encode()).decode()
    request = urllib.request.Request(
        f"{HOST}/api/v3/projects/lucy/{path}",
        data=json.dumps(payload).encode() if payload else None,
        headers={"Authorization": f"Basic {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def main() -> None:
    subject, description = sys.argv[1:]
    links = {"type": {"href": FIX_TYPE}}
    if version := newest_open_version(api("versions")["_embedded"]["elements"]):
        links["version"] = {"href": version}
    ticket = api("work_packages", {"subject": subject, "description": {"raw": description}, "_links": links})
    print(f"{HOST}/wp/{ticket['id']}")


if __name__ == "__main__":
    main()
