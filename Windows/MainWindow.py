"""
主窗口模块 - 行为检测AI系统GUI层

职责：
1. 窗口框架与界面初始化
2. 检测流程控制（启动/暂停/重置）
3. 相机管理与视频流处理
4. 多线程流水线装配：Camera采集 -> ImageDealThread推理 -> ResultDealThread业务处理
5. UI状态更新与步骤显示
"""

# 验证安装
import datetime
from datetime import datetime
import os

import cv2
from PySide6.QtWidgets import QMainWindow, QPushButton, QApplication, QMessageBox, QSpinBox, QDoubleSpinBox
from PySide6.QtCore import Slot, QCoreApplication, Qt, QTimer, QSize, Signal, QObject, QEvent
from PySide6.QtGui import QImage, QColor, QPixmap, QIcon
from ui.ui_Form_20260323 import Ui_MainWindow
from queue import Queue
from tools.CameraManager import Camera
from tools.ImageDealTool import ImageDealThread
from tools.ResultDealTool import ResultDealThread
from config.ConfigManager import ConfigManager
from config.LoggerSetting import *
import time
from ultralytics import YOLO


class SpinBoxWheelFilter(QObject):
    """SpinBox滚轮事件过滤器，阻止滚轮调整数值"""
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel:
            event.ignore()
            return True  # 拦截滚轮事件
        return super().eventFilter(obj, event)


