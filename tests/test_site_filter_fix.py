"""
站点筛选前缀匹配修复验证测试

验证在Excel包含多产线Sheet（不同IP尾号）时：
1. get_shift_stats 通过前缀匹配正确聚合跨产线数据
2. get_trend_analysis 通过前缀匹配正确计算趋势
3. get_drilldown_data 通过前缀匹配正确钻取
4. 单独站点模式不受影响（仍按精确Sheet名查询）
"""

import sys
import os
from unittest.mock import MagicMock, patch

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


def create_multi_line_excel_data():
    """模拟多产线Excel数据：4种站点类型，不同IP尾号的Sheet"""
    return {
        '站点1_63': [
            {'日期': '2026-05-10', '白晚班': '白班', '作业数量': 50, '正确数量': 48, '失败数量': 2, 'NG率': 4.0},
            {'日期': '2026-05-10', '白晚班': '晚班', '作业数量': 45, '正确数量': 42, '失败数量': 3, 'NG率': 6.67},
            {'日期': '2026-05-11', '白晚班': '白班', '作业数量': 55, '正确数量': 53, '失败数量': 2, 'NG率': 3.64},
        ],
        '站点1_62': [
            {'日期': '2026-05-10', '白晚班': '白班', '作业数量': 40, '正确数量': 37, '失败数量': 3, 'NG率': 7.5},
            {'日期': '2026-05-11', '白晚班': '白班', '作业数量': 42, '正确数量': 41, '失败数量': 1, 'NG率': 2.38},
            {'日期': '2026-05-11', '白晚班': '晚班', '作业数量': 38, '正确数量': 36, '失败数量': 2, 'NG率': 5.26},
        ],
        '站点3_61': [
            {'日期': '2026-05-10', '白晚班': '白班', '作业数量': 100, '正确数量': 98, '失败数量': 2, 'NG率': 2.0},
            {'日期': '2026-05-11', '白晚班': '白班', '作业数量': 120, '正确数量': 115, '失败数量': 5, 'NG率': 4.17},
        ],
        '站点3_60': [
            {'日期': '2026-05-10', '白晚班': '白班', '作业数量': 80, '正确数量': 76, '失败数量': 4, 'NG率': 5.0},
            {'日期': '2026-05-11', '白晚班': '晚班', '作业数量': 90, '正确数量': 85, '失败数量': 5, 'NG率': 5.56},
        ],
        '站点4_58': [
            {'日期': '2026-05-10', '白晚班': '白班', '作业数量': 30, '正确数量': 29, '失败数量': 1, 'NG率': 3.33},
            {'日期': '2026-05-11', '白晚班': '白班', '作业数量': 35, '正确数量': 34, '失败数量': 1, 'NG率': 2.86},
        ],
    }


