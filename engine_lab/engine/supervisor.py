"""
守护进程（Supervisor）
周期巡检各流水线健康状态，不健康时自动重启单条流水线（不影响其他站点）
设计依据：解耦设计评估文档 9.5 节（单进程多流水线 + Supervisor 线程内重启）
"""

import threading
import time

from config.LoggerSetting import LOGGER


class Supervisor(threading.Thread):
    """
    守护线程

    策略：
    - 每 check_interval 秒巡检一次全部流水线
    - 不健康的流水线执行 stop + start 重启
    - 单条流水线每小时最多重启 max_restarts 次，防止故障循环重启风暴
    """

    def __init__(self, engine_core, check_interval=10.0, max_restarts_per_hour=3):
        """
        :param engine_core: EngineCore 实例
        :param check_interval: 巡检间隔（秒）
        :param max_restarts_per_hour: 单条流水线每小时最大重启次数
        """
        super().__init__(name="engine-supervisor", daemon=True)
        self.core = engine_core
        self.check_interval = check_interval
        self.max_restarts = max_restarts_per_hour
        self._running = False

        # 重启记录：site_index -> list[timestamp]（滚动窗口，只保留 1 小时内）
        self._restart_history = {}

    def run(self):
        self._running = True
        LOGGER.info(f"[守护] Supervisor 启动（巡检间隔 {self.check_interval}s）")
        while self._running:
            time.sleep(self.check_interval)
            if not self._running:
                break
            try:
                self._check_all()
            except Exception as e:
                # 守护线程自身异常不能导致退出，记录后继续巡检
                LOGGER.error(f"[守护] 巡检异常: {e}")

    def stop(self):
        """停止守护线程"""
        self._running = False
        LOGGER.info("[守护] Supervisor 停止信号已发送")

    # ====== 内部方法 ======

    def _check_all(self):
        """巡检全部已注册流水线"""
        for site_index, pipeline in list(self.core.pipelines.items()):
            if pipeline.is_healthy():
                continue

            LOGGER.warning(f"[守护] 站点{site_index}流水线不健康，准备重启")
            if not self._allow_restart(site_index):
                LOGGER.error(
                    f"[守护] 站点{site_index}已达每小时重启上限({self.max_restarts}次)，"
                    f"暂停自动重启，请人工介入"
                )
                continue

            success, error_msg = self.core.restart_site(site_index)
            if success:
                LOGGER.info(f"[守护] 站点{site_index}重启成功")
            else:
                LOGGER.error(f"[守护] 站点{site_index}重启失败: {error_msg}")

    def _allow_restart(self, site_index):
        """
        滚动窗口限流：1 小时内重启次数未超上限才允许
        :return: bool
        """
        now = time.time()
        history = self._restart_history.setdefault(site_index, [])
        # 清理 1 小时外的记录
        history[:] = [t for t in history if now - t < 3600]
        if len(history) >= self.max_restarts:
            return False
        history.append(now)
        return True
