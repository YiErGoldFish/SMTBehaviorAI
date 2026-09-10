"""
日志设置模块
负责：统一日志体系（控制台/文件/错误双通道）、限流日志器、图片与视频日志目录管理
"""

import configparser
import logging
import logging.handlers
import logging.config
import os
import sys
import time
import cv2
import numpy as np
from datetime import datetime
from config.ConfigManager import ConfigManager

def get_base_dir():
    """
    获取应用程序基础目录
    支持开发环境和打包环境
    """
    if getattr(sys, 'frozen', False):
        # 打包环境：使用可执行文件所在目录
        return os.path.dirname(sys.executable)
    else:
        # 开发环境：使用当前文件所在目录的上级目录
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 路径配置
BASE_DIR = get_base_dir()
USER_DIR = os.path.join(BASE_DIR, 'db', 'users')
LOG_DIR = os.path.join(BASE_DIR, 'log')
ERROR_PICTURE_DIR = os.path.join(BASE_DIR, 'log', 'error_picture')
PROCESS_PICTURE_DIR = os.path.join(BASE_DIR, 'log', 'process_picture')

_log_date = datetime.now().strftime('%Y-%m-%d')
INFO_LOG_FILE = os.path.join(LOG_DIR, f'info_{_log_date}.log')
ERROR_LOG_FILE = os.path.join(LOG_DIR, f'error_{_log_date}.log')
MODBUS_LOG_FILE = os.path.join(LOG_DIR, 'modbus.log')

# 确保所有必要目录存在
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(ERROR_PICTURE_DIR, exist_ok=True)
os.makedirs(PROCESS_PICTURE_DIR, exist_ok=True)

DB_DIR = os.path.join(BASE_DIR, 'db')

# 从配置文件读取日志级别
config_manager = ConfigManager()
logging_config = config_manager.get_logging_config()
log_paths_config = config_manager.get_log_paths()
CONSOLE_LEVEL = logging_config['console_level']
FILE_LEVEL = logging_config['file_level']
LOG_RETENTION_DAYS = logging_config['log_retention_days']
TEXT_LOG_RETENTION_DAYS = log_paths_config.get('text_log_retention_days', LOG_RETENTION_DAYS)
VIDEO_LOG_RETENTION_DAYS = log_paths_config.get('video_log_retention_days', 30)

LOGGING_DIC = {
    'version': 1.0,
    'disable_existing_loggers': False,
    # 日志格式
    'formatters': {
        'standard': {
            'format': '%(asctime)s %(threadName)s:%(thread)d [%(name)s] %(levelname)s [%(pathname)s:%(lineno)d] %(message)s',
            'datefmt': '%Y-%m-%d %H:%M:%S',
        },
        'simple': {
            'format': '%(asctime)s [%(name)s] %(levelname)s  %(message)s',
            'datefmt': '%Y-%m-%d %H:%M:%S',
        },
        'modbus': {
            'format': '%(asctime)s | %(levelname)-7s | %(message)s',
            'datefmt': '%Y-%m-%d %H:%M:%S',
        },
        'test': {
            'format': '%(asctime)s %(message)s',
        },
        'test1': {
            'format': '%(asctime)s %(message)s',
        },
    },
    'filters': {},
    # 日志处理器
    'handlers': {
        'console_debug_handler': {
            'level': CONSOLE_LEVEL,
            'class': 'logging.StreamHandler',
            'formatter': 'simple'
        },
        'file_info_handler': {
            'level': 'INFO',
            'class': 'logging.FileHandler',
            'filename': INFO_LOG_FILE,
            'encoding': 'utf-8',
            'formatter': 'standard',
        },
        'file_error_handler': {
            'level': 'ERROR',
            'class': 'logging.FileHandler',
            'filename': ERROR_LOG_FILE,
            'encoding': 'utf-8',
            'formatter': 'standard',
        },
        'file_modbus_handler': {
            'level': 'DEBUG',
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': MODBUS_LOG_FILE,
            'maxBytes': 10485760,
            'backupCount': 5,
            'encoding': 'utf-8',
            'formatter': 'modbus',
        },

    },
    # 日志记录器
    'loggers': {
        '': {
            'handlers': ['console_debug_handler'],
            'level': 'DEBUG',
            'propagate': False,
        },
        'info_logger': {
            'handlers': ['file_info_handler', 'file_error_handler', 'console_debug_handler'],
            'level': 'DEBUG',
            'propagate': False,
        },
        'error_logger': {
            'handlers': ['file_error_handler'],
            'level': 'ERROR',
            'propagate': False,
        },
        'modbus_logger': {
            'handlers': ['file_modbus_handler', 'console_debug_handler'],
            'level': 'DEBUG',
            'propagate': False,
        },

    }
}
logging.config.dictConfig(LOGGING_DIC)

