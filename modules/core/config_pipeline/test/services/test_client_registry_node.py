import math
import time

from lucy_config_pipeline.core.control_arbitration import ARM_NOT_ANSWERING
from lucy_config_pipeline.core.control_arbitration import NO_SERVO_POWER
from lucy_config_pipeline.core.control_arbitration import SIMULATION_NOT_ANSWERING
from lucy_config_pipeline.ros.client_registry_node import ClientRegistryNode
from lucy_config_pipeline.ros.client_registry_node import DYNAMIC_JOINT_STATES_TOPIC
from lucy_config_pipeline.ros.client_registry_node import SOCKET_DROP_GRACE_S
from lucy_config_pipeline.ros.power_monitor import VOLTAGE_HOLD_S
import pytest
import rclpy
from rclpy.qos import QoSDurabilityPolicy
from rclpy.qos import QoSProfile
from std_msgs.msg import Int32
from std_msgs.msg import String


class TestClientRegistryNode:
    def test_heartbeat_registers_and_counts(self, node):
        from lucy_msgs.srv import GetInt

        node._on_heartbeat(String(data="cli_1"))
        node._on_heartbeat(String(data="cp_2"))
        node._on_heartbeat(String(data="cli_1"))  # duplicate refresh, not a new client

        res = node._on_get_client_count(GetInt.Request(), GetInt.Response())
        assert res.value == 2

    def test_empty_heartbeat_ignored(self, node):
        from lucy_msgs.srv import GetInt

        node._on_heartbeat(String(data=""))

        res = node._on_get_client_count(GetInt.Request(), GetInt.Response())
        assert res.value == 0

    def test_take_then_preempt_then_release_control(self, node):
        from lucy_msgs.srv import ClientControl

        def control(client_id, acquire):
            return node._on_control(
                ClientControl.Request(client_id=client_id, acquire=acquire),
                ClientControl.Response(),
            )

        res = control("cli_1", True)
        assert res.success is True
        assert res.active_client == "cli_1"

        # Control is preemptive: the latest acquirer wins.
        assert control("cp_2", True).active_client == "cp_2"

        # A non-owner releasing is a no-op.
        assert control("cli_1", False).active_client == "cp_2"

        # The owner releasing frees control.
        assert control("cp_2", False).active_client == ""

    def test_empty_client_id_rejected(self, node):
        from lucy_msgs.srv import ClientControl

        res = node._on_control(
            ClientControl.Request(client_id="", acquire=True), ClientControl.Response()
        )
        assert res.success is False
        assert res.active_client == ""

    def test_control_request_also_registers_client(self, node):
        from lucy_msgs.srv import ClientControl
        from lucy_msgs.srv import GetInt

        node._on_control(
            ClientControl.Request(client_id="cli_1", acquire=True),
            ClientControl.Response(),
        )

        res = node._on_get_client_count(GetInt.Request(), GetInt.Response())
        assert res.value == 1

    def test_goodbye_drops_the_client_and_its_control(self, node):
        from lucy_msgs.srv import ClientControl
        from lucy_msgs.srv import GetInt

        node._on_heartbeat(String(data="cli_1"))
        node._on_control(
            ClientControl.Request(client_id="cp_2", acquire=True),
            ClientControl.Response(),
        )
        node._on_goodbye(String(data="cp_2"))

        res = node._on_get_client_count(GetInt.Request(), GetInt.Response())
        assert res.value == 1
        assert node._active_client == ""

    def test_goodbye_from_a_non_controller_keeps_control(self, node):
        from lucy_msgs.srv import ClientControl

        node._on_heartbeat(String(data="cp_2"))
        node._on_control(
            ClientControl.Request(client_id="cli_1", acquire=True),
            ClientControl.Response(),
        )
        node._on_goodbye(String(data="cp_2"))
        node._on_goodbye(String(data="unknown"))

        assert node._active_client == "cli_1"

    def test_tick_prunes_stale_clients(self, node):
        from lucy_msgs.srv import GetInt

        node._on_heartbeat(String(data="cli_1"))
        # Backdate the heartbeat well past the TTL.
        node._last_seen["cli_1"] = time.monotonic() - 999
        node._on_tick()

        res = node._on_get_client_count(GetInt.Request(), GetInt.Response())
        assert res.value == 0

    def test_tick_releases_control_when_controller_expires(self, node):
        from lucy_msgs.srv import ClientControl

        node._on_control(
            ClientControl.Request(client_id="cli_1", acquire=True),
            ClientControl.Response(),
        )
        assert node._active_client == "cli_1"

        node._last_seen["cli_1"] = time.monotonic() - 999
        node._on_tick()

        assert node._active_client == ""

    def _spin_past_grace(self, node, beating):
        deadline = time.monotonic() + SOCKET_DROP_GRACE_S + 1.0
        while time.monotonic() < deadline:
            for client_id in beating:
                node._on_heartbeat(String(data=client_id))
            rclpy.spin_once(node, timeout_sec=0.1)

    def test_socket_drop_removes_only_the_client_that_stopped_beating(self, node):
        node._on_heartbeat(String(data="cp_closed"))
        node._on_heartbeat(String(data="cp_open"))
        node._on_socket_count(Int32(data=2))
        node._on_socket_count(Int32(data=1))
        self._spin_past_grace(node, ["cp_open"])
        assert "cp_closed" not in node._last_seen
        assert "cp_open" in node._last_seen

    def test_first_socket_count_is_not_a_drop(self, node):
        node._on_heartbeat(String(data="cp_quiet"))
        node._on_socket_count(Int32(data=0))
        self._spin_past_grace(node, [])
        assert "cp_quiet" in node._last_seen


