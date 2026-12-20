# dataset_recorder

Records what a SO-101 does as a LeRobotDataset that LeRobot loads next to its own recordings.

## Record

Install the addon once with `lucy add dataset_recorder`, start Lucy (restart it if it was running),
then from the repo root:

```bash
pixi run --manifest-path modules/addons/dataset_recorder/recorder/pixi.toml record cube \
  --task "Put the cube in the box" --camera front=/ext_camera/jpg
```

The first run installs the recorder's own environment (2 GB, mostly PyTorch). Turn **Control
Robot** on and move the arm any way you like: leader arm, sliders, hand tracking. **Enter**
starts an episode, **Enter** again keeps it, `d` then **Enter** drops it, `q` quits. The same
name adds episodes to the same dataset.

`--camera` is optional: without it, only the arm is recorded. It takes any
`sensor_msgs/CompressedImage` topic, such as those of `video_stream`, and can be repeated.
`--fps` is 30 by default.

Datasets go to `~/.local/share/lucy/datasets/<name>` (`LUCY_DATA_DIR` moves it). Nothing is
uploaded: the recorder runs LeRobot offline. To read one with LeRobot:

```python
LeRobotDataset("local/cube", root=Path.home() / ".local/share/lucy/datasets/cube")
```

## What a frame holds

| Feature | Source |
|---------|--------|
| `observation.state` | `/joint_states`, measured |
| `action` | the last target sent to the arm's controller, before its limits apply |
| `observation.images.<name>` | the camera topic, at its own size |

Frame `k` holds the newest value of each source that had arrived `k / fps` seconds after the
start. A faster source loses samples and a slower one repeats its last. An episode ends by itself
when joints or a camera are silent for 0.5 s, or when nobody controls the robot any more.

The recorder only listens, through `lucy_api`. Each episode is written beside the dataset and
replaces it once complete, so an interrupted recording never damages the finished ones.

## Units

Names, order and units are those of LeRobot's `so_follower`: degrees, and 0 to 100 for the
gripper. Directions are the same as Lucy's, the zero is not: LeRobot's is the middle of the
calibrated range, Lucy's is the pose held during calibration. On one real arm, Lucy's zero reads
-4.7 (shoulder_pan), -1.7 (shoulder_lift), 10.9 (elbow_flex), -0.6 (wrist_flex) and 0.0
(wrist_roll) degrees, and 4.4 % (gripper).

The recorder converts with the calibration activated in Lucy and refuses an arm without one. Two
datasets of one arm only share their zeros when both were recorded with the same calibration.

## Why a separate environment

The dataset is written by LeRobot itself (0.7.0, format v3.0). It needs PyTorch, which would
weigh on every Lucy install, so it has its own `pixi.toml` and no ROS.
