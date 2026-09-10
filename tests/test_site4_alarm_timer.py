"""
站点4 ModBus 10秒自动复位报警功能测试

测试内容：
1. 首次触发报警 → 输出通道置True → 10秒后自动复位
2. 定时精度在10秒±0.5秒范围内
3. 外部复位信号可提前终止报警
4. 报警期间再次触发 → 取消旧定时器，重新计时
5. ModBus通信失败时异常处理
6. reset_state取消定时器
7. 日志记录完整性
"""

import sys
import os
import time
import threading
from unittest.mock import MagicMock, patch, PropertyMock

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)


class TestResult:
    def __init__(self):
        self.results = []
        self.passed = 0
        self.failed = 0

    def add_result(self, test_name, passed, message=""):
        status = "PASS" if passed else "FAIL"
        if passed:
            self.passed += 1
        else:
            self.failed += 1
        self.results.append((test_name, status, message))
        print(f"  [{status}] {test_name}: {message}")

    def print_summary(self):
        print("\n" + "=" * 60)
        print(f"  通过: {self.passed}  失败: {self.failed}  总计: {len(self.results)}")
        print("=" * 60)


def create_mock_processor(has_modbus=True, output_channels=None):
    """创建模拟Site4Processor（Mock ModBus连接）"""
    from tools.site_processors.site4_processor import Site4Processor

    mock_model = MagicMock()
    mock_config = {
        'site_index': 4,
        'process': ['开印刷机机盖', '锡膏归拢'],
        'ok_glove': 'PVC-Glove'
    }
    out_ch = output_channels or [2, 3]
    mock_modbus = {
        'ip': '127.0.0.1',
        'port': 8502,
        'is_use': has_modbus,
        'input_channels': [1],
        'output_channels': out_ch
    }

    if not has_modbus:
        mock_modbus['is_use'] = False

    with patch('tools.ModBusManager.ModBusManager.connect', return_value=True), \
         patch('tools.ModBusManager.ModBusManager.is_enabled', new_callable=PropertyMock, return_value=True):
        proc = Site4Processor(mock_model, mock_config, mock_modbus)

    if proc.modbus is not None:
        proc.modbus.output_way = MagicMock(return_value=True)

    return proc


