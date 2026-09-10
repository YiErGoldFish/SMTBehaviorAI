"""
站点2处理器 - 投板站-类型二
支持步骤流程：初始状态 -> 预备 -> 取PCB板 -> PCB目检 -> 放置PCB板 -> 初始状态(结算)
ModBus控制：错误时输出报警信号停机，收到复位信号后恢复
"""

from .base_processor import BaseSiteProcessor
from .track_events import TrackEventManager
from config.LoggerSetting import *


class Site2Processor(BaseSiteProcessor):
    """
    投板站-类型二处理器
    处理流程：
    1. 初始状态(INIT)：检测到合法手套即进入预备
    2. 预备(READY)：PCB总数相较基数量增加时进入取PCB板
    3. 取PCB板(PCB_PICK)：同时存在PCB_Front和PCB_Back时进入PCB目检
    4. PCB目检(PCB_INSPECT)：PCB总数回到基数量时进入放置PCB板
    5. 放置PCB板(PCB_PLACE)：结算并回到INIT

    ModBus控制：
    - 输出通道：错误时所有通道置True（停机）
    - 输入通道：收到上升沿信号后关闭所有输出恢复
    """

    def __init__(self, model, config, modbus_config=None):
        if modbus_config is None:
            from config.ConfigManager import ConfigManager
            modbus_config = ConfigManager().get_modbus_config(site_index=config.get('site_index', 2))
        super().__init__(model, config, modbus_config=modbus_config)
        self.base_pcb_count = 0
        self.pick_face = None

        # 阶段三：轨迹事件管理器（PCB正反面归一化为同一语义类，
        # 翻面不产生 enter/leave 事件，与站点1一致）
        self.track_mgr = TrackEventManager(
            min_age_frames=self._cfg_int('track_min_age_frames', 3),
            max_lost_frames=self._cfg_int('track_max_lost_frames', 15),
            class_alias={'PCB-Front': 'PCB', 'PCB-Back': 'PCB'},
        )
        self.track_mgr.set_names(getattr(self.model, 'names', None))
        # READY时刻的已有PCB轨迹基线（基线之外的新轨迹才是真取板）
        self._baseline_track_ids = set()
        # PCB轨迹 enter/leave 事件的粘性标志（确认期/驻留期不丢失）
        self._new_pcb_entered = False
        self._pcb_left = False

        # 关键步骤白名单：只在取板和放置时检查手套
        self.key_glove_check_states = ['PCB_PICK', 'PCB_PLACE']

        self.init_modbus_alarm()

    def process(self, result_data):
        """处理检测结果"""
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

            # 阶段三：消费轨迹事件；tracked=False（无track_id）时降级回计数差分
            tracked = self._update_track_events(results)

            match self.current_state:
                case 'INIT':
                    if not self.glove_check_enabled:
                        # 手套检查关闭时，直接进入READY状态（配置分支，无需迁移确认）
                        self._enter_state('READY')
                        self.base_pcb_count = total_pcb
                        self._snapshot_track_baseline()
                        process = '预备'
                        frame = results[0].plot(conf=False)
                        self.start_video_cycle()
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info(f"手套检查已关闭，直接进入预备状态，PCB基数量: {self.base_pcb_count}")
                    elif self._confirm_transition('INIT->READY', self.ok_glove_types in classes_names):
                        self._enter_state('READY')
                        self.base_pcb_count = total_pcb
                        self._snapshot_track_baseline()
                        process = '预备'
                        frame = results[0].plot(conf=False)
                        self.start_video_cycle()
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info(f"进入预备状态，PCB基数量: {self.base_pcb_count}")
                
                case 'READY':
                    # 取板锚点：非基线的 PCB 轨迹已出现（current_ids 即时，
                    # enter 标志兜底；防抖交给迁移确认器）
                    new_pcb = bool(self.track_mgr.current_ids('PCB')
                                   - self._baseline_track_ids)
                    pick_condition = ((self._new_pcb_entered or new_pcb) if tracked
                                      else total_pcb > self.base_pcb_count)
                    if self._confirm_transition('READY->PCB_PICK', pick_condition):
                        self._enter_state('PCB_PICK')
                        self._new_pcb_entered = False
                        self.pick_face = self._get_dominant_face(counts)
                        process = '取PCB板'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info(f"检测到取PCB板，PCB总数: {total_pcb}")
                        # 关键步骤检查手套
                        error, warning = self._check_glove_at_key_step(classes_names, results)
                
                case 'PCB_PICK':
                    other_face = self._get_other_face()
                    # 注：旧写法 counts[other_face.lower()...] 拼出的键 'front'/'back'
                    # 在 _count_classes 中不存在，会招致 KeyError
                    other_face_key = ('pcb_back' if other_face == 'Back' else 'pcb_front')
                    if self._confirm_transition('PICK->INSPECT', bool(other_face and counts[other_face_key] > 0)):
                        self._enter_state('PCB_INSPECT')
                        process = 'PCB目检'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("检测到PCB目检")
                
                case 'PCB_INSPECT':
                    # 放置判定：轨迹模式要求“非基线轨迹 leave 已发生”且“计数已回落”
                    # 同时成立——单用 leave 会被翻面期轨迹换ID的假 leave 误触发，
                    # 单用计数会被目检期遮挡的短暂计数回落误触发
                    place_condition = ((self._pcb_left and total_pcb <= self.base_pcb_count)
                                       if tracked
                                       else total_pcb == self.base_pcb_count)
                    if self._confirm_transition('INSPECT->PLACE', place_condition):
                        self._enter_state('PCB_PLACE')
                        self._pcb_left = False
                        process = '放置完成'
                        frame = results[0].plot(conf=False)
                        self.record_video_frame(frame.copy(), process, is_error=False)
                        self.set_current_step(process)
                        LOGGER.info("检测到放置完成")
                        
                        # 关键步骤检查手套
                        error, warning = self._check_glove_at_key_step(classes_names, results)
                        
                        self.end_video_cycle(has_error=self.current_cycle_has_error)
                        self.finish_cycle(count=1)
                        self.reset_to_init()
            
            state_changed = (self.current_state != self.last_state)
            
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
            LOGGER.error(f"站点2处理异常：{e}", exc_info=True)
            return {
                'error': f'处理异常：{str(e)}',
                'warning': '',
                'process': '',
                'frame': None
            }
    
    def _snapshot_track_baseline(self):
        """READY时刻轨迹基线快照（含尚未广播的轨迹，防止已有PCB稍后误报取板）"""
        self._baseline_track_ids = self.track_mgr.known_ids('PCB')
        self._new_pcb_entered = False
        self._pcb_left = False

    def _update_track_events(self, results):
        """
        更新轨迹事件管理器并消费 enter/leave 事件（阶段三）

        PCB 轨迹已 class_alias 归一化，翻面（Front<->Back）不产生事件；
        基线之外的新 PCB 轨迹 enter → 取板标志（兜底，主判据用 current_ids）；
        基线之外的 PCB 轨迹 leave → 放置标志（需与计数回落同时成立，
        防翻面期轨迹换ID的假 leave 误触发）。

        :return: tracked，本帧是否携带 track_id；
                 False 时调用方应降级回计数差分逻辑（predict模式/旧测试兼容）
        """
        try:
            events, tracked = self.track_mgr.update(results[0])
        except Exception as e:
            LOGGER.warning(f"站点2轨迹事件更新失败，降级为计数逻辑: {e}")
            return False
        for etype, cls, tid in events:
            if cls != 'PCB' or tid in self._baseline_track_ids:
                continue
            if etype == 'enter' and self.current_state == 'READY':
                self._new_pcb_entered = True
                LOGGER.info(f"检测到新PCB轨迹(tid={tid})，标记取板事件")
            elif etype == 'leave' and self.current_state in ('PCB_PICK', 'PCB_INSPECT'):
                self._pcb_left = True
                LOGGER.info(f"PCB轨迹离开(tid={tid})，标记放置事件")
        return tracked

    def _count_classes(self, classes_names):
        """统计各类检测对象数量"""
        return {
            'pcb_front': classes_names.count('PCB-Front'),
            'pcb_back': classes_names.count('PCB-Back'),
        }
    
    def _get_dominant_face(self, counts):
        """获取主要PCB面"""
        if counts['pcb_front'] >= counts['pcb_back']:
            return 'Front'
        return 'Back'
    
    def _get_other_face(self):
        """获取与pick_face相反的面"""
        if self.pick_face == 'Front':
            return 'Back'
        elif self.pick_face == 'Back':
            return 'Front'
        return None
    
    def reset_to_init(self):
        """重置到初始状态"""
        self.current_state = 'INIT'
        self.last_state = 'INIT'
        self.base_pcb_count = 0
        self.pick_face = None
        self.current_step_index = -1
        self.current_cycle_has_error = False
        self._init_step_statuses()
        self._reset_stable_filters()
        self.transition_guard.reset()
        self.track_mgr.reset()
        self._baseline_track_ids = set()
        self._new_pcb_entered = False
        self._pcb_left = False

    def reset_state(self):
        """重置处理器状态"""
        super().reset_state()
        self.base_pcb_count = 0
        self.pick_face = None
        self.track_mgr.reset()
        self._baseline_track_ids = set()
        self._new_pcb_entered = False
        self._pcb_left = False
        self.clear_alarm()
