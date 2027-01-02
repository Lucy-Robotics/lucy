"""The emulated arm, never calibrated, in a hand that follows the lines it reads: a joint and where to, or release."""
import logging
import os
import signal
import sys
import threading
from pathlib import Path

import numpy as np
from lucy_config_generator.data_dir import CONFIG_DIR_ENV
from lucy_config_generator.run_folder import ROBOT_URDF
from lucy_config_generator.stack_command import stack_request
from lucy_emulated_hardware import simulated_arm
from lucy_emulated_hardware.feetech_servos import LOCKED_REGISTERS, FeetechServos
from lucy_mujoco import stack
from lucy_mujoco.simulation import Simulation

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / "modules/backends/emulated_hardware/test"))
import mouse  # noqa: E402

LAST_TICK = 4095
SPEED_RAD_S = 1.5
PAST_THE_STOP_RAD = 0.1
SETTLE_S = 0.5


def write_memory_of_new_servos(file: Path, count: int) -> None:
    servos = FeetechServos(count)
    servos.set_words(simulated_arm.MAX_LIMIT, np.full(count, LAST_TICK))
    file.write_bytes(servos.memory[:, LOCKED_REGISTERS.start : LOCKED_REGISTERS.stop].tobytes())


class SlowHand:

    def __init__(self, simulation: Simulation) -> None:
        self._simulation = simulation
        self._joint = None
        self._place = self._goal = self._since = 0.0

    def move(self, name: str, place: str) -> None:
        model = self._simulation.model
        low, high = model.joint(name).range
        joint = model.joint(name).id
        mouse.grab(self._simulation, joint)
        self._place = self._simulation.data.qpos[model.jnt_qposadr[joint]]
        self._goal = {"low": low - PAST_THE_STOP_RAD, "high": high + PAST_THE_STOP_RAD, "middle": (low + high) / 2}[place]
        self._since = self._simulation.time_s
        self._joint = joint

    def let_go(self) -> None:
        self._joint = None
        self._simulation.mouse.active = self._simulation.mouse.select = 0

    def follow(self) -> None:
        if self._joint is None:
            return
        now = self._simulation.time_s
        way = self._goal - self._place
        reach = SPEED_RAD_S * (now - self._since)
        mouse.drag_to(self._simulation, self._joint, self._place + np.clip(way, -reach, reach))
        if reach > abs(way) + SPEED_RAD_S * SETTLE_S:
            self._simulation.mouse.active = 0
            self._joint = None
            print("the hand is there", flush=True)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    usb = simulated_arm.usb_folder()
    os.environ[CONFIG_DIR_ENV] = str(usb.absolute() / "as_built")
    stack.write_stack(stack_request(Path(sys.argv[1]), usb))
    simulation = Simulation((usb / ROBOT_URDF).read_text("utf-8"))
    write_memory_of_new_servos(usb / "servo_memory", simulation.model.nu)
    hand = SlowHand(simulation)
    asked: list[str] = []
    threading.Thread(target=lambda: asked.extend(line.strip() for line in sys.stdin), daemon=True).start()

    def on_tick() -> None:
        while asked:
            line = asked.pop(0)
            if line == "release":
                hand.let_go()
            else:
                hand.move(*line.split())
        hand.follow()

    unplugged = threading.Event()
    signal.signal(signal.SIGHUP, lambda *_: unplugged.set())
    simulated_arm.run(simulation, unplugged, on_tick)


if __name__ == "__main__":
    main()
