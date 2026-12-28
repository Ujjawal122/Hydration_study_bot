# Step 7 — Interactive HydroBot dashboard

![HydroBot dashboard preview with illustrative data](tools/dashboard-preview.png)

The screenshot uses sample readings. Your chart starts with your own local history, including any simulated sips you saved during earlier experiments.

## Try it without Gazebo

From the workspace root build the package and run the hydration controller. This example uses temporary storage so experiments leave your real log unchanged.

```bash
source /opt/ros/lyrical/setup.bash
colcon build --symlink-install --packages-select hydro_bot_sim
source install/setup.bash
ros2 run hydro_bot_sim hydration_study_node.py --ros-args \
  -p history_db:=:memory: -p hydration_interval_sec:=12 \
  -p study_duration_sec:=20 -p break_duration_sec:=5
```

In a second terminal from the same workspace, run

```bash
source install/setup.bash
ros2 run hydro_bot_sim robot_display_node.py
```

1. Wait for the scale to stabilize. Choose **Lift bottle** and then **Return −50 ml**. Check that the gauge drops to 500 ml and today's intake rises by 50 ml. **Refill** changes only the bottle.
2. Wait for an amber reminder. **Snooze** postpones it. During a break or quiet hours the face rests. A logged sip briefly triggers a smile.
3. Hover over the chart to see the seven dates and their volumes. Each bar represents one local calendar day. Heights scale to the largest value, with a small baseline for empty days.
4. Stop the hydration node. The display marks the data unavailable after three seconds. Previously received values stay visible. Restart without the history_db override for persistent totals.

## Understand the ROS and Qt design

[DailySchedule.week](src/hydro_bot_sim/scripts/daily_schedule.py) groups SQLite readings by local day and fills missing dates with zero. [HydrationStudyNode](src/hydro_bot_sim/scripts/hydration_study_node.py) publishes a JSON snapshot in a std_msgs/String on /hydrobot/dashboard about once a second. The original /hydrobot/daily_summary remains available. A snapshot contains week (seven date and ml pairs), sips, mode, remaining_sec and quiet.

```bash
ros2 topic echo /hydrobot/dashboard --once
```

[RobotDisplayNode](src/hydro_bot_sim/scripts/robot_display_node.py) receives the snapshot in Qt's event loop. A nonblocking ROS spin runs every 15 ms while the scale publishes at 10 Hz. [The drawing widgets](src/hydro_bot_sim/scripts/dashboard_art.py) use QPainter. A separate 40 ms timer redraws the face without sleeping inside a ROS callback. Motion safety stays in the controller.

Chat and microphone availability follows ROS discovery. For the full simulation with optional services use `ros2 launch hydro_bot_sim sim.launch.py enable_ai:=true enable_voice:=true`. Discovery alone cannot verify credentials or audio hardware. For earlier dashboard instructions, **Return −50 ml** replaces **Place After Sip**.

Run all tests with `python3 -m unittest discover -s tools`. The dashboard tests use an offscreen Qt application and temporary SQLite data.
