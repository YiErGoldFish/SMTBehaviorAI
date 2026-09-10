"""
站点5处理器 - 钢网清洗站
支持步骤流程：初始状态 -> 预备 -> 倒酒精 -> 擦拭 -> 吹风 -> 目检 -> 初始状态(结算)
"""

from .base_processor import BaseSiteProcessor
from .track_events import TrackEventManager
from config.LoggerSetting import *
import time


class Site5Processor(BaseSiteProcessor):
    """
    钢网清洗站处理器
    处理流程：
    1. 初始状态(INIT)：Bottom消失且检测到Steel-Front或Steel-Back时进入预备
    2. 预备(READY)：检测到Alcohol-Bottle时进入倒酒精
    3. 倒酒精(ALCOHOL)：检测到Wipe时进入擦拭
    4. 擦拭(WIPE)：统计翻面次数（front→bottom→back 或 back→bottom→front），
       翻面次数<2则判定为NG，检测到Air-Blow时校验并进入吹风
    5. 吹风(AIR_BLOW)：检测到visual-check时进入目检
    6. 目检(INSPECT)：持续检测到Bottom信号60秒后触发结算
    """

    def __init__(self, model, config, modbus_config=None):
        if modbus_config is None:
            from config.ConfigManager import ConfigManager
            modbus_config = ConfigManager().get_modbus_config(site_index=config.get('site_index', 5))
        super().__init__(model, config, modbus_config=modbus_config)
        self.bottom_start_time = None
        self.SETTLE_BOTTOM_DURATION = 60  # Bottom持续检测60秒触发结算

        # 翻面次数跟踪
        self.flip_count = 0                # 翻面次数（front→bottom→back 或 back→bottom→front）
        self.last_wipe_side = None         # 上一次擦拭面 'front'/'back'
        # 擦拭子状态：'wiping'(正在擦拭某面) -> 'flipping'(检测到Bottom翻面中) -> 'wiping'(新面)
        self.wipe_sub_state = 'wiping'
        self.REQUIRED_FLIP_COUNT = 2       # 要求翻面次数

        # 阶段三：轨迹事件管理器（仅用于 Bottom 的 ABORT 判定）
        # READY 入口重置轨迹池：此后出现的 Bottom 一律按新轨迹广播 enter，
        # 避免 INIT 阶段丢失窗口内的 Bottom 轨迹静默恢复导致放弃流程漏判。
        # 工具类目标（酒精瓶/擦拭布/吹风/目检）保持计数存在性判定：
        # 它们可能是常驻背景目标，enter 语义会退化为“周期内出现过”，
        # 削弱工序顺序保障（标准视频中 visual-check 在擦拭阶段就已出现）
        self.track_mgr = TrackEventManager(
            min_age_frames=self._cfg_int('track_min_age_frames', 3),
            max_lost_frames=self._cfg_int('track_max_lost_frames', 15),
        )
        self.track_mgr.set_names(getattr(self.model, 'names', None))
        # Bottom enter 事件的粘性标志（确认期/驻留期不丢失，READY 入口清零）
        self._bottom_entered = False

        # 关键步骤白名单：只在倒酒精、擦拭、吹风时检查手套
        self.key_glove_check_states = ['ALCOHOL', 'WIPE', 'AIR_BLOW']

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
            warning_hint = None
            process = ""
            frame = None

            classes_names = self._extract_classes(results)
            counts = self._count_classes(classes_names)
            # 稳定观察层：消除单帧计数抖动（滤波关闭时原样返回）
            # 连带效果：Steel-Front/Back闪变不再直接干扰翻面计数
            counts = self._stabilize_counts(counts)

            # 阶段三：消费轨迹事件；tracked=False（无track_id）时降级回计数逻辑
            tracked = self._update_track_events(results)

            match self.current_state:
                case 'INIT':
                    if self._confirm_transition('INIT->READY', counts['bottom'] == 0 and (counts['steel_front'] > 0 or counts['steel_back'] > 0)):
                        self._enter_state('READY')
                        # READY 入口重置轨迹池：本周期内 Bottom 的出现一律走新轨迹
                        # enter 事件；同时清空上一周期残留的事件标志
                        self.track_mgr.reset()
                        self._bottom_entered = False
                        process = '预备'
                        frame = results[0].plot(conf=False)
                        self.start_video_cycle()
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("检测到钢网，进入预备状态")

                case 'READY':
                    abort_condition = (self._bottom_entered if tracked
                                       else counts['bottom'] > 0)
                    if self._confirm_transition('READY->ABORT', abort_condition):
                        # Bottom重新出现，操作员放弃流程，结束视频周期不计入统计
                        self._bottom_entered = False
                        process = '初始状态'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.end_video_cycle(has_error=False)
                        self._enter_state('INIT')
                        self._reset_wipe_counters()
                        self._reset_stable_filters()
                        self.bottom_start_time = None
                        LOGGER.info("预备状态检测到Bottom，流程放弃，不计入统计")
                    elif self._confirm_transition('READY->ALCOHOL', counts['alcohol_bottle'] > 0):
                        self._enter_state('ALCOHOL')
                        process = '倒酒精'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("检测到倒酒精")
                        # 关键步骤检查手套
                        error, warning = self._check_glove_at_key_step(classes_names, results)

                case 'ALCOHOL':
                    abort_condition = (self._bottom_entered if tracked
                                       else counts['bottom'] > 0)
                    if self._confirm_transition('ALCOHOL->ABORT', abort_condition):
                        # Bottom重新出现，操作员放弃流程，结束视频周期不计入统计
                        self._bottom_entered = False
                        process = '初始状态'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.end_video_cycle(has_error=False)
                        self._enter_state('INIT')
                        self._reset_wipe_counters()
                        self._reset_stable_filters()
                        self.bottom_start_time = None
                        LOGGER.info("倒酒精状态检测到Bottom，流程放弃，不计入统计")
                    elif self._confirm_transition('ALCOHOL->WIPE', counts['wipe'] > 0):
                        self._enter_state('WIPE')
                        process = '擦拭'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        # 记录首次检测到的面
                        if counts['steel_front'] > 0:
                            self.last_wipe_side = 'front'
                            LOGGER.info("检测到擦拭，首次正面")
                        elif counts['steel_back'] > 0:
                            self.last_wipe_side = 'back'
                            LOGGER.info("检测到擦拭，首次反面")
                        # 关键步骤检查手套
                        error, warning = self._check_glove_at_key_step(classes_names, results)

                case 'WIPE':
                    # 判定当前检测到的面
                    current_side = None
                    if counts['steel_front'] > 0:
                        current_side = 'front'
                    elif counts['steel_back'] > 0:
                        current_side = 'back'

                    # 首次进入WIPE但尚未识别面，补记首次
                    if self.last_wipe_side is None and current_side:
                        self.last_wipe_side = current_side
                        LOGGER.info(f"首次识别到{'正面' if current_side == 'front' else '反面'}擦拭")

                    match self.wipe_sub_state:
                        case 'wiping':
                            # 正在擦拭某面，检测到Bottom说明开始翻面
                            if counts['bottom'] > 0 and current_side is None:
                                self.wipe_sub_state = 'flipping'
                                LOGGER.info("检测到Bottom，进入翻面状态")

                        case 'flipping':
                            # 翻面中，检测到新面 → 完成一次翻面，计数+1
                            if current_side and current_side != self.last_wipe_side:
                                self.flip_count += 1
                                LOGGER.info(f"翻面完成（{'正面→反面' if self.last_wipe_side == 'front' else '反面→正面'}），第{self.flip_count}次翻面")
                                self.last_wipe_side = current_side
                                self.wipe_sub_state = 'wiping'

                    # 检测到吹风，校验翻面次数后转换状态
                    if self._confirm_transition('WIPE->AIR_BLOW', counts['air_blow'] > 0):
                        if self.flip_count < self.REQUIRED_FLIP_COUNT:
                            error = f'翻面次数不足（{self.flip_count}/{self.REQUIRED_FLIP_COUNT}次）'
                            frame = results[0].plot(conf=False)
                            self.record_video_frame(frame.copy(), '擦拭（错误）', is_error=True, error_msg=error)
                            self.record_error()
                            LOGGER.warning(error)

                        self._enter_state('AIR_BLOW')
                        process = '吹风'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("检测到吹风")
                        # 关键步骤检查手套
                        error, warning = self._check_glove_at_key_step(classes_names, results)

                case 'AIR_BLOW':
                    if self._confirm_transition('AIR_BLOW->INSPECT', counts['visual_check'] > 0):
                        self._enter_state('INSPECT')
                        process = '目检'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("检测到目检")

                case 'INSPECT':
                    warning_hint = None
                    if counts['bottom'] > 0:
                        if self.bottom_start_time is None:
                            self.bottom_start_time = time.time()
                        else:
                            elapsed = time.time() - self.bottom_start_time
                            if elapsed >= self.SETTLE_BOTTOM_DURATION:
                                process = '结束'
                                frame = results[0].plot(conf=False)
                                self.record_video_frame(frame.copy(), process, is_error=False)
                                self.set_current_step(process)
                                self._settle_cycle(results)
                            elif 30 <= elapsed < self.SETTLE_BOTTOM_DURATION:
                                warning_hint = f"Bottom持续{int(elapsed)}s/{self.SETTLE_BOTTOM_DURATION}s"
                    else:
                        self.bottom_start_time = None

            state_changed = (self.current_state != self.last_state)
            if state_changed and process:
                self.last_state = self.current_state

            self.last_results = results

            # 每帧自动录制（补帧+增强水印）
            if self.current_state == 'INSPECT' and warning_hint:
                self._auto_record_frame(results, process, bool(error), error or warning, warning_hint=warning_hint)
            else:
                self._auto_record_frame(results, process, bool(error), error or warning)

            return {
                'error': error,
                'warning': warning,
                'process': process,
                'frame': frame,
                'skip_detected': False
            }

        except Exception as e:
            LOGGER.error(f"站点5处理异常：{e}", exc_info=True)
            return {
                'error': f'处理异常：{str(e)}',
                'warning': '',
                'process': '',
                'frame': None,
                'skip_detected': False
            }

    def _settle_cycle(self, results):
        """流程结算"""
        if self.current_state == 'INSPECT':
            process = '结束'
            self.record_video_frame(results[0].plot(conf=False).copy(), process, is_error=False)
        self.end_video_cycle(has_error=self.current_cycle_has_error)
        self.finish_cycle(count=1)
        self.current_state = 'INIT'
        self.bottom_start_time = None
        self._reset_wipe_counters()
        self._reset_stable_filters()
        self.transition_guard.reset()
        self.track_mgr.reset()
        self._bottom_entered = False

    def _count_classes(self, classes_names):
        """统计各类检测对象数量"""
        return {
            'bottom': classes_names.count('Bottom'),
            'steel_front': classes_names.count('Steel-Front'),
            'steel_back': classes_names.count('Steel-Back'),
            'alcohol_bottle': classes_names.count('Alcohol-Bottle'),
            'wipe': classes_names.count('Wipe'),
            'air_blow': classes_names.count('Air-Blow'),
            'visual_check': classes_names.count('visual-check'),
        }

    def _update_track_events(self, results):
        """
        更新轨迹事件管理器并消费 enter 事件（阶段三）

        READY 入口已重置轨迹池，本周期内 Bottom 的稳定出现会广播 enter：
        仅在 READY/ALCOHOL 状态接受（对应 ABORT 语义；翻面期的 Bottom
        出现在 WIPE 状态，不会被误接受）。

        :return: tracked，本帧是否携带 track_id；
                 False 时调用方应降级回计数逻辑（predict模式/旧测试兼容）
        """
        try:
            events, tracked = self.track_mgr.update(results[0])
        except Exception as e:
            LOGGER.warning(f"站点5轨迹事件更新失败，降级为计数逻辑: {e}")
            return False
        for etype, cls, tid in events:
            if etype == 'enter' and cls == 'Bottom' and self.current_state in ('READY', 'ALCOHOL'):
                self._bottom_entered = True
                LOGGER.info(f"检测到Bottom轨迹(tid={tid})，标记载具出现事件")
        return tracked

    def reset_state(self):
        """重置处理器状态"""
        super().reset_state()
        self.bottom_start_time = None
        self._reset_wipe_counters()
        self.track_mgr.reset()
        self._bottom_entered = False

    def _reset_wipe_counters(self):
        """重置翻面计数器"""
        self.flip_count = 0
        self.last_wipe_side = None
        self.wipe_sub_state = 'wiping'
