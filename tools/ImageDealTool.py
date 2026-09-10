"""
图像处理线程模块
负责：从图像队列取帧 -> YOLO推理 -> 推送显示队列（按帧率）与结果队列（供结果线程分析）
"""

from PySide6.QtCore import QThread, Signal, QTimer
from queue import Queue, Empty
from concurrent.futures import ThreadPoolExecutor
import threading
from config.LoggerSetting import *
from config.LoggerSetting import TLOGGER
import time
from ultralytics import YOLO
from config.ConfigManager import ConfigManager


class ImageDealThread(QThread):
    """
    图像处理线程类，继承自 QThread，负责执行 YOLO 目标检测
    核心职责：
    1. 从图像队列获取原始帧
    2. 执行 YOLO 预测
    3. 将处理后的帧放入显示队列（按帧率显示）
    4. 将预测结果放入结果队列（供 ResultDealThread 分析）
    """
    send_image = Signal(object)  # 发送检测后的图像（用于直接显示）
    send_msg = Signal(str)      # 发送消息字符串
    send_label = Signal(dict)    # 发送标签信息字典

    def __init__(self, model, image_que, display_que, results_que, site_index, conf=0.85):
        """
        初始化图像处理线程类
        :param model: YOLO 模型对象或模型路径
        :param image_que: 包含待处理图像的队列（相机输入）
        :param display_que: 显示队列，用于按帧率显示处理后的帧（建议使用有界队列）
        :param results_que: 结果队列，将 YOLO 预测结果传递给 ResultDealThread（建议使用有界队列）
        :param site_index: 站点索引
        :param conf: 置信度阈值 (0.0-1.0)，默认0.85
        """
        super().__init__()
        # 检查传入的是否已经是YOLO模型对象，防止空模型导致YOLO(None)异常
        if model is None:
            raise ValueError("YOLO模型不能为空，请检查模型路径配置")
        if isinstance(model, YOLO):
            self.model = model  # 直接使用传入的模型对象
        elif model:
            self.model = YOLO(model)  # 如果是路径，则加载模型
        else:
            raise ValueError(f"无效的模型参数: {model}")
        self.image_que = image_que            # 原始图像队列
        self.display_que = display_que        # 显示队列（保留用于兼容性）
        self.results_que = results_que        # YOLO 预测结果队列
        self.site_index = site_index          # 站点索引
        self.conf = max(0.1, min(1.0, conf))  # 置信度阈值（限制在0.1-1.0范围内）
        self._running = True                  # 线程运行标志
        self._paused = False                  # 线程暂停标志
        self._pause_lock = threading.Lock()   # 暂停锁
        self._device_cache = None             # 设备缓存，避免重复检测
        self.frame_counter = 0                # 帧序号计数器
        self.processing_times = []            # 记录处理时间用于帧率监控
        self.last_fps_log_time = time.time()  # 上次记录FPS的时间
        
        config = ConfigManager()
        logging_cfg = config.get_logging_config()
        self.show_confidence = logging_cfg.get('show_confidence', True)
        # 阶段三：目标跟踪开关（[tracking] use_track），
        # True 用 model.track()（ByteTrack）输出带 track_id，站点处理器可消费轨迹事件；
        # False 用 model.predict()，站点逻辑自动降级回旧判定
        tracking_cfg = config.get_tracking_config()
        self.use_track = tracking_cfg.get('use_track', True)

    def run(self):
        """
        线程启动方法。
        针对GPU主用场景优化：
        1. 移除线程池，单线程处理避免GPU序列化开销
        2. 简化队列处理逻辑
        3. 直接处理最新帧，跳过过期帧
        """
        LOGGER.info("YOLO 检测线程启动成功")
        
        device = self._get_optimal_device()
        if device != "cpu":
            LOGGER.info(f"GPU模式：单线程直接处理，设备：{device}")
        else:
            LOGGER.info(f"CPU模式：单线程处理，设备：{device}")
        LOGGER.info(f"目标跟踪：{'开启（ByteTrack）' if self.use_track else '关闭（predict模式）'}")
        
        while self._running:
            try:
                # 检查是否暂停
                with self._pause_lock:
                    if self._paused:
                        time.sleep(0.1)
                        continue

                # 从队列获取图像帧，使用超时避免无限阻塞
                try:
                    frame = self.image_que.get(timeout=0.1)  # 100ms 超时
                except Empty:
                    # 队列为空，继续循环
                    continue

                # 检查线程是否仍在运行
                if not self._running:
                    break

                # 检查是否暂停（获取帧后再次检查）
                with self._pause_lock:
                    if self._paused:
                        continue

                # 直接处理当前帧（GPU模式下无需线程池）
                start_time = time.time()
                result = self._process_frame(frame, self.frame_counter, device)
                if result is not None:
                    processing_time = time.time() - start_time
                    self._update_fps_monitor(processing_time)
                    self._handle_result_direct(result)
                    self.frame_counter += 1

            except Exception as e:
                if "queue.Empty" in str(e) or "timeout" in str(e).lower():
                    continue
                TLOGGER.warning(f"YOLO处理异常：{e}")
                if not self._running:
                    break  # 线程已停止，正常退出

        LOGGER.info("YOLO 检测线程已停止")

    def _process_frame(self, frame, frame_id, device):
        """
        处理单帧图像
        :param frame: 图像数据
        :param frame_id: 帧序号
        :return: 处理结果字典，包含帧ID
        """
        try:
            # 检查线程是否仍在运行
            if not self._running:
                return None
            
            # 检查模型是否有效
            if self.model is None:
                LOGGER.warning("模型对象为空，跳过本次处理")
                return None
            
            # # 智能设备选择：优先使用CUDA，否则降级到CPU
            # device = self._get_optimal_device()
            if self.use_track:
                # 阶段三跟踪模式：ByteTrack 给每个目标分配 track_id
                # persist=True 绝不能省：保持跟踪器状态跨帧关联
                # 队列丢帧会短暂断连，由 track_buffer 重连窗口兜底
                track_kwargs = dict(
                    source=frame,
                    device=device,
                    conf=self.conf,
                    verbose=False,
                    persist=True,
                    tracker="bytetrack.yaml",
                    imgsz=640,
                )
                if device != "cpu":
                    track_kwargs['half'] = True  # FP16加速
                results = self.model.track(**track_kwargs)
            elif device != "cpu":
                # 使用YOLO模型进行预测 - GPU优化配置
                results = self.model.predict(
                    source=frame, 
                    device=device, 
                    conf=self.conf, 
                    verbose=False, 
                    line_width=2,
                    half=True,  # FP16加速
                    imgsz=640,  # 固定输入尺寸保证稳定性
                    stream=False  # 单帧处理保证一致性
                )
            else:
                # CPU模式 - 简化配置
                results = self.model.predict(
                    source=frame, 
                    device=device, 
                    conf=self.conf, 
                    verbose=False, 
                    line_width=2,
                    imgsz=640
                )

            # 检查检测结果是否有效
            if not results or len(results) == 0:
                LOGGER.warning("YOLO检测未返回有效结果，跳过本次处理")
                return None

            # 检查第一个结果是否有检测框
            if not hasattr(results[0], 'boxes') or results[0].boxes is None:
                LOGGER.warning("YOLO检测结果缺少检测框信息，跳过本次处理")
                return None

            # 获取带有检测框的图像
            if results and len(results) > 0:
                detected_frame = results[0].plot(conf=self.show_confidence)
            else:
                # 如果没有检测结果，使用原始帧
                detected_frame = frame

            # 返回处理结果，包含帧ID（不包含业务逻辑结果）
            return {
                'frame_id': frame_id,
                'frame': detected_frame,
                'raw_results': results
            }
        except Exception as e:
            TLOGGER.warning(f"处理帧时发生异常: {e}")
            return None

    def _handle_result_direct(self, result):
        """
        直接处理结果（GPU模式下使用，跳过线程池和过期帧检查）
        :param result: 处理结果字典
        """
        try:
            if result is None:
                return
                
            frame_id = result['frame_id']
            frame = result['frame']
            
            # GPU模式下直接发送结果，无需队列缓冲
            # 直接发送到主线程显示
            self.send_image.emit(frame)
            
            # 直接发送到结果处理线程
            try:
                self.results_que.put_nowait({
                    'frame_id': frame_id,
                    'raw_results': result['raw_results']
                })
            except:
                pass  # 队列满，丢弃旧结果
                
        except Exception as e:
            LOGGER.error(f"直接处理结果时发生异常：{e}")

    def _update_fps_monitor(self, processing_time):
        """
        更新帧率监控
        :param processing_time: 单帧处理时间（秒）
        """
        self.processing_times.append(processing_time)
        
        # 每30帧记录一次FPS
        if len(self.processing_times) >= 30:
            avg_time = sum(self.processing_times) / len(self.processing_times)
            fps = 1.0 / avg_time if avg_time > 0 else 0
            LOGGER.debug(f"YOLO处理性能：平均{avg_time*1000:.1f}ms/帧，FPS={fps:.1f}")
            self.processing_times.clear()
    
    def pause(self):
        """暂停线程处理"""
        with self._pause_lock:
            self._paused = True
        LOGGER.debug("YOLO检测线程已暂停")

    def resume(self):
        """恢复线程处理"""
        with self._pause_lock:
            self._paused = False
        LOGGER.debug("YOLO检测线程已恢复")

    def stop(self):
        """
        安全停止线程（GPU优化版本，无需线程池清理）
        """
        self._running = False
        LOGGER.debug("YOLO检测线程停止信号已发送")
        
        # 清理YOLO模型资源
        try:
            if hasattr(self, 'model') and self.model:
                # 清理CUDA缓存
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                    LOGGER.debug("CUDA缓存已清理")
                # 清理模型引用
                self.model = None
        except Exception as e:
            LOGGER.warning(f"清理模型资源时出错: {e}")
        
        # 确保线程安全退出
        self.quit()
        self.wait(3000)
        
        # 重置内部状态
        self.last_results = None
        self.base_count = 0
        self._device_cache = None
        LOGGER.debug("YOLO检测线程已完全停止")

    def _get_optimal_device(self):
        """
        智能获取最优推理设备
        优先使用CUDA（需要NVIDIA驱动），否则降级到CPU
        """
        # 使用缓存避免重复检测
        if self._device_cache is not None:
            return self._device_cache
        
        try:
            import torch
            if torch.cuda.is_available():
                # 获取可用的CUDA设备数量
                device_count = torch.cuda.device_count()
                if device_count > 0:
                    # 使用第一个可用的CUDA设备
                    self._device_cache = "cuda:0"
                    return "cuda:0"
            self._device_cache = "cpu"
            return "cpu"
        except Exception as e:
            LOGGER.warning(f"设备检测异常：{e}，降级到CPU")
            self._device_cache = "cpu"
            return "cpu"

    def yolo_data_handle(self, results):
        """
        处理 YOLO 检测结果，返回处理结果字典
        :param results: 检测结果
        :return: 处理结果字典
        
        注意：此方法已废弃，业务逻辑处理已移至 ResultDealThread
        这里只保留简单的数据格式化
        """
        LOGGER.debug("处理 YOLO 结果（简单格式化）")
        
        if not results or len(results) == 0:
            return {
                'error': '',
                'warning': '',
                'process': '',
                'frame': None
            }
        
        # 检查第一个结果是否有检测框
        if not hasattr(results[0], 'boxes') or results[0].boxes is None:
            return {
                'error': '',
                'warning': '',
                'process': '',
                'frame': None
            }
        
        # 获取带有检测框的图像
        detected_frame = results[0].plot(conf=False)
        
        # 返回基本结果，不包含业务逻辑
        return {
            'error': '',
            'warning': '',
            'process': '检测中',
            'frame': detected_frame
        }

