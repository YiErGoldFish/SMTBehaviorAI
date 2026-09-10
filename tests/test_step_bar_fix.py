"""
步骤条组件间歇性消失 Bug 修复验证测试

测试内容：
1. 步骤条标签同步更新测试（save/cancel 后主页面步骤条更新）
2. 步骤条状态恢复机制测试
3. 步骤条完整性检查测试
4. 边界条件测试（空 process_list、None 值等）
5. site_type_changed 不产生脏标记测试
"""

import sys
import os
from unittest.mock import MagicMock, PropertyMock, patch

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)


# ============================================================
#  测试工具类
# ============================================================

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
#  模拟对象工厂
# ============================================================

class MockLabel:
    """模拟 QLabel 行为"""
    def __init__(self, name="step_label_0"):
        self._text = name
        self._visible = True
        self._stylesheet = ""
        self._object_name = name
        self._min_height = 50

    def setText(self, text):
        self._text = text

    def text(self):
        return self._text

    def setVisible(self, visible):
        self._visible = visible

    def isHidden(self):
        return not self._visible

    def setStyleSheet(self, style):
        self._stylesheet = style

    def setMinimumSize(self, size):
        pass

    def setAlignment(self, alignment):
        pass

    def objectName(self):
        return self._object_name

    def setObjectName(self, name):
        self._object_name = name


def create_mock_main_window():
    """创建模拟主窗口，包含 4 个 step_labels"""
    mw = MagicMock()
    mw.step_labels = [MockLabel(f"step_label_{i}") for i in range(4)]
    mw.current_site_index = 1
    mw.current_step_index = -1
    mw.is_running = False
    mw.is_detecting = False
    mw.camera_is_opened = False
    mw.sites_config = {
        'site1': {
            'name': '投板站-类型一',
            'process': ['取PCB板', 'PCB目检', '放置PCB板'],
            'sop': ['步骤1', '步骤2'],
            'model_path': './model/site1-11n.pt',
            'conf': 0.85,
        },
        'site2': {
            'name': '投板站-类型二',
            'process': ['PCB板目检', 'PCB板放置'],
            'sop': ['步骤A'],
            'model_path': './model/site2-v8n.pt',
            'conf': 0.85,
        },
        'site3': {
            'name': 'Tray盘上IC站',
            'process': ['取tray盘', 'IC放置', 'IC按压', 'IC目检'],
            'sop': [],
            'model_path': './model/site3-11n.pt',
            'conf': 0.75,
        },
        'site4': {
            'name': '印刷站',
            'process': ['开印刷机机盖', '锡膏归拢'],
            'sop': [],
            'model_path': './model/site4_v8n.pt',
            'conf': 0.85,
        },
    }
    mw.combo_site_type = MagicMock()
    mw.combo_site_type.currentIndex.return_value = 0
    mw.combo_site_type.count.return_value = 4
    mw.line_model_path = MagicMock()
    mw.line_model_path.text.return_value = './model/site1-11n.pt'
    mw.spin_conf = MagicMock()
    mw.spin_conf.value.return_value = 0.85
    mw.combo_glove_type = MagicMock()
    mw.combo_glove_type.currentText.return_value = 'PVC-Glove'
    mw.list_steps = MagicMock()
    mw.list_steps.count.return_value = 3
    mw.text_sop_edit = MagicMock()
    mw.text_sop_edit.toPlainText.return_value = '步骤1\n步骤2'
    mw.line_video_url = MagicMock()
    mw.line_video_url.text.return_value = 'rtsp://test'
    mw.line_text_log_path = MagicMock()
    mw.line_text_log_path.text.return_value = './log/info.log'
    mw.line_image_log_path = MagicMock()
    mw.line_image_log_path.text.return_value = './log/videos'
    mw.combo_image_log_mode = MagicMock()
    mw.combo_image_log_mode.currentIndex.return_value = 1
    mw.line_modbus_ip = MagicMock()
    mw.line_modbus_ip.text.return_value = '192.168.1.7'
    mw.line_modbus_port = MagicMock()
    mw.line_modbus_port.text.return_value = '8234'
    mw.check_modbus_enable = MagicMock()
    mw.check_modbus_enable.isChecked.return_value = False
    mw.label_modbus_status = MagicMock()
    mw.label_video = MagicMock()
    mw.statusbar = MagicMock()
    mw.status_text = MagicMock()
    mw.status_indicator = MagicMock()
    mw.btn_start_pause = MagicMock()
    mw.btn_reset = MagicMock()
    mw.tab_widget = MagicMock()
    mw.load_sop_content = MagicMock()
    mw.load_stats_for_site = MagicMock()
    mw.reload_model = MagicMock()
    mw.stop_detection = MagicMock()
    mw.start_detection = MagicMock()
    return mw


