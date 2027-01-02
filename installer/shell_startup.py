"""What the install adds to the startup file of the user's shell. Run alone, it turns on the Tab completion of `lucy`."""

from __future__ import annotations

import os
import shlex
import shutil
import sys
from pathlib import Path

from clones import home_folder


def shell() -> str:
    return Path(os.environ.get("SHELL", "")).name


def startup_files() -> dict[str, Path]:
    return {"bash": Path.home() / ".bashrc", "zsh": Path(os.environ.get("ZDOTDIR") or Path.home()) / ".zshrc"}


def startup_file() -> Path | None:
    if shell() == "bash" and not sys.platform.startswith("linux"):
        return None
    return startup_files().get(shell())


def block(line: str) -> str:
    return f"\n# Lucy\n{line}\n"


def completion_script(name: str) -> Path:
    return home_folder("XDG_DATA_HOME", ".local/share") / "lucy" / f"completion.{name}"


def completion_scripts() -> list[Path]:
    return [completion_script(name) for name in startup_files()]


def completion_line(script: Path) -> str:
    quoted = shlex.quote(str(script))
    return f"[ ! -f {quoted} ] || . {quoted}"


def add_line(line: str) -> Path | None:
    path = startup_file()
    if path is None:
        return None
    try:
        if not path.is_file() or line not in path.read_text(encoding="utf-8", errors="replace"):
            with path.open("a", encoding="utf-8") as f:
                f.write(block(line))
    except OSError:
        return None
    return path


def turn_on_completion(log=print) -> None:
    if os.environ.get("LUCY_BIN_DIR") or startup_file() is None:
        return
    script = completion_script(shell())
    try:
        script.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(__file__).parent / "completions" / f"lucy.{shell()}", script)
    except OSError as error:
        log(f"No Tab completion for lucy: {error}")
        return
    path = add_line(completion_line(script))
    log(f"lucy completion: {path}" if path else f"No Tab completion for lucy: cannot write {startup_file()}")


def turn_off_completion() -> None:
    for name, path in startup_files().items():
        if path.is_file():
            before = path.read_bytes()
            after = before.replace(block(completion_line(completion_script(name))).encode(), b"")
            if after != before:
                path.write_bytes(after)


if __name__ == "__main__":
    turn_on_completion()
