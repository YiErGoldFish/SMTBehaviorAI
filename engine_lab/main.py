"""
本地检测引擎 - 实验入口（headless，无 GUI）
解耦设计评估 Phase 2 实验实现：QCoreApplication 无窗口事件循环 + 多站点流水线 + Supervisor

运行方式（必须在项目根目录执行，保证 config.ini/model/log 相对路径正确）：
    .venv/Scripts/python.exe engine_lab/main.py
"""

import os
import signal
import sys
from pathlib import Path

# ====== 路径准备（必须在导入主项目模块之前） ======
ENGINE_LAB_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = ENGINE_LAB_DIR.parent
sys.path.insert(0, str(PROJECT_ROOT))   # 主项目模块（tools/config/...）
sys.path.insert(0, str(ENGINE_LAB_DIR)) # 引擎实验模块（engine/...）
os.chdir(PROJECT_ROOT)                  # 工作目录切到项目根：模型/日志/配置均用相对路径

from PySide6.QtCore import QCoreApplication, QTimer  # noqa: E402

from config.LoggerSetting import LOGGER  # noqa: E402
from engine.config import EngineConfig  # noqa: E402
from engine.core import EngineCore  # noqa: E402
from engine.supervisor import Supervisor  # noqa: E402


def main():
    app = QCoreApplication(sys.argv)
    app.setApplicationName("BehaviorEngine-Lab")

    # 1. 加载引擎配置
    engine_ini = ENGINE_LAB_DIR / 'engine.ini'
    engine_config = EngineConfig(str(engine_ini))
    enabled_sites = engine_config.get_enabled_sites()
    LOGGER.info(f"[引擎] 实验引擎启动，启用站点: {enabled_sites}")

    # 2. 启动流水线
    core = EngineCore(engine_config)
    results = core.start()
    for site_index, (success, error_msg) in results.items():
        if success:
            LOGGER.info(f"[引擎] 站点{site_index}启动成功")
        else:
            # 启动失败不退出：交由 Supervisor 后续重试（配置错误类除外）
            LOGGER.error(f"[引擎] 站点{site_index}启动失败: {error_msg}")

    # 3. 启动守护线程
    supervisor = Supervisor(
        core,
        check_interval=engine_config.get_supervisor_interval(),
        max_restarts_per_hour=engine_config.get_max_restarts(),
    )
    supervisor.start()

    # 4. Ctrl+C 优雅退出（QTimer 空转让 Python 有机会处理 Windows 下的信号）
    def _shutdown(*_args):
        LOGGER.info("[引擎] 收到退出信号，开始优雅停止...")
        app.quit()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    _interrupt_timer = QTimer()
    _interrupt_timer.timeout.connect(lambda: None)
    _interrupt_timer.start(200)

    # 5. 退出时清理（顺序：Supervisor → 流水线，遵守停止顺序约定）
    def _cleanup():
        supervisor.stop()
        core.stop()

    app.aboutToQuit.connect(_cleanup)

    LOGGER.info("[引擎] 实验引擎已进入事件循环（Ctrl+C 退出）")
    exit_code = app.exec()
    LOGGER.info("[引擎] 实验引擎已退出")
    return exit_code


if __name__ == '__main__':
    sys.exit(main())
