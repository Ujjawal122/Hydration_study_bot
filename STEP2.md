# Step 2 — Follow a velocity request through ROS 2

The robot starts idle. The old enable_patrol flag and automatic roaming are gone. Leave enable_approach at its default false for this lab so reminders only reach the display. The model retains its matched 35 mm wheel radius and 0.20 m wheel separation.

## How the command reaches Gazebo

```text
ROS /cmd_vel (Twist request) ---------+
ROS /front_scan (LaserScan) ---------+--> hydro_bot_desk_controller
ROS /cliff_front (LaserScan) --------+       |                 |
                                 /hydrobot/safe_cmd_vel   /hydrobot/motion_status
                                            |
                                      ros_gz_bridge
                                            |
                                    Gazebo /cmd_vel
```

The launch file remaps the bridge's ROS subscription. Although Gazebo and ROS both use the name /cmd_vel, they have separate transports. ROS clients send requests to the controller. Only its output should feed the bridge. Publishing directly to the output or Gazebo transport bypasses the checks. This is a simulation convention, not access control.

Read [MotionGate](src/hydro_bot_sim/scripts/desk_patrol_node.py) first. It stores observations and evaluates requests. The Node below it handles ROS messages, timers and publishers. Separating these parts lets you test timeouts instantly by supplying artificial times.

## Decision rules

| Observation | Result |
|---|---|
| Missing scan since startup | WAITING_FRONT or WAITING_CLIFF |
| No fresh scan for over 350 ms | STALE_FRONT or STALE_CLIFF |
| Front return at or below 0.25 m | BLOCKED_FRONT |
| Cliff return at or above 0.12 m or no desk return | BLOCKED_CLIFF |
| Invalid frame, count or range data | Zero speed |
| Fresh clear scans but no valid request | IDLE |
| Clear scans and positive straight request | FORWARD capped at 0.05 m/s |

These are initial simulation settings. Front positive infinity is a normal Gazebo no-return. The downward sensor must see a finite desk surface. A NaN fails either check. Neither sensor covers the rear or the full turning footprint, so reverse and rotation requests produce zero. The thresholds do not prove edge safety for all desk layouts.

A 20 Hz timer publishes a new Twist every 50 ms. A default Twist has all six components zero. Only linear.x can become positive. A request expires after 250 ms. A stop clears the stored request. A publisher that continues sending fresh requests can start motion again once clear. Stop sending to cancel.

The watchdog uses steady elapsed time so it keeps running during a simulation pause. Header timestamps are also compared to the ROS clock to catch delayed frames. Repeating the same timestamp cannot extend a scan's lifetime. Allow one timer period plus scheduling, transport and braking time for a stop. If the controller itself dies, there is no independent motor watchdog in this model.

## Lab

Use a fresh desk simulation with no other command sources. In every terminal run the following from the workspace root.

```bash
source /opt/ros/lyrical/setup.bash
source install/setup.bash
```

In terminal 1, start Gazebo.

```bash
LIBGL_ALWAYS_SOFTWARE=1 ros2 launch hydro_bot_sim sim.launch.py gui:=false enable_display:=false
```

In terminal 2, check the graph and watch state changes. The request topic should have the controller as its only subscriber. The output should have one publisher and the bridge as subscriber.

```bash
python3 tools/check_baseline.py
ros2 topic info /cmd_vel --verbose
ros2 topic info /hydrobot/safe_cmd_vel --verbose
ros2 topic echo /hydrobot/motion_status --field data
```

In terminal 3, send a bounded request in simulation. Observe IDLE, FORWARD and then IDLE or BLOCKED_FRONT. At 10 Hz a fresh command arrives every 100 ms, well inside the 250 ms timeout. A slow simulator may need more simulated time to reach the obstacle.

```bash
ros2 topic pub --rate 10 --times 40 /cmd_vel geometry_msgs/msg/Twist '{linear: {x: 0.05}}'
ros2 topic echo /hydrobot/safe_cmd_vel --once
ros2 topic echo /odom --once
```

Compare the output command with odometry. The first reports what the controller asked the wheels to do. The second estimates what happened. A small extra displacement during braking is normal.

## Repeatable fault tests

```bash
python3 tools/test_motion.py
python3 tools/check_dropout.py
```

The first suite feeds the gate synthetic values, including an edge, NaN, expired requests and a frozen simulation clock. The second runs the ROS controller and a probe on remapped /dropout_test topics without Gazebo. It keeps publishing forward requests while dropping each sensor in turn. Expect STALE_FRONT and STALE_CLIFF, both with speed 0.0. These tests check control logic and message flow. They do not drive to a physical table edge.
