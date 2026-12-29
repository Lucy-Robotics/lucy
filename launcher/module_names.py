import json
from functools import cache

from .constants import REPO_ROOT


@cache
def _names():
    try:
        catalog = json.loads((REPO_ROOT / "installer" / "modules.json").read_text(encoding="utf-8"))
        return {m["id"]: m["name"] for m in catalog["modules"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def module_name(module_id):
    return _names().get(module_id, module_id)
