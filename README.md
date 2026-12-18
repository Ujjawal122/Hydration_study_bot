# HydroBot (`hydration_bot_ws`)

HydroBot is a ROS 2 + Gazebo Sim desktop companion robot designed to patrol a study desk safely (avoiding table edges and desk clutter like a laptop, notebook, and coffee mug), remind you to stay hydrated and take Pomodoro study breaks, and answer study questions via the **Groq API** with a **PyQt6** screen dashboard.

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
    │   └── study_desk.sdf                  # Study table (top z=0.75m), laptop, notebook, coffee mug
    └── scripts/
        ├── desk_patrol_node.py             # Cliff recovery, obstacle avoidance, & hydration nudge motion
        ├── hydration_study_node.py         # Pomodoro & water intake state machine
        ├── ai_study_qa_node.py             # Groq Chat Completions Q&A node
        ├── speech_io_node.py               # Optional Whisper STT & TTS playback node
        └── robot_display_node.py           # PyQt6 robot face, hydration controls, & AI chat dashboard
```

---

## Setup & Build

### 1. Configure your Groq API Key
Create or edit `.env` in the workspace root (`/home/ujjaw/hydration_bot_ws/.env`):

```env
GROQ_API_KEY=gsk_your_actual_groq_api_key_here
```

> `.env` is listed in `.gitignore` so your API key is not committed to Git.

### 2. Build the Workspace
```bash
cd /home/ujjaw/hydration_bot_ws
colcon build --symlink-install
source install/setup.bash
```

*(Optional for voice I/O: install `sounddevice`, `numpy`, and `pyttsx3` or `espeak-ng` if you want microphone recording and spoken answers.)*

---

## Running the Project

### Full Simulation + AI + PyQt6 Dashboard
```bash
source /home/ujjaw/hydration_bot_ws/install/setup.bash
ros2 launch hydro_bot_sim sim.launch.py
```

To run headless without the PyQt6 dashboard:
```bash
ros2 launch hydro_bot_sim sim.launch.py enable_display:=false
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
| `/cmd_vel` | `geometry_msgs/Twist` | `desk_patrol_node` | Gazebo `DiffDrive` (via bridge) | Wheel velocity commands |
| `/cliff_front` | `sensor_msgs/LaserScan` | Gazebo `cliff_lidar` | `desk_patrol_node` | 5-ray downward cliff detection |
| `/front_scan` | `sensor_msgs/LaserScan` | Gazebo `front_lidar` | `desk_patrol_node` | Low forward scan for laptop/mug/book |
| `/bottle_weight_grams` | `std_msgs/Float32` | PyQt6 UI / CLI test | `hydration_study_node` | Simulated bottle load-cell reading |
| `/hydrobot/trigger_nudge` | `std_msgs/Bool` | `hydration_study_node` | `desk_patrol_node`, `robot_display_node` | Triggers desk nudge & alert face |
| `/hydrobot/display_alert` | `std_msgs/String` | `hydration_study_node` | `robot_display_node`, `speech_io_node` | Hydration & study break alerts |
| `/hydrobot/hydration_log` | `std_msgs/String` | `hydration_study_node` | `robot_display_node` | Sip volume & remaining water log |
| `/hydrobot/user_question` | `std_msgs/String` | `robot_display_node`, `speech_io_node` | `ai_study_qa_node`, `robot_display_node` | Study question input |
| `/hydrobot/ai_answer` | `std_msgs/String` | `ai_study_qa_node` | `robot_display_node`, `speech_io_node` | Groq LLM answer |
| `/hydrobot/ai_status` | `std_msgs/String` | `ai_study_qa_node` | `robot_display_node` | `IDLE` / `THINKING` / `ERROR` |
| `/hydrobot/mic_trigger` | `std_msgs/Bool` | `robot_display_node` | `speech_io_node` | Triggers 5s microphone recording |
