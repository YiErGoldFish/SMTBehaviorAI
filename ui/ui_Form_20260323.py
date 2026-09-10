# -*- coding: utf-8 -*-

################################################################################
## 行为检测AI系统 - 主界面
## 设计要点：
## 1. 简洁的播放器风格控制按钮
## 2. 动态生成的横向步骤标签
## 3. 4：3视频显示区域
## 4. 底部关键数据统计
## 5. 顶部菜单栏切换多页面
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
                            QMetaObject, QObject, QPoint, QRect, QSize, QTime, QUrl, Qt, Signal)
from PySide6.QtGui import (QAction, QBrush, QColor, QConicalGradient, QCursor,
                           QFont, QFontDatabase, QGradient, QIcon, QImage, QKeySequence, QLinearGradient,
                           QPainter, QPalette, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
                               QMenu, QMenuBar, QPushButton, QSizePolicy, QSpacerItem,
                               QStatusBar, QTableWidget, QTableWidgetItem, QTextEdit, QToolBar, QVBoxLayout,
                               QWidget, QFileDialog, QScrollArea, QGroupBox, QFormLayout, QCheckBox, QTabWidget,
                               QSlider, QSpinBox, QDoubleSpinBox, QAbstractItemView)


class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        if not MainWindow.objectName():
            MainWindow.setObjectName(u"MainWindow")
        MainWindow.resize(1600, 900)
        MainWindow.setMinimumSize(QSize(1200, 700))

        # 设置窗口图标
        icon = QIcon()
        icon.addFile(u"images/Ai.ico", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        MainWindow.setWindowIcon(icon)

        # 设置全局样式
        MainWindow.setStyleSheet(u"""
            QMainWindow {
                background-color: #ffffff;
            }
            QLabel {
                font-family: "Microsoft YaHei", "SimHei";
            }
            QPushButton {
                font-family: "Microsoft YaHei", "SimHei";
                border-radius: 6px;
                padding: 8px 16px;
            }
            QMenuBar {
                background-color: #f8f9fa;
                border-bottom: 2px solid #e0e0e0;
                padding: 4px;
            }
            QMenuBar::item:selected {
                background-color: #e3f2fd;
            }
            QMenu {
                background-color: #ffffff;
                border: 1px solid #e0e0e0;
            }
            QStatusBar {
                background-color: #f5f5f5;
                border-top: 1px solid #e0e0e0;
            }
        """)

        # 创建中心部件
        self.centralwidget = QWidget(MainWindow)
        self.centralwidget.setObjectName(u"centralwidget")

        # 主垂直布局
        self.verticalLayout = QVBoxLayout(self.centralwidget)
        self.verticalLayout.setSpacing(0)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.verticalLayout.setContentsMargins(0, 0, 0, 0)

        # 创建QTabWidget作为主容器
        self.tab_widget = QTabWidget(self.centralwidget)
        self.tab_widget.setObjectName(u"tab_widget")
        self.tab_widget.setStyleSheet(u"""
            QTabWidget::pane {
                border: none;
                background-color: transparent;
            }
            QTabBar {
                background-color: #f8f9fa;
                border: none;
            }
            QTabBar::tab {
                background-color: #e0e0e0;
                border: 1px solid #cccccc;
                border-bottom: none;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                padding: 6px 12px;
                margin-right: 4px;
                font-weight: bold;
                font-size: 13px;
                color: #666666;
                min-height: 18px;
            }
            QTabBar::tab:selected {
                background-color: #ffffff;
                color: #2196F3;
                border-bottom: 1px solid #ffffff;
            }
            QTabBar::tab:hover:!selected {
                background-color: #f0f0f0;
            }
        """)

        # 页面 1: 主页面（实时检测）
        self.page_main = QWidget()
        self.page_main.setObjectName(u"page_main")
        self.setup_main_page()
        self.tab_widget.addTab(self.page_main, "📊 实时检测")

        # 页面 2: 配置页面
        self.page_config = QWidget()
        self.page_config.setObjectName(u"page_config")
        self.setup_config_page()
        self.tab_widget.addTab(self.page_config, "⚙️ 系统配置")

        # 页面 3: 日志页面
        self.page_log = QWidget()
        self.page_log.setObjectName(u"page_log")
        self.setup_log_page()
        self.tab_widget.addTab(self.page_log, "📝 系统日志")

        # 页面 4: 帮助页面
        self.page_help = QWidget()
        self.page_help.setObjectName(u"page_help")
        self.setup_help_page()
        self.tab_widget.addTab(self.page_help, "❓ 使用说明")

        # 页面 5: ModBus调试页面
        self.page_modbus = QWidget()
        self.page_modbus.setObjectName(u"page_modbus")
        self.setup_modbus_debug_page()
        self.tab_widget.addTab(self.page_modbus, "🔌 设备调试")

        # 页面 6: 数据分析页面
        self.page_data_analysis = QWidget()
        self.page_data_analysis.setObjectName(u"page_data_analysis")
        self.setup_data_analysis_page()
        self.tab_widget.addTab(self.page_data_analysis, "📊 数据分析")

        self.verticalLayout.addWidget(self.tab_widget)

        MainWindow.setCentralWidget(self.centralwidget)

        # 连接信号槽
        self.retranslateUi(MainWindow)
        QMetaObject.connectSlotsByName(MainWindow)

    def setup_main_page(self):
        """设置主页面布局（实时检测页面）- 左右统计栏 + 中央视频"""
        self.verticalLayout_main = QVBoxLayout(self.page_main)
        self.verticalLayout_main.setSpacing(8)
        self.verticalLayout_main.setObjectName(u"verticalLayout_main")
        self.verticalLayout_main.setContentsMargins(10, 5, 10, 5)

        # 步骤状态区域（顶部水平铺满）
        self.steps_container = QWidget(self.page_main)
        self.steps_container.setObjectName(u"steps_container")
        self.steps_container.setMinimumSize(QSize(0, 50))
        self.steps_container.setMaximumSize(QSize(16777215, 60))
        self.steps_container.setStyleSheet(u"""
            QWidget#steps_container {
                background-color: #ffffff;
                border: none;
            }
        """)

        self.steps_layout = QHBoxLayout(self.steps_container)
        self.steps_layout.setSpacing(8)
        self.steps_layout.setObjectName(u"steps_layout")
        self.steps_layout.setContentsMargins(5, 0, 5, 0)

        self.step_labels = []
        for i in range(4):
            step_label = QLabel(self.steps_container)
            step_label.setObjectName(f"step_label_{i}")
            step_label.setMinimumSize(QSize(0, 50))
            step_label.setAlignment(Qt.AlignCenter)
            step_label.setStyleSheet(u"""
                QLabel {
                    background-color: transparent;
                    border: none;
                    font-size: 13px;
                    font-weight: bold;
                    padding: 8px;
                    color: #999999;
                    border-radius:0px;
                }
            """)
            step_label.setText(f"步骤{i + 1}")
            self.step_labels.append(step_label)
            self.steps_layout.addWidget(step_label)

        self.verticalLayout_main.addWidget(self.steps_container)

        # 中间区域：左侧统计 | 视频 | 右侧统计
        self.middle_container = QWidget(self.page_main)
        self.middle_container.setObjectName(u"middle_container")
        self.middle_layout = QHBoxLayout(self.middle_container)
        self.middle_layout.setSpacing(6)
        self.middle_layout.setObjectName(u"middle_layout")
        self.middle_layout.setContentsMargins(0, 0, 0, 0)

        # 左侧统计栏
        self.stats_left = self.create_stats_panel("left")
        self.middle_layout.addWidget(self.stats_left, 0)

        # 视频显示区域 (16:9 比例，自适应拉伸)
        self.video_container = QWidget(self.page_main)
        self.video_container.setObjectName(u"video_container")
        self.video_container.setMinimumSize(QSize(400, 225))
        self.video_container.setStyleSheet(u"""
            QWidget#video_container {
                background-color: #000000;
                border-radius: 4px;
                border: 2px solid #e0e0e0;
            }
        """)

        self.video_layout = QVBoxLayout(self.video_container)
        self.video_layout.setSpacing(0)
        self.video_layout.setObjectName(u"video_layout")
        self.video_layout.setContentsMargins(0, 0, 0, 0)

        self.label_video = QLabel(self.video_container)
        self.label_video.setObjectName(u"label_video")
        self.label_video.setAlignment(Qt.AlignCenter)
        self.label_video.setStyleSheet(u"color: #333333; font-size: 16px; background-color: #000000;")
        self.video_layout.addWidget(self.label_video)

        self.middle_layout.addWidget(self.video_container, 1)

        # 右侧统计栏
        self.stats_right = self.create_stats_panel("right")
        self.middle_layout.addWidget(self.stats_right, 0)

        self.verticalLayout_main.addWidget(self.middle_container, 1)

        # 控制按钮区域
        self.controls_container = QWidget(self.page_main)
        self.controls_container.setObjectName(u"controls_container")
        self.controls_container.setMinimumSize(QSize(0, 40))
        self.controls_container.setMaximumSize(QSize(16777215, 70))
        self.controls_container.setStyleSheet(u"""
            QWidget#controls_container {
                background-color: #ffffff;
                border: none;
            }
        """)

        self.controls_layout = QHBoxLayout(self.controls_container)
        self.controls_layout.setSpacing(15)
        self.controls_layout.setObjectName(u"controls_layout")
        self.controls_layout.setContentsMargins(10, 5, 10, 5)

        self.status_container = QWidget(self.controls_container)
        self.status_container.setObjectName(u"status_container")
        self.status_layout = QHBoxLayout(self.status_container)
        self.status_layout.setSpacing(8)
        self.status_layout.setContentsMargins(0, 0, 0, 0)

        self.status_indicator = QLabel(self.status_container)
        self.status_indicator.setObjectName(u"status_indicator")
        self.status_indicator.setFixedSize(QSize(16, 16))
        self.status_indicator.setStyleSheet(u"""
            QLabel {
                background-color: #4CAF50;
                border-radius: 8px;
                border: none;
            }
        """)
        self.status_layout.addWidget(self.status_indicator)

        self.status_text = QLabel(self.status_container)
        self.status_text.setObjectName(u"status_text")
        self.status_text.setStyleSheet(u"QLabel { font-size: 12px; color: #666666; }")
        self.status_text.setText("相机已连接")
        self.status_layout.addWidget(self.status_text)

        self.controls_layout.addWidget(self.status_container)
        self.controls_layout.addStretch(1)

        self.btn_start_pause = QPushButton(self.controls_container)
        self.btn_start_pause.setObjectName(u"btn_start_pause")
        self.btn_start_pause.setMinimumSize(QSize(42, 42))
        self.btn_start_pause.setMaximumSize(QSize(42, 42))
        self.btn_start_pause.setStyleSheet(u"""
            QPushButton { border-radius: 7px; border: 2px solid #388E3C; color: white; }
            QPushButton:hover { background-color: #e6e6e6; border: 2px solid #2E7D32; }
            QPushButton:pressed { background-color: #3d8b40; border: 2px solid #1B5E20; }
        """)
        icon_start = QIcon()
        icon_start.addFile(u"images/play.png", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.btn_start_pause.setIcon(icon_start)
        self.btn_start_pause.setIconSize(QSize(22, 22))
        self.controls_layout.addWidget(self.btn_start_pause)

        self.btn_reset = QPushButton(self.controls_container)
        self.btn_reset.setObjectName(u"btn_reset")
        self.btn_reset.setMinimumSize(QSize(42, 42))
        self.btn_reset.setMaximumSize(QSize(42, 42))
        self.btn_reset.setStyleSheet(u"""
            QPushButton { border-radius: 7px; color: white; }
            QPushButton:hover { background-color: #e6e6e6; }
            QPushButton:pressed { background-color: #0a6bc4; border: 2px solid #0D47A1; }
        """)
        icon_reset = QIcon()
        icon_reset.addFile(u"images/reset.png", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.btn_reset.setIcon(icon_reset)
        self.btn_reset.setIconSize(QSize(22, 22))
        self.controls_layout.addWidget(self.btn_reset)

        self.controls_layout.addStretch(1)

        self.logo_label = QLabel(self.controls_container)
        self.logo_label.setObjectName(u"logo_label")
        self.logo_label.setFixedSize(QSize(100, 36))
        self.logo_label.setAlignment(Qt.AlignCenter)
        self.logo_label.setStyleSheet(u"QLabel { background-color: transparent; border: none; }")
        logo_pixmap = QPixmap(u"images/logo.png")
        if not logo_pixmap.isNull():
            scaled_logo = logo_pixmap.scaled(100, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.logo_label.setPixmap(scaled_logo)
        else:
            self.logo_label.setText("LOGO")
        self.controls_layout.addWidget(self.logo_label)

        self.verticalLayout_main.addWidget(self.controls_container)

        # 底部状态栏
        self.bottom_status = QLabel(self.page_main)
        self.bottom_status.setObjectName(u"bottom_status")
        self.bottom_status.setMinimumSize(QSize(0, 10))
        self.bottom_status.setAlignment(Qt.AlignCenter)
        self.bottom_status.setStyleSheet(u"""
            QLabel { color: #666666; font-size: 10px; border-top: 1px solid #eeeeee; }
        """)
        self.verticalLayout_main.addWidget(self.bottom_status)

    def create_stats_panel(self, side):
        """创建统计面板 - 左侧4个统计卡片，右侧SOP面板"""
        panel = QWidget()
        panel.setObjectName(f"stats_{side}_panel")
        panel.setStyleSheet(u"""
            QWidget#stats_left_panel, QWidget#stats_right_panel {
                background-color: transparent;
                border: none;
            }
        """)

        if side == "left":
            # 左侧：4个统计卡片，宽度增加
            panel.setFixedWidth(180)
            layout = QVBoxLayout(panel)
            layout.setSpacing(60)
            layout.setObjectName(u"stats_left_layout")
            layout.setContentsMargins(8, 20, 8, 20)

            # 4个统计项
            items = [
                ("检测数量", "0", "#2196F3", "#E3F2FD", "#BBDEFB"),  # 浅蓝
                ("正确作业", "0", "#4CAF50", "#E8F5E9", "#C8E6C9"),  # 浅绿
                ("错误作业", "0", "#F44336", "#FFEBEE", "#FFCDD2"),  # 浅红
                ("NG 比例", "0.00%", "#F44336", "#FFEBEE", "#FFCDD2"),  # 浅红
            ]

            # 顶部弹簧
            layout.addStretch(1)

            for title, value, text_color, bg_color, border_color in items:
                widget = self._create_stat_card(panel, title, value, text_color, bg_color, border_color)
                layout.addWidget(widget)

            # 底部弹簧
            layout.addStretch(1)

        else:
            # 右侧：SOP面板，宽度增加
            panel.setFixedWidth(220)
            layout = QVBoxLayout(panel)
            layout.setSpacing(10)
            layout.setObjectName(u"stats_right_layout")
            layout.setContentsMargins(10, 15, 10, 15)

            # SOP标题
            sop_title = QLabel(panel)
            sop_title.setObjectName(u"sop_title")
            sop_title.setText("作业规范 (SOP)")
            sop_title.setAlignment(Qt.AlignCenter)
            sop_title.setStyleSheet(u"""
                QLabel {
                    font-size: 16px;
                    font-weight: bold;
                    color: #333333;
                    background-color: #f5f5f5;
                    border-radius: 8px;
                    padding: 10px;
                }
            """)
            layout.addWidget(sop_title)

            # SOP内容区域（可滚动）
            self.sop_content = QTextEdit(panel)
            self.sop_content.setObjectName(u"sop_content")
            self.sop_content.setReadOnly(True)
            self.sop_content.setStyleSheet(u"""
                QTextEdit {
                    background-color: #FFF8E1;
                    border: 2px solid #FFB300;
                    border-radius: 10px;
                    padding: 15px;
                    font-size: 15px;
                    line-height: 2.0;
                    color: #333333;
                    font-weight: 500;
                }
            """)
            self.sop_content.setPlaceholderText("请选择站点以加载SOP...")
            layout.addWidget(self.sop_content, 1)

        return panel

    def _create_stat_card(self, parent, title, value, text_color, bg_color, border_color):
        """创建统计卡片 - 圆角卡片带固定浅色系背景"""
        card = QFrame(parent)
        card.setObjectName(f"stat_card_{title}")
        card.setFixedHeight(95)
        card.setStyleSheet(f"""
            QFrame#stat_card_{title} {{
                background-color: {bg_color};
                border-radius: 12px;
                border: 2px solid {border_color};
            }}
        """)

        v_layout = QVBoxLayout(card)
        v_layout.setSpacing(4)
        v_layout.setContentsMargins(8, 10, 8, 10)
        v_layout.setAlignment(Qt.AlignCenter)

        label_value = QLabel(card)
        label_value.setObjectName(f"label_value_v_{title}")
        label_value.setAlignment(Qt.AlignCenter)
        label_value.setStyleSheet(f"""
            QLabel {{
                font-size: 28px;
                color: {text_color};
                font-weight: bold;
                font-family: "Arial", "Microsoft YaHei";
                background-color: transparent;
            }}
        """)
        label_value.setText(value)
        v_layout.addWidget(label_value)

        label_title = QLabel(card)
        label_title.setObjectName(f"label_title_v_{title}")
        label_title.setAlignment(Qt.AlignCenter)
        label_title.setStyleSheet(u"""
            QLabel {
                font-size: 13px;
                color: #555555;
                font-weight: 500;
                background-color: transparent;
            }
        """)
        label_title.setText(title)
        v_layout.addWidget(label_title)

        return card

    def setup_help_page(self):
        """设置帮助页面"""
        self.verticalLayout_help = QVBoxLayout(self.page_help)
        self.verticalLayout_help.setSpacing(15)
        self.verticalLayout_help.setObjectName(u"verticalLayout_help")
        self.verticalLayout_help.setContentsMargins(20, 10, 20, 10)

        # 设置帮助页面全局字体大小
        self.page_help.setStyleSheet(u"""
            QWidget {
                font-size: 14px;
            }
            QGroupBox {
                font-size: 15px;
                font-weight: bold;
            }
            QLabel {
                font-size: 14px;
            }
            QTextEdit {
                font-size: 14px;
                line-height: 1.6;
            }
        """)

        # 帮助内容区域
        scroll_area = QScrollArea(self.page_help)
        scroll_area.setObjectName(u"scroll_area_help")
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet(u"""
            QScrollArea {
                border: none;
                background-color: transparent;
            }
        """)

        # 滚动区域内容部件
        scroll_content = QWidget()
        scroll_content.setObjectName(u"scroll_content_help")
        scroll_content.setGeometry(QRect(0, 0, 780, 600))

        self.help_layout = QVBoxLayout(scroll_content)
        self.help_layout.setSpacing(18)
        self.help_layout.setObjectName(u"help_layout")
        self.help_layout.setContentsMargins(20, 15, 20, 20)

        # 使用说明部分 1：系统介绍
        group_intro = QGroupBox(scroll_content)
        group_intro.setObjectName(u"group_intro")
        group_intro.setTitle("📖 系统介绍")
        intro_layout = QVBoxLayout(group_intro)
        intro_text = QTextEdit(group_intro)
        intro_text.setReadOnly(True)
        intro_text.setMaximumHeight(100)
        intro_text.setStyleSheet(u"""
            QTextEdit {
                border: none;
                background-color: transparent;
            }
        """)
        intro_text.setPlainText("行为检测 AI 系统是一款基于计算机视觉技术的智能监控系统，可实时分析作业人员的操作行为，\n自动识别作业步骤并判断操作是否合规。")
        intro_layout.addWidget(intro_text)
        self.help_layout.addWidget(group_intro)

        # 使用说明部分 2：快速开始
        group_quickstart = QGroupBox(scroll_content)
        group_quickstart.setObjectName(u"group_quickstart")
        group_quickstart.setTitle("🚀 快速开始")
        quickstart_layout = QVBoxLayout(group_quickstart)
        
        steps_quickstart = [
            "1. 点击顶部标签【📊 实时检测】进入主检测页面",
            "2. 在系统配置中设置站点类型和模型路径",
            "3. 配置视频流地址并测试连接",
            "4. 点击绿色播放按钮 ▶ 开始检测",
            "5. 系统会自动识别作业步骤并显示状态"
        ]
        
        for step_text in steps_quickstart:
            step_label = QLabel(step_text, group_quickstart)
            step_label.setWordWrap(True)
            step_label.setStyleSheet(u"""
                QLabel {
                    font-size: 13px;
                    padding: 5px;
                    line-height: 1.8;
                }
            """)
            quickstart_layout.addWidget(step_label)
        
        self.help_layout.addWidget(group_quickstart)

        # 使用说明部分 3：功能说明
        group_features = QGroupBox(scroll_content)
        group_features.setObjectName(u"group_features")
        group_features.setTitle("🎯 功能说明")
        features_layout = QVBoxLayout(group_features)
        
        features = [
            "• 实时检测：显示视频流和作业步骤状态，顶部显示当前作业步骤",
            "• 步骤标签：绿色表示当前步骤，浅绿表示已完成，蓝色表示下一步",
            "• 控制按钮：绿色圆形按钮启动/暂停，蓝色圆形按钮重置",
            "• 数据统计：底部显示检测数量、正确作业、错误作业和 NG 比例",
            "• 系统配置：设置站点类型、模型路径、视频流地址和作业步骤",
            "• 系统日志：查看文本日志和图片日志，支持筛选和导出"
        ]
        
        for feature_text in features:
            feature_label = QLabel(feature_text, group_features)
            feature_label.setWordWrap(True)
            feature_label.setStyleSheet(u"""
                QLabel {
                    font-size: 13px;
                    padding: 5px;
                }
            """)
            features_layout.addWidget(feature_label)
        
        self.help_layout.addWidget(group_features)

        # 使用说明部分 4：按钮操作
        group_buttons = QGroupBox(scroll_content)
        group_buttons.setObjectName(u"group_buttons")
        group_buttons.setTitle("🔘 按钮操作")
        buttons_layout = QVBoxLayout(group_buttons)
        
        buttons = [
            "▶ 播放按钮（绿色）：点击启动检测，运行中变为红色暂停按钮 ⏸",
            "⏸ 暂停按钮（红色）：点击暂停检测，停止后变回绿色播放按钮 ▶",
            "↺ 重置按钮（蓝色）：点击重置所有步骤状态和统计数据"
        ]
        
        for button_text in buttons:
            button_label = QLabel(button_text, group_buttons)
            button_label.setWordWrap(True)
            button_label.setStyleSheet(u"""
                QLabel {
                    font-size: 13px;
                    padding: 5px;
                    font-weight: bold;
                }
            """)
            buttons_layout.addWidget(button_label)
        
        self.help_layout.addWidget(group_buttons)

        # 使用说明部分 5：注意事项
        group_notes = QGroupBox(scroll_content)
        group_notes.setObjectName(u"group_notes")
        group_notes.setTitle("⚠️ 注意事项")
        notes_layout = QVBoxLayout(group_notes)
        
        notes = [
            "• 请确保视频流地址正确，并在配置后测试连接",
            "• 模型文件必须存在于指定路径，格式为 .pt",
            "• 检测过程中请保持摄像头视野清晰，避免遮挡",
            "• 如遇检测异常，请查看系统日志中的错误信息",
            "• 支持 16:9 比例的视频显示，可自由拉伸窗口"
        ]
        
        for note_text in notes:
            note_label = QLabel(note_text, group_notes)
            note_label.setWordWrap(True)
            note_label.setStyleSheet(u"""
                QLabel {
                    font-size: 13px;
                    padding: 5px;
                    color: #d32f2f;
                }
            """)
            notes_layout.addWidget(note_label)
        
        self.help_layout.addWidget(group_notes)

        # 添加弹簧使内容顶部对齐
        self.help_layout.addStretch(1)

        # 将内容部件设置为滚动区域的部件
        scroll_area.setWidget(scroll_content)
        self.verticalLayout_help.addWidget(scroll_area)

        # 底部联系信息
        self.label_contact = QLabel(self.page_help)
        self.label_contact.setObjectName(u"label_contact")
        self.label_contact.setAlignment(Qt.AlignCenter)
        self.label_contact.setStyleSheet(u"""
            QLabel {
                color: #666666;
                font-size: 12px;
                border-top: 1px solid #eeeeee;
                padding-top: 10px;
            }
        """)
        self.verticalLayout_help.addWidget(self.label_contact)

    def setup_modbus_debug_page(self):
        """设置ModBus调试页面"""
        self.verticalLayout_modbus = QVBoxLayout(self.page_modbus)
        self.verticalLayout_modbus.setSpacing(15)
        self.verticalLayout_modbus.setObjectName(u"verticalLayout_modbus")
        self.verticalLayout_modbus.setContentsMargins(20, 10, 20, 10)

        # 页面全局样式
        self.page_modbus.setStyleSheet(u"""
            QWidget {
                font-size: 14px;
            }
            QGroupBox {
                font-size: 15px;
                font-weight: bold;
            }
            QLabel {
                font-size: 14px;
            }
            QPushButton {
                font-size: 14px;
            }
            QLineEdit, QSpinBox {
                font-size: 14px;
            }
        """)

        # ========== 连接配置区 ==========
        self.group_modbus_conn = QGroupBox(self.page_modbus)
        self.group_modbus_conn.setObjectName(u"group_modbus_conn")

        conn_layout = QHBoxLayout(self.group_modbus_conn)
        conn_layout.setSpacing(15)
        conn_layout.setObjectName(u"conn_layout")

        # IP地址
        label_ip = QLabel(self.group_modbus_conn)
        label_ip.setText("IP地址:")
        conn_layout.addWidget(label_ip)

        self.line_mb_debug_ip = QLineEdit(self.group_modbus_conn)
        self.line_mb_debug_ip.setObjectName(u"line_mb_debug_ip")
        self.line_mb_debug_ip.setMinimumSize(QSize(180, 30))
        self.line_mb_debug_ip.setPlaceholderText("192.168.1.7")
        conn_layout.addWidget(self.line_mb_debug_ip)

        # 端口
        label_port = QLabel(self.group_modbus_conn)
        label_port.setText("端口:")
        conn_layout.addWidget(label_port)

        self.spin_mb_debug_port = QSpinBox(self.group_modbus_conn)
        self.spin_mb_debug_port.setObjectName(u"spin_mb_debug_port")
        self.spin_mb_debug_port.setMinimumSize(QSize(100, 30))
        self.spin_mb_debug_port.setRange(1, 65535)
        self.spin_mb_debug_port.setValue(8234)
        conn_layout.addWidget(self.spin_mb_debug_port)

        conn_layout.addSpacing(20)

        # 连接/断开按钮
        self.btn_mb_connect = QPushButton(self.group_modbus_conn)
        self.btn_mb_connect.setObjectName(u"btn_mb_connect")
        self.btn_mb_connect.setMinimumSize(QSize(100, 36))
        self.btn_mb_connect.setStyleSheet(u"""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                font-weight: bold;
                border-radius: 6px;
            }
            QPushButton:hover { background-color: #45a049; }
        """)
        conn_layout.addWidget(self.btn_mb_connect)

        # 状态指示
        self.label_mb_status = QLabel(self.group_modbus_conn)
        self.label_mb_status.setObjectName(u"label_mb_status")
        self.label_mb_status.setMinimumSize(QSize(120, 25))
        self.label_mb_status.setAlignment(Qt.AlignCenter)
        self.label_mb_status.setStyleSheet("""
            QLabel {
                background-color: #f44336;
                color: white;
                border-radius: 4px;
                padding: 5px 10px;
                font-weight: bold;
            }
        """)
        conn_layout.addWidget(self.label_mb_status)

        conn_layout.addStretch(1)
        self.verticalLayout_modbus.addWidget(self.group_modbus_conn)

        # ========== 功能区域（左右分栏） ==========
        self.modbus_content = QWidget(self.page_modbus)
        self.horizontalLayout_modbus = QHBoxLayout(self.modbus_content)
        self.horizontalLayout_modbus.setSpacing(20)
        self.horizontalLayout_modbus.setContentsMargins(0, 0, 0, 0)

        # ===== 左侧：线圈输出控制 =====
        self.group_output = QGroupBox(self.modbus_content)
        self.group_output.setObjectName(u"group_output")

        output_layout = QVBoxLayout(self.group_output)
        output_layout.setSpacing(12)
        output_layout.setObjectName(u"output_layout")
        output_layout.setContentsMargins(15, 15, 15, 15)

        # 输出通道标题行
        header_output = QWidget()
        header_layout_out = QHBoxLayout(header_output)
        header_layout_out.setContentsMargins(0, 0, 0, 0)
        
        lbl_addr = QLabel("地址:")
        lbl_addr.setStyleSheet("font-weight: bold;")
        header_layout_out.addWidget(lbl_addr)
        
        self.spin_output_addr = QSpinBox()
        self.spin_output_addr.setRange(0, 65535)
        self.spin_output_addr.setValue(0)
        self.spin_output_addr.setMinimumWidth(80)
        header_layout_out.addWidget(self.spin_output_addr)
        
        header_layout_out.addStretch(1)
        
        self.btn_mb_all_on = QPushButton("全部ON")
        self.btn_mb_all_on.setObjectName(u"btn_mb_all_on")
        self.btn_mb_all_on.setStyleSheet("background-color: #4CAF50; color: white; border-radius: 4px;")
        header_layout_out.addWidget(self.btn_mb_all_on)
        
        self.btn_mb_all_off = QPushButton("全部OFF")
        self.btn_mb_all_off.setObjectName(u"btn_mb_all_off")
        self.btn_mb_all_off.setStyleSheet("background-color: #f44336; color: white; border-radius: 4px;")
        header_layout_out.addWidget(self.btn_mb_all_off)
        
        output_layout.addWidget(header_output)

        # 8个输出通道按钮
        self.output_buttons = []
        grid_output = QGridLayout()
        grid_output.setSpacing(8)
        for i in range(8):
            btn = QPushButton(f"通道{i+1}")
            btn.setObjectName(f"btn_mb_out_{i}")
            btn.setCheckable(True)
            btn.setMinimumHeight(40)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #e0e0e0;
                    border: 2px solid #bdbdbd;
                    border-radius: 6px;
                    font-weight: bold;
                    font-size: 13px;
                }
                QPushButton:checked {
                    background-color: #4CAF50;
                    border-color: #388E3C;
                    color: white;
                }
                QPushButton:hover:!checked {
                    background-color: #eeeeee;
                }
            """)
            row, col = divmod(i, 2)
            grid_output.addWidget(btn, row, col)
            self.output_buttons.append(btn)

        output_layout.addLayout(grid_output)
        output_layout.addStretch(1)
        self.horizontalLayout_modbus.addWidget(self.group_output, 1)

        # ===== 右侧：输入状态读取 =====
        self.group_input = QGroupBox(self.modbus_content)
        self.group_input.setObjectName(u"group_input")

        input_layout = QVBoxLayout(self.group_input)
        input_layout.setSpacing(12)
        input_layout.setObjectName(u"input_layout")
        input_layout.setContentsMargins(15, 15, 15, 15)

        # 输入读取控制行
        header_input = QWidget()
        header_layout_in = QHBoxLayout(header_input)
        header_layout_in.setContentsMargins(0, 0, 0, 0)
        
        lbl_in_addr = QLabel("起始地址:")
        lbl_in_addr.setStyleSheet("font-weight: bold;")
        header_layout_in.addWidget(lbl_in_addr)
        
        self.spin_input_addr = QSpinBox()
        self.spin_input_addr.setRange(0, 65535)
        self.spin_input_addr.setValue(0)
        self.spin_input_addr.setMinimumWidth(80)
        header_layout_in.addWidget(self.spin_input_addr)
        
        header_layout_in.addSpacing(10)
        
        lbl_count = QLabel("数量:")
        header_layout_in.addWidget(lbl_count)
        
        self.spin_input_count = QSpinBox()
        self.spin_input_count.setRange(1, 64)
        self.spin_input_count.setValue(8)
        self.spin_input_count.setMinimumWidth(60)
        header_layout_in.addWidget(self.spin_input_count)
        
        header_layout_in.addStretch(1)
        
        self.btn_read_input = QPushButton("🔄 刷新读取")
        self.btn_read_input.setObjectName(u"btn_mb_read_input")
        self.btn_read_input.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                font-weight: bold;
                border-radius: 6px;
                padding: 6px 16px;
            }
            QPushButton:hover { background-color: #1976D2; }
        """)
        header_layout_in.addWidget(self.btn_read_input)
        
        input_layout.addWidget(header_input)

        # 输入状态显示区域（动态生成）
        self.input_status_widget = QWidget()
        self.input_grid_layout = QGridLayout(self.input_status_widget)
        self.input_grid_layout.setSpacing(8)
        self.input_labels = []
        for i in range(8):
            frame = QFrame()
            frame.setObjectName(f"frame_input_{i}")
            frame.setStyleSheet("""
                QFrame {
                    background-color: #e0e0e0;
                    border: 2px solid #bdbdbd;
                    border-radius: 6px;
                }
            """)
            frame.setFixedHeight(45)
            
            fl = QHBoxLayout(frame)
            fl.setContentsMargins(8, 0, 8, 0)
            
            lbl_ch = QLabel(f"IN{i+1}")
            lbl_ch.setStyleSheet("font-weight: bold; font-size: 12px;")
            fl.addWidget(lbl_ch)
            
            lbl_val = QLabel("OFF")
            lbl_val.setObjectName(f"lbl_input_val_{i}")
            lbl_val.setAlignment(Qt.AlignCenter)
            lbl_val.setStyleSheet("color: #757575; font-weight: bold; font-size: 13px;")
            fl.addWidget(lbl_val)
            
            row, col = divmod(i, 2)
            self.input_grid_layout.addWidget(frame, row, col)
            self.input_labels.append((frame, lbl_val))

        input_layout.addWidget(self.input_status_widget)
        input_layout.addStretch(1)
        self.horizontalLayout_modbus.addWidget(self.group_input, 1)

        self.verticalLayout_modbus.addWidget(self.modbus_content, 1)

        # ========== 寄存器操作区 ==========
        self.group_register = QGroupBox(self.page_modbus)
        self.group_register.setObjectName(u"group_register")

        reg_layout = QHBoxLayout(self.group_register)
        reg_layout.setSpacing(15)
        reg_layout.setObjectName(u"reg_layout")
        reg_layout.setContentsMargins(15, 15, 15, 15)

        # 寄存器写入
        write_group = QWidget()
        wg_layout = QVBoxLayout(write_group)
        wg_layout.setContentsMargins(0, 0, 0, 0)
        
        wg_header = QHBoxLayout()
        wg_header.addWidget(QLabel("寄存器地址:"))
        self.spin_reg_write_addr = QSpinBox()
        self.spin_reg_write_addr.setRange(0, 65535)
        self.spin_reg_write_addr.setValue(0)
        self.spin_reg_write_addr.setMinimumWidth(80)
        wg_header.addWidget(self.spin_reg_write_addr)
        wg_header.addWidget(QLabel("值:"))
        self.line_reg_write_val = QLineEdit()
        self.line_reg_write_val.setObjectName(u"line_reg_write_val")
        self.line_reg_write_val.setMaximumWidth(100)
        self.line_reg_write_val.setPlaceholderText("数值")
        wg_header.addWidget(self.line_reg_write_val)
        wg_layout.addLayout(wg_header)
        
        self.btn_reg_write = QPushButton("✏ 写入寄存器")
        self.btn_reg_write.setObjectName(u"btn_mb_reg_write")
        self.btn_reg_write.setStyleSheet("""
            QPushButton {
                background-color: #FF9800;
                color: white;
                font-weight: bold;
                border-radius: 6px;
                padding: 8px 20px;
            }
            QPushButton:hover { background-color: #F57C00; }
        """)
        wg_layout.addWidget(self.btn_reg_write)
        reg_layout.addWidget(write_group)

        # 分隔线
        line_sep = QFrame()
        line_sep.setFrameShape(QFrame.Shape.VLine)
        line_sep.setStyleSheet("color: #cccccc;")
        reg_layout.addWidget(line_sep)

        # 寄存器读取
        read_group = QWidget()
        rg_layout = QVBoxLayout(read_group)
        rg_layout.setContentsMargins(0, 0, 0, 0)
        
        rg_header = QHBoxLayout()
        rg_header.addWidget(QLabel("起始地址:"))
        self.spin_reg_read_addr = QSpinBox()
        self.spin_reg_read_addr.setRange(0, 65535)
        self.spin_reg_read_addr.setValue(0)
        self.spin_reg_read_addr.setMinimumWidth(80)
        rg_header.addWidget(self.spin_reg_read_addr)
        rg_header.addWidget(QLabel("数量:"))
        self.spin_reg_read_count = QSpinBox()
        self.spin_reg_read_count.setRange(1, 32)
        self.spin_reg_read_count.setValue(4)
        self.spin_reg_read_count.setMinimumWidth(60)
        rg_header.addWidget(self.spin_reg_read_count)
        rg_layout.addLayout(rg_header)
        
        reg_btn_row = QHBoxLayout()
        self.btn_reg_read = QPushButton("📖 读取寄存器")
        self.btn_reg_read.setObjectName(u"btn_mb_reg_read")
        self.btn_reg_read.setStyleSheet("""
            QPushButton {
                background-color: #9C27B0;
                color: white;
                font-weight: bold;
                border-radius: 6px;
                padding: 8px 20px;
            }
            QPushButton:hover { background-color: #7B1FA2; }
        """)
        reg_btn_row.addWidget(self.btn_reg_read)
        rg_layout.addLayout(reg_btn_row)
        
        self.label_reg_result = QLabel()
        self.label_reg_result.setObjectName(u"label_reg_result")
        self.label_reg_result.setAlignment(Qt.AlignCenter)
        self.label_reg_result.setStyleSheet("""
            QLabel {
                background-color: #f5f5f5;
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 8px;
                color: #333;
                font-family: Consolas, monospace;
            }
        """)
        self.label_reg_result.setMinimumHeight(30)
        rg_layout.addWidget(self.label_reg_result)
        
        reg_layout.addWidget(read_group)
        reg_layout.addStretch(1)
        self.verticalLayout_modbus.addWidget(self.group_register)

        # ========== 日志显示区 ==========
        self.group_modbus_log = QGroupBox(self.page_modbus)
        self.group_modbus_log.setObjectName(u"group_modbus_log")

        log_layout = QVBoxLayout(self.group_modbus_log)
        log_layout.setSpacing(10)
        log_layout.setContentsMargins(15, 15, 15, 15)

        log_btn_row = QHBoxLayout()
        self.btn_clear_modbus_log = QPushButton("清空日志")
        self.btn_clear_modbus_log.setObjectName(u"btn_mb_clear_log")
        self.btn_clear_modbus_log.setStyleSheet("""
            QPushButton {
                background-color: #607D8B;
                color: white;
                border-radius: 4px;
                padding: 5px 15px;
            }
        """)
        log_btn_row.addWidget(self.btn_clear_modbus_log)
        log_btn_row.addStretch(1)
        log_layout.addLayout(log_btn_row)

        self.text_modbus_log = QTextEdit(self.group_modbus_log)
        self.text_modbus_log.setObjectName(u"text_modbus_log")
        self.text_modbus_log.setReadOnly(True)
        self.text_modbus_log.setMinimumHeight(120)
        self.text_modbus_log.setStyleSheet("""
            QTextEdit {
                background-color: #1e1e1e;
                color: #00ff00;
                border: 1px solid #333;
                border-radius: 4px;
                font-family: Consolas, 'Courier New', monospace;
                font-size: 12px;
                padding: 10px;
            }
        """)
        self.text_modbus_log.setPlainText("[系统] ModBus调试工具就绪\n[提示] 配置IP和端口后点击连接\n")
        log_layout.addWidget(self.text_modbus_log)

        self.verticalLayout_modbus.addWidget(self.group_modbus_log)

    def setup_data_analysis_page(self):
        """设置数据分析页面"""
        from PySide6.QtWidgets import QDateEdit, QTableWidget, QTableWidgetItem
        from datetime import date, timedelta
        
        self.verticalLayout_data = QVBoxLayout(self.page_data_analysis)
        self.verticalLayout_data.setSpacing(15)
        self.verticalLayout_data.setContentsMargins(20, 10, 20, 10)

        # ===== 顶部控制栏 =====
        control_widget = QWidget()
        control_layout = QHBoxLayout(control_widget)
        control_layout.setContentsMargins(0, 0, 0, 0)
        
        # 开始日期
        label_start = QLabel("开始日期:")
        control_layout.addWidget(label_start)
        self.date_start = QDateEdit()
        self.date_start.setCalendarPopup(True)
        self.date_start.setDate(date.today() - timedelta(days=7))
        self.date_start.setObjectName(u"date_start")
        control_layout.addWidget(self.date_start)
        
        # 结束日期
        label_end = QLabel("结束日期:")
        control_layout.addWidget(label_end)
        self.date_end = QDateEdit()
        self.date_end.setCalendarPopup(True)
        self.date_end.setDate(date.today())
        self.date_end.setObjectName(u"date_end")
        control_layout.addWidget(self.date_end)
        
        control_layout.addSpacing(20)
        
        # 刷新按钮
        self.btn_refresh_data = QPushButton("🔄 刷新数据")
        self.btn_refresh_data.setObjectName(u"btn_refresh_data")
        self.btn_refresh_data.setMinimumSize(QSize(120, 35))
        self.btn_refresh_data.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                font-weight: bold;
                border-radius: 6px;
                padding: 8px 16px;
            }
            QPushButton:hover { background-color: #1976D2; }
        """)
        control_layout.addWidget(self.btn_refresh_data)
        
        # 手动结算按钮
        self.btn_settle_now = QPushButton("📝 立即结算")
        self.btn_settle_now.setObjectName(u"btn_settle_now")
        self.btn_settle_now.setMinimumSize(QSize(120, 35))
        self.btn_settle_now.setStyleSheet("""
            QPushButton {
                background-color: #FF9800;
                color: white;
                font-weight: bold;
                border-radius: 6px;
                padding: 8px 16px;
            }
            QPushButton:hover { background-color: #F57C00; }
        """)
        control_layout.addWidget(self.btn_settle_now)
        
        # 打开网页按钮
        self.btn_open_web = QPushButton("🌐 网页分析")
        self.btn_open_web.setObjectName(u"btn_open_web")
        self.btn_open_web.setMinimumSize(QSize(120, 35))
        self.btn_open_web.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                font-weight: bold;
                border-radius: 6px;
                padding: 8px 16px;
            }
            QPushButton:hover { background-color: #388E3C; }
        """)
        control_layout.addWidget(self.btn_open_web)
        
        control_layout.addStretch(1)
        self.verticalLayout_data.addWidget(control_widget)

        # ===== 图表区域（使用 matplotlib 嵌入） =====
        self.group_chart = QGroupBox(self.page_data_analysis)
        self.group_chart.setTitle("数据趋势图表")
        self.group_chart.setObjectName(u"group_chart")
        
        chart_layout = QVBoxLayout(self.group_chart)
        chart_layout.setSpacing(10)
        chart_layout.setContentsMargins(15, 15, 15, 15)
        
        # matplotlib 图表容器
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
        from matplotlib.figure import Figure
        
        self.fig = Figure(figsize=(12, 5), dpi=100)
        self.fig.patch.set_facecolor('#f8f9fa')
        
        # 创建子图：NG率趋势 + 作业量柱状图
        self.ax_ng_rate = self.fig.add_subplot(121)  # NG率趋势图
        self.ax_volume = self.fig.add_subplot(122)   # 作业量柱状图
        
        self.canvas = FigureCanvas(self.fig)
        chart_layout.addWidget(self.canvas)
        
        self.verticalLayout_data.addWidget(self.group_chart, stretch=3)

        # ===== 数据表格区域 =====
        self.group_table = QGroupBox(self.page_data_analysis)
        self.group_table.setTitle("详细数据表格")
        self.group_table.setObjectName(u"group_table")
        
        table_layout = QVBoxLayout(self.group_table)
        table_layout.setSpacing(10)
        table_layout.setContentsMargins(15, 15, 15, 15)
        
        self.table_data_analysis = QTableWidget()
        self.table_data_analysis.setObjectName(u"table_data_analysis")
        self.table_data_analysis.setColumnCount(7)
        self.table_data_analysis.setHorizontalHeaderLabels(
            ['日期', '班次', '站点', '作业数量', '正确数量', '失败数量', 'NG率']
        )
        self.table_data_analysis.horizontalHeader().setStretchLastSection(True)
        self.table_data_analysis.setAlternatingRowColors(True)
        self.table_data_analysis.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_data_analysis.setMinimumHeight(200)
        table_layout.addWidget(self.table_data_analysis)
        
        # 统计摘要行
        summary_widget = QWidget()
        summary_layout = QHBoxLayout(summary_widget)
        summary_layout.setContentsMargins(0, 10, 0, 0)
        
        self.label_total_summary = QLabel()
        self.label_total_summary.setObjectName(u"label_total_summary")
        self.label_total_summary.setStyleSheet("""
            QLabel {
                background-color: #E3F2FD;
                color: #1565C0;
                font-weight: bold;
                font-size: 14px;
                padding: 10px 20px;
                border-radius: 6px;
            }
        """)
        self.label_total_summary.setAlignment(Qt.AlignCenter)
        summary_layout.addWidget(self.label_total_summary)
        
        table_layout.addWidget(summary_widget)
        self.verticalLayout_data.addWidget(self.group_table, stretch=2)

    def setup_config_page(self):
        """设置配置页面"""
        self.verticalLayout_config = QVBoxLayout(self.page_config)
        self.verticalLayout_config.setSpacing(15)
        self.verticalLayout_config.setObjectName(u"verticalLayout_config")
        self.verticalLayout_config.setContentsMargins(20, 10, 20, 10)

        # 创建滚动区域
        scroll_area = QScrollArea(self.page_config)
        scroll_area.setObjectName(u"scroll_area_config")
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet(u"""
            QScrollArea {
                border: none;
                background-color: transparent;
            }
        """)

        # 滚动区域内容部件
        scroll_content = QWidget()
        scroll_content.setObjectName(u"scroll_content")
        scroll_content.setGeometry(QRect(0, 0, 780, 600))
        # 设置配置页面全局字体大小
        scroll_content.setStyleSheet(u"""
            QWidget {
                font-size: 14px;
            }
            QGroupBox {
                font-size: 15px;
                font-weight: bold;
            }
            QLabel {
                font-size: 14px;
            }
            QPushButton {
                font-size: 14px;
            }
            QComboBox {
                font-size: 14px;
            }
            QLineEdit {
                font-size: 14px;
            }
            QListWidget {
                font-size: 14px;
            }
        """)

        self.config_layout = QVBoxLayout(scroll_content)
        self.config_layout.setSpacing(20)
        self.config_layout.setObjectName(u"config_layout")
        self.config_layout.setContentsMargins(20, 15, 20, 20)

        # 站点配置组
        self.group_site = QGroupBox(scroll_content)
        self.group_site.setObjectName(u"group_site")
        self.group_site.setMinimumSize(QSize(0, 150))

        site_layout = QFormLayout(self.group_site)
        site_layout.setObjectName(u"site_layout")
        site_layout.setLabelAlignment(Qt.AlignRight)
        site_layout.setFormAlignment(Qt.AlignLeading | Qt.AlignLeft | Qt.AlignTop)
        site_layout.setHorizontalSpacing(20)
        site_layout.setVerticalSpacing(15)

        # 站点类型选择
        self.label_site_type = QLabel(self.group_site)
        self.label_site_type.setObjectName(u"label_site_type")
        site_layout.setWidget(0, QFormLayout.LabelRole, self.label_site_type)

        self.combo_site_type = QComboBox(self.group_site)
        self.combo_site_type.setObjectName(u"combo_site_type")
        self.combo_site_type.setMinimumSize(QSize(200, 30))
        # 站点选项在 MainWindow.setup_site_combobox() 中动态填充
        site_layout.setWidget(0, QFormLayout.FieldRole, self.combo_site_type)

        # 模型路径
        self.label_model_path = QLabel(self.group_site)
        self.label_model_path.setObjectName(u"label_model_path")
        site_layout.setWidget(1, QFormLayout.LabelRole, self.label_model_path)

        self.horizontalLayout_model = QHBoxLayout()
        self.horizontalLayout_model.setObjectName(u"horizontalLayout_model")

        self.line_model_path = QLineEdit(self.group_site)
        self.line_model_path.setObjectName(u"line_model_path")
        self.line_model_path.setMinimumSize(QSize(300, 30))
        self.horizontalLayout_model.addWidget(self.line_model_path)

        self.btn_browse_model = QPushButton(self.group_site)
        self.btn_browse_model.setObjectName(u"btn_browse_model")
        self.btn_browse_model.setMinimumSize(QSize(80, 30))
        self.horizontalLayout_model.addWidget(self.btn_browse_model)

        site_layout.setLayout(1, QFormLayout.FieldRole, self.horizontalLayout_model)

        # 置信度阈值
        self.label_conf = QLabel(self.group_site)
        self.label_conf.setObjectName(u"label_conf")
        site_layout.setWidget(2, QFormLayout.LabelRole, self.label_conf)

        self.spin_conf = QDoubleSpinBox(self.group_site)
        self.spin_conf.setObjectName(u"spin_conf")
        self.spin_conf.setMinimumSize(QSize(120, 30))
        self.spin_conf.setRange(0.1, 1.0)
        self.spin_conf.setSingleStep(0.05)
        self.spin_conf.setValue(0.85)
        self.spin_conf.setDecimals(2)
        site_layout.setWidget(2, QFormLayout.FieldRole, self.spin_conf)

        self.config_layout.addWidget(self.group_site)

        # 视频流配置组
        self.group_video = QGroupBox(scroll_content)
        self.group_video.setObjectName(u"group_video")

        video_layout = QFormLayout(self.group_video)
        video_layout.setObjectName(u"video_layout")
        video_layout.setHorizontalSpacing(20)
        video_layout.setVerticalSpacing(15)

        # 视频流地址
        self.label_video_url = QLabel(self.group_video)
        self.label_video_url.setObjectName(u"label_video_url")
        video_layout.setWidget(0, QFormLayout.LabelRole, self.label_video_url)

        self.line_video_url = QLineEdit(self.group_video)
        self.line_video_url.setObjectName(u"line_video_url")
        self.line_video_url.setMinimumSize(QSize(400, 30))
        video_layout.setWidget(0, QFormLayout.FieldRole, self.line_video_url)

        # RTSP测试按钮
        self.label_test = QLabel(self.group_video)
        self.label_test.setObjectName(u"label_test")
        video_layout.setWidget(1, QFormLayout.LabelRole, self.label_test)

        self.btn_test_rtsp = QPushButton(self.group_video)
        self.btn_test_rtsp.setObjectName(u"btn_test_rtsp")
        self.btn_test_rtsp.setMinimumSize(QSize(100, 30))
        video_layout.setWidget(1, QFormLayout.FieldRole, self.btn_test_rtsp)

        self.config_layout.addWidget(self.group_video)

        # 作业步骤配置组
        self.group_steps = QGroupBox(scroll_content)
        self.group_steps.setObjectName(u"group_steps")
        self.group_steps.setMinimumSize(QSize(0, 200))

        steps_layout = QVBoxLayout(self.group_steps)
        steps_layout.setObjectName(u"steps_layout_config")

        self.label_steps_info = QLabel(self.group_steps)
        self.label_steps_info.setObjectName(u"label_steps_info")
        self.label_steps_info.setWordWrap(True)
        steps_layout.addWidget(self.label_steps_info)

        # 步骤列表（使用QListWidget或QTableWidget）
        self.list_steps = QListWidget(self.group_steps)
        self.list_steps.setObjectName(u"list_steps")
        self.list_steps.setMinimumSize(QSize(0, 150))
        # 设置默认字体避免警告
        steps_font = QFont()
        steps_font.setPointSize(10)
        self.list_steps.setFont(steps_font)
        self.list_steps.setStyleSheet(u"""
            QListWidget {
                border: 1px solid #cccccc;
                border-radius: 0px;
                padding: 5px;
            }
            QListWidget::item {
                padding: 8px;
                border-bottom: 1px solid #eeeeee;
            }
            QListWidget::item:selected {
                background-color: #e3f2fd;
            }
        """)

        # 添加示例步骤
        steps = [
            "空载具状态",
            "载具放置",
            "取PCB板1",
            "PCB板1目检",
            "取PCB板2",
            "PCB板2目检",
            "取PCB板3",
            "PCB板3目检"
        ]

        for step in steps:
            item = QListWidgetItem(step)
            self.list_steps.addItem(item)

        steps_layout.addWidget(self.list_steps)

        # 步骤编辑按钮
        self.horizontalLayout_steps = QHBoxLayout()
        self.horizontalLayout_steps.setObjectName(u"horizontalLayout_steps")

        self.btn_add_step = QPushButton(self.group_steps)
        self.btn_add_step.setObjectName(u"btn_add_step")
        self.horizontalLayout_steps.addWidget(self.btn_add_step)

        self.btn_edit_step = QPushButton(self.group_steps)
        self.btn_edit_step.setObjectName(u"btn_edit_step")
        self.horizontalLayout_steps.addWidget(self.btn_edit_step)

        self.btn_delete_step = QPushButton(self.group_steps)
        self.btn_delete_step.setObjectName(u"btn_delete_step")
        self.horizontalLayout_steps.addWidget(self.btn_delete_step)

        self.horizontalLayout_steps.addStretch(1)
        steps_layout.addLayout(self.horizontalLayout_steps)

        self.config_layout.addWidget(self.group_steps)

        # 手套类型配置
        self.group_glove = QGroupBox(scroll_content)
        self.group_glove.setObjectName(u"group_glove")

        glove_layout = QFormLayout(self.group_glove)
        glove_layout.setObjectName(u"glove_layout")
        glove_layout.setLabelAlignment(Qt.AlignRight)
        glove_layout.setHorizontalSpacing(20)
        glove_layout.setVerticalSpacing(15)

        # 启用手套检查
        self.label_glove_check = QLabel(self.group_glove)
        self.label_glove_check.setObjectName(u"label_glove_check")
        glove_layout.setWidget(0, QFormLayout.LabelRole, self.label_glove_check)

        self.check_glove_enabled = QCheckBox(self.group_glove)
        self.check_glove_enabled.setObjectName(u"check_glove_enabled")
        self.check_glove_enabled.setChecked(True)
        glove_layout.setWidget(0, QFormLayout.FieldRole, self.check_glove_enabled)

        # 合规手套类型
        self.label_glove_type = QLabel(self.group_glove)
        self.label_glove_type.setObjectName(u"label_glove_type")
        glove_layout.setWidget(1, QFormLayout.LabelRole, self.label_glove_type)

        self.combo_glove_type = QComboBox(self.group_glove)
        self.combo_glove_type.setObjectName(u"combo_glove_type")
        self.combo_glove_type.setMinimumSize(QSize(150, 30))
        self.combo_glove_type.addItem("PVC-Glove")
        self.combo_glove_type.addItem("PU-Glove")
        glove_layout.setWidget(1, QFormLayout.FieldRole, self.combo_glove_type)

        self.config_layout.addWidget(self.group_glove)

        # 稳定观察层配置组（阶段一时序滤波参数）
        self.group_stable_filter = QGroupBox(scroll_content)
        self.group_stable_filter.setObjectName(u"group_stable_filter")

        stable_filter_layout = QFormLayout(self.group_stable_filter)
        stable_filter_layout.setObjectName(u"stable_filter_layout")
        stable_filter_layout.setLabelAlignment(Qt.AlignRight)
        stable_filter_layout.setHorizontalSpacing(20)
        stable_filter_layout.setVerticalSpacing(15)

        # 说明文字（跨列）
        self.label_stable_filter_info = QLabel(self.group_stable_filter)
        self.label_stable_filter_info.setObjectName(u"label_stable_filter_info")
        self.label_stable_filter_info.setWordWrap(True)
        self.label_stable_filter_info.setText(
            "时序滤波可平滑YOLO单帧检测抖动，提升站点状态判定稳定性；保存后重启检测生效")
        stable_filter_layout.setWidget(0, QFormLayout.SpanningRole, self.label_stable_filter_info)

        # 启用稳定滤波
        self.label_stable_filter_enabled = QLabel(self.group_stable_filter)
        self.label_stable_filter_enabled.setObjectName(u"label_stable_filter_enabled")
        stable_filter_layout.setWidget(1, QFormLayout.LabelRole, self.label_stable_filter_enabled)

        self.check_stable_filter_enabled = QCheckBox(self.group_stable_filter)
        self.check_stable_filter_enabled.setObjectName(u"check_stable_filter_enabled")
        self.check_stable_filter_enabled.setChecked(True)
        stable_filter_layout.setWidget(1, QFormLayout.FieldRole, self.check_stable_filter_enabled)

        # 出现确认帧数
        self.label_filter_enter_frames = QLabel(self.group_stable_filter)
        self.label_filter_enter_frames.setObjectName(u"label_filter_enter_frames")
        stable_filter_layout.setWidget(2, QFormLayout.LabelRole, self.label_filter_enter_frames)

        self.spin_filter_enter_frames = QSpinBox(self.group_stable_filter)
        self.spin_filter_enter_frames.setObjectName(u"spin_filter_enter_frames")
        self.spin_filter_enter_frames.setRange(1, 60)
        self.spin_filter_enter_frames.setValue(3)
        stable_filter_layout.setWidget(2, QFormLayout.FieldRole, self.spin_filter_enter_frames)

        # 消失确认帧数
        self.label_filter_exit_frames = QLabel(self.group_stable_filter)
        self.label_filter_exit_frames.setObjectName(u"label_filter_exit_frames")
        stable_filter_layout.setWidget(3, QFormLayout.LabelRole, self.label_filter_exit_frames)

        self.spin_filter_exit_frames = QSpinBox(self.group_stable_filter)
        self.spin_filter_exit_frames.setObjectName(u"spin_filter_exit_frames")
        self.spin_filter_exit_frames.setRange(1, 60)
        self.spin_filter_exit_frames.setValue(5)
        stable_filter_layout.setWidget(3, QFormLayout.FieldRole, self.spin_filter_exit_frames)

        # 计数滤波窗口
        self.label_filter_count_window = QLabel(self.group_stable_filter)
        self.label_filter_count_window.setObjectName(u"label_filter_count_window")
        stable_filter_layout.setWidget(4, QFormLayout.LabelRole, self.label_filter_count_window)

        self.spin_filter_count_window = QSpinBox(self.group_stable_filter)
        self.spin_filter_count_window.setObjectName(u"spin_filter_count_window")
        self.spin_filter_count_window.setRange(1, 60)
        self.spin_filter_count_window.setValue(7)
        stable_filter_layout.setWidget(4, QFormLayout.FieldRole, self.spin_filter_count_window)

        self.config_layout.addWidget(self.group_stable_filter)

        # 状态机加固配置组（阶段二迁移确认+最短驻留参数）
        self.group_transition_guard = QGroupBox(scroll_content)
        self.group_transition_guard.setObjectName(u"group_transition_guard")

        transition_guard_layout = QFormLayout(self.group_transition_guard)
        transition_guard_layout.setObjectName(u"transition_guard_layout")
        transition_guard_layout.setLabelAlignment(Qt.AlignRight)
        transition_guard_layout.setHorizontalSpacing(20)
        transition_guard_layout.setVerticalSpacing(15)

        # 说明文字（跨列）
        self.label_transition_guard_info = QLabel(self.group_transition_guard)
        self.label_transition_guard_info.setObjectName(u"label_transition_guard_info")
        self.label_transition_guard_info.setWordWrap(True)
        self.label_transition_guard_info.setText(
            "迁移确认要求条件连续多帧成立才切换状态，最短驻留防止状态来回横跳；保存后重启检测生效")
        transition_guard_layout.setWidget(0, QFormLayout.SpanningRole, self.label_transition_guard_info)

        # 迁移确认帧数
        self.label_transition_confirm_frames = QLabel(self.group_transition_guard)
        self.label_transition_confirm_frames.setObjectName(u"label_transition_confirm_frames")
        transition_guard_layout.setWidget(1, QFormLayout.LabelRole, self.label_transition_confirm_frames)

        self.spin_transition_confirm_frames = QSpinBox(self.group_transition_guard)
        self.spin_transition_confirm_frames.setObjectName(u"spin_transition_confirm_frames")
        self.spin_transition_confirm_frames.setRange(1, 30)
        self.spin_transition_confirm_frames.setValue(3)
        transition_guard_layout.setWidget(1, QFormLayout.FieldRole, self.spin_transition_confirm_frames)

        # 最短驻留时间
        self.label_transition_min_dwell = QLabel(self.group_transition_guard)
        self.label_transition_min_dwell.setObjectName(u"label_transition_min_dwell")
        transition_guard_layout.setWidget(2, QFormLayout.LabelRole, self.label_transition_min_dwell)

        self.spin_transition_min_dwell = QDoubleSpinBox(self.group_transition_guard)
        self.spin_transition_min_dwell.setObjectName(u"spin_transition_min_dwell")
        self.spin_transition_min_dwell.setRange(0.0, 10.0)
        self.spin_transition_min_dwell.setSingleStep(0.1)
        self.spin_transition_min_dwell.setDecimals(1)
        self.spin_transition_min_dwell.setValue(0.5)
        transition_guard_layout.setWidget(2, QFormLayout.FieldRole, self.spin_transition_min_dwell)

        self.config_layout.addWidget(self.group_transition_guard)

        # SOP配置组
        self.group_sop = QGroupBox(scroll_content)
        self.group_sop.setObjectName(u"group_sop")
        self.group_sop.setMinimumSize(QSize(0, 250))

        sop_layout = QVBoxLayout(self.group_sop)
        sop_layout.setObjectName(u"sop_layout_config")

        self.label_sop_info = QLabel(self.group_sop)
        self.label_sop_info.setObjectName(u"label_sop_info")
        self.label_sop_info.setWordWrap(True)
        self.label_sop_info.setText("配置当前站点的作业规范(SOP)，每行一条规范")
        sop_layout.addWidget(self.label_sop_info)

        # SOP编辑区域
        self.text_sop_edit = QTextEdit(self.group_sop)
        self.text_sop_edit.setObjectName(u"text_sop_edit")
        self.text_sop_edit.setMinimumSize(QSize(0, 180))
        self.text_sop_edit.setPlaceholderText("请输入作业规范，每行一条...\n例如：\n1. 注意作业时请佩戴带指套的PVC手套\n2. 注意目检时双手捏住PCB板两端")
        self.text_sop_edit.setStyleSheet(u"""
            QTextEdit {
                border: 1px solid #cccccc;
                border-radius: 4px;
                padding: 8px;
                font-size: 13px;
                line-height: 1.6;
            }
        """)
        sop_layout.addWidget(self.text_sop_edit)

        self.config_layout.addWidget(self.group_sop)

        # 日志路径配置组
        self.group_log_paths = QGroupBox(scroll_content)
        self.group_log_paths.setObjectName(u"group_log_paths")

        log_paths_layout = QFormLayout(self.group_log_paths)
        log_paths_layout.setObjectName(u"log_paths_layout")
        log_paths_layout.setLabelAlignment(Qt.AlignRight)
        log_paths_layout.setHorizontalSpacing(20)
        log_paths_layout.setVerticalSpacing(15)

        # 文字日志路径
        self.label_text_log_path = QLabel(self.group_log_paths)
        self.label_text_log_path.setObjectName(u"label_text_log_path")
        log_paths_layout.setWidget(0, QFormLayout.LabelRole, self.label_text_log_path)

        self.line_text_log_path = QLineEdit(self.group_log_paths)
        self.line_text_log_path.setObjectName(u"line_text_log_path")
        self.line_text_log_path.setMinimumSize(QSize(400, 30))
        log_paths_layout.setWidget(0, QFormLayout.FieldRole, self.line_text_log_path)

        # 图片日志路径
        self.label_image_log_path = QLabel(self.group_log_paths)
        self.label_image_log_path.setObjectName(u"label_image_log_path")
        log_paths_layout.setWidget(1, QFormLayout.LabelRole, self.label_image_log_path)

        self.horizontalLayout_image_log = QHBoxLayout()
        self.horizontalLayout_image_log.setObjectName(u"horizontalLayout_image_log")

        self.line_image_log_path = QLineEdit(self.group_log_paths)
        self.line_image_log_path.setObjectName(u"line_image_log_path")
        self.line_image_log_path.setMinimumSize(QSize(300, 30))
        self.horizontalLayout_image_log.addWidget(self.line_image_log_path)

        self.btn_browse_image_log = QPushButton(self.group_log_paths)
        self.btn_browse_image_log.setObjectName(u"btn_browse_image_log")
        self.btn_browse_image_log.setMinimumSize(QSize(80, 30))
        self.horizontalLayout_image_log.addWidget(self.btn_browse_image_log)

        log_paths_layout.setLayout(1, QFormLayout.FieldRole, self.horizontalLayout_image_log)

        # 视频日志记录模式
        self.label_image_log_mode = QLabel(self.group_log_paths)
        self.label_image_log_mode.setObjectName(u"label_image_log_mode")
        log_paths_layout.setWidget(2, QFormLayout.LabelRole, self.label_image_log_mode)

        self.combo_image_log_mode = QComboBox(self.group_log_paths)
        self.combo_image_log_mode.setObjectName(u"combo_image_log_mode")
        self.combo_image_log_mode.setMinimumSize(QSize(150, 30))
        self.combo_image_log_mode.addItem("全部作业")
        self.combo_image_log_mode.addItem("仅错误")
        log_paths_layout.setWidget(2, QFormLayout.FieldRole, self.combo_image_log_mode)

        # 文字日志保留天数
        self.label_text_log_retention = QLabel(self.group_log_paths)
        self.label_text_log_retention.setObjectName(u"label_text_log_retention")
        log_paths_layout.setWidget(3, QFormLayout.LabelRole, self.label_text_log_retention)

        self.spin_text_log_retention = QSpinBox(self.group_log_paths)
        self.spin_text_log_retention.setObjectName(u"spin_text_log_retention")
        self.spin_text_log_retention.setRange(1, 365)
        self.spin_text_log_retention.setValue(30)
        self.spin_text_log_retention.setMinimumSize(QSize(80, 28))
        log_paths_layout.setWidget(3, QFormLayout.FieldRole, self.spin_text_log_retention)

        # 视频日志保留天数
        self.label_video_log_retention = QLabel(self.group_log_paths)
        self.label_video_log_retention.setObjectName(u"label_video_log_retention")
        log_paths_layout.setWidget(4, QFormLayout.LabelRole, self.label_video_log_retention)

        self.spin_video_log_retention = QSpinBox(self.group_log_paths)
        self.spin_video_log_retention.setObjectName(u"spin_video_log_retention")
        self.spin_video_log_retention.setRange(1, 365)
        self.spin_video_log_retention.setValue(30)
        self.spin_video_log_retention.setMinimumSize(QSize(80, 28))
        log_paths_layout.setWidget(4, QFormLayout.FieldRole, self.spin_video_log_retention)

        # 视频清理间隔（小时）
        self.label_video_cleanup_interval = QLabel(self.group_log_paths)
        self.label_video_cleanup_interval.setObjectName(u"label_video_cleanup_interval")
        log_paths_layout.setWidget(5, QFormLayout.LabelRole, self.label_video_cleanup_interval)

        self.spin_video_cleanup_interval = QSpinBox(self.group_log_paths)
        self.spin_video_cleanup_interval.setObjectName(u"spin_video_cleanup_interval")
        self.spin_video_cleanup_interval.setRange(1, 24)
        self.spin_video_cleanup_interval.setValue(6)
        self.spin_video_cleanup_interval.setMinimumSize(QSize(80, 28))
        self.spin_video_cleanup_interval.setSuffix(" 小时")
        log_paths_layout.setWidget(5, QFormLayout.FieldRole, self.spin_video_cleanup_interval)

        # 单站点最大容量（MB）
        self.label_per_site_max_mb = QLabel(self.group_log_paths)
        self.label_per_site_max_mb.setObjectName(u"label_per_site_max_mb")
        log_paths_layout.setWidget(6, QFormLayout.LabelRole, self.label_per_site_max_mb)

        self.spin_per_site_max_mb = QSpinBox(self.group_log_paths)
        self.spin_per_site_max_mb.setObjectName(u"spin_per_site_max_mb")
        self.spin_per_site_max_mb.setRange(100, 10240)
        self.spin_per_site_max_mb.setValue(2048)
        self.spin_per_site_max_mb.setMinimumSize(QSize(80, 28))
        self.spin_per_site_max_mb.setSuffix(" MB")
        log_paths_layout.setWidget(6, QFormLayout.FieldRole, self.spin_per_site_max_mb)

        # 手动清理按钮
        self.btn_cleanup_videos = QPushButton(self.group_log_paths)
        self.btn_cleanup_videos.setObjectName(u"btn_cleanup_videos")
        self.btn_cleanup_videos.setMinimumSize(QSize(120, 32))
        log_paths_layout.setWidget(7, QFormLayout.LabelRole, self.btn_cleanup_videos)

        self.label_cleanup_hint = QLabel(self.group_log_paths)
        self.label_cleanup_hint.setObjectName(u"label_cleanup_hint")
        self.label_cleanup_hint.setStyleSheet("color: #666; font-size: 11px;")
        log_paths_layout.setWidget(7, QFormLayout.FieldRole, self.label_cleanup_hint)

        # 置信度显示开关
        self.label_show_confidence = QLabel(self.group_log_paths)
        self.label_show_confidence.setObjectName(u"label_show_confidence")
        log_paths_layout.setWidget(8, QFormLayout.LabelRole, self.label_show_confidence)

        self.check_show_confidence = QCheckBox(self.group_log_paths)
        self.check_show_confidence.setObjectName(u"check_show_confidence")
        self.check_show_confidence.setChecked(True)
        log_paths_layout.setWidget(8, QFormLayout.FieldRole, self.check_show_confidence)

        self.config_layout.addWidget(self.group_log_paths)

        # ModBus设备配置组
        self.group_modbus = QGroupBox(scroll_content)
        self.group_modbus.setObjectName(u"group_modbus")

        modbus_layout = QFormLayout(self.group_modbus)
        modbus_layout.setObjectName(u"modbus_layout")
        modbus_layout.setLabelAlignment(Qt.AlignRight)
        modbus_layout.setHorizontalSpacing(20)
        modbus_layout.setVerticalSpacing(15)

        # 启用/禁用开关
        self.label_modbus_enable = QLabel(self.group_modbus)
        self.label_modbus_enable.setObjectName(u"label_modbus_enable")
        modbus_layout.setWidget(0, QFormLayout.LabelRole, self.label_modbus_enable)

        self.check_modbus_enable = QCheckBox(self.group_modbus)
        self.check_modbus_enable.setObjectName(u"check_modbus_enable")
        modbus_layout.setWidget(0, QFormLayout.FieldRole, self.check_modbus_enable)

        # IP地址
        self.label_modbus_ip = QLabel(self.group_modbus)
        self.label_modbus_ip.setObjectName(u"label_modbus_ip")
        modbus_layout.setWidget(1, QFormLayout.LabelRole, self.label_modbus_ip)

        self.line_modbus_ip = QLineEdit(self.group_modbus)
        self.line_modbus_ip.setObjectName(u"line_modbus_ip")
        self.line_modbus_ip.setMinimumSize(QSize(200, 30))
        modbus_layout.setWidget(1, QFormLayout.FieldRole, self.line_modbus_ip)

        # 端口
        self.label_modbus_port = QLabel(self.group_modbus)
        self.label_modbus_port.setObjectName(u"label_modbus_port")
        modbus_layout.setWidget(2, QFormLayout.LabelRole, self.label_modbus_port)

        self.line_modbus_port = QLineEdit(self.group_modbus)
        self.line_modbus_port.setObjectName(u"line_modbus_port")
        self.line_modbus_port.setMinimumSize(QSize(100, 30))
        modbus_layout.setWidget(2, QFormLayout.FieldRole, self.line_modbus_port)

        # 输入通道（当前站点）
        self.label_modbus_input_ch = QLabel(self.group_modbus)
        self.label_modbus_input_ch.setObjectName(u"label_modbus_input_ch")
        modbus_layout.setWidget(3, QFormLayout.LabelRole, self.label_modbus_input_ch)

        self.line_modbus_input_ch = QLineEdit(self.group_modbus)
        self.line_modbus_input_ch.setObjectName(u"line_modbus_input_ch")
        self.line_modbus_input_ch.setMinimumSize(QSize(120, 28))
        self.line_modbus_input_ch.setPlaceholderText(u"如: [0] 或 [0, 1]")
        modbus_layout.setWidget(3, QFormLayout.FieldRole, self.line_modbus_input_ch)

        self.label_modbus_output_ch = QLabel(self.group_modbus)
        self.label_modbus_output_ch.setObjectName(u"label_modbus_output_ch")
        modbus_layout.setWidget(4, QFormLayout.LabelRole, self.label_modbus_output_ch)

        self.line_modbus_output_ch = QLineEdit(self.group_modbus)
        self.line_modbus_output_ch.setObjectName(u"line_modbus_output_ch")
        self.line_modbus_output_ch.setMinimumSize(QSize(120, 28))
        self.line_modbus_output_ch.setPlaceholderText(u"如: [0, 1]")
        modbus_layout.setWidget(4, QFormLayout.FieldRole, self.line_modbus_output_ch)

        # 连接测试按钮行
        self.label_modbus_test = QLabel(self.group_modbus)
        self.label_modbus_test.setObjectName(u"label_modbus_test")
        modbus_layout.setWidget(5, QFormLayout.LabelRole, self.label_modbus_test)

        self.horizontalLayout_modbus_test = QHBoxLayout()
        self.horizontalLayout_modbus_test.setObjectName(u"horizontalLayout_modbus_test")

        self.btn_test_modbus = QPushButton(self.group_modbus)
        self.btn_test_modbus.setObjectName(u"btn_test_modbus")
        self.btn_test_modbus.setMinimumSize(QSize(100, 30))
        self.btn_test_modbus.setStyleSheet(u"""
            QPushButton {
                background-color: #2196F3;
                color: white;
                font-weight: bold;
                border-radius: 4px;
            }
            QPushButton:hover { background-color: #1976D2; }
        """)
        self.horizontalLayout_modbus_test.addWidget(self.btn_test_modbus)

        self.label_modbus_status = QLabel(self.group_modbus)
        self.label_modbus_status.setObjectName(u"label_modbus_status")
        self.label_modbus_status.setMinimumSize(QSize(150, 25))
        self.label_modbus_status.setAlignment(Qt.AlignCenter)
        self.label_modbus_status.setStyleSheet(u"""
            QLabel {
                color: #666666;
                font-size: 12px;
            }
        """)
        self.horizontalLayout_modbus_test.addWidget(self.label_modbus_status)

        self.horizontalLayout_modbus_test.addStretch(1)
        modbus_layout.setLayout(5, QFormLayout.FieldRole, self.horizontalLayout_modbus_test)

        self.config_layout.addWidget(self.group_modbus)

        # 配置按钮区域
        self.horizontalLayout_config_buttons = QHBoxLayout()
        self.horizontalLayout_config_buttons.setObjectName(u"horizontalLayout_config_buttons")

        self.horizontalLayout_config_buttons.addStretch(1)

        self.btn_save_config = QPushButton(scroll_content)
        self.btn_save_config.setObjectName(u"btn_save_config")
        self.btn_save_config.setMinimumSize(QSize(100, 40))
        self.btn_save_config.setStyleSheet(u"""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                font-weight: bold;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
        """)
        self.horizontalLayout_config_buttons.addWidget(self.btn_save_config)

        self.btn_cancel_config = QPushButton(scroll_content)
        self.btn_cancel_config.setObjectName(u"btn_cancel_config")
        self.btn_cancel_config.setMinimumSize(QSize(100, 40))
        self.btn_cancel_config.setStyleSheet(u"""
            QPushButton {
                background-color: #f44336;
                color: white;
                font-weight: bold;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #d32f2f;
            }
        """)
        self.horizontalLayout_config_buttons.addWidget(self.btn_cancel_config)

        self.config_layout.addLayout(self.horizontalLayout_config_buttons)

        # 将内容部件设置为滚动区域的部件
        scroll_area.setWidget(scroll_content)
        self.verticalLayout_config.addWidget(scroll_area)

    def setup_log_page(self):
        """设置日志页面"""
        self.verticalLayout_log = QVBoxLayout(self.page_log)
        self.verticalLayout_log.setSpacing(15)
        self.verticalLayout_log.setObjectName(u"verticalLayout_log")
        self.verticalLayout_log.setContentsMargins(20, 10, 20, 10)

        # 设置日志页面全局字体大小
        self.page_log.setStyleSheet(u"""
            QWidget {
                font-size: 14px;
            }
            QLabel {
                font-size: 14px;
            }
            QPushButton {
                font-size: 14px;
            }
            QComboBox {
                font-size: 14px;
            }
            QTextEdit {
                font-size: 13px;
            }
            QListWidget {
                font-size: 14px;
            }
        """)

        # 日志页面使用QTabWidget分开展示
        self.log_tab_widget = QTabWidget(self.page_log)
        self.log_tab_widget.setObjectName(u"log_tab_widget")
        self.log_tab_widget.setStyleSheet(u"""
            QTabWidget::pane {
                border: 1px solid #cccccc;
                background-color: white;
            }
            QTabBar::tab {
                background-color: #e0e0e0;
                border: 1px solid #cccccc;
                border-bottom: none;
                padding: 8px 20px;
                margin-right: 4px;
                font-weight: bold;
            }
            QTabBar::tab:selected {
                background-color: #ffffff;
                color: #2196F3;
            }
        """)

        # ===== 文本日志标签页 =====
        self.tab_text_log = QWidget()
        self.tab_text_log.setObjectName(u"tab_text_log")
        self.verticalLayout_text_tab = QVBoxLayout(self.tab_text_log)
        self.verticalLayout_text_tab.setContentsMargins(10, 10, 10, 10)
        self.verticalLayout_text_tab.setSpacing(10)

        # 文本日志控制栏
        self.text_log_controls = QWidget(self.tab_text_log)
        self.text_log_controls.setObjectName(u"text_log_controls")
        self.text_log_controls.setMinimumSize(QSize(0, 40))

        self.horizontalLayout_text_controls = QHBoxLayout(self.text_log_controls)
        self.horizontalLayout_text_controls.setSpacing(15)
        self.horizontalLayout_text_controls.setContentsMargins(0, 0, 0, 0)

        # 日期筛选
        self.label_text_log_date = QLabel(self.text_log_controls)
        self.label_text_log_date.setObjectName(u"label_text_log_date")
        self.horizontalLayout_text_controls.addWidget(self.label_text_log_date)

        self.combo_text_log_date = QComboBox(self.text_log_controls)
        self.combo_text_log_date.setObjectName(u"combo_text_log_date")
        self.combo_text_log_date.setMinimumSize(QSize(120, 30))
        self.combo_text_log_date.addItem("今天")
        self.combo_text_log_date.addItem("最近7天")
        self.combo_text_log_date.addItem("最近30天")
        self.combo_text_log_date.addItem("所有日期")
        self.horizontalLayout_text_controls.addWidget(self.combo_text_log_date)

        self.horizontalLayout_text_controls.addStretch(1)

        # 文本日志操作按钮
        self.btn_refresh_text_log = QPushButton(self.text_log_controls)
        self.btn_refresh_text_log.setObjectName(u"btn_refresh_text_log")
        self.btn_refresh_text_log.setMinimumSize(QSize(80, 30))
        self.horizontalLayout_text_controls.addWidget(self.btn_refresh_text_log)

        self.btn_clear_text_log = QPushButton(self.text_log_controls)
        self.btn_clear_text_log.setObjectName(u"btn_clear_text_log")
        self.btn_clear_text_log.setMinimumSize(QSize(80, 30))
        self.horizontalLayout_text_controls.addWidget(self.btn_clear_text_log)

        self.btn_export_text_log = QPushButton(self.text_log_controls)
        self.btn_export_text_log.setObjectName(u"btn_export_text_log")
        self.btn_export_text_log.setMinimumSize(QSize(80, 30))
        self.horizontalLayout_text_controls.addWidget(self.btn_export_text_log)

        self.verticalLayout_text_tab.addWidget(self.text_log_controls)

        # 文本日志显示区域
        self.text_log = QTextEdit(self.tab_text_log)
        self.text_log.setObjectName(u"text_log")
        self.text_log.setReadOnly(True)
        self.text_log.setStyleSheet(u"""
            QTextEdit {
                background-color: white;
                border: 1px solid #cccccc;
                border-radius: 4px;
                font-family: "Consolas", "Monaco", monospace;
                font-size: 11px;
                padding: 10px;
            }
        """)
        self.text_log.setPlainText("点击 [刷新] 按钮加载今天的日志\n可通过日期下拉框查看历史日志")
        self.verticalLayout_text_tab.addWidget(self.text_log)

        self.log_tab_widget.addTab(self.tab_text_log, "文本日志")

        # ===== 图片日志标签页 =====
        self.tab_image_log = QWidget()
        self.tab_image_log.setObjectName(u"tab_image_log")
        self.verticalLayout_image_tab = QVBoxLayout(self.tab_image_log)
        self.verticalLayout_image_tab.setContentsMargins(10, 10, 10, 10)
        self.verticalLayout_image_tab.setSpacing(10)

        # 图片日志控制栏
        self.image_log_controls = QWidget(self.tab_image_log)
        self.image_log_controls.setObjectName(u"image_log_controls")
        self.image_log_controls.setMinimumSize(QSize(0, 40))

        self.horizontalLayout_image_controls = QHBoxLayout(self.image_log_controls)
        self.horizontalLayout_image_controls.setSpacing(15)
        self.horizontalLayout_image_controls.setContentsMargins(0, 0, 0, 0)

        # 日期筛选
        self.label_image_log_date = QLabel(self.image_log_controls)
        self.label_image_log_date.setObjectName(u"label_image_log_date")
        self.horizontalLayout_image_controls.addWidget(self.label_image_log_date)

        self.combo_image_log_date = QComboBox(self.image_log_controls)
        self.combo_image_log_date.setObjectName(u"combo_image_log_date")
        self.combo_image_log_date.setMinimumSize(QSize(120, 30))
        self.combo_image_log_date.addItem("今天")
        self.combo_image_log_date.addItem("最近7天")
        self.combo_image_log_date.addItem("最近30天")
        self.combo_image_log_date.addItem("所有日期")
        self.horizontalLayout_image_controls.addWidget(self.combo_image_log_date)

        # 图片类型筛选
        self.label_image_type = QLabel(self.image_log_controls)
        self.label_image_type.setObjectName(u"label_image_type")
        self.horizontalLayout_image_controls.addWidget(self.label_image_type)

        self.combo_image_type = QComboBox(self.image_log_controls)
        self.combo_image_type.setObjectName(u"combo_image_type")
        self.combo_image_type.setMinimumSize(QSize(100, 30))
        self.combo_image_type.addItem("全部")
        self.combo_image_type.addItem("步骤")
        self.combo_image_type.addItem("错误")
        self.horizontalLayout_image_controls.addWidget(self.combo_image_type)

        self.horizontalLayout_image_controls.addStretch(1)

        # 图片日志操作按钮
        self.btn_refresh_image_log = QPushButton(self.image_log_controls)
        self.btn_refresh_image_log.setObjectName(u"btn_refresh_image_log")
        self.btn_refresh_image_log.setMinimumSize(QSize(80, 30))
        self.horizontalLayout_image_controls.addWidget(self.btn_refresh_image_log)

        self.btn_clear_image_log = QPushButton(self.image_log_controls)
        self.btn_clear_image_log.setObjectName(u"btn_clear_image_log")
        self.btn_clear_image_log.setMinimumSize(QSize(80, 30))
        self.horizontalLayout_image_controls.addWidget(self.btn_clear_image_log)

        self.verticalLayout_image_tab.addWidget(self.image_log_controls)

        # 图片日志主区域（左侧列表 + 右侧预览）
        self.image_log_splitter = QWidget(self.tab_image_log)
        self.image_log_splitter.setObjectName(u"image_log_splitter")

        self.horizontalLayout_image_splitter = QHBoxLayout(self.image_log_splitter)
        self.horizontalLayout_image_splitter.setSpacing(15)
        self.horizontalLayout_image_splitter.setContentsMargins(0, 0, 0, 0)

        # 左侧：图片列表
        self.list_image_log = QListWidget(self.image_log_splitter)
        self.list_image_log.setObjectName(u"list_image_log")
        self.list_image_log.setViewMode(QListWidget.IconMode)
        self.list_image_log.setIconSize(QSize(120, 90))
        self.list_image_log.setResizeMode(QListWidget.Adjust)
        self.list_image_log.setMovement(QListWidget.Static)
        # 设置默认字体避免警告
        list_font = QFont()
        list_font.setPointSize(10)
        self.list_image_log.setFont(list_font)
        self.list_image_log.setStyleSheet(u"""
            QListWidget {
                background-color: white;
                border: 1px solid #cccccc;
                border-radius: 4px;
            }
            QListWidget::item {
                border: 1px solid #eeeeee;
                border-radius: 4px;
                padding: 5px;
                margin: 5px;
            }
            QListWidget::item:hover {
                background-color: #f5f5f5;
            }
            QListWidget::item:selected {
                background-color: #e3f2fd;
                border: 1px solid #2196F3;
            }
        """)

        # 添加示例图片日志项
        for i in range(6):
            item = QListWidgetItem(self.list_image_log)
            item.setText(f"错误图片_{i + 1}.jpg\n2024-01-15 10:3{i}0")
            item.setTextAlignment(Qt.AlignCenter)

        self.horizontalLayout_image_splitter.addWidget(self.list_image_log, 1)

        # 右侧：视频预览区域
        self.image_preview_container = QWidget(self.image_log_splitter)
        self.image_preview_container.setObjectName(u"image_preview_container")
        self.image_preview_container.setMinimumSize(QSize(600, 0))

        self.verticalLayout_preview = QVBoxLayout(self.image_preview_container)
        self.verticalLayout_preview.setSpacing(10)
        self.verticalLayout_preview.setContentsMargins(0, 0, 0, 0)

        self.label_preview_title = QLabel(self.image_preview_container)
        self.label_preview_title.setObjectName(u"label_preview_title")
        font = QFont()
        font.setPointSize(12)
        font.setBold(True)
        self.label_preview_title.setFont(font)
        self.label_preview_title.setAlignment(Qt.AlignCenter)
        self.label_preview_title.setText("视频预览")
        self.verticalLayout_preview.addWidget(self.label_preview_title)

        # 视频播放区域 (QVideoWidget)
        from PySide6.QtMultimediaWidgets import QVideoWidget
        self.video_player = QVideoWidget(self.image_preview_container)
        self.video_player.setObjectName(u"video_player")
        self.video_player.setMinimumSize(QSize(0, 400))
        self.video_player.setStyleSheet(u"""
            QVideoWidget {
                background-color: #000000;
                border: 1px solid #cccccc;
                border-radius: 4px;
            }
        """)
        self.verticalLayout_preview.addWidget(self.video_player)

        # 视频播放控制栏
        self.video_controls = QWidget(self.image_preview_container)
        self.video_controls.setObjectName(u"video_controls")
        self.video_controls.setMaximumSize(QSize(16777215, 45))
        self.horizontalLayout_video_controls = QHBoxLayout(self.video_controls)
        self.horizontalLayout_video_controls.setContentsMargins(5, 5, 5, 5)

        self.btn_video_play = QPushButton(self.video_controls)
        self.btn_video_play.setObjectName(u"btn_video_play")
        self.btn_video_play.setMinimumSize(QSize(36, 36))
        self.btn_video_play.setMaximumSize(QSize(36, 36))
        self.btn_video_play.setText("▶")
        self.btn_video_play.setStyleSheet(u"""
            QPushButton {
                border-radius: 18px;
                background-color: #2196F3;
                color: white;
                border: none;
                font-size: 14px;
            }
            QPushButton:hover { background-color: #1976D2; }
        """)
        self.horizontalLayout_video_controls.addWidget(self.btn_video_play)

        self.slider_video_position = QSlider(self.video_controls)
        self.slider_video_position.setObjectName(u"slider_video_position")
        self.slider_video_position.setOrientation(Qt.Horizontal)
        self.slider_video_position.setMinimumSize(QSize(100, 20))
        self.horizontalLayout_video_controls.addWidget(self.slider_video_position)

        self.label_video_time = QLabel(self.video_controls)
        self.label_video_time.setObjectName(u"label_video_time")
        self.label_video_time.setMinimumSize(QSize(60, 20))
        self.label_video_time.setAlignment(Qt.AlignCenter)
        self.label_video_time.setText("00:00 / 00:00")
        self.horizontalLayout_video_controls.addWidget(self.label_video_time)

        self.verticalLayout_preview.addWidget(self.video_controls)

        self.horizontalLayout_image_splitter.addWidget(self.image_preview_container, 1)

        self.verticalLayout_image_tab.addWidget(self.image_log_splitter, 1)

        self.log_tab_widget.addTab(self.tab_image_log, "视频日志")

        self.verticalLayout_log.addWidget(self.log_tab_widget, 1)

        # 日志统计信息
        self.log_stats = QLabel(self.page_log)
        self.log_stats.setObjectName(u"log_stats")
        self.log_stats.setMinimumSize(QSize(0, 30))
        self.log_stats.setAlignment(Qt.AlignCenter)
        self.log_stats.setStyleSheet(u"""
            QLabel {
                color: #666666;
                font-size: 12px;
                border-top: 1px solid #eeeeee;
                padding-top: 5px;
            }
        """)
        self.verticalLayout_log.addWidget(self.log_stats)

    def setup_menubar(self):
        """设置菜单栏"""
        # 文件菜单
        self.menu_file = QMenu(self.menubar)
        self.menu_file.setObjectName(u"menu_file")

        self.action_exit = QAction(self.menu_file)
        self.action_exit.setObjectName(u"action_exit")
        self.menu_file.addAction(self.action_exit)

        # 视图菜单（简化，移除页面切换选项）
        self.menu_view = QMenu(self.menubar)
        self.menu_view.setObjectName(u"menu_view")

        self.menu_view.addSeparator()

        self.action_fullscreen = QAction(self.menu_view)
        self.action_fullscreen.setObjectName(u"action_fullscreen")
        self.action_fullscreen.setCheckable(True)
        self.menu_view.addAction(self.action_fullscreen)

        # 工具菜单
        self.menu_tools = QMenu(self.menubar)
        self.menu_tools.setObjectName(u"menu_tools")

        self.action_camera_test = QAction(self.menu_tools)
        self.action_camera_test.setObjectName(u"action_camera_test")
        self.menu_tools.addAction(self.action_camera_test)

        self.action_model_test = QAction(self.menu_tools)
        self.action_model_test.setObjectName(u"action_model_test")
        self.menu_tools.addAction(self.action_model_test)

        # 帮助菜单
        self.menu_help = QMenu(self.menubar)
        self.menu_help.setObjectName(u"menu_help")

        self.action_about = QAction(self.menu_help)
        self.action_about.setObjectName(u"action_about")
        self.menu_help.addAction(self.action_about)

        # 将菜单添加到菜单栏（已移除，不再使用）
        # self.menubar.addAction(self.menu_file.menuAction())
        # self.menubar.addAction(self.menu_view.menuAction())
        # self.menubar.addAction(self.menu_tools.menuAction())
        # self.menubar.addAction(self.menu_help.menuAction())
        pass

    def update_step_status(self, step_index, status):
        """
        更新步骤状态显示
        :param step_index: 步骤索引（0-based）
        :param status: 状态（'normal', 'current', 'completed', 'error', 'next'）
        """
        if step_index < 0 or step_index >= len(self.step_labels):
            return

        label = self.step_labels[step_index]

        if status == 'normal':  # 正常状态（无边框，与背景融为一体）
            label.setStyleSheet(u"""
                QLabel {
                    background-color: transparent;
                    border: none;
                    border-radius: 0px;
                    font-size: 13px;
                    font-weight: bold;
                    padding: 8px;
                    color: #999999;
                }
            """)
        elif status == 'current':  # 当前步骤（绿色高亮）
            label.setStyleSheet(u"""
                QLabel {
                    background-color: #4CAF50;
                    border: none;
                    border-radius: 0px;
                    font-size: 13px;
                    font-weight: bold;
                    padding: 8px;
                    color: white;
                }
            """)
        elif status == 'completed':  # 已完成（浅绿色）
            label.setStyleSheet(u"""
                QLabel {
                    background-color: #C8E6C9;
                    border: none;
                    border-radius: 0px;
                    font-size: 13px;
                    font-weight: bold;
                    padding: 8px;
                    color: #1B5E20;
                }
            """)
        elif status == 'error':  # 错误/跳过（红色）
            label.setStyleSheet(u"""
                QLabel {
                    background-color: #FFCDD2;
                    border: none;
                    border-radius: 0px;
                    font-size: 13px;
                    font-weight: bold;
                    padding: 8px;
                    color: #B71C1C;
                }
            """)
        elif status == 'next':  # 下一步（浅蓝色）
            label.setStyleSheet(u"""
                QLabel {
                    background-color: #E3F2FD;
                    border: none;
                    border-radius: 0px;
                    font-size: 13px;
                    font-weight: bold;
                    padding: 8px;
                    color: #0D47A1;
                }
            """)

    def update_detection_stats(self, total, correct, error, ng_rate):
        """
        更新检测统计数据（左侧4个统计卡片）
        :param total: 总检测数量
        :param correct: 正确数量
        :param error: 错误数量
        :param ng_rate: NG率（0-100）
        """
        def _find_label(panel, keyword):
            if not panel:
                return None
            for i in range(panel.layout().count()):
                item = panel.layout().itemAt(i)
                widget = item.widget() if item else None
                if widget and hasattr(widget, 'layout'):
                    for j in range(widget.layout().count()):
                        child = widget.layout().itemAt(j).widget()
                        if child and child.objectName().startswith("label_value_v_") and keyword in child.objectName():
                            return child
            return None

        # 所有统计卡片都在左侧
        lbl = _find_label(self.stats_left, "检测数量")
        if lbl:
            lbl.setText(str(total))
        lbl = _find_label(self.stats_left, "正确作业")
        if lbl:
            lbl.setText(str(correct))
        lbl = _find_label(self.stats_left, "错误作业")
        if lbl:
            lbl.setText(str(error))
        lbl = _find_label(self.stats_left, "NG比例") or _find_label(self.stats_left, "NG 比例")
        if lbl:
            lbl.setText(f"{ng_rate:.2f}%")

    def load_sop_content(self, sop_list):
        """
        加载SOP内容到右侧面板
        :param sop_list: SOP字符串列表
        """
        if hasattr(self, 'sop_content') and sop_list:
            content = "\n\n".join([f"{i+1}. {item}" for i, item in enumerate(sop_list)])
            self.sop_content.setText(content)
        elif hasattr(self, 'sop_content'):
            self.sop_content.setText("暂无作业规范")

    def update_video_frame(self, qimage):
        """
        更新视频显示
        :param qimage: QImage 对象
        """
        if qimage:
            pixmap = QPixmap.fromImage(qimage)
            # 按比例缩放以适应标签
            scaled_pixmap = pixmap.scaled(
                self.label_video.size(),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation
            )
            self.label_video.setPixmap(scaled_pixmap)
        else:
            self.label_video.setText("等待视频流...")
        
    def on_page_tab_changed(self, index):
        """
        页面标签切换事件
        :param index: 当前选中的标签索引
        """
        # QTabWidget 会自动处理页面切换，这里可以添加额外的逻辑
        pass

    def retranslateUi(self, MainWindow):
        MainWindow.setWindowTitle(QCoreApplication.translate("MainWindow", u"宁波表面贴装厂行为AI检测系统", None))
    
        # 帮助页面
        self.label_contact.setText(QCoreApplication.translate("MainWindow",
                                                              u"如有问题，请联系技术支持 | 版本：v2.0.5",
                                                              None))
    
        # 主页面
        self.label_video.setText(QCoreApplication.translate("MainWindow", u"等待视频流连接...", None))

        # 设置步骤标签文本（实际应从配置读取）
        # 步骤条只有3个步骤：取PCB板、PCB目检、放置PCB板
        steps = [
            "取PCB板",
            "PCB目检",
            "放置PCB板"
        ]

        for i, label in enumerate(self.step_labels):
            if i < len(steps):
                label.setText(QCoreApplication.translate("MainWindow", steps[i], None))
                label.setVisible(True)
            else:
                label.setVisible(False)  # 隐藏多余的步骤标签

        self.btn_start_pause.setToolTip(QCoreApplication.translate("MainWindow", u"启动/暂停检测", None))
        self.btn_reset.setToolTip(QCoreApplication.translate("MainWindow", u"重置检测", None))
        self.bottom_status.setText(QCoreApplication.translate("MainWindow",
                                                              u"✓ 系统就绪 | 等待启动检测",
                                                              None))

        # 配置页面
        self.group_site.setTitle(QCoreApplication.translate("MainWindow", u"站点配置", None))
        self.label_site_type.setText(QCoreApplication.translate("MainWindow", u"站点类型:", None))
        # 站点选项在 MainWindow.setup_site_combobox() 中动态填充，无需在此设置

        self.label_model_path.setText(QCoreApplication.translate("MainWindow", u"模型路径:", None))
        self.line_model_path.setPlaceholderText(
            QCoreApplication.translate("MainWindow", u"./model/site1_model4.pt", None))
        self.btn_browse_model.setText(QCoreApplication.translate("MainWindow", u"浏览...", None))
        self.label_conf.setText(QCoreApplication.translate("MainWindow", u"置信度阈值:", None))
        self.spin_conf.setToolTip(QCoreApplication.translate("MainWindow", u"YOLO检测的置信度阈值，值越高检测越严格", None))

        self.group_video.setTitle(QCoreApplication.translate("MainWindow", u"视频流配置", None))
        self.label_video_url.setText(QCoreApplication.translate("MainWindow", u"视频流地址:", None))
        self.line_video_url.setPlaceholderText(
            QCoreApplication.translate("MainWindow", u"rtsp://username:password@ip:port/stream", None))
        self.label_test.setText(QCoreApplication.translate("MainWindow", u"连接测试:", None))
        self.btn_test_rtsp.setText(QCoreApplication.translate("MainWindow", u"测试连接", None))

        self.group_steps.setTitle(QCoreApplication.translate("MainWindow", u"作业步骤配置", None))
        self.label_steps_info.setText(
            QCoreApplication.translate("MainWindow", u"当前站点作业步骤列表（按顺序执行）:", None))
        self.btn_add_step.setText(QCoreApplication.translate("MainWindow", u"添加步骤", None))
        self.btn_edit_step.setText(QCoreApplication.translate("MainWindow", u"编辑步骤", None))
        self.btn_delete_step.setText(QCoreApplication.translate("MainWindow", u"删除步骤", None))

        self.group_glove.setTitle(QCoreApplication.translate("MainWindow", u"手套类型配置", None))
        self.label_glove_check.setText(QCoreApplication.translate("MainWindow", u"启用手套检查:", None))
        self.check_glove_enabled.setText(QCoreApplication.translate("MainWindow", u"关闭后手套错误不计为违规", None))
        self.label_glove_type.setText(QCoreApplication.translate("MainWindow", u"合规手套类型:", None))

        self.group_stable_filter.setTitle(QCoreApplication.translate("MainWindow", u"稳定观察层配置", None))
        self.label_stable_filter_enabled.setText(QCoreApplication.translate("MainWindow", u"启用稳定滤波:", None))
        self.check_stable_filter_enabled.setText(QCoreApplication.translate("MainWindow", u"关闭后回退原单帧判定逻辑", None))
        self.label_filter_enter_frames.setText(QCoreApplication.translate("MainWindow", u"出现确认帧数:", None))
        self.spin_filter_enter_frames.setToolTip(QCoreApplication.translate("MainWindow", u"类别需连续检出的帧数才确认出现，值越大抗误检越强但响应越慢", None))
        self.label_filter_exit_frames.setText(QCoreApplication.translate("MainWindow", u"消失确认帧数:", None))
        self.spin_filter_exit_frames.setToolTip(QCoreApplication.translate("MainWindow", u"类别需连续缺席的帧数才确认消失，值越大抗漏检越强但响应越慢", None))
        self.label_filter_count_window.setText(QCoreApplication.translate("MainWindow", u"计数滤波窗口:", None))
        self.spin_filter_count_window.setToolTip(QCoreApplication.translate("MainWindow", u"数量众数滤波的滑动窗口帧数，值越大越平滑但滞后越大", None))

        self.group_transition_guard.setTitle(QCoreApplication.translate("MainWindow", u"状态机加固配置", None))
        self.label_transition_confirm_frames.setText(QCoreApplication.translate("MainWindow", u"迁移确认帧数:", None))
        self.spin_transition_confirm_frames.setToolTip(QCoreApplication.translate("MainWindow", u"迁移条件需连续成立的帧数才切换状态，1=不确认，值越大抗抖动越强但响应越慢", None))
        self.label_transition_min_dwell.setText(QCoreApplication.translate("MainWindow", u"最短驻留时间(秒):", None))
        self.spin_transition_min_dwell.setToolTip(QCoreApplication.translate("MainWindow", u"进入新状态后禁止再次迁移的最短秒数，0=不驻留，可防止状态来回横跳", None))

        self.group_log_paths.setTitle(QCoreApplication.translate("MainWindow", u"日志路径配置", None))
        self.label_text_log_path.setText(QCoreApplication.translate("MainWindow", u"文字日志路径:", None))
        self.label_image_log_path.setText(QCoreApplication.translate("MainWindow", u"视频日志路径:", None))
        self.label_image_log_mode.setText(QCoreApplication.translate("MainWindow", u"视频记录模式:", None))
        self.btn_browse_image_log.setText(QCoreApplication.translate("MainWindow", u"浏览...", None))
        self.label_text_log_retention.setText(QCoreApplication.translate("MainWindow", u"文字日志保留天数:", None))
        self.label_video_log_retention.setText(QCoreApplication.translate("MainWindow", u"视频日志保留天数:", None))
        self.label_video_cleanup_interval.setText(QCoreApplication.translate("MainWindow", u"定时清理间隔:", None))
        self.spin_video_cleanup_interval.setToolTip(QCoreApplication.translate("MainWindow", u"后台自动检查并清理过期视频的间隔时间", None))
        self.label_per_site_max_mb.setText(QCoreApplication.translate("MainWindow", u"单站点最大容量:", None))
        self.spin_per_site_max_mb.setToolTip(QCoreApplication.translate("MainWindow", u"单个站点视频文件夹的最大容量，超过后自动清理最旧视频", None))
        self.btn_cleanup_videos.setText(QCoreApplication.translate("MainWindow", u"🗑 立即清理", None))
        self.label_cleanup_hint.setText(QCoreApplication.translate("MainWindow", u"按配置规则清理过期或超限视频", None))
        self.label_show_confidence.setText(QCoreApplication.translate("MainWindow", u"显示置信度:", None))
        self.check_show_confidence.setText(QCoreApplication.translate("MainWindow", u"在检测框旁显示置信度数值", None))

        self.group_modbus.setTitle(QCoreApplication.translate("MainWindow", u"ModBus设备管理", None))
        self.label_modbus_enable.setText(QCoreApplication.translate("MainWindow", u"启用设备控制:", None))
        self.check_modbus_enable.setText(QCoreApplication.translate("MainWindow", u"启用后可与硬件设备进行通信", None))
        self.label_modbus_ip.setText(QCoreApplication.translate("MainWindow", u"设备IP地址:", None))
        self.line_modbus_ip.setPlaceholderText(
            QCoreApplication.translate("MainWindow", u"192.168.1.7", None))
        self.label_modbus_port.setText(QCoreApplication.translate("MainWindow", u"端口号:", None))
        self.line_modbus_port.setPlaceholderText(
            QCoreApplication.translate("MainWindow", u"8234", None))
        self.label_modbus_input_ch.setText(QCoreApplication.translate("MainWindow", u"当前站点输入通道:", None))
        self.line_modbus_input_ch.setToolTip(
            QCoreApplication.translate("MainWindow", u"当前站点使用的ModBus输入通道，数组格式如 [0] 或 [0, 1]", None))
        self.label_modbus_output_ch.setText(QCoreApplication.translate("MainWindow", u"当前站点输出通道:", None))
        self.line_modbus_output_ch.setToolTip(
            QCoreApplication.translate("MainWindow", u"当前站点使用的ModBus输出通道，数组格式如 [0, 1]，报警时所有通道同时输出", None))
        self.label_modbus_test.setText(QCoreApplication.translate("MainWindow", u"连接测试:", None))
        self.btn_test_modbus.setText(QCoreApplication.translate("MainWindow", u"测试连接", None))
        self.label_modbus_status.setText("")

        self.btn_save_config.setText(QCoreApplication.translate("MainWindow", u"保存配置", None))
        self.btn_cancel_config.setText(QCoreApplication.translate("MainWindow", u"取消", None))

        # 日志页面
        self.label_text_log_date.setText(QCoreApplication.translate("MainWindow", u"日期:", None))
        self.btn_refresh_text_log.setText(QCoreApplication.translate("MainWindow", u"刷新", None))
        self.btn_clear_text_log.setText(QCoreApplication.translate("MainWindow", u"清空", None))
        self.btn_export_text_log.setText(QCoreApplication.translate("MainWindow", u"导出", None))

        self.label_image_log_date.setText(QCoreApplication.translate("MainWindow", u"日期:", None))
        self.label_image_type.setText(QCoreApplication.translate("MainWindow", u"类型:", None))
        self.btn_refresh_image_log.setText(QCoreApplication.translate("MainWindow", u"刷新", None))
        self.btn_clear_image_log.setText(QCoreApplication.translate("MainWindow", u"清空", None))
        self.label_preview_title.setText(QCoreApplication.translate("MainWindow", u"视频日志预览", None))

        # ModBus调试页面
        self.group_modbus_conn.setTitle(QCoreApplication.translate("MainWindow", u"设备连接配置", None))
        self.btn_mb_connect.setText(QCoreApplication.translate("MainWindow", u"🔗 连接设备", None))
        self.label_mb_status.setText(QCoreApplication.translate("MainWindow", u"未连接", None))
        
        self.group_output.setTitle(QCoreApplication.translate("MainWindow", u"线圈输出控制 (Output Coils)", None))
        self.group_input.setTitle(QCoreApplication.translate("MainWindow", u"离散输入状态 (Discrete Inputs)", None))
        self.btn_read_input.setText(QCoreApplication.translate("MainWindow", u"🔄 刷新读取", None))
        
        self.group_register.setTitle(QCoreApplication.translate("MainWindow", u"保持寄存器操作 (Holding Registers)", None))
        self.btn_reg_write.setText(QCoreApplication.translate("MainWindow", u"✏ 写入寄存器", None))
        self.btn_reg_read.setText(QCoreApplication.translate("MainWindow", u"📖 读取寄存器", None))
        
        self.group_modbus_log.setTitle(QCoreApplication.translate("MainWindow", u"调试日志", None))
        self.btn_clear_modbus_log.setText(QCoreApplication.translate("MainWindow", u"清空日志", None))

        # 数据分析页面
        self.btn_refresh_data.setText(QCoreApplication.translate("MainWindow", u"🔄 刷新数据", None))
        self.btn_settle_now.setText(QCoreApplication.translate("MainWindow", u"📝 立即结算", None))

        self.log_stats.setText(QCoreApplication.translate("MainWindow",
                                                          u"点击刷新按钮加载日志统计",
                                                          None))