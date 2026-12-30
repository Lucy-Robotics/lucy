"""
Minimal lucyd client: newline-delimited JSON over TCP (lucyd-proto, PROTO_VERSION 2).

Used by the config pipeline to restart ``<backend>.stack@<instance>`` through lucyd
instead of the legacy ``/lucy_control/restart`` Trigger service (multi-robot plan,
phase 5). The wire format: requests are ``{"id": N, ...command}``, replies are
``{"type": "response", "id": N, "reply": {...}}`` or ``{"type": "response", "id": N,
"error": "..."}``; events (``{"type": "event", ...}``) may be interleaved and are
skipped here.
"""

from __future__ import annotations

from contextlib import closing
import json
import os
from pathlib import Path
import socket
import threading

PROTO_VERSION = 2
REAL_ROBOT_STACK = "hardware.stack@"


class LucydError(Exception):
    """lucyd replied with an error, or the transport failed."""


class _TransportError(LucydError):
    """Socket-level failure (retryable once by reconnecting)."""


class LucydClient:
    def __init__(
        self,
        sock: socket.socket,
        proto: int = PROTO_VERSION,
        address: tuple[str, int] | None = None,
        timeout: float = 5.0,
    ):
        self._sock = sock
        self._file = sock.makefile("rw", encoding="utf-8")
        self._next_id = 0
        self._proto = proto
        self._address = address
        self._timeout = timeout
        self._lock = threading.Lock()

    @classmethod
    def connect(
        cls,
        address: tuple[str, int],
        timeout: float = 5.0,
        proto: int = PROTO_VERSION,
    ) -> "LucydClient":
        try:
            sock = socket.create_connection(address, timeout=timeout)
        except OSError as error:
            raise LucydError(
                f"cannot connect to lucyd at {address}: {error}"
            ) from error
        # The timeout stays on the socket: a read that never completes raises
        # TimeoutError (an OSError), turned into LucydError by request().
        client = cls(sock, proto, address, timeout)
        try:
            client.hello()
        except BaseException:
            client.close()
            raise
        return client

    @staticmethod
    def parse_address(text: str, source: str = "address") -> tuple[str, int]:
        host, _, port = text.strip().rpartition(":")
        if not host or not port.isdigit():
            raise LucydError(f"{source} is not a host:port address: {text!r}")
        return host, int(port)

    @classmethod
    def from_address_file(cls, path: str | Path, timeout: float = 5.0) -> "LucydClient":
        try:
            text = Path(path).read_text()
        except OSError as error:
            raise LucydError(
                f"cannot read lucyd address file {path}: {error}"
            ) from error
        return cls.connect(cls.parse_address(text, str(path)), timeout=timeout)

    @classmethod
    def from_environment(
        cls, workspace: str | Path, timeout: float = 5.0
    ) -> "LucydClient":
        """``LUCYD_ADDR`` (as the lucyd tools), else ``<workspace>/.lucy/run/lucyd.addr``."""
        address = os.environ.get("LUCYD_ADDR")
        if address:
            return cls.connect(
                cls.parse_address(address, "LUCYD_ADDR"), timeout=timeout
            )
        return cls.from_address_file(
            Path(workspace) / ".lucy" / "run" / "lucyd.addr", timeout=timeout
        )

    def hello(self) -> dict:
        reply = self.request({"cmd": "hello", "proto": self._proto})
        if reply.get("kind") != "hello":
            raise LucydError(f"unexpected hello reply: {reply!r}")
        if reply.get("proto") != self._proto:
            raise LucydError(
                f"protocol mismatch: client {self._proto}, daemon {reply.get('proto')}"
            )
        return reply

    def request(self, command: dict) -> dict:
        """
        Send one command, skip interleaved events, return its reply object.

        Transport and decoding failures are LucydError. After a socket error the
        connection is re-established once (with a new hello) and the command resent.
        """
        with self._lock:
            try:
                return self._exchange(command)
            except _TransportError as first:
                if self._address is None or command.get("cmd") == "hello":
                    raise LucydError(str(first)) from first
                try:
                    self._reconnect()
                    return self._exchange(command)
                except _TransportError as second:
                    raise LucydError(str(second)) from second

    def _reconnect(self) -> None:
        try:
            self._file.close()
        except OSError:
            pass
        self._sock.close()
        try:
            self._sock = socket.create_connection(self._address, timeout=self._timeout)
        except OSError as error:
            raise _TransportError(f"cannot reconnect to lucyd: {error}") from error
        self._file = self._sock.makefile("rw", encoding="utf-8")
        self._next_id = 0
        try:
            hello = self._exchange({"cmd": "hello", "proto": self._proto})
        except LucydError as error:
            raise _TransportError(f"hello after reconnect failed: {error}") from error
        if hello.get("proto") != self._proto:
            raise _TransportError("protocol mismatch after reconnect")

    def _exchange(self, command: dict) -> dict:
        self._next_id += 1
        request_id = self._next_id
        try:
            self._file.write(json.dumps({"id": request_id, **command}) + "\n")
            self._file.flush()
            while True:
                line = self._file.readline()
                if not line:
                    raise _TransportError("lucyd closed the connection")
                try:
                    message = json.loads(line)
                except ValueError as error:
                    raise _TransportError(
                        f"malformed lucyd message: {error}"
                    ) from error
                if not isinstance(message, dict):
                    raise _TransportError(f"unexpected lucyd message: {message!r}")
                if (
                    message.get("type") == "response"
                    and message.get("id") == request_id
                ):
                    error = message.get("error")
                    if error is not None:
                        raise LucydError(error)
                    return message.get("reply") or {}
        except (OSError, ValueError) as error:  # incl. TimeoutError, UnicodeDecodeError
            raise _TransportError(f"lucyd connection failed: {error}") from error

    def start(self, unit: str, args: list[str] | None = None) -> dict:
        """Start a unit; the reply names it, as lucyd picks the instance of ``x@``."""
        command: dict = {"cmd": "start", "unit": unit}
        if args:
            command["args"] = args
        return self.request(command)

    def restart(self, unit: str) -> dict:
        return self.request({"cmd": "restart", "unit": unit})

    def stop(self, unit: str) -> dict:
        return self.request({"cmd": "stop", "unit": unit})

    def list_units(self) -> list[dict]:
        reply = self.request({"cmd": "list"})
        units: list[dict] = []
        for module in reply.get("modules", []):
            units.extend(module.get("units", []))
        return units

    def find_stack_unit(self, instance: str) -> str:
        """
        Find the unit a config reload restarts: the live ``<backend>.stack@<instance>``.

        The unit is matched on its name inside backend modules (``instance_of`` is the
        template name and says nothing about the instance). The robot target is not
        used: a hardware instance also runs ``<robot>.robot@``, and only the stack
        (urdf, rsp, control, controllers) is what a reload must restart. An inactive
        or failed unit is a stale entry, unless its start is still queued: it waits for
        its members. None or several matches is a LucydError.
        """
        if not instance:
            raise LucydError("no instance given to find the stack unit")
        suffix = f".stack@{instance}"
        found: list[str] = []
        reply = self.request({"cmd": "list"})
        for module in reply.get("modules", []):
            if module.get("module_type") != "backend":
                continue
            for unit in module.get("units", []):
                name = unit.get("name", "")
                if (
                    name.endswith(suffix)
                    and not unit.get("template")
                    and (
                        unit.get("state") not in ("inactive", "failed")
                        or unit.get("job") in ("start", "restart")
                    )
                ):
                    found.append(name)
        if len(found) > 1:
            raise LucydError(
                f"several active *{suffix} units: {', '.join(sorted(found))}"
            )
        if not found:
            raise LucydError(f"no active *{suffix} unit known to lucyd")
        return found[0]

    def close(self) -> None:
        try:
            self._file.close()
        finally:
            self._sock.close()


def runs_a_simulator() -> bool:
    """Tell whether another backend stands in for the robot; False when lucyd cannot say."""
    try:
        with closing(
            LucydClient.from_environment(
                os.environ.get("LUCY_WORKSPACE", "."), timeout=0.5
            )
        ) as client:
            stack = client.find_stack_unit(os.environ.get("LUCY_INSTANCE", ""))
    except LucydError:
        return False
    return not stack.startswith(REAL_ROBOT_STACK)