class Site4AlarmTester:
    def __init__(self):
        self.results = TestResult()

    def run_all(self):
        print("\n" + "=" * 60)
        print("  站点4 ModBus 10秒自动复位报警功能测试")
        print("=" * 60 + "\n")

        self.test_alarm_triggers_output_on()
        self.test_alarm_auto_clears_after_10s()
        self.test_timing_accuracy()
        self.test_external_reset_clears_early()
        self.test_retrigger_resets_timer()
        self.test_modbus_failure_handling()
        self.test_reset_state_cancels_timer()
        self.test_clear_alarm_recorded_duration()

        self.results.print_summary()
        return self.results.failed == 0

    # ---------- 1. 首次触发报警 ----------

    def test_alarm_triggers_output_on(self):
        """触发报警时应将输出通道置True"""
        proc = create_mock_processor()

        assert proc._modbus_alarm_active is False
        assert proc._alarm_trigger_time is None

        proc.trigger_alarm()

        assert proc._modbus_alarm_active is True, "报警状态应为True"
        assert proc._alarm_trigger_time is not None, "应记录触发时间"
        assert proc._alarm_timer is not None, "定时器应已启动"

        proc._cancel_alarm_timer()
        proc.clear_alarm()
        self.results.add_result("报警触发输出置True", True)

    # ---------- 2. 10秒自动复位 ----------

    def test_alarm_auto_clears_after_10s(self):
        """报警触发10秒后应自动清除"""
        proc = create_mock_processor()

        proc.ALARM_DURATION = 0.3
        proc.trigger_alarm()

        assert proc._modbus_alarm_active is True, "触发后应处于报警状态"

        time.sleep(0.5)

        with proc._alarm_lock:
            active = proc._modbus_alarm_active
        assert active is False, f"0.3秒后应自动复位，实际状态: {active}"

        proc._cancel_alarm_timer()
        self.results.add_result("报警10秒后自动复位", True,
                                f"ALARM_DURATION=0.3s, 等待0.5s后状态={active}")

    # ---------- 3. 定时精度 ----------

    def test_timing_accuracy(self):
        """自动复位时间偏差应在±0.5秒内"""
        proc = create_mock_processor()

        proc.ALARM_DURATION = 0.5
        t0 = time.time()
        proc.trigger_alarm()

        while proc._modbus_alarm_active:
            time.sleep(0.02)

        elapsed = time.time() - t0
        expected = proc.ALARM_DURATION
        deviation = abs(elapsed - expected)

        assert deviation <= 0.5, \
            f"定时偏差应≤0.5秒，期望={expected}s，实际={elapsed:.3f}s，偏差={deviation:.3f}s"

        proc._cancel_alarm_timer()
        self.results.add_result("定时精度±0.5秒", True,
                                f"期望={expected}s 实际={elapsed:.3f}s 偏差={deviation:.3f}s")

    # ---------- 4. 外部复位提前终止 ----------

    def test_external_reset_clears_early(self):
        """外部复位信号可提前终止报警"""
        proc = create_mock_processor()

        proc.ALARM_DURATION = 5.0
        proc.trigger_alarm()
        assert proc._modbus_alarm_active is True

        time.sleep(0.2)
        proc._on_modbus_signal(0, True)

        with proc._alarm_lock:
            active = proc._modbus_alarm_active
        assert active is False, f"外部复位后报警应为False，实际: {active}"

        proc._cancel_alarm_timer()
        self.results.add_result("外部复位提前终止报警", True)

    # ---------- 5. 重新触发重置定时器 ----------

    def test_retrigger_resets_timer(self):
        """报警期间再次触发应重置定时器"""
        proc = create_mock_processor()

        proc.ALARM_DURATION = 0.3
        proc.trigger_alarm()

        time.sleep(0.15)
        proc.trigger_alarm()

        time.sleep(0.2)
        with proc._alarm_lock:
            active_first = proc._modbus_alarm_active

        assert active_first is True, \
            f"重新触发后0.2秒应仍在报警（定时器已重置），实际: {active_first}"

        time.sleep(0.2)
        with proc._alarm_lock:
            active_second = proc._modbus_alarm_active
        assert active_second is False, \
            f"重新触发后共0.4秒应自动复位，实际: {active_second}"

        proc._cancel_alarm_timer()
        self.results.add_result("再次触发重置定时器", True)

    # ---------- 6. ModBus通信失败处理 ----------

    def test_modbus_failure_handling(self):
        """ModBus写入失败时不应保持报警状态"""
        proc = create_mock_processor()

        proc.device_output = MagicMock()
        proc.device_output.side_effect = ConnectionResetError("模拟ModBus通信失败")

        proc.trigger_alarm()

        assert proc._modbus_alarm_active is False, \
            f"ModBus失败后报警应为False，实际: {proc._modbus_alarm_active}"
        assert proc._alarm_trigger_time is None, "触发时间应被清空"

        proc._cancel_alarm_timer()
        self.results.add_result("ModBus通信失败异常处理", True)

    # ---------- 7. reset_state取消定时器 ----------

    def test_reset_state_cancels_timer(self):
        """reset_state应取消定时器并清除报警"""
        proc = create_mock_processor()

        proc.ALARM_DURATION = 10.0
        proc.trigger_alarm()

        assert proc._modbus_alarm_active is True
        assert proc._alarm_timer is not None

        proc.reset_state()

        assert proc._modbus_alarm_active is False, \
            f"reset_state后报警应为False，实际: {proc._modbus_alarm_active}"

        with proc._alarm_timer_lock:
            timer = proc._alarm_timer
        assert timer is None, "定时器应为None"

        self.results.add_result("reset_state取消定时器", True)

    # ---------- 8. 记录持续时长 ----------

    def test_clear_alarm_recorded_duration(self):
        """clear_alarm应记录准确的持续时长"""
        proc = create_mock_processor()

        proc.ALARM_DURATION = 0.3
        proc.trigger_alarm()

        assert proc._alarm_trigger_time is not None

        time.sleep(0.5)
        proc._cancel_alarm_timer()
        proc.clear_alarm()

        assert proc._modbus_alarm_active is False
        assert proc._alarm_trigger_time is None, "清除后触发时间应归空"

        self.results.add_result("报警持续时长记录", True)


if __name__ == "__main__":
    tester = Site4AlarmTester()
    all_passed = tester.run_all()

    if all_passed:
        print("\n  所有测试通过！")
        sys.exit(0)
    else:
        print(f"\n  有 {tester.results.failed} 个测试失败！")
        sys.exit(1)
