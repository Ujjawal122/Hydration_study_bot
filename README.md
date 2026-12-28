# HydroBot (`hydration_bot_ws`)

HydroBot is a ROS 2 + Gazebo Sim desktop companion robot designed to test sensor-gated forward motion on a study desk, remind you to stay hydrated and take Pomodoro study breaks, and answer study questions via the **Groq API** with a **PyQt6** screen dashboard.

---

## Project Structure

```text
hydration_bot_ws/
├── .env                                    # Environment variables (GROQ_API_KEY)
├── .gitignore                              # Ignores .env, build/, install/, log/, __pycache__/
└── src/hydro_bot_sim/
    ├── CMakeLists.txt                      # Installs assets (share/) and Python nodes (lib/)
    ├── package.xml                         # Package manifest & dependencies
    ├── launch/
    │   └── sim.launch.py                   # Launches Gazebo, robot, bridge, and all ROS 2 nodes
    ├── urdf/
    │   └── hydo_bot.urdf                   # Differential-drive robot, display_screen, cliff & front lidars
    ├── worlds/
    │   ├── study_room.sdf                  # Floor route to the green chair stop
    │   └── study_desk.sdf                  # Study table (top z=0.75m), laptop, notebook, coffee mug
    └── scripts/
        ├── desk_patrol_node.py             # Idle-by-default motion gate and watchdog
        ├── waypoint.py                     # Chair waypoint and odometry feedback
        ├── hydration_study_node.py         # Pomodoro & water intake state machine
        ├── ai_study_qa_node.py             # Groq Chat Completions Q&A node
        ├── speech_io_node.py               # Optional Whisper STT & TTS playback node
        └── robot_display_node.py           # PyQt6 robot face, hydration controls, & AI chat dashboard
```

---

## Setup & Build

### 1. Optional Groq API key for AI or transcription
Create or edit `.env` in the workspace root (`/home/ujjaw/hydration_bot_ws/.env`):

```env
GROQ_API_KEY=gsk_your_actual_groq_api_key_here
```

> `.env` is listed in `.gitignore` so your API key is not committed to Git.

### 2. Build the Workspace
```bash
source /opt/ros/lyrical/setup.bash
cd ~/hydration_bot_ws
colcon build --symlink-install
source install/setup.bash
```

*(Optional for voice I/O: install `sounddevice`, `numpy`, and `pyttsx3` or `espeak-ng` if you want microphone recording and spoken answers.)*

---

## Running the Project

See [Step 7](STEP7.md) for the animated PyQt dashboard, seven-day intake chart and an offline experiment.

See [Step 6](STEP6.md) for offline alarms, quiet hours, focus and break countdowns, and daily SQLite history. Run `python3 tools/history.py` to inspect daily totals.

See [Step 5](STEP5.md) for floor navigation to the chair. The default desk world keeps the [Step 4](STEP4.md) short approach. Both require enable_approach:=true for reminder motion.

See the [Step 3 scale lab](STEP3.md) for bottle controls, noise filtering and the two-sip ROS replay. Use the dashboard or replay tool as the sole weight publisher.

### Step 1 — Stationary offline simulation

Read the [ROS 2 lab guide](STEP1.md) for sensor checks, RViz and troubleshooting.
The default opens Gazebo and PyQt6. AI and speech are off. The motion controller starts idle. See the [Step 2 lab](STEP2.md) for movement and dropout tests.

```bash
source install/setup.bash
ros2 launch hydro_bot_sim sim.launch.py
```

For server-only testing with short timers, run this instead.

```bash
ros2 launch hydro_bot_sim sim.launch.py gui:=false enable_display:=false study_duration_sec:=6 hydration_interval_sec:=9
```

To include chat and speech, use the following command. The robot stays stationary.

```bash
ros2 launch hydro_bot_sim sim.launch.py enable_ai:=true enable_voice:=true
```

### AI Study Q&A + PyQt6 Screen Only (No Gazebo)
**Terminal 1:**
```bash
source /home/ujjaw/hydration_bot_ws/install/setup.bash
ros2 run hydro_bot_sim ai_study_qa_node.py
```

**Terminal 2:**
```bash
source /home/ujjaw/hydration_bot_ws/install/setup.bash
ros2 run hydro_bot_sim robot_display_node.py
```

---

## ROS 2 Nodes & Key Topics

| Topic | Type | Publisher(s) | Subscriber(s) | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `/odom` | `nav_msgs/Odometry` | Gazebo via bridge | Room waypoint controller | Estimated position and heading |
| `/cmd_vel` | `geometry_msgs/Twist` | Test client or optional hydration approach | `desk_patrol_node` | Requested forward motion |
| `/hydrobot/motion_status` | `std_msgs/String` | `desk_patrol_node` | CLI, hydration controller | Gate state |
| `/hydrobot/safe_cmd_vel` | `geometry_msgs/Twist` | `desk_patrol_node` | Gazebo `DiffDrive` (via bridge) | Wheel velocity commands |
| `/cliff_front` | `sensor_msgs/LaserScan` | Gazebo `cliff_lidar` | `desk_patrol_node` | 5-ray downward cliff detection |
| `/front_scan` | `sensor_msgs/LaserScan` | Gazebo `front_lidar` | `desk_patrol_node` | Low forward scan for laptop/mug/book |
| `/bottle_weight_grams` | `std_msgs/Float32` | PyQt6 UI / CLI test | `hydration_study_node` | Simulated bottle load-cell reading |
| `/hydrobot/stable_weight_grams` | `std_msgs/Float32` | `hydration_study_node` | PyQt6 UI | Confirmed gross weight or zero while lifted |
| `/hydrobot/trigger_nudge` | `std_msgs/Bool` | `hydration_study_node` | `robot_display_node` | Dashboard alert only |
| `/hydrobot/snooze` | `std_msgs/Bool` | Dashboard | Hydration controller | Postpone the active reminder |
| `/hydrobot/reminder_state` | `std_msgs/String` | Hydration controller | Dashboard | IDLE, WAIT, APPROACH or STOP |
| `/hydrobot/display_alert` | `std_msgs/String` | `hydration_study_node` | `robot_display_node`, `speech_io_node` | Hydration & study break alerts |
| `/hydrobot/hydration_log` | `std_msgs/String` | `hydration_study_node` | `robot_display_node` | Sip volume & remaining water log |
| `/hydrobot/daily_summary` | `std_msgs/String` | Hydration controller | Dashboard | Daily totals, countdown and quiet status |
| `/hydrobot/dashboard` | `std_msgs/String` | Hydration controller | Dashboard | JSON snapshot of weekly intake, sip count, timer and quiet mode |
| `/hydrobot/user_question` | `std_msgs/String` | `robot_display_node`, `speech_io_node` | `ai_study_qa_node`, `robot_display_node` | Study question input |
| `/hydrobot/ai_answer` | `std_msgs/String` | `ai_study_qa_node` | `robot_display_node`, `speech_io_node` | Groq LLM answer |
| `/hydrobot/ai_status` | `std_msgs/String` | `ai_study_qa_node` | `robot_display_node` | `IDLE` / `THINKING` / `ERROR` |
| `/hydrobot/mic_trigger` | `std_msgs/Bool` | `robot_display_node` | `speech_io_node` | Triggers 5s microphone recording |