# 获取自己创建的logger
LOGGER = logging.getLogger('info_logger')
ERROR_LOGGER = logging.getLogger('error_logger')
MODBUS_LOGGER = logging.getLogger('modbus_logger')

import threading
from datetime import timedelta

def _switch_log_file(handler, log_dir, prefix):
    today = datetime.now().strftime('%Y-%m-%d')
    new_file = os.path.join(log_dir, f'{prefix}_{today}.log')
    if os.path.abspath(handler.baseFilename) == os.path.abspath(new_file):
        return
    old_stream = handler.stream
    handler.close()
    handler.baseFilename = new_file
    handler.stream = handler._open()
    if old_stream:
        try:
            old_stream.close()
        except Exception:
            pass

def _cleanup_old_logs(log_dir, prefix, keep_days):
    if keep_days <= 0:
        return
    cutoff = datetime.now() - timedelta(days=keep_days)
    try:
        for fname in os.listdir(log_dir):
            if not fname.startswith(f'{prefix}_') or not fname.endswith('.log'):
                continue
            date_str = fname.replace(f'{prefix}_', '').replace('.log', '')
            try:
                file_date = datetime.strptime(date_str, '%Y-%m-%d')
                if file_date < cutoff:
                    os.remove(os.path.join(log_dir, fname))
            except ValueError:
                pass
    except Exception:
        pass

def _cleanup_old_videos(keep_days):
    if keep_days <= 0:
        return
    cutoff = datetime.now() - timedelta(days=keep_days)
    video_dir = log_paths_config.get('video_log', os.path.join(BASE_DIR, 'log', 'videos'))
    if not os.path.isdir(video_dir):
        return
    try:
        for root, dirs, files in os.walk(video_dir, topdown=False):
            for fname in files:
                if not fname.lower().endswith('.mp4'):
                    continue
                fpath = os.path.join(root, fname)
                try:
                    mtime = datetime.fromtimestamp(os.path.getmtime(fpath))
                    if mtime < cutoff:
                        os.remove(fpath)
                except Exception:
                    pass
            if root != video_dir and not os.listdir(root):
                os.rmdir(root)
    except Exception:
        pass

def _daily_log_rotate():
    if TEXT_LOG_RETENTION_DAYS > 0:
        _cleanup_old_logs(LOG_DIR, 'info', TEXT_LOG_RETENTION_DAYS)
        _cleanup_old_logs(LOG_DIR, 'error', TEXT_LOG_RETENTION_DAYS)

    if VIDEO_LOG_RETENTION_DAYS > 0:
        _cleanup_old_videos(VIDEO_LOG_RETENTION_DAYS)

    # 遍历所有相关 logger 的文件 handler，切换到新日期文件
    for logger_name in ['', 'info_logger', 'error_logger', 'modbus_logger']:
        logger = logging.getLogger(logger_name)
        for h in logger.handlers:
            if isinstance(h, logging.FileHandler) and not isinstance(h, logging.handlers.RotatingFileHandler):
                fn = os.path.basename(h.baseFilename)
                if fn.startswith('info_'):
                    _switch_log_file(h, LOG_DIR, 'info')
                elif fn.startswith('error_'):
                    _switch_log_file(h, LOG_DIR, 'error')

