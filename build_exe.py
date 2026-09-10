#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
BehaviorAI 一键打包脚本
======================
用法: python build_exe.py          # 完整构建+同步+验证
     python build_exe.py --test    # 构建后自动运行测试
     python build_exe.py --clean   # 仅清理旧构建产物

环境要求:
  - Python 3.13 (venv: .venv)
  - PyInstaller 6.x
  - PyTorch 2.x + CUDA (本地安装，不打包)
  - PySide6 + shiboken6

踩坑记录:
  [1] COLLECT阶段经常被中断 -> 用_sync_build.py从TOC补齐文件
  [2] base_library.zip常缺失 -> 自动从build目录复制
  [3] torch._dynamo.*子模块缺失 -> rthook动态创建dummy模块
  [4] inspect.getsource在frozen环境报错 -> 返回合法def func(): pass语法
  [5] torch.utils._config_module是真实模块(有可调用类) -> 不能dummy化
  [6] 不要排除torch内部模块(nn.parallel/lr_scheduler/unittest/pdb) -> 有循环依赖
"""

import os
import sys
import subprocess
import time
import shutil
import argparse

# ============================================================
# 项目路径配置 (修改此处适配你的项目路径)
# ============================================================
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
VENV_PYTHON = os.path.join(PROJECT_ROOT, '.venv', 'Scripts', 'python.exe')
SPEC_FILE = os.path.join(PROJECT_ROOT, 'BehaviorAI.spec')
BUILD_DIR = os.path.join(PROJECT_ROOT, 'build', 'BehaviorAI')
DIST_DIR = os.path.join(PROJECT_ROOT, 'dist', 'BehaviorAI')
DIST_INTERNAL = os.path.join(DIST_DIR, '_internal')

SYNC_SCRIPT = os.path.join(PROJECT_ROOT, '_sync_build.py')


def log(msg, level='INFO'):
    prefix = {'INFO': '[OK]', 'WARN': '[!]', 'ERROR': '[X]', 'STEP': '>>>'}.get(level, '[*]')
    print(f"  {prefix} {msg}")


def step(msg):
    print(f"\n{'='*60}")
    log(msg, 'STEP')
    print('='*60)


def run_cmd(cmd, capture=False, timeout=None):
    """运行命令，返回结果"""
    env = os.environ.copy()
    result = subprocess.run(
        cmd,
        shell=True,
        cwd=PROJECT_ROOT,
        capture_output=capture,
        text=True if capture else False,
        timeout=timeout,
        env=env
    )
    return result


def clean_old_builds():
    """清理旧的构建产物"""
    step("Cleaning old builds")
    for d in ['dist', 'build']:
        path = os.path.join(PROJECT_ROOT, d)
        if os.path.exists(path):
            shutil.rmtree(path)
            log(f"Removed {d}/")
    
    error_log = os.path.join(DIST_DIR, 'startup_error.log')
    if os.path.exists(error_log):
        os.remove(error_log)
        log("Cleared old error log")


def run_pyinstaller():
    """执行 PyInstaller 构建"""
    step("Running PyInstaller (Analysis + EXE + PKG stages)")
    
    # 使用独立窗口运行PyInstaller避免终端超时中断
    # 关键: 不用capture=True，让输出直接流到控制台/窗口
    log(f"Python: {VENV_PYTHON}")
    log(f"Spec: {SPEC_FILE}")

    t0 = time.time()
    
    result = run_cmd(
        f'"{VENV_PYTHON}" -m PyInstaller "{SPEC_FILE}" --noconfirm --log-level=WARN',
        capture=True,
        timeout=600  # 10分钟超时
    )
    
    elapsed = time.time() - t0
    
    if result.returncode != 0:
        log(f"PyInstaller exited with code {result.returncode}", 'WARN')
        if result.stderr:
            err_lines = result.stderr.strip().split('\n')
            for line in err_lines[-10:]:
                log(line, 'ERROR')
    else:
        log(f"PyInstaller finished in {elapsed:.1f}s")
    
    # 检查关键中间产物是否生成
    exe_in_build = os.path.join(BUILD_DIR, 'BehaviorAI.exe')
    toc_file = os.path.join(BUILD_DIR, 'COLLECT-00.toc')
    base_lib = os.path.join(BUILD_DIR, 'base_library.zip')
    
    has_exe = os.path.exists(exe_in_build)
    has_toc = os.path.exists(toc_file)
    has_base = os.path.exists(base_lib)
    
    log(f"Build EXE:     {'YES' if has_exe else 'NO'}", 'OK' if has_exe else 'ERROR')
    log(f"COLLECT TOC:   {'YES' if has_toc else 'NO'}", 'OK' if has_toc else 'WARN')
    log(f"base_library:  {'YES' if has_base else 'NO'}", 'OK' if has_base else 'WARN')
    
    return has_exe or has_toc


def sync_collect_files():
    """从COLLECT-00.toc同步缺失文件到dist"""
    step("Syncing files (COLLECT stage completion)")
    
    toc_file = os.path.join(BUILD_DIR, 'COLLECT-00.toc')
    if not os.path.exists(toc_file):
        log("COLLECT-00.toc not found, skipping sync", 'WARN')
        return False
    
    import ast
    
    with open(toc_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    parsed = ast.literal_eval(content)
    entries = parsed[0] if len(parsed) == 1 and isinstance(parsed[0], list) else parsed
    log(f"Parsed {len(entries)} TOC entries")
    
    copied = exists_count = 0
    
    for entry in entries:
        if not isinstance(entry, tuple) or len(entry) < 2:
            continue
        
        dest_name = entry[0]
        src_path = entry[1]
        entry_type = entry[2] if len(entry) > 2 else ''
        
        if entry_type == 'EXECUTABLE' or dest_name.endswith('.exe'):
            dest_path = os.path.join(DIST_DIR, dest_name)
        else:
            dest_path = os.path.join(DIST_INTERNAL, dest_name)
        
        if os.path.exists(dest_path):
            exists_count += 1
            continue
        
        if not os.path.exists(src_path):
            continue
        
        try:
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)
            shutil.copy2(src_path, dest_path)
            copied += 1
            if copied % 500 == 0:
                log(f"... synced {copied} files")
        except Exception as e:
            pass  # 静默跳过错误
    
    log(f"Synced: {copied}, Already exist: {exists_count}")
    return True


def ensure_base_library():
    """确保 base_library.zip 存在于 dist"""
    src = os.path.join(BUILD_DIR, 'base_library.zip')
    dst = os.path.join(DIST_INTERNAL, 'base_library.zip')
    
    if os.path.exists(dst):
        size = os.path.getsize(dst) / (1024*1024)
        log(f"base_library.zip: {size:.2f} MB (exists)")
        return True
    
    if os.path.exists(src):
        shutil.copy2(src, dst)
        size = os.path.getsize(dst) / (1024*1024)
        log(f"Copied base_library.zip: {size:.2f} MB")
        return True
    
    log("base_library.zip MISSING - EXE will fail to start!", 'ERROR')
    return False


def verify_build():
    """验证构建完整性"""
    step("Verifying build integrity")
    
    critical_files = [
        ('BehaviorAI.exe', os.path.join(DIST_DIR, 'BehaviorAI.exe')),
        ('base_library.zip', os.path.join(DIST_INTERNAL, 'base_library.zip')),
        ('PySide6/QtCore.pyd', os.path.join(DIST_INTERNAL, 'PySide6', 'QtCore.pyd')),
        ('PySide6/QtGui.pyd', os.path.join(DIST_INTERNAL, 'PySide6', 'QtGui.pyd')),
        ('PySide6/QtWidgets.pyd', os.path.join(DIST_INTERNAL, 'PySide6', 'QtWidgets.pyd')),
        ('shiboken6/shiboken6.abi3.dll', os.path.join(DIST_INTERNAL, 'shiboken6', 'shiboken6.abi3.dll')),
        ('shiboken6/Shiboken.pyd', os.path.join(DIST_INTERNAL, 'shiboken6', 'Shiboken.pyd')),
    ]
    
    all_ok = True
    for name, path in critical_files:
        ok = os.path.exists(path)
        size = os.path.getsize(path)/(1024*1024) if ok else 0
        status = "[OK]" if ok else "[X]"
        log(f"{name}: {'%.2f MB' % size if ok else 'MISSING'}", 'OK' if ok else 'ERROR')
        if not ok:
            all_ok = False
    
    if all_ok:
        log("*** ALL CRITICAL FILES PRESENT ***", 'OK')
        
        # 统计总大小
        total_size = 0
        file_count = 0
        for root, dirs, files in os.walk(DIST_DIR):
            for f in files:
                total_size += os.path.getsize(os.path.join(root, f))
                file_count += 1
        
        log(f"Total: {total_size/(1024**3):.2f} GB ({file_count} files)")
    else:
        log("*** SOME CRITICAL FILES MISSING ***", 'ERROR')
    
    return all_ok


def test_run(do_test):
    """测试运行 EXE"""
    if not do_test:
        return
    
    step("Testing EXE execution")
    
    exe_path = os.path.join(DIST_DIR, 'BehaviorAI.exe')
    if not os.path.exists(exe_path):
        log("EXE not found, skipping test", 'WARN')
        return
    
    log("Launching BehaviorAI.exe ...")
    proc = subprocess.Popen(
        [exe_path],
        cwd=DIST_DIR,
        creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == 'win32' else 0
    )
    
    time.sleep(25)  # 等待启动
    
    # 检查进程状态
    running = proc.poll() is None
    if running:
        log("Process is RUNNING after 25s!", 'OK')
        
        # 尝试获取窗口标题
        try:
            import ctypes
            from ctypes import wintypes
            
            user32 = ctypes.windll.user32
            
            def find_window_by_pid(pid):
                """通过PID查找窗口标题"""
                result = []
                @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
                def enum_cb(hwnd, lp):
                    pid = wintypes.DWORD()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    if pid.value == lp:
                        buf = ctypes.create_unicode_buffer(256)
                        user32.GetWindowTextW(hwnd, buf, 256)
                        if buf.value:
                            result.append(buf.value)
                    return True
                
                EnumWindows = ctypes.windll.user32.EnumWindows
                WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
                EnumWindows(WNDENUMPROC(enum_cb), pid)
                return result
            
            titles = find_window_by_pid(proc.pid)
            if titles:
                log(f"Window title: '{titles[0]}'", 'OK')
        except Exception:
            pass
        
        log(f"PID: {proc.pid}")
        
        # 读取error log
        error_log = os.path.join(DIST_DIR, 'startup_error.log')
        if os.path.exists(error_log):
            with open(error_log, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            log(f"Error log: {len(lines)} lines (last 5):")
            for line in lines[-5:]:
                log(f"  {line.rstrip()}", 'WARN' if 'ERROR' in line else 'INFO')
        else:
            log("No error log (clean startup!)", 'OK')
    else:
        log(f"Process exited after 25s (rc={proc.returncode})", 'ERROR')
        
        error_log = os.path.join(DIST_DIR, 'startup_error.log')
        if os.path.exists(error_log):
            with open(error_log, 'r', encoding='utf-8') as f:
                content = f.read()
            log("Error log content:")
            lines = content.strip().split('\n')
            for line in lines[-15:]:
                log(f"  {line}", 'ERROR')


def main():
    parser = argparse.ArgumentParser(description='BehaviorAI One-Click Build Script')
    parser.add_argument('--test', action='store_true', help='Test run the built EXE')
    parser.add_argument('--clean-only', action='store_true', help='Only clean, do not build')
    args = parser.parse_args()
    
    print("\n" + "=" * 60)
    print("  BehaviorAI One-Click Build Tool")
    print("=" * 60)
    print(f"  Project: {PROJECT_ROOT}")
    print(f"  Python:  {VENV_PYTHON}")
    print(f"  Time:    {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)
    
    t_start = time.time()
    
    # 1. 清理
    clean_old_builds()
    
    if args.clean_only:
        log("Clean only mode, exiting.")
        return
    
    # 2. PyInstaller 构建
    if not run_pyinstaller():
        log("PyInstaller produced no output!", 'ERROR')
        log("Trying sync anyway in case partial build exists...")
    
    # 3. 同步 COLLECT 文件
    sync_collect_files()
    
    # 4. 确保 base_library.zip
    ensure_base_library()
    
    # 5. 验证
    success = verify_build()
    
    # 6. 测试（可选）
    test_run(args.test)
    
    elapsed = time.time() - t_start
    
    print(f"\n{'='*60}")
    if success:
        print(f"  [SUCCESS] Build completed in {elapsed/60:.1f} min!")
        print(f"  Output: {DIST_DIR}")
        print(f"  Run:    {os.path.join(DIST_DIR, 'BehaviorAI.exe')}")
    else:
        print(f"  [FAILED] Build completed with issues in {elapsed/60:.1f} min")
        print(f"  Check the errors above for details")
    print("=" * 60 + "\n")


if __name__ == '__main__':
    main()
