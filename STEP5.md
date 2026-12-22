# Step 5 — Navigate to the chair

The new [floor world](src/hydro_bot_sim/worlds/study_room.sdf) has one named destination, a green square beside the chair. The robot starts at the world origin facing positive X. The square is 0.60 m forward and 0.18 m left. Its painted outline has no collision geometry.

## Run the dashboard experiment

From the workspace root, build the package and launch the room.

```bash
source /opt/ros/lyrical/setup.bash
colcon build --symlink-install --packages-select hydro_bot_sim
source install/setup.bash
ros2 launch hydro_bot_sim sim.launch.py room:=true enable_approach:=true \
  hydration_interval_sec:=10 reminder_wait_sec:=8
```

Leave the bottle on the stand and ignore the first reminder. Watch HydroBot turn toward the square, travel forward, slow down and stop. Expect one arrival alert. Try Snooze or Lift Bottle on a fresh run to cancel the trip. STOP holds until Snooze or a sip. A new trip from the marker reports arrival without driving again. Restart Gazebo for another run from the origin.

The two switches have independent jobs. The default room:=false preserves the tabletop and its forward-only gate. With enable_approach:=false, both worlds remain alert-only. The dashboard supplies the simulated bottle. Without it, the node needs a separate weight stream.

## Follow the feedback loop

In separate terminals source install/setup.bash and inspect each topic.

```bash
ros2 topic echo /odom --field pose.pose
ros2 topic echo /hydrobot/motion_status --field data
ros2 topic echo /hydrobot/safe_cmd_vel
```

1. [ChairWaypoint](src/hydro_bot_sim/scripts/waypoint.py) reads the wheel odometry position and converts the orientation quaternion to yaw, the heading around the vertical axis. The odometry frame starts at the spawn pose.
2. Subtract current coordinates from the target to obtain dx and dy. The initial distance is hypot(0.60, 0.18), about 0.626 m. The desired heading is atan2(0.18, 0.60), about 16.7 degrees left. Wrapping heading error into ±π chooses the shorter turn.
3. When heading error exceeds 0.04 radians, request only angular velocity, capped at 0.45 rad/s. Opposite wheel velocities rotate a differential-drive base. Otherwise request only forward speed, capped at 0.05 m/s. The proportional speed term reduces speed near the goal.
4. [The hydration node](src/hydro_bot_sim/scripts/hydration_study_node.py) evaluates this 20 times per real second during APPROACH. Every request passes through the existing motion gate. Inside 2.5 cm in odometry it requests zero speed and publishes the arrival alert.
5. Missing, malformed or stale odometry, a blocked path, invalid scan, missing bottle or Snooze ends the attempt. A 30-second simulation deadline and a 60-second steady-clock deadline limit stalled trips. A blocked trip ends without replanning or retrying.

## Reproduce the two Gazebo checks

Use a fresh simulator for each run. In terminal 1, from the workspace root with the overlay sourced, run

```bash
LIBGL_ALWAYS_SOFTWARE=1 ros2 launch hydro_bot_sim sim.launch.py \
  room:=true gui:=false enable_display:=false enable_approach:=true \
  hydration_interval_sec:=15 reminder_wait_sec:=10
```

In terminal 2, source install/setup.bash and start the full-bottle probe before the wait expires. Use an isolated simulation with no other bottle or velocity publishers.

```bash
python3 tools/check_room.py
gz model -m hydro_bot -p
```

Compare the reported wheel estimate with Gazebo's model pose. The 2.5 cm tolerance applies to odometry. Wheel slip can shift the actual stopping point. For the second run, restart terminal 1 and use these commands in terminal 2.

```bash
ros2 run ros_gz_sim create -world study_room -file tools/room_obstacle.sdf \
  -x 0.53 -y 0.15 -z 0.10
python3 tools/check_room.py --blocked
```

The crate intersects the route. Expect BLOCKED_FRONT, a cancellation alert and sustained zero commands before the marker. Run all logic tests without Gazebo using `python3 -m unittest discover -s tools`.

This experiment assumes a flat floor and clear space around the robot for turning. The front and downward scans cannot observe the full turning footprint. Keep the experiment in simulation. The robot has no camera tracking, localization correction or alternate route planner.