def _supply(node, *volts):
    from control_msgs.msg import DynamicJointState
    from control_msgs.msg import InterfaceValue

    node._on_dynamic_joint_states(
        DynamicJointState(
            joint_names=[f"j{i}" for i in range(len(volts))],
            interface_values=[
                InterfaceValue(interface_names=["position", "voltage"], values=[0.0, v])
                for v in volts
            ],
        )
    )


def _control(node, client_id, acquire):
    from lucy_msgs.srv import ClientControl

    return node._on_control(
        ClientControl.Request(client_id=client_id, acquire=acquire),
        ClientControl.Response(),
    )


MODELS_ON_J0_J1 = (
    "actuators:\n"
    "  - {id: a, urdf_joint: j0, model: sts3215/12v_345}\n"
    "  - {id: b, urdf_joint: j1, model: sts3215/12v_345}\n"
    "  - {id: c, urdf_joint: j2}\n"
)


@pytest.fixture
def powered_node(rclpy_init_shutdown, feetech_installed):
    n = ClientRegistryNode(read_active_config=lambda: MODELS_ON_J0_J1)
    yield n
    n.destroy_node()


class TestServoPower:
    def test_power_loss_releases_control(self, powered_node):
        node = powered_node
        _supply(node, 12.2, 12.2)
        assert _control(node, "cp_1", True).active_client == "cp_1"

        time.sleep(VOLTAGE_HOLD_S)
        _supply(node, 12.2, 0.0)

        assert node._active_client == ""

    def test_one_missed_voltage_read_keeps_control(self, powered_node):
        node = powered_node
        _supply(node, 12.5, 12.6)
        _control(node, "cp_1", True)

        _supply(node, 0.0, 0.0)

        assert node._active_client == "cp_1"
        assert node._blocked_reason == ""

    def test_supply_too_low_releases_control_at_once(self, powered_node):
        node = powered_node
        _supply(node, 12.5, 12.6)
        _control(node, "cp_1", True)

        _supply(node, 5.0, 5.0)

        assert node._active_client == ""

    def test_acquire_refused_until_power_returns(self, powered_node):
        node = powered_node
        _supply(node, 0.0, 0.0)
        res = _control(node, "cp_1", True)
        assert res.success is False
        assert res.message == NO_SERVO_POWER
        assert res.active_client == ""

        _supply(node, 12.1, 12.2)

        assert _control(node, "cp_1", True).active_client == "cp_1"

    def test_threshold_comes_from_each_joints_motor(self, powered_node):
        node = powered_node
        _supply(node, 6.1, 6.0, 0.0)

        assert _control(node, "cp_1", True).active_client == "cp_1"

        _supply(node, 5.9, 12.0, 12.0)

        assert node._active_client == ""

    def test_without_actuator_specs_any_voltage_counts_as_powered(self, node):
        _supply(node, 4.0, 12.0)

        assert _control(node, "cp_1", True).active_client == "cp_1"

    def test_every_servo_at_zero_volts_releases_control_without_actuator_specs(
        self, node
    ):
        _supply(node, 12.2, 12.2)
        _control(node, "cp_1", True)

        time.sleep(VOLTAGE_HOLD_S)
        _supply(node, 0.0, 0.0)

        assert node._active_client == ""
        assert node._blocked_reason == NO_SERVO_POWER

    def test_one_silent_servo_alone_keeps_control_without_actuator_specs(self, node):
        _supply(node, 12.2, 12.2)
        _control(node, "cp_1", True)

        time.sleep(VOLTAGE_HOLD_S)
        _supply(node, 12.2, 0.0)

        assert node._active_client == "cp_1"

    def test_boards_that_do_not_measure_the_supply_can_be_controlled(
        self, powered_node
    ):
        _supply(powered_node, math.nan, math.nan)

        assert _control(powered_node, "cp_1", True).active_client == "cp_1"

    def test_unmeasured_joints_do_not_hide_a_supply_unplugged(self, node):
        _supply(node, math.nan, 12.2)
        _control(node, "cp_1", True)

        time.sleep(VOLTAGE_HOLD_S)
        _supply(node, math.nan, 0.0)

        assert node._blocked_reason == NO_SERVO_POWER

    def test_unreadable_config_still_sees_a_supply_unplugged(self, rclpy_init_shutdown):
        def missing():
            raise FileNotFoundError("active.yaml")

        node = ClientRegistryNode(read_active_config=missing)
        try:
            _supply(node, 0.0, 0.0)
            assert _control(node, "cp_1", True).success is False
        finally:
            node.destroy_node()

    def test_states_without_voltage_leave_control_alone(self, powered_node):
        node = powered_node
        from control_msgs.msg import DynamicJointState
        from control_msgs.msg import InterfaceValue

        _control(node, "cp_1", True)
        node._on_dynamic_joint_states(
            DynamicJointState(
                joint_names=["j0"],
                interface_values=[
                    InterfaceValue(interface_names=["position"], values=[0.0])
                ],
            )
        )

        assert node._active_client == "cp_1"


