"""
站点6处理器 - 投板站-软板
支持步骤流程：初始状态 -> 预备 -> Tray放置 -> FPCB放置 -> 盖cover -> 初始状态(结算)
ModBus控制：错误时输出报警信号停机，收到复位信号后恢复
"""

from .base_processor import BaseSiteProcessor
from config.LoggerSetting import *


class Site6Processor(BaseSiteProcessor):
    """
    投板站-软板处理器
    处理流程：
    1. 初始状态(INIT)：检测到手套（作业者到位）即进入预备
    2. 预备(READY)：Bottom消失且有Tray，说明Tray已放入，进入Tray放置步骤
    3. Tray放置(TRAY_PLACE)：检测到2个FPCB在Tray里面，FPCB放置成功
    4. FPCB放置(FPCB_PLACE)：检测到cover，进入盖cover步骤
    5. 盖cover(COVER)：检测到Bottom重回初始状态，进行结算
    6. 结算：步骤走完且无手套检测错误 -> 正确数+1，否则错误数+1

    ModBus控制：
    - 输出通道：错误时所有通道置True（停机）
    - 输入通道：收到上升沿信号后关闭所有输出恢复
    """

    # 手套/手部类别：任一出现即视为作业者到位，进入预备
    GLOVE_CLASSES = ['PVC-Glove', 'PU-Glove', 'No-Finger-Pick', 'No-Glove']
    REQUIRED_FPCB_COUNT = 2  # Tray内要求的FPCB数量

    def __init__(self, model, config, modbus_config=None):
        if modbus_config is None:
            from config.ConfigManager import ConfigManager
            modbus_config = ConfigManager().get_modbus_config(site_index=config.get('site_index', 6))
        super().__init__(model, config, modbus_config=modbus_config)

        # 关键步骤白名单：只在放置Tray、放置FPCB、盖cover时检查手套
        self.key_glove_check_states = ['TRAY_PLACE', 'FPCB_PLACE', 'COVER']

        # 初始化ModBus报警和复位功能
        self.init_modbus_alarm()

    def process(self, result_data):
        """处理检测结果"""
        try:
            results = result_data.get('raw_results')
            if not results or len(results) == 0:
                return {'error': '', 'warning': '', 'process': '', 'frame': None, 'skip_detected': False}

            if not hasattr(results[0], 'boxes') or results[0].boxes is None:
                return {'error': '', 'warning': '', 'process': '', 'frame': None, 'skip_detected': False}

            error = ""
            warning = ""
            process = ""
            frame = None

            classes_names = self._extract_classes(results)
            counts = self._count_classes(classes_names)
            # 稳定观察层：消除单帧计数抖动（滤波关闭时原样返回）
            counts = self._stabilize_counts(counts)

            # Bottom重回初始状态 -> 结算（仅在Tray已放入后的工作状态生效，
            # INIT/READY阶段Bottom本就可见，不触发结算；条件含状态检查，
            # 防止INIT期间的Bottom计数在确认器中误累积）
            settle_condition = counts['bottom'] > 0 and self.current_state in ('TRAY_PLACE', 'FPCB_PLACE', 'COVER')
            if self._confirm_transition('SETTLE', settle_condition):
                process = '初始状态'
                frame = results[0].plot(conf=False)
                # 结算帧在结束当前视频周期之前录制，确保归入当前周期
                self.record_video_frame(frame.copy(), process, is_error=False)
                self._settle_cycle(results)
                self.set_current_step(process)
                self.last_state = self.current_state
                self.last_results = results
                return {'error': error, 'warning': warning, 'process': process, 'frame': frame, 'skip_detected': False}

            match self.current_state:
                case 'INIT':
                    if self._confirm_transition('INIT->READY', counts['glove'] > 0):
                        self._enter_state('READY')
                        process = '预备'
                        frame = results[0].plot(conf=False)
                        self.start_video_cycle()
                        self.reset_cycle_error_dedup()
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("检测到手套，进入预备状态")

                case 'READY':
                    if self._confirm_transition('READY->TRAY_PLACE', counts['bottom'] == 0 and counts['tray'] > 0):
                        self._enter_state('TRAY_PLACE')
                        process = 'Tray放置'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("Bottom消失且检测到Tray，Tray放置完成")
                        # 关键步骤检查手套
                        error, warning = self._check_glove_at_key_step(classes_names, results)

                case 'TRAY_PLACE':
                    fpcb_in_tray = self._stabilize_scalar('fpcb_in_tray', self._count_fpcb_in_tray(results))
                    if self._confirm_transition('TRAY_PLACE->FPCB_PLACE', fpcb_in_tray >= self.REQUIRED_FPCB_COUNT):
                        self._enter_state('FPCB_PLACE')
                        process = 'FPCB放置'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info(f"检测到{fpcb_in_tray}个FPCB在Tray内，FPCB放置成功")
                        # 关键步骤检查手套
                        error, warning = self._check_glove_at_key_step(classes_names, results)

                case 'FPCB_PLACE':
                    if self._confirm_transition('FPCB_PLACE->COVER', counts['cover'] > 0):
                        self._enter_state('COVER')
                        process = '盖cover'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("检测到cover，盖cover完成")
                        # 关键步骤检查手套
                        error, warning = self._check_glove_at_key_step(classes_names, results)

                case 'COVER':
                    # 等待Bottom重回初始状态触发结算
                    pass

            state_changed = (self.current_state != self.last_state)

            if state_changed and process:
                self.last_state = self.current_state

            self.last_results = results

            # 每帧自动录制（补帧+增强水印）
            self._auto_record_frame(results, process, bool(error), error or warning)

            return {
                'error': error,
                'warning': warning,
                'process': process,
                'frame': frame,
                'skip_detected': False
            }

        except Exception as e:
            LOGGER.error(f"站点6处理异常：{e}", exc_info=True)
            return {
                'error': f'处理异常：{str(e)}',
                'warning': '',
                'process': '',
                'frame': None,
                'skip_detected': False
            }

    def _settle_cycle(self, results):
        """
        周期结算：步骤走完且无错误 -> 正确数+1，否则错误数+1

        COVER状态代表Tray放置/FPCB放置/盖cover三步全部完成；
        未走完步骤即检测到Bottom（Tray被取走），标记为错误周期。
        """
        steps_completed = (self.current_state == 'COVER')
        if not steps_completed:
            error = f'流程未完成即结束（剩余步骤未执行）'
            frame = results[0].plot(conf=False)
            self.record_video_frame(frame.copy(), '结束', is_error=True, error_msg=error)
            self.record_error()
            LOGGER.warning(error)

        # 结算阶段生成错误汇总日志
        error_summary = self.get_cycle_error_summary()
        if error_summary or not steps_completed:
            summary_parts = []
            if not steps_completed:
                summary_parts.append("步骤未完成")
            if error_summary:
                summary_parts.append(error_summary)
            LOGGER.warning(f"周期错误汇总 - {', '.join(summary_parts)}")

        self.end_video_cycle(has_error=self.current_cycle_has_error)
        # finish_cycle内部根据current_cycle_has_error决定正确/错误计数，
        # 错误时自动触发ModBus报警
        self.finish_cycle(count=1)

        self.current_state = 'INIT'
        self._reset_stable_filters()
        self.transition_guard.reset()

    def _count_classes(self, classes_names):
        """统计各类检测对象数量"""
        return {
            'bottom': classes_names.count('Bottom'),
            'tray': classes_names.count('Tray'),
            'fpcb': classes_names.count('FPCB'),
            'cover': classes_names.count('cover'),
            'glove': sum(classes_names.count(c) for c in self.GLOVE_CLASSES),
        }

    def _count_fpcb_in_tray(self, results):
        """统计Tray内的FPCB数量（带异常处理）"""
        try:
            if not results or len(results) == 0:
                return 0
            result = results[0]
            if not hasattr(result, 'boxes') or result.boxes is None:
                return 0
            boxes = result.boxes
            tray_boxes = []
            fpcb_boxes = []
            for i, cls in enumerate(boxes.cls):
                class_name = self.model.names[int(cls)]
                if class_name == 'Tray':
                    tray_boxes.append(boxes.xyxy[i].cpu().numpy())
                elif class_name == 'FPCB':
                    fpcb_boxes.append(boxes.xyxy[i].cpu().numpy())
            if not tray_boxes:
                return 0
            fpcb_in_tray_count = 0
            for fpcb_box in fpcb_boxes:
                for tray_box in tray_boxes:
                    if (fpcb_box[0] >= tray_box[0] and
                        fpcb_box[1] >= tray_box[1] and
                        fpcb_box[2] <= tray_box[2] and
                        fpcb_box[3] <= tray_box[3]):
                        fpcb_in_tray_count += 1
                        break
            return fpcb_in_tray_count
        except Exception as e:
            LOGGER.error(f"统计Tray内FPCB数量异常：{e}", exc_info=True)
            return 0

    def reset_state(self):
        """重置处理器状态"""
        super().reset_state()
        self.clear_alarm()
