# BehaviorAI 行为检测系统 - 设计架构文档

## 1. 系统概述

BehaviorAI 是一套基于 **YOLO 目标检测** 的工业行为 AI 检测系统，用于监控生产线作业人员的操作规范性（如手套佩戴、工序执行顺序等）。系统通过 RTSP 视频流实时采集画面，使用 YOLO 模型进行推理，结合站点特定的业务逻辑判断作业是否合规，并支持 ModBus 设备联动、视频日志录制、数据统计分析等功能。

### 核心能力
- **实时视觉检测**：RTSP 视频流 → YOLO 推理 → 结果可视化
- **多站点支持**：4 个独立检测站点，各有独立模型、工序、SOP
- **设备联动**：ModBus TCP 协议控制外部硬件（可选）
- **数据统计**：按白班/晚班结算，Excel 持久化，图表分析
- **日志管理**：文本日志 + 视频回放 + 图片记录

---

## 2. 技术栈

| 层级 | 技术 | 用途 |
|------|------|------|
| UI框架 | **PySide6 (Qt6)** | 跨平台桌面 GUI |
| 深度学习 | **Ultralytics YOLO (v8/v11)** | 目标检测模型推理 |
| GPU加速 | **PyTorch + CUDA** | GPU 推理加速 (FP16) |
| 视频处理 | **OpenCV (cv2)** | 视频流采集/编解码/图像处理 |
| 设备通信 | **pymodbus** | ModBus TCP 协议通信 |
| 数据存储 | **openpyxl** | Excel 统计数据读写 |
| 数据可视化 | **matplotlib** | NG率趋势图 / 作业量柱状图 |
| 配置管理 | **configparser (INI)** | 配置文件读写 |
| 打包发布 | **PyInstaller** | 单文件 EXE 打包 |

---

## 3. 目录结构

```
BehaviorAI/
├── main.py                          # 程序入口 (CUDA路径设置 + 启动窗口)
├── config.ini                       # 主配置文件
├── BehaviorAI.spec                  # PyInstaller 打包配置
├── build_exe.py                     # 一键打包脚本
├── version_info.txt                 # 版本信息
│
├── Windows/                         # GUI 层
│   ├── MainWindow.py                # 主窗口 (~500行) - 核心框架 + 信号委托
│   └── controllers/                 # 单例控制器 (页面业务逻辑)
│       ├── __init__.py              # 统一导出
│       ├── ConfigPageManager.py      # 配置页面 (站点/模型/路径/ModBus)
│       ├── ModBusDebugController.py # 设备调试页 (连接/线圈/寄存器)
│       ├── DataAnalysisController.py# 数据分析页 (图表/表格/结算)
│       └── LogManager.py            # 日志管理页 (文本/视频/预览)
│
├── ui/                              # UI 定义
│   └── ui_Form_20260323.py          # PySide6 界面代码 (setupUi)
│
├── config/                          # 配置模块
│   ├── ConfigManager.py             # INI配置统一管理器
│   ├── LoggerSetting.py             # 日志系统初始化
│   └── SDK/                         # 海康威视SDK依赖
│
├── tools/                           # 核心工具层
│   ├── CameraManager.py             # 相机管理 (RTSP采集线程)
│   ├── CameraDiagnostics.py         # 摄像头连接诊断工具
│   ├── ImageDealTool.py             # 图像处理线程 (YOLO推理)
│   ├── ResultDealTool.py            # 结果处理线程 (业务逻辑调度)
│   ├── video_logger.py              # 视频录制器 (cv2.VideoWriter)
│   ├── ModBusManager.py             # ModBus设备管理器
│   ├── DataStatsManager.py          # 数据统计管理器 (定时结算+Excel)
│   ├── DataAPI.py                   # 数据分析API服务器 (HTTP REST)
│   ├── StaticFileServer.py          # 静态文件服务器 (Vue SPA托管)
│   └── site_processors/             # 站点处理器 (业务逻辑)
│       ├── __init__.py              # 工厂方法 get_site_processor()
│       ├── base_processor.py        # 基类 (状态机/统计/视频/ModBus)
│       ├── site1_processor.py       # 投板站-类型一
│       ├── site2_processor.py       # 投板站-类型二
│       ├── site3_processor.py       # Tray盘上IC站
│       ├── site4_processor.py       # 印刷站
│       └── site5_processor.py       # 扩展站点
│
├── docs/                            # 项目文档
│   ├── ARCHITECTURE.md              # 系统架构文档
│   ├── SOP.md                       # 使用手册
│   ├── development/                 # 开发相关文档
│   │   └── 打包说明.md               # 打包部署说明
│   ├── reference/                   # 技术参考文档
│   │   ├── 站点逻辑说明.md           # 站点状态机与业务逻辑
│   │   ├── 站点1处理逻辑说明.md      # 站点1详细处理逻辑
│   │   └── 高级数据分析功能说明.md    # Web数据分析功能说明
│   └── archive/                     # 归档文件 (旧版/一次性文档)
│
├── tests/                           # 测试脚本
├── model/                           # YOLO 模型文件 (.pt)
├── data/                            # 统计数据输出 (statistics.xlsx)
├── data-analysis-web/               # Vue3 数据分析前端
├── isapi_reference/                 # ISAPI 开发参考资料
├── log/                             # 运行日志
├── images/                          # UI资源图标
├── voice/                           # 音效文件
└── hooks/                           # PyInstaller 运行时钩子
```

