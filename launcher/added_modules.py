"""The robot or backend that `lucy add` just installed is the one Lucy starts on."""

import json

from .constants import REPO_ROOT

SWITCH_FILE = REPO_ROOT / ".lucy" / "switch_to.json"


def request_switch(modules, path=SWITCH_FILE):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"modules": list(modules)}), encoding="utf-8")


def take_switch_request(path=SWITCH_FILE):
    try:
        modules = json.loads(path.read_text(encoding="utf-8"))["modules"]
        path.unlink()
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return [m for m in modules if isinstance(m, str)]


def switch_to_added(state, modules):
    """Select the first robot and the first backend of `modules`, in the order they were added."""
    robots = state._robot_packages()
    backends = [p for p in state.packages if p.choice == "backend"]
    for group, module_of in ((robots, lambda p: p.requires_pkg), (backends, lambda p: p.requires_module)):
        chosen = next((p for m in modules for p in group if module_of(p) == m), None)
        if chosen:
            for pkg in group:
                pkg.selected = pkg is chosen
