# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for BehaviorAI
模式: 本地CUDA - 不打包CUDA DLL，依赖目标机器的CUDA安装
"""

import sys
import os
from pathlib import Path

block_cipher = None

project_root = Path(SPECPATH)

a = Analysis(
    ['main.py'],
    pathex=[
        str(project_root),
        str(project_root / 'Windows'),
        str(project_root / 'tools'),
        str(project_root / 'config'),
        str(project_root / 'ui'),
    ],
    binaries=[
        # ====== 注意：不在此处包含CUDA DLL ======
        # CUDA运行时(cudart64_*.dll, cublas*.dll等)由目标机器提供
        # 程序启动时会自动从系统PATH中查找CUDA
    ],
    datas=[
        ('config.ini', '.'),
        ('model', 'model'),
        ('images', 'images'),
        ('ui', 'ui'),
        ('version_info.txt', '.'),
        ('data-analysis-web/dist', 'data-analysis-web/dist'),
    ],
    hiddenimports=[
        # === PySide6 GUI ===
        'PySide6',
        'PySide6.QtCore',
        'PySide6.QtGui',
        'PySide6.QtWidgets',
        'PySide6.QtSvg',
        'PySide6.QtMultimedia',
        'PySide6.QtMultimediaWidgets',
        'PySide6.QtNetwork',
        
        # === PyTorch 核心 (打包进去) ===
        'torch',
        'torch.nn',
        'torch.nn.functional',
        'torch.optim',
        'torch.utils',
        'torch.utils.data',
        'torch.backends',
        'torch.backends.cudnn',
        'torch.cuda',
        'torch.cuda.amp',
        # torch内部依赖 (jit等需要)
        'torch.distributed',
        'torch.distributed.rpc',
        'torch.jit',
        'torch.fx',
        'torch._dynamo',
        'torch._dynamo.polyfills',
        'torch._dynamo.polyfills.fx',
        'torch._dynamo.polyfills.tensor',
        'torch._dynamo.polyfills.loader',
        'torch._dynamo.utils',
        'torch._dynamo.eval_frame',
        'torch._dynamo.guards',
        'torch._dynamo.output_graph',
        'torch._dynamo.convert_frame',
        'torch._dynamo.decorators',
        'torch._dynamo.types',
        'torch._dynamo.variables',
        'torch._dynamo.backends',
        'torch._dynamo.backends.debugging',
        'torch._dynamo.backends.common',
        
        # === Ultralytics YOLO ===
        'ultralytics',
        'ultralytics.models',
        'ultralytics.nn',
        'ultralytics.utils',
        'ultralytics.engine',
        'ultralytics.data',
        'ultralytics.cfg',
        'ultralytics.models.yolo',
        'ultralytics.models.yolo.detect',
        'ultralytics.engine.model',
        'ultralytics.engine.predictor',
        'ultralytics.engine.results',
        'ultralytics.nn.tasks',
        'ultralytics.nn.modules',
        'ultralytics.utils.ops',
        'ultralytics.utils.torch_utils',
        'ultralytics.utils.plotting',
        'ultralytics.data.loaders',
        'ultralytics.data.augment',
        
        # === OpenCV ===
        'cv2',
        'numpy',
        
        # === 其他依赖 ===
        'PIL',
        'PIL.Image',
        'yaml',
        'scipy',
        'scipy.spatial',
        'psutil',
        'pandas',
        'openpyxl',              # Excel读写 (数据分析)
        'openpyxl.styles',       # 样式: Font/Alignment/PatternFill
        'openpyxl.styles.fills',
        'openpyxl.styles.fonts',
        'openpyxl.styles.alignment',
        'openpyxl.styles.borders',
        'openpyxl.utils',
        'openpyxl.cell',
        'openpyxl.worksheet',
        'matplotlib',
        # 'seaborn',  # 可选依赖，如未安装可注释
        
        # === ModBus 通信 ===
        'pymodbus',
        'pymodbus.client',
        'pymodbus.client.tcp',
        'pymodbus.client.mixin',
        'pymodbus.client.base',
        'pymodbus.pdu',
        'pymodbus.transaction',
        'pymodbus.datastore',
        'pymodbus.framer',
        'pymodbus.transport',
        
        # === 项目内部模块 ===
        'Windows',
        'Windows.MainWindow',
        'Windows.controllers',
        'Windows.controllers.ConfigPageManager',
        'Windows.controllers.DataAnalysisController',
        'Windows.controllers.LogManager',
        'Windows.controllers.ModBusDebugController',
        'tools',
        'tools.CameraManager',
        'tools.ImageDealTool',
        'tools.ResultDealTool',
        'tools.video_logger',
        'tools.CameraDiagnostics',
        'tools.ModBusManager',
        'tools.DataStatsManager',
        'tools.DataAPI',
        'tools.StaticFileServer',
        'tools.site_processors',
        'tools.site_processors.base_processor',
        'tools.site_processors.site1_processor',
        'tools.site_processors.site2_processor',
        'tools.site_processors.site3_processor',
        'tools.site_processors.site4_processor',
        'tools.site_processors.site5_processor',
        'config',
        'config.ConfigManager',
        'config.LoggerSetting',
        'ui',
        
        # === inspect修复 (解决打包后getsource报错) ===
        'inspect',
        'linecache',
        'tokenize',
        'token',
    ],
    hookspath=[
        str(project_root / 'hooks'),
    ],
    hooksconfig={},
    runtime_hooks=[
        str(project_root / 'hooks' / 'rthook_torch_fix.py'),
    ],
    excludes=[
        # 排除不需要的大模块，减小体积
        'tkinter',
        'matplotlib.tests',
        'numpy.tests',
        'scipy.tests',
        'pandas.tests',
        'pytest',
        # 'unittest',  # torch.utils._config_module 需要 unittest，不能排除
        # 'pdb',  # torch.distributed 内部需要 pdb，不能排除
        'doctest',
        'setuptools',
        'distutils',
        'IPython',
        'jupyter',
        'notebook',
        'test',
        # 注意: 不要排除torch内部模块，PyTorch模块间有复杂的依赖关系
        # 之前排除的 torch.nn.parallel, torch.optim.lr_scheduler, unittest 都被内部需要
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='BehaviorAI',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='images/Ai.ico' if (project_root / 'images' / 'Ai.ico').exists() else None,
    version='version_info.txt' if (project_root / 'version_info.txt').exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='BehaviorAI'
)
