"""
阶段三：目标跟踪（ByteTrack）轨迹事件验证测试

测试内容：
1. TrackEventManager 单元测试：
   - enter 需连续 min_age_frames 帧、leave 需丢失超过 max_lost_frames 帧
   - 类别归一化：PCB-Front/PCB-Back 翻面不产生事件，类别逐帧更新
   - 标签历史 label_history 累积原始类别
   - 短暂遮挡（lost 窗口内）不发布 leave、恢复后不重复 enter
   - boxes.id 为 None / 空 时的 tracked 语义
   - active_ids / known_ids / reset
2. Site1Processor 集成测试：
   - 轨迹式取板：基线外的新 PCB 轨迹稳定出现 -> PCB_PICK
   - 基线保护：READY 时刻已有的 PCB 轨迹不误判取板
   - 无 track_id 时降级回计数差分逻辑
   - 结算后 track_mgr 重置
"""

import sys
import os
import numpy as np
import torch
from unittest.mock import MagicMock, patch

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from tools.site_processors.track_events import TrackEventManager
from tools.site_processors import Site1Processor


class FakeBoxes:
    def __init__(self, detections, track_ids=None):
        # detections: [(class_id, [x1, y1, x2, y2]), ...]
        # track_ids: 与 detections 等长的 id 列表，None 表示 predict 模式
        self.cls = torch.tensor([d[0] for d in detections], dtype=torch.float32)
        self.xyxy = torch.tensor([d[1] for d in detections], dtype=torch.float32)
        self.id = torch.tensor(track_ids, dtype=torch.float32) if track_ids is not None else None


class FakeResult:
    def __init__(self, detections, track_ids=None):
        self.boxes = FakeBoxes(detections, track_ids)

    def plot(self, conf=False):
        return np.zeros((480, 640, 3), dtype=np.uint8)


# 模型类别映射（site1 相关类别）
NAMES = {0: 'Tray', 1: 'Bottom', 2: 'PCB-Front', 3: 'PCB-Back',
         4: 'PVC-Glove', 5: 'No-Glove'}
CLS = {v: k for k, v in NAMES.items()}


def make_processor():
    """构造站点1处理器（关闭稳定观察层与迁移确认，保持单帧喂入语义）"""
    model = MagicMock()
    model.names = NAMES
    config = {
        'site_index': 1,
        'process': ['取PCB板', 'PCB目检', '放置PCB板'],
        'ok_glove': 'PVC-Glove',
        'glove_check_enabled': True,
        'stable_filter_enabled': False,
        'transition_confirm_frames': 1,
        'transition_min_dwell': 0,
    }
    modbus_config = {'ip': '127.0.0.1', 'port': 8234, 'is_use': False,
                     'input_channels': [0], 'output_channels': [0]}
    processor = Site1Processor(model, config, modbus_config)
    processor.video_logger = MagicMock()
    processor.video_logger.start_cycle.return_value = True
    return processor


def feed(processor, items):
    """送入一帧：items 为 [(类别名, track_id或None), ...]；全部 id 为 None 时 boxes.id=None"""
    detections = []
    track_ids = []
    has_id = any(tid is not None for _, tid in items)
    for name, tid in items:
        if name == 'Tray':
            box = [100, 100, 500, 500]
        elif name == 'Bottom':
            box = [100, 100, 500, 500]
        elif tid is not None:
            box = [10 + tid, 10, 90, 90]      # Tray 外（手持区）
        else:
            box = [10, 10, 90, 90]
        detections.append((CLS[name], box))
        track_ids.append(tid if tid is not None else 0)
    result = FakeResult(detections, track_ids if has_id else None)
    return processor.process({'raw_results': [result]})


