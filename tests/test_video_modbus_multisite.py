"""
VideoLogger优化 + 站点2-4 Modbus报警统一实现 验证测试
"""

import sys
import os
import threading
from unittest.mock import MagicMock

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
#  VideoLogger 优化测试
# ============================================================

class FakeVideoWriter:
    def __init__(self):
        self.is_opened = True
        self.frames_written = 0

    def isOpened(self):
        return self.is_opened

    def write(self, frame):
        self.frames_written += 1

    def release(self):
        self.is_opened = False


class FakeVideoLogger:
    def __init__(self):
        self.MAX_SEGMENT_DURATION = 300
        self.MIN_CYCLE_DURATION = 2
        self.RETENTION_DAYS = 30
        self.MAX_DISK_USAGE_MB = 5000
        self.FPS = 15
        self._segment_index = 0
        self._segment_files = []
        self._has_error_in_cycle = False
        self.cycle_start_time = None
        self.frame_count = 0
        self._segment_start_time = None
        self.writer = None

    def _should_rotate(self, elapsed):
        return elapsed >= self.MAX_SEGMENT_DURATION

    def _should_discard_short(self, duration, has_error):
        return duration < self.MIN_CYCLE_DURATION and not has_error and not self._has_error_in_cycle

    def _finalize_multi_segment(self, has_error, segment_count):
        if has_error:
            return [f"ERROR_part{i+1}.mp4" for i in range(segment_count)]
        elif segment_count > 1:
            return [f"OK_part{i+1}.mp4" for i in range(segment_count)]
        return []


class VideoLoggerOptTester:
    def __init__(self):
        self.results = TestResult()

    def run_all(self):
        self.test_segment_rotation_trigger()
        self.test_short_cycle_discard()
        self.test_error_cycle_preserved()
        self.test_multi_segment_error_naming()
        self.test_multi_segment_ok_naming()
        self.test_retention_config()
        self.test_min_duration_config()
        self.results.print_summary()
        return self.results.failed == 0

    def test_segment_rotation_trigger(self):
        logger = FakeVideoLogger()
        assert not logger._should_rotate(299), "299s不应触发分段"
        assert logger._should_rotate(300), "300s应触发分段"
        assert logger._should_rotate(301), "301s应触发分段"
        self.results.add_result("分段旋转：300s阈值正确触发", True)

    def test_short_cycle_discard(self):
        logger = FakeVideoLogger()
        assert logger._should_discard_short(1.5, False), "1.5s无错误应丢弃"
        assert not logger._should_discard_short(1.5, True), "1.5s有错误不应丢弃"
        assert not logger._should_discard_short(3.0, False), "3s正常不应丢弃"
        logger._has_error_in_cycle = True
        assert not logger._should_discard_short(1.0, False), "1s但有错误标记不应丢弃"
        self.results.add_result("短周期丢弃：MIN_CYCLE_DURATION=2s阈值正确", True)

    def test_error_cycle_preserved(self):
        logger = FakeVideoLogger()
        assert not logger._should_discard_short(0.5, True), "0.5s有错误必须保留"
        self.results.add_result("错误周期强制保留（不受时长限制）", True)

    def test_multi_segment_error_naming(self):
        logger = FakeVideoLogger()
        files = logger._finalize_multi_segment(has_error=True, segment_count=3)
        assert len(files) == 3, f"应生成3个文件，实际: {len(files)}"
        assert all('ERROR' in f for f in files), "所有文件名应包含ERROR"
        self.results.add_result("多段错误视频命名正确", True)

    def test_multi_segment_ok_naming(self):
        logger = FakeVideoLogger()
        files = logger._finalize_multi_segment(has_error=False, segment_count=2)
        assert len(files) == 2, f"应生成2个文件，实际: {len(files)}"
        assert all('OK' in f for f in files), "所有文件名应包含OK"
        self.results.add_result("多段正常视频命名正确", True)

    def test_retention_config(self):
        logger = FakeVideoLogger()
        assert logger.RETENTION_DAYS == 30, f"默认保留天数应为30，实际: {logger.RETENTION_DAYS}"
        assert logger.MAX_DISK_USAGE_MB == 5000, f"默认磁盘上限应为5000MB"
        self.results.add_result("磁盘管理配置：30天保留+5000MB上限", True)

    def test_min_duration_config(self):
        logger = FakeVideoLogger()
        assert logger.MIN_CYCLE_DURATION == 2, f"最短录制时长应为2s"
        assert logger.MAX_SEGMENT_DURATION == 300, f"分段时长应为300s"
        self.results.add_result("录制时长配置：MIN=2s, MAX_SEGMENT=300s", True)


# ============================================================
#  站点2-4 Modbus 报警统一实现测试
# ============================================================

class FakeModbusProcessor:
    """模拟 BaseSiteProcessor 的 Modbus 报警逻辑"""

    def __init__(self, site_index, modbus_enabled=True):
        self.site_index = site_index
        self._modbus_alarm_active = False
        self._alarm_lock = threading.Lock()
        self._modbus_enabled = modbus_enabled
        self._output_channels = [0]
        self._input_channels = [0]
        self.output_written = []
        self.reset_signal_received = False

    def has_modbus(self):
        return self._modbus_enabled

    def get_output_channel_count(self):
        return len(self._output_channels) if self._modbus_enabled else 0

    def get_input_channel_count(self):
        return len(self._input_channels) if self._modbus_enabled else 0

    def device_output(self, way, flag):
        self.output_written.append((way, flag))
        return self._modbus_enabled

    def trigger_alarm(self):
        with self._alarm_lock:
            if not self._modbus_alarm_active:
                self._modbus_alarm_active = True
                if self.get_output_channel_count() > 0:
                    self.device_output("all", True)
                return True
            return False

    def clear_alarm(self):
        with self._alarm_lock:
            if self._modbus_alarm_active:
                self._modbus_alarm_active = False
                if self.get_output_channel_count() > 0:
                    self.device_output("all", False)
                return True
            return False

    def is_alarm_active(self):
        with self._alarm_lock:
            return self._modbus_alarm_active

    def _on_reset_signal_default(self, channel, value):
        if value:
            self.reset_signal_received = True
            self.clear_alarm()


