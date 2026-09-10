"""
班次结算数据清零修复验证测试

测试内容：
1. SiteDataRecorder 结算回调注册/注销/通知机制
2. 处理器接收结算通知后计数器归零
3. DataStatsManager.settle_current_shift 清空缓存并通知处理器
4. 结算后新班次数据从零开始累积
5. 结算前旧班次数据正确写入 Excel
6. 多处理器注册与回调异常处理
7. 手动结算与自动结算的一致性
"""

import sys
import os
import tempfile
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
#  辅助函数
# ============================================================

def create_mock_processor():
    """创建模拟处理器，带计数器属性"""
    proc = MagicMock()
    proc.detection_total = 0
    proc.detection_correct = 0
    proc.detection_error = 0
    proc._stats_restored = True
    return proc


def create_mock_config():
    """创建模拟配置"""
    cfg = MagicMock()
    cfg.get_data_config = MagicMock(return_value={
        'data_path': tempfile.gettempdir(),
        'excel_name': 'test_settlement.xlsx'
    })
    cfg.get_sites_config = MagicMock(return_value={
        'site1': {'name': '站点1', 'model_path': './model/test.pt'},
        'site2': {'name': '站点2', 'model_path': './model/test.pt'},
        'site3': {'name': '站点3', 'model_path': './model/test.pt'},
        'site4': {'name': '站点4', 'model_path': './model/test.pt'},
    })
    cfg.get_modbus_config = MagicMock(return_value={
        'ip': '192.168.1.7', 'port': 8234, 'is_use': False,
        'input_channels': [0], 'output_channels': [0]
    })
    cfg.get_url = MagicMock(return_value='rtsp://admin:pwd@192.168.1.65:554/Streaming/Channels/101')
    return cfg


# ============================================================
#  测试类
# ============================================================

