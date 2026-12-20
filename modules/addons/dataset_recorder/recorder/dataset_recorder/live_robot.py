# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""What the robot measures, is told and sees, received from the Universal API."""

from __future__ import annotations

from collections.abc import Callable
from collections.abc import Mapping
import json
from threading import Thread
from urllib.request import urlopen

from dataset_recorder.errors import RecorderError
from dataset_recorder.samples import Samples
from websockets.exceptions import InvalidStatus
from websockets.sync.client import ClientConnection
from websockets.sync.client import connect

MEASURED_TOPIC = "/joint_states"
CONTROL_TOPIC = "/lucy/active_client"


def check_addon_enabled(api: str) -> None:
    """Say at once what lucy_api would only refuse when a client takes control."""
    url = f"{api.replace('ws://', 'http://', 1)}/routes"
    try:
        with urlopen(url, timeout=5) as answer:
            topics = json.load(answer)["topic"]
    except OSError:
        raise RecorderError(f"start Lucy first, no answer at {url}") from None
    if not any(topic["module"] == "dataset_recorder" for topic in topics):
        raise RecorderError(
            "Lucy runs without this addon: lucy add dataset_recorder, then restart Lucy"
        )


class LiveRobot:
    """
    Listens, and never sends anything the robot acts on.

    Commands are only followed while a client is in control. Before it gives control,
    lucy_api takes any subscriber of the command topic for the controller itself, so
    listening at that moment could hide that the controller is not reached yet.
    """

    def __init__(
        self, api: str, command_topic: str, cameras: Mapping[str, str]
    ) -> None:
        self.measured = Samples("the robot's joint positions")
        self.commanded = Samples("commands (is Control Robot on?)")
        self.images = {name: Samples(f"camera {name}") for name in cameras}
        self._command_topic = command_topic
        self._failure: RecorderError | None = None
        self._listen(f"{api}/ros", self._receive_joints)
        for name, topic in cameras.items():
            url = f"{api}/stream/video?topic={topic}"
            self._listen(url, self._receive_images, self.images[name])

    def missing(self) -> list[str]:
        """The sources that have not sent anything yet."""
        self.check()
        sources = (self.measured, self.commanded, *self.images.values())
        return [samples.source for samples in sources if samples.empty()]

    def check(self) -> None:
        if self._failure is not None:
            raise self._failure

    def _listen(self, url: str, receive: Callable[..., None], *args) -> None:
        Thread(target=self._run, args=(url, receive, *args), daemon=True).start()

    def _run(self, url: str, receive: Callable[..., None], *args) -> None:
        try:
            with connect(url, max_size=None) as socket:
                receive(socket, *args)
            self._failure = RecorderError(f"lucy_api closed {url}")
        except RecorderError as error:
            self._failure = error
        except InvalidStatus as error:
            reason = error.response.body.decode(errors="replace")
            self._failure = RecorderError(f"lucy_api refused {url}: {reason}")
        except OSError:
            self._failure = RecorderError(f"start Lucy first, no answer at {url}")
        # Anything else would end this thread unseen and leave the user waiting.
        except Exception as error:
            self._failure = RecorderError(f"lost {url}: {error}")

    def _receive_joints(self, socket: ClientConnection) -> None:
        _subscribe(socket, MEASURED_TOPIC, "sensor_msgs/msg/JointState")
        _subscribe(socket, CONTROL_TOPIC, "std_msgs/msg/String")
        in_control = False
        for text in socket:
            message = json.loads(text)
            if message["op"] == "status":
                raise RecorderError(f"lucy_api: {message['msg']}")
            topic, msg = message["topic"], message["msg"]
            if topic == MEASURED_TOPIC:
                self.measured.add(dict(zip(msg["name"], msg["position"])))
            elif topic == self._command_topic:
                # A trajectory's target is its last point; one without points has none.
                for point in msg["points"][-1:]:
                    target = dict(zip(msg["joint_names"], point["positions"]))
                    self.commanded.add(target)
            elif in_control != bool(msg["data"]):
                in_control = bool(msg["data"])
                self._follow_commands(socket, in_control)

    def _follow_commands(self, socket: ClientConnection, in_control: bool) -> None:
        if in_control:
            msg_type = "trajectory_msgs/msg/JointTrajectory"
            _subscribe(socket, self._command_topic, msg_type)
            return
        socket.send(json.dumps({"op": "unsubscribe", "topic": self._command_topic}))
        self.commanded.clear()

    def _receive_images(self, socket: ClientConnection, images: Samples) -> None:
        for jpeg in socket:
            images.add(jpeg)
            # lucy_api sends the next image once one is acknowledged.
            socket.send("ok")


def _subscribe(socket: ClientConnection, topic: str, msg_type: str) -> None:
    socket.send(json.dumps({"op": "subscribe", "topic": topic, "type": msg_type}))
