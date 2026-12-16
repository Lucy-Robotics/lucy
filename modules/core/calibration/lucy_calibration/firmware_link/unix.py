from __future__ import annotations

import os
from pathlib import Path
import socket
import tempfile


def channel_path(node: str) -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return Path(runtime) / "lucy" / f"{node}.sock"
    return Path(tempfile.gettempdir()) / f"lucy-{os.geteuid()}" / f"{node}.sock"


class _SocketChannel:
    def __init__(self, sock: socket.socket) -> None:
        self._sock = sock
        self._lines = sock.makefile("r", encoding="utf-8")

    def sendall(self, data: bytes) -> None:
        self._sock.sendall(data)

    def readline(self) -> str:
        return self._lines.readline()

    def close(self) -> None:
        self._lines.close()
        self._sock.close()


def connect(path: Path, timeout: float) -> _SocketChannel:
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect(str(path))
    except OSError:
        sock.close()
        raise
    return _SocketChannel(sock)
