# SO-101 servos: what we measured

Findings from a debugging session on 2026-12-14, on an SO-101 follower with STS3215 C018 servos (12 V, 1/345) and a 12 V 10 A supply. Register numbers are decimal, from the STS3215 table in [rustypot](https://github.com/pollen-robotics/rustypot). The raw recordings and scripts sit next to this page in `so101_servo_findings_data/`, on the machine that recorded them only (git ignores it).

## The arm drops: the supply protects itself

During fast teleop, the whole bus goes to 0 V for about 1 s, then comes back. All six servos stop together, so the arm falls.

What the recordings show:

- **The whole bus drops, not one servo.** All six servos read the same voltage, falling from 12.6 V to 5 V, then 0 V, within about 200 ms.
- **The current is low.** The total measured current in the 600 ms before a cut was 0.3 to 5 A, well under the supply's 10 A.
- **No servo raised an error flag.** The firmware logs every change of register 65 (10 reads per second), and none appeared in any session.
- **The voltage rises just before a cut.** Over a whole day, the bus read 13 V or more 100 times, and 90 of them fell within the 600 ms before a cut, up to 14.4 V. The voltage is read 10 times per second, so most spikes go unseen.
- **The long cuts all last 870 to 990 ms**, the regular timing of a protection that cuts and retries.

**Likely cause:** a servo that brakes hard, at a reversal of the Pitch or the Elbow, sends its energy back into the bus. The voltage rises, and the supply cuts on overvoltage. This is a strong hypothesis, not a proof: it would take an oscilloscope on the 12 V to see the spikes.

**Tried without effect:** sending gentle goals for 1.5 s after a cut. The next cut still came (reverted in `b634074`).

**Not done, the usual remedies:**

- a capacitor on the 12 V, close to the adapter board, to absorb the energy (2200 to 4700 µF, 25 V);
- a supply or a brake circuit that can absorb the energy sent back;
- a lower acceleration at reversals, at the cost of reactivity.

What stays in the firmware:

- a 3 A guard: over 3 A in total, the goals go gentle for 0.5 s;
- a log line for every error flag change on a servo;
- the current read on 8 ticks out of 10.

## Servo registers that matter

| Register | Factory | Lucy | Effect |
|---|---|---|---|
| 85 maximum acceleration | 50 | 254 | Caps the acceleration sent in 41. At 50, a new servo is about 3 times slower to start: this made one Rotation lag. Lucy now writes 254 at connection, as LeRobot's `configure_motors`. |
| 84 maximum velocity, 82 unit | 65 × 50 | unchanged | Top speed about 5 rad/s, 0.222 s/60° on the box. |
| 21/22/23 P/D/I | 32/32/0 | 16/32/0 | LeRobot's values. With P 16, an unloaded servo stopped 25 to 60 ticks before its goal in one test, against 1 to 3 at P 32. A clamp may have caused this: check on a real arm. |
| 19 unloading conditions | 44 | unchanged | The servo drops its torque on overcurrent, overload and overheating. |
| 28/29 protection current | 310 | unchanged | About 2.0 A per servo, held for the time in 38. |
| Gripper 16/17, 28/29, 36 | 1000, 310, 80 | 500, 250, 25 | LeRobot's gripper protection, written on calibration apply: the jaw squeezes less hard, on purpose. |

## Storing per-arm data on the servos

The goal was to carry each arm's URDF offset trims on the servos, without touching the homing offset (31), which LeRobot owns. On a spare servo:

- **No EEPROM byte is free.** Every address from 0 to 39 is in use.
  - Address 2 accepts a write but always reads 0.
  - 80 (moving velocity threshold), 81 (dts) and 83 (hts) keep a written value across a power cut. Their factory values are 1, 20 and 1.
- **81 is out:** with 91 in it, the servo froze.
- **80 and 83 changed nothing measurable** on an unloaded servo. That held over 20 s of full-travel reversals at the arm's settings. The only effect seen: with 80 changed, the moving flag clears about 80 ms earlier and the final error drops from 3 to 1 tick.
- **LeRobot never reads or writes 80, 81 or 83.**

Writing there is still a gamble on undocumented settings. So the offset trims stay on the PC, in `active.yaml`. The teleop leader node reads them, so that a closed leader closes the jaw.

## Teleop latency

- **Leader to controller goal:** 50 ms. This is the horizon each goal is given (`FOLLOW_STEP_MS` in the panel).
- **Goal to measured position:** about 150 ms on every joint.
- **The ghost** (`/lucy/target_pose`) updates at only about 9 Hz.
- **The leader pose goes through the browser** before reaching the controller.
