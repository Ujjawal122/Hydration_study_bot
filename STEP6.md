# Step 6 — Daily alarms and hydration history

HydroBot keeps a local SQLite log and displays today's water volume, sip count and focus or break countdown. It works without Groq, a network connection or Gazebo. The default launch keeps movement off. Fixed daily alarms and quiet hours are optional.

## Try it offline

Build once from your workspace.

```bash
cd ~/hydration_bot_ws
source /opt/ros/lyrical/setup.bash
colcon build --symlink-install --packages-select hydro_bot_sim
source install/setup.bash
```

Check the local clock with `date`. Copy [the example schedule](src/hydro_bot_sim/config/schedule.example.json) to your own file and edit the times before starting. The example hours are suggestions only.

```bash
mkdir -p ~/.config/hydrobot
cp -n src/hydro_bot_sim/config/schedule.example.json ~/.config/hydrobot/schedule.json
ros2 run hydro_bot_sim hydration_study_node.py --ros-args \
  -p schedule_file:="$HOME/.config/hydrobot/schedule.json" \
  -p study_duration_sec:=20 -p break_duration_sec:=5
```

In a second terminal start the dashboard.

```bash
cd ~/hydration_bot_ws
source install/setup.bash
ros2 run hydro_bot_sim robot_display_node.py
```

Try **Lift Bottle**, then **Place After Sip**. Watch the 50 ml increase. Restart the hydration node to confirm the daily total survives. The simulated bottle itself resets to full when you restart the dashboard.

To run the same configuration with Gazebo, stop the standalone nodes first. From a sourced terminal run

```bash
ros2 launch hydro_bot_sim sim.launch.py \
  schedule_file:="$HOME/.config/hydrobot/schedule.json"
```

For temporary experiments add `history_db:=:memory:` to the launch command. Otherwise even simulated drinks count toward the stored totals.

## How the timers work

- **Local computer time** sets calendar dates, alarm minutes and quiet hours. Use 24-hour HH:MM values. Under WSL check that the time zone matches your intended schedule. Daily alarms are checked while the node runs. Missed alarms are skipped. Relaunch after editing the JSON.
- **ROS time** controls the hydration interval, wait, Snooze and alternating focus/break timers. These pause with Gazebo. In standalone mode they advance with the computer clock. The default cycle is 25 minutes of focus and 5 minutes of break.
- **Steady time** runs the safety checks and bounds reminder movement independently of the simulation clock.

Each entry in alarms needs an at time and a kind. The optional message customizes the text. A water alarm enters the same WAIT state as an interval reminder. An active reminder or Snooze takes priority. A break starts the configured break countdown. Class and bedtime are messages only. The screen works offline. Voice remains optional.

Simultaneous scheduled alerts are combined. At most one water trip can be active. Movement requires enable_approach:=true and the existing safety checks. The default cooldown_sec is 60. It limits repeated daily alarms of the same kind and sets the minimum real time between trip starts. Trip cooldown and session timers reset when the node restarts. Daily alarm deduplication survives restart via SQLite.

Set quiet_hours to [] to disable it or use a pair such as ["22:30", "07:00"]. The start is inclusive and the end is exclusive. Quiet hours suppress scheduled and interval alerts, cancel reminder movement and keep sip logging active. They do not disable manual driving.

## Inspect the data

```bash
python3 tools/history.py
ros2 topic echo /hydrobot/daily_summary
```

The dashboard reads a String summary approximately once per second. The sips table records local date, timestamp, volume and remaining water. The alarms table records scheduled occurrences to prevent replay. A scheduled occurrence is recorded before display and does not prove that someone saw it. The default database is ~/.local/share/hydrobot/history.sqlite3. For another path use history_db in launch and `python3 tools/history.py --db /path/to/history.sqlite3` to inspect it.

## Test the behavior

```bash
python3 -m unittest discover -s tools
```

The tests use temporary databases and controlled times for overnight quiet hours, midnight totals, duplicate suppression after restart, simultaneous alerts and cooldown. For a live test set multiple alarm kinds to the same upcoming minute outside quiet hours and watch /hydrobot/display_alert and /hydrobot/reminder_state.
