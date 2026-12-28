# SO-ARM101 hardware setup

Commands run from the repository root, after `python3 install.py`.

Do this once per physical arm **before** Control Robot ON. Skipping calibration can damage the servos.

Package internals: [DEVELOPER.md](DEVELOPER.md).

## 1. USB

```bash
pixi run firmware-setup
ls -l /dev/ttyACM*
```

## 2. Host firmware

`pixi run build` compiles it (colcon package `lucy_host`). To rebuild it alone:

```bash
pixi run firmware-build-host
```

## 3. Calibrate in the control panel

Start the robot with lucyd (`pixi run lucyctl -- start so_arm101_urdf.robot@so1 --arg so_arm101_urdf`, with `pixi run lucyd` running), then open
**Robot Configuration → Calibrate** and follow the wizard. It takes a few minutes:

1. **Health checks**: adapter, servos, torque off.
2. **Mid pose**: support the arm and hold it in the URDF's default pose shown in the 3D view
   (every joint at zero). This writes each servo's `Homing_Offset` to its EEPROM.
3. **Each joint in turn**: recording starts on its own. Move the joint to both stops while the
   bar fills, then press Enter, Space or **Accept and continue** to save it and go to the next.
4. **Review, then activate**: saves `configs/so101_<serial>.yaml` and a LeRobot-format
   `configs/so101_<serial>.lerobot.json` next to it, regenerates, and reloads.
5. The control page opens with torque off. Check that the 3D view follows the arm by hand
   before turning **Control Robot** on.

The arm is identified by its USB adapter's serial number (iSerial). Lucy remembers the
preset for each adapter, and at startup activates it or sends you back here if the arm
isn't recognised. Control Robot stays refused until then.

Cancelling or restarting mid-way is safe: the servos' previous values are kept and can be
restored. If the wizard reports an interrupted calibration, choose **Resume** or **Restore**.

### Already calibrated with LeRobot

```bash
modules/robots/so_arm101_urdf/scripts/apply_lerobot_calibration.py \
  ~/.cache/huggingface/lerobot/calibration/robots/so_follower/my_follower_arm.json \
  --preset-name my_follower_arm
```

Then in the control panel: **VALIDATE → ACTIVATE → RELOAD**, and on the Calibrate tab,
**Already calibrated: use the active preset**. Presets applied by an older version of this
script have no `calibration:` block, so activating them restores the stock URDF limits:
run the script again to add it.

## 4. Choose the servos

The robot package declares 12 V servos (`sts3215/12v_345`). For a 7.4 V arm, set
**Servo model** to `sts3215/7v4_345` at the **Prepare** step of the calibration wizard,
under **Port**. For an arm with mixed servos, the **Servo model** column of the
**Review** step sets one joint at a time, before **Save preset**.

For an arm already calibrated, load its preset in **Robot Configuration**, make the same
choice there, then save and activate the preset. A preset without calibration does not
start the arm.

Each preset has its own servos, so two arms can differ. Calibrating the arm again
proposes the servos of the active preset. The `default` preset always has the servos of
the robot package. The preset stores only what differs from it:

```yaml
fitted_actuators:
  jaw: sts3215/7v4_345
```

## 5. Run

```bash
pixi run lucyctl -- start so_arm101_urdf.robot@so1 --arg so_arm101_urdf
```

The package names its bridge (`bridge: host` in `config/control.launch.yaml`), so
the robot module starts its `host-firmware so_arm` bridge unit with the robot.
Control panel: start the stack → **Control Robot ON** → move joints.
