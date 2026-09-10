"""
摄像头管理模块
负责：摄像头打开/关闭、后台捕获线程持续拉流入队、队列满时保留最新帧
"""

import os
import time
import cv2
from threading import Thread
from config.LoggerSetting import LOGGER, ERROR_LOGGER, TLOGGER


class Camera:
    """
    摄像头类,负责摄像头的打开、图像捕获和队列管理
    """
    def __init__(self, camera_url, frame_que):
        """
        初始化摄像头类

        :param camera_url: 摄像头URL
        :param frame_que: 图像队列
        """
        self.camera_url = camera_url
        self.frame_que = frame_que
        self.cap = None
        self.is_running = False
        self.is_opening = False
        self.thread_capture = None
        self._open_result = None
        LOGGER.debug("摄像头初始化完成")

    def capture_que(self):
        """
        图像捕获线程函数，在后台持续捕获摄像头帧并放入队列
        处理队列满的情况，确保最新的帧能够被保存
        """
        LOGGER.info("摄像头捕获线程开始运行")
        while self.is_running:
            try:
                # 检查摄像头连接状态
                if not self.cap or not self.cap.isOpened():
                    LOGGER.warning("摄像头连接断开，捕获线程退出")
                    break
                    
                ret, frame = self.cap.read()
                if not ret:
                    LOGGER.warning("相机读取失败，停止捕获")
                    break

                # 如果队列已满，移除最旧的帧以腾出空间
                if self.frame_que.full():
                    try:
                        self.frame_que.get_nowait()  # 非阻塞获取
                    except:
                        pass
                    LOGGER.debug("队列已满，移除最旧的帧")

                # 将新捕获的帧放入队列
                if self.is_running:  # 再次检查运行状态
                    self.frame_que.put(frame)
                    
            except Exception as e:
                ERROR_LOGGER.error(f"图像捕获异常: {e}")
                break
            
            # 短暂休眠避免过度占用CPU
            time.sleep(0.001)
        
        LOGGER.info("摄像头捕获线程结束")

    def restart_camera(self):
        """
        重启摄像头连接（用于检测停止后重新启动的场景）
        """
        LOGGER.debug("开始重启摄像头")
        
        # 先完全关闭现有连接
        self.close_camera()
        time.sleep(0.5)  # 等待资源完全释放
        
        # 重新打开摄像头
        return self.open_camera()

    def open_camera(self):
        """
        打开摄像头，使用FFmpeg环境变量控制超时
        """
        try:
            if self.cap:
                self.cap.release()
                self.cap = None
                time.sleep(0.2)

            os.environ['OPENCV_FFMPEG_CAPTURE_OPTIONS'] = 'rtsp_transport;tcp|analyzeduration;2000000|probesize;1000000|fflags;nobuffer|flags;low_delay|max_delay;500000|stimeout;5000000'
            
            self.cap = cv2.VideoCapture(self.camera_url, cv2.CAP_FFMPEG)

            if not self.cap.isOpened():
                error_info = self._get_camera_error_details()
                LOGGER.error(f"摄像头打开失败: {error_info}")
                return False

            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

            for i in range(3):
                ret, frame = self.cap.read()
                if ret and frame is not None:
                    LOGGER.info(f"摄像头连接成功，第{i+1}次尝试读取帧成功")
                    break
                time.sleep(0.1)
            else:
                LOGGER.error("摄像头连接成功但无法稳定读取帧数据")
                self.cap.release()
                self.cap = None
                return False

            LOGGER.info("摄像头打开成功")
            return True

        except Exception as e:
            LOGGER.error(f"打开摄像头时发生异常: {str(e)}")
            if self.cap:
                self.cap.release()
                self.cap = None
            return False

    def open_camera_async(self, callback=None):
        """
        异步打开摄像头，避免阻塞UI线程

        :param callback: 打开完成后的回调函数 callback(success: bool, error_msg: str)
        """
        if self.is_opening:
            LOGGER.warning("摄像头正在连接中，请勿重复操作")
            return

        self.is_opening = True
        self._open_result = None

        def _do_open():
            try:
                success = self.open_camera()
                self._open_result = success
                if callback:
                    if success:
                        callback(True, "")
                    else:
                        callback(False, "摄像头连接失败，请检查网络和摄像头地址")
            except Exception as e:
                self._open_result = False
                if callback:
                    callback(False, str(e))
            finally:
                self.is_opening = False

        Thread(target=_do_open, daemon=True).start()
        LOGGER.info("正在异步连接摄像头...")
    
    def _get_camera_error_details(self):
        """
        获取摄像头错误的详细信息
        """
        if not self.cap:
            return "VideoCapture对象未创建"
        
        try:
            # 尝试获取一些属性来诊断问题
            props_to_check = [
                (cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, "打开超时"),
                (cv2.CAP_PROP_READ_TIMEOUT_MSEC, "读取超时"),
                (cv2.CAP_PROP_FRAME_WIDTH, "帧宽度"),
                (cv2.CAP_PROP_FRAME_HEIGHT, "帧高度"),
                (cv2.CAP_PROP_FPS, "帧率")
            ]
            
            error_details = []
            for prop_id, prop_name in props_to_check:
                try:
                    value = self.cap.get(prop_id)
                    if prop_id in [cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT] and value <= 0:
                        error_details.append(f"{prop_name}: {value} (异常值)")
                except Exception as prop_e:
                    error_details.append(f"{prop_name}: 无法获取 ({str(prop_e)})")
            return "; ".join(error_details) if error_details else "未知错误"
        
        except Exception as e:
            return f"获取错误详情时发生异常: {str(e)}"

    def close_camera(self):
        """
        关闭摄像头并释放所有资源
        """
        LOGGER.debug("开始关闭摄像头")
        self.stop_capture()  # 先停止捕获线程
        # stop_capture 已经处理了资源释放
        LOGGER.debug("摄像头已关闭")

    def start_capture(self):
        """
        启动相机捕获过程
        """
        if not self.is_running:
            self.is_running = True
            # 创建并启动图像捕获线程
            self.thread_capture = Thread(target=self.capture_que, daemon=True)
            self.thread_capture.start()
            LOGGER.debug("摄像头捕获线程已启动")

    def stop_capture(self):
        """
        停止相机捕获并释放摄像头资源
        """
        self.is_running = False
        
        # 等待捕获线程结束（先保存引用再join，防止竞态）
        thread = self.thread_capture
        if thread and thread.is_alive():
            thread.join(timeout=2.0)  # 等待最多2秒
            if thread.is_alive():
                LOGGER.warning("摄像头捕获线程未能正常结束")
            
        # 释放摄像头资源
        if self.cap:
            try:
                self.cap.release()
            except Exception as e:
                ERROR_LOGGER.error(f"释放摄像头资源时出错: {e}")
            self.cap = None
            
        # 清空队列中的残留数据
        try:
            while not self.frame_que.empty():
                self.frame_que.get_nowait()
        except:
            pass
            
        # 重置线程引用
        self.thread_capture = None
        LOGGER.debug("摄像头捕获已停止，资源已释放")



