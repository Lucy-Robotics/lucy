"""What a module.toml may hold, for the catalog of Lucy (gen_modules.py) and the modules of the user (user_modules.py)."""

from __future__ import annotations

from pathlib import Path

TYPES = {"backends": "backend", "firmwares": "firmware", "drivers": "driver", "addons": "addon", "robots": "robot"}
TABLES = {"name", "summary", "requires", "when", "pixi", "e2e", "api", "units", "tags"}
API_FIELDS = {"topic": {"name", "type", "access", "control"}, "service": {"name", "type"},
              "action": {"name", "type"}, "stream": {"kind", "name", "type"},
              "delegate": {"name", "targets", "follow"}}
TOPIC_ACCESS = {"subscribe", "publish", "both"}


def read_manifest(path: Path) -> dict:
    import tomllib  # Python 3.11: `lucy uninstall` also runs on the older ones that Lucy accepts.

    data = tomllib.loads(path.read_text(encoding="utf-8"))
    if set(data) - TABLES or any(set(t) - {"requires"} for t in data.get("when", {}).values()):
        raise SystemExit(f"{path}: a manifest holds only `name`, `summary`, `requires = [...]`, [when.<module>], [e2e], [api], [pixi...], [units...] and [tags...] tables")
    return data


def display_name(where: str, module_type: str, name: object, mid: str) -> str:
    if name is None and module_type != "robot":
        return mid
    if not isinstance(name, str) or not name.strip():
        raise SystemExit(f'{where}: `name` must be the text interfaces show, and a robot needs one: name = "My Robot"')
    return name


def api_routes(where: str, api: dict) -> dict[str, list[dict]]:
    if set(api) - set(API_FIELDS):
        raise SystemExit(f"{where}: [api] holds only [[api.{'|'.join(API_FIELDS)}]] lists")
    routes = {}
    for kind, entries in sorted(api.items()):
        fields = API_FIELDS[kind]
        required = fields - {"control"}
        if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
            raise SystemExit(f"{where}: each [[api.{kind}]] is a table")
        for entry in entries:
            text = all(isinstance(entry.get(f), str) and entry[f] for f in required)
            if set(entry) - fields or not text or not isinstance(entry.get("control", False), bool):
                raise SystemExit(f"{where}: each [[api.{kind}]] has {sorted(required)} as text, no other field")
            if kind == "topic" and entry["access"] not in TOPIC_ACCESS:
                raise SystemExit(f"{where}: a topic's access is one of {sorted(TOPIC_ACCESS)}")
        routes[kind] = [{**({"control": False} if kind == "topic" else {}), **e} for e in entries]
    return routes
