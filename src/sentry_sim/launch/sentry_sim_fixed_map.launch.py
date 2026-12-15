"""Standalone Gazebo diagnostic for the RMUL map aligned to world.

Use only with the bundled world and WorldPose odometry. No AMCL or SLAM.
Never run alongside sentry_sim_navigation.launch.py.
"""
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node, SetRemap


def generate_launch_description():
    bringup = Path(get_package_share_directory('sentry_bringup'))
    nav = Path(get_package_share_directory('sentry_navigation'))
    nav2 = Path(get_package_share_directory('nav2_bringup'))
    params = str(nav / 'config/nav2_params.yaml')
    map_file = str(nav / 'maps/rmul_2027/occupancy/rmul_2027_map.yaml')
    clock = {'use_sim_time': True}
    fusion = Path(get_package_share_directory('sentry_perception')) / 'config/sim_dual_scan.yaml'
    return LaunchDescription([
        DeclareLaunchArgument('gui', default_value='true'),
        DeclareLaunchArgument('rviz', default_value='true'),
        GroupAction([
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(str(bringup / 'launch/sentry_slam.launch.py')),
                launch_arguments={
                    'gui': LaunchConfiguration('gui'), 'rviz': 'false',
                    'slam': 'false', 'keyboard': 'false',
                }.items()),
        ]),
        # Standalone spawn already publishes identity world -> odom.
        # The map YAML origin locates pixel (0,0) and is NOT this transform.
        Node(package='tf2_ros', executable='static_transform_publisher',
             name='sim_map_world', parameters=[clock],
             arguments=['--frame-id', 'map', '--child-frame-id', 'world',
                        '--x', '0', '--y', '0', '--z', '0',
                        '--roll', '0', '--pitch', '0', '--yaw', '0']),
        Node(package='nav2_map_server', executable='map_server', name='map_server',
             output='screen', parameters=[clock, {'yaml_filename': map_file}]),
        Node(package='nav2_lifecycle_manager', executable='lifecycle_manager',
             name='lifecycle_manager_localization', output='screen',
             parameters=[clock, {'autostart': True, 'node_names': ['map_server']}]),
        Node(package='sentry_perception', executable='sim_dual_scan', name='sim_dual_scan',
             parameters=[str(fusion), {'use_sim_time': True, 'expect_fixed_world': True}], output='screen'),
        GroupAction([
            SetRemap(src='cmd_vel_smoothed', dst='/sim_nav/request'),
            SetRemap(src='behavior_server:cmd_vel', dst='/sim_nav/request'),
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(str(nav2 / 'launch/navigation_launch.py')),
                launch_arguments={
                    'use_sim_time': 'true', 'autostart': 'true',
                    'params_file': params, 'use_composition': 'False',
                }.items()),
        ]),
        Node(package='sentry_navigation', executable='sim_guard', name='sim_guard',
             parameters=[params, clock], output='screen'),
        Node(package='rviz2', executable='rviz2', parameters=[clock],
             arguments=['-d', str(nav2 / 'rviz/nav2_default_view.rviz')],
             condition=IfCondition(LaunchConfiguration('rviz')), output='screen'),
    ])