def _report(node, volts, link_lost):
    from control_msgs.msg import DynamicJointState
    from control_msgs.msg import InterfaceValue

    node._on_dynamic_joint_states(
        DynamicJointState(
            joint_names=[f"j{i}" for i in range(len(link_lost))],
            interface_values=[
                InterfaceValue(
                    interface_names=["voltage", "link_lost"], values=[v, lost]
                )
                for v, lost in zip(volts, link_lost)
            ],
        )
    )


class TestArmAnswering:
    def test_arm_not_answering_releases_control(self, node):
        _report(node, [12.0, 12.0], [0.0, 0.0])
        assert _control(node, "cp_1", True).active_client == "cp_1"

        _report(node, [12.0, 12.0], [0.0, 1.0])

        assert node._active_client == ""
        assert node._blocked_reason == ARM_NOT_ANSWERING

    def test_acquire_refused_until_the_arm_answers(self, node):
        _report(node, [12.0], [1.0])
        res = _control(node, "cp_1", True)
        assert res.success is False
        assert res.message == ARM_NOT_ANSWERING

        _report(node, [12.0], [0.0])

        assert _control(node, "cp_1", True).active_client == "cp_1"

    def test_states_without_link_lost_count_as_answering(self, node):
        _report(node, [12.0], [1.0])
        _supply(node, 12.0)

        assert node._blocked_reason == ""

    def test_not_answering_wins_over_no_power(self, powered_node):
        _report(powered_node, [0.0, 0.0], [1.0, 1.0])

        assert _control(powered_node, "cp_1", True).message == ARM_NOT_ANSWERING

    def test_power_loss_is_reported_as_the_reason(self, powered_node):
        _report(powered_node, [12.0, 0.0], [0.0, 0.0])

        assert powered_node._blocked_reason == NO_SERVO_POWER

    def test_blocked_reason_is_published_and_cleared(self, node):
        published = []
        node._blocked_pub.publish = lambda msg: published.append(msg.data)

        _report(node, [12.0], [1.0])
        _report(node, [12.0], [1.0])
        _report(node, [12.0], [0.0])

        assert published == [ARM_NOT_ANSWERING, ""]