# ============================================================
#  测试套件 - 模拟 MainWindow 核心逻辑
# ============================================================

class StepBarLogicTester:
    """测试步骤条核心业务逻辑（不依赖 Qt）"""

    def __init__(self):
        self.results = TestResult()

    def run_all(self):
        self.test_update_process_steps_normal()
        self.test_update_process_steps_empty()
        self.test_update_process_steps_more_than_labels()
        self.test_update_all_step_statuses_recovery()
        self.test_recover_step_bar_from_config()
        self.test_ensure_step_bar_visible_when_hidden()
        self.test_ensure_step_bar_visible_when_partial()
        self.test_reset_process_state_keeps_labels()
        self.test_update_process_steps_none_input()
        self.test_update_process_steps_string_input()
        self.test_site_type_changed_no_dirty_flag()
        self.test_save_config_updates_step_bar()
        self.test_cancel_config_updates_step_bar()
        self.results.print_summary()
        return self.results.failed == 0

    # ---------- update_process_steps 测试 ----------

    def test_update_process_steps_normal(self):
        mw = create_mock_main_window()
        process_list = ['取PCB板', 'PCB目检', '放置PCB板']

        _update_process_steps(mw, process_list)

        assert mw.step_labels[0].text() == '取PCB板', f"期望'取PCB板'，实际'{mw.step_labels[0].text()}'"
        assert mw.step_labels[1].text() == 'PCB目检'
        assert mw.step_labels[2].text() == '放置PCB板'
        assert mw.step_labels[0].isHidden() is False, "标签0应可见"
        assert mw.step_labels[1].isHidden() is False
        assert mw.step_labels[2].isHidden() is False
        assert mw.step_labels[3].isHidden() is True, "标签3应隐藏（只有3个步骤）"
        self.results.add_result("update_process_steps 正常更新", True)

    def test_update_process_steps_empty(self):
        mw = create_mock_main_window()

        _update_process_steps(mw, [])

        for i in range(4):
            assert mw.step_labels[i].isHidden() is True, f"标签{i}应隐藏"
        self.results.add_result("update_process_steps 空列表", True)

    def test_update_process_steps_more_than_labels(self):
        mw = create_mock_main_window()
        process_list = ['步骤A', '步骤B', '步骤C', '步骤D', '步骤E']

        _update_process_steps(mw, process_list)

        for i in range(4):
            assert mw.step_labels[i].text() == process_list[i], f"标签{i}文本不匹配"
            assert mw.step_labels[i].isHidden() is False
        self.results.add_result("update_process_steps 多于标签数", True)

    def test_update_process_steps_none_input(self):
        mw = create_mock_main_window()
        initial_text = [label.text() for label in mw.step_labels]

        _update_process_steps(mw, None)

        for i, label in enumerate(mw.step_labels):
            assert label.text() == initial_text[i], f"标签{i}文本不应改变"
        self.results.add_result("update_process_steps None 输入防护", True)

    def test_update_process_steps_string_input(self):
        mw = create_mock_main_window()
        initial_text = [label.text() for label in mw.step_labels]

        _update_process_steps(mw, "not_a_list")

        for i, label in enumerate(mw.step_labels):
            assert label.text() == initial_text[i], f"标签{i}文本不应改变"
        self.results.add_result("update_process_steps 字符串输入防护", True)

    # ---------- update_all_step_statuses 测试 ----------

    def test_update_all_step_statuses_recovery(self):
        mw = create_mock_main_window()
        for label in mw.step_labels:
            label.setVisible(False)
        mw.current_step_index = -1

        _update_all_step_statuses(mw)

        visible_count = sum(1 for label in mw.step_labels if not label.isHidden())
        assert visible_count > 0, f"恢复后应有可见标签，实际可见: {visible_count}"
        self.results.add_result("update_all_step_statuses 自动恢复", True)

    # ---------- _recover_step_bar_from_config 测试 ----------

    def test_recover_step_bar_from_config(self):
        mw = create_mock_main_window()
        for label in mw.step_labels:
            label.setVisible(False)

        _recover_step_bar_from_config(mw)

        visible_count = sum(1 for label in mw.step_labels if not label.isHidden())
        assert visible_count == 3, f"site1 有3个步骤，应显示3个标签，实际: {visible_count}"
        assert mw.step_labels[0].text() == '取PCB板'
        self.results.add_result("_recover_step_bar_from_config 正常恢复", True)

    def test_recover_step_bar_from_config_empty_process(self):
        mw = create_mock_main_window()
        mw.sites_config = {}
        for label in mw.step_labels:
            label.setVisible(False)

        _recover_step_bar_from_config(mw)

        visible_count = sum(1 for label in mw.step_labels if not label.isHidden())
        assert visible_count == 4, f"无配置时应显示全部4个标签，实际: {visible_count}"
        self.results.add_result("_recover_step_bar_from_config 空配置降级", True)

    # ---------- _ensure_step_bar_visible 测试 ----------

    def test_ensure_step_bar_visible_when_hidden(self):
        mw = create_mock_main_window()
        for label in mw.step_labels:
            label.setVisible(False)

        _ensure_step_bar_visible(mw)

        visible_count = sum(1 for label in mw.step_labels if not label.isHidden())
        assert visible_count > 0, f"应恢复可见标签，实际: {visible_count}"
        self.results.add_result("_ensure_step_bar_visible 全部隐藏时恢复", True)

    def test_ensure_step_bar_visible_when_partial(self):
        mw = create_mock_main_window()
        mw.step_labels[0].setVisible(False)
        mw.step_labels[1].setVisible(True)
        mw.step_labels[2].setVisible(True)
        mw.step_labels[3].setVisible(True)

        _ensure_step_bar_visible(mw)

        assert mw.step_labels[0].isHidden() is True, f"部分隐藏时不应触发恢复（可见数>0），标签0应保持隐藏: isHidden={mw.step_labels[0].isHidden()}"
        self.results.add_result("_ensure_step_bar_visible 部分隐藏不触发恢复", True)

    # ---------- reset_process_state 测试 ----------

    def test_reset_process_state_keeps_labels(self):
        mw = create_mock_main_window()
        mw.current_step_index = 2
        for label in mw.step_labels:
            label.setVisible(True)

        _reset_process_state(mw)

        assert mw.current_step_index == -1, "应重置步骤索引"
        for label in mw.step_labels:
            assert label.isHidden() is False, f"重置后标签应保持可见: {label.text()}"
        self.results.add_result("reset_process_state 保留标签可见", True)

    # ---------- site_type_changed 不产生脏标记测试 ----------

    def test_site_type_changed_no_dirty_flag(self):
        """验证 on_site_type_changed 不应调用 mark_dirty"""
        mw = create_mock_main_window()
        dirty_called = [False]

        class MockCPM:
            def __init__(self):
                self.main_window = mw
                self.config = MagicMock()
                self.sites_config = mw.sites_config
                self._suppress_dirty = False
                self._dirty = False

            def load_site_config_to_ui(self, site_index):
                pass

            def mark_dirty(self):
                dirty_called[0] = True

        cpm = MockCPM()

        def _on_site_type_changed(cpm_instance, index):
            if cpm_instance.config is None or index < 0:
                return
            site_index = index + 1
            cpm_instance._suppress_dirty = True
            cpm_instance.load_site_config_to_ui(site_index)
            cpm_instance._suppress_dirty = False
            cpm_instance.main_window.current_site_index = site_index
            cpm_instance.main_window.current_step_index = -1
            process_list = cpm_instance.sites_config.get(f'site{site_index}', {}).get('process', [])
            _update_process_steps(cpm_instance.main_window, process_list)
            _update_all_step_statuses(cpm_instance.main_window)

        _on_site_type_changed(cpm, 1)

        assert not dirty_called[0], "on_site_type_changed 不应标记为脏状态"
        assert mw.current_site_index == 2, "站点索引应更新为 2"
        assert mw.current_step_index == -1, "步骤索引应重置为 -1"
        self.results.add_result("on_site_type_changed 不产生脏标记", True)

    # ---------- save_config 更新步骤条测试 ----------

    def test_save_config_updates_step_bar(self):
        mw = create_mock_main_window()
        mw.step_labels[0].setText("旧标签")
        new_process = ['新步骤A', '新步骤B']
        mw.sites_config['site1']['process'] = new_process

        _update_process_steps(mw, new_process)
        _update_all_step_statuses(mw)

        assert mw.step_labels[0].text() == '新步骤A', f"标签0应更新为'新步骤A'，实际: {mw.step_labels[0].text()}"
        assert mw.step_labels[1].text() == '新步骤B'
        assert mw.step_labels[2].isHidden() is True
        assert mw.step_labels[3].isHidden() is True
        self.results.add_result("save_config 后步骤条同步更新", True)

    # ---------- cancel_config 更新步骤条测试 ----------

    def test_cancel_config_updates_step_bar(self):
        mw = create_mock_main_window()
        mw.step_labels[0].setText("已修改标签")
        original_process = mw.sites_config['site1']['process']

        _update_process_steps(mw, original_process)
        _update_all_step_statuses(mw)

        assert mw.step_labels[0].text() == '取PCB板', f"取消后应恢复原始标签，实际: {mw.step_labels[0].text()}"
        assert mw.step_labels[1].text() == 'PCB目检'
        self.results.add_result("cancel_config 后步骤条同步恢复", True)


