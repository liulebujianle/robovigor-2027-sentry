# -*- coding: utf-8 -*-
"""
================================================================================
模块职责：队员 PC 一键联合仿真总入口 (sim_nav_decision.launch.py)
启动全链路：
  1. Gazebo 2027 RMUL 3V3 赛场 + 全向轮双雷达仿真哨兵 (sentry_sim)
  2. 双雷达点云融合 + 360° /scan 切片 (sentry_perception)
  3. RMUL 2027 Keepout 禁区掩码 + A* + MPPI(Omni) + twist_mux (sentry_navigation)
  4. 10Hz py_trees 5 分支全自主行为树 (sentry_decision)
提示：在另一终端运行 `ros2 run sentry_sim mock_referee_panel.py` 即可交互测试开赛、扣血、虚弱回泉水刷卡！
================================================================================
"""
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description() -> LaunchDescription:
    sim_share = Path(get_package_share_directory("sentry_sim"))
    perc_share = Path(get_package_share_directory("sentry_perception"))
    nav_share = Path(get_package_share_directory("sentry_navigation"))
    dec_share = Path(get_package_share_directory("sentry_decision"))

    return LaunchDescription(
        [
            DeclareLaunchArgument("robot_color", default_value="red"),
            DeclareLaunchArgument("gui", default_value="true"),
            DeclareLaunchArgument("rviz", default_value="true"),
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(str(sim_share / "launch" / "sentry_sim.launch.py")),
                launch_arguments={
                    "gui": LaunchConfiguration("gui"),
                    "rviz": LaunchConfiguration("rviz"),
                }.items(),
            ),
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(str(perc_share / "launch" / "perception.launch.py")),
                launch_arguments={"use_sim_time": "true", "enable_scan": "true"}.items(),
            ),
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(str(nav_share / "launch" / "navigation.launch.py")),
                launch_arguments={
                    "use_sim_time": "true",
                    "robot_color": LaunchConfiguration("robot_color"),
                }.items(),
            ),
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(str(dec_share / "launch" / "decision.launch.py")),
                launch_arguments={
                    "use_sim_time": "true",
                    "robot_color": LaunchConfiguration("robot_color"),
                }.items(),
            ),
        ]
    )
