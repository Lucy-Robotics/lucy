"""Start Lucy: lucyd, the Control Panel, a simulated arm, then the TUI when there is a terminal.

    lucy_start.py
    lucy_start.py --panel    lucyd and the panel, then gives the terminal back
    lucy_start.py --tui      lucyd and the TUI, without the panel
    lucy_start.py --lucyd    lucyd only, in this process: Lucy.exe picks its ports, shows its log and stops it
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time

import module_selection
import place
import running_lucy
import user_modules

sys.path.append(str(place.ROOT / "launcher"))
from network_ips import network_ips  # noqa: E402

PANEL_PORT = running_lucy.RUN / "panel.port"  # so a later start opens the panel where this one put it
LAST_ROBOT = place.ROOT / ".lucy" / "tui.json"  # the TUI starts it again, or says how when it is a real one
SIMULATED_ARM = "so_arm101_urdf"
LOG = place.ROOT / ".lucy" / "lucyd.log"
VITE_SETTINGS = place.ROOT / "control_panel" / ".env"
TIMEOUT_S = 60
# lucyd takes free ports, on this machine only, and writes them down: two Lucy can run side by side.
FREE_PORTS = {"LUCYD_LISTEN": "127.0.0.1:0", "LUCYD_WS_LISTEN": "127.0.0.1:0"}


def vite_setting(name: str) -> str | None:
    text = VITE_SETTINGS.read_text(encoding="utf-8") if VITE_SETTINGS.is_file() else ""
    values = re.findall(rf"^\s*{name}\s*=\s*[\"']?([^\"'\s#]+)", text, re.MULTILINE)
    return values[-1] if values else None


PORT = int(os.environ.get("PORT_CONTROL_PANEL") or vite_setting("VITE_PORT") or 4004)
SCHEME = "https" if (vite_setting("VITE_HTTPS") or "").lower() == "true" else "http"


def url(port: int = PORT, host: str = "localhost") -> str:
    return f"{SCHEME}://{host}:{port}"


def panel_port() -> int:
    return int(PANEL_PORT.read_text() or PORT) if PANEL_PORT.is_file() else PORT  # empty while it is written


def panel_answers(port: int = PORT, host: str = "127.0.0.1") -> bool:
    with socket.socket() as connection:
        connection.settimeout(1)
        return connection.connect_ex((host, port)) == 0


def port_is_taken() -> bool:
    with socket.socket() as panel:
        if os.name != "nt":
            panel.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            panel.bind(("0.0.0.0", PORT))
        except OSError:
            return True
    return panel_answers()


def wait_for(ready, daemon: subprocess.Popen | None = None, timeout_s: float = TIMEOUT_S) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline and (daemon is None or daemon.poll() is None):
        if ready():
            return True
        time.sleep(0.2)
    return False


def build_clone() -> bool:
    return subprocess.run(["cargo", "build", "--quiet", "--release", "--manifest-path",
                           str(place.ROOT / "apps/lucyd/Cargo.toml")]).returncode == 0


def place_vc_runtime() -> None:
    if os.name == "nt":
        # Windows would load an older Visual C++ runtime of the system before the one of Lucy.
        subprocess.run([sys.executable, str(place.ROOT / "launcher/scripts/windows_vc_runtime.py")])


def run_lucyd() -> int:
    user_modules.load()
    place_vc_runtime()
    return subprocess.run([*place.program("lucyd"), "run"], cwd=place.ROOT).returncode


def start_lucyd() -> bool:
    place_vc_runtime()
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("w") as log:
        # On Windows, closing this terminal would stop it.
        daemon = subprocess.Popen([*place.program("lucyd"), "run"], cwd=place.ROOT, stdin=subprocess.DEVNULL,
                                  env={**os.environ, **FREE_PORTS, "PORT_CONTROL_PANEL": str(PORT), "VITE_PORT": str(PORT)},
                                  start_new_session=True, stdout=log, stderr=log,
                                  creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    if wait_for(running_lucy.answers, daemon):
        return True
    print(f"lucyd did not start. {LOG} ends with:", *LOG.read_text(errors="replace").splitlines()[-20:],
          sep="\n", file=sys.stderr)
    if daemon.poll() is None:
        daemon.terminate()
    return False


def start_panel() -> int | None:
    """The port it answers on, or None."""
    try:
        started = running_lucy.lucyctl("start", "control_panel.session", "--wait", capture_output=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return None
    port = panel_port()
    return port if started.returncode == 0 and wait_for(lambda: panel_answers(port)) else None


def start(with_panel: bool = True, has_tui: bool = False) -> int | None:
    """Start what does not run yet. Returns the port of the panel, None when Lucy or its panel did not start."""
    if not place.uses_packages() and not build_clone():
        return None
    complete = [user_modules.load(), running_lucy.check()]
    if has_tui and not all(complete):
        print("\nLucy starts without what is wrong above. Press Enter to go on.", flush=True)
        input()  # The TUI would cover it.
    if running_lucy.answers():
        running_lucy.reload()
    else:
        if with_panel and port_is_taken():
            print(f"Port {PORT} is already used, by another Lucy or another program. Stop it, or start this one with "
                  f"another port: PORT_CONTROL_PANEL={PORT + 1} ROS_DOMAIN_ID=1", file=sys.stderr)
            return None
        if not start_lucyd():
            return None
        PANEL_PORT.write_text(str(PORT))
    if not with_panel:
        return panel_port()
    port = start_panel()
    if port is None:
        print("The Control Panel did not start. Its log: "
              f"{running_lucy.RUN / 'logs' / 'control_panel.dev.log'}", file=sys.stderr)
    return port


def start_robot(has_tui: bool = False) -> None:
    """The panel is not empty: the simulated arm runs until a robot is picked."""
    if running_lucy.robots() or (has_tui and LAST_ROBOT.is_file()):
        return
    if {"emulator", SIMULATED_ARM} <= set(module_selection.selected(place.ROOT)):
        running_lucy.lucyctl("start", running_lucy.SIMULATED + SIMULATED_ARM, stdout=subprocess.DEVNULL)


def open_tui(port: int, panel_was_open: bool) -> int:
    env = {**os.environ, "LUCY_PANEL_URL": url(port),
           "LUCY_PANEL_NETWORK_URLS": " ".join(url(port, ip) for ip in network_ips() if panel_answers(port, ip))}
    if panel_was_open:
        env["LUCY_NO_OPEN"] = "1"
    code = subprocess.run(place.program("lucy-tui"), cwd=place.ROOT, env=env).returncode
    if not wait_for(lambda: not running_lucy.answers(), timeout_s=1):
        print("Lucy and its robot keep running in the background: lucy opens it again, lucy stop stops it.")
    return code


def main(*options: str) -> int:
    if "--lucyd" in options:
        return run_lucyd()
    has_terminal = sys.stdin.isatty() and sys.stdout.isatty()
    panel_was_open = running_lucy.answers() and panel_answers(panel_port())
    port = start(with_panel="--tui" not in options, has_tui=has_terminal and "--panel" not in options)
    if port and not options:
        start_robot(has_terminal)
    if "--panel" not in options and has_terminal and running_lucy.answers():
        return open_tui(port or panel_port(), panel_was_open)  # It shows why the panel did not start.
    if port is None:
        return 1
    print(f"\nLucy is running: {url(port)}\nTo stop everything: lucy stop", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
