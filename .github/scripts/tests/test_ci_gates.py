import re
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
REPO = SCRIPTS.parents[1]
PYTEST_COMMAND = re.compile(r"(?:python3? -m pytest|(?<![\w-])pytest)\s+(?!-cov)(?!--version)\S")
NOT_A_RUN = re.compile(r"pip install|^\s*#|^\s*(?:- )?name:|pytest-(?:cov|mock)|^pytest\s*=")


def pytest_lines(path):
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if PYTEST_COMMAND.search(line) and not NOT_A_RUN.search(line):
            yield number, line


def ci_definitions():
    return [*(REPO / ".github" / "workflows").glob("*.yml"), REPO / "pixi.toml"]


def ci_runners():
    return [*SCRIPTS.glob("ci_*.sh"), *SCRIPTS.glob("ci_*.py")]


def test_every_pytest_command_in_the_ci_definitions_loads_the_skip_guard():
    unguarded = [
        f"{path.relative_to(REPO)}:{number}"
        for path in ci_definitions()
        for number, line in pytest_lines(path)
        if "ci_skip_guard" not in line
    ]
    assert unguarded == []


def test_every_ci_runner_that_starts_pytest_loads_the_skip_guard():
    unguarded = [
        path.name
        for path in ci_runners()
        if path.name != "ci_skip_guard.py"
        and any(True for _ in pytest_lines(path))
        and "ci_skip_guard" not in path.read_text(encoding="utf-8")
    ]
    assert unguarded == []