---

## 4. 架构设计

### 4.1 整体架构图

```
┌─────────────────────────────────────────────────────────────┐
│                      main.py (入口)                          │
│  CUDA环境设置 → PySide6 QApplication → MainWindow           │
└───────────────────────────┬─────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                   MainWindow (主窗口)                        │
│  ┌──────────────┐  ┌──────────────┐  ┌────────────────────┐ │
│  │ 相机管理     │  │ 检测流程控制  │  │ UI状态更新         │ │
│  │ Camera对象    │  │ 启动/暂停/重置│  │ 步骤条/统计/状态栏 │ │
│  └──────────────┘  └──────┬───────┘  └────────────────────┘ │
│                            │                                 │
│  ┌─────────────────────────▼─────────────────────────────┐ │
│  │              connect_signals() 委托模式                 │ │
│  │  ConfigPageManager │ ModBusDebugController            │ │
│  │  DataAnalysisController │ LogManager                  │ │
│  └───────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

### 4.2 数据流水线 (Pipeline)

```
  [摄像头] ──RTSP──▶ [CameraManager] ──Queue──▶ [ImageDealThread]
                                                    │
                                              YOLO 推理 (GPU/CPU)
                                                    │
                                    ┌───────────────┼───────────────┐
                                    ▼               ▼               ▼
                            [显示队列]     [结果队列]     [丢弃(满)]
                                │               │
                                ▼               ▼
                          [MainWindow]   [ResultDealThread]
                          实时画面显示        │
                                           BaseSiteProcessor
                                           (站点业务逻辑)
                                                │
                                    ┌───────────┼───────────┐
                                    ▼           ▼           ▼
                               [UI更新]   [视频录制]  [数据统计]
                               步骤/统计   VideoLogger  DataStatsManager
```

### 4.3 线程模型

| 线程 | 类名 | 职责 | 队列交互 |
|------|------|------|----------|
| **主线程** | MainWindow (Qt事件循环) | UI渲染/用户交互/信号槽分发 | 无 |
| **相机采集线程** | Camera.capture_que() | 从RTSP持续读取帧 → 写入图像队列 | 写 `image_que` |
| **YOLO推理线程** | ImageDealThread (QThread) | 从图像队列取帧 → YOLO预测 → 发送结果 | 读 `image_que` → 写 `display_que`, `results_que` |
| **结果处理线程** | ResultDealThread (QThread) | 从结果队列取数据 → 站点处理器业务逻辑 | 读 `results_que` → Signal发UI |
| **统计定时线程** | DataStatsManager._timer_loop() | 每30秒检查班次切换 → 自动结算写入Excel | 无 |

> **注意**：相机采集线程和三个 QThread 是并行运行的。MainWindow 在主线程中运行 Qt 事件循环。

### 4.4 设计模式

#### 4.4.1 单例模式 (Singleton)

所有控制器采用单例模式，确保全局唯一实例：

```python
class ConfigPageManager:
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def init(cls, main_window, config, sites_config, url):
        instance = cls.get_instance()
        instance.main_window = main_window
        instance.config = config
        ...
```

**使用场景**：ConfigPageManager / ModBusDebugController / DataAnalysisController / LogManager

#### 4.4.2 委托模式 (Delegation)

MainWindow 不直接实现各页面的业务逻辑，而是将信号连接委托给各控制器：

```python
# MainWindow.connect_signals()
self.btn_save_config.clicked.connect(CPM.get_instance().on_save_config_clicked)
self.btn_mb_connect.clicked.connect(MDC.get_instance().on_connect_clicked)
self.btn_refresh_data.clicked.connect(DAC.get_instance().on_refresh_clicked)
```

**好处**：
- MainWindow 保持精简 (~500行)，只负责核心框架
- 各控制器独立开发、测试、维护
- 新增页面只需新增一个 Controller 文件

#### 4.4.3 工厂模式 (Factory)

站点处理器通过工厂方法创建：

```python
# tools/site_processors/__init__.py
def get_site_processor(site_index, model, config):
    processors = {
        1: Site1Processor,
        2: Site2Processor,
        3: Site3Processor,
        4: Site4Processor,
        5: Site5Processor,
    }
    processor_class = processors.get(site_index, BaseSiteProcessor)
    return processor_class(model, config)
