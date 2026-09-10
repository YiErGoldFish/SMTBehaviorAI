"""
站点处理器基类 - 简化版
定义所有站点处理器的通用接口和核心逻辑

职责：
1. 状态机管理（current_state, last_state）
2. 步骤状态管理（step_statuses, current_step_index）
3. 统计数据管理（detection_total, detection_correct, detection_error）
4. 视频日志管理（VideoLogger - 按周期录制，异常保留）
5. ModBus设备管理（ModBusManager - 可选的硬件控制接口）
6. 通用工具方法（_extract_classes, _check_glove_violation, _calculate_iou）
"""

from abc import ABC, abstractmethod
from config.LoggerSetting import *
from tools.video_logger import VideoLogger
from tools.ModBusManager import ModBusManager
from tools.site_processors.stable_filter import StableClassFilter, StableCountFilter
from tools.site_processors.transition_guard import TransitionGuard
import threading


class BaseSiteProcessor(ABC):
    """
    站点处理器基类（简化版）
    所有站点处理器都应继承此类并实现process方法
    """

    def __init__(self, model, config, modbus_config=None):
        """
        初始化站点处理器
        :param model: YOLO模型对象
        :param config: 站点配置字典
        :param modbus_config: ModBus配置字典（可选），格式: {'ip': str, 'port': int, 'is_use': bool}
                             如果不传或为None，则从config中的ConfigManager读取（如果有的话）
        """
        self.model = model
        self.config = config
        self.ok_glove_types = config.get('ok_glove', 'OK-Glove')
        self.glove_check_enabled = config.get('glove_check_enabled', True)
        
        self.site_index = config.get('site_index', 1)

        self.current_state = 'INIT'
        self.last_state = 'INIT'
        self.last_results = None

        self.process_list = config.get('process', [])
        self.current_step_index = -1
        self.step_statuses = {}

        self.detection_total = 0
        self.detection_correct = 0
        self.detection_error = 0
        self.current_cycle_has_error = False

        self.ui_callback = None

        self.video_logger = VideoLogger(config)
        self._video_recording = False

        self.modbus = None
        self._input_channels = []
        self._output_channels = []
        
        if modbus_config:
            try:
                self._input_channels = modbus_config.get('input_channels', [0])
                self._output_channels = modbus_config.get('output_channels', [0])
                self.modbus = ModBusManager(modbus_config=modbus_config)
                LOGGER.info(f"ModBus设备管理器已初始化 - 输入通道:{self._input_channels}, 输出通道:{self._output_channels}")
            except Exception as e:
                LOGGER.warning(f"ModBus设备管理器初始化失败（不影响主流程）: {e}")
                self.modbus = None

        self._init_step_statuses()
        
        self._stats_restored = False
        self._modbus_alarm_active = False
        self._alarm_lock = threading.Lock()

        # 错误周期去重：同一视频周期内，同类型错误仅报告一次
        # 避免每帧重复录制错误帧和重复触发 record_error()
        self._cycle_reported_errors = set()   # 已报告的错误类型key集合
        self._cycle_error_counts = {}         # 每种错误类型的帧计数 {error_key: int}

        # ========== 稳定观察层（阶段一时序滤波） ==========
        # 滤除YOLO单帧检测波动：类别存在性迟滞滤波 + 数量滑动窗口众数滤波
        # 参数可通过站点config覆盖（config.ini [sites] 段），
        # 详见 docs/reference/站点算法优化教学文档.md 第1章
        self.stable_filter_enabled = self._cfg_bool('stable_filter_enabled', True)
        self.stable_classes = StableClassFilter(
            enter_frames=self._cfg_int('filter_enter_frames', 3),
            exit_frames=self._cfg_int('filter_exit_frames', 5),
            overrides=self.config.get('filter_overrides') or None,
        )
        self.stable_counts = StableCountFilter(
            window=self._cfg_int('filter_count_window', 7)
        )

        # ========== 阶段二：状态机加固 ==========
        # 迁移确认：条件连续N帧成立才迁移；最短驻留：进入新状态后一段时间内禁止再迁移
        # 参数可通过站点config覆盖（config.ini [sites] 段），
        # 详见 docs/reference/站点算法优化教学文档.md 第2章
        self.transition_guard = TransitionGuard(
            confirm_frames=self._cfg_int('transition_confirm_frames', 3),
            min_dwell_seconds=self._cfg_float('transition_min_dwell', 0.5),
        )

    def restore_stats(self):
        """
        从DataStatsManager恢复当前班次已有的统计数据
        
        场景：软件关闭后重新打开，从Excel读取本班次之前的数据，
        填充到 detection_total/correct/error 中，延续统计。
        
        仅在首次调用时生效，重复调用会被忽略。
        """
        if self._stats_restored:
            return
        
        try:
            from tools.DataStatsManager import SiteDataRecorder
            stats = SiteDataRecorder.get_stats(self.site_index)
            if stats and stats.get('total', 0) > 0:
                self.detection_total = stats['total']
                self.detection_correct = stats['correct']
                self.detection_error = stats['error']
                self._stats_restored = True
                LOGGER.info(
                    f"[{self.__class__.__name__}] 从Excel恢复历史统计 | "
                    f"总计:{self.detection_total} 正确:{self.detection_correct} 错误:{self.detection_error}"
                )
                self._notify_stats_update()
            else:
                self._stats_restored = True
                LOGGER.debug(f"[{self.__class__.__name__}] 当前班次没有已有数据，从零开始统计")
            
            SiteDataRecorder.register_settlement_callback(self._on_shift_settled)
            
        except Exception as e:
            LOGGER.warning(f"恢复历史统计失败（不影响正常统计）: {e}")

    def _on_shift_settled(self):
        """
        班次结算完成后的回调：重置内部统计数据计数器
        
        当 DataStatsManager 完成班次结算（写入Excel并清空缓存）后，
        通过 SiteDataRecorder 通知所有活跃处理器将计数器归零，
        确保新班次从零开始累积数据。
        """
        LOGGER.info(
            f"[{self.__class__.__name__}] 收到班次结算通知，重置计数器 | "
            f"结算前 - 总计:{self.detection_total} 正确:{self.detection_correct} 错误:{self.detection_error}"
        )
        self.detection_total = 0
        self.detection_correct = 0
        self.detection_error = 0
        self._stats_restored = False
        self._notify_stats_update()
        LOGGER.info(
            f"[{self.__class__.__name__}] 计数器已重置归零，新班次从零开始统计"
        )

    def reset_shift_stats(self):
        """
        手动重置当前班次的统计数据计数器（供外部调用）
        
        不触发UI更新，由调用方根据需要决定是否更新UI。
        """
        self.detection_total = 0
        self.detection_correct = 0
        self.detection_error = 0
        self._stats_restored = False
        LOGGER.info(f"[{self.__class__.__name__}] 统计数据计数器已手动重置")

    def set_ui_callback(self, callback):
        """
        设置UI更新回调函数（统一接口）

        :param callback: 回调函数，签名为 callback(event_type, data)
                         event_type: 'step_update' | 'stats_update' | 'message'
                         data: 对应的数据字典或字符串
        """
        self.ui_callback = callback
        LOGGER.debug("设置UI回调函数")

    def _notify_ui(self, event_type, data=None):
        """
        统一通知UI更新

        :param event_type: 事件类型
        :param data: 事件数据
        """
        if self.ui_callback:
            try:
                self.ui_callback(event_type, data)
            except Exception as e:
                LOGGER.error(f"UI回调执行失败: {e}")

    def _init_step_statuses(self):
        """初始化所有步骤状态为normal"""
        self.step_statuses = {i: 'normal' for i in range(len(self.process_list))}

    def set_current_step(self, process_name):
        """
        设置当前步骤并更新UI显示

        :param process_name: 工序名称（如'预备'、'取PCB板'、'初始状态'等）
        """
        step_index = self.get_step_index(process_name)
        if step_index >= 0 or process_name in ('初始状态', '结束'):
            self.current_step_index = step_index
            # 更新步骤UI
            self._update_step_ui()

            # 记录错误标记（如果工序名包含'错误'）
            if '错误' in process_name:
                self.record_error()

            LOGGER.debug(f"当前步骤设置为: {process_name} (索引: {step_index})")

    def _update_step_ui(self):
        """
        根据current_step_index自动计算并更新所有步骤状态

        状态规则：
        - normal: 未开始的步骤（灰色）
        - next: 下一个待执行的步骤（浅蓝色）
        - current: 当前正在执行的步骤（绿色）
        - completed: 已完成的步骤（浅绿色）
        - error: 出错的步骤（红色）
        """
        statuses = []
        for i in range(len(self.process_list)):
            if self.current_step_index == -1:
                # 初始状态：所有步骤都是normal
                statuses.append('normal')
            elif self.current_step_index == 0:
                # 预备状态：第一个步骤是next，其他是normal
                if i == 0:
                    statuses.append('next')
                else:
                    statuses.append('normal')
            else:
                # 其他状态：根据相对位置判断
                if i < self.current_step_index - 1:
                    # 已完成的步骤
                    statuses.append('completed')
                elif i == self.current_step_index - 1:
                    # 当前步骤
                    statuses.append('current')
                elif i == self.current_step_index:
                    # 下一个步骤
                    statuses.append('next')
                else:
                    # 未开始的步骤
                    statuses.append('normal')

        # 更新内部状态
        for i, status in enumerate(statuses):
            self.step_statuses[i] = status

        # 通知UI更新
        self._notify_ui('step_update', {
            'statuses': statuses,
            'current_index': self.current_step_index,
            'process_list': self.process_list
        })

    def get_step_index(self, process_name):
        """
        获取步骤索引

        :param process_name: 工序名称
        :return: 步骤索引 (0-based)，如果未找到返回 -1

        索引规则：
        - '预备' -> 0
        - '初始状态' / '结束' -> -1（重置为初始显示）
        - process_list[0] -> 1
        - process_list[1] -> 2
        - ...
        - 'xxx（错误）' -> 与'xxx'相同索引
        """
        if process_name == '预备':
            return 0
        if process_name in ('初始状态', '结束'):
            return -1

        # 清理错误后缀
        clean_name = process_name.replace('（错误）', '')

        try:
            index = self.process_list.index(clean_name)
            return index + 1  # 因为'预备'占用了索引0
        except ValueError:
            return -1

    def record_error(self):
        """
        标记当前流程有错误
        在检测到违规操作时调用
        """
        self.current_cycle_has_error = True
        LOGGER.info("标记当前流程有错误")

    def check_cycle_error_dedup(self, error_key):
        """
        检查当前周期内该类型错误是否已报告过（去重判断）

        在同一视频周期内，同类型的手套错误（如"未佩戴手套"、"佩戴错误手套"等）
        仅在首次检测到时报告一次，后续帧仅计数，避免重复录制错误帧和
        重复触发 record_error() 导致日志冗余和系统资源浪费。

        :param error_key: 错误类型标识，推荐使用语义化字符串，如：
                          'no_glove' - 未佩戴手套
                          'wrong_glove' - 佩戴错误手套
                          'suspect_glove' - 疑似未正确佩戴
                          'no_finger_pick' - 未使用指套
        :return: (should_report: bool, total_count: int)
                 should_report: True 表示首次出现，应报告（录制错误帧+日志+标记）
                 False 表示已报告过，仅计数
                 total_count: 截至当前帧该类型错误的累计帧数
        """
        count = self._cycle_error_counts.get(error_key, 0) + 1
        self._cycle_error_counts[error_key] = count

        if error_key in self._cycle_reported_errors:
            return False, count

        self._cycle_reported_errors.add(error_key)
        return True, count

    def reset_cycle_error_dedup(self):
        """
        重置错误去重状态，在新的视频周期开始时调用

        清空已报告的错误类型集合和帧计数器，
        确保新周期内各类型错误可以重新报告。
        """
        self._cycle_reported_errors.clear()
        self._cycle_error_counts.clear()

    def get_cycle_error_summary(self):
        """
        获取当前周期的错误汇总信息

        :return: 汇总字符串，如 "未佩戴手套(87帧), 跳过目检(2个)"
                 如果没有错误则返回空字符串
        """
        if not self._cycle_error_counts:
            return ''

        # 错误类型key到中文显示名的映射
        type_names = {
            'no_glove': '未佩戴手套',
            'wrong_glove': '未正确佩戴手套',
            'suspect_glove': '疑似未正确佩戴手套',
            'no_finger_pick': '未使用指套',
        }
        error_parts = []
        for etype, count in self._cycle_error_counts.items():
            name = type_names.get(etype, etype)
            error_parts.append(f"{name}({count}帧)")
        return ', '.join(error_parts)

    def finish_cycle(self, count=1):
        """
        完成一个流程周期，更新统计数据（简单模式）

        这是统计的核心接口，统一了不同站点的统计方式：

        :param count: 本次流程的计数数量
                     - Site3（IC站）：默认1（每个流程计为1次）
                     - Site1/Site5（PCB站）：传入max_pcb_in_tray（按PCB数量统计）

        统计逻辑：
        1. 增加检测总数 (detection_total += count)
        2. 如果流程中有错误 -> 增加错误数 (detection_error += count)
        3. 如果流程正常 -> 增加正确数 (detection_correct += count)
        4. 重置错误标记，准备下一个流程
        5. 计算NG率并通知UI更新
        6. 将本次周期的增量数据传递给DataStatsManager（覆盖式累计）
        """
        had_error = self.current_cycle_has_error

        if had_error:
            self.detection_error += count
            LOGGER.info(f"流程结束（含错误），{count}个计入NG")
            self.trigger_alarm()
        else:
            self.detection_correct += count
            LOGGER.info(f"流程正常完成，{count}个计入OK")

        self.detection_total += count
        self.current_cycle_has_error = False

        self._notify_stats_update()
        
        try:
            from tools.DataStatsManager import SiteDataRecorder
            SiteDataRecorder.record(
                site_index=self.site_index,
                total=self.detection_total,
                correct=self.detection_correct,
                error=self.detection_error
            )
        except Exception as e:
            LOGGER.debug(f"数据统计记录失败（非致命）: {e}")

    def update_stats_fine(self, correct_count=0, error_count=0):
        """
        精细化更新统计数据（高级模式）

        用于需要区分单次流程内不同作业结果的场景（如站点1一个载具周期内多块PCB分别统计）

        :param correct_count: 正确作业数量
        :param error_count: 错误作业数量
        """
        self.detection_total += correct_count + error_count
        self.detection_correct += correct_count
        self.detection_error += error_count
        self.current_cycle_has_error = False

        if error_count > 0:
            self.trigger_alarm()

        LOGGER.info(
            f"精细化统计更新 - 本次正确: {correct_count}, 错误: {error_count}, "
            f"总计: {self.detection_total}, 正确: {self.detection_correct}, 错误: {self.detection_error}"
        )
        self._notify_stats_update()
        
        try:
            from tools.DataStatsManager import SiteDataRecorder
            SiteDataRecorder.record(
                site_index=self.site_index,
                total=self.detection_total,
                correct=self.detection_correct,
                error=self.detection_error
            )
        except Exception as e:
            LOGGER.debug(f"数据统计记录失败（非致命）: {e}")

    def _notify_stats_update(self):
        """计算NG率并通知UI更新统计数据"""
        ng_rate = (self.detection_error / self.detection_total * 100) if self.detection_total > 0 else 0.0
        self._notify_ui('stats_update', {
            'total': self.detection_total,
            'correct': self.detection_correct,
            'error': self.detection_error,
            'ng_rate': round(ng_rate, 2)
        })
        LOGGER.info(
            f"统计数据更新 - 总计: {self.detection_total}, "
            f"正确: {self.detection_correct}, 错误: {self.detection_error}, "
            f"NG率: {ng_rate:.2f}%"
        )

    def mark_step_skipped(self, step_name):
        """
        标记步骤被跳过（用于检测到跳过必要步骤的情况）

        :param step_name: 被跳过的步骤名称
        """
        if step_name in self.process_list:
            step_index = self.process_list.index(step_name)
            self.step_statuses[step_index] = 'error'
            self._update_step_ui()  # 立即更新UI
            LOGGER.warning(f"步骤被跳过: {step_name}")

    @abstractmethod
    def process(self, result_data):
        """
        处理检测结果的主方法（子类必须实现）

        :param result_data: 检测结果字典，包含 'raw_results' 键
        :return: 处理结果字典 {'error': '', 'warning': '', 'process': '', 'frame': None}
        """
        pass

    def _check_glove_violation(self, classes_names):
        """
        通用的手套违规检测逻辑

        :param classes_names: 检测到的类别名称列表
        :return: 违规检测结果字典 {'error': str, 'warning': str}

        检测规则：
        1. No-Glove -> 一定是错误（未佩戴手套）
        2. 无合法手套 + 有违规手套(No-Finger-Pick/Wrong-Glove) -> warning
        3. 有合法手套 + 有违规手套 -> warning（疑似未正确佩戴）
        4. 其他情况 -> 正常

        当 glove_check_enabled 为 False 时，跳过手套检测，直接返回正常
        """
        if not self.glove_check_enabled:
            return {'error': '', 'warning': ''}

        has_no_glove = 'No-Glove' in classes_names
        if has_no_glove:
            return {'error': f'未佩戴规定的{self.ok_glove_types}手套', 'warning': ''}

        has_legal_glove = self.ok_glove_types in classes_names
        violation_types = {'No-Finger-Pick', 'Wrong-Glove'}
        has_violation = any(v in classes_names for v in violation_types)

        if not has_legal_glove and has_violation:
            return {'error': '', 'warning': f'未正确佩戴{self.ok_glove_types}手套'}
        elif has_legal_glove and has_violation:
            return {'error': '', 'warning': f'疑似未正确佩戴{self.ok_glove_types}手套'}

        return {'error': '', 'warning': ''}

    def _check_glove_at_key_step(self, classes_names, results):
        """
        在关键步骤检查手套违规（封装连续帧确认逻辑）

        :param classes_names: 检测到的类别名称列表
        :param results: YOLO检测结果列表（用于录制错误帧）
        :return: (error, warning) 元组

        检测规则：
        1. 检查当前状态是否在 key_glove_check_states 列表中
        2. 如果是关键步骤，调用 _check_glove_violation() 检测
        3. 对 No-Glove 错误应用连续帧确认（避免搬运/翻面瞬间误报）
        4. 确认通过后记录错误并返回
        """
        # 检查是否在关键步骤
        if not hasattr(self, 'key_glove_check_states') or not self.key_glove_check_states:
            return '', ''

        if self.current_state not in self.key_glove_check_states:
            return '', ''

        # 调用通用检测逻辑
        glove_violation = self._check_glove_violation(classes_names)

        if glove_violation['error']:
            # No-Glove 连续帧确认：避免搬运/翻面瞬间的闪烁误报
            if not hasattr(self, '_glove_absent_streak'):
                self._glove_absent_streak = 0
            if not hasattr(self, 'glove_absent_confirm_frames'):
                self.glove_absent_confirm_frames = self._cfg_int('glove_absent_confirm_frames', 8)

            self._glove_absent_streak += 1

            if self._glove_absent_streak >= self.glove_absent_confirm_frames:
                error = glove_violation['error']
                error_type = 'no_glove'
                should_report, _ = self.check_cycle_error_dedup(error_type)

                if should_report:
                    frame = results[0].plot(conf=False)
                    self.record_video_frame(frame.copy(), self.current_state,
                                          is_error=True, error_msg=error)
                    self.record_error()
                    LOGGER.warning(
                        f"站点{self.site_index}检测到NG违规: {error} | 当前状态: {self.current_state}"
                    )
                    return error, ''
        else:
            # 重置连续帧计数
            if hasattr(self, '_glove_absent_streak'):
                self._glove_absent_streak = 0

            if glove_violation['warning']:
                warning = glove_violation['warning']
                warning_type = 'suspect_glove' if '疑似' in warning else 'wrong_glove'
                should_report, _ = self.check_cycle_error_dedup(warning_type)

                if should_report:
                    frame = results[0].plot(conf=False)
                    self.record_video_frame(frame.copy(), self.current_state,
                                          is_error=True, error_msg=warning)
                    return '', warning

        return '', ''

    def _extract_classes(self, results):
        """
        从 YOLO 检测结果中提取类别名称列表
    
        :param results: YOLO检测结果列表
        :return: 类别名称列表（如 ['Tray', 'PCB-Front', 'OK-Glove']）
        """
        if not results or len(results) == 0:
            return []
        if not hasattr(results[0], 'boxes') or results[0].boxes is None:
            return []
        return [self.model.names[int(cls)] for cls in results[0].boxes.cls]
    
    # ========== 稳定观察层（阶段一时序滤波）辅助方法 ==========
    
    def _cfg_int(self, key, default):
        """从站点config读取整数配置项（兼容config.ini的字符串值）"""
        try:
            return int(self.config.get(key, default))
        except (TypeError, ValueError):
            return default
    
    def _cfg_float(self, key, default):
        """从站点config读取浮点配置项（兼容config.ini的字符串值）"""
        try:
            return float(self.config.get(key, default))
        except (TypeError, ValueError):
            return default
    
    def _cfg_bool(self, key, default):
        """从站点config读取布尔配置项（兼容config.ini的字符串值）"""
        value = self.config.get(key, default)
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in ('1', 'true', 'yes', 'on')
        return bool(value)
    
    def _stabilize_counts(self, raw_counts):
        """
        将原始计数字典整体过一遍数量稳定滤波（key即滤波通道名）
    
        站点处理器应消费本方法返回的稳定计数，而不是原始计数，
        以消除±1的计数抖动。滤波关闭时原样返回。
    
        :param raw_counts: {计数键: 原始数量}，如 {'pcb_front': 2, 'tray': 1}
        :return: 同结构的稳定计数字典
        """
        if not self.stable_filter_enabled:
            return raw_counts
        return {k: self.stable_counts.update(k, v) for k, v in raw_counts.items()}
    
    def _stabilize_scalar(self, key, value):
        """
        稳定单个业务合成计数（如"Tray内PCB数"这类几何统计值）
    
        :param key:   滤波通道键（业务合成键，如 'pcb_in_tray'）
        :param value: 本帧原始计数
        :return: 稳定后的计数（滤波关闭时原样返回）
        """
        if not self.stable_filter_enabled:
            return value
        return self.stable_counts.update(key, value)
    
    def _stable_present(self, classes_names):
        """
        返回本帧稳定存在的类别集合（存在性迟滞滤波）
    
        用于替代脆弱的"某类别在classes_names中"单帧判断。
        滤波关闭时返回原始类别集合。每帧只能调用一次。
    
        :param classes_names: 本帧原始类别名列表
        :return: set[str]，当前稳定存在的类别
        """
        if not self.stable_filter_enabled:
            return set(classes_names)
        return self.stable_classes.update(classes_names)
    
    def _reset_stable_filters(self):
        """
        清空稳定滤波器记忆
    
        必须在周期结算（_settle_cycle）与 reset_state() 时调用，
        否则上一周期的滤波记忆会污染下一周期的判定。
        """
        self.stable_classes.reset()
        self.stable_counts.reset()

    # ========== 阶段二：状态机加固辅助方法 ==========

    def _confirm_transition(self, key, condition):
        """
        迁移确认：条件连续N帧成立且不在驻留期内才返回True

        :param key:       迁移标识（建议 '当前状态->目标状态'，各分支需唯一）
        :param condition: 本帧该迁移条件是否成立
        :return: True 表示确认通过，可以执行迁移
        """
        return self.transition_guard.confirm(key, condition)

    def _enter_state(self, new_state):
        """
        切换到新状态并刷新驻留计时（状态迁移统一入口）

        所有"条件确认后的状态赋值"都应使用本方法，
        以保证驻留计时与确认计数被正确重置。
        """
        self.current_state = new_state
        self.transition_guard.on_enter_state()

    def update_transition_guard_config(self, guard_cfg):
        """
        热更新状态机加固参数（GUI配置保存后调用，无需重启检测）

        重建确认器并清空记忆，避免新旧参数下的确认计数混用。

        :param guard_cfg: {'transition_confirm_frames', 'transition_min_dwell'}
        """
        try:
            self.config.update({k: v for k, v in guard_cfg.items() if v is not None})
            self.transition_guard = TransitionGuard(
                confirm_frames=self._cfg_int('transition_confirm_frames', 3),
                min_dwell_seconds=self._cfg_float('transition_min_dwell', 0.5),
            )
            LOGGER.info(f"站点{self.site_index}状态机加固参数已热更新: "
                        f"confirm_frames={self.transition_guard.confirm_frames}, "
                        f"min_dwell={self.transition_guard.min_dwell_seconds}s")
        except Exception as e:
            LOGGER.warning(f"站点{self.site_index}状态机加固参数热更新失败: {e}")

    def update_stable_filter_config(self, filter_cfg):
        """
        热更新稳定滤波参数（GUI配置保存后调用，无需重启检测）

        重建两个滤波器并清空记忆，避免新旧参数下的计数序列混用。

        :param filter_cfg: {'stable_filter_enabled', 'filter_enter_frames',
                            'filter_exit_frames', 'filter_count_window'}
        """
        try:
            self.config.update({k: v for k, v in filter_cfg.items() if v is not None})
            self.stable_filter_enabled = self._cfg_bool('stable_filter_enabled', True)
            self.stable_classes = StableClassFilter(
                enter_frames=self._cfg_int('filter_enter_frames', 3),
                exit_frames=self._cfg_int('filter_exit_frames', 5),
                overrides=self.config.get('filter_overrides') or None,
            )
            self.stable_counts = StableCountFilter(
                window=self._cfg_int('filter_count_window', 7)
            )
            LOGGER.info(f"站点{self.site_index}稳定滤波参数已热更新: enabled={self.stable_filter_enabled}, "
                        f"enter={self._cfg_int('filter_enter_frames', 3)}, exit={self._cfg_int('filter_exit_frames', 5)}, "
                        f"window={self._cfg_int('filter_count_window', 7)}")
        except Exception as e:
            LOGGER.warning(f"站点{self.site_index}稳定滤波参数热更新失败: {e}")

    def start_video_cycle(self):
        """
        开始一个新的视频录制周期
        在进入预备状态或新流程开始时调用
        """
        if self.video_logger.start_cycle():
            self._video_recording = True
            LOGGER.debug("视频录制周期已开始")
        else:
            LOGGER.warning("视频录制周期启动失败")

    def record_video_frame(self, frame, process_name="", is_error=False, error_msg="",
                           detected_classes=None, step_progress="", warning_hint=""):
        """
        录制一帧到当前视频（带增强水印）

        :param frame: 图像帧
        :param process_name: 当前步骤名称
        :param is_error: 是否为错误状态
        :param error_msg: 错误信息
        :param detected_classes: 当前帧检测到的目标列表（如 ['IC', 'clip-open']）
        :param step_progress: 流程进度（如 "3/5"）
        :param warning_hint: 预警信息（如 "目检时间 8s/10s"）
        """
        if not self._video_recording:
            return

        # 更新帧尺寸（首次调用时）
        if frame is not None:
            h, w = frame.shape[:2]
            self.video_logger.update_frame_size(w, h)

        self.video_logger.write_frame(frame, process_name, is_error, error_msg,
                                      detected_classes, step_progress, warning_hint)

    def _auto_record_frame(self, results, process_name="", is_error=False, error_msg="",
                           warning_hint=""):
        """
        每帧自动录制：在 process() 末尾调用，确保每帧都写入视频

        自动提取检测目标列表和流程进度，传入增强水印。
        补帧机制由 VideoLogger 内部处理，确保播放速度接近实时。

        :param results: YOLO检测结果列表
        :param process_name: 当前步骤名称
        :param is_error: 是否为错误状态
        :param error_msg: 错误信息
        :param warning_hint: 预警信息
        """
        if not self._video_recording:
            return

        # 提取当前帧
        frame = None
        if results and len(results) > 0 and hasattr(results[0], 'plot'):
            frame = results[0].plot(conf=False)

        if frame is None:
            return

        # 提取检测目标列表
        detected_classes = self._extract_classes(results) if results else []

        # 计算流程进度
        step_progress = ""
        if self.process_list and self.current_step_index >= 0:
            step_progress = f"{self.current_step_index}/{len(self.process_list)}"

        self.record_video_frame(
            frame, process_name, is_error, error_msg,
            detected_classes=detected_classes,
            step_progress=step_progress,
            warning_hint=warning_hint
        )

    def end_video_cycle(self, has_error=False):
        """
        结束当前视频录制周期

        :param has_error: 本周期是否有错误/异常（有错误则保留视频）
        :return: 保存的视频路径（如果有错误），否则None
        """
        result = self.video_logger.end_cycle(has_error=has_error)
        self._video_recording = False
        return result

    def stop_video_logger(self):
        """强制停止视频录制（用于程序退出等场景）"""
        self.video_logger.force_stop()
        self._video_recording = False

    def _calculate_iou(self, box1, box2):
        """
        计算两个检测框的IOU（交并比）

        :param box1: 检测框1 [x1, y1, x2, y2]
        :param box2: 检测框2 [x1, y1, x2, y2]
        :return: IOU值 (0.0 ~ 1.0)
        """
        x1 = max(box1[0], box2[0])
        y1 = max(box1[1], box2[1])
        x2 = min(box1[2], box2[2])
        y2 = min(box1[3], box2[3])

        intersection = max(0, x2 - x1) * max(0, y2 - y1)
        area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
        area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
        union = area1 + area2 - intersection

        return intersection / union if union > 0 else 0

    def reset_state(self):
        """
        重置处理器状态（在流程结束时或手动重置时调用）
        """
        self.current_state = 'INIT'
        self.last_state = 'INIT'
        self.last_results = None
        self.current_step_index = -1
        self.current_cycle_has_error = False
        self._init_step_statuses()
        self.reset_cycle_error_dedup()
        self._reset_stable_filters()
        self.transition_guard.reset()
        # 停止视频录制（如果有进行中的录制）
        if self._video_recording:
            self.stop_video_logger()
        LOGGER.debug(f"{self.__class__.__name__} 状态已重置")

    # ========== ModBus设备操作便捷方法 ==========

    def has_modbus(self):
        """检查是否已启用ModBus设备管理"""
        return self.modbus is not None and self.modbus.is_enabled

    def update_modbus_config(self, modbus_config):
        """
        动态更新ModBus配置（配置保存后立即生效）
        
        :param modbus_config: 新的ModBus配置字典
        """
        new_is_use = modbus_config.get('is_use', True)
        new_ip = modbus_config.get('ip', self.ip if hasattr(self, 'ip') else '192.168.1.7')
        new_port = modbus_config.get('port', self.port if hasattr(self, 'port') else 8234)
        
        if self.modbus is not None:
            if not new_is_use and self._modbus_alarm_active:
                self.clear_alarm()
            
            self.modbus.update_config(ip=new_ip, port=new_port, is_use=new_is_use)
            LOGGER.info(f"站点{self.site_index} ModBus配置已动态更新: is_use={new_is_use}, {new_ip}:{new_port}")
        elif new_is_use:
            try:
                self._input_channels = modbus_config.get('input_channels', [0])
                self._output_channels = modbus_config.get('output_channels', [0])
                self.modbus = ModBusManager(modbus_config=modbus_config)
                self.init_modbus_alarm()
                LOGGER.info(f"站点{self.site_index} ModBus已动态启用并初始化: {new_ip}:{new_port}")
            except Exception as e:
                LOGGER.warning(f"站点{self.site_index} ModBus动态启用失败: {e}")
        
        if not new_is_use and self._modbus_alarm_active:
            with self._alarm_lock:
                self._modbus_alarm_active = False

    def modbus_connect(self):
        """
        连接ModBus设备
        :return: 是否连接成功
        """
        if not self.has_modbus():
            return False
        return self.modbus.connect()

    def modbus_close(self):
        """关闭ModBus连接"""
        if self.has_modbus():
            self.modbus.close()

    def get_input_channel_count(self):
        """
        获取可用输入通道数量
        
        :return: 输入通道数量
        """
        return len(self._input_channels)

    def get_output_channel_count(self):
        """
        获取可用输出通道数量
        
        :return: 输出通道数量
        """
        return len(self._output_channels)

    def get_input_channels(self):
        """
        获取所有输入通道配置
        
        :return: 输入通道列表
        """
        return self._input_channels.copy()

    def get_output_channels(self):
        """
        获取所有输出通道配置
        
        :return: 输出通道列表
        """
        return self._output_channels.copy()

    def _parse_channel_spec(self, channel_spec, channel_type='output'):
        """
        解析通道规格说明符
        
        :param channel_spec: 通道规格，可以是:
                             - "all": 所有通道
                             - "0", "1", "2"...: 顺序号（从0开始）
                             - int: 直接通道号
                             - list: 通道号列表
        :param channel_type: 通道类型 'input' 或 'output'
        :return: 实际通道号列表
        """
        channels = self._input_channels if channel_type == 'input' else self._output_channels
        
        if not channels:
            LOGGER.warning(f"未配置{channel_type}通道")
            return []
        
        if channel_spec == "all":
            return channels.copy()
        
        if isinstance(channel_spec, int):
            if 0 <= channel_spec < len(channels):
                return [channels[channel_spec]]
            else:
                LOGGER.warning(f"{channel_type}通道顺序号{channel_spec}超出范围(0-{len(channels)-1})")
                return []
        
        if isinstance(channel_spec, str):
            try:
                index = int(channel_spec)
                if 0 <= index < len(channels):
                    return [channels[index]]
                else:
                    LOGGER.warning(f"{channel_type}通道顺序号{index}超出范围(0-{len(channels)-1})")
                    return []
            except ValueError:
                LOGGER.warning(f"无效的通道规格: {channel_spec}")
                return []
        
        if isinstance(channel_spec, list):
            result = []
            for item in channel_spec:
                if isinstance(item, int):
                    if 0 <= item < len(channels):
                        result.append(channels[item])
                elif isinstance(item, str):
                    try:
                        index = int(item)
                        if 0 <= index < len(channels):
                            result.append(channels[index])
                    except ValueError:
                        pass
            return result
        
        LOGGER.warning(f"不支持的通道规格类型: {type(channel_spec)}")
        return []

    def device_output(self, way, flag):
        """
        设备输出控制（写入线圈）

        支持三种调用方式：
        1. 直接通道号: self.device_output(0, True)
        2. 顺序号字符串: self.device_output("0", True) 或 self.device_output("1", False)
        3. 所有通道: self.device_output("all", True)

        :param way: 线圈地址/顺序号/"all"
                    - int: 直接通道号
                    - str: "all"表示所有通道，"0"/"1"表示顺序号
        :param flag: 状态值 (bool) - True=ON, False=OFF
        :return: 是否成功（未启用时返回True，表示模拟成功）
        """
        if not self.has_modbus():
            return True

        actual_channels = self._parse_channel_spec(way, 'output')
        if not actual_channels:
            MODBUS_LOGGER.warning(
                f"[设备输出] 站点{self.site_index} | 通道规格={way} | "
                f"值={'ON' if flag else 'OFF'} | 状态=失败 | 无匹配通道"
            )
            return False

        action = '报警输出' if flag else '报警清除'
        MODBUS_LOGGER.info(
            f"[{action}] 站点{self.site_index} | 通道规格={way} | "
            f"目标通道={actual_channels} | 通道类型=output | "
            f"值={'ON' if flag else 'OFF'} | 通道数量={len(actual_channels)}"
        )

        success = True
        for channel in actual_channels:
            if not self.modbus.output_way(channel, flag):
                success = False

        if not success:
            MODBUS_LOGGER.error(
                f"[{action}] 站点{self.site_index} | 部分通道写入失败 | "
                f"目标通道={actual_channels}"
            )

        return success

    def device_input(self, address=0x0000, count=8):
        """
        读取设备输入状态（离散输入）
        
        使用方式：
            status = self.device_input()  # 读取8个通道状态
            
        :param address: 起始地址
        :param count: 读取数量
        :return: 状态列表 [bool, ...] 或 None（失败时）
                 未启用时返回 [False] * count
        """
        if not self.has_modbus():
            return [False] * count
        return self.modbus.input_way(address, count)

    def device_input_by_channel(self, channel_spec):
        """
        按通道规格读取输入状态
        
        :param channel_spec: 通道规格，可以是:
                             - "all": 所有配置的输入通道
                             - "0", "1", "2"...: 顺序号
                             - int: 直接通道号
        :return: 字典 {通道号: 状态} 或 None（失败时）
        """
        if not self.has_modbus():
            actual_channels = self._parse_channel_spec(channel_spec, 'input')
            return {ch: False for ch in actual_channels}
        
        actual_channels = self._parse_channel_spec(channel_spec, 'input')
        if not actual_channels:
            return None
        
        max_channel = max(actual_channels) + 1
        all_states = self.modbus.input_way(address=0x0000, count=max_channel)
        
        if all_states is None:
            return None
        
        return {ch: all_states[ch] if ch < len(all_states) else False for ch in actual_channels}

    def device_write_register(self, address, value, slave=1):
        """
        写入设备寄存器
        
        :param address: 寄存器地址
        :param value: 写入值
        :param slave: 从站ID
        :return: 是否成功
        """
        if not self.has_modbus():
            return True
        return self.modbus.write_register(address, value, slave)

    def device_read_register(self, address=0, count=1, slave=1):
        """
        读取设备寄存器
        
        :param address: 起始地址
        :param count: 寄存器数量
        :param slave: 从站ID
        :return: 寄存器值列表或None
        """
        if not self.has_modbus():
            return [0] * count
        return self.modbus.read_holding_registers(address, count, slave)

    # ========== ModBus信号监控便捷方法 ==========

    def watch_signal(self, channel, callback, address=0x0000, edge='rising', interval=0.1):
        """
        注册并启动ModBus输入信号监控（边沿检测+回调通知）
        
        后台线程以固定间隔轮询指定通道，信号变化时自动触发回调，
        主流程无需每帧轮询ModBus。
        
        :param channel: 监控的通道规格，可以是:
                       - int: 直接通道号
                       - str: "0"/"1"等顺序号
                       - "all": 监控所有配置的输入通道
        :param callback: 回调函数，签名为 callback(channel: int, value: bool)
        :param address: 离散输入起始地址 (默认0x0000)
        :param edge: 边沿类型 'rising'(上升沿) | 'falling'(下降沿) | 'both'(双边沿)
        :param interval: 轮询间隔（秒），默认0.1秒
        
        使用示例（在子类__init__中）：
            self.watch_signal(0, self._on_trigger_signal, edge='rising')
            self.watch_signal("0", self._on_trigger_signal, edge='rising')
            self.watch_signal("all", self._on_all_signals, edge='both')
        
        回调示例：
            def _on_trigger_signal(self, channel, value):
                if value:
                    self.modbus_signal_received = True
        """
        if not self.has_modbus():
            LOGGER.warning("ModBus未启用，无法注册信号监控")
            return
        
        actual_channels = self._parse_channel_spec(channel, 'input')
        if not actual_channels:
            return
        
        for ch in actual_channels:
            self.modbus.register_signal_callback(ch, callback, address, edge)
            LOGGER.info(f"已注册信号监控 - 通道:{ch}, 边沿:{edge}")
        
        self.modbus.start_signal_monitor(interval)

    def unwatch_signal(self, channel, address=0x0000):
        """
        取消ModBus输入信号监控
        
        :param channel: 通道规格（同watch_signal）
        :param address: 离散输入起始地址
        """
        if not self.has_modbus():
            return
        
        actual_channels = self._parse_channel_spec(channel, 'input')
        for ch in actual_channels:
            self.modbus.unregister_signal_callback(ch, address)

    def stop_signal_monitor(self):
        """停止ModBus信号监控线程"""
        if self.has_modbus():
            self.modbus.stop_signal_monitor()

    def trigger_alarm(self):
        """
        触发ModBus报警输出（停机）

        所有输出通道同时置True，机台停止运行，
        等待操作员处理并按下复位按钮后恢复。
        使用 _alarm_lock 防止重复触发。
        """
        with self._alarm_lock:
            if not self._modbus_alarm_active:
                self._modbus_alarm_active = True
                if self.get_output_channel_count() > 0:
                    MODBUS_LOGGER.warning(
                        f"[触发报警] 站点{self.site_index} | "
                        f"输出通道={self._output_channels} | 通道类型=output | "
                        f"通道数量={len(self._output_channels)} | "
                        f"动作=所有通道置ON | 原因=检测到NG"
                    )
                    self.device_output("all", True)
                else:
                    MODBUS_LOGGER.warning(
                        f"[触发报警] 站点{self.site_index} | 无输出通道配置 | 报警无法输出"
                    )
                LOGGER.warning(f"站点{self.site_index}触发ModBus报警，所有输出通道置True，机台停机")
            else:
                MODBUS_LOGGER.info(
                    f"[触发报警] 站点{self.site_index} | 报警已激活，跳过重复触发"
                )

    def clear_alarm(self):
        """
        清除ModBus报警状态（恢复机台运行）

        所有输出通道同时置False，机台恢复运行。
        """
        with self._alarm_lock:
            if self._modbus_alarm_active:
                self._modbus_alarm_active = False
                if self.get_output_channel_count() > 0:
                    MODBUS_LOGGER.info(
                        f"[清除报警] 站点{self.site_index} | "
                        f"输出通道={self._output_channels} | 通道类型=output | "
                        f"通道数量={len(self._output_channels)} | "
                        f"动作=所有通道置OFF | 原因=复位信号"
                    )
                    self.device_output("all", False)
                else:
                    MODBUS_LOGGER.info(
                        f"[清除报警] 站点{self.site_index} | 无输出通道配置"
                    )
                LOGGER.info(f"站点{self.site_index}清除ModBus报警，所有输出通道置False，机台恢复")
            else:
                MODBUS_LOGGER.debug(
                    f"[清除报警] 站点{self.site_index} | 报警未激活，无需清除"
                )

    def is_alarm_active(self):
        """查询当前报警状态"""
        with self._alarm_lock:
            return self._modbus_alarm_active

    def _on_reset_signal_default(self, channel, value):
        """
        ModBus输入通道上升沿回调（默认复位行为）
        
        收到复位信号后关闭所有报警输出通道，允许机台恢复运行。
        子类可覆盖此方法实现自定义复位逻辑。
        
        :param channel: 通道索引
        :param value: 当前信号值
        """
        if value:
            self.clear_alarm()

    def init_modbus_alarm(self):
        """
        初始化ModBus报警和复位功能
        
        在子类__init__中调用此方法，自动完成：
        1. 连接ModBus设备
        2. 注册输入通道0的上升沿回调（复位信号）
        """
        if not self.has_modbus():
            return False

        connected = self.modbus_connect()
        if connected:
            LOGGER.info(
                f"站点{self.site_index} ModBus已连接，"
                f"输入通道:{self.get_input_channels()}，"
                f"输出通道:{self.get_output_channels()}"
            )
        else:
            LOGGER.warning(
                f"站点{self.site_index} ModBus连接失败！"
                f"报警信号将无法发送到硬件！请检查IP/端口配置。"
            )

        if self.get_input_channel_count() > 0:
            self.watch_signal(
                "0",
                self._on_reset_signal_default,
                edge='rising',
                interval=0.1
            )

        return connected
