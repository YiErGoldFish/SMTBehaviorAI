"""
站点3处理器 - Tray盘上IC站
支持步骤流程：初始状态 -> 预备 -> 取tray盘 -> IC放置 -> IC按压 -> IC目检 -> 初始状态(结算)
ModBus控制：错误时输出报警信号停机，收到复位信号后恢复
"""

from .base_processor import BaseSiteProcessor
from .track_events import TrackEventManager
from config.LoggerSetting import *
import time


class Site3Processor(BaseSiteProcessor):
    """
    Tray盘上IC站处理器
    处理流程：
    1. 初始状态(INIT)：检测到clip-open即进入预备
    2. 预备(READY)：检测到cover-IC即进入IC放置
    3. IC放置(IC_PLACE)：检测到press-IC即进入IC按压；
       等待窗口内始终无press-IC且出现"IC+clip-close"才判定跳过IC按压
    4. IC按压(IC_PRESS)：检测到clip-close即进入IC目检
    5. IC目检(IC_INSPECT)：IC消失后结算

    ModBus控制：
    - 输出通道：错误时所有通道置True（停机）
    - 输入通道：收到上升沿信号后关闭所有输出恢复
    """

    def __init__(self, model, config, modbus_config=None):
        if modbus_config is None:
            from config.ConfigManager import ConfigManager
            modbus_config = ConfigManager().get_modbus_config(site_index=config.get('site_index', 3))
        super().__init__(model, config, modbus_config=modbus_config)
        self.has_clip_open = False
        self.has_clip_close = False
        self.inspect_timestamp = None
        self.cover_missing_count = 0
        # IC放置后的按压等待窗口：窗口内未检出press-IC才允许判定跳过
        self.press_wait_seconds = config.get('press_wait_seconds', 5.0)
        self.ic_place_timestamp = None
        self.press_ic_seen = False
        # clip锁存标志只认对应阶段之后的变化，避免周期开头的背景状态污染判定
        self.clip_open_after_place = False
        self.clip_close_after_press = False
        self.ic_press_timestamp = None

        # 阶段三：轨迹事件管理器（cover-IC/press-IC 的 enter 事件锚定动作时刻，
        # IC 的 leave 事件锚定结算时刻；基线排除 READY 前已存在的背景轨迹）
        self.track_mgr = TrackEventManager(
            min_age_frames=self._cfg_int('track_min_age_frames', 3),
            max_lost_frames=self._cfg_int('track_max_lost_frames', 15),
        )
        self.track_mgr.set_names(getattr(self.model, 'names', None))
        # READY时刻的轨迹基线（基线外的新 cover-IC/press-IC 轨迹才是真动作）
        self._baseline_track_ids = set()
        # enter 事件的粘性标志（确认期/驻留期不丢失）
        self._cover_ic_entered = False
        self._press_ic_entered = False

        # 关键步骤白名单：只在IC放置和IC按压时检查手套
        self.key_glove_check_states = ['IC_PLACE', 'IC_PRESS']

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
            # 连带效果：has_clip_open/has_clip_close 锁存标志不再被单帧误检污染
            counts = self._stabilize_counts(counts)

            # 阶段三：消费轨迹事件；tracked=False（无track_id）时降级回计数逻辑
            tracked = self._update_track_events(results)
            
            if counts['clip_open'] > 0:
                self.has_clip_open = True
            if counts['clip_close'] > 0:
                self.has_clip_close = True
            
            match self.current_state:
                case 'INIT':
                    if self._confirm_transition('INIT->READY', self.has_clip_open):
                        self._enter_state('READY')
                        # READY时刻轨迹基线快照：含尚未广播的轨迹，
                        # 之前已存在的 cover-IC/press-IC 属于背景，不算动作
                        self._baseline_track_ids = self.track_mgr.known_ids()
                        self._cover_ic_entered = False
                        self._press_ic_entered = False
                        process = '预备'
                        frame = results[0].plot(conf=False)
                        self.start_video_cycle()
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("检测到clip-open，进入预备状态")
                
                case 'READY':
                    # 放置锚点：非基线的 cover-IC 轨迹已出现（current_ids 比
                    # enter 事件更即时，防抖交给迁移确认器）
                    new_cover_ic = bool(self.track_mgr.current_ids('cover-IC')
                                        - self._baseline_track_ids)
                    place_condition = ((self._cover_ic_entered or new_cover_ic) if tracked
                                       else counts['cover_ic'] > 0)
                    if self._confirm_transition('READY->IC_PLACE', place_condition):
                        self._enter_state('IC_PLACE')
                        self._cover_ic_entered = False
                        # 重置周期内锁存：clip-close只认放置之后的，
                        # 避免周期开头就存在的背景clip-close污染跳过/目检判定
                        self.has_clip_close = False
                        self.ic_place_timestamp = time.time()
                        self.press_ic_seen = False
                        process = 'IC放置'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("检测到IC放置")
                        # 关键步骤检查手套
                        error, warning = self._check_glove_at_key_step(classes_names, results)

                case 'IC_PLACE':
                    # 放置后的clip-open才算本周期新事件（用于后续clip未关闭判定）
                    if counts['clip_open'] > 0:
                        self.clip_open_after_place = True
                    # 按压观测：轨迹模式认非基线 press-IC 轨迹出现，否则认计数存在性
                    new_press_ic = bool(self.track_mgr.current_ids('press-IC')
                                        - self._baseline_track_ids)
                    press_ic_now = ((self._press_ic_entered or new_press_ic) if tracked
                                    else counts['press_ic'] > 0)
                    if press_ic_now:
                        self.press_ic_seen = True
                    if self._confirm_transition('IC_PLACE->IC_PRESS', press_ic_now):
                        self._enter_state('IC_PRESS')
                        self._press_ic_entered = False
                        self.ic_press_timestamp = time.time()
                        process = 'IC按压'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("检测到IC按压")
                        # 关键步骤检查手套
                        error, warning = self._check_glove_at_key_step(classes_names, results)
                    elif (not self.press_ic_seen
                          and self.ic_place_timestamp
                          and time.time() - self.ic_place_timestamp >= self.press_wait_seconds
                          and self._confirm_transition('PLACE->INSPECT_SKIP', counts['ic'] > 0 and self.has_clip_close)):
                        error = '错误：跳过IC按压直接进行IC目检'
                        process = 'IC目检（错误）'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=True, error_msg=error)
                        self.mark_step_skipped('IC按压')
                        self.set_current_step(process)
                        self.record_error()
                        self._enter_state('IC_INSPECT')
                        self.inspect_timestamp = time.time()

                case 'IC_PRESS':
                    # 按压后的clip-close才算本周期新事件
                    if counts['clip_close'] > 0:
                        self.clip_close_after_press = True
                    if self._confirm_transition('PRESS->INSPECT', counts['ic'] > 0 and self.clip_close_after_press):
                        self._enter_state('IC_INSPECT')
                        process = 'IC目检'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        self.inspect_timestamp = time.time()
                        LOGGER.info("检测到IC目检")
                    elif (not self.clip_close_after_press
                          and self.ic_press_timestamp
                          and time.time() - self.ic_press_timestamp >= self.press_wait_seconds
                          and self._confirm_transition('PRESS->INSPECT_ERR', counts['ic'] > 0 and self.clip_open_after_place)):
                        error = '错误：clip未关闭进行IC目检'
                        process = 'IC目检（错误）'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=True, error_msg=error)
                        self.set_current_step(process)
                        self.record_error()
                        self._enter_state('IC_INSPECT')
                        self.inspect_timestamp = time.time()

                case 'IC_INSPECT':
                    # 结算主判据保持计数归零（遮挡期轨迹换ID会产生假 leave，
                    # 故不用 leave 事件作结算依据；稳定滤波+迁移确认已足够防抖）
                    if self._confirm_transition('INSPECT->SETTLE', counts['ic'] == 0):
                        current_time = time.time()
                        if self.inspect_timestamp and (current_time - self.inspect_timestamp) < 10:
                            error = '错误：IC目检时间不足10秒'
                            process = 'IC目检（错误）'
                            frame = results[0].plot(conf=False)
                            self.record_video_frame(frame.copy(), process, is_error=True, error_msg=error)
                            self.set_current_step(process)
                            self.record_error()
                        else:
                            process = '结束'
                            frame = results[0].plot(conf=False)
                            self.record_video_frame(frame.copy(), process, is_error=False)
                            self.set_current_step(process)
                            self._settle_cycle(results)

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
            LOGGER.error(f"站点3处理异常：{e}", exc_info=True)
            return {
                'error': f'处理异常：{str(e)}',
                'warning': '',
                'process': '',
                'frame': None,
                'skip_detected': False
            }

    def _settle_cycle(self, results):
        """流程结算"""
        if self.current_state == 'IC_INSPECT':
            process = '结束'
            self.record_video_frame(results[0].plot(conf=False).copy(), process, is_error=False)
        self.end_video_cycle(has_error=self.current_cycle_has_error)
        self.finish_cycle(count=1)
        self.current_state = 'INIT'
        self.has_clip_open = False
        self.has_clip_close = False
        self.inspect_timestamp = None
        self.cover_missing_count = 0
        self.ic_place_timestamp = None
        self.press_ic_seen = False
        self.clip_open_after_place = False
        self.clip_close_after_press = False
        self.ic_press_timestamp = None
        self._reset_stable_filters()
        self.transition_guard.reset()
        self.track_mgr.reset()
        self._baseline_track_ids = set()
        self._cover_ic_entered = False
        self._press_ic_entered = False

    def _count_classes(self, classes_names):
        """统计各类检测对象数量"""
        return {
            'cover': classes_names.count('cover'),
            'cover_ic': classes_names.count('cover-IC'),
            'press_ic': classes_names.count('press-IC'),
            'ic': classes_names.count('IC'),
            'clip_open': classes_names.count('clip-open'),
            'clip_close': classes_names.count('clip-close'),
        }

    def _update_track_events(self, results):
        """
        更新轨迹事件管理器并消费 enter/leave 事件（阶段三）

        基线之外的新 cover-IC 轨迹 enter → IC放置动作（兜底，主判据用 current_ids）；
        基线之外的新 press-IC 轨迹 enter → IC按压动作（兜底，主判据用 current_ids）。
        注：IC 结算不用 leave 事件——遮挡期轨迹换ID会产生假 leave，
        结算保持计数归零判据（稳定滤波+迁移确认已防抖）。

        :return: tracked，本帧是否携带 track_id；
                 False 时调用方应降级回计数逻辑（predict模式/旧测试兼容）
        """
        try:
            events, tracked = self.track_mgr.update(results[0])
        except Exception as e:
            LOGGER.warning(f"站点3轨迹事件更新失败，降级为计数逻辑: {e}")
            return False
        for etype, cls, tid in events:
            if etype == 'enter' and tid not in self._baseline_track_ids:
                if cls == 'cover-IC' and self.current_state == 'READY':
                    self._cover_ic_entered = True
                    LOGGER.info(f"检测到新cover-IC轨迹(tid={tid})，标记IC放置事件")
                elif cls == 'press-IC' and self.current_state in ('READY', 'IC_PLACE'):
                    self._press_ic_entered = True
                    LOGGER.info(f"检测到新press-IC轨迹(tid={tid})，标记IC按压事件")
        return tracked

    def reset_state(self):
        """重置处理器状态"""
        super().reset_state()
        self.has_clip_open = False
        self.has_clip_close = False
        self.inspect_timestamp = None
        self.cover_missing_count = 0
        self.ic_place_timestamp = None
        self.press_ic_seen = False
        self.clip_open_after_place = False
        self.clip_close_after_press = False
        self.ic_press_timestamp = None
        self.track_mgr.reset()
        self._baseline_track_ids = set()
        self._cover_ic_entered = False
        self._press_ic_entered = False
        self.clear_alarm()
