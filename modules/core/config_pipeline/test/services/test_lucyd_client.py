"""Tests for the lucyd line-JSON client and the lucyd-backed reload (phase 5)."""

from __future__ import annotations

import json
import socket
import threading

from lucy_config_pipeline.ros.lucyd_client import LucydClient, LucydError
from lucy_config_pipeline.ros.reload_client import make_lucyd_reload

import pytest


class FakeDaemon:
    """A scripted lucyd: answers hello/list/restart, records requests."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []
        self._server = socket.socket()
        self._server.bind(("127.0.0.1", 0))
        self._server.listen(1)
        self.port = self._server.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        conn, _ = self._server.accept()
        with conn, conn.makefile("rw", encoding="utf-8") as stream:
            for line in stream:
                request = json.loads(line)
                self.requests.append(request)
                reply, error = self.replies.pop(0)
                message = {"type": "response", "id": request["id"]}
                if error is not None:
                    message["error"] = error
                else:
                    message["reply"] = reply
                stream.write(json.dumps(message) + "\n")
                stream.flush()

    def close(self):
        self._server.close()
        self._thread.join(timeout=5)


HELLO = (
    {
        "kind": "hello",
        "daemon_version": "0.1.0",
        "proto": 1,
        "workspace": "/ws",
        "phase": "running",
    },
    None,
)
DONE = ({"kind": "done"}, None)


def test_hello_then_start_with_arg_round_trips():
    daemon = FakeDaemon([HELLO, DONE])
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    client.start("emulator.robot@arm", arg="so_arm101_urdf")
    client.close()
    daemon.close()
    start = daemon.requests[1]
    assert start == {
        "id": 2,
        "cmd": "start",
        "unit": "emulator.robot@arm",
        "arg": "so_arm101_urdf",
    }


def test_start_without_arg_omits_the_field():
    daemon = FakeDaemon([HELLO, DONE])
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    client.start("emulator.robot@arm")
    client.close()
    daemon.close()
    assert daemon.requests[1] == {"id": 2, "cmd": "start", "unit": "emulator.robot@arm"}


def test_error_reply_raises_lucyd_error():
    daemon = FakeDaemon(
        [HELLO, (None, "instance `arm` already running with argument `x`")]
    )
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    with pytest.raises(LucydError, match="already running"):
        client.restart("emulator.robot@arm")
    client.close()
    daemon.close()


def test_interleaved_events_are_skipped():
    # A daemon that emits an event line before the response.
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]

    def serve():
        conn, _ = server.accept()
        with conn, conn.makefile("rw", encoding="utf-8") as stream:
            for line in stream:
                request = json.loads(line)
                if request.get("cmd") == "hello":
                    reply = {"type": "response", "id": request["id"], "reply": HELLO[0]}
                else:
                    event = {
                        "type": "event",
                        "event": "state",
                        "unit": "x",
                        "state": "active",
                    }
                    stream.write(json.dumps(event) + "\n")
                    reply = {"type": "response", "id": request["id"], "reply": DONE[0]}
                stream.write(json.dumps(reply) + "\n")
                stream.flush()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    client = LucydClient.connect(("127.0.0.1", port))
    assert client.restart("emulator.robot@arm") == DONE[0]
    client.close()
    server.close()


def test_protocol_mismatch_is_refused():
    bad_hello = (
        {
            "kind": "hello",
            "proto": 99,
            "daemon_version": "x",
            "workspace": "/",
            "phase": "running",
        },
        None,
    )
    daemon = FakeDaemon([bad_hello])
    with pytest.raises(LucydError, match="protocol mismatch"):
        LucydClient.connect(("127.0.0.1", daemon.port))
    daemon.close()


def test_find_robot_unit_matches_the_running_instance():
    list_reply = (
        {
            "kind": "modules",
            "modules": [
                {
                    "id": "emulator",
                    "module_type": "backend",
                    "path": "modules/backends/emulator",
                    "units": [
                        {
                            "name": "emulator.robot@arm",
                            "instance_of": "arm",
                            "state": "active",
                        },
                        {
                            "name": "emulator.robot@leg",
                            "instance_of": "leg",
                            "state": "active",
                        },
                    ],
                }
            ],
        },
        None,
    )
    daemon = FakeDaemon([HELLO, list_reply, list_reply, list_reply])
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    assert client.find_robot_unit("arm") == "emulator.robot@arm"
    assert client.find_robot_unit("leg") == "emulator.robot@leg"
    assert client.find_robot_unit("nowhere") is None
    client.close()
    daemon.close()


def test_lucyd_reload_success_and_failure():
    daemon = FakeDaemon([HELLO, DONE])
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    progress = []
    reload = make_lucyd_reload(
        client,
        unit="emulator.robot@arm",
        progress=lambda **kw: progress.append(kw),
        cancelled=lambda: False,
    )
    assert reload() == (True, "restart complete")
    assert daemon.requests[1]["cmd"] == "restart"
    assert daemon.requests[1]["unit"] == "emulator.robot@arm"
    client.close()
    daemon.close()

    daemon = FakeDaemon([HELLO, (None, "not loaded")])
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    reload = make_lucyd_reload(
        client,
        unit="emulator.robot@arm",
        progress=lambda **kw: None,
        cancelled=lambda: False,
    )
    ok, message = reload()
    assert not ok and "not loaded" in message
    client.close()
    daemon.close()


def test_lucyd_reload_cancelled():
    daemon = FakeDaemon([HELLO, DONE])
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    reload = make_lucyd_reload(
        client,
        unit="emulator.robot@arm",
        progress=lambda **kw: None,
        cancelled=lambda: True,
    )
    ok, message = reload()
    assert not ok and message == "reload cancelled"
    assert len(daemon.requests) == 1  # only hello: never sent the restart
    client.close()
    daemon.close()
