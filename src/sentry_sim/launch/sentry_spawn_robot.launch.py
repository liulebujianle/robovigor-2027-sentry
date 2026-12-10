# -*- coding: utf-8 -*-
"""生成 Gazebo 仿真哨兵机器人，发布 URDF 描述与里程计的静态父坐标系。"""
from pathlib import Path
import xml.etree.ElementTree as ET
import xacro
import yaml

from ament_index_python.packages import get_package_prefix, get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def _spawn(context):
    sim_share = Path(get_package_share_directory("sentry_sim"))
    desc_share = Path(get_package_share_directory("sentry_description"))
    model_file = sim_share / "urdf" / "sentry_sim.urdf.xacro"
    config = yaml.safe_load((sim_share / "config" / "sentry_simulation.yaml").read_text(encoding="utf-8"))

    standalone = LaunchConfiguration("standalone_navigation").perform(context) == "true"
    robot = ET.fromstring(xacro.process_file(
        str(model_file), mappings={"standalone_navigation": str(standalone).lower()}
    ).toxml())
    for mesh in robot.findall(".//mesh"):
        uri = mesh.get("filename")
        package, relative = uri.removeprefix("package://").split("/", 1)
        path = Path(get_package_share_directory(package)) / relative
        if not path.is_file():
            raise FileNotFoundError(f"Missing robot mesh: {path}")
        mesh.set("filename", path.as_uri())
    for plugin in robot.findall(".//plugin"):
        if plugin.get("filename") in ("libsentry_gimbal_stabilizer.so", "libsentry_omni_drive.so"):
            library = Path(get_package_prefix("sentry_sim")) / "lib" / plugin.get("filename")
            if not library.is_file():
                raise FileNotFoundError(f"Build sentry_sim before launch: {library}")
            plugin.set("filename", str(library))
    description = ET.tostring(robot, encoding="unicode")

    odom_parent = "world" if standalone else "map"
    return [
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(str(desc_share / "launch" / "sentry_description.launch.py")),
            launch_arguments={
                "robot_description": description,
                "use_sim_time": "true",
                "rviz": "false",
                "preview_joints": "false",
            }.items(),
        ),
        # 独立仿真导航由 AMCL 或 SLAM 发布 map -> world。
        Node(
            package="tf2_ros",
            executable="static_transform_publisher",
            name="sim_odom_parent_tf",
            arguments=["--frame-id", odom_parent, "--child-frame-id", "odom", "--x", "0", "--y", "0", "--z", "0"],
            output="screen",
        ),
        Node(
            package="gazebo_ros",
            executable="spawn_entity.py",
            output="screen",
            arguments=[
                "-entity",
                config["entity"],
                "-topic",
                "/sentry_description/robot_description_physics",
                "-x",
                LaunchConfiguration("x"),
                "-y",
                LaunchConfiguration("y"),
                "-z",
                LaunchConfiguration("z"),
                "-timeout",
                "120.0",
            ],
        ),
    ]


def generate_launch_description() -> LaunchDescription:
    sim_share = Path(get_package_share_directory("sentry_sim"))
    config = yaml.safe_load((sim_share / "config/sentry_simulation.yaml").read_text(encoding="utf-8"))
    return LaunchDescription([
        DeclareLaunchArgument("standalone_navigation", default_value="false", choices=["true", "false"]),
        *[DeclareLaunchArgument(axis, default_value=str(value)) for axis, value in config["spawn"].items()],
        OpaqueFunction(function=_spawn),
    ])
