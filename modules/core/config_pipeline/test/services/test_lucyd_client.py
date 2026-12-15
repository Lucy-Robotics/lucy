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
    daemon = FakeDaemon([HELLO, (None, "instance `arm` already running with argument `x`")])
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
                    event = {"type": "event", "event": "state", "unit": "x", "state": "active"}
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


def _unit(name, state):
    template = name.partition("@")[0] + "@"
    return {"name": name, "instance_of": template, "state": state}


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
                        {"name": "emulator.robot@", "state": "inactive", "template": True},
                        _unit("emulator.robot@arm", "active"),
                        _unit("gazebo.robot@leg", "active"),
                        _unit("emulator.robot@old", "failed"),
                    ],
                }
            ],
        },
        None,
    )
    daemon = FakeDaemon([HELLO, list_reply, list_reply, list_reply])
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    assert client.find_robot_unit("arm") == "emulator.robot@arm"
    assert client.find_robot_unit("leg") == "gazebo.robot@leg"
    assert client.find_robot_unit("old") is None  # failed: a stale entry
    client.close()
    daemon.close()


def units_reply(*units):
    return (
        {
            "kind": "modules",
            "modules": [{"id": "m", "module_type": "backend", "path": "m", "units": list(units)}],
        },
        None,
    )


def robot(state, job=None, name="emulator.robot@arm"):
    unit = {"name": name, "instance_of": "emulator.robot@", "state": state}
    if job:
        unit["job"] = job
    return unit


def reloader(client, **kwargs):
    return make_lucyd_reload(
        client,
        unit="emulator.robot@arm",
        progress=lambda **kw: None,
        cancelled=lambda: False,
        poll_seconds=0.01,
        **kwargs,
    )


def test_lucyd_reload_waits_until_the_target_is_active_without_job():
    daemon = FakeDaemon(
        [
            HELLO,
            DONE,
            units_reply(robot("active", job="restart")),
            units_reply(robot("activating", job="start")),
            units_reply(robot("active")),
        ]
    )
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    progress = []
    reload = make_lucyd_reload(
        client,
        unit="emulator.robot@arm",
        progress=lambda **kw: progress.append(kw),
        cancelled=lambda: False,
        poll_seconds=0.01,
    )
    assert reload() == (True, "restart complete")
    assert [r["cmd"] for r in daemon.requests] == ["hello", "restart", "list", "list", "list"]
    assert progress[-1]["progress"] == 1.0
    client.close()
    daemon.close()


def test_lucyd_reload_fails_when_the_restart_ends_failed():
    daemon = FakeDaemon(
        [HELLO, DONE, units_reply(robot("active"), robot("failed", name="emulator.control@arm"))]
    )
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    ok, message = reloader(client)()
    assert not ok and "emulator.control@arm failed" in message
    client.close()
    daemon.close()


def test_lucyd_reload_times_out():
    daemon = FakeDaemon([HELLO, DONE] + [units_reply(robot("activating", job="start"))] * 200)
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    ok, message = reloader(client, timeout_seconds=0.1)()
    assert not ok and "not complete" in message
    client.close()
    daemon.close()


def test_lucyd_reload_reports_a_lucyd_error():
    daemon = FakeDaemon([HELLO, (None, "not loaded")])
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    ok, message = reloader(client)()
    assert not ok and "not loaded" in message
    client.close()
    daemon.close()


def test_lucyd_reload_cancelled():
    daemon = FakeDaemon([HELLO, DONE])
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    reload = make_lucyd_reload(
        client, unit="emulator.robot@arm", progress=lambda **kw: None, cancelled=lambda: True
    )
    ok, message = reload()
    assert not ok and message == "reload cancelled"
    assert len(daemon.requests) == 1  # only hello: never sent the restart
    client.close()
    daemon.close()


def test_address_is_read_from_lucyd_addr(tmp_path, monkeypatch):
    daemon = FakeDaemon([HELLO])
    monkeypatch.delenv("LUCYD_ADDR", raising=False)
    run = tmp_path / ".lucy" / "run"
    run.mkdir(parents=True)
    (run / "lucyd.addr").write_text(f"127.0.0.1:{daemon.port}\n")
    LucydClient.from_environment(tmp_path).close()
    daemon.close()


def test_lucyd_addr_environment_wins(tmp_path, monkeypatch):
    daemon = FakeDaemon([HELLO])
    monkeypatch.setenv("LUCYD_ADDR", f"127.0.0.1:{daemon.port}")
    LucydClient.from_environment(tmp_path).close()  # no address file in tmp_path
    daemon.close()


def test_missing_address_file_is_a_lucyd_error(tmp_path, monkeypatch):
    monkeypatch.delenv("LUCYD_ADDR", raising=False)
    with pytest.raises(LucydError, match="cannot read"):
        LucydClient.from_environment(tmp_path)


class ReconnectingDaemon:
    """Serves hello+restart, drops the first connection after hello, then serves again."""

    def __init__(self):
        self._server = socket.socket()
        self._server.bind(("127.0.0.1", 0))
        self._server.listen(2)
        self.port = self._server.getsockname()[1]
        self.restarts = 0
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        for attempt in range(2):
            conn, _ = self._server.accept()
            with conn, conn.makefile("rw", encoding="utf-8") as stream:
                for line in stream:
                    request = json.loads(line)
                    if request["cmd"] == "hello":
                        reply = HELLO[0]
                    elif attempt == 0:
                        break  # cut the socket before answering
                    else:
                        self.restarts += 1
                        reply = DONE[0]
                    message = {"type": "response", "id": request["id"], "reply": reply}
                    stream.write(json.dumps(message) + "\n")
                    stream.flush()


def test_a_cut_socket_is_retried_once_after_reconnecting():
    daemon = ReconnectingDaemon()
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    assert client.restart("emulator.robot@arm") == DONE[0]
    assert daemon.restarts == 1
    client.close()


def test_a_dead_daemon_gives_lucyd_error_not_oserror():
    daemon = FakeDaemon([HELLO])
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    daemon._server.close()
    client._sock.shutdown(socket.SHUT_RDWR)
    with pytest.raises(LucydError):
        client.list_units()
    daemon.close()


def test_concurrent_requests_do_not_interleave():
    class EchoDaemon(FakeDaemon):
        def __init__(self):
            super().__init__([])

        def _serve(self):
            conn, _ = self._server.accept()
            with conn, conn.makefile("rw", encoding="utf-8") as stream:
                for line in stream:
                    request = json.loads(line)
                    reply = HELLO[0] if request["cmd"] == "hello" else {"unit": request["unit"]}
                    message = {"type": "response", "id": request["id"], "reply": reply}
                    stream.write(json.dumps(message) + "\n")
                    stream.flush()

    daemon = EchoDaemon()
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    results = {}

    def call(index):
        for _ in range(50):
            assert client.restart(f"u{index}") == {"unit": f"u{index}"}
        results[index] = True

    threads = [threading.Thread(target=call, args=(i,)) for i in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert len(results) == 4
    client.close()
    daemon.close()
