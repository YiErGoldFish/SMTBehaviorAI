import sys
import os
from PySide6.QtWidgets import QApplication, QMainWindow
from PySide6.QtCore import Slot, QSize, QTimer
from PySide6.QtGui import QImage, QPixmap, QColor,QIcon

# 添加项目根目录到路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from ui.ui_Form_20260323 import Ui_MainWindow


class MainWindow(QMainWindow, Ui_MainWindow):
    """
    主窗口 - 行为检测 AI 系统
    """
    def __init__(self):
        super().__init__()
        # 设置 UI
        self.setupUi(self)
        
        # 连接自定义信号和槽
        self.connect_signals()
        
        # 初始化状态
        self.current_step_index = 0
        self.is_running = False
        self.update_all_step_statuses()
        self.update_start_button_style()
        
        # 启动模拟数据更新
        self.start_simulation()
    
    def connect_signals(self):
        """
        连接信号与槽
        """
        # 连接按钮点击事件
        self.btn_start_pause.clicked.connect(self.on_start_pause_clicked)
        self.btn_reset.clicked.connect(self.on_reset_clicked)
        
        # 标签页切换事件
        self.tab_bar.currentChanged.connect(self.on_page_tab_changed)
    
    def start_simulation(self):
        """
        启动模拟数据更新
        """
        # 模拟视频帧更新
        self.video_timer = QTimer(self)
        self.video_timer.timeout.connect(self.update_video_placeholder)
        self.video_timer.start(100)  # 每100ms更新一次
        
        # 模拟统计数据更新
        self.stats_timer = QTimer(self)
        self.stats_timer.timeout.connect(self.update_simulated_stats)
        self.stats_timer.start(2000)  # 每2秒更新一次
    
    def update_video_placeholder(self):
        """
        更新视频区域占位符（模拟视频流）
        """
        if not self.is_running:
            self.label_video.setText("等待视频流连接...\n\n点击 ▶ 按钮开始检测")
            return
        
        # 创建一个简单的彩色帧来模拟视频
        import random
        color = QColor(
            random.randint(50, 100),
            random.randint(50, 100),
            random.randint(50, 100)
        )
        
        # 创建图像
        width = self.label_video.width()
        height = self.label_video.height()
        if width > 0 and height > 0:
            image = QImage(width, height, QImage.Format_RGB32)
            image.fill(color)
            
            # 添加一些文字
            pixmap = QPixmap.fromImage(image)
            self.label_video.setPixmap(pixmap)
    
    def update_simulated_stats(self):
        """
        更新模拟统计数据
        """
        if not self.is_running:
            return
        
        import random
        total = random.randint(100, 500)
        correct = int(total * random.uniform(0.8, 0.95))
        error = total - correct
        ng_rate = (error / total) * 100
        
        self.update_detection_stats(total, correct, error, ng_rate)
    
    def on_start_pause_clicked(self):
        """
        启动/暂停按钮点击事件
        """
        self.is_running = not self.is_running
        
        if self.is_running:
            print("启动检测")
            # 模拟步骤切换
            self.current_step_index = (self.current_step_index + 1) % 8
            self.update_all_step_statuses()
        else:
            print("暂停检测")
        
        # 更新按钮样式
        self.update_start_button_style()
    
    def update_start_button_style(self):
        """
        更新启动按钮样式（运行中显示红色暂停图标，停止显示绿色播放图标）
        """
        if self.is_running:
            # 运行中：红色背景，暂停图标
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
            # 停止：绿色背景，播放图标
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
    
    def update_all_step_statuses(self):
        """
        更新所有步骤的状态显示
        """
        for i in range(8):
            if i < self.current_step_index:
                self.update_step_status(i, 'completed')
            elif i == self.current_step_index:
                self.update_step_status(i, 'current')
            elif i == self.current_step_index + 1:
                self.update_step_status(i, 'next')
            else:
                self.update_step_status(i, 'normal')
    
    def on_reset_clicked(self):
        """
        重置按钮点击事件
        """
        print("重置检测")
        self.is_running = False
        self.current_step_index = 0
        self.update_all_step_statuses()
        self.update_start_button_style()
    
    def on_page_tab_changed(self, index):
        """
        页面标签切换事件
        """
        tab_names = ["实时检测", "系统配置", "系统日志", "使用说明"]
        print(f"切换到页面: {tab_names[index] if index < len(tab_names) else index}")
    
    def resizeEvent(self, event):
        """
        窗口大小变化事件，保持视频区域 4:3 比例
        """
        super().resizeEvent(event)
        # 获取窗口当前宽度
        window_width = self.width()
        # 计算 4:3 比例的高度 (高度 = 宽度 * 3/4)
        video_height = int(window_width * 3 / 4)
        
        # 设置视频容器的最小高度
        min_height = min(video_height, 450)  # 不低于初始高度
        self.video_container.setMinimumSize(QSize(0, min_height))


def run_example():
    """
    启动 UI 预览
    """
    app = QApplication(sys.argv)
    
    # 设置应用程序样式
    app.setStyle('Fusion')
    
    window = MainWindow()
    window.show()
    
    print("=" * 50)
    print("行为检测 AI 系统 - UI 预览")
    print("=" * 50)
    print("功能说明：")
    print("  • 点击 ▶ 按钮启动/暂停检测")
    print("  • 点击 ↺ 按钮重置检测")
    print("  • 使用标签页切换不同功能页面")
    print("  • 实时检测页面显示视频流和步骤状态")
    print("  • 系统配置页面可配置站点和模型")
    print("  • 系统日志页面查看运行日志")
    print("  • 使用说明页面查看帮助文档")
    print("=" * 50)
    
    sys.exit(app.exec())


if __name__ == "__main__":
    run_example()
