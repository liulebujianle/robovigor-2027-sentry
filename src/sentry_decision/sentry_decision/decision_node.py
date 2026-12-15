#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
模块职责：2027 RMUL 3V3 哨兵行为树 10Hz 运行主节点 (decision_node.py)
运行平台：Nano-B (192.168.10.2) / PC 联合仿真
订阅话题：
  - /referee/state  (rv_interfaces/msg/RefereeState) : 裁判系统全状态
  - /autoaim/target (rv_interfaces/msg/ArmorTarget)  : Nano-A 跨网线敌情状态
  - /odom           (nav_msgs/msg/Odometry)          : 哨兵当前位姿 (或优先查 TF map->base_footprint)
发布话题 / Action 调用：
  - /decision/vision_ctrl  (rv_interfaces/msg/SentryVisionCtrl) : 跨网线控制 Nano-A 禁火/扫描/转头/限频
  - /chassis/spin_gear_cmd (std_msgs/msg/UInt8)                 : 小陀螺档位意图 (0/1/2)，经 travel_spin 后才是 /chassis/spin_gear
  - /cmd_vel_referee_halt  (geometry_msgs/msg/Twist)            : 最高优先级 100 裁判禁动零速锁
  - /cmd_vel_tactical      (geometry_msgs/msg/Twist)            : 优先级 50 战术规避速度 (42mm 受击横移)
  - /navigate_to_pose      (nav2_msgs/action/NavigateToPose)    : 向 Nav2 下发/取消平地目标点
