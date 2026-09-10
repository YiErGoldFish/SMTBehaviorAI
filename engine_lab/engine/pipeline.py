"""
单站点流水线
封装一条完整的检测流水线：Camera采集 → ImageDealThread(YOLO推理) → ResultDealThread(状态机)
设计依据：解耦设计评估文档 9.3 节（引擎内部架构）
"""

import threading
import time
from queue import Queue, Empty

from ultralytics import YOLO

from config.LoggerSetting import LOGGER
from tools.CameraManager import Camera
from tools.ImageDealTool import ImageDealThread
from tools.ResultDealTool import ResultDealThread


class SitePipeline:
    """
    单站点流水线（完全独立，站点间不共享任何可变状态）

    生命周期：__init__ → start() → is_healthy() 巡检 → stop()
    停止顺序约定（Critical，与 MainWindow.stop_detection 一致）：
    先释放处理器 IO（video_logger / signal_monitor / modbus），再停线程，最后关相机
    """

    def __init__(self, site_index, site_config, camera_url):
        """
        :param site_index: 站点索引
        :param site_config: 站点业务配置 dict（来自 ConfigManager.get_sites_config）
        :param camera_url: 该站点的 RTSP URL
        """
        self.site_index = site_index
        self.site_config = site_config
        self.camera_url = camera_url

        self.model = None
        self.camera = None
        self.image_thread = None
        self.result_thread = None
        self.processor = None

        # 队列（有界，满则由 Camera.capture_que 丢旧帧保实时性——主项目既有策略）
        self.image_que = Queue(maxsize=4)
        self.display_que = Queue(maxsize=2)
        self.result_que = Queue(maxsize=8)

        # 显示队列消费线程（无界面模式）
        self._drain_running = False
        self._drain_thread = None

        # 运行状态统计
        self.started_at = None
        self.label_count = 0
        self.frame_count = 0

    # ====== 生命周期 ======

    def start(self):
        """
        启动流水线：加载模型 → 打开相机 → 启动采集/推理/结果线程
        :return: (success: bool, error_msg: str)
        """
        try:
            # 1. 加载该站点独立模型（多站点各站模型不同，不共享）
            model_path = self.site_config.get('model_path', '')
            if not model_path:
                return False, f"站点{self.site_index}未配置 model_path"
            self.model = YOLO(model_path)
            LOGGER.info(f"[引擎] 站点{self.site_index}模型加载成功: {model_path}")

            # 2. 打开相机（同步打开：引擎无 UI，阻塞可接受；失败快速返回交给 Supervisor 重试）
            self.camera = Camera(self.camera_url, self.image_que)
            if not self.camera.open_camera():
                return False, f"站点{self.site_index}相机打开失败: {self.camera_url}"
            self.camera.start_capture()

            # 3. 启动推理线程与结果线程（复用主项目组件，Signal 机制原样可用）
            conf = self.site_config.get('conf', 0.85)
            self.image_thread = ImageDealThread(
                self.model, self.image_que, self.display_que,
                self.result_que, self.site_index, conf=conf
            )
            self.result_thread = ResultDealThread(
                self.result_que, self.model, self.site_index
            )

            # Signal → 引擎回调（无 UI：检测结果记日志+计数；TODO: 接入 DataReporter 上报）
            self.image_thread.send_image.connect(self._on_image)
            self.result_thread.send_label.connect(self._on_label)
            self.result_thread.send_processor_event.connect(self._on_processor_event)
            self.processor = self.result_thread.processor

            # 4. 显示队列消费线程（无界面：计数并丢弃）
            # TODO(StreamPusher): 将此消费点替换为 ffmpeg 推流队列，见设计文档 8.2 节
            self._drain_running = True
            self._drain_thread = threading.Thread(
                target=self._drain_display_que,
                name=f"drain-site{self.site_index}", daemon=True
            )

            self.image_thread.start()
            self.result_thread.start()
            self._drain_thread.start()

            self.started_at = time.time()
            LOGGER.info(f"[引擎] 站点{self.site_index}流水线启动成功")
            return True, ""

        except Exception as e:
            LOGGER.error(f"[引擎] 站点{self.site_index}流水线启动异常: {e}")
            self._cleanup_after_failed_start()
            return False, str(e)

    def stop(self):
        """停止流水线（严格遵守停止顺序约定）"""
        LOGGER.info(f"[引擎] 站点{self.site_index}流水线停止中...")

        # 1. 先释放处理器 IO 资源（视频 finalize / ModBus 断开 / 信号监控停止）
        #    必须在线程停止之前，否则 wait 可能因 IO 阻塞超时
        if self.processor:
            try:
                self.processor.stop_video_logger()
                self.processor.stop_signal_monitor()
                self.processor.modbus_close()
            except Exception as e:
                LOGGER.error(f"[引擎] 站点{self.site_index}释放处理器资源失败: {e}")

        # 2. 停止推理/结果线程（ResultDealThread.stop 内部会二次兜底释放处理器 IO）
        if self.image_thread and self.image_thread.isRunning():
            self.image_thread.stop()
            self.image_thread.quit()
            if not self.image_thread.wait(10000):
                LOGGER.warning(f"[引擎] 站点{self.site_index}推理线程 wait 超时")
        if self.result_thread and self.result_thread.isRunning():
            self.result_thread.stop()
            self.result_thread.quit()
            if not self.result_thread.wait(10000):
                LOGGER.warning(f"[引擎] 站点{self.site_index}结果线程 wait 超时")

        # 3. 停止显示队列消费线程
        self._drain_running = False
        if self._drain_thread and self._drain_thread.is_alive():
            self._drain_thread.join(timeout=2.0)

        # 4. 停止采集并关闭相机
        if self.camera:
            try:
                self.camera.stop_capture()
                self.camera.close_camera()
            except Exception as e:
                LOGGER.error(f"[引擎] 站点{self.site_index}关闭相机失败: {e}")

        LOGGER.info(f"[引擎] 站点{self.site_index}流水线已停止")

    # ====== 健康检查 ======

    def is_healthy(self):
        """
        流水线健康判定：相机运行中 + 推理/结果线程存活
        :return: bool
        """
        if not self.camera or not self.camera.is_running:
            return False
        if not self.image_thread or not self.image_thread.isRunning():
            return False
        if not self.result_thread or not self.result_thread.isRunning():
            return False
        return True

    def status(self):
        """返回流水线状态摘要（供 Supervisor 日志/未来 API 使用）"""
        return {
            'site_index': self.site_index,
            'healthy': self.is_healthy(),
            'uptime_seconds': round(time.time() - self.started_at, 1) if self.started_at else 0,
            'label_count': self.label_count,
            'frame_count': self.frame_count,
        }

    # ====== Signal 回调（无 UI 模式） ======

    def _on_image(self, frame):
        """检测后帧回调：仅计数。TODO(StreamPusher): 转推流队列"""
        self.frame_count += 1

    def _on_label(self, label_info):
        """检测结果回调。TODO(DataReporter): 上报事件到数据中心"""
        self.label_count += 1
        LOGGER.info(f"[引擎] 站点{self.site_index}检测结果: {label_info}")

    def _on_processor_event(self, event_type, payload):
        """处理器事件回调（步骤变更/结算等）。TODO(DataReporter): 事件分类上报"""
        LOGGER.info(f"[引擎] 站点{self.site_index}处理器事件: {event_type}")

    # ====== 内部方法 ======

    def _drain_display_que(self):
        """显示队列消费线程：无界面模式下消费并丢弃帧，防止队列阻塞推理线程"""
        while self._drain_running:
            try:
                self.display_que.get(timeout=0.5)
            except Empty:
                continue

    def _cleanup_after_failed_start(self):
        """启动失败后的资源清理（防止半初始化状态泄漏）"""
        if self.camera:
            try:
                self.camera.stop_capture()
                self.camera.close_camera()
            except Exception:
                pass
        self.camera = None
        self.image_thread = None
        self.result_thread = None
        self.processor = None
