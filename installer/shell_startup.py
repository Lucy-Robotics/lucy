"""What the install adds to the startup file of the user's shell. Run alone, it turns on the Tab completion of `lucy`."""

from __future__ import annotations

import os
import shlex
import shutil
import sys
from pathlib import Path


def shell() -> str:
    return Path(os.environ.get("SHELL", "")).name


def startup_file() -> Path | None:
    if shell() == "zsh":
        return Path(os.environ.get("ZDOTDIR") or Path.home()) / ".zshrc"
    if shell() == "bash" and sys.platform.startswith("linux"):
        return Path.home() / ".bashrc"
    return None


def add_line(line: str) -> Path | None:
    path = startup_file()
    if path is None:
        return None
    try:
        if not path.is_file() or line not in path.read_text(encoding="utf-8", errors="replace"):
            with path.open("a", encoding="utf-8") as f:
                f.write(f"\n# Lucy\n{line}\n")
    except OSError:
        return None
    return path


def turn_on_completion(log=print) -> None:
    if os.environ.get("LUCY_BIN_DIR") or startup_file() is None:
        return
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    script = data / "lucy" / f"completion.{shell()}"
    try:
        script.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(__file__).parent / "completions" / f"lucy.{shell()}", script)
    except OSError as error:
        log(f"No Tab completion for lucy: {error}")
        return
    quoted = shlex.quote(str(script))
    path = add_line(f"[ ! -f {quoted} ] || . {quoted}")
    log(f"lucy completion: {path}" if path else f"No Tab completion for lucy: cannot write {startup_file()}")


if __name__ == "__main__":
    turn_on_completion()