================================================================================
"""
import math
from pathlib import Path
from typing import Optional, Tuple
import yaml

from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import PoseStamped, Twist
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import Odometry
import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from std_msgs.msg import UInt8

import py_trees

from rv_interfaces.msg import ArmorTarget, RefereeState, SentryVisionCtrl
from sentry_decision.blackboard import SentryBlackboard
from sentry_decision.trees.rmul_3v3_tree import build_rmul_3v3_behavior_tree


class SentryDecisionNode(Node):
    """10Hz Tick 运行 2027 哨兵 py_trees 行为树并桥接 Nav2 与跨板视觉管控的 ROS 2 主节点。"""

    def __init__(self) -> None:
        super().__init__("decision_node")

        default_yaml = str(
            Path(get_package_share_directory("sentry_decision")) / "config" / "strategy_rmul2027.yaml"
        )
        self.declare_parameter("strategy_yaml", default_yaml)
        self.declare_parameter("robot_color", "red")
        self.declare_parameter("tick_hz", 10.0)

        strategy_path = Path(str(self.get_parameter("strategy_yaml").value))
        robot_color = str(self.get_parameter("robot_color").value).lower()
        tick_hz = float(self.get_parameter("tick_hz").value)

        self.bb = SentryBlackboard()
        if strategy_path.is_file():
            self._strategy_cfg = yaml.safe_load(strategy_path.read_text(encoding="utf-8")) or {}
            self.bb.load_strategy_dict(self._strategy_cfg, color_override=robot_color)
        else:
            self._strategy_cfg = {}

        self.tree = build_rmul_3v3_behavior_tree(self.bb)
        self._last_branch = ""
        self._active_goal_xy: Optional[Tuple[float, float]] = None
        self._active_goal_handle = None

        # 订阅
        self.create_subscription(RefereeState, "/referee/state", self._on_referee, 10)
        self.create_subscription(ArmorTarget, "/autoaim/target", self._on_target, 10)
        self.create_subscription(Odometry, "/odom", self._on_odom, 10)

        # 发布与 Nav2 Action Client
        self._vision_pub = self.create_publisher(SentryVisionCtrl, "/decision/vision_ctrl", 10)
        # 发布的是"意图"，实际档位由 sentry_navigation/travel_spin 决定：
        #   在动 → 透传；停稳/到点 → 0（避免到了点还在转）
        self._spin_pub = self.create_publisher(UInt8, "/chassis/spin_gear_cmd", 10)
        self._halt_pub = self.create_publisher(Twist, "/cmd_vel_referee_halt", 10)
        self._tactical_pub = self.create_publisher(Twist, "/cmd_vel_tactical", 10)
        self._nav_client = ActionClient(self, NavigateToPose, "/navigate_to_pose")

        self.create_timer(1.0 / max(1.0, tick_hz), self._on_tick)
        self.get_logger().info(
            f"SentryDecisionNode started ({tick_hz:.0f}Hz, color={self.bb.robot_color})"
        )

    def _now_sec(self) -> float:
        return self.get_clock().now().nanoseconds * 1e-9

    def _on_referee(self, msg: RefereeState) -> None:
        now = self._now_sec()
        if msg.robot_color in (1, 2):
            new_color = "red" if msg.robot_color == 1 else "blue"
            if new_color != self.bb.robot_color and self._strategy_cfg:
                self.bb.load_strategy_dict(self._strategy_cfg, color_override=new_color)

        self.bb.game_progress = int(msg.game_progress)
        self.bb.stage_remain_time_s = int(msg.stage_remain_time_s)
        self.bb.current_hp = int(msg.current_hp)
        self.bb.max_hp = int(msg.max_hp)
        self.bb.shooter_heat = int(msg.shooter_heat)
        self.bb.shooter_heat_limit = int(msg.shooter_heat_limit)
        self.bb.projectile_allowance_17mm = int(msg.projectile_allowance_17mm)
        self.bb.chassis_buffer_energy_j = float(msg.chassis_buffer_energy_j)
        self.bb.is_weakened = bool(msg.is_weakened)
        self.bb.is_invincible = bool(msg.is_invincible)
        self.bb.shooter_power_on = bool(msg.shooter_power_on)
        self.bb.chassis_power_on = bool(msg.chassis_power_on)
        self.bb.rfid_own_supply_zone = bool(msg.rfid_own_supply_zone)
        self.bb.rfid_central_zone = bool(msg.rfid_central_zone)
        self.bb.central_zone_status = int(msg.central_zone_status)
        self.bb.own_control_score = int(msg.own_control_score)
        self.bb.enemy_control_score = int(msg.enemy_control_score)

        if msg.hurt_detected:
            self.bb.last_hurt_sec = now
            self.bb.last_hurt_armor_id = int(msg.hurt_armor_id)
            self.bb.last_hurt_type = int(msg.hurt_type)

    def _on_target(self, msg: ArmorTarget) -> None:
        self.bb.enemy_locked = bool(msg.locked)
        self.bb.enemy_target_id = int(msg.target_id)
        self.bb.enemy_distance_m = float(msg.distance_m)
        self.bb.enemy_omega_rad_s = float(msg.target_v_yaw_rad_s)

    def _on_odom(self, msg: Odometry) -> None:
        self.bb.pose_x = float(msg.pose.pose.position.x)
        self.bb.pose_y = float(msg.pose.pose.position.y)
        q = msg.pose.pose.orientation
        self.bb.pose_yaw = math.atan2(
            2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        )

    def _on_tick(self) -> None:
        self.bb.now_sec = self._now_sec()
        self.tree.tick()

        if self.bb.active_branch != self._last_branch:
            self._last_branch = self.bb.active_branch
            tree_str = py_trees.display.unicode_tree(self.tree.root, show_status=True)
            self.get_logger().info(f"Branch switched -> [{self.bb.active_branch}]\n{tree_str}")

        self._dispatch_outputs()

    def _dispatch_outputs(self) -> None:
        now_stamp = self.get_clock().now().to_msg()

        # 1. 发布跨板视觉战术控制指令 -> Nano-A
        vc = self.bb.vision_ctrl
        vmsg = SentryVisionCtrl()
        vmsg.header.stamp = now_stamp
        vmsg.force_ceasefire = bool(vc.force_ceasefire)
        vmsg.enable_scan = bool(vc.enable_scan)
        vmsg.scan_center_yaw_rad = float(vc.scan_center_yaw_rad)
        vmsg.scan_amplitude_rad = float(vc.scan_amplitude_rad)
        vmsg.scan_speed_rad_s = float(vc.scan_speed_rad_s)
        vmsg.force_turn_to_hurt = bool(vc.force_turn_to_hurt)
        vmsg.hurt_target_yaw_rad = float(vc.hurt_target_yaw_rad)
        vmsg.max_fire_rate_hz = int(vc.max_fire_rate_hz)
        self._vision_pub.publish(vmsg)

        # 2. 发布底盘小陀螺档位
        spin_msg = UInt8()
        spin_msg.data = int(self.bb.spin_gear)
        self._spin_pub.publish(spin_msg)

        # 3. 裁判禁动零速锁 (twist_mux 优先级 100)
        if self.bb.referee_halt:
            self._halt_pub.publish(Twist())

        # 4. 42mm 战术横向规避速度 (twist_mux 优先级 50)
        if abs(self.bb.tactical_vx) > 1e-3 or abs(self.bb.tactical_vy) > 1e-3:
            tw = Twist()
            tw.linear.x = float(self.bb.tactical_vx)
            tw.linear.y = float(self.bb.tactical_vy)
            self._tactical_pub.publish(tw)

        # 5. Nav2 目标下发与取消
        if self.bb.cancel_nav:
            if self._active_goal_handle is not None:
                try:
                    self._active_goal_handle.cancel_goal_async()
                except Exception:
                    pass
                self._active_goal_handle = None
            self._active_goal_xy = None
        elif self.bb.nav_goal is not None:
            gx, gy, gyaw = self.bb.nav_goal
            need_send = (
                self._active_goal_xy is None
                or math.hypot(gx - self._active_goal_xy[0], gy - self._active_goal_xy[1]) > 0.25
            )
            if need_send and self._nav_client.server_is_ready():
                goal = NavigateToPose.Goal()
                goal.pose = PoseStamped()
                goal.pose.header.stamp = now_stamp
                goal.pose.header.frame_id = "map"
                goal.pose.pose.position.x = gx
                goal.pose.pose.position.y = gy
                goal.pose.pose.orientation.z = math.sin(gyaw * 0.5)
                goal.pose.pose.orientation.w = math.cos(gyaw * 0.5)
                fut = self._nav_client.send_goal_async(goal)
                fut.add_done_callback(self._on_goal_response)
                self._active_goal_xy = (gx, gy)

    def _on_goal_response(self, future) -> None:
        try:
            handle = future.result()
            if handle is not None and handle.accepted:
                self._active_goal_handle = handle
        except Exception:
            pass


def main(args=None) -> None:
    rclpy.init(args=args)
    node = SentryDecisionNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
