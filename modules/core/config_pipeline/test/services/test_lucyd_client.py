"""Tests for the lucyd line-JSON client and the lucyd-backed reload (phase 5)."""

from __future__ import annotations

import json
import socket
import threading

from lucy_config_pipeline.ros.lucyd_client import (
    LucydClient,
    LucydError,
    runs_a_simulator,
)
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
        "proto": 2,
        "workspace": "/ws",
        "phase": "running",
    },
    None,
)
DONE = ({"kind": "done"}, None)


def test_hello_then_start_with_args_round_trips():
    daemon = FakeDaemon([HELLO, DONE])
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    client.start("emulator.stack@arm", args=["so_arm101_urdf"])
    client.close()
    daemon.close()
    start = daemon.requests[1]
    assert start == {
        "id": 2,
        "cmd": "start",
        "unit": "emulator.stack@arm",
        "args": ["so_arm101_urdf"],
    }


def test_start_without_args_omits_the_field():
    daemon = FakeDaemon([HELLO, DONE])
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    client.start("emulator.stack@arm")
    client.close()
    daemon.close()
    assert daemon.requests[1] == {"id": 2, "cmd": "start", "unit": "emulator.stack@arm"}


def test_error_reply_raises_lucyd_error():
    daemon = FakeDaemon(
        [HELLO, (None, "instance `arm` already running with argument `x`")]
    )
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    with pytest.raises(LucydError, match="already running"):
        client.restart("emulator.stack@arm")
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
    assert client.restart("emulator.stack@arm") == DONE[0]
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


def _modules_reply(*modules):
    return ({"kind": "modules", "modules": list(modules)}, None)


def _backend(*units, module_id="hardware"):
    return {
        "id": module_id,
        "module_type": "backend",
        "path": "x",
        "units": list(units),
    }


def _find(reply, instance, monkeypatch):
    daemon = FakeDaemon([HELLO, reply])
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    try:
        return client.find_stack_unit(instance)
    finally:
        client.close()
        daemon.close()


def test_find_stack_unit_returns_the_backend_stack(monkeypatch):
    reply = _modules_reply(
        _backend(
            _unit("hardware.robot@arm", "active"),
            _unit("hardware.stack@arm", "active"),
            _unit("hardware.stack@other", "active"),
        ),
        {
            "id": "so_arm101_urdf",
            "module_type": "robot",
            "path": "y",
            "units": [_unit("so_arm101_urdf.robot@arm", "active")],
        },
    )
    assert _find(reply, "arm", monkeypatch) == "hardware.stack@arm"


def test_find_stack_unit_empty_instance_is_an_error(monkeypatch):
    with pytest.raises(LucydError, match="no instance"):
        _find(_modules_reply(), "", monkeypatch)


def test_find_stack_unit_skips_templates(monkeypatch):
    template = {"name": "hardware.stack@arm", "state": "active", "template": True}
    reply = _modules_reply(_backend(template, _unit("emulator.stack@arm", "active")))
    assert _find(reply, "arm", monkeypatch) == "emulator.stack@arm"


def test_find_stack_unit_without_stack_is_an_error(monkeypatch):
    reply = _modules_reply(_backend(_unit("hardware.robot@arm", "active")))
    with pytest.raises(LucydError, match="no active"):
        _find(reply, "arm", monkeypatch)


def test_find_stack_unit_returns_a_stack_that_waits_for_its_members(monkeypatch):
    starting = {**_unit("mujoco.stack@arm", "inactive"), "job": "start"}
    reply = _modules_reply(
        _backend(_unit("hardware.stack@arm", "inactive")),
        _backend(starting, module_id="mujoco"),
    )
    assert _find(reply, "arm", monkeypatch) == "mujoco.stack@arm"


def test_find_stack_unit_ignores_other_instance_and_stale_stack(monkeypatch):
    reply = _modules_reply(
        _backend(
            _unit("hardware.stack@other", "active"),
            _unit("hardware.stack@arm", "failed"),
        )
    )
    with pytest.raises(LucydError, match="no active"):
        _find(reply, "arm", monkeypatch)


def test_find_stack_unit_several_stacks_is_an_error(monkeypatch):
    reply = _modules_reply(
        _backend(_unit("hardware.stack@arm", "active")),
        _backend(_unit("emulator.stack@arm", "active"), module_id="emulator"),
    )
    with pytest.raises(LucydError, match="several"):
        _find(reply, "arm", monkeypatch)


@pytest.mark.parametrize(
    ("stack", "simulated"),
    [("mujoco.stack@arm", True), ("hardware.stack@arm", False)],
)
def test_only_the_hardware_backend_is_a_real_robot(monkeypatch, stack, simulated):
    daemon = FakeDaemon([HELLO, _modules_reply(_backend(_unit(stack, "activating")))])
    monkeypatch.setenv("LUCYD_ADDR", f"127.0.0.1:{daemon.port}")
    monkeypatch.setenv("LUCY_INSTANCE", "arm")
    assert runs_a_simulator() is simulated
    daemon.close()


def test_without_lucyd_the_robot_counts_as_real(monkeypatch, tmp_path):
    monkeypatch.delenv("LUCYD_ADDR", raising=False)
    monkeypatch.setenv("LUCY_WORKSPACE", str(tmp_path))
    assert runs_a_simulator() is False


def units_reply(*units):
    return (
        {
            "kind": "modules",
            "modules": [
                {"id": "m", "module_type": "backend", "path": "m", "units": list(units)}
            ],
        },
        None,
    )


def stack(state, job=None, name="emulator.stack@arm"):
    unit = {"name": name, "instance_of": "emulator.stack@", "state": state}
    if job:
        unit["job"] = job
    return unit


def unit_reply(requires=()):
    return (
        {"kind": "unit", "unit": {"dependencies": {"requires": list(requires)}}},
        None,
    )


def reloader(client, **kwargs):
    return make_lucyd_reload(
        client,
        unit="emulator.stack@arm",
        progress=lambda **kw: None,
        cancelled=lambda: False,
        poll_seconds=0.01,
        **{"failure_grace_seconds": 0, **kwargs},
    )


def test_lucyd_reload_waits_until_the_target_is_active_without_job():
    daemon = FakeDaemon(
        [
            HELLO,
            unit_reply(),
            units_reply(stack("active")),
            DONE,
            units_reply(stack("active", job="restart")),
            units_reply(stack("activating", job="start")),
            units_reply(stack("active")),
        ]
    )
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    progress = []
    reload = make_lucyd_reload(
        client,
        unit="emulator.stack@arm",
        progress=lambda **kw: progress.append(kw),
        cancelled=lambda: False,
        poll_seconds=0.01,
    )
    assert reload() == (True, "restart complete")
    commands = [r["cmd"] for r in daemon.requests]
    assert commands == ["hello", "get", "list", "restart", "list", "list", "list"]
    assert progress[-1]["progress"] == 1.0
    client.close()
    daemon.close()


def test_lucyd_reload_fails_when_the_restart_ends_failed():
    daemon = FakeDaemon(
        [
            HELLO,
            unit_reply(["emulator.control@arm"]),
            unit_reply(),
            units_reply(stack("active"), stack("active", name="emulator.control@arm")),
            DONE,
            units_reply(
                stack("active", job="restart"),
                stack("failed", name="emulator.control@arm"),
            ),
            units_reply(stack("active"), stack("failed", name="emulator.control@arm")),
        ]
    )
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    ok, message = reloader(client)()
    assert not ok and "emulator.control@arm failed" in message
    client.close()
    daemon.close()


def test_lucyd_reload_times_out():
    daemon = FakeDaemon(
        [HELLO, unit_reply(), units_reply(stack("active")), DONE]
        + [units_reply(stack("activating", job="start"))] * 200
    )
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    ok, message = reloader(client, timeout_seconds=0.1)()
    assert not ok and "not complete" in message
    client.close()
    daemon.close()


def test_lucyd_reload_reports_a_lucyd_error():
    daemon = FakeDaemon(
        [HELLO, unit_reply(), units_reply(stack("active")), (None, "not loaded")]
    )
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    ok, message = reloader(client)()
    assert not ok and "not loaded" in message
    client.close()
    daemon.close()


