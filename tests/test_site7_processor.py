"""
站点7处理器（CCD检测站）状态机验证测试

测试内容：
1. 工厂注册：get_site_processor(7) 返回 Site7Processor
2. 正常周期：新PCB->预备 -> CCD->CCD检测 -> CCD消失->PCB目检
   -> 右下停留>=20s+正反面 -> 左下->PCB过账 -> PCB离场结算，正确数+1
3. NG周期-停留不足：右下停留<20s即过账，错误数+1
4. NG周期-缺反面：停留期只见正面，错误数+1
5. 异常终止：目检中PCB直接离场（未经过账），错误数+1
6. 黑屏容错：连续空帧不误触发CCD消失迁移
7. 轨迹换ID容错：遮挡断轨后新track_id出现不误重置周期
8. tracked结算：完整周期以PCB轨迹leave事件结算，正确数+1
9. 防误结算：过账后短暂消失(<丢失去抖窗口)重现不结算不重复计数
10. 防CCD闪变：CCD短暂缺席(<ccd_lost_confirm_frames)不迁移到PCB目检
"""

import sys
import os
import numpy as np
import torch
from unittest.mock import MagicMock, patch

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from tools.site_processors import get_site_processor, Site7Processor


class FakeClock:
    """可注入的虚拟时钟"""

    def __init__(self, t=1000.0):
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
        self.id = None  # 无track_id：处理器自动降级回计数逻辑


class FakeResult:
    def __init__(self, detections, shape=(1440, 2560)):
        self.boxes = FakeBoxes(detections)
        self.orig_shape = shape

    def plot(self, conf=False):
        return np.zeros((self.orig_shape[0], self.orig_shape[1], 3), dtype=np.uint8)


# 模型类别映射（与 site7-v8n-20260805.pt 一致）
NAMES = {0: 'CCD', 1: 'PCB-Front', 2: 'PCB-Back',
         3: 'PVC-Glove', 4: 'No-Finger-Glove', 5: 'No-Glove'}
CLS = {v: k for k, v in NAMES.items()}

# 区域坐标（像素，画面2560x1440）
# 右下目检停留区：中心cx=0.55(>0.45) cy=0.85(>0.75)
BR = [1300, 1100, 1520, 1350]
# 左下过账区：中心cx=0.30(<0.45) cy=0.89(>0.75)
BL = [700, 1200, 840, 1360]
# CCD（画面顶部）
CCD_BOX = [1450, 150, 1620, 300]
GLOVE = [500, 1300, 700, 1440]


def make_processor(inspect_min_seconds=20.0, ccd_lost_confirm_frames=1):
    model = MagicMock()
    model.names = NAMES
    config = {
        'site_index': 7,
        'process': ['CCD检测', 'PCB目检', 'PCB过账'],
        'ok_glove': 'PVC-Glove',
        'glove_check_enabled': True,
        # 本测试为单帧喂入验证状态机逻辑，关闭稳定观察层与多帧确认；
        # 时序滤波/迁移确认的多帧行为由专用测试与标准视频回放覆盖
        'stable_filter_enabled': False,
        'transition_confirm_frames': 1,
        'transition_min_dwell': 0,
        'inspect_min_seconds': inspect_min_seconds,
        # CCD缺席确认默认置1保持单帧语义；防闪变多帧行为由用例10单独覆盖
        'ccd_lost_confirm_frames': ccd_lost_confirm_frames,
    }
    modbus_config = {'ip': '127.0.0.1', 'port': 8234, 'is_use': False,
                     'input_channels': [0], 'output_channels': [0]}
    processor = Site7Processor(model, config, modbus_config)
    # 替换视频记录器，避免测试写真实视频
    processor.video_logger = MagicMock()
    processor.video_logger.start_cycle.return_value = True
    return processor


def feed(p, classes, pcb_box=None):
    """送入一帧检测结果；PCB类别使用pcb_box坐标，其余类别用固定背景坐标"""
    detections = []
    face = None
    for c in classes:
        if c in ('PCB-Front', 'PCB-Back'):
            face = c
            continue
        detections.append((CLS[c], GLOVE if c == 'PVC-Glove' else CCD_BOX))
    if pcb_box is not None and face is not None:
        detections.append((CLS[face], pcb_box))
    return p.process({'raw_results': [FakeResult(detections)]})


def feed_empty(p):
    """送入空帧（无任何检出）"""
    return p.process({'raw_results': [FakeResult([])]})


