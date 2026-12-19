# Step 1 — Observe HydroBot before driving

The first experiment separates sensing from control. Gazebo simulates physics and LiDAR. The ROS bridge translates messages. The Step 2 controller publishes zero velocity until a valid request arrives.

## 1. Start the simulator

Tested with ROS 2 Lyrical and Gazebo Sim 10.5.0. From the workspace root, build once and repeat after changing package files or installation rules.

```bash
cd ~/hydration_bot_ws
source /opt/ros/lyrical/setup.bash
colcon build --symlink-install --packages-select hydro_bot_sim
source install/setup.bash
gz sim --versions
ros2 launch hydro_bot_sim sim.launch.py --show-args
ros2 launch hydro_bot_sim sim.launch.py gui:=false enable_display:=false study_duration_sec:=6 hydration_interval_sec:=9
```

Keep that terminal open. Use Ctrl+C to stop it. In each additional terminal, run `cd ~/hydration_bot_ws && source install/setup.bash`. Sourcing the overlay makes ROS discover your installed package and its dependencies.

| Launch argument | Default | What it changes |
|---|---|---|
| gui | true | Gazebo 3D window. Setting false runs only the server. GPU LiDAR still needs rendering. |
| enable_display | true | Separate PyQt6 dashboard |
| enable_ai | false | Groq answers to typed or transcribed questions |
| enable_voice | false | Spoken alerts and microphone transcription. Transcription needs a Groq key. |
| study_duration_sec | 1500 | Seconds until the study alert repeats |
| hydration_interval_sec | 1800 | Seconds until water is due. A qualifying sip resets it. |

Launch arguments configure the process graph. In sim.launch.py, IfCondition decides whether a node starts. ParameterValue converts timer arguments to integers for the hydration node. It reads these positive values at startup, so relaunch to change them. The node uses simulation time, so pausing Gazebo pauses these timers. This stage only announces a break.

## 2. Inspect the graph and run the check

```bash
ros2 node list
ros2 topic info /cmd_vel --verbose
ros2 param get /hydration_study_node use_sim_time
python3 tools/check_baseline.py
```

Expect zero ROS publishers on /cmd_vel. The Step 2 controller subscribes and forwards checked commands to the bridge. Use a separate ROS domain if other robots share the network. The check observes five simulated seconds after discovery, looks for live clock, scans, odometry and TF, and checks for displacement over 1 mm or rotation above 0.01 rad/s. These are lab tolerances. Wheel odometry alone cannot rule out physical slipping.

## 3. Read individual messages

Run each continuous command separately. Stop it with Ctrl+C before the next one.

```bash
ros2 topic hz /clock
ros2 topic hz /front_scan
ros2 topic hz /cliff_front
ros2 topic echo /front_scan --once
ros2 topic echo /cliff_front --once
ros2 topic echo /odom --once
ros2 topic echo /hydrobot/display_alert
```

- /clock carries simulation time. A topic name can exist even when Gazebo has stopped. Check that messages actually arrive.
- /front_scan has 15 rays at a target 15 Hz. Ranges are metres. Positive infinity can mean no return within range. A missing message is a different condition.
- /cliff_front has five rays at 30 Hz. At spawn the centre ray should see the desk about 0.04 m below. The outer rays travel farther because they are angled.
- /odom reports estimated pose and velocity at 50 Hz. Its origin is local to the drive system. Compare successive messages to measure motion.
- /hydrobot/display_alert carries events. Subscribe before launch to catch the first water reminder. With the short settings expect study at 6 s and water at 9 s. A reminder can publish a nudge request without moving the wheels.

Topic rates observed in wall time may be lower on a slow renderer. The Python check measures scan rates from message timestamps in simulation time.

## 4. Check directions in RViz

```bash
QT_QPA_PLATFORM=xcb rviz2 -d "$PWD/tools/baseline.rviz" --ros-args -p use_sim_time:=true
```

RViz transforms sensor measurements into the selected fixed frame, base_footprint. Red arrows indicate local positive X, the centre direction of a laser scan. The front sensor points forward. The cliff sensor is rotated 90 degrees around Y so its X axis points down. Look for orange desk points under the front edge and green obstacle returns ahead.

The URDF gives each scan a frame_id matching its sensor link. robot_state_publisher publishes fixed joint transforms on /tf_static. Gazebo sends the moving odom to base_footprint transform as gz.msgs.Pose_V. The bridge converts it into tf2_msgs/msg/TFMessage on /tf. In a bridge rule, [ sends Gazebo data to ROS and ] sends ROS commands to Gazebo.

If the display is blank, inspect the scan header and the transform separately.

```bash
ros2 topic echo /cliff_front --field header --once
ros2 run tf2_ros tf2_echo base_footprint cliff_sensor_front
```

If graphics access fails, try prefixing the simulator command with `LIBGL_ALWAYS_SOFTWARE=1` in a desktop session. Server-only mode was tested with a display available. A machine without a display may need a virtual display or working EGL.

## 5. Predict and compare

Try setting study_duration_sec to 12 and leave hydration_interval_sec at 9. Predict which alert arrives first, then compare with the event stream. In this version both alerts share a state variable. Once water is due, a study alert can cause an extra water alert in the same tick. This is a known limitation for the reminder phase. Leave /cmd_vel idle.

In a five-second sample we received 76 front scans, 152 cliff scans and 251 odometry messages. The middle cliff ray read 0.039 m. The outer rays read 0.052 and 0.049 m. For a flat table the expected outer distance is approximately 0.04 / cos(0.7) = 0.052 m. This agreement checks the downward orientation at spawn. It does not test behavior at an actual edge.

![RViz view with green forward returns and orange desk returns](tools/baseline.png)