def _midnight_loop():
    while True:
        now = datetime.now()
        next_midnight = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        wait_seconds = (next_midnight - now).total_seconds() + 3
        time.sleep(wait_seconds)
        try:
            _daily_log_rotate()
        except Exception as e:
            print(f"[LOGGER] 日志文件切换失败: {e}")

_midnight_thread = threading.Thread(target=_midnight_loop, daemon=True)
_midnight_thread.start()

def save_error_frame(frame, error_message="", prefix="error"):
    """
    保存错误帧图片，添加时间水印
    
    :param frame: OpenCV格式的图像帧
    :param error_message: 错误信息（可选）
    :param prefix: 文件名前缀
    :return: 保存的文件路径
    """
    try:
        # 确保错误图片目录存在（双重保险）
        os.makedirs(ERROR_PICTURE_DIR, exist_ok=True)
        
        # 获取当前时间
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]  # 精确到毫秒
        
        # 生成文件名
        filename = f"{prefix}_{timestamp}.jpg"
        filepath = os.path.join(ERROR_PICTURE_DIR, filename)
        
        # 添加时间水印
        watermarked_frame = add_timestamp_watermark(frame.copy(), timestamp, error_message)
        
        # 保存图片
        success = cv2.imwrite(filepath, watermarked_frame)
        
        if success:
            LOGGER.debug(f"错误帧已保存: {filepath}")
            if error_message:
                ERROR_LOGGER.error(f"保存错误帧: {filepath} - 错误信息: {error_message}")
            return filepath
        else:
            ERROR_LOGGER.error(f"保存错误帧失败: {filepath}")
            return None
            
    except Exception as e:
        ERROR_LOGGER.error(f"保存错误帧时发生异常: {str(e)}")
        # 在异常情况下，尝试在当前目录保存
        try:
            backup_filename = f"{prefix}_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
            backup_filepath = os.path.join(os.getcwd(), backup_filename)
            cv2.imwrite(backup_filepath, frame)
            ERROR_LOGGER.error(f"备份保存到: {backup_filepath}")
            return backup_filepath
        except Exception as backup_e:
            ERROR_LOGGER.error(f"备份保存也失败: {str(backup_e)}")
            return None

def save_process_frame(frame, process_name="", prefix="process"):
    """
    保存过程帧图片，记录关键生产过程
    
    :param frame: OpenCV格式的图像帧
    :param process_name: 工序名称
    :param prefix: 文件名前缀
    :return: 保存的文件路径
    """
    try:
        # 确保过程图片目录存在
        os.makedirs(PROCESS_PICTURE_DIR, exist_ok=True)
        
        # 获取当前时间
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]  # 精确到毫秒
        
        # 工序名称映射（避免中文文件名编码问题）
        process_mapping = {
            "载具放置": "tray_placement",
            "空载具状态": "empty_tray",
            "取PCB板1": "pick_pcb1",
            "PCB板1目检": "pcb1_inspection",
            "取PCB板2": "pick_pcb2",
            "PCB板2目检": "pcb2_inspection",
            "取PCB板3": "pick_pcb3",
            "PCB板3目检": "pcb3_inspection",
            "空载具状态": "empty_tray_final"
        }
        
        # 生成文件名
        english_process = process_mapping.get(process_name, process_name.replace(' ', '_'))
        if english_process:
            filename = f"{prefix}_{english_process}_{timestamp}.jpg"
        else:
            filename = f"{prefix}_{timestamp}.jpg"
        filepath = os.path.join(PROCESS_PICTURE_DIR, filename)
        
        # 添加过程信息水印
        watermarked_frame = add_process_watermark(frame.copy(), timestamp, process_name)
        
        # 保存图片
        success = cv2.imwrite(filepath, watermarked_frame)
        
        if success:
            LOGGER.debug(f"过程帧已保存: {filepath}")
            if process_name:
                LOGGER.info(f"保存过程帧: {filepath} - 工序: {process_name}")
            return filepath
        else:
            ERROR_LOGGER.error(f"保存过程帧失败: {filepath}")
            return None
            
    except Exception as e:
        ERROR_LOGGER.error(f"保存过程帧时发生异常: {str(e)}")
        # 在异常情况下，尝试在当前目录保存
        try:
            backup_filename = f"{prefix}_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
            backup_filepath = os.path.join(os.getcwd(), backup_filename)
            cv2.imwrite(backup_filepath, frame)
            ERROR_LOGGER.error(f"过程帧备份保存到: {backup_filepath}")
            return backup_filepath
        except Exception as backup_e:
            ERROR_LOGGER.error(f"过程帧备份保存也失败: {str(backup_e)}")
            return None

