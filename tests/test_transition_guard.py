"""
状态机加固（阶段二：迁移确认 + 最短驻留）验证测试

测试内容：
1. TransitionGuard 单元测试（注入虚拟时钟）：
   - 条件需连续 confirm_frames 帧成立才确认
   - 条件中断立即清零，需重新攒满
   - 驻留期内 confirm 一律 False 且不累计计数
   - on_enter_state 刷新驻留计时并清空确认计数
   - reset 清空计数并重新开始驻留
   - 参数钳制（confirm_frames 最小1，dwell 最小0）
   - 不同迁移key计数相互独立
2. Site6Processor 集成测试：
   - 连续3帧确认后才发生状态迁移
   - 驻留期内禁止迁移，驻留结束后恢复
   - INIT阶段Bottom不攒SETTLE计数（条件带状态检查）
   - update_transition_guard_config 热更新重建确认器
"""

import sys
import os
import numpy as np
import torch
from unittest.mock import MagicMock, patch

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from tools.site_processors.transition_guard import TransitionGuard
from tools.site_processors import Site6Processor


class FakeClock:
    """虚拟时钟，用于控制驻留计时"""

    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t

    def advance(self, dt):
        self.t += dt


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


def make_processor(confirm_frames=3, min_dwell=0.5):
    """构造站点6处理器（关闭稳定观察层，状态机加固参数由用例指定）"""
    model = MagicMock()
    model.names = NAMES
    config = {
        'site_index': 6,
        'process': ['Tray放置', 'FPCB放置', '盖cover'],
        'ok_glove': 'PVC-Glove',
        'glove_check_enabled': True,
        'stable_filter_enabled': False,
        'transition_confirm_frames': confirm_frames,
        'transition_min_dwell': min_dwell,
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

    # ---- 1. 连续N帧确认 ----
    print("\n--- 连续N帧确认 ---")
    clock = FakeClock(10.0)
    g = TransitionGuard(confirm_frames=3, min_dwell_seconds=0, time_func=clock)
    check("第1帧成立不确认", g.confirm('A', True) is False)
    check("第2帧成立不确认", g.confirm('A', True) is False)
    check("第3帧连续成立确认通过", g.confirm('A', True) is True)
    check("确认后计数清零，重新从0攒", g.confirm('A', True) is False)

    # ---- 2. 条件中断清零 ----
    print("\n--- 条件中断清零 ---")
    g = TransitionGuard(confirm_frames=3, min_dwell_seconds=0, time_func=FakeClock(10.0))
    g.confirm('A', True)
    g.confirm('A', True)
    g.confirm('A', False)  # 中断
    check("中断后第1帧不确认", g.confirm('A', True) is False)
    check("中断后第2帧不确认", g.confirm('A', True) is False)
    check("中断后重新攒满3帧才确认", g.confirm('A', True) is True)

    # ---- 3. 最短驻留 ----
    print("\n--- 最短驻留 ---")
    clock = FakeClock(0.0)
    g = TransitionGuard(confirm_frames=1, min_dwell_seconds=0.5, time_func=clock)
    check("驻留期内confirm返回False", g.confirm('A', True) is False)
    clock.advance(0.4)
    check("驻留未到期仍返回False", g.confirm('A', True) is False)
    clock.advance(0.2)
    check("驻留到期后恢复确认", g.confirm('A', True) is True)

    # ---- 4. 驻留期内不累计计数 ----
    print("\n--- 驻留期内不累计计数 ---")
    clock = FakeClock(0.0)
    g = TransitionGuard(confirm_frames=3, min_dwell_seconds=0.5, time_func=clock)
    g.confirm('A', True)   # 驻留期，不累计
    g.confirm('A', True)   # 驻留期，不累计
    clock.advance(0.6)
    check("驻留期内的帧不计入，到期后仍需3帧(第1帧)", g.confirm('A', True) is False)
    check("第2帧", g.confirm('A', True) is False)
    check("第3帧确认", g.confirm('A', True) is True)

    # ---- 5. on_enter_state 刷新驻留并清空计数 ----
    print("\n--- on_enter_state ---")
    clock = FakeClock(10.0)
    g = TransitionGuard(confirm_frames=3, min_dwell_seconds=0.5, time_func=clock)
    g.confirm('A', True)
    g.confirm('A', True)
    clock.advance(1.0)
    g.on_enter_state()     # 进入新状态：清空计数+重新驻留
    check("迁移后确认计数被清空", g.confirm('A', True) is False)
    clock.advance(0.3)
    check("迁移后驻留期重新生效", g.confirm('A', True) is False)
    clock.advance(0.3)
    g.confirm('A', True)
    g.confirm('A', True)
    check("驻留结束后重新攒满可确认", g.confirm('A', True) is True)

    # ---- 6. reset ----
    print("\n--- reset ---")
    clock = FakeClock(10.0)
    g = TransitionGuard(confirm_frames=2, min_dwell_seconds=0.5, time_func=clock)
    g.confirm('A', True)
    g.reset()
    clock.advance(1.0)
    check("reset清空计数，需重新攒满", g.confirm('A', True) is False)
    check("reset后重新攒满可确认", g.confirm('A', True) is True)

    # ---- 7. 参数钳制 ----
    print("\n--- 参数钳制 ---")
    g = TransitionGuard(confirm_frames=0, min_dwell_seconds=-1.0)
    check("confirm_frames 钳制为最小1", g.confirm_frames == 1)
    check("min_dwell_seconds 钳制为最小0", g.min_dwell_seconds == 0.0)

    # ---- 8. 不同key计数独立 ----
    print("\n--- 不同key计数独立 ---")
    g = TransitionGuard(confirm_frames=2, min_dwell_seconds=0, time_func=FakeClock(10.0))
    g.confirm('A', True)
    g.confirm('B', True)
    check("key A 攒满2帧确认", g.confirm('A', True) is True)
    check("key B 计数不受A影响，仍需1帧", g.confirm('B', True) is True)

    # ---- 9. 集成：连续3帧确认后才迁移（站点6 INIT->READY） ----
    print("\n--- 集成：连续3帧确认后才迁移 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        clock = FakeClock(10.0)
        p = make_processor(confirm_frames=3, min_dwell=0)
        p.transition_guard = TransitionGuard(3, 0, time_func=clock)
        feed(p, ['PVC-Glove'])
        check("第1帧手套不迁移", p.current_state == 'INIT')
        feed(p, ['PVC-Glove'])
        check("第2帧手套不迁移", p.current_state == 'INIT')
        feed(p, ['Bottom'])   # 条件中断，计数清零
        feed(p, ['PVC-Glove'])
        check("中断后重新计数，不迁移", p.current_state == 'INIT')
        feed(p, ['PVC-Glove'])
        feed(p, ['PVC-Glove'])
        check("重新连续3帧后迁移到READY", p.current_state == 'READY')

    # ---- 10. 集成：驻留期内禁止迁移 ----
    print("\n--- 集成：驻留期内禁止迁移 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        clock = FakeClock(0.0)
        p = make_processor(confirm_frames=1, min_dwell=0.5)
        p.transition_guard = TransitionGuard(1, 0.5, time_func=clock)
        clock.advance(0.6)
        feed(p, ['PVC-Glove'])
        check("驻留外单帧确认迁移到READY", p.current_state == 'READY')
        clock.advance(0.1)
        feed(p, ['Tray', 'PVC-Glove'])
        check("驻留期内不迁移", p.current_state == 'READY')
        clock.advance(0.5)
        feed(p, ['Tray', 'PVC-Glove'])
        check("驻留结束后迁移到TRAY_PLACE", p.current_state == 'TRAY_PLACE')

    # ---- 11. 集成：INIT阶段Bottom不触发结算 ----
    print("\n--- 集成：INIT阶段Bottom不误结算 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        clock = FakeClock(10.0)
        p = make_processor(confirm_frames=1, min_dwell=0)
        p.transition_guard = TransitionGuard(1, 0, time_func=clock)
        for _ in range(5):
            feed(p, ['Bottom'])
        check("INIT持续Bottom仍停留在INIT", p.current_state == 'INIT')
        check("未产生错误结算", p.detection_error == 0, f"error={p.detection_error}")
        check("未产生正确结算", p.detection_correct == 0, f"correct={p.detection_correct}")

    # ---- 12. 集成：热更新重建确认器 ----
    print("\n--- 集成：update_transition_guard_config 热更新 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'):
        p = make_processor(confirm_frames=3, min_dwell=0.5)
        p.update_transition_guard_config({
            'transition_confirm_frames': 5,
            'transition_min_dwell': 1.0,
        })
        check("热更新后confirm_frames=5", p.transition_guard.confirm_frames == 5)
        check("热更新后min_dwell=1.0", p.transition_guard.min_dwell_seconds == 1.0)
        check("config同步更新", p.config.get('transition_confirm_frames') == 5)

    print("\n" + "=" * 60)
    print(f"  通过: {passed}  失败: {failed}  总计: {passed + failed}")
    print("=" * 60)
    return failed == 0


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("  状态机加固（迁移确认+最短驻留）验证测试")
    print("=" * 60)
    ok = run_tests()
    sys.exit(0 if ok else 1)