```

#### 4.4.4 模板方法模式 (Template Method)

BaseSiteProcessor 定义了处理流程的骨架，子类只需实现 `process()` 方法：

```
BaseSiteProcessor (抽象基类)
├── process()          ← 抽象方法，子类必须实现
├── set_current_step()  步骤状态机管理
├── finish_cycle()      统计数据汇总
├── record_error()      错误标记
├── start/end_video()   视频录制生命周期
├── device_output()     ModBus 输出控制
└── _check_glove_violation()  通用手套检测
```

#### 4.4.5 观察者模式 (Observer - Qt Signal/Slot)

Qt 的信号槽机制天然实现了观察者模式：

```
ImageDealThread.send_image  ──signal──▶  MainWindow.on_receive_image()
ResultDealThread.send_label  ──signal──▶  MainWindow.on_receive_result()
ResultDealThread.send_processor_event ──signal──▶  UI 更新回调
```

---

## 5. 核心模块说明

### 5.1 ConfigManager — 配置管理器

**文件**: `config/ConfigManager.py`

统一管理 `config.ini` 所有配置项，支持开发环境和打包后环境的自动路径适配。

| 方法 | 说明 |
|------|------|
| `get_url()` | 获取 RTSP 视频流地址 |
| `get_sites_config()` | 获取全部4个站点配置 (名称/模型/置信度/工序/SOP/手套) |
| `get_site_config(index)` | 获取指定站点完整配置 |
| `get_modbus_config()` | 获取 ModBus {ip, port, is_use} |
| `get_log_paths()` | 获取日志路径配置 |
| `get_data_config()` | 获取数据统计路径配置 |
| `save_modbus_config(...)` | 保存 ModBus 配置到 INI |

### 5.2 相机管理器 Camera

**文件**: `tools/CameraManager.py`

- 后台线程持续从 RTSP 流读取帧
- 队列满时自动丢弃最旧帧（保证实时性）
- 支持启动/停止/重连

### 5.3 图像处理线程 ImageDealThread

**文件**: `tools/ImageDealTool.py`

- **GPU 优化**：FP16 半精度推理 (`half=True`)
- **智能设备选择**：优先 CUDA，降级 CPU
- **帧率控制**：队列满时跳过旧帧
- **输出**：带标注框的图像 (send_image) + 原始检测结果 (results_que)

### 5.4 结果处理线程 ResultDealThread

**文件**: `tools/ResultDealTool.py`

- 从 results_que 取出 YOLO 原始结果
- 通过工厂方法创建对应的 SiteProcessor
- 调用 `processor.process()` 执行业务逻辑
- 将处理结果通过 Signal 发送回主线程

### 5.5 站点处理器 (SiteProcessors)

**目录**: `tools/site_processors/`

每个站点对应一个独立的处理器类，继承自 `BaseSiteProcessor`：

| 站点 | 处理器 | 典型检测内容 |
|------|--------|-------------|
| Site1 投板站-类型一 | Site1Processor | 取PCB板 → PCB目检 → 放置PCB板 |
| Site2 投板站-类型二 | Site2Processor | PCB目检 → PCB放置 |
| Site3 IC站 | Site3Processor | 取Tray → IC放置 → IC按压 → IC目检 (含防抖) |
| Site4 印刷站 | Site4Processor | 预处理 → 检测 → 分拣 |

**BaseSiteProcessor 提供的能力**:
- 状态机管理 (INIT → 预备 → 工序N → 结束)
- 步骤进度追踪 (normal/next/current/completed/error)
- 手套合规检测 (_check_glove_violation)
- 统计计数 (total/correct/error/NG率)
- 视频录制生命周期 (start → write_frame → end)
- ModBus 设备操作接口 (output/input/register)

### 5.6 ModBus 设备管理器

**文件**: `tools/ModBusManager.py`

基于 pymodbus 的 ModBus TCP 客户端封装：

| 特性 | 说明 |
|------|------|
| **模拟模式** | `is_use=False` 时所有操作返回成功，不连接真实设备 |
| **上下文管理器** | 支持 `with ModBusManager(...) as m:` 语法 |
| **操作类型** | 线圈输出(output_way)、离散输入(input_way)、保持寄存器读写 |

### 5.7 数据统计管理器 DataStatsManager

**文件**: `tools/DataStatsManager.py`

- **班次制度**：白班 8:00-20:00 / 晚班 20:00-8:00
- **自动结算**：后台线程每 30 秒检查班次切换时间，触发结算
- **手动结算**：UI 上「立即结算」按钮
- **Excel 格式**：每站点一个 Sheet，追加写入 (不覆盖)
- **表头**：日期 | 白晚班 | 作业数量 | 正确数量 | 失败数量 | NG率

### 5.8 视频录制器 VideoLogger

**文件**: `tools/video_logger.py`

- 使用 cv2.VideoWriter 录制 MP4 视频
- 直接写入站点输出目录 (无临时目录)
- 文件命名规则：`OK_` / `ERROR_` / `INTERRUPTED_` 前缀 + 时间戳
- 支持文字水印叠加 (当前步骤名 + 错误信息)

### 5.9 控制器层 (Controllers)

**目录**: `Windows/controllers/`

采用 **单例 + 委托** 架构：

| 控制器 | 职责 | 管理 Tab |
|--------|------|----------|
| **ConfigPageManager** | 站点配置加载/保存、模型路径、置信度、工序编辑、SOP、手套类型、日志路径、ModBus 设置 | ⚙️ 系统配置 |
| **ModBusDebugController** | 设备连接/断开、8通道线圈控制、离散输入读取、寄存器读写、调试日志 | 🔌 设备调试 |
| **DataAnalysisController** | matplotlib 图表绘制、QTableWidget 数据填充、统计摘要、手动结算触发 | 📊 数据分析 |
| **LogManager** | 文本日志刷新/导出/清空、视频日志列表、图片/视频预览播放 (QMediaPlayer) | 📝 系统日志 |

---

## 6. 数据流详解

### 6.1 检测流程时序

```
用户点击 [▶ 启动]
    │
    ▼
