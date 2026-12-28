import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import IfElseSubstitution, LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    # AI and speech load their own credentials only when enabled.
    options = [
        ('room', 'false', 'Use the floor world and chair waypoint instead of the desk'),
        ('gui', 'true', 'Show the Gazebo window'),
        ('enable_display', 'true', 'Show the PyQt dashboard'),
        ('enable_approach', 'false', 'Allow one approach after an ignored reminder'),
        ('enable_ai', 'false', 'Enable Groq study answers'),
        ('enable_voice', 'false', 'Enable microphone and spoken alerts'),
    ]
    arguments = [
        DeclareLaunchArgument(name, default_value=default, choices=['true', 'false'],
                              description=description)
        for name, default, description in options
    ]
    arguments.extend([
        DeclareLaunchArgument('schedule_file', default_value='',
                              description='Optional JSON file with local daily alarms'),
        DeclareLaunchArgument('history_db', default_value='~/.local/share/hydrobot/history.sqlite3',
                              description='SQLite path or :memory: for temporary runs'),
        DeclareLaunchArgument('break_duration_sec', default_value='300',
                              description='Break duration in positive simulation seconds'),
        DeclareLaunchArgument('reminder_wait_sec', default_value='30',
                              description='Seconds to wait before escalating once'),
        DeclareLaunchArgument('snooze_sec', default_value='300',
                              description='Seconds until the next snoozed reminder'),
        DeclareLaunchArgument('study_duration_sec', default_value='1500',
                              description='Study period in positive simulation seconds'),
        DeclareLaunchArgument('hydration_interval_sec', default_value='1800',
                              description='Reminder interval in positive simulation seconds'),
    ])
    server_flags = IfElseSubstitution(LaunchConfiguration('gui'), '', '-s ')
    pkg_share = get_package_share_directory('hydro_bot_sim')
    pkg_ros_gz_sim = get_package_share_directory('ros_gz_sim')

    room = LaunchConfiguration('room')
    world_file = IfElseSubstitution(
        room, os.path.join(pkg_share, 'worlds', 'study_room.sdf'),
        os.path.join(pkg_share, 'worlds', 'study_desk.sdf'))
    urdf_file = os.path.join(pkg_share, 'urdf', 'hydo_bot.urdf')

    with open(urdf_file, 'r', encoding='utf-8') as f:
        robot_description = f.read()

    # Launch Gazebo Sim with the selected world
    gz_sim = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_ros_gz_sim, 'launch', 'gz_sim.launch.py')
        ),
        launch_arguments={'gz_args': ['-r ', server_flags, world_file]}.items(),
    )

    # Publish robot TF tree from URDF
    robot_state_publisher = Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        output='screen',
        parameters=[{
            'robot_description': robot_description,
            'use_sim_time': True,
        }],
    )

    # Align the floor spawn with the odometry origin.
    spawn_robot = Node(
        package='ros_gz_sim',
        executable='create',
        output='screen',
        arguments=[
            '-name', 'hydro_bot',
            '-topic', 'robot_description',
            '-x', '0.0',
            '-y', IfElseSubstitution(room, '0.0', '-0.05'),
            '-z', IfElseSubstitution(room, '0.002', '0.752'),
        ],
    )

    # Bridge Gazebo topics to ROS 2
    gz_bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        remappings=[('/cmd_vel', '/hydrobot/safe_cmd_vel')],
        output='screen',
        arguments=[
            '/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist',
            '/odom@nav_msgs/msg/Odometry[gz.msgs.Odometry',
            '/tf@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V',
            '/joint_states@sensor_msgs/msg/JointState[gz.msgs.Model',
            '/cliff_front@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan',
            '/front_scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan',
            '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock',
        ],
    )

    # Always gate drive commands before they reach Gazebo
    desk_patrol_node = Node(
        package='hydro_bot_sim',
        executable='desk_patrol_node.py',
        output='screen',
        parameters=[{'use_sim_time': True, 'room': ParameterValue(room, value_type=bool)}],
    )

    # Hydration & study Pomodoro state machine
    hydration_study_node = Node(
        package='hydro_bot_sim',
        executable='hydration_study_node.py',
        output='screen',
        parameters=[{
            'use_sim_time': True,
            'room': ParameterValue(room, value_type=bool),
            'enable_approach': ParameterValue(
                LaunchConfiguration('enable_approach'), value_type=bool),
            'schedule_file': ParameterValue(LaunchConfiguration('schedule_file'), value_type=str),
            'history_db': ParameterValue(LaunchConfiguration('history_db'), value_type=str),
            'break_duration_sec': ParameterValue(
                LaunchConfiguration('break_duration_sec'), value_type=int),
            'reminder_wait_sec': ParameterValue(
                LaunchConfiguration('reminder_wait_sec'), value_type=int),
            'snooze_sec': ParameterValue(LaunchConfiguration('snooze_sec'), value_type=int),
            'study_duration_sec': ParameterValue(
                LaunchConfiguration('study_duration_sec'), value_type=int),
            'hydration_interval_sec': ParameterValue(
                LaunchConfiguration('hydration_interval_sec'), value_type=int),
        }],
    )

    # AI Study Q&A node (Groq API)
    ai_study_qa_node = Node(
        package='hydro_bot_sim',
        executable='ai_study_qa_node.py',
        condition=IfCondition(LaunchConfiguration('enable_ai')),
        output='screen',
        parameters=[{'use_sim_time': True}],
    )

    # Speech-to-Text / Text-to-Speech node
    speech_io_node = Node(
        package='hydro_bot_sim',
        executable='speech_io_node.py',
        condition=IfCondition(LaunchConfiguration('enable_voice')),
        output='screen',
        parameters=[{'use_sim_time': True}],
    )

    # PyQt6 Robot Screen Dashboard
    robot_display_node = Node(
        package='hydro_bot_sim',
        executable='robot_display_node.py',
        output='screen',
        condition=IfCondition(LaunchConfiguration('enable_display')),
        parameters=[{'use_sim_time': True}],
    )

    return LaunchDescription([
        *arguments,
        gz_sim,
        robot_state_publisher,
        spawn_robot,
        gz_bridge,
        desk_patrol_node,
        hydration_study_node,
        ai_study_qa_node,
        speech_io_node,
        robot_display_node,
    ])
