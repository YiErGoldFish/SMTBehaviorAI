"""
引擎核心
按 enabled_sites 配置循环创建并管理多条站点流水线
设计依据：解耦设计评估文档 9.2/9.3 节（可配置站点子集 + 引擎内部架构）
"""

from config.LoggerSetting import LOGGER
from engine.pipeline import SitePipeline


class EngineCore:
    """
    引擎核心：多站点流水线的创建、启动、停止与状态汇总

    用法：
        core = EngineCore(engine_config)
        core.start()     # 按 enabled_sites 循环创建流水线
        ...
        core.stop()      # 逆序停止全部流水线
    """

    def __init__(self, engine_config):
        """
        :param engine_config: EngineConfig 实例
        """
        self.config = engine_config
        self.pipelines = {}  # site_index -> SitePipeline

    def start(self):
        """
        启动所有启用站点的流水线
        单站点启动失败不阻塞其他站点（失败站点由 Supervisor 后续重试）
        :return: dict，{site_index: (success, error_msg)}
        """
        results = {}
        enabled_sites = self.config.get_enabled_sites()
        if not enabled_sites:
            LOGGER.warning("[引擎] enabled_sites 为空，无站点可启动")
            return results

        LOGGER.info(f"[引擎] 准备启动 {len(enabled_sites)} 个站点流水线: {enabled_sites}")
        for site_index in enabled_sites:
            success, error_msg = self.start_site(site_index)
            results[site_index] = (success, error_msg)
        return results

    def start_site(self, site_index):
        """
        启动单个站点流水线（供首次启动与 Supervisor 重启复用）
        :return: (success: bool, error_msg: str)
        """
        # 1. 校验站点业务配置
        site_config = self.config.get_site_business_config(site_index)
        if not site_config:
            msg = f"站点{site_index}在主 config.ini [sites] 段无配置"
            LOGGER.error(f"[引擎] {msg}")
            return False, msg

        # 2. 校验相机 URL
        camera_url = self.config.get_site_url(site_index)
        if not camera_url:
            msg = f"站点{site_index}未配置 site_url{site_index}（engine.ini [engine] 段）"
            LOGGER.error(f"[引擎] {msg}")
            return False, msg

        # 3. 创建并启动流水线
        pipeline = SitePipeline(site_index, site_config, camera_url)
        success, error_msg = pipeline.start()
        if success:
            self.pipelines[site_index] = pipeline
        return success, error_msg

    def restart_site(self, site_index):
        """
        重启单个站点流水线（Supervisor 自愈调用）
        :return: (success: bool, error_msg: str)
        """
        LOGGER.info(f"[引擎] 站点{site_index}重启中...")
        old = self.pipelines.pop(site_index, None)
        if old:
            try:
                old.stop()
            except Exception as e:
                LOGGER.error(f"[引擎] 站点{site_index}旧流水线停止异常（继续重启）: {e}")
        return self.start_site(site_index)

    def stop(self):
        """停止全部流水线（逆序，后启动的先停）"""
        LOGGER.info("[引擎] 停止全部流水线...")
        for site_index in sorted(self.pipelines.keys(), reverse=True):
            pipeline = self.pipelines[site_index]
            try:
                pipeline.stop()
            except Exception as e:
                LOGGER.error(f"[引擎] 站点{site_index}停止异常: {e}")
        self.pipelines.clear()
        LOGGER.info("[引擎] 全部流水线已停止")

    def get_pipeline(self, site_index):
        """获取指定站点流水线，不存在返回 None"""
        return self.pipelines.get(site_index)

    def status(self):
        """汇总全部流水线状态"""
        return {
            'total_sites': len(self.pipelines),
            'healthy_sites': sum(1 for p in self.pipelines.values() if p.is_healthy()),
            'pipelines': {idx: p.status() for idx, p in self.pipelines.items()},
        }