class ShiftSettlementTester:
    def __init__(self):
        self.results = TestResult()

    def run_all(self):
        print("\n" + "=" * 60)
        print("  班次结算数据清零修复验证测试")
        print("=" * 60 + "\n")

        self.test_callback_registration()
        self.test_callback_unregistration()
        self.test_callback_notification_resets_counters()
        self.test_multiple_processors_notified()
        self.test_callback_exception_handling()
        self.test_settle_clears_cache_and_notifies()
        self.test_new_shift_starts_from_zero()
        self.test_old_shift_data_preserved_in_excel()
        self.test_force_settle_triggers_notification()
        self.test_restore_stats_registers_callback()
        self.test_stats_restored_blocked_after_reset()

        self.results.print_summary()
        return self.results.failed == 0

    # ---------- 1. 回调注册 ----------

    def test_callback_registration(self):
        from tools.DataStatsManager import SiteDataRecorder

        SiteDataRecorder._settlement_callbacks.clear()

        called = []

        def cb():
            called.append(True)

        SiteDataRecorder.register_settlement_callback(cb)
        assert len(SiteDataRecorder._settlement_callbacks) == 1, \
            f"注册后回调数应为1，实际: {len(SiteDataRecorder._settlement_callbacks)}"

        SiteDataRecorder.register_settlement_callback(cb)
        assert len(SiteDataRecorder._settlement_callbacks) == 1, \
            f"重复注册应去重，回调数应为1，实际: {len(SiteDataRecorder._settlement_callbacks)}"

        SiteDataRecorder._settlement_callbacks.clear()
        self.results.add_result("回调注册与去重", True)

    # ---------- 2. 回调注销 ----------

    def test_callback_unregistration(self):
        from tools.DataStatsManager import SiteDataRecorder

        SiteDataRecorder._settlement_callbacks.clear()

        def cb1():
            pass

        def cb2():
            pass

        SiteDataRecorder.register_settlement_callback(cb1)
        SiteDataRecorder.register_settlement_callback(cb2)
        assert len(SiteDataRecorder._settlement_callbacks) == 2

        SiteDataRecorder.unregister_settlement_callback(cb1)
        assert len(SiteDataRecorder._settlement_callbacks) == 1, \
            f"注销后回调数应为1，实际: {len(SiteDataRecorder._settlement_callbacks)}"
        assert cb2 in SiteDataRecorder._settlement_callbacks

        SiteDataRecorder.unregister_settlement_callback(cb1)
        assert len(SiteDataRecorder._settlement_callbacks) == 1, \
            "重复注销不应影响"

        SiteDataRecorder._settlement_callbacks.clear()
        self.results.add_result("回调注销", True)

    # ---------- 3. 通知触发计数器重置 ----------

    def test_callback_notification_resets_counters(self):
        from tools.DataStatsManager import SiteDataRecorder

        SiteDataRecorder._settlement_callbacks.clear()

        proc = create_mock_processor()
        proc.detection_total = 500
        proc.detection_correct = 480
        proc.detection_error = 20

        reset_called = []

        def on_settled():
            proc.detection_total = 0
            proc.detection_correct = 0
            proc.detection_error = 0
            reset_called.append(True)

        SiteDataRecorder.register_settlement_callback(on_settled)
        SiteDataRecorder._notify_settlement()

        assert len(reset_called) == 1, "回调应被调用一次"
        assert proc.detection_total == 0, f"total应为0，实际: {proc.detection_total}"
        assert proc.detection_correct == 0, f"correct应为0，实际: {proc.detection_correct}"
        assert proc.detection_error == 0, f"error应为0，实际: {proc.detection_error}"

        SiteDataRecorder._settlement_callbacks.clear()
        self.results.add_result("结算通知触发计数器归零", True)

    # ---------- 4. 多处理器通知 ----------

    def test_multiple_processors_notified(self):
        from tools.DataStatsManager import SiteDataRecorder

        SiteDataRecorder._settlement_callbacks.clear()

        procs = [create_mock_processor() for _ in range(3)]
        for i, p in enumerate(procs):
            p.detection_total = 100 * (i + 1)

        reset_count = [0]

        for p in procs:
            def make_cb(proc):
                def cb():
                    proc.detection_total = 0
                    reset_count[0] += 1
                return cb
            SiteDataRecorder.register_settlement_callback(make_cb(p))

        SiteDataRecorder._notify_settlement()

        assert reset_count[0] == 3, f"三个回调都应执行，实际: {reset_count[0]}"
        for p in procs:
            assert p.detection_total == 0, f"处理器total应为0，实际: {p.detection_total}"

        SiteDataRecorder._settlement_callbacks.clear()
        self.results.add_result("多处理器同时接收结算通知", True)

    # ---------- 5. 回调异常处理 ----------

    def test_callback_exception_handling(self):
        from tools.DataStatsManager import SiteDataRecorder

        SiteDataRecorder._settlement_callbacks.clear()

        normal_called = []

        def faulty_cb():
            raise RuntimeError("模拟回调异常")

        def normal_cb():
            normal_called.append(True)

        SiteDataRecorder.register_settlement_callback(faulty_cb)
        SiteDataRecorder.register_settlement_callback(normal_cb)

        try:
            SiteDataRecorder._notify_settlement()
            no_exception = True
        except Exception:
            no_exception = False

        assert no_exception, "回调异常不应向外传播"
        assert len(normal_called) == 1, "正常回调应仍然执行"

        SiteDataRecorder._settlement_callbacks.clear()
        self.results.add_result("回调异常隔离", True)

    # ---------- 6. settle_current_shift 清空缓存并通知 ----------

    def test_settle_clears_cache_and_notifies(self):
        try:
            import openpyxl
            _has_openpyxl = True
        except ImportError:
            _has_openpyxl = False

        from tools.DataStatsManager import DataStatsManager, SiteDataRecorder

        SiteDataRecorder._settlement_callbacks.clear()

        notification_called = []

        def on_settle():
            notification_called.append(True)

        SiteDataRecorder.register_settlement_callback(on_settle)

        cfg = create_mock_config()
        mgr = DataStatsManager(cfg)
        mgr.current_shift_stats['site_3'] = {'total': 100, 'correct': 95, 'error': 5}
        mgr.current_shift = '白班'
        mgr.current_date = '2026-05-14'

        if _has_openpyxl:
            with patch('openpyxl.load_workbook') as mock_load, \
                 patch('openpyxl.Workbook') as mock_workbook_cls:
                mock_wb = MagicMock()
                mock_load.return_value = mock_wb
                mock_wb.sheetnames = []

                result = mgr.settle_current_shift()

                assert result is True
                assert len(mgr.current_shift_stats) == 0, \
                    f"结算后current_shift_stats应为空，实际: {mgr.current_shift_stats}"
                assert len(notification_called) >= 1, \
                    f"应触发结算通知，实际触发次数: {len(notification_called)}"
        else:
            self.results.add_result("settle_current_shift清空缓存并通知", False,
                                    "openpyxl未安装，跳过此测试")
            SiteDataRecorder._settlement_callbacks.clear()
            return

        SiteDataRecorder._settlement_callbacks.clear()
        self.results.add_result("settle_current_shift清空缓存并通知", True)

    # ---------- 7. 新班次从零开始 ----------

    def test_new_shift_starts_from_zero(self):
        """模拟：结算后处理器计数器归零 → 新作业 → 数据从0开始累积"""
        try:
            import openpyxl
            _has_openpyxl = True
        except ImportError:
            _has_openpyxl = False

        from tools.DataStatsManager import DataStatsManager, SiteDataRecorder

        SiteDataRecorder._settlement_callbacks.clear()

        cfg = create_mock_config()
        mgr = DataStatsManager(cfg)
        SiteDataRecorder.init(mgr)
        mgr.current_shift_stats['site_3'] = {'total': 100, 'correct': 95, 'error': 5}

        proc_mock = create_mock_processor()
        proc_mock.detection_total = 100
        proc_mock.detection_correct = 95
        proc_mock.detection_error = 5

        def on_settle():
            proc_mock.detection_total = 0
            proc_mock.detection_correct = 0
            proc_mock.detection_error = 0

        SiteDataRecorder.register_settlement_callback(on_settle)

        if _has_openpyxl:
            # 结算
            with patch('openpyxl.load_workbook') as mock_load, \
                 patch('openpyxl.Workbook') as mock_workbook_cls:
                mock_wb = MagicMock()
                mock_load.return_value = mock_wb
                mock_wb.sheetnames = []
                mgr.settle_current_shift()
        else:
            mgr.current_shift_stats.clear()
            SiteDataRecorder._notify_settlement()

        assert proc_mock.detection_total == 0, "结算后处理器total应归零"
        assert len(mgr.current_shift_stats) == 0, "结算后缓存为空"

        # 新班次：新作业
        proc_mock.detection_total += 1
        proc_mock.detection_correct += 1
        mgr.record_stats(3, proc_mock.detection_total,
                         proc_mock.detection_correct, proc_mock.detection_error)

        stats = mgr.get_site_current_stats(3)
        assert stats is not None
        assert stats['total'] == 1, f"新班次第一个作业total应为1，实际: {stats['total']}"
        assert stats['correct'] == 1
        assert stats['error'] == 0

        # 第二个作业
        proc_mock.detection_total += 1
        proc_mock.detection_error += 1
        mgr.record_stats(3, proc_mock.detection_total,
                         proc_mock.detection_correct, proc_mock.detection_error)

        stats = mgr.get_site_current_stats(3)
        assert stats['total'] == 2, f"第二个作业后total应为2，实际: {stats['total']}"
        assert stats['correct'] == 1
        assert stats['error'] == 1

        SiteDataRecorder._settlement_callbacks.clear()
        self.results.add_result("新班次数据从零开始累积", True)

    # ---------- 8. 旧班次数据保留在 Excel ----------

    def test_old_shift_data_preserved_in_excel(self):
        """验证结算时旧班次数据正确写入Excel，不会丢失"""
        try:
            import openpyxl
            _has_openpyxl = True
        except ImportError:
            _has_openpyxl = False

        from tools.DataStatsManager import DataStatsManager, SiteDataRecorder

        SiteDataRecorder._settlement_callbacks.clear()

        cfg = create_mock_config()
        mgr = DataStatsManager(cfg)
        SiteDataRecorder.init(mgr)
        mgr.current_date = '2026-05-14'
        mgr.current_shift = '白班'
        mgr.current_shift_stats['site_3'] = {'total': 150, 'correct': 140, 'error': 10}
        mgr.site_sheet_names[3] = '站点3_65'

        if not _has_openpyxl:
            self.results.add_result("旧班次数据正确写入Excel", False,
                                    "openpyxl未安装，跳过此测试")
            SiteDataRecorder._settlement_callbacks.clear()
            return

        with patch('openpyxl.load_workbook') as mock_load, \
             patch('openpyxl.Workbook') as mock_workbook_cls, \
             patch('os.path.exists', return_value=True):
            mock_wb = MagicMock()
            mock_ws = MagicMock()
            mock_wb.sheetnames = ['站点3_65']
            mock_wb.__getitem__.return_value = mock_ws
            mock_ws.max_row = 2
            mock_load.return_value = mock_wb

            mgr.settle_current_shift()

            mock_wb.save.assert_called_once()
            assert mock_ws.cell.call_count >= 5, \
                f"至少应写入5个单元格，实际调用: {mock_ws.cell.call_count}"

        SiteDataRecorder._settlement_callbacks.clear()
        self.results.add_result("旧班次数据正确写入Excel", True)

    # ---------- 9. force_settle_now 触发通知 ----------

    def test_force_settle_triggers_notification(self):
        try:
            import openpyxl
            _has_openpyxl = True
        except ImportError:
            _has_openpyxl = False

        from tools.DataStatsManager import DataStatsManager, SiteDataRecorder

        SiteDataRecorder._settlement_callbacks.clear()

        notification_called = []

        def on_settle():
            notification_called.append(True)

        SiteDataRecorder.register_settlement_callback(on_settle)

        cfg = create_mock_config()
        mgr = DataStatsManager(cfg)
        mgr.current_shift_stats['site_3'] = {'total': 50, 'correct': 48, 'error': 2}

        if _has_openpyxl:
            with patch('openpyxl.load_workbook') as mock_load, \
                 patch('openpyxl.Workbook') as mock_workbook_cls:
                mock_wb = MagicMock()
                mock_load.return_value = mock_wb
                mock_wb.sheetnames = []

                result = mgr.force_settle_now()

                assert result is True
                assert len(notification_called) >= 1, \
                    f"手动强制结算应触发回调，实际: {len(notification_called)}"
        else:
            self.results.add_result("手动强制结算触发通知", False,
                                    "openpyxl未安装，跳过此测试")
            SiteDataRecorder._settlement_callbacks.clear()
            return

        SiteDataRecorder._settlement_callbacks.clear()
        self.results.add_result("手动强制结算触发通知", True)

    # ---------- 10. restore_stats 注册回调 ----------

    def test_restore_stats_registers_callback(self):
        from tools.DataStatsManager import SiteDataRecorder

        SiteDataRecorder._settlement_callbacks.clear()

        mgr_mock = MagicMock()
        mgr_mock.get_site_current_stats.return_value = None
        SiteDataRecorder.init(mgr_mock)

        from tools.site_processors.base_processor import BaseSiteProcessor

        class TestProcessor(BaseSiteProcessor):
            def process(self, result_data):
                return {'error': '', 'warning': '', 'process': '', 'frame': None}

        cfg = {'site_index': 3, 'process': [], 'ok_glove': 'PVC-Glove'}
        proc = TestProcessor(MagicMock(), cfg)
        proc.restore_stats()

        assert len(SiteDataRecorder._settlement_callbacks) == 1, \
            f"restore_stats应注册一个结算回调，实际: {len(SiteDataRecorder._settlement_callbacks)}"
        assert proc._on_shift_settled in SiteDataRecorder._settlement_callbacks, \
            "应注册 _on_shift_settled 方法"

        SiteDataRecorder._settlement_callbacks.clear()
        self.results.add_result("restore_stats自动注册结算回调", True)

    # ---------- 11. _on_shift_settled 重置后 _stats_restored 为 False ----------

    def test_stats_restored_blocked_after_reset(self):
        from tools.DataStatsManager import SiteDataRecorder

        SiteDataRecorder._settlement_callbacks.clear()

        mgr_mock = MagicMock()
        mgr_mock.get_site_current_stats.return_value = None
        SiteDataRecorder.init(mgr_mock)

        from tools.site_processors.base_processor import BaseSiteProcessor

        class TestProcessor(BaseSiteProcessor):
            def process(self, result_data):
                return {'error': '', 'warning': '', 'process': '', 'frame': None}

        cfg = {'site_index': 3, 'process': [], 'ok_glove': 'PVC-Glove'}
        proc = TestProcessor(MagicMock(), cfg)

        assert proc._stats_restored is False
        proc.restore_stats()
        assert proc._stats_restored is True

        proc.detection_total = 500
        proc._on_shift_settled()

        assert proc.detection_total == 0, "结算后total应归零"
        assert proc._stats_restored is False, "结算后_stats_restored应为False"

        SiteDataRecorder._settlement_callbacks.clear()
        self.results.add_result("_on_shift_settled重置_stats_restored标志", True)


# ============================================================
#  入口
# ============================================================

if __name__ == "__main__":
    tester = ShiftSettlementTester()
    all_passed = tester.run_all()

    if all_passed:
        print("\n  所有测试通过！")
        sys.exit(0)
    else:
        print(f"\n  有 {tester.results.failed} 个测试失败！")
        sys.exit(1)
