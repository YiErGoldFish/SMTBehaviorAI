# engine_lab — 本地检测引擎实验工程

解耦设计评估（`docs/reference/解耦设计评估.md`）**Phase 2「检测引擎服务化」** 的实验实现。
本目录是独立实验区，不改动主应用代码，验证通过后再逐步合并。

## 目标

将现有 PySide6 桌面应用的检测能力剥离为**无 GUI 的本地多站点引擎**：

- 按 `enabled_sites` 配置循环创建 N 条独立流水线（Camera → YOLO 推理 → 站点状态机）
- 复用主项目组件（CameraManager / ImageDealTool / ResultDealTool / site_processors），
  保留 `QCoreApplication` headless 事件循环，Qt Signal 机制原样可用
- Supervisor 守护：流水线健康巡检 + 单条自动重启（每小时限次，防重启风暴）

## 目录结构

```
engine_lab/
├── README.md              # 本文件
├── engine.ini             # 引擎实验配置（enabled_sites / site_urlN / 守护参数）
├── main.py                # 实验入口（QCoreApplication headless）
└── engine/
    ├── __init__.py
    ├── config.py          # EngineConfig：engine.ini + 复用主 ConfigManager
    ├── pipeline.py        # SitePipeline：单站点流水线封装（含停止顺序约定）
    ├── core.py            # EngineCore：多站点流水线管理
    └── supervisor.py      # Supervisor：健康巡检 + 自动重启
```

## 运行方式

**必须在项目根目录执行**（main.py 内部会 chdir 到项目根，保证 model/log/config.ini 相对路径正确）：

```powershell
.venv\Scripts\python.exe engine_lab\main.py
```

启动前编辑 `engine.ini`：
1. `enabled_sites`：要运行的站点（如 `1` 或 `1,3,5`）
2. `site_urlN`：每个启用站点的相机 RTSP URL

`Ctrl+C` 优雅退出（先停 Supervisor，再按停止顺序约定释放各流水线）。

## 与主应用的隔离策略

| 项 | 策略 |
|----|------|
| 代码 | 只 import 主项目模块（tools/config），不修改任何主应用文件 |
| 配置 | 站点业务配置复用根 config.ini（单一事实来源）；引擎专属配置放 engine.ini |
| 日志 | 复用主项目日志体系（log/info_*.log），引擎日志带 `[引擎]`/`[守护]` 前缀便于过滤 |
| 运行 | 与桌面应用可同时运行（注意同一相机 URL 不要两端同时拉流） |

## 已实现的约定

- **停止顺序**（Critical）：先释放处理器 IO（video_logger / signal_monitor / modbus），
  再停推理/结果线程（quit+wait，超时 10s），最后关相机 —— 与 MainWindow.stop_detection 一致
- **队列策略**：有界队列，满则由 Camera.capture_que 丢旧帧保实时性（主项目既有策略）
- **故障隔离**：单站点启动失败/崩溃不影响其他站点，由 Supervisor 限次重启

## 待实现（TODO）

| 项 | 位置 | 对应设计文档 |
|----|------|--------------|
| DataReporter：检测事件上报（MQTT/HTTP + SQLite 离网兜底） | pipeline.py 的 `_on_label`/`_on_processor_event` 回调 | 4.1 节 |
| StreamPusher：检测后帧推流（ffmpeg → MediaMTX → WebRTC） | pipeline.py 的 `_drain_display_que` 消费点 | 第八章 |
| NSSM 服务化：注册为 Windows Service | main.py 打包后 | 4.1 节 |
| 多站点联调：2→4→7 站逐步加压 + 标准视频回放验证 | - | 9.6 节 |

## 实验验证清单

- [ ] 单站点（site1）启动：模型加载 → 相机连接 → 推理线程运行 → 检测结果日志输出
- [ ] 拔掉相机网线：Supervisor 检测到不健康并自动重启流水线
- [ ] Ctrl+C：全部资源按停止顺序释放，无残留线程/句柄
- [ ] 双站点并发：两条流水线互不干扰，统计计数独立