def make_feed_tracked(p):
    """构造tracked模式喂帧函数（带track_id，PCB类别使用pcb_box坐标）"""

    def feed_tracked(tid, classes, pcb_box=None):
        detections = []
        ids = []
        for c in classes:
            if c in ('PCB-Front', 'PCB-Back'):
                if pcb_box is not None:
                    detections.append((CLS[c], pcb_box))
                    ids.append(tid)
                continue
            detections.append((CLS[c], GLOVE if c == 'PVC-Glove' else CCD_BOX))
            ids.append(tid + 100 if c == 'PVC-Glove' else tid)
        res = FakeResult(detections)
        res.boxes.id = torch.tensor(ids, dtype=torch.int32)
        return p.process({'raw_results': [res]})

    return feed_tracked


def run_to_inspect(p):
    """把状态机驱动到PCB_INSPECT：新PCB出现->CCD出现->CCD消失"""
    feed(p, ['PVC-Glove', 'PCB-Front'], BR)          # 新PCB -> 预备
    feed(p, ['PVC-Glove', 'CCD', 'PCB-Front'], BR)   # CCD -> CCD检测
    feed(p, ['PVC-Glove', 'PCB-Front'], BR)          # CCD消失 -> PCB目检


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
        p = get_site_processor(7, MagicMock(names=NAMES), {
            'site_index': 7, 'process': ['CCD检测', 'PCB目检', 'PCB过账'],
            'ok_glove': 'PVC-Glove', 'glove_check_enabled': True,
            'stable_filter_enabled': False,
            'transition_confirm_frames': 1, 'transition_min_dwell': 0},
            {'ip': '127.0.0.1', 'port': 8234, 'is_use': False,
             'input_channels': [0], 'output_channels': [0]})
    check("get_site_processor(7) 返回 Site7Processor", isinstance(p, Site7Processor))

    # ---- 2. 正常周期（停留25s+正反面，正确数+1） ----
    print("\n--- 正常周期（正确数+1） ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'), \
         patch('tools.site_processors.site7_processor.time') as mock_time:
        clock = FakeClock()
        mock_time.time = clock
        p = make_processor()
        check("初始为INIT", p.current_state == 'INIT')

        run_to_inspect(p)
        check("CCD消失后进入PCB目检", p.current_state == 'PCB_INSPECT')

        # 右下停留25s：前半正面，后半反面
        feed(p, ['PVC-Glove', 'PCB-Front'], BR)
        clock.advance(12.0)
        feed(p, ['PVC-Glove', 'PCB-Front'], BR)
        clock.advance(13.0)
        feed(p, ['PVC-Glove', 'PCB-Back'], BR)
        check("停留时长累计约25s", abs(p._inspect_dwell_seconds - 25.0) < 0.5,
              f"实际={p._inspect_dwell_seconds:.2f}")
        check("正反面均已观察", p._seen_front and p._seen_back)

        # PCB移到左下 -> 过账
        feed(p, ['PVC-Glove', 'PCB-Front'], BL)
        check("移到左下进入PCB过账", p.current_state == 'PCB_PASS')

        # PCB离场（降级模式缺席窗口PASS_ABSENT_FRAMES帧）-> 结算
        for _ in range(p.PASS_ABSENT_FRAMES + 1):
            clock.advance(0.04)
            feed(p, ['PVC-Glove'])
        check("PCB离场后回到INIT", p.current_state == 'INIT')
        check("统计 总计1/正确1/错误0",
              p.detection_total == 1 and p.detection_correct == 1 and p.detection_error == 0,
              f"实际 总计{p.detection_total} 正确{p.detection_correct} 错误{p.detection_error}")

    # ---- 3. NG周期：停留不足20秒 ----
    print("\n--- NG周期：停留不足（错误数+1） ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'), \
         patch('tools.site_processors.site7_processor.time') as mock_time:
        clock = FakeClock()
        mock_time.time = clock
        p = make_processor()
        run_to_inspect(p)
        feed(p, ['PVC-Glove', 'PCB-Front'], BR)
        clock.advance(5.0)
        feed(p, ['PVC-Glove', 'PCB-Back'], BR)
        clock.advance(5.0)
        # 仅停留10s即过账
        feed(p, ['PVC-Glove', 'PCB-Front'], BL)
        check("停留不足仍进入过账", p.current_state == 'PCB_PASS')
        check("周期已标记错误", p.current_cycle_has_error or p.detection_error > 0)
        for _ in range(p.PASS_ABSENT_FRAMES + 1):
            clock.advance(0.04)
            feed(p, ['PVC-Glove'])
        check("结算 总计1/正确0/错误1",
              p.detection_total == 1 and p.detection_correct == 0 and p.detection_error == 1,
              f"实际 总计{p.detection_total} 正确{p.detection_correct} 错误{p.detection_error}")

    # ---- 4. NG周期：未出现反面 ----
    print("\n--- NG周期：未出现反面（错误数+1） ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'), \
         patch('tools.site_processors.site7_processor.time') as mock_time:
        clock = FakeClock()
        mock_time.time = clock
        p = make_processor()
        run_to_inspect(p)
        feed(p, ['PVC-Glove', 'PCB-Front'], BR)
        clock.advance(25.0)
        feed(p, ['PVC-Glove', 'PCB-Front'], BR)  # 全程仅正面
        feed(p, ['PVC-Glove', 'PCB-Front'], BL)
        for _ in range(p.PASS_ABSENT_FRAMES + 1):
            clock.advance(0.04)
            feed(p, ['PVC-Glove'])
        check("结算 总计1/正确0/错误1",
              p.detection_total == 1 and p.detection_correct == 0 and p.detection_error == 1,
              f"实际 总计{p.detection_total} 正确{p.detection_correct} 错误{p.detection_error}")

    # ---- 5. 异常终止：目检中PCB直接离场 ----
    print("\n--- 异常终止：目检中PCB离场（错误数+1） ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'), \
         patch('tools.site_processors.site7_processor.time') as mock_time:
        clock = FakeClock()
        mock_time.time = clock
        p = make_processor()
        run_to_inspect(p)
        feed(p, ['PVC-Glove', 'PCB-Front'], BR)
        clock.advance(3.0)
        # PCB直接离场（无过账），缺席帧数达到认定窗口
        for _ in range(p.INSPECT_ABSENT_FRAMES + 1):
            clock.advance(0.04)
            feed(p, ['PVC-Glove'])
        check("异常终止后回到INIT", p.current_state == 'INIT')
        check("结算 总计1/正确0/错误1",
              p.detection_total == 1 and p.detection_correct == 0 and p.detection_error == 1,
              f"实际 总计{p.detection_total} 正确{p.detection_correct} 错误{p.detection_error}")

    # ---- 6. 黑屏容错：连续空帧不误触发CCD消失 ----
    print("\n--- 黑屏容错 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'), \
         patch('tools.site_processors.site7_processor.time') as mock_time:
        clock = FakeClock()
        mock_time.time = clock
        p = make_processor()
        feed(p, ['PVC-Glove', 'PCB-Front'], BR)
        feed(p, ['PVC-Glove', 'CCD', 'PCB-Front'], BR)
        check("处于CCD检测状态", p.current_state == 'CCD_DETECT')
        for _ in range(10):
            clock.advance(0.04)
            feed_empty(p)
        check("连续空帧后仍停留在CCD检测（未误判CCD消失）", p.current_state == 'CCD_DETECT')
        feed(p, ['PVC-Glove', 'CCD', 'PCB-Front'], BR)
        check("恢复检出后状态不受影响", p.current_state == 'CCD_DETECT')

    # ---- 7. 轨迹换ID容错（tracked模式） ----
    print("\n--- 轨迹换ID容错 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'), \
         patch('tools.site_processors.site7_processor.time') as mock_time:
        clock = FakeClock()
        mock_time.time = clock
        p = make_processor()
        feed_t = make_feed_tracked(p)

        # enter事件需轨迹连续存在 min_age_frames(3) 帧，每个ID喂入3帧
        for _ in range(2):
            feed_t(1, ['PVC-Glove', 'PCB-Front'], BR)       # 新PCB(tid=1) -> 预备
        feed_t(1, ['PVC-Glove', 'CCD', 'PCB-Front'], BR)    # -> CCD检测
        feed_t(1, ['PVC-Glove', 'CCD', 'PCB-Front'], BR)    # tid=1 enter广播，采纳为当前PCB
        check("tracked模式进入CCD检测", p.current_state == 'CCD_DETECT')
        check("当前PCB轨迹为tid=1", p._pcb_track_id == 1)
        # 遮挡断轨后轨迹换ID为2（模拟ByteTrack重新分配）
        for _ in range(3):
            feed_t(2, ['PVC-Glove', 'CCD', 'PCB-Front'], BR)
        check("轨迹换ID不误重置状态", p.current_state == 'CCD_DETECT')
        check("当前PCB轨迹已更新为新ID", p._pcb_track_id == 2)

    # ---- 8. tracked模式完整周期：轨迹leave事件结算（正确数+1） ----
    print("\n--- tracked结算（轨迹leave驱动） ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'), \
         patch('tools.site_processors.site7_processor.time') as mock_time:
        clock = FakeClock()
        mock_time.time = clock
        p = make_processor()
        feed_t = make_feed_tracked(p)

        for _ in range(3):
            feed_t(1, ['PVC-Glove', 'PCB-Front'], BR)       # tid=1 enter -> 预备
        feed_t(1, ['PVC-Glove', 'CCD', 'PCB-Front'], BR)    # -> CCD检测
        feed_t(1, ['PVC-Glove', 'PCB-Front'], BR)           # CCD消失 -> PCB目检
        check("tracked进入PCB目检", p.current_state == 'PCB_INSPECT')

        # 右下停留25s+正反面
        feed_t(1, ['PVC-Glove', 'PCB-Front'], BR)
        clock.advance(12.0)
        feed_t(1, ['PVC-Glove', 'PCB-Front'], BR)
        clock.advance(13.0)
        feed_t(1, ['PVC-Glove', 'PCB-Back'], BR)
        feed_t(1, ['PVC-Glove', 'PCB-Front'], BL)           # -> PCB过账
        check("tracked进入PCB过账", p.current_state == 'PCB_PASS')

        # PCB离场：leave需连续丢失max_lost_frames(15)帧后广播 -> 结算
        for _ in range(17):
            clock.advance(0.04)
            feed_t(1, ['PVC-Glove'])
        check("轨迹leave后回到INIT", p.current_state == 'INIT')
        check("统计 总计1/正确1/错误0",
              p.detection_total == 1 and p.detection_correct == 1 and p.detection_error == 0,
              f"实际 总计{p.detection_total} 正确{p.detection_correct} 错误{p.detection_error}")

    # ---- 9. 防误结算：过账后短暂消失重现不结算不重复计数 ----
    print("\n--- 防误结算（短暂消失重现） ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'), \
         patch('tools.site_processors.site7_processor.time') as mock_time:
        clock = FakeClock()
        mock_time.time = clock
        p = make_processor()
        feed_t = make_feed_tracked(p)

        for _ in range(3):
            feed_t(1, ['PVC-Glove', 'PCB-Front'], BR)
        feed_t(1, ['PVC-Glove', 'CCD', 'PCB-Front'], BR)
        feed_t(1, ['PVC-Glove', 'PCB-Front'], BR)
        feed_t(1, ['PVC-Glove', 'PCB-Front'], BR)
        clock.advance(25.0)
        feed_t(1, ['PVC-Glove', 'PCB-Back'], BR)
        feed_t(1, ['PVC-Glove', 'PCB-Front'], BL)
        check("已进入PCB过账", p.current_state == 'PCB_PASS')

        # 短暂消失8帧（<max_lost_frames的leave去抖窗口，如翻面/遮挡）
        for _ in range(8):
            clock.advance(0.04)
            feed_t(1, ['PVC-Glove'])
        check("短暂消失未触发结算", p.current_state == 'PCB_PASS' and p.detection_total == 0)

        # 同一轨迹重现（tid=1）：仍在过账，不重复开周期
        for _ in range(3):
            feed_t(1, ['PVC-Glove', 'PCB-Front'], BL)
        check("重现后仍处过账且未计数", p.current_state == 'PCB_PASS'
              and p.detection_total == 0 and p._pcb_track_id == 1,
              f"state={p.current_state} total={p.detection_total} tid={p._pcb_track_id}")

    # ---- 10. 防CCD闪变：短暂缺席不迁移到PCB目检 ----
    print("\n--- 防CCD闪变 ---")
    with patch('tools.DataStatsManager.SiteDataRecorder.record'), \
         patch('tools.site_processors.site7_processor.time') as mock_time:
        clock = FakeClock()
        mock_time.time = clock
        # 使用生产默认值 ccd_lost_confirm_frames=10
        p = make_processor(ccd_lost_confirm_frames=10)
        feed(p, ['PVC-Glove', 'PCB-Front'], BR)
        feed(p, ['PVC-Glove', 'CCD', 'PCB-Front'], BR)
        check("处于CCD检测状态", p.current_state == 'CCD_DETECT')

        # CCD短暂缺席6帧（手遮挡/检测抖动）后恢复 -> 不应迁移
        for _ in range(6):
            clock.advance(0.04)
            feed(p, ['PVC-Glove', 'PCB-Front'], BR)
        check("CCD短暂缺席不闪变到目检", p.current_state == 'CCD_DETECT')
        feed(p, ['PVC-Glove', 'CCD', 'PCB-Front'], BR)
        check("CCD恢复后缺席计数清零", p.current_state == 'CCD_DETECT'
              and p._ccd_absent_streak == 0)

        # CCD持续缺席达到阈值 -> 正常迁移
        for _ in range(10):
            clock.advance(0.04)
            feed(p, ['PVC-Glove', 'PCB-Front'], BR)
        check("CCD持续缺席达到阈值后进入目检", p.current_state == 'PCB_INSPECT')

    print("\n" + "=" * 48)
    print(f"测试完成: {passed} passed, {failed} failed")

    # 测试结果写入项目根目录 test_results.log
    with open(os.path.join(project_root, 'test_results.log'), 'a', encoding='utf-8') as f:
        f.write(f"[test_site7_processor] {passed} passed, {failed} failed\n")

    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(run_tests())
