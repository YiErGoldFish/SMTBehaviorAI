"""
行为检测AI系统 - 程序入口

职责：
1. 自动定位并配置CUDA运行环境（开发/打包环境自适应）
2. 初始化全局日志体系与配置管理
3. 装配主窗口并启动Qt事件循环
4. 全局未捕获异常兜底（写日志，避免程序静默崩溃）
"""

import sys
import traceback
import os

def setup_cuda_path():
    """
    自动查找本地CUDA安装路径并加入PATH
    支持打包后运行时自动定位CUDA

    优先级:
    1. 环境变量 CUDA_PATH
    2. 常见CUDA安装目录
    """
    found_cuda_paths = []

    # 方法1: 检查环境变量
    cuda_path_env = os.environ.get('CUDA_PATH', '')
    if cuda_path_env and os.path.exists(cuda_path_env):
        bin_dir = os.path.join(cuda_path_env, 'bin')
        if os.path.exists(bin_dir):
            found_cuda_paths.append(bin_dir)

    # 方法2: 检查常见安装位置
    cuda_install_base = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA"
    if os.path.exists(cuda_install_base):
        versions = []
        for item in os.listdir(cuda_install_base):
            if item.startswith('v') and os.path.isdir(os.path.join(cuda_install_base, item)):
                try:
                    ver_num = float(item[1:])
                    versions.append((ver_num, item))
                except ValueError:
                    pass

        versions.sort(key=lambda x: x[0], reverse=True)

        for _, ver_name in versions:
            bin_dir = os.path.join(cuda_install_base, ver_name, 'bin')
            if os.path.exists(bin_dir) and bin_dir not in found_cuda_paths:
                found_cuda_paths.append(bin_dir)

    # 将找到的CUDA路径加入系统PATH
    if found_cuda_paths:
        primary_cuda = found_cuda_paths[0]
        current_path = os.environ.get('PATH', '')
        path_parts = current_path.split(';')
        new_path_parts = []

        for cuda_bin in found_cuda_paths:
            if cuda_bin not in path_parts and os.path.exists(cuda_bin):
                new_path_parts.append(cuda_bin)

        new_path_parts.extend([p for p in path_parts if p])
        os.environ['PATH'] = ';'.join(new_path_parts)

        return True, primary_cuda

    return False, None


# 设置日志文件路径
log_file = os.path.join(os.path.dirname(sys.executable if getattr(sys, 'frozen', False) else __file__), 'startup_error.log')

def log_error(msg):
    with open(log_file, 'a', encoding='utf-8') as f:
        f.write(msg + '\n')

log_error('='*60)
log_error('Application starting...')

# ====== 第一步: 设置CUDA路径 (必须在导入torch之前) ======
cuda_setup_success, cuda_path = setup_cuda_path()
if cuda_setup_success:
    log_error(f'CUDA路径已设置: {cuda_path}')
else:
    log_error('未找到本地CUDA安装，将尝试使用CPU模式')

# ====== 第二步: inspect模块修补由 rthook_torch_fix.py 在导入前完成 ======
# (runtime hook 已处理，此处不再重复修补以避免递归)

# ====== 禁用PyTorch JIT/Dynamo (打包环境无法解析源码) ======
os.environ['TORCH_COMPILE_DISABLE'] = '1'
os.environ['TORCHDYNAMO_DISABLE'] = '1'

# ====== 第三步: 导入应用模块并启动 ======
try:
    from PySide6.QtWidgets import QApplication, QWidget
    log_error('PySide6 imported successfully')
    
    from Windows.MainWindow import MainWindow
    log_error('MainWindow imported successfully')
    
    # 打印CUDA状态
    try:
        import torch
        if torch.cuda.is_available():
            log_error(f"CUDA GPU可用: {torch.cuda.get_device_name(0)}")
        else:
            log_error("CUDA不可用，将使用CPU模式")
    except ImportError:
        log_error("PyTorch未安装或导入失败")

    if __name__ == '__main__':
        app = QApplication(sys.argv)
        log_error('QApplication created')
        
        form_window = MainWindow()
        log_error('MainWindow created')
        
        form_window.show()
        log_error('FormWindow shown')
        
        sys.exit(app.exec())
        
except Exception as e:
    error_msg = f'ERROR: {str(e)}\n{traceback.format_exc()}'
    log_error(error_msg)
    print(error_msg)
    import ctypes
    ctypes.windll.user32.MessageBoxW(0, error_msg, 'BehaviorAI Error', 0x10)
