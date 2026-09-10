"""
状态机加固工具 - 阶段二：迁移确认 + 最短驻留

阶段一滤的是"输入信号"（类别存在性/数量），阶段二滤的是"迁移决策"本身：
1. 迁移确认：条件连续 confirm_frames 帧成立，才真正执行状态迁移；
2. 最短驻留：刚进入一个状态后的 min_dwell_seconds 内，禁止任何迁移，
   防止两个状态条件交替成立导致的来回横跳。

与阶段一正交、可叠加。设计说明详见 docs/reference/站点算法优化教学文档.md 第2章。
"""

import time


class TransitionGuard:
    """
    迁移确认器：为每个"迁移条件"维护独立的连续成立计数器

    用法（在站点处理器中）：
        if self._confirm_transition('READY->IC_PLACE', counts['cover_ic'] > 0):
            self._enter_state('IC_PLACE')   # 内部会调用 on_enter_state()

    注意：
    - confirm() 每帧每个key只能申报一次，重复申报会加速计数导致提前确认；
    - 条件中断（申报 False）会立即清零该key的计数，需要重新攒满；
    - 驻留期内 confirm() 一律返回 False 且不累计计数。
    """

    def __init__(self, confirm_frames=3, min_dwell_seconds=0.5, time_func=None):
        """
        :param confirm_frames:    条件需要连续成立的帧数（最小1=不确认）
        :param min_dwell_seconds: 进入新状态后的最短驻留秒数（0=不驻留）
        :param time_func:         时间源（默认time.time，测试可注入虚拟时钟）
        """
        self.confirm_frames = max(1, int(confirm_frames))
        self.min_dwell_seconds = max(0.0, float(min_dwell_seconds))
        self._time = time_func or time.time
        self._streak = {}                  # {条件key: 连续成立帧数}
        self._state_enter_time = self._time()

    def on_enter_state(self):
        """每次状态迁移成功后调用：刷新驻留计时、清空所有确认计数"""
        self._state_enter_time = self._time()
        self._streak.clear()

    def confirm(self, key, condition):
        """
        申报一次迁移意图

        :param key:       迁移标识（建议 '当前状态->目标状态'，各分支需唯一）
        :param condition: 本帧该迁移条件是否成立
        :return: True 表示确认通过，可以执行迁移
        """
        # 最短驻留保护：刚到新状态，暂不受理任何迁移
        if self._time() - self._state_enter_time < self.min_dwell_seconds:
            return False

        if condition:
            self._streak[key] = self._streak.get(key, 0) + 1
            if self._streak[key] >= self.confirm_frames:
                self._streak[key] = 0        # 防止重复触发
                return True
        else:
            self._streak[key] = 0            # 条件中断，重新攒
        return False

    def reset(self):
        """周期结算/站点重置时调用：清空确认计数并重新开始驻留计时"""
        self._streak.clear()
        self._state_enter_time = self._time()
