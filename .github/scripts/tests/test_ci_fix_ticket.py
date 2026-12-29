import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ci_fix_ticket import newest_open_version


def version(name, status="open"):
    return {"name": name, "status": status, "_links": {"self": {"href": name}}}


def test_the_ticket_gets_the_newest_open_version():
    versions = [version("v0.9.0"), version("v0.10.0"), version("v0.11.0", "closed"), version("Backlog")]
    assert newest_open_version(versions) == "v0.10.0"
    assert newest_open_version([version("Backlog")]) is None
