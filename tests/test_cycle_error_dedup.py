"""
错误周期去重功能(CycleErrorDedup)单元测试

验证 BaseSiteProcessor 中 check_cycle_error_dedup / reset_cycle_error_dedup /
get_cycle_error_summary 三个方法的正确性和稳定性。
"""

import sys
import os

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from unittest.mock import MagicMock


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


def create_processor():
    """创建一个最小化的 BaseSiteProcessor 子类实例用于测试"""
    from tools.site_processors.base_processor import BaseSiteProcessor

    class TestProcessor(BaseSiteProcessor):
        def process(self, result_data):
            return {'error': '', 'warning': '', 'process': '', 'frame': None}

    mock_model = MagicMock()
    mock_model.names = {0: 'PVC-Glove', 1: 'No-Glove', 2: 'PCB-Front'}
    config = {
        'name': 'test_site',
        'ok_glove': 'PVC-Glove',
        'process': ['步骤1', '步骤2'],
        'site_index': 99,
    }
    return TestProcessor(mock_model, config, modbus_config=None)


# ============================================================
#  测试用例
# ============================================================

def test_first_error_should_report(tr):
    """首次出现的错误类型应返回 should_report=True"""
    proc = create_processor()
    should_report, count = proc.check_cycle_error_dedup('no_glove')
    tr.add_result(
        "首次错误应报告",
        should_report is True and count == 1,
        f"should_report={should_report}, count={count}"
    )


def test_same_error_should_not_report_again(tr):
    """同一周期内相同错误类型第二次应返回 should_report=False"""
    proc = create_processor()
    proc.check_cycle_error_dedup('no_glove')
    should_report, count = proc.check_cycle_error_dedup('no_glove')
    tr.add_result(
        "同类型错误不重复报告",
        should_report is False and count == 2,
        f"should_report={should_report}, count={count}"
    )


def test_different_error_type_should_report(tr):
    """不同错误类型应各自独立报告"""
    proc = create_processor()
    r1, c1 = proc.check_cycle_error_dedup('no_glove')
    r2, c2 = proc.check_cycle_error_dedup('wrong_glove')
    tr.add_result(
        "不同错误类型各自独立报告",
        r1 is True and r2 is True and c1 == 1 and c2 == 1,
        f"no_glove: report={r1}, count={c1}; wrong_glove: report={r2}, count={c2}"
    )


def test_frame_count_accumulates(tr):
    """同一错误类型帧计数应持续累加"""
    proc = create_processor()
    counts = []
    for _ in range(5):
        _, c = proc.check_cycle_error_dedup('no_glove')
        counts.append(c)
    tr.add_result(
        "帧计数累加",
        counts == [1, 2, 3, 4, 5],
        f"counts={counts}"
    )


def test_reset_clears_dedup_state(tr):
    """reset_cycle_error_dedup 应清空所有去重状态"""
    proc = create_processor()
    proc.check_cycle_error_dedup('no_glove')
    proc.check_cycle_error_dedup('wrong_glove')
    proc.reset_cycle_error_dedup()

    # 重置后，同类型错误应重新报告
    r1, c1 = proc.check_cycle_error_dedup('no_glove')
    r2, c2 = proc.check_cycle_error_dedup('wrong_glove')
    tr.add_result(
        "重置后错误可重新报告",
        r1 is True and r2 is True and c1 == 1 and c2 == 1,
        f"no_glove: report={r1}, count={c1}; wrong_glove: report={r2}, count={c2}"
    )


def test_reset_state_includes_dedup_reset(tr):
    """reset_state 应同时重置去重状态"""
    proc = create_processor()
    proc.check_cycle_error_dedup('no_glove')
    proc.reset_state()

    r, c = proc.check_cycle_error_dedup('no_glove')
    tr.add_result(
        "reset_state 包含去重重置",
        r is True and c == 1,
        f"should_report={r}, count={c}"
    )


def test_error_summary_empty(tr):
    """无错误时汇总应为空字符串"""
    proc = create_processor()
    summary = proc.get_cycle_error_summary()
    tr.add_result(
        "无错误时汇总为空",
        summary == '',
        f"summary='{summary}'"
    )