class MainWindow(QMainWindow, Ui_MainWindow):
    """
    主窗口 - 行为检测 AI 系统（重构版）
    
    核心职责：
    1. 窗口框架和初始化
    2. 检测流程控制（启动/暂停/重置）
    3. 相机管理和视频流处理
    4. UI状态更新和步骤显示
    
    已拆分的模块：
    - ConfigPageManager: 配置页面管理
    - ModBusDebugController: ModBus设备调试
    - DataAnalysisController: 数据分析图表
    - LogManager: 日志管理
    """

    camera_opened = Signal(bool, str)
    # 班次结算完成（可能由统计定时线程触发，须经信号切回主线程更新UI）
    shift_settled = Signal()
    
    def __init__(self):
        super().__init__()
        self.setupUi(self)
        
        # 初始化核心组件
        self._translate = QCoreApplication.translate
        self.que = Queue(maxsize=3)
        self.display_que = Queue(maxsize=5)
        self.result_que = Queue(maxsize=10)
        
        # 初始化配置管理器
        self.config = ConfigManager()
        self.url = self.config.get_url()
        
        # 初始化站点配置
        self.sites_config = self.config.get_sites_config()
        self.current_site_index = self.config.get_current_site()
        
        # 初始化模型
        model_path = self.sites_config.get(f'site{self.current_site_index}', {}).get('model_path', '')
        self.model = YOLO(model_path) if model_path else None
        
        # 初始化状态变量
        self.result_set = set()
        self.camera_is_opened = False
        self.is_running = False
        self.is_detecting = False
        self.start_time = time.time()
        self.end_time = time.time()
        self.step_times = {}
        self.current_step_index = -1

        # 初始化相机和处理线程
        self.camera = Camera(self.url, self.que)
        self._previous_tab_index = 0
        self.image_thread = None
        self.result_thread = None
        self._current_processor = None
        
        # 连接信号和槽
        self.connect_signals()
        
        # 初始化UI状态
        self.initialize_ui()
        
        LOGGER.info("主窗口初始化完成")
    
    def connect_signals(self):
        """连接信号与槽"""
        # ========== 主页面控制按钮 ==========
        self.btn_start_pause.clicked.connect(self.on_start_pause_clicked)
        self.btn_reset.clicked.connect(self.on_reset_clicked)
        self.tab_widget.currentChanged.connect(self.on_page_tab_changed)
        self.camera_opened.connect(self._handle_camera_opened)
        self.shift_settled.connect(self._clear_detection_stats)
        
        # ========== 配置页面（委托给 ConfigPageManager）==========
        from Windows.controllers.ConfigPageManager import ConfigPageManager as CPM
        self.btn_browse_model.clicked.connect(CPM.get_instance().on_browse_model_clicked)
        self.btn_test_rtsp.clicked.connect(CPM.get_instance().on_test_rtsp_clicked)
        self.btn_save_config.clicked.connect(CPM.get_instance().on_save_config_clicked)
        self.btn_cancel_config.clicked.connect(CPM.get_instance().on_cancel_config_clicked)
        self.btn_add_step.clicked.connect(CPM.get_instance().on_add_step_clicked)
        self.btn_edit_step.clicked.connect(CPM.get_instance().on_edit_step_clicked)
        self.btn_delete_step.clicked.connect(CPM.get_instance().on_delete_step_clicked)
        self.btn_browse_image_log.clicked.connect(CPM.get_instance().on_browse_image_log_clicked)
        if hasattr(self, 'btn_cleanup_videos'):
            self.btn_cleanup_videos.clicked.connect(CPM.get_instance().on_cleanup_videos_clicked)
        self.combo_site_type.currentIndexChanged.connect(CPM.get_instance().on_site_type_changed)
        
        # 手套检查开关
        if hasattr(self, 'check_glove_enabled'):
            self.check_glove_enabled.stateChanged.connect(CPM.get_instance().on_glove_enable_changed)

        # 稳定观察层滤波开关（联动参数控件可用性）
        if hasattr(self, 'check_stable_filter_enabled'):
            self.check_stable_filter_enabled.stateChanged.connect(CPM.get_instance().on_stable_filter_enable_changed)
        
        # ModBus配置（ConfigPageManager）
        self.btn_test_modbus.clicked.connect(CPM.get_instance().on_test_modbus_clicked)
        self.check_modbus_enable.stateChanged.connect(CPM.get_instance().on_modbus_enable_changed)
        
        # ========== 数据分析页面（委托给 DataAnalysisController）==========
        from Windows.controllers.DataAnalysisController import DataAnalysisController as DAC
        self.btn_refresh_data.clicked.connect(DAC.get_instance().on_refresh_clicked)
        self.btn_settle_now.clicked.connect(DAC.get_instance().on_settle_now_clicked)
        self.btn_open_web.clicked.connect(DAC.get_instance().on_open_web_clicked)
        
        # ========== 日志页面（委托给 LogManager）==========
        from Windows.controllers.LogManager import LogManager as LM
        self.btn_refresh_text_log.clicked.connect(LM.get_instance().on_refresh_text_log)
        self.btn_clear_text_log.clicked.connect(LM.get_instance().on_clear_text_log)
        self.btn_export_text_log.clicked.connect(LM.get_instance().on_export_text_log)
        self.btn_refresh_image_log.clicked.connect(LM.get_instance().on_refresh_image_log)
        self.btn_clear_image_log.clicked.connect(LM.get_instance().on_clear_image_log)
        self.list_image_log.itemClicked.connect(LM.get_instance().on_image_log_clicked)
        self.btn_video_play.clicked.connect(LM.get_instance().on_video_play_clicked)
        self.log_tab_widget.currentChanged.connect(self._on_log_tab_changed)
        
        # ========== ModBus调试页面（委托给 ModBusDebugController）==========
        from Windows.controllers.ModBusDebugController import ModBusDebugController as MDC
        self.btn_mb_connect.clicked.connect(MDC.get_instance().on_connect_clicked)
        
        for i, btn in enumerate(self.output_buttons):
            btn.clicked.connect(lambda checked, idx=i: MDC.get_instance().on_output_channel_clicked(idx))
        
        self.btn_mb_all_on.clicked.connect(MDC.get_instance().on_all_on)
        self.btn_mb_all_off.clicked.connect(MDC.get_instance().on_all_off)
        self.btn_read_input.clicked.connect(MDC.get_instance().on_read_input)
        self.btn_reg_write.clicked.connect(MDC.get_instance().on_reg_write)
        self.btn_reg_read.clicked.connect(MDC.get_instance().on_reg_read)
        self.btn_clear_modbus_log.clicked.connect(MDC.get_instance().on_clear_log)
    
    def initialize_ui(self):
        """初始化UI状态"""
        # 设置站点下拉框
        self.setup_site_combobox()

        # 初始化步骤状态
        self.update_all_step_statuses()
        self.update_start_button_style()

        # 更新状态指示器
        self.update_status_indicator()

        # ========== 初始化各控制器 ==========
        from Windows.controllers.ConfigPageManager import ConfigPageManager
        from Windows.controllers.ModBusDebugController import ModBusDebugController
        from Windows.controllers.DataAnalysisController import DataAnalysisController
        from Windows.controllers.LogManager import LogManager
        
        ConfigPageManager.init(self, self.config, self.sites_config, self.url)
        CPM = ConfigPageManager.get_instance()
        CPM._suppress_dirty = True
        CPM.load_site_config_to_ui(self.current_site_index)
        CPM.load_log_paths_to_ui()
        CPM.load_modbus_config_to_ui()
        CPM._suppress_dirty = False

        sop_list = self.sites_config.get(f'site{self.current_site_index}', {}).get('sop', [])
        self.load_sop_content(sop_list)

        process_list = self.sites_config.get(f'site{self.current_site_index}', {}).get('process', [])
        self.update_process_steps(process_list)
        
        ModBusDebugController.init(self)
        ModBusDebugController.get_instance().init_page()
        
        DataAnalysisController.init(self, self.config)
        # 主窗口自身也注册结算回调：检测线程未运行（回调已注销）时，换班后实时页面同样需要清零
        self._register_shift_settlement_callback()
        
        LogManager.init(self, self.config)

        # 启动状态更新定时器
        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(self.update_status_indicator)
        self.status_timer.start(1000)

        # 启动视频日志定时清理定时器
        self.video_cleanup_timer = QTimer(self)
        self.video_cleanup_timer.timeout.connect(self._on_video_cleanup_timeout)
        self._start_video_cleanup_timer()

        self._init_modbus_status_indicator()
        self._disable_spinbox_wheel()
    
    def setup_site_combobox(self):
        """设置站点选择下拉框（动态从配置中读取站点列表）"""
        self.combo_site_type.clear()
        # 从 sites_config 字典动态提取站点索引，按数字排序
        site_indices = sorted(
            int(k.replace('site', '')) for k in self.sites_config if k.startswith('site') and k[4:].isdigit()
        )
        for i in site_indices:
            site_key = f'site{i}'
            if site_key in self.sites_config:
                site_name = self.sites_config[site_key]['name'].strip("'")
                if site_name:
                    self.combo_site_type.addItem(site_name)
        
        if self.combo_site_type.count() > 0:
            default_index = self.current_site_index - 1
            if 0 <= default_index < self.combo_site_type.count():
                self.combo_site_type.setCurrentIndex(default_index)
            else:
                self.combo_site_type.setCurrentIndex(0)

    def _disable_spinbox_wheel(self):
        """禁用所有SpinBox的滚轮调整功能，防止误操作"""
        import time
        
        # 延迟执行确保UI完全加载
        from PySide6.QtCore import QTimer as DisableTimer
        timer = DisableTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: self._do_disable_spinbox_wheel())
        timer.start(100)  # 100ms后执行
    
    def _do_disable_spinbox_wheel(self):
        """实际执行禁用滚轮操作"""
        disabled_count = 0
        
        # 禁用SpinBox和DoubleSpinBox的滚轮
        for spin in self.findChildren(QSpinBox) + self.findChildren(QDoubleSpinBox):
            spin.installEventFilter(SpinBoxWheelFilter(spin))
            spin.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            disabled_count += 1
        
        # 禁用ComboBox的滚轮（站点选择、手套选择等）
        from PySide6.QtWidgets import QComboBox
        for combo in self.findChildren(QComboBox):
            combo.installEventFilter(SpinBoxWheelFilter(combo))
            disabled_count += 1
        
        # 禁用CheckBox的滚轮
        from PySide6.QtWidgets import QCheckBox
        for checkbox in self.findChildren(QCheckBox):
            checkbox.installEventFilter(SpinBoxWheelFilter(checkbox))
            disabled_count += 1
        
        LOGGER.info(f"已禁用 {disabled_count} 个控件的滚轮调整功能")
    
    # ========== 核心检测流程控制 ==========
    
    def on_start_pause_clicked(self):
        """启动/暂停按钮点击事件"""
        self.is_running = not self.is_running
        
        if self.is_running:
            print("启动检测")
            if not self.camera_is_opened:
                if self.camera.is_opening:
                    self.show_msg("摄像头正在连接中，请稍候...")
                    return
                self.open_camera()
                return

            if self.camera_is_opened:
                self.start_detection()
                LOGGER.info("开始检测")
            else:
                self.is_running = False
                LOGGER.warning("相机未打开，无法开始检测")
                self.show_msg("请先打开相机")
        else:
            print("暂停检测")
            self.stop_detection()
            LOGGER.info("暂停检测")
        
        self.update_start_button_style()
    
    def on_reset_clicked(self):
        """重置按钮点击事件"""
        print("重置检测")
        self.stop_detection()
        self.reset_process_state()
        self.show_msg("已重置")
        LOGGER.info("重置检测")
    
    def open_camera(self):
        """异步打开相机，避免UI卡死"""
        if self.camera.is_opening:
            self.show_msg("摄像头正在连接中，请稍候...")
            return

        if hasattr(self, 'status_text'):
            self.status_text.setText("⟳ 连接中...")
            self.status_text.setStyleSheet("color: #FF9800; font-weight: bold;")
        self.show_msg("正在连接摄像头，请稍候...")

        self.camera.open_camera_async(callback=self._on_camera_opened)

    def _on_camera_opened(self, success, error_msg):
        """摄像头异步打开完成回调（从子线程调用，通过信号转到主线程）"""
        self.camera_opened.emit(success, error_msg)

    def _handle_camera_opened(self, success, error_msg):
        """处理摄像头打开结果（主线程执行）"""
        if success:
            self.camera.start_capture()
            self.camera_is_opened = True
            if hasattr(self, 'status_text'):
                self.status_text.setText("✓ 相机已连接")
                self.status_text.setStyleSheet("color: #4CAF50; font-weight: bold;")
            if hasattr(self, 'status_indicator'):
                self.status_indicator.setStyleSheet("""
                    QLabel {
                        background-color: #4CAF50;
                        border-radius: 8px;
                        border: none;
                    }
                """)
            LOGGER.info("相机连接成功")
            self.show_msg("相机连接成功，开始检测")
            self.start_detection()
            self.is_running = True
            self.update_start_button_style()
        else:
            self.camera_is_opened = False
            self.is_running = False
            if hasattr(self, 'status_text'):
                self.status_text.setText("✗ 连接失败")
                self.status_text.setStyleSheet("color: #F44336; font-weight: bold;")
            if hasattr(self, 'status_indicator'):
                self.status_indicator.setStyleSheet("""
                    QLabel {
                        background-color: #F44336;
                        border-radius: 8px;
                        border: none;
                    }
                """)
            LOGGER.error(f"打开相机失败: {error_msg}")
            self.show_msg(f"相机连接失败: {error_msg}")
            self.update_start_button_style()
    
    def start_detection(self):
        """启动检测流程"""
        if self.image_thread and self.image_thread.isRunning():
            return

        self.is_detecting = True
        self.start_time = time.time()
        self.step_times = {}

        self._ensure_step_bar_visible()

        site_config = self.sites_config.get(f'site{self.current_site_index}', {})
        conf = site_config.get('conf', 0.85)
        
        self.image_thread = ImageDealThread(
            self.model, self.que, self.display_que,
            self.result_que, self.current_site_index, conf=conf
        )
        self.image_thread.send_image.connect(self.on_receive_image)
        
        self.result_thread = ResultDealThread(
            self.result_que, self.model, self.current_site_index
        )
        self.result_thread.send_label.connect(self.on_receive_result)
        self.result_thread.send_processor_event.connect(self.on_processor_event)
        self._current_processor = self.result_thread.processor
        
        self.image_thread.start()
        self.result_thread.start()
        
        self.load_stats_for_site(self.current_site_index)
        
        self.update_status_indicator()
        LOGGER.info("检测线程已启动")
    
    def stop_detection(self):
        """停止检测流程"""
        self.is_detecting = False
        
        # 先释放处理器 IO 资源（视频 finalize / ModBus 断开 / 信号监控停止）
        # 必须在停止线程之前执行，否则 wait 可能因 IO 阻塞而超时
        if self._current_processor:
            try:
                self._current_processor.stop_video_logger()
                self._current_processor.stop_signal_monitor()
                self._current_processor.modbus_close()
            except Exception as e:
                LOGGER.error(f"释放处理器资源失败: {e}")
        
        if self.image_thread and self.image_thread.isRunning():
            self.image_thread.stop()
        
        if self.result_thread and self.result_thread.isRunning():
            self.result_thread.stop()
        self._current_processor = None
        
        self.end_time = time.time()
        self.clear_queues()
        self.update_status_indicator()
        LOGGER.info("检测已停止")
    
    def reload_model(self, site_index=None):
        """
        根据站点索引重新加载YOLO模型
        
        :param site_index: 站点索引(1-4)，默认使用当前站点
        :return: 新加载的模型对象
        """
        if site_index is None:
            site_index = self.current_site_index
        
        model_path = self.sites_config.get(f'site{site_index}', {}).get('model_path', '')
        if not model_path:
            LOGGER.warning(f"站点{site_index}未配置模型路径")
            return self.model
        
        LOGGER.info(f"正在为站点{site_index}加载模型: {model_path}")
        try:
            self.model = YOLO(model_path)
            LOGGER.info(f"站点{site_index}模型加载成功: {model_path}")
        except Exception as e:
            LOGGER.error(f"站点{site_index}模型加载失败: {e}")
        
        return self.model
    
    def reset_process_state(self):
        """重置处理状态——重置步骤状态并从Excel恢复统计栏数据"""
        self.current_step_index = -1
        self.update_all_step_statuses()
        self.label_video.setText("等待视频流连接...\n\n点击 ▶ 按钮开始检测")
        self.load_stats_for_site(self.current_site_index)
    
    def clear_queues(self):
        """清空所有队列"""
        while not self.que.empty():
            try:
                self.que.get_nowait()
            except Exception:
                break
        
        while not self.display_que.empty():
            try:
                self.display_que.get_nowait()
            except Exception:
                break
        
        while not self.result_que.empty():
            try:
                self.result_que.get_nowait()
            except Exception:
                break
    
    # ========== UI更新方法 ==========
    
    def update_start_button_style(self):
        """更新启动/暂停按钮样式"""
        if self.is_running:
            self.btn_start_pause.setStyleSheet(u"""
                QPushButton {
                    background-color: #F44336;
                    border-radius: 8px;
                    border: none;
                    color: white;
                    font-size: 20px;
                }
                QPushButton:hover {
                    background-color: #d32f2f;
                }
                QPushButton:pressed {
                    background-color: #b71c1c;
                }
            """)
            icon_start = QIcon()
            icon_start.addFile(u"images/stop.png", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
            self.btn_start_pause.setIcon(icon_start)
            self.btn_start_pause.setIconSize(QSize(24, 24))
        else:
            self.btn_start_pause.setStyleSheet(u"""
                QPushButton {
                    border-radius: 8px;
                    border: none;
                    color: white;
                    font-size: 20px;
                }
                QPushButton:hover {
                    background-color: #e6e6e6;
                }
                QPushButton:pressed {
                    background-color: #3d8b40;
                }
            """)
            icon_start = QIcon()
            icon_start.addFile(u"images/play.png", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
            self.btn_start_pause.setIcon(icon_start)
            self.btn_start_pause.setIconSize(QSize(24, 24))
    
    @Slot(object)
    def on_receive_image(self, frame):
        """接收并显示检测结果图像"""
        try:
            height, width, channel = frame.shape
            bytes_per_line = 3 * width
            q_image = QImage(frame.data, width, height, bytes_per_line, QImage.Format_RGB888).rgbSwapped()
            pixmap = QPixmap.fromImage(q_image)
            scaled_pixmap = pixmap.scaled(self.label_video.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.label_video.setPixmap(scaled_pixmap)
        except Exception as e:
            LOGGER.error(f"显示图像失败: {e}")
    
    @Slot(dict)
    def on_receive_result(self, result_data):
        """接收检测结果数据"""
        error = result_data.get('error', '')
        warning = result_data.get('warning', '')
        process = result_data.get('process', '')
        frame = result_data.get('frame')
        
        if error:
            self.show_msg(f"错误: {error}")
            if frame is not None:
                self.label_video.setPixmap(QPixmap.fromImage(frame))
        
        if warning:
            self.show_msg(f"警告: {warning}")
        
        if process:
            self.show_msg(f"当前工序: {process}")
            step_index = self._get_step_index_from_name(process)
            if step_index >= 0:
                self.current_step_index = step_index
                self.update_all_step_statuses()

    @Slot(str, object)
    def on_processor_event(self, event_type, data):
        """处理站点处理器事件"""
        if event_type == 'step_update':
            if isinstance(data, dict):
                proc_idx = data.get('current_index', -1)
                if proc_idx < 0:
                    self.current_step_index = -1
                elif proc_idx == 0:
                    self.current_step_index = -2
                else:
                    self.current_step_index = proc_idx - 1
                self.update_all_step_statuses()
        elif event_type == 'stats_update':
            if isinstance(data, dict):
                self.update_detection_stats(
                    total=data.get('total', 0),
                    correct=data.get('correct', 0),
                    error=data.get('error', 0),
                    ng_rate=data.get('ng_rate', 0)
                )
        elif event_type == 'message':
            if data:
                self.show_msg(str(data))
    
    def _get_step_index_from_name(self, process_name):
        """从工序名获取步骤索引"""
        site_config = self.sites_config.get(f'site{self.current_site_index}', {})
        process_list = site_config.get('process', [])
        
        for i, name in enumerate(process_list):
            if name == process_name:
                return i
        return -1
    
    def update_all_step_statuses(self):
        """更新所有步骤的状态显示"""
        if not hasattr(self, 'step_labels'):
            return
        num_steps = len(self.step_labels)

        visible_count = sum(1 for label in self.step_labels if not label.isHidden())
        if visible_count == 0 and num_steps > 0:
            LOGGER.warning("步骤条所有标签均为隐藏状态，尝试从配置恢复")
            self._recover_step_bar_from_config()

        if self.current_step_index == -1:
            for i in range(num_steps):
                self.update_step_status(i, 'normal')
            return
        if self.current_step_index == -2:
            if num_steps > 0:
                self.update_step_status(0, 'next')
            for i in range(1, num_steps):
                self.update_step_status(i, 'normal')
            return
        for i in range(num_steps):
            if i < self.current_step_index:
                self.update_step_status(i, 'completed')
            elif i == self.current_step_index:
                self.update_step_status(i, 'current')
            elif i == self.current_step_index + 1:
                self.update_step_status(i, 'next')
            else:
                self.update_step_status(i, 'normal')
    
    def update_process_steps(self, process_list):
        """更新步骤条标签文字，并隐藏多余标签"""
        if not hasattr(self, 'step_labels'):
            return
        if not isinstance(process_list, list):
            LOGGER.warning(f"update_process_steps: process_list 类型错误: {type(process_list)}")
            return
        for i, label in enumerate(self.step_labels):
            if i < len(process_list):
                label.setText(process_list[i])
                label.setVisible(True)
            else:
                label.setVisible(False)

    def _recover_step_bar_from_config(self):
        """从配置中恢复步骤条显示"""
        try:
            site_config = self.sites_config.get(f'site{self.current_site_index}', {})
            process_list = site_config.get('process', [])
            if process_list:
                self.update_process_steps(process_list)
                LOGGER.info(f"步骤条已从配置恢复: {len(process_list)}个步骤")
            else:
                for label in self.step_labels:
                    label.setVisible(True)
                LOGGER.warning("配置中无步骤数据，已显示所有步骤占位符")
        except Exception as e:
            LOGGER.error(f"恢复步骤条失败: {e}")
            for label in self.step_labels:
                label.setVisible(True)

    def _ensure_step_bar_visible(self):
        """确保步骤条可见——检测启动前的完整性验证"""
        if not hasattr(self, 'step_labels'):
            return
        visible_count = sum(1 for label in self.step_labels if not label.isHidden())
        if visible_count == 0:
            self._recover_step_bar_from_config()
        elif visible_count < len(self.step_labels):
            LOGGER.debug(f"步骤条部分可见: {visible_count}/{len(self.step_labels)}")
    
    def _register_shift_settlement_callback(self):
        """注册班次结算回调，使实时页面在换班结算后清零"""
        try:
            from tools.DataStatsManager import SiteDataRecorder
            SiteDataRecorder.register_settlement_callback(self._on_shift_settled)
        except Exception as e:
            LOGGER.warning(f"注册班次结算回调失败: {e}")
    
    def _unregister_shift_settlement_callback(self):
        """注销班次结算回调（窗口关闭时调用，避免向已销毁对象发信号）"""
        try:
            from tools.DataStatsManager import SiteDataRecorder
            SiteDataRecorder.unregister_settlement_callback(self._on_shift_settled)
        except Exception as e:
            LOGGER.debug(f"注销班次结算回调失败: {e}")
    
    def _on_shift_settled(self):
        """结算回调：由统计定时线程调用，只转发信号，不直接操作控件"""
        self.shift_settled.emit()
    
    @Slot()
    def _clear_detection_stats(self):
        """清空实时页面的统计卡片（主线程执行）"""
        self.update_detection_stats(0, 0, 0, 0)
        LOGGER.info("班次结算完成，实时页面统计已清零")
    
    def load_stats_for_site(self, site_index):
        """
        从DataStatsManager加载指定站点在当前班次的统计数据并更新UI
        
        场景：切换站点后重新加载对应sheet的统计数据
        优先读取内存缓存，缓存为空时从Excel文件直接读取
        """
        try:
            from tools.DataStatsManager import SiteDataRecorder
            stats = SiteDataRecorder.get_stats(site_index)
            if not stats:
                stats = SiteDataRecorder.read_excel_stats(site_index)
            if stats:
                total = stats.get('total', 0)
                correct = stats.get('correct', 0)
                error = stats.get('error', 0)
                ng_rate = (error / total * 100) if total > 0 else 0
                self.update_detection_stats(total, correct, error, ng_rate)
                LOGGER.info(f"站点{site_index}统计数据已加载: 总计{total} 正确{correct} 错误{error}")
            else:
                self.update_detection_stats(0, 0, 0, 0)
                LOGGER.debug(f"站点{site_index}当前班次无历史数据")
        except Exception as e:
            LOGGER.warning(f"加载站点{site_index}统计数据失败: {e}")

    def update_status_indicator(self):
        """更新状态指示器"""
        if self.is_running and self.is_detecting:
            elapsed = int(time.time() - self.start_time)
            hours, remainder = divmod(elapsed, 3600)
            minutes, seconds = divmod(remainder, 60)
            time_str = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
            
            if hasattr(self, 'label_video_time'):
                self.label_video_time.setText(time_str)
                self.label_video_time.setStyleSheet("color: #4CAF50; font-weight: bold;")
            if hasattr(self, 'status_text'):
                self.status_text.setText("运行中")
                self.status_text.setStyleSheet("color: #4CAF50; font-weight: bold;")
            if hasattr(self, 'status_indicator'):
                self.status_indicator.setStyleSheet("""
                    QLabel {
                        background-color: #4CAF50;
                        border-radius: 8px;
                        border: none;
                    }
                """)
        else:
            if hasattr(self, 'label_video_time'):
                self.label_video_time.setText("00:00:00")
                self.label_video_time.setStyleSheet("")
            if hasattr(self, 'status_text'):
                self.status_text.setText("待机")
                self.status_text.setStyleSheet("color: #9E9E9E;")
            if hasattr(self, 'status_indicator'):
                self.status_indicator.setStyleSheet("""
                    QLabel {
                        background-color: #9E9E9E;
                        border-radius: 8px;
                        border: none;
                    }
                """)

        self._update_modbus_indicator()

    def _init_modbus_status_indicator(self):
        """初始化Modbus通信连接状态指示灯（程序化添加到controls_layout）"""
        from PySide6.QtWidgets import QLabel, QWidget, QHBoxLayout

        self.modbus_status_container = QWidget(self.controls_container)
        self.modbus_status_container.setObjectName("modbus_status_container")
        self.modbus_status_layout = QHBoxLayout(self.modbus_status_container)
        self.modbus_status_layout.setSpacing(8)
        self.modbus_status_layout.setContentsMargins(0, 0, 0, 0)

        self.modbus_status_indicator = QLabel(self.modbus_status_container)
        self.modbus_status_indicator.setObjectName("modbus_status_indicator")
        self.modbus_status_indicator.setFixedSize(QSize(16, 16))
        self.modbus_status_indicator.setStyleSheet("""
            QLabel {
                background-color: #9E9E9E;
                border-radius: 8px;
                border: none;
            }
        """)
        self.modbus_status_indicator.setToolTip("Modbus通信状态：检测未启动")
        self.modbus_status_layout.addWidget(self.modbus_status_indicator)

        self.modbus_status_text = QLabel(self.modbus_status_container)
        self.modbus_status_text.setObjectName("modbus_status_text")
        self.modbus_status_text.setStyleSheet("QLabel { font-size: 12px; color: #9E9E9E; }")
        self.modbus_status_text.setText("Modbus连接")
        self.modbus_status_text.setToolTip("Modbus通信状态：检测未启动")
        self.modbus_status_layout.addWidget(self.modbus_status_text)

        self.controls_layout.insertWidget(
            self.controls_layout.indexOf(self.status_container) + 1,
            self.modbus_status_container
        )

        self._modbus_blink_state = False
        self._modbus_blink_timer = QTimer(self)
        self._modbus_blink_timer.timeout.connect(self._update_modbus_blink)

    def _start_video_cleanup_timer(self):
        """启动视频日志定时清理定时器"""
        try:
            log_paths = self.config.get_log_paths()
            interval_hours = log_paths.get('video_cleanup_interval_hours', 6)
            interval_ms = interval_hours * 3600 * 1000  # 转换为毫秒
            
            self.video_cleanup_timer.setInterval(interval_ms)
            self.video_cleanup_timer.start()
            
            LOGGER.info(f"视频日志定时清理已启动，间隔: {interval_hours}小时")
        except Exception as e:
            LOGGER.error(f"启动视频清理定时器失败: {e}")

    def _on_video_cleanup_timeout(self):
        """视频清理定时器触发回调"""
        try:
            from tools.video_logger import VideoLogger
            
            sites_config = self.config.get_sites_config()
            total_removed = 0
            total_freed_mb = 0
            
            for site_key, site_cfg in sites_config.items():
                temp_logger = VideoLogger(site_cfg)
                site_dir = temp_logger.site_output_dir
                
                if not os.path.exists(site_dir):
                    continue
                
                files_before = [f for f in os.listdir(site_dir) if os.path.isfile(os.path.join(site_dir, f))]
                size_before_mb = sum(os.path.getsize(os.path.join(site_dir, f)) for f in files_before) / (1024 * 1024)
                
                temp_logger._cleanup_old_files()
                
                files_after = [f for f in os.listdir(site_dir) if os.path.isfile(os.path.join(site_dir, f))]
                size_after_mb = sum(os.path.getsize(os.path.join(site_dir, f)) for f in files_after) / (1024 * 1024)
                
                removed_count = len(files_before) - len(files_after)
                freed_mb = size_before_mb - size_after_mb
                
                if removed_count > 0:
                    total_removed += removed_count
                    total_freed_mb += freed_mb
                    site_name = site_cfg.get('name', site_key)
                    LOGGER.info(f"[定时清理] 站点[{site_name}]删除{removed_count}个文件,释放{freed_mb:.1f}MB")
            
            if total_removed > 0:
                LOGGER.info(f"[定时清理完成] 共删除{total_removed}个文件,释放{total_freed_mb:.1f}MB")
                
        except Exception as e:
            LOGGER.error(f"定时清理视频失败: {e}", exc_info=True)

    def _update_modbus_indicator(self):
        """更新Modbus连接状态指示灯（每1s由status_timer触发）"""
        if not hasattr(self, 'modbus_status_indicator'):
            return

        processor = None
        if self._current_processor is not None:
            processor = self._current_processor
        elif hasattr(self, 'result_thread') and self.result_thread and hasattr(self.result_thread, 'processor'):
            processor = self.result_thread.processor
            self._current_processor = processor

        modbus_available = False
        modbus_enabled = False
        modbus_connected = False
        ip = "N/A"
        port = "-"

        if processor and hasattr(processor, 'modbus') and processor.modbus is not None:
            modbus_available = True
            mb = processor.modbus
            modbus_enabled = mb.is_enabled
            ip = mb.ip
            port = mb.port
            try:
                if modbus_enabled and hasattr(mb, '_client') and mb._client:
                    modbus_connected = mb._client.is_socket_open()
            except Exception:
                modbus_connected = False

        if not modbus_available or not modbus_enabled:
            self.modbus_status_indicator.setStyleSheet("""
                QLabel {
                    background-color: #9E9E9E;
                    border-radius: 8px;
                    border: none;
                }
            """)
            self.modbus_status_text.setText("Modbus连接")
            self.modbus_status_text.setStyleSheet("color: #9E9E9E; font-size: 12px;")
            tooltip = f"Modbus通信状态：{'未启用' if modbus_available else '未检测'}\nIP: {ip}:{port}"
            if self._modbus_blink_timer.isActive():
                self._modbus_blink_timer.stop()

        elif modbus_enabled and modbus_connected:
            self.modbus_status_indicator.setStyleSheet("""
                QLabel {
                    background-color: #4CAF50;
                    border-radius: 8px;
                    border: none;
                }
            """)
            self.modbus_status_text.setText("Modbus连接")
            self.modbus_status_text.setStyleSheet("color: #4CAF50; font-size: 12px; font-weight: bold;")
            tooltip = f"Modbus通信状态：连接正常\nIP: {ip}:{port}"
            if self._modbus_blink_timer.isActive():
                self._modbus_blink_timer.stop()

        else:
            if not self._modbus_blink_timer.isActive():
                self._modbus_blink_timer.start(500)
            tooltip = f"Modbus通信状态：连接异常\nIP: {ip}:{port}\n请检查设备连接和网络配置"

        self.modbus_status_indicator.setToolTip(tooltip)
        self.modbus_status_text.setToolTip(tooltip)

    def _update_modbus_blink(self):
        """Modbus状态灯闪烁动画（红灯闪烁，500ms/次）"""
        if not hasattr(self, 'modbus_status_indicator'):
            return
        self._modbus_blink_state = not self._modbus_blink_state
        color = "#F44336" if self._modbus_blink_state else "#FFCDD2"
        self.modbus_status_indicator.setStyleSheet(f"""
            QLabel {{
                background-color: {color};
                border-radius: 8px;
                border: none;
            }}
        """)
        self.modbus_status_text.setText("Modbus连接(异常)")
        self.modbus_status_text.setStyleSheet("color: #F44336; font-size: 12px; font-weight: bold;")
    
    def show_msg(self, msg):
        """显示消息提示"""
        if hasattr(self, 'statusbar'):
            self.statusbar.showMessage(msg, 3000)
        else:
            print(msg)
    
    def on_page_tab_changed(self, index):
        """页面标签切换事件"""
        tab_names = ["实时检测", "系统配置", "系统日志", "使用说明", "设备调试", "数据分析"]
        prev = self._previous_tab_index
        self._previous_tab_index = index

        if prev == 1 and index != 1:
            from Windows.controllers.ConfigPageManager import ConfigPageManager as CPM
            cpm = CPM.get_instance()
            if cpm.is_dirty():
                self.tab_widget.blockSignals(True)
                self.tab_widget.setCurrentIndex(1)
                self.tab_widget.blockSignals(False)
                self._previous_tab_index = 1

                msg_box = QMessageBox(self)
                msg_box.setWindowTitle("未保存的更改")
                msg_box.setText("配置有未保存的修改。\n\n是否在离开前保存更改？")
                msg_box.setIcon(QMessageBox.Warning)
                save_btn = msg_box.addButton("保存", QMessageBox.AcceptRole)
                discard_btn = msg_box.addButton("不保存", QMessageBox.DestructiveRole)
                cancel_btn = msg_box.addButton("取消", QMessageBox.RejectRole)
                msg_box.setDefaultButton(save_btn)
                msg_box.exec()

                clicked = msg_box.clickedButton()
                if clicked == save_btn:
                    cpm.on_save_config_clicked()
                    self._previous_tab_index = index
                    self.tab_widget.blockSignals(True)
                    self.tab_widget.setCurrentIndex(index)
                    self.tab_widget.blockSignals(False)
                elif clicked == discard_btn:
                    cpm.on_cancel_config_clicked()
                    self._previous_tab_index = index
                    self.tab_widget.blockSignals(True)
                    self.tab_widget.setCurrentIndex(index)
                    self.tab_widget.blockSignals(False)
                return

        self._on_tab_enter(index, tab_names)
    
    def _on_tab_enter(self, index, tab_names):
        """页面进入后的处理逻辑"""
        if index < len(tab_names):
            print(f"切换到页面: {tab_names[index]}")
            LOGGER.info(f"切换到页面: {tab_names[index]}")
        
        if index == 2:
            from Windows.controllers.LogManager import LogManager
            LogManager.get_instance()._populate_text_log_dates()
            LogManager.get_instance().on_refresh_text_log()
    
    def _on_log_tab_changed(self, index):
        """日志Tab切换事件"""
        from Windows.controllers.LogManager import LogManager
        if index == 0:
            LogManager.get_instance().on_refresh_text_log()
        elif index == 1:
            LogManager.get_instance().refresh_video_log_list()
    
    def reinitialize_camera(self):
        """重新初始化相机"""
        if self.camera_is_opened:
            self.camera.close_camera()
            self.camera_is_opened = False
        
        self.url = self.config.get_url()
        self.camera = Camera(self.url, self.que)
        self.open_camera()
    
    def resizeEvent(self, event):
        """窗口大小变化事件"""
        super().resizeEvent(event)
        window_width = self.width()
        video_height = int(window_width * 3 / 4)
        min_height = min(video_height, 450)
        if hasattr(self, 'video_container'):
            self.video_container.setMinimumSize(QSize(0, min_height))
    
    def closeEvent(self, event):
        """窗口关闭事件"""
        self.stop_detection()
        
        if self.camera_is_opened:
            self.camera.close_camera()
        
        # 停止所有控制器
        from Windows.controllers.ModBusDebugController import ModBusDebugController
        from Windows.controllers.DataAnalysisController import DataAnalysisController
        from Windows.controllers.LogManager import LogManager
        
        ModBusDebugController.get_instance().stop()
        DataAnalysisController.get_instance().stop()
        LogManager.get_instance().stop()
        
        # 控制器 stop() 内部会做最后一次结算并触发清零回调，故在其后注销
        self._unregister_shift_settlement_callback()
        
        self.status_timer.stop()
        LOGGER.info("应用程序已关闭")
        event.accept()