MainWindow.open_camera()
    ├── Camera.start() → 后台线程开始读取RTSP帧 → 入队 image_que
    │
    ▼
MainWindow.start_detection()
    ├── ImageDealThread.start()  ← 从 image_que 取帧 → YOLO推理
    │   ├── send_image.emit(frame)  ──▶  MainWindow 显示标注画面
    │   └── results_que.put(raw_results)
    │
    └── ResultDealThread.start()  ← 从 results_que 取结果
        └── SiteProcessor.process(result_data)
            ├── 状态机判断当前工序
            ├── 手套合规检测
            ├── 视频录制 write_frame()
            ├── 统计计数 record_error() / finish_cycle()
            └── send_label.emit(process_result) ──▶  MainWindow 更新UI
```

### 6.2 配置同步关系

```
config.ini ←── ConfigManager ──▶ MainWindow.__init__()
                                      │
                    ┌─────────────────┼─────────────────┐
                    ▼                 ▼                 ▼
            ConfigPageManager   DataAnalysisController  LogManager
            (读取/写入INI)      (读取data段)          (读取log段)
                    │
                    ▼
            UI控件值 ←── 用户修改 ──→ 点击[保存]
                    │
                    ▼
            save_config_to_file() ──▶ config.ini 更新
```

---

## 7. 关键设计决策

### 7.1 为什么用单例控制器而不是直接在 MainWindow 里写？

| 方案 | 代码量 | 可维护性 | 可测试性 |
|------|--------|----------|----------|
| 全部写在 MainWindow | ~1900行 (重构前) | 差，所有逻辑耦合 | 无法单独测试 |
| **单例控制器委托** | ~500行 + 4×300行 | 好，职责清晰 | 每个控制器可独立测试 |

### 7.2 为什么 ModBus 有模拟模式？

生产线环境中，软件调试阶段不能影响真实设备运行。
`is_use=False` 时所有 ModBus 操作返回成功但不实际通信，确保：
- 软件功能可以正常开发和测试
- 不会意外触发真实设备的继电器/气缸等

### 7.3 为什么视频录制不用临时目录？

之前的方案是先录到 temp 目录，结束时根据是否有错误决定移动或删除。
问题：正常视频被误删、路径嵌套复杂。
改进后的方案：**直接写到最终目录**，用文件名前缀区分状态 (OK_/ERROR_/INTERRUPTED_)。

### 7.4 为什么结算用追加而非覆盖？

- 历史数据累积才能做趋势分析（NG率变化曲线）
- 同一班次重复结算会产生重复行（但这是用户主动行为）
- 结算后会 `clear()` 内存缓存，正常情况不会重复

---

## 8. 打包部署

### 8.1 打包命令

```bash
pyinstaller BehaviorAI.spec --noconfirm --clean
```

### 8.2 spec 文件关键配置

- **hiddenimports**: `pymodbus`, `openpyxl`, `PySide6.QtMultimedia*`, `tools.DataStatsManager`
- **datas**: 包含 `model/`, `images/`, `voice/`, `config.ini`
- **excludes**: 移除不需要的模块减小包体积 (已移除 HikVision SDK)

### 8.3 运行时钩子 (hooks/)

- `rthook_torch_fix.py`: 导入 torch 前修补 inspect 模块
- `hook-torch.py`: PyInstaller 收集 torch 依赖
- `hook-ultralytics.py`: PyInstaller 收集 ultralytics 依赖
