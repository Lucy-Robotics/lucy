"""
Minimal lucyd client: newline-delimited JSON over TCP (lucyd-proto, PROTO_VERSION 1).

Used by the config pipeline to restart ``<backend>.robot@<instance>`` through lucyd
instead of the legacy ``/lucy_control/restart`` Trigger service (multi-robot plan,
phase 5). The wire format: requests are ``{"id": N, ...command}``, replies are
``{"type": "response", "id": N, "reply": {...}}`` or ``{"type": "response", "id": N,
"error": "..."}``; events (``{"type": "event", ...}``) may be interleaved and are
skipped here.
"""

from __future__ import annotations

import json
from pathlib import Path
import socket

PROTO_VERSION = 1


class LucydError(Exception):
    """lucyd replied with an error, or the transport failed."""


class LucydClient:
    def __init__(self, sock: socket.socket, proto: int = PROTO_VERSION):
        self._sock = sock
        self._file = sock.makefile("rw", encoding="utf-8")
        self._next_id = 0
        self._proto = proto

    @classmethod
    def connect(
        cls,
        address: tuple[str, int],
        timeout: float = 5.0,
        proto: int = PROTO_VERSION,
    ) -> "LucydClient":
        sock = socket.create_connection(address, timeout=timeout)
        client = cls(sock, proto)
        try:
            client.hello()
        except BaseException:
            client.close()
            raise
        return client

    @classmethod
    def from_address_file(cls, path: str | Path, timeout: float = 5.0) -> "LucydClient":
        text = Path(path).read_text().strip()
        host, _, port = text.rpartition(":")
        if not host or not port.isdigit():
            raise LucydError(f"{path} does not hold a host:port address: {text!r}")
        return cls.connect((host, int(port)), timeout=timeout)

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
        """Send one command, skip interleaved events, return its reply object."""
        self._next_id += 1
        request_id = self._next_id
        self._file.write(json.dumps({"id": request_id, **command}) + "\n")
        self._file.flush()
        while True:
            line = self._file.readline()
            if not line:
                raise LucydError("lucyd closed the connection")
            message = json.loads(line)
            if message.get("type") == "response" and message.get("id") == request_id:
                error = message.get("error")
                if error is not None:
                    raise LucydError(error)
                return message.get("reply") or {}

    def start(self, unit: str, arg: str | None = None) -> dict:
        command: dict = {"cmd": "start", "unit": unit}
        if arg is not None:
            command["arg"] = arg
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

    def find_robot_unit(self, instance: str) -> str | None:
        """Find the running ``<backend>.robot@<instance>``, whatever the backend."""
        suffix = f".robot@{instance}"
        for unit in self.list_units():
            if (
                unit.get("name", "").endswith(suffix)
                and unit.get("instance_of") == instance
            ):
                return unit["name"]
        return None

    def close(self) -> None:
        try:
            self._file.close()
        finally:
            self._sock.close()
