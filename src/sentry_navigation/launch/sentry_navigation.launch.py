"""Start static-map AMCL and Nav2 for the standalone Gazebo demo."""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node, SetRemap


def generate_launch_description():
    share = Path(get_package_share_directory('sentry_navigation'))
    nav2 = Path(get_package_share_directory('nav2_bringup'))
    return LaunchDescription([
        DeclareLaunchArgument(
            'map', default_value=str(share / 'maps/rmul_2027/occupancy/rmul_2027_map.yaml')),
        DeclareLaunchArgument('params_file', default_value=str(share / 'config/nav2_params.yaml')),
        DeclareLaunchArgument('rviz', default_value='true'),
        GroupAction([
            # Leave the controller and velocity smoother connected on cmd_vel_nav.
            SetRemap(src='cmd_vel_smoothed', dst='/sentry_sim/cmd_vel'),
            SetRemap(src='behavior_server:cmd_vel', dst='/sentry_sim/cmd_vel'),
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(str(nav2 / 'launch/bringup_launch.py')),
                launch_arguments={
                    'map': LaunchConfiguration('map'),
                    'params_file': LaunchConfiguration('params_file'),
                    'use_sim_time': 'true',
                    'slam': 'False',
                    'use_composition': 'False',
                }.items(),
            ),
        ]),
        Node(
            package='rviz2',
            executable='rviz2',
            parameters=[{'use_sim_time': True}],
            arguments=['-d', str(nav2 / 'rviz/nav2_default_view.rviz')],
            condition=IfCondition(LaunchConfiguration('rviz')),
            output='screen',
        ),
    ])