def run_tests():
    passed = 0
    failed = 0

    def check(name, condition, detail=""):
        nonlocal passed, failed
        if condition:
            passed += 1
            print(f"  [PASS] {name}")
        else:
            failed += 1
            print(f"  [FAIL] {name} {detail}")

    # ---- 1. enter 需连续 min_age 帧 ----
    print("\n--- enter 确认帧数 ---")
    mgr = TrackEventManager(min_age_frames=3, max_lost_frames=2)
    mgr.set_names(NAMES)
    r = FakeResult([(CLS['Tray'], [0, 0, 50, 50])], [1])
    e, tracked = mgr.update(r)
    check("tracked=True", tracked is True)
    check("第1帧不广播", e == [])
    e, _ = mgr.update(r)
    check("第2帧不广播", e == [])
    e, _ = mgr.update(r)
    check("第3帧广播 enter", e == [('enter', 'Tray', 1)])
    e, _ = mgr.update(r)
    check("enter 只广播一次", e == [])

    # ---- 2. 类别归一化：翻面不产生事件 ----
    print("\n--- 类别归一化（翻面不换轨迹） ---")
    mgr = TrackEventManager(min_age_frames=1, max_lost_frames=2,
                            class_alias={'PCB-Front': 'PCB', 'PCB-Back': 'PCB'})
    mgr.set_names(NAMES)
    e, _ = mgr.update(FakeResult([(CLS['PCB-Front'], [10, 10, 90, 90])], [7]))
    check("Front 轨迹 enter（归一化为PCB）", e == [('enter', 'PCB', 7)])
    e, _ = mgr.update(FakeResult([(CLS['PCB-Back'], [10, 10, 90, 90])], [7]))
    check("翻面为 Back 不产生任何事件", e == [])
    check("标签历史含正反两面", mgr.label_history(7) == {'PCB-Front', 'PCB-Back'})
    check("active_ids 按归一化类别过滤", mgr.active_ids('PCB') == {7})
    check("原始类别查不到（已归一化）", mgr.active_ids('PCB-Back') == set())

    # ---- 3. leave 与遮挡保持 ----
    print("\n--- leave 与遮挡保持 ---")
    mgr = TrackEventManager(min_age_frames=1, max_lost_frames=2)
    mgr.set_names(NAMES)
    mgr.update(FakeResult([(CLS['Tray'], [0, 0, 50, 50])], [1]))
    e, _ = mgr.update(FakeResult([], []))          # 丢失第1帧
    check("丢失1帧不发布leave", e == [])
    e, _ = mgr.update(FakeResult([(CLS['Tray'], [0, 0, 50, 50])], [1]))  # 恢复
    check("窗口内恢复不发布leave也不重复enter", e == [])
    e, _ = mgr.update(FakeResult([], []))
    e, _ = mgr.update(FakeResult([], []))
    e, _ = mgr.update(FakeResult([], []))
    check("丢失超过窗口发布leave", e == [('leave', 'Tray', 1)])

    # ---- 4. boxes.id 为 None / 空 ----
    print("\n--- 无 track_id 语义 ---")
    mgr = TrackEventManager(min_age_frames=1, max_lost_frames=2)
    mgr.set_names(NAMES)
    e, tracked = mgr.update(FakeResult([(CLS['Tray'], [0, 0, 50, 50])], None))
    check("id=None 时 tracked=False", tracked is False)
    check("id=None 时不产生事件", e == [])
    e, tracked = mgr.update(FakeResult([], []))
    check("id=空张量 时 tracked=True", tracked is True)

    # ---- 5. known_ids 含未广播轨迹 / reset ----
    print("\n--- known_ids 与 reset ---")
    mgr = TrackEventManager(min_age_frames=3, max_lost_frames=2)
    mgr.set_names(NAMES)
    mgr.update(FakeResult([(CLS['Tray'], [0, 0, 50, 50])], [1]))
    check("known_ids 含未广播轨迹", mgr.known_ids() == {1})
    check("active_ids 不含未广播轨迹", mgr.active_ids() == set())
    mgr.reset()
    check("reset 清空轨迹", mgr.known_ids() == set())

    # ---- 6. 集成：轨迹式取板 ----
    print("\n--- 集成：轨迹式取板（site1） ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        p = make_processor()
        feed(p, [('Tray', 1), ('PVC-Glove', 2)])
        check("进入READY", p.current_state == 'READY')
        feed(p, [('Tray', 1), ('PVC-Glove', 2), ('PCB-Front', 5)])
        check("新PCB轨迹第1帧不取板", p.current_state == 'READY')
        feed(p, [('Tray', 1), ('PVC-Glove', 2), ('PCB-Front', 5)])
        check("新PCB轨迹第2帧不取板", p.current_state == 'READY')
        feed(p, [('Tray', 1), ('PVC-Glove', 2), ('PCB-Front', 5)])
        check("新PCB轨迹稳定3帧 -> 取板", p.current_state == 'PCB_PICK')

    # ---- 7. 集成：基线保护 ----
    print("\n--- 集成：READY基线内的轨迹不误判取板 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        p = make_processor()
        # INIT 阶段已有一块 tray 内的板（id=2）
        feed(p, [('Tray', 1), ('Bottom', 3), ('PCB-Front', 2), ('PVC-Glove', 4)])
        feed(p, [('Tray', 1), ('PVC-Glove', 4), ('PCB-Front', 2)])
        check("进入READY且基线包含已有PCB轨迹",
              p.current_state == 'READY' and 2 in p._baseline_track_ids)
        for _ in range(4):
            feed(p, [('Tray', 1), ('PVC-Glove', 4), ('PCB-Front', 2)])
        check("基线轨迹后续广播不触发取板", p.current_state == 'READY')
        for _ in range(3):
            feed(p, [('Tray', 1), ('PVC-Glove', 4), ('PCB-Front', 2), ('PCB-Back', 9)])
        check("基线外的新轨迹才触发取板", p.current_state == 'PCB_PICK')

    # ---- 8. 集成：无 track_id 降级计数差分 ----
    print("\n--- 集成：无track_id降级计数差分 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        p = make_processor()
        feed(p, [('Tray', None), ('PVC-Glove', None)])
        check("predict模式进入READY", p.current_state == 'READY')
        check("基线数量已记录", p.base_pcb_count == 0)
        feed(p, [('Tray', None), ('PVC-Glove', None), ('PCB-Front', None)])
        check("PCB计数增加 -> 计数差分取板", p.current_state == 'PCB_PICK')

    # ---- 9. 集成：结算重置 track_mgr ----
    print("\n--- 集成：结算后轨迹管理器重置 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        p = make_processor()
        feed(p, [('Tray', 1), ('PVC-Glove', 2)])
        check("结算前轨迹非空", len(p.track_mgr.known_ids()) > 0)
        feed(p, [('Bottom', 3), ('Tray', 1), ('PVC-Glove', 2)])
        check("Bottom出现触发结算回INIT", p.current_state == 'INIT')
        check("结算后轨迹已清空", p.track_mgr.known_ids() == set())
        check("结算后取板标志已清空", p._new_pcb_entered is False)

    print("\n" + "=" * 60)
    print(f"  通过: {passed}  失败: {failed}  总计: {passed + failed}")
    print("=" * 60)
    return failed == 0


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("  阶段三：目标跟踪轨迹事件验证测试")
    print("=" * 60)
    ok = run_tests()
    sys.exit(0 if ok else 1)
