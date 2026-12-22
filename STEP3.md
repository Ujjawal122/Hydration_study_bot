# Step 3 — Turn a weight stream into a sip event

A scale measures mass. HydroBot infers a drink from the difference between two stable weights across a confirmed lift. It assumes the same bottle returns and each gram lost represents about one millilitre of water. Spills and pouring look like drinking to a scale.

## Follow the data

| ROS topic | Type | Role |
|---|---|---|
| /bottle_weight_grams | std_msgs/msg/Float32 | Raw samples from the dashboard or replay tool |
| /hydrobot/stable_weight_grams | std_msgs/msg/Float32 | Confirmed gross weight, or 0 for a lifted bottle |
| /hydrobot/hydration_log | std_msgs/msg/String | One event for each qualifying sip |
| /hydrobot/trigger_nudge | std_msgs/msg/Bool | False cancels the reminder on a qualifying sip |

The dashboard publishes at 10 Hz using a Qt timer. Its buttons wait for confirmation from the hydration node, so a quick second click cannot skip the lift. Use one weight publisher at a time. A standalone display without the hydration node cannot confirm scale changes.

Read BottleScale.read in [hydration_study_node.py](src/hydro_bot_sim/scripts/hydration_study_node.py). The ROS callback passes each sample and its monotonic arrival time into this Python class. Keeping the filter independent of the ROS graph makes noisy inputs easy to reproduce.

1. Reject invalid values and clear the sample window after a gap over 0.5 seconds. The previous confirmed baseline survives a gap.
2. Keep the latest three consecutive readings. Accept their median only when the highest and lowest differ by at most 4 g. At 10 Hz the first and third readings span about 0.2 seconds. This debounces a brief zero and filters small fluctuations.
3. Stable readings from 0 to below 100 g mean lifted. Preserve the last bottle weight. The simulated bottle weighs 200 g empty and 750 g full. Allow 4 g of measurement error at either end and clamp the accepted weight to those limits. Ignore intermediate partial contact.
4. A stable bottle establishes the baseline, even on a partially full startup. A change on the stand updates the reference without logging consumption. This fixes the missed sip after refilling.
5. On return, a loss of at least 20 g logs one sip, resets the hydration timer and cancels the nudge. Clear the lift flag immediately so repeated messages cannot count it twice. Smaller losses are ignored.

## Replay without Gazebo, AI or the dashboard

From the workspace root, build once.

```bash
source /opt/ros/lyrical/setup.bash
colcon build --symlink-install --packages-select hydro_bot_sim
```

In terminal 1, start a standalone hydration node on a separate ROS domain.

```bash
cd ~/hydration_bot_ws
source install/setup.bash
export ROS_DOMAIN_ID=91
ros2 run hydro_bot_sim hydration_study_node.py
```

In terminal 2, run the deterministic tests and the live publisher.

```bash
cd ~/hydration_bot_ws
source install/setup.bash
export ROS_DOMAIN_ID=91
python3 tools/test_scale.py
python3 tools/mock_weight.py
```

The replay sends multiple messages at each load. It checks confirmed weights, log contents and nudge cancellations, including a brief false lift and a noisy return. Both terminals must share the same ROS domain to discover one another.

| Confirmed sequence in grams | Expected result |
|---|---|
| 750 → 0 → 700 | Log 50 mL, 500 mL left |
| 700 → 750 | Refill, no sip |
| 750 → 0 → 700 | Log another 50 mL, 500 mL left |

The test sums to 100 mL consumed. A persistent daily total belongs to Step 6. Stop the standalone node with Ctrl+C before launching the dashboard in the same domain.

## Try the dashboard

Run `ros2 launch hydro_bot_sim sim.launch.py gui:=false` from a sourced workspace. Wait for the stable 750 g reading. Click **Lift Bottle**, **Place After Sip**, **Refill**, **Lift Bottle**, **Place After Sip**. Watch the events in another sourced terminal using `ros2 topic echo /hydrobot/hydration_log`. Start the listener before the first sip because these events are transient.

For an experiment, compare `ros2 topic hz /bottle_weight_grams` with `ros2 topic echo /hydrobot/stable_weight_grams`. During a transition the raw stream continues while the filtered stream pauses until three readings agree. The dashboard and filter use real elapsed time even when Gazebo is paused. Study and hydration timers still use simulation time in the launch file.