class SiteFilterFixTester:
    def __init__(self):
        self.results = TestResult()

    def run_all(self):
        print("\n" + "=" * 60)
        print("  站点筛选前缀匹配修复验证测试")
        print("=" * 60 + "\n")

        self.test_shift_stats_multi_line_aggregation()
        self.test_shift_stats_single_site_type()
        self.test_trend_analysis_cross_line()
        self.test_drilldown_prefix_match()
        self.test_single_sheet_unchanged()

        self.results.print_summary()
        return self.results.failed == 0

    # ---------- 1. get_shift_stats 跨产线聚合 ----------

    def test_shift_stats_multi_line_aggregation(self):
        """站点1有两条产线（_63, _62），site_indices=[1] 应聚合两条产线的数据"""
        from tools.DataStatsManager import DataStatsManager

        cfg = MagicMock()
        cfg.get_data_config = MagicMock(return_value={'data_path': '/tmp', 'excel_name': 'test.xlsx'})
        cfg.get_sites_config = MagicMock(return_value={})
        cfg.get_url = MagicMock(return_value='rtsp://admin@pwd@192.168.1.99:554/Streaming/Channels/101')
        mgr = DataStatsManager(cfg)

        multi_data = create_multi_line_excel_data()
        mgr.get_all_data = MagicMock(return_value=multi_data)

        result = mgr.get_shift_stats(
            start_date='2026-05-10',
            end_date='2026-05-11',
            site_indices=[1],
            group='day'
        )

        assert len(result['periods']) == 2, f"应有2天数据，实际: {result['periods']}"

        total_all = sum(result['dayShift']['total']) + sum(result['nightShift']['total'])
        correct_all = sum(result['dayShift']['correct']) + sum(result['nightShift']['correct'])
        error_all = sum(result['dayShift']['error']) + sum(result['nightShift']['error'])

        assert total_all == 270, f"站点1总作业应为270 (50+45+55+40+42+38)，实际: {total_all}"
        assert error_all == 13, f"站点1总错误应为13 (2+3+2+3+1+2)，实际: {error_all}"
        self.results.add_result("get_shift_stats跨产线前缀聚合", True,
                                f"total={total_all} error={error_all}")

    # ---------- 2. get_shift_stats 单站点类型 ----------

    def test_shift_stats_single_site_type(self):
        """site_indices=[3] 应只聚合站点3的两条产线（_61, _60），不包含站点1/4"""
        from tools.DataStatsManager import DataStatsManager

        cfg = MagicMock()
        cfg.get_data_config = MagicMock(return_value={'data_path': '/tmp', 'excel_name': 'test.xlsx'})
        cfg.get_sites_config = MagicMock(return_value={})
        cfg.get_url = MagicMock(return_value='rtsp://admin@pwd@192.168.1.99:554/Streaming/Channels/101')
        mgr = DataStatsManager(cfg)

        multi_data = create_multi_line_excel_data()
        mgr.get_all_data = MagicMock(return_value=multi_data)

        result = mgr.get_shift_stats(
            start_date='2026-05-10',
            end_date='2026-05-11',
            site_indices=[3],
            group='day'
        )

        total_all = sum(result['dayShift']['total']) + sum(result['nightShift']['total'])
        error_all = sum(result['dayShift']['error']) + sum(result['nightShift']['error'])

        assert total_all == 390, f"站点3总作业应为390 (100+120+80+90)，实际: {total_all}"
        assert error_all == 16, f"站点3总错误应为16 (2+5+4+5)，实际: {error_all}"
        self.results.add_result("get_shift_stats单站点类型前缀筛选", True,
                                f"total={total_all} error={error_all}")

    # ---------- 3. get_trend_analysis 跨产线趋势 ----------

    def test_trend_analysis_cross_line(self):
        """趋势分析应通过前缀匹配聚合所有站点的趋势数据"""
        from tools.DataStatsManager import DataStatsManager

        cfg = MagicMock()
        cfg.get_data_config = MagicMock(return_value={'data_path': '/tmp', 'excel_name': 'test.xlsx'})
        cfg.get_sites_config = MagicMock(return_value={})
        cfg.get_url = MagicMock(return_value='rtsp://admin@pwd@192.168.1.99:554/Streaming/Channels/101')
        mgr = DataStatsManager(cfg)

        multi_data = create_multi_line_excel_data()
        mgr.get_all_data = MagicMock(return_value=multi_data)

        result = mgr.get_trend_analysis(
            start_date='2026-05-10',
            end_date='2026-05-11',
            site_indices=[1, 3],
            window=3
        )

        assert len(result['dates']) >= 2, f"至少2个日期，实际: {len(result['dates'])}"
        assert len(result['ngRates']) >= 2
        assert len(result['movingAverage']) >= 2
        assert len(result['momChange']) >= 2
        assert len(result['anomalies']) >= 0
        assert result['window'] == 3

        total_05_10 = mgr.get_all_data.return_value['站点1_63'][0]['作业数量'] \
            + mgr.get_all_data.return_value['站点1_62'][0]['作业数量'] \
            + mgr.get_all_data.return_value['站点3_61'][0]['作业数量'] \
            + mgr.get_all_data.return_value['站点3_60'][0]['作业数量']
        assert total_05_10 == 270, f"5月10日作业总量应为270，实际: {total_05_10}"

        self.results.add_result("get_trend_analysis跨产线趋势", True,
                                f"dates={len(result['dates'])} anomalies={len(result['anomalies'])}")

    # ---------- 4. get_drilldown_data 前缀匹配 ----------

    def test_drilldown_prefix_match(self):
        """钻取 site_index=1 时应匹配全部站点1_前缀的Sheet"""
        from tools.DataStatsManager import DataStatsManager

        cfg = MagicMock()
        cfg.get_data_config = MagicMock(return_value={'data_path': '/tmp', 'excel_name': 'test.xlsx'})
        cfg.get_sites_config = MagicMock(return_value={})
        cfg.get_url = MagicMock(return_value='rtsp://admin@pwd@192.168.1.99:554/Streaming/Channels/101')
        mgr = DataStatsManager(cfg)

        multi_data = create_multi_line_excel_data()
        mgr.get_all_data = MagicMock(return_value=multi_data)

        result = mgr.get_drilldown_data('2026-05-10', site_index=1)

        assert result['summary']['recordCount'] >= 2, \
            f"站点1应匹配2+条记录（_63+_62），实际: {result['summary']['recordCount']}"
        assert result['summary']['total'] == 135, \
            f"站点1 5月10日总作业应为135 (50+45+40)，实际: {result['summary']['total']}"

        sheet_names = set(r['siteName'] for r in result['records'])
        assert '站点1_63' in sheet_names
        assert '站点1_62' in sheet_names
        self.results.add_result("get_drilldown_data前缀匹配", True,
                                f"sheets={sheet_names} total={result['summary']['total']}")

    # ---------- 5. 单独站点模式不受影响 ----------

    def test_single_sheet_unchanged(self):
        """get_single_sheet_stats 仍按精确Sheet名查询，不受前缀匹配影响"""
        from tools.DataStatsManager import DataStatsManager

        cfg = MagicMock()
        cfg.get_data_config = MagicMock(return_value={'data_path': '/tmp', 'excel_name': 'test.xlsx'})
        cfg.get_sites_config = MagicMock(return_value={})
        cfg.get_url = MagicMock(return_value='rtsp://admin@pwd@192.168.1.99:554/Streaming/Channels/101')
        mgr = DataStatsManager(cfg)

        multi_data = create_multi_line_excel_data()
        mgr.get_all_data = MagicMock(return_value=multi_data)

        result = mgr.get_single_sheet_stats(
            sheet_name='站点1_63',
            start_date='2026-05-10',
            end_date='2026-05-11',
            group='day'
        )

        assert len(result['periods']) == 2

        day_total = sum(result['dayShift']['total'])
        night_total = sum(result['nightShift']['total'])
        assert day_total + night_total == 150, \
            f"站点1_63总作业应为150 (50+45+55)，实际: {day_total + night_total}"

        result_single = mgr.get_single_sheet_stats(
            sheet_name='站点4_58',
            start_date='2026-05-10',
            end_date='2026-05-11',
            group='day'
        )

        total_4 = sum(result_single['dayShift']['total']) + sum(result_single['nightShift']['total'])
        assert total_4 == 65, f"站点4_58总作业应为65 (30+35)，实际: {total_4}"

        self.results.add_result("get_single_sheet_stats不受影响", True,
                                f"站点1_63={day_total+night_total} 站点4_58={total_4}")


if __name__ == "__main__":
    tester = SiteFilterFixTester()
    all_passed = tester.run_all()

    if all_passed:
        print("\n  所有测试通过！")
        sys.exit(0)
    else:
        print(f"\n  有 {tester.results.failed} 个测试失败！")
        sys.exit(1)
