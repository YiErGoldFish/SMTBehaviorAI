"""
结果处理线程模块
负责：消费YOLO预测结果队列 -> 站点处理器状态机判定 -> 结果展示/统计/ModBus控制
"""

from PySide6.QtCore import QThread, Signal
from queue import Empty
from concurrent.futures import ThreadPoolExecutor
from config.LoggerSetting import *
from config.LoggerSetting import TLOGGER
import time
import cv2
import os
from datetime import datetime


class ResultDealThread(QThread):
    send_image = Signal(object)
    send_label = Signal(dict)
    send_msg = Signal(str)
    send_processor_event = Signal(str, object)

    def __init__(self, results_que, model, site_index=1):
        super().__init__()
        self.que = results_que
        self.model = model
        self.site_index = site_index
        self._running = True
        self._paused = False
        import threading
        self._pause_lock = threading.Lock()
        self.save_executor = ThreadPoolExecutor(max_workers=2)

        from config.ConfigManager import ConfigManager
        from tools.site_processors import get_site_processor

        config = ConfigManager()
        site_config = config.get_site_config(site_index)
        modbus_cfg = config.get_modbus_config(site_index=site_index)
        self.processor = get_site_processor(site_index, model, site_config, modbus_cfg)
        self.processor.set_ui_callback(self._on_processor_event)
        
        self.processor.restore_stats()

        LOGGER.info(f"站点{site_index}处理器已初始化: {self.processor.__class__.__name__}")

    def _on_processor_event(self, event_type, data):
        try:
            self.send_processor_event.emit(event_type, data)
        except Exception as e:
            LOGGER.error(f"处理器事件转发失败: {e}")

    def run(self):
        LOGGER.info(f"结果处理线程已启动 - 站点{self.site_index}")

        while self._running:
            try:
                with self._pause_lock:
                    if self._paused:
                        time.sleep(0.1)
                        continue

                result_data = self.que.get(timeout=1)

                with self._pause_lock:
                    if self._paused:
                        continue

                process_result = self.processor.process(result_data)

                if process_result.get('frame') is not None:
                    self.send_image.emit(process_result['frame'])

                self.send_label.emit(process_result)

            except Empty:
                continue
            except Exception as e:
                TLOGGER.warning(f"结果处理异常：{e}")

        LOGGER.info("结果处理线程已停止")

    def pause(self):
        with self._pause_lock:
            self._paused = True
        LOGGER.debug("结果处理线程已暂停")

    def resume(self):
        with self._pause_lock:
            self._paused = False
        LOGGER.debug("结果处理线程已恢复")

    def stop(self):
        self._running = False
        LOGGER.debug("结果处理线程停止信号已发送")
        
        # 先释放处理器 IO 资源（避免 wait 被视频编码/ModBus IO 阻塞超时）
        if hasattr(self, 'processor') and self.processor:
            try:
                self.processor.stop_video_logger()
                self.processor.stop_signal_monitor()
                self.processor.modbus_close()
                # 注销结算回调，防止旧处理器实例内存泄漏
                from tools.DataStatsManager import SiteDataRecorder
                SiteDataRecorder.unregister_settlement_callback(
                    self.processor._on_shift_settled
                )
            except Exception as e:
                LOGGER.error(f"释放处理器资源失败: {e}")
        
        self.quit()
        self.wait(10000)  # 延长到 10s，给视频 finalize 和 pending IO 足够时间
        if hasattr(self, 'save_executor'):
            self.save_executor.shutdown(wait=True)
            LOGGER.debug("异步保存线程池已关闭")
        LOGGER.debug("结果处理线程已完全停止")

    def update_site(self, site_index):
        from config.ConfigManager import ConfigManager
        from tools.site_processors import get_site_processor

        self.site_index = site_index
        config = ConfigManager()
        site_config = config.get_site_config(site_index)
        modbus_cfg = config.get_modbus_config(site_index=site_index)
        self.processor = get_site_processor(site_index, self.model, site_config, modbus_cfg)
        self.processor.set_ui_callback(self._on_processor_event)
        self.processor.restore_stats()
        LOGGER.info(f"站点处理器已切换为站点{site_index}: {self.processor.__class__.__name__}")

    def _async_save(self, save_func, *args):
        try:
            self.save_executor.submit(save_func, *args)
        except Exception as e:
            LOGGER.error(f"异步保存图像失败：{e}")


def save_process_frame(frame, process_name):
    try:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        save_dir = f"./results/process/{process_name}"
        os.makedirs(save_dir, exist_ok=True)
        save_path = f"{save_dir}/{timestamp}.jpg"
        cv2.imwrite(save_path, frame)
        LOGGER.debug(f"流程帧已保存: {save_path}")
    except Exception as e:
        LOGGER.error(f"保存流程帧失败: {e}")


def save_error_frame(frame, error_msg, prefix="error"):
    try:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        save_dir = f"./results/{prefix}"
        os.makedirs(save_dir, exist_ok=True)
        cv2.putText(frame, error_msg, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        save_path = f"{save_dir}/{timestamp}.jpg"
        cv2.imwrite(save_path, frame)
        LOGGER.debug(f"错误帧已保存: {save_path}")
    except Exception as e:
        LOGGER.error(f"保存错误帧失败: {e}")
