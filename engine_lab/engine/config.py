"""
引擎实验配置加载器
负责：解析 engine_lab/engine.ini（启用站点、各站点相机URL、守护参数），
     并复用主项目 ConfigManager 读取站点业务配置（模型路径、置信度等）
"""

import configparser
import os

from config.ConfigManager import ConfigManager


class EngineConfig:
    """
    引擎实验配置

    配置分两部分：
    - engine_lab/engine.ini：引擎专属配置（enabled_sites、site_urlN、守护参数）
    - 项目根 config.ini：站点业务配置（通过 ConfigManager 复用，单一事实来源）
    """

    def __init__(self, engine_ini_path):
        """
        :param engine_ini_path: engine.ini 绝对路径
        """
        self.engine_ini_path = engine_ini_path
        self._parser = configparser.ConfigParser(interpolation=None)
        if not os.path.exists(engine_ini_path):
            raise FileNotFoundError(f"引擎配置文件不存在: {engine_ini_path}")
        self._parser.read(engine_ini_path, encoding='utf-8')

        # 复用主项目配置管理器（站点业务配置：模型路径/置信度/工序/滤波参数等）
        self.config_manager = ConfigManager()

    # ====== [engine] 段 ======

    def get_enabled_sites(self):
        """
        获取本引擎实例负责的站点列表
        格式：enabled_sites = 1,3,5
        :return: list[int]
        """
        raw = self._parser.get('engine', 'enabled_sites', fallback='')
        sites = []
        for part in raw.split(','):
            part = part.strip()
            if part.isdigit():
                sites.append(int(part))
        return sites

    def get_site_url(self, site_index):
        """
        获取指定站点的相机 RTSP URL
        说明：主 config.ini [url] 段目前只有单一 URL（GUI 单站点时代的遗留），
        多站点引擎要求各站点独立 URL，实验阶段放在 engine.ini 的 site_urlN 键。
        :param site_index: 站点索引
        :return: str，未配置时返回空字符串
        """
        return self._parser.get('engine', f'site_url{site_index}', fallback='').strip()

    # ====== [supervisor] 段 ======

    def get_supervisor_interval(self):
        """守护巡检间隔（秒）"""
        return self._parser.getfloat('supervisor', 'check_interval', fallback=10.0)

    def get_max_restarts(self):
        """单条流水线每小时最大自动重启次数（防止故障循环重启风暴）"""
        return self._parser.getint('supervisor', 'max_restarts_per_hour', fallback=3)

    # ====== 站点业务配置（复用主项目） ======

    def get_site_business_config(self, site_index):
        """
        获取站点业务配置（模型路径、置信度、工序、手套、滤波参数等）
        :param site_index: 站点索引
        :return: dict，站点不存在时返回 None
        """
        sites = self.config_manager.get_sites_config()
        return sites.get(f'site{site_index}')