def test_error_summary_single_type(tr):
    """单一错误类型汇总格式正确"""
    proc = create_processor()
    for _ in range(87):
        proc.check_cycle_error_dedup('no_glove')
    summary = proc.get_cycle_error_summary()
    tr.add_result(
        "单类型汇总格式",
        summary == '未佩戴手套(87帧)',
        f"summary='{summary}'"
    )


def test_error_summary_multiple_types(tr):
    """多错误类型汇总格式正确"""
    proc = create_processor()
    proc.check_cycle_error_dedup('no_glove')
    proc.check_cycle_error_dedup('no_glove')
    proc.check_cycle_error_dedup('wrong_glove')
    proc.check_cycle_error_dedup('suspect_glove')
    summary = proc.get_cycle_error_summary()
    # 验证包含所有类型
    has_no_glove = '未佩戴手套(2帧)' in summary
    has_wrong = '未正确佩戴手套(1帧)' in summary
    has_suspect = '疑似未正确佩戴手套(1帧)' in summary
    tr.add_result(
        "多类型汇总格式",
        has_no_glove and has_wrong and has_suspect,
        f"summary='{summary}'"
    )


def test_error_summary_unknown_type(tr):
    """未知错误类型应直接显示key"""
    proc = create_processor()
    proc.check_cycle_error_dedup('custom_error')
    summary = proc.get_cycle_error_summary()
    tr.add_result(
        "未知类型显示key",
        'custom_error(1帧)' in summary,
        f"summary='{summary}'"
    )


def test_dedup_after_reset_summary(tr):
    """重置后汇总应为空"""
    proc = create_processor()
    proc.check_cycle_error_dedup('no_glove')
    proc.reset_cycle_error_dedup()
    summary = proc.get_cycle_error_summary()
    tr.add_result(
        "重置后汇总为空",
        summary == '',
        f"summary='{summary}'"
    )


def test_multiple_cycles_independent(tr):
    """多个周期的去重状态应相互独立"""
    proc = create_processor()

    # 周期1
    r1, _ = proc.check_cycle_error_dedup('no_glove')
    r2, _ = proc.check_cycle_error_dedup('no_glove')
    proc.reset_cycle_error_dedup()

    # 周期2
    r3, _ = proc.check_cycle_error_dedup('no_glove')
    r4, _ = proc.check_cycle_error_dedup('no_glove')

    tr.add_result(
        "多周期去重独立",
        r1 is True and r2 is False and r3 is True and r4 is False,
        f"周期1: 首次={r1}, 重复={r2}; 周期2: 首次={r3}, 重复={r4}"
    )


def test_performance_many_calls(tr):
    """大量调用去重方法不应影响性能（<100ms for 10000 calls）"""
    import time
    proc = create_processor()
    start = time.time()
    for i in range(10000):
        proc.check_cycle_error_dedup('no_glove')
    elapsed = time.time() - start
    tr.add_result(
        "10000次调用性能",
        elapsed < 0.1,
        f"耗时={elapsed:.4f}s"
    )


# ============================================================
#  运行测试
# ============================================================

if __name__ == '__main__':
    tr = TestResult()
    print("=" * 60)
    print("  错误周期去重功能(CycleErrorDedup) 单元测试")
    print("=" * 60)

    test_first_error_should_report(tr)
    test_same_error_should_not_report_again(tr)
    test_different_error_type_should_report(tr)
    test_frame_count_accumulates(tr)
    test_reset_clears_dedup_state(tr)
    test_reset_state_includes_dedup_reset(tr)
    test_error_summary_empty(tr)
    test_error_summary_single_type(tr)
    test_error_summary_multiple_types(tr)
    test_error_summary_unknown_type(tr)
    test_dedup_after_reset_summary(tr)
    test_multiple_cycles_independent(tr)
    test_performance_many_calls(tr)

    tr.print_summary()
    sys.exit(1 if tr.failed > 0 else 0)
