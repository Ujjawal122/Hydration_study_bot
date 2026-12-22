# Step 4 — One response to an ignored reminder

Start with the default alert-only mode. The dashboard shows **Snooze** during a reminder. Its bottle controls also provide the 10 Hz scale stream. With the dashboard disabled, motion requires another source of fresh, stable bottle readings.

## Try three experiments

From the workspace root, build and start a short simulation.

```bash
source /opt/ros/lyrical/setup.bash
colcon build --symlink-install --packages-select hydro_bot_sim
source install/setup.bash
LIBGL_ALWAYS_SOFTWARE=1 ros2 launch hydro_bot_sim sim.launch.py gui:=false \
  hydration_interval_sec:=10 reminder_wait_sec:=8 snooze_sec:=12 study_duration_sec:=15
```

In another terminal use the same workspace and source install/setup.bash.

```bash
ros2 topic echo /hydrobot/reminder_state --field data
```

1. Press **Snooze** during WAIT. Expect IDLE, then a fresh WAIT after 12 simulation seconds. No sip is recorded.
2. During the next WAIT, click **Lift Bottle**, wait for confirmation and click **Place After Sip**. The log records 50 mL. The normal 10-second hydration interval starts again.
3. Ignore the next prompt. Expect one follow-up after 8 seconds, then STOP. A study break can occur during the wait without triggering another water reminder. STOP holds until Snooze or a qualifying sip. The state repeats once per second so late subscribers can see it. Repeated state messages do not represent repeated trips.

To test movement, stop the first launch with Ctrl+C. Start a fresh simulation with the following settings. Leave the dashboard running and avoid other velocity publishers.

```bash
LIBGL_ALWAYS_SOFTWARE=1 ros2 launch hydro_bot_sim sim.launch.py gui:=false \
  enable_approach:=true hydration_interval_sec:=10 reminder_wait_sec:=8 snooze_sec:=12
```

Ignore the first alert. On the clear starting desk, expect WAIT → APPROACH → STOP. Observe /hydrobot/safe_cmd_vel to see the gated speed and /odom for actual displacement. Try lifting the bottle during the wait and leaving it off the stand. No approach should start. A new launch resets the simulation.

For a command-line Snooze during an active reminder, run

```bash
ros2 topic pub --once /hydrobot/snooze std_msgs/msg/Bool '{data: true}'
```

## What the code teaches

In [hydration_study_node.py](src/hydro_bot_sim/scripts/hydration_study_node.py), tick checks deadlines without sleeping. This keeps the executor free to process sensor and Snooze callbacks. REMIND and ALERT ONCE are actions on transitions. WAIT and APPROACH are states that last over multiple timer cycles.

| Setting | Default | Effect |
|---|---:|---|
| hydration_interval_sec | 1800 | Time to first reminder or next reminder after a sip |
| reminder_wait_sec | 30 | Grace period after the prompt |
| snooze_sec | 300 | Delay from pressing Snooze to a new prompt |
| enable_approach | false | Opt in to one short forward request in simulation |

Study and hydration deadlines use ROS time. The control loop runs every 50 ms on a steady clock. It requests 0.03 m/s for up to one second measured by either clock, whichever expires first. This demonstrates an approach without assuming a chair location. Wheel motion depends on the Step 2 gate and simulation timing.

The controller requires a stable nonempty bottle within 0.5 seconds, an idle motion gate at entry, a status update within 0.25 seconds and a single ROS request publisher. An unstable or missing bottle, stale input, blocked path or competing publisher cancels the attempt. During an approach, Snooze or cancellation sends a zero Twist. The gate independently monitors LiDAR. A canceled approach never resumes automatically. The publisher count is a coordination check, not a lock against external commands.

Run all motion, scale and reminder tests without Gazebo using

```bash
python3 -m unittest discover -s tools -p 'test_*.py'
```
