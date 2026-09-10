# PyInstaller hook for PyTorch - 本地CUDA模式
# 不收集CUDA DLL，只收集PyTorch核心库

from PyInstaller.utils.hooks import (
    collect_data_files, 
    collect_dynamic_libs, 
    copy_metadata,
    collect_submodules,
    collect_all
)

# 收集 PyTorch 的数据文件
datas = collect_data_files('torch')
datas += collect_data_files('torchvision')

# 收集动态链接库 (排除CUDA相关的DLL)
all_binaries = collect_dynamic_libs('torch')
all_binaries += collect_dynamic_libs('torchvision')

# 过滤掉CUDA DLL（让程序从系统PATH中加载）
binaries = []
cuda_dll_patterns = ['cudart', 'cublas', 'cufft', 'curand', 'cusolver', 
                     'cusparse', 'cudnn', 'nvrtc', 'nvml', 'nvcuda']
for src, dst in all_binaries:
    src_lower = src.lower()
    is_cuda_dll = any(pattern in src_lower for pattern in cuda_dll_patterns)
    if not is_cuda_dll:
        binaries.append((src, dst))

# 复制元数据
datas += copy_metadata('torch')
datas += copy_metadata('torchvision')

# 隐藏导入 - 核心模块
hiddenimports = [
    # PyTorch 核心
    'torch',
    'torch.nn',
    'torch.nn.functional',
    'torch.optim',
    'torch.utils',
    'torch.utils.data',
    'torch.backends',
    'torch.backends.cudnn',
    
    # CUDA接口（保留import，但DLL从系统加载）
    'torch.cuda',
    'torch.cuda.amp',
    
    # JIT编译
    'torch.jit',
    'torch.jit._trace',
    'torch.jit._script',
    
    # 图计算
    'torch.fx',
    'torch.fx._symbolic_trace',
    
    # 常用操作
    'torch.linalg',
    'torch.fft',
    'torch.special',
    
    # inspect修复相关
    'inspect',
    'linecache',
    'tokenize',
    'token',
]

# torchvision
hiddenimports += [
    'torchvision',
    'torchvision.models',
    'torchvision.transforms',
    'torchvision.datasets',
    'torchvision.io',
    'torchvision.ops',
    'torchvision.utils',
]