def _describe(node, urdf):
    latched = QoSProfile(depth=1, durability=QoSDurabilityPolicy.TRANSIENT_LOCAL)
    publisher = node.create_publisher(String, "/robot_description", latched)
    publisher.publish(String(data=urdf))
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.05)


SIMULATED_URDF = '<robot name="arm"><lucy_capabilities simulated="true"/></robot>'
REAL_ROBOT_URDF = (
    '<robot name="arm"><lucy_capabilities effort_feedback="true"/></robot>'
)


def test_a_simulated_arm_that_does_not_answer_is_not_asked_for_its_cable(node):
    _describe(node, SIMULATED_URDF)
    _report(node, [0.0], [1.0])
    assert _control(node, "cp_1", True).message == SIMULATION_NOT_ANSWERING

    _report(node, [12.0], [0.0])
    assert _control(node, "cp_1", True).active_client == "cp_1"


@pytest.mark.parametrize(
    ("body", "simulated"),
    [
        ('<lucy_capabilities simulated=" True "/>', True),
        ('<lucy_capabilities simulated="1"/>', True),
        ('<lucy_capabilities simulated="false"/>', False),
        ("", False),
    ],
)
def test_the_simulated_flag_is_read_like_in_the_panel(node, body, simulated):
    node._on_robot_description(String(data=f'<robot name="arm">{body}</robot>'))
    assert node._simulated is simulated


def test_a_description_that_comes_late_corrects_the_reason(node):
    _report(node, [0.0], [1.0])
    assert _control(node, "cp_1", True).message == ARM_NOT_ANSWERING

    _describe(node, SIMULATED_URDF)
    _report(node, [0.0], [1.0])
    assert _control(node, "cp_1", True).message == SIMULATION_NOT_ANSWERING


def test_the_real_robot_after_a_simulation_is_asked_for_its_cable(node):
    _describe(node, SIMULATED_URDF)
    _describe(node, REAL_ROBOT_URDF)
    _report(node, [0.0], [1.0])
    assert _control(node, "cp_1", True).message == ARM_NOT_ANSWERING


def _simulated(node):
    from control_msgs.msg import DynamicJointState
    from control_msgs.msg import InterfaceValue

    node._on_dynamic_joint_states(
        DynamicJointState(
            joint_names=["j0"],
            interface_values=[
                InterfaceValue(
                    interface_names=["position", "velocity"], values=[0.1, 0.0]
                )
            ],
        )
    )


@pytest.mark.parametrize(
    ("volts", "link_lost", "hardware_reason"),
    [
        pytest.param(12.0, 1.0, ARM_NOT_ANSWERING, id="link lost"),
        pytest.param(0.0, 0.0, NO_SERVO_POWER, id="power off"),
        pytest.param(0.0, 1.0, ARM_NOT_ANSWERING, id="link lost and power off"),
    ],
)
def test_switching_to_a_simulated_backend_unblocks_control(
    powered_node, volts, link_lost, hardware_reason
):
    published = []
    powered_node._blocked_pub.publish = lambda msg: published.append(msg.data)

    _report(powered_node, [volts], [link_lost])
    _simulated(powered_node)

    assert published == [hardware_reason, ""]
    assert _control(powered_node, "cp_1", True).active_client == "cp_1"


def _listens_to_dynamic_joint_states(node):
    return any(s.topic_name == DYNAMIC_JOINT_STATES_TOPIC for s in node.subscriptions)


def test_reads_the_dynamic_joint_states_stream_whatever_the_backend(node):
    assert _listens_to_dynamic_joint_states(node)


def test_simulated_joint_states_without_link_or_voltage_never_block(node):
    published = []
    node._blocked_pub.publish = lambda msg: published.append(msg.data)
    node._active_client = "panel"

    _simulated(node)

    assert published == []
    assert node._active_client == "panel"
