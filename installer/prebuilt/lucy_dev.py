"""lucy dev: a Control Panel that shows each change of the user's modules as soon as a file is saved."""

import contextlib
import os
import signal
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

import lucy_start
import panel_build
import running_lucy
import user_modules

PORT = lucy_start.PORT + 1


def start_vite(interfaces: list[Path]) -> subprocess.Popen:
    """Vite compiles the interfaces as they are saved, and shows their errors in the page.

    It only finds a new interface when it starts. Its log only repeats that a robot is starting."""
    try:
        panel_build.install_libraries(interfaces)
    except subprocess.CalledProcessError as error:
        if "npm" not in error.cmd:
            raise
        print("npm could not install the libraries of an addon: fix its package.json and save it.", file=sys.stderr)
    return subprocess.Popen([*panel_build.NODE, "yarn", "dev", "--strictPort", "--logLevel", "silent"],
                            cwd=panel_build.SOURCES, env={**os.environ, "VITE_PORT": str(PORT)})


def has_browser() -> bool:
    """Without a display, Linux would open a text browser in this terminal."""
    return sys.platform != "linux" or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def show(url: str) -> None:
    print(f"\nEach change you save shows here: {url}", flush=True)
    if sys.stdout.isatty() and not os.environ.get("LUCY_NO_OPEN") and has_browser():
        webbrowser.open(url)


def stop(vite: subprocess.Popen | None) -> None:
    if vite:
        vite.terminate()
        vite.wait()


def robot_files() -> dict[Path, float]:
    """The files a robot reads when it starts: all but the interfaces and the hidden files."""
    files = {}
    for folder in user_modules.folders():
        for path in folder.rglob("*"):
            parts = path.relative_to(folder).parts
            # A folder changes with each hidden file written in it.
            if path.is_dir() or parts[0] == "panel" or any(part.startswith((".", "__pycache__")) for part in parts):
                continue
            with contextlib.suppress(FileNotFoundError):  # An editor replaces a file while it saves it.
                files[path] = path.stat().st_mtime
    return files


def saved_libraries() -> dict[Path, float]:
    """When each interface last saved the list of its libraries, 0 without one."""
    saved = dict.fromkeys(panel_build.interfaces(), 0.0)
    for panel in saved:
        with contextlib.suppress(FileNotFoundError):
            saved[panel] = (panel / "package.json").stat().st_mtime
    return saved


def follow_changes(stopped: list) -> None:
    vite, interfaces, shown, files = None, None, None, robot_files()
    while not stopped:
        if robot_files() != files:
            files = robot_files()
            user_modules.load()
            if running_lucy.reload():
                running_lucy.restart_simulated_robot()
        if saved_libraries() != interfaces:
            interfaces = saved_libraries()
            stop(vite)
            # Without an interface, the panel of Lucy is enough, and Node is not downloaded.
            vite = start_vite(list(interfaces)) if interfaces else None
            url = f"http://localhost:{PORT}" if vite else f"http://localhost:{lucy_start.panel_port()}"
            if url != shown:
                show(url)
                print("Ctrl-C ends developer mode.", flush=True)
                shown = url
        if vite and vite.poll() is not None and not stopped:
            print(f"The Control Panel stopped. Is port {PORT} used by another program?", file=sys.stderr)
            break
        time.sleep(0.5)
    stop(vite)


def main() -> int:
    stopped = []
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stopped.append(True))
    # It ends at once when Lucy already runs.
    lucy = subprocess.Popen([sys.executable, lucy_start.__file__, "--dev"])
    try:
        while not lucy_start.start_panel():
            if lucy.poll() or stopped:
                return 1
            time.sleep(0.2)
        follow_changes(stopped)
    except subprocess.CalledProcessError:
        return 1
    finally:
        if lucy.poll() is None:
            if os.name == "nt":
                subprocess.run(["lucyctl", "shutdown"])  # terminate() would leave lucyd and its robot running
            lucy.terminate()
        lucy.wait()
    return 0 if panel_build.build() else 1


if __name__ == "__main__":
    sys.exit(main())
