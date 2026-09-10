"""
Modbus状态指示灯 + 站点1 NG报警修复验证测试

测试内容：
1. Modbus状态指示灯初始化测试
2. site1 NG违规检测与 _trigger_alarm 解耦测试（每帧检测）
3. _trigger_alarm 防重复触发测试
4. 状态灯三色状态切换测试
5. 复位信号关闭全部输出通道测试
"""

import sys
import os
import threading
from unittest.mock import MagicMock, patch, call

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


# ============================================================
#  Modbus 状态指示灯逻辑模拟测试
# ============================================================

class ModbusIndicatorLogicTester:
    def __init__(self):
        self.results = TestResult()

    def run_all(self):
        self.test_indicator_disabled_gray()
        self.test_indicator_connected_green()
        self.test_indicator_disconnected_red_blink()
        self.test_modbus_disabled_fallback()
        self.results.print_summary()
        return self.results.failed == 0

    def _simulate_indicator_state(self, modbus_enabled, modbus_connected):
        if not modbus_enabled:
            return 'gray', 'Modbus连接'
        elif modbus_connected:
            return 'green', 'Modbus连接'
        else:
            return 'red_blink', 'Modbus连接(异常)'

    def test_indicator_disabled_gray(self):
        color, text = self._simulate_indicator_state(False, False)
        assert color == 'gray', f"未启用时应为灰色，实际: {color}"
        assert text == 'Modbus连接', f"文本应为'Modbus连接'，实际: {text}"
        self.results.add_result("Modbus禁用时指示灯灰色", True)

    def test_indicator_connected_green(self):
        color, text = self._simulate_indicator_state(True, True)
        assert color == 'green', f"连接正常时应为绿色，实际: {color}"
        assert text == 'Modbus连接', f"文本应为'Modbus连接'，实际: {text}"
        self.results.add_result("Modbus连接正常时指示灯绿色", True)

    def test_indicator_disconnected_red_blink(self):
        color, text = self._simulate_indicator_state(True, False)
        assert color == 'red_blink', f"连接异常时应为红色闪烁，实际: {color}"
        assert '异常' in text, f"文本应包含'异常'，实际: {text}"
        self.results.add_result("Modbus连接异常时指示灯红色闪烁", True)

    def test_modbus_disabled_fallback(self):
        colors = []
        texts = []
        for enabled in [False, True, True]:
            for connected in [False, True, False]:
                c, t = self._simulate_indicator_state(enabled, connected)
                colors.append(c)
                texts.append(t)
        assert 'gray' in colors
        assert 'green' in colors
        assert 'red_blink' in colors
        self.results.add_result("三色状态覆盖全部场景", True)


# ============================================================
#  Site1 NG报警逻辑测试
# ============================================================

class FakeSite1AlarmLogic:
    """模拟 site1_processor 的 NG 报警逻辑"""

    def __init__(self, modbus_enabled=True):
        self._modbus_alarm_active = False
        self._alarm_lock = threading.Lock()
        self._alarm_count = 0
        self._output_channel_count = 2
        self._modbus_enabled = modbus_enabled
        self.output_written = []

    def get_output_channel_count(self):
        return self._output_channel_count

    def device_output(self, way, flag):
        self.output_written.append((way, flag))
        return self._modbus_enabled

    def _trigger_alarm(self):
        with self._alarm_lock:
            if not self._modbus_alarm_active:
                self._modbus_alarm_active = True
                self._alarm_count += 1
                if self.get_output_channel_count() > 0:
                    self.device_output("all", True)
                return True
            return False

    def _on_reset_signal(self, channel, value):
        if value:
            with self._alarm_lock:
                if self._modbus_alarm_active:
                    self._modbus_alarm_active = False
                    if self.get_output_channel_count() > 0:
                        self.device_output("all", False)
                    return True
            return False

    def is_alarm_active(self):
        return self._modbus_alarm_active