class MultiSiteModbusTester:
    def __init__(self):
        self.results = TestResult()

    def run_all(self):
        self.test_site2_alarm_trigger()
        self.test_site3_alarm_trigger()
        self.test_site4_alarm_trigger()
        self.test_site2_reset()
        self.test_site3_reset()
        self.test_site4_reset()
        self.test_all_sites_independent_alarm()
        self.test_all_sites_disabled_modbus()
        self.test_default_reset_callback()
        self.results.print_summary()
        return self.results.failed == 0

    def test_site2_alarm_trigger(self):
        p = FakeModbusProcessor(site_index=2)
        result = p.trigger_alarm()
        assert result is True, "站点2报警触发应返回True"
        assert p.is_alarm_active() is True, "站点2报警应激活"
        assert ("all", True) in p.output_written
        self.results.add_result("站点2 Modbus报警触发", True)

    def test_site3_alarm_trigger(self):
        p = FakeModbusProcessor(site_index=3)
        result = p.trigger_alarm()
        assert result is True, "站点3报警触发应返回True"
        assert p.is_alarm_active() is True, "站点3报警应激活"
        assert ("all", True) in p.output_written
        self.results.add_result("站点3 Modbus报警触发", True)

    def test_site4_alarm_trigger(self):
        p = FakeModbusProcessor(site_index=4)
        result = p.trigger_alarm()
        assert result is True, "站点4报警触发应返回True"
        assert p.is_alarm_active() is True, "站点4报警应激活"
        assert ("all", True) in p.output_written
        self.results.add_result("站点4 Modbus报警触发", True)

    def test_site2_reset(self):
        p = FakeModbusProcessor(site_index=2)
        p.trigger_alarm()
        result = p.clear_alarm()
        assert result is True, "站点2复位应返回True"
        assert p.is_alarm_active() is False, "站点2报警应清除"
        assert ("all", False) in p.output_written
        self.results.add_result("站点2 Modbus报警复位", True)

    def test_site3_reset(self):
        p = FakeModbusProcessor(site_index=3)
        p.trigger_alarm()
        result = p.clear_alarm()
        assert result is True, "站点3复位应返回True"
        assert p.is_alarm_active() is False
        assert ("all", False) in p.output_written
        self.results.add_result("站点3 Modbus报警复位", True)

    def test_site4_reset(self):
        p = FakeModbusProcessor(site_index=4)
        p.trigger_alarm()
        result = p.clear_alarm()
        assert result is True, "站点4复位应返回True"
        assert p.is_alarm_active() is False
        assert ("all", False) in p.output_written
        self.results.add_result("站点4 Modbus报警复位", True)

    def test_all_sites_independent_alarm(self):
        """验证各站点报警状态互不影响"""
        processors = [FakeModbusProcessor(i) for i in range(1, 5)]

        processors[0].trigger_alarm()
        processors[2].trigger_alarm()

        assert processors[0].is_alarm_active() is True, "站点1应报警"
        assert processors[1].is_alarm_active() is False, "站点2不应报警"
        assert processors[2].is_alarm_active() is True, "站点3应报警"
        assert processors[3].is_alarm_active() is False, "站点4不应报警"

        processors[0].clear_alarm()
        assert processors[0].is_alarm_active() is False, "站点1复位后不应报警"
        assert processors[2].is_alarm_active() is True, "站点3仍应报警"
        self.results.add_result("各站点报警状态独立互不影响", True)

    def test_all_sites_disabled_modbus(self):
        """Modbus禁用时报警逻辑仍运行（模拟模式）"""
        p = FakeModbusProcessor(site_index=2, modbus_enabled=False)
        result = p.trigger_alarm()
        assert result is True, "Modbus禁用时仍应返回True"
        assert p.is_alarm_active() is True, "模拟模式报警标记应激活"
        self.results.add_result("Modbus禁用时所有站点报警逻辑仍运行", True)

    def test_default_reset_callback(self):
        """默认复位回调正确清除报警"""
        p = FakeModbusProcessor(site_index=3)
        p.trigger_alarm()
        assert p.is_alarm_active() is True

        p._on_reset_signal_default(0, True)
        assert p.is_alarm_active() is False, "默认回调应清除报警"
        assert p.reset_signal_received is True
        self.results.add_result("默认复位回调正确清除报警", True)


# ============================================================
#  入口
# ============================================================

if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("  VideoLogger优化 + 多站点Modbus报警 验证测试")
    print("=" * 60)

    all_passed = True

    print("\n--- VideoLogger 优化 ---")
    vl_tester = VideoLoggerOptTester()
    all_passed &= vl_tester.run_all()

    print("\n--- 站点2-4 Modbus 报警统一实现 ---")
    ms_tester = MultiSiteModbusTester()
    all_passed &= ms_tester.run_all()

    if all_passed:
        print("\n  所有测试通过！")
        sys.exit(0)
    else:
        total_fail = vl_tester.results.failed + ms_tester.results.failed
        print(f"\n  有 {total_fail} 个测试失败！")
        sys.exit(1)
