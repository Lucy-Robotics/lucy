# Vendored code

Plain copy of the files, from the robocar repository (`Robocar_ROS2/ros2_ws/src/third_party`), where they were copied on 2026-09-24.
This package is not published in RoboStack.

| Folder | Origin | Branch | Commit (date) | License |
|---|---|---|---|---|
| `ldlidar_stl_ros2/` | https://github.com/ldrobotSensorTeam/ldlidar_stl_ros2 | `master` | `bf668a89baf722a787dadc442860dcbf33a82f5a` (2023-05-08) | MIT |

## Changes to the copied code

Each change in the code is marked `[robocar]`.

### Missing include
- File: `ldlidar_driver/include/logger/log_module.h`.
- `#include <pthread.h>` uncommented.
- Why: without it, the build fails with the GCC of Ubuntu 24.04 (`pthread_mutex_init was not declared`).

### Scan timestamp
- File: `src/demo.cpp`, `ToLaserscanMessagePublish`.
- `header.stamp` is the start of the rotation (`end_scan_time`, the time of the previous publication) instead of the publication time (`start_scan_time`, the end of the rotation).
- Why: `time_increment` places the points after the stamp, as `LaserScan` expects.
- With the end time, the whole rotation (about 0.1 s) was in the future: RViz could not project it out of the `laser` frame, and slam_toolbox matched each scan with an odometry pose about 0.1 s too late.

### Fixed point count
- File: `src/demo.cpp`, `ToLaserscanMessagePublish`.
- `beam_size` is 500 instead of the number of measurements of the rotation (`src.size()`), which changes from one rotation to the next.
- The measurements are binned by angle (about 0.72 degrees per bin), the closest one is kept, and empty bins are NaN.
- Why: slam_toolbox (Karto) keeps the point count of the first scan and rejects scans of another size.

### `/scan` queue depth
- File: `src/demo.cpp`, `main`, publisher creation.
- Depth 5 instead of 10, QoS still Reliable (REP 2003: the driver publishes with the default QoS, subscribers choose Best Effort).
- Why: a Reliable subscriber over Wi-Fi could queue up to about 1 s of late scans.

### Linux only build
- File: `CMakeLists.txt`.
- The node builds on Linux only: the serial and socket code includes `linux/termios.h`.
- On macOS and Windows the package installs its launch files only, so the robots that depend on it still build.

### Linters
- File: `CMakeLists.txt`.
- The `ament_lint_auto` linters except `pep257` and `xmllint` are skipped, to keep upstream's style so updates stay diffable.