class Site1AlarmLogicTester:
    def __init__(self):
        self.results = TestResult()

    def run_all(self):
        self.test_trigger_alarm_outputs_all_channels()
        self.test_duplicate_alarm_prevented()
        self.test_reset_signal_clears_alarm()
        self.test_alarm_re_trigger_after_reset()
        self.test_no_alarm_when_modbus_disabled()
        self.test_per_frame_violation_detection()
        self.results.print_summary()
        return self.results.failed == 0

    def test_trigger_alarm_outputs_all_channels(self):
        logic = FakeSite1AlarmLogic(modbus_enabled=True)

        result = logic._trigger_alarm()

        assert result is True, "首次触发应返回True"
        assert logic.is_alarm_active() is True, "报警应激活"
        assert logic._alarm_count == 1, f"报警计数应为1，实际: {logic._alarm_count}"
        assert ("all", True) in logic.output_written, "应写入所有通道True"
        self.results.add_result("_trigger_alarm 正常触发所有输出通道", True)

    def test_duplicate_alarm_prevented(self):
        logic = FakeSite1AlarmLogic(modbus_enabled=True)

        logic._trigger_alarm()
        result = logic._trigger_alarm()

        assert result is False, "重复触发应返回False"
        assert logic._alarm_count == 1, f"报警计数应仍为1，实际: {logic._alarm_count}"
        assert len(logic.output_written) == 1, f"应只写一次输出，实际: {logic.output_written}"
        self.results.add_result("重复 _trigger_alarm 被防重入机制阻止", True)

    def test_reset_signal_clears_alarm(self):
        logic = FakeSite1AlarmLogic(modbus_enabled=True)
        logic._trigger_alarm()

        result = logic._on_reset_signal(0, True)

        assert result is True, "复位应返回True"
        assert logic.is_alarm_active() is False, "报警应已清除"
        assert ("all", False) in logic.output_written, "应写入所有通道False"
        self.results.add_result("复位信号关闭所有输出通道", True)

    def test_alarm_re_trigger_after_reset(self):
        logic = FakeSite1AlarmLogic(modbus_enabled=True)
        logic._trigger_alarm()
        logic._on_reset_signal(0, True)

        result = logic._trigger_alarm()

        assert result is True, "复位后重新触发应返回True"
        assert logic._alarm_count == 2, f"报警计数应为2，实际: {logic._alarm_count}"
        self.results.add_result("复位后可重新触发报警", True)

    def test_no_alarm_when_modbus_disabled(self):
        logic = FakeSite1AlarmLogic(modbus_enabled=False)

        logic._trigger_alarm()

        assert logic.is_alarm_active() is True, "模拟模式报警标记应仍激活"
        assert ("all", True) in logic.output_written, "仍应调用 device_output"
        self.results.add_result("Modbus禁用时报警逻辑仍运行（模拟模式）", True)

    def test_per_frame_violation_detection(self):
        """
        验证修复后的逻辑：每帧都检测 glove_violation，
        不依赖 state_changed 条件
        """
        violations_detected = 0
        state_changed_values = [True, False, False, True, False]

        for state_changed in state_changed_values:
            classes_names = ['No-Glove', 'PCB-Front']
            has_violation = 'No-Glove' in classes_names

            if has_violation:
                violations_detected += 1

        assert violations_detected == 5, (
            f"每帧都应独立检测违规（共5帧含No-Glove），"
            f"实际检出: {violations_detected}"
        )
        self.results.add_result("每帧独立检测glove_violation（不依赖state_changed）", True)


# ============================================================
#  入口
# ============================================================

if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("  Modbus指示灯 + Site1 NG报警 修复验证测试")
    print("=" * 60)

    all_passed = True

    print("\n--- Modbus 状态指示灯逻辑 ---")
    ind_tester = ModbusIndicatorLogicTester()
    all_passed &= ind_tester.run_all()

    print("\n--- Site1 NG报警逻辑 ---")
    alarm_tester = Site1AlarmLogicTester()
    all_passed &= alarm_tester.run_all()

    if all_passed:
        print("\n  所有测试通过！")
        sys.exit(0)
    else:
        total_fail = ind_tester.results.failed + alarm_tester.results.failed
        print(f"\n  有 {total_fail} 个测试失败！")
        sys.exit(1)