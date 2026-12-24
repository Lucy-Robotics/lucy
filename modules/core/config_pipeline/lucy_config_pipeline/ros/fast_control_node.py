"""Fast switch: the control rate of the running robot, applied by a stack restart."""

from __future__ import annotations

from pathlib import Path

from lucy_config_generator.control_rate import is_fast
from lucy_config_generator.control_rate import set_fast
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
from rclpy.node import Node
from rclpy.qos import QoSDurabilityPolicy
from rclpy.qos import QoSProfile
from std_msgs.msg import Bool
from std_msgs.msg import String
from std_srvs.srv import SetBool

from .action_server import PipelineActionServer
from .client_registry_node import ACTIVE_CLIENT_TOPIC

STATE_TOPIC = "/lucy/fast"
SET_SERVICE = "/lucy/fast/set"
_LATCHED = QoSProfile(depth=1, durability=QoSDurabilityPolicy.TRANSIENT_LOCAL)


class FastControlNode(Node):
    def __init__(self, *, run_dir: Path, pipeline: PipelineActionServer):
        super().__init__("lucy_fast_control")
        self._run_dir = run_dir
        self._pipeline = pipeline
        self._in_control: str | None = None
        self._state = self.create_publisher(Bool, STATE_TOPIC, _LATCHED)
        self.create_subscription(
            String, ACTIVE_CLIENT_TOPIC, self._on_active_client, _LATCHED
        )
        # The restart blocks for seconds: the control lock must still be heard meanwhile.
        self.create_service(
            SetBool,
            SET_SERVICE,
            self._on_set,
            callback_group=MutuallyExclusiveCallbackGroup(),
        )
        self._publish()

    def _publish(self) -> None:
        self._state.publish(Bool(data=is_fast(self._run_dir)))

    def _on_active_client(self, msg: String) -> None:
        self._in_control = msg.data

    def _on_set(
        self, request: SetBool.Request, response: SetBool.Response
    ) -> SetBool.Response:
        response.success, response.message = self._switch(request.data)
        self._publish()
        return response

    def _switch(self, fast: bool) -> tuple[bool, str]:
        if self._in_control != "":
            return False, "turn Control Robot off first"
        if fast == is_fast(self._run_dir):
            return True, ""
        if not self._pipeline.try_begin():
            return False, "a configuration is being applied"
        try:
            set_fast(self._run_dir, fast)
            done, message = self._pipeline.restart_stack()
            if not done:
                set_fast(self._run_dir, not fast)
            return done, message
        finally:
            self._pipeline.finish()
