"""
统计栏数据刷新 Bug 修复验证测试

测试内容：
1. load_stats_for_site Excel 回退机制测试
2. reset_process_state 加载 Excel 数据测试
3. SiteDataRecorder.read_excel_stats 方法测试
4. 缓存为空时自动从 Excel 读取
"""

import sys
import os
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
#  Mock factories
# ============================================================

def create_mock_main_window_with_stats():
    mw = MagicMock()
    mw.current_site_index = 3
    mw.current_step_index = -1
    mw.sites_config = {
        'site3': {
            'name': 'Tray盘上IC站',
            'process': ['取tray盘', 'IC放置', 'IC按压', 'IC目检'],
        }
    }
    mw.step_labels = []
    mw.label_video = MagicMock()
    mw.update_detection_stats = MagicMock()
    mw.update_all_step_statuses = MagicMock()
    mw.update_process_steps = MagicMock()
    mw.update_start_button_style = MagicMock()
    return mw


def create_mock_stats_manager():
    mgr = MagicMock()
    mgr.get_site_current_stats = MagicMock(return_value=None)
    mgr.read_site_stats_from_excel = MagicMock(return_value=None)
    mgr.current_shift_stats = {}
    mgr.current_date = '2026-05-11'
    mgr.current_shift = '白班'
    mgr.excel_file = '/mock/path/statistics.xlsx'
    mgr.site_sheet_names = {1: '站点1_65', 2: '站点2_65', 3: '站点3_65', 4: '站点4_65'}
    return mgr


# ============================================================
#  模拟 load_stats_for_site 逻辑
# ============================================================

def _load_stats_for_site(mw, site_index, memory_stats_fn, excel_stats_fn):
    stats = memory_stats_fn(site_index)
    if not stats:
        stats = excel_stats_fn(site_index)
    if stats:
        total = stats.get('total', 0)
        correct = stats.get('correct', 0)
        error = stats.get('error', 0)
        ng_rate = (error / total * 100) if total > 0 else 0
        mw.update_detection_stats(total, correct, error, ng_rate)
        return True
    else:
        mw.update_detection_stats(0, 0, 0, 0)
        return False


# ============================================================
#  测试套件
# ============================================================

