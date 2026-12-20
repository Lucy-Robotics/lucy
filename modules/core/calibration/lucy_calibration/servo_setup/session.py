from __future__ import annotations

from collections.abc import Callable
import math
import time
from typing import Any

from lucy_config_generator.buses import board_buses
from lucy_config_generator.buses import BUS_I2C_PCA9685
from lucy_config_generator.schema import derive_ros2_node_name
from lucy_config_generator.schema import validate_hardware_yaml

from .backend import ServoBackend
from .limiter import JogLimits
from .limiter import plan_jog

SERVO_TRAVEL_DEG = {"180": 180.0, "270": 270.0, "300": 300.0}
MARKS = ("min", "max", "rest")
INITIAL_REACH_DEG = 30.0
WIDEN_STEP_DEG = 10.0
STEP_DELAY_S = 0.02
CONTROLLER_TYPE = "joint_trajectory_controller/JointTrajectoryController"


class SetupError(ValueError):
    pass


class SetupSession:
    def __init__(
        self,
        backend: ServoBackend,
        robot_name: str,
        step_delay_s: float = STEP_DELAY_S,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._step_delay_s = step_delay_s
        self._sleep = sleep
        self._backend = backend
        self._robot_name = robot_name
        self._boards: dict[str, dict[str, Any]] = {}
        self._joints: dict[str, dict[str, Any]] = {}
        self._armed: str | None = None
        self._position: dict[str, float] = {}

    def add_board(self, board_id: str, serial_id: str = "") -> None:
        derive_ros2_node_name(board_id)
        if board_id in self._boards:
            raise SetupError(f"board {board_id} already added")
        self._boards[board_id] = {"serial_id": serial_id, "buses": []}

    def add_bus(self, board_id: str, bus: dict[str, Any]) -> None:
        board = self._board(board_id)
        trial = {"buses": [*board["buses"], bus]}
        errors: list[str] = []
        if board_buses(board_id, trial, errors) is None:
            raise SetupError("\n".join(errors))
        board["buses"].append(bus)

    def scan_i2c(self, board_id: str) -> list[int]:
        self._board(board_id)
        return self._backend.scan_i2c(board_id)

    def map_joint(
        self,
        joint: str,
        board_id: str,
        bus_id: str,
        channel: int,
        servo_type: str = "180",
        direction: int = 1,
    ) -> None:
        board = self._board(board_id)
        bus = next((b for b in board["buses"] if b["id"] == bus_id), None)
        if bus is None:
            raise SetupError(f"board {board_id} has no bus {bus_id}")
        if servo_type not in SERVO_TRAVEL_DEG:
            raise SetupError(f"servo_type must be one of {sorted(SERVO_TRAVEL_DEG)}")
        if direction not in (-1, 1):
            raise SetupError("direction must be -1 or 1")
        errors: list[str] = []
        resolved = board_buses(board_id, board, errors)
        size = next(b["channels"] for b in resolved if b["id"] == bus_id)
        if not 1 <= channel <= size:
            raise SetupError(f"channel must be in 1..{size} on bus {bus_id}")
        for other, entry in self._joints.items():
            if (entry["board"], entry["bus"], entry["channel"]) == (
                board_id,
                bus_id,
                channel,
            ):
                raise SetupError(f"{other} already uses that channel")
        travel = SERVO_TRAVEL_DEG[servo_type]
        self._joints[joint] = {
            "board": board_id,
            "bus": bus_id,
            "channel": channel,
            "servo_type": servo_type,
            "direction": direction,
            "min": 0.0,
            "max": travel,
            "rest": travel / 2,
            "reach": INITIAL_REACH_DEG,
            "marked": set(),
        }

    def arm(self, joint: str) -> None:
        self._joint(joint)
        self.disarm()
        self._armed = joint

    def disarm(self) -> None:
        if self._armed is None:
            return
        entry = self._joints[self._armed]
        self._backend.release(entry["board"], entry["bus"], entry["channel"])
        self._position.pop(self._armed, None)
        self._armed = None

    def jog(
        self, joint: str, target_deg: float, max_step_deg: float | None = None
    ) -> float:
        if self._armed != joint:
            raise SetupError(f"{joint} is not armed: arm it before moving it")
        entry = self._joints[joint]
        extra = {} if max_step_deg is None else {"max_step_deg": max_step_deg}
        travel = SERVO_TRAVEL_DEG[entry["servo_type"]]
        limits = JogLimits(
            max(0.0, entry["rest"] - entry["reach"]),
            min(travel, entry["rest"] + entry["reach"]),
            entry["rest"],
            **extra,
        )
        for angle in plan_jog(self._position.get(joint), target_deg, limits):
            self._backend.set_angle(
                entry["board"], entry["bus"], entry["channel"], angle
            )
            self._position[joint] = angle
            self._sleep(self._step_delay_s)
        return self._position[joint]

    def widen(self, joint: str, by_deg: float = WIDEN_STEP_DEG) -> float:
        entry = self._joint(joint)
        if by_deg <= 0:
            raise SetupError("by_deg must be positive")
        entry["reach"] = min(
            entry["reach"] + by_deg, SERVO_TRAVEL_DEG[entry["servo_type"]]
        )
        return entry["reach"]

    def mark(self, joint: str, which: str) -> float:
        if which not in MARKS:
            raise SetupError(f"mark must be one of {MARKS}")
        if joint not in self._position:
            raise SetupError(f"{joint} has not been moved: jog it before marking")
        entry = self._joints[joint]
        entry[which] = self._position[joint]
        entry["marked"].add(which)
        if not entry["min"] <= entry["rest"] <= entry["max"]:
            entry["marked"].discard(which)
            raise SetupError("min <= rest <= max must hold")
        return entry[which]

    def to_config(self) -> dict[str, Any]:
        boards = {bid: self._board_entry(bid, b) for bid, b in self._boards.items()}
        next_pin = dict.fromkeys(boards, 0)
        actuators = []
        for joint, entry in self._joints.items():
            bid = entry["board"]
            errors: list[str] = []
            buses = board_buses(bid, self._boards[bid], errors)
            bus = next(b for b in buses if b["id"] == entry["bus"])
            rest = math.radians(entry["rest"])
            actuators.append(
                {
                    "id": joint,
                    "urdf_joint": joint,
                    "board": bid,
                    "virtual_pin": next_pin[bid],
                    "bus": entry["bus"],
                    "channel": entry["channel"],
                    "physical_pin": bus["offset"] + entry["channel"],
                    "servo_type": entry["servo_type"],
                    "offset": rest,
                    "direction": entry["direction"],
                    "scale": 1,
                    "limit_min": math.radians(entry["min"]),
                    "limit_max": math.radians(entry["max"]),
                    "default": rest,
                    "enabled": False,
                }
            )
            next_pin[bid] += 1
        config = {
            "version": 1,
            "robot_name": self._robot_name,
            "firmware": {
                "source_dir": "backends/hardware",
                "build_dir": "build/firmware",
            },
            "controller_manager": {"update_rate": 100},
            "boards": boards,
            "actuators": actuators,
            "sensors": [],
        }
        validate_hardware_yaml(config)
        return config

    def _board_entry(self, board_id: str, board: dict[str, Any]) -> dict[str, Any]:
        node = derive_ros2_node_name(board_id)
        has_pca = any(b["kind"] == BUS_I2C_PCA9685 for b in board["buses"])
        return {
            "serial_id": board["serial_id"],
            "board_class": (
                "internal_servo_i2c_pwm" if has_pca else "internal_servo_only"
            ),
            "firmware_target": f"pico_{node}",
            "compile_definition": f"USE_{node.upper()}",
            "topic_actuators": f"actuators/{node}",
            "topic_sensors": f"sensors/{node}",
            "controller": {"name": f"{node}_controller", "type": CONTROLLER_TYPE},
            "buses": board["buses"],
        }

    def _board(self, board_id: str) -> dict[str, Any]:
        if board_id not in self._boards:
            raise SetupError(f"unknown board {board_id}")
        return self._boards[board_id]

    def _joint(self, joint: str) -> dict[str, Any]:
        if joint not in self._joints:
            raise SetupError(f"unknown joint {joint}")
        return self._joints[joint]
