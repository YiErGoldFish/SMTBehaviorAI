"""
站点7处理器 - CCD检测站
支持步骤流程：初始状态 -> 预备 -> CCD检测 -> PCB目检 -> PCB过账 -> 初始状态(结算)
ModBus控制：错误时输出报警信号停机，收到复位信号后恢复
"""

from .base_processor import BaseSiteProcessor
from .track_events import TrackEventManager
from config.LoggerSetting import *
import time
from collections import deque


class Site7Processor(BaseSiteProcessor):
    """
    CCD检测站处理器
    处理流程：
    1. 初始状态(INIT)：PCB轨迹出现新的时重置状态，进入预备开始新周期
    2. 预备(READY)：检测到CCD即进入CCD检测步骤
    3. CCD检测(CCD_DETECT)：CCD连续缺席达到 ccd_lost_confirm_frames 帧
       （且PCB仍在场）才进入PCB目检，防止短暂遮挡/检测抖动导致第一步闪变第二步
    4. PCB目检(PCB_INSPECT)：PCB整个轨迹需在画面右下区域停留，
       期间需出现PCB正面和反面，且停留时间不低于 inspect_min_seconds（默认10秒），
       否则判NG；PCB向左"快速递送"进入左下区域（1秒内cx下降超过
       pass_dcx_threshold，默认-0.08）时判定进入PCB过账，
       慢速挪动板子进入左下区域（目检中检查板边）不判过账
    5. PCB过账(PCB_PASS)：PCB离场后进行结算
    6. 结算：步骤走完且无错误 -> 正确数+1，否则错误数+1

    离场/结算判定优先基于轨迹ID：tracked模式以当前PCB轨迹的leave事件为准
    （轨迹管理器已对 max_lost_frames 连续丢失去抖，翻面瞬间漏检不会误判离场），
    避免纯计数缺席窗口过短导致误结算->重复计数；无track_id时降级回计数缺席窗口。

    ModBus控制：
    - 输出通道：错误时所有通道置True（停机）
    - 输入通道：收到上升沿信号后关闭所有输出恢复
    """

    # ========== 画面区域定义（归一化坐标，以PCB检测框中心判定） ==========
    # 右下区域（目检停留区）：cx >= INSPECT_CX_MIN 且 cy >= INSPECT_CY_MIN
    # 左下区域（过账区）：    cx < PASS_CX_MAX  且 cy >= PASS_CY_MIN
    # 阈值依据标准视频标定：目检停留期 PCB 中心 cx≈0.44~0.54 cy≈0.68~0.84；
    #   递送路径因人员习惯/机位差异高度跨度大（site7_test cy≈0.83~0.85，
    #   site7_test1 cy≈0.74~0.77），过账区Y下限放宽到0.70覆盖高位递送；
    #   "快速向左递送"速度条件（pass_dcx_threshold）是过账的主判定，
    #   慢速挪动检查（site7_test 147s, cx≈0.38 cy≈0.79, Δcx≈-0.06）不误触发
    INSPECT_CX_MIN = 0.40
    INSPECT_CY_MIN = 0.65
    PASS_CX_MAX = 0.38
    PASS_CY_MIN = 0.70

    # 全画面空帧（无任何检出）连续多少帧判定为视频信号异常，
    # 冻结滤波器/轨迹/状态机，防止丢帧黑屏把"缺席类"判定误触发
    BLACKOUT_FRAMES = 5

    # PCB_PASS状态下（降级/无track_id模式）认定PCB离场需要的稳定缺席帧数
    # tracked模式走轨迹leave事件，不受此参数影响
    PASS_ABSENT_FRAMES = 25

    def __init__(self, model, config, modbus_config=None):
        if modbus_config is None:
            from config.ConfigManager import ConfigManager
            modbus_config = ConfigManager().get_modbus_config(site_index=config.get('site_index', 7))
        super().__init__(model, config, modbus_config=modbus_config)

        # PCB目检右下区域最短停留时间（秒），低于该值判NG
        self.inspect_min_seconds = self._cfg_float('inspect_min_seconds', 10.0)

        # PCB目检状态下判定"未完成过账即离场"的超时（秒）：
        # PCB最后一次被检出后超过该时长未回归才判NG（容住翻面/搬运断检）
        self.inspect_leave_timeout_seconds = self._cfg_float('inspect_leave_timeout_seconds', 6.0)

        # 过账"快速递送"判定阈值（归一化cx/秒，负=向左）：
        # 仅当PCB中心进入左下过账区且1秒滑动窗口内cx相对窗口最大值下降
        # 超过该幅度（向左快速递送）才判过账；目检中慢速挪动板子进入
        # 过账区（Δcx≈-0.06）不触发。
        # 标定自 tests/test_video/site7_test.mp4：真实过账Δcx≈-0.11~-0.25
        self.pass_dcx_threshold = self._cfg_float('pass_dcx_threshold', -0.08)

        # No-Glove连续帧确认阈值：No-Glove类别连续出现超过该帧数才判NG。
        # 搬运/翻面瞬间手部快速运动时No-Glove会闪烁3~4帧（单帧判定误报），
        # 真实摘手套持续数秒；默认8帧≈0.3s@25fps
        self.glove_absent_confirm_frames = max(1, self._cfg_int('glove_absent_confirm_frames', 8))

        # 关键步骤白名单：只在过账时检查手套
        self.key_glove_check_states = ['PCB_PASS']

        # CCD消失迁移到PCB目检所需的连续缺席帧数（独立于全局迁移确认，
        # 全局3帧确认不足以抵御CCD被手遮挡/检测抖动，加严防第一步闪变第二步）
        self.ccd_lost_confirm_frames = max(1, self._cfg_int('ccd_lost_confirm_frames', 10))

        # 单周期整体作业超时（秒）：从预备开始计时，超时强制结算判NG；0=不启用
        self.cycle_timeout_seconds = self._cfg_float('cycle_timeout_seconds', 0.0)

        # leave事件二次确认窗口（[tracking]段共用参数，所有轨迹类站点统一）：
        # TrackEventManager 广播 leave 后（track_max_lost_frames≈0.6s@25fps 触发），
        # PCB可能因手伸入操作/翻面/低置信度短暂漏检后被误判离场，
        # 额外要求 PCB 连续 N 帧未回归 current_ids('PCB') 才结算；
        # 总确认时间 = track_max_lost_frames + leave_confirm_frames
        self.leave_confirm_frames = max(1, self._cfg_int('leave_confirm_frames', 25))

        # 阶段三：轨迹事件管理器（PCB正反面归一化为同一语义类，
        # 翻面不产生 enter/leave 事件；新PCB轨迹 enter 锚定周期开始）
        # 轨迹参数取自 config.ini [tracking] 段（所有站点共用）
        self.track_mgr = TrackEventManager(
            min_age_frames=self._cfg_int('track_min_age_frames', 3),
            max_lost_frames=self._cfg_int('track_max_lost_frames', 15),
            class_alias={'PCB-Front': 'PCB', 'PCB-Back': 'PCB'},
        )
        self.track_mgr.set_names(getattr(self.model, 'names', None))

        self._empty_streak = 0
        self._reset_cycle_vars()

        self.init_modbus_alarm()

    def _reset_cycle_vars(self):
        """重置周期内变量（新周期开始/结算时调用）"""
        self._pcb_track_id = None            # 当前PCB轨迹id（轨迹换ID时跟随最新）
        self._new_pcb_entered = False        # 新PCB轨迹enter事件粘性标志
        self._pcb_track_left = False         # 当前PCB轨迹leave事件标志（tracked模式离场判定）
        self._seen_front = False             # 目检停留期间是否出现过正面
        self._seen_back = False              # 目检停留期间是否出现过反面
        self._inspect_dwell_seconds = 0.0    # 目检右下区域累计停留时长
        self._last_dwell_ts = None           # 上一次处于停留区的时间戳
        self._last_pcb_seen_ts = None        # PCB最后一次被检出的时间戳（目检离场判定基准）
        self._pcb_visited_pass_region = False  # PCB"快速递送"到访过左下过账区标志（粘性）
        self._pcb_cx_history = deque()       # PCB中心cx的1秒滑动窗口（过账快速递送判定）
        self._pass_absent_streak = 0         # PASS状态PCB稳定缺席连续帧数（降级模式）
        self._ccd_absent_streak = 0          # CCD_DETECT状态CCD连续缺席帧数
        self._glove_absent_streak = 0        # No-Glove连续出现帧数（手套缺失确认）
        # leave二次确认窗口计数：leave 标志置位后，PCB 连续 N 帧未回归 current_ids 才结算
        self._leave_confirm_streak = 0
        # 周期开始时间戳（INIT->READY时设置），用于整体作业超时判定
        self._cycle_start_ts = None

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

            # 全画面空帧保护：连续多帧无任何检出视为视频信号异常（丢帧/黑屏），
            # 本帧跳过所有判定（滤波器/轨迹/状态机均冻结），防止缺席类逻辑误触发
            if len(classes_names) == 0:
                self._empty_streak += 1
            else:
                self._empty_streak = 0
            if self._empty_streak >= self.BLACKOUT_FRAMES:
                self._auto_record_frame(results, process, False, '')
                return {'error': '', 'warning': '', 'process': '', 'frame': None, 'skip_detected': False}

            counts = self._count_classes(classes_names)
            # 稳定观察层：消除单帧计数抖动（滤波关闭时原样返回）
            counts = self._stabilize_counts(counts)

            # 阶段三：消费轨迹事件；tracked=False（无track_id）时降级回计数逻辑
            tracked = self._update_track_events(results)

            warning_hint = ""

            # 单周期整体作业超时：从预备开始计时，超时强制结算判NG
            # （兜底"PCB一直停在检查位/人员中途停手"等流程不推进的情况）
            if (self.cycle_timeout_seconds > 0
                    and self.current_state != 'INIT'
                    and self._cycle_start_ts is not None
                    and time.time() - self._cycle_start_ts > self.cycle_timeout_seconds):
                elapsed = time.time() - self._cycle_start_ts
                error = (f'错误：整体作业超时'
                         f'（{elapsed:.0f}s > {self.cycle_timeout_seconds:.0f}s）')
                LOGGER.warning(error)
                self._settle_cycle(results, incomplete_error=error)
                self.set_current_step('初始状态')
                self.last_state = self.current_state
                self.last_results = results
                return {'error': error, 'warning': warning, 'process': '',
                        'frame': frame, 'skip_detected': False}

            match self.current_state:
                case 'INIT':
                    # 新PCB轨迹出现 -> 重置状态进入预备，开始新周期
                    new_pcb = ((self._new_pcb_entered or bool(self.track_mgr.current_ids('PCB')))
                               if tracked else counts['pcb'] > 0)
                    if self._confirm_transition('INIT->READY', new_pcb):
                        self._enter_state('READY')
                        self._new_pcb_entered = False
                        self._cycle_start_ts = time.time()
                        self.start_video_cycle()
                        self.reset_cycle_error_dedup()
                        process = '预备'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.debug("检测到新PCB轨迹，重置状态进入预备")

                case 'READY':
                    if self._confirm_transition('READY->CCD_DETECT', counts['ccd'] > 0):
                        self._enter_state('CCD_DETECT')
                        process = 'CCD检测'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.debug("检测到CCD，进入CCD检测步骤")

                case 'CCD_DETECT':
                    # CCD消失且PCB仍在场 -> PCB目检
                    # 用专用缺席计数加严（ccd_lost_confirm_frames，默认10帧）：
                    # CCD被手遮挡/检测抖动常持续数帧，全局3帧迁移确认易导致
                    # 第一步（CCD检测）闪变第二步（PCB目检）；
                    # 叠加PCB在场条件，防止视频瞬断等造成的CCD单独缺席误判
                    if counts['ccd'] == 0 and counts['pcb'] > 0:
                        self._ccd_absent_streak += 1
                    else:
                        self._ccd_absent_streak = 0
                    if self._confirm_transition(
                            'CCD->INSPECT',
                            self._ccd_absent_streak >= self.ccd_lost_confirm_frames):
                        self._enter_state('PCB_INSPECT')
                        self._last_dwell_ts = None
                        self._last_pcb_seen_ts = time.time()  # 迁移时PCB在场（迁移条件含PCB在场）
                        process = 'PCB目检'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.debug(f"CCD连续缺席{self._ccd_absent_streak}帧，进入PCB目检步骤")

                case 'PCB_INSPECT':
                    pcb_center = self._get_pcb_center(results)
                    in_inspect_region = pcb_center is not None and self._in_inspect_region(pcb_center)
                    in_pass_region = pcb_center is not None and self._in_pass_region(pcb_center)

                    # 过账"快速递送"判定：PCB中心进入左下过账区，且1秒滑动窗口内
                    # cx相对窗口最大值下降超过阈值（向左快速递送）才算过账。
                    # 人员目检中慢速挪动板子进入过账区（Δcx小）不触发，
                    # 防止目检状态下"快进"到过账步骤（实际递送发生在数十秒后）。
                    # PCB漏检帧保留历史（窗口按时间自然过期），
                    # 搬运途中短暂断检不重置位移基准。
                    fast_left_pass = False
                    pass_dcx = None
                    if pcb_center is not None:
                        now = time.time()
                        self._pcb_cx_history.append((now, pcb_center[0]))
                        while self._pcb_cx_history and now - self._pcb_cx_history[0][0] > 1.0:
                            self._pcb_cx_history.popleft()
                        if in_pass_region and self._pcb_cx_history:
                            pass_dcx = pcb_center[0] - max(cx for _, cx in self._pcb_cx_history)
                            fast_left_pass = pass_dcx <= self.pass_dcx_threshold

                    # 过账区到访标志（粘性）：仅记录"快速递送"到访。
                    # 快速过账动作可能仅在过账区停留1帧即放置到画面边缘外，
                    # 记录到访供离场判定时区分"过账后离场"（视为完成）与
                    # "未过账即离场"（判NG）；慢速挪动到访过账区不算过账
                    if fast_left_pass:
                        self._pcb_visited_pass_region = True

                    # 停留计时 + 正反面观察（仅在右下停留区内累计）
                    now = time.time()
                    if in_inspect_region:
                        if self._last_dwell_ts is not None:
                            self._inspect_dwell_seconds += now - self._last_dwell_ts
                        self._last_dwell_ts = now
                        if 'PCB-Front' in classes_names:
                            self._seen_front = True
                        if 'PCB-Back' in classes_names:
                            self._seen_back = True
                    else:
                        self._last_dwell_ts = None

                    warning_hint = (f"目检停留{self._inspect_dwell_seconds:.0f}s/{self.inspect_min_seconds:.0f}s "
                                    f"正面:{'已检' if self._seen_front else '未检'} "
                                    f"反面:{'已检' if self._seen_back else '未检'}")

                    if self._confirm_transition('INSPECT->PASS', fast_left_pass):
                        # PCB向左快速递送进入左下区域 -> 先做目检NG判定，再进入过账步骤
                        self._check_inspect_result(results)
                        self._enter_state('PCB_PASS')
                        process = 'PCB过账'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info(f"PCB向左快速递送进入左下区域"
                                    f"（Δcx={pass_dcx:+.2f}/1s <= {self.pass_dcx_threshold}），"
                                    f"进入PCB过账步骤"
                                    f"（目检停留{self._inspect_dwell_seconds:.1f}s，"
                                    f"正面:{self._seen_front} 反面:{self._seen_back}）")
                    else:
                        # PCB未经过账直接离场 -> 异常终止
                        # 判定基准：PCB最后一次被检出的时间，超过 inspect_leave_timeout_seconds
                        # （默认6s）未回归才判NG。人员目检中拿板翻面、目检->过账搬运途中
                        # 手持遮挡2~4s属正常断检，帧级短窗口（max_lost+confirm≈1.6s）
                        # 会把搬运误判为离场；真离场由该超时兜底，整体40s超时双保险。
                        # 前置条件：PCB至少在目检停留区停留过（dwell>=0.5s）才接受离场NG，
                        # 刚进入目检状态的取板搬运途中不判离场，由整体超时兜底。
                        if counts['pcb'] > 0:
                            self._last_pcb_seen_ts = time.time()
                            pcb_gone = False
                        else:
                            pcb_gone = (self._last_pcb_seen_ts is not None
                                        and time.time() - self._last_pcb_seen_ts
                                        > self.inspect_leave_timeout_seconds)
                        if self._inspect_dwell_seconds < 0.5:
                            pcb_gone = False
                        if pcb_gone:
                            if self._pcb_visited_pass_region:
                                # PCB到访过左下过账区后消失（快速过账动作仅在过账区
                                # 停留1帧即放置到画面边缘外/被遮挡）-> 视为完成过账，
                                # 正常结算（先做目检停留时长/正反面NG判定）
                                self._check_inspect_result(results)
                                self._enter_state('PCB_PASS')
                                process = 'PCB过账'
                                frame = results[0].plot(conf=False)
                                self.record_video_frame(frame.copy(), process, is_error=False)
                                self.set_current_step(process)
                                LOGGER.info(f"PCB到访过账区后离场，视为完成过账"
                                            f"（目检停留{self._inspect_dwell_seconds:.1f}s，"
                                            f"正面:{self._seen_front} 反面:{self._seen_back}）")
                                self._settle_cycle(results)
                                self.set_current_step('初始状态')
                                self.last_state = self.current_state
                                self.last_results = results
                                return {'error': error, 'warning': warning,
                                        'process': process, 'frame': frame,
                                        'skip_detected': False}
                            # 错误帧录制与 record_error 由 _settle_cycle 统一处理
                            error = '错误：PCB未完成目检过账即离场'
                            LOGGER.warning(error)
                            self._settle_cycle(results, incomplete_error=error)
                            self.set_current_step('初始状态')
                            self.last_state = self.current_state
                            self.last_results = results
                            return {'error': error, 'warning': warning, 'process': '',
                                    'frame': frame, 'skip_detected': False}

                case 'PCB_PASS':
                    # PCB离场 -> 结算
                    # tracked模式：与 INSPECT 状态对称，leave 事件置位后再要求 PCB
                    # 连续 LEAVE_CONFIRM_FRAMES 帧未回归 current_ids('PCB') 才结算，
                    # 避免 PCB 在过账区短暂漏检/手伸入取板瞬间触发误结算。
                    # 降级（无track_id）模式用 PASS_ABSENT_FRAMES 缺席窗口兜底
                    if tracked:
                        if self._pcb_track_left and not self.track_mgr.current_ids('PCB'):
                            self._leave_confirm_streak += 1
                            pcb_gone = (self._leave_confirm_streak
                                        >= self.leave_confirm_frames)
                        else:
                            self._leave_confirm_streak = 0
                            pcb_gone = False
                    else:
                        if counts['pcb'] == 0:
                            self._pass_absent_streak += 1
                        else:
                            self._pass_absent_streak = 0
                        pcb_gone = self._pass_absent_streak >= self.PASS_ABSENT_FRAMES
                    if pcb_gone:
                        process = '结束'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        self._settle_cycle(results)

            state_changed = (self.current_state != self.last_state)

            # 关键步骤检查手套（只在进入关键步骤时检查，避免逐帧检查的误报）
            if state_changed and self.current_state in self.key_glove_check_states:
                error, warning = self._check_glove_at_key_step(classes_names, results)

            if state_changed and process:
                self.last_state = self.current_state

            self.last_results = results

            # 每帧自动录制（补帧+增强水印）
            self._auto_record_frame(results, process, bool(error), error or warning,
                                    warning_hint=warning_hint)

            return {
                'error': error,
                'warning': warning,
                'process': process,
                'frame': frame,
                'skip_detected': False
            }

        except Exception as e:
            LOGGER.error(f"站点7处理异常：{e}", exc_info=True)
            return {
                'error': f'处理异常：{str(e)}',
                'warning': '',
                'process': '',
                'frame': None,
                'skip_detected': False
            }

    def _settle_cycle(self, results, incomplete_error=''):
        """
        周期结算：步骤走完且无错误 -> 正确数+1，否则错误数+1

        PCB_PASS状态代表CCD检测/PCB目检/PCB过账三步全部完成；
        incomplete_error非空时表示流程未走完即结束（如目检中PCB直接离场）。
        """
        steps_completed = (self.current_state == 'PCB_PASS')
        if not steps_completed and not incomplete_error:
            incomplete_error = '流程未完成即结束（剩余步骤未执行）'
        if incomplete_error:
            frame = results[0].plot(conf=False)
            self.record_video_frame(frame.copy(), '结束', is_error=True, error_msg=incomplete_error)
            self.record_error()
            LOGGER.warning(incomplete_error)

        # 结算阶段生成错误汇总日志
        error_summary = self.get_cycle_error_summary()
        if error_summary or incomplete_error:
            summary_parts = []
            if incomplete_error:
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
        self.track_mgr.reset()
        self._empty_streak = 0
        self._reset_cycle_vars()

    def _check_inspect_result(self, results):
        """
        目检NG判定（进入过账步骤时执行一次）：
        1. 右下区域停留时间需 >= inspect_min_seconds（默认20秒）
        2. 停留期间需出现PCB正面和反面
        """
        problems = []
        if self._inspect_dwell_seconds < self.inspect_min_seconds:
            problems.append(
                f'错误：PCB目检停留时间不足'
                f'（{self._inspect_dwell_seconds:.1f}s < {self.inspect_min_seconds:.0f}s）')
        if not self._seen_front or not self._seen_back:
            missing = []
            if not self._seen_front:
                missing.append('正面')
            if not self._seen_back:
                missing.append('反面')
            problems.append(f'错误：PCB目检未出现{"、".join(missing)}')

        for err in problems:
            frame = results[0].plot(conf=False)
            self.record_video_frame(frame.copy(), 'PCB目检（错误）', is_error=True, error_msg=err)
            self.record_error()
            LOGGER.warning(f"站点7目检NG: {err}")

    def _in_inspect_region(self, center):
        """PCB中心是否在右下目检停留区"""
        cx, cy = center
        return cx >= self.INSPECT_CX_MIN and cy >= self.INSPECT_CY_MIN

    def _in_pass_region(self, center):
        """PCB中心是否在左下过账区"""
        cx, cy = center
        return cx < self.PASS_CX_MAX and cy >= self.PASS_CY_MIN

    def _get_pcb_center(self, results):
        """
        获取当前PCB检测框中心（归一化坐标），无PCB时返回None

        优先取当前周期跟踪的PCB轨迹对应的框；
        轨迹换ID/降级模式下回退取任意PCB框（单板场景）。
        """
        try:
            result = results[0]
            boxes = getattr(result, 'boxes', None)
            if boxes is None or boxes.cls is None or len(boxes.cls) == 0:
                return None
            h, w = result.orig_shape
            if not w or not h:
                return None
            track_ids = getattr(boxes, 'id', None)
            fallback = None
            for i, cls in enumerate(boxes.cls):
                name = self.model.names[int(cls)]
                if name not in ('PCB-Front', 'PCB-Back'):
                    continue
                x1, y1, x2, y2 = boxes.xyxy[i].tolist()
                center = ((x1 + x2) / 2 / w, (y1 + y2) / 2 / h)
                tid = int(track_ids[i]) if track_ids is not None else None
                if tid is None or self._pcb_track_id is None:
                    return center
                if tid == self._pcb_track_id:
                    return center
                if fallback is None:
                    fallback = center
            return fallback
        except Exception as e:
            LOGGER.error(f"获取PCB中心点异常：{e}", exc_info=True)
            return None

    def _count_classes(self, classes_names):
        """统计各类检测对象数量"""
        return {
            'ccd': classes_names.count('CCD'),
            'pcb': classes_names.count('PCB-Front') + classes_names.count('PCB-Back'),
        }

    def _update_track_events(self, results):
        """
        更新轨迹事件管理器并消费 enter 事件（阶段三）

        PCB 轨迹已 class_alias 归一化，翻面（Front<->Back）不产生事件；
        INIT 状态的新 PCB 轨迹 enter -> 置周期开始标志；
        周期内新 PCB 轨迹 enter -> 采纳为当前PCB（遮挡断轨后重分配ID的容错），
        换轨同时清除离场标志，防止旧轨迹延迟到达的leave误触发结算；
        当前PCB轨迹 leave -> 置离场标志，供 INSPECT/PASS 状态做离场/结算判定
        （leave需连续丢失max_lost_frames帧才广播，天然抵御翻面瞬间漏检）。

        :return: tracked，本帧是否携带 track_id；
                 False 时调用方应降级回计数逻辑（predict模式/旧测试兼容）
        """
        try:
            events, tracked = self.track_mgr.update(results[0])
        except Exception as e:
            LOGGER.warning(f"站点7轨迹事件更新失败，降级为计数逻辑: {e}")
            return False
        for etype, cls, tid in events:
            if etype == 'enter' and cls == 'PCB':
                if self._pcb_track_id != tid:
                    # 换轨（含首次采纳）：旧轨迹的离场标志作废
                    self._pcb_track_left = False
                    self._pcb_track_id = tid
                if self.current_state == 'INIT':
                    self._new_pcb_entered = True
                    LOGGER.debug(f"检测到新PCB轨迹(tid={tid})，标记周期开始事件")
                else:
                    LOGGER.debug(f"PCB轨迹更新(tid={tid})，采纳为当前PCB")
            elif etype == 'leave' and cls == 'PCB':
                # 仅当前PCB轨迹的leave有效；换轨后旧ID的leave忽略
                if self._pcb_track_id is not None and tid == self._pcb_track_id:
                    self._pcb_track_left = True
                    LOGGER.debug(f"当前PCB轨迹离场(tid={tid})")
        return tracked

    def reset_state(self):
        """重置处理器状态"""
        super().reset_state()
        self.track_mgr.reset()
        self._empty_streak = 0
        self._reset_cycle_vars()
        self.clear_alarm()
