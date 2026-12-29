# navigation

Autonomous navigation of a car-like robot with Nav2: Smac Hybrid-A* (Reeds-Shepp) plans, Regulated Pure Pursuit follows, and `cmd_vel_bridge` turns Nav2's `/cmd_vel` into Ackermann commands on `/nav_drive`.
The parameters are tuned for the robocar, which needs `/scan`, `/odom` and the `odom -> base_link` transform from its hardware backend.

## Modes

- `ros2 launch lucy_navigation navigation.launch.py` (or Navigation in the launcher) starts `mode:=slam`: slam_toolbox builds the map while Nav2 drives, and unknown space is drivable.
- `ros2 launch lucy_navigation navigation.launch.py mode:=localization map:=/path/to/map.yaml` localizes with AMCL on a saved map, starting at the map origin.

## Saving a map

While in slam mode, save an image map for localization mode with `ros2 run nav2_map_server map_saver_cli -f ~/maps/room`, which writes `room.yaml` and `room.pgm`.
To continue mapping later instead, serialize the pose graph with `ros2 service call /slam_toolbox/serialize_map slam_toolbox/srv/SerializePoseGraph "{filename: '$HOME/maps/room'}"`.

## Driving

1. Turn Control Robot ON in the control panel.
2. Enable the bridge: `ros2 service call /lucy/navigation/enable std_srvs/srv/SetBool "{data: true}"`.
3. Send a goal with the 2D Goal Pose tool in RViz, or `ros2 action send_goal /navigate_to_pose nav2_msgs/action/NavigateToPose "{pose: {header: {frame_id: map}, pose: {position: {x: 1.0, y: 0.0}, orientation: {w: 1.0}}}}"`.
4. Hold RB on the gamepad: it is the deadman, the car only moves while it is held.

The gamepad's own commands on `/drive` override navigation, so switch the gamepad off in the wheel drive card to let Nav2 drive while holding RB.
The bridge disables itself when Control Robot changes hands, and sends a stop when it is disabled or when `/cmd_vel` stays silent for 0.5 s.
Its state is on the latched topic `/lucy/navigation/status`.
Commands below 0.2 m/s are raised to 0.2 m/s, since the motor does not start below that.
