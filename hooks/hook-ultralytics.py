# PyInstaller hook for Ultralytics
# 解决 YOLO 模型加载和推理的相关问题

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

# 收集 Ultralytics 数据文件
datas = collect_data_files('ultralytics')
datas += copy_metadata('ultralytics')

# 收集所有子模块
hiddenimports = collect_submodules('ultralytics')

# 特别重要的隐藏导入
hiddenimports += [
    # 核心模块
    'ultralytics',
    'ultralytics.models',
    'ultralytics.nn',
    'ultralytics.utils',
    'ultralytics.engine',
    'ultralytics.data',
    'ultralytics.trackers',
    
    # 模型相关
    'ultralytics.models.yolo',
    'ultralytics.models.yolo.detect',
    'ultralytics.models.yolo.segment',
    'ultralytics.models.yolo.classify',
    'ultralytics.models.yolo.pose',
    'ultralytics.models.sam',
    'ultralytics.models.rtdetr',
    
    # 引擎组件
    'ultralytics.engine.model',
    'ultralytics.engine.trainer',
    'ultralytics.engine.predictor',
    'ultralytics.engine.exporter',
    'ultralytics.engine.results',
    'ultralytics.engine.validator',
    
    # 工具函数
    'ultralytics.utils.checks',
    'ultralytics.utils.downloads',
    'ultralytics.utils.files',
    'ultralytics.utils.instance',
    'ultralytics.utils.loss',
    'ultralytics.utils.metrics',
    'ultralytics.utils.ops',
    'ultralytics.utils.plotting',
    'ultralytics.utils.tal',
    'ultralytics.utils.torch_utils',
    
    # 网络层
    'ultralytics.nn.modules',
    'ultralytics.nn.tasks',
    
    # 数据处理
    'ultralytics.data.augment',
    'ultralytics.data.base',
    'ultralytics.data.build',
    'ultralytics.data.dataset',
    'ultralytics.data.loaders',
    'ultralytics.data.utils',
    
    # 追踪器
    'ultralytics.trackers.basetrack',
    'ultralytics.trackers.bot_sort',
    'ultralytics.trackers.byte_tracker',
    'ultralytics.trackers.track',
]

# 添加常见依赖
hiddenimports += [
    'cv2',
    'numpy',
    'PIL',
    'PIL.Image',
    'yaml',
    'matplotlib',
    'matplotlib.pyplot',
    'scipy',
    'scipy.spatial',
]