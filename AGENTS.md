# AGENTS.md

This file provides guidance to Qoder (qoder.com) when working with code in this repository.

## 项目概述

BehaviorAI 是基于 YOLO 目标检测的**工业行为 AI 检测系统**（PySide6 桌面应用），用于监控生产线作业人员操作规范性（手套佩戴、工序执行顺序等）。RTSP 视频流 → YOLO 推理 → 站点状态机判定合规 → UI/视频录制/ModBus 联动/Excel 统计。

## 常用命令

环境为项目根目录下 `.venv`（Python 3.13），所有 Python 命令建议用 `.venv\Scripts\python.exe` 执行。

```powershell
# 运行桌面程序（开发模式）
.venv\Scripts\python.exe main.py

# 运行单个测试（tests/ 下是独立脚本，非 pytest，直接执行）
.venv\Scripts\python.exe tests\test_system_functionality.py
.venv\Scripts\python.exe tests\test_modbus_site1_fix.py
# 测试结果写入项目根目录 test_results.log

# 打包（一键构建 + 补齐文件 + 完整性验证）
.venv\Scripts\python.exe build_exe.py            # 完整构建
.venv\Scripts\python.exe build_exe.py --test     # 构建后试运行 EXE
.venv\Scripts\python.exe build_exe.py --clean-only
# 或直接 PyInstaller：.venv\Scripts\python.exe -m PyInstaller BehaviorAI.spec --noconfirm --clean
# 产物在 dist\BehaviorAI\BehaviorAI.exe

# 前端（data-analysis-web/，Vue3 + Vite + Element Plus + ECharts）
cd data-analysis-web
npm install
npm run dev       # 开发服务器 :3000
npm run build     # 产物 dist/，由后端 StaticFileServer 托管
```

启动失败排查：查看 `startup_error.log`（main.py 启动阶段日志，打包后位于 exe 同级目录）。

## 架构

### 数据流水线（核心）

```
Camera(采集线程) ──image_que(满则丢帧)──▶ ImageDealThread(QThread, YOLO推理, GPU/CPU自适应, FP16)
                                              │
                          ┌───────────────────┴───────────────────┐
                          ▼                                       ▼
                    display_que(最多5帧)                    result_que(最多10帧)
                          │                                       │
                          ▼                                       ▼
                   MainWindow 实时画面                    ResultDealThread(QThread)
                                                                    │
                                                                    ▼
                                                   get_site_processor() 工厂 → SiteProcessor.process()
```

- **线程模型**：主线程(Qt) + 相机采集线程 + 推理 QThread + 结果处理 QThread + 统计定时线程（每 30 秒检查班次切换），通过 `queue.Queue` 解耦，队列满时**丢旧帧保实时性**。
- **结果流向**：推理线程把原始 YOLO 结果放入 result_que，ResultDealThread 取出后交给站点处理器，处理器通过 Qt Signal（send_label/send_processor_event）回传 UI——跨线程通信必须走 Signal，不要直接操作 UI 控件。

### 站点处理器（业务逻辑核心）

`tools/site_processors/`：`BaseSiteProcessor`（模板方法，约 1000 行）定义状态机/步骤追踪/统计计数/视频录制/ModBus 接口，5 个站点子类（Site1~Site5）各自实现 `process()` 的工序判定逻辑（取板→目检→放置等）。站点选择通过工厂 `get_site_processor(site_index, model, config, modbus_config)`。

- 每个站点的工序列表、SOP、手套类型、模型路径、置信度来自 `config.ini` 的 `[sites]` 段。
- 状态机：INIT → 预备 → 工序N → 结束；`record_error()` / `finish_cycle()` 驱动统计。
- 新增站点：新建 `siteX_processor.py` 继承 BaseSiteProcessor，在 `__init__.py` 工厂注册，并在 `config.ini` 增加站点配置段。

### GUI 层

- `main.py`：入口。**必须在导入 torch 之前**设置 CUDA 路径；打包环境禁用 `TORCH_COMPILE_DISABLE`/`TORCHDYNAMO_DISABLE`。
- `Windows/MainWindow.py`（约 900 行）：仅做框架、流程控制、UI 更新，**业务逻辑全部委托**给 `Windows/controllers/` 下的 4 个单例控制器（`get_instance()`）：ConfigPageManager（配置）、ModBusDebugController（设备调试）、DataAnalysisController（图表/结算）、LogManager（日志）。
- `ui/ui_Form_20260323.py`：由 Qt Designer 生成的 UI 代码，改界面应改 Designer 文件再重新生成，不要手改。

### 设备联动

`tools/ModBusManager.py`（pymodbus TCP）：**`is_use=False` 时全部操作假装成功（模拟模式）**，这是刻意的设计——开发调试阶段避免触发真实继电器。通道配置（输入/输出通道号）在 `config.ini [ModBus]` 段按站点区分。

### 数据统计

- `tools/DataStatsManager.py`：白班 8:00–20:00 / 晚班 20:00–8:00，班次切换自动结算 + 手动结算，按站点写入 `data/statistics.xlsx` 的独立 Sheet，**追加不覆盖**；软件重启时通过 `restore_stats()` 从 Excel 恢复本班次统计。
- `tools/DataAPI.py`（HTTP :8000）提供 REST API 供 Web 前端读取统计；`tools/StaticFileServer.py` 托管 Vue SPA 构建产物并把 `/api/*` 代理到 DataAPI。站点名称映射（`[site_name_mapping]` 段）支持热更新。

### 视频日志

`tools/video_logger.py`：按作业周期录制，**直接写入最终目录**，用文件名前缀区分状态（`OK_`/`ERROR_`/`INTERRUPTED_` + 时间戳），叠加水印。这是有意的设计决策（历史方案用临时目录导致正常视频被误删）。

### 配置

`config/ConfigManager.py` 统一读写 `config.ini`，支持开发环境与打包后（frozen）路径自适应。站点配置、RTSP 地址、日志路径、ModBus、数据路径都在其中。

## 打包注意事项（踩坑记录）

- PyInstaller 的 COLLECT 阶段经常中断 → `build_exe.py` 会从 `COLLECT-00.toc` 补齐缺失文件到 `dist/BehaviorAI/_internal`。
- `base_library.zip` 缺失会导致 EXE 无法启动，需从 build 目录复制。
- `hooks/rthook_torch_fix.py`：frozen 环境下 inspect 模块被破坏，运行时钩子在导入 torch 前修补。
- 不要排除 torch 内部模块（nn.parallel/lr_scheduler/unittest/pdb），有循环依赖。
