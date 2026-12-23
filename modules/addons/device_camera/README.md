# device_camera

Opens the camera of the device running Lucy and gives it to the panel's STREAM window.

- Starts with Lucy once added: `lucy add device_camera`.
- Linux: the V4L2 camera `/dev/video0`. macOS and Windows: the system camera 0, through OpenCV.
- Publishes `/device_camera/jpg` (`sensor_msgs/msg/CompressedImage`) with `video_stream`'s `camera_publisher.py`.
- Only this addon opens the camera: `video_stream` alone never asks for camera access.
