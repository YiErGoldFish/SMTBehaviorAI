"""
配置页面管理器（单例模式）
负责：站点配置、日志路径配置、ModBus设备配置的加载/保存/UI交互
"""

from PySide6.QtWidgets import (QFileDialog, QMessageBox, QInputDialog, QApplication)
from PySide6.QtCore import Qt
import configparser
from config.LoggerSetting import *


class ConfigPageManager:
    """
    配置页面管理器 - 单例
    
    管理系统配置页面的所有功能：
    1. 站点配置（模型路径、置信度、工序、SOP、手套类型）
    2. 日志路径配置
    3. ModBus设备配置
    4. 配置保存/取消/加载
    """
    
    _instance = None
    
    def __init__(self):
        if ConfigPageManager._instance is not None:
            raise RuntimeError("ConfigPageManager is a singleton!")
        ConfigPageManager._instance = self
        
        self.main_window = None
        self.config = None
        self.sites_config = {}
        self.url = ""
        self._dirty = False
        self._suppress_dirty = False
    
    @classmethod
    def get_instance(cls):
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    @classmethod
    def init(cls, main_window, config, sites_config, url=""):
        """初始化单例"""
        instance = cls.get_instance()
        instance.main_window = main_window
        instance.config = config
        instance.sites_config = sites_config
        instance.url = url
        instance._connect_dirty_tracking()
        LOGGER.info("ConfigPageManager 已初始化")
        return instance
    
    def mark_dirty(self):
        if not self._suppress_dirty:
            self._dirty = True
    
    def is_dirty(self):
        return self._dirty
    
    def clear_dirty(self):
        self._dirty = False
    
    def _connect_dirty_tracking(self):
        mw = self.main_window
        mw.line_model_path.textChanged.connect(self.mark_dirty)
        mw.spin_conf.valueChanged.connect(self.mark_dirty)
        mw.combo_glove_type.currentTextChanged.connect(self.mark_dirty)
        mw.check_glove_enabled.stateChanged.connect(self.mark_dirty)
        mw.line_video_url.textChanged.connect(self.mark_dirty)
        mw.text_sop_edit.textChanged.connect(self.mark_dirty)
        mw.line_text_log_path.textChanged.connect(self.mark_dirty)
        mw.line_image_log_path.textChanged.connect(self.mark_dirty)
        mw.combo_image_log_mode.currentIndexChanged.connect(self.mark_dirty)
        mw.line_modbus_ip.textChanged.connect(self.mark_dirty)
        mw.line_modbus_port.textChanged.connect(self.mark_dirty)
        mw.check_modbus_enable.stateChanged.connect(self.mark_dirty)
        if hasattr(mw, 'spin_text_log_retention'):
            mw.spin_text_log_retention.valueChanged.connect(self.mark_dirty)
        if hasattr(mw, 'spin_video_log_retention'):
            mw.spin_video_log_retention.valueChanged.connect(self.mark_dirty)
        if hasattr(mw, 'spin_video_cleanup_interval'):
            mw.spin_video_cleanup_interval.valueChanged.connect(self.mark_dirty)
        if hasattr(mw, 'spin_per_site_max_mb'):
            mw.spin_per_site_max_mb.valueChanged.connect(self.mark_dirty)
        if hasattr(self.main_window, 'spin_modbus_input_ch'):
            self.main_window.spin_modbus_input_ch.valueChanged.connect(self.mark_dirty)
        if hasattr(self.main_window, 'spin_modbus_output_ch'):
            self.main_window.spin_modbus_output_ch.valueChanged.connect(self.mark_dirty)
        if hasattr(self.main_window, 'line_modbus_input_ch'):
            self.main_window.line_modbus_input_ch.textChanged.connect(self.mark_dirty)
        if hasattr(self.main_window, 'line_modbus_output_ch'):
            self.main_window.line_modbus_output_ch.textChanged.connect(self.mark_dirty)
        if hasattr(mw, 'check_show_confidence'):
            mw.check_show_confidence.stateChanged.connect(self.mark_dirty)
        # 稳定观察层滤波参数
        if hasattr(mw, 'check_stable_filter_enabled'):
            mw.check_stable_filter_enabled.stateChanged.connect(self.mark_dirty)
        if hasattr(mw, 'spin_filter_enter_frames'):
            mw.spin_filter_enter_frames.valueChanged.connect(self.mark_dirty)
        if hasattr(mw, 'spin_filter_exit_frames'):
            mw.spin_filter_exit_frames.valueChanged.connect(self.mark_dirty)
        if hasattr(mw, 'spin_filter_count_window'):
            mw.spin_filter_count_window.valueChanged.connect(self.mark_dirty)
        # 状态机加固参数
        if hasattr(mw, 'spin_transition_confirm_frames'):
            mw.spin_transition_confirm_frames.valueChanged.connect(self.mark_dirty)
        if hasattr(mw, 'spin_transition_min_dwell'):
            mw.spin_transition_min_dwell.valueChanged.connect(self.mark_dirty)
    
    # ========== 站点配置 ==========
    
    def load_site_config_to_ui(self, site_index):
        """加载站点配置到UI"""
        site_config = self.sites_config.get(f'site{site_index}', {})

        model_path = site_config.get('model_path', '')
        self.main_window.line_model_path.setText(model_path)

        conf = site_config.get('conf', 0.85)
        self.main_window.spin_conf.setValue(conf)

        self.main_window.line_video_url.setText(self.url)

        process_list = site_config.get('process', [])
        self.main_window.list_steps.clear()
        for step in process_list:
            self.main_window.list_steps.addItem(step)

        sop_list = site_config.get('sop', [])
        self.main_window.text_sop_edit.setPlainText('\n'.join(sop_list))

        glove_check_enabled = site_config.get('glove_check_enabled', True)
        if hasattr(self.main_window, 'check_glove_enabled'):
            self.main_window.check_glove_enabled.setChecked(glove_check_enabled)
            self._update_glove_controls_state(glove_check_enabled)

        # 稳定观察层滤波参数
        if hasattr(self.main_window, 'check_stable_filter_enabled'):
            self.main_window.check_stable_filter_enabled.setChecked(
                site_config.get('stable_filter_enabled', True))
        if hasattr(self.main_window, 'spin_filter_enter_frames'):
            self.main_window.spin_filter_enter_frames.setValue(
                site_config.get('filter_enter_frames', 3))
        if hasattr(self.main_window, 'spin_filter_exit_frames'):
            self.main_window.spin_filter_exit_frames.setValue(
                site_config.get('filter_exit_frames', 5))
        if hasattr(self.main_window, 'spin_filter_count_window'):
            self.main_window.spin_filter_count_window.setValue(
                site_config.get('filter_count_window', 7))
        self._update_stable_filter_controls_state(site_config.get('stable_filter_enabled', True))

        # 状态机加固参数
        if hasattr(self.main_window, 'spin_transition_confirm_frames'):
            self.main_window.spin_transition_confirm_frames.setValue(
                site_config.get('transition_confirm_frames', 3))
        if hasattr(self.main_window, 'spin_transition_min_dwell'):
            self.main_window.spin_transition_min_dwell.setValue(
                site_config.get('transition_min_dwell', 0.5))

        modbus_cfg = self.config.get_modbus_config(site_index=site_index)
        if hasattr(self.main_window, 'spin_modbus_input_ch'):
            self.main_window.spin_modbus_input_ch.setValue(modbus_cfg.get('input_channel', 0))
        if hasattr(self.main_window, 'spin_modbus_output_ch'):
            self.main_window.spin_modbus_output_ch.setValue(modbus_cfg.get('output_channel', 0))
        if hasattr(self.main_window, 'line_modbus_input_ch'):
            input_channels = modbus_cfg.get('input_channels', [0])
            self.main_window.line_modbus_input_ch.setText(str(input_channels))
        if hasattr(self.main_window, 'line_modbus_output_ch'):
            output_channels = modbus_cfg.get('output_channels', [0])
            self.main_window.line_modbus_output_ch.setText(str(output_channels))
    
    def load_site_config(self, site_index):
        """从ConfigManager加载指定站点完整配置"""
        site_cfg = self.config.get_site_config(site_index)
        
        process_list = site_cfg.get('process', [])
        sop_list = site_cfg.get('sop', [])
        
        self.sites_config[f'site{site_index}'] = {
            'name': site_cfg.get('name', ''),
            'model_path': site_cfg.get('model_path', ''),
            'conf': site_cfg.get('conf', 0.85),
            'process': process_list,
            'ok_glove': site_cfg.get('ok_glove', 'OK-Glove'),
            'glove_check_enabled': site_cfg.get('glove_check_enabled', True),
            'sop': sop_list,
            'stable_filter_enabled': site_cfg.get('stable_filter_enabled', True),
            'filter_enter_frames': site_cfg.get('filter_enter_frames', 3),
            'filter_exit_frames': site_cfg.get('filter_exit_frames', 5),
            'filter_count_window': site_cfg.get('filter_count_window', 7),
            'transition_confirm_frames': site_cfg.get('transition_confirm_frames', 3),
            'transition_min_dwell': site_cfg.get('transition_min_dwell', 0.5),
        }
    
    def on_site_type_changed(self, index):
        """站点选择变化事件"""
        if self.config is None or index < 0:
            return
        site_index = index + 1
        self._suppress_dirty = True
        self.load_site_config_to_ui(site_index)
        self._suppress_dirty = False
        self.main_window.current_site_index = site_index
        self.main_window.current_step_index = -1
        self.main_window.load_stats_for_site(site_index)

        sop_list = self.sites_config.get(f'site{site_index}', {}).get('sop', [])
        self.main_window.load_sop_content(sop_list)

        process_list = self.sites_config.get(f'site{site_index}', {}).get('process', [])
        self.main_window.update_process_steps(process_list)
        self.main_window.update_all_step_statuses()

        detection_was_running = False
        if hasattr(self.main_window, 'result_thread') and self.main_window.result_thread and self.main_window.result_thread.isRunning():
            detection_was_running = True
            self.main_window.stop_detection()

        self.main_window.reload_model(site_index)

        if detection_was_running:
            self.main_window.start_detection()
            LOGGER.info(f"站点切换: {site_index}，检测已重启（模型已更新）")
        else:
            LOGGER.info(f"切换到站点: {site_index}，模型已更新")
    
    def on_browse_model_clicked(self):
        """浏览模型文件"""
        file_path, _ = QFileDialog.getOpenFileName(
            self.main_window, "选择模型文件", "./model", "模型文件 (*.pt)"
        )
        if file_path:
            self.main_window.line_model_path.setText(file_path)
    
    def on_test_rtsp_clicked(self):
        """测试RTSP连接"""
        import cv2
        url = self.main_window.line_video_url.text().strip()
        if not url:
            QMessageBox.warning(self.main_window, "警告", "请输入视频流地址")
            return
        
        test_cap = cv2.VideoCapture(url)
        if test_cap.isOpened():
            test_cap.release()
            QMessageBox.information(self.main_window, "成功", "视频流连接测试成功！")
        else:
            QMessageBox.critical(self.main_window, "失败", "视频流连接测试失败，请检查地址")
        test_cap.release()
    
    # ========== 步骤管理 ==========
    
    def on_add_step_clicked(self):
        """添加步骤"""
        text, ok = QInputDialog.getText(self.main_window, "添加步骤", "请输入步骤名称:")
        if ok and text.strip():
            self.main_window.list_steps.addItem(text.strip())
            self.mark_dirty()
    
    def on_edit_step_clicked(self):
        """编辑步骤"""
        current_row = self.main_window.list_steps.currentRow()
        if current_row < 0:
            QMessageBox.warning(self.main_window, "警告", "请先选择一个步骤")
            return
        
        current_item = self.main_window.list_steps.item(current_row)
        text, ok = QInputDialog.getText(
            self.main_window, "编辑步骤", "步骤名称:", 
            text=current_item.text()
        )
        if ok and text.strip():
            current_item.setText(text.strip())
            self.mark_dirty()
    
    def on_delete_step_clicked(self):
        """删除步骤"""
        current_row = self.main_window.list_steps.currentRow()
        if current_row < 0:
            QMessageBox.warning(self.main_window, "警告", "请先选择一个步骤")
            return
        
        self.main_window.list_steps.takeItem(current_row)
        self.mark_dirty()
    
    def _update_glove_controls_state(self, enabled):
        """根据手套检查启用状态更新手套类型控件可用性"""
        self.main_window.combo_glove_type.setEnabled(enabled)
        if enabled:
            self.main_window.combo_glove_type.setStyleSheet("")
        else:
            self.main_window.combo_glove_type.setStyleSheet("background-color: #f0f0f0; color: #999999;")

    def on_glove_enable_changed(self, state):
        """手套检查启用/禁用开关变化事件"""
        enabled = (state == Qt.CheckState.Checked.value)
        self._update_glove_controls_state(enabled)

    # ========== 稳定观察层滤波配置 ==========

    def _update_stable_filter_controls_state(self, enabled):
        """根据滤波启用状态更新参数控件可用性"""
        for attr in ('spin_filter_enter_frames', 'spin_filter_exit_frames', 'spin_filter_count_window'):
            widget = getattr(self.main_window, attr, None)
            if widget is None:
                continue
            widget.setEnabled(enabled)
            widget.setStyleSheet("" if enabled else "background-color: #f0f0f0; color: #999999;")

    def on_stable_filter_enable_changed(self, state):
        """稳定滤波启用/禁用开关变化事件"""
        enabled = (state == Qt.CheckState.Checked.value)
        self._update_stable_filter_controls_state(enabled)

    # ========== 日志路径配置 ==========
    
    def load_log_paths_to_ui(self):
        """加载日志路径到配置页面"""
        log_paths = self.config.get_log_paths()

        text_log_path = log_paths.get('text_log', './log/info.log')
        self.main_window.line_text_log_path.setText(text_log_path)

        video_log_path = log_paths.get('video_log', './log/videos')
        self.main_window.line_image_log_path.setText(video_log_path)

        video_log_mode = log_paths.get('video_log_mode', 'error')
        if video_log_mode == 'all':
            self.main_window.combo_image_log_mode.setCurrentIndex(0)
        else:
            self.main_window.combo_image_log_mode.setCurrentIndex(1)

        if hasattr(self.main_window, 'spin_text_log_retention'):
            self.main_window.spin_text_log_retention.setValue(
                log_paths.get('text_log_retention_days', 30)
            )
        if hasattr(self.main_window, 'spin_video_log_retention'):
            self.main_window.spin_video_log_retention.setValue(
                log_paths.get('video_log_retention_days', 30)
            )
        
        # 加载视频清理配置
        if hasattr(self.main_window, 'spin_video_cleanup_interval'):
            self.main_window.spin_video_cleanup_interval.setValue(
                log_paths.get('video_cleanup_interval_hours', 6)
            )
        if hasattr(self.main_window, 'spin_per_site_max_mb'):
            self.main_window.spin_per_site_max_mb.setValue(
                log_paths.get('per_site_max_mb', 2048)
            )
        
        logging_cfg = self.config.get_logging_config()
        if hasattr(self.main_window, 'check_show_confidence'):
            self.main_window.check_show_confidence.setChecked(
                logging_cfg.get('show_confidence', True)
            )
    
    def on_browse_image_log_clicked(self):
        """浏览视频日志文件夹"""
        folder_path = QFileDialog.getExistingDirectory(
            self.main_window, "选择视频日志文件夹", "./log"
        )
        if folder_path:
            self.main_window.line_image_log_path.setText(folder_path)
            self.config.config.set('log', 'VIDEO_LOG_PATH', folder_path)
            LOGGER.info(f"视频日志路径已选择: {folder_path}")
    
    def on_cleanup_videos_clicked(self):
        """手动清理视频日志"""
        from tools.video_logger import VideoLogger
        from config.ConfigManager import ConfigManager
        
        try:
            # 获取所有站点配置
            sites_config = self.config.get_sites_config()
            total_removed = 0
            total_freed_mb = 0
            
            for site_key, site_cfg in sites_config.items():
                # 为每个站点创建临时VideoLogger实例来执行清理
                temp_logger = VideoLogger(site_cfg)
                
                # 统计清理前的文件数和大小
                site_dir = temp_logger.site_output_dir
                if not os.path.exists(site_dir):
                    continue
                
                files_before = [f for f in os.listdir(site_dir) if os.path.isfile(os.path.join(site_dir, f))]
                size_before_mb = sum(os.path.getsize(os.path.join(site_dir, f)) for f in files_before) / (1024 * 1024)
                
                # 执行清理
                temp_logger._cleanup_old_files()
                
                # 统计清理后的结果
                files_after = [f for f in os.listdir(site_dir) if os.path.isfile(os.path.join(site_dir, f))]
                size_after_mb = sum(os.path.getsize(os.path.join(site_dir, f)) for f in files_after) / (1024 * 1024)
                
                removed_count = len(files_before) - len(files_after)
                freed_mb = size_before_mb - size_after_mb
                
                if removed_count > 0:
                    total_removed += removed_count
                    total_freed_mb += freed_mb
                    site_name = site_cfg.get('name', site_key)
                    LOGGER.info(f"站点[{site_name}]清理完成: 删除{removed_count}个文件,释放{freed_mb:.1f}MB")
            
            # 显示清理结果
            if total_removed > 0:
                QMessageBox.information(
                    self.main_window, 
                    "清理完成", 
                    f"视频日志清理完成！\n\n"
                    f"共删除: {total_removed} 个文件\n"
                    f"释放空间: {total_freed_mb:.1f} MB"
                )
            else:
                QMessageBox.information(
                    self.main_window,
                    "无需清理",
                    "当前没有需要清理的视频文件。\n\n"
                    "所有视频都在保留期限内且未超过容量限制。"
                )
                
        except Exception as e:
            LOGGER.error(f"手动清理视频失败: {e}", exc_info=True)
            QMessageBox.critical(
                self.main_window,
                "清理失败",
                f"清理视频日志时发生错误:\n{str(e)}"
            )
    
    # ========== ModBus配置 ==========
    
    def load_modbus_config_to_ui(self):
        """加载ModBus配置到配置页面"""
        modbus_cfg = self.config.get_modbus_config()
        
        is_use = modbus_cfg.get('is_use', False)
        self.main_window.check_modbus_enable.setChecked(is_use)
        
        self.main_window.line_modbus_ip.setText(modbus_cfg.get('ip', '192.168.1.7'))
        self.main_window.line_modbus_port.setText(str(modbus_cfg.get('port', 8234)))
        
        self._update_modbus_controls_state(is_use)
        LOGGER.debug(f"ModBus配置已加载: {modbus_cfg}")
    
    def _update_modbus_controls_state(self, enabled):
        """根据启用状态更新ModBus控件可用性"""
        self.main_window.line_modbus_ip.setEnabled(enabled)
        self.main_window.line_modbus_port.setEnabled(enabled)
        self.main_window.btn_test_modbus.setEnabled(enabled)
        
        if hasattr(self.main_window, 'spin_modbus_input_ch'):
            self.main_window.spin_modbus_input_ch.setEnabled(enabled)
        if hasattr(self.main_window, 'spin_modbus_output_ch'):
            self.main_window.spin_modbus_output_ch.setEnabled(enabled)
        if hasattr(self.main_window, 'line_modbus_input_ch'):
            self.main_window.line_modbus_input_ch.setEnabled(enabled)
        if hasattr(self.main_window, 'line_modbus_output_ch'):
            self.main_window.line_modbus_output_ch.setEnabled(enabled)
        
        if enabled:
            self.main_window.line_modbus_ip.setStyleSheet("")
            self.main_window.line_modbus_port.setStyleSheet("")
        else:
            self.main_window.line_modbus_ip.setStyleSheet("background-color: #f0f0f0; color: #999999;")
            self.main_window.line_modbus_port.setStyleSheet("background-color: #f0f0f0; color: #999999;")
    
    def on_modbus_enable_changed(self, state):
        """ModBus启用/禁用开关变化事件"""
        enabled = (state == Qt.CheckState.Checked.value)
        self._update_modbus_controls_state(enabled)
        
        status_text = "已启用 - 将与硬件设备通信" if enabled else "已禁用 - 不影响设备运行"
        self.main_window.label_modbus_status.setText(status_text)
        self.main_window.label_modbus_status.setStyleSheet(
            "color: #4CAF50; font-weight: bold;" if enabled else "color: #999999;"
        )
    
    def on_test_modbus_clicked(self):
        """测试ModBus连接"""
        from tools.ModBusManager import ModBusManager
        
        ip = self.main_window.line_modbus_ip.text().strip()
        port_str = self.main_window.line_modbus_port.text().strip()
        
        if not ip:
            QMessageBox.warning(self.main_window, "警告", "请输入设备IP地址")
            return
        
        try:
            port = int(port_str) if port_str else 8234
        except ValueError:
            QMessageBox.warning(self.main_window, "警告", "端口号必须是数字")
            return
        
        self.main_window.label_modbus_status.setText("正在连接...")
        self.main_window.label_modbus_status.setStyleSheet("color: #FF9800;")
        QApplication.processEvents()
        
        modbus_cfg = {'ip': ip, 'port': port, 'is_use': True}
        
        with ModBusManager(modbus_config=modbus_cfg) as test_modbus:
            success, msg = test_modbus.test_connection()
            
            if success:
                self.main_window.label_modbus_status.setText("✓ 连接成功")
                self.main_window.label_modbus_status.setStyleSheet("color: #4CAF50; font-weight: bold;")
                QMessageBox.information(self.main_window, "成功", f"{msg}\n\n设备控制功能正常！")
            else:
                self.main_window.label_modbus_status.setText("✗ 连接失败")
                self.main_window.label_modbus_status.setStyleSheet("color: #F44336; font-weight: bold;")
                QMessageBox.critical(self.main_window, "失败", f"{msg}\n\n请检查IP地址和网络连接。")
        
        LOGGER.info(f"ModBus连接测试完成: ip={ip}, port={port}")
    
    # ========== 配置保存/取消 ==========
    
    def on_save_config_clicked(self):
        """保存配置"""
        old_site_index = getattr(self.main_window, 'current_site_index', 1)
        old_url = self.url
        site_index = self.main_window.combo_site_type.currentIndex() + 1

        self.sites_config[f'site{site_index}']['model_path'] = self.main_window.line_model_path.text()
        self.sites_config[f'site{site_index}']['conf'] = self.main_window.spin_conf.value()
        self.sites_config[f'site{site_index}']['ok_glove'] = self.main_window.combo_glove_type.currentText()
        self.sites_config[f'site{site_index}']['glove_check_enabled'] = self.main_window.check_glove_enabled.isChecked() if hasattr(self.main_window, 'check_glove_enabled') else True

        # 稳定观察层滤波参数
        if hasattr(self.main_window, 'check_stable_filter_enabled'):
            self.sites_config[f'site{site_index}']['stable_filter_enabled'] = \
                self.main_window.check_stable_filter_enabled.isChecked()
        if hasattr(self.main_window, 'spin_filter_enter_frames'):
            self.sites_config[f'site{site_index}']['filter_enter_frames'] = \
                self.main_window.spin_filter_enter_frames.value()
        if hasattr(self.main_window, 'spin_filter_exit_frames'):
            self.sites_config[f'site{site_index}']['filter_exit_frames'] = \
                self.main_window.spin_filter_exit_frames.value()
        if hasattr(self.main_window, 'spin_filter_count_window'):
            self.sites_config[f'site{site_index}']['filter_count_window'] = \
                self.main_window.spin_filter_count_window.value()

        # 状态机加固参数
        if hasattr(self.main_window, 'spin_transition_confirm_frames'):
            self.sites_config[f'site{site_index}']['transition_confirm_frames'] = \
                self.main_window.spin_transition_confirm_frames.value()
        if hasattr(self.main_window, 'spin_transition_min_dwell'):
            self.sites_config[f'site{site_index}']['transition_min_dwell'] = \
                self.main_window.spin_transition_min_dwell.value()

        process_list = []
        for i in range(self.main_window.list_steps.count()):
            process_list.append(self.main_window.list_steps.item(i).text())
        self.sites_config[f'site{site_index}']['process'] = process_list

        sop_text = self.main_window.text_sop_edit.toPlainText().strip()
        sop_list = [line.strip() for line in sop_text.split('\n') if line.strip()]
        self.sites_config[f'site{site_index}']['sop'] = sop_list

        new_url = self.main_window.line_video_url.text().strip()
        if 'url' not in self.config.config.sections():
            self.config.config.add_section('url')
        self.config.config.set('url', 'URL', new_url)
        self.url = new_url

        # ModBus section 保护：确保section存在再set
        if 'ModBus' not in self.config.config.sections():
            self.config.config.add_section('ModBus')
        if hasattr(self.main_window, 'spin_modbus_input_ch'):
            input_ch = self.main_window.spin_modbus_input_ch.value()
            self.config.config.set('ModBus', f'site{site_index}_input_channel', str(input_ch))
        if hasattr(self.main_window, 'spin_modbus_output_ch'):
            output_ch = self.main_window.spin_modbus_output_ch.value()
            self.config.config.set('ModBus', f'site{site_index}_output_channel', str(output_ch))
        if hasattr(self.main_window, 'line_modbus_input_ch'):
            input_ch_text = self.main_window.line_modbus_input_ch.text().strip()
            try:
                import ast
                parsed = ast.literal_eval(input_ch_text)
                if not isinstance(parsed, list):
                    parsed = [parsed]
                input_ch_text = str(parsed)
            except Exception:
                input_ch_text = '[0]'
            self.config.config.set('ModBus', f'site{site_index}_input_channel', input_ch_text)
        if hasattr(self.main_window, 'line_modbus_output_ch'):
            output_ch_text = self.main_window.line_modbus_output_ch.text().strip()
            try:
                import ast
                parsed = ast.literal_eval(output_ch_text)
                if not isinstance(parsed, list):
                    parsed = [parsed]
                output_ch_text = str(parsed)
            except Exception:
                output_ch_text = '[0]'
            self.config.config.set('ModBus', f'site{site_index}_output_channel', output_ch_text)

        self.save_config_to_file()

        self._suppress_dirty = True
        self.load_site_config(site_index)
        self.load_site_config_to_ui(site_index)
        self._suppress_dirty = False
        self.clear_dirty()

        sop_list = self.sites_config.get(f'site{site_index}', {}).get('sop', [])
        self.main_window.load_sop_content(sop_list)

        self.main_window.update_process_steps(process_list)
        self.main_window.update_all_step_statuses()

        site_changed = (site_index != old_site_index)
        url_changed = (new_url != old_url)

        if site_changed:
            self.main_window.current_site_index = site_index
            LOGGER.info(f"站点切换: {old_site_index} -> {site_index}，已重新加载统计数据")

        if site_changed or url_changed:
            self.main_window.load_stats_for_site(site_index if site_changed else old_site_index)
            if url_changed and not site_changed:
                LOGGER.info(f"视频流地址已更新，刷新统计栏: {old_url} -> {new_url}")

        camera_is_opened = getattr(self.main_window, 'camera_is_opened', False)
        reinitialize_camera = getattr(self.main_window, 'reinitialize_camera', lambda: None)
        
        if not camera_is_opened:
            if site_changed:
                self.main_window.reload_model(site_index)
            reinitialize_camera()
            msg = "配置已保存\n站点和模型已更新" if site_changed else "配置已保存\n视频流地址已更新"
            QMessageBox.information(self.main_window, "成功", msg)
        else:
            if site_changed:
                self.main_window.stop_detection()
                self.main_window.reload_model(site_index)
                self.main_window.start_detection()
                QMessageBox.information(self.main_window, "成功", "配置已保存\n站点和模型已切换，检测已重启")
            else:
                QMessageBox.information(self.main_window, "成功", "配置已保存\n视频流地址已更新，停止检测后重新启动以生效")
        
        LOGGER.info(f"站点{site_index}配置已保存，视频流URL更新为: {new_url}")
    
    def on_cancel_config_clicked(self):
        """取消配置修改"""
        site_index = self.main_window.combo_site_type.currentIndex() + 1
        self._suppress_dirty = True
        self.load_site_config(site_index)
        self.load_site_config_to_ui(site_index)
        self.load_log_paths_to_ui()
        self.load_modbus_config_to_ui()
        self._suppress_dirty = False
        self.clear_dirty()

        process_list = self.sites_config.get(f'site{site_index}', {}).get('process', [])
        self.main_window.update_process_steps(process_list)
        self.main_window.update_all_step_statuses()

        show_msg = getattr(self.main_window, 'show_msg', print)
        show_msg("配置已取消")
    
    def save_config_to_file(self):
        """保存配置到文件"""
        config = configparser.ConfigParser(interpolation=None)
        config.read(self.config.config_path, encoding='utf-8')

        if 'sites' not in config.sections():
            config.add_section('sites')

        for site_key in sorted(self.sites_config.keys()):
            # 从 site_key (如 'site1') 中提取索引号
            if not (site_key.startswith('site') and site_key[4:].isdigit()):
                continue
            i = int(site_key[4:])
            if site_key in self.sites_config:
                site = self.sites_config[site_key]
                config.set('sites', f'site{i}', site['name'])
                config.set('sites', f'model_path{i}', site['model_path'])
                config.set('sites', f'conf{i}', str(site.get('conf', 0.85)))
                config.set('sites', f'site_process{i}', str(site['process']))
                config.set('sites', f'ok_glove{i}', site['ok_glove'])
                config.set('sites', f'glove_check_enabled{i}', str(site.get('glove_check_enabled', True)))
                config.set('sites', f'sop{i}', str(site.get('sop', [])))
                # 稳定观察层滤波参数（阶段一时序滤波）
                config.set('sites', f'stable_filter_enabled{i}', str(site.get('stable_filter_enabled', True)))
                config.set('sites', f'filter_enter_frames{i}', str(site.get('filter_enter_frames', 3)))
                config.set('sites', f'filter_exit_frames{i}', str(site.get('filter_exit_frames', 5)))
                config.set('sites', f'filter_count_window{i}', str(site.get('filter_count_window', 7)))
                # 状态机加固参数（阶段二迁移确认+最短驻留）
                config.set('sites', f'transition_confirm_frames{i}', str(site.get('transition_confirm_frames', 3)))
                config.set('sites', f'transition_min_dwell{i}', str(site.get('transition_min_dwell', 0.5)))

        if 'log' not in config.sections():
            config.add_section('log')
        config.set('log', 'TEXT_LOG_PATH', self.main_window.line_text_log_path.text())
        config.set('log', 'VIDEO_LOG_PATH', self.main_window.line_image_log_path.text())
        video_log_mode = 'all' if self.main_window.combo_image_log_mode.currentIndex() == 0 else 'error'
        config.set('log', 'VIDEO_LOG_MODE', video_log_mode)
        if hasattr(self.main_window, 'spin_text_log_retention'):
            config.set('log', 'TEXT_LOG_RETENTION_DAYS', str(self.main_window.spin_text_log_retention.value()))
        if hasattr(self.main_window, 'spin_video_log_retention'):
            config.set('log', 'VIDEO_LOG_RETENTION_DAYS', str(self.main_window.spin_video_log_retention.value()))
        if hasattr(self.main_window, 'spin_video_cleanup_interval'):
            config.set('log', 'VIDEO_CLEANUP_INTERVAL_HOURS', str(self.main_window.spin_video_cleanup_interval.value()))
        if hasattr(self.main_window, 'spin_per_site_max_mb'):
            config.set('log', 'PER_SITE_MAX_MB', str(self.main_window.spin_per_site_max_mb.value()))

        if 'logging' not in config.sections():
            config.add_section('logging')
        if hasattr(self.main_window, 'check_show_confidence'):
            config.set('logging', 'show_confidence', str(self.main_window.check_show_confidence.isChecked()))

        if 'ModBus' not in config.sections():
            config.add_section('ModBus')
        config.set('ModBus', 'ip', self.main_window.line_modbus_ip.text().strip())
        config.set('ModBus', 'port', self.main_window.line_modbus_port.text().strip())
        config.set('ModBus', 'is_use', str(self.main_window.check_modbus_enable.isChecked()))
        site_index = self.main_window.combo_site_type.currentIndex() + 1
        if hasattr(self.main_window, 'spin_modbus_input_ch'):
            config.set('ModBus', f'site{site_index}_input_channel', str(self.main_window.spin_modbus_input_ch.value()))
        if hasattr(self.main_window, 'spin_modbus_output_ch'):
            config.set('ModBus', f'site{site_index}_output_channel', str(self.main_window.spin_modbus_output_ch.value()))
        if hasattr(self.main_window, 'line_modbus_input_ch'):
            input_ch_text = self.main_window.line_modbus_input_ch.text().strip()
            try:
                import ast
                parsed = ast.literal_eval(input_ch_text)
                if not isinstance(parsed, list):
                    parsed = [parsed]
                input_ch_text = str(parsed)
            except Exception:
                input_ch_text = '[0]'
            config.set('ModBus', f'site{site_index}_input_channel', input_ch_text)
        if hasattr(self.main_window, 'line_modbus_output_ch'):
            output_ch_text = self.main_window.line_modbus_output_ch.text().strip()
            try:
                import ast
                parsed = ast.literal_eval(output_ch_text)
                if not isinstance(parsed, list):
                    parsed = [parsed]
                output_ch_text = str(parsed)
            except Exception:
                output_ch_text = '[0]'
            config.set('ModBus', f'site{site_index}_output_channel', output_ch_text)

        if 'url' not in config.sections():
            config.add_section('url')
        config.set('url', 'url', self.main_window.line_video_url.text().strip())

        if 'sites' in config.sections():
            config.set('sites', 'current_site', str(site_index))

        with open(self.config.config_path, 'w', encoding='utf-8') as f:
            config.write(f)
        
        self.config.reload_config()
        self._sync_modbus_config_to_processor()
        self._sync_stable_filter_to_processor()
        self._sync_transition_guard_to_processor()
        
        # 重启视频清理定时器以应用新配置
        if hasattr(self.main_window, '_start_video_cleanup_timer'):
            self.main_window.video_cleanup_timer.stop()
            self.main_window._start_video_cleanup_timer()
        
        LOGGER.info(f"配置已保存到文件并重新加载: {self.config.config_path}")
    
    def _sync_modbus_config_to_processor(self):
        """将ModBus配置变更同步到运行中的处理器实例"""
        try:
            result_thread = getattr(self.main_window, 'result_thread', None)
            if not result_thread or not hasattr(result_thread, 'processor') or result_thread.processor is None:
                return
            
            site_index = getattr(self.main_window, 'current_site_index', 1)
            modbus_cfg = self.config.get_modbus_config(site_index=site_index)
            result_thread.processor.update_modbus_config(modbus_cfg)
            LOGGER.info(f"ModBus配置已同步到运行中的站点{site_index}处理器")
        except Exception as e:
            LOGGER.warning(f"同步ModBus配置到处理器失败: {e}")

    def _sync_stable_filter_to_processor(self):
        """将稳定滤波配置变更热更新到运行中的处理器实例"""
        try:
            result_thread = getattr(self.main_window, 'result_thread', None)
            if not result_thread or not hasattr(result_thread, 'processor') or result_thread.processor is None:
                return

            site_index = getattr(self.main_window, 'current_site_index', 1)
            processor = result_thread.processor
            if getattr(processor, 'site_index', site_index) != site_index:
                return
            filter_cfg = {
                'stable_filter_enabled': self.sites_config.get(f'site{site_index}', {}).get('stable_filter_enabled', True),
                'filter_enter_frames': self.sites_config.get(f'site{site_index}', {}).get('filter_enter_frames', 3),
                'filter_exit_frames': self.sites_config.get(f'site{site_index}', {}).get('filter_exit_frames', 5),
                'filter_count_window': self.sites_config.get(f'site{site_index}', {}).get('filter_count_window', 7),
            }
            processor.update_stable_filter_config(filter_cfg)
            LOGGER.info(f"稳定滤波配置已同步到运行中的站点{site_index}处理器: {filter_cfg}")
        except Exception as e:
            LOGGER.warning(f"同步稳定滤波配置到处理器失败: {e}")

    def _sync_transition_guard_to_processor(self):
        """将状态机加固配置变更热更新到运行中的处理器实例"""
        try:
            result_thread = getattr(self.main_window, 'result_thread', None)
            if not result_thread or not hasattr(result_thread, 'processor') or result_thread.processor is None:
                return

            site_index = getattr(self.main_window, 'current_site_index', 1)
            processor = result_thread.processor
            if getattr(processor, 'site_index', site_index) != site_index:
                return
            guard_cfg = {
                'transition_confirm_frames': self.sites_config.get(f'site{site_index}', {}).get('transition_confirm_frames', 3),
                'transition_min_dwell': self.sites_config.get(f'site{site_index}', {}).get('transition_min_dwell', 0.5),
            }
            processor.update_transition_guard_config(guard_cfg)
            LOGGER.info(f"状态机加固配置已同步到运行中的站点{site_index}处理器: {guard_cfg}")
        except Exception as e:
            LOGGER.warning(f"同步状态机加固配置到处理器失败: {e}")