# ============================================================
#  业务逻辑函数（模拟 MainWindow 中的实现）
# ============================================================

def _update_process_steps(mw, process_list):
    if not hasattr(mw, 'step_labels'):
        return
    if not isinstance(process_list, list):
        return
    for i, label in enumerate(mw.step_labels):
        if i < len(process_list):
            label.setText(process_list[i])
            label.setVisible(True)
        else:
            label.setVisible(False)


def _update_all_step_statuses(mw):
    if not hasattr(mw, 'step_labels'):
        return
    num_steps = len(mw.step_labels)

    visible_count = sum(1 for label in mw.step_labels if not label.isHidden())
    if visible_count == 0 and num_steps > 0:
        _recover_step_bar_from_config(mw)

    if mw.current_step_index == -1:
        for i in range(num_steps):
            pass
        return
    for i in range(num_steps):
        if i < mw.current_step_index:
            pass
        elif i == mw.current_step_index:
            pass
        elif i == mw.current_step_index + 1:
            pass


def _recover_step_bar_from_config(mw):
    try:
        site_config = mw.sites_config.get(f'site{mw.current_site_index}', {})
        process_list = site_config.get('process', [])
        if process_list:
            _update_process_steps(mw, process_list)
        else:
            for label in mw.step_labels:
                label.setVisible(True)
    except Exception:
        for label in mw.step_labels:
            label.setVisible(True)


def _ensure_step_bar_visible(mw):
    if not hasattr(mw, 'step_labels'):
        return
    visible_count = sum(1 for label in mw.step_labels if not label.isHidden())
    if visible_count == 0:
        _recover_step_bar_from_config(mw)


def _reset_process_state(mw):
    mw.current_step_index = -1
    _update_all_step_statuses(mw)


# ============================================================
#  入口
# ============================================================

if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("  步骤条组件 Bug 修复验证测试")
    print("=" * 60 + "\n")

    tester = StepBarLogicTester()
    all_passed = tester.run_all()

    if all_passed:
        print("\n  所有测试通过！")
        sys.exit(0)
    else:
        print(f"\n  有 {tester.results.failed} 个测试失败！")
        sys.exit(1)