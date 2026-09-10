"""
稳定观察层 - 阶段一：时间维度滤波器

把 YOLO 逐帧噪声输出转换为稳定信号，供站点状态机消费：
1. StableClassFilter  - 类别存在性迟滞滤波（"有/无"信号去抖）
2. StableCountFilter  - 类别数量滑动窗口众数滤波（"有几个"信号去抖）

设计说明详见 docs/reference/站点算法优化教学文档.md 第1章。
"""

from collections import deque, Counter


class StableClassFilter:
    """
    类别存在性迟滞滤波器

    对每个类别独立维护两个计数器：
      - present_streak:  连续检出的帧数
      - absent_streak:   连续未检出的帧数

    状态翻转规则（非对称迟滞）：
      - 稳定状态 False→True:  需要连续 enter_frames 帧检出（出现要确认）
      - 稳定状态 True→False:  需要连续 exit_frames  帧未检出（消失更谨慎）

    用法：
        f = StableClassFilter()
        stable_set = f.update(['Tray', 'PCB-Front'])   # 每帧调用一次
        # stable_set 中是当前"稳定存在"的类别集合

    注意：update() 每帧只能调用一次，重复调用会加速计数器累积导致结果失真。
    """

    def __init__(self, enter_frames=3, exit_frames=5, overrides=None):
        """
        :param enter_frames: 默认"出现"确认帧数
        :param exit_frames:  默认"消失"确认帧数
        :param overrides:    按类别覆盖默认值，如
                             {'No-Glove': {'enter_frames': 1},
                              'Tray': {'enter_frames': 4, 'exit_frames': 8}}
        """
        self.default_enter = max(1, int(enter_frames))
        self.default_exit = max(1, int(exit_frames))
        self.overrides = overrides or {}

        self._present_streak = {}   # {class_name: int}
        self._absent_streak = {}    # {class_name: int}
        self._stable = {}           # {class_name: bool}

    def _enter_threshold(self, cls):
        return max(1, int(self.overrides.get(cls, {}).get('enter_frames', self.default_enter)))

    def _exit_threshold(self, cls):
        return max(1, int(self.overrides.get(cls, {}).get('exit_frames', self.default_exit)))

    def update(self, classes_names):
        """
        喂入一帧的类别列表，返回稳定存在的类别集合

        :param classes_names: 本帧检测到的类别名列表（原始结果）
        :return: set[str]，当前稳定存在的类别
        """
        present = set(classes_names)

        # 本帧检出 + 所有历史维护过计数器的类别都要更新
        # （必须包含未达稳定态但已有streak记录的类别，
        #   否则其短暂消失不会清零出现计数，导致跨空档误确认）
        all_known = present | set(self._present_streak.keys()) | set(self._absent_streak.keys())

        for cls in all_known:
            if cls in present:
                # 本帧检出：累计出现帧数，清零缺席帧数
                self._present_streak[cls] = self._present_streak.get(cls, 0) + 1
                self._absent_streak[cls] = 0
            else:
                # 本帧缺席：累计缺席帧数，清零出现帧数
                self._absent_streak[cls] = self._absent_streak.get(cls, 0) + 1
                self._present_streak[cls] = 0

            is_stable = self._stable.get(cls, False)
            if not is_stable and self._present_streak[cls] >= self._enter_threshold(cls):
                self._stable[cls] = True      # 确认出现
            elif is_stable and self._absent_streak[cls] >= self._exit_threshold(cls):
                self._stable[cls] = False     # 确认消失

        return {cls for cls, ok in self._stable.items() if ok}

    def reset(self):
        """流程周期结束/站点重置时清空所有记忆"""
        self._present_streak.clear()
        self._absent_streak.clear()
        self._stable.clear()


class StableCountFilter:
    """
    类别数量稳定滤波器（滑动窗口众数投票）

    存在性滤波只回答"有没有"，而数量差分逻辑（如"Tray里有几块PCB"）
    需要对数量序列去抖：取最近 window 帧的众数，可吸收 ±1 的计数抖动。
    平票时取较小值（偏保守，宁可少计，避免误触发"数量增加"类条件）。

    用法：
        cf = StableCountFilter(window=7)
        stable_n = cf.update('pcb_front', 3)   # 本帧检出3个，返回稳定数量

    通道键（key）可以是类别名，也可以是业务合成键（如 'pcb_in_tray'）。
    """

    def __init__(self, window=7):
        """
        :param window: 滑动窗口帧数，最小为1（=不过滤）。
                       15FPS 下 window=7 约 0.5 秒记忆。
        """
        self.window = max(1, int(window))
        self._history = {}    # {key: deque[int]}

    def update(self, key, count):
        """
        :param key:   通道键（类别名或业务合成键）
        :param count: 本帧该通道的原始数量
        :return: 稳定后的数量（众数；平票取较小值）
        """
        count = max(0, int(count))
        hist = self._history.setdefault(key, deque(maxlen=self.window))
        hist.append(count)
        counter = Counter(hist)
        # 频次最高者优先；频次相同取数值较小者（保守）
        return min(counter.items(), key=lambda kv: (-kv[1], kv[0]))[0]

    def reset(self):
        """流程周期结束/站点重置时清空所有记忆"""
        self._history.clear()