def add_timestamp_watermark(frame, timestamp, error_message=""):
    """
    在图像上添加时间戳和错误信息水印
    
    :param frame: OpenCV格式的图像
    :param timestamp: 时间戳字符串
    :param error_message: 错误信息
    :return: 添加水印后的图像
    """
    try:
        # 确保图像是彩色的
        if len(frame.shape) == 2:
            frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        
        height, width = frame.shape[:2]
        
        # 设置字体和位置
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.8
        thickness = 2
        color = (0, 0, 255)  # 红色
        bg_color = (0, 0, 0)  # 黑色背景
        
        # 添加时间戳水印（左上角）
        timestamp_text = f"Time: {timestamp}"
        text_size = cv2.getTextSize(timestamp_text, font, font_scale, thickness)[0]
        text_x, text_y = 10, 30
        
        # 添加背景矩形
        cv2.rectangle(frame, 
                     (text_x - 5, text_y - text_size[1] - 5),
                     (text_x + text_size[0] + 5, text_y + 5),
                     bg_color, -1)
        
        # 添加时间文本
        cv2.putText(frame, timestamp_text, (text_x, text_y), 
                   font, font_scale, color, thickness)
        
        # 如果有错误信息，添加到图像底部
        if error_message:
            # 处理长文本换行
            max_width = width - 20
            wrapped_text = wrap_text(error_message, font, font_scale, thickness, max_width)
            
            y_offset = height - 20
            line_height = text_size[1] + 10
            
            for i, line in enumerate(wrapped_text):
                line_text_size = cv2.getTextSize(line, font, font_scale, thickness)[0]
                line_x = (width - line_text_size[0]) // 2  # 居中显示
                
                # 添加背景
                cv2.rectangle(frame,
                             (line_x - 5, y_offset - line_height + 5),
                             (line_x + line_text_size[0] + 5, y_offset + 5),
                             bg_color, -1)
                
                # 添加文本
                cv2.putText(frame, line, (line_x, y_offset), 
                           font, font_scale, color, thickness)
                y_offset -= line_height
                
                # 避免文本超出图像边界
                if y_offset < height // 2:
                    break
        
        return frame
        
    except Exception as e:
        ERROR_LOGGER.error(f"添加水印时发生异常: {str(e)}")
        return frame  # 返回原图，即使添加水印失败

def add_process_watermark(frame, timestamp, process_name=""):
    """
    在图像上添加过程信息水印
    
    :param frame: OpenCV格式的图像
    :param timestamp: 时间戳字符串
    :param process_name: 工序名称
    :return: 添加水印后的图像
    """
    try:
        # 确保图像是彩色的
        if len(frame.shape) == 2:
            frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        
        height, width = frame.shape[:2]
        
        # 设置字体和位置
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.7
        thickness = 2
        color = (255, 165, 0)  # 橙色
        bg_color = (0, 0, 0)  # 黑色背景
        
        # 添加时间戳水印（左上角）
        timestamp_text = f"Time: {timestamp}"
        text_size = cv2.getTextSize(timestamp_text, font, font_scale, thickness)[0]
        text_x, text_y = 10, 30
        
        # 添加背景矩形
        cv2.rectangle(frame, 
                     (text_x - 5, text_y - text_size[1] - 5),
                     (text_x + text_size[0] + 5, text_y + 5),
                     bg_color, -1)
        
        # 添加时间文本
        cv2.putText(frame, timestamp_text, (text_x, text_y), 
                   font, font_scale, color, thickness)
        
        # 如果有工序名称，添加到图像顶部中央
        if process_name:
            process_text = f"Process: {process_name}"
            process_text_size = cv2.getTextSize(process_text, font, font_scale, thickness)[0]
            process_x = (width - process_text_size[0]) // 2
            process_y = 30
            
            # 添加背景
            cv2.rectangle(frame,
                         (process_x - 5, process_y - process_text_size[1] - 5),
                         (process_x + process_text_size[0] + 5, process_y + 5),
                         bg_color, -1)
            
            # 添加工序文本
            cv2.putText(frame, process_text, (process_x, process_y),
                       font, font_scale, (0, 255, 255), thickness)  # 黄色文字
        
        return frame
        
    except Exception as e:
        ERROR_LOGGER.error(f"添加过程水印时发生异常: {str(e)}")
        return frame  # 返回原图，即使添加水印失败

