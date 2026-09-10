"""
阶段三：站点2/3/5 轨迹事件集成回归测试

测试内容：
1. Site2Processor：
   - 轨迹式取板：READY基线外的新PCB轨迹 enter -> PCB_PICK
   - 轨迹式放置：非基线PCB轨迹 leave（板离开视野）-> PCB_PLACE -> 结算
   - 基线保护：READY时刻已有的PCB轨迹不误判取板
   - 无 track_id 时降级回计数差分逻辑
2. Site3Processor：
   - cover-IC/press-IC 新轨迹（current_ids/enter）驱动 IC_PLACE/IC_PRESS
   - 基线保护：READY前已存在的背景 cover-IC 不触发IC放置
   - IC 计数归零驱动结算（遮挡期轨迹换ID会产生假 leave，故结算不用 leave）
   - 无 track_id 时降级回计数逻辑
3. Site5Processor：
   - 工具类目标保持计数存在性判定，工序迁移不受轨迹事件影响
   - READY入口重置轨迹池后，Bottom enter 触发放弃流程（ABORT）
   - 无 track_id 时降级回计数逻辑

测试配置统一下调 track_min_age_frames/track_max_lost_frames 与迁移确认帧数，
保持单帧/少帧喂入语义。
"""

import sys
import os
import time
import numpy as np
import torch
from unittest.mock import MagicMock, patch

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from tools.site_processors import Site2Processor, Site3Processor, Site5Processor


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


# 各站点模型类别映射
NAMES2 = {0: 'PCB-Front', 1: 'PCB-Back', 2: 'PVC-Glove', 3: 'No-Glove'}
NAMES3 = {0: 'cover', 1: 'cover-IC', 2: 'press-IC', 3: 'IC',
          4: 'clip-open', 5: 'clip-close', 6: 'PVC-Glove', 7: 'No-Glove'}
NAMES5 = {0: 'Bottom', 1: 'Steel-Front', 2: 'Steel-Back',
          3: 'Alcohol-Bottle', 4: 'Wipe', 5: 'Air-Blow',
          6: 'visual-check', 7: 'PVC-Glove', 8: 'No-Glove'}

MODBUS_OFF = {'ip': '127.0.0.1', 'port': 8234, 'is_use': False,
              'input_channels': [0], 'output_channels': [0]}


def base_config(site_index, process_list, glove_check=True):
    """公共测试配置：关闭滤波/确认帧降为1/轨迹参数调小便于少帧验证"""
    return {
        'site_index': site_index,
        'process': process_list,
        'ok_glove': 'PVC-Glove',
        'glove_check_enabled': glove_check,
        'stable_filter_enabled': False,
        'transition_confirm_frames': 1,
        'transition_min_dwell': 0,
        'track_min_age_frames': 1,
        'track_max_lost_frames': 2,
    }


def make_processor(cls, names, config):
    model = MagicMock()
    model.names = names
    processor = cls(model, config, MODBUS_OFF)
    processor.video_logger = MagicMock()
    processor.video_logger.start_cycle.return_value = True
    return processor