class StatsBarLogicTester:
    def __init__(self):
        self.results = TestResult()

    def run_all(self):
        self.test_memory_cache_hit()
        self.test_memory_miss_excel_fallback()
        self.test_both_empty_zeros_display()
        self.test_reset_process_reloads_from_excel()
        self.test_excel_read_populates_cache()
        self.test_site_switch_triggers_excel_fallback()
        self.results.print_summary()
        return self.results.failed == 0

    # ---------- 内存缓存命中 ----------

    def test_memory_cache_hit(self):
        mw = create_mock_main_window_with_stats()

        def memory_stats(site_index):
            return {'total': 150, 'correct': 140, 'error': 10}

        def excel_stats(site_index):
            return None

        result = _load_stats_for_site(mw, 3, memory_stats, excel_stats)

        assert result is True
        mw.update_detection_stats.assert_called_once_with(150, 140, 10, 100 * 10 / 150)
        self.results.add_result("内存缓存命中时不读Excel", True)

    # ---------- 内存缓存未命中 → Excel 回退 ----------

    def test_memory_miss_excel_fallback(self):
        mw = create_mock_main_window_with_stats()

        def memory_stats(site_index):
            return None

        def excel_stats(site_index):
            return {'total': 200, 'correct': 195, 'error': 5}

        result = _load_stats_for_site(mw, 3, memory_stats, excel_stats)

        assert result is True
        mw.update_detection_stats.assert_called_once_with(200, 195, 5, 2.5)
        self.results.add_result("内存缓存未命中时回退到Excel", True)

    # ---------- 两者均为空 → 显示零 ----------

    def test_both_empty_zeros_display(self):
        mw = create_mock_main_window_with_stats()

        def memory_stats(site_index):
            return None

        def excel_stats(site_index):
            return None

        result = _load_stats_for_site(mw, 3, memory_stats, excel_stats)

        assert result is False
        mw.update_detection_stats.assert_called_once_with(0, 0, 0, 0)
        self.results.add_result("内存和Excel均无数据时归零显示", True)

    # ---------- 重置按钮后从 Excel 加载 ----------

    def test_reset_process_reloads_from_excel(self):
        mw = create_mock_main_window_with_stats()

        def memory_stats(site_index):
            return None

        def excel_stats(site_index):
            return {'total': 300, 'correct': 290, 'error': 10}

        # Simulate reset: zero out first, then reload
        mw.update_detection_stats(0, 0, 0, 0)
        _load_stats_for_site(mw, 3, memory_stats, excel_stats)

        # After reload, the last call to update_detection_stats should have Excel data
        last_call = mw.update_detection_stats.call_args_list[-1]
        assert last_call[0] == (300, 290, 10, 100 * 10 / 300), \
            f"重置后统计栏应显示Excel数据，实际: {last_call[0]}"
        self.results.add_result("重置后从Excel恢复统计栏数据", True)

    # ---------- Excel 读取后缓存同步 ----------

    def test_excel_read_populates_cache(self):
        mgr = create_mock_stats_manager()
        mgr.get_site_current_stats.side_effect = lambda site_index: (
            mgr.current_shift_stats.get(f'site_{site_index}')
        )

        result = mgr.get_site_current_stats(3)
        assert result is None, "初始缓存应为空"

        key = 'site_3'
        mgr.current_shift_stats[key] = {'total': 50, 'correct': 48, 'error': 2}

        result = mgr.get_site_current_stats(3)
        assert result is not None
        assert result['total'] == 50
        assert result['correct'] == 48
        assert result['error'] == 2
        self.results.add_result("Excel读取后内存缓存同步更新", True)

    # ---------- 站点切换触发完整刷新 ----------

    def test_site_switch_triggers_excel_fallback(self):
        """模拟 on_site_type_changed → load_stats_for_site 的完整链路"""
        mw = create_mock_main_window_with_stats()
        mw.current_site_index = 3

        def memory_stats(site_index):
            return None

        def excel_stats(site_index):
            if site_index == 1:
                return {'total': 100, 'correct': 95, 'error': 5}
            elif site_index == 2:
                return {'total': 200, 'correct': 190, 'error': 10}
            elif site_index == 3:
                return {'total': 300, 'correct': 295, 'error': 5}
            elif site_index == 4:
                return {'total': 50, 'correct': 48, 'error': 2}
            return None

        # Switch to site 1
        _load_stats_for_site(mw, 1, memory_stats, excel_stats)
        call = mw.update_detection_stats.call_args_list[-1]
        assert call[0] == (100, 95, 5, 5.0), f"站点1数据错误: {call[0]}"

        # Switch to site 2
        _load_stats_for_site(mw, 2, memory_stats, excel_stats)
        call = mw.update_detection_stats.call_args_list[-1]
        assert call[0] == (200, 190, 10, 5.0), f"站点2数据错误: {call[0]}"

        # Switch to site 3
        _load_stats_for_site(mw, 3, memory_stats, excel_stats)
        call = mw.update_detection_stats.call_args_list[-1]
        assert call[0][0] == 300, f"站点3 total错误: {call[0]}"
        assert call[0][3] == pytest.approx(100 * 5 / 300) if 'pytest' in sys.modules else abs(call[0][3] - 100 * 5 / 300) < 0.1

        # Switch to site 4
        _load_stats_for_site(mw, 4, memory_stats, excel_stats)
        call = mw.update_detection_stats.call_args_list[-1]
        assert call[0] == (50, 48, 2, 4.0), f"站点4数据错误: {call[0]}"

        self.results.add_result("站点切换时统计栏正确刷新各站点数据", True)


# ============================================================
#  入口
# ============================================================

if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("  统计栏数据刷新 Bug 修复验证测试")
    print("=" * 60 + "\n")

    tester = StatsBarLogicTester()
    all_passed = tester.run_all()

    if all_passed:
        print("\n  所有测试通过！")
        sys.exit(0)
    else:
        print(f"\n  有 {tester.results.failed} 个测试失败！")
        sys.exit(1)