def test_lucyd_reload_cancelled():
    daemon = FakeDaemon([HELLO, DONE])
    client = LucydClient.connect(("127.0.0.1", daemon.port))
    reload = make_lucyd_reload(
        client,
        unit="emulator.stack@arm",
        progress=lambda **kw: None,
        cancelled=lambda: True,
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
    assert client.restart("emulator.stack@arm") == DONE[0]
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
                    reply = (
                        HELLO[0]
                        if request["cmd"] == "hello"
                        else {"unit": request["unit"]}
                    )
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


STACK = "emulator.stack@arm"
URDF = "emulator.urdf@arm"
CONTROL = "emulator.control@arm"
DEFS = {STACK: {"requires": [URDF], "wants": [CONTROL]}, URDF: {}, CONTROL: {}}
ACTIVE = {
    STACK: {"state": "active"},
    URDF: {"state": "active"},
    CONTROL: {"state": "active"},
}


class FakeLucyd:
    """In-memory lucyd: unit definitions plus the unit states seen by each list."""

    def __init__(self, polls, defs=DEFS, since=None, error=None, reasons=None):
        self.defs = defs
        self.polls = list(polls)  # the first is the pre-restart snapshot
        self.since = since or {}
        self.error = error
        self.reasons = reasons or {}  # unit: (reason before the restart, reason after)
        self.restarted = False

    def request(self, command):
        assert command["cmd"] == "get"
        if self.error:
            raise self.error
        name = command["unit"]
        deps = {"requires": [], "wants": [], **self.defs[name]}
        detail = {"dependencies": deps}
        if name in self.since:
            values = self.since[name]
            detail["since_unix_ms"] = values.pop(0) if len(values) > 1 else values[0]
        if name in self.reasons:
            reason = self.reasons[name][self.restarted]
            if reason is not None:
                detail["reason"] = reason
        return {"unit": detail}

    def restart(self, unit):
        self.restarted = True

    def list_units(self):
        states = self.polls.pop(0) if len(self.polls) > 1 else self.polls[0]
        return [dict(name=n, **v) for n, v in states.items()]


def run_reload(fake, **kwargs):
    return make_lucyd_reload(
        fake,
        unit=STACK,
        progress=lambda **kw: None,
        cancelled=lambda: False,
        poll_seconds=0.001,
        **{"failure_grace_seconds": 0, "timeout_seconds": 2, **kwargs},
    )()


def with_job(states, name, job="start"):
    return {**states, name: {**states[name], "job": job}}


def test_unrelated_failed_unit_does_not_fail_the_reload():
    noisy = {**ACTIVE, "rviz@arm": {"state": "failed"}}
    fake = FakeLucyd([noisy, with_job(noisy, STACK), noisy])
    assert run_reload(fake) == (True, "restart complete")


def test_want_failed_before_the_restart_is_ignored():
    before = {**ACTIVE, CONTROL: {"state": "failed"}}
    fake = FakeLucyd([before, with_job(before, STACK), before])
    assert run_reload(fake) == (True, "restart complete")


def test_want_active_before_and_failed_after_fails_the_reload():
    after = {**ACTIVE, CONTROL: {"state": "failed"}}
    fake = FakeLucyd([ACTIVE, with_job(ACTIVE, STACK), after])
    ok, message = run_reload(fake)
    assert not ok and f"{CONTROL} failed" in message


def test_busy_want_keeps_the_reload_waiting():
    fake = FakeLucyd(
        [ACTIVE, with_job(ACTIVE, CONTROL), with_job(ACTIVE, CONTROL), ACTIVE]
    )
    assert run_reload(fake) == (True, "restart complete")
    assert fake.polls == [ACTIVE]  # waited for the want's job to finish


def test_failed_hard_require_without_job_fails_the_reload():
    failed = {**ACTIVE, URDF: {"state": "failed"}}
    fake = FakeLucyd([ACTIVE, with_job(ACTIVE, STACK), failed])
    ok, message = run_reload(fake)
    assert not ok and f"{URDF} failed" in message


def test_failure_must_outlast_the_grace_period():
    # A unit sitting failed during its own restart_sec then recovering is no failure.
    failed = {**ACTIVE, URDF: {"state": "failed"}}
    fake = FakeLucyd([ACTIVE, with_job(ACTIVE, STACK), failed, failed, ACTIVE])
    assert run_reload(fake, failure_grace_seconds=0.5) == (True, "restart complete")
    fake = FakeLucyd([ACTIVE, with_job(ACTIVE, STACK), failed])
    ok, message = run_reload(fake, failure_grace_seconds=0.05)
    assert not ok and f"{URDF} failed" in message


def test_stale_pre_restart_state_does_not_settle_then_jobs_finish():
    # Snapshot, then two polls still showing the old state (nothing to conclude yet).
    fake = FakeLucyd([ACTIVE, ACTIVE, ACTIVE, with_job(ACTIVE, STACK), ACTIVE])
    assert run_reload(fake) == (True, "restart complete")
    assert fake.polls == [ACTIVE]  # every scripted poll was consumed


def test_old_state_forever_times_out_instead_of_settling():
    ok, message = run_reload(FakeLucyd([ACTIVE]), timeout_seconds=0.05)
    assert not ok and "not complete" in message


def test_changed_start_time_counts_as_the_restart_seen():
    # Fast restart: no job and no state change, only the unit start time moved.
    fake = FakeLucyd([ACTIVE], since={URDF: [1, 1, 2]})
    assert run_reload(fake) == (True, "restart complete")


def test_unknown_required_unit_is_skipped_but_other_errors_are_raised():
    class Unknown(FakeLucyd):
        def request(self, command):
            if command["unit"] == URDF:
                raise LucydError(f"`{URDF}` is not loaded")
            return super().request(command)

    fake = Unknown([ACTIVE, with_job(ACTIVE, STACK), ACTIVE])
    assert run_reload(fake) == (True, "restart complete")
    fake = FakeLucyd([ACTIVE], error=LucydError("lucyd closed the connection"))
    ok, message = run_reload(fake)
    assert not ok and "closed the connection" in message


# The hardware stack: control@ requires the calibration gate, controllers@ requires
# control@, and the target only wants them.
CALIBRATED = "hardware.calibrated@arm"
HW_CONTROL = "hardware.control@arm"
CONTROLLERS = "hardware.controllers@arm"
HW_DEFS = {
    STACK: {"requires": [URDF], "wants": [HW_CONTROL, CONTROLLERS]},
    URDF: {},
    HW_CONTROL: {"requires": [CALIBRATED]},
    CONTROLLERS: {"requires": [HW_CONTROL]},
    CALIBRATED: {},
}
NOT_CALIBRATED = "exited with code 1"
UNCALIBRATED = {
    STACK: {"state": "active"},
    URDF: {"state": "active"},
    CALIBRATED: {"state": "failed"},
    HW_CONTROL: {"state": "failed"},
    CONTROLLERS: {"state": "failed"},
}
LOST_GATE = f"dependency {CALIBRATED} failed"
LOST_CONTROL = f"dependency {HW_CONTROL} failed"


def test_uncalibrated_arm_reload_succeeds():
    reasons = {
        CALIBRATED: (NOT_CALIBRATED, NOT_CALIBRATED),
        HW_CONTROL: (LOST_GATE, LOST_GATE),
        CONTROLLERS: (LOST_CONTROL, LOST_CONTROL),
    }
    polls = [UNCALIBRATED, with_job(UNCALIBRATED, STACK), UNCALIBRATED]
    fake = FakeLucyd(polls, defs=HW_DEFS, reasons=reasons)
    assert run_reload(fake) == (True, "restart complete")


def test_calibrated_arm_reload_succeeds_when_everything_comes_up():
    reasons = {
        CALIBRATED: (NOT_CALIBRATED, None),
        HW_CONTROL: (LOST_GATE, None),
        CONTROLLERS: (LOST_CONTROL, None),
    }
    up = {name: {"state": "active"} for name in UNCALIBRATED}
    polls = [UNCALIBRATED, with_job(UNCALIBRATED, STACK), up]
    fake = FakeLucyd(polls, defs=HW_DEFS, reasons=reasons)
    assert run_reload(fake) == (True, "restart complete")


def test_calibrated_arm_reload_fails_when_the_controllers_fail_on_their_own():
    reasons = {
        CALIBRATED: (NOT_CALIBRATED, None),
        HW_CONTROL: (LOST_GATE, None),
        CONTROLLERS: (LOST_CONTROL, "exited with code 1"),
    }
    after = {name: {"state": "active"} for name in UNCALIBRATED}
    after[CONTROLLERS] = {"state": "failed"}
    polls = [UNCALIBRATED, with_job(UNCALIBRATED, STACK), after]
    fake = FakeLucyd(polls, defs=HW_DEFS, reasons=reasons)
    ok, message = run_reload(fake)
    assert not ok and f"{CONTROLLERS} failed" in message
