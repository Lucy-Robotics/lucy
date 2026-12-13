"""Every relative link in a tracked markdown file points at a file or folder that exists."""

import re
import subprocess
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / "pixi.toml").is_file())
LINK = re.compile(r"\]\(([^)\s]+)\)")
EXTERNAL = re.compile(r"[a-z][a-z0-9+.-]*:|#")


def _broken_links():
    files = subprocess.run(["git", "ls-files", "*.md"], cwd=REPO, capture_output=True, text=True, check=True)
    for name in files.stdout.split():
        path = REPO / name
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for target in LINK.findall(line):
                local = target.split("#")[0]
                if local and not EXTERNAL.match(target) and not (path.parent / local).exists():
                    yield f"{name}:{number}: {target}"


def test_relative_markdown_links_resolve():
    broken = list(_broken_links())
    assert not broken, "broken links:\n" + "\n".join(broken)
