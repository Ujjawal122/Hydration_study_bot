import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def _load_dotenv():
    """Load key=value pairs from workspace .env into os.environ if not already set."""
    pkg_share = get_package_share_directory('hydro_bot_sim')
    candidates = [
        os.path.join(os.getcwd(), '.env'),
        os.path.abspath(os.path.join(pkg_share, '..', '..', '..', '..', '.env')),
    ]
    for env_path in candidates:
        if os.path.isfile(env_path):
            with open(env_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#') or '=' not in line:
                        continue
                    key, val = line.split('=', 1)
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    if key and val and key not in os.environ:
                        os.environ[key] = val
            break


def generate_launch_description():
    _load_dotenv()
    pkg_share = get_package_share_directory('hydro_bot_sim')
    pkg_ros_gz_sim = get_package_share_directory('ros_gz_sim')

    world_file = os.path.join(pkg_share, 'worlds', 'study_desk.sdf')
    urdf_file = os.path.join(pkg_share, 'urdf', 'hydo_bot.urdf')

    with open(urdf_file, 'r', encoding='utf-8') as f:
        robot_description = f.read()

    # Launch Gazebo Sim with the study desk world
    gz_sim = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_ros_gz_sim, 'launch', 'gz_sim.launch.py')
        ),
        launch_arguments={'gz_args': f'-r {world_file}'}.items(),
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

    # Spawn hydro_bot on top of the study table (tabletop surface is at z = 0.75 m)
    spawn_robot = Node(
        package='ros_gz_sim',
        executable='create',
        output='screen',
        arguments=[
            '-name', 'hydro_bot',
            '-topic', 'robot_description',
            '-x', '0.0',
            '-y', '-0.05',
            '-z', '0.752',
        ],
    )

    # Bridge Gazebo topics to ROS 2
    gz_bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        output='screen',
        arguments=[
            '/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist',
            '/odom@nav_msgs/msg/Odometry[gz.msgs.Odometry',
            '/tf@tf2_msgs/msg/TFMessage[gz.msgs.TFMessage',
            '/joint_states@sensor_msgs/msg/JointState[gz.msgs.Model',
            '/cliff_front@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan',
            '/front_scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan',
            '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock',
        ],
    )

    # Desk safety & patrol controller
    desk_patrol_node = Node(
        package='hydro_bot_sim',
        executable='desk_patrol_node.py',
        output='screen',
        parameters=[{'use_sim_time': True}],
    )

    # Hydration & study Pomodoro state machine
    hydration_study_node = Node(
        package='hydro_bot_sim',
        executable='hydration_study_node.py',
        output='screen',
        parameters=[{'use_sim_time': True}],
    )

    enable_display = LaunchConfiguration('enable_display')
    declare_enable_display = DeclareLaunchArgument(
        'enable_display',
        default_value='true',
        description='Launch the PyQt6 robot display dashboard',
    )

    # AI Study Q&A node (Groq API)
    ai_study_qa_node = Node(
        package='hydro_bot_sim',
        executable='ai_study_qa_node.py',
        output='screen',
        parameters=[{'use_sim_time': True}],
    )

    # Speech-to-Text / Text-to-Speech node
    speech_io_node = Node(
        package='hydro_bot_sim',
        executable='speech_io_node.py',
        output='screen',
        parameters=[{'use_sim_time': True}],
    )

    # PyQt6 Robot Screen Dashboard
    robot_display_node = Node(
        package='hydro_bot_sim',
        executable='robot_display_node.py',
        output='screen',
        condition=IfCondition(enable_display),
        parameters=[{'use_sim_time': True}],
    )

    return LaunchDescription([
        declare_enable_display,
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
