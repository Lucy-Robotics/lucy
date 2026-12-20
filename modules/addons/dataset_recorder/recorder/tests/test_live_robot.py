# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import json
from threading import Thread
import time

from dataset_recorder.errors import RecorderError
from dataset_recorder.live_robot import LiveRobot
import pytest
from websockets.sync.server import serve

COMMANDS = "/so_arm_controller/joint_trajectory"


class FakeApi:
    """The part of lucy_api the recorder talks to."""

    def __init__(self):
        self.received = []
        self.acknowledged = 0
        self.joints = None
        self._server = serve(self._serve, "127.0.0.1", 0)
        self.url = f"ws://127.0.0.1:{self._server.socket.getsockname()[1]}"
        Thread(target=self._server.serve_forever, daemon=True).start()

    def _serve(self, socket):
        if socket.request.path.startswith("/stream/video"):
            for image in (b"first", b"second"):
                socket.send(image)
                socket.recv()
                self.acknowledged += 1
            socket.recv()
            return
        self.joints = socket
        for text in socket:
            self.received.append(json.loads(text))

    def send(self, topic, msg):
        self.joints.send(json.dumps({"op": "publish", "topic": topic, "msg": msg}))

    def asked(self, op, topic):
        return any(m["op"] == op and m["topic"] == topic for m in self.received)

    def command(self, *targets):
        points = [{"positions": [target]} for target in targets]
        self.send(COMMANDS, {"joint_names": ["Elbow"], "points": points})

    def close(self):
        self._server.shutdown()


def eventually(condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.01)


@pytest.fixture
def api():
    api = FakeApi()
    yield api
    api.close()


@pytest.fixture
def robot(api):
    robot = LiveRobot(api.url, COMMANDS, {"front": "/ext_camera/jpg"})
    eventually(lambda: api.asked("subscribe", "/lucy/active_client"))
    return robot


def test_commands_are_followed_only_while_a_client_is_in_control(api, robot):
    api.send("/lucy/active_client", {"data": ""})
    api.send("/joint_states", {"name": ["Elbow"], "position": [0.1]})
    eventually(lambda: not robot.measured.empty())
    assert not api.asked("subscribe", COMMANDS)

    api.send("/lucy/active_client", {"data": "panel"})
    eventually(lambda: api.asked("subscribe", COMMANDS))
    api.command(0.2, 0.3)
    eventually(lambda: not robot.commanded.empty())
    assert robot.commanded.at(time.monotonic()) == {"Elbow": 0.3}

    api.send("/lucy/active_client", {"data": ""})
    eventually(lambda: api.asked("unsubscribe", COMMANDS))
    eventually(robot.commanded.empty)


def test_a_trajectory_without_points_changes_nothing(api, robot):
    api.send("/lucy/active_client", {"data": "panel"})
    eventually(lambda: api.asked("subscribe", COMMANDS))
    api.command(0.2)
    api.command()
    api.send("/joint_states", {"name": ["Elbow"], "position": [0.1]})
    eventually(lambda: not robot.measured.empty())
    assert robot.commanded.at(time.monotonic()) == {"Elbow": 0.2}


def test_a_message_the_recorder_cannot_read_is_reported(api, robot):
    api.send("/joint_states", {})
    with pytest.raises(RecorderError, match="lost"):
        eventually(lambda: robot.missing() is None)


def test_a_refusal_tells_to_install_the_addon(api, robot):
    api.joints.send(json.dumps({"op": "status", "msg": "not open for subscribing"}))
    with pytest.raises(RecorderError, match="lucy add dataset_recorder"):
        eventually(lambda: robot.missing() is None)


def test_the_recorder_never_publishes(api, robot):
    api.send("/lucy/active_client", {"data": "panel"})
    eventually(lambda: api.asked("subscribe", COMMANDS))
    assert {message["op"] for message in api.received} == {"subscribe"}


def test_each_image_is_acknowledged_so_the_next_one_comes(api, robot):
    eventually(lambda: api.acknowledged == 2)
    assert robot.images["front"].at(time.monotonic()) == b"second"


def test_a_lost_connection_is_reported(api, robot):
    api.joints.close()
    with pytest.raises(RecorderError, match="lucy_api closed"):
        eventually(lambda: robot.missing() is None)


def test_a_stack_that_is_not_started_is_reported():
    robot = LiveRobot("ws://127.0.0.1:9429", COMMANDS, {})
    with pytest.raises(RecorderError, match="start Lucy first"):
        eventually(lambda: robot.missing() is None)