def make_feed(names):
    cls_map = {v: k for k, v in names.items()}

    def feed(processor, items):
        """送入一帧：items 为 [(类别名, track_id或None), ...]"""
        detections = []
        track_ids = []
        has_id = any(tid is not None for _, tid in items)
        for name, tid in items:
            detections.append((cls_map[name], [10, 10, 90, 90]))
            track_ids.append(tid if tid is not None else 0)
        result = FakeResult(detections, track_ids if has_id else None)
        return processor.process({'raw_results': [result]})

    return feed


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

    # ================= 站点2 =================
    print("\n--- 站点2：轨迹式取板/放置 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        feed2 = make_feed(NAMES2)
        p = make_processor(Site2Processor, NAMES2,
                           base_config(2, ['取PCB板', 'PCB目检', '放置PCB板']))
        feed2(p, [('PVC-Glove', 1)])
        check("进入READY", p.current_state == 'READY')
        feed2(p, [('PVC-Glove', 1), ('PCB-Front', 5)])
        check("新PCB轨迹enter -> 取板", p.current_state == 'PCB_PICK')
        feed2(p, [('PVC-Glove', 1), ('PCB-Back', 5)])
        check("翻面出现反面 -> 目检", p.current_state == 'PCB_INSPECT')
        feed2(p, [('PVC-Glove', 1)])   # lost 1
        feed2(p, [('PVC-Glove', 1)])   # lost 2
        check("丢失容忍帧内不判放置", p.current_state == 'PCB_INSPECT')
        feed2(p, [('PVC-Glove', 1)])   # lost 3 > max_lost -> leave -> 放置结算
        check("PCB轨迹leave -> 放置并结算回INIT", p.current_state == 'INIT')
        check("结算后轨迹已清空", p.track_mgr.known_ids() == set())

    print("\n--- 站点2：READY基线保护 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        feed2 = make_feed(NAMES2)
        p = make_processor(Site2Processor, NAMES2,
                           base_config(2, ['取PCB板', 'PCB目检', '放置PCB板']))
        feed2(p, [('PVC-Glove', 1), ('PCB-Front', 9)])
        check("进入READY且基线包含已有PCB轨迹",
              p.current_state == 'READY' and 9 in p._baseline_track_ids)
        for _ in range(4):
            feed2(p, [('PVC-Glove', 1), ('PCB-Front', 9)])
        check("基线轨迹不触发取板", p.current_state == 'READY')
        feed2(p, [('PVC-Glove', 1), ('PCB-Front', 9), ('PCB-Back', 7)])
        check("基线外新轨迹触发取板", p.current_state == 'PCB_PICK')

    print("\n--- 站点2：无track_id降级计数差分 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        feed2 = make_feed(NAMES2)
        p = make_processor(Site2Processor, NAMES2,
                           base_config(2, ['取PCB板', 'PCB目检', '放置PCB板']))
        feed2(p, [('PVC-Glove', None)])
        check("predict模式进入READY", p.current_state == 'READY' and p.base_pcb_count == 0)
        feed2(p, [('PVC-Glove', None), ('PCB-Front', None)])
        check("计数增加 -> 差分取板", p.current_state == 'PCB_PICK')
        feed2(p, [('PVC-Glove', None), ('PCB-Back', None)])
        check("反面出现 -> 目检", p.current_state == 'PCB_INSPECT')
        feed2(p, [('PVC-Glove', None)])
        check("计数回到基数量 -> 放置结算回INIT", p.current_state == 'INIT')

    # ================= 站点3 =================
    print("\n--- 站点3：轨迹式放置/按压/结算 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        feed3 = make_feed(NAMES3)
        p = make_processor(Site3Processor, NAMES3,
                           base_config(3, ['取tray盘', 'IC放置', 'IC按压', 'IC目检'],
                                       glove_check=False))
        feed3(p, [('clip-open', 1), ('IC', 2), ('clip-close', 3)])
        check("clip-open进入READY且背景轨迹入基线",
              p.current_state == 'READY' and {1, 2, 3} <= p._baseline_track_ids)
        feed3(p, [('clip-open', 1), ('IC', 2), ('clip-close', 3), ('cover-IC', 4)])
        check("新cover-IC轨迹enter -> IC放置", p.current_state == 'IC_PLACE')
        feed3(p, [('IC', 2), ('clip-close', 3), ('press-IC', 5)])
        check("新press-IC轨迹enter -> IC按压", p.current_state == 'IC_PRESS')
        feed3(p, [('IC', 2), ('clip-close', 3)])
        check("IC存在且clip关闭 -> IC目检", p.current_state == 'IC_INSPECT')
        # 目检时间不足10秒会判错且不结算，测试中回拨目检起始时间绕过
        p.inspect_timestamp = time.time() - 11
        feed3(p, [('clip-close', 3)])  # IC 缺失 → 计数归零 → 结算
        check("IC计数归零 -> 结算回INIT", p.current_state == 'INIT')
        check("结算后轨迹已清空", p.track_mgr.known_ids() == set())

    print("\n--- 站点3：背景cover-IC不触发IC放置 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        feed3 = make_feed(NAMES3)
        p = make_processor(Site3Processor, NAMES3,
                           base_config(3, ['取tray盘', 'IC放置', 'IC按压', 'IC目检'],
                                       glove_check=False))
        feed3(p, [('clip-open', 1), ('cover-IC', 8)])
        check("背景cover-IC已纳入基线",
              p.current_state == 'READY' and 8 in p._baseline_track_ids)
        for _ in range(4):
            feed3(p, [('clip-open', 1), ('cover-IC', 8)])
        check("背景cover-IC持续存在不触发IC放置", p.current_state == 'READY')
        feed3(p, [('clip-open', 1), ('cover-IC', 8), ('cover-IC', 9)])
        check("基线外新cover-IC轨迹才触发IC放置", p.current_state == 'IC_PLACE')

    print("\n--- 站点3：无track_id降级计数逻辑 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        feed3 = make_feed(NAMES3)
        p = make_processor(Site3Processor, NAMES3,
                           base_config(3, ['取tray盘', 'IC放置', 'IC按压', 'IC目检'],
                                       glove_check=False))
        feed3(p, [('clip-open', None), ('IC', None)])
        check("predict模式进入READY", p.current_state == 'READY')
        feed3(p, [('clip-open', None), ('IC', None), ('cover-IC', None)])
        check("cover-IC计数存在 -> IC放置", p.current_state == 'IC_PLACE')
        feed3(p, [('IC', None), ('press-IC', None)])
        check("press-IC计数存在 -> IC按压", p.current_state == 'IC_PRESS')
        feed3(p, [('IC', None), ('clip-close', None)])
        check("IC存在且clip关闭 -> IC目检", p.current_state == 'IC_INSPECT')
        p.inspect_timestamp = time.time() - 11
        feed3(p, [('clip-close', None)])
        check("IC计数归零 -> 结算回INIT", p.current_state == 'INIT')

    # ================= 站点5 =================
    print("\n--- 站点5：工具类计数判定驱动工序迁移 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        feed5 = make_feed(NAMES5)
        p = make_processor(Site5Processor, NAMES5,
                           base_config(5, ['倒酒精', '擦拭', '吹风', '目检'],
                                       glove_check=False))
        feed5(p, [('Steel-Front', 1)])
        check("钢网出现进入READY", p.current_state == 'READY')
        feed5(p, [('Steel-Front', 1), ('Wipe', 2)])
        check("READY阶段背景Wipe不推进工序", p.current_state == 'READY')
        feed5(p, [('Steel-Front', 1), ('Wipe', 2), ('Alcohol-Bottle', 3)])
        check("酒精瓶计数存在 -> 倒酒精", p.current_state == 'ALCOHOL')
        feed5(p, [('Steel-Front', 1), ('Wipe', 2)])
        check("Wipe计数存在 -> 擦拭", p.current_state == 'WIPE')
        feed5(p, [('Steel-Front', 1), ('Air-Blow', 4)])
        check("吹风计数存在 -> 吹风（翻面不足记录错误）", p.current_state == 'AIR_BLOW')
        feed5(p, [('Steel-Front', 1), ('visual-check', 5)])
        check("目检计数存在 -> 目检", p.current_state == 'INSPECT')
        check("READY入口重置后轨迹池已清空再累积", 2 in p.track_mgr.known_ids())

    print("\n--- 站点5：Bottom enter触发放弃流程 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        feed5 = make_feed(NAMES5)
        p = make_processor(Site5Processor, NAMES5,
                           base_config(5, ['倒酒精', '擦拭', '吹风', '目检'],
                                       glove_check=False))
        feed5(p, [('Steel-Front', 1)])
        check("进入READY", p.current_state == 'READY')
        feed5(p, [('Steel-Front', 1), ('Bottom', 2)])
        check("Bottom轨迹enter -> 放弃流程回INIT", p.current_state == 'INIT')

    print("\n--- 站点5：无track_id降级计数逻辑 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        feed5 = make_feed(NAMES5)
        p = make_processor(Site5Processor, NAMES5,
                           base_config(5, ['倒酒精', '擦拭', '吹风', '目检'],
                                       glove_check=False))
        feed5(p, [('Steel-Front', None)])
        check("predict模式进入READY", p.current_state == 'READY')
        feed5(p, [('Steel-Front', None), ('Alcohol-Bottle', None)])
        check("酒精瓶计数存在 -> 倒酒精", p.current_state == 'ALCOHOL')
        feed5(p, [('Steel-Front', None), ('Wipe', None)])
        check("Wipe计数存在 -> 擦拭", p.current_state == 'WIPE')
        p2 = make_processor(Site5Processor, NAMES5,
                            base_config(5, ['倒酒精', '擦拭', '吹风', '目检'],
                                        glove_check=False))
        feed5(p2, [('Steel-Front', None)])
        feed5(p2, [('Steel-Front', None), ('Bottom', None)])
        check("Bottom计数存在 -> 放弃流程回INIT", p2.current_state == 'INIT')

    print("\n" + "=" * 60)
    print(f"  通过: {passed}  失败: {failed}  总计: {passed + failed}")
    print("=" * 60)
    return failed == 0


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("  阶段三：站点2/3/5轨迹事件集成回归测试")
    print("=" * 60)
    ok = run_tests()
    sys.exit(0 if ok else 1)
