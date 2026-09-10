"""
站点6处理器（投板站-软板）状态机验证测试

测试内容：
1. 工厂注册：get_site_processor(6) 返回 Site6Processor
2. 正常周期：手套->预备 -> Bottom消失+Tray->Tray放置 -> 2个FPCB入Tray->FPCB放置
   -> cover->盖cover -> Bottom回归->结算，正确数+1
3. 手套错误周期：No-Glove 作业，结算时错误数+1
4. 步骤未完成周期：Tray放置后直接Bottom回归，错误数+1
5. 单FPCB不触发状态跳转（需2个FPCB在Tray内）
6. READY状态下Bottom可见不触发结算
"""

import sys
import os
import numpy as np
import torch
from unittest.mock import MagicMock, patch

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from tools.site_processors import get_site_processor, Site6Processor


class FakeBoxes:
    def __init__(self, detections):
        # detections: [(class_id, [x1, y1, x2, y2]), ...]
        self.cls = torch.tensor([d[0] for d in detections], dtype=torch.float32)
        self.xyxy = torch.tensor([d[1] for d in detections], dtype=torch.float32)


class FakeResult:
    def __init__(self, detections):
        self.boxes = FakeBoxes(detections)

    def plot(self, conf=False):
        return np.zeros((480, 640, 3), dtype=np.uint8)


# 模型类别映射（与 site6-v8n-20260623.pt 一致）
NAMES = {0: 'Tray', 1: 'Bottom', 2: 'FPCB', 3: 'cover',
         4: 'PVC-Glove', 5: 'No-Finger-Pick', 6: 'PU-Glove', 7: 'No-Glove'}
CLS = {v: k for k, v in NAMES.items()}


def make_processor():
    model = MagicMock()
    model.names = NAMES
    config = {
        'site_index': 6,
        'process': ['Tray放置', 'FPCB放置', '盖cover'],
        'ok_glove': 'PVC-Glove',
        'glove_check_enabled': True,
        # 本测试为单帧喂入验证状态机逻辑，关闭稳定观察层；
        # 滤波开启时的多帧行为由 tests/test_stable_filter.py 覆盖
        'stable_filter_enabled': False,
        # 状态机加固层用单帧确认+不驻留，保持单帧迁移语义；
        # 多帧确认/驻留行为由 tests/test_transition_guard.py 覆盖
        'transition_confirm_frames': 1,
        'transition_min_dwell': 0,
    }
    modbus_config = {'ip': '127.0.0.1', 'port': 8234, 'is_use': False,
                     'input_channels': [0], 'output_channels': [0]}
    processor = Site6Processor(model, config, modbus_config)
    # 替换视频记录器，避免测试写真实视频
    processor.video_logger = MagicMock()
    processor.video_logger.start_cycle.return_value = True
    return processor


def feed(processor, classes):
    """送入一帧检测结果，classes为类别名列表"""
    detections = [(CLS[c], [10, 10, 100, 100]) for c in classes]
    result = FakeResult(detections)
    return processor.process({'raw_results': [result]})


