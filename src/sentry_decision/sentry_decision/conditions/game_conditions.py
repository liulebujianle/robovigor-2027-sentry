# -*- coding: utf-8 -*-
"""
================================================================================
模块职责：2027 RMUL 3V3 哨兵行为树全部条件叶节点 (game_conditions.py)
运行平台：Nano-B / PC 仿真与单元测试
涵盖 4 个核心抢占条件：
  1. IsGameNotActiveOrDead   : 比赛未处于 IN_MATCH (4) 或 血量 == 0 (战亡读条)
  2. IsRevivedWeakened       : 2027 新规复活“虚弱状态” (is_weakened=True，或刚复活处于补给解虚弱回血期)
  3. IsLowHPNeedsHeal        : 血量 < 120 HP 触发滞回撤退，直至在补给区回血 >= 385 HP 方解除
  4. IsUnderAttackAndUnlocked: 近 3.5s 内有装甲板受击反馈且当前无视觉锁敌（或遭 42mm 重装巨炮命中）
================================================================================
"""
from py_trees.behaviour import Behaviour
from py_trees.common import Status

from sentry_decision.blackboard import SentryBlackboard


class IsGameNotActiveOrDead(Behaviour):
    """分支 1 条件：未开赛、比赛结束、底盘无电或当前战亡 (HP == 0)。"""

    def __init__(self, bb: SentryBlackboard, name: str = "IsGameNotActiveOrDead") -> None:
        super().__init__(name)
        self.bb = bb

    def update(self) -> Status:
        if self.bb.game_progress != 4 or self.bb.current_hp <= 0:
            self.feedback_message = f"progress={self.bb.game_progress}, hp={self.bb.current_hp}"
            return Status.SUCCESS
        return Status.FAILURE


class IsRevivedWeakened(Behaviour):
    """
    分支 2 条件（2027 最高优先级战斗逻辑）：
    哨兵战亡复活后仅回 20% 血 (80 HP) 并处于“虚弱状态”（锁枪、不可占点），
    必须强制回到己方补给区踩 RFID 卡解除虚弱并借助 100 HP/s 回满血量后再出击！
    """

    def __init__(self, bb: SentryBlackboard, name: str = "IsRevivedWeakened") -> None:
        super().__init__(name)
        self.bb = bb

    def update(self) -> Status:
        if self.bb.is_weakened:
            # 一旦检测到虚弱，顺带置位回血滞回标志，确保刷卡解虚弱后继续在补给区把血回满再走
            self.bb.is_retreating_for_heal = True
            self.feedback_message = (
                f"WEAKENED! rfid_supply={self.bb.rfid_own_supply_zone}, hp={self.bb.current_hp}"
            )
            return Status.SUCCESS
        return Status.FAILURE


class IsLowHPNeedsHeal(Behaviour):
    """分支 3 条件：残血保命撤退补血（带滞回区间：<120 HP 触发，回满 >=385 HP 解除）。"""

    def __init__(self, bb: SentryBlackboard, name: str = "IsLowHPNeedsHeal") -> None:
        super().__init__(name)
        self.bb = bb

    def update(self) -> Status:
        if self.bb.current_hp < self.bb.retreat_hp_threshold:
            self.bb.is_retreating_for_heal = True
        elif self.bb.current_hp >= self.bb.heal_resume_hp:
            self.bb.is_retreating_for_heal = False

        if self.bb.is_retreating_for_heal:
            self.feedback_message = f"LowHP heal mode: hp={self.bb.current_hp}/{self.bb.heal_resume_hp}"
            return Status.SUCCESS
        return Status.FAILURE


class IsUnderAttackAndUnlocked(Behaviour):
    """
    分支 4 条件：受击装甲板反馈触发快速转头索敌与变速小陀螺。
    - 遭 17mm 命中且当前未锁敌 -> 立即转大 Yaw 面向受击装甲板索敌；
    - 遭 42mm 重装巨炮命中 (hurt_type=2，单发 200 血！) -> 无论是否锁敌立即触发短暂横向规避+高速陀螺！
    """

    def __init__(self, bb: SentryBlackboard, name: str = "IsUnderAttackAndUnlocked") -> None:
        super().__init__(name)
        self.bb = bb

    def update(self) -> Status:
        dt_hurt = self.bb.now_sec - self.bb.last_hurt_sec
        if dt_hurt < 0.0 or dt_hurt > self.bb.hurt_reaction_duration_sec:
            return Status.FAILURE

        hit_by_42mm = self.bb.last_hurt_type == 2 and dt_hurt <= self.bb.evade_42mm_duration_sec
        if hit_by_42mm or not self.bb.enemy_locked:
            self.feedback_message = (
                f"hurt_armor={self.bb.last_hurt_armor_id}, type={self.bb.last_hurt_type}, dt={dt_hurt:.2f}s"
            )
            return Status.SUCCESS
        return Status.FAILURE
