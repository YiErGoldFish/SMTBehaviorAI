"""
站点4处理器 - 印刷站
处理流程：等待ModBus信号 -> 预备(等待开机盖) -> 开印刷机机盖 -> 锡膏归拢 -> 结束
ModBus控制：NG时自动输出报警信号持续10秒后自动停止，不需外部复位；输入信号可提前复位
"""

from .base_processor import BaseSiteProcessor
from config.LoggerSetting import *
import time
import threading
from datetime import datetime


class Site4Processor(BaseSiteProcessor):
    """
    印刷站处理器
    处理流程：
    1. INIT：等待ModBus输入信号（通过后台监控线程，信号变化时自动通知）
    2. READY：收到信号后进入预备，等待5分钟内开机盖
    3. OPEN_COVER：检测到手套（任意类型），判定为开机盖动作
    4. SOLDER_PASTE：检测到刮刀在钢网内，进入锡膏归拢步骤
    5. 结束：连续20帧未检测到手部和刮刀，判定流程结束

    错误条件：
    - 手套NG（No-Glove或非PVC-Glove）→ 作业错误
    - 5分钟内未开机盖 → 作业错误
    - 锡膏归拢时间不足30秒 → 作业错误
    - 跳过锡膏归拢步骤 → 作业错误

    ModBus控制：
    - 输入通道：[0] - 接收流程触发信号 + 复位信号
    - 输出通道：NG时自动输出报警信号持续10秒，到时自动停止
    - 外部复位信号可提前终止报警输出
    """

    COVER_OPEN_TIMEOUT = 300
    SOLDER_PASTE_MIN_TIME = 30
    END_FRAME_THRESHOLD = 20
    ALARM_DURATION = 10

    def __init__(self, model, config, modbus_config=None):
        if modbus_config is None:
            from config.ConfigManager import ConfigManager
            modbus_config = ConfigManager().get_modbus_config(site_index=config.get('site_index', 4))
        super().__init__(model, config, modbus_config=modbus_config)

        self.ready_timestamp = None
        self.solder_paste_start_timestamp = None
        self.no_target_count = 0

        self._modbus_signal_received = False
        self._signal_lock = threading.Lock()
        self._alarm_timer = None
        self._alarm_trigger_time = None
        self._alarm_timer_lock = threading.Lock()

        # 关键步骤白名单：只在开盖和锡膏归拢时检查手套
        self.key_glove_check_states = ['OPEN_COVER', 'SOLDER_PASTE']

        if self.has_modbus():
            connected = self.modbus_connect()
            if connected:
                LOGGER.info(f"站点4 ModBus已连接，输入通道:{self.get_input_channels()}，输出通道:{self.get_output_channels()}")
            else:
                LOGGER.warning(f"站点4 ModBus连接失败！请检查IP/端口配置。")
            
            if self.get_input_channel_count() > 0:
                self.watch_signal("0", self._on_modbus_signal, edge='rising', interval=0.1)

    def _on_modbus_signal(self, channel, value):
        """
        ModBus信号变化回调（由后台监控线程触发）
        
        当输入通道检测到上升沿（False→True）时被调用，
        同时处理流程触发和报警复位两个逻辑。
        
        :param channel: 通道索引
        :param value: 当前信号值
        """
        if value:
            with self._signal_lock:
                self._modbus_signal_received = True
            self._cancel_alarm_timer()
            self.clear_alarm()
            LOGGER.info(f"收到ModBus通道{channel}上升沿信号（触发流程+复位报警）")

    def trigger_alarm(self):
        """
        触发ModBus报警输出（10秒自动停止模式）

        输出通道置True，启动10秒定时器自动关闭。
        若在10秒内再次触发，取消旧定时器并重新计时。
        使用 _alarm_timer_lock 保护定时器操作。
        """
        with self._alarm_lock:
            if self._modbus_alarm_active:
                MODBUS_LOGGER.info(
                    f"[触发报警-续期] 站点{self.site_index} | 报警已激活，取消旧定时器并重新计时10秒"
                )
                self._cancel_alarm_timer()
                self._start_alarm_timer()
                return

            self._modbus_alarm_active = True
            self._alarm_trigger_time = datetime.now()

            if self.get_output_channel_count() > 0:
                try:
                    self.device_output("all", True)
                    MODBUS_LOGGER.warning(
                        f"[触发报警] 站点{self.site_index} | "
                        f"触发时间={self._alarm_trigger_time.strftime('%H:%M:%S.%f')[:-3]} | "
                        f"输出通道={self._output_channels} | "
                        f"动作=所有通道置ON | 持续={self.ALARM_DURATION}秒后自动停止"
                    )
                    LOGGER.warning(
                        f"站点{self.site_index}触发ModBus报警，输出通道置True，"
                        f"{self.ALARM_DURATION}秒后自动复位"
                    )
                except Exception as e:
                    LOGGER.error(f"站点{self.site_index} ModBus输出写入失败，报警信号未能发出: {e}")
                    self._modbus_alarm_active = False
                    self._alarm_trigger_time = None
                    return
            else:
                MODBUS_LOGGER.warning(
                    f"[触发报警] 站点{self.site_index} | 无输出通道配置 | 报警无法输出"
                )

            self._start_alarm_timer()

    def clear_alarm(self):
        """
        清除ModBus报警状态（恢复机台运行）

        同时取消尚未触发的自动复位定时器。
        """
        self._cancel_alarm_timer()
        with self._alarm_lock:
            if self._modbus_alarm_active:
                clear_time = datetime.now()
                duration = (clear_time - self._alarm_trigger_time).total_seconds() if self._alarm_trigger_time else 0
                self._modbus_alarm_active = False
                self._alarm_trigger_time = None

                if self.get_output_channel_count() > 0:
                    try:
                        self.device_output("all", False)
                        MODBUS_LOGGER.info(
                            f"[清除报警] 站点{self.site_index} | "
                            f"清除时间={clear_time.strftime('%H:%M:%S.%f')[:-3]} | "
                            f"持续时长={duration:.2f}秒 | "
                            f"输出通道={self._output_channels} | "
                            f"动作=所有通道置OFF | 原因=自动/外部复位"
                        )
                        LOGGER.info(
                            f"站点{self.site_index}清除ModBus报警，所有输出通道置False，"
                            f"持续时长={duration:.2f}秒，机台恢复"
                        )
                    except Exception as e:
                        LOGGER.error(f"站点{self.site_index} ModBus输出清除失败: {e}")
                else:
                    MODBUS_LOGGER.info(
                        f"[清除报警] 站点{self.site_index} | 无输出通道配置 | 持续时长={duration:.2f}秒"
                    )
            else:
                MODBUS_LOGGER.debug(
                    f"[清除报警] 站点{self.site_index} | 报警未激活，无需清除"
                )

    def _start_alarm_timer(self):
        """启动10秒自动复位定时器"""
        with self._alarm_timer_lock:
            self._alarm_timer = threading.Timer(self.ALARM_DURATION, self._auto_clear_alarm)
            self._alarm_timer.daemon = True
            self._alarm_timer.start()
            timer_start = datetime.now().strftime('%H:%M:%S.%f')[:-3]
            LOGGER.info(
                f"站点{self.site_index} 自动复位定时器已启动，{self.ALARM_DURATION}秒后自动清除报警 "
                f"| 定时器启动时间={timer_start}"
            )

    def _cancel_alarm_timer(self):
        """取消自动复位定时器（安全操作，无异常传播）"""
        with self._alarm_timer_lock:
            if self._alarm_timer is not None:
                timer_was_active = self._alarm_timer.is_alive() if hasattr(self._alarm_timer, 'is_alive') else True
                self._alarm_timer.cancel()
                self._alarm_timer = None
                if timer_was_active:
                    LOGGER.debug(f"站点{self.site_index} 自动复位定时器已取消")

    def _auto_clear_alarm(self):
        """
        定时器回调：10秒到期后自动清除报警

        由 threading.Timer 在后台线程中调用，
        内部调用 clear_alarm() 完成输出关闭和日志记录。
        包含 ModBus 通信失败的异常处理。
        """
        try:
            clear_time = datetime.now()
            duration = (clear_time - self._alarm_trigger_time).total_seconds() if self._alarm_trigger_time else 0
            LOGGER.info(
                f"站点{self.site_index} 自动复位定时器到期 | "
                f"到期时间={clear_time.strftime('%H:%M:%S.%f')[:-3]} | "
                f"实际持续={duration:.2f}秒"
            )
            self.clear_alarm()
        except Exception as e:
            LOGGER.error(
                f"站点{self.site_index} 自动清除报警时发生异常，尝试强制关闭输出: {e}",
                exc_info=True
            )
            try:
                with self._alarm_lock:
                    self._modbus_alarm_active = False
                if self.get_output_channel_count() > 0:
                    self.device_output("all", False)
                LOGGER.warning(f"站点{self.site_index} 报警输出已强制关闭")
            except Exception as e2:
                LOGGER.error(f"站点{self.site_index} 强制关闭报警输出失败: {e2}", exc_info=True)

    def _consume_modbus_signal(self):
        """
        消费ModBus信号标志位（读取并重置）
        
        :return: 是否收到过信号
        """
        with self._signal_lock:
            if self._modbus_signal_received:
                self._modbus_signal_received = False
                return True
            return False

    def _has_any_hand_detection(self, classes_names):
        """检测是否有任何手部相关检测（手套或裸手）"""
        return any(cls in classes_names for cls in ('PVC-Glove', 'PU-Glove', 'No-Glove'))

    def _has_any_glove(self, classes_names):
        """检测是否有任何手套（不含No-Glove）"""
        return 'PVC-Glove' in classes_names or 'PU-Glove' in classes_names

    def process(self, result_data):
        try:
            results = result_data.get('raw_results')
            if not results or len(results) == 0:
                return {'error': '', 'warning': '', 'process': '', 'frame': None}
            if not hasattr(results[0], 'boxes') or results[0].boxes is None:
                return {'error': '', 'warning': '', 'process': '', 'frame': None}

            error = ""
            warning = ""
            process = ""
            frame = None

            classes_names = self._extract_classes(results)
            # 稳定观察层：状态迁移/流程结束判定使用稳定存在性，
            # 消除单帧闪变；手套违规检测仍用原始classes_names保证NG响应速度
            stable_present = self._stable_present(classes_names)
            has_any_glove = self._has_any_glove(stable_present)
            has_any_hand = self._has_any_hand_detection(stable_present)
            has_scraper = 'scraper' in stable_present
            has_steel = 'Steel' in stable_present
            has_scraper_in_steel = has_scraper and has_steel

            if not has_any_hand and not has_scraper:
                self.no_target_count += 1
            else:
                self.no_target_count = 0

            match self.current_state:
                case 'INIT':
                    # ModBus信号为消费型条件（读一次即清零），不做多帧确认，直接迁移
                    if self._consume_modbus_signal():
                        self._enter_state('READY')
                        self.ready_timestamp = time.time()
                        process = '预备'
                        frame = results[0].plot(conf=False)
                        self.start_video_cycle()
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("收到ModBus信号，进入预备状态")

                case 'READY':
                    if self.ready_timestamp and (time.time() - self.ready_timestamp) > self.COVER_OPEN_TIMEOUT:
                        error = f'错误：{self.COVER_OPEN_TIMEOUT}秒内未开印刷机机盖'
                        process = '开印刷机机盖（错误）'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=True, error_msg=error)
                        self.set_current_step(process)
                        self.record_error()
                        LOGGER.warning("开机盖超时，判定作业错误")
                        self._settle_cycle()
                        return {'error': error, 'warning': warning, 'process': process, 'frame': frame}

                    if self._confirm_transition('READY->OPEN_COVER', has_any_glove):
                        self._enter_state('OPEN_COVER')
                        process = '开印刷机机盖'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("检测到开机盖动作")
                        # 关键步骤检查手套
                        error, warning = self._check_glove_at_key_step(classes_names, results)

                case 'OPEN_COVER':
                    if self._confirm_transition('OPEN_COVER->SOLDER_PASTE', has_scraper_in_steel):
                        self._enter_state('SOLDER_PASTE')
                        self.solder_paste_start_timestamp = time.time()
                        process = '锡膏归拢'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("检测到锡膏归拢动作")
                        # 关键步骤检查手套
                        error, warning = self._check_glove_at_key_step(classes_names, results)

                    if self.no_target_count >= self.END_FRAME_THRESHOLD:
                        error = '错误：未进行锡膏归拢步骤'
                        process = '结束（错误）'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=True, error_msg=error)
                        self.set_current_step(process)
                        self.record_error()
                        self.mark_step_skipped('锡膏归拢')
                        LOGGER.warning("流程结束但未进行锡膏归拢步骤")
                        self._settle_cycle()
                        return {'error': error, 'warning': warning, 'process': process, 'frame': frame}

                case 'SOLDER_PASTE':
                    if self.no_target_count >= self.END_FRAME_THRESHOLD:
                        solder_duration = time.time() - self.solder_paste_start_timestamp if self.solder_paste_start_timestamp else 0

                        if solder_duration < self.SOLDER_PASTE_MIN_TIME:
                            time_error = f'错误：锡膏归拢时间不足{self.SOLDER_PASTE_MIN_TIME}秒（实际{int(solder_duration)}秒）'
                            self.record_error()
                            LOGGER.warning(f"锡膏归拢时间不足: {int(solder_duration)}秒")
                            if not error:
                                error = time_error

                        process = '结束（错误）' if error else '结束'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=bool(error), error_msg=error)
                        self.set_current_step(process)
                        self._settle_cycle()
                        return {'error': error, 'warning': warning, 'process': process, 'frame': frame}

            self.last_results = results
            self.last_state = self.current_state

            # 每帧自动录制（补帧+增强水印）
            self._auto_record_frame(results, process, bool(error), error or warning)

            return {
                'error': error,
                'warning': warning,
                'process': process,
                'frame': frame
            }

        except Exception as e:
            LOGGER.error(f"站点4处理异常：{e}", exc_info=True)
            return {
                'error': f'处理异常：{str(e)}',
                'warning': '',
                'process': '',
                'frame': None
            }

    def _settle_cycle(self):
        """流程结算"""
        # 生成错误汇总日志
        error_summary = self.get_cycle_error_summary()
        if error_summary:
            LOGGER.warning(f"周期错误汇总 - {error_summary}")

        if self.current_state in ('SOLDER_PASTE', 'OPEN_COVER', 'READY'):
            LOGGER.info(f"站点4流程结算 - 有错误: {self.current_cycle_has_error}")
            self.end_video_cycle(has_error=self.current_cycle_has_error)
            self.finish_cycle(count=1)
        else:
            LOGGER.info(f"站点4流程中途终止 - 终止前状态: {self.current_state}，不计入统计")
            self.end_video_cycle(has_error=False)

        self.current_state = 'INIT'
        self.ready_timestamp = None
        self.solder_paste_start_timestamp = None
        self.no_target_count = 0
        self.reset_cycle_error_dedup()
        self._reset_stable_filters()
        self.transition_guard.reset()

    def reset_state(self):
        self._cancel_alarm_timer()
        super().reset_state()
        self.ready_timestamp = None
        self.solder_paste_start_timestamp = None
        self.no_target_count = 0
        self.clear_alarm()
        with self._signal_lock:
            self._modbus_signal_received = False
