# Camera ROS unit tests

Unit tests for the `camera_ros` package.

## Test files

- `test_camera_publisher.py`: `CameraPublisher`
- `test_camera_stream_controller.py`: `CameraStreamController`

## Building

From the repo root:

```bash
pixi run colcon build --symlink-install --packages-select camera_ros
```

## Quick start

Run the package test suite:

```bash
pixi run colcon test --packages-select camera_ros
pixi run colcon test-result --verbose
```

## Running a specific test

**Single file:**

```bash
python3 -m pytest modules/addons/video_stream/ros/test/test_camera_publisher.py -v
```

**Single test case:**

```bash
python3 -m pytest modules/addons/video_stream/ros/test/test_camera_publisher.py::TestCameraPublisher::test_camera_detection_webcamproduct -v
```

Run them in `pixi run shell` so `install/setup.bash` is sourced.

## Coverage

The tests cover camera detection, fallback device, service-based streaming, client-count callbacks, topic names, and service responses. Hardware is mocked.

**Recommended:** run via `colcon test` so the ROS 2 environment is set up:

```bash
pixi run colcon test --packages-select camera_ros
pixi run colcon test-result --verbose
```

## Notes

- `cv2.VideoCapture` and `subprocess.run` are mocked
- `rclpy` is initialized per test via fixtures
- Direct `pytest` runs need `source install/setup.bash` so generated interfaces are on the path