def wrap_text(text, font, font_scale, thickness, max_width):
    """
    文本自动换行处理
    
    :param text: 要处理的文本
    :param font: 字体
    :param font_scale: 字体大小
    :param thickness: 字体粗细
    :param max_width: 最大宽度
    :return: 分行后的文本列表
    """
    words = text.split()
    lines = []
    current_line = ""
    
    for word in words:
        test_line = current_line + " " + word if current_line else word
        text_size = cv2.getTextSize(test_line, font, font_scale, thickness)[0]
        
        if text_size[0] <= max_width:
            current_line = test_line
        else:
            if current_line:
                lines.append(current_line)
            current_line = word
    
    if current_line:
        lines.append(current_line)
    
    return lines if lines else [text]


import time

class ThrottledLogger:
    """
    重复日志抑制器
    
    同一个来源（消息前缀相同）的日志在冷却时间内最多输出一次完整日志，
    后续重复只计数，冷却过后输出一次带抑制计数的汇总。
    
    用途：防止处理循环中的异常日志刷屏（如 ResultDealTool 每帧报错）
    """
    
    def __init__(self, logger, cooldown=5.0):
        self._logger = logger
        self._cooldown = cooldown
        self._cache = {}
        self._lock = __import__('threading').Lock()
    
    def _should_log(self, key):
        with self._lock:
            now = time.time()
            entry = self._cache.get(key)
            if entry is None:
                self._cache[key] = {'count': 1, 'last_logged': now}
                return True, 0
            
            entry['count'] += 1
            suppressed = entry['count'] - 1
            
            if now - entry['last_logged'] >= self._cooldown:
                entry['last_logged'] = now
                entry['count'] = 1
                return True, suppressed
            return False, 0
    
    def error(self, msg, *args, **kwargs):
        key = f"ERR|{msg[:80]}"
        ok, suppressed = self._should_log(key)
        if ok and suppressed > 0:
            msg = f"{msg} [共 {suppressed + 1} 条, 后续已抑制]"
        if ok:
            self._logger.error(msg, *args, **kwargs)
    
    def warning(self, msg, *args, **kwargs):
        key = f"WARN|{msg[:80]}"
        ok, suppressed = self._should_log(key)
        if ok and suppressed > 0:
            msg = f"{msg} [共 {suppressed + 1} 条, 后续已抑制]"
        if ok:
            self._logger.warning(msg, *args, **kwargs)
    
    def info(self, msg, *args, **kwargs):
        key = f"INFO|{msg[:80]}"
        ok, suppressed = self._should_log(key)
        if ok and suppressed > 0:
            msg = f"{msg} [共 {suppressed + 1} 条, 后续已抑制]"
        if ok:
            self._logger.info(msg, *args, **kwargs)
    
    def debug(self, msg, *args, **kwargs):
        key = f"DEBUG|{msg[:80]}"
        ok, suppressed = self._should_log(key)
        if ok and suppressed > 0:
            msg = f"{msg} [共 {suppressed + 1} 条, 后续已抑制]"
        if ok:
            self._logger.debug(msg, *args, **kwargs)
    
    def flush_summary(self):
        with self._lock:
            self._cache.clear()


TLOGGER = ThrottledLogger(LOGGER, cooldown=5.0)
