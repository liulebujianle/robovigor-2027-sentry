"""Run the Gazebo and Nav2 standalone navigation demo in one launch."""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    bringup = Path(get_package_share_directory('sentry_bringup'))
    navigation = Path(get_package_share_directory('sentry_navigation'))
    return LaunchDescription([
        DeclareLaunchArgument('gui', default_value='true'),
        DeclareLaunchArgument('rviz', default_value='true'),
        GroupAction([
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(str(bringup / 'launch/sentry_slam.launch.py')),
                launch_arguments={
                    'gui': LaunchConfiguration('gui'),
                    'rviz': 'false',
                    'slam': 'false',
                    'keyboard': 'false',
                }.items(),
            ),
        ]),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(str(navigation / 'launch/sentry_navigation.launch.py')),
            launch_arguments={'rviz': LaunchConfiguration('rviz')}.items(),
        ),
    ])
