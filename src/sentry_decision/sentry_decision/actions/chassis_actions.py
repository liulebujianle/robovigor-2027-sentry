# -*- coding: utf-8 -*-
"""
================================================================================
模块职责：底盘小陀螺档位控制与 42mm 巨炮受击横向紧急规避动作节点 (chassis_actions.py)
运行平台：Nano-B (192.168.10.2) / PC 仿真与单元测试
小陀螺档位定义（经 /chassis/spin_gear_cmd 与 travel_spin，最终落到 0x0402 协议）：
  - 0 : 关闭小陀螺（未开赛 / 战亡 / 补给区静止回血）
  - 1 : 低速移动小陀螺（赶路抢点 / 虚弱回泉水途中防白挨打）
  - 2 : 高速变速防反瞄小陀螺（中央控制区驻守 / 遭攻击反打）
================================================================================
"""
import math

from py_trees.behaviour import Behaviour
from py_trees.common import Status

from sentry_decision.blackboard import SentryBlackboard


class SetChassisMotionAction(Behaviour):
    """设定底盘小陀螺档位（自动结合底盘 60J 缓冲能量防超功率断电 5 秒）。"""

    def __init__(self, bb: SentryBlackboard, spin_gear: int, name: str = "SetChassisSpin") -> None:
        super().__init__(name)
        self.bb = bb
        self.spin_gear = int(spin_gear)

    def update(self) -> Status:
        gear = self.spin_gear
        # 2027 规则缓冲能量 60J：若缓冲跌破 20J，自动降档防止底盘断电 5 秒！
        if gear > 1 and self.bb.chassis_buffer_energy_j < 20.0:
            gear = 1
        elif gear > 0 and self.bb.chassis_buffer_energy_j < 10.0:
            gear = 0
        self.bb.spin_gear = gear
        self.feedback_message = f"spin_gear={gear} (buf={self.bb.chassis_buffer_energy_j:.1f}J)"
        return Status.SUCCESS


class TacticalEvade42mmAction(Behaviour):
    """
    遭敌方 1 号重装 42mm 炮弹命中（单发 200 血！）后的 1.0 秒紧急横向机动规避：
    通过 /cmd_vel_tactical (优先级 50 > Nav2 10) 垂直于受击方向瞬时横移撤离炮线，并切高速陀螺。
    """

    def __init__(self, bb: SentryBlackboard, name: str = "TacticalEvade42mm") -> None:
        super().__init__(name)
        self.bb = bb

    def update(self) -> Status:
        dt_hurt = self.bb.now_sec - self.bb.last_hurt_sec
        self.bb.referee_halt = False
        self.bb.spin_gear = 2 if self.bb.chassis_buffer_energy_j >= 20.0 else 1

        if self.bb.last_hurt_type == 2 and 0.0 <= dt_hurt <= self.bb.evade_42mm_duration_sec:
            # 垂直于来袭方向横移
            hurt_yaw = self.bb.hurt_world_yaw_rad()
            evade_dir = hurt_yaw + 0.5 * math.pi
            speed = self.bb.evade_lateral_speed_mps
            self.bb.tactical_vx = speed * math.cos(evade_dir)
            self.bb.tactical_vy = speed * math.sin(evade_dir)
            self.feedback_message = f"42mm EVADE vx={self.bb.tactical_vx:.2f}, vy={self.bb.tactical_vy:.2f}"
        else:
            self.bb.tactical_vx = 0.0
            self.bb.tactical_vy = 0.0
            self.feedback_message = "17mm counter-spin hold"
        return Status.SUCCESS
