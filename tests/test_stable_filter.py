"""
稳定观察层（阶段一时序滤波）专项测试

测试内容：
1. StableClassFilter 单元：出现确认（enter_frames）、消失确认（exit_frames）、
   抖动免疫、按类别覆盖参数、reset
2. StableCountFilter 单元：众数滤波吸收±1抖动、平票取小、reset
3. 站点6集成（滤波默认开启）：
   - 单帧误检不触发状态迁移（抗抖动）
   - 连续多帧稳定场景正常走完全流程并结算
   - 周期结算后滤波记忆被清空（新周期不被污染）

运行：.venv\\Scripts\\python.exe tests\\test_stable_filter.py
"""

import sys
import os
import numpy as np
import torch
from unittest.mock import MagicMock, patch

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from tools.site_processors.stable_filter import StableClassFilter, StableCountFilter
from tools.site_processors import Site6Processor


# ==================== 假检测帧构造（与 test_site6_processor.py 同款） ====================

class FakeBoxes:
    def __init__(self, detections):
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
    """构造滤波开启（默认参数 enter=3/exit=5/window=7）的站点6处理器"""
    model = MagicMock()
    model.names = NAMES
    config = {
        'site_index': 6,
        'process': ['Tray放置', 'FPCB放置', '盖cover'],
        'ok_glove': 'PVC-Glove',
        'glove_check_enabled': True,
        # 不传 stable_filter_enabled，验证默认开启
        # 状态机加固层用单帧确认+不驻留，避免干扰滤波层的喂帧时序
        'transition_confirm_frames': 1,
        'transition_min_dwell': 0,
    }
    modbus_config = {'ip': '127.0.0.1', 'port': 8234, 'is_use': False,
                     'input_channels': [0], 'output_channels': [0]}
    processor = Site6Processor(model, config, modbus_config)
    processor.video_logger = MagicMock()
    processor.video_logger.start_cycle.return_value = True
    return processor


def feed(processor, classes):
    """送入一帧检测结果，classes为类别名列表"""
    detections = [(CLS[c], [10, 10, 100, 100]) for c in classes]
    return processor.process({'raw_results': [FakeResult(detections)]})


def feed_n(processor, classes, n):
    """同一场景连续送入n帧，返回所有帧的处理结果列表"""
    results = []
    for _ in range(n):
        results.append(feed(processor, classes))
    return results


def feed_fpcb_in_tray_n(processor, fpcb_count, n):
    """连续n帧送入含Tray和指定数量Tray内FPCB的场景"""
    results = []
    for _ in range(n):
        detections = [(CLS['Tray'], [100, 100, 500, 500])]
        for i in range(fpcb_count):
            detections.append((CLS['FPCB'], [110 + i * 50, 110, 200 + i * 50, 200]))
        detections.append((CLS['PVC-Glove'], [10, 10, 90, 90]))
        results.append(processor.process({'raw_results': [FakeResult(detections)]}))
    return results