def feed_fpcb_in_tray(processor, fpcb_count):
    """送入含Tray和指定数量Tray内FPCB的帧"""
    detections = [(CLS['Tray'], [100, 100, 500, 500])]
    for i in range(fpcb_count):
        detections.append((CLS['FPCB'], [110 + i * 50, 110, 200 + i * 50, 200]))
    detections.append((CLS['PVC-Glove'], [10, 10, 90, 90]))
    result = FakeResult(detections)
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

    # ---- 1. 工厂注册 ----
    print("\n--- 工厂注册 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        p = get_site_processor(6, MagicMock(names=NAMES), {
            'site_index': 6, 'process': ['Tray放置', 'FPCB放置', '盖cover'],
            'ok_glove': 'PVC-Glove', 'glove_check_enabled': True,
            'stable_filter_enabled': False,
            'transition_confirm_frames': 1, 'transition_min_dwell': 0},
            {'ip': '127.0.0.1', 'port': 8234, 'is_use': False,
             'input_channels': [0], 'output_channels': [0]})
    check("get_site_processor(6) 返回 Site6Processor", isinstance(p, Site6Processor))

    # ---- 2. 正常周期 ----
    print("\n--- 正常周期（正确数+1） ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        p = make_processor()
        check("初始为INIT", p.current_state == 'INIT')

        r = feed(p, ['Bottom', 'Tray'])
        check("无手套时不进入预备", p.current_state == 'INIT')

        r = feed(p, ['Bottom', 'Tray', 'PVC-Glove'])
        check("检测到手套进入READY", p.current_state == 'READY')
        check("进入预备时process='预备'", r['process'] == '预备')

        r = feed(p, ['Bottom', 'Tray', 'PVC-Glove'])
        check("READY下Bottom可见不结算不跳转", p.current_state == 'READY')

        r = feed(p, ['Tray', 'PVC-Glove'])
        check("Bottom消失+Tray -> Tray放置", p.current_state == 'TRAY_PLACE')

        r = feed_fpcb_in_tray(p, 1)
        check("仅1个FPCB在Tray内不跳转", p.current_state == 'TRAY_PLACE')

        r = feed_fpcb_in_tray(p, 2)
        check("2个FPCB在Tray内 -> FPCB放置", p.current_state == 'FPCB_PLACE')

        r = feed(p, ['Tray', 'FPCB', 'FPCB', 'cover', 'PVC-Glove'])
        check("检测到cover -> 盖cover", p.current_state == 'COVER')

        r = feed(p, ['Bottom', 'Tray', 'FPCB', 'FPCB', 'cover', 'PVC-Glove'])
        check("Bottom回归 -> 回到INIT", p.current_state == 'INIT')
        check("正确数+1", p.detection_correct == 1, f"correct={p.detection_correct}")
        check("错误数为0", p.detection_error == 0, f"error={p.detection_error}")
        check("总数为1", p.detection_total == 1, f"total={p.detection_total}")

    # ---- 3. 手套错误周期 ----
    print("\n--- 手套错误周期（错误数+1） ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        p = make_processor()
        feed(p, ['Bottom', 'No-Glove'])            # 徒手进入预备
        feed(p, ['Tray', 'No-Glove'])              # Tray放置
        feed(p, ['Tray', 'No-Glove'])              # 持续徒手（应记录手套错误）
        check("No-Glove标记周期错误", p.current_cycle_has_error is True)
        feed(p, ['Tray', 'FPCB', 'FPCB', 'No-Glove'])
        feed(p, ['Tray', 'FPCB', 'FPCB', 'cover', 'No-Glove'])
        feed(p, ['Bottom', 'Tray', 'FPCB', 'FPCB', 'cover', 'No-Glove'])
        check("步骤走完但有手套错误 -> 错误数+1", p.detection_error == 1,
              f"error={p.detection_error}")
        check("正确数为0", p.detection_correct == 0, f"correct={p.detection_correct}")

    # ---- 4. 步骤未完成周期 ----
    print("\n--- 步骤未完成周期（错误数+1） ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        p = make_processor()
        feed(p, ['Bottom', 'PVC-Glove'])           # 预备
        feed(p, ['Tray', 'PVC-Glove'])             # Tray放置
        feed(p, ['Bottom', 'Tray', 'PVC-Glove'])   # 未完成FPCB放置即Bottom回归
        check("未走完步骤结算 -> 错误数+1", p.detection_error == 1,
              f"error={p.detection_error}")
        check("正确数为0", p.detection_correct == 0)
        check("结算后回到INIT", p.current_state == 'INIT')

    # ---- 5. 错误去重（同类型手套错误每周期只报告一次） ----
    print("\n--- 手套错误去重 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        p = make_processor()
        feed(p, ['Bottom', 'PVC-Glove'])
        feed(p, ['Tray', 'PVC-Glove'])
        for _ in range(5):
            feed(p, ['Tray', 'No-Glove'])
        check("同类型错误只报告一次",
              'no_glove' in p._cycle_reported_errors and len(p._cycle_reported_errors) == 1)
        check("错误帧计数累计", p._cycle_error_counts.get('no_glove', 0) == 5,
              f"count={p._cycle_error_counts.get('no_glove')}")

    print("\n" + "=" * 60)
    print(f"  通过: {passed}  失败: {failed}  总计: {passed + failed}")
    print("=" * 60)
    return failed == 0


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("  站点6处理器（投板站-软板）状态机验证测试")
    print("=" * 60)
    ok = run_tests()
    sys.exit(0 if ok else 1)
