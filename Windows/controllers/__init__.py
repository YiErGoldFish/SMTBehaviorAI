"""
Windows控制器模块
将MainWindow中的功能拆分为独立的单例控制器

模块说明：
- ConfigPageManager: 配置页面管理（站点配置、日志路径、ModBus设置）
- ModBusDebugController: ModBus设备调试页面
- DataAnalysisController: 数据分析页面（图表+表格）
- LogManager: 系统日志管理（文字日志、视频日志、图片预览）
"""

from .ConfigPageManager import ConfigPageManager
from .ModBusDebugController import ModBusDebugController
from .DataAnalysisController import DataAnalysisController
from .LogManager import LogManager

__all__ = [
    'ConfigPageManager',
    'ModBusDebugController', 
    'DataAnalysisController',
    'LogManager'
]