# ==================== 测试主体 ====================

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

    # ---- 1. StableClassFilter 单元 ----
    print("\n--- StableClassFilter 单元 ---")
    f = StableClassFilter(enter_frames=3, exit_frames=2)

    s = f.update(['Tray'])
    check("出现1帧不确认", 'Tray' not in s)
    s = f.update(['Tray'])
    check("出现2帧不确认", 'Tray' not in s)
    s = f.update(['Tray'])
    check("连续3帧确认出现", 'Tray' in s)

    s = f.update([])
    check("缺席1帧不确认消失", 'Tray' in s)
    s = f.update([])
    check("连续缺席2帧确认消失", 'Tray' not in s)

    # 抖动免疫：出现确认过程中断1帧，计数清零重新攒，但最终仍能确认
    f.reset()
    f.update(['Wipe']); f.update(['Wipe']); f.update([])
    s = f.update(['Wipe'])
    check("确认过程中抖动1帧，重新攒帧未满不确认", 'Wipe' not in s)
    f.update(['Wipe']); s = f.update(['Wipe'])
    check("抖动后重新攒满3帧确认", 'Wipe' in s)

    # 单次短闪现（不足enter帧）不会被确认
    f.reset()
    f.update(['Wipe']); f.update([]); s = f.update([])
    check("仅闪现1帧后不再出现，永不确认", 'Wipe' not in s)

    # 稳定后短暂漏检不翻掉（exit迟滞）
    f2 = StableClassFilter(enter_frames=1, exit_frames=3)
    f2.update(['IC'])
    s = f2.update([])
    check("稳定后短暂漏检1帧仍保持存在", 'IC' in s)
    s = f2.update(['IC'])
    check("漏检后恢复检测保持存在", 'IC' in s)

    # 按类别覆盖参数
    f3 = StableClassFilter(enter_frames=3, exit_frames=3,
                           overrides={'No-Glove': {'enter_frames': 1}})
    s = f3.update(['No-Glove', 'Tray'])
    check("类别覆盖：No-Glove 1帧即确认", 'No-Glove' in s)
    check("类别覆盖：Tray 仍按默认3帧", 'Tray' not in s)

    f3.reset()
    s = f3.update(['Tray'])
    check("reset清空记忆（Tray需重新攒3帧）", 'Tray' not in s)
    s = f3.update(['No-Glove'])
    check("reset后覆盖参数仍生效（No-Glove 1帧确认）", 'No-Glove' in s)

    # ---- 2. StableCountFilter 单元 ----
    print("\n--- StableCountFilter 单元 ---")
    cf = StableCountFilter(window=5)

    for v in [3, 3, 3]:
        r = cf.update('pcb', v)
    check("稳定序列返回原值", r == 3)

    r = cf.update('pcb', 4)   # 历史 [3,3,3,4] -> 众数3
    check("单帧+1抖动被吸收", r == 3)
    r = cf.update('pcb', 3)
    check("抖动后恢复", r == 3)

    # 真实变化：连续多帧新值后跟随
    for v in [4, 4, 4, 4]:
        r = cf.update('pcb', v)
    check("持续新值后滤波跟随（真实变化不丢失）", r == 4)

    # 平票取小（保守）
    cf2 = StableCountFilter(window=4)
    cf2.update('x', 2); cf2.update('x', 2)
    cf2.update('x', 3); r = cf2.update('x', 3)
    check("平票取较小值（保守）", r == 2)

    cf2.reset()
    r = cf2.update('x', 5)
    # reset后窗口仅[5] -> 众数5（window=4但历史只有1个样本）
    check("reset后从空窗口重新开始", r == 5)

    # ---- 3. 站点6集成：抗单帧误检 ----
    print("\n--- 站点6集成（滤波开启） ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        p = make_processor()
        check("默认启用稳定滤波", p.stable_filter_enabled is True)

        # 场景A：Bottom+Tray稳定存在，随后1帧闪现手套（误检）
        feed_n(p, ['Bottom', 'Tray'], 5)
        check("无手套时保持INIT", p.current_state == 'INIT')
        feed(p, ['Bottom', 'Tray', 'PVC-Glove'])   # 仅1帧手套
        check("单帧手套闪现不进入READY", p.current_state == 'INIT')

        # 场景B：手套持续出现 -> 确认进入READY
        results = feed_n(p, ['Bottom', 'Tray', 'PVC-Glove'], 3)
        check("手套连续3帧进入READY", p.current_state == 'READY')
        check("进入预备时process='预备'",
              any(r['process'] == '预备' for r in results))

        # 场景C：Bottom消失+Tray稳定 -> TRAY_PLACE
        feed_n(p, ['Tray', 'PVC-Glove'], 6)   # Bottom缺席需5帧确认
        check("Bottom稳定消失+Tray稳定进入TRAY_PLACE", p.current_state == 'TRAY_PLACE')

        # 场景D：单帧闪现2个FPCB不跳转，持续出现才跳转
        # （fpcb_in_tray 走众数滤波，单帧高值被窗口压制）
        feed(p, ['Tray', 'PVC-Glove'])  # 保持场景，穿插一帧普通帧
        detections_burst = [(CLS['Tray'], [100, 100, 500, 500]),
                            (CLS['FPCB'], [110, 110, 200, 200]),
                            (CLS['FPCB'], [260, 110, 350, 200]),
                            (CLS['PVC-Glove'], [10, 10, 90, 90])]
        p.process({'raw_results': [FakeResult(detections_burst)]})
        check("单帧2个FPCB闪现不跳转FPCB_PLACE", p.current_state == 'TRAY_PLACE')

        results = feed_fpcb_in_tray_n(p, 2, 6)
        check("2个FPCB稳定入Tray进入FPCB_PLACE", p.current_state == 'FPCB_PLACE')
        check("FPCB放置process正确",
              any(r['process'] == 'FPCB放置' for r in results))

        # 场景E：cover稳定出现 -> COVER
        feed_n(p, ['Tray', 'cover', 'PVC-Glove'], 6)
        check("cover稳定出现进入COVER", p.current_state == 'COVER')

        # 场景F：Bottom回归稳定 -> 结算回INIT，滤波记忆清空
        # 监听_settle_cycle调用时刻（结算后同一帧或后续帧可能立即重新进入READY，
        # 因此必须在结算瞬间断言）
        settle_info = {}
        orig_settle = p._settle_cycle

        def settle_probe(results):
            orig_settle(results)
            settle_info['state_after'] = p.current_state
            settle_info['total'] = p.detection_total
            settle_info['has_error'] = p.current_cycle_has_error

        p._settle_cycle = settle_probe
        before_total = p.detection_total
        # Bottom此前已缺席多帧（计数窗口内全0），需连续4帧才能让众数翻转为1
        feed_n(p, ['Bottom', 'Tray', 'PVC-Glove'], 5)
        check("Bottom回归触发结算", 'state_after' in settle_info)
        check("结算后状态回INIT", settle_info.get('state_after') == 'INIT')
        check("结算正确数+1", settle_info.get('total') == before_total + 1)
        check("结算后无错误标记", settle_info.get('has_error') is False)

        # 场景G：新周期滤波记忆已被清空——短暂手套闪现不触发预备
        p.reset_state()   # 隔离结算后多余帧可能触发的INIT->READY
        feed_n(p, ['Bottom', 'Tray'], 4)          # 空闲帧：无手套，窗口填满0
        feed(p, ['Bottom', 'Tray', 'PVC-Glove'])  # 单帧手套闪现
        check("新周期单帧手套闪现不进入READY（记忆已清空）", p.current_state == 'INIT')

    print(f"\n测试完成: {passed} 通过, {failed} 失败")
    return failed == 0


if __name__ == '__main__':
    success = run_tests()
    sys.exit(0 if success else 1)
