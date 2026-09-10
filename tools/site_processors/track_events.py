"""
轨迹事件管理器 - 阶段三：目标跟踪（ByteTrack）业务层

把 model.track() 输出的 track_id 流转换为高层事件：
  - ('enter', cls, track_id): 新目标稳定出现（取板/放物等时刻）
  - ('leave', cls, track_id): 目标稳定消失（拿走/放回等时刻）

关键设计（详见 docs/reference/站点算法优化教学文档.md 第3章，尤其3.8节）：
1. 类别归一化：class_alias 把同一物理物体的多类别标签（如 PCB-Front/PCB-Back）
   映射为同一语义类（'PCB'），翻面不产生 enter/leave 事件；
2. 类别逐帧更新：轨迹的类别标注跟随最新检测帧（归一化后），不用诞生时的过期标签；
3. 标签历史：label_history 记录轨迹观察过的原始类别集合，
   供"目检=先后出现正反面"这类升级判定使用；
4. 时间平滑：enter 需轨迹连续存在 min_age_frames 帧，
   leave 需丢失超过 max_lost_frames 帧，天然抵消单帧抖动与短暂遮挡。
"""


class TrackEventManager:
    """
    轨迹事件管理器：把 track_id 流转换为 enter/leave 高层事件

    用法（在站点处理器中）：
        self.track_mgr = TrackEventManager(
            class_alias={'PCB-Front': 'PCB', 'PCB-Back': 'PCB'})
        self.track_mgr.set_names(self.model.names)
        # 每帧：
        events = self.track_mgr.update(results[0])
        for etype, cls, tid in events:
            if etype == 'enter' and cls == 'PCB':
                ...
    """

    def __init__(self, min_age_frames=3, max_lost_frames=15, class_alias=None):
        """
        :param min_age_frames:  轨迹连续存在多少帧后才发布 enter 事件
                                （过滤跟踪器刚起步的毛刺轨迹）
        :param max_lost_frames: 轨迹丢失多少帧后才发布 leave 事件
                                （遮挡/短暂漏检/翻面瞬间断裂不算消失）
        :param class_alias:     类别归一化映射，如 {'PCB-Front': 'PCB', 'PCB-Back': 'PCB'}，
                                未配置的类别保持原名
        """
        self.min_age_frames = max(1, int(min_age_frames))
        self.max_lost_frames = max(0, int(max_lost_frames))
        self.class_alias = dict(class_alias) if class_alias else {}
        # {track_id: {'cls': str, 'age': int, 'lost': int,
        #             'announced': bool, 'label_history': set}}
        self._tracks = {}
        self._names = {}      # 由 set_names() 注入 model.names
        self._current_ids = set()   # 最近一次 update 中出现的轨迹 id

    def set_names(self, names):
        """注入类别字典 {id: name}，通常在处理器初始化时调用"""
        try:
            self._names = dict(names) if names else {}
        except TypeError:
            self._names = {}

    def normalize(self, cls_name):
        """按 class_alias 归一化类别名（未配置的保持原名）"""
        return self.class_alias.get(cls_name, cls_name)

    def update(self, result):
        """
        每帧调用，返回本帧新产生的事件列表

        :param result: ultralytics track 结果的 results[0]
        :return: (events, tracked) 二元组
                 events: list[(event_type, class_name, track_id)]，class_name 已归一化
                 tracked: bool，本帧是否携带 track_id（False 时业务层应降级回旧逻辑）
        """
        events = []
        boxes = getattr(result, 'boxes', None)
        track_ids = getattr(boxes, 'id', None) if boxes is not None else None

        if boxes is None or track_ids is None or len(track_ids) == 0:
            current_ids = set()
            id2cls = {}
            tracked = track_ids is not None
        else:
            current_ids = set(int(t) for t in track_ids)
            id2cls = {int(t): int(c) for t, c in zip(track_ids, boxes.cls)}
            tracked = True
        self._current_ids = set(current_ids)

        # 1) 更新所有已知轨迹
        for tid, info in list(self._tracks.items()):
            if tid in current_ids:
                info['age'] += 1
                info['lost'] = 0
                # 类别逐帧更新为最新检测类别（归一化后），并累积标签历史
                raw_name = self._names.get(id2cls[tid], str(id2cls[tid]))
                info['label_history'].add(raw_name)
                info['cls'] = self.normalize(raw_name)
                # 达到稳定年龄且尚未广播 → 发布 enter
                if info['age'] >= self.min_age_frames and not info['announced']:
                    info['announced'] = True
                    events.append(('enter', info['cls'], tid))
            else:
                info['lost'] += 1
                if info['announced'] and info['lost'] > self.max_lost_frames:
                    events.append(('leave', info['cls'], tid))
                    del self._tracks[tid]     # 彻底移除

        # 2) 登记本帧的新轨迹（当帧即达到稳定年龄时立即广播 enter）
        for tid in current_ids:
            if tid not in self._tracks:
                raw_name = self._names.get(id2cls[tid], str(id2cls[tid]))
                info = {
                    'cls': self.normalize(raw_name),
                    'age': 1, 'lost': 0, 'announced': False,
                    'label_history': {raw_name},
                }
                if info['age'] >= self.min_age_frames:
                    info['announced'] = True
                    events.append(('enter', info['cls'], tid))
                self._tracks[tid] = info

        return events, tracked

    def active_ids(self, cls=None):
        """
        当前已稳定（已发布 enter）的轨迹 id 集合

        :param cls: 可选，按归一化类别过滤；None 返回全部
        """
        return {
            tid for tid, info in self._tracks.items()
            if info['announced'] and (cls is None or info['cls'] == cls)
        }

    def current_ids(self, cls=None):
        """
        本帧检测中出现的轨迹 id 集合（不要求达到广播年龄）

        用于比 enter 事件更即时的存在性判定，如：
        “非基线的 press-IC 轨迹已出现”（无需等待 min_age 帧）。
        需在 update() 之后调用。

        :param cls: 可选，按归一化类别过滤；None 返回全部
        """
        if cls is None:
            return set(self._current_ids)
        return {
            tid for tid in self._current_ids
            if tid in self._tracks and self._tracks[tid]['cls'] == cls
        }

    def known_ids(self, cls=None):
        """
        当前所有已知轨迹 id（含尚未达到广播年龄的）

        用于基线快照：如 READY 时刻 tray 内的板可能刚被登记还未广播，
        若不纳入基线，其稍后的 enter 事件会被误判为"取板"。

        :param cls: 可选，按归一化类别过滤；None 返回全部
        """
        return {
            tid for tid, info in self._tracks.items()
            if cls is None or info['cls'] == cls
        }

    def label_history(self, tid):
        """指定轨迹观察过的原始类别集合（轨迹不存在时返回空集）"""
        info = self._tracks.get(tid)
        return set(info['label_history']) if info else set()

    def reset(self):
        """周期结算 / 站点重置时必须调用"""
        self._tracks.clear()
        self._current_ids.clear()
