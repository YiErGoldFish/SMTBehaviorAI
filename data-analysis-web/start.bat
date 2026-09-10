@echo off
chcp 65001 >nul
echo ========================================
echo BehaviorAI 数据分析系统 - 快速启动
echo ========================================
echo.

echo [1/3] 检查Node.js环境...
node -v >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未检测到Node.js，请先安装Node.js
    echo 下载地址: https://nodejs.org/
    pause
    exit /b 1
)
echo [✓] Node.js环境正常

echo.
echo [2/3] 检查依赖安装...
if not exist "node_modules" (
    echo [!] 未检测到依赖，开始安装...
    call npm install
    if %errorlevel% neq 0 (
        echo [错误] 依赖安装失败
        pause
        exit /b 1
    )
) else (
    echo [✓] 依赖已安装
)

echo.
echo [3/3] 启动开发服务器...
echo [!] 服务器将在 http://localhost:3000 启动
echo [!] 按 Ctrl+C 可停止服务器
echo.
call npm run dev

pause
