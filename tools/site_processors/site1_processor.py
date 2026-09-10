"""
站点1处理器 - 投板站-类型一
支持步骤流程：初始状态 -> 预备 -> 取PCB板 -> PCB目检 -> 放置PCB板 -> (循环) -> 初始状态(结算)
ModBus控制：错误时输出到两个通道(0,1)停机，收到输入通道0信号后关闭所有输出恢复
"""

from .base_processor import BaseSiteProcessor
from .track_events import TrackEventManager
from config.LoggerSetting import *
import threading


class Site1Processor(BaseSiteProcessor):
    """
    投板站-类型一处理器
    处理流程：
    1. 初始状态(INIT)：检测到Bottom存在即跳转，进行载具周期结算
    2. 预备(READY)：Bottom消失且有tray，记录基线数据
    3. 取PCB板(PCB_PICK)：PCB总数相较基数量增加
    4. PCB板目检(PCB_INSPECT)：同时存在PCB_Front和PCB_Back
    5. 放置PCB板(PCB_PLACE)：手套和PCB板无交集
    6. 循环：放置后可回到取PCB板继续放置下一块
    7. 结算：回到INIT时统一统计本周期数据

    ModBus控制：
    - 输入通道：[0] - 接收复位信号
    - 输出通道：[0,1] - 错误时两个通道同时置True（停机）
    - 复位时：收到输入信号后，两个输出通道同时置False（恢复）

    统计方式（精细化）：
    - max_pcb_in_tray: tray中最大PCB数量
    - right_pcb: 正确作业的PCB数量
    - error_pcb: 错误作业的PCB数量
    - 跳过目检数 = max_pcb_in_tray - right_pcb - error_pcb
    """

    def __init__(self, model, config, modbus_config=None):
        if modbus_config is None:
            from config.ConfigManager import ConfigManager
            modbus_config = ConfigManager().get_modbus_config(site_index=config.get('site_index', 1))
        super().__init__(model, config, modbus_config=modbus_config)

        self.base_pcb_count = 0
        self.max_pcb_in_tray = 0
        self.right_pcb = 0
        self.error_pcb = 0

        # 阶段三：轨迹事件管理器（PCB正反面归一化为同一语义类，
        # 翻面不产生 enter/leave 事件，详见教学文档 3.8 节）
        self.track_mgr = TrackEventManager(
            min_age_frames=self._cfg_int('track_min_age_frames', 3),
            max_lost_frames=self._cfg_int('track_max_lost_frames', 15),
            class_alias={'PCB-Front': 'PCB', 'PCB-Back': 'PCB'},
        )
        self.track_mgr.set_names(getattr(self.model, 'names', None))
        # READY时刻的已有PCB轨迹基线（基线之外的新轨迹才是真取板）
        self._baseline_track_ids = set()
        # 新PCB轨迹enter事件的粘性标志（驻留期/确认期不丢失）
        self._new_pcb_entered = False

        # 关键步骤白名单：只在取板和放置时检查手套
        self.key_glove_check_states = ['PCB_PICK', 'PCB_PLACE']

        self.init_modbus_alarm()

    def _on_reset_signal(self, channel, value):
        if value:
            self.clear_alarm()

    def _trigger_alarm(self):
        self.trigger_alarm()

    def _handle_exception(self, exception, context=""):
        """
        异常处理双通道输出机制
        
        在系统发生异常时，同时将异常信息输出到日志和Modbus通道，
        确保异常信息的完整性和一致性。
        
        :param exception: 异常对象
        :param context: 异常上下文信息
        :return: 异常信息字典
        """
        import traceback
        import sys
        from datetime import datetime
        
        exc_type = type(exception)
        exc_value = exception
        exc_tb = exception.__traceback__
        
        if exc_tb is None:
            tb_list = traceback.format_exception_only(exc_type, exc_value)
        else:
            tb_list = traceback.format_exception(exc_type, exc_value, exc_tb)
        
        traceback_str = ''.join(tb_list)
        
        exception_info = {
            'type': exc_type.__name__,
            'message': str(exc_value),
            'traceback': traceback_str,
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'context': context,
            'state': self.current_state,
            'site_index': self.site_index
        }
        
        error_message = f"站点{self.site_index}异常[{exception_info['timestamp']}]: {context} - {exception_info['type']}: {exception_info['message']}"
        
        LOGGER.error(error_message)
        LOGGER.error(f"异常堆栈:\n{traceback_str}")
        
        try:
            if self.get_output_channel_count() > 0:
                output_channels = self.get_output_channels()
                LOGGER.info(f"异常信号已发送到输出通道: {output_channels}")
        except Exception as channel_error:
            LOGGER.error(f"获取输出通道信息失败: {channel_error}")
        
        return exception_info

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
            counts = self._count_classes(classes_names)
            # 稳定观察层：消除单帧计数抖动（滤波关闭时原样返回）
            counts = self._stabilize_counts(counts)
            total_pcb = counts['pcb_front'] + counts['pcb_back']

            current_pcb_in_tray = self._stabilize_scalar('pcb_in_tray', self._count_pcb_in_tray(results))
            if current_pcb_in_tray > self.max_pcb_in_tray:
                self.max_pcb_in_tray = current_pcb_in_tray

            # 阶段三：消费轨迹事件；tracked=False（无track_id）时降级回计数差分
            tracked = self._update_track_events(results)

            if self._confirm_transition('SETTLE', counts['bottom'] > 0 and self.current_state != 'INIT'):
                process = '初始状态'
                frame = results[0].plot(conf=False)
                # 结算帧在结束当前视频周期之前录制，确保归入当前周期
                self.record_video_frame(frame.copy(), process, is_error=False)
                self._settle_cycle(results)
                self.set_current_step(process)
                self.last_state = self.current_state
                self.last_results = results
                return {'error': error, 'warning': warning, 'process': process, 'frame': frame}

            match self.current_state:
                case 'INIT':
                    # 视频周期从INIT状态开始，覆盖完整作业周期
                    if not self._video_recording:
                        self.start_video_cycle()
                        self.reset_cycle_error_dedup()
                    if self._confirm_transition('INIT->READY', counts['bottom'] == 0 and counts['tray'] > 0):
                        self._enter_state('READY')
                        self.base_pcb_count = total_pcb
                        # 基线快照：含尚未广播的轨迹，防止tray内板稍后误报取板
                        self._baseline_track_ids = self.track_mgr.known_ids('PCB')
                        self._new_pcb_entered = False
                        process = '预备'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info(f"进入预备状态，PCB基数量: {self.base_pcb_count}")

                case 'READY':
                    pick_condition = (self._new_pcb_entered if tracked
                                      else total_pcb > self.base_pcb_count)
                    if self._confirm_transition('READY->PCB_PICK', pick_condition):
                        self._enter_state('PCB_PICK')
                        self._new_pcb_entered = False
                        process = '取PCB板'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info(f"检测到取PCB板，PCB总数: {total_pcb}, 基数量: {self.base_pcb_count}")

                case 'PCB_PICK':
                    if self._confirm_transition('PICK->INSPECT', counts['pcb_front'] > 0 and counts['pcb_back'] > 0):
                        self._enter_state('PCB_INSPECT')
                        process = 'PCB目检'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("检测到PCB目检")

                case 'PCB_INSPECT':
                    if self._confirm_transition('INSPECT->PLACE', self._check_place_condition(results)):
                        self._enter_state('PCB_PLACE')
                        process = '放置PCB板'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        self.base_pcb_count=total_pcb
                        LOGGER.info("检测到放置PCB板")
                        # 关键步骤检查手套
                        error, warning = self._check_glove_at_key_step(classes_names, results)

                case 'PCB_PLACE':
                    pick_condition = (self._new_pcb_entered if tracked
                                      else total_pcb > self.base_pcb_count)
                    if self._confirm_transition('PLACE->PICK', pick_condition):
                        self._enter_state('PCB_PICK')
                        self._new_pcb_entered = False
                        process = '取PCB板'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info(f"循环取PCB板，PCB总数: {total_pcb}")
                        # 关键步骤检查手套
                        error, warning = self._check_glove_at_key_step(classes_names, results)

            state_changed = (self.current_state != self.last_state)
            if state_changed and process:
                if self.current_state == 'PCB_PLACE':
                    self.right_pcb += 1
                self.last_state = self.current_state

            self.last_results = results
            # 每帧自动录制（补帧+增强水印）
            self._auto_record_frame(results, process, bool(error), error or warning)
            return {
                'error': error,
                'warning': warning,
                'process': process,
                'frame': frame,
                'max_pcb_in_tray': self.max_pcb_in_tray
            }

        except Exception as e:
            exception_info = self._handle_exception(e, context="站点1处理流程")
            
            return {
                'error': f'处理异常：{exception_info["message"]}',
                'warning': '',
                'process': '',
                'frame': None,
                'max_pcb_in_tray': 0
            }

    def _settle_cycle(self, results):
        """载具周期结算"""
        skip_count = max(0, self.max_pcb_in_tray - self.right_pcb - self.error_pcb)
        if self.right_pcb+self.error_pcb>self.max_pcb_in_tray:
            self.right_pcb=self.max_pcb_in_tray-self.error_pcb
        has_error = self.current_cycle_has_error or skip_count > 0

        # 根据结算阶段的错误数量和类型生成汇总日志
        error_summary = self.get_cycle_error_summary()
        if error_summary or skip_count > 0:
            summary_parts = []
            if error_summary:
                summary_parts.append(error_summary)
            if skip_count > 0:
                summary_parts.append(f"跳过目检({skip_count}个)")
            LOGGER.warning(f"周期错误汇总 - {', '.join(summary_parts)}")

        LOGGER.info(
            f"载具周期结算 - 最大PCB: {self.max_pcb_in_tray}, "
            f"正确: {self.right_pcb}, 错误: {self.error_pcb}, 跳过目检: {skip_count}"
        )
        self.end_video_cycle(has_error=has_error)
        self.update_stats_fine(correct_count=self.right_pcb, error_count=self.error_pcb+skip_count)

        # 结算后立即启动新视频周期，下一周期从INIT开始录制
        self.start_video_cycle()
        self.reset_cycle_error_dedup()
        self._reset_stable_filters()
        self.transition_guard.reset()
        self.track_mgr.reset()

        self.current_state = 'INIT'
        self.max_pcb_in_tray = 0
        self.base_pcb_count = 0
        self.right_pcb = 0
        self.error_pcb = 0
        self._baseline_track_ids = set()
        self._new_pcb_entered = False

    def _count_classes(self, classes_names):
        return {
            'bottom': classes_names.count('Bottom'),
            'tray': classes_names.count('Tray'),
            'pcb_front': classes_names.count('PCB-Front'),
            'pcb_back': classes_names.count('PCB-Back'),
        }

    def _count_pcb_in_tray(self, results):
        """统计Tray内的PCB数量（带异常处理）"""
        try:
            if not results or len(results) == 0:
                return 0
            result = results[0]
            if not hasattr(result, 'boxes') or result.boxes is None:
                return 0
            boxes = result.boxes
            tray_boxes = []
            pcb_boxes = []
            for i, cls in enumerate(boxes.cls):
                class_name = self.model.names[int(cls)]
                if class_name == 'Tray':
                    tray_boxes.append(boxes.xyxy[i].cpu().numpy())
                elif class_name in ['PCB-Front', 'PCB-Back']:
                    pcb_boxes.append(boxes.xyxy[i].cpu().numpy())
            if not tray_boxes:
                return 0
            pcb_in_tray_count = 0
            for pcb_box in pcb_boxes:
                for tray_box in tray_boxes:
                    if (pcb_box[0] >= tray_box[0] and
                        pcb_box[1] >= tray_box[1] and
                        pcb_box[2] <= tray_box[2] and
                        pcb_box[3] <= tray_box[3]):
                        pcb_in_tray_count += 1
                        break
            return pcb_in_tray_count
        except Exception as e:
            self._handle_exception(e, context="统计Tray内PCB数量")
            return 0

    def _check_pcb_no_glove_intersection(self, results):
        """检查PCB与手套是否无交集（带异常处理）"""
        try:
            if not results or len(results) == 0:
                return False
            result = results[0]
            if not hasattr(result, 'boxes') or result.boxes is None:
                return False
            boxes = result.boxes
            pcb_boxes = []
            glove_boxes = []
            glove_classes = ['PVC-Glove', 'PU-Glove', 'No-Glove', 'No-Finger-Pick']
            for i, cls in enumerate(boxes.cls):
                class_name = self.model.names[int(cls)]
                if class_name in ['PCB-Front', 'PCB-Back']:
                    pcb_boxes.append(boxes.xyxy[i].cpu().numpy())
                elif class_name in glove_classes:
                    glove_boxes.append(boxes.xyxy[i].cpu().numpy())
            if not pcb_boxes:
                return False
            for pcb_box in pcb_boxes:
                for glove_box in glove_boxes:
                    iou = self._calculate_iou(pcb_box, glove_box)
                    if iou > 0.1:
                        return False
            return True
        except Exception as e:
            self._handle_exception(e, context="检查PCB与手套交集")
            return False

    def _check_place_condition(self, results):
        return self._check_pcb_no_glove_intersection(results)

    def _update_track_events(self, results):
        """
        更新轨迹事件管理器并消费 enter 事件（阶段三）

        PCB 轨迹已经 class_alias 归一化，翻面（Front<->Back）不产生事件；
        基线之外的新 PCB 轨迹 enter → 置取板标志，由状态机确认/驻留后消费。

        :return: tracked，本帧是否携带 track_id；
                 False 时调用方应降级回计数差分逻辑（predict模式/旧测试兼容）
        """
        try:
            events, tracked = self.track_mgr.update(results[0])
        except Exception as e:
            LOGGER.warning(f"站点1轨迹事件更新失败，降级为计数逻辑: {e}")
            return False
        for etype, cls, tid in events:
            if etype == 'enter' and cls == 'PCB' and tid not in self._baseline_track_ids:
                if self.current_state in ('READY', 'PCB_PLACE'):
                    self._new_pcb_entered = True
                    LOGGER.info(f"检测到新PCB轨迹(tid={tid})，标记取板事件")
        return tracked

    def reset_state(self):
        super().reset_state()
        self.base_pcb_count = 0
        self.max_pcb_in_tray = 0
        self.right_pcb = 0
        self.error_pcb = 0
        self.track_mgr.reset()
        self._baseline_track_ids = set()
        self._new_pcb_entered = False
        self.clear_alarm()
