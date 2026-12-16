from __future__ import annotations

from pathlib import Path
import time


def channel_path(node: str) -> Path:
    return Path(rf"\\.\pipe\lucy-{node}")


class _PipeChannel:
    def __init__(self, path: Path, timeout: float) -> None:
        self._file = open(
            str(path), "r+b", buffering=0
        )  # noqa: SIM115, closed by close()
        self._timeout = timeout
        self._pending = b""

    def sendall(self, data: bytes) -> None:
        self._file.write(data)

    def readline(self) -> str:
        import _winapi
        import msvcrt

        handle = msvcrt.get_osfhandle(self._file.fileno())
        deadline = time.monotonic() + self._timeout
        while b"\n" not in self._pending:
            available = _winapi.PeekNamedPipe(handle, 0)[0]
            if available:
                self._pending += self._file.read(available)
            elif time.monotonic() > deadline:
                raise TimeoutError("the firmware did not answer")
            else:
                time.sleep(0.005)
        line, _, self._pending = self._pending.partition(b"\n")
        return line.decode("utf-8") + "\n"

    def close(self) -> None:
        self._file.close()


def connect(path: Path, timeout: float) -> _PipeChannel:
    return _PipeChannel(path, timeout)
