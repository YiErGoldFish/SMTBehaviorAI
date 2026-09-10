"""
配置管理模块
负责：读取/保存 config.ini、安全类型转换（防非法值启动崩溃）、开发/打包环境路径自适应
"""

import configparser
import sys
import os
import ast


class ConfigManager:
    """
    管理配置文件，获取各样配置
    支持开发环境和打包环境
    """
    def __init__(self):
        """
        初始化
        """
        self.config = configparser.ConfigParser(interpolation=None)
        self.config_path = self._get_config_path()
        self.config.read(self.config_path, encoding="utf-8")

    # ====== 安全解析辅助方法（防止 config.ini 值非法导致启动崩溃）======
    def _safe_getfloat(self, section, key, fallback):
        try:
            return self.config.getfloat(section, key, fallback=fallback)
        except (ValueError, configparser.Error):
            return fallback

    def _safe_getint(self, section, key, fallback):
        try:
            return self.config.getint(section, key, fallback=fallback)
        except (ValueError, configparser.Error):
            return fallback

    def _safe_getboolean(self, section, key, fallback):
        try:
            return self.config.getboolean(section, key, fallback=fallback)
        except (ValueError, configparser.Error):
            return fallback
    
    def get_app_root(self):
        """
        获取应用根目录
        - 打包环境：可执行文件所在目录
        - 开发环境：项目根目录
        
        config.ini、data/、log/ 等运行时目录均以此为基准解析，
        避免受启动时工作目录影响（快捷方式/开机自启时CWD常常不是程序目录）
        """
        if getattr(sys, 'frozen', False):
            return os.path.dirname(sys.executable)
        
        root = os.path.dirname(os.path.abspath(__file__))
        if os.path.basename(root) == 'config':
            root = os.path.dirname(root)
        return root
    
    def resolve_runtime_path(self, raw_path, default_name):
        """
        把配置中的目录解析为实际可用的绝对路径，并确保目录存在
        
        - 空值/相对路径：基于应用根目录解析
        - 绝对路径：可创建则沿用原配置；不可创建（如配置里遗留了开发机的盘符路径，
          部署到现场机器后该路径不存在）则回退到应用根目录下的同名目录，
          避免数据被写到找不到的位置或直接丢失
        
        :param raw_path: config.ini 中配置的原始路径
        :param default_name: 回退时使用的默认目录名（如 'data'）
        :return: 绝对路径
        """
        candidate = (raw_path or '').strip() or f'./{default_name}'
        if not os.path.isabs(candidate):
            candidate = os.path.join(self.get_app_root(), candidate)
        candidate = os.path.normpath(candidate)
        
        try:
            os.makedirs(candidate, exist_ok=True)
            return candidate
        except OSError:
            pass
        
        fallback_name = os.path.basename(candidate) or default_name
        fallback = os.path.join(self.get_app_root(), fallback_name)
        try:
            os.makedirs(fallback, exist_ok=True)
        except OSError:
            pass
        return fallback
    
    def _get_config_path(self):
        """
        获取配置文件路径
        支持开发环境和打包环境
        """
        return os.path.join(self.get_app_root(), 'config.ini')
    
    def get_model_path(self):
        """
        获取模型路径（已废弃，使用站点特定的模型路径）
        """
        return self.config.get('model_path', 'MODEL_PATH', fallback='')
    
    def get_url(self):
        """
        获取URL
        """
        return self.config.get('url', 'URL', fallback='')
    
    def get_address(self):
        """
        获取地址信息
        """
        return {
            'IP': self.config.get('address', 'IP', fallback=''),
            'PORT': self.config.get('address', 'PORT', fallback=''),
            'RESULT_ADDR': self.config.get('address', 'RESULT_ADDR', fallback='')
        }
    
    def get_site_count(self):
        """
        动态获取配置文件中的站点数量
        通过扫描 [sites] 节中 site{N} 格式的键来确定站点数量
        
        :return: 站点数量
        """
        count = 0
        if 'sites' in self.config.sections():
            for key in self.config['sites']:
                # 匹配 site1, site2, ... 格式的键（排除 site_process1, site_process2 等）
                if key.startswith('site') and key[4:].isdigit():
                    count = max(count, int(key[4:]))
        return count if count > 0 else 1
    
    def get_site_indices(self):
        """
        获取所有站点索引列表（从配置文件动态读取）
        
        :return: 排序后的站点索引列表，如 [1, 2, 3, 4, 5]
        """
        indices = []
        if 'sites' in self.config.sections():
            for key in self.config['sites']:
                if key.startswith('site') and key[4:].isdigit():
                    indices.append(int(key[4:]))
        return sorted(indices) if indices else [1]
    
    def get_sites_config(self):
        """
        获取所有站点配置信息
        动态从配置文件中读取，无需硬编码站点数量
        """
        sites = {}
        if 'sites' in self.config.sections():
            for i in self.get_site_indices():
                site_key = f'site{i}'
                model_key = f'model_path{i}'
                conf_key = f'conf{i}'
                process_key = f'site_process{i}'
                ok_glove_key = f'ok_glove{i}'
                glove_check_key = f'glove_check_enabled{i}'
                sop_key = f'sop{i}'
                
                if site_key in self.config['sites']:
                    site_name = self.config.get('sites', site_key, fallback='').strip()
                    model_path = self.config.get('sites', model_key, fallback='').strip()
                    conf_val = self._safe_getfloat('sites', conf_key, fallback=0.85)
                    process_str = self.config.get('sites', process_key, fallback='[]').strip()
                    ok_glove_str = self.config.get('sites', ok_glove_key, fallback='OK-Glove').strip()
                    sop_str = self.config.get('sites', sop_key, fallback='[]').strip()
                    
                    # 解析工序列表
                    try:
                        process_list = ast.literal_eval(process_str)
                        if not isinstance(process_list, list):
                            process_list = []
                    except:
                        process_list = []
                    
                    # 解析SOP列表
                    try:
                        sop_list = ast.literal_eval(sop_str)
                        if not isinstance(sop_list, list):
                            sop_list = []
                    except:
                        sop_list = []
                    
                    # 解析 ok_glove：统一用 ast.literal_eval 处理（支持 'PVC-Glove' 和 '['OK-Glove']' 两种格式）
                    try:
                        ok_glove = ast.literal_eval(ok_glove_str)
                        if isinstance(ok_glove, list):
                            ok_glove = ok_glove[0] if ok_glove else 'OK-Glove'
                    except:
                        ok_glove = ok_glove_str.strip("'\"[] ")
                    
                    glove_check_enabled = self._safe_getboolean('sites', glove_check_key, fallback=True)

                    # 稳定观察层（阶段一时序滤波）参数，可按站点覆盖
                    stable_filter_enabled = self._safe_getboolean('sites', f'stable_filter_enabled{i}', fallback=True)
                    filter_enter_frames = self._safe_getint('sites', f'filter_enter_frames{i}', fallback=3)
                    filter_exit_frames = self._safe_getint('sites', f'filter_exit_frames{i}', fallback=5)
                    filter_count_window = self._safe_getint('sites', f'filter_count_window{i}', fallback=7)

                    # 状态机加固（阶段二迁移确认+最短驻留）参数，可按站点覆盖
                    transition_confirm_frames = self._safe_getint('sites', f'transition_confirm_frames{i}', fallback=3)
                    transition_min_dwell = self._safe_getfloat('sites', f'transition_min_dwell{i}', fallback=0.5)

                    # IC放置后的按压等待窗口（秒）：窗口内未检出press-IC才判定跳过（站点3使用）
                    press_wait_seconds = self._safe_getfloat('sites', f'press_wait_seconds{i}', fallback=5.0)

                    # PCB目检最短停留时间（秒）：低于该值判NG（站点7使用）
                    inspect_min_seconds = self._safe_getfloat('sites', f'inspect_min_seconds{i}', fallback=15.0)

                    # CCD消失迁移到PCB目检所需的连续缺席帧数（站点7使用，防第一步闪变第二步）
                    ccd_lost_confirm_frames = self._safe_getint('sites', f'ccd_lost_confirm_frames{i}', fallback=10)

                    # 单周期整体作业超时（秒）：超时强制结算判NG；0=不启用
                    cycle_timeout_seconds = self._safe_getfloat('sites', f'cycle_timeout_seconds{i}', fallback=0.0)

                    # PCB目检离场判定超时（秒）：PCB最后检出后超过该时长未回归才判离场NG
                    # （容住目检翻面/搬运断检，站点7使用）
                    inspect_leave_timeout_seconds = self._safe_getfloat('sites', f'inspect_leave_timeout_seconds{i}', fallback=6.0)

                    # 过账"快速递送"判定阈值（归一化cx/秒，负=向左）：PCB中心进入
                    # 左下过账区且1秒内cx下降超过该幅度才判过账（站点7使用）
                    pass_dcx_threshold = self._safe_getfloat('sites', f'pass_dcx_threshold{i}', fallback=-0.08)

                    # No-Glove连续帧确认阈值：No-Glove连续出现超过该帧数才判NG，
                    # 过滤搬运瞬间手部运动导致的类别闪烁（站点7使用）
                    glove_absent_confirm_frames = self._safe_getint('sites', f'glove_absent_confirm_frames{i}', fallback=8)

                    sites[f'site{i}'] = {
                        'name': site_name,
                        'model_path': model_path,
                        'conf': conf_val,
                        'process': process_list,
                        'ok_glove': ok_glove,
                        'glove_check_enabled': glove_check_enabled,
                        'sop': sop_list,
                        'stable_filter_enabled': stable_filter_enabled,
                        'filter_enter_frames': filter_enter_frames,
                        'filter_exit_frames': filter_exit_frames,
                        'filter_count_window': filter_count_window,
                        'transition_confirm_frames': transition_confirm_frames,
                        'transition_min_dwell': transition_min_dwell,
                        'press_wait_seconds': press_wait_seconds,
                        'inspect_min_seconds': inspect_min_seconds,
                        'ccd_lost_confirm_frames': ccd_lost_confirm_frames,
                        'cycle_timeout_seconds': cycle_timeout_seconds,
                        'inspect_leave_timeout_seconds': inspect_leave_timeout_seconds,
                        'pass_dcx_threshold': pass_dcx_threshold,
                        'glove_absent_confirm_frames': glove_absent_confirm_frames
                    }
        return sites
    
    def get_site_config(self, site_index):
        """
        获取指定站点的配置

        :param site_index: 站点索引(1-4)
        """
        sites = self.get_sites_config()
        site_key = f'site{site_index}'
        if site_key in sites:
            config = {
                'name': sites[site_key]['name'],
                'model_path': sites[site_key]['model_path'],
                'conf': sites[site_key].get('conf', 0.85),
                'process': sites[site_key]['process'],
                'ok_glove': sites[site_key].get('ok_glove', 'OK-Glove'),
                'glove_check_enabled': sites[site_key].get('glove_check_enabled', True),
                'sop': sites[site_key].get('sop', []),
                'stable_filter_enabled': sites[site_key].get('stable_filter_enabled', True),
                'filter_enter_frames': sites[site_key].get('filter_enter_frames', 3),
                'filter_exit_frames': sites[site_key].get('filter_exit_frames', 5),
                'filter_count_window': sites[site_key].get('filter_count_window', 7),
                'transition_confirm_frames': sites[site_key].get('transition_confirm_frames', 3),
                'transition_min_dwell': sites[site_key].get('transition_min_dwell', 0.5),
                'press_wait_seconds': sites[site_key].get('press_wait_seconds', 5.0),
                'inspect_min_seconds': sites[site_key].get('inspect_min_seconds', 20.0),
                'ccd_lost_confirm_frames': sites[site_key].get('ccd_lost_confirm_frames', 10),
                'cycle_timeout_seconds': sites[site_key].get('cycle_timeout_seconds', 0.0),
                'inspect_leave_timeout_seconds': sites[site_key].get('inspect_leave_timeout_seconds', 6.0),
                'pass_dcx_threshold': sites[site_key].get('pass_dcx_threshold', -0.08),
                'glove_absent_confirm_frames': sites[site_key].get('glove_absent_confirm_frames', 8),
                'site_index': site_index
            }
        else:
            config = {
                'name': '',
                'model_path': '',
                'conf': 0.85,
                'process': [],
                'ok_glove': 'OK-Glove',
                'glove_check_enabled': True,
                'sop': [],
                'stable_filter_enabled': True,
                'filter_enter_frames': 3,
                'filter_exit_frames': 5,
                'filter_count_window': 7,
                'transition_confirm_frames': 3,
                'transition_min_dwell': 0.5,
                'press_wait_seconds': 5.0,
                'inspect_min_seconds': 20.0,
                'ccd_lost_confirm_frames': 10,
                'cycle_timeout_seconds': 0.0,
                'inspect_leave_timeout_seconds': 6.0,
                'pass_dcx_threshold': -0.08,
                'glove_absent_confirm_frames': 8,
                'site_index': site_index
            }
        # 合并 [tracking] 段的轨迹稳定共用参数（所有站点统一生效，供轨迹类站点读取）
        tracking = self.get_tracking_config()
        config['track_min_age_frames'] = tracking['track_min_age_frames']
        config['track_max_lost_frames'] = tracking['track_max_lost_frames']
        config['leave_confirm_frames'] = tracking['leave_confirm_frames']
        return config
    
    def get_logging_config(self):
        """
        获取日志配置
        
        :return: {'console_level': str, 'file_level': str, 'log_retention_days': int, 'show_confidence': bool}
        """
        return {
            'console_level': self.config.get('logging', 'console_level', fallback='INFO'),
            'file_level': self.config.get('logging', 'file_level', fallback='WARNING'),
            'log_retention_days': self._safe_getint('logging', 'log_retention_days', fallback=30),
            'show_confidence': self._safe_getboolean('logging', 'show_confidence', fallback=True)
        }

    def get_tracking_config(self):
        """
        获取目标跟踪（阶段三）配置

        :return: {'use_track': bool,
                  'track_min_age_frames': int, 'track_max_lost_frames': int,
                  'leave_confirm_frames': int}
        """
        return {
            'use_track': self._safe_getboolean('tracking', 'use_track', fallback=True),
            # 轨迹稳定判定共用参数（所有使用轨迹事件的站点共用）
            'track_min_age_frames': self._safe_getint('tracking', 'track_min_age_frames', fallback=3),
            'track_max_lost_frames': self._safe_getint('tracking', 'track_max_lost_frames', fallback=15),
            'leave_confirm_frames': self._safe_getint('tracking', 'leave_confirm_frames', fallback=25),
        }

    def get_image_paths(self):
        """
        获取警告和错误提示图片路径
        """
        return {
            'warning_image': self.config.get('images', 'WARNING_IMAGE_PATH', fallback='./images/warning.png'),
            'error_image': self.config.get('images', 'ERROR_IMAGE_PATH', fallback='./images/error.png')
        }

    def get_log_paths(self):
        """
        获取日志文件路径配置
        """
        return {
            'text_log': self.config.get('log', 'TEXT_LOG_PATH', fallback='./log/info.log'),
            'video_log': self.config.get('log', 'VIDEO_LOG_PATH', fallback='./log/videos'),
            'video_log_mode': self.config.get('log', 'VIDEO_LOG_MODE', fallback='error'),
            'text_log_retention_days': self._safe_getint('log', 'TEXT_LOG_RETENTION_DAYS', fallback=30),
            'video_log_retention_days': self._safe_getint('log', 'VIDEO_LOG_RETENTION_DAYS', fallback=30),
            'video_cleanup_interval_hours': self._safe_getint('log', 'VIDEO_CLEANUP_INTERVAL_HOURS', fallback=6),
            'per_site_max_mb': self._safe_getint('log', 'PER_SITE_MAX_MB', fallback=2048)
        }
    
    def get_data_config(self):
        """
        获取数据统计配置
        :return: {'data_path': str(绝对路径), 'excel_name': str}
        """
        data_path = self.resolve_runtime_path(
            self.config.get('data', 'data_path', fallback='./data'),
            'data'
        )
        excel_name = self.config.get('data', 'excel_name', fallback='statistics.xlsx')
        
        # 读取各站点sheet名称
        sheets = {}
        for i in self.get_site_indices():
            sheet_key = f'sheet_name{i}'
            sheet_val = self.config.get('data', sheet_key, fallback=f'site_{i}')
            sheets[i] = sheet_val
        
        return {
            'data_path': data_path,
            'excel_name': excel_name,
            'sheets': sheets
        }

    def get_current_site(self):
        """
        获取当前选中的站点索引
        :return: 站点索引(1-4)，默认返回1
        """
        return self._safe_getint('sites', 'current_site', fallback=1)

    def save_current_site(self, site_index):
        """
        保存当前选中的站点索引到配置文件
        :param site_index: 站点索引(1-4)
        """
        if 'sites' not in self.config.sections():
            self.config.add_section('sites')
        self.config.set('sites', 'current_site', str(site_index))
        with open(self.config_path, 'w', encoding='utf-8') as f:
            self.config.write(f)

    def get_all_config(self):
        """
        获取所有配置信息
        """
        return {
            'model_path': self.get_model_path(),
            'url': self.get_url(),
            'address': self.get_address(),
            'sites': self.get_sites_config(),
            'logging': self.get_logging_config(),
            'images': self.get_image_paths(),
            'log': self.get_log_paths()
        }

    def get_modbus_config(self, site_index=None):
        """
        获取ModBus设备配置
        
        :param site_index: 站点索引(1-4)，传入时额外返回该站点的输入/输出通道配置
        :return: {'ip': str, 'port': int, 'is_use': bool, ...}
                 如果传入site_index: 额外包含 'input_channels': list[int], 'output_channels': list[int]
        """
        config = {
            'ip': self.config.get('ModBus', 'ip', fallback='192.168.1.7'),
            'port': self._safe_getint('ModBus', 'port', fallback=8234),
            'is_use': self._safe_getboolean('ModBus', 'is_use', fallback=False)
        }
        
        if site_index is not None:
            input_str = self.config.get('ModBus', f'site{site_index}_input_channel', fallback='[0]')
            output_str = self.config.get('ModBus', f'site{site_index}_output_channel', fallback='[0]')
            
            try:
                input_channels = ast.literal_eval(input_str)
                if not isinstance(input_channels, list):
                    input_channels = [input_channels]
            except:
                input_channels = [0]
            
            try:
                output_channels = ast.literal_eval(output_str)
                if not isinstance(output_channels, list):
                    output_channels = [output_channels]
            except:
                output_channels = [0]
            
            config['input_channels'] = input_channels
            config['output_channels'] = output_channels
            config['input_channel'] = input_channels[0] if input_channels else 0
            config['output_channel'] = output_channels[0] if output_channels else 0
        
        return config
    
    def save_modbus_config(self, ip, port, is_use, site_index=None, input_channels=None, output_channels=None):
        """
        保存ModBus配置到文件
        
        :param ip: IP地址
        :param port: 端口号
        :param is_use: 是否启用
        :param site_index: 站点索引(1-4)，传入时一并保存该站点的通道配置
        :param input_channels: 输入通道列表(如[0, 1])
        :param output_channels: 输出通道列表(如[0])
        """
        if 'ModBus' not in self.config.sections():
            self.config.add_section('ModBus')
        self.config.set('ModBus', 'ip', ip)
        self.config.set('ModBus', 'port', str(port))
        self.config.set('ModBus', 'is_use', str(is_use))
        
        if site_index is not None and input_channels is not None:
            self.config.set('ModBus', f'site{site_index}_input_channel', str(input_channels))
        if site_index is not None and output_channels is not None:
            self.config.set('ModBus', f'site{site_index}_output_channel', str(output_channels))
        
        with open(self.config_path, 'w', encoding='utf-8') as f:
            self.config.write(f)
    
    def get_site_name_mapping(self):
        """
        获取站点名称映射配置
        用于将内部标识符(如"站点1_63")转换为友好名称
        
        :return: dict {内部标识符: 友好名称}
        """
        mapping = {}
        if 'site_name_mapping' in self.config.sections():
            for key in self.config['site_name_mapping']:
                value = self.config.get('site_name_mapping', key, fallback='').strip()
                if value:
                    mapping[key] = value
        return mapping
    
    def reload_config(self):
        """
        重新加载配置文件
        用于实现配置热更新，无需重启服务
        """
        self.config.read(self.config_path, encoding="utf-8")
