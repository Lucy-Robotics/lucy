# oak_camera

Luxonis OAK-D camera through `depthai_ros_driver`, Linux only, and a colour view of its depth for the panel's STREAM page.

- `ros2 launch lucy_oak_camera oak.launch.py` starts the camera and `depth_colorizer.py`.
- A robot passes its own driver options with `params_file:=<robot>/config/oak.yaml`.
- The images reach the panel through the `video_stream` addon.